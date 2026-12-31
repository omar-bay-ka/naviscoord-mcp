"""Reports, schedules, and reproducible engineering handover packages."""

from __future__ import annotations

import base64
import csv
import os
import shutil
from collections import defaultdict
from html import escape
from io import BytesIO
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import Field, model_validator

from . import engineering_measure as measure
from . import engineering_results as eng
from . import quality_review as review
from . import quality_store as store
from . import quality_validation as validation
from . import quality_visual as visual
from .paths import PathPolicyError, policy
from .section_tools import Contract, Name
from .state import StateError

ReportFormat = Literal["pdf", "html", "docx", "xlsx", "csv", "json"]
Section = Literal["summary", "details", "limitations", "images"]
Family = Literal["qa_qc", "requirements", "issues", "model_readiness", "clash", "measurement", "property",
                 "quantity", "revision", "discipline", "executive"]
FAMILIES = {
    "qa_qc": "Model QA/QC", "requirements": "Requirements coverage", "issues": "Engineering issues",
    "model_readiness": "Model readiness", "clash": "Clash coordination", "measurement": "Measurements",
    "property": "Property schedule", "quantity": "Quantities", "revision": "Revision comparison",
    "discipline": "Discipline review", "executive": "Executive summary",
}
DEFAULT_COLUMNS = ("source_result", "kind", "title", "rule_id", "status", "severity", "source_model",
                   "reference", "expected", "observed", "unit", "source", "reason",
                   "approved_waivers", "related_issues", "task_id", "activity_id", "task_type", "planned_start",
                   "planned_end", "actual_start", "actual_end", "variance_days", "item_paths", "work_package",
                   "quantity_coverage", "quantities", "currency", "derived_total", "known_costs",
                   "first_path_id", "second_path_id", "first_time_s", "last_time_s", "first_date", "last_date",
                   "activity_ids", "method", "minimum_distance_m")


class LayoutColumn(Contract):
    key: store.Key
    title: store.Text


class Template(Contract):
    title: store.Text
    family: Family
    sections: list[Section] = Field(min_length=1, max_length=4, default_factory=lambda: ["summary", "details", "limitations", "images"])
    columns: list[LayoutColumn] = Field(default_factory=list, max_length=32)
    group_by: list[store.Key] = Field(default_factory=list, max_length=4)
    filters: dict[store.Key, str | int | bool] = Field(default_factory=dict, max_length=16)
    labels: dict[store.Key, store.Text] = Field(default_factory=dict, max_length=32)
    organization: store.Text | None = None
    accent: str = Field(default="#174566", pattern=r"^#[0-9a-fA-F]{6}$")


class TemplateChange(Contract):
    id: store.Key
    expected_version: int = Field(default=0, ge=0)
    action: Literal["save", "duplicate", "import", "archive"] = "save"
    definition: Template | None = None
    from_template: store.Ref | None = None
    path: store.FilePath | None = None


class ReportRequest(Contract):
    template: store.Ref
    path: store.FilePath
    format: ReportFormat
    submission_revision: store.Key
    result_ids: list[eng.ResultId] = Field(default_factory=list, max_length=64)
    issue_filters: review.IssueFilters | None = None
    image_ids: list[eng.ResultId] = Field(default_factory=list, max_length=32)
    metadata: dict[store.Key, store.Text] = Field(default_factory=dict, max_length=24)
    filters: dict[store.Key, str | int | bool] = Field(default_factory=dict, max_length=16)
    summary_only: bool = False
    overwrite: bool = False

    @model_validator(mode="after")
    def inputs(self):
        if not (self.result_ids or self.issue_filters or self.image_ids):
            raise ValueError("Select stored report results, an issue scope, or images.")
        return self


class ScheduleColumn(LayoutColumn):
    property: measure.Column


class Aggregation(Contract):
    column: store.Key
    operation: Literal["sum", "min", "max", "average", "count"]
    additive: bool = False

    @model_validator(mode="after")
    def require_additive(self):
        if self.operation == "sum" and not self.additive:
            raise ValueError("Confirm that the schedule property is additive before summing.")
        return self


