from __future__ import annotations

import json
from io import BytesIO
from zipfile import ZipFile

import pytest
from PIL import Image

from naviscoord import engineering_results as eng
from naviscoord import quality_bcf as bcf
from naviscoord import quality_reports as reports
from naviscoord import quality_review as review
from naviscoord import quality_store as store
from naviscoord import quality_validation as validation
from naviscoord import quality_visual as visual
from naviscoord.interrogation_tools import Column
from naviscoord.model_tools import PropertyBinding
from naviscoord.state import StateError


@pytest.fixture
def artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(eng, "STORE", eng.ResultStore(tmp_path / "evidence.sqlite3"))
    monkeypatch.setenv("NAVISCOORD_OUTPUT_ROOTS", str(tmp_path))
    monkeypatch.setattr(bcf, "default_export_root", lambda: tmp_path)
    monkeypatch.setattr(visual, "default_export_root", lambda: tmp_path)
    monkeypatch.delenv("NAVISCOORD_READ_ONLY", raising=False)
    return tmp_path


def commit(project, kind, changes, scope=None):
    plan = store.REGISTRY.preview(project, kind, changes, scope=scope)
    result = store.REGISTRY.apply(project, kind, plan["plan_id"], scope=scope)
    assert store.REGISTRY.apply(project, kind, plan["plan_id"], scope=scope)["replayed"]
    return result["records"]


def column(key):
    return Column(key=key, binding=PropertyBinding(category_name="Equipment", property_name=key))


def observation(value, status="available", **kwargs):
    return {"status": status, "raw_value": value, **kwargs}


def object_row(index, tag, status="available"):
    return {"path_id": f"0/{index}", "model_index": 0, "display_name": f"Equipment {index}",
            "identifier_status": "checked", "source_identifiers": [{"kind": "revit_unique_id", "value": str(index)}],
            "bounds": {"min": [0, 0, 0], "max": [1, 2, 3]},
            "properties": {"asset": observation(tag, status), "manufacturer": observation("=ABC"),
                           "category": observation("equipment"), "level": observation("L2")}}


def snapshot(revision, rows, columns, exhaustive=True, submission=None):
    return eng.STORE.create("model_snapshot", {
        "capture": {"target_id": "fixture", "document_fingerprint": "federation", "model_revision": revision,
                    "exhaustive": exhaustive, "unmapped_count": 0,
                    "source_models": [{"model_index": 0, "name": "MEP", "source_guid": "source-mechanical"}]},
        "scope": {"kind": "federation"},
        "bindings": [column.model_dump(mode="json") for column in columns], "revision_label": submission,
    }, rows)


def rules():
    return validation.Ruleset(name="Mechanical QA", columns=[column("asset"), column("category"), column("level")], rules=[
        validation.Rule(id="asset", name="Asset ID", method="property",
                        check=validation.Criterion(column="asset", op="populated")),
        validation.Rule(id="unique", name="Unique asset ID", method="unique",
                        check=validation.Criterion(column="asset", op="populated")),
        validation.Rule(id="dim", name="Maximum size", method="bounds",
                        check=validation.Criterion(column="z_m", op="range", maximum=2500, unit="mm")),
    ])


def validation_run(project, ruleset, rows, revision, *, submission="P01"):
    source = snapshot(revision, rows, ruleset.columns, submission=submission)
    request = validation.RunRequest(ruleset=store.Ref(id="model-qa", version=1), submission_revision=submission,
                                    snapshot_id=source["result_id"])
    preflight = validation.execute(None, project, request, True, False)
    assert preflight["status"] == "preflight"
    return validation.execute(None, project, request, False, False)


def test_validation_scope_units_paging_and_revision_comparison(artifacts):
    ruleset = rules()
    commit("A", "ruleset", validation.ruleset_changes("A", validation.RulesetChange(id="model-qa", ruleset=ruleset)))
    old = validation_run("A", ruleset, [object_row(1, "tag"), object_row(2, "tag"), object_row(3, None, "missing")], "r1")
    new = validation_run("A", ruleset, [object_row(1, "tag"), object_row(2, "changed"), object_row(3, None, "access_error"),
                                       object_row(4, "added"), object_row(5, None, "missing")], "r2", submission="P02")
    assert old["evidence"]["rules"]["unique"]["outcomes"]["fail"] == 3
    assert old["evidence"]["rules"]["dim"]["outcomes"]["fail"] == 3
    assert new["evidence"]["rules"]["asset"]["outcomes"]["indeterminate"] == 1
    filters = validation.FindingFilters(rule_id="asset")
    page = validation.query(None, "A", new["result_id"], filters, 2, None, False)
    assert page["total_count"] == 5 and len(page["rows"]) == 2
    second = validation.query(None, "A", new["result_id"], filters, 2, page["next_cursor"], False)
    assert not {row["finding_id"] for row in page["rows"]}.intersection(row["finding_id"] for row in second["rows"])
    with pytest.raises(StateError, match="outside"):
        validation.query(None, "B", new["result_id"], filters, 2, None, False)
    comparison = validation.compare("A", validation.Comparison(baseline=old["result_id"], current=new["result_id"]), False)
    assert comparison["evidence"]["counts"]["became_indeterminate"] == 4
    assert comparison["evidence"]["counts"]["persistent_failure"] >= 3
    assert comparison["evidence"]["counts"]["new_failure"] >= 1


