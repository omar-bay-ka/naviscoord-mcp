"""Native review comments, guarded visual workflows, and captured image annotations."""

from __future__ import annotations

from base64 import b64decode
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from math import atan2, cos, pi, sin
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from PIL import Image, ImageDraw
from pydantic import Field, FiniteFloat, model_validator

from . import engineering_measure as measure
from . import engineering_results as eng
from . import quality_review as review
from . import quality_store as store
from . import quality_validation as validation
from . import section_tools as section
from . import visual_tools as visual
from .paths import default_export_root, policy
from .section_tools import Contract, Name
from .state import StateError

CommentSource = Literal["viewpoint", "selection_set", "search_set", "clash", "tag"]
CommentStatus = Literal["New", "Active", "Approved", "Resolved"]
Point = tuple[FiniteFloat, FiniteFloat]
VISUAL_LOCK = Lock()


class CommentFilters(Contract):
    source: CommentSource | None = None
    owner_guid: Name | None = None
    native_id: Annotated[int, Field(ge=0)] | None = None
    author: Name | None = None
    text: store.Text | None = None
    status: CommentStatus | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None


class CommentChange(Contract):
    operation: Literal["add", "edit", "delete"]
    source: CommentSource
    owner_guid: Name
    body: store.Text | None = None
    status: CommentStatus | None = None
    native_id: Annotated[int, Field(ge=0)] | None = None
    legacy_signature: Name | None = None
    collection_revision: Name | None = None
    allow_identity_replacement: bool = False

    @model_validator(mode="after")
    def address(self):
        if self.operation != "add" and (self.native_id is None or
                self.native_id == 0 and not (self.legacy_signature and self.collection_revision)):
            raise ValueError("An edit or delete requires an exact native comment reference.")
        if self.operation == "add" and not self.body:
            raise ValueError("Supply the new comment body.")
        return self


def comment_query(state, project, filters, result_id, limit, cursor, run_async):
    filters = filters or CommentFilters()
    selected = filters.model_dump(mode="json", exclude_none=True)

    def compare_date(text, lower, upper):
        if not (lower or upper):
            return True
        parsed = datetime.fromisoformat(text)
        # Date ranges require evidence of the native timezone.
        if parsed.tzinfo is None:
            return False
        return (lower is None or parsed >= lower) and (upper is None or parsed <= upper)

    for bound in (filters.created_from, filters.created_to):
        if bound and bound.tzinfo is None:
            raise StateError("Date filters require a timezone.")
    if filters.created_from and filters.created_to and filters.created_from > filters.created_to:
        raise StateError("The comment date range is reversed.")
    if filters.owner_guid and not filters.source:
        raise StateError("Supply an owner type with its GUID.")
    if filters.source == "tag":
        return {"status": "unsupported", "unsupported_sources": ["tag"], "rows": []}
    if result_id:
        manifest = store.result(project, result_id, {"native_review_comments"})
        captured = manifest["evidence"]
        if (filters.source and captured.get("source") not in (None, filters.source) or
                filters.owner_guid and captured.get("owner_guid") not in (None, filters.owner_guid)):
            raise StateError("The comment capture belongs to a different source or owner.")

        def applies(row):
            fields = {key: value for key, value in selected.items() if key not in {"text", "created_from", "created_to"}}
            return store.matches(row, fields) and (
                not filters.text or filters.text.casefold() in row["body"].casefold()
            ) and compare_date(row["created_at"], filters.created_from, filters.created_to)

        return eng.STORE.page(result_id, "native_review_comments", limit, cursor, selected, applies)
    if cursor:
        raise StateError("Resume a page with its comment capture ID.")
    session = state.bridge.resolve(for_mutation=bool(filters.owner_guid))
    route = "review/comments"
    state.bridge.require(route, session=session)

    def work(check):
        payload = {key: selected[key] for key in ("source", "owner_guid") if key in selected}
        payload["expected_document_fingerprint"] = session.document_fingerprint
        if run_async:
            job = state.bridge.submit_job(route, payload, target_id=session.target_id, session=session)
            if "error" in job:
                return job
            reply = measure.wait_capture(state.bridge, session, job["job_id"], check)
        else:
            reply = state.bridge.call(route, payload, session=session, mutating=False)
        if "error" in reply:
            return reply
        rows = reply.pop("rows", [])
        evidence = {**reply, **{key: selected[key] for key in ("source", "owner_guid") if key in selected},
                    "target_id": session.target_id,
                    "date_filter_limitation": "Native timestamps without a timezone are excluded from date filters."}
        saved = store.create_result(project, "native_review_comments", evidence, rows,
                                    status="verified" if reply["exhaustive"] else "partial")
        return comment_query(state, project, filters, saved["result_id"], limit, None, False)

    return eng.JOBS.submit("review_query_comments", work) if run_async else work(lambda note: None)


