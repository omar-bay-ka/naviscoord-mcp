using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class InterrogationScope
    {
        internal const int MaxItems = 10000;
        internal const int MaxDepth = 128;
        internal readonly SortedDictionary<string, ModelItem> Items =
            new SortedDictionary<string, ModelItem>(SelectionHierarchy.PathOrder);
        internal readonly string Kind, Granularity;
        internal readonly string ResultRef;
        internal int Inputs, Duplicates, Unmapped;
        internal bool Truncated;

        internal InterrogationScope(Document doc, SectionArguments request, ModelQueryService queries,
            string fingerprint, string revision, Action check)
        {
            var scope = request.Has("scope") ? request.Object("scope") : new SectionArguments(new Dictionary<string, object>());
            Kind = scope.Choice("kind", "current_selection", "current_selection", "paths", "saved_sets", "sources", "result", "federation");
            var location = scope.Choice("location", Kind == "sources" || Kind == "federation" ? "self_and_descendants" : "self",
                "self", "children", "descendants", "self_and_descendants");
            var visibleOnly = scope.Boolean("visible_only", false);
            IEnumerable<(ModelItem Item, string Path)> roots;
            var defaultGranularity = "node";
            var common = new[] { "kind", "location", "visible_only" };
            switch (Kind)
            {
                case "paths":
                    scope.Keys(common.Concat(new[] { "path_ids" }).ToArray());
                    if (request.Text("expected_document_fingerprint", "") != fingerprint ||
                        request.Text("expected_model_revision", "") != revision)
                        throw new SectionException("model_revision_changed", "Paths require the matching document fingerprint and model revision.");
                    roots = Resolve(doc, VisibilityTargets.Strings(scope, "path_ids", 1, MaxItems), check);
                    break;
                case "result":
                    scope.Keys(common.Concat(new[] { "result_ref" }).ToArray());
                    if (visibleOnly || location != "self") throw SectionArguments.Invalid("scope", "the exact retained result");
                    ResultRef = scope.Text("result_ref");
                    var paths = queries.ResolveResult(ResultRef, fingerprint, revision, out _, out defaultGranularity, check);
                    roots = Resolve(doc, paths, check);
                    break;
                case "saved_sets":
                    scope.Keys(common.Concat(new[] { "sets" }).ToArray());
                    roots = SetItems(doc, scope, check).Select(item => (item, (string)null));
                    break;
                case "sources":
                    scope.Keys(common.Concat(new[] { "model_indices", "source_names" }).ToArray());
                    roots = Sources(doc, scope).Select(item => (item, (string)null));
                    break;
                case "federation":
                    scope.Keys(common);
                    roots = doc.Models.Select(model => (model.RootItem, (string)null));
                    break;
                default:
                    scope.Keys(common);
                    roots = doc.CurrentSelection.SelectedItems.Select(item => (item, (string)null));
                    break;
            }

            Granularity = ModelQueryScope.Granularity(request, defaultGranularity);
            var inputPaths = new HashSet<string>(StringComparer.Ordinal);
            foreach (var root in roots)
            {
                check();
                var rootPath = root.Path ?? Path(doc, root.Item, check);
                if (!Scan(root.Item, rootPath, 0)) break;
                if (location == "self") continue;
                foreach (var node in Descendants(root.Item, rootPath, location == "children" ? 1 : MaxDepth, check))
                {
                    if (!Scan(node.Item, node.Path, node.Depth)) break;
                }
                if (Truncated) break;
            }

            bool Scan(ModelItem item, string path, int depth)
            {
                if (Inputs == MaxItems) { Truncated = true; return false; }
                Inputs++;
                if (depth == MaxDepth && location != "children" && item.Children.Any())
                    throw new SectionException("hierarchy_limit", "Scope reached the maximum model hierarchy depth.");
                if (depth == 0 && location != "self" && location != "self_and_descendants") return true;
                if (!inputPaths.Add(path)) { Duplicates++; return true; }
                if (visibleOnly && Hidden(doc, item, check)) return true;
                var representative = Representative(item, Granularity, check);
                if (representative == null) { Unmapped++; return true; }
                var key = Equals(item, representative) ? path : Path(doc, representative, check);
                if (Items.ContainsKey(key)) Duplicates++;
                else Items[key] = representative;
                return true;
            }
        }

        internal static string Path(Document doc, ModelItem item, Action check = null)
        {
            if (check != null)
            {
                var depth = 0;
                for (var parent = item?.Parent; parent != null; parent = parent.Parent)
                {
                    check();
                    if (++depth > MaxDepth) throw new SectionException("hierarchy_limit", "The model hierarchy is too deep.");
                }
            }
            var path = NavisContext.PathId(doc, item, check);
            if (string.IsNullOrEmpty(path))
                throw new SectionException("unresolved_items", "A live item has no canonical path.");
            return path;
        }

        private static IEnumerable<(ModelItem Item, string Path)> Resolve(Document doc, IEnumerable<string> paths, Action check)
        {
            foreach (var path in paths)
            {
                check();
                var segments = path.Split('/');
                if (segments.Length > MaxDepth + 1 || segments.Any(segment =>
                    !int.TryParse(segment, NumberStyles.None, CultureInfo.InvariantCulture, out var ordinal) ||
                    ordinal.ToString(CultureInfo.InvariantCulture) != segment))
                    throw SectionArguments.Invalid("path_ids", "canonical numeric paths within the hierarchy depth limit");
                // Walk the native collection directly. The caller already has a canonical index path.
                var item = NavisContext.Resolve(doc, path);
                if (item == null)
                    throw new SectionException("unresolved_items", "A path no longer resolves in this document.",
                        new Dictionary<string, object> { ["unresolved_path_ids"] = new[] { path } });
                yield return (item, path);
            }
        }

        private static IEnumerable<ModelItem> SetItems(Document doc, SectionArguments scope, Action check)
        {
            foreach (var raw in scope.Array("sets", 1, 64))
            {
                check();
                var set = VisibilityTargets.ResolveSet(doc, SectionArguments.Object(raw, "sets"));
                var items = set.HasSearch ? (IEnumerable<ModelItem>)set.Search.FindIncremental(doc, false) : set.GetSelectedItems(doc);
                foreach (var item in items) { check(); yield return item; }
            }
        }

        private static IEnumerable<ModelItem> Sources(Document doc, SectionArguments scope)
        {
            if (scope.Has("model_indices") == scope.Has("source_names"))
                throw SectionArguments.Invalid("scope", "model_indices or source_names");
            if (scope.Has("model_indices"))
                return scope.Array("model_indices", 1, 1024)
                    .Select(value => doc.Models[SectionArguments.Integer(value, "model_indices", 0, doc.Models.Count - 1)].RootItem);
            return VisibilityTargets.Strings(scope, "source_names", 1, 1024).Select(name =>
            {
                var matches = Enumerable.Range(0, doc.Models.Count).Where(i => VisibilityTargets.Same(SourceName(doc.Models[i]), name)).ToArray();
                if (matches.Length != 1)
                    throw new SectionException(matches.Length == 0 ? "source_not_found" : "ambiguous_source_model",
                        "Use a source name that identifies one appended model or supply its model index.",
                        new Dictionary<string, object> { ["candidate_model_indices"] = matches.Take(64).ToArray() });
                return doc.Models[matches[0]].RootItem;
            });
        }

        internal static string SourceName(Model model) => System.IO.Path.GetFileName(
            string.IsNullOrWhiteSpace(model.SourceFileName) ? model.FileName : model.SourceFileName) ?? "";

        internal static bool Hidden(Document doc, ModelItem node, Action check) =>
            Ancestors(node, true, check).Any(item => LiveModelTargets.Hidden(doc, item));

        internal static IEnumerable<ModelItem> Ancestors(ModelItem node, bool self, Action check)
        {
            var depth = 0;
            for (var current = self ? node : node.Parent; current != null; current = current.Parent)
            {
                check();
                if (++depth > MaxDepth + 1) throw new SectionException("hierarchy_limit", "The model hierarchy is too deep.");
                yield return current;
            }
        }

        private static ModelItem Representative(ModelItem item, string granularity, Action check)
        {
            if (granularity == "node") return item;
            if (granularity == "geometry") return item.HasGeometry ? item : null;
            var chain = Ancestors(item, true, check);
            if (granularity == "source_root") return chain.Last();
            return chain.FirstOrDefault(current => current.Parent != null && ModelQueryScope.IsRepresentative(current, granularity));
        }

        private static IEnumerable<(ModelItem Item, string Path, int Depth)> Children(ModelItem item, string path, int depth)
        {
            var index = 0;
            foreach (var child in item.Children)
                yield return (child, path + "/" + (index++).ToString(CultureInfo.InvariantCulture), depth);
        }

        internal static IEnumerable<(ModelItem Item, string Path, int Depth)> Descendants(
            ModelItem item, string path, int maxDepth, Action check)
        {
            var stack = new Stack<IEnumerator<(ModelItem Item, string Path, int Depth)>>();
            stack.Push(Children(item, path, 1).GetEnumerator());
            try
            {
                while (stack.Count != 0)
                {
                    check();
                    var iterator = stack.Peek();
                    if (!iterator.MoveNext()) { stack.Pop().Dispose(); continue; }
                    var node = iterator.Current;
                    yield return node;
                    if (node.Depth < maxDepth)
                        stack.Push(Children(node.Item, node.Path, node.Depth + 1).GetEnumerator());
                }
            }
            finally { while (stack.Count != 0) stack.Pop().Dispose(); }
        }
    }
}
