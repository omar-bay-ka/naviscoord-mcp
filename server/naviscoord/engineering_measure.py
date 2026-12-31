"""Point mathematics and spatial evidence for engineering measurements."""

from __future__ import annotations

from itertools import combinations, product
from math import atan2, degrees, fsum, hypot, isfinite
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from .engineering_results import JOBS, STORE, invalid
from .engineering_mesh import (
    cross, difference as sub, dot, mesh_distance, mesh_metrics, projected_pair_distance, registered_geometry,
)
from .interrogation_tools import BoundsOptions, Column, PropertyOptions, Scope
from .model_tools import Granularity, PropertyBinding
from .section_tools import Contract, Name
from .state import StateError

Vector = tuple[FiniteFloat, FiniteFloat, FiniteFloat]
LengthUnit = Literal["m", "mm", "cm", "km", "ft", "in", "yd"]
SCALE = {"m": 1, "mm": 0.001, "cm": 0.01, "km": 1000, "ft": 0.3048, "in": 0.0254, "yd": 0.9144}


class CoordinateFrame(Contract):
    kind: Literal["explicit", "federation"]
    name: Name | None = None
    up: Vector | None = None


class NativeEndpoint(Contract):
    kind: Literal["native_first", "native_end"]


class PropertyEndpoint(Contract):
    kind: Literal["property"]
    path_id: Name
    binding: PropertyBinding
    property_length_unit: LengthUnit
    expected_model_revision: Name


PointReference = Vector | NativeEndpoint | PropertyEndpoint
PointOperation = Literal["distance", "distances", "differences", "route_length", "angle", "slope", "polygon"]


def unit(vector):
    length = hypot(*vector)
    if not isfinite(length) or length == 0:
        raise StateError("A direction vector must be finite and nonzero.")
    return tuple(value / length for value in vector)


def horizontal(delta, up):
    return hypot(*cross(delta, up))


def differences(a, b, up):
    delta = sub(b, a)
    elevation = dot(delta, up) if up is not None else None
    return {
        "witness_a_m": a, "witness_b_m": b, "delta_xyz_m": delta, "distance_m": hypot(*delta),
        "horizontal_m": horizontal(delta, up) if up is not None else None,
        "vertical_m": abs(elevation) if elevation is not None else None,
        "elevation_difference_m": elevation,
    }


def polygon(points, tolerance):
    if points[0] == points[-1]:
        points = points[:-1]
    if len(points) < 3:
        raise StateError("A polygon requires three distinct vertices.")
    vectors = [sub(point, points[0]) for point in points]
    extent = max(hypot(*vector) for vector in vectors)
    epsilon = max(tolerance, extent * 1e-12)
    edges = list(zip(points, points[1:] + points[:1]))
    if any(hypot(*sub(a, b)) <= epsilon for a, b in edges):
        raise StateError("The polygon has repeated vertices or degenerate edges.")
    axis = unit(max(vectors, key=lambda vector: hypot(*vector)))
    normals = [cross(axis, vector) for vector in vectors]
    normal = max(normals, key=lambda vector: hypot(*vector))
    if hypot(*normal) <= epsilon:
        raise StateError("The polygon has no measurable plane.")
    normal = unit(normal)
    if any(abs(dot(vector, normal)) > epsilon for vector in vectors):
        raise StateError("The polygon is nonplanar at the supplied tolerance.")
    perpendicular = cross(normal, axis)
    planar = [(dot(vector, axis), dot(vector, perpendicular)) for vector in vectors]
    segments = list(zip(planar, planar[1:] + planar[:1]))

    def intersects(a, b, c, d):
        def side(p, q, r):
            signed = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
            threshold = epsilon * hypot(q[0] - p[0], q[1] - p[1])
            return 1 if signed > threshold else -1 if signed < -threshold else 0

        if any(max(min(a[i], b[i]), min(c[i], d[i])) > min(max(a[i], b[i]), max(c[i], d[i])) + epsilon
               for i in range(2)):
            return False
        return side(a, b, c) * side(a, b, d) <= 0 and side(c, d, a) * side(c, d, b) <= 0

    for i, j in combinations(range(len(segments)), 2):
        if j == i + 1 or (i == 0 and j == len(segments) - 1):
            continue
        if intersects(*segments[i], *segments[j]):
            raise StateError("The polygon has intersecting or touching nonadjacent edges.")
    area = abs(fsum(a[0] * b[1] - a[1] * b[0] for a, b in segments)) / 2
    if area <= epsilon * extent:
        raise StateError("The polygon area is degenerate at the supplied tolerance.")
    return {"perimeter_m": fsum(hypot(*sub(a, b)) for a, b in edges), "area_m2": area, "normal": normal}


