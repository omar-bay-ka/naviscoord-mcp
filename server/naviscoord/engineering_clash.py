"""Typed access to native Clash Detective definitions and results."""

from __future__ import annotations

from collections import Counter, defaultdict
from types import SimpleNamespace
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from .analysis.cluster import _dbscan
from .engineering_measure import LiveScope, Vector, bounds_capture, same_revision, wait_capture
from .engineering_results import JOBS, STORE, invalid, portable
from .interrogation_tools import Scope
from .section_tools import Contract, Name
from .set_tools import NativeDefinition
from .state import StateError
from .visual_tools import call as mutate

Guid = Annotated[str, Field(pattern=r"^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$")]
ClashType = Literal["Hard", "HardConservative", "Clearance", "Duplicate"]
ClashStatus = Literal["New", "Active", "Reviewed", "Approved", "Resolved"]
Primitive = Literal["Triangles", "Lines", "Points"]


class TestRequest(Contract):
    operation: Literal["create", "edit", "rename", "duplicate", "move", "delete", "reset", "compact"]
    test_guid: Guid | None = None
    name: Name | None = None
    type: ClashType | None = None
    tolerance_m: Annotated[FiniteFloat, Field(ge=0)] | None = None
    simulation_type: Literal["None", "Timeliner"] | None = None
    simulation_step_s: Annotated[FiniteFloat, Field(gt=0)] | None = None
    first: Scope | NativeDefinition | None = None
    second: Scope | NativeDefinition | None = None
    primitives_a: Annotated[list[Primitive], Field(min_length=1, max_length=3)] | None = None
    primitives_b: Annotated[list[Primitive], Field(min_length=1, max_length=3)] | None = None
    confirm_result_loss: bool | None = None
    folder_guid: Guid | None = None
    expected_model_revision: Name | None = None


class ResultsPatch(Contract):
    result_guids: Annotated[list[Guid], Field(min_length=1, max_length=256)]
    status: ClashStatus | None = None
    name: Name | None = None
    description: Annotated[str, Field(max_length=4096)] | None = None
    comment: Name | None = None
    priority: Annotated[int, Field(ge=0, le=2147483647)] | None = None
    assignee: Name | None = None
    unassign: Literal[True] | None = None
    apply_to_group_children: bool | None = None
    confirm_disposition: Literal[True] | None = None


class GroupRequest(Contract):
    operation: Literal["create", "rename", "move", "merge", "split", "ungroup", "remove"]
    test_guid: Guid
    group_guid: Guid | None = None
    destination_group_guid: Guid | None = None
    name: Name | None = None
    result_guids: Annotated[list[Guid], Field(min_length=1, max_length=256)] | None = None


class RuleRequest(Contract):
    test_guid: Guid
    rule_index: Annotated[int, Field(ge=0)]
    enabled: bool
    expected_rule_ref: Name | None = None


class ResultFilters(Contract):
    test_guid: Guid | None = None
    group_guid: Guid | None = None
    guid: Guid | None = None
    kind: Literal["result", "group"] | None = None
    statuses: Annotated[list[ClashStatus], Field(max_length=5)] = Field(default_factory=list)
    test_type: ClashType | None = None
    assignee: Name | None = None
    priority: int | None = None
    min_distance_m: FiniteFloat | None = None
    max_distance_m: FiniteFloat | None = None
    source: Name | None = None
    discipline: Name | None = None
    category: Name | None = None
    level: Name | None = None
    region: tuple[Vector, Vector] | None = None
    simulation_type: Literal["Timeliner", "Animator"] | None = None
    simulation_name: Name | None = None
    item_paths: Annotated[list[Name], Field(max_length=1000)] = Field(default_factory=list)
    item_scope: LiveScope | None = None


def capture(state, operation, test_guid, *, session=None, check=None, limit=5000, result_guid=None):
    bridge = state.bridge
    session = session or bridge.resolve(for_mutation=test_guid is not None)
    bridge.require("clash/native", session=session)
    body = {"operation": operation, "expected_document_fingerprint": session.document_fingerprint, "limit": limit}
    if test_guid:
        body["test_guid"] = test_guid
    if result_guid:
        body["result_guid"] = result_guid
    if check is None:
        result = bridge.call("clash/native", body, session=session, mutating=False)
    else:
        job = bridge.submit_job("clash/native", body, target_id=session.target_id, session=session)
        if "error" in job:
            raise StateError(job.get("detail", str(job["error"])))
        result = wait_capture(bridge, session, job["job_id"], check)
    result["target_id"] = session.target_id
    return result


