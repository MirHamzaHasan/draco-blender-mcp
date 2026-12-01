<p align="center">
  <img src="assets/banner.svg" alt="Draco Blender MCP: Draco the baby dragon juggling low-poly shapes" width="100%">
</p>

<p align="center">
  <a href="https://github.com/MirHamzaHasan/draco-blender-mcp/releases/latest"><img src="https://img.shields.io/github/v/release/MirHamzaHasan/draco-blender-mcp?color=5ED39A&label=addon&style=for-the-badge" alt="Latest addon release"></a>
  <a href="https://github.com/MirHamzaHasan/draco-blender-mcp/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/MirHamzaHasan/draco-blender-mcp/ci.yml?label=tests&style=for-the-badge&color=7EC8FF" alt="Tests"></a>
  <img src="https://img.shields.io/badge/Blender-3.0%2B-FF9A4D?style=for-the-badge&logo=blender&logoColor=white" alt="Blender 3.0 and newer">
  <img src="https://img.shields.io/badge/telemetry-none-FF6FA8?style=for-the-badge" alt="No telemetry">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-C9B8F0?style=for-the-badge" alt="MIT license"></a>
</p>

Draco Blender MCP lets Claude, Cursor or any MCP client build things in Blender.
Instead of dozens of tools, it gives your AI two: **search** to find the right helper, and **execute** to run one Python script inside Blender.
The heavy lifting happens in Blender, and only a short summary comes back to the chat.

<p align="center"><img src="assets/tokens.svg" alt="About 6,170 tokens of tool definitions upstream versus about 430 for Draco Blender MCP" width="820"></p>

## Get started

<p align="center"><img src="assets/steps.svg" alt="Install the addon, click Connect in Blender, add the server to Claude" width="100%"></p>

