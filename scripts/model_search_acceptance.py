"""Exercise model search and selection against the disposable visibility fixture."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from visibility_acceptance import expect, mcp, terminal
from naviscoord import model_tools as t


def apply(tool, preview: dict, *, run_async: bool = False, key: str | None = None) -> dict:
    result = expect(tool(
        dry_run=False, plan_id=preview["plan_id"], expected_document_fingerprint=preview["document_fingerprint"],
        expected_selection_state=preview["selection_state"], idempotency_key=key or uuid4().hex, run_async=run_async,
    ))
    return expect(terminal(result["job_id"]) if run_async else result, "completed")


def query(binding: t.Binding, operator: str, value=None) -> t.Where:
    return t.Where(any_of=[t.Group(all_of=[t.Condition(binding=binding, op=operator, value=value)])])


def page_paths(page: dict) -> set[str]:
    paths: set[str] = set()
    while True:
        paths.update(row["path_id"] for row in page["items"])
        if not page["next_cursor"]:
            return paths
        page = expect(mcp.navis_search_items(cursor=page["next_cursor"], limit=1))


def run() -> None:
    initial = expect(mcp.navis_get_selection(capture=True))
    assert [row["path_id"] for row in initial["items"]] == ["0"], initial
    revision = initial["model_revision"]
    discover = expect(mcp.navis_discover(sample=200))["property_catalog"]
    trade = next(entry for entry in discover if entry["property_display_name"] == "Fixture Trade")
    binding = t.PropertyBinding(category_name=trade["category_name"], property_name=trade["property_name"])
    def fixture_binding(label: str) -> t.PropertyBinding:
        entry = next(entry for entry in discover if entry["property_display_name"] == label)
        return t.PropertyBinding(category_name=entry["category_name"], property_name=entry["property_name"])

    where = query(binding, "equals", "mechanical")
    started = time.monotonic()
    result = terminal(expect(mcp.navis_search_items(where=where, limit=1))["job_id"])
    assert result["complete"] and result["total_count"] == 2 and result["next_cursor"], result
    mechanical = page_paths(result)
    assert {path.split("/")[0] for path in mechanical} == {"0", "2"}, mechanical
    diameter = fixture_binding("Fixture Diameter")
    measurement = t.Where(any_of=[t.Group(all_of=[t.Condition(binding=diameter, op="greater_than", value=150, unit="mm")])])
    assert expect(mcp.navis_search_items(where=measurement, count_only=True, run_async=False))["total_count"] == 2
    fixture_level = fixture_binding("Fixture Level")
    assert expect(mcp.navis_search_items(where=query(fixture_level, "equals", 3), count_only=True, run_async=False))["total_count"] == 2
    unbound_units = t.Where(any_of=[t.Group(all_of=[t.Condition(binding=fixture_level, op="greater_than", value=2, unit="mm")])])
    partial = expect(mcp.navis_search_items(where=unbound_units, run_async=False), "partial")
    assert partial["result_ref"] is None and partial["unverifiable_count"] == 3, partial
    combined = t.Where(any_of=[t.Group(all_of=[
        t.Condition(binding=fixture_binding("Fixture Service"), op="equals", value="Chilled water"),
        t.Condition(binding=diameter, op="greater_than", value=150, unit="mm"),
        t.Condition(binding=fixture_level, op="equals", value=3),
    ])])
    preview = expect(mcp.navis_select_items("replace", result_ref=result["result_ref"]), "planned")
    key = uuid4().hex
    applied = apply(mcp.navis_select_items, preview, key=key, run_async=True)
    assert applied["result_count"] == 2 and applied["verified_application"], applied
    replay = apply(mcp.navis_select_items, preview, key=key)
    assert replay["operation_id"] == applied["operation_id"], replay
    assert expect(mcp.navis_search_items(where=where, case_sensitive=True, count_only=True, run_async=False))["total_count"] == 0
    assert expect(mcp.navis_search_items(
        where=query(binding, "not_equals", "mechanical"), run_async=False,
    ))["total_count"] == 1
    for op, operand in (("contains", "CHAN"), ("starts_with", "mech"), ("ends_with", "ical"), ("wildcard", "M*?l")):
        assert expect(mcp.navis_search_items(where=query(binding, op, operand), count_only=True, run_async=False))["total_count"] == 2
    assert expect(mcp.navis_search_items(
        where=query(binding, "equals", "Structural"), scope=t.Scope(visible_only=True), run_async=False,
    ))["total_count"] == 0
    display_binding = t.PropertyBinding(
        category_name=trade["category_display_name"], property_name=trade["property_display_name"], name_mode="display",
    )
    assert expect(mcp.navis_search_items(where=query(display_binding, "equals", "Mechanical"), run_async=False))["total_count"] == 2
    quick = expect(mcp.navis_quick_search("Chilled water", match="exact", fields=["property_value"], run_async=False))
    assert quick["total_count"] == 1, quick
    a = quick["items"][0]["path_id"]
    exact = expect(mcp.navis_find_by_id(t.Identifier(kind="path_id", value=a), expected_model_revision=revision))
    assert exact["total_count"] == 1 and exact["items"][0]["path_id"] == a, exact
    assert exact["identifier_match"] == "unique"
    duplicate = expect(mcp.navis_find_by_id(t.Identifier(kind="custom", value="3", binding=fixture_level),
        scope=t.Scope(kind="sources", model_indices=[0, 2]), run_async=False))
    assert duplicate["identifier_match"] == "ambiguous" and duplicate["total_count"] == 2
    similar = expect(mcp.navis_find_similar_items(t.Reference(kind="paths", path_ids=[a]), [binding], run_async=False))
    assert page_paths(similar) == mechanical - {a}, similar

    for set_name in ("Explicit A", "Dynamic C"):
        from naviscoord.visibility_tools import SetName
        scoped = expect(mcp.navis_search_items(
            scope=t.Scope(kind="saved_sets", sets=[SetName(name=set_name)]), run_async=False,
        ))
        assert scoped["total_count"] > 0, scoped

    live = expect(mcp.navis_get_selection(limit=1, project=[binding]))
    assert live["explicit_selection_count"] == 2 and live["next_cursor"]
    second = expect(mcp.navis_get_selection(cursor=live["next_cursor"]))
    assert live["items"][0]["projected_properties"][0]["value"] == "Mechanical"
    assert {live["items"][0]["path_id"], second["items"][0]["path_id"]} == mechanical
    selected_scope = expect(mcp.navis_search_items(scope=t.Scope(kind="current_selection", location="self"), run_async=False))
    assert page_paths(selected_scope) == mechanical
    remove = expect(mcp.navis_select_items("remove", path_ids=[a], expected_model_revision=revision), "planned")
    assert apply(mcp.navis_select_items, remove)["result_count"] == 1
    add = expect(mcp.navis_select_items("add", path_ids=[a], expected_model_revision=revision), "planned")
    assert apply(mcp.navis_select_items, add)["result_count"] == 2
    intersection = expect(mcp.navis_select_items("intersect", path_ids=[a], expected_model_revision=revision), "planned")
    assert apply(mcp.navis_select_items, intersection)["result_count"] == 1
    all_geometry = expect(mcp.navis_select_items("select_all", scope=t.Scope(kind="sources", model_indices=[0, 2]),
        granularity="geometry"), "planned")
    assert apply(mcp.navis_select_items, all_geometry)["result_count"] == 2
    clear = expect(mcp.navis_select_items("clear"), "planned")
    assert apply(mcp.navis_select_items, clear)["result_count"] == 0

    restore = expect(mcp.navis_restore_selection(state_id=initial["state_id"]), "planned")
    apply(mcp.navis_restore_selection, restore)
    assert [row["path_id"] for row in expect(mcp.navis_get_selection())["items"]] == ["0"]

    stale = expect(mcp.navis_expand_selection("geometry"), "planned")
    # Change selection through the existing bridge, then return to the original path.
    # The preview must observe the intervening edit even when the paths match again.
    expect(mcp.STATE.bridge.select([a], expected_document_fingerprint=initial["document_fingerprint"]), "completed")
    expect(mcp.STATE.bridge.select(["0"], expected_document_fingerprint=initial["document_fingerprint"]), "completed")
    failure = mcp.navis_expand_selection(
        dry_run=False, plan_id=stale["plan_id"], expected_document_fingerprint=stale["document_fingerprint"],
        expected_selection_state=stale["selection_state"], idempotency_key=uuid4().hex,
    )
    assert failure["error"] == "selection_plan_stale", failure
    invert = expect(mcp.navis_select_items("invert", scope=t.Scope(), granularity="geometry"), "planned")
    inverted = apply(mcp.navis_select_items, invert)
    assert inverted["result_count"] == 2
    assert all(row["model_index"] != 0 for row in expect(mcp.navis_get_selection())["items"])
    failure = mcp.navis_expand_selection(
        dry_run=False, plan_id=stale["plan_id"], expected_document_fingerprint=stale["document_fingerprint"],
        expected_selection_state=stale["selection_state"], idempotency_key=uuid4().hex,
    )
    assert failure["error"] == "selection_plan_stale", failure
    apply(mcp.navis_restore_selection, expect(mcp.navis_restore_selection(), "planned"))
    apply(mcp.navis_expand_selection, expect(mcp.navis_expand_selection("geometry"), "planned"))
    assert expect(mcp.navis_get_selection())["items"][0]["path_id"] == a
    chilled = expect(mcp.navis_search_items(where=combined, run_async=False))
    assert chilled["total_count"] == 1
    apply(mcp.navis_select_items, expect(mcp.navis_select_items("replace", result_ref=chilled["result_ref"]), "planned"))
    assert expect(mcp.navis_get_selection())["items"][0]["path_id"] == a
    from visibility_acceptance import apply as apply_visibility
    from naviscoord.visibility_tools import CurrentSelectionSelector
    apply_visibility(mcp.visibility_isolate_items, targets=CurrentSelectionSelector(kind="current_selection"))
    preview_color = expect(mcp.navis_color_items("#0000FF", path_ids=[a]), "planned")
    expect(mcp.navis_color_items("#0000FF", path_ids=[a], dry_run=False,
        expected_document_fingerprint=preview_color["document_fingerprint_before"]), "completed")
    section_state = expect(mcp.navis_section_get_state())
    clip = expect(mcp.navis_section_around_items(current_selection=True, padding_m=1), "planned")
    expect(mcp.navis_section_around_items(current_selection=True, padding_m=1, dry_run=False,
        expected_document_fingerprint=clip["document_fingerprint_before"], expected_state_id=section_state["state_id"]), "completed")
    print(f"Model search and selection acceptance passed in {time.monotonic() - started:.2f}s.")


def benchmark(pid: int, folder: Path) -> None:
    def working_set() -> int:
        output = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {pid}).WorkingSet64"], text=True,
        )
        return int(output.strip())

    before = working_set()
    started = time.monotonic()
    count = terminal(expect(mcp.navis_search_items(scope=t.Scope(), count_only=True))["job_id"])
    count_seconds = time.monotonic() - started
    started = time.monotonic()
    job_id = expect(mcp.navis_quick_search("Wall", fields=["display_name"]))["job_id"]
    status_times = []
    while time.monotonic() - started < 90:
        poll_started = time.monotonic()
        job = expect(mcp.navis_job_status(job_id))
        status_times.append(time.monotonic() - poll_started)
        if job["state"] == "completed":
            result = expect(job["result"], "completed")
            print(json.dumps({
                "model_nodes": count["total_count"],
                "count_seconds": round(count_seconds, 3),
                "search_seconds": round(time.monotonic() - started, 3),
                "matches": result["total_count"],
                "page_bytes": len(json.dumps(result).encode()),
                "max_job_poll_ms": round(max(status_times) * 1000, 1),
                "working_set_delta_mib": round((working_set() - before) / (1024 * 1024), 1),
            }))
            break
        if job["state"] in {"cancelled", "failed", "partial"}:
            raise RuntimeError(job)
        time.sleep(0.05)
    else:
        raise TimeoutError("The benchmark search did not complete.")
    preview_job = expect(mcp.navis_select_items("replace", result_ref=result["result_ref"], run_async=True))["job_id"]
    preview = expect(terminal(preview_job), "planned")
    applied = apply(mcp.navis_select_items, preview, run_async=True)
    assert applied["result_count"] == result["total_count"] and applied["verified_application"], applied
    instance_fixture = folder / "search-instance-paths.txt"
    if instance_fixture.exists():
        reference, *occurrences = instance_fixture.read_text(encoding="utf-8").splitlines()
        similar = terminal(expect(mcp.navis_find_similar_items(
            t.Reference(kind="paths", path_ids=[reference]), mode="repeated_instance", include_references=True,
        ))["job_id"])
        assert len(occurrences) > 1 and page_paths(similar) == set(occurrences)
        print(f"Verified {len(occurrences)} distinct paths sharing a native instance.")
    revit_fixture = folder / "search-revit-reference.txt"
    if revit_fixture.exists():
        identifier, expected_path = revit_fixture.read_text(encoding="utf-8").splitlines()
        found = terminal(expect(mcp.navis_find_by_id(
            t.Identifier(kind="revit_element_id", value=identifier), scope=t.Scope(kind="sources", model_indices=[1]),
        ))["job_id"])
        assert expected_path in page_paths(found)
        print("Verified Revit Element ID lookup against a native model property.")
    job_id = expect(mcp.navis_quick_search("fixture-cancellation-probe-no-match"))["job_id"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        job = expect(mcp.navis_job_status(job_id))
        if job["state"] == "running":
            break
        if job["state"] != "queued":
            raise RuntimeError(job)
        time.sleep(0.03)
    else:
        raise TimeoutError("The cancellation probe did not start.")
    expect(mcp.navis_cancel_job(job_id))
    while time.monotonic() < deadline:
        job = expect(mcp.navis_job_status(job_id))
        if job["state"] == "cancelled":
            assert not job["result"].get("complete") and not job["result"].get("result_ref"), job
            return
        if job["state"] in {"completed", "failed", "partial"}:
            raise RuntimeError(job)
        time.sleep(0.05)
    raise TimeoutError("The cancellation probe did not stop.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_dir", type=Path)
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    folder = args.fixture_dir.resolve(strict=True)
    pid = int((folder / "visibility-bridge.txt").read_text(encoding="ascii"))
    session = next(session for session in mcp.STATE.bridge.sessions() if session.pid == pid)
    expect(mcp.navis_target(session.target_id))
    health = expect(mcp.navis_health())
    sources = expect(mcp.navis_section_list_references())["sources"]
    expected = ["visibility-a", "Autodesk_Hospital_Architectural.rvt", "Autodesk_Hospital_Structural.rvt"] if args.benchmark else [
        "visibility-a", "visibility-b", "visibility-c"]
    if health["document"]["path"] or [row["source_name"] for row in sources] != expected:
        raise SystemExit("The target is not the disposable visibility fixture.")
    try:
        if args.benchmark:
            benchmark(pid, folder)
        else:
            run()
    finally:
        if not args.keep_open:
            (folder / f"visibility-stop-{pid}").touch()


if __name__ == "__main__":
    main()

