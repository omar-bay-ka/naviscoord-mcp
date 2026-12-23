from types import SimpleNamespace

import pytest
from naviscoord import interrogation_tools as contract
from naviscoord import mcp_server
from naviscoord.bridge import Bridge as BridgeClient, CapabilityError
from naviscoord.model_tools import PropertyBinding


class Bridge:
    def __init__(self):
        self.session = SimpleNamespace(document_fingerprint="current-document", target_id="target")
        self.calls = []

    def resolve(self, *, for_mutation=False):
        self.calls.append(("resolve", for_mutation))
        return self.session

    def require(self, route, **options):
        self.calls.append(("require", route, options))

    def call(self, route, body, **options):
        self.calls.append(("call", route, body, options))
        return body

    def submit_job(self, route, body, **options):
        self.calls.append(("job", route, body, options))
        return body


@pytest.fixture
def bridge(monkeypatch):
    fake = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SimpleNamespace(bridge=fake))
    return fake


def test_explicit_path_guard_passes_original_fingerprint(bridge):
    result = mcp_server.navis_get_item_details(
        contract.Scope(kind="paths", path_ids=["0/1"]),
        expected_model_revision="captured-model",
        expected_document_fingerprint="captured-document",
    )
    assert result["expected_document_fingerprint"] == "captured-document"
    assert result["expected_model_revision"] == "captured-model"
    assert bridge.calls[0] == ("resolve", True)
    assert bridge.calls[-1][1] == "model/interrogate"
    assert bridge.calls[-1][-1] == {"mutating": False, "session": bridge.session}


def test_scope_paths_and_cursors_reject_missing_or_conflicting_options(bridge):
    assert mcp_server.navis_get_item_bounds(contract.Scope(kind="paths", path_ids=["0/1"]))["error"] == "invalid_arguments"
    assert mcp_server.navis_get_item_properties(cursor="continuation",
                                                expected_document_fingerprint="another-document")["error"] == "invalid_arguments"
    assert not bridge.calls


def test_full_search_result_is_submitted_to_the_same_target(bridge):
    result = mcp_server.navis_get_property_table(
        contract.Scope(kind="result", result_ref="whole-result"),
        columns=[contract.Column(key="asset", binding=PropertyBinding(category_name="asset", property_name="code"))],
        granularity="engineering_object",
    )
    assert result["scope"] == {"kind": "result", "result_ref": "whole-result"}
    assert result["expected_document_fingerprint"] == "current-document"
    assert bridge.calls[-1][-1] == {"target_id": "target", "session": bridge.session}
    assert bridge.calls[-1][0] == "job"


def test_old_addin_reports_missing_route(monkeypatch, bridge):
    def unsupported(*args, **kwargs):
        raise CapabilityError("The add-in does not expose model/interrogate.", code="capability_missing")

    monkeypatch.setattr(bridge, "require", unsupported)
    assert "error" in mcp_server.navis_get_item_links()
    assert not any(call[0] in {"call", "job"} for call in bridge.calls)


def test_column_mapping_accepts_json_model_index_keys():
    column = contract.Column.model_validate({
        "key": "length",
        "binding": {"category_name": "a", "property_name": "length", "source_unit": "mm"},
        "model_bindings": {"2": {"category_name": "b", "property_name": "extent", "source_unit": "in"}},
    })
    assert column.model_bindings["2"].source_unit == "in"


def test_job_status_and_cancel_stay_bound_to_submission_target(monkeypatch):
    client = BridgeClient()
    origin = SimpleNamespace(target_id="initial-target")
    calls = []

    def call(route, payload, **options):
        calls.append((route, options))
        return {"job_id": "job-for-initial-target"}

    monkeypatch.setattr(client, "require", lambda *args, **options: None)
    monkeypatch.setattr(client, "call", call)
    client.submit_job("model/interrogate", {}, target_id=origin.target_id, session=origin)
    client.target_id = "different-target"
    client.job_status("job-for-initial-target")
    client.job_cancel("job-for-initial-target")
    assert calls == [(route, {"session": origin}) for route in ("job/submit", "job/status", "job/cancel")]
