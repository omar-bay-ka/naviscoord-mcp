"""Local BCF XML 3.0 exchange for the supported review issue fields."""

from __future__ import annotations

import re
import stat
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from PIL import Image
from pydantic import Field

from . import engineering_measure as measure
from . import engineering_results as eng
from . import interrogation_tools as interrogation
from . import model_tools
from . import quality_reports as reports
from . import quality_review as review
from . import quality_store as store
from . import quality_visual as visual
from .paths import default_export_root, policy
from .project_management import input_policy
from .section_tools import Contract
from .state import StateError

SCHEMAS = Path(__file__).with_name("schemas") / "bcf3"
GLOBAL_ID = re.compile(r"[0-3][0-9A-Za-z_$]{21}")
MAX_ARCHIVE = 128 * 1024 * 1024
XML_LIMIT = 4 * 1024 * 1024


class ExchangeRequest(Contract):
    path: store.FilePath
    submission_revision: store.Key
    issue_ids: list[store.Key] = Field(default_factory=list, max_length=200)
    live_scope: measure.LiveScope | None = None
    ifc_global_id_binding: model_tools.PropertyBinding | None = None
    confirm_aligned_ifc_frame: bool = False
    overwrite: bool = False


@lru_cache(maxsize=8)
def schema(name):
    return etree.XMLSchema(etree.parse(str(SCHEMAS / f"{name}.xsd"), parser=xml_parser()))


def xml_parser():
    return etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)


def parsed(raw, name):
    if len(raw) > XML_LIMIT:
        raise StateError("An exchange XML file exceeds 4 MiB.")
    try:
        root = etree.fromstring(raw, parser=xml_parser())
        if root.getroottree().docinfo.doctype:
            raise StateError("BCF XML with a document type is unsupported.")
        schema(name).assertValid(root)
    except (etree.XMLSyntaxError, etree.DocumentInvalid) as error:
        raise StateError(f"Invalid BCF XML 3.0 {name}: {error}") from error
    return root


def xml(root, name):
    data = etree.tostring(root, encoding="UTF-8", xml_declaration=True)
    parsed(data, name)
    return data


