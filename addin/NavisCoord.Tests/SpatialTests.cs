using System;

namespace NavisCoord.Tests
{
    internal static class SpatialTests
    {
        private static SectionBounds Box(double x, double y, double z, double w, double d, double h) =>
            new SectionBounds(new SectionVector(x, y, z), new SectionVector(x + w, y + d, z + h));

        internal static void Run(Action<string> section, Action<bool, string> check)
        {
            section("spatial geometry and saved-set admission");
            var a = Box(0, 0, 0, 2, 2, 2);
            var touch = Box(2, 0, 0, 1, 1, 1);
            var contained = Box(1, 1, 1, 0, 0, 0);
            check(SpatialGeometry.Intersects(a, touch, 0, true), "AABB contact is inclusive");
            check(!SpatialGeometry.Intersects(a, touch, 0, false), "AABB contact is not interior overlap");
            check(SpatialGeometry.Contains(a, contained, 0), "point containment");
            check(!SpatialGeometry.Contains(contained, a, 0), "containment direction");
            check(SpatialGeometry.Distance(a, touch, "aabb_min", null) == 0, "touching AABB distance");
            check(SpatialGeometry.Distance(a, Box(5, 6, 2, 1, 1, 1), "aabb_min", null) == 5, "three-axis gap norm");
            check(SpatialGeometry.Distance(a, contained, "center_to_center", null) == 0, "coincident centers");

            var z = SectionVector.Axis(2);
            var above = Box(1, 1, 3, 1, 1, 1);
            check(SpatialGeometry.Horizontal(a, above, z, 1e-7).Interior, "horizontal interiors overlap");
            check(SpatialGeometry.Distance(a, above, "horizontal", z) == 0, "height is excluded from horizontal distance");
            check(SpatialGeometry.Distance(a, above, "vertical", z) == 1, "projected elevation gap");
            check(SpatialGeometry.Relates("directly_above", above, a, z, 1e-7, true, 0, 0, 1, 0),
                "directly above includes a threshold boundary");
            check(!SpatialGeometry.Relates("directly_above", Box(4, 4, 3, 1, 1, 1), a, z, 1e-7, true, 0, 0, 1, 0),
                "directly above requires horizontal overlap");
            check(!SpatialGeometry.Relates("directly_above", Box(1, 1, 1, 1, 1, 2), a, z, 1e-7, true, 0, 0, 1, 0),
                "a taller center alone does not place the whole candidate above");
            check(!SpatialGeometry.Horizontal(a, touch, z, 1e-7).Interior, "horizontal boundary contact");
            check(SpatialGeometry.Horizontal(a, contained, z, 0).Gap == 0, "point inside projected hull");
            check(SpatialGeometry.Horizontal(Box(0, 0, 0, 1, 0, 0), Box(2, 0, 0, 1, 0, 0), z, 0).Gap == 1,
                "collinear separated projected segments");
            check(SpatialGeometry.Horizontal(Box(0, 0, 0, 1, 0, 0), Box(.5, -1, 0, 0, 2, 0), z, 0).Gap == 0,
                "crossing projected segments");

            var oblique = new SectionVector(1, 0, 1).Unit();
            var p = SpatialGeometry.Project(Box(0, 0, 0, 1, 1, 1), oblique, default);
            check(Math.Abs(p.Min) < 1e-12 && Math.Abs(p.Max - Math.Sqrt(2)) < 1e-12, "oblique elevation includes all corners");
            var q = SpatialGeometry.Project(Box(0, 0, 4, 1, 1, 2), z * -1, default);
            check(q.Min == -6 && q.Max == -4, "negative up vector reverses elevation");
            check(Math.Abs(SpatialGeometry.Distance(Box(1e9, 1e9, 1e9, 2, 2, 2),
                Box(1e9 + 3, 1e9, 1e9, 2, 2, 2), "aabb_min", null) - 1) < 1e-7, "survey-coordinate gap");

            check(RouteContracts.For("model/spatial").Cancellable && !RouteContracts.For("model/spatial").IsMutation,
                "spatial query jobs are cancellable reads");
            check(RouteContracts.For("sets/evaluate").Cancellable && !RouteContracts.For("sets/evaluate").IsMutation,
                "set evaluation jobs are cancellable reads");
            foreach (var route in new[] { "sets/create", "sets/update", "sets/organize", "sets/delete" })
            {
                var contract = RouteContracts.For(route);
                check(contract.IsMutation && contract.RequiresFingerprint && contract.RequiresIdempotency && contract.SupportsDryRun,
                    "saved set route uses document mutation guards: " + route);
            }
        }
    }
}

