using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using Autodesk.Navisworks.Api;

namespace NavisCoord
{
    internal sealed class SelectionRead
    {
        private sealed class Cursor
        {
            public string State;
            public List<object> Projection;
            public DateTime Expires;
        }

        private readonly Dictionary<string, Cursor> _cursors = new Dictionary<string, Cursor>();

        public Dictionary<string, object> Execute(Document doc, SectionArguments args, string fingerprint,
            string revision, long generation, Func<string[], string> capture)
        {
            var limit = args.Int("limit", 1, 200, 50);
            NavisContext.ResetCaches();
            var items = new Dictionary<string, ModelItem>(StringComparer.Ordinal);
            foreach (var item in doc.CurrentSelection.SelectedItems)
            {
                var path = NavisContext.PathId(doc, item);
                if (string.IsNullOrEmpty(path)) throw new SectionException("unresolved_items", "A selected node has no resolvable path.");
                items[path] = item;
            }
            var ordered = items.Keys.OrderBy(path => path, SelectionHierarchy.PathOrder).ToArray();
            var state = SelectionService.State(revision, generation, ordered);
            var offset = 0;
            string id;
            Cursor entry;
            if (args.Has("cursor"))
            {
                var parts = args.Text("cursor").Split('.');
                if (parts.Length != 2 || !_cursors.TryGetValue(parts[0], out entry) || entry.State != state ||
                    entry.Expires <= DateTime.UtcNow || !int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out offset) ||
                    offset < 0 || offset >= ordered.Length)
                    throw new SectionException("selection_cursor_stale", "Selection or document changed, or the cursor expired.");
                id = parts[0];
            }
            else
            {
                id = Guid.NewGuid().ToString("N");
                entry = new Cursor { State = state, Expires = DateTime.UtcNow.AddMinutes(10),
                    Projection = args.Has("project") ? args.Array("project", 1, 8) : new List<object>() };
            }
            var projection = entry.Projection.Select(raw => new ModelProperties.Binding(SectionArguments.Object(raw, "project"))).ToArray();
            var checkpoint = ModelQueryService.Budget();
            foreach (var binding in projection.Where(binding => binding.Display))
            {
                foreach (var item in items.Values)
                {
                    checkpoint();
                    ModelProperties.Read(doc, item, binding);
                }
                if (binding.Observed.Count > 1) binding.Validate();
            }
            var rows = new List<Dictionary<string, object>>();
            var bytes = 0;
            foreach (var path in ordered.Skip(offset).Take(limit))
            {
                var item = items[path];
                var row = ModelProperties.Row(doc, item, path);
                row["projected_properties"] = projection.Select(binding => ModelProperties.Read(doc, item, binding)?.Describe()).ToArray();
                var size = Encoding.UTF8.GetByteCount(Json.Write(row)) + 2;
                if (rows.Count > 0 && bytes + size > 256 * 1024) break;
                rows.Add(row);
                bytes += size;
            }
            var next = offset + rows.Count;
            if (next < ordered.Length && !_cursors.ContainsKey(id))
            {
                if (_cursors.Count >= 8) _cursors.Remove(_cursors.OrderBy(pair => pair.Value.Expires).First().Key);
                _cursors[id] = entry;
            }
            return new Dictionary<string, object>
            {
                ["document_fingerprint"] = fingerprint, ["model_revision"] = revision,
                ["explicit_selection_count"] = ordered.Length, ["granularity"] = "explicit_nodes",
                ["selection_state"] = state, ["state_id"] = args.Boolean("capture", false) ? capture(ordered) : null,
                ["items"] = rows, ["complete"] = true,
                ["next_cursor"] = next < ordered.Length ? id + "." + next.ToString(CultureInfo.InvariantCulture) : null
            };
        }
    }
}
