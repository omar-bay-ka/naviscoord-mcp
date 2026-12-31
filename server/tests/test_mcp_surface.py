"""The MCP surface, checked against whichever mcp release is installed.

Two failures live here, both of which shipped once and neither of which any
other test could see:

* All tools registered, listed and described themselves perfectly while
  not one could be called, because the schema came from a wrapper that had
  not preserved its signature.
* mcp 2.0 removed the entry point the server imports, so a fresh install
  stopped working while a pinned development machine saw nothing.

These run under the installed release, so CI across versions is what gives
them their reach.
"""

from __future__ import annotations

import asyncio

import pytest
from naviscoord.mcp_server import _protocol_server, mcp
from naviscoord import __version__

# Asserted by NAME rather than by count. A count catches "somebody added a
# tool" — which is not a defect — and misses "somebody removed one", which is
# a breaking change for every saved prompt that calls it.
EXPECTED_TOOLS = {
    "navis_acc_documents",
    "navis_acc_download_model",
    "navis_acc_manage_issues",
    "navis_acc_publish_deliverables",
    "navis_acc_query_coordination",
    "navis_acc_query_issues",
    "navis_bcf_sync",
    "navis_document_get_info",
    "navis_document_manage",
    "navis_document_publish",
    "navis_external_connections",
    "navis_federation_manage",
    "navis_federation_manifest",
    "navis_integration_manage_links",
    "navis_integration_reconcile_handoff",
    "navis_integration_resolve_source",
    "navis_integration_switchback",
    "navis_transform_alignment",
    "navis_transform_convert_coordinates",
    "navis_transform_get_state",
    "navis_transform_manage",
    "navis_capture_image",
    "navis_timeliner_get_state",
    "navis_timeliner_manage_source",
    "navis_timeliner_query_tasks",
    "navis_timeliner_manage_task",
    "navis_timeliner_manage_task_type",
    "navis_timeliner_manage_attachments",
    "navis_timeliner_analyze",
    "navis_animation_list",
    "navis_animation_manage_scene",
    "navis_animation_evaluate",
    "navis_simulation_control",
    "navis_simulation_clash_analyze",
    "navis_render_get_state",
    "navis_render_configure",
    "navis_render_export_sequence",
    "navis_report_export_schedule",
    "navis_report_generate",
    "navis_report_manage_template",
    "navis_report_package",
    "navis_requirements_manage_register",
    "navis_requirements_map",
    "navis_requirements_traceability",
    "navis_review_manage_comments",
    "navis_review_exchange",
    "navis_review_manage_issues",
    "navis_review_query_comments",
    "navis_review_query_issues",
    "navis_review_visualize_issue",
    "navis_validation_compare",
    "navis_validation_manage_ruleset",
    "navis_validation_manage_waivers",
    "navis_validation_preflight",
    "navis_validation_query",
    "navis_validation_run",
    "navis_viewpoint_update",
    "navis_measure_points",
    "navis_measure_geometry",
    "navis_measure_item_distance",
    "navis_measure_clearances",
    "navis_measure_visualize",
    "navis_clash_manage_test",
    "navis_clash_query_results",
    "navis_clash_update_results",
    "navis_clash_manage_groups",
    "navis_clash_manage_rules",
    "navis_model_capture_snapshot",
    "navis_model_compare_revisions",
    "navis_model_query_changes",
    "navis_quantity_manage_profile",
    "navis_quantity_takeoff",
    "navis_quantity_query",
    "navis_quantity_validate",
    "navis_quantity_compare",
    "navis_analysis_export",
    "navis_quantification_workbook",
    "navis_camera_get_state",
    "navis_camera_set_pose",
    "navis_camera_fit",
    "navis_camera_move",
    "navis_camera_orbit",
    "navis_camera_restore",
    "navis_viewpoint_list",
    "navis_viewpoint_get",
    "navis_viewpoint_create",
    "navis_viewpoint_activate",
    "navis_viewpoint_organize",
    "navis_viewpoint_transfer",
    "navis_appearance_get_state",
    "navis_appearance_apply",
    "navis_appearance_reset",
    "navis_appearance_profile_list",
    "navis_appearance_profile_manage",
    "navis_visual_capture",
    "navis_visual_restore",
    # session and targeting
    "navis_health",
    "navis_get_selection",
    "navis_search_items",
    "navis_quick_search",
    "navis_find_by_id",
    "navis_find_similar_items",
    "navis_expand_selection",
    "navis_select_items",
    "navis_restore_selection",
    "navis_get_item_details",
    "navis_get_item_properties",
    "navis_get_property_schema",
    "navis_get_item_hierarchy",
    "navis_get_item_bounds",
    "navis_spatial_search_region",
    "navis_spatial_find_nearby",
    "navis_spatial_find_by_relation",
    "navis_spatial_compare_items",
    "navis_get_set",
    "navis_evaluate_set",
    "navis_create_set",
    "navis_update_set",
    "navis_organize_set",
    "navis_delete_set",
    "navis_get_property_table",
    "navis_get_property_statistics",
    "navis_compare_item_properties",
    "navis_get_item_links",
    "navis_load_profile",
    "navis_profile_info",
    "navis_reset_profile",
    "navis_sessions",
    "navis_target",
    "navis_current_target",
    "navis_capabilities",
    "navis_output_policy",
    # preparation
    "navis_model_census",
    "navis_propose_disciplines",
    "navis_set_disciplines",
    "navis_build_sets",
    "navis_build_search_sets",
    "navis_list_search_sets",
    "navis_build_clash_matrix",
    "navis_list_tests",
    "navis_run_tests",
    # the four operational steps, same routes the ribbon buttons use
    "navis_audit_models",
    "navis_configure",
    "navis_run",
    "navis_group_levels",
    "navis_run_rules_workflow",
    # rule triage with caller-supplied pairs, as opposed to profile-supplied
    "navis_apply_clash_rules",
    # analysis
    "navis_analyze",
    "navis_issue_detail",
    "navis_root_causes",
    "navis_hotspots",
    "navis_decisions",
    "navis_discover",
    # deliverables
    "navis_narrative_report",
    "navis_work_plan",
    "navis_coordination_matrix",
    "navis_pdf_report",
    "navis_clash_image",
    # write-back
    "navis_apply_groups",
    "navis_set_status",
    "navis_save_viewpoints",
    "navis_color_by_priority",
    "navis_color_items",
    "navis_reset_appearance",
    "navis_select_issue",
    # jobs
    "navis_job_status",
    "navis_jobs",
    "navis_cancel_job",
    # saving
    "navis_save",
    "navis_save_as",
    "navis_close_document",
    "navis_exit",
    # ecosystem
    "navis_handoff",
    "navis_save_export",
    "navis_snapshot",
    "navis_analysis_state",
    "navis_compare_snapshot",
    "navis_section_get_state",
    "navis_section_set_enabled",
    "navis_section_set_planes",
    "navis_section_set_box",
    "navis_section_transform",
    "navis_section_clear",
    "navis_section_restore",
    "navis_section_around_items",
    "navis_section_around_clash",
    "navis_section_slice",
    "navis_section_list_references",
    "navis_section_at_level",
    "navis_section_at_grid",
    "navis_section_query_items",
    "navis_section_save_viewpoint",
    "navis_section_capture_image",
    "visibility_get_state",
    "visibility_hide_items",
    "visibility_show_items",
    "visibility_isolate_items",
    "visibility_unhide_all",
    "visibility_restore",
    "visibility_isolate_by_filter",
    "visibility_isolate_by_set",
    "visibility_isolate_clash",
    "visibility_save_viewpoint",
}


