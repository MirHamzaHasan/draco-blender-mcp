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
- `draco.mesh.lightmap_uv(obj)` adds the second UV map Unity uses for baked lighting
  (or tick "Generate Lightmap UVs" in the import settings instead).

## Export

- One prop: `draco.export.unity_fbx("<UnityProject>/Assets/Models/SM_Crate.fbx", [obj])`.
- A whole set: `draco.export.unity_prefab_set("<UnityProject>/Assets/Models")` writes one FBX per
  mesh, at the origin, with its LODs and collider. Scattered linked copies are skipped: place those
  as prefab instances in Unity.
- Every object to its own file, no grouping: `draco.export.each_unity_fbx(folder)`.
- Settings used: FBX, -Z forward, Y up, scale "FBX All", apply transform, no leaf bones,
  modifiers applied. These import upright at scale 1 with no rotation fix-ups.
- Animated: `unity_fbx(path, [rig, mesh], animations=True)`.
- Web or other engines: `draco.export.glb(path, draco_compression=True)`.

## In Unity

Model import: Scale Factor 1, Convert Units on, Read/Write off for static props, Mesh
Compression medium on mobile. Materials: extract them or remap to URP/Lit.
