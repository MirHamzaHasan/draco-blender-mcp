"""Sample community plugin: stair blockouts. Copy this folder to ~/.draco-blender-mcp/plugins/stairs to install it."""

import bmesh
import bpy
from mathutils import Matrix

from . import mat  # plugins load as draco.<name>, so the built-in helpers are a relative import away


def straight(steps=8, width=1.2, rise=0.18, run=0.28, name="SM_Stairs"):
    """Straight stair blockout: `steps` steps of `rise` x `run` m, origin at the bottom front edge, climbing +Y."""
    bm = bmesh.new()
    for i in range(steps):
        h = (i + 1) * rise
        bmesh.ops.create_cube(bm, size=1, matrix=Matrix.LocRotScale((0, (i + 0.5) * run, h / 2), None, (width, run, h)))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat.pbr("M_Stairs", (0.6, 0.6, 0.62, 1), roughness=0.8))
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o
