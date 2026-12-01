# Install guide

Three parts: the **Blender addon**, the **MCP server** in your AI client, then **Connect**.
Takes about 3 minutes. Everything is free.

## 0. Before you start

- Blender **3.0 or newer** (tested on 5.3).
- [`uv`](https://docs.astral.sh/uv/) for the MCP server:
  - macOS: `brew install uv`
  - Windows: `winget install --id=astral-sh.uv -e`
  - Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Have the original **"MCP for Blender"** addon? Disable it first: both use port 9876.

## 1. Install the Blender addon

### Option A: download the zip (easiest)

1. Download **`draco_blender.zip`** from the latest [Release](https://github.com/MirHamzaHasan/draco-blender-mcp/releases/latest).
   Don't unzip it.
2. In Blender: **Edit › Preferences › Add-ons**.
3. Click the **⌄** menu at the top right of the Add-ons tab › **Install from Disk…**
   (Blender 4.1 and older: the **Install…** button) and pick the zip.
4. Search **`draco`** and tick **Draco Blender MCP**.

### Option B: one command

```bash
uvx --python 3.12 draco-blender-mcp install-addon
```

This copies the addon into every Blender version it finds. Restart Blender, then do step 4 above.

### Option C: from a local clone (contributors)

```bash
git clone https://github.com/MirHamzaHasan/draco-blender-mcp
cd draco-blender-mcp
uvx --python 3.12 --from . draco-blender-mcp build-addon     # writes draco_blender.zip
```

Then install the zip as in Option A.

## 2. Connect in Blender

<p align="center"><img src="../assets/sidebar.svg" width="640" alt="Press N in the 3D Viewport, open the Draco MCP tab, click Connect"></p>

1. Hover the **3D Viewport** and press **N** to open the sidebar.
2. Open the **Draco MCP** tab.
3. Click **Connect**. It should say *Connected on localhost:9876*.

Leave **Auto-connect on startup** on, so you only do this once.

## 3. Add the MCP server to your AI client

**Claude Code**

```bash
claude mcp add blender -- uvx --python 3.12 draco-blender-mcp
```

Check it with `/mcp`: `blender` should be connected with 2 tools.

Later, `uvx draco-blender-mcp stats` shows how many tokens your sessions actually used.

**Claude Desktop**: Settings › Developer › Edit Config, then add:

```json
{
  "mcpServers": {
    "blender": {
      "command": "uvx",
      "args": ["--python", "3.12", "draco-blender-mcp"]
    }
  }
}
```

Restart Claude Desktop.

**Cursor / VS Code / others**: same command and args in that client's MCP settings.

**Latest code from GitHub** instead of the PyPI release: replace `draco-blender-mcp` with
`--from git+https://github.com/MirHamzaHasan/draco-blender-mcp draco-blender-mcp` in any command above.

## 4. Try it

```text
Clear the scene, add a low-poly crate under 500 tris with a wood PBR material,
run the check, export it to ~/Desktop/crate.fbx for Unity, and show me a 512px snapshot.
```

You should see one `search`, one `execute`, a short summary and the snapshot.

## Troubleshooting

| Problem | Fix |
|---|---|
| Addon not in the list | Search `draco` in Add-ons. If you installed by hand, the folder must be `addons/draco_blender/` containing `__init__.py` (not a nested folder). |
| No **Draco MCP** tab | Press **N** with the mouse over the 3D Viewport. Check the addon is ticked. |
| "Could not connect to Blender" | Click **Connect** in the Draco MCP tab. Blender must stay open. |
| Connect does nothing | Another addon holds port 9876 (disable "MCP for Blender"), or change the port in the panel and set `BLENDER_PORT` to match. |
| `Failed to build cryptography` | Keep `--python 3.12` in the command: it stops uv from using a conda or Intel Python. |
| `uvx: command not found` in Claude Desktop | Use the full path: run `which uvx` (macOS/Linux) or `where uvx` (Windows) and put it in `"command"`. |
| Addon errors | macOS: start Blender from Terminal: `/Applications/Blender.app/Contents/MacOS/Blender`. Windows: Window › Toggle System Console. Open an issue with the log. |
| Sketchfab / Poly Pizza say "off" | Tick them under **Asset libraries** in the Draco MCP tab and paste your free API key. Poly Haven needs no key. |

## Update

Download the new zip and **Install from Disk** again (or rerun `install-addon`), then restart Blender.
The MCP server picks up a new PyPI release the next time your client starts it (`uvx --refresh` forces it).