def comment_manage(state, project, request, dry_run, plan_id, idempotency_key, expected_document_fingerprint):
    if dry_run != bool(request) or not dry_run and not (plan_id and idempotency_key):
        raise StateError("Preview a comment change, then apply only its plan ID and idempotency key.")
    if dry_run and request.source == "tag":
        return {"error": "unsupported_comment_source", "detail": "Native tag comment associations are unavailable."}
    from . import visual_tools
    result = visual_tools.call(state, "review/edit_comments", {
        "request": request, "dry_run": dry_run, "plan_id": plan_id, "idempotency_key": idempotency_key,
        "expected_document_fingerprint": expected_document_fingerprint,
    }, write=True, planned=True)
    if not dry_run and result.get("status") == "completed":
        key = "comment-" + store.digest([idempotency_key, expected_document_fingerprint])[:32]
        with eng.STORE.connect() as db:
            store.REGISTRY.schema(db)
            db.execute("BEGIN IMMEDIATE")
            if not store.REGISTRY.find(db, project, "native_comment_event", key):
                store.REGISTRY.append(db, project, "native_comment_event", key, 1, {
                    "original_comment": result.get("original_comment"), "comment": result.get("comment"),
                    "owner_guid": result.get("owner_guid"), "document_fingerprint": expected_document_fingerprint,
                }, result.get("operation", "comment_change"))
        result["audit_id"] = key
    return result


class Annotation(Contract):
    kind: Literal["text", "leader", "arrow", "line", "polyline", "rectangle", "ellipse", "cloud", "point",
                  "measurement", "tag"]
    points_px: list[Point] = Field(default_factory=list, max_length=32)
    points_m: list[measure.Vector] = Field(default_factory=list, max_length=32)
    text: Annotated[str, Field(max_length=256)] = ""
    color: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")] = "#FFDD00"
    width: Annotated[int, Field(ge=1, le=20)] = 3
    reference: Name | None = None

    @model_validator(mode="after")
    def points(self):
        count = len(self.points_px or self.points_m)
        if count == 0 or (self.points_px and self.points_m):
            raise ValueError("Supply one pixel or world-space annotation anchor list.")
        if self.kind in {"leader", "arrow", "line", "polyline", "rectangle", "ellipse", "cloud", "measurement"} and count < 2:
            raise ValueError("This annotation requires at least two points.")
        return self


class CaptureRequest(Contract):
    path: store.FilePath
    width: Annotated[int, Field(ge=160, le=3840)] = 1200
    height: Annotated[int, Field(ge=120, le=2160)] = 800
    match_viewport: bool = False
    format: Literal["png", "jpeg"] = "png"
    overwrite: bool = False
    view: review.ViewReference | None = None
    viewpoint: visual.ViewpointRef | None = None
    pose: visual.Pose | None = None
    display: visual.Display | None = None
    section_planes: list[section.Plane] = Field(default_factory=list, max_length=6)
    show_paths: list[Name] = Field(default_factory=list, max_length=5000)
    hide_paths: list[Name] = Field(default_factory=list, max_length=5000)
    live_scope: measure.LiveScope | None = None
    issue_id: store.Key | None = None
    finding: review.FindingRef | None = None
    measurement_id: eng.ResultId | None = None
    witness_number: Annotated[int, Field(ge=1)] = 1
    fit: bool = True
    isolate: bool = False
    highlight: bool = False
    section_padding_m: Annotated[FiniteFloat, Field(ge=0)] | None = None
    annotations: list[Annotation] = Field(default_factory=list, max_length=48)

    @model_validator(mode="after")
    def inputs(self):
        if sum(bool(item) for item in (self.live_scope, self.issue_id, self.finding, self.measurement_id)) > 1:
            raise ValueError("Choose one model evidence source.")
        if (self.viewpoint and self.pose) or (self.section_planes and self.section_padding_m is not None):
            raise ValueError("Choose one camera pose and one section construction method.")
        if (self.show_paths or self.hide_paths) and (self.view is None or self.isolate):
            raise ValueError("Explicit display paths require a pinned view and cannot be combined with isolation.")
        if set(self.show_paths).intersection(self.hide_paths):
            raise ValueError("An item cannot be both shown and hidden.")
        return self


