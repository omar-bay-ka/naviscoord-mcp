using System;
using System.Collections.Generic;

namespace NavisCoord
{
    internal static class SelectionHierarchy
    {
        internal static readonly IComparer<string> PathOrder = Comparer<string>.Create(ComparePaths);

        private static int ComparePaths(string left, string right)
        {
            var leftStart = 0;
            var rightStart = 0;
            while (leftStart < left.Length && rightStart < right.Length)
            {
                var leftEnd = left.IndexOf('/', leftStart);
                var rightEnd = right.IndexOf('/', rightStart);
                leftEnd = leftEnd < 0 ? left.Length : leftEnd;
                rightEnd = rightEnd < 0 ? right.Length : rightEnd;
                var leftLength = leftEnd - leftStart;
                var rightLength = rightEnd - rightStart;
                var comparison = leftLength.CompareTo(rightLength);
                if (comparison == 0) comparison = string.CompareOrdinal(left, leftStart, right, rightStart, leftLength);
                if (comparison != 0) return comparison;
                leftStart = leftEnd + 1;
                rightStart = rightEnd + 1;
            }
            return (left.Length - leftStart).CompareTo(right.Length - rightStart);
        }

        internal static HashSet<int> Invert(IReadOnlyList<int> parents, bool[] geometry,
            HashSet<int> universe, HashSet<int> selected, Action checkpoint)
        {
            var inside = new bool[parents.Count];
            var outside = new bool[parents.Count];
            for (var index = parents.Count - 1; index >= 0; index--)
            {
                checkpoint();
                inside[index] |= universe.Contains(index);
                outside[index] |= geometry[index] && !universe.Contains(index);
                var parent = parents[index];
                if (parent < 0) continue;
                inside[parent] |= inside[index];
                outside[parent] |= outside[index];
            }
            var result = new HashSet<int>();
            var covered = new bool[parents.Count];
            for (var index = 0; index < parents.Count; index++)
            {
                checkpoint();
                var explicitNode = selected.Contains(index);
                var parent = parents[index];
                if (explicitNode && inside[index] && outside[index])
                    throw new SectionException("selection_scope_split", "A selected branch crosses the inversion scope.");
                if (explicitNode && !inside[index]) result.Add(index);
                covered[index] = explicitNode || parent >= 0 && covered[parent];
                if (covered[index] || !universe.Contains(index)) continue;
                if (outside[index])
                    throw new SectionException("selection_scope_split", "An inverted geometry node has geometry outside the scope.");
                result.Add(index);
            }
            return result;
        }
    }
}
