"""Scene rendering and ordered construction and animation deliverables."""

from __future__ import annotations

import json
import os
import subprocess
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image
from pydantic import Field, model_validator

from . import engineering_results as eng
from . import engineering_measure as measure
from . import quality_review as review
from . import quality_store as store
from . import quality_visual as visual_capture
from . import project_management as project_tools
from . import section_tools as section
from . import simulation
from . import timeliner
from . import visual_tools as visual
from .bridge import BridgeError
from .paths import PathPolicyError, policy
from .interrogation_tools import Scope
from .state import StateError

SEQUENCE = "render_sequence"


class SequenceRequest(section.Contract):
    directory: store.FilePath
    stem: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")] = "frame"
    view: review.ViewReference | None = None
    scratch_view: review.ViewReference | None = None
    viewpoints: list[visual.ViewpointRef] = Field(default_factory=list, max_length=250)
    scopes: list[measure.LiveScope] = Field(default_factory=list, max_length=250)
    evidence_ids: list[eng.ResultId] = Field(default_factory=list, max_length=250)
    scene: store.Ref | None = None
    times: simulation.Range = Field(default_factory=simulation.Range)
    schedule_id: eng.ResultId | None = None
    milestones: list[section.Name] = Field(default_factory=list, max_length=250)
    time_zone: section.Name | None = None
    basis: Literal["planned", "actual"] = "planned"
    width: Annotated[int, Field(ge=160, le=3840)] = 1920
    height: Annotated[int, Field(ge=120, le=2160)] = 1080
    format: Literal["png", "jpeg"] = "png"
    display: visual.Display | None = None
    overlay: bool = True
    video_path: store.FilePath | None = None
    fps: Annotated[int, Field(ge=1, le=60)] = 30
    hold_s: Annotated[float, Field(gt=0, le=30, allow_inf_nan=False)] | None = None
    overwrite: bool = False

    @model_validator(mode="after")
    def valid_source(self):
        if sum(bool(item) for item in (self.viewpoints, self.scopes, self.evidence_ids, self.scene, self.schedule_id)) != 1:
            raise ValueError("Choose one sequence source.")
        if bool(self.milestones) != bool(self.schedule_id):
            raise ValueError("Schedule sequences require milestone dates.")
        if self.video_path and (self.format != "png" or self.width % 2 or self.height % 2):
            raise ValueError("MP4 requires PNG frames with even width and height.")
        if self.hold_s is not None and (not self.video_path or self.scene):
            raise ValueError("Frame hold time is for video exports of discrete views or milestones.")
        if self.scratch_view and (not self.scene or self.view):
            raise ValueError("Choose a scratch view for an animation export, independently of the original view.")
        return self


def camera_state(state, target_id=None):
    bridge = state.bridge
    session = bridge.resolve_target(target_id) if target_id else bridge.resolve()
    bridge.require("camera/get_state", session=session)
    reply = bridge.call("camera/get_state", {"expected_document_fingerprint": session.document_fingerprint},
                        session=session, mutating=False)
    return session, reply


def get_state(state, target_id):
    session, result = camera_state(state, target_id)
    if "error" in result:
        return result
    return {"target_id": session.target_id, "camera": result, "render_style": result.get("render_style"),
            "lighting": result.get("lighting"), "engines": ["navisworks_scene"],
            "image_formats": ["png", "jpeg"], "sequence_formats": ["png", "jpeg"],
            "mp4_encoder_configured": bool(os.environ.get("NAVISCOORD_FFMPEG")),
            "primitive_visibility": "unavailable", "scene_lights": "unavailable",
            "materials": "use_appearance_state", "environment": "unavailable"}


