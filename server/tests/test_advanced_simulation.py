from types import SimpleNamespace

import pytest

from naviscoord import engineering_results as eng
from naviscoord import quality_store as store
from naviscoord import rendering, simulation, timeliner
from naviscoord import visual_tools
from naviscoord.state import StateError


@pytest.fixture
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(eng, "STORE", eng.ResultStore(tmp_path / "engineering.sqlite3"))
    return tmp_path


def test_schedule_snapshot_evaluation_and_cost_rollup(isolated_store):
    start, finish = "2026-09-01", "2026-09-16"
    rows = [
        {"id": "parent", "name": "Civil", "material_cost": 100, "child_count": 1},
        {"id": "activity", "parent_id": "parent", "name": "Pour slab", "task_type": "Construct",
         "planned_start": start, "planned_end": finish,
         "material_cost": 40, "labor_cost": 30, "equipment_cost": 20, "subcontractor_cost": 10},
    ]
    snap = store.create_result("demo", timeliner.SNAPSHOT, {"time_zone": "UTC", "currency": "USD"}, rows)
    evaluate = timeliner.AnalysisRequest(operation="evaluate", schedule_id=snap["result_id"], start=finish, basis="comparison")
    result = timeliner.analyze("demo", evaluate, None, 50, None, False)
    slab = next(row for row in result["rows"] if row["task_id"] == "activity")
    assert slab["state"]["planned"]["state"] == "completed"
    assert slab["state"]["actual"]["state"] == "unknown"
    assert slab["variance_days"] is None
    costs = timeliner.AnalysisRequest(operation="costs", schedule_id=snap["result_id"], group_by="month")
    ledger = timeliner.analyze("demo", costs, None, 50, None, False)
    assert [(row["group"], row["derived_total"]) for row in ledger["rows"]] == [("2026-09", 100)]
    compare = timeliner.AnalysisRequest(operation="compare", schedule_id=snap["result_id"],
        changes=[timeliner.DatePatch(task_id="activity", fields=timeliner.TaskFields(planned_end="2026-09-30"))])
    difference = timeliner.analyze("demo", compare, None, 50, None, False)
    assert difference["rows"][0]["fields"] == ["planned_end"]
    assert timeliner.load_schedule("demo", snap["result_id"])[1][1]["planned_end"] == finish


def test_source_rejects_duplicate_external_activity_ids(isolated_store, monkeypatch):
    monkeypatch.setenv("NAVISCOORD_INPUT_ROOTS", str(isolated_store))
    path = isolated_store / "tasks.csv"
    path.write_text("ID,Name,Start,Finish\nA,Foundation,2026-01-01,2026-01-10\n"
                    "A,Structure,2026-01-11,2026-02-01\n", encoding="utf-8")
    spec = timeliner.SourceSpec(source_id="planner", name="Planner", path=str(path), format="csv", time_zone="UTC",
                               field_map={"activity_id": "ID", "name": "Name", "planned_start": "Start", "planned_end": "Finish"})
    with pytest.raises(StateError, match="Duplicate source activity ID"):
        timeliner.read_source(spec)


def test_pivot_and_camera_pose_use_world_coordinates():
    track = simulation.Track(id="door", kind="object", item_paths=["0/1"], pivot_m=(1, 0, 0),
        frames=[simulation.Frame(time_s=0, rotation_xyzw=(0, 0, 0, 1)),
                simulation.Frame(time_s=2, rotation_xyzw=(0, 0, 1, 0))])
    scene = simulation.Scene(name="Door", duration_s=2, target_id="target", document_fingerprint="fp",
                             model_revision="revision", tracks=[track])
    frame = simulation.frame_at(scene, 1)
    motion = simulation.motion_at("0/1/2", simulation.object_tracks(frame))
    assert simulation.transform((2, 0, 0), motion) == pytest.approx((1, 1, 0))
    assert simulation.sample_times(0, 2, 0.75, [0.4, 1.3]) == [0, 0.4, 0.75, 1.3, 1.5, 2]
    cam = simulation.Scene(name="Tour", duration_s=2, tracks=[simulation.Track(id="view", kind="camera",
        frames=[simulation.Frame(time_s=0, position_m=(0, 0, 2)), simulation.Frame(time_s=2, position_m=(2, 0, 2))])])
    assert rendering.scene_fields(simulation.frame_at(cam, 1))["pose"].position.xyz == (1, 0, 2)