def measure_points(state, operation: PointOperation, points: list[PointReference], frame: CoordinateFrame,
                   length_unit: LengthUnit, planarity_tolerance_m: float, expected_document_fingerprint: str):
    fixed_count = {"distance": 2, "differences": 2, "angle": 4, "slope": 2}.get(operation)
    if fixed_count is not None and len(points) != fixed_count or operation == "polygon" and len(points) < 3:
        return invalid("Supply the number of points required by the operation. Angle uses two ordered endpoint pairs.")
    if operation == "polygon" and len(points) > 1000:
        return invalid("A planar polygon may have at most 1000 vertices.")
    if sum(isinstance(point, PropertyEndpoint) for point in points) > 16:
        return invalid("Use at most sixteen live property endpoints in one measurement.")
    if frame.kind == "explicit" and (not frame.name or any(isinstance(point, (NativeEndpoint, PropertyEndpoint)) for point in points)):
        return invalid("Explicit frames need a name and numerical points. Live endpoints use a federation frame.")
    if frame.kind == "federation" and (frame.name is not None or frame.up is not None):
        return invalid("The federation frame name and up axis come from the document.")
    evidence = {"method": "point_math", "input_length_unit": length_unit, "length_unit": "m", "angle_unit": "deg"}
    resolved = {}
    property_points = {}
    if frame.kind == "federation":
        session = state.bridge.resolve(for_mutation=True)
        fingerprint = expected_document_fingerprint or session.document_fingerprint
        if not fingerprint:
            return invalid("A federation measurement requires a document fingerprint.")
        endpoints = list(dict.fromkeys(p.kind for p in points if isinstance(p, NativeEndpoint)))
        resolved = state.bridge.engineering_points(session, fingerprint, endpoints)
        if "error" in resolved:
            return resolved
        evidence.update(resolved["provenance"], target_id=session.target_id)
        up = resolved.get("up")
        for index, point in enumerate(points):
            if not isinstance(point, PropertyEndpoint):
                continue
            if point.expected_model_revision != evidence["model_revision"]:
                return invalid("A point property reference belongs to another model revision.")
            if point.binding.source_unit is not None:
                return invalid("Declare the point unit in property_length_unit. The property must contain federation coordinates.")
            operand = LiveScope(scope=Scope(kind="paths", path_ids=[point.path_id]), granularity="node",
                                expected_document_fingerprint=fingerprint, expected_model_revision=point.expected_model_revision)
            meta, found = live_pages(state, operand, "table", lambda note: None,
                                    columns=[Column(key="point", binding=point.binding)], session=session)
            if not meta["exhaustive"] or len(found) != 1 or found[0].get("path_id") != point.path_id:
                return invalid("The point property's model scope could not be resolved.")
            cell = found[0]["cells"][0]
            raw = cell.get("raw_value")
            if (cell.get("status") != "available" or cell.get("value_type") != "point3d" or not isinstance(raw, list)
                    or len(raw) != 3 or any(type(value) not in {int, float} or not isfinite(value) for value in raw)):
                return invalid("The property must resolve to one typed and finite 3D point.")
            property_points[index] = tuple(value * SCALE[point.property_length_unit] for value in raw)
        if property_points:
            evidence["property_points"] = [point.model_dump(mode="json") for point in points if isinstance(point, PropertyEndpoint)]
            evidence["property_frame_source"] = "caller_verified_federation_coordinates"
    else:
        evidence["frame"] = frame.name
        evidence["frame_source"] = "caller_defined"
        up = frame.up
    up = unit(up) if up is not None else None
    evidence["up"] = up
    if operation in {"differences", "slope"} and up is None:
        return invalid("This operation requires a declared or verified up axis.")
    positions = [
        property_points[index] if index in property_points else tuple(resolved["endpoints"][point.kind]) if isinstance(point, NativeEndpoint)
        else tuple(value * SCALE[length_unit] for value in point)
        for index, point in enumerate(points)
    ]
    if operation in {"distance", "distances", "differences"}:
        rows = [differences(positions[0], point, up) for point in positions[1:]]
    elif operation == "route_length":
        segments = [differences(a, b, up) for a, b in zip(positions, positions[1:])]
        if any(segment["distance_m"] == 0 for segment in segments):
            return invalid("The route contains consecutive coincident points.")
        rows = [{"length_m": fsum(segment["distance_m"] for segment in segments), "segment_count": len(segments)}, *segments]
    elif operation == "angle":
        direction_a = unit(sub(positions[1], positions[0]))
        direction_b = unit(sub(positions[3], positions[2]))
        rows = [{"angle_degrees": degrees(atan2(hypot(*cross(direction_a, direction_b)), dot(direction_a, direction_b)))}]
    elif operation == "slope":
        result = differences(*positions, up)
        if result["distance_m"] == 0:
            return invalid("The slope requires distinct endpoints.")
        rise, run = result["elevation_difference_m"], result["horizontal_m"]
        result.update(slope=rise / run if run > result["distance_m"] * 1e-12 else None,
                      inclination_degrees=degrees(atan2(rise, run)))
        rows = [result]
    else:
        evidence["planarity_tolerance_m"] = planarity_tolerance_m
        rows = [polygon(positions, planarity_tolerance_m)]
    for row in rows:
        row["evidence_status"] = "verified"
    return {**STORE.create("measurement", {**evidence, "operation": operation}, rows), "rows": rows[:20]}


