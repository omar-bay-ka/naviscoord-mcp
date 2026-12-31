"""Approved external writes with durable receipts and single-attempt reservations."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryFile
from time import time
from urllib.parse import urlsplit
from uuid import uuid4

from . import engineering_results as engineering
from . import external_projects as external
from . import quality_store as store
from .project_management import info, input_policy
from .state import StateError


def tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS external_write_plans (id TEXT PRIMARY KEY, project TEXT, kind TEXT, expires REAL, data TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS external_write_receipts (operation TEXT PRIMARY KEY, state TEXT, plan TEXT, result TEXT)")


def prepare(state, local_project, scope, kind, request, proposal):
    engineering.writes_allowed()
    live = info(state, scope.target_id, limit=1, expected_model_revision=scope.expected_model_revision)
    if not live.get("open") or live.get("fingerprint") != scope.expected_document_fingerprint:
        raise StateError("External approval requires the current, identified Navisworks document.")
    plan_id = uuid4().hex
    data = {"plan_id": plan_id, "project": local_project, "kind": kind, "scope": scope.model_dump(),
            "analysis_revision": live.get("analysis_revision"), "document_edit_revision": live.get("document_edit_revision"),
            "request": request.model_dump(mode="json"), "proposal": proposal}
    summary = engineering.encode(data)
    if len(summary) > 100_000:
        raise StateError("Split the proposal into a smaller batch for operator review.")
    approval_id = store.digest(data)
    with engineering.STORE.connect() as db:
        tables(db)
        db.execute("DELETE FROM external_write_plans WHERE expires < ?", (time(),))
        db.execute("INSERT INTO external_write_plans VALUES (?, ?, ?, ?, ?)",
                   (plan_id, local_project, kind, time() + 900, summary))
    return {**proposal, "status": "preview", "plan_id": plan_id, "approval_id": approval_id}


def execute(state, local_project, kind, mode, plan_id):
    engineering.writes_allowed()
    with engineering.STORE.connect() as db:
        tables(db)
        row = db.execute("SELECT expires, data FROM external_write_plans WHERE id=? AND project=? AND kind=?",
                         (plan_id, local_project, kind)).fetchone()
    if row is None or row[0] < time():
        raise StateError("The external write preview has expired or belongs to another project.")
    summary = row[1]
    data = json.loads(summary)
    scope = data["scope"]
    live = info(state, scope["target_id"], limit=1, expected_model_revision=scope["expected_model_revision"])
    if (not live.get("open") or live.get("fingerprint") != scope["expected_document_fingerprint"] or
            live.get("analysis_revision") != data["analysis_revision"] or
            live.get("document_edit_revision") != data["document_edit_revision"]):
        raise StateError("The document changed after preview. Generate a new proposal.")
    bridge = state.bridge
    session = bridge.resolve_target(scope["target_id"])
    approval_id = store.digest(data)
    body = {"proposal_id": approval_id, "expected_document_fingerprint": scope["expected_document_fingerprint"],
            "target_id": session.target_id}
    if mode == "request_approval":
        return bridge.review_approval(session, {**body, "project_id": local_project, "record_kind": "project_change",
                                                 "purpose": "approve", "summary": summary}, stage=True)
    decision = bridge.review_approval(session, {**body, "expected_summary": summary}, stage=False)
    if mode == "read_approval":
        return decision
    record = decision.get("decision") or {}
    if record.get("decision") != "approve" or record.get("proposal_id") != approval_id or not record.get("operator"):
        raise StateError("The exact project proposal requires an authenticated operator approval.")
    if kind == "forma_create_issues":
        request = external.IssueProposal.model_validate(data["request"])
        receipts = [append_issue_comment(request, data, record)] if request.comment else create_issues(data, record)
    elif kind == "forma_upload_new":
        receipts = upload(data, record)
    elif kind == "bcf_pull":
        return external.apply_bcf_pull(data, record)
    elif kind == "bcf_push":
        receipts = [push_topic(data, record)]
    else:
        raise StateError("Unrecognized external write operation.")
    verified = sum(row["status"] == "verified" for row in receipts)
    return {"status": "completed" if verified == len(receipts) else "partial" if verified else "failed",
            "plan_id": plan_id, "results": receipts, "approval": record}


def once(identity, plan, approval, perform):
    """A lost provider response reserves the correlation for manual reconciliation."""
    key = store.digest(identity)
    with engineering.STORE.connect() as db:
        tables(db)
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT state, result FROM external_write_receipts WHERE operation=?", (key,)).fetchone()
        if old is not None:
            if old[0] == "verified":
                return {**json.loads(old[1]), "replayed": True}
            if old[0] != "started":
                return {**json.loads(old[1]), "replayed": True}
            return {"status": "reconciliation_required", "receipt_id": key}
        db.execute("INSERT INTO external_write_receipts VALUES (?, ?, ?, ?)", (key, "started", plan, engineering.encode(approval)))
    try:
        result = {"status": "verified", "receipt_id": key, **perform(), "approval": approval}
    except (StateError, OSError, ValueError, KeyError) as error:
        result = {"status": "reconciliation_required", "receipt_id": key, "detail": str(error),
                  "approval": approval}
    with engineering.STORE.connect() as db:
        db.execute("UPDATE external_write_receipts SET state=?, result=? WHERE operation=?",
                   (result["status"], engineering.encode(result), key))
    return result


def push_topic(data, approval):
    request = external.BcfPush.model_validate(data["request"])
    conn, base, latest = external.bcf_push_payload(data["project"], request)
    if latest != data["proposal"]:
        raise StateError("The local issue or permitted BCF field values changed after preview.")
    route = base + "/topics"
    marker = latest["correlation"]
    items = external.get(conn, route)
    if not isinstance(items, list):
        raise StateError("The provider returned an invalid BCF topic collection.")
    collisions = [row["guid"] for row in items if row.get("guid") and marker in (row.get("description") or "")]
    if collisions:
        return {"status": "existing_correlation", "remote_ids": collisions}

    def perform():
        created = external.request_json(conn, route, payload=latest["topic"])
        actual = external.get(conn, route + "/" + external.segment(created["guid"]))
        if not all(actual.get(field) == value for field, value in latest["topic"].items()):
            raise StateError("The BCF topic readback does not match the approved proposal.")
        return {"remote_id": actual["guid"], "local_id": request.issue.id, "remote_project_id": request.remote_project_id}

    return once([conn.id, request.remote_project_id, marker], data["plan_id"], approval, perform)


def issue_options(conn, request):
    if conn.provider != "forma" or "forma_create_issues" not in conn.write_operations:
        raise StateError("The connection has no enabled Forma issue creation capability.")
    if not request.issue_subtype_id:
        raise StateError("Select an active Forma issue subtype ID.")
    root = f"construction/issues/v1/projects/{external.project_uuid(request.remote.project_id)}"
    permissions = external.get(conn, root + "/users/me").get("issues", {}).get("new", {})
    status = request.requested_status or ("open" if request.publish_intent else "draft")
    required = {"title", "description", "issueSubtypeId", "status", "published"}
    if not required.issubset(permissions.get("permittedAttributes", [])) or status not in permissions.get("permittedStatuses", []):
        raise StateError("The provider has not verified permission for the requested issue fields and status.")
    types = external.get(conn, root + "/issue-types", {"include": "subtypes", "filter[isActive]": "true"}).get("results", [])
    matches = [(parent, child) for parent in types for child in parent.get("subtypes", [])
               if child.get("id") == request.issue_subtype_id and child.get("isActive") is True]
    if len(matches) != 1 or (request.issue_type_id and matches[0][0].get("id") != request.issue_type_id):
        raise StateError("The selected issue type and subtype were not verified against active project definitions.")
    if request.publish_intent == (status == "draft"):
        raise StateError("Choose a status consistent with explicit publication intent.")
    return root + "/issues", status


def issue_preview(request):
    conn, _ = external.connection(request.remote.connection_id, request.remote.project_id)
    output = external.plan_issues(request)
    if request.operation == "create" and conn.provider == "forma" and "forma_create_issues" in conn.write_operations:
        if request.comment:
            raise StateError("Create the issue first and preview the comment against its verified remote ID.")
        _, status = issue_options(conn, request)
        output["write_support"] = "configured_approval_required"
        output["approved_status_intent"] = status
    elif request.operation == "update" and request.comment and conn.provider == "forma" and "forma_add_issue_comments" in conn.write_operations:
        if request.requested_status or request.issues or request.publish_intent or request.issue_type_id or request.issue_subtype_id:
            raise StateError("Use a separate proposal for proposed status or metadata changes.")
        remote = output["remote_observation"]
        if remote.get("deleted") or "add_comment" not in remote.get("permittedActions", ()):
            raise StateError("The provider has not verified permission to comment on this issue.")
        output["write_support"] = "configured_approval_required"
        output["remote_baseline"] = {"id": remote.get("id"), "status": remote.get("status"),
                                     "assignee": remote.get("assignedTo")}
    return output


def append_issue_comment(request, data, approval):
    conn, _ = external.connection(request.remote.connection_id, request.remote.project_id)
    if conn.provider != "forma" or "forma_add_issue_comments" not in conn.write_operations:
        raise StateError("The connection does not enable Forma issue comments.")
    route = f"construction/issues/v1/projects/{external.project_uuid(request.remote.project_id)}/issues/{external.segment(request.remote.issue_id)}"
    live = external.get(conn, route)
    baseline = {"id": live.get("id"), "status": live.get("status"), "assignee": live.get("assignedTo")}
    if baseline != data["proposal"]["remote_baseline"] or live.get("deleted") or "add_comment" not in live.get("permittedActions", ()):
        raise StateError("The remote issue state or permissions changed after approval.")
    marker = "NavisCoord:" + store.digest([request.remote.project_id, request.remote.issue_id, request.comment])[:32]
    body = request.comment + "\n\n" + marker

    def perform():
        existing = issue_page_markers(conn, route + "/comments", [marker], text_field="body")
        if marker in existing:
            if len(existing[marker]) == 1:
                return {"remote_id": request.remote.issue_id, "comment_id": existing[marker][0], "deduplicated": True}
            raise StateError("Several remote comments carry the same correlation.")
        created = external.request_json(conn, route + "/comments", payload={"body": body})
        observed = issue_page_markers(conn, route + "/comments", [marker], text_field="body")
        if observed.get(marker) != [created["id"]]:
            raise StateError("The appended issue comment could not be uniquely verified.")
        return {"remote_id": request.remote.issue_id, "comment_id": created["id"]}

    return once([conn.id, request.remote.project_id, request.remote.issue_id, "comment", marker], data["plan_id"], approval, perform)


def issue_page_markers(conn, route, markers, text_field="description"):
    matches = {}
    for page in range(50):
        result = external.get(conn, route, {"limit": 100, "offset": page * 100})
        rows = result.get("results", [])
        for row in rows:
            for marker in markers:
                if marker in (row.get(text_field) or "") and row.get("id"):
                    matches.setdefault(marker, []).append(row["id"])
        total = result.get("pagination", {}).get("totalResults")
        if isinstance(total, int) and page * 100 + len(rows) >= total:
            return matches
        if len(rows) < 100 and total is None:
            return matches
    raise StateError("The duplicate check exceeded its verified provider page budget.")


def create_issues(data, approval):
    request = external.IssueProposal.model_validate(data["request"])
    conn, _ = external.connection(request.remote.connection_id, request.remote.project_id)
    route, status = issue_options(conn, request)
    proposals = data["proposal"]["proposals"]
    marker_matches = issue_page_markers(conn, route, [row["correlation"] for row in proposals])
    receipts = []
    for row in proposals:
        item = store.REGISTRY.get(request.local_project, "issue", row["local_id"])
        if item["version"] != row["local_version"]:
            receipts.append({"status": "conflict", "local_id": row["local_id"], "detail": "Local issue version changed."})
            continue
        marker = row["correlation"]
        if marker in marker_matches:
            receipts.append({"status": "existing_correlation", "local_id": row["local_id"], "remote_ids": marker_matches[marker]})
            continue

        def perform():
            pending = {"title": row["title"], "description": row["description"], "status": status,
                       "published": request.publish_intent, "issueSubtypeId": request.issue_subtype_id}
            created = external.request_json(conn, route, payload=pending)
            live = external.get(conn, f'{route}/{external.segment(created["id"])}')
            if not all(live.get(key) == value for key, value in pending.items()):
                raise StateError("Provider issue verification did not reproduce the approved fields.")
            return {"local_id": row["local_id"], "remote_id": live["id"], "remote_project": request.remote.project_id}

        receipts.append(once([conn.id, request.remote.project_id, marker], data["plan_id"], approval, perform))
    return receipts


def item_list(conn, prefix, folder_id, names):
    collisions = set()
    for page in range(50):
        data = external.get(conn, f"{prefix}/folders/{external.segment(folder_id)}/contents",
                            {"page[number]": page, "page[limit]": 100})
        for row in data.get("data", []):
            name = row.get("attributes", {}).get("displayName", "").casefold()
            if name in names:
                collisions.add(name)
        if not data.get("links", {}).get("next"):
            return collisions
    raise StateError("The destination folder exceeded the duplicate check budget.")


JSON_API = "application/vnd.api+json"
MAX_UPLOAD = 256 * 1024 * 1024


def upload(data, approval):
    request = external.Delivery.model_validate(data["request"])
    conn, access = external.connection(request.connection_id, request.project_id)
    capability = "forma_upload_version" if request.mode == "new_version" else "forma_upload_new"
    if conn.provider != "forma" or capability not in conn.write_operations or request.folder_id not in access.folder_ids:
        raise StateError("The connection has no enabled upload operation for this destination.")
    artifacts = data["proposal"]["artifacts"]
    names = [Path(artifact["path"]).name.casefold() for artifact in artifacts]
    if len(set(names)) != len(names):
        raise StateError("Each deliverable must have a unique file name within the destination.")
    prefix = f"data/v1/projects/{external.segment(request.project_id)}"
    collisions = item_list(conn, prefix, request.folder_id, set(names)) if request.mode == "new_document" else set()
    results = []
    for artifact, name in zip(artifacts, names, strict=True):
        if name in collisions:
            results.append({"status": "conflict", "name": name, "detail": "Name already exists in the destination folder."})
        else:
            results.append(once([conn.id, request.project_id, request.folder_id, name, request.item_id,
                                 request.expected_latest_version], data["plan_id"], approval,
                                lambda: upload_file(conn, request, prefix, artifact)))
    return results


def upload_file(conn, request, prefix, artifact):
    source = input_policy().resolve_file(artifact["path"], overwrite=True, create_parents=False).path
    expected = artifact["size_bytes"]
    if not 0 < expected <= MAX_UPLOAD:
        raise StateError("The deliverable exceeds the single-part upload size limit.")
    with TemporaryFile(mode="w+b") as staged, source.open("rb") as stream:
        count = 0
        digest = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            count += len(block)
            if count > expected:
                raise StateError("The deliverable changed after approval.")
            digest.update(block)
            staged.write(block)
        if count != expected or digest.hexdigest() != artifact["sha256"]:
            raise StateError("The deliverable changed after approval.")
        staged.seek(0)
        body = {"jsonapi": {"version": "1.0"}, "data": {"type": "objects",
                "attributes": {"name": source.name}, "relationships": {"target": {"data": {
                    "type": "folders", "id": request.folder_id}}}}}
        storage = external.request_json(conn, f"{prefix}/storage", payload=body, content_type=JSON_API)["data"]["id"]
        urn = "urn:adsk.objects:os.object:"
        if not storage.startswith(urn) or "/" not in storage[len(urn):]:
            raise StateError("The provider returned an unsupported staging object.")
        bucket, key = storage[len(urn):].split("/", 1)
        upload_route = f"oss/v2/buckets/{external.segment(bucket)}/objects/{external.segment(key)}/signeds3upload"
        signed = external.get(conn, upload_route, {"parts": 1, "firstPart": 1})
        if len(signed.get("urls", [])) != 1 or not signed.get("uploadKey"):
            raise StateError("The provider did not issue one signed upload part.")
        url = urlsplit(signed["urls"][0])
        if (url.scheme != "https" or url.username or url.password or url.port not in {None, 443} or
                not (url.hostname or "").endswith(".amazonaws.com")):
            raise StateError("The provider issued an unsupported upload host.")
        with external.response(signed["urls"][0], method="PUT", data=staged, length=expected) as response:
            if response.status not in {200, 201, 204}:
                raise StateError("The storage provider did not confirm the uploaded part.")
        uploaded = external.request_json(conn, upload_route, payload={"uploadKey": signed["uploadKey"]})
        if uploaded.get("size") != expected:
            raise StateError("The completed storage upload has a different size.")
    if request.mode == "new_version":
        _, latest = external.item_metadata(conn, conn.projects[request.project_id], request.project_id, request.item_id)
        if latest.get("relationships", {}).get("tip", {}).get("data", {}).get("id") != request.expected_latest_version:
            raise StateError("The Autodesk document acquired a newer version after approval.")
        _, prior = external.version_metadata(conn, conn.projects[request.project_id], request.project_id,
                                             request.item_id, request.expected_latest_version)
        prior_number = prior.get("attributes", {}).get("versionNumber")
        if not isinstance(prior_number, int):
            raise StateError("The previous version ordinal could not be verified.")
        payload = {"jsonapi": {"version": "1.0"}, "data": {"type": "versions",
                   "attributes": {"name": source.name, "extension": {"type": "versions:autodesk.bim360:File", "version": "1.0"}},
                   "relationships": {"item": {"data": {"type": "items", "id": request.item_id}},
                                     "storage": {"data": {"type": "objects", "id": storage}}}}}
        version_id = external.request_json(conn, f"{prefix}/versions", payload=payload, content_type=JSON_API)["data"]["id"]
        _, readback = external.version_metadata(conn, conn.projects[request.project_id], request.project_id,
                                                request.item_id, version_id)
        if readback["relationships"]["storage"]["data"]["id"] != storage:
            raise StateError("The read-back file version references a different uploaded object.")
        status = "verified" if readback.get("attributes", {}).get("versionNumber") == prior_number + 1 else "version_conflict"
        return {"status": status, "item_id": request.item_id, "version_id": version_id, "name": source.name,
                "sha256": artifact["sha256"], "publication_status": "uploaded"}
    body = {"jsonapi": {"version": "1.0"}, "data": {"type": "items",
            "attributes": {"displayName": source.name, "extension": {"type": "items:autodesk.bim360:File", "version": "1.0"}},
            "relationships": {"tip": {"data": {"type": "versions", "id": "1"}},
                              "parent": {"data": {"type": "folders", "id": request.folder_id}}}},
            "included": [{"type": "versions", "id": "1",
                          "attributes": {"name": source.name, "extension": {"type": "versions:autodesk.bim360:File", "version": "1.0"}},
                          "relationships": {"storage": {"data": {"type": "objects", "id": storage}}}}]}
    item = external.request_json(conn, f"{prefix}/items", payload=body, content_type=JSON_API)["data"]
    item_id = item["id"]
    version_id = item["relationships"]["tip"]["data"]["id"]
    _, readback = external.version_metadata(conn, conn.projects[request.project_id], request.project_id, item_id, version_id)
    if readback["relationships"]["storage"]["data"]["id"] != storage:
        raise StateError("The read-back file version references a different uploaded object.")
    return {"item_id": item_id, "version_id": version_id, "name": source.name,
            "sha256": artifact["sha256"], "publication_status": "uploaded"}
