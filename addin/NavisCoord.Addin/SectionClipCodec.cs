using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord
{
    internal sealed class SectionConfiguration
    {
        public readonly bool Enabled, Linked;
        public readonly SectionBox Box;
        public readonly SectionPlane[] Planes;

        public SectionConfiguration(bool enabled, SectionPlane[] planes = null, SectionBox box = null, bool linked = false)
        {
            Enabled = enabled;
            Planes = planes ?? Array.Empty<SectionPlane>();
            Box = box;
            Linked = linked;
        }

        public SectionConfiguration Toggle(bool enabled) => new SectionConfiguration(enabled, Planes, Box, Linked);
        public SectionPlane[] Boundaries => !Enabled ? Array.Empty<SectionPlane>() :
            Box != null ? Box.Faces().ToArray() : Planes.Where(p => p.Enabled).ToArray();
    }

    /// <summary>Compatibility adapter for the ClipPlaneSet v1 shapes observed in Manage 2026.</summary>
    internal sealed class SectionClipCodec
    {
        private readonly double _scale;
        private readonly Func<SectionVector, SectionRotation> _fromEuler;
        private readonly Func<SectionRotation, SectionVector> _toEuler;

        public SectionClipCodec(double scale, Func<SectionVector, SectionRotation> fromEuler, Func<SectionRotation, SectionVector> toEuler)
        {
            _scale = scale;
            _fromEuler = fromEuler;
            _toEuler = toEuler;
        }

        public SectionConfiguration Decode(string json)
        {
            try
            {
                if (!JsonStrict.TryParseObject(json, out var parsed, out _)) throw Unknown();
                var root = new SectionArguments(parsed);
                Tag(root, "ClipPlaneSet");
                if (root.Has("OrientedBox"))
                {
                    root.Keys("Type", "Version", "Enabled", "OrientedBox");
                    var box = root.Object("OrientedBox");
                    Tag(box, "OrientedBox3D");
                    box.Keys("Type", "Version", "Box", "Rotation");
                    var bounds = box.Array("Box", 2, 2);
                    var min = SectionArguments.Vector(bounds[0], "Box") * _scale;
                    var max = SectionArguments.Vector(bounds[1], "Box") * _scale;
                    var rotation = _fromEuler(box.Vector("Rotation"));
                    return new SectionConfiguration(root.Boolean("Enabled"), box: new SectionBox(min + (max - min) * 0.5, max - min, rotation));
                }
                root.Keys("Type", "Version", "Enabled", "Planes", "Linked");
                var planes = root.Array("Planes", 0, 6).Select((item, index) =>
                {
                    var plane = SectionArguments.Object(item, "Planes");
                    Tag(plane, "ClipPlane");
                    plane.Keys("Type", "Version", "Enabled", "Normal", "Distance");
                    var normal = plane.Vector("Normal").Unit();
                    return new SectionPlane(index + 1, normal * (plane.Number("Distance") * _scale), normal, plane.Boolean("Enabled"));
                }).ToArray();
                return new SectionConfiguration(root.Boolean("Enabled"), planes, linked: root.Boolean("Linked"));
            }
            catch (SectionException) { throw Unknown(); }
        }

        public string Encode(SectionConfiguration configuration)
        {
            var root = Tagged("ClipPlaneSet");
            if (configuration.Box != null)
            {
                var section = configuration.Box;
                var box = Tagged("OrientedBox3D");
                var half = section.Dimensions * 0.5;
                box["Box"] = new[] { Native(section.Center - half), Native(section.Center + half) };
                box["Rotation"] = _toEuler(section.Rotation).Json();
                root["OrientedBox"] = box;
            }
            else
            {
                root["Planes"] = configuration.Planes.Select(plane =>
                {
                    var item = Tagged("ClipPlane");
                    item["Normal"] = plane.Inward.Json();
                    var distance = plane.Point.Dot(plane.Inward) / _scale;
                    if (!SectionVector.Finite(distance)) throw SectionArguments.Invalid("point", "a position within native coordinate range");
                    item["Distance"] = distance;
                    item["Enabled"] = plane.Enabled;
                    return item;
                }).ToArray();
                root["Linked"] = configuration.Linked;
            }
            root["Enabled"] = configuration.Enabled;
            return Json.Write(root);
        }

        public static bool Equivalent(SectionConfiguration expected, SectionConfiguration actual)
        {
            if (expected.Enabled != actual.Enabled || expected.Linked != actual.Linked ||
                expected.Planes.Length != actual.Planes.Length || (expected.Box == null) != (actual.Box == null))
                return false;
            if (expected.Box != null)
            {
                var a = expected.Box;
                var b = actual.Box;
                return Near(a.Center, b.Center) && Near(a.Dimensions, b.Dimensions) &&
                    Enumerable.Range(0, 3).All(axis => (a.Rotation.Apply(SectionVector.Axis(axis)) -
                        b.Rotation.Apply(SectionVector.Axis(axis))).MaxAbs <= 1e-8);
            }
            for (var i = 0; i < expected.Planes.Length; i++)
            {
                var a = expected.Planes[i];
                var b = actual.Planes[i];
                var distanceA = a.Inward.Dot(a.Point);
                var distanceB = b.Inward.Dot(b.Point);
                if (a.Slot != b.Slot || a.Enabled != b.Enabled || (a.Inward - b.Inward).MaxAbs > 1e-8 ||
                    Math.Abs(distanceA - distanceB) > SectionGeometry.Tolerance(Math.Max(Math.Abs(distanceA), Math.Abs(distanceB))))
                    return false;
            }
            return true;
        }

        private double[] Native(SectionVector point)
        {
            var native = point * (1 / _scale);
            if (!native.IsFinite) throw SectionArguments.Invalid("box", "bounds within native coordinate range");
            return native.Json();
        }
        private static bool Near(SectionVector a, SectionVector b)
            => (a - b).MaxAbs <= SectionGeometry.Tolerance(Math.Max(a.MaxAbs, b.MaxAbs));
        private static void Tag(SectionArguments item, string type)
        {
            if (item.Text("Type") != type || item.Int("Version", 1, 1) != 1) throw Unknown();
        }
        private static Dictionary<string, object> Tagged(string type)
            => new Dictionary<string, object> { ["Type"] = type, ["Version"] = 1 };
        private static SectionException Unknown()
            => new SectionException("unsupported_clipping_format", "The active view returned a clipping format outside the verified host profile.");
    }
}
