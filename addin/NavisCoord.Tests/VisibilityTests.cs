using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord.Tests
{
    internal static class VisibilityTests
    {
        internal static void Run(Action<string> section, Action<object, object, string> equal, Action<bool, string> check)
        {
            section("geometry selection inversion");
            check(new[] { "1/10", "1/2/1", "1", "0/20", "1/2" }.OrderBy(path => path, SelectionHierarchy.PathOrder)
                .SequenceEqual(new[] { "0/20", "1", "1/2", "1/2/1", "1/10" }), "numeric path order follows the model tree");
            var parents = new[] { -1, 0, 0, -1, 3 };
            var geometry = new[] { false, true, true, false, true };
            var all = new HashSet<int> { 1, 2, 4 };
            check(SelectionHierarchy.Invert(parents, geometry, all, new HashSet<int> { 0 }, () => { }).SetEquals(new[] { 4 }),
                "a selected assembly covers its geometry descendants");
            check(SelectionHierarchy.Invert(parents, geometry, new HashSet<int> { 1, 2 }, new HashSet<int> { 3 }, () => { })
                .SetEquals(new[] { 1, 2, 3 }), "inversion preserves selections outside its scope");
            try
            {
                SelectionHierarchy.Invert(parents, geometry, new HashSet<int> { 1 }, new HashSet<int> { 0 }, () => { });
                check(false, "inversion rejects a scope that splits selected geometry");
            }
            catch (SectionException error)
            {
                equal("selection_scope_split", error.Code, "inversion rejects a scope that splits selected geometry");
            }

            section("visibility hierarchy planning across federated roots");
            // Model 0 contains a nested branch and a sibling. Models 1 and 2
            // each contain one geometric occurrence.
            var planner = new VisibilityPlanning(
                new[] { -1, 0, 1, 1, 0, -1, 5, -1, 7 },
                new[] { false, false, true, true, true, false, true, false, true });
            var before = new[] { true, false, false, true, false, false, false, false, false };
            var show = planner.Reveal(before, new[] { 2 }, isolate: false, refine: false);
            check(show.SequenceEqual(new[] { false, false, false, true, true, false, false, false, false }),
                "revealing a child opens its ancestors and masks unrelated siblings");
            equal(3, planner.VisibleGeometry(show), "show preserves visibility in the other models");
            check(planner.Hide(show, new[] { 1 }).SequenceEqual(new[] { false, true, false, true, true, false, false, false, false }),
                "targeted hide retains prior explicit descendant and unrelated flags");
            var replaced = planner.Reveal(before, new[] { 1, 2, 2, 6 }, isolate: true, refine: false);
            equal(3, planner.VisibleGeometry(replaced), "overlapping, duplicate targets are retained once");
            check(replaced[4] && replaced[7] && !replaced[8], "hide the other federated root without flattening its descendant flags");
            var refined = planner.Reveal(replaced, new[] { 0, 7 }, isolate: true, refine: true);
            equal(2, planner.VisibleGeometry(refined), "refine intersects current visibility and requested geometry");
            check(refined[7], "refine does not recover an excluded source");
            var second = planner.Reveal(refined, new[] { 8 }, isolate: true, refine: false);
            equal(1, planner.VisibleGeometry(second), "replace recovers targets from a different source");
            check(second[0] && second[5] && !second[7], "replace masks the previously retained roots");
            try
            {
                planner.Reveal(refined, new[] { 8 }, isolate: true, refine: true);
                check(false, "empty refine cannot hide the federation");
            }
            catch (InvalidOperationException) { check(true, "empty refine cannot hide the federation"); }

            var parentGeometry = new VisibilityPlanning(new[] { -1, 0 }, new[] { true, true });
            try
            {
                parentGeometry.Reveal(new bool[2], new[] { 1 }, isolate: true, refine: false);
                check(false, "relative isolation cannot expose an unrelated ancestor's own geometry");
            }
            catch (NotSupportedException) { check(true, "relative isolation refuses an ancestor geometry conflict"); }

            var wide = new VisibilityPlanning(new[] { -1 }.Concat(Enumerable.Repeat(0, 200000)).ToArray(),
                new[] { false }.Concat(Enumerable.Repeat(true, 200000)).ToArray());
            var wideFlags = wide.Reveal(new bool[200001], new[] { 123456 }, isolate: true, refine: false);
            equal(1, wide.VisibleGeometry(wideFlags), "wide model fully traversed");
            equal(199999, wideFlags.Count(x => x), "wide model produces a complete mask without a sibling limit");

            var current = new[] { false, true };
            var original = (bool[])current.Clone();
            var proposed = new[] { true, false };
            try
            {
                VisibilityPlanning.ApplyVerified(
                    () => { current[0] = true; throw new InvalidOperationException("second batch failed"); },
                    () => current.SequenceEqual(proposed),
                    () => original.CopyTo(current, 0),
                    () => current.SequenceEqual(original));
                check(false, "partial native failure is rolled back and surfaced");
            }
            catch (VisibilityApplyException error)
            {
                check(error.RollbackFailure == null && current.SequenceEqual(original),
                    "partial native failure restores the original explicit flags");
            }
            try
            {
                VisibilityPlanning.ApplyVerified(() => current[0] = true, () => current.SequenceEqual(proposed),
                    () => { }, () => current.SequenceEqual(original));
                check(false, "a failed rollback is distinguishable from a verified rollback");
            }
            catch (VisibilityApplyException error)
            {
                check(error.RollbackFailure != null, "a failed verification and rollback surface both failures");
            }
        }
    }
}