class LiveScope(Contract):
    scope: Scope
    granularity: Granularity = "engineering_object"
    expected_document_fingerprint: str = ""
    expected_model_revision: str | None = None
    target_id: Name | None = None


class Axis(Contract):
    name: Name
    direction: Vector


Metric = Literal["dimensions", "surface_area", "volume", "perimeter", "line_length"]


class GeometryRequest(LiveScope):
    metrics: Annotated[list[Metric], Field(min_length=1, max_length=5)] = Field(default_factory=lambda: ["dimensions"])
    axes: Annotated[list[Axis], Field(max_length=3)] = Field(default_factory=list)
    nominal: Annotated[list[Column], Field(max_length=16)] = Field(default_factory=list)
    grouping: Literal["individual", "combined"] = "individual"
    include_mesh: bool = False


class InventoryOptions(PropertyOptions):
    include_primitives: bool = False


def pin_scope(state, operand: LiveScope):
    if operand.scope.kind == "paths" and not (operand.expected_document_fingerprint and operand.expected_model_revision):
        raise StateError("Live paths require their captured fingerprint and model revision.")
    session = state.bridge.resolve_target(operand.target_id) if operand.target_id else state.bridge.resolve(for_mutation=True)
    fingerprint = operand.expected_document_fingerprint or session.document_fingerprint
    if not fingerprint:
        raise StateError("Open the intended model before starting live engineering analysis.")
    return operand.model_copy(update={"target_id": session.target_id, "expected_document_fingerprint": fingerprint})


def live_pages(state, operand: LiveScope, operation: str, check, *, columns=None, options=None, session=None):
    bridge = state.bridge
    if session is None:
        session = bridge.resolve_target(operand.target_id) if operand.target_id else bridge.resolve(
            for_mutation=operand.scope.kind in {"paths", "result"}
        )
    fingerprint = operand.expected_document_fingerprint or session.document_fingerprint
    if operand.scope.kind == "paths" and not (operand.expected_document_fingerprint and operand.expected_model_revision):
        raise StateError("Live paths require their captured fingerprint and model revision.")
    body = {
        "operation": operation, "scope": operand.scope.model_dump(mode="json", exclude_none=True),
        "granularity": operand.granularity, "limit": 200,
    }
    if fingerprint:
        body["expected_document_fingerprint"] = fingerprint
    if operand.expected_model_revision:
        body["expected_model_revision"] = operand.expected_model_revision
    if columns:
        body["columns"] = [column.model_dump(mode="json", exclude_none=True) for column in columns]
    if options is not None:
        body["options"] = options.model_dump(mode="json", exclude_none=True)
    bridge.require("model/interrogate", session=session)
    if operation == "engineering_inventory" and operation not in bridge.capabilities(session=session).get(
        "model_interrogation", {}
    ).get("operations", []):
        raise StateError("Update the NavisCoord add-in to capture engineering inventory.")
    check("Capturing " + operation)
    job = bridge.submit_job("model/interrogate", body, target_id=session.target_id, session=session)
    if "error" in job:
        raise StateError(job.get("detail", str(job["error"])))
    page = wait_capture(bridge, session, job["job_id"], check)
    rows = list(page["rows"])
    cursor = page.get("next_cursor")
    while cursor:
        check("Reading captured " + operation)
        follow = bridge.call("model/interrogate", {"operation": operation, "cursor": cursor, "limit": 200},
                             session=session, mutating=False)
        if "error" in follow:
            raise StateError(follow.get("detail", str(follow["error"])))
        if follow.get("model_revision") != page.get("model_revision"):
            raise StateError("The model revision changed during capture.")
        rows.extend(follow["rows"])
        cursor = follow.get("next_cursor")
    metadata = {key: value for key, value in page.items() if key not in {"rows", "next_cursor", "returned_count"}}
    metadata["target_id"] = session.target_id
    return metadata, rows


