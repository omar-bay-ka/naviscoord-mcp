using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal static partial class VisibilityTargets
    {
        internal sealed class Result
        {
            public readonly HashSet<int> Items = new HashSet<int>();
            public readonly Dictionary<string, object> Details = new Dictionary<string, object>();
            public object Evidence;
        }

        private static Guid GuidValue(SectionArguments args, string key)
        {
            if (Guid.TryParse(args.Text(key), out var guid) && guid != Guid.Empty) return guid;
            throw SectionArguments.Invalid(key, "a saved item GUID");
        }

        internal static string[] Strings(SectionArguments args, string key, int min, int max)
            => args.Array(key, min, max).Select(x => SectionArguments.String(x, key)).ToArray();

        internal static int[] Paths(VisibilityModel model, SectionArguments args, int limit)
        {
            var paths = Strings(args, "path_ids", 1, limit).Distinct(StringComparer.Ordinal).ToArray();
            var indices = paths.Select(path => model.Index(NavisContext.Resolve(model.Document, path))).ToArray();
            var unresolved = paths.Where((path, i) => indices[i] < 0).Take(64).ToArray();
            if (unresolved.Length != 0)
                throw new SectionException("unresolved_paths", "Some item paths do not resolve in the active document.",
                    new Dictionary<string, object> { ["unresolved_path_ids"] = unresolved });
            return indices.Distinct().ToArray();
        }

        internal static Result Selector(VisibilityModel model, SectionArguments args, bool filters)
        {
            var kind = args.Choice("kind", "", "paths", "current_selection", "filter");
            var result = new Result();
            switch (kind)
            {
                case "paths":
                    args.Keys("kind", "path_ids");
                    result.Items.UnionWith(Paths(model, args, 10000));
                    break;
                case "current_selection":
                    args.Keys("kind");
                    Add(model, model.Document.CurrentSelection.SelectedItems, result.Items);
                    break;
                case "filter":
                    if (!filters) throw SectionArguments.Invalid("kind", "paths or current_selection");
                    args.Keys("kind", "filter");
                    return Filter(model, args.Object("filter"));
            }
            result.Details["selector"] = kind;
            return result;
        }

        private static void Add(VisibilityModel model, IEnumerable<ModelItem> items, HashSet<int> into)
        {
            foreach (var item in items)
            {
                var index = model.Index(item);
                if (index < 0)
                    throw new SectionException("unresolved_items", "A target item is detached from the active document.");
                into.Add(index);
            }
        }

        internal static GroupItem Folder(GroupItem root, IEnumerable<string> path)
        {
            var folder = root;
            foreach (var component in path)
            {
                var candidates = folder.Children.OfType<FolderItem>().Where(i => Same(i.DisplayName, component)).ToArray();
                if (candidates.Length != 1)
                    throw new SectionException(candidates.Length == 0 ? "folder_not_found" : "ambiguous_folder",
                        $"Folder '{component}' must identify one child folder.");
                folder = candidates[0];
            }
            return folder;
        }

        internal static bool Same(string a, string b) => string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

        internal static Result Sets(VisibilityModel model, SectionArguments args, Action checkpoint = null)
        {
            var result = new Result();
            var summaries = new List<object>();
            var membership = new List<object>();
            var resolved = new HashSet<Guid>();
            foreach (var raw in args.Array("sets", 1, 64))
            {
                var reference = SectionArguments.Object(raw, "sets");
                var set = ResolveSet(model.Document, reference);
                if (!resolved.Add(set.Guid)) continue;
                var members = new HashSet<int>();
                if (checkpoint != null && set.HasSearch)
                    {
                        foreach (var item in set.Search.FindIncremental(model.Document, false))
                        {
                            checkpoint();
                            var index = model.Index(item);
                            if (index < 0) throw new SectionException("unresolved_items", "A search set member is detached.");
                            members.Add(index);
                        }
                    }
                    else Add(model, set.GetSelectedItems(model.Document), members);
                    checkpoint?.Invoke();
                membership.Add(new object[] { set.Guid.ToString(), members.OrderBy(i => i).ToArray() });
                summaries.Add(new Dictionary<string, object>
                {
                    ["guid"] = set.Guid.ToString(), ["name"] = set.DisplayName,
                    ["kind"] = set.HasSearch ? "search" : "explicit", ["matched_count"] = members.Count
                });
                result.Items.UnionWith(members);
            }
            result.Details["sets"] = summaries;
            result.Evidence = membership;
            return result;
        }

        internal static SelectionSet ResolveSet(Document doc, SectionArguments reference)
        {
            SelectionSet set;
            if (reference.Has("guid"))
            {
                reference.Keys("guid");
                set = LiveModelTargets.Set(doc, GuidValue(reference, "guid"));
            }
            else
            {
                reference.Keys("folder_path", "name");
                var path = reference.Has("folder_path") ? Strings(reference, "folder_path", 0, 32) : Array.Empty<string>();
                var folder = Folder(doc.SelectionSets.RootItem, path);
                var name = reference.Text("name");
                var candidates = folder.Children.OfType<SelectionSet>().Where(s => Same(s.DisplayName, name)).Take(65).ToArray();
                if (candidates.Length > 1)
                    throw new SectionException("ambiguous_set", "Multiple saved sets have that name.",
                        new Dictionary<string, object> { ["candidate_guids"] = candidates.Take(64).Select(s => s.Guid.ToString()).ToArray() });
                set = candidates.SingleOrDefault();
            }
            return set ?? throw new SectionException("set_not_found", "The saved set was not found in the active document.");
        }

        internal static Result Clash(VisibilityModel model, SectionArguments args)
        {
            var reference = args.Object("clash");
            reference.Keys("guid", "name", "test_guid");
            if (reference.Has("guid") == reference.Has("name"))
                throw SectionArguments.Invalid("clash", "either a guid or an exact display name");
            var tests = model.Document.GetClash()?.TestsData;
            if (tests == null) throw new SectionException("clash_unavailable", "Clash Detective is unavailable in this document.");
            Guid? testFilter = reference.Has("test_guid") ? (Guid?)GuidValue(reference, "test_guid") : null;
            SavedItem clash;
            if (reference.Has("guid"))
            {
                clash = tests.ResolveGuid(GuidValue(reference, "guid"));
            }
            else
            {
                var name = reference.Text("name");
                var candidates = tests.Tests.OfType<ClashTest>().Where(t => !testFilter.HasValue || testFilter == t.Guid)
                    .SelectMany(ClashItems).Where(c => Same(c.DisplayName, name)).Take(65).ToArray();
                if (candidates.Length > 1)
                    throw new SectionException("ambiguous_clash", "The display name matches more than one clash or group.",
                        new Dictionary<string, object> { ["candidates"] = candidates.Take(64).Select(ClashIdentity).ToArray() });
                clash = candidates.SingleOrDefault();
            }
            if (!(clash is ClashResult) && !(clash is ClashResultGroup) ||
                testFilter.HasValue && OwningTest(clash)?.Guid != testFilter)
                throw new SectionException("clash_not_found", "The requested clash or group was not found in the specified test scope.");
            var results = Router.EnumerateResults(clash).ToArray();
            var result = new Result();
            Add(model, results.SelectMany(c => new[] { c.Item1 ?? c.CompositeItem1, c.Item2 ?? c.CompositeItem2 }), result.Items);
            result.Details["clash"] = ClashIdentity(clash);
            result.Details["clash_result_count"] = results.Length;
            result.Evidence = new object[] { result.Details["clash"], results.Select(i => i.Guid.ToString()).OrderBy(g => g).ToArray() };
            return result;
        }

        private static IEnumerable<SavedItem> ClashItems(GroupItem folder)
        {
            foreach (var child in folder.Children)
            {
                if (child is ClashResult || child is ClashResultGroup) yield return child;
                if (child is GroupItem group)
                    foreach (var item in ClashItems(group)) yield return item;
            }
        }

        private static ClashTest OwningTest(SavedItem item)
        {
            for (var p = item?.Parent; p != null; p = p.Parent)
                if (p is ClashTest test) return test;
            return null;
        }

        private static Dictionary<string, object> ClashIdentity(SavedItem item)
        {
            var test = OwningTest(item);
            return new Dictionary<string, object>
            {
                ["guid"] = item.Guid.ToString(), ["name"] = item.DisplayName,
                ["test_guid"] = test?.Guid.ToString(), ["test_name"] = test?.DisplayName
            };
        }
    }
}
