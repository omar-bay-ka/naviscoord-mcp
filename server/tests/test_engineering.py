from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from naviscoord import engineering_measure as measure
from naviscoord import engineering_quantity as quantity
from naviscoord import engineering_results as results
from naviscoord import engineering_revisions as revisions
from naviscoord.engineering_mesh import convex_volume, mesh_distance, projected_pair_distance
from naviscoord.interrogation_tools import Scope
from naviscoord.paths import reset_policy


@pytest.fixture
def artifacts(monkeypatch, tmp_path):
    monkeypatch.setattr(results.STORE, "path", tmp_path / "engineering.sqlite3")
    monkeypatch.setenv("NAVISCOORD_OUTPUT_ROOTS", str(tmp_path))
    reset_policy()
    yield tmp_path
    reset_policy()


def test_point_units_elevation_angle_and_polygon(artifacts):
    frame = measure.CoordinateFrame(kind="explicit", name="Fixture", up=(0, 1, 0))
    pair = measure.measure_points(None, "differences", [(0, 0, 0), (1200, 500, 0)], frame, "mm", 0, "")
    row = pair["rows"][0]
    assert row["distance_m"] == pytest.approx(1.3)
    assert row["horizontal_m"] == pytest.approx(1.2)
    assert row["elevation_difference_m"] == pytest.approx(0.5)
    angle = measure.measure_points(None, "angle", [(0, 0, 0), (1, 0, 0), (2, 2, 2), (2, 3, 2)], frame, "m", 0, "")
    assert angle["rows"][0]["angle_degrees"] == 90
    area = measure.polygon([(0, 0, 0), (2, 0, 0), (2, 3, 0), (0, 3, 0)], 0)
    assert area["area_m2"] == pytest.approx(6)
    assert area["perimeter_m"] == 10
    with pytest.raises(results.StateError, match="intersect"):
        measure.polygon([(0, 0, 0), (2, 3, 0), (2, 0, 0), (0, 3, 0)], 0)


def test_mesh_witnesses_and_volume_conditions():
    a = ((0, 0, 0), (1, 0, 0), (0, 1, 0))
    b = ((0, 0, 0.15), (1, 0, 0.15), (0, 1, 0.15))
    distance, first, second = mesh_distance([a], [b], lambda note: None)
    assert (distance, first, second) == (0.15, a[0], b[0])
    crossing = ((0.2, 0.2, -1), (0.2, 0.2, 1))
    assert mesh_distance([a], [crossing], lambda note: None)[0] == 0
    direction = (0, 0, 1)
    assert projected_pair_distance([a], [b], "directional", direction, lambda note: None)[0] == pytest.approx(0.15)
    assert projected_pair_distance([a], [b], "horizontal", direction, lambda note: None)[0] == 0
    assert projected_pair_distance([b], [a], "directional", direction, lambda note: None)[0] == float("inf")
    o, x, y, z = (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)
    shell = [(o, y, x), (o, x, z), (o, z, y), (x, y, z)]
    assert convex_volume(shell, lambda note: None) == pytest.approx(1 / 6)
    assert convex_volume(shell[:-1], lambda note: None) is None
    assert convex_volume([*shell, shell[0]], lambda note: None) is None


def test_store_cursor_portable_json_and_excel(artifacts):
    manifest = results.STORE.create("model_snapshot", {"frame": "fixture"}, [
        {"id": 1, "value": "=FORMULA()"}, {"id": 2}, {"id": 3},
    ])
    result_id = manifest["result_id"]
    first = results.STORE.page(result_id, "model_snapshot", 1, None, {}, lambda row: True)
    second = results.STORE.page(result_id, "model_snapshot", 1, first["next_cursor"], {}, lambda row: True)
    assert [row["id"] for row in second["rows"]] == [2]
    assert results.STORE.page(result_id, "model_snapshot", 1, first["next_cursor"], {"other": True},
                              lambda row: True)["error"] == "invalid_arguments"
    reopened = results.ResultStore(results.STORE.path)
    assert reopened.manifest(result_id)["row_count"] == 3
    file = artifacts / "revision.json"
    results.export(result_id, str(file), "json", False)
    exported, rows = results.portable(None, str(file), "model_snapshot")
    assert exported == manifest
    assert rows[0]["value"] == "=FORMULA()"
    workbook = artifacts / "revision.xlsx"
    results.export(result_id, str(workbook), "xlsx", False)
    with ZipFile(workbook) as archive:
        evidence_sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert evidence_sheet.findall(".//{*}f") == []
        assert "FORMULA()" in "".join(evidence_sheet.itertext())


