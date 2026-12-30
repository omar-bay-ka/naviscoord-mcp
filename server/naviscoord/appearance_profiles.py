"""Local, versioned appearance rule profiles."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import Field, model_validator

from .bundle import _file_lock
from .paths import ResolvedOutput, policy
from .section_tools import Contract, Name
from .visual_tools import AppearanceRule

Rules = Annotated[list[AppearanceRule], Field(min_length=1, max_length=64)]
ProfileId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Revision = Annotated[int, Field(ge=1)]
Schema = Literal["naviscoord.appearance-profile/1"]
MAX_PROFILE_BYTES = 2 * 1024 * 1024


class Profile(Contract):
    schema_version: Schema = "naviscoord.appearance-profile/1"
    profile_id: ProfileId
    revision: Revision
    name: Name
    rules: Rules

    @model_validator(mode="after")
    def require_dynamic_rules(self) -> Profile:
        ids = set()
        for rule in self.rules:
            if rule.id in ids:
                raise ValueError("Rule IDs must be unique.")
            ids.add(rule.id)
            for target in [rule.target, *(rule.exclude_targets or [])]:
                portable = target.kind in {"model", "visible", "query", "set"}
                if target.kind == "set":
                    portable = "guid" not in target.reference.model_dump()
                if target.kind == "query" and target.scope is not None:
                    scope = target.scope.model_dump(exclude_none=True)
                    portable = scope["kind"] in {"all_models", "sources", "saved_sets"} and not scope.get("model_indices")
                    portable = portable and all("guid" not in entry for entry in scope.get("sets", []))
                if not portable:
                    raise ValueError("Profiles require portable query, named set or federation scopes.")
        return self


class Create(Contract):
    kind: Literal["create"]
    name: Name
    rules: Rules


class Update(Contract):
    kind: Literal["update"]
    profile_id: ProfileId
    expected_revision: Revision
    name: Name | None = None
    rules: Rules | None = None


class Duplicate(Contract):
    kind: Literal["duplicate"]
    profile_id: ProfileId
    name: Name


class Delete(Contract):
    kind: Literal["delete"]
    profile_id: ProfileId
    expected_revision: Revision


class Import(Contract):
    kind: Literal["import"]
    path: Name
    name: Name | None = None


class Export(Contract):
    kind: Literal["export"]
    profile_id: ProfileId
    path: Name
    overwrite: bool = False


Request = Annotated[Create | Update | Duplicate | Delete | Import | Export, Field(discriminator="kind")]


class Store:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root
        self.plans: OrderedDict[str, tuple[float, Request, str, str]] = OrderedDict()
        self.lock = threading.RLock()

    def directory(self) -> Path:
        local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
        return self.root or local / "NavisCoord" / "appearance-profiles"

    def read(self, profile_id: str) -> Profile:
        if len(profile_id) != 32 or any(char not in "0123456789abcdef" for char in profile_id):
            raise ValueError("Use the profile ID returned by the profile catalog.")
        path = self.directory() / (profile_id + ".json")
        profile = Profile.model_validate_json(_bounded_read(path))
        if profile.profile_id != profile_id:
            raise ValueError("The stored profile ID differs from its file name.")
        return profile

    def catalog(self, profile_id: str | None, offset: int, limit: int) -> dict[str, Any]:
        if profile_id is not None:
            return {"profile": _dump(self.read(profile_id))}
        paths = sorted(self.directory().glob("*.json"))
        page = paths[offset:offset + limit]
        return {
            "profiles": [_dump(self.read(path.stem), detail=False) for path in page],
            "next_offset": offset + limit if offset + limit < len(paths) else None,
        }

    def manage(self, request: Request | None, dry_run: bool, plan_id: str | None) -> dict[str, Any]:
        if os.environ.get("NAVISCOORD_READ_ONLY", "").lower() in {"1", "true", "yes"}:
            return {"error": "read_only", "detail": "Read-only mode refuses appearance profile changes."}
        with self.lock:
            if dry_run:
                if request is None or plan_id is not None:
                    return {"error": "invalid_arguments", "detail": "Preview a profile request before applying."}
                new_id = uuid4().hex
                candidate, output, witness = self.prepare(request, new_id)
                plan_id = uuid4().hex
                self.plans[plan_id] = (time.monotonic() + 600, request, new_id, witness)
                if len(self.plans) > 32:
                    self.plans.popitem(last=False)
                return {"status": "planned", "plan_id": plan_id, "operation": request.kind,
                        "profile": _dump(candidate, detail=False), "path": str(output.path) if output else None}
            if request is not None or plan_id is None:
                return {"error": "invalid_arguments", "detail": "Apply using only the profile plan ID."}
            plan = self.plans.get(plan_id)
            if plan is None or plan[0] <= time.monotonic():
                return {"error": "plan_stale", "detail": "The appearance profile preview expired."}
            _, spec, new_id, expected = plan
            folder = self.directory()
            folder.mkdir(parents=True, exist_ok=True)
            with _file_lock(folder / ".profiles.lock"):
                candidate, output, witness = self.prepare(spec, new_id)
                if witness != expected:
                    return {"error": "plan_stale", "detail": "The profile or destination changed after preview."}
                destination = folder / (candidate.profile_id + ".json")
                if spec.kind == "delete":
                    destination.unlink()
                elif output is not None:
                    output.path.parent.mkdir(parents=True, exist_ok=True)
                    output.write_text(candidate.model_dump_json(indent=2))
                else:
                    text = candidate.model_dump_json(indent=2)
                    if len(text.encode("utf-8")) > MAX_PROFILE_BYTES:
                        raise ValueError("The serialized profile exceeds the 2 MiB limit.")
                    ResolvedOutput(destination, folder, destination.exists(), spec.kind == "update").write_text(text)
                del self.plans[plan_id]
                return {"status": "completed", "operation": spec.kind, "profile": _dump(candidate, detail=False),
                        "path": str(output.path) if output else None}

    def prepare(self, request: Request, new_id: str) -> tuple[Profile, ResolvedOutput | None, str]:
        source = self.read(request.profile_id) if hasattr(request, "profile_id") else None
        output = None
        if request.kind == "create":
            profile = Profile(profile_id=new_id, revision=1, name=request.name, rules=request.rules)
        elif request.kind == "import":
            path = policy().resolve_file(request.path, overwrite=True, create_parents=False).path
            source = Profile.model_validate_json(_bounded_read(path))
            profile = Profile(profile_id=new_id, revision=1, name=request.name or source.name, rules=source.rules)
        elif request.kind == "duplicate":
            profile = Profile(profile_id=new_id, revision=1, name=request.name, rules=source.rules)
        elif request.kind in {"update", "delete"}:
            if request.expected_revision != source.revision:
                raise ValueError("The appearance profile revision changed.")
            profile = source if request.kind == "delete" else Profile(
                profile_id=source.profile_id, revision=source.revision + 1,
                name=request.name or source.name, rules=request.rules or source.rules,
            )
        else:
            profile = source
            output = policy().resolve_file(request.path, overwrite=request.overwrite, create_parents=False)
        stamp = None
        if output and output.existed:
            stat = output.path.stat()
            stamp = (stat.st_size, stat.st_mtime_ns)
        values = (source.model_dump_json() if source else None, profile.model_dump_json(),
                  str(output.path) if output else None, stamp)
        return profile, output, hashlib.sha256(json.dumps(values).encode("utf-8")).hexdigest()


def _bounded_read(path: Path) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(MAX_PROFILE_BYTES + 1)
    if len(data) > MAX_PROFILE_BYTES:
        raise ValueError("The appearance profile exceeds the 2 MiB limit.")
    return data


def _dump(profile: Profile, detail: bool = True) -> dict[str, Any]:
    return profile.model_dump(mode="json", exclude_none=True, exclude=None if detail else {"rules"})


STORE = Store()