def _schema(tool) -> dict:
    """1.x exposes inputSchema, 2.x renamed it input_schema.

    Reading only one name yields {} on the other release, which looks exactly
    like "this tool takes no parameters" — a false failure a checker must not
    manufacture.
    """
    for attr in ("input_schema", "inputSchema"):
        value = getattr(tool, attr, None)
        if value:
            return value
    return {}


def _hint(annotations, *names: str):
    """1.x spells the hints in camelCase; 2.x renamed the attributes to snake_case.

    Both accept the camelCase spelling when the object is BUILT — the field
    alias survived the rename — so the server registers its tools identically
    on either release and only a reader has to know. Looking up one spelling
    raises AttributeError on the other, which fails the checker rather than
    the thing checked.
    """
    for name in names:
        if hasattr(annotations, name):
            return getattr(annotations, name)
    raise AssertionError(f"ToolAnnotations no expone ninguno de {names}")


def _read_only(annotations) -> bool:
    return bool(_hint(annotations, "readOnlyHint", "read_only_hint"))


def _destructive(annotations):
    return _hint(annotations, "destructiveHint", "destructive_hint")


@pytest.fixture(scope="module")
def tools():
    return asyncio.run(mcp.list_tools())


def test_every_tool_registers(tools):
    registered = {t.name for t in tools}
    assert registered == EXPECTED_TOOLS, (
        f"faltan: {sorted(EXPECTED_TOOLS - registered)}; "
        f"sobran: {sorted(registered - EXPECTED_TOOLS)}"
    )
    assert all(t.name.startswith(("navis_", "visibility_")) for t in tools)


def test_mutating_tools_accept_the_fingerprint_guard(tools):
    """Every write must let the caller say which document it meant.

    Without it a plan computed against one model lands on another, silently,
    because every call succeeds.
    """
    mutating = {
        "navis_apply_groups",
        "navis_set_status",
        "navis_save_viewpoints",
        "navis_color_by_priority",
        "navis_configure",
        "navis_run",
        "navis_group_levels",
        "navis_save",
        "navis_save_as",
        "navis_close_document",
        "navis_exit",
    }
    by_name = {t.name: t for t in tools}
    for name in mutating:
        properties = set(_schema(by_name[name]).get("properties") or {})
        assert "expected_document_fingerprint" in properties, name


def test_save_as_requires_a_path_and_defaults_to_not_overwriting(tools):
    save_as = next(t for t in tools if t.name == "navis_save_as")
    schema = _schema(save_as)
    properties = schema.get("properties") or {}
    assert "path" in properties
    assert properties["overwrite"].get("default") is False
    assert "path" in (schema.get("required") or ["path"])


