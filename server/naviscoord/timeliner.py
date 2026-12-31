"""Versioned TimeLiner captures, managed schedule sources, and schedule analysis."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter, defaultdict
from datetime import date, datetime, time, timezone
from hashlib import sha256
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, FiniteFloat

from . import engineering_results as eng
from . import quality_store as store
from .engineering_clash import Guid
from .engineering_measure import InventoryOptions, LiveScope, live_pages, wait_capture
from .engineering_revisions import cell_value, identity
from .interrogation_tools import Column
from .project_management import input_policy
from .section_tools import Contract, Name
from .state import StateError

READ = "timeliner/read"
WRITE = "timeliner/write"
SNAPSHOT = "timeliner_schedule"
RESULT = "timeliner_analysis"
SOURCE = "timeliner_source"
BINDINGS = "timeliner_bindings"
DATE_FIELDS = ("planned_start", "planned_end", "actual_start", "actual_end")
COST_FIELDS = ("material_cost", "labor_cost", "equipment_cost", "subcontractor_cost")
ACTUAL_COST_FIELDS = tuple("actual_" + key for key in COST_FIELDS)
CLASS_FIELDS = ("wbs", "discipline", "level", "zone", "work_package")
MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_TASKS = 50_000


class Filters(Contract):
    task_id: Name | None = None
    activity_id: Name | None = None
    parent_id: Name | None = None
    name_contains: Name | None = None
    task_type: Name | None = None
    wbs: Name | None = None
    discipline: Name | None = None
    level: Name | None = None
    zone: Name | None = None
    work_package: Name | None = None
    active: bool | None = None
    attached_item: Name | None = None
    missing_attachment: bool | None = None
    missing_cost: bool | None = None
    minimum_delay_days: FiniteFloat | None = None
    date_basis: Literal["planned", "actual"] = "planned"
    start: Name | None = None
    end: Name | None = None
    time_zone: Name | None = None


class TaskFields(Contract):
    name: Name | None = None
    task_type: Name | None = None
    active: bool | None = None
    planned_start: Name | None = None
    planned_end: Name | None = None
    actual_start: Name | None = None
    actual_end: Name | None = None
    material_cost: FiniteFloat | None = None
    labor_cost: FiniteFloat | None = None
    equipment_cost: FiniteFloat | None = None
    subcontractor_cost: FiniteFloat | None = None


class TaskChange(Contract):
    operation: Literal["create", "update", "duplicate", "move", "delete"]
    task_id: Name | None = None
    parent_id: Name | None = None
    fields: TaskFields | None = None


class AttachmentChange(Contract):
    task_id: Name
    attachment_mode: Literal["replace", "extend", "remove", "clear"] = "replace"
    attachment_kind: Literal["items", "sets", "current_selection"] = "items"
    item_paths: list[Name] = Field(default_factory=list, max_length=5000)
    set_ids: list[Guid] = Field(default_factory=list, max_length=64)
    mapping_review: bool = False


class StyleStatus(Contract):
    mode: Literal["None", "Default", "Hidden", "UserAppearance"]
    appearance: Name | None = None


class StyleChange(Contract):
    operation: Literal["appearance_upsert", "appearance_delete", "type_upsert", "type_delete"]
    name: Name
    color_rgb: tuple[FiniteFloat, FiniteFloat, FiniteFloat] | None = None
    transparency: Annotated[FiniteFloat, Field(ge=0, le=1)] | None = None
    initial: StyleStatus | None = None
    ongoing: StyleStatus | None = None
    completed: StyleStatus | None = None
    early: StyleStatus | None = None
    late: StyleStatus | None = None


class MappingRule(Contract):
    task_field: Literal["activity_id", "wbs", "discipline", "level", "zone", "work_package", "task_type",
                        "user1", "user2", "user3", "user4", "user5", "user6", "user7", "user8", "user9", "user10"]
    item_property: Column


class BindingAnalysis(Contract):
    schedule_id: eng.ResultId
    live: LiveScope
    rules: list[MappingRule] = Field(default_factory=list, max_length=12)
    allow_many: bool = False
    source_pairs: dict[Guid, Guid] = Field(default_factory=dict, max_length=200)


class WriteScope(Contract):
    target_id: Name
    expected_document_fingerprint: Name
    expected_model_revision: Name
    expected_schedule_revision: Name


class Approval(Contract):
    proposal_id: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    approval_summary: Annotated[str, Field(min_length=1, max_length=131072)]


class SourceSpec(Contract):
    source_id: store.Key
    name: Name
    path: store.FilePath
    format: Literal["csv", "json"]
    field_map: dict[str, Name] = Field(min_length=2, max_length=28)
    time_zone: Name
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    expected_version: int = Field(default=0, ge=0)


class DatePatch(Contract):
    task_id: Name
    fields: TaskFields


class AnalysisRequest(Contract):
    operation: Literal["validate", "evaluate", "compare", "costs"]
    schedule_id: eng.ResultId
    baseline_id: eng.ResultId | None = None
    changes: list[DatePatch] = Field(default_factory=list, max_length=1000)
    basis: Literal["planned", "actual", "comparison"] = "planned"
    time_zone: Name | None = None
    start: Name | None = None
    end: Name | None = None
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    group_by: Literal["activity", "wbs", "discipline", "zone", "work_package", "month"] = "activity"
    quantity_result_id: eng.ResultId | None = None


def zone(name):
    if name is None:
        return None
    if name in {"UTC", "Etc/UTC", "GMT"}:
        return timezone.utc
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise StateError("Provide an installed IANA time zone, such as UTC.") from error


def instant(value, local_zone):
    if not value:
        return None
    try:
        moment = (datetime.combine(date.fromisoformat(value), time.min) if len(value) == 10 else
                  datetime.fromisoformat(value.replace("Z", "+00:00")))
    except (TypeError, ValueError) as error:
        raise StateError(f"Invalid ISO schedule date: {value}.") from error
    if moment.tzinfo is not None:
        return moment.astimezone(timezone.utc)
    if local_zone is None:
        raise StateError("Supply a project time zone for dates and local date-times.")
    earlier = moment.replace(tzinfo=local_zone, fold=0)
    later = moment.replace(tzinfo=local_zone, fold=1)
    if earlier.utcoffset() != later.utcoffset():
        raise StateError("Use an explicit UTC offset for an ambiguous or skipped local time.")
    return earlier.astimezone(timezone.utc)


def capture(state, check, *, target_id=None, attachments=False):
    bridge = state.bridge
    session = bridge.resolve_target(target_id) if target_id else bridge.resolve()
    bridge.require(READ, session=session)
    body = {"expected_document_fingerprint": session.document_fingerprint,
            "include_attachments": attachments, "limit": 50 if attachments else 200}
    rows = []
    metadata = None
    while True:
        check("Capturing TimeLiner tasks")
        job = bridge.submit_job(READ, body, target_id=session.target_id, session=session)
        if "error" in job:
            raise StateError(job.get("detail", "TimeLiner capture was refused."))
        reply = wait_capture(bridge, session, job["job_id"], check)
        rows.extend(reply["rows"])
        if len(rows) > MAX_TASKS:
            raise StateError("The schedule exceeded the task capture budget.")
        if metadata is None:
            metadata = {key: value for key, value in reply.items() if key not in {"rows", "next_offset"}}
            metadata["target_id"] = session.target_id
        if metadata["sets_revision"] != reply["sets_revision"]:
            raise StateError("A saved-set definition changed during TimeLiner capture.")
        if reply["next_offset"] is None:
            break
        body.update(offset=reply["next_offset"], expected_model_revision=metadata["model_revision"],
                    expected_schedule_revision=metadata["schedule_revision"])
    metadata["attachments_resolved"] = attachments
    return metadata, rows


def summary(metadata, rows):
    dates = {key: sorted(row[key] for row in rows if row.get(key)) for key in DATE_FIELDS}
    return {**metadata, "captured_task_count": len(rows),
            "root_task_count": sum(not row.get("parent_id") for row in rows),
            "date_coverage": {key: {"count": len(values), "first": values[0] if values else None,
                                    "last": values[-1] if values else None} for key, values in dates.items()},
            "attachment_kinds": dict(Counter(row.get("attachment_kind", "none") for row in rows)),
            "cost_coverage": {key: sum(row.get(key) is not None for row in rows) for key in COST_FIELDS}}


def get_state(state, project, operation, target_id, attachments, run_async):
    def work(check):
        metadata, rows = capture(state, check, target_id=target_id, attachments=attachments)
        report = summary(metadata, rows)
        if operation == "capture":
            manifest = store.create_result(project, SNAPSHOT, metadata, rows)
            report["result_id"] = manifest["result_id"]
        return report

    return eng.JOBS.submit("timeliner_capture", work) if run_async else work(lambda note: None)


def load_schedule(project, result_id):
    manifest = store.result(project, result_id, {SNAPSHOT})
    return manifest["evidence"], list(eng.STORE.rows(result_id))


def task_matches(row, filters, local_zone):
    for key in ("activity_id", "task_type", "parent_id", "active", *CLASS_FIELDS):
        if filters[key] is not None and filters[key] != row.get(key):
            return False
    if filters["task_id"] and row.get("id") != filters["task_id"]:
        return False
    if filters["name_contains"] and filters["name_contains"].casefold() not in (row.get("name") or "").casefold():
        return False
    if filters["attached_item"]:
        selected = filters["attached_item"]
        if not any(selected == path or selected.startswith(path + "/") for path in row.get("item_paths", [])):
            return False
    if filters["missing_attachment"] is not None:
        missing = row.get("attachment_kind", "none") == "none"
        if missing != filters["missing_attachment"]:
            return False
    if filters["missing_cost"] is not None and filters["missing_cost"] != all(row.get(key) is None for key in COST_FIELDS):
        return False
    if filters["minimum_delay_days"] is not None:
        actual, planned = (instant(row.get(field), local_zone) for field in ("actual_end", "planned_end"))
        if actual is None or planned is None or (actual - planned).total_seconds() / 86400 < filters["minimum_delay_days"]:
            return False
    if filters["start"] or filters["end"]:
        first = instant(row.get(f"{filters['date_basis']}_start"), local_zone)
        last = instant(row.get(f"{filters['date_basis']}_end"), local_zone)
        start, end = (instant(filters[field], local_zone) for field in ("start", "end"))
        if first is None or last is None or (start and last < start) or (end and first > end):
            return False
    return True


def query(state, project, target_id, filters, result_id, limit, cursor, run_async):
    selected = (filters or Filters()).model_dump()

    def page(result, cursor_value):
        metadata = store.result(project, result, {SNAPSHOT})["evidence"]
        local_zone = zone(selected["time_zone"] or metadata.get("time_zone"))
        return eng.STORE.page(result, SNAPSHOT, limit, cursor_value, selected,
                              lambda row: task_matches(row, selected, local_zone))

    if result_id:
        return page(result_id, cursor)
    if cursor:
        return eng.invalid("Continue with the result ID from the first task query.")

    def work(check):
        metadata, rows = capture(state, check, target_id=target_id, attachments=bool(selected["attached_item"]))
        manifest = store.create_result(project, SNAPSHOT, metadata, rows)
        return page(manifest["result_id"], None)

    return eng.JOBS.submit("timeliner_query", work) if run_async else work(lambda note: None)


def read_source(spec):
    local_zone = zone(spec.time_zone)
    allowed = {"activity_id", "parent_activity_id", "name", "task_type", "active", "predecessor_ids",
               *DATE_FIELDS, *COST_FIELDS, *ACTUAL_COST_FIELDS, *CLASS_FIELDS}
    if not {"activity_id", "name"}.issubset(spec.field_map) or set(spec.field_map) - allowed:
        raise StateError("Map activity_id and name and use supported schedule field names.")
    path = input_policy().resolve_file(spec.path, overwrite=True, create_parents=False).path
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_SOURCE_BYTES + 1)
        if len(raw) > MAX_SOURCE_BYTES:
            raise StateError("The schedule input exceeds 16 MiB.")
        decoded = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(decoded, newline="")) if spec.format == "csv" else None
        values = list(reader) if reader else json.loads(decoded)
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        raise StateError(f"The schedule source could not be read: {error}.") from error
    if reader is not None and (not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or
                               set(spec.field_map.values()) - set(reader.fieldnames)):
        raise StateError("The CSV has duplicate headers or missing mapped fields.")
    if not isinstance(values, list) or len(values) > MAX_TASKS or any(not isinstance(row, dict) for row in values):
        raise StateError("The source must contain a bounded array of task records.")
    ids = set()
    rows = []
    for value in values:
        row = {key: value.get(field) for key, field in spec.field_map.items()}
        row = {key: item.strip() if isinstance(item, str) else item for key, item in row.items()}
        activity = row.get("activity_id")
        if not isinstance(activity, str) or not activity or not isinstance(row.get("name"), str) or not row["name"]:
            raise StateError("Each task needs a populated text activity ID and name.")
        if activity in ids:
            raise StateError(f"Duplicate source activity ID: {activity}.")
        ids.add(activity)
        for key in DATE_FIELDS:
            if row.get(key):
                if not isinstance(row[key], str):
                    raise StateError(f"Use an ISO text date for {key} on activity {activity}.")
                instant(row[key], local_zone)
        for key in (*COST_FIELDS, *ACTUAL_COST_FIELDS):
            if row.get(key) in ("", None):
                row[key] = None
            else:
                try:
                    row[key] = float(row[key])
                    eng.encode(row[key])
                except (ValueError, TypeError) as error:
                    raise StateError(f"Invalid {key} for activity {activity}.") from error
        active = str(row.get("active", True)).lower()
        if active not in {"true", "false", "1", "0"}:
            raise StateError(f"Invalid active flag for activity {activity}.")
        row.update(id=activity, parent_id=row.pop("parent_activity_id", None) or None,
                   active=active in {"true", "1"}, attachment_kind="none", source_name=spec.source_id)
        predecessors = row.get("predecessor_ids") or []
        if isinstance(predecessors, str):
            predecessors = [part.strip() for part in predecessors.split(",") if part.strip()]
        if not isinstance(predecessors, list) or any(not isinstance(part, str) or not part for part in predecessors):
            raise StateError(f"Use explicit predecessor activity IDs for {activity}.")
        row["predecessor_ids"] = predecessors
        rows.append(row)
    failures = [finding for finding in validate(rows, local_zone, None) if finding["severity"] == "error"]
    if failures:
        raise StateError(f"The schedule contains an invalid {failures[0]['code']} at task {failures[0]['task_id']}.")
    return sha256(raw).hexdigest(), rows


def manage_source(state, project, mode, source_id, spec, plan_id, scope, approval):
    if mode == "list":
        return {"managed_sources": store.REGISTRY.current(project, SOURCE)}
    if mode == "inspect":
        if source_id is None:
            raise StateError("Specify the managed source ID.")
        return store.REGISTRY.get(project, SOURCE, source_id)
    eng.writes_allowed()
    if mode == "preview_remove":
        if not source_id:
            raise StateError("Select a managed source to archive.")
        source = store.REGISTRY.get(project, SOURCE, source_id)
        if source.get("archived"):
            raise StateError("The managed source is already archived.")
        session, fingerprint = approval_target(state, scope)
        binding = store.digest([session.target_id, fingerprint, scope.model_dump(), source_id, source["version"]])
        record = {key: value for key, value in source.items() if key not in {"id", "version", "project_id", "updated_at", "action"}}
        record["archived"] = True
        change = store.change(source_id, source["version"], record, "archive")
        staged = store.REGISTRY.preview(project, SOURCE, [change], scope=binding)
        summary = eng.encode({"plan_id": staged["plan_id"], "binding": binding, "record": record,
                              "archive_version": source["version"], "native_task_effect": "none"})
        return {**staged, "status": "planned", "approval_summary": summary, "proposal_id": store.digest(summary)}
    if mode == "preview":
        if spec is None:
            raise StateError("Supply the source and field map to preview import.")
        digest, rows = read_source(spec)
        current = next((row for row in store.REGISTRY.current(project, SOURCE) if row["id"] == spec.source_id), None)
        old = {}
        if current:
            _, prior = load_schedule(project, current["schedule_id"])
            old = {row["id"]: row for row in prior}
        new = {row["id"]: row for row in rows}
        changes = {"added": sorted(new.keys() - old.keys()), "removed": sorted(old.keys() - new.keys()),
                   "modified": sorted(key for key in new.keys() & old.keys() if new[key] != old[key])}
        manifest = store.create_result(project, SNAPSHOT, {"time_zone": spec.time_zone, "currency": spec.currency,
                                       "source_id": spec.source_id, "source_sha256": digest, "source_kind": "managed"}, rows)
        record = {**spec.model_dump(exclude={"expected_version"}), "schedule_id": manifest["result_id"], "sha256": digest}
        session, fingerprint = approval_target(state, scope)
        binding = store.digest([session.target_id, fingerprint, scope.model_dump(), changes, digest])
        change = store.change(spec.source_id, spec.expected_version, record, "sync")
        staged = store.REGISTRY.preview(project, SOURCE, [change], scope=binding)
        approval_summary = eng.encode({"plan_id": staged["plan_id"], "binding": binding, "record": record,
                                       "counts": {key: len(items) for key, items in changes.items()},
                                       "sample": {key: items[:50] for key, items in changes.items()}})
        return {**staged, "status": "planned", "diff_counts": {key: len(items) for key, items in changes.items()},
                "diff_sample": {key: items[:50] for key, items in changes.items()}, "binding": binding,
                "approval_summary": approval_summary, "proposal_id": store.digest(approval_summary)}
    if scope is None or approval is None or not plan_id:
        raise StateError("Supply the source preview plan, scope, and exact approval summary.")
    if store.digest(approval.approval_summary) != approval.proposal_id:
        raise StateError("The source approval summary was modified.")
    try:
        summary_record = json.loads(approval.approval_summary)
    except ValueError as error:
        raise StateError("Use the original import approval summary.") from error
    if not isinstance(summary_record, dict) or summary_record.get("plan_id") != plan_id or not {"binding", "record"} <= summary_record.keys():
        raise StateError("The decision refers to another schedule source plan.")
    session, fingerprint = approval_target(state, scope)
    if mode in {"request_approval", "read_approval"}:
        return remote_approval(state, project, session, fingerprint, approval, mode == "request_approval")
    read = remote_approval(state, project, session, fingerprint, approval, False)
    if (read.get("decision") or {}).get("decision") != "approve":
        raise StateError("Approve the exact import preview in the NavisCoord Review dialog.")
    record = summary_record["record"]
    current = next((row for row in store.REGISTRY.current(project, SOURCE) if row["id"] == record["source_id"]), None)
    if summary_record.get("archive_version"):
        binding = store.digest([session.target_id, fingerprint, scope.model_dump(), record["source_id"],
                               summary_record["archive_version"]])
        if binding != summary_record["binding"]:
            raise StateError("The archive preview belongs to a different scope.")
        return store.REGISTRY.apply(project, SOURCE, plan_id, scope=binding)
    if current and current["schedule_id"] == record["schedule_id"]:
        return store.REGISTRY.apply(project, SOURCE, plan_id, scope=summary_record["binding"])
    _, old = load_schedule(project, current["schedule_id"]) if current else ({}, [])
    _, new = load_schedule(project, record["schedule_id"])
    before, after = ({row["id"]: row for row in rows} for rows in (old, new))
    changes = {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
               "modified": sorted(key for key in before.keys() & after.keys() if before[key] != after[key])}
    digest, _ = read_source(SourceSpec.model_validate({key: value for key, value in record.items()
                                                       if key not in {"schedule_id", "sha256"}}))
    if store.digest([session.target_id, fingerprint, scope.model_dump(), changes, digest]) != summary_record["binding"]:
        raise StateError("The source file, scope, or previous schedule changed. Preview again.")
    return store.REGISTRY.apply(project, SOURCE, plan_id, scope=summary_record["binding"])


def approval_target(state, scope):
    if scope is None:
        raise StateError("Supply the pinned session, document, model, and schedule revisions.")
    session = state.bridge.resolve_target(scope.target_id)
    fingerprint = state.require_mutable(scope.expected_document_fingerprint, session=session)
    return session, fingerprint


def remote_approval(state, project, session, fingerprint, approval, stage):
    payload = {"proposal_id": approval.proposal_id, "target_id": session.target_id,
               "expected_document_fingerprint": fingerprint}
    if stage:
        payload.update(project_id=project, record_kind="project_change", purpose="approve", summary=approval.approval_summary)
    else:
        payload["expected_summary"] = approval.approval_summary
    return state.bridge.review_approval(session, payload, stage=stage)


def native_change(state, project, mode, scope, request, plan_id, approval, idempotency_key):
    session, fingerprint = approval_target(state, scope)
    if mode in {"request_approval", "read_approval"}:
        if approval is None:
            return eng.invalid("Supply the approval ID and summary from the preview.")
        return remote_approval(state, project, session, fingerprint, approval, mode == "request_approval")
    state.bridge.require(WRITE, session=session)
    body = {**scope.model_dump(), "project_id": project, "dry_run": mode == "preview"}
    if mode == "preview":
        if request is None:
            return eng.invalid("Supply a task or attachment change to preview.")
        body["request"] = request
    else:
        if not plan_id or not idempotency_key:
            return eng.invalid("Apply with the preview plan ID and idempotency key.")
        body.update(plan_id=plan_id, idempotency_key=idempotency_key)
    return state.bridge.call(WRITE, body, session=session, mutating=True)


def publish_source(state, project, scope, source_id, mode, plan_id, approval, idempotency_key):
    request = None
    if mode == "preview":
        if source_id is None:
            raise StateError("Select an approved managed source to publish into native TimeLiner.")
        source = store.REGISTRY.get(project, SOURCE, source_id)
        if source.get("archived"):
            raise StateError("Synchronize the source before publishing a new native copy.")
        _, rows = load_schedule(project, source["schedule_id"])
        local_zone = zone(source["time_zone"])
        if len(rows) > 1000:
            raise StateError("Publish at most 1,000 activities in one native subtree.")
        tasks = []
        for row in rows:
            fields = {key: row[key] for key in ("name", "task_type", "active", *COST_FIELDS)
                      if row.get(key) is not None}
            for key in DATE_FIELDS:
                value = row.get(key)
                fields[key] = instant(value, local_zone).isoformat().replace("+00:00", "Z") if value else None
            tasks.append({"activity_id": row["id"], "parent_activity_id": row["parent_id"],
                          "fields": fields, "wbs": str(row.get("wbs") or "")})
        request = {"operation": "publish_source", "source_id": source_id,
                   "source_name": source["name"], "source_result": source["schedule_id"], "tasks": tasks}
    return native_change(state, project, mode, scope, request, plan_id, approval, idempotency_key)


def binding_analysis(state, project, request, result_id, limit, cursor, run_async):
    if result_id:
        store.result(project, result_id, {BINDINGS})
        return eng.STORE.page(result_id, BINDINGS, limit, cursor, {}, lambda row: True)
    if request is None or cursor:
        return eng.invalid("Supply a schedule and live model scope, or a retained binding result.")
    rules = request.rules
    columns = [rule.item_property for rule in rules]
    if len({column.key for column in columns}) != len(columns):
        raise StateError("Use distinct property projection keys for each mapping rule.")
    if len(request.source_pairs) != len(set(request.source_pairs.values())):
        raise StateError("Pair old and new source GUIDs one-to-one.")

    def work(check):
        metadata, tasks = load_schedule(project, request.schedule_id)
        live, items = live_pages(state, request.live, "engineering_inventory", check, columns=columns,
                                 options=InventoryOptions(include_internal=True, ancestor_mode="nearest"))
        if not live.get("exhaustive") or live.get("unmapped_count"):
            raise StateError("Capture a complete model scope before proposing attachments.")
        sources = {row["model_index"]: row for row in live["source_models"]}
        candidate_lookup = defaultdict(list)
        for item in items:
            check("Reading mapping candidates")
            if rules:
                values = tuple(cell_value(item["properties"].get(column.key, {})) for column in columns)
                if any(value is None for value in values):
                    continue
                key = tuple(str(value).strip() for value in values)
            else:
                source = sources[item["model_index"]].get("source_guid")
                authoring = identity(item)
                if not source or not authoring:
                    continue
                key = source, authoring
            candidate_lookup[key].append(item["path_id"])
        result = []
        for task in tasks:
            check("Proposing task attachments")
            if rules:
                values = []
                for rule in rules:
                    name = rule.task_field
                    if name.startswith("user"):
                        fields = task.get("user_fields") or [None] * 10
                        values.append(fields[int(name[4:]) - 1])
                    else:
                        values.append(task.get(name))
                paths = [] if any(value in (None, "") for value in values) else candidate_lookup[
                    tuple(str(value).strip() for value in values)]
                state_value = ("missing" if not paths else "ambiguous" if len(paths) > 1 and not request.allow_many else "proposed")
                result.append({"task_id": task.get("id"), "activity_id": task.get("activity_id"), "status": state_value,
                               "candidate_count": len(paths), "item_paths": paths[:250]})
            else:
                for old in task.get("item_identities", []):
                    authoring, source = identity(old), old.get("source_guid")
                    source = request.source_pairs.get(source, source)
                    paths = candidate_lookup[(source, authoring)] if source and authoring else []
                    state_value = ("unverified" if not source or not authoring else "missing" if not paths else
                                   "ambiguous" if len(paths) > 1 else "resolved")
                    result.append({"task_id": task.get("id"), "activity_id": task.get("activity_id"), "status": state_value,
                                   "previous_path": old["path_id"], "candidate_count": len(paths), "item_paths": paths[:250]})
        if not rules and not metadata.get("attachments_resolved"):
            raise StateError("Rebinding requires a baseline captured with attachment identities.")
        manifest = store.create_result(project, BINDINGS, {"schedule_id": request.schedule_id, "live": live,
            "counts": dict(Counter(row["status"] for row in result)), "method": "property" if rules else "source_authoring_id"}, result)
        return eng.STORE.page(manifest["result_id"], BINDINGS, limit, None, {}, lambda row: True)

    return eng.JOBS.submit("timeliner_attachment_mapping", work) if run_async else work(lambda note: None)


def validate(rows, local_zone, check, task_types=None):
    by_id = {row["id"]: row for row in rows if row.get("id")}
    counts = Counter((row.get("source_name"), row.get("activity_id")) for row in rows if row.get("activity_id"))
    findings = []
    ancestry = {}
    attachments = defaultdict(list)
    for row in rows:
        if check:
            check("Validating schedule")
        task = row.get("id")
        problems = []
        if not task:
            problems.append(("task_identity", "error"))
        if row.get("parent_id") and row["parent_id"] not in by_id:
            problems.append(("parent_id", "error"))
        trail = set()
        parent = task
        while parent in by_id and parent not in ancestry and parent not in trail:
            trail.add(parent)
            parent = by_id[parent].get("parent_id")
        cycle = parent in trail or ancestry.get(parent, False)
        ancestry.update({key: cycle for key in trail})
        if cycle:
            problems.append(("hierarchy_cycle", "error"))
        if counts[(row.get("source_name"), row.get("activity_id"))] > 1:
            problems.append(("duplicate_activity_id", "error"))
        for basis in ("planned", "actual"):
            first, last = (row.get(f"{basis}_{edge}") for edge in ("start", "end"))
            if not first or not last:
                problems.append((f"missing_{basis}_dates", "warning"))
                continue
            if local_zone is None and not check:
                continue
            try:
                if instant(first, local_zone) > instant(last, local_zone):
                    problems.append((f"invalid_{basis}_dates", "error"))
            except StateError:
                problems.append((f"unresolved_{basis}_dates", "review"))
        if not row.get("active", True):
            problems.append(("inactive_task", "warning"))
        if not row.get("task_type") and not row.get("source_root"):
            problems.append(("missing_task_type", "warning"))
        if task_types and row.get("task_type") and row["task_type"] not in task_types:
            problems.append(("unknown_task_type", "error"))
        if not row.get("child_count") and row.get("attachment_kind", "none") == "none":
            problems.append(("missing_attachment", "warning"))
        if row.get("unresolved_set_count") or row.get("unresolved_item_count"):
            problems.append(("broken_attachment", "error"))
        if row.get("attachment_kind") in {"search", "sets"} and row.get("item_paths") == []:
            problems.append(("empty_dynamic_attachment", "warning"))
        if row.get("attachments_exhaustive") is False:
            problems.append(("attachment_coverage", "review"))
        if all(row.get(key) is None for key in COST_FIELDS):
            problems.append(("missing_cost", "warning"))
        elif any(row.get(key) is None for key in COST_FIELDS):
            problems.append(("incomplete_cost", "warning"))
        if check and local_zone:
            try:
                first, last = (instant(row.get(key), local_zone) for key in ("planned_start", "planned_end"))
                if first and last and first < last and row.get("active", True):
                    for path in set(row.get("item_paths", [])):
                        attachments[path].append((first, last, task))
                for predecessor in row.get("predecessor_ids", []):
                    if predecessor == task or predecessor not in by_id:
                        problems.append(("unresolved_predecessor", "error"))
                        continue
                    finish = instant(by_id[predecessor].get("planned_end"), local_zone)
                    if finish and first and finish > first:
                        problems.append(("finish_to_start_violation", "error"))
            except StateError:
                pass
        for code, severity in problems:
            findings.append({"task_id": task, "activity_id": row.get("activity_id"), "name": row.get("name"),
                             "code": code, "severity": severity, "item_paths": row.get("item_paths", [])})
    for path, intervals in attachments.items():
        latest = None
        for first, last, task in sorted(intervals, key=lambda item: (item[0], item[1], item[2] or "")):
            check("Checking overlapping task attachments")
            if latest and latest[0] > first and latest[1] != task:
                findings.append({"task_id": task, "other_task_id": latest[1], "code": "overlapping_assignment",
                                 "severity": "review", "item_paths": [path]})
            if latest is None or last > latest[0]:
                latest = last, task
    return findings


def phase(start, finish, when):
    if start is None or finish is None or start > finish:
        return "unknown"
    if when < start:
        return "not_started"
    if when < finish:
        return "in_progress"
    return "completed"


def basis_state(row, basis, local_zone, start, end):
    if not row.get("active", True) or row.get(f"{basis}_enabled", True) is False:
        return {"state": "excluded", "overlaps_interval": False}
    first, last = (instant(row.get(f"{basis}_{edge}"), local_zone) for edge in ("start", "end"))
    initial, final = phase(first, last, start), phase(first, last, end)
    overlap = None if initial == "unknown" else (
        start <= first <= end if first == last else first <= end and last > start)
    task_type = (row.get("task_type") or "").casefold()
    if final in {"excluded", "unknown"} or task_type not in {"construct", "demolish", "temporary"}:
        visible = None
    elif task_type == "construct":
        visible = final in {"in_progress", "completed"}
    elif task_type == "demolish":
        visible = final != "completed"
    else:
        visible = final == "in_progress"
    return {"state": final, "state_at_start": initial, "overlaps_interval": overlap, "scheduled_visibility": visible}


def variance(row, local_zone):
    planned, actual = (instant(row.get(key), local_zone) for key in ("planned_end", "actual_end"))
    return None if planned is None or actual is None else (actual - planned).total_seconds() / 86400


def compare_schedules(previous, current, check):
    def index(rows):
        result = {}
        for row in rows:
            activity = row.get("activity_id")
            key = (row.get("source_name"), activity or row.get("id"))
            if not key[1] or key in result:
                raise StateError("Resolve missing or duplicate task identities before comparing these schedules.")
            result[key] = row
        return result

    before, after = index(previous), index(current)
    comparable = ("name", "parent_id", "task_type", "active", "attachment_kind", "set_ids", "item_paths",
                  *DATE_FIELDS, *COST_FIELDS, *CLASS_FIELDS)
    for key in sorted(before.keys() | after.keys(), key=lambda value: (value[0] or "", value[1])):
        check("Comparing schedule versions")
        a, b = before.get(key), after.get(key)
        changes = [field for field in comparable if a is None or b is None or a.get(field) != b.get(field)]
        if changes:
            yield {"source_name": key[0], "activity_id": key[1], "before": a, "after": b,
                   "change": "added" if a is None else "removed" if b is None else "modified", "fields": changes}


def cost_rows(rows, request, local_zone, start, end, check, basis="planned"):
    parents = {row.get("parent_id") for row in rows if row.get("parent_id")}
    groups = {}
    for row in rows:
        check("Aggregating scheduled costs")
        if row.get("id") in parents or row.get("child_count") or row.get("source_root") or not row.get("active", True):
            continue
        finish = None
        if start or end or request.group_by == "month":
            finish = instant(row.get(f"{basis}_end"), local_zone)
            if (start and (not finish or finish < start)) or (end and (not finish or finish > end)):
                continue
        group = ((row.get("activity_id") or row.get("id")) if request.group_by == "activity" else
                 finish.astimezone(local_zone).strftime("%Y-%m") if request.group_by == "month" and finish else
                 row.get(request.group_by))
        group = group or "unmapped"
        currency = request.currency
        result = groups.setdefault(group, {"group": group, "currency": currency, "basis": basis, "task_count": 0,
                                            "known": defaultdict(float), "missing": Counter(), "paths": set()})
        result["task_count"] += 1
        result["paths"].update(row.get("item_paths", []))
        for field in COST_FIELDS:
            observed = row.get(field if basis == "planned" else "actual_" + field)
            if observed is None:
                result["missing"][field] += 1
            elif currency:
                result["known"][field] += observed
    for result in groups.values():
        missing = dict(result.pop("missing"))
        known = dict(result.pop("known"))
        paths = sorted(result.pop("paths"))
        yield {**result, "known_costs": known, "missing_components": missing, "item_paths": paths,
               "derived_total": sum(known.values()) if known and not missing else None,
               "known_subtotal": sum(known.values()) if known else None}


def quantity_join(project, result_id, metadata, evaluated):
    from .engineering_measure import same_revision

    quantity = store.result(project, result_id, {"quantity_takeoff"}, allow_legacy=True)
    capture_data = quantity["evidence"].get("capture", {})
    if not metadata.get("target_id") or not same_revision(metadata, capture_data):
        raise StateError("The quantity takeoff must use the same target, document, and model revision.")
    needed = {path for row in evaluated for path in row.get("item_paths", [])}
    by_path = defaultdict(list)
    for row in eng.STORE.rows(result_id):
        path = (row.get("item") or {}).get("path_id")
        if not path or row.get("value") is None:
            continue
        while path:
            if path in needed:
                by_path[path].append(row)
            path = path.rpartition("/")[0]
    profile = {item["key"]: item for item in quantity["evidence"]["profile"].get("quantities", [])}

    def totals(contributions):
        grouped = defaultdict(float)
        for (_, key, unit), value in contributions.items():
            if profile.get(key, {}).get("additive", False):
                grouped[(key, unit)] += value
        return [{"quantity": key, "unit": unit, "value": value} for (key, unit), value in sorted(grouped.items())]

    unique = {}
    for row in evaluated:
        paths = set(row.get("item_paths", []))
        row["quantity_coverage"] = {"paths": len(paths), "covered": len(paths & by_path.keys())}
        contributions = {(entry["item"]["path_id"], entry["quantity"], entry["unit"]): entry["value"]
                         for path in paths for entry in by_path[path]}
        row["quantities"] = totals(contributions)
        unique.update(contributions)
    return {"unique_attached_paths": len(needed), "unique_covered_paths": len(needed & by_path.keys()),
            "unique_quantities": totals(unique)}


def analyze(project, request, result_id, limit, cursor, run_async):
    if result_id:
        store.result(project, result_id, {RESULT})
        return eng.STORE.page(result_id, RESULT, limit, cursor, {}, lambda row: True)
    if request is None or cursor:
        return eng.invalid("Supply an analysis request or continue with an existing result ID.")

    def work(check):
        metadata, rows = load_schedule(project, request.schedule_id)
        local_zone = zone(request.time_zone or metadata.get("time_zone"))
        start, end = (instant(value, local_zone) for value in (request.start, request.end))
        if start and end and end < start:
            raise StateError("The end of the analysis range precedes its start.")
        evidence = {"request": request.model_dump(mode="json"), "schedule": metadata}
        if request.operation == "validate":
            output = validate(rows, local_zone, check, {row["name"] for row in metadata.get("task_types", [])})
        elif request.operation == "evaluate":
            if start is None:
                raise StateError("Supply a date or interval start.")
            output = []
            for row in rows:
                check("Evaluating construction state")
                modes = ("planned", "actual") if request.basis == "comparison" else (request.basis,)
                states = {mode: basis_state(row, mode, local_zone, start, end or start) for mode in modes}
                output.append({"task_id": row.get("id"), "name": row.get("name"), "task_type": row.get("task_type"),
                               "state": states, "variance_days": variance(row, local_zone) if len(modes) == 2 else None,
                               "work_package": row.get("work_package"), "item_paths": row.get("item_paths", [])})
            if request.quantity_result_id:
                evidence["quantity_coverage"] = quantity_join(project, request.quantity_result_id, metadata, output)
        elif request.operation == "compare":
            before = load_schedule(project, request.baseline_id)[1] if request.baseline_id else rows
            patches = {patch.task_id: patch.fields.model_dump(exclude_unset=True) for patch in request.changes}
            if len(patches) != len(request.changes) or patches.keys() - {row["id"] for row in rows}:
                raise StateError("Each proposed edit must refer to one distinct task in the current schedule.")
            after = [{**row, **patches.get(row["id"], {})} for row in rows]
            output = list(compare_schedules(before, after, check))
        else:
            costing = request.model_copy(update={"currency": request.currency or metadata.get("currency")})
            modes = ("planned", "actual") if request.basis == "comparison" else (request.basis,)
            output = [row for basis in modes for row in cost_rows(rows, costing, local_zone, start, end, check, basis)]
            evidence["cost_method"] = "assigned_cost_at_corresponding_finish"
            evidence["currency_status"] = "provided" if costing.currency else "unavailable"
            evidence["actual_cost_data"] = any(row.get(field) is not None for row in rows for field in ACTUAL_COST_FIELDS)
            if request.quantity_result_id:
                evidence["quantity_coverage"] = quantity_join(project, request.quantity_result_id, metadata, output)
        manifest = store.create_result(project, RESULT, evidence, output)
        return eng.STORE.page(manifest["result_id"], RESULT, limit, None, {}, lambda row: True)

    return eng.JOBS.submit("timeliner_analysis", work) if run_async else work(lambda note: None)
