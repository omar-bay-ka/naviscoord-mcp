using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal sealed class NativeClashService
    {
        internal const string ReadRoute = "clash/native";
        internal static readonly string[] WriteRoutes = { "clash/manage_test", "clash/update_results", "clash/manage_groups", "clash/manage_rules" };
        private readonly ModelQueryService _queries;
        private readonly VisualPlans _plans = new VisualPlans();
        private readonly Dictionary<string, (DateTime? LastRun, string ModelRevision, string Definition)> _editedRules =
            new Dictionary<string, (DateTime?, string, string)>();

        internal NativeClashService(ModelQueryService queries) { _queries = queries; }

        internal Dictionary<string, object> Read(Dictionary<string, object> payload, JobManager.Job job = null)
        {
            try
            {
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("operation", "test_guid", "result_guid", "expected_document_fingerprint", "limit");
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                var data = doc.GetClash().TestsData;
                var revision = AnalysisRevision.Current(doc);
                var budget = ModelQueryService.Budget(job);
                var tests = args.Has("test_guid")
                    ? new[] { ReadRef<ClashTest>(data, args.Text("test_guid")) }
                    : Tests(data.Value.TestsRoot, budget).ToArray();
                var operation = args.Choice("operation", "tests", "tests", "results", "rules");
                var limit = args.Int("limit", 1, 5000, 2000);
                var rows = new List<Dictionary<string, object>>();
                var complete = true;
                string stop = null;
                var scale = NavisContext.MetreScale(doc);
                var cache = NavisContext.NewCache(NavisContext.BaseProperties.ToList());
                var vocabulary = DisciplineVocabulary.FromProfile(ProfileStore.Active()?.Content);
                try
                {
                    if (operation == "results" && args.Has("result_guid"))
                    {
                        var item = ReadRef<SavedItem>(data, args.Text("result_guid"));
                        if (!(item is IClashResult))
                            throw new SectionException("clash_reference_unavailable", "The GUID identifies a test or folder.");
                        var owner = item.Parent;
                        while (owner != null && !(owner is ClashTest)) owner = owner.Parent;
                        if (!(owner is ClashTest test) || args.Has("test_guid") &&
                            !string.Equals(GuidValue(test), args.Text("test_guid"), StringComparison.OrdinalIgnoreCase))
                            throw new SectionException("wrong_clash_test", "The result does not belong to the requested test.");
                        rows.Add(DescribeResult(doc, test, item, scale, cache, vocabulary));
                    }
                    else foreach (var test in tests)
                    {
                        budget();
                        if (operation == "tests" || operation == "rules")
                        {
                            if (rows.Count == limit) { complete = false; stop = "row_limit"; break; }
                            rows.Add(DescribeTest(doc, test, scale, budget));
                            continue;
                        }
                        foreach (var result in Descendants(test, budget))
                        {
                            if (rows.Count == limit) { complete = false; stop = "row_limit"; break; }
                            rows.Add(DescribeResult(doc, test, result, scale, cache, vocabulary));
                        }
                        if (!complete) break;
                    }
                }
                catch (SectionException error) when (error.Code == "search_budget" || error.Code == "clash_tree_limit")
                {
                    complete = false;
                    stop = error.Code;
                }
                finally { NavisContext.ResetCaches(); }
                if (!Equals(doc, Router.RequireDocument()) || revision != AnalysisRevision.Current(doc))
                    throw new SectionException("clash_revision_changed", "Clash data changed during capture.");
                return new Dictionary<string, object>
                {
                    ["status"] = complete ? "completed" : "partial", ["exhaustive"] = complete, ["stop_reason"] = stop,
                    ["document_fingerprint"] = fingerprint, ["analysis_revision"] = revision,
                    ["model_revision"] = _queries.Revision.Current(doc), ["distance_unit"] = "m", ["rows"] = rows,
                };
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        private static IEnumerable<ClashTest> Tests(GroupItem parent, Action check)
        {
            foreach (var item in Descendants(parent, check))
            {
                if (item is ClashTest test) yield return test;
            }
        }

        private static IEnumerable<SavedItem> Descendants(GroupItem parent, Action check, int depth = 0)
        {
            if (depth >= 128) throw new SectionException("clash_tree_limit", "The clash tree is too deep.");
            foreach (var item in parent.Children)
            {
                check();
                yield return item;
                if (item is GroupItem group)
                    foreach (var child in Descendants(group, check, depth + 1))
                        yield return child;
            }
        }

        internal static T ReadRef<T>(DocumentClashTests data, string reference) where T : SavedItem
        {
            if (!Guid.TryParse(reference, out var guid) || guid == Guid.Empty)
                throw SectionArguments.Invalid("guid", "a nonempty native clash GUID");
            var candidates = Descendants(data.Value.TestsRoot, ModelQueryService.Budget())
                .Where(item => item.Guid == guid).Take(2).ToArray();
            if (candidates.Length != 1 || !(candidates[0] is T typed))
                throw new SectionException("clash_reference_unavailable", "The GUID does not uniquely identify the requested native item type.");
            return typed;
        }

        private Dictionary<string, object> DescribeTest(Document doc, ClashTest test, double scale, Action check)
        {
            var counts = new Dictionary<string, int>();
            foreach (var result in Descendants(test, check).OfType<ClashResult>())
            {
                var status = result.Status.ToString();
                counts[status] = counts.TryGetValue(status, out var count) ? count + 1 : 1;
            }
            var context = new SpatialService.QueryContext(_queries, new SectionArguments(new Dictionary<string, object>()), null, check);
            var row = new Dictionary<string, object>
            {
                ["kind"] = "test", ["name"] = test.DisplayName, ["guid"] = GuidValue(test),
                ["folder_path"] = ParentNames(test, doc.GetClash().TestsData.Value.TestsRoot),
                ["type"] = test.TestType.ToString(), ["tolerance_m"] = test.Tolerance * scale,
                ["simulation_type"] = test.SimulationType.ToString(),
                ["simulation_step_s"] = test.SimulationType == SimulationType.None ? (double?)null : test.SimulationStep,
                ["animator_reference"] = test.AnimatorSimulation == null || test.AnimatorSimulation.IsNull
                    ? null : test.AnimatorSimulation.SavedItemId,
                ["native_status"] = test.Status.ToString(), ["last_run"] = test.LastRun?.ToString("o", CultureInfo.InvariantCulture),
                ["freshness"] = test.Status.ToString() == "Complete" && test.LastRun.HasValue ? "host_reports_complete" : "not_current",
                ["counts_by_status"] = counts.ToDictionary(pair => pair.Key, pair => (object)pair.Value),
                ["selection_a"] = DescribeSelection(doc, test.SelectionA, context),
                ["selection_b"] = DescribeSelection(doc, test.SelectionB, context), ["rules"] = DescribeRules(test),
                ["priority"] = Member(test, "Priority"), ["default_assignee"] = AssigneeName(Member(test, "DefaultAssignee"))
            };
            if (_editedRules.TryGetValue(RuleTrackingKey(doc, test), out var changed))
            {
                var verifiedRun = test.Status.ToString() == "Complete" && test.LastRun.HasValue &&
                    test.LastRun != changed.LastRun && changed.ModelRevision == _queries.Revision.Current(doc) &&
                    changed.Definition == Definition(row);
                row["freshness"] = verifiedRun ? "rerun_after_rule_edit_verified" : "stale_after_rule_edit";
            }
            return row;
        }

        private static string RuleTrackingKey(Document doc, ClashTest test) =>
            DocumentContext.Fingerprint(doc) + "/" + test.Guid.ToString("D");

        private static string Definition(Dictionary<string, object> row) =>
            CanonicalPayload.Hash(new[] { row["type"], row["tolerance_m"], row["selection_a"], row["selection_b"], row["rules"],
                row["simulation_type"], row["simulation_step_s"], row["animator_reference"] });

        private static object DescribeSelection(Document doc, ClashSelection side, SpatialService.QueryContext context)
        {
            var selection = side.Selection;
            var references = new List<object>();
            if (selection.HasSelectionSources)
                foreach (var source in selection.SelectionSources)
                {
                    context.Check();
                    var item = doc.SelectionSets.ResolveSelectionSource(source);
                    var entry = item == null ? new Dictionary<string, object> { ["status"] = "unresolved" } :
                        SavedSetService.Describe(item);
                    if (item is SelectionSet set && set.HasSearch)
                        entry["definition"] = NativeSetSearch.Describe(set.Search, context);
                    else if (item == null && source.TryGetSearch(doc) is Search search)
                        entry["definition"] = NativeSetSearch.Describe(search, context);
                    references.Add(entry);
                }
            var paths = new List<string>();
            if (selection.HasExplicitSelection)
                foreach (var item in selection.ExplicitSelection)
                {
                    if (paths.Count >= 10000) break;
                    paths.Add(context.Path(item));
                }
            return new Dictionary<string, object>
            {
                ["primitive_types"] = side.PrimitiveTypes.ToString(), ["self_intersect"] = side.SelfIntersect,
                ["saved_sources"] = references, ["explicit_paths"] = paths,
                ["explicit_count"] = selection.HasExplicitSelection ? selection.ExplicitSelection.Count : 0,
            };
        }

        private static object[] DescribeRules(ClashTest test) => test.IgnoreRules.Select((rule, index) => (object)
            new Dictionary<string, object>
            {
                ["index"] = index, ["name"] = rule.DisplayName, ["enabled"] = rule.IsEnabled,
                ["rule_ref"] = CanonicalPayload.Hash(new object[] { test.Guid.ToString("D"), index, rule.DisplayName, rule.GetType().FullName }),
                ["implemented"] = rule.IsImplemented, ["all_parameters_set"] = rule.AllParamsAreSet,
                ["parameter_editing_supported"] = false,
            }).ToArray();

        private static string[] ParentNames(SavedItem item, GroupItem root)
        {
            var names = new List<string>();
            for (var parent = item.Parent; parent != null && !Equals(parent, root) && parent.Guid != root.Guid &&
                names.Count < 128; parent = parent.Parent)
                if (parent is FolderItem) names.Add(parent.DisplayName);
            names.Reverse();
            return names.ToArray();
        }

        private static string GuidValue(SavedItem item) => item == null || item.Guid == Guid.Empty ? null : item.Guid.ToString("D");

        private static object Member(object item, string name) => item?.GetType().GetProperty(name)?.GetValue(item);

        private static string AssigneeName(object assignee) => assignee as string ?? Member(assignee, "DisplayName") as string;

        private static object[] Comments(CommentCollection collection) => collection.Select(comment => (object)
            ReviewService.CommentRow(comment)).ToArray();

        private static Dictionary<string, object> DescribeResult(Document doc, ClashTest test, SavedItem item, double scale,
            NodePropertyCache<ModelItem> cache, DisciplineVocabulary vocabulary)
        {
            var result = (IClashResult)item;
            var row = item is ClashResult leaf ? Router.DescribeClash(doc, test, leaf, scale, NavisContext.BaseProperties.ToList(), cache) :
                new Dictionary<string, object>
                {
                    ["status"] = result.Status.ToString(), ["point"] = NavisContext.ToMetres(result.Center, scale),
                    ["distance_m"] = result.Distance * scale, ["test_type"] = test.TestType.ToString()
                };
            row["kind"] = item is ClashResultGroup ? "group" : "result";
            row["guid"] = GuidValue(item);
            row["name"] = item.DisplayName;
            row["test_guid"] = GuidValue(test);
            row["test_name"] = test.DisplayName;
            row["simulation_type"] = result.SimulationType?.ToString();
            row["test_simulation_type"] = test.SimulationType.ToString();
            row["simulation_name"] = result.SimulationName;
            row["simulation_start"] = result.SimulationStartTime?.ToString("o", CultureInfo.InvariantCulture);
            row["simulation_end"] = result.SimulationEndTime?.ToString("o", CultureInfo.InvariantCulture);
            row["simulation_timing_status"] = result.SimulationStartTime.HasValue || result.SimulationEndTime.HasValue
                ? "host_reported" : "unavailable";
            row["simulation_varies"] = result.SimulationTypeVaries || result.SimulationEventNameVaries;
            row["test_native_status"] = test.Status.ToString();
            row["test_last_run"] = test.LastRun?.ToString("o", CultureInfo.InvariantCulture);
            row["group_guid"] = item.Parent is ClashResultGroup group ? GuidValue(group) : null;
            row["comments"] = Comments(result.Comments);
            row["assignee"] = AssigneeName(result.AssignedTo);
            row["priority"] = Member(result, "Priority");
            row["description"] = result.Description;
            foreach (var side in new[] { "a", "b" })
                if (row.TryGetValue(side, out var value) && value is Dictionary<string, object> element)
                {
                    var token = vocabulary.TokenIn(Json.Str(element, "source_file"));
                    if (token != DisciplineVocabulary.Unknown)
                        element["discipline"] = vocabulary.Canonical(token);
                }
            if (item is ClashResultGroup resultGroup)
                row["child_count"] = resultGroup.Children.Count;
            return row;
        }

        internal Dictionary<string, object> Mutate(string route, Dictionary<string, object> payload)
        {
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var refusal = WriteHandlers.MutationPreflight(route, payload);
                if (refusal != null) return refusal;
                var args = new SectionArguments(payload);
                var dryRun = args.Boolean("dry_run", true);
                args.Keys("dry_run", "expected_document_fingerprint", "idempotency_key", "target_id",
                    dryRun ? "request" : "plan_id");
                var doc = Router.RequireDocument();
                var data = doc.GetClash().TestsData;
                var planId = dryRun ? "" : args.Text("plan_id");
                var key = dryRun ? "" : args.Text("idempotency_key");
                if (!dryRun && VisualPlans.Replay(route, fingerprint, fingerprint, planId, key, out var replay)) return replay;
                var raw = dryRun ? args.Raw("request") : _plans.Spec(planId, route, fingerprint);
                var operations = SectionArguments.Object(raw, "request");
                var revision = new[] { AnalysisRevision.Current(doc), _queries.Revision.Current(doc) };
                var operation = route == "clash/manage_test" ? TestPlan(doc, data, operations) :
                    route == "clash/update_results" ? ResultPlan(doc, data, operations, raw) :
                    route == "clash/manage_groups" ? GroupPlan(data, operations) : RulePlan(doc, data, operations);
                object evidence = new object[] { revision, operation.Preview };
                var info = operation.Preview;
                info["visual_scope"] = fingerprint;
                if (dryRun)
                {
                    info["plan_id"] = _plans.Add(route, fingerprint, raw, evidence);
                    return WriteHandlers.Sealed(route, payload, info, operation.Count, 0, 0, VerificationSources.NotApplicable, true);
                }
                _plans.Consume(planId, route, fingerprint, evidence);
                info["plan_id"] = planId;
                int applied;
                try { applied = operation.Apply(info); }
                catch (Exception error)
                {
                    var failure = WriteHandlers.Refusal(route, error is SectionException section ? section.Code : "native_clash_edit_failed",
                        fingerprint, error.GetBaseException().Message);
                    failure["plan_id"] = planId;
                    failure["visual_scope"] = fingerprint;
                    failure["state_after_failure"] = "reread_required";
                    IdempotencyLedger.Remember(key, failure);
                    return failure;
                }
                var response = WriteHandlers.Sealed(route, payload, info, operation.Count, applied, applied,
                    VerificationSources.DocumentReread);
                IdempotencyLedger.Remember(key, response);
                return response;
            }
            catch (SectionException error) { return WriteHandlers.Refusal(route, error.Code, fingerprint, error.Message); }
        }

        private sealed class Plan
        {
            internal int Count = 1;
            internal Dictionary<string, object> Preview;
            internal Func<Dictionary<string, object>, int> Apply;
        }

        private Plan TestPlan(Document doc, DocumentClashTests data, SectionArguments args)
        {
            args.Keys("operation", "test_guid", "name", "type", "tolerance_m", "first", "second", "expected_model_revision",
                "primitives_a", "primitives_b", "confirm_result_loss", "folder_guid", "simulation_type", "simulation_step_s");
            var op = args.Choice("operation", "", "create", "edit", "rename", "duplicate", "move", "delete", "reset", "compact");
            var test = op == "create" ? null : ReadRef<ClashTest>(data, args.Text("test_guid"));
            var fields = new[] { "name", "type", "tolerance_m", "first", "second", "primitives_a", "primitives_b",
                "simulation_type", "simulation_step_s" };
            var specific = op == "create" || op == "duplicate" ? fields.Concat(new[] { "folder_guid" }) :
                op == "edit" ? fields.AsEnumerable() : op == "rename" ? new[] { "name" } :
                op == "move" ? new[] { "folder_guid" } : Array.Empty<string>();
            if (fields.Concat(new[] { "folder_guid" }).Any(field => args.Has(field) && !specific.Contains(field)))
                throw SectionArguments.Invalid("request", "only the fields relevant to the requested operation");
            if ((op == "rename" || op == "duplicate") && !args.Has("name"))
                throw SectionArguments.Invalid("name", "the requested destination name");
            var id = GuidValue(test);
            var scale = NavisContext.MetreScale(doc);
            var before = test == null ? null : DescribeTest(doc, test, scale, ModelQueryService.Budget());
            var targetFolder = args.Has("folder_guid") ? (GroupItem)ReadRef<FolderItem>(data, args.Text("folder_guid")) :
                op == "move" ? data.Value.TestsRoot : test?.Parent ?? data.Value.TestsRoot;
            var root = data.Value.TestsRoot;
            var folderId = Equals(targetFolder, root) || targetFolder.Guid == root.Guid ? null : GuidValue(targetFolder);
            var testName = args.Text("name", test?.DisplayName ?? "");
            var loss = test != null && Router.CountResults(test) > 0 && new[] { "edit", "delete", "reset", "compact" }.Contains(op);
            if (testName.Length == 0) throw SectionArguments.Invalid("name", "a nonempty test name");
            if (new[] { "create", "duplicate", "rename", "move" }.Contains(op) &&
                targetFolder.Children.OfType<ClashTest>().Any(other => other.Guid != test?.Guid &&
                    string.Equals(other.DisplayName, testName, StringComparison.OrdinalIgnoreCase)))
                throw new SectionException("duplicate_test_name", "The destination already has a test with this name.");
            var type = args.Has("type") ? args.Choice("type", "", "Hard", "HardConservative", "Clearance", "Duplicate") :
                test?.TestType.ToString() ?? "Hard";
            if (op == "create" && type == "Clearance" && !args.Has("tolerance_m"))
                throw SectionArguments.Invalid("tolerance_m", "an explicit clearance threshold in metres");
            var tolerance = args.Has("tolerance_m") ? args.Number("tolerance_m") / scale : test?.Tolerance ?? 0;
            var simulation = args.Has("simulation_type") ? (SimulationType)Enum.Parse(typeof(SimulationType),
                args.Choice("simulation_type", "", "None", "Timeliner")) : test?.SimulationType ?? SimulationType.None;
            var step = args.Number("simulation_step_s", test?.SimulationStep ?? 0);
            if ((args.Has("simulation_step_s") && simulation != SimulationType.Timeliner) ||
                (simulation == SimulationType.Timeliner && step <= 0))
                throw SectionArguments.Invalid("simulation_step_s", "a positive TimeLiner simulation interval in seconds");
            if (tolerance < 0) throw SectionArguments.Invalid("tolerance_m", "a nonnegative distance");
            var expectedModel = args.Text("expected_model_revision", "");
            var first = args.Has("first") ? Selection(doc, args.Raw("first"), expectedModel) : null;
            var second = args.Has("second") ? Selection(doc, args.Raw("second"), expectedModel) : null;
            if (op == "duplicate" && string.Equals(testName, test.DisplayName, StringComparison.OrdinalIgnoreCase) &&
                Equals(test.Parent, targetFolder))
                throw new SectionException("duplicate_test_name", "Provide a unique name for the duplicate.");
            if (op == "create" && (first == null || second == null))
                throw SectionArguments.Invalid("selection", "both clash selections");
            var confirm = args.Boolean("confirm_result_loss", false);
            return new Plan
            {
                Preview = new Dictionary<string, object> { ["operation"] = op, ["test_before"] = before, ["name"] = testName,
                    ["test_guid"] = id, ["destination_folder_guid"] = folderId, ["tolerance_m"] = tolerance * scale,
                    ["type"] = type, ["simulation_type"] = simulation.ToString(),
                    ["simulation_step_s"] = simulation == SimulationType.None ? (double?)null : step,
                    ["changes_may_discard_results"] = loss, ["result_loss_confirmed"] = confirm,
                    ["explicit_membership_a"] = first?.Explicit, ["explicit_membership_b"] = second?.Explicit,
                    ["saved_sources_a"] = first?.Sources, ["saved_sources_b"] = second?.Sources },
                Apply = reply =>
                {
                    if (loss && !confirm)
                        throw new SectionException("result_loss_confirmation_required", "Preview again with explicit authorization for the listed result risk.");
                    if (op == "rename") data.TestsEditDisplayName(test, testName);
                    if (op == "delete") data.TestsRemove(test);
                    if (op == "reset") data.TestsClearResults(test);
                    if (op == "compact") data.TestsCompactTest(test);
                    if (op == "move" && !Equals(test.Parent, targetFolder))
                        data.TestsMove(test.Parent, ItemIndex(test.Parent, test), targetFolder, targetFolder.Children.Count);
                    if (op == "create" || op == "duplicate" || op == "edit")
                    {
                        using (var copy = test == null ? new ClashTest() : (ClashTest)test.CreateCopyWithoutChildren())
                        {
                            copy.DisplayName = testName;
                            copy.TestType = (ClashTestType)Enum.Parse(typeof(ClashTestType), type);
                            copy.Tolerance = tolerance;
                            if (args.Has("simulation_type")) copy.SimulationType = simulation;
                            if (args.Has("simulation_step_s")) copy.SimulationStep = step;
                            CopySelection(doc, copy.SelectionA, first);
                            CopySelection(doc, copy.SelectionB, second);
                            if (args.Has("primitives_a")) copy.SelectionA.PrimitiveTypes = PrimitiveFlags(args, "primitives_a");
                            if (args.Has("primitives_b")) copy.SelectionB.PrimitiveTypes = PrimitiveFlags(args, "primitives_b");
                            if (op == "edit") data.TestsEditTestFromCopy(test, copy);
                            else data.TestsAddCopy(targetFolder, copy);
                        }
                    }
                    var liveFolder = folderId == null ? data.Value.TestsRoot : ReadRef<FolderItem>(data, folderId);
                    var live = op == "create" || op == "duplicate" ? liveFolder.Children.OfType<ClashTest>().SingleOrDefault(t => t.DisplayName == testName) :
                        data.ResolveGuid(Guid.Parse(id)) as ClashTest;
                    reply["test_after"] = live == null ? null : DescribeTest(doc, live, scale, ModelQueryService.Budget());
                    if (op == "delete") return live == null ? 1 : 0;
                    if (live == null) return 0;
                    if (op == "reset") return Router.CountResults(live) == 0 ? 1 : 0;
                    if (op == "compact") return Router.EnumerateResults(live).Any(r => r.Status.ToString() == "Resolved") ? 0 : 1;
                    if (op == "move") return Equals(live.Parent, liveFolder) ? 1 : 0;
                    return live.DisplayName == testName && live.TestType.ToString() == type && Math.Abs(live.Tolerance - tolerance) < 1e-9 &&
                        live.SimulationType == simulation && (simulation != SimulationType.Timeliner || Math.Abs(live.SimulationStep - step) < 1e-9) &&
                        SelectionMatches(doc, live.SelectionA, first, args, "primitives_a") &&
                        SelectionMatches(doc, live.SelectionB, second, args, "primitives_b") ? 1 : 0;
                }
            };
        }

        private static int ItemIndex(GroupItem parent, SavedItem item)
        {
            for (var index = 0; index < parent.Children.Count; index++)
                if (Equals(parent.Children[index], item)) return index;
            throw new SectionException("clash_tree_changed", "The native item moved before the operation.");
        }

        private sealed class Input
        {
            internal string[] Sources, Explicit;
        }

        private Input Selection(Document doc, object rawScope, string expectedModel)
        {
            var scope = SectionArguments.Object(rawScope, "scope");
            var kind = scope.Text("kind");
            if (kind == "search")
            {
                var context = new SpatialService.QueryContext(_queries, new SectionArguments(new Dictionary<string, object>()), null);
                using (var search = NativeSetSearch.Build(context, scope))
                {
                    var paths = new HashSet<string>(StringComparer.Ordinal);
                    foreach (var item in search.FindIncremental(doc, false))
                    {
                        paths.Add(context.Path(item));
                        if (paths.Count > InterrogationScope.MaxItems)
                            throw new SectionException("incomplete_clash_selection", "The query exceeded the explicit membership budget.");
                    }
                    if (paths.Count == 0)
                        throw new SectionException("empty_clash_selection", "The native query matched no items.");
                    return new Input { Explicit = paths.OrderBy(path => path, SelectionHierarchy.PathOrder).ToArray() };
                }
            }
            if (kind == "saved_sets")
            {
                scope.Keys("kind", "sets");
                var sets = scope.Array("sets", 1, 64).Select(raw => VisibilityTargets.ResolveSet(doc, SectionArguments.Object(raw, "sets"))).ToArray();
                return new Input { Sources = sets.Select(GuidValue).ToArray() };
            }
            var revision = _queries.Revision.Current(doc);
            if (kind == "paths" && expectedModel != revision)
                throw new SectionException("model_revision_changed", "Explicit paths require their captured model revision.");
            var request = new SectionArguments(new Dictionary<string, object>
            {
                ["scope"] = rawScope, ["expected_model_revision"] = revision,
                ["expected_document_fingerprint"] = DocumentContext.Fingerprint(doc), ["granularity"] = "node"
            });
            var resolved = new InterrogationScope(doc, request, _queries, DocumentContext.Fingerprint(doc), revision, ModelQueryService.Budget());
            if (resolved.Truncated || resolved.Unmapped != 0 || resolved.Items.Count == 0)
                throw new SectionException("incomplete_clash_selection", "Both clash selections must resolve completely and contain items.");
            return new Input { Explicit = resolved.Items.Keys.ToArray() };
        }

        private static void CopySelection(Document doc, ClashSelection side, Input input)
        {
            if (input == null) return;
            if (input.Sources != null)
            {
                using (var sources = new SelectionSourceCollection())
                {
                    foreach (var id in input.Sources)
                    {
                        var item = doc.SelectionSets.ResolveGuid(Guid.Parse(id));
                        sources.Add(doc.SelectionSets.CreateSelectionSource(item));
                    }
                    side.Selection.CopyFrom(sources);
                }
                return;
            }
            using (var items = new ModelItemCollection())
            {
                foreach (var path in input.Explicit) items.Add(NavisContext.Resolve(doc, path));
                side.Selection.CopyFrom(items);
            }
        }

        private static PrimitiveTypes PrimitiveFlags(SectionArguments args, string key)
        {
            var choices = VisibilityTargets.Strings(args, key, 1, 3);
            PrimitiveTypes flags = 0;
            foreach (var choice in choices)
            {
                if (!new[] { "Triangles", "Lines", "Points" }.Contains(choice) ||
                    !Enum.TryParse(choice, true, out PrimitiveTypes value)) throw SectionArguments.Invalid(key, "triangle, line or point flags");
                flags |= value;
            }
            return flags;
        }

        private static bool SelectionMatches(Document doc, ClashSelection live, Input input, SectionArguments args, string key)
        {
            if (args.Has(key) && live.PrimitiveTypes != PrimitiveFlags(args, key)) return false;
            if (input == null) return true;
            if (input.Sources != null)
                return new HashSet<string>(WriteHandlers.SourceGuids(doc, live), StringComparer.OrdinalIgnoreCase).SetEquals(input.Sources);
            return live.Selection.HasExplicitSelection &&
                new HashSet<string>(live.Selection.ExplicitSelection.Select(item => NavisContext.PathId(doc, item))).SetEquals(input.Explicit);
        }

        private static Plan ResultPlan(Document doc, DocumentClashTests data, SectionArguments args, object patch)
        {
            args.Keys("result_guids", "status", "name", "description", "comment", "priority", "assignee",
                "unassign", "apply_to_group_children", "confirm_disposition");
            var selected = VisibilityTargets.Strings(args, "result_guids", 1, 256);
            var ids = new HashSet<Guid>();
            foreach (var reference in selected)
            {
                var item = ReadRef<SavedItem>(data, reference);
                if (item is ClashResult result) ids.Add(result.Guid);
                else if (item is ClashResultGroup group && args.Boolean("apply_to_group_children", false))
                {
                    foreach (var leaf in Router.EnumerateResults(group)) ids.Add(leaf.Guid);
                }
                else throw new SectionException("group_propagation_required", "Explicitly request propagation to a group's child results.");
            }
            if (ids.Contains(Guid.Empty) || ids.Count > 256)
                throw SectionArguments.Invalid("result_guids", "no more than 256 uniquely identified leaf results");
            var status = args.Has("status") ? args.Choice("status", "", Enum.GetNames(typeof(ClashResultStatus))) : null;
            var disposition = status == "Approved" || status == "Resolved";
            if (!new[] { "status", "name", "description", "comment", "priority", "assignee", "unassign" }.Any(args.Has))
                throw SectionArguments.Invalid("patch", "at least one explicit result edit");
            if (args.Has("priority") && ResultEditMethod("TestsEditResultPriority") == null ||
                (args.Has("assignee") || args.Boolean("unassign", false)) && ResultEditMethod("TestsEditResultAssignedTo") == null)
                throw new SectionException("unsupported_clash_attribute", "The requested assignment or priority edit is unavailable in this host.");
            var description = args.Has("description") ? args.Raw("description") as string : null;
            if (args.Has("description") && description == null)
                throw SectionArguments.Invalid("description", "text");
            return new Plan
            {
                Count = ids.Count,
                Preview = new Dictionary<string, object> { ["affected_guids"] = ids.Select(id => id.ToString("D")).ToArray(),
                    ["group_propagation"] = "selected_leaf_results", ["patch"] = patch, ["requires_explicit_disposition"] = disposition },
                Apply = reply =>
                {
                    if (disposition && !args.Boolean("confirm_disposition", false))
                        throw new SectionException("disposition_confirmation_required", "Explicitly authorize approval or resolution in the preview.");
                    var errors = new List<object>();
                    var verified = 0;
                    foreach (var id in ids)
                    {
                        try
                        {
                            ClashResult Live() => data.ResolveGuid(id) as ClashResult ??
                                throw new SectionException("clash_reference_unavailable", "The native result is no longer available.");
                            var beforeComments = Live().Comments.Count;
                            if (status != null) WriteHandlers.EditResultStatus(data, Live(), (ClashResultStatus)Enum.Parse(typeof(ClashResultStatus), status));
                            if (args.Has("name")) data.TestsEditDisplayName(Live(), args.Text("name"));
                            if (description != null) data.TestsEditResultDescription(Live(), description);
                            if (args.Has("priority")) InvokeResultProperty(data, "TestsEditResultPriority", Live(), args.Int("priority", 0, int.MaxValue));
                            if (args.Has("assignee") || args.Boolean("unassign", false))
                                InvokeResultProperty(data, "TestsEditResultAssignedTo", Live(), args.Text("assignee", ""));
                            if (args.Has("comment"))
                            {
                                using (var comments = new CommentCollection())
                                {
                                    foreach (var comment in Live().Comments) comments.Add(comment);
                                    using (var comment = doc.CreateCommentWithUniqueId(args.Text("comment"), CommentStatus.New))
                                        comments.Add(comment);
                                    data.TestsEditResultComments(Live(), comments);
                                }
                            }
                            var reread = Live();
                            if ((status == null || reread.Status.ToString() == status)
                                && (!args.Has("name") || reread.DisplayName == args.Text("name"))
                                && (description == null || reread.Description == description)
                                && (!args.Has("priority") || Equals(Member(reread, "Priority"), args.Int("priority", 0, int.MaxValue)))
                                && (!args.Has("assignee") && !args.Boolean("unassign", false) ||
                                    (AssigneeName(reread.AssignedTo) ?? "") == args.Text("assignee", ""))
                                && (!args.Has("comment") || reread.Comments.Count == beforeComments + 1 &&
                                    reread.Comments.Any(comment => comment.Body == args.Text("comment"))))
                                verified++;
                            else errors.Add(new Dictionary<string, object> { ["guid"] = id.ToString("D"), ["error"] = "reread_mismatch" });
                        }
                        catch (Exception error)
                        {
                            errors.Add(new Dictionary<string, object>
                            {
                                ["guid"] = id.ToString("D"), ["error"] = error.GetBaseException().Message,
                                ["state_after_failure"] = "reread_required"
                            });
                        }
                    }
                    reply["unverified_results"] = errors;
                    return verified;
                }
            };
        }

        private static void InvokeResultProperty(DocumentClashTests data, string operation, ClashResult result, object value)
        {
            var method = ResultEditMethod(operation);
            if (method == null) throw new SectionException("unsupported_clash_attribute", operation + " is unavailable on this host.");
            var valueType = method.GetParameters()[1].ParameterType;
            if (value is string text && valueType != typeof(string))
                value = text.Length == 0 ? Activator.CreateInstance(valueType) : Activator.CreateInstance(valueType, text);
            method.Invoke(data, new[] { result, value });
        }

        private static System.Reflection.MethodInfo ResultEditMethod(string name) =>
            typeof(DocumentClashTests).GetMethods().SingleOrDefault(method => method.Name == name && method.GetParameters().Length == 2);

        private Plan RulePlan(Document doc, DocumentClashTests data, SectionArguments args)
        {
            args.Keys("test_guid", "rule_index", "enabled", "expected_rule_ref");
            var test = ReadRef<ClashTest>(data, args.Text("test_guid"));
            var id = test.Guid;
            var index = args.Int("rule_index", 0, Math.Max(0, test.IgnoreRules.Count - 1));
            if (index >= test.IgnoreRules.Count || !test.IgnoreRules[index].IsImplemented)
                throw new SectionException("unsupported_clash_rule", "The selected native rule is unavailable or unimplemented.");
            var previous = test.LastRun;
            var ruleRef = Json.Str((Dictionary<string, object>)DescribeRules(test)[index], "rule_ref");
            if (args.Has("expected_rule_ref") && args.Text("expected_rule_ref") != ruleRef)
                throw new SectionException("clash_rule_changed", "The native exclusion identity changed.");
            var enabled = args.Boolean("enabled", false);
            var alreadyEnabled = test.IgnoreRules[index].IsEnabled == enabled;
            return new Plan
            {
                Preview = new Dictionary<string, object> { ["test_guid"] = id.ToString("D"), ["rule_index"] = index,
                    ["rule_name"] = test.IgnoreRules[index].DisplayName, ["previous_enabled"] = test.IgnoreRules[index].IsEnabled,
                    ["rule_ref"] = ruleRef, ["enabled"] = enabled, ["result_freshness_may_change"] = !alreadyEnabled,
                    ["native_operations"] = new[] { "inspect", "toggle" } },
                Apply = reply =>
                {
                    if (!alreadyEnabled)
                    {
                        using (var copy = (ClashTest)test.CreateCopyWithoutChildren())
                        {
                            copy.IgnoreRules[index].IsEnabled = enabled;
                            data.TestsEditTestFromCopy(test, copy);
                        }
                    }
                    var live = data.ResolveGuid(id) as ClashTest;
                    if (live == null) return 0;
                    var verified = live.IgnoreRules.Count > index && live.IgnoreRules[index].IsEnabled == enabled;
                    var observed = DescribeTest(doc, live, NavisContext.MetreScale(doc), ModelQueryService.Budget());
                    if (verified && !alreadyEnabled)
                    {
                        if (_editedRules.Count >= 512) _editedRules.Remove(_editedRules.Keys.First());
                        _editedRules[RuleTrackingKey(doc, live)] = (previous, _queries.Revision.Current(doc), Definition(observed));
                        observed["freshness"] = "stale_after_rule_edit";
                    }
                    reply["test_after"] = observed;
                    return verified ? 1 : 0;
                }
            };
        }

        private static Plan GroupPlan(DocumentClashTests data, SectionArguments args)
        {
            args.Keys("operation", "test_guid", "group_guid", "destination_group_guid", "name", "result_guids");
            var op = args.Choice("operation", "", "create", "rename", "move", "merge", "split", "ungroup", "remove");
            var test = ReadRef<ClashTest>(data, args.Text("test_guid"));
            var testId = test.Guid;
            var group = args.Has("group_guid") ? ReadRef<ClashResultGroup>(data, args.Text("group_guid")) : null;
            var destination = args.Has("destination_group_guid") ? ReadRef<ClashResultGroup>(data, args.Text("destination_group_guid")) : null;
            if (group != null && !Equals(group.Parent, test) || destination != null && !Equals(destination.Parent, test))
                throw new SectionException("wrong_clash_test", "Groups must be direct children of the specified test.");
            if (new[] { "rename", "merge", "split", "ungroup", "remove" }.Contains(op) && group == null ||
                op == "merge" && (destination == null || Equals(group, destination)))
                throw SectionArguments.Invalid("group", "explicit source and destination groups for the selected operation");
            var creates = op == "create" || op == "split";
            var name = creates || op == "rename" ? args.Text("name") : null;
            if (name != null && test.Children.OfType<ClashResultGroup>().Any(other => other.Guid != group?.Guid &&
                string.Equals(other.DisplayName, name, StringComparison.OrdinalIgnoreCase)))
                throw new SectionException("duplicate_group_name", "The test already has a group with this name.");
            var selected = args.Has("result_guids") ? VisibilityTargets.Strings(args, "result_guids", 1, 256) :
                new[] { "merge", "ungroup", "remove" }.Contains(op) ? Router.EnumerateResults(group).Select(item => GuidValue(item)).ToArray() :
                Array.Empty<string>();
            if ((op == "move" || op == "split") && selected.Length == 0)
                throw SectionArguments.Invalid("result_guids", "explicit results to move");
            if (new[] { "merge", "ungroup", "remove", "rename" }.Contains(op) && args.Has("result_guids"))
                throw SectionArguments.Invalid("result_guids", "no explicit list for a whole-group operation");
            var groupId = group?.Guid;
            var destinationId = destination?.Guid;
            var ids = selected.Select(reference =>
            {
                var leaf = ReadRef<ClashResult>(data, reference);
                if (!Equals(leaf.Parent, test) && !Equals(leaf.Parent.Parent, test) || op == "split" && !Equals(leaf.Parent, group))
                    throw new SectionException("wrong_clash_test", "A selected result belongs to another test or split source.");
                return leaf.Guid;
            }).Distinct().ToArray();
            return new Plan
            {
                Preview = new Dictionary<string, object> { ["operation"] = op, ["test_guid"] = testId.ToString("D"),
                    ["group_guid"] = groupId?.ToString("D"), ["destination_guid"] = destinationId?.ToString("D"),
                    ["result_guids"] = ids.Select(id => id.ToString("D")).ToArray(), ["name"] = name,
                    ["source_group_comment_count"] = group?.Comments.Count ?? 0,
                    ["removes_source_group"] = op == "merge" || op == "ungroup" || op == "remove" },
                Apply = reply =>
                {
                    ClashTest LiveTest() => (ClashTest)data.ResolveGuid(testId);
                    if (op == "rename") data.TestsEditDisplayName(group, name);
                    if (creates)
                    {
                        using (var newGroup = new ClashResultGroup { DisplayName = name }) data.TestsAddCopy(LiveTest(), newGroup);
                        destinationId = LiveTest().Children.OfType<ClashResultGroup>().Single(item => item.DisplayName == name).Guid;
                    }
                    GroupItem Destination() => destinationId.HasValue ? (GroupItem)data.ResolveGuid(destinationId.Value) : LiveTest();
                    foreach (var id in ids)
                    {
                        var leaf = (ClashResult)data.ResolveGuid(id);
                        var to = Destination();
                        if (!Equals(leaf.Parent, to)) data.TestsMove(leaf.Parent, ItemIndex(leaf.Parent, leaf), to, to.Children.Count);
                    }
                    if (op == "merge" || op == "ungroup" || op == "remove")
                    {
                        var old = (ClashResultGroup)data.ResolveGuid(groupId.Value);
                        if (old.Children.Count != 0) throw new SectionException("group_not_empty", "The group still contains results.");
                        data.TestsRemove(old.Parent, old);
                    }
                    reply["verified_destination_guid"] = GuidValue(Destination());
                    return ids.All(id => data.ResolveGuid(id) is ClashResult item && Equals(item.Parent, Destination())) &&
                        (!(op == "merge" || op == "ungroup" || op == "remove") || data.ResolveGuid(groupId.Value) == null) &&
                        (op != "rename" || data.ResolveGuid(groupId.Value)?.DisplayName == name) ? 1 : 0;
                }
            };
        }
    }
}
