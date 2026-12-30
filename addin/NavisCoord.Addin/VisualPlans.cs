using System;
using System.Collections.Generic;

namespace NavisCoord
{
    internal sealed class VisualPlans
    {
        private sealed class Plan
        {
            public string Route, Scope, Evidence;
            public object Spec;
            public DateTime Expires;
        }

        private readonly Dictionary<string, Plan> _entries = new Dictionary<string, Plan>();
        private readonly Queue<string> _order = new Queue<string>();

        public string Add(string route, string scope, object spec, object evidence)
        {
            var id = Guid.NewGuid().ToString("N");
            _entries[id] = new Plan { Route = route, Scope = scope, Spec = spec,
                Evidence = CanonicalPayload.Hash(evidence), Expires = DateTime.UtcNow.AddMinutes(10) };
            _order.Enqueue(id);
            if (_order.Count > 16) _entries.Remove(_order.Dequeue());
            return id;
        }

        private Plan Find(string id, string route, string scope)
        {
            if (!_entries.TryGetValue(id, out var plan) || plan.Route != route || plan.Scope != scope || plan.Expires <= DateTime.UtcNow)
                throw new SectionException("plan_stale", "The visual plan expired or belongs to another target or revision.");
            return plan;
        }

        public object Spec(string id, string route, string scope) => Find(id, route, scope).Spec;

        public void Consume(string id, string route, string scope, object evidence)
        {
            if (Find(id, route, scope).Evidence != CanonicalPayload.Hash(evidence))
                throw new SectionException("plan_stale", "The live evidence changed after preview.");
            _entries.Remove(id);
        }

        public static bool Replay(string route, string fingerprint, string scope, string id, string key,
            out Dictionary<string, object> reply)
        {
            if (!IdempotencyLedger.TryGet(key, route, fingerprint, out reply)) return false;
            if (Json.Str(reply, "plan_id") != id || Json.Str(reply, "visual_scope") != scope)
                throw new SectionException("idempotency_conflict", "This key already identifies another visual plan.");
            return true;
        }
    }
}
