"""Exports with engine presets (Unity first)."""

import os

import bpy

from ._runtime import quiet


def _select(objs):
    bpy.ops.object.select_all(action="DESELECT")
    names = []
    for o in objs:
        for c in [o, *o.children_recursive]:
            c.select_set(True)
            if c.name not in names:
                names.append(c.name)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]
    return names


def _resolve(objects):
    if objects is None:
        return list(bpy.context.selected_objects) or [o for o in bpy.context.scene.objects if o.parent is None]
    return [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]


def unity_fbx(path, objects=None, apply_modifiers=True, animations=False):
    """Export FBX for Unity: Y-up/-Z forward, scale 1, no leaf bones. objects=None uses selection."""
    objs = _resolve(objects)
    names = _select(objs)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with quiet():
        bpy.ops.export_scene.fbx(
            filepath=path,
            use_selection=True,
            apply_scale_options="FBX_SCALE_ALL",
            apply_unit_scale=True,
            axis_forward="-Z",
            axis_up="Y",
            bake_space_transform=True,
            use_mesh_modifiers=apply_modifiers,
            mesh_smooth_type="FACE",
            add_leaf_bones=False,
            bake_anim=animations,
            path_mode="COPY",
            embed_textures=False,
        )
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB)"


def glb(path, objects=None, apply_modifiers=True, draco_compression=False):
    """Export GLB (glTF binary) with materials; optional Draco mesh compression for web/WebGL."""
    objs = _resolve(objects)
    names = _select(objs)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with quiet():
        bpy.ops.export_scene.gltf(
            filepath=path,
            export_format="GLB",
            use_selection=True,
            export_apply=apply_modifiers,
            export_draco_mesh_compression_enable=draco_compression,
        )
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB)"


def each_unity_fbx(folder, objects=None):
    """Export every object to its own FBX in folder (one prefab per file). Returns paths."""
    out = []
    for o in _resolve(objects):
        out.append(unity_fbx(os.path.join(folder, f"{o.name}.fbx"), [o]))
    return out


def unity_prefab_set(folder, objects=None):
    """One FBX per prop for Unity, at the origin; X_LOD0..X_LODn and X_Collider share X.fbx; linked copies export once."""
    import re

    objs = _resolve(objects) if objects is not None else [o for o in bpy.context.scene.objects if o.type == "MESH"]
    seen_meshes = set()
    groups = {}
    for o in objs:
        if o.parent is not None and o.parent in objs:
            continue  # children (colliders) travel with their parent
        if o.data in seen_meshes:
            continue  # a linked copy: placement only, the prefab is already exported
        seen_meshes.add(o.data)
        key = re.sub(r"(?:_(?:LOD\d+|Collider))+$", "", o.name)
        groups.setdefault(key, []).append(o)
    out, skipped = [], len(objs) - sum(len(v) for v in groups.values())
    for key, members in sorted(groups.items()):
        root = min(members, key=lambda m: m.name)
        offset = root.location.copy()
        moved = [m for m in members if m.parent is None]
        for m in moved:
            m.location -= offset
        try:
            out.append(unity_fbx(os.path.join(folder, f"{key}.fbx"), members))
        finally:
            for m in moved:
                m.location += offset
    if skipped:
        out.append(f"({skipped} linked copies/children not exported separately)")
    return out