def wait_capture(bridge, session, job_id, check):
    from time import sleep
    from .engineering_results import Cancelled

    while True:
        try:
            check("Waiting for model capture")
        except Cancelled:
            bridge.call("job/cancel", {"job_id": job_id}, session=session, mutating=False)
            raise
        job = bridge.call("job/status", {"job_id": job_id}, session=session, mutating=False)
        if job.get("state") in {"completed", "partial"}:
            result = job.get("result") or {}
            if "rows" in result:
                return result
            raise StateError(result.get("detail", "The capture returned no evidence."))
        if "error" in job or job.get("state") in {"failed", "cancelled"}:
            result = job.get("result") or job
            raise StateError(result.get("detail", "The native capture did not complete."))
        sleep(0.25)


def same_revision(a, b):
    return all(a.get(key) == b.get(key) for key in ("target_id", "document_fingerprint", "model_revision"))


def shared_dependencies_unchanged(a, b):
    return all(a.get(key) is None or b.get(key) is None or a[key] == b[key]
               for key in ("selection_revision", "sets_revision"))


def bounds_capture(state, scope, check):
    return live_pages(state, scope, "bounds", check, options=BoundsOptions(mode="individual", include_hidden=True))


def mesh_capture(state, scope, check, columns=None):
    provenance, rows = live_pages(state, scope, "engineering_inventory", check, columns=columns,
                                  options=InventoryOptions(include_internal=True, include_primitives=True))
    return provenance, [{**row.get("bounds", {}), "path_id": row["path_id"], "geometry": row.get("geometry"),
                         "properties": row["properties"]} for row in rows]


def bounds(row):
    if row.get("status") != "available":
        return None
    return tuple(row["min"]), tuple(row["max"])


def extent(box, direction):
    vector = unit(direction)
    values = [dot(corner, vector) for corner in product(*zip(*box))]
    return min(values), max(values)


