using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;
using Autodesk.Navisworks.Api.Timeliner;

namespace NavisCoord
{
    internal sealed class SavedSetService
    {
        private const string EvaluateRoute = "sets/evaluate";
        private readonly ModelQueryService _queries;
        private readonly Dictionary<string, Plan> _plans = new Dictionary<string, Plan>();

        private sealed class Plan
        {
            internal string Route, Fingerprint, Revision, Signature;
            internal long Sets;
            internal DateTime Expires;
            internal Dictionary<string, object> Request;
        }

        private sealed class Change : IDisposable
        {
            internal SavedItem Item, Draft;
            internal GroupItem Parent, Destination;
            internal string Operation, Name;
            internal string[] Members, Dependencies = Array.Empty<string>();
            internal Guid[] Affected = Array.Empty<Guid>();
            internal bool NoChange, Acknowledged;
            public void Dispose() { Draft?.Dispose(); }
        }

        public SavedSetService(ModelQueryService queries) { _queries = queries; }
        private static readonly Lazy<bool> ReplacementProfile = new Lazy<bool>(() =>
        {
            var assembly = typeof(SelectionSet).Assembly;
            return assembly.GetName().Version.Major == 23 &&
                FileVersionInfo.GetVersionInfo(assembly.Location).FileVersion == "23.3.1460.83";
        });

        internal static bool VerifiedReplacement => ReplacementProfile.Value;

        internal static string Kind(SavedItem item)
        {
            if (item is FolderItem) return "folder";
            if (!(item is SelectionSet set)) return "unknown";
            if (set.HasSearch) return "search";
            if (set.HasExplicitModelItems) return "explicit";
            return "unknown";
        }

        internal static IEnumerable<SavedItem> Descendants(GroupItem root)
        {
            var pending = new Stack<SavedItem>(root.Children.Reverse());
            while (pending.Count != 0)
            {
                var item = pending.Pop();
                yield return item;
                if (item is GroupItem group)
                    foreach (var child in group.Children.Reverse()) pending.Push(child);
            }
        }

