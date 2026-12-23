using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed partial class SectionService
    {
        private static readonly Dictionary<string, string[]> OperationFields = new Dictionary<string, string[]>
        {
            ["get_state"] = Array.Empty<string>(), ["list_references"] = Array.Empty<string>(),
            ["clear"] = Array.Empty<string>(), ["set_enabled"] = new[] { "enabled" },
            ["set_planes"] = new[] { "planes", "mode" }, ["set_box"] = new[] { "bounds", "center", "dimensions", "orientation" },
            ["transform"] = new[] { "target", "operation" }, ["restore"] = new[] { "state_id" },
            ["around_items"] = new[] { "current_selection", "path_ids", "set_guid", "result_ref", "padding_m", "axis_padding_m", "orientation", "expected_model_revision" },
            ["around_clash"] = new[] { "clash_guid", "test_guid", "scope", "padding_m", "dimensions" },
            ["slice"] = new[] { "center", "elevation_m", "direction", "thickness_m", "keep_existing" },
            ["at_level"] = new[] { "level", "grid_system", "source_model_index", "type", "offset_m", "retained_side",
                "lower_offset_m", "upper_offset_m", "upper_level" },
            ["at_grid"] = new[] { "line", "grid_system", "source_model_index", "retained_side", "offset_m", "thickness_m" },
            ["query_items"] = new[] { "cursor", "relation", "model_indices", "properties", "exclude_hidden", "limit",
                "scope", "where", "case_sensitive", "granularity", "expected_model_revision" },
            ["save_viewpoint"] = new[] { "name", "folder_path" },
            ["capture_image"] = new[] { "image_width", "image_height", "expected_state_id" }
        };

        private static void ValidateKeys(string operation, SectionArguments args)
        {
            var fields = OperationFields[operation].AsEnumerable();
            if (Mutations.Contains(operation))
                fields = fields.Concat(new[] { "expected_document_fingerprint", "expected_state_id", "dry_run", "idempotency_key", "target_id" });
            if (operation == "query_items")
                fields = fields.Concat(new[] { "expected_document_fingerprint", "target_id" });
            args.Keys(fields.ToArray());
        }

        private SectionConfiguration Candidate(Document doc, SectionConfiguration current, string operation,
            SectionArguments args, double scale, Dictionary<string, object> reply)
        {
            switch (operation)
            {
                case "set_enabled": return current.Toggle(args.Boolean("enabled"));
                case "set_planes": return SetPlanes(doc, current, args);
                case "set_box": return SetBox(args);
                case "transform": return Transform(current, args);
                case "clear": return new SectionConfiguration(false);
                case "restore": return ResolveSnapshot(args.Text("state_id")).Configuration;
                case "around_items": return AroundItems(doc, args, scale, reply);
                case "around_clash": return AroundClash(doc, args, scale, reply);
                case "slice": return Slice(doc, current, args);
                case "at_level": return AtLevel(doc, args, scale, reply);
                case "at_grid": return AtGrid(doc, args);
                default: throw new SectionException("unknown_route", "Unknown section operation.");
            }
        }

        private static SectionConfiguration SetPlanes(Document doc, SectionConfiguration current, SectionArguments args)
        {
            var patch = args.Choice("mode", "replace", "replace", "patch") == "patch";
            if (patch && current.Box != null) throw new SectionException("section_mode_mismatch", "Plane patches require plane mode.");
            var planes = patch ? current.Planes.ToDictionary(plane => plane.Slot) : new Dictionary<int, SectionPlane>();
            var seen = new HashSet<int>();
            foreach (var item in args.Array("planes", 1, 6))
            {
                var spec = SectionArguments.Object(item, "planes");
                spec.Keys("slot", "point", "direction", "retained_side", "enabled");
                var slot = spec.Int("slot", 1, 6);
                if (!seen.Add(slot)) throw SectionArguments.Invalid("planes", "unique slots");
                planes.TryGetValue(slot, out var previous);
                var point = spec.Has("point") || previous == null ? spec.Vector("point") : previous.Point;
                var inward = previous == null || spec.Has("direction")
                    ? Direction(doc, spec.Raw("direction")) * spec.Side() : previous.Inward;
                if (previous != null && !spec.Has("direction") && spec.Has("retained_side"))
                    inward = inward.Canonical() * spec.Side();
                planes[slot] = new SectionPlane(slot, point, inward, spec.Boolean("enabled", previous?.Enabled ?? true));
            }
            return Planes(patch ? current.Enabled : true, planes, patch && current.Linked);
        }

        private static SectionConfiguration Planes(bool enabled, Dictionary<int, SectionPlane> planes, bool linked = false)
        {
            // The native array position is its slot. Keep gaps dormant so a later patch
            // addresses exactly the slot returned by the SDK.
            var slots = Enumerable.Range(1, planes.Keys.DefaultIfEmpty(0).Max()).Select(slot =>
                planes.TryGetValue(slot, out var plane) ? plane : new SectionPlane(slot, default, SectionVector.Axis(0), false)).ToArray();
            return new SectionConfiguration(enabled, slots, linked: linked);
        }

        private static SectionConfiguration SetBox(SectionArguments args)
        {
            var rotation = args.Orientation();
            if (!args.Has("bounds"))
                return new SectionConfiguration(true, box: new SectionBox(args.Vector("center"), args.Vector("dimensions"), rotation));
            if (args.Has("center") || args.Has("dimensions")) throw SectionArguments.Invalid("bounds", "either bounds or center and dimensions");
            var bounds = args.Object("bounds");
            bounds.Keys("min", "max");
            var min = bounds.Vector("min");
            var dimensions = bounds.Vector("max") - min;
            return new SectionConfiguration(true, box: new SectionBox(min + dimensions * 0.5, dimensions, rotation));
        }

        private static SectionConfiguration Transform(SectionConfiguration current, SectionArguments args)
        {
            var operation = args.Object("operation");
            var kind = operation.Choice("kind", null, "translate", "move_normal", "rotate", "resize", "offset_bounds", "flip");
            var box = current.Box;
            var targetBox = args.Raw("target") as string;
            if (targetBox != null && targetBox != "box") throw SectionArguments.Invalid("target", "box or a list of slots");
            if (targetBox == "box" && box == null || targetBox == null && box != null)
                throw new SectionException("section_mode_mismatch", "The transform target does not match the current section mode.");
            var slots = targetBox != null ? Array.Empty<int>() : args.Array("target", 1, 6)
                .Select(p => SectionArguments.Integer(p, "target", 1, 6)).ToArray();
            if (slots.Distinct().Count() != slots.Length || slots.Any(slot => current.Planes.All(p => p.Slot != slot)))
                throw SectionArguments.Invalid("target", "unique slots present in the active plane set");

            SectionVector delta = default, pivot = default, dimensions = default;
            var rotation = SectionRotation.Identity;
            double offset = 0;
            switch (kind)
            {
                case "translate":
                    operation.Keys("kind", "delta", "frame");
                    delta = operation.Vector("delta");
                    if (operation.Choice("frame", "world", "world", "box_local") == "box_local")
                    {
                        if (box == null) throw SectionArguments.Invalid("frame", "world for plane translations");
                        delta = box.Rotation.Apply(delta);
                    }
                    break;
                case "rotate":
                    operation.Keys("kind", "axis", "angle_deg", "pivot");
                    rotation = new SectionRotation(operation.Vector("axis"), operation.Number("angle_deg"));
                    pivot = operation.Vector("pivot");
                    break;
                case "resize":
                case "offset_bounds":
                    if (box == null) throw SectionArguments.Invalid("target", "a box when changing dimensions");
                    var field = kind == "resize" ? "dimensions" : "delta_m";
                    operation.Keys("kind", field);
                    dimensions = kind == "resize" ? operation.Vector(field) : box.Dimensions + operation.Vector(field) * 2;
                    break;
                case "move_normal":
                    operation.Keys("kind", "distance_m");
                    if (slots.Length != 1) throw SectionArguments.Invalid("target", "one plane slot for a normal offset");
                    offset = operation.Number("distance_m");
                    break;
                case "flip":
                    operation.Keys("kind");
                    if (box != null) throw SectionArguments.Invalid("target", "one or more plane slots to flip");
                    break;
            }

            if (box != null)
            {
                switch (kind)
                {
                    case "translate": box = new SectionBox(box.Center + delta, box.Dimensions, box.Rotation); break;
                    case "rotate": box = new SectionBox(pivot + rotation.Apply(box.Center - pivot), box.Dimensions, box.Rotation.Then(rotation)); break;
                    default: box = new SectionBox(box.Center, dimensions, box.Rotation); break;
                }
                return new SectionConfiguration(current.Enabled, box: box);
            }
            var updated = current.Planes.Select(p =>
            {
                if (!slots.Contains(p.Slot)) return p;
                switch (kind)
                {
                    case "translate": return p.Move(delta);
                    case "move_normal": return p.Move(p.Inward.Canonical() * offset);
                    case "rotate": return new SectionPlane(p.Slot, pivot + rotation.Apply(p.Point - pivot), rotation.Apply(p.Inward), p.Enabled);
                    default: return new SectionPlane(p.Slot, p.Point, p.Inward * -1, p.Enabled);
                }
            }).ToArray();
            return new SectionConfiguration(current.Enabled, updated, linked: current.Linked);
        }

        private static SectionConfiguration Slice(Document doc, SectionConfiguration current, SectionArguments args)
        {
            if (args.Has("center") == args.Has("elevation_m"))
                throw SectionArguments.Invalid("center", "exactly one of center or elevation_m");
            var inputDirection = args.Raw("direction") ?? "up";
            if (args.Has("elevation_m") && !Equals(inputDirection, "up"))
                throw SectionArguments.Invalid("direction", "up when using elevation_m");
            var direction = Direction(doc, inputDirection);
            var center = args.Has("center") ? args.Vector("center") : direction * args.Number("elevation_m");
            var half = args.Thickness() * 0.5;
            var keep = args.Boolean("keep_existing", false);
            if (keep && current.Box != null) throw new SectionException("section_mode_mismatch", "Keep existing applies to clipping planes.");
            if (keep && !current.Enabled && current.Planes.Any(p => p.Enabled))
                throw new SectionException("section_mode_mismatch", "Enable the existing configuration before retaining its planes.");
            return Band(center - direction * half, center + direction * half, direction, keep ? current : null);
        }

        private static SectionConfiguration Band(SectionVector lower, SectionVector upper, SectionVector direction,
            SectionConfiguration current = null)
        {
            var planes = current?.Planes.ToDictionary(p => p.Slot) ?? new Dictionary<int, SectionPlane>();
            var free = Enumerable.Range(1, 6).Where(slot => !planes.ContainsKey(slot)).Take(2).ToArray();
            if (free.Length < 2) throw SectionArguments.Invalid("keep_existing", "two free plane slots");
            planes[free[0]] = new SectionPlane(free[0], lower, direction);
            planes[free[1]] = new SectionPlane(free[1], upper, direction * -1);
            if (!SectionGeometry.HasInterior(planes.Values))
                throw new SectionException("empty_section", "The slice and retained planes do not enclose a region with positive thickness.");
            return Planes(true, planes, current?.Linked ?? false);
        }

        private static SectionVector Direction(Document doc, object input)
        {
            if (input is string preset)
            {
                switch (preset)
                {
                    case "+x": return SectionVector.Axis(0);
                    case "-x": return SectionVector.Axis(0) * -1;
                    case "+y": return SectionVector.Axis(1);
                    case "-y": return SectionVector.Axis(1) * -1;
                    case "+z": return SectionVector.Axis(2);
                    case "-z": return SectionVector.Axis(2) * -1;
                    case "up": return Up(doc);
                    case "down": return Up(doc) * -1;
                    case "camera_forward":
                        return Rotation(doc.ActiveView.CreateViewpointCopy().Rotation).Apply(SectionVector.Axis(2) * -1);
                }
            }
            return SectionArguments.Vector(input, "direction").Unit();
        }
    }
}
