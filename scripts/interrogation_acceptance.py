"""Exercise the read-only MCP tools on the disposable interrogation fixture."""

import argparse
import json
import statistics
import time
from pathlib import Path
from uuid import uuid4

from visibility_acceptance import expect, mcp, terminal
from naviscoord import interrogation_tools as t
from naviscoord.model_tools import Condition, Group, PropertyBinding, Where
from naviscoord.visibility_tools import PathSelector, SetName


def page(call, **kwargs):
    result = expect(call(**kwargs))
    return terminal(result["job_id"]) if "job_id" in result else result


def target_fixture(folder):
    pid = int((folder / "visibility-bridge.txt").read_text().strip())
    for session in mcp.navis_sessions()["sessions"]:
        if session["pid"] != pid:
            continue
        expect(mcp.navis_target(session["target_id"]))
        if expect(mcp.navis_capabilities()).get("model_interrogation", {}).get("native_links"):
            return pid
    raise RuntimeError("The disposable fixture does not expose Model Interrogation.")


def run():
    before = expect(mcp.navis_get_selection(capture=True))
    assert [item["path_id"] for item in before["items"]] == ["0"], before
    details = page(mcp.navis_get_item_details)
    assert details["rows"][0]["node_type"] == "source_root" and details["rows"][0]["explicitly_selected"], details
    tokens = {f"expected_{key}": details[key] for key in ("model_revision", "document_fingerprint")}
    clipping = expect(mcp.navis_section_get_state())
    hidden = expect(mcp.visibility_get_state())
    dirty = expect(mcp.navis_health())["document"]["modified"]

    catalog = expect(mcp.navis_discover(sample=200))["property_catalog"]

    def binding(label, **kwargs):
        entry = next(entry for entry in catalog if entry["property_display_name"] == label)
        return PropertyBinding(category_name=entry["category_name"], property_name=entry["property_name"], **kwargs)

    trade = binding("Fixture Trade")
    diameter = binding("Fixture Diameter", source_unit="mm")
    level = binding("Fixture Level")
    where = Where(any_of=[Group(all_of=[Condition(binding=trade, op="equals", value="Mechanical")])])
    search = page(mcp.navis_search_items, where=where, limit=1)
    assert search["complete"] and search["total_count"] == 2 and search["next_cursor"], search
    result = t.Scope(kind="result", result_ref=search["result_ref"])
    cols = [t.Column(key="diameter", binding=diameter), t.Column(key="level", binding=level, dimensionless=True)]

    table = page(mcp.navis_get_property_table, scope=result, columns=cols, granularity="node", limit=1)
    assert table["total_count"] == 2 and table["next_cursor"] and table["coverage"][0]["available_count"] == 2, table
    assert mcp.navis_get_item_bounds(cursor=table["next_cursor"])["error"] == "inspection_cursor_stale"
    second = page(mcp.navis_get_property_table, cursor=table["next_cursor"])
    first_path = table["rows"][0]["path_id"]
    paths = [first_path, second["rows"][0]["path_id"]]
    assert [path.split("/")[0] for path in paths] == ["0", "2"], paths
    assert abs(table["rows"][0]["cells"][0]["normalized_value"] - 0.2) < 1e-9, table

    scope = t.Scope(kind="paths", path_ids=paths)
    property_scope = t.Scope(kind="paths", path_ids=[first_path])
    properties = page(mcp.navis_get_item_properties, scope=property_scope,
                      options=t.DefinitionOptions(properties=[trade]), **tokens)
    assert properties["rows"][0]["raw_value"] == "Mechanical", properties
    assert properties["rows"][0]["source_path_id"] == first_path
    assembly = binding("Fixture Assembly")
    direct = page(mcp.navis_get_item_properties, scope=property_scope,
                  options=t.DefinitionOptions(properties=[assembly]), **tokens)
    ancestor = page(mcp.navis_get_item_properties, scope=property_scope,
                    options=t.DefinitionOptions(properties=[assembly], ancestor_mode="all"), **tokens)
    assert direct["rows"][0]["status"] == "missing", direct
    assert ancestor["rows"][0]["origin"] == "ancestor" and ancestor["rows"][0]["source_path_id"] == "0", ancestor

    schema = page(mcp.navis_get_property_schema, scope=result, options=t.SchemaOptions(properties=[trade]))
    assert schema["rows"][0]["coverage"]["present_count"] == 2, schema
    sampled = page(mcp.navis_get_property_schema, scope=result, options=t.SchemaOptions(sample_size=1, properties=[trade]))
    assert sampled["sampled"] and not sampled["exhaustive"] and sampled["inspected_count"] == 1, sampled
    for name in ("Explicit A", "Dynamic C"):
        saved = page(mcp.navis_get_property_schema, scope=t.Scope(kind="saved_sets", sets=[SetName(name=name)]))
        assert saved["resolved_count"] > 0, saved

    stats = page(mcp.navis_get_property_statistics, scope=result, granularity="node", columns=cols,
                 options=t.StatisticsOptions(metrics=["min", "sum", "average"], additive_columns=["level"], average_columns=["level"]))
    levels = next(row for row in stats["rows"] if row["column"] == "level")
    assert levels["inspected_count"] == 2 and levels["numeric"]["sum"] == 6 and levels["numeric"]["average"] == 3, stats
    all_meshes = page(mcp.navis_search_items, where=Where(any_of=[Group(all_of=[Condition(binding=trade, op="exists")])]))
    missing = page(mcp.navis_get_property_table, scope=t.Scope(kind="result", result_ref=all_meshes["result_ref"]),
                   columns=[t.Column(key="system", binding=binding("Fixture Service"))], granularity="node",
                   options=t.TableOptions(statuses={"system": ["missing"]}, metadata_columns=["source_name"]))
    assert missing["inspected_count"] == 3 and missing["matched_row_count"] == 1, missing
    assert missing["coverage"][0]["counts_by_status"] == {"available": 2, "missing": 1}, missing
    assert missing["rows"][0]["metadata"]["source_name"] == "visibility-b", missing
    comparison = page(mcp.navis_compare_item_properties, scope=scope, columns=cols[:1],
                      options=t.ComparisonOptions(absolute_tolerance=t.Tolerance(value=0.01, unit="mm")), **tokens)
    assert comparison["rows"][0]["status"] == "equal", comparison

    hierarchy = page(mcp.navis_get_item_hierarchy, scope=property_scope,
                     options=t.HierarchyOptions(relationships=["full_path", "source_root"]), **tokens)
    assert any(row["path_id"] == "0" for row in hierarchy["rows"]), hierarchy
    bounds = page(mcp.navis_get_item_bounds, scope=result)
    assert bounds["coordinates"]["units"] == "m" and bounds["geometry_contributors"] == 2, bounds
    assert bounds["combined"]["status"] == "available", bounds
    assert abs(bounds["rows"][1]["min"][0] - bounds["rows"][0]["min"][0] - 1) < 1e-8, bounds
    async_bounds = page(mcp.navis_get_item_bounds, scope=result, run_async=True)
    assert async_bounds["rows"] == bounds["rows"] and async_bounds["combined"] == bounds["combined"], async_bounds
    hidden_box = page(mcp.navis_get_item_bounds,
                      scope=t.Scope(kind="paths", path_ids=[missing["rows"][0]["path_id"]]),
                      options=t.BoundsOptions(include_hidden=False), **tokens)
    assert hidden_box["geometry_contributors"] == 0, hidden_box
    links = page(mcp.navis_get_item_links, scope=property_scope, **tokens)
    assert links["rows"][0]["links"][0]["reference"] == "https://example.invalid/equipment.pdf", links
    assert mcp.navis_get_item_details(scope=scope, expected_document_fingerprint=tokens["expected_document_fingerprint"],
                                    expected_model_revision="stale")["error"] == "model_revision_changed"
    assert mcp.navis_get_item_details(scope=scope, expected_document_fingerprint="different-document",
                                    expected_model_revision=tokens["expected_model_revision"])["error"] == "document_changed"
    for tool in (
        lambda: mcp.visibility_isolate_items(PathSelector(kind="paths", path_ids=paths),
                                            expected_document_fingerprint=tokens["expected_document_fingerprint"],
                                            expected_model_revision="stale"),
        lambda: mcp.navis_section_around_items(path_ids=paths, expected_document_fingerprint=tokens["expected_document_fingerprint"],
                                            expected_model_revision="stale"),
        lambda: mcp.navis_color_items("#112233", path_ids=paths, expected_document_fingerprint=tokens["expected_document_fingerprint"],
                                     expected_model_revision="stale"),
    ):
        assert tool()["error"] == "model_revision_changed"
    raw_clashes = mcp.STATE.bridge.export_clashes(limit=10)
    assert raw_clashes["model_revision"] == details["model_revision"] and raw_clashes["document_fingerprint"] == details["document_fingerprint"]
    clash = raw_clashes["clashes"][0]
    clash_paths = [clash[side]["path_id"] for side in ("a", "b")]
    clash_items = page(mcp.navis_get_item_details, scope=t.Scope(kind="paths", path_ids=clash_paths), **tokens)
    assert {item["path_id"] for item in clash_items["rows"]} == set(clash_paths), clash_items
    after = expect(mcp.navis_get_selection())
    assert after["selection_state"] == before["selection_state"], after
    assert expect(mcp.navis_section_get_state())["state_id"] == clipping["state_id"]
    visibility_after = expect(mcp.visibility_get_state())
    assert [visibility_after[key] for key in ("explicitly_hidden_count", "effectively_hidden_count", "visible_geometry_count")] == [
        hidden[key] for key in ("explicitly_hidden_count", "effectively_hidden_count", "visible_geometry_count")
    ]
    assert expect(mcp.navis_health())["document"]["modified"] == dirty

    # The output paths can be handed back to guarded selection.
    preview = expect(mcp.navis_select_items("replace", path_ids=paths, expected_model_revision=details["model_revision"]), "planned")
    expect(mcp.navis_select_items("replace", dry_run=False, plan_id=preview["plan_id"],
                                 expected_selection_state=preview["selection_state"],
                                 expected_document_fingerprint=preview["document_fingerprint"],
                                 idempotency_key=uuid4().hex), "completed")
    selection = page(mcp.navis_get_item_details)
    assert {item["path_id"] for item in selection["rows"]} == set(paths), selection
    targets = PathSelector(kind="paths", path_ids=paths)
    isolation = expect(mcp.visibility_isolate_items(targets, **tokens), "planned")
    expect(mcp.visibility_isolate_items(targets, dry_run=False, plan_id=isolation["plan_id"],
                                       idempotency_key=uuid4().hex, **tokens), "completed")
    live = page(mcp.navis_get_item_details)
    tokens["expected_model_revision"] = live["model_revision"]
    expect(mcp.navis_section_around_items(path_ids=paths, padding_m=0.1, **tokens), "planned")
    sectioned = expect(mcp.navis_section_around_items(path_ids=paths, padding_m=0.1, dry_run=False,
                                                    idempotency_key=uuid4().hex, **tokens), "completed")
    expect(mcp.navis_color_items("#112233", path_ids=paths, **tokens), "planned")
    expect(mcp.navis_color_items("#112233", path_ids=paths, dry_run=False, idempotency_key=uuid4().hex, **tokens), "completed")
    expect(mcp.navis_section_save_viewpoint("Inspected Items", dry_run=False,
                                           expected_state_id=sectioned["state"]["state_id"],
                                           expected_document_fingerprint=tokens["expected_document_fingerprint"],
                                           idempotency_key=uuid4().hex), "completed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    pid = target_fixture(args.fixture)
    models = expect(mcp.navis_section_list_references())["sources"]
    names = {Path(model["source_name"]).stem for model in models}
    expected = {"visibility-a", "Autodesk_Hospital_Architectural", "Autodesk_Hospital_Structural"} if args.benchmark else {
        "visibility-a", "visibility-b", "visibility-c"
    }
    assert names == expected, models
    try:
        if args.benchmark:
            benchmark()
            return
        started = time.monotonic()
        run()
        print(f"Model interrogation fixture passed in {time.monotonic() - started:.2f} s.")
    finally:
        if not args.keep_open:
            (args.fixture / f"visibility-stop-{pid}").touch()


def benchmark():
    search = page(mcp.navis_quick_search, keyword="door", fields=["display_name"])
    assert search["complete"] and search["total_count"] >= 100, search
    scope = t.Scope(kind="result", result_ref=search["result_ref"])
    options = t.DefinitionOptions()
    first = t.Scope(kind="paths", path_ids=[search["items"][0]["path_id"]])
    properties = page(mcp.navis_get_item_properties, scope=first, options=options,
                      expected_document_fingerprint=search["document_fingerprint"],
                      expected_model_revision=search["model_revision"])
    available = next(row for row in properties["rows"] if row.get("status") == "available")
    column = t.Column(key="observed", binding=PropertyBinding(category_name=available["category_name"],
                                                              property_name=available["property_name"]))
    durations = []
    status_times = []
    sizes = []
    for _ in range(3):
        start = time.monotonic()
        job_id = expect(mcp.navis_get_property_table(scope=scope, columns=[column], granularity="node"))["job_id"]
        reply = None
        while time.monotonic() - start < 45:
            before_poll = time.monotonic()
            job = expect(mcp.navis_job_status(job_id))
            status_times.append(time.monotonic() - before_poll)
            if job["state"] == "completed":
                reply = expect(job["result"], "completed")
                break
            if job["state"] in {"failed", "partial", "cancelled"}:
                raise RuntimeError(job)
            time.sleep(0.04)
        assert reply is not None and reply["total_count"] == search["total_count"], reply
        durations.append(time.monotonic() - start)
        sizes.append(len(json.dumps(reply, ensure_ascii=False).encode("utf-8")))
    print(json.dumps({"objects": reply["inspected_count"], "table_seconds": durations, "median_seconds": statistics.median(durations),
                      "max_status_seconds": max(status_times), "max_first_page_bytes": max(sizes)}))


if __name__ == "__main__":
    main()
