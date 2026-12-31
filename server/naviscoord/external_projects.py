"""Allowlisted project integrations over documented APS and BCF APIs."""

from __future__ import annotations

from hashlib import sha1, sha256
import json
import os
from pathlib import Path
from typing import Annotated, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from pydantic import Field, ValidationError

from . import engineering_results as engineering
from . import quality_store as store
from .paths import OutputPolicy, policy
from .project_management import input_policy
from .section_tools import Contract, Name
from .state import StateError

CONFIG_VAR = "NAVISCOORD_EXTERNAL_CONNECTIONS"
APS = "https://developer.api.autodesk.com"
MAX_METADATA = 8 * 1024 * 1024
MAX_DOWNLOAD = 4 * 1024 * 1024 * 1024
MODEL_FORMATS = {".nwc", ".nwd", ".nwf", ".rvt", ".dwg", ".ifc", ".stl"}
Page = Annotated[int, Field(ge=0, le=10000)]


class ProjectAccess(Contract):
    hub_id: Name
    folder_ids: list[Name] = Field(default_factory=list, max_length=1000)
    coordination_container_id: Name | None = None
    issues_container_id: Name | None = None


class Connection(Contract):
    id: store.Key
    provider: Literal["forma", "bim360", "bcf"]
    token_env: Annotated[str, Field(pattern=r"^NAVISCOORD_TOKEN_[A-Z0-9_]{1,80}$")]
    projects: dict[Name, ProjectAccess] = Field(default_factory=dict)
    bcf_base: Name | None = None
    bcf_project_ids: list[Name] = Field(default_factory=list, max_length=100)
    staging_root: store.FilePath | None = None
    write_operations: list[Literal["forma_create_issues", "forma_add_issue_comments",
                                   "forma_upload_new", "forma_upload_version", "bcf_create_topics"]] = Field(default_factory=list, max_length=5)


def configured() -> dict[str, Connection]:
    name = os.environ.get(CONFIG_VAR)
    if not name:
        return {}
    try:
        path = Path(name)
        if not path.is_absolute():
            raise ValueError("absolute path required")
        with path.open("rb") as stream:
            raw = stream.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise ValueError("configuration limit exceeded")
        payload = json.loads(raw)
        if not isinstance(payload, list) or len(payload) > 64:
            raise ValueError("expected a bounded list of connection definitions")
        entries = [Connection.model_validate(row) for row in payload]
        if len({entry.id for entry in entries}) != len(entries):
            raise ValueError("duplicate connection ID")
        for entry in entries:
            if entry.provider == "bcf" and (not entry.bcf_base or not entry.bcf_project_ids):
                raise ValueError("BCF connection requires base and project IDs")
            if entry.bcf_base:
                parts = urlsplit(entry.bcf_base)
                if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password or
                        parts.query or parts.fragment or any(part in {"..", "."} for part in parts.path.split("/"))):
                    raise ValueError("invalid BCF base")
        return {entry.id: entry for entry in entries}
    except (ValueError, OSError, ValidationError):
        raise StateError(f"Review the operator-managed {CONFIG_VAR} configuration.") from None


def connection(identifier: str, project_id: str | None = None, *, provider="aps") -> tuple[Connection, ProjectAccess | None]:
    entries = configured()
    if identifier not in entries:
        raise StateError("The requested external connection is not configured.")
    conn = entries[identifier]
    if (provider == "bcf") != (conn.provider == "bcf"):
        raise StateError("The connection uses a different provider protocol.")
    if project_id is None:
        return conn, None
    if conn.provider == "bcf":
        if project_id not in conn.bcf_project_ids:
            raise StateError("The BCF project is outside the configured connection scope.")
        return conn, None
    if project_id not in conn.projects:
        raise StateError("The Autodesk project is outside the configured connection scope.")
    return conn, conn.projects[project_id]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def response(url, *, token=None, method="GET", data=None, content_type=None, length=None):
    headers = {"Accept": "application/json"} if token else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
        if token:
            headers["Accept"] = content_type
    if length is not None:
        headers["Content-Length"] = str(length)
    try:
        return build_opener(NoRedirect()).open(Request(url, data=data, headers=headers, method=method), timeout=30)
    except HTTPError as error:
        status = error.code
        error.close()
        raise StateError(f"The external provider returned HTTP {status}.") from None
    except (URLError, OSError, ValueError):
        raise StateError("The external provider could not be reached.") from None


