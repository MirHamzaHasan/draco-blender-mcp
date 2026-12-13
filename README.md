<p align="center">
  <img src="assets/banner.svg" alt="Draco Blender MCP: Draco the baby dragon juggling low-poly shapes" width="100%">
</p>

<p align="center">
  <a href="https://github.com/MirHamzaHasan/draco-blender-mcp/releases/latest"><img src="https://img.shields.io/github/v/release/MirHamzaHasan/draco-blender-mcp?color=5ED39A&label=addon&style=for-the-badge" alt="Latest addon release"></a>
  <a href="https://github.com/MirHamzaHasan/draco-blender-mcp/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/MirHamzaHasan/draco-blender-mcp/ci.yml?label=tests&style=for-the-badge&color=7EC8FF" alt="Tests"></a>
  <img src="https://img.shields.io/badge/Blender-3.0%2B-FF9A4D?style=for-the-badge&logo=blender&logoColor=white" alt="Blender 3.0 and newer">
  <img src="https://img.shields.io/badge/Unity-6-23173A?style=for-the-badge&logo=unity&logoColor=white" alt="Tested with Unity 6">
  <img src="https://img.shields.io/badge/telemetry-none-FF6FA8?style=for-the-badge" alt="No telemetry">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-C9B8F0?style=for-the-badge" alt="MIT license"></a>
</p>

<h3 align="center">Tell your AI what your game needs. Blender builds it, Unity imports it.</h3>

Draco Blender MCP lets Claude, Cursor or any MCP client build things in Blender.
Instead of dozens of tools, it gives your AI two: **search** to find the right helper, and **execute** to run one Python script inside Blender.
The heavy lifting happens in Blender, and only a short summary comes back to the chat.

Behind those two tools sit **180 helpers in 21 modules**, made for mobile and indie game assets: props, characters,
animation, materials, levels, renders, free assets and exports. Each module is taught by a **skill**, a short playbook your AI loads
only when the task needs it. Unity is the first target, and the import script it installs sets everything up on import.

