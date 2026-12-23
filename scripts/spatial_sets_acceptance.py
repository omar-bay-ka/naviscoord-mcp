"""Exercise spatial and native set tools in the disposable VisibilityFixture add-in."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from naviscoord import mcp_server as mcp
from naviscoord import model_tools as model
from naviscoord import set_tools as sets
from naviscoord import spatial_tools as spatial
from naviscoord import visibility_tools as visibility


def expect(result: dict, status: str | None = None) -> dict:
    if "error" in result or status is not None and result.get("status") != status:
        raise RuntimeError(result)
    return result


def job_result(job_id: str) -> dict:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        job = expect(mcp.navis_job_status(job_id))
        if job["state"] == "completed":
            return expect(job["result"], "completed")
        if job["state"] in {"failed", "partial", "cancelled"}:
            raise RuntimeError(job)
        time.sleep(0.15)
    raise TimeoutError("The fixture job did not complete.")


def run(folder: Path) -> None:
    before = expect(mcp.navis_get_selection())
    initial_section = expect(mcp.navis_section_get_state())
    page = expect(mcp.navis_spatial_find_nearby(
        reference=spatial.Point(kind="point", xyz=(0, 0, 0), unit="m"), top_n=3,
        granularity="geometry", include_bounds=True, limit=1,
    ), "completed")
    assert page["total_count"] == 3 and page["approximation"] == "axis_aligned_bounds"
    fingerprint = page["document_fingerprint"]
    revision = page["model_revision"]
    result = page["result_ref"]
    first = page["items"][0]
    rest = expect(mcp.navis_spatial_find_nearby(cursor=page["next_cursor"], limit=2), "completed")
    assert len(rest["items"]) == 2 and rest["result_ref"] == result
    paths = [first["path_id"], *(item["path_id"] for item in rest["items"])]
    transformed = next(item for item in (first, *rest["items"]) if item["model_index"] == 2)
    # These STL vertices load as 100 native coordinate ticks per fixture unit.
    # The third source interprets those ticks in feet, then rotates and scales them.
    expected = (-284.8, 60.96, 0, -101.92, 670.56, 1828.8)
    actual = (*transformed["bounds"]["min"], *transformed["bounds"]["max"])
    assert all(abs(a - b) < 1e-4 for a, b in zip(actual, expected)), actual

    near = expect(mcp.navis_spatial_search_region(
        region=spatial.XYZRegion(kind="xyz", min=(-1, -1, -1), max=(8, 8, 8), unit="m"),
        granularity="geometry", scope=model.Scope(visible_only=True),
    ), "completed")
    assert near["total_count"] <= page["total_count"]
    compared = expect(mcp.navis_spatial_compare_items(
        path_ids=paths, expected_document_fingerprint=fingerprint, expected_model_revision=revision,
    ), "completed")
    assert compared["total_count"] == 3 and compared["result_ref"] is None
    assert expect(mcp.navis_get_selection())["items"] == before["items"]
    assert expect(mcp.navis_section_get_state())["state_id"] == initial_section["state_id"]

    witness = model.Where(any_of=[model.Group(all_of=[model.Condition(
        binding=model.PropertyBinding(category_name="Fixture Witness", property_name="Fixture Match", name_mode="display"),
        op="exists",
    )])])
    before_change = expect(mcp.navis_spatial_find_nearby(
        reference=spatial.Point(kind="point", xyz=(0, 0, 0), unit="m"), max_distance=spatial.Length(value=100, unit="m"),
        granularity="geometry", where=witness,
    ), "completed")
    assert before_change["total_count"] == 1
    witness_reply = folder / "spatial-witness-result.txt"
    (folder / "spatial-witness-request.txt").touch()
    deadline = time.monotonic() + 10
    while not witness_reply.exists() and time.monotonic() < deadline:
        time.sleep(0.15)
    assert witness_reply.read_text(encoding="utf-8") == "updated"
    after_change = expect(mcp.navis_spatial_find_nearby(
        reference=spatial.Point(kind="point", xyz=(0, 0, 0), unit="m"), max_distance=spatial.Length(value=100, unit="m"),
        granularity="geometry", where=witness,
    ), "completed")
    assert after_change["total_count"] == 2 and after_change["model_revision"] == before_change["model_revision"]
    stale = mcp.navis_create_set(
        name="Stale witness", definition=sets.ExplicitDefinition(
            kind="explicit", items=spatial.Result(kind="result", result_ref=before_change["result_ref"]),
        ),
    )
    assert stale["error"] == "search_scope_changed", stale

    def apply(tool, **kwargs):
        plan = expect(tool(**kwargs), "planned")
        key = uuid4().hex
        apply_args = dict(dry_run=False, plan_id=plan["plan_id"],
                          expected_document_fingerprint=fingerprint, idempotency_key=key)
        reply = expect(tool(**apply_args), "completed")
        assert expect(tool(**apply_args), "completed")["idempotent_replay"]
        return reply

    root_guid = apply(
        mcp.navis_create_set, name="Spatial fixture folder", definition=sets.FolderDefinition(kind="folder"),
    )["set"]["guid"]
    nested = apply(
        mcp.navis_create_set, name="Nested", parent_guid=root_guid, definition=sets.FolderDefinition(kind="folder"),
    )["set"]["guid"]
    static = sets.GuidRef(guid=apply(
        mcp.navis_create_set, name="Spatial result", parent_guid=nested,
        definition=sets.ExplicitDefinition(kind="explicit", items=spatial.Result(kind="result", result_ref=result)),
    )["set"]["guid"])
    evaluated = expect(mcp.navis_evaluate_set(set_ref=static, limit=1), "completed")
    assert evaluated["total_count"] == len(paths) and evaluated["result_ref"]
    assert expect(mcp.navis_get_set(set_ref=static))["set"]["item_count"] == len(paths)
    catalog = expect(mcp.navis_list_search_sets(folder=sets.GuidRef(guid=root_guid), limit=1))
    assert catalog["total_count"] == 2 and catalog["next_cursor"]
    assert expect(mcp.navis_list_search_sets(cursor=catalog["next_cursor"]))["sets"][0]["guid"] == static.guid

    definition = sets.NativeDefinition(where=sets.NativeWhere(any_of=[sets.NativeGroup(all_of=[
        sets.NativeCondition(binding=model.PropertyBinding(category_name="Item", property_name="Name", name_mode="display"), op="exists"),
    ])]))
    dynamic = sets.GuidRef(guid=apply(mcp.navis_create_set, name="Dynamic fixture", definition=definition)["set"]["guid"])
    details = expect(mcp.navis_get_set(set_ref=dynamic))
    assert details["set"]["kind"] == "search" and details["definition"]["complete_definition"]
    assert details["definition"]["scope"]["kind"] == "all_models"
    dynamic_page = job_result(expect(mcp.navis_evaluate_set(set_ref=dynamic, run_async=True))["job_id"])
    assert dynamic_page["total_count"] > 0 and dynamic_page["result_ref"]
    fixture_match = model.PropertyBinding(category_name="Fixture Witness", property_name="Fixture Match", name_mode="display")
    fixture_sequence = model.PropertyBinding(category_name="Fixture Witness", property_name="Fixture Sequence", name_mode="display")
    typed_definition = sets.NativeDefinition(case_sensitive=False, where=sets.NativeWhere(any_of=[
        sets.NativeGroup(all_of=[
            sets.NativeCondition(binding=fixture_match, op="equals", value_type="display_string", value="YES"),
            sets.NativeCondition(binding=fixture_sequence, op="less_than", value_type="int32", value=2),
        ]),
        sets.NativeGroup(all_of=[
            sets.NativeCondition(binding=fixture_sequence, op="equals", value_type="int32", value=2),
        ]),
    ]))
    apply(mcp.navis_update_set, set_ref=dynamic, change=sets.SearchChange(kind="replace_search", definition=typed_definition))
    updated_search = expect(mcp.navis_get_set(set_ref=dynamic))["definition"]
    assert [len(group) for group in updated_search["groups"]] == [2, 1]
    assert "IgnoreDisplayStringValueCase" in updated_search["groups"][0][0]["options"]
    assert expect(mcp.navis_evaluate_set(set_ref=dynamic))["total_count"] == 2
    unsupported = sets.NativeDefinition(where=sets.NativeWhere(any_of=[sets.NativeGroup(all_of=[
        sets.NativeCondition(binding=fixture_match, op="starts_with", value_type="display_string", value="ye"),
    ])]))
    assert mcp.navis_create_set(name="Unsupported fixture", definition=unsupported)["error"] == "unsupported_native_search"
    apply(mcp.navis_update_set, set_ref=static, change=sets.MembershipChange(
        kind="remove_members", items=spatial.Paths(kind="paths", path_ids=paths[:1]),
    ), expected_document_fingerprint=fingerprint, expected_model_revision=revision)
    assert expect(mcp.navis_evaluate_set(set_ref=static))["total_count"] == len(paths) - 1
    renamed = apply(mcp.navis_organize_set, set_ref=static, change=sets.Rename(kind="rename", name="Renamed fixture"))
    assert renamed["set"]["guid"] == static.guid and renamed["set"]["display_name"] == "Renamed fixture"
    moved = apply(mcp.navis_organize_set, set_ref=static, change=sets.Move(kind="move"))
    assert moved["set"]["guid"] == static.guid and moved["set"]["parent_guid"] is None

    fresh = expect(mcp.navis_evaluate_set(set_ref=static))
    ref = fresh["result_ref"]
    expect(mcp.visibility_isolate_items(visibility.ResultSelector(kind="result", result_ref=ref)), "planned")
    expect(mcp.navis_color_items("#abcdef", result_ref=ref), "planned")
    clip = expect(mcp.navis_section_around_items(result_ref=ref, padding_m=1), "planned")
    expect(mcp.navis_section_around_items(
        result_ref=ref, padding_m=1, dry_run=False, expected_document_fingerprint=fingerprint, idempotency_key=uuid4().hex,
    ), "completed")
    section_page = job_result(expect(mcp.navis_section_query_items(
        relation="intersecting", granularity="geometry", scope=model.Scope(visible_only=False),
    ))["job_id"])
    assert section_page["state_id"] != clip["previous_state_id"] and section_page["result_ref"]

    pair = sets.ClashPair(name="Spatial fixture clash", sets_a=[static], sets_b=[dynamic], type="Clearance", tolerance_m=0.1)
    expect(mcp.navis_build_clash_matrix(pairs=[pair]), "planned")
    matrix = expect(mcp.navis_build_clash_matrix(
        pairs=[pair], dry_run=False, expected_document_fingerprint=fingerprint, idempotency_key=uuid4().hex,
    ), "completed")
    assert matrix["verified_in_document"][0]["ok"]
    blocked = expect(mcp.navis_delete_set(set_ref=static, acknowledge_unverified_dependencies=True), "planned")
    assert blocked["blocking_dependencies"] >= 1
    refusal = mcp.navis_delete_set(
        dry_run=False, plan_id=blocked["plan_id"], expected_document_fingerprint=fingerprint, idempotency_key=uuid4().hex,
    )
    assert refusal["error"] == "set_delete_blocked"
    apply(mcp.navis_delete_set, set_ref=sets.GuidRef(guid=root_guid), recursive=True, acknowledge_unverified_dependencies=True)
    assert not expect(mcp.navis_health())["document"]["path"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_dir", type=Path)
    parser.add_argument("--keep-open", action="store_true")
    args = parser.parse_args()
    folder = args.fixture_dir.resolve(strict=True)
    pid = int((folder / "visibility-bridge.txt").read_text(encoding="ascii"))
    assert (folder / "native-set-replacement.txt").read_text(encoding="utf-8") == "verified"
    session = next(session for session in mcp.STATE.bridge.sessions() if session.pid == pid)
    expect(mcp.navis_target(session.target_id))
    health = expect(mcp.navis_health())
    sources = expect(mcp.navis_section_list_references())["sources"]
    if health["document"]["path"] or [source["source_name"] for source in sources] != [
        "visibility-a", "visibility-b", "visibility-c",
    ]:
        raise SystemExit("The target is not the disposable spatial fixture.")
    try:
        run(folder)
        print("Spatial and saved-set acceptance passed.")
    finally:
        if not args.keep_open:
            (folder / f"visibility-stop-{pid}").touch()


if __name__ == "__main__":
    main()

