using System;
using System.Linq;

namespace NavisCoord.Tests
{
    internal static class CameraGeometryTests
    {
        internal static void Run(Action<string> section, Action<bool, string> check)
        {
            section("Visual camera geometry");
            var top = CameraBasis.Preset("top", default);
            check(top.Forward.Z == -1 && top.Up.Y == 1 && top.Right.X == 1, "Top preset uses federation axes");
            var front = CameraBasis.Preset("front", default);
            check(front.Forward.Y == 1 && front.Up.Z == 1 && front.Right.X == 1, "Front looks along positive federation Y");
            check(Math.Abs(top.Turn(top.Forward, 90).Up.X - 1) < 1e-12, "Positive camera roll turns screen up toward camera right");
            var origin = new SectionVector(1e8, 1e8, 1e8);
            var bounds = new SectionBounds(origin - new SectionVector(2, 3, 1), origin + new SectionVector(2, 3, 1));
            var fit = top.Fit(bounds, true, Math.PI / 2, 2, 0.1, 0.01);
            check(bounds.Corners().All(corner =>
            {
                var offset = corner - bounds.Center;
                var depth = fit.Distance + offset.Dot(top.Forward);
                return depth > 0 && Math.Abs(offset.Dot(top.Up)) <= 0.8 * depth + 1e-12 &&
                    Math.Abs(offset.Dot(top.Right)) <= 1.6 * depth + 1e-12;
            }), "Perspective fits each corner with the requested margin at large coordinates");
            var ortho = top.Fit(bounds, false, 0, 2, 0.1, 0.01);
            check(Math.Abs(ortho.Height - 7.5) < 1e-12, "Orthographic fit computes full height");
            var point = top.Fit(new SectionBounds(origin, origin), false, 0, 1, 0, 0.01);
            check(point.Height == 0.01, "Degenerate points retain a small useful frame");
            var clipped = SectionGeometry.IntersectionBounds(bounds, new[] { new SectionPlane(1, origin, SectionVector.Axis(0)) });
            check(clipped.Min.X == origin.X && clipped.Max.X == bounds.Max.X, "Section framing intersects the original bounds");
            try
            {
                SectionGeometry.IntersectionBounds(bounds, new[] { new SectionPlane(1, origin + SectionVector.Axis(0) * 3, SectionVector.Axis(0)) });
                check(false, "Empty section intersections must fail");
            }
            catch (SectionException ex) { check(ex.Code == "no_geometry", "Empty section intersections fail with no geometry"); }
        }
    }
}
