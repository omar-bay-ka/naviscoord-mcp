from io import BytesIO
import json
from urllib.error import HTTPError

import pytest

from naviscoord import mcp_server, sessions
from naviscoord.bridge import Bridge
from naviscoord.state import SessionState
from test_targeting import write_session


ROUTE = "appearance/color_items"


@pytest.fixture
def transport(monkeypatch):
    write_session(sessions.sessions_dir(), "color-target", fingerprint="color-fp")
    bridge = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SessionState(bridge=bridge))
    calls = []
    reply = {"status": "planned"}
    capabilities = {"routes": [ROUTE]}

    def send(request):
        if request.full_url.endswith("/capabilities"):
            return capabilities
        assert request.full_url.endswith("/" + ROUTE)
        calls.append(json.loads(request.data))
        if reply.get("status") == "failed":
            raise HTTPError(request.full_url, 409, "Conflict", {}, BytesIO(json.dumps(reply).encode()))
        return reply

    monkeypatch.setattr(bridge, "_transport", send)
    return calls, reply, capabilities


@pytest.mark.parametrize("selector", [
    {"use_current_selection": True}, {"path_ids": ["0/2"]}, {"item_name": "Pump"},
])
def test_preview_sends_normalized_color_and_only_the_chosen_selector(transport, selector):
    calls, _, _ = transport
    assert mcp_server.navis_color_items("#aafb01", **selector)["status"] == "planned"
    assert calls == [{
        "color": "#AAFB01", "dry_run": True, "expected_document_fingerprint": "color-fp", **selector,
    }]


@pytest.mark.parametrize(("color", "selector"), [
    ("red", {"use_current_selection": True}),
    ("#FF0000", {}),
    ("#FF0000", {"path_ids": []}),
    ("#FF0000", {"item_name": "   "}),
    ("#FF0000", {"use_current_selection": True, "path_ids": ["0/2"]}),
])
def test_invalid_input_never_reaches_the_route(transport, color, selector):
    calls, _, _ = transport
    assert mcp_server.navis_color_items(color, **selector)["error"] == "invalid_arguments"
    assert calls == []


def test_apply_carries_the_fingerprint_and_retry_key(transport):
    calls, reply, _ = transport
    reply["status"] = "completed"
    result = mcp_server.navis_color_items("#FF0000", path_ids=["0/2"], dry_run=False,
                                         expected_document_fingerprint="color-fp", idempotency_key="color-1")
    assert result["status"] == "completed"
    assert calls[0]["expected_document_fingerprint"] == "color-fp"
    assert calls[0]["idempotency_key"] == "color-1"
    assert calls[0]["dry_run"] is False


def test_read_only_allows_preview_and_blocks_apply(transport, monkeypatch):
    calls, _, _ = transport
    monkeypatch.setenv("NAVISCOORD_READ_ONLY", "1")
    assert mcp_server.navis_color_items("#FF0000", item_name="Pump")["status"] == "planned"
    assert mcp_server.navis_color_items("#FF0000", item_name="Pump", dry_run=False)["error"] == "read_only"
    assert len(calls) == 1


def test_stale_fingerprint_and_missing_capability_never_reach_the_route(transport):
    calls, _, capabilities = transport
    stale = mcp_server.navis_color_items("#FF0000", path_ids=["0/2"], expected_document_fingerprint="stale")
    assert stale["error"] == "stale_state"
    capabilities["routes"] = ["appearance/color"]
    unsupported = mcp_server.navis_color_items("#FF0000", use_current_selection=True)
    assert unsupported["error"] == "capability_unavailable"
    assert calls == []


@pytest.mark.parametrize("detail", [
    {"error": "ambiguous_item_name", "candidates": [{"path_id": "0/2"}], "candidates_truncated": True},
    {"error": "unresolved_paths", "unresolved_path_ids": ["0/999"]},
    {"applied": 3, "verified": 0, "appearance_operation_id": "app-1"},
])
def test_structured_bridge_failure_reaches_the_caller(transport, detail):
    _, reply, _ = transport
    reply.update(status="failed", operation=ROUTE, **detail)
    assert mcp_server.navis_color_items("#FF0000", item_name="Pump") == reply