def get(conn: Connection, path: str, params: dict | None = None):
    return request_json(conn, path, params=params)


def request_json(conn: Connection, path: str, *, params: dict | None = None, payload: dict | None = None,
                 content_type="application/json"):
    token = os.environ.get(conn.token_env)
    if not token:
        raise StateError("The configured connection requires an authorized user token.")
    origin = conn.bcf_base.rstrip("/") if conn.provider == "bcf" else APS
    url = origin + "/" + path.lstrip("/")
    if params:
        url += "?" + urlencode(params)
    if payload is None:
        stream = response(url, token=token)
    else:
        stream = response(url, token=token, method="POST", data=engineering.encode(payload).encode("utf-8"),
                          content_type=content_type)
    with stream:
        data = stream.read(MAX_METADATA + 1)
    if len(data) > MAX_METADATA:
        raise StateError("The external provider response exceeded the metadata limit.")
    try:
        return json.loads(data)
    except ValueError:
        raise StateError("The external provider returned invalid JSON.") from None


def segment(value: str) -> str:
    if not value or value in {".", ".."} or any(char in value for char in "\r\n\\"):
        raise StateError("The supplied provider identifier is invalid.")
    return quote(value, safe="")


def project_uuid(project_id: str) -> str:
    return segment(project_id.removeprefix("b."))


def clean_metadata(value):
    if isinstance(value, list):
        return [clean_metadata(item) for item in value]
    if isinstance(value, dict):
        disallowed = {"href", "url", "nexturl", "token", "accesstoken", "refreshtoken", "authorization", "cookie"}
        return {key: clean_metadata(item) for key, item in value.items()
                if key.lower().replace("_", "") not in disallowed}
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        url = urlsplit(value)
        if url.query or url.username or url.password:
            return None
    return value


def status(connection_id=None, probe=False):
    entries = configured()
    if connection_id is not None:
        if connection_id not in entries:
            return {"status": "not_configured", "connections": []}
        entries = {connection_id: entries[connection_id]}
    rows = []
    for conn in entries.values():
        token = bool(os.environ.get(conn.token_env))
        row = {"id": conn.id, "provider": conn.provider, "configuration": "configured",
               "authentication": "token_available_unverified" if token else "credentials_unavailable",
               "scope": list(conn.bcf_project_ids if conn.provider == "bcf" else conn.projects),
               "operations": (["bcf_inspect"] if conn.provider == "bcf" else
                              ["project_list", "document_browse", "version_compare", "coordination_read", "issue_read"] +
                              (["download"] if conn.staging_root else [])),
               "connectivity": "unverified", "configured_write_operations": conn.write_operations}
        if probe and token:
            try:
                get(conn, "bcf/3.0/projects" if conn.provider == "bcf" else "project/v1/hubs")
                row["authentication"], row["connectivity"] = "authenticated", "reachable"
            except StateError as error:
                row["connectivity"] = str(error)
        rows.append(row)
    return {"status": "inspected" if rows else "not_configured", "connections": rows}


class DocumentQuery(Contract):
    connection_id: store.Key
    operation: Literal["list_projects", "browse", "versions", "compare_versions"]
    project_id: Name | None = None
    folder_id: Name | None = None
    item_id: Name | None = None
    version_id: Name | None = None
    local_path: store.FilePath | None = None
    page: Page = 0


