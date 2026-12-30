using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class VisibilityModel
    {
        internal readonly Document Document;
        internal readonly List<ModelItem> Items = new List<ModelItem>();
        internal readonly List<int> Parents = new List<int>();
        internal readonly List<int> Sources = new List<int>();
        internal readonly List<int> Roots = new List<int>();
        internal readonly VisibilityPlanning Planning;
        private readonly Dictionary<ModelItem, int> _indices = new Dictionary<ModelItem, int>();
        private readonly List<int> _childIndices = new List<int>();

        public VisibilityModel(Document document, Action checkpoint = null, ISet<int> sources = null)
        {
            Document = document;
            var geometry = new List<bool>();
            var pending = new Stack<(ModelItem item, int parent, int childIndex)>();
            for (var model = 0; model < document.Models.Count; model++)
            {
                if (sources != null && !sources.Contains(model))
                {
                    Roots.Add(-1);
                    continue;
                }
                Roots.Add(Items.Count);
                pending.Push((document.Models[model].RootItem, -1, model));
                while (pending.Count != 0)
                {
                    checkpoint?.Invoke();
                    var (item, parent, childIndex) = pending.Pop();
                    var index = Items.Count;
                    Items.Add(item);
                    Parents.Add(parent);
                    Sources.Add(model);
                    _childIndices.Add(childIndex);
                    _indices.Add(item, index);
                    geometry.Add(item.HasGeometry);
                    var children = item.Children.ToArray();
                    for (var i = children.Length - 1; i >= 0; i--)
                        pending.Push((children[i], index, i));
                }
            }
            Planning = new VisibilityPlanning(Parents.ToArray(), geometry.ToArray());
        }

        public int Index(ModelItem item)
        {
            if (item == null) return -1;
            if (_indices.TryGetValue(item, out var index)) return index;
            try
            {
                var live = LiveModelTargets.Reattach(Document, item);
                return live != null && _indices.TryGetValue(live, out index) ? index : -1;
            }
            catch (InvalidOperationException) { return -1; }
            catch (ArgumentException) { return -1; }
        }

        public string Path(int index)
        {
            var parts = new Stack<int>();
            for (var i = index; i >= 0; i = Parents[i]) parts.Push(_childIndices[i]);
            return string.Join("/", parts.Select(i => i.ToString(System.Globalization.CultureInfo.InvariantCulture)));
        }

        public bool[] Hidden() => Items.Select(item => LiveModelTargets.Hidden(Document, item)).ToArray();

        public bool[] Required() => Items.Select(item => Document.Models.IsRequired(new[] { item })).ToArray();

        private bool SameSelection(ModelItemCollection expected) =>
            expected.Select(Index).OrderBy(i => i).SequenceEqual(
                Document.CurrentSelection.SelectedItems.Select(Index).OrderBy(i => i));

        public void RestoreSelection(ModelItemCollection expected)
        {
            if (SameSelection(expected)) return;
            Document.CurrentSelection.CopyFrom(expected);
            if (!SameSelection(expected))
                throw new InvalidOperationException("Navisworks could not preserve the original selection.");
        }

        public void CheckInstances(bool[] before, bool[] after)
        {
            var checkedIndices = new HashSet<int>();
            for (var i = 0; i < before.Length; i++)
            {
                if (before[i] == after[i] || !checkedIndices.Add(i)) continue;
                foreach (var occurrence in Items[i].Instances)
                {
                    var other = Index(occurrence);
                    if (other < 0 || after[other] != after[i])
                        throw new SectionException("visibility_instance_conflict",
                            "Navisworks couples the hidden flags of these occurrences. Select an independent parent branch.",
                            new Dictionary<string, object>
                            {
                                ["path_id"] = Path(i),
                                ["conflicting_path_id"] = other < 0 ? null : Path(other)
                            });
                    checkedIndices.Add(other);
                }
            }
        }

        public void WriteFlags(bool[] before, bool[] after, bool required = false)
        {
            using var set = new ModelItemCollection();
            using var clear = new ModelItemCollection();
            for (var i = 0; i < before.Length; i++)
            {
                if (before[i] == after[i]) continue;
                (after[i] ? set : clear).Add(Items[i]);
            }
            // Mask siblings before opening an ancestor.
            if (required)
            {
                if (set.Count != 0) Document.Models.SetRequired(set, true);
                if (clear.Count != 0) Document.Models.SetRequired(clear, false);
            }
            else
            {
                if (set.Count != 0) Document.Models.SetHidden(set, true);
                if (clear.Count != 0) Document.Models.SetHidden(clear, false);
            }
        }
    }
}
