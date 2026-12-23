from types import SimpleNamespace

from naviscoord import mcp_server


class Bridge:
    def __init__(self):
        self.calls = []

    def require(self, route, **kwargs):
        self.calls.append(("require", route))

    def resolve(self, *, for_mutation=False):
        assert for_mutation
        return SimpleNamespace(target_id="target")

    def call(self, route, payload, **kwargs):
        self.calls.append((route, payload, kwargs))
        return {"ok": True}


def test_selection_preview_carries_revision_and_is_a_mutation(monkeypatch):
    bridge = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SimpleNamespace(bridge=bridge, require_mutable=lambda value, **kwargs: "fingerprint"))
    result = mcp_server.navis_select_items("replace", ["0/1"], expected_model_revision="revision")
    assert result == {"ok": True}
    route, payload, options = bridge.calls[-1]
    assert route == "selection/change"
    assert payload["dry_run"] is True
    assert payload["expected_model_revision"] == "revision"
    assert payload["expected_document_fingerprint"] == "fingerprint"
    assert options["mutating"] is True


def test_selection_apply_requires_preview_and_fingerprint(monkeypatch):
    bridge = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SimpleNamespace(bridge=bridge, require_mutable=lambda value, **kwargs: "fingerprint"))
    result = mcp_server.navis_select_items("clear", dry_run=False)
    assert result["error"] == "selection_plan_required"
    assert all(call[0] != "selection/change" for call in bridge.calls)


def test_restore_passes_snapshot_reference(monkeypatch):
    bridge = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SimpleNamespace(bridge=bridge, require_mutable=lambda value, **kwargs: "fingerprint"))
    result = mcp_server.navis_restore_selection(state_id="snapshot")
    assert result == {"ok": True}
    assert bridge.calls[-1][1]["state_id"] == "snapshot"
    assert bridge.calls[-1][1]["mode"] == "restore"


def test_selection_preview_forwards_complete_search_reference(monkeypatch):
    bridge = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SimpleNamespace(bridge=bridge, require_mutable=lambda value, **kwargs: "fingerprint"))
    mcp_server.navis_select_items("replace", result_ref="search-id", expected_model_revision="revision")
    assert bridge.calls[-1][1]["result_ref"] == "search-id"
    assert "path_ids" not in bridge.calls[-1][1]


def test_search_submits_bound_read_job(monkeypatch):
    from naviscoord.visibility_tools import Filter

    bridge = Bridge()
    bridge.snapshot = lambda: SimpleNamespace(document_fingerprint="fingerprint", target_id="target")
    bridge.submit_job = lambda route, payload, target_id, session: {"route": route, "payload": payload, "target_id": session.target_id}
    monkeypatch.setattr(mcp_server, "STATE", SimpleNamespace(bridge=bridge))
    query = Filter.model_validate({"any_of": [{"all_of": [{"field": "property", "category_name": "a", "property_name": "b", "op": "exists"}]}]})
    result = mcp_server.navis_search_items(filter=query)
    assert result["route"] == "model/search_items"
    assert result["target_id"] == "target"
    assert result["payload"]["expected_document_fingerprint"] == "fingerprint"