def test_register_preview_conflict_project_scope_and_issue_deduplication(artifacts):
    plan = store.REGISTRY.preview("A", "requirement", [store.change("r", 0, {"status": "draft"}, "create")], scope="MEP")
    with pytest.raises(StateError, match="does not exist"):
        store.REGISTRY.apply("A", "requirement", plan["plan_id"], scope="ARC")
    commit("A", "requirement", [store.change("r", 0, {"status": "draft"}, "create")])
    with pytest.raises(StateError, match="changed since preview"):
        store.REGISTRY.apply("A", "requirement", plan["plan_id"], scope="MEP")
    ruleset = rules()
    commit("A", "ruleset", validation.ruleset_changes("A", validation.RulesetChange(id="model-qa", ruleset=ruleset)))
    run = validation_run("A", ruleset, [object_row(1, None, "missing")], "r")
    finding = next(row for row in eng.STORE.rows(run["result_id"]) if row["rule_id"] == "asset")
    request = review.IssueChange(publish_findings=[review.FindingRef(result_id=run["result_id"], finding_id=finding["finding_id"])])
    first = commit("A", "issue", review.issue_changes("A", request))[0]
    second = commit("A", "issue", review.issue_changes("A", request))[0]
    assert first == second and len(store.REGISTRY.current("A", "issue")) == 1
    issue_ref = store.Ref(id=first["id"], version=first["version"])
    edit = review.IssueChange(issue=issue_ref, patch=review.IssuePatch(comment="Verify on site.",
                                                                      proposed_resolution="Populate the asset identifier."))
    current = commit("A", "issue", review.issue_changes("A", edit))[0]
    assert current["comments"][0]["body"] == "Verify on site."
    assert current["status"] == "open"
    assert validation.get_finding("A", run["result_id"], finding["finding_id"])[1] == finding


def operator_decision(project, kind, key, version, purpose="approve"):
    return store.REGISTRY.record_decision(project, kind, key, version, {
        "decision": "approve", "purpose": purpose, "operator": "TEST\\engineer", "proposal_id": f"{key}-{version}",
        "channel": "navisworks_review_dialog", "decided_at": store.timestamp(),
    })


def test_requirements_traceability_retains_failure_with_approved_waiver(artifacts):
    source = store.SourceLocator(document="BEP", revision="3", locator="5.1")
    requirement = review.Requirement(id="REQ-17", title="Asset IDs", description="Mechanical assets require IDs.",
                                     source=source, criteria="Asset ID is populated.")
    commit("A", "requirement", review.requirement_changes("A", "BEP", review.RequirementChange(definition=requirement)))
    approved = operator_decision("A", "requirement", "REQ-17", 1)
    requirement_ref = store.Ref(id="REQ-17", version=approved["version"])
    rule = validation.Rule(id="asset", name="Asset IDs", method="property",
                           check=validation.Criterion(column="asset", op="populated"))
    draft = review.MappingRequest(requirement=requirement_ref, rules=[rule])
    commit("A", "mapping", review.mapping_changes("A", draft))
    mapped = operator_decision("A", "mapping", "REQ-17", 1)
    ruleset = validation.Ruleset(name="BEP", rules=[validation.Rule.model_validate(mapped["rules"][0])], columns=[column("asset")])
    commit("A", "ruleset", validation.ruleset_changes("A", validation.RulesetChange(id="model-qa", ruleset=ruleset)))
    run = validation_run("A", ruleset, [object_row(1, None, "missing")], "r1")
    finding = next(eng.STORE.rows(run["result_id"]))
    waiver = review.Waiver(id="exc", rule_id="asset", requirement=requirement_ref,
                           finding=review.FindingRef(result_id=run["result_id"], finding_id=finding["finding_id"]),
                           reason="Engineer reviewed this single item.", revisions=["P01"])
    commit("A", "waiver", review.waiver_changes("A", review.WaiverChange(waiver=waiver)))
    operator_decision("A", "waiver", "exc", 1)
    traced = review.trace("A", review.TraceRequest(submission_revision="P01", run_ids=[run["result_id"]]))
    row = next(eng.STORE.rows(traced["result_id"]))
    assert row["status"] == "fail" and row["approved_waivers"][0]["id"] == "exc"
    assert row["acceptance_disposition"] == "review_exception_scope"
    assert next(eng.STORE.rows(run["result_id"]))["outcome"] == "fail"
    operator_decision("A", "waiver", "exc", 2, "revoke")
    assert review.effective_waiver(store.REGISTRY.get("A", "waiver", "exc")) == "revoked"


