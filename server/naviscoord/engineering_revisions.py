"""Revision inventories and evidence-based model comparison."""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from math import acos, degrees, hypot, isclose
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat, model_validator

from .engineering_measure import InventoryOptions, LiveScope, Vector, bounds, dot, live_pages, pin_scope, sub, unit
from .engineering_mesh import cross, nearest_point_pair, registered_geometry
from .engineering_results import JOBS, STORE, ResultId, encode, invalid, portable
from .interrogation_tools import Column
from .section_tools import Contract, Name
from .state import StateError


class CaptureRequest(LiveScope):
    columns: Annotated[list[Column], Field(max_length=32)] = Field(default_factory=list)
    revision_label: Name | None = None
    geometry_mode: Literal["bounds", "signature", "primitives"] = "bounds"


class SnapshotSource(Contract):
    kind: Literal["result", "file", "live"]
    result_id: ResultId | None = None
    path: Name | None = None
    live: CaptureRequest | None = None

    @model_validator(mode="after")
    def verify_source(self):
        if (self.result_id is not None, self.path is not None, self.live is not None) != (
            self.kind == "result", self.kind == "file", self.kind == "live"
        ):
            raise ValueError("Provide only the selected revision source.")
        return self


class SourcePair(Contract):
    baseline_index: Annotated[int, Field(ge=0)]
    current_index: Annotated[int, Field(ge=0)]
    current_to_baseline_translation_m: Vector | None = None


class CompareRequest(Contract):
    baseline: SnapshotSource
    current: SnapshotSource
    position_tolerance_m: Annotated[FiniteFloat, Field(ge=0)]
    dimension_tolerance_m: Annotated[FiniteFloat, Field(ge=0)]
    numeric_property_tolerance: Annotated[FiniteFloat, Field(ge=0)] = 0
    rotation_tolerance_degrees: Annotated[FiniteFloat, Field(ge=0, le=180)] | None = None
    geometry_tolerance_m: Annotated[FiniteFloat, Field(ge=0)] | None = None
    source_pairs: Annotated[list[SourcePair], Field(max_length=1024)] = Field(default_factory=list)


class ChangeFilters(Contract):
    types: list[Name] = Field(default_factory=list, max_length=14)
    source: Name | None = None
    modified_property: Name | None = None
    min_displacement_m: Annotated[FiniteFloat, Field(ge=0)] | None = None
    matching: Literal["authoring_id", "ambiguous", "unmatched"] | None = None
    category: Name | None = None
    discipline: Name | None = None
    level: Name | None = None
    region: tuple[Vector, Vector] | None = None


def capture(state, request: CaptureRequest, check):
    if len({column.key for column in request.columns}) != len(request.columns):
        raise StateError("Property projection keys must be unique.")
    provenance, rows = live_pages(state, request, "engineering_inventory", check, columns=request.columns,
                                  options=InventoryOptions(include_internal=True, ancestor_mode="nearest",
                                                           include_primitives=request.geometry_mode != "bounds"))
    for row in rows:
        if request.geometry_mode == "bounds":
            break
        check("Recording revision geometry evidence")
        primitives, reason = registered_geometry(row)
        raw = row.pop("geometry", None) or {}
        row["geometry_coverage"] = {key: value for key, value in raw.items() if key != "primitives_m"}
        if not primitives:
            row["geometry_coverage"]["reason"] = reason
            continue
        row["geometry_signature"] = signature(primitives)
        if request.geometry_mode == "primitives":
            row["primitives_m"] = primitives
    item_ids = {row["path_id"]: identity(row) for row in rows}
    for row in rows:
        path = row["path_id"]
        while "/" in path:
            path = path.rsplit("/", 1)[0]
            if parent := item_ids.get(path):
                row["parent_authoring_id"] = parent
                break
    return STORE.create("model_snapshot", {
        "capture": provenance, "scope": request.scope.model_dump(mode="json", exclude_none=True),
        "revision_label": request.revision_label,
        "bindings": [column.model_dump(mode="json", exclude_none=True) for column in request.columns],
        "geometry_evidence": request.geometry_mode,
    }, rows, status="verified" if provenance["exhaustive"] else "partial")


def capture_snapshot(state, request, run_async):
    request = pin_scope(state, request)
    work = lambda check: capture(state, request, check)
    return JOBS.submit("model_capture_snapshot", work) if run_async else work(lambda note: None)


def read_revision(state, spec, check):
    if spec.live is not None:
        manifest = capture(state, spec.live, check)
        return manifest, list(STORE.rows(manifest["result_id"]))
    manifest, rows = portable(spec.result_id, spec.path, "model_snapshot")
    return manifest, list(rows)