def geometry(state, request: GeometryRequest, run_async: bool):
    request = pin_scope(state, request)
    def work(check):
        if request.include_mesh:
            provenance, rows = mesh_capture(state, request, check, request.nominal)
        else:
            provenance, rows = bounds_capture(state, request, check)
        known = [box for row in rows if (box := bounds(row)) is not None]
        nominal = {}
        if request.include_mesh:
            nominal = {row["path_id"]: row.get("properties") for row in rows} if request.nominal else {}
        elif request.nominal:
            property_meta, properties = live_pages(state, request, "table", check, columns=request.nominal)
            if (not same_revision(provenance, property_meta) or not shared_dependencies_unchanged(provenance, property_meta)
                    or {row["path_id"] for row in rows} != {row["path_id"] for row in properties}):
                raise StateError("The nominal property scope changed during measurement.")
            nominal = {row["path_id"]: row["cells"] for row in properties}
        if request.grouping == "combined":
            low = tuple(map(min, zip(*(box[0] for box in known)))) if known else None
            high = tuple(map(max, zip(*(box[1] for box in known)))) if known else None
            rows = [{"status": "available", "min": low, "max": high,
                     "elevation_range_m": extent((low, high), provenance["coordinates"]["up"])
                     if provenance.get("coordinates", {}).get("up") else None} if known else {"status": "empty"}]
        evidence_rows = []
        for row in rows:
            check("Analyzing item dimensions")
            box = bounds(row)
            output = {"path_id": row.get("path_id"), "metrics": {}}
            if "dimensions" in request.metrics:
                data = {"method": "bounding_box", "evidence_status": "approximate" if box else "unverified"}
                if box:
                    data.update(min_m=box[0], max_m=box[1], extents_m=sub(box[1], box[0]),
                                elevation_range_m=row.get("elevation_range_m"),
                                axis_extents_m={axis.name: extent(box, axis.direction) for axis in request.axes})
                output["metrics"]["dimensions"] = data
            for metric in set(request.metrics) - {"dimensions"}:
                output["metrics"][metric] = {"evidence_status": "unsupported", "reason": "Primitive geometry was not captured."}
            if request.include_mesh and request.grouping == "individual":
                primitives, reason = registered_geometry(row)
                if primitives:
                    output["mesh_metrics"] = mesh_metrics(primitives, request.metrics,
                                                          [(axis.name, unit(axis.direction)) for axis in request.axes], check)
                else:
                    output["mesh_coverage_reason"] = reason
            if nominal:
                output["nominal_properties"] = nominal.get(row.get("path_id"))
            evidence_rows.append(output)
        status = "partial" if not provenance["exhaustive"] or len(known) != provenance["inspected_count"] else "approximate"
        non_bounds = set(request.metrics) - {"dimensions"}
        if non_bounds:
            available = sum(row.get("mesh_metrics", {}).get(metric, {}).get("status") == "available"
                            for row in evidence_rows for metric in non_bounds)
            if available < len(evidence_rows) * len(non_bounds):
                status = "partial" if available or "dimensions" in request.metrics else "unsupported"
        return {**STORE.create("measurement", {
            "method": "item_geometry", "capture": provenance, "metrics": request.metrics, "length_unit": "m",
            "grouping": request.grouping, "nominal_bindings": [column.model_dump(mode="json") for column in request.nominal],
        }, evidence_rows, status=status), "rows": evidence_rows[:20]}

    return JOBS.submit("measure_geometry", work) if run_async else work(lambda note: None)


DistanceMetric = Literal["surface", "horizontal", "vertical", "directional", "centerline"]


class DistanceRequest(Contract):
    first: LiveScope | None = None
    point_m: Vector | None = None
    second: LiveScope
    metric: DistanceMetric = "surface"
    direction: Vector | None = None
    tolerance_m: Annotated[FiniteFloat, Field(ge=0)] = 0
    include_mesh: bool = False
    centerline_a_m: Annotated[list[Vector], Field(min_length=2, max_length=200)] | None = None
    centerline_b_m: Annotated[list[Vector], Field(min_length=2, max_length=200)] | None = None


class ClearanceRequest(Contract):
    first: LiveScope
    second: LiveScope
    minimum: Annotated[FiniteFloat, Field(ge=0)]
    unit: LengthUnit
    metric: DistanceMetric = "surface"
    direction: Vector | None = None
    tolerance_m: Annotated[FiniteFloat, Field(ge=0)] = 0
    nearest: Annotated[int, Field(ge=1, le=50)] = 10
    include_mesh: bool = False
    native_test_guid: Annotated[str, Field(pattern=r"^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$")] | None = None


def bounding_gap(a, b, metric, direction, up):
    if metric == "surface":
        return hypot(*(max(0, second_low - first_high, first_low - second_high)
                       for first_low, first_high, second_low, second_high in zip(*a, *b)))
    if metric == "centerline":
        return None
    if metric == "vertical":
        if up is None:
            return None
        lo_a, hi_a = extent(a, up)
        lo_b, hi_b = extent(b, up)
        return max(0, lo_b - hi_a, lo_a - hi_b)
    if metric == "directional":
        if direction is None:
            return None
        _, hi_a = extent(a, direction)
        lo_b, _ = extent(b, direction)
        return max(0, lo_b - hi_a)
    if up is None:
        return None
    # Projection onto two perpendicular horizontal axes encloses both projected boxes.
    coordinate_axis = min(range(3), key=lambda i: abs(up[i]))
    seed = tuple(1 if i == coordinate_axis else 0 for i in range(3))
    axis_x = unit(cross(up, seed))
    axis_y = unit(cross(up, axis_x))
    intervals = [(*extent(a, axis), *extent(b, axis)) for axis in (axis_x, axis_y)]
    return hypot(*(max(0, lo_b - hi_a, lo_a - hi_b) for lo_a, hi_a, lo_b, hi_b in intervals))


