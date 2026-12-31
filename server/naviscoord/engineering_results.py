"""Local engineering artifacts, paging, jobs, and authorized exports."""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import threading
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import uuid4
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import Field

from .paths import default_export_root, policy
from .state import StateError

ResultId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
PageSize = Annotated[int, Field(ge=1, le=200)]
ExportFormat = Literal["json", "csv", "xlsx"]
SCHEMA = "naviscoord.engineering-result/1"
MAX_PORTABLE_BYTES = 128 * 1024 * 1024


def encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def invalid(detail: str) -> dict[str, str]:
    return {"error": "invalid_arguments", "detail": detail}


def writes_allowed() -> None:
    if os.environ.get("NAVISCOORD_READ_ONLY", "").lower() in {"1", "true", "yes"}:
        raise StateError("Read-only mode refuses this write.")


class ResultStore:
    def __init__(self, path: Path | None = None):
        self.path = path

    @contextmanager
    def connect(self):
        path = self.path or default_export_root().parent / "engineering.sqlite3"
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=15)
        try:
            with connection:
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS engineering_results (id TEXT PRIMARY KEY, manifest TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS engineering_rows (result_id TEXT NOT NULL "
                    "REFERENCES engineering_results(id), ordinal INTEGER NOT NULL, data TEXT NOT NULL, "
                    "PRIMARY KEY (result_id, ordinal))"
                )
                yield connection
        finally:
            connection.close()

    def create(self, kind: str, evidence: dict, rows: Iterable[dict], *, status: str = "verified",
               project_id: str | None = None) -> dict:
        result = {
            "schema": SCHEMA,
            "result_id": uuid4().hex,
            "kind": kind,
            "evidence_status": status,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "evidence": evidence,
        }
        with self.connect() as connection:
            connection.execute("INSERT INTO engineering_results VALUES (?, ?)", (result["result_id"], encode(result)))
            count = 0
            for count, row in enumerate(rows, 1):
                connection.execute(
                    "INSERT INTO engineering_rows VALUES (?, ?, ?)", (result["result_id"], count, encode(row))
                )
            result["row_count"] = count
            connection.execute(
                "UPDATE engineering_results SET manifest=? WHERE id=?", (encode(result), result["result_id"])
            )
            if project_id is not None:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS quality_result_index ("
                    "project TEXT, kind TEXT, result TEXT, PRIMARY KEY (project, kind, result))"
                )
                connection.execute("INSERT INTO quality_result_index VALUES (?, ?, ?)",
                                   (project_id, kind, result["result_id"]))
        return result

    def manifest(self, result_id: str, kind: str | None = None) -> dict:
        with self.connect() as connection:
            row = connection.execute("SELECT manifest FROM engineering_results WHERE id=?", (result_id,)).fetchone()
        if row is None:
            raise StateError("The engineering result does not exist.")
        manifest = json.loads(row[0])
        if kind is not None and manifest["kind"] != kind:
            raise StateError(f"Expected a {kind} result.")
        return manifest

    def rows(self, result_id: str):
        with self.connect() as connection:
            for (data,) in connection.execute(
                "SELECT data FROM engineering_rows WHERE result_id=? ORDER BY ordinal", (result_id,)
            ):
                yield json.loads(data)

    def page(self, result_id: str, kind: str, limit: int, cursor: str | None,
             filters: dict, matches: Callable[[dict], bool]) -> dict:
        manifest = self.manifest(result_id, kind)
        prefix = sha256(encode([result_id, filters]).encode()).hexdigest()[:24]
        offset = 0
        if cursor:
            key, separator, number = cursor.partition(".")
            if key != prefix or not separator or not number.isascii() or not number.isdecimal() or len(number) > 12:
                return invalid("The cursor belongs to a different result or filter.")
            offset = int(number)
        total = 0
        rows = []
        size = 0
        for row in self.rows(result_id):
            if not matches(row):
                continue
            total += 1
            if total <= offset or len(rows) >= limit:
                continue
            row_size = len(encode(row).encode("utf-8"))
            if size + row_size > 256 * 1024:
                if not rows:
                    raise StateError("An evidence row exceeds the page budget. Export the result to read it.")
                continue
            # Once the first row would exceed the budget, preserve contiguous pages.
            if total != offset + len(rows) + 1:
                continue
            rows.append(row)
            size += row_size
        next_offset = offset + len(rows)
        return {
            **manifest, "total_count": total, "rows": rows,
            "next_cursor": f"{prefix}.{next_offset}" if next_offset < total else None,
        }


STORE = ResultStore()


def portable(result_id: str | None, path: str | None, kind: str) -> tuple[dict, Iterable[dict]]:
    if (result_id is None) == (path is None):
        raise StateError("Supply one local result ID or one portable JSON path.")
    if result_id is not None:
        return STORE.manifest(result_id, kind), STORE.rows(result_id)
    if Path(path).suffix.lower() != ".json":
        raise StateError("Portable engineering results use the .json extension.")
    resolved = policy().resolve_file(path, create_parents=False, overwrite=True)
    with resolved.path.open("rb") as stream:
        data = stream.read(MAX_PORTABLE_BYTES + 1)
    if len(data) > MAX_PORTABLE_BYTES:
        raise StateError("The portable result exceeds the input budget.")
    document = json.loads(data)
    if not isinstance(document, dict):
        raise StateError("Expected an engineering result object.")
    manifest = document.get("manifest")
    rows = document.get("rows")
    if (not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or manifest.get("kind") != kind
            or not isinstance(manifest.get("evidence"), dict) or not isinstance(rows, list)
            or manifest.get("row_count") != len(rows) or any(not isinstance(row, dict) for row in rows)):
        raise StateError(f"Invalid portable {kind} result.")
    encode(document)
    return manifest, rows


EVIDENCE_COLUMNS = ("ordinal", "kind", "reference", "path_id", "name", "status", "method", "quantity", "unit",
                    "value", "previous", "current", "delta", "distance_m", "deficit_m", "groups_json", "evidence_json")


def evidence_values(index: int, row: dict) -> tuple:
    item = row.get("item") or {}
    if not isinstance(item, dict):
        item = {}
    data = (
        index, row.get("kind"), row.get("guid") or row.get("change_id"), row.get("path_id") or item.get("path_id"),
        row.get("name"), row.get("status") or row.get("evidence_status") or row.get("clearance_status") or row.get("code"),
        row.get("method"), row.get("quantity"), row.get("unit"),
        row.get("value", row.get("total")), row.get("previous"), row.get("current"), row.get("delta"),
        row.get("distance_m"), row.get("deficit_m"), row.get("groups"),
    )
    return tuple(encode(value) if isinstance(value, (list, dict)) else value for value in data) + (encode(row),)


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export(result_id: str, path: str, format: ExportFormat, overwrite: bool,
           project_id: str | None = None) -> dict:
    writes_allowed()
    manifest = STORE.manifest(result_id)
    if manifest["evidence"].get("project_id") not in (None, project_id):
        raise StateError("Supply the project ID that owns this engineering result.")
    if Path(path).suffix.lower() != f".{format}":
        return invalid("The output file extension must match the requested format.")
    destination = policy().resolve_file(path, overwrite=overwrite)
    with destination.staged_write() as staging:
        if format == "json":
            with staging.open("w", encoding="utf-8") as stream:
                stream.write('{"manifest":' + encode(manifest) + ',"rows":[')
                for index, row in enumerate(STORE.rows(result_id)):
                    if index:
                        stream.write(",")
                    stream.write(encode(row))
                stream.write("]}\n")
        elif format == "csv":
            with staging.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["record_type", *EVIDENCE_COLUMNS])
                writer.writerow(["manifest", 0, manifest["kind"], *([None] * (len(EVIDENCE_COLUMNS) - 3)), encode(manifest)])
                writer.writerows(("evidence", *(csv_cell(value) for value in evidence_values(index, row)))
                                 for index, row in enumerate(STORE.rows(result_id), 1))
        else:
            write_workbook(staging, manifest, STORE.rows(result_id))
    return {**destination.to_json(), "result_id": result_id, "row_count": manifest["row_count"], "format": format}


