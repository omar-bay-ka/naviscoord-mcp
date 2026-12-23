# NavisCoord Installation & Configuration Guide

NavisCoord consists of **two distinct components**. Most issues arise from confusing these two parts:

| Component | Description | Installation Method |
| :--- | :--- | :--- |
| **MCP Server** | Python environment (`mcp`, `reportlab`, `pillow`) | Installed automatically by the Launcher on startup. |
| **Navisworks Add-in** | A .NET DLL loaded inside Navisworks | **Requires Navisworks to be closed during installation.** |

---

## 1. System Requirements

*   **Python:** Version **3.10 or higher** is strictly required. The code uses PEP 604 union types (`X | None`) in runtime-evaluated annotations; Python 3.9 will fail.
*   **Autodesk Navisworks:** Manage **2024, 2025, or 2026** (licensed version). The add-in compiles against your local installation; no Autodesk binaries are redistributed.
*   **Optional .NET SDK:** Only required if you intend to **compile the add-in from source**. The projects target .NET Framework 4.8 and use `Microsoft.NETFramework.ReferenceAssemblies`.

The model search and selection tools require an add-in that advertises
`model_search_selection` in `navis_capabilities`. Check the tool reference
for input schemas and the testing guide for the disposable live fixture.

### Note on the Launcher
The launcher **does not** install a global Python instance. Instead, it creates a dedicated virtual environment (venv) based on the interpreter used to start it.
*   **Path:** `%LOCALAPPDATA%\NavisCoord\runtime\py3XX-<identity>\venv`
*   **Fail-safe:** If the provided interpreter is too old, the launcher will stop and report the error.
*   **Degraded Mode:** If the runtime cannot be provisioned, the server will still start in a "degraded" state with one tool: `navis_install_status`. This will tell you exactly why it failed and provide the command to fix it manually.

---

## 2. Installation Options

### Option A: Standard Installation (Recommended)
*Use this if you just want to use the tool. No Visual Studio or .NET SDK is required.*

**Important: Close Navisworks before starting.**

1. Download [`Install-NavisCoord.ps1`](../Install-NavisCoord.ps1).
2. Run the script from the folder where it was saved:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\Install-NavisCoord.ps1
   ```
   *   **`-Version <Year>`**: Limits installation to a specific year (e.g., 2025).
   *   **`-ReleaseTag <tag>`**: Fixes a specific published version.
   *   **`-WhatIf`**: Shows what would happen without actually copying files.
   *   **`-SelfTest`**: Tests the installer without downloading or installing the add-in.

### Option B: Source Compilation (Developers Only)
*Use this if you plan to modify the source code.*

**Requirements:** Git, .NET SDK 8+, and a local Navisworks installation.

1. From the repository root, run:
   ```powershell
   .\install.ps1
   ```
   *This script detects all installed versions of Navisworks Manage (2024–2026), compiles a unique DLL for **each** version, and installs them individually.*

### Option C: Manual Extraction (No Tools)
*Use this if scripts fail or you prefer manual placement.*

1. Download the ZIP for your specific Navisworks version from the [GitHub Releases](https://github.com/HorizunGroup/naviscoord-mcp/releases) page.
2. Verify the file against `SHA256SUMS.txt`.
3. Extract the contents to:
   `%APPDATA%\Autodesk\Navisworks Manage <version>\Plugins\NavisCoord\`

---

## 3. Registering the MCP Server

### Via Claude Code
```bash
/plugin marketplace add HorizunGroup/naviscoord-mcp
/plugin install naviscoord-mcp@horizun-navis
```

### Via Codex
Add the repository as a marketplace entry and enable the `naviscoord-mcp@horizun-navis` plugin. Codex will install the package into its cache and automatically map the paths.

### Manual Registration
1. Copy `.mcp.json.example` to `.mcp.json`.
2. Adjust the paths in the config:
   ```json
   {
     "mcpServers": {
       "horizun-navis-mcp": {
         "command": "python",
         "args": ["-m", "naviscoord.mcp_server"],
         "env": {
           "PYTHONPATH": "PATH/TO/REPO/server",
           "PYTHONIOENCODING": "utf-8",
           "NAVISCOORD_OUTPUT_ROOTS": "D:\\Coordinacion\\salidas"
         }
       }
     }
   }
   ```
   *Note: If `python` opens the Microsoft Store, use the absolute path to your real interpreter (find it via `python -c "import sys; print(sys.executable)"`).*

---

## 4. Environment Variables

| Variable | Description |
| :--- | :--- |
| `NAVISCOORD_OUTPUT_ROOTS` | Authorized write folders (separated by `;` on Windows). See `SECURITY-MODEL.md`. |
| `NAVISCOORD_SESSION` | Path to the session file or folder. See `SESSIONS.md`. |
| `LOCALAPPDATA` | Root for runtime, sessions, and logs (read by both the server and the add-in). |

---

## 5. Verification & Troubleshooting

### Verification Steps
1. `navis_health` $\rightarrow$ Check Navisworks version and document status.
2. `navis_capabilities` $\rightarrow$ List available routes and operations.
3. `navis_sessions` $\rightarrow$ List active instances.
4. Open a model, then run: `navis_discover`, followed by `navis_analyze`.

### Common Issues

*   **"Only `navis_install_status` appears":** The Python runtime failed. Run `navis_install_status` to see the specific interpreter error and the required `pip` command to fix it.
*   **"No active sessions found":** Navisworks is closed, or the MCP server is running under a different user. Ensure `NAVISCOORD_SESSION` points to the correct `session.json`.
*   **"Path not exposed by add-in":** The installed add-in is older than the current server version. Close Navisworks and re-run `install.ps1`.
*   **"Two versions open simultaneously":** Both can run, each on its own port/session. Use `navis_target` to select which one to interact with; mutations are rejected if no target is selected.
*   **"Python code changes not reflecting":** The MCP server is a subprocess that loads code only on startup. Check `navis_health` for `server.code_newer_on_disk` and restart the client.
*   **"Add-in does not appear in Navisworks":** Verify the DLL is in `%APPDATA%\Autodesk\Navisworks Manage <version>\Plugins\NavisCoord\NavisCoord.dll`. Check `%LOCALAPPDATA%\NavisCoord\bridge.log` for errors (the bridge does not show UI dialogs).
