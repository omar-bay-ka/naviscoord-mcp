using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.ComApi;
using Autodesk.Navisworks.Api.Interop.ComApi;

namespace NavisCoord
{
    internal sealed class VisibilityViewpoints
    {
        private readonly string _name;
        private readonly string[] _path;
        private readonly GroupItem _folder;
        private readonly bool[] _required;
        private readonly string _clipping;
        internal object Evidence { get; }

        internal VisibilityViewpoints(VisibilityModel model, SectionArguments args)
        {
            var doc = model.Document;
            if (!Equals(doc, Autodesk.Navisworks.Api.Application.MainDocument) || doc.ActiveView == null)
                throw new SectionException("visibility_viewpoint_unavailable", "Save an isolation viewpoint in the main 3D document.");
            _name = args.Text("name");
            _path = args.Has("folder_path") ? VisibilityTargets.Strings(args, "folder_path", 0, 32) : Array.Empty<string>();
            _folder = VisibilityTargets.Folder(doc.SavedViewpoints.RootItem, _path);
            if (_folder.Children.Any(i => VisibilityTargets.Same(i.DisplayName, _name)))
                throw new SectionException("visibility_viewpoint_exists", "A saved item with that name already exists in the destination.");
            _required = model.Required();
            _clipping = doc.ActiveView.GetClippingPlanes();
            using (var camera = doc.ActiveView.CreateViewpointCopy())
            {
                var rotation = camera.Rotation;
                Evidence = new object[]
                {
                    _folder.Guid.ToString(), _clipping, VisibilityService.Mask(_required),
                    camera.Projection.ToString(), camera.Position.X, camera.Position.Y, camera.Position.Z,
                    rotation.A, rotation.B, rotation.C, rotation.D, camera.HeightField, camera.AspectRatio,
                    camera.HasFocalDistance ? (double?)camera.FocalDistance : null,
                    doc.CurrentSelection.SelectedItems.Select(model.Index).OrderBy(i => i).ToArray()
                };
            }
        }

        internal Dictionary<string, object> Destination() => new Dictionary<string, object>
        {
            ["name"] = _name, ["folder_path"] = _path
        };

