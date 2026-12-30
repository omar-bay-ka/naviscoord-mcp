using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Threading;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed partial class SectionService
    {
        private readonly ModelRevision _modelRevision;

        private readonly ModelQueryService _modelQueries;

        internal SectionService(ModelQueryService modelQueries)
        {
            _modelQueries = modelQueries;
            _modelRevision = modelQueries.Revision;
        }
        private const int SnapshotLimit = 64;
        private readonly Dictionary<string, Snapshot> _snapshots = new Dictionary<string, Snapshot>();
        private readonly Queue<string> _snapshotOrder = new Queue<string>();
        private Document _document;
        private View _view;
        private string _fingerprint;
        private string _scope = Guid.NewGuid().ToString("N");
        private Snapshot _current;
        private long _generation, _boundGeneration;

        internal static readonly string[] Mutations =
        {
            "set_enabled", "set_planes", "set_box", "transform", "clear", "restore",
            "around_items", "around_clash", "slice", "at_level", "at_grid", "save_viewpoint"
        };
        internal static readonly string[] Reads = { "get_state", "list_references", "query_items", "capture_image" };

        private sealed class Snapshot
        {
            public string Id, Raw;
            public SectionConfiguration Configuration;
        }

        private static readonly Lazy<bool> Compatible = new Lazy<bool>(() =>
        {
            var api = typeof(View).Assembly;
            return api.GetName().Version.Major == 23 &&
                FileVersionInfo.GetVersionInfo(api.Location).FileVersion == "23.3.1460.83";
        });

        public static Dictionary<string, object> Describe() => new Dictionary<string, object>
        {
            ["verified_host_build"] = Compatible.Value,
            ["grid_geometry"] = false,
            ["surface_alignment"] = false,
            ["edge_alignment"] = false,
            ["core"] = Compatible.Value,
            ["capture"] = Compatible.Value,
            ["viewpoints"] = Compatible.Value
        };

        internal static SectionPlane[] ReadBoundaries(View view, double scale)
        {
            if (!Compatible.Value)
                throw new SectionException("section_host_unverified", "Section framing needs a verified clipping codec.");
            return new SectionClipCodec(scale, FromEuler, ToEuler).Decode(view.GetClippingPlanes()).Boundaries;
        }

        public void Invalidate() => Interlocked.Increment(ref _generation);

        private void ResetState()
        {
            _snapshots.Clear();
            _snapshotOrder.Clear();
            _current = null;
            _scope = Guid.NewGuid().ToString("N");
        }

        private void Bind(Document doc)
        {
            var view = doc.ActiveView;
            if (doc.ActiveSheetType != SheetType.Sheet3D || view == null || view.IsDisposed)
                throw new SectionException("section_requires_3d_view", "Open an active 3D document view to use sectioning.");
            var fingerprint = DocumentContext.Fingerprint(doc);
            var generation = Volatile.Read(ref _generation);
            if (_boundGeneration != generation || !Equals(_document, doc) || !Equals(_view, view) ||
                _fingerprint != fingerprint) ResetState();
            _boundGeneration = generation;
            _document = doc;
            _view = view;
            _fingerprint = fingerprint;
        }

        public Dictionary<string, object> Execute(string operation, Dictionary<string, object> payload, JobManager.Job job = null)
        {
            var route = "section/" + operation;
            var write = Mutations.Contains(operation, StringComparer.Ordinal);
            try
            {
                if (!Compatible.Value)
                    throw new SectionException("section_host_unverified", "This Navisworks API build has no verified sectioning profile.");
                if (write)
                {
                    var refused = WriteHandlers.MutationPreflight(route, payload);
                    if (refused != null) return refused;
                }
                var doc = Router.RequireDocument();
                Bind(doc);
                var args = new SectionArguments(payload);
                ValidateKeys(operation, args);
                if (operation == "list_references") return ListReferences(doc);
                var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
                if (!SectionVector.Finite(scale) || scale <= 0)
                    throw new SectionException("section_units_unavailable", "The document unit conversion is unavailable.");
                var codec = new SectionClipCodec(scale, FromEuler, ToEuler);
                var before = Read(codec);
                switch (operation)
                {
                    case "get_state": return State(doc, before.Configuration, before.Id);
                    case "query_items": return Query(doc, before, codec, payload, args, scale, job);
                    case "capture_image": return Capture(doc, before, codec, args);
                    default: return Write(doc, before, codec, operation, route, payload, args, scale);
                }
            }
            catch (SectionException e)
            {
                if (operation == "query_items" && (e.Code == "search_budget" || e.Code == "cancelled" || e.Code == "unverifiable_comparison"))
                    return SpatialService.Failure(e);
                var failed = write
                    ? WriteHandlers.Refusal(route, e.Code, Json.Str(payload, "expected_document_fingerprint"), e.Message)
                    : Error(e.Code, e.Message);
                if (e.Extra != null) foreach (var pair in e.Extra) failed[pair.Key] = pair.Value;
                return failed;
            }
            catch (CanceledOperationException) when (operation == "query_items")
            {
                return SpatialService.Failure(new SectionException("cancelled", "Navisworks cancelled the section query."));
            }
        }

        private Dictionary<string, object> Write(Document doc, Snapshot before, SectionClipCodec codec, string operation,
            string route, Dictionary<string, object> payload, SectionArguments args, double scale)
        {
            var dryRun = args.Boolean("dry_run", true);
            var key = args.Text("idempotency_key", "");
            var ledgerKey = key.Length == 0 ? "" : _scope + "/" + key;
            var request = ledgerKey.Length == 0 ? "" : CanonicalPayload.Hash(
                payload.Where(p => p.Key != "idempotency_key" && p.Key != "target_id").ToDictionary(p => p.Key, p => p.Value));
            if (!dryRun && IdempotencyLedger.TryGet(ledgerKey, route, _fingerprint, out var replay))
            {
                if (Json.Str(replay, "section_request") != request)
                    throw new SectionException("idempotency_conflict", "Use a new idempotency key for a different request.");
                replay.Remove("section_request");
                replay["idempotency_key"] = key;
                return replay;
            }
            ModelRevision.ValidateReference(_modelRevision, doc, args);
            var needsState = operation == "transform" || operation == "save_viewpoint" ||
                (operation == "set_planes" && args.Text("mode", "replace") == "patch");
            CheckState(before, args, needsState && !dryRun);
            var body = new Dictionary<string, object> { ["state"] = State(doc, before.Configuration, before.Id) };
            if (operation == "save_viewpoint")
            {
                EnsureScope();
                SaveViewpoint(doc, before, args, dryRun, body);
                return Complete(route, payload, body, dryRun, VerificationSources.SavedViewpointReread, ledgerKey, key, request);
            }

            var candidate = Candidate(doc, before.Configuration, operation, args, scale, body);
            if ((operation == "set_planes" || operation == "transform") && candidate.Enabled && candidate.Box == null &&
                !SectionGeometry.HasInterior(candidate.Planes))
                throw new SectionException("empty_section", "The active planes do not enclose a region with positive thickness.");
            var native = operation == "restore" ? ResolveSnapshot(args.Text("state_id")).Raw : codec.Encode(candidate);
            body["previous_state_id"] = before.Id;
            if (dryRun)
            {
                body["proposed"] = State(doc, candidate, null);
                return Complete(route, payload, body, true, VerificationSources.ViewClippingReread, "", "", "");
            }
            Snapshot observed;
            try
            {
                EnsureScope();
                if (!SectionClipCodec.Equivalent(before.Configuration, candidate) && !_view.TrySetClippingPlanes(native))
                    throw new SectionException("section_apply_failed", "Navisworks declined the clipping configuration.");
                observed = Read(codec);
                if (!SectionClipCodec.Equivalent(candidate, observed.Configuration))
                    throw new SectionException("section_verification_failed", "The active view did not retain the requested configuration.");
                _view.RequestDelayedRedraw(ViewRedrawRequests.All);
            }
            catch (Exception e)
            {
                var failure = WriteHandlers.Refusal(route, e is SectionException section ? section.Code : "section_apply_failed",
                    _fingerprint, e.Message);
                failure["previous_state_id"] = before.Id;
                try
                {
                    EnsureScope();
                    var unchanged = string.Equals(_view.GetClippingPlanes(), before.Raw, StringComparison.Ordinal);
                    if (!unchanged && !_view.TrySetClippingPlanes(before.Raw))
                        throw new InvalidOperationException("Navisworks rejected the previous clipping state.");
                    observed = Read(codec);
                    if (!SectionClipCodec.Equivalent(before.Configuration, observed.Configuration))
                        throw new InvalidOperationException("Clipping differed after restoration.");
                    _view.RequestDelayedRedraw(ViewRedrawRequests.All);
                    failure["state"] = State(doc, observed.Configuration, observed.Id);
                    failure["rollback"] = unchanged ? "unchanged" : "restored";
                }
                catch (Exception restoreError)
                {
                    failure["error"] = "rollback_failed";
                    failure["rollback"] = "failed";
                    failure["detail"] = e.Message + " " + restoreError.Message;
                    try { var actual = Read(codec); failure["state"] = State(doc, actual.Configuration, actual.Id); }
                    catch { }
                }
                return failure;
            }
            body["state"] = State(doc, observed.Configuration, observed.Id);
            return Complete(route, payload, body, false, VerificationSources.ViewClippingReread, ledgerKey, key, request);
        }

        private Dictionary<string, object> Complete(string route, Dictionary<string, object> payload, Dictionary<string, object> body,
            bool dryRun, string source, string ledgerKey, string key, string request)
        {
            var count = dryRun ? 0 : 1;
            var reply = WriteHandlers.Sealed(route, payload, body, 1, count, count,
                dryRun ? VerificationSources.NotApplicable : source, dryRun);
            if (!dryRun && ledgerKey.Length > 0 && Json.Str(reply, "status") == "completed")
            {
                var record = new Dictionary<string, object>(reply) { ["section_request"] = request, ["idempotency_key"] = ledgerKey };
                IdempotencyLedger.Remember(ledgerKey, record);
                reply["idempotency_key"] = key;
            }
            return reply;
        }

        private void CheckState(Snapshot before, SectionArguments args, bool required)
        {
            var expected = args.Text("expected_state_id", "");
            if (required && expected.Length == 0)
                throw new SectionException("section_state_required", "Pass the state_id from get_state or a preview as expected_state_id.");
            if (expected.Length != 0 && expected != before.Id)
                throw new SectionException("section_state_changed", "Clipping changed after the expected state was read.",
                    new Dictionary<string, object> { ["state"] = State(_document, before.Configuration, before.Id) });
        }

        private Snapshot Read(SectionClipCodec codec)
        {
            EnsureScope();
            var raw = _view.GetClippingPlanes();
            EnsureScope();
            if (_current != null && _current.Raw == raw) return _current;
            _current = new Snapshot { Id = Guid.NewGuid().ToString("N"), Raw = raw, Configuration = codec.Decode(raw) };
            _snapshots[_current.Id] = _current;
            _snapshotOrder.Enqueue(_current.Id);
            if (_snapshotOrder.Count > SnapshotLimit) _snapshots.Remove(_snapshotOrder.Dequeue());
            return _current;
        }

        private void EnsureScope()
        {
            if (Volatile.Read(ref _generation) != _boundGeneration)
                throw new SectionException("section_state_changed", "The document, model or 3D view changed during the section operation.");
        }

        private Snapshot ResolveSnapshot(string id)
        {
            if (_snapshots.TryGetValue(id, out var snapshot)) return snapshot;
            throw new SectionException("section_snapshot_expired", "The state ID has expired or belongs to a different document, view or session.");
        }

        private Dictionary<string, object> State(Document doc, SectionConfiguration configuration, string id)
            => new Dictionary<string, object>
            {
                ["state_id"] = id, ["document_fingerprint"] = _fingerprint, ["enabled"] = configuration.Enabled,
                ["active"] = configuration.Boundaries.Length > 0, ["mode"] = configuration.Box != null ? "box" : "planes",
                ["planes"] = configuration.Planes.Select(p => p.Json()).ToArray(), ["box"] = configuration.Box?.Json(),
                ["context"] = Context(doc),
                ["warnings"] = configuration.Linked ? new[] { "native_planes_linked" } : Array.Empty<string>()
            };

        internal static Dictionary<string, object> Context(Document doc)
        {
            var up = Vec(doc.UpVector);
            return new Dictionary<string, object>
            {
                ["coordinate_system"] = "federation_world", ["units"] = "m", ["document_units"] = doc.Units.ToString(),
                ["up"] = up.IsFinite && up.MaxAbs > 0 ? up.Unit().Json() : null
            };
        }
        private static SectionVector Up(Document doc)
        {
            var up = Vec(doc.UpVector);
            if (!up.IsFinite || up.MaxAbs == 0)
                throw new SectionException("spatial_reference_unavailable", "The document does not define a verified up direction.");
            return up.Unit();
        }
        private static SectionVector Vec(Vector3D v) => v == null ? default : new SectionVector(v.X, v.Y, v.Z);
        private static SectionVector Vec(Point3D p) => new SectionVector(p.X, p.Y, p.Z);
        private static SectionRotation Rotation(Rotation3D native)
        {
            if (native.IsIdentity()) return SectionRotation.Identity;
            var axis = native.ToAxisAndAngle();
            return new SectionRotation(new SectionVector(axis.Axis.X, axis.Axis.Y, axis.Axis.Z), axis.Angle * 180 / Math.PI);
        }
        private static SectionRotation FromEuler(SectionVector e) => Rotation(Rotation3D.CreateFromEulerAngles(e.X, e.Y, e.Z));
        private static SectionVector ToEuler(SectionRotation r)
        {
            var axis = new UnitVector3D(r.Axis.X, r.Axis.Y, r.Axis.Z);
            var angles = new Rotation3D(axis, r.Degrees * Math.PI / 180).ToEulerAngles();
            return new SectionVector(angles.X, angles.Y, angles.Z);
        }
        private static Dictionary<string, object> Error(string code, string detail)
            => new Dictionary<string, object> { ["error"] = code, ["detail"] = detail };
    }
}
