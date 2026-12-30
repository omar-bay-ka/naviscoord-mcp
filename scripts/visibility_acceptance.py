"""Exercise the source MCP tools on the disposable VisibilityFixture add-in."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from naviscoord import mcp_server as mcp


def expect(reply: dict, status: str | None = None) -> dict:
    if "error" in reply or status is not None and reply.get("status") != status:
        raise RuntimeError(reply)
    return reply


def terminal(job_id: str) -> dict:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = expect(mcp.navis_job_status(job_id))
        if job["state"] == "completed":
            return expect(job["result"])
        if job["state"] in {"failed", "partial", "cancelled"}:
            raise RuntimeError(job)
        time.sleep(0.15)
    raise TimeoutError("Visibility job did not finish.")


def apply(tool, *, run_async: bool = False, **inputs) -> tuple[dict, dict]:
    preview = expect(tool(**inputs, run_async=run_async))
    if run_async:
        preview = terminal(preview["job_id"])
    expect(preview, "planned")
    apply_args = {
        **inputs,
        "dry_run": False,
        "plan_id": preview["plan_id"],
        "expected_document_fingerprint": preview["document_fingerprint"],
        "idempotency_key": uuid4().hex,
        "run_async": run_async,
    }
    result = expect(tool(**apply_args))
    if run_async:
        result = terminal(result["job_id"])
    expect(result, "completed")
    return result, apply_args


def is_hidden(*paths: str) -> list[tuple[bool, bool]]:
    return [
        (item["explicitly_hidden"], item["effectively_hidden"])
        for item in expect(mcp.visibility_get_state(path_ids=list(paths)))["items"]
    ]


def criterion(catalog: list[dict], name: str, field: str, value: str) -> dict:
    entries = [entry for entry in catalog if entry["property_display_name"] == name]
    assert len(entries) == 1, entries
    entry = entries[0]
    return dict(field=field, category_name=entry["category_name"], property_name=entry["property_name"],
                op="equals", value=value, value_type="DisplayString")


def filter_of(*groups: list[dict]) -> dict:
    return {"any_of": [{"all_of": group} for group in groups]}


def run(folder: Path) -> None:
    expect(mcp.navis_health())
    capabilities = expect(mcp.navis_capabilities())
    assert capabilities["visibility"]["core"] and capabilities["visibility"]["viewpoints"]
    state = expect(mcp.visibility_get_state(capture=True, path_ids=["0", "1", "2"]))
    assert state["model_count"] == 3 and state["explicitly_hidden_count"] == 2
    catalog = expect(mcp.navis_discover(sample=200))["property_catalog"]
    mechanical = criterion(catalog, "Fixture Trade", "discipline", "Mechanical")
    structural = criterion(catalog, "Fixture Trade", "discipline", "Structural")
    water = criterion(catalog, "Fixture Service", "system", "Chilled water")
    air = criterion(catalog, "Fixture Service", "system", "Supply air")
    b = expect(mcp.visibility_isolate_by_filter(filter_of([structural])), "planned")["sample_path_ids"][0]
    a = expect(mcp.visibility_isolate_by_filter(filter_of([water])), "planned")["sample_path_ids"][0]
    service = next(entry for entry in catalog if entry["property_display_name"] == "Fixture Service")
    display_water = {**water, "category_name": service["category_display_name"],
                     "property_name": service["property_display_name"]}
    preview = expect(mcp.visibility_isolate_by_filter(filter_of([display_water])), "planned")
    assert preview["sample_path_ids"] == [a]
    query = expect(mcp.navis_search_items(where={"any_of": [{"all_of": [{
        "binding": {"category_name": display_water["category_name"], "property_name": display_water["property_name"]},
        "op": "equals", "value": "Chilled water",
    }]}]}, run_async=False), "completed")
    assert query["total_count"] == 1 and query["items"][0]["path_id"] == a
    c = expect(mcp.visibility_isolate_by_filter(filter_of([air])), "planned")["sample_path_ids"][0]
    selection = mcp.STATE.bridge.select([a], expected_document_fingerprint=state["document_fingerprint"])
    assert expect(selection, "completed")["verified_in_document"] == 1
    assert is_hidden("1", b) == [(True, True), (True, True)]
    assert expect(mcp.visibility_isolate_by_filter(filter_of([mechanical])), "planned")["matched_count"] == 2
    combined = expect(mcp.visibility_isolate_by_filter(
        filter_of([mechanical, water], [structural, {"field": "source_model", "model_indices": [1]}])
    ), "planned")
    assert combined["matched_count"] == 2
    no_matches = mcp.visibility_isolate_by_filter(filter_of([{**water, "value": "Absent system"}]))
    assert no_matches["error"] == "visibility_no_matches" and no_matches["matched_count"] == 0
    missing = mcp.visibility_isolate_by_filter(filter_of([{**water, "property_name": "MissingFixtureProperty"}]))
    assert missing["error"] == "visibility_property_missing"
    assert is_hidden("1", b) == [(True, True), (True, True)]

    apply(mcp.visibility_show_items, targets={"kind": "filter", "filter": filter_of([structural])})
    assert is_hidden(a, b, c) == [(False, False)] * 3
    apply(mcp.visibility_hide_items, targets={"kind": "paths", "path_ids": [b]})
    assert is_hidden(a, b, c) == [(False, False), (True, True), (False, False)]
    apply(mcp.visibility_restore)
    assert is_hidden(b) == [(False, False)]
    apply(mcp.visibility_isolate_items, targets={"kind": "current_selection"})
    assert is_hidden(a, b, c) == [(False, False), (False, True), (False, True)]
    empty_refine = mcp.visibility_isolate_items({"kind": "paths", "path_ids": [b]}, mode="refine")
    assert empty_refine["error"] == "visibility_no_geometry"
    sets, _ = apply(mcp.visibility_isolate_by_set, sets=[{"name": "Explicit A"}, {"name": "Dynamic C"}])
    assert {item["kind"] for item in sets["sets"]} == {"explicit", "search"}
    assert is_hidden(a, b, c) == [(False, False), (False, True), (False, False)]
    group, _ = apply(mcp.visibility_isolate_clash, clash={"name": "Visibility Clash Group"})
    assert group["matched_count"] == 2 and group["clash_result_count"] >= 1
    assert is_hidden(a, b, c) == [(False, False), (False, False), (False, True)]
    ambiguous = mcp.visibility_isolate_clash(clash={"name": "Clash 124"})
    assert ambiguous["error"] == "ambiguous_clash" and len(ambiguous["candidates"]) == 2
    single = expect(mcp.visibility_isolate_clash(clash={"name": "Clash 124", "test_guid": group["clash"]["test_guid"]}), "planned")
    assert single["clash_result_count"] == 1

    stale = expect(mcp.visibility_isolate_items({"kind": "current_selection"}), "planned")
    apply(mcp.visibility_unhide_all)
    refused = mcp.visibility_isolate_items(
        {"kind": "current_selection"}, dry_run=False,
        expected_document_fingerprint=stale["document_fingerprint"], plan_id=stale["plan_id"],
    )
    assert refused["error"] == "visibility_plan_stale"
    assert is_hidden(a, b, c) == [(False, False)] * 3

    section = expect(mcp.navis_section_set_box(center=(2.5, 3.5, 0), dimensions=(4, 4, 2), dry_run=False), "completed")
    isolated, retry = apply(mcp.visibility_isolate_by_filter, filter=filter_of([mechanical, air]), run_async=True)
    assert isolated["matched_count"] == 1
    repeated = expect(mcp.visibility_isolate_by_filter(**{**retry, "run_async": False}), "completed")
    assert repeated["idempotent_replay"] is True
    current = expect(mcp.visibility_isolate_items({"kind": "current_selection"}), "planned")
    assert current["sample_path_ids"] == [a]
    assert expect(mcp.navis_section_get_state())["state_id"] == section["state"]["state_id"]
    apply(mcp.visibility_restore, state_id=state["state_id"])
    assert is_hidden("1", b) == [(True, True), (True, True)]

    saved, _ = apply(mcp.visibility_save_viewpoint, name="Visibility Acceptance", folder_path=["Visibility Fixture Folder"])
    assert saved["viewpoint"]["reopened_verified"] and saved["viewpoint"]["required_count"] == 1
    assert expect(mcp.navis_section_get_state())["active"]
    expect(mcp.navis_save_as(str(folder / "visibility-persisted.nwf")), "completed")
    request = folder / "verify-request.txt"
    pending = request.with_suffix(".pending")
    pending.write_text(saved["viewpoint"]["guid"], encoding="ascii")
    pending.replace(request)
    result = folder / "verify-result.txt"
    deadline = time.monotonic() + 30
    while not result.exists() and time.monotonic() < deadline:
        time.sleep(0.15)
    assert result.is_file(), "Native verification did not finish."
    assert result.read_text(encoding="utf-8") == "verified", result.read_text(encoding="utf-8")
    expect(mcp.navis_health())
    assert mcp.visibility_restore(state_id=state["state_id"])["error"] == "visibility_state_expired"
    print("Visibility acceptance passed, including saved Hidden/Required flags after reopening the NWF.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_dir", type=Path)
    parser.add_argument("--keep-open", action="store_true")
    args = parser.parse_args()
    folder = args.fixture_dir.resolve(strict=True)
    pid = int((folder / "visibility-bridge.txt").read_text(encoding="ascii"))
    session = next(session for session in mcp.STATE.bridge.sessions() if session.pid == pid)
    expect(mcp.navis_target(session.target_id))
    health = expect(mcp.navis_health())
    sources = expect(mcp.navis_section_list_references())["sources"]
    if health["document"]["path"] or [row["source_name"] for row in sources] != [
        "visibility-a", "visibility-b", "visibility-c"
    ]:
        raise SystemExit("The target is not the disposable visibility fixture.")
    try:
        run(folder)
    finally:
        if not args.keep_open:
            (folder / f"visibility-stop-{pid}").touch()


if __name__ == "__main__":
    main()
