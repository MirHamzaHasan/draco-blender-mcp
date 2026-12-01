"""Game-ready mesh operations: cleanup, decimate, LODs, transforms."""

import bmesh
import bpy

from . import scene as _scene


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


def decimate(obj, ratio=None, target_tris=None, apply=True):
    """Reduce a mesh by ratio (0-1) or to roughly target_tris. Returns new tri count."""
    if obj.type != "MESH":
        return 0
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
            decimate(target, ratio=r)
        if col and target.name not in col.objects:
            _scene.move_to(target, col.name)
        out.append(f"{target.name}: {_scene.tris(target)} tris")
    return out


def triangulate(obj):
    """Triangulate a mesh in place (stable shading in engine)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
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