def guid(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as error:
        raise StateError("A BCF topic, comment, or viewpoint identifier is invalid.") from error


def local_guid(project, key):
    return str(uuid5(NAMESPACE_URL, f"naviscoord:{project}:{key}"))


def element(parent, tag, value=None, **attributes):
    child = etree.SubElement(parent, tag, **attributes)
    if value is not None:
        child.text = str(value)
    return child


def add_vector(parent, name, values):
    node = element(parent, name)
    for axis, value in zip("XYZ", values, strict=True):
        element(node, axis, format(float(value), ".16g"))


def viewpoint_bytes(view_id, camera, ifc_ids, aspect):
    root = etree.Element("VisualizationInfo", Guid=view_id)
    if ifc_ids:
        components = element(root, "Components")
        selection = element(components, "Selection")
        for key in sorted(set(ifc_ids)):
            if GLOBAL_ID.fullmatch(key):
                element(selection, "Component", IfcGuid=key)
    orthographic = camera["projection"] == "orthographic"
    cam = element(root, "OrthogonalCamera" if orthographic else "PerspectiveCamera")
    position = camera["position_m"]
    direction = measure.unit(camera["direction"])
    up = measure.unit(camera["up"])
    if abs(sum(a * b for a, b in zip(direction, up))) > 1e-4:
        raise StateError("The BCF camera orientation is not orthogonal.")
    add_vector(cam, "CameraViewPoint", position)
    add_vector(cam, "CameraDirection", direction)
    add_vector(cam, "CameraUpVector", up)
    scale = camera.get("ortho_height_m" if orthographic else "vertical_fov_deg")
    if not scale or scale <= 0 or aspect <= 0:
        raise StateError("The BCF camera scale or field of view is unavailable.")
    element(cam, "ViewToWorldScale" if orthographic else "FieldOfView", scale)
    element(cam, "AspectRatio", aspect)
    if camera.get("clipping_planes"):
        clipping = element(root, "ClippingPlanes")
        for plane in camera["clipping_planes"]:
            node = element(clipping, "ClippingPlane")
            add_vector(node, "Location", plane["location_m"])
            add_vector(node, "Direction", measure.unit(plane["direction"]))
    return xml(root, "visinfo")


def extensions(issues):
    extension = etree.Element("Extensions")
    for label, tag, values in (
        ("TopicTypes", "TopicType", {topic_type(row) for row in issues}),
        ("TopicStatuses", "TopicStatus", {topic_status(row) for row in issues}),
        ("Priorities", "Priority", {row["priority"] for row in issues if row.get("priority")}),
        ("Users", "User", {user for row in issues for user in [row.get("assignee"), row.get("external_author"), "NavisCoord",
                                                               *(comment.get("author") for comment in row.get("comments", []))] if user}),
    ):
        if values:
            parent = element(extension, label)
            for value in sorted(values):
                element(parent, tag, value)
    return xml(extension, "extensions")


def topic_type(issue):
    return issue.get("external_topic_type") or issue.get("category") or "Issue"


def topic_status(issue):
    return issue.get("external_status") if issue["version"] == 1 and issue.get("external_status") else issue["status"]


def load_snapshot(data):
    with Image.open(BytesIO(data)) as image:
        if image.width * image.height > 2400 * 1800 or image.format not in {"PNG", "JPEG"}:
            raise StateError("The BCF snapshot dimensions or encoding are unsupported.")
        output = BytesIO()
        image.convert("RGB").save(output, format="PNG")
    return output.getvalue()


def artifact_camera(project, issue, aligned):
    links = [link for link in issue.get("evidence", []) if link["kind"] == "image" and link.get("result_id")]
    for link in links:
        image = store.result(project, link["result_id"], {"review_image"})["evidence"]
        camera = image.get("camera")
        if aligned and camera:
            data = load_snapshot(visual.artifact_file(image))
            return camera, data, image["width"] / image["height"]
    if aligned and issue.get("external_archive"):
        reference = issue["external_archive"]
        path = policy().resolve_file(reference["path"], create_parents=False, overwrite=True).path
        if reports.digest_file(path) != reference["sha256"]:
            raise StateError("The retained BCF archive does not match its evidence hash.")
        for view in issue.get("external_viewpoints", []):
            if view.get("camera") and view.get("snapshot"):
                files = read_archive(path)
                snapshot = load_snapshot(files[view["snapshot"]])
                return view["camera"], snapshot, view["camera"]["aspect_ratio"]
    return None


def export(project, request):
    eng.writes_allowed()
    if not request.issue_ids:
        raise StateError("Select issue IDs to export.")
    output = policy().resolve_file(request.path, overwrite=request.overwrite)
    if output.path.suffix.lower() not in {".bcf", ".bcfzip"}:
        raise StateError("The BCF archive must use .bcf or .bcfzip.")
    rows = [store.REGISTRY.get(project, "issue", key) for key in request.issue_ids]
    if any(row["submission_revision"] != request.submission_revision for row in rows):
        raise StateError("All selected issues must use the requested submission revision.")
    if len(set(request.issue_ids)) != len(rows):
        raise StateError("Each BCF topic must be unique.")
    project_xml = etree.Element("ProjectInfo")
    element(element(project_xml, "Project", ProjectId=project), "Name", project)
    files = {
        "bcf.version": xml(etree.Element("Version", VersionId="3.0"), "version"),
        "project.bcfp": xml(project_xml, "project"),
        "extensions.xml": extensions(rows),
    }
    limitations = []
    for row in rows:
        topic_id = guid(row["external_id"]) if row.get("external_id") else local_guid(project, row["id"])
        markup = etree.Element("Markup")
        topic = element(markup, "Topic", Guid=topic_id, TopicType=topic_type(row), TopicStatus=topic_status(row), ServerAssignedId=row["id"])
        element(topic, "Title", row["title"])
        if row.get("priority"):
            element(topic, "Priority", row["priority"])
        element(topic, "CreationDate", row.get("external_created_at") or row["updated_at"])
        element(topic, "CreationAuthor", row.get("external_author") or "NavisCoord")
        if row.get("due_date"):
            element(topic, "DueDate", row["due_date"])
        if row.get("assignee"):
            element(topic, "AssignedTo", row["assignee"])
        element(topic, "Description", row["description"])
        if row.get("comments"):
            comments = element(topic, "Comments")
            for index, comment in enumerate(row["comments"]):
                comment_id = guid(comment["external_id"]) if comment.get("external_id") else local_guid(project, f'{row["id"]}:comment:{index}')
                node = element(comments, "Comment", Guid=comment_id)
                element(node, "Date", comment["created_at"])
                element(node, "Author", comment.get("author") or "NavisCoord")
                element(node, "Comment", comment["body"])
        image = artifact_camera(project, row, request.confirm_aligned_ifc_frame)
        verified = [key for key in row.get("verified_ifc_global_ids", []) if GLOBAL_ID.fullmatch(key)]
        if image:
            view_id = local_guid(project, f'{row["id"]}:viewpoint')
            camera, picture, aspect = image
            files[f"{topic_id}/{view_id}.bcfv"] = viewpoint_bytes(view_id, camera, verified, aspect)
            files[f"{topic_id}/{view_id}.png"] = picture
            entry = element(element(topic, "Viewpoints"), "ViewPoint", Guid=view_id)
            element(entry, "Viewpoint", f"{view_id}.bcfv")
            element(entry, "Snapshot", f"{view_id}.png")
        elif row.get("evidence") or verified:
            limitations.append({"issue_id": row["id"], "reason": "compatible_camera_or_ifc_frame_unverified"})
        name = f"{topic_id}/markup.bcf"
        if name in files:
            raise StateError("Two selected issues use the same external BCF topic ID.")
        files[name] = xml(markup, "markup")
    if sum(map(len, files.values())) > MAX_ARCHIVE:
        raise StateError("The BCF archive exceeds the 128 MiB evidence budget.")
    with output.staged_write() as stage, ZipFile(stage, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return {**output.to_json(), "status": "partial" if limitations else "completed", "version": "3.0",
            "topic_count": len(rows), "limitations": limitations}


def read_archive(path):
    if path.stat().st_size > MAX_ARCHIVE:
        raise StateError("The exchange archive exceeds the input budget.")
    with ZipFile(path) as archive:
        members = [info for info in archive.infolist() if not info.is_dir()]
        if len(members) > 2000 or sum(info.file_size for info in members) > MAX_ARCHIVE:
            raise StateError("The exchange archive exceeds its expanded size or file budget.")
        names = set()
        for info in members:
            reports.safe_package_path(info.filename)
            if info.filename.casefold() in names or stat.S_ISLNK(info.external_attr >> 16):
                raise StateError("Duplicate or linked exchange archive entries are unsupported.")
            names.add(info.filename.casefold())
        files = {info.filename: archive.read(info) for info in members}
    if "bcf.version" not in files or parsed(files["bcf.version"], "version").get("VersionId") != "3.0":
        raise StateError("This exchange requires BCF XML version 3.0.")
    for name, category in (("project.bcfp", "project"), ("extensions.xml", "extensions"), ("documents.xml", "documents")):
        if name in files:
            parsed(files[name], category)
    return files


def viewpoint_refs(files, folder, topic, *, aligned):
    ifc_ids, views = set(), []
    for item in topic.findall("./Viewpoints/ViewPoint"):
        reference = {"external_id": guid(item.get("Guid")), "camera": None, "snapshot": None}
        view, photo = item.findtext("Viewpoint"), item.findtext("Snapshot")
        if view:
            if Path(view).name != view or f"{folder}/{view}" not in files:
                raise StateError("The BCF viewpoint must refer to an existing topic-local XML file.")
            content = parsed(files[f"{folder}/{view}"], "visinfo")
            if guid(content.get("Guid")) != reference["external_id"]:
                raise StateError("The BCF markup and visualization viewpoint identifiers differ.")
            for component in content.findall(".//Component"):
                key = component.get("IfcGuid")
                if key and GLOBAL_ID.fullmatch(key):
                    ifc_ids.add(key)
            cam = content.find("PerspectiveCamera")
            projection = "perspective"
            if cam is None:
                cam = content.find("OrthogonalCamera")
                projection = "orthographic"
            def vector(node):
                return [float(cam.findtext(f"{node}/{axis}")) for axis in "XYZ"]
            direction, up = measure.unit(vector("CameraDirection")), measure.unit(vector("CameraUpVector"))
            pos = vector("CameraViewPoint")
            if not all(map(measure.isfinite, pos)) or abs(sum(a * b for a, b in zip(direction, up))) > 1e-4:
                raise StateError("The imported BCF viewpoint orientation or position is invalid.")
            scale_key = "FieldOfView" if projection == "perspective" else "ViewToWorldScale"
            scale, aspect = float(cam.findtext(scale_key)), float(cam.findtext("AspectRatio"))
            if not all(measure.isfinite(value) and value > 0 for value in (scale, aspect)):
                raise StateError("The imported BCF viewpoint scale is invalid.")
            reference["camera"] = {"projection": projection, "position_m": pos, "direction": direction, "up": up,
                                   "aspect_ratio": aspect, ("vertical_fov_deg" if projection == "perspective" else "ortho_height_m"): scale,
                                   "frame": "aligned_ifc_world_m" if aligned else "external_ifc_world_m"}
            clipping = []
            for plane in content.findall("./ClippingPlanes/ClippingPlane"):
                location = [float(plane.findtext(f"Location/{axis}")) for axis in "XYZ"]
                if not all(map(measure.isfinite, location)):
                    raise StateError("The BCF clipping plane location is invalid.")
                normal = [float(plane.findtext(f"Direction/{axis}")) for axis in "XYZ"]
                clipping.append({"location_m": location, "direction": measure.unit(normal)})
            if clipping:
                reference["camera"]["clipping_planes"] = clipping
        if photo:
            if Path(photo).name != photo or f"{folder}/{photo}" not in files:
                raise StateError("The BCF snapshot must refer to a topic-local image.")
            load_snapshot(files[f"{folder}/{photo}"])
            reference["snapshot"] = f"{folder}/{photo}"
        views.append(reference)
    return sorted(ifc_ids), views


def live_members(state, request):
    if request.live_scope is None:
        return {}, None
    scope = measure.pin_scope(state, request.live_scope)
    binding = request.ifc_global_id_binding
    columns = [interrogation.Column(key="ifc_global_id", binding=binding)] if binding else None
    capture, rows = measure.live_pages(state, scope, "engineering_inventory", lambda note: None, columns=columns)
    if not capture.get("exhaustive") or capture.get("unmapped_count"):
        raise StateError("The BCF model scope could not be verified exhaustively.")
    members = {}
    for row in rows:
        if row.get("identifier_status") != "checked":
            continue
        for identity in row.get("source_identifiers", []):
            if identity.get("kind") == "ifc_global_id" and GLOBAL_ID.fullmatch(str(identity["value"])):
                members.setdefault(identity["value"], set()).add(row["path_id"])
    return members, visual.view_from_capture(capture).model_dump()


def preview_import(state, project, request):
    eng.writes_allowed()
    source = input_policy().resolve_file(request.path, create_parents=False, overwrite=True).path
    if source.stat().st_size > MAX_ARCHIVE:
        raise StateError("The exchange archive exceeds its input budget.")
    archive_key = reports.digest_file(source)
    files = read_archive(source)
    if reports.digest_file(source) != archive_key:
        raise StateError("The exchange archive changed while being inspected.")
    members, view = live_members(state, request)
    encountered = set()
    changes, conflicts, unchanged = [], [], []
    current = {row.get("external_id"): row for row in store.REGISTRY.current(project, "issue") if row.get("external_id")}
    archive_path = default_export_root() / "bcf" / (archive_key + ".bcf")
    for filename, data in sorted(files.items()):
        if not filename.endswith("/markup.bcf"):
            continue
        folder = filename.split("/")[0]
        topic = parsed(data, "markup").find("Topic")
        topic_id = guid(topic.get("Guid"))
        if folder.lower() != topic_id or topic_id in encountered:
            raise StateError("Conflicting BCF topic identifiers or folder names.")
        encountered.add(topic_id)
        ids, viewpoints = viewpoint_refs(files, folder, topic, aligned=request.confirm_aligned_ifc_frame)
        signature = store.digest([etree.tostring(topic, method="c14n").hex(), viewpoints, ids, [
            sha256(files[view["snapshot"]]).hexdigest() for view in viewpoints if view.get("snapshot")
        ]])
        if topic_id in current:
            (unchanged if current[topic_id].get("external_signature") == signature else conflicts).append(topic_id)
            continue
        paths = sorted({next(iter(members[key])) for key in ids if len(members.get(key, ())) == 1})
        comments = [{"external_id": guid(comment.get("Guid")), "body": comment.findtext("Comment") or "",
                     "author": comment.findtext("Author"), "created_at": comment.findtext("Date"), "origin": "bcf"}
                    for comment in topic.findall("./Comments/Comment")]
        record = {"title": topic.findtext("Title"), "description": topic.findtext("Description") or topic.findtext("Title"),
                  "external_id": topic_id, "external_signature": signature, "external_topic_type": topic.get("TopicType"),
                  "external_status": topic.get("TopicStatus"), "external_server_id": topic.get("ServerAssignedId"),
                  "external_author": topic.findtext("CreationAuthor"), "external_created_at": topic.findtext("CreationDate"),
                  "assignee": topic.findtext("AssignedTo"), "source": "bcf", "status": "open", "priority": topic.findtext("Priority"),
                  "due_date": topic.findtext("DueDate"),
                  "severity": "medium", "submission_revision": request.submission_revision, "external_viewpoints": viewpoints,
                  "external_archive": {"path": str(archive_path), "sha256": archive_key},
                  "external_references": [{"ifc_global_id": key, "resolution": "resolved" if len(members.get(key, ())) == 1 else
                                           "ambiguous" if key in members else "unresolved"} for key in ids],
                  "verified_ifc_global_ids": [key for key in ids if len(members.get(key, ())) == 1],
                  "comments": comments, "requirements": [], "findings": [],
                  "evidence": [{"kind": "model_item", "path_ids": paths, "view": view}] if paths and view else []}
        changes.append(store.change("bcf-" + topic_id, 0, record, "import_bcf"))
    if not encountered:
        raise StateError("The exchange archive contains no BCF topics.")
    if not changes:
        return {"status": "no_changes", "duplicates": unchanged, "conflicts": conflicts, "version": "3.0"}
    plan = store.REGISTRY.preview(project, "issue", changes, scope="bcf")
    staging = store.REGISTRY.preview(project, "bcf_import", [store.change(plan["plan_id"], 0, {
        "source_path": str(source), "archive_path": str(archive_path), "archive_hash": archive_key,
        "issues_plan": plan["plan_id"], "view": view}, "archive_exchange")])
    return {"status": "preview", "plan_id": staging["plan_id"], "changes": plan["changes"], "duplicates": unchanged,
            "conflicts": conflicts, "version": "3.0"}


def apply_import(state, project, plan_id):
    result = store.REGISTRY.apply(project, "bcf_import", plan_id)
    record = result["records"][0]
    if record.get("view"):
        visual.current_view(state, review.ViewReference.model_validate(record["view"]))
    archive = policy().resolve_file(record["archive_path"], overwrite=True)
    if archive.path.exists():
        if reports.digest_file(archive.path) != record["archive_hash"]:
            raise StateError("The stored BCF archive does not match its evidence hash.")
    else:
        source = input_policy().resolve_file(record["source_path"], create_parents=False, overwrite=True).path
        if reports.digest_file(source) != record["archive_hash"]:
            raise StateError("The BCF archive changed since preview.")
        from dataclasses import replace
        output = replace(archive, overwrite=False)
        with output.staged_write() as target:
            import shutil
            shutil.copyfile(source, target)
            if reports.digest_file(target) != record["archive_hash"]:
                raise StateError("The BCF archive changed during publication.")
    return {**store.REGISTRY.apply(project, "issue", record["issues_plan"], scope="bcf"), "version": "3.0"}
