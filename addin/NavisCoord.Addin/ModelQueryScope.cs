using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class ModelQueryScope
    {
        public readonly bool[] Included;
        public readonly bool UsesSelection, UsesSets, VisibleOnly;

        public ModelQueryScope(VisibilityModel model, SectionArguments args, Action checkpoint)
        {
            args.Keys("kind", "model_indices", "source_names", "path_ids", "sets", "location", "visible_only");
            var kind = args.Choice("kind", "all_models", "all_models", "sources", "current_selection", "paths", "saved_sets");
            var location = args.Choice("location", "self_and_descendants", "self", "descendants", "self_and_descendants");
            var hasSources = args.Has("model_indices") || args.Has("source_names");
            UsesSelection = kind == "current_selection";
            UsesSets = kind == "saved_sets";
            VisibleOnly = args.Boolean("visible_only", false);
            if ((kind == "paths") != args.Has("path_ids") || UsesSets != args.Has("sets") ||
                (kind == "sources" && !hasSources) || (args.Has("model_indices") && args.Has("source_names")))
                throw SectionArguments.Invalid("scope", "selectors matching the scope kind and at most one source restriction");

            var sources = hasSources ? new HashSet<int>(VisibilityTargets.ResolveSources(model, args)) : null;
            IEnumerable<int> roots = model.Roots.Where(index => index >= 0);
            switch (kind)
            {
                case "current_selection":
                    roots = model.Document.CurrentSelection.SelectedItems.Select(item =>
                    {
                        var index = model.Index(item);
                        if (index < 0) throw new SectionException("unresolved_items", "A selected item could not be attached to the document.");
                        return index;
                    });
                    break;
                case "paths": roots = VisibilityTargets.Paths(model, args, 10000); break;
                case "saved_sets": roots = VisibilityTargets.Sets(model, args, checkpoint).Items; break;
            }
            var selected = new HashSet<int>(roots);
            Included = new bool[model.Items.Count];
            var below = new bool[model.Items.Count];
            var hidden = VisibleOnly ? new bool[model.Items.Count] : null;
            for (var i = 0; i < Included.Length; i++)
            {
                checkpoint();
                var parent = model.Parents[i];
                var self = selected.Contains(i);
                below[i] = parent >= 0 && (below[parent] || selected.Contains(parent));
                if (hidden != null)
                    hidden[i] = (parent >= 0 && hidden[parent]) || LiveModelTargets.Hidden(model.Document, model.Items[i]);
                Included[i] = (self && location != "descendants" || below[i] && location != "self") &&
                    (sources == null || sources.Contains(model.Sources[i])) && (hidden == null || !hidden[i]);
            }
        }

        public static int Representative(VisibilityModel model, int found, string granularity)
        {
            if (granularity == "node") return found;
            if (granularity == "source_root") return model.Roots[model.Sources[found]];
            if (granularity == "geometry") return model.Items[found].HasGeometry ? found : -1;
            for (var index = found; index >= 0 && model.Parents[index] >= 0; index = model.Parents[index])
            {
                var item = model.Items[index];
                if (IsRepresentative(item, granularity)) return index;
            }
            return -1;
        }

        internal static bool IsRepresentative(ModelItem item, string granularity) =>
            item.IsComposite || granularity == "engineering_object" && !item.IsLayer &&
            ModelProperties.SourceIdentity(item) != null;

        public static string Granularity(SectionArguments args, string fallback = "node") =>
            args.Choice("granularity", fallback, "node", "geometry", "engineering_object", "composite", "source_root");

    }
}
