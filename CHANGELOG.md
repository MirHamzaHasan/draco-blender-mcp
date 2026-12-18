# Changelog

Each release lists what changed and how it was tested.

## Unreleased

Free asset sources, an addon advisor, photo materials and Unity Humanoids from the AI auto-rig. Tested in Blender
5.3.1 (bpy) with fake downloads and a throwaway Blender profile; ambientCG and extensions.blender.org checked live.

- `draco.gen.image_to_3d(..., generator="assetfurnace_hero")`: a game-ready character in one background job.
  Pixal3D builds the model (front, or front and back), then AssetFurnace's Finish (`retopo_repaint.py`) shrinks it
  with Pixal3D's own clean-up to 22k faces, keeps the pictures' real pixels where they can see (Pixel Match),
  bakes a normal map and caps the maps at 2048; the finished model lands by itself. Shrinking Pixal3D's raw
  mesh in Blender (`to_asset`, decimate or voxel remesh plus bake) tore its UVs, holed its texture and shredded
  thin cloth on a real hero; Finish did not. The Apple-only repaint stage is skipped. Finish bakes in a Blender
  it starts itself: a Microsoft Store Blender can't be started that way (WinError 5), so the job passes a regular
  install (`ASSETFURNACE_BLENDER`, then Program Files, then PATH).
- `draco.assets.ambientcg_search` / `ambientcg(id, "1K", obj=)`: ambientCG's CC0 materials, no key. Only the maps
  at the zip's top level are written (no .blend or .usdc, nothing outside the folder), into
  `~/.draco-blender-mcp/assets/ambientcg`, so saved files keep their textures and a second call downloads nothing.
- `draco.assets.add_folder` / `local_search` / `local`: packs the user downloads by hand (Kenney, Quaternius, KayKit,
  a Megascans export) become searchable by file and folder name, one hit per model with .glb preferred, and import
  scaled into 'Assets'. `sources()` lists every free source, its licence and how Draco gets it.
- `draco.mat.from_folder` takes the OpenGL normal when a folder also has a DirectX one (ambientCG and Poly Haven
  ship both, and DirectX sorted first, so bumps came out inverted).
- `draco.mat.from_photo(photo)`: one photo of a surface to a tiling material without AI: the edges cross-fade into a
  half-rolled copy one axis at a time (the seam ends up no stronger than any two neighbouring pixels), uneven light
  is divided out, and normal, roughness, AO and height come from the picture's small-scale detail.
- `draco.addons`: `suggest(task)` names free addons for a job from a list of about 30 checked on extensions.blender.org
  for Blender 5.3, with their status and what Draco already does instead. `install(id)` only describes the addon and
  asks; `install(id, yes=True)` downloads it from extensions.blender.org, checks the SHA-256 the site publishes,
  installs it into Blender's own extensions repository and turns it on. Refused in safety mode. Bundled addons are
  only enabled; addons hosted elsewhere get a link.
- `draco.rig.auto(obj, humanoid=True)`: after SkinTokens, AssetFurnace's `name_bones` (an optional step: the rig
  still lands if it finds no person) writes Unity Humanoid names; Draco turns them into Mixamo names (vertex groups
  follow), adds HeadTop_End, records T/A-pose and lands `SK_<name>`, which exports as Humanoid and takes `walk`,
  `run` and the other clips. Job steps can now be `optional`.
- README: a "Free assets and addons" section with the source table, three new rows in the capability table, a
  "What's next" section and [ROADMAP.md](ROADMAP.md). 180 helpers in 21 modules.

Blender 4.4-5.x fixes found by checking the code against the Blender release notes, Windows fixes from the first full
test run on Windows 11, and a version check between the server and the addon.

- Action slots (Blender 4.4+): `ad.action = act` alone leaves no slot assigned when the clip was made on another object
  or imported, so nothing moves and nothing errors. `to_unity` (per-clip FBX), the `clip` tools and
  `render.sprite_sheet(action=)` now assign the slot too, and put back the exact action and slot afterwards. The
  fallback that read `Action.fcurves`, removed in 5.0, is gone. Live in Blender 5.3: a walk borrowed from another rig
  exported as `SK_Hero@SK_Src_Walk.fbx` with 23 moving curves; the plain assignment left the slot empty.
- FBX import goes through one helper: the Python importer while Blender ships it (deprecated in 5.0; the retarget
  results were verified with it), then the C++ `wm.fbx_import` once it is removed. Used by `rig.apply_action`, `gen`
  and `batch`.
- `mesh.hard_surface` works on Blender 3.0-4.0 again (`set_sharp_from_angle` is 4.1+; older versions use auto smooth).
  Poly Haven imports stop setting the deprecated `use_nodes` on 5.0+ (removed in 6.0).
- `export.glb(meshopt=True)` (Blender 5.2+, EXT_meshopt_compression) and `ktx2=True` (5.3+, KHR_texture_basisu with
  the PNG kept as fallback), checked by reading the GLB back.
- `check.report` warns when a 5.0+ file works in Rec.2020 or ACEScg: engines expect Linear Rec.709, so colours shift.
- The server checks the addon's protocol version once per connection and says how to update whichever side is old,
  in the next `execute` reply. The number comes from the addon the server ships, so the two can't drift apart.
- `search` is marked read-only and idempotent and `execute` destructive (MCP tool annotations), so clients can run
  searches in parallel.
- `execute_code` replies also carry `result` (same text as `output`), so clients written for upstream's reply shape,
  such as unity-mcp's Blender Bridge, get the script's output instead of an empty string.
