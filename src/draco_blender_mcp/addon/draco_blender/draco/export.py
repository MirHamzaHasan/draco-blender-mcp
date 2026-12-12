"""Exports with engine presets (Unity first)."""

import json
import os

import bpy
from mathutils import Matrix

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
            use_custom_props=True,  # unity_rigidbody and friends reach the Unity import script
        )
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB)"


def unreal_fbx(path, objects=None, collision="box", apply_modifiers=True):
    """FBX for Unreal: cm units at scale 1, face smoothing, a UCX_ collider per mesh (box/convex/None) exported beside it."""
    from . import mesh

    objs = _resolve(objects)
    if collision:
        for o in [o for o in objs if o.type == "MESH" and not o.name.startswith("UCX_")]:
            if not any(c.name.startswith(f"UCX_{o.name}_") for c in o.children):
                mesh.collider(o, kind=collision, prefix="UCX_")
    names = _select(objs)
    # Unreal reads UCX_ meshes as siblings of their render mesh, so unparent them for the export only
    ucx = [(c, c.parent, c.matrix_world.copy()) for c in map(bpy.data.objects.get, names) if c.name.startswith("UCX_") and c.parent]
    for c, _, m in ucx:
        c.parent = None
        c.matrix_world = m
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    try:
        with quiet():
            bpy.ops.export_scene.fbx(
                filepath=path,
                use_selection=True,
                apply_scale_options="FBX_SCALE_UNITS",
                apply_unit_scale=True,
                use_mesh_modifiers=apply_modifiers,
                mesh_smooth_type="FACE",
                add_leaf_bones=False,
                use_armature_deform_only=True,
                bake_anim=any(bpy.data.objects[n].type == "ARMATURE" for n in names),
                path_mode="COPY",
            )
    finally:
        for c, parent, m in ucx:
            c.parent = parent
            c.matrix_parent_inverse = parent.matrix_world.inverted()
            c.matrix_world = m
    # shortcut: checked by re-import in Blender only; no Unreal here to confirm a warning-free import
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB)"

def glb(path, objects=None, apply_modifiers=True, draco_compression=False, meshopt=False, ktx2=False):
    """Export GLB (glTF binary) with materials; optional Draco or meshopt mesh compression, KTX2 textures."""
    # meshopt (Blender 5.2+): EXT_meshopt_compression, decoded fast by three.js and glTFast; pick it or Draco.
    # ktx2 (Blender 5.3+): adds a KTX2/Basis copy of each texture (GPU-compressed in memory), PNG kept as fallback.
    if draco_compression and meshopt:
        raise ValueError("pick one mesh compression: draco_compression or meshopt")
    props = bpy.ops.export_scene.gltf.get_rna_type().properties
    opts = {}
    if meshopt:
        if "export_meshopt_compression_enable" not in props:
            raise ValueError(f"meshopt needs Blender 5.2+ (this is {bpy.app.version_string}); use draco_compression")
        opts["export_meshopt_compression_enable"] = True
    if ktx2:
        if "export_compressed_images_type" not in props:
            raise ValueError(f"ktx2 needs Blender 5.3+ (this is {bpy.app.version_string})")
        opts.update(export_image_add_compressed_images=True, export_compressed_images_type="KTX2")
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
            **opts,
        )
    extra = ", ".join(k for k, on in (("draco", draco_compression), ("meshopt", meshopt), ("ktx2", ktx2)) if on)
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB{', ' + extra if extra else ''})"



def usd(path, objects=None, animations=True):
    """USD export; a .usdz path packs textures for AR Quick Look / Vision Pro. Y up, meters, preview-surface materials."""
    objs = _resolve(objects)
    names = _select(objs)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with quiet():
        bpy.ops.wm.usd_export(
            filepath=path,
            selected_objects_only=True,
            export_animation=animations,
            export_materials=True,
            generate_preview_surface=True,
            export_textures_mode="NEW",
            convert_orientation=True,
            export_global_forward_selection="NEGATIVE_Z",
            export_global_up_selection="Y",
        )
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB)"


def stl(path, objects=None):
    """Binary STL for printing, in millimetres (slicers read STL numbers as mm), modifiers applied."""
    objs = _resolve(objects)
    names = _select(objs)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with quiet():
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, global_scale=1000.0, apply_modifiers=True,
                              forward_axis="Y", up_axis="Z")
    return f"{path} ({len(names)} objects, {os.path.getsize(path) // 1024} KB)"


