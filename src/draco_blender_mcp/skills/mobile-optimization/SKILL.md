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
- Linked copies (`draco.scene.grid`, `scatter`) let Unity batch identical meshes.
- Merge static clutter that never moves into one mesh per area.

## LODs

`draco.mesh.lod(obj, ratios=(1, 0.5, 0.25))` for anything seen from far away; tiny props need
no LODs. In Unity set the LOD Group cut-offs around 50%, 20%, 5% screen height.

## Textures

Power-of-two sizes. Roughness and metallic can share channels of one image; skip normal maps on
small props. Bake detail instead of modelling it (see the modeling skill).