        internal Dictionary<string, object> Read(string route, Dictionary<string, object> payload, JobManager.Job job = null)
        {
            try
            {
                var args = new SectionArguments(payload);
                var context = new SpatialService.QueryContext(_queries, args, job);
                var limit = args.Int("limit", 1, 200, 50);
                if (args.Has("cursor"))
                {
                    args.Keys("cursor", "limit");
                    return context.Continue(route, args, limit);
                }
                context.Dependencies.Sets = _queries.Revision.Sets;
                var metadata = new Dictionary<string, object> { ["captured_at"] = DateTime.UtcNow.ToString("o"),
                    ["sets_revision"] = context.Revision + ":" + _queries.Revision.Sets.ToString(CultureInfo.InvariantCulture),
                    ["warnings"] = Array.Empty<string>() };
                if (route == "sets/catalog")
                {
                    args.Keys("name", "folder", "kind", "limit", "expected_document_fingerprint");
                    var root = context.Document.SelectionSets.RootItem;
                    var folder = args.Has("folder") ? Resolve(context.Document, args.Object("folder")) as FolderItem : null;
                    if (args.Has("folder") && folder == null)
                        throw new SectionException("invalid_set_kind", "The folder filter must reference a folder.");
                    var kind = args.Choice("kind", "all", "all", "explicit", "search", "folder", "unknown");
                    var name = args.Text("name", "");
                    var entries = new List<Dictionary<string, object>>();
                    foreach (var item in Descendants((GroupItem)folder ?? root))
                    {
                        context.Check();
                        if (kind != "all" && Kind(item) != kind || item.DisplayName.IndexOf(name, StringComparison.OrdinalIgnoreCase) < 0) continue;
                        entries.Add(Describe(item));
                    }
                    return CatalogPage(context.Publish(route, "node", entries, limit, metadata, false));
                }

                args.Keys("set_ref", "limit", "where", "case_sensitive", "expected_document_fingerprint");
                if (route == "sets/get" && (args.Has("where") || args.Has("case_sensitive")))
                    throw SectionArguments.Invalid("where", "an evaluation filter on sets/evaluate");
                var reference = args.Object("set_ref");
                var saved = Resolve(context.Document, reference);
                metadata["set"] = Describe(saved);
                if (route == "sets/get")
                {
                    metadata["comments"] = saved.Comments.Select(comment => comment.Body).Take(200).ToArray();
                    if (saved is SelectionSet search && search.HasSearch)
                    {
                        metadata["definition"] = NativeSetSearch.Describe(search.Search, context);
                        return context.Publish(route, "node", new List<Dictionary<string, object>>(), limit, metadata, false);
                    }
                    if (!(saved is SelectionSet explicitSet) || !explicitSet.HasExplicitModelItems)
                        return context.Publish(route, "node", new List<Dictionary<string, object>>(), limit, metadata, false);
                }
                if (!(saved is SelectionSet set))
                    throw new SectionException("invalid_set_kind", "A saved set is required for evaluation.");

                job?.Phasing("Evaluating saved membership on the Navisworks UI thread.");
                Func<SpatialService.QueryContext, string[]> membership;
                var guid = set.Guid;
                if (args.Has("where"))
                {
                    var filtered = new Dictionary<string, object>(payload)
                    {
                        ["scope"] = new Dictionary<string, object> { ["kind"] = "saved_sets", ["location"] = "self",
                            ["sets"] = new List<object> { new Dictionary<string, object> { ["guid"] = set.Guid.ToString() } } }
                    };
                    membership = live => live.Candidates(new SectionArguments(filtered), "node");
                }
                else
                {
                    membership = live =>
                    {
                        var current = LiveModelTargets.Set(live.Document, guid) ??
                            throw new SectionException("search_scope_changed", "The evaluated set was removed.");
                        IEnumerable<ModelItem> members = route == "sets/get" ? (IEnumerable<ModelItem>)current.ExplicitModelItems : live.Members(current);
                        return members.Select(live.Path).Distinct(StringComparer.Ordinal).Take(ModelQueryService.MaxMatches + 1).ToArray();
                    };
                }
                var paths = membership(context).OrderBy(path => path, StringComparer.Ordinal).ToArray();
                if (paths.Length > ModelQueryService.MaxMatches)
                    throw new SectionException("search_budget", "The set exceeds the shared path limit.");
                var rows = paths.Select(path =>
                    ModelProperties.Row(context.Document, context.Resolve(path), path)).ToList();
                metadata["evaluated_count"] = rows.Count;
                if (route == EvaluateRoute)
                    context.VerifyOnReuse(paths, live => membership(live).OrderBy(path => path, StringComparer.Ordinal));
                return context.Publish(route, "node", rows, limit, metadata, route == EvaluateRoute);
            }
            catch (SectionException ex) { return SpatialService.Failure(ex); }
            catch (CanceledOperationException) { return SpatialService.Failure(new SectionException("cancelled", "Navisworks cancelled set evaluation.")); }
            catch (Exception ex) when (InterrogationProperties.AccessFailure(ex))
            {
                return SpatialService.Failure(new SectionException("set_membership_unavailable", ex.Message));
            }
        }

        internal static Dictionary<string, object> CatalogPage(Dictionary<string, object> page)
        {
            if (page.TryGetValue("items", out var rows))
            {
                page["sets"] = rows;
                page["count"] = page["total_count"];
                page.Remove("items");
            }
            return page;
        }

