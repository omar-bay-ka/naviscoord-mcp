from types import SimpleNamespace
from uuid import uuid4
import json

import pytest

from naviscoord import external_projects as external, external_writes as writes
from naviscoord import engineering_results as engineering
from naviscoord import project_exchange as exchange
from naviscoord import project_management as project
from naviscoord import project_transforms as transforms
from naviscoord import quality_store as store
from naviscoord.state import StateError


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(engineering, "STORE", engineering.ResultStore(tmp_path / "engineering.db"))
    monkeypatch.setenv("NAVISCOORD_OUTPUT_ROOTS", str(tmp_path))
    monkeypatch.delenv("NAVISCOORD_READ_ONLY", raising=False)
    return tmp_path


def test_manifest_import_versions_and_distinguishes_live_source_and_disk_evidence(workspace):
    manifest = project.Manifest(sources=[project.Source(source_id="HVAC", path="C:/models/a.nwc", sha256="a"*64,
                                                       revision="P10", units="Feet", discipline="mechanical")])
    request = project.ManifestRequest(manifest_id="tower", manifest=manifest)
    plan = project.manifest_tool(None, "P", "preview_import", request, None, None)
    assert not store.REGISTRY.current("P", "federation_manifest")
    saved = project.manifest_tool(None, "P", "apply_import", None, None, plan["plan_id"])
    assert saved["records"][0]["version"] == 1
    model = {"model_guid": "id", "loaded_path": "c:\\models\\a.nwc", "units": "Meters",
             "loaded_file": {"availability": "available", "sha256": "b"*64}}
    actual = project.manifest_findings(manifest, {"source_models": [model], "inventory_complete": True})
    assert {row["code"] for row in actual} == {
        "source_hash_mismatch", "loaded_revision_unverified", "units_mismatch", "discipline_content_unverified"
    }
    assert project.file_evidence(str(workspace / "missing.nwc")) == {"availability": "missing"}


def test_manifest_never_resolves_ambiguous_source_occurrences():
    manifest = project.Manifest(sources=[project.Source(source_id="a", source_guid="lineage")])
    rows = [{"source_guid": "lineage", "model_guid": marker} for marker in ("instance-a", "instance-b")]
    findings = project.manifest_findings(manifest, {"source_models": rows, "inventory_complete": True})
    assert findings[0]["code"] == "ambiguous_model"
    assert findings[0]["evidence"] == ["instance-a", "instance-b"]


def test_observed_navisworks_row_vector_convention_and_units():
    doc = {"project_management": {"verified_source_frame": True}, "metre_scale": 0.01, "source_models": [
        {"model_guid": "source", "unit_to_metre": .3048,
         "native_transform": [[0, 2, 0, 2000], [-2, 0, 0, 0], [0, 0, 2, 0]]}]}
    matrix, _, basis = transforms.resolve_frame(transforms.Frame(kind="source_model", model_guid="source"), doc)
    assert basis == "navisworks_source_transform"
    assert transforms.forward(matrix, (100, 200, 0), True) == pytest.approx((-101.92, 60.96, 0))
    assert transforms.forward(transforms.inverse(matrix), (-101.92, 60.96, 0), True) == pytest.approx((100, 200, 0))


def test_alignment_fits_rotation_scale_translation_and_reports_residuals():
    frame = transforms.Frame(kind="federation_world")
    points = ((0, 0, 0), (1, 0, 0), (0, 2, 0), (0, 0, 3))
    controls = [transforms.Control(id=str(i), moving=point, trusted=(7 - 2*point[1], -4 + 2*point[0], 9 + 2*point[2]))
                for i, point in enumerate(points)]
    req = transforms.Alignment(moving_frame=frame, trusted_frame=frame, controls=controls,
                               mode="similarity", allow_scale=True, tolerance_m=1e-7)
    result = transforms.assess(None, "propose", req, None)
    assert result["within_tolerance"]
    assert result["rms_error_m"] < 1e-10
    assert transforms.forward(result["candidate_world_to_world_m"], (3, 4, 5), True) == pytest.approx((-1, 2, 19))
    with pytest.raises(StateError, match="explicit scale"):
        transforms.assess(None, "propose", req.model_copy(update={"allow_scale": False}), None)
    with pytest.raises(StateError, match="non-collinear"):
        transforms.proper_rotation([(1., 0., 0.), (2., 0., 0.), (3., 0., 0.)], [(1., 0., 0.)] * 3)


