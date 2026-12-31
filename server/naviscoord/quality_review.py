"""Project requirements, review workflow and operator decision contracts."""

from __future__ import annotations

import csv
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, Field, model_validator

from . import engineering_results as eng
from . import quality_store as store
from . import quality_validation as validation
from .engineering_measure import Vector
from .paths import policy
from .section_tools import Contract, Name
from .state import StateError

RegisterOp = Literal["list", "get", "preview", "apply"]
ApprovalOp = Literal["request_decision", "collect_decision"]
IssueStatus = Literal["open", "resolved", "reopened", "superseded"]
IssueSource = Literal["manual", "validation", "measurement", "clash", "revision", "quantity", "bcf"]
EvidenceKind = Literal["finding", "measurement", "clearance", "viewpoint", "image", "clash", "revision",
                       "quantity", "model_item", "coordinates", "document"]


class ViewReference(Contract):
    target_id: Name
    document_fingerprint: Name
    model_revision: Name


class Evidence(Contract):
    kind: EvidenceKind
    result_id: eng.ResultId | None = None
    reference: Name | None = None
    points_m: list[Vector] = Field(default_factory=list, max_length=8)
    path_ids: list[Name] = Field(default_factory=list, max_length=128)
    view: ViewReference | None = None

    @model_validator(mode="after")
    def identifiable(self):
        if not (self.result_id or self.reference or self.points_m or self.path_ids):
            raise ValueError("Supply an evidence reference, result ID, path or location.")
        if self.path_ids and not self.view:
            raise ValueError("Live element paths require their target, document and revision.")
        return self


class DecisionRequest(Contract):
    record: store.Ref
    target_id: Name
    expected_document_fingerprint: Name
    purpose: Literal["approve", "revoke", "verify_resolution"] = "approve"


class Requirement(Contract):
    id: store.Key
    title: store.Text
    description: store.Text
    source: store.SourceLocator
    discipline: store.Key | None = None
    category: store.Key | None = None
    milestone: store.Key | None = None
    scope: store.Text | None = None
    criteria: store.Text
    thresholds: list[validation.Criterion] = Field(default_factory=list, max_length=32)
    exceptions: store.Text | None = None
    verification: Literal["model", "manual", "external", "mixed"] = "model"


class RequirementChange(Contract):
    action: Literal["save", "supersede", "withdraw", "import"] = "save"
    id: store.Key | None = None
    expected_version: int = Field(default=0, ge=0)
    definition: Requirement | None = None
    import_path: store.FilePath | None = None


class RegisterFilters(Contract):
    text: store.Text | None = None
    discipline: store.Key | None = None
    category: store.Key | None = None
    milestone: store.Key | None = None
    status: store.Key | None = None
    register_id: store.Key | None = None
    verification: Literal["model", "manual", "external", "mixed"] | None = None
    source_document: store.Text | None = None


class MappingRequest(Contract):
    requirement: store.Ref
    rules: list[validation.Rule] = Field(default_factory=list, max_length=64)
    expected_version: int = Field(default=0, ge=0)
    missing_inputs: list[store.Text] = Field(default_factory=list, max_length=32)


class TraceRequest(Contract):
    submission_revision: store.Key
    register_id: store.Key | None = None
    run_ids: list[eng.ResultId] = Field(default_factory=list, max_length=64)
    filters: RegisterFilters | None = None


class FindingRef(Contract):
    result_id: eng.ResultId
    finding_id: eng.ResultId


class IssueInput(Contract):
    title: store.Text
    description: store.Text
    discipline: store.Key | None = None
    category: store.Key | None = None
    source_model: Name | None = None
    level: Name | None = None
    severity: validation.Severity = "medium"
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    assignee: store.Key | None = None
    due_date: AwareDatetime | None = None
    source: IssueSource = "manual"
    submission_revision: store.Key
    requirements: list[store.Ref] = Field(default_factory=list, max_length=32)
    evidence: list[Evidence] = Field(default_factory=list, max_length=64)