class PresentRequest(Contract):
    issue: store.Ref
    view: review.ViewReference | None = None
    select: bool = True
    fit: bool = True
    isolate: bool = False
    highlight: bool = False
    section_padding_m: Annotated[FiniteFloat, Field(ge=0)] | None = None
    viewpoint: visual.ViewpointRef | None = None
    save_viewpoint: Name | None = None
    restore: bool = False
    image: CaptureRequest | None = None


def current_view(state, expected=None):
    session = state.bridge.resolve_target(expected.target_id) if expected else state.bridge.resolve(for_mutation=True)
    caps = state.bridge.capabilities(refresh=True, session=session)
    revision = caps.get("model_search_selection", {}).get("model_revision")
    if not revision or not session.document_fingerprint:
        raise StateError("Open the intended model before using live review evidence.")
    if expected and (session.document_fingerprint != expected.document_fingerprint or revision != expected.model_revision):
        raise StateError("This evidence belongs to another model revision. Refresh it or use its saved image.")
    return session, session.document_fingerprint, revision


def evidence_paths(issue):
    links = [link for link in issue.get("evidence", []) if link.get("path_ids") and link.get("view")]
    if not links:
        return [], None
    views = {eng.encode(link["view"]) for link in links}
    if len(views) != 1:
        raise StateError("The issue references multiple live revisions. Select an explicit current scope.")
    return sorted({path for link in links for path in link["path_ids"]}), review.ViewReference.model_validate(links[0]["view"])


def issue_scope(state, issue, desired, check):
    paths, prior = evidence_paths(issue)
    if desired is None or desired == prior:
        return paths, prior or desired
    identity, source_guid = issue.get("identity"), issue.get("source_guid")
    if not identity or not source_guid:
        raise StateError("The issue has no unique source-scoped identity for a new model revision.")
    from .interrogation_tools import Scope
    from .engineering_revisions import identity as item_identity

    session, fingerprint, revision = current_view(state, desired)
    options = {"target_id": session.target_id, "expected_document_fingerprint": fingerprint,
               "expected_model_revision": revision}
    root_scope = measure.LiveScope(scope=Scope(kind="federation"), granularity="source_root", **options)
    metadata, _ = measure.live_pages(state, root_scope, "engineering_inventory", check)
    sources = [item["model_index"] for item in metadata.get("source_models", []) if item.get("source_guid") == source_guid]
    if len(sources) != 1:
        raise StateError("The issue source model is absent or ambiguous in this revision.")
    source_scope = measure.LiveScope(scope=Scope(kind="sources", model_indices=sources), granularity="node", **options)
    metadata, rows = measure.live_pages(state, source_scope, "engineering_inventory", check)
    matched = [row["path_id"] for row in rows if item_identity(row) == tuple(identity)]
    if not metadata.get("exhaustive") or metadata.get("unmapped_count") or len(matched) != 1:
        raise StateError("The issue element is absent, ambiguous, or outside the captured coverage on this revision.")
    return matched, desired


