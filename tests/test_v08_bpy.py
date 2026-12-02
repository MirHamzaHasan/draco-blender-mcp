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


def test_remesh_triangle_soup_to_quads():
    run("draco.scene.clear()")
    out = run("""
import bmesh, random
random.seed(1)
me = bpy.data.meshes.new('Soup'); o = bpy.data.objects.new('Soup', me); bpy.context.scene.collection.objects.link(o)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1)
for v in bm.verts: v.co *= 1 + random.uniform(-0.03, 0.03)
bmesh.ops.split_edges(bm, edges=random.sample(bm.edges[:], 400))   # cracks and doubles: a scan-like soup
bm.to_mesh(me); bm.free()
print(draco.mesh.remesh(o, target_faces=1500))
""")
    first = out.splitlines()[0]
    faces = int(first.split("-> ")[1].split()[0])
    quads = int(first.split("(")[1].split("%")[0])
    assert "quadriflow" in first and 1000 <= faces <= 2000 and quads >= 95, first


def test_remesh_voxel_mode_hits_target_roughly():
    run("draco.scene.clear()")
    out = run("o = draco.make.rock(seed=4, name='R'); print(draco.mesh.remesh(o, target_faces=3000, mode='voxel'))")
    faces = int(out.split("-> ")[1].split()[0])
    assert "voxel)" in out and 1500 <= faces <= 6000, out


def _px(path):
    import numpy as np
    img = bpy.data.images.load(path); img.colorspace_settings.name = "Non-Color"
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32); img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(-1, 4)


def test_bake_detail_normal_and_ao_onto_decimated_copy(tmp_path):
    run("draco.scene.clear()")
    out = run(f"""
import bmesh, math
me = bpy.data.meshes.new('High'); hi = bpy.data.objects.new('High', me); bpy.context.scene.collection.objects.link(hi)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=128, v_segments=64, radius=1)
for v in bm.verts:  # sculpt-like bumps
    v.co *= 1 + 0.04 * math.sin(v.co.x * 14) * math.sin(v.co.y * 14) * math.sin(v.co.z * 14)
bm.to_mesh(me); bm.free()
lo = hi.copy(); lo.data = me.copy(); lo.name = 'Low'; bpy.context.scene.collection.objects.link(lo)
print(draco.mesh.decimate(lo, target_tris=600))
print(draco.mat.bake_detail(hi, lo, size=128, folder={str(tmp_path)!r}))
m = lo.material_slots[0].material
print(any(n.type == 'NORMAL_MAP' for n in m.node_tree.nodes), bpy.context.scene.render.engine)
""", timeout=300)
    assert "baked T_Low_Normal.png, T_Low_AO.png (128px)" in out and "True BLENDER_EEVEE" in out, out
    n = _px(str(tmp_path / "T_Low_Normal.png"))
    used = n[:, 2] > 0.3  # pixels inside UV islands
    assert n[used, 2].mean() > 0.8, n[used].mean(axis=0)  # tangent space: mostly blue
    assert n[used, 0].std() > 0.03 and n[used, 1].std() > 0.03, n[used].std(axis=0)  # bumps came through
    ao = _px(str(tmp_path / "T_Low_AO.png"))
    assert ao[used, 0].std() > 0.01 and 0.3 < ao[used, 0].mean() < 1.0, (ao[used, 0].mean(), ao[used, 0].std())


def test_unwrap_matches_texel_density_across_objects():
    run("draco.scene.clear()")
    out = run("""
a = draco.make.crate(seed=1, palette=False); b = draco.make.rock(seed=2, palette=False); b.location = (3, 0, 0)
c = draco.make.house(seed=1, palette=False); c.location = (-6, 0, 0); b.scale = (2.5, 2.5, 2.5)
objs = [a, b, c]
print(draco.mesh.texel_density(objs))
print(draco.mesh.unwrap(objs, size=1024))
print(draco.mesh.texel_density(objs))
print(sum(e.use_seam for e in c.data.edges) > 0)
import numpy as np
uv = np.array([d.uv[:] for o in objs for d in o.data.uv_layers.active.data]); print(uv.min() >= -1e-4 and uv.max() <= 1 + 1e-4)
""", timeout=120)
    lines = out.splitlines()
    spread = int(lines[2].split("spread ")[1].split("%")[0])
    assert spread <= 10, out
    assert lines[3] == "True" and lines[4] == "True", out  # real seams; everything still inside 0-1
