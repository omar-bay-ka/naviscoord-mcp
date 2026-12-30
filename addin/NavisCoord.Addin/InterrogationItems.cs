using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class InterrogationItems
    {
        private static readonly string[] ContextFields =
            { "discipline", "category", "building", "zone", "level", "grid", "room", "system", "assembly", "family", "type",
                "source_model", "classification", "revit_unique_id", "ifc_global_id", "revit_element_id", "autocad_handle" };
        private static readonly HashSet<string> IdentifierFields = new HashSet<string>(ContextFields.Skip(13), StringComparer.Ordinal);

        internal static Dictionary<string, object> Node(ModelItem item, string path)
        {
            return new Dictionary<string, object>
            {
                ["path_id"] = path, ["display_name"] = item.DisplayName == null ? null : TextLimits.Truncate(item.DisplayName, 256),
                ["class_name"] = item.ClassName, ["class_display_name"] = item.ClassDisplayName,
                ["has_geometry"] = item.HasGeometry, ["is_composite"] = item.IsComposite,
                ["is_layer"] = item.IsLayer, ["is_insert"] = item.IsInsert, ["is_collection"] = item.IsCollection,
                ["node_type"] = item.Parent == null ? "source_root" : item.IsComposite ? "composite" :
                    item.IsLayer ? "layer" : item.IsInsert ? "insert" : item.HasGeometry ? "geometry" :
                    item.IsCollection ? "group" : "node"
            };
        }

        internal static InterrogationProperties.Column[] Mappings(SectionArguments options)
        {
            if (!options.Has("property_mappings")) return Array.Empty<InterrogationProperties.Column>();
            var mappings = options.Object("property_mappings");
            mappings.Keys(ContextFields);
            return ContextFields.Where(mappings.Has).Select(field =>
            {
                var binding = new ModelProperties.Binding(mappings.Object(field));
                if (binding.Name || binding.Display) throw SectionArguments.Invalid("property_mappings", "exact internal property bindings");
                return new InterrogationProperties.Column { Key = field, Binding = binding };
            }).ToArray();
        }

        internal static Dictionary<string, object> Details(Document doc, ModelItem item, string path, SectionArguments options,
            InterrogationProperties.Column[] mappings, HashSet<ModelItem> selected, SectionService sections, DisciplineVocabulary vocabulary,
            string profileChecksum, Action check)
        {
            var row = Node(item, path);
            var index = NavisContext.ModelIndexFromPath(path);
            var model = doc.Models[index];
            row["source_model"] = new Dictionary<string, object>
            {
                ["model_index"] = index, ["source_name"] = InterrogationScope.SourceName(model),
                ["model_guid"] = model.Guid == Guid.Empty ? null : model.Guid.ToString(),
                ["source_guid"] = model.SourceGuid == Guid.Empty ? null : model.SourceGuid.ToString(),
                ["source_file_reference"] = options.Boolean("include_file_reference", false) ? model.SourceFileName : null
            };
            row["instance_guid"] = item.InstanceGuid == Guid.Empty ? null : item.InstanceGuid.ToString();
            row["explicitly_selected"] = selected.Contains(item);
            row["direct_hidden"] = LiveModelTargets.Hidden(doc, item);
            row["effective_hidden"] = InterrogationScope.Hidden(doc, item, check);
            row["source_identifiers"] = SourceIdentifiers(doc, item, path, mappings, check, out var identifierStatus);
            row["identifier_status"] = identifierStatus;
            try
            {
                row["property_categories"] = item.GetUserFilteredPropertyCategories().Take(65).Select(category =>
                {
                    check();
                    return new Dictionary<string, object>
                    {
                        ["category_name"] = category.Name, ["category_display_name"] = category.DisplayName
                    };
                }).ToArray();
                row["property_categories_truncated"] = ((Array)row["property_categories"]).Length > 64;
            }
            catch (Exception ex) when (InterrogationProperties.AccessFailure(ex))
            { row["property_category_status"] = "access_error"; }

            var context = new Dictionary<string, object>();
            var requested = options.Has("context_fields")
                ? VisibilityTargets.Strings(options, "context_fields", 1, 16) : ContextFields.Take(13).ToArray();
            if (requested.Any(field => !ContextFields.Contains(field, StringComparer.Ordinal)))
                throw SectionArguments.Invalid("context_fields", "recognized engineering fields");
            var include = options.Boolean("include_context", false);
            var wanted = mappings.Where(column => !IdentifierFields.Contains(column.Key) &&
                (include && requested.Contains(column.Key) || new[] { "category", "family", "type", "discipline", "classification" }.Contains(column.Key))).ToArray();
            if (wanted.Length != 0)
            {
                var values = new InterrogationProperties(Empty, wanted).Read(doc, item, path, check);
                foreach (var column in wanted)
                {
                    var cell = InterrogationProperties.Cell(values, column, "direct");
                    if (include && requested.Contains(column.Key)) context[column.Key] = cell;
                    if (new[] { "category", "family", "type", "discipline", "classification" }.Contains(column.Key)) row[column.Key] = cell;
                }
            }
            foreach (var field in new[] { "category", "family", "type", "discipline", "classification" })
                if (!row.ContainsKey(field)) row[field] = InterrogationProperties.Status("unknown");
            if (vocabulary != null && Json.Str((Dictionary<string, object>)row["discipline"], "status") == "unknown")
            {
                var token = vocabulary.TokenIn(InterrogationScope.SourceName(model));
                if (token != DisciplineVocabulary.Unknown)
                    row["discipline"] = new Dictionary<string, object>
                    {
                        ["status"] = "available", ["raw_value"] = vocabulary.Canonical(token), ["source_token"] = token,
                        ["origin"] = "project_profile_source_token", ["model_index"] = index, ["profile_checksum"] = profileChecksum
                    };
            }
            if (!include) return row;
            foreach (var field in requested.Where(field => !context.ContainsKey(field)))
                context[field] = row.TryGetValue(field, out var value) ? value : InterrogationProperties.Status("unknown");
            if (requested.Contains("assembly") && Json.Str((Dictionary<string, object>)context["assembly"], "status") == "unknown")
            {
                var parent = InterrogationScope.Ancestors(item, false, check).FirstOrDefault(node => node.IsComposite);
                if (parent != null) context["assembly"] = new Dictionary<string, object>
                {
                    ["status"] = "available", ["origin"] = "composite_ancestor",
                    ["source_path_id"] = InterrogationScope.Path(doc, parent, check), ["display_name"] = parent.DisplayName
                };
            }
            if (options.Boolean("include_spatial_inference", false))
            {
                var box = ReadBounds(doc, item, true, out var status);
                context["spatial_inference"] = box == null ? InterrogationProperties.Status(status) :
                    sections.ItemGridContext(doc, box, options.Has("grid_system_id") ? options.Text("grid_system_id") : null);
                if (context.TryGetValue("level", out var declaredValue) && declaredValue is Dictionary<string, object> declared &&
                    declared.TryGetValue("raw_value", out var raw) && raw is string name &&
                    context["spatial_inference"] is Dictionary<string, object> inferred &&
                    inferred.TryGetValue("level_candidates", out var bands) && bands is Dictionary<string, object>[] candidates)
                    context["declared_level_name_matches_inferred_candidates"] = candidates.Length == 0 ? (bool?)null :
                        candidates.Any(candidate => Json.Str(candidate, "name") == name);
            }
            row["engineering_context"] = context;
            return row;
        }

        internal static Dictionary<string, object>[] SourceIdentifiers(Document doc, ModelItem item, string path,
            InterrogationProperties.Column[] mappings, Action check, out string status)
        {
            var index = NavisContext.ModelIndexFromPath(path);
            var bindings = new[]
            {
                Identity("revit_element_id", PropertyCategoryNames.RevitElementId, DataPropertyNames.RevitElementIdValue),
                Identity("autocad_handle", PropertyCategoryNames.AutoCadEntityHandle, DataPropertyNames.AutoCadEntityHandleValue)
            }.Concat(mappings.Where(column => IdentifierFields.Contains(column.Key))).ToArray();
            var ids = new InterrogationProperties(new SectionArguments(new Dictionary<string, object> { ["include_internal"] = true }),
                bindings).Read(doc, item, path, check);
            status = ids.UnreadableDepths.Count == 0 ? "checked" : "access_error";
            return bindings.SelectMany(binding => ids.Observations
                .Where(value => value.Status == "available" && InterrogationProperties.Matches(binding, value))
                .Select(value => new Dictionary<string, object>
                {
                    ["kind"] = binding.Key, ["value"] = value.Raw, ["value_type"] = value.Type,
                    ["definition"] = value.Definition(), ["source_path_id"] = value.Path, ["model_index"] = index
                })).ToArray();
        }

        private static InterrogationProperties.Column Identity(string kind, string category, string property) =>
            new InterrogationProperties.Column
            {
                Key = kind, Binding = new ModelProperties.Binding(new SectionArguments(new Dictionary<string, object>
                    { ["category_name"] = category, ["property_name"] = property }))
            };

        private static readonly SectionArguments Empty = new SectionArguments(new Dictionary<string, object>());

        internal static SectionBounds ReadBounds(Document doc, ModelItem item, bool includeHidden, out string status)
        {
            try
            {
                var scale = UnitConversion.ScaleFactor(doc.Units, Units.Meters);
                if (!SectionVector.Finite(scale) || scale <= 0) { status = "units_unavailable"; return null; }
                var bounds = SectionService.ReadItemBounds(item, scale, !includeHidden);
                status = bounds == null ? "empty" : "available";
                return bounds;
            }
            catch (SectionException) { status = "invalid_bounds"; return null; }
            catch (Exception ex) when (InterrogationProperties.AccessFailure(ex)) { status = "access_error"; return null; }
        }

        internal static Dictionary<string, object> DescribeBounds(SectionBounds box, SectionVector? up)
        {
            var elevations = up.HasValue ? box.Corners().Select(point => up.Value.Dot(point)).ToArray() : null;
            return new Dictionary<string, object>
            {
                ["status"] = "available", ["quality"] = "approximate_axis_aligned_bounds",
                ["min"] = box.Min.Json(), ["max"] = box.Max.Json(), ["center"] = box.Center.Json(),
                ["extents"] = (box.Max - box.Min).Json(),
                ["elevation_status"] = elevations != null && elevations.All(SectionVector.Finite) ? "available" : "unavailable",
                ["elevation_range_m"] = elevations != null && elevations.All(SectionVector.Finite)
                    ? new[] { elevations.Min(), elevations.Max() } : null
            };
        }

        internal static IEnumerable<Dictionary<string, object>> Hierarchy(Document doc, ModelItem item, string path,
            SectionArguments options, Action check)
        {
            var relationships = options.Has("relationships") ? VisibilityTargets.Strings(options, "relationships", 1, 7) :
                new[] { "parent", "children" };
            var depth = options.Int("max_depth", 1, InterrogationScope.MaxDepth, 2);
            foreach (var relationship in relationships.Distinct(StringComparer.Ordinal))
            {
                switch (relationship)
                {
                    case "parent":
                        if (item.Parent != null) yield return Row(item.Parent, null, -1, relationship);
                        break;
                    case "ancestors":
                    case "full_path":
                    case "source_root":
                        var chain = InterrogationScope.Ancestors(item, true, check).Select((node, i) => (Node: node, Distance: -i)).ToArray();
                        var nodes = relationship == "ancestors" ? chain.Skip(1).Take(depth) :
                            relationship == "source_root" ? chain.Skip(chain.Length - 1) : chain.Reverse();
                        foreach (var node in nodes) yield return Row(node.Node, null, node.Distance, relationship);
                        break;
                    case "siblings":
                        var parent = item.Parent;
                        if (parent == null) break;
                        foreach (var node in InterrogationScope.Descendants(parent, InterrogationScope.Path(doc, parent, check), 1, check))
                            if (node.Path != path) yield return Row(node.Item, node.Path, 0, relationship);
                        break;
                    case "children":
                    case "descendants":
                        foreach (var node in InterrogationScope.Descendants(item, path, relationship == "children" ? 1 : depth, check))
                            yield return Row(node.Item, node.Path, node.Depth, relationship);
                        break;
                    default: throw SectionArguments.Invalid("relationships", "supported model hierarchy relationships");
                }
            }

            Dictionary<string, object> Row(ModelItem node, string nodePath, int distance, string relationship)
            {
                check();
                nodePath = nodePath ?? InterrogationScope.Path(doc, node, check);
                var row = Node(node, nodePath);
                row["anchor_path_id"] = path;
                row["relationship"] = relationship;
                row["relative_depth"] = distance;
                var slash = nodePath.LastIndexOf('/');
                row["parent_path_id"] = slash < 0 ? null : nodePath.Substring(0, slash);
                if (relationship == "descendants" && distance == depth && node.Children.Any()) row["depth_limit_reached"] = true;
                return row;
            }
        }

        internal static Dictionary<string, object> Links(Document doc, ModelItem item, string path, SectionArguments options,
            InterrogationProperties.Column[] columns, Action check)
        {
            var links = new List<Dictionary<string, object>>();
            var status = "checked";
            try
            {
                foreach (var link in doc.Hyperlinks.GetHyperlinks(item))
                {
                    check();
                    if (links.Count == 64) { status = "reference_limit"; break; }
                    links.Add(Link(link.Name, link.URL, "native_hyperlink", path));
                }
            }
            catch (Exception ex) when (InterrogationProperties.AccessFailure(ex)) { status = "access_error"; }
            var propertyStatuses = Array.Empty<Dictionary<string, object>>();
            if (columns.Length != 0)
            {
                var projected = new InterrogationProperties(options, columns).Read(doc, item, path, check);
                InterrogationProperties.ValidateBindings(new[] { projected }, columns, false);
                propertyStatuses = columns.Select(column =>
                {
                    var cell = InterrogationProperties.Cell(projected, column, options.Choice("ancestor_mode", "direct", "direct", "nearest", "all"));
                    if (Json.Str(cell, "status") == "available" && cell.TryGetValue("raw_value", out var raw) && raw is string reference)
                    {
                        var link = Link(column.Binding.Property, reference, "mapped_property", Json.Str(cell, "source_path_id"));
                        link["category_name"] = Json.Str(cell, "category_name");
                        link["property_name"] = Json.Str(cell, "property_name");
                        links.Add(link);
                    }
                    return new Dictionary<string, object> { ["column"] = column.Key, ["status"] = Json.Str(cell, "status") };
                }).ToArray();
            }
            return new Dictionary<string, object> { ["path_id"] = path, ["native_provider_status"] = status,
                ["mapped_property_statuses"] = propertyStatuses, ["links"] = links.ToArray() };
        }

        private static Dictionary<string, object> Link(string label, string raw, string provider, string path)
        {
            var scheme = "relative_or_file";
            var original = raw;
            if (Uri.TryCreate(raw, UriKind.Absolute, out var uri))
            {
                scheme = uri.Scheme;
                if (!string.IsNullOrEmpty(uri.UserInfo)) raw = new UriBuilder(uri) { UserName = "", Password = "" }.Uri.AbsoluteUri;
                if ((scheme == "http" || scheme == "https") && (!string.IsNullOrEmpty(uri.Query) || !string.IsNullOrEmpty(uri.Fragment)))
                    raw = new UriBuilder(raw) { Query = "", Fragment = "" }.Uri.AbsoluteUri;
            }
            return new Dictionary<string, object> { ["label"] = TextLimits.Truncate(label, 256),
                ["reference"] = TextLimits.Truncate(raw, 2048), ["scheme"] = scheme, ["provider"] = provider,
                ["reference_redacted"] = raw != original, ["reference_truncated"] = raw != null && raw.Length > 2048,
                ["source_path_id"] = path };
        }
    }
}
