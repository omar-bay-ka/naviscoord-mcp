using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Timeliner;

namespace NavisCoord
{
    internal sealed class TimeLinerService
    {
        internal const string ReadRoute = "timeliner/read";
        internal const string WriteRoute = "timeliner/write";
        internal const string AnimationRoute = "animation/viewpoints";
        private readonly ModelRevision _models;
        private readonly VisualPlans _plans = new VisualPlans();
        private Document _document;
        private DocumentTimeliner _timeLiner;
        private Guid _epoch;
        private long _revision;

        internal TimeLinerService(ModelRevision models) { _models = models; }

        private DocumentTimeliner Bind(Document doc)
        {
            if (!ReferenceEquals(_document, doc))
            {
                if (_timeLiner != null && _document != null && !_document.IsDisposed)
                    _timeLiner.Changed -= Changed;
                _timeLiner = doc.GetTimeliner();
                _document = doc;
                _epoch = Guid.NewGuid();
                _revision = 0;
                if (_timeLiner != null) _timeLiner.Changed += Changed;
            }
            return _timeLiner ?? throw new SectionException("capability_unavailable", "The active document has no TimeLiner document part.");
        }

        private void Changed(object sender, SavedItemChangedEventArgs args) => _revision++;
        private string Revision => _epoch.ToString("N") + ":" + _revision.ToString(CultureInfo.InvariantCulture);
        private static string Id(SavedItem item) => item == null || item.Guid == Guid.Empty ? null : item.Guid.ToString("D");
        private static string Date(DateTime? date) => date?.ToString("o", CultureInfo.InvariantCulture);

        private static string TaskId(TimelinerTask task)
        {
            var guid = Id(task);
            if (guid != null || task?.Parent == null) return guid;
            var indices = new Stack<int>();
            for (SavedItem item = task; item is TimelinerTask && item.Parent != null; item = item.Parent)
                indices.Push(Index(item));
            return "path:" + string.Join("/", indices);
        }

        private static IEnumerable<SavedItem> Walk(GroupItem root)
        {
            var items = new Stack<SavedItem>(root.Children.Reverse());
            while (items.Count > 0)
            {
                var item = items.Pop();
                yield return item;
                if (item is GroupItem group)
                    foreach (var child in group.Children.Reverse()) items.Push(child);
            }
        }

        private static object Reference(SavedItemReference reference) =>
            reference == null || reference.IsNull ? null : new Dictionary<string, object>
            {
                ["document_part_id"] = reference.DocumentPartId, ["saved_item_id"] = reference.SavedItemId,
                ["display"] = reference.DisplayString
            };

        private static Dictionary<string, object> TaskRow(Document doc, TimelinerTask task, bool attachments, Action check)
        {
            var selection = task.Selection;
            var managed = task.User10 != null && task.User10.StartsWith("NavisCoordSource:", StringComparison.Ordinal)
                ? task.User10.Substring("NavisCoordSource:".Length) : null;
            var row = new Dictionary<string, object>
            {
                ["id"] = TaskId(task), ["parent_id"] = TaskId(task.Parent as TimelinerTask), ["name"] = task.DisplayName,
                ["activity_id"] = task.SynchronizationId, ["display_id"] = task.DisplayId,
                ["managed_source"] = managed,
                ["source_name"] = managed ?? task.DataSourceName,
                ["source_root"] = task.IsDataSourceRootTask || managed != null && string.IsNullOrEmpty(task.SynchronizationId),
                ["child_count"] = task.Children.Count, ["task_type"] = task.SimulationTaskTypeName,
                ["active"] = task.IsEnabled, ["planned_enabled"] = task.IsPlannedEnabled, ["actual_enabled"] = task.IsActualEnabled,
                ["planned_start"] = Date(task.PlannedStartDate), ["planned_end"] = Date(task.PlannedEndDate),
                ["actual_start"] = Date(task.ActualStartDate), ["actual_end"] = Date(task.ActualEndDate),
                ["native_status"] = task.TaskStatus.ToString(), ["progress_percent"] = task.ProgressPercent,
                ["material_cost"] = task.MaterialCost, ["labor_cost"] = task.LaborCost, ["equipment_cost"] = task.EquipmentCost,
                ["subcontractor_cost"] = task.SubcontractorCost, ["native_total_cost"] = task.TotalCost,
                ["user_fields"] = new[] { task.User1, task.User2, task.User3, task.User4, task.User5,
                    task.User6, task.User7, task.User8, task.User9, task.User10 },
                ["attachment_kind"] = selection.HasSelectionSources ? "sets" : selection.HasSearch ? "search" :
                    selection.HasExplicitSelection ? "items" : "none",
                ["animation"] = Reference(task.AnimationPath), ["script"] = Reference(task.ScriptPath),
                ["animation_behavior"] = task.AnimationBehavior.ToString()
            };
            if (!attachments) return row;
            var sources = selection.HasSelectionSources ? selection.SelectionSources
                .Select(source => doc.SelectionSets.ResolveSelectionSource(source)).ToArray() : Array.Empty<SavedItem>();
            row["set_ids"] = sources.Select(Id).ToArray();
            row["unresolved_set_count"] = sources.Count(item => item == null);
            var paths = new List<string>();
            var identities = new List<object>();
            var unresolved = 0;
            var capped = false;
            if (!selection.IsClear)
            {
                using (var items = selection.GetSelectedItems(doc))
                    foreach (var item in items)
                    {
                        check();
                        if (paths.Count + unresolved == 250) { capped = true; break; }
                        var path = NavisContext.PathId(doc, item);
                        if (string.IsNullOrEmpty(path)) unresolved++;
                        else
                        {
                            paths.Add(path);
                            var source = doc.Models.ElementAt(NavisContext.ModelIndexFromPath(path));
                            var ids = InterrogationItems.SourceIdentifiers(doc, item, path,
                                Array.Empty<InterrogationProperties.Column>(), check, out var identifierStatus);
                            identities.Add(new Dictionary<string, object>
                            {
                                ["path_id"] = path, ["source_guid"] = source.SourceGuid == Guid.Empty ? null : source.SourceGuid.ToString("D"),
                                ["source_identifiers"] = ids, ["identifier_status"] = identifierStatus
                            });
                        }
                    }
            }
            row["item_paths"] = paths;
            row["item_identities"] = identities;
            row["unresolved_item_count"] = unresolved;
            row["attachments_exhaustive"] = !capped;
            return row;
        }

