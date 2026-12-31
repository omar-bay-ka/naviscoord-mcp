using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;

namespace NavisCoord
{
    internal sealed class ProjectManagement
    {
        internal const string InfoRoute = "project/info";
        internal const string PreviewRoute = "project/preview";
        internal const string ApplyRoute = "project/apply";
        private const string InputRoots = "NAVISCOORD_INPUT_ROOTS";
        private static readonly string[] NativeFormats = { ".nwf", ".nwd", ".nwc" };
        private static readonly string[] SourceFormats =
            typeof(Document).Assembly.GetName().Version.Major == 23 ? new[] { ".stl" } : Array.Empty<string>();
        private static readonly string[] Operations =
            { "open", "create", "append", "remove", "replace", "refresh", "relink", "merge", "publish", "apply_model", "apply_items",
                "restore", "edit_links" };
        private static readonly string[] AnalysisCategories = { "search_results", "element_references", "selection_snapshots",
            "static_sets", "search_sets", "viewpoints", "sections", "clashes", "measurements", "quantities", "validation",
            "requirements", "external_issue_mappings" };
        private readonly ModelRevision _revision;
        private readonly VisualPlans _plans = new VisualPlans();
        private readonly VisualPlans _checkpoints = new VisualPlans();

        internal ProjectManagement(ModelRevision revision) { _revision = revision; }

        internal static Dictionary<string, object> Capabilities() => new Dictionary<string, object>
        {
            ["version"] = 1,
            ["operations"] = Operations,
            ["native_formats"] = NativeFormats,
            ["source_formats"] = SourceFormats,
            ["input_roots_variable"] = InputRoots,
            ["selective_refresh"] = false,
            ["direct_relink"] = false,
            ["relink_via_reopen"] = true,
            ["verified_source_frame"] = typeof(Document).Assembly.GetName().Version.Major == 23,
            ["native_matrix_convention"] = "row_vector_linear_with_document_unit_translation",
            ["native_publish_versions"] = Enum.GetNames(typeof(DocumentFileVersion)),
            ["native_publish_options"] = new[] { "allow_resave", "exclude_hidden", "embed_xrefs", "prevent_property_export" },
            ["item_transform_write"] = "geometry_nodes_with_identity_override",
            ["nonuniform_model_scale"] = false,
            ["reflected_model_transform_write"] = false
        };

        private static Document Active => Autodesk.Navisworks.Api.Application.ActiveDocument;
        private static string Dirty(Document doc)
        {
            try { return doc.IsModified ? "modified" : "clean"; }
            catch (InvalidOperationException) { return "unknown"; }
        }