def model_sources(manifest):
    return {model["model_index"]: model for model in manifest["evidence"]["capture"]["source_models"]}


def match_sources(before, after, pairs):
    a_models, b_models = model_sources(before), model_sources(after)
    used_a, used_b, matched = set(), set(), []
    for pair in pairs:
        ai, bi = pair.baseline_index, pair.current_index
        if ai not in a_models or bi not in b_models or ai in used_a or bi in used_b:
            raise StateError("Source correspondence must pair existing sources one-to-one.")
        used_a.add(ai)
        used_b.add(bi)
        matched.append((ai, bi, pair.current_to_baseline_translation_m, "caller_mapped"))
    left = defaultdict(list)
    right = defaultdict(list)
    for index, model in a_models.items():
        if index not in used_a and model.get("source_guid"):
            left[model["source_guid"]].append(index)
    for index, model in b_models.items():
        if index not in used_b and model.get("source_guid"):
            right[model["source_guid"]].append(index)
    for key in sorted(left.keys() & right.keys()):
        if len(left[key]) == len(right[key]) == 1:
            ai, bi = left[key][0], right[key][0]
            matched.append((ai, bi, None, "source_guid"))
            used_a.add(ai)
            used_b.add(bi)
    return matched, sorted(a_models.keys() - used_a), sorted(b_models.keys() - used_b)


def identity(row):
    if row.get("identifier_status") != "checked":
        return None
    for kind in ("revit_unique_id", "ifc_global_id", "revit_element_id", "autocad_handle"):
        values = {encode(item["value"]) for item in row.get("source_identifiers", [])
                  if item.get("kind") == kind and item.get("value") not in (None, "", 0)}
        if values:
            return (kind, values.pop()) if len(values) == 1 else None
    return None


def cell_value(cell):
    if cell.get("status") != "available":
        return None
    normalized = cell.get("normalized_value")
    return normalized if normalized is not None else cell.get("raw_value")


def signature(primitives):
    """Translation-normalized tessellation signature, independent of callback order."""
    origin = min(point for shape in primitives for point in shape)
    shape = sorted(tuple(sorted(tuple(round(value, 8) for value in sub(point, origin)) for point in primitive))
                   for primitive in primitives)
    return sha256(encode(shape).encode()).hexdigest()


def rotation_difference(a, b):
    # Refuse shear and nonuniform scale. Report only an angle between comparable orthogonal bases.
    basis = []
    for transform in (a, b):
        axes = [transform[i:i + 3] for i in (3, 6, 9)]
        norms = [hypot(*axis) for axis in axes]
        if min(norms) == 0 or max(norms) / min(norms) > 1 + 1e-8:
            return None
        normalized = [unit(axis) for axis in axes]
        if any(abs(dot(normalized[i], normalized[j])) > 1e-8 for i, j in ((0, 1), (0, 2), (1, 2))):
            return None
        if dot(cross(*normalized[:2]), normalized[2]) < 0:
            return None
        basis.append(normalized)
    trace = sum(dot(x, y) for x, y in zip(*basis))
    return degrees(acos(max(-1, min(1, (trace - 1) / 2))))


def measured_geometry_change(before, after, offset, tolerance, check):
    if not before or not after:
        return None
    if len(before) * len(after) > 25_000:
        return None
    a = [tuple(tuple(point) for point in primitive) for primitive in before]
    b = [tuple(tuple(value + move for value, move in zip(point, offset)) for point in primitive) for primitive in after]
    for source, target in ((a, b), (b, a)):
        for vertex in sorted({point for primitive in source for point in primitive}):
            check("Comparing loaded geometric evidence")
            distance = min(hypot(*sub(x, y)) for shape in target for x, y in nearest_point_pair(vertex, shape))
            if distance > tolerance:
                return {"witness_in_baseline_frame_m": vertex, "minimum_mesh_distance_m": distance,
                        "tolerance_m": tolerance, "representation": "loaded_tessellation"}
    return None


