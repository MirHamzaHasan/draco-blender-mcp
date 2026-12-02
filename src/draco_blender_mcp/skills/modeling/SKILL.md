---
name: modeling
description: Game props from primitives and bmesh - blockout, inset and bevel detail, modifiers, cleanup, decimation and remeshing of imported or scanned meshes.
---

# Modeling game props

## Build order

1. Blockout at real size with primitives, named for the game (`SM_Crate`, `SM_Barrel`).
2. Add detail cheaply: inset and extrude faces, bevel edges, a few support loops. Silhouette first;
   small detail goes into the normal map, not the mesh.
3. `draco.mesh.cleanup(obj)` (merge by distance, loose verts, normals).
4. `draco.mesh.origin_to_bottom(obj)` so it sits on the floor in the engine.
5. UVs: primitives have them; scripted meshes need `smart_project` (see below).

## Building to a reference

`draco.ref.load(path, view="front", height=1.8)` puts a photo or concept art in the scene at real size, standing
on the ground. Load a front and a side view, then build in the matching orthographic views: references show only
in axis-aligned views, so perspective snapshots stay clean. `view="camera"` puts it behind the scene camera.

`draco.ref.score()` returns `outline match 71% (front): model 12% too wide` for every reference, from silhouettes
computed in numpy: no screenshot, a few tokens. Refine until each view passes 90%, then check once with
`draco.snap.compare()`. It reads the foreground from transparency, or from the colour that differs from the image
border: cut-outs and plain backgrounds score reliably, busy photos do not (cut the subject out first).
Line sketches work too: a closed pen outline on plain paper counts as the shape it encloses, so a quick front
and side drawing is enough to fit to.

Build the parts yourself, then `draco.ref.fit()` fixes proportions: it wraps the model in a 3x3x3 lattice and
moves the points to maximise the outline match against every reference at once (about 4 s, topology
unchanged); each extra view pins another axis, so front + side beats front alone. The
result is a live `DracoFit` lattice modifier; bake it with `draco.mesh.bake_modifiers(obj)`. Meant for blockouts
(up to ~1k tris); fit a decimated copy of dense meshes.

## Logos, text and traced images

`draco.make.logo("logo.svg", size=2.0)` turns an SVG into one extruded, bevelled, triangulated mesh: SVG
colours kept as materials, holes kept, standing up facing -Y, exactly `size` m wide, origin at the bottom.
`logo(text="Draco", font="/path/font.ttf")` does the same for text. `logo(image="badge.png")` traces a PNG:
its transparency, or a dark shape on a light background, at up to 256 px; `detail=2` traces looser for
fewer triangles. `depth=` and `bevel=` are in metres.

## Exact sizes

`draco.mesh.set_size(obj, 123.4, 56.7, 8.9, unit="mm")` makes a mesh exactly that big along its own axes
and bakes the scale in (`uniform=True` with one size keeps proportions). `draco.scene.measure(unit="mm",
digits=2)` reports size, surface area and volume per mesh; open meshes get no volume. Units: mm, cm, m,
in, ft. Blender works in metres, so 1 mm is 0.001.

## 3D printing

Model in metres at real size (`set_size(..., unit="mm")`), then `print(draco.check.printable(obj, min_wall=0.8))`:
watertight or not, volume, walls thinner than `min_wall` mm with the thinnest, and overhang area past 45 deg
(the bed face is skipped). `draco.mesh.hollow(obj, wall=2)` leaves a 2 mm shell (add a drain hole for resin).
Export `draco.export.threemf("part.3mf", objs)` (millimetres, placement kept) or `draco.export.stl(path)`
(numbers in mm, what slicers expect).

## Science and maths

`draco.make.molecule("caffeine.pdb")` gives a ball-and-stick model, 1 Å = 1 m (`scale=`), with CPK colours and one
object with a material per element. Bonds come from CONECT records plus covalent distances, so proteins get
their backbone. Only the first model and first alternate location are read. `obj["draco_formula"]` and
`obj["draco_bonds"]` hold the counts to check. `draco.make.surface("sin(r) / (r + 0.5)", size=20)` plots z = f(x, y)
with numpy names, where `r` is the distance from the centre.

