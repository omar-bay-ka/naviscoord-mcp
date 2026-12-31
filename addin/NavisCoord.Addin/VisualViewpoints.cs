using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal sealed class VisualViewpoints
    {
        private readonly CameraService _camera;
        private readonly ModelQueryService _queries;
        private readonly VisualPlans _plans = new VisualPlans();
        internal static readonly string[] Reads = { "list", "get", "manifest" };
        internal static readonly string[] Writes = { "create", "activate", "organize", "update", "activate_components" };

        public VisualViewpoints(CameraService camera, ModelQueryService queries)
        {
            _camera = camera;
            _queries = queries;
        }

        public Dictionary<string, object> Execute(string operation, Dictionary<string, object> payload)
        {
            var route = "viewpoint/" + operation;
            var write = Writes.Contains(operation);
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var doc = Router.RequireDocument();
                fingerprint = DocumentContext.Fingerprint(doc);
                var args = new SectionArguments(payload);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                if (write)
                {
                    var refusal = WriteHandlers.MutationPreflight(route, payload);
                    if (refusal != null) return refusal;
                }
                var tree = new Tree(doc, ModelQueryService.Budget());
                var envelope = new[] { "expected_document_fingerprint", "target_id", "idempotency_key" };
                switch (operation)
                {
                    case "update":
                    case "activate_components":
                        return ChangeAttributes(route, operation, doc, tree, args, payload, envelope, fingerprint);
                    case "list":
                        args.Keys(envelope.Concat(new[] { "folder", "recursive", "name_contains", "types", "limit", "cursor" }).ToArray());
                        return List(tree, args, fingerprint, _queries.Revision.Current(doc));
                    case "get":
                        args.Keys(envelope.Concat(new[] { "ref", "include_comments" }).ToArray());
                        var item = tree.Resolve(args.Object("ref"));
                        return new Dictionary<string, object> { ["document_fingerprint"] = fingerprint, ["tree_revision"] = tree.Revision,
                            ["item"] = tree.Describe(item, true, args.Boolean("include_comments", false)),
                            ["component_support"] = item is SavedViewpoint viewpoint ? ComponentSupport(viewpoint) : null };
                    case "manifest":
                        args.Keys(envelope.Append("refs").ToArray());
                        var items = args.Array("refs", 1, 32).Select(raw => tree.Resolve(SectionArguments.Object(raw, "ref")))
                            .SelectMany(item => tree.Descendants(item).Prepend(item)).Distinct().Take(201).ToArray();
                        if (items.Length > 200) throw SectionArguments.Invalid("refs", "an export containing at most 200 saved items");
                        return new Dictionary<string, object> { ["document_fingerprint"] = fingerprint,
                            ["items"] = items.Select(item => tree.Describe(item, true, true)).ToArray() };
                    case "activate":
                        args.Keys(envelope.Concat(new[] { "ref", "mode", "preserve_working" }).ToArray());
                        if (args.Choice("mode", "camera", "camera", "full") == "full")
                            throw new SectionException("unsupported_visual_attribute", "Full native activation needs a verified host profile.");
                        if (!(tree.Resolve(args.Object("ref")) is SavedViewpoint saved))
                            throw new SectionException("invalid_viewpoint_type", "Select a static saved viewpoint.");
                        using (var view = saved.Viewpoint)
                        {
                            var result = _camera.ActivateCamera(doc, view, args.Boolean("preserve_working", true));
                            result["viewpoint"] = tree.Reference(saved);
                            return WriteHandlers.Sealed(route, payload, result, 1, 1, 1, VerificationSources.CameraReread);
                        }
                    default:
                        return Mutate(route, operation, doc, tree, args, payload, envelope, fingerprint);
                }
            }
            catch (SectionException ex)
            {
                return write ? WriteHandlers.Refusal(route, ex.Code, fingerprint, ex.Message) : SpatialService.Failure(ex);
            }
        }

        private Dictionary<string, object> ChangeAttributes(string route, string operation, Document doc, Tree tree,
            SectionArguments args, Dictionary<string, object> payload, string[] envelope, string fingerprint)
        {
            var update = operation == "update";
            var dryRun = args.Boolean("dry_run", true);
            args.Keys(envelope.Concat(new[] { "dry_run", dryRun ? "request" : "plan_id" }).ToArray());
            var scope = fingerprint + "/" + _queries.Revision.Current(doc) + "/" + _camera.Scope(doc);
            var planId = dryRun ? "" : args.Text("plan_id");
            var key = dryRun ? "" : args.Text("idempotency_key");
            if (!dryRun && VisualPlans.Replay(route, fingerprint, scope, planId, key, out var replay)) return replay;
            var raw = dryRun ? args.Raw("request") : _plans.Spec(planId, route, scope);
            var request = SectionArguments.Object(raw, "request");
            request.Keys(update ? new[] { "ref", "components", "source" } : new[] { "ref", "components", "full" });
            if (!(tree.Resolve(request.Object("ref")) is SavedViewpoint saved))
                throw new SectionException("invalid_viewpoint_type", "Select one static saved viewpoint.");
            var full = request.Boolean("full", false);
            var components = full ? CameraService.ViewpointComponents :
                VisibilityTargets.Strings(request, "components", 1, 6).Distinct(StringComparer.Ordinal).ToArray();
            if (components.Any(component => !CameraService.ViewpointComponents.Contains(component)))
                throw new SectionException("unsupported_visual_attribute", "This host profile supports camera, projection, sectioning and display.");
            var id = saved.Guid;
            if (update && (id == Guid.Empty || Equals(doc.SavedViewpoints.CurrentSavedViewpoint, saved) ||
                saved.ContainsAppearanceOverrides || saved.ContainsVisibilityOverrides || RedlineCount(saved) != 0))
                throw new SectionException("unsupported_viewpoint_update",
                    "An identity-preserving update is available for inactive viewpoints with a GUID and no native overrides or redlines.");
            using (var current = update ? saved.Viewpoint : doc.ActiveView.CreateViewpointCopy())
            using (var source = update ? Source(doc, request.Object("source")) : saved.Viewpoint)
            using (var expected = current.CreateCopy())
            {
                CameraService.CopyComponents(doc, expected, source, components);
                var review = Review(saved);
                var evidence = new object[] { tree.Revision, tree.Reference(saved), review, CameraService.ComponentEvidence(doc, current),
                    CameraService.ComponentEvidence(doc, source), CameraService.ComponentEvidence(doc, expected),
                    doc.ActiveView.GetClippingPlanes(), ClippingEvidence(current), ClippingEvidence(source) };
                var result = new Dictionary<string, object>
                {
                    ["item"] = tree.Reference(saved), ["attributes_planned"] = components, ["visual_scope"] = scope,
                    ["unavailable_attributes"] = full ? new[] { "visibility", "appearance" } : Array.Empty<string>(),
                    ["before"] = CameraService.DescribeSaved(doc, current), ["after_planned"] = CameraService.DescribeSaved(doc, expected)
                };
                if (dryRun)
                {
                    result["plan_id"] = _plans.Add(route, scope, raw, evidence);
                    return WriteHandlers.Sealed(route, payload, result, 1, 0, 0, VerificationSources.NotApplicable, true);
                }
                _plans.Consume(planId, route, scope, evidence);
                result["plan_id"] = planId;
                try
                {
                    if (update) UpdateDetached(doc, saved, expected, components, review);
                    else ApplyWorking(doc, current, expected);
                    result["attributes_verified"] = components;
                    var reply = WriteHandlers.Sealed(route, payload, result, 1, 1, 1,
                        update ? VerificationSources.SavedViewpointReread : VerificationSources.WorkingViewReread);
                    IdempotencyLedger.Remember(key, reply);
                    return reply;
                }
                catch (SectionException error)
                {
                    var failure = WriteHandlers.Refusal(route, error.Code, fingerprint, error.Message);
                    failure["plan_id"] = planId;
                    failure["visual_scope"] = scope;
                    IdempotencyLedger.Remember(key, failure);
                    return failure;
                }
            }
        }

        internal static int? RedlineCount(SavedViewpoint saved)
        {
            var property = typeof(SavedViewpoint).GetProperty("Redlines");
            if (property == null) return null;
            try
            {
                var native = property.GetValue(saved);
                using (native as IDisposable)
                    return native == null ? 0 : native.GetType().GetMethod("Size", Type.EmptyTypes)?.Invoke(native, null) as int?;
            }
            catch (System.Reflection.TargetInvocationException) { return null; }
        }

        private static object ComponentSupport(SavedViewpoint item)
        {
            using (var view = item.Viewpoint)
            using (var clipping = view.ClipPlanes)
                return new Dictionary<string, object>
                {
                    ["camera"] = true, ["projection"] = true, ["sectioning"] = clipping != null,
                    ["display"] = view.HasRenderStyle || view.HasLighting,
                    ["visibility_saved"] = item.ContainsVisibilityOverrides, ["appearance_saved"] = item.ContainsAppearanceOverrides,
                    ["redline_count"] = RedlineCount(item)
                };
        }

        private static object ClippingEvidence(Viewpoint view)
        {
            using (var clipping = view.ClipPlanes)
            {
                if (clipping == null) return null;
                return Enumerable.Range(0, clipping.Size()).Select(index =>
                {
                    using (var plane = clipping.Get(index))
                        return plane == null ? null : new object[] { plane.Normal.X, plane.Normal.Y, plane.Normal.Z, plane.Distance };
                }).ToArray();
            }
        }

        private static void UpdateDetached(Document doc, SavedViewpoint saved, Viewpoint expected, string[] components, object review)
        {
            var data = doc.SavedViewpoints;
            var parent = saved.Parent;
            var index = Index(parent, saved);
            var id = saved.Guid;
            using (var backup = (SavedViewpoint)saved.CreateCopy())
            using (var detached = (SavedViewpoint)saved.CreateCopy())
            {
                detached.Guid = id;
                backup.Guid = id;
                using (var writable = detached.Viewpoint)
                {
                    if (writable.IsReadOnly) throw new SectionException("unsupported_viewpoint_update", "The detached native viewpoint is read-only.");
                    CameraService.CopyComponents(doc, writable, expected, components);
                }
                using (var checkedCopy = detached.Viewpoint)
                    if (!CameraService.SameComponents(doc, checkedCopy, expected))
                        throw new SectionException("unsupported_viewpoint_update", "This host does not retain edits to the detached camera.");
                try
                {
                    data.ReplaceWithCopy(parent, index, detached);
                    var live = data.ResolveGuid(id) as SavedViewpoint;
                    if (live == null || !Equals(live.Parent, parent) || Index(parent, live) != index ||
                        CanonicalPayload.Hash(Review(live)) != CanonicalPayload.Hash(review) || RedlineCount(live) != 0 ||
                        live.ContainsAppearanceOverrides || live.ContainsVisibilityOverrides)
                        throw new InvalidOperationException("The saved identity, position or review data did not verify.");
                    using (var view = live.Viewpoint)
                        if (!CameraService.SameComponents(doc, view, expected))
                            throw new InvalidOperationException("The saved viewpoint components did not verify.");
                }
                catch (Exception error)
                {
                    try
                    {
                        data.ReplaceWithCopy(parent, index, backup);
                        var restored = data.ResolveGuid(id) as SavedViewpoint;
                        if (restored == null || !Equals(restored.Parent, parent) || Index(parent, restored) != index ||
                            CanonicalPayload.Hash(Review(restored)) != CanonicalPayload.Hash(review) ||
                            restored.ContainsAppearanceOverrides || restored.ContainsVisibilityOverrides || RedlineCount(restored) != 0)
                            throw new InvalidOperationException("The original saved viewpoint did not verify.");
                        using (var original = backup.Viewpoint)
                        using (var live = restored.Viewpoint)
                            if (!CameraService.SameComponents(doc, original, live))
                                throw new InvalidOperationException("The restored camera did not verify.");
                    }
                    catch (Exception rollback)
                    { throw new SectionException("viewpoint_rollback_failed", rollback.Message); }
                    throw new SectionException("viewpoint_verification_failed", error.Message);
                }
            }
        }

        private static void ApplyWorking(Document doc, Viewpoint before, Viewpoint expected)
        {
            var view = doc.ActiveView;
            try
            {
                doc.CurrentViewpoint.CopyFrom(expected);
                using (var live = view.CreateViewpointCopy())
                    if (!CameraService.SameComponents(doc, live, expected))
                        throw new InvalidOperationException("The working viewpoint did not verify.");
            }
            catch (Exception error)
            {
                try
                {
                    doc.CurrentViewpoint.CopyFrom(before);
                    using (var restored = view.CreateViewpointCopy())
                        if (!CameraService.SameComponents(doc, restored, before))
                            throw new InvalidOperationException("The original working viewpoint did not verify.");
                }
                catch (Exception rollback) { throw new SectionException("viewpoint_rollback_failed", rollback.Message); }
                throw new SectionException("viewpoint_verification_failed", error.Message);
            }
        }

        private Dictionary<string, object> Mutate(string route, string operation, Document doc, Tree tree, SectionArguments args,
            Dictionary<string, object> payload, string[] envelope, string fingerprint)
        {
            var dryRun = args.Boolean("dry_run", true);
            var field = operation == "create" ? "specs" : "operations";
            args.Keys(envelope.Concat(new[] { "dry_run", dryRun ? field : "plan_id" }).ToArray());
            var scope = _queries.Revision.Current(doc);
            if (operation == "create") scope += "/" + _camera.Scope(doc);
            var id = dryRun ? "" : args.Text("plan_id");
            var key = dryRun ? "" : args.Text("idempotency_key");
            if (!dryRun && VisualPlans.Replay(route, fingerprint, scope, id, key, out var replay)) return replay;
            var spec = dryRun ? args.Raw(field) : _plans.Spec(id, route, scope);
            var details = new Dictionary<string, object>();
            var count = operation == "create"
                ? Create(doc, tree, spec, dryRun, evidence => Confirm(route, scope, spec, evidence, dryRun, ref id), details)
                : Organize(doc, tree, spec, dryRun, evidence => Confirm(route, scope, spec, evidence, dryRun, ref id), details);
            details["plan_id"] = id;
            details["visual_scope"] = scope;
            var verified = dryRun ? 0 : count;
            var result = WriteHandlers.Sealed(route, payload, details, count, verified, verified,
                dryRun ? VerificationSources.NotApplicable : VerificationSources.SavedViewpointReread, dryRun);
            if (!dryRun) IdempotencyLedger.Remember(key, result);
            return result;
        }

        private void Confirm(string route, string scope, object spec, object evidence, bool dryRun, ref string id)
        {
            if (dryRun) id = _plans.Add(route, scope, spec, evidence);
            else _plans.Consume(id, route, scope, evidence);
        }

        private int Create(Document doc, Tree tree, object raw, bool dryRun, Action<object> confirm, Dictionary<string, object> details)
        {
            var specs = SectionArguments.List(raw, "specs", 1, 32);
            var activeScope = _camera.Scope(doc);
            var candidates = new List<(GroupItem Parent, string[] Missing, SavedViewpoint Saved, object Evidence)>();
            try
            {
                foreach (var input in specs)
                {
                    var spec = SectionArguments.Object(input, "spec");
                    spec.Keys("name", "folder", "source", "include", "create_folder_path");
                    if (spec.Has("include") && spec.Array("include").Count > 0)
                        throw new SectionException("unsupported_visual_attribute", "General viewpoint creation currently verifies camera attributes.");
                    var name = spec.Text("name");
                    var parent = tree.Folder(spec, "folder");
                    var folders = spec.Has("create_folder_path") ? spec.Array("create_folder_path", 0, 32)
                        .Select(path => SectionArguments.String(path, "create_folder_path")).ToArray() : Array.Empty<string>();
                    var missing = ResolveExistingFolders(ref parent, folders);
                    if (missing.Length == 0) CheckName(parent, name);
                    if (candidates.Any(candidate => Equals(candidate.Parent, parent) && candidate.Missing.SequenceEqual(missing, StringComparer.OrdinalIgnoreCase) &&
                        Same(candidate.Saved.DisplayName, name)))
                        throw new SectionException("viewpoint_exists", "Two requests use the same destination name.");
                    using (var view = Source(doc, spec.Object("source")))
                    using (var camera = CameraService.CameraOnly(doc, view))
                    {
                        var evidence = CameraService.Evidence(doc, camera);
                        candidates.Add((parent, missing, new SavedViewpoint(camera) { DisplayName = name, Guid = Guid.NewGuid() }, evidence));
                    }
                }
                confirm(new object[] { tree.Revision, candidates.Select(candidate => candidate.Evidence).ToArray() });
                details["planned_viewpoints"] = candidates.Select(candidate => new Dictionary<string, object>
                { ["name"] = candidate.Saved.DisplayName, ["folder"] = tree.Reference(candidate.Parent),
                    ["new_folders"] = candidate.Missing, ["include"] = new[] { "camera" } }).ToArray();
                if (dryRun) return candidates.Count;
                var inserted = new List<(GroupItem Parent, Guid Id, string Name)>();
                var addedFolders = new List<(GroupItem Parent, FolderItem Folder)>();
                try
                {
                    foreach (var candidate in candidates)
                    {
                        if (_camera.Scope(Router.RequireDocument()) != activeScope)
                            throw new SectionException("visual_scope_changed", "The active 3D view changed during viewpoint creation.");
                        var parent = EnsureFolders(doc, candidate.Parent, candidate.Missing, addedFolders);
                        CheckName(parent, candidate.Saved.DisplayName);
                        inserted.Add((parent, candidate.Saved.Guid, candidate.Saved.DisplayName));
                        doc.SavedViewpoints.AddCopy(parent, candidate.Saved);
                        var live = FindInserted(doc, parent, candidate.Saved.Guid, candidate.Saved.DisplayName);
                        if (live == null || live.ContainsAppearanceOverrides || live.ContainsVisibilityOverrides)
                            throw new SectionException("viewpoint_verification_failed", "The inserted camera viewpoint could not be resolved.");
                        using (var view = live.Viewpoint)
                            if (CanonicalPayload.Hash(CameraService.Evidence(doc, view)) != CanonicalPayload.Hash(candidate.Evidence))
                                throw new SectionException("viewpoint_verification_failed", "The saved camera differed from its planned pose.");
                    }
                }
                catch (Exception ex)
                {
                    if (_camera.Scope(Router.RequireDocument()) != activeScope)
                        throw new SectionException("viewpoint_rollback_failed", "The active 3D view changed before insertions could be reconciled.");
                    foreach (var candidate in inserted.AsEnumerable().Reverse())
                    {
                        var live = FindInserted(doc, candidate.Parent, candidate.Id, candidate.Name);
                        if (live != null && !doc.SavedViewpoints.Remove(candidate.Parent, live))
                            throw new SectionException("viewpoint_rollback_failed", "Failed to remove an inserted viewpoint after " + ex.Message);
                    }
                    foreach (var added in addedFolders.AsEnumerable().Reverse())
                        if (added.Folder.Children.Count > 0 || !doc.SavedViewpoints.Remove(added.Parent, added.Folder))
                            throw new SectionException("viewpoint_rollback_failed", "Failed to remove an added folder after " + ex.Message);
                    throw new SectionException("viewpoint_verification_failed", ex.Message);
                }
                var after = new Tree(doc, ModelQueryService.Budget());
                details["viewpoints"] = inserted.Select(item => after.Reference(FindInserted(doc, item.Parent, item.Id, item.Name))).ToArray();
                details["attributes_verified"] = new[] { "camera" };
                return candidates.Count;
            }
            finally
            {
                foreach (var candidate in candidates) candidate.Saved.Dispose();
            }
        }

        private static string[] ResolveExistingFolders(ref GroupItem parent, string[] parts)
        {
            for (var i = 0; i < parts.Length; i++)
            {
                var next = MatchingFolder(parent, parts[i]);
                if (next == null) return parts.Skip(i).ToArray();
                parent = next;
            }
            return Array.Empty<string>();
        }

        private static GroupItem EnsureFolders(Document doc, GroupItem parent, IEnumerable<string> parts,
            List<(GroupItem Parent, FolderItem Folder)> added)
        {
            foreach (var name in parts)
            {
                var next = MatchingFolder(parent, name);
                if (next == null)
                {
                    using (var folder = new FolderItem { DisplayName = name }) doc.SavedViewpoints.AddCopy(parent, folder);
                    next = MatchingFolder(parent, name);
                    if (next == null) throw new SectionException("viewpoint_verification_failed", "An import folder did not appear after creation.");
                    added.Add((parent, next));
                }
                parent = next;
            }
            return parent;
        }

        private static FolderItem MatchingFolder(GroupItem parent, string name)
        {
            var matches = parent.Children.Where(child => Same(child.DisplayName, name)).Take(2).ToArray();
            if (matches.Length == 0) return null;
            if (matches.Length == 1 && matches[0] is FolderItem folder) return folder;
            throw new SectionException("ambiguous_reference", "A destination path does not identify a unique folder: " + name);
        }

        private Viewpoint Source(Document doc, SectionArguments args)
        {
            switch (args.Text("kind"))
            {
                case "current":
                    args.Keys("kind");
                    return doc.ActiveView.CreateViewpointCopy();
                case "pose":
                    args.Keys("kind", "pose");
                    return _camera.BuildDetached(doc, "set_pose", args.Object("pose"), ModelQueryService.Budget());
                case "fit":
                    args.Keys("kind", "fit");
                    return _camera.BuildDetached(doc, "fit", args.Object("fit"), ModelQueryService.Budget());
                case "clash_view":
                    args.Keys("kind", "target");
                    var clashes = VisualTargets.Clashes(doc, args.Object("target"));
                    if (clashes.Length != 1) throw new SectionException("ambiguous_reference", "Choose an individual clash for its native camera.");
                    return doc.GetClash().TestsData.TestsViewpointForResult(clashes[0]) ??
                        throw new SectionException("not_found", "The clash has no native camera.");
                default: throw SectionArguments.Invalid("kind", "a viewpoint source");
            }
        }

        private static SavedViewpoint FindInserted(Document doc, GroupItem parent, Guid id, string name)
        {
            var byGuid = doc.SavedViewpoints.ResolveGuid(id) as SavedViewpoint;
            if (byGuid != null && Equals(byGuid.Parent, parent) && Same(byGuid.DisplayName, name)) return byGuid;
            return parent.Children.OfType<SavedViewpoint>().SingleOrDefault(item => Same(item.DisplayName, name));
        }

        private static int Organize(Document doc, Tree tree, object raw, bool dryRun, Action<object> confirm, Dictionary<string, object> details)
        {
            var args = SectionArguments.Object(SectionArguments.List(raw, "operations", 1, 1)[0], "operation");
            var kind = args.Choice("kind", null, "create_folder", "rename", "move", "delete");
            args.Keys(kind == "create_folder" ? new[] { "kind", "name", "parent" } :
                kind == "rename" ? new[] { "kind", "name", "ref" } :
                kind == "move" ? new[] { "kind", "ref", "parent", "before" } : new[] { "kind", "ref", "recursive" });
            var item = kind == "create_folder" ? null : tree.Resolve(args.Object("ref"));
            if (item != null && !(item is SavedViewpoint) && !(item is FolderItem) || Equals(item, tree.Root))
                throw new SectionException("invalid_viewpoint_type", "Choose a static viewpoint or a folder below the root.");
            var parent = kind == "create_folder" || kind == "move" ? tree.Folder(args, "parent") : item.Parent;
            var name = kind == "create_folder" || kind == "rename" ? args.Text("name") : item.DisplayName;
            var sibling = args.Has("before") ? tree.Resolve(args.Object("before")) : null;
            if (sibling != null && (!Equals(sibling.Parent, parent) || Equals(sibling, item)))
                throw new SectionException("invalid_destination", "The reorder anchor must be another child of the destination.");
            if (kind != "delete") CheckName(parent, name, item);
            if (kind == "move")
                for (var group = parent; group != null; group = group.Parent)
                    if (Equals(group, item)) throw new SectionException("folder_cycle", "A folder cannot contain itself.");
            var subtree = kind == "delete" ? tree.Descendants(item).Prepend(item).ToArray() : Array.Empty<SavedItem>();
            if (kind == "delete")
            {
                if (subtree.Length > 1 && !args.Boolean("recursive", false))
                    throw new SectionException("recursive_confirmation_required", "Preview the subtree with recursive enabled.");
                if (subtree.Any(entry => Equals(entry, doc.SavedViewpoints.CurrentSavedViewpoint)))
                    throw new SectionException("active_viewpoint", "Activate a viewpoint outside the subtree before deleting it.");
            }
            var review = item == null ? null : Review(item);
            details["planned"] = new Dictionary<string, object> { ["kind"] = kind, ["item"] = tree.Reference(item),
                ["parent"] = tree.Reference(parent), ["name"] = name, ["affected_count"] = kind == "delete" ? subtree.Length : 1,
                ["affected_sample"] = subtree.Take(64).Select(entry => tree.Describe(entry, false, false)).ToArray() };
            confirm(new object[] { tree.Revision, review, subtree.Select(Review).ToArray(), tree.Reference(doc.SavedViewpoints.CurrentSavedViewpoint) });
            if (dryRun) return 1;
            var data = doc.SavedViewpoints;
            if (kind == "create_folder")
            {
                using (var folder = new FolderItem { DisplayName = name }) data.AddCopy(parent, folder);
                item = parent.Children.OfType<FolderItem>().SingleOrDefault(child => Same(child.DisplayName, name));
                if (item == null) throw new SectionException("viewpoint_verification_failed", "The folder did not appear after creation.");
            }
            else if (kind == "delete")
            {
                if (!data.Remove(parent, item) || parent.Children.Any(child => Equals(child, item)))
                    throw new SectionException("viewpoint_verification_failed", "The saved item did not verify as removed.");
                details["deleted_count"] = subtree.Length;
                return 1;
            }
            else
            {
                var guid = item.Guid;
                var identity = data.CreateReference(item);
                using (identity)
                {
                    if (kind == "rename") data.EditDisplayName(item, name);
                    else
                    {
                        var origin = item.Parent;
                        var oldIndex = Index(origin, item);
                        var newIndex = sibling == null ? parent.Children.Count : Index(parent, sibling);
                        if (Equals(origin, parent) && newIndex > oldIndex) newIndex--;
                        if (!Equals(origin, parent) || oldIndex != newIndex) data.Move(origin, oldIndex, parent, newIndex);
                    }
                    item = guid == Guid.Empty ? data.ResolveReference(identity) : data.ResolveGuid(guid);
                }
                if (item == null || !string.Equals(item.DisplayName, name, StringComparison.Ordinal) || !Equals(item.Parent, parent) ||
                    CanonicalPayload.Hash(review) != CanonicalPayload.Hash(Review(item)))
                    throw new SectionException("viewpoint_verification_failed", "The host did not verify the destination and review comments.");
                if (kind == "move" && (sibling == null ? Index(parent, item) != parent.Children.Count - 1 :
                    Index(parent, item) + 1 != Index(parent, sibling)))
                    throw new SectionException("viewpoint_verification_failed", "The host did not verify the planned order.");
            }
            details["item"] = new Tree(doc, ModelQueryService.Budget()).Reference(item);
            return 1;
        }

        private static object Review(SavedItem item) => item.Comments.Select(comment =>
            new object[] { comment.Id, comment.Author, comment.Body, comment.Status.ToString(), comment.CreationDate.ToString("O") }).ToArray();

        private static int Index(GroupItem parent, SavedItem item)
        {
            for (var i = 0; i < parent.Children.Count; i++)
                if (Equals(parent.Children[i], item)) return i;
            throw new SectionException("plan_stale", "The saved item is no longer in its expected folder.");
        }

        private static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

        private static void CheckName(GroupItem parent, string name, SavedItem except = null)
        {
            if (parent.Children.Any(child => !Equals(child, except) && Same(child.DisplayName, name)))
                throw new SectionException("viewpoint_exists", "The destination already contains an item with that name.");
        }

        private static Dictionary<string, object> List(Tree tree, SectionArguments args, string fingerprint, string modelRevision)
        {
            var folder = tree.Folder(args, "folder");
            var all = args.Boolean("recursive", false) ? tree.Descendants(folder) : folder.Children.AsEnumerable();
            var name = args.Text("name_contains", "");
            var types = args.Has("types") ? args.Array("types", 1, 4).Select(value => SectionArguments.String(value, "types")).ToArray() : null;
            var limit = args.Int("limit", 1, 200, 50);
            var key = CanonicalPayload.Hash(new object[] { fingerprint, modelRevision, tree.Revision, tree.Reference(folder), name,
                types, args.Boolean("recursive", false) });
            var offset = 0;
            if (args.Has("cursor"))
            {
                var parts = args.Text("cursor").Split('/');
                if (parts.Length != 2 || parts[0] != key || !int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out offset))
                    throw new SectionException("viewpoint_cursor_stale", "Repeat the first page to use the current saved-viewpoint tree.");
            }
            var items = all.Where(item => item.DisplayName.IndexOf(name, StringComparison.OrdinalIgnoreCase) >= 0 &&
                (types == null || types.Contains(Tree.Kind(item)))).Skip(offset).Take(limit + 1).ToArray();
            return new Dictionary<string, object> { ["items"] = items.Take(limit).Select(item => tree.Describe(item, false, false)).ToArray(),
                ["next_cursor"] = items.Length > limit ? key + "/" + (offset + limit).ToString(CultureInfo.InvariantCulture) : null,
                ["document_fingerprint"] = fingerprint, ["tree_revision"] = tree.Revision,
                ["active_ref"] = tree.Reference(tree.Document.SavedViewpoints.CurrentSavedViewpoint) };
        }

        private sealed class Tree
        {
            public readonly Document Document;
            public readonly FolderItem Root;
            public readonly string Revision;
            private readonly Action _check;
            private readonly SavedItem[] _items;
            private readonly Dictionary<Guid, int> _guidCounts;

            public Tree(Document doc, Action check)
            {
                Document = doc;
                Root = doc.SavedViewpoints.RootItem;
                _check = check;
                _items = Descendants(Root).ToArray();
                _guidCounts = _items.Where(item => item.Guid != Guid.Empty).GroupBy(item => item.Guid)
                    .ToDictionary(group => group.Key, group => group.Count());
                Revision = CanonicalPayload.Hash(_items.Select(item =>
                    new object[] { item.Guid.ToString(), item.Parent?.Guid.ToString(), item.DisplayName, Kind(item), Path(item) }).ToArray());
            }

            public IEnumerable<SavedItem> Descendants(SavedItem item)
            {
                if (!(item is GroupItem group)) yield break;
                var stack = new Stack<IEnumerator<SavedItem>>();
                stack.Push(group.Children.GetEnumerator());
                try
                {
                    while (stack.Count > 0)
                    {
                        _check();
                        var top = stack.Peek();
                        if (!top.MoveNext()) { stack.Pop().Dispose(); continue; }
                        yield return top.Current;
                        if (top.Current is GroupItem nested) stack.Push(nested.Children.GetEnumerator());
                    }
                }
                finally { foreach (var remaining in stack) remaining.Dispose(); }
            }

            private string[] Path(SavedItem item)
            {
                var path = new Stack<string>();
                for (var cursor = item; cursor != null && !Equals(cursor, Root); cursor = cursor.Parent)
                    path.Push(cursor.DisplayName);
                return path.ToArray();
            }

            public static string Kind(SavedItem item) => item is FolderItem ? "folder" :
                item is SavedViewpoint ? "viewpoint" : item.GetType().Name.Contains("Animation") ? "animation" : "other";

            public Dictionary<string, object> Reference(SavedItem item)
            {
                if (item == null) return null;
                if (Equals(Root, item)) return new Dictionary<string, object> { ["folder_path"] = Array.Empty<string>() };
                if (item.Guid != Guid.Empty && _guidCounts.TryGetValue(item.Guid, out var count) && count == 1)
                    return new Dictionary<string, object> { ["guid"] = item.Guid.ToString() };
                return new Dictionary<string, object> { ["tree_revision"] = Revision,
                    ["index_path"] = Document.SavedViewpoints.CreateIndexPath(item).ToArray() };
            }

            public GroupItem Folder(SectionArguments args, string key) => !args.Has(key) ? Root :
                Resolve(args.Object(key)) as FolderItem ?? throw new SectionException("invalid_destination", "Select a saved-viewpoint folder.");

            public SavedItem Resolve(SectionArguments args)
            {
                if (args.Has("guid"))
                {
                    args.Keys("guid");
                    if (!Guid.TryParse(args.Text("guid"), out var guid) || guid == Guid.Empty)
                        throw SectionArguments.Invalid("guid", "a nonzero saved viewpoint GUID");
                    return Unique(_items.Where(item => item.Guid == guid));
                }
                if (args.Has("index_path"))
                {
                    args.Keys("index_path", "tree_revision");
                    if (args.Text("tree_revision") != Revision)
                        throw new SectionException("plan_stale", "The saved viewpoint hierarchy has changed.");
                    var indices = args.Array("index_path", 1, 128).Select(value => SectionArguments.Integer(value, "index_path", 0, int.MaxValue));
                    return Document.SavedViewpoints.ResolveIndexPath(indices) ?? throw new SectionException("not_found", "The saved item is unavailable.");
                }
                args.Keys("folder_path", "name");
                GroupItem parent = Root;
                if (args.Has("folder_path"))
                    foreach (var part in args.Array("folder_path", 0, 32).Select(value => SectionArguments.String(value, "folder_path")))
                        parent = (GroupItem)Unique(parent.Children.OfType<FolderItem>().Where(item => Same(item.DisplayName, part)));
                return args.Has("name") ? Unique(parent.Children.Where(item => Same(item.DisplayName, args.Text("name")))) : parent;
            }

            public Dictionary<string, object> Describe(SavedItem item, bool camera, bool comments)
            {
                var data = new Dictionary<string, object> { ["ref"] = Reference(item), ["name"] = item.DisplayName,
                    ["type"] = Kind(item), ["path"] = Path(item), ["parent"] = Reference(item.Parent),
                    ["comment_count"] = item.Comments.Count, ["active"] = Equals(item, Document.SavedViewpoints.CurrentSavedViewpoint) };
                if (comments) data["comments"] = Review(item);
                if (item is SavedViewpoint saved)
                {
                    data["contains_visibility_overrides"] = saved.ContainsVisibilityOverrides;
                    data["contains_appearance_overrides"] = saved.ContainsAppearanceOverrides;
                    if (camera)
                    {
                        data["review_component_support"] = ComponentSupport(saved);
                        using (var view = saved.Viewpoint) data["camera"] = CameraService.DescribeSaved(Document, view);
                    }
                }
                return data;
            }

            private static SavedItem Unique(IEnumerable<SavedItem> candidates)
            {
                var matches = candidates.Take(2).ToArray();
                if (matches.Length != 1)
                    throw new SectionException(matches.Length == 0 ? "not_found" : "ambiguous_reference",
                        "Resolve one saved item by its native reference.");
                return matches[0];
            }
        }
    }
}
