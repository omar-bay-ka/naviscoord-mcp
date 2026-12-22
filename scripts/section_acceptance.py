"""Exercise sectioning through the source MCP server against a disposable model."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from naviscoord import mcp_server as mcp


def ok(reply: dict, status: str | None = None) -> dict:
    if "error" in reply or status is not None and reply.get("status") != status:
        raise RuntimeError(reply)
    return reply


def wait_for_page(job_id: str) -> dict:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        job = ok(mcp.navis_job_status(job_id))
        if job.get("state") == "completed":
            return ok(job["result"], "completed")
        if job.get("state") in {"failed", "cancelled", "partial"}:
            raise RuntimeError(job)
        time.sleep(.15)
    raise TimeoutError(f"Section query did not finish: {job_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="Bridge target ID of the disposable Navisworks instance.")
    parser.add_argument("--fixture-title", required=True, help="Exact current document title from navis_health.")
    args = parser.parse_args()
    ok(mcp.navis_target(args.target))
    health = ok(mcp.navis_health())
    if health.get("document", {}).get("title") != args.fixture_title:
        raise SystemExit("The active document does not match the specified fixture title.")
    initial = ok(mcp.navis_section_get_state())
    if initial["active"]:
        raise SystemExit("Start with the disposable fixture unclipped.")
    view_name = "Section fixture " + uuid4().hex[:8]
    changed = False
    try:
        dry = ok(mcp.navis_section_set_box(center=(2.5, 3.5, 0), dimensions=(4, 4, 2)), "planned")
        assert dry["state"]["state_id"] == initial["state_id"] and not dry["state"]["active"]
        box = ok(mcp.navis_section_set_box(center=(2.5, 3.5, 0), dimensions=(4, 4, 2),
                                           dry_run=False, idempotency_key=uuid4().hex), "completed")["state"]
        changed = True
        assert box["mode"] == "box" and box["active"]
        assert ok(mcp.navis_section_get_state())["state_id"] == box["state_id"]
        operation = {"kind": "rotate", "axis": (0, 0, 1), "angle_deg": 90, "pivot": (2.5, 3.5, 0)}
        turned = ok(mcp.navis_section_transform(target="box", operation=operation, expected_state_id=box["state_id"],
                                                dry_run=False), "completed")["state"]
        saved = ok(mcp.navis_section_save_viewpoint(name=view_name, expected_state_id=turned["state_id"], dry_run=False),
                   "completed")["viewpoint"]
        assert saved["name"] == view_name and saved["guid"]
        assert mcp.navis_section_save_viewpoint(name=view_name, dry_run=True)["error"] == "section_viewpoint_exists"
        image = ok(mcp.navis_section_capture_image(image_width=640, image_height=480, expected_state_id=turned["state_id"]))
        assert Path(image["path"]).is_file() and (image["width"], image["height"]) == (640, 480)
        off = ok(mcp.navis_section_set_enabled(False, dry_run=False), "completed")["state"]
        assert not off["active"] and off["box"] == turned["box"]
        assert ok(mcp.navis_section_restore(turned["state_id"], dry_run=False), "completed")["state"]["active"]
        cut = ok(mcp.navis_section_slice(center=(6, 3.5, 0), direction="up", thickness_m=2, dry_run=False), "completed")["state"]
        assert cut["mode"] == "planes" and len(cut["planes"]) == 2
        page = wait_for_page(ok(mcp.navis_section_query_items(relation="intersecting", limit=1))["job_id"])
        assert page["items"] and page["accuracy"] == "approximate"
        fitted = ok(mcp.navis_section_around_items(path_ids=[page["items"][0]["path_id"]], padding_m=.5, dry_run=False),
                    "completed")
        assert fitted["state"]["mode"] == "box" and fitted["resolved"]["total_items"] == 1
        references = ok(mcp.navis_section_list_references())
        assert references["sources"]
        cleared = ok(mcp.navis_section_clear(dry_run=False), "completed")["state"]
        assert not cleared["active"] and cleared["box"] is None and not cleared["planes"]
    finally:
        if changed:
            ok(mcp.navis_section_restore(initial["state_id"], dry_run=False), "completed")
    print("Section fixture passed. The added viewpoint remains in the disposable document.")


if __name__ == "__main__":
    main()
