using System;
using System.Linq;

namespace NavisCoord.Tests
{
    internal static class SectionTests
    {
        public static void Run(Action<string> section, Action<object, object, string> equal, Action<bool, string> check)
        {
            section("section clipping fixtures and geometry");
            var codec = new SectionClipCodec(.01, e => new SectionRotation(SectionVector.Axis(2), e.Z * 180 / Math.PI),
                r => SectionVector.Axis(2) * (r.Degrees * Math.PI / 180));
            const string reset = "{\"Type\":\"ClipPlaneSet\",\"Version\":1,\"Planes\":[],\"Linked\":false,\"Enabled\":false}";
            const string plane = "{\"Type\":\"ClipPlaneSet\",\"Version\":1,\"Planes\":[{\"Type\":\"ClipPlane\",\"Version\":1,\"Normal\":[0,0,-1],\"Distance\":-1500,\"Enabled\":true}],\"Linked\":false,\"Enabled\":true}";
            const string box = "{\"Type\":\"ClipPlaneSet\",\"Version\":1,\"OrientedBox\":{\"Type\":\"OrientedBox3D\",\"Version\":1,\"Box\":[[50,150,-100],[450,550,100]],\"Rotation\":[0,0,1.5707963267948664]},\"Enabled\":true}";
            equal(reset, codec.Encode(codec.Decode(reset)), "native reset payload");
            var cut = codec.Decode(plane);
            equal(15.0, cut.Planes[0].Point.Z, "centimetres to metres");
            equal("negative", cut.Planes[0].Json()["retained_side"], "canonical retained side");
            var disabled = codec.Decode(codec.Encode(cut.Toggle(false)));
            equal(0, disabled.Boundaries.Length, "global disable clips nothing");
            check(SectionClipCodec.Equivalent(cut, disabled.Toggle(true)), "enable preserves plane geometry");
            var rotated = codec.Decode(box);
            check(SectionClipCodec.Equivalent(rotated, codec.Decode(codec.Encode(rotated))), "rotated box round-trip");
            try { codec.Decode(reset.Replace("\"Version\":1", "\"Version\":2")); check(false, "reject a future payload"); }
            catch (SectionException error) { equal("unsupported_clipping_format", error.Code, "reject a future payload"); }

            var x = SectionVector.Axis(0);
            var y = SectionVector.Axis(1);
            var z = SectionVector.Axis(2);
            var clip = new[] { new SectionPlane(1, default, x), new SectionPlane(2, x * 2, x * -1) };
            check(SectionGeometry.HasInterior(clip), "positive slice thickness");
            check(!SectionGeometry.HasInterior(new[] { clip[0], new SectionPlane(2, x * -2, x * -1) }), "disjoint half-spaces");
            check(!SectionGeometry.HasInterior(new[] { clip[0], new SectionPlane(2, default, x * -1) }), "zero-thickness slice");
            var moved = clip.Select(p => p.Move(x * 6 + z)).ToArray();
            equal(2.0, (moved[1].Point - moved[0].Point).Dot(x), "paired translation preserves thickness");

            var bounds = new SectionBounds(new SectionVector(-1, -1, -1), new SectionVector(1, 1, 1));
            var first = new SectionPlane(1, new SectionVector(.75, .75, 0), x + y);
            var second = new SectionPlane(2, new SectionVector(-.75, -.75, 0), (x + y) * -1);
            equal(null, SectionGeometry.Classify(bounds, new[] { first, second }, false, out _), "independent overlap is insufficient");
            equal("crossing", SectionGeometry.Classify(bounds, new[] { first }, true, out var crossing), "strict crossing");
            equal(1, crossing.Single(), "crossed plane slot");
            var diagonal = new SectionBox(default, new SectionVector(4, .3, 2), new SectionRotation(z, 45));
            var outside = new SectionBounds(new SectionVector(1, -1, -.1), new SectionVector(1.1, -.9, .1));
            equal(null, SectionGeometry.Classify(outside, diagonal.Faces().ToArray(), false, out _), "rotated box rejects points inside its world AABB");
            var composed = new SectionRotation(x, 90).Then(new SectionRotation(z, 90));
            check((composed.Apply(y) - z).MaxAbs < 1e-8, "rotations compose in world order");
        }
    }
}