You need Blender 3.0 or newer and [uv](https://docs.astral.sh/uv/) (`brew install uv` on macOS).

### 1. Install the addon

Download `draco_blender.zip` from the [latest release](https://github.com/MirHamzaHasan/draco-blender-mcp/releases/latest). In Blender open **Edit › Preferences › Add-ons**, use the ⌄ menu at the top right, pick **Install from Disk** and choose the zip. Search `draco` and tick **Draco Blender MCP**.

Prefer the terminal? This copies the addon into every Blender version it finds:

```bash
uvx --python 3.12 draco-blender-mcp install-addon
```

### 2. Connect in Blender

<p align="center"><img src="assets/sidebar.svg" alt="Press N in the 3D Viewport, open the Draco MCP tab, click Connect" width="620"></p>

Hover the 3D view, press **N**, open the **Draco MCP** tab and click **Connect**. You should see *Connected on localhost:9876*. Keep **Auto-connect on startup** ticked and you only do this once.

### 3. Add the server to Claude

**Claude desktop app**: Settings › Developer › Edit Config, add this inside `mcpServers`, then quit Claude fully (⌘Q) and reopen it.

```json
"blender": {
  "command": "uvx",
  "args": ["--python", "3.12", "draco-blender-mcp"]
}
```

**Claude Code**:

```bash
claude mcp add blender -- uvx --python 3.12 draco-blender-mcp
```

Cursor, VS Code and other clients take the same command and args in their MCP settings.
To run the latest code from GitHub instead of PyPI, use `--from git+https://github.com/MirHamzaHasan/draco-blender-mcp draco-blender-mcp` in place of `draco-blender-mcp`.

> [!TIP]
> `--python 3.12` makes uv use its own Python. Without it, a conda or Intel Python on an Apple Silicon Mac can fail while building `cryptography`.
> If Claude says it can't find `uvx`, run `which uvx` and put that full path in `"command"`.

### 4. Try it

Paste this into Claude:

```text
Clear the scene, add a low-poly crate under 500 tris with a wood PBR material,
run the check, export it to ~/Desktop/crate.fbx for Unity, and show me a 512px snapshot.
```

You should see a single `execute` call, a short summary ending in a Δ line (for example `Δ +1 objects (SM_Crate); faces 0→30`) and the snapshot.
Stuck? The [install guide](docs/INSTALL.md) has a troubleshooting table.

## How it works

<p align="center"><img src="assets/flow.svg" alt="Your AI calls search, then sends one script with execute; Blender runs it and returns a one-line summary" width="100%"></p>

| Tool | What it does |
|---|---|
| `search(query)` / `search(skill=…)` | Exact `draco.*` signatures with a "related" hint from the knowledge graph, or a whole section playbook such as `search(skill="unity-export")`. Most tasks skip it: every helper and skill name already ships in the server instructions. Give it a bpy path like `bpy.ops.mesh.primitive_cube_add` or a type like `ShaderNodeTexImage` and it reads the live API from your Blender. |
| `execute(code)` | Runs Python in Blender with `bpy`, `mathutils`, `draco` and `state` (a dict kept between calls). Returns what the script prints or puts in `result`, up to 3,000 characters, then a **Δ line** with what changed (`Δ +12 objects (Crate_00, …); faces 46.7k→46.8k`), so your AI rarely needs a second call to check its work. Blender's own log spam is filtered out, oversized results are summarised, and common errors come back with a one-line hint. Each call is one undo step and stops after 60 seconds. |

## Skills and knowledge graph

The server carries a playbook for each kind of job. Only the names sit in context (about 70 tokens);
your AI loads a full playbook, 380 to 630 tokens, when the task needs it.

| Skill | Covers |
|---|---|
| `code-mode` | One script per task, the Δ line, saved scripts, snapshots, bpy that works on every version |
| `modeling` | Blockout, inset and bevel detail, modifiers, UVs, cleaning and remeshing downloaded meshes |
| `materials` | PBR values, texture folders, Poly Haven sets, tiling, material count on mobile |
| `unity-export` | Naming, LODs, colliders, lightmap UVs, one FBX per prefab, Unity import settings |
| `level-design` | Player metrics, blockout, modular kits, grid and scatter, lighting, cameras |
| `assets` | Poly Haven, Sketchfab and Poly Pizza, licences, fixing scale after import |
| `mobile-optimization` | Triangle and texture budgets, draw calls, LODs, the check-fix loop |
| `animation` | Keyframes on any Blender version, game clips and loops, mechanical rigs, export |

A small knowledge graph is built from the source every time the server starts: which skills use
which helpers, which helpers call each other, and which Blender operators they run.
`search` uses it to add a one-line "related" hint, and `draco-blender-mcp graph` writes it to JSON.

<p align="center"><img src="assets/graph.svg" alt="Knowledge graph: 8 skills link to 8 helper modules, which run Blender operators" width="100%"></p>

## Helpers

Every script gets a `draco` module made for mobile game assets, with Unity as the first target:

| Module | What you get |
|---|---|
| `draco.scene` | `summary()`, `stats()`, `objects()`, `tris()`, `clear()`, `collection()`, `move_to()`, `grid()`, `scatter()` |
| `draco.mesh` | `cleanup()`, `decimate(target_tris=)`, `lod()` with Unity `_LOD0` naming, `collider()` (box or convex, `UCX_` for Unreal), `lightmap_uv()`, `apply_transforms()`, `triangulate()`, `origin_to_bottom()` |
| `draco.mat` | `pbr()`, `assign()`, `image_texture()`, `from_folder()` builds a PBR material from a texture folder, `count()` |
| `draco.check` | `report()` flags tri budget, missing UVs, n-gons, unapplied transforms and extra materials; `fix()` repairs what it safely can |
| `draco.export` | `unity_fbx()`, `unity_prefab_set()` (one FBX per mesh at the origin, LODs and collider together, linked copies skipped), `each_unity_fbx()`, `glb(draco_compression=)` |
| `draco.snap` | `viewport(384)` attaches a framed JPEG without gizmos, only when a script asks |
| `draco.scripts` | `save(name, code)` once, then `run(name, **kwargs)` on later turns without resending the code; `list()`, `delete()` |
| `draco.assets` | Poly Haven (no key), Sketchfab and Poly Pizza (free keys): search and import |

```python
# one execute: a prop goes mobile-ready and lands in Unity
crate = draco.scene.objects("Crate*")[0]
draco.mesh.cleanup(crate)
draco.mesh.decimate(crate, target_tris=1500)
print(draco.mesh.lod(crate, ratios=(1, .5, .25)))
print(draco.check.report())
print(draco.export.unity_fbx("/path/to/UnityProject/Assets/Models/Crate.fbx"))
```

## Benchmark

`bench/bench.py` runs the same four tasks through upstream MCP for Blender 2.3.4 and this server, each talking to its own addon inside real Blender 5.3:

| | Upstream | Draco |
|---|---|---|
| Tool definitions, read on every request | ~6,000 tokens | ~660 tokens |
| Tool calls for the 4 tasks | 9 | 4 |
| Tool traffic (code sent plus results) | ~3,100 | ~700 |
| Everything the model reads | ~83,800 | ~5,950 |

The call sequences are scripted, so a real session can take more or fewer calls on either side. Tokens are counted as characters ÷ 4.

Want your own numbers? The server logs the size of every call, and `uvx draco-blender-mcp stats` sums them up. Nothing leaves your machine; set `DRACO_MCP_NO_STATS=1` to turn the log off.

## Live benchmark

Real jobs run through the MCP from Claude desktop on a MacBook Pro (Apple Silicon) with Blender 5.2.1.
Tokens are what the server logged for each call (code sent plus reply, characters ÷ 4).
Every job took one `execute`.

| Job | Time in Blender | Tokens |
|---|---|---|
| Crate prop: inset panels, wood PBR, collider, lightmap UV, check, Unity FBX | 0.17 s | ~242 |
| Rock field: 30 scattered rocks, 3 LODs, convex collider, check, prefab FBX | 0.05 s | ~257 |
| Level blockout: 36 floor tiles, 6 walls, 20 barrels, sun, camera, check, Draco-compressed GLB | 0.18 s | ~568 |
| Optimise 317k triangles to a 1,500-tri budget: report, fix, report | 3.29 s | ~262 |

Four things the run exposed, fixed in 0.3.2: a `bpy.ops.mesh.bevel` lookup cost ~922 tokens (now ~169),
the level check listed the same barrel issue 21 times (now once, with a copy count), `decimate` ignored
a Subdivision modifier and missed the budget, and `fix` left n-gons on cylinder caps.

## What's been tested

| Check | Where | Result |
|---|---|---|
| Helpers, error lines, output cap, timeout, `sys.exit` guard | Blender 5.3 (`bpy` wheel), `pytest` | 33 tests pass |
| Full round trip: MCP tool → socket → addon → Blender → back, and reconnecting after a Blender restart | Blender 5.3, `tests/test_e2e_socket.py` | Pass |
| Crate prompt from Claude desktop | Blender 5.2.1 on macOS (Apple Silicon) | One `execute`: 60 tris, check clean, FBX exported, snapshot on the first try |
| v0.2 live: crate grid, collider, lightmap UV, check, 6 Unity prefabs, snapshot | Blender 5.2.1 on macOS, Claude desktop | One `execute`; JPEG snapshot without gizmos; Δ line correct. Found 3 small bugs, fixed in 0.2.1 and confirmed live |
| v0.3 live: `search(skill="unity")`, graph hint, rock scatter with LODs, convex collider, check, prefab export | Blender 5.2.1 on macOS, Claude desktop | Skill and hint worked; found 2 design bugs (copies flagged, 12 duplicate FBX files), fixed in 0.3.1 |
| Live benchmark: crate, rock field, level blockout, 317k-tri optimisation, plus a bpy lookup | Blender 5.2.1 on macOS, Claude desktop | All one call each, 0.05–3.3 s; found 4 issues, fixed in 0.3.2 (see Live benchmark) |
| Same prompt from Claude Code | Blender 5.2.1 on macOS | Worked; before the v0.2 snapshot fix it took 7 calls because of empty screenshots |
| Token use against upstream 2.3.4 | `bench/bench.py`, Blender 5.3 | 93% fewer tokens, 4 calls instead of 9 (v0.3, with the skill list) |
| Skills and graph: every helper reachable from a skill, playbooks load, related hints | `tests/test_search.py` | Pass; 8 skills, 40 helpers, 98 links |

Not tested yet: Windows and Linux desktops, Blender 3.x and 4.x, importing the exported FBX into Unity, and the Sketchfab and Poly Pizza downloads (they need API keys).
Release history is in [CHANGELOG.md](CHANGELOG.md).

## Settings

| Setting | Default | Where to change it |
|---|---|---|
| Host and port | `localhost:9876` | Port in the Draco MCP tab; `--host`/`--port` or `BLENDER_HOST`/`BLENDER_PORT` for the server |
| Remote connections | Off | Add-on preferences. Only on a trusted network: scripts run without a password |
| Asset library keys | None | Draco MCP tab or add-on preferences |

## Privacy

No telemetry, no account, no paid tier. Nothing leaves your machine except the asset-library downloads your scripts ask for.

## Contributing

```bash
git clone https://github.com/MirHamzaHasan/draco-blender-mcp && cd draco-blender-mcp
uv venv -p 3.13 && uv pip install -e . pytest bpy requests
uv run pytest   # runs the helpers in real Blender and a full socket round trip
```

New helpers live in `src/draco_blender_mcp/addon/draco_blender/draco/`. `search` indexes the first line of each docstring, so keep it short and specific.

## Credits

Made by [Mir Hamza Hasan](https://github.com/MirHamzaHasan) at [DracoArts](https://dracoarts.com).
Forked from [MCP for Blender](https://github.com/ahujasid/blender-mcp) 2.3.4 by Siddharth Ahuja, its last MIT release; the addon's socket server and asset-library code started there.
MIT licensed, see [LICENSE](LICENSE).
