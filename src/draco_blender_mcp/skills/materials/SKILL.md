---
name: materials
description: PBR materials that survive Blender versions - believable values, texture sets from a folder or Poly Haven, Non-Color maps, tiling, and mobile-friendly material counts.
---

# Materials

## Quick PBR

`m = draco.mat.pbr("Wood", (0.45, 0.28, 0.14), roughness=0.75)` then `draco.mat.assign(obj, m)`.
`pbr` creates or updates by name, so re-running a script doesn't pile up duplicates.

| Material | Base colour (linear) | Metallic | Roughness |
|---|---|---|---|
| Painted wall | 0.5–0.7 grey | 0 | 0.8–0.9 |
| Varnished wood | textured | 0 | 0.3–0.5 |
| Plastic | any | 0 | 0.3–0.6 |
| Polished metal | 0.9 | 1 | 0.05–0.2 |
| Rubber | 0.02–0.05 | 0 | 0.8 |
| Glass | white | 0 | 0, Transmission 1, IOR 1.45 |

Keep base colours between ~0.02 and 0.9: nothing real is pure black or white.
Emission: `draco.mat.pbr("Lamp", (1, 0.9, 0.7), emission=(1, 0.8, 0.5), strength=5)`.

## Material library (across projects)

`draco.mat.save_to_library([m1, "M_Brick"])` writes each material to `~/.draco-blender-mcp/materials/<name>.blend`,
marked as an asset (`folder=` for a team share). In any later project, `m = draco.mat.from_library("M_Brick")`
appends it (or reuses the copy already in the file), and `draco.mat.from_library()` lists what's saved. To drag them
from the Asset Browser, add the folder under Preferences > File Paths > Asset Libraries. Image textures are stored
as absolute paths: pack them (`bpy.ops.file.pack_all()`) before saving if the library moves to another machine.

## Procedural presets (no image files)

`draco.mat.preset("Walls", "brick")` builds a textured material from Blender's own texture nodes:
`brick`, `roof_tiles`, `wood`, `plaster`, `stone`, `grass`, `metal`, `glass`.
`scale=` changes the pattern size, `colors=` swaps the palette. They're mapped in Object space, so
they read well on blockouts without UVs; bake them to images before exporting to Unity, since FBX
carries no procedural nodes.

## Textures

- A folder with `*_basecolor`, `*_roughness`, `*_metallic`, `*_normal(_gl)` files:
  `draco.mat.from_folder(path, "Brick", obj=wall)` wires them all, Non-Color where needed.
- One map at a time: `draco.mat.image_texture(m, path, "Roughness", non_color=True)`;
  `input_name="Normal"` adds the Normal Map node.
- Poly Haven sets: `draco.assets.polyhaven(id, "textures")` then
  `draco.assets.polyhaven_texture("Floor", id)`. ambientCG sets: `draco.assets.ambientcg("Bricks097", obj=wall)`.
- From one photo of a surface (a wall, ground, bark, fabric): `draco.mat.from_photo("wall.jpg", obj=wall)` makes
  it tile with no seam, evens out the lighting, and builds normal, roughness, AO and height maps from the picture
  (no AI, no download). `strength=` scales the bumps. Photograph straight on, in soft light, without shadows.
