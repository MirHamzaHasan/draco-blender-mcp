"""Game-ready mesh operations: cleanup, decimate, LODs, transforms."""

import bmesh
import bpy

from . import scene as _scene
from ._runtime import quiet


def _select_only(obj):
    bpy.ops.object.mode_set(mode="OBJECT") if bpy.context.mode != "OBJECT" else None
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def apply_transforms(obj, location=False, rotation=True, scale=True):
    """Apply rotation/scale (and optionally location) so Unity imports at scale 1."""
    _select_only(obj)
    bpy.ops.object.transform_apply(location=location, rotation=rotation, scale=scale)
    return obj


UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048}


def hollow(obj, wall=2.0, unit="mm"):
    """Hollow a closed mesh for printing: an inner shell `wall` thick (saves resin/filament; add a drain hole yourself)."""
    m = obj.modifiers.new("Hollow", "SOLIDIFY")
    m.thickness = wall * UNITS[unit] / max(obj.scale)
    m.offset = -1.0  # grow inward, keep the outside exactly where it was
    m.use_even_offset = True
    _select_only(obj)
    bpy.ops.object.modifier_apply(modifier=m.name)
    return obj


def set_size(obj, x=None, y=None, z=None, unit="mm", uniform=False):
    """Make a mesh exactly x/y/z long (in unit) along its own axes, scale baked in; uniform=True scales all axes by one given size."""
    import mathutils

    apply_transforms(obj, rotation=False)
    # shortcut: sizes come from the modifier result; fixed-width modifiers (bevel, solidify) don't scale with the mesh
    dims, want = obj.dimensions, (x, y, z)
    f = [w * UNITS[unit] / d if w is not None and d > 0 else None for w, d in zip(want, dims)]
    if uniform:
        k = next(v for v in f if v is not None)
        f = [k, k, k]
    obj.data.transform(mathutils.Matrix.Diagonal([v if v is not None else 1.0 for v in f] + [1.0]))
    obj.data.update()
    return obj

def cleanup(obj, merge_distance=0.0001, recalc_normals=True, delete_loose=True):
    """Merge duplicate verts, delete loose geometry, fix normals. Returns verts removed."""
    if obj.type != "MESH":
        return 0
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_distance)
    if delete_loose:
        loose = [v for v in bm.verts if not v.link_edges]
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    removed = before - len(bm.verts)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return removed


def bake_modifiers(obj):
    """Apply every modifier except Armature into the mesh (evaluated result becomes the real mesh). Returns tri count."""
    keep = [m for m in obj.modifiers if m.type == "ARMATURE"]  # skinning stays live
    states = [(m, m.show_viewport) for m in keep]
    for m in keep:
        m.show_viewport = False
    realize = None
    if any(m.type == "NODES" for m in obj.modifiers):  # Geometry Nodes instances (scatter) only count once realized
        from .nodes import _group

        realize, gin, gout = _group("DracoRealize", [])
        r = realize.nodes.new("GeometryNodeRealizeInstances")
        realize.links.new(gin.outputs[0], r.inputs[0])
        realize.links.new(r.outputs[0], gout.inputs[0])
        obj.modifiers.new("DracoRealize", "NODES").node_group = realize
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    for m, v in states:
        m.show_viewport = v
    old = obj.data
    for m in [m for m in obj.modifiers if m.type != "ARMATURE"]:
        obj.modifiers.remove(m)
    if realize is not None:
        bpy.data.node_groups.remove(realize)
    obj.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return _scene.tris(obj)


def decimate(obj, ratio=None, target_tris=None, apply=True):
    """Reduce a mesh by ratio (0-1) or to roughly target_tris. Returns new tri count."""
    if obj.type != "MESH":
        return 0
    if obj.modifiers:
        bake_modifiers(obj)
    if ratio is None:
        current = max(_scene.tris(obj), 1)
        ratio = min(1.0, (target_tris or current) / current)
    if ratio >= 1.0:
        return _scene.tris(obj)
    mod = obj.modifiers.new("DracoDecimate", "DECIMATE")
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    if apply:
        _select_only(obj)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return _scene.tris(obj)


