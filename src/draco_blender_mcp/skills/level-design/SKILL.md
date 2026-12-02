---
name: level-design
description: Game levels and scenes - player metrics, blockout, modular kits on a grid, scattering props, lighting, cameras and composition.
---

# Level design

## Metrics first

| Thing | Size |
|---|---|
| Player capsule | 1.8 m tall, 0.6 m wide |
| Doorway | 1.2–1.5 m wide, 2.4–3 m tall |
| Corridor | 3–4 m wide |
| Step | 0.2 m rise, 0.3 m run |
| Max jump ledge | ~1 m |
| Cover (crouch / full) | 1.0 m / 2.0 m |
| Grid module | 1 m; kits on 2 m or 4 m |

Keep a 1.8 m capsule named `PlayerScale` in the scene.

## Blockout

- Grey-box the whole level before art: rooms, paths, heights, sightlines.
  One collection per area: `draco.scene.collection("Area_Arena")`, `draco.scene.move_to(obj, "Area_Arena")`.
- Snap positions and sizes to the module. Critical path first, then branches and secrets.
- Landmarks (tall distinct shapes) for navigation. Top view for flow and spacing.

## Modular kits and repeats

- `k = draco.make.kit(grid=2, height=3, wall=0.2)` makes Floor, Wall, Wall_Door, Wall_Window and Post pieces that
  tile with no gaps: floors from their -X-Y corner, walls from a grid point along +X (turn 90° for Y), posts on
  grid points wherever walls meet. Place copies with `o = k["Wall"].copy()` (mesh stays linked) and link them
  to the scene, then `draco.scene.snap(objs, grid=2)` rounds positions to the grid and yaw to 90°.
- Your own pieces: same rule, origin at a corner or bottom-centre so they snap.
- One texture for the whole kit: `draco.mat.trim_sheet(k.values())`, and `draco.mat.decal(wall, "sign.png", point)`
  for signs and dirt (materials skill).
- Whole floor plan in one call: `draco.make.building({"living": (0, 0, 3, 2), "kitchen": (3, 0, 2, 2)}, grid=2)`, rooms
  as (x, y, width, depth) in grid cells. Each wall two rooms share gets a door in its middle. Outside walls
  alternate plain and window, with the front door mid-south. Returns a collection with `draco_doors` and
  `draco_windows` counts. No roof or stairs yet.
- Archviz: `building(rooms, furnish=True)` puts furniture in each room by its name (bed, living/lounge,
  kitchen/dining, office/study, bath); one piece alone with `draco.make.furniture("sofa")`. Render it roofless:
  `draco.render.product(list(col.objects), path, yaw=30, pitch=55)`.
- `draco.scene.grid(piece, rows, cols, spacing=4)` lays out linked copies (one mesh, many objects).
- `draco.scene.scatter(rock, 40, area=(30, 30), seed=7, min_distance=1.5)` for natural clutter with
  random yaw and scale. Keep gameplay-critical props placed exactly.
- Crowds: `draco.rig.walk(rig)` then `draco.scene.crowd(rig, 500, area=(40, 40), variants=8)`. 8 copies of the rig
  walk at different points in the cycle, and 500 collection instances share them: 0.6 ms a frame against 13 ms for
  500 real rigs. For a game engine, use its GPU instancing instead.

## Geometry Nodes: dense scatter and procedural buildings (Blender 5.0+)

- `draco.nodes.scatter(ground, collection_or_obj, density=0.3, seed=3, scale=(0.8, 1.2))`: a live Geometry Nodes
  modifier puts upright instances with random yaw and size over the faces, `density` per m2, picking at random from a
  collection. Thousands cost little. Exclude the source collection from the view layer, or the originals show too.
- `b = draco.nodes.building(width=10, depth=6, floors=4, floor_height=3, bay=2.5, window=0.6)`: a block with a
  recessed glass window per bay and floor, wall and glass materials on the geometry.
- Tweak either later: `draco.nodes.set_input(b.modifiers[0], "Floors", 6)`. Plain `mod["Socket_2"] = 6` broke in
  Blender 5.2, and set_input works on every 5.x.
