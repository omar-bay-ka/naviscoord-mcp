using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class NativeSetSearch
    {
        internal static SearchCondition Property(string category, string property, bool display) => display
            ? SearchCondition.HasPropertyByDisplayName(category, property)
            : SearchCondition.HasPropertyByName(category, property);

        internal static Search Build(SpatialService.QueryContext context, SectionArguments definition)
        {
            definition.Keys("kind", "where", "scope", "location", "prune_below_match", "case_sensitive");
            var scope = definition.Has("scope") ? definition.Object("scope") : new SectionArguments(new Dictionary<string, object>());
            scope.Keys("kind", "model_indices", "source_names");
            var mode = scope.Choice("kind", "all_models", "all_models", "sources");
            if (mode == "all_models" && (scope.Has("model_indices") || scope.Has("source_names")) ||
                mode == "sources" && scope.Has("model_indices") == scope.Has("source_names"))
                throw SectionArguments.Invalid("scope", "all models or exactly one source selector");
            var roots = mode == "all_models" ? Enumerable.Range(0, context.Document.Models.Count).ToArray() :
                VisibilityTargets.ResolveSources(context.Document, scope).ToArray();
            var search = new Search();
            try
            {
                if (mode == "all_models") search.Selection.SelectAll();
                else search.Selection.CopyFrom(roots.Select(i => context.Document.Models[i].RootItem));
                switch (definition.Choice("location", "self_and_descendants", "self", "descendants", "self_and_descendants"))
                {
                    case "self": search.Locations = SearchLocations.Self; break;
                    case "descendants": search.Locations = SearchLocations.Descendants; break;
                    default: search.Locations = SearchLocations.DescendantsAndSelf; break;
                }
                search.PruneBelowMatch = definition.Boolean("prune_below_match", false);
                var sensitive = definition.Boolean("case_sensitive", true);
                var where = definition.Object("where");
                where.Keys("any_of");
                VisibilityModel model = null;
                foreach (var raw in where.Array("any_of", 1, 12))
                {
                    var group = SectionArguments.Object(raw, "any_of");
                    group.Keys("all_of");
                    var conditions = new List<SearchCondition>();
                    var native = new List<IDisposable>();
                    try
                    {
                        foreach (var condition in group.Array("all_of", 1, 12))
                        {
                            context.Check();
                            var args = SectionArguments.Object(condition, "condition");
                            args.Keys("binding", "op", "value", "value_type", "values", "unit");
                            var binding = new ModelProperties.Binding(args.Object("binding"));
                            if (binding.Name || binding.Inherit || args.Has("unit") || args.Has("values") || args.Object("binding").Has("source_unit"))
                                throw Unsupported(args.Text("op"), "Only unconverted, item-local native properties are supported.");
                            if (binding.Display && roots.Length > 0)
                            {
                                model = model ?? ModelQueryService.CreateModel(context.Document, context.Check, roots.ToHashSet());
                                ModelNativeSearch.Bind(model, roots, binding, context.Check);
                            }
                            conditions.Add(Compile(args, binding, sensitive, native));
                        }
                        search.SearchConditions.AddGroup(conditions);
                    }
                    finally
                    {
                        // Chained conditions can retain handles owned by the base condition or operand.
                        for (var i = native.Count - 1; i >= 0; i--) native[i].Dispose();
                    }
                }
                return search;
            }
            catch
            {
                search.Dispose();
                throw;
            }
        }

        private static SearchCondition Compile(SectionArguments args, ModelProperties.Binding binding, bool sensitive, List<IDisposable> native)
        {
            var op = args.Text("op");
            var property = Property(binding.Category, binding.Property, binding.Display);
            native.Add(property);
            if (op == "exists")
            {
                if (args.Has("value") || args.Has("value_type")) throw Unsupported(op, "Presence takes no operand.");
                return property;
            }
            if (!args.Has("value") || !args.Has("value_type")) throw Unsupported(op, "Supply a typed native value.");
            var type = args.Text("value_type");
            if (!sensitive && type == "identifier_string") throw Unsupported(op, "Identifier strings use native case-sensitive matching.");
            var value = Operand(args, type);
            native.Add(value);
            SearchCondition condition;
            switch (op)
            {
                case "equals": condition = property.EqualValue(value); break;
                case "contains":
                case "wildcard":
                    if (type != "display_string") throw Unsupported(op, "Native text matching requires a display string.");
                    condition = op == "contains" ? property.DisplayStringContains(value.ToDisplayString())
                        : property.DisplayStringWildcard(value.ToDisplayString());
                    break;
                case "greater_than":
                case "greater_than_or_equal":
                case "less_than":
                case "less_than_or_equal":
                    if (type != "int32" && type != "double") throw Unsupported(op, "Native ordering requires int32 or double.");
                    var comparison = op == "greater_than" ? SearchConditionComparison.NumericGreaterThan :
                        op == "greater_than_or_equal" ? SearchConditionComparison.NumericGreaterThanOrEqual :
                        op == "less_than" ? SearchConditionComparison.NumericLessThan : SearchConditionComparison.NumericLessThanOrEqual;
                    condition = property.CompareWith(comparison, value);
                    break;
                default: throw Unsupported(op, "The operator has no enabled native translation.");
            }
            if (!ReferenceEquals(condition, property)) native.Add(condition);
            if (sensitive || type != "display_string") return condition;
            var insensitive = condition.IgnoreStringValueCase();
            if (!ReferenceEquals(insensitive, condition)) native.Add(insensitive);
            return insensitive;
        }

        private static VariantData Operand(SectionArguments args, string type)
        {
            switch (type)
            {
                case "display_string":
                case "identifier_string":
                    if (!(args.Raw("value") is string text) || text.Length > 512)
                        throw SectionArguments.Invalid("value", "a string of up to 512 characters");
                    return type == "display_string" ? VariantData.FromDisplayString(text) : VariantData.FromIdentifierString(text);
                case "boolean": return VariantData.FromBoolean(args.Boolean("value"));
                case "int32": return VariantData.FromInt32(args.Int("value", int.MinValue, int.MaxValue));
                case "double": return VariantData.FromDouble(args.Number("value"));
                default: throw Unsupported(args.Text("op"), "Unsupported native value type: " + type);
            }
        }

        internal static Dictionary<string, object> Describe(Search search, SpatialService.QueryContext context)
        {
            var groups = new List<List<Dictionary<string, object>>>();
            var fidelity = true;
            foreach (var condition in search.SearchConditions)
            {
                context.Check();
                if (groups.Count == 0 || condition.Options.HasFlag(SearchConditionOptions.StartGroup))
                    groups.Add(new List<Dictionary<string, object>>());
                var raw = condition.Value;
                var value = ModelProperties.Decode(raw);
                fidelity &= !value.Unverifiable;
                groups.Last().Add(new Dictionary<string, object> {
                    ["category"] = Name(condition.CategoryCombinedName), ["property"] = Name(condition.PropertyCombinedName),
                    ["comparison"] = condition.Comparison.ToString(), ["options"] = condition.Options.ToString(),
                    ["value"] = new Dictionary<string, object> { ["type"] = raw?.DataType.ToString(), ["value"] = value.Data }
                });
            }
            var selection = search.Selection;
            string scope;
            object paths = null;
            using (var all = new Selection())
            {
                all.SelectAll();
                if (Selection.ValueEquals(selection, all)) scope = "all_models";
                else if (selection.HasSelectionSources)
                {
                    scope = "selection_sources";
                    paths = selection.SelectionSources.Select(source =>
                        context.Document.SelectionSets.ResolveSelectionSource(source)?.Guid.ToString()).ToArray();
                    fidelity &= !((string[])paths).Any(id => id == null);
                }
                else if (selection.HasExplicitSelection)
                {
                    scope = "paths";
                    paths = selection.ExplicitSelection.Select(context.Path).Take(10001).ToArray();
                    if (((string[])paths).Length > 10000)
                    {
                        fidelity = false;
                        paths = ((string[])paths).Take(10000).ToArray();
                    }
                }
                else scope = "empty";
            }
            return new Dictionary<string, object> { ["scope"] = new Dictionary<string, object> { ["kind"] = scope, ["references"] = paths },
                ["location"] = search.Locations.ToString(), ["prune_below_match"] = search.PruneBelowMatch,
                ["groups"] = groups, ["complete_definition"] = fidelity };
        }

        private static object Name(NamedConstant value) => value == null ? null : new Dictionary<string, object>
            { ["name"] = value.Name, ["display_name"] = value.DisplayName, ["base_name"] = value.BaseName };

        private static SectionException Unsupported(string op, string detail) => new SectionException("unsupported_native_search",
            op + ": " + detail);
    }
}

