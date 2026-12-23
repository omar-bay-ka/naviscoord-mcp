using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed partial class SectionService
    {
        private sealed class QueryFilter
        {
            public string Category, Property;
            public object Value;
        }

        private Dictionary<string, object> Query(Document doc, Snapshot before, SectionClipCodec codec,
            Dictionary<string, object> payload, SectionArguments args, double scale, JobManager.Job job)
        {
            const string route = "section/query_items";
            var limit = args.Int("limit", 1, 200, 50);
            var context = new SpatialService.QueryContext(_modelQueries, args, job);
            if (args.Has("cursor"))
            {
                args.Keys("cursor", "limit");
                return context.Continue(route, args, limit);
            }
            if (job == null) throw new SectionException("invalid_arguments", "Submit the first section query as a cancellable job.");
            var boundaries = before.Configuration.Boundaries;
            if (boundaries.Length == 0) throw new SectionException("section_inactive", "Apply or enable a clipping configuration before querying it.");
            var relation = args.Choice("relation", null, "contained", "intersecting", "crossing");
            var structured = args.Has("scope") || args.Has("where") || args.Has("granularity") || args.Has("case_sensitive");
            if (structured && (args.Has("model_indices") || args.Has("properties")))
                throw SectionArguments.Invalid("scope", "structured or legacy selectors without mixing them");
            var selectors = new Dictionary<string, object>(payload);
            var scope = args.Has("scope") ? new Dictionary<string, object>((Dictionary<string, object>)args.Raw("scope"))
                : new Dictionary<string, object>();
            if (args.Has("model_indices"))
            {
                scope["kind"] = "sources";
                scope["model_indices"] = args.Raw("model_indices");
            }
            if (!scope.ContainsKey("visible_only")) scope["visible_only"] = args.Boolean("exclude_hidden", true);
            selectors["scope"] = scope;
            var granularity = ModelQueryScope.Granularity(args, structured ? "engineering_object" : "geometry");
            var hidden = (bool)scope["visible_only"];
            var filters = args.Has("properties") ? args.Array("properties", 0, 32).Select(ParseFilter).ToArray() : Array.Empty<QueryFilter>();
            context.AddCheck((active, check) =>
            {
                check();
                Bind(active);
                if (Read(codec).Id != before.Id)
                    throw new SectionException("section_state_changed", "Clipping changed after the section query.");
            });
            var candidates = context.CandidateItems(new SectionArguments(selectors), granularity);
            var rows = new List<Dictionary<string, object>>();
            var inspected = new Dictionary<string, SectionBounds>(StringComparer.Ordinal);
            var empty = 0;
            var invalid = 0;
            var evaluated = 0;
            foreach (var (path, item) in candidates)
            {
                context.Check();
                if (!filters.All(filter => MatchesProperty(item, filter))) continue;
                SectionBounds bounds;
                try { bounds = ReadItemBounds(item, scale, hidden); }
                catch (Exception error) when (error is SectionException || InterrogationProperties.AccessFailure(error))
                { invalid++; continue; }
                inspected.Add(path, bounds);
                if (bounds == null) { empty++; continue; }
                evaluated++;
                var classification = SectionGeometry.Classify(bounds, boundaries, relation == "crossing", out var faces);
                if (classification == null || relation == "contained" && classification != "contained") continue;
                var row = new Dictionary<string, object>
                {
                    ["path_id"] = path, ["model_index"] = NavisContext.ModelIndexFromPath(path),
                    ["name"] = TextLimits.Truncate(item.DisplayName ?? "", 256),
                    ["category"] = TextLimits.Truncate(NavisContext.CategoryOf(item) ?? "", 256), ["classification"] = classification
                };
                if (faces.Length > 0) row["boundary_ids"] = faces;
                rows.Add(row);
            }
            var metadata = new Dictionary<string, object> { ["relation"] = relation, ["state_id"] = before.Id,
                ["context"] = Context(doc), ["method"] = "bounding_box", ["accuracy"] = "approximate",
                ["frame"] = "federation_world", ["unit"] = "m", ["approximation"] = "axis_aligned_bounds",
                ["evaluated_count"] = evaluated, ["captured_at"] = DateTime.UtcNow.ToString("o"),
                ["skipped"] = new Dictionary<string, object> { ["empty_bounds"] = empty, ["invalid_bounds"] = invalid },
                ["warnings"] = empty + invalid == 0 ? Array.Empty<string>() : new[] { "Some objects were skipped because their bounds were unusable." } };
            if (invalid == 0)
                SpatialService.WatchBounds(context, new SectionArguments(selectors), granularity, hidden,
                    candidates.Select(candidate => candidate.Path).Where(inspected.ContainsKey).ToArray(),
                    Array.Empty<string>(), null, false, (path, _) => inspected[path],
                    item => filters.All(filter => MatchesProperty(item, filter)));
            return context.Publish(route, granularity, rows, limit, metadata, true, invalid == 0 ? null : "invalid_bounds");
        }


        private static QueryFilter ParseFilter(object raw)
        {
            var filter = SectionArguments.Object(raw, "properties");
            filter.Keys("category", "property", "equals");
            var value = filter.Raw("equals");
            if (!(value is string) && !(value is bool) && !(value is double))
                throw SectionArguments.Invalid("equals", "a string, Boolean or number");
            return new QueryFilter { Category = filter.Text("category"), Property = filter.Text("property"), Value = value };
        }

        private static bool MatchesProperty(ModelItem item, QueryFilter filter)
        {
            for (var node = item; node != null; node = node.Parent)
                foreach (var category in node.PropertyCategories)
                {
                    if (category.Name != filter.Category && category.DisplayName != filter.Category) continue;
                    foreach (var property in category.Properties)
                    {
                        if (property.Name != filter.Property && property.DisplayName != filter.Property) continue;
                        var value = property.Value;
                        if (filter.Value is bool boolean && value.IsBoolean && value.ToBoolean() == boolean) return true;
                        if (filter.Value is double number && (value.IsDouble && value.ToDouble() == number ||
                            value.IsInt32 && value.ToInt32() == number)) return true;
                        if (filter.Value is string text && NavisContext.ValueToString(value) == text) return true;
                    }
                }
            return false;
        }

        private static void SaveViewpoint(Document doc, Snapshot before, SectionArguments args, bool dryRun, Dictionary<string, object> body)
        {
            if (before.Configuration.Boundaries.Length == 0)
                throw new SectionException("section_inactive", "Enable clipping before saving a sectioned viewpoint.");
            var name = args.Text("name");
            var path = args.Has("folder_path") ? args.Array("folder_path", 0, 32).Select(raw => SectionArguments.String(raw, "folder_path")).ToArray()
                : Array.Empty<string>();
            GroupItem folder = doc.SavedViewpoints.RootItem;
            foreach (var component in path)
            {
                var matches = folder.Children.OfType<FolderItem>().Where(item => SameName(item.DisplayName, component)).ToArray();
                if (matches.Length != 1)
                    throw new SectionException(matches.Length == 0 ? "not_found" : "ambiguous_spatial_reference",
                        "The destination path does not resolve to exactly one saved viewpoint folder.");
                folder = matches[0];
            }
            if (folder.Children.Any(item => SameName(item.DisplayName, name)))
                throw new SectionException("section_viewpoint_exists", "The destination already contains an item by that name.");
            if (dryRun)
            {
                body["planned_viewpoint"] = new Dictionary<string, object> { ["name"] = name, ["folder_path"] = path };
                return;
            }

            var camera = doc.ActiveView.CreateViewpointCopy();
            using (var saved = new SavedViewpoint(camera) { DisplayName = name })
                if (path.Length == 0) doc.SavedViewpoints.AddCopy(saved);
                else doc.SavedViewpoints.AddCopy(folder, saved);
            var live = folder.Children.OfType<SavedViewpoint>().SingleOrDefault(item => SameName(item.DisplayName, name));
            var reread = live == null ? null : doc.SavedViewpoints.ResolveGuid(live.Guid) as SavedViewpoint;
            if (reread == null || !CameraEqual(camera, reread.Viewpoint))
            {
                if (live != null)
                {
                    var removed = path.Length == 0 ? doc.SavedViewpoints.Remove(live) : doc.SavedViewpoints.Remove(folder, live);
                    if (!removed || folder.Children.Any(item => SameName(item.DisplayName, name)))
                        throw new SectionException("rollback_failed", "The viewpoint did not verify and the inserted item could not be removed.");
                }
                throw new SectionException("section_verification_failed", "The inserted viewpoint could not be verified by GUID and camera.");
            }
            body["viewpoint"] = new Dictionary<string, object>
            {
                ["guid"] = live.Guid.ToString(), ["name"] = live.DisplayName, ["folder_path"] = path,
                ["verification"] = VerificationSources.SavedViewpointReread
            };
        }

        private static bool SameName(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

        internal static bool CameraEqual(Viewpoint a, Viewpoint b)
        {
            if (b == null || a.Projection != b.Projection || (Vec(a.Position) - Vec(b.Position)).MaxAbs > SectionGeometry.Tolerance(Vec(a.Position).MaxAbs))
                return false;
            var ar = Rotation(a.Rotation);
            var br = Rotation(b.Rotation);
            return Enumerable.Range(0, 3).All(axis => (ar.Apply(SectionVector.Axis(axis)) - br.Apply(SectionVector.Axis(axis))).MaxAbs < 1e-8);
        }

        private Dictionary<string, object> Capture(Document doc, Snapshot before, SectionClipCodec codec, SectionArguments args)
        {
            CheckState(before, args, false);
            if (before.Configuration.Boundaries.Length == 0)
                throw new SectionException("section_inactive", "Enable clipping before capturing a section image.");
            var width = args.Int("image_width", 160, 2400, 900);
            var height = args.Int("image_height", 120, 1800, 600);
            _view.RequestDelayedRedraw(ViewRedrawRequests.All);
            using (var image = _view.GenerateImage(ImageGenerationStyle.Scene, width, height, true))
            {
                if (image == null || image.Width != width || image.Height != height)
                    throw new SectionException("render_not_ready", "Navisworks did not render a frame at the requested dimensions.");
                if (Read(codec).Id != before.Id)
                    throw new SectionException("section_state_changed", "Clipping changed while the active image was generated.");
                var result = ReportHandlers.Encode(image, null);
                result.Remove("clash_guid");
                result.Remove("format");
                result["mime_type"] = "image/png";
                result["state_id"] = before.Id;
                return result;
            }
        }
    }
}