class ScheduleRequest(Contract):
    path: store.FilePath
    format: eng.ExportFormat
    submission_revision: store.Key
    live: measure.LiveScope | None = None
    snapshot_id: eng.ResultId | None = None
    quantity_id: eng.ResultId | None = None
    timeliner_result_id: eng.ResultId | None = None
    columns: list[ScheduleColumn] = Field(default_factory=list, max_length=32)
    validation_id: eng.ResultId | None = None
    sort_by: list[store.Key] = Field(default_factory=list, max_length=8)
    group_by: list[store.Key] = Field(default_factory=list, max_length=4)
    aggregations: list[Aggregation] = Field(default_factory=list, max_length=12)
    overwrite: bool = False

    @model_validator(mode="after")
    def inputs(self):
        if sum(map(bool, (self.live, self.snapshot_id, self.quantity_id, self.timeliner_result_id))) != 1:
            raise ValueError("Select one live scope, model snapshot, quantity dataset, or TimeLiner result.")
        if not self.quantity_id and not self.timeliner_result_id and not self.columns:
            raise ValueError("A property schedule requires column bindings.")
        if self.quantity_id and self.columns:
            raise ValueError("Quantity schedules use the columns from the stored takeoff.")
        keys = [column.key for column in self.columns]
        if len(set(keys)) != len(keys):
            raise ValueError("Schedule column keys must be unique.")
        return self


class PackageArtifact(Contract):
    path: Annotated[str, Field(min_length=1, max_length=128)]
    result_id: eng.ResultId
    format: eng.ExportFormat = "json"
    report: bool = False


class PackageRequest(Contract):
    path: store.FilePath
    format: Literal["folder", "zip"] = "zip"
    submission_revision: store.Key
    artifacts: list[PackageArtifact] = Field(min_length=1, max_length=200)


def default_template(key):
    if not key.startswith("builtin:") or key[8:] not in FAMILIES:
        return None
    family = key[8:]
    definition = Template(title=FAMILIES[family], family=family)
    if family == "executive":
        definition.sections = ["summary", "limitations"]
    return {"id": key, "version": 1, "status": "approved", "definition": definition.model_dump(mode="json")}


def get_template(project, ref):
    builtin = default_template(ref.id)
    if builtin is not None:
        if ref.version != 1:
            raise StateError("The built-in template has version 1.")
        return builtin
    return store.REGISTRY.get(project, "template", ref.id, ref.version)


def template_changes(project, request):
    if not request or request.id.startswith("builtin:"):
        raise StateError("Supply a change for a project template ID.")
    definition = request.definition
    status = "draft"
    if request.action == "duplicate":
        if not request.from_template or request.expected_version:
            raise StateError("Choose a source version and an unused template ID.")
        definition = Template.model_validate(get_template(project, request.from_template)["definition"])
    if request.action == "archive":
        row = get_template(project, store.Ref(id=request.id, version=request.expected_version))
        definition = Template.model_validate(row["definition"])
        status = "archived"
    if request.action == "import":
        data = validation.read_json(request.path)
        if data.get("schema") != "naviscoord.report-template/1":
            raise StateError("Unsupported report template schema.")
        definition = Template.model_validate(data["template"])
    if not definition:
        raise StateError("Supply the template definition.")
    return [store.change(request.id, request.expected_version, {
        "status": status, "name": definition.title, "family": definition.family,
        "definition": definition.model_dump(mode="json"),
    }, request.action)]


def validate_revision(manifest, expected):
    evidence = manifest["evidence"]
    revision = evidence.get("submission_revision") or evidence.get("revision_label")
    if revision is not None and revision != expected:
        raise StateError("The result was captured for a different submission revision.")
    return revision is not None


def normalize(row, manifest):
    return {"source_result": manifest["result_id"], "kind": manifest["kind"],
            "title": row.get("rule_name") or row.get("title") or row.get("display_name") or row.get("name"),
            "status": row.get("outcome") or row.get("status") or row.get("clearance_status") or row.get("evidence_status"),
            "reference": row.get("finding_id") or row.get("requirement_id") or row.get("path_id") or row.get("guid"),
            "observed": row.get("distance_m") if row.get("distance_m") is not None else row.get("value"),
            **row}


