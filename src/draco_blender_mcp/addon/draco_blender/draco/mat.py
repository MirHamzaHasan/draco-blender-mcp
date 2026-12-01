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