def threemf(path, objects=None):
    """3MF for printing: one object per mesh in millimetres, world placement baked, triangulated."""
    import zipfile

    deps = bpy.context.evaluated_depsgraph_get()
    parts, items = [], []
    for i, o in enumerate([o for o in _resolve(objects) if o.type == "MESH"], 1):
        ev = o.evaluated_get(deps)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        m = o.matrix_world
        vs = "".join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % tuple(c * 1000 for c in m @ v.co) for v in me.vertices)
        ts = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t.vertices) for t in me.loop_triangles)
        ev.to_mesh_clear()
        name = o.name.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
        parts.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>{vs}</vertices>'
                     f'<triangles>{ts}</triangles></mesh></object>')
        items.append(f'<item objectid="{i}"/>')
    if not parts:
        raise ValueError("no meshes to export")
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources>{"".join(parts)}</resources><build>{"".join(items)}</build></model>')
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                   'relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-'
                   '3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.'
                   'microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
    return f"{path} ({len(parts)} objects, {os.path.getsize(path) // 1024} KB)"


def heightmap(obj, path, resolution=513):
    """Terrain heights as a 16-bit grid: .raw for Unity (little-endian, first row = south edge), .png for Unreal.
    Returns the import settings. Unity wants resolution 2^n+1 (129, 257, 513, 1025...)."""
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    deps = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(obj, deps)
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    inv = obj.matrix_world.inverted()
    n = int(resolution)
    h = np.zeros((n, n))
    e = (hi - lo) * 1e-5  # rays exactly on the outer edge can slip past the mesh
    for j, y in enumerate(np.linspace(lo.y + e.y, hi.y - e.y, n)):  # row 0 = smallest Y = Unity's z = 0
        for i, x in enumerate(np.linspace(lo.x + e.x, hi.x - e.x, n)):
            hit = tree.ray_cast(inv @ Vector((x, y, hi.z + 1)), inv.to_3x3() @ Vector((0, 0, -1)))
            h[j, i] = (obj.matrix_world @ hit[0]).z if hit[0] is not None else lo.z
    q = np.round((h - lo.z) / max(hi.z - lo.z, 1e-9) * 65535).astype("<u2")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if path.lower().endswith(".png"):
        import struct
        import zlib

        # shortcut: rows flipped for Unreal (its Y runs opposite to Blender's); not checked in Unreal yet
        rows = b"".join(b"\x00" + r.astype(">u2").tobytes() for r in q[::-1])

        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 16, 0, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))
    else:
        q.tofile(path)
    w, d, ht = hi.x - lo.x, hi.y - lo.y, hi.z - lo.z
    return (f"{path}: {n}x{n} 16-bit; Unity: Import Raw, Depth 16, Resolution {n}, Byte Order Windows, "
            f"Terrain Size {w:.1f} x {ht:.2f} x {d:.1f} (width x height x length); lowest point at z={lo.z:.2f}")


