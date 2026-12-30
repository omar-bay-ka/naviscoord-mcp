using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class EngineeringCapture
    {
        internal static Dictionary<string, object> Points(Dictionary<string, object> payload, ModelRevision revision)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "endpoints");
                var doc = Router.RequireDocument();
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (args.Text("expected_document_fingerprint", "") != fingerprint)
                    throw new SectionException("document_changed", "Supply the current federation fingerprint.");
                var context = SectionService.Context(doc);
                var endpoints = new Dictionary<string, object>();
                var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
                if (!SectionVector.Finite(scale) || scale <= 0)
                    throw new SectionException("units_unavailable", "Document units could not be converted to metres.");
                var measurement = doc.CurrentMeasurement;
                foreach (var raw in args.Array("endpoints", 0, 2))
                {
                    var kind = raw as string;
                    var point = kind == "native_first" && measurement.HasFirstPoint ? measurement.FirstPoint :
                        kind == "native_end" && measurement.HasEndPoint ? measurement.EndPoint : null;
                    if (point == null)
                        throw new SectionException("point_unavailable", "The requested native measurement endpoint is unavailable.");
                    endpoints.Add(kind, NavisContext.ToMetres(point, scale));
                }
                return new Dictionary<string, object>
                {
                    ["up"] = context["up"], ["endpoints"] = endpoints,
                    ["provenance"] = new Dictionary<string, object>
                    {
                        ["frame"] = "federation_world", ["frame_source"] = "navisworks_document",
                        ["document_fingerprint"] = fingerprint, ["model_revision"] = revision.Current(doc),
                        ["document_units"] = doc.Units.ToString()
                    }
                };
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        internal static Dictionary<string, object> InspectionImage(Dictionary<string, object> payload, ModelRevision revision)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "expected_model_revision", "points_m");
                var doc = Router.RequireDocument();
                if (!CameraService.HasView(doc) || args.Text("expected_document_fingerprint") != DocumentContext.Fingerprint(doc) ||
                    args.Text("expected_model_revision") != revision.Current(doc))
                    throw new SectionException("visual_scope_changed", "The active 3D model no longer matches the measurement.");
                var view = doc.ActiveView;
                var width = view.Width;
                var height = view.Height;
                if (width < 64 || height < 64 || width > 3840 || height > 2160)
                    throw new SectionException("viewport_size_unsupported", "The active viewport needs a supported size for pixel alignment.");
                var scale = VisualTargets.MetreScale(doc);
                var points = args.Array("points_m", 2, 2).Select(raw =>
                    SectionArguments.Vector(raw, "points_m")).ToArray();
                var locations = points.Select(point =>
                {
                    var projection = view.ProjectPoint(VisualTargets.Native(point, scale), true, true);
                    if (projection == null || projection.X < 0 || projection.Y < 0 || projection.X >= width || projection.Y >= height)
                        throw new SectionException("witness_offscreen", "Both witness points must project within the active visible section.");
                    return new[] { projection.X, projection.Y };
                }).ToArray();
                using (var camera = view.CreateViewpointCopy())
                using (var image = view.GenerateImage(ImageGenerationStyle.Scene, width, height, true))
                {
                    if (image == null || image.Width != width || image.Height != height)
                        throw new SectionException("render_not_ready", "The inspection image did not match the projected viewport.");
                    using (var live = view.CreateViewpointCopy())
                        if (revision.Current(doc) != args.Text("expected_model_revision") ||
                            !CameraService.SameComponents(doc, live, camera))
                            throw new SectionException("visual_scope_changed", "The view changed during inspection capture.");
                    var result = ReportHandlers.Encode(image, null);
                    result["projected_points"] = locations;
                    return result;
                }
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        internal static Dictionary<string, object> PublishItems(Dictionary<string, object> payload, ModelQueryService queries)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "expected_model_revision", "path_ids");
                var doc = Router.RequireDocument();
                var fingerprint = DocumentContext.Fingerprint(doc);
                var revision = queries.Revision.Current(doc);
                if (args.Text("expected_document_fingerprint") != fingerprint || args.Text("expected_model_revision") != revision)
                    throw new SectionException("model_revision_changed", "The evidence belongs to another live document revision.");
                var paths = VisibilityTargets.Strings(args, "path_ids", 1, ModelQueryService.MaxMatches);
                var check = ModelQueryService.Budget();
                var rows = paths.Distinct(StringComparer.Ordinal).OrderBy(path => path, SelectionHierarchy.PathOrder).Select(path =>
                {
                    check();
                    var item = NavisContext.Resolve(doc, path);
                    if (item == null || NavisContext.PathId(doc, item, check) != path)
                        throw new SectionException("unresolved_paths", "An evidence item no longer resolves on the captured revision.");
                    return new Dictionary<string, object> { ["path_id"] = path, ["model_index"] = NavisContext.ModelIndexFromPath(path) };
                }).ToList();
                return queries.Publish(doc, "engineering_evidence", fingerprint, revision, "node", rows, 1, check);
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        internal static Dictionary<string, object> Source(Model model, int index)
        {
            return new Dictionary<string, object>
            {
                ["model_index"] = index, ["name"] = InterrogationScope.SourceName(model),
                ["source_guid"] = model.SourceGuid == Guid.Empty ? null : model.SourceGuid.ToString("D"),
                ["model_guid"] = model.Guid == Guid.Empty ? null : model.Guid.ToString("D"),
                ["source_units"] = model.Units.ToString(),
                ["placement"] = Transform(model.Transform)
            };
        }

        internal static Dictionary<string, object> Item(Document doc, ModelItem item, string path,
            InterrogationProperties projected, InterrogationProperties.Column[] columns, string mode,
            SectionVector? up, Action check)
        {
            var row = InterrogationItems.Node(item, path);
            row["model_index"] = NavisContext.ModelIndexFromPath(path);
            row["source_identifiers"] = InterrogationItems.SourceIdentifiers(doc, item, path,
                columns.Where(column => !column.Binding.Display &&
                    new[] { "revit_unique_id", "ifc_global_id", "revit_element_id", "autocad_handle" }.Contains(column.Key)).ToArray(),
                check, out var identifierStatus);
            row["identifier_status"] = identifierStatus;
            row["instance_guid"] = item.InstanceGuid == Guid.Empty ? null : item.InstanceGuid.ToString("D");
            row["item_transform"] = Transform(item.Transform);
            if (item.HasGeometry)
            {
                var geometry = item.Geometry;
                row["original_geometry_transform"] = Transform(geometry.OriginalTransform);
                row["active_geometry_transform"] = Transform(geometry.ActiveTransform);
                row["primitive_count"] = geometry.PrimitiveCount;
                row["primitive_types"] = geometry.PrimitiveTypes.ToString();
            }
            var box = InterrogationItems.ReadBounds(doc, item, true, out var status);
            row["bounds"] = box == null ? InterrogationProperties.Status(status) : InterrogationItems.DescribeBounds(box, up);
            var observations = columns.Length > 0 ? projected.Read(doc, item, path, check) : null;
            row["properties"] = columns.ToDictionary(column => column.Key,
                column => (object)InterrogationProperties.Cell(observations, column, mode));
            return row;
        }

        private static object Transform(Transform3D transform)
        {
            if (transform == null) return null;
            var origin = transform.Translation;
            var matrix = transform.Linear;
            return new[] { origin.X, origin.Y, origin.Z,
                matrix.Get(0, 0), matrix.Get(1, 0), matrix.Get(2, 0),
                matrix.Get(0, 1), matrix.Get(1, 1), matrix.Get(2, 1),
                matrix.Get(0, 2), matrix.Get(1, 2), matrix.Get(2, 2) };
        }
    }
}
