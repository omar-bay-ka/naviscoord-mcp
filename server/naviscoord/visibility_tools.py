"""Tool contracts and bridge wiring for live model visibility."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, RootModel, StrictBool, StrictInt, model_validator

from .bridge import BridgeError
from .section_tools import Contract, Name, payload

Mode = Literal["replace", "refine"]
PropertyType = Literal[
    "DisplayString", "IdentifierString", "Int32", "Nat32", "Double", "Boolean", "DateTime",
    "DoubleLength", "DoubleArea", "DoubleVolume", "DoubleAngle",
]
ModelIndex = Annotated[StrictInt, Field(ge=0)]
FolderPath = Annotated[list[Name], Field(max_length=32)]


class SourceCriterion(Contract):
    field: Literal["source_model"]
    model_indices: Annotated[list[ModelIndex], Field(min_length=1, max_length=1024)] | None = None
    source_names: Annotated[list[Name], Field(min_length=1, max_length=1024)] | None = None

    @model_validator(mode="after")
    def require_one_source_selector(self) -> SourceCriterion:
        if (self.model_indices is None) == (self.source_names is None):
            raise ValueError("Supply model_indices or exact source_names.")
        return self


class PropertyCriterion(Contract):
    field: Literal["discipline", "category", "system", "level", "property"]
    category_name: Name
    property_name: Name
    name_mode: Literal["auto", "internal", "display"] | None = Field(
        default=None, description="Defaults to an exact internal name match, then a unique display label match in the selected sources."
    )
    op: Literal["equals", "contains", "exists"]
    value: str | StrictBool | StrictInt | FiniteFloat | None = None
    value_type: PropertyType | None = None
    scope: Literal["item", "item_or_ancestor"] = "item"

    @model_validator(mode="after")
    def require_expected_value(self) -> PropertyCriterion:
        if (self.value is None) != (self.op == "exists"):
            raise ValueError("Provide a value for equals or contains.")
        if self.op == "contains" and (not isinstance(self.value, str) or not self.value.strip()):
            raise ValueError("Contains requires a nonempty display string.")
        if self.op != "equals" and self.value_type is not None:
            raise ValueError("value_type is used with equals.")
        return self


class AllOf(Contract):
    all_of: Annotated[list[SourceCriterion | PropertyCriterion], Field(min_length=1, max_length=12)]


class Filter(Contract):
    any_of: Annotated[list[AllOf], Field(min_length=1, max_length=12)]


class PathSelector(Contract):
    kind: Literal["paths"]
    path_ids: Annotated[list[Name], Field(min_length=1, max_length=10000)]


class CurrentSelectionSelector(Contract):
    kind: Literal["current_selection"]


class ResultSelector(Contract):
    kind: Literal["result"]
    result_ref: Name


class FilterSelector(Contract):
    kind: Literal["filter"]
    filter: Filter


ItemSelector = Annotated[PathSelector | CurrentSelectionSelector, Field(discriminator="kind")]
IsolateSelector = Annotated[PathSelector | CurrentSelectionSelector | ResultSelector, Field(discriminator="kind")]
TargetSelector = Annotated[PathSelector | CurrentSelectionSelector | FilterSelector, Field(discriminator="kind")]


class SetGuid(Contract):
    guid: Name


class SetName(Contract):
    name: Name
    folder_path: FolderPath | None = None


SetRefs = Annotated[list[SetGuid | SetName], Field(min_length=1, max_length=64)]


class ClashRef(Contract):
    guid: Name | None = None
    name: Name | None = None
    test_guid: Name | None = None

    @model_validator(mode="after")
    def require_one_clash_selector(self) -> ClashRef:
        if (self.guid is None) == (self.name is None):
            raise ValueError("Supply a clash or group GUID or an exact display name.")
        return self


class OpenResponse(BaseModel):
    model_config = ConfigDict(extra="allow")


class ItemState(Contract):
    path_id: str
    model_index: int
    explicitly_hidden: bool
    effectively_hidden: bool
    hidden_ancestor_path_id: str | None = None


class State(OpenResponse):
    document_fingerprint: str
    document_scope_id: str
    model_count: int
    node_count: int
    explicitly_hidden_count: int
    effectively_hidden_count: int
    visible_geometry_count: int
    items: list[ItemState]
    state_id: str | None = None


class Mutation(OpenResponse):
    operation: str
    status: Literal["planned", "completed", "partial", "failed", "cancelled"]
    requested: int
    applied: int
    verified: int
    failed: int
    verification_source: str
    plan_id: str | None = None
    previous_state_id: str | None = None
    state_id: str | None = None
    matched_count: int | None = None
    matched_geometry_count: int | None = None
    hidden_flag_count: int | None = None
    revealed_flag_count: int | None = None


class Job(OpenResponse):
    job_id: str
    state: str


class Error(OpenResponse):
    error: str


class StateOutput(RootModel[State | Job | Error]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class MutationOutput(RootModel[Error | Mutation | Job]):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


def call(state: Any, operation: str, values: dict[str, Any]) -> dict[str, Any]:
    route = f"visibility/{operation}"
    body = payload(values)
    asynchronous = body.pop("run_async", False)
    write = operation != "get_state"
    if write and not body.get("dry_run", True) and (
        not body.get("plan_id") or not values.get("expected_document_fingerprint")
    ):
        return {
            "error": "visibility_plan_required",
            "detail": "Apply using the plan_id and document_fingerprint returned by a dry run.",
        }
    state.bridge.require(route, since="the visibility-enabled add-in")
    if body.get("targets", {}).get("kind") == "result":
        state.bridge.require("model/spatial", since="the shared result-reference add-in")
    if "expected_model_revision" in body:
        state.bridge.require("model/interrogate", since="the revision-aware Model Interrogation add-in")
    if write:
        body["expected_document_fingerprint"] = state.require_mutable(values.get("expected_document_fingerprint", ""))
    try:
        if asynchronous:
            session = state.bridge.resolve(for_mutation=write)
            if not write and session.document_fingerprint:
                body["expected_document_fingerprint"] = session.document_fingerprint
            return state.bridge.submit_job(route, body, target_id=session.target_id)
        return state.bridge.call(route, body, mutating=write)
    except BridgeError as exc:
        if isinstance(exc.detail, dict) and exc.detail.get("error") == exc.code:
            return {**exc.to_json(), **exc.detail}
        raise
