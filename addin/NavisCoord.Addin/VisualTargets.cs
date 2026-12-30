using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal sealed class VisualTargets
    {
        private readonly ModelQueryService _queries;
        private readonly SpatialService _spatial;

        public VisualTargets(ModelQueryService queries)
        {
            _queries = queries;
            _spatial = new SpatialService(queries);
        }

        public static double MetreScale(Document doc)
        {
            var factor = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
            if (!SectionVector.Finite(factor) || factor <= 0)
                throw new SectionException("units_unavailable", "The federation's document units could not be converted.");
            return factor;
        }

        public static double Scale(string unit)
        {
            if (!ModelPredicate.UnitScale(unit, out var dimension, out var factor) || dimension != 1)
                throw SectionArguments.Invalid("unit", "a supported length unit");
            return factor;
        }

        public static SectionVector Point(Document doc, SectionArguments args)
        {
            args.Keys("xyz", "frame", "unit", "kind");
            var frame = args.Choice("frame", "world", "world", "document");
            return args.Vector("xyz") * (frame == "document" ? MetreScale(doc) : Scale(args.Text("unit", "m")));
        }

        public static SectionVector Vec(Point3D point) => new SectionVector(point.X, point.Y, point.Z);
        public static Point3D Native(SectionVector metres, double scale)
        {
            var native = metres * (1 / scale);
            if (!native.IsFinite) throw SectionArguments.Invalid("position", "a point representable in document units");
            return new Point3D(native.X, native.Y, native.Z);
        }

        public (SectionBounds Bounds, int Resolved, int WithoutBounds) Bounds(Document doc, SectionArguments args,
            double scale, bool? includeHidden, Action check)
        {
            var kind = args.Text("kind");
            if (kind == "point")
            {
                var point = Point(doc, args);
                return (new SectionBounds(point, point), 1, 0);
            }
            if (kind == "box")
            {
                args.Keys("kind", "min", "max", "unit");
                var factor = Scale(args.Text("unit", "m"));
                return (new SectionBounds(args.Vector("min") * factor, args.Vector("max") * factor), 1, 0);
            }
            var location = kind == "clash" && args.Choice("scope", "elements", "location", "elements") == "location";
            if (location)
            {
                var centres = Clashes(doc, args).Where(result => result.Center != null)
                    .Select(result => Vec(result.Center) * scale).Select(p => new SectionBounds(p, p)).ToArray();
                return (SectionService.Union(centres), centres.Length, 0);
            }
            var visibleOnly = !(includeHidden ?? kind == "model");
            var items = Items(doc, args, check);
            var bounds = new List<SectionBounds>();
            foreach (var item in items)
            {
                check();
                if (visibleOnly && LiveModelTargets.Hidden(doc, item)) continue;
                var bound = SectionService.ReadItemBounds(item, scale, visibleOnly);
                if (bound != null) bounds.Add(bound);
            }
            return (SectionService.Union(bounds), items.Length, items.Length - bounds.Count);
        }

        public ModelItem[] Items(Document doc, SectionArguments args, Action check)
        {
            var fingerprint = DocumentContext.Fingerprint(doc);
            var revision = _queries.Revision.Current(doc);
            IEnumerable<ModelItem> items;
            switch (args.Text("kind"))
            {
                case "model":
                case "visible":
                    args.Keys("kind");
                    items = doc.Models.RootItems;
                    break;
                case "selection":
                    args.Keys("kind");
                    items = doc.CurrentSelection.SelectedItems;
                    break;
                case "paths":
                    args.Keys("kind", "path_ids", "expected_model_revision");
                    if (args.Text("expected_model_revision") != revision)
                        throw new SectionException("model_revision_changed", "Use item paths from the current model revision.");
                    items = Resolve(doc, args.Array("path_ids", 1, 10000).Select(id => SectionArguments.String(id, "path_ids")), check);
                    break;
                case "set":
                    args.Keys("kind", "reference");
                    items = VisibilityTargets.ResolveSet(doc, args.Object("reference")).GetSelectedItems(doc);
                    break;
                case "result":
                    args.Keys("kind", "result_ref");
                    items = Resolve(doc, _queries.ResolveResult(args.Text("result_ref"), fingerprint, revision, check), check);
                    break;
                case "query":
                    args.Keys("kind", "scope", "where");
                    var query = new Dictionary<string, object> { ["expected_document_fingerprint"] = fingerprint,
                        ["expected_model_revision"] = revision, ["limit"] = 1d };
                    foreach (var field in new[] { "scope", "where" })
                        if (args.Has(field)) query[field] = args.Raw(field);
                    if (query.Count == 3) throw SectionArguments.Invalid("query", "scope or where");
                    var result = _queries.Execute(query, check: check);
                    var reference = Json.Str(result, "result_ref");
                    if (reference.Length == 0)
                        throw new SectionException(Json.Str(result, "error", "incomplete_result"),
                            Json.Str(result, "detail", "The query did not retain complete membership."));
                    items = Resolve(doc, _queries.ResolveResult(reference, fingerprint, revision, check), check);
                    break;
                case "clash":
                    items = Clashes(doc, args).SelectMany(result => new[] { result.Item1, result.Item2 });
                    break;
                case "region":
                    args.Keys("kind", "region", "scope", "where", "expected_model_revision");
                    var region = args.Object("region");
                    if (region.Text("kind") == "item_bounds" && region.Object("items").Text("kind") == "paths" &&
                        !args.Has("expected_model_revision"))
                        throw SectionArguments.Invalid("expected_model_revision", "the current revision with raw regional paths");
                    var spatial = new Dictionary<string, object> { ["operation"] = "region", ["region"] = args.Raw("region"),
                        ["limit"] = 1d, ["expected_document_fingerprint"] = fingerprint, ["expected_model_revision"] = revision };
                    foreach (var field in new[] { "scope", "where", "expected_model_revision" })
                        if (args.Has(field)) spatial[field] = args.Raw(field);
                    var matched = _spatial.Execute(spatial, null, check);
                    var id = Json.Str(matched, "result_ref");
                    if (id.Length == 0)
                        throw new SectionException(Json.Str(matched, "error", "incomplete_result"),
                            Json.Str(matched, "detail", "The spatial query did not retain complete membership."));
                    items = Resolve(doc, _queries.ResolveResult(id, fingerprint, revision, check), check);
                    break;
                default: throw SectionArguments.Invalid("kind", "a live item selector");
            }
            var resultItems = items.Select(item =>
            {
                check();
                return item ?? throw new SectionException("unresolved_paths", "One or more model items are unavailable.");
            }).Distinct().ToArray();
            if (resultItems.Length == 0) throw new SectionException("empty_selection", "The selector matched no items.");
            return resultItems;
        }

        private static IEnumerable<ModelItem> Resolve(Document doc, IEnumerable<string> paths, Action check)
        {
            foreach (var path in paths.Distinct(StringComparer.Ordinal))
            {
                check();
                yield return NavisContext.Resolve(doc, path);
            }
        }

        internal static ClashResult[] Clashes(Document doc, SectionArguments args)
        {
            args.Keys("kind", "clash_guid", "test_guid", "scope");
            if (!Guid.TryParse(args.Text("clash_guid"), out var guid))
                throw SectionArguments.Invalid("clash_guid", "a native clash GUID");
            var item = doc.GetClash()?.TestsData.ResolveGuid(guid);
            if (!(item is ClashResult) && !(item is ClashResultGroup))
                throw new SectionException("not_found", "The clash is unavailable in the active document.");
            if (args.Has("test_guid"))
            {
                var parent = item.Parent;
                while (parent != null && !(parent is ClashTest)) parent = parent.Parent;
                if (!Guid.TryParse(args.Text("test_guid"), out var test) || parent?.Guid != test)
                    throw new SectionException("not_found", "The clash is outside the requested test.");
            }
            return Router.EnumerateResults(item).ToArray();
        }
    }
}