        private static object Appearance(SimulationStatus status) => status == null ? null : new Dictionary<string, object>
        {
            ["mode"] = status.AppearanceMode.ToString(), ["appearance"] = status.SimulationAppearanceName
        };

        private static object TaskType(SimulationTaskType type) => new Dictionary<string, object>
        {
            ["id"] = Id(type), ["name"] = type.DisplayName, ["initial"] = Appearance(type.SimulationStartStatus),
            ["ongoing"] = Appearance(type.StartStatus), ["completed"] = Appearance(type.EndStatus),
            ["early"] = Appearance(type.UnderrunStatus), ["late"] = Appearance(type.OverrunStatus)
        };

        internal static Dictionary<string, object> Audit(Document doc)
        {
            try
            {
                var timeLiner = doc.GetTimeliner();
                if (timeLiner == null) return new Dictionary<string, object> { ["status"] = "unavailable" };
                var tasks = Walk(timeLiner.TasksRoot).OfType<TimelinerTask>().Take(2001).ToArray();
                var flagged = new List<object>();
                foreach (var task in tasks.Take(2000))
                {
                    var selection = task.Selection;
                    var invalidSets = selection.HasSelectionSources
                        ? selection.SelectionSources.Count(source => doc.SelectionSets.ResolveSelectionSource(source) == null) : 0;
                    var animation = Reference(task.AnimationPath);
                    if (invalidSets > 0 || animation != null)
                        flagged.Add(new Dictionary<string, object> { ["task_id"] = TaskId(task), ["name"] = task.DisplayName,
                            ["unresolved_set_count"] = invalidSets, ["animation_reference"] = animation,
                            ["animation_status"] = animation == null ? null : "unverified" });
                }
                return new Dictionary<string, object>
                {
                    ["status"] = tasks.Length > 2000 ? "partial" : "inspected",
                    ["tasks_inspected"] = Math.Min(tasks.Length, 2000), ["rows"] = flagged.Take(200).ToArray(),
                    ["findings_count"] = flagged.Count, ["explicit_item_rebind"] = "audit_against_prior_capture"
                };
            }
            catch (Exception error)
            {
                return new Dictionary<string, object> { ["status"] = "unverified", ["detail"] = error.Message };
            }
        }

