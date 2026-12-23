using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class InterrogationProperties
    {
        internal sealed class Column
        {
            public string Key;
            public ModelProperties.Binding Binding;
            public bool Dimensionless;
            public Dictionary<int, ModelProperties.Binding> ModelBindings;

            public Column ForPath(string path) => ModelBindings != null &&
                ModelBindings.TryGetValue(NavisContext.ModelIndexFromPath(path), out var binding)
                ? new Column { Key = Key, Binding = binding, Dimensionless = Dimensionless } : this;
        }

        internal sealed class Observation
        {
            public string Category, CategoryDisplay, Property, PropertyDisplay, Path, NativeType, Type, Text, Status;
            public object Raw;
            public bool Truncated;
            public int Depth;
            public (string Category, string Property) Key => (Category, Property);

            public Dictionary<string, object> Definition() => new Dictionary<string, object>
            {
                ["category_name"] = Category, ["category_display_name"] = CategoryDisplay,
                ["property_name"] = Property, ["property_display_name"] = PropertyDisplay
            };

            public Dictionary<string, object> Describe(Column column = null)
            {
                var row = Definition();
                row["origin"] = Depth == 0 ? "direct" : "ancestor";
                row["source_path_id"] = Path;
                row["ancestor_depth"] = Depth;
                row["provenance"] = Category == PropertyCategoryNames.Item ? "navisworks_item_metadata" :
                    Category == PropertyCategoryNames.RevitElementId || Category == PropertyCategoryNames.AutoCadEntityHandle
                        ? "imported_source_identity" : "provider_unknown";
                row["status"] = Status;
                row["native_type"] = NativeType;
                row["value_type"] = Type;
                row["raw_value"] = Raw;
                row["display_value"] = Text;
                if (Truncated) row["truncated"] = true;
                var declared = column?.Binding.SourceUnit ?? (Type == "angle" ? "rad" : null);
                var dimension = ModelPredicate.MeasurementDimension(Type);
                var numeric = ToNumber(Raw);
                var unitStatus = dimension != 0 || Type == "point2d" || Type == "point3d" ||
                    Type == "number" || Type == "integer" ? "unknown" : "not_applicable";
                if (!Truncated && Status == "available")
                {
                    if (ModelPredicate.UnitScale(declared, out var definedDimension, out var factor))
                    {
                        var sourceUnit = declared;
                        var normalized = dimension == definedDimension || dimension == 0 &&
                            (Type == "number" || Type == "integer") ? numeric * factor :
                            Type == "text" && ModelPredicate.TryMeasurementText(Raw as string, definedDimension, out sourceUnit, out var converted)
                                ? (double?)converted : null;
                        if (normalized.HasValue && SectionVector.Finite(normalized.Value))
                        {
                            row["unit"] = sourceUnit;
                            row["unit_evidence"] = Type == "text" ? "explicit_unit_in_text" :
                                column?.Binding.SourceUnit != null ? "caller_binding" : "native_radians";
                            row["normalized_value"] = normalized.Value;
                            row["normalized_unit"] = ModelPredicate.NormalizedUnit(definedDimension);
                            unitStatus = "known";
                        }
                    }
                    else if (column?.Dimensionless == true && (Type == "number" || Type == "integer") && numeric.HasValue)
                    {
                        row["normalized_value"] = numeric.Value;
                        row["normalized_unit"] = "1";
                        row["unit_evidence"] = "caller_binding";
                        unitStatus = "unitless";
                    }
                }
                row["unit_status"] = unitStatus;
                return row;
            }
        }

        internal sealed class Item
        {
            public string Path;
            public Dictionary<string, object> Metadata;
            public readonly List<Observation> Observations = new List<Observation>();
            public readonly HashSet<int> UnreadableDepths = new HashSet<int>();
        }

        private readonly string _ancestors;
        private readonly int _depth;
        private readonly bool _internal;
        private readonly HashSet<string> _categories;
        private readonly Column[] _columns;

        internal InterrogationProperties(SectionArguments options, Column[] columns)
        {
            _ancestors = options.Choice("ancestor_mode", "direct", "direct", "nearest", "all");
            _depth = options.Int("max_ancestor_depth", 0, 32, 8);
            _internal = options.Boolean("include_internal", false);
            _columns = columns;
            _categories = options.Has("categories")
                ? new HashSet<string>(VisibilityTargets.Strings(options, "categories", 1, 32), StringComparer.Ordinal) : null;
        }

        internal static Column[] Columns(SectionArguments request, string key, bool labeled)
        {
            if (!request.Has(key)) return Array.Empty<Column>();
            var columns = request.Array(key, 1, 32).Select((raw, index) =>
            {
                var args = SectionArguments.Object(raw, key);
                if (labeled) args.Keys("key", "binding", "dimensionless", "model_bindings");
                var binding = new ModelProperties.Binding(labeled ? args.Object("binding") : args);
                var dimensionless = labeled && args.Boolean("dimensionless", false);
                ValidateBinding(binding, key, dimensionless);
                Dictionary<int, ModelProperties.Binding> modelBindings = null;
                if (labeled && args.Has("model_bindings"))
                {
                    var rawMappings = args.Raw("model_bindings") as Dictionary<string, object>;
                    if (rawMappings == null || rawMappings.Count > 64)
                        throw SectionArguments.Invalid("model_bindings", "up to 64 exact property bindings keyed by model index");
                    modelBindings = new Dictionary<int, ModelProperties.Binding>();
                    foreach (var pair in rawMappings)
                    {
                        if (!int.TryParse(pair.Key, NumberStyles.None, CultureInfo.InvariantCulture, out var model) || model < 0 ||
                            model.ToString(CultureInfo.InvariantCulture) != pair.Key)
                            throw SectionArguments.Invalid("model_bindings", "canonical source model indices");
                        var specific = new ModelProperties.Binding(SectionArguments.Object(pair.Value, "model_bindings"));
                        if (specific.Display) throw SectionArguments.Invalid("model_bindings", "exact internal bindings for each mapped source");
                        ValidateBinding(specific, key, dimensionless);
                        modelBindings.Add(model, specific);
                    }
                }
                return new Column { Key = labeled ? args.Text("key") : index.ToString(CultureInfo.InvariantCulture),
                    Binding = binding, Dimensionless = dimensionless, ModelBindings = modelBindings };
            }).ToArray();
            if (columns.Select(column => column.Key).Distinct(StringComparer.Ordinal).Count() != columns.Length)
                throw SectionArguments.Invalid(key, "unique column keys");
            return columns;
        }

        private static void ValidateBinding(ModelProperties.Binding binding, string key, bool dimensionless)
        {
            if (binding.Name) throw SectionArguments.Invalid(key, "actual property bindings");
            if (binding.SourceUnit != null && !ModelPredicate.UnitScale(binding.SourceUnit, out _, out _))
                throw SectionArguments.Invalid("source_unit", "a supported unit");
            if (dimensionless && binding.SourceUnit != null)
                throw SectionArguments.Invalid("binding", "a source unit or dimensionless semantics");
        }

        internal Item Read(Document doc, ModelItem item, string path, Action check)
        {
            var result = new Item { Path = path };
            var columns = _columns.Select(column => column.ForPath(path)).ToArray();
            var includeParents = _ancestors != "direct" || columns.Any(column => column.Binding.Inherit);
            var depth = 0;
            for (var node = item; node != null && depth <= _depth; node = node.Parent, depth++)
            {
                if (depth != 0 && (!includeParents || _ancestors != "all" && (node.IsLayer || node.Parent == null))) break;
                check();
                try
                {
                    var categories = _internal ? node.PropertyCategories : node.GetUserFilteredPropertyCategories();
                    foreach (var category in categories)
                    {
                        check();
                        if (_categories != null && !_categories.Contains(category.Name)) continue;
                        if (columns.Length != 0 && !columns.Any(column => CategoryMatches(column.Binding, category) &&
                            (depth == 0 || _ancestors != "direct" || column.Binding.Inherit))) continue;
                        foreach (var property in category.Properties)
                        {
                            check();
                            if (columns.Length != 0 && !columns.Any(column => Matches(column.Binding, category, property) &&
                                (depth == 0 || _ancestors != "direct" || column.Binding.Inherit))) continue;
                            if (result.Observations.Count >= 1024)
                                throw new SectionException("inspection_limit", "Too many properties on one object. Request a narrower projection.");
                            var observation = new Observation
                            {
                                Category = category.Name, CategoryDisplay = category.DisplayName,
                                Property = property.Name, PropertyDisplay = property.DisplayName,
                                Path = depth == 0 ? path : InterrogationScope.Path(doc, node, check), Depth = depth
                            };
                            try { Decode(observation, property.Value); }
                            catch (Exception ex) when (AccessFailure(ex)) { observation.Status = "access_error"; }
                            result.Observations.Add(observation);
                        }
                    }
                }
                catch (Exception ex) when (AccessFailure(ex)) { result.UnreadableDepths.Add(depth); }
            }
            return result;
        }

        internal static bool AccessFailure(Exception ex) =>
            ex is InvalidOperationException || ex is NotSupportedException || ex is System.Runtime.InteropServices.ExternalException;

        private static bool CategoryMatches(ModelProperties.Binding binding, PropertyCategory category) =>
            binding.Category == (binding.Display ? category.DisplayName : category.Name);

        private static bool Matches(ModelProperties.Binding binding, PropertyCategory category, DataProperty property) =>
            CategoryMatches(binding, category) && binding.Property == (binding.Display ? property.DisplayName : property.Name);

        internal static bool Matches(Column column, Observation value) =>
            column.Binding.Category == (column.Binding.Display ? value.CategoryDisplay : value.Category) &&
            column.Binding.Property == (column.Binding.Display ? value.PropertyDisplay : value.Property);

        internal static void ValidateBindings(IEnumerable<Item> items, Column[] columns, bool exhaustive)
        {
            foreach (var column in columns.Where(c => c.Binding.Display))
            {
                var fallbackItems = items.Where(item => ReferenceEquals(column.ForPath(item.Path), column)).ToArray();
                var matches = fallbackItems.SelectMany(item => item.Observations).Where(value => Matches(column, value))
                    .GroupBy(value => value.Key).Select(group => group.First()).Take(33).ToArray();
                if (matches.Length > 1)
                    throw new SectionException("ambiguous_property", "A display selector matches multiple property definitions.",
                        new Dictionary<string, object> { ["column"] = column.Key, ["candidates"] = matches.Take(32).Select(value => value.Definition()).ToArray(),
                            ["candidates_truncated"] = matches.Length > 32 });
                if (matches.Length == 0 && exhaustive && fallbackItems.Length != 0 && fallbackItems.All(item => item.UnreadableDepths.Count == 0))
                    throw new SectionException("property_unbound", "A display selector did not match any observed property.",
                        new Dictionary<string, object> { ["column"] = column.Key });
            }
        }

        internal static Dictionary<string, object> Cell(Item item, Column column, string mode)
        {
            column = column.ForPath(item.Path);
            var ancestors = mode != "direct" || column.Binding.Inherit;
            var observations = item.Observations.Where(value => Matches(column, value) && (ancestors || value.Depth == 0))
                .OrderBy(value => value.Depth).ToArray();
            if (observations.Length == 0)
                return Status(item.UnreadableDepths.Any(depth => depth == 0 || ancestors) ? "access_error" : "missing");
            if (item.UnreadableDepths.Any(depth => depth <= observations[0].Depth))
                return Status("access_error");
            if (mode != "all") observations = observations.TakeWhile(value => value.Depth == observations[0].Depth).ToArray();
            if (observations.Length == 1) return observations[0].Describe(column);
            return new Dictionary<string, object> { ["status"] = "multiple_values",
                ["values"] = observations.Select(value => value.Describe(column)).ToArray(),
                ["unreadable_ancestor"] = mode == "all" && item.UnreadableDepths.Count != 0 };
        }

        internal static Dictionary<string, object> Status(string status) => new Dictionary<string, object> { ["status"] = status };

        internal static void Decode(Observation result, VariantData data)
        {
            result.NativeType = data?.DataType.ToString();
            var value = ModelProperties.Decode(data);
            result.Type = value.Type;
            result.Raw = data?.IsNat32 == true ? (object)(long)data.ToNat32() : value.Data;
            result.Status = value.Type == "undefined" ? "null_value" : value.Unverifiable ? "unsupported_type" : "available";
            if (data?.IsNamedConstant == true)
            {
                var constant = data.ToNamedConstant();
                result.Status = "available";
                result.Type = "named_constant";
                result.Raw = new Dictionary<string, object> { ["name"] = constant.Name, ["display_name"] = constant.DisplayName,
                    ["code"] = constant.Value };
            }
            if (data?.IsPoint2D == true)
            {
                var point = data.ToPoint2D();
                Point("point2d", new[] { point.X, point.Y });
            }
            if (data?.IsPoint3D == true)
            {
                var point = data.ToPoint3D();
                Point("point3d", new[] { point.X, point.Y, point.Z });
            }
            if (data?.IsAnyDouble == true && result.Raw == null)
                result.Status = "invalid_value";
            if (result.Raw is string text)
            {
                result.Truncated = text.Length > 2048;
                result.Raw = TextLimits.Truncate(text, 2048);
                if (text.Length == 0) result.Status = "empty";
            }
            result.Text = result.Status == "available" || result.Status == "empty"
                ? TextLimits.Truncate(data?.ToString(), 1024) : null;

            void Point(string type, double[] coordinates)
            {
                result.Type = type;
                result.Status = coordinates.All(SectionVector.Finite) ? "available" : "invalid_value";
                result.Raw = result.Status == "available" ? coordinates : null;
            }
        }

        internal static double? ToNumber(object raw)
        {
            if (raw is double number && SectionVector.Finite(number)) return number;
            if (raw is int integer) return integer;
            if (raw is long natural && natural >= -9007199254740991L && natural <= 9007199254740991L) return natural;
            if (raw is string text && long.TryParse(text, NumberStyles.Integer, CultureInfo.InvariantCulture, out var wide) &&
                wide >= -9007199254740991L && wide <= 9007199254740991L) return wide;
            return null;
        }
    }
}
