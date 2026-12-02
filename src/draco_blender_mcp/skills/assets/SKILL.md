---
name: assets
description: Finding and importing free assets - Poly Haven (CC0), Sketchfab and Poly Pizza - then fixing scale, orientation and ground contact after import.
---

# Assets

## Which library

| Need | Library | Key? |
|---|---|---|
| HDRIs, PBR textures, realistic props (CC0) | `draco.assets.polyhaven_search(query, "models"/"textures"/"hdris")` | No |
| Specific real-world objects | `draco.assets.sketchfab_search(query)` | Free key |
| Stylised low-poly props, great for mobile | `draco.assets.polypizza_search(query)` | Free key |

Libraries must be ticked in the Draco MCP sidebar; keys go there too. Search results are trimmed
to id, name, licence and size or tri count.

Import: `draco.assets.polyhaven(id, "models", "1k")`, `draco.assets.sketchfab(uid, target_size=1.0)`,
`draco.assets.polypizza(id, target_size=1.0)` (the last two scale the model to `target_size` metres).

## Building from a picture

Nothing to install: look at the picture, plan the parts, build them with `execute`, then close the gap with the
reference loop (modeling skill): `draco.ref.load(path, view)`, `draco.snap.compare()`, `draco.ref.score()`,
`draco.ref.fit()` until the outline match passes about 90%.

## Downloaded, scanned or imported meshes

They are usually dense and messy. One call makes a game asset of one:

```python
print(draco.mesh.to_asset("dragon", target_tris=5000, height=1.2, export="//export/dragon.fbx"))
```

It repairs and scales it, puts it on the ground, decimates a copy, unwraps it, bakes colour and normal from the
original, builds `_LOD0..2` and a box collider (`collider="convex"` or `None`), runs `draco.check.report` and
optionally exports the Unity FBX. The dense original stays hidden for re-baking.

## Licences

Poly Haven is CC0. Sketchfab and Poly Pizza vary: CC-BY needs credit in your game, some are
non-commercial. Check the licence field before shipping a model in a paid game.

## After every import

- Scale to real size from the bounding box, not by eye.
- Put it on the ground: `draco.mesh.origin_to_bottom(obj)` then `obj.location.z = 0`.
- Face it the right way; downloads face -Y or +Y at random.
- Check tris and materials: `draco.check.report([obj])`; decimate if it blows the budget
  (see mobile-optimization).

Match the style: don't mix low-poly Poly Pizza props with photoreal scans in one scene.
