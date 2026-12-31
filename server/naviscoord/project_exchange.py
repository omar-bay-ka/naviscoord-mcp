"""Scoped authoring handoffs, external link records, and project datasets."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from . import engineering_measure as measure
from . import engineering_results as engineering
from . import interrogation_tools as interrogation
from . import model_tools
from . import quality_store as store
from .paths import policy
from .project_management import Scope, info, input_policy
from .section_tools import Contract, Name
from .state import StateError

Paths = Annotated[list[Name], Field(min_length=1, max_length=50)]


def resolve_source(state, scope: Scope, path_ids: Paths, bindings, *, unique=False) -> dict:
    if not scope.expected_document_fingerprint:
        raise StateError("Source resolution requires an open document and its fingerprint.")
    paths = interrogation.Scope(kind="paths", path_ids=path_ids)
    capture, rows = measure.live_pages(state, measure.LiveScope(scope=paths, granularity="node", **scope.model_dump()), "details",
                                      lambda _: None, options=interrogation.DetailOptions(
                                          include_file_reference=True, property_mappings=bindings))
    remaining = set(path_ids)
    bridge = state.bridge
    session = bridge.resolve_target(scope.target_id)
    for row in rows:
        remaining.discard(row["path_id"])
        identities = row.pop("source_identifiers", [])
        counts = {}
        for identity in identities:
            counts.setdefault(identity["kind"], set()).add(str(identity["value"]))
        checked = row["identifier_status"] == "checked"
        for identity in identities:
            marker = identity["kind"]
            ambiguous = len(counts[marker]) != 1
            identity["resolution"] = "ambiguous" if ambiguous else "candidate" if checked else "unverified"
            if not (unique and checked and not ambiguous and identity.get("source_path_id") and identity.get("definition")):
                continue
            if not (row["source_model"].get("model_guid") and row["source_model"].get("source_file_reference")):
                continue
            binding = {key: identity["definition"][key] for key in ("category_name", "property_name")}
            body = {"identifier": {"kind": marker, "value": str(identity["value"]), "binding": binding},
                    "scope": {"kind": "sources", "model_indices": [row["source_model"]["model_index"]]},
                    "expected_document_fingerprint": scope.expected_document_fingerprint,
                    "expected_model_revision": scope.expected_model_revision, "limit": 2}
            matches = model_tools.dispatch(bridge, "model/search_items", body, session=session, mutating=False)
            if matches.get("identifier_match") == "ambiguous":
                identity["resolution"] = "ambiguous"
            if matches.get("complete") and matches.get("identifier_match") == "unique" and any(
                item.get("path_id") == identity["source_path_id"] for item in matches.get("items", ())
            ):
                identity["resolution"] = "verified_in_loaded_source"
        row["source_identifiers"] = identities
    return {"status": "inspected", "capture": capture, "rows": rows, "unresolved_paths": sorted(remaining)}


class HandoffItem(Contract):
    action: store.Text
    issue: store.Ref | None = None
    evidence_result: engineering.ResultId | None = None
    evidence_row: Name | None = None

    @model_validator(mode="after")
    def selector(self):
        if bool(self.issue) == bool(self.evidence_result) or bool(self.evidence_row) != bool(self.evidence_result):
            raise ValueError("Select a review issue version or one row in an evidence result.")
        return self


class HandoffRequest(Contract):
    project_id: store.Key
    submission_revision: store.Key
    items: Annotated[list[HandoffItem], Field(min_length=1, max_length=100)]


def evidence_row(project_id, result_id, row_id):
    manifest = store.result(project_id, result_id)
    for index, row in enumerate(engineering.STORE.rows(result_id)):
        if row_id in {str(index), row.get("id"), row.get("finding_id"), row.get("change_id"), row.get("path_id")}:
            return manifest, row
    raise StateError("The selected evidence row does not exist.")


def handoff(directory: str, request: HandoffRequest) -> dict:
    engineering.writes_allowed()
    output = policy().resolve_dir(directory)
    records = []
    for item in request.items:
        if item.issue:
            row = store.REGISTRY.get(request.project_id, "issue", item.issue.id, item.issue.version)
            if row.get("submission_revision") != request.submission_revision:
                raise StateError("The selected issue version belongs to a different submission revision.")
            provenance = {"kind": "review_issue", "id": item.issue.id, "version": item.issue.version}
        else:
            manifest, row = evidence_row(request.project_id, item.evidence_result, item.evidence_row)
            if manifest["evidence"].get("submission_revision") != request.submission_revision:
                raise StateError("The selected result lacks the requested project submission revision.")
            provenance = {"kind": manifest["kind"], "result_id": item.evidence_result,
                          "row_id": item.evidence_row, "capture": manifest["evidence"].get("capture")}
        work_id = store.digest([request.project_id, request.submission_revision, provenance, item.action])[:32]
        records.append({"work_item_id": work_id, "requested_action": item.action,
                        "provenance": provenance, "evidence": row})
    if len({row["work_item_id"] for row in records}) != len(records):
        raise StateError("Each requested work item must be unique.")
    payload = {"schema": "naviscoord.handoff/2", "project_id": request.project_id,
               "submission_revision": request.submission_revision, "work_items": records}
    handoff_id = store.digest(payload)
    destination = policy().resolve_file(output.path / f"coordination_handoff_{handoff_id[:12]}.json")
    destination.write_text(engineering.encode({**payload, "handoff_id": handoff_id}) + "\n")
    return {**destination.to_json(), "handoff_id": handoff_id, "work_items": len(records)}


class ReturnedItem(Contract):
    work_item_id: engineering.ResultId
    status: Literal["completed", "unresolved", "partial", "rejected", "deferred"]
    updated_source_revision: Name | None = None
    external_issue_id: Name | None = None
    current_path_id: Name | None = None
    expected_source_model_guid: Name | None = None
    notes: store.Text | None = None


class Return(Contract):
    original_handoff_path: store.FilePath
    handoff_id: Name
    work_items: Annotated[list[ReturnedItem], Field(min_length=1, max_length=100)]


def reconcile(project_id, operation, request, plan_id, *, state=None, live_scope: Scope | None = None):
    kind = "handoff_return"
    register_scope = None
    if live_scope is not None:
        live = info(state, live_scope.target_id, limit=1, expected_model_revision=live_scope.expected_model_revision)
        if live.get("fingerprint") != live_scope.expected_document_fingerprint:
            raise StateError("The live federation changed after the reconciliation preview.")
        register_scope = store.digest(live_scope.model_dump())
    if operation == "apply" and plan_id and request is None:
        return store.REGISTRY.apply(project_id, kind, plan_id, scope=register_scope)
    if operation != "preview" or request is None:
        raise StateError("Supply a handoff response or an import plan ID.")
    path = input_policy().resolve_file(request.original_handoff_path, overwrite=True, create_parents=False).path
    with path.open("rb") as stream:
        raw = stream.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise StateError("The handoff exceeds the import size limit.")
    original = json.loads(raw)
    identifier = original.pop("handoff_id", None)
    if (request.handoff_id != identifier or original.get("project_id") != project_id or
            original.get("schema") != "naviscoord.handoff/2" or store.digest(original) != identifier):
        raise StateError("The original handoff payload, project, or correlation ID is invalid.")
    work = {entry["work_item_id"]: entry for entry in original["work_items"]}
    current = {row["id"]: row for row in store.REGISTRY.current(project_id, kind)}
    changes, conflicts, unchanged = [], [], []
    requested_paths = list(dict.fromkeys(item.current_path_id for item in request.work_items if item.current_path_id))
    if requested_paths and live_scope is None:
        raise StateError("Supply a current federation scope for returned element paths.")
    current_paths = {}
    for start in range(0, len(requested_paths), 50):
        resolved = resolve_source(state, live_scope, requested_paths[start:start + 50], None)
        current_paths.update({row["path_id"]: row for row in resolved["rows"]})
    for item in request.work_items:
        if item.work_item_id not in work:
            raise StateError("A returned item does not belong to the identified handoff.")
        record_id = "return-" + store.digest([identifier, item.work_item_id])[:32]
        data = {"handoff_id": identifier, "submission_revision": original["submission_revision"],
                "work_item": item.model_dump(mode="json"),
                "verification": "external_reported", "original_provenance": work[item.work_item_id]["provenance"]}
        if item.current_path_id:
            observed = current_paths.get(item.current_path_id)
            observed_guid = (observed or {}).get("source_model", {}).get("model_guid")
            resolution = "unresolved" if not observed else "observed"
            if item.expected_source_model_guid:
                resolution = "source_matches" if observed_guid == item.expected_source_model_guid else "source_conflict"
            data["live_element_check"] = {"status": resolution, "scope": live_scope.model_dump(),
                                          "path_id": item.current_path_id, "model_guid": observed_guid}
        if existing := current.get(record_id):
            (unchanged if all(existing.get(key) == value for key, value in data.items()) else conflicts).append(record_id)
        else:
            changes.append(store.change(record_id, 0, data, "import"))
    result = store.REGISTRY.preview(project_id, kind, changes, scope=register_scope) if changes else {"status": "inspected"}
    return {**result, "conflicts": conflicts, "unchanged": unchanged, "engineering_approval": "required"}


class Link(Contract):
    link_id: store.Key
    kind: Literal["drawing", "specification", "managed_document", "issue", "asset", "url"]
    source_id: store.Key
    item_identity: Name
    reference: Name
    expected_version: Annotated[int, Field(ge=0)] = 0
    remove: bool = False


class NativeLink(Contract):
    path_id: Name
    action: Literal["create", "update", "remove"]
    link_id: Name | None = None
    name: Name | None = None
    url: Name | None = None


def links(project_id, operation, request, plan_id, source_id=None):
    kind = "external_link"
    if operation == "list":
        return {"records": [row for row in store.REGISTRY.current(project_id, kind)
                            if not row["remove"] and (source_id is None or source_id == row["source_id"])]}
    if operation == "apply" and plan_id and request is None:
        return store.REGISTRY.apply(project_id, kind, plan_id)
    if operation != "preview" or request is None:
        raise StateError("Supply a link change or a preview plan ID.")
    if request.kind == "url":
        url = urlsplit(request.reference)
        if url.scheme not in {"https", "http"} or not url.hostname or url.username or url.password:
            raise StateError("Use an inert HTTP(S) link without user info.")
    data = {**request.model_dump(mode="json", exclude={"expected_version"}), "origin": "project_register",
            "reference_verification": "unverified"}
    if request.remove and not request.expected_version:
        raise StateError("Supply the existing link version to remove it.")
    return store.REGISTRY.preview(project_id, kind, [
        store.change(request.link_id, request.expected_version, data, "remove" if request.remove else "save")])


class Dataset(Contract):
    submission_revision: store.Key
    result_ids: Annotated[list[engineering.ResultId], Field(max_length=100)] = Field(default_factory=list)
    include_review_issues: bool = True
    include_links: bool = True
    include_handoff_returns: bool = True


def dataset(project_id: str, request: Dataset, path: str, format: str, overwrite: bool):
    engineering.writes_allowed()
    if len(set(request.result_ids)) != len(request.result_ids):
        raise StateError("Each dataset input result must be unique.")
    manifests = [store.result(project_id, identifier) for identifier in request.result_ids]
    if any(row["evidence"].get("submission_revision") != request.submission_revision for row in manifests):
        raise StateError("Dataset inputs must identify the same project submission revision.")
    assert format in {"json", "csv", "xlsx"}
    if Path(path).suffix.lower() != "." + format:
        raise StateError("Match the dataset file extension to the format.")
    exports = {"schema": "naviscoord.dataset/1", "project_id": project_id, "submission_revision": request.submission_revision,
               "provenance": manifests, "freshness": "captured_evidence"}
    fields = ("row_id", "kind", "result_id", "issue_id", "element_path", "model_revision", "data")

    def evidence(selected):
        for manifest in selected:
            result_id = manifest["result_id"]
            capture = manifest["evidence"].get("capture") or {}
            for index, row in enumerate(engineering.STORE.rows(result_id)):
                yield (f"{result_id}:{index}", manifest["kind"], result_id, row.get("issue_id"), row.get("path_id"),
                       capture.get("model_revision"), engineering.encode(row))

    def register(kind):
        for row in store.REGISTRY.current(project_id, kind):
            if kind in {"issue", "handoff_return"} and row.get("submission_revision") != request.submission_revision:
                continue
            yield (row["id"], kind, None, row["id"] if kind == "issue" else None, None, None, engineering.encode(row))

    def issue_elements():
        for row in store.REGISTRY.current(project_id, "issue"):
            if row.get("submission_revision") != request.submission_revision:
                continue
            for link in row.get("evidence", ()):
                view = link.get("view") or {}
                if not view:
                    continue
                for path_id in link.get("path_ids", ()):
                    reference = {**view, "path_id": path_id}
                    yield (store.digest([row["id"], link["kind"], reference])[:32], link["kind"], link.get("result_id"),
                           row["id"], path_id, view.get("model_revision"), engineering.encode(reference))

    sources = []
    kinds = (("Issues", "issue", request.include_review_issues),
             ("ExternalLinks", "external_link", request.include_links),
             ("HandoffReturns", "handoff_return", request.include_handoff_returns))
    sources.extend((name, fields, register(kind)) for name, kind, enabled in kinds if enabled)
    if request.include_review_issues:
        sources.append(("IssueElements", fields, issue_elements()))
    for kind in sorted({manifest["kind"] for manifest in manifests}):
        selected = [manifest for manifest in manifests if manifest["kind"] == kind]
        # Stored result kinds are internal identifiers. A short hash retains
        # unique sheet names after the XLSX 31-character truncation.
        label = kind[:22] + "_" + store.digest(kind)[:8]
        sources.append((label, fields, evidence(selected)))

    destination = policy().resolve_file(path, overwrite=overwrite)
    with destination.staged_write() as stage:
        if format == "xlsx":
            engineering.write_tables(stage, [
                ("Manifest", ("field", "value"), ((key, engineering.encode(value)) for key, value in exports.items())),
                *sources,
            ])
        elif format == "csv":
            with stage.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(("table", *fields))
                writer.writerow(("manifest", None, "manifest", None, None, None, None, engineering.encode(exports)))
                for label, _, source in sources:
                    writer.writerows((label, *(engineering.csv_cell(value) for value in row)) for row in source)
        else:
            with stage.open("w", encoding="utf-8") as stream:
                stream.write('{"manifest":' + engineering.encode(exports))
                for label, columns, source in sources:
                    stream.write("," + engineering.encode(label) + ":[")
                    for index, row in enumerate(source):
                        if index:
                            stream.write(",")
                        record = dict(zip(columns, row, strict=True))
                        record["data"] = json.loads(record["data"])
                        stream.write(engineering.encode(record))
                    stream.write("]")
                stream.write("}\n")
    return {**destination.to_json(), "schema": exports["schema"], "format": format, "result_ids": request.result_ids}
