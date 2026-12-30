"""Contracts and session-bound transport for live model interrogation."""

from typing import Annotated, Literal

from pydantic import Field, FiniteFloat, StrictBool, model_validator

from .model_tools import Granularity, PathIds, PropertyBinding, dispatch
from .section_tools import Contract, Name, payload
from .visibility_tools import ModelIndex, SetRefs


class Scope(Contract):
    kind: Literal["current_selection", "paths", "result", "saved_sets", "sources", "federation"] = "current_selection"
    path_ids: PathIds | None = None
    result_ref: Name | None = None
    sets: SetRefs | None = None
    model_indices: Annotated[list[ModelIndex], Field(min_length=1, max_length=1024)] | None = None
    source_names: Annotated[list[Name], Field(min_length=1, max_length=1024)] | None = None
    location: Literal["self", "children", "descendants", "self_and_descendants"] | None = None
    visible_only: StrictBool | None = None

    @model_validator(mode="after")
    def validate_selector(self):
        if ((self.path_ids is not None) != (self.kind == "paths")
                or (self.result_ref is not None) != (self.kind == "result")
                or (self.sets is not None) != (self.kind == "saved_sets")
                or sum(v is not None for v in (self.model_indices, self.source_names)) != (self.kind == "sources")):
            raise ValueError("Supply the selectors corresponding to scope.kind.")
        if self.kind == "result" and (self.location not in (None, "self") or self.visible_only):
            raise ValueError("A search result supplies its exact retained scope.")
        return self


class PropertyOptions(Contract):
    include_internal: StrictBool | None = None
    ancestor_mode: Literal["direct", "nearest", "all"] | None = None
    max_ancestor_depth: Annotated[int, Field(ge=0, le=32)] | None = None


class DefinitionOptions(PropertyOptions):
    categories: Annotated[list[Name], Field(min_length=1, max_length=32)] | None = None
    properties: Annotated[list[PropertyBinding], Field(min_length=1, max_length=32)] | None = None


class SchemaOptions(DefinitionOptions):
    sample_size: Annotated[int, Field(ge=1, le=10000)] | None = None
    samples_per_property: Annotated[int, Field(ge=0, le=8)] | None = None


class Column(Contract):
    key: Name
    binding: PropertyBinding
    dimensionless: StrictBool | None = None
    model_bindings: dict[Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$")], PropertyBinding] | None = None


Columns = Annotated[list[Column], Field(min_length=1, max_length=32)]
CellStatus = Literal["missing", "null_value", "empty", "available", "multiple_values",
                     "invalid_value", "unsupported_type", "access_error"]


class TableOptions(PropertyOptions):
    metadata_columns: Annotated[list[Literal["display_name", "source_name", "model_index"]],
                                Field(min_length=1, max_length=3)] | None = None
    statuses: dict[Name, Annotated[list[CellStatus], Field(min_length=1, max_length=8)]] | None = None
    include_display_values: StrictBool | None = None
ContextField = Literal["discipline", "category", "building", "zone", "level", "grid", "room", "system", "assembly", "family", "type", "source_model", "classification", "revit_unique_id", "ifc_global_id", "revit_element_id", "autocad_handle"]
ContextMappings = dict[ContextField, PropertyBinding]
Relationship = Literal["parent", "ancestors", "children", "descendants", "siblings", "source_root", "full_path"]


class DetailOptions(Contract):
    include_context: StrictBool | None = None
    include_file_reference: StrictBool | None = None
    context_fields: Annotated[list[ContextField], Field(min_length=1, max_length=16)] | None = None
    property_mappings: ContextMappings | None = None
    include_spatial_inference: StrictBool | None = None
    grid_system_id: Name | None = None


class HierarchyOptions(Contract):
    relationships: Annotated[list[Relationship], Field(min_length=1, max_length=7)] | None = None
    max_depth: Annotated[int, Field(ge=1, le=128)] | None = None
    max_nodes: Annotated[int, Field(ge=1, le=10000)] | None = None


class BoundsOptions(Contract):
    include_hidden: StrictBool | None = None
    mode: Literal["individual", "combined", "both"] | None = None


class LinkOptions(PropertyOptions):
    reference_properties: Annotated[list[PropertyBinding], Field(min_length=1, max_length=16)] | None = None


class StatisticsOptions(PropertyOptions):
    group_by: Annotated[list[Name], Field(min_length=1, max_length=4)] | None = None
    metrics: Annotated[list[Literal["frequency", "min", "max", "sum", "average"]], Field(min_length=1, max_length=5)] | None = None
    additive_columns: Annotated[list[Name], Field(min_length=1, max_length=32)] | None = None
    average_columns: Annotated[list[Name], Field(min_length=1, max_length=32)] | None = None
    allow_overlapping_nodes: StrictBool | None = None
    top_values: Annotated[int, Field(ge=1, le=200)] | None = None
    references_per_group: Annotated[int, Field(ge=0, le=20)] | None = None
    sample_size: Annotated[int, Field(ge=1, le=10000)] | None = None
    whitespace_is_empty: StrictBool | None = None


class Tolerance(Contract):
    value: Annotated[FiniteFloat, Field(ge=0)]
    unit: Name | None = None


class ComparisonOptions(PropertyOptions):
    all_comparable: StrictBool | None = None
    absolute_tolerance: Tolerance | None = None
    relative_tolerance: Annotated[FiniteFloat, Field(ge=0, le=1)] | None = None
    case_sensitive: StrictBool | None = None
    baseline_path_id: Name | None = None


def call(state, operation, scope=None, *, options=None, columns=None, granularity: Granularity | None = None,
         expected_document_fingerprint=None, expected_model_revision=None, cursor=None, limit=None,
         run_async=None):
    route = "model/interrogate"
    body = payload({
        "operation": operation, "scope": scope, "options": options, "columns": columns,
        "granularity": granularity,
        "expected_model_revision": expected_model_revision, "cursor": cursor, "limit": limit,
    })
    if expected_document_fingerprint is not None:
        body["expected_document_fingerprint"] = expected_document_fingerprint
    if cursor and (set(body) - {"operation", "cursor", "limit"} or run_async):
        return {"error": "invalid_arguments", "detail": "Continue with only the cursor and an optional limit."}
    if not cursor:
        if operation in {"table", "statistics", "compare"} and (
            columns is None and not (operation == "compare" and options and options.all_comparable)
        ):
            return {"error": "invalid_arguments", "detail": "Supply projected columns or request all comparable properties."}
        if operation in {"table", "statistics"} and not granularity:
            return {"error": "invalid_arguments", "detail": "Supply an explicit object granularity."}
        if operation in {"schema", "hierarchy", "table", "statistics", "compare"} and scope is None:
            return {"error": "invalid_arguments", "detail": "Supply an explicit scope."}
    if scope and scope.kind == "paths" and not (expected_document_fingerprint and expected_model_revision):
        return {"error": "invalid_arguments", "detail": "Paths require their document fingerprint and model revision."}

    bridge = state.bridge
    explicit_reference = cursor or scope and scope.kind in {"paths", "result"}
    # Read the current registry entry even if the previous call cached an implicit target.
    session = bridge.resolve(for_mutation=bool(explicit_reference))
    if not cursor and session.document_fingerprint:
        body.setdefault("expected_document_fingerprint", session.document_fingerprint)
    bridge.require(route, since="the Model Interrogation add-in", session=session)
    asynchronous = run_async if run_async is not None else operation in {"table", "schema", "statistics"}
    if not cursor and asynchronous:
        return bridge.submit_job(route, body, target_id=session.target_id, session=session)
    return dispatch(bridge, route, body, mutating=False, session=session)
