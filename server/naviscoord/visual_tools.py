"""MCP schemas and pinned transport for live visual tools."""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import ConfigDict, Field, FiniteFloat, RootModel, model_validator

from .model_tools import Binding, PageLimit, PathIds, Scalar, Scope, Where, dispatch
from .section_tools import Contract, Name, Positive, Vec3, payload
from .visibility_tools import Error, Job, Mutation, OpenResponse, SetGuid, SetName
from .spatial_tools import Region


class Point(Contract):
    xyz: Vec3
    frame: Literal["world", "document"] = "world"
    unit: Name | None = None


class PointTarget(Point):
    kind: Literal["point"]


class BoxTarget(Contract):
    kind: Literal["box"]
    min: Vec3
    max: Vec3
    unit: Name = "m"


class ScopeTarget(Contract):
    kind: Literal["model", "visible", "selection"]


class PathsTarget(Contract):
    kind: Literal["paths"]
    path_ids: PathIds
    expected_model_revision: Name


class SetTarget(Contract):
    kind: Literal["set"]
    reference: SetGuid | SetName


class ResultTarget(Contract):
    kind: Literal["result"]
    result_ref: Name


class QueryTarget(Contract):
    kind: Literal["query"]
    scope: Scope | None = None
    where: Where | None = None


class ClashTarget(Contract):
    kind: Literal["clash"]
    clash_guid: Name
    test_guid: Name | None = None
    scope: Literal["location", "elements"] = "elements"


class RegionTarget(Contract):
    kind: Literal["region"]
    region: Region
    scope: Scope | None = None
    where: Where | None = None
    expected_model_revision: Name | None = None


ItemTarget = Annotated[
    ScopeTarget | PathsTarget | SetTarget | ResultTarget | QueryTarget | ClashTarget | RegionTarget,
    Field(discriminator="kind"),
]
Target = Annotated[
    ScopeTarget | PathsTarget | SetTarget | ResultTarget | QueryTarget | ClashTarget | RegionTarget | PointTarget | BoxTarget,
    Field(discriminator="kind"),
]


class Preset(Contract):
    kind: Literal["preset"]
    name: Literal["top", "bottom", "front", "back", "left", "right", "iso"]
    octant: tuple[Literal[1, -1], Literal[1, -1], Literal[1, -1]] | None = None


class Direction(Contract):
    kind: Literal["direction"]
    direction: Vec3
    up: Vec3 | None = None


class LookAt(Contract):
    kind: Literal["look_at"]
    target: Target
    up: Vec3 | None = None


class Angles(Contract):
    kind: Literal["euler"]
    yaw_deg: FiniteFloat = 0
    pitch_deg: FiniteFloat = 0
    roll_deg: FiniteFloat = 0


class Quaternion(Contract):
    kind: Literal["quaternion"]
    xyzw: tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]


Orientation = Annotated[Preset | Direction | LookAt | Angles | Quaternion, Field(discriminator="kind")]
Margin = Annotated[FiniteFloat, Field(ge=0, lt=0.5)]
Projection = Literal["perspective", "orthographic"]


class WorldMotion(Contract):
    kind: Literal["translate_world"]
    delta: Vec3
    unit: Name = "m"


class Pan(Contract):
    kind: Literal["pan"]
    right: FiniteFloat = 0
    up: FiniteFloat = 0
    unit: Name = "m"


class CameraMotion(Contract):
    kind: Literal["translate_camera"]
    right: FiniteFloat = 0
    up: FiniteFloat = 0
    forward: FiniteFloat = 0
    unit: Name = "m"


class Zoom(Contract):
    kind: Literal["zoom"]
    factor: Positive


Motion = Annotated[WorldMotion | Pan | CameraMotion | Zoom, Field(discriminator="kind")]


class ViewpointRef(Contract):
    guid: Name | None = None
    folder_path: list[Name] | None = Field(None, max_length=32)
    name: Name | None = None
    index_path: list[int] | None = None
    tree_revision: Name | None = None

    @model_validator(mode="after")
    def require_reference(self) -> ViewpointRef:
        fields = set(self.model_dump(exclude_none=True))
        if fields not in ({"guid"}, {"index_path", "tree_revision"}, {"folder_path"}, {"name"}, {"folder_path", "name"}):
            raise ValueError("Supply a GUID, a revision-bound index path, or a qualified name or folder path.")
        return self