class IssuePatch(Contract):
    title: store.Text | None = None
    description: store.Text | None = None
    discipline: store.Key | None = None
    category: store.Key | None = None
    source_model: Name | None = None
    level: Name | None = None
    severity: validation.Severity | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    assignee: store.Key | None = None
    due_date: AwareDatetime | None = None
    status: Literal["open", "reopened", "superseded"] | None = None
    proposed_resolution: store.Text | None = None
    comment: store.Text | None = None
    evidence: list[Evidence] = Field(default_factory=list, max_length=64)
    related: list[store.Key] = Field(default_factory=list, max_length=32)
    duplicate_of: store.Key | None = None


class IssueChange(Contract):
    create: list[IssueInput] = Field(default_factory=list, max_length=100)
    publish_findings: list[FindingRef] = Field(default_factory=list, max_length=100)
    discipline: store.Key | None = None
    assignee: store.Key | None = None
    issue: store.Ref | None = None
    patch: IssuePatch | None = None

    @model_validator(mode="after")
    def operation(self):
        if bool(self.issue) != bool(self.patch) or sum(map(bool, (self.create, self.publish_findings, self.issue))) != 1:
            raise ValueError("Choose one issue operation.")
        return self


class IssueFilters(Contract):
    text: store.Text | None = None
    discipline: store.Key | None = None
    source_model: Name | None = None
    level: Name | None = None
    category: store.Key | None = None
    severity: validation.Severity | None = None
    assignee: store.Key | None = None
    status: IssueStatus | None = None
    source: IssueSource | None = None
    priority: Name | None = None
    external_id: Name | None = None
    requirement_id: store.Key | None = None
    rule_id: store.Key | None = None
    submission_revision: store.Key | None = None
    evidence_id: Name | None = None


class Waiver(Contract):
    id: store.Key
    rule_id: store.Key
    finding: FindingRef | None = None
    requirement: store.Ref | None = None
    scope: list[Evidence] = Field(default_factory=list, max_length=32)
    evidence: list[Evidence] = Field(default_factory=list, max_length=32)
    reason: store.Text
    requested_by: store.Key | None = None
    revisions: list[store.Key] = Field(min_length=1, max_length=64)
    expires_on: date | None = None

    @model_validator(mode="after")
    def bounded_scope(self):
        if not (self.finding or self.requirement or self.scope):
            raise ValueError("A waiver needs a finding, requirement, or bounded scope.")
        return self


class WaiverChange(Contract):
    action: Literal["request", "withdraw"] = "request"
    expected_version: int = Field(default=0, ge=0)
    waiver: Waiver


def decision(state, project, kind, operation, request):
    if request is None:
        raise StateError("Specify a record version and the intended Navisworks target.")
    eng.writes_allowed()
    row = store.REGISTRY.get(project, kind, request.record.id, request.record.version)
    session = state.bridge.resolve_target(request.target_id)
    fingerprint = state.require_mutable(request.expected_document_fingerprint, session=session)
    semantics = {"issue": {"verify_resolution"}, "waiver": {"approve", "revoke"},
                 "requirement": {"approve"}, "mapping": {"approve"}, "template": {"approve"}}
    if request.purpose not in semantics[kind]:
        raise StateError("This record does not support the selected engineer decision.")
    allowed = {"draft"} if kind in {"requirement", "mapping", "template"} else {"pending"}
    if kind == "issue":
        allowed = {"open", "reopened"} if row.get("proposed_resolution") else set()
    if request.purpose == "revoke":
        allowed = {"approved"}
    if row["status"] not in allowed:
        raise StateError("The selected record version is unavailable for this decision.")
    if kind == "mapping" and row.get("missing_inputs"):
        raise StateError("Resolve the missing mapping inputs before seeking approval.")
    if kind == "waiver" and effective_waiver(row) == "expired":
        raise StateError("The waiver period has already expired.")
    proposal_id = store.digest([project, kind, request.model_dump(mode="json"), fingerprint])
    payload = {"proposal_id": proposal_id, "expected_document_fingerprint": fingerprint, "target_id": session.target_id}
    if operation == "request_decision":
        payload.update(project_id=project, record_kind=kind, purpose=request.purpose,
                       summary=eng.encode(row))
    reply = state.bridge.review_approval(session, payload, stage=operation == "request_decision")
    if "error" in reply or reply.get("status") != "decided":
        return reply
    result = reply.get("decision") or {}
    if result.get("proposal_id") != proposal_id or result.get("decision") not in {"approve", "reject"} or not result.get("operator"):
        raise StateError("The bridge returned an invalid operator decision.")
    record = store.REGISTRY.record_decision(project, kind, request.record.id, request.record.version, result)
    return {"status": "completed", "record": record}