def capture_scope(state, project, request, check):
    paths, expected, extra, sources = [], request.view, [], []
    if request.issue_id:
        issue = store.REGISTRY.get(project, "issue", request.issue_id)
        paths, recorded = issue_scope(state, issue, expected, check)
        expected = matching_view(expected, recorded)
        sources = [{"issue_id": issue["id"], "version": issue["version"]}]
    if request.finding:
        manifest, row = validation.get_finding(project, request.finding.result_id, request.finding.finding_id)
        expected = matching_view(expected, view_from_capture(manifest["evidence"]["capture"]))
        paths = [row["path_id"]] if row.get("path_id") else []
        sources = [request.finding.model_dump()]
    if request.measurement_id:
        from itertools import islice
        manifest = store.result(project, request.measurement_id, {"measurement", "clearance"}, allow_legacy=True)
        evidence = manifest["evidence"]
        expected = matching_view(expected, view_from_capture(evidence.get("capture_b", evidence.get("capture", evidence))))
        row = next(islice(eng.STORE.rows(request.measurement_id), request.witness_number - 1, request.witness_number), None)
        if not row or row.get("witness_a_m") is None or row.get("witness_b_m") is None:
            raise StateError("The measurement has no renderable witness.")
        paths = [row[key] for key in ("first_path_id", "second_path_id") if row.get(key)]
        label = f'{row["distance_m"]:.5g} m' if row.get("distance_m") is not None else "Witness"
        if row.get("evidence_status") != "verified":
            label = "Approx. " + label
        extra.append(Annotation(kind="measurement", points_m=[row["witness_a_m"], row["witness_b_m"]], text=label,
                                reference=request.measurement_id))
        sources = [{"measurement_id": request.measurement_id, "row": request.witness_number}]
    if request.live_scope:
        pinned = measure.pin_scope(state, request.live_scope)
        meta, rows = measure.live_pages(state, pinned, "engineering_inventory", check)
        if not meta.get("exhaustive") or meta.get("unmapped_count"):
            raise StateError("The selected model scope could not be captured exhaustively.")
        expected = matching_view(expected, view_from_capture(meta))
        paths = [row["path_id"] for row in rows]
    return paths, expected, extra, sources


def matching_view(provided, recorded):
    if provided and recorded and provided != recorded:
        raise StateError("The requested view differs from the evidence reference.")
    return recorded or provided


def view_from_capture(meta):
    keys = ("target_id", "document_fingerprint", "model_revision")
    if not all(meta.get(key) for key in keys):
        raise StateError("The evidence has no verified live model frame.")
    return review.ViewReference(**{key: meta[key] for key in keys})


def visual_action(bridge, session, fingerprint, route, request, planned=True):
    bridge.require(route, session=session)
    result = (measure.apply_inspection_plan(bridge, session, route, request, fingerprint) if planned else
              bridge.call(route, {**request, "expected_document_fingerprint": fingerprint, "target_id": session.target_id},
                          session=session, mutating=True))
    if result.get("status") != "completed":
        raise StateError(f"{route} failed: {result.get('detail') or result.get('error') or result.get('status')}")
    return result


