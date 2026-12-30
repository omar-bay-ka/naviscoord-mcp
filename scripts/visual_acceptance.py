"""Exercise visual interaction through a disposable VisibilityFixture session."""

from __future__ import annotations

import argparse
import math
import os
import time
from pathlib import Path
from uuid import uuid4

from visibility_acceptance import apply as apply_visibility, expect, is_hidden, mcp
from naviscoord import visual_tools as visual
from naviscoord.visibility_tools import PathSelector


def apply(tool, **spec):
    preview = expect(tool(**spec), "planned")
    arguments = dict(dry_run=False, plan_id=preview["plan_id"],
                     expected_document_fingerprint=preview["document_fingerprint_before"],
                     idempotency_key=uuid4().hex)
    result = expect(tool(**arguments), "completed")
    replay = expect(tool(**arguments), "completed")
    assert replay["idempotent_replay"], replay
    return result


def close_vectors(actual, expected):
    assert len(actual) == len(expected) and all(
        math.isclose(a, b, rel_tol=1e-7, abs_tol=1e-7) for a, b in zip(actual, expected, strict=True)
    ), (actual, expected)


def run(folder: Path):
    capabilities = expect(mcp.navis_capabilities())["visual_interaction"]
    assert capabilities["active_3d_view"], capabilities
    before = expect(mcp.navis_camera_get_state(capture=True))
    selected = visual.ScopeTarget(kind="selection")
    top = visual.Preset(kind="preset", name="top")
    fitted = expect(mcp.navis_camera_fit(selected, orientation=top), "completed")["after"]
    close_vectors(fitted["direction"], (0, 0, -1))
    close_vectors(fitted["up"], (0, 1, 0))
    current = expect(mcp.navis_camera_get_state())
    assert fitted["camera_state_id"] == current["camera_state_id"]
    restored = expect(mcp.navis_camera_restore(previous=True), "completed")["after"]
    close_vectors(restored["position_m"], before["position_m"])
    close_vectors(restored["direction"], before["direction"])
    checkpoint = expect(mcp.navis_visual_capture(components=["camera", "selection"]))
    fitted = expect(mcp.navis_camera_fit(selected, orientation=top), "completed")
    assert "projected_bounds_px" in fitted, fitted
    projected = expect(mcp.navis_camera_set_pose(projection="orthographic"), "completed")
    assert projected["after"]["projection"] == "orthographic", projected
    orbited = expect(mcp.navis_camera_orbit("focal_point", azimuth_deg=20, elevation_deg=-15), "completed")
    assert orbited["after"]["focal_distance_m"] > 0, orbited
    apply(mcp.navis_visual_restore, snapshot_id=checkpoint["snapshot_id"])
    if capabilities["section_intersection_framing"]:
        section = expect(mcp.navis_visual_capture(components=["camera", "clipping"]))
        expect(mcp.navis_section_around_items(current_selection=True, padding_m=0.5, dry_run=False), "completed")
        expect(mcp.navis_camera_fit(selected, bounds_mode="section_intersection"), "completed")
        apply(mcp.navis_visual_restore, snapshot_id=section["snapshot_id"])
        assert not expect(mcp.navis_section_get_state())["active"]
    visibility = expect(mcp.navis_visual_capture(components=["visibility"]))
    old_hidden = is_hidden("2")
    apply_visibility(mcp.visibility_hide_items, targets=PathSelector(kind="paths", path_ids=["2"]))
    assert is_hidden("2") != old_hidden
    apply(mcp.navis_visual_restore, snapshot_id=visibility["snapshot_id"])
    assert is_hidden("2") == old_hidden

    index = expect(mcp.navis_viewpoint_list(recursive=True))
    assert any(item["name"] == "Visibility Fixture Folder" for item in index["items"])
    parent = visual.ViewpointRef(folder_path=["Visibility Fixture Folder"])
    created = apply(mcp.navis_viewpoint_create, specs=[visual.ViewpointSpec(
        name="Visual Acceptance Top", folder=parent,
        source=visual.FitView(kind="fit", fit=visual.Fit(target=selected, orientation=top)),
    )])
    ref = visual.ViewpointRef.model_validate(created["viewpoints"][0])
    detail = expect(mcp.navis_viewpoint_get(ref))["item"]
    close_vectors(detail["camera"]["direction"], (0, 0, -1))
    expect(mcp.navis_viewpoint_activate(ref), "completed")
    archive = apply(mcp.navis_viewpoint_organize, operations=[
        visual.CreateViewpointFolder(kind="create_folder", name="Visual Archive")
    ])["item"]
    os.environ["NAVISCOORD_OUTPUT_ROOTS"] = str(folder)
    file = folder / "visual.viewpoints.json"
    expect(mcp.navis_viewpoint_transfer(visual.ExportViewpoints(
        kind="export", refs=[parent], path=str(file)
    )), "completed")
    imported = apply(mcp.navis_viewpoint_transfer, request=visual.ImportViewpoints(
        kind="import", path=str(file), destination=visual.ViewpointRef.model_validate(archive),
        confirm_same_world_frame=True,
    ))
    assert len(imported["viewpoints"]) == 1, imported
    reviewed = next((item for item in index["items"] if item["name"] == "Reviewed Fixture View"), None)
    if reviewed:
        reviewed_ref = visual.ViewpointRef.model_validate(reviewed["ref"])
        comments = expect(mcp.navis_viewpoint_get(reviewed_ref, include_comments=True))["item"]["comments"]
        assert comments
        apply(mcp.navis_viewpoint_organize, operations=[visual.MoveViewpoint(
            kind="move", ref=reviewed_ref, parent=visual.ViewpointRef.model_validate(archive),
        )])
        apply(mcp.navis_viewpoint_organize, operations=[visual.RenameViewpoint(
            kind="rename", ref=reviewed_ref, name="Archived Fixture Review",
        )])
        assert expect(mcp.navis_viewpoint_get(reviewed_ref, include_comments=True))["item"]["comments"] == comments

    appearance = expect(mcp.navis_appearance_get_state(selected))["items"]
    styled = apply(mcp.navis_appearance_apply, rules=[
        visual.AppearanceRule(id="color", target=selected, style=visual.AppearanceStyle(color="#1144AA")),
        visual.AppearanceRule(id="fade", target=selected, style=visual.AppearanceStyle(transparency_percent=65)),
    ])
    assert styled["overlapping_geometry_count"] > 0
    for item in expect(mcp.navis_appearance_get_state(selected))["items"]:
        close_vectors(item["permanent_rgba_transparency"], (17 / 255, 68 / 255, 170 / 255, 0.65))
    apply(mcp.navis_appearance_reset, request=visual.RestoreAppearance(
        kind="restore_operation", appearance_operation_id=styled["appearance_operation_id"]
    ))
    after = expect(mcp.navis_appearance_get_state(selected))["items"]
    for old, new in zip(appearance, after, strict=True):
        close_vectors(new["permanent_rgba_transparency"], old["permanent_rgba_transparency"])
    if reviewed:
        expect(mcp.navis_save_as(str(folder / "visual-persisted.nwf")), "completed")
        request = folder / "visual-reopen-request.txt"
        draft = request.with_suffix(".pending")
        draft.write_text(ref.guid, encoding="ascii")
        draft.replace(request)
        result = folder / "visual-reopen-result.txt"
        deadline = time.monotonic() + 30
        while not result.exists() and time.monotonic() < deadline:
            time.sleep(0.15)
        assert result.is_file() and result.read_text(encoding="utf-8") == "verified"
        fingerprint = expect(mcp.navis_health())["document"]["fingerprint"]
        deadline = time.monotonic() + 35
        while mcp.STATE.bridge.resolve().document_fingerprint != fingerprint:
            if time.monotonic() >= deadline:
                raise TimeoutError("The reopened fixture's document fingerprint did not reach its session registry.")
            time.sleep(0.15)
        persisted = expect(mcp.navis_viewpoint_get(ref))["item"]
        close_vectors(persisted["camera"]["direction"], (0, 0, -1))
        assert expect(mcp.navis_viewpoint_get(reviewed_ref, include_comments=True))["item"]["comments"] == comments


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--keep-open", action="store_true")
    args = parser.parse_args()
    pid = int((args.fixture / "visibility-bridge.txt").read_text(encoding="ascii"))
    matches = [session for session in expect(mcp.navis_sessions())["sessions"]
               if session["pid"] == pid and session["port"] == 8881]
    assert len(matches) == 1, matches
    expect(mcp.navis_target(matches[0]["target_id"]))
    health = expect(mcp.navis_health())
    sources = expect(mcp.navis_section_list_references())["sources"]
    if health["document"]["path"] or [row["source_name"] for row in sources] != ["visibility-a", "visibility-b", "visibility-c"]:
        raise SystemExit("The target is not the disposable visibility fixture.")
    try:
        run(args.fixture.resolve())
        print("Visual interaction fixture passed.")
    finally:
        if not args.keep_open:
            (args.fixture / f"visibility-stop-{pid}").touch()


if __name__ == "__main__":
    main()
