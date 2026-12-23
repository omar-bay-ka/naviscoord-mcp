using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static partial class WriteHandlers
    {
        private const string ItemColorRoute = "appearance/color_items";
        private const int NameCandidateLimit = 20;

        internal static Dictionary<string, object> ColorItems(Dictionary<string, object> payload, ModelQueryService queries)
        {
            var refused = MutationPreflight(ItemColorRoute, payload);
            if (refused != null) return refused;

            var doc = Router.RequireDocument();
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            var colorText = Json.Str(payload, "color");
            if (!Regex.IsMatch(colorText, @"\A#[0-9a-fA-F]{6}\z"))
                return Refusal(ItemColorRoute, "invalid_arguments", fingerprint, "Usa un color #RRGGBB.");

            payload.TryGetValue("use_current_selection", out var selectionArg);
            payload.TryGetValue("path_ids", out var pathsArg);
            payload.TryGetValue("item_name", out var nameArg);
            payload.TryGetValue("dry_run", out var dryRunArg);
            var useSelection = selectionArg is bool selected && selected;
            var paths = pathsArg as List<object>;
            var name = (nameArg as string)?.Trim();
            var reference = Json.Str(payload, "result_ref");
            var dryRun = !(dryRunArg is bool applyFlag) || applyFlag;
            var selectorCount = (useSelection ? 1 : 0) + (paths == null ? 0 : 1) + (name == null ? 0 : 1) + (reference.Length == 0 ? 0 : 1);
            if ((selectionArg != null && !(selectionArg is bool)) ||
                (dryRunArg != null && !(dryRunArg is bool)) ||
                (payload.ContainsKey("path_ids") && (paths == null || paths.Count == 0)) ||
                (payload.ContainsKey("item_name") && string.IsNullOrEmpty(name)) ||
                (payload.ContainsKey("result_ref") && reference.Length == 0) || selectorCount != 1)
            {
                return Refusal(ItemColorRoute, "invalid_arguments", fingerprint,
                    "Indica exactamente uno de use_current_selection, path_ids, item_name o result_ref.");
            }

            var key = Json.Str(payload, "idempotency_key");
            if (!dryRun && IdempotencyLedger.TryGet(key, ItemColorRoute, fingerprint, out var cached))
                return cached;
            try { ModelRevision.ValidateReference(queries.Revision, doc, new SectionArguments(payload)); }
            catch (SectionException error) { return Refusal(ItemColorRoute, error.Code, fingerprint, error.Message); }

            List<ModelItem> targets;
            if (useSelection)
            {
                targets = doc.CurrentSelection.SelectedItems.Distinct().ToList();
                if (targets.Count == 0)
                    return Refusal(ItemColorRoute, "empty_selection", fingerprint, "Selecciona un elemento en Navisworks.");
            }
            else if (reference.Length != 0)
            {
                try
                {
                    var context = new SpatialService.QueryContext(queries, new SectionArguments(payload), null);
                    targets = queries.ResolveResult(reference, context.Fingerprint, context.Revision, context.Check)
                        .Select(context.Resolve).ToList();
                    if (targets.Count == 0) throw new SectionException("empty_selection", "The result contains no items.");
                }
                catch (SectionException error) { return Refusal(ItemColorRoute, error.Code, fingerprint, error.Message); }
            }
            else if (paths != null)
            {
                if (paths.Any(path => !(path is string text) || !Regex.IsMatch(text, @"\A[0-9]+(?:/[0-9]+)*\z")))
                    return Refusal(ItemColorRoute, "invalid_arguments", fingerprint, "Usa los path_ids del modelo activo.");

                targets = new List<ModelItem>();
                var unresolved = new List<string>();
                foreach (var path in paths.Cast<string>().Distinct(StringComparer.Ordinal))
                {
                    var item = NavisContext.Resolve(doc, path);
                    if (item == null) unresolved.Add(path);
                    else targets.Add(item);
                }
                if (unresolved.Count > 0)
                {
                    var result = Refusal(ItemColorRoute, "unresolved_paths", fingerprint,
                        "Uno o más path_ids no existen en el modelo activo.");
                    result["unresolved_path_ids"] = unresolved;
                    return result;
                }
                targets = targets.Distinct().ToList();
            }
            else
            {
                targets = new List<ModelItem>();
                var timer = Stopwatch.StartNew();
                var items = doc.Models.SelectMany(model => model.RootItem.DescendantsAndSelf);
                foreach (var item in items)
                {
                    if (timer.Elapsed >= TimeSpan.FromSeconds(10))
                        return Refusal(ItemColorRoute, "name_search_incomplete", fingerprint,
                            "No se pudo completar la búsqueda por nombre. Usa la selección o los path_ids.");
                    if (!string.Equals(item.DisplayName, name, StringComparison.OrdinalIgnoreCase)) continue;
                    targets.Add(item);
                    if (targets.Count > NameCandidateLimit) break;
                }
                if (targets.Count == 0)
                    return Refusal(ItemColorRoute, "item_not_found", fingerprint, "No hay elementos con ese nombre exacto.");
                if (targets.Count > 1)
                {
                    var result = Refusal(ItemColorRoute, "ambiguous_item_name", fingerprint,
                        "Varios elementos tienen ese nombre. Elige por path_id.");
                    result["candidates"] = targets.Take(NameCandidateLimit).Select(item => DescribeColorTarget(doc, item)).ToList();
                    result["candidates_truncated"] = targets.Count > NameCandidateLimit;
                    return result;
                }
            }

            var described = targets.Select(item => DescribeColorTarget(doc, item)).ToList();
            var targetPaths = described.Select(item => (string)item["path_id"]).ToList();
            if (targetPaths.Any(string.IsNullOrEmpty))
                return Refusal(ItemColorRoute, "unresolved_paths", fingerprint,
                    "No se pudo identificar un elemento en el árbol del modelo activo.");

            var emptyPaths = targets.Where(item => !item.HasGeometry && item.FindFirstGeometry() == null)
                .Select(item => NavisContext.PathId(doc, item)).ToList();
            if (emptyPaths.Count > 0)
            {
                var result = Refusal(ItemColorRoute, "no_geometry", fingerprint,
                    "Uno o más elementos indicados no contienen geometría.");
                result["path_ids_without_geometry"] = emptyPaths;
                return result;
            }

            var geometry = new ModelItemCollection();
            var visited = new HashSet<ModelItem>();
            var pending = new Stack<ModelItem>(targets);
            while (pending.Count > 0)
            {
                var item = pending.Pop();
                if (!visited.Add(item)) continue;
                if (item.HasGeometry) geometry.Add(item);
                foreach (var child in item.Children) pending.Push(child);
            }
            var body = new Dictionary<string, object>
            {
                ["action"] = "color_items",
                ["color"] = colorText.ToUpperInvariant(),
                ["path_ids"] = targetPaths,
                ["targets"] = described,
                ["geometry_count"] = geometry.Count
            };
            if (dryRun)
                return Sealed(ItemColorRoute, payload, body, geometry.Count, 0, 0,
                    VerificationSources.NotApplicable, dryRun: true);

            var rgb = int.Parse(colorText.Substring(1), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            var color = Color.FromByteRGB((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb);
            var operationId = AppearanceLedger.NewOperationId();
            var ledger = AppearanceLedger.Remember(operationId, fingerprint,
                geometry.Select(item => CaptureAppearance(doc, item)));

            doc.Models.OverridePermanentColor(geometry, color);
            var verified = geometry.Count(item => Matches(item, color, -1.0, 0.5 / 255.0));
            body["appearance_operation_id"] = operationId;
            body["restore"] = ledger.Describe();
            var response = Sealed(ItemColorRoute, payload, body, geometry.Count, geometry.Count, verified,
                VerificationSources.AppearanceOverrideReread,
                warnings: verified == geometry.Count ? null : new[] { "Parte de la geometría no devolvió el color solicitado." });
            IdempotencyLedger.Remember(key, response);
            return response;
        }

        private static Dictionary<string, object> DescribeColorTarget(Document doc, ModelItem item)
        {
            var path = NavisContext.PathId(doc, item);
            return new Dictionary<string, object>
            {
                ["path_id"] = path,
                ["display_name"] = item.DisplayName ?? string.Empty,
                ["parent_name"] = item.Parent?.DisplayName ?? string.Empty,
                ["source_model"] = NavisContext.SourceFileOf(item, doc, NavisContext.ModelIndexFromPath(path))
            };
        }
    }
}
