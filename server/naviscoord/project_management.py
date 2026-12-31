"""Project registers and session-pinned Navisworks lifecycle operations."""

from __future__ import annotations

from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path
import json
import os
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from . import engineering_results as engineering
from . import quality_store as store
from .paths import OutputPolicy, PathPolicyError, policy
from .section_tools import Contract, Name
from .state import StateError

Vector = tuple[FiniteFloat, FiniteFloat, FiniteFloat]
Matrix = tuple[tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat],
               tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat],
               tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]]
Target = Annotated[str, Field(min_length=1, max_length=128)]
Fingerprint = Annotated[str, Field(pattern=r"^(|[a-fA-F0-9]{16})$")]
SHA256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
FileList = Annotated[list[store.FilePath], Field(max_length=100)]
MODEL_LIMIT = 10_000
InfoRoute = "project/info"
PreviewRoute = "project/preview"
ApplyRoute = "project/apply"


class Scope(Contract):
    target_id: Target
    expected_document_fingerprint: Fingerprint
    expected_model_revision: Name


class Open(Contract):
    operation: Literal["open"]
    path: store.FilePath
    replace_open: bool = False
    discard_unsaved: bool = False


class Create(Contract):
    operation: Literal["create"]
    path: store.FilePath
    files: FileList = Field(default_factory=list)
    replace_open: bool = False
    discard_unsaved: bool = False


DocumentRequest = Annotated[Open | Create, Field(discriminator="operation")]


class Append(Contract):
    operation: Literal["append"]
    files: Annotated[list[store.FilePath], Field(min_length=1, max_length=100)]


class Refresh(Contract):
    operation: Literal["refresh"]


class Remove(Contract):
    operation: Literal["remove"]
    model_guids: Annotated[list[Name], Field(min_length=1, max_length=100)]


class Replace(Contract):
    operation: Literal["replace"]
    model_guid: Name
    path: store.FilePath


class ReferenceMapping(Contract):
    referring_path: store.FilePath
    original_reference: store.FilePath
    new_path: store.FilePath
    expected_sha256: SHA256 | None = None


class Relink(Contract):
    operation: Literal["relink"]
    mappings: Annotated[list[ReferenceMapping], Field(max_length=100)] = Field(default_factory=list)
    approved_search_roots: Annotated[list[store.FilePath], Field(max_length=16)] = Field(default_factory=list)
    source_path: store.FilePath | None = None
    destination: store.FilePath | None = None
    replace_open: bool = False


class RelinkPlan(Contract):
    source_path: store.FilePath
    destination: store.FilePath
    replace_open: bool
    mappings: Annotated[list[ReferenceMapping], Field(min_length=1, max_length=100)]


class Merge(Contract):
    operation: Literal["merge"]
    path: store.FilePath
    inspection_target: Target | None = None


class InspectedMerge(Contract):
    path: store.FilePath
    incoming_review: dict[Literal["top_level_saved_sets", "top_level_viewpoints", "top_level_clash_tests"], list[str]]


FederationRequest = Annotated[Append | Refresh | Remove | Replace | Relink | Merge, Field(discriminator="operation")]


class Publish(Contract):
    path: store.FilePath
    title: Name | None = None
    author: Name | None = None
    subject: Name | None = None
    comments: Annotated[str, Field(min_length=1, max_length=1024)] | None = None
    file_version: Name = "Current"
    exclude_hidden: bool = False
    embed_xrefs: bool = True
    allow_resave: bool = True
    prevent_property_export: bool = False
    readiness_manifest: store.Ref | None = None


class Apply(Contract):
    plan_id: engineering.ResultId
    idempotency_key: Name


class Approval(Contract):
    plan_id: engineering.ResultId
    approval_id: SHA256
    approval_summary: Annotated[str, Field(min_length=1, max_length=100_000)]