def test_registered_frame_point_vector_direction_have_distinct_semantics():
    frame = transforms.Frame(kind="registered", frame_id="survey", provenance="issued control schedule",
                             unit_to_metre=1., affine_to_world_metres=((2, 0, 0, 5), (0, 2, 0, 3), (0, 0, 2, 9)))
    destination = transforms.Frame(kind="federation_world")
    rows = transforms.convert(None, frame, destination,
                              [transforms.Conversion(kind=kind, value=(1, 0, 0))
                               for kind in ("point", "vector", "direction")])["rows"]
    assert [row["value"] for row in rows] == [(7, 3, 9), (2, 0, 0), (1, 0, 0)]


def test_handoff_reconciliation_preserves_external_only_result(workspace):
    result = store.create_result("P", "validation", {"submission_revision": "P01"}, [{"finding_id": "A", "value": 2}])
    handoff = exchange.handoff(str(workspace), exchange.HandoffRequest(project_id="P", submission_revision="P01",
        items=[exchange.HandoffItem(action="Review", evidence_result=result["result_id"], evidence_row="A")]))
    document = json.loads((workspace / f'coordination_handoff_{handoff["handoff_id"][:12]}.json').read_text())
    request = exchange.Return(original_handoff_path=handoff["path"], handoff_id=handoff["handoff_id"],
                              work_items=[exchange.ReturnedItem(work_item_id=document["work_items"][0]["work_item_id"],
                                                                status="completed")])
    plan = exchange.reconcile("P", "preview", request, None)
    receipt = exchange.reconcile("P", "apply", None, plan["plan_id"])
    assert receipt["records"][0]["verification"] == "external_reported"
    assert exchange.reconcile("P", "preview", request, None)["unchanged"]


def test_dataset_preserves_issue_to_element_joins(workspace):
    view = {"target_id": "T", "document_fingerprint": "0123456789abcdef", "model_revision": "epoch:10"}
    row = {"submission_revision": "P01", "status": "open", "evidence": [{"kind": "model_item", "path_ids": ["0/1"], "view": view}]}
    plan = store.REGISTRY.preview("P", "issue", [store.change("I1", 0, row, "fixture")])
    store.REGISTRY.apply("P", "issue", plan["plan_id"])
    destination = workspace / "export.json"
    exchange.dataset("P", exchange.Dataset(submission_revision="P01"), str(destination), "json", False)
    exported = json.loads(destination.read_text())
    assert exported["Issues"][0]["issue_id"] == exported["IssueElements"][0]["issue_id"]
    assert exported["IssueElements"][0]["model_revision"] == view["model_revision"]
    assert exported["IssueElements"][0]["data"]["target_id"] == "T"


def test_external_download_uses_exact_version_and_sends_no_bearer_to_storage(workspace, monkeypatch):
    from hashlib import sha1
    from io import BytesIO
    model = b"native test model"
    conn = external.Connection(id="C", provider="forma", token_env="NAVISCOORD_TOKEN_C",
                               staging_root=str(workspace), projects={"b.P": external.ProjectAccess(
                                   hub_id="H", folder_ids=["F"])})
    monkeypatch.setattr(external, "configured", lambda: {"C": conn})

    def get(_, path, params=None):
        if path.endswith("/items/I"):
            return {"data": {"id": "I", "relationships": {"parent": {"data": {"id": "F"}}}}}
        if path.endswith("/versions/V"):
            return {"data": {"id": "V", "attributes": {"name": "file.nwc"}, "relationships": {
                "item": {"data": {"id": "I"}}, "storage": {"data": {"id": "urn:adsk.objects:os.object:B/O.nwc"}}}}}
        assert path == "oss/v2/buckets/B/objects/O.nwc/signeds3download"
        return {"status": "complete", "url": "https://cdn.us.oss.api.autodesk.com/model?sig=test",
                "size": len(model), "sha1": sha1(model, usedforsecurity=False).hexdigest()}

    def response(url, **headers):
        assert url.endswith("?sig=test")
        assert headers == {}
        return BytesIO(model)

    monkeypatch.setattr(external, "get", get)
    monkeypatch.setattr(external, "response", response)
    output = workspace / "local.nwc"
    receipt = external.download(external.Download(connection_id="C", project_id="b.P", item_id="I",
                                                  version_id="V", destination=str(output)))
    assert output.read_bytes() == model
    assert receipt["provider_digest_verified"]
    assert "sig" not in str(receipt)
    assert len(store.REGISTRY.current("C", "cloud_download")) == 1


