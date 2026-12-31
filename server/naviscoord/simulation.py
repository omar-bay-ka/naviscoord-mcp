"""Managed motion, time sampling, and revision-bound spatial analysis."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from datetime import timedelta
from itertools import product
from math import acos, ceil, hypot, sin
from threading import RLock
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, FiniteFloat, model_validator

from . import engineering_measure as measure
from . import engineering_results as eng
from . import quality_store as store
from . import timeliner
from .engineering_mesh import box_distance, cross, mesh_distance, registered_geometry
from .engineering_revisions import identity
from .interrogation_tools import Scope
from .section_tools import Contract, Name
from .state import StateError

SCENE = "simulation_scene"
EVALUATION = "simulation_evaluation"
CLASHES = "simulation_clashes"
Vector = measure.Vector
Quaternion = tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
Positive = Annotated[FiniteFloat, Field(gt=0)]
Seconds = Annotated[FiniteFloat, Field(ge=0, le=86400)]


class Frame(Contract):
    time_s: Seconds
    position_m: Vector | None = None
    rotation_xyzw: Quaternion | None = None
    scale: tuple[Positive, Positive, Positive] | None = None
    color_rgb: tuple[Annotated[FiniteFloat, Field(ge=0, le=1)],
                     Annotated[FiniteFloat, Field(ge=0, le=1)],
                     Annotated[FiniteFloat, Field(ge=0, le=1)]] | None = None
    transparency: Annotated[FiniteFloat, Field(ge=0, le=1)] | None = None
    projection: Literal["perspective", "orthographic"] | None = None
    vertical_fov_deg: Annotated[FiniteFloat, Field(gt=0, lt=179)] | None = None
    ortho_height_m: Positive | None = None
    enabled: bool | None = None


class Track(Contract):
    id: store.Key
    kind: Literal["object", "camera", "section_plane"]
    item_paths: list[Name] = Field(default_factory=list, max_length=1000)
    pivot_m: Vector = (0, 0, 0)
    plane_index: Annotated[int, Field(ge=0, le=5)] | None = None
    interpolation: Literal["linear", "step"] = "linear"
    frames: list[Frame] = Field(min_length=1, max_length=250)

    @model_validator(mode="after")
    def valid_track(self):
        if bool(self.item_paths) != (self.kind == "object") or len(set(self.item_paths)) != len(self.item_paths):
            raise ValueError("Object tracks need distinct model paths. Other tracks operate on their own component.")
        if (self.plane_index is not None) != (self.kind == "section_plane"):
            raise ValueError("Section tracks require a plane index.")
        if any(b.time_s <= a.time_s for a, b in zip(self.frames, self.frames[1:])):
            raise ValueError("Keyframe timestamps must be strictly increasing.")
        fields = {"position_m", "rotation_xyzw"}
        fields.update({"object": {"scale", "color_rgb", "transparency"}, "camera": {
            "projection", "vertical_fov_deg", "ortho_height_m"}, "section_plane": {"enabled"}}[self.kind])
        for frame in self.frames:
            present = frame.model_dump(exclude_none=True).keys() - {"time_s"}
            if not present or present - fields:
                raise ValueError("A keyframe requires properties supported by its track.")
            if frame.rotation_xyzw is not None and abs(hypot(*frame.rotation_xyzw) - 1) > 1e-6:
                raise ValueError("Rotation must be a unit world-space quaternion in xyzw order.")
        return self


class ScheduleLink(Contract):
    schedule_id: eng.ResultId
    task_id: Name
    offset_s: FiniteFloat = 0
    clip_start_s: Seconds = 0
    clip_end_s: Seconds | None = None


class Scene(Contract):
    name: Name
    duration_s: Annotated[Seconds, Field(gt=0)]
    loop: bool = False
    target_id: Name | None = None
    document_fingerprint: Name | None = None
    model_revision: Name | None = None
    tracks: list[Track] = Field(default_factory=list, max_length=64)
    links: list[ScheduleLink] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def valid_scene(self):
        ids, paths, planes = set(), set(), set()
        camera = False
        for track in self.tracks:
            if track.id in ids or track.frames[-1].time_s > self.duration_s:
                raise ValueError("Track IDs must be unique and keyframes must fit the scene duration.")
            ids.add(track.id)
            if track.kind == "object":
                if not self.target_id or not self.document_fingerprint or not self.model_revision:
                    raise ValueError("Object tracks require a pinned target, document, and model revision.")
                for path in track.item_paths:
                    if any(path == prior or path.startswith(prior + "/") or prior.startswith(path + "/") for prior in paths):
                        raise ValueError("Two tracks target the same item or overlapping parent and child paths.")
                    paths.add(path)
            elif track.kind == "camera":
                if camera:
                    raise ValueError("A scene has at most one camera track.")
                camera = True
            else:
                if track.plane_index in planes:
                    raise ValueError("Two tracks target the same section plane.")
                planes.add(track.plane_index)
        for link in self.links:
            end = self.duration_s if link.clip_end_s is None else link.clip_end_s
            if not link.clip_start_s < end <= self.duration_s:
                raise ValueError("The linked clip range must have positive duration inside the scene.")
        return self


class SceneChange(Contract):
    scene_id: store.Key
    expected_version: int = Field(default=0, ge=0)
    operation: Literal["upsert", "duplicate", "delete", "upsert_track", "remove_track", "upsert_keyframe",
                       "remove_keyframe", "set_schedule_links"] = "upsert"
    scene: Scene | None = None
    source: store.Ref | None = None
    track: Track | None = None
    track_id: store.Key | None = None
    frame: Frame | None = None
    time_s: Seconds | None = None
    links: list[ScheduleLink] | None = Field(None, max_length=64)


class Range(Contract):
    start_s: Seconds = 0
    end_s: Seconds | None = None
    step_s: Positive | None = None


class ClashRequest(Contract):
    first: measure.LiveScope
    second: measure.LiveScope
    scene: store.Ref | None = None
    schedule_id: eng.ResultId | None = None
    first_task_ids: list[Name] = Field(default_factory=list, max_length=1000)
    second_task_ids: list[Name] = Field(default_factory=list, max_length=1000)
    time_zone: Name | None = None
    schedule_start: Name | None = None
    schedule_end: Name | None = None
    basis: Literal["planned", "actual"] = "planned"
    times: Range = Field(default_factory=Range)
    tolerance_m: Annotated[FiniteFloat, Field(ge=0)] = 0
    method: Literal["bounding_box", "tessellated_distance"] = "bounding_box"


def scene_record(project, reference):
    row = store.REGISTRY.get(project, SCENE, reference.id, reference.version)
    if row.get("deleted"):
        raise StateError("The selected simulation scene was deleted.")
    return row, Scene.model_validate(row["scene"])


def list_scenes(state, project, source, target_id, limit, offset):
    if source == "managed":
        rows = [row for row in store.REGISTRY.current(project, SCENE) if not row.get("deleted")]
        return {"kind": "managed", "rows": rows[offset:offset + limit],
                "next_offset": offset + limit if len(rows) > offset + limit else None}
    bridge = state.bridge
    session = bridge.resolve_target(target_id) if target_id else bridge.resolve()
    bridge.require(timeliner.READ if source == "native_task_references" else "animation/viewpoints", session=session)
    if source == "native_task_references":
        _, rows = timeliner.capture(state, lambda note: None, target_id=session.target_id)
        references = [{"task_id": row["id"], "name": row["name"], "reference": row["animation"],
                       "behavior": row["animation_behavior"]} for row in rows if row.get("animation")]
        return {"kind": source, "rows": references[offset:offset + limit],
                "next_offset": offset + limit if len(references) > offset + limit else None}
    return bridge.call("animation/viewpoints", {"expected_document_fingerprint": session.document_fingerprint,
                       "limit": limit, "offset": offset}, session=session, mutating=False)


def scene_bindings(state, scene, check):
    paths = sorted({path for track in scene.tracks for path in track.item_paths})
    if not paths:
        return []
    request = measure.LiveScope(scope=Scope(kind="paths", path_ids=paths, location="self"), granularity="node",
        target_id=scene.target_id, expected_document_fingerprint=scene.document_fingerprint,
        expected_model_revision=scene.model_revision)
    metadata, rows = measure.live_pages(state, request, "engineering_inventory", check)
    if not metadata.get("exhaustive") or metadata.get("unmapped_count") or set(paths) != {row["path_id"] for row in rows}:
        raise StateError("Capture every exact animation target before saving a model-bound scene.")
    return scoped_identities(metadata, rows)


def scoped_identities(metadata, rows):
    sources = {source["model_index"]: source.get("source_guid") for source in metadata["source_models"]}
    return [{"path_id": row["path_id"], "source_guid": sources[row["model_index"]], "authoring_id": identity(row)} for row in rows]


def rebind_scene(state, project, reference, live, source_pairs, run_async):
    if reference is None or live is None:
        return eng.invalid("Supply a retained scene and the current model scope.")
    scene_row, scene = scene_record(project, reference)
    baseline = scene_row.get("binding_evidence") or []
    if not baseline:
        raise StateError("Save the versioned scene against its original live model to retain rebinding evidence.")
    if len(source_pairs) != len(set(source_pairs.values())):
        raise StateError("Pair old and replacement sources one-to-one.")

    def work(check):
        metadata, rows = measure.live_pages(state, live, "engineering_inventory", check)
        if not metadata.get("exhaustive") or metadata.get("unmapped_count"):
            raise StateError("Resolve the complete replacement scope before rebinding a scene.")
        active = defaultdict(list)
        for row in scoped_identities(metadata, rows):
            if row["source_guid"] and row["authoring_id"]:
                active[(row["source_guid"], tuple(row["authoring_id"]))].append(row["path_id"])
        owners = {path: track.id for track in scene.tracks for path in track.item_paths}
        for old in baseline:
            old_guid, authoring = old["source_guid"], old["authoring_id"]
            matches = active[(source_pairs.get(old_guid, old_guid), tuple(authoring))] if old_guid and authoring else []
            yield {"track_id": owners.get(old["path_id"]), "prior_path_id": old["path_id"], "candidate_count": len(matches),
                   "candidate_paths": matches[:200], "status": "unverified" if not authoring or not old_guid else
                   "missing" if not matches else "ambiguous" if len(matches) > 1 else "resolved",
                   "model_revision": metadata["model_revision"], "target_id": metadata["target_id"],
                   "document_fingerprint": metadata["document_fingerprint"]}

    def result(check):
        rows = list(work(check))
        manifest = store.create_result(project, "simulation_rebinding", {"scene": reference.model_dump()}, rows)
        return eng.STORE.page(manifest["result_id"], "simulation_rebinding", 50, None, {}, lambda row: True)

    return eng.JOBS.submit("animation_rebinding", result) if run_async else result(lambda note: None)


def scene_impact(project, target_id, revision):
    active = []
    for row in store.REGISTRY.current(project, SCENE):
        scene = row.get("scene") or {}
        if row.get("deleted") or scene.get("target_id") != target_id or scene.get("model_revision") != revision:
            continue
        count = sum(len(track.get("item_paths", [])) for track in scene["tracks"])
        if count:
            active.append({"scene_id": row["id"], "version": row["version"], "item_count": count})
    return {"affected_scene_count": len(active), "scenes": active[:50]}


def manage_scene(project, mode, request, reference, plan_id, *, state=None):
    if mode == "inspect":
        if reference is None:
            return eng.invalid("Supply a scene and version.")
        return scene_record(project, reference)[0]
    eng.writes_allowed()
    if mode == "apply":
        if not plan_id:
            return eng.invalid("Supply the scene preview plan ID.")
        return store.REGISTRY.apply(project, SCENE, plan_id)
    if request is None:
        return eng.invalid("Supply a scene change.")
    operation = request.operation
    scene = request.scene
    if operation == "duplicate":
        if request.source is None or request.expected_version:
            raise StateError("Duplicate an existing scene to a new scene ID.")
        _, scene = scene_record(project, request.source)
    if operation in {"upsert_track", "remove_track", "upsert_keyframe", "remove_keyframe", "set_schedule_links", "delete"}:
        row = store.REGISTRY.get(project, SCENE, request.scene_id)
        if row["version"] != request.expected_version or row.get("deleted"):
            raise StateError("Use the current scene version.")
        scene = Scene.model_validate(row["scene"])
        tracks = {track.id: track for track in scene.tracks}
        if operation == "upsert_track":
            if request.track is None:
                raise StateError("Supply the track and its keyframes.")
            tracks[request.track.id] = request.track
        elif operation == "remove_track":
            if tracks.pop(request.track_id, None) is None:
                raise StateError("The track does not exist.")
        elif operation in {"upsert_keyframe", "remove_keyframe"}:
            if request.track_id not in tracks:
                raise StateError("The track does not exist.")
            track = tracks[request.track_id]
            frames = {frame.time_s: frame for frame in track.frames}
            if operation == "upsert_keyframe" and request.frame is not None:
                frames[request.frame.time_s] = request.frame
            elif operation != "remove_keyframe" or frames.pop(request.time_s, None) is None:
                raise StateError("Supply a keyframe or an existing timestamp to remove.")
            tracks[track.id] = Track.model_validate({**track.model_dump(), "frames": [frames[key] for key in sorted(frames)]})
        overrides = {"tracks": list(tracks.values())}
        if operation == "set_schedule_links":
            overrides["links"] = request.links or []
        scene = Scene.model_validate({**scene.model_dump(), **overrides})
    if scene is None:
        raise StateError("Supply the managed scene definition.")
    for link in scene.links:
        _, tasks = timeliner.load_schedule(project, link.schedule_id)
        if sum(task.get("id") == link.task_id for task in tasks) != 1:
            raise StateError("A schedule link needs a unique task in the referenced schedule version.")
    record = {"kind": "managed", "name": scene.name, "deleted": operation == "delete",
              "scene": scene.model_dump(mode="json")}
    if state is not None and operation != "delete":
        record["binding_evidence"] = scene_bindings(state, scene, lambda note: None)
    return store.REGISTRY.preview(project, SCENE, [store.change(request.scene_id, request.expected_version, record, operation)])


def slerp(a, b, fraction):
    cosine = sum(x * y for x, y in zip(a, b))
    if cosine < 0:
        b, cosine = tuple(-x for x in b), -cosine
    if cosine > 0.9995:
        values = tuple(x + fraction * (y - x) for x, y in zip(a, b))
        return tuple(value / hypot(*values) for value in values)
    angle = acos(min(cosine, 1))
    return tuple((sin((1 - fraction) * angle) * x + sin(fraction * angle) * y) / sin(angle) for x, y in zip(a, b))


def at(track, seconds):
    fields = defaultdict(list)
    for frame in track.frames:
        for key, value in frame.model_dump(exclude_none=True, exclude={"time_s"}).items():
            fields[key].append((frame.time_s, value))
    values = {}
    for key, samples in fields.items():
        index = bisect_right([timestamp for timestamp, _ in samples], seconds)
        if index == 0:
            continue
        t0, a = samples[index - 1]
        if index == len(samples) or track.interpolation == "step" or isinstance(a, (bool, str)):
            values[key] = a
            continue
        t1, b = samples[index]
        ratio = (seconds - t0) / (t1 - t0)
        if key == "rotation_xyzw":
            values[key] = slerp(a, b, ratio)
        elif isinstance(a, (tuple, list)):
            values[key] = tuple(x + (y - x) * ratio for x, y in zip(a, b))
        else:
            values[key] = a + (b - a) * ratio
    return values


def frame_at(scene, seconds):
    return {"time_s": seconds, "tracks": [{"id": track.id, "kind": track.kind, "item_paths": track.item_paths,
            "pivot_m": track.pivot_m, "plane_index": track.plane_index, "values": values}
            for track in scene.tracks if (values := at(track, seconds))]}


def sample_times(start, end, step, events=()):
    if end < start:
        raise StateError("The sample range must be ordered.")
    if step is None or start == end:
        return sorted({start, end, *(event for event in events if start <= event <= end)})
    count = ceil((end - start) / step)
    if count > 1999:
        raise StateError("The sample range exceeds 2,000 frames. Increase the step or shorten the range.")
    result = sorted({start, end, *(start + i * step for i in range(1, count)),
                     *(event for event in events if start <= event <= end)})
    if len(result) > 2000:
        raise StateError("The sample range and its transitions exceed 2,000 frames.")
    return result


def events(scene):
    return (frame.time_s for track in scene.tracks for frame in track.frames)


def transform(point, track):
    if track is None:
        return tuple(point)
    values, pivot = track["values"], track["pivot_m"]
    scale = values.get("scale", (1, 1, 1))
    delta = values.get("position_m", (0, 0, 0))
    rotation = values.get("rotation_xyzw", (0, 0, 0, 1))
    adjusted = tuple((value - centre) * factor for value, centre, factor in zip(point, pivot, scale))
    q, w = rotation[:3], rotation[3]
    r = cross(q, adjusted)
    rr = cross(q, r)
    return tuple(centre + shift + v + 2 * (w * x + y)
                 for centre, shift, v, x, y in zip(pivot, delta, adjusted, r, rr))


def bound_after(box, track):
    if box is None or track is None:
        return box
    vertices = [transform(point, track) for point in product(*zip(*box))]
    return tuple(map(min, zip(*vertices))), tuple(map(max, zip(*vertices)))


def object_tracks(frame):
    return {path: track for track in frame["tracks"] if track["kind"] == "object" for path in track["item_paths"]}


def motion_at(path, tracks):
    if path in tracks:
        return tracks[path]
    parent, separator, _ = path.rpartition("/")
    while separator:
        if parent in tracks:
            return tracks[parent]
        parent, separator, _ = parent.rpartition("/")
    return None


def evaluate(project, reference, times, result_id, limit, cursor, *, state=None, include_bounds=False):
    if result_id:
        store.result(project, result_id, {EVALUATION})
        return eng.STORE.page(result_id, EVALUATION, limit, cursor, {}, lambda row: True)
    if reference is None or cursor:
        return eng.invalid("Supply a scene version or the retained evaluation result ID.")
    record, scene = scene_record(project, reference)
    end_s = times.start_s if times.end_s is None else times.end_s
    if end_s > scene.duration_s:
        raise StateError("The evaluation range exceeds the scene duration.")
    samples = sample_times(times.start_s, end_s, times.step_s, events(scene))
    captured = []
    if include_bounds:
        paths = [path for track in scene.tracks for path in track.item_paths]
        if len(paths) > 500:
            raise StateError("Narrow the scene scope to at most 500 items for live bounds.")
        if paths:
            operand = measure.LiveScope(target_id=scene.target_id, expected_document_fingerprint=scene.document_fingerprint,
                                        expected_model_revision=scene.model_revision, granularity="node",
                                        scope=Scope(kind="paths", path_ids=paths, location="self"))
            metadata, captured = measure.bounds_capture(state, operand, lambda note: None)
            if not metadata.get("exhaustive") or metadata.get("unmapped_count"):
                raise StateError("Some scene targets could not be resolved at the captured model revision.")

    def frames():
        for seconds in samples:
            frame = frame_at(scene, seconds)
            if include_bounds:
                motions = object_tracks(frame)
                frame["items"] = [{"path_id": row["path_id"],
                                   "bounds_m": bound_after(measure.bounds(row.get("bounds", row)), motion_at(row["path_id"], motions))}
                                  for row in captured]
            yield frame

    manifest = store.create_result(project, EVALUATION, {"scene_id": record["id"], "scene_version": record["version"],
        "space": "federation_world_metres", "object_position": "delta", "camera_position": "absolute"},
        frames())
    return eng.STORE.page(manifest["result_id"], EVALUATION, limit, None, {}, lambda row: True)


def capture_operands(state, request, check):
    captures = []
    for operand in (request.first, request.second):
        pinned = measure.pin_scope(state, operand)
        if request.method == "tessellated_distance":
            metadata, rows = measure.mesh_capture(state, pinned, check)
        else:
            metadata, rows = measure.bounds_capture(state, pinned, check)
            rows = [{**row.get("bounds", row), "path_id": row["path_id"]} for row in rows]
        captures.append((metadata, rows))
    if not measure.same_revision(captures[0][0], captures[1][0]):
        raise StateError("Both clash selections must belong to the same target, document, and model revision.")
    return captures


def scheduled_intervals(tasks, task_ids, origin, local_zone, basis):
    if not task_ids:
        return None
    selected = [row for row in tasks if row.get("id") in task_ids]
    if len(selected) != len(set(task_ids)):
        raise StateError("The schedule does not contain every requested work-package task.")
    result = defaultdict(list)
    for row in selected:
        if not row.get("active", True) or row.get(f"{basis}_enabled") is False:
            continue
        first, last = (timeliner.instant(row.get(f"{basis}_{edge}"), local_zone) for edge in ("start", "end"))
        if first is None or last is None or not row.get("item_paths") or row.get("attachments_exhaustive") is False:
            raise StateError("Each scheduled work package requires dates and complete, resolved attachments.")
        for path in row["item_paths"]:
            result[path].append(((first - origin).total_seconds(), (last - origin).total_seconds(), row["id"]))
    return result


def activity_at(path, intervals, seconds):
    if intervals is None:
        return ()
    active = set()
    entry = path
    while entry:
        active.update(task for start, end, task in intervals.get(entry, ()) if start <= seconds < end or start == seconds == end)
        entry = entry.rpartition("/")[0]
    return tuple(sorted(active)) if active else None


def scene_at_schedule(scene, schedule_id, tasks, origin, local_zone, basis, seconds):
    if not scene.links or schedule_id is None:
        return seconds if seconds <= scene.duration_s else None
    positions = []
    for link in scene.links:
        if link.schedule_id != schedule_id:
            continue
        task = tasks.get(link.task_id)
        if not task or not task.get("active", True):
            continue
        first, last = (timeliner.instant(task.get(f"{basis}_{edge}"), local_zone) for edge in ("start", "end"))
        if first is None or last is None:
            continue
        start = (first - origin).total_seconds() + link.offset_s
        clip_end = link.clip_end_s if link.clip_end_s is not None else scene.duration_s
        if start <= seconds < min((last - origin).total_seconds(), start + clip_end - link.clip_start_s):
            positions.append(link.clip_start_s + seconds - start)
    if len(positions) > 1:
        raise StateError("Multiple schedule links control the same scene at this sample.")
    return positions[0] if positions else None


def clash(state, project, request, result_id, limit, cursor, run_async):
    if result_id:
        store.result(project, result_id, {CLASHES})
        return eng.STORE.page(result_id, CLASHES, limit, cursor, {}, lambda row: True)
    if request is None or cursor:
        return eng.invalid("Supply the simulation and scopes, or continue with a result ID.")

    def work(check):
        (metadata_a, rows_a), (metadata_b, rows_b) = capture_operands(state, request, check)
        scene = scene_record(project, request.scene)[1] if request.scene else None
        if scene and scene.target_id and (scene.target_id, scene.document_fingerprint, scene.model_revision) != tuple(
            metadata_a[key] for key in ("target_id", "document_fingerprint", "model_revision")
        ):
            raise StateError("The animation targets belong to another model revision. Rebind the scene before analysis.")
        origin = None
        intervals = (None, None)
        tasks = {}
        transitions = list(events(scene)) if scene and not request.schedule_id else []
        first = request.times.start_s
        last = request.times.end_s if request.times.end_s is not None else scene.duration_s if scene else first
        local_zone = None
        if request.schedule_id:
            schedule, rows = timeliner.load_schedule(project, request.schedule_id)
            if not measure.same_revision(metadata_a, schedule):
                raise StateError("The schedule attachments must be captured against the analysis model revision.")
            local_zone = timeliner.zone(request.time_zone or schedule.get("time_zone"))
            origin, stop = (timeliner.instant(value, local_zone) for value in (request.schedule_start, request.schedule_end))
            if origin is None or stop is None:
                raise StateError("Supply the start and end of the schedule clash window.")
            first, last = 0, (stop - origin).total_seconds()
            tasks = {row["id"]: row for row in rows}
            intervals = tuple(scheduled_intervals(rows, ids, origin, local_zone, request.basis)
                              for ids in (request.first_task_ids, request.second_task_ids))
            transitions = [instant for side in intervals if side is not None for values in side.values()
                           for begin, end, _ in values for instant in (begin, end)]
            if scene:
                for link in scene.links:
                    task = tasks.get(link.task_id) if link.schedule_id == request.schedule_id else None
                    if task:
                        begin = timeliner.instant(task.get(f"{request.basis}_start"), local_zone)
                        end = timeliner.instant(task.get(f"{request.basis}_end"), local_zone)
                        if begin is not None and end is not None:
                            offset = (begin - origin).total_seconds() + link.offset_s
                            transitions.extend([offset, (end - origin).total_seconds()])
                            transitions.extend(offset + point - link.clip_start_s for point in events(scene)
                                               if link.clip_start_s <= point <= (link.clip_end_s or scene.duration_s))
        if not scene and not request.schedule_id:
            raise StateError("Select a managed animation or a bound schedule.")
        if not request.schedule_id and last > scene.duration_s:
            raise StateError("The requested window exceeds the scene duration.")
        if last > first and request.times.step_s is None:
            raise StateError("Set an explicit positive sampling step for a time range.")
        samples = sample_times(first, last, request.times.step_s, transitions)
        pair_limit = len(rows_a) * len(rows_b) * len(samples)
        if pair_limit > 2_000_000:
            raise StateError("The requested number of pair samples exceeds the analysis budget. Narrow the scopes or time range.")
        meshes = {}
        if request.method == "tessellated_distance":
            meshes = {row["path_id"]: registered_geometry(row)[0] for row in (*rows_a, *rows_b)}
        uncovered = 0
        candidates = 0
        primitive_budget = 2_000_000
        groups = []
        latest = {}
        for number, seconds in enumerate(samples):
            check("Evaluating sampled clashes")
            position = scene_at_schedule(scene, request.schedule_id, tasks, origin, local_zone, request.basis, seconds) if scene else None
            tracks = object_tracks(frame_at(scene, position)) if position is not None else {}
            for index, (a, b) in enumerate(product(rows_a, rows_b)):
                if index % 512 == 0:
                    check("Screening spatial pairs")
                path_a, path_b = a["path_id"], b["path_id"]
                if path_a == path_b or path_a.startswith(path_b + "/") or path_b.startswith(path_a + "/"):
                    continue
                activities = tuple(activity_at(path, side, seconds) for path, side in zip((path_a, path_b), intervals))
                if None in activities:
                    continue
                move_a, move_b = motion_at(path_a, tracks), motion_at(path_b, tracks)
                box_a, box_b = bound_after(measure.bounds(a), move_a), bound_after(measure.bounds(b), move_b)
                if box_a is None or box_b is None:
                    uncovered += 1
                    continue
                lower = box_distance(box_a, box_b)
                if lower > request.tolerance_m:
                    continue
                method, distance, witnesses = "transformed_bounds", None, (None, None)
                if meshes:
                    raw_a, raw_b = meshes.get(path_a), meshes.get(path_b)
                    if raw_a and raw_b and len(raw_a) * len(raw_b) <= primitive_budget:
                        primitive_budget -= len(raw_a) * len(raw_b)
                        moved_a = [tuple(transform(point, move_a) for point in primitive) for primitive in raw_a]
                        moved_b = [tuple(transform(point, move_b) for point in primitive) for primitive in raw_b]
                        distance, *witnesses = mesh_distance(moved_a, moved_b, check)
                        if distance > request.tolerance_m:
                            continue
                        method = "loaded_tessellation_distance"
                    else:
                        uncovered += 1
                candidates += 1
                key = (path_a, path_b, activities, method)
                row = latest.get(key)
                timestamp = (origin + timedelta(seconds=seconds)).isoformat() if origin else None
                if row is None or row["last_sample_index"] != number - 1:
                    row = {"first_path_id": path_a, "second_path_id": path_b, "activity_ids": activities,
                           "first_time_s": seconds, "first_date": timestamp, "method": method, "samples": 0,
                           "minimum_distance_m": distance, "minimum_bounds_gap_m": lower,
                           "witness_a_m": witnesses[0], "witness_b_m": witnesses[1]}
                    latest[key] = row
                    groups.append(row)
                if distance is not None and distance < row["minimum_distance_m"]:
                    row.update(minimum_distance_m=distance, witness_a_m=witnesses[0], witness_b_m=witnesses[1])
                row.update(last_time_s=seconds, last_date=timestamp, last_sample_index=number,
                           minimum_bounds_gap_m=min(lower, row["minimum_bounds_gap_m"]), samples=row["samples"] + 1)
        for row in groups:
            del row["last_sample_index"]
        partial = uncovered or any(not meta.get("exhaustive", False) or meta.get("unmapped_count")
                                   for meta in (metadata_a, metadata_b))
        manifest = store.create_result(project, CLASHES, {
            "first_capture": metadata_a, "second_capture": metadata_b, "request": request.model_dump(mode="json"),
            "sample_count": len(samples), "sample_step_s": request.times.step_s, "candidate_count": candidates,
            "unavailable_pair_samples": uncovered, "sampling_is_continuous": False, "penetration_status": "unavailable",
            "coverage_note": "Between-sample conflicts can be missed. Loaded tessellation describes surface distance.",
        }, groups, status="partial" if partial else "approximate")
        return eng.STORE.page(manifest["result_id"], CLASHES, limit, None, {}, lambda row: True)

    return eng.JOBS.submit("simulation_clash", work) if run_async else work(lambda note: None)


class PlaybackRequest(Contract):
    scene: store.Ref | None = None
    schedule_id: eng.ResultId | None = None
    start_s: Seconds = 0
    end_s: Seconds | None = None
    step_s: Positive = 1
    speed: Positive = 1
    loop: bool = False
    time_zone: Name | None = None
    schedule_start: Name | None = None
    basis: Literal["planned", "actual", "comparison"] = "planned"


class Playback:
    def __init__(self, request, scene, end, schedule=None):
        self.request = request
        self.scene = scene
        self.end = end
        self.schedule = schedule
        self.position = request.start_s
        self.clock = monotonic()
        self.state = "paused"

    def advance(self):
        now = monotonic()
        if self.state == "playing":
            self.position += (now - self.clock) * self.request.speed
            if self.position >= self.end:
                if self.request.loop and self.request.start_s < self.end:
                    self.position = self.request.start_s + (self.position - self.request.start_s) % (self.end - self.request.start_s)
                else:
                    self.position, self.state = self.end, "completed"
        self.clock = now

    def frame(self):
        if self.scene:
            return frame_at(self.scene, self.position)
        tasks, origin, zone = self.schedule
        instant = origin + timedelta(seconds=self.position)
        modes = ("planned", "actual") if self.request.basis == "comparison" else (self.request.basis,)
        counts = {mode: defaultdict(int) for mode in modes}
        for row in tasks:
            for mode in modes:
                result = timeliner.basis_state(row, mode, zone, instant, instant)
                counts[mode][result["state"]] += 1
        return {"date": instant.isoformat(), "task_counts": {mode: dict(values) for mode, values in counts.items()}}


_playbacks = {}
_playback_lock = RLock()


def control(project, operation, playback_id, request, position):
    if operation == "prepare":
        if request is None or bool(request.scene) == bool(request.schedule_id):
            return eng.invalid("Prepare exactly one scene or schedule.")
        scene, schedule = None, None
        if request.scene:
            _, scene = scene_record(project, request.scene)
            end = scene.duration_s if request.end_s is None else request.end_s
            if end > scene.duration_s:
                raise StateError("Playback cannot extend beyond the managed scene.")
        else:
            metadata, rows = timeliner.load_schedule(project, request.schedule_id)
            zone = timeliner.zone(request.time_zone or metadata.get("time_zone"))
            origin = timeliner.instant(request.schedule_start, zone)
            end = request.end_s
            if origin is None or end is None:
                raise StateError("Schedule playback requires a date origin and range duration.")
            schedule = rows, origin, zone
        if end <= request.start_s:
            raise StateError("Playback requires a positive range.")
        playback = Playback(request, scene, end, schedule)
        playback_id = uuid4().hex
        with _playback_lock:
            for key, prior in list(_playbacks.items()):
                if monotonic() - prior.clock > 900:
                    del _playbacks[key]
            if len(_playbacks) >= 32:
                raise StateError("Stop an existing playback before preparing another.")
            _playbacks[(project, playback_id)] = playback
    with _playback_lock:
        playback = _playbacks.get((project, playback_id))
        if playback is None:
            raise StateError("The playback ID is unavailable.")
        playback.advance()
        if operation == "stop":
            del _playbacks[(project, playback_id)]
            return {"playback_id": playback_id, "status": "stopped", "restoration": "working_document_untouched"}
        if operation == "reset":
            playback.position, playback.state = playback.request.start_s, "paused"
        if operation == "pause":
            playback.state = "paused"
        if operation in {"play", "resume"}:
            if playback.position >= playback.end:
                playback.position = playback.request.start_s
            playback.state = "playing"
        if operation in {"seek", "step_forward", "step_backward"}:
            if operation == "seek" and position is None:
                raise StateError("Supply the timestamp to seek to.")
            direction = -1 if operation == "step_backward" else 1
            wanted = position if operation == "seek" else playback.position + direction * playback.request.step_s
            playback.position = min(playback.end, max(playback.request.start_s, wanted))
            playback.state = "paused"
        return {"playback_id": playback_id, "status": playback.state, "time_s": playback.position,
                "mode": "managed_evaluation", "working_document_touched": False, "frame": playback.frame()}