def test_list(state, test_guid, limit, cursor):
    if cursor:
        result_id = cursor.split(".", 1)[0]
        if len(result_id) != 32:
            return invalid("Invalid native test cursor.")
        page = STORE.page(result_id, "clash_test_catalog", limit, cursor[33:], {}, lambda row: True)
    else:
        result = capture(state, "tests", test_guid)
        if "error" in result:
            return result
        rows = result.pop("rows")
        if test_guid:
            return {**result, "test": rows[0] if rows else None}
        saved = STORE.create("clash_test_catalog", result, rows, status="verified" if result["exhaustive"] else "partial")
        result_id = saved["result_id"]
        page = STORE.page(result_id, "clash_test_catalog", limit, None, {}, lambda row: True)
    if page.get("next_cursor"):
        page["next_cursor"] = result_id + "." + page["next_cursor"]
    return page


def write(state, route, request, dry_run, plan_id, idempotency_key, expected_document_fingerprint):
    if dry_run == (request is None) or (not dry_run and not plan_id) or (dry_run and plan_id):
        return invalid("Preview the native edit with a request, then apply only its plan ID and document guards.")
    if isinstance(request, ResultsPatch) and request.assignee and request.unassign:
        return invalid("Assignment and unassignment are mutually exclusive.")
    return mutate(state, route, {"request": request, "dry_run": dry_run, "plan_id": plan_id,
                                 "idempotency_key": idempotency_key,
                                 "expected_document_fingerprint": expected_document_fingerprint},
                  write=True, planned=True)


def query(state, filters, result_id, limit, cursor, run_async):
    selected = (filters or ResultFilters()).model_dump(mode="json")
    if cursor and result_id is None:
        return invalid("A cursor requires its native clash result ID.")
    if selected["region"] and any(lo > hi for lo, hi in zip(*selected["region"])):
        return invalid("The region minimum must not exceed the maximum.")

    paths = set(selected["item_paths"])

    def matches(row):
        for key in ("test_guid", "group_guid", "guid", "kind", "test_type", "assignee", "priority", "level",
                    "simulation_type", "simulation_name"):
            expected = selected[key]
            actual = row.get(key)
            if key.endswith("guid") and isinstance(actual, str) and isinstance(expected, str):
                actual, expected = actual.lower(), expected.lower()
            if expected is not None and expected != actual:
                return False
        if selected["statuses"] and row["status"] not in selected["statuses"]:
            return False
        elements = [row.get(side) or {} for side in ("a", "b")]
        if selected["source"] is not None and not any(
            selected["source"] in {item.get("source_file"), item.get("model"), item.get("source_name")} for item in elements
        ):
            return False
        for key in ("discipline", "category"):
            if selected[key] is not None and not any(item.get(key) == selected[key] for item in elements):
                return False
        if (selected["item_scope"] is not None or paths) and not any(
            item.get("path_id") == path or (item.get("path_id") or "").startswith(path + "/")
            or item.get("parent_path_id") == path
            for item in elements for path in paths
        ):
            return False
        distance = row.get("distance_m")
        if selected["min_distance_m"] is not None and (distance is None or distance < selected["min_distance_m"]):
            return False
        if selected["max_distance_m"] is not None and (distance is None or distance > selected["max_distance_m"]):
            return False
        region = selected["region"]
        return not region or row.get("point") and all(a <= p <= b for p, a, b in zip(row["point"], *region))

    def work(check):
        if filters and filters.item_scope:
            meta, items = bounds_capture(state, filters.item_scope, check)
            if not meta.get("exhaustive") or meta.get("unmapped_count"):
                return {"error": "incomplete_clash_selection", "detail": "Resolve the complete live item scope before querying clashes."}
            paths.update(item["path_id"] for item in items)
            session = state.bridge.resolve_target(meta["target_id"])
            capture_data = capture(state, "results", selected["test_guid"], session=session, check=check, result_guid=selected["guid"])
            if not same_revision(meta, capture_data):
                return {"error": "model_revision_changed", "detail": "The item scope and clash results belong to different revisions."}
        else:
            capture_data = capture(state, "results", selected["test_guid"], check=check, result_guid=selected["guid"])
        rows = capture_data.pop("rows")
        matching = [row for row in rows if matches(row)]
        saved = STORE.create("native_clash_results", {**capture_data, "initial_filters": selected}, matching,
                             status="verified" if capture_data["exhaustive"] else "partial")
        return STORE.page(saved["result_id"], "native_clash_results", limit, None, selected, lambda row: True)

    if result_id:
        manifest = STORE.manifest(result_id, "native_clash_results")
        initial_filters = manifest["evidence"]["initial_filters"]
        if filters is None:
            selected = initial_filters
        elif selected != initial_filters:
            return invalid("Run a fresh native query to change its capture filters.")
        return STORE.page(result_id, "native_clash_results", limit, cursor, selected, lambda row: True)
    return JOBS.submit("clash_query_results", work) if run_async else work(lambda note: None)


Grouping = Literal["shared_element", "level", "discipline", "source", "proximity"]


