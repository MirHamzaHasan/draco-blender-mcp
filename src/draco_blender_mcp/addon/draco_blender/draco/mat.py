"""Materials: quick PBR, assignment, mobile-friendly checks."""

import os
import re

import bpy

from . import _runtime


def _nodes_on(m):
    if bpy.app.version < (5, 0, 0) or m.node_tree is None:
        m.use_nodes = True


def _bsdf(m):
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def pbr(name, color=(0.8, 0.8, 0.8, 1.0), metallic=0.0, roughness=0.5, emission=None, strength=1.0):
    """Get or create a Principled BSDF material. color is RGB or RGBA (0-1)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    _nodes_on(m)
    b = _bsdf(m)
    if len(color) == 3:
        color = (*color, 1.0)
    b.inputs["Base Color"].default_value = color
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if emission is not None:
        key = "Emission Color" if "Emission Color" in b.inputs else "Emission"
        e = emission if len(emission) == 4 else (*emission, 1.0)
        b.inputs[key].default_value = e
        if "Emission Strength" in b.inputs:
            b.inputs["Emission Strength"].default_value = strength
    m.diffuse_color = color  # viewport color too
    return m


def assign(obj, material, replace=True):
    """Assign a material (object or name) to an object's mesh."""
    if isinstance(material, str):
        material = bpy.data.materials[material]
    if replace:
        obj.data.materials.clear()
    obj.data.materials.append(material)
    return obj


def image_texture(material, path, input_name="Base Color", non_color=False):
    """Load an image file and plug it into a Principled BSDF input."""
    m = material if not isinstance(material, str) else bpy.data.materials[material]
    _nodes_on(m)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    b = _bsdf(m)
    if input_name == "Normal":
        nm = nodes.new("ShaderNodeNormalMap")
        links.new(tex.outputs["Color"], nm.inputs["Color"])
        links.new(nm.outputs["Normal"], b.inputs["Normal"])
    else:
        links.new(tex.outputs["Color"], b.inputs[input_name])
    return tex


def count(obj):
    """Number of material slots on an object (each slot = one draw call in Unity)."""
    return len(obj.material_slots)


_MAPS = {
    "Base Color": ("basecolor", "base_color", "albedo", "diffuse", "diff", "color", "col"),
    "Roughness": ("roughness", "rough"),
    "Metallic": ("metallic", "metalness", "metal"),
    "Normal": ("normal_gl", "normalgl", "normal", "nor_gl", "nrm", "nor"),
    "Alpha": ("opacity", "alpha"),
}


def from_folder(folder, name=None, obj=None):
    """Build a PBR material from a texture folder (basecolor/roughness/metallic/normal by filename). Optionally assign to obj."""
    import os

    files = [f for f in os.listdir(folder) if f.lower().endswith((".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr"))]
    m = pbr(name or os.path.basename(os.path.normpath(folder)))
    used = {}
    for socket, keys in _MAPS.items():
        # keys in order of preference, so an OpenGL normal (Blender's) wins over a DirectX one in the same folder
        pick = next((f for k in keys for f in sorted(files) if f not in used.values()
                     and (lambda stem: stem.endswith(k) or f"_{k}_" in stem or f"_{k}" in stem)(os.path.splitext(f)[0].lower())), None)
        if pick:
            image_texture(m, os.path.join(folder, pick), input_name=socket, non_color=socket != "Base Color")
            used[socket] = pick
    if obj is not None:
        assign(obj, m)
    return f"{m.name}: " + ", ".join(f"{k}={v}" for k, v in used.items()) if used else f"{m.name}: no textures matched"