class Source(Contract):
    source_id: store.Key
    path: store.FilePath | None = None
    source_guid: Name | None = None
    discipline: Name | None = None
    revision: Name | None = None
    sha256: SHA256 | None = None
    units: Name | None = None
    native_transform: Matrix | None = None
    external_connection_id: store.Key | None = None
    external_document_id: Name | None = None
    external_version_id: Name | None = None


class Manifest(Contract):
    schema_version: Literal["naviscoord.federation/1"] = "naviscoord.federation/1"
    sources: Annotated[list[Source], Field(max_length=1000)]
    expected_disciplines: Annotated[list[Name], Field(max_length=100)] = Field(default_factory=list)
    name_pattern: Annotated[str, Field(min_length=1, max_length=256)] | None = None
    matrix_tolerance: Annotated[FiniteFloat, Field(ge=0)] = 1e-8


class ManifestRequest(Contract):
    manifest_id: store.Key
    version: store.Version | None = None
    expected_version: Annotated[int, Field(ge=0)] = 0
    path: store.FilePath | None = None
    manifest: Manifest | None = None


def input_policy():
    roots = os.environ.get("NAVISCOORD_INPUT_ROOTS", "")
    configured = [Path(value.strip().strip('"')).expanduser().resolve()
                  for value in roots.split(os.pathsep) if value.strip().strip('"')]
    return OutputPolicy(list(dict.fromkeys([*configured, *policy().roots])))


def file_evidence(raw: str | None, *, include_hash: bool = False) -> dict:
    if not raw or not Path(raw).is_absolute():
        return {"availability": "unverified"}
    try:
        path = input_policy().resolve_file(raw, overwrite=True, create_parents=False).path
    except PathPolicyError:
        return {"availability": "outside_approved_roots"}
    try:
        before = path.stat()
        with path.open("rb") as stream:
            digest = None
            if include_hash:
                hasher = sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(block)
                digest = hasher.hexdigest()
        after = path.stat()
    except FileNotFoundError:
        return {"availability": "missing"}
    except OSError:
        return {"availability": "inaccessible"}
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        return {"availability": "changed_during_inspection"}
    return {"availability": "available", "path": str(path), "size_bytes": after.st_size,
            "modified_ns": after.st_mtime_ns, "sha256": digest, "basis": "observed_on_disk"}


def info(state, target_id: str | None, *, offset: int = 0, limit: int = 50,
         expected_model_revision: str | None = None, include_hash: bool = False,
         path_ids: list[str] | None = None, expected_document_fingerprint: str | None = None,
         link_path_id: str | None = None, manifest_project: str | None = None, manifest: store.Ref | None = None) -> dict:
    bridge = state.bridge
    session = bridge.resolve_target(target_id) if target_id is not None else bridge.snapshot()
    bridge.require(InfoRoute, since=None, session=session)
    body = {"offset": offset, "limit": limit}
    if expected_model_revision is not None:
        body["expected_model_revision"] = expected_model_revision
    if path_ids:
        body.update(path_ids=path_ids, expected_document_fingerprint=expected_document_fingerprint)
    if link_path_id:
        body.update(link_path_id=link_path_id, expected_document_fingerprint=expected_document_fingerprint)
    result = bridge.call(InfoRoute, body, session=session, mutating=False)
    result["target_id"] = session.target_id
    for source in result.get("source_models", []):
        source["loaded_file"] = file_evidence(source.get("loaded_path"), include_hash=include_hash)
        if source.get("source_path") != source.get("loaded_path"):
            source["authoring_file"] = file_evidence(source.get("source_path"))
    if manifest:
        if not manifest_project:
            raise StateError("Specify the project that owns the federation manifest.")
        definition = store.REGISTRY.get(manifest_project, "federation_manifest", manifest.id, manifest.version)["definition"]
        for source in result.get("source_models", []):
            matches = [row for row in definition["sources"] if manifest_match(row, source)]
            if len(matches) == 1:
                item = matches[0]
                source.update(source_id=item["source_id"], discipline=item.get("discipline"), mapping_basis="project_manifest",
                              expected_revision=item.get("revision"), external_document_id=item.get("external_document_id"),
                              external_version_id=item.get("external_version_id"), version_verification="expected_only")
            elif matches:
                source["mapping_basis"] = "ambiguous_manifest"
    return result