def alter_view(state, session, fingerprint, revision, request, paths, *, restore, work=None):
    bridge = state.bridge
    target = {"kind": "paths", "path_ids": paths, "expected_model_revision": revision}
    actions = []
    parts = set()
    if request.viewpoint:
        actions.append(("viewpoint/activate", {"ref": request.viewpoint.model_dump(exclude_none=True),
                                              "mode": "camera", "preserve_working": True}, False))
        parts.add("camera")
    if getattr(request, "pose", None) or getattr(request, "display", None):
        pose = request.pose.model_dump(exclude_unset=True, exclude_none=True) if request.pose else {}
        display = request.display.model_dump(exclude_none=True) if request.display else {}
        actions.append(("camera/set_pose", {**pose, **({"display": display} if display else {})}, False))
        parts.update(("camera", "active_viewpoint"))
    if getattr(request, "section_planes", None):
        actions.append(("section/set_planes", {"planes": [plane.model_dump() for plane in request.section_planes],
                                               "mode": "replace"}, None))
        parts.add("clipping")
    if paths and getattr(request, "select", False):
        actions.append(("selection/change", {"mode": "replace", "path_ids": paths,
                                             "expected_model_revision": revision}, True))
        parts.add("selection")
    if paths and request.isolate:
        parts.add("visibility")
    if paths and request.highlight:
        actions.append(("appearance/apply", {"rules": [{"id": "review-highlight", "target": target,
                                                         "style": {"color": "#E5484D"}}]}, True))
        parts.add("appearance")
    if paths and request.section_padding_m is not None:
        actions.append(("section/around_items", {"path_ids": paths, "padding_m": request.section_padding_m,
                                                 "expected_model_revision": revision}, None))
        parts.add("clipping")
    if paths and request.fit and not request.viewpoint and not getattr(request, "pose", None):
        actions.append(("camera/fit", {"target": target, "margin": 0.15, "bounds_mode": "unclipped"}, False))
        parts.add("camera")
    # Some hosts advance the model-property event counter on a visibility
    # change. Perform other path-bound operations before isolation.
    if paths and request.isolate:
        actions.append(("visibility/isolate_items", {"targets": {"kind": "paths", "path_ids": paths},
                       "mode": "replace", "expected_model_revision": revision}, True))
    for operation, explicit in (("show_items", getattr(request, "show_paths", [])),
                                ("hide_items", getattr(request, "hide_paths", []))):
        if explicit:
            parts.add("visibility")
            actions.append(("visibility/" + operation, {"targets": {"kind": "paths", "path_ids": explicit},
                            "expected_model_revision": revision}, True))
    if not paths and any((request.isolate, request.highlight, request.section_padding_m is not None)):
        raise StateError("A scoped visual operation requires resolved live items.")
    if actions or getattr(request, "save_viewpoint", None):
        state.require_mutable(fingerprint, session=session)
    checkpoint = None
    details = {"actions": []}
    if parts:
        bridge.require("visual_state/capture", session=session)
        captured = bridge.call("visual_state/capture", {"components": sorted(parts),
            "expected_document_fingerprint": fingerprint, **({"appearance_target": target} if "appearance" in parts else {})},
            session=session, mutating=False)
        if captured.get("error") or not parts.issubset(captured.get("restorable_components", [])):
            raise StateError("The current visual components could not be checkpointed and verified.")
        checkpoint = captured["snapshot_id"]
        details["snapshot_id"] = checkpoint
    try:
        for route, data, planned in actions:
            if route.startswith("visibility/"):
                capabilities = bridge.capabilities(refresh=True, session=session)
                data["expected_model_revision"] = capabilities["model_search_selection"]["model_revision"]
            if planned is None:
                preview = bridge.call(route, {**data, "expected_document_fingerprint": fingerprint, "dry_run": True},
                                      session=session, mutating=True)
                if preview.get("status") != "planned" or not preview.get("previous_state_id"):
                    raise StateError("The section preview did not return a working state.")
                visual_action(bridge, session, fingerprint, route,
                              {**data, "expected_state_id": preview["previous_state_id"], "dry_run": False,
                               "idempotency_key": uuid4().hex}, False)
            else:
                visual_action(bridge, session, fingerprint, route, data, planned)
            details["actions"].append(route)
        if getattr(request, "save_viewpoint", None):
            details["saved_viewpoint"] = visual_action(bridge, session, fingerprint, "viewpoint/create",
                {"specs": [{"name": request.save_viewpoint, "source": {"kind": "current"}}]})
        if work:
            image_revision = revision
            if "visibility" in parts:
                fresh = bridge.resolve_target(session.target_id)
                caps = bridge.capabilities(refresh=True, session=fresh)
                if fresh.document_fingerprint != fingerprint:
                    raise StateError("The visual target changed before capture.")
                image_revision = caps.get("model_search_selection", {}).get("model_revision")
                if not image_revision:
                    raise StateError("The model revision could not be verified before capture.")
            details["image"] = work(image_revision)
        image_partial = (details.get("image") or {}).get("evidence_status") == "partial"
        details["status"] = "partial" if image_partial else "completed"
        if image_partial:
            details["evidence_status"] = "partial"
    except Exception as exc:
        details["status"] = "partial" if details["actions"] or details.get("saved_viewpoint") else "failed"
        details["operation_error"] = str(exc)
    finally:
        if checkpoint and restore:
            try:
                visual_action(bridge, session, fingerprint, "visual_state/restore",
                              {"snapshot_id": checkpoint, "components": sorted(parts)})
                details["restoration"] = "verified"
                if "visibility" in parts:
                    capabilities = bridge.capabilities(refresh=True, session=session)
                    details["restored_model_revision"] = capabilities.get("model_search_selection", {}).get("model_revision")
            except Exception as exc:
                details["status"] = "partial"
                details["restoration"] = "failed"
                details["restoration_error"] = str(exc)
    return details


