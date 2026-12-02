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
        return list(bpy.context.selected_objects) or [o for o in bpy.context.scene.objects if o.parent is None and "draco_ref" not in o and "draco_source" not in o and o.type != "LATTICE"]
    return [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]


def unity_fbx(path, objects=None, apply_modifiers=True, animations=False, path_mode="COPY"):
    """Export FBX for Unity: Y-up/-Z forward, scale 1, no leaf bones. objects=None uses selection."""
    objs = _resolve(objects)
    names = _select(objs)
    # Blender's "apply transform" is experimental with armatures; rigs keep the plain axis conversion
    rigged = any(bpy.data.objects[n].type == "ARMATURE" for n in names)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with quiet():
        bpy.ops.export_scene.fbx(
            filepath=path,
            use_selection=True,
            apply_scale_options="FBX_SCALE_ALL",
            apply_unit_scale=True,
            axis_forward="-Z",
            axis_up="Y",
            bake_space_transform=not rigged,
            use_mesh_modifiers=apply_modifiers,
            mesh_smooth_type="FACE",
            add_leaf_bones=False,
            primary_bone_axis="Y",
            secondary_bone_axis="X",
            use_armature_deform_only=True,
            bake_anim=animations,
            bake_anim_use_all_actions=False,
            bake_anim_use_nla_strips=False,
            path_mode=path_mode,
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


def unity_prefab_set(folder, objects=None, path_mode="COPY"):
    """One FBX per prop for Unity, at the origin; X_LOD0..X_LODn and X_Collider share X.fbx; linked copies export once."""
    import re

    objs = _resolve(objects) if objects is not None else [o for o in bpy.context.scene.objects if o.type == "MESH"]
    seen_meshes = set()
    groups = {}
    copies = 0
    for o in objs:
        if o.parent is not None and o.parent in objs:
            continue  # children (colliders) travel with their parent
        if o.data in seen_meshes:
            copies += 1  # a linked copy: placement only, the prefab is already exported
            continue
        seen_meshes.add(o.data)
        key = re.sub(r"(?:_(?:LOD\d+|Collider))+$", "", o.name)
        groups.setdefault(key, []).append(o)
    out = []
    for key, members in sorted(groups.items()):
        root = min(members, key=lambda m: m.name)
        offset = root.location.copy()
        moved = [m for m in members if m.parent is None]
        for m in moved:
            m.location -= offset
        animated = any(m.animation_data and m.animation_data.action for m in members)
        try:
            out.append(unity_fbx(os.path.join(folder, f"{key}.fbx"), members, animations=animated, path_mode=path_mode))
        finally:
            for m in moved:
                m.location += offset
    if copies:
        out.append(f"({copies} linked copies left for Unity to place as prefab instances)")
    return out


_POSTPROCESSOR = """// Draco Blender MCP: import settings for everything exported into Assets/Draco.
// Written by draco.export.unity_setup(); safe to edit or delete.
using UnityEditor;
using UnityEngine;

public class DracoAssetPostprocessor : AssetPostprocessor
{
    static bool Ours(string path) { return path.StartsWith("Assets/Draco/"); }

    void OnPreprocessModel()
    {
        if (!Ours(assetPath)) return;
        var model = (ModelImporter)assetImporter;
        model.importCameras = false;
        model.importLights = false;
        model.globalScale = 1f;
        model.useFileScale = true;
        model.isReadable = false;
        model.meshCompression = ModelImporterMeshCompression.Medium;
        model.materialLocation = ModelImporterMaterialLocation.InPrefab;
        var file = System.IO.Path.GetFileNameWithoutExtension(assetPath);
        if (file.StartsWith("SK_")) model.animationType = ModelImporterAnimationType.Human;
    }

    void OnPreprocessTexture()
    {
        if (!Ours(assetPath)) return;
        var tex = (TextureImporter)assetImporter;
        var file = System.IO.Path.GetFileNameWithoutExtension(assetPath);
        tex.maxTextureSize = 1024;
        if (file.StartsWith("T_Palette"))
        {
            tex.filterMode = FilterMode.Point;
            tex.mipmapEnabled = false;
            tex.textureCompression = TextureImporterCompression.Uncompressed;
        }
        if (file.EndsWith("_Normal")) tex.textureType = TextureImporterType.NormalMap;
        if (file.EndsWith("_Roughness")) tex.sRGBTexture = false;
    }
}
"""


def _assets(project):
    p = os.path.abspath(os.path.expanduser(project))
    if os.path.basename(p) == "Assets" and os.path.isdir(p):
        return p
    if os.path.isdir(os.path.join(p, "Assets")):
        return os.path.join(p, "Assets")
    raise FileNotFoundError(f"{project} is not a Unity project (no Assets folder)")


def unity_setup(project):
    """Write the Draco import script into a Unity project once (Humanoid for SK_*, point-filtered palette, mobile mesh settings)."""
    assets = _assets(project)
    path = os.path.join(assets, "Draco", "Editor", "DracoAssetPostprocessor.cs")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        return f"{path} already there"
    with open(path, "w", encoding="utf-8") as f:
        f.write(_POSTPROCESSOR)
    return f"wrote {path}"


def _textures(objs):
    imgs = set()
    for o in objs:
        for c in [o, *o.children_recursive]:
            for s in getattr(c, "material_slots", []):
                m = s.material
                if m and m.node_tree:
                    imgs |= {n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
    return [i for i in imgs if i.filepath_raw]


def _clips(rig):
    acts = [a for a in bpy.data.actions if a.name.startswith(rig.name + "_")]
    cur = rig.animation_data.action if rig.animation_data else None
    if cur is not None and cur not in acts:
        acts.append(cur)
    return acts


def to_unity(project, objects=None, folder="Models", name=None):
    """Export into a Unity project's Assets/Draco/<folder>: one FBX per prop (or all props as one `name`.fbx), SK_ rigs with @Clip files."""
    import shutil

    assets = _assets(project)
    unity_setup(assets)
    dest = os.path.join(assets, "Draco", folder)
    objs = _resolve(objects) if objects is not None else [o for o in bpy.context.scene.objects if o.parent is None]
    rigs = [o for o in objs if o.type == "ARMATURE"]
    props = [o for o in objs if o.type == "MESH" and not (o.parent and o.parent.type == "ARMATURE")]
    lines, files = [], []
    for r in rigs:
        sk = r.name if r.name.startswith("SK_") else f"SK_{r.name}"
        clips = _clips(r)
        unity_fbx(os.path.join(dest, f"{sk}.fbx"), [r], animations=False, path_mode="STRIP")
        files.append(f"{sk}.fbx")
        ad = r.animation_data
        keep = ad.action if ad else None
        names = []
        for act in clips:
            ad.action = act
            clip = act.name[len(r.name) + 1:] if act.name.startswith(r.name + "_") else act.name
            unity_fbx(os.path.join(dest, f"{sk}@{clip}.fbx"), [r], animations=True, path_mode="STRIP")
            files.append(f"{sk}@{clip}.fbx")
            names.append(clip)
        if ad:
            ad.action = keep
        lines.append(f"{sk}.fbx (Humanoid)" + (f" + clips {', '.join(names)}" if names else ""))
    if props and name:  # one prefab made of several parts, e.g. a house
        animated = any(o.animation_data and o.animation_data.action for o in props)
        unity_fbx(os.path.join(dest, f"{name}.fbx"), props, animations=animated, path_mode="STRIP")
        files.append(f"{name}.fbx")
        lines.append(f"{name}.fbx ({len(props)} parts{', animated' if animated else ''})")
    elif props:
        res = [x for x in unity_prefab_set(dest, props, path_mode="STRIP") if not x.startswith("(")]
        names = [os.path.basename(x.split(" (")[0]) for x in res]
        files += names
        shown = ", ".join(n[:-4] for n in names[:6]) + (f" +{len(names) - 6} more" if len(names) > 6 else "")
        lines.append(f"{len(names)} prop FBX: {shown}")
    tex_dir = os.path.join(dest, "Textures")
    copied = []
    for img in _textures(rigs + props):
        src = bpy.path.abspath(img.filepath_raw)
        if os.path.exists(src):
            os.makedirs(tex_dir, exist_ok=True)
            shutil.copy2(src, os.path.join(tex_dir, os.path.basename(src)))
            copied.append(os.path.basename(src))
    if copied:
        lines.append(f"Textures: {', '.join(sorted(copied))}")
    kb = sum(os.path.getsize(os.path.join(dest, f)) for f in files) // 1024
    rel = os.path.relpath(dest, os.path.dirname(assets))
    return f"{rel}: {len(files)} FBX, {kb} KB\n" + "\n".join(lines)
