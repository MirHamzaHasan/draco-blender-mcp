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


def test_scan_cleanup_under_budget_centred_and_scaled(tmp_path):
    run("draco.scene.clear()")
    out = run(f"""
import bmesh, math, random
import numpy as np
random.seed(3)
me = bpy.data.meshes.new('Scan'); o = bpy.data.objects.new('Scan', me); bpy.context.scene.collection.objects.link(o)
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=6, radius=60)   # centimetres, like a scanner
for v in bm.verts: v.co *= 1 + random.uniform(-0.01, 0.01); v.co.z *= 1.4
bm.to_mesh(me); bm.free()
o.location = (500, 300, 120); o.rotation_euler = (0.2, 0, 0.5)
img = bpy.data.images.new('scan_tex', 64, 64); px = np.zeros((64, 64, 4), np.float32); px[..., 3] = 1
px[:, :32, 0] = 0.9; px[:, 32:, 2] = 0.9; img.pixels.foreach_set(px.ravel())      # red / blue halves
m = draco.mat.pbr('M_Scan'); t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img
m.node_tree.links.new(t.outputs['Color'], next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'])
draco.mat.assign(o, m)
o.data.uv_layers.new(name='UVMap'); draco.mat._edit_uv([o], lambda: bpy.ops.uv.smart_project())
print(draco.mesh.scan_cleanup(o, target_tris=2000, height=1.7, size=256, folder={str(tmp_path)!r}))
low = bpy.data.objects['SM_Scan']; bpy.context.view_layer.update()
bb = [low.matrix_world @ __import__('mathutils').Vector(c) for c in low.bound_box]
print(draco.scene.tris(low) <= 2000, round(low.dimensions.z, 2), round(min(c.z for c in bb), 3),
      round(sum(c.x for c in bb) / 8, 2), round(sum(c.y for c in bb) / 8, 2))
print(sorted(x.name for x in draco.export._resolve(None)))
""", timeout=300)
    lines = out.splitlines()
    assert lines[0].startswith("SM_Scan: ") and "source Scan hidden" in out, out
    assert lines[-3] == "True 1.7 0.0 0.0 0.0", out
    assert lines[-2] == "['SM_Scan']", out
    img = bpy.data.images.load(str(tmp_path / "T_Scan_Color.png"))
    import numpy as np
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32); img.pixels.foreach_get(px); bpy.data.images.remove(img)
    px = px.reshape(-1, 4)
    assert (px[:, 0] > 0.5).mean() > 0.1 and (px[:, 2] > 0.5).mean() > 0.1, "both scan colours baked"


FAKE_GEN = '''
import sys, time
image, out = sys.argv[1], sys.argv[2]
assert open(image, "rb").read(4) == b"\\x89PNG"
time.sleep(1)
open(out, "w").write("v 0 0 0\\nv 1 0 0\\nv 0 1 0\\nv 0 0 1\\nf 1 2 3\\nf 1 2 4\\nf 1 3 4\\nf 2 3 4\\n")
'''


def _png(path):
    img = bpy.data.images.new("gen_in", 8, 8)
    img.filepath_raw, img.file_format = str(path), "PNG"
    img.save()
    bpy.data.images.remove(img)
    return str(path)


def test_gen_command_generator_runs_in_background_and_lands(tmp_path, monkeypatch):
    monkeypatch.setenv("DRACO_GEN_CONFIG", str(tmp_path / "gen.json"))
    (tmp_path / "fake.py").write_text(FAKE_GEN)
    img = _png(tmp_path / "chair.png")
    run("draco.scene.clear()")
    out = run(f"""
import sys, time
print(draco.gen.use('fake', kind='command', command=[sys.executable, {str(tmp_path / 'fake.py')!r}, '{{image}}', '{{out}}'], ext='obj'))
j = draco.gen.image_to_3d({img!r})
print(j.status().split()[0], len(bpy.data.objects))   # returns at once, nothing imported yet
j.proc.wait(30); print(draco.gen.land())
o = bpy.data.objects['GEN_chair']; print(o.users_collection[0].name, len(o.data.polygons))
print(draco.gen.generators().splitlines())
""", timeout=60)
    lines = out.splitlines()
    assert lines[0] == "image-to-3D generator: fake (command)" and lines[1] == "running 0", out
    assert lines[2].startswith("chair: 1 mesh(es), 4 tris in 'Generated'"), out
    assert lines[3] == "Generated 4", out
    assert "* fake" in lines[4] and "hunyuan3d" in lines[4], out  # config saved, presets kept


def test_gen_http_generator_and_failure(tmp_path, monkeypatch):
    import http.server
    import threading

    monkeypatch.setenv("DRACO_GEN_CONFIG", str(tmp_path / "gen.json"))
    run(f"draco.scene.clear(); bpy.ops.mesh.primitive_cube_add(); draco.export.glb({str(tmp_path / 'cube.glb')!r})")
    glb = (tmp_path / "cube.glb").read_bytes()
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            import json
            got.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(glb)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    img = _png(tmp_path / "car.png")
    try:
        out = run(f"""
draco.scene.clear()
draco.gen.use('hunyuan3d', url='http://127.0.0.1:{srv.server_port}/generate')
j = draco.gen.image_to_3d(views={{'front': {img!r}, 'side': {img!r}}}, name='car'); j.proc.wait(30)
print(draco.gen.land())
draco.gen.use('fake2', kind='command', command=['false'])
j = draco.gen.image_to_3d({img!r}); j.proc.wait(30); print(draco.gen.land())
""", timeout=60)
    finally:
        srv.shutdown()
    assert out.splitlines()[0].startswith("car: 1 mesh(es), 12 tris in 'Generated'"), out
    assert set(got) >= {"image", "views", "texture"} and set(got["views"]) == {"front", "side"}, got.keys()
    assert out.splitlines()[1].startswith("car: failed:"), out


def test_gen_to_asset(tmp_path):
    out = run(f"""
draco.scene.clear()
bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=1)
o = bpy.context.object
root = bpy.data.objects.new("root", None); bpy.context.scene.collection.objects.link(root)
o.parent = root; root.scale = (50, 50, 50); o.name = "GEN_blob"
o.data.materials.append(draco.mat.pbr("Blob", (0.8, 0.2, 0.1)))
print(draco.gen.to_asset(o, target_tris=3000, size=128, export={str(tmp_path / 'blob.fbx')!r}))
low = bpy.data.objects["SM_blob_LOD0"]
print("dims", round(low.dimensions.z, 2), "img", any(n.type == "TEX_IMAGE" for n in low.active_material.node_tree.nodes))
""", timeout=120)
    assert "SM_blob: 65024 -> 3000 tris, 1.00 x 1.00 x 1.00 m" in out, out
    assert "SM_blob_LOD2: 750 tris" in out and "SM_blob_LOD0_Collider" in out, out
    assert "0 with issues - ready to export" in out and "blob.fbx (4 objects" in out, out
    assert "dims 1.0 img True" in out, out
    assert (tmp_path / "blob.fbx").exists()
