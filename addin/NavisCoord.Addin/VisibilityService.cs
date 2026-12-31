using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class VisibilityService
    {
        private const int StateLimit = 64;
        private const int PlanLimit = 32;
        private const int HistoryBytes = 32 * 1024 * 1024;
        private readonly Dictionary<string, BitArray> _states = new Dictionary<string, BitArray>();
        private readonly Queue<string> _stateOrder = new Queue<string>();
        private readonly List<string> _undo = new List<string>();
        private readonly Dictionary<string, string> _plans = new Dictionary<string, string>();
        private readonly Queue<string> _planOrder = new Queue<string>();
        private long _generation, _boundGeneration;
        private Document _document;
        private string _scope, _fingerprint;
        private int _stateBytes;
        private readonly ModelRevision _revision;

        private readonly ModelQueryService _queries;

        internal VisibilityService(ModelQueryService queries) { _queries = queries; _revision = queries.Revision; }

        internal const string Read = "get_state";
        internal long Generation => Volatile.Read(ref _generation);
        internal void Invalidate() => Interlocked.Increment(ref _generation);

        private void Bind(Document document, string fingerprint)
        {
            var generation = Generation;
            if (_boundGeneration == generation && Equals(_document, document) && _fingerprint == fingerprint) return;
            _boundGeneration = generation;
            _document = document;
            _fingerprint = fingerprint;
            _scope = Guid.NewGuid().ToString("N");
            _states.Clear();
            _stateOrder.Clear();
            _undo.Clear();
            _plans.Clear();
            _planOrder.Clear();
            _stateBytes = 0;
        }

        private void CheckScope()
        {
            if (_boundGeneration != Generation || !Equals(_document, Autodesk.Navisworks.Api.Application.ActiveDocument))
                throw new SectionException("visibility_document_changed", "The active document or model topology changed.");
        }

        public Dictionary<string, object> Execute(string operation, Dictionary<string, object> payload, JobManager.Job job = null)
        {
            var route = "visibility/" + operation;
            var write = operation != Read;
            var doc = Router.RequireDocument();
            var fingerprint = DocumentContext.Fingerprint(doc);
            try
            {
                if (write)
                {
                    var refused = WriteHandlers.MutationPreflight(route, payload);
                    if (refused != null) return refused;
                }
                else if (payload.ContainsKey("expected_document_fingerprint") &&
                    !DocumentFingerprint.Matches(Json.Str(payload, "expected_document_fingerprint"), fingerprint))
                {
                    throw new SectionException("visibility_document_changed", "The active document changed before the read.");
                }
                if (doc.ActiveSheetType != SheetType.Sheet3D || doc.Models.Count == 0)
                    throw new SectionException("visibility_requires_3d_model", "Open a document with an active 3D model.");
                Bind(doc, fingerprint);
                var args = new SectionArguments(payload);
                ValidateKeys(operation, args);
                var dryRun = args.Boolean("dry_run", true);
                var key = args.Text("idempotency_key", "");
                var scopedKey = key.Length == 0 ? "" : _scope + "/" + key;
                var request = RequestHash(route, payload);
                var planId = args.Text("plan_id", "");
                if (write && !dryRun && IdempotencyLedger.TryGet(scopedKey, route, fingerprint, out var replay))
                {
                    if (Json.Str(replay, "visibility_request") != request || Json.Str(replay, "plan_id") != planId)
                        throw new SectionException("idempotency_conflict", "Use a new idempotency key for a different plan.");
                    replay.Remove("visibility_request");
                    return replay;
                }
                ModelRevision.ValidateReference(_revision, doc, args);
                if (write && !dryRun && !_plans.ContainsKey(planId))
                    throw new SectionException("visibility_plan_required",
                        "Apply an existing preview using its plan_id. The plan may have expired or come from another document.");
                if (write && dryRun && planId.Length != 0)
                    throw SectionArguments.Invalid("plan_id", "an existing preview ID on apply only");

                job?.Phasing("Reading the active model hierarchy and hidden flags.");
                var model = new VisibilityModel(doc);
                var before = model.Hidden();
                CheckScope();
                if (!write) return ReadState(model, before, args);

                var prepared = Prepare(operation, model, before, args, job);
                var body = prepared.Body;
                body["document_fingerprint"] = fingerprint;
                body["document_scope_id"] = _scope;
                var digest = CanonicalPayload.Hash(new object[]
                {
                    request, Mask(before), Mask(prepared.After), prepared.Evidence, prepared.RestoreId,
                    model.Parents, model.Sources
                });
                if (dryRun)
                {
                    CheckScope();
                    planId = Guid.NewGuid().ToString("N");
                    _plans[planId] = digest;
                    _planOrder.Enqueue(planId);
                    if (_planOrder.Count > PlanLimit) _plans.Remove(_planOrder.Dequeue());
                    body["plan_id"] = planId;
                    return WriteHandlers.Sealed(route, payload, body, prepared.Count, 0, 0,
                        VerificationSources.NotApplicable, dryRun: true);
                }

                CheckScope();
                if (!_plans.TryGetValue(planId, out var expected) || digest != expected)
                    throw new SectionException("visibility_plan_stale", "The targets, working view, or hidden flags changed after the preview.");
                body["plan_id"] = planId;
                job?.Phasing("Applying and verifying the visibility plan.");
                if (prepared.Viewpoint != null)
                    body["viewpoint"] = prepared.Viewpoint.Save(model, before, CheckScope);
                else if (prepared.Count != 0)
                    Apply(operation, model, before, prepared, body);
                else if (operation == "restore")
                {
                    if (prepared.PopUndo) _undo.RemoveAt(_undo.Count - 1);
                    body["state_id"] = prepared.RestoreId;
                }
                CheckScope();
                _plans.Remove(planId);
                var reply = WriteHandlers.Sealed(route, payload, body, prepared.Count, prepared.Count, prepared.Count,
                    prepared.Viewpoint == null ? VerificationSources.VisibilityReread : VerificationSources.ViewpointActivationReread);
                if (scopedKey.Length != 0 && Json.Str(reply, "status") == "completed")
                    IdempotencyLedger.Remember(scopedKey, new Dictionary<string, object>(reply) { ["visibility_request"] = request });
                return reply;
            }
            catch (SectionException ex)
            {
                var refusal = write ? WriteHandlers.Refusal(route, ex.Code, fingerprint, ex.Message)
                    : new Dictionary<string, object> { ["error"] = ex.Code, ["detail"] = ex.Message };
                if (write) refusal["dry_run"] = payload.TryGetValue("dry_run", out var flag) && flag is bool b ? b : true;
                if (ex.Extra != null)
                    foreach (var pair in ex.Extra) refusal[pair.Key] = pair.Value;
                return refusal;
            }
            catch (Exception ex)
            {
                var detail = "Navisworks could not complete the visibility operation: " + ex.Message;
                if (write) return WriteHandlers.Refusal(route, "visibility_api_error", fingerprint, detail);
                return new Dictionary<string, object> { ["error"] = "visibility_api_error", ["detail"] = detail };
            }
        }

        private static void ValidateKeys(string operation, SectionArguments args)
        {
            var common = new[] { "dry_run", "plan_id", "idempotency_key", "expected_document_fingerprint", "target_id", "expected_analysis_revision" };
            switch (operation)
            {
                case Read: args.Keys("path_ids", "capture", "expected_document_fingerprint"); break;
                case "hide_items":
                case "show_items": args.Keys(common.Concat(new[] { "targets", "expected_model_revision" }).ToArray()); break;
                case "isolate_items": args.Keys(common.Concat(new[] { "targets", "mode", "expected_model_revision" }).ToArray()); break;
                case "isolate_by_filter": args.Keys(common.Concat(new[] { "filter", "mode" }).ToArray()); break;
                case "isolate_by_set": args.Keys(common.Concat(new[] { "sets", "mode" }).ToArray()); break;
                case "isolate_clash": args.Keys(common.Concat(new[] { "clash", "mode" }).ToArray()); break;
                case "restore": args.Keys(common.Concat(new[] { "state_id" }).ToArray()); break;
                case "save_viewpoint": args.Keys(common.Concat(new[] { "name", "folder_path" }).ToArray()); break;
                default: args.Keys(common); break;
            }
        }

        private Dictionary<string, object> ReadState(VisibilityModel model, bool[] before, SectionArguments args)
        {
            var rows = new List<object>();
            var effective = model.Planning.EffectiveHidden(before);
            if (args.Has("path_ids"))
            {
                foreach (var index in VisibilityTargets.Paths(model, args, 256))
                {
                    var ancestor = model.Parents[index];
                    while (ancestor >= 0 && !before[ancestor]) ancestor = model.Parents[ancestor];
                    rows.Add(new Dictionary<string, object>
                    {
                        ["path_id"] = model.Path(index), ["model_index"] = model.Sources[index],
                        ["explicitly_hidden"] = before[index], ["effectively_hidden"] = effective[index],
                        ["hidden_ancestor_path_id"] = ancestor < 0 ? null : model.Path(ancestor)
                    });
                }
            }
            return new Dictionary<string, object>
            {
                ["status"] = "completed", ["document_fingerprint"] = _fingerprint, ["document_scope_id"] = _scope,
                ["model_count"] = model.Roots.Count, ["node_count"] = model.Items.Count,
                ["explicitly_hidden_count"] = before.Count(b => b),
                ["effectively_hidden_count"] = effective.Count(b => b),
                ["visible_geometry_count"] = model.Planning.VisibleGeometry(before), ["items"] = rows,
                ["state_id"] = args.Boolean("capture", false) ? Remember(before) : null
            };
        }

        private sealed class Plan
        {
            public bool[] After;
            public int Count;
            public string RestoreId;
            public bool PopUndo;
            public VisibilityViewpoints Viewpoint;
            public object Evidence;
            public Dictionary<string, object> Body = new Dictionary<string, object>();
        }

        private Plan Prepare(string operation, VisibilityModel model, bool[] before, SectionArguments args, JobManager.Job job)
        {
            var plan = new Plan { After = before };
            switch (operation)
            {
                case "save_viewpoint":
                    plan.Viewpoint = new VisibilityViewpoints(model, args);
                    plan.Evidence = plan.Viewpoint.Evidence;
                    plan.Body["planned_viewpoint"] = plan.Viewpoint.Destination();
                    plan.Count = 1;
                    return plan;
                case "unhide_all":
                    plan.After = new bool[before.Length];
                    break;
                case "restore":
                    plan.PopUndo = !args.Has("state_id");
                    plan.RestoreId = args.Text("state_id", _undo.LastOrDefault() ?? "");
                    if (!_states.TryGetValue(plan.RestoreId, out var state) || state.Length != before.Length)
                        throw new SectionException("visibility_state_expired",
                            "The state ID is unavailable in this document and session, or there is no previous visibility state.");
                    plan.After = new bool[state.Length];
                    state.CopyTo(plan.After, 0);
                    plan.Body["restored_state_id"] = plan.RestoreId;
                    break;
                default:
                    Resolve(operation, model, before, args, plan, job);
                    break;
            }
            if (operation != "unhide_all") model.CheckInstances(before, plan.After);
            var hidden = 0;
            var revealed = 0;
            for (var i = 0; i < before.Length; i++)
            {
                if (before[i] == plan.After[i]) continue;
                if (plan.After[i]) hidden++;
                else revealed++;
            }
            plan.Count = hidden + revealed;
            if (plan.Count > 0 && (before.Length + 7L) / 8 > HistoryBytes / 2)
                throw new SectionException("visibility_snapshot_too_large", "The visibility snapshot exceeds the session memory budget.");
            plan.Body["hidden_flag_count"] = hidden;
            plan.Body["revealed_flag_count"] = revealed;
            plan.Body["visible_geometry_count"] = model.Planning.VisibleGeometry(plan.After);
            return plan;
        }

        private void Resolve(string operation, VisibilityModel model, bool[] before, SectionArguments args, Plan plan, JobManager.Job job)
        {
            VisibilityTargets.Result result;
            switch (operation)
            {
                case "isolate_by_filter": result = VisibilityTargets.Filter(model, args.Object("filter")); break;
                case "isolate_by_set": result = VisibilityTargets.Sets(model, args); break;
                case "isolate_clash": result = VisibilityTargets.Clash(model, args); break;
                default:
                    var target = args.Object("targets");
                    if (operation == "isolate_items" && target.Text("kind") == "result")
                    {
                        target.Keys("kind", "result_ref");
                        var reference = target.Text("result_ref");
                        var context = new SpatialService.QueryContext(_queries, args, job);
                        result = new VisibilityTargets.Result();
                        foreach (var path in _queries.ResolveResult(reference, context.Fingerprint, context.Revision, context.Check))
                        {
                            var index = model.Index(context.Resolve(path));
                            if (index < 0) throw new SectionException("unresolved_paths", "A retained result is outside the live visibility model.");
                            result.Items.Add(index);
                        }
                        result.Details["selector"] = "result";
                    }
                    else result = VisibilityTargets.Selector(model, target, operation != "isolate_items");
                    break;
            }
            var indices = result.Items.OrderBy(i => i).ToArray();
            plan.Body = result.Details;
            plan.Body["matched_count"] = indices.Length;
            if (indices.Length == 0)
                throw new SectionException("visibility_no_matches", "The selector resolved no model items.", plan.Body);
            plan.Body["matched_geometry_count"] = model.Planning.CoveredGeometry(indices);
            plan.Body["sample_path_ids"] = indices.Take(64).Select(model.Path).ToArray();
            plan.Body["per_model"] = indices.GroupBy(i => model.Sources[i]).Take(128).Select(g =>
                new Dictionary<string, object> { ["model_index"] = g.Key, ["matched_count"] = g.Count() }).ToArray();
            plan.Evidence = new object[] { indices, result.Evidence };
            if (operation == "hide_items")
            {
                plan.After = model.Planning.Hide(before, indices);
                return;
            }
            var isolate = operation != "show_items";
            var refine = isolate && args.Choice("mode", "replace", "replace", "refine") == "refine";
            if (isolate) plan.Body["mode"] = refine ? "refine" : "replace";
            try { plan.After = model.Planning.Reveal(before, indices, isolate, refine); }
            catch (NotSupportedException ex) { throw new SectionException("visibility_ancestor_geometry", ex.Message); }
            catch (InvalidOperationException ex) { throw new SectionException("visibility_no_geometry", ex.Message, plan.Body); }
        }

        private void Apply(string operation, VisibilityModel model, bool[] before, Plan plan, Dictionary<string, object> body)
        {
            using (var selection = new ModelItemCollection())
            {
                selection.AddRange(model.Document.CurrentSelection.SelectedItems);
                ApplyFlags(operation, model, before, plan.After, selection);
            }
            if (plan.PopUndo) _undo.RemoveAt(_undo.Count - 1);
            else if (operation != "restore")
            {
                var previous = Remember(before);
                _undo.Add(previous);
                body["previous_state_id"] = previous;
            }
            body["state_id"] = Remember(plan.After);
        }

        private void ApplyFlags(string operation, VisibilityModel model, bool[] before, bool[] after, ModelItemCollection selection)
        {
            bool[] observed = null;
            try
            {
                VisibilityPlanning.ApplyVerified(
                    () =>
                    {
                        if (operation == "unhide_all") model.Document.Models.ResetAllHidden();
                        else model.WriteFlags(before, after);
                        CheckScope();
                        model.RestoreSelection(selection);
                    },
                    () => model.Hidden().SequenceEqual(after),
                    () =>
                    {
                        CheckScope();
                        model.WriteFlags(model.Hidden(), before);
                        model.RestoreSelection(selection);
                    },
                    () =>
                    {
                        observed = model.Hidden();
                        return observed.SequenceEqual(before);
                    });
            }
            catch (VisibilityApplyException ex)
            {
                if (ex.RollbackFailure != null)
                {
                    var evidence = new Dictionary<string, object> { ["rollback_verified"] = false };
                    if (observed != null)
                        evidence["observed_changed_flags"] = Enumerable.Range(0, before.Length).Count(i => before[i] != observed[i]);
                    throw new SectionException("visibility_rollback_failed", ex.Message + " Rollback: " + ex.RollbackFailure.Message,
                        evidence);
                }
                throw new SectionException("visibility_verification_failed", ex.Message,
                    new Dictionary<string, object> { ["rollback_verified"] = true });
            }

        }

        private string Remember(bool[] flags)
        {
            var bits = new BitArray(flags);
            var bytes = (bits.Length + 7) / 8;
            if (bytes > HistoryBytes / 2)
                throw new SectionException("visibility_snapshot_too_large", "The visibility snapshot exceeds the session memory budget.");
            var id = Guid.NewGuid().ToString("N");
            _states[id] = bits;
            _stateOrder.Enqueue(id);
            _stateBytes += bytes;
            while (_stateOrder.Count > StateLimit || _stateBytes > HistoryBytes)
            {
                var old = _stateOrder.Dequeue();
                _stateBytes -= (_states[old].Length + 7) / 8;
                _states.Remove(old);
                _undo.Remove(old);
            }
            return id;
        }

        private static string RequestHash(string route, Dictionary<string, object> payload) =>
            CanonicalPayload.Hash(new object[]
            {
                route, payload.Where(p => p.Key != "plan_id" && p.Key != "dry_run" && p.Key != "idempotency_key" &&
                    p.Key != "target_id").ToDictionary(p => p.Key, p => p.Value)
            });

        internal static string Mask(bool[] flags)
        {
            var bytes = new byte[(flags.Length + 7) / 8];
            new BitArray(flags).CopyTo(bytes, 0);
            return flags.Length + ":" + Convert.ToBase64String(bytes);
        }
    }
}