def distances(state, request, run_async):
    clearance = isinstance(request, ClearanceRequest)
    if not clearance and ((request.first is None) == (request.point_m is None)):
        return invalid("Supply exactly one first model scope or explicit federation point in metres.")
    if (request.metric == "directional") != (request.direction is not None):
        return invalid("A direction is required for a directional measurement only.")
    if not clearance:
        if request.metric == "centerline" and not (request.centerline_a_m and request.centerline_b_m and request.first):
            return invalid("Centerline distance requires two explicitly defined federation polylines and their item scopes.")
        if request.metric != "centerline" and (request.centerline_a_m or request.centerline_b_m):
            return invalid("Polylines apply only to centerline distance.")
    if clearance and request.native_test_guid is not None and request.metric != "surface":
        return invalid("Native Clearance test evidence applies to surface separation only.")
    direction = unit(request.direction) if request.direction else None
    second = pin_scope(state, request.second)
    first = request.first
    if first is not None:
        first = pin_scope(state, first.model_copy(update={"target_id": first.target_id or second.target_id}))
    request = request.model_copy(update={"first": first, "second": second})

    def work(check):
        capture = mesh_capture if request.include_mesh and request.metric != "centerline" else bounds_capture
        right_meta, right = capture(state, request.second, check)
        if request.first is not None:
            left_meta, left = capture(state, request.first, check)
            if not same_revision(left_meta, right_meta) or not shared_dependencies_unchanged(left_meta, right_meta):
                return {"error": "incompatible_frames", "detail": "Both operands must belong to the same live federation revision."}
        else:
            left_meta = right_meta
            left = [{"status": "available", "min": request.point_m, "max": request.point_m}]
        complete = left_meta["exhaustive"] and right_meta["exhaustive"] and not left_meta["unmapped_count"] and not right_meta["unmapped_count"]
        context = right_meta.get("coordinates", {})
        up = unit(context["up"]) if context.get("up") is not None else None
        minimum = request.minimum * SCALE[request.unit] if clearance else None
        if request.metric == "centerline" and not clearance:
            if not complete or len(left) != 1 or len(right) != 1:
                return invalid("Each centerline must reference one fully resolved model item.")
            return centerline_distance(request, left[0], right[0], right_meta, check)
        native_evidence = None
        native_hits = {}
        if clearance and request.native_test_guid is not None:
            native_evidence, native_hits = native_clearances(state, request, left, right, right_meta, minimum, check)
        if len(left) * len(right) > 250_000:
            return {"error": "pair_budget", "detail": "Reduce these scopes to at most 250,000 candidate pairs."}
        rows = []
        seen = set()
        first_mesh = {row.get("path_id"): registered_geometry(row)[0] for row in left} if request.include_mesh else {}
        second_mesh = {row.get("path_id"): registered_geometry(row)[0] for row in right} if request.include_mesh else {}
        if request.include_mesh and request.first is None:
            first_mesh[None] = [(request.point_m,)]
        remaining_work = 2_000_000 if request.metric == "surface" else 30_000
        for a, b in product(left, right):
            if not len(rows) % 128:
                check("Screening engineering clearance pairs")
            path_a, path_b = a.get("path_id"), b.get("path_id")
            if path_a is not None and path_a == path_b:
                continue
            key = (path_a, path_b)
            if key in seen:
                continue
            seen.add(key)
            first, second = bounds(a), bounds(b)
            lower = bounding_gap(first, second, request.metric, direction, up) if first and second else None
            overlaps = path_a and path_b and (path_a.startswith(path_b + "/") or path_b.startswith(path_a + "/"))
            quality = "approximate" if lower is not None and not overlaps else "unverified"
            row = {"first_path_id": path_a, "second_path_id": path_b, "distance_m": None,
                   "bounding_box_lower_bound_m": lower, "evidence_status": quality, "method": "bounding_box_screening"}
            if clearance:
                verdict = "unverified"
                if quality == "approximate":
                    verdict = "confirmed_pass" if lower >= minimum + request.tolerance_m and lower > 0 else "approximate_candidate"
                row.update(clearance_status=verdict, deficit_m=None)
            a_mesh, b_mesh = first_mesh.get(path_a), second_mesh.get(path_b)
            if a_mesh and b_mesh and not overlaps:
                cost = len(a_mesh) * len(b_mesh)
                if cost <= remaining_work:
                    remaining_work -= cost
                    if request.metric == "surface":
                        distance, witness_a, witness_b = mesh_distance(a_mesh, b_mesh, check)
                    else:
                        axis = direction if request.metric == "directional" else up
                        distance, witness_a, witness_b = projected_pair_distance(a_mesh, b_mesh, request.metric, axis, check)
                    if isfinite(distance):
                        row.update(distance_m=distance, witness_a_m=witness_a, witness_b_m=witness_b,
                                   method="loaded_mesh_" + request.metric, evidence_status="approximate",
                                   contact_candidate=request.metric == "surface" and distance <= request.tolerance_m)
                        if minimum is not None:
                            row["mesh_deficit_m"] = max(0, minimum - distance)
                else:
                    row["reason"] = "primitive_pair_budget"
            if hit := native_hits.get((path_a, path_b)):
                row["native_evidence"] = hit
                if hit["distance_m"] < minimum - request.tolerance_m:
                    row.update(clearance_status="confirmed_violation", deficit_m=minimum - hit["distance_m"])
            if overlaps:
                row["reason"] = "overlapping_model_hierarchy"
            rows.append(row)
        rows.sort(key=lambda row: (row["distance_m"] is None,
                                   row["distance_m"] if row["distance_m"] is not None else row["bounding_box_lower_bound_m"] is None,
                                   row["bounding_box_lower_bound_m"] or 0,
                                   row["first_path_id"] or "", row["second_path_id"] or ""))
        counts = {}
        if clearance:
            for row in rows:
                status = row["clearance_status"]
                counts[status] = counts.get(status, 0) + 1
        check("Publishing spatial evidence")
        evidence = {"method": "bounding_box_screening", "capture_a": left_meta, "capture_b": right_meta,
                    "scope_exhaustive": complete, "metric": request.metric, "direction": direction,
                    "required_minimum_m": minimum, "tolerance_m": request.tolerance_m, "clearance_counts": counts,
                    "native_clearance_evidence": native_evidence,
                    "limitations": ["Primitive distances describe loaded tessellation. Other candidates are ordered by lower bound.",
                                    "A surface contact candidate does not establish solid overlap."]}
        kind = "clearance" if clearance else "measurement"
        take = request.nearest if clearance else 20
        return {**STORE.create(kind, evidence, rows, status="partial" if not complete else "approximate"),
                "nearest_candidates": rows[:take]}

    return JOBS.submit("measure_clearances" if clearance else "measure_item_distance", work) if run_async else work(lambda note: None)