def test_incomplete_geometry_clearances_never_report_a_violation(monkeypatch, artifacts):
    first = measure.LiveScope(scope=Scope(kind="current_selection"))
    second = measure.LiveScope(scope=Scope(kind="sources", model_indices=[0]))
    meta = {"target_id": "target", "document_fingerprint": "fp", "model_revision": "revision", "exhaustive": True,
            "unmapped_count": 0, "coordinates": {"up": (0, 0, 1)}}
    close = {"path_id": "0/1", "status": "available", "min": (0, 0, 0), "max": (1, 1, 1)}
    nearby = {"path_id": "0/2", "status": "available", "min": (1.10, 0, 0), "max": (2, 1, 1)}
    distant = {"path_id": "0/3", "status": "available", "min": (1.20, 0, 0), "max": (2, 1, 1)}
    monkeypatch.setattr(measure, "bounds_capture", lambda state, target, check:
                        (meta, [close]) if target.scope.kind == "current_selection" else (meta, [nearby, distant]))
    monkeypatch.setattr(measure, "pin_scope", lambda state, target: target)
    request = measure.ClearanceRequest(first=first, second=second, minimum=150, unit="mm")
    result = measure.distances(None, request, False)
    assert result["evidence"]["clearance_counts"] == {"approximate_candidate": 1, "confirmed_pass": 1}
    assert result["nearest_candidates"][0]["distance_m"] is None


def test_profile_revision_takeoff_missing_values_and_hierarchy(monkeypatch, artifacts):
    monkeypatch.setattr(quantity, "pin_scope", lambda state, target: target)
    profile = quantity.QuantityProfile.model_validate({
        "name": "Mechanical", "scope": {"kind": "federation"}, "group_by": ["source_model"],
        "columns": [{"key": "length", "binding": {"category_name": "fixture", "property_name": "length", "source_unit": "m"}}],
        "quantities": [{"key": "length", "method": "published", "unit": "mm", "additive": True, "property_keys": ["length"]}],
    })
    request = quantity.ProfileRequest(operation="create", profile=profile)
    preview = quantity.manage_profile(request, True, None, 20, 0)
    first = quantity.manage_profile(None, False, preview["plan_id"], 20, 0)
    assert first["revision"] == 1
    assert quantity.manage_profile(None, False, preview["plan_id"], 20, 0)["error"] == "plan_stale"
    meta = {"source_models": [{"model_index": 0, "name": "HVAC", "source_guid": "source"}], "exhaustive": True}
    published = {"status": "available", "normalized_value": 1.25, "normalized_unit": "m"}
    monkeypatch.setattr(quantity, "live_pages", lambda *args, **kwargs: (meta, [
        {"model_index": 0, "path_id": "0/1", "properties": {"length": published}},
        {"model_index": 0, "path_id": "0/1/0", "properties": {"length": published}},
        {"model_index": 0, "path_id": "0/3", "properties": {}},
    ]))
    takeoff = quantity.takeoff(None, first["profile_id"], 1, None, False)
    assert takeoff["evidence"]["totals"]["length"]["value"] == 1250
    assert takeoff["evidence"]["coverage"] == {"excluded": 1, "contribution": 1, "missing": 1}
    findings = quantity.validate(takeoff["result_id"])
    assert findings["evidence"]["findings_by_code"] == {"overlapping_parent": 1, "missing_property": 1}


def test_revision_comparison_keeps_duplicate_identity_ambiguous(artifacts):
    evidence = {
        "capture": {"source_models": [{"model_index": 0, "source_guid": "s", "name": "Structural", "placement": [0] * 12}],
                    "granularity": "engineering_object", "exhaustive": True, "unmapped_count": 0,
                    "coordinates": {"coordinate_system": "federation_world", "up": [0, 0, 1]}},
        "scope": {"kind": "federation"},
    }
    def row(path, key):
        return {"path_id": path, "model_index": 0, "identifier_status": "checked",
                "source_identifiers": [{"kind": "revit_element_id", "value": key}]}

    old = results.STORE.create("model_snapshot", evidence, [row("0/1", 11), row("0/2", 11)])
    new = results.STORE.create("model_snapshot", evidence, [row("0/3", 11)])
    request = revisions.CompareRequest(baseline={"kind": "result", "result_id": old["result_id"]},
                                       current={"kind": "result", "result_id": new["result_id"]},
                                       position_tolerance_m=0.05, dimension_tolerance_m=0.01)
    report = revisions.compare(SimpleNamespace(), request, False)
    assert report["evidence"]["change_counts"] == {"ambiguous": 1}
