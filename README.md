<!-- mcp-name: io.github.HorizunGroup/naviscoord-mcp -->

# NavisCoord

### Your next coordination meeting starts with a decision, not 10,000 clash rows.

**Connect Autodesk Navisworks to ChatGPT Desktop Work, Claude Desktop, Claude Code and Codex. Ask what matters, inspect the evidence, and build a coordination plan.**

[English](README.md) · [Español](README.es.md)

[![CI](https://github.com/HorizunGroup/naviscoord-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/HorizunGroup/naviscoord-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/HorizunGroup/naviscoord-mcp)](https://github.com/HorizunGroup/naviscoord-mcp/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Navisworks](https://img.shields.io/badge/Navisworks%20Manage-2024–2026-0696d7)](docs/INSTALL.md)
[![HorizunGroup/naviscoord-mcp MCP server](https://glama.ai/mcp/servers/HorizunGroup/naviscoord-mcp/badges/score.svg)](https://glama.ai/mcp/servers/HorizunGroup/naviscoord-mcp)

### Try it on Glama

See the tools and their quality score on the [Glama listing](https://glama.ai/mcp/servers/HorizunGroup/naviscoord-mcp), and try them in the [MCP Inspector](https://glama.ai/mcp/inspector).

[**Get started**](docs/INSTALL.md) · [Release evidence](docs/RELEASE-1.0-VERIFICATION.md) · [Report a problem](https://github.com/HorizunGroup/naviscoord-mcp/issues)

> **This open-source edition is frozen at 1.1.2.** It no longer receives new features or new Navisworks versions.
> Development continues in **NavisCoord Pro** (1.6.1 as of December 2026: Navisworks Manage 2024–2027, 95 tools),
> available with Horizun Suite on the Horizun Hub Pro plan: [horizunhub.com/apps/naviscoord-pro](https://horizunhub.com/apps/naviscoord-pro/).
>
> NavisCoord 1.1.2 stays here under the MIT licence: [download 1.1.2](https://github.com/HorizunGroup/naviscoord-mcp/releases/tag/v1.1.2) · [official MCP Registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.HorizunGroup%2Fnaviscoord-mcp/versions/latest).

![From clashes to coordination decisions](docs/assets/naviscoord-flow.svg)

> “Analyze the open model. Show the most important coordination issues, explain their priority, and prepare the work plan. Show me the proposed changes before applying them.”

NavisCoord pairs a native Navisworks add-in with an open-source MCP server. The engine runs on your Windows workstation. The desktop runtime includes its Python dependencies: **no Python installation, API key or build tools are needed for the packaged local server.** Your chosen AI client and Autodesk licence remain separate products.

## What you can do

| Ask for | Get back |
|---|---|
| “What needs attention first?” | Ranked issues with deterministic scores and the reasons behind them |
| “Are these really separate problems?” | Spatially bounded groups, duplicate collapse and traceable original clashes |
| “Could one change address several occurrences?” | Root-cause hypotheses, measured evidence and every affected occurrence |
| “What changed since the last delivery?” | Persistent issue identities, saved snapshots and a comparison of changes |
| “Prepare the coordination meeting.” | Work packages, trade ownership, narrative reports and PDF images |
| “Connect this to Revit and Power BI.” | Authoring element IDs, structured handoff files and tables for downstream tools |
| “Apply the reviewed plan.” | Targeted writes with document/revision checks and read-back verification |

[Explore the tool guide](docs/TOOLS.md) and [the live sectioning guide](docs/SECTIONING.md).

## Choose your client

| Client | Install |
|---|---|
| **ChatGPT Desktop — Work** | Run the desktop-plugin installer, then open **Plugins → Personal → NavisCoord → Install** |
| **Codex** | Use the same personal plugin, or register the executable with `codex mcp add` |
| **Claude Desktop** | Install the release `.mcpb`, which includes the standalone server |
| **Claude Code** | Install `naviscoord-mcp@horizun-navis`, or register the executable with `claude mcp add` |

All four connect to the local workstation. ChatGPT Desktop uses a local plugin; **OpenAI Platform, a tunnel and a runtime API key are not part of this installation.** See [OpenAI’s desktop-plugin documentation](https://learn.chatgpt.com/docs/enterprise/plugin-management).

### Install in three steps

1. **Navisworks add-in:** close Navisworks and run [`Install-NavisCoord.ps1`](Install-NavisCoord.ps1). It detects your installed version, verifies the release checksums and backs up managed files.
2. **Your AI client:** install the desktop package or `.mcpb` from [Releases](https://github.com/HorizunGroup/naviscoord-mcp/releases/latest). Follow the [client-specific instructions](docs/INSTALL.md).
3. Open Navisworks Manage, load your federation and ask: **“Check NavisCoord, identify the active document and analyze its clashes.”**

Windows and a licensed **Autodesk Navisworks Manage 2024, 2025 or 2026** are required for live coordination. The standalone analysis engine can also process saved exports without Navisworks.

**Navisworks Freedom does not work:** it is a viewer with no add-in API and no Clash Detective, so the installer refuses it. Navisworks Simulate is not supported either: it has no Clash Detective. Navisworks 2027 is supported only in NavisCoord Pro.

## Built to make the evidence inspectable

- **Conservative filtering:** a category name alone does not prove that a door, sleeve or slab overlap is intentional. Hosting/contact rules require relationship evidence.
- **Freshness checks:** changes to geometry, properties, saved selections or clash results invalidate the analysis used for derived writes.
- **Complete execution:** a folded decision retains its individual occurrences in write-back and Revit handoffs.
- **Measured proposals:** movement alternatives use element bounds. They are proposals to check against surrounding geometry and design constraints.
- **Honest delivery comparisons:** an issue missing from a later analysis is not automatically labelled “resolved.” Coverage, exclusions and source changes remain visible.
- **Reproducible installation:** pinned dependencies, artifact checksums, a standalone runtime and rollback-aware installation.

The [release verification record](docs/RELEASE-1.0-VERIFICATION.md) distinguishes automated checks, Navisworks acceptance tests and client verification. A directory listing or a passing test suite is not a promise that software can never fail. External marketplace review is recorded separately from our tests.

## Works with your coordination standard

Load a company profile to control disciplines, category/file mappings, tolerances, priorities and coordination rules. [Start with the example profile](profiles/example-profile.json). A model with missing discipline or level data is identified explicitly so the team can map it before relying on the ranking.

NavisCoord produces evidence and proposed coordination actions. Engineering approval and edits in the authoring application remain with the project team. Handoff files carry the IDs needed to continue with tools such as [Horizun Revit MCP](https://github.com/HorizunGroup/horizun-revit-mcp) and [Horizun PBI MCP](https://github.com/HorizunGroup/horizun-pbi-mcp).

## Security and privacy

- **No telemetry.** No analytics, no account, no licence server and no phone-home check. NavisCoord does not upload the model to a Horizun service.
- **Loopback only.** The server reaches the add-in at `127.0.0.1` on ports 8781–8788 with a per-session token. The add-in rejects any request that does not arrive on loopback.
- **What your AI client sees.** Tool outputs can include model names, element properties, coordinates and images. Your AI client receives them and passes them to its model provider under that provider's policy.
- **Writes are rehearsed.** Tools that change the document check its fingerprint and, where they offer `dry_run`, show the preview first.
- **Signed binaries** from 1.1.2 onwards, with HORIZUN GROUP S.A.S.'s code-signing certificate.

[Privacy policy](docs/PRIVACY.md) · [Security model](docs/SECURITY-MODEL.md) · [Report a vulnerability](SECURITY.md)

## Build and contribute

```powershell
python -m pytest server/tests -q
dotnet run --project addin/NavisCoord.Tests -c Release
```

See [Testing](docs/TESTING.md), [Releasing](docs/RELEASING.md) and [Contributing](CONTRIBUTING.md). Please report reproducible cases with sensitive project information removed.

If NavisCoord helps your team, share a reproducible coordination example and star the repository so other BIM coordinators can find it.

MIT · Built by [HorizunGroup](https://github.com/HorizunGroup) · Independent of Autodesk, OpenAI and Anthropic.

## Build and run your own changes ⭐

Use these steps from the repository root in PowerShell to build a local version from source. You do not need a published NavisCoord release. You need Windows, Navisworks Manage 2024, 2025 or 2026, .NET SDK 8 or newer, 64-bit Python 3.14, and supergateway. Installing build dependencies may require internet access.

1. **Install the C# add-in.** Save your work and close Navisworks, then run the command for your installed version:

   ```powershell
   .\install.ps1 -Version 2026
   ```

   Substitute `2024` or `2026` if needed. Repeat this step when add-in code changes; each Navisworks version needs its own build.

2. **Prepare the runtime build environment.** Run this once from the repository root, and repeat the dependency installation if the runtime lock changes:

   ```powershell
   py -3.14 -m venv .venv-build
   .\.venv-build\Scripts\Activate.ps1
   python -c "import sys,pathlib; sys.path.insert(0,'scripts'); from runtime_lock_spec import load,requirements_text; pathlib.Path('runtime-build-requirements.txt').write_text(requirements_text(load()),encoding='utf-8')"
   python -m pip install --require-hashes -r runtime-build-requirements.txt
   python -m pip install PyInstaller==6.22.2
   python -m pip check
   ```

   In later PowerShell sessions, activate the environment again with `.\.venv-build\Scripts\Activate.ps1` before building.

3. **Build the MCP runtime.** Stop the gateway and any other process using this build first. With the build environment active, run:

   ```powershell
   python scripts\build_portable.py
   python scripts\verify_stdio.py dist\portable\naviscoord-mcp\naviscoord-mcp.exe
   ```

   The executable is `dist\portable\naviscoord-mcp\naviscoord-mcp.exe`. Keep the entire `naviscoord-mcp` directory together. Rebuild and restart the gateway after changing Python code.

4. **Point the gateway at your build.** Edit `gateway/naviscoord-gateway.json`: replace the `command` value with the absolute path to the new executable. Use doubled backslashes in the JSON string, for example:

   ```json
   "command": "C:\\path\\to\\ka-naviscoord-mcp\\dist\\portable\\naviscoord-mcp\\naviscoord-mcp.exe"
   ```

   Start the gateway from t`he repository root and leave it running:

   ```powershell
   supergateway --config gateway/naviscoord-gateway.json
   ```

5. **Connect the client.** For an MCP client that supports Streamable HTTP and runs on this same computer, add the server URL `http://127.0.0.1:8765/naviscoord/mcp`. The address is specific to the current gateway configuration. A client that only supports local stdio needs the executable configured directly instead; a client running elsewhere cannot reach this loopback address.

6. **Check the new build.** Open Navisworks and a model, ensure the NavisCoord bridge is running, then connect or reconnect the client. Call `navis_health` and `navis_capabilities`, followed by the tool you changed.

This produces a local build, not a published release. For packaging, versioning and release checks, see [Releasing](docs/RELEASING.md). For source-based development without rebuilding the executable after every Python edit, see [Development installation](docs/INSTALL-DEVELOPMENT.md).
