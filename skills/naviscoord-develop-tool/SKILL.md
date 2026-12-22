---
name: naviscoord-develop-tool
description: Develop or modify NavisCoord MCP tools, bridge routes, and Navisworks add-in functionality in this repository.
---

# Develop a NavisCoord tool

Trace a comparable existing tool before editing. The MCP server is Python (`server/naviscoord/mcp_server.py`); `bridge.py` talks over authenticated local HTTP to the C# add-in running inside Navisworks. `Router.cs` maps routes to handlers, and `HttpBridge.cs` dispatches document access to the Navisworks UI thread. The optional supergateway exposes the MCP server to clients; it does not implement Navisworks behavior.

## Choose the implementation

- For operations on the live Navisworks document, implement or extend an add-in handler and register its route in `addin/NavisCoord.Addin/Router.cs`. Use existing handlers and services as patterns. Keep Navisworks API access on the UI dispatcher; do not access the document from bridge worker threads.
- For analysis of data already available to Python, implement it in the Python server or its analysis modules without adding a C# route unnecessarily.
- Expose the requested capability in `mcp_server.py` with typed inputs, a useful docstring, `@mcp.tool` annotations and the existing guard/error conventions. Use `STATE.bridge` and existing capability checks for add-in routes; follow `navis_model_census` and its `census` route for a read example.
- Keep route payloads and responses consistent across Python and C#. Account for older installed add-ins through capability negotiation. For document changes follow existing mutation contracts, read-only enforcement in `bridge.py`, dry-run, targeting, fingerprint, idempotency and verification patterns as applicable. For long operations follow the job mechanism in `docs/JOBS.md`.

## Development and verification

The add-in is built separately for each supported Navisworks version. Consult `docs/INSTALL-DEVELOPMENT.md` and `CONTRIBUTING.md` for prerequisites, build and installation; Navisworks must be closed before replacing its installed DLL. Preserve unsaved work and do not close the user's application without authorization.

Python changes require restarting the MCP server. A gateway configuration pointing at a previously packaged `naviscoord-mcp.exe` will continue running that packaged code, not this checkout. Use a source-based development server or rebuild the runtime when appropriate; do not silently replace the user's gateway configuration.

Add focused coverage appropriate to the change in `server/tests` and/or `addin/NavisCoord.Tests`, and consult `docs/TESTING.md`. When a live Navisworks session is available, verify the actual tool with the intended document and target, using `navis_health` and `navis_capabilities` to diagnose version mismatches. Clearly report when live verification was unavailable. Update `docs/TOOLS.md` using the repository's documentation generation workflow when the MCP surface changes.