def centerline_distance(request, first, second, provenance, check):
    lines = (request.centerline_a_m, request.centerline_b_m)
    for item, line in zip((first, second), lines):
        box = bounds(item)
        if box is None or any(any(value < low - request.tolerance_m or value > high + request.tolerance_m
                                  for value, low, high in zip(point, *box)) for point in line):
            return invalid("Each supplied centerline must lie within the bounds of its referenced element.")
        if any(a == b for a, b in zip(line, line[1:])):
            return invalid("A centerline needs distinct consecutive vertices.")
    a, b = (list(zip(line, line[1:])) for line in lines)
    distance, witness_a, witness_b = mesh_distance(a, b, check)
    row = {"method": "caller_supplied_centerline", "distance_m": distance, "witness_a_m": witness_a,
           "witness_b_m": witness_b, "evidence_status": "verified", "first_path_id": first["path_id"],
           "second_path_id": second["path_id"]}
    evidence = {"method": "caller_supplied_centerline", "capture_b": provenance, "tolerance_m": request.tolerance_m,
                "limitations": ["Polyline association is caller supplied. The distance is between those polylines."]}
    return {**STORE.create("measurement", evidence, [row]), "rows": [row]}


def native_clearances(state, request, left, right, provenance, minimum, check):
    from .engineering_clash import capture
    session = state.bridge.resolve_target(provenance["target_id"])
    test_data = capture(state, "tests", request.native_test_guid, session=session, check=check)
    test = next(iter(test_data["rows"]), None)
    if not test or not same_revision(test_data, provenance):
        return {"status": "unverified", "reason": "native_test_or_revision_unavailable"}, {}
    a, b = test["selection_a"], test["selection_b"]
    left_paths, right_paths = {row["path_id"] for row in left}, {row["path_id"] for row in right}
    complete = lambda side, paths: (not side["saved_sources"] and set(side["explicit_paths"]) == paths
                                    and len(paths) == side["explicit_count"] and side["primitive_types"] == "Triangles")
    if (test["type"] != "Clearance" or abs(test["tolerance_m"] - minimum) > max(1e-9, minimum * 1e-9)
            or test["freshness"] != "host_reports_complete" or not complete(a, left_paths) or not complete(b, right_paths)
            or any(rule["enabled"] for rule in test["rules"])):
        return {"status": "unverified", "reason": "native_test_definition_does_not_match", "test": test}, {}
    captured = capture(state, "results", request.native_test_guid, session=session, check=check)
    if captured["analysis_revision"] != test_data["analysis_revision"]:
        return {"status": "unverified", "reason": "native_test_changed_during_capture"}, {}
    hits = {}
    for row in captured["rows"]:
        if row["kind"] != "result" or row["status"] == "Resolved" or row["distance_m"] is None:
            continue
        for first, second in (("a", "b"), ("b", "a")):
            left_item, right_item = row.get(first) or {}, row.get(second) or {}
            for path in (left_item.get("path_id"), left_item.get("parent_path_id")):
                for other in (right_item.get("path_id"), right_item.get("parent_path_id")):
                    if path in left_paths and other in right_paths:
                        previous = hits.get((path, other))
                        if previous is None or row["distance_m"] < previous["distance_m"]:
                            hits[(path, other)] = {"guid": row["guid"], "distance_m": row["distance_m"],
                                                   "method": "native_clash_clearance", "point_m": row.get("point")}
    return {"status": "matched_configuration", "test": test, "exhaustive": captured["exhaustive"],
            "analysis_revision": test_data["analysis_revision"], "absence_proves_pass": False}, hits