def item_metadata(conn, access, project_id, item_id):
    if not item_id:
        raise StateError("Supply a file lineage ID.")
    prefix = f"data/v1/projects/{segment(project_id)}"
    item = get(conn, f"{prefix}/items/{segment(item_id)}").get("data", {})
    parent = item.get("relationships", {}).get("parent", {}).get("data", {}).get("id")
    if item.get("id") != item_id or parent not in access.folder_ids:
        raise StateError("The item could not be verified inside an approved folder.")
    return prefix, item


def version_metadata(conn, access, project_id, item_id, version_id):
    prefix, _ = item_metadata(conn, access, project_id, item_id)
    version = get(conn, f"{prefix}/versions/{segment(version_id)}").get("data", {})
    lineage = version.get("relationships", {}).get("item", {}).get("data", {}).get("id")
    if version.get("id") != version_id or lineage != item_id:
        raise StateError("The selected version could not be verified against the file lineage.")
    return prefix, version


def documents(request: DocumentQuery):
    conn, access = connection(request.connection_id, request.project_id)
    if request.operation == "list_projects":
        approved = set(conn.projects)
        hubs = {value.hub_id for value in conn.projects.values()}
        rows = []
        for hub in sorted(hubs):
            result = get(conn, f"project/v1/hubs/{segment(hub)}/projects", {"page[number]": request.page})
            rows.extend(row for row in result.get("data", []) if row.get("id") in approved)
        return {"status": "inspected", "provider": conn.provider, "page": request.page, "projects": clean_metadata(rows)}
    if access is None:
        raise StateError("Supply one explicit configured Autodesk project ID.")
    project_id = request.project_id
    prefix = f"data/v1/projects/{segment(project_id)}"
    pagination = {"page[number]": request.page, "page[limit]": 100}
    if request.operation == "browse":
        if request.folder_id is None:
            return {"status": "inspected", "project_id": project_id, "approved_folder_ids": access.folder_ids}
        if request.folder_id not in access.folder_ids:
            raise StateError("Select an approved folder ID.")
        result = get(conn, f"{prefix}/folders/{segment(request.folder_id)}/contents", pagination)
    elif request.operation == "versions":
        item_metadata(conn, access, project_id, request.item_id)
        result = get(conn, f"{prefix}/items/{segment(request.item_id)}/versions", pagination)
    else:
        return compare_version(conn, access, request)
    return {"status": "inspected", "page": request.page, "rows": clean_metadata(result.get("data", [])),
            "has_next": bool(result.get("links", {}).get("next"))}


def compare_version(conn, access, request):
    if not request.version_id or not request.local_path:
        raise StateError("Supply an explicit remote version ID and staged local model path.")
    prefix, exact = version_metadata(conn, access, request.project_id, request.item_id, request.version_id)
    result = get(conn, f"{prefix}/items/{segment(request.item_id)}/versions", {"page[number]": request.page, "page[limit]": 100})
    approval = {"status": "unknown", "records": []}
    if conn.provider == "forma":
        try:
            path = f"construction/reviews/v1/projects/{project_uuid(request.project_id)}/versions/{segment(request.version_id)}/approval-statuses"
            reviews = get(conn, path)
            approval = {"status": "records_observed", "records": clean_metadata(reviews.get("results", [])),
                        "has_next": bool(reviews.get("nextUrl"))}
        except StateError:
            pass
    path = input_policy().resolve_file(request.local_path, overwrite=True, create_parents=False).path
    registered = [row for row in store.REGISTRY.current(conn.id, "cloud_download")
                  if row.get("project_id_remote") == request.project_id and row.get("path") == str(path)]
    from .project_management import file_evidence
    observed = file_evidence(str(path), include_hash=True)
    matches = [row for row in registered if row.get("sha256") and row["sha256"] == observed.get("sha256")]
    state = "missing_local" if observed["availability"] == "missing" else "unmapped"
    mapping = matches[0] if len(matches) == 1 else None
    if len(matches) > 1:
        state = "ambiguous"
    elif mapping and mapping["item_id"] == request.item_id:
        state = "matches_selected_version" if mapping["version_id"] == request.version_id else "different_version"
    selected_number = exact.get("attributes", {}).get("versionNumber")
    newer = [row for row in result.get("data", []) if isinstance(selected_number, int) and
             row.get("attributes", {}).get("versionNumber", 0) > selected_number]
    return {"status": "inspected", "local_state": state, "local_evidence": observed, "mapping": mapping,
            "selected_version": clean_metadata(exact), "newer_versions": clean_metadata(newer), "approval": approval}


