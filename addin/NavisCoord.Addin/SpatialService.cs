using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class SpatialService
    {
        internal const string Route = "model/spatial";
        private readonly ModelQueryService _queries;

        public SpatialService(ModelQueryService queries) { _queries = queries; }

        internal sealed class QueryContext
        {
            internal readonly Document Document;
            internal readonly string Fingerprint, Revision;
            internal readonly Action Check;
            internal readonly ModelQueryService.Dependencies Dependencies = new ModelQueryService.Dependencies();
            private readonly ModelQueryService _queries;
            private readonly SectionArguments _args;
            private readonly string _targetId;
            private readonly Dictionary<ModelItem, ModelItem[]> _children = new Dictionary<ModelItem, ModelItem[]>();
            internal int Unmapped { get; private set; }

            internal QueryContext(ModelQueryService queries, SectionArguments args, JobManager.Job job, Action checkpoint = null)
            {
                _queries = queries;
                _args = args;
                _targetId = job?.SessionId;
                Document = Router.RequireDocument();
                Fingerprint = DocumentContext.Fingerprint(Document);
                Revision = queries.Revision.Current(Document);
                Check = checkpoint ?? ModelQueryService.Budget(job);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), Fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                if (args.Has("expected_model_revision") && args.Text("expected_model_revision") != Revision)
                    throw new SectionException("model_revision_changed", "The paths belong to another model revision.");
                NavisContext.ResetCaches();
            }

            internal ModelItem Resolve(string path)
            {
                Check();
                var item = NavisContext.Resolve(Document, path, _children);
                if (item == null || NavisContext.PathId(Document, item, Check) != path)
                    throw new SectionException("unresolved_paths", "A canonical path no longer resolves: " + path);
                return item;
            }

            internal string Path(ModelItem item)
            {
                Check();
                var path = NavisContext.PathId(Document, item, Check);
                if (string.IsNullOrEmpty(path))
                    throw new SectionException("unresolved_items", "A member has no canonical occurrence path.");
                return path;
            }

            internal void RequirePathContext(SectionArguments args)
            {
                if (args.Text("expected_model_revision", "") != Revision ||
                    args.Text("expected_document_fingerprint", "") != Fingerprint)
                    throw new SectionException("model_revision_changed", "Explicit paths require their document fingerprint and model revision.");
            }

            internal string[] ResolveItems(SectionArguments selector, SectionArguments args, int maximum)
            {
                IEnumerable<string> paths;
                switch (selector.Choice("kind", "", "current_selection", "paths", "result", "saved_sets"))
                {
                    case "paths":
                        selector.Keys("kind", "path_ids");
                        RequirePathContext(args);
                        paths = selector.Array("path_ids", 1, Math.Min(maximum, 10000))
                            .Select(x => Path(Resolve(SectionArguments.String(x, "path_ids"))));
                        break;
                    case "result":
                        selector.Keys("kind", "result_ref");
                        var result = selector.Text("result_ref");
                        paths = _queries.ResolveResult(result, Fingerprint, Revision, Check);
                        AddCheck((doc, check) => _queries.ValidateResult(result, Fingerprint, Revision, check));
                        break;
                    case "saved_sets":
                        selector.Keys("kind", "sets");
                        Dependencies.Sets = _queries.Revision.Sets;
                        var sets = selector.Array("sets", 1, 64)
                            .Select(x => VisibilityTargets.ResolveSet(Document, SectionArguments.Object(x, "sets")))
                            .GroupBy(x => x.Guid).Select(g => g.First()).ToArray();
                        paths = sets.SelectMany(set => Members(set).Select(Path));
                        break;
                    default:
                        selector.Keys("kind");
                        Dependencies.Selection = _queries.Revision.Selection;
                        paths = Document.CurrentSelection.SelectedItems.Select(Path);
                        break;
                }
                var distinct = paths.Distinct(StringComparer.Ordinal).Take(maximum + 1).ToArray();
                if (distinct.Length > maximum) throw SectionArguments.Invalid("items", $"at most {maximum} distinct paths");
                return distinct;
            }

            internal IEnumerable<ModelItem> Members(SelectionSet set)
            {
                IEnumerable<ModelItem> items = set.HasSearch ? set.Search.FindIncremental(Document, false) : set.GetSelectedItems(Document);
                if (items == null) throw new SectionException("set_membership_unavailable", "Navisworks did not resolve the saved selection source.");
                foreach (var item in items)
                {
                    Check();
                    yield return item;
                }
            }

            internal void AddCheck(Action<Document, Action> validation)
            {
                var previous = Dependencies.Check;
                Dependencies.Check = (doc, check) =>
                {
                    previous?.Invoke(doc, check);
                    validation(doc, check);
                };
            }

            internal string[] Candidates(SectionArguments args, string granularity) =>
                CandidateItems(args, granularity).Select(candidate => candidate.Path).ToArray();

            internal (string Path, ModelItem Item)[] CandidateItems(SectionArguments args, string granularity)
            {
                var rawScope = args.Raw("scope") ?? new Dictionary<string, object>();
                var scopeArgs = SectionArguments.Object(rawScope, "scope");
                var kind = scopeArgs.Text("kind", "all_models");
                if (kind == "paths") RequirePathContext(args);
                ISet<int> sources = null;
                if ((kind == "sources" || kind == "all_models") && (scopeArgs.Has("model_indices") || scopeArgs.Has("source_names")))
                    sources = VisibilityTargets.ResolveSources(Document, scopeArgs).ToHashSet();
                var model = ModelQueryService.CreateModel(Document, Check, sources);
                var scope = new ModelQueryScope(model, scopeArgs, Check);
                Dependencies.Reference = _queries.CaptureDependencies(scope, rawScope);
                Dependencies.Reference.SourceIndices = sources;
                var matcher = new ModelQueryMatcher(model, _queries, args, Fingerprint, Revision, Check);
                var found = new SortedSet<int>();
                var unverifiable = 0;
                foreach (var (_, representative, hit) in ModelQueryService.CandidateHits(model, scope, matcher, granularity, Check))
                {
                    if (hit.Match == null) { unverifiable++; continue; }
                    if (representative >= 0) found.Add(representative);
                    else Unmapped++;
                }
                if (unverifiable > 0)
                    throw new SectionException("unverifiable_comparison", "At least one eligible property comparison could not be verified.",
                        new Dictionary<string, object> { ["unverifiable_count"] = unverifiable });
                if (granularity == "engineering_object")
                {
                    var ancestors = new HashSet<int>();
                    foreach (var index in found)
                        for (var parent = model.Parents[index]; parent >= 0 && ancestors.Add(parent); parent = model.Parents[parent])
                            Check();
                    found.ExceptWith(ancestors);
                }
                if (found.Count > ModelQueryService.MaxMatches)
                    throw new SectionException("search_budget", "Narrow the candidate scope.");
                return found.Select(index => (model.Path(index), model.Items[index])).ToArray();
            }

            internal void VerifyOnReuse(IEnumerable<object> captured, Func<QueryContext, IEnumerable<object>> reread)
            {
                var signature = Digest(captured, Check);
                // Some item-level native edits emit no public revision event. Re-read
                // membership evidence before a retained result can drive another tool.
                var queries = _queries;
                var args = _args;
                Dependencies.RecheckMembership = check =>
                {
                    var live = new QueryContext(queries, args, null, check);
                    if (Digest(reread(live), check) != signature)
                        throw new SectionException("search_scope_changed", "Candidate membership or bounds changed after capture.");
                };
            }

            private static string Digest(IEnumerable<object> records, Action check)
            {
                using (var hash = SHA256.Create())
                using (var stream = new CryptoStream(Stream.Null, hash, CryptoStreamMode.Write))
                {
                    using (var writer = new StreamWriter(stream, new UTF8Encoding(false), 4096, leaveOpen: true))
                        foreach (var record in records)
                        {
                            check();
                            writer.WriteLine(Json.Write(record));
                        }
                    stream.FlushFinalBlock();
                    return Convert.ToBase64String(hash.Hash);
                }
            }

            internal Dictionary<string, object> Publish(string producer, string granularity,
                List<Dictionary<string, object>> rows, int limit, Dictionary<string, object> metadata,
                bool membership = true, string stopReason = null) =>
                _queries.Publish(Document, producer, Fingerprint, Revision, granularity, rows, limit, Check, Dependencies,
                    metadata, membership, stopReason, _targetId);

            internal Dictionary<string, object> Continue(string producer, SectionArguments args, int limit) =>
                _queries.Continue(Document, args.Text("cursor"), limit, Fingerprint, Revision, Check, producer);
        }

        public Dictionary<string, object> Execute(Dictionary<string, object> payload, JobManager.Job job = null)
            => Execute(payload, job, null);

        internal Dictionary<string, object> Execute(Dictionary<string, object> payload, JobManager.Job job, Action checkpoint)
        {
            try
            {
                var args = new SectionArguments(payload);
                var operation = args.Choice("operation", "", "region", "nearby", "relation", "compare");
                var producer = "spatial/" + operation;
                var limit = args.Int("limit", 1, 200, 50);
                var context = new QueryContext(_queries, args, job, checkpoint);
                if (args.Has("cursor"))
                {
                    args.Keys("operation", "cursor", "limit");
                    return context.Continue(producer, args, limit);
                }
                var common = new[] { "operation", "limit", "expected_document_fingerprint", "expected_model_revision", "up_vector", "tolerance" };
                var filters = new[] { "scope", "where", "case_sensitive", "granularity", "include_bounds" };
                switch (operation)
                {
                    case "compare": args.Keys(common.Append("path_ids").ToArray()); break;
                    case "region": args.Keys(common.Concat(filters).Concat(new[] { "region", "relation", "padding", "contact" }).ToArray()); break;
                    case "nearby": args.Keys(common.Concat(filters).Concat(new[] { "reference", "max_distance", "top_n", "metric", "group_by", "exclude_reference" }).ToArray()); break;
                    default: args.Keys(common.Concat(filters).Concat(new[] { "references", "relation", "max_gap", "min_distance", "max_distance", "metric", "exclude_reference", "contact" }).ToArray()); break;
                }
                job?.Phasing("Reading and screening federation bounds.");
                var up = Up(context.Document, args);
                if (!args.Has("up_vector"))
                {
                    var original = up;
                    context.AddCheck((doc, check) =>
                    {
                        check();
                        if (!Nullable.Equals(original, Up(doc, args)))
                            throw new SectionException("search_scope_changed", "The document up vector changed.");
                    });
                }
                var tolerance = Length(args, "tolerance", 0);
                var metadata = new Dictionary<string, object> { ["frame"] = "federation_world", ["unit"] = "m",
                    ["approximation"] = "axis_aligned_bounds", ["tolerance_m"] = tolerance,
                    ["up_vector"] = up?.Json(), ["up_source"] = up == null ? null : args.Has("up_vector") ? "explicit" : "document",
                    ["captured_at"] = DateTime.UtcNow.ToString("o"), ["warnings"] = Array.Empty<string>() };
                var scale = UnitConversion.ScaleFactor(context.Document.Units, Units.Meters);
                if (!SectionVector.Finite(scale) || scale <= 0)
                    throw new SectionException("units_unavailable", "Document units cannot be converted to metres.");
                var visible = args.Has("scope") && args.Object("scope").Boolean("visible_only", false);
                var cache = new Dictionary<(string, bool), SectionBounds>();
                SectionBounds Read(string path, bool ignoreHidden)
                {
                    if (!cache.TryGetValue((path, ignoreHidden), out var box))
                    {
                        box = SectionService.ReadItemBounds(context.Resolve(path), scale, ignoreHidden);
                        cache.Add((path, ignoreHidden), box);
                    }
                    return box;
                }
                var effectiveTolerance = tolerance;
                double Epsilon(SectionBounds a, SectionBounds b)
                {
                    var value = Math.Max(tolerance, SectionGeometry.Tolerance(Math.Max(
                        Math.Max(a.Min.MaxAbs, a.Max.MaxAbs), Math.Max(b.Min.MaxAbs, b.Max.MaxAbs))));
                    effectiveTolerance = Math.Max(effectiveTolerance, value);
                    return value;
                }
                SectionBounds ReferenceBounds(string path) =>
                    Read(path, false) ?? throw new SectionException("no_geometry", "A reference item has no usable bounds: " + path);
                var rows = new List<Dictionary<string, object>>();
                if (operation == "compare")
                {
                    context.RequirePathContext(args);
                    var paths = VisibilityTargets.Strings(args, "path_ids", 2, 32);
                    if (paths.Distinct(StringComparer.Ordinal).Count() != paths.Length)
                        throw SectionArguments.Invalid("path_ids", "distinct paths");
                    var bounds = paths.Select(ReferenceBounds).ToArray();
                    for (var i = 0; i < paths.Length; i++)
                        for (var j = i + 1; j < paths.Length; j++)
                        {
                            context.Check();
                            var a = bounds[i];
                            var b = bounds[j];
                            var epsilon = Epsilon(a, b);
                            rows.Add(new Dictionary<string, object> { ["a"] = paths[i], ["b"] = paths[j],
                                ["a_center"] = a.Center.Json(), ["b_center"] = b.Center.Json(),
                                ["center_offset_m"] = (b.Center - a.Center).Json(), ["axis_overlap_m"] = SpatialGeometry.AxisOverlap(a, b).Json(),
                                ["aabb_min_m"] = SpatialGeometry.Distance(a, b, "aabb_min", up),
                                ["center_distance_m"] = SpatialGeometry.Distance(a, b, "center_to_center", up),
                                ["horizontal_distance_m"] = up.HasValue ? SpatialGeometry.Distance(a, b, "horizontal", up) : (double?)null,
                                ["vertical_distance_m"] = up.HasValue ? SpatialGeometry.Distance(a, b, "vertical", up) : (double?)null,
                                ["intersects"] = SpatialGeometry.Intersects(a, b, epsilon, true),
                                ["a_contains_b"] = SpatialGeometry.Contains(a, b, epsilon),
                                ["b_contains_a"] = SpatialGeometry.Contains(b, a, epsilon) });
                        }
                    metadata["effective_tolerance_m"] = effectiveTolerance;
                    return context.Publish(producer, "node", rows, limit, metadata, false);
                }

                var granularity = ModelQueryScope.Granularity(args, "engineering_object");
                Func<SectionBounds, bool> regionMatch = null;
                var references = Array.Empty<(string Path, SectionBounds Bounds)>();
                SectionArguments itemSelector = null;
                string[] boundsReferences = Array.Empty<string>();
                var metric = args.Choice("metric", "aabb_min", "aabb_min", "center_to_center", "horizontal", "vertical");
                var relation = "";
                var max = Length(args, "max_distance", double.PositiveInfinity);
                var min = Length(args, "min_distance", 0);
                var maxGap = Length(args, "max_gap", double.PositiveInfinity);
                var top = args.Has("top_n") ? args.Int("top_n", 1, 200) : (int?)null;
                var group = args.Choice("group_by", "combined", "combined", "reference");
                var contact = args.Choice("contact", "include", "include", "exclude") == "include";
                if (operation == "region")
                {
                    var region = args.Object("region");
                    var kind = region.Choice("kind", "", "xyz", "item_bounds", "elevation");
                    relation = args.Choice("relation", "intersects", "intersects", "contained", "center");
                    var padding = Length(args, "padding", 0);
                    if (!contact && relation != "intersects") throw SectionArguments.Invalid("contact", "an intersection relation");
                    if (kind == "elevation")
                    {
                        region.Keys("kind", "min", "max", "unit");
                        RequireUp(up);
                        var scaleIn = Scale(region.Text("unit"));
                        var low = region.Number("min") * scaleIn;
                        var high = region.Number("max") * scaleIn;
                        if (!SectionVector.Finite(low) || !SectionVector.Finite(high) || low > high)
                            throw SectionArguments.Invalid("region", "ordered finite elevations");
                        low -= padding;
                        high += padding;
                        if (!SectionVector.Finite(low) || !SectionVector.Finite(high))
                            throw SectionArguments.Invalid("region", "finite padded elevations");
                        metadata["region"] = new Dictionary<string, object> { ["kind"] = kind, ["min"] = low, ["max"] = high };
                        regionMatch = box =>
                        {
                            var origin = box.Center;
                            var shift = origin.Dot(up.Value);
                            var interval = SpatialGeometry.Project(box, up.Value, origin);
                            var epsilon = Math.Max(tolerance, SectionGeometry.Tolerance(Math.Max(origin.MaxAbs, Math.Max(Math.Abs(low), Math.Abs(high)))));
                            effectiveTolerance = Math.Max(effectiveTolerance, epsilon);
                            return IntervalMatch(relation, low - shift, high - shift, interval.Min, interval.Max, epsilon, contact);
                        };
                    }
                    else
                    {
                        SectionBounds box;
                        if (kind == "xyz")
                        {
                            region.Keys("kind", "min", "max", "unit");
                            var scaleIn = Scale(region.Text("unit"));
                            box = new SectionBounds(region.Vector("min") * scaleIn, region.Vector("max") * scaleIn);
                        }
                        else
                        {
                            region.Keys("kind", "items");
                            itemSelector = region.Object("items");
                            boundsReferences = context.ResolveItems(itemSelector, args, 64);
                            box = SectionService.Union(boundsReferences.Select(ReferenceBounds).ToArray());
                        }
                        var delta = new SectionVector(padding, padding, padding);
                        box = new SectionBounds(box.Min - delta, box.Max + delta);
                        metadata["region"] = Bounds(box);
                        regionMatch = candidate =>
                        {
                            var epsilon = Epsilon(candidate, box);
                            if (relation == "center") candidate = new SectionBounds(candidate.Center, candidate.Center);
                            return relation == "intersects" ? SpatialGeometry.Intersects(candidate, box, epsilon, contact)
                                : SpatialGeometry.Contains(box, candidate, epsilon);
                        };
                    }
                }
                else
                {
                    if (operation == "nearby" && !args.Has("max_distance") && !top.HasValue)
                        throw SectionArguments.Invalid("max_distance", "a maximum distance, top_n, or both");
                    if (operation == "relation")
                    {
                        relation = args.Choice("relation", "", "above", "below", "directly_above", "directly_below",
                            "horizontally_adjacent", "vertical_overlap", "horizontal_overlap", "intersects", "contained_by", "contains", "separated_by");
                        var directional = relation != "intersects" && relation != "contained_by" && relation != "contains" && relation != "separated_by";
                        if (directional) RequireUp(up);
                        if ((args.Has("min_distance") || args.Has("max_distance") || args.Has("metric")) && relation != "separated_by")
                            throw SectionArguments.Invalid("relation", "separated_by for distance range parameters");
                        if (relation == "separated_by" && !args.Has("max_distance"))
                            throw SectionArguments.Invalid("max_distance", "an upper separation limit");
                        if (args.Has("max_gap") && relation != "directly_above" && relation != "directly_below" && relation != "horizontally_adjacent" ||
                            relation == "horizontally_adjacent" && !args.Has("max_gap"))
                            throw SectionArguments.Invalid("max_gap", "a gap for directly above, directly below, or horizontally adjacent");
                        if (args.Has("contact") && relation != "intersects")
                            throw SectionArguments.Invalid("contact", "an intersection relation");
                    }
                    if (metric == "horizontal" || metric == "vertical") RequireUp(up);
                    if (min > max) throw SectionArguments.Invalid("min_distance", "a distance no greater than max_distance");
                    var selector = args.Object(operation == "nearby" ? "reference" : "references");
                    if (operation == "nearby" && selector.Text("kind") == "point")
                    {
                        selector.Keys("kind", "xyz", "unit");
                        var point = selector.Vector("xyz") * Scale(selector.Text("unit"));
                        references = new[] { ((string)null, new SectionBounds(point, point)) };
                        metadata["reference_point"] = point.Json();
                    }
                    else
                    {
                        itemSelector = selector;
                        boundsReferences = context.ResolveItems(selector, args, 64);
                        references = boundsReferences.Select(path => (path, ReferenceBounds(path))).ToArray();
                    }
                    if (references.Length == 0) throw new SectionException("empty_selection", "The reference resolved no items.");
                    metadata["reference_path_ids"] = references.Select(x => x.Path).Where(x => x != null).ToArray();
                }

                var exclude = args.Boolean("exclude_reference", true);
                var excluded = new HashSet<string>(references.Select(x => x.Path), StringComparer.Ordinal);
                var candidates = context.CandidateItems(args, granularity);
                var evaluated = 0;
                var empty = 0;
                var invalid = 0;
                var hits = new List<(string Path, SectionBounds Box, int Reference, double Distance)>();
                var hitLimit = 500000;
                var nearest = top.HasValue ? Enumerable.Range(0, group == "reference" ? references.Length : 1)
                    .Select(_ => new SortedSet<(double Distance, string Path)>(DistanceOrder)).ToArray() : null;
                var retained = new Dictionary<string, List<(string Path, SectionBounds Box, int Reference, double Distance)>>(StringComparer.Ordinal);
                foreach (var candidate in candidates)
                {
                    context.Check();
                    var path = candidate.Path;
                    if (exclude && excluded.Contains(path)) continue;
                    SectionBounds box;
                    try
                    {
                        if (!cache.TryGetValue((path, visible), out box))
                        {
                            box = SectionService.ReadItemBounds(candidate.Item, scale, visible);
                            cache.Add((path, visible), box);
                        }
                    }
                    catch (Exception ex) when (ex is SectionException || InterrogationProperties.AccessFailure(ex))
                    {
                        if (ex is SectionException section && (section.Code == "search_budget" || section.Code == "cancelled")) throw;
                        invalid++;
                        continue;
                    }
                    if (box == null) { empty++; continue; }
                    evaluated++;
                    if (regionMatch != null)
                    {
                        if (regionMatch(box)) rows.Add(Row(path, box));
                        continue;
                    }
                    var matches = new List<(string Path, SectionBounds Box, int Reference, double Distance)>();
                    for (var i = 0; i < references.Length; i++)
                    {
                        context.Check();
                        var other = references[i].Bounds;
                        var epsilon = Epsilon(box, other);
                        var distance = operation == "nearby" || relation == "separated_by"
                            ? SpatialGeometry.Distance(box, other, metric, up) : SpatialGeometry.Distance(box, other, "aabb_min", up);
                        if (operation == "nearby" ? distance <= max + epsilon :
                            SpatialGeometry.Relates(relation, box, other, up, epsilon, contact, min, max, maxGap, distance))
                            matches.Add((path, box, i, distance));
                    }
                    if (matches.Count == 0) continue;
                    if (nearest == null)
                    {
                        if (hits.Count + matches.Count > hitLimit)
                            throw new SectionException("search_budget", "Narrow the scope or distance to reduce reference matches.");
                        hits.AddRange(matches);
                    }
                    else if (group == "reference")
                    {
                        foreach (var hit in matches)
                            if (RetainNearest(nearest[hit.Reference], (hit.Distance, path), top.Value, out var removed))
                            {
                                if (removed != null)
                                {
                                    retained[removed].RemoveAll(x => x.Reference == hit.Reference);
                                    if (retained[removed].Count == 0) retained.Remove(removed);
                                }
                                if (!retained.TryGetValue(path, out var current)) retained.Add(path, current = new List<(string, SectionBounds, int, double)>());
                                current.Add(hit);
                            }
                    }
                    else if (RetainNearest(nearest[0], (matches.Min(x => x.Distance), path), top.Value, out var removed))
                    {
                        if (removed != null) retained.Remove(removed);
                        retained.Add(path, matches);
                    }
                }
                if (nearest != null) hits = retained.Values.SelectMany(x => x).ToList();
                var ranks = group == "reference" ? hits.GroupBy(x => x.Reference).SelectMany(g => g
                    .OrderBy(x => x.Distance).ThenBy(x => x.Path, StringComparer.Ordinal)
                    .Select((x, i) => (Key: (x.Reference, x.Path), Rank: i + 1))).ToDictionary(x => x.Key, x => x.Rank) : null;
                foreach (var groupHits in hits.GroupBy(x => x.Path).OrderBy(x => x.Min(h => h.Distance)).ThenBy(x => x.Key, StringComparer.Ordinal))
                {
                    context.Check();
                    var first = groupHits.First();
                    var row = Row(groupHits.Key, first.Box);
                    row["distance_m"] = groupHits.Min(x => x.Distance);
                    row["matches"] = groupHits.OrderBy(x => x.Reference).Select(hit => new Dictionary<string, object>
                    {
                        ["reference_path_id"] = references[hit.Reference].Path, ["distance_m"] = hit.Distance,
                        ["rank"] = ranks != null ? ranks[(hit.Reference, hit.Path)] : (int?)null
                    }).ToArray();
                    rows.Add(row);
                }
                metadata["evaluated_count"] = evaluated;
                metadata["unmapped_count"] = context.Unmapped;
                if (context.Unmapped > 0)
                    metadata["warnings"] = new[] { "Some matching nodes had no representative at the requested granularity." };
                metadata["skipped"] = new Dictionary<string, object> { ["empty_bounds"] = empty, ["invalid_bounds"] = invalid };
                metadata["metric"] = operation == "region" ? null : metric;
                metadata["relation"] = operation == "nearby" ? null : relation;
                metadata["effective_tolerance_m"] = effectiveTolerance;
                if (invalid == 0)
                    WatchBounds(context, args, granularity, visible, candidates.Select(candidate => candidate.Path).ToArray(),
                        boundsReferences, itemSelector,
                        exclude && operation != "region", Read);
                return context.Publish(producer, granularity, rows, limit, metadata, true, invalid == 0 ? null : "invalid_bounds");

                Dictionary<string, object> Row(string path, SectionBounds box)
                {
                    var row = ModelProperties.Row(context.Document, context.Resolve(path), path);
                    if (args.Boolean("include_bounds", false)) row["bounds"] = Bounds(box);
                    return row;
                }
            }
            catch (SectionException ex) { return Failure(ex); }
            catch (CanceledOperationException) { return Failure(new SectionException("cancelled", "Navisworks cancelled the query.")); }
        }

        internal static void WatchBounds(QueryContext context, SectionArguments args, string granularity, bool visible,
            string[] candidates, string[] referencePaths, SectionArguments references, bool excludeReferences,
            Func<string, bool, SectionBounds> capturedRead, Func<ModelItem, bool> eligible = null)
        {
            context.VerifyOnReuse(Records(candidates, referencePaths, capturedRead), live =>
            {
                var liveReferences = references == null ? Array.Empty<string>() : live.ResolveItems(references, args, 64);
                var liveCandidates = live.CandidateItems(args, granularity);
                if (eligible != null) liveCandidates = liveCandidates.Where(candidate => eligible(candidate.Item)).ToArray();
                var items = liveCandidates.ToDictionary(candidate => candidate.Path, candidate => candidate.Item, StringComparer.Ordinal);
                var scale = UnitConversion.ScaleFactor(live.Document.Units, Units.Meters);
                return Records(liveCandidates.Select(candidate => candidate.Path), liveReferences,
                    (path, ignoreHidden) => SectionService.ReadItemBounds(
                        items.TryGetValue(path, out var candidate) ? candidate : live.Resolve(path), scale, ignoreHidden));
            });

            IEnumerable<object> Records(IEnumerable<string> paths, string[] refs, Func<string, bool, SectionBounds> read)
            {
                yield return refs;
                foreach (var path in refs) yield return Record(path, read(path, false));
                var excluded = excludeReferences ? new HashSet<string>(refs, StringComparer.Ordinal) : null;
                foreach (var path in paths)
                    if (excluded == null || !excluded.Contains(path)) yield return Record(path, read(path, visible));
            }

            object Record(string path, SectionBounds box) => new object[] { path, box?.Min.Json(), box?.Max.Json() };
        }

        private static readonly IComparer<(double Distance, string Path)> DistanceOrder = Comparer<(double Distance, string Path)>.Create(
            (a, b) => a.Distance == b.Distance ? StringComparer.Ordinal.Compare(a.Path, b.Path) : a.Distance.CompareTo(b.Distance));

        private static bool RetainNearest(SortedSet<(double Distance, string Path)> values,
            (double Distance, string Path) hit, int limit, out string removed)
        {
            removed = null;
            if (values.Count == limit)
            {
                var worst = values.Max;
                if (DistanceOrder.Compare(hit, worst) >= 0) return false;
                values.Remove(worst);
                removed = worst.Path;
            }
            return values.Add(hit);
        }

        private static bool IntervalMatch(string relation, double low, double high, double min, double max, double epsilon, bool contact)
        {
            if (relation == "intersects") return SpatialGeometry.Overlaps(low, high, min, max, epsilon, contact);
            if (relation == "center") min = max = min + (max - min) * 0.5;
            return SpatialGeometry.Contains(low, high, min, max, epsilon);
        }

        internal static Dictionary<string, object> Failure(SectionException ex)
        {
            var result = new Dictionary<string, object> { ["status"] = ex.Code == "cancelled" ? "cancelled" :
                ex.Code == "search_budget" || ex.Code == "unverifiable_comparison" ? "partial" : "failed",
                ["error"] = ex.Code, ["detail"] = ex.Message, ["complete"] = false };
            if (ex.Extra != null) foreach (var pair in ex.Extra) result[pair.Key] = pair.Value;
            return result;
        }

        private static SectionVector? Up(Document doc, SectionArguments args)
        {
            if (args.Has("up_vector")) return args.Vector("up_vector").Unit();
            var native = doc.UpVector;
            if (native == null) return null;
            var vector = new SectionVector(native.X, native.Y, native.Z);
            return vector.IsFinite && vector.MaxAbs != 0 ? vector.Unit() : (SectionVector?)null;
        }

        private static void RequireUp(SectionVector? up)
        {
            if (up == null) throw new SectionException("elevation_axis_unavailable", "Supply a valid world-space up vector.");
        }

        private static Dictionary<string, object> Bounds(SectionBounds box) => new Dictionary<string, object>
            { ["min"] = box.Min.Json(), ["max"] = box.Max.Json(), ["center"] = box.Center.Json() };

        private static double Scale(string unit)
        {
            if (!ModelPredicate.UnitScale(unit, out var dimension, out var factor) || dimension != 1)
                throw SectionArguments.Invalid("unit", "mm, cm, m, in, or ft");
            return factor;
        }

        private static double Length(SectionArguments args, string name, double fallback)
        {
            if (!args.Has(name)) return fallback;
            var value = args.Object(name);
            value.Keys("value", "unit");
            var metres = value.Number("value") * Scale(value.Text("unit"));
            if (metres < 0 || !SectionVector.Finite(metres)) throw SectionArguments.Invalid(name, "a nonnegative finite length");
            return metres;
        }
    }
}