def write_inspection(destination, response, measurement):
    from base64 import b64decode
    from io import BytesIO

    from PIL import Image, ImageDraw

    png = b64decode(response["base64"], validate=True)
    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) != response["bytes"]:
        raise StateError("The bridge returned an invalid inspection image.")
    with Image.open(BytesIO(png)) as source:
        image = source.convert("RGB")
    start, end = (tuple(point) for point in response["projected_points"])
    if any(not (0 <= x < image.width and 0 <= y < image.height) for x, y in (start, end)):
        raise StateError("A witness does not project within the rendered image.")
    draw = ImageDraw.Draw(image)
    draw.line([start, end], fill="black", width=7)
    draw.line([start, end], fill="#ffe700", width=3)
    for x, y in (start, end):
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill="#ffe700", outline="black", width=2)
    label = f'{measurement["distance_m"]:.5g} m'
    if measurement.get("evidence_status") != "verified":
        label = "Approx. " + label
    _, _, label_width, label_height = draw.textbbox((0, 0), label)
    x = min(max(2, (start[0] + end[0]) / 2), max(2, image.width - label_width - 10))
    y = min(max(2, (start[1] + end[1]) / 2 - 20), max(2, image.height - label_height - 12))
    draw.rectangle((x, y, x + label_width + 8, y + label_height + 8), fill="black")
    draw.text((x + 4, y + 2), label, fill="#ffe700")
    with destination.staged_write() as staging:
        image.save(staging, format="PNG")
    return destination.to_json()


def apply_inspection_plan(bridge, session, route, request, fingerprint):
    from uuid import uuid4

    guards = {"expected_document_fingerprint": fingerprint, "target_id": session.target_id}
    preview = bridge.call(route, {**request, **guards, "dry_run": True}, mutating=True, session=session)
    if preview.get("status") != "planned" or not preview.get("plan_id"):
        return preview
    apply = {**guards, "dry_run": False, "plan_id": preview["plan_id"], "idempotency_key": uuid4().hex}
    if route == "selection/change":
        apply["expected_selection_state"] = preview["selection_state"]
    if route.startswith("visibility/"):
        apply = {**request, **apply}
    return bridge.call(route, apply, mutating=True, session=session)