def configure(state, target_id, display, preview, expected_camera_state_id, expected_document_fingerprint):
    if not display.model_dump(exclude_none=True):
        return eng.invalid("Choose a render style, lighting mode, or both.")
    session, current = camera_state(state, target_id)
    if "error" in current:
        return current
    detail = {"target_id": session.target_id, "document_fingerprint": session.document_fingerprint,
              "camera_state_id": current["camera_state_id"], "current_render_style": current.get("render_style"),
              "current_lighting": current.get("lighting"), "requested": display.model_dump(exclude_none=True),
              "warnings": ["Wireframe and Hidden Line prioritize edges. Surface colors may be obscured."]
              if display.render_style in {"wireframe", "hidden_line"} else []}
    if preview:
        return {"status": "planned", **detail}
    fingerprint = state.require_mutable(expected_document_fingerprint, session=session)
    if expected_camera_state_id != detail["camera_state_id"]:
        return eng.invalid("Apply with the current camera state ID from the render preview.")
    state.bridge.require("camera/set_pose", session=session)
    result = state.bridge.call("camera/set_pose", {"display": detail["requested"], "target_id": session.target_id,
                               "expected_document_fingerprint": fingerprint,
                               "expected_camera_state_id": expected_camera_state_id}, session=session, mutating=True)
    return {**result, "render_warnings": detail["warnings"]}


def scene_fields(frame):
    pose = None
    planes = []
    for track in frame["tracks"]:
        values = track["values"]
        if track["kind"] == "camera":
            fields = {key: values[key] for key in ("projection", "vertical_fov_deg", "ortho_height_m") if key in values}
            if "position_m" in values:
                fields["position"] = {"xyz": values["position_m"], "frame": "world"}
            if "rotation_xyzw" in values:
                fields["orientation"] = {"kind": "quaternion", "xyzw": values["rotation_xyzw"]}
            pose = visual.Pose.model_validate(fields)
        elif track["kind"] == "section_plane":
            rotation = values.get("rotation_xyzw", (0, 0, 0, 1))
            direction = simulation.transform((0, 0, 1), {"pivot_m": (0, 0, 0), "values": {"rotation_xyzw": rotation}})
            planes.append(section.Plane(slot=track["plane_index"] + 1, point=values.get("position_m", (0, 0, 0)),
                                        direction=direction, enabled=values.get("enabled", True)))
    return {"pose": pose, "section_planes": planes}


def milestone_fields(rows, request, zone, moment):
    flags = {}
    for row in rows:
        status = timeliner.basis_state(row, request.basis, zone, moment, moment)
        visible = status.get("scheduled_visibility")
        if visible is None:
            continue
        if row.get("attachments_exhaustive") is False or row.get("unresolved_set_count") or row.get("unresolved_item_count"):
            raise StateError("Milestone rendering requires complete, resolved attachments for visible tasks.")
        for path in row.get("item_paths", []):
            if path in flags and flags[path] != visible:
                raise StateError("The milestone assigns incompatible visibility to an attached item.")
            flags[path] = visible
    return {"show_paths": sorted(path for path, visible in flags.items() if visible),
            "hide_paths": sorted(path for path, visible in flags.items() if not visible)}


def frame_specs(project, request, view):
    if request.viewpoints:
        return [({"viewpoint": item}, item.name or item.guid or "Saved viewpoint") for item in request.viewpoints]
    if request.scopes:
        return [({"live_scope": item}, "Selected scope") for item in request.scopes]
    if request.evidence_ids:
        return [({"evidence_id": item}, "Evidence view") for item in request.evidence_ids]
    if request.scene:
        _, scene = simulation.scene_record(project, request.scene)
        has_motion = any(track.kind == "object" for track in scene.tracks)
        if has_motion and (request.scratch_view is None or request.scratch_view.target_id == scene.target_id):
            raise StateError("Object motion requires an independently targeted disposable NWF.")
        if has_motion and any(track.kind != "object" for track in scene.tracks):
            raise StateError("Use a static scratch camera and section state for object-motion frames.")
        end = request.times.end_s if request.times.end_s is not None else scene.duration_s
        if end > scene.duration_s:
            raise StateError("The export range exceeds the animation duration.")
        step = request.times.step_s or 1 / request.fps
        samples = simulation.sample_times(request.times.start_s, end, step,
                                          () if request.video_path else simulation.events(scene))
        frames = [simulation.frame_at(scene, value) for value in samples]
        return [(dict(motion=frame["tracks"]) if has_motion else scene_fields(frame), f"{frame['time_s']:.3f} s") for frame in frames]
    metadata, rows = timeliner.load_schedule(project, request.schedule_id)
    if not measure.same_revision(metadata, view.model_dump()) or not metadata.get("attachments_resolved"):
        raise StateError("Capture the schedule with attachments on the current model revision before rendering milestones.")
    zone = timeliner.zone(request.time_zone or metadata.get("time_zone"))
    return [(milestone_fields(rows, request, zone, timeliner.instant(moment, zone)), moment) for moment in request.milestones]


