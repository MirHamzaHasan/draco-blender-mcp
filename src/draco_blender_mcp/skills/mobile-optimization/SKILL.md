---
name: mobile-optimization
description: Making assets cheap on phones - triangle budgets, draw calls and materials, LOD ratios, texture sizes, and the check-fix-check loop.
---

# Mobile optimisation

## Budgets (mid-range phone)

| Asset | Triangles | Materials | Texture |
|---|---|---|---|
| Small prop | 100–500 | 1 | 256–512 |
| Hero prop / vehicle | 1.5k–5k | 1–2 | 1024 |
| Character | 3k–10k | 1–2 | 1024–2048 |
| Whole visible scene | 100k–300k | as few as possible | atlas where you can |

## The loop

```python
print(draco.check.report(max_tris=500))   # what's wrong
print(draco.check.fix(max_tris=500))      # transforms, cleanup, decimate, missing UVs
print(draco.check.report(max_tris=500))   # confirm
```

`fix` skips colliders. It decimates to the budget, so check the silhouette with a snapshot after.
For one mesh: `draco.mesh.decimate(obj, target_tris=400)` (it bakes Subdivision and other modifiers
first, or do that yourself with `draco.mesh.bake_modifiers(obj)`); `draco.mesh.triangulate(obj)` locks the
triangulation so shading matches in the engine.

## Budget report for the team

`draco.check.asset_report("/out/costs.html")` (or `.csv`) lists every asset, linked copies grouped: tris,
verts, materials, draw calls and texture memory per asset, with a totals row that counts shared textures
once. Texture memory is uncompressed RGBA8 with mipmaps; ASTC/ETC2 on the phone is 4-8x smaller.

## Fewer draw calls

- One material per prop; share materials between props.
- Many props, one material: `draco.mat.atlas(objs, name="Props")` bakes them onto one texture, or
  `draco.mat.to_palette(objs)` turns them into flat colours on the shared palette (the cheapest option).
- `draco.mat.count(obj)` gives the draw calls an object costs.
- No real-time lights for static scenery: `draco.mat.atlas(objs, name="Level", maps=("lighting",))` bakes the light and
  shadows into one texture that Unity renders unlit (materials skill).
- Linked copies (`draco.scene.grid`, `scatter`) let Unity batch identical meshes.
- Merge static clutter that never moves into one mesh per area.

## Shading with no textures

`draco.mat.vertex_ao(objs, distance=1.5)` bakes ambient occlusion from the whole scene (contact shadows on the
ground, dark corners) times a bottom-dark height gradient into a colour attribute `AO`, and multiplies it into each
material's Base Color. Flat colour + vertex AO reads as solid form with no lights and no textures, the cheapest
mobile look. Detail is only as fine as the mesh: subdivide big flat faces first or the shading smears. In Unity
the colours arrive as mesh vertex colours; use a shader that multiplies them (URP Simple Lit does not).

## LODs

`draco.mesh.lod(obj, ratios=(1, 0.5, 0.25))` for anything seen from far away; tiny props need
no LODs. In Unity set the LOD Group cut-offs around 50%, 20%, 5% screen height.

## Textures

Power-of-two sizes. Roughness and metallic can share channels of one image; skip normal maps on
small props. Bake detail instead of modelling it (see the modeling skill).

Compression per platform is set for you: the Draco import script gives every texture under `Assets/Draco` an
Android and iOS override, ASTC 6x6, or 4x4 for normal maps and `T_FX_` sprite sheets, capped at 1024 px. Unity
encodes them when you switch to or build that platform. Desktop keeps Unity's default (DXT/BC). `T_Palette` stays
uncompressed everywhere so flat colours don't shift. Raise a texture's quality in its importer if 6x6 blurs it.