- Folders with both OpenGL and DirectX normals: `from_folder` takes the OpenGL one (Blender's).
- Tiling: Mapping node Scale = surface size (m) ÷ texture size (m). Large-coverage textures for
  walls and floors; small ones repeat visibly.
- Roughness, metallic and normal images must be Non-Color.

## Baking for Unity

Procedural nodes and several materials per object don't survive FBX. Bake them:

- `draco.mat.bake(obj, size=1024, maps=("color", "roughness", "normal"))` writes `T_<name>_BaseColor.png`
  (and the other maps), gives the object a fresh non-overlapping UV layout and one `M_<name>` material.
- `draco.mat.atlas([a, b, c], name="Village", size=2048)` does the same for many objects into one shared
  texture and one material, so Unity can batch them.
- More maps: `"ao"` (ambient occlusion), `"curvature"` (edges white, creases dark, flat 0.5; for edge wear masks)
  are written as files only. `"lighting"` bakes the scene's lights and shadows into the texture (pre-lit): the
  material becomes `M_<name>_Prelit`, shows as emission in Blender, and the Unity import script makes it Unlit, so a
  static scene costs no real-time lights on mobile. `draco.mat.atlas(level_objs, name="Level", maps=("lighting",))`
  for a whole level; light it first, and re-bake when it changes.
- Textures land next to the .blend (or a temp `textures` folder until it's saved); pass `folder=` to choose.
- Texel density: an atlas shares its pixels, so fine patterns (real-size bricks) turn into stripes. Use a
  bigger pattern (`preset("Walls", "brick", scale=0.4)`), bake big surfaces on their own, or raise `size`.
- Glass and metal keep their colour: colour and roughness are baked straight from the material inputs.

## Palette style (one material for a whole game)

- `draco.mat.palette()` is a 256px texture of flat colours (`T_Palette.png`) and one material, `M_Palette`.
- `draco.mat.paint(obj, "brick")` colours an object, `faces=[...]` part of it. Names: white, light, stone,
  dark, wood, dark_wood, brick, roof, sand, yellow, orange, grass, leaf, water, sky, pink, skin, blue, red,
  purple; any RGB tuple adds a new swatch (64 max).
- `draco.mat.to_palette(objs)` converts existing objects, keeping each face's material colour.
- Every `draco.make.*` prop already uses it.

## Projecting a photo or concept art

`draco.mat.project(blockout, "front.jpg", camera=cam, size=1024)` paints the picture onto the mesh as the camera
sees it and bakes it into the object's own texture (`T_<Name>_BaseColor.png`, one material, fresh UVs). Line the camera
up with the picture first: same lens, the render resolution follows the image. Faces the camera can't see keep their
colour; project again from another camera for the other sides (each run re-bakes what is on the mesh now).
Perspective cameras only.

## Trim sheets and decals (one texture for a kit)

- `draco.mat.trim_sheet(objs, tile=2.0)` paints `T_Trim.png`: one horizontal strip per material on the objects
  (its colour, darker trim at the strip edges) and box-maps every face into its strip. U repeats every `tile` m along
  the surface, the face's height fills the strip. Every object ends up on `M_Trim`: one texture and one draw call
  for a whole `draco.make.kit()` or `building()`. Returns `{material: (v_min, v_max)}`. Paint over the PNG for real
  detail and keep the strips where they are.
- `draco.mat.decal(wall, "sign.png", point, size=0.5)` sticks a PNG with alpha on the surface nearest `point`, 2 mm
  out, facing out, upright on walls, parented to the wall. One material per image.

## Toon and outlines

`draco.mat.toon([hero, crate], steps=3, outline=0.02)` gives cel shading in EEVEE (`steps` flat light bands; Cycles
and the exporters keep the normal Principled material) and an inverted-hull outline: a child `<name>_Outline` object
`outline` m thick, faces reversed, black `M_Outline`. On a rigged mesh it keeps the Armature modifier, so it bends with
the rig. Exported with the model, the outline shows in Unity with any shader, since it only needs backface culling
(on by default). For cel bands in Unity, put the model on a toon shader there. Running it again replaces the hulls;
`outline=0` gives cel shading only.

## For mobile

Each material slot is a draw call in Unity. Aim for 1 material per prop, 2 at most
(`draco.check.report(max_materials=2)` flags more). Share materials across props, and pack small
props onto one texture atlas when a scene has many of them (`draco.mat.atlas`), or use the palette.

## Checking

Colours only show in Material Preview: `draco.snap.viewport()` switches to it for the capture.
`draco.snap.viewport(768, angle=(30, 70))` looks from front-left at a set yaw and pitch, then restores the view.
Solid view shows `material.diffuse_color`, which `pbr` keeps in sync.