class Pose(Contract):
    position: Point | None = None
    orientation: Orientation | None = None
    projection: Projection | None = None
    vertical_fov_deg: Positive | None = None
    ortho_height_m: Positive | None = None
    focal_point: Point | None = None
    preserve_framing: bool = True


class Display(Contract):
    render_style: Literal["shaded", "wireframe", "hidden_line", "preview", "full_render"] | None = None
    lighting: Literal["headlight", "scene", "full", "none"] | None = None


class Fit(Contract):
    target: Target
    orientation: Orientation | None = None
    margin: Margin = 0.10
    include_hidden: bool | None = None
    bounds_mode: Literal["unclipped", "section_intersection"] = "unclipped"


class CurrentView(Contract):
    kind: Literal["current"]


class PoseView(Contract):
    kind: Literal["pose"]
    pose: Pose


ViewpointComponent = Literal["camera", "projection", "sectioning", "display", "visibility", "appearance"]


class ViewpointUpdate(Contract):
    ref: ViewpointRef
    source: Annotated[CurrentView | PoseView, Field(discriminator="kind")]
    components: Annotated[list[ViewpointComponent], Field(min_length=1, max_length=6)]


class FitView(Contract):
    kind: Literal["fit"]
    fit: Fit


class ClashView(Contract):
    kind: Literal["clash_view"]
    target: ClashTarget


class ViewpointSpec(Contract):
    name: Name
    folder: ViewpointRef | None = None
    create_folder_path: list[Name] | None = Field(None, max_length=32)
    source: Annotated[CurrentView | PoseView | FitView | ClashView, Field(discriminator="kind")]
    include: list[Literal["section", "visibility", "appearance", "display"]] | None = None


class CreateViewpointFolder(Contract):
    kind: Literal["create_folder"]
    name: Name
    parent: ViewpointRef | None = None


class RenameViewpoint(Contract):
    kind: Literal["rename"]
    ref: ViewpointRef
    name: Name


class MoveViewpoint(Contract):
    kind: Literal["move"]
    ref: ViewpointRef
    parent: ViewpointRef | None = None
    before: ViewpointRef | None = None


class DeleteViewpoint(Contract):
    kind: Literal["delete"]
    ref: ViewpointRef
    recursive: bool = False


ViewpointOrganization = Annotated[
    CreateViewpointFolder | RenameViewpoint | MoveViewpoint | DeleteViewpoint, Field(discriminator="kind")
]
ViewpointType = Literal["folder", "viewpoint", "animation", "other"]


class ExportViewpoints(Contract):
    kind: Literal["export"]
    refs: list[ViewpointRef] = Field(min_length=1, max_length=32)
    path: Name
    overwrite: bool = False


class ImportViewpoints(Contract):
    kind: Literal["import"]
    path: Name
    destination: ViewpointRef | None = None
    confirm_same_world_frame: Literal[True]


ViewpointTransfer = Annotated[ExportViewpoints | ImportViewpoints, Field(discriminator="kind")]

ColorByte = Annotated[int, Field(strict=True, ge=0, le=255)]
Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")] | tuple[ColorByte, ColorByte, ColorByte]
TransparencyPercent = Annotated[FiniteFloat, Field(ge=0, le=100)]


class AppearanceStyle(Contract):
    color: Color | None = None
    transparency_percent: TransparencyPercent | None = None

    @model_validator(mode="after")
    def require_channel(self) -> AppearanceStyle:
        if self.color is None and self.transparency_percent is None:
            raise ValueError("Specify color or transparency_percent.")
        return self


class ValueStyle(Contract):
    value: Scalar
    style: AppearanceStyle


class RangeStyle(Contract):
    min: FiniteFloat
    max: FiniteFloat
    style: AppearanceStyle