def write_workbook(path: Path, manifest: dict, rows: Iterable[dict]) -> None:
    """Stream a small OOXML workbook using inline strings and no formulas."""
    summary = {key: value for key, value in manifest.items() if key != "evidence"}
    write_tables(path, [
        ("Summary", ("field", "value"), ((key, encode(value)) for key, value in summary.items())),
        ("Evidence", EVIDENCE_COLUMNS, (evidence_values(index, row) for index, row in enumerate(rows, 1))),
        ("Provenance", ("field", "value"), ((key, encode(value)) for key, value in manifest["evidence"].items())),
    ])


def write_tables(path: Path, sources) -> None:
    sheet_type = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    auth = "http://schemas.openxmlformats.org"
    office_rel = f"{auth}/officeDocument/2006/relationships"
    sheet_ns = f"{auth}/spreadsheetml/2006/main"
    package_rel = f"{auth}/package/2006/relationships"
    indices = range(1, len(sources) + 1)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as workbook:
        overrides = "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{sheet_type}.worksheet+xml"/>'
                            for i in indices)
        workbook.writestr("[Content_Types].xml",
                          f'<Types xmlns="{auth}/package/2006/content-types">'
                          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                          '<Default Extension="xml" ContentType="application/xml"/>'
                          f'<Override PartName="/xl/workbook.xml" ContentType="{sheet_type}.sheet.main+xml"/>{overrides}</Types>')
        workbook.writestr("_rels/.rels", f'<Relationships xmlns="{package_rel}">'
                          f'<Relationship Id="rId1" Type="{office_rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        sheets = "".join(f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
                         for i, (name, _, _) in enumerate(sources, 1))
        workbook.writestr("xl/workbook.xml",
                          f'<workbook xmlns="{sheet_ns}" xmlns:r="{office_rel}"><sheets>{sheets}</sheets></workbook>')
        links = "".join(f'<Relationship Id="rId{i}" Type="{office_rel}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                        for i in indices)
        workbook.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{package_rel}">{links}</Relationships>')
        for index, (_, headers, values) in enumerate(sources, 1):
            with workbook.open(f"xl/worksheets/sheet{index}.xml", "w") as sheet:
                sheet.write(f'<worksheet xmlns="{sheet_ns}"><sheetData>'.encode())
                sheet.write(sheet_row(1, headers))
                for number, row in enumerate(values, 2):
                    sheet.write(sheet_row(number, row))
                sheet.write(b"</sheetData></worksheet>")


def sheet_row(number: int, values: tuple) -> bytes:
    if number > 1_048_576:
        raise StateError("The XLSX row limit was exceeded. Export JSON or CSV.")
    cells = []
    for index, value in enumerate(values, 1):
        letters = ""
        while index:
            index, digit = divmod(index - 1, 26)
            letters = chr(65 + digit) + letters
        reference = f"{letters}{number}"
        if value is None:
            continue
        if type(value) in {int, float}:
            cells.append(f'<c r="{reference}"><v>{encode(value)}</v></c>')
            continue
        value = str(value)
        if len(value.encode("utf-16-le")) > 65_534:
            raise StateError("An XLSX cell exceeds the Excel text limit. Export JSON or CSV.")
        cells.append(f'<c r="{reference}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>')
    return f'<row r="{number}">{"".join(cells)}</row>'.encode("utf-8")


class Cancelled(Exception):
    def __init__(self, result: dict | None = None):
        super().__init__()
        self.result = result


class AnalysisJobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="navis-engineering")
        self.jobs: dict[str, dict] = {}
        self.active: dict[str, threading.Event] = {}

    def submit(self, operation: str, work: Callable) -> dict:
        job_id = "engineering-" + uuid4().hex
        event = threading.Event()
        with self.lock:
            if len(self.active) >= 8:
                return {"error": "job_capacity", "detail": "Wait for a current engineering job to finish."}
            if len(self.jobs) >= 64:
                self.jobs.pop(next(key for key in self.jobs if key not in self.active))
            self.active[job_id] = event
            self.jobs[job_id] = {"job_id": job_id, "operation": operation, "state": "queued"}

        def check(note="Processing engineering evidence", *, done=None, total=None):
            if event.is_set():
                raise Cancelled()
            with self.lock:
                self.jobs[job_id]["progress"] = (
                    {"kind": "units", "done": done, "total": total, "percent": 100 * done / total, "note": note}
                    if total and done is not None else {"kind": "indeterminate", "note": note}
                )

        def run():
            try:
                check()
                with self.lock:
                    self.jobs[job_id]["state"] = "running"
                result = work(check)
                state = "failed" if "error" in result else "partial" if result.get("evidence_status") == "partial" else "completed"
            except Cancelled as exc:
                state, result = "cancelled", exc.result
            except Exception as exc:
                state, result = "failed", exc.to_json() if hasattr(exc, "to_json") else {"error": type(exc).__name__, "detail": str(exc)}
            with self.lock:
                self.jobs[job_id].update(state=state, result=result)
                self.active.pop(job_id)

        self.pool.submit(run)
        return {"accepted": True, "job_id": job_id, "state": "queued"}

    def status(self, job_id: str) -> dict:
        with self.lock:
            return dict(self.jobs.get(job_id, {"error": "unknown_job"}))

    def list(self) -> list[dict]:
        with self.lock:
            return [{key: value for key, value in job.items() if key != "result"} for job in self.jobs.values()]

    def cancel(self, job_id: str) -> dict:
        with self.lock:
            event = self.active.get(job_id)
            if event is None:
                return {"job_id": job_id, "cancelled": False, "reason": "job_is_not_active"}
            event.set()
            return {"job_id": job_id, "cancelled": False, "cancel_requested": True}


JOBS = AnalysisJobs()
