using System;

namespace NavisCoord
{
    internal readonly struct CameraBasis
    {
        public readonly SectionVector Forward, Up, Right;

        public CameraBasis(SectionVector forward, SectionVector up)
        {
            Forward = forward.Unit();
            Right = Forward.Cross(up.Unit());
            if (Right.MaxAbs < 1e-10)
                throw SectionArguments.Invalid("up", "a vector independent of the viewing direction");
            Right = Right.Unit();
            Up = Right.Cross(Forward).Unit();
        }

        public CameraBasis Turn(SectionVector axis, double degrees)
        {
            var rotation = new SectionRotation(axis, degrees);
            return new CameraBasis(rotation.Apply(Forward), rotation.Apply(Up));
        }

        public static CameraBasis Preset(string name, SectionVector octant)
        {
            var up = SectionVector.Axis(2);
            switch (name)
            {
                case "top": return new CameraBasis(up * -1, SectionVector.Axis(1));
                case "bottom": return new CameraBasis(up, SectionVector.Axis(1));
                case "front": return new CameraBasis(SectionVector.Axis(1), up);
                case "back": return new CameraBasis(SectionVector.Axis(1) * -1, up);
                case "left": return new CameraBasis(SectionVector.Axis(0), up);
                case "right": return new CameraBasis(SectionVector.Axis(0) * -1, up);
                case "iso": return new CameraBasis(octant * -1, up);
                default: throw SectionArguments.Invalid("name", "a federation orientation preset");
            }
        }

        public static double Length(SectionVector v)
        {
            if (!v.IsFinite) throw SectionArguments.Invalid("vector", "finite components");
            if (v.MaxAbs == 0) return 0;
            var n = new SectionVector(v.X / v.MaxAbs, v.Y / v.MaxAbs, v.Z / v.MaxAbs);
            return v.MaxAbs * Math.Sqrt(n.Dot(n));
        }

        public (double Distance, double Height, double Farthest) Fit(SectionBounds bounds, bool perspective,
            double verticalField, double aspect, double margin, double near)
        {
            if (aspect <= 0 || margin < 0 || margin >= 0.5)
                throw SectionArguments.Invalid("framing", "a positive aspect and margin below 0.5");
            var usable = 1 - 2 * margin;
            var tan = Math.Tan(verticalField / 2);
            var distance = near;
            var height = 0.01 / usable;
            var maxDepth = 0d;
            foreach (var corner in bounds.Corners())
            {
                var offset = corner - bounds.Center;
                var x = Math.Abs(Right.Dot(offset));
                var y = Math.Abs(Up.Dot(offset));
                var z = Forward.Dot(offset);
                var depth = perspective ? Math.Max(Math.Max(x / aspect, y), 0.005) / (tan * usable) : 0;
                distance = Math.Max(distance, Math.Max(depth, near) - z);
                height = Math.Max(height, 2 * Math.Max(y, x / aspect) / usable);
                maxDepth = Math.Max(maxDepth, z);
            }
            if (!SectionVector.Finite(distance) || !SectionVector.Finite(height))
                throw new SectionException("invalid_framing", "The target cannot be framed at the available precision.");
            return (distance, height, distance + maxDepth);
        }
    }
}