        internal Dictionary<string, object> Mutate(string route, Dictionary<string, object> payload, JobManager.Job job = null)
        {
            var refused = WriteHandlers.MutationPreflight(route, payload);
            if (refused != null) return refused;
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            var dryRun = Json.Bool(payload, "dry_run", true);
            try
            {
                var args = new SectionArguments(payload);
                dryRun = args.Boolean("dry_run", true);
                var context = new SpatialService.QueryContext(_queries, args, job);
                foreach (var key in _plans.Where(p => p.Value.Expires <= DateTime.UtcNow ||
                    p.Value.Revision != context.Revision).Select(p => p.Key).ToArray()) _plans.Remove(key);
                if (dryRun)
                {
                    using (var change = Prepare(route, context, args))
                    {
                        var id = Guid.NewGuid().ToString("N");
                        while (_plans.Count >= 16) _plans.Remove(_plans.OrderBy(p => p.Value.Expires).First().Key);
                        _plans.Add(id, new Plan { Route = route, Fingerprint = fingerprint, Revision = context.Revision,
                            Sets = _queries.Revision.Sets, Signature = Signature(change), Request = payload,
                            Expires = DateTime.UtcNow.AddMinutes(10) });
                        return WriteHandlers.Sealed(route, payload, Impact(change, id), 1, 0, 0,
                            VerificationSources.NotApplicable, dryRun: true);
                    }
                }
                args.Keys("dry_run", "plan_id", "expected_document_fingerprint", "idempotency_key", "target_id");
                var planId = args.Text("plan_id");
                var replayKey = context.Revision + "/" + route + "/" + args.Text("idempotency_key");
                if (IdempotencyLedger.TryGet(replayKey, route, fingerprint, out var replay))
                {
                    if (Json.Str(replay, "plan_id") != planId)
                        throw new SectionException("idempotency_conflict", "Use a new key for a different preview.");
                    return replay;
                }
                if (!_plans.TryGetValue(planId, out var plan) || plan.Route != route || plan.Fingerprint != fingerprint ||
                    plan.Revision != context.Revision || plan.Sets != _queries.Revision.Sets)
                    throw new SectionException("set_plan_stale", "Preview the change again against the current saved sets.");
                using (var change = Prepare(route, context, new SectionArguments(plan.Request)))
                {
                    if (Signature(change) != plan.Signature)
                        throw new SectionException("set_plan_stale", "The membership or dependency evidence changed after preview.");
                    if (change.Operation == "delete" && (change.Dependencies.Length > 0 || !change.Acknowledged))
                        throw new SectionException("set_delete_blocked", "Resolve known dependencies and acknowledge unverified external dependencies in the preview.");
                    if (change.Operation == "update" && !change.NoChange && !VerifiedReplacement)
                        throw new SectionException("migration_capability_unverified", "Identity-preserving saved-set replacement has not been verified on this host.");
                    _queries.ValidateDependencies(context.Document, context.Dependencies, context.Check);
                    context.Check();
                    var body = Impact(change, planId);
                    Dictionary<string, object> result;
                    try
                    {
                        var item = Apply(context, change);
                        if (item != null) body["set"] = Describe(item);
                        result = WriteHandlers.Sealed(route, payload, body, change.NoChange ? 0 : 1,
                            change.NoChange ? 0 : 1, change.NoChange ? 0 : 1,
                            VerificationSources.SavedItemReread, preserved: change.NoChange ? 1 : 0);
                    }
                    catch (Exception ex)
                    {
                        body["outcome_uncertain"] = true;
                        try
                        {
                            var sets = context.Document.SelectionSets;
                            body["reread_present_guids"] = change.Affected.Take(200)
                                .Where(guid => sets.ResolveGuid(guid) != null).Select(guid => guid.ToString()).ToArray();
                        }
                        catch (Exception error) when (InterrogationProperties.AccessFailure(error)) { body["reread_unavailable"] = true; }
                        result = WriteHandlers.Refusal(route, "set_write_unverified", fingerprint, ex.Message);
                        foreach (var field in body) result[field.Key] = field.Value;
                    }
                    IdempotencyLedger.Remember(replayKey, result);
                    _plans.Remove(planId);
                    return result;
                }
            }
            catch (SectionException ex)
            {
                var result = WriteHandlers.Refusal(route, ex.Code, fingerprint, ex.Message);
                result["dry_run"] = dryRun;
                return result;
            }
            catch (CanceledOperationException)
            {
                return WriteHandlers.Refusal(route, "cancelled", fingerprint, "Navisworks cancelled set validation.");
            }
            catch (Exception ex) when (InterrogationProperties.AccessFailure(ex))
            {
                var result = WriteHandlers.Refusal(route, "set_validation_failed", fingerprint, ex.Message);
                result["dry_run"] = dryRun;
                return result;
            }
        }