- For Unity: `draco.mesh.bake_modifiers(obj)` makes it a real mesh, scattered instances included (or
  `draco.scene.scatter` for linked copies that stay prefab instances).

## Instant props

One line each, low-poly, palette-coloured, origin on the ground; change `seed` for a variant:
`draco.make.house(seed)`, `draco.make.tree(seed, kind="round"|"pine")`, `draco.make.rock(seed, size)`,
`draco.make.crate(seed)`, `draco.make.fence(length)`, `draco.make.vehicle(seed)`, `draco.make.character(seed)`.
`draco.make.pack("tree", 20, seed=0)` lays out 20 variants to pick from. Then `scene.scatter` or `scene.grid`
the ones you keep.

## Roads, pipes, cables, rails

`draco.make.sweep(points_or_curve, "road")` sweeps a profile along a path: `"road"` (4 m flat strip),
`"pipe"`, `"cable"`, `"rail"`, or your own `[(x, y), ...]` cross-section (first point = last point for a
closed one). A list of points is smoothed through every point; a curve object is used as drawn, cyclic
ones close. One ring per metre (`step=`). U runs across the profile and V along the path in profile
widths, so a road texture tiles every 4 m without stretching on the bends. Paths stay upright to world Z.

## Terrain

`draco.make.terrain(size=100, height=20, resolution=129, seed=0, erosion=30)` builds a noise landscape
with thermal erosion and UVs. `draco.export.heightmap(obj, "h.raw", resolution=129)` raycasts any terrain
mesh into a 16-bit grid and returns the Unity settings (Terrain > Import Raw: Depth 16, Byte Order Windows,
the printed size). Resolution must be 2^n+1 for Unity. A `.png` path writes 16-bit grayscale for other
engines (row order not checked in Unreal yet).

Grass: `draco.make.hair_cards(ground, count=2000, length=0.3, width=0.06, droop=0.05, color=(0.2, 0.45, 0.1),
name="Grass")`, alpha cards that are cutout in Unity (characters skill). Each card is 2 quads per segment and side, so
keep `count` × `segments` in your tri budget.

## Real places from OpenStreetMap

Export an area at openstreetmap.org (Export > .osm file), then `draco.make.osm("map.osm")`: buildings extruded to
their `height` tag or `building:levels` x 3 m (`default_height=6` otherwise), roads as asphalt `sweep` strips sized by
type. Metres around the data's centre, +Y north. Good for a few city blocks; bigger areas drift (flat projection).

## Destruction

`chunks = draco.mesh.fracture(crate, pieces=10, seed=0)` cuts any mesh into convex Voronoi chunks that add up to the
original. Cut faces get an `_Inside` material, each chunk's origin is at its centre, and the original is hidden. Then:
- Baked fall (cutscenes, cheap mobile): `draco.physics.drop(chunks, frames=72)` simulates rigid bodies onto z=0 from
  the current frame and bakes keyframes. Export with `unity_fbx(path, chunks, animations=True)`.
- Live in Unity: `draco.physics.rigidbody(chunks, mass=1)`, then export. With `draco.export.unity_setup(project)`
  each chunk imports with a Rigidbody and a convex MeshCollider. Keep it to about 20 chunks on phones.

## Lighting and camera

- Poly Haven HDRI for ambient light (`draco.assets.polyhaven(id, "hdris")`), strength 0.5–1.5,
  plus a sun for shape and shadows.
- Products: key, fill at lower power, rim behind. Interiors: area lights in windows plus emissive
  practicals.
- Camera: 35–50 mm natural, 85 mm+ product shots, 24 mm or wider for interiors. Foreground,
  midground, background; rule of thirds.

## Check

`draco.scene.stats()` for totals, `draco.snap.viewport()` for a look, `draco.check.report()` before
exporting the kit with the unity-export skill.

`draco.scene.relations()` answers "what sits on what" from the geometry, cheaper and more exact than a
screenshot: `Crate rests on Floor`, `Pipe overlaps Wall by 0.400 m`, `Core is inside Shell`, `Lamp floats 2.35 m
above z=0`, `Ball touches Side`. Use it after scattering or placing props: anything floating or sunk too deep is
a placement bug. `objects=[...]` limits it, `tol=` is the contact distance (2 mm).
