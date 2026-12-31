"""Exercise Phase 5 against the disposable spatial_sets fixture."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from naviscoord import mcp_server as tools, project_management as project, project_transforms as transforms
from naviscoord.sessions import discover


def scope(document):
    return project.Scope(target_id=document["target_id"], expected_document_fingerprint=document["fingerprint"],
                         expected_model_revision=document["model_revision"])


def finish(submission):
    assert submission.get("job_id"), submission
    deadline = monotonic() + 60
    while monotonic() < deadline:
        status = tools.navis_job_status(submission["job_id"])
        if status.get("state") in {"completed", "partial", "failed", "cancelled"}:
            return status.get("result", status)
        sleep(.25)
    raise TimeoutError("The fixture job did not reach a terminal state.")


def run(root, target):
    tools.navis_target(target.target_id)
    original = tools.navis_document_get_info(target.target_id)
    assert original["target_id"] == target.target_id and original["models"] == 3, original
    witness = next(row for row in original["source_models"] if row["name"] == "visibility-c.stl")
    point = tools.navis_transform_convert_coordinates(
        transforms.Frame(kind="source_model", model_guid=witness["model_guid"]),
        transforms.Frame(kind="federation_world"),
        [transforms.Conversion(kind="point", value=(100, 200, 0))], scope(original),
    )
    values = point["rows"][0]["value"]
    assert all(math.isclose(value, expected, abs_tol=1e-8) for value, expected in zip(values, (-101.92, 60.96, 0)))

    path = str(root / "Architecture.nwc")
    opened = project.Open(operation="open", path=path, replace_open=True)
    refused = tools.navis_document_manage("acceptance", scope(original), request=opened)
    assert refused.get("error") == "unsaved_changes", refused
    saved = tools.navis_save_as(str(root / "phase5-checkpoint.nwf"), original["fingerprint"])
    assert saved["status"] == "completed", saved
    clean = tools.navis_document_get_info(target.target_id)
    preview = tools.navis_document_manage("acceptance", scope(clean), request=opened)
    assert preview.get("status") == "preview", preview
    submitted = project.Apply(plan_id=preview["plan_id"], idempotency_key=uuid4().hex)
    receipt = finish(tools.navis_document_manage("acceptance", scope(clean), "apply", apply=submitted))
    assert receipt["status"] == "completed", receipt
    current = tools.navis_document_get_info(target.target_id)
    assert current["format"] == ".nwc" and current["models"] == 1, current
    assert current["model_revision"] != clean["model_revision"]
    replay = finish(tools.navis_document_manage("acceptance", scope(clean), "apply", apply=submitted))
    assert replay.get("idempotent_replay") and replay["operation_id"] == receipt["operation_id"], replay

    create = project.Create(operation="create", path=str(root / "phase5-federation.nwf"), files=[path], replace_open=True)
    plan = tools.navis_document_manage("acceptance", scope(current), request=create)
    receipt = finish(tools.navis_document_manage("acceptance", scope(current), "apply",
                     apply=project.Apply(plan_id=plan["plan_id"], idempotency_key=uuid4().hex)))
    assert receipt["status"] == "completed", receipt
    before = tools.navis_document_get_info(target.target_id)
    append = project.Append(operation="append", files=[str(root / "MEP.nwc"), str(root / "Structure.nwc")])
    plan = tools.navis_federation_manage("acceptance", scope(before), "preview", request=append)
    receipt = finish(tools.navis_federation_manage("acceptance", scope(before), "apply",
                     apply=project.Apply(plan_id=plan["plan_id"], idempotency_key=uuid4().hex)))
    assert receipt["status"] == "completed" and receipt["verified"] == 2, receipt
    after = tools.navis_document_get_info(target.target_id)
    assert after["format"] == ".nwf" and after["models"] == 3, after
    assert after["analysis_revision"] != before["analysis_revision"]
    duplicate = tools.navis_federation_manage("acceptance", scope(after), "preview", request=append)
    assert duplicate.get("error") == "duplicate_source", duplicate

    publish = project.Publish(path=str(root / "phase5-publish.nwd"), title="Phase 5 fixture")
    plan = tools.navis_document_publish("acceptance", scope(after), request=publish)
    assert plan.get("approval_id"), plan
    refusal = finish(tools.navis_document_publish("acceptance", scope(after), "apply",
                     apply=project.Apply(plan_id=plan["plan_id"], idempotency_key=uuid4().hex)))
    assert refusal.get("error") == "approval_required", refusal
    assert not Path(publish.path).exists()

    closed = tools.navis_close_document("save", after["fingerprint"], dry_run=False)
    assert closed["status"] == "completed", closed
    empty = tools.navis_document_get_info(target.target_id)
    assert not empty["open"] and empty["fingerprint"] == "", empty
    plan = tools.navis_document_manage("acceptance", scope(empty),
        request=project.Open(operation="open", path=str(root / "phase5-federation.nwf")))
    reopened = finish(tools.navis_document_manage("acceptance", scope(empty), "apply",
        apply=project.Apply(plan_id=plan["plan_id"], idempotency_key=uuid4().hex)))
    assert reopened["status"] == "completed", reopened
    final = tools.navis_document_get_info(target.target_id)
    assert final["models"] == 3 and final["model_revision"] != after["model_revision"], (reopened, final)
    print("Verified source-frame coordinates, safety refusals, open, create, append, replay, invalidation, and NWF reopen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_dir", type=Path)
    parser.add_argument("--keep-open", action="store_true")
    args = parser.parse_args()
    root = args.fixture_dir.resolve()
    lines = (root / "visibility-bridge.txt").read_text().splitlines()
    pid = int(lines[0])
    target = next(session for session in discover() if session.pid == pid)
    original = tools.navis_document_get_info(target.target_id)
    assert {row.get("loaded_path", "") for row in original.get("source_models", [])} == {
        str(root / f"visibility-{part}.stl") for part in ("a", "b", "c")
    }, "Refusing to mutate a target other than the disposable fixture."
    try:
        run(root, target)
    finally:
        if not args.keep_open:
            (root / f"visibility-stop-{pid}").touch()


if __name__ == "__main__":
    main()
