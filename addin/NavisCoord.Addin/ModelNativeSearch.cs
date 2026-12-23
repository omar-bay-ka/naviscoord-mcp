using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class ModelNativeSearch
    {
        internal static HashSet<int> Find(VisibilityModel model, IEnumerable<int> sources, SearchCondition condition, Action checkpoint)
        {
            var roots = sources.OrderBy(index => index).Select(index => model.Items[model.Roots[index]]).ToArray();
            var result = new HashSet<int>();
            if (roots.Length == 0) return result;
            using (var search = new Search { PruneBelowMatch = false })
            {
                search.Selection.CopyFrom(roots);
                search.SearchConditions.Add(condition);
                IEnumerable<ModelItem> matches = checkpoint == null
                    ? search.FindAll(model.Document, false)
                    : search.FindIncremental(model.Document, false);
                foreach (var item in matches)
                {
                    checkpoint?.Invoke();
                    var index = model.Index(item);
                    if (index < 0) throw new SectionException("unresolved_items", "A target item is detached from the active document.");
                    result.Add(index);
                }
                checkpoint?.Invoke();
            }
            return result;
        }

        internal static void Bind(VisibilityModel model, int[] sources, ModelProperties.Binding binding, Action checkpoint)
        {
            if (binding.Name) return;
            using (var condition = binding.Display
                ? SearchCondition.HasPropertyByDisplayName(binding.Category, binding.Property)
                : SearchCondition.HasPropertyByName(binding.Category, binding.Property))
            {
                foreach (var index in Find(model, sources, condition, checkpoint))
                {
                    checkpoint();
                    ModelProperties.Read(model.Document, model.Items[index], binding, localOnly: true);
                    if (binding.Observed.Count > 1 || !binding.Display && binding.Observed.Count > 0) break;
                }
            }
            binding.Validate();
        }
    }
}