def test_mapping_task_ownership_and_playback_stop(isolated_store):
    scene = simulation.Scene(name="Walkthrough", duration_s=3, tracks=[
        simulation.Track(id="camera", kind="camera", frames=[simulation.Frame(time_s=0, position_m=(0, 0, 1))])])
    pending = simulation.manage_scene("demo", "preview", simulation.SceneChange(scene_id="tour", scene=scene), None, None)
    simulation.manage_scene("demo", "apply", None, None, pending["plan_id"])
    reference = store.Ref(id="tour", version=1)
    playback = simulation.control("demo", "prepare", None, simulation.PlaybackRequest(scene=reference), None)
    sought = simulation.control("demo", "seek", playback["playback_id"], None, 2)
    assert sought["time_s"] == 2
    assert sought["working_document_touched"] is False
    assert simulation.control("demo", "stop", playback["playback_id"], None, None)["status"] == "stopped"
    with pytest.raises(StateError, match="unavailable"):
        simulation.control("demo", "status", playback["playback_id"], None, None)


def test_sampled_bounds_report_method_and_finite_coverage(isolated_store, monkeypatch):
    metadata = {"target_id": "target", "document_fingerprint": "fp", "model_revision": "r", "exhaustive": True}
    a = {"path_id": "0/1", "status": "available", "min": (0, 0, 0), "max": (1, 1, 1)}
    b = {"path_id": "0/2", "status": "available", "min": (2, 0, 0), "max": (3, 1, 1)}
    monkeypatch.setattr(simulation, "capture_operands", lambda state, request, check: [(metadata, [a]), (metadata, [b])])
    scene = simulation.Scene(name="Move", target_id="target", document_fingerprint="fp", model_revision="r", duration_s=2,
        tracks=[simulation.Track(id="object", kind="object", item_paths=["0/1"], frames=[
            simulation.Frame(time_s=0, position_m=(0, 0, 0)), simulation.Frame(time_s=2, position_m=(2, 0, 0))])])
    plan = simulation.manage_scene("demo", "preview", simulation.SceneChange(scene_id="move", scene=scene), None, None)
    simulation.manage_scene("demo", "apply", None, None, plan["plan_id"])
    request = simulation.ClashRequest(first={"scope": {"kind": "federation"}}, second={"scope": {"kind": "federation"}},
        scene=store.Ref(id="move", version=1), times=simulation.Range(end_s=2, step_s=1))
    result = simulation.clash(SimpleNamespace(), "demo", request, None, 50, None, False)
    assert result["evidence"]["sampling_is_continuous"] is False
    assert result["evidence_status"] == "approximate"
    assert [(row["first_time_s"], row["last_time_s"], row["method"]) for row in result["rows"]] == [
        (1, 2, "transformed_bounds")]


def test_render_configuration_uses_camera_display_contract():
    session = SimpleNamespace(target_id="target", document_fingerprint="fingerprint")

    class Bridge:
        def resolve_target(self, target):
            assert target == "target"
            return session

        def require(self, route, **kwargs):
            assert route.startswith("camera/")

        def call(self, route, payload, *, session, mutating):
            if route == "camera/get_state":
                return {"camera_state_id": "camera", "render_style": "Shaded"}
            assert payload["display"] == {"render_style": "wireframe", "lighting": "headlight"}
            assert payload["expected_camera_state_id"] == "camera"
            assert "render_style" not in payload
            return {"status": "completed"}

    state = SimpleNamespace(bridge=Bridge(), require_mutable=lambda expected, **kwargs: expected)
    display = visual_tools.Display(render_style="wireframe", lighting="headlight")
    preview = rendering.configure(state, "target", display, True, None, "")
    assert preview["status"] == "planned"
    applied = rendering.configure(state, "target", display, False, preview["camera_state_id"], preview["document_fingerprint"])
    assert applied["status"] == "completed"


def test_schedule_quantity_join_counts_shared_leaf_once(isolated_store):
    revision = {"target_id": "target", "document_fingerprint": "fp", "model_revision": "r"}
    manifest = store.create_result("demo", "quantity_takeoff", {
        "capture": revision, "profile": {"quantities": [{"key": "concrete", "additive": True}]}},
        [{"item": {"path_id": "0/4/9"}, "quantity": "concrete", "unit": "m3", "value": 5}])
    rows = [{"task_id": "form", "item_paths": ["0/4"]}, {"task_id": "pour", "item_paths": ["0/4/9"]}]
    totals = timeliner.quantity_join("demo", manifest["result_id"], revision, rows)
    assert [row["quantities"][0]["value"] for row in rows] == [5, 5]
    assert totals["unique_quantities"] == [{"quantity": "concrete", "unit": "m3", "value": 5}]
