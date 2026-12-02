"""v0.8 in real Blender: mesh repair, remeshing, high-to-low baking, UVs, scan cleanup, generators."""

import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
pytest.importorskip("requests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

S = addon.DracoMCPServer()


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


def test_repair_makes_a_broken_mesh_watertight():
    run("draco.scene.clear()")
    out = run("""
import bmesh
me = bpy.data.meshes.new('Broken'); o = bpy.data.objects.new('Broken', me); bpy.context.scene.collection.objects.link(o)
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
bmesh.ops.split_edges(bm, edges=bm.edges[:])                      # every face its own verts -> doubles
bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[0]], context='FACES_ONLY')  # a hole
bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=bm.faces[:2])                 # flipped
bm.verts.new((3, 3, 3)); a = bm.verts.new((4, 4, 4)); b = bm.verts.new((4, 5, 4)); bm.edges.new((a, b))  # loose
bm.to_mesh(me); bm.free(); o.scale = (2, 2, -2)
print(draco.mesh.repair(o))
bm = bmesh.new(); bm.from_mesh(o.data)
print(all(e.is_manifold for e in bm.edges), bm.calc_volume(signed=True) > 0, len(bm.verts), tuple(o.scale))
print(draco.mesh.repair(o))
""")
    lines = out.splitlines()
    for part in ("applied scale (was mirrored)", "merged", "removed 1 loose edges, 3 loose verts", "filled 1 holes",
                 "flipped", "; watertight"):
        assert part in lines[0], (part, lines[0])
    assert lines[1] == "True True 8 (1.0, 1.0, 1.0)", out  # closed cube, outward normals, scale 1
    assert lines[2] == "repair Broken: nothing to fix; watertight", out
