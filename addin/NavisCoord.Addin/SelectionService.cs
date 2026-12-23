using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class SelectionService
    {
        private const string Route = "selection/change";
        private const int HistoryBudget = 24 * 1024 * 1024;

        private sealed class Plan
        {
            public string Fingerprint, Revision, SelectionState, SourceResult, UndoId;
            public string[] Before, After;
            public DateTime Expires;
            public int TargetCount, Bytes;
            public ModelQueryService.Dependencies Dependency;
            public object[] Mappings;
        }

        private sealed class Snapshot
        {
            public string Fingerprint, Revision;
            public string[] Paths;
            public DateTime Expires;
            public int Bytes;
        }

        private readonly Dictionary<string, Plan> _plans = new Dictionary<string, Plan>();
        private readonly Dictionary<string, Snapshot> _snapshots = new Dictionary<string, Snapshot>();
        private readonly List<string> _undo = new List<string>();
        private readonly ModelQueryService _queries;
        private readonly SelectionRead _reader = new SelectionRead();

        public SelectionService(ModelQueryService queries) { _queries = queries; }

        public Dictionary<string, object> Read(Dictionary<string, object> payload)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("cursor", "limit", "project", "capture", "expected_document_fingerprint");
                var doc = Router.RequireDocument();
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                var revision = _queries.Revision.Current(doc);
                Prune(revision);
                if (args.Has("cursor") && (args.Has("project") || args.Has("capture")))
                    throw SectionArguments.Invalid("cursor", "only an optional limit on a continuation");
                return _reader.Execute(doc, args, fingerprint, revision, _queries.Revision.Selection,
                    paths => Capture(paths, fingerprint, revision));
            }
            catch (SectionException ex)
            {
                return new Dictionary<string, object> { ["error"] = ex.Code, ["detail"] = ex.Message };
            }
        }

        public Dictionary<string, object> Execute(Dictionary<string, object> payload, JobManager.Job job = null)
        {
            var doc = Router.RequireDocument();
            var fingerprint = DocumentContext.Fingerprint(doc);
            var dryRun = !payload.TryGetValue("dry_run", out var raw) || !(raw is bool flag) || flag;
            try
            {
                var refused = WriteHandlers.MutationPreflight(Route, payload);
                if (refused != null) return refused;
                var args = new SectionArguments(payload);
                dryRun = args.Boolean("dry_run", true);
                var revision = _queries.Revision.Current(doc);
                Prune(revision);
                NavisContext.ResetCaches();
                var checkpoint = ModelQueryService.Budget(job);
                return dryRun ? Preview(doc, args, payload, fingerprint, revision, checkpoint)
                    : Apply(doc, args, payload, fingerprint, revision, checkpoint);
            }
            catch (SectionException ex)
            {
                var reply = WriteHandlers.Refusal(Route, ex.Code, fingerprint, ex.Message);
                reply["dry_run"] = dryRun;
                if (ex.Extra != null) foreach (var pair in ex.Extra) reply[pair.Key] = pair.Value;
                return reply;
            }
        }

        private Dictionary<string, object> Preview(Document doc, SectionArguments args, Dictionary<string, object> payload,
            string fingerprint, string revision, Action checkpoint)
        {
            var mode = args.Choice("mode", "", "replace", "add", "remove", "intersect", "clear", "restore", "expand", "select_all", "invert");
            var shared = new[] { "mode", "dry_run", "expected_document_fingerprint", "target_id" };
            var specific = mode == "clear" ? Array.Empty<string>() : mode == "restore" ? new[] { "state_id" } :
                mode == "expand" ? new[] { "expansion" } :
                mode == "invert" || mode == "select_all" ? new[] { "scope", "granularity" } :
                new[] { "path_ids", "result_ref", "scope", "where", "granularity", "expected_model_revision" };
            args.Keys(shared.Concat(specific).ToArray());
            var before = Paths(doc.CurrentSelection.SelectedItems, doc);
            var plan = new Plan { Before = before, Fingerprint = fingerprint, Revision = revision,
                SelectionState = State(revision, _queries.Revision.Selection, before), Expires = DateTime.UtcNow.AddMinutes(10) };
            string[] target;
            switch (mode)
            {
                case "clear": target = Array.Empty<string>(); break;
                case "restore":
                    var id = args.Text("state_id", _undo.LastOrDefault() ?? "");
                    if (!_snapshots.TryGetValue(id, out var snapshot) || snapshot.Fingerprint != fingerprint)
                        throw new SectionException("selection_snapshot_stale", "The selection snapshot expired or belongs to another document.");
                    if (!args.Has("state_id")) plan.UndoId = id;
                    target = snapshot.Paths;
                    break;
                case "expand": target = Expand(doc, args, plan, checkpoint); break;
                case "select_all":
                case "invert": target = ScopedSelection(doc, args, plan, mode == "invert", checkpoint); break;
                default: target = Targets(doc, args, plan, checkpoint); break;
            }
            var next = new HashSet<string>(before, StringComparer.Ordinal);
            switch (mode)
            {
                case "add": next.UnionWith(target); break;
                case "remove": next.ExceptWith(target); break;
                case "intersect": next.IntersectWith(target); break;
                default: next = new HashSet<string>(target, StringComparer.Ordinal); break;
            }
            if ((mode == "replace" || mode == "intersect") && next.Count == 0)
                throw new SectionException("empty_selection", "Use the explicit clear operation to empty the current selection.");
            plan.TargetCount = target.Length;
            plan.After = next.OrderBy(path => path, SelectionHierarchy.PathOrder).ToArray();
            EnsurePaths(doc, plan.After, checkpoint);
            CheckState(doc, plan);
            checkpoint();
            plan.Bytes = Bytes(plan.Before) + Bytes(plan.After) +
                (plan.Dependency?.ScopeMask?.Length ?? 0) * 2;
            if (plan.Bytes > HistoryBudget / 2)
                throw new SectionException("selection_too_large", "The preview exceeds the selection retention budget.");
            var planId = Guid.NewGuid().ToString("N");
            while (_plans.Count >= 16 || _plans.Values.Sum(value => value.Bytes) + plan.Bytes > HistoryBudget / 2)
                _plans.Remove(_plans.OrderBy(pair => pair.Value.Expires).First().Key);
            _plans.Add(planId, plan);
            return Envelope(payload, planId, plan, null, true);
        }

        private Dictionary<string, object> Apply(Document doc, SectionArguments args, Dictionary<string, object> payload,
            string fingerprint, string revision, Action checkpoint)
        {
            args.Keys("dry_run", "plan_id", "expected_document_fingerprint", "expected_selection_state", "idempotency_key", "target_id");
            var id = args.Text("plan_id");
            var key = revision + "/selection/" + args.Text("idempotency_key");
            var expected = args.Text("expected_selection_state");
            if (IdempotencyLedger.TryGet(key, Route, fingerprint, out var replay))
            {
                if (Json.Str(replay, "plan_id") != id || Json.Str(replay, "selection_state") != expected)
                    throw new SectionException("idempotency_conflict", "Use a new key for a different selection preview.");
                return replay;
            }
            if (!_plans.TryGetValue(id, out var plan) || plan.Revision != revision || plan.Fingerprint != fingerprint ||
                plan.SelectionState != expected)
                throw new SectionException("selection_plan_stale", "The selection preview expired or no longer matches the document or selection.");
            if (plan.SourceResult != null) _queries.ResolveResult(plan.SourceResult, fingerprint, revision, checkpoint);
            _queries.ValidateDependencies(doc, plan.Dependency, checkpoint);
            var resolved = EnsurePaths(doc, plan.After, checkpoint);
            var rollback = EnsurePaths(doc, plan.Before, checkpoint);
            CheckState(doc, plan);
            checkpoint();

            var changed = !plan.Before.SequenceEqual(plan.After);
            if (changed)
            {
                try
                {
                    doc.CurrentSelection.CopyFrom(resolved);
                    if (!Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument) ||
                        _queries.Revision.Current(doc) != revision ||
                        !Paths(doc.CurrentSelection.SelectedItems, doc).SequenceEqual(plan.After))
                        throw new InvalidOperationException("The resulting selection differs from the preview.");
                }
                catch (Exception ex)
                {
                    var verified = false;
                    try
                    {
                        if (Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument) && _queries.Revision.Current(doc) == revision)
                        {
                            doc.CurrentSelection.CopyFrom(rollback);
                            verified = Paths(doc.CurrentSelection.SelectedItems, doc).SequenceEqual(plan.Before);
                        }
                    }
                    catch (Exception) { /* The refusal carries the failed rollback verification. */ }
                    throw new SectionException("selection_verification_failed", ex.Message,
                        new Dictionary<string, object> { ["rollback_verified"] = verified });
                }
            }
            _plans.Remove(id);
            if (plan.UndoId != null) _undo.Remove(plan.UndoId);
            var previousId = changed ? Capture(plan.Before, fingerprint, revision) : null;
            if (changed && plan.UndoId == null) _undo.Add(previousId);
            var reply = Envelope(payload, id, plan, previousId, false);
            reply["result_selection_state"] = State(revision, _queries.Revision.Selection, plan.After);
            IdempotencyLedger.Remember(key, reply);
            return reply;
        }

        private string[] Targets(Document doc, SectionArguments args, Plan plan, Action checkpoint)
        {
            if ((args.Has("path_ids") ? 1 : 0) + (args.Has("result_ref") ? 1 : 0) +
                (args.Has("scope") || args.Has("where") ? 1 : 0) != 1)
                throw SectionArguments.Invalid("targets", "one of path_ids, result_ref or a scoped query");
            if (args.Has("path_ids"))
            {
                if (args.Has("granularity")) throw SectionArguments.Invalid("granularity", "a scoped query");
                if (args.Text("expected_model_revision", "") != plan.Revision)
                    throw new SectionException("model_revision_changed", "Supply the current model revision for raw path targets.");
                return EnsurePaths(doc, VisibilityTargets.Strings(args, "path_ids", 1, 10000), checkpoint)
                    .Select(item => NavisContext.PathId(doc, item)).Distinct(StringComparer.Ordinal).ToArray();
            }
            if (args.Has("result_ref"))
            {
                if (args.Has("granularity")) throw SectionArguments.Invalid("granularity", "a scoped query");
                plan.SourceResult = args.Text("result_ref");
            }
            else
            {
                var query = new Dictionary<string, object> { ["expected_document_fingerprint"] = plan.Fingerprint,
                    ["expected_model_revision"] = plan.Revision, ["limit"] = 1 };
                foreach (var key in new[] { "scope", "where", "granularity" })
                    if (args.Has(key)) query[key] = args.Raw(key);
                // The caller's job budget also bounds the nested query.
                var result = _queries.ExecuteSelectionQuery(query, checkpoint);
                plan.SourceResult = Json.Str(result, "result_ref");
                if (string.IsNullOrEmpty(plan.SourceResult))
                    throw new SectionException("selection_query_incomplete", "The target query did not yield a complete result.",
                        new Dictionary<string, object> { ["query_result"] = result });
            }
            var paths = _queries.ResolveResult(plan.SourceResult, plan.Fingerprint, plan.Revision, checkpoint);
            if (paths.Length == 0) throw new SectionException("empty_selection", "The target query found no items.");
            return paths;
        }

        private string[] ScopedSelection(Document doc, SectionArguments args, Plan plan, bool invert, Action checkpoint)
        {
            if (!args.Has("scope") || !args.Has("granularity"))
                throw SectionArguments.Invalid("scope", "an explicit scope and granularity");
            var granularity = ModelQueryScope.Granularity(args);
            if (invert && granularity != "geometry")
                throw SectionArguments.Invalid("granularity", "geometry for invert");
            var model = ModelQueryService.CreateModel(doc, checkpoint);
            var scope = new ModelQueryScope(model, args.Object("scope"), checkpoint);
            plan.Dependency = _queries.CaptureDependencies(scope, args.Raw("scope"));
            var universe = new HashSet<int>();
            for (var i = 0; i < scope.Included.Length; i++)
            {
                checkpoint();
                if (!scope.Included[i]) continue;
                var node = ModelQueryScope.Representative(model, i, granularity);
                if (node >= 0 && scope.Included[node]) universe.Add(node);
            }
            if (universe.Count == 0) throw new SectionException("empty_selection", "The explicit universe contains no eligible nodes.");
            if (!invert) return universe.Select(model.Path).ToArray();
            var explicitNodes = new HashSet<int>(doc.CurrentSelection.SelectedItems.Select(model.Index));
            if (explicitNodes.Contains(-1)) throw new SectionException("unresolved_items", "A selection node could not be attached.");
            var geometry = model.Items.Select(item => { checkpoint(); return item.HasGeometry; }).ToArray();
            return SelectionHierarchy.Invert(model.Parents, geometry, universe, explicitNodes, checkpoint).Select(model.Path).ToArray();
        }

        private static string[] Expand(Document doc, SectionArguments args, Plan plan, Action checkpoint)
        {
            var operation = args.Choice("expansion", "", "parent", "children", "descendants", "siblings",
                "engineering_object", "composite", "geometry", "source_root");
            var model = ModelQueryService.CreateModel(doc, checkpoint);
            var target = new HashSet<string>(StringComparer.Ordinal);
            var mappings = new List<object>();
            foreach (var path in plan.Before)
            {
                checkpoint();
                var item = NavisContext.Resolve(doc, path);
                if (item == null) throw new SectionException("unresolved_paths", "A selected path no longer resolves.");
                IEnumerable<ModelItem> items;
                switch (operation)
                {
                    case "parent": items = new[] { item.Parent }; break;
                    case "children": items = item.Children; break;
                    case "descendants": items = item.Descendants; break;
                    case "siblings": items = item.Parent?.Children.Where(sibling => !Equals(sibling, item)); break;
                    case "geometry": items = item.DescendantsAndSelf.Where(node => { checkpoint(); return node.HasGeometry; }); break;
                    default:
                        var index = model.Index(item);
                        if (index < 0) throw new SectionException("unresolved_items", "A selected item could not be attached.");
                        var mapped = ModelQueryScope.Representative(model, index, operation);
                        items = mapped < 0 ? null : new[] { model.Items[mapped] };
                        break;
                }
                var mappedPaths = new List<string>();
                foreach (var node in items ?? Enumerable.Empty<ModelItem>())
                {
                    checkpoint();
                    if (node == null) continue;
                    var mappedPath = NavisContext.PathId(doc, node);
                    if (string.IsNullOrEmpty(mappedPath)) throw new SectionException("unresolved_paths", "A hierarchy node has no path.");
                    mappedPaths.Add(mappedPath);
                }
                if (mappings.Count < 64) mappings.Add(new Dictionary<string, object> { ["input"] = path,
                    ["paths"] = mappedPaths.Take(16).ToArray(), ["mapped_count"] = mappedPaths.Count,
                    ["warning"] = mappedPaths.Count == 0 ? "requested_hierarchy_level_unavailable" : null });
                if (mappedPaths.Count == 0) target.Add(path);
                else target.UnionWith(mappedPaths);
            }
            plan.Mappings = mappings.ToArray();
            return target.ToArray();
        }

        private void CheckState(Document doc, Plan plan)
        {
            if (!Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument) || _queries.Revision.Current(doc) != plan.Revision ||
                DocumentContext.Fingerprint(doc) != plan.Fingerprint ||
                State(plan.Revision, _queries.Revision.Selection, Paths(doc.CurrentSelection.SelectedItems, doc)) != plan.SelectionState)
                throw new SectionException("selection_plan_stale", "The active document, model or selection changed.");
        }

        private static Dictionary<string, object> Envelope(Dictionary<string, object> payload, string id, Plan plan, string previousId, bool dryRun)
        {
            var added = plan.After.Except(plan.Before, StringComparer.Ordinal).ToArray();
            var removed = plan.Before.Except(plan.After, StringComparer.Ordinal).ToArray();
            var changed = added.Length + removed.Length;
            var body = new Dictionary<string, object>
            {
                ["plan_id"] = id, ["document_fingerprint"] = plan.Fingerprint, ["model_revision"] = plan.Revision,
                ["previous_count"] = plan.Before.Length, ["result_count"] = plan.After.Length,
                ["added_count"] = added.Length, ["removed_count"] = removed.Length, ["valid_target_count"] = plan.TargetCount,
                ["unresolved_target_count"] = 0, ["selection_state"] = plan.SelectionState, ["previous_state_id"] = previousId,
                ["added_paths"] = added.Take(32).ToArray(), ["removed_paths"] = removed.Take(32).ToArray(),
                ["mappings"] = plan.Mappings, ["verified_application"] = !dryRun
            };
            return WriteHandlers.Sealed(Route, payload, body, changed, dryRun ? 0 : changed, dryRun ? 0 : changed,
                dryRun ? VerificationSources.NotApplicable : VerificationSources.CurrentSelectionReread, dryRun: dryRun);
        }

        private void Prune(string revision)
        {
            var now = DateTime.UtcNow;
            foreach (var id in _plans.Where(pair => pair.Value.Expires <= now || pair.Value.Revision != revision).Select(pair => pair.Key).ToArray())
                _plans.Remove(id);
            foreach (var id in _snapshots.Where(pair => pair.Value.Expires <= now || pair.Value.Revision != revision).Select(pair => pair.Key).ToArray())
                _snapshots.Remove(id);
            _undo.RemoveAll(id => !_snapshots.ContainsKey(id));
        }

        private string Capture(string[] paths, string fingerprint, string revision)
        {
            var size = Bytes(paths);
            if (size > HistoryBudget / 2)
                throw new SectionException("selection_too_large", "The snapshot exceeds the selection retention budget.");
            while (_snapshots.Count >= 32 || _snapshots.Values.Sum(value => value.Bytes) + size > HistoryBudget / 2)
            {
                var oldest = _snapshots.OrderBy(pair => pair.Value.Expires).First().Key;
                _snapshots.Remove(oldest);
                _undo.Remove(oldest);
            }
            var id = Guid.NewGuid().ToString("N");
            _snapshots[id] = new Snapshot { Paths = paths, Fingerprint = fingerprint, Revision = revision,
                Expires = DateTime.UtcNow.AddHours(1), Bytes = size };
            return id;
        }

        private static int Bytes(string[] paths) => paths.Sum(path => path.Length * 2 + 32);

        private static ModelItem[] EnsurePaths(Document doc, string[] paths, Action checkpoint)
        {
            var cache = paths.Length > 64 ? new Dictionary<ModelItem, ModelItem[]>() : null;
            return paths.Select(path =>
            {
                checkpoint();
                return NavisContext.Resolve(doc, path, cache) ??
                    throw new SectionException("unresolved_paths", "A target path could not be resolved.",
                        new Dictionary<string, object> { ["unresolved_path_ids"] = new[] { path }, ["unresolved_target_count"] = 1 });
            }).ToArray();
        }

        internal static string[] Paths(IEnumerable<ModelItem> items, Document doc)
        {
            var paths = items.Select(item => NavisContext.PathId(doc, item)).ToArray();
            if (paths.Any(string.IsNullOrEmpty)) throw new SectionException("unresolved_items", "A selected node has no resolvable path.");
            return paths.Distinct(StringComparer.Ordinal).OrderBy(path => path, SelectionHierarchy.PathOrder).ToArray();
        }

        internal static string State(string revision, long generation, string[] paths) =>
            CanonicalPayload.Hash(new object[] { revision, generation.ToString(System.Globalization.CultureInfo.InvariantCulture), paths });
    }
}
