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
  `draco.assets.polyhaven_texture("Floor", id)`.
- Tiling: Mapping node Scale = surface size (m) ÷ texture size (m). Large-coverage textures for
  walls and floors; small ones repeat visibly.
- Roughness, metallic and normal images must be Non-Color.

## For mobile

Each material slot is a draw call in Unity. Aim for 1 material per prop, 2 at most
(`draco.check.report(max_materials=2)` flags more). Share materials across props, and pack small
props onto one texture atlas when a scene has many of them.

## Checking

Colours only show in Material Preview: `draco.snap.viewport()` switches to it for the capture.
`draco.snap.viewport(768, angle=(30, 70))` looks from front-left at a set yaw and pitch, then restores the view.
Solid view shows `material.diffuse_color`, which `pbr` keeps in sync.