        internal Dictionary<string, object> Save(VisibilityModel model, bool[] hidden, Action checkScope)
        {
            var doc = model.Document;
            var savedViewpoints = doc.SavedViewpoints;
            var previous = savedViewpoints.CurrentSavedViewpoint as SavedViewpoint;
            using (var camera = doc.ActiveView.CreateViewpointCopy())
            using (var selection = new ModelItemCollection())
            {
                selection.AddRange(doc.CurrentSelection.SelectedItems);
                var witnessHidden = (bool[])hidden.Clone();
                var witnessRequired = (bool[])_required.Clone();
                var witness = model.Roots[0];
                witnessHidden[witness] = !witnessHidden[witness];
                witnessRequired[witness] = !witnessRequired[witness];
                model.CheckInstances(hidden, witnessHidden);
                model.CheckInstances(_required, witnessRequired);
                Exception failure = null;
                SavedViewpoint saved = null;
                var tested = false;
                try
                {
                    var state = ComApiBridge.State;
                    var collection = ComFolder(state.SavedViews());
                    var view = (InwOpView)state.ObjectFactory(nwEObjectType.eObjectType_nwOpView, null, null);
                    view.name = _name;
                    view.ApplyHideAttribs = true;
                    view.ApplyMaterialAttribs = false;
                    view.anonview = (InwOpAnonView)state.CurrentView.Copy();
                    collection.Add(view);
                    var inserted = FindInserted();
                    saved = inserted == null ? null : savedViewpoints.ResolveGuid(inserted.Guid) as SavedViewpoint;
                    if (saved == null || !saved.ContainsVisibilityOverrides || saved.ContainsAppearanceOverrides)
                        throw new InvalidOperationException("The saved viewpoint did not retain independent Hide/Required attributes.");

                    tested = true;
                    model.WriteFlags(hidden, witnessHidden);
                    model.WriteFlags(_required, witnessRequired, required: true);
                    if (!model.Hidden().SequenceEqual(witnessHidden) || !model.Required().SequenceEqual(witnessRequired))
                        throw new InvalidOperationException("The visibility verification markers could not be set.");
                    savedViewpoints.CurrentSavedViewpoint = saved;
                    checkScope();
                    using (var opened = doc.ActiveView.CreateViewpointCopy())
                    {
                        if (!model.Hidden().SequenceEqual(hidden) || !model.Required().SequenceEqual(_required) ||
                            !SameCamera(camera, opened) || !SameClipping(doc))
                            throw new InvalidOperationException("Reopening did not reproduce the hidden, required, camera and clipping state.");
                    }
                }
                catch (Exception ex) { failure = ex; }

                if (tested)
                {
                    try
                    {
                        checkScope();
                        // Activating a prior viewpoint with material overrides would reapply its colors.
                        savedViewpoints.CurrentSavedViewpoint = previous != null && !previous.ContainsAppearanceOverrides ? previous : null;
                        using (var current = doc.ActiveView.CreateViewpointCopy())
                            if (!SameCamera(camera, current)) doc.CurrentViewpoint.CopyFrom(camera);
                        if (!SameClipping(doc) && !doc.ActiveView.TrySetClippingPlanes(_clipping))
                            throw new InvalidOperationException("The original clipping could not be reapplied.");
                        model.WriteFlags(model.Hidden(), hidden);
                        model.WriteFlags(model.Required(), _required, required: true);
                        model.RestoreSelection(selection);
                        using (var current = doc.ActiveView.CreateViewpointCopy())
                        {
                            if (!model.Hidden().SequenceEqual(hidden) || !model.Required().SequenceEqual(_required) ||
                                !SameClipping(doc) || !SameCamera(camera, current))
                                throw new InvalidOperationException("The working view did not return to its original state.");
                        }
                    }
                    catch (Exception rollback)
                    {
                        RemoveInserted(doc, checkScope);
                        throw new SectionException("visibility_rollback_failed", rollback.Message);
                    }
                }
                if (failure != null)
                {
                    RemoveInserted(doc, checkScope);
                    throw new SectionException("visibility_viewpoint_verification_failed", failure.Message,
                        new Dictionary<string, object> { ["rollback_verified"] = true });
                }
                var result = Destination();
                result["guid"] = saved.Guid.ToString();
                result["hidden_count"] = hidden.Count(x => x);
                result["required_count"] = _required.Count(x => x);
                result["reopened_verified"] = true;
                result["working_view_restored"] = true;
                return result;
            }
        }

        private InwSavedViewsColl ComFolder(InwSavedViewsColl root)
        {
            var current = root;
            foreach (var part in _path)
            {
                var folders = current.Cast<InwOpSavedView>().OfType<InwOpFolderView>()
                    .Where(f => VisibilityTargets.Same(f.name, part)).ToArray();
                if (folders.Length != 1)
                    throw new InvalidOperationException("The COM saved viewpoint folder does not correspond to the selected folder.");
                current = folders[0].SavedViews();
            }
            return current;
        }

        private SavedViewpoint FindInserted() => _folder.Children.OfType<SavedViewpoint>()
            .SingleOrDefault(v => VisibilityTargets.Same(v.DisplayName, _name));

        private void RemoveInserted(Document doc, Action checkScope)
        {
            checkScope();
            var live = FindInserted();
            if (live == null) return;
            var removed = _path.Length == 0 ? doc.SavedViewpoints.Remove(live) : doc.SavedViewpoints.Remove(_folder, live);
            if (!removed || FindInserted() != null)
                throw new SectionException("visibility_rollback_failed", "The unverified viewpoint could not be removed.");
        }

        private bool SameClipping(Document doc)
            => string.Equals(_clipping, doc.ActiveView.GetClippingPlanes(), StringComparison.Ordinal);

        private static bool SameCamera(Viewpoint a, Viewpoint b) =>
            SectionService.CameraEqual(a, b) && Close(a.HeightField, b.HeightField) &&
            Close(a.AspectRatio, b.AspectRatio) && a.HasFocalDistance == b.HasFocalDistance &&
            (!a.HasFocalDistance || Close(a.FocalDistance, b.FocalDistance));

        private static bool Close(double a, double b)
            => a.Equals(b) || Math.Abs(a - b) <= 1e-8 * Math.Max(1, Math.Max(Math.Abs(a), Math.Abs(b)));

    }
}