def label(text, substitutions):
    if isinstance(text, str) and text in substitutions:
        return substitutions[text]
    return text


def cell_text(value):
    return "" if value is None else eng.encode(value) if isinstance(value, (dict, list, tuple)) else str(value)


def row_values(rows, columns, substitutions):
    for row in rows:
        yield tuple(cell_text(label(row.get(key), substitutions)) if not isinstance(row.get(key), (int, float))
                    else row[key] for key, _ in columns)


def write_table_file(path, format, title, context, rows, columns, labels=None, aggregations=()):
    labels = labels or {}
    if format == "json":
        with path.open("w", encoding="utf-8") as stream:
            stream.write('{"title":' + eng.encode(title) + ',"context":' + eng.encode(context) +
                         ',"columns":' + eng.encode(columns) + ',"groups":' + eng.encode(aggregations) + ',"rows":[')
            for index, row in enumerate(rows):
                if index:
                    stream.write(",")
                stream.write(eng.encode(row))
            stream.write("]}")
        return
    headers = tuple(title for _, title in columns)
    values = row_values(rows, columns, labels)
    if format == "csv":
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(tuple(eng.csv_cell(cell) for cell in row) for row in values)
            if aggregations:
                writer.writerow([])
                writer.writerow(("aggregation", "group", "column", "value", "unit", "status"))
                writer.writerows((g["operation"], eng.csv_cell(cell_text(g["group"])), g["column"],
                                  g["value"], g.get("unit"), g["status"]) for g in aggregations)
        return
    sources = [("Summary", ("field", "value"), ((key, cell_text(value)) for key, value in context.items())),
               ("Details", headers, values)]
    if aggregations:
        sources.append(("Groups", ("aggregation", "group", "column", "value", "unit", "status"),
                        ((g["operation"], cell_text(g["group"]), g["column"], g["value"], g.get("unit"), g["status"])
                         for g in aggregations)))
    eng.write_tables(path, sources)


def write_document(path, format, template, context, rows, columns, images, include_details):
    title = template.title
    summary = [(key.replace("_", " ").title(), cell_text(value)) for key, value in context.items()]
    headers = [name for _, name in columns]
    values = row_values(rows, columns, template.labels) if include_details else ()
    if format == "html":
        with path.open("w", encoding="utf-8") as stream:
            stream.write('<!doctype html><html lang="en"><meta charset="utf-8"><title>' + escape(title) +
                         '</title><style>body{font:16px system-ui;margin:2rem;color:#162231}h1{color:' +
                         template.accent + '}td,th{padding:.4rem;border:1px solid #a8b3be;vertical-align:top}'
                         'table{border-collapse:collapse}img{max-width:100%}</style><h1>' + escape(title) + '</h1>')
            for name, value in summary:
                stream.write(f"<p><strong>{escape(name)}</strong> {escape(value)}</p>")
            if include_details:
                stream.write("<table><thead><tr>" + "".join(f"<th>{escape(name)}</th>" for name in headers) + "</tr></thead><tbody>")
                for row in values:
                    stream.write("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row) + "</tr>")
                stream.write("</tbody></table>")
            for name, data, mime in images:
                stream.write(f'<figure><img alt="{escape(name, quote=True)}" src="data:{mime};base64,' +
                             base64.b64encode(data).decode("ascii") + f'"><figcaption>{escape(name)}</figcaption></figure>')
            stream.write("</html>")
        return
    if format == "docx":
        from docx import Document
        from docx.shared import Inches

        document = Document()
        document.add_heading(title, 0)
        for name, value in summary:
            document.add_paragraph(name).runs[0].bold = True
            document.add_paragraph(value)
        if include_details:
            table = document.add_table(rows=1, cols=len(headers))
            table.style = "Table Grid"
            for cell, name in zip(table.rows[0].cells, headers):
                cell.text = name
            for row in values:
                for cell, value in zip(table.add_row().cells, row):
                    cell.text = str(value)
        for name, data, _ in images:
            document.add_picture(BytesIO(data), width=Inches(5.8))
            document.add_paragraph(name)
        document.save(path)
        return
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor(template.accent)
    def para(value, style="BodyText"):
        return Paragraph(escape(str(value)), styles[style])
    story = [para(title, "Title")]
    for name, value in summary:
        story.extend((para(name, "Heading3"), para(value)))
    if include_details and headers:
        # Field/value blocks keep complex engineering rows readable on a page.
        body = [[para("Finding"), para("Evidence")]]
        for index, row in enumerate(values, 1):
            for name, value in zip(headers, row):
                if value == "":
                    continue
                rendered = str(value)
                if len(rendered) > 1200:
                    rendered = rendered[:1200] + " … See the source dataset for the full value."
                body.append([para(f"{index} · {name}"), para(rendered)])
        table = LongTable(body, colWidths=(145, 600), repeatRows=1)
        table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE8EF"))]))
        story.extend((Spacer(1, 12), table))
    for name, data, _ in images:
        image = Image(BytesIO(data))
        factor = min(620 / image.drawWidth, 345 / image.drawHeight, 1)
        image.drawWidth *= factor
        image.drawHeight *= factor
        story.extend((Spacer(1, 12), image, para(name)))
    SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=38, rightMargin=38).build(story)