        internal Dictionary<string, object> Read(Dictionary<string, object> payload, JobManager.Job job = null)
        {
            try
            {
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "expected_model_revision", "expected_schedule_revision",
                    "offset", "limit", "include_attachments");
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (args.Text("expected_document_fingerprint") != fingerprint)
                    throw new SectionException("document_changed", "The TimeLiner document changed.");
                ModelRevision.ValidateReference(_models, doc, args);
                var data = Bind(doc);
                var revision = Revision;
                var model = _models.Current(doc);
                if (args.Text("expected_schedule_revision", revision) != revision)
                    throw new SectionException("schedule_revision_changed", "Read the schedule again at its current revision.");
                var check = ModelQueryService.Budget(job);
                var offset = args.Int("offset", 0, int.MaxValue, 0);
                var limit = args.Int("limit", 1, 200, 100);
                var includeAttachments = args.Boolean("include_attachments", false);
                var rows = Walk(data.TasksRoot).OfType<TimelinerTask>().Skip(offset).Take(limit + 1)
                    .Select(task => { check(); return TaskRow(doc, task, includeAttachments, check); }).ToArray();
                var result = new Dictionary<string, object>
                {
                    ["status"] = "completed", ["available"] = true, ["document_fingerprint"] = fingerprint, ["model_revision"] = model,
                    ["schedule_revision"] = revision, ["sets_revision"] = _models.Sets,
                    ["task_count"] = (long)data.TaskTotalTasks(), ["rows"] = rows.Take(limit).ToArray(),
                    ["next_offset"] = rows.Length > limit ? (int?)(offset + limit) : null
                };
                if (offset == 0)
                {
                    result["sources"] = data.DataSources.OfType<TimelinerDataSource>().Select(source => new Dictionary<string, object>
                    {
                        ["id"] = Id(source), ["name"] = source.DisplayName, ["provider_name"] = source.DataSourceProviderName,
                        ["provider_id"] = source.DataSourceProviderId, ["last_sync"] = Date(source.LastSyncTime)
                    }).ToArray();
                    result["task_types"] = data.SimulationTaskTypes.OfType<SimulationTaskType>().Select(TaskType).ToArray();
                    result["appearances"] = data.SimulationAppearances.OfType<SimulationAppearance>().Select(appearance =>
                        new Dictionary<string, object> { ["id"] = Id(appearance), ["name"] = appearance.DisplayName,
                            ["color_rgb"] = new[] { appearance.Color.R, appearance.Color.G, appearance.Color.B },
                            ["transparency"] = appearance.Transparency }).ToArray();
                    result["default_appearance"] = Appearance(data.Settings.DefaultSimulationStatus);
                }
                if (revision != Revision || model != _models.Current(doc) || !Equals(doc, Router.RequireDocument()))
                    throw new SectionException("schedule_revision_changed", "The schedule or model changed during capture.");
                return result;
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        internal static Dictionary<string, object> ViewpointAnimations(Dictionary<string, object> payload)
        {
            try
            {
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("expected_document_fingerprint", "limit", "offset");
                var fingerprint = DocumentContext.Fingerprint(doc);
                if (args.Text("expected_document_fingerprint") != fingerprint)
                    throw new SectionException("document_changed", "The saved viewpoint document changed.");
                var offset = args.Int("offset", 0, int.MaxValue, 0);
                var limit = args.Int("limit", 1, 200, 50);
                var animations = Walk(doc.SavedViewpoints.RootItem).OfType<SavedViewpointAnimation>()
                    .Skip(offset).Take(limit + 1).ToArray();
                return new Dictionary<string, object>
                {
                    ["document_fingerprint"] = fingerprint, ["next_offset"] = animations.Length > limit ? (int?)(offset + limit) : null,
                    ["rows"] = animations.Take(limit).Select(animation => new Dictionary<string, object>
                    {
                        ["id"] = Id(animation), ["name"] = animation.DisplayName, ["kind"] = "native_saved_viewpoint_animation",
                        ["loop"] = animation.Loops, ["smoothing"] = animation.Smoothing.ToString(), ["duration_s"] = null,
                        ["frame_count"] = animation.Children.Count,
                        ["frames"] = animation.Children.Take(100).Select(frame => new Dictionary<string, object>
                        {
                            ["id"] = Id(frame), ["name"] = frame.DisplayName,
                            ["kind"] = frame is SavedViewpointAnimationCut ? "cut" : frame is SavedViewpoint ? "viewpoint" : "other",
                            ["delay_s"] = (frame as SavedViewpointAnimationCut)?.Delay
                        }).ToArray()
                    }).ToArray()
                };
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        private TimelinerTask ResolveTask(DocumentTimeliner data, string id)
        {
            if (Guid.TryParse(id, out var guid) && guid != Guid.Empty)
            {
                var matches = Walk(data.TasksRoot).OfType<TimelinerTask>().Where(task => task.Guid == guid).Take(2).ToArray();
                if (matches.Length == 1) return matches[0];
            }
            if (id.StartsWith("path:", StringComparison.Ordinal))
            {
                var indices = new List<int>();
                foreach (var part in id.Substring("path:".Length).Split('/'))
                {
                    if (indices.Count >= 64 || !int.TryParse(part, NumberStyles.None, CultureInfo.InvariantCulture, out var index))
                        throw SectionArguments.Invalid("task_id", "a valid revision-bound task index path");
                    indices.Add(index);
                }
                var resolved = data.TaskResolveIndexPath(indices);
                if (resolved != null && TaskId(resolved) == id) return resolved;
            }
            throw new SectionException("task_unresolved", "The native task ID is missing or ambiguous.");
        }

        private static int Index(SavedItem task)
        {
            for (var index = 0; index < task.Parent.Children.Count; index++)
                if (Equals(task.Parent.Children[index], task)) return index;
            throw new SectionException("schedule_revision_changed", "The task moved before editing.");
        }

        private static DateTime? ReadDate(SectionArguments args, string key)
        {
            if (args.Raw(key) == null) return null;
            var text = args.Text(key);
            if (DateTime.TryParseExact(text, new[] { "yyyy-MM-dd'T'HH:mm:ss'Z'", "yyyy-MM-dd'T'HH:mm:ss.FFFFFFF'Z'" },
                CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out var utc)) return utc;
            if (DateTime.TryParseExact(text, new[] { "yyyy-MM-dd", "yyyy-MM-dd'T'HH:mm:ss", "yyyy-MM-dd'T'HH:mm:ss.FFFFFFF" },
                CultureInfo.InvariantCulture, DateTimeStyles.None, out var date)) return date;
            throw SectionArguments.Invalid(key, "an ISO TimeLiner date, local date-time, or UTC date-time");
        }

        private static void Fields(TimelinerTask task, DocumentTimeliner data, SectionArguments args)
        {
            args.Keys("name", "task_type", "active", "planned_start", "planned_end", "actual_start", "actual_end",
                "material_cost", "labor_cost", "equipment_cost", "subcontractor_cost");
            if (args.Has("name")) task.DisplayName = args.Text("name");
            if (args.Has("task_type"))
            {
                var type = args.Text("task_type");
                if (data.SimulationTaskTypes.OfType<SimulationTaskType>().Count(item => item.DisplayName == type) != 1)
                    throw new SectionException("task_type_unresolved", "Choose an existing, unambiguous native task type.");
                task.SimulationTaskTypeName = type;
            }
            if (args.Has("active")) task.IsEnabled = args.Boolean("active");
            if (args.Has("planned_start")) task.PlannedStartDate = ReadDate(args, "planned_start");
            if (args.Has("planned_end")) task.PlannedEndDate = ReadDate(args, "planned_end");
            if (args.Has("actual_start")) task.ActualStartDate = ReadDate(args, "actual_start");
            if (args.Has("actual_end")) task.ActualEndDate = ReadDate(args, "actual_end");
            if (task.PlannedStartDate > task.PlannedEndDate || task.ActualStartDate > task.ActualEndDate)
                throw new SectionException("invalid_task_dates", "A task finish must be on or after its start.");
            if (args.Has("planned_start") || args.Has("planned_end"))
                task.IsPlannedEnabled = task.PlannedStartDate.HasValue && task.PlannedEndDate.HasValue;
            if (args.Has("actual_start") || args.Has("actual_end"))
                task.IsActualEnabled = task.ActualStartDate.HasValue && task.ActualEndDate.HasValue;
            if (args.Has("material_cost")) task.MaterialCost = Cost(args, "material_cost");
            if (args.Has("labor_cost")) task.LaborCost = Cost(args, "labor_cost");
            if (args.Has("equipment_cost")) task.EquipmentCost = Cost(args, "equipment_cost");
            if (args.Has("subcontractor_cost")) task.SubcontractorCost = Cost(args, "subcontractor_cost");
        }

        private static double? Cost(SectionArguments args, string key) =>
            args.Raw(key) == null ? (double?)null : args.Number(key);

        private static string[] Paths(Document doc, ModelItemCollection items) =>
            items.Select(item => NavisContext.PathId(doc, item)).OrderBy(path => path, StringComparer.Ordinal).ToArray();

        private static void Attach(Document doc, TimelinerSelection selection, SectionArguments args)
        {
            var mode = args.Choice("attachment_mode", "replace", "replace", "extend", "remove", "clear");
            var kind = args.Choice("attachment_kind", "items", "items", "sets", "current_selection", "search");
            if (mode == "clear")
            {
                using (var empty = new ModelItemCollection()) selection.CopyFrom(empty);
                return;
            }
            if (kind == "search")
                throw new SectionException("capability_unavailable", "Save the dynamic search as a native search set and attach its set reference.");
            if (kind == "sets")
            {
                if (mode != "replace")
                    throw new SectionException("attachment_mode_unsupported", "Replace the complete saved-set reference list to retain dynamic evaluation.");
                using (var sources = new SelectionSourceCollection())
                {
                    foreach (var raw in args.Array("set_ids", 1, 64))
                    {
                        if (!Guid.TryParse(SectionArguments.String(raw, "set_ids"), out var id) ||
                            !(doc.SelectionSets.ResolveGuid(id) is SelectionSet set))
                            throw new SectionException("set_unresolved", "A saved-set reference could not be resolved.");
                        sources.Add(doc.SelectionSets.CreateSelectionSource(set));
                    }
                    selection.CopyFrom(sources);
                }
                return;
            }
            if (mode != "replace" && (selection.HasSearch || selection.HasSelectionSources))
                throw new SectionException("attachment_mode_unsupported", "Replacing a dynamic selection requires explicit replacement intent.");
            var requested = kind == "current_selection" ? Paths(doc, doc.CurrentSelection.SelectedItems) :
                args.Array("item_paths", 1, 5000).Select(raw => SectionArguments.String(raw, "item_paths")).ToArray();
            if (requested.Length == 0)
                throw new SectionException("empty_selection", "The attachment selector matched no items.");
            var paths = new HashSet<string>(StringComparer.Ordinal);
            if (mode != "replace" && selection.HasExplicitSelection) paths.UnionWith(Paths(doc, selection.ExplicitSelection));
            foreach (var path in requested)
            {
                if (string.IsNullOrEmpty(path) || NavisContext.Resolve(doc, path) == null)
                    throw new SectionException("unresolved_paths", "An attachment item no longer resolves.");
                if (mode == "remove") paths.Remove(path);
                else paths.Add(path);
            }
            using (var items = new ModelItemCollection())
            {
                foreach (var path in paths)
                    items.Add(NavisContext.Resolve(doc, path) ?? throw new SectionException("unresolved_paths", "An existing attachment became invalid."));
                selection.CopyFrom(items);
            }
        }

        private static object SelectionEvidence(Document doc, TimelinerSelection selection)
        {
            if (selection.HasSelectionSources)
                return selection.SelectionSources.Select(source => Id(doc.SelectionSets.ResolveSelectionSource(source))).OrderBy(id => id).ToArray();
            return selection.HasExplicitSelection ? Paths(doc, selection.ExplicitSelection) : Array.Empty<string>();
        }

        private sealed class TaskPlan
        {
            public Dictionary<string, object> Request;
            public string ApprovalId, ApprovalSummary;
            public readonly Dictionary<string, Guid> TaskIds = new Dictionary<string, Guid>(StringComparer.Ordinal);

            public Guid Identity(string key)
            {
                if (!TaskIds.TryGetValue(key, out var guid)) TaskIds[key] = guid = Guid.NewGuid();
                return guid;
            }
        }

        internal Dictionary<string, object> Write(Dictionary<string, object> payload)
        {
            var fingerprint = Json.Str(payload, "expected_document_fingerprint");
            try
            {
                var refusal = WriteHandlers.MutationPreflight(WriteRoute, payload);
                if (refusal != null) return refusal;
                var doc = Router.RequireDocument();
                var args = new SectionArguments(payload);
                args.Keys("target_id", "project_id", "expected_document_fingerprint", "expected_model_revision",
                    "expected_schedule_revision", "dry_run", "request", "idempotency_key", "plan_id");
                var project = args.Text("project_id");
                var data = Bind(doc);
                var preview = args.Boolean("dry_run");
                var key = args.Text("idempotency_key", "");
                var planId = args.Text("plan_id", "");
                if (!preview && IdempotencyLedger.TryGet(key, WriteRoute, fingerprint, out var replay))
                {
                    if (Json.Str(replay, "plan_id") != planId || Json.Str(replay, "project_id") != project)
                        throw new SectionException("idempotency_conflict", "The key belongs to a different schedule change.");
                    return replay;
                }
                if (fingerprint != DocumentContext.Fingerprint(doc) ||
                    args.Text("expected_model_revision") != _models.Current(doc) || args.Text("expected_schedule_revision") != Revision)
                    throw new SectionException("plan_stale", "The schedule or model changed. Read its state and preview again.");
                var scope = CanonicalPayload.Hash(new object[] { project, fingerprint, _models.Current(doc), Revision,
                    _models.Sets, _models.Selection });
                var plan = preview ? new TaskPlan { Request = args.Raw("request") as Dictionary<string, object> } :
                    (TaskPlan)_plans.Spec(planId, WriteRoute, scope);
                var request = SectionArguments.Object(plan.Request, "request");
                if (request.Text("operation") == "publish_source")
                    return PublishSource(doc, data, payload, request, plan, scope, planId, project, fingerprint, preview, key);
                if (request.Text("operation").StartsWith("appearance_", StringComparison.Ordinal) ||
                    request.Text("operation").StartsWith("type_", StringComparison.Ordinal))
                    return EditStyle(data, payload, request, plan, scope, planId, project, fingerprint, preview, key);
                request.Keys("operation", "task_id", "parent_id", "fields", "attachment_mode", "attachment_kind", "item_paths", "set_ids",
                    "mapping_review");
                var operation = request.Choice("operation", "", "create", "update", "duplicate", "move", "delete", "attach");
                var task = operation == "create" ? null : ResolveTask(data, request.Text("task_id"));
                if (task?.IsDataSourceRootTask == true)
                    throw new SectionException("source_owned_task", "Manage native data-source roots in their source workflow.");
                GroupItem parent = request.Has("parent_id") ? ResolveTask(data, request.Text("parent_id")) :
                    operation == "move" || task == null ? data.TasksRoot : task.Parent;
                if (request.Has("parent_id") && operation != "create" && operation != "move" && operation != "duplicate")
                    throw SectionArguments.Invalid("parent_id", "a parent for a create, duplicate, or move operation");
                for (var ancestor = parent; ancestor != null; ancestor = ancestor.Parent)
                    if (operation == "move" && Equals(task, ancestor))
                        throw new SectionException("task_cycle", "A task cannot move into its own subtree.");
                using (var candidate = task == null ? new TimelinerTask() : task.CreateCopyWithoutChildren())
                {
                    if (operation == "create" || operation == "duplicate") candidate.Guid = plan.Identity("");
                    if (request.Has("fields"))
                    {
                        if (operation == "delete" || operation == "move" || operation == "attach")
                            throw SectionArguments.Invalid("fields", "fields for a create, update, or duplicate operation");
                        Fields(candidate, data, request.Object("fields"));
                    }
                    if (operation == "attach") Attach(doc, candidate.Selection, request);
                    if (operation == "duplicate")
                    {
                        candidate.SynchronizationId = "";
                        candidate.DataSourceName = "";
                        candidate.User9 = "";
                        candidate.User10 = "";
                    }
                    if (string.IsNullOrWhiteSpace(candidate.DisplayName))
                        throw SectionArguments.Invalid("name", "a task name");
                    var original = task == null ? null : TaskRow(doc, task, false, () => { });
                    var intended = TaskRow(doc, candidate, false, () => { });
                    var selection = operation == "attach" ? SelectionEvidence(doc, candidate.Selection) : null;
                    var evidence = new object[] { original, intended.Values.Skip(2).ToArray(), TaskId(parent as TimelinerTask), selection };
                    var approval = operation == "delete" || !string.IsNullOrEmpty(task?.DataSourceName) ||
                        !string.IsNullOrEmpty(task?.User10) && task.User10.StartsWith("NavisCoordSource:", StringComparison.Ordinal) ||
                        request.Boolean("mapping_review", false);
                    var result = new Dictionary<string, object>
                    {
                        ["project_id"] = project, ["operation"] = operation, ["before"] = original, ["requested"] = intended,
                        ["destination_parent_id"] = TaskId(parent as TimelinerTask), ["attachments"] = selection,
                        ["document_fingerprint"] = fingerprint, ["model_revision"] = _models.Current(doc),
                        ["schedule_revision"] = Revision, ["approval_required"] = approval
                    };
                    if (preview)
                    {
                        result["plan_id"] = _plans.Add(WriteRoute, scope, plan, evidence);
                        if (approval)
                        {
                            plan.ApprovalSummary = Json.Write(result);
                            plan.ApprovalId = CanonicalPayload.Hash(result);
                            result["proposal_id"] = plan.ApprovalId;
                            result["approval_summary"] = plan.ApprovalSummary;
                        }
                        return WriteHandlers.Sealed(WriteRoute, payload, result, 1, 0, 0,
                            VerificationSources.NotApplicable, dryRun: true);
                    }
                    if (approval) result["approval"] = ReviewApproval.ProjectDecision(plan.ApprovalId, project, fingerprint, plan.ApprovalSummary);
                    _plans.Consume(planId, WriteRoute, scope, evidence);
                    result["plan_id"] = planId;
                    var verified = false;
                    try
                    {
                        var index = task == null ? -1 : Index(task);
                        var id = TaskId(task);
                        var destination = parent.Children.Count;
                        var sameParent = task != null && Equals(task.Parent, parent);
                        if (operation == "create" || operation == "duplicate") data.TaskAddCopy(parent, candidate);
                        else if (operation == "delete") data.TaskRemoveAt(task.Parent, index);
                        else if (operation == "move")
                        {
                            if (!sameParent) data.TaskMove(task.Parent, index, parent, destination);
                        }
                        else data.TaskEdit(task.Parent, index, candidate);
                        var actual = operation == "delete"
                            ? (id.StartsWith("path:", StringComparison.Ordinal)
                                ? (parent.Children.Count == destination - 1 ? null : task)
                                : Walk(data.TasksRoot).OfType<TimelinerTask>().FirstOrDefault(item => Id(item) == id))
                            : operation == "create" || operation == "duplicate"
                                ? parent.Children.ElementAtOrDefault(destination) as TimelinerTask
                                : operation == "move" && id.StartsWith("path:", StringComparison.Ordinal)
                                    ? parent.Children.ElementAtOrDefault(sameParent ? index : destination) as TimelinerTask
                                    : ResolveTask(data, id);
                        result["after"] = actual == null ? null : TaskRow(doc, actual, false, () => { });
                        verified = operation == "delete" ? actual == null : actual != null && Equals(actual.Parent, parent) &&
                            actual.DisplayName == candidate.DisplayName &&
                            new[] { actual.PlannedStartDate, actual.PlannedEndDate, actual.ActualStartDate, actual.ActualEndDate }
                                .SequenceEqual(new[] { candidate.PlannedStartDate, candidate.PlannedEndDate, candidate.ActualStartDate, candidate.ActualEndDate }) &&
                            actual.IsEnabled == candidate.IsEnabled && actual.SimulationTaskTypeName == candidate.SimulationTaskTypeName &&
                            new[] { actual.MaterialCost, actual.LaborCost, actual.EquipmentCost, actual.SubcontractorCost }
                                .SequenceEqual(new[] { candidate.MaterialCost, candidate.LaborCost, candidate.EquipmentCost, candidate.SubcontractorCost }) &&
                            (operation != "attach" || CanonicalPayload.Hash(selection) == CanonicalPayload.Hash(SelectionEvidence(doc, actual.Selection)));
                    }
                    catch (Exception error)
                    {
                        result["reconciliation_required"] = true;
                        result["verification_detail"] = error.Message;
                    }
                    if (!verified) result["reconciliation_required"] = true;
                    result["schedule_revision"] = Revision;
                    var response = WriteHandlers.Sealed(WriteRoute, payload, result, 1, 1, verified ? 1 : 0, VerificationSources.SavedItemReread);
                    IdempotencyLedger.Remember(key, response);
                    return response;
                }
            }
            catch (SectionException error) { return WriteHandlers.Refusal(WriteRoute, error.Code, fingerprint, error.Message); }
        }

        private static object AppearanceRow(SimulationAppearance appearance) => appearance == null ? null : new Dictionary<string, object>
        {
            ["name"] = appearance.DisplayName, ["transparency"] = appearance.Transparency,
            ["color_rgb"] = new[] { appearance.Color.R, appearance.Color.G, appearance.Color.B }
        };

        private static SimulationStatus ReadStatus(DocumentTimeliner data, SectionArguments request)
        {
            request.Keys("mode", "appearance");
            var mode = (SimulationAppearanceMode)Enum.Parse(typeof(SimulationAppearanceMode),
                request.Choice("mode", "", "None", "Default", "Hidden", "UserAppearance"));
            var name = request.Text("appearance", "");
            if ((mode == SimulationAppearanceMode.UserAppearance) != (name.Length > 0) ||
                (name.Length > 0 && data.SimulationAppearanceFindByDisplayName(name) == null))
                throw SectionArguments.Invalid("appearance", "an existing named appearance for UserAppearance mode");
            var status = new SimulationStatus { AppearanceMode = mode };
            if (name.Length > 0) status.SimulationAppearanceName = name;
            return status;
        }

        private Dictionary<string, object> EditStyle(DocumentTimeliner data, Dictionary<string, object> payload,
            SectionArguments request, TaskPlan plan, string scope, string planId, string project, string fingerprint, bool preview, string key)
        {
            request.Keys("operation", "name", "color_rgb", "transparency", "initial", "ongoing", "completed", "early", "late");
            var operation = request.Choice("operation", "", "appearance_upsert", "appearance_delete", "type_upsert", "type_delete");
            var name = request.Text("name");
            var appearanceOperation = operation.StartsWith("appearance_", StringComparison.Ordinal);
            var remove = operation.EndsWith("_delete", StringComparison.Ordinal);
            var style = appearanceOperation ? data.SimulationAppearanceFindByDisplayName(name) : null;
            var type = appearanceOperation ? null : data.SimulationTaskTypeFindByDisplayName(name);
            var saved = (SavedItem)style ?? type;
            if (remove && saved == null)
                throw new SectionException("style_unresolved", "Choose an existing TimeLiner type or appearance.");
            var dependants = appearanceOperation
                ? data.SimulationTaskTypes.OfType<SimulationTaskType>().Where(item => new[] { item.SimulationStartStatus,
                    item.StartStatus, item.EndStatus, item.UnderrunStatus, item.OverrunStatus }
                    .Any(status => status?.SimulationAppearanceName == name)).Select(item => item.DisplayName).ToArray()
                : Walk(data.TasksRoot).OfType<TimelinerTask>().Where(item => item.SimulationTaskTypeName == name)
                    .Select(item => item.DisplayName).ToArray();
            if (remove && (dependants.Length > 0 ||
                appearanceOperation && data.Settings.DefaultSimulationStatus?.SimulationAppearanceName == name))
                throw new SectionException("style_in_use", "Reassign dependent tasks or appearances before removing this style.");
            using (var candidateStyle = appearanceOperation && !remove ? style?.CreateCopy() ?? new SimulationAppearance() : null)
            using (var candidateType = !appearanceOperation && !remove ? type?.CreateCopy() ?? new SimulationTaskType() : null)
            {
                if (candidateStyle != null)
                {
                    candidateStyle.DisplayName = name;
                    if (request.Has("color_rgb"))
                    {
                        var rgb = request.Array("color_rgb", 3, 3).Select(value => SectionArguments.Numeric(value, "color_rgb")).ToArray();
                        if (rgb.Any(value => value < 0 || value > 1))
                            throw SectionArguments.Invalid("color_rgb", "three channels from zero to one");
                        candidateStyle.Color = new Color(rgb[0], rgb[1], rgb[2]);
                    }
                    if (request.Has("transparency"))
                    {
                        var value = request.Number("transparency");
                        if (value < 0 || value > 1) throw SectionArguments.Invalid("transparency", "a value from zero to one");
                        candidateStyle.Transparency = value;
                    }
                }
                if (candidateType != null)
                {
                    candidateType.DisplayName = name;
                    if (request.Has("initial")) candidateType.SimulationStartStatus = ReadStatus(data, request.Object("initial"));
                    if (request.Has("ongoing")) candidateType.StartStatus = ReadStatus(data, request.Object("ongoing"));
                    if (request.Has("completed")) candidateType.EndStatus = ReadStatus(data, request.Object("completed"));
                    if (request.Has("early")) candidateType.UnderrunStatus = ReadStatus(data, request.Object("early"));
                    if (request.Has("late")) candidateType.OverrunStatus = ReadStatus(data, request.Object("late"));
                }
                var before = appearanceOperation ? AppearanceRow(style) : type == null ? null : TypeFields(type);
                var requested = appearanceOperation ? AppearanceRow(candidateStyle) : candidateType == null ? null : TypeFields(candidateType);
                var evidence = new object[] { before, requested, dependants };
                var result = new Dictionary<string, object> { ["operation"] = operation, ["project_id"] = project, ["name"] = name,
                    ["before"] = before, ["requested"] = requested, ["affected_count"] = dependants.Length,
                    ["affected_sample"] = dependants.Take(50).ToArray(), ["approval_required"] = remove };
                if (preview)
                {
                    result["plan_id"] = _plans.Add(WriteRoute, scope, plan, evidence);
                    if (remove)
                    {
                        plan.ApprovalId = CanonicalPayload.Hash(result);
                        plan.ApprovalSummary = Json.Write(result);
                        result["proposal_id"] = plan.ApprovalId;
                        result["approval_summary"] = plan.ApprovalSummary;
                    }
                    return WriteHandlers.Sealed(WriteRoute, payload, result, 1, 0, 0, VerificationSources.NotApplicable, dryRun: true);
                }
                if (remove) result["approval"] = ReviewApproval.ProjectDecision(plan.ApprovalId, project, fingerprint, plan.ApprovalSummary);
                _plans.Consume(planId, WriteRoute, scope, evidence);
                result["plan_id"] = planId;
                var verified = false;
                try
                {
                    if (appearanceOperation)
                    {
                        if (remove) data.SimulationAppearanceRemoveByDisplayName(name);
                        else if (style == null) data.SimulationAppearanceAddCopy(candidateStyle);
                        else data.SimulationAppearanceReplaceWithCopy(Index(style), candidateStyle);
                        result["after"] = AppearanceRow(data.SimulationAppearanceFindByDisplayName(name));
                    }
                    else
                    {
                        if (remove) data.SimulationTaskTypeRemoveByDisplayName(name);
                        else if (type == null) data.SimulationTaskTypeAddCopy(candidateType);
                        else data.SimulationTaskTypeReplaceWithCopy(Index(type), candidateType);
                        var actual = data.SimulationTaskTypeFindByDisplayName(name);
                        result["after"] = actual == null ? null : TypeFields(actual);
                    }
                    verified = CanonicalPayload.Hash(result["after"]) == CanonicalPayload.Hash(requested);
                }
                catch (Exception error) { result["verification_detail"] = error.Message; }
                if (!verified) result["reconciliation_required"] = true;
                result["schedule_revision"] = Revision;
                var response = WriteHandlers.Sealed(WriteRoute, payload, result, 1, 1, verified ? 1 : 0, VerificationSources.SavedItemReread);
                IdempotencyLedger.Remember(key, response);
                return response;
            }
        }

        private static Dictionary<string, object> TypeFields(SimulationTaskType type)
        {
            var row = (Dictionary<string, object>)TaskType(type);
            row.Remove("id");
            return row;
        }

        private static string OwnedFields(TimelinerTask task) => CanonicalPayload.Hash(new object[]
        {
            task.DisplayName, task.Parent is TimelinerTask parent ? parent.SynchronizationId : null,
            task.SimulationTaskTypeName, task.IsEnabled, task.IsPlannedEnabled, task.IsActualEnabled,
            Date(task.PlannedStartDate), Date(task.PlannedEndDate), Date(task.ActualStartDate), Date(task.ActualEndDate),
            task.MaterialCost, task.LaborCost, task.EquipmentCost, task.SubcontractorCost, task.User1
        });

        private static string SourceTree(Document doc, TimelinerTask root)
        {
            if (root == null) return "";
            var tasks = Walk(root).OfType<TimelinerTask>().Select(task => new object[]
            {
                Id(task), task.SynchronizationId, task.User9, task.User10, OwnedFields(task),
                SelectionEvidence(doc, task.Selection), Reference(task.AnimationPath), Reference(task.ScriptPath)
            }).ToArray();
            return CanonicalPayload.Hash(new object[] { Id(root), root.DisplayName, root.User10, tasks });
        }

        private Dictionary<string, object> PublishSource(Document doc, DocumentTimeliner data, Dictionary<string, object> payload,
            SectionArguments request, TaskPlan plan, string scope, string planId, string project, string fingerprint, bool preview, string key)
        {
            request.Keys("operation", "source_id", "source_name", "source_result", "tasks");
            var sourceId = request.Text("source_id");
            var marker = "NavisCoordSource:" + project + "/" + sourceId;
            var rootMatches = data.TasksRoot.Children.OfType<TimelinerTask>().Where(task => task.User10 == marker).Take(2).ToArray();
            if (rootMatches.Length > 1)
                throw new SectionException("ambiguous_source_subtree", "Resolve duplicate native schedule roots before synchronization.");
            var previous = rootMatches.SingleOrDefault();
            var old = new Dictionary<string, TimelinerTask>(StringComparer.Ordinal);
            if (previous != null)
                foreach (var task in Walk(previous).OfType<TimelinerTask>())
                {
                    if (task.User10 != marker || string.IsNullOrEmpty(task.SynchronizationId) || old.ContainsKey(task.SynchronizationId))
                        throw new SectionException("source_identity_conflict", "The native subtree contains an untracked or duplicate activity.");
                    if (task.User9 != OwnedFields(task))
                        throw new SectionException("source_owned_fields_changed", "Resolve local edits to source-owned fields before sync: " + task.DisplayName);
                    if (task.Selection.HasSearch)
                        throw new SectionException("source_attachment_unverified", "Convert direct native searches to saved search sets before syncing this subtree.");
                    old.Add(task.SynchronizationId, task);
                }
            var entries = new Dictionary<string, (SectionArguments Fields, string Parent, string Wbs)>(StringComparer.Ordinal);
            foreach (var raw in request.Array("tasks", 1, 1000))
            {
                var entry = SectionArguments.Object(raw, "tasks");
                entry.Keys("activity_id", "parent_activity_id", "fields", "wbs");
                var id = entry.Text("activity_id");
                if (entries.ContainsKey(id))
                    throw new SectionException("duplicate_activity_id", "An external activity occurs more than once: " + id);
                entries.Add(id, (entry.Object("fields"), entry.Raw("parent_activity_id") as string ?? "", entry.Raw("wbs") as string ?? ""));
            }
            var lost = old.Keys.Except(entries.Keys).ToArray();
            var lostBindings = lost.Where(id => !old[id].Selection.IsClear || Reference(old[id].AnimationPath) != null ||
                                                Reference(old[id].ScriptPath) != null).ToArray();
            var before = SourceTree(doc, previous);
            using (var root = previous?.CreateCopyWithoutChildren() ?? new TimelinerTask())
            using (var backup = previous?.CreateCopy())
            {
                root.Guid = previous?.Guid ?? plan.Identity("");
                root.User10 = marker;
                root.DisplayName = request.Text("source_name");
                if (previous == null && data.TasksRoot.Children.Any(item => item.DisplayName == root.DisplayName))
                    throw new SectionException("duplicate_schedule_name", "Choose a native source subtree name that is unique at the root.");
                var ordered = entries.ToLookup(pair => pair.Value.Parent, StringComparer.Ordinal);
                var seen = new HashSet<string>(StringComparer.Ordinal);
                var changed = new List<string>();
                void AddTasks(TimelinerTask parent, string parentId, int depth)
                {
                    if (depth > 64) throw new SectionException("schedule_depth", "The source task hierarchy exceeds 64 levels.");
                    foreach (var pair in ordered[parentId])
                    {
                        var id = pair.Key;
                        if (!seen.Add(id))
                            throw new SectionException("task_cycle", "The source contains a cycle.");
                        old.TryGetValue(id, out var prior);
                        using (var candidate = prior?.CreateCopyWithoutChildren() ?? new TimelinerTask())
                        {
                            candidate.Guid = prior?.Guid ?? plan.Identity(id);
                            candidate.User10 = marker;
                            candidate.SynchronizationId = id;
                            candidate.User1 = pair.Value.Wbs;
                            Fields(candidate, data, pair.Value.Fields);
                            parent.Children.Add(candidate);
                            var added = (TimelinerTask)parent.Children[parent.Children.Count - 1];
                            added.User9 = OwnedFields(added);
                            if (prior != null && added.User9 != prior.User9) changed.Add(id);
                            AddTasks(added, id, depth + 1);
                        }
                    }
                }
                AddTasks(root, "", 0);
                if (seen.Count != entries.Count)
                    throw new SectionException("unresolved_task_hierarchy", "The source contains a cycle or a missing parent activity.");
                var after = SourceTree(doc, root);
                var result = new Dictionary<string, object>
                {
                    ["operation"] = "publish_source", ["project_id"] = project, ["source_id"] = sourceId,
                    ["source_result"] = request.Text("source_result"), ["native_root_id"] = Id(root), ["approval_required"] = true,
                    ["added"] = entries.Keys.Except(old.Keys).ToArray(), ["modified"] = changed.ToArray(), ["removed"] = lost,
                    ["removed_with_bindings"] = lostBindings, ["source_tree_before"] = before, ["source_tree_requested"] = after,
                    ["schedule_revision"] = Revision
                };
                var evidence = new object[] { before, after, result["source_result"], lostBindings };
                if (preview)
                {
                    result["plan_id"] = _plans.Add(WriteRoute, scope, plan, evidence);
                    plan.ApprovalId = CanonicalPayload.Hash(result);
                    plan.ApprovalSummary = Json.Write(result);
                    result["proposal_id"] = plan.ApprovalId;
                    result["approval_summary"] = plan.ApprovalSummary;
                    return WriteHandlers.Sealed(WriteRoute, payload, result, 1, 0, 0, VerificationSources.NotApplicable, dryRun: true);
                }
                result["approval"] = ReviewApproval.ProjectDecision(plan.ApprovalId, project, fingerprint, plan.ApprovalSummary);
                _plans.Consume(planId, WriteRoute, scope, evidence);
                result["plan_id"] = planId;
                var rootIndex = previous == null ? data.TasksRoot.Children.Count : Index(previous);
                var verified = false;
                try
                {
                    if (previous == null) data.TaskAddCopy(root);
                    else data.TaskReplaceWithCopy(rootIndex, root);
                    var actual = data.TasksRoot.Children.ElementAtOrDefault(rootIndex) as TimelinerTask;
                    result["source_tree_after"] = SourceTree(doc, actual);
                    verified = (string)result["source_tree_after"] == after;
                    if (!verified && actual != null && actual.User10 == marker && actual.Guid == root.Guid)
                    {
                        if (backup == null) data.TaskRemoveAt(rootIndex);
                        else data.TaskReplaceWithCopy(rootIndex, backup);
                        var restored = data.TasksRoot.Children.OfType<TimelinerTask>().SingleOrDefault(task => task.User10 == marker);
                        result["rollback_verified"] = SourceTree(doc, restored) == before;
                    }
                }
                catch (Exception error) { result["verification_detail"] = error.Message; }
                if (!verified) result["reconciliation_required"] = true;
                result["schedule_revision"] = Revision;
                var response = WriteHandlers.Sealed(WriteRoute, payload, result, 1, 1, verified ? 1 : 0, VerificationSources.SavedItemReread);
                IdempotencyLedger.Remember(key, response);
                return response;
            }
        }
    }
}