def suggest_groups(result_id, by: Grouping, radius_m):
    if (by == "proximity") != (radius_m is not None):
        return invalid("Supply a positive radius for spatial grouping only.")
    manifest = STORE.manifest(result_id, "native_clash_results")
    leaves = [row for row in STORE.rows(result_id) if row["kind"] == "result" and row.get("guid") and row.get("test_guid")]
    counts = Counter((row["test_guid"], row["guid"]) for row in leaves)
    grouped = defaultdict(set)
    points = defaultdict(list)
    used = set()
    for row in leaves:
        test_guid, guid = row["test_guid"], row["guid"]
        if counts[test_guid, guid] != 1:
            continue
        elements = [row.get(side) or {} for side in ("a", "b")]
        if by == "shared_element":
            labels = [item.get("parent_path_id") or item.get("path_id") for item in elements]
        elif by == "level":
            labels = [row.get("level")]
        elif by == "proximity":
            labels = []
            if row.get("point"):
                points[test_guid].append(SimpleNamespace(point=tuple(row["point"]), guid=guid))
                used.add((test_guid, guid))
        else:
            key = "source_file" if by == "source" else "discipline"
            labels = [" / ".join(sorted({item[key] for item in elements if item.get(key)}))]
        for key in (label for label in labels if label):
            grouped[(test_guid, key)].add(guid)
            used.add((test_guid, guid))
    if by == "proximity":
        for test_guid, records in points.items():
            for number, group in enumerate(_dbscan(records, radius_m, min_samples=2), 1):
                grouped[(test_guid, f"Spatial group {number}")] = {record.guid for record in group}
    rows = [{"test_guid": key[0], "label": key[1], "count": len(members),
             "member_guids": sorted(members)} for key, members in sorted(grouped.items()) if len(members) > 1]
    evidence = {"source_result_id": result_id, "grouped_by": by, "proximity_radius_m": radius_m,
                "capture": manifest["evidence"], "unclassified_or_ambiguous": len(leaves) - len(used)}
    saved = STORE.create("clash_group_candidates", evidence, rows, status=manifest["evidence_status"])
    return {**saved, "rows": rows[:20]}


def snapshot(state):
    session = state.bridge.resolve(for_mutation=True)
    check = lambda note: None
    tests = capture(state, "tests", None, session=session, check=check)
    results = capture(state, "results", None, session=session, check=check)
    if tests["analysis_revision"] != results["analysis_revision"]:
        raise StateError("The clash tree changed during snapshot capture.")
    rows = results.pop("rows")
    rows = [row for row in rows if row["kind"] == "result"]
    evidence = {"capture": results, "tests": tests.pop("rows")}
    complete = tests["exhaustive"] and results["exhaustive"]
    return STORE.create("native_clash_snapshot", evidence, rows, status="verified" if complete else "partial")


def compare_snapshot(state, path):
    before, old = portable(None, path, "native_clash_snapshot")
    after = snapshot(state)
    a = before["evidence"]
    b = after["evidence"]
    if a["capture"]["document_fingerprint"] != b["capture"]["document_fingerprint"]:
        return {"error": "federation_mismatch", "detail": "The native clash snapshots belong to different federations."}
    old, new = list(old), list(STORE.rows(after["result_id"]))
    counts = [Counter((row["test_guid"], row["guid"]) for row in rows) for rows in (old, new)]
    indexes = [{(row["test_guid"], row["guid"]): row for row in rows
                if row["guid"] and row["test_guid"] and index[(row["test_guid"], row["guid"])] == 1}
               for rows, index in zip((old, new), counts)]
    tests = [{test["guid"]: test for test in evidence["tests"] if test["guid"]} for evidence in (a, b)]
    comparable = set()
    for key in tests[0].keys() & tests[1].keys():
        previous, current = tests[0][key], tests[1][key]
        if (previous["freshness"] == current["freshness"] == "host_reports_complete" and
                all(previous[field] == current[field] for field in ("type", "tolerance_m", "selection_a", "selection_b", "rules"))):
            comparable.add(key)
    rows = []
    for test_id, guid in sorted(indexes[0].keys() | indexes[1].keys()):
        previous, current = (index.get((test_id, guid)) for index in indexes)
        if test_id not in comparable:
            change = "unverified"
        elif previous is not None and current is not None:
            change = "explicitly_resolved" if current["status"] == "Resolved" else "persistent"
        elif a["capture"]["exhaustive"] and b["capture"]["exhaustive"]:
            change = "new" if current is not None else "no_longer_detected"
        else:
            change = "unverified"
        rows.append({"test_guid": test_id, "guid": guid, "change": change,
                     "previous_status": previous.get("status") if previous else None,
                     "current_status": current.get("status") if current else None})
    result = STORE.create("native_clash_comparison", {
        "baseline": before, "current": after, "counts": dict(Counter(row["change"] for row in rows)),
        "ambiguous_or_missing_guids": len(old) + len(new) - len(indexes[0]) - len(indexes[1]),
        "resolution_from_absence": False,
    }, rows, status="partial")
    return {**result, "rows": rows[:20]}