        private Change Prepare(string route, SpatialService.QueryContext context, SectionArguments args)
        {
            var common = new[] { "dry_run", "expected_document_fingerprint", "expected_model_revision", "target_id" };
            var change = new Change();
            try
            {
                var doc = context.Document;
                var root = doc.SelectionSets.RootItem;
                if (route == "sets/create")
                {
                    args.Keys(common.Concat(new[] { "name", "parent_guid", "definition", "allow_empty" }).ToArray());
                    change.Operation = "create";
                    change.Destination = Destination(doc, args);
                    change.Name = args.Text("name");
                    EnsureName(change.Destination, change.Name);
                    var definition = args.Object("definition");
                    switch (definition.Choice("kind", "", "folder", "search", "explicit"))
                    {
                        case "folder":
                            definition.Keys("kind");
                            change.Draft = new FolderItem();
                            break;
                        case "search":
                            using (var search = NativeSetSearch.Build(context, definition)) change.Draft = new SelectionSet(search);
                            break;
                        default:
                            definition.Keys("kind", "items");
                            change.Members = context.ResolveItems(definition.Object("items"), args, ModelQueryService.MaxMatches);
                            EnsureNonempty(change.Members, args);
                            using (var items = Collection(context, change.Members))
                                change.Draft = new SelectionSet(items);
                            break;
                    }
                    change.Draft.DisplayName = change.Name;
                    return change;
                }

                var reference = args.Object("set_ref");
                reference.Keys("guid");
                change.Item = Resolve(doc, reference);
                change.Parent = change.Item.Parent as GroupItem ?? root;
                change.Affected = new[] { change.Item.Guid };
                change.Name = change.Item.DisplayName;
                switch (route)
                {
                    case "sets/update":
                        args.Keys(common.Concat(new[] { "set_ref", "change", "allow_empty" }).ToArray());
                        change.Operation = "update";
                        if (!(change.Item is SelectionSet set))
                            throw new SectionException("invalid_set_kind", "Only explicit and search sets support content changes.");
                        var edit = args.Object("change");
                        var kind = edit.Choice("kind", "", "replace_members", "add_members", "remove_members", "replace_search");
                        change.Draft = set.CreateCopy();
                        var draft = (SelectionSet)change.Draft;
                        if (kind == "replace_search")
                        {
                            edit.Keys("kind", "definition");
                            if (!set.HasSearch) throw new SectionException("invalid_set_kind", "The saved set is not a native search.");
                            using (var search = NativeSetSearch.Build(context, edit.Object("definition"))) draft.CopyFrom(search);
                        }
                        else
                        {
                            edit.Keys("kind", "items");
                            if (!set.HasExplicitModelItems) throw new SectionException("invalid_set_kind", "The saved set is not explicit.");
                            var paths = context.ResolveItems(edit.Object("items"), args, ModelQueryService.MaxMatches);
                            var existing = new HashSet<string>(set.ExplicitModelItems.Select(context.Path), StringComparer.Ordinal);
                            var updated = kind == "replace_members" ? new HashSet<string>(paths, StringComparer.Ordinal) :
                                new HashSet<string>(existing, StringComparer.Ordinal);
                            if (kind == "add_members") updated.UnionWith(paths);
                            if (kind == "remove_members") updated.ExceptWith(paths);
                            change.NoChange = updated.SetEquals(existing);
                            change.Members = updated.OrderBy(path => path, StringComparer.Ordinal).ToArray();
                            EnsureNonempty(change.Members, args);
                            using (var items = Collection(context, change.Members)) draft.ExplicitModelItems.CopyFrom(items);
                        }
                        draft.Guid = set.Guid;
                        draft.DisplayName = set.DisplayName;
                        draft.Comments.CopyFrom(set.Comments);
                        break;
                    case "sets/organize":
                        args.Keys(common.Concat(new[] { "set_ref", "change" }).ToArray());
                        var organization = args.Object("change");
                        change.Operation = organization.Choice("kind", "", "rename", "move");
                        if (change.Operation == "rename")
                        {
                            organization.Keys("kind", "name");
                            change.Name = organization.Text("name");
                            change.Destination = change.Parent;
                            change.NoChange = change.Name == change.Item.DisplayName;
                        }
                        else
                        {
                            organization.Keys("kind", "parent_guid");
                            change.Destination = Destination(doc, organization);
                            for (SavedItem p = change.Destination; p != null && !Equals(p, root); p = p.Parent)
                                if (p.Guid == change.Item.Guid) throw new SectionException("folder_cycle", "The destination is inside the item being moved.");
                            change.NoChange = Equals(change.Parent, change.Destination);
                        }
                        if (!change.NoChange) EnsureName(change.Destination, change.Name, change.Item.Guid);
                        if (change.Item is GroupItem organized)
                            change.Affected = change.Affected.Concat(ChildIds(organized, context.Check)).ToArray();
                        break;
                    case "sets/delete":
                        args.Keys(common.Concat(new[] { "set_ref", "recursive", "acknowledge_unverified_dependencies" }).ToArray());
                        change.Operation = "delete";
                        change.Acknowledged = args.Boolean("acknowledge_unverified_dependencies", false);
                        if (change.Item is GroupItem group && group.Children.Count > 0)
                        {
                            if (!args.Boolean("recursive", false))
                                throw new SectionException("folder_not_empty", "Preview with recursive=true to include all descendants.");
                            change.Affected = change.Affected.Concat(ChildIds(group, context.Check)).ToArray();
                        }
                        break;
                }
                var impacted = new HashSet<Guid>(change.Affected);
                if (change.Operation == "delete")
                    for (SavedItem p = change.Parent; p != null && !Equals(p, root); p = p.Parent) impacted.Add(p.Guid);
                change.Dependencies = Dependencies(doc, impacted, context.Check);
                return change;
            }
            catch
            {
                change.Dispose();
                throw;
            }
        }