def compare_row(a, b, request, translation, comparable_properties, spatial_ready,
                first_scale, second_scale, check):
    types = []
    properties = {}
    for key in sorted(comparable_properties):
        old = a.get("properties", {}).get(key, {})
        new = b.get("properties", {}).get(key, {})
        av, bv = cell_value(old), cell_value(new)
        if av is None or bv is None or old.get("normalized_unit") != new.get("normalized_unit"):
            continue
        if type(av) in {int, float} and type(bv) in {int, float}:
            changed = not isclose(av, bv, rel_tol=0, abs_tol=request.numeric_property_tolerance)
        else:
            changed = type(av) is not type(bv) or av != bv
        if changed:
            properties[key] = {"previous": old, "current": new}
    if properties:
        types.append("property_modified")
        for key, change in (("material", "material_changed"), ("category", "classification_changed"),
                            ("classification", "classification_changed")):
            if key in properties and change not in types:
                types.append(change)
    if a.get("parent_authoring_id") and b.get("parent_authoring_id") and a["parent_authoring_id"] != b["parent_authoring_id"]:
        types.append("hierarchy_changed")
    box_a, box_b = bounds(a.get("bounds", {})), bounds(b.get("bounds", {}))
    delta = None
    placement_delta = None
    rotation = None
    geometry_change = None
    signature_a, signature_b = a.get("geometry_signature"), b.get("geometry_signature")
    geometry_evidence = "bounds_only" if spatial_ready else "alignment_unverified"
    before_transform, after_transform = a.get("original_geometry_transform"), b.get("original_geometry_transform")
    if box_a and box_b and spatial_ready:
        # Bounds centres are observed positions. A shape change can move a centre without moving the element.
        center_a, center_b = a["bounds"]["center"], b["bounds"]["center"]
        delta = sub(tuple(value + offset for value, offset in zip(center_b, translation)), center_a)
        if hypot(*delta) > request.position_tolerance_m:
            types.append("bounds_center_changed")
        if any(abs(x - y) > request.dimension_tolerance_m for x, y in zip(sub(box_a[1], box_a[0]), sub(box_b[1], box_b[0]))):
            types.append("bounds_dimensions_changed")
        if before_transform and after_transform and first_scale and second_scale:
            placement_delta = tuple(new * second_scale + offset - old * first_scale
                                    for old, new, offset in zip(before_transform, after_transform, translation))
            if hypot(*placement_delta) > request.position_tolerance_m:
                types.append("relocated")
            if request.rotation_tolerance_degrees is not None:
                rotation = rotation_difference(before_transform, after_transform)
                if rotation is not None and rotation > request.rotation_tolerance_degrees:
                    types.append("rotated")
        if signature_a and signature_b:
            if signature_a == signature_b:
                geometry_evidence = "matching_tessellation_signature"
            else:
                geometry_evidence = "different_tessellation_signature"
                if request.geometry_tolerance_m is not None and not {"relocated", "rotated"}.intersection(types):
                    geometry_change = measured_geometry_change(a.get("primitives_m"), b.get("primitives_m"), translation,
                                                               request.geometry_tolerance_m, check)
                    if geometry_change:
                        types.append("loaded_geometry_changed")
                        geometry_evidence = "measured_tessellation_difference"
                        if "bounds_dimensions_changed" in types:
                            types.append("resized")
    if (a.get("active_geometry_transform") != before_transform or b.get("active_geometry_transform") != after_transform) and (
            a.get("active_geometry_transform") != b.get("active_geometry_transform")):
        types.append("active_transform_changed")
    if not types:
        types.append("unchanged" if geometry_evidence == "matching_tessellation_signature" else "no_observed_change")
    displacement = placement_delta if placement_delta is not None else delta
    return {
        "types": types, "matching": "authoring_id", "previous": project_item(a), "current": project_item(b), "properties": properties,
        "bounds_center_delta_m": delta, "placement_delta_m": placement_delta,
        "displacement_m": hypot(*displacement) if displacement is not None else None, "rotation_degrees": rotation,
        "geometry_evidence": geometry_evidence, "geometry_change": geometry_change,
        "evidence_status": "approximate" if any(label.startswith("bounds_") for label in types) else
            "partial" if types == ["no_observed_change"] else "verified",
    }


def project_item(row):
    projection = {key: value for key, value in row.items() if key not in {"primitives_m", "path_id"}}
    projection["captured_path_id"] = row.get("path_id")
    return projection


def engineering_scope(manifest):
    evidence = manifest["evidence"]
    scope = evidence.get("scope", {})
    capture_meta = evidence["capture"]
    return (capture_meta.get("exhaustive") and capture_meta.get("unmapped_count") == 0
            and scope.get("kind") in {"sources", "federation"} and not scope.get("visible_only")
            and scope.get("location", "self_and_descendants") == "self_and_descendants")