def import_requirements(path, register_id):
    if not path:
        raise StateError("Specify a structured requirements import path.")
    if Path(path).suffix.lower() == ".csv":
        approved = policy().resolve_file(path, overwrite=True, create_parents=False)
        with approved.path.open("r", encoding="utf-8-sig", newline="") as stream:
            if approved.path.stat().st_size > 8 * 1024 * 1024:
                raise StateError("The register exceeds the import size limit.")
            raw = [{"source": {"document": row.pop("source_document"), "revision": row.pop("source_revision"),
                               "locator": row.pop("source_locator")}, **{k: v for k, v in row.items() if v}}
                   for row in csv.DictReader(stream)]
    else:
        document = validation.read_json(path)
        if document.get("schema") != "naviscoord.requirements/1":
            raise StateError("Unsupported requirements register schema.")
        raw = document.get("requirements")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 1000:
        raise StateError("Import between 1 and 1,000 requirements at a time.")
    return [requirement_record(Requirement.model_validate(row), register_id, 0, "save") for row in raw]


def requirement_record(definition, register_id, version, action):
    raw = definition.model_dump(mode="json")
    return store.change(definition.id, version, {**raw, "definition": raw, "register_id": register_id,
                         "source_document": definition.source.document, "status": {
                             "save": "draft", "supersede": "superseded", "withdraw": "withdrawn"}[action]}, action)


def requirement_changes(project, register_id, request):
    if not request:
        raise StateError("Supply a proposed register change.")
    if request.action == "import":
        return import_requirements(request.import_path, register_id)
    definition = request.definition
    if request.action != "save" or request.expected_version:
        key = request.id or (definition.id if definition else None)
        current = store.REGISTRY.get(project, "requirement", key, request.expected_version)
        if current["register_id"] != register_id:
            raise StateError("The requirement belongs to another register.")
        if request.action != "save":
            definition = Requirement.model_validate(current["definition"])
    if definition is None or (request.id and request.id != definition.id):
        raise StateError("Supply the identified requirement definition.")
    return [requirement_record(definition, register_id, request.expected_version, request.action)]


def export_requirements(project, register_id, path, overwrite):
    rows = [row["definition"] for row in store.REGISTRY.current(project, "requirement") if row["register_id"] == register_id]
    if Path(path).suffix.lower() == ".csv":
        eng.writes_allowed()
        output = policy().resolve_file(path, overwrite=overwrite)
        fields = ("id", "title", "description", "source_document", "source_revision", "source_locator",
                  "discipline", "category", "milestone", "scope", "criteria", "exceptions", "verification")
        with output.staged_write() as staging, staging.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            for row in rows:
                data = {**row, **{f"source_{key}": val for key, val in row["source"].items()}}
                writer.writerow(eng.csv_cell(data.get(field)) for field in fields)
        return {**output.to_json(), "row_count": len(rows), "omitted_fields": ["thresholds"]}
    return {**validation.write_json(path, {"schema": "naviscoord.requirements/1", "requirements": rows}, overwrite),
            "row_count": len(rows)}


