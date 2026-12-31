# Project management

Use `navis_sessions` to identify the intended session and `navis_document_get_info` to obtain its current fingerprint and model revision. Pass all three values in the live scope of federation and transformation requests. Use `navis_model_census` with `detailed=true` for a paginated inventory. Continue with the returned model revision. Disk hashes describe the observed source files. They do not identify loaded geometry unless the load was verified against those files.

## Local coordination

Allow project inputs with `NAVISCOORD_INPUT_ROOTS` and use `NAVISCOORD_OUTPUT_ROOTS` for destinations. Configure the roots in the environments that start both the MCP server and Navisworks. Multiple roots use the platform path separator. The project tools accept native Navisworks files. The Manage 2026 build also exposes STL import from writable staging roots. Check `navis_capabilities` for the active host.

Use `navis_document_manage` to preview and apply open or create. Save a dirty document with the existing save tools, then re-preview, unless project review explicitly authorizes discarding it. Creation can open an untitled empty session. Saving an NWF requires a non-clear federation. Use `navis_federation_manage` to append approved files, inspect refresh candidates, or preview a full refresh, NWC removal or replacement, merge, or mapped NWF reopen. Keep an approved clean NWF checkpoint for operations that require one. Relink takes exact referring file and original reference pairs and verified replacement SHA-256 digests. Its recovered NWF goes to a new destination and must reopen without the mapping handler for success. Merge uses a separate inspection target and blocks duplicate top-level review names. Review preservation beyond the reported inventory requires engineering checks.

Set `NAVISCOORD_REVIEW_OPERATORS` in the Navisworks environment for human approvals. Each entry has the form `project=DOMAIN\account` and entries are separated by semicolons. Request approval for the exact preview and collect the decision through **Review decisions** on the NavisCoord ribbon. Read the decision, apply the same plan with a unique idempotency key, and poll the returned job. Conditional recovery steps appear in the receipt. An operation can have effects even if later verification fails, so inspect the current inventory before retrying. Native publication reports metadata readback and a file hash. Verify the delivered NWD and requested restrictions in an isolated session before release.

Use `navis_federation_manifest` to register expected source identities, paths, hashes, units, placements, and external version references. The optional naming rule is a case-sensitive glob over the observed model name. Import changes the register. Compare proposals require separate federation approval. Pass an explicit manifest version into an opt-in census to show expected source and discipline mappings, or into native publish to check blocking readiness findings.

Geometry and item paths carry the revision that produced them. Use `navis_analysis_state` with current scope and exact stored result IDs to classify existing evidence after an edit. Inspect and rerun affected searches, saved selections, clash tests, measurements, takeoffs, validation, and requirements checks before relying on current engineering results.

## Transformations and engineering exchange

Use `navis_transform_get_state` for native model and leaf-geometry transforms. Calibrated frames use an explicit affine map into federation-world metres. On Manage 2026 the source frame uses the Navisworks reader's local units, observed native linear matrix, and document-unit translation. The raw matrix displayed by the native tools uses a row-vector linear convention. The calibrated and proposed world matrices use column vectors. Use `navis_transform_alignment` for control-point discrepancies and a candidate fit, then preview a separate placement. Item edits are limited to scoped leaf geometry with an initially identity permanent override. Restore support is limited to captured state in the same session and revision.

Use `navis_integration_resolve_source` for source-scoped identifiers. `navis_integration_switchback` prepares a navigation handoff. Direct authoring-application navigation needs a separately supported adapter. `navis_handoff` accepts a scoped project request alongside its legacy output mode. Return its work-item IDs to `navis_integration_reconcile_handoff` for correlation. External claims remain evidence for engineer review. `navis_analysis_export` accepts a project dataset request for JSON, CSV, or XLSX.

`navis_review_exchange` handles local BCF XML 3.0. It preserves applicable cameras, imported clipping planes, comments, due dates, snapshots, and verified IFC identifiers. Verify frame alignment before using package geometry in Navisworks. Native saved-viewpoint XML round trips, BCF XML 2.1, and dedicated IDS import remain unavailable.

## External connections

Set `NAVISCOORD_EXTERNAL_CONNECTIONS` to an absolute path containing an operator-managed JSON array. Use an authorized OAuth broker or process launcher to supply short-lived delegated tokens in the environment variables named by `token_env`. Keep credentials outside this JSON file.

```json
[
  {
    "id": "project-docs",
    "provider": "forma",
    "token_env": "NAVISCOORD_TOKEN_PROJECT_DOCS",
    "projects": {
      "b.example-project-id": {
        "hub_id": "b.example-hub-id",
        "folder_ids": ["urn:example:approved-folder"],
        "coordination_container_id": "example-coordination-container"
      }
    },
    "staging_root": "C:/Coordination/staging",
    "write_operations": []
  },
  {
    "id": "review-bcf",
    "provider": "bcf",
    "token_env": "NAVISCOORD_TOKEN_REVIEW_BCF",
    "bcf_base": "https://bcf.example.org",
    "bcf_project_ids": ["example-bcf-project-id"],
    "write_operations": []
  }
]
```

The APS application needs the documented product API access, delegated scopes, and permissions for each configured project and folder. Set the documented issues container for a legacy BIM 360 connection. Use `navis_external_connections` with `probe=true` to confirm that the configured connection responds. Select exact versions for downloads. A successful download records its provider lineage, exact version and file hash. Use its staged copy in a later append or replacement preview.

Cloud writes are opt-in by connection. `forma_create_issues` enables approved creation with verified project type, subtype, fields, and status. `forma_add_issue_comments` enables approved additive comments on explicitly identified issues. `forma_upload_new` and `forma_upload_version` enable approved uploads, with an expected provider tip required for a version write. `bcf_create_topics` enables approved new topics on BCF API 3.0. BCF pull records remote topics and evidence while preserving locally reviewed status. Other edits to existing issues and topics are inspection or proposal workflows. A provider receipt that requires reconciliation must be checked before trying the same action. A verified upload records the provider's item and version. It carries no Autodesk workflow approval.