def annotation_points(annotation, projected):
    if annotation.points_px:
        return annotation.points_px
    return tuple(projected.pop(0) for _ in annotation.points_m)


def render(image, annotations, projection):
    draw = ImageDraw.Draw(image)
    records = []
    for annotation in annotations:
        points = annotation_points(annotation, projection)
        ready = all(point and 0 <= point[0] < image.width and 0 <= point[1] < image.height for point in points)
        records.append({**annotation.model_dump(mode="json"), "annotation_id": uuid4().hex,
                        "pixel_anchors": points, "status": "rendered" if ready else "anchor_unresolved"})
        if not ready:
            continue
        a = points[0]
        color, width, kind = annotation.color, annotation.width, annotation.kind
        if kind in {"leader", "line", "polyline", "arrow", "measurement"}:
            draw.line(points, fill=color, width=width)
            if kind in {"leader", "arrow"}:
                p, q = points[-2], points[-1]
                angle = atan2(q[1] - p[1], q[0] - p[0])
                length = max(9, 3 * width)
                draw.polygon([q, *((q[0] - length * cos(angle + sign * pi / 6),
                                    q[1] - length * sin(angle + sign * pi / 6)) for sign in (-1, 1))], fill=color)
        if kind in {"rectangle", "ellipse", "cloud"}:
            b = points[-1]
            box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
            if kind == "rectangle":
                draw.rectangle(box, outline=color, width=width)
            elif kind == "ellipse":
                draw.ellipse(box, outline=color, width=width)
            else:
                x0, y0, x1, y1 = box
                radius = max(4, min(18, (x1 - x0 + y1 - y0) / 20))
                for start, end, low, high, horizontal in ((x0, x1, y0, y1, True), (y0, y1, x0, x1, False)):
                    count = max(1, int((end - start) / radius))
                    for i in range(count):
                        left, right = start + i * (end - start) / count, start + (i + 1) * (end - start) / count
                        if horizontal:
                            draw.arc((left, low - radius, right, low + radius), 180, 360, fill=color, width=width)
                            draw.arc((left, high - radius, right, high + radius), 0, 180, fill=color, width=width)
                        else:
                            draw.arc((low - radius, left, low + radius, right), 90, 270, fill=color, width=width)
                            draw.arc((high - radius, left, high + radius, right), 270, 90, fill=color, width=width)
        if kind in {"point", "tag"}:
            draw.ellipse((a[0] - 5, a[1] - 5, a[0] + 5, a[1] + 5), outline=color, width=width)
        if annotation.text:
            draw.text((a[0] + 6, a[1] + 4), annotation.text, fill=color, stroke_width=2, stroke_fill="black")
    return records


def artifact_file(evidence):
    path = policy().resolve_file(evidence.get("artifact_path") or evidence["path"], overwrite=True, create_parents=False).path
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise StateError("The capture artifact is unavailable or exceeds the image size limit.")
    data = path.read_bytes()
    if sha256(data).hexdigest() != evidence["sha256"]:
        raise StateError("An image was changed outside the review workflow.")
    return data


def stored_image(data, suffix):
    fingerprint = sha256(data).hexdigest()
    path = default_export_root() / "review-images" / (fingerprint + suffix)
    artifact = policy().resolve_file(path, overwrite=True)
    if artifact.path.exists():
        if artifact.path.stat().st_size != len(data) or sha256(artifact.path.read_bytes()).hexdigest() != fingerprint:
            raise StateError("The stored image does not match its content identifier.")
    else:
        artifact.write_bytes(data)
    return {"artifact_path": str(artifact.path), "sha256": fingerprint}