def mapping_changes(project, request):
    if request is None:
        raise StateError("Supply a requirement mapping proposal.")
    requirement = store.REGISTRY.get(project, "requirement", request.requirement.id, request.requirement.version)
    if requirement["status"] != "approved":
        raise StateError("Approve the source requirement before mapping it.")
    issues = list(request.missing_inputs)
    if not request.rules and requirement["verification"] in {"model", "mixed"}:
        issues.append("A model verification method requires an executable check.")
    if len({rule.id for rule in request.rules}) != len(request.rules):
        raise StateError("Mapping rule IDs must be unique.")
    rules = []
    for rule in request.rules:
        if rule.source and rule.source.model_dump() != requirement["source"]:
            issues.append(f"Rule {rule.id} has a different source locator.")
        proposed = rule.model_copy(update={"requirement": request.requirement,
                                          "source": store.SourceLocator.model_validate(requirement["source"])})
        if rule.check and rule.check.op == "range" and requirement.get("thresholds"):
            allowed = [validation.Criterion.model_validate(item) for item in requirement["thresholds"]]
            if rule.check not in allowed:
                issues.append(f"Rule {rule.id} has numerical criteria that differ from the structured requirement.")
        rules.append(proposed.model_dump(mode="json"))
    if request.rules and all(rule.method in {"manual", "external"} for rule in request.rules) and requirement["verification"] == "model":
        issues.append("The requirement calls for model verification and no executable check was supplied.")
    return [store.change(request.requirement.id, request.expected_version,
                         {"status": "draft", "requirement": request.requirement.model_dump(), "rules": rules,
                          "missing_inputs": issues, "rule_signatures": {rule["id"]: store.digest(rule) for rule in rules}},
                         "propose_mapping")]


def verify_evidence(project, links):
    for link in links:
        result_id = link.get("result_id")
        if result_id:
            store.result(project, result_id, allow_legacy=True)


def issue_changes(project, request):
    if not request:
        raise StateError("Supply the proposed issue changes.")
    if request.create:
        changes = []
        for issue in request.create:
            data = issue.model_dump(mode="json")
            verify_evidence(project, data["evidence"])
            for requirement in issue.requirements:
                store.REGISTRY.get(project, "requirement", requirement.id, requirement.version)
            if issue.source == "validation":
                raise StateError("Publish validation issues through explicit finding references.")
            changes.append(store.change(uuid4().hex, 0, {**data, "status": "open", "findings": [], "comments": []}, "create"))
        return changes
    if request.publish_findings:
        changes = {}
        current = {issue["id"]: issue for issue in store.REGISTRY.current(project, "issue")}
        for ref in request.publish_findings:
            manifest, finding = validation.get_finding(project, ref.result_id, ref.finding_id)
            if finding["outcome"] not in {"fail", "indeterminate"}:
                raise StateError("Select failing or indeterminate findings for issue publication.")
            dedup = "finding-" + store.digest(ref.model_dump())[:32]
            if dedup in current:
                issue = current[dedup]
                changes[dedup] = store.change(dedup, 0, issue, "publish_existing")
                continue
            capture = manifest["evidence"]["capture"]
            view = {key: capture.get(key) for key in ("target_id", "document_fingerprint", "model_revision")}
            has_view = all(view.values()) and finding.get("path_id")
            link = {"kind": "finding", "result_id": ref.result_id, "reference": ref.finding_id,
                    **({"path_ids": [finding["path_id"]], "view": view} if has_view else {})}
            related = []
            if finding.get("identity"):
                related = [issue["id"] for issue in current.values() if issue.get("identity") == finding["identity"]
                           and issue.get("rule_id") == finding["rule_id"] and finding.get("source_guid")
                           and issue.get("source_guid") == finding["source_guid"]]
            data = {"title": finding["rule_name"], "description": "Published from validation evidence.",
                    "status": "open", "priority": "normal", "source": "validation", "dedup_key": dedup,
                    "findings": [ref.model_dump()], "comments": [], "evidence": [link],
                    "submission_revision": manifest["evidence"]["submission_revision"],
                    "discipline": request.discipline or finding.get("discipline"), "assignee": request.assignee,
                    "requirements": [finding["requirement"]] if finding.get("requirement") else [],
                    "related": related[:32], **{key: finding.get(key) for key in (
                        "category", "source_model", "level", "severity", "rule_id", "identity", "source_guid",
                        "verified_ifc_global_ids")}}
            changes[dedup] = store.change(dedup, 0, data, "publish_finding")
        return list(changes.values())
    ref, patch = request.issue, request.patch
    row = store.REGISTRY.get(project, "issue", ref.id, ref.version)
    raw = patch.model_dump(exclude_unset=True, mode="json")
    comment = raw.pop("comment", None)
    if comment:
        row["comments"] = [*row.get("comments", []), {"body": comment, "author": None,
                                                     "created_at": store.timestamp(), "origin": "mcp"}]
    if raw.get("status") == "reopened" and row["status"] != "resolved":
        raise StateError("Reopen a previously resolved issue.")
    if raw.get("status") == "open" and row["status"] not in {"open", "reopened"}:
        raise StateError("Use the explicit reopen transition for a resolved issue.")
    if raw.get("status") in {"open", "reopened", "superseded"}:
        row["resolution_verified"] = False
    for linked in [*patch.related, *([patch.duplicate_of] if patch.duplicate_of else [])]:
        if linked == ref.id:
            raise StateError("An issue cannot link to itself.")
        store.REGISTRY.get(project, "issue", linked)
    if "evidence" in raw:
        verify_evidence(project, raw["evidence"])
        raw["evidence"] = [*row.get("evidence", []), *raw["evidence"]]
    return [store.change(ref.id, ref.version, {**row, **raw}, "update")]


