"""Affine coordinate conversion and control-point alignment."""

from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from .project_management import Matrix, Scope, Vector, inventory
from .section_tools import Contract, Name
from .state import StateError

IDENTITY = ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.))
Positive = Annotated[FiniteFloat, Field(gt=0)]


class Frame(Contract):
    kind: Literal["federation_world", "source_model", "registered"]
    model_guid: Name | None = None
    frame_id: Name | None = None
    affine_to_world_metres: Matrix | None = None
    unit_to_metre: Positive | None = None
    provenance: Name | None = None


class Conversion(Contract):
    kind: Literal["point", "vector", "direction"]
    value: Vector


class Control(Contract):
    id: Name
    moving: Vector
    trusted: Vector


class Alignment(Contract):
    moving_frame: Frame
    trusted_frame: Frame
    controls: Annotated[list[Control], Field(max_length=1000)] = Field(default_factory=list)
    mode: Literal["translation", "rigid", "similarity"] = "rigid"
    allow_scale: bool = False
    tolerance_m: Positive


class ModelTransform(Contract):
    operation: Literal["apply_model"]
    model_guid: Name
    native_transform: Matrix
    units: Name | None = None


class Placement(Contract):
    operation: Literal["place_model"]
    model_guid: Name
    mode: Literal["absolute", "relative"] = "relative"
    translation_m: Vector = (0., 0., 0.)
    rotation_axis: Vector = (0., 0., 1.)
    rotation_degrees: FiniteFloat = 0.
    pivot_world_m: Vector = (0., 0., 0.)
    uniform_scale: Positive = 1.
    proposed_world_to_world_m: Matrix | None = None


class Restore(Contract):
    operation: Literal["restore"]
    checkpoint_id: Name


class ItemTransform(Contract):
    operation: Literal["apply_items"]
    path_ids: Annotated[list[Name], Field(min_length=1, max_length=100)]
    native_transform: Matrix


TransformRequest = Annotated[ModelTransform | Placement | Restore | ItemTransform, Field(discriminator="operation")]


def linear(matrix):
    return tuple(tuple(row[:3]) for row in matrix)


def dot(left, right):
    return sum(a * b for a, b in zip(left, right, strict=True))


def add(left, right):
    return tuple(a + b for a, b in zip(left, right, strict=True))


def subtract(left, right):
    return tuple(a - b for a, b in zip(left, right, strict=True))


def scale(vector, factor):
    return tuple(value * factor for value in vector)


def norm(vector):
    return math.hypot(*vector)


def cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def transpose(matrix):
    return tuple(zip(*matrix, strict=True))


def compose(left, right):
    columns = transpose(linear(right))
    shift = forward(left, tuple(row[3] for row in right), True)
    return tuple((*[dot(row[:3], column) for column in columns], shift[i]) for i, row in enumerate(left))


def forward(matrix, vector, point=False):
    result = tuple(dot(row[:3], vector) + (row[3] if point else 0) for row in matrix)
    if not all(math.isfinite(value) for value in result):
        raise StateError("The coordinate result is outside the supported numeric range.")
    return result


def inverse(matrix):
    columns = transpose(linear(matrix))
    cofactors = (cross(columns[1], columns[2]), cross(columns[2], columns[0]), cross(columns[0], columns[1]))
    det = dot(columns[0], cofactors[0])
    width = math.prod(norm(column) for column in columns)
    if not math.isfinite(det) or not math.isfinite(width) or not width or abs(det / width) < 1e-10:
        raise StateError("The coordinate matrix is singular or ill-conditioned.")
    offset = tuple(row[3] for row in matrix)
    rows = tuple(scale(row, 1 / det) for row in cofactors)
    return tuple((*row, -dot(row, offset)) for row in rows)


def resolve_frame(frame: Frame, document: dict | None):
    if frame.kind == "registered":
        if not (frame.frame_id and frame.affine_to_world_metres and frame.unit_to_metre and frame.provenance) or frame.model_guid:
            raise StateError("Supply a registered frame ID, explicit calibration, units, and provenance.")
        inverse(frame.affine_to_world_metres)
        return frame.affine_to_world_metres, frame.frame_id, "operator_supplied_calibration"
    if frame.affine_to_world_metres or frame.provenance:
        raise StateError("Only a registered frame accepts calibration or external provenance.")
    if frame.kind == "federation_world":
        if frame.model_guid or frame.frame_id:
            raise StateError("The federation-world frame does not take a model or frame ID.")
        unit = frame.unit_to_metre or 1
        return tuple((*scale(row[:3], unit), 0.) for row in IDENTITY), "federation_world", "metres"
    if not document or not frame.model_guid or frame.frame_id or frame.unit_to_metre:
        raise StateError("Supply a live revision and a model GUID for the source frame.")
    models = [row for row in document["source_models"] if row["model_guid"].lower() == frame.model_guid.lower()]
    if len(models) != 1:
        raise StateError("The model GUID is absent or ambiguous in the verified inventory.")
    if not document.get("project_management", {}).get("verified_source_frame"):
        raise StateError("This host does not advertise verified source-to-world unit and transform semantics.")
    model = models[0]
    native = model["native_transform"]
    units = model["unit_to_metre"]
    doc_units = document["metre_scale"]
    result = tuple((*scale(axis, units), native[i][3] * doc_units)
                   for i, axis in enumerate(transpose(linear(native))))
    inverse(result)
    return result, model["model_guid"], "navisworks_source_transform"