        private static IEnumerable<Guid> ChildIds(GroupItem group, Action check)
        {
            foreach (var child in Descendants(group))
            {
                check();
                yield return child.Guid;
            }
        }

        private static SavedItem Apply(SpatialService.QueryContext context, Change change)
        {
            var sets = context.Document.SelectionSets;
            if (change.NoChange) return change.Item;
            var guid = change.Item?.Guid ?? Guid.Empty;
            var parent = change.Parent;
            var destinationAtRoot = change.Destination != null && Equals(change.Destination, sets.RootItem);
            var destinationId = destinationAtRoot ? Guid.Empty : change.Destination?.Guid ?? Guid.Empty;
            GroupItem ReadDestination() => destinationAtRoot ? sets.RootItem : sets.ResolveGuid(destinationId) as GroupItem;
            switch (change.Operation)
            {
                case "create":
                    sets.AddCopy(change.Destination, change.Draft);
                    var inserted = ReadDestination()?.Children.SingleOrDefault(item => item.DisplayName == change.Name);
                    if (inserted == null || inserted.Guid == Guid.Empty || !SameContent(inserted, change.Draft))
                        throw new InvalidOperationException("The inserted item does not match the preview.");
                    return inserted;
                case "rename": sets.EditDisplayName(change.Item, change.Name); break;
                case "move": sets.Move(parent, parent.Children.IndexOf(change.Item), change.Destination, change.Destination.Children.Count); break;
                case "update": sets.ReplaceWithCopy(parent, parent.Children.IndexOf(change.Item), change.Draft); break;
                case "delete":
                    if (!sets.Remove(parent, change.Item) || change.Affected.Any(id => sets.ResolveGuid(id) != null))
                        throw new InvalidOperationException("The removed subtree could not be verified.");
                    return null;
            }
            var reread = sets.ResolveGuid(guid);
            if (reread == null || reread.DisplayName != change.Name ||
                change.Destination != null && !Equals(reread.Parent ?? sets.RootItem, ReadDestination()) ||
                change.Draft != null && !SameContent(reread, change.Draft) ||
                !change.Dependencies.SequenceEqual(Dependencies(context.Document, new HashSet<Guid>(change.Affected), () => { })))
                throw new InvalidOperationException("Saved identity, content, location or dependencies failed verification.");
            return reread;
        }