def issues(project, filters):
    selected = filters.model_dump(exclude_none=True) if filters else {}
    req = selected.pop("requirement_id", None)
    evidence_id = selected.pop("evidence_id", None)
    return [row for row in store.REGISTRY.current(project, "issue") if store.matches(row, selected)
            and (not req or any(link["id"] == req for link in row.get("requirements", [])))
            and (not evidence_id or any(evidence_id in [link.get("reference"), link.get("result_id"), *link.get("path_ids", [])]
                                        for link in row.get("evidence", [])))]


def issue_query(project, issue_id, version, filters, limit, cursor):
    if issue_id:
        return store.dispatch(project, "issue", "get", record_id=issue_id, version=version, limit=limit, cursor=cursor)
    rows = issues(project, filters)
    filter_key = filters.model_dump() if filters else None
    return {**store.page(rows, [project, filter_key, [(row["id"], row["version"]) for row in rows]], limit, cursor),
            "groups": store.grouped(rows, ("status", "severity", "discipline", "category", "source_model", "level", "assignee"))}


def waiver_changes(project, request):
    if request is None:
        raise StateError("Supply a proposed waiver.")
    waiver = request.waiver
    raw = waiver.model_dump(mode="json")
    verify_evidence(project, [*raw["scope"], *raw["evidence"]])
    if waiver.requirement:
        store.REGISTRY.get(project, "requirement", waiver.requirement.id, waiver.requirement.version)
    if waiver.finding:
        manifest, finding = validation.get_finding(project, waiver.finding.result_id, waiver.finding.finding_id)
        if finding["rule_id"] != waiver.rule_id or manifest["evidence"]["submission_revision"] not in waiver.revisions:
            raise StateError("The waiver rule and revisions must cover the selected finding.")
    if request.action == "withdraw":
        current = store.REGISTRY.get(project, "waiver", waiver.id, request.expected_version)
        if current["status"] != "pending":
            raise StateError("An approved waiver requires operator revocation.")
        raw = current
    return [store.change(waiver.id, request.expected_version,
                         {**raw, "status": "withdrawn" if request.action == "withdraw" else "pending"}, request.action)]


def effective_waiver(row):
    expiry = row.get("expires_on")
    if row["status"] in {"pending", "approved"} and expiry and date.fromisoformat(expiry) < datetime.now(timezone.utc).date():
        return "expired"
    return row["status"]


