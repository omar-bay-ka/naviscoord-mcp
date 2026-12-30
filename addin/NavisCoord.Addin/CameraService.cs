using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class CameraService
    {
        internal static readonly string[] Writes = { "set_pose", "fit", "move", "orbit", "restore" };
        internal const string Read = "get_state";
        private readonly ModelQueryService _queries;
        private readonly VisualTargets _targets;
        private readonly List<Camera> _history = new List<Camera>();
        private readonly Dictionary<string, Camera> _captures = new Dictionary<string, Camera>();
        private readonly Queue<string> _captureOrder = new Queue<string>();
        private Document _document;
        private View _view;
        private string _scope, _fingerprint, _revision;
        private long _generation, _boundGeneration;

        internal CameraService(ModelQueryService queries, VisualTargets targets)
        {
            _queries = queries;
            _targets = targets;
        }

        private sealed class Camera
        {
            public SectionVector Position;
            public double[] Quaternion;
            public ViewpointProjection Projection;
            public ViewpointImageFit ImageFit;
            public double Height, Aspect, RightOffset, UpOffset;
            public double HorizontalScale;
            public double? Focal;
            public CameraBasis Basis;
            public ViewpointRenderStyle? RenderStyle;
            public ViewpointLighting? Lighting;
            public SectionVector? Focus => Focal.HasValue ? Position + Basis.Forward * Focal.Value : (SectionVector?)null;

            public Camera(Viewpoint view, double scale)
            {
                Position = VisualTargets.Vec(view.Position) * scale;
                using (var rotation = view.Rotation)
                {
                    Quaternion = new[] { rotation.A, rotation.B, rotation.C, rotation.D };
                    Basis = CameraService.Basis(rotation);
                }
                Projection = view.Projection;
                ImageFit = view.ImageFit;
                Height = view.HeightField * (Projection == ViewpointProjection.Orthographic ? scale : 1);
                Aspect = view.AspectRatio;
                RightOffset = view.RightOffsetFactor;
                UpOffset = view.UpOffsetFactor;
                HorizontalScale = view.HorizontalScale;
                Focal = view.HasFocalDistance ? view.FocalDistance * scale : (double?)null;
                RenderStyle = view.HasRenderStyle ? view.RenderStyle : (ViewpointRenderStyle?)null;
                Lighting = view.HasLighting ? view.Lighting : (ViewpointLighting?)null;
            }

            public void Apply(Viewpoint view, double scale)
            {
                if (view.HasFocalDistance && !Focal.HasValue)
                    throw new SectionException("unsupported_visual_attribute", "This camera has no readable way to clear focal distance.");
                if (view.Projection != Projection) view.Projection = Projection;
                view.Position = VisualTargets.Native(Position, scale);
                using (var rotation = new Rotation3D(Quaternion[0], Quaternion[1], Quaternion[2], Quaternion[3]))
                    view.Rotation = rotation;
                view.HeightField = Height / (Projection == ViewpointProjection.Orthographic ? scale : 1);
                view.AspectRatio = Aspect;
                view.ImageFit = ImageFit;
                view.RightOffsetFactor = RightOffset;
                view.UpOffsetFactor = UpOffset;
                view.HorizontalScale = HorizontalScale;
                if (Focal.HasValue) view.FocalDistance = Focal.Value / scale;
            }

            public object Evidence() => new object[] { Position.Json(), Quaternion, Projection.ToString(), Height, Aspect,
                Focal, ImageFit.ToString(), RightOffset, UpOffset, HorizontalScale };

            public bool Equivalent(Camera other)
                => Differences(other).Length == 0;

            public string[] Differences(Camera other)
            {
                var tolerance = Math.Max(1e-7, Position.MaxAbs * 8e-16);
                var differences = new List<string>();
                if (!((Position - other.Position).MaxAbs <= tolerance)) differences.Add("position");
                if (Math.Abs(1 - Basis.Forward.Dot(other.Basis.Forward)) >= 1e-10 ||
                    Math.Abs(1 - Basis.Up.Dot(other.Basis.Up)) >= 1e-10) differences.Add("orientation");
                if (Projection != other.Projection) differences.Add("projection");
                if (ImageFit != other.ImageFit) differences.Add("image_fit");
                if (!Close(Height, other.Height)) differences.Add("height_field");
                if (!Close(Aspect, other.Aspect)) differences.Add("aspect_ratio");
                if (!Close(RightOffset, other.RightOffset) || !Close(UpOffset, other.UpOffset))
                    differences.Add("lens_offset");
                if (!Close(HorizontalScale, other.HorizontalScale)) differences.Add("horizontal_scale");
                if (Focal.HasValue != other.Focal.HasValue || Focal.HasValue && !Close(Focal.Value, other.Focal.Value))
                    differences.Add("focal_distance");
                return differences.ToArray();
            }
        }

        internal static bool HasView(Document doc) => doc != null && !doc.IsClear &&
            doc.ActiveSheetType == SheetType.Sheet3D && doc.ActiveView != null && !doc.ActiveView.IsDisposed;

        internal void Invalidate() => Interlocked.Increment(ref _generation);

        internal string Scope(Document doc)
        {
            Bind(doc);
            return _scope;
        }

        internal bool AcknowledgeVerifiedVisibility(Document doc, string scope)
        {
            if (_scope != scope || !Equals(doc, _document) || !HasView(doc) || !Equals(doc.ActiveView, _view) ||
                DocumentContext.Fingerprint(doc) != _fingerprint)
                return false;
            // Some hosts publish a model revision for Hide/Required changes.
            // The working-state service calls this only after verifying unchanged hierarchy.
            _revision = _queries.Revision.Current(doc);
            _boundGeneration = Volatile.Read(ref _generation);
            return true;
        }

        private void Bind(Document doc)
        {
            if (!HasView(doc)) throw new SectionException("requires_3d_view", "Open an active 3D view.");
            var revision = _queries.Revision.Current(doc);
            var fingerprint = DocumentContext.Fingerprint(doc);
            var generation = Volatile.Read(ref _generation);
            if (generation == _boundGeneration && Equals(_document, doc) && Equals(_view, doc.ActiveView) &&
                _revision == revision && _fingerprint == fingerprint) return;
            _boundGeneration = generation;
            _document = doc;
            _view = doc.ActiveView;
            _fingerprint = fingerprint;
            _revision = revision;
            _scope = Guid.NewGuid().ToString("N");
            _history.Clear();
            _captures.Clear();
            _captureOrder.Clear();
        }

        private void CheckScope()
        {
            if (_boundGeneration != Volatile.Read(ref _generation) ||
                !Equals(_document, Autodesk.Navisworks.Api.Application.ActiveDocument) || !HasView(_document) ||
                !Equals(_view, _document.ActiveView) || _queries.Revision.Current(_document) != _revision ||
                DocumentContext.Fingerprint(_document) != _fingerprint)
                throw new SectionException("visual_scope_changed", "The active document or view changed.");
        }

        internal Dictionary<string, object> Execute(string operation, Dictionary<string, object> payload, JobManager.Job job = null)
        {
            var route = "camera/" + operation;
            var write = operation != Read;
            try
            {
                if (write)
                {
                    var refusal = WriteHandlers.MutationPreflight(route, payload);
                    if (refusal != null) return refusal;
                }
                var doc = Router.RequireDocument();
                Bind(doc);
                var args = new SectionArguments(payload);
                var common = new[] { "expected_document_fingerprint", "expected_camera_state_id", "target_id", "idempotency_key" };
                var extra = Fields(operation);
                args.Keys(common.Concat(extra).ToArray());
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), _fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                var scale = VisualTargets.MetreScale(doc);
                using (var current = _view.CreateViewpointCopy())
                {
                    var before = new Camera(current, scale);
                    if (!write)
                    {
                        var response = State(before);
                        if (args.Boolean("capture", false)) response["snapshot_id"] = Capture(before);
                        return response;
                    }
                    var expected = args.Text("expected_camera_state_id", "");
                    if (expected.Length > 0 && expected != StateId(before))
                        throw new SectionException("camera_state_changed", "Read the current camera and repeat the operation.");
                    using (var candidate = current.CreateCopy())
                    {
                        var detail = new Dictionary<string, object> { ["before"] = State(before) };
                        var previous = operation == "restore" && args.Boolean("previous", false);
                        if (operation == "restore")
                        {
                            if (previous == args.Has("snapshot_id")) throw SectionArguments.Invalid("restore", "previous or snapshot_id");
                            Camera saved;
                            if (previous) saved = _history.LastOrDefault();
                            else _captures.TryGetValue(args.Text("snapshot_id"), out saved);
                            if (saved == null) throw new SectionException("camera_snapshot_expired", "The requested camera state is unavailable.");
                            saved.Apply(candidate, scale);
                        }
                        else Build(operation, args, candidate, scale, ModelQueryService.Budget(job), detail);
                        var planned = new Camera(candidate, scale);
                        CheckScope();
                        using (var reread = _view.CreateViewpointCopy())
                            if (!before.Equivalent(new Camera(reread, scale)))
                                throw new SectionException("camera_state_changed", "The live camera changed while calculating the new pose.");
                        var cameraChanged = !before.Equivalent(planned);
                        var changed = cameraChanged || before.RenderStyle != planned.RenderStyle || before.Lighting != planned.Lighting;
                        Action framingCheck = operation == "fit" ? (Action)(() => VerifyFraming(detail, args, scale)) : null;
                        var permitRecenter = operation == "set_pose" && args.Has("projection") && !args.Has("position");
                        var observed = changed ? Apply(current, candidate, planned, scale, framingCheck, permitRecenter) : before;
                        if (!changed) framingCheck?.Invoke();
                        detail["native_projection_recentered"] = permitRecenter && !planned.Equivalent(observed);
                        if (previous) _history.RemoveAt(_history.Count - 1);
                        else if (cameraChanged)
                        {
                            _history.Add(before);
                            if (_history.Count > 32) _history.RemoveAt(0);
                            detail["previous_state_id"] = Capture(before);
                        }
                        detail["after"] = State(observed);
                        detail["history_depth"] = _history.Count;
                        return WriteHandlers.Sealed(route, payload, detail, 1, 1, 1, VerificationSources.CameraReread);
                    }
                }
            }
            catch (SectionException ex)
            {
                return write ? WriteHandlers.Refusal(route, ex.Code, Json.Str(payload, "expected_document_fingerprint"), ex.Message)
                    : SpatialService.Failure(ex);
            }
        }

        private static string[] Fields(string operation)
        {
            switch (operation)
            {
                case Read: return new[] { "capture" };
                case "set_pose": return new[] { "position", "orientation", "projection", "vertical_fov_deg",
                    "ortho_height_m", "focal_point", "preserve_framing", "display" };
                case "fit": return new[] { "target", "orientation", "margin", "include_hidden", "bounds_mode" };
                case "move": return new[] { "motion" };
                case "orbit": return new[] { "pivot", "azimuth_deg", "elevation_deg", "mode", "world_up" };
                default: return new[] { "previous", "snapshot_id" };
            }
        }

        private Camera Apply(Viewpoint previous, Viewpoint candidate, Camera planned, double scale, Action verify = null,
            bool permitRecenter = false)
        {
            var clipping = _view.GetClippingPlanes();
            try
            {
                CopyViewpoint(previous.Projection, candidate);
                CheckScope();
                using (var reread = _view.CreateViewpointCopy())
                {
                    var observed = new Camera(reread, scale);
                    var differences = planned.Differences(observed);
                    if (planned.RenderStyle != observed.RenderStyle || planned.Lighting != observed.Lighting)
                        differences = differences.Append("display").ToArray();
                    if (_view.GetClippingPlanes() != clipping) differences = differences.Append("clipping").ToArray();
                    if (permitRecenter && previous.Projection != planned.Projection && differences.Length > 0 &&
                        differences.All(field => field == "position" || field == "focal_distance") &&
                        planned.Focus.HasValue && observed.Focus.HasValue &&
                        (planned.Focus.Value - observed.Focus.Value).MaxAbs < Math.Max(1e-7, planned.Focus.Value.MaxAbs * 8e-16))
                    {
                        if (planned.Projection == ViewpointProjection.Perspective)
                        {
                            var targetHeight = Math.Tan(planned.Height / 2) * planned.Focal.Value;
                            reread.HeightField = ValidateFov(2 * Math.Atan(targetHeight / observed.Focal.Value));
                            var adapted = new Camera(reread, scale);
                            observed = Apply(candidate, reread, adapted, scale);
                        }
                        return observed;
                    }
                    if (differences.Length > 0)
                        throw new SectionException("camera_verification_failed", "The host changed these fields: " +
                            string.Join(", ", differences) + ". " + ProjectionDetails(previous, planned, observed));
                    verify?.Invoke();
                    return observed;
                }
            }
            catch (Exception ex)
            {
                try
                {
                    CheckScope();
                    using (var failed = _view.CreateViewpointCopy()) CopyViewpoint(failed.Projection, previous);
                    if (_view.GetClippingPlanes() != clipping && !_view.TrySetClippingPlanes(clipping))
                        throw new InvalidOperationException("Clipping did not restore.");
                    using (var restored = _view.CreateViewpointCopy())
                    {
                        var original = new Camera(previous, scale);
                        var current = new Camera(restored, scale);
                        if (_view.GetClippingPlanes() != clipping || !original.Equivalent(current) ||
                            original.RenderStyle != current.RenderStyle || original.Lighting != current.Lighting)
                            throw new InvalidOperationException("The camera or clipping did not restore.");
                    }
                }
                catch (Exception rollback)
                {
                    throw new SectionException("camera_rollback_failed", rollback.Message);
                }
                throw new SectionException("camera_verification_failed", ex.Message);
            }
        }

        private void CopyViewpoint(ViewpointProjection previousProjection, Viewpoint target)
        {
            if (previousProjection != target.Projection)
                _document.CurrentViewpoint.CopyFrom(target);
            else
                _view.CopyViewpointFrom(target, ViewChange.JumpCut);
        }

        private static string ProjectionDetails(Viewpoint previous, Camera intended, Camera observed)
        {
            if (previous.Projection == intended.Projection) return "";
            return Json.Write(new Dictionary<string, object> { ["expected_position_m"] = intended.Position.Json(),
                ["observed_position_m"] = observed.Position.Json(), ["expected_focal_m"] = intended.Focal,
                ["observed_focal_m"] = observed.Focal });
        }

        private void VerifyFraming(Dictionary<string, object> detail, SectionArguments args, double scale)
        {
            var raw = (Dictionary<string, object>)detail["target_bounds_m"];
            var min = (double[])raw["min"];
            var max = (double[])raw["max"];
            var bounds = new SectionBounds(new SectionVector(min[0], min[1], min[2]), new SectionVector(max[0], max[1], max[2]));
            var margin = args.Number("margin", 0.10);
            var width = _view.Width;
            var height = _view.Height;
            var projected = new List<(int X, int Y)>();
            foreach (var corner in bounds.Corners())
            {
                using (var point = VisualTargets.Native(corner, scale))
                {
                    var screen = _view.ProjectPoint(point, false, false);
                    if (screen == null)
                        throw new SectionException("framing_verification_failed", "The native view could not project a target corner.");
                    projected.Add((screen.X, screen.Y));
                }
            }
            using (var midpoint = VisualTargets.Native(bounds.Center, scale))
            {
                var centre = _view.ProjectPoint(midpoint, false, false);
                const double tolerancePx = 2;
                var usable = 0.5 - margin;
                if (centre == null || projected.Any(point =>
                    Math.Abs((double)point.X - centre.X) > width * usable + tolerancePx ||
                    Math.Abs((double)point.Y - centre.Y) > height * usable + tolerancePx))
                    detail["framing_notes"] = new[] { "The camera pose was verified. The host projection did not certify the requested viewport margin." };
                else
                    detail["framing_evidence"] = args.Text("bounds_mode", "unclipped") + "_native_projection";
            }
            detail["projected_bounds_px"] = new Dictionary<string, object>
            {
                ["min"] = new[] { projected.Min(point => point.X), projected.Min(point => point.Y) },
                ["max"] = new[] { projected.Max(point => point.X), projected.Max(point => point.Y) }
            };
        }

        private void Build(string operation, SectionArguments args, Viewpoint view, double scale, Action check,
            Dictionary<string, object> detail)
        {
            var camera = new Camera(view, scale);
            switch (operation)
            {
                case "set_pose":
                    Pose(args, view, camera, scale, check);
                    break;
                case "move":
                    Move(view, args.Object("motion"), camera, scale);
                    break;
                case "orbit":
                    Orbit(args, view, camera, scale, check);
                    break;
                case "fit":
                    Fit(args, view, camera, scale, check, detail);
                    break;
            }
        }

        internal Viewpoint BuildDetached(Document doc, string operation, SectionArguments args, Action check)
        {
            Bind(doc);
            args.Keys(Fields(operation));
            var copy = _view.CreateViewpointCopy();
            try
            {
                Build(operation, args, copy, VisualTargets.MetreScale(doc), check, new Dictionary<string, object>());
                return copy;
            }
            catch { copy.Dispose(); throw; }
        }

        internal static object Evidence(Document doc, Viewpoint view) => new Camera(view, VisualTargets.MetreScale(doc)).Evidence();

        internal static Dictionary<string, object> DescribeSaved(Document doc, Viewpoint view)
        {
            var pose = new Camera(view, VisualTargets.MetreScale(doc));
            var perspective = pose.Projection == ViewpointProjection.Perspective;
            return new Dictionary<string, object>
            {
                ["position_m"] = pose.Position.Json(), ["quaternion_xyzw"] = pose.Quaternion,
                ["direction"] = pose.Basis.Forward.Json(), ["up"] = pose.Basis.Up.Json(),
                ["focal_point_m"] = pose.Focus?.Json(), ["aspect_ratio"] = pose.Aspect,
                ["projection"] = perspective ? "perspective" : "orthographic",
                ["vertical_fov_deg"] = perspective ? pose.Height * 180 / Math.PI : (double?)null,
                ["ortho_height_m"] = perspective ? (double?)null : pose.Height
            };
        }

        internal static Viewpoint CameraOnly(Document doc, Viewpoint source)
        {
            var scale = VisualTargets.MetreScale(doc);
            var view = new Viewpoint();
            try
            {
                new Camera(source, scale).Apply(view, scale);
                return view;
            }
            catch { view.Dispose(); throw; }
        }

        internal static readonly string[] ViewpointComponents = { "camera", "projection", "sectioning", "display" };

        internal static void CopyComponents(Document doc, Viewpoint target, Viewpoint source, string[] components)
        {
            var scale = VisualTargets.MetreScale(doc);
            var wanted = new Camera(source, scale);
            var retained = new Camera(target, scale);
            if (components.Contains("camera"))
            {
                retained.Position = wanted.Position;
                retained.Quaternion = wanted.Quaternion;
                retained.Focal = wanted.Focal ?? retained.Focal;
            }
            if (components.Contains("projection"))
            {
                retained.Projection = wanted.Projection;
                retained.Height = wanted.Height;
                retained.Aspect = wanted.Aspect;
                retained.ImageFit = wanted.ImageFit;
                retained.RightOffset = wanted.RightOffset;
                retained.UpOffset = wanted.UpOffset;
                retained.HorizontalScale = wanted.HorizontalScale;
            }
            if (components.Contains("camera") || components.Contains("projection")) retained.Apply(target, scale);
            if (components.Contains("sectioning"))
            {
                using (var clip = source.ClipPlanes) target.ClipPlanes = clip;
            }
            if (components.Contains("display"))
            {
                if (source.HasRenderStyle) target.RenderStyle = source.RenderStyle;
                if (source.HasLighting) target.Lighting = source.Lighting;
            }
        }

        internal static object ComponentEvidence(Document doc, Viewpoint view)
        {
            using (var clipping = view.ClipPlanes)
            {
                return new object[] { Evidence(doc, view), view.HasRenderStyle ? view.RenderStyle.ToString() : null,
                    view.HasLighting ? view.Lighting.ToString() : null, clipping?.Enabled, clipping?.Mode.ToString() };
            }
        }

        internal static bool SameComponents(Document doc, Viewpoint a, Viewpoint b)
        {
            var scale = VisualTargets.MetreScale(doc);
            using (var x = a.ClipPlanes)
            using (var y = b.ClipPlanes)
                return new Camera(a, scale).Equivalent(new Camera(b, scale)) &&
                    a.HasRenderStyle == b.HasRenderStyle && (!a.HasRenderStyle || a.RenderStyle == b.RenderStyle) &&
                    a.HasLighting == b.HasLighting && (!a.HasLighting || a.Lighting == b.Lighting) &&
                    (x == null ? y == null : y != null && x.ValueEquals(y));
        }

        internal Dictionary<string, object> ActivateCamera(Document doc, Viewpoint source, bool preserveWorking)
        {
            Bind(doc);
            var scale = VisualTargets.MetreScale(doc);
            using (var current = _view.CreateViewpointCopy())
            using (var candidate = current.CreateCopy())
            {
                var before = new Camera(current, scale);
                var beforeState = State(before);
                var intended = new Camera(source, scale);
                var focalPreserved = !intended.Focal.HasValue && before.Focal.HasValue;
                if (focalPreserved) intended.Focal = before.Focal;
                intended.Apply(candidate, scale);
                var after = Apply(current, candidate, new Camera(candidate, scale), scale);
                return new Dictionary<string, object>
                {
                    ["before"] = beforeState, ["after"] = State(after),
                    ["working_camera_snapshot_id"] = preserveWorking ? Capture(before) : null,
                    ["focal_distance_preserved"] = focalPreserved,
                    ["attributes_verified"] = new[] { "camera", "clipping_preserved" }
                };
            }
        }

        private void Pose(SectionArguments args, Viewpoint view, Camera before, double scale, Action check)
        {
            if (!Fields("set_pose").Where(key => key != "preserve_framing").Any(args.Has))
                throw SectionArguments.Invalid("pose", "at least one camera field");
            if (args.Has("display")) Display(view, args.Object("display"));
            if (args.Has("position")) view.Position = VisualTargets.Native(VisualTargets.Point(_document, args.Object("position")), scale);
            var position = VisualTargets.Vec(view.Position) * scale;
            SectionVector? target = args.Has("focal_point") ? VisualTargets.Point(_document, args.Object("focal_point")) :
                (SectionVector?)null;
            if (args.Has("orientation"))
            {
                var orientation = args.Object("orientation");
                SetOrientation(view, orientation, scale, check, out var aim);
                if (target.HasValue && aim.HasValue)
                    throw SectionArguments.Invalid("focal_point", "one focus reference");
                target = target ?? aim;
            }
            var projection = args.Choice("projection", before.Projection == ViewpointProjection.Perspective ?
                "perspective" : "orthographic", "perspective", "orthographic") == "perspective" ?
                ViewpointProjection.Perspective : ViewpointProjection.Orthographic;
            if (args.Has("vertical_fov_deg") && projection != ViewpointProjection.Perspective ||
                args.Has("ortho_height_m") && projection != ViewpointProjection.Orthographic)
                throw SectionArguments.Invalid("projection", "a matching field of view or orthographic height");
            var switching = projection != before.Projection;
            var preserve = args.Boolean("preserve_framing", true);
            if (switching)
            {
                view.Projection = projection;
                view.Position = VisualTargets.Native(position, scale);
                var distance = target.HasValue ? CameraBasis.Length(target.Value - position) : before.Focal;
                if (preserve && (!distance.HasValue || distance <= 0))
                    throw new SectionException("focal_point_missing", "Provide a focus point to preserve projection framing.");
                if (projection == ViewpointProjection.Orthographic)
                    view.HeightField = preserve ? 2 * distance.Value * Math.Tan(before.Height / 2) / scale : 1 / scale;
                else
                    view.HeightField = preserve ? ValidateFov(2 * Math.Atan(before.Height / (2 * distance.Value))) : Math.PI / 4;
                if (distance.HasValue && distance > 0) view.FocalDistance = distance.Value / scale;
            }
            if (args.Has("vertical_fov_deg")) view.HeightField = ValidateFov(args.Number("vertical_fov_deg") * Math.PI / 180);
            if (args.Has("ortho_height_m"))
            {
                var height = args.Number("ortho_height_m") / scale;
                if (height <= 0 || !SectionVector.Finite(height)) throw SectionArguments.Invalid("ortho_height_m", "a positive height");
                view.HeightField = height;
            }
            if (target.HasValue)
            {
                using (var rotation = view.Rotation)
                {
                    var depth = Basis(rotation).Forward.Dot(target.Value - position);
                    if (!SectionVector.Finite(depth) || depth <= 0)
                        throw SectionArguments.Invalid("focal_point", "a point ahead of the camera");
                    view.FocalDistance = depth / scale;
                }
            }
        }

        private static void Display(Viewpoint view, SectionArguments args)
        {
            args.Keys("render_style", "lighting");
            if (!args.Has("render_style") && !args.Has("lighting"))
                throw SectionArguments.Invalid("display", "a render style or lighting mode");
            if (args.Has("render_style"))
            {
                switch (args.Text("render_style"))
                {
                    case "shaded": view.RenderStyle = ViewpointRenderStyle.Shaded; break;
                    case "wireframe": view.RenderStyle = ViewpointRenderStyle.Wireframe; break;
                    case "hidden_line": view.RenderStyle = ViewpointRenderStyle.HiddenLine; break;
                    case "preview": view.RenderStyle = ViewpointRenderStyle.Preview; break;
                    case "full_render": view.RenderStyle = ViewpointRenderStyle.FullRender; break;
                    default: throw SectionArguments.Invalid("render_style", "a supported display style");
                }
            }
            if (args.Has("lighting"))
            {
                switch (args.Text("lighting"))
                {
                    case "headlight": view.Lighting = ViewpointLighting.Headlight; break;
                    case "scene": view.Lighting = ViewpointLighting.SceneLights; break;
                    case "full": view.Lighting = ViewpointLighting.FullLights; break;
                    case "none": view.Lighting = ViewpointLighting.None; break;
                    default: throw SectionArguments.Invalid("lighting", "a supported lighting mode");
                }
            }
        }

        private static double ValidateFov(double radians)
        {
            if (radians < Math.PI / 180 || radians > Math.PI * 179 / 180 || !SectionVector.Finite(radians))
                throw SectionArguments.Invalid("vertical_fov_deg", "an angle from 1 to 179 degrees");
            return radians;
        }

        private static void Move(Viewpoint view, SectionArguments args, Camera before, double scale)
        {
            var kind = args.Choice("kind", null, "translate_world", "translate_camera", "pan", "zoom");
            if (kind == "zoom")
            {
                args.Keys("kind", "factor");
                var factor = args.Number("factor");
                if (factor <= 0) throw SectionArguments.Invalid("factor", "a positive magnification factor");
                var height = before.Projection == ViewpointProjection.Perspective ?
                    ValidateFov(2 * Math.Atan(Math.Tan(before.Height / 2) / factor)) : before.Height / (factor * scale);
                if (!SectionVector.Finite(height) || height <= 0) throw SectionArguments.Invalid("factor", "a representable magnification factor");
                view.HeightField = height;
                return;
            }
            SectionVector delta;
            var metres = VisualTargets.Scale(args.Text("unit", "m"));
            if (kind == "translate_world")
            {
                args.Keys("kind", "delta", "unit");
                delta = args.Vector("delta");
            }
            else
            {
                args.Keys(kind == "pan" ? new[] { "kind", "right", "up", "unit" } : new[] { "kind", "right", "up", "forward", "unit" });
                delta = before.Basis.Right * args.Number("right", 0) + before.Basis.Up * args.Number("up", 0) +
                    before.Basis.Forward * args.Number("forward", 0);
            }
            view.Position = VisualTargets.Native(before.Position + delta * metres, scale);
        }

        private void Orbit(SectionArguments args, Viewpoint view, Camera before, double scale, Action check)
        {
            var pivot = args.Raw("pivot") is string str && str == "focal_point" ?
                before.Focus ?? throw new SectionException("focal_point_missing", "Pass a pivot or fit the target first.") :
                _targets.Bounds(_document, args.Object("pivot"), scale, true, check).Bounds.Center;
            var outward = before.Position - pivot;
            var radius = CameraBasis.Length(outward);
            if (!SectionVector.Finite(radius) || radius < 1e-7) throw SectionArguments.Invalid("pivot", "a point distinct from the camera");
            var free = args.Choice("mode", "world_up", "world_up", "free") == "free";
            if (free && args.Has("world_up")) throw SectionArguments.Invalid("world_up", "constrained orbit mode");
            var up = free ? before.Basis.Up : args.Has("world_up") ? args.Vector("world_up").Unit() : SectionVector.Axis(2);
            var azimuth = new SectionRotation(up, args.Number("azimuth_deg", 0));
            var radial = azimuth.Apply(outward).Unit();
            var right = up.Cross(radial);
            var pole = right.MaxAbs < 1e-8;
            if (pole) right = azimuth.Apply(before.Basis.Right);
            var pitch = args.Number("elevation_deg", 0);
            if (!free)
            {
                if (pole) radial = right.Cross(up).Unit() * 1e-7 + radial;
                var elevation = 180 / Math.PI * Math.Asin(Math.Max(-1, Math.Min(1, up.Dot(radial.Unit()))));
                pitch = Math.Max(-89.9, Math.Min(89.9, elevation + pitch)) - elevation;
            }
            var tilt = new SectionRotation(right, -pitch);
            radial = tilt.Apply(radial).Unit();
            var direction = radial * -1;
            var result = new CameraBasis(direction, free ? tilt.Apply(up) : up);
            view.Position = VisualTargets.Native(pivot + radial * radius, scale);
            Align(view, result);
            view.FocalDistance = radius / scale;
        }

        private void Fit(SectionArguments args, Viewpoint view, Camera before, double scale, Action check,
            Dictionary<string, object> detail)
        {
            var clipped = args.Choice("bounds_mode", "unclipped", "unclipped", "section_intersection") == "section_intersection";
            if (_view.Width <= 0 || _view.Height <= 0) throw new SectionException("viewport_unavailable", "The active viewport has no renderable area.");
            var target = _targets.Bounds(_document, args.Object("target"), scale,
                args.Has("include_hidden") ? args.Boolean("include_hidden") : (bool?)null, check);
            var bounds = clipped ? SectionGeometry.IntersectionBounds(target.Bounds, SectionService.ReadBoundaries(_view, scale)) : target.Bounds;
            if (args.Has("orientation")) SetOrientation(view, args.Object("orientation"), scale, check, out _);
            CameraBasis basis;
            using (var rotation = view.Rotation) basis = Basis(rotation);
            var aspect = (double)_view.Width / _view.Height;
            var near = view.NearDistanceType == ViewpointDistanceType.Fixed ? Math.Max(view.NearDistance * scale * 1.001, 0.01) : 0.01;
            var fit = basis.Fit(bounds, view.Projection == ViewpointProjection.Perspective, before.Height, aspect,
                args.Number("margin", 0.10), near);
            if (view.FarDistanceType == ViewpointDistanceType.Fixed && fit.Farthest > view.FarDistance * scale)
                throw new SectionException("invalid_framing", "The target is beyond the fixed far clipping plane.");
            view.Position = VisualTargets.Native(bounds.Center - basis.Forward * fit.Distance, scale);
            view.FocalDistance = fit.Distance / scale;
            view.AspectRatio = aspect;
            view.ImageFit = ViewpointImageFit.Vertical;
            view.HorizontalScale = 1;
            view.RightOffsetFactor = 0;
            view.UpOffsetFactor = 0;
            if (view.Projection == ViewpointProjection.Orthographic) view.HeightField = fit.Height / scale;
            detail["target_bounds_m"] = new Dictionary<string, object> { ["min"] = bounds.Min.Json(), ["max"] = bounds.Max.Json() };
            detail["resolved_targets"] = target.Resolved;
            detail["targets_without_usable_bounds"] = target.WithoutBounds;
            detail["framing_evidence"] = clipped ? "section_intersection_bounds" : "unclipped_world_bounds";
            detail["framing_notes"] = new[] { clipped ? "Clipped AABBs approximate geometry." : "Section planes and occluders may affect what is visible." };
        }

        private void SetOrientation(Viewpoint view, SectionArguments args, double scale, Action check, out SectionVector? target)
        {
            target = null;
            CameraBasis basis;
            switch (args.Text("kind"))
            {
                case "preset":
                    args.Keys("kind", "name", "octant");
                    var preset = args.Text("name");
                    var octant = args.Has("octant") ? args.Vector("octant") : new SectionVector(1, -1, 1);
                    if (args.Has("octant") && (preset != "iso" || octant.Json().Any(x => Math.Abs(x) != 1)))
                        throw SectionArguments.Invalid("octant", "three signs for the iso preset");
                    basis = CameraBasis.Preset(preset, octant);
                    break;
                case "direction":
                case "look_at":
                    var looking = args.Text("kind") == "look_at";
                    args.Keys("kind", looking ? "target" : "direction", "up");
                    if (looking) target = _targets.Bounds(_document, args.Object("target"), scale, true, check).Bounds.Center;
                    var direction = looking ? target.Value - VisualTargets.Vec(view.Position) * scale : args.Vector("direction");
                    var up = args.Has("up") ? args.Vector("up") : SectionVector.Axis(2);
                    if (!args.Has("up") && direction.Unit().Cross(up).MaxAbs < 1e-8) up = SectionVector.Axis(1);
                    basis = new CameraBasis(direction, up);
                    break;
                case "euler":
                    args.Keys("kind", "yaw_deg", "pitch_deg", "roll_deg");
                    using (var rotation = view.Rotation) basis = Basis(rotation);
                    basis = basis.Turn(basis.Up, args.Number("yaw_deg", 0));
                    basis = basis.Turn(basis.Right, args.Number("pitch_deg", 0));
                    basis = basis.Turn(basis.Forward, args.Number("roll_deg", 0));
                    break;
                case "quaternion":
                    args.Keys("kind", "xyzw");
                    var q = args.Array("xyzw", 4, 4).Select(v => SectionArguments.Numeric(v, "xyzw")).ToArray();
                    var max = q.Max(value => Math.Abs(value));
                    if (max == 0) throw SectionArguments.Invalid("xyzw", "a nonzero rotation");
                    var normalized = q.Select(value => value / max).ToArray();
                    var norm = Math.Sqrt(normalized.Sum(value => value * value));
                    using (var rotation = new Rotation3D(normalized[0] / norm, normalized[1] / norm, normalized[2] / norm, normalized[3] / norm))
                        view.Rotation = rotation;
                    return;
                default: throw SectionArguments.Invalid("kind", "a camera orientation");
            }
            Align(view, basis);
        }

        private static void Align(Viewpoint view, CameraBasis basis)
        {
            using (var direction = new Vector3D(basis.Forward.X, basis.Forward.Y, basis.Forward.Z))
            using (var up = new Vector3D(basis.Up.X, basis.Up.Y, basis.Up.Z))
            {
                view.AlignDirection(direction);
                view.AlignUp(up);
            }
        }

        private static CameraBasis Basis(Rotation3D rotation)
        {
            if (rotation.IsIdentity()) return new CameraBasis(new SectionVector(0, 0, -1), SectionVector.Axis(1));
            var axis = rotation.ToAxisAndAngle();
            var turn = new SectionRotation(new SectionVector(axis.Axis.X, axis.Axis.Y, axis.Axis.Z), axis.Angle * 180 / Math.PI);
            return new CameraBasis(turn.Apply(new SectionVector(0, 0, -1)), turn.Apply(SectionVector.Axis(1)));
        }

        private string StateId(Camera camera) => CanonicalPayload.Hash(new object[] { _scope, _view.Width, _view.Height, camera.Evidence() });

        private string Capture(Camera camera)
        {
            var id = Guid.NewGuid().ToString("N");
            _captures[id] = camera;
            _captureOrder.Enqueue(id);
            if (_captureOrder.Count > 64) _captures.Remove(_captureOrder.Dequeue());
            return id;
        }

        private Dictionary<string, object> State(Camera camera)
        {
            var perspective = camera.Projection == ViewpointProjection.Perspective;
            var degrees = 180 / Math.PI;
            var active = _document.SavedViewpoints.CurrentSavedViewpoint;
            return new Dictionary<string, object>
            {
                ["camera_state_id"] = StateId(camera), ["active_view_id"] = _scope,
                ["document_fingerprint"] = _fingerprint, ["model_revision"] = _revision,
                ["position_m"] = camera.Position.Json(), ["quaternion_xyzw"] = camera.Quaternion,
                ["direction"] = camera.Basis.Forward.Json(), ["up"] = camera.Basis.Up.Json(),
                ["right"] = camera.Basis.Right.Json(), ["focal_distance_m"] = camera.Focal,
                ["focal_point_m"] = camera.Focus?.Json(), ["focal_point_source"] = camera.Focal.HasValue ? "derived_from_native_focal_distance" : null,
                ["projection"] = perspective ? "perspective" : "orthographic",
                ["vertical_fov_deg"] = perspective ? camera.Height * degrees : (double?)null,
                ["horizontal_fov_deg"] = perspective ? 2 * Math.Atan(Math.Tan(camera.Height / 2) * camera.Aspect) * degrees : (double?)null,
                ["ortho_height_m"] = perspective ? (double?)null : camera.Height, ["aspect_ratio"] = camera.Aspect,
                ["viewport_width"] = _view.Width, ["viewport_height"] = _view.Height, ["context"] = SectionService.Context(_document),
                ["render_style"] = camera.RenderStyle?.ToString(), ["lighting"] = camera.Lighting?.ToString(),
                ["document_modified"] = DocumentContext.SafeIsModified(_document),
                ["active_saved_viewpoint_guid"] = active == null || active.Guid == Guid.Empty ? null : active.Guid.ToString()
            };
        }

        private static bool Close(double a, double b) => Math.Abs(a - b) <= 1e-8 * Math.Max(1, Math.Max(Math.Abs(a), Math.Abs(b)));
    }
}