- Safety mode no longer strips `poll()` and `get_rna_type()` from export operators for the rest of the session.
- Windows: `to_unity` and `batch` report paths with `/`; the job, batch and lip-sync tests quote Windows paths and fake
  Rhubarb with a `.cmd` file. 132 tests pass on Windows 11 (`bpy` 5.3.1); `ref.fit`'s 5 s budget took 4.6-5.0 s on a
  laptop.
- Generated models: AssetFurnace's Pixal3D models are hollow, with an inner wall (half the faces) sealed inside the
  outer skin. `repair(inner_shells=True)` deletes pieces sealed inside a bigger piece (ray parity, so normals don't
  matter; a piece inside the bounding box but outside the surface stays); `scan_cleanup` and `gen.to_asset` use it.
  Before, `repair` flipped the wall outwards, the decimator stopped at ~10k of the 5k tris asked for, and the bake
  came out washed out and spiky. `scan_cleanup` now says when the decimator stops short and why.
- `mesh.lod`: the decimator won't collapse edges shared by 3+ faces, so it kept them dense and flattened everything
  else: the generated penguin's LOD1 stopped at 2,781 of 2,499 tris with a pointed head. LOD copies now split those
  edges first and weld back what didn't move: 2,499 and 1,248 tris, both still a penguin. Far LODs can show hairline
  gaps where the split edges were.
- `draco.gen.use("assetfurnace")`: a preset for AssetFurnace's Pixal3D (`~/image-to-3dlab` or `ASSETFURNACE_HOME`),
  with back, right and left views. A list inside a generator's `command` is optional: it is left out unless every
  `{field}` in it was given.
- `draco.rig.auto(obj)`: AI auto-rig for anything that isn't a person, with SkinTokens (VAST-AI-Research, MIT) as
  installed by AssetFurnace's Auto-rig, or `SKINTOKENS_HOME`. A background job: Draco exports the mesh to GLB,
  runs SkinTokens and AssetFurnace's weight clean-up when present, and lands `RIG_<name>` with the mesh skinned to
  it in 'Rigged' (Unity: Generic). The glTF importer's bone-shape "Icosphere" is dropped, or exports would ship it
  as a prop. Generator jobs can now be several commands in a row (`steps`).
- `draco-blender-mcp setup-ai`: sets up the optional AI engines (Pixal3D, SkinTokens) through AssetFurnace's own
  installer and bootstrap scripts. It lists what's ready and what's missing with the download size, then asks; it
  never downloads without a yes (`--yes` when the user already agreed in chat; no one to ask means no download).
  AssetFurnace's anonymous install counts are turned off. When a script needs a missing engine, the error tells the
  AI to ask the user first, and `gen.generators()` marks the preset "not set up".
- README: the token figures agree. The top chart's alt text now describes the chart, and the case study says ~660
  everywhere, as `bench/house_results.json` measured. The benchmark note gives today's size: ~1,110 tokens for the
  two tools and the instructions, ~70 of them from the new annotations.
- Contributing: don't copy code from MCP for Blender 2.4.0+ (GPL-3.0) or from GPL addons; call installed addons. (#89)

## 1.0.0 (2026-12-02)

v1.0: the whole game-art pipeline. Hard-surface modeling, trim sheets and decals, camera projection, AO, curvature
and pre-lit lighting bakes, hair cards, Geometry Nodes scatters and buildings, modular kits, floor plans,
OpenStreetMap cities, cutscene cameras and storyboards, Mantaflow VFX sprite sheets, crowds, toon shading, exports for
Unreal, Godot, the web, USDZ and 3D printing, a Unity import script that handles Humanoid, pre-lit, cutout, VFX and
ASTC on its own, layouts both ways with Unity, batch processing, safety mode, several Blenders at once, and community
plugins. 168 helpers in 20 modules, each one taught by a skill; 10 skills; 124 tests.

- Per-platform texture compression in the Unity import script (v8): textures under `Assets/Draco` get Android and iOS
  overrides, ASTC 6x6, or 4x4 for normal maps and `T_FX_` sprite sheets, capped at 1024 px. The palette stays
  uncompressed. In Unity 6000.3, importing the same project as Android and as iOS loaded ASTC_6x6 and ASTC_4x4
  textures, and macOS loaded DXT1/DXT5. KTX2 for glTF isn't done: it needs toktx or basisu. (#55)
