import json

import pytest
from pydantic import ValidationError

from naviscoord import appearance_profiles, mcp_server, sessions, visual_tools
from naviscoord.bridge import Bridge
from naviscoord.state import SessionState
from test_targeting import write_session


def rule(target="model"):
    return visual_tools.AppearanceRule(id="system", target={"kind": target}, style={"color": "#123456"})


def test_profile_preview_apply_and_revision(tmp_path):
    store = appearance_profiles.Store(tmp_path / "profiles")
    create = appearance_profiles.Create(kind="create", name="Mechanical", rules=[rule()])
    preview = store.manage(create, True, None)
    assert store.catalog(None, 0, 20)["profiles"] == []
    applied = store.manage(None, False, preview["plan_id"])
    profile_id = applied["profile"]["profile_id"]
    assert store.read(profile_id).rules == [rule()]
    update = appearance_profiles.Update(kind="update", profile_id=profile_id,
                                        expected_revision=1, name="Revised")
    edit = store.manage(update, True, None)
    stale = store.manage(update, True, None)
    assert store.manage(None, False, edit["plan_id"])["profile"]["revision"] == 2
    with pytest.raises(ValueError, match="revision"):
        store.manage(None, False, stale["plan_id"])


def test_profile_rejects_session_scopes(tmp_path):
    store = appearance_profiles.Store(tmp_path)
    req = appearance_profiles.Create(kind="create", name="Ephemeral", rules=[rule("selection")])
    with pytest.raises(ValidationError, match="portable"):
        store.manage(req, True, None)


def test_camera_transport_pins_the_guard_and_target(monkeypatch):
    write_session(sessions.sessions_dir(), "visual-test", fingerprint="visual-fp")
    bridge = Bridge()
    monkeypatch.setattr(mcp_server, "STATE", SessionState(bridge=bridge))
    calls = []

    def send(request):
        if request.full_url.endswith("/capabilities"):
            return {"routes": ["camera/fit"]}
        calls.append(json.loads(request.data))
        return {"status": "completed"}

    monkeypatch.setattr(bridge, "_transport", send)
    result = mcp_server.navis_camera_fit(visual_tools.ScopeTarget(kind="selection"))
    assert result["status"] == "completed"
    assert calls == [{"target": {"kind": "selection"}, "margin": 0.10, "bounds_mode": "unclipped",
                      "expected_document_fingerprint": "visual-fp", "target_id": "visual-test"}]


def test_legacy_reset_never_dispatches(monkeypatch):
    monkeypatch.setenv("NAVISCOORD_READ_ONLY", "1")
    assert mcp_server.navis_reset_appearance()["error"] == "missing_argument"


def test_visual_read_refreshes_a_pinned_session_after_reopen(monkeypatch):
    folder = sessions.sessions_dir()
    write_session(folder, "visual-test", fingerprint="before-save")
    bridge = Bridge()
    bridge.pin("visual-test")
    write_session(folder, "visual-test", fingerprint="after-reopen")
    monkeypatch.setattr(mcp_server, "STATE", SessionState(bridge=bridge))

    def send(request):
        if request.full_url.endswith("/capabilities"):
            return {"routes": ["viewpoint/list"]}
        assert json.loads(request.data)["expected_document_fingerprint"] == "after-reopen"
        return {"items": []}

    monkeypatch.setattr(bridge, "_transport", send)
    assert mcp_server.navis_viewpoint_list()["items"] == []