class Download(Contract):
    connection_id: store.Key
    project_id: Name
    item_id: Name
    version_id: Name
    destination: store.FilePath


def download(request: Download):
    engineering.writes_allowed()
    conn, access = connection(request.connection_id, request.project_id)
    if not conn.staging_root:
        raise StateError("Configure an approved staging root for this connection.")
    _, version = version_metadata(conn, access, request.project_id, request.item_id, request.version_id)
    storage = version.get("relationships", {}).get("storage", {}).get("data", {}).get("id", "")
    storage_prefix = "urn:adsk.objects:os.object:"
    if not storage.startswith(storage_prefix) or "/" not in storage[len(storage_prefix):]:
        raise StateError("The version has no downloadable object storage mapping.")
    bucket, object_key = storage[len(storage_prefix):].split("/", 1)
    name = version.get("attributes", {}).get("name", object_key)
    extension = Path(name).suffix.lower()
    if extension not in MODEL_FORMATS or Path(request.destination).suffix.lower() != extension:
        raise StateError("Use a staging destination with the exact supported model format.")
    if not Path(request.destination).is_absolute():
        raise StateError("Use an absolute path in the connection's staging root.")
    root = policy().resolve_dir(conn.staging_root, create=False).path
    if not root.is_dir():
        raise StateError("The approved staging root is unavailable.")
    destination = OutputPolicy([root]).resolve_file(request.destination, create_parents=False)
    signed = get(conn, f"oss/v2/buckets/{segment(bucket)}/objects/{segment(object_key)}/signeds3download")
    if signed.get("status") != "complete" or not isinstance(signed.get("url"), str):
        raise StateError("The provider did not return a complete signed download.")
    url = urlsplit(signed["url"])
    host = url.hostname or ""
    if (url.scheme != "https" or url.username or url.password or url.port not in {None, 443} or
            not (host.endswith(".oss.api.autodesk.com") or host.endswith(".amazonaws.com"))):
        raise StateError("The provider returned an unsupported file storage host.")
    size = signed.get("size")
    if not isinstance(size, int) or not 0 < size <= MAX_DOWNLOAD:
        raise StateError("The version lacks a supported expected download size.")
    digest, provider_digest = sha256(), sha1(usedforsecurity=False)
    received = 0
    with destination.staged_write() as stage, response(signed["url"]) as stream, stage.open("wb") as writer:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            received += len(block)
            if received > size:
                raise StateError("The download exceeded the expected object size.")
            digest.update(block)
            provider_digest.update(block)
            writer.write(block)
        if received != size or (signed.get("sha1") and provider_digest.hexdigest() != signed["sha1"].lower()):
            raise StateError("The staged download failed its provider integrity check.")
    data = {"project_id_remote": request.project_id, "item_id": request.item_id,
            "version_id": request.version_id, "path": str(destination.path), "sha256": digest.hexdigest(),
            "size_bytes": received, "provider_digest_verified": bool(signed.get("sha1"))}
    record_id = "download-" + store.digest(data)[:40]
    plan = store.REGISTRY.preview(conn.id, "cloud_download", [store.change(record_id, 0, data, "download")])
    store.REGISTRY.apply(conn.id, "cloud_download", plan["plan_id"])
    return {**destination.to_json(), **data, "status": "completed", "connection_id": conn.id, "mapping_id": record_id}


class IssueQuery(Contract):
    connection_id: store.Key
    project_id: Name
    issue_id: Name | None = None
    page_size: Annotated[int, Field(ge=1, le=100)] = 50
    offset: Page = 0