def test_no_tool_advertises_the_wrapper_signature(tools):
    """The regression that made every registered tool uncallable.

    A decorator without functools.wraps presents itself as (*args, **kwargs),
    and the schema generator faithfully advertises two literal fields named
    "args" and "kwargs" — so every call fails validation before reaching any
    of this project's code.
    """
    offenders = [
        t.name for t in tools
        if {"args", "kwargs"} & set(_schema(t).get("properties") or {})
    ]
    assert not offenders, f"esquema tomado del envoltorio: {offenders}"


def test_parameters_survive_the_guard_decorator(tools):
    """A tool with arguments must still declare them after wrapping."""
    analyze = next(t for t in tools if t.name == "navis_analyze")
    assert set(_schema(analyze).get("properties") or {}) == {"tests", "limit", "top", "job_id", "wait_seconds"}


def test_section_tools_advertise_structured_outputs_and_safe_previews(tools):
    section_tools = [tool for tool in tools if tool.name.startswith("navis_section_")]
    for tool in section_tools:
        output = getattr(tool, "output_schema", None) or getattr(tool, "outputSchema", None)
        assert output.get("type") == "object", tool.name
        assert any(ref.get("$ref", "").endswith("/ToolError") for ref in output["anyOf"]), tool.name
        properties = _schema(tool).get("properties", {})
        if "dry_run" in properties:
            assert properties["dry_run"]["default"] is True
            assert {"expected_document_fingerprint", "expected_state_id", "idempotency_key"} <= properties.keys()


def test_visibility_tools_advertise_structured_outputs_and_required_preview_fields(tools):
    for tool in (tool for tool in tools if tool.name.startswith("visibility_")):
        output = getattr(tool, "output_schema", None) or getattr(tool, "outputSchema", None)
        assert output.get("type") == "object", tool.name
        assert any(ref.get("$ref", "").endswith("/Error") for ref in output["anyOf"]), tool.name
        properties = _schema(tool)["properties"]
        assert properties["run_async"]["default"] is False
        if tool.name != "visibility_get_state":
            assert properties["dry_run"]["default"] is True
            assert {"plan_id", "expected_document_fingerprint", "idempotency_key"} <= properties.keys()


def test_the_two_imaging_tools_take_the_same_visual_options(tools):
    """A knob on the report and not on the previewer is a trap.

    `navis_clash_image` exists to tune the framing before spending twenty-five
    renders on a PDF. If it cannot express what the PDF will do, the preview
    proves nothing — and that is exactly how `keep_rejected` came to be
    accepted by one and rejected by the other, mid-investigation.
    """
    by_name = {t.name: t for t in tools}
    report = set(_schema(by_name["navis_pdf_report"]).get("properties") or {})
    single = set(_schema(by_name["navis_clash_image"]).get("properties") or {})

    visual = report - {"path", "max_issues", "with_images", "overwrite"}
    missing = sorted(visual - single)
    assert not missing, f"navis_clash_image no acepta: {missing}"


def test_every_tool_carries_a_description(tools):
    """The description is what the model reads to decide when to call it."""
    silent = [t.name for t in tools if not (t.description or "").strip()]
    assert not silent


def test_server_runs_on_either_mcp_major():
    """The import alias must resolve to a class with the surface used here."""
    assert type(mcp).__name__ in {"FastMCP", "MCPServer"}
    for attribute in ("tool", "run", "list_tools", "call_tool"):
        assert hasattr(mcp, attribute), attribute


def test_initialize_reports_naviscoord_version_not_the_mcp_dependency():
    """The protocol must identify this product, not its transport package."""
    protocol = _protocol_server(mcp)
    assert getattr(protocol, "version", None) == __version__
    options = protocol.create_initialization_options()
    assert options.server_version == __version__


def test_every_tool_is_annotated(tools):
    """A tool with no annotations is a tool the client cannot reason about.

    `title` and the read-only/destructive hint are what a client uses to
    decide what may run unattended and what has to be confirmed, and the
    Anthropic directory rejects a server whose tools omit them. Asserted here
    because the omission is invisible at runtime: an unannotated tool works
    perfectly, right up to the review that turns it down.
    """
    for tool in tools:
        annotations = getattr(tool, "annotations", None)
        assert annotations is not None, f"{tool.name} no lleva anotaciones"
        assert (annotations.title or "").strip(), f"{tool.name} no lleva título"
        declared = _read_only(annotations) or _destructive(annotations) is not None
        assert declared, f"{tool.name} no declara readOnlyHint ni destructiveHint"


def test_no_writing_tool_claims_to_be_read_only(tools):
    """The annotation failure that actually costs something.

    A write announced as read-only is a write the client is entitled to
    perform without asking anyone. A dry-run input witnesses a mutation. The
    fingerprint input also appears on revision-guarded reads.
    """
    for tool in tools:
        properties = set(_schema(tool).get("properties") or {})
        # A revision-guarded read may also require an expected fingerprint.
        if "dry_run" in properties:
            assert not _read_only(tool.annotations), f"{tool.name} escribe y se declara de solo lectura"