def lod(obj, ratios=(1.0, 0.5, 0.25), collection=None):
    """Make LOD copies named <name>_LOD0.. (Unity LODGroup naming). Returns names + tris."""
    base = obj.name
    col = _scene.collection(collection) if collection else None
    out = []
    for i, r in enumerate(ratios):
        if i == 0:
            target = obj
            target.name = f"{base}_LOD0"
        else:
            target = obj.copy()
            target.data = obj.data.copy()
            target.name = f"{base}_LOD{i}"
            (col or obj.users_collection[0]).objects.link(target)
            # The decimator won't collapse edges shared by 3+ faces (image-to-3D output has hundreds), so it keeps
            # them dense and flattens the rest: split them first, weld back what didn't move.
            split = _split_non_manifold(target)
            decimate(target, ratio=r)
            note = ""
            if split:
                _weld(target)
                note = f" (split {split} edges shared by 3+ faces first)"
        if col and target.name not in col.objects:
            _scene.move_to(target, col.name)
        out.append(f"{target.name}: {_scene.tris(target)} tris{note if i else ''}")
    return out


def _split_non_manifold(obj):
    """Split edges shared by 3+ faces, which the decimator won't collapse; returns how many."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    edges = [e for e in bm.edges if len(e.link_faces) > 2]
    if edges:
        bmesh.ops.split_edges(bm, edges=edges)
        bm.to_mesh(obj.data)
    bm.free()
    return len(edges)


def _weld(obj, rel=1e-5):
    """Merge vertices closer than rel x the object's size (closes what _split_non_manifold opened, where it can)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    size = obj.dimensions.length / max(max(abs(s) for s in obj.scale), 1e-9)  # in mesh units
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=max(size, 1e-9) * rel)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _islands(bm):
    """Face lists of each connected piece, biggest first."""
    bm.faces.ensure_lookup_table()
    seen, out = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        seen.add(f.index)
        stack, faces = [f], []
        while stack:
            g = stack.pop()
            faces.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        out.append(faces)
    return sorted(out, key=len, reverse=True)


def _inner_shells(bm, samples=150, share=0.9):
    """Pieces that sit inside a bigger piece (image-to-3D tools and scans often add an inner wall): (faces, pieces).
    A piece counts as inside when rays from `share` of its sampled vertices cross the bigger piece an odd number of
    times, so normals don't matter and an open outer piece only makes this more careful."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    pieces = _islands(bm)
    if len(pieces) < 2:
        return [], 0
    boxes = []
    for faces in pieces:
        cos = [v.co for f in faces for v in f.verts]
        boxes.append((Vector([min(c[k] for c in cos) for k in range(3)]), Vector([max(c[k] for c in cos) for k in range(3)])))
    size = max((boxes[0][1] - boxes[0][0]).length, 1e-9)
    trees, ray = {}, Vector((0.31, 0.17, 0.93)).normalized()

    def tree(i):
        if i not in trees:
            index, polys = {}, []
            for f in pieces[i]:
                polys.append([index.setdefault(v.index, len(index)) for v in f.verts])
            cos = [None] * len(index)
            for v in {v for f in pieces[i] for v in f.verts}:
                cos[index[v.index]] = v.co.copy()
            trees[i] = BVHTree.FromPolygons(cos, polys)
        return trees[i]

    def inside(j, i):
        verts = list({v for f in pieces[j] for v in f.verts})
        picked = verts[::max(1, len(verts) // samples)]
        hits = 0
        for v in picked:
            origin, crossings = v.co.copy(), 0
            for _ in range(64):
                loc = tree(i).ray_cast(origin, ray)[0]
                if loc is None:
                    break
                crossings += 1
                origin = loc + ray * size * 1e-6
            hits += crossings % 2
        return hits >= share * len(picked)

    drop = []
    for j in range(1, len(pieces)):
        lo, hi = boxes[j]
        for i in range(j):
            if i in drop:
                continue
            a, b = boxes[i]
            if all(a[k] <= lo[k] and hi[k] <= b[k] for k in range(3)) and inside(j, i):
                drop.append(j)
                break
    return [f for j in drop for f in pieces[j]], len(drop)


def triangulate(obj, ngons_only=False):
    """Triangulate a mesh in place (stable shading in engine); ngons_only=True only splits faces with 5+ sides."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    faces = [f for f in bm.faces if len(f.verts) > 4] if ngons_only else bm.faces[:]
    bmesh.ops.triangulate(bm, faces=faces)
    bm.to_mesh(obj.data)
    bm.free()
    return _scene.tris(obj)