def issue_query(request):
    conn, access = connection(request.connection_id, request.project_id)
    if conn.provider == "forma":
        route = f"construction/issues/v1/projects/{project_uuid(request.project_id)}/issues"
    else:
        if not access.issues_container_id:
            raise StateError("The BIM 360 issues container is not configured.")
        route = f"issues/v2/containers/{segment(access.issues_container_id)}/issues"
    if request.issue_id:
        result = get(conn, route + "/" + segment(request.issue_id))
    else:
        result = get(conn, route, {"limit": request.page_size, "offset": request.offset})
    return {"status": "inspected", "provider": conn.provider, "data": clean_metadata(result)}


class CoordinationQuery(Contract):
    connection_id: store.Key
    project_id: Name
    model_set_id: Name | None = None
    version: Annotated[int, Field(ge=1)] | None = None
    clashes: bool = False
    continuation: Name | None = None


def coordination(request):
    conn, access = connection(request.connection_id, request.project_id)
    if not access.coordination_container_id:
        raise StateError("The project coordination container is not configured.")
    container = segment(access.coordination_container_id)
    route = f"bim360/modelset/v3/containers/{container}/modelsets"
    if request.clashes and not (request.model_set_id and request.version):
        raise StateError("Clash tests require an explicit model-set ID and version.")
    if request.model_set_id:
        model_set = segment(request.model_set_id)
        route += f"/{model_set}/versions/{request.version or 'latest'}"
        if request.clashes:
            route = f"bim360/clash/v3/containers/{container}/modelsets/{model_set}/versions/{request.version}/tests"
    params = {"continuationToken": request.continuation} if request.continuation else {}
    return {"status": "inspected", "provider": conn.provider, "evidence_type": "cloud_model_coordination",
            "data": clean_metadata(get(conn, route, params))}


def bcf_inspect(connection_id, local_project, remote_project, topic_guid, direction):
    conn, _ = connection(connection_id, remote_project, provider="bcf")
    route = f"bcf/3.0/projects/{segment(remote_project)}/topics"
    topics = [get(conn, route + "/" + segment(topic_guid))] if topic_guid else get(conn, route)
    if not isinstance(topics, list):
        raise StateError("The BCF endpoint did not return a topic collection.")
    rows = store.REGISTRY.current(local_project, "issue")
    mapped = {row["external_id"]: row for row in rows if row.get("source") == "bcf" and row.get("external_id")}
    return {"status": "inspected", "direction": direction, "api_version": "3.0",
            "topics": [{"topic": clean_metadata(topic),
                        "correlation": "candidate_existing_xml_guid" if topic.get("guid") in mapped else "unmapped"}
                       for topic in topics],
            "verified_write_support": False}


class BcfPull(Contract):
    connection_id: store.Key
    remote_project_id: Name
    topic_guid: Name
    submission_revision: store.Key


class BcfPush(Contract):
    connection_id: store.Key
    remote_project_id: Name
    issue: store.Ref
    topic_type: Name
    topic_status: Name


def bcf_push_payload(project_id, request):
    conn, _ = connection(request.connection_id, request.remote_project_id, provider="bcf")
    if "bcf_create_topics" not in conn.write_operations:
        raise StateError("The BCF connection does not enable create-only topic push.")
    base = f"bcf/3.0/projects/{segment(request.remote_project_id)}"
    project = get(conn, base, {"includeAuthorization": "true"})
    extensions = get(conn, base + "/extensions")
    if "createTopic" not in project.get("authorization", {}).get("project_actions", ()):
        raise StateError("The provider has not verified topic creation permission.")
    if request.topic_type not in extensions.get("topic_type", ()) or request.topic_status not in extensions.get("topic_status", ()):
        raise StateError("Select a verified type and status from the target BCF project extensions.")
    row = store.REGISTRY.get(project_id, "issue", request.issue.id)
    if row["version"] != request.issue.version:
        raise StateError("Select the current local review issue version.")
    marker = "NavisCoord:" + store.digest([project_id, request.issue.id, request.remote_project_id])[:32]
    topic = {"topic_type": request.topic_type, "topic_status": request.topic_status, "title": row["title"],
             "description": row["description"] + "\n\n" + marker}
    limitations = []
    for source_field, target_field, values in (("priority", "priority", extensions.get("priority", ())),
                                                ("assignee", "assigned_to", extensions.get("users", ()))):
        if row.get(source_field):
            if row[source_field] in values:
                topic[target_field] = row[source_field]
            else:
                limitations.append(source_field)
    if row.get("due_date"):
        topic["due_date"] = row["due_date"]
    limitations.extend(field for field in ("comments", "evidence") if row.get(field))
    return conn, base, {"status": "proposal", "correlation": marker, "topic": topic, "unsupported_fields": limitations}