def compare(state, request, run_async):
    request = request.model_copy(update={
        side: spec.model_copy(update={"live": pin_scope(state, spec.live)})
        for side in ("baseline", "current") if (spec := getattr(request, side)).live is not None
    })
    def work(check):
        before, old = read_revision(state, request.baseline, check)
        after, new = read_revision(state, request.current, check)
        left_sources, right_sources = model_sources(before), model_sources(after)
        matches, unmatched_a, unmatched_b = match_sources(before, after, request.source_pairs)
        left_capture, right_capture = before["evidence"]["capture"], after["evidence"]["capture"]
        left_by_source, right_by_source = defaultdict(list), defaultdict(list)
        for row in old:
            left_by_source[row["model_index"]].append(row)
        for row in new:
            right_by_source[row["model_index"]].append(row)
        left_bindings = {binding["key"]: binding for binding in before["evidence"].get("bindings", [])}
        right_bindings = {binding["key"]: binding for binding in after["evidence"].get("bindings", [])}
        comparable = {key for key in left_bindings if left_bindings[key] == right_bindings.get(key)}
        exhaustive = engineering_scope(before) and engineering_scope(after) and left_capture["granularity"] == right_capture["granularity"]
        source_evidence = []
        changes = []

        def add(row):
            row["change_id"] = str(len(changes) + 1)
            changes.append(row)

        def unmatched(rows, side, source, reason):
            for row in rows:
                check("Classifying unmatched model elements")
                add({"types": ["unmatched"], "matching": "unmatched", side: project_item(row), "source": source,
                     "reason": reason, "evidence_status": "unverified"})

        for ai, bi, translation, method in matches:
            source_a, source_b = left_sources[ai], right_sources[bi]
            placement_a, placement_b = source_a.get("placement"), source_b.get("placement")
            same_placement = placement_a is not None and placement_a == placement_b
            coordinates_a, coordinates_b = left_capture.get("coordinates", {}), right_capture.get("coordinates", {})
            linear_compatible = placement_a and placement_b and placement_a[3:] == placement_b[3:]
            first_scale = left_capture.get("metres_per_document_unit")
            second_scale = right_capture.get("metres_per_document_unit")
            provided_translation = translation is not None
            if translation is None and method == "source_guid" and linear_compatible and first_scale == second_scale and first_scale:
                translation = tuple(value * first_scale for value in sub(placement_a[:3], placement_b[:3]))
            spatial_ready = bool((same_placement or translation is not None and linear_compatible)
                                 and coordinates_a.get("up") is not None and coordinates_a.get("up") == coordinates_b.get("up")
                                 and coordinates_a.get("coordinate_system") == coordinates_b.get("coordinate_system"))
            source_evidence.append({"baseline": source_a, "current": source_b, "method": method,
                                    "placement_changed": placement_a != placement_b, "alignment_verified": spatial_ready,
                                    "current_to_baseline_translation_m": translation,
                                    "alignment_source": "caller_supplied" if provided_translation else "source_placement"})
            left_ids, right_ids = defaultdict(list), defaultdict(list)
            for row in left_by_source[ai]:
                left_ids[identity(row)].append(row)
            for row in right_by_source[bi]:
                right_ids[identity(row)].append(row)
            check("Matching source-scoped authoring IDs")
            source = source_b["name"]
            absence_verified = exhaustive and not left_ids[None] and not right_ids[None]
            for element_id in sorted((left_ids.keys() | right_ids.keys()) - {None}):
                check("Comparing matched model elements")
                previous, current = left_ids.get(element_id, []), right_ids.get(element_id, [])
                if len(previous) > 1 or len(current) > 1:
                    add({"types": ["ambiguous"], "matching": "ambiguous", "source": source,
                         "identity": element_id, "baseline_candidates": len(previous), "current_candidates": len(current),
                         "evidence_status": "unverified"})
                elif previous and current:
                    match = compare_row(previous[0], current[0], request, translation or (0, 0, 0),
                                        comparable, spatial_ready, first_scale, second_scale, check)
                    add({**match, "source": source, "identity": element_id})
                else:
                    side, row = ("previous", previous[0]) if previous else ("current", current[0])
                    label = ("removed" if previous else "added") if absence_verified else "unmatched"
                    add({"types": [label], side: project_item(row), "source": source, "identity": element_id, "matching": "unmatched",
                         "evidence_status": "verified" if absence_verified else "unverified"})
            unmatched(left_ids[None], "previous", source, "stable_authoring_id_unavailable")
            unmatched(right_ids[None], "current", source, "stable_authoring_id_unavailable")
        for index in unmatched_a:
            unmatched(left_by_source[index], "previous", left_sources[index]["name"], "source_correspondence_unverified")
        for index in unmatched_b:
            unmatched(right_by_source[index], "current", right_sources[index]["name"], "source_correspondence_unverified")
        counts = Counter(label for change in changes for label in change["types"])
        evidence = {"baseline": before, "current": after, "sources": source_evidence,
                    "unmatched_source_indices": {"baseline": unmatched_a, "current": unmatched_b},
                    "change_counts": dict(counts), "scope_exhaustive": exhaustive,
                    "compared_properties": sorted(comparable), "position_tolerance_m": request.position_tolerance_m,
                    "dimension_tolerance_m": request.dimension_tolerance_m,
                    "numeric_property_tolerance": request.numeric_property_tolerance,
                    "rotation_tolerance_degrees": request.rotation_tolerance_degrees,
                    "geometry_tolerance_m": request.geometry_tolerance_m,
                    "limitations": ["Bounds changes alone cannot establish element movement or source geometry changes."]}
        check("Publishing model comparison")
        return STORE.create("model_comparison", evidence, changes, status="partial")

    return JOBS.submit("model_compare_revisions", work) if run_async else work(lambda note: None)