## Hard surface (sci-fi props, vehicles)

```python
draco.mesh.panels(obj, margin=0.06, min_area=0.5)   # V-groove panel line inside each big face
draco.mesh.cut(obj, cutter)                          # live boolean; move the cutter, it's a wire child
draco.mesh.hard_surface(obj, bevel=0.005)            # bevel edges over 30 deg + weighted normals
```

Order: `panels`, then `cut`s, then `hard_surface` (cuts added later still go under its bevel). Flat faces then
shade exactly flat, also after FBX export, so there are no smears around holes or grooves. Mirror and
array are plain modifiers (`obj.modifiers.new("Mirror", "MIRROR")`); add them before `hard_surface`. For
hand-picked bevels instead of the angle limit, set the bevel modifier's `limit_method = "WEIGHT"` and give
edges the `bevel_weight_edge` attribute.

## bmesh recipes

```python
import bmesh
bm = bmesh.new(); bm.from_mesh(obj.data)
bmesh.ops.inset_individual(bm, faces=bm.faces[:], thickness=0.08, depth=-0.03)   # panelled crate
bmesh.ops.bevel(bm, geom=[e for e in bm.edges], offset=0.02, segments=2, affect="EDGES")
bm.to_mesh(obj.data); bm.free()
```

Modifiers are non-destructive and cheap to tweak: `obj.modifiers.new("Bevel", "BEVEL")`,
`"MIRROR"`, `"ARRAY"`, `"SOLIDIFY"`, `"WEIGHTED_NORMAL"` (fixes shading on bevelled hard surface).
Apply them before export with `draco.mesh.bake_modifiers(obj)`, or let
`draco.export.unity_fbx(..., apply_modifiers=True)` do it.

Booleans (`"BOOLEAN"`, solver `EXACT`) are slow and leave n-gons; triangulate or clean the result,
then check it with `draco.check.report([obj])`.

## UVs

`draco.mesh.unwrap(objs, size=1024)` marks real seams (smart-project charts become seams), unwraps angle-based,
packs, then scales every object to one shared texel density so textures look equally sharp across a set.
`density=512` asks for 512 px/m instead (it says which objects then spill past 0-1).
`draco.mesh.texel_density(objs, size=1024)` reports px per metre per object and the spread.
`draco.check.fix()` smart-projects meshes that have no UVs at all.

## Imported, generated or scanned meshes

They arrive dense, triangulated and often non-manifold. Start with `draco.mesh.repair(obj)`: it applies
scale, merges doubles, removes loose bits and degenerate faces, fills holes and makes normals consistent,
then reports what it did and whether the mesh is watertight (needed for 3D printing and voxel remeshing).
Photogrammetry scans in one call: `draco.mesh.scan_cleanup(scan, target_tris=5000, height=1.7)` scales it
(to the height you give, or centimetres to metres), centres it on the ground, decimates a copy, unwraps it and
bakes the scan's colour and normal onto it. The scan stays hidden for re-baking; exports skip it.

Keep the original, work on a copy:
`low = src.copy(); low.data = src.data.copy()`.

| Goal | Approach |
|---|---|
| Static game prop | `draco.mesh.decimate(low, target_tris=...)`, then `draco.mat.bake_detail(high, low)`: normal + AO maps, cage and ray distance set for you, normal map wired in |
| Hard-surface | Decimate planar: modifier `decimate_type="DISSOLVE"` |
| Watertight solid | `draco.mesh.remesh(obj, target_faces=3000, mode="voxel")` |
| Clean quads (UVs, rigging, sculpt) | `draco.mesh.remesh(obj, target_faces=4000)`: voxel, then QuadriFlow |

Shrinkwrap the low mesh onto the high one to recover the silhouette after remeshing.

## Repeats

Use linked copies (`draco.scene.grid`, `draco.scene.scatter`) so one mesh serves many objects;
`draco.mesh.lod(obj)` for distance versions.