def origin_to_bottom(obj):
    """Move the origin to the bottom-center of the bounding box (props sit on the ground)."""
    import mathutils

    corners = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    min_z = min(c.z for c in corners)
    cx = sum(c.x for c in corners) / 8
    cy = sum(c.y for c in corners) / 8
    cursor = bpy.context.scene.cursor.location.copy()
    bpy.context.scene.cursor.location = (cx, cy, min_z)
    _select_only(obj)
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    bpy.context.scene.cursor.location = cursor
    return obj


def collider(obj, kind="box", prefix=None):
    """Make a simple collision mesh: kind 'box' (bounds) or 'convex' (hull). prefix='UCX_' for Unreal; Unity uses the _Collider name."""
    import mathutils

    if kind == "box":
        corners = [mathutils.Vector(c) for c in obj.bound_box]
        me = bpy.data.meshes.new(f"{obj.name}_Collider")
        bm = bmesh.new()
        lo = mathutils.Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        hi = mathutils.Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co = mathutils.Vector((lo.x if v.co.x < 0 else hi.x, lo.y if v.co.y < 0 else hi.y, lo.z if v.co.z < 0 else hi.z))
        bm.to_mesh(me)
        bm.free()
    else:
        deps = bpy.context.evaluated_depsgraph_get()
        src = obj.evaluated_get(deps).to_mesh()
        bm = bmesh.new()
        bm.from_mesh(src)
        obj.evaluated_get(deps).to_mesh_clear()
        hull = bmesh.ops.convex_hull(bm, input=bm.verts)
        bmesh.ops.delete(bm, geom=[g for g in hull["geom_interior"] + hull["geom_unused"] if isinstance(g, bmesh.types.BMVert)],
                         context="VERTS")
        me = bpy.data.meshes.new(f"{obj.name}_Collider")
        bm.to_mesh(me)
        bm.free()
    name = f"{prefix}{obj.name}_00" if prefix else f"{obj.name}_Collider"
    col = bpy.data.objects.new(name, me)
    col.matrix_world = obj.matrix_world.copy()
    col.display_type = "WIRE"
    for c in obj.users_collection:
        c.objects.link(col)
    col.parent = obj
    col.matrix_parent_inverse = obj.matrix_world.inverted()
    return col


def lightmap_uv(obj, margin=0.02):
    """Add a second UV map 'Lightmap' with non-overlapping islands for baked lighting (Unity UV2)."""
    me = obj.data
    if len(me.uv_layers) == 0:
        me.uv_layers.new(name="UVMap")
    uv = me.uv_layers.get("Lightmap") or me.uv_layers.new(name="Lightmap")
    me.uv_layers.active = uv
    _select_only(obj)
    from ._runtime import quiet

    with quiet():
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.lightmap_pack(PREF_CONTEXT="ALL_FACES", PREF_MARGIN_DIV=margin)
        bpy.ops.object.mode_set(mode="OBJECT")
    me.uv_layers.active = me.uv_layers[0]
    return f"{obj.name}: UV maps {[u.name for u in me.uv_layers]}"


