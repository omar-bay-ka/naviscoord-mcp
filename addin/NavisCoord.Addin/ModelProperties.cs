using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class ModelProperties
    {
        internal sealed class Binding
        {
            public string Category, Property, SourceUnit;
            public bool Display, Inherit, Name, Auto;
            public readonly HashSet<(string, string)> Observed = new HashSet<(string, string)>();

            public Binding(SectionArguments args, bool autoDefault = false)
            {
                args.Keys("category_name", "property_name", "name_mode", "scope", "field", "source_unit");
                Name = args.Choice("field", "property", "property", "display_name") == "display_name";
                if (Name)
                {
                    args.Keys("field");
                    return;
                }
                Category = args.Text("category_name");
                Property = args.Text("property_name");
                SourceUnit = args.Has("source_unit") ? args.Text("source_unit") : null;
                var mode = autoDefault
                    ? args.Choice("name_mode", "auto", "internal", "display", "auto")
                    : args.Choice("name_mode", "internal", "internal", "display");
                Display = mode == "display";
                Auto = mode == "auto";
                Inherit = args.Choice("scope", "item", "item", "item_or_ancestor") == "item_or_ancestor";
            }

            internal Binding(string category, string property, bool display)
            {
                Category = category;
                Property = property;
                Display = display;
            }

            public void Validate()
            {
                if (Name || Observed.Count == 1) return;
                throw new SectionException(Observed.Count == 0 ? "property_unbound" : "ambiguous_property",
                    $"'{Category}/{Property}' must identify one live property binding.",
                    new Dictionary<string, object> { ["candidates"] = Observed.OrderBy(p => p.Item1, StringComparer.Ordinal)
                        .ThenBy(p => p.Item2, StringComparer.Ordinal).Take(32).Select(p => new Dictionary<string, object>
                        { ["category_name"] = p.Item1, ["property_name"] = p.Item2 }).ToArray() });
            }
        }

        internal sealed class Value
        {
            public string Category, Property, Type, Path, Unit;
            public object Data;
            public bool Defined => Data != null && (!(Data is string text) || !string.IsNullOrWhiteSpace(text));
            public bool Unverifiable => Type == "unverifiable";

            public Dictionary<string, object> Describe() => new Dictionary<string, object>
            {
                ["category_name"] = Category, ["property_name"] = Property, ["value_type"] = Type,
                ["value"] = Data is string s ? TextLimits.Truncate(s, 384) : Data,
                ["matched_path_id"] = Path, ["unit"] = Unit
            };
        }

        public static Value Read(Document doc, ModelItem item, Binding binding, bool localOnly = false)
        {
            if (binding.Name) return new Value { Property = "display_name", Data = item.DisplayName, Type = "text",
                Path = NavisContext.PathId(doc, item) };
            Value nearest = null;
            for (var node = item; node != null; node = node.Parent)
            {
                if (!Equals(node, item) && (node.Parent == null || node.IsLayer)) break;
                foreach (var category in node.PropertyCategories)
                {
                    if ((binding.Display ? category.DisplayName : category.Name) != binding.Category) continue;
                    foreach (var property in category.Properties)
                    {
                        if ((binding.Display ? property.DisplayName : property.Name) != binding.Property) continue;
                        binding.Observed.Add((category.Name, property.Name));
                        if (nearest != null && nearest.Path == NavisContext.PathId(doc, node) &&
                            nearest.Category == category.Name && nearest.Property == property.Name)
                        {
                            nearest.Data = null;
                            nearest.Type = "unverifiable";
                            continue;
                        }
                        if (nearest != null) continue;
                        nearest = Decode(property.Value);
                        nearest.Unit = binding.SourceUnit;
                        nearest.Category = category.Name;
                        nearest.Property = property.Name;
                        nearest.Path = NavisContext.PathId(doc, node);
                    }
                }
                if (localOnly || !binding.Inherit) break;
            }
            return nearest;
        }

        public static Value Decode(VariantData data)
        {
            if (data == null || data.IsNone) return new Value { Type = "undefined" };
            if (data.IsDisplayString) return new Value { Type = "text", Data = data.ToDisplayString() };
            if (data.IsIdentifierString) return new Value { Type = "identifier", Data = data.ToIdentifierString() };
            if (data.IsBoolean) return new Value { Type = "boolean", Data = data.ToBoolean() };
            if (data.IsDateTime) return new Value { Type = "date", Data = data.ToDateTime().ToString("o", CultureInfo.InvariantCulture) };
            if (data.IsInt32) return new Value { Type = "integer", Data = data.ToInt32() };
            if (data.IsNat32) return new Value { Type = "integer", Data = data.ToNat32().ToString(CultureInfo.InvariantCulture) };
            if (data.IsInt64) return new Value { Type = "integer", Data = data.ToInt64().ToString(CultureInfo.InvariantCulture) };
            if (data.IsNat64) return new Value { Type = "integer", Data = data.ToNat64().ToString(CultureInfo.InvariantCulture) };
            if (data.IsDouble && SectionVector.Finite(data.ToDouble())) return new Value { Type = "number", Data = data.ToDouble() };
            if (data.IsDoubleLength) return Measurement(data.ToDoubleLength(), "length");
            if (data.IsDoubleArea) return Measurement(data.ToDoubleArea(), "area");
            if (data.IsDoubleVolume) return Measurement(data.ToDoubleVolume(), "volume");
            if (data.IsDoubleAngle) return Measurement(data.ToDoubleAngle(), "angle");
            return new Value { Type = "unverifiable" };
        }

        private static Value Measurement(double magnitude, string type) => SectionVector.Finite(magnitude)
            ? new Value { Type = type, Data = magnitude }
            : new Value { Type = "unverifiable" };

        public static Dictionary<string, object> SourceIdentity(ModelItem item)
        {
            foreach (var category in item.PropertyCategories)
            {
                string kind, propertyName;
                if (category.Name == PropertyCategoryNames.RevitElementId)
                {
                    kind = "revit_element_id";
                    propertyName = DataPropertyNames.RevitElementIdValue;
                }
                else if (category.Name == PropertyCategoryNames.AutoCadEntityHandle)
                {
                    kind = "autocad_handle";
                    propertyName = DataPropertyNames.AutoCadEntityHandleValue;
                }
                else continue;
                foreach (var property in category.Properties)
                {
                    if (property.Name != propertyName) continue;
                    var value = Decode(property.Value);
                    if (value.Defined && !value.Unverifiable)
                        return new Dictionary<string, object> { ["kind"] = kind, ["value"] = value.Data,
                            ["value_type"] = value.Type,
                            ["category_name"] = category.Name, ["property_name"] = propertyName };
                }
            }
            return null;
        }

        public static Dictionary<string, object> Row(Document doc, ModelItem item, string path)
        {
            var index = NavisContext.ModelIndexFromPath(path);
            var source = doc.Models[index];
            var filename = string.IsNullOrWhiteSpace(source.SourceFileName) ? source.FileName : source.SourceFileName;
            return new Dictionary<string, object>
            {
                ["path_id"] = path, ["display_name"] = TextLimits.Truncate(item.DisplayName ?? "", 256),
                ["model_index"] = index, ["source_name"] = TextLimits.Truncate(System.IO.Path.GetFileName(filename ?? ""), 256),
                ["has_geometry"] = item.HasGeometry, ["is_composite"] = item.IsComposite,
                ["is_layer"] = item.IsLayer, ["is_source_root"] = item.Parent == null,
                ["instance_guid"] = item.InstanceGuid == Guid.Empty ? null : item.InstanceGuid.ToString(),
                ["source_identifier"] = SourceIdentity(item)
            };
        }
    }
}
