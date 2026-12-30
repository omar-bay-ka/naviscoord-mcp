# Visual interaction

Use a source-based MCP server and the matching add-in build. In `navis_capabilities`, check `visual_interaction` and confirm that an active 3D view is available. With multiple Navisworks instances open, pin the session using `navis_target`.

## Camera and saved views

- Read the active camera with `navis_camera_get_state`. Pass `capture:true` to keep a session-scoped camera snapshot. `navis_camera_restore` also accepts `previous:true` for the last MCP camera move.
- Use `navis_camera_fit` with the model, visible geometry, selection, saved sets, complete search results, regions, clash sides or explicit world bounds. The margin is the fraction reserved at each viewport edge. Supported hosts can intersect the target bounds with the live section volume. The result includes camera readback and native projected bounds when available.
- Place the camera or aim it with `navis_camera_set_pose`. You can set these independently. Coordinates default to federation-world metres, and named presets use federation axes. Front looks along positive Y, and top looks down negative Z with positive Y at the top of the screen. Angles are in degrees. Move and orbit are deterministic camera operations. Collision and gravity require native interactive navigation.
- Projection changes can move the native camera along the viewing axis. The tool reports this adjustment when it verifies that the focal point was preserved. An explicit position is checked independently.
- List and inspect native saved items with `navis_viewpoint_list` and `navis_viewpoint_get`. Prefer GUIDs where present. References for items with missing or duplicate GUIDs include the tree revision. A continuation call repeats the original folder and filters.
- Preview native camera viewpoint creation and organization before applying. Apply with the returned plan ID and fingerprint and a unique idempotency key. Creation supports multiple detached cameras in one plan. Organization accepts one operation per plan.
- `navis_viewpoint_activate` applies camera fields and can return a working camera snapshot. Use the existing visibility and section tools for their specialized saved-viewpoint workflows. Combined native context capture and activation, reviewed viewpoint replacement, and automated Autodesk XML transfer require separate host verification.
- `navis_viewpoint_transfer` exports a NavisCoord JSON manifest with camera, hierarchy and review metadata. Import verifies camera and the needed parent folders. Confirm that both federations share a world frame. Imports create new saved items and report entries omitted from the camera import.

## Appearance and inspection

- `navis_appearance_apply` previews permanent RGB and transparency rules. Higher priority wins per channel. Later rules win ties. Use property classification for a legend, or use an explicit contextual rule with `exclude_targets` to fade around a highlighted item. Rule transparency uses percentages, with zero opaque and 100 transparent.
- `navis_appearance_get_state` reads original, permanent and active geometry materials. Its arrays contain RGB and transparency, each in the native zero-to-one range. The visible material does not identify the owner of a temporary override.
- `navis_appearance_reset` previews clearing target materials or restoring effective permanent values from a previous appearance operation. A restore checks the current values against the values recorded after the operation. Federation-wide reset requires explicit confirmation in preview and apply. The legacy empty reset returns a scoped-use hint.
- Store dynamic rules with `navis_appearance_profile_manage`. Use `navis_appearance_profile_list` to retrieve the saved ID and pass it to `navis_appearance_apply` for reevaluation against the current federation. Profiles use the NavisCoord JSON format and can be exchanged through approved output roots.
- `navis_visual_capture` reports which working-state components it can restore. Use `navis_visual_restore` after camera movement, sectioning, selection or visibility changes performed through the bridge. The restore refuses a component that diverged from the verified inspection sequence. Restore permanent materials independently using the appearance operation ID.

These tools may change Navisworks' document-modified flag. Saving or publishing the project remains a separate operation. Release verification on older Manage hosts and full-context fidelity are tracked in the [test guide](TESTING.md).
