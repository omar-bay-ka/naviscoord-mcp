using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class ModelNativeSearch
    {
        internal static HashSet<int> Find(VisibilityModel model, IEnumerable<int> sources, SearchCondition condition, Action checkpoint)
            => new HashSet<int>(FindIndices(model, sources, condition, checkpoint));

        private static IEnumerable<int> FindIndices(VisibilityModel model, IEnumerable<int> sources,
            SearchCondition condition, Action checkpoint)
        {
            var roots = sources.OrderBy(index => index).Select(index => model.Items[model.Roots[index]]).ToArray();
            if (roots.Length == 0) yield break;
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
                    yield return index;
                }
                checkpoint?.Invoke();
            }
        }

        internal static void Bind(VisibilityModel model, int[] sources, ModelProperties.Binding binding, Action checkpoint)
        {
            if (binding.Name) return;
            Observe(model, sources, binding, checkpoint);
            binding.Validate();
        }

        internal static void BindWithFallback(VisibilityModel model, int[] sources, ModelProperties.Binding binding, Action checkpoint)
        {
            Observe(model, sources, binding, checkpoint);
            if (binding.Observed.Count == 0 && ResolveDisplayBinding(model, sources, binding.Category, binding.Property,
                checkpoint, out var category, out var property))
            {
                binding.Category = category;
                binding.Property = property;
                binding.Observed.Add((category, property));
            }
            binding.Validate();
        }

        internal static bool ResolveDisplayBinding(VisibilityModel model, int[] sources, string category, string property,
            Action checkpoint, out string internalCategory, out string internalProperty)
        {
            var binding = new ModelProperties.Binding(category, property, display: true);
            Observe(model, sources, binding, checkpoint);
            internalCategory = category;
            internalProperty = property;
            if (binding.Observed.Count == 0) return false;
            binding.Validate();
            (internalCategory, internalProperty) = binding.Observed.Single();
            return true;
        }

        private static void Observe(VisibilityModel model, int[] sources, ModelProperties.Binding binding, Action checkpoint)
        {
            using (var condition = NativeSetSearch.Property(binding.Category, binding.Property, binding.Display))
            {
                foreach (var index in FindIndices(model, sources, condition, checkpoint))
                {
                    ModelProperties.Read(model.Document, model.Items[index], binding, localOnly: true);
                    if (binding.Observed.Count > 1 || !binding.Display && binding.Observed.Count > 0) break;
                }
            }
        }
    }
}