- Geometry Nodes helpers: `draco.nodes.scatter()` (instances from an object or a random pick from a collection, upright,
  random yaw and size, per-m2 density) and `draco.nodes.building()` (a block with a recessed window per bay and
  floor), both live modifiers with named inputs. `draco.nodes.set_input(mod, name, value)` sets those inputs on any
  version: Blender 5.2 moved them from `mod[id]` to `mod.properties.inputs`. `draco.mesh.bake_modifiers` now realizes
  Geometry Nodes instances, so scatters reach FBX. Same results on Blender 5.0.1 and 5.2.1: 48 windows for 10 x 6 m by
  4 floors, 18 m after Floors is set to 6, about 120 instances at 0.3/m2 on 400 m2, and wall and glass materials intact
  through FBX and glTF. Supported on Blender 5.0 and later. (#37)
- Community plugins: a folder with `helpers.py` and/or `SKILL.md` in `~/.draco-blender-mcp/plugins/` (or a
  `DRACO_BLENDER_PLUGINS` path) becomes `draco.<folder>` in Blender and a skill on the server. `search`, the helper
  list in the server instructions and the knowledge graph pick it up. A sample `plugins/stairs` is tested in both: search
  ranks `draco.stairs.straight` first with its skill as the related hint, and Blender loads it and builds a 10-step
  flight. `draco.load_plugins()` reloads without a restart. (#70)
- `draco.make.hair_cards(obj)`: hair, fur or grass as alpha cards, grown from a mesh surface or one per strand of a
  Curves hair object, with a generated strand texture. glTF exports the material as alphaMode MASK, and the Unity import
  script (v7) makes `*_Cards` materials cutout. In Unity 6000.3, grass cards imported as Standard Cutout with the
  texture's alpha and rendered as separate blades (green pixels 6356 opaque vs 3980 cut out). (#39)
- AO, curvature and lighting bakes: `draco.mat.bake` and `atlas` take `maps=("ao", "curvature", "lighting")`. A lighting
  bake gives an `M_<name>_Prelit` material, and the Unity import script (v6) makes it Unlit with the baked texture. In
  Unity 6000.3 a ground and a box baked under a sun imported as Unlit/Texture and showed the box's shadow with no
  lights in the scene. Fixed while testing: Blender adds the bake margin per object, so in an `atlas` one object's
  margin painted over the next object's island (box colours along the ground's edge). Bakes now run without
  Blender's margin and fill it once afterwards, into empty pixels only. (#52)
- `draco.mat.project(obj, image, camera)`: projects a photo or concept art through a camera onto a mesh and bakes it
  into the object's own texture; faces out of view keep their colour. On a subdivided cube, 48 of 96 faces were in
  view, 90% of their baked texels matched the photo within 0.08, and the back faces stayed grey. A render of a
  building projected onto a box blockout shows the door and roof lines in place from a new angle. (#50)
- Trim sheets and decals: `draco.mat.trim_sheet(objs)` puts a whole kit on one material and one strip texture
  (`T_Trim.png`), with every face box-mapped into its material's strip. `draco.mat.decal(obj, png, point)` sticks an
  alpha PNG on the nearest surface. Tested on `make.kit()`: all 5 pieces on `M_Trim`, no UV outside its strip, and
  the decal sits 2 mm off the wall facing out. A rendered `make.building` shows the trim bands and a cut-out decal. (#54)
- Hard-surface helpers: `draco.mesh.panels()` (V-groove panel lines), `draco.mesh.cut(obj, cutter)` (live boolean)
  and `draco.mesh.hard_surface()` (angle bevel with hardened normals plus weighted normals). A panelled cube with
  a cut hole has every corner normal on its big faces equal to the face normal (plain smooth shading is off by
  more than 8 degrees), and still does after an FBX round trip. Rendered side by side: no smear around the hole. (#45)
- Scene layout round trip with Unity: `draco.export.unity_layout(project)` and `draco.scene.from_unity(project)`,
  plus Tools > Draco > Apply Layout / Save Layout in the Unity import script (v5). In Unity 6000.3, 5 rotated,
  scaled and linked props landed where they were in Blender (world vertex bounds within 1 mm). A crate moved and
  turned in Unity, and a rock lifted there, came back into Blender with matching bounds. (#67)
- `draco.make.flag()`: a flag on a pole, skinned to a bone chain, with a seamless looping wave. `draco.export.to_unity`
  now exports rigs without Mixamo bones as Generic, with the clip inside and Loop Time on, instead of forcing a
  Humanoid `SK_`. In Unity 6000.3 the flag imported as Generic with `loopTime=True`, and its tip pose at the end of
  the clip matched the start exactly. (#64)
- Unity import script v4: a `T_FX_<Name>_<cols>x<rows>.png` flipbook dropped under `Assets/Draco` now becomes a
  material and an `FX_<Name>` particle prefab that plays the sheet. In Unity 6000.3, the explosion and fire sheets
  from `draco.render.flipbook` rendered frame by frame through their prefabs. `unity_setup` updates older copies of
  the script. The compile test now checks the script exactly as it's written into the project, escapes included. (#60)
- `draco.render.flipbook(path, kind="fire" | "smoke" | "explosion")`: simulates with Mantaflow, renders the frames
  transparent, crops them to the effect and packs them into a sheet (16 frames of 128 px in about 10 s). Flames take
  their alpha from their brightness, so they show over any background. Everything the sim makes is removed after.
  Tested with Blender 5.2.1 (Mantaflow doesn't run in the `bpy` wheel, so that test needs `BLENDER=<binary>`). (#65)
- `draco.mat.toon(objects, steps=3, outline=0.02)`: cel shading in EEVEE, plus an inverted-hull outline mesh of even
  thickness that follows the rig and renders in Cycles too. Exported to FBX, Unity 6000.3 imports the hull as a
  skinned mesh with a black material, and it draws the outline (657 rim pixels with it, 0 without). (#53)
- `draco.scene.crowd(rig, count=500)`: 8 copies of an animated rig, each offset in the cycle, are shown through 500
  collection instances. Evaluation takes 0.6 ms a frame, against 13 ms for 500 real rigs. In a live Blender 5.2.1, viewport
  playback ran at the same rate with the crowd shown as with it hidden. (#66)
- Safety mode (add-on preferences > Safety): scripts can write only inside the listed write folders, plus temp and
  `~/.draco-blender-mcp`. Anything else (file writes, deletes and renames, saving or exporting with `bpy.ops`, draco
  image and library writes, external programs) is refused with a `PermissionError` that names the allowed folders.
  Tested in Blender 5.2.1 with the preference set. It's a guard against accidents, not a sandbox: ctypes and direct
  `image.save()` aren't intercepted. The delete-confirmation part of the issue isn't done. (#71)
- Material library: `draco.mat.save_to_library(materials)` saves each material as an asset in its own .blend, and
  `draco.mat.from_library(name)` appends it into any file. A material saved from one Blender 5.2 session loaded in a
  fresh factory-startup session with its asset flag and exact values. (#56)
- Archviz: `draco.make.building(rooms, furnish=True)` furnishes rooms by name (bed, living, kitchen, office, bath),
  and `draco.make.furniture(kind)` builds single pieces. A 4-room plan rendered with `render.product(pitch=55)` as a
  furnished dollhouse view, and every piece stays inside its room. (#73)
- `draco.camera.storyboard(shots)`: previz from a shot list. Each `"name:kind"` subject becomes one blockout
  (`draco.make` prop or a grey box), then every shot gets its own framed camera and a cut. A 5-shot board with 4
  subjects rendered to MP4 with every shot on its subjects. (#77)
- `draco.make.building(rooms)`: a plan of rooms on the grid becomes floors, walls, posts, a door per shared wall, a
  front door and windows, built from `draco.make.kit` pieces. A 3-room plan puts its 3 doors in the expected places,
  with a post at every wall end. Overlapping rooms are refused. Roofs and stairs aren't covered yet. (#40)
- Destruction: `draco.mesh.fracture(obj, pieces)` makes convex Voronoi chunks with an inside material,
  `draco.physics.drop(chunks)` bakes a rigid-body fall to keyframes, and `draco.physics.rigidbody(chunks, mass)` tags them
  for Unity. The import script (now v3) adds a Rigidbody and a convex MeshCollider. In Unity 6000.3, the baked
  crate imported with one clip animating all 8 pieces (y 3.38 -> 0.27, as in Blender). The live one imported with 8
  Rigidbodies and convex colliders and fell to the ground under Unity physics. `unity_fbx` now exports custom
  properties. (#38, #63)
- `draco.make.kit(grid=2)` and `draco.scene.snap(objs, grid)`: floor, wall, door, window and post pieces with pivots that
  tile with no gaps. A 3x2 room placed with up to 0.4 m and 20° of error snapped back with zero gaps along every
  wall line. (#44)
- `draco.make.osm(path)`: an OpenStreetMap .osm export becomes buildings at their tagged heights (or levels x 3 m) and
  asphalt roads. Exact footprints, heights and spacing on a test block; meshes closed and facing out even for
  clockwise ways. `draco.render.product` no longer z-fights with flat objects on the floor. (#74)
- `draco.scripts.to_addon(name, path, params)`: a saved script becomes an installable add-on zip with a sidebar panel
  and its params as operator settings. Installed and enabled in a separate Blender 5.2.1 (its own user folder), then
  run with new settings. (#69)
- `draco.render.product(obj, path)`: the model on white (or any `bg`) with one soft key shadow through a temporary Cycles
  shadow catcher. Fill and rim lights cast no shadow, so the background stays clean. (#58)
- 9:16 clips in one call: `aspect="9:16"` on `draco.render.turntable()` and `draco.render.video()` (size = short side).
  Fixed `turntable()` rendering black frames: it read the studio camera's matrix before Blender updated it and
  pinned the camera at the origin. Fixed `draco.camera.sequence` aiming at where an object was before it moved in the
  same script. A new test reads the MP4 back and checks the model is on screen. (#57)
- `draco.render.panorama(path)`: 360 equirectangular PNG from the scene camera through Cycles. Four coloured cubes
  land at the right longitudes, the seam matches, and the scene camera and engine are restored. With
  `draco.export.usd("x.usdz")` that covers a panorama and AR from one scene. (#61)
- `draco.make.molecule(pdb)` and `draco.make.surface(expr)`: ball-and-stick molecules from PDB files (bonds from CONECT plus
  covalent distance, CPK colours, first model and altLoc only) and z = f(x, y) surfaces. A test file with benzene,
  tetrahedral methane, a skipped altLoc atom and a CONECT-only Zn pair gives exactly 17 bonds, with no false H-H bonds. (#76)
- `draco.make.chart(csv)`: a CSV, dict or rows becomes 3D bars per series that grow in turn, with labels. Rendered from a
  4-quarter, 2-series CSV to MP4. Fixed `draco.camera.sequence` framing: it fit the target to the horizontal view, so
  16:9 video cropped wide or tall targets; it now fits the height. (#75)
- `draco.render.pixelate(path, colors=16)`: pixel art from a small render, with hard alpha, a k-means palette shared by the
  whole sheet and a 1 px outline. An 8-frame walk at 32 px came out crisp with 13 colours. (#59)
- `draco.render.glow(path)`: bloom on a transparent PNG whose halo keeps its own alpha (Blender's Glare node leaves it
  at 0, so the glow vanishes on a new background). An emissive orb next to a matte crate, composited by ffmpeg over
  dark and light backgrounds: cyan halo on both, crate untouched. (#62)
- `draco.mat.vertex_ao(objects)`: Cycles AO from the whole scene times a height gradient, baked into vertex colours
  and multiplied into Base Color; exported as COLOR_0 in GLB. A primitives scene with no textures and no lights
  went from flat to readable form in Eevee, with contact shadows on the ground. (#51)
- `draco.make.terrain()` and `draco.export.heightmap(obj, path)`: eroded noise terrain, and any terrain mesh
  as a 16-bit RAW (Unity) or PNG heightmap with the import settings to use. Unity 6000.3 imported the RAW
  through its own Import Raw wizard and matched Blender's heights at 8 points, corners included, within 2 mm. (#43)
- `draco.camera.sequence(shots)` and `draco.render.video(path)`: cutscene cameras with eased dolly, push, orbit,
  rise and static moves plus shake, one camera per shot, markers to cut, shot length from `seconds` or a line of
  dialogue. A 3-shot, 11 s cut rendered to MP4 in Blender 5.2.1 as a background job. Job progress now also
  shows when a helper renders inside `quiet()` (`running 16%, frame 43/264`). (#36)
- 3D printing: `draco.check.printable(obj)` reports watertightness, volume, walls under `min_wall` and overhangs;
  `draco.mesh.hollow(obj, wall=2)`; `draco.export.threemf()` and `stl()` in millimetres. A 30 mm block with a
  0.5 mm fin and a shelf reports the fin (thinnest 0.50 mm) and the shelf's underside; a hollowed 20 mm cube
  measures 3904 mm3 with 2.00 mm walls. lib3mf 2.5 reads the 3MF in strict mode with no warnings, both
  objects manifold and oriented. (#46)
- `draco.make.logo()`: an SVG, a line of text, or a traced PNG becomes one extruded, bevelled, closed mesh,
  exactly `size` wide, with SVG colours as materials. A ring-and-star SVG gives 492 tris; a traced PNG of a ring
  and a holed square gives 416 tris with both holes kept; all are manifold with outward normals. (#42, #48)
- `draco.make.sweep(path, "road")`: roads, pipes, cables, rails or any cross-section along a list of points
  (smoothed) or a curve object. V follows arc length in profile widths: on an S-shaped 52 m road the UV-to-area
  ratio varies by 1.3% across faces and the texture repeats every 4 m. Pipe faces point outward and a
  circle curve closes with no seam gap. (#41)
- `draco.mesh.set_size(obj, 123.4, 56.7, 8.9, unit="mm")` and `draco.scene.measure(unit="mm")`: exact sizes and a
  report of size, area and volume in mm, cm, m, in or ft. A rotated, scaled box set to 123.4 x 56.7 x 8.9 mm
  measures exactly that, with volume and area matching the formula to 0.01. (#47)
- `draco.snap.before()` then `draco.snap.diff()`: one image with the before shot and the same view after the
  edit, changed pixels red inside a box, plus the share of the view that changed. Checked in Blender 5.2.1 by
  moving a tree and stretching a house: both show red, the untouched wall does not. (#68)
- `draco.check.asset_report("costs.html")` (or `.csv`): every asset with tris, verts, materials, draw calls and
  texture memory, linked copies grouped, colliders left out, and a totals row. (#72)
- `draco-blender-mcp batch <recipe> <folder>`: runs `fix-and-export`, `report` or your own `.py` on every model
  in a folder in background Blender, one line per file, exit code 1 on any failure. 100 generated FBX files
  (scaled 1.5x) plus a broken one: 100 ok, 1 reported failed, in 5.9 s with Blender 5.2.1 and 4.8 s with the
  `bpy` wheel. (#27)
- `draco.scene.relations()`: rests on, touches, overlaps (with depth), inside and floating, from BVH trees, so
  the AI can check placement without a screenshot. On a 12-object test scene every relation matches the built
  ground truth, including a pipe 0.400 m into a wall and a cube inside a closed shell. (#33)
- `draco.checkpoint("before roof")` and `draco.rollback("before roof")`: named save points as .blend copies in the
  temp folder. A rollback after deleting, moving, editing vertices and adding objects gives back the same
  fingerprint (names, transforms, vertices, materials); in Blender 5.2.1 the MCP server keeps working after the
  file load. (#32)
- `draco.export.web(folder)`: a Draco-compressed GLB plus `index.html`, a three.js viewer that orbits and plays
  the first animation. A rigged hero loaded and walked in Chrome; the GLB is 29.5 KB against 47 KB raw. The
  unity-export skill now says Godot 4 needs `glb()` without Draco. (#30)
- `draco.export.usd(path)`: USD or, for a `.usdz` path, USDZ with textures packed in. Y up, meters,
  UsdPreviewSurface materials, armature and animation. A house and a walking rigged character both pass
  `usdchecker --arkit`, and SceneKit draws them upright with their materials, the character mid-stride. (#31)
- `draco.export.unreal_fbx(path)`: FBX for Unreal, with a `UCX_` collider per mesh exported beside it,
  centimetres at scale 1 (UnitScaleFactor 100), and face smoothing. A Blender round trip keeps positions,
  sizes and sibling colliders; it has not been imported into Unreal yet (#29 stays open for that).
- Render jobs report progress again: Blender 5.x prints no sample lines in background mode, so jobs now read
  samples and frames from render handlers, and between Cycles' bursty updates they move along Cycles' own
  time estimate. `status()` reads like `running 51%, frame 3/4 (13s)`. In Blender 5.2.1, a 4-frame 720p job
  changed progress at most 1.5 s apart with Cycles (39 updates in 25 s) and 0.5 s apart with Eevee. (#35)
- Fixed: `execute(timeout=)` could never stop `while True: pass`, because Python sends no trace event inside a
  one-line loop. A watchdog thread now raises `TimeoutError` in the script; the check stopped it after 1.0 s in
  Blender 5.2.1. Scripts also run faster without per-line tracing. This hang had kept CI running for hours;
  the CI job now has a 20 minute limit.
- `execute(code, blender="bake")`: drive several Blenders by port or by name (`BLENDER_INSTANCES`), one cached
  socket each. The tool now runs the socket wait in a worker thread, so calls to different Blenders overlap:
  in two Blender 5.2.1 instances, a 4 s job in one and two quick calls in the other finished in 4.08 s, with the quick ones
  back in 0.03 s and 0.10 s. (#34)
- CI ran no tests since 1 December (`uv run` re-synced the venv and dropped pytest); it runs them again.

## 0.9.0 (2026-12-02)

v0.9 Animation: a clip library, mocap from video, faces with lip sync, spring bones, vehicle rigs, planted feet
with root motion, clip tools, and a Unity import that now builds a valid Humanoid avatar.

- Clip library: `draco.rig.run` (loop), `jump`, `attack`, `hit` (start and end at rest) and `death` (ends lying
  down), next to `walk` and `idle`. All six export as `SK_Hero@Clip.fbx`; poses checked live in Blender 5.2.1. (#19)
- `draco.rig.vehicle(car)`: wheels found as round parts on the ground, skinned to Wheel_FL/FR/RL/RR bones; the
  rig's `speed` property spins them (angle = speed x time / radius, exact in the test) and `steer` turns the
  front pair. Quadrupeds and turrets are not covered yet. (#20)
- `draco.face`: `setup(mesh)` adds eyes and a mouth to the head (ray-cast onto the surface, skinned to the Head
  bone) with 11 shape keys; `blink()` keys natural blinks, `look_at(mesh, target)` drives the eyes,
  `expression(mesh, "happy")`. Tested on `make.character` and on a subdivided, auto-weighted version; checked
  live in Blender 5.2.1. (#23)
- `draco.face.lipsync(mesh, wav)`: Rhubarb Lip Sync visemes when installed, otherwise mouth opening from loudness,
  held between changes so silences stay shut. Checked on a macOS `say` voice line (mouth shuts in the pauses) and
  with a stand-in Rhubarb; not yet run against the real Rhubarb binary. (#22)
- `draco.rig.spring(rig, "Tail1")`: spring-bone secondary motion baked to rotation keys. A 4-bone tail on a body
  that runs 2 m and stops trails by 0.9 m, swings past and settles within 2 cm by frame 70. (#24)
- Walk and run rebuilt from foot paths with two-bone leg IK: stance feet slide back at constant speed on the
  ground and the hips ride as high as the planted leg allows. `root_motion=True` moves the Hips forward at the
  matching speed: feet drift 0 mm over every stance, and the exported `@Walk.fbx` carries 1.06 m of travel per
  cycle. In Unity 6000.3 it imports as a looping Humanoid clip with 0.87 m/s average speed. (#25)
- `draco.clip`: `simplify` (walk 1419 -> 330 keys, bone tips move under 3 mm), `loop_check` (and `fix=True`),
  `trim`, and `event(obj, frame, name)` for Unity animation events. `to_unity` writes a `.draco.json` per clip and
  the import script (now v2, older copies are updated) sets Loop Time and events from it; the script compiles
  against Unity 6000.3's editor assemblies. (#26)
- `draco.rig.mocap(rig, video)`: a video of a person becomes a clip on the rig. MediaPipe pose tracking runs in
  a separate Python and the world landmarks are retargeted bone by bone; the lower foot stays on the ground. A
  5-second CC jumping-jacks clip (1920x1080, 150 frames) tracked in every frame and the rig matched the
  person's arm and leg poses frame by frame, in 5 s. (#21)

### Fixed

- Unity Humanoid import: the import script now maps the Mixamo bones explicitly. Unity's auto-mapping took the
  armature node as Hips and missed the hands, so the avatar failed and no clips imported. Checked in Unity
  6000.3 batch mode: avatar valid, Walk/Idle loop, Jump doesn't, Footstep events land at 0.33 s and 1.00 s.
- Each `SK_Name@Clip.fbx` now has its own length; before, every clip took the scene's frame range.
- `draco.rig.humanoid` on A-pose meshes: arm bones are fitted to the arms (shoulder height, elbow, fingertip from
  the vertices) instead of laid level at 0.8 of the height, which left a smooth A-pose character's arms with no arm
  weights. Clips hang the arms by what's left of 72 degrees and bend elbows across the actual arm. Checked on
  CesiumMan (CC BY 4.0): elbows at 100 degrees and a raised knee hold their shape.

## 0.8.0 (2026-12-02)

- `draco.mesh.repair(obj)`: doubles, loose geometry, degenerate faces, holes, flipped normals and unapplied or
  mirrored scale in one call; reports what it fixed, whether the mesh is watertight, and a units hint. (#17)
- `draco.mesh.remesh(obj, target_faces, mode='quad'|'voxel')`: a cracked 5,120-triangle soup becomes 1,356
  faces, 100% quads (target 1,500); voxel size is derived from surface area so both modes land near the target. (#12)
- `draco.mat.bake_detail(high, low)`: selected-to-active normal and AO bake with cage extrusion and ray distance
  from the model size; the normal map is wired into the low-poly material. Checked live in Blender 5.2.1. (#11)
- `draco.mesh.unwrap(objects)` and `texel_density(objects)`: seams marked from charts, angle-based unwrap, box
  packing, and one texel density across objects (a crate, a 2.5x rock and a house end within 10%). (#18)
- `draco.mesh.scan_cleanup(scan, target_tris, height)`: a 20,480-tri centimetre scan placed off-origin and tilted
  becomes a 2,000-tri, 1.7 m asset on the ground at the origin with colour and normal baked from the scan.
  `draco.mat.bake_detail` gains a `color` map. (#16)
- `draco.gen`: `image_to_3d(image, views=)` sends images to a local generator as a background job and lands the
  model in a `Generated` collection by itself. Generators are config (`use`, `generators`): HTTP (Hunyuan3D-2/2.1
  `api_server.py` preset) or any command line with `{image}`/`{out}`/`{outdir}`. Tested with a fake command and a
  fake HTTP server; auto-landing checked live in Blender 5.2.1. Not yet run against a real Hunyuan3D install. (#9)
- `draco.gen.to_asset(obj, target_tris, height, export=)`: generated mesh to game asset in one call (repair,
  scale, decimate, unwrap, colour + normal bake, LODs, collider, check, FBX). A 65k-tri sphere 100 m wide under
  an empty becomes a 1 m, 3,000-tri textured asset with 3 LODs and a collider that passes the check. (#10)
- Sketches as references: a closed line drawing counts as the shape it encloses (thin pen lines are pooled per
  cell before filling). Front and side 1px sketches of a car take a wrong blockout from 49% / 47% to 94% / 96%
  outline match with `draco.ref.fit()`; `draco.gen.image_to_3d(views=...)` sends several views. (#14)
- Fix: `draco.snap.viewport()` framing no longer leaves the user's viewport zoomed and moved.

## 0.7.0 (2026-12-02)

Render studio and background jobs.

- `draco.jobs`: `start(code)` runs long work in a background Blender on a copy of the scene, past the 60 s
  execute limit and without freezing Blender; `status()` with progress, `result(wait=)`, `log()`, `cancel()`,
  `get(name)`. Tested headless (progress, result, cancel, failure, a real render) and live in Blender 5.2.1. (#7)
- `draco.render`: `icon` (transparent or on a colour), `store_shots` (phone, iphone, tablet, landscape),
  `sprite_sheet` (one framing for the whole clip), `turntable` (MP4, optionally as a background job). A temporary
  studio with soft suns and the Standard view transform, restored afterwards. New `rendering` skill. (#6)
- `draco.render.icon_variants(obj, n=10)`: store-icon A/B sets varying angle, background and key-light side,
  PNGs plus a contact sheet; variants that differ only in colour share a render. (#8)

## 0.6.0 (2026-12-02)

Reference matching: build to a picture and measure how close it is.

- `draco.ref.load(path, view='front', height=2.0)`: a reference photo or concept art in the scene (front, back,
  left, right/side, top, or behind the scene camera), sized in metres and standing on the ground. References sit
  in a `References` collection, can't be selected, don't render, and are left out of exports. Tested in bpy 5.0
  (`tests/test_v06_bpy.py`). (#1)
- `draco.snap.compare(view)`: the reference on the left, the model on the right in one image, same orthographic
  view, cropped to the reference rectangle so both panels line up pixel for pixel. Checked live in Blender 5.2.1
  with front and side references. (#2)
- `draco.ref.score(view)`: outline match between the model's silhouette and each reference as a percentage, with a
  hint such as `model 12% too wide`. Silhouettes are rasterised in numpy, so it needs no viewport. (#3)
- `draco.ref.fit()`: fits the model's proportions to the references with a 3x3x3 linear lattice (box fit, then hill
  climbing on silhouette overlap). A deliberately wrong car blockout goes from 61% to 93-99% per view in 4.1 s,
  topology unchanged. Lattices are left out of exports. (#4)
- `draco.shape`: `key`, `slider`, `damage`, `drive`, `summary`. Shape keys survive the Unity FBX with names
  intact (round-trip tested). (#5)
- README: generator lineup, what baking writes, and before/after snapshots of every bug live testing caught.

## 0.5.0 (2026-12-02)

From nothing to Unity in one call.

- `draco.make`: `house`, `tree`, `rock`, `crate`, `fence`, `vehicle`, `character` and `pack`. Low-poly,
  palette-coloured, origin on the ground, deterministic by seed.
- `draco.rig`: `humanoid` (Mixamo-named skeleton fitted to the mesh, skinning with a nearest-bone safety net,
  rigid blocks for blocky models), `walk`, `idle`, and `apply_action` to retarget from an FBX or another rig.
- `draco.mat`: `bake` and `atlas` (procedural or many materials into image textures and one material, colour
  and roughness baked straight from the material inputs), `palette`, `paint`, `to_palette`.
- `draco.snap.sheet`: four views in one image, isolating the selection.
- `draco.export.to_unity` and `unity_setup`: export into a Unity project with a shared Textures folder,
  `SK_Name@Clip.fbx` per animation and an import script (Humanoid, palette filtering, mobile mesh settings).
  `unity_prefab_set` now exports animation on animated props.
- `check.fix` leaves animated and skinned objects' transforms alone; `mesh.bake_modifiers` keeps Armature
  modifiers live.
- New `characters` skill; materials, level-design, unity-export, code-mode and mobile-optimization updated.

Live bugs found and fixed: smeared weights on blocky characters, a rig built around a stale position,
`check.fix` baking an animated pose, glass and metal baking black, a long file list from `to_unity`.

Tested: 43 tests in Blender 5.3 (9 new for 0.5, each live bug included). Live on Blender 5.2.1, macOS:
village + rigged character + Unity export in one call, 0.45 s, ~870 tokens sent.

## 0.4.0 (2026-12-02)

Textures without image files, and a house benchmark.

- `draco.mat.preset(name, kind)`: procedural brick, roof tiles, wood, plaster, stone, grass, metal and glass
  from Blender's own texture nodes (Object-space mapping, bump). `scale=` and `colors=` to adjust.
- `draco.snap.viewport(angle=(yaw, pitch))` looks from a set angle and puts the view back afterwards.
- `bench/bench_house.py`: one textured, animated house built through upstream 2.3.4 and Draco.
  Upstream 10 calls and ~91,300 tokens read; Draco 2 calls and ~4,760 (95% less).
- The materials skill covers presets and angled snapshots.
- README: the house case study, with call-by-call and per-request charts and a GIF of the door.

Tested: 34 tests in Blender 5.3, including every preset and the full house build (check clean, FBX with
the animation, door at −100° on frame 30). Live on Blender 5.2.1, macOS: one `execute`, 0.18 s.

## 0.3.2 (2026-12-02)

Fixes from the live benchmark (Blender 5.2.1, macOS, Claude desktop).

- `search("bpy.ops.…")` returns a compact signature with enum values, and nothing else:
  ~922 → ~169 tokens for `bpy.ops.mesh.bevel`.
- `check.report` reports each mesh once, with a copy count: "SM_Barrel (+20 copies): 2 n-gons".
- `mesh.decimate` bakes existing modifiers first (Subdivision made it miss the budget); new
  `mesh.bake_modifiers`.
- `check.fix` triangulates n-gons, works once per unique mesh, and leaves linked copies' placement alone.
- The prefab-set note now says how many linked copies Unity should place.
- The addon's own server status lines no longer leak into script output.

Tested: 33 tests in Blender 5.3, including the barrel, statue and bevel cases from the live run.

## 0.3.1 (2026-12-02)

Fixes from the first live v0.3 run (rock scatter on Blender 5.2.1, macOS).

- `check.report` no longer flags linked copies for unapplied rotation or scale: on a shared mesh
  that's placement, not a problem. Unique meshes are still checked.
- `export.unity_prefab_set` exports each mesh once, at the origin, with its LODs and collider.
  Scattered copies are no longer written as separate identical FBX files (12 rocks became 12 files);
  the scene is restored after export.

Tested: 31 tests in Blender 5.3, including the scatter case from the live run.

## 0.3.0 (2026-12-02)

Skills and a knowledge graph inside the MCP.

- Eight section skills in `skills/<name>/SKILL.md`: code-mode, modeling, materials, unity-export,
  level-design, assets, mobile-optimization, animation. They replace the upstream guides.
- Only skill names go into the server instructions; `search(skill="unity-export")` returns a whole
  playbook (380–630 tokens) when a task needs it.
- `graph.py` builds a knowledge graph from the source at startup (skills → helpers → helpers →
  Blender operators). `search` adds a "related" line from it; `draco-blender-mcp graph` exports JSON;
  `tools/make_graph_svg.py` draws `assets/graph.svg`.
- Every helper is now named by at least one skill (a test enforces it).

Tested: 30 tests in Blender 5.3. Benchmark: fixed cost 582 → 656 tokens per request for the skill
list, still 93% below upstream overall (~5,950 vs ~83,800 tokens, 4 calls vs 9).

## 0.2.2 (2026-12-02)

- The server reconnects by itself when Blender was restarted. Before, the first call after a restart
  failed with "Connection closed before receiving any data" (seen live on macOS).

Tested: 27 tests in Blender 5.3, including a new one that restarts the addon server between two calls;
it fails without the fix.

## 0.2.1 (2026-12-02)

Fixes from the first live v0.2 run (Blender 5.2.1, macOS, Claude desktop).

- `mesh.lightmap_uv` and `check.fix` no longer leak Blender's unwrap log into replies.
- `check.report` and `check.fix` skip colliders (`_Collider`, `UCX_`, `UBX_`, `USP_`), which don't need UVs.
- Export lines no longer count a collider twice ("2 objects", not "3").

Tested: 26 tests in Blender 5.3; re-run live on macOS after the fix: no unwrap log, collider not flagged, "2 objects".

## 0.2.0 (2026-12-02)

Fewer calls and smaller replies.

- The server instructions list every `draco.*` helper, so most tasks skip `search`.
- Every `execute` reply ends with a Δ line (objects added or removed, face count, materials, mode).
- Blender's operator and exporter log lines are filtered out of replies.
- Results too big for the output cap are summarised (`list of 5000 items, first 5: …`).
- Common errors come with a one-line hint (missing names, wrong context, nothing active).
- `draco.scripts`: `save`, `run`, `list` and `delete` let a long script be reused by name.
- Snapshots: framed with a step of margin, overlays hidden, 384px JPEG by default.
- New helpers: `scene.grid`, `scene.scatter`, `mesh.collider`, `mesh.lightmap_uv`, `mat.from_folder`, `export.unity_prefab_set`.
- `search` returns signatures plus one short guide excerpt (about 60% smaller).
- `draco-blender-mcp stats` sums the local per-call log; `DRACO_MCP_NO_STATS=1` turns it off.
- Published to PyPI as `draco-blender-mcp`.
- Material helpers stop setting `use_nodes` on Blender 5+, ahead of its removal in 6.0.

Tested: 25 tests in Blender 5.3, including a socket round trip. Benchmark against upstream 2.3.4 on four tasks:
9 → 4 calls and ~83,800 → ~5,350 tokens read.

## 0.1.0 (2026-12-02)

First release, forked from MCP for Blender 2.3.4 (MIT).

- Two tools, `search` and `execute`, replace upstream's 15.
- `draco.*` helpers for scenes, meshes, materials, checks, Unity FBX and GLB export, snapshots and the free asset libraries.
- Removed the Premium tier, the paid generators, telemetry, edit recording and the upstream self-updater.
- Snapshots redraw the viewport before capturing (the first version returned empty images).

Tested: Blender 5.3 test suite; live on Blender 5.2.1 (macOS) from Claude desktop and Claude Code.