def inventory(state, scope: Scope, *, include_hash: bool = False) -> dict:
    result = info(state, scope.target_id, limit=200, expected_model_revision=scope.expected_model_revision,
                  include_hash=include_hash)
    if result.get("fingerprint") != scope.expected_document_fingerprint:
        raise StateError("The active document differs from the requested federation.")
    sources = list(result.get("source_models", []))
    offset = result.get("next_offset")
    while offset is not None and len(sources) < MODEL_LIMIT:
        page = info(state, scope.target_id, offset=offset, limit=200,
                    expected_model_revision=scope.expected_model_revision, include_hash=include_hash)
        if page.get("fingerprint") != result["fingerprint"]:
            raise StateError("The federation changed during inventory capture.")
        sources.extend(page["source_models"])
        offset = page.get("next_offset")
    return {**result, "source_models": sources, "inventory_complete": offset is None, "next_offset": offset}


def stored_freshness(state, project_id, scope: Scope, result_ids: list[str]) -> dict:
    live = info(state, scope.target_id, limit=1, expected_model_revision=scope.expected_model_revision)
    if live.get("fingerprint") != scope.expected_document_fingerprint:
        raise StateError("The current document differs from the requested evidence scope.")
    rows = []
    for identifier in dict.fromkeys(result_ids):
        manifest = store.result(project_id, identifier) if project_id else engineering.STORE.manifest(identifier)
        if project_id is None and manifest["evidence"].get("project_id"):
            raise StateError("Supply the project that owns the requested evidence.")
        evidence = manifest["evidence"]
        observations = []
        for capture in [evidence, *(evidence.get(key) for key in ("capture", "capture_a", "capture_b", "view"))]:
            if isinstance(capture, dict) and capture.get("target_id") and capture.get("document_fingerprint"):
                observations.append(capture)
        basis = []
        for observation in observations:
            result = "current"
            if any(observation.get(key) and observation[key] != live.get(key) for key in (
                "target_id", "document_fingerprint", "model_revision", "analysis_revision"
            )):
                result = "historical"
            elif not (observation.get("model_revision") or observation.get("analysis_revision")):
                result = "unverified"
            basis.append(result)
        freshness = ("historical" if "historical" in basis else "current"
                     if basis and all(value == "current" for value in basis) else "unverified")
        rows.append({"result_id": identifier, "kind": manifest["kind"], "freshness": freshness,
                     "evidence_status": manifest["evidence_status"], "captured_utc": manifest["created_utc"]})
    return {"target_id": scope.target_id, "document_fingerprint": live["fingerprint"],
            "model_revision": live["model_revision"], "analysis_revision": live.get("analysis_revision"), "results": rows}


