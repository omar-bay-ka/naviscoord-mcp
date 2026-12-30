"""Schemas and transport for live model search and selection."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field, FiniteFloat, StrictBool, StrictInt

from .bridge import BridgeError
from .section_tools import Contract, Name, payload
from .visibility_tools import Filter, ModelIndex, SetRefs

PathIds = Annotated[list[Name], Field(min_length=1, max_length=10000)]
Granularity = Literal["node", "geometry", "engineering_object", "composite", "source_root"]
PageLimit = Annotated[int, Field(ge=1, le=200)]
Scalar = Annotated[str, Field(max_length=512)] | StrictBool | StrictInt | FiniteFloat
QuickField = Literal["display_name", "property_name", "property_value", "source_name"]
SelectionMode = Literal["replace", "add", "remove", "intersect", "clear", "select_all", "invert"]
Expansion = Literal["parent", "children", "descendants", "siblings", "engineering_object", "composite", "geometry", "source_root"]


class Scope(Contract):
    kind: Literal["all_models", "sources", "current_selection", "paths", "saved_sets"] = "all_models"
    model_indices: Annotated[list[ModelIndex], Field(min_length=1, max_length=1024)] | None = None
    source_names: Annotated[list[Name], Field(min_length=1, max_length=1024)] | None = None
    path_ids: PathIds | None = None
    sets: SetRefs | None = None
    location: Literal["self", "descendants", "self_and_descendants"] = "self_and_descendants"
    visible_only: StrictBool = False


class PropertyBinding(Contract):
    field: Literal["property"] = "property"
    category_name: Name
    property_name: Name
    name_mode: Literal["internal", "display"] = "internal"
    scope: Literal["item", "item_or_ancestor"] = "item"
    source_unit: Name | None = Field(default=None, description="For native measurements, the verified unit of the raw property value.")


class DisplayName(Contract):
    field: Literal["display_name"]


Binding = PropertyBinding | DisplayName
Projection = Annotated[list[Binding], Field(min_length=1, max_length=8)]


class SearchPropertyBinding(PropertyBinding):
    name_mode: Literal["auto", "internal", "display"] | None = Field(
        default=None, description="Defaults to an exact internal name match, then a unique display label match in the selected sources."
    )


class Condition(Contract):
    binding: SearchPropertyBinding | DisplayName
    op: Literal[
        "equals", "not_equals", "contains", "not_contains", "starts_with", "ends_with", "wildcard",
        "greater_than", "greater_than_or_equal", "less_than", "less_than_or_equal", "between", "in", "not_in",
        "exists", "not_exists", "is_defined", "is_undefined",
    ]
    value: Scalar | None = None
    values: Annotated[list[Scalar], Field(min_length=1, max_length=64)] | None = None
    unit: Name | None = None


class Group(Contract):
    all_of: Annotated[list[Condition], Field(min_length=1, max_length=12)]


class Where(Contract):
    any_of: Annotated[list[Group], Field(min_length=1, max_length=12)]


class Identifier(Contract):
    kind: Literal["path_id", "instance_guid", "revit_element_id", "revit_unique_id", "ifc_global_id", "autocad_handle", "custom"]
    value: Name
    binding: PropertyBinding | None = None


class Reference(Contract):
    kind: Literal["current_selection", "paths", "result"]
    path_ids: PathIds | None = None
    result_ref: Name | None = None


def call_search(state: Any, values: dict[str, Any], *, run_async: bool, operation: str | None = None) -> dict[str, Any]:
    route = "model/search_items"
    bridge = state.bridge
    session = bridge.snapshot()
    bridge.require(route, since="the model-search add-in", session=session)
    body = payload(values)
    if "cursor" in body:
        default_options = {"granularity": "node", "case_sensitive": False, "match": "partial"}
        for key, value in default_options.items():
            if body.get(key) == value:
                body.pop(key)
        if set(body) - {"cursor", "limit"}:
            return {"error": "invalid_arguments", "detail": "Use a continuation cursor with only a page limit."}
        result = dispatch(bridge, route, body, mutating=False, session=session)
        if result.get("error") == "search_budget" and run_async:
            return bridge.submit_job(route, body, target_id=session.target_id, session=session)
        return result
    if operation:
        fields = {
            "quick": ("keyword", "match", "fields"),
            "similar": ("reference", "mode", "bindings", "properties", "references", "include_references"),
        }[operation]
        body[operation] = {key: body.pop(key) for key in fields if key in body}
    if session.document_fingerprint:
        body["expected_document_fingerprint"] = session.document_fingerprint
    if run_async:
        return bridge.submit_job(route, body, target_id=session.target_id, session=session)
    return dispatch(bridge, route, body, mutating=False, session=session)


def dispatch(bridge: Any, route: str, body: dict[str, Any], **options: Any) -> dict[str, Any]:
    try:
        return bridge.call(route, body, **options)
    except BridgeError as exc:
        if isinstance(exc.detail, dict) and exc.detail.get("error") == exc.code:
            return {**exc.to_json(), **exc.detail}
        raise


def call_selection(state: Any, values: dict[str, Any], *, mode: str | None = None) -> dict[str, Any]:
    route = "selection/change"
    body = payload(values)
    run_async = body.pop("run_async", False)
    dry_run = body.get("dry_run", True)
    expected = values.get("expected_document_fingerprint", "")
    if not dry_run:
        if not all((body.get("plan_id"), body.get("expected_selection_state"), body.get("idempotency_key"), expected)):
            return {"error": "selection_plan_required", "detail": "Apply using plan_id, document_fingerprint, selection_state, and an idempotency_key."}
        body = {key: body[key] for key in ("dry_run", "plan_id", "expected_selection_state", "idempotency_key")}
    elif mode:
        body["mode"] = mode
    session = state.bridge.resolve(for_mutation=True)
    state.bridge.require(route, since="the selection-changing add-in", session=session)
    body["expected_document_fingerprint"] = state.require_mutable(expected, session=session)
    body["target_id"] = session.target_id
    if run_async:
        return state.bridge.submit_job(route, body, target_id=session.target_id, session=session)
    return dispatch(state.bridge, route, body, mutating=True, session=session)