def report(project, request, run_async):
    eng.writes_allowed()
    saved = get_template(project, request.template)
    if saved["status"] != "approved":
        raise StateError("Select an approved report template version.")
    template = Template.model_validate(saved["definition"])
    output = policy().resolve_file(request.path, overwrite=request.overwrite)
    if output.path.suffix.lower() != "." + request.format:
        raise StateError("The report extension must match its format.")

    def work(check):
        rows, limitation, sources = [], [], []
        for key in request.result_ids:
            check("Reading report evidence")
            manifest = store.result(project, key, allow_legacy=True)
            revision_verified = validate_revision(manifest, request.submission_revision)
            sources.append({"result_id": key, "kind": manifest["kind"], "evidence_status": manifest["evidence_status"],
                            "submission_revision_verified": revision_verified, "provenance": manifest["evidence"]})
            if not revision_verified:
                limitation.append(f"{key} has no independently recorded submission revision.")
            if manifest["evidence_status"] != "verified":
                limitation.append(f"{key} has {manifest['evidence_status']} evidence.")
            limitation.extend(str(item) for item in manifest["evidence"].get("limitations", []) or [])
            rows.extend(normalize(row, manifest) for row in eng.STORE.rows(key))
        if request.issue_filters is not None:
            filters = request.issue_filters.model_copy(update={"submission_revision": request.submission_revision})
            rows.extend({"kind": "issue", "reference": row["id"], **row} for row in review.issues(project, filters))
        selected = {**template.filters, **request.filters}
        rows = [row for row in rows if store.matches(row, selected)]
        if template.group_by:
            rows.sort(key=lambda row: tuple(cell_text(row.get(key)).casefold() for key in template.group_by))
        columns = [(column.key, column.title) for column in template.columns] or [
            (key, key.replace("_", " ").title()) for key in DEFAULT_COLUMNS if any(row.get(key) is not None for row in rows)]
        columns = columns or [("status", "Status")]
        images = []
        for key in request.image_ids:
            check("Reading report images")
            image = store.result(project, key, {"review_image"})["evidence"]
            images.append((f"Review image {key}", visual.artifact_file(image), image["mime_type"]))
        context = {"project_id": project, "submission_revision": request.submission_revision, "template": request.template.model_dump(),
                   "organization": template.organization, "project_metadata": request.metadata, "source_results": request.result_ids,
                   "image_ids": request.image_ids, "row_count": len(rows), "counts": store.grouped(rows, ("status", "severity", *template.group_by)),
                   "limitations": sorted(set(limitation))}
        render_context = {key: value for key, value in context.items()
                          if (key != "limitations" or "limitations" in template.sections)
                          and (key not in {"counts", "row_count"} or "summary" in template.sections)}
        include_details = not request.summary_only and "details" in template.sections
        check("Writing engineering report")
        with output.staged_write() as stage:
            if request.format in {"xlsx", "csv", "json"}:
                write_table_file(stage, request.format, template.title, render_context,
                                 rows if include_details else [], columns, template.labels)
            else:
                write_document(stage, request.format, template, render_context, rows, columns,
                               images if "images" in template.sections else [], include_details)
        manifest = store.create_result(project, "review_report", {**context, **output.to_json(), "format": request.format,
                                       "source_manifests": sources, "summary_only": not include_details,
                                       "sha256": digest_file(output.path)}, (),
                                       status="partial" if limitation or any(s["evidence_status"] != "verified" for s in sources)
                                       else "verified")
        return {"status": "completed", **manifest, **output.to_json()}

    return eng.JOBS.submit("review_report", work) if run_async else work(lambda note: None)


