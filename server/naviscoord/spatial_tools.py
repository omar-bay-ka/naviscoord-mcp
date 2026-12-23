"""Contracts for read-only AABB queries in federation world coordinates."""

from typing import Annotated, Any, Literal

from pydantic import Field, FiniteFloat

from .model_tools import PathIds, dispatch
from .section_tools import Contract, Name, Nonnegative, Vec3, payload
from .visibility_tools import SetRefs

Unit = Literal["mm", "cm", "m", "in", "ft"]
Metric = Literal["aabb_min", "center_to_center", "horizontal", "vertical"]
RegionRelation = Literal["intersects", "contained", "center"]
Relation = Literal[
    "above", "below", "directly_above", "directly_below", "horizontally_adjacent",
    "vertical_overlap", "horizontal_overlap", "intersects", "contained_by",
    "contains", "separated_by",
]
Contact = Literal["include", "exclude"]
TopN = Annotated[int, Field(ge=1, le=200)]
ComparisonPaths = Annotated[list[Name], Field(min_length=2, max_length=32)]


class Length(Contract):
    value: Nonnegative
    unit: Unit


class Paths(Contract):
    kind: Literal["paths"]
    path_ids: PathIds


class CurrentSelection(Contract):
    kind: Literal["current_selection"]


class Result(Contract):
    kind: Literal["result"]
    result_ref: Name


class SavedSets(Contract):
    kind: Literal["saved_sets"]
    sets: SetRefs


class Point(Contract):
    kind: Literal["point"]
    xyz: Vec3
    unit: Unit


Items = Annotated[Paths | CurrentSelection | Result | SavedSets, Field(discriminator="kind")]
Reference = Annotated[Paths | CurrentSelection | Result | SavedSets | Point, Field(discriminator="kind")]


class XYZRegion(Contract):
    kind: Literal["xyz"]
    min: Vec3
    max: Vec3
    unit: Unit


class ItemRegion(Contract):
    kind: Literal["item_bounds"]
    items: Items


class ElevationRegion(Contract):
    kind: Literal["elevation"]
    min: FiniteFloat
    max: FiniteFloat
    unit: Unit


Region = Annotated[XYZRegion | ItemRegion | ElevationRegion, Field(discriminator="kind")]


def read(state: Any, route: str, values: dict[str, Any], *, operation: str | None = None) -> dict[str, Any]:
    bridge = state.bridge
    session = bridge.snapshot()
    bridge.require(route, since="the spatial and saved-set add-in", session=session)
    body = payload(values)
    run_async = body.pop("run_async", False)
    expected = values.get("expected_document_fingerprint") or ""
    if "cursor" in body:
        if set(body) - {"cursor", "limit"} or expected or run_async:
            return {"error": "invalid_arguments", "detail": "Use a cursor with only an optional page limit."}
    elif expected or session.document_fingerprint:
        body["expected_document_fingerprint"] = expected or session.document_fingerprint
    if operation:
        body["operation"] = operation
    if run_async:
        return bridge.submit_job(route, body, target_id=session.target_id, session=session)
    return dispatch(bridge, route, body, mutating=False, session=session)