def placed_model(state, scope: Scope, request: Placement) -> ModelTransform:
    observed = inventory(state, scope)
    frame = Frame(kind="source_model", model_guid=request.model_guid)
    effective, _, _ = resolve_frame(frame, observed)
    model = next(row for row in observed["source_models"] if row["model_guid"].lower() == request.model_guid.lower())
    native_as_world = tuple((*scale(row[:3], 1 / model["unit_to_metre"]), row[3]) for row in effective)
    if request.proposed_world_to_world_m is not None:
        if request.mode != "relative":
            raise StateError("An alignment proposal applies as a delta to the observed world placement.")
        movement = request.proposed_world_to_world_m
    else:
        width = norm(request.rotation_axis)
        if not width:
            raise StateError("The rotation axis must have nonzero length.")
        x, y, z = scale(request.rotation_axis, 1 / width)
        angle = math.radians(request.rotation_degrees)
        sin, cos = math.sin(angle), math.cos(angle)
        v = 1 - cos
        rows = (
            (cos+x*x*v, x*y*v-z*sin, x*z*v+y*sin),
            (y*x*v+z*sin, cos+y*y*v, y*z*v-x*sin),
            (z*x*v-y*sin, z*y*v+x*sin, cos+z*z*v),
        )
        rows = tuple(scale(row, request.uniform_scale) for row in rows)
        pivot = request.pivot_world_m
        shift = add(request.translation_m, subtract(pivot, tuple(dot(row, pivot) for row in rows)))
        movement = tuple((*row, shift[i]) for i, row in enumerate(rows))
    absolute = compose(movement, native_as_world) if request.mode == "relative" else movement
    native = tuple((*axis, absolute[i][3] / observed["metre_scale"])
                   for i, axis in enumerate(transpose(linear(absolute))))
    return ModelTransform(operation="apply_model", model_guid=request.model_guid, native_transform=native)


def frames(state, source, destination, scope: Scope | None):
    live = source.kind == "source_model" or destination.kind == "source_model"
    if live and scope is None:
        raise StateError("Supply a revision-bound live scope for source-model coordinates.")
    observed = inventory(state, scope) if live else None
    return resolve_frame(source, observed), resolve_frame(destination, observed)


def convert(state, source, destination, conversions, scope=None):
    (left, left_id, left_basis), (right, right_id, right_basis) = frames(state, source, destination, scope)
    back = inverse(right)
    rows = []
    for item in conversions:
        point = item.kind == "point"
        value = forward(back, forward(left, item.value, point), point)
        if item.kind == "direction":
            length = norm(value)
            if not length:
                raise StateError("A direction must have nonzero length.")
            value = scale(value, 1 / length)
        rows.append({"kind": item.kind, "value": value})
    return {"source_frame": left_id, "source_basis": left_basis, "destination_frame": right_id,
            "destination_basis": right_basis, "model_revision": scope.expected_model_revision if scope else None,
            "rows": rows}


def centroid(points):
    return tuple(math.fsum(axis) / len(points) for axis in transpose(points))