def schedule_rows(request, rows, meta, validation_manifest):
    sources = {source["model_index"]: source for source in meta.get("source_models", [])}
    quality = defaultdict(set)
    if validation_manifest:
        for row in eng.STORE.rows(validation_manifest["result_id"]):
            if row.get("path_id"):
                quality[row["path_id"]].add(row.get("outcome"))
    for row in rows:
        if request.quantity_id and row.get("kind") != "contribution":
            continue
        item = row.get("item") or row
        detail = validation.item_detail(item, sources)
        path = item.get("path_id")
        values = {}
        for column in request.columns:
            cell = item.get("properties", {}).get(column.property.key, {})
            values[column.key] = cell.get("normalized_value") if cell.get("unit_status") in {"known", "unitless"} else cell.get("raw_value")
            if cell.get("status") != "available" or cell.get("truncated"):
                values[column.key] = None
            values[column.key + "_state"] = "truncated" if cell.get("truncated") else cell.get("status", "missing")
            values[column.key + "_unit"] = cell.get("normalized_unit") if cell.get("unit_status") in {"known", "unitless"} else None
        if request.quantity_id:
            values = {key: row.get(key) for key in ("quantity", "value", "unit", "basis", "reason", "evidence_status", "groups")}
        yield {**detail, **values, "qa_status": ", ".join(sorted(quality[path])) if path in quality else "not_evaluated"}


def aggregate(request, rows):
    results = []
    groups = defaultdict(list)
    for row in rows:
        label = tuple((key, cell_text(row.get(key))) for key in request.group_by)
        groups[label].append(row)
    for entries, members in groups.items():
        for spec in request.aggregations:
            values = [row.get(spec.column) for row in members if row.get(spec.column) is not None]
            units = {(row.get(spec.column + "_unit") or (row.get("unit") if request.quantity_id else None))
                     for row in members if row.get(spec.column) is not None}
            if spec.operation == "count":
                value, unit, status = len(values), "1", "complete"
            elif not values or any(not validation.numeric(value) for value in values) or len(units) != 1 or None in units:
                value, unit, status = None, None, "incompatible_or_unverified_units"
            else:
                value = {"sum": fsum, "min": min, "max": max, "average": lambda items: fsum(items) / len(items)}[spec.operation](values)
                unit = units.pop()
                status = "complete" if len(values) == len(members) else "missing_values"
            results.append({"group": dict(entries), "column": spec.column, "operation": spec.operation,
                            "value": value, "unit": unit, "status": status})
    return results


def sort_cell(value):
    return (value is None, not validation.numeric(value), value if validation.numeric(value) else cell_text(value).casefold())


