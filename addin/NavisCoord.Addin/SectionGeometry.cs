using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord
{
    internal readonly struct SectionVector
    {
        public readonly double X, Y, Z;
        public SectionVector(double x, double y, double z) { X = x; Y = y; Z = z; }
        public static SectionVector Axis(int axis) => new SectionVector(axis == 0 ? 1 : 0, axis == 1 ? 1 : 0, axis == 2 ? 1 : 0);
        public static SectionVector operator +(SectionVector a, SectionVector b) => new SectionVector(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static SectionVector operator -(SectionVector a, SectionVector b) => a + b * -1;
        public static SectionVector operator *(SectionVector a, double scale) => new SectionVector(a.X * scale, a.Y * scale, a.Z * scale);
        public double Dot(SectionVector b) => X * b.X + Y * b.Y + Z * b.Z;
        public SectionVector Cross(SectionVector b) => new SectionVector(Y * b.Z - Z * b.Y, Z * b.X - X * b.Z, X * b.Y - Y * b.X);
        public double MaxAbs => Math.Max(Math.Abs(X), Math.Max(Math.Abs(Y), Math.Abs(Z)));
        public bool IsFinite => Finite(X) && Finite(Y) && Finite(Z);
        public bool Positive => X > 0 && Y > 0 && Z > 0;
        public bool Nonnegative => X >= 0 && Y >= 0 && Z >= 0;
        public double[] Json() => new[] { X, Y, Z };
        public SectionVector Unit()
        {
            if (!IsFinite || MaxAbs == 0) throw new SectionException("invalid_arguments", "A direction must be finite and nonzero.");
            var scaled = new SectionVector(X / MaxAbs, Y / MaxAbs, Z / MaxAbs);
            return scaled * (1 / Math.Sqrt(scaled.Dot(scaled)));
        }
        public SectionVector Canonical()
        {
            var unit = Unit();
            var dominant = Math.Abs(unit.X) == unit.MaxAbs ? unit.X : Math.Abs(unit.Y) == unit.MaxAbs ? unit.Y : unit.Z;
            return dominant < 0 ? unit * -1 : unit;
        }
        public static bool Finite(double value) => !double.IsInfinity(value) && !double.IsNaN(value);
    }

    internal readonly struct SectionRotation
    {
        public readonly SectionVector Axis;
        public readonly double Degrees;
        public SectionRotation(SectionVector axis, double degrees)
        {
            if (!SectionVector.Finite(degrees)) throw new SectionException("invalid_arguments", "Rotation must be finite.");
            Axis = axis.Unit();
            Degrees = Math.IEEERemainder(degrees, 360);
        }
        public static SectionRotation Identity => new SectionRotation(SectionVector.Axis(2), 0);
        public SectionVector Apply(SectionVector v)
        {
            var radians = Degrees * Math.PI / 180;
            var cosine = Math.Cos(radians);
            return v * cosine + Axis.Cross(v) * Math.Sin(radians) + Axis * (Axis.Dot(v) * (1 - cosine));
        }
        public SectionRotation Inverse() => new SectionRotation(Axis, -Degrees);
        public SectionRotation Then(SectionRotation next)
        {
            var a = Degrees * Math.PI / 360;
            var b = next.Degrees * Math.PI / 360;
            var left = next.Axis * Math.Sin(b);
            var right = Axis * Math.Sin(a);
            var vector = right * Math.Cos(b) + left * Math.Cos(a) + left.Cross(right);
            var scalar = Math.Cos(b) * Math.Cos(a) - left.Dot(right);
            var length = Math.Sqrt(vector.Dot(vector));
            return length < 1e-14 ? Identity : new SectionRotation(vector, 360 / Math.PI * Math.Atan2(length, scalar));
        }
        public Dictionary<string, object> Json() => new Dictionary<string, object> { ["axis"] = Axis.Json(), ["angle_deg"] = Degrees };
    }

    internal sealed class SectionPlane
    {
        public readonly int Slot;
        public readonly SectionVector Point, Inward;
        public readonly bool Enabled;
        public SectionPlane(int slot, SectionVector point, SectionVector inward, bool enabled = true)
        {
            if (!point.IsFinite || !SectionVector.Finite(inward.Unit().Dot(point)))
                throw new SectionException("invalid_arguments", "Plane position is out of range.");
            Slot = slot;
            Point = point;
            Inward = inward.Unit();
            Enabled = enabled;
        }
        public SectionPlane Move(SectionVector delta) => new SectionPlane(Slot, Point + delta, Inward, Enabled);
        public Dictionary<string, object> Json()
        {
            var normal = Inward.Canonical();
            return new Dictionary<string, object>
            {
                ["slot"] = Slot, ["point"] = Point.Json(), ["normal"] = normal.Json(),
                ["retained_side"] = normal.Dot(Inward) > 0 ? "positive" : "negative", ["enabled"] = Enabled
            };
        }
    }

    internal sealed class SectionBox
    {
        public readonly SectionVector Center, Dimensions;
        public readonly SectionRotation Rotation;
        public SectionBox(SectionVector center, SectionVector dimensions, SectionRotation rotation)
        {
            if (!center.IsFinite || !dimensions.IsFinite || !dimensions.Positive ||
                dimensions.X / 2 <= 0 || dimensions.Y / 2 <= 0 || dimensions.Z / 2 <= 0)
                throw new SectionException("invalid_arguments", "Box center and positive dimensions must be finite.");
            Center = center;
            Dimensions = dimensions;
            Rotation = rotation;
            foreach (var plane in Faces())
                if (!plane.Point.IsFinite || plane.Point.Dot(plane.Inward) == Center.Dot(plane.Inward))
                    throw new SectionException("invalid_arguments", "Box dimensions are below the precision available at its center.");
        }
        public IEnumerable<SectionPlane> Faces()
        {
            var sizes = Dimensions.Json();
            for (var i = 0; i < 3; i++)
            {
                var normal = Rotation.Apply(SectionVector.Axis(i));
                var delta = normal * (sizes[i] / 2);
                yield return new SectionPlane(i * 2 + 1, Center - delta, normal);
                yield return new SectionPlane(i * 2 + 2, Center + delta, normal * -1);
            }
        }
        public Dictionary<string, object> Json() => new Dictionary<string, object>
        {
            ["center"] = Center.Json(), ["dimensions"] = Dimensions.Json(), ["orientation"] = Rotation.Json()
        };
    }

    internal sealed class SectionBounds
    {
        public readonly SectionVector Min, Max;
        public SectionBounds(SectionVector min, SectionVector max)
        {
            if (!min.IsFinite || !max.IsFinite || !(max - min).IsFinite || !(max - min).Nonnegative)
                throw new SectionException("no_geometry", "Invalid geometry bounds.");
            Min = min;
            Max = max;
        }
        public SectionVector Center => Min + (Max - Min) * 0.5;
        public IEnumerable<SectionVector> Corners()
        {
            for (var i = 0; i < 8; i++)
                yield return new SectionVector((i & 1) == 0 ? Min.X : Max.X,
                    (i & 2) == 0 ? Min.Y : Max.Y, (i & 4) == 0 ? Min.Z : Max.Z);
        }
        public static SectionBox Fit(IEnumerable<SectionBounds> bounds, SectionVector padding, SectionRotation rotation)
        {
            var local = rotation.Inverse();
            var corners = bounds.SelectMany(b => b.Corners()).Select(local.Apply).ToArray();
            if (corners.Length == 0) throw new SectionException("no_geometry", "The resolved targets have no usable bounds.");
            var min = new SectionVector(corners.Min(p => p.X), corners.Min(p => p.Y), corners.Min(p => p.Z));
            var max = new SectionVector(corners.Max(p => p.X), corners.Max(p => p.Y), corners.Max(p => p.Z));
            var dimensions = max - min;
            return new SectionBox(rotation.Apply(min + dimensions * 0.5), dimensions + padding * 2, rotation);
        }
    }

    internal static class SectionGeometry
    {
        private readonly struct Constraint
        {
            public readonly SectionVector Normal;
            public readonly double Distance;
            public Constraint(SectionVector normal, double distance) { Normal = normal; Distance = distance; }
            public double At(SectionVector point) => Normal.Dot(point) - Distance;
        }

        public static double Tolerance(double scale) => Math.Max(1e-7, Math.Abs(scale) * (64 * 2.220446049250313e-16));

        // Fourier–Motzkin elimination also handles open-ended sections with no vertices.
        public static bool HasInterior(IEnumerable<SectionPlane> planes)
        {
            var faces = planes.Where(p => p.Enabled).ToArray();
            if (faces.Length == 0) return true;
            var origin = faces[0].Point;
            var tolerance = Tolerance(faces.Max(p => p.Point.MaxAbs));
            var rows = faces.Select(p => new[] { p.Inward.X, p.Inward.Y, p.Inward.Z,
                p.Inward.Dot(p.Point - origin) + tolerance }).ToList();
            for (var axis = 0; axis < 3; axis++)
            {
                var current = axis;
                var next = rows.Where(row => Math.Abs(row[current]) <= 1e-14).ToList();
                foreach (var lower in rows.Where(row => row[current] > 1e-14))
                    foreach (var upper in rows.Where(row => row[current] < -1e-14))
                    {
                        var row = new double[4];
                        for (var i = current + 1; i <= 3; i++)
                            row[i] = lower[i] / lower[current] - upper[i] / upper[current];
                        var magnitude = Math.Max(1, row.Skip(current + 1).Take(2 - current).Select(Math.Abs).DefaultIfEmpty().Max());
                        for (var i = current + 1; i <= 3; i++) row[i] /= magnitude;
                        next.Add(row);
                    }
                rows = next;
            }
            return rows.All(row => SectionVector.Finite(row[3]) && row[3] <= 0);
        }

        // An intersection with an AABB is bounded. Its vertices come from triples of faces,
        // including vertices on planar and linear item bounds. Work about the AABB center.
        public static string Classify(SectionBounds bounds, IReadOnlyList<SectionPlane> planes, bool crossing, out int[] boundaries)
        {
            boundaries = Array.Empty<int>();
            var center = bounds.Center;
            var half = (bounds.Max - bounds.Min) * 0.5;
            var eps = Tolerance(Math.Max(bounds.Min.MaxAbs, bounds.Max.MaxAbs));
            var cuts = planes.Select(p => new Constraint(p.Inward, p.Inward.Dot(p.Point - center))).ToArray();
            var box = Enumerable.Range(0, 6).Select(i =>
                new Constraint(SectionVector.Axis(i / 2) * (i % 2 == 0 ? 1 : -1), -half.Json()[i / 2])).ToArray();
            bool allInside = true;
            var candidates = new List<int>();
            for (var i = 0; i < cuts.Length; i++)
            {
                var n = cuts[i].Normal;
                var radius = Math.Abs(n.X) * half.X + Math.Abs(n.Y) * half.Y + Math.Abs(n.Z) * half.Z;
                if (radius - cuts[i].Distance < -eps) return null;
                if (-radius - cuts[i].Distance < -eps) allInside = false;
                if (-radius - cuts[i].Distance < -eps && radius - cuts[i].Distance > eps) candidates.Add(i);
            }
            if (!crossing)
            {
                if (allInside) return "contained";
                return Vertices(box.Concat(cuts).ToArray(), eps).Any() ? "intersecting" : null;
            }
            var crossed = new List<int>();
            foreach (var i in candidates)
            {
                bool above = false, below = false;
                foreach (var point in Vertices(box.Concat(cuts.Where((_, index) => index != i)).ToArray(), eps))
                {
                    var signed = cuts[i].At(point);
                    above |= signed > eps;
                    below |= signed < -eps;
                    if (!above || !below) continue;
                    crossed.Add(planes[i].Slot);
                    break;
                }
            }
            boundaries = crossed.ToArray();
            return boundaries.Length > 0 ? "crossing" : null;
        }

        internal static SectionBounds IntersectionBounds(SectionBounds bounds, IReadOnlyList<SectionPlane> planes)
        {
            if (planes.Count == 0) return bounds;
            var center = bounds.Center;
            var half = ((bounds.Max - bounds.Min) * 0.5).Json();
            var constraints = Enumerable.Range(0, 6).Select(i =>
                new Constraint(SectionVector.Axis(i / 2) * (i % 2 == 0 ? 1 : -1), -half[i / 2]))
                .Concat(planes.Select(plane => new Constraint(plane.Inward, plane.Inward.Dot(plane.Point - center))))
                .ToArray();
            var vertices = Vertices(constraints, Tolerance(Math.Max(bounds.Min.MaxAbs, bounds.Max.MaxAbs))).ToArray();
            if (vertices.Length == 0) throw new SectionException("no_geometry", "The target bounds do not intersect the active section.");
            return new SectionBounds(center + new SectionVector(vertices.Min(v => v.X), vertices.Min(v => v.Y), vertices.Min(v => v.Z)),
                center + new SectionVector(vertices.Max(v => v.X), vertices.Max(v => v.Y), vertices.Max(v => v.Z)));
        }

        private static IEnumerable<SectionVector> Vertices(Constraint[] constraints, double tolerance)
        {
            for (var i = 0; i < constraints.Length - 2; i++)
                for (var j = i + 1; j < constraints.Length - 1; j++)
                    for (var k = j + 1; k < constraints.Length; k++)
                    {
                        var a = constraints[i];
                        var b = constraints[j];
                        var c = constraints[k];
                        var cross = b.Normal.Cross(c.Normal);
                        var determinant = a.Normal.Dot(cross);
                        if (Math.Abs(determinant) < 1e-12) continue;
                        var point = (cross * a.Distance + c.Normal.Cross(a.Normal) * b.Distance +
                            a.Normal.Cross(b.Normal) * c.Distance) * (1 / determinant);
                        if (point.IsFinite && constraints.All(face => face.At(point) >= -tolerance)) yield return point;
                    }
        }
    }

    internal sealed class SectionException : Exception
    {
        public readonly string Code;
        public readonly Dictionary<string, object> Extra;
        public SectionException(string code, string message, Dictionary<string, object> extra = null) : base(message)
        { Code = code; Extra = extra; }
    }
}