def repair(obj, merge_distance=0.0001, fill_holes=True, apply_scale=True, inner_shells=False):
    """Fix doubles, loose bits, degenerate faces, holes, flipped normals and unapplied scale; reports what changed and if it is watertight.
    inner_shells=True also deletes pieces sealed inside a bigger piece (the hidden inner wall image-to-3D tools add)."""
    done = []
    if apply_scale and (tuple(obj.scale) != (1, 1, 1) or tuple(obj.rotation_euler) != (0, 0, 0)):
        negative = obj.scale.x * obj.scale.y * obj.scale.z < 0
        apply_transforms(obj)
        done.append("applied scale" + (" (was mirrored)" if negative else ""))
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    n = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_distance)
    if n - len(bm.verts):
        done.append(f"merged {n - len(bm.verts)} doubles")
    n = len(bm.verts)
    loose = [e for e in bm.edges if not e.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="EDGES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context="VERTS")
    if loose or n - len(bm.verts):
        done.append(f"removed {len(loose)} loose edges, {n - len(bm.verts)} loose verts")
    n = len(bm.faces)
    bmesh.ops.dissolve_degenerate(bm, dist=merge_distance, edges=bm.edges[:])
    if n - len(bm.faces):
        done.append(f"dissolved {n - len(bm.faces)} degenerate faces")
    if inner_shells:
        faces, pieces = _inner_shells(bm)
        if faces:
            bmesh.ops.delete(bm, geom=faces, context="FACES")
            done.append(f"removed {pieces} inner shell{'s' * (pieces > 1)} ({len(faces)} faces)")
    if fill_holes:
        edges = [e for e in bm.edges if e.is_boundary]
        if edges:
            filled = bmesh.ops.holes_fill(bm, edges=edges, sides=0)["faces"]
            done.append(f"filled {len(filled)} holes ({len(edges)} edges)")
    bm.faces.ensure_lookup_table()
    before = [f.normal.copy() for f in bm.faces]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    flipped = sum(1 for f, b in zip(bm.faces, before) if f.normal.dot(b) < 0)
    if flipped:
        done.append(f"flipped {flipped} normals")
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    watertight = bad == 0 and all(not e.is_boundary for e in bm.edges)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    size = max(obj.dimensions)
    hint = ""
    if size > 50:
        hint = f"; {size:.0f} m across, probably centimetres: obj.scale = (0.01,) * 3 then repair again"
    elif 0 < size < 0.01:
        hint = f"; {size * 1000:.1f} mm across, check the units"
    return (f"repair {obj.name}: {', '.join(done) or 'nothing to fix'}; "
            f"{'watertight' if watertight else f'not watertight ({bad} non-manifold edges)'}{hint}")


def remesh(obj, target_faces=2000, mode="quad", sharp=False):
    """Rebuild messy, triangulated or non-manifold meshes: mode 'quad' (voxel then QuadriFlow, clean quads) or 'voxel'; near target_faces."""
    if obj.type != "MESH" or not obj.data.polygons:
        return f"remesh {obj.name}: no faces"
    before = len(obj.data.polygons)
    bake_modifiers(obj)
    area = sum(p.area for p in obj.data.polygons) * max(obj.scale) ** 2
    # voxel faces ~ area / size^2; for quad mode go 4x finer so QuadriFlow has detail to work from
    voxel = (area / (target_faces * (4 if mode == "quad" else 1))) ** 0.5 / max(max(obj.scale), 1e-6)
    m = obj.modifiers.new("DracoRemesh", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = max(voxel, 1e-4)
    m.use_smooth_shade = not sharp
    bake_modifiers(obj)
    note = "voxel"
    if mode == "quad":
        _select_only(obj)
        try:
            with bpy.context.temp_override(active_object=obj, object=obj, selected_objects=[obj]), quiet():
                r = bpy.ops.object.quadriflow_remesh(target_faces=int(target_faces), use_preserve_sharp=sharp,
                                                     use_mesh_symmetry=False, smooth_normals=not sharp)
            note = "quadriflow" if "FINISHED" in r else "voxel (quadriflow failed)"
        except RuntimeError as e:
            note = f"voxel (quadriflow failed: {str(e).splitlines()[0]})"
    quads = sum(1 for p in obj.data.polygons if len(p.vertices) == 4)
    n = len(obj.data.polygons)
    return f"remesh {obj.name}: {before} -> {n} faces ({quads / max(n, 1):.0%} quads, {note})"


def _density(obj):
    """sqrt(UV area / world surface area): texture-space units per metre (times texture size = px per metre)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    uv = bm.loops.layers.uv.active
    area3d = sum(f.calc_area() for f in bm.faces)
    area_uv = 0.0
    for f in bm.faces:
        pts = [lp[uv].uv for lp in f.loops]
        area_uv += abs(sum(a.x * b.y - b.x * a.y for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    bm.free()
    return (area_uv / area3d) ** 0.5 if area3d > 0 else 0.0


def texel_density(objects, size=1024):
    """Texel density per object in px per metre for a size-px texture, plus the spread between them."""
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    d = {o.name: _density(o) * size for o in objs if o.type == "MESH" and o.data.uv_layers}
    if not d:
        return "no meshes with UVs"
    lo, hi = min(d.values()), max(d.values())
    rows = ", ".join(f"{n} {v:.0f}" for n, v in d.items())
    return f"texel density px/m at {size}px: {rows} (spread {hi / lo - 1 if lo else 0:.0%})"


def unwrap(objects, size=1024, density=None, angle=66, margin=0.01):
    """UVs with real seams (charts become seams, angle-based unwrap, packed) and matched texel density across objects."""
    import math

    from .mat import _edit_uv

    objs = [o for o in ([bpy.data.objects[x] if isinstance(x, str) else x for x in objects]) if o.type == "MESH"]
    if not objs:
        return "unwrap: no meshes"

    def charts():
        bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=margin)
        bpy.ops.uv.seams_from_islands(mark_seams=True)
        bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=margin)
        try:  # box packing: the default concave packer takes seconds even on small props
            bpy.ops.uv.pack_islands(margin=margin, rotate=True, rotate_method="AXIS_ALIGNED", shape_method="AABB")
        except TypeError:
            bpy.ops.uv.pack_islands(margin=margin, rotate=True)

    seen = set()
    for o in objs:
        if o.data in seen:
            continue  # linked copies share the mesh and its UVs
        seen.add(o.data)
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
        _edit_uv([o], charts)
    have = {o: _density(o) for o in objs}
    # the lowest density any object reaches when packed into 0-1 is the one they can all share
    target = density / size if density else min(v for v in have.values() if v > 0)
    over = []
    for o, d in have.items():
        if d <= 0:
            continue
        k = target / d
        if k > 1.0001:
            over.append(o.name)
        co = [0.0] * (len(o.data.loops) * 2)
        layer = o.data.uv_layers.active
        layer.data.foreach_get("uv", co)
        layer.data.foreach_set("uv", [c * k for c in co])
        o.data.update()
    note = f"; {', '.join(over)} now spill past 0-1 (lower density)" if over else ""
    return f"unwrap {len(objs)} objects: seams marked, {target * size:.0f} px/m at {size}px for all{note}"


def scan_cleanup(obj, target_tris=5000, height=None, size=1024, folder=None, name=None):
    """Photogrammetry scan to game asset: repair, real-world scale (height in m), centred on the ground, decimated copy with color + normal baked from the scan."""
    from . import mat as _mat

    src = bpy.data.objects[obj] if isinstance(obj, str) else obj
    name = name or src.name
    apply_transforms(src)  # so dimensions.z is the real up axis
    if height:
        k = height / max(src.dimensions.z, 1e-6)
    elif max(src.dimensions) > 50:
        k = 0.01  # scanners and many apps export centimetres
    else:
        k = 1.0
    src.scale = (k, k, k)
    report = [f"scaled x{k:.4g}"] if abs(k - 1) > 1e-6 else []
    report.append(repair(src, fill_holes=False, inner_shells=True))
    origin_to_bottom(src)
    src.location = (0, 0, 0)
    low = src.copy()
    low.data = src.data.copy()
    low.name = f"SM_{name.removeprefix('SM_')}"
    low.data.materials.clear()
    for c in src.users_collection:
        c.objects.link(low)
    before = _scene.tris(src)
    if decimate(low, target_tris=target_tris) > target_tris * 1.2:
        bm = bmesh.new()
        bm.from_mesh(low.data)
        stuck = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        bm.free()
        report.append(f"decimate stopped at {_scene.tris(low)} tris: {stuck} edges are shared by 3+ faces, which it "
                      f"won't collapse; remesh({src.name!r}, mode='voxel') first rebuilds the surface clean")
    origin_to_bottom(low)  # decimation can lift the lowest point
    low.location = (0, 0, 0)
    for lay in list(low.data.uv_layers):
        low.data.uv_layers.remove(lay)
    unwrap([low], size=size)
    report.append(_mat.bake_detail(src, low, size=size, maps=("color", "normal"), folder=folder,
                                   name=low.name.removeprefix("SM_")))
    src.hide_set(True)
    src.hide_render = True
    src["draco_source"] = True  # kept for re-baking; exports skip it
    d = low.dimensions
    return (f"{low.name}: {before} -> {_scene.tris(low)} tris, {d.x:.2f} x {d.y:.2f} x {d.z:.2f} m on the ground at the "
            f"origin; source {src.name} hidden (delete it when happy)\n" + "\n".join(report))


def fracture(obj, pieces=10, seed=0, inside=(0.35, 0.3, 0.25)):
    """Break a mesh into `pieces` convex Voronoi chunks (cut faces get an inside material), origins at each chunk's
    centre; the original is hidden. Then draco.physics.drop(chunks) for a baked fall, or physics.rigidbody for Unity."""
    import random

    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    from . import mat

    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    tree = BVHTree.FromObject(obj, dg)
    lo = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
    hi = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
    rng = random.Random(seed)
    seeds = []
    for _ in range(pieces * 50):
        if len(seeds) == pieces:
            break
        p = Vector([rng.uniform(lo[i], hi[i]) for i in range(3)])
        hit, normal, _, _ = tree.find_nearest(p)
        if hit is not None and (hit - p).dot(normal) > 0:  # behind the nearest surface = inside
            seeds.append(p)
    mats = [s.material for s in obj.material_slots] or [mat.pbr(f"M_{obj.name}", (0.8, 0.8, 0.8, 1))]
    cut_mat = mat.pbr(f"M_{obj.name.removeprefix('SM_')}_Inside", (*inside, 1), roughness=0.9)
    out = []
    for i, p in enumerate(seeds):
        bm = bmesh.new()
        bm.from_mesh(me)
        for j, q in enumerate(seeds):
            if i == j or not bm.verts:
                continue
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(p + q) / 2,
                                   plane_no=(q - p).normalized(), clear_outer=True)
            holes = [e for e in bm.edges if e.is_boundary]
            if holes:
                for f in bmesh.ops.holes_fill(bm, edges=holes, sides=0)["faces"]:
                    f.material_index = len(mats)
        if len(bm.faces) < 4:
            bm.free()
            continue
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        c = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
        bmesh.ops.translate(bm, verts=bm.verts[:], vec=-c)
        piece = bpy.data.meshes.new(f"{obj.name}_Piece_{len(out) + 1:02d}")
        bm.to_mesh(piece)
        bm.free()
        for m in mats + [cut_mat]:
            piece.materials.append(m)
        o = bpy.data.objects.new(piece.name, piece)
        for col in obj.users_collection:
            col.objects.link(o)
        o.matrix_world = obj.matrix_world.copy()
        o.location = obj.matrix_world @ c
        out.append(o)
    bpy.data.meshes.remove(me)
    obj.hide_set(True)
    obj.hide_render = True
    return out


def panels(obj, margin=0.06, width=0.008, depth=0.008, min_area=0.0):
    """Panel lines: a V groove `margin` m inside the edge of every face larger than `min_area` m2 (sci-fi plating).
    Run before hard_surface so the groove edges get bevelled and the panels stay flat-shaded."""
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    faces = [f for f in bm.faces if f.calc_area() > min_area]
    for thickness, d in ((margin, 0.0), (width, -depth), (width, depth)):
        bmesh.ops.inset_individual(bm, faces=faces, thickness=thickness, depth=d, use_even_offset=True)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return f"{obj.name}: panel lines on {len(faces)} faces"


def cut(obj, cutter, mode="DIFFERENCE"):
    """Boolean cut, kept live: `cutter` (an object, e.g. a cylinder or box placed through `obj`) becomes a hidden-in-render
    wire child; move it to change the cut. mode "UNION" or "INTERSECT" too. bake_modifiers(obj) makes it final."""
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    cutter = bpy.data.objects[cutter] if isinstance(cutter, str) else cutter
    m = obj.modifiers.new(f"Cut_{cutter.name}", "BOOLEAN")
    m.object, m.operation, m.solver = cutter, mode, "EXACT"
    cutter.display_type, cutter.hide_render = "WIRE", True
    mw = cutter.matrix_world.copy()
    cutter.parent = obj
    cutter.matrix_world = mw
    # keep the bevel and normals modifiers last so they also round the cut edges
    for name in ("HardSurface_Bevel", "HardSurface_Normals"):
        if name in obj.modifiers:
            obj.modifiers.move(obj.modifiers.find(name), len(obj.modifiers) - 1)
    return m


def hard_surface(obj, bevel=0.005, segments=2, angle=30.0):
    """Clean hard-surface shading: bevel edges sharper than `angle` degrees (live modifier, hardened normals),
    smooth shading and weighted normals, so flat panels render flat and edges catch light. Also exports to FBX."""
    import math

    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    me = obj.data
    me.shade_smooth()
    if hasattr(me, "set_sharp_from_angle"):  # 4.1+
        me.set_sharp_from_angle(angle=math.radians(angle))
    else:  # 3.0-4.0: auto smooth did the same job
        me.use_auto_smooth, me.auto_smooth_angle = True, math.radians(angle)
    b = obj.modifiers.get("HardSurface_Bevel") or obj.modifiers.new("HardSurface_Bevel", "BEVEL")
    b.width, b.segments, b.limit_method = bevel, segments, "ANGLE"
    b.angle_limit, b.harden_normals, b.miter_outer = math.radians(angle), True, "MITER_ARC"
    w = obj.modifiers.get("HardSurface_Normals") or obj.modifiers.new("HardSurface_Normals", "WEIGHTED_NORMAL")
    w.keep_sharp, w.mode = True, "FACE_AREA"
    return f"{obj.name}: bevel {bevel} m x{segments} on edges over {angle} deg, weighted normals"
