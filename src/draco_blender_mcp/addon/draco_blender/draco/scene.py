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


def measure(objects=None, unit="mm", digits=1):
    """Size along each object's own axes, volume and surface area per mesh, in unit (mm, cm, m, in, ft)."""
    import bmesh

    from .mesh import UNITS

    k = UNITS[unit]
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in (objects or bpy.context.scene.objects)]
    deps = bpy.context.evaluated_depsgraph_get()
    lines = []
    for o in objs:
        if o.type != "MESH":
            continue
        bm = bmesh.new()
        bm.from_object(o, deps)
        bm.transform(o.matrix_world)
        area = sum(f.calc_area() for f in bm.faces) / k ** 2
        closed = all(e.is_manifold for e in bm.edges)
        vol = bm.calc_volume(signed=False) / k ** 3 if closed else None
        bm.free()
        size = " x ".join(f"{v / k:.{digits}f}" for v in o.dimensions)
        lines.append(f"{o.name}: {size} {unit}, area {area:.{digits}f} {unit}2, "
                     + (f"volume {vol:.{digits}f} {unit}3" if closed else "open mesh, no volume"))
    return "\n".join(lines) or "no meshes"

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


def snap(objects, grid=2.0, angle=90.0, z=None):
    """Snap kit pieces: X/Y to multiples of `grid`, yaw to multiples of `angle` degrees (z too when z=step is given)."""
    import math

    step = math.radians(angle)
    for o in objects:
        o = bpy.data.objects[o] if isinstance(o, str) else o
        x, y, zz = o.location
        o.location = (round(x / grid) * grid, round(y / grid) * grid, round(zz / z) * z if z else zz)
        o.rotation_euler.z = round(o.rotation_euler.z / step) * step
    return f"snapped {len(objects)} to a {grid} m grid, {angle:g} deg turns"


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


def _world_bvh(o, dg):
    import bmesh
    from mathutils.bvhtree import BVHTree

    bm = bmesh.new()
    bm.from_object(o, dg)
    bm.transform(o.matrix_world)
    verts = [v.co.copy() for v in bm.verts]
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree, verts


def _inside(p, tree):
    """Point inside a closed mesh: odd number of surface crossings along +X."""
    from mathutils import Vector

    d, hits, o = Vector((1, 0.0137, 0.0071)).normalized(), 0, p.copy()  # slightly off-axis: no grazing edges
    for _ in range(64):
        loc, _, _, dist = tree.ray_cast(o, d)
        if loc is None:
            break
        hits += 1
        o = loc + d * 1e-5
    return hits % 2 == 1


def relations(objects=None, tol=0.002):
    """How meshes sit in the scene, from geometry (no screenshot): rests on, touches, overlaps (with depth), inside,
    on the ground, floating. One line per finding."""
    objs = objects or [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()]
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objs]
    dg = bpy.context.evaluated_depsgraph_get()
    data = {o.name: _world_bvh(o, dg) for o in objs}
    box = {}
    for o in objs:
        vs = data[o.name][1]
        box[o.name] = ([min(v[i] for v in vs) for i in range(3)], [max(v[i] for v in vs) for i in range(3)])
    lines, contact = [], set()

    def sample(vs):  # shortcut: at most 1500 vertices per object are tested, enough for props, not for scans
        return vs[:: max(1, len(vs) // 1500)]

    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            (alo, ahi), (blo, bhi) = box[a.name], box[b.name]
            if any(alo[k] > bhi[k] + tol or blo[k] > ahi[k] + tol for k in range(3)):
                continue
            (ta, va), (tb, vb) = data[a.name], data[b.name]
            a_in = [v for v in sample(va) if _inside(v, tb)]
            b_in = [v for v in sample(vb) if _inside(v, ta)]
            if va and len(a_in) == len(sample(va)) and not ta.overlap(tb):
                lines.append(f"{a.name} is inside {b.name}")
                continue
            if vb and len(b_in) == len(sample(vb)) and not ta.overlap(tb):
                lines.append(f"{b.name} is inside {a.name}")
                continue
            depth = max([tb.find_nearest(v)[3] for v in a_in] + [ta.find_nearest(v)[3] for v in b_in] + [0.0])
            if depth > tol:
                lines.append(f"{a.name} overlaps {b.name} by {depth:.3f} m")
                contact.update((a.name, b.name))  # held up by what it's stuck in, not floating
                continue
            gap = min(min(tb.find_nearest(v)[3] for v in sample(va)), min(ta.find_nearest(v)[3] for v in sample(vb)))
            if gap > tol:
                continue
            contact.update((a.name, b.name))
            top, low = (a, b) if (alo[2] + ahi[2]) > (blo[2] + bhi[2]) else (b, a)
            if abs(box[top.name][0][2] - box[low.name][1][2]) <= max(tol, 0.01 * (box[top.name][1][2] - box[top.name][0][2])):
                lines.append(f"{top.name} rests on {low.name}")
            else:
                lines.append(f"{a.name} touches {b.name}")
    for o in objs:
        z = box[o.name][0][2]
        if abs(z) <= tol:
            lines.append(f"{o.name} stands on the ground (z=0)")
        elif o.name not in contact and z > tol and not any(l.startswith(o.name + " is inside") for l in lines):
            lines.append(f"{o.name} floats {z:.2f} m above z=0")
    return "\n".join(lines) or "no contacts"


_CHECKPOINTS = {}  # name -> (checkpoint .blend, the file the scene came from); module state survives file loads


def checkpoint(name):
    """Save the whole scene as a named save point (a .blend copy in the temp folder; your file is untouched)."""
    import os
    import re
    import tempfile

    folder = os.path.join(tempfile.gettempdir(), "draco_checkpoints", str(os.getpid()))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, re.sub(r"[^\w.-]+", "_", name) + ".blend")
    origin = _CHECKPOINTS.get(name, (None, bpy.data.filepath))[1] if bpy.data.filepath.startswith(folder) else bpy.data.filepath
    # shortcut: generated or painted images that were never saved are not in the copy; pack them first to keep them
    with quiet():
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, compress=False)
    _CHECKPOINTS[name] = (path, origin)
    return f"checkpoint '{name}': {len(bpy.data.objects)} objects saved; draco.scene.rollback({name!r}) restores it"


