"""Materials: quick PBR, assignment, mobile-friendly checks."""

import bpy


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
        for f in sorted(files):
            stem = os.path.splitext(f)[0].lower()
            if any(stem.endswith(k) or f"_{k}_" in stem or f"_{k}" in stem for k in keys) and f not in used.values():
                image_texture(m, os.path.join(folder, f), input_name=socket, non_color=socket != "Base Color")
                used[socket] = f
                break
    if obj is not None:
        assign(obj, m)
    return f"{m.name}: " + ", ".join(f"{k}={v}" for k, v in used.items()) if used else f"{m.name}: no textures matched"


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