def bcf_pull(project_id: str, request: BcfPull) -> dict:
    conn, _ = connection(request.connection_id, request.remote_project_id, provider="bcf")
    guid = str(UUID(request.topic_guid))
    route = f"bcf/3.0/projects/{segment(request.remote_project_id)}/topics/{guid}"
    topic = clean_metadata(get(conn, route))
    if str(UUID(topic["guid"])) != guid or not topic.get("title"):
        raise StateError("The BCF response did not identify the selected topic.")
    comments = clean_metadata(get(conn, route + "/comments"))
    views = clean_metadata(get(conn, route + "/viewpoints"))
    if not isinstance(comments, list) or not isinstance(views, list):
        raise StateError("The BCF provider returned an invalid comment or viewpoint collection.")
    correlation = {"connection_id": conn.id, "remote_project_id": request.remote_project_id, "topic_guid": guid}
    old = [row for row in store.REGISTRY.current(project_id, "issue") if row.get("external_id") == guid]
    if len(old) > 1 or (old and old[0].get("external_correlation") != correlation):
        raise StateError("A local record already uses this topic GUID without the same verified provider correlation.")
    current = old[0] if old else None
    baseline = store.digest([topic, comments, views])
    if current and current.get("external_signature") == baseline:
        return {"status": "unchanged", "issue_id": current["id"]}
    identifier = current["id"] if current else "bcf-remote-" + store.digest(correlation)[:32]
    fields = {**(current or {}), "external_id": guid, "external_correlation": correlation, "external_signature": baseline,
              "external_status": topic.get("topic_status"), "external_author": topic.get("creation_author"),
              "external_created_at": topic.get("creation_date"), "external_topic_type": topic.get("topic_type"),
              "external_review": {"topic": topic, "comments": comments, "viewpoints": views,
                                  "frame_status": "unverified", "component_mapping": "unverified"}}
    if current is None:
        fields.update(title=topic["title"], description=topic.get("description") or topic["title"],
                      source="bcf", submission_revision=request.submission_revision, severity="medium", status="open",
                      priority=topic.get("priority"), assignee=topic.get("assigned_to"), due_date=topic.get("due_date"),
                      evidence=[], comments=[])
    return {"status": "proposal", "direction": "pull", "change": store.change(
        identifier, current["version"] if current else 0, fields, "import_bcf_remote")}


def apply_bcf_pull(plan, approval):
    request = BcfPull.model_validate(plan["request"])
    latest = bcf_pull(plan["project"], request)
    if latest.get("status") == "unchanged":
        return latest
    if latest != plan["proposal"]:
        raise StateError("The local issue or external topic changed after preview. Review a fresh comparison.")
    change = latest["change"]
    change["data"]["external_import_approval"] = approval
    preview = store.REGISTRY.preview(plan["project"], "issue", [change])
    return store.REGISTRY.apply(plan["project"], "issue", preview["plan_id"])


