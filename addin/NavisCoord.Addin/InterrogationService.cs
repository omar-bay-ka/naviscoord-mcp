using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Text;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class InterrogationService
    {
        internal const string Route = "model/interrogate";
        private const int PageBytes = 256 * 1024;
        private const int CacheBytes = 24 * 1024 * 1024;
        internal static readonly string[] Operations = { "details", "properties", "schema", "hierarchy", "bounds", "table", "statistics", "compare", "links", "engineering_inventory" };

        private sealed class Capture
        {
            public string Operation, Target, Fingerprint, Revision, ResultRef, StopReason, Kind, Granularity, ProfileChecksum;
            public long? Selection, Sets, Grids, Hyperlinks;
            public SectionVector? Up;
            public int Limit, Bytes, Requested, Resolved, Inspected, Duplicate, Unmapped, ExcludedBySampling;
            public DateTime Captured;
            public bool Sampled;
            public SectionArguments Options;
            public InterrogationProperties.Column[] Columns;
            public readonly List<InterrogationProperties.Item> Properties = new List<InterrogationProperties.Item>();
            public readonly List<Dictionary<string, object>> Rows = new List<Dictionary<string, object>>();
            public readonly Dictionary<string, object> Meta = new Dictionary<string, object>();
        }

        private readonly ModelQueryService _queries;
        private readonly SectionService _sections;
        private readonly Dictionary<string, Capture> _pages = new Dictionary<string, Capture>(StringComparer.Ordinal);

        internal InterrogationService(ModelQueryService queries, SectionService sections) { _queries = queries; _sections = sections; }

        internal Dictionary<string, object> Execute(Dictionary<string, object> payload)
        {
            return Guard(() =>
            {
                var request = new SectionArguments(payload);
                if (request.Has("cursor")) return Continue(request);
                var captured = Read(request, null);
                Analyze(captured, Budget(null, 2000));
                return Publish(captured);
            });
        }

        internal Dictionary<string, object> ExecuteJob(Dictionary<string, object> payload, JobManager.Job job, UiDispatcher dispatcher)
        {
            return Guard(() =>
            {
                var request = new SectionArguments(payload);
                if (request.Has("cursor")) return OnUi(dispatcher, () => Continue(request));
                var captured = OnUi(dispatcher, () => Read(request, job));
                job.Phasing("Analyzing captured model data.");
                Analyze(captured, Budget(job, 15000));
                if (job.CancelRequested) throw new SectionException("cancelled", "Inspection cancelled before publication.");
                return OnUi(dispatcher, () => Publish(captured));
            });
        }

        private static T OnUi<T>(UiDispatcher dispatcher, Func<T> operation)
        {
            var outcome = dispatcher.Invoke(operation, TimeSpan.FromSeconds(90));
            if (outcome.Ok) return outcome.Value;
            throw outcome.Error ?? new SectionException("dispatcher_busy", outcome.Rejection ?? "The UI dispatcher is busy.");
        }

        private static Dictionary<string, object> Guard(Func<Dictionary<string, object>> work)
        {
            try { return work(); }
            catch (SectionException error)
            {
                var result = new Dictionary<string, object> { ["error"] = error.Code, ["detail"] = error.Message,
                    ["status"] = error.Code == "cancelled" ? "cancelled" : "failed", ["complete"] = false };
                if (error.Extra != null) foreach (var pair in error.Extra) result[pair.Key] = pair.Value;
                return result;
            }
            catch (CanceledOperationException)
            {
                return new Dictionary<string, object> { ["status"] = "cancelled", ["complete"] = false,
                    ["stop_reason"] = "navisworks_cancelled" };
            }
        }

        private static Action Budget(JobManager.Job job, int ms)
        {
            var clock = Stopwatch.StartNew();
            return () =>
            {
                if (job?.CancelRequested == true)
                    throw new SectionException("cancelled", "Inspection cancelled at a work boundary.");
                if (clock.ElapsedMilliseconds > ms)
                    throw new SectionException("inspection_budget", "The inspection time budget was reached. Reduce the scope or projection.");
            };
        }

        private Capture Read(SectionArguments request, JobManager.Job job)
        {
            request.Keys("operation", "scope", "options", "columns", "granularity", "expected_document_fingerprint",
                "expected_model_revision", "limit");
            var doc = Router.RequireDocument();
            var operation = request.Choice("operation", "", Operations);
            var options = request.Has("options") ? request.Object("options") : new SectionArguments(new Dictionary<string, object>());
            ValidateOptions(operation, options);
            var fingerprint = DocumentContext.Fingerprint(doc);
            var revision = _queries.Revision.Current(doc);
            var expected = request.Text("expected_document_fingerprint", job?.DocumentFingerprint ?? "");
            if (!DocumentFingerprint.Matches(expected, fingerprint) ||
                job != null && !DocumentFingerprint.Matches(job.DocumentFingerprint, fingerprint))
                throw new SectionException("document_changed", "The active document changed before inspection.");
            if (request.Text("expected_model_revision", revision) != revision)
                throw new SectionException("model_revision_changed", "The model changed before inspection.");
            if (new[] { "schema", "hierarchy", "table", "statistics", "compare" }.Contains(operation) && !request.Has("scope"))
                throw SectionArguments.Invalid("scope", "an explicit scope");
            if ((operation == "table" || operation == "statistics") && !request.Has("granularity"))
                throw SectionArguments.Invalid("granularity", "an explicit object granularity");
            if (request.Has("columns") && !new[] { "table", "statistics", "compare", "engineering_inventory" }.Contains(operation))
                throw SectionArguments.Invalid("columns", "a table, statistics or comparison operation");
            var columns = InterrogationProperties.Columns(request, "columns", true);
            if (operation == "properties" || operation == "schema")
                columns = InterrogationProperties.Columns(options, "properties", false);
            if (operation == "links")
            {
                columns = InterrogationProperties.Columns(options, "reference_properties", false);
                if (columns.Any(column => column.Binding.Display))
                    throw SectionArguments.Invalid("reference_properties", "exact internal property bindings");
            }
            if ((operation == "table" || operation == "statistics") && columns.Length == 0)
                throw SectionArguments.Invalid("columns", "a nonempty projection");
            if (operation == "compare" && (columns.Length == 0) != options.Boolean("all_comparable", false))
                throw SectionArguments.Invalid("comparison", "columns or all_comparable");
            if (operation != "properties" && options.Choice("ancestor_mode", "direct", "direct", "nearest", "all") == "all")
                throw SectionArguments.Invalid("ancestor_mode", "direct or nearest for this operation");
            job?.Phasing("Resolving model inspection scope.");
            var check = Budget(job, job == null ? 2000 : 12000);
            NavisContext.ResetCaches();
            try
            {
                var selection = _queries.Revision.Selection;
                var sets = _queries.Revision.Sets;
                var scope = new InterrogationScope(doc, request, _queries, fingerprint, revision, check);
                var capture = new Capture
                {
                    Operation = operation, Fingerprint = fingerprint, Revision = revision, Target = job?.SessionId,
                    Selection = scope.Kind == "current_selection" || operation == "details" ? selection : (long?)null,
                    Sets = scope.Kind == "saved_sets" ? sets : (long?)null,
                    Grids = operation == "details" && options.Boolean("include_spatial_inference", false) ? _queries.Revision.Grids : (long?)null,
                    Hyperlinks = operation == "links" ? _queries.Revision.Hyperlinks : (long?)null,
                    ResultRef = scope.ResultRef, Limit = request.Int("limit", 1, 200, 50), Captured = DateTime.UtcNow,
                    Kind = scope.Kind, Granularity = scope.Granularity, Options = options, Columns = columns,
                    Requested = scope.Inputs, Resolved = scope.Items.Count, Duplicate = scope.Duplicates, Unmapped = scope.Unmapped,
                    StopReason = scope.Truncated ? "scope_limit" : null
                };
                var sample = (operation == "schema" || operation == "statistics") && options.Has("sample_size")
                    ? options.Int("sample_size", 1, InterrogationScope.MaxItems) : scope.Items.Count;
                if (operation == "schema" && scope.Kind == "sources" && !options.Has("sample_size"))
                    sample = Math.Min(sample, 500);
                capture.Sampled = sample < scope.Items.Count;
                var targets = capture.Sampled ? Sample(scope.Items, sample) : scope.Items.ToArray();
                capture.ExcludedBySampling = scope.Items.Count - targets.Length;
                if (operation == "compare" && (targets.Length < 2 || targets.Length > 50 || scope.Truncated))
                    throw SectionArguments.Invalid("scope", "2 to 50 distinct fully resolved items for comparison");
                var projected = new InterrogationProperties(options, columns);
                var mappings = operation == "details" ? InterrogationItems.Mappings(options) : Array.Empty<InterrogationProperties.Column>();
                var selected = operation == "details" ? new HashSet<ModelItem>(doc.CurrentSelection.SelectedItems) : null;
                var upNative = operation == "bounds" || operation == "engineering_inventory" ? doc.UpVector : null;
                var direction = upNative == null ? default : new SectionVector(upNative.X, upNative.Y, upNative.Z);
                var up = direction.IsFinite && direction.MaxAbs > 0 ? direction.Unit() : (SectionVector?)null;
                if (operation == "bounds")
                {
                    capture.Up = up;
                    capture.Meta["coordinates"] = SectionService.Context(doc);
                    capture.Meta["include_hidden"] = options.Boolean("include_hidden", true);
                }
                if (operation == "engineering_inventory")
                {
                    capture.Up = up;
                    capture.Meta["coordinates"] = SectionService.Context(doc);
                    capture.Meta["metres_per_document_unit"] = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
                    capture.Meta["source_models"] = doc.Models.Select(EngineeringCapture.Source).ToArray();
                }
                var boxes = new List<SectionBounds>();
                var hierarchyLimit = operation == "hierarchy" ? options.Int("max_nodes", 1, 10000, 500) : 0;
                var metadata = operation == "table" && options.Has("metadata_columns") ?
                    VisibilityTargets.Strings(options, "metadata_columns", 1, 3) : Array.Empty<string>();
                if (metadata.Any(field => !new[] { "display_name", "source_name", "model_index" }.Contains(field)))
                    throw SectionArguments.Invalid("metadata_columns", "supported model metadata columns");
                var profile = operation == "details" ? ProfileStore.Active() : null;
                capture.ProfileChecksum = profile?.Checksum;
                var vocabulary = profile == null ? null : DisciplineVocabulary.FromProfile(profile.Content);
                job?.Progress("Capturing live item data", 0, targets.Length);
                foreach (var pair in targets)
                {
                    try
                    {
                        check();
                        switch (operation)
                        {
                            case "details":
                                Add(capture, InterrogationItems.Details(doc, pair.Value, pair.Key, options, mappings, selected, _sections, vocabulary,
                                    profile?.Checksum, check));
                                break;
                            case "links":
                                Add(capture, InterrogationItems.Links(doc, pair.Value, pair.Key, options, columns, check));
                                break;
                            case "hierarchy":
                                foreach (var row in InterrogationItems.Hierarchy(doc, pair.Value, pair.Key, options, check))
                                {
                                    if (capture.Rows.Count >= hierarchyLimit)
                                        throw new SectionException("hierarchy_node_limit", "Reached the requested hierarchy node limit.");
                                    Add(capture, row);
                                }
                                break;
                            case "bounds":
                                var bounds = GetBounds(doc, pair.Value, pair.Key, options);
                                AddBounds(capture, boxes, bounds.Box, bounds.Row);
                                break;
                            case "engineering_inventory":
                                var engineering = EngineeringCapture.Item(doc, pair.Value, pair.Key, projected, columns,
                                    options.Choice("ancestor_mode", "direct", "direct", "nearest"), capture.Up, check);
                                if (options.Boolean("include_primitives", false))
                                    engineering["geometry"] = EngineeringPrimitives.Capture(doc, pair.Value, pair.Key, check);
                                Add(capture, engineering);
                                break;
                            default:
                                var captured = projected.Read(doc, pair.Value, pair.Key, check);
                                if (metadata.Length != 0)
                                {
                                    var index = NavisContext.ModelIndexFromPath(pair.Key);
                                    captured.Metadata = new Dictionary<string, object>();
                                    foreach (var field in metadata)
                                        captured.Metadata[field] = field == "display_name" ? TextLimits.Truncate(pair.Value.DisplayName, 256) :
                                            field == "source_name" ? InterrogationScope.SourceName(doc.Models[index]) : (object)index;
                                }
                                var size = captured.Observations.Sum(observation => 256L + Encoding.UTF8.GetByteCount(Json.Write(observation.Describe())));
                                if (capture.Bytes + size > CacheBytes / 2)
                                    throw new SectionException("inspection_limit", "The property capture reached its memory limit.");
                                capture.Bytes += (int)size;
                                capture.Properties.Add(captured);
                                break;
                        }
                        capture.Inspected++;
                        job?.Progress("Capturing live item data", capture.Inspected, targets.Length);
                    }
                    catch (SectionException error) when (new[] { "inspection_budget", "inspection_limit", "hierarchy_node_limit" }.Contains(error.Code))
                    {
                        capture.StopReason = error.Code;
                        break;
                    }
                }
                if (operation == "hierarchy" && capture.Rows.Any(row => Json.Bool(row, "depth_limit_reached", false)))
                    capture.Meta["depth_limited"] = true;
                if (operation == "bounds")
                    CombineBounds(capture, boxes);
                ValidateCapture(capture, doc, check, false);
                return capture;
            }
            finally { NavisContext.ResetCaches(); }
        }

        private static (SectionBounds Box, Dictionary<string, object> Row) GetBounds(Document doc, ModelItem item,
            string path, SectionArguments options)
        {
            if (item == null) throw new SectionException("unresolved_items", "A captured path no longer resolves.");
            var box = InterrogationItems.ReadBounds(doc, item, options.Boolean("include_hidden", true), out var status);
            var row = options.Choice("mode", "both", "individual", "combined", "both") == "combined" ? null :
                new Dictionary<string, object> { ["path_id"] = path, ["status"] = status,
                    ["has_own_geometry"] = item.HasGeometry, ["includes_descendant_geometry"] = true };
            return (box, row);
        }

        private static void AddBounds(Capture capture, List<SectionBounds> boxes, SectionBounds box, Dictionary<string, object> row)
        {
            if (row != null)
            {
                if (box != null)
                    foreach (var field in InterrogationItems.DescribeBounds(box, capture.Up))
                        row[field.Key] = field.Value;
                Add(capture, row);
            }
            if (box != null) boxes.Add(box);
        }

        private static void CombineBounds(Capture capture, List<SectionBounds> boxes)
        {
            if (capture.Options.Choice("mode", "both", "individual", "combined", "both") == "individual") return;
            capture.Meta["combined"] = boxes.Count == 0 ? InterrogationProperties.Status("empty") :
                InterrogationItems.DescribeBounds(SectionService.Union(boxes), capture.Up);
            capture.Meta["geometry_contributors"] = boxes.Count;
            capture.Meta["omitted_count"] = capture.Resolved - boxes.Count;
        }

        private static void ValidateOptions(string operation, SectionArguments options)
        {
            var property = new[] { "include_internal", "ancestor_mode", "max_ancestor_depth" };
            switch (operation)
            {
                case "details": options.Keys("include_context", "context_fields", "property_mappings", "include_file_reference",
                    "include_spatial_inference", "grid_system_id"); break;
                case "hierarchy": options.Keys("relationships", "max_depth", "max_nodes"); break;
                case "bounds": options.Keys("include_hidden", "mode"); break;
                case "engineering_inventory": options.Keys(property.Concat(new[] { "include_primitives" }).ToArray()); break;
                case "links": options.Keys(property.Concat(new[] { "reference_properties" }).ToArray()); break;
                case "properties": options.Keys(property.Concat(new[] { "categories", "properties" }).ToArray()); break;
                case "schema": options.Keys(property.Concat(new[] { "categories", "properties", "sample_size", "samples_per_property" }).ToArray()); break;
                case "compare": options.Keys(property.Concat(new[] { "all_comparable", "case_sensitive", "absolute_tolerance", "relative_tolerance", "baseline_path_id" }).ToArray()); break;
                case "statistics": options.Keys(property.Concat(new[] { "group_by", "metrics", "additive_columns", "average_columns",
                    "allow_overlapping_nodes", "top_values", "references_per_group", "sample_size", "whitespace_is_empty" }).ToArray()); break;
                default: options.Keys(property.Concat(new[] { "metadata_columns", "statuses", "include_display_values" }).ToArray()); break;
            }
        }

        private static KeyValuePair<string, ModelItem>[] Sample(SortedDictionary<string, ModelItem> items, int count)
        {
            // Evenly space samples over canonical federation order, including its endpoints.
            var ordered = items.ToArray();
            return Enumerable.Range(0, count).Select(i => ordered[count == 1 ? 0 : (int)((long)i * (ordered.Length - 1) / (count - 1))]).ToArray();
        }

        private static void Add(Capture capture, Dictionary<string, object> row)
        {
            var bytes = Encoding.UTF8.GetByteCount(Json.Write(row));
            if (bytes > PageBytes - 16384 || capture.Bytes + bytes * 2 + 128 > CacheBytes)
                throw new SectionException("inspection_limit", "A record or capture reached its size limit. Use a narrower projection.");
            capture.Bytes += bytes * 2 + 128;
            capture.Rows.Add(row);
        }

        private void ValidateCapture(Capture captured, Document doc, Action check, bool dependencies)
        {
            if (DocumentContext.Fingerprint(doc) != captured.Fingerprint)
                throw new SectionException("document_changed", "The document changed after inspection started.");
            if (_queries.Revision.Current(doc) != captured.Revision)
                throw new SectionException("model_revision_changed", "The model changed after inspection started.");
            if (captured.Selection.HasValue && captured.Selection.Value != _queries.Revision.Selection ||
                captured.Sets.HasValue && captured.Sets.Value != _queries.Revision.Sets ||
                captured.Grids.HasValue && captured.Grids.Value != _queries.Revision.Grids ||
                captured.Hyperlinks.HasValue && captured.Hyperlinks.Value != _queries.Revision.Hyperlinks)
                throw new SectionException("inspection_scope_changed", "The captured selection, sets, grids or hyperlinks changed.");
            if (captured.ProfileChecksum != null && captured.ProfileChecksum != ProfileStore.ActiveChecksum())
                throw new SectionException("inspection_scope_changed", "The captured project classification profile changed.");
            if (dependencies && captured.ResultRef != null)
                _queries.ValidateResult(captured.ResultRef, captured.Fingerprint, captured.Revision, check);
        }

        private static void Analyze(Capture capture, Action check)
        {
            var operation = capture.Operation;
            if (!new[] { "properties", "table", "schema", "statistics", "compare" }.Contains(operation)) return;
            var options = capture.Options;
            var mode = options.Choice("ancestor_mode", "direct", "direct", "nearest", "all");
            var columns = capture.Columns;
            var items = capture.Properties;
            var exact = !capture.Sampled && capture.StopReason == null;
            InterrogationProperties.ValidateBindings(items, columns, exact);
            if (operation == "compare" && (!exact || items.Count < 2)) return;
            var observations = items.SelectMany(item => item.Observations).GroupBy(value => value.Key)
                .OrderBy(group => group.Key.Category, StringComparer.Ordinal).ThenBy(group => group.Key.Property, StringComparer.Ordinal);
            try
            {
                if (operation == "properties")
                {
                    foreach (var item in items)
                    {
                        check();
                        if (columns.Length != 0)
                        {
                            foreach (var column in columns)
                            {
                                var row = InterrogationProperties.Cell(item, column, mode);
                                row["path_id"] = item.Path;
                                row["requested_binding"] = DescribeColumn(column);
                                Add(capture, row);
                            }
                        }
                        else foreach (var group in item.Observations.GroupBy(value => value.Key))
                        {
                            var shallow = group.Min(value => value.Depth);
                            foreach (var value in group.Where(value => mode == "all" || value.Depth == shallow))
                            {
                                check();
                                var row = value.Describe();
                                row["path_id"] = item.Path;
                                Add(capture, row);
                            }
                        }
                        if (item.UnreadableDepths.Count != 0 || item.Observations.Count == 0 && columns.Length == 0)
                            Add(capture, new Dictionary<string, object> { ["path_id"] = item.Path,
                                ["status"] = item.UnreadableDepths.Count != 0 ? "access_error" : "no_properties" });
                    }
                    return;
                }
                if (operation == "schema")
                {
                    var sampleCount = options.Int("samples_per_property", 0, 8, 3);
                    var unknownPaths = new HashSet<string>(items.Where(item => item.UnreadableDepths.Count != 0).Select(item => item.Path));
                    var occurrences = items.SelectMany(item => item.Observations.Select(value => (Item: item.Path, Value: value)))
                        .GroupBy(pair => pair.Value.Key).OrderBy(group => group.Key.Category, StringComparer.Ordinal)
                        .ThenBy(group => group.Key.Property, StringComparer.Ordinal);
                    foreach (var group in occurrences)
                    {
                        check();
                        var binding = columns.FirstOrDefault(column => InterrogationProperties.Matches(column, group.First().Value));
                        var cells = group.GroupBy(pair => pair.Item).Select(matches =>
                        {
                            var depth = matches.Min(pair => pair.Value.Depth);
                            var nearest = matches.Where(pair => pair.Value.Depth == depth).Select(pair => pair.Value).ToArray();
                            return nearest.Length == 1 ? nearest[0].Describe(binding) : InterrogationProperties.Status("multiple_values");
                        }).ToArray();
                        var row = group.First().Value.Definition();
                        var presentPaths = new HashSet<string>(group.Select(pair => pair.Item));
                        var unreadable = unknownPaths.Count(path => !presentPaths.Contains(path));
                        var types = group.Select(pair => pair.Value.NativeType).Where(type => type != null).Distinct(StringComparer.Ordinal).ToArray();
                        var labels = group.Select(pair => Json.Write(pair.Value.Definition())).Distinct(StringComparer.Ordinal).Count();
                        row["coverage"] = InterrogationAnalysis.Coverage(cells
                            .Concat(Enumerable.Repeat(InterrogationProperties.Status("access_error"), unreadable))
                            .Concat(Enumerable.Repeat(InterrogationProperties.Status("missing"), items.Count - cells.Length - unreadable)));
                        row["native_types"] = types;
                        row["observed_units"] = cells.Select(cell => Json.Str(cell, "unit")).Where(unit => unit.Length != 0).Distinct(StringComparer.Ordinal).ToArray();
                        row["conflicting_definitions"] = types.Length > 1 || labels > 1;
                        row["multiple_value_objects"] = cells.Count(cell => Json.Str(cell, "status") == "multiple_values");
                        row["examples"] = cells.Where(cell => Json.Str(cell, "status") == "available").Take(sampleCount).ToArray();
                        Add(capture, row);
                    }
                    capture.Meta["requested_bindings"] = columns.Select(column =>
                    {
                        var binding = DescribeColumn(column);
                        var cells = items.Select(item => InterrogationProperties.Cell(item, column, mode));
                        binding["coverage"] = InterrogationAnalysis.Coverage(cells);
                        return binding;
                    }).ToArray();
                    capture.Meta["coverage_denominator"] = "deduplicated_inspected_objects";
                    return;
                }
                if (operation == "compare" && columns.Length == 0)
                {
                    var definitions = observations.Select(group => group.First()).ToArray();
                    columns = definitions.Where(value => !string.IsNullOrWhiteSpace(value.Category) &&
                        !string.IsNullOrWhiteSpace(value.Property)).Select(ExactColumn).ToArray();
                    capture.Meta["unaddressable_definition_count"] = definitions.Length - columns.Length;
                }
                if (operation == "compare" && options.Has("baseline_path_id"))
                {
                    var baseline = items.FindIndex(item => item.Path == options.Text("baseline_path_id"));
                    if (baseline < 0) throw SectionArguments.Invalid("baseline_path_id", "a path in the resolved comparison scope");
                    if (baseline != 0)
                    {
                        var item = items[baseline];
                        items.RemoveAt(baseline);
                        items.Insert(0, item);
                    }
                }
                var paths = items.Select(item => item.Path).ToArray();
                var descriptions = columns.Select(column =>
                {
                    var definition = DescribeColumn(column);
                    var match = items.Where(item => ReferenceEquals(column.ForPath(item.Path), column))
                        .SelectMany(item => item.Observations).FirstOrDefault(value => InterrogationProperties.Matches(column, value));
                    definition["resolved_definition"] = match?.Definition();
                    if (column.ModelBindings != null)
                    {
                        definition["model_bindings"] = column.ModelBindings.OrderBy(pair => pair.Key).Select(pair =>
                        {
                            var model = pair.Key;
                            var configured = pair.Value;
                            var observed = items.Where(item => NavisContext.ModelIndexFromPath(item.Path) == model)
                                .SelectMany(item => item.Observations).FirstOrDefault(value =>
                                    value.Category == configured.Category && value.Property == configured.Property);
                            return new Dictionary<string, object> { ["model_index"] = model, ["category_name"] = configured.Category,
                                ["property_name"] = configured.Property, ["source_unit"] = configured.SourceUnit,
                                ["resolved_definition"] = observed?.Definition() };
                        }).ToArray();
                    }
                    return definition;
                }).ToArray();
                if (operation == "compare")
                {
                    for (var i = 0; i < columns.Length; i++)
                    {
                        check();
                        var column = columns[i];
                        var values = items.Select(item => InterrogationProperties.Cell(item, column, mode)).ToArray();
                        var comparison = InterrogationAnalysis.Compare(column.Key, paths, values, options,
                            unit => ModelPredicate.UnitScale(unit, out var dimension, out var factor)
                                ? (factor, ModelPredicate.NormalizedUnit(dimension)) : ((double, string)?)null);
                        comparison["definition"] = descriptions[i];
                        Add(capture, comparison);
                    }
                    return;
                }
                var rows = items.Select(item =>
                {
                    check();
                    return columns.Select(column => InterrogationProperties.Cell(item, column, mode)).ToArray();
                }).ToArray();
                capture.Meta["columns"] = descriptions;
                if (operation == "statistics")
                {
                    foreach (var result in InterrogationAnalysis.Statistics(paths, columns.Select(column => column.Key).ToArray(), rows, options, check))
                        Add(capture, result);
                    return;
                }
                var filters = TableFilters(options, columns);
                var display = options.Boolean("include_display_values", false);
                capture.Meta["coverage"] = Enumerable.Range(0, columns.Length)
                    .Select(i => InterrogationAnalysis.Coverage(rows.Select(row => row[i]))).ToArray();
                for (var i = 0; i < paths.Length; i++)
                {
                    check();
                    if (filters.Any(filter => !filter.Value.Contains(Json.Str(rows[i][filter.Key], "status")))) continue;
                    var row = new Dictionary<string, object> { ["path_id"] = paths[i],
                        ["cells"] = rows[i].Select(cell => CompactCell(cell, display)).ToArray() };
                    if (items[i].Metadata != null) row["metadata"] = items[i].Metadata;
                    Add(capture, row);
                }
                capture.Meta["matched_row_count"] = capture.StopReason == null ? (int?)capture.Rows.Count : null;
            }
            catch (SectionException error) when (error.Code == "inspection_limit" || error.Code == "inspection_budget")
            {
                capture.StopReason = error.Code;
            }
            finally { items.Clear(); }
        }

        private static Dictionary<string, object> CompactCell(Dictionary<string, object> cell, bool display)
        {
            var result = new Dictionary<string, object>(cell);
            foreach (var field in new[] { "category_name", "category_display_name", "property_name", "property_display_name", "provenance" })
                result.Remove(field);
            if (!display) result.Remove("display_value");
            if (Json.Str(result, "origin") == "direct")
            {
                result.Remove("origin");
                result.Remove("source_path_id");
                result.Remove("ancestor_depth");
            }
            if (result.TryGetValue("values", out var nested) && nested is Dictionary<string, object>[] values)
                result["values"] = values.Select(value => CompactCell(value, display)).ToArray();
            return result;
        }

        private static Dictionary<int, HashSet<string>> TableFilters(SectionArguments options, InterrogationProperties.Column[] columns)
        {
            var filters = new Dictionary<int, HashSet<string>>();
            if (!options.Has("statuses")) return filters;
            var raw = options.Object("statuses");
            raw.Keys(columns.Select(column => column.Key).ToArray());
            var known = new[] { "missing", "null_value", "empty", "available", "multiple_values", "invalid_value", "unsupported_type", "access_error" };
            for (var index = 0; index < columns.Length; index++)
            {
                var key = columns[index].Key;
                if (!raw.Has(key)) continue;
                var allowed = VisibilityTargets.Strings(raw, key, 1, 8);
                if (allowed.Any(status => !known.Contains(status, StringComparer.Ordinal)))
                    throw SectionArguments.Invalid("statuses", "recognized cell statuses");
                filters[index] = new HashSet<string>(allowed, StringComparer.Ordinal);
            }
            return filters;
        }

        private static InterrogationProperties.Column ExactColumn(InterrogationProperties.Observation value) =>
            new InterrogationProperties.Column
            {
                Key = Json.Write(new[] { value.Category, value.Property }),
                Binding = new ModelProperties.Binding(new SectionArguments(new Dictionary<string, object>
                    { ["category_name"] = value.Category, ["property_name"] = value.Property }))
            };

        private static Dictionary<string, object> DescribeColumn(InterrogationProperties.Column column) =>
            new Dictionary<string, object>
            {
                ["key"] = column.Key, ["category_name"] = column.Binding.Category,
                ["property_name"] = column.Binding.Property, ["name_mode"] = column.Binding.Display ? "display" : "internal",
                ["source_unit"] = column.Binding.SourceUnit
            };

        private Dictionary<string, object> Publish(Capture capture)
        {
            ValidateCapture(capture, Router.RequireDocument(), Budget(null, 2000), true);
            var id = Guid.NewGuid().ToString("N");
            var page = Page(capture, id, 0, capture.Limit);
            if (page["next_cursor"] != null)
            {
                foreach (var key in _pages.Where(pair => pair.Value.Revision != capture.Revision ||
                    DateTime.UtcNow - pair.Value.Captured > TimeSpan.FromMinutes(10)).Select(pair => pair.Key).ToArray())
                    _pages.Remove(key);
                while (_pages.Count >= 8 || _pages.Count > 0 && _pages.Values.Sum(entry => (long)entry.Bytes) + capture.Bytes > CacheBytes)
                    _pages.Remove(_pages.OrderBy(pair => pair.Value.Captured).First().Key);
                _pages[id] = capture;
            }
            return page;
        }

        private Dictionary<string, object> Continue(SectionArguments request)
        {
            request.Keys("operation", "cursor", "limit");
            var cursor = request.Text("cursor");
            var parts = cursor.Length <= 64 ? cursor.Split('.') : Array.Empty<string>();
            if (parts.Length != 2 || !_pages.TryGetValue(parts[0], out var capture) ||
                capture.Operation != request.Choice("operation", "", Operations) ||
                DateTime.UtcNow - capture.Captured > TimeSpan.FromMinutes(10) ||
                !int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out var offset) ||
                offset <= 0 || offset >= capture.Rows.Count)
                throw new SectionException("inspection_cursor_stale", "The inspection cursor expired or does not belong to this tool and session.");
            ValidateCapture(capture, Router.RequireDocument(), Budget(null, 2000), true);
            return Page(capture, parts[0], offset, request.Int("limit", 1, 200, capture.Limit));
        }

        private static Dictionary<string, object> Page(Capture captured, string id, int offset, int limit)
        {
            var complete = captured.StopReason == null;
            var result = new Dictionary<string, object>(captured.Meta)
            {
                ["status"] = complete ? "completed" : "partial", ["complete"] = complete, ["stop_reason"] = captured.StopReason,
                ["operation"] = captured.Operation, ["target_id"] = captured.Target,
                ["document_fingerprint"] = captured.Fingerprint, ["model_revision"] = captured.Revision,
                ["scope"] = captured.Kind, ["granularity"] = captured.Granularity, ["scope_candidate_count"] = captured.Requested,
                ["selection_revision"] = captured.Selection, ["sets_revision"] = captured.Sets,
                ["resolved_count"] = captured.Resolved, ["inspected_count"] = captured.Inspected,
                ["duplicate_count"] = captured.Duplicate, ["unmapped_count"] = captured.Unmapped,
                ["sampled"] = captured.Sampled, ["exhaustive"] = complete && !captured.Sampled,
                ["excluded_by_sampling"] = captured.ExcludedBySampling,
                ["sample_strategy"] = captured.Sampled ? "evenly_spaced_canonical_paths" : null,
                ["total_count"] = complete ? captured.Rows.Count : (int?)null,
                ["captured_at"] = captured.Captured.ToString("o", CultureInfo.InvariantCulture),
                ["freshness"] = "captured_snapshot"
            };
            var size = Encoding.UTF8.GetByteCount(Json.Write(result)) + 4096;
            var rows = new List<Dictionary<string, object>>();
            for (var i = offset; i < captured.Rows.Count && rows.Count < limit; i++)
            {
                var bytes = Encoding.UTF8.GetByteCount(Json.Write(captured.Rows[i])) + 2;
                if (size + bytes > PageBytes)
                {
                    if (rows.Count == 0)
                        throw new SectionException("inspection_limit", "The projected record and response metadata do not fit in one page.");
                    break;
                }
                rows.Add(captured.Rows[i]);
                size += bytes;
            }
            var next = offset + rows.Count;
            result["rows"] = rows;
            result["returned_count"] = rows.Count;
            result["next_cursor"] = next < captured.Rows.Count ? id + "." + next.ToString(CultureInfo.InvariantCulture) : null;
            return result;
        }
    }
}
