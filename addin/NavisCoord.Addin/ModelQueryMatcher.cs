using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class ModelQueryMatcher
    {
        internal sealed class Hit
        {
            public bool? Match;
            public object[] Evidence;
        }

        private readonly VisibilityModel _model;
        private readonly Func<int, Hit> _evaluate;
        private ModelPredicate[][] _groups;
        private readonly ModelProperties.Binding[] _projection;
        private readonly bool _caseSensitive;
        public ModelQueryService.Dependencies ReferenceDependency { get; private set; }
        private static readonly string[] IdKinds = { "path_id", "instance_guid", "revit_element_id",
            "revit_unique_id", "ifc_global_id", "autocad_handle", "custom" };

        public ModelQueryMatcher(VisibilityModel model, ModelQueryService service, SectionArguments args,
            string fingerprint, string revision, Action checkpoint)
        {
            _model = model;
            _caseSensitive = args.Boolean("case_sensitive", false);
            _projection = args.Has("project") ? args.Array("project", 1, 8).Select(raw =>
                new ModelProperties.Binding(SectionArguments.Object(raw, "project"))).ToArray() : Array.Empty<ModelProperties.Binding>();
            var modes = new[] { "where", "quick", "identifier", "similar" };
            if (modes.Count(args.Has) > 1) throw SectionArguments.Invalid("query", "one predicate family");
            if (args.Has("where"))
            {
                var where = args.Object("where");
                where.Keys("any_of");
                _groups = where.Array("any_of", 1, 12).Select(raw =>
                {
                    var group = SectionArguments.Object(raw, "any_of");
                    group.Keys("all_of");
                    return group.Array("all_of", 1, 12).Select(clause =>
                        new ModelPredicate(SectionArguments.Object(clause, "all_of"), _caseSensitive)).ToArray();
                }).ToArray();
                _evaluate = Structured;
            }
            else if (args.Has("quick")) _evaluate = Quick(args.Object("quick"));
            else if (args.Has("identifier")) _evaluate = Identifier(args.Object("identifier"), args, revision);
            else if (args.Has("similar")) _evaluate = Similar(args.Object("similar"), service, fingerprint, revision, checkpoint);
            else _evaluate = _ => new Hit { Match = true };
        }

        private Hit Structured(int index)
        {
            var uncertain = false;
            object[] evidence = null;
            foreach (var group in _groups)
            {
                var states = new List<bool?>();
                var values = new List<object>();
                foreach (var clause in group)
                {
                    var value = ModelProperties.Read(_model.Document, _model.Items[index], clause.Binding);
                    var matched = clause.Match(value);
                    states.Add(matched);
                    if (matched == true) values.Add(value?.Describe() ?? new Dictionary<string, object>
                    { ["category_name"] = clause.Binding.Category, ["property_name"] = clause.Binding.Property, ["value_type"] = "missing" });
                }
                if (states.All(state => state == true) && evidence == null) evidence = values.ToArray();
                if (!states.Contains(false) && states.Contains(null)) uncertain = true;
            }
            return new Hit { Match = evidence != null ? true : uncertain ? (bool?)null : false, Evidence = evidence };
        }

        public Hit Match(int index) => _evaluate(index);

        public HashSet<int> NativeCandidates(ModelQueryScope scope, Action checkpoint)
        {
            if (_groups == null) return null;
            var required = _groups.Select(group => group.FirstOrDefault(clause => clause.CanRequireNativePresence)).ToArray();
            if (required.Any(clause => clause == null)) return null;
            var sources = ScopeSources(scope);
            var candidates = new HashSet<int>();
            foreach (var bindings in required.GroupBy(clause => (clause.Binding.Category, clause.Binding.Property)))
            {
                using (var condition = SearchCondition.HasPropertyByName(bindings.Key.Category, bindings.Key.Property))
                    candidates.UnionWith(ModelNativeSearch.Find(_model, sources, condition, checkpoint));
            }
            return candidates;
        }

        public object[] Project(int index) => _projection.Select(binding =>
            ModelProperties.Read(_model.Document, _model.Items[index], binding)?.Describe()).ToArray();

        public void BindPropertyNames(ModelQueryScope scope, Action checkpoint)
        {
            var sources = ScopeSources(scope);
            if (sources.Length == 0) return;
            var required = (_groups ?? Array.Empty<ModelPredicate[]>()).SelectMany(group => group).Select(clause => clause.Binding)
                .Concat(_projection);
            if (_identifierBinding != null) required = required.Concat(new[] { _identifierBinding });
            foreach (var binding in required)
            {
                if (binding.Auto) ModelNativeSearch.BindWithFallback(_model, sources, binding, checkpoint);
                else if (binding.Display) ModelNativeSearch.Bind(_model, sources, binding, checkpoint);
            }
        }

        public void Validate()
        {
            foreach (var clause in (_groups ?? Array.Empty<ModelPredicate[]>()).SelectMany(group => group))
                clause.Binding.Validate();
            _identifierBinding?.Validate();
        }

        public void BindUnobserved(ModelQueryScope scope, Action checkpoint)
        {
            var sources = ScopeSources(scope);
            if (sources.Length == 0) return;
            var required = (_groups ?? Array.Empty<ModelPredicate[]>()).SelectMany(group => group).Select(clause => clause.Binding);
            if (_identifierBinding != null) required = required.Concat(new[] { _identifierBinding });
            foreach (var binding in required)
                if (!binding.Name && binding.Observed.Count == 0)
                    ModelNativeSearch.Bind(_model, sources, binding, checkpoint);
        }

        private int[] ScopeSources(ModelQueryScope scope)
        {
            var sources = new HashSet<int>();
            for (var index = 0; index < scope.Included.Length; index++)
                if (scope.Included[index]) sources.Add(_model.Sources[index]);
            return sources.OrderBy(i => i).ToArray();
        }

        private Func<int, Hit> Quick(SectionArguments args)
        {
            args.Keys("keyword", "match", "fields");
            var keyword = args.Text("keyword");
            if (keyword.Length > 512) throw SectionArguments.Invalid("keyword", "at most 512 characters");
            var exact = args.Choice("match", "partial", "exact", "partial") == "exact";
            var comparison = _caseSensitive ? StringComparison.Ordinal : StringComparison.OrdinalIgnoreCase;
            var fieldNames = new[] { "display_name", "property_name", "property_value", "source_name" };
            var fields = args.Has("fields") ? VisibilityTargets.Strings(args, "fields", 1, 4) : fieldNames;
            if (fields.Except(fieldNames).Any()) throw SectionArguments.Invalid("fields", "supported quick search fields");
            var sourceNames = Enumerable.Range(0, _model.Roots.Count).Select(i => VisibilityTargets.SourceName(_model, i)).ToArray();
            return index =>
            {
                var evidence = new List<object>();
                void Check(string field, string text, string category = null, string property = null)
                {
                    if (evidence.Count >= 4 || text == null) return;
                    if (exact ? string.Equals(text, keyword, comparison) : text.IndexOf(keyword, comparison) >= 0)
                        evidence.Add(new Dictionary<string, object> { ["field"] = field, ["value"] = TextLimits.Truncate(text, 384),
                            ["category_name"] = category, ["property_name"] = property });
                }
                var item = _model.Items[index];
                if (fields.Contains("display_name")) Check("display_name", item.DisplayName);
                if (fields.Contains("source_name")) Check("source_name", sourceNames[_model.Sources[index]]);
                if (fields.Contains("property_name") || fields.Contains("property_value"))
                    foreach (var category in item.PropertyCategories)
                        foreach (var property in category.Properties)
                        {
                            if (fields.Contains("property_name"))
                            {
                                Check("property_name", property.DisplayName, category.Name, property.Name);
                                if (property.DisplayName != property.Name) Check("property_name", property.Name, category.Name, property.Name);
                            }
                            if (fields.Contains("property_value"))
                                Check("property_value", NavisContext.ValueToString(property.Value), category.Name, property.Name);
                        }
                return new Hit { Match = evidence.Count > 0, Evidence = evidence.ToArray() };
            };
        }

        private ModelProperties.Binding _identifierBinding;

        private Func<int, Hit> Identifier(SectionArguments id, SectionArguments args, string revision)
        {
            id.Keys("kind", "value", "binding");
            var kind = id.Choice("kind", "", IdKinds);
            var wanted = id.Text("value");
            if (kind == "path_id" && args.Text("expected_model_revision", "") != revision)
                throw new SectionException("model_revision_changed", "Supply the current model_revision for a path lookup.");
            if (kind != "path_id" && kind != "instance_guid" && kind != "ifc_global_id" &&
                (!args.Has("scope") || !(args.Object("scope").Has("source_names") || args.Object("scope").Has("model_indices"))))
                throw SectionArguments.Invalid("scope", "a source restriction for a file-local identifier");
            if (id.Has("binding"))
            {
                if (kind != "custom" && kind != "ifc_global_id" && kind != "revit_unique_id")
                    throw SectionArguments.Invalid("binding", "an identifier kind with a custom property binding");
                _identifierBinding = new ModelProperties.Binding(id.Object("binding"));
            }
            else if (kind == "custom" || kind == "ifc_global_id" || kind == "revit_unique_id")
                throw SectionArguments.Invalid("binding", "the verified source property binding");
            var guid = Guid.Empty;
            if (kind == "instance_guid" && (!Guid.TryParse(wanted, out guid) || guid == Guid.Empty))
                throw SectionArguments.Invalid("value", "a nonempty instance GUID");
            var elementId = 0L;
            var handle = 0UL;
            if (kind == "revit_element_id" && !long.TryParse(wanted, NumberStyles.Integer, CultureInfo.InvariantCulture, out elementId))
                throw SectionArguments.Invalid("value", "a signed Revit element identifier");
            if (kind == "autocad_handle" && !TryHandle(wanted, out handle))
                throw SectionArguments.Invalid("value", "an AutoCAD hexadecimal entity handle");
            return index =>
            {
                var item = _model.Items[index];
                object actual;
                var nativeInteger = false;
                switch (kind)
                {
                    case "path_id": actual = _model.Path(index); break;
                    case "instance_guid": actual = item.InstanceGuid == guid ? wanted : null; break;
                    case "revit_element_id":
                    case "autocad_handle":
                        var identity = ModelProperties.SourceIdentity(item);
                        if (identity != null && (string)identity["kind"] == kind)
                        {
                            actual = identity["value"];
                            nativeInteger = (string)identity["value_type"] == "integer";
                        }
                        else actual = null;
                        break;
                    default: actual = ModelProperties.Read(_model.Document, item, _identifierBinding)?.Data; break;
                }
                var text = Convert.ToString(actual, CultureInfo.InvariantCulture);
                var matches = actual != null && string.Equals(text, wanted,
                    kind == "autocad_handle" || kind == "revit_unique_id" ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal);
                if (kind == "revit_element_id")
                    matches = long.TryParse(text, NumberStyles.Integer, CultureInfo.InvariantCulture, out var candidate) && candidate == elementId;
                if (kind == "autocad_handle")
                    matches = (nativeInteger ? ulong.TryParse(text, NumberStyles.Integer, CultureInfo.InvariantCulture, out var candidateHandle)
                        : TryHandle(text, out candidateHandle)) && candidateHandle == handle;
                return new Hit { Match = matches, Evidence = matches ? new object[] { new Dictionary<string, object>
                { ["kind"] = kind, ["value"] = actual } } : null };
            };
        }

        private static bool TryHandle(string text, out ulong handle)
        {
            if (text.StartsWith("0x", StringComparison.OrdinalIgnoreCase)) text = text.Substring(2);
            return ulong.TryParse(text, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out handle);
        }

        private Func<int, Hit> Similar(SectionArguments args, ModelQueryService service, string fingerprint, string revision, Action checkpoint)
        {
            args.Keys("reference", "mode", "bindings", "properties", "references", "include_references");
            var reference = args.Object("reference");
            reference.Keys("kind", "path_ids", "result_ref");
            var kind = reference.Choice("kind", "", "current_selection", "paths", "result");
            if ((kind == "paths") != reference.Has("path_ids") || (kind == "result") != reference.Has("result_ref"))
                throw SectionArguments.Invalid("reference", "fields appropriate for the reference kind");
            var indices = new HashSet<int>();
            if (kind == "paths") indices.UnionWith(VisibilityTargets.Paths(_model, reference, 64));
            else
            {
                IEnumerable<ModelItem> items;
                if (kind == "current_selection")
                    items = _model.Document.CurrentSelection.SelectedItems;
                else
                {
                    var paths = service.ResolveResult(reference.Text("result_ref"), fingerprint, revision, out var dependency, checkpoint);
                    ReferenceDependency = dependency;
                    items = paths.Select(path => NavisContext.Resolve(_model.Document, path));
                }
                foreach (var item in items)
                {
                    var index = _model.Index(item);
                    if (index < 0) throw new SectionException("unresolved_items", "A reference item could not be attached.");
                    indices.Add(index);
                    if (indices.Count > 64) break;
                }
            }
            if (indices.Count == 0 || indices.Count > 64) throw SectionArguments.Invalid("reference", "one to 64 live reference nodes");
            var include = args.Boolean("include_references", false);
            var intersection = args.Choice("references", "union", "union", "intersection") == "intersection";
            var mode = args.Choice("mode", "properties", "properties", "repeated_instance");
            if (mode == "repeated_instance")
            {
                if (args.Has("bindings") || args.Has("properties")) throw SectionArguments.Invalid("mode", "instance matching without property options");
                var groups = new List<HashSet<int>>();
                foreach (var index in indices)
                {
                    var item = _model.Items[index];
                    var matches = new HashSet<int>();
                    foreach (var occurrence in item.Instances)
                    {
                        checkpoint();
                        if (!item.IsSameInstance(occurrence)) continue;
                        var occurrenceIndex = _model.Index(occurrence);
                        if (occurrenceIndex < 0) throw new SectionException("unresolved_items", "An instance could not be attached.");
                        matches.Add(occurrenceIndex);
                    }
                    groups.Add(matches);
                }
                return index => new Hit { Match = (include || !indices.Contains(index)) &&
                    (intersection ? groups.All(group => group.Contains(index)) : groups.Any(group => group.Contains(index))) };
            }
            var bindings = args.Array("bindings", 1, 8).Select(raw => new ModelProperties.Binding(SectionArguments.Object(raw, "bindings"))).ToArray();
            var any = args.Choice("properties", "all", "all", "any") == "any";
            var values = indices.Select(index => bindings.Select(binding =>
                ModelProperties.Read(_model.Document, _model.Items[index], binding)).ToArray()).ToArray();
            foreach (var binding in bindings) binding.Validate();
            bool Comparable(ModelProperties.Value value)
            {
                if (value?.Defined != true || value.Unverifiable) return false;
                var dimension = ModelPredicate.MeasurementDimension(value.Type);
                return dimension == 0 || ModelPredicate.MeasurementValue(value, dimension).HasValue;
            }
            if (values.Any(row => row.Any(value => !Comparable(value))))
                throw new SectionException("reference_unverifiable", "Every reference must have comparable values for its requested bindings.");
            return index =>
            {
                var actual = bindings.Select(binding => ModelProperties.Read(_model.Document, _model.Items[index], binding)).ToArray();
                foreach (var binding in bindings) binding.Validate();
                bool Equal(ModelProperties.Value left, ModelProperties.Value right)
                {
                    if (left?.Defined != true || left.Type != right.Type) return false;
                    var dimension = ModelPredicate.MeasurementDimension(left.Type);
                    if (dimension > 0)
                        return ModelPredicate.MeasurementValue(left, dimension) == ModelPredicate.MeasurementValue(right, dimension);
                    return string.Equals(Convert.ToString(left.Data, CultureInfo.InvariantCulture),
                        Convert.ToString(right.Data, CultureInfo.InvariantCulture),
                        _caseSensitive ? StringComparison.Ordinal : StringComparison.OrdinalIgnoreCase);
                }
                bool Matches(ModelProperties.Value[] row) => any
                    ? row.Where((value, i) => Equal(actual[i], value)).Any()
                    : row.Where((value, i) => Equal(actual[i], value)).Count() == bindings.Length;
                var matched = (include || !indices.Contains(index)) && (intersection ? values.All(Matches) : values.Any(Matches));
                return new Hit { Match = matched, Evidence = matched ? actual.Where(value => value != null).Select(value => (object)value.Describe()).ToArray() : null };
            };
        }
    }
}
