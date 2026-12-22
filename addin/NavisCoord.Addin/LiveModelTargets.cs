using System;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal static class LiveModelTargets
    {
        public static ModelItem Reattach(Document doc, ModelItem item)
        {
            if (item == null) return null;
            return doc.Models.ResolvePathId(doc.Models.CreatePathId(item));
        }

        public static bool Hidden(Document doc, ModelItem item)
        {
            try { return item.IsHidden; }
            catch (InvalidOperationException) { return doc.Models.IsHidden(new[] { item }); }
        }

        public static SelectionSet Set(Document doc, Guid id) => doc.SelectionSets.ResolveGuid(id) as SelectionSet;
    }
}