        internal Dictionary<string, object> Info(Dictionary<string, object> payload)
        {
            try
            {
                var args = new SectionArguments(payload);
                args.Keys("offset", "limit", "expected_model_revision", "path_ids", "link_path_id", "expected_document_fingerprint");
                var doc = Active;
                var result = DocumentContext.Describe(doc, true);
                if (doc == null) return result;
                var revision = _revision.Current(doc);
                if (args.Has("expected_model_revision") && args.Text("expected_model_revision") != revision)
                    throw new SectionException("model_revision_changed", "Request a new inventory at the current revision.");
                result["model_revision"] = revision;
                result["document_edit_revision"] = _revision.DocumentEdits;
                result["dirty_state"] = Dirty(doc);
                result["fingerprint"] = DocumentContext.Fingerprint(doc);
                result["project_management"] = Capabilities();
                if (doc.IsClear)
                {
                    result["reference_coverage"] = "empty";
                    result["source_models"] = Array.Empty<object>();
                    return result;
                }
                var path = doc.FileName ?? "";
                result["format"] = Format(path);
                result["classification"] = Classification(path);
                result["file_version"] = doc.FileVersion.ToString();
                result["save"] = DocumentContext.SaveCapability(doc);
                result["federation_write"] = WritableFederation(doc);
                result["analysis_revision"] = AnalysisRevision.Current(doc);
                if (args.Has("path_ids") || args.Has("link_path_id"))
                {
                    if (args.Text("expected_document_fingerprint") != DocumentContext.Fingerprint(doc) ||
                        args.Text("expected_model_revision") != revision)
                        throw new SectionException("model_revision_changed", "Item transforms require the current document and model revision.");
                    if (args.Has("path_ids"))
                        result["item_transforms"] = ReadPaths(args).Select(pathId => ItemTransform(doc, pathId)).ToArray();
                    if (args.Has("link_path_id"))
                        result["native_links"] = Links(doc, LinkItem(doc, args.Text("link_path_id")));
                }
                var offset = args.Int("offset", 0, int.MaxValue, 0);
                var limit = args.Int("limit", 1, 200, 50);
                result["source_models"] = doc.Models.Skip(offset).Take(limit).Select(ModelInfo).ToArray();
                result["coordination_inventory"] = CoordinationInventory(doc);
                result["reference_coverage"] = "loaded_models_only";
                result["next_offset"] = (long)offset + limit < doc.Models.Count ? (object)(offset + limit) : null;
                return result;
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

        private static string Classification(string path)
        {
            if (string.IsNullOrEmpty(path)) return "untitled";
            if (string.Equals(Format(path), DocumentContext.CloudExtension, StringComparison.OrdinalIgnoreCase)) return "cloud_managed";
            return IsLocalPath(path) ? "local" : "unknown";
        }

        private static bool IsLocalPath(string path)
        {
            if (string.IsNullOrEmpty(path) || !Path.IsPathRooted(path)) return false;
            return path.Length >= 3 && path[1] == ':' && (path[2] == '\\' || path[2] == '/');
        }

        private static string Format(string path) => Path.GetExtension(path ?? "").ToLowerInvariant();

        private static Dictionary<string, object> ModelInfo(Model model)
        {
            var bounds = NavisContext.SafeBoundingBox(model.RootItem);
            using var transform = model.Transform;
            return new Dictionary<string, object>
            {
                ["model_guid"] = model.Guid.ToString("D"),
                ["source_guid"] = model.SourceGuid == Guid.Empty ? null : model.SourceGuid.ToString("D"),
                ["loaded_path"] = model.FileName,
                ["source_path"] = model.SourceFileName,
                ["format"] = Format(model.FileName),
                ["name"] = model.RootItem?.DisplayName,
                ["creator"] = model.Creator,
                ["units"] = model.Units.ToString(),
                ["unit_to_metre"] = UnitConversion.ScaleFactor(model.Units, Units.Meters),
                ["native_transform"] = TransformValues(transform),
                ["transform_components"] = DescribeComponents(transform),
                ["reflected"] = model.IsTransformReflected,
                ["top_level_item_count"] = model.RootItem?.Children.Count(),
                ["bounds_document_units"] = bounds == null || bounds.IsEmpty ? null : new[]
                {
                    new[] { bounds.Min.X, bounds.Min.Y, bounds.Min.Z },
                    new[] { bounds.Max.X, bounds.Max.Y, bounds.Max.Z }
                }
            };
        }

        private static Dictionary<string, object> DescribeComponents(Transform3D transform)
        {
            try
            {
                using var components = transform.Factor();
                var translation = components.Translation;
                var scale = components.Scale;
                var rotation = components.Rotation;
                return new Dictionary<string, object>
                {
                    ["status"] = "available", ["basis"] = "navisworks_model_transform_factorization",
                    ["translation_document_units"] = new[] { translation.X, translation.Y, translation.Z },
                    ["rotation_quaternion_xyzw"] = new[] { rotation.A, rotation.B, rotation.C, rotation.D },
                    ["scale"] = new[] { scale.X, scale.Y, scale.Z }
                };
            }
            catch (InvalidOperationException)
            {
                return new Dictionary<string, object> { ["status"] = "unavailable" };
            }
        }

        private static double[][] TransformValues(Transform3D transform)
        {
            var linear = transform.Linear;
            var shift = transform.Translation;
            var offsets = new[] { shift.X, shift.Y, shift.Z };
            return Enumerable.Range(0, 3).Select(row => new[]
            {
                linear.Get(row, 0), linear.Get(row, 1), linear.Get(row, 2), offsets[row]
            }).ToArray();
        }

        private static bool WritableFederation(Document doc)
        {
            var path = doc.FileName ?? "";
            if (path.Length == 0) return true;
            if (Classification(path) != "local" || Format(path) != ".nwf") return false;
            try { return !new FileInfo(path).IsReadOnly; }
            catch (IOException) { return false; }
            catch (UnauthorizedAccessException) { return false; }
        }

        private static Dictionary<string, object> CoordinationInventory(Document doc)
            => new Dictionary<string, object>
            {
                ["top_level_saved_sets"] = doc.SelectionSets.RootItem.Children.Select(item => item.DisplayName).ToArray(),
                ["top_level_viewpoints"] = doc.SavedViewpoints.RootItem.Children.Select(item => item.DisplayName).ToArray(),
                ["top_level_clash_tests"] = doc.GetClash().TestsData.Tests.Select(item => item.DisplayName).ToArray()
            };

        private static PathPolicy Inputs() => new PathPolicy(
            (Environment.GetEnvironmentVariable(InputRoots) ?? "").Split(Path.PathSeparator)
                .Concat(PathPolicy.DefaultRoots()));

        private static string InputFile(string path)
        {
            if (!IsLocalPath(path)) throw new SectionException("path_rejected", "Use an absolute path under configured local input roots.");
            var decision = Inputs().ResolveFile(path, true);
            if (!decision.Allowed || !decision.Existed)
                throw new SectionException("input_unavailable", decision.Reason ?? "The input file is missing or inaccessible.");
            var format = Format(decision.Path);
            if (SourceFormats.Contains(format) && !PathPolicy.Default().ResolveFile(decision.Path, true).Allowed)
                throw new SectionException("cache_location_restricted", "Open source formats from an approved writable staging location.");
            if (!NativeFormats.Contains(format) && !SourceFormats.Contains(format))
                throw new SectionException("format_unsupported", "Use a native Navisworks file or a certified source reader.");
            return decision.Path;
        }

        private static string OutputFile(string path, string extension)
        {
            if (!IsLocalPath(path) || Format(path) != extension)
                throw new SectionException("path_rejected", "Use an absolute " + extension + " path under the configured output roots.");
            var decision = PathPolicy.Default().ResolveFile(path, false);
            if (!decision.Allowed || !Directory.Exists(Path.GetDirectoryName(decision.Path)))
                throw new SectionException("path_rejected", decision.Reason ?? "The destination parent must exist.");
            return decision.Path;
        }

        private static object Stamp(string path)
        {
            var file = new FileInfo(path);
            if (!file.Exists || file.Length == 0) throw new SectionException("input_unavailable", "The input is missing or empty: " + path);
            using (file.Open(FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete)) { }
            return new Dictionary<string, object>
            {
                ["path"] = path, ["length"] = file.Length,
                ["modified_ticks"] = file.LastWriteTimeUtc.Ticks.ToString(CultureInfo.InvariantCulture)
            };
        }

        private sealed class Plan
        {
            internal string Operation, Project, Target, Scope, Before, Path, Approval, Summary, Model, Restore;
            internal bool Discard, ReplaceOpen, ExcludeHidden, EmbedXrefs, AllowResave, PreventPropertyExport;
            internal string Title, Author, Subject, Comments;
            internal DocumentFileVersion FileVersion;
            internal string[] Files = Array.Empty<string>();
            internal string[] Models = Array.Empty<string>();
            internal string[] ItemPaths = Array.Empty<string>();
            internal object IncomingReview;
            internal object ReadinessManifest;
            internal string LinkMode, LinkPath, LinkBefore, LinkName, LinkUrl;
            internal string ReopenSource;
            internal ReferenceMapping[] Mappings = Array.Empty<ReferenceMapping>();
            internal double[][] Matrix;
            internal Units? ModelUnits;
            internal DateTime Expires;
        }

        private sealed class ReferenceMapping
        {
            internal string ReferringPath, OriginalReference, Candidate, ExpectedHash;
            internal Dictionary<string, object> Describe() => new Dictionary<string, object>
            {
                ["referring_path"] = ReferringPath, ["original_reference"] = OriginalReference, ["new_path"] = Candidate,
                ["expected_sha256"] = ExpectedHash
            };
        }

        private string Scope(Document doc)
        {
            if (doc == null) throw new SectionException("no_document_context", "This target has no active document context.");
            return _revision.Current(doc) + "|" + DocumentContext.Fingerprint(doc) + "|" +
                (doc.IsClear ? "empty" : AnalysisRevision.Current(doc)) + "|" + Dirty(doc);
        }

        private static void ReadOpening(SectionArguments args, Document doc, Plan plan)
        {
            plan.ReplaceOpen = args.Boolean("replace_open", false);
            plan.Discard = args.Boolean("discard_unsaved", false);
            if (!doc.IsClear && !plan.ReplaceOpen)
                throw new SectionException("replace_confirmation_required", "Explicitly identify the current document as the one to replace.");
            if (Dirty(doc) == "unknown" || (Dirty(doc) == "modified" && !plan.Discard))
                throw new SectionException("unsaved_changes", "Save and verify the current document before previewing replacement.");
        }

        internal Dictionary<string, object> Preview(Dictionary<string, object> payload)
        {
            try
            {
                var args = new SectionArguments(payload);
                var doc = Active;
                var scope = Scope(doc);
                var supplied = Json.Str(payload, "expected_document_fingerprint");
                if (supplied != DocumentContext.Fingerprint(doc) ||
                    args.Text("expected_model_revision") != _revision.Current(doc))
                    throw new SectionException("plan_stale", "The document or model revision changed before preview.");
                var plan = new Plan
                {
                    Operation = args.Text("operation"), Project = args.Text("project_id"),
                    Target = args.Text("target_id"), Scope = scope, Before = supplied,
                    Expires = DateTime.UtcNow.AddMinutes(10)
                };
                if (!Operations.Contains(plan.Operation))
                    throw new SectionException("capability_unavailable", "This operation is unavailable on this add-in.");
                var request = args.Object("request");
                Parse(doc, plan, request);
                var evidence = Evidence(doc, plan);
                var planId = _plans.Add(ApplyRoute, scope, plan, evidence);
                var reply = new Dictionary<string, object>
                {
                    ["status"] = "preview", ["operation"] = plan.Operation, ["project_id"] = plan.Project,
                    ["target_id"] = plan.Target, ["plan_id"] = planId, ["expires_at"] = plan.Expires.ToString("o"),
                    ["document_fingerprint"] = plan.Before, ["model_revision"] = _revision.Current(doc),
                    ["expected_analysis_revision"] = doc.IsClear ? null : AnalysisRevision.Current(doc),
                    ["before"] = DocumentContext.Describe(doc, true), ["evidence"] = evidence,
                    ["dependency_coverage"] = "conservative", ["may_require_recheck"] = AnalysisCategories
                };
                if (plan.Discard || IsCheckpointOperation(plan.Operation) ||
                    new[] { "relink", "publish", "apply_model", "apply_items", "restore", "edit_links" }.Contains(plan.Operation))
                {
                    plan.Summary = Json.Write(reply);
                    plan.Approval = CanonicalPayload.Hash(reply);
                    reply["approval_id"] = plan.Approval;
                    reply["approval_summary"] = plan.Summary;
                }
                return reply;
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
            catch (IOException) { return SpatialService.Failure(new SectionException("input_unavailable", "A required file cannot be read.")); }
            catch (UnauthorizedAccessException) { return SpatialService.Failure(new SectionException("input_unavailable", "A required file is inaccessible.")); }
        }

        private void Parse(Document doc, Plan plan, SectionArguments args)
        {
            switch (plan.Operation)
            {
                case "open":
                    args.Keys("path", "replace_open", "discard_unsaved");
                    ReadOpening(args, doc, plan);
                    plan.Files = new[] { InputFile(args.Text("path")) };
                    break;
                case "create":
                    args.Keys("path", "files", "replace_open", "discard_unsaved");
                    ReadOpening(args, doc, plan);
                    plan.Path = OutputFile(args.Text("path"), ".nwf");
                    plan.Files = ReadFiles(args, 0);
                    break;
                case "append":
                    args.Keys("files");
                    RequireFederation(doc);
                    plan.Files = ReadFiles(args, 1);
                    break;
                case "remove":
                    args.Keys("model_guids");
                    plan.Path = Checkpoint(doc);
                    plan.Models = args.Array("model_guids", 1, 100).Select(value => SectionArguments.String(value, "model_guids"))
                        .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
                    if (plan.Models.Length >= doc.Models.Count)
                        throw new SectionException("document_restricted", "Removal requires at least one source to remain.");
                    foreach (var id in plan.Models) RemovableNwc(doc, id);
                    break;
                case "replace":
                    args.Keys("model_guid", "path");
                    plan.Path = Checkpoint(doc);
                    plan.Models = new[] { args.Text("model_guid") };
                    RemovableNwc(doc, plan.Models[0]);
                    plan.Files = new[] { InputFile(args.Text("path")) };
                    if (Format(plan.Files[0]) != ".nwc")
                        throw new SectionException("format_unsupported", "Replacement currently supports individual NWC sources.");
                    break;
                case "merge":
                    args.Keys("path", "incoming_review");
                    plan.Path = Checkpoint(doc);
                    plan.Files = new[] { InputFile(args.Text("path")) };
                    if (Format(plan.Files[0]) == ".nwc" || SamePath(plan.Files[0], plan.Path))
                        throw new SectionException("format_unsupported", "Merge accepts another NWF or NWD document.");
                    var incoming = args.Object("incoming_review");
                    incoming.Keys("top_level_saved_sets", "top_level_viewpoints", "top_level_clash_tests");
                    var local = CoordinationInventory(doc);
                    foreach (var key in local.Keys)
                    {
                        var names = incoming.Array(key, 0, 2000).Select(value => (string)value);
                        if (names.Intersect((string[])local[key], StringComparer.OrdinalIgnoreCase).Any())
                            throw new SectionException("merge_conflict", "An incoming top-level review name already exists: " + key);
                    }
                    plan.IncomingReview = args.Raw("incoming_review");
                    break;
                case "relink":
                    args.Keys("source_path", "destination", "replace_open", "mappings");
                    ReadOpening(args, doc, plan);
                    plan.ReopenSource = InputFile(args.Text("source_path"));
                    if (Format(plan.ReopenSource) != ".nwf")
                        throw new SectionException("format_unsupported", "Relinking requires a local source NWF.");
                    plan.Path = OutputFile(args.Text("destination"), ".nwf");
                    plan.Mappings = args.Array("mappings", 1, 100)
                        .Select(raw => SectionArguments.Object(raw, "mappings"))
                        .Select(mapping => new ReferenceMapping
                        {
                            ReferringPath = InputFile(mapping.Text("referring_path")),
                            OriginalReference = mapping.Text("original_reference"),
                            Candidate = InputFile(mapping.Text("new_path")),
                            ExpectedHash = mapping.Text("expected_sha256")
                        }).ToArray();
                    if (plan.Mappings.Select(mapping => mapping.ReferringPath + "\n" + mapping.OriginalReference)
                        .Distinct(StringComparer.OrdinalIgnoreCase).Count() != plan.Mappings.Length)
                        throw new SectionException("ambiguous_reference", "Provide one mapping per referring file and reference.");
                    plan.Files = new[] { plan.ReopenSource }.Concat(plan.Mappings.Select(mapping => mapping.Candidate))
                        .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
                    break;
                case "refresh":
                    args.Keys();
                    plan.Path = Checkpoint(doc);
                    plan.Files = doc.Models.Select(model => model.FileName)
                        .Distinct(StringComparer.OrdinalIgnoreCase).Select(InputFile).ToArray();
                    break;
                case "publish":
                    args.Keys("path", "title", "author", "subject", "comments", "file_version",
                        "exclude_hidden", "embed_xrefs", "allow_resave", "prevent_property_export", "readiness_manifest");
                    if (doc.IsClear) throw new SectionException("no_document", "Open the deliverable source document first.");
                    plan.Path = OutputFile(args.Text("path"), ".nwd");
                    plan.Title = args.Text("title", "");
                    plan.Author = args.Text("author", "");
                    plan.Subject = args.Text("subject", "");
                    plan.Comments = args.Text("comments", "");
                    var version = args.Choice("file_version", "Current", Enum.GetNames(typeof(DocumentFileVersion)));
                    plan.FileVersion = (DocumentFileVersion)Enum.Parse(typeof(DocumentFileVersion), version);
                    plan.ExcludeHidden = args.Boolean("exclude_hidden", false);
                    plan.EmbedXrefs = args.Boolean("embed_xrefs", true);
                    plan.AllowResave = args.Boolean("allow_resave", true);
                    plan.PreventPropertyExport = args.Boolean("prevent_property_export", false);
                    plan.ReadinessManifest = args.Raw("readiness_manifest");
                    if (Format(doc.FileName) == ".nwf")
                        plan.Files = doc.Models.Select(model => model.FileName)
                            .Distinct(StringComparer.OrdinalIgnoreCase).Select(InputFile).ToArray();
                    break;
                case "apply_model":
                    args.Keys("model_guid", "native_transform", "units");
                    RequireFederation(doc);
                    plan.Model = args.Text("model_guid");
                    SelectModel(doc, plan.Model);
                    plan.Matrix = ReadMatrix(args);
                    if (args.Has("units"))
                    {
                        var unit = args.Choice("units", "", Enum.GetNames(typeof(Units)));
                        plan.ModelUnits = (Units)Enum.Parse(typeof(Units), unit);
                        if (!SectionVector.Finite(UnitConversion.ScaleFactor(plan.ModelUnits.Value, Units.Meters)) ||
                            UnitConversion.ScaleFactor(plan.ModelUnits.Value, Units.Meters) <= 0)
                            throw new SectionException("units_unavailable", "Supply a supported length unit.");
                    }
                    break;
                case "restore":
                    args.Keys("checkpoint_id");
                    RequireFederation(doc);
                    plan.Restore = args.Text("checkpoint_id");
                    var previous = (Plan)_checkpoints.Spec(plan.Restore, ApplyRoute, plan.Scope);
                    if (previous.Target != plan.Target || previous.Project != plan.Project)
                        throw new SectionException("plan_stale", "The checkpoint belongs to another project or target.");
                    plan.Model = previous.Model;
                    plan.Matrix = previous.Matrix;
                    plan.ModelUnits = previous.ModelUnits;
                    plan.ItemPaths = previous.ItemPaths;
                    break;
                case "apply_items":
                    args.Keys("path_ids", "native_transform");
                    RequireFederation(doc);
                    plan.ItemPaths = ReadPaths(args);
                    plan.Matrix = ReadMatrix(args);
                    foreach (var path in plan.ItemPaths)
                        if (!GeometryItem(doc, path).Geometry.PermanentOverrideTransform.IsIdentity())
                            throw new SectionException("existing_override", "This item has an existing override. Restore or reset it explicitly.");
                    break;
                case "edit_links":
                    args.Keys("action", "path_id", "link_id", "name", "url");
                    RequireFederation(doc);
                    plan.LinkMode = args.Choice("action", "", "create", "update", "remove");
                    plan.LinkPath = args.Text("path_id");
                    if (plan.LinkMode != "create") plan.LinkBefore = args.Text("link_id");
                    if (plan.LinkMode != "remove")
                    {
                        plan.LinkName = args.Text("name");
                        plan.LinkUrl = args.Text("url");
                        if (!Uri.TryCreate(plan.LinkUrl, UriKind.Absolute, out var link) ||
                            (link.Scheme != Uri.UriSchemeHttps && link.Scheme != Uri.UriSchemeHttp) ||
                            link.UserInfo.Length != 0)
                            throw new SectionException("invalid_link", "Use an inert HTTP(S) URL without user info.");
                    }
                    break;
            }
        }

        private static string[] ReadFiles(SectionArguments args, int min)
        {
            var files = args.Array("files", min, 100).Select(value => InputFile(SectionArguments.String(value, "files"))).ToArray();
            if (files.Distinct(StringComparer.OrdinalIgnoreCase).Count() != files.Length)
                throw new SectionException("duplicate_source", "Each source file may appear only once.");
            return files;
        }

        private static string[] ReadPaths(SectionArguments args) =>
            args.Array("path_ids", 1, 100).Select(value => SectionArguments.String(value, "path_ids"))
                .Distinct(StringComparer.Ordinal).ToArray();

        private static ModelItem GeometryItem(Document doc, string path)
        {
            var item = NavisContext.Resolve(doc, path);
            if (item == null || NavisContext.PathId(doc, item) != path || !item.HasGeometry || item.Children.Any())
                throw new SectionException("geometry_item_required", "Supply a revision-bound leaf geometry item.");
            return item;
        }

        private static Dictionary<string, object> ItemTransform(Document doc, string path)
        {
            var item = GeometryItem(doc, path);
            var geometry = item.Geometry;
            return new Dictionary<string, object>
            {
                ["path_id"] = path, ["source_model_guid"] = doc.Models[NavisContext.ModelIndexFromPath(path)].Guid.ToString("D"),
                ["original_transform"] = TransformValues(geometry.OriginalTransform),
                ["permanent_override"] = TransformValues(geometry.PermanentOverrideTransform),
                ["permanent_transform"] = TransformValues(geometry.PermanentTransform),
                ["active_transform"] = TransformValues(geometry.ActiveTransform)
            };
        }

        private static void RequireFederation(Document doc)
        {
            if (doc.IsClear || !WritableFederation(doc))
                throw new SectionException("document_restricted", "Use a writable local NWF or an unsaved federation.");
        }

        private static string Checkpoint(Document doc)
        {
            RequireFederation(doc);
            if (Dirty(doc) != "clean" || Format(doc.FileName) != ".nwf")
                throw new SectionException("checkpoint_required", "Save the local NWF and verify it before requesting this operation.");
            return InputFile(doc.FileName);
        }

        private static Model RemovableNwc(Document doc, string id)
        {
            var model = SelectModel(doc, id);
            if (Format(model.FileName) != ".nwc" ||
                doc.Models.Any(item => Format(item.FileName) != ".nwc") ||
                doc.Models.GroupBy(item => item.FileName, StringComparer.OrdinalIgnoreCase).Any(group => group.Count() != 1))
                throw new SectionException("file_ordinal_unverified", "The current removal path requires distinct, individual NWC inputs.");
            return model;
        }

        private static Model SelectModel(Document doc, string id)
        {
            if (!Guid.TryParse(id, out var guid)) throw SectionArguments.Invalid("model_guid", "a model GUID");
            var matches = doc.Models.Where(model => model.Guid == guid).Take(2).ToArray();
            if (matches.Length != 1) throw new SectionException("model_ambiguous", "The model GUID must resolve to exactly one loaded source.");
            return matches[0];
        }

        private static double[][] ReadMatrix(SectionArguments args)
        {
            var matrix = args.Array("native_transform", 3, 3)
                .Select(row => SectionArguments.List(row, "native_transform", 4, 4)
                    .Select(value => SectionArguments.Numeric(value, "native_transform")).ToArray()).ToArray();
            var lengths = matrix.Select(row => Math.Sqrt(row.Take(3).Sum(v => v * v))).ToArray();
            var determinant = matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1]) -
                matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0]) +
                matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0]);
            if (lengths[0] <= 1e-9 || !SectionVector.Finite(determinant) || determinant <= 0 ||
                lengths.Any(length => Math.Abs(length / lengths[0] - 1) > 1e-8) ||
                Math.Abs(determinant / Math.Pow(lengths[0], 3) - 1) > 1e-8)
                throw new SectionException("transform_unsupported", "Use a proper rotation and uniform positive scale.");
            return matrix;
        }

        private Dictionary<string, object> Evidence(Document doc, Plan plan)
        {
            if (plan.Operation == "append") RequireFederation(doc);
            if ((plan.Operation == "append" || plan.Operation == "replace") && doc.Models.Any(model => plan.Files.Any(file =>
                    SamePath(file, model.FileName) || SamePath(file, model.SourceFileName))))
                throw new SectionException("duplicate_source", "A requested file is already present in the federation.");
            return new Dictionary<string, object>
            {
                ["inputs"] = plan.Files.Select(path => Stamp(InputFile(path))).ToArray(),
                ["destination"] = plan.Path == null ? null : IsCheckpointOperation(plan.Operation) ? Stamp(Checkpoint(doc)) :
                    OutputFile(plan.Path, plan.Operation == "publish" ? ".nwd" : ".nwf"),
                ["model_before"] = plan.Model == null ? null : ModelInfo(SelectModel(doc, plan.Model)),
                ["affected_models"] = plan.Models.Select(id => ModelInfo(RemovableNwc(doc, id))).ToArray(),
                ["affected_items"] = plan.ItemPaths.Select(path => ItemTransform(doc, path)).ToArray(),
                ["link_change"] = plan.LinkPath == null ? null : LinkEvidence(doc, plan),
                ["coordination_before"] = IsCheckpointOperation(plan.Operation) ? CoordinationInventory(doc) : null,
                ["schedule_attachment_audit"] = IsCheckpointOperation(plan.Operation) ? TimeLinerService.Audit(doc) : null,
                ["incoming_review"] = plan.IncomingReview,
                ["relink_mappings"] = plan.Mappings.Select(mapping => mapping.Describe()).ToArray(),
                ["readiness_manifest"] = plan.ReadinessManifest,
                ["review_revision"] = plan.Discard || plan.Operation == "publish" || IsCheckpointOperation(plan.Operation)
                    ? new[] { _revision.DocumentEdits, _revision.Hyperlinks } : null,
                ["native_transform"] = plan.Matrix, ["requested_units"] = plan.ModelUnits?.ToString(),
                ["discard_unsaved"] = plan.Discard, ["file_version"] = plan.FileVersion.ToString(),
                ["publish_options"] = plan.Operation == "publish" ? new Dictionary<string, object>
                {
                    ["title"] = plan.Title, ["author"] = plan.Author, ["subject"] = plan.Subject, ["comments"] = plan.Comments,
                    ["allow_resave"] = plan.AllowResave, ["exclude_hidden"] = plan.ExcludeHidden, ["embed_xrefs"] = plan.EmbedXrefs,
                    ["prevent_property_export"] = plan.PreventPropertyExport
                } : null
            };
        }

        private static bool IsCheckpointOperation(string operation)
            => operation == "refresh" || operation == "remove" || operation == "replace" || operation == "merge";

        internal Dictionary<string, object> Apply(Dictionary<string, object> payload, JobManager.Job job)
        {
            var result = new MutationResult(ApplyRoute)
            {
                JobId = job?.Id ?? "", TargetId = Json.Str(payload, "target_id"),
                FingerprintBefore = Json.Str(payload, "expected_document_fingerprint"),
                IdempotencyKey = Json.Str(payload, "idempotency_key"),
                VerificationSource = VerificationSources.DocumentReread,
                Requested = 1
            };
            var planId = Json.Str(payload, "plan_id");
            result.Detail["plan_id"] = planId;
            var doc = Active;
            var started = false;
            try
            {
                var configured = Environment.GetEnvironmentVariable("NAVISCOORD_READ_ONLY") ?? "";
                if (new[] { "1", "true", "yes" }.Contains(configured, StringComparer.OrdinalIgnoreCase))
                    throw new SectionException("read_only", "The host is configured for read-only use.");
                if (job == null) throw new SectionException("job_required", "Submit this operation as a pinned job.");
                if (string.IsNullOrWhiteSpace(result.IdempotencyKey) || string.IsNullOrWhiteSpace(planId))
                    throw SectionArguments.Invalid("apply", "a preview plan_id and idempotency_key");
                if (IdempotencyLedger.TryGet(result.IdempotencyKey, ApplyRoute, result.FingerprintBefore, out var replay))
                {
                    if (Json.Str(replay, "plan_id") != planId || Json.Str(replay, "target_id") != result.TargetId)
                        throw new SectionException("idempotency_conflict", "This idempotency key belongs to another request.");
                    return replay;
                }
                var scope = Scope(doc);
                var plan = (Plan)_plans.Spec(planId, ApplyRoute, scope);
                if (plan.Target != result.TargetId || plan.Before != result.FingerprintBefore ||
                    _revision.Current(doc) != Json.Str(payload, "expected_model_revision") ||
                    plan.Project != Json.Str(payload, "project_id"))
                    throw new SectionException("plan_stale", "The project or document does not match this preview.");
                if (plan.Approval != null)
                    result.Detail["approval"] = ReviewApproval.ProjectDecision(plan.Approval, plan.Project, plan.Before, plan.Summary);
                foreach (var mapping in plan.Mappings)
                    if (!string.Equals(mapping.ExpectedHash, ContentHash(InputFile(mapping.Candidate)), StringComparison.OrdinalIgnoreCase))
                        throw new SectionException("plan_stale", "The verified relink candidate changed after preview.");
                _plans.Consume(planId, ApplyRoute, scope, Evidence(doc, plan));
                started = true;
                result.Detail["project_operation"] = plan.Operation;
                Run(doc, plan, result);
            }
            catch (SectionException error) { result.Detail["error"] = error.Code; result.Fail(error.Message); }
            catch (Exception error) when (error is IOException || error is InvalidOperationException ||
                error is UnauthorizedAccessException || error is ArgumentException || error is NotSupportedException ||
                error is DocumentFileException)
            {
                result.Detail["error"] = started ? "verification_incomplete" : "input_unavailable";
                result.Fail(error.Message);
            }
            result.FingerprintAfter = DocumentContext.Fingerprint(Active);
            if (Active != null)
            {
                result.Detail["model_revision"] = _revision.Current(Active);
                if (!Active.IsClear) result.Detail["analysis_revision"] = AnalysisRevision.Current(Active);
            }
            if (started)
            {
                if (Json.Str(result.Detail, "project_operation") != "publish")
                    result.Detail["recheck"] = AnalysisCategories;
                if (IsCheckpointOperation(Json.Str(result.Detail, "project_operation")) && Active != null && !Active.IsClear)
                    result.Detail["schedule_attachment_audit"] = TimeLinerService.Audit(Active);
                var reply = result.ToJson();
                IdempotencyLedger.Remember(result.IdempotencyKey, reply);
                return reply;
            }
            return result.ToJson();
        }

        private void Run(Document doc, Plan plan, MutationResult result)
        {
            switch (plan.Operation)
            {
                case "open":
                    result.Detail["previous_document"] = DocumentContext.Describe(doc, true);
                    result.Applied = 1;
                    if (ReadNative(path => doc.TryOpenFile(path), plan.Files[0], result) &&
                        !doc.IsClear && doc.Models.Count > 0 && SamePath(doc.FileName, plan.Files[0]))
                    {
                        result.Verified = 1;
                        result.Detail["opened_models"] = doc.Models.Count;
                    }
                    else result.Fail("The requested document and its file references were not verified.");
                    Invalidate();
                    break;
                case "create":
                    result.Detail["previous_document"] = DocumentContext.Describe(doc, true);
                    result.Applied = 1;
                    if (!doc.IsClear) doc.Clear();
                    Invalidate();
                    Append(doc, plan, result, create: true);
                    break;
                case "append":
                    Append(doc, plan, result, create: false);
                    break;
                case "remove":
                    Remove(doc, plan, result);
                    break;
                case "replace":
                    Replace(doc, plan, result);
                    break;
                case "merge":
                    result.Detail["checkpoint"] = plan.Path;
                    result.Applied = 1;
                    if (ReadNative(doc.TryMergeFile, InputFile(plan.Files[0]), result))
                    {
                        var after = CoordinationInventory(doc);
                        result.Detail["coordination_after"] = after;
                        var incoming = new SectionArguments((Dictionary<string, object>)plan.IncomingReview);
                        if (after.All(entry => incoming.Array(entry.Key).Cast<string>().All(name => ((string[])entry.Value).Contains(name))))
                            result.Verified = 1;
                        else result.Fail("At least one expected top-level review name was not verified after merge.");
                    }
                    else result.Fail("The host did not verify merge.");
                    Invalidate();
                    break;
                case "relink":
                    Relink(doc, plan, result);
                    break;
                case "refresh":
                    result.Detail["checkpoint"] = plan.Path;
                    var inventoryBefore = CanonicalPayload.Hash(doc.Models.Select(ModelInfo).ToArray());
                    var updated = ReadNative(_ => doc.UpdateFiles(), plan.Path, result);
                    if (updated && !doc.IsClear && SamePath(doc.FileName, plan.Path))
                    {
                        result.Applied = result.Verified = 1;
                        result.Detail["refresh_state"] = "updated";
                        Invalidate();
                    }
                    else if (!Json.Bool(result.Detail, "reference_resolution_blocked") && !doc.IsClear &&
                        SamePath(doc.FileName, plan.Path) &&
                        inventoryBefore == CanonicalPayload.Hash(doc.Models.Select(ModelInfo).ToArray()))
                    {
                        result.Requested = 0;
                        result.Detail["refresh_state"] = "no_changes_observed";
                    }
                    else
                    {
                        result.Applied = 1;
                        result.Fail("Navisworks did not verify the full refresh. Recheck the current inventory before retrying.");
                        Invalidate();
                    }
                    break;
                case "publish":
                    Publish(doc, plan, result);
                    break;
                case "apply_model":
                case "restore":
                    if (plan.ItemPaths.Length > 0) TransformItems(doc, plan, result);
                    else Transform(doc, plan, result);
                    break;
                case "apply_items":
                    TransformItems(doc, plan, result);
                    break;
                case "edit_links":
                    ApplyLink(doc, plan, result);
                    break;
            }
        }

        private void Invalidate()
        {
            _revision.Invalidate();
            AnalysisRevision.Invalidate();
        }

        private void Remove(Document doc, Plan plan, MutationResult result, bool replacing = false)
        {
            result.Requested = plan.Models.Length;
            result.Detail["checkpoint"] = plan.Path;
            var removed = new List<string>();
            result.Detail["verified_removed_models"] = removed;
            foreach (var id in plan.Models)
            {
                var model = RemovableNwc(doc, id);
                var before = new HashSet<Guid>(doc.Models.Select(item => item.Guid));
                before.Remove(model.Guid);
                var index = doc.Models.IndexOf(model);
                if (!replacing) result.Applied++;
                var accepted = doc.TryRemoveFile(index);
                Invalidate();
                if (!accepted || !before.SetEquals(doc.Models.Select(item => item.Guid)))
                {
                    result.Fail("The model inventory differs from the planned removal. Inspect the active federation and checkpoint.");
                    break;
                }
                removed.Add(id);
                result.Verified++;
            }
            result.Detail["coordination_after"] = CoordinationInventory(doc);
        }

        private void Replace(Document doc, Plan plan, MutationResult result)
        {
            result.Detail["checkpoint"] = plan.Path;
            var original = RemovableNwc(doc, plan.Models[0]);
            var originalUnits = original.Units;
            using (var originalTransform = new Transform3D(original.Transform))
            {
                var prior = new HashSet<Guid>(doc.Models.Select(item => item.Guid));
                var accepted = ReadNative(doc.TryAppendFile, InputFile(plan.Files[0]), result);
                result.Applied = 1;
                Invalidate();
                var added = doc.Models.Where(item => !prior.Contains(item.Guid)).ToArray();
                if (!accepted || added.Length != 1 || added[0].Units != originalUnits || !SamePath(added[0].FileName, plan.Files[0]))
                {
                    result.Fail("A compatible replacement could not be verified. The original model was retained.");
                    return;
                }
                var incoming = added[0].Guid.ToString("D");
                doc.Models.SetModelUnitsAndTransform(added[0], originalUnits, originalTransform, false);
                var replacement = SelectModel(doc, incoming);
                result.Detail["replacement_model"] = ModelInfo(replacement);
                if (replacement.Units != originalUnits || !replacement.Transform.TolerantEquals(originalTransform, 1e-8))
                {
                    result.Fail("The replacement placement could not be verified. The original model was retained.");
                    return;
                }
                result.Detail["reference_reconciliation"] = "required";
                Remove(doc, plan, result, replacing: true);
            }
        }

        private void Relink(Document doc, Plan plan, MutationResult result)
        {
            result.Detail["recovery_source"] = plan.ReopenSource;
            result.Detail["previous_document"] = DocumentContext.Describe(doc, true);
            result.Applied = 1;
            var baseline = SamePath(doc.FileName, plan.ReopenSource) && !doc.IsClear ? CoordinationInventory(doc) : null;
            var used = new HashSet<ReferenceMapping>();
            var opened = ReadNative(doc.TryOpenFile, InputFile(plan.ReopenSource), result, plan.Mappings, used);
            Invalidate();
            if (!opened || used.Count != plan.Mappings.Length || doc.IsClear)
            {
                result.Fail("The mapped open did not resolve every approved reference. Inspect the active document before retrying.");
                return;
            }
            var destination = OutputFile(plan.Path, ".nwf");
            var saved = SaveHandlers.SaveAs(new Dictionary<string, object>
            {
                ["path"] = destination, ["expected_document_fingerprint"] = DocumentContext.Fingerprint(doc), ["target_id"] = plan.Target
            });
            result.Detail["save"] = saved;
            if (Json.Str(saved, "status") != "completed" || !ReadNative(doc.TryOpenFile, InputFile(destination), result))
            {
                result.Fail("The recovered copy could not be saved and reopened without the remapping handler.");
                return;
            }
            Invalidate();
            var paths = doc.Models.Select(model => model.FileName).ToArray();
            if (!SamePath(doc.FileName, destination) || plan.Mappings.Any(mapping => !paths.Any(path => SamePath(path, mapping.Candidate))))
            {
                result.Fail("The recovered file did not retain all of the verified reference paths.");
                return;
            }
            var after = CoordinationInventory(doc);
            result.Detail["coordination_after"] = after;
            result.Detail["review_preservation"] = baseline == null ? "baseline_unavailable" : "top_level_inventory_rechecked";
            if (baseline != null && CanonicalPayload.Hash(baseline) != CanonicalPayload.Hash(after))
            {
                result.Fail("The top-level review inventory differs after relink.");
                return;
            }
            result.Verified = 1;
        }

        private void Append(Document doc, Plan plan, MutationResult result, bool create)
        {
            var rows = new List<Dictionary<string, object>>();
            result.Detail["files"] = rows;
            result.Requested = plan.Files.Length + (create ? 1 : 0);
            foreach (var file in plan.Files)
            {
                var row = new Dictionary<string, object> { ["path"] = file, ["status"] = "attempted" };
                rows.Add(row);
                var prior = new HashSet<Guid>(doc.Models.Select(model => model.Guid));
                result.Applied++;
                var path = InputFile(file);
                var accepted = ReadNative(doc.TryAppendFile, path, result);
                var added = doc.Models.Where(model => !prior.Contains(model.Guid)).Select(ModelInfo).ToArray();
                row["added_models"] = added;
                if (accepted && added.Length > 0)
                {
                    row["status"] = "verified";
                    result.Verified++;
                }
                else
                {
                    row["status"] = "verification_incomplete";
                    result.Fail("The append could not be verified for " + file);
                }
                Invalidate();
            }
            if (!create) return;
            if (result.Verified != plan.Files.Length)
            {
                result.Fail("The destination was not saved because initial federation append was incomplete.");
                return;
            }
            if (doc.IsClear)
            {
                result.Detail["empty_session"] = true;
                result.Fail("The host has an empty session. A clear document cannot be persisted as a verified NWF.");
                return;
            }
            var saved = SaveHandlers.SaveAs(new Dictionary<string, object>
            {
                ["path"] = OutputFile(plan.Path, ".nwf"),
                ["expected_document_fingerprint"] = DocumentContext.Fingerprint(doc),
                ["target_id"] = plan.Target
            });
            result.Detail["save"] = saved;
            if (Json.Str(saved, "status") == "completed" && SamePath(doc.FileName, plan.Path))
                result.Verified++;
            else result.Fail("The new federation could not be saved and verified.");
        }

        private static bool ReadNative(Func<string, bool> action, string path, MutationResult result,
            ReferenceMapping[] mappings = null, HashSet<ReferenceMapping> used = null)
        {
            var references = new List<Dictionary<string, object>>();
            if (result.Detail.TryGetValue("reference_checks", out var prior))
                references = (List<Dictionary<string, object>>)prior;
            result.Detail["reference_checks"] = references;
            var denied = false;
            EventHandler<FileResolvingEventArgs> resolving = (_, args) =>
            {
                if (args.FileReferenceType == FileReferenceType.Embedded) return;
                var raw = args.FileReference ?? "";
                var referring = IsLocalPath(args.ReferringFileName) ? args.ReferringFileName : path;
                try
                {
                    var mapping = mappings?.SingleOrDefault(item => SamePath(item.ReferringPath, referring) &&
                        SamePath(item.OriginalReference, raw));
                    var candidate = mapping?.Candidate ??
                        (Path.IsPathRooted(raw) ? raw : Path.Combine(Path.GetDirectoryName(referring), raw));
                    candidate = InputFile(candidate);
                    if (mapping != null)
                    {
                        args.ResolvedFileReference = candidate;
                        if (args.ResolveToOpen) args.FileNameToOpen = candidate;
                        used.Add(mapping);
                        args.Handled = true;
                    }
                    references.Add(new Dictionary<string, object> { ["reference"] = raw, ["resolved_path"] = candidate,
                        ["referring_path"] = referring, ["status"] = "available" });
                }
                catch (Exception error) when (error is SectionException || error is IOException ||
                    error is ArgumentException || error is UnauthorizedAccessException)
                {
                    denied = true;
                    args.Handled = true;
                    references.Add(new Dictionary<string, object> { ["reference"] = raw, ["referring_path"] = referring,
                        ["status"] = "unavailable_or_restricted" });
                }
            };
            EventHandler<FileInteractiveResolvingEventArgs> interactive = (_, args) =>
            {
                denied = true;
                args.Response = FileResolutionResponse.Cancel;
                args.Handled = true;
            };
            Autodesk.Navisworks.Api.Application.FileResolving += resolving;
            Autodesk.Navisworks.Api.Application.FileInteractiveResolving += interactive;
            try { return action(path) && !denied; }
            finally
            {
                Autodesk.Navisworks.Api.Application.FileInteractiveResolving -= interactive;
                Autodesk.Navisworks.Api.Application.FileResolving -= resolving;
                if (denied) result.Detail["reference_resolution_blocked"] = true;
            }
        }

        private static void Publish(Document doc, Plan plan, MutationResult result)
        {
            var destination = OutputFile(plan.Path, ".nwd");
            var stage = Path.Combine(Path.GetDirectoryName(destination), ".naviscoord-" + Guid.NewGuid().ToString("N") + ".nwd");
            result.VerificationSource = VerificationSources.FilesystemAndDocumentReread;
            using (var options = new NwdExportOptions
            {
                FileVersion = (int)plan.FileVersion, ExcludeHiddenItems = plan.ExcludeHidden, EmbedXrefs = plan.EmbedXrefs,
                PreventObjectPropertyExport = plan.PreventPropertyExport
            })
            using (var properties = new PublishProperties
            {
                Title = plan.Title, Author = plan.Author, Subject = plan.Subject, Comments = plan.Comments, AllowResave = plan.AllowResave
            })
            {
                result.Applied = 1;
                try
                {
                    if (!doc.TryPublishFile(stage, options, properties))
                    {
                        result.Fail("Navisworks rejected the native publish request.");
                        return;
                    }
                    var file = new FileInfo(stage);
                    if (!file.Exists || file.Length == 0 || Autodesk.Navisworks.Api.Application.TryLoadDocumentInfo(stage) == null)
                    {
                        result.Fail("The staged NWD did not pass native metadata inspection.");
                        return;
                    }
                    File.Move(stage, destination);
                    result.Detail["artifact"] = new Dictionary<string, object>
                        {
                            ["path"] = destination, ["bytes"] = file.Length, ["verification"] = "native_metadata",
                            ["sha256"] = ContentHash(destination)
                        };
                    result.Detail["release_verification"] = "isolated_reopen_required";
                    result.Verified = 1;
                }
                finally { if (File.Exists(stage)) File.Delete(stage); }
            }
        }

        private void Transform(Document doc, Plan plan, MutationResult result)
        {
            var model = SelectModel(doc, plan.Model);
            var prior = model.Transform;
            var units = plan.ModelUnits ?? model.Units;
            var saved = new Plan { Model = plan.Model, Matrix = TransformValues(prior), ModelUnits = model.Units,
                Project = plan.Project, Target = plan.Target };
            var matrix = plan.Matrix;
            using (var next = NativeTransform(matrix))
            {
                result.Detail["model_before"] = ModelInfo(model);
                result.Applied = 1;
                doc.Models.SetModelUnitsAndTransform(model, units, next, false);
                Invalidate();
                var after = SelectModel(doc, plan.Model);
                result.Detail["model_after"] = ModelInfo(after);
                if (after.Units != units || !after.Transform.TolerantEquals(next, 1e-8))
                {
                    result.Fail("The applied source transform and units did not match the requested values.");
                    return;
                }
                result.Verified = 1;
                result.Detail["checkpoint_id"] = _checkpoints.Add(ApplyRoute, Scope(doc), saved, ModelInfo(after));
            }
        }

        private void TransformItems(Document doc, Plan plan, MutationResult result)
        {
            var items = plan.ItemPaths.Select(path => GeometryItem(doc, path)).ToArray();
            var restore = plan.Operation == "restore";
            using (var transform = restore ? new Transform3D() : NativeTransform(plan.Matrix))
            {
                result.Requested = items.Length;
                result.Detail["items_before"] = plan.ItemPaths.Select(path => ItemTransform(doc, path)).ToArray();
                result.Applied = items.Length;
                if (restore)
                    doc.Models.ResetPermanentTransform(items);
                else
                    doc.Models.OverridePermanentTransform(items, transform, false);
                Invalidate();
                result.Detail["items_after"] = plan.ItemPaths.Select(path => ItemTransform(doc, path)).ToArray();
                result.Verified = plan.ItemPaths.Count(path =>
                    GeometryItem(doc, path).Geometry.PermanentOverrideTransform.TolerantEquals(transform, 1e-8));
                if (result.Verified != result.Requested)
                {
                    result.Fail("One or more permanent overrides did not match the requested state.");
                    return;
                }
                if (!restore)
                    result.Detail["checkpoint_id"] = _checkpoints.Add(ApplyRoute, Scope(doc), new Plan
                    {
                        ItemPaths = plan.ItemPaths, Target = plan.Target, Project = plan.Project
                    }, result.Detail["items_after"]);
            }
        }

        internal static Transform3D NativeTransform(double[][] matrix)
        {
            using (var linear = new Matrix3(matrix[0][0], matrix[0][1], matrix[0][2],
                matrix[1][0], matrix[1][1], matrix[1][2], matrix[2][0], matrix[2][1], matrix[2][2]))
                return new Transform3D(linear, new Vector3D(matrix[0][3], matrix[1][3], matrix[2][3]));
        }

        private static string ContentHash(string path)
        {
            using (var stream = File.OpenRead(path))
            using (var sha = System.Security.Cryptography.SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }

        private static ModelItem LinkItem(Document doc, string path)
        {
            var item = NavisContext.Resolve(doc, path);
            if (item == null || NavisContext.PathId(doc, item) != path)
                throw new SectionException("unresolved_paths", "The target item no longer resolves on this revision.");
            return item;
        }

        private static Dictionary<string, object> LinkEntry(string name, string url) => new Dictionary<string, object>
        {
            ["name"] = name, ["url"] = url, ["link_id"] = CanonicalPayload.Hash(new[] { name, url })
        };

        private static Dictionary<string, object>[] Links(Document doc, ModelItem item)
            => doc.Hyperlinks.GetHyperlinks(item).Select(link => LinkEntry(link.Name, link.URL)).ToArray();

        private static Dictionary<string, object> LinkEvidence(Document doc, Plan plan)
        {
            var current = Links(doc, LinkItem(doc, plan.LinkPath));
            if (plan.LinkBefore != null && current.Count(link => Json.Str(link, "link_id") == plan.LinkBefore) != 1)
                throw new SectionException("link_ambiguous", "Select one uniquely identified link from the current collection.");
            var next = (plan.LinkMode == "remove") ? null : LinkEntry(plan.LinkName, plan.LinkUrl);
            if (next != null && current.Any(link => Json.Str(link, "link_id") != plan.LinkBefore &&
                Json.Str(link, "link_id") == Json.Str(next, "link_id")))
                throw new SectionException("duplicate_link", "The same link is already attached to the item.");
            return new Dictionary<string, object> { ["before"] = current, ["after_entry"] = next, ["path_id"] = plan.LinkPath };
        }

        private static void ApplyLink(Document doc, Plan plan, MutationResult result)
        {
            var item = LinkItem(doc, plan.LinkPath);
            var current = Links(doc, item);
            var intended = current.Where(link => Json.Str(link, "link_id") != plan.LinkBefore).ToList();
            if (plan.LinkMode != "remove") intended.Add(LinkEntry(plan.LinkName, plan.LinkUrl));
            var retained = doc.Hyperlinks.GetHyperlinks(item).Where(link =>
                Json.Str(LinkEntry(link.Name, link.URL), "link_id") != plan.LinkBefore).ToArray();
            using (var collection = new HyperlinkCollection())
            {
                foreach (var link in retained) collection.Add(link);
                if (plan.LinkMode != "remove") collection.Add(new Hyperlink(plan.LinkName, plan.LinkUrl));
                result.Applied = 1;
                doc.Hyperlinks.SetHyperlinks(item, collection);
            }
            var after = Links(doc, LinkItem(doc, plan.LinkPath));
            result.Detail["links_before"] = current;
            result.Detail["links_after"] = after;
            if (intended.Select(link => Json.Str(link, "link_id")).OrderBy(id => id)
                .SequenceEqual(after.Select(link => Json.Str(link, "link_id")).OrderBy(id => id)))
                result.Verified = 1;
            else result.Fail("The host link collection differs from the requested state.");
        }

        private static bool SamePath(string left, string right)
            => string.Equals(left?.Replace('/', '\\'), right?.Replace('/', '\\'), StringComparison.OrdinalIgnoreCase);
    }
}
