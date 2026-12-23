"""Typed MCP contracts for live Navisworks sectioning."""

from __future__ import annotations

import base64
import re
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, RootModel, model_validator

from .arguments import ArgumentError
from .bridge import BridgeError
from .paths import default_export_root, policy

Vec3 = tuple[FiniteFloat, FiniteFloat, FiniteFloat]
Positive = Annotated[FiniteFloat, Field(gt=0)]
Nonnegative = Annotated[FiniteFloat, Field(ge=0)]
Dimensions = tuple[Positive, Positive, Positive]
Padding = tuple[Nonnegative, Nonnegative, Nonnegative]
Slot = Annotated[int, Field(ge=1, le=6)]
Name = Annotated[str, Field(min_length=1)]
Side = Literal["positive", "negative"]
Direction = Vec3 | Literal["+x", "-x", "+y", "-y", "+z", "-z", "up", "down", "camera_forward"]
Relation = Literal["contained", "intersecting", "crossing"]
ModelIndex = Annotated[int, Field(ge=0)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Orientation(Contract):
    axis: Vec3
    angle_deg: FiniteFloat


class Bounds(Contract):
    min: Vec3
    max: Vec3


class Plane(Contract):
    slot: Slot
    point: Vec3
    direction: Direction
    retained_side: Side = "positive"
    enabled: bool = True


class PlanePatch(Contract):
    slot: Slot
    point: Vec3 | None = None
    direction: Direction | None = None
    retained_side: Side | None = None
    enabled: bool | None = None


class Transform(Contract):
    kind: Literal["translate", "move_normal", "rotate", "resize", "offset_bounds", "flip"]
    delta: Vec3 | None = None
    frame: Literal["world", "box_local"] | None = None
    distance_m: FiniteFloat | None = None
    axis: Vec3 | None = None
    angle_deg: FiniteFloat | None = None
    pivot: Vec3 | None = None
    dimensions: Dimensions | None = None
    delta_m: Vec3 | None = None

    @model_validator(mode="after")
    def check_operation(self) -> Transform:
        required = {
            "translate": {"delta"}, "move_normal": {"distance_m"}, "rotate": {"axis", "angle_deg", "pivot"},
            "resize": {"dimensions"}, "offset_bounds": {"delta_m"}, "flip": set(),
        }[self.kind]
        allowed = required | {"frame"} if self.kind == "translate" else required
        present = set(self.model_dump(exclude_none=True)) - {"kind"}
        if not required <= present <= allowed:
            raise ValueError(f"Unexpected or missing fields for {self.kind}")
        return self


class PropertyFilter(Contract):
    category: Name
    property: Name
    equals: str | FiniteFloat | bool


class Coordinates(BaseModel):
    coordinate_system: Literal["federation_world"]
    units: Literal["m"]
    document_units: str
    up: Vec3 | None


class AppliedPlane(BaseModel):
    slot: Slot
    point: Vec3
    normal: Vec3
    retained_side: Side
    enabled: bool


class AppliedBox(BaseModel):
    center: Vec3
    dimensions: Dimensions
    orientation: Orientation


class SectionState(BaseModel):
    state_id: str | None
    document_fingerprint: str
    enabled: bool
    active: bool
    mode: Literal["planes", "box"] | None
    planes: list[AppliedPlane]
    box: AppliedBox | None
    context: Coordinates
    warnings: list[str]


class ToolError(BaseModel):
    model_config = ConfigDict(extra="allow")
    error: str


class MutationResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    operation: str
    operation_id: str
    status: Literal["completed", "planned", "failed", "partial", "cancelled"]
    dry_run: bool
    requested: int
    applied: int
    verified: int
    failed: int
    blocked: int
    preserved: int
    verification_source: str
    document_fingerprint_before: str
    document_fingerprint_after: str
    idempotency_key: str
    warnings: list[str]
    errors: list[str]
    state: SectionState | None = None
    proposed: SectionState | None = None
    previous_state_id: str | None = None
    resolved: dict[str, Any] | None = None
    rollback: Literal["unchanged", "restored", "failed"] | None = None


class SavedView(BaseModel):
    guid: str
    name: str
    folder_path: list[str]
    verification: Literal["saved_viewpoint_reread"]


class ViewpointMutation(MutationResult):
    viewpoint: SavedView | None = None


class LevelReference(BaseModel):
    id: str
    name: str
    elevation_m: FiniteFloat | None


class GridLineReference(BaseModel):
    id: str
    name: str
    geometry: Literal["verified_straight", "intersection_tangent", "unverified", "unsupported"]
    point: Vec3 | None
    direction: Vec3 | None


class GridSystemReference(BaseModel):
    id: str
    name: str
    source_model_index: ModelIndex | None
    origin: Vec3 | None
    up: Vec3 | None
    levels: list[LevelReference]
    lines: list[GridLineReference]


class SourceModel(BaseModel):
    model_index: ModelIndex
    source_name: str
    native_units: str


class References(BaseModel):
    document_fingerprint: str
    context: Coordinates
    sources: list[SourceModel]
    systems: list[GridSystemReference]
    warnings: list[str]


class QueryRow(BaseModel):
    path_id: str
    model_index: ModelIndex
    name: str
    category: str | None
    classification: Relation
    boundary_ids: list[Slot] | None = None


class QueryPage(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["completed", "partial"]
    relation: Relation
    state_id: str
    context: Coordinates
    method: Literal["bounding_box"]
    accuracy: Literal["approximate"]
    items: list[QueryRow]
    next_cursor: str | None
    warnings: list[str]


class QueryJob(BaseModel):
    model_config = ConfigDict(extra="allow")
    job_id: str


class CaptureResult(BaseModel):
    path: str
    allowed_root: str
    mime_type: Literal["image/png"]
    width: int
    height: int
    bytes: int
    state_id: str


# A union of object variants keeps structured MCP content at the root.
class StateOutput(RootModel[SectionState | ToolError]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class MutationOutput(RootModel[MutationResult | ToolError]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ViewpointOutput(RootModel[ViewpointMutation | ToolError]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ReferencesOutput(RootModel[References | ToolError]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class QueryOutput(RootModel[QueryPage | QueryJob | ToolError]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ImageOutput(RootModel[CaptureResult | ToolError]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


def payload(values: dict[str, Any]) -> dict[str, Any]:
    return {
        key: _encode(value)
        for key, value in values.items()
        if value is not None and key != "expected_document_fingerprint"
    }


def _encode(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, list):
        return [_encode(item) for item in value]
    return value


def call(state: Any, operation: str, values: dict[str, Any], *, write: bool = False) -> dict[str, Any]:
    route = f"section/{operation}"
    body = payload(values)
    if write:
        body["expected_document_fingerprint"] = state.require_mutable(values.get("expected_document_fingerprint", ""))
    if "expected_model_revision" in body:
        state.bridge.require("model/interrogate", since="the revision-aware Model Interrogation add-in")
    if "result_ref" in body:
        state.bridge.require("model/spatial", since="the shared result-reference add-in")
    state.bridge.require(route, since="the sectioning-enabled add-in")
    try:
        return state.bridge.call(route, body, mutating=write)
    except BridgeError as exc:
        if isinstance(exc.detail, dict) and exc.code and exc.detail.get("error") == exc.code:
            return {**exc.to_json(), **exc.detail}
        raise


def query(state: Any, values: dict[str, Any]) -> dict[str, Any]:
    route = "section/query_items"
    body = payload(values)
    if "cursor" in body:
        forbidden = set(body) - {"cursor", "limit", "exclude_hidden"}
        if forbidden or not body.pop("exclude_hidden", True):
            raise ArgumentError([{"parameter": "cursor", "detail": "Use a cursor with only an optional page limit."}])
        return call(state, "query_items", body)
    if "relation" not in body:
        raise ArgumentError([{"parameter": "relation", "detail": "Supply a relationship for the first page."}])
    session = state.bridge.snapshot()
    state.bridge.require(route, since="the sectioning-enabled add-in", session=session)
    if {"scope", "where", "case_sensitive", "granularity"} & body.keys():
        state.bridge.require("model/spatial", since="the structured section-query add-in", session=session)
    fingerprint = values.get("expected_document_fingerprint") or session.document_fingerprint
    if fingerprint:
        body["expected_document_fingerprint"] = fingerprint
    return state.bridge.submit_job(route, body, target_id=session.target_id, session=session)


def capture(state: Any, values: dict[str, Any]) -> dict[str, Any]:
    body = payload(values)
    name = body.pop("file_name", f"section-{uuid4().hex}.png")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,119}\.png", name, re.IGNORECASE):
        raise ArgumentError([{"parameter": "file_name", "detail": "Use a PNG basename with up to 120 characters before the extension."}])
    authorised = policy().resolve_file(str(default_export_root() / name), overwrite=False)
    result = call(state, "capture_image", body)
    if "error" in result:
        return result
    data = base64.b64decode(result.pop("base64"), validate=True)
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) != result["bytes"]:
        return {"error": "image_unavailable", "detail": "The bridge returned an invalid PNG."}
    with authorised.staged_write() as staging:
        staging.write_bytes(data)
    return {**result, "path": str(authorised.path), "allowed_root": str(authorised.root)}