def native(state, project_id: str, scope: Scope, mode: str, *, operation: str | None = None,
           request: Contract | None = None, apply: Apply | None = None, approval: Approval | None = None) -> dict:
    bridge = state.bridge
    session = bridge.resolve_target(scope.target_id)
    guard = {"target_id": session.target_id, "project_id": project_id,
             "expected_document_fingerprint": scope.expected_document_fingerprint,
             "expected_model_revision": scope.expected_model_revision}
    if mode == "preview" and request is not None and operation and apply is None and approval is None:
        bridge.require(PreviewRoute, since=None, session=session)
        return bridge.call(PreviewRoute, {**guard, "operation": operation,
                           "request": request.model_dump(mode="json", exclude={"operation"}, exclude_none=True)},
                           session=session, mutating=False)
    if mode == "apply" and apply is not None and request is None and approval is None:
        engineering.writes_allowed()
        bridge.require(ApplyRoute, since=None, session=session)
        return bridge.submit_job(ApplyRoute, {**guard, **apply.model_dump()}, target_id=session.target_id, session=session)
    if mode in {"request_approval", "read_approval"} and approval is not None and apply is None and request is None:
        summary = json.loads(approval.approval_summary)
        if (summary.get("plan_id"), summary.get("target_id"), summary.get("project_id"), summary.get("model_revision")) != (
            approval.plan_id, session.target_id, project_id, scope.expected_model_revision
        ):
            raise StateError("The approval summary does not match this plan, project, or revision.")
        body = {"proposal_id": approval.approval_id, "target_id": session.target_id,
                "expected_document_fingerprint": scope.expected_document_fingerprint}
        if mode == "request_approval":
            body.update(project_id=project_id, record_kind="project_change", purpose="approve", summary=approval.approval_summary)
        return bridge.review_approval(session, body, stage=mode == "request_approval")
    raise StateError("Provide the inputs for the selected preview, approval, or apply operation.")


def refresh_inspection(state, scope: Scope, baseline: store.Ref | None, project_id: str) -> dict:
    current = inventory(state, scope, include_hash=True)
    registered = {} if baseline is None else {
        key_for(row): row for row in store.REGISTRY.get(project_id, "federation_manifest", baseline.id, baseline.version)["definition"]["sources"]
        if key_for(row) is not None
    }
    rows = []
    for model in current["source_models"]:
        evidence = model["loaded_file"]
        old = registered.get(key_for(model))
        availability = evidence["availability"]
        status = availability
        if availability == "available":
            status = "unverified"
            if old and old.get("sha256") and evidence.get("sha256"):
                status = "unchanged" if old["sha256"] == evidence["sha256"] else "changed"
        rows.append({"model_guid": model["model_guid"], "state": status, "observed": evidence,
                     "basis": "manifest_hash" if old and old.get("sha256") else "disk_observation"})
    return {"status": "inspected", "target_id": scope.target_id, "model_revision": current["model_revision"],
            "rows": rows, "complete": current["inventory_complete"], "selective_refresh": False}


def inspect_merge(state, scope: Scope, request: Merge) -> InspectedMerge:
    if not request.inspection_target or request.inspection_target == scope.target_id:
        raise StateError("Open the incoming file in a separate inspection session and specify that target.")
    inspected = info(state, request.inspection_target, limit=1)
    path = input_policy().resolve_file(request.path, overwrite=True, create_parents=False).path
    if (not inspected.get("path") or Path(inspected["path"]).resolve() != path or
            inspected.get("dirty_state") != "clean" or "coordination_inventory" not in inspected):
        raise StateError("The inspection target must contain the same authorized incoming document in a clean state.")
    return InspectedMerge(path=str(path), incoming_review=inspected["coordination_inventory"])


def inspect_relink(state, scope: Scope, request: Relink) -> dict:
    observation = inventory(state, scope)
    missing = [row for row in observation["source_models"] if row["loaded_file"]["availability"] != "available"]
    candidates = defaultdict(list)
    names = {Path(row["loaded_path"]).name.casefold() for row in missing if row.get("loaded_path")}
    count = 0
    complete = True
    for root in request.approved_search_roots:
        directory = input_policy().resolve_dir(root, create=False).path
        if not directory.is_dir():
            raise StateError("A configured reference search root is not available.")
        for parent, directories, files in os.walk(directory, followlinks=False):
            directories[:] = sorted(name for name in directories if
                                    Path(parent, name).resolve().is_relative_to(directory) and
                                    Path(parent, name).absolute() == Path(parent, name).resolve())
            count += len(files) + 1
            if count > 10000:
                complete = False
                break
            for filename in sorted(files):
                key = filename.casefold()
                if key in names and len(candidates[key]) < 32:
                    evidence = file_evidence(str(Path(parent, filename)), include_hash=True)
                    if evidence["availability"] == "available" and evidence not in candidates[key]:
                        candidates[key].append(evidence)
        if not complete:
            break
    return {"status": "inspected", "model_revision": observation["model_revision"], "search_complete": complete,
            "reference_coverage": observation["reference_coverage"], "apply": "requires_verified_mappings",
            "missing_sources": [{"model_guid": row["model_guid"], "loaded_path": row["loaded_path"],
                                 "availability": row["loaded_file"]["availability"],
                                 "candidates": candidates[Path(row["loaded_path"] or "").name.casefold()]}
                                for row in missing],
            "explicit_mappings": [{**mapping.model_dump(), "candidate": file_evidence(mapping.new_path, include_hash=True)}
                                  for mapping in request.mappings]}


