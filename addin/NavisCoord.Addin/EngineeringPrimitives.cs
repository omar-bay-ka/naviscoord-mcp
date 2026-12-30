using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.ComApi;
using Autodesk.Navisworks.Api.Interop.ComApi;

namespace NavisCoord
{
    internal static class EngineeringPrimitives
    {
        private const int MaxPrimitives = 1200;

        internal static Dictionary<string, object> Capture(Document doc, ModelItem item, string itemPath, Action check)
        {
            var all = new List<double[][]>();
            var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
            var fragments = 0;
            var misses = 0;
            var complete = true;
            if (!SectionVector.Finite(scale) || scale <= 0)
                return InterrogationProperties.Status("units_unavailable");
            foreach (var node in item.DescendantsAndSelf)
            {
                check();
                if (!node.HasGeometry) continue;
                var nodePath = Equals(node, item) ? itemPath : NavisContext.PathId(doc, node, check);
                using (var geometry = node.Geometry)
                {
                    if (geometry.PrimitiveCount > MaxPrimitives - all.Count) { complete = false; break; }
                }
                try
                {
                    var path = ComApiBridge.ToInwOaPath(node);
                    var matched = 0;
                    foreach (InwOaFragment3 fragment in path.Fragments())
                    {
                        check();
                        var fragmentItem = ComApiBridge.ToModelItem(fragment.path);
                        if (fragmentItem == null || NavisContext.PathId(doc, fragmentItem, check) != nodePath) continue;
                        matched++;
                        var matrix = Doubles(fragment.GetLocalToWorldMatrix().Matrix, 16);
                        var callback = new Collector(all, matrix, scale);
                        fragment.GenerateSimplePrimitives(nwEVertexProperty.eNONE, callback);
                        if (callback.Incomplete) { complete = false; break; }
                        fragments++;
                    }
                    if (matched == 0) misses++;
                }
                catch (Exception error) when (error is COMException || error is InvalidCastException ||
                    error is ArgumentException || error is InvalidOperationException || error is NotSupportedException)
                {
                    misses++;
                }
                if (!complete) break;
            }
            return new Dictionary<string, object>
            {
                ["status"] = all.Count == 0 ? "unavailable" : complete && misses == 0 ? "captured" : "partial",
                ["primitive_count"] = all.Count, ["fragment_count"] = fragments, ["unreadable_geometry_nodes"] = misses,
                ["primitives_m"] = all
            };
        }

        private static double[] Doubles(object raw, int count)
        {
            if (!(raw is Array array) || array.Rank != 1 || array.Length != count)
                throw new InvalidOperationException("The native geometry array has an unexpected shape.");
            var values = array.Cast<object>().Select(value => Convert.ToDouble(value, CultureInfo.InvariantCulture)).ToArray();
            if (values.Any(value => !SectionVector.Finite(value)))
                throw new InvalidOperationException("The native geometry array contains nonfinite values.");
            return values;
        }

        private sealed class Collector : InwSimplePrimitivesCB
        {
            private readonly List<double[][]> _output;
            private readonly double[] _matrix;
            private readonly double _scale;
            internal bool Incomplete { get; private set; }

            internal Collector(List<double[][]> output, double[] matrix, double scale)
            {
                _output = output;
                _matrix = matrix;
                _scale = scale;
            }

            public void Triangle(InwSimpleVertex a, InwSimpleVertex b, InwSimpleVertex c) => Add(a, b, c);
            public void Line(InwSimpleVertex a, InwSimpleVertex b) => Add(a, b);
            public void Point(InwSimpleVertex a) => Add(a);
            public void SnapPoint(InwSimpleVertex a) { }

            private void Add(params InwSimpleVertex[] vertices)
            {
                if (Incomplete || _output.Count == MaxPrimitives) { Incomplete = true; return; }
                var points = new double[vertices.Length][];
                for (var i = 0; i < points.Length; i++)
                {
                    try
                    {
                        var coordinates = Doubles(vertices[i].coord, 3);
                        var x = coordinates[0];
                        var y = coordinates[1];
                        var z = coordinates[2];
                        var w = x * _matrix[3] + y * _matrix[7] + z * _matrix[11] + _matrix[15];
                        if (!SectionVector.Finite(w) || Math.Abs(w) < 1e-15) { Incomplete = true; return; }
                        points[i] = Enumerable.Range(0, 3)
                            .Select(axis => (x * _matrix[axis] + y * _matrix[4 + axis] + z * _matrix[8 + axis] + _matrix[12 + axis]) * _scale / w).ToArray();
                        if (points[i].Any(value => !SectionVector.Finite(value))) { Incomplete = true; return; }
                    }
                    catch (Exception error) when (error is COMException || error is InvalidOperationException ||
                        error is InvalidCastException || error is FormatException || error is OverflowException)
                    { Incomplete = true; return; }
                }
                _output.Add(points);
            }
        }
    }
}
