"""Portable camera viewpoint exchange through the native viewpoint service."""

from __future__ import annotations

import json
from collections import OrderedDict
from threading import Lock
from typing import Any, Literal

from pydantic import Field

from .paths import policy
from .section_tools import Contract, Name
from . import visual_tools as visual


class SavedCamera(Contract):
    position_m: visual.Vec3
    quaternion_xyzw: tuple[float, float, float, float]
    direction: visual.Vec3
    up: visual.Vec3
    focal_point_m: visual.Vec3 | None = None
    aspect_ratio: visual.Positive
    projection: visual.Projection
    vertical_fov_deg: visual.Positive | None = None
    ortho_height_m: visual.Positive | None = None


class ManifestItem(Contract):
    type: visual.ViewpointType
    path: list[Name] = Field(max_length=32)
    camera: SavedCamera | None = None
    review_comments: list[list[Any]] = Field(default_factory=list)
    contains_visibility_overrides: bool = False
    contains_appearance_overrides: bool = False
    review_component_support: dict[str, Any] = Field(default_factory=dict)


class Manifest(Contract):
    schema_version: Literal["naviscoord.viewpoints/1"] = "naviscoord.viewpoints/1"
    coordinate_system: Literal["federation_world_m"] = "federation_world_m"
    items: list[ManifestItem] = Field(min_length=1, max_length=200)


_FIDELITY: OrderedDict[str, dict] = OrderedDict()
_FIDELITY_LOCK = Lock()


def transfer_fidelity(plan_id, fidelity=None):
    if not plan_id:
        return fidelity
    with _FIDELITY_LOCK:
        if fidelity is None:
            return _FIDELITY.get(plan_id)
        _FIDELITY[plan_id] = fidelity
        while len(_FIDELITY) > 64:
            _FIDELITY.popitem(last=False)
        return fidelity


def fidelity(manifest):
    return {
        "format": "naviscoord.viewpoints/1",
        "recreated_on_import": ["camera", "viewpoint_parent_folders"],
        "review_comments_metadata_count": sum(len(item.review_comments) for item in manifest.items),
        "review_comments_imported": 0,
        "non_camera_entries": sum(item.type != "viewpoint" or item.camera is None for item in manifest.items),
        "views_with_native_overrides": sum(item.contains_visibility_overrides or item.contains_appearance_overrides
                                           for item in manifest.items),
        "views_with_reported_redlines": sum((item.review_component_support.get("redline_count") or 0) > 0
                                            for item in manifest.items),
        "views_with_unverified_redlines": sum(item.type == "viewpoint" and
                                              item.review_component_support.get("redline_count") is None for item in manifest.items),
        "not_imported": ["native_comments", "markups", "tags", "appearance_overrides", "visibility_overrides",
                         "sectioning", "animation"],
        "native_xml_bridge_available": False,
        "native_xml_workflow": "Use Export Viewpoints and Import Viewpoints in the Navisworks Saved Viewpoints window.",
    }


def export(state: Any, request: visual.ExportViewpoints) -> dict[str, Any]:
    output = policy().resolve_file(request.path, overwrite=request.overwrite, create_parents=False)
    reply = visual.call(state, "viewpoint/manifest", {"refs": request.refs})
    if "error" in reply:
        return reply
    manifest = Manifest(items=[ManifestItem.model_validate({
        key: item[key] for key in ("type", "path", "camera", "contains_visibility_overrides",
                                   "contains_appearance_overrides", "review_component_support") if key in item
    } | {"review_comments": item.get("comments", [])}) for item in reply["items"]])
    data = json.dumps(manifest.model_dump(mode="json", exclude_none=True), ensure_ascii=False, indent=2)
    if len(data.encode("utf-8")) > 2 * 1024 * 1024:
        raise ValueError("The viewpoint manifest exceeds 2 MiB. Export a smaller folder.")
    output.path.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(data)
    return {"status": "completed", "path": str(output.path), "item_count": len(manifest.items),
            "attributes_exported": ["camera", "hierarchy", "review_comments", "native_override_flags"],
            "transfer_fidelity": fidelity(manifest)}


def import_specs(request: visual.ImportViewpoints) -> tuple[list[visual.ViewpointSpec], int, dict]:
    input_file = policy().resolve_file(request.path, overwrite=True, create_parents=False)
    with input_file.path.open("rb") as handle:
        data = handle.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("The viewpoint manifest exceeds 2 MiB.")
    raw = json.loads(data)
    if not isinstance(raw, dict) or raw.get("schema_version") != "naviscoord.viewpoints/1":
        raise ValueError("The file is not a supported NavisCoord viewpoint manifest.")
    manifest = Manifest.model_validate(raw)
    specs = []
    for item in manifest.items:
        if item.type != "viewpoint" or item.camera is None or not item.path:
            continue
        camera = item.camera
        pose = visual.Pose(
            position=visual.Point(xyz=camera.position_m),
            orientation=visual.Quaternion(kind="quaternion", xyzw=camera.quaternion_xyzw),
            projection=camera.projection,
            vertical_fov_deg=camera.vertical_fov_deg,
            ortho_height_m=camera.ortho_height_m,
            focal_point=visual.Point(xyz=camera.focal_point_m) if camera.focal_point_m else None,
            preserve_framing=False,
        )
        specs.append(visual.ViewpointSpec(
            name=item.path[-1], folder=request.destination, source=visual.PoseView(kind="pose", pose=pose),
            create_folder_path=item.path[:-1],
        ))
    if not 1 <= len(specs) <= 32:
        raise ValueError("Import between 1 and 32 camera viewpoints per operation.")
    return specs, len(manifest.items) - len(specs), fidelity(manifest)