class Classification(Contract):
    binding: Binding
    mode: Literal["categorical", "mapping", "ranges"]
    values: list[ValueStyle] | None = Field(None, min_length=1, max_length=256)
    ranges: list[RangeStyle] | None = Field(None, min_length=1, max_length=256)
    missing_style: AppearanceStyle | None = None
    unmatched_style: AppearanceStyle | None = None

    @model_validator(mode="after")
    def require_mapping(self) -> Classification:
        if (self.mode == "mapping") != (self.values is not None) or (self.mode == "ranges") != (self.ranges is not None):
            raise ValueError("Specify values for mapping or ranges for range classification.")
        return self


class AppearanceRule(Contract):
    id: Name
    target: ItemTarget
    where: Where | None = None
    exclude_targets: list[ItemTarget] | None = Field(None, min_length=1, max_length=32)
    style: AppearanceStyle | Classification
    priority: Annotated[int, Field(ge=-100000, le=100000)] = 0
    enabled: bool = True


class ClearTarget(Contract):
    kind: Literal["clear_target"]
    target: ItemTarget


class ClearAll(Contract):
    kind: Literal["clear_all"]
    confirm_global: Literal[True]


class RestoreAppearance(Contract):
    kind: Literal["restore_operation"]
    appearance_operation_id: Name


ResetRequest = Annotated[ClearTarget | ClearAll | RestoreAppearance, Field(discriminator="kind")]


class CameraState(OpenResponse):
    camera_state_id: str
    active_view_id: str
    document_fingerprint: str
    model_revision: str
    position_m: Vec3
    direction: Vec3
    up: Vec3
    right: Vec3
    quaternion_xyzw: tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
    projection: Projection
    focal_point_m: Vec3 | None = None
    vertical_fov_deg: FiniteFloat | None = None
    ortho_height_m: FiniteFloat | None = None
    viewport_width: int
    viewport_height: int
    snapshot_id: str | None = None


class CameraStateOutput(RootModel[Error | CameraState]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class CameraMutation(Mutation):
    before: CameraState
    after: CameraState
    working_camera_snapshot_id: str | None = None


class CameraOutput(RootModel[Error | CameraMutation | Job]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ViewpointItem(OpenResponse):
    ref: ViewpointRef
    name: str
    type: ViewpointType
    path: list[str]
    parent: ViewpointRef | None = None
    comment_count: int
    active: bool


class ViewpointPage(OpenResponse):
    items: list[ViewpointItem]
    next_cursor: str | None = None
    tree_revision: str
    document_fingerprint: str
    active_ref: ViewpointRef | None = None


class ViewpointDetail(OpenResponse):
    item: ViewpointItem
    tree_revision: str
    document_fingerprint: str


class ViewpointListOutput(RootModel[Error | ViewpointPage]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class ViewpointGetOutput(RootModel[Error | ViewpointDetail]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class Checkpoint(OpenResponse):
    snapshot_id: str
    document_fingerprint: str
    restorable_components: list[str]
    unavailable_components: list[str]


class CheckpointOutput(RootModel[Error | Checkpoint | Job]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


def call(state: Any, route: str, values: dict[str, Any], *, write: bool = False, planned: bool = False) -> dict[str, Any]:
    body = payload(values)
    run_async = body.pop("run_async", False)
    bridge = state.bridge
    session = bridge.resolve(for_mutation=write)
    bridge.require(route, since="the visual interaction add-in", session=session)
    fingerprint = values.get("expected_document_fingerprint", "")
    if write:
        if planned and body.get("dry_run", True) is False and not (
            body.get("plan_id") and body.get("idempotency_key") and fingerprint
        ):
            return {"error": "plan_required", "detail": "Apply with the preview plan ID, fingerprint and an idempotency key."}
        body["expected_document_fingerprint"] = state.require_mutable(fingerprint, session=session)
        body["target_id"] = session.target_id
        if run_async:
            # The job manager requires an identity for admitting any live write.
            body.setdefault("idempotency_key", uuid4().hex)
            return bridge.submit_job(route, body, target_id=session.target_id, session=session)
    elif session.document_fingerprint:
        body["expected_document_fingerprint"] = session.document_fingerprint
    if run_async:
        return bridge.submit_job(route, body, target_id=session.target_id, session=session)
    return dispatch(bridge, route, body, mutating=write, session=session)
