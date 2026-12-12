---
name: unity-export
description: Getting assets into Unity right - naming, scale and axes, LOD groups, colliders, lightmap UVs, one FBX per prefab, and the pre-export check.
---

# Unity export

## Before export

1. `draco.mesh.apply_transforms(obj)`: rotation and scale applied, so Unity imports at scale 1.
2. `draco.mesh.origin_to_bottom(obj)`: pivot on the floor.
3. `draco.check.report(max_tris=...)`: tri budget, missing UVs, n-gons, unapplied transforms,
   material count. `draco.check.fix()` repairs what it safely can; run `report()` again.

## Naming

`SM_` for static meshes, `SK_` for skinned. LODs `Name_LOD0`, `Name_LOD1`... (Unity builds a LOD
Group from these suffixes). Colliders `Name_Collider` (Unity) or `UCX_Name_00` (Unreal).

## LODs, colliders, lightmaps

- `draco.mesh.lod(obj, ratios=(1, 0.5, 0.25))` makes `_LOD0.._LOD2` copies.
- `draco.mesh.collider(obj)` adds a box collider child; `kind="convex"` for a hull.
  In Unity, use it as a MeshCollider and turn its renderer off.
- `draco.physics.rigidbody(objs, mass)`: the Draco import script adds a Rigidbody and a convex MeshCollider (FBX custom
  property `unity_rigidbody`).
- `draco.mesh.lightmap_uv(obj)` adds the second UV map Unity uses for baked lighting
  (or tick "Generate Lightmap UVs" in the import settings instead).
- Pre-lit instead of Unity lightmapping: `draco.mat.atlas(objs, name="Level", maps=("lighting",))`. Materials named
  `*_Prelit` import as Unlit (URP Unlit when URP is active), lighting already in the texture.

## Straight into a Unity project

`draco.export.to_unity("<UnityProject>")` exports everything (or `objects=[...]`) into
`Assets/Draco/Models`: one FBX per prop, `SK_Name.fbx` plus `SK_Name@Clip.fbx` per animation for each rig,
and the textures once in `Models/Textures`. The first time it also writes
`Assets/Draco/Editor/DracoAssetPostprocessor.cs` (`draco.export.unity_setup(project)` on its own):
Humanoid for `SK_` files (Mixamo bone names mapped explicitly; Loop Time and animation events from each
clip's `.draco.json`, see the animation skill's clip tools), point-filtered uncompressed palette, normal maps flagged, ASTC on
Android and iOS (6x6, 4x4 for normal maps and sprite sheets), no cameras or lights,
medium mesh compression. Bake procedural materials first (materials skill).

VFX: `draco.render.flipbook("<UnityProject>/Assets/Draco/FX/T_FX_Explosion_4x4.png", kind="explosion")` after
`unity_setup`. Any `T_FX_<Name>_<cols>x<rows>.png` under `Assets/Draco` imports clamped with no mipmaps and gets
`M_FX_<Name>.mat` (Sprites/Default, any render pipeline) and an `FX_<Name>.prefab` particle system playing the
sheet. Names with "explosion" burst once every 2 s; others emit steadily. Tune the prefab in Unity.

Level layouts both ways: after `to_unity(project)`, `draco.export.unity_layout(project)` writes
`Assets/Draco/layout.json`. In Unity, Tools > Draco > Apply Layout places each object, with linked copies as
instances of their prefab, or moves the ones already in the scene. Edit there, then Tools > Draco > Save Layout and
`draco.scene.from_unity(project)` in Blender: objects with the same name move, new Unity instances become linked
copies, and anything unknown becomes an empty. Matching is by object name, so don't rename between trips.

## Export

- One prop: `draco.export.unity_fbx("<UnityProject>/Assets/Models/SM_Crate.fbx", [obj])`.
- A whole set: `draco.export.unity_prefab_set("<UnityProject>/Assets/Models")` writes one FBX per
  mesh, at the origin, with its LODs and collider. Scattered linked copies are skipped: place those
  as prefab instances in Unity.
- Every object to its own file, no grouping: `draco.export.each_unity_fbx(folder)`.
- Settings used: FBX, -Z forward, Y up, scale "FBX All", apply transform, no leaf bones,
  modifiers applied. These import upright at scale 1 with no rotation fix-ups.
- Animated: `unity_fbx(path, [rig, mesh], animations=True)`.
- Web: `draco.export.web(folder, name="hero")` writes a Draco-compressed `hero.glb` plus `index.html`, a
  three.js viewer (orbit, plays the first animation). Serve it with `python3 -m http.server -d folder`.
- Godot 4: `draco.export.glb(path)` without Draco; Godot's importer can't read Draco-compressed glTF.
- Apple (AR Quick Look, Vision Pro), Omniverse, film: `draco.export.usd("hero.usdz", objs)`. A `.usdz`
  path packs textures; `.usd`/`.usda`/`.usdc` writes plain USD. Y up, meters, UsdPreviewSurface
  materials, armature and animation included. Check with `usdchecker --arkit file.usdz` if installed.
- Unreal: `draco.export.unreal_fbx(path, objs, collision="box")` adds a `UCX_Name_00` collider to each mesh
  without one ("convex" for a hull, None for none) and exports it beside its mesh, in centimetres at
  scale 1 with face smoothing. Nanite needs nothing special at export: tick it on import.
- Other engines: `draco.export.glb(path, draco_compression=True)`; on Blender 5.2+ `meshopt=True` instead (faster to
  decode in three.js and glTFast), and on 5.3+ `ktx2=True` adds GPU-compressed KTX2 textures (PNG kept as fallback).

## In Unity

Model import: Scale Factor 1, Convert Units on, Read/Write off for static props, Mesh
Compression medium on mobile. Materials: extract them or remap to URP/Lit.
Outlines from `draco.mat.toon(objs)` are `_Outline` meshes: export them with the model, nothing to set up.
`*_Cards` materials (`draco.make.hair_cards`) import as alpha cutout, and `*_Prelit` ones as Unlit.