class IssueProposal(Contract):
    local_project: store.Key
    remote: IssueQuery
    operation: Literal["create", "update", "sync"]
    issues: Annotated[list[store.Ref], Field(max_length=50)] = Field(default_factory=list)
    publish_intent: bool = False
    issue_type_id: Name | None = None
    issue_subtype_id: Name | None = None
    requested_status: Name | None = None
    comment: Annotated[str, Field(min_length=1, max_length=3000)] | None = None
    direction: Literal["pull", "push"] = "push"


def plan_issues(request: IssueProposal):
    conn, _ = connection(request.remote.connection_id, request.remote.project_id)
    if request.operation == "create" and not request.issues:
        raise StateError("Select local issue versions for the proposed creation.")
    if request.operation == "update" and not request.remote.issue_id:
        raise StateError("Supply an explicit external issue ID for an update proposal.")
    local = [store.REGISTRY.get(request.local_project, "issue", issue.id, issue.version) for issue in request.issues]
    remote = issue_query(request.remote)["data"]
    remote_rows = remote.get("results", [remote] if request.remote.issue_id else [])
    proposals = []
    for issue in local:
        marker = "NavisCoord:" + store.digest([request.local_project, issue["id"], request.remote.project_id])[:32]
        matches = [record["id"] for record in remote_rows
                   if record.get("id") and marker in (record.get("description") or "")]
        proposals.append({"local_id": issue["id"], "local_version": issue["version"],
                          "submission_revision": issue["submission_revision"], "correlation": marker,
                          "duplicate_candidates": matches, "title": issue["title"],
                          "description": issue["description"] + "\n\n" + marker, "evidence": issue.get("evidence", [])})
    return {"status": "proposal", "provider": conn.provider, "operation": request.operation,
            "direction": request.direction, "remote_project": request.remote.project_id,
            "remote_issue": request.remote.issue_id, "remote_observation": remote, "proposals": proposals,
            "remote_field_intent": {"status": request.requested_status, "published": request.publish_intent,
                                    "issue_type_id": request.issue_type_id, "issue_subtype_id": request.issue_subtype_id},
            "write_support": "capability_unavailable", "duplicate_coverage": "observed_page_only",
            "comment_intent": request.comment}


class Delivery(Contract):
    connection_id: store.Key
    project_id: Name
    folder_id: Name
    mode: Literal["new_document", "new_version"]
    item_id: Name | None = None
    expected_latest_version: Name | None = None
    paths: Annotated[list[store.FilePath], Field(min_length=1, max_length=25)]


def plan_delivery(request: Delivery):
    conn, access = connection(request.connection_id, request.project_id)
    if request.folder_id not in access.folder_ids:
        raise StateError("The target folder is outside the configured scope.")
    existing_version = None
    if request.mode == "new_version":
        if not request.item_id or not request.expected_latest_version or len(request.paths) != 1:
            raise StateError("A version proposal requires one artifact, lineage ID and expected latest version.")
        _, item = item_metadata(conn, access, request.project_id, request.item_id)
        if item["relationships"]["parent"]["data"]["id"] != request.folder_id:
            raise StateError("The version's folder differs from the selected destination.")
        existing_version = item.get("relationships", {}).get("tip", {}).get("data", {}).get("id")
        if existing_version != request.expected_latest_version:
            raise StateError("The provider reports a different current version.")
    allowed = {".nwd", ".bcf", ".bcfzip", ".pdf", ".docx", ".csv", ".xlsx", ".json", ".zip"}
    from .project_management import file_evidence
    artifacts = []
    for raw in request.paths:
        if Path(raw).suffix.lower() not in allowed:
            raise StateError("The artifact format is outside the deliverable allowlist.")
        observed = file_evidence(raw, include_hash=True)
        if observed["availability"] != "available":
            raise StateError("A deliverable is outside the approved roots or could not be inspected.")
        artifacts.append(observed)
    return {"status": "proposal", "provider": conn.provider, "project_id": request.project_id,
            "folder_id": request.folder_id, "item_id": request.item_id, "expected_latest_version": existing_version,
            "artifacts": artifacts, "write_support": "capability_unavailable", "publication_status": "local_artifacts"}
