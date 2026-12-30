using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Text;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class ModelQueryService
    {
        internal const int MaxMatches = 250000;
        private const int PageBytes = 256 * 1024;
        private const int CacheBytes = 40 * 1024 * 1024;

        private sealed class Snapshot
        {
            public string Fingerprint, Revision, Granularity, Status, StopReason;
            public string TargetId;
            public DateTime Expires;
            public List<Dictionary<string, object>> Rows;
            public Dictionary<int, int> Counts;
            public object Criteria;
            public int Matches, Unverifiable, Unmapped, Bytes;
            public bool IdentifierLookup;
            public Dependencies Dependency;
            public string Producer;
            public bool Membership = true;
            public Dictionary<string, object> Metadata;
        }

        internal sealed class Dependencies
        {
            public long? Selection, Sets;
            public Dictionary<string, object> LiveScope;
            public string ScopeMask;
            public Dependencies Reference;
            public Action<Document, Action> Check;
            public Action<Action> RecheckMembership;
            public ISet<int> SourceIndices;
        }

        internal readonly ModelRevision Revision = new ModelRevision();
        private readonly Dictionary<string, Snapshot> _queries = new Dictionary<string, Snapshot>();

        internal static Action Budget(JobManager.Job job = null)
        {
            var clock = Stopwatch.StartNew();
            var ticks = 0;
            return () =>
            {
                if (job?.CancelRequested == true)
                    throw new SectionException("cancelled", "Search cancelled at an enumeration boundary.");
                if (++ticks > 12000000 || clock.ElapsedMilliseconds > (job == null ? 2000 : 60000))
                    throw new SectionException("search_budget", "The query exceeded its cooperative work budget.");
            };
        }

        internal static VisibilityModel CreateModel(Document doc, Action checkpoint, ISet<int> sources = null)
        {
            var nodes = 0;
            return new VisibilityModel(doc, () =>
            {
                if (++nodes > 1000000) throw new SectionException("search_budget", "The model exceeds the one million node traversal limit.");
                checkpoint();
            }, sources);
        }

        internal static IEnumerable<(int Index, int Representative, ModelQueryMatcher.Hit Hit)> CandidateHits(
            VisibilityModel model, ModelQueryScope scope, ModelQueryMatcher matcher, string granularity,
            Action checkpoint, HashSet<int> legacy = null)
        {
            matcher.BindPropertyNames(scope, checkpoint);
            var native = matcher.NativeCandidates(scope, checkpoint);
            for (var index = 0; index < scope.Included.Length; index++)
            {
                checkpoint();
                if (!scope.Included[index] || legacy != null && !legacy.Contains(index) ||
                    native != null && !native.Contains(index)) continue;
                var hit = matcher.Match(index);
                if (hit.Match == false) continue;
                var representative = hit.Match == true ? ModelQueryScope.Representative(model, index, granularity) : -1;
                if (representative >= 0 && !scope.Included[representative]) representative = -1;
                yield return (index, representative, hit);
            }
            if (!scope.Included.Any(value => value)) yield break;
            matcher.BindUnobserved(scope, checkpoint);
            matcher.Validate();
        }

        internal Dependencies CaptureDependencies(ModelQueryScope scope, object rawScope)
        {
            return new Dependencies
            {
                Selection = scope.UsesSelection ? Revision.Selection : (long?)null,
                Sets = scope.UsesSets ? Revision.Sets : (long?)null,
                LiveScope = scope.VisibleOnly || scope.UsesSets ? (Dictionary<string, object>)rawScope : null,
                ScopeMask = scope.VisibleOnly || scope.UsesSets ? VisibilityService.Mask(scope.Included) : null
            };
        }

        internal void ValidateDependencies(Document doc, Dependencies dependency, Action checkpoint, bool retained = true)
        {
            if (dependency == null) return;
            if (dependency.Selection.HasValue && dependency.Selection.Value != Revision.Selection ||
                dependency.Sets.HasValue && dependency.Sets.Value != Revision.Sets)
                throw new SectionException("search_scope_changed", "The live selection or saved sets changed.");
            ValidateDependencies(doc, dependency.Reference, checkpoint, retained);
            dependency.Check?.Invoke(doc, checkpoint);
            if (retained) dependency.RecheckMembership?.Invoke(checkpoint);
            if (dependency.LiveScope == null) return;
            var model = CreateModel(doc, checkpoint, dependency.SourceIndices);
            var scope = new ModelQueryScope(model, new SectionArguments(dependency.LiveScope), checkpoint);
            if (VisibilityService.Mask(scope.Included) != dependency.ScopeMask)
                throw new SectionException("search_scope_changed", "The visible or saved-set membership changed.");
        }

        internal string[] ResolveResult(string id, string fingerprint, string revision, Action checkpoint = null)
            => ResolveResult(id, fingerprint, revision, out _, checkpoint ?? Budget());

        internal string[] ResolveResult(string id, string fingerprint, string revision, out Dependencies dependency, Action checkpoint)
            => ResolveResult(id, fingerprint, revision, out dependency, out _, checkpoint);

        internal string[] ResolveResult(string id, string fingerprint, string revision, out Dependencies dependency,
            out string granularity, Action checkpoint)
        {
            var snapshot = FindResult(id, fingerprint, revision, checkpoint);
            dependency = snapshot.Dependency;
            granularity = snapshot.Granularity;
            return snapshot.Rows.Select(row => (string)row["path_id"]).ToArray();
        }

        internal void ValidateResult(string id, string fingerprint, string revision, Action checkpoint)
            => FindResult(id, fingerprint, revision, checkpoint);

        private Snapshot FindResult(string id, string fingerprint, string revision, Action checkpoint)
        {
            if (!_queries.TryGetValue(id, out var snapshot) || snapshot.Status != "completed" || !snapshot.Membership ||
                snapshot.Expires <= DateTime.UtcNow || snapshot.Fingerprint != fingerprint || snapshot.Revision != revision)
                throw new SectionException("search_result_stale", "The complete result expired or the model changed.");
            ValidateDependencies(Router.RequireDocument(), snapshot.Dependency, checkpoint);
            return snapshot;
        }

        internal Dictionary<string, object> ExecuteSelectionQuery(Dictionary<string, object> payload, Action checkpoint)
            => Execute(payload, null, checkpoint);

        internal Dictionary<string, object> Publish(Document doc, string producer, string fingerprint, string revision,
            string granularity, List<Dictionary<string, object>> rows, int limit, Action checkpoint,
            Dependencies dependency = null, Dictionary<string, object> metadata = null, bool membership = true,
            string stopReason = null, string targetId = null)
        {
            checkpoint();
            if (!Equals(doc, Router.RequireDocument()) || Revision.Current(doc) != revision ||
                DocumentContext.Fingerprint(doc) != fingerprint)
                throw new SectionException("model_revision_changed", "The active model changed during the query.");
            ValidateDependencies(doc, dependency, checkpoint, retained: false);
            var entry = new Snapshot { Fingerprint = fingerprint, Revision = revision, Granularity = granularity,
                Producer = producer, Membership = membership, Dependency = dependency, Metadata = metadata, TargetId = targetId,
                Rows = rows, Matches = rows.Count, Counts = new Dictionary<int, int>(),
                Expires = DateTime.UtcNow.AddMinutes(10), Status = stopReason == null ? "completed" : "partial",
                StopReason = stopReason };
            var metadataBytes = metadata == null ? 0 : Encoding.UTF8.GetByteCount(Json.Write(metadata));
            if (metadataBytes > PageBytes)
                throw new SectionException("search_budget", "The result metadata exceeds the page budget.");
            entry.Bytes = metadataBytes * 3;
            foreach (var row in rows)
            {
                checkpoint();
                var size = Encoding.UTF8.GetByteCount(Json.Write(row));
                entry.Bytes += size * 3 + 512;
                if (size + metadataBytes > PageBytes || entry.Bytes > CacheBytes || rows.Count > MaxMatches)
                    throw new SectionException("search_budget", "The result exceeds the shared retention budget.");
                if (row.TryGetValue("model_index", out var index) && index is int modelIndex)
                    entry.Counts[modelIndex] = entry.Counts.TryGetValue(modelIndex, out var count) ? count + 1 : 1;
            }
            var id = Guid.NewGuid().ToString("N");
            Retain(id, entry);
            return Page(id, entry, 0, limit);
        }

        private void Retain(string id, Snapshot entry)
        {
            foreach (var expired in _queries.Where(pair => pair.Value.Expires <= DateTime.UtcNow ||
                pair.Value.Revision != entry.Revision).Select(pair => pair.Key).ToArray())
                _queries.Remove(expired);
            while (_queries.Count > 0 && (_queries.Count >= 8 || _queries.Values.Sum(value => value.Bytes) + entry.Bytes > CacheBytes))
                _queries.Remove(_queries.OrderBy(pair => pair.Value.Expires).First().Key);
            _queries[id] = entry;
        }

        public Dictionary<string, object> Execute(Dictionary<string, object> payload, JobManager.Job job = null, Action check = null)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("filter", "where", "quick", "identifier", "similar", "scope", "granularity", "project",
                    "case_sensitive", "limit", "cursor", "count_only", "expected_document_fingerprint", "expected_model_revision");
                var limit = args.Int("limit", 1, 200, 50);
                var doc = Router.RequireDocument();
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active document changed before the search.");
                var revision = Revision.Current(doc);
                if (args.Has("expected_model_revision") && args.Text("expected_model_revision") != revision)
                    throw new SectionException("model_revision_changed", "The model changed before the search.");
                var checkpoint = check ?? Budget(job);
                if (args.Has("cursor"))
                {
                    args.Keys("cursor", "limit");
                    return Continue(doc, args.Text("cursor"), limit, fingerprint, revision, checkpoint);
                }

                NavisContext.ResetCaches();
                job?.Phasing("Evaluating model items on the Navisworks UI thread.");
                var entry = Run(doc, args, fingerprint, revision, checkpoint);
                entry.TargetId = job?.SessionId;
                if (Revision.Current(doc) != revision || !Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument))
                    throw new SectionException("model_revision_changed", "The active model changed during the search.");
                var countOnly = args.Boolean("count_only", false);
                var id = Guid.NewGuid().ToString("N");
                if (!countOnly && (entry.Rows.Count > 0 || entry.Status == "completed"))
                {
                    Retain(id, entry);
                }
                return Page(countOnly ? null : id, entry, 0, limit);
            }
            catch (SectionException ex)
            {
                var status = ex.Code == "cancelled" ? "cancelled" : ex.Code == "search_budget" ? "partial" : "failed";
                var error = new Dictionary<string, object> { ["status"] = status, ["error"] = ex.Code,
                    ["detail"] = ex.Message, ["complete"] = false };
                if (ex.Extra != null) foreach (var pair in ex.Extra) error[pair.Key] = pair.Value;
                return error;
            }
            catch (CanceledOperationException)
            {
                return new Dictionary<string, object> { ["status"] = "cancelled", ["complete"] = false,
                    ["stop_reason"] = "Navisworks cancelled the model operation." };
            }
        }

        private Snapshot Run(Document doc, SectionArguments args, string fingerprint, string revision, Action checkpoint)
        {
            var granularity = ModelQueryScope.Granularity(args);
            var countOnly = args.Boolean("count_only", false);
            var entry = new Snapshot { Fingerprint = fingerprint, Revision = revision, Rows = new List<Dictionary<string, object>>(),
                Granularity = granularity, Expires = DateTime.UtcNow.AddMinutes(10), Status = "completed",
                Counts = new Dictionary<int, int>(), IdentifierLookup = args.Has("identifier") };
            if (args.Has("identifier") && args.Object("identifier").Text("kind") == "path_id" &&
                !new[] { "scope", "filter", "where", "quick", "similar", "project" }.Any(args.Has) && granularity == "node")
            {
                var identifier = args.Object("identifier");
                identifier.Keys("kind", "value");
                if (args.Text("expected_model_revision", "") != revision)
                    throw new SectionException("model_revision_changed", "Supply the current model_revision for a path lookup.");
                var path = identifier.Text("value");
                var item = NavisContext.Resolve(doc, path);
                if (item != null && NavisContext.PathId(doc, item) == path)
                {
                    entry.Matches = 1;
                    entry.Counts[NavisContext.ModelIndexFromPath(path)] = 1;
                    if (!countOnly)
                    {
                        var row = ModelProperties.Row(doc, item, path);
                        entry.Rows.Add(row);
                        entry.Bytes = Encoding.UTF8.GetByteCount(Json.Write(row)) * 3 + 512;
                    }
                }
                return entry;
            }
            var model = CreateModel(doc, checkpoint);
            var rawScope = args.Raw("scope") ?? new Dictionary<string, object>();
            var scope = new ModelQueryScope(model, SectionArguments.Object(rawScope, "scope"), checkpoint);
            entry.Dependency = CaptureDependencies(scope, rawScope);
            if (args.Has("similar") && args.Object("similar").Object("reference").Text("kind") == "current_selection")
                entry.Dependency.Selection = Revision.Selection;
            HashSet<int> legacy = null;
            if (args.Has("filter"))
            {
                if (new[] { "where", "quick", "identifier", "similar" }.Any(args.Has))
                    throw SectionArguments.Invalid("filter", "the legacy filter alone");
                var result = VisibilityTargets.Filter(model, args.Object("filter"), checkpoint);
                legacy = result.Items;
                entry.Criteria = result.Details["resolved_criteria"];
            }
            var matcher = new ModelQueryMatcher(model, this, args, fingerprint, revision, checkpoint);
            var depth = 0;
            for (var dependency = matcher.ReferenceDependency; dependency != null; dependency = dependency.Reference)
            {
                if (++depth > 8) throw new SectionException("search_reference_depth", "Start from explicit reference paths to renew the reference chain.");
                entry.Bytes += (dependency.ScopeMask?.Length ?? 0) * 2;
            }
            entry.Dependency.Reference = matcher.ReferenceDependency;
            entry.Bytes += (entry.Dependency.ScopeMask?.Length ?? 0) * 2;
            var found = new SortedDictionary<int, (int Index, object[] Evidence)>();
            try
            {
                foreach (var (index, representative, hit) in CandidateHits(model, scope, matcher, granularity, checkpoint, legacy))
                {
                    if (hit.Match == null) { entry.Unverifiable++; continue; }
                    if (representative < 0)
                    {
                        entry.Unmapped++;
                        continue;
                    }
                    if (found.ContainsKey(representative)) continue;
                    if (found.Count >= MaxMatches && !countOnly)
                        throw new SectionException("search_budget", "The result exceeds the retained path limit.");
                    found.Add(representative, (index, countOnly ? null : hit.Evidence));
                }
                checkpoint();
            }
            catch (SectionException ex) when (ex.Code == "search_budget" || ex.Code == "cancelled")
            {
                entry.Status = ex.Code == "cancelled" ? "cancelled" : "partial";
                entry.StopReason = ex.Message;
            }
            foreach (var pair in found)
            {
                var index = pair.Key;
                var source = model.Sources[index];
                entry.Counts[source] = entry.Counts.TryGetValue(source, out var count) ? count + 1 : 1;
                entry.Matches++;
                if (countOnly || entry.Bytes >= CacheBytes) continue;
                try
                {
                    checkpoint();
                    var row = ModelProperties.Row(doc, model.Items[index], model.Path(index));
                    row["matched_path_id"] = model.Path(pair.Value.Index);
                    row["evidence"] = pair.Value.Evidence;
                    row["projected_properties"] = matcher.Project(index);
                    // Allow for the retained dictionaries and strings as well as the wire bytes.
                    entry.Bytes += Encoding.UTF8.GetByteCount(Json.Write(row)) * 3 + 512;
                    if (entry.Bytes <= CacheBytes) entry.Rows.Add(row);
                    else entry.Bytes = CacheBytes;
                }
                catch (SectionException ex) when (ex.Code == "search_budget" || ex.Code == "cancelled")
                {
                    entry.Status = ex.Code == "cancelled" ? "cancelled" : "partial";
                    entry.StopReason = ex.Message;
                    break;
                }
            }
            if (entry.Status == "completed" && (entry.Unverifiable > 0 || !countOnly && entry.Rows.Count != entry.Matches))
            {
                entry.Status = "partial";
                entry.StopReason = entry.Unverifiable > 0 ? "unverifiable_comparison" : "result_memory_limit";
            }
            return entry;
        }

        internal Dictionary<string, object> Continue(Document doc, string cursor, int limit, string fingerprint, string revision,
            Action checkpoint, string producer = null)
        {
            var parts = cursor.Split('.');
            if (parts.Length != 2 || !_queries.TryGetValue(parts[0], out var snapshot) ||
                snapshot.Expires <= DateTime.UtcNow || snapshot.Fingerprint != fingerprint || snapshot.Revision != revision ||
                snapshot.Producer != producer ||
                !int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out var start) ||
                start < 0 || start >= snapshot.Rows.Count)
                throw new SectionException("search_cursor_stale", "Search results expired or the model changed.");
            ValidateDependencies(doc, snapshot.Dependency, checkpoint, retained: false);
            return Page(parts[0], snapshot, start, limit);
        }

        private static Dictionary<string, object> Page(string id, Snapshot entry, int start, int limit)
        {
            var items = new List<Dictionary<string, object>>();
            var bytes = entry.Metadata == null ? 0 : Encoding.UTF8.GetByteCount(Json.Write(entry.Metadata));
            for (var i = start; i < entry.Rows.Count && items.Count < limit; i++)
            {
                var size = Encoding.UTF8.GetByteCount(Json.Write(entry.Rows[i])) + 2;
                if (items.Count > 0 && bytes + size > PageBytes) break;
                items.Add(entry.Rows[i]);
                bytes += size;
            }
            var next = start + items.Count;
            var complete = entry.Status == "completed";
            var page = new Dictionary<string, object>
            {
                ["status"] = entry.Status, ["document_fingerprint"] = entry.Fingerprint, ["model_revision"] = entry.Revision,
                ["target_id"] = entry.TargetId,
                ["total_count"] = complete ? entry.Matches : (int?)null, ["granularity"] = entry.Granularity,
                ["counts_by_model"] = entry.Counts.OrderBy(pair => pair.Key).Select(pair =>
                    new Dictionary<string, object> { ["model_index"] = pair.Key, ["count"] = pair.Value }).ToArray(),
                ["confirmed_count"] = entry.Matches, ["unverifiable_count"] = entry.Unverifiable, ["unmapped_count"] = entry.Unmapped,
                ["complete"] = complete, ["stop_reason"] = entry.StopReason,
                ["identifier_match"] = !entry.IdentifierLookup ? null : !complete ? "unknown" :
                    entry.Matches == 0 ? "no_match" : entry.Matches == 1 ? "unique" : "ambiguous",
                ["result_ref"] = complete && entry.Membership ? id : null, ["items"] = items,
                ["resolved_criteria"] = entry.Criteria,
                ["next_cursor"] = next < entry.Rows.Count ? id + "." + next.ToString(CultureInfo.InvariantCulture) : null
            };
            if (entry.Metadata != null)
                foreach (var field in entry.Metadata) page[field.Key] = field.Value;
            return page;
        }
    }
}