def schedule(state, project, request, run_async):
    eng.writes_allowed()
    output = policy().resolve_file(request.path, overwrite=request.overwrite)
    if output.path.suffix.lower() != "." + request.format:
        raise StateError("The schedule extension must match its format.")
    if request.timeliner_result_id:
        store.result(project, request.timeliner_result_id, {"timeliner_schedule", "timeliner_analysis", "timeliner_bindings"})
        if request.columns or request.validation_id or request.sort_by or request.group_by or request.aggregations:
            raise StateError("TimeLiner results export their captured schema. Choose grouping in the analysis request.")
        return eng.export(request.timeliner_result_id, request.path, request.format, request.overwrite, project_id=project)
    validation_result = store.result(project, request.validation_id, {"validation_run"}) if request.validation_id else None
    if validation_result:
        validate_revision(validation_result, request.submission_revision)
    if request.live:
        live = measure.pin_scope(state, request.live)
        session = state.bridge.resolve_target(live.target_id)
        model_revision = state.bridge.capabilities(refresh=True, session=session).get("model_search_selection", {}).get("model_revision")
        if not model_revision or live.expected_model_revision not in (None, model_revision):
            raise StateError("The intended model revision could not be captured.")
        request = request.model_copy(update={"live": live.model_copy(update={"expected_model_revision": model_revision})})
    selected_columns = [column.property for column in request.columns]
    if len({column.key for column in selected_columns}) != len(selected_columns):
        raise StateError("Schedule property projection keys must be unique.")

    def work(check):
        source = None
        if request.live:
            meta, rows = measure.live_pages(state, request.live, "engineering_inventory", check, columns=selected_columns,
                                             options=measure.InventoryOptions(include_internal=True, ancestor_mode="nearest"))
            meta = validation.geometry_population(meta, request.live.scope.model_dump(exclude_none=True),
                                                  request.live.granularity)
        else:
            source = store.result(project, request.snapshot_id or request.quantity_id,
                                  {"model_snapshot"} if request.snapshot_id else {"quantity_takeoff"}, allow_legacy=True)
            validate_revision(source, request.submission_revision)
            meta = source["evidence"]["capture"]
            if request.snapshot_id:
                bindings = {item["key"]: measure.Column.model_validate(item) for item in source["evidence"].get("bindings", [])}
                if any(bindings.get(column.key) != column for column in selected_columns):
                    raise StateError("The snapshot does not contain the requested schedule property bindings.")
            rows = eng.STORE.rows(source["result_id"])
        if not meta.get("exhaustive") or meta.get("unmapped_count"):
            raise StateError("The schedule source is incomplete. Narrow the scope or capture a complete dataset.")
        if validation_result and not measure.same_revision(meta, validation_result["evidence"]["capture"]):
            raise StateError("The validation results belong to another live model revision.")
        schedule_data = list(schedule_rows(request, rows, meta, validation_result))
        base = [("path_id", "Path ID"), ("identity", "Source element ID"), ("source_model", "Source model"),
                ("source_guid", "Source GUID"), ("qa_status", "QA status")]
        if request.quantity_id:
            columns = [*base, *((key, key.replace("_", " ").title()) for key in
                                ("quantity", "value", "unit", "basis", "reason", "evidence_status", "groups"))]
        else:
            columns = list(base)
            for column in request.columns:
                columns.extend(((column.key, column.title), (column.key + "_unit", column.title + " unit"),
                                (column.key + "_state", column.title + " state")))
        keys = {key for key, _ in columns}
        if not set([*request.group_by, *request.sort_by, *(agg.column for agg in request.aggregations)]) <= keys:
            raise StateError("Schedule sorting, grouping, and aggregations must use output column keys.")
        sort = [*request.group_by, *request.sort_by]
        if sort:
            schedule_data.sort(key=lambda row: tuple(sort_cell(row.get(key)) for key in sort))
        groups = aggregate(request, schedule_data)
        context = {"project_id": project, "submission_revision": request.submission_revision, "capture": meta,
                   "property_bindings": [column.model_dump(mode="json") for column in selected_columns],
                   "source_result": source["result_id"] if source else None, "validation_result": request.validation_id,
                   "group_by": request.group_by, "sort_by": request.sort_by, "row_count": len(schedule_data)}
        check("Storing the complete schedule")
        saved = store.create_result(project, "review_schedule", {**context, "columns": columns, "aggregations": groups},
                                    schedule_data)
        with output.staged_write() as stage:
            write_table_file(stage, request.format, "Engineering schedule", context, schedule_data, columns, aggregations=groups)
        return {"status": "completed", **saved, **output.to_json(), "format": request.format,
                "sha256": digest_file(output.path)}

    return eng.JOBS.submit("review_schedule", work) if run_async else work(lambda note: None)


def digest_file(path):
    from hashlib import sha256
    key = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            key.update(chunk)
    return key.hexdigest()


def safe_package_path(raw):
    if "\\" in raw or ":" in raw:
        raise StateError("Package paths use forward slashes and relative names.")
    pieces = raw.split("/")
    if any(not part or part in {".", ".."} or part.endswith((".", " ")) for part in pieces):
        raise StateError("Package paths must stay within the handover folder.")
    if len(pieces) > 5 or len(raw) > 128 or any(any(c in '<>"|?*' or ord(c) < 32 for c in part) for part in pieces):
        raise StateError("Invalid handover artifact path.")
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"{device}{number}" for device in ("COM", "LPT") for number in range(1, 10))}
    if any(part.partition(".")[0].upper() in reserved for part in pieces):
        raise StateError("A package member uses a reserved Windows device name.")
    return Path(*pieces)


