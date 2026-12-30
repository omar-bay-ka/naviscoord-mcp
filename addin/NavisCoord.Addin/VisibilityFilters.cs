using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static partial class VisibilityTargets
    {
        internal static Result Filter(VisibilityModel model, SectionArguments filter, Action checkpoint = null)
        {
            filter.Keys("any_of");
            var result = new Result();
            var groups = new List<object>();
            foreach (var rawGroup in filter.Array("any_of", 1, 12))
            {
                checkpoint?.Invoke();
                var group = SectionArguments.Object(rawGroup, "any_of");
                group.Keys("all_of");
                var criteria = group.Array("all_of", 1, 12)
                    .Select(raw => SectionArguments.Object(raw, "all_of")).ToArray();
                var sources = new HashSet<int>(Enumerable.Range(0, model.Roots.Count));
                foreach (var clause in criteria.Where(c => c.Text("field") == "source_model"))
                {
                    clause.Keys("field", "model_indices", "source_names");
                    sources.IntersectWith(ResolveSources(model, clause));
                }

                var matches = model.Sources.Select(sources.Contains).ToArray();
                var details = new List<object>();
                foreach (var clause in criteria.Where(c => c.Text("field") != "source_model"))
                    details.Add(ApplyProperty(model, sources, matches, clause, checkpoint));
                for (var i = 0; i < matches.Length; i++)
                    if (matches[i]) result.Items.Add(i);
                groups.Add(new Dictionary<string, object>
                {
                    ["source_count"] = sources.Count,
                    ["sources"] = sources.OrderBy(i => i).Take(128).Select(i => new Dictionary<string, object>
                    {
                        ["model_index"] = i, ["source_name"] = SourceName(model, i)
                    }).ToArray(),
                    ["properties"] = details,
                    ["matched_count"] = matches.Count(x => x)
                });
            }
            result.Details["resolved_criteria"] = groups;
            return result;
        }

        internal static string SourceName(VisibilityModel model, int index) => SourceName(model.Document, index);

        private static string SourceName(Autodesk.Navisworks.Api.Document doc, int index)
        {
            var source = doc.Models[index];
            return ModelNames.Decode(Path.GetFileName(string.IsNullOrWhiteSpace(source.SourceFileName)
                ? source.FileName ?? "" : source.SourceFileName));
        }

        internal static IEnumerable<int> ResolveSources(VisibilityModel model, SectionArguments criterion) =>
            ResolveSources(model.Document, criterion);

        internal static IEnumerable<int> ResolveSources(Autodesk.Navisworks.Api.Document doc, SectionArguments criterion)
        {
            if (criterion.Has("model_indices") == criterion.Has("source_names"))
                throw SectionArguments.Invalid("source_model", "either model_indices or source_names");
            if (criterion.Has("model_indices"))
                return criterion.Array("model_indices", 1, 1024)
                    .Select(raw => SectionArguments.Integer(raw, "model_indices", 0, doc.Models.Count - 1)).ToArray();

            return Strings(criterion, "source_names", 1, 1024).Select(name =>
            {
                var matches = Enumerable.Range(0, doc.Models.Count).Where(i => Same(SourceName(doc, i), name)).ToArray();
                if (matches.Length != 1)
                    throw new SectionException(matches.Length == 0 ? "source_not_found" : "ambiguous_source_model",
                        $"Source name '{name}' must identify one loaded model.",
                        new Dictionary<string, object> { ["candidate_model_indices"] = matches.Take(64).ToArray() });
                return matches[0];
            }).ToArray();
        }

        private static Dictionary<string, object> ApplyProperty(VisibilityModel model, HashSet<int> sources,
            bool[] matches, SectionArguments clause, Action checkpoint)
        {
            clause.Keys("field", "category_name", "property_name", "name_mode", "op", "value", "value_type", "scope");
            var field = clause.Choice("field", "", "discipline", "category", "system", "level", "property");
            if (!clause.Has("category_name") || !clause.Has("property_name"))
                throw new SectionException("visibility_property_unbound",
                    $"Bind '{field}' explicitly to a property from navis_discover's property_catalog.");
            var category = clause.Text("category_name");
            var name = clause.Text("property_name");
            var nameMode = clause.Choice("name_mode", "auto", "auto", "internal", "display");
            var operation = clause.Choice("op", "", "exists", "equals", "contains");
            var inherited = clause.Choice("scope", "item", "item", "item_or_ancestor") == "item_or_ancestor";
            if (clause.Has("value") == (operation == "exists") || clause.Has("value_type") && operation != "equals")
                throw SectionArguments.Invalid("property criterion", "a value for equals/contains and a value_type only for equals");
            var type = operation == "equals" ? EqualityType(clause) : null;

            var present = new HashSet<int>();
            if (nameMode != "display")
            {
                using (var condition = SearchCondition.HasPropertyByName(category, name))
                    present = Find(model, sources, condition, checkpoint);
            }
            if (present.Count == 0 && sources.Count > 0 && nameMode != "internal" &&
                ModelNativeSearch.ResolveDisplayBinding(model, sources.ToArray(), category, name, checkpoint,
                    out var resolvedCategory, out var resolvedName))
            {
                category = resolvedCategory;
                name = resolvedName;
                using (var condition = SearchCondition.HasPropertyByName(category, name))
                    present = Find(model, sources, condition, checkpoint);
            }

            using (var existence = SearchCondition.HasPropertyByName(category, name))
            {
                if (sources.Count > 0 && present.Count == 0)
                    throw new SectionException("visibility_property_missing",
                        $"Property '{category}/{name}' was not found in the selected sources.",
                        new Dictionary<string, object>
                        {
                            ["category_name"] = category, ["property_name"] = name,
                            ["model_indices"] = sources.OrderBy(i => i).Take(64).ToArray()
                        });
                HashSet<int> hits;
                switch (operation)
                {
                    case "exists":
                        hits = present;
                        break;
                    case "contains":
                        using (var condition = existence.DisplayStringContains(clause.Text("value")))
                            hits = Find(model, sources, condition, checkpoint);
                        break;
                    default:
                        using (var value = EqualityValue(clause.Raw("value"), type))
                        using (var condition = existence.EqualValue(value))
                            hits = Find(model, sources, condition, checkpoint);
                        break;
                }

                var evidence = new bool[matches.Length];
                var found = new bool[matches.Length];
                var missingCount = 0;
                var matchedCount = 0;
                for (var i = 0; i < matches.Length; i++)
                {
                    if (!sources.Contains(model.Sources[i])) continue;
                    var inherit = inherited && model.Parents[i] >= 0;
                    evidence[i] = present.Contains(i) || inherit && evidence[model.Parents[i]];
                    found[i] = hits.Contains(i) || inherit && found[model.Parents[i]];
                    if (!evidence[i]) missingCount++;
                    if (found[i]) matchedCount++;
                    matches[i] &= found[i];
                }
                return new Dictionary<string, object>
                {
                    ["field"] = field, ["category_name"] = category, ["property_name"] = name, ["op"] = operation,
                    ["value"] = clause.Raw("value"), ["value_type"] = type,
                    ["scope"] = inherited ? "item_or_ancestor" : "item",
                    ["matched_count"] = matchedCount, ["missing_property_count"] = missingCount
                };
            }
        }

        private static HashSet<int> Find(VisibilityModel model, HashSet<int> sources, SearchCondition condition, Action checkpoint)
            => ModelNativeSearch.Find(model, sources, condition, checkpoint);

        private static string EqualityType(SectionArguments criterion)
        {
            var raw = criterion.Raw("value");
            var fallback = raw is bool ? "Boolean" : raw is string ? "DisplayString" : "Double";
            return criterion.Choice("value_type", fallback, "DisplayString", "IdentifierString", "Int32", "Nat32",
                "Double", "Boolean", "DateTime", "DoubleLength", "DoubleArea", "DoubleVolume", "DoubleAngle");
        }

        private static VariantData EqualityValue(object value, string type)
        {
            switch (type)
            {
                case "DisplayString": return VariantData.FromDisplayString(SectionArguments.String(value, "value"));
                case "IdentifierString": return VariantData.FromIdentifierString(SectionArguments.String(value, "value"));
                case "Int32": return VariantData.FromInt32(SectionArguments.Integer(value, "value", int.MinValue, int.MaxValue));
                case "Nat32":
                    var n = SectionArguments.Numeric(value, "value");
                    if (n < 0 || n > uint.MaxValue || Math.Truncate(n) != n)
                        throw SectionArguments.Invalid("value", "an unsigned 32-bit integer");
                    return VariantData.FromNat32((uint)n);
                case "Boolean":
                    if (value is bool flag) return VariantData.FromBoolean(flag);
                    throw SectionArguments.Invalid("value", "a Boolean");
                case "DateTime":
                    if (DateTime.TryParse(SectionArguments.String(value, "value"), CultureInfo.InvariantCulture,
                        DateTimeStyles.RoundtripKind, out var date)) return VariantData.FromDateTime(date);
                    throw SectionArguments.Invalid("value", "an ISO 8601 date and time");
                case "DoubleLength": return VariantData.FromDoubleLength(SectionArguments.Numeric(value, "value"));
                case "DoubleArea": return VariantData.FromDoubleArea(SectionArguments.Numeric(value, "value"));
                case "DoubleVolume": return VariantData.FromDoubleVolume(SectionArguments.Numeric(value, "value"));
                case "DoubleAngle": return VariantData.FromDoubleAngle(SectionArguments.Numeric(value, "value"));
                default: return VariantData.FromDouble(SectionArguments.Numeric(value, "value"));
            }
        }
    }
}
