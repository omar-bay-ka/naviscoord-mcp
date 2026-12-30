using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class VisualAppearance
    {
        internal static readonly string[] Writes = { "apply", "reset_scoped" };
        private readonly VisualTargets _targets;
        private readonly ModelQueryService _queries;
        private readonly VisualPlans _plans = new VisualPlans();
        private readonly Dictionary<string, (string Scope, MaterialDelta[] Deltas)> _history =
            new Dictionary<string, (string, MaterialDelta[])>();
        private readonly Queue<string> _historyOrder = new Queue<string>();

        public VisualAppearance(VisualTargets targets, ModelQueryService queries)
        {
            _targets = targets;
            _queries = queries;
        }

        internal readonly struct Material : IEquatable<Material>
        {
            public readonly double R, G, B, Transparency;
            public Material(double r, double g, double b, double transparency)
            { R = r; G = g; B = b; Transparency = transparency; }

            public Material(Color color, double transparency) : this(color.R, color.G, color.B, transparency) { }
            public double[] Values() => new[] { R, G, B, Transparency };
            public double[] Rgb() => new[] { R, G, B };
            public bool Equals(Material m) => R == m.R && G == m.G && B == m.B && Transparency == m.Transparency;
            public bool Matches(Material m) => Values().Zip(m.Values(), (a, b) => Math.Abs(a - b) <= 1e-7).All(x => x);
            public Material WithColor(int rgb) => new Material((rgb >> 16) / 255d, ((rgb >> 8) & 255) / 255d, (rgb & 255) / 255d, Transparency);
            public Material WithTransparency(double transparency) => new Material(R, G, B, transparency);
        }

        private sealed class MaterialDelta
        {
            public string Path;
            public Material Previous, Applied;
        }

        private sealed class Entry
        {
            public ModelItem Item;
            public string Path;
            public Material Before, Original, Intended;
            public bool SetColor, SetTransparency, Reset;
        }

        internal sealed class Checkpoint
        {
            internal readonly SortedDictionary<string, Material> Values = new SortedDictionary<string, Material>(StringComparer.Ordinal);
            internal object Signature => Values.Select(pair => new object[] { pair.Key, pair.Value.Values() }).ToArray();
        }

        internal Checkpoint CaptureCheckpoint(Document doc, object target, Checkpoint prior, Action check)
        {
            var result = new Checkpoint();
            if (prior == null)
            {
                var items = AppearanceItems(doc, SectionArguments.Object(target, "appearance_target"), check);
                foreach (var entry in Geometry(doc, items, check)) result.Values.Add(entry.Path, Read(entry.Item));
            }
            else
            {
                foreach (var pair in prior.Values)
                {
                    check();
                    result.Values.Add(pair.Key, Read(ResolveCheckpointItem(doc, pair.Key)));
                }
            }
            if (result.Values.Count == 0)
                throw new SectionException("appearance_target_empty", "The appearance checkpoint needs a scope containing geometry.");
            return result;
        }

        internal void ApplyCheckpoint(Document doc, Checkpoint desired)
        {
            var check = ModelQueryService.Budget();
            var rows = desired.Values.Select(pair =>
            {
                check();
                var row = WithMaterial(ResolveCheckpointItem(doc, pair.Key), pair.Key);
                row.Intended = pair.Value;
                return row;
            }).Where(row => !row.Before.Matches(row.Intended)).ToArray();
            foreach (var row in rows)
            {
                if (row.Intended.Matches(row.Original)) doc.Models.ResetPermanentMaterials(new[] { row.Item });
                else
                {
                    using (var color = new Color(row.Intended.R, row.Intended.G, row.Intended.B))
                        doc.Models.OverridePermanentColor(new[] { row.Item }, color);
                    doc.Models.OverridePermanentTransparency(new[] { row.Item }, row.Intended.Transparency);
                }
            }
            if (rows.Any(row => !Read(ResolveCheckpointItem(doc, row.Path)).Matches(row.Intended)))
                throw new SectionException("appearance_verification_failed", "Scoped effective permanent materials did not verify.");
            doc.ActiveView?.RequestDelayedRedraw(ViewRedrawRequests.All);
        }

        private static ModelItem ResolveCheckpointItem(Document doc, string path)
        {
            var item = NavisContext.Resolve(doc, path);
            if (item == null || !item.HasGeometry)
                throw new SectionException("visual_state_conflict", "A captured appearance path is no longer geometry.");
            return item;
        }

        private readonly struct Style
        {
            public readonly int? Color;
            public readonly double? Transparency;
            public Style(int? color, double? transparency) { Color = color; Transparency = transparency; }
        }

        public Dictionary<string, object> Execute(string operation, Dictionary<string, object> payload, JobManager.Job job = null)
        {
            var route = "appearance/" + operation;
            var write = operation != "get_state";
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var doc = Router.RequireDocument();
                fingerprint = DocumentContext.Fingerprint(doc);
                var args = new SectionArguments(payload);
                if (!DocumentFingerprint.Matches(args.Text("expected_document_fingerprint", ""), fingerprint))
                    throw new SectionException("document_changed", "The active document changed.");
                var check = ModelQueryService.Budget(job);
                var revision = _queries.Revision.Current(doc);
                var scope = fingerprint + "/" + revision;
                if (!write)
                {
                    args.Keys("target", "limit", "cursor", "expected_document_fingerprint");
                    return Inspect(doc, args, fingerprint, revision, check);
                }
                var refusal = WriteHandlers.MutationPreflight(route, payload);
                if (refusal != null) return refusal;
                var dryRun = args.Boolean("dry_run", true);
                var field = operation == "apply" ? "rules" : "request";
                args.Keys("dry_run", dryRun ? field : "plan_id", "expected_document_fingerprint", "idempotency_key", "target_id", "confirm_global");
                var planId = dryRun ? "" : args.Text("plan_id");
                var key = dryRun ? "" : args.Text("idempotency_key");
                if (!dryRun && VisualPlans.Replay(route, fingerprint, scope, planId, key, out var replay)) return replay;
                var raw = dryRun ? args.Raw(field) : _plans.Spec(planId, route, scope);
                var detail = new Dictionary<string, object> { ["model_revision"] = revision };
                var rows = operation == "apply" ? Rules(doc, raw, check, detail) : Reset(doc, raw, scope, check, detail);
                if (rows.Length > AppearanceLedger.MaxElements)
                    throw new SectionException("appearance_budget", "The planned appearance change exceeds the recoverable geometry limit.");
                var evidence = rows.Select(row => new object[]
                { row.Path, row.Before.Values(), row.Intended.Values(), row.Original.Values(), row.SetColor, row.SetTransparency, row.Reset }).ToArray();
                detail["geometry_count"] = rows.Length;
                detail["observable_override_count"] = rows.Count(row => !row.Before.Matches(row.Original));
                detail["restore_fidelity"] = "effective_permanent_values";
                if (dryRun)
                {
                    detail["plan_id"] = _plans.Add(route, scope, raw, evidence);
                    return WriteHandlers.Sealed(route, payload, detail, rows.Length, 0, 0, VerificationSources.NotApplicable, true);
                }
                if (operation != "apply" && detail.ContainsKey("global_reset") && !args.Boolean("confirm_global", false))
                    throw new SectionException("global_reset_confirmation_required", "Repeat confirm_global when applying this plan.");
                check();
                if (!Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument) || DocumentContext.Fingerprint(doc) != fingerprint ||
                    _queries.Revision.Current(doc) != revision || rows.Any(row => !Read(row.Item).Matches(row.Before)))
                    throw new SectionException("appearance_changed", "The document or permanent materials changed during planning.");
                _plans.Consume(planId, route, scope, evidence);
                var result = Commit(doc, route, payload, rows, detail, planId, scope);
                IdempotencyLedger.Remember(key, result);
                return result;
            }
            catch (SectionException ex)
            {
                return write ? WriteHandlers.Refusal(route, ex.Code, fingerprint, ex.Message) : SpatialService.Failure(ex);
            }
        }

        private Dictionary<string, object> Inspect(Document doc, SectionArguments args, string fingerprint, string revision, Action check)
        {
            var target = args.Object("target");
            var geometry = Geometry(doc, AppearanceItems(doc, target, check), check, visibleOnly: target.Text("kind") == "visible").ToArray();
            var limit = args.Int("limit", 1, 200, 50);
            var token = CanonicalPayload.Hash(new object[] { fingerprint, revision, geometry.Select(row => row.Path).ToArray() });
            var offset = 0;
            if (args.Has("cursor"))
            {
                var parts = args.Text("cursor").Split('/');
                if (parts.Length != 2 || parts[0] != token || !int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out offset))
                    throw new SectionException("appearance_cursor_stale", "The appearance scope changed. Request the first page.");
            }
            var items = geometry.Skip(offset).Take(limit).Select(row =>
            {
                using (var material = row.Item.Geometry)
                {
                    var original = new Material(material.OriginalColor, material.OriginalTransparency);
                    var permanent = new Material(material.PermanentColor, material.PermanentTransparency);
                    var active = new Material(material.ActiveColor, material.ActiveTransparency);
                    return new Dictionary<string, object> { ["path_id"] = row.Path, ["original_rgba_transparency"] = original.Values(),
                        ["permanent_rgba_transparency"] = permanent.Values(), ["active_rgba_transparency"] = active.Values(),
                        ["observable_permanent_override"] = !original.Matches(permanent), ["override_ownership"] = "unknown" };
                }
            }).ToArray();
            return new Dictionary<string, object> { ["items"] = items, ["geometry_count"] = geometry.Length,
                ["document_fingerprint"] = fingerprint, ["model_revision"] = revision,
                ["next_cursor"] = offset + limit < geometry.Length ? token + "/" + (offset + limit) : null };
        }

        private Entry[] Rules(Document doc, object raw, Action check, Dictionary<string, object> detail)
        {
            var actions = new Dictionary<string, Entry>(StringComparer.Ordinal);
            var reports = new List<Dictionary<string, object>>();
            var overlaps = new HashSet<string>(StringComparer.Ordinal);
            var rules = SectionArguments.List(raw, "rules", 1, 64).Select(item => SectionArguments.Object(item, "rule")).ToArray();
            var ids = new HashSet<string>(StringComparer.Ordinal);
            foreach (var rule in rules)
            {
                rule.Keys("id", "target", "where", "exclude_targets", "style", "priority", "enabled");
                if (!ids.Add(rule.Text("id"))) throw SectionArguments.Invalid("id", "unique rule IDs");
            }
            foreach (var rule in rules.OrderBy(rule => rule.Int("priority", -100000, 100000, 0)))
            {
                check();
                var enabled = rule.Boolean("enabled", true);
                var report = new Dictionary<string, object> { ["id"] = rule.Text("id"), ["enabled"] = enabled };
                reports.Add(report);
                if (!enabled) continue;
                ModelItem[] objects;
                var target = rule.Object("target");
                try
                {
                    objects = AppearanceItems(doc, target, check);
                    if (rule.Has("where")) objects = Filter(doc, objects, rule.Raw("where"), check);
                }
                catch (SectionException ex) when (ex.Code == "empty_selection") { objects = Array.Empty<ModelItem>(); }
                var excluded = new HashSet<string>(StringComparer.Ordinal);
                if (rule.Has("exclude_targets"))
                    foreach (var rawTarget in rule.Array("exclude_targets", 1, 32))
                    {
                        try
                        {
                            var excludedTarget = SectionArguments.Object(rawTarget, "exclude_target");
                            foreach (var item in Geometry(doc, AppearanceItems(doc, excludedTarget, check), check,
                                visibleOnly: excludedTarget.Text("kind") == "visible"))
                                excluded.Add(item.Path);
                        }
                        catch (SectionException ex) when (ex.Code == "empty_selection") { }
                    }
                var style = rule.Object("style");
                var classifier = style.Has("binding") ? new Classifier(style, objects.Select(item => (item, check)).ToArray(), doc) : null;
                var direct = classifier == null ? ParseStyle(style) : default;
                var assigned = new HashSet<string>(StringComparer.Ordinal);
                var legend = new Dictionary<string, (Style Style, int Objects, HashSet<string> Paths)>(StringComparer.Ordinal);
                var seen = new HashSet<ModelItem>();
                var classified = new Dictionary<string, Style>(StringComparer.Ordinal);
                foreach (var item in objects)
                {
                    check();
                    var assignment = classifier?.Match(item) ?? ("assigned", direct);
                    if (!assignment.Item2.Color.HasValue && !assignment.Item2.Transparency.HasValue) continue;
                    var styleValue = assignment.Item2;
                    if (!legend.TryGetValue(assignment.Item1, out var bucket))
                        bucket = (styleValue, 0, new HashSet<string>(StringComparer.Ordinal));
                    bucket.Objects++;
                    foreach (var geometry in Geometry(doc, new[] { item }, check, classifier == null ? seen : null,
                        target.Text("kind") == "visible"))
                    {
                        if (excluded.Contains(geometry.Path)) continue;
                        if (classifier != null && classified.TryGetValue(geometry.Path, out var previous) &&
                            (previous.Color != styleValue.Color || previous.Transparency != styleValue.Transparency))
                            throw new SectionException("appearance_classification_conflict",
                                "Two objects assigned different classifications to the same geometry within one rule.");
                        if (classifier != null) classified[geometry.Path] = styleValue;
                        bucket.Paths.Add(geometry.Path);
                        if (!assigned.Add(geometry.Path)) continue;
                        if (!actions.TryGetValue(geometry.Path, out var row))
                        {
                            row = WithMaterial(geometry.Item, geometry.Path);
                            actions.Add(row.Path, row);
                            if (actions.Count > AppearanceLedger.MaxElements)
                                throw new SectionException("appearance_budget", "The rule stack exceeds the recoverable geometry limit.");
                        }
                        else overlaps.Add(row.Path);
                        if (styleValue.Color.HasValue)
                        {
                            row.Intended = row.Intended.WithColor(styleValue.Color.Value);
                            row.SetColor = true;
                        }
                        if (styleValue.Transparency.HasValue)
                        {
                            row.Intended = row.Intended.WithTransparency(styleValue.Transparency.Value);
                            row.SetTransparency = true;
                        }
                    }
                    legend[assignment.Item1] = bucket;
                }
                report["matched_objects"] = objects.Length;
                report["geometry_count"] = assigned.Count;
                report["missing_count"] = classifier?.Missing ?? 0;
                report["unmatched_count"] = classifier?.Unmatched ?? 0;
                report["legend"] = legend.OrderBy(pair => pair.Key, StringComparer.Ordinal).Take(256).Select(pair =>
                    new Dictionary<string, object> { ["value"] = TextLimits.Truncate(pair.Key, 384), ["object_count"] = pair.Value.Objects,
                        ["geometry_count"] = pair.Value.Paths.Count, ["color"] = pair.Value.Style.Color.HasValue ?
                            "#" + pair.Value.Style.Color.Value.ToString("X6") : null,
                        ["transparency_percent"] = pair.Value.Style.Transparency * 100 }).ToArray();
            }
            detail["rules"] = reports;
            detail["overlapping_geometry_count"] = overlaps.Count;
            detail["effective_assignments_sample"] = actions.OrderBy(pair => pair.Key, StringComparer.Ordinal).Take(32).Select(pair =>
                new Dictionary<string, object> { ["path_id"] = pair.Key, ["material"] = pair.Value.Intended.Values() }).ToArray();
            return actions.Values.OrderBy(row => row.Path, StringComparer.Ordinal).ToArray();
        }

        private ModelItem[] Filter(Document doc, ModelItem[] objects, object where, Action check)
        {
            if (objects.Length == 0) return objects;
            if (objects.Length > 10000) throw new SectionException("appearance_budget", "Use a prefiltered result for a larger rule scope.");
            var paths = objects.Select(item => NavisContext.PathId(doc, item)).Cast<object>().ToList();
            return _targets.Items(doc, new SectionArguments(new Dictionary<string, object>
            {
                ["kind"] = "query", ["where"] = where, ["scope"] = new Dictionary<string, object>
                { ["kind"] = "paths", ["path_ids"] = paths, ["location"] = "self" }
            }), check);
        }

        private Entry[] Reset(Document doc, object raw, string scope, Action check, Dictionary<string, object> detail)
        {
            var args = SectionArguments.Object(raw, "request");
            var kind = args.Choice("kind", null, "clear_target", "restore_operation", "clear_all");
            if (kind == "restore_operation")
            {
                args.Keys("kind", "appearance_operation_id");
                if (!_history.TryGetValue(args.Text("appearance_operation_id"), out var saved) || saved.Scope != scope)
                    throw new SectionException("appearance_snapshot_expired", "The appearance operation is unavailable for this model revision.");
                return saved.Deltas.Select(delta =>
                {
                    check();
                    var item = NavisContext.Resolve(doc, delta.Path);
                    if (item == null) throw new SectionException("appearance_changed", "Some affected geometry is unavailable.");
                    var row = WithMaterial(item, delta.Path);
                    if (!row.Before.Matches(delta.Applied))
                        throw new SectionException("appearance_changed", "A material changed since the operation. Inspect the current state.");
                    row.Intended = delta.Previous;
                    row.Reset = row.Original.Matches(delta.Previous);
                    row.SetColor = row.SetTransparency = !row.Reset;
                    return row;
                }).ToArray();
            }
            ModelItem[] targets;
            var onlyVisible = false;
            if (kind == "clear_all")
            {
                args.Keys("kind", "confirm_global");
                if (!args.Boolean("confirm_global", false)) throw SectionArguments.Invalid("confirm_global", "true for a federation reset");
                targets = doc.Models.RootItems.ToArray();
                detail["global_reset"] = true;
            }
            else
            {
                args.Keys("kind", "target");
                var target = args.Object("target");
                if (target.Text("kind") == "model") throw SectionArguments.Invalid("target", "clear_all with explicit confirmation for the full federation");
                targets = AppearanceItems(doc, target, check);
                onlyVisible = target.Text("kind") == "visible";
            }
            return Geometry(doc, targets, check, visibleOnly: onlyVisible).Select(item =>
            {
                var row = WithMaterial(item.Item, item.Path);
                row.Reset = true;
                row.Intended = row.Original;
                return row;
            }).ToArray();
        }

        private ModelItem[] AppearanceItems(Document doc, SectionArguments target, Action check)
        {
            if (target.Text("kind") == "clash" && target.Text("scope", "elements") == "location")
                throw SectionArguments.Invalid("scope", "clash elements for appearance");
            return _targets.Items(doc, target, check);
        }

        private Dictionary<string, object> Commit(Document doc, string route, Dictionary<string, object> payload, Entry[] rows,
            Dictionary<string, object> detail, string planId, string scope)
        {
            detail["plan_id"] = planId;
            detail["visual_scope"] = scope;
            if (rows.Length == 0) return WriteHandlers.Sealed(route, payload, detail, 0, 0, 0, VerificationSources.AppearanceOverrideReread);
            var started = new HashSet<Entry>();
            try
            {
                EnsureScope(doc, scope);
                var resets = rows.Where(row => row.Reset).ToArray();
                if (resets.Length > 0)
                {
                    started.UnionWith(resets);
                    doc.Models.ResetPermanentMaterials(resets.Select(row => row.Item));
                }
                foreach (var group in rows.Where(row => row.SetColor).GroupBy(row => (row.Intended.R, row.Intended.G, row.Intended.B)))
                {
                    EnsureScope(doc, scope);
                    started.UnionWith(group);
                    using (var color = new Color(group.Key.R, group.Key.G, group.Key.B))
                        doc.Models.OverridePermanentColor(group.Select(row => row.Item), color);
                }
                foreach (var group in rows.Where(row => row.SetTransparency).GroupBy(row => row.Intended.Transparency))
                {
                    EnsureScope(doc, scope);
                    started.UnionWith(group);
                    doc.Models.OverridePermanentTransparency(group.Select(row => row.Item), group.Key);
                }
                EnsureScope(doc, scope);
                var deltas = rows.Select(row => new MaterialDelta { Path = row.Path, Previous = row.Before, Applied = Read(row.Item) }).ToArray();
                if (rows.Where((row, index) => !row.Intended.Matches(deltas[index].Applied)).Any())
                    throw new SectionException("appearance_verification_failed", "The host did not reproduce all requested effective materials.");
                var id = AppearanceLedger.NewOperationId();
                _history[id] = (scope, deltas);
                _historyOrder.Enqueue(id);
                if (_historyOrder.Count > AppearanceLedger.Capacity) _history.Remove(_historyOrder.Dequeue());
                detail["appearance_operation_id"] = id;
                doc.ActiveView?.RequestDelayedRedraw(ViewRedrawRequests.All);
                return WriteHandlers.Sealed(route, payload, detail, rows.Length, rows.Length, rows.Length, VerificationSources.AppearanceOverrideReread);
            }
            catch (Exception ex)
            {
                var failed = 0;
                foreach (var row in started)
                {
                    try
                    {
                        EnsureScope(doc, scope);
                        if (Read(row.Item).Matches(row.Before)) continue;
                        if (row.Original.Matches(row.Before)) doc.Models.ResetPermanentMaterials(new[] { row.Item });
                        else
                        {
                            using (var color = new Color(row.Before.R, row.Before.G, row.Before.B))
                                doc.Models.OverridePermanentColor(new[] { row.Item }, color);
                            doc.Models.OverridePermanentTransparency(new[] { row.Item }, row.Before.Transparency);
                        }
                        if (!Read(row.Item).Matches(row.Before)) failed++;
                    }
                    catch { failed++; }
                }
                var result = WriteHandlers.Refusal(route, failed == 0 ? "appearance_verification_failed" : "appearance_rollback_failed",
                    Json.Str(payload, "expected_document_fingerprint"), ex.Message);
                result["rollback_verified"] = failed == 0;
                result["residual_geometry_count"] = failed;
                result["requested"] = rows.Length;
                result["applied"] = started.Count;
                result["plan_id"] = planId;
                result["visual_scope"] = scope;
                return result;
            }
        }

        private void EnsureScope(Document doc, string scope)
        {
            if (doc.IsDisposed || !Equals(doc, Autodesk.Navisworks.Api.Application.ActiveDocument) ||
                DocumentContext.Fingerprint(doc) + "/" + _queries.Revision.Current(doc) != scope)
                throw new SectionException("visual_scope_changed", "The active model changed during the appearance operation.");
        }

        private static IEnumerable<(ModelItem Item, string Path)> Geometry(Document doc, IEnumerable<ModelItem> targets,
            Action check, HashSet<ModelItem> seen = null, bool visibleOnly = false)
        {
            seen = seen ?? new HashSet<ModelItem>();
            var pending = new Stack<(ModelItem Item, bool AncestorHasGeometry)>(targets.Select(target => (target, false)));
            var count = 0;
            while (pending.Count > 0)
            {
                check();
                var (item, parentGeometry) = pending.Pop();
                if (visibleOnly && LiveModelTargets.Hidden(doc, item)) continue;
                var hasGeometry = item.HasGeometry;
                if (hasGeometry && parentGeometry)
                    throw new SectionException("appearance_hierarchy_unsupported", "Geometry nested under geometry cannot be independently overridden.");
                if (!seen.Add(item)) continue;
                if (hasGeometry)
                {
                    var path = NavisContext.PathId(doc, item);
                    if (string.IsNullOrEmpty(path)) throw new SectionException("unresolved_paths", "A geometry item has no stable live path.");
                    if (++count > AppearanceLedger.MaxElements) throw new SectionException("appearance_budget", "The geometry selection is too large.");
                    yield return (item, path);
                }
                foreach (var child in item.Children) pending.Push((child, parentGeometry || hasGeometry));
            }
        }

        private static Entry WithMaterial(ModelItem item, string path)
        {
            using (var geometry = item.Geometry)
            {
                var before = new Material(geometry.PermanentColor, geometry.PermanentTransparency);
                return new Entry { Item = item, Path = path, Before = before, Intended = before,
                    Original = new Material(geometry.OriginalColor, geometry.OriginalTransparency) };
            }
        }

        private static Material Read(ModelItem item)
        {
            using (var geometry = item.Geometry) return new Material(geometry.PermanentColor, geometry.PermanentTransparency);
        }

        private static Style ParseStyle(SectionArguments args)
        {
            args.Keys("color", "transparency_percent");
            var color = args.Has("color") ? ParseColor(args.Raw("color")) : (int?)null;
            var transparency = args.Has("transparency_percent") ? args.Number("transparency_percent") / 100 : (double?)null;
            if (transparency < 0 || transparency > 1) throw SectionArguments.Invalid("transparency_percent", "a percentage from 0 to 100");
            if (!color.HasValue && !transparency.HasValue) throw SectionArguments.Invalid("style", "a color or a transparency");
            return new Style(color, transparency);
        }

        private static int ParseColor(object value)
        {
            if (value is string text && text.Length == 7 && text[0] == '#' &&
                int.TryParse(text.Substring(1), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out var rgb)) return rgb;
            if (value is List<object> list && list.Count == 3)
                return SectionArguments.Integer(list[0], "r", 0, 255) * 65536 +
                    SectionArguments.Integer(list[1], "g", 0, 255) * 256 + SectionArguments.Integer(list[2], "b", 0, 255);
            throw SectionArguments.Invalid("color", "#RRGGBB or three RGB bytes");
        }

        private sealed class Classifier
        {
            private readonly Dictionary<ModelItem, ModelProperties.Value> _values = new Dictionary<ModelItem, ModelProperties.Value>();
            private readonly Dictionary<string, Style> _map = new Dictionary<string, Style>(StringComparer.Ordinal);
            private readonly List<(double Min, double Max, Style Style)> _ranges = new List<(double, double, Style)>();
            private readonly Style _missing, _unmatched;
            public int Missing, Unmatched;

            public Classifier(SectionArguments args, (ModelItem Item, Action Check)[] objects, Document doc)
            {
                args.Keys("binding", "mode", "values", "ranges", "missing_style", "unmatched_style");
                var binding = new ModelProperties.Binding(args.Object("binding"));
                var mode = args.Choice("mode", null, "categorical", "mapping", "ranges");
                _missing = args.Has("missing_style") ? ParseStyle(args.Object("missing_style")) : default;
                _unmatched = args.Has("unmatched_style") ? ParseStyle(args.Object("unmatched_style")) : default;
                foreach (var pair in objects)
                {
                    pair.Check();
                    _values.Add(pair.Item, ModelProperties.Read(doc, pair.Item, binding));
                }
                if (binding.Display && binding.Observed.Count > 1) binding.Validate();
                if (mode == "categorical")
                {
                    var values = _values.Values.Where(value => value?.Defined == true && !value.Unverifiable)
                        .Select(value => Key(value.Data)).Distinct(StringComparer.Ordinal).OrderBy(key => key, StringComparer.Ordinal).ToArray();
                    if (values.Length > 256) throw new SectionException("appearance_budget", "The categorical palette supports up to 256 distinct values.");
                    for (var index = 0; index < values.Length; index++)
                    {
                        var permuted = (index * 71) % 256;
                        var color = (32 + 28 * (permuted & 7)) * 65536 + (48 + 28 * ((permuted >> 3) & 7)) * 256 +
                            48 + 48 * (permuted >> 6);
                        _map.Add(values[index], new Style(color, null));
                    }
                }
                else if (mode == "mapping")
                    foreach (var raw in args.Array("values", 1, 256))
                    {
                        var item = SectionArguments.Object(raw, "value_mapping");
                        item.Keys("value", "style");
                        var key = Key(item.Raw("value"));
                        if (_map.ContainsKey(key)) throw SectionArguments.Invalid("values", "unique mapped values");
                        _map.Add(key, ParseStyle(item.Object("style")));
                    }
                else
                {
                    if (binding.SourceUnit != null && !ModelPredicate.UnitScale(binding.SourceUnit, out _, out _))
                        throw SectionArguments.Invalid("source_unit", "a supported measurement unit");
                    foreach (var raw in args.Array("ranges", 1, 256))
                    {
                        var range = SectionArguments.Object(raw, "range");
                        range.Keys("min", "max", "style");
                        var min = range.Number("min");
                        var max = range.Number("max");
                        if (max <= min || _ranges.Any(previous => previous.Min < max && min < previous.Max))
                            throw SectionArguments.Invalid("ranges", "non-overlapping increasing half-open ranges");
                        _ranges.Add((min, max, ParseStyle(range.Object("style"))));
                    }
                }
            }

            public (string, Style) Match(ModelItem item)
            {
                var value = _values[item];
                if (value?.Defined != true || value.Unverifiable)
                {
                    Missing++;
                    return (value?.Data is string ? "blank" : "missing", _missing);
                }
                var key = Key(value.Data);
                if (_map.TryGetValue(key, out var style)) return (key, style);
                if (_ranges.Count > 0 && (value.Type == "integer" || value.Type == "number" ||
                    value.Unit != null && ModelPredicate.UnitScale(value.Unit, out var dimension, out _) &&
                    ModelPredicate.MeasurementDimension(value.Type) == dimension) &&
                    double.TryParse(Convert.ToString(value.Data, CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture, out var number))
                {
                    foreach (var range in _ranges)
                        if (number >= range.Min && number < range.Max)
                            return ($"[{range.Min.ToString(CultureInfo.InvariantCulture)}, {range.Max.ToString(CultureInfo.InvariantCulture)})", range.Style);
                }
                Unmatched++;
                return ("unmatched", _unmatched);
            }

            private static string Key(object value)
            {
                if (!(value is string) && !(value is bool) && !(value is double) && !(value is int))
                    throw SectionArguments.Invalid("value", "a string, Boolean or number");
                return Json.Write(value);
            }
        }
    }
}