def proper_rotation(left, right):
    """Horn's quaternion method with a symmetric 4x4 Jacobi eigensolve."""
    # Normalize these coordinates before forming the cross-covariance.
    left_width, right_width = max(map(norm, left)), max(map(norm, right))
    if not left_width or not right_width:
        raise StateError("Rotation requires non-coincident controls.")
    left = [scale(value, 1 / left_width) for value in left]
    right = [scale(value, 1 / right_width) for value in right]
    for points in left, right:
        anchor = max(points, key=norm)
        if max(norm(cross(anchor, point)) for point in points) < 1e-8:
            raise StateError("Rotation requires at least three non-collinear controls in each frame.")
    a, b, c = transpose(left)
    x, y, z = transpose(right)
    xx, xy, xz = dot(a, x), dot(a, y), dot(a, z)
    yx, yy, yz = dot(b, x), dot(b, y), dot(b, z)
    zx, zy, zz = dot(c, x), dot(c, y), dot(c, z)
    symmetric = [
        [xx+yy+zz, yz-zy, zx-xz, xy-yx],
        [yz-zy, xx-yy-zz, xy+yx, zx+xz],
        [zx-xz, xy+yx, -xx+yy-zz, yz+zy],
        [xy-yx, zx+xz, yz+zy, -xx-yy+zz],
    ]
    vectors = [[float(i == j) for j in range(4)] for i in range(4)]
    planes = tuple((i, j) for i in range(4) for j in range(i + 1, 4))
    for _ in range(64):
        i, j = max(planes, key=lambda pair: abs(symmetric[pair[0]][pair[1]]))
        if abs(symmetric[i][j]) < 1e-13:
            break
        angle = 0.5 * math.atan2(2 * symmetric[i][j], symmetric[j][j] - symmetric[i][i])
        sn, cs = math.sin(angle), math.cos(angle)
        for row in (*symmetric, *vectors):
            row[i], row[j] = cs * row[i] - sn * row[j], sn * row[i] + cs * row[j]
        for col in range(4):
            symmetric[i][col], symmetric[j][col] = (cs * symmetric[i][col] - sn * symmetric[j][col],
                                                     sn * symmetric[i][col] + cs * symmetric[j][col])
    else:
        raise StateError("The alignment eigensolver did not converge.")
    indices = sorted(range(4), key=lambda i: symmetric[i][i], reverse=True)
    if symmetric[indices[0]][indices[0]] - symmetric[indices[1]][indices[1]] <= 1e-10:
        raise StateError("The control geometry does not determine a unique proper rotation.")
    w, x, y, z = tuple(row[indices[0]] for row in vectors)
    return (
        (1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
        (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
        (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)),
    )


def assess(state, operation: str, request: Alignment, scope: Scope | None) -> dict:
    (left, source, _), (right, destination, _) = frames(state, request.moving_frame, request.trusted_frame, scope)
    if len({control.id for control in request.controls}) != len(request.controls):
        raise StateError("Control-point IDs must be unique.")
    fixed = [forward(right, item.trusted, True) for item in request.controls]
    moving = [forward(left, item.moving, True) for item in request.controls]
    origin_delta = subtract(forward(right, (0, 0, 0), True), forward(left, (0, 0, 0), True))
    l_axes, r_axes = transpose(linear(left)), transpose(linear(right))
    scale_ratios = [norm(b) / norm(a) for a, b in zip(l_axes, r_axes, strict=True)]
    axis_offsets = [math.degrees(math.atan2(norm(cross(a, b)), dot(a, b)))
                    for a, b in zip(l_axes, r_axes, strict=True)]
    candidate = None
    if operation == "propose":
        minimum = 1 if request.mode == "translation" else 3
        if len(moving) < minimum:
            return {"status": "insufficient_controls", "required": minimum, "available": len(moving)}
        if request.mode == "similarity" and not request.allow_scale:
            raise StateError("Similarity alignment requires explicit scale authorization.")
        lc, rc = centroid(moving), centroid(fixed)
        centered_l = [subtract(value, lc) for value in moving]
        centered_r = [subtract(value, rc) for value in fixed]
        rotation = linear(IDENTITY) if request.mode == "translation" else proper_rotation(centered_l, centered_r)
        factor = 1.
        if request.mode == "similarity":
            factor = sum(dot(tuple(dot(row, a) for row in rotation), b) for a, b in zip(centered_l, centered_r, strict=True))
            factor /= sum(dot(value, value) for value in centered_l)
            if factor <= 0 or not math.isfinite(factor):
                raise StateError("The controls do not support positive uniform scale.")
        rotation = tuple(scale(row, factor) for row in rotation)
        shift = subtract(rc, tuple(dot(row, lc) for row in rotation))
        candidate = tuple((*row, shift[i]) for i, row in enumerate(rotation))
    actual = [forward(candidate, value, True) for value in moving] if candidate else moving
    errors = [norm(subtract(a, b)) for a, b in zip(actual, fixed, strict=True)]
    return {"status": "proposed" if candidate else "inspected", "source_frame": source, "trusted_frame": destination,
            "origin_difference_m": origin_delta, "axis_discrepancies_deg": axis_offsets, "unit_scale_ratios": scale_ratios,
            "candidate_world_to_world_m": candidate, "model_revision": scope.expected_model_revision if scope else None,
            "coverage": "supplied_controls" if errors else "frames_only", "control_count": len(errors),
            "residuals_m": dict(zip((item.id for item in request.controls), errors, strict=True)),
            "maximum_error_m": max(errors) if errors else None,
            "rms_error_m": norm(errors) / math.sqrt(len(errors)) if errors else None,
            "within_tolerance": max(errors) <= request.tolerance_m if errors else None}
