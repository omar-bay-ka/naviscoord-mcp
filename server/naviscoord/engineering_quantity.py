"""Engineering takeoffs from typed live properties and explicit quantity definitions."""

from __future__ import annotations

import json
import threading
import time
from collections import Counter, defaultdict
from math import fsum, isfinite
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, FiniteFloat, model_validator

from .engineering_measure import InventoryOptions, LiveScope, SCALE, live_pages, pin_scope, wait_capture
from .engineering_mesh import mesh_metrics, registered_geometry
from .engineering_results import JOBS, STORE, ResultId, encode, invalid, portable, writes_allowed
from .engineering_revisions import attach_live_references, cell_value, identity, publish_references
from .interrogation_tools import Column, Scope
from .model_tools import Granularity, PropertyBinding
from .paths import policy
from .section_tools import Contract, Name
from .state import StateError

PROFILE_SCHEMA = "naviscoord.quantity-profile/1"
MAX_PROFILE_BYTES = 2 * 1024 * 1024

# Unit dimensions are (length exponent, mass exponent). Count is dimensionless.
UNITS = {"1": ((0, 0), 1), "kg": ((0, 1), 1), "g": ((0, 1), 0.001), "lb": ((0, 1), 0.45359237),
         "t": ((0, 1), 1000), **{name: ((1, 0), scale) for name, scale in SCALE.items()},
         **{f"{name}{degree}": ((degree, 0), scale**degree)
            for name, scale in SCALE.items() for degree in (2, 3)}}


class QuantityExpression(Contract):
    operator: Literal["add", "subtract", "multiply", "divide"]
    left: Name
    right: Name


class Quantity(Contract):
    key: Name
    method: Literal["count", "published", "calculated", "geometry"]
    unit: Name
    additive: bool
    property_keys: Annotated[list[Name], Field(max_length=8)] = Field(default_factory=list)
    expression: QuantityExpression | None = None
    geometry_metric: Literal["surface_area", "volume", "perimeter", "line_length"] | None = None
    required: bool = True
    allow_negative: bool = False


