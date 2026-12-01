"""Compact scene queries. Return small lists/dicts, never full dumps."""

import fnmatch

import bpy

from ._runtime import quiet


def objects(pattern="*", type=None, selected=False):
    """Objects matching a name glob, optional type ('MESH', 'LIGHT'...) and selection filter."""
    pool = bpy.context.selected_objects if selected else bpy.context.scene.objects
    out = []
    for o in pool:
        if type and o.type != type.upper():
            continue
        if fnmatch.fnmatchcase(o.name, pattern):
            out.append(o)
    return out


def tris(obj):
    """Triangle count of a mesh object after modifiers."""
    if obj.type != "MESH":
        return 0
    deps = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(deps).to_mesh()
    try:
        return sum(len(p.vertices) - 2 for p in mesh.polygons)
    finally:
        obj.evaluated_get(deps).to_mesh_clear()


def summary(pattern="*", type=None, limit=40):
    """One line per object: name, type, location, dimensions, tris. Capped at `limit`."""
    rows = []
    objs = objects(pattern, type)
    for o in objs[:limit]:
        loc = ",".join(f"{v:.2f}" for v in o.location)
        dim = ",".join(f"{v:.2f}" for v in o.dimensions)
        t = f" tris={tris(o)}" if o.type == "MESH" else ""
        rows.append(f"{o.name} [{o.type}] loc=({loc}) dim=({dim}){t}")
    if len(objs) > limit:
        rows.append(f"...{len(objs) - limit} more (narrow with pattern/type)")
    return "\n".join(rows) if rows else "no objects match"


def stats():
    """Scene totals: object counts by type, total tris, materials, images."""
    counts = {}
    total = 0
    for o in bpy.context.scene.objects:
        counts[o.type] = counts.get(o.type, 0) + 1
        if o.type == "MESH":
            total += tris(o)
    return {
        "scene": bpy.context.scene.name,
        "objects": counts,
        "tris": total,
        "materials": len(bpy.data.materials),
        "images": len(bpy.data.images),
    }


def clear(keep_camera=False, keep_lights=False):
    """Delete all objects in the scene (optionally keep cameras/lights) and purge orphan data."""
    for o in list(bpy.context.scene.objects):
        if keep_camera and o.type == "CAMERA":
            continue
        if keep_lights and o.type == "LIGHT":
            continue
        bpy.data.objects.remove(o, do_unlink=True)
    with quiet():
        bpy.ops.outliner.orphans_purge(do_recursive=True)
    return "cleared"


def collection(name):
    """Get or create a collection linked to the scene."""
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def move_to(obj, collection_name):
    """Move an object into a collection (created if missing)."""
    col = collection(collection_name)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def _copy(obj, linked=True):
    dup = obj.copy()
    if not linked and obj.data is not None:
        dup.data = obj.data.copy()
    for c in obj.users_collection:
        c.objects.link(dup)
    return dup


def grid(obj, rows, cols, spacing=2.0, linked=True, name=None):
    """Copy an object into a rows x cols grid on the ground (linked copies share one mesh). Returns the objects."""
    base = name or obj.name
    sx, sy = (spacing, spacing) if not isinstance(spacing, (tuple, list)) else spacing
    origin = obj.location.copy()
    out = []
    for r in range(rows):
        for c in range(cols):
            o = obj if (r, c) == (0, 0) else _copy(obj, linked)
            o.location = (origin.x + c * sx, origin.y + r * sy, origin.z)
            o.name = f"{base}_{r * cols + c:02d}"
            out.append(o)
    return out


def scatter(obj, count, area=(10, 10), seed=0, rotate=True, scale=(0.8, 1.2), linked=True, min_distance=0.0):
    """Scatter linked copies of an object randomly over an area (x, y) around the origin, with random yaw and scale."""
    import math
    import random

    rnd = random.Random(seed)
    placed, out = [], []
    tries = 0
    while len(out) < count and tries < count * 30:
        tries += 1
        x = rnd.uniform(-area[0] / 2, area[0] / 2)
        y = rnd.uniform(-area[1] / 2, area[1] / 2)
        if min_distance and any((x - px) ** 2 + (y - py) ** 2 < min_distance ** 2 for px, py in placed):
            continue
        o = _copy(obj, linked)
        o.location = (x, y, obj.location.z)
        if rotate:
            o.rotation_euler.z = rnd.uniform(0, 2 * math.pi)
        s = rnd.uniform(*scale)
        o.scale = (obj.scale.x * s, obj.scale.y * s, obj.scale.z * s)
        o.name = f"{obj.name}_s{len(out):02d}"
        placed.append((x, y))
        out.append(o)
    return out