def prepare_relink(request: Relink) -> RelinkPlan:
    if not request.source_path or not request.destination or not request.mappings:
        raise StateError("Identify the source NWF, distinct recovered destination, and explicit reference mappings.")
    for mapping in request.mappings:
        evidence = file_evidence(mapping.new_path, include_hash=True)
        if not mapping.expected_sha256 or evidence.get("sha256") != mapping.expected_sha256:
            raise StateError("Verify and supply each approved candidate's SHA-256 before previewing a relink.")
    return RelinkPlan(source_path=request.source_path, destination=request.destination,
                      replace_open=request.replace_open, mappings=request.mappings)


def key_for(row: dict) -> str | None:
    path = row.get("loaded_path") or row.get("path")
    if path:
        return str(path).replace("\\", "/").casefold()
    return None


def manifest_match(expected, observed):
    source_guid = expected.get("source_guid")
    path = key_for(expected)
    if not (source_guid or path):
        return False
    return ((not source_guid or source_guid.lower() == (observed.get("source_guid") or "").lower()) and
            (not path or path == key_for(observed)))


def manifest_findings(definition: Manifest, observed: dict) -> list[dict]:
    by_guid, by_path = defaultdict(list), defaultdict(list)
    for model in observed["source_models"]:
        if model.get("source_guid"):
            by_guid[model["source_guid"].lower()].append(model)
        if key := key_for(model):
            by_path[key].append(model)
    findings = []
    matched = set()

    def report(code, source=None, model=None, evidence=None, severity="warning"):
        findings.append({"code": code, "severity": severity, "source_id": source.source_id if source else None,
                         "model_guid": model.get("model_guid") if model else None, "evidence": evidence})

    for expected in definition.sources:
        expected_value = expected.model_dump(exclude_none=True)
        by_source = by_guid.get(expected.source_guid.lower(), []) if expected.source_guid else []
        by_file = by_path.get(key_for(expected_value), []) if expected.path else []
        if expected.source_guid and expected.path and (by_source or by_file):
            values = [model for model in by_source if model in by_file]
            if not values:
                report("source_identity_conflict", expected, evidence=expected_value, severity="error")
                continue
        else:
            values = by_source if expected.source_guid else by_file
        if len(values) != 1:
            code = "ambiguous_model" if values else "expected_model_missing" if observed["inventory_complete"] else "model_unverified"
            report(code, expected, evidence=[model["model_guid"] for model in values], severity="error")
            continue
        model = values[0]
        if model["model_guid"] in matched:
            report("duplicate_manifest_match", expected, model, severity="error")
        matched.add(model["model_guid"])
        file = model["loaded_file"]
        if file["availability"] != "available":
            report("source_" + file["availability"], expected, model, evidence=file, severity="error")
        if expected.sha256 and file.get("sha256") and expected.sha256 != file["sha256"]:
            report("source_hash_mismatch", expected, model, evidence={"expected": expected.sha256, "actual": file["sha256"]})
        if expected.revision or expected.external_version_id:
            report("loaded_revision_unverified", expected, model,
                   evidence={"expected_revision": expected.revision, "expected_external_version": expected.external_version_id})
        if expected.units and expected.units != model.get("units"):
            report("units_mismatch", expected, model, evidence={"expected": expected.units, "actual": model.get("units")})
        if expected.native_transform and any(abs(a - b) > definition.matrix_tolerance
                for before, after in zip(expected.native_transform, model["native_transform"], strict=True)
                for a, b in zip(before, after, strict=True)):
            report("transform_mismatch", expected, model, evidence={"actual": model["native_transform"]})
        if expected.discipline:
            report("discipline_content_unverified", expected, model, evidence={"expected": expected.discipline})
    disciplines = {source.discipline for source in definition.sources if source.discipline}
    for discipline in sorted(set(definition.expected_disciplines) - disciplines):
        report("discipline_missing_from_manifest", evidence={"discipline": discipline}, severity="error")
    for key, models in by_path.items():
        if len(models) > 1:
            report("duplicate_loaded_path", evidence={"path": key, "model_guids": [model["model_guid"] for model in models]})
    for model in observed["source_models"]:
        if model["model_guid"] not in matched:
            report("unexpected_model", model=model)
        if definition.name_pattern and not fnmatchcase(model.get("name") or "", definition.name_pattern):
            report("naming_pattern_mismatch", model=model,
                   evidence={"pattern": definition.name_pattern, "name": model.get("name")})
    return findings