class QuantityProfile(Contract):
    name: Name
    scope: Scope | None = None
    granularity: Granularity = "engineering_object"
    columns: Annotated[list[Column], Field(max_length=32)] = Field(default_factory=list)
    quantities: Annotated[list[Quantity], Field(min_length=1, max_length=32)]
    group_by: Annotated[list[Name], Field(max_length=8)] = Field(default_factory=list)
    hierarchy_policy: Literal["prefer_children", "allow_explicit_overlaps"] = "prefer_children"
    catalog_bindings: dict[Name, dict[Name, Name]] = Field(default_factory=dict)
    source_property_bindings: dict[Name, dict[Name, PropertyBinding]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_quantities(self):
        columns = {column.key for column in self.columns}
        scope = self.scope
        if scope and (scope.kind not in {"federation", "sources", "saved_sets"}
                      or scope.model_indices or scope.sets and any(getattr(ref, "guid", None) for ref in scope.sets)):
            raise ValueError("Stored profiles need a portable scope. Supply live paths or selection to the takeoff.")
        if len(columns) != len(self.columns) or len(set(self.group_by)) != len(self.group_by):
            raise ValueError("Quantity property keys and grouping fields must be unique.")
        if any(column.model_bindings for column in self.columns):
            raise ValueError("Stored quantity profiles bind source-specific properties by source GUID.")
        if any(set(overrides) - columns for overrides in self.source_property_bindings.values()):
            raise ValueError("Source property overrides need projected column keys.")
        if set(self.group_by) - (columns | {"source_model"}):
            raise ValueError("Grouping fields need projected property columns.")
        if set(self.catalog_bindings) - set(self.group_by):
            raise ValueError("Catalog mappings need a matching grouping field.")
        dimensions = {}
        for quantity in self.quantities:
            if quantity.key in dimensions or quantity.unit not in UNITS:
                raise ValueError("Quantity keys must be unique and target units must be supported.")
            dimension = UNITS[quantity.unit][0]
            if quantity.method == "count" and dimension != (0, 0):
                raise ValueError("Count uses the dimensionless unit '1'.")
            if quantity.method == "published" and (not quantity.property_keys or set(quantity.property_keys) - columns):
                raise ValueError("Published quantities need a projected property key.")
            if quantity.method != "published" and quantity.property_keys:
                raise ValueError("Property keys apply to published quantities.")
            if quantity.method != "calculated" and quantity.expression is not None:
                raise ValueError("Expressions apply to calculated quantities.")
            if (quantity.method == "geometry") != (quantity.geometry_metric is not None):
                raise ValueError("A geometry quantity needs an explicit geometric measurement.")
            if quantity.geometry_metric:
                expected = ({"surface_area": 2, "volume": 3, "perimeter": 1, "line_length": 1}[quantity.geometry_metric], 0)
                if dimension != expected:
                    raise ValueError("Geometry quantities must use units of the measured dimension.")
            if quantity.method == "calculated":
                expression = quantity.expression
                if expression is None or expression.left not in dimensions or expression.right not in dimensions:
                    raise ValueError("Expressions can use quantities defined earlier in the profile.")
                a, b = dimensions[expression.left], dimensions[expression.right]
                if expression.operator in {"add", "subtract"}:
                    valid = a == b == dimension
                else:
                    sign = 1 if expression.operator == "multiply" else -1
                    valid = tuple(x + sign * y for x, y in zip(a, b)) == dimension
                if not valid:
                    raise ValueError("Expression dimensions do not match the declared target unit.")
            dimensions[quantity.key] = dimension
        return self


class ProfileRequest(Contract):
    operation: Literal["list", "read", "create", "update", "duplicate", "delete", "import", "export"]
    profile_id: ResultId | None = None
    expected_revision: Annotated[int, Field(ge=1)] | None = None
    profile: QuantityProfile | None = None
    name: Name | None = None
    path: Name | None = None
    overwrite: bool = False


class QuantityFilters(Contract):
    row_kind: Literal["group", "contribution", "missing", "excluded"] | None = None
    quantity: Name | None = None
    groups: dict[Name, Name] = Field(default_factory=dict)
    path_id: Name | None = None


_pending: dict[str, tuple[float, ProfileRequest]] = {}
_profile_lock = threading.Lock()


def profile_db(connection):
    connection.execute("CREATE TABLE IF NOT EXISTS quantity_profiles "
                       "(id TEXT PRIMARY KEY, revision INTEGER NOT NULL, data TEXT NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS quantity_profile_history "
                       "(id TEXT NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(id, revision))")


def stored_profile(connection, profile_id, revision=None):
    if revision is None:
        record = connection.execute("SELECT revision, data FROM quantity_profiles WHERE id=?", (profile_id,)).fetchone()
    else:
        record = connection.execute(
            "SELECT revision, data FROM quantity_profile_history WHERE id=? AND revision=?", (profile_id, revision)
        ).fetchone()
    if record is None:
        raise StateError("The requested quantity profile revision does not exist.")
    version, data = record
    return {"profile_id": profile_id, "revision": version, "profile": json.loads(data)}


def validate_profile_request(request):
    op = request.operation
    required = {
        "list": (), "read": ("profile_id",), "create": ("profile",), "update": ("profile_id", "expected_revision", "profile"),
        "duplicate": ("profile_id", "expected_revision", "name"), "delete": ("profile_id", "expected_revision"),
        "import": ("path",), "export": ("profile_id", "expected_revision", "path"),
    }[op]
    if any(getattr(request, field) is None for field in required):
        raise StateError("This profile operation requires " + ", ".join(required) + ".")
    allowed = set(required) | ({"name"} if op == "import" else set())
    fields = {"profile_id", "expected_revision", "profile", "name", "path"}
    if any(getattr(request, field) is not None for field in fields - allowed) or request.overwrite and op != "export":
        raise StateError("The request contains fields unrelated to the profile operation.")


def manage_profile(request, dry_run, plan_id, limit, offset):
    if plan_id is not None:
        if dry_run or request is not None:
            return invalid("Apply a quantity profile plan with only its plan ID.")
        with _profile_lock:
            pending = _pending.pop(plan_id, None)
        if pending is None or pending[0] < time.monotonic():
            return {"error": "plan_stale", "detail": "Preview the profile operation again."}
        request = pending[1]
    elif not dry_run:
        return invalid("Preview the profile operation before applying it.")
    if request is None:
        return invalid("Supply a quantity profile request.")
    validate_profile_request(request)
    with STORE.connect() as connection:
        profile_db(connection)
        op = request.operation
        if op == "list":
            records = connection.execute("SELECT id, revision, data FROM quantity_profiles ORDER BY id LIMIT ? OFFSET ?",
                                         (limit + 1, offset)).fetchall()
            return {"profiles": [{"profile_id": key, "revision": revision, "name": json.loads(data)["name"]}
                                 for key, revision, data in records[:limit]],
                    "next_offset": offset + limit if len(records) > limit else None}
        if op == "read":
            return stored_profile(connection, request.profile_id)
        writes_allowed()
        if not dry_run:
            connection.execute("BEGIN IMMEDIATE")
        current = stored_profile(connection, request.profile_id) if request.profile_id else None
        if current is not None and current["revision"] != request.expected_revision:
            return {"error": "profile_revision_changed", "revision": current["revision"]}
        profile = request.profile
        if op == "import":
            if dry_run:
                path = policy().resolve_file(request.path, overwrite=True, create_parents=False).path
                with path.open("rb") as stream:
                    raw = stream.read(MAX_PROFILE_BYTES + 1)
                if len(raw) > MAX_PROFILE_BYTES:
                    raise StateError("The quantity profile file exceeds the input limit.")
                data = json.loads(raw)
                if not isinstance(data, dict) or data.get("schema") != PROFILE_SCHEMA:
                    raise StateError("Unsupported quantity profile format.")
                profile = QuantityProfile.model_validate(data.get("profile"))
                if request.name:
                    profile = profile.model_copy(update={"name": request.name})
                request = ProfileRequest(operation="create", profile=profile)
        elif op == "duplicate":
            profile = QuantityProfile.model_validate({**current["profile"], "name": request.name})
        elif op == "export":
            output = policy().resolve_file(request.path, overwrite=request.overwrite, create_parents=False)
            if not dry_run:
                output.write_text(encode({"schema": PROFILE_SCHEMA, **current}))
                return output.to_json()
        if dry_run:
            with _profile_lock:
                token = uuid4().hex
                if len(_pending) >= 64:
                    _pending.pop(next(iter(_pending)))
                _pending[token] = (time.monotonic() + 600, request)
            return {"status": "preview", "operation": op, "plan_id": token, "current": current,
                    "profile": profile.model_dump(mode="json") if profile else None}
        if op == "delete":
            connection.execute("DELETE FROM quantity_profiles WHERE id=?", (request.profile_id,))
            return {"status": "completed", "profile_id": request.profile_id, "deleted": True}
        key = request.profile_id if op == "update" else uuid4().hex
        revision = current["revision"] + 1 if op == "update" else 1
        data = profile.model_dump(mode="json")
        connection.execute("INSERT OR REPLACE INTO quantity_profiles VALUES (?, ?, ?)", (key, revision, encode(data)))
        connection.execute("INSERT INTO quantity_profile_history VALUES (?, ?, ?)", (key, revision, encode(data)))
        return {"status": "completed", "profile_id": key, "revision": revision, "profile": data}


def measure_value(item, quantity, values, geometric_values=None):
    dimension, target_factor = UNITS[quantity.unit]
    method = quantity.method
    if method == "count":
        return 1.0, None, None
    if method == "geometry":
        value = (geometric_values or {}).get(quantity.geometry_metric, {})
        if value.get("status") != "available":
            return None, "unreliable_geometry", value
        return value["value"], None, value
    if method == "published":
        failure = "missing_property"
        for key in quantity.property_keys:
            cell = item["properties"].get(key, {})
            if cell.get("status") != "available":
                if cell.get("status") in {"multiple_values", "ambiguous_binding", "access_error"}:
                    failure = cell["status"]
                continue
            value, unit_name = cell.get("normalized_value"), cell.get("normalized_unit")
            if type(value) not in {int, float} or not isfinite(value):
                failure = "non_numeric_or_unknown_unit"
                continue
            if unit_name not in UNITS or UNITS[unit_name][0] != dimension:
                failure = "incompatible_unit"
                continue
            scaled = value * UNITS[unit_name][1]
            if not isfinite(scaled / target_factor) or not quantity.allow_negative and scaled < 0:
                failure = "invalid_quantity_value"
                continue
            return scaled, None, {"property_key": key, "cell": cell}
        return None, failure, None
    expression = quantity.expression
    left, right = values.get(expression.left), values.get(expression.right)
    if left is None or right is None:
        return None, "missing_expression_input", None
    if expression.operator == "add":
        total = left + right
    elif expression.operator == "subtract":
        total = left - right
    elif expression.operator == "multiply":
        total = left * right
    elif right == 0:
        return None, "zero_divisor", None
    else:
        total = left / right
    if not isfinite(total / target_factor) or not quantity.allow_negative and total < 0:
        return None, "invalid_quantity_value", None
    return total, None, expression.model_dump(mode="json")


def takeoff(state, profile_id, revision, target, run_async):
    with STORE.connect() as connection:
        profile_db(connection)
        definition = stored_profile(connection, profile_id, revision)
    profile = QuantityProfile.model_validate(definition["profile"])
    if target is None:
        if profile.scope is None:
            return invalid("Supply a takeoff scope or store a portable scope in the profile.")
        target = LiveScope(scope=profile.scope, granularity=profile.granularity)
    if target.granularity != profile.granularity:
        return invalid("The takeoff scope granularity must match the profile's counting granularity.")
    target = pin_scope(state, target)

    def work(check):
        geometry_types = sorted({item.geometry_metric for item in profile.quantities if item.geometry_metric})
        projection = profile.columns
        operand = target
        if profile.source_property_bindings:
            catalog_scope = target.model_copy(update={"scope": Scope(kind="federation", location="self"), "granularity": "source_root"})
            catalog, _ = live_pages(state, catalog_scope, "engineering_inventory", check)
            by_guid = defaultdict(list)
            for source in catalog["source_models"]:
                by_guid[source.get("source_guid")].append(source["model_index"])
            if any(len(by_guid[guid]) != 1 for guid in profile.source_property_bindings):
                raise StateError("A profile's source binding does not uniquely match the live federation.")
            projection = [column.model_copy(update={"model_bindings": {
                str(by_guid[guid][0]): overrides[column.key] for guid, overrides in profile.source_property_bindings.items()
                if column.key in overrides
            } or None}) for column in profile.columns]
            operand = target.model_copy(update={"target_id": catalog["target_id"],
                                                 "expected_document_fingerprint": catalog["document_fingerprint"],
                                                 "expected_model_revision": catalog["model_revision"]})
        provenance, items = live_pages(state, operand, "engineering_inventory", check, columns=projection,
                                       options=InventoryOptions(include_internal=True, ancestor_mode="nearest",
                                                                include_primitives=bool(geometry_types)))
        sources = {source["model_index"]: source for source in provenance["source_models"]}
        paths = {item["path_id"] for item in items}
        parents = {"/".join(parts[:size]) for path in paths if (parts := path.split("/"))
                   for size in range(1, len(parts)) if "/".join(parts[:size]) in paths}
        rows, values_by_group = [], defaultdict(list)
        counts = Counter()
        for item in items:
            check("Evaluating takeoff contributions")
            path = item["path_id"]
            source = sources[item["model_index"]]
            ref = {"path_id": path, "source_guid": source.get("source_guid"), "authoring_id": identity(item)}
            groups = {}
            unmapped = []
            for field in profile.group_by:
                value = source["name"] if field == "source_model" else cell_value(item["properties"].get(field, {}))
                catalog = profile.catalog_bindings.get(field)
                if catalog is not None:
                    value = catalog.get(str(value))
                if value is None:
                    unmapped.append(field)
                groups[field] = value
            if path in parents and profile.hierarchy_policy == "prefer_children":
                rows.append({"kind": "excluded", "reason": "overlapping_parent", "item": ref, "groups": groups})
                counts["excluded"] += 1
                continue
            evaluated = {}
            geometric_values = None
            if geometry_types:
                shapes, reason = registered_geometry(item)
                geometric_values = mesh_metrics(shapes, geometry_types, [], check) if shapes else {
                    metric: {"status": "unsupported", "reason": reason} for metric in geometry_types
                }
            for quantity in profile.quantities:
                si, reason, evidence = measure_value(item, quantity, evaluated, geometric_values)
                evaluated[quantity.key] = si
                value = si / UNITS[quantity.unit][1] if si is not None else None
                kind = "missing" if reason else "contribution"
                counts[kind] += 1
                rows.append({"kind": kind, "item": ref, "groups": groups, "quantity": quantity.key,
                             "value": value, "unit": quantity.unit, "method": quantity.method,
                             "required": quantity.required, "reason": reason, "provenance": evidence,
                             "unmapped_fields": unmapped, "overlapping_parent": path in parents})
                if value is not None:
                    values_by_group[(encode(groups), quantity.key)].append(value)
        totals = {}
        for (group, key), values in sorted(values_by_group.items()):
            quantity = next(quantity for quantity in profile.quantities if quantity.key == key)
            rows.append({"kind": "group", "groups": json.loads(group), "quantity": key, "unit": quantity.unit,
                         "total": fsum(values) if quantity.additive else None, "contribution_count": len(values),
                         "additive": quantity.additive})
        for quantity in profile.quantities:
            subtotals = [row["total"] for row in rows if row["kind"] == "group" and row["quantity"] == quantity.key
                         and row["total"] is not None]
            totals[quantity.key] = {"unit": quantity.unit, "value": fsum(subtotals) if subtotals else None}
        check("Publishing quantity takeoff")
        evidence = {"profile": definition, "scope": target.scope.model_dump(mode="json", exclude_none=True),
                    "capture": provenance, "totals": totals, "coverage": dict(counts)}
        incomplete = not provenance["exhaustive"] or any(row.get("unmapped_fields") or row["kind"] == "missing"
                                                         for row in rows)
        return STORE.create("quantity_takeoff", evidence, rows,
                            status="partial" if incomplete else "approximate" if geometry_types else "verified")

    return JOBS.submit("quantity_takeoff", work) if run_async else work(lambda note: None)


def query(state, result_id, filters, limit, cursor, publish_result_ref=False):
    values = (filters or QuantityFilters()).model_dump(mode="json")

    def matches(row):
        return ((values["row_kind"] is None or row.get("kind") == values["row_kind"])
                and (values["quantity"] is None or row.get("quantity") == values["quantity"])
                and (values["path_id"] is None or (row.get("item") or {}).get("path_id") == values["path_id"])
                and all(row.get("groups", {}).get(key) == value for key, value in values["groups"].items()))
    result = STORE.page(result_id, "quantity_takeoff", limit, cursor, values, matches)
    if "error" not in result:
        capture = result["evidence"]["capture"]
        attach_live_references(state, result, "item", capture)
        if publish_result_ref:
            paths = ((row.get("item") or {}).get("path_id") for row in STORE.rows(result_id) if matches(row))
            result["live_membership"] = publish_references(state, capture, paths)
    return result


def validate(result_id):
    takeoff_result = STORE.manifest(result_id, "quantity_takeoff")
    evidence = takeoff_result["evidence"]
    seen = set()
    findings = []
    if not evidence["capture"].get("exhaustive") or evidence["capture"].get("unmapped_count"):
        findings.append({"code": "incomplete_scope"})
    for row in STORE.rows(result_id):
        item = row.get("item")
        if row["kind"] == "group":
            if not row["additive"]:
                findings.append({"code": "non_additive_total_unavailable", "groups": row["groups"], "quantity": row["quantity"]})
            continue
        key = (item["path_id"], row.get("quantity"))
        if key in seen:
            findings.append({"code": "duplicate_contribution", "row": row})
        seen.add(key)
        if row.get("reason"):
            findings.append({"code": row["reason"], "row": row})
        if row.get("unmapped_fields"):
            findings.append({"code": "unmapped_classification", "row": row})
        if row.get("overlapping_parent"):
            findings.append({"code": "parent_child_overlap", "row": row})
    manifest = STORE.create("quantity_validation", {"takeoff_id": result_id, "capture": evidence["capture"],
                            "findings_by_code": dict(Counter(row["code"] for row in findings))}, findings)
    return {**manifest, "rows": findings[:20]}


class TakeoffSource(Contract):
    result_id: ResultId | None = None
    path: Name | None = None


def compare(baseline: TakeoffSource, current: TakeoffSource):
    previous, old_rows = portable(baseline.result_id, baseline.path, "quantity_takeoff")
    latest, new_rows = portable(current.result_id, current.path, "quantity_takeoff")
    a, b = previous["evidence"], latest["evidence"]
    definition_a, definition_b = a["profile"]["profile"], b["profile"]["profile"]
    contract_keys = ("granularity", "quantities", "group_by", "hierarchy_policy")
    if a["scope"] != b["scope"] or any(definition_a[key] != definition_b[key] for key in contract_keys):
        return {"error": "incompatible_takeoffs", "detail": "Scope, quantity definitions, grouping or counting policy changed."}
    if a["scope"].get("kind") in {"paths", "result", "current_selection", "saved_sets"} and (
            a["capture"].get("document_fingerprint") != b["capture"].get("document_fingerprint")
            or a["capture"].get("model_revision") != b["capture"].get("model_revision")):
        return {"error": "incompatible_takeoffs", "detail": "The dynamic or session-scoped memberships lack verified cross-revision correspondence."}
    source_ids = lambda evidence: sorted(item.get("source_guid") or "" for item in evidence["capture"]["source_models"])
    ids_a, ids_b = source_ids(a), source_ids(b)
    if not ids_a or "" in ids_a or ids_a != ids_b or len(ids_a) != len(set(ids_a)):
        return {"error": "incompatible_takeoffs", "detail": "Source model correspondence is unverified."}
    old, new = list(old_rows), list(new_rows)
    profile_changed = any(definition_a.get(key) != definition_b.get(key) for key in
                          ("columns", "catalog_bindings", "source_property_bindings"))

    def deltas(previous, current):
        if previous is None or current is None:
            return {"previous": previous, "current": current, "delta": None, "percent": None}
        difference = current - previous
        return {"previous": previous, "current": current, "delta": difference,
                "percent": 100 * difference / previous if previous else None}

    groups = [{(row["quantity"], encode(row["groups"])): row for row in collection if row["kind"] == "group"}
              for collection in (old, new)]
    rows = []
    for key in sorted(groups[0].keys() | groups[1].keys()):
        before, after = [group.get(key, {}).get("total") for group in groups]
        rows.append({"kind": "group_difference", "quantity": key[0], "groups": json.loads(key[1]),
                     **deltas(before, after)})
    if not profile_changed:
        contributions = []
        missing_identity = False
        for collection in (old, new):
            matches = defaultdict(list)
            for row in collection:
                item = row.get("item", {})
                if row["kind"] in {"contribution", "missing"} and item.get("source_guid") and item.get("authoring_id"):
                    matches[(item["source_guid"], tuple(item["authoring_id"]), row["quantity"])].append(row)
                elif row["kind"] in {"contribution", "missing"}:
                    missing_identity = True
            contributions.append(matches)
        complete = (not missing_identity and all(evidence["capture"].get("exhaustive")
                     and not evidence["capture"].get("unmapped_count") for evidence in (a, b)))
        for key in sorted(contributions[0].keys() | contributions[1].keys()):
            left, right = (items.get(key, []) for items in contributions)
            if len(left) == len(right) == 1 and left[0]["value"] != right[0]["value"]:
                rows.append({"kind": "contribution_difference", "previous_row": left[0], "current_row": right[0],
                             **deltas(left[0]["value"], right[0]["value"])})
            elif len(left) > 1 or len(right) > 1:
                rows.append({"kind": "ambiguous_contribution", "identity": key, "baseline_candidates": len(left),
                             "current_candidates": len(right)})
            elif complete and len(left) + len(right) == 1:
                if left and left[0]["value"] is not None:
                    rows.append({"kind": "removed_contribution", "previous_row": left[0], "current_row": None,
                                 **deltas(left[0]["value"], 0)})
                elif right and right[0]["value"] is not None:
                    rows.append({"kind": "added_contribution", "previous_row": None, "current_row": right[0],
                                 **deltas(0, right[0]["value"])})
    evidence = {"baseline_takeoff_id": previous["result_id"], "current_takeoff_id": latest["result_id"],
                "baseline_capture": a["capture"], "current_capture": b["capture"],
                "profile_changed": profile_changed, "attribution": "undetermined" if profile_changed else "common_profile",
                "totals": {key: {"unit": total["unit"], **deltas(total["value"], b["totals"][key]["value"])}
                           for key, total in a["totals"].items()}}
    return {**STORE.create("quantity_comparison", evidence, rows, status="partial"), "rows": rows[:20]}


WorkbookOperation = Literal["summary", "items", "resources", "objects"]


def workbook(state, operation, row_id, result_id, cursor, limit, run_async):
    if result_id is not None:
        return STORE.page(result_id, "native_quantity_workbook", limit, cursor, {}, lambda row: True)
    if cursor:
        return invalid("Supply the workbook result ID when resuming a page.")
    if operation == "summary" and row_id is not None:
        return invalid("Select the native item, resource or object table for a row lookup.")
    bridge = state.bridge
    session = bridge.resolve(for_mutation=True)
    route = "engineering/workbook"
    bridge.require(route, session=session)
    if not bridge.capabilities(session=session).get("native_quantification", {}).get("read_only_workbook"):
        return {"error": "workbook_unsupported", "detail": "Native workbook reads are available on verified Manage 2026 builds."}
    body = {"operation": operation, "expected_document_fingerprint": session.document_fingerprint}
    if row_id is not None:
        body["row_id"] = row_id

    def work(check):
        job = bridge.submit_job(route, body, target_id=session.target_id, session=session)
        if "error" in job:
            return job
        data = wait_capture(bridge, session, job["job_id"], check)
        rows = data.pop("rows")
        result = STORE.create("native_quantity_workbook", {**data, "target_id": session.target_id}, rows,
                              status="verified" if data["exhaustive"] else "partial")
        return STORE.page(result["result_id"], "native_quantity_workbook", limit, None, {}, lambda row: True)

    return JOBS.submit("quantification_workbook", work) if run_async else work(lambda note: None)
