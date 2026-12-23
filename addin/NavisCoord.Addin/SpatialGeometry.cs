using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord
{
    internal static class SpatialGeometry
    {
        internal static double Gap(double a, double b, double c, double d) => Math.Max(0, Math.Max(c - b, a - d));
        internal static bool Contains(double a, double b, double c, double d, double tolerance) =>
            c >= a - tolerance && d <= b + tolerance;
        internal static bool Overlaps(double a, double b, double c, double d, double tolerance, bool contact) =>
            contact ? Gap(a, b, c, d) <= tolerance : Math.Min(b, d) - Math.Max(a, c) > tolerance;
        internal static SectionVector AxisOverlap(SectionBounds a, SectionBounds b) => new SectionVector(
            Math.Min(a.Max.X, b.Max.X) - Math.Max(a.Min.X, b.Min.X),
            Math.Min(a.Max.Y, b.Max.Y) - Math.Max(a.Min.Y, b.Min.Y),
            Math.Min(a.Max.Z, b.Max.Z) - Math.Max(a.Min.Z, b.Min.Z));
        internal static bool Intersects(SectionBounds a, SectionBounds b, double tolerance, bool contact)
        {
            var overlap = AxisOverlap(a, b);
            return contact ? overlap.X >= -tolerance && overlap.Y >= -tolerance && overlap.Z >= -tolerance
                : overlap.X > tolerance && overlap.Y > tolerance && overlap.Z > tolerance;
        }
        internal static bool Contains(SectionBounds a, SectionBounds b, double tolerance) =>
            Contains(a.Min.X, a.Max.X, b.Min.X, b.Max.X, tolerance) &&
            Contains(a.Min.Y, a.Max.Y, b.Min.Y, b.Max.Y, tolerance) &&
            Contains(a.Min.Z, a.Max.Z, b.Min.Z, b.Max.Z, tolerance);

        internal static (double Min, double Max) Project(SectionBounds box, SectionVector axis, SectionVector origin)
        {
            var center = (box.Center - origin).Dot(axis);
            var half = (box.Max - box.Min) * 0.5;
            var radius = Math.Abs(axis.X) * half.X + Math.Abs(axis.Y) * half.Y + Math.Abs(axis.Z) * half.Z;
            return (center - radius, center + radius);
        }

        internal static double Distance(SectionBounds a, SectionBounds b, string metric, SectionVector? up)
        {
            switch (metric)
            {
                case "center_to_center": return Length(a.Center - b.Center);
                case "vertical":
                    var aa = Project(a, up.Value, a.Center);
                    var bb = Project(b, up.Value, a.Center);
                    return Gap(aa.Min, aa.Max, bb.Min, bb.Max);
                case "horizontal": return Horizontal(a, b, up.Value, 0).Gap;
                default:
                    return Length(new SectionVector(Gap(a.Min.X, a.Max.X, b.Min.X, b.Max.X),
                        Gap(a.Min.Y, a.Max.Y, b.Min.Y, b.Max.Y), Gap(a.Min.Z, a.Max.Z, b.Min.Z, b.Max.Z)));
            }
        }

        internal static bool Relates(string relation, SectionBounds a, SectionBounds b, SectionVector? up,
            double epsilon, bool contact, double min, double max, double maxGap, double distance)
        {
            switch (relation)
            {
                case "intersects": return Intersects(a, b, epsilon, contact);
                case "contained_by": return Contains(b, a, epsilon);
                case "contains": return Contains(a, b, epsilon);
                case "separated_by": return Distance(a, b, "aabb_min", null) > epsilon &&
                    distance >= min - epsilon && distance <= max + epsilon;
            }
            var aa = Project(a, up.Value, a.Center);
            var bb = Project(b, up.Value, a.Center);
            var vertical = Overlaps(aa.Min, aa.Max, bb.Min, bb.Max, epsilon, false);
            if (relation == "vertical_overlap") return vertical;
            if (relation == "above" || relation == "below" || relation == "directly_above" || relation == "directly_below")
            {
                var above = relation.EndsWith("above", StringComparison.Ordinal);
                var gap = above ? aa.Min - bb.Max : bb.Min - aa.Max;
                var offset = (a.Center - b.Center).Dot(up.Value) * (above ? 1 : -1);
                return offset > 0 && gap >= -epsilon && gap <= maxGap + epsilon &&
                    (!relation.StartsWith("directly", StringComparison.Ordinal) || Horizontal(a, b, up.Value, epsilon).Interior);
            }
            var horizontal = Horizontal(a, b, up.Value, epsilon);
            return relation == "horizontal_overlap" ? horizontal.Interior : vertical && !horizontal.Interior && horizontal.Gap <= maxGap + epsilon;
        }

        private static double Length(SectionVector v)
        {
            var max = v.MaxAbs;
            if (max == 0) return 0;
            var scaled = new SectionVector(v.X / max, v.Y / max, v.Z / max);
            var length = max * Math.Sqrt(scaled.Dot(scaled));
            if (!SectionVector.Finite(length)) throw new SectionException("invalid_bounds", "The distance is outside the numeric range.");
            return length;
        }

        internal static (double Gap, bool Interior) Horizontal(SectionBounds a, SectionBounds b, SectionVector up, double tolerance)
        {
            var axis = Math.Abs(up.X) < 0.8 ? SectionVector.Axis(0) : SectionVector.Axis(1);
            var x = up.Cross(axis).Unit();
            var y = up.Cross(x);
            var origin = a.Center;
            var left = Hull(a);
            var right = Hull(b);
            var intersection = left.Length > 2 || right.Length > 2 || left.Length > 1 && right.Length > 1;
            var interior = left.Length > 2 && right.Length > 2;
            foreach (var edge in Edges(left).Concat(Edges(right)))
            {
                var delta = edge.End - edge.Start;
                if (delta.MaxAbs == 0) continue;
                var normal = new SectionVector(-delta.Y, delta.X, 0).Unit();
                var aa = left.Select(p => p.Dot(normal)).ToArray();
                var bb = right.Select(p => p.Dot(normal)).ToArray();
                var overlap = Math.Min(aa.Max(), bb.Max()) - Math.Max(aa.Min(), bb.Min());
                intersection &= overlap >= 0;
                interior &= overlap > tolerance;
            }
            // The normal-only separating-axis test needs a tangent for collinear segments.
            if (left.Length <= 2 && right.Length <= 2)
                intersection = Edges(left).Any(l => Edges(right).Any(r => SegmentsMeet(l, r)));
            if (intersection) return (0, interior);
            var gap = double.PositiveInfinity;
            foreach (var p in left)
                foreach (var edge in Edges(right)) gap = Math.Min(gap, PointSegment(p, edge.Start, edge.End));
            foreach (var p in right)
                foreach (var edge in Edges(left)) gap = Math.Min(gap, PointSegment(p, edge.Start, edge.End));
            return (gap, false);

            SectionVector[] Hull(SectionBounds box)
            {
                var sorted = box.Corners().Select(p => p - origin)
                    .Select(p => new SectionVector(p.Dot(x), p.Dot(y), 0))
                    .Distinct().OrderBy(p => p.X).ThenBy(p => p.Y).ToArray();
                if (sorted.Length < 3) return sorted;
                var lower = Chain(sorted);
                var upper = Chain(sorted.Reverse());
                return lower.Take(lower.Count - 1).Concat(upper.Take(upper.Count - 1)).ToArray();
            }
        }

        private static List<SectionVector> Chain(IEnumerable<SectionVector> points)
        {
            var chain = new List<SectionVector>();
            foreach (var point in points)
            {
                while (chain.Count > 1 && Cross(chain[chain.Count - 2], chain[chain.Count - 1], point) <= 0)
                    chain.RemoveAt(chain.Count - 1);
                chain.Add(point);
            }
            return chain;
        }

        private static double Cross(SectionVector a, SectionVector b, SectionVector c) => (b - a).Cross(c - a).Z;
        private static IEnumerable<(SectionVector Start, SectionVector End)> Edges(SectionVector[] points) =>
            Enumerable.Range(0, points.Length).Select(i => (points[i], points[(i + 1) % points.Length]));

        private static bool SegmentsMeet((SectionVector Start, SectionVector End) a, (SectionVector Start, SectionVector End) b) =>
            Gap(Math.Min(a.Start.X, a.End.X), Math.Max(a.Start.X, a.End.X), Math.Min(b.Start.X, b.End.X), Math.Max(b.Start.X, b.End.X)) == 0 &&
            Gap(Math.Min(a.Start.Y, a.End.Y), Math.Max(a.Start.Y, a.End.Y), Math.Min(b.Start.Y, b.End.Y), Math.Max(b.Start.Y, b.End.Y)) == 0 &&
            Opposite(Cross(a.Start, a.End, b.Start), Cross(a.Start, a.End, b.End)) &&
            Opposite(Cross(b.Start, b.End, a.Start), Cross(b.Start, b.End, a.End));

        private static bool Opposite(double a, double b) => a <= 0 && b >= 0 || b <= 0 && a >= 0;

        private static double PointSegment(SectionVector point, SectionVector a, SectionVector b)
        {
            var v = b - a;
            var length = Length(v);
            if (length == 0) return Length(point - a);
            var unit = v.Unit();
            var along = Math.Max(0, Math.Min(length, (point - a).Dot(unit)));
            return Length(point - (a + unit * along));
        }
    }
}