def package(project, request, run_async):
    eng.writes_allowed()
    output = policy().resolve_file(request.path)
    if request.format == "zip" and output.path.suffix.lower() != ".zip":
        raise StateError("The handover archive must use a .zip path.")
    paths = [safe_package_path(item.path) for item in request.artifacts]
    normalized = [path.as_posix().casefold() for path in paths]
    if len(set(normalized)) != len(paths) or any(name == "manifest.json" or name.startswith("manifest.json/") for name in normalized):
        raise StateError("Handover paths must be unique and reserve manifest.json.")
    if any(any(parent.as_posix().casefold() in normalized for parent in path.parents if str(parent) != ".") for path in paths):
        raise StateError("An artifact path cannot also be another artifact's parent folder.")

    def work(check):
        with TemporaryDirectory(prefix=".naviscoord-review-", dir=output.path.parent) as temp:
            root = Path(temp)
            content = root / "handover"
            content.mkdir()
            entries = []
            for item, relative in zip(request.artifacts, paths):
                check("Collecting handover artifacts")
                entry = {"path": relative.as_posix(), "result_id": item.result_id}
                destination = content / relative
                try:
                    manifest = store.result(project, item.result_id, allow_legacy=True)
                    revision_verified = validate_revision(manifest, request.submission_revision)
                    evidence = manifest["evidence"]
                    entry.update(kind=manifest["kind"], evidence_status=manifest["evidence_status"],
                                 ruleset=evidence.get("ruleset"), template=evidence.get("template"),
                                 submission_revision_verified=revision_verified)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if manifest["kind"] == "review_image":
                        destination.write_bytes(visual.artifact_file(evidence))
                        entry["native_viewpoint_references"] = [item for item in evidence.get("sources", []) if "viewpoint" in item]
                    elif manifest["kind"] == "review_report" or item.report:
                        source = policy().resolve_file(evidence["path"], overwrite=True, create_parents=False).path
                        if source.suffix.lower() != destination.suffix.lower() or digest_file(source) != evidence.get("sha256"):
                            raise StateError("The stored report file differs from its evidence record or requested extension.")
                        shutil.copyfile(source, destination)
                    else:
                        eng.export(item.result_id, str(destination), item.format, False, project)
                    entry.update(status="included", sha256=digest_file(destination), bytes=destination.stat().st_size)
                except (OSError, ValueError, KeyError, PathPolicyError, StateError) as error:
                    if destination.is_file():
                        destination.unlink()
                    entry.update(status="failed", reason=str(error))
                entries.append(entry)
            partial = any(entry["status"] != "included" for entry in entries)
            manifest = {"schema": "naviscoord.review-handover/1", "project_id": project,
                        "submission_revision": request.submission_revision, "created_at": store.timestamp(),
                        "status": "partial" if partial else "complete", "artifacts": entries}
            (content / "manifest.json").write_text(eng.encode(manifest), encoding="utf-8")
            destination = output
            if partial:
                name = output.path.stem + ".partial" + (".zip" if request.format == "zip" else "")
                destination = policy().resolve_file(output.path.with_name(name))
            if request.format == "zip":
                with destination.staged_write() as stage, ZipFile(stage, "w", compression=ZIP_DEFLATED) as archive:
                    for file in sorted(content.rglob("*")):
                        if file.is_file():
                            archive.write(file, file.relative_to(content).as_posix())
            else:
                if os.name != "nt":
                    raise StateError("Atomic handover folder publication is available on Windows. Use ZIP on this host.")
                content.rename(destination.path)
        saved = store.create_result(project, "review_package", {**manifest, **destination.to_json()}, entries,
                                    status="partial" if partial else "verified")
        return {**saved, **destination.to_json(), "status": manifest["status"]}

    return eng.JOBS.submit("review_package", work) if run_async else work(lambda note: None)