def write_image(project, request, image, raw, projection, meta, *, original_result_id=None):
    destination = policy().resolve_file(request.path, overwrite=request.overwrite)
    suffixes = {"png": {".png"}, "jpeg": {".jpg", ".jpeg"}}
    if destination.path.suffix.lower() not in suffixes[request.format]:
        raise StateError("The image extension must match its selected format.")
    original = original_result_id
    if request.annotations and not original:
        base = stored_image(raw, ".png")
        original = store.create_result(project, "review_image", {**meta, **base, "path": base["artifact_path"],
                                       "mime_type": "image/png", "width": image.width, "height": image.height}, [])["result_id"]
    annotations = render(image, request.annotations, list(projection))
    stream = BytesIO()
    image.save(stream, format={"png": "PNG", "jpeg": "JPEG"}[request.format])
    data = stream.getvalue()
    stored = stored_image(data, ".png" if request.format == "png" else ".jpg")
    destination.write_bytes(data)
    partial = any(row["status"] != "rendered" for row in annotations)
    return store.create_result(project, "review_image", {**meta, **destination.to_json(), **stored,
        "mime_type": "image/" + request.format,
        "width": image.width, "height": image.height, "original_result_id": original,
        "annotation_origin": "mcp_image_artifact", "native_annotation_ids": [],
    }, annotations, status="partial" if partial else "verified")


def capture_frame(state, project, request, session, fingerprint, revision, sources, *, evidence_revision=None):
    bridge = state.bridge
    anchors = [point for annotation in request.annotations for point in annotation.points_m]
    if len(anchors) > 128:
        raise StateError("A capture accepts at most 128 world-space anchors.")
    match_viewport = request.match_viewport or bool(anchors) and not {"width", "height"}.intersection(request.model_fields_set)
    reply = bridge.review_capture_image(session, {"expected_document_fingerprint": fingerprint, "expected_model_revision": revision,
        "width": request.width, "height": request.height, "anchors_m": anchors, "match_viewport": match_viewport})
    if "error" in reply:
        raise StateError(reply.get("detail", reply["error"]))
    data = b64decode(reply["base64"], validate=True)
    if len(data) != reply["bytes"] or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise StateError("The bridge did not return a valid PNG capture.")
    with Image.open(BytesIO(data)) as source:
        image = source.convert("RGB")
    expected_size = (reply["viewport_width"], reply["viewport_height"]) if match_viewport else (request.width, request.height)
    if image.size != expected_size:
        raise StateError("The image dimensions differ from the requested evidence view.")
    projection = reply["projected_points"]
    return write_image(project, request, image, data, projection, {"target_id": session.target_id,
        "document_fingerprint": fingerprint, "model_revision": revision, "camera": reply.get("camera"),
        "renderer": reply.get("renderer", "navisworks_scene"),
        "evidence_model_revision": evidence_revision or revision,
        "sources": sources, "projection_status": reply.get("projection_status"),
        "viewport": [reply.get("viewport_width"), reply.get("viewport_height")],
        "anchor_states": reply.get("anchor_states", []),
        "visibility_verification": "insufficient" if any(point is None for point in projection) else
        "unverified" if sources or anchors else "current_scene",
        "unresolved_world_anchors": sum(point is None for point in projection)})


