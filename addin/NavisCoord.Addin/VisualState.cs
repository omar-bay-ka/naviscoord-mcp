using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class VisualState
    {
        private readonly CameraService _camera;
        private readonly VisualAppearance _appearance;
        private readonly VisualPlans _plans = new VisualPlans();
        private readonly Dictionary<string, Checkpoint> _snapshots = new Dictionary<string, Checkpoint>();
        private readonly Queue<string> _order = new Queue<string>();
        private static readonly string[] DefaultParts = { "camera", "clipping", "selection", "active_viewpoint" };
        private static readonly string[] RestoreOrder = { "visibility", "clipping", "camera", "selection", "appearance", "active_viewpoint" };

        private sealed class VisibilityEvidence
        {
            public VisibilityEvidence(VisibilityModel model, Action check)
            {
                var identity = new List<object>();
                var hidden = new List<bool>();
                var required = new List<bool>();
                for (var i = 0; i < model.Items.Count; i++)
                {
                    check();
                    var item = model.Items[i];
                    identity.Add(new object[] { model.Path(i), item.InstanceGuid.ToString() });
                    hidden.Add(LiveModelTargets.Hidden(model.Document, item));
                    required.Add(model.Document.Models.IsRequired(new[] { item }));
                }
                Hierarchy = CanonicalPayload.Hash(identity);
                Hidden = hidden.ToArray();
                Required = required.ToArray();
            }

            public readonly string Hierarchy;
            public readonly bool[] Hidden, Required;
            public object Signature => new object[] { Hierarchy, VisibilityService.Mask(Hidden), VisibilityService.Mask(Required) };
        }

        private sealed class Checkpoint
        {
            public string Scope, CameraSnapshot;
            public DateTime Expires;
            public Dictionary<string, object> Original, Expected;
        }

        public VisualState(CameraService camera, VisualAppearance appearance) { _camera = camera; _appearance = appearance; }

        public Dictionary<string, object> Observe(string route, Dictionary<string, object> payload,
            Func<Dictionary<string, object>> action)
        {
            string[] parts;
            if (route == "viewpoint/activate_components") parts = new[] { "camera", "clipping", "active_viewpoint" };
            else if (route.StartsWith("camera/", StringComparison.Ordinal) || route == "viewpoint/activate")
                parts = new[] { "camera", "active_viewpoint" };
            else if (route.StartsWith("section/", StringComparison.Ordinal)) parts = new[] { "clipping" };
            else if (route.StartsWith("selection/", StringComparison.Ordinal)) parts = new[] { "selection" };
            else if (route.StartsWith("visibility/", StringComparison.Ordinal)) parts = new[] { "visibility" };
            else if (route.StartsWith("appearance/", StringComparison.Ordinal)) parts = new[] { "appearance" };
            else return action();
            if (_snapshots.Count == 0 || !RouteContracts.IsMutation(route) || Json.Bool(payload, "dry_run", false)) return action();
            var tracked = new List<(Checkpoint Checkpoint, string Part, object Before)>();
            try
            {
                var doc = Router.RequireDocument();
                var scope = _camera.Scope(doc);
                foreach (var part in parts)
                {
                    var candidates = _snapshots.Values.Where(snapshot => snapshot.Expires > DateTime.UtcNow &&
                        snapshot.Scope == scope && snapshot.Expected.ContainsKey(part)).ToArray();
                    var common = part != "appearance" && candidates.Length != 0 ? Read(doc, new[] { part }, false)[part] : null;
                    foreach (var candidate in candidates)
                    {
                        var before = common ?? Read(doc, new[] { part }, false, prior: candidate.Original)[part];
                        if (Same(candidate.Expected[part], before)) tracked.Add((candidate, part, before));
                    }
                }
            }
            catch { tracked.Clear(); }
            var result = action();
            if (tracked.Count == 0 || Json.Str(result, "status") != "completed") return result;
            try
            {
                var doc = Router.RequireDocument();
                foreach (var entry in tracked)
                {
                    var after = Read(doc, new[] { entry.Part }, false, prior: entry.Checkpoint.Original)[entry.Part];
                    if (entry.Before is VisibilityEvidence before && after is VisibilityEvidence visibility &&
                        before.Hierarchy == visibility.Hierarchy)
                        _camera.AcknowledgeVerifiedVisibility(doc, entry.Checkpoint.Scope);
                    if (entry.Checkpoint.Scope == _camera.Scope(doc)) entry.Checkpoint.Expected[entry.Part] = after;
                }
            }
            catch { /* A checkpoint with old evidence will refuse a later conflicted restore. */ }
            return result;
        }

        public Dictionary<string, object> Capture(Dictionary<string, object> payload, JobManager.Job job = null)
        {
            try
            {
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("components", "expected_document_fingerprint", "appearance_target");
                var scope = _camera.Scope(doc);
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                var parts = Components(args, DefaultParts);
                var available = parts.Where(part => part == "camera" || part == "selection" || part == "visibility" ||
                    part == "appearance" && args.Has("appearance_target") ||
                    part == "active_viewpoint" && args.Has("components") &&
                        SafeAssociation(doc.SavedViewpoints.CurrentSavedViewpoint) ||
                    part == "clipping" && (bool)SectionService.Describe()["core"]).ToArray();
                var data = Read(doc, available, true, ModelQueryService.Budget(job), appearanceTarget: args.Raw("appearance_target"));
                var id = Guid.NewGuid().ToString("N");
                var checkpoint = new Checkpoint { Scope = scope, Original = data, Expires = DateTime.UtcNow.AddMinutes(30) };
                if (data.TryGetValue("camera_snapshot_id", out var camera))
                {
                    checkpoint.CameraSnapshot = (string)camera;
                    data.Remove("camera_snapshot_id");
                }
                checkpoint.Expected = new Dictionary<string, object>(data);
                _snapshots[id] = checkpoint;
                _order.Enqueue(id);
                if (_order.Count > 16) _snapshots.Remove(_order.Dequeue());
                return new Dictionary<string, object> { ["snapshot_id"] = id, ["document_fingerprint"] = fingerprint,
                    ["restorable_components"] = available, ["unavailable_components"] = parts.Except(available).ToArray(),
                    ["active_saved_viewpoint_guid"] = doc.SavedViewpoints.CurrentSavedViewpoint?.Guid.ToString(),
                    ["expires_utc"] = checkpoint.Expires.ToString("O") };
            }
            catch (SectionException ex) { return SpatialService.Failure(ex); }
        }

        public Dictionary<string, object> Restore(Dictionary<string, object> payload, JobManager.Job job = null)
        {
            const string route = "visual_state/restore";
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var refusal = WriteHandlers.MutationPreflight(route, payload);
                if (refusal != null) return refusal;
                var args = new SectionArguments(payload);
                var dryRun = args.Boolean("dry_run", true);
                args.Keys(dryRun ? new[] { "snapshot_id", "components", "dry_run", "expected_document_fingerprint", "target_id", "idempotency_key" }
                    : new[] { "plan_id", "dry_run", "expected_document_fingerprint", "target_id", "idempotency_key" });
                var doc = Router.RequireDocument();
                var scope = _camera.Scope(doc);
                var plan = dryRun ? "" : args.Text("plan_id");
                var key = dryRun ? "" : args.Text("idempotency_key");
                if (!dryRun && VisualPlans.Replay(route, fingerprint, scope, plan, key, out var replay)) return replay;
                var request = dryRun ? args : SectionArguments.Object(_plans.Spec(plan, route, scope), "restore");
                var id = request.Text("snapshot_id");
                if (!_snapshots.TryGetValue(id, out var snapshot) || snapshot.Scope != scope || snapshot.Expires <= DateTime.UtcNow)
                    throw new SectionException("visual_snapshot_expired", "The working-state snapshot expired or belongs to another view.");
                var parts = Components(request, snapshot.Original.Keys.ToArray());
                if (parts.Any(part => !snapshot.Original.ContainsKey(part)))
                    throw new SectionException("unsupported_visual_attribute", "Some requested components were not restorable at capture.");
                var check = ModelQueryService.Budget(job);
                var current = Read(doc, parts, !dryRun, check, snapshot.Original);
                if (parts.Any(part => !Same(current[part], snapshot.Expected[part])))
                    throw new SectionException("visual_state_conflict", "An inspected component changed outside the verified MCP operation sequence.");
                var changed = parts.Where(part => !Same(current[part], snapshot.Original[part])).ToArray();
                var evidence = parts.Select(part => Signature(current[part])).ToArray();
                var reply = new Dictionary<string, object> { ["snapshot_id"] = id, ["components"] = parts, ["would_restore"] = changed,
                    ["visual_scope"] = scope };
                if (dryRun)
                {
                    reply["plan_id"] = _plans.Add(route, scope, payload, evidence);
                    return WriteHandlers.Sealed(route, payload, reply, changed.Length, 0, 0, VerificationSources.NotApplicable, true);
                }
                _plans.Consume(plan, route, scope, evidence);
                var applied = new List<string>();
                var verify = new Dictionary<string, object>();
                try
                {
                    foreach (var part in RestoreOrder.Where(changed.Contains))
                    {
                        if (_camera.Scope(Router.RequireDocument()) != scope)
                            throw new SectionException("visual_scope_changed", "The active view changed during restoration.");
                        applied.Add(part);
                        Apply(doc, fingerprint, scope, part, snapshot.Original[part], snapshot.CameraSnapshot);
                    }
                    verify = Read(doc, parts, false, prior: snapshot.Original);
                    if (parts.Any(part => !Same(verify[part], snapshot.Original[part])))
                        throw new SectionException("visual_verification_failed", "One or more working-state components did not verify.");
                }
                catch (Exception ex)
                {
                    var residual = new List<string>();
                    foreach (var part in applied.AsEnumerable().Reverse())
                    {
                        try
                        {
                            if (_camera.Scope(Router.RequireDocument()) != scope) throw new InvalidOperationException("View changed.");
                            Apply(doc, fingerprint, scope, part, current[part], Json.Str(current, "camera_snapshot_id"));
                            if (!Same(Read(doc, new[] { part }, false, prior: snapshot.Original)[part], current[part])) residual.Add(part);
                        }
                        catch { residual.Add(part); }
                    }
                    var failure = WriteHandlers.Refusal(route, residual.Count == 0 ? "visual_verification_failed" : "visual_rollback_failed",
                        fingerprint, ex.Message);
                    failure["residual_components"] = residual;
                    failure["plan_id"] = plan;
                    failure["visual_scope"] = scope;
                    IdempotencyLedger.Remember(key, failure);
                    return failure;
                }
                foreach (var part in parts) snapshot.Expected[part] = verify[part];
                reply["plan_id"] = plan;
                reply["restored_components"] = changed;
                var result = WriteHandlers.Sealed(route, payload, reply, changed.Length, changed.Length, changed.Length,
                    VerificationSources.WorkingViewReread);
                IdempotencyLedger.Remember(key, result);
                return result;
            }
            catch (SectionException ex) { return WriteHandlers.Refusal(route, ex.Code, fingerprint, ex.Message); }
        }

        private Dictionary<string, object> Read(Document doc, string[] parts, bool captureCamera, Action check = null,
            Dictionary<string, object> prior = null, object appearanceTarget = null)
        {
            check = check ?? ModelQueryService.Budget();
            var observed = new Dictionary<string, object>();
            foreach (var part in parts)
            {
                switch (part)
                {
                    case "camera":
                        var camera = _camera.Execute(CameraService.Read, new Dictionary<string, object> { ["capture"] = captureCamera });
                        if (camera.ContainsKey("error")) throw new SectionException(Json.Str(camera, "error"), Json.Str(camera, "detail"));
                        observed[part] = camera["camera_state_id"];
                        if (captureCamera) observed["camera_snapshot_id"] = camera["snapshot_id"];
                        break;
                    case "clipping": observed[part] = doc.ActiveView.GetClippingPlanes(); break;
                    case "visibility":
                        observed[part] = new VisibilityEvidence(ModelQueryService.CreateModel(doc, check), check);
                        break;
                    case "appearance":
                        var material = prior == null ? null : (VisualAppearance.Checkpoint)prior["appearance"];
                        observed[part] = _appearance.CaptureCheckpoint(doc, appearanceTarget, material, check);
                        break;
                    case "active_viewpoint":
                        observed[part] = doc.SavedViewpoints.CurrentSavedViewpoint?.Guid.ToString("D") ?? "";
                        break;
                    case "selection":
                        var selected = doc.CurrentSelection.SelectedItems;
                        if (selected.Count > 10000) throw new SectionException("selection_budget", "Reduce the selection to capture working state.");
                        var paths = SelectionService.Paths(selected, doc);
                        if (paths.Length != selected.Count) throw new SectionException("unresolved_paths", "Some selection items have no live path.");
                        observed[part] = paths;
                        break;
                }
            }
            return observed;
        }

        private void Apply(Document doc, string fingerprint, string scope, string part, object value, string cameraSnapshot)
        {
            switch (part)
            {
                case "camera":
                    var result = _camera.Execute("restore", new Dictionary<string, object>
                    { ["snapshot_id"] = cameraSnapshot, ["expected_document_fingerprint"] = fingerprint });
                    if (Json.Str(result, "status") != "completed")
                        throw new SectionException(Json.Str(result, "error"), Json.Str(result, "detail"));
                    break;
                case "clipping":
                    if (!doc.ActiveView.TrySetClippingPlanes((string)value))
                        throw new SectionException("visual_verification_failed", "The host refused the captured clipping state.");
                    break;
                case "visibility":
                    var desired = (VisibilityEvidence)value;
                    var check = ModelQueryService.Budget();
                    var model = ModelQueryService.CreateModel(doc, check);
                    var before = new VisibilityEvidence(model, check);
                    if (before.Hierarchy != desired.Hierarchy)
                        throw new SectionException("visual_state_conflict", "The model hierarchy changed.");
                    model.CheckInstances(before.Hidden, desired.Hidden);
                    model.CheckInstances(before.Required, desired.Required);
                    model.WriteFlags(before.Hidden, desired.Hidden);
                    model.WriteFlags(before.Required, desired.Required, required: true);
                    var observed = new VisibilityEvidence(ModelQueryService.CreateModel(doc, check), check);
                    if (observed.Hierarchy == desired.Hierarchy) _camera.AcknowledgeVerifiedVisibility(doc, scope);
                    if (!Same(observed, desired))
                        throw new SectionException("visual_verification_failed", "Hide/Required flags did not match the requested checkpoint.");
                    break;
                case "selection":
                    using (var collection = new ModelItemCollection())
                    {
                        foreach (var path in (string[])value)
                            collection.Add(NavisContext.Resolve(doc, path) ??
                                throw new SectionException("unresolved_paths", "A captured selection item is unavailable."));
                        doc.CurrentSelection.CopyFrom(collection);
                    }
                    break;
                case "appearance":
                    _appearance.ApplyCheckpoint(doc, (VisualAppearance.Checkpoint)value);
                    break;
                case "active_viewpoint":
                    RestoreAssociation(doc, (string)value);
                    break;
            }
        }

        private static bool SafeAssociation(SavedItem item) => item == null || item is SavedViewpoint saved &&
            saved.Guid != Guid.Empty && !saved.ContainsAppearanceOverrides && !saved.ContainsVisibilityOverrides &&
            VisualViewpoints.RedlineCount(saved) == 0;

        private static void RestoreAssociation(Document doc, string id)
        {
            var saved = doc.SavedViewpoints;
            var previous = saved.CurrentSavedViewpoint;
            var desired = id.Length == 0 ? null : saved.ResolveGuid(Guid.Parse(id));
            if (id.Length != 0 && desired == null || !SafeAssociation(desired) || !SafeAssociation(previous))
                throw new SectionException("unsupported_visual_attribute", "Association restore requires static viewpoints without overrides or redlines.");
            using (var working = doc.ActiveView.CreateViewpointCopy())
            {
                if (desired is SavedViewpoint destination)
                    using (var target = destination.Viewpoint)
                        if (!CameraService.SameComponents(doc, working, target))
                            throw new SectionException("unsupported_visual_attribute", "Restore the matching saved camera, clipping and display first.");
                var redlines = doc.ActiveView.GetRedlines();
                var clipping = doc.ActiveView.GetClippingPlanes();
                var selection = SelectionService.Paths(doc.CurrentSelection.SelectedItems, doc);
                try
                {
                    saved.CurrentSavedViewpoint = desired;
                    using (var live = doc.ActiveView.CreateViewpointCopy())
                        if (!Equals(saved.CurrentSavedViewpoint, desired) || !CameraService.SameComponents(doc, live, working) ||
                            doc.ActiveView.GetClippingPlanes() != clipping || doc.ActiveView.GetRedlines() != redlines ||
                            !selection.SequenceEqual(SelectionService.Paths(doc.CurrentSelection.SelectedItems, doc)))
                            throw new InvalidOperationException("Reassociation changed unrelated view attributes or selection.");
                }
                catch
                {
                    saved.CurrentSavedViewpoint = previous;
                    doc.CurrentViewpoint.CopyFrom(working);
                    if (doc.ActiveView.GetClippingPlanes() != clipping) doc.ActiveView.SetClippingPlanes(clipping);
                    if (doc.ActiveView.GetRedlines() != redlines) doc.ActiveView.SetRedlines(redlines);
                    using (var items = new ModelItemCollection())
                    {
                        foreach (var path in selection) items.Add(NavisContext.Resolve(doc, path));
                        doc.CurrentSelection.CopyFrom(items);
                    }
                    throw new SectionException("viewpoint_association_unverified", "The host did not preserve the existing working view during association.");
                }
            }
        }

        private static string[] Components(SectionArguments args, string[] fallback)
        {
            if (!args.Has("components")) return fallback;
            var values = args.Array("components", 1, 6).Select(value => SectionArguments.String(value, "components")).Distinct().ToArray();
            if (values.Any(value => !DefaultParts.Contains(value) && value != "visibility" && value != "appearance"))
                throw SectionArguments.Invalid("components", "recognized visual state components");
            return values;
        }

        private static bool Same(object left, object right)
            => CanonicalPayload.Hash(Signature(left)) == CanonicalPayload.Hash(Signature(right));

        private static object Signature(object value) => value is VisibilityEvidence visibility ? visibility.Signature :
            value is VisualAppearance.Checkpoint appearance ? appearance.Signature : value;
    }
}
