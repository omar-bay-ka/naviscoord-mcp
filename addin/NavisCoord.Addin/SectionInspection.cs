using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed partial class SectionService
    {
        private const int MaxQueryMatches = 20000;
        private const int MaxQueries = 4;
        private readonly Dictionary<string, QuerySnapshot> _queries = new Dictionary<string, QuerySnapshot>();

        private sealed class QuerySnapshot
        {
            public string Id, StateId, Relation;
            public DateTime Expires;
            public List<Dictionary<string, object>> Rows;
            public int Skipped;
        }
        private sealed class QueryFilter
        {
            public string Category, Property;
            public object Value;
        }

        private Dictionary<string, object> Query(Document doc, Snapshot before, SectionArguments args, double scale, JobManager.Job job)
        {
            var limit = args.Int("limit", 1, 200, 50);
            if (args.Has("expected_document_fingerprint") && args.Text("expected_document_fingerprint") != _fingerprint)
                throw new SectionException("document_changed", "The active document changed before the section query started.");
            if (args.Has("cursor"))
            {
                if (args.Has("relation") || args.Has("model_indices") || args.Has("properties") || args.Has("exclude_hidden"))
                    throw SectionArguments.Invalid("cursor", "only an optional limit with a continuation cursor");
                var fields = args.Text("cursor").Split('.');
                if (fields.Length != 2 || !_queries.TryGetValue(fields[0], out var snapshot) ||
                    !int.TryParse(fields[1], NumberStyles.None, CultureInfo.InvariantCulture, out var start) ||
                    start < 0 || start >= snapshot.Rows.Count || snapshot.Expires <= DateTime.UtcNow)
                    throw new SectionException("section_query_expired", "Start a new query to get a fresh result cursor.");
                if (snapshot.StateId != before.Id)
                    throw new SectionException("section_state_changed", "Clipping changed between query pages. Start a new query.");
                return Page(doc, snapshot, start, limit);
            }
            if (job == null) throw new SectionException("invalid_arguments", "Submit the first section query as a cancellable job.");
            var boundaries = before.Configuration.Boundaries;
            if (boundaries.Length == 0) throw new SectionException("section_inactive", "Apply or enable a clipping configuration before querying it.");
            var relation = args.Choice("relation", null, "contained", "intersecting", "crossing");
            var hidden = args.Boolean("exclude_hidden", true);
            var models = args.Has("model_indices")
                ? new HashSet<int>(args.Array("model_indices", 1).Select(value => SectionArguments.Integer(value, "model_indices", 0, doc.Models.Count - 1)))
                : new HashSet<int>(Enumerable.Range(0, doc.Models.Count));
            var filters = args.Has("properties") ? args.Array("properties", 0, 32).Select(ParseFilter).ToArray() : Array.Empty<QueryFilter>();
            var rows = new List<Dictionary<string, object>>();
            var skipped = 0;
            foreach (var index in models.OrderBy(i => i))
            {
                EnsureScope();
                var root = doc.Models[index].RootItem;
                if (root == null) continue;
                var pending = new Stack<ModelItem>();
                pending.Push(root);
                while (pending.Count != 0)
                {
                    if (job.CancelRequested) return new Dictionary<string, object> { ["status"] = "cancelled" };
                    var item = pending.Pop();
                    if (hidden && item.IsHidden) continue;
                    foreach (var child in item.Children.Reverse()) pending.Push(child);
                    if (!item.HasGeometry) continue;
                    SectionBounds bounds;
                    try { bounds = ItemBounds(item, scale); }
                    catch (SectionException) { skipped++; continue; }
                    var classification = SectionGeometry.Classify(bounds, boundaries, relation == "crossing", out var faces);
                    if (classification == null || relation == "contained" && classification != "contained" ||
                        !filters.All(filter => MatchesProperty(item, filter)))
                        continue;
                    var path = NavisContext.PathId(doc, item);
                    if (string.IsNullOrEmpty(path)) { skipped++; continue; }
                    if (rows.Count == MaxQueryMatches)
                        throw new SectionException("query_too_broad", "The section matched more than 20,000 items. Narrow the region or add model or property filters.");
                    var row = new Dictionary<string, object>
                    {
                        ["path_id"] = path, ["model_index"] = index, ["name"] = TextLimits.Truncate(item.DisplayName ?? "", 256),
                        ["category"] = TextLimits.Truncate(NavisContext.CategoryOf(item) ?? "", 256), ["classification"] = classification
                    };
                    if (faces.Length > 0) row["boundary_ids"] = faces;
                    rows.Add(row);
                }
                job.Progress("section_query", index + 1, doc.Models.Count);
            }
            if (job.CancelRequested) return new Dictionary<string, object> { ["status"] = "cancelled" };
            EnsureScope();
            var query = new QuerySnapshot
            {
                Id = Guid.NewGuid().ToString("N"), StateId = before.Id, Relation = relation,
                Rows = rows, Skipped = skipped, Expires = DateTime.UtcNow.AddMinutes(10)
            };
            if (_queries.Count >= MaxQueries) _queries.Remove(_queries.Values.OrderBy(value => value.Expires).First().Id);
            _queries.Add(query.Id, query);
            return Page(doc, query, 0, limit);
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

        private static Dictionary<string, object> Page(Document doc, QuerySnapshot snapshot, int start, int limit)
        {
            var next = start + limit;
            return new Dictionary<string, object>
            {
                ["status"] = "completed", ["relation"] = snapshot.Relation, ["state_id"] = snapshot.StateId, ["context"] = Context(doc),
                ["method"] = "bounding_box", ["accuracy"] = "approximate", ["items"] = snapshot.Rows.Skip(start).Take(limit).ToArray(),
                ["next_cursor"] = next < snapshot.Rows.Count ? snapshot.Id + "." + next.ToString(CultureInfo.InvariantCulture) : null,
                ["warnings"] = snapshot.Skipped > 0 ? new[] { "bounds_are_approximate", $"items_with_unusable_bounds_or_ids:{snapshot.Skipped}" }
                    : new[] { "bounds_are_approximate" }
            };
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
