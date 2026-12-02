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

Other generators are config, saved between sessions:
`draco.gen.use("trellis", kind="command", command=["python", "/path/run.py", "{image}", "{out}"], ext="glb")`.
Placeholders: `{image}`, `{out}` (file to write), `{outdir}` (folder; the newest mesh in it is taken),
and `{front}`, `{side}`... for `image_to_3d(views={"front": a, "side": b})`. HTTP generators get
`{"image": base64, "views": {...}, **payload}` and must answer with the model file.
`draco.gen.generators()` lists them, `*` marks the active one. Generated meshes are dense and messy:
follow with `draco.mesh.repair`, `remesh` or `scan_cleanup`.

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
