<p align="center">
  <img src="assets/banner.svg" alt="Draco Blender MCP by DracoArts" width="100%">
</p>

<p align="center">
  <a href="https://github.com/MirHamzaHasan/draco-blender-mcp/releases/latest"><img src="https://img.shields.io/github/v/release/MirHamzaHasan/draco-blender-mcp?color=ff7a1f&label=addon" alt="Release"></a>
  <a href="https://github.com/MirHamzaHasan/draco-blender-mcp/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/MirHamzaHasan/draco-blender-mcp/ci.yml?label=tests" alt="Tests"></a>
  <img src="https://img.shields.io/badge/Blender-3.0%2B%20(tested%205.3)-ea7600?logo=blender&logoColor=white" alt="Blender 3.0+, tested on 5.3">
  <img src="https://img.shields.io/badge/MCP-2%20tools-1f2937" alt="2 tools">
  <img src="https://img.shields.io/badge/telemetry-none-22c55e" alt="No telemetry">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT"></a>
</p>

<p align="center">
  <b><a href="docs/INSTALL.md">Install guide</a></b> ·
  <a href="#helpers">Helpers</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="https://dracoarts.com">DracoArts</a>
</p>

---

**Draco Blender MCP** lets Claude, Cursor or any MCP client drive Blender with **two tools** instead of dozens.
The model writes one Python script per task, the loops run inside Blender, and only a short summary comes back.

<p align="center"><img src="assets/tokens.svg" alt="About 6,170 tokens of tool definitions upstream versus about 430 for Draco Blender MCP" width="820"></p>

## How it works

<p align="center"><img src="assets/flow.svg" alt="AI assistant calls search, then one execute script runs in Blender and returns a short summary" width="100%"></p>

| Tool | What it does |
|---|---|
| `search(query)` | Returns `draco.*` helper signatures, short guides, or the live `bpy` API for paths like `bpy.ops.mesh.primitive_cube_add` and types like `ShaderNodeTexImage`. |
| `execute(code)` | Runs Python in Blender with `bpy`, `mathutils`, `draco` and `state` (kept between calls). Returns what the script prints or sets as `result`, capped at 3,000 characters. One undo step per call, 60 s timeout, errors point at the failing line. |

## Helpers

Every script gets `draco`, built for mobile game pipelines (Unity first):

| Module | Functions |
|---|---|
| `draco.scene` | `summary()` · `stats()` · `objects()` · `tris()` · `clear()` · `collection()` · `move_to()` |
| `draco.mesh` | `cleanup()` · `decimate(target_tris=)` · `lod()` (Unity `_LOD0…_LODn` names) · `apply_transforms()` · `triangulate()` · `origin_to_bottom()` |
| `draco.mat` | `pbr()` · `assign()` · `image_texture()` · `count()` |
| `draco.check` | `report()` (tri budget, UVs, n-gons, unapplied transforms, materials) · `fix()` |
| `draco.export` | `unity_fbx()` · `each_unity_fbx()` · `glb(draco_compression=)` |
| `draco.snap` | `viewport(512)`: a screenshot only when the script asks for one |
| `draco.assets` | Poly Haven (no key), Sketchfab and Poly Pizza (free keys): search and import, trimmed results |

```python
# one execute call: prop -> mobile-ready -> Unity
crate = draco.scene.objects("Crate*")[0]
draco.mesh.cleanup(crate)
draco.mesh.decimate(crate, target_tris=1500)
print(draco.mesh.lod(crate, ratios=(1, .5, .25)))
print(draco.check.report())
print(draco.export.unity_fbx("/path/to/UnityProject/Assets/Models/Crate.fbx"))
```

## Quick start

1. **Addon**: download `draco_blender.zip` from [Releases](https://github.com/MirHamzaHasan/draco-blender-mcp/releases/latest), then in Blender go to *Edit › Preferences › Add-ons › ⌄ › Install from Disk*. Enable **Draco Blender MCP**.
2. **Connect**: in the 3D Viewport press **N**, open the **Draco MCP** tab, click **Connect**.
3. **Client** (Claude Code):

   ```bash
   claude mcp add blender -- uvx --from git+https://github.com/MirHamzaHasan/draco-blender-mcp draco-blender-mcp
   ```

The full walkthrough, Claude Desktop config and troubleshooting are in **[docs/INSTALL.md](docs/INSTALL.md)**.

## Configuration

| Setting | Default | Where |
|---|---|---|
| Host / port | `localhost:9876` | `--host` / `--port` flags or `BLENDER_HOST` / `BLENDER_PORT`; port in the Draco MCP tab |
| Remote connections | off | Add-on preferences (trusted LAN only: scripts run unauthenticated) |
| Asset library keys | none | Draco MCP tab or Add-on preferences |

## Privacy

No telemetry, no accounts, no paid tier. Nothing leaves your machine except the asset-library requests your scripts make.

## Development

```bash
git clone https://github.com/MirHamzaHasan/draco-blender-mcp && cd draco-blender-mcp
uv venv -p 3.13 && uv pip install -e . pytest bpy requests
uv run pytest   # includes tests in real Blender (bpy) and a full socket round trip
```

New helpers go in `src/draco_blender_mcp/addon/draco_blender/draco/`. The first line of each docstring
is what `search` indexes, so keep it short and specific.

## Credits

Built by [Mir Hamza Hasan](https://github.com/MirHamzaHasan) at [DracoArts](https://dracoarts.com).
Forked from [MCP for Blender](https://github.com/ahujasid/blender-mcp) 2.3.4 by Siddharth Ahuja (its last MIT release); the addon's socket server and asset-library code come from there.
MIT licensed, see [LICENSE](LICENSE).