def test_schedule_reports_and_complete_or_partial_handover(artifacts):
    columns = [column("asset"), column("manufacturer")]
    source = snapshot("rev", [object_row(i, str(i)) for i in range(220)], columns)
    request = reports.ScheduleRequest(path=str(artifacts / "Equipment.xlsx"), format="xlsx", submission_revision="P01",
        snapshot_id=source["result_id"], columns=[reports.ScheduleColumn(key=col.key, title=col.key, property=col)
                                                 for col in columns])
    scheduled = reports.schedule(None, "A", request, False)
    assert scheduled["row_count"] == 220
    with ZipFile(artifacts / "Equipment.xlsx") as archive:
        content = archive.read("xl/worksheets/sheet2.xml")
        assert b'<row r="221">' in content and b'<f>' not in content and b'=ABC' in content
    generated = {}
    for format in ("pdf", "docx", "html", "csv", "xlsx", "json"):
        target = artifacts / f"report.{format}"
        report = reports.report("A", reports.ReportRequest(template=store.Ref(id="builtin:executive", version=1),
            path=str(target), format=format, submission_revision="P01", result_ids=[scheduled["result_id"]]), False)
        assert target.stat().st_size > 16
        generated[format] = report
    package = reports.package("A", reports.PackageRequest(path=str(artifacts / "handover.zip"), submission_revision="P01",
        artifacts=[reports.PackageArtifact(path="reports/review.pdf", result_id=generated["pdf"]["result_id"]),
                   reports.PackageArtifact(path="schedule.json", result_id=scheduled["result_id"])]), False)
    assert package["status"] == "complete"
    with ZipFile(artifacts / "handover.zip") as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert all(item["status"] == "included" and item["sha256"] for item in manifest["artifacts"])
    partial = reports.package("A", reports.PackageRequest(path=str(artifacts / "missing.zip"), submission_revision="P01",
        artifacts=[reports.PackageArtifact(path="evidence.json", result_id="00" * 16)]), False)
    assert partial["status"] == "partial"
    assert (artifacts / "missing.partial.zip").is_file() and not (artifacts / "missing.zip").exists()


def test_bcf_schema_export_preview_apply_and_repeat(artifacts):
    png = BytesIO()
    Image.new("RGB", (320, 240), (70, 80, 90)).save(png, format="PNG")
    raw = png.getvalue()
    request = visual.CaptureRequest(path=str(artifacts / "source.png"), width=320, height=240)
    camera = {"projection": "perspective", "position_m": [1, 2, 3], "direction": [0, 0, -1],
              "up": [0, 1, 0], "vertical_fov_deg": 40}
    image = visual.write_image("A", request, Image.new("RGB", (320, 240)), raw, [], {"camera": camera})
    issue = review.IssueInput(title="Issue A", description="Review before next submission.", submission_revision="P01",
                             assignee="engineer", evidence=[review.Evidence(kind="image", result_id=image["result_id"])])
    raised = commit("A", "issue", review.issue_changes("A", review.IssueChange(create=[issue])))[0]
    path = artifacts / "review.bcf"
    exported = bcf.export("A", bcf.ExchangeRequest(path=str(path), submission_revision="P01",
                                                  issue_ids=[raised["id"]], confirm_aligned_ifc_frame=True))
    assert exported["status"] == "completed"
    files = bcf.read_archive(path)
    assert any(name.endswith(".bcfv") for name in files)
    request = bcf.ExchangeRequest(path=str(path), submission_revision="P01")
    plan = bcf.preview_import(None, "B", request)
    assert plan["status"] == "preview" and not store.REGISTRY.current("B", "issue")
    result = bcf.apply_import(None, "B", plan["plan_id"])
    assert result["records"][0]["external_viewpoints"][0]["snapshot"].endswith(".png")
    assert bcf.preview_import(None, "B", request)["duplicates"] == [result["records"][0]["external_id"]]


def test_bcf_rejects_unsafe_archive_member(artifacts):
    payload = artifacts / "path.bcf"
    with ZipFile(payload, "w") as archive:
        archive.writestr("../outside", "x")
    with pytest.raises(StateError, match="within"):
        bcf.read_archive(payload)
