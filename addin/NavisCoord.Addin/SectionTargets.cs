using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal sealed partial class SectionService
    {
        private SectionConfiguration AroundItems(Document doc, SectionArguments args, double scale, Dictionary<string, object> reply)
        {
            var current = args.Boolean("current_selection", false);
            if (args.Has("current_selection") && !current)
                throw SectionArguments.Invalid("current_selection", "true when used as a selector");
            var selectors = new[] { current, args.Has("path_ids"), args.Has("set_guid"), args.Has("result_ref") };
            if (selectors.Count(value => value) != 1)
                throw SectionArguments.Invalid("targets", "one of current_selection, path_ids, set_guid or result_ref");
            IEnumerable<ModelItem> models;
            var resolved = new Dictionary<string, object>();
            if (current) models = doc.CurrentSelection.SelectedItems;
            else if (args.Has("result_ref"))
            {
                var context = new SpatialService.QueryContext(_modelQueries, args, null);
                var id = args.Text("result_ref");
                models = _modelQueries.ResolveResult(id, context.Fingerprint, context.Revision, context.Check).Select(context.Resolve);
                resolved["result_ref"] = id;
            }
            else if (args.Has("set_guid"))
            {
                var setId = GuidArgument(args, "set_guid");
                var set = LiveModelTargets.Set(doc, setId);
                if (set == null) throw new SectionException("not_found", "The saved set was not found in the active document.");
                models = set.GetSelectedItems(doc);
                resolved["set_guid"] = setId.ToString();
            }
            else
            {
                var ids = args.Array("path_ids", 1, 10000).Select(p => SectionArguments.String(p, "path_ids"))
                    .Distinct(StringComparer.Ordinal).ToArray();
                var pairs = ids.Select(id => new { Id = id, Item = NavisContext.Resolve(doc, id) }).ToArray();
                var unresolved = pairs.Where(pair => pair.Item == null).Select(pair => pair.Id).ToArray();
                if (unresolved.Length > 0)
                    throw new SectionException("unresolved_paths", "One or more path IDs could not be resolved in the live model.",
                        new Dictionary<string, object> { ["unresolved_path_ids"] = unresolved.Take(64).ToArray() });
                models = pairs.Select(pair => pair.Item);
            }
            var items = models.Distinct().ToArray();
            if (items.Length == 0) throw new SectionException("empty_selection", "The selector resolved no items.");
            PutTargets(doc, resolved, items);
            reply["resolved"] = resolved;
            return new SectionConfiguration(true, box: SectionBounds.Fit(items.Select(item => ItemBounds(item, scale)),
                args.Padding(), args.Orientation()));
        }

        private static SectionConfiguration AroundClash(Document doc, SectionArguments args, double scale, Dictionary<string, object> reply)
        {
            var clashId = GuidArgument(args, "clash_guid");
            var tests = doc.GetClash()?.TestsData;
            var item = tests?.ResolveGuid(clashId);
            if (!(item is ClashResult) && !(item is ClashResultGroup))
                throw new SectionException("not_found", "The clash or clash group was not found in the live document.");
            var test = item.Parent;
            while (test != null && !(test is ClashTest)) test = test.Parent;
            if (test == null || args.Has("test_guid") && test.Guid != GuidArgument(args, "test_guid"))
                throw new SectionException("not_found", "The clash is not within the requested clash test.");
            var results = Router.EnumerateResults(item).ToArray();
            if (results.Length == 0) throw new SectionException("no_geometry", "The clash group has no results.");
            var scope = args.Choice("scope", "location", "location", "elements");
            if (args.Has("dimensions") && args.Has("padding_m"))
                throw SectionArguments.Invalid("dimensions", "either dimensions or context padding");
            var involved = results.SelectMany(result => new[] { result.Item1, result.Item2 }).Where(model => model != null).Distinct().ToArray();
            var resolved = new Dictionary<string, object> { ["clash_guid"] = clashId.ToString(), ["test_guid"] = test.Guid.ToString() };
            PutTargets(doc, resolved, involved);
            reply["resolved"] = resolved;
            SectionBounds[] bounds;
            if (scope == "elements")
            {
                if (results.Any(result => result.Item1 == null || result.Item2 == null))
                    throw new SectionException("no_geometry", "A clash side has no live model item. Use location scope.");
                bounds = involved.Select(part => ItemBounds(part, scale)).ToArray();
            }
            else bounds = results.Select(result =>
            {
                if (result.Center == null) throw new SectionException("no_geometry", "A clash has no recorded center.");
                var center = Vec(result.Center) * scale;
                return new SectionBounds(center, center);
            }).ToArray();
            var extent = Union(bounds);
            var padding = args.Number("padding_m", 1);
            if (padding < 0) throw SectionArguments.Invalid("padding_m", "a nonnegative distance");
            var dimensions = args.Has("dimensions") ? args.Vector("dimensions") :
                extent.Max - extent.Min + new SectionVector(padding, padding, padding) * 2;
            if (!(dimensions - (extent.Max - extent.Min)).Nonnegative)
                throw new SectionException("section_box_too_small", "The requested dimensions do not contain all targets in the chosen scope.");
            return new SectionConfiguration(true, box: new SectionBox(extent.Center, dimensions, SectionRotation.Identity));
        }

        private static Guid GuidArgument(SectionArguments args, string field)
        {
            if (!Guid.TryParse(args.Text(field), out var id)) throw SectionArguments.Invalid(field, "a saved item GUID");
            return id;
        }

        private static void PutTargets(Document doc, Dictionary<string, object> result, ModelItem[] items)
        {
            result["path_ids"] = items.Take(64).Select(item => NavisContext.PathId(doc, item)).Where(path => !string.IsNullOrEmpty(path)).ToArray();
            result["total_items"] = items.Length;
        }

        internal static SectionBounds ItemBounds(ModelItem item, double scale, bool includeHidden = true)
        {
            var bounds = ReadItemBounds(item, scale, includeHidden ? false : (bool?)null);
            if (bounds == null) throw new SectionException("no_geometry", "A target item has no model bounds.");
            return bounds;
        }

        internal static SectionBounds ReadItemBounds(ModelItem item, double scale, bool? ignoreHidden)
        {
            var bounds = ignoreHidden.HasValue ? item.BoundingBox(ignoreHidden.Value) : NavisContext.SafeBoundingBox(item);
            if (bounds == null || bounds.IsEmpty)
                return null;
            return new SectionBounds(Vec(bounds.Min) * scale, Vec(bounds.Max) * scale);
        }

        internal static SectionBounds Union(IReadOnlyList<SectionBounds> bounds)
        {
            if (bounds.Count == 0) throw new SectionException("no_geometry", "There are no usable target bounds.");
            return new SectionBounds(new SectionVector(bounds.Min(b => b.Min.X), bounds.Min(b => b.Min.Y), bounds.Min(b => b.Min.Z)),
                new SectionVector(bounds.Max(b => b.Max.X), bounds.Max(b => b.Max.Y), bounds.Max(b => b.Max.Z)));
        }

        private sealed class SystemReference
        {
            public string Id;
            public GridSystem System;
            public LevelReference[] Levels;
            public LineReference[] Lines;
        }
        private sealed class LevelReference
        {
            public string Id, Name;
            public double? Elevation;
        }
        private sealed class LineReference
        {
            public string Id, Name;
            public SectionVector? Intersection, Tangent;
        }

        private SystemReference[] References(Document doc, double scale)
        {
            if (doc.Grids?.Systems == null) return Array.Empty<SystemReference>();
            var result = new List<SystemReference>();
            var systemIndex = 0;
            foreach (var system in doc.Grids.Systems)
            {
                var systemId = ReferenceId("grid", systemIndex.ToString(CultureInfo.InvariantCulture), system.DisplayName);
                var levels = system.Levels.Select((level, i) => new LevelReference
                {
                    Id = ReferenceId(systemId, i.ToString(CultureInfo.InvariantCulture), level.DisplayName,
                        level.Elevation.ToString("R", CultureInfo.InvariantCulture)),
                    Name = level.DisplayName,
                    Elevation = VerifiedElevation(system, level, scale)
                }).ToArray();
                var nearest = system.Origin == null ? null : system.ClosestIntersection(system.Origin);
                var lines = system.Lines.Select((line, i) =>
                {
                    var entry = new LineReference
                    {
                        Id = ReferenceId(systemId, "line", i.ToString(CultureInfo.InvariantCulture), line.DisplayName),
                        Name = line.DisplayName
                    };
                    if (nearest?.Position == null) return entry;
                    var tangent = Equals(line, nearest.Line1) ? nearest.Line1Direction :
                        Equals(line, nearest.Line2) ? nearest.Line2Direction : null;
                    if (tangent == null) return entry;
                    entry.Intersection = Vec(nearest.Position) * scale;
                    entry.Tangent = new SectionVector(tangent.X, tangent.Y, tangent.Z).Unit();
                    return entry;
                }).ToArray();
                result.Add(new SystemReference { Id = systemId, System = system, Levels = levels, Lines = lines });
                systemIndex++;
            }
            return result.ToArray();
        }

        private string ReferenceId(params string[] parts)
        {
            // Bind names and their live positions to the document/view generation.
            var text = Json.Write(new[] { _scope }.Concat(parts));
            return Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(text));
        }

        private static SectionVector GridUp(GridSystem system)
        {
            var up = system.UpDirection;
            var value = up == null ? default : new SectionVector(up.X, up.Y, up.Z);
            return value.IsFinite && value.MaxAbs > 0 ? value.Unit() : default;
        }

        private static double? VerifiedElevation(GridSystem system, GridLevel level, double scale)
        {
            var origin = system.Origin;
            var up = GridUp(system);
            if (origin == null || up.MaxAbs == 0 || !SectionVector.Finite(level.Elevation)) return null;
            var crossing = level.ClosestIntersection(origin);
            if (crossing?.Position == null || !Equals(crossing.Level, level)) return null;
            var projection = up.Dot(Vec(crossing.Position)) * scale;
            var absolute = level.Elevation * scale;
            var relative = absolute + up.Dot(Vec(origin)) * scale;
            var tolerance = SectionGeometry.Tolerance(Math.Max(Math.Abs(projection), Math.Abs(relative)));
            return SectionVector.Finite(projection) && (Math.Abs(projection - absolute) <= tolerance ||
                Math.Abs(projection - relative) <= tolerance) ? projection : (double?)null;
        }

        private Dictionary<string, object> ListReferences(Document doc)
        {
            var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
            var systems = References(doc, scale);
            return new Dictionary<string, object>
            {
                ["document_fingerprint"] = _fingerprint, ["context"] = Context(doc),
                ["sources"] = Enumerable.Range(0, doc.Models.Count).Select(i => new Dictionary<string, object>
                {
                    ["model_index"] = i, ["source_name"] = Path.GetFileName(doc.Models[i].SourceFileName ?? doc.Models[i].FileName ?? ""),
                    ["native_units"] = doc.Models[i].Units.ToString()
                }).ToArray(),
                ["systems"] = systems.Select(system => new Dictionary<string, object>
                {
                    ["id"] = system.Id, ["name"] = system.System.DisplayName, ["source_model_index"] = null,
                    ["origin"] = system.System.Origin == null ? null : (Vec(system.System.Origin) * scale).Json(),
                    ["up"] = GridUp(system.System).MaxAbs > 0 ? GridUp(system.System).Json() : null,
                    ["levels"] = system.Levels.Select(level => new Dictionary<string, object>
                        { ["id"] = level.Id, ["name"] = level.Name, ["elevation_m"] = level.Elevation }).ToArray(),
                    ["lines"] = system.Lines.Select(line => new Dictionary<string, object>
                    {
                        ["id"] = line.Id, ["name"] = line.Name,
                        ["geometry"] = line.Tangent.HasValue ? "intersection_tangent" : "unverified",
                        ["point"] = line.Intersection?.Json(), ["direction"] = line.Tangent?.Json()
                    }).ToArray()
                }).ToArray(),
                ["warnings"] = systems.Length == 0 ? new[] { "no_grid_systems" } : new[] { "grid_source_ownership_unavailable" }
            };
        }

        internal object ItemGridContext(Document doc, SectionBounds bounds, string requestedSystem)
        {
            Bind(doc);
            var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
            var systems = References(doc, scale);
            var candidates = systems.Where(system => requestedSystem == null || system.Id == requestedSystem).ToArray();
            if (candidates.Length != 1)
                return new Dictionary<string, object>
                {
                    ["status"] = candidates.Length > 1 ? "ambiguous_grid_system" : "grid_system_unavailable",
                    ["candidates"] = systems.Take(32).Select(system => ReferenceCandidate(system.Id, system.System.DisplayName, system.Id)).ToArray()
                };
            var selected = candidates[0];
            var up = GridUp(selected.System);
            if (up.MaxAbs == 0) return InterrogationProperties.Status("unverified_grid_up");
            var heights = bounds.Corners().Select(point => up.Dot(point)).ToArray();
            var levels = selected.Levels.Where(level => level.Elevation.HasValue).OrderBy(level => level.Elevation).ToArray();
            var bands = levels.Select((level, i) => new
            {
                level.Id, level.Name, Low = level.Elevation.Value,
                High = i + 1 < levels.Length ? levels[i + 1].Elevation : null
            }).Where(band => heights.Max() >= band.Low && heights.Min() <= (band.High ?? double.PositiveInfinity))
                .Select(band => new Dictionary<string, object>
                {
                    ["id"] = band.Id, ["name"] = band.Name, ["lower_elevation_m"] = band.Low,
                    ["upper_elevation_m"] = band.High
                }).ToArray();
            var center = bounds.Center * (1 / scale);
            var crossing = selected.System.ClosestIntersection(new Point3D(center.X, center.Y, center.Z));
            var point = crossing?.Position == null ? (SectionVector?)null : Vec(crossing.Position) * scale;
            var nearest = crossing == null ? null : new Dictionary<string, object>
            {
                ["label"] = crossing.DisplayName, ["point_m"] = point?.Json(),
                ["distance_m"] = point.HasValue ? (double?)Math.Sqrt((point.Value - bounds.Center).Dot(point.Value - bounds.Center)) : null
            };
            return new Dictionary<string, object>
            {
                ["status"] = "inferred", ["basis"] = "axis_aligned_bounds", ["grid_system_id"] = selected.Id,
                ["grid_system_name"] = selected.System.DisplayName, ["level_candidates"] = bands,
                ["unverified_level_count"] = selected.Levels.Length - levels.Length,
                ["nearest_intersection_from_bounds_center"] = nearest
            };
        }

        private IEnumerable<SystemReference> RequestedSystems(Document doc, SectionArguments args, double scale)
        {
            var systems = References(doc, scale);
            if (args.Has("source_model_index"))
                throw new SectionException("spatial_reference_unavailable", "The public grid API does not attribute systems to source models. Use a grid system ID.",
                    new Dictionary<string, object> { ["candidates"] = systems.Select(s => ReferenceCandidate(s.Id, s.System.DisplayName, s.Id)).ToArray() });
            if (!args.Has("grid_system")) return systems;
            var key = args.Text("grid_system");
            return systems.Where(s => Matches(s.Id, s.System.DisplayName, key));
        }

        private SectionConfiguration AtLevel(Document doc, SectionArguments args, double scale, Dictionary<string, object> reply)
        {
            var key = args.Text("level");
            var systems = RequestedSystems(doc, args, scale);
            var levels = systems.SelectMany(system => system.Levels.Select(level => new { System = system, Level = level })).ToArray();
            var matches = levels.Where(x => Matches(x.Level.Id, x.Level.Name, key)).ToArray();
            if (matches.Length != 1)
                throw ReferenceError(matches.Length, "level", (matches.Length == 0 ? levels : matches)
                    .Select(x => ReferenceCandidate(x.Level.Id, x.Level.Name, x.System.Id)));
            var match = matches[0];
            var ids = new List<string> { match.Level.Id };
            reply["resolved"] = new Dictionary<string, object> { ["reference_ids"] = ids };
            if (!match.Level.Elevation.HasValue)
                throw new SectionException("spatial_reference_unavailable", "The level elevation could not be verified. Supply an explicit elevation to section_slice.");
            var elevation = match.Level.Elevation.Value;
            var up = GridUp(match.System.System);
            var floor = args.Choice("type", "cut", "cut", "floor_slice") == "floor_slice";
            if (!floor)
            {
                if (args.Has("lower_offset_m") || args.Has("upper_offset_m") || args.Has("upper_level"))
                    throw SectionArguments.Invalid("type", "floor_slice for upper or lower boundaries");
                return new SectionConfiguration(true, new[] { new SectionPlane(1, up * (elevation + args.Number("offset_m", 0)), up * args.Side("negative")) });
            }
            if (args.Has("offset_m") || args.Has("retained_side"))
                throw SectionArguments.Invalid("type", "cut when specifying offset_m or retained_side");
            var hasLower = args.Has("lower_offset_m");
            if (hasLower != args.Has("upper_offset_m"))
                throw SectionArguments.Invalid("offsets", "both lower_offset_m and upper_offset_m");
            if (hasLower && !args.Has("upper_level"))
                return Band(up * (elevation + args.Number("lower_offset_m")), up * (elevation + args.Number("upper_offset_m")), up);
            var options = match.System.Levels.Where(level => level.Id != match.Level.Id).ToArray();
            LevelReference[] upper;
            if (args.Has("upper_level"))
                upper = options.Where(level => Matches(level.Id, level.Name, args.Text("upper_level"))).ToArray();
            else
            {
                if (options.Any(level => !level.Elevation.HasValue))
                    throw new SectionException("spatial_reference_unavailable", "An unverified elevation prevents selecting the next level. Specify an upper level or both offsets.");
                var higher = options.Where(level => level.Elevation > elevation).OrderBy(level => level.Elevation).ToArray();
                upper = higher.TakeWhile(level => level.Elevation == higher[0].Elevation).ToArray();
            }
            if (upper.Length != 1 || !upper[0].Elevation.HasValue)
                throw ReferenceError(upper.Length, "upper level", (upper.Length == 0 ? options : upper)
                    .Select(level => ReferenceCandidate(level.Id, level.Name, match.System.Id)));
            ids.Add(upper[0].Id);
            return Band(up * (elevation + args.Number("lower_offset_m", 0)),
                up * (upper[0].Elevation.Value + args.Number("upper_offset_m", 0)), up);
        }

        private SectionConfiguration AtGrid(Document doc, SectionArguments args)
        {
            var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
            var systems = RequestedSystems(doc, args, scale);
            var lines = systems.SelectMany(s => s.Lines.Select(l => ReferenceCandidate(l.Id, l.Name, s.Id))).ToArray();
            var key = args.Text("line");
            var found = lines.Where(line => Matches((string)line["id"], (string)line["name"], key)).ToArray();
            if (found.Length != 1) throw ReferenceError(found.Length, "grid line", found.Length == 0 ? lines : found);
            throw new SectionException("unsupported_grid_geometry",
                "The grid API exposes intersection tangents but no verified straight-line definition. Use an explicit world point and direction.",
                new Dictionary<string, object> { ["candidates"] = found });
        }

        private static bool Matches(string id, string name, string key)
            => id == key || string.Equals(name, key, StringComparison.OrdinalIgnoreCase);
        private static Dictionary<string, object> ReferenceCandidate(string id, string name, string system)
            => new Dictionary<string, object> { ["id"] = id, ["name"] = name, ["grid_system_id"] = system };
        private static SectionException ReferenceError(int count, string type, IEnumerable<Dictionary<string, object>> candidates)
            => new SectionException(count > 1 ? "ambiguous_spatial_reference" : "spatial_reference_unavailable",
                count > 1 ? $"Multiple entries match the requested {type}. Use its reference ID." : $"No verified {type} matched.",
                new Dictionary<string, object> { ["candidates"] = candidates.Take(64).ToArray() });
    }
}