def manifest_tool(state, project_id: str, operation: str, request: ManifestRequest | None,
                  scope: Scope | None, plan_id: str | None) -> dict:
    kind = "federation_manifest"
    if operation == "list":
        return {"records": store.REGISTRY.current(project_id, kind)}
    if operation == "apply_import" and plan_id and request is None:
        return store.REGISTRY.apply(project_id, kind, plan_id)
    if request is None:
        raise StateError("Supply an explicit manifest ID and operation inputs.")
    if operation == "preview_import":
        if (request.manifest is None) == (request.path is None):
            raise StateError("Supply a single inline manifest or an approved input file.")
        definition = request.manifest
        if definition is None:
            path = input_policy().resolve_file(request.path, overwrite=True, create_parents=False).path
            with path.open("rb") as stream:
                data = stream.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                raise StateError("The manifest exceeds 2 MiB.")
            definition = Manifest.model_validate_json(data)
        if any(count > 1 for count in Counter(row.source_id for row in definition.sources).values()):
            raise StateError("Manifest source IDs must be unique.")
        if any(not (row.path or row.source_guid or row.external_document_id) for row in definition.sources):
            raise StateError("Each manifest entry needs at least one source locator.")
        return store.REGISTRY.preview(project_id, kind, [
            store.change(request.manifest_id, request.expected_version, {"definition": definition.model_dump(mode="json")}, "import")
        ])
    record = store.REGISTRY.get(project_id, kind, request.manifest_id, request.version)
    if operation == "inspect":
        return record
    if operation == "export":
        engineering.writes_allowed()
        if not request.path or Path(request.path).suffix.lower() != ".json":
            raise StateError("Supply an approved .json destination.")
        output = policy().resolve_file(request.path)
        output.write_text(engineering.encode(record["definition"]) + "\n")
        return {**output.to_json(), "manifest": {"id": request.manifest_id, "version": record["version"]}}
    if scope is None:
        raise StateError("Supply a revision-bound federation for comparison.")
    definition = Manifest.model_validate(record["definition"])
    observed = inventory(state, scope, include_hash=any(row.sha256 for row in definition.sources))
    findings = manifest_findings(definition, observed)
    return {"status": "inspected", "manifest_id": request.manifest_id, "manifest_version": record["version"],
            "target_id": scope.target_id, "model_revision": observed["model_revision"], "findings": findings,
            "coverage": {"loaded_inventory_complete": observed["inventory_complete"],
                         "references": observed["reference_coverage"], "loaded_versions": "unverified",
                         "discipline_content": "unverified"},
            "proposed_changes": [{"finding": row, "status": "requires_review"} for row in findings]
            if operation == "propose_changes" else []}