def capture(state, project, operation, request, result_id, run_async, limit=50, cursor=None):
    if operation in {"get", "annotate"}:
        if not result_id:
            raise StateError("Specify the review image artifact.")
        manifest = store.result(project, result_id, {"review_image"})
        if operation == "get":
            return eng.STORE.page(result_id, "review_image", limit, cursor, {}, lambda row: True)
        if request is None or not request.annotations or any(annotation.points_m for annotation in request.annotations):
            raise StateError("A stored image accepts pixel-space annotations. Capture a live view for world-space annotations.")
        eng.writes_allowed()
        original = manifest["evidence"].get("original_result_id") or result_id
        base = store.result(project, original, {"review_image"})
        data = artifact_file(base["evidence"])
        with Image.open(BytesIO(data)) as source:
            image = source.convert("RGB")
        meta = {key: value for key, value in base["evidence"].items() if key not in {"path", "allowed_root", "sha256"}}
        return write_image(project, request, image, data, [], meta, original_result_id=original)
    if request is None:
        raise StateError("Supply an image capture request.")
    eng.writes_allowed()
    policy().resolve_file(request.path, overwrite=request.overwrite, create_parents=False)
    # Capture the current target before accepting a queued job.
    session, fingerprint, revision = current_view(state, request.view)
    expected = review.ViewReference(target_id=session.target_id, document_fingerprint=fingerprint, model_revision=revision)

    def work(check):
        paths, evidence_view, extra, sources = capture_scope(state, project, request, check)
        session, fingerprint, revision = current_view(state, matching_view(expected, evidence_view))
        inspected = request.model_copy(update={"annotations": [*request.annotations, *extra]})
        if (request.issue_id or request.finding or request.live_scope) and not paths and not request.viewpoint:
            raise StateError("This scope has no live items to frame.")
        with VISUAL_LOCK:
            return alter_view(state, session, fingerprint, revision, inspected, paths, restore=True, work=lambda image_revision:
                capture_frame(state, project, inspected, session, fingerprint, image_revision, sources, evidence_revision=revision))

    return eng.JOBS.submit("capture_image", work) if run_async else work(lambda note: None)


def present(state, project, request, dry_run, plan_id):
    if dry_run:
        if request is None:
            raise StateError("Supply the proposed issue visualization.")
        issue = store.REGISTRY.get(project, "issue", request.issue.id, request.issue.version)
        paths, expected = issue_scope(state, issue, request.view, lambda note: None)
        session, fingerprint, revision = current_view(state, expected)
        view = review.ViewReference(target_id=session.target_id, document_fingerprint=fingerprint, model_revision=revision)
        key = uuid4().hex
        return store.REGISTRY.preview(project, "visual_action", [store.change(key, 0, {
            "request": request.model_dump(mode="json"), "view": view.model_dump(), "paths": paths}, "present_issue")])
    if not plan_id or request is not None:
        raise StateError("Apply using only the visualization plan ID.")
    staged = store.REGISTRY.apply(project, "visual_action", plan_id)
    record = staged["records"][0]
    if staged.get("replayed"):
        current = store.REGISTRY.get(project, "visual_action", record["id"])
        return current.get("result") or {"status": "already_submitted"}
    request = PresentRequest.model_validate(record["request"])
    issue = store.REGISTRY.get(project, "issue", request.issue.id)
    if issue["version"] != request.issue.version:
        raise StateError("The issue changed after visualization preview.")
    if request.image:
        policy().resolve_file(request.image.path, overwrite=request.image.overwrite, create_parents=False)
    session, fingerprint, revision = current_view(state, review.ViewReference.model_validate(record["view"]))
    with VISUAL_LOCK:
        details = alter_view(state, session, fingerprint, revision, request, record["paths"], restore=request.restore,
            work=(lambda image_revision: capture_frame(state, project, request.image, session, fingerprint, image_revision,
                [{"issue_id": issue["id"], "version": issue["version"]}], evidence_revision=revision)) if request.image else None)
    with eng.STORE.connect() as db:
        store.REGISTRY.schema(db)
        db.execute("BEGIN IMMEDIATE")
        current = store.REGISTRY.find(db, project, "issue", issue["id"])
        if current["version"] == issue["version"] and (details.get("image") or details.get("saved_viewpoint")):
            links = list(issue.get("evidence", []))
            if details.get("image"):
                links.append({"kind": "image", "result_id": details["image"]["result_id"]})
            if details.get("saved_viewpoint"):
                for item in details["saved_viewpoint"].get("viewpoints", []):
                    if item.get("guid"):
                        links.append({"kind": "viewpoint", "reference": item["guid"], "view": record["view"]})
            store.REGISTRY.append(db, project, "issue", issue["id"], issue["version"] + 1,
                                  {**issue, "evidence": links}, "link_visual_evidence")
        details["issue_id"] = issue["id"]
        store.REGISTRY.append(db, project, "visual_action", record["id"], record["version"] + 1,
                              {**record, "result": details}, "record_visual_result")
    return details
