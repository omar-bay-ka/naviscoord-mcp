"""Typed requests for native saved sets and folders."""

from typing import Annotated, Any, Literal

from pydantic import Field

from .model_tools import Binding, Condition, dispatch
from .section_tools import Contract, Name, payload
from .spatial_tools import Items
from .visibility_tools import ModelIndex

Kind = Literal["all", "folder", "explicit", "search", "unknown"]


class GuidRef(Contract):
    guid: Name


class ClashPair(Contract):
    name: Annotated[str, Field(min_length=1, max_length=256)]
    sets_a: Annotated[list[GuidRef], Field(min_length=1, max_length=64)]
    sets_b: Annotated[list[GuidRef], Field(min_length=1, max_length=64)]
    type: Literal["Hard", "HardConservative", "Clearance", "Duplicates"] = "Hard"
    tolerance_m: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.001


class NamedRef(Contract):
    name: Name
    folder_path: Annotated[list[Name], Field(max_length=64)] | None = None


SetRef = GuidRef | NamedRef


class NativeCondition(Condition):
    binding: Binding
    value_type: Literal["display_string", "identifier_string", "boolean", "int32", "double"] | None = None


class NativeGroup(Contract):
    all_of: Annotated[list[NativeCondition], Field(min_length=1, max_length=12)]


class NativeWhere(Contract):
    any_of: Annotated[list[NativeGroup], Field(min_length=1, max_length=12)]


class NativeScope(Contract):
    kind: Literal["all_models", "sources"] = "all_models"
    model_indices: Annotated[list[ModelIndex], Field(min_length=1, max_length=1024)] | None = None
    source_names: Annotated[list[Name], Field(min_length=1, max_length=1024)] | None = None


class NativeDefinition(Contract):
    kind: Literal["search"] = "search"
    where: NativeWhere
    scope: NativeScope | None = None
    location: Literal["self", "descendants", "self_and_descendants"] = "self_and_descendants"
    case_sensitive: bool = True
    prune_below_match: bool = False


class ExplicitDefinition(Contract):
    kind: Literal["explicit"]
    items: Items


class FolderDefinition(Contract):
    kind: Literal["folder"]


Definition = Annotated[NativeDefinition | ExplicitDefinition | FolderDefinition, Field(discriminator="kind")]


class MembershipChange(Contract):
    kind: Literal["replace_members", "add_members", "remove_members"]
    items: Items


class SearchChange(Contract):
    kind: Literal["replace_search"]
    definition: NativeDefinition


ContentChange = Annotated[MembershipChange | SearchChange, Field(discriminator="kind")]


class Rename(Contract):
    kind: Literal["rename"]
    name: Name


class Move(Contract):
    kind: Literal["move"]
    parent_guid: Name | None = None


Organization = Annotated[Rename | Move, Field(discriminator="kind")]


def mutate(state: Any, operation: str, values: dict[str, Any]) -> dict[str, Any]:
    route = f"sets/{operation}"
    bridge = state.bridge
    dry_run = values["dry_run"]
    expected = values.get("expected_document_fingerprint") or ""
    if not dry_run and not (values.get("plan_id") and values.get("idempotency_key") and expected):
        return {"error": "set_plan_required", "detail": "Apply using the preview plan ID, fingerprint, and an idempotency key."}
    session = bridge.resolve(for_mutation=True)
    bridge.require(route, since="the native saved-set add-in", session=session)
    body = payload(values)
    run_async = body.pop("run_async", False)
    if dry_run:
        body.pop("plan_id", None)
        body.pop("idempotency_key", None)
    else:
        body = {key: body[key] for key in ("plan_id", "idempotency_key", "dry_run")}
    body["expected_document_fingerprint"] = state.require_mutable(expected, session=session)
    body["target_id"] = session.target_id
    if run_async:
        return bridge.submit_job(route, body, target_id=session.target_id, session=session)
    return dispatch(bridge, route, body, mutating=True, session=session)