def trace(project, request):
    eng.writes_allowed()
    requirements = store.REGISTRY.current(project, "requirement")
    mappings = {row["id"]: row for row in store.REGISTRY.current(project, "mapping")}
    approved_waivers = [row for row in store.REGISTRY.current(project, "waiver")
                        if effective_waiver(row) == "approved" and request.submission_revision in row["revisions"]]
    all_issues = issues(project, IssueFilters(submission_revision=request.submission_revision))
    runs = [store.result(project, key, {"validation_run"}) for key in request.run_ids]
    if any(run["evidence"]["submission_revision"] != request.submission_revision for run in runs):
        raise StateError("Every selected run must belong to the requested submission revision.")
    live_bases = {(run["evidence"]["capture"].get("document_fingerprint"), run["evidence"]["capture"].get("model_revision"))
                  for run in runs}
    if len(live_bases) > 1:
        raise StateError("Select runs from the same captured model revision.")
    filters = request.filters.model_dump(exclude_none=True) if request.filters else {}
    rows = []
    for requirement in requirements:
        key = requirement["id"]
        if (request.register_id and requirement["register_id"] != request.register_id) or not store.matches(requirement, filters):
            continue
        ref = {"id": key, "version": requirement["version"]}
        mapping = mappings.get(key)
        approved = mapping and mapping["status"] == "approved" and mapping.get("requirement") == ref
        rule_results, evidence = [], []
        mandatory = [rule for rule in mapping["rules"] if rule["mandatory"]] if approved else []
        for rule in mandatory:
            eligible = []
            for run in runs:
                result = run["evidence"]["rules"].get(rule["id"])
                if result and result.get("requirement") == ref and result.get("signature") == mapping["rule_signatures"][rule["id"]]:
                    eligible.append((run, result))
            if not eligible:
                rule_results.append({"rule_id": rule["id"], "status": "not_evaluated"})
                continue
            rule_outcomes = []
            for run, result in eligible:
                outcomes = result["outcomes"]
                status = ("fail" if outcomes["fail"] else "pass" if result.get("coverage_complete") and outcomes["pass"]
                          else "not_applicable" if result.get("coverage_complete") and outcomes["not_applicable"]
                          else "indeterminate")
                rule_outcomes.append(status)
                evidence.append({"result_id": run["result_id"], "rule_id": rule["id"], "outcomes": outcomes})
            status = "indeterminate" if len(set(rule_outcomes)) > 1 else rule_outcomes[0]
            rule_results.append({"rule_id": rule["id"], "status": status})
        statuses = {rule["status"] for rule in rule_results}
        technical = "awaiting_approval"
        if requirement["status"] in {"withdrawn", "superseded"}:
            technical = requirement["status"]
        elif requirement["status"] == "approved":
            if requirement["verification"] in {"external", "manual"}:
                technical = requirement["verification"] + "_verification"
            elif not approved:
                technical = "unmapped"
            elif "fail" in statuses:
                technical = "fail"
            elif requirement["verification"] == "mixed":
                technical = "manual_or_external_verification"
            elif statuses and statuses <= {"pass", "not_applicable"}:
                technical = "pass" if "pass" in statuses else "not_applicable"
            else:
                technical = "incomplete"
        waivers = [{"id": waiver["id"], "version": waiver["version"], "rule_id": waiver["rule_id"],
                    "finding": waiver.get("finding"), "scope": waiver.get("scope"),
                    "reason": waiver["reason"], "decision": waiver.get("decision")}
                   for waiver in approved_waivers if waiver.get("requirement") == ref or
                   any(waiver["rule_id"] == rule["rule_id"] and waiver.get("finding") and
                       any(link["result_id"] == waiver["finding"]["result_id"] and link["rule_id"] == rule["rule_id"]
                           for link in evidence) for rule in rule_results)]
        rows.append({"kind": "requirement", "requirement_id": key, "status": technical, "requirement": ref,
                     "title": requirement["title"], "source": requirement["source"], "criteria": requirement["criteria"],
                     "discipline": requirement.get("discipline"), "milestone": requirement.get("milestone"),
                     "source_document": requirement["source_document"], "rule_results": rule_results,
                     "mandatory_complete": bool(statuses) and statuses <= {"pass", "fail", "not_applicable"},
                     "evidence": evidence, "approved_waivers": waivers,
                     "acceptance_disposition": "review_exception_scope" if waivers and technical != "pass" else
                     "criteria_met" if technical == "pass" else "review_required",
                     "related_issues": [row["id"] for row in all_issues if ref in row.get("requirements", [])]})
    return store.create_result(project, "requirements_traceability", {
        "submission_revision": request.submission_revision, "register_id": request.register_id,
        "runs": request.run_ids, "groups": store.grouped(rows, ("status", "discipline", "source_document", "milestone")),
        "mandatory_complete_count": sum(row["mandatory_complete"] for row in rows),
    }, rows)