_VIEWER = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__NAME__</title>
<style>html,body{margin:0;height:100%;background:#1e1f24;color:#ccc;font:13px system-ui}#info{position:fixed;left:12px;bottom:10px}</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js",
"three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script></head>
<body><div id="info">__NAME__.glb - drag to orbit, scroll to zoom</div>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";
import {DRACOLoader} from "three/addons/loaders/DRACOLoader.js";
const renderer = new THREE.WebGLRenderer({antialias: true, preserveDrawingBuffer: true});
renderer.setPixelRatio(devicePixelRatio); renderer.setSize(innerWidth, innerHeight); document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0x1e1f24);
scene.add(new THREE.HemisphereLight(0xffffff, 0x444455, 2.2));
const sun = new THREE.DirectionalLight(0xffffff, 2.5); sun.position.set(3, 5, 4); scene.add(sun);
const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.01, 1000);
const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true;
const draco = new DRACOLoader(); draco.setDecoderPath("https://www.gstatic.com/draco/versioned/decoders/1.5.7/");
const loader = new GLTFLoader(); loader.setDRACOLoader(draco);
let mixer = null; const clock = new THREE.Clock();
loader.load("__NAME__.glb", (gltf) => {
  scene.add(gltf.scene);
  const box = new THREE.Box3().setFromObject(gltf.scene), size = box.getSize(new THREE.Vector3()).length(), c = box.getCenter(new THREE.Vector3());
  controls.target.copy(c); camera.position.copy(c).add(new THREE.Vector3(0.6, 0.45, 1).multiplyScalar(size * 0.9));
  if (gltf.animations.length) { mixer = new THREE.AnimationMixer(gltf.scene); mixer.clipAction(gltf.animations[0]).play(); }
  document.getElementById("info").textContent = `__NAME__.glb - ${gltf.animations.length} animations - drag to orbit, scroll to zoom`;
  document.title = "loaded";
}, undefined, (e) => { document.getElementById("info").textContent = "failed: " + e; document.title = "failed"; });
addEventListener("resize", () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });
renderer.setAnimationLoop(() => { if (mixer) mixer.update(clock.getDelta()); controls.update(); renderer.render(scene, camera); });
</script></body></html>
"""


def web(folder, objects=None, name="model", draco_compression=True):
    """Web export: a Draco-compressed GLB plus index.html, a three.js viewer (orbit, plays the first animation)."""
    os.makedirs(folder, exist_ok=True)
    out = glb(os.path.join(folder, name + ".glb"), objects, draco_compression=draco_compression)
    with open(os.path.join(folder, "index.html"), "w") as f:
        f.write(_VIEWER.replace("__NAME__", name))
    # browsers won't fetch a .glb from file://, so the page needs any local web server
    return f"{out}; viewer: python3 -m http.server -d {folder} then http://localhost:8000"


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
    seen_meshes = {}
    groups = {}
    copies = 0
    for o in objs:
        if o.parent is not None and o.parent in objs:
            continue  # children (colliders) travel with their parent
        if o.data in seen_meshes:
            copies += 1  # a linked copy: placement only, the prefab is already exported
            o["draco_prefab"] = seen_meshes[o.data]  # unity_layout places it as an instance of that prefab
            continue
        key = re.sub(r"(?:_(?:LOD\d+|Collider))+$", "", o.name)
        seen_meshes[o.data] = key
        o["draco_prefab"] = key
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
// Written by draco.export.unity_setup(); safe to edit or delete. draco-postprocessor v8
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
        if (file.StartsWith("SK_")) Humanoid(model);
    }

    // Unity's auto-mapping takes the armature node for Hips and misses the hands, so map the Mixamo names directly
    static readonly string[] Map = {
        "Hips", "Hips", "Spine", "Spine", "Chest", "Spine1", "UpperChest", "Spine2", "Neck", "Neck", "Head", "Head",
        "LeftShoulder", "LeftShoulder", "LeftUpperArm", "LeftArm", "LeftLowerArm", "LeftForeArm", "LeftHand", "LeftHand",
        "RightShoulder", "RightShoulder", "RightUpperArm", "RightArm", "RightLowerArm", "RightForeArm", "RightHand", "RightHand",
        "LeftUpperLeg", "LeftUpLeg", "LeftLowerLeg", "LeftLeg", "LeftFoot", "LeftFoot", "LeftToes", "LeftToeBase",
        "RightUpperLeg", "RightUpLeg", "RightLowerLeg", "RightLeg", "RightFoot", "RightFoot", "RightToes", "RightToeBase",
    };

    static void Humanoid(ModelImporter model)
    {
        model.animationType = ModelImporterAnimationType.Human;
        var human = new HumanBone[Map.Length / 2];
        for (int i = 0; i < human.Length; i++)
        {
            human[i].humanName = Map[2 * i];
            human[i].boneName = "mixamorig:" + Map[2 * i + 1];
            human[i].limit.useDefaultValues = true;
        }
        var d = model.humanDescription;
        d.human = human;
        model.humanDescription = d;
    }

    [System.Serializable] class DracoEvent { public float time; public string name; }
    [System.Serializable] class DracoClip { public bool loop; public DracoEvent[] events; }

    // SK_Hero@Walk.fbx.draco.json, written by draco.export.to_unity: loop flag and animation events
    void OnPreprocessAnimation()
    {
        if (!Ours(assetPath)) return;
        var side = assetPath + ".draco.json";
        if (!System.IO.File.Exists(side)) return;
        var info = JsonUtility.FromJson<DracoClip>(System.IO.File.ReadAllText(side));
        var model = (ModelImporter)assetImporter;
        var clips = model.defaultClipAnimations;
        foreach (var c in clips)
        {
            c.loopTime = info.loop;
            var events = new AnimationEvent[info.events == null ? 0 : info.events.Length];
            for (int i = 0; i < events.Length; i++)
                events[i] = new AnimationEvent { time = info.events[i].time, functionName = info.events[i].name };
            c.events = events;
        }
        model.clipAnimations = clips;
    }

    // draco.physics.rigidbody(objs, mass): live physics pieces (fractured props)
    void OnPostprocessGameObjectWithUserProperties(GameObject go, string[] names, object[] values)
    {
        if (!Ours(assetPath)) return;
        for (int i = 0; i < names.Length; i++)
        {
            if (names[i] != "unity_rigidbody") continue;
            var col = go.GetComponent<MeshCollider>();  // no ?? on Unity objects: "fake null" in the editor
            if (col == null) col = go.AddComponent<MeshCollider>();
            var mf = go.GetComponent<MeshFilter>();
            if (mf != null) col.sharedMesh = mf.sharedMesh;
            col.convex = true;
            var rb = go.GetComponent<Rigidbody>();
            if (rb == null) rb = go.AddComponent<Rigidbody>();
            rb.mass = System.Convert.ToSingle(values[i], System.Globalization.CultureInfo.InvariantCulture);
        }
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
        if (Flipbook(file) != null)
        {
            tex.alphaIsTransparency = true;
            tex.wrapMode = TextureWrapMode.Clamp;
            tex.mipmapEnabled = false;  // mips bleed neighbouring cells into each other
        }
        if (file.StartsWith("T_Palette")) return;  // flat colours stay uncompressed everywhere
        // phones: ASTC, 4x4 where detail shows (normal maps, sprite sheets), 6x6 for the rest; Unity encodes on build
        var astc = file.EndsWith("_Normal") || Flipbook(file) != null ? TextureImporterFormat.ASTC_4x4 : TextureImporterFormat.ASTC_6x6;
        foreach (var platform in new[] { "Android", "iPhone" })
            tex.SetPlatformTextureSettings(new TextureImporterPlatformSettings { name = platform, overridden = true, maxTextureSize = 1024, format = astc });
    }

    // M_*_Prelit (draco.mat.bake lighting): light and shadow are in the texture, so unlit.
    // M_*_Cards (draco.make.hair_cards): cut out by the texture's alpha.
    void OnPreprocessMaterialDescription(UnityEditor.AssetImporters.MaterialDescription d, Material m, AnimationClip[] clips)
    {
        UnityEditor.AssetImporters.TexturePropertyDescription t;
        if (!Ours(assetPath) || !d.TryGetProperty("DiffuseColor", out t) || t.texture == null) return;
        if (d.materialName.EndsWith("_Prelit"))
        {
            var urp = UnityEngine.Rendering.GraphicsSettings.currentRenderPipeline != null;
            m.shader = Shader.Find(urp ? "Universal Render Pipeline/Unlit" : "Unlit/Texture");
            m.mainTexture = t.texture;
        }
        else if (d.materialName.EndsWith("_Cards"))
        {
            m.SetFloat("_Mode", 1);       // Standard: Cutout
            m.SetFloat("_AlphaClip", 1);  // URP Lit
            m.SetFloat("_Cutoff", 0.5f);
            m.EnableKeyword("_ALPHATEST_ON");
            m.SetOverrideTag("RenderType", "TransparentCutout");
            m.renderQueue = (int)UnityEngine.Rendering.RenderQueue.AlphaTest;
        }
    }

    // T_FX_<Name>_<cols>x<rows>.png from draco.render.flipbook -> {name, cols, rows}
    static string[] Flipbook(string file)
    {
        var m = System.Text.RegularExpressions.Regex.Match(file, "^T_FX_(.+)_([0-9]+)x([0-9]+)$");
        return m.Success ? new[] { m.Groups[1].Value, m.Groups[2].Value, m.Groups[3].Value } : null;
    }

    // a material and an FX_<Name> particle prefab next to each new flipbook (assets can't be made during its import)
    static void OnPostprocessAllAssets(string[] imported, string[] deleted, string[] moved, string[] movedFrom)
    {
        foreach (var path in imported)
        {
            var fb = Ours(path) && path.EndsWith(".png") ? Flipbook(System.IO.Path.GetFileNameWithoutExtension(path)) : null;
            if (fb == null) continue;
            var dir = path.Substring(0, path.LastIndexOf('/'));  // asset paths always use /
            var prefabPath = dir + "/FX_" + fb[0] + ".prefab";
            if (AssetDatabase.LoadAssetAtPath<GameObject>(prefabPath) != null) continue;
            var mat = new Material(Shader.Find("Sprites/Default"));  // alpha blended, unlit, every render pipeline
            mat.mainTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            AssetDatabase.CreateAsset(mat, dir + "/M_FX_" + fb[0] + ".mat");
            var go = new GameObject("FX_" + fb[0]);
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            bool burst = fb[0].ToLower().Contains("explosion");
            main.duration = burst ? 2f : 1f;
            main.startLifetime = 1.5f;
            main.startSpeed = burst ? 0f : 0.3f;
            main.startSize = 2f;
            main.startRotation = burst ? new ParticleSystem.MinMaxCurve(0f, 6.283f) : new ParticleSystem.MinMaxCurve(0f);
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var em = ps.emission;
            em.rateOverTime = burst ? 0f : 3f;
            if (burst) em.SetBursts(new[] { new ParticleSystem.Burst(0f, 1) });
            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = burst ? 0.01f : 0.2f;
            var sheet = ps.textureSheetAnimation;
            sheet.enabled = true;
            sheet.numTilesX = int.Parse(fb[1]);
            sheet.numTilesY = int.Parse(fb[2]);
            go.GetComponent<ParticleSystemRenderer>().sharedMaterial = mat;
            PrefabUtility.SaveAsPrefabAsset(go, prefabPath);
            Object.DestroyImmediate(go);
        }
    }
}

// Scene layout round trip with Blender: draco.export.unity_layout() writes Assets/Draco/layout.json,
// Tools > Draco > Apply Layout places it; Save Layout writes the scene back for draco.scene.from_unity().
public static class DracoLayout
{
    [System.Serializable] public class Item { public string name; public string prefab; public Vector3 position; public Quaternion rotation; public Vector3 scale; }
    [System.Serializable] public class Layout { public Item[] objects; }
    const string LayoutPath = "Assets/Draco/layout.json";

    [MenuItem("Tools/Draco/Apply Layout")]
    public static void Apply()
    {
        var data = JsonUtility.FromJson<Layout>(System.IO.File.ReadAllText(LayoutPath));
        int placed = 0, moved = 0, missing = 0;
        foreach (var it in data.objects)
        {
            var go = GameObject.Find("/" + it.name);  // root objects only
            if (go == null)
            {
                string path = null;
                foreach (var g in AssetDatabase.FindAssets(it.prefab + " t:GameObject", new[] { "Assets/Draco" }))
                {
                    var p = AssetDatabase.GUIDToAssetPath(g);
                    if (System.IO.Path.GetFileNameWithoutExtension(p) == it.prefab) { path = p; break; }
                }
                if (path == null) { Debug.LogWarning("Draco layout: no prefab " + it.prefab + " for " + it.name); missing++; continue; }
                go = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(path));
                go.name = it.name;
                Undo.RegisterCreatedObjectUndo(go, "Draco layout");
                placed++;
            }
            else { Undo.RecordObject(go.transform, "Draco layout"); moved++; }
            go.transform.SetPositionAndRotation(it.position, it.rotation);
            go.transform.localScale = it.scale;
        }
        UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(UnityEngine.SceneManagement.SceneManager.GetActiveScene());
        Debug.Log("Draco layout: " + placed + " placed, " + moved + " moved, " + missing + " without a prefab");
    }

    [MenuItem("Tools/Draco/Save Layout")]
    public static void Save()
    {
        var items = new System.Collections.Generic.List<Item>();
        foreach (var go in UnityEngine.SceneManagement.SceneManager.GetActiveScene().GetRootGameObjects())
        {
            if (go.GetComponent<Camera>() != null || go.GetComponent<Light>() != null) continue;
            var src = PrefabUtility.GetCorrespondingObjectFromSource(go);
            var t = go.transform;
            items.Add(new Item { name = go.name, prefab = src != null ? src.name : go.name, position = t.position, rotation = t.rotation, scale = t.localScale });
        }
        System.IO.File.WriteAllText(LayoutPath, JsonUtility.ToJson(new Layout { objects = items.ToArray() }, true));
        AssetDatabase.ImportAsset(LayoutPath);
        Debug.Log("Draco layout: saved " + items.Count + " objects to " + LayoutPath);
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
        with open(path, encoding="utf-8") as f:
            old = f.read()
        # ours and older: update it; edited by hand (header gone) or current: leave it
        if old == _POSTPROCESSOR or "Written by draco.export.unity_setup()" not in old or "draco-postprocessor v8" in old:
            return f"{path} already there"
    with open(path, "w", encoding="utf-8") as f:
        f.write(_POSTPROCESSOR)
    return f"wrote {path}"


# Blender (x, y, z) -> Unity (-x, z, -y): FBX -Z forward / Y up, then Unity mirrors X
_TO_UNITY = Matrix(((-1, 0, 0), (0, 0, 1), (0, -1, 0)))


def unity_layout(project, objects=None):
    """Write the placement of top-level objects to <project>/Assets/Draco/layout.json, in Unity's axes. Run
    to_unity(project) first for the prefabs; then Tools > Draco > Apply Layout in Unity places linked copies as prefab
    instances and moves objects that are already there. Save Layout there + draco.scene.from_unity() bring edits back."""
    assets = _assets(project)
    unity_setup(assets)
    objs = _resolve(objects) if objects is not None else [
        o for o in bpy.context.scene.objects if o.parent is None and o.type in {"MESH", "EMPTY", "ARMATURE"}
        and "draco_ref" not in o]
    bpy.context.view_layer.update()
    C, items = _TO_UNITY, []
    for o in objs:
        t, q, sc = o.matrix_world.decompose()
        p, r = C @ t, (C @ q.to_matrix() @ C.inverted()).to_quaternion()
        prefab = o.get("draco_prefab") or (f"SK_{o.name}" if o.type == "ARMATURE" and not o.name.startswith("SK_") else o.name)
        items.append({"name": o.name, "prefab": prefab, "position": dict(zip("xyz", p)),
                      "rotation": {"x": r.x, "y": r.y, "z": r.z, "w": r.w}, "scale": {"x": sc.x, "y": sc.z, "z": sc.y}})
    path = os.path.join(assets, "Draco", "layout.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"objects": items}, f, indent=1)
    return f"{len(items)} objects -> {path}; in Unity: Tools > Draco > Apply Layout"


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

    from . import clip as _clip
    from .rig import _get_action, _set_action

    assets = _assets(project)
    unity_setup(assets)
    dest = os.path.join(assets, "Draco", folder)
    objs = _resolve(objects) if objects is not None else [o for o in bpy.context.scene.objects if o.parent is None]
    rigs = [o for o in objs if o.type == "ARMATURE"]
    props = [o for o in objs if o.type == "MESH" and not (o.parent and o.parent.type == "ARMATURE")]
    lines, files = [], []
    for g in [r for r in rigs if "mixamorig:Hips" not in r.data.bones]:  # flags, doors, machines: Generic, clip inside
        act = g.animation_data.action if g.animation_data else None
        sc = bpy.context.scene
        span = sc.frame_start, sc.frame_end
        if act:
            sc.frame_start, sc.frame_end = (int(round(x)) for x in act.frame_range)
        fname = f"{g.name}.fbx"
        unity_fbx(os.path.join(dest, fname), [g], animations=act is not None, path_mode="STRIP")
        sc.frame_start, sc.frame_end = span
        if act:
            with open(os.path.join(dest, fname + ".draco.json"), "w") as f:
                json.dump(_clip._unity_info(act), f)
        files.append(fname)
        lines.append(f"{fname} (Generic" + (f", clip {act.name}" if act else "") + ")")
    rigs = [r for r in rigs if "mixamorig:Hips" in r.data.bones]
    for r in rigs:
        sk = r.name if r.name.startswith("SK_") else f"SK_{r.name}"
        clips = _clips(r)
        unity_fbx(os.path.join(dest, f"{sk}.fbx"), [r], animations=False, path_mode="STRIP")
        files.append(f"{sk}.fbx")
        ad = r.animation_data
        keep = _get_action(r)
        names = []
        sc = bpy.context.scene
        span = sc.frame_start, sc.frame_end
        for act in clips:
            _set_action(r, act)  # 4.4+: also the slot, or the clip exports without motion
            clip = act.name[len(r.name) + 1:] if act.name.startswith(r.name + "_") else act.name
            # the FBX bakes the scene range: give each clip its own length
            sc.frame_start, sc.frame_end = (int(round(x)) for x in act.frame_range)
            unity_fbx(os.path.join(dest, f"{sk}@{clip}.fbx"), [r], animations=True, path_mode="STRIP")
            files.append(f"{sk}@{clip}.fbx")
            with open(os.path.join(dest, f"{sk}@{clip}.fbx.draco.json"), "w") as f:  # loop + events for the importer
                json.dump(_clip._unity_info(act), f)
            names.append(clip)
        sc.frame_start, sc.frame_end = span
        if ad:
            _set_action(r, *keep)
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
    rel = os.path.relpath(dest, os.path.dirname(assets)).replace(os.sep, "/")  # Unity's asset path style
    return f"{rel}: {len(files)} FBX, {kb} KB\n" + "\n".join(lines)
