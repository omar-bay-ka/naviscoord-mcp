using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal sealed class ReviewService
    {
        internal const string ReadRoute = "review/comments";
        internal const string WriteRoute = "review/edit_comments";
        private static readonly string[] Sources = { "viewpoint", "selection_set", "search_set", "clash" };
        private readonly ModelRevision _revision;
        private readonly VisualPlans _plans = new VisualPlans();

        internal ReviewService(ModelRevision revision) { _revision = revision; }

        internal static Dictionary<string, object> Capabilities() => new Dictionary<string, object>
        {
            ["comment_sources"] = Sources,
            ["unavailable_comment_sources"] = new[] { "tag" },
            ["comment_statuses"] = Enum.GetNames(typeof(CommentStatus)),
            ["comment_edit_preserves_id"] = false,
            ["native_markup_creation"] = false,
            ["working_view_redline_json_api"] = typeof(View).GetMethod("GetRedlines", Type.EmptyTypes) != null,
            ["native_viewpoint_xml_transfer"] = false,
            ["approval"] = ReviewApproval.OperatorConfigured,
            ["general_image_capture"] = true
        };

        internal static Dictionary<string, object> CommentRow(Comment comment) => new Dictionary<string, object>
        {
            ["native_id"] = comment.Id, ["body"] = comment.Body, ["author"] = comment.Author,
            ["status"] = comment.Status.ToString(),
            ["created_at"] = comment.CreationDate.ToString("o", CultureInfo.InvariantCulture)
        };

        private static IEnumerable<SavedItem> Descendants(GroupItem root, Action check)
        {
            var stack = new Stack<SavedItem>(root.Children.Reverse());
            while (stack.Count > 0)
            {
                check();
                var item = stack.Pop();
                yield return item;
                if (item is GroupItem group)
                    foreach (var child in group.Children.Reverse()) stack.Push(child);
            }
        }

        private static string OwnerType(SavedItem item)
        {
            if (item is SavedViewpoint) return "viewpoint";
            if (item is SelectionSet set) return set.HasSearch ? "search_set" : "selection_set";
            if (item is ClashResult || item is ClashResultGroup) return "clash";
            return "";
        }

        private static SavedItem Owner(Document doc, string type, Guid id)
        {
            var item = type == "viewpoint" ? doc.SavedViewpoints.ResolveGuid(id) :
                type == "clash" ? doc.GetClash().TestsData.ResolveGuid(id) : doc.SelectionSets.ResolveGuid(id);
            return item != null && OwnerType(item) == type ? item :
                throw new SectionException("comment_owner_unavailable", "The native review object could not be resolved.");
        }

        private static Guid ParseGuid(string text)
        {
            if (!Guid.TryParse(text, out var id) || id == Guid.Empty)
                throw SectionArguments.Invalid("owner_guid", "an existing native GUID");
            return id;
        }

        internal Dictionary<string, object> Read(Dictionary<string, object> payload, JobManager.Job job = null)
        {
            try
            {
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("source", "owner_guid", "expected_document_fingerprint");
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active review document changed.");
                var source = args.Choice("source", "all", Sources.Prepend("all").ToArray());
                if (args.Has("owner_guid") && source == "all")
                    throw SectionArguments.Invalid("source", "a single native review owner type");
                var check = ModelQueryService.Budget(job);
                var owners = new List<IEnumerable<SavedItem>>();
                if (args.Has("owner_guid")) owners.Add(new[] { Owner(doc, source, ParseGuid(args.Text("owner_guid"))) });
                else
                {
                    if (source == "all" || source == "viewpoint") owners.Add(Descendants(doc.SavedViewpoints.RootItem, check));
                    if (source == "all" || source.EndsWith("_set", StringComparison.Ordinal))
                        owners.Add(Descendants(doc.SelectionSets.RootItem, check));
                    if (source == "all" || source == "clash") owners.Add(Descendants(doc.GetClash().TestsData.Value.TestsRoot, check));
                }
                var rows = new List<Dictionary<string, object>>();
                var limitReached = false;
                foreach (var item in owners.SelectMany(list => list))
                {
                    var type = OwnerType(item);
                    if (type.Length == 0 || source != "all" && type != source || item.Comments.Count == 0) continue;
                    var count = item.Comments.Count;
                    var collection = Snapshot(item);
                    var collectionKey = CanonicalPayload.Hash(collection);
                    for (var index = 0; index < count; index++)
                    {
                        check();
                        if (rows.Count >= 2000) { limitReached = true; break; }
                        var row = collection[index];
                        var nativeId = item.Comments[index].Id;
                        row["source"] = type;
                        row["owner_guid"] = item.Guid == Guid.Empty ? null : item.Guid.ToString("D");
                        row["owner_name"] = TextLimits.Truncate(item.DisplayName ?? "", 256);
                        row["collection_revision"] = collectionKey;
                        row["legacy_signature"] = nativeId == 0 ? CanonicalPayload.Hash(CommentRow(item.Comments[index])) : null;
                        rows.Add(row);
                    }
                    if (limitReached) break;
                }
                return new Dictionary<string, object>
                {
                    ["rows"] = rows, ["exhaustive"] = !limitReached,
                    ["limitation"] = limitReached ? "comment_capture_budget" : null,
                    ["document_fingerprint"] = fingerprint, ["model_revision"] = _revision.Current(doc),
                    ["comment_sources"] = Sources, ["unsupported_sources"] = new[] { "tag" },
                    ["native_statuses"] = Enum.GetNames(typeof(CommentStatus))
                };
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        private static Dictionary<string, object>[] Snapshot(SavedItem item) => item.Comments.Select(CommentRow).ToArray();

        internal Dictionary<string, object> Edit(Dictionary<string, object> payload)
        {
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var refusal = WriteHandlers.MutationPreflight(WriteRoute, payload);
                if (refusal != null) return refusal;
                var args = new SectionArguments(payload);
                var dry = args.Boolean("dry_run", true);
                args.Keys("dry_run", "idempotency_key", "target_id", "expected_document_fingerprint", dry ? "request" : "plan_id");
                var doc = Router.RequireDocument();
                var scope = fingerprint + ":" + _revision.Current(doc);
                var plan = dry ? "" : args.Text("plan_id");
                var key = dry ? "" : args.Text("idempotency_key");
                if (!dry && VisualPlans.Replay(WriteRoute, fingerprint, scope, plan, key, out var replay)) return replay;
                var raw = dry ? args.Raw("request") : _plans.Spec(plan, WriteRoute, scope);
                var request = SectionArguments.Object(raw, "request");
                request.Keys("operation", "source", "owner_guid", "native_id", "legacy_signature", "collection_revision",
                    "body", "status", "allow_identity_replacement");
                var type = request.Choice("source", "", Sources);
                var id = ParseGuid(request.Text("owner_guid"));
                var owner = Owner(doc, type, id);
                var op = request.Choice("operation", "", "add", "edit", "delete");
                var before = Snapshot(owner);
                var beforeKey = CanonicalPayload.Hash(before);
                var index = -1;
                if (op != "add")
                {
                    var nativeId = request.Int("native_id", 0, int.MaxValue, 0);
                    var legacy = nativeId == 0 ? request.Text("legacy_signature", "") : "";
                    if (nativeId == 0 && request.Text("collection_revision", "") != beforeKey)
                        throw new SectionException("comment_collection_changed", "The legacy comment collection no longer matches.");
                    var matches = Enumerable.Range(0, before.Length).Where(i => owner.Comments[i].Id == nativeId &&
                        (nativeId != 0 || CanonicalPayload.Hash(before[i]) == legacy)).ToArray();
                    if (matches.Length != 1)
                        throw new SectionException("comment_reference_ambiguous", "The native comment could not be identified uniquely.");
                    index = matches[0];
                }
                var body = request.Has("body") ? request.Text("body") : null;
                if (body != null && (body.Length > 8000 || string.IsNullOrWhiteSpace(body)))
                    throw SectionArguments.Invalid("body", "between 1 and 8,000 nonblank characters");
                if (op == "add" && body == null || op == "edit" && body == null && !request.Has("status") ||
                    op == "delete" && (body != null || request.Has("status")))
                    throw SectionArguments.Invalid("request", "the fields required by the selected comment operation");
                var status = (CommentStatus)Enum.Parse(typeof(CommentStatus),
                    request.Choice("status", "New", Enum.GetNames(typeof(CommentStatus))));
                if (op == "edit" && !request.Boolean("allow_identity_replacement", false))
                    throw new SectionException("comment_identity_replacement_required",
                        "The SDK exposes read-only comment fields. Confirm replacement to update this comment with a new ID and author attribution.");
                var evidence = new[] { beforeKey, type, id.ToString("D"), op };
                var reply = new Dictionary<string, object> { ["source"] = type, ["owner_guid"] = id.ToString("D"),
                    ["operation"] = op, ["visual_scope"] = scope, ["original_comment"] = index < 0 ? null : before[index],
                    ["native_statuses"] = Enum.GetNames(typeof(CommentStatus)), ["replaces_native_identity"] = op == "edit" };
                if (dry)
                {
                    reply["plan_id"] = _plans.Add(WriteRoute, scope, raw, evidence);
                    return WriteHandlers.Sealed(WriteRoute, payload, reply, 1, 0, 0, VerificationSources.NotApplicable, true);
                }
                _plans.Consume(plan, WriteRoute, scope, evidence);
                reply["plan_id"] = plan;
                using (var revised = new CommentCollection())
                {
                    for (var i = 0; i < before.Length; i++)
                    {
                        if (i == index && op == "delete") continue;
                        if (i != index) { revised.Add(owner.Comments[i]); continue; }
                        using (var changed = doc.CreateCommentWithUniqueId(body ?? owner.Comments[i].Body,
                            request.Has("status") ? status : owner.Comments[i].Status))
                            revised.Add(changed);
                    }
                    if (op == "add")
                        using (var comment = doc.CreateCommentWithUniqueId(body, status)) revised.Add(comment);
                    var expected = CanonicalPayload.Hash(revised.Select(CommentRow).ToArray());
                    if (type == "viewpoint") doc.SavedViewpoints.EditComments(owner, revised);
                    else if (type == "clash") doc.GetClash().TestsData.TestsEditResultComments((ClashResult)owner, revised);
                    else doc.SelectionSets.EditComments(owner, revised);
                    var actual = Snapshot(Owner(doc, type, id));
                    var verified = expected == CanonicalPayload.Hash(actual);
                    reply["collection_revision"] = CanonicalPayload.Hash(actual);
                    if (verified && op != "delete") reply["comment"] = actual[op == "add" ? actual.Length - 1 : index];
                    var response = WriteHandlers.Sealed(WriteRoute, payload, reply, 1, 1, verified ? 1 : 0,
                        VerificationSources.SavedItemReread);
                    IdempotencyLedger.Remember(key, response);
                    return response;
                }
            }
            catch (SectionException error) { return WriteHandlers.Refusal(WriteRoute, error.Code, fingerprint, error.Message); }
        }

        internal Dictionary<string, object> Capture(Dictionary<string, object> payload)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "expected_model_revision", "width", "height", "anchors_m", "match_viewport");
                var doc = Router.RequireDocument();
                var fingerprint = DocumentContext.Fingerprint(doc);
                var revision = _revision.Current(doc);
                if (!CameraService.HasView(doc) || args.Text("expected_document_fingerprint") != fingerprint ||
                    args.Text("expected_model_revision") != revision)
                    throw new SectionException("visual_scope_changed", "The view or model revision no longer matches.");
                var view = doc.ActiveView;
                var matchViewport = args.Boolean("match_viewport", false);
                var width = matchViewport ? view.Width : args.Int("width", 160, 3840, 1200);
                var height = matchViewport ? view.Height : args.Int("height", 120, 2160, 800);
                if (width < 64 || height < 64 || width > 3840 || height > 2160)
                    throw new SectionException("viewport_size_unsupported", "The active viewport dimensions cannot be captured.");
                var matchingAspect = view.Width > 0 && view.Height > 0 && (long)view.Width * height == (long)view.Height * width;
                var scale = VisualTargets.MetreScale(doc);
                IEnumerable<object> anchors = args.Has("anchors_m") ? args.Array("anchors_m", 0, 128) : Array.Empty<object>();
                var anchorStates = new List<string>();
                var projected = anchors.Select(raw =>
                {
                    var point = SectionArguments.Vector(raw, "anchors_m");
                    var world = VisualTargets.Native(point, scale);
                    var pixel = matchingAspect ? view.ProjectPoint(world, true, true) : null;
                    if (pixel == null || pixel.X < 0 || pixel.X >= view.Width || pixel.Y < 0 || pixel.Y >= view.Height)
                    {
                        anchorStates.Add(matchingAspect ? "offscreen_or_clipped" : "viewport_aspect_mismatch");
                        return null;
                    }
                    anchorStates.Add("projected_visibility_unverified");
                    return new[] { pixel.X * (double)width / view.Width, pixel.Y * (double)height / view.Height };
                }).ToArray();
                view.RequestDelayedRedraw(ViewRedrawRequests.All);
                using (var prior = view.CreateViewpointCopy())
                using (var image = view.GenerateImage(ImageGenerationStyle.Scene, width, height, true))
                using (var after = view.CreateViewpointCopy())
                {
                    if (image == null || image.Width != width || image.Height != height)
                        throw new SectionException("render_not_ready", "Navisworks did not render the requested dimensions.");
                    if (_revision.Current(doc) != revision || !CameraService.SameComponents(doc, prior, after))
                        throw new SectionException("visual_scope_changed", "The model or camera changed while rendering.");
                    var reply = ReportHandlers.Encode(image, null);
                    reply["document_fingerprint"] = fingerprint;
                    reply["model_revision"] = revision;
                    reply["camera"] = CameraService.DescribeSaved(doc, prior);
                    reply["renderer"] = "navisworks_scene";
                    reply["projected_points"] = projected;
                    reply["anchor_states"] = anchorStates;
                    reply["viewport_width"] = view.Width;
                    reply["viewport_height"] = view.Height;
                    reply["projection_status"] = matchingAspect ? "projected_on_matching_viewport" : "viewport_aspect_mismatch";
                    return reply;
                }
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        internal const string MotionRoute = "review/capture_motion";

        internal Dictionary<string, object> CaptureMotion(Dictionary<string, object> payload)
        {
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var refused = WriteHandlers.MutationPreflight(MotionRoute, payload);
                if (refused != null) return refused;
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "expected_model_revision", "target_id", "width", "height", "motion");
                var scratchRoot = Environment.GetEnvironmentVariable("NAVISCOORD_SIMULATION_SCRATCH_ROOT");
                if (string.IsNullOrWhiteSpace(scratchRoot) || string.IsNullOrWhiteSpace(doc.FileName) ||
                    !string.Equals(Path.GetExtension(doc.FileName), ".nwf", StringComparison.OrdinalIgnoreCase) ||
                    !new PathPolicy(new[] { scratchRoot }).ResolveFile(doc.FileName, true).Allowed)
                    throw new SectionException("scratch_document_required", "Open a disposable NWF under the configured simulation scratch root.");
                if (fingerprint != DocumentContext.Fingerprint(doc) || args.Text("expected_model_revision") != _revision.Current(doc))
                    throw new SectionException("visual_scope_changed", "The scratch document or model revision changed.");
                var check = ModelQueryService.Budget();
                var seen = new HashSet<string>(StringComparer.Ordinal);
                var groups = new List<(ModelItem[] Items, double[][] Matrix)>();
                var scale = VisualTargets.MetreScale(doc);
                foreach (var raw in args.Array("motion", 1, 64))
                {
                    var group = SectionArguments.Object(raw, "motion");
                    group.Keys("path_ids", "matrix_m");
                    var items = group.Array("path_ids", 1, 5000).Select(entry =>
                    {
                        check();
                        var path = SectionArguments.String(entry, "path_ids");
                        var item = NavisContext.Resolve(doc, path);
                        if (!seen.Add(path) || item == null || !item.HasGeometry || item.Children.Any() ||
                            !item.Geometry.PermanentOverrideTransform.IsIdentity() ||
                            !item.Geometry.ActiveTransform.TolerantEquals(item.Geometry.PermanentTransform, 1e-8))
                            throw new SectionException("scratch_geometry_unverified", "Motion requires distinct leaf geometry with identity overrides.");
                        return item;
                    }).ToArray();
                    if (seen.Count > 5000) throw new SectionException("motion_budget", "Motion exceeds the frame geometry budget.");
                    var matrix = group.Array("matrix_m", 3, 3).Select(row => SectionArguments.List(row, "matrix_m", 4, 4)
                        .Select(value => SectionArguments.Numeric(value, "matrix_m")).ToArray()).ToArray();
                    foreach (var row in matrix) row[3] /= scale;
                    groups.Add((items, matrix));
                }
                var touched = new List<ModelItem>();
                Dictionary<string, object> frame = null;
                var restored = false;
                string detail = null;
                try
                {
                    foreach (var group in groups)
                    {
                        touched.AddRange(group.Items);
                        using (var transform = ProjectManagement.NativeTransform(group.Matrix))
                        {
                            doc.Models.OverridePermanentTransform(group.Items, transform, false);
                            if (group.Items.Any(item => !item.Geometry.PermanentOverrideTransform.TolerantEquals(transform, 1e-8)))
                                throw new SectionException("motion_unverified", "The host did not verify the requested leaf transform.");
                        }
                    }
                    frame = Capture(new Dictionary<string, object>
                    {
                        ["expected_document_fingerprint"] = DocumentContext.Fingerprint(doc),
                        ["expected_model_revision"] = _revision.Current(doc),
                        ["width"] = args.Int("width", 160, 3840), ["height"] = args.Int("height", 120, 2160)
                    });
                    if (!frame.ContainsKey("base64")) detail = Json.Str(frame, "detail", "Scratch frame capture failed.");
                }
                catch (Exception error) { detail = error.Message; }
                finally
                {
                    if (Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument))
                        try
                        {
                            if (touched.Count > 0) doc.Models.ResetPermanentTransform(touched);
                            restored = fingerprint == DocumentContext.Fingerprint(doc) &&
                                touched.All(item => item.Geometry.PermanentOverrideTransform.IsIdentity() &&
                                    item.Geometry.ActiveTransform.TolerantEquals(item.Geometry.PermanentTransform, 1e-8));
                        }
                        catch (Exception error) { detail = error.Message; }
                    _revision.Invalidate();
                }
                var result = frame ?? new Dictionary<string, object>();
                result.Remove("error");
                result["restoration"] = restored ? "verified" : "unverified";
                result["detail"] = detail;
                result["scratch_model_revision"] = _revision.Current(doc);
                result["document_fingerprint"] = fingerprint;
                return WriteHandlers.Sealed(MotionRoute, payload, result, 1, touched.Count > 0 ? 1 : 0,
                    restored && detail == null && touched.Count > 0 ? 1 : 0, VerificationSources.DocumentReread);
            }
            catch (SectionException error) { return WriteHandlers.Refusal(MotionRoute, error.Code, fingerprint, error.Message); }
        }
    }
}