        private static bool SameContent(SavedItem a, SavedItem b) =>
            a is SelectionSet left && b is SelectionSet right ? SelectionSet.ValueEquals(left, right) &&
                left.Comments.Select(comment => (comment.Id, comment.Body, comment.Author, comment.Status))
                    .SequenceEqual(right.Comments.Select(comment => (comment.Id, comment.Body, comment.Author, comment.Status)))
                : Kind(a) == Kind(b);

        private static string[] Dependencies(Document doc, HashSet<Guid> ids, Action check)
        {
            var found = new List<string>();
            var tests = doc.GetClash()?.TestsData?.Tests;
            if (tests != null)
                foreach (var test in tests.OfType<ClashTest>())
                {
                    check();
                    var a = test.SelectionA.Selection;
                    var b = test.SelectionB.Selection;
                    if (a.HasSelectionSources) Scan(a.SelectionSources, "clash:" + test.Guid + ":A");
                    if (b.HasSelectionSources) Scan(b.SelectionSources, "clash:" + test.Guid + ":B");
                }
            var timeline = doc.GetTimeliner();
            if (timeline?.TasksRoot != null)
                foreach (var task in Descendants(timeline.TasksRoot).OfType<TimelinerTask>())
                {
                    check();
                    if (task.Selection.HasSelectionSources) Scan(task.Selection.SelectionSources, "timeliner:" + task.Guid);
                }
            return found.OrderBy(value => value, StringComparer.Ordinal).ToArray();

            void Scan(SelectionSourceCollection sources, string owner)
            {
                if (sources == null) return;
                foreach (var source in sources)
                {
                    check();
                    var item = doc.SelectionSets.ResolveSelectionSource(source);
                    if (item != null && ids.Contains(item.Guid)) found.Add(owner + ":" + item.Guid);
                }
            }
        }

        internal static SavedItem Resolve(Document doc, SectionArguments reference)
        {
            SavedItem item;
            if (reference.Has("guid"))
            {
                reference.Keys("guid");
                item = doc.SelectionSets.ResolveGuid(Id(reference.Text("guid")));
            }
            else
            {
                reference.Keys("name", "folder_path");
                var path = reference.Has("folder_path") ? VisibilityTargets.Strings(reference, "folder_path", 0, 64) : Array.Empty<string>();
                var parent = VisibilityTargets.Folder(doc.SelectionSets.RootItem, path);
                var matches = parent.Children.Where(x => VisibilityTargets.Same(x.DisplayName, reference.Text("name"))).Take(2).ToArray();
                if (matches.Length > 1) throw new SectionException("ambiguous_set", "Use the GUID for an ambiguous saved item.");
                item = matches.SingleOrDefault();
            }
            if (item == null || Equals(item, doc.SelectionSets.RootItem))
                throw new SectionException("set_not_found", "The saved item does not exist in this document.");
            return item;
        }