def _blur(a, r):
    """Box blur with wrap-around, three passes (about a Gaussian), radius r pixels; a is (h, w) float."""
    import numpy as np

    for _ in range(3):
        for axis in (0, 1):
            n = a.shape[axis]
            k = max(1, min(int(r), n // 2 - 1))
            p = np.concatenate([a.take(range(n - k, n), axis), a, a.take(range(0, k), axis)], axis)
            zero = np.zeros_like(a.take([0], axis))
            c = np.concatenate([zero, np.cumsum(p, axis)], axis)  # c[i] = sum of p[:i]
            a = (c.take(range(2 * k + 1, 2 * k + 1 + n), axis) - c.take(range(0, n), axis)) / (2 * k + 1)
    return a


def _seam_free(px):
    """Make a picture tile: near each edge, cross-fade into a copy rolled by half, whose pixels there are neighbours
    across the wrap. Done per axis, so the rolled copy's own seam (the middle) is never used."""
    import numpy as np

    for axis in (0, 1):
        n = px.shape[axis]
        d = np.minimum(np.arange(n), n - 1 - np.arange(n)) / (0.12 * n)  # 0 at the edge, 1 at 12% in
        m = np.clip(d, 0, 1)
        m = m * m * (3 - 2 * m)
        shape = [1, 1, 1]
        shape[axis] = n
        m = m.reshape(shape)
        px = px * m + np.roll(px, n // 2, axis) * (1 - m)
    return px


def from_photo(image, name=None, obj=None, size=1024, seamless=True, strength=1.0, folder=None):
    """Photo of a wall, floor, bark or fabric to a tiling PBR material: color (lighting evened, cavities darkened),
    normal, roughness, AO and height made from the picture itself, no AI or download. PNGs go to folder
    (default: <photo>_pbr next to it); obj= assigns it. strength scales the bumps."""
    import numpy as np

    src = bpy.data.images.load(image, check_existing=False)
    try:
        w0, h0 = src.size
        if not w0 or not h0:
            raise ValueError(f"can't read {image}")
        w = min(size, w0) if w0 >= h0 else max(1, round(min(size, h0) * w0 / h0))
        h = min(size, h0) if h0 > w0 else max(1, round(w * h0 / w0))
        if (w, h) != (w0, h0):
            src.scale(w, h)
        px = np.empty(w * h * 4, dtype=np.float32)
        src.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(src)
    rgb = px.reshape(h, w, 4)[:, :, :3].astype(np.float64)
    if seamless:
        rgb = _seam_free(rgb)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    # even out the light: divide by the large-scale brightness, so one side of the photo isn't darker
    big = _blur(lum, max(w, h) / 8) + 1e-4
    rgb = np.clip(rgb * (lum.mean() / big)[..., None], 0, 1)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    detail = lum - _blur(lum, max(w, h) / 32)  # small shapes only: bright = up, dark = a crack
    height = np.clip(0.5 + detail / (4 * (detail.std() + 1e-6)), 0, 1)
    height = 0.6 * height + 0.4 * (0.5 + 0.5 * np.tanh((_blur(height, 2) - 0.5) * 3))
    k = 6.0 * strength * max(w, h) / 1024
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * k
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * k  # row 0 is the bottom in Blender: +rows = up (OpenGL)
    n = np.dstack([-dx, -dy, np.ones_like(dx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    ao = np.clip(1 - 2.5 * np.maximum(_blur(height, max(w, h) / 128) - height, 0), 0, 1)
    rough = np.clip(0.95 - 0.35 * height, 0.35, 1.0)
    color = np.clip(rgb * (0.55 + 0.45 * ao)[..., None], 0, 1)
    stem = name or os.path.splitext(os.path.basename(image))[0]
    folder = folder or os.path.join(os.path.dirname(os.path.abspath(image)), f"{stem}_pbr")
    os.makedirs(folder, exist_ok=True)

    def save(arr, suffix, gray=False):
        a = np.dstack([arr] * 3) if gray else arr
        out = np.dstack([a, np.ones((h, w))]).astype(np.float32)
        img = bpy.data.images.new(f"{stem}_{suffix}", w, h, alpha=False)
        img.pixels.foreach_set(out.ravel())
        path = os.path.join(folder, f"{stem}_{suffix}.png")
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
        return path

    m = pbr(f"M_{stem}")
    image_texture(m, save(color, "color"))
    image_texture(m, save(n * 0.5 + 0.5, "normal_gl"), input_name="Normal", non_color=True)
    image_texture(m, save(rough, "roughness", gray=True), input_name="Roughness", non_color=True)
    save(ao, "ao", gray=True)
    save(height, "height", gray=True)
    if obj is not None:
        assign(obj, m)
    return (f"{m.name}: color, normal, roughness from {os.path.basename(image)} ({w}x{h}"
            f"{', tiles' if seamless else ''}); {stem}_ao.png (Unity's Occlusion slot) and {stem}_height.png "
            f"are in {folder}")


_PRESETS = {
    # kind: (base colours, roughness, metallic, texture, scale, bump)
    "brick": (((0.45, 0.16, 0.10), (0.55, 0.22, 0.13), (0.78, 0.75, 0.70)), 0.85, 0.0, "brick", 3.0, 0.4),
    "roof_tiles": (((0.42, 0.10, 0.07), (0.52, 0.15, 0.09), (0.18, 0.06, 0.04)), 0.7, 0.0, "tiles", 2.5, 0.6),
    "wood": (((0.30, 0.17, 0.08), (0.45, 0.27, 0.13)), 0.6, 0.0, "wave", 2.0, 0.15),
    "plaster": (((0.80, 0.77, 0.70), (0.86, 0.83, 0.77)), 0.9, 0.0, "noise", 6.0, 0.1),
    "stone": (((0.32, 0.32, 0.31), (0.52, 0.51, 0.49)), 0.85, 0.0, "voronoi", 3.0, 0.5),
    "grass": (((0.10, 0.28, 0.06), (0.22, 0.42, 0.10)), 0.9, 0.0, "noise", 8.0, 0.2),
    "metal": (((0.6, 0.6, 0.62), (0.7, 0.7, 0.72)), 0.3, 1.0, "noise", 10.0, 0.05),
    "glass": (((0.55, 0.72, 0.85), (0.6, 0.78, 0.9)), 0.05, 0.0, None, 1.0, 0.0),
}


def preset(name, kind, scale=1.0, colors=None):
    """Procedural textured material: brick, roof_tiles, wood, plaster, stone, grass, metal or glass (no image files needed)."""
    if kind not in _PRESETS:
        raise ValueError(f"kind must be one of {sorted(_PRESETS)}")
    cols, rough, metal, tex, tscale, bump = _PRESETS[kind]
    cols = colors or cols
    m = pbr(name, cols[0], metallic=metal, roughness=rough)
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    b = _bsdf(m)
    for n in [n for n in nodes if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL")]:
        nodes.remove(n)
    m.diffuse_color = (*cols[0][:3], 1.0)
    if kind == "glass":
        for key, val in (("Transmission Weight", 1.0), ("Transmission", 1.0), ("IOR", 1.45)):
            if key in b.inputs:
                b.inputs[key].default_value = val
        b.inputs["Alpha"].default_value = 0.35
        return m
    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (tscale * scale,) * 3
    links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    if tex in ("brick", "tiles"):
        t = nodes.new("ShaderNodeTexBrick")
        t.inputs["Color1"].default_value = (*cols[0], 1)
        t.inputs["Color2"].default_value = (*cols[1], 1)
        t.inputs["Mortar"].default_value = (*cols[2], 1)
        if tex == "tiles":
            for key, val in (("Brick Width", 0.35), ("Row Height", 0.18), ("Mortar Size", 0.01)):
                if key in t.inputs:
                    t.inputs[key].default_value = val
            t.offset = 0.5
        links.new(mapping.outputs["Vector"], t.inputs["Vector"])
        color_out, fac_out = t.outputs["Color"], t.outputs["Fac"]
    else:
        t = nodes.new({"wave": "ShaderNodeTexWave", "noise": "ShaderNodeTexNoise", "voronoi": "ShaderNodeTexVoronoi"}[tex])
        if tex == "wave":
            t.inputs["Distortion"].default_value = 6.0
            t.inputs["Detail"].default_value = 3.0
        links.new(mapping.outputs["Vector"], t.inputs["Vector"])
        fac_out = t.outputs["Fac"] if "Fac" in t.outputs else t.outputs["Distance"]
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*cols[0], 1)
        ramp.color_ramp.elements[1].color = (*cols[1], 1)
        links.new(fac_out, ramp.inputs["Fac"])
        color_out = ramp.outputs["Color"]
    links.new(color_out, b.inputs["Base Color"])
    if bump:
        bn = nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump
        links.new(fac_out, bn.inputs["Height"])
        links.new(bn.outputs["Normal"], b.inputs["Normal"])
    return m


# --- baking: procedural / multi-material -> image textures Unity can use -------------------------

# colour and roughness are baked as emission of the Principled input itself, so glass and metal keep
# their real base colour (Blender's diffuse-colour pass turns them black)
# kind: (Principled input to emit, file label, bake type); "curvature" emits Cycles pointiness instead
_BAKE = {"color": ("Base Color", "BaseColor", "EMIT"), "roughness": ("Roughness", "Roughness", "EMIT"),
         "normal": (None, "Normal", "NORMAL"), "ao": (None, "AO", "AO"), "curvature": ("curvature", "Curvature", "EMIT"),
         "lighting": (None, "Lighting", "COMBINED")}


def _emit_input(m, socket_name):
    """Temporarily wire a Principled input into an Emission shader on the output. Returns an undo list."""
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) or \
        next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
    b = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if out is None:
        return []
    old = [l.from_socket for l in out.inputs["Surface"].links]
    em = nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    if socket_name == "curvature":  # pointiness 0.5 is flat; stretch so edges go white and creases dark
        geo, rng = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeMapRange")
        rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value = 0.4, 0.6
        links.new(geo.outputs["Pointiness"], rng.inputs["Value"])
        links.new(rng.outputs["Result"], em.inputs["Color"])
        em["draco_extra"] = [geo.name, rng.name]
    elif b is not None:
        src = b.inputs[socket_name]
        if src.links:
            links.new(src.links[0].from_socket, em.inputs["Color"])
        else:
            v = src.default_value
            em.inputs["Color"].default_value = (*v[:3], 1) if hasattr(v, "__len__") else (v, v, v, 1)
    else:
        em.inputs["Color"].default_value = (*m.diffuse_color[:3], 1)
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return [(m, em, out, old)]


def _emit_restore(undo):
    for m, em, out, old in undo:
        links = m.node_tree.links
        for n in em.get("draco_extra", []):
            m.node_tree.nodes.remove(m.node_tree.nodes[n])
        m.node_tree.nodes.remove(em)
        for s in old:
            links.new(s, out.inputs["Surface"])


def _out_folder(folder, sub):
    import os
    import tempfile

    if folder is None:
        base = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else tempfile.gettempdir()
        folder = os.path.join(base, sub)
    os.makedirs(folder, exist_ok=True)
    return folder


def _unique_meshes(objects):
    seen, out = set(), []
    for o in objects:
        o = bpy.data.objects[o] if isinstance(o, str) else o
        if o.type == "MESH" and o.data not in seen:
            seen.add(o.data)
            out.append(o)
    return out


def _edit_uv(objs, op):
    from ._runtime import quiet

    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    with quiet():
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        op()
        bpy.ops.object.mode_set(mode="OBJECT")


def _dilate(img, n):
    """Bake margin for all objects at once: grow the baked pixels (alpha 1) n px into the empty ones only."""
    import numpy as np

    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)
    for _ in range(n):
        done = a[..., 3] > 0
        if done.all():
            break
        acc, cnt = np.zeros((h, w, 3), np.float32), np.zeros((h, w), np.float32)
        for step in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            acc += np.roll(a[..., :3] * done[..., None], step, (0, 1))
            cnt += np.roll(done, step, (0, 1))
        grow = ~done & (cnt > 0)
        a[grow, :3] = acc[grow] / cnt[grow, None]
        a[grow, 3] = 1
    a[..., 3] = 1
    img.pixels.foreach_set(a.ravel())


def _bake(objs, name, size, folder, maps, margin):
    import math
    import os

    import numpy as np

    from ._runtime import quiet

    objs = _unique_meshes(objs)
    if not objs:
        return "nothing to bake: no meshes"
    bad = [m for m in maps if m not in _BAKE]
    if bad:
        raise ValueError(f"maps can be {sorted(_BAKE)}, not {bad}")
    sc = bpy.context.scene
    saved = (sc.render.engine, sc.cycles.samples if hasattr(sc, "cycles") else None)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 4  # a few samples per pixel anti-alias fine patterns like bricks
    folder = _out_folder(folder, "textures")
    blank = None
    for o in objs:
        if not any(s.material for s in o.material_slots):
            blank = blank or pbr("M_DracoBlank")
            assign(o, blank)
        me = o.data
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        me.uv_layers.active = me.uv_layers[0]
        src = me.uv_layers.new(name="DracoSrcUV")  # keeps the old layout for sampling
        src.active_render = True
        me.uv_layers.active = me.uv_layers[0]  # the bake writes here
    # one shared, non-overlapping layout across every object
    _edit_uv(objs, lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.01))
    paths = {}
    try:
        for kind in maps:
            socket, label, kind_type = _BAKE[kind]
            img = bpy.data.images.new(f"T_{name}_{label}", size, size, alpha=False)
            if kind not in ("color", "lighting"):
                img.colorspace_settings.name = "Non-Color"
            img.pixels.foreach_set(np.zeros(size * size * 4, np.float32))  # alpha 0 = not baked, for _dilate
            added = []
            for m in {s.material for o in objs for s in o.material_slots if s.material}:
                _nodes_on(m)
                n = m.node_tree.nodes.new("ShaderNodeTexImage")
                n.image = img
                m.node_tree.nodes.active = n
                added.append((m, n))
            bpy.ops.object.select_all(action="DESELECT")
            for o in objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = objs[0]
            undo = []
            try:
                if socket:
                    for m, _ in added:
                        undo += _emit_input(m, socket)
                sc.cycles.samples = 4 if kind_type in ("EMIT", "NORMAL") else 64  # light and AO need more rays
                kw = {"pass_filter": {"DIRECT", "INDIRECT", "DIFFUSE", "TRANSMISSION", "EMIT"}} \
                    if kind_type == "COMBINED" else {}  # no view-dependent gloss in a lightmap
                with quiet():
                    # Blender's own margin is per object and paints over the neighbouring objects' islands
                    bpy.ops.object.bake(type=kind_type, margin=0, use_clear=False, **kw)
                _dilate(img, margin)
            finally:
                _emit_restore(undo)
                for m, n in added:
                    m.node_tree.nodes.remove(n)
            path = os.path.join(folder, f"T_{name}_{label}.png")
            img.filepath_raw = path
            img.file_format = "PNG"
            _runtime.check_write(path)
            img.save()
            paths[kind] = path
    finally:
        sc.render.engine = saved[0]
        if saved[1] is not None:
            sc.cycles.samples = saved[1]
        for o in objs:
            me = o.data
            me.uv_layers[0].active_render = True
            if "DracoSrcUV" in me.uv_layers:
                me.uv_layers.remove(me.uv_layers["DracoSrcUV"])
    for old in (f"M_{name}", f"M_{name}_Prelit"):
        if old in bpy.data.materials:
            bpy.data.materials.remove(bpy.data.materials[old])
    m = pbr(f"M_{name}", roughness=0.8)
    if "lighting" in paths:
        _prelit(m, paths["lighting"])
    elif "color" in paths:
        image_texture(m, paths["color"], "Base Color")
    if "roughness" in paths:
        image_texture(m, paths["roughness"], "Roughness", non_color=True)
    if "normal" in paths:
        image_texture(m, paths["normal"], "Normal", non_color=True)
    for o in objs:
        assign(o, m)
    files = ", ".join(os.path.basename(p) for p in paths.values())
    return f"M_{name}: {len(objs)} mesh{'es' if len(objs) != 1 else ''}, 1 material, {size}px ({files}) in {folder}"


def _prelit(m, path):
    """Lighting already in the texture: renders as an emission in Blender; the inactive Principled output is what
    FBX/glTF export, and the Unity import script swaps materials named *_Prelit to an unlit shader."""
    image_texture(m, path, "Base Color")
    nt = m.node_tree
    plain = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    em, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    out.is_active_output = True
    plain.label = "Export"
    m.name = m.name + "_Prelit"


def bake(obj, size=1024, maps=("color",), folder=None, name=None, margin=8):
    """Bake an object's materials (procedural or several) into image textures and one material for Unity; maps: color,
    roughness, normal, ao, curvature, lighting (light and shadow from the scene: unlit, pre-lit material)."""
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    base = name or obj.name.removeprefix("SM_")
    return _bake([obj], base, size, folder, maps, margin)


def atlas(objects, name="Atlas", size=2048, maps=("color",), folder=None, margin=8):
    """Pack many objects' materials into one shared texture and one material (one draw call batch on mobile)."""
    return _bake(list(objects), name, size, folder, maps, margin)


def project(obj, image, camera=None, size=1024, folder=None, name=None):
    """Project a photo or concept art through a camera onto `obj` and bake it into the object's own texture
    (T_<name>_Color.png, one material). Line the camera up with the picture first (camera background image helps).
    Faces the camera can't see keep their current material colour. Returns the bake summary."""
    from bpy_extras.object_utils import world_to_camera_view

    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    sc = bpy.context.scene
    cam = bpy.data.objects[camera] if isinstance(camera, str) else (camera or sc.camera)
    if cam is None or cam.type != "CAMERA":
        raise ValueError("needs a camera: pass camera= or set the scene camera")
    img = bpy.data.images.load(image, check_existing=True)
    me = obj.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    if not me.materials:
        me.materials.append(pbr("M_DracoBlank"))
    me.uv_layers.active = me.uv_layers[0]
    proj = me.uv_layers.new(name="DracoProjection")
    m = pbr(f"M_{obj.name}_Projection", roughness=0.8)
    tex = image_texture(m, image)
    tex.extension = "CLIP"
    uvn = m.node_tree.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = proj.name
    m.node_tree.links.new(uvn.outputs["UV"], tex.inputs["Vector"])
    me.materials.append(m)
    slot = len(me.materials) - 1
    res = sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = *img.size, 100  # frame = image
    bpy.context.view_layer.update()
    mw, inv = obj.matrix_world, obj.matrix_world.inverted()
    eye = inv @ cam.matrix_world.translation
    seen = 0
    try:
        for p in me.polygons:
            for li in p.loop_indices:
                c = world_to_camera_view(sc, cam, mw @ me.vertices[me.loops[li].vertex_index].co)
                proj.data[li].uv = (c.x, c.y)
            # shortcut: perspective cameras only, and a face counts as seen when the ray to its centre hits it
            d = (p.center - eye).normalized()
            hit, _, _, idx = obj.ray_cast(eye, d)
            if hit and idx == p.index and d.dot(p.normal) < 0:
                p.material_index = slot
                seen += 1
    finally:
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = res
    try:
        out = _bake([obj], name or obj.name.removeprefix("SM_"), size, folder, ("color",), 8)
    finally:
        me.uv_layers.remove(me.uv_layers["DracoProjection"])
        bpy.data.materials.remove(m)
    return f"{seen}/{len(me.polygons)} faces in view; {out}"


# --- palette: one tiny texture + one material for a whole low-poly game --------------------------

PALETTE = {
    "white": (0.85, 0.85, 0.82), "light": (0.6, 0.6, 0.58), "stone": (0.32, 0.32, 0.31), "dark": (0.04, 0.04, 0.05),
    "wood": (0.33, 0.18, 0.08), "dark_wood": (0.15, 0.07, 0.03), "brick": (0.5, 0.14, 0.08), "roof": (0.45, 0.06, 0.04),
    "sand": (0.72, 0.6, 0.38), "yellow": (0.95, 0.7, 0.08), "orange": (0.9, 0.3, 0.04), "grass": (0.12, 0.35, 0.06),
    "leaf": (0.05, 0.22, 0.04), "water": (0.03, 0.25, 0.45), "sky": (0.35, 0.6, 0.85), "pink": (0.9, 0.35, 0.5),
    "skin": (0.8, 0.5, 0.35), "blue": (0.05, 0.12, 0.6), "red": (0.7, 0.03, 0.03), "purple": (0.3, 0.08, 0.5),
}
_GRID = 8  # 8 x 8 cells = 64 colours


def _srgb(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _palette_colors(m):
    import json

    return [tuple(c) for c in json.loads(m.get("draco_palette", "[]"))]


def _palette_paint_image(m, img):
    import numpy as np

    cols = _palette_colors(m)
    size = img.size[0]
    cell = size // _GRID
    px = np.zeros((size, size, 4), dtype=np.float32)
    px[..., 3] = 1.0
    for i, c in enumerate(cols):
        x, y = i % _GRID, i // _GRID
        px[y * cell:(y + 1) * cell, x * cell:(x + 1) * cell, :3] = [_srgb(v) for v in c[:3]]
    img.pixels.foreach_set(px.ravel())
    img.update()
    if img.filepath_raw:
        _runtime.check_write(img.filepath_raw)
        img.save()


def palette(name="M_Palette", size=256, folder=None):
    """Get or create the shared palette material: one small texture of flat colours (T_Palette.png), point-filtered."""
    import json
    import os

    m = bpy.data.materials.get(name)
    if m is not None and m.get("draco_palette"):
        return m
    m = pbr(name, roughness=0.85)
    m["draco_palette"] = json.dumps([list(c) for c in PALETTE.values()])
    img = bpy.data.images.get("T_Palette") or bpy.data.images.new("T_Palette", size, size, alpha=False)
    img.filepath_raw = os.path.join(_out_folder(folder, "textures"), "T_Palette.png")
    img.file_format = "PNG"
    _palette_paint_image(m, img)
    tex = image_texture(m, img.filepath_raw, "Base Color")
    tex.interpolation = "Closest"
    return m


def _cell_uv(m, color):
    """UV centre of a palette cell; named colour, or an RGB that gets added if new."""
    import json

    cols = _palette_colors(m)
    if isinstance(color, str):
        if color not in PALETTE:
            raise ValueError(f"unknown colour {color!r}; use one of {sorted(PALETTE)} or an RGB tuple")
        rgb = PALETTE[color]
    else:
        rgb = tuple(round(float(v), 3) for v in color[:3])
    try:
        i = next(k for k, c in enumerate(cols) if max(abs(a - b) for a, b in zip(c, rgb)) < 0.01)
    except StopIteration:
        if len(cols) >= _GRID * _GRID:  # full: nearest existing colour
            i = min(range(len(cols)), key=lambda k: sum((a - b) ** 2 for a, b in zip(cols[k], rgb)))
        else:
            cols.append(rgb)
            m["draco_palette"] = json.dumps([list(c) for c in cols])
            img = bpy.data.images.get("T_Palette")
            if img is not None:
                _palette_paint_image(m, img)
            i = len(cols) - 1
    x, y = i % _GRID, i // _GRID
    return ((x + 0.5) / _GRID, (y + 0.5) / _GRID)


def _uv_faces(obj, face_uvs):
    me = obj.data
    uv = me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")
    for p, (u, v) in face_uvs:
        for li in me.polygons[p].loop_indices:
            uv.data[li].uv = (u, v)


def paint(obj, color, faces=None):
    """Colour an object (or face indices) from the palette: named colour like 'brick' or any RGB. One material per object."""
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    m = palette()
    if list(obj.data.materials) != [m]:
        assign(obj, m)
    uv = _cell_uv(m, color)
    idx = range(len(obj.data.polygons)) if faces is None else faces
    _uv_faces(obj, [(i, uv) for i in idx])
    return obj


def _base_color(m):
    if m is None:
        return (0.8, 0.8, 0.8)
    if m.node_tree is not None:
        b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if b is not None:
            return tuple(b.inputs["Base Color"].default_value[:3])
    return tuple(m.diffuse_color[:3])


def to_palette(objects):
    """Convert objects to the one palette material, keeping each face's material colour (flat colours, 1 draw call)."""
    objs = _unique_meshes(objects)
    m = palette()
    n = 0
    for o in objs:
        mats = [s.material for s in o.material_slots]
        cells = [_cell_uv(m, _base_color(x)) for x in mats] or [_cell_uv(m, (0.8, 0.8, 0.8))]
        face_uvs = [(p.index, cells[min(p.material_index, len(cells) - 1)]) for p in o.data.polygons]
        assign(o, m)
        _uv_faces(o, face_uvs)
        n += 1
    return f"{n} mesh{'es' if n != 1 else ''} -> {m.name} ({len(_palette_colors(m))} colours in T_Palette)"


def trim_sheet(objects, name="Trim", size=1024, tile=2.0, folder=None):
    """One trim sheet for a set such as a building kit: each material on the objects becomes a horizontal strip of
    T_<name>.png (its colour, darker trim at the strip edges), and every face is box-mapped into its strip: U repeats
    every `tile` m along the surface, the face's height (depth for floors) fills the strip. All objects end up on one
    material M_<name>: one texture, one draw call. Returns {material name: (v_min, v_max)}."""
    import numpy as np

    objs = _unique_meshes(objects)
    srcs = []
    for o in objs:
        for sl in o.material_slots:
            if sl.material not in srcs:
                srcs.append(sl.material)
    srcs = srcs or [None]
    h = size // len(srcs)
    # trim: rows darken toward each strip edge, a light bevel line just inside
    t = (np.arange(h) + 0.5) / h
    shade = 1 - 0.45 * np.clip(1 - np.minimum(t, 1 - t) / 0.08, 0, 1) + 0.12 * (np.abs(np.minimum(t, 1 - t) - 0.1) < 0.012)
    px = np.ones((size, size, 4), dtype=np.float32)
    strips = {}
    for k, m in enumerate(srcs):
        c = np.array([_srgb(v) for v in _base_color(m)], dtype=np.float32)
        px[k * h:(k + 1) * h, :, :3] = np.clip(shade[:, None, None] * c, 0, 1)
        strips[m.name if m else "none"] = (k * h / size, (k + 1) * h / size)
    img = bpy.data.images.get(f"T_{name}") or bpy.data.images.new(f"T_{name}", size, size, alpha=False)
    if tuple(img.size) != (size, size):
        img.scale(size, size)
    img.filepath_raw = os.path.join(_out_folder(folder, "textures"), f"T_{name}.png")
    img.file_format = "PNG"
    img.pixels.foreach_set(px.ravel())
    _runtime.check_write(img.filepath_raw)
    img.save()
    out = pbr(f"M_{name}", roughness=0.8)
    if not any(n.type == "TEX_IMAGE" for n in out.node_tree.nodes):
        image_texture(out, img.filepath_raw)
    pad = 2 / size  # keep bilinear filtering off the neighbouring strip
    for o in objs:
        me = o.data
        names = [sl.material.name if sl.material else "none" for sl in o.material_slots] or ["none"]
        uv = me.uv_layers[0] if me.uv_layers else me.uv_layers.new(name="UVMap")
        mw = o.matrix_world
        for p in me.polygons:
            n = (mw.to_3x3() @ p.normal)
            ax = max(range(3), key=lambda i: abs(n[i]))
            cos = [mw @ me.vertices[me.loops[li].vertex_index].co for li in p.loop_indices]
            ua, va = ((0, 1) if ax == 2 else (1 - ax, 2))  # floors: x, y; walls: the horizontal axis, z
            lo, hi = min(c[va] for c in cos), max(c[va] for c in cos)
            v0, v1 = strips[names[min(p.material_index, len(names) - 1)]]
            for li, c in zip(p.loop_indices, cos):
                f = (c[va] - lo) / max(hi - lo, 1e-6)
                uv.data[li].uv = (c[ua] / tile, v0 + pad + f * (v1 - v0 - 2 * pad))
            p.material_index = 0
        assign(o, out)
    return strips


def decal(target, image, point, size=0.5, offset=0.002, name=None):
    """Stick an image (PNG with alpha: a sign, graffiti, a crack) on `target` at the surface point nearest `point`
    (world): a quad `size` m wide (height from the image's aspect), `offset` m off the surface, facing out,
    parented to the target. Returns the decal object."""
    from mathutils import Vector

    target = bpy.data.objects[target] if isinstance(target, str) else target
    inv = target.matrix_world.inverted()
    ok, loc, nrm, _ = target.closest_point_on_mesh(inv @ Vector(point))
    if not ok:
        raise ValueError(f"{target.name} has no surface to put a decal on")
    loc = target.matrix_world @ loc
    nrm = (inv.transposed().to_3x3() @ nrm).normalized()
    img = bpy.data.images.load(image, check_existing=True)
    stem = os.path.splitext(os.path.basename(image))[0]
    w, hgt = size / 2, size / 2 * img.size[1] / max(img.size[0], 1)
    me = bpy.data.meshes.new(name or f"SM_Decal_{stem}")
    me.from_pydata([(-w, -hgt, 0), (w, -hgt, 0), (w, hgt, 0), (-w, hgt, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for li, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = c
    m = bpy.data.materials.get(f"M_Decal_{stem}")
    if m is None:
        m = pbr(f"M_Decal_{stem}", roughness=0.7)
        tex = image_texture(m, image)
        m.node_tree.links.new(tex.outputs["Alpha"], _bsdf(m).inputs["Alpha"])
    me.materials.append(m)
    o = bpy.data.objects.new(me.name, me)
    for col in target.users_collection:
        col.objects.link(o)
    rot = nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()  # quad faces out, image top toward world up on walls
    rot.translation = loc + nrm * offset
    o.matrix_world = rot
    o.parent = target
    o.matrix_parent_inverse = target.matrix_world.inverted()
    return o


def bake_detail(high, low, size=1024, maps=("normal", "ao"), folder=None, name=None, extrusion=None, ray=None,
                margin=16):
    """High-to-low bake: normal (tangent), AO and color from a detailed mesh onto its low-poly; cage and ray distance set from size."""
    import math
    import os

    from ._runtime import quiet

    high = bpy.data.objects[high] if isinstance(high, str) else high
    low = bpy.data.objects[low] if isinstance(low, str) else low
    labels = {"normal": "Normal", "ao": "AO", "color": "Color"}
    bad = [m for m in maps if m not in labels]
    if bad:
        raise ValueError(f"maps can be {sorted(labels)}, not {bad}")
    name = name or low.name.removeprefix("SM_")
    folder = _out_folder(folder, "textures")
    if not low.data.uv_layers:
        low.data.uv_layers.new(name="UVMap")
        _edit_uv([low], lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02))
    if not any(s.material for s in low.material_slots):
        assign(low, pbr(f"M_{name}", roughness=0.6))
    diag = max(low.dimensions.length, 1e-3)
    sc = bpy.context.scene
    b = sc.render.bake
    saved = (sc.render.engine, sc.cycles.samples, b.use_selected_to_active, b.cage_extrusion, b.max_ray_distance,
             b.normal_space, b.margin)
    sc.render.engine = "CYCLES"
    b.use_selected_to_active = True
    b.cage_extrusion = extrusion if extrusion is not None else diag * 0.02
    b.max_ray_distance = ray if ray is not None else diag * 0.06
    b.normal_space = "TANGENT"
    b.margin = margin
    hidden = high.hide_render
    high.hide_render = False
    paths = {}
    try:
        for kind in maps:
            sc.cycles.samples = 32 if kind == "ao" else 4
            img = bpy.data.images.new(f"T_{name}_{labels[kind]}", size, size, alpha=False)
            if kind != "color":
                img.colorspace_settings.name = "Non-Color"
            added = []
            for m in {s.material for s in low.material_slots if s.material}:
                _nodes_on(m)
                n = m.node_tree.nodes.new("ShaderNodeTexImage")
                n.image = img
                m.node_tree.nodes.active = n
                added.append((m, n))
            bpy.ops.object.select_all(action="DESELECT")
            high.select_set(True)
            low.select_set(True)
            bpy.context.view_layer.objects.active = low
            try:
                with quiet():
                    bpy.ops.object.bake(type={"normal": "NORMAL", "ao": "AO", "color": "DIFFUSE"}[kind],
                                        pass_filter={"COLOR"}, use_selected_to_active=True, use_clear=True)
            finally:
                for m, n in added:
                    m.node_tree.nodes.remove(n)
            path = os.path.join(folder, f"{img.name}.png")
            img.filepath_raw, img.file_format = path, "PNG"
            _runtime.check_write(path)
            img.save()
            bpy.data.images.remove(img)
            paths[kind] = path
    finally:
        sc.render.engine, sc.cycles.samples = saved[:2]
        b.use_selected_to_active, b.cage_extrusion, b.max_ray_distance, b.normal_space, b.margin = saved[2:]
        high.hide_render = hidden
    for m in {s.material for s in low.material_slots if s.material}:
        if "color" in paths:
            image_texture(m, paths["color"], "Base Color")
        if "normal" in paths:
            image_texture(m, paths["normal"], "Normal", non_color=True)
    return f"{name}: baked {', '.join(os.path.basename(p) for p in paths.values())} ({size}px) from {high.name} in {folder}" + \
        ("; wired into the material" if {"normal", "color"} & set(paths) else "")


def vertex_ao(objects, distance=1.0, samples=64, gradient=0.3, name="AO"):
    """Bake ambient occlusion (from the whole scene) times a bottom-dark height gradient into a colour attribute,
    multiplied into each material's Base Color. Shading with no textures: survives FBX/GLB as vertex colours."""
    import numpy as np

    from ._runtime import quiet

    objs = _unique_meshes(objects)
    sc = bpy.context.scene
    world = sc.world or bpy.data.worlds.new("World")
    sc.world = world
    saved = (sc.render.engine, sc.cycles.samples, world.light_settings.distance, sc.render.bake.target)
    sc.render.engine, sc.cycles.samples, world.light_settings.distance = "CYCLES", samples, distance
    for o in objs:
        attr = o.data.color_attributes.get(name) or o.data.color_attributes.new(name, "BYTE_COLOR", "POINT")
        o.data.color_attributes.active_color = attr
        if not o.material_slots:
            assign(o, pbr(f"M_{o.name.removeprefix('SM_')}"))
    try:
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        with quiet():
            bpy.ops.object.bake(type="AO", target="VERTEX_COLORS", use_clear=True)
    finally:
        sc.render.engine, sc.cycles.samples, world.light_settings.distance, sc.render.bake.target = saved
    for o in objs:
        attr = o.data.color_attributes[name]
        col = np.zeros(len(attr.data) * 4, np.float32)
        attr.data.foreach_get("color", col)
        col = col.reshape(-1, 4)
        z = np.array([(o.matrix_world @ v.co).z for v in o.data.vertices])
        t = (z - z.min()) / np.ptp(z) if np.ptp(z) > 1e-4 else np.ones_like(z)  # flat ground: no gradient
        col[:, :3] *= (1 - gradient * (1 - t))[:, None]
        col[:, 3] = 1
        attr.data.foreach_set("color", col.ravel())
        for m in {s.material for s in o.material_slots if s.material}:
            _nodes_on(m)
            nt = m.node_tree
            if f"draco_{name}" in nt.nodes:
                continue
            # shortcut: other objects sharing this material without the attribute render black; run vertex_ao on them too
            bsdf = _bsdf(m)
            ca = nt.nodes.new("ShaderNodeVertexColor")
            ca.layer_name = name
            mix = nt.nodes.new("ShaderNodeMix")
            mix.name, mix.data_type, mix.blend_type = f"draco_{name}", "RGBA", "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            base = bsdf.inputs["Base Color"]
            if base.is_linked:
                nt.links.new(base.links[0].from_socket, mix.inputs["A"])
            else:
                mix.inputs["A"].default_value = base.default_value
            nt.links.new(ca.outputs["Color"], mix.inputs["B"])
            nt.links.new(mix.outputs["Result"], base)
    return f"{len(objs)} meshes: AO (distance {distance} m) x height gradient baked into colour attribute '{name}'"


LIBRARY = os.path.expanduser("~/.draco-blender-mcp/materials")


def _lib_file(name, folder):
    return os.path.join(os.path.abspath(folder or LIBRARY), re.sub(r"[^\w.-]", "_", name) + ".blend")


def save_to_library(materials, folder=None):
    """Save materials (names or objects) to a library folder, one .blend each, marked as assets. Add the folder in
    Preferences > File Paths > Asset Libraries to drag them from the Asset Browser, or use from_library(name)."""
    if isinstance(materials, (str, bpy.types.Material)):
        materials = [materials]
    out = []
    for m in materials:
        m = bpy.data.materials[m] if isinstance(m, str) else m
        path = _lib_file(m.name, folder)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        was_asset = m.asset_data is not None
        m.asset_mark()
        # shortcut: image textures are stored as absolute paths, not packed; pack first if the library must travel
        _runtime.check_write(path)
        bpy.data.libraries.write(path, {m}, path_remap="ABSOLUTE", fake_user=True)
        if not was_asset:
            m.asset_clear()
        out.append(path)
    return f"{len(out)} material(s) -> {os.path.dirname(out[0]) if out else folder or LIBRARY}"


def from_library(name=None, folder=None):
    """A material from the library, appended into this file (reused if already here). No name: the saved names."""
    if name is None:
        d = os.path.abspath(folder or LIBRARY)
        return sorted(f[:-6] for f in os.listdir(d) if f.endswith(".blend")) if os.path.isdir(d) else []
    if name in bpy.data.materials and bpy.data.materials[name].library is None:
        return bpy.data.materials[name]
    path = _lib_file(name, folder)
    if not os.path.exists(path):
        raise FileNotFoundError(f"no material '{name}' in {os.path.dirname(path)}; saved: {from_library(None, folder)}")
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.materials = [n for n in src.materials if n == name] or src.materials[:1]
    return dst.materials[0]


def _cel(m, steps):
    """Add an EEVEE-only cel output; the Principled -> Output pair stays for Cycles and the FBX/glTF exporters."""
    nt = m.node_tree
    if any(n.label == "Draco Toon" for n in nt.nodes):
        return
    b = _bsdf(m)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if b is None or out is None:
        return
    out.target = "CYCLES"
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    els = ramp.color_ramp.elements
    for i in range(1, steps):
        e = els[i] if i < len(els) else els.new(0.0)
        e.position = i / steps * 0.5  # Shader to RGB of a white diffuse rarely goes above ~0.5
        e.color = (*(((i + 1) / steps,) * 3), 1)
    els[0].color = (1 / steps, 1 / steps, 1 / steps, 1)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    emit = nt.nodes.new("ShaderNodeEmission")
    eevee = nt.nodes.new("ShaderNodeOutputMaterial")
    eevee.target, eevee.label = "EEVEE", "Draco Toon"
    base = b.inputs["Base Color"]
    if base.is_linked:
        nt.links.new(base.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = base.default_value
    nt.links.new(diff.outputs[0], rgb.inputs[0])
    nt.links.new(rgb.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], mix.inputs[7])
    nt.links.new(mix.outputs[2], emit.inputs[0])
    nt.links.new(emit.outputs[0], eevee.inputs[0])


def _ink(color):
    """Outline material: near (reversed) faces transparent so only the rim shows, in Cycles too, which ignores
    backface culling. A second, inactive output keeps a plain Principled pair for the FBX/glTF exporters."""
    m = pbr("M_Outline", color, roughness=1.0)
    m.use_backface_culling = True
    nt = m.node_tree
    if not any(n.type == "MIX_SHADER" for n in nt.nodes):
        b, plain = _bsdf(m), next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        geo, clear, mix = (nt.nodes.new(t) for t in ("ShaderNodeNewGeometry", "ShaderNodeBsdfTransparent",
                                                     "ShaderNodeMixShader"))
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        nt.links.new(b.outputs[0], mix.inputs[1])
        nt.links.new(clear.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
        out.is_active_output = True
        plain.label = "Export"
    return m


def toon(objects, steps=3, outline=0.02, outline_color=(0.02, 0.02, 0.03, 1)):
    """Cel shading (EEVEE, `steps` light bands) and an inverted-hull outline `outline` m thick for meshes. The hull
    is a child object <name>_Outline with reversed faces, so it shows in Unity or any engine with plain backface
    culling and deforms with the same armature. outline=0 skips it. Returns the outline objects."""
    if isinstance(objects, bpy.types.Object):
        objects = [objects]
    import bmesh
    ink = _ink(outline_color)
    hulls = []
    for o in objects:
        if o.type != "MESH" or o.name.endswith("_Outline"):
            continue
        for slot in o.material_slots:
            if slot.material and slot.material.node_tree:
                _cel(slot.material, steps)
        if not outline:
            continue
        old = bpy.data.objects.get(f"{o.name}_Outline")
        if old is not None:
            bpy.data.objects.remove(old)
        h = o.copy()
        h.data = o.data.copy()
        h.name = h.data.name = f"{o.name}_Outline"
        bm = bmesh.new()
        bm.from_mesh(h.data)
        s = max(sum(o.scale) / 3, 1e-6)
        for v in bm.verts:
            v.co += v.normal * (outline / s * min(v.calc_shell_factor(), 3.0))  # even thickness at corners
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(h.data)
        bm.free()
        h.data.materials.clear()
        h.data.materials.append(ink)
        for ray in ("shadow", "diffuse", "glossy", "transmission", "volume_scatter"):
            setattr(h, f"visible_{ray}", False)  # camera only: in Cycles the hull would shade the model inside it
        for c in o.users_collection:
            c.objects.link(h)
        if o.parent is None:
            h.parent = o
            h.location, h.rotation_euler, h.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
        hulls.append(h)
    return hulls