def encoder():
    value = os.environ.get("NAVISCOORD_FFMPEG")
    path = Path(value) if value else None
    if path is None or not path.is_absolute() or not path.is_file():
        raise StateError("Configure an absolute NAVISCOORD_FFMPEG executable to enable managed MP4 exports.")
    probe = path.with_name("ffprobe" + path.suffix)
    if not probe.is_file():
        raise StateError("The configured encoder requires ffprobe in the same directory.")
    return path, probe


def run_process(command, check):
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        try:
            while True:
                check("Encoding or verifying managed video")
                try:
                    output, error = process.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            process.kill()
            process.communicate()
            raise
        if process.returncode:
            raise StateError(error.decode("utf-8", errors="replace")[-1500:] or "The video utility failed.")
        return output


def encode_video(request, outputs, check, tools):
    ffmpeg, ffprobe = tools
    target = policy().resolve_file(request.video_path, overwrite=request.overwrite)
    if target.path.suffix.lower() != ".mp4":
        raise StateError("Use an .mp4 path for the managed video.")
    pattern = str(outputs[0].parent).replace("%", "%%") + os.sep + outputs[0].stem[:-6] + "%06d.png"
    repeats = max(1, round(request.hold_s * request.fps)) if request.hold_s else 1
    frame_count = len(outputs) * repeats
    with target.staged_write() as stage:
        run_process([str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y", "-framerate", f"{request.fps}/{repeats}",
                     "-start_number", "1", "-i", pattern, "-vf", f"fps={request.fps}", "-frames:v", str(frame_count), "-c:v", "libx264",
                     "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", str(stage)], check)
        data = run_process([str(ffprobe), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,avg_frame_rate,nb_frames,duration", "-of", "json", str(stage)], check)
        streams = json.loads(data).get("streams") or []
        if len(streams) != 1:
            raise StateError("The encoded file has no verified video stream.")
        stream = streams[0]
        if (stream.get("width"), stream.get("height"), stream.get("avg_frame_rate"), stream.get("nb_frames")) != (
            request.width, request.height, f"{request.fps}/1", str(frame_count)
        ):
            raise StateError("The encoded video differs from the requested dimensions, rate, or frame count.")
        if not stream.get("duration") or not abs(float(stream["duration"]) - frame_count / request.fps) <= 0.001:
            raise StateError("The encoded video duration differs from the frame manifest.")
        with stage.open("rb") as encoded:
            digest = sha256()
            for block in iter(lambda: encoded.read(1024 * 1024), b""):
                digest.update(block)
        size = stage.stat().st_size
    return {**target.to_json(), "format": "mp4", "renderer": "managed_scene_frames", "sha256": digest.hexdigest(),
            "bytes": size, "fps": request.fps, "frame_count": frame_count, "duration_s": frame_count / request.fps}


def scratch_geometry(state, scene, scratch, check):
    original = project_tools.info(state, scene.target_id, limit=200)
    copy = project_tools.info(state, scratch.target_id, limit=200)
    if not original.get("path") or not copy.get("path") or Path(original["path"]).resolve() == Path(copy["path"]).resolve():
        raise StateError("Object rendering requires distinct original and disposable document paths.")
    if original.get("fingerprint") != scene.document_fingerprint or original.get("model_revision") != scene.model_revision:
        raise StateError("Rebind the animation to the current working model revision.")
    if copy.get("format") != ".nwf" or copy.get("dirty_state") != "clean":
        raise StateError("Open a clean disposable NWF checkpoint on the scratch target.")
    fields = ("loaded_path", "source_guid", "units", "native_transform")
    if original.get("models") != copy.get("models") or original.get("models") != len(original.get("source_models", [])) or [
        tuple(item.get(key) for key in fields) for item in original.get("source_models", [])
    ] != [tuple(item.get(key) for key in fields) for item in copy.get("source_models", [])]:
        raise StateError("The disposable federation does not have the same ordered sources and placements as the original.")
    path_ids = [path for track in scene.tracks for path in track.item_paths]
    scope = Scope(kind="paths", path_ids=path_ids, location="self_and_descendants")
    captures = []
    for target, fingerprint, revision in (
        (scene.target_id, scene.document_fingerprint, scene.model_revision),
        (scratch.target_id, scratch.document_fingerprint, scratch.model_revision),
    ):
        result, rows = measure.live_pages(state, measure.LiveScope(scope=scope, granularity="geometry", target_id=target,
                                          expected_document_fingerprint=fingerprint, expected_model_revision=revision),
                                          "engineering_inventory", check)
        if not result.get("exhaustive") or result.get("unmapped_count") or not rows:
            raise StateError("Resolve every motion target to leaf geometry in both federations.")
        captures.append({row["path_id"]: (row.get("primitive_count"), row.get("source_identifiers"), row.get("item_transform"))
                         for row in rows})
    if captures[0] != captures[1]:
        raise StateError("Leaf geometry evidence differs between motion targets and the disposable copy.")
    return sorted(captures[0])


def motion_frame(state, project, request, fields, label, destination, view, geometry, check):
    bridge = state.bridge
    pinned = bridge.resolve_target(view.target_id)
    state.require_mutable(view.document_fingerprint, session=pinned)
    bridge.require("review/capture_motion", session=pinned)
    if not bridge.capabilities(session=pinned, refresh=True).get("advanced_simulation", {}).get("scratch_motion_capture"):
        raise StateError("Configure the disposable Navisworks session with a simulation scratch root.")
    tracks = simulation.object_tracks({"tracks": fields})
    groups = {}
    for path in geometry:
        track = simulation.motion_at(path, tracks)
        if track is None:
            continue
        if "color_rgb" in track["values"] or "transparency" in track["values"]:
            raise StateError("Scratch motion rendering supports transforms. Appearance remains available in evaluated track data.")
        origin = simulation.transform((0, 0, 0), track)
        axes = [simulation.transform(tuple(float(i == j) for i in range(3)), track) for j in range(3)]
        matrix = [[axes[column][axis] - origin[axis] for column in range(3)] + [origin[axis]] for axis in range(3)]
        group = groups.setdefault(track["id"], {"path_ids": [], "matrix_m": matrix})
        group["path_ids"].append(path)
    annotations = [visual_capture.Annotation(kind="text", text=label, points_px=[(12, 12)])] if request.overlay else []
    capture = visual_capture.CaptureRequest(path=str(destination), view=view, width=request.width, height=request.height,
                                           format=request.format, overwrite=request.overwrite, annotations=annotations)
    if not groups:
        return visual_capture.capture_frame(state, project, capture, pinned, view.document_fingerprint,
                                            view.model_revision, []), view.model_revision, "working_document_untouched"
    check("Applying one disposable motion frame")
    with visual_capture.VISUAL_LOCK:
        result = bridge.call("review/capture_motion", {"target_id": view.target_id,
            "expected_document_fingerprint": view.document_fingerprint, "expected_model_revision": view.model_revision,
            "width": request.width, "height": request.height, "motion": list(groups.values()),
        }, session=pinned, mutating=True)
    if result.get("status") != "completed" or result.get("restoration") != "verified":
        raise StateError(result.get("detail") or "The disposable motion frame or transform restoration could not be verified.")
    raw = b64decode(result["base64"], validate=True)
    with Image.open(BytesIO(raw)) as image:
        rgb = image.convert("RGB")
    if rgb.size != (request.width, request.height):
        raise StateError("The native motion frame dimensions differ from the requested size.")
    manifest = visual_capture.write_image(project, capture, rgb, raw, [], {"target_id": view.target_id,
        "document_fingerprint": view.document_fingerprint, "model_revision": result["scratch_model_revision"],
        "renderer": result.get("renderer", "navisworks_scene"), "motion_origin": "managed_disposable_federation"})
    return manifest, result["scratch_model_revision"], "verified"


def export_sequence(state, project, request, result_id, limit, cursor, run_async):
    if result_id:
        store.result(project, result_id, {SEQUENCE})
        return eng.STORE.page(result_id, SEQUENCE, limit, cursor, {}, lambda row: True)
    if request is None or cursor:
        return eng.invalid("Supply a sequence request or a result ID to continue.")
    eng.writes_allowed()
    tools = encoder() if request.video_path else None
    folder = policy().resolve_dir(request.directory).path
    session, fingerprint, revision = visual_capture.current_view(state, request.scratch_view or request.view)
    view = review.ViewReference(target_id=session.target_id, document_fingerprint=fingerprint, model_revision=revision)
    specs = frame_specs(project, request, view)

    def work(check):
        rows, outputs = [], []
        status, video, error = "verified", None, None
        try:
            scratch = view
            working_view = view
            geometry = scratch_geometry(state, simulation.scene_record(project, request.scene)[1], scratch, check) if request.scratch_view else []
            for index, (fields, label) in enumerate(specs, 1):
                check(f"Rendering frame {index} of {len(specs)}", done=index - 1, total=len(specs))
                extension = "png" if request.format == "png" else "jpg"
                destination = folder / f"{request.stem}-{index:06d}.{extension}"
                expected = working_view
                annotations = [visual_capture.Annotation(kind="text", text=label, points_px=[(12, 12)])] if request.overlay else []
                payload = dict(fields)
                evidence_id = payload.pop("evidence_id", None)
                if "motion" in payload:
                    image, revision, restoration = motion_frame(state, project, request, payload["motion"], label,
                                                                 destination, scratch, geometry, check)
                    scratch = scratch.model_copy(update={"model_revision": revision})
                    artifact, capture_id = image["evidence"], image["result_id"]
                elif evidence_id:
                    evidence = store.result(project, evidence_id, {"review_image"})["evidence"]
                    if (evidence["width"], evidence["height"], evidence["mime_type"]) != (request.width, request.height,
                                                                                           "image/" + request.format):
                        raise StateError("Evidence frames must match the requested image format and dimensions.")
                    data = visual_capture.artifact_file(evidence)
                    policy().resolve_file(destination, overwrite=request.overwrite).write_bytes(data)
                    artifact = {**evidence, "path": str(destination)}
                    capture_id, restoration = evidence_id, "working_document_untouched"
                else:
                    capture = visual_capture.CaptureRequest(path=str(destination), view=expected, width=request.width,
                        height=request.height, format=request.format, display=request.display, overwrite=request.overwrite,
                        annotations=annotations, **payload)
                    result = visual_capture.capture(state, project, "capture", capture, None, False)
                    artifact = (result.get("image") or {}).get("evidence") or {}
                    if result.get("status") != "completed" or not artifact:
                        raise StateError(result.get("operation_error") or result.get("restoration_error") or "Frame capture failed.")
                    capture_id, restoration = result["image"]["result_id"], result.get("restoration", "working_document_untouched")
                    if result.get("restored_model_revision"):
                        working_view = working_view.model_copy(update={"model_revision": result["restored_model_revision"]})
                rows.append({"index": index, "label": label, "path": str(destination), "image_id": capture_id,
                             "sha256": artifact.get("sha256"), "restoration": restoration,
                             "width": artifact["width"], "height": artifact["height"], "renderer": artifact.get("renderer")})
                outputs.append(destination)
            if request.video_path:
                video = encode_video(request, outputs, check, tools)
        except eng.Cancelled:
            partial = store.create_result(project, SEQUENCE, {"view": view.model_dump(), "requested_frames": len(specs),
                "status": "cancelled", "frames_written": len(rows)}, rows, status="partial")
            raise eng.Cancelled({"result_id": partial["result_id"], "frames_written": len(rows)}) from None
        except (StateError, BridgeError, PathPolicyError, OSError, ValueError) as failure:
            status, error = "partial" if rows else "failed", str(failure)
        manifest = store.create_result(project, SEQUENCE, {"view": view.model_dump(), "requested_frames": len(specs),
            "frames_written": len(rows), "video": video, "error": error}, rows, status=status)
        page = eng.STORE.page(manifest["result_id"], SEQUENCE, limit, None, {}, lambda row: True)
        if status == "failed":
            page.update(error="render_export_failed", detail=error)
        return page

    return eng.JOBS.submit("render_sequence", work) if run_async else work(lambda note, **progress: None)
