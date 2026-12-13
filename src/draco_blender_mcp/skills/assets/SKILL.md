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

## Generating a model from an image

When no library has it (faces, animals, creatures, a specific product), generate it locally and free:

```python
draco.gen.use("hunyuan3d")                       # default: Hunyuan3D-2/2.1 api_server.py on 127.0.0.1:8080
job = draco.gen.image_to_3d("/path/dragon.png")  # background job; Blender stays usable
# later calls: job.status(); the model lands in the 'Generated' collection by itself (draco.gen.land() in scripts)
```

`draco.gen.use("assetfurnace")` runs AssetFurnace's Pixal3D (installed in `~/image-to-3dlab`, or set
`ASSETFURNACE_HOME`): about 5 minutes and 6.5 GB of graphics memory for a textured model of ~1M faces, so close
other GPU-heavy apps first. `image_to_3d("front.png", views={"back": b, "right": r, "left": l})` uses its
multi-view build. Its models are hollow: an inner wall sits inside the outer skin, which `to_asset` removes.
If Pixal3D isn't set up, the error says so: ask the user before setting it up (about 10 GB of downloads), and
only on a yes run `draco-blender-mcp setup-ai --only pixal3d --yes` in a terminal. Never download it unasked.

Other generators are config, saved between sessions:
`draco.gen.use("trellis", kind="command", command=["python", "/path/run.py", "{image}", "{out}"], ext="glb")`.
Placeholders: `{image}`, `{out}` (file to write), `{outdir}` (folder; the newest mesh in it is taken),
and `{front}`, `{side}`... for `image_to_3d(views={"front": a, "side": b})`. A list inside `command` is
optional, e.g. `["--back", "{back}"]` is left out when no back view was given. HTTP generators get
`{"image": base64, "views": {...}, **payload}` and must answer with the model file.
`draco.gen.generators()` lists them, `*` marks the active one.

Generated meshes are dense and messy. One call makes a game asset of one:

```python
print(draco.gen.to_asset("GEN_dragon", target_tris=5000, height=1.2, export="//export/dragon.fbx"))
```

It repairs and scales it, deletes inner shells (pieces sealed inside the outer skin, which waste half the
budget and spoil the bake), puts it on the ground, decimates a copy, unwraps it, bakes colour and normal from the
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