def query_changes(state, result_id, filters, change_id, limit, cursor, publish_result_ref=False):
    selected = (filters or ChangeFilters()).model_dump(mode="json")
    selected["change_id"] = change_id

    def matches(row):
        if change_id is not None:
            return row["change_id"] == change_id
        if selected["types"] and not set(selected["types"]).intersection(row["types"]):
            return False
        for key in ("source", "matching"):
            if selected[key] is not None and selected[key] != row.get(key):
                return False
        if selected["modified_property"] and selected["modified_property"] not in row.get("properties", {}):
            return False
        distance = row.get("displacement_m")
        if selected["min_displacement_m"] is not None and (distance is None or distance < selected["min_displacement_m"]):
            return False
        item = row.get("current") or row.get("previous") or {}
        for key in ("category", "discipline", "level"):
            if selected[key] is not None and selected[key] != cell_value(item.get("properties", {}).get(key, {})):
                return False
        region = selected["region"]
        if region:
            box = bounds(item.get("bounds", {}))
            if box is None or any(max(a, c) > min(b, d) for a, b, c, d in zip(*box, *region)):
                return False
        return True

    if change_id and (cursor or filters):
        return invalid("Use a change ID by itself for detail.")
    if selected["region"] and any(a > b for a, b in zip(*selected["region"])):
        return invalid("The region minimum must not exceed its maximum.")
    response = STORE.page(result_id, "model_comparison", limit, cursor, selected, matches)
    if "error" not in response:
        current = response["evidence"]["current"]["evidence"]["capture"]
        attach_live_references(state, response, "current", current)
        attach_live_references(state, response, "previous", response["evidence"]["baseline"]["evidence"]["capture"])
        if publish_result_ref:
            paths = ((row.get("current") or {}).get("captured_path_id") for row in STORE.rows(result_id) if matches(row))
            response["live_membership"] = publish_references(state, current, paths)
    return response


def attach_live_references(state, response, side, capture_meta):
    from .bridge import BridgeError
    target_id = capture_meta.get("target_id")
    if not target_id:
        return
    try:
        session = state.bridge.resolve_target(target_id)
        capabilities = state.bridge.capabilities(refresh=True, session=session)
        if (session.document_fingerprint != capture_meta["document_fingerprint"]
                or capabilities.get("model_search_selection", {}).get("model_revision") != capture_meta["model_revision"]):
            return
    except BridgeError:
        return
    for row in response["rows"]:
        item = row.get(side) or {}
        path = item.get("captured_path_id") or item.get("path_id")
        if path is not None:
            row[f"{side}_live_reference"] = {"path_id": path, "target_id": target_id,
                "document_fingerprint": capture_meta["document_fingerprint"], "model_revision": capture_meta["model_revision"]}


def publish_references(state, capture, paths):
    from .bridge import BridgeError
    membership = sorted(set(path for path in paths if path))
    if not capture.get("exhaustive") or capture.get("unmapped_count") or not capture.get("target_id") or not membership:
        return {"status": "unavailable", "reason": "complete_live_membership_unavailable"}
    try:
        session = state.bridge.resolve_target(capture["target_id"])
        capability = state.bridge.capabilities(session=session).get("model_search_selection", {})
        if len(membership) > capability.get("max_result_paths", 0):
            return {"status": "unavailable", "reason": "live_membership_exceeds_host_budget"}
        result = state.bridge.publish_engineering_items(session, capture, membership)
        if result.get("result_ref"):
            return {"result_ref": result["result_ref"], "target_id": session.target_id, "path_count": len(membership),
                    "model_revision": capture["model_revision"], "basis": "matched_current_evidence_rows"}
        return {"status": "unavailable", "reason": result.get("error", "publish_failed")}
    except BridgeError as error:
        return {"status": "unavailable", "reason": error.code or "live_target_unavailable"}