def checkpoints():
    """Names of the save points made in this Blender session."""
    return ", ".join(_CHECKPOINTS) or "no checkpoints"


def rollback(name):
    """Put the scene back exactly as it was at checkpoint(name). Changes since then are discarded."""
    if name not in _CHECKPOINTS:
        raise KeyError(f"no checkpoint {name!r}; have: {checkpoints()}")
    path, origin = _CHECKPOINTS[name]
    with quiet():
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    keep = f"; File > Save As {origin} to keep it there" if origin else "; File > Save As to keep it"
    return f"rolled back to '{name}': {len(bpy.data.objects)} objects{keep}"


def crowd(rig, count=500, area=(40, 40), variants=8, seed=0, min_distance=0.8, scale=(0.9, 1.1), name="Crowd"):
    """Many animated characters cheaply. `variants` copies of the rig and its meshes play its action from different
    points in the cycle; `count` collection instances of those, scattered over `area`, share their evaluation, so
    500 cost about as much as 8. The original rig is hidden. Returns the instance empties."""
    import math

    act = rig.animation_data.action if rig.animation_data else None
    if act is None:
        raise ValueError(f"{rig.name} has no action; animate it first, e.g. draco.rig.walk(rig)")
    start, end = (int(round(v)) for v in act.frame_range)
    length = max(1, end - start)
    sc = bpy.context.scene
    parts = [rig, *rig.children_recursive]
    sources = []
    for k in range(variants):
        col = bpy.data.collections.new(f"{name}_Src{k}")
        sc.collection.children.link(col)
        new = {o: o.copy() for o in parts}
        for o, d in new.items():
            col.objects.link(d)
            if o.parent in new:
                d.parent = new[o.parent]
            for m in d.modifiers:
                if getattr(m, "object", None) in new:
                    m.object = new[m.object]
        ad = new[rig].animation_data
        ad.action = None
        strip = ad.nla_tracks.new().strips.new(act.name, start - round(k * length / variants), act)
        strip.repeat = math.ceil((sc.frame_end - start) / length) + 2
        col.instance_offset = rig.location
        bpy.context.view_layer.layer_collection.children[col.name].exclude = True  # shown only through instances
        sources.append(col)
    for o in parts:
        o.hide_set(True)
        o.hide_render = True

    holder = bpy.data.collections.new(name)
    sc.collection.children.link(holder)
    e = bpy.data.objects.new(f"{name}_Agent", None)
    e.instance_type = "COLLECTION"
    holder.objects.link(e)
    out = scatter(e, count, area=area, seed=seed, scale=scale, min_distance=min_distance)
    bpy.data.objects.remove(e)
    for i, o in enumerate(out):
        o.instance_collection = sources[i % variants]
        o.name = f"{name}_{i:03d}"
    return out


def from_unity(path):
    """Read a Unity layout back (a project, or the layout.json that Tools > Draco > Save Layout writes): objects with
    the same name move to where they are in Unity; new ones become linked copies of their prefab's object here (or
    empties when there's none). Returns a summary."""
    import json
    import os

    from mathutils import Matrix, Quaternion, Vector

    from .export import _TO_UNITY

    if os.path.isdir(path):
        path = os.path.join(path, "Assets", "Draco", "layout.json") if os.path.isdir(os.path.join(path, "Assets")) \
            else os.path.join(path, "Draco", "layout.json")
    with open(path, encoding="utf-8") as f:
        items = json.load(f)["objects"]
    back = _TO_UNITY.inverted()
    moved, added, empties = 0, 0, 0
    for it in items:
        o = bpy.data.objects.get(it["name"])
        if o is None:
            src = bpy.data.objects.get(it.get("prefab") or "")
            if src is None:
                src = next((x for x in bpy.data.objects if x.get("draco_prefab") == it.get("prefab")), None)
            if src is not None:
                o = _copy(src)
                added += 1
            else:
                o = bpy.data.objects.new(it["name"], None)
                bpy.context.scene.collection.objects.link(o)
                empties += 1
            o.name = it["name"]
        else:
            moved += 1
        p, r, s = it["position"], it["rotation"], it["scale"]
        rot = (back @ Quaternion((r["w"], r["x"], r["y"], r["z"])).to_matrix() @ _TO_UNITY).to_quaternion()
        o.matrix_world = Matrix.LocRotScale(back @ Vector((p["x"], p["y"], p["z"])), rot, Vector((s["x"], s["z"], s["y"])))
    return f"{moved} moved, {added} added as linked copies, {empties} added as empties (no prefab here) from {path}"