In the [house case study](#case-study-one-house-two-ways), a textured house with a working door took 2 calls instead of 10 and 95% fewer tokens.

<p align="center"><img src="assets/tokens.svg" alt="Four real tasks in Blender: upstream reads about 83,800 tokens over 9 tool calls, Draco about 5,950 over 4" width="820"></p>

<p align="center">
  <a href="#what-it-can-do"><b>What it can do</b></a> ·
  <a href="#get-started"><b>Get started</b></a> ·
  <a href="#from-nothing-to-unity-in-one-call"><b>One-call demo</b></a> ·
  <a href="#unity-set-up-on-import"><b>Unity</b></a> ·
  <a href="#free-assets-and-addons"><b>Free assets</b></a> ·
  <a href="#skills-load-the-modules"><b>Skills</b></a> ·
  <a href="#helpers"><b>All helpers</b></a> ·
  <a href="#benchmark"><b>Benchmark</b></a> ·
  <a href="ROADMAP.md"><b>Roadmap</b></a>
</p>

## What it can do

<p align="center"><img src="assets/capabilities.svg" alt="Eight areas: model, materials, characters, levels, render, Unity, other engines, workflow" width="100%"></p>

Everything below is one line of Python in a script your AI writes, run in your live Blender.
Ask in plain words; the helper names are here so you know what's underneath.

| | Ask for | What's underneath |
|---|---|---|
| 🧱 **Model** | "a low-poly crate", "20 rock variants", "a sci-fi panel with cut-outs", "a road along this path", "our logo in 3D" | `make.house/tree/rock/crate/fence/vehicle/character` from a seed, `make.pack`, hard surface with `mesh.panels`, `cut`, `hard_surface`, `make.sweep`, `make.logo`, `mesh.fracture`, `remesh`, `decimate`, `lod`, `collider` |
| 🎨 **Materials and bakes** | "brick walls and a tile roof", "turn this photo into a tiling material", "put the whole kit on one texture", "bake the lighting in", "project this concept art onto the blockout" | `mat.pbr`, `from_photo` (no AI), `preset` (brick, roof, wood, plaster, stone, grass, metal, glass), `toon` with outlines, `bake` and `atlas` with AO, curvature and pre-lit lighting, `trim_sheet`, `decal`, `project`, `palette`, `vertex_ao`, a material library |
| 🧍 **Characters and animation** | "rig this and make it walk", "use this Mixamo run", "turn this phone video into a clip", "make him blink and talk" | `rig.humanoid` (Mixamo bone names), `walk`, `idle`, `run`, `jump`, `attack`, `hit`, `death`, `apply_action`, `mocap`, `spring` bones, `rig.vehicle`, `face.setup`, `lipsync`, `shape` keys, `clip` tools, `make.hair_cards`, `make.flag` |
| 🏘️ **Levels and scenes** | "block out an arena", "scatter 2,000 trees", "a 4-floor building", "a house from this floor plan", "this part of town from OpenStreetMap" | `make.kit` and `scene.snap`, `nodes.scatter` and `nodes.building` (Geometry Nodes, live), `make.building(rooms, furnish=True)`, `make.terrain`, `make.osm`, `scene.crowd(rig, 500)`, `physics.drop`, `scene.relations` |
| 🎬 **Render and media** | "an app icon on yellow", "phone store screenshots", "an 8-frame sprite sheet", "a 9:16 turntable", "an explosion flipbook" | `render.icon`, `icon_variants`, `product`, `store_shots`, `sprite_sheet`, `pixelate`, `turntable`, `video`, `panorama`, `flipbook` (Mantaflow fire, smoke, explosion), `glow`, `camera.sequence`, `camera.storyboard` |
| 🤖 **From a picture** | "turn this drawing into a game prop", "rig this dragon", "rig this AI-made hero so it can walk" | `gen.image_to_3d` (Pixal3D, runs on your GPU), `gen.to_asset` (5k tris, baked textures, LODs, collider), `rig.auto` (SkinTokens) and `rig.auto(humanoid=True)`; optional, [set up only if you agree](#optional-ai-engines-picture-to-3d-auto-rig) |
| 📦 **Free assets** | "a mossy rock material", "a tree from my Kenney pack", "where do I get free props?" | `assets.ambientcg` and `polyhaven` (CC0, no key), `sketchfab`, `polypizza`, `add_folder` / `local_search` / `local` for packs you downloaded, `assets.sources()`: [see below](#free-assets-and-addons) |
| 🧩 **Blender addons** | "which addons help me UV this?", "install LoopTools" | `addons.suggest(task)` with what Draco already does instead; `install(id)` asks you first, then installs from extensions.blender.org with a hash check; `enable`, `find`, `installed` |
| 🟣 **Unity** | "export everything into my Unity project" | `export.to_unity(project)` and an import script that handles it all: [see below](#unity-set-up-on-import) |
| 🌍 **Everywhere else** | "a GLB for the web", "a USDZ for AR", "Unreal with colliders", "print it in mm" | `export.web` (three.js viewer page), `glb` (Draco compression), `usd`, `unreal_fbx`, `stl`, `threemf`, `heightmap`, `check.printable`, `mesh.set_size(unit="mm")` |
| ✅ **Workflow** | "is this mobile-ready?", "fix and export this whole folder", "render it in the background" | `check.report` and `fix`, `check.asset_report`, `snap.viewport`, `sheet`, `diff`, `checkpoint`/`rollback`, `jobs.start`, saved `scripts`, `scripts.to_addon`, `batch` from the terminal, safety mode, plugins, several Blenders at once |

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

## From nothing to Unity in one call

<p align="center"><img src="assets/v05-pipeline.svg" alt="Make, rig, bake, check, Unity: one script, 0.45 seconds in Blender" width="820"></p>

Props on demand, a rigged and animated character, textures Unity can read, and an export that lands straight in
the project: the things a solo mobile developer usually has to buy or hire for, in one script.
This is the whole script behind the picture below, run live from Claude desktop:

```python
for i, x in enumerate((-9, 0, 9)):
    draco.make.house(seed=i).location = (x, 7, 0)
for i in range(8):
    draco.make.tree(seed=i).location = (-14 + i * 4, 13 + (i % 2) * 2, 0)
draco.make.vehicle(seed=2).location = (8, -1, 0)          # + rocks, a crate and a fence
hero = draco.make.character(seed=3, name="SM_Hero")
draco.rig.humanoid(hero); rig = bpy.data.objects["SK_Hero"]
draco.rig.idle(rig); draco.rig.walk(rig)
draco.check.fix(max_tris=500); print(draco.check.report(max_tris=500))
print(draco.export.to_unity("~/Games/MyGame", folder="Village"))
```

```text
18 meshes checked (18 unique), 0 with issues - ready to export
Assets/Draco/Village: 20 FBX, 747 KB
SK_Hero.fbx (Humanoid) + clips Idle, Walk
17 prop FBX: SM_Crate_1, SM_Fence_0, SM_House_0, SM_House_1, SM_House_2, SM_Rock_0 +11 more
Textures: T_Palette.png
```

<table>
<tr>
<td width="62%"><img src="assets/v05-village.jpg" alt="A low-poly village: three houses, trees, rocks, a crate, a fence, a red car and a character, all one palette material"></td>
<td width="38%"><img src="assets/v05-walk.gif" alt="The blocky character walking: legs, knees and arms swing, each block follows its bone"></td>
</tr>
<tr>
<td>17 props and a character, one shared palette material, 0.45 s in Blender.</td>
<td><code>rig.humanoid</code> + <code>rig.walk</code>: 23 Mixamo-named bones, a looping 32-frame walk.</td>
</tr>
<tr>
<td><img src="assets/v05-baked.jpg" alt="The case-study house after baking: 20 meshes on one 2048px texture, glass still light blue, door closed"></td>
<td><img src="assets/v05-sheet.jpg" alt="Contact sheet: the character from the front, right, top and three-quarter view in one image"></td>
</tr>
<tr>
<td>The textured house baked by <code>mat.atlas</code>: 20 meshes, one 2048px texture, one material.</td>
<td><code>snap.sheet()</code>: four views in one image, so one look checks the whole model.</td>
</tr>
</table>


<p align="center"><img src="assets/v09-unity-walk.jpg" alt="Inside Unity 6000.3: five copies of the blocky character, each posed by the imported Humanoid walk clip at a different time" width="820"></p>
<p align="center"><sub>In Unity 6000.3: <code>to_unity</code> output imported, the import script compiled with no warnings, the avatar valid Humanoid, and the <code>@Walk</code> clip posing the character at five points in the cycle.</sub></p>

<p align="center"><img src="assets/v09-smooth-weights.jpg" alt="A smooth single-mesh character rigged with automatic weights: four walk frames from the side, then elbows bent 100 degrees and a knee raised, without collapsing" width="820"></p>
<p align="center"><sub>A smooth, artist-made mesh (A-pose arms) rigged with <code>humanoid(weights="auto")</code>: the walk, then elbows at 100° and a knee raised. Model: CesiumMan by Cesium, CC BY 4.0, from the Khronos glTF Sample Assets.</sub></p>

<p align="center"><img src="assets/v05-lineup.jpg" alt="Every generator: house 80 tris, round tree 44, pine 66, rock 80, crate 108, fence 84, vehicle 220, character 168" width="820"></p>

<p align="center"><img src="assets/v05-bake-maps.jpg" alt="What baking writes: a 2048px atlas of 20 house meshes, a roof colour map and a roof normal map" width="820"></p>

### What live testing caught

Every feature was run in a real Blender from Claude desktop before release. These are the actual
snapshots from those runs, before and after each fix. Each fix also has a test in `tests/test_v05_bpy.py`.

<p align="center"><img src="assets/v05-fix-weights.jpg" alt="Before: blocky character with torso and legs bent through each other. After: rigid blocks walking cleanly" width="760"></p>

<p align="center"><img src="assets/v05-fix-pivot.jpg" alt="Before: contact sheet showing limbs flung around a pivot 1 m away. After: the same sheet with a clean walking pose" width="820"></p>

<p align="center"><img src="assets/v05-fix-bake.jpg" alt="Before: windows baked black; before: door baked open; after: blue glass, door shut, one material" width="820"></p>

The fifth bug left no picture: `to_unity` listed all 22 files in its reply. It now returns a four-line summary instead.

## Unity: set up on import

`draco.export.to_unity("~/Games/MyGame")` writes into `Assets/Draco`, and the first time it also installs
`Assets/Draco/Editor/DracoAssetPostprocessor.cs`. From then on Unity sets each file up as it imports, with no
clicking through import settings:

| Blender side | What Unity does with it |
|---|---|
| `SK_Hero.fbx` + `SK_Hero@Walk.fbx` from `rig.humanoid` | Humanoid avatar with the Mixamo bones mapped explicitly; Loop Time and animation events from each clip's `.draco.json` |
| `SM_` props, `_LOD0.._LOD2`, `_Collider` | One FBX per prop at scale 1, upright, medium mesh compression; LOD Group from the suffixes |
| `physics.rigidbody(objs, mass)` | A Rigidbody and a convex MeshCollider |
| `T_Palette.png` | Point filtered and uncompressed, so palette colours stay exact |
| Normal maps, every other texture | Normal maps flagged; ASTC 6x6 on Android and iOS (4x4 for normal maps and sprite sheets), capped at 1024 px |
| `*_Prelit` materials from a `lighting` bake | Unlit (URP Unlit when URP is active): the lighting is already in the texture, no lightmapping needed |
| `*_Cards` materials from `make.hair_cards` | Alpha cutout, so hair, fur and grass render as separate blades |
| `T_FX_Explosion_4x4.png` from `render.flipbook` | Clamped, no mipmaps, plus `M_FX_Explosion.mat` and a ready `FX_Explosion.prefab` particle system |
| `_Outline` meshes from `mat.toon` | Inverted-hull outlines that import with the model, nothing to set up |
| `export.unity_layout(project)` | **Tools › Draco › Apply Layout** places the scene, linked copies as prefab instances. Edit it in Unity, **Save Layout**, then `scene.from_unity(project)` brings the changes back to Blender |

Checked in Unity 6000.3 in batch mode: the script compiles with no warnings, the avatar is valid Humanoid, Android and
iOS builds load ASTC while macOS loads DXT, pre-lit scenes keep their shadows with no lights, and cards render cut out.
Not on Unity? `unreal_fbx`, `glb` (Godot), `web`, `usd` and `stl`/`threemf` cover the rest.

## Render studio

Store graphics straight from the model: `draco.render.icon(car, "icon.png", bg="#ffd166")`,
`store_shots(device="phone")`, `sprite_sheet(rig, frames=8)` and `turntable()` for an MP4. Each call sets up
camera, lights and world, frames the model, and puts the scene back afterwards. All three below are unedited
renders from the tests' setup.

<p align="center"><img src="assets/v07-render-studio.jpg" alt="Renders from draco.render: a blue low-poly car icon on yellow, a phone store screenshot of a house with a tree and fence on navy, and an 8-frame walk sprite sheet" width="820"></p>

## Batch: a whole folder, no Blender window

```bash
uvx draco-blender-mcp batch fix-and-export ./models --out ./unity_ready
uvx draco-blender-mcp batch report ./models
uvx draco-blender-mcp batch my_recipe.py ./models      # your script sees bpy, draco, path, name, out, objects
```

Every `.fbx .obj .glb .gltf .stl .ply .blend` under the folder opens on an empty scene in background Blender
(`--blender`, `$BLENDER`, PATH or /Applications). `fix-and-export` applies transforms, cleans up, decimates to the
mobile budget, unwraps if needed and writes a Unity FBX. One line per file; the exit code is 1 if any failed, so it
works in CI. 100 FBX files take about 6 s.

## Optional AI engines: picture to 3D, auto-rig

Two free local AI tools plug into Draco, both installed through
[AssetFurnace](https://github.com/Bingeljell/image-to-3dlab):

- **Pixal3D** makes a textured 3D model from a picture: `draco.gen.use("assetfurnace")`, then
  `draco.gen.image_to_3d("dragon.png")`, then `draco.gen.to_asset(...)` for the phone-ready version. About 10 GB.
- **SkinTokens** rigs anything that isn't a person (animals, monsters, tails, plants): `draco.rig.auto(obj)`.
  For AI-made people, `draco.rig.auto(obj, humanoid=True)` adds Mixamo bone names, so the rig is a Unity
  Humanoid and Draco's walk, run and idle clips work on it. About 5 GB.

Draco works without them and never downloads them by itself. When a script needs one that isn't there, the
error tells your AI to ask you first. To set them up yourself:

```bash
uvx --python 3.12 --from git+https://github.com/MirHamzaHasan/draco-blender-mcp draco-blender-mcp setup-ai
```

It shows what's installed, what's missing and how much it downloads, then asks before anything starts
(`--only pixal3d` or `--only autorig` for one, `--yes` when you've already agreed). They need an NVIDIA, AMD or
Apple Silicon GPU with 8 GB or more. The code is MIT; the model weights have their own licences, so check them
before you sell what they make.

## Free assets and addons

Draco knows where the free stuff is, and fetches it inside the same script that uses it:

```python
hits = draco.assets.ambientcg_search("mossy rock")       # CC0, no key
draco.assets.ambientcg(hits[0]["id"], "2K", obj=cliff)    # downloaded once, maps wired up
draco.assets.add_folder("D:/Packs/Kenney_Nature")         # once for each pack you download
draco.assets.local("tree large", target_size=4)           # found by name, imported, scaled
draco.mat.from_photo("bark.jpg", obj=trunk)               # one photo to a tiling PBR material
```

| Source | Licence | How Draco gets it |
|---|---|---|
| Poly Haven | CC0 | `polyhaven_search` / `polyhaven`, no key |
| ambientCG | CC0 | `ambientcg_search` / `ambientcg`, no key: 2,000+ scanned materials |
| Poly Pizza | CC0 or CC-BY, per model | `polypizza_search` / `polypizza`, free key |
| Sketchfab | Per model | `sketchfab_search` / `sketchfab`, free key |
| Kenney, Quaternius, KayKit | CC0 | Download a pack once, `add_folder`, then `local_search` / `local` |
| Megascans on Fab | Free Fab licence | Export from Fab, `add_folder`; heavy, so run `gen.to_asset` after |
| Smithsonian Open Access | CC0 | Download, `add_folder` |

`draco.assets.sources()` gives your AI the same list. Downloads go to `~/.draco-blender-mcp/assets/`, so a second
call downloads nothing and saved files keep their textures. Texture sets get the OpenGL normal map Blender expects:
ambientCG and Poly Haven also ship a DirectX one, which made bumps come out inverted. `from_photo` needs no AI: it
cross-fades the edges so the photo tiles, evens out the light, and makes normal, roughness, AO and height maps
from the picture's detail.

**Addons, only with your yes.** Say what you're working on and `draco.addons.suggest("uv unwrap")` names the free
addons that help, whether each is already on, and what Draco does instead without one. The list holds about 30
addons from [#89](https://github.com/MirHamzaHasan/draco-blender-mcp/issues/89), each checked on
extensions.blender.org for Blender 5.3.

```python
draco.addons.suggest("texture painting")    # Ucupaint and others: status and how to get each
draco.addons.install("ucupaint")            # only describes it (version, licence, size) and asks
draco.addons.install("ucupaint", yes=True)  # after you agree: download, SHA-256 check, install, turn on
```

Addons that come with Blender, such as Node Wrangler and Rigify, are just switched on. Addons that live elsewhere
(Gaffer, BlenderGIS, BlenderKit) get a link to install by hand. Installs come only from extensions.blender.org and
are refused in safety mode. Draco calls an addon when it's there and never copies its code.

## How it works

<p align="center"><img src="assets/flow.svg" alt="Your AI calls search, then sends one script with execute; Blender runs it and returns a one-line summary" width="100%"></p>

| Tool | What it does |
|---|---|
| `search(query)` / `search(skill=…)` | Exact `draco.*` signatures with a "related" hint from the knowledge graph, or a whole section playbook such as `search(skill="unity-export")`. Most tasks skip it: every helper and skill name already ships in the server instructions. Give it a bpy path like `bpy.ops.mesh.primitive_cube_add` or a type like `ShaderNodeTexImage` and it reads the live API from your Blender. |
| `execute(code)` | Runs Python in Blender with `bpy`, `mathutils`, `draco` and `state` (a dict kept between calls). Returns what the script prints or puts in `result`, up to 3,000 characters, then a **Δ line** with what changed (`Δ +12 objects (Crate_00, …); faces 46.7k→46.8k`), so your AI rarely needs a second call to check its work. Blender's own log spam is filtered out, oversized results are summarised, and common errors come back with a one-line hint. Each call is one undo step and stops after 60 seconds. |

## Skills load the modules

Skills are the base of how this works. The server carries a playbook for each kind of job; only the names sit in context,
and your AI loads a full playbook, a few hundred tokens, when the task needs it. The playbook says which `draco` modules
to use and how, so the AI reaches for `mat.atlas` instead of writing a bake by hand.
Every one of the 21 modules is taught by at least one skill, and a test fails if any public helper is missing from them.

| Skill | Covers | Modules it teaches |
|---|---|---|
| `code-mode` | One script per task, the Δ line, saved scripts, snapshots, bpy that works on every version, free addons that ask first | `scene`, `scripts`, `jobs`, `snap`, `ref`, `addons` |
| `modeling` | Blockout, hard surface (panel lines, boolean cuts, bevels and weighted normals), modifiers, UVs, cleaning and remeshing downloaded meshes | `mesh`, `make`, `ref`, `check`, `export` |
| `materials` | PBR values, procedural presets, toon shading, baking and atlases (AO, curvature, pre-lit lighting), trim sheets, decals, camera projection, the palette, photo to material, Poly Haven and ambientCG sets | `mat`, `assets`, `snap`, `check` |
| `unity-export` | Naming, LODs, colliders, lightmap UVs, one FBX per prefab, straight into a Unity project | `export`, `mesh`, `mat`, `physics`, `render`, `check` |
| `level-design` | Player metrics, blockout, instant props, modular kits, Geometry Nodes scatter and buildings, floor plans, terrain, crowds, lighting, cameras | `make`, `nodes`, `scene`, `physics`, `rig`, `render` |
| `assets` | Poly Haven, ambientCG, Sketchfab and Poly Pizza, packs you downloaded, every free source and its licence, fixing scale after import | `assets`, `gen`, `mesh`, `check`, `rig` |
| `mobile-optimization` | Triangle and texture budgets, draw calls, LODs, the check-fix loop | `check`, `mesh`, `mat`, `scene` |
| `animation` | Keyframes on any Blender version, game clips and loops, mechanical rigs, export | `rig`, `clip`, `make`, `export` |
| `characters` | A quick humanoid, Mixamo-named skeleton and skinning, the clip library, mocap, faces and lip sync, hair cards, Unity Humanoid (AI-rigged people too) | `rig`, `face`, `shape`, `make`, `snap` |
| `rendering` | Icons, store shots, sprite sheets, turntables and videos, cutscene cameras, VFX flipbooks, background render jobs | `render`, `camera`, `jobs`, `export` |

A small knowledge graph is built from the source every time the server starts: which skills use
which helpers, which helpers call each other, and which Blender operators they run.
`search` uses it to add a one-line "related" hint, and `draco-blender-mcp graph` writes it to JSON.

Plugins add to both: a folder in `~/.draco-blender-mcp/plugins/` with `helpers.py` (becomes `draco.<folder>` in
Blender) and `SKILL.md` shows up in `search`, in the server's helper list and in the graph, with no change here.
See [plugins/README.md](plugins/README.md) and the `stairs` sample.

<p align="center"><img src="assets/graph.svg" alt="Knowledge graph: 9 skills link to 10 helper modules, which run Blender operators" width="100%"></p>

## Helpers

Every script gets a `draco` module made for mobile game assets, with Unity as the first target:

| Module | What you get |
|---|---|
| `draco.physics` | `drop(objs)` rigid-body falls baked to keyframes, `rigidbody(objs, mass)` live physics in Unity (Rigidbody + convex collider on import) |
| `draco.scene` | `summary()`, `stats()`, `objects()`, `tris()`, `clear()`, `collection()`, `move_to()`, `grid()`, `scatter()`, `crowd(rig, 500)` animated crowds from shared instances, `from_unity(project)` reads a Unity scene layout back (pair with `draco.export.unity_layout`), `snap(objs, grid=2)`, `relations()` (rests on, overlaps, inside, floating), `measure(unit="mm")` (size, area, volume), `checkpoint(name)`/`rollback(name)` save points (also `draco.checkpoint`) |
| `draco.nodes` | Geometry Nodes as live modifiers: `scatter(ground, collection, density)` thousands of instances, `building(width, depth, floors)` with recessed windows, `set_input(mod, name, value)`; Blender 5.0+ |
| `draco.mesh` | `cleanup()`, `decimate(target_tris=)`, `lod()` with Unity `_LOD0` naming, `collider()` (box or convex, `UCX_` for Unreal), `set_size(obj, x, y, z, unit="mm")`, `hollow(obj, wall=2)`, `lightmap_uv()`, `apply_transforms()`, `triangulate()`, `origin_to_bottom()`, `repair(inner_shells=)`, `remesh(target_faces)` (quads), `unwrap()` with matched `texel_density()`, `scan_cleanup()` for photogrammetry, `fracture(obj, pieces)` Voronoi chunks, hard surface: `panels()`, `cut(obj, cutter)`, `hard_surface()` |
| `draco.mat` | `pbr()`, `from_photo(photo)` one photo to a seamless tiling PBR material (normal, roughness, AO, height; no AI), `bake_detail(high, low)` normal/AO/colour, `vertex_ao(objs)` AO and gradient in vertex colours (no textures), `preset()` (procedural brick, roof tiles, wood, plaster, stone, grass, metal, glass), `bake()`, `atlas()`, `palette()`, `paint()`, `to_palette()`, `assign()`, `image_texture()`, `from_folder()`, `count()`, `save_to_library()` / `from_library()` a material library for every project (Asset Browser ready), `toon(objs)` cel shading and inverted-hull outlines that show in Unity, `trim_sheet(objs)` one strip texture for a kit, `decal(obj, png, point)`, `project(obj, photo, camera)` camera projection baked to a texture, `bake`/`atlas` maps `ao`, `curvature` and `lighting` (pre-lit, unlit in Unity) |
| `draco.check` | `report()` flags tri budget, missing UVs, n-gons, unapplied transforms and extra materials; `fix()` repairs what it safely can; `asset_report(path)` per-asset tris, draw calls and texture memory as HTML or CSV; `printable(obj)` watertight, thin walls, overhangs |
| `draco.export` | `to_unity(project)` straight into a Unity project, `unity_setup()`, `unity_fbx()`, `unity_prefab_set()` (one FBX per mesh at the origin, LODs and collider together, linked copies skipped), `each_unity_fbx()`, `glb(draco_compression=, meshopt=, ktx2=)`, `web(folder)` (Draco GLB plus a three.js viewer page), `usd(path)` (USD, or USDZ for AR Quick Look), `unreal_fbx()` (cm, `UCX_` colliders), `threemf()` / `stl()` for printing in mm, `heightmap(obj, "h.raw")` 16-bit terrain heightmaps |
| `draco.snap` | `viewport(384, angle=(yaw, pitch))` attaches a framed JPEG without gizmos; `sheet()` four views in one image; `compare()` reference and model side by side |
| `draco.ref` | `load(path, view=)` reference photos or line sketches at real size, `score()` outline match as a number, `fit()` lattice fit of proportions to the references |
| `draco.render` | `icon()`, `product()` on white with a soft shadow, `icon_variants(n=10)` for store icon A/B tests, `store_shots()`, `sprite_sheet()` (plus `pixelate()` for pixel art), `turntable()` (MP4) with a ready studio light setup, `video()` the scene's cameras to MP4 (`aspect="9:16"` for vertical clips), `flipbook(kind="fire")` Mantaflow fire, smoke and explosion sprite sheets (a ready Unity particle prefab with `unity_setup`), `glow(png)` bloom that keeps transparency, `panorama()` 360 equirectangular |
| `draco.camera` | `sequence(shots)` cutscene cameras: dolly, push, orbit, rise, static, shake, cut on markers, timed by seconds or a line of dialogue; `storyboard(shots)` previz: named blockouts plus a camera per shot |
| `draco.gen` | `image_to_3d(image, views=)` with any free local generator (Hunyuan3D and AssetFurnace presets) as a background job; `to_asset()` makes a game asset of the result in one call |
| `draco.jobs` | `start(code)` long work in a background Blender: `status()` with progress (render samples and frames), `result()`, `cancel()` |
| `draco.face` | `setup()` eyes and mouth with blendshapes, `blink()`, `look_at()`, `expression()`, `lipsync(wav)` |
| `draco.clip` | `simplify()`, `loop_check(fix=)`, `trim()`, `event()` for Unity animation events |
| `draco.shape` | `slider()`, `damage()`, `key()`, `drive()`: shape keys that export as Unity blendshapes |
| `draco.make` | `house()`, `tree()`, `rock()`, `crate()`, `fence()`, `vehicle()`, `character()`, `pack()`: low-poly palette props from a seed; `sweep(path, "road")` roads, pipes, cables and rails along a path with UVs that follow the length; `logo(svg | text= | image=)` extruded logos and text, PNGs traced; `terrain()` eroded noise landscapes; `chart(csv)` animated 3D bar charts; `molecule(pdb)` and `surface("sin(x)*cos(y)")` for science and maths; `osm(file)` city blocks from OpenStreetMap; `kit(grid=2)` modular walls, floors, posts; `building(rooms, furnish=True)` a floor plan to walls, doors, windows and furniture; `flag()` a waving flag baked to bones that loops in Unity; `hair_cards(obj)` hair, fur and grass as alpha cards |
| `draco.rig` | `humanoid()` Mixamo-named skeleton and skinning, `auto()` AI rig for creatures and anything else (SkinTokens; `humanoid=True` makes AI-made people Unity Humanoids), `walk()`, `idle()`, `apply_action()` for Mixamo retargeting, `mocap()` from video |
| `draco.scripts` | `save(name, code)` once, then `run(name, **kwargs)` on later turns without resending the code; `list()`, `delete()`; `to_addon(name)` makes it an installable add-on with a panel |
| `draco.assets` | Poly Haven and ambientCG (CC0, no key), Sketchfab and Poly Pizza (free keys): search and import; `add_folder()` / `local_search()` / `local()` for packs you downloaded (Kenney, Quaternius, KayKit, Megascans); `sources()` every free source with its licence |
| `draco.addons` | `suggest(task)` free Blender addons that would help, whether each is on and what Draco already does instead; `install(id, yes=True)` from extensions.blender.org only after the user agrees (hash-checked, off in safety mode); `enable()`, `find()`, `installed()` |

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
Measured on 0.4. The always-loaded instructions list every helper, so they grow with each release: now the two tools
plus the instructions come to ~1,150 tokens (~400 for the tools, ~750 for the instructions), still under a fifth of upstream's.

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

## Case study: one house, two ways

<p align="center"><img src="assets/case-hero.svg" alt="Case study: one house, two ways" width="820"></p>

**The question:** does Code Mode still win on a real, messy job, with textures, an animation and an export, not only on toy tasks?

**The prompt**, the same for both servers:

> Build a house that looks like a house: brick walls, tiled roof, chimney, wooden door and window frames, glass,
> a path, bushes and grass, real textures, an opening door animation, check it for mobile and export it for Unity
> with the animation.

**The setup:** upstream MCP for Blender 2.3.4 and Draco 0.4, each talking to its own addon inside the same real
Blender 5.3. Both build the same 25 meshes, 8 materials and the same door animation, so the only difference is how
the work reaches Blender.

### How each side built it

<p align="center"><img src="assets/case-calls.svg" alt="Upstream takes 10 tool calls, Draco takes 2" width="820"></p>

Upstream follows its own instructions: check the addon, read the scene, build one part per call, write raw
shader node trees for each material, read the scene again to confirm, then check and export.
Draco loads the animation skill once, then sends one script that uses `draco.mat.preset` for the textures,
keyframes the door, runs `check.fix` and `check.report`, and exports with `export.unity_fbx(animations=True)`.

### What it cost

<p align="center"><img src="assets/house.svg" alt="Upstream reads about 91,300 tokens over 10 calls, Draco about 4,760 over 2 calls" width="820"></p>

<p align="center"><img src="assets/case-context.svg" alt="Every request re-reads the tool definitions: upstream's ~6,000 tokens 11 times, Draco's ~660 three times" width="820"></p>

The code itself is close in size: ~5,240 tokens of tool traffic upstream against ~2,160 for Draco. The big gap is the
overhead around it. Upstream's tool definitions are ~6,000 tokens and get re-read on all 11 requests; Draco's
are ~660, read 3 times.

| | Upstream 2.3.4 | Draco 0.4 | Change |
|---|---|---|---|
| Tool calls | 10 | 2 | 5× fewer |
| Tool traffic (code sent + replies) | ~5,240 tokens | ~2,160 tokens | 59% less |
| Everything the model reads | ~91,300 tokens | ~4,760 tokens | **95% less** |
| Mobile check | hand-written triangulate + UV loop | `check.fix` → 0 issues | |
| Result | 25 meshes, 8 materials, Door_Open, FBX | same | |

### What came out

<table>
<tr>
<td width="58%"><img src="assets/house.jpg" alt="The house in Blender's Material Preview: brick walls, red tile roof, chimney, wooden door, framed windows, stone path, bushes, grass"></td>
<td width="42%"><img src="assets/house-door.gif" alt="The front door swinging open on its hinge and closing again, captured frame by frame in Blender"></td>
</tr>
<tr>
<td>Built live from Claude desktop on a Mac (Blender 5.2.1) in one <code>execute</code>: <b>0.18 s</b> in Blender.</td>
<td>Door_Open: hinge on the left edge, swings 100° outward, holds, closes, loops over 80 frames.</td>
</tr>
</table>

### What we checked

- `check.report` after `check.fix`: 25 meshes, 0 with issues.
- The FBX is 115 KB and carries the animation (`bake_anim`, Unity axes).
- Door angle read back from Blender: 0° on frame 1, −47° on 15, −100° on 30 and 50, back to 0° on 80.
- The server log for the live build: ~1,670 tokens sent, ~100 back.
- `tests/test_v02_bpy.py::test_v040_presets_and_house` rebuilds the whole house on every test run.

The fine print: both call sequences are scripted, so a real session can take more or fewer calls on either side.
Tokens are characters ÷ 4. Snapshots are left out of both runs.
One limit showed up: preset textures are procedural nodes, which FBX can't carry, so bake them to images before Unity.

**Reproduce it:** set up as in `bench/bench.py`, then `UPSTREAM_DIR=../upstream-2.3.4 uv run python bench/bench_house.py`.
The house itself lives in `bench/house.py`.

## What's been tested

| Check | Where | Result |
|---|---|---|
| Helpers, error lines, output cap, timeout, `sys.exit` guard | Blender 5.3 (`bpy` wheel), `pytest` | 151 tests pass |
| Full round trip: MCP tool → socket → addon → Blender → back, and reconnecting after a Blender restart | Blender 5.3, `tests/test_e2e_socket.py` | Pass |
| Crate prompt from Claude desktop | Blender 5.2.1 on macOS (Apple Silicon) | One `execute`: 60 tris, check clean, FBX exported, snapshot on the first try |
| v0.2 live: crate grid, collider, lightmap UV, check, 6 Unity prefabs, snapshot | Blender 5.2.1 on macOS, Claude desktop | One `execute`; JPEG snapshot without gizmos; Δ line correct. Found 3 small bugs, fixed in 0.2.1 and confirmed live |
| v0.3 live: `search(skill="unity")`, graph hint, rock scatter with LODs, convex collider, check, prefab export | Blender 5.2.1 on macOS, Claude desktop | Skill and hint worked; found 2 design bugs (copies flagged, 12 duplicate FBX files), fixed in 0.3.1 |
| Live benchmark: crate, rock field, level blockout, 317k-tri optimisation, plus a bpy lookup | Blender 5.2.1 on macOS, Claude desktop | All one call each, 0.05–3.3 s; found 4 issues, fixed in 0.3.2 (see Live benchmark) |
| House: 25 meshes, 8 procedural materials, door animation, check, Unity FBX | Blender 5.2.1 on macOS, Claude desktop; Blender 5.3 in `bench/bench_house.py` | One `execute`, 0.18 s, check clean, 115 KB FBX with the animation; door verified open at frame 30 (−100°) |
| v0.5 generators, palette, bake and atlas, rig and walk, Mixamo-style retarget, `to_unity` | Blender 5.3, `tests/test_v05_bpy.py` | Retarget reproduces the source motion exactly across different sizes and bone rolls, and works through an FBX round trip; the live bugs below have regression tests |
| v0.5 live: village + rigged character + Unity export in one call; textured house baked to one atlas; contact sheet | Blender 5.2.1 on macOS, Claude desktop | 0.45 s, ~870 tokens sent, ~390 back; found 5 bugs (see "From nothing to Unity"), all fixed and re-run |
| Same prompt from Claude Code | Blender 5.2.1 on macOS | Worked; before the v0.2 snapshot fix it took 7 calls because of empty screenshots |
| Token use against upstream 2.3.4 | `bench/bench.py`, Blender 5.3 | 93% fewer tokens, 4 calls instead of 9 (v0.3, with the skill list) |
| Unity import: `to_unity` output, the import script, Humanoid avatar, clips | Unity 6000.3 on macOS, batch mode | Script compiles with no warnings; avatar valid; Walk and Idle loop, Jump doesn't; root-motion walk 0.87 m/s; Footstep events at 0.33 s and 1.00 s. Found 2 bugs (auto-mapping missed the hands, clips took the scene length), fixed in 0.9.0 |
| Automatic weights on a smooth, artist-made character (CesiumMan, 4.7k tris, A-pose) | Blender `bpy` | Elbows and knees bend without collapsing; found that A-pose arms got bones 0.3 m above the arms, fixed in 0.9.0 |
| Mocap from video | Blender `bpy`, MediaPipe 1.2.3 | A 5 s CC jumping-jacks clip: 150/150 frames tracked, the rig's arms and legs match the person frame by frame |
| 1.0 Unity import script: pre-lit, cutout cards, ASTC | Unity 6000.3 batch mode, Android, iOS and macOS targets | `*_Prelit` imports Unlit with the baked shadow, `*_Cards` Standard Cutout, ASTC 6x6/4x4 on Android and iOS, DXT on macOS |
| Geometry Nodes scatter and building | Blender 5.0.1 and 5.2.1 | Same results on both; instances realized and materials intact through FBX and glTF |
| Skills and graph: every helper reachable from a skill, playbooks load, related hints | `tests/test_search.py` | Pass; 9 skills, 62 helpers, 140 links |
| Free assets, addon advisor, photo materials, humanoid auto-rig | Blender 5.3.1 (`bpy`) on Windows 11, `tests/test_v13_bpy.py`; ambientCG and extensions.blender.org live | ambientCG's Wood099 downloaded and wired with the OpenGL normal; UniV 4.0.0 installed into a throwaway Blender profile only after `yes=True`, SHA-256 checked; a photo tiles with its seam no stronger than any two neighbouring pixels; the humanoid auto-rig walks (tested with stand-in rigger scripts) |

Windows: the full suite runs on Windows 11 with Blender 5.3 (`bpy` 5.3.1), and the addon was installed and used live in Blender 5.3.0 from Claude Code.
Not tested yet: Linux desktops, Blender 3.x and 4.x, a real Mixamo download (tested with our own FBX walk), the Sketchfab and Poly Pizza downloads (they need API keys), and `rig.auto(humanoid=True)` on a real SkinTokens run.
Release history is in [CHANGELOG.md](CHANGELOG.md).

## What's next

The full list, in order, is in [ROADMAP.md](ROADMAP.md). First up, all aimed at small studios shipping mobile
games in Unity:

1. **Picture folder to asset pack.** Every picture in a folder goes through Pixal3D overnight and lands in Unity
   game-ready, with a report of what failed.
2. **Live link to Unity.** Save in Blender and the changed assets re-export into the Unity project by themselves.
3. **Unity import check.** Unity reports what it actually imported, and Draco fixes what doesn't match.
4. **Ready-made moves for AI rigs.** Quaternius' free animation library (130+ clips) on `rig.auto` characters.

## Settings

| Setting | Default | Where to change it |
|---|---|---|
| Host and port | `localhost:9876` | Port in the Draco MCP tab; `--host`/`--port` or `BLENDER_HOST`/`BLENDER_PORT` for the server |
| Remote connections | Off | Add-on preferences. Only on a trusted network: scripts run without a password |
| Asset library keys | None | Draco MCP tab or add-on preferences |
| Asset pack folders | None | `draco.assets.add_folder(path)` (saved in `~/.draco-blender-mcp/asset_folders.json`) or `DRACO_ASSET_DIRS` |
| Safety mode | Off | Add-on preferences > Safety. Scripts may write only inside the write folders (`;`-separated) plus temp and `~/.draco-blender-mcp`; other writes, deletes, external programs and background jobs are refused with the reason. Guard rails against accidents, not a sandbox for untrusted code |

## Privacy

No telemetry, no account, no paid tier. Nothing leaves your machine except the asset downloads your scripts ask for,
the extensions.blender.org lookups when your AI searches for or installs an addon, and the AI engines if you agree
to `setup-ai` (which turns AssetFurnace's anonymous install counts off).

## Contributing

```bash
git clone https://github.com/MirHamzaHasan/draco-blender-mcp && cd draco-blender-mcp
uv venv -p 3.13 && uv pip install -e . pytest bpy requests
uv run pytest   # runs the helpers in real Blender and a full socket round trip
```

New helpers live in `src/draco_blender_mcp/addon/draco_blender/draco/`. `search` indexes the first line of each docstring, so keep it short and specific.
Something niche? Ship it as a plugin instead ([plugins/README.md](plugins/README.md)).
What's planned next, in order: [ROADMAP.md](ROADMAP.md).

**Licences.** This repo is MIT. Don't copy code from MCP for Blender 2.4.0 or later (GPL-3.0 since 2.4.0; Draco forked
2.3.4, the last MIT release) or from GPL addons. To use an addon, call its operators when it is installed and say what
to install when it isn't (#89). Re-implement ideas in your own code.

## Credits

Made by [Mir Hamza Hasan](https://github.com/MirHamzaHasan) at [DracoArts](https://dracoarts.com).
Forked from [MCP for Blender](https://github.com/ahujasid/blender-mcp) 2.3.4 by Siddharth Ahuja, its last MIT release; the addon's socket server and asset-library code started there.
MIT licensed, see [LICENSE](LICENSE).
