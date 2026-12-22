using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord
{
    internal sealed class VisibilityApplyException : Exception
    {
        internal Exception RollbackFailure { get; }

        internal VisibilityApplyException(Exception failure, Exception rollbackFailure) : base(failure.Message, failure)
        {
            RollbackFailure = rollbackFailure;
        }
    }

    // An occurrence tree in pre-order, including all federated roots.
    internal sealed class VisibilityPlanning
    {
        private readonly int[] _parents;
        private readonly bool[] _geometry;

        public VisibilityPlanning(int[] parents, bool[] geometry)
        {
            _parents = parents;
            _geometry = geometry;
        }

        public bool[] EffectiveHidden(bool[] flags)
        {
            var effective = new bool[flags.Length];
            for (var i = 0; i < flags.Length; i++)
                effective[i] = flags[i] || (_parents[i] >= 0 && effective[_parents[i]]);
            return effective;
        }

        public int VisibleGeometry(bool[] flags)
        {
            var hidden = EffectiveHidden(flags);
            return Enumerable.Range(0, flags.Length).Count(i => _geometry[i] && !hidden[i]);
        }

        private bool[] Cover(int count, IEnumerable<int> targets)
        {
            var covered = new bool[count];
            foreach (var index in targets) covered[index] = true;
            for (var i = 0; i < count; i++)
                covered[i] |= _parents[i] >= 0 && covered[_parents[i]];
            return covered;
        }

        public int CoveredGeometry(IEnumerable<int> targets)
        {
            var covered = Cover(_parents.Length, targets);
            return Enumerable.Range(0, covered.Length).Count(i => covered[i] && _geometry[i]);
        }

        public bool[] Hide(bool[] before, IEnumerable<int> targets)
        {
            var result = (bool[])before.Clone();
            foreach (var index in targets) result[index] = true;
            return result;
        }

        public bool[] Reveal(bool[] before, IEnumerable<int> targets, bool isolate, bool refine)
        {
            var originallyHidden = EffectiveHidden(before);
            var covered = Cover(before.Length, targets);
            var keep = new bool[before.Length];
            var hasGeometry = false;
            for (var i = 0; i < covered.Length; i++)
            {
                keep[i] = covered[i] && (!refine || !originallyHidden[i]);
                hasGeometry |= keep[i] && _geometry[i];
            }
            if (!hasGeometry)
                throw new InvalidOperationException("The targets contain no geometry in the requested scope.");

            var retained = (bool[])keep.Clone();
            for (var i = keep.Length - 1; i >= 0; i--)
                if (keep[i] && _parents[i] >= 0) keep[_parents[i]] = true;

            var result = (bool[])before.Clone();
            var hidden = new bool[before.Length];
            for (var i = 0; i < result.Length; i++)
            {
                var parentHidden = _parents[i] >= 0 && hidden[_parents[i]];
                if (keep[i])
                {
                    if (_geometry[i] && !retained[i] && (isolate || originallyHidden[i]))
                        throw new NotSupportedException("A required ancestor contains geometry outside the requested targets.");
                    result[i] = false;
                }
                else if (!parentHidden && (isolate || originallyHidden[i]))
                {
                    result[i] = true;
                }
                hidden[i] = parentHidden || result[i];
            }
            return result;
        }

        internal static void ApplyVerified(Action apply, Func<bool> verify, Action rollback, Func<bool> verifyRollback)
        {
            try
            {
                apply();
                if (!verify()) throw new InvalidOperationException("The live hidden flags differ from the proposed state.");
            }
            catch (Exception failure)
            {
                try
                {
                    rollback();
                    if (!verifyRollback()) throw new InvalidOperationException("The original hidden flags did not verify.");
                }
                catch (Exception rollbackFailure)
                {
                    throw new VisibilityApplyException(failure, rollbackFailure);
                }
                throw new VisibilityApplyException(failure, null);
            }
        }
    }
}
