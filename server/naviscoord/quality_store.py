"""Versioned project registers and immutable Phase 4 evidence."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from hashlib import sha256
from time import time
from typing import Annotated, Any
from uuid import uuid4

from pydantic import Field

from . import engineering_results as engineering
from .section_tools import Contract
from .state import StateError

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$")]
Text = Annotated[str, Field(min_length=1, max_length=8000)]
Version = Annotated[int, Field(ge=1)]
FilePath = Annotated[str, Field(min_length=1, max_length=4096)]
JsonObject = dict[str, Any]


class Ref(Contract):
    id: Key
    version: Version


class SourceLocator(Contract):
    document: Text
    revision: Text
    locator: Text


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value: Any) -> str:
    return sha256(engineering.encode(value).encode("utf-8")).hexdigest()


class Register:
    """Use the engineering database without changing existing result tables."""

    @staticmethod
    def schema(db):
        db.execute(
            "CREATE TABLE IF NOT EXISTS quality_versions ("
            "project TEXT, kind TEXT, id TEXT, version INTEGER, data TEXT NOT NULL, "
            "PRIMARY KEY (project, kind, id, version))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS quality_plans ("
            "project TEXT, kind TEXT, plan TEXT, expires REAL, changes TEXT, answer TEXT, "
            "PRIMARY KEY (project, kind, plan))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS quality_result_index ("
            "project TEXT, kind TEXT, result TEXT, PRIMARY KEY (project, kind, result))"
        )

    @staticmethod
    def find(db, project, kind, key, version=None):
        if version is None:
            sql = "ORDER BY version DESC LIMIT 1"
            params = (project, kind, key)
        else:
            sql = "AND version=?"
            params = (project, kind, key, version)
        row = db.execute(
            f"SELECT data FROM quality_versions WHERE project=? AND kind=? AND id=? {sql}", params
        ).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, project, kind, key, version=None):
        with engineering.STORE.connect() as db:
            self.schema(db)
            row = self.find(db, project, kind, key, version)
        if row is None:
            raise StateError(f"The requested {kind} record does not exist in this project.")
        return row

    def history(self, project, kind, key):
        with engineering.STORE.connect() as db:
            self.schema(db)
            rows = db.execute(
                "SELECT data FROM quality_versions WHERE project=? AND kind=? AND id=? ORDER BY version",
                (project, kind, key),
            )
            return [json.loads(data) for (data,) in rows]

    def current(self, project, kind):
        with engineering.STORE.connect() as db:
            self.schema(db)
            rows = db.execute(
                "SELECT q.data FROM quality_versions q JOIN "
                "(SELECT id, MAX(version) version FROM quality_versions WHERE project=? AND kind=? GROUP BY id) h "
                "ON q.id=h.id AND q.version=h.version WHERE q.project=? AND q.kind=? ORDER BY q.id",
                (project, kind, project, kind),
            )
            return [json.loads(data) for (data,) in rows]

    def preview(self, project, kind, changes, *, scope=None):
        if not changes or len({item["id"] for item in changes}) != len(changes):
            raise StateError("Supply a nonempty plan with one change per record.")
        plan_id = uuid4().hex
        with engineering.STORE.connect() as db:
            self.schema(db)
            for change in changes:
                row = self.find(db, project, kind, change["id"])
                if (row["version"] if row else 0) != change["expected_version"] and not (
                        row and row.get("dedup_key") and row["dedup_key"] == change["data"].get("dedup_key")):
                    raise StateError("The record changed. Read its latest version and preview again.")
            db.execute("DELETE FROM quality_plans WHERE expires<? AND answer IS NULL", (time(),))
            db.execute(
                "INSERT INTO quality_plans VALUES (?, ?, ?, ?, ?, NULL)",
                (project, f"{kind}:{scope}" if scope else kind, plan_id, time() + 900, engineering.encode(changes)),
            )
        return {"status": "preview", "plan_id": plan_id, "changes": changes}

    def apply(self, project, kind, plan_id, *, scope=None):
        engineering.writes_allowed()
        plan_kind = f"{kind}:{scope}" if scope else kind
        with engineering.STORE.connect() as db:
            self.schema(db)
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT expires, changes, answer FROM quality_plans WHERE project=? AND kind=? AND plan=?",
                (project, plan_kind, plan_id),
            ).fetchone()
            if row is None:
                raise StateError("The plan does not exist in this project.")
            expires, data, answer = row
            if answer:
                return {**json.loads(answer), "replayed": True}
            if expires < time():
                raise StateError("The plan expired. Preview the change again.")
            records = []
            for change in json.loads(data):
                current = self.find(db, project, kind, change["id"])
                version = current["version"] if current else 0
                if version != change["expected_version"]:
                    if current and current.get("dedup_key") and current["dedup_key"] == change["data"].get("dedup_key"):
                        records.append(current)
                        continue
                    raise StateError("The record changed since preview. No changes were applied.")
                records.append(self.append(db, project, kind, change["id"], version + 1, change["data"], change["action"]))
            result = {"status": "completed", "records": records}
            db.execute(
                "UPDATE quality_plans SET answer=? WHERE project=? AND kind=? AND plan=?",
                (engineering.encode(result), project, plan_kind, plan_id),
            )
        return result

    @staticmethod
    def append(db, project, kind, key, version, data, action):
        row = {**data, "id": key, "version": version, "project_id": project, "updated_at": timestamp(), "action": action}
        db.execute("INSERT INTO quality_versions VALUES (?, ?, ?, ?, ?)", (project, kind, key, version, engineering.encode(row)))
        return row

    def record_decision(self, project, kind, key, version, decision):
        engineering.writes_allowed()
        with engineering.STORE.connect() as db:
            self.schema(db)
            db.execute("BEGIN IMMEDIATE")
            row = self.find(db, project, kind, key)
            if row is None:
                raise StateError("The decision references a missing record.")
            if row.get("decision", {}).get("proposal_id") == decision["proposal_id"]:
                return row
            if row["version"] != version:
                raise StateError("The record changed since the proposal was submitted.")
            data = {**row, "decision": decision}
            if kind == "issue":
                data["resolution_verified"] = decision["decision"] == "approve"
                if data["resolution_verified"]:
                    data["status"] = "resolved"
            else:
                approved = "revoked" if kind == "waiver" and row["status"] == "approved" else "approved"
                data["status"] = approved if decision["decision"] == "approve" else "rejected"
                if kind == "waiver" and row["status"] == "approved" and approved == "revoked" and decision["decision"] == "reject":
                    data["status"] = "approved"
            return self.append(db, project, kind, key, version + 1, data, "operator_decision")


REGISTRY = Register()


def create_result(project, kind, evidence, rows: Iterable[dict], *, status="verified"):
    return engineering.STORE.create(kind, {**evidence, "project_id": project}, rows, status=status, project_id=project)


def result(project, result_id, kinds=None, *, allow_legacy=False):
    manifest = engineering.STORE.manifest(result_id)
    owner = manifest["evidence"].get("project_id")
    if (owner != project and not (allow_legacy and owner is None)) or (kinds and manifest["kind"] not in kinds):
        raise StateError("The result is outside this project or has an incompatible evidence type.")
    return manifest


def results(project, kinds):
    with engineering.STORE.connect() as db:
        REGISTRY.schema(db)
        rows = db.execute(
            "SELECT i.kind, r.manifest FROM quality_result_index i JOIN engineering_results r ON r.id=i.result "
            "WHERE i.project=? ORDER BY i.result", (project,),
        )
        return sorted((json.loads(manifest) for kind, manifest in rows if kind in kinds),
                      key=lambda manifest: (manifest["created_utc"], manifest["result_id"]), reverse=True)


def page(rows, key, limit, cursor):
    scope = digest(key)[:24]
    offset = 0
    if cursor:
        prefix, sep, index = cursor.partition(".")
        if prefix != scope or not sep or not index.isascii() or not index.isdecimal() or len(index) > 12:
            raise StateError("The cursor belongs to a different snapshot or filter.")
        offset = int(index)
    selected = []
    used = 0
    for row in rows[offset:offset + limit]:
        size = len(engineering.encode(row).encode("utf-8"))
        if used + size > 256 * 1024:
            if not selected:
                raise StateError("An evidence row exceeds the page budget. Use the result export.")
            break
        used += size
        selected.append(row)
    end = offset + len(selected)
    return {"rows": selected, "total_count": len(rows), "next_cursor": f"{scope}.{end}" if end < len(rows) else None}


def matches(row, filters):
    return all(key == "text" or (expected is None or row.get(key) == expected) for key, expected in filters.items()) and (
        not filters.get("text") or filters["text"].casefold() in engineering.encode(row).casefold()
    )


def grouped(rows, fields):
    return {field: dict(Counter(str(row.get(field) or "unassigned") for row in rows)) for field in fields}


def dispatch(project, kind, operation, *, record_id=None, version=None, filters=None, limit=50,
             cursor=None, plan_id=None, build: Callable | None = None, scope=None):
    if operation == "get":
        if not record_id:
            raise StateError("Specify a record ID.")
        row = REGISTRY.get(project, kind, record_id, version)
        return {"record": row, "history": page(REGISTRY.history(project, kind, record_id),
                [project, kind, record_id, row["version"], "history"], limit, cursor)}
    if operation == "list":
        all_rows = REGISTRY.current(project, kind)
        rows = [row for row in all_rows if matches(row, filters or {})]
        return page(rows, [project, kind, filters, [(row["id"], row["version"]) for row in all_rows]], limit, cursor)
    if operation == "apply" and plan_id:
        return REGISTRY.apply(project, kind, plan_id, scope=scope)
    if operation == "preview" and build is not None:
        return REGISTRY.preview(project, kind, build(), scope=scope)
    raise StateError("Supply the fields required by the requested register operation.")


def change(key, version, data, action):
    return {"id": key, "expected_version": version, "data": data, "action": action}


def observation_target(state, project, revision):
    if not (project and revision):
        raise StateError("Supply both the project ID and submission revision when retaining model evidence.")
    engineering.writes_allowed()
    session = state.bridge.resolve(for_mutation=True)
    if not session.document_fingerprint:
        raise StateError("The target has no open model.")
    current = state.bridge.capabilities(refresh=True, session=session).get("model_search_selection", {}).get("model_revision")
    if not current:
        raise StateError("The add-in could not establish a model revision for this evidence.")
    return session, {"target_id": session.target_id, "document_fingerprint": session.document_fingerprint,
                     "model_revision": current}


def record_observation(state, project, revision, session, capture, kind, reply, *, sampled=False):
    if "error" in reply:
        return reply
    after = state.bridge.resolve_target(session.target_id)
    caps = state.bridge.capabilities(refresh=True, session=after)
    if after.document_fingerprint != capture["document_fingerprint"] or (
            caps.get("model_search_selection", {}).get("model_revision") != capture["model_revision"]):
        raise StateError("The model changed while its evidence was collected.")
    saved = create_result(project, kind, {"capture": capture, "submission_revision": revision, "sampled": sampled,
                          "limitations": ["Discovery used sampled model properties."] if sampled else []},
                          [{"kind": kind, **reply}], status="approximate" if sampled else "verified")
    return {**reply, "result_id": saved["result_id"], "stored_evidence": saved["evidence"]}
