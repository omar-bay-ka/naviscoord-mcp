"""Shared model quality and requirements evaluation."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date
from fnmatch import fnmatchcase
from math import isfinite
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, FiniteFloat, model_validator

from . import engineering_measure as measure
from . import engineering_results as eng
from . import engineering_revisions as revisions
from . import quality_store as store
from .interrogation_tools import Column
from .model_tools import Scalar
from .section_tools import Contract
from .state import StateError

Outcome = Literal["pass", "fail", "indeterminate", "not_applicable", "not_evaluated"]
Severity = Literal["info", "low", "medium", "high", "critical"]
Method = Literal["property", "unique", "lookup", "related", "count", "source", "federation", "bounds", "spatial", "clearance",
                 "clash", "quantity", "revision", "manual", "external"]
Operator = Literal["exists", "populated", "empty", "type", "in", "not_in", "equals", "not_equals",
                   "range", "glob", "date", "uuid", "unit"]
Positive = Annotated[FiniteFloat, Field(ge=0)]
DIMENSION = {
    **{key: ("m", factor) for key, factor in measure.SCALE.items()},
    **{key + "2": ("m2", factor ** 2) for key, factor in measure.SCALE.items()},
    **{key + "3": ("m3", factor ** 3) for key, factor in measure.SCALE.items()},
    "1": ("1", 1), "rad": ("rad", 1), "deg": ("rad", 0.017453292519943295),
}
ABSENT = {"missing", "null_value", "empty"}
KINDS = {"validation_run", "validation_comparison", "requirements_traceability"}


class Criterion(Contract):
    column: store.Key
    op: Operator
    value: Scalar | None = None
    values: Annotated[list[Scalar], Field(min_length=1, max_length=1024)] | None = None
    other_column: store.Key | None = None
    minimum: FiniteFloat | None = None
    maximum: FiniteFloat | None = None
    unit: store.Key | None = None
    tolerance: Positive = 0
    ignore_case: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.op in {"in", "not_in"} and self.values is None:
            raise ValueError("Membership checks require values.")
        if self.op in {"equals", "not_equals"} and (self.other_column is None) == (self.value is None):
            raise ValueError("An equality check requires exactly one value or comparison column.")
        if self.op == "range" and self.minimum is None and self.maximum is None:
            raise ValueError("A range requires at least one bound.")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("The lower bound exceeds the upper bound.")
        if self.op == "glob" and (not isinstance(self.value, str) or not self.value):
            raise ValueError("A naming pattern requires a nonempty glob.")
        if self.op == "type" and self.value not in {"text", "number", "integer", "bool", "date", "identifier"}:
            raise ValueError("Supply a supported property type.")
        if self.op == "unit" and self.unit is None:
            raise ValueError("A unit check requires a unit.")
        if self.unit is not None and self.unit not in DIMENSION:
            raise ValueError("The criterion unit is unsupported.")
        if self.other_column and self.op not in {"equals", "not_equals"}:
            raise ValueError("Comparison columns are supported by equality checks.")
        return self


class Region(Contract):
    minimum_m: measure.Vector
    maximum_m: measure.Vector
    relation: Literal["intersects", "inside"] = "intersects"

    @model_validator(mode="after")
    def ordered(self):
        if any(low > high for low, high in zip(self.minimum_m, self.maximum_m)):
            raise ValueError("The spatial region has reversed extents.")
        return self


class Rule(Contract):
    id: store.Key
    name: store.Text
    description: store.Text | None = None
    method: Method
    enabled: bool = True
    mandatory: bool = True
    severity: Severity = "medium"
    discipline: store.Key | None = None
    category: store.Key | None = None
    source: store.SourceLocator | None = None
    requirement: store.Ref | None = None
    exception_policy: store.Text | None = None
    evidence_required: list[store.Key] = Field(default_factory=list, max_length=16)
    applicability: list[Criterion] = Field(default_factory=list, max_length=16)
    check: Criterion | None = None
    group_by: list[store.Key] = Field(default_factory=list, max_length=4)
    join_column: store.Key | None = None
    related_key: store.Key | None = None
    lookup: dict[str, Scalar] = Field(default_factory=dict, max_length=10000)
    dependency: eng.ResultId | None = None
    clearance_metric: Literal["surface", "horizontal", "vertical", "directional"] | None = None
    service_direction: measure.Vector | None = None
    region: Region | None = None
    spatial_check: Literal["within_region", "separated_from_region", "duplicate_geometry_candidate"] | None = None

    @model_validator(mode="after")
    def inputs(self):
        if self.method in {"property", "unique", "lookup", "related", "count", "source", "federation", "bounds", "clearance",
                           "clash", "quantity", "revision"} and self.check is None:
            raise ValueError("This method requires an explicit check.")
        if self.method == "related" and (not self.join_column or not self.related_key or not self.check.other_column or
                                          self.check.op not in {"equals", "not_equals"}):
            raise ValueError("Related checks require source and target join keys and a comparison column.")
        if self.method == "lookup" and (not self.lookup or not self.join_column or self.check.op not in {"equals", "not_equals"}):
            raise ValueError("Lookup rules require a supplied table, lookup key column, and an equality criterion.")
        if self.method in {"federation", "clearance", "clash", "quantity", "revision"} and not self.dependency:
            raise ValueError("Supply the captured engineering result for this rule.")
        if self.dependency and self.method not in {"federation", "clearance", "clash", "quantity", "revision"}:
            raise ValueError("This evaluator does not accept a detached engineering dependency.")
        if self.method == "clearance" and (
                self.check.op != "range" or self.check.minimum is None or self.check.maximum is not None
                or not self.check.unit or DIMENSION[self.check.unit][0] != "m" or not self.clearance_metric):
            raise ValueError("A clearance rule requires a length minimum and a declared measurement metric.")
        if self.method == "spatial" and (not self.spatial_check or
                (self.spatial_check == "duplicate_geometry_candidate") == bool(self.region)):
            raise ValueError("Supply a spatial check and the region it requires.")
        return self


class Ruleset(Contract):
    name: store.Text
    discipline: store.Key | None = None
    milestone: store.Key | None = None
    category: store.Key | None = None
    columns: list[Column] = Field(default_factory=list, max_length=32)
    rules: list[Rule] = Field(min_length=1, max_length=500)
    base: store.Ref | None = None

    @model_validator(mode="after")
    def unique_keys(self):
        for items in (self.rules, self.columns):
            keys = [item.id if isinstance(item, Rule) else item.key for item in items]
            if len(keys) != len(set(keys)):
                raise ValueError("Rule and property column identifiers must be unique.")
        return self


class RulesetChange(Contract):
    id: store.Key
    expected_version: int = Field(default=0, ge=0)
    action: Literal["save", "archive", "duplicate", "set_enabled", "import"] = "save"
    ruleset: Ruleset | None = None
    from_id: store.Ref | None = None
    path: store.FilePath | None = None
    rule_id: store.Key | None = None
    enabled: bool | None = None


class RunRequest(Contract):
    ruleset: store.Ref
    submission_revision: store.Key
    live: measure.LiveScope | None = None
    snapshot_id: eng.ResultId | None = None
    scope_filter: list[Criterion] = Field(default_factory=list, max_length=16)
    region: Region | None = None

    @model_validator(mode="after")
    def source(self):
        if (self.live is None) == (self.snapshot_id is None):
            raise ValueError("Supply one live scope or one stored model snapshot.")
        return self


class FindingFilters(Contract):
    rule_id: store.Key | None = None
    finding_id: str | None = None
    outcome: Outcome | None = None
    severity: Severity | None = None
    discipline: str | None = None
    category: str | None = None
    level: str | None = None
    source_model: str | None = None


class Comparison(Contract):
    baseline: eng.ResultId
    current: eng.ResultId
    source_pairs: list[revisions.SourcePair] = Field(default_factory=list, max_length=1024)


def read_json(path):
    from .paths import policy
    resolved = policy().resolve_file(path, create_parents=False, overwrite=True)
    with resolved.path.open("rb") as stream:
        data = stream.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise StateError("The import exceeds 8 MiB.")
    from json import loads
    return loads(data)


def write_json(path, document, overwrite=False):
    from .paths import policy
    eng.writes_allowed()
    output = policy().resolve_file(path, overwrite=overwrite)
    output.write_text(eng.encode(document))
    return output.to_json()


def ruleset_changes(project, request):
    if request is None:
        raise StateError("Supply the proposed ruleset change.")
    action, key, version = request.action, request.id, request.expected_version
    data = request.ruleset
    if action == "import":
        document = read_json(request.path)
        if document.get("schema") != "naviscoord.ruleset/1":
            raise StateError("Unsupported ruleset import schema.")
        data = Ruleset.model_validate(document["ruleset"])
    if action == "duplicate":
        if version or not request.from_id:
            raise StateError("Duplicate a specified version into a new ruleset ID.")
        data = Ruleset.model_validate(store.REGISTRY.get(project, "ruleset", request.from_id.id,
                                                        request.from_id.version)["definition"])
    if action in {"archive", "set_enabled"}:
        current = store.REGISTRY.get(project, "ruleset", key, version)
        data = Ruleset.model_validate(current["definition"])
        if action == "set_enabled":
            if request.enabled is None or not any(rule.id == request.rule_id for rule in data.rules):
                raise StateError("Specify a rule in this version and its enabled state.")
            data = data.model_copy(update={"rules": [
                rule.model_copy(update={"enabled": request.enabled}) if rule.id == request.rule_id else rule
                for rule in data.rules]})
    if data is None:
        raise StateError("Supply a ruleset definition.")
    if data.base:
        if data.base.id == key:
            raise StateError("A ruleset cannot override itself.")
        base = effective_ruleset(project, data.base)
        data = data.model_copy(update={
            "rules": list({rule.id: rule for rule in [*base.rules, *data.rules]}.values()),
            "columns": list({column.key: column for column in [*base.columns, *data.columns]}.values()),
        })
        data = Ruleset.model_validate(data.model_dump())
    return [store.change(key, version, {"name": data.name, "discipline": data.discipline, "milestone": data.milestone,
            "category": data.category, "status": "archived" if action == "archive" else "active",
            "definition": data.model_dump(mode="json")}, action)]


def effective_ruleset(project, ref):
    record = store.REGISTRY.get(project, "ruleset", ref.id, ref.version)
    if record["status"] != "active":
        raise StateError("The selected ruleset version is archived.")
    return Ruleset.model_validate(record["definition"])


def values_equal(a, b, ignore_case=False):
    if isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold() if ignore_case else a == b
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    return a == b


def is_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def is_uuid(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value.lower()
    except ValueError:
        return False


def numeric(value):
    return type(value) in (int, float) and isfinite(value)


def evaluate(test, cells):
    cell = cells.get(test.column, {"status": "unbound"})
    status, value = cell.get("status"), cell.get("raw_value")
    if status not in ABSENT | {"available", "invalid_value"} or cell.get("truncated"):
        return "indeterminate", status or "input_unavailable"
    if test.op == "exists":
        return ("fail", "missing_property") if status == "missing" else ("pass", None)
    present = status == "available" and value is not None and (not isinstance(value, str) or bool(value.strip()))
    if test.op in {"empty", "populated"}:
        return ("pass", None) if present == (test.op == "populated") else ("fail", "property_population")
    if not present:
        return "fail", status or "empty"
    expected = test.value
    if test.other_column:
        other = cells.get(test.other_column, {})
        if other.get("status") != "available" or other.get("truncated"):
            return "indeterminate", "comparison_property_unavailable"
        expected = other.get("raw_value")
    scale = 1
    if test.unit:
        unit, scale = DIMENSION[test.unit]
        if cell.get("unit_status") not in {"known", "unitless"} or cell.get("normalized_unit") != unit:
            return "indeterminate", "unit_unverified_or_incompatible"
        value = cell.get("normalized_value")
        if test.other_column:
            if other.get("unit_status") not in {"known", "unitless"} or other.get("normalized_unit") != unit:
                return "indeterminate", "comparison_unit_unverified_or_incompatible"
            expected = other.get("normalized_value")
        elif numeric(expected):
            expected *= scale
    elif test.op == "range" and cell.get("value_type") in {"length", "area", "volume", "angle"}:
        return "indeterminate", "criterion_unit_required"
    if test.op == "range":
        if not numeric(value):
            return "fail", "invalid_numeric_type"
        lower = test.minimum is None or value >= (test.minimum - test.tolerance) * scale
        upper = test.maximum is None or value <= (test.maximum + test.tolerance) * scale
        passed = lower and upper
    elif test.op in {"equals", "not_equals"}:
        equal = (abs(value - expected) <= test.tolerance * scale if numeric(value) and numeric(expected)
                 else values_equal(value, expected, test.ignore_case))
        passed = equal == (test.op == "equals")
    elif test.op in {"in", "not_in"}:
        equal = any(values_equal(value, target * scale if test.unit and numeric(target) else target, test.ignore_case)
                    for target in test.values)
        passed = equal == (test.op == "in")
    elif test.op == "type":
        passed = {"text": isinstance(value, str), "number": numeric(value), "integer": type(value) is int,
                  "bool": isinstance(value, bool), "date": is_date(value), "identifier": is_uuid(value)}[str(expected)]
    elif test.op == "glob":
        passed = isinstance(value, str) and (fnmatchcase(value.casefold(), expected.casefold()) if test.ignore_case
                                            else fnmatchcase(value, expected))
    elif test.op == "date":
        passed = is_date(value)
    elif test.op == "uuid":
        passed = is_uuid(value)
    else:
        passed = True
    return ("pass", None) if passed else ("fail", "criterion_not_met")


def native_cell(value, unit=None):
    return {"status": "available" if value is not None else "missing", "raw_value": value,
            **({"normalized_value": value, "normalized_unit": unit, "unit_status": "known"} if unit else {})}


def item_cells(row):
    return {**{key: native_cell(row.get(key)) for key in ("class_name", "display_name", "node_type", "primitive_count", "has_geometry")},
            **(row.get("properties") or {})}


def bounds_relation(region, bounds):
    low, high = bounds.get("min"), bounds.get("max")
    if low is None or high is None:
        return "unavailable"
    if all(a <= b <= c <= d for a, b, c, d in zip(region.minimum_m, low, high, region.maximum_m)):
        return "inside"
    if all(a <= d and b <= c for a, b, c, d in zip(low, region.minimum_m, high, region.maximum_m)):
        return "intersecting_bounds"
    return "disjoint"


def in_scope(request, row):
    if request.region:
        relation = bounds_relation(request.region, row.get("bounds") or {})
        if relation == "unavailable" or request.region.relation == "inside" and relation == "intersecting_bounds":
            return None
        if relation == "disjoint":
            return False
    return applicability(request.scope_filter, item_cells(row))


def applicability(tests, cells):
    statuses = {evaluate(test, cells)[0] for test in tests}
    if "fail" in statuses:
        return False
    return None if "indeterminate" in statuses else True


def geometry_population(metadata, scope, granularity):
    # A geometry census intentionally ignores non-geometry hierarchy nodes.
    # Explicit targets can instead fail to map to the requested granularity.
    if granularity == "geometry" and scope.get("kind") in {"federation", "sources"} and (
            scope.get("location", "self_and_descendants") in {"descendants", "self_and_descendants"}):
        return {**metadata, "excluded_non_geometry_nodes": metadata.get("unmapped_count", 0), "unmapped_count": 0}
    return metadata


def capture(state, project, request, ruleset, check):
    started = store.timestamp()
    if request.snapshot_id:
        source = store.result(project, request.snapshot_id, {"model_snapshot"}, allow_legacy=True)
        configured = {item["key"]: Column.model_validate(item) for item in source["evidence"].get("bindings", [])}
        rows = list(eng.STORE.rows(request.snapshot_id))
        metadata = source["evidence"]["capture"]
        scope = source["evidence"]["scope"]
        if source["evidence"].get("revision_label") not in (None, request.submission_revision):
            raise StateError("The model snapshot has a different submission revision.")
    else:
        metadata, rows = measure.live_pages(state, request.live, "engineering_inventory", check,
                                            columns=ruleset.columns, options=measure.InventoryOptions(
                                                include_internal=True, ancestor_mode="nearest"))
        configured = {item.key: item for item in ruleset.columns}
        scope = request.live.scope.model_dump(mode="json", exclude_none=True)
        metadata = geometry_population(metadata, scope, request.live.granularity)
    expected = {item.key: item for item in ruleset.columns}
    mismatches = [key for key, column in expected.items() if configured.get(key) != column]
    if mismatches:
        raise StateError("The snapshot does not use the approved bindings for: " + ", ".join(sorted(mismatches)))
    scope = {**scope, "filters": [test.model_dump(mode="json") for test in request.scope_filter],
             "region": request.region.model_dump(mode="json") if request.region else None}
    selected, uncertain = [], []
    for row in rows:
        inclusion = in_scope(request, row)
        if inclusion is True:
            selected.append(row)
        elif inclusion is None:
            uncertain.append(row)
    return metadata, scope, selected, uncertain, {"started_utc": started, "finished_utc": store.timestamp(),
                                                 "snapshot_id": request.snapshot_id, "reused_snapshot": bool(request.snapshot_id)}


DEPENDENCIES = {
    "federation": {"federation_audit", "model_census", "model_discovery"},
    "clearance": {"clearance"}, "clash": {"native_clash_results", "native_clash_snapshot", "clash_test_catalog"},
    "quantity": {"quantity_takeoff", "quantity_validation", "quantity_comparison", "native_quantity_workbook"},
    "revision": {"model_comparison"},
}


def check_rule(project, rule, rows, meta, scope, submission_revision):
    if not rule.enabled:
        return "unsupported", ["disabled"], None
    if rule.method in {"manual", "external"}:
        return "unsupported", [f"{rule.method}_verification_required"], None
    if rule.requirement:
        try:
            requirement = store.REGISTRY.get(project, "requirement", rule.requirement.id, rule.requirement.version)
            current = store.REGISTRY.get(project, "requirement", rule.requirement.id)
            approved = requirement.get("status") == "approved" and current.get("status") == "approved" and (
                current["version"] == requirement["version"])
            mapping = store.REGISTRY.get(project, "mapping", rule.requirement.id)
            approved = approved and mapping.get("status") == "approved" and (
                mapping["requirement"] == rule.requirement.model_dump() and
                mapping["rule_signatures"].get(rule.id) == store.digest(rule.model_dump(mode="json")))
        except StateError:
            approved = False
        if not approved:
            return "requires_clarification", ["requirement_or_mapping_not_approved"], None
    dependency = None
    if rule.dependency:
        try:
            dependency = store.result(project, rule.dependency, DEPENDENCIES[rule.method], allow_legacy=True)
        except StateError:
            return "unsupported", ["engineering_dependency_unavailable"], None
        evidence = dependency["evidence"]
        capture_meta = (evidence.get("current_capture") or (evidence.get("current") or {}).get("evidence", {}).get("capture")
                        or evidence.get("capture_a") or evidence.get("capture") or evidence)
        if not isinstance(capture_meta, dict) or any(not meta.get(key) or capture_meta.get(key) != meta[key]
                for key in ("target_id", "document_fingerprint", "model_revision")):
            return "requires_clarification", ["engineering_dependency_revision_mismatch"], None
        if evidence.get("submission_revision") not in (None, submission_revision):
            return "requires_clarification", ["engineering_dependency_submission_mismatch"], None
        if rule.method == "clearance":
            from math import isclose
            scale = DIMENSION[rule.check.unit][1]
            minimum, tolerance = evidence.get("required_minimum_m"), evidence.get("tolerance_m")
            if not numeric(minimum) or not numeric(tolerance) or not (
                    isclose(minimum, rule.check.minimum * scale) and isclose(tolerance, rule.check.tolerance * scale)
                    and evidence.get("metric") == rule.clearance_metric):
                return "requires_clarification", ["clearance_criteria_or_metric_mismatch"], None
            if rule.clearance_metric == "directional":
                if not rule.service_direction or not evidence.get("direction"):
                    return "partially_supported", ["service_direction_unavailable"], None
                expected = measure.unit(rule.service_direction)
                if any(not isclose(a, b, abs_tol=1e-10) for a, b in zip(expected, evidence["direction"])):
                    return "requires_clarification", ["service_direction_mismatch"], None
        if dependency["evidence_status"] == "partial":
            return "partially_supported", ["incomplete_engineering_dependency"], dependency
    problems = []
    is_item_property = rule.method in {"property", "unique", "lookup", "related"}
    columns = {key for test in [*rule.applicability, *([rule.check] if is_item_property else [])]
               for key in (test.column, test.other_column) if key}
    columns.update(rule.group_by)
    if rule.related_key:
        columns.add(rule.related_key)
    if rule.join_column:
        columns.add(rule.join_column)
    for column in sorted(columns):
        statuses = {item_cells(row).get(column, {}).get("status", "unbound") for row in rows}
        if "unbound" in statuses:
            problems.append(f"unbound_property:{column}")
        elif statuses & {"multiple_values", "unsupported_type", "access_error"}:
            problems.append(f"unavailable_property_values:{column}")
        elif statuses == {"missing"}:
            problems.append(f"property_missing_from_scope:{column}")
    if any(problem.startswith("unbound_property") for problem in problems):
        return "requires_clarification", problems, dependency
    if rule.method == "source" and (scope.get("kind") != "federation" or scope.get("visible_only")):
        problems.append("source_inventory_is_scoped")
    if rule.method == "spatial" and rule.spatial_check == "duplicate_geometry_candidate" and (
            rows and not any(row.get("geometry_signature") for row in rows)):
        problems.append("tessellation_signatures_unavailable")
    if not meta.get("exhaustive") or meta.get("unmapped_count"):
        problems.append("model_capture_incomplete")
    return ("partially_supported" if problems else "ready"), problems, dependency


def pin(state, request):
    if not request.live:
        return request
    live = measure.pin_scope(state, request.live)
    session = state.bridge.resolve_target(live.target_id)
    caps = state.bridge.capabilities(refresh=True, session=session)
    revision = caps.get("model_search_selection", {}).get("model_revision")
    if session.document_fingerprint != live.expected_document_fingerprint or not revision:
        raise StateError("The target document or model revision could not be verified.")
    if live.expected_model_revision and live.expected_model_revision != revision:
        raise StateError("The intended model revision is no longer current.")
    return request.model_copy(update={"live": live.model_copy(update={"expected_model_revision": revision})})


def item_detail(row, sources):
    if not row:
        return {}
    source = sources.get(row.get("model_index"), {})
    cells = item_cells(row)
    return {"path_id": row.get("path_id"), "model_index": row.get("model_index"),
            "source_model": source.get("name"), "source_guid": source.get("source_guid"),
            "identity": revisions.identity(row), "display_name": row.get("display_name"),
            "verified_ifc_global_ids": sorted({str(item["value"]) for item in row.get("source_identifiers", [])
                                               if item.get("kind") == "ifc_global_id" and item.get("value")})
            if row.get("identifier_status") == "checked" else [],
            "category": cells.get("category", {}).get("raw_value"),
            "discipline": cells.get("discipline", {}).get("raw_value"),
            "level": cells.get("level", {}).get("raw_value")}


def key_value(cells, key):
    cell = cells.get(key, {})
    if cell.get("status") == "available" and not cell.get("truncated"):
        value = cell.get("raw_value")
        if value is not None and (not isinstance(value, str) or value.strip()):
            return eng.encode(value)
    return None


def evaluate_rule(rule, rows, meta, scope, dependency, check):
    test = rule.check
    exhaustive = meta.get("exhaustive") and not meta.get("unmapped_count")
    if rule.method == "clearance" and dependency is None:
        for row in rows:
            yield row, "indeterminate", "service_direction_unavailable", None, "clearance"
        return
    if rule.method == "spatial":
        compatible = Counter((row.get("geometry_signature"), eng.encode(row.get("bounds"))) for row in rows
                             if row.get("geometry_signature") and row.get("bounds", {}).get("status") == "available")
        mesh_complete = exhaustive and all(row.get("geometry_signature") for row in rows)
        for row in rows:
            check("Checking spatial quality")
            applies = applicability(rule.applicability, item_cells(row))
            if applies is not True:
                yield row, "not_applicable" if applies is False else "indeterminate", "applicability", None, "spatial"
                continue
            bounds = row.get("bounds") or {}
            if rule.spatial_check == "duplicate_geometry_candidate":
                signature = row.get("geometry_signature")
                matches = compatible[signature, eng.encode(bounds)]
                outcome, reason = ("indeterminate", "mesh_evidence_unavailable") if not signature else (
                    ("indeterminate", "coincident_tessellation_candidate") if matches > 1 else
                    ("pass", None) if mesh_complete else
                    ("indeterminate", "mesh_coverage_incomplete"))
                yield row, outcome, reason, {"signature": signature, "matching_count": matches}, "tessellation_signature"
            else:
                relation = bounds_relation(rule.region, bounds)
                required = "inside" if rule.spatial_check == "within_region" else "disjoint"
                if relation in {"inside", "disjoint"} and row.get("has_geometry", True):
                    outcome, reason = ("pass", None) if relation == required else ("fail", "spatial_criterion_not_met")
                else:
                    outcome, reason = "indeterminate", "bounding_box_screening_only"
                yield row, outcome, reason, {"region": rule.region.model_dump(), "relation": relation, "bounds": bounds}, "bounding_box_screening"
        return
    if rule.method == "source":
        for source in meta.get("source_models", []):
            check("Evaluating source models")
            if scope["kind"] != "federation" and not any(row.get("model_index") == source["model_index"] for row in rows):
                continue
            cells = {key: native_cell(value) for key, value in source.items()}
            cells["source_count"] = native_cell(len(meta["source_models"]))
            if test.op == "in" and test.column == "required_sources":
                break
            if test.column == "source_count" and (not exhaustive or scope["kind"] != "federation"):
                yield None, "indeterminate", "source_inventory_incomplete", source, "source_inventory"
            else:
                outcome, reason = evaluate(test, cells)
                yield None, outcome, reason, source, "source_inventory"
            if test.column == "source_count":
                return
        else:
            if test.column != "required_sources":
                return
        known = [source.get("name") for source in meta.get("source_models", [])]
        for name in test.values or []:
            outcome = "pass" if name in known else "fail" if exhaustive and scope["kind"] == "federation" else "indeterminate"
            yield None, outcome, None if outcome == "pass" else "required_source_unverified", {"source": name}, "source_inventory"
        return
    if rule.method == "count":
        evaluated = [applicability(rule.applicability, item_cells(row)) for row in rows]
        observed = sum(state is True for state in evaluated)
        outcome, reason = evaluate(test, {test.column: native_cell(observed)})
        if not exhaustive or None in evaluated:
            outcome, reason = "indeterminate", "population_incomplete"
        yield None, outcome, reason, observed, "object_count"
        return
    if dependency:
        indexed = defaultdict(list)
        for row in eng.STORE.rows(dependency["result_id"]):
            path = row.get("first_path_id") or row.get("path_id") or (row.get("item") or {}).get("path_id")
            indexed[path].append(row)
        if rule.method == "clearance":
            for item in rows:
                check("Evaluating recorded clearances")
                applies = applicability(rule.applicability, item_cells(item))
                if applies is not True:
                    yield item, "not_applicable" if applies is False else "indeterminate", "applicability", None, "clearance"
                    continue
                evidence = indexed.get(item["path_id"], [])
                states = {row.get("clearance_status") for row in evidence}
                passed = states and states <= {"confirmed_pass"}
                outcome = "fail" if "confirmed_violation" in states else "pass" if passed and exhaustive and (
                    dependency["evidence"].get("scope_exhaustive")) else "indeterminate"
                yield item, outcome, None if outcome != "indeterminate" else "clearance_evidence_insufficient", {
                    "result_id": dependency["result_id"], "pair_count": len(evidence), "pair_states": sorted(str(x) for x in states),
                    "confirmed_sample": next((row for row in evidence if row.get("clearance_status") == "confirmed_violation"), None),
                }, "clearance"
        else:
            yield from evaluate_dependency(rule, indexed, dependency, rows, check)
        return
    counts = Counter()
    related = defaultdict(list)
    uniqueness_uncertain = False
    if rule.method in {"unique", "related"}:
        for row in rows:
            check("Indexing properties for " + rule.id)
            cells = item_cells(row)
            if rule.method == "related" and (key := key_value(cells, rule.related_key)) is not None:
                related[key].append(row)
            if rule.method == "unique":
                applies = applicability(rule.applicability, cells)
                if applies is None or applies is True and cells.get(test.column, {}).get("status") not in ABSENT | {"available"}:
                    uniqueness_uncertain = True
                if applies is True and (key := key_value(cells, test.column)) is not None:
                    counts[(tuple(key_value(cells, field) for field in rule.group_by), key)] += 1
    for row in rows:
        check("Evaluating " + rule.id)
        cells = item_cells(row)
        applies = applicability(rule.applicability, cells)
        if applies is not True:
            yield row, "not_applicable" if applies is False else "indeterminate", "applicability", None, rule.method
            continue
        observed = cells.get(test.column)
        if rule.method == "bounds":
            bounds = row.get("bounds") or {}
            cells = {key: native_cell(value, "m" if key.endswith("_m") and numeric(value) else None)
                     for key, value in bounds.items()}
            low, high = bounds.get("min"), bounds.get("max")
            if low is not None and high is not None:
                cells.update({axis: native_cell(b - a, "m") for axis, a, b in zip(("x_m", "y_m", "z_m"), low, high)})
            outcome, reason = evaluate(test, cells)
            yield row, outcome, reason, cells.get(test.column), "bounding_box_screening"
            continue
        if rule.method == "unique":
            groups = tuple(key_value(cells, field) for field in rule.group_by)
            key = key_value(cells, test.column)
            if key is None:
                outcome, reason = evaluate(test.model_copy(update={"op": "populated"}), cells)
            elif None in groups:
                outcome, reason = "indeterminate", "uniqueness_group_unavailable"
            elif counts[groups, key] > 1:
                outcome, reason = "fail", "duplicate_identifier"
            else:
                outcome, reason = ("pass", None) if exhaustive and not uniqueness_uncertain else (
                    "indeterminate", "uniqueness_scope_incomplete")
        elif rule.method == "related":
            key = key_value(cells, rule.join_column)
            candidates = related.get(key, [])
            if len(candidates) != 1 or not exhaustive:
                outcome, reason = "indeterminate", "related_element_missing_ambiguous_or_incomplete"
            else:
                target = candidates[0]
                other = item_cells(target).get(test.other_column)
                outcome, reason = evaluate(test, {**cells, test.other_column: other or {}})
                observed = {"source": observed, "related": other, "related_path_id": target["path_id"]}
        elif rule.method == "lookup":
            lookup_key = cells.get(rule.join_column, {})
            key = lookup_key.get("raw_value")
            if not isinstance(key, str) or key not in rule.lookup or key_value(cells, rule.join_column) is None:
                outcome, reason = "indeterminate", "lookup_key_unavailable"
            else:
                outcome, reason = evaluate(test.model_copy(update={"value": rule.lookup[key], "other_column": None}), cells)
        else:
            outcome, reason = evaluate(test, cells)
        yield row, outcome, reason, observed, rule.method


def evaluate_dependency(rule, indexed, manifest, rows, check):
    rule_test = rule.check
    paths = {row["path_id"]: row for row in rows}
    exhaustive = manifest["evidence_status"] == "verified" and manifest["evidence"].get("exhaustive", True)
    selected = [(paths.get(path), row) for path, evidence in indexed.items() for row in evidence if path in paths or path is None]
    if rule.method == "clash" and rule_test.column == "required_tests" and rule_test.values:
        found = {row.get("name") for _, row in selected}
        for required in rule_test.values:
            outcome = "pass" if required in found else "fail" if exhaustive else "indeterminate"
            yield None, outcome, None if outcome == "pass" else "required_clash_test_unverified", {
                "test": required, "result_id": manifest["result_id"],
            }, "native_clash_catalog"
        return
    if rule_test.column == "count":
        outcome, reason = evaluate(rule_test, {"count": native_cell(len(selected))})
        if not exhaustive:
            outcome, reason = "indeterminate", "engineering_dependency_incomplete"
        yield None, outcome, reason, {"count": len(selected), "result_id": manifest["result_id"]}, rule.method
        return
    for item, row in selected:
        check("Evaluating " + rule.method + " evidence")
        if item is not None:
            applies = applicability(rule.applicability, item_cells(item))
            if applies is not True:
                yield item, "not_applicable" if applies is False else "indeterminate", "applicability", None, rule.method
                continue
        cells = {key: native_cell(value) for key, value in row.items()}
        if rule.method == "federation" and rule_test.column == "coordinates_verified" and not (
                row.get("coordinates_verified") or row.get("reference_mismatch")):
            yield item, "indeterminate", "published_coordinate_references_unavailable", {
                "result_id": manifest["result_id"], "method": "federation_audit", "colocation": row.get("colocation_ok"),
            }, rule.method
            continue
        cursor = row
        for key in rule_test.column.split("."):
            cursor = cursor.get(key) if isinstance(cursor, dict) else None
        if cursor is not None:
            cells[rule_test.column] = native_cell(cursor)
        unit = row.get("unit")
        if isinstance(unit, str) and unit in DIMENSION and numeric(row.get("value")):
            basis, scale = DIMENSION[unit]
            cells["value"] = {"status": "available", "raw_value": row["value"],
                              "unit_status": "known", "normalized_value": row["value"] * scale, "normalized_unit": basis}
        outcome, reason = evaluate(rule_test, cells)
        if outcome == "pass" and not exhaustive:
            outcome, reason = "indeterminate", "engineering_dependency_incomplete"
        yield item, outcome, reason, {"observed": cells.get(rule_test.column), "result_id": manifest["result_id"],
                                      "row_id": row.get("guid") or row.get("change_id") or row.get("id")}, rule.method
    if not selected:
        yield None, "indeterminate", "matching_engineering_evidence_unavailable", None, rule.method


def execute(state, project, request, preflight, run_async):
    ruleset = effective_ruleset(project, request.ruleset)
    request = pin(state, request)
    if not preflight:
        eng.writes_allowed()

    def work(check):
        meta, scope, selected, uncertain, window = capture(state, project, request, ruleset, check)
        preflights = {}
        sources = {row["model_index"]: row for row in meta.get("source_models", [])}
        for rule in ruleset.rules:
            check("Resolving " + rule.id)
            ready, problems, dependency = check_rule(project, rule, selected, meta, scope, request.submission_revision)
            estimate = sum(applicability(rule.applicability, item_cells(row)) is True for row in selected)
            preflights[rule.id] = ({"rule_id": rule.id, "status": ready, "reasons": problems,
                                    "applicable_estimate": estimate, "method": rule.method}, dependency)
        evidence = {"ruleset": request.ruleset.model_dump(), "capture": meta, "scope": scope,
                    "submission_revision": request.submission_revision, "capture_window": window,
                    "scoped_element_count": len(selected), "unresolved_scope_count": len(uncertain),
                    "preflight": [entry for entry, _ in preflights.values()]}
        if preflight:
            return {**evidence, "status": "preflight", "project_id": project}
        results = []
        summaries = {}
        cancelled = False
        for index, rule in enumerate(ruleset.rules):
            resolved, dependency = preflights[rule.id]
            entry = summaries[rule.id] = {**resolved, "signature": store.digest(rule.model_dump(mode="json")),
                "requirement": rule.requirement.model_dump() if rule.requirement else None, "mandatory": rule.mandatory,
                "outcomes": dict.fromkeys(("pass", "fail", "indeterminate", "not_applicable", "not_evaluated"), 0)}
            count = entry["outcomes"]
            if cancelled or resolved["status"] in {"unsupported", "requires_clarification"}:
                count["not_evaluated"] = 1
                append_finding(results, rule, sources, None, "not_evaluated", "cancelled" if cancelled else
                               resolved["reasons"], None, rule.method)
                continue
            try:
                check("Evaluating rules", done=index, total=len(ruleset.rules))
                def rule_check(note):
                    check(note, done=index, total=len(ruleset.rules))
                for row, outcome, reason, observed, method in evaluate_rule(rule, selected, meta, scope, dependency, rule_check):
                    count[outcome] += 1
                    append_finding(results, rule, sources, row, outcome, reason, observed, method)
                for row in uncertain:
                    count["indeterminate"] += 1
                    append_finding(results, rule, sources, row, "indeterminate", "scope_unresolved", None, rule.method)
            except eng.Cancelled:
                cancelled = True
                count["not_evaluated"] += 1
                append_finding(results, rule, sources, None, "not_evaluated", "evaluation_cancelled", None, rule.method)
            if not sum(count.values()):
                count["not_applicable" if meta.get("exhaustive") else "not_evaluated"] += 1
            entry["evaluated_count"] = sum(count[key] for key in ("pass", "fail", "indeterminate"))
            entry["applicable_count"] = (resolved["applicable_estimate"] if rule.method in {
                "property", "unique", "lookup", "related", "spatial", "bounds", "clearance"} else
                count["pass"] + count["fail"] + count["indeterminate"])
            entry["coverage_complete"] = bool(meta.get("exhaustive") and not meta.get("unmapped_count") and not uncertain
                                               and not count["not_evaluated"] and not count["indeterminate"])
        totals = Counter()
        for summary in summaries.values():
            totals.update(summary["outcomes"])
        evidence.update(rules=summaries, outcomes=dict(totals), cancelled=cancelled,
                        evaluated_count=sum(row.get("evaluated_count", 0) for row in summaries.values()),
                        applicable_count=sum(row.get("applicable_count", 0) for row in summaries.values()),
                        limitations=["Model-dependent evidence describes the captured revision and time window.",
                                     "Bounding boxes screen spatial and dimensional candidates."])
        partial = cancelled or any(not entry.get("coverage_complete") for entry in summaries.values())
        return store.create_result(project, "validation_run", evidence, results, status="partial" if partial else "verified")

    return eng.JOBS.submit("validation_preflight" if preflight else "validation_run", work) if run_async else work(
        lambda note, **progress: None)


def append_finding(results, rule, sources, row, outcome, reason, observed, method):
    item = item_detail(row, sources)
    record = {"kind": "validation_finding", "rule_id": rule.id, "rule_name": rule.name, "severity": rule.severity,
              "outcome": outcome, "status": outcome, "reason": reason, "observed": observed, "method": method,
              "expected": rule.check.model_dump(mode="json", exclude_none=True) if rule.check else None,
              "requirement": rule.requirement.model_dump() if rule.requirement else None,
              "source": rule.source.model_dump() if rule.source else None,
              **item}
    record["discipline"] = item.get("discipline") or rule.discipline
    record["category"] = item.get("category") or rule.category
    record["finding_id"] = store.digest([rule.id, item.get("path_id"), method, len(results)])[:32]
    results.append(record)


def query(state, project, result_id, filters, limit, cursor, publish_result_ref):
    if not result_id:
        runs = store.results(project, KINDS)
        return store.page(runs, [project, [run["result_id"] for run in runs]], limit, cursor)
    manifest = store.result(project, result_id, KINDS)
    selected = filters.model_dump(exclude_none=True) if filters else {}
    def matches(row):
        return store.matches(row, selected)
    page = eng.STORE.page(result_id, manifest["kind"], limit, cursor, selected, matches)
    if "error" in page:
        return page
    if publish_result_ref and manifest["kind"] == "validation_run":
        capture = manifest["evidence"]["capture"]
        page["live_membership"] = revisions.publish_references(
            state, capture, (row.get("path_id") for row in eng.STORE.rows(result_id) if matches(row)))
    return page


def compare(project, request, run_async):
    eng.writes_allowed()
    before = store.result(project, request.baseline, {"validation_run"})
    current = store.result(project, request.current, {"validation_run"})
    left, right = before["evidence"], current["evidence"]
    pairs, missing_left, missing_right = revisions.match_sources(before, current, request.source_pairs)
    left_sources = {a: i for i, (a, _, _, _) in enumerate(pairs)}
    right_sources = {b: i for i, (_, b, _, _) in enumerate(pairs)}

    def index(manifest, sources, check):
        indexed, unknown = defaultdict(list), []
        for row in eng.STORE.rows(manifest["result_id"]):
            check("Matching validation evidence")
            identity = row.get("identity")
            if identity and row.get("model_index") in sources:
                indexed[row["rule_id"], sources[row["model_index"]], eng.encode(identity)].append(row)
            elif row.get("path_id") is None:
                aggregate = row.get("observed")
                source = (aggregate.get("source") or aggregate.get("source_guid")) if isinstance(aggregate, dict) else None
                indexed[row["rule_id"], None, source].append(row)
            else:
                unknown.append(row)
        return indexed, unknown

    def work(check):
        a, a_unknown = index(before, left_sources, check)
        b, b_unknown = index(current, right_sources, check)
        rows = [{"status": "unmatched", "baseline": row, "current": None} for row in a_unknown]
        rows.extend({"status": "unmatched", "baseline": None, "current": row} for row in b_unknown)
        issue_links = defaultdict(list)
        for issue in store.REGISTRY.current(project, "issue"):
            for finding in issue.get("findings", []):
                if finding["result_id"] == request.baseline:
                    issue_links[finding["finding_id"]].append(issue["id"])
        scope_changed = left["scope"] != right["scope"]
        model_changed = left["capture"]["model_revision"] != right["capture"]["model_revision"]
        for key in sorted(a.keys() | b.keys(), key=str):
            check("Comparing validation findings")
            aa, bb = a.get(key, []), b.get(key, [])
            rule_id = key[0]
            if len(aa) > 1 or len(bb) > 1:
                rows.append({"status": "ambiguous", "rule_id": rule_id, "baseline_count": len(aa), "current_count": len(bb)})
                continue
            old, new = (aa or [None])[0], (bb or [None])[0]
            ls, rs = left["rules"].get(rule_id, {}), right["rules"].get(rule_id, {})
            changed = ls.get("signature") != rs.get("signature")
            status = comparison_label(old, new, changed or scope_changed, rs.get("coverage_complete"),
                                      ls.get("coverage_complete"), key[1] is not None)
            rows.append({"status": status, "rule_id": rule_id, "baseline": old, "current": new,
                         "rule_changed": changed, "scope_changed": scope_changed, "model_changed": model_changed,
                         "attribution": "undetermined" if sum((changed, scope_changed, model_changed)) > 1 else
                         "rule" if changed else "scope" if scope_changed else "model" if model_changed else "same_inputs",
                         "issues_to_reinspect": issue_links.get(old["finding_id"], []) if old else []})
        coverage = {key: {"baseline": left["rules"].get(key, {}).get("outcomes"),
                          "current": right["rules"].get(key, {}).get("outcomes")}
                    for key in sorted(left["rules"].keys() | right["rules"].keys())}
        return store.create_result(project, "validation_comparison", {
            "baseline": request.baseline, "current": request.current, "submission_revision": right["submission_revision"],
            "unmapped_baseline_sources": missing_left, "unmapped_current_sources": missing_right,
            "coverage": coverage, "counts": dict(Counter(row["status"] for row in rows)),
        }, rows, status="partial" if missing_left or missing_right or any(row["status"] in {"ambiguous", "unmatched"}
                                                                         for row in rows) else "verified")

    return eng.JOBS.submit("validation_compare", work) if run_async else work(lambda note: None)


def comparison_label(old, new, changed, right_complete, left_complete, identity):
    a, b = (old or {}).get("outcome"), (new or {}).get("outcome")
    if changed:
        return "changed_evaluation_basis"
    if a == "pass" and b == "fail":
        return "regression"
    if b == "fail":
        return "persistent_failure" if a == "fail" else "new_failure" if a or left_complete else "coverage_changed"
    if a == "fail" and b == "pass":
        return "resolved_failure"
    if a in {"pass", "fail"} and b == "indeterminate":
        return "became_indeterminate"
    if new is None and identity and right_complete:
        return "removed_from_scope"
    return "unchanged" if a == b else "coverage_changed"


def get_finding(project, result_id, finding_id):
    manifest = store.result(project, result_id, {"validation_run"})
    finding = next((row for row in eng.STORE.rows(result_id) if row["finding_id"] == finding_id), None)
    if finding is None:
        raise StateError("The requested validation finding does not exist in the run.")
    return manifest, finding