        private static GroupItem Destination(Document doc, SectionArguments args)
        {
            if (!args.Has("parent_guid") || args.Raw("parent_guid") == null) return doc.SelectionSets.RootItem;
            return doc.SelectionSets.ResolveGuid(Id(args.Text("parent_guid"))) as FolderItem ??
                throw new SectionException("folder_not_found", "The destination must identify a saved folder.");
        }

        private static Guid Id(string value) => Guid.TryParse(value, out var guid) && guid != Guid.Empty
            ? guid : throw SectionArguments.Invalid("guid", "a saved-item GUID");

        private static void EnsureName(GroupItem parent, string name, Guid? except = null)
        {
            if (name.Length > 256) throw SectionArguments.Invalid("name", "up to 256 characters");
            if (parent.Children.Any(x => x.Guid != except && VisibilityTargets.Same(x.DisplayName, name)))
                throw new SectionException("name_conflict", "The destination already contains an item with this name.");
        }

        private static void EnsureNonempty(string[] members, SectionArguments args)
        {
            if (members.Length == 0 && !args.Boolean("allow_empty", false))
                throw new SectionException("empty_set", "Preview with allow_empty=true to save empty membership.");
            if (members.Length > ModelQueryService.MaxMatches)
                throw new SectionException("search_budget", "The membership exceeds the path limit.");
        }

        private static ModelItemCollection Collection(SpatialService.QueryContext context, IEnumerable<string> paths)
        {
            var items = new ModelItemCollection();
            try
            {
                foreach (var path in paths) items.Add(context.Resolve(path));
                return items;
            }
            catch { items.Dispose(); throw; }
        }

        internal static Dictionary<string, object> Describe(SavedItem item)
        {
            var kind = Kind(item);
            var path = Path(item);
            return new Dictionary<string, object> { ["guid"] = item.Guid.ToString(), ["name"] = string.Join("/", path),
                ["display_name"] = item.DisplayName, ["path"] = path, ["kind"] = kind,
                ["parent_guid"] = item.Parent?.Parent == null ? null : item.Parent.Guid.ToString(),
                ["item_count"] = kind == "explicit" ? ((SelectionSet)item).ExplicitModelItems.Count : (int?)null };
        }

        private static string[] Path(SavedItem item)
        {
            var path = new Stack<string>();
            for (var p = item; p?.Parent != null; p = p.Parent) path.Push(p.DisplayName);
            return path.ToArray();
        }

        private static string Signature(Change change) => CanonicalPayload.Hash(new Dictionary<string, object>
        {
            ["name"] = change.Name, ["destination"] = change.Destination?.Guid.ToString(),
            ["affected"] = change.Affected.Select(g => g.ToString()).ToArray(),
            ["members"] = change.Members?.OrderBy(path => path, StringComparer.Ordinal).ToArray(), ["dependencies"] = change.Dependencies
        });

        private static Dictionary<string, object> Impact(Change change, string planId) => new Dictionary<string, object>
        {
            ["plan_id"] = planId, ["name"] = change.Name, ["member_count"] = change.Members?.Length,
            ["affected_count"] = change.Operation == "create" ? 1 : change.Affected.Length,
            ["affected_guids"] = change.Affected.Take(200).Select(id => id.ToString()).ToArray(),
            ["dependencies"] = change.Dependencies.Take(200).ToArray(),
            ["blocking_dependencies"] = change.Operation == "delete" ? change.Dependencies.Length : 0,
            ["dependency_coverage"] = new Dictionary<string, object> { ["clash"] = change.Item == null ? "not_applicable" : "checked",
                ["timeliner"] = change.Item == null ? "not_applicable" : "checked", ["appearance_profiler"] = "unverified" },
            ["acknowledgment_required"] = change.Operation == "delete" && !change.Acknowledged,
            ["destination_path"] = change.Destination == null ? null : Path(change.Destination).Append(change.Name).ToArray(),
            ["replacement_verified"] = change.Operation == "update" ? VerifiedReplacement : (bool?)null
        };
    }
}