def test_remote_write_receipt_reserves_uncertain_changes_and_replays_success(workspace):
    def failed():
        raise StateError("Response was interrupted")

    first = writes.once(["C", "P", "issue-x"], uuid4().hex, {}, failed)
    second = writes.once(["C", "P", "issue-x"], uuid4().hex, {},
                         lambda: pytest.fail("An uncertain issue must not be recreated"))
    assert first["receipt_id"] == second["receipt_id"]
    assert first["status"] == second["status"] == "reconciliation_required"
    good = writes.once(["C", "P", "issue-y"], uuid4().hex, {}, lambda: {"remote_id": "Y"})
    replay = writes.once(["C", "P", "issue-y"], uuid4().hex, {},
                         lambda: pytest.fail("A verified issue must not be recreated"))
    assert replay == {**good, "replayed": True}


def test_forma_issue_creation_checks_project_metadata_and_reconciles_duplicate(workspace, monkeypatch):
    conn = external.Connection(id="C", provider="forma", token_env="NAVISCOORD_TOKEN_C",
                               projects={"b.P": external.ProjectAccess(hub_id="H")}, write_operations=["forma_create_issues"])
    monkeypatch.setattr(external, "configured", lambda: {"C": conn})
    plan = store.REGISTRY.preview("L", "issue", [
        store.change("A", 0, {"title": "Unverified duct clearance", "description": "Review evidence.",
                              "submission_revision": "P01"}, "fixture")
    ])
    store.REGISTRY.apply("L", "issue", plan["plan_id"])
    remote = {}
    posted = []

    def get(_, path, params=None):
        if path.endswith("/users/me"):
            return {"issues": {"new": {"permittedStatuses": ["draft"],
                "permittedAttributes": ["title", "description", "status", "published", "issueSubtypeId"]}}}
        if path.endswith("/issue-types"):
            return {"results": [{"id": "type", "subtypes": [{"id": "sub", "isActive": True}]}]}
        if path.endswith("/issues/remote-id"):
            return remote
        assert path.endswith("/issues")
        return {"results": [remote] if remote else [], "pagination": {"totalResults": len(posted)}}

    def post(_, route, *, payload):
        assert route.endswith("/issues")
        posted.append(payload)
        remote.update(id="remote-id", **payload)
        return remote

    monkeypatch.setattr(external, "get", get)
    monkeypatch.setattr(external, "request_json", post)
    request = external.IssueProposal(local_project="L", remote=external.IssueQuery(connection_id="C", project_id="b.P"),
                                     operation="create", issues=[store.Ref(id="A", version=1)], issue_subtype_id="sub")
    proposal = writes.issue_preview(request)
    assert proposal["write_support"] == "configured_approval_required"
    saved = {"request": request.model_dump(mode="json"), "proposal": proposal, "plan_id": uuid4().hex}
    first = writes.create_issues(saved, {"operator": "fixture-operator"})
    assert first[0]["remote_id"] == "remote-id"
    assert not posted[0]["published"]
    assert writes.create_issues(saved, {})[0]["status"] == "existing_correlation"
    assert len(posted) == 1


def test_bcf_pull_updates_observations_without_changing_local_review_status(workspace, monkeypatch):
    conn = external.Connection(id="B", provider="bcf", token_env="NAVISCOORD_TOKEN_B",
                               bcf_base="https://bcf.example.test", bcf_project_ids=["remote"])
    monkeypatch.setattr(external, "configured", lambda: {"B": conn})
    topic = {"guid": str(uuid4()), "topic_status": "closed", "title": "Review issue"}
    monkeypatch.setattr(external, "get", lambda _, path: [] if path.endswith(("/comments", "/viewpoints")) else topic)
    request = external.BcfPull(connection_id="B", remote_project_id="remote", topic_guid=topic["guid"],
                               submission_revision="P01")
    proposal = external.bcf_pull("P", request)
    outcome = external.apply_bcf_pull({"request": request.model_dump(), "project": "P", "proposal": proposal}, {})
    issue = outcome["records"][0]
    assert issue["status"] == "open"
    assert issue["external_status"] == "closed"
    topic["topic_status"] = "reopened"
    latest = external.bcf_pull("P", request)
    applied = external.apply_bcf_pull({"request": request.model_dump(), "project": "P", "proposal": latest}, {})
    assert applied["records"][0]["external_status"] == "reopened"
    assert applied["records"][0]["status"] == "open"


def test_native_apply_rejects_read_only_before_looking_up_a_live_target(monkeypatch):
    monkeypatch.setenv("NAVISCOORD_READ_ONLY", "true")
    scope = project.Scope(target_id="fixture", expected_document_fingerprint="", expected_model_revision="revision")
    bridge = SimpleNamespace(resolve_target=lambda _: SimpleNamespace(target_id="fixture"))
    with pytest.raises(StateError, match="Read-only"):
        project.native(SimpleNamespace(bridge=bridge), "P", scope, "apply",
                       apply=project.Apply(plan_id=uuid4().hex, idempotency_key="apply-fixture"))
