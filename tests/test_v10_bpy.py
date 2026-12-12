"""v1.0 pipeline in real Blender: headless batch."""

import os
import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
pytest.importorskip("requests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

from draco_blender_mcp import cli  # noqa: E402

S = addon.DracoMCPServer()


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


def test_batch_fix_and_export_and_custom_recipe(tmp_path):
    src, out = tmp_path / "models", tmp_path / "out"
    (src / "sub").mkdir(parents=True)
    run(f"""
for i, k in enumerate(("crate", "rock")):
    draco.scene.clear(); o = getattr(draco.make, k)(seed=i); o.scale = (2, 2, 2)
    draco.export.unity_fbx({str(src)!r} + ("/sub" if i else "") + f"/{{k}}.fbx", [o])
""")
    (src / "broken.obj").write_text("v 0 0\nf 1 2 3\n")  # bad OBJ: Blender imports nothing or fails; either way no crash
    (src / "notes.txt").write_text("ignored")
    lines = []
    with pytest.raises(SystemExit) as e:
        for line in cli.batch("fix-and-export", src, out, blender=sys.executable):
            lines.append(line)
    text = "\n".join(lines)
    assert lines[0].startswith("3 files"), text
    assert any(l.startswith("ok   crate.fbx") and "-> crate.fbx" in l for l in lines), text
    assert any(l.startswith("ok   sub/rock.fbx") for l in lines), text
    assert e.value.code == 1 and "1 failed" in lines[-1], text  # the empty OBJ has no mesh to export
    assert (out / "crate.fbx").exists() and (out / "rock.fbx").exists()
    # fix() applied the 2x scale: the exported crate is twice the size with scale 1
    check = run(f"""
draco.scene.clear(); bpy.ops.import_scene.fbx(filepath={str(out / 'crate.fbx')!r})
o = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
print(tuple(round(s, 3) for s in o.scale), round(o.dimensions.z, 2))
""").splitlines()[-2]
    assert check.startswith("(1.0, 1.0, 1.0)") and float(check.split()[-1]) > 1.0, check
    recipe = tmp_path / "count.py"
    recipe.write_text("result = f'{len(objects)} meshes, first {objects[0].name}'\n")
    lines = list(cli.batch(str(recipe), src / "sub", out, blender=sys.executable))
    assert lines[1].startswith("ok   rock.fbx") and "1 meshes, first SM_Rock" in lines[1], lines
    assert lines[-1].startswith("done: 1 ok, 0 failed"), lines


def test_scene_relations_match_ground_truth():
    out = run("""
draco.scene.clear()
def cube(name, loc, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.name = name; o.scale = size
    return o
cube('Floor', (0, 0, -0.05), (10, 10, 0.1))
cube('Crate', (0, 0, 0.5), (1, 1, 1))            # rests on the floor
cube('Box', (0, 0, 1.25), (0.5, 0.5, 0.5))         # rests on the crate
cube('Wall', (3, 0, 1), (1, 4, 2))
cube('Pipe', (3.4, 0, 1), (1, 0.2, 0.2))           # sticks 0.1 m into the wall... and 0.4 out
cube('Lamp', (-3, 0, 2.5), (0.3, 0.3, 0.3))        # floating
cube('Shell', (-3, 3, 1.5), (2, 2, 2))
cube('Core', (-3, 3, 1.5), (0.5, 0.5, 0.5))        # inside the shell
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0.6, 2.0, 0.5)); bpy.context.object.name = 'Ball'
cube('Side', (1.6, 2.0, 0.5), (1, 1, 1))           # its face at x=1.1 touches the ball's side
cube('Far', (3.0, 2.0, 0.5), (0.5, 0.5, 1))        # 0.65 m from Side
print(draco.scene.relations())
""")
    lines = set(out.splitlines()[:-1])
    assert "Crate rests on Floor" in lines, out
    assert "Box rests on Crate" in lines, out
    assert any(l.startswith("Pipe overlaps Wall by ") or l.startswith("Wall overlaps Pipe by ") for l in lines), out
    pipe = next(l for l in lines if "Pipe" in l and "overlaps" in l)
    assert abs(float(pipe.split(" by ")[1].split()[0]) - 0.4) < 0.02, out  # deepest pipe vertex is 0.4 m into the wall
    assert "Core is inside Shell" in lines, out
    assert "Lamp floats 2.35 m above z=0" in lines, out
    assert not any("Core" in l and "floats" in l for l in lines), out
    assert not any("Crate" in l and "overlaps" in l for l in lines), out  # resting is not overlapping
    assert "Ball rests on Floor" in lines and "Side rests on Floor" in lines, out
    assert "Ball touches Side" in lines, out
    assert not any("Far" in l and "Side" in l for l in lines), out
    assert "Shell floats 0.50 m above z=0" in lines and not any(l.startswith("Pipe floats") for l in lines), out


def test_checkpoint_rollback_restores_exact_scene():
    fingerprint = """
import hashlib
def fp():
    h = hashlib.sha1()
    for o in sorted(bpy.data.objects, key=lambda o: o.name):
        h.update(o.name.encode()); h.update(repr([round(v, 6) for v in (*o.location, *o.rotation_euler, *o.scale)]).encode())
        if o.type == 'MESH':
            h.update(repr([tuple(round(c, 6) for c in v.co) for v in o.data.vertices]).encode())
            h.update(repr([m.name for m in o.data.materials if m]).encode())
    return h.hexdigest()[:12], len(bpy.data.objects)
"""
    out = run(fingerprint + """
draco.scene.clear()
draco.make.house(seed=1); draco.make.tree(seed=2).location.x = 4
print(fp()); print(draco.checkpoint('before roof'))
""")
    before = out.splitlines()[0]
    out = run(fingerprint + """
bpy.data.objects.remove(bpy.data.objects['SM_Tree_2'])
h = bpy.data.objects['SM_House_1']; h.location.z = 3; h.data.vertices[0].co.x += 1
draco.make.rock(seed=5)
print(fp())
""")
    assert out.splitlines()[0] != before, out
    out = run(fingerprint + """
print(draco.rollback('before roof')); print(fp()); print(draco.scene.checkpoints())
""")
    lines = out.splitlines()
    assert lines[0].startswith("rolled back to 'before roof'"), out
    assert lines[1] == before, out
    assert lines[2] == "before roof", out


def test_web_export_writes_viewer_and_compressed_glb(tmp_path):
    out = run(f"""
draco.scene.clear()
h = draco.make.house(seed=3)
print(draco.export.web(r"{tmp_path / 'site'}", [h], name="house"))
print(draco.export.web(r"{tmp_path / 'raw'}", [h], name="house", draco_compression=False))
""")
    assert "http.server" in out, out
    html = (tmp_path / "site" / "index.html").read_text()
    assert "house.glb" in html and "DRACOLoader" in html, html[:200]
    packed, raw = (tmp_path / d / "house.glb" for d in ("site", "raw"))
    assert b"KHR_draco_mesh_compression" in packed.read_bytes()[:4096]
    assert packed.stat().st_size < raw.stat().st_size


def test_usd_and_usdz_export(tmp_path):
    import zipfile
    out = run(f"""
draco.scene.clear()
h = draco.make.house(seed=3)
print(draco.export.usd(r"{tmp_path / 'house.usda'}", [h]))
print(draco.export.usd(r"{tmp_path / 'house.usdz'}", [h]))
""")
    assert "house.usdz (1 objects" in out, out
    usda = (tmp_path / "house.usda").read_text()
    assert 'upAxis = "Y"' in usda and "metersPerUnit = 1" in usda and "UsdPreviewSurface" in usda
    assert any(n.endswith(".usdc") for n in zipfile.ZipFile(tmp_path / "house.usdz").namelist())


def test_render_job_reports_frames_and_samples(tmp_path):
    out = run(f"""
draco.scene.clear(); draco.make.crate(seed=1)
cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam')); bpy.context.scene.collection.objects.link(cam)
cam.location = (3, -3, 2.5); bpy.context.scene.camera = cam
j = draco.jobs.start(r'''
s = bpy.context.scene; s.render.engine = "CYCLES"; s.cycles.samples = 16; s.cycles.device = "CPU"
s.render.resolution_x = s.render.resolution_y = 32; s.frame_start, s.frame_end = 1, 2
s.render.filepath = {str(tmp_path / 'f_')!r}; bpy.ops.render.render(animation=True); result = "ok"
''', name='anim')
print(j.result(wait=120)); print(j.log(200))
""", timeout=150)
    assert out.startswith("ok"), out
    assert "DRACO_FRAME 2 1 2 1" in out and "DRACO_SAMPLES 16/16" in out, out
    import time
    log = tmp_path / "log.txt"
    job = addon.draco.jobs.Job("x", None, str(tmp_path))
    log.write_text(f"DRACO_FRAME 1 1 4 1\nDRACO_SAMPLES 16/16 1.0 -1\nDRACO_FRAME 2 1 4 1\nDRACO_SAMPLES 8/16 {time.time():.2f} -1\n")
    assert job._progress() == (1.5 / 4, ", frame 2/4")
    log.write_text(f"DRACO_FRAME 1 1 1 1\nDRACO_SAMPLES 8/16 {time.time() - 5:.2f} 10\n")
    assert abs(job.progress() - 0.75) < 0.02  # half done, then half of Cycles' 10 s ETA has passed


def test_unreal_fbx_ucx_siblings_in_centimeters(tmp_path):
    fbx = tmp_path / "props.fbx"
    out = run(f"""
draco.scene.clear()
c = draco.make.crate(seed=1, name='SM_Crate'); c.location = (2, 1, 0)
print(draco.export.unreal_fbx(r"{fbx}", [c]))
print(bpy.data.objects['UCX_SM_Crate_00'].parent.name)
draco.scene.clear(); bpy.ops.import_scene.fbx(filepath=r"{fbx}")
print(sorted((o.name, o.parent and o.parent.name, tuple(round(v, 3) for v in o.matrix_world.translation)) for o in bpy.data.objects))
""")
    lines = [l for l in out.splitlines() if not l.startswith("FBX version")]
    assert "(2 objects" in lines[0] and lines[1] == "SM_Crate", out  # scene keeps the collider parented
    assert lines[2] == "[('SM_Crate', None, (2.0, 1.0, 0.0)), ('UCX_SM_Crate_00', None, (2.0, 1.0, 0.0))]", out
    import struct
    data = fbx.read_bytes()
    i = data.index(b"UnitScaleFactor")
    assert struct.pack("<d", 100.0) in data[i:i + 60]  # centimeters, what Unreal expects


def test_asset_report_lists_every_asset_with_costs(tmp_path):
    out = run(f"""
draco.scene.clear()
h = draco.make.house(seed=1)
c = draco.make.crate(seed=2); c2 = c.copy(); bpy.context.scene.collection.objects.link(c2)
m = bpy.data.materials.new('M_Wood')
m.node_tree.nodes.new('ShaderNodeTexImage').image = bpy.data.images.new('T_Wood', 1024, 1024)
c.data.materials.clear(); c.data.materials.append(m); draco.mesh.collider(c)
print(draco.check.asset_report(r"{tmp_path / 'r.csv'}")); draco.check.asset_report(r"{tmp_path / 'r.html'}")
""")
    rows = (tmp_path / "r.csv").read_text().splitlines()
    assert rows[1] == "SM_Crate_2,2,108,72,1,2,1,5.33", rows  # 1024x1024 RGBA + mips, two instances
    assert rows[2].startswith("SM_House_1,1,") and rows[3].startswith("TOTAL"), rows
    assert not any("Collider" in r for r in rows)
    html = (tmp_path / "r.html").read_text()
    assert "<td>SM_House_1</td>" in html and "TOTAL" in html


def test_visual_diff_highlights_only_changed_pixels():
    import numpy as np

    snap = addon.draco.snap
    a = np.full((40, 60, 4), 0.5, np.float32)
    b = a.copy()
    b[10:20, 30:40, :3] = 0.9  # the edit
    canvas, share = snap._highlight(a, b)
    assert canvas.shape == (40, 124, 4) and abs(share - 100 / 2400) < 1e-6
    after = canvas[:, 64:]
    assert after[15, 35, 0] > 0.6 and after[15, 35, 1] < 0.5  # changed: red
    assert np.allclose(after[35, 5, :3], 0.5 * 0.45)  # unchanged: dimmed
    assert np.allclose(after[7, 35, :3], (1.0, 0.85, 0.0))  # box edge just outside the change
    assert np.allclose(canvas[:, :60], a[..., :] * [1, 1, 1, 0] + [0, 0, 0, 1])  # before untouched
    assert "call draco.snap.before() first" in run("print(draco.snap.diff())")


def test_set_size_and_measure_to_a_tenth_of_a_millimetre():
    out = run("""
draco.scene.clear()
bpy.ops.mesh.primitive_cube_add(size=1); p = bpy.context.object; p.name = 'Plate'
p.rotation_euler.z = 0.3; p.scale = (3, 1, 2)
draco.mesh.set_size(p, 123.4, 56.7, 8.9, unit='mm')
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.01); s = bpy.context.object; s.name = 'Ball'
draco.mesh.set_size(s, x=25.4, unit='mm', uniform=True)
print(draco.scene.measure(unit='mm', digits=2)); print(tuple(p.scale), round(p.rotation_euler.z, 3))
""")
    lines = out.splitlines()
    assert lines[0].startswith("Plate: 123.40 x 56.70 x 8.90 mm, area 17199.34 mm2, volume 62271.35 mm3"), out
    assert lines[1].startswith("Ball: 25.40 x 25.40 x 25.40 mm"), out
    assert lines[2] == "(1.0, 1.0, 1.0) 0.3", out  # scale baked into the mesh, rotation left alone


def test_sweep_road_uvs_follow_the_length():
    out = run("""
draco.scene.clear()
road = draco.make.sweep([(0,0,0), (10,5,0), (20,-5,1), (30,0,2), (40,10,2)], 'road')
me = road.data; uvl = me.uv_layers[0].data; r = []
for p in me.polygons:
    uv = [uvl[i].uv for i in p.loop_indices]
    r.append(abs(sum(uv[i].x * uv[i-1].y - uv[i-1].x * uv[i].y for i in range(len(uv)))) / 2 / p.area)
m = sum(r) / len(r); mid = [(me.vertices[i].co + me.vertices[i+1].co) / 2 for i in range(0, len(me.vertices), 2)]
length = sum((a - b).length for a, b in zip(mid, mid[1:]))
print(round(max(abs(x - m) for x in r) / m, 3), round(min(p.normal.z for p in me.polygons), 2), round(max(d.uv.y for d in uvl) * 4 / length, 3))
pipe = draco.make.sweep([(0,0,1), (5,0,1), (10,0,1)], 'pipe', width=0.4)
print(all(p.normal.dot(p.center - mathutils.Vector((p.center.x, 0, 1))) > 0 for p in pipe.data.polygons), len(pipe.data.polygons))
bpy.ops.curve.primitive_bezier_circle_add(radius=5); c = bpy.context.object
cab = draco.make.sweep(c, 'cable'); vs = cab.data.vertices
print(round((vs[0].co - vs[len(vs) - 7].co).length, 4))
""")
    stretch, nz, v_per_width = out.splitlines()[0].split()
    assert float(stretch) < 0.05 and float(nz) > 0.95 and abs(float(v_per_width) - 1) < 0.01, out  # V = metres / width
    assert out.splitlines()[1] == "True 80", out  # pipe faces point outward, a ring every metre
    assert out.splitlines()[2] == "0.0", out  # a cyclic curve closes its loop


SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="0 0 200 100">
<path fill="#e8432e" fill-rule="evenodd" d="M50 5 A45 45 0 1 1 49.9 5 Z M50 25 A25 25 0 1 0 50.1 25 Z"/>
<path fill="#2e7de8" d="M150 5 L162 38 L197 38 L169 59 L179 95 L150 73 L121 95 L131 59 L103 38 L138 38 Z"/></svg>"""


def test_logo_from_svg_text_and_traced_png(tmp_path):
    (tmp_path / "logo.svg").write_text(SVG)
    out = run(f"""
import bmesh, numpy as np
yy, xx = np.mgrid[0:150, 0:300]; r = np.hypot(xx - 75, yy - 75)
inside = ((r < 60) & (r > 30)) | ((abs(xx - 220) < 50) & (abs(yy - 75) < 50) & ~((abs(xx - 220) < 15) & (abs(yy - 75) < 15)))
px = np.zeros((150, 300, 4), np.float32); px[inside] = (0.1, 0.5, 0.9, 1.0)
img = bpy.data.images.new('t', 300, 150, alpha=True); img.pixels.foreach_set(px[::-1].ravel())
img.filepath_raw = r"{tmp_path / 'badge.png'}"; img.file_format = 'PNG'; img.save(); bpy.data.images.remove(img)
draco.scene.clear()
for o in (draco.make.logo(r"{tmp_path / 'logo.svg'}", size=2.0), draco.make.logo(text='Draco', size=2.0),
          draco.make.logo(image=r"{tmp_path / 'badge.png'}", size=2.0)):
    bm = bmesh.new(); bm.from_mesh(o.data)
    euler = len(bm.verts) - len(bm.edges) + len(bm.faces)
    print(o.name, round(o.dimensions.x, 4), all(e.is_manifold for e in bm.edges), bm.calc_volume(signed=True) > 0, euler, len(bm.faces) < 1500)
print(len(bpy.data.curves), sorted(o.name for o in bpy.data.objects))
""")
    lines = out.splitlines()
    assert lines[0] == "SM_Logo 2.0 True True 2 True", out  # ring (hole kept) + star, closed, normals out
    assert lines[1].startswith("SM_Text_Draco 2.0 True True"), out
    assert lines[2] == "SM_badge 2.0 True True 0 True", out  # traced ring and holed square: both holes survive
    assert lines[3] == "0 ['SM_Logo', 'SM_Text_Draco', 'SM_badge']", out  # no curves left behind


def test_print_checks_hollow_and_3mf(tmp_path):
    import zipfile
    import xml.etree.ElementTree as ET
    out = run(f"""
draco.scene.clear()
bpy.ops.mesh.primitive_cube_add(size=0.03, location=(0, 0, 0.015)); base = bpy.context.object; base.name = 'Base'
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.01, 0.04)); fin = bpy.context.object; fin.scale = (0.02, 0.0005, 0.02)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.025, 0, 0.025)); shelf = bpy.context.object; shelf.scale = (0.02, 0.02, 0.004)
for o in (fin, shelf):
    m = base.modifiers.new('U', 'BOOLEAN'); m.operation = 'UNION'; m.object = o; m.solver = 'EXACT'
    bpy.context.view_layer.objects.active = base; bpy.ops.object.modifier_apply(modifier=m.name); bpy.data.objects.remove(o)
print(draco.check.printable(base))
bpy.ops.mesh.primitive_cube_add(size=0.02, location=(0.08, 0, 0.01)); box = bpy.context.object; box.name = 'Box'
draco.mesh.hollow(box, wall=2.0); print(draco.check.printable(box, min_wall=2.5))
draco.export.threemf(r"{tmp_path / 'p.3mf'}", [base, box]); draco.export.stl(r"{tmp_path / 'p.stl'}", [box])
draco.scene.clear(); bpy.ops.wm.stl_import(filepath=r"{tmp_path / 'p.stl'}"); print(tuple(round(v, 2) for v in bpy.context.object.dimensions))
""")
    lines = [l for l in out.splitlines() if not l.startswith(("Timer", "STL"))]
    assert lines[:4] == ["Base: watertight", "volume 28800.0 mm3",
                         "thin walls: 4 faces, 11% of the surface under 0.8 mm, thinnest 0.50 mm",
                         "overhangs past 45 deg: 5% of the surface (needs supports)"], out
    assert lines[5] == "volume 3904.0 mm3" and lines[6].endswith("thinnest 2.00 mm"), out  # 20 mm cube, 2 mm walls
    assert lines[8] == "(20.0, 20.0, 20.0)", out  # STL in millimetres
    z = zipfile.ZipFile(tmp_path / "p.3mf")
    assert {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"} <= set(z.namelist())
    model = ET.fromstring(z.read("3D/3dmodel.model"))
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    assert model.get("unit") == "millimeter" and len(model.findall(".//m:object", ns)) == 2
    xs = [float(v.get("x")) for v in model.findall(".//m:vertex", ns)]
    assert max(xs) == 90.0 and min(xs) == -15.0  # world placement baked, in mm


def test_camera_sequence_cuts_eases_and_renders(tmp_path):
    out = run(f"""
draco.scene.clear()
h = draco.make.house(seed=1); c = draco.make.character(seed=2); c.location = (3, -2, 0)
print(draco.camera.sequence([
    {{"move": "dolly", "target": h, "seconds": 1}},
    {{"move": "orbit", "target": c, "line": "We have to leave before it gets dark, the bridge will not hold."}},
    {{"move": "static", "target": c, "shake": 0.4, "seconds": 1}}], fps=12).splitlines()[-1])
s = bpy.context.scene
cams = []
for m in sorted(s.timeline_markers, key=lambda m: m.frame):
    nxt = [k.frame for k in s.timeline_markers if k.frame > m.frame]; end = min(nxt) - 1 if nxt else s.frame_end
    pos, aim = [], []
    for f in range(m.frame, end + 1):
        s.frame_set(f); pos.append(m.camera.matrix_world.translation.copy()); aim.append(bpy.data.objects[m.camera.name + '_Aim'].matrix_world.translation.copy())
    v = [(pos[i + 1] - pos[i]).length for i in range(len(pos) - 1)]
    top = max(v) or 1
    cams.append((m.frame, s.camera.name, round(v[0] / top, 2), round(v[-1] / top, 2), round(max((a - aim[0]).length for a in aim), 3) > 0))
print(cams)
s.render.fps = 12
print(draco.render.video(r"{tmp_path / 'cut.mp4'}", size=64, engine='workbench'))
""", timeout=120)
    lines = out.splitlines()
    assert lines[0] == "3 shots, 8.0s; render with draco.render.video(path)", out  # 1 s + 13 words (6 s) + 1 s
    cams = eval(lines[1])
    assert [c[:2] for c in cams] == [(1, "CAM_Shot1"), (13, "CAM_Shot2"), (85, "CAM_Shot3")], out  # markers cut
    assert all(c[2] < 0.3 and c[3] < 0.3 for c in cams[:2]), out  # moves ease in and out
    assert cams[2][4] and not cams[0][4], out  # only the shaky shot's aim moves
    assert "video 96 frames 114x64" in lines[2] and (tmp_path / "cut.mp4").stat().st_size > 0, out


def test_terrain_heightmap_round_trips(tmp_path):
    import numpy as np

    out = run(f"""
draco.scene.clear()
t = draco.make.terrain(size=50, height=10, resolution=33, seed=1)
import numpy as np
co = np.zeros(33 * 33 * 3); t.data.vertices.foreach_get("co", co)
np.save(r"{tmp_path / 'z.npy'}", co.reshape(33, 33, 3)[:, :, 2])
print(len(t.data.polygons), round(max(t.dimensions), 2))
print(draco.export.heightmap(t, r"{tmp_path / 'h.raw'}", resolution=33))
draco.export.heightmap(t, r"{tmp_path / 'h.png'}", resolution=33)
""")
    lines = out.splitlines()
    assert lines[0] == "1024 50.0", out
    assert "Resolution 33" in lines[1] and "50.0 x 10.00 x 50.0" in lines[1], out
    z = np.load(tmp_path / "z.npy")  # rows run along +Y, like the RAW
    raw = np.fromfile(tmp_path / "h.raw", "<u2").reshape(33, 33) / 65535 * 10
    assert (tmp_path / "h.raw").stat().st_size == 33 * 33 * 2
    assert np.abs(raw - z).max() < 0.01, np.abs(raw - z).max()  # edges and corners included
    png = (tmp_path / "h.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[16:26] == (33).to_bytes(4, "big") * 2 + b"\x10\x00"  # 16-bit gray


def test_vertex_ao_darkens_contact_and_wires_material(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
bpy.ops.mesh.primitive_plane_add(size=6); g = bpy.context.object
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5)); c = bpy.context.object
for o in (g, c):
    m = o.modifiers.new('s', 'SUBSURF'); m.levels = 3; m.subdivision_type = 'SIMPLE'
    bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier='s')
print(draco.mat.vertex_ao([g, c], distance=1.0, samples=16))
def ao(o):
    a = np.zeros(len(o.data.vertices) * 4); o.data.color_attributes['AO'].data.foreach_get('color', a); return a.reshape(-1, 4)[:, 0]
d = np.array([max(abs(v.co.x), abs(v.co.y)) for v in g.data.vertices]); z = np.array([v.co.z for v in c.data.vertices])
print(ao(g)[(d > 0.7) & (d < 0.8)].mean() < 0.9, ao(g)[d > 2.5].mean() > 0.97, ao(c)[z < -0.4].mean() < ao(c)[z > 0.49].mean())
b = next(n for n in c.material_slots[0].material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
print(b.inputs['Base Color'].links[0].from_node.blend_type, bpy.context.scene.render.engine)
draco.export.glb(r"{tmp_path / 'ao.glb'}")
""", timeout=120)
    lines = out.splitlines()
    assert lines[1] == "True True True", out  # ground darkens by the cube, open ground and cube top stay lit
    assert lines[2].startswith("MULTIPLY") and "CYCLES" not in lines[2], out  # engine restored
    import json, struct
    b = (tmp_path / "ao.glb").read_bytes()
    j = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])
    assert all("COLOR_0" in p["attributes"] for m in j["meshes"] for p in m["primitives"])


def test_glow_keeps_halo_in_alpha(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
bpy.ops.mesh.primitive_uv_sphere_add(radius=1); s = bpy.context.object
draco.mat.assign(s, draco.mat.pbr('M_Orb', (0.1, 0.6, 1, 1), emission=(0.1, 0.6, 1, 1), strength=1.5))
bpy.ops.mesh.primitive_cube_add(size=1.2, location=(2.2, 0, 0)); c = bpy.context.object
draco.mat.assign(c, draco.mat.pbr('M_Box', (0.5, 0.3, 0.2, 1)))
draco.render.icon([s, c], path=r"{tmp_path / 'i.png'}", size=128, yaw=0, pitch=0, preview=False)
print(draco.render.glow(r"{tmp_path / 'i.png'}", out=r"{tmp_path / 'g.png'}", preview=False))
a, b = draco.render._load(r"{tmp_path / 'i.png'}"), draco.render._load(r"{tmp_path / 'g.png'}")
ys, xs = np.nonzero(a[..., 3] > 0.5); orb = xs < 64  # orb on the left half
halo = (b[..., 3] > 0.05) & (a[..., 3] == 0)
hx = np.nonzero(halo)[1]
print(halo.sum() > 50, hx.max() < xs[~orb].min(), b[0, 0, 3] == 0)
hy, hx = np.nonzero(halo)
print(np.round(b[hy, hx, :3].mean(0), 2).tolist())
box = (a[..., 3] > 0.99) & (np.arange(128)[None, :] > 80)
print(float(np.abs(a[box] - b[box]).max()) < 0.02)
""", timeout=120)
    lines = out.splitlines()
    assert lines[1] == "True True True", out  # halo only around the emissive orb (not the box), corners stay clear
    r, g, b = eval(lines[2])
    assert b > r + 0.2, out  # halo keeps the orb's cyan
    assert lines[3] == "True", out  # the matte box is untouched


def test_pixelate_walk_sheet(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
c = draco.make.character(seed=2); draco.rig.humanoid(c); rig = bpy.data.objects['SK_Character_2']; draco.rig.walk(rig)
draco.render.sprite_sheet(rig, frames=4, size=32, path=r"{tmp_path / 's.png'}")
print(draco.render.pixelate(r"{tmp_path / 's.png'}", colors=8, out=r"{tmp_path / 'p.png'}", preview=False))
p = draco.render._load(r"{tmp_path / 'p.png'}")
a = p[..., 3]
print(sorted(np.unique(a.round(3)).tolist()), len(np.unique(p[a > 0][:, :3].round(3), axis=0)) <= 9)
dark = np.all(np.abs(p[..., :3] - [0.102, 0.063, 0.125]) < 0.01, -1) & (a > 0)
print(dark.sum() > 40, len({{p[:, i * 32:(i + 1) * 32, 3].tobytes() for i in range(4)}}))
""", timeout=180)
    lines = out.splitlines()
    assert lines[0].startswith("pixel art 128x32"), out
    assert lines[1] == "[0.0, 1.0] True", out  # hard alpha, 8 colours plus the outline
    assert lines[2] == "True 4", out  # outlined, every frame a different pose


def test_chart_from_csv_grows_bars(tmp_path):
    (tmp_path / "d.csv").write_text('Quarter,2025,2026\nQ1,100,150\nQ2,"1,000",200\nQ3,50,250\n', encoding="utf-8")
    out = run(f"""
draco.scene.clear()
bpy.context.scene.render.fps = 24
bars = draco.make.chart(r"{tmp_path / 'd.csv'}", height=4, seconds=1, stagger=0.25)
s = bpy.context.scene
print(len(bars), s.frame_end, sorted(o.name for o in bpy.data.objects if o.type == 'FONT'))
print([round(b.scale.z, 2) for b in bars])
s.frame_set(1); print([round(b.scale.z, 2) for b in bars[:3]])
s.frame_set(13); print([round(b.scale.z, 2) for b in bars[:3]])
""")
    lines = out.splitlines()
    assert lines[0] == "6 79 ['Chart_Q1_label', 'Chart_Q2_label', 'Chart_Q3_label']", out  # 6th bar 31-55, +1 s hold
    assert lines[1] == "[0.4, 0.6, 4.0, 0.8, 0.2, 1.0]", out  # scaled to the tallest (1,000 -> 4 m)
    assert lines[2] == "[0.0, 0.0, 0.0]", out
    first, second, third = eval(lines[3])
    assert 0.1 < first < 0.4 and 0 < second / 0.6 < first / 0.4 and third == 0, out  # staggered, eased in


def _pdb(path):
    import math

    def rec(i, name, el, x, y, z, alt=" "):
        return f"HETATM{i:>5} {name:<4}{alt}MOL A   1    {x:8.3f}{y:8.3f}{z:8.3f}  1.00  0.00          {el:>2}\n"

    lines = [rec(k + 1, f"C{k}", "C", 1.39 * math.cos(math.radians(60 * k)), 1.39 * math.sin(math.radians(60 * k)), 0) for k in range(6)]
    lines += [rec(k + 7, f"H{k}", "H", 2.48 * math.cos(math.radians(60 * k)), 2.48 * math.sin(math.radians(60 * k)), 0) for k in range(6)]
    t = 1.09 / math.sqrt(3)  # methane, tetrahedral: H-H 1.78 A must not bond
    lines += [rec(13, "C", "C", 10, 0, 0)] + [rec(14 + k, "H", "H", 10 + a * t, b * t, c * t)
                                              for k, (a, b, c) in enumerate(((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)))]
    lines += [rec(18, "O", "O", 10, 5, 0, alt="B"), rec(50, "ZN", "ZN", -10, 0, 0), rec(51, "ZN", "ZN", -13, 0, 0)]
    path.write_text("".join(lines) + "CONECT   50   51   51\nCONECT   51   50\nEND\n")


def test_molecule_bonds_and_math_surface(tmp_path):
    _pdb(tmp_path / "m.pdb")
    out = run(f"""
draco.scene.clear()
m = draco.make.molecule(r"{tmp_path / 'm.pdb'}")
print(m['draco_formula'], m['draco_atoms'], m['draco_bonds'], [s.material.name for s in m.material_slots])
s = draco.make.surface('sin(r) / (r + 0.5)', size=20, resolution=81)
print(len(s.data.vertices), round(s.dimensions.x, 2), round(max(v.co.z for v in s.data.vertices), 3))
""")
    lines = out.splitlines()
    # benzene 12 bonds + methane 4 + Zn-Zn from CONECT once; altLoc B oxygen skipped; Zn too far apart to bond by distance
    assert lines[0] == "C7H10Zn2 19 17 ['M_Atom_C', 'M_Atom_H', 'M_Atom_ZN', 'M_Bond']", out
    assert lines[1].startswith("6561 20.0 ") and 0.5 < float(lines[1].split()[2]) <= 1.0, out


def test_panorama_and_usdz_from_one_scene(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
bpy.ops.mesh.primitive_plane_add(size=40)
for i, (x, y, col) in enumerate(((0, 6, (1, 0, 0)), (6, 0, (0, 0, 1)), (0, -6, (1, 1, 0)), (-6, 0, (0, 1, 0)))):
    bpy.ops.mesh.primitive_cube_add(size=2, location=(x, y, 1.7))
    draco.mat.assign(bpy.context.object, draco.mat.pbr(f'M{{i}}', col + (1,), emission=col + (1,), strength=2))
for o in list(bpy.data.objects):
    if o.type == 'CAMERA': bpy.data.objects.remove(o)
print(draco.render.panorama(r"{tmp_path / 'p.png'}", size=256, samples=4))
p = draco.render._load(r"{tmp_path / 'p.png'}"); h, w = p.shape[:2]; mid = p[h // 2]
print(w, h, ''.join('RGB'[int(np.argmax(mid[int(w * f) % w, :3]))] for f in (0.5, 0.25, 0.75)), min(mid[0, :2]) > mid[0, 2] + 0.15)
print(float(np.abs(p[:, 0, :3] - p[:, -1, :3]).mean()) < 0.03, bpy.context.scene.camera, bpy.context.scene.render.engine)
draco.export.usd(r"{tmp_path / 's.usdz'}")
""", timeout=180)
    lines = out.splitlines()
    assert lines[1] == "256 128 RGB True", out  # front red at the centre, -X green left, +X blue right, yellow behind on the seam
    assert lines[2].startswith("True None") and "CYCLES" not in lines[2], out  # seamless, camera and engine restored
    assert (tmp_path / "s.usdz").stat().st_size > 1000


def test_vertical_clips_show_the_model(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
c = draco.make.character(seed=3)
print(draco.render.turntable(c, r"{tmp_path / 't.mp4'}", seconds=1, fps=4, size=64, aspect='9:16'))
h = draco.make.house(seed=2); h.location = (6, 4, 0)  # moved in the same script: bounds must not be stale
draco.camera.sequence([{{"move": "static", "target": h, "seconds": 0.5}}], fps=4)
print(draco.render.video(r"{tmp_path / 'v.mp4'}", size=64, aspect='9:16', engine='workbench'))
aim = bpy.data.objects['CAM_Shot1_Aim'].location
print(round(aim.x), round(aim.y))
img = bpy.data.images.load(r"{tmp_path / 't.mp4'}")
px = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)
print(img.source, tuple(img.size), int((px[..., :3].max(-1) > 0.2).sum()))
""", timeout=180)
    lines = out.splitlines()
    assert "64x114" in lines[0] and "64x114" in lines[1], out  # 9:16, short side = size, even numbers
    assert lines[2] == "6 4", out
    src, size, lit = lines[3].split(" (")[0], lines[3].split(" (")[1].split(")")[0], int(lines[3].split()[-1])
    assert src == "MOVIE" and size == "64, 114" and lit > 150, out  # the character is on screen, not a black frame


def test_product_shot_on_white_with_soft_shadow(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5)); c = bpy.context.object
draco.mat.assign(c, draco.mat.pbr('M_Red', (0.8, 0.05, 0.05, 1)))
print(draco.render.product(c, r"{tmp_path / 'p.png'}", size=128, samples=16, preview=False))
p = draco.render._load(r"{tmp_path / 'p.png'}")
grey = p[..., :3].max(-1) - p[..., :3].min(-1) < 0.05  # floor and shadow pixels, not the red cube
v = p[..., 0][grey]
print(p[0, 0, :3].min() > 0.98, p[0, -1, :3].min() > 0.98, p[..., 3].min() == 1.0)
print(v.min() < 0.85, ((v > 0.3) & (v < 0.95)).sum() > 100)
print('DracoFloor' in bpy.data.objects, bpy.context.scene.render.engine)
""", timeout=180)
    lines = out.splitlines()
    assert lines[1] == "True True True", out  # white in front (rows run bottom-up), opaque
    assert lines[2] == "True True", out  # a shadow, with a soft gradient of greys
    assert lines[3].startswith("False") and "CYCLES" not in lines[3], out


def test_saved_script_becomes_addon(tmp_path, monkeypatch):
    import zipfile

    monkeypatch.setattr(addon.draco.scripts, "DIR", tmp_path)
    out = run(f"""
draco.scripts.save('ring-of-cubes', 'for i in range(count):\\n    bpy.ops.mesh.primitive_cube_add(size=size, location=(i * 2, 0, 0))\\nresult = f"{{count}} cubes"', 'Cubes in a row')
print(draco.scripts.to_addon('ring-of-cubes', r"{tmp_path / 'a.zip'}", params={{'count': 3, 'size': 0.5}}))
""")
    assert "add-on 'ring_of_cubes'" in out, out
    z = zipfile.ZipFile(tmp_path / "a.zip")
    assert z.namelist() == ["draco_ring_of_cubes/__init__.py"]
    z.extractall(tmp_path / "addons")
    out = run(f"""
import sys; sys.path.insert(0, r"{tmp_path / 'addons'}")
import draco_ring_of_cubes as m
m.register()
try:
    draco.scene.clear(); bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()
    print(m.bl_info['name'], m.bl_info['description'], bpy.ops.draco.ring_of_cubes(count=4, size=0.25))
    print(len(bpy.data.objects), {{round(o.dimensions.x, 2) for o in bpy.data.objects}}, bpy.types.DRACO_PT_ring_of_cubes.bl_category)
finally:
    m.unregister(); sys.path.pop(0); del sys.modules['draco_ring_of_cubes']
""")
    lines = out.splitlines()
    assert lines[0] == "Ring Of Cubes Cubes in a row {'FINISHED'}", out
    assert lines[1] == "4 {0.25} Draco", out  # operator settings override the defaults


def _osm(path):
    import math

    lat0, lon0 = 51.5, -0.12
    m_lat, m_lon = 1 / 111319.49, 1 / (111319.49 * math.cos(math.radians(lat0)))
    nodes, ways = [], []

    def node(x, y):
        nodes.append(f'<node id="{len(nodes) + 1}" lat="{lat0 + y * m_lat:.9f}" lon="{lon0 + x * m_lon:.9f}"/>')
        return len(nodes)

    def way(wid, ids, tags):
        ways.append(f'<way id="{wid}">' + "".join(f'<nd ref="{i}"/>' for i in ids)
                    + "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items()) + "</way>")

    def rect(x, y, w, d, cw=False):
        ids = [node(x, y), node(x + w, y), node(x + w, y + d), node(x, y + d)][::-1 if cw else 1]
        return ids + [ids[0]]

    way(10, rect(-30, 10, 20, 10), {"building": "yes", "height": "12 m", "name": "Tower"})
    way(11, rect(0, 10, 15, 15, cw=True), {"building": "residential", "building:levels": "5"})
    way(12, rect(20, 10, 10, 8), {"building": "yes"})
    way(13, rect(-30, -20, 10, 10)[:-1], {"building": "yes"})  # not closed: skipped
    way(14, [node(-40, 0), node(0, 0), node(40, 2)], {"highway": "residential"})
    path.write_text('<?xml version="1.0"?><osm version="0.6">' + "".join(nodes + ways) + "</osm>")


def test_osm_block_with_building_heights(tmp_path):
    _osm(tmp_path / "b.osm")
    out = run(f"""
import bmesh
draco.scene.clear()
b = draco.make.osm(r"{tmp_path / 'b.osm'}")
bpy.context.view_layer.update()
for o in b:
    bm = bmesh.new(); bm.from_mesh(o.data)
    print(o.name, [round(v, 1) for v in o.dimensions], all(e.is_manifold for e in bm.edges), bm.calc_volume(signed=True) > 0)
t, r = bpy.data.objects['SM_OSM_Tower'], bpy.data.objects['SM_OSM_11']
print(round(min((r.matrix_world @ v.co).x for v in r.data.vertices) - max((t.matrix_world @ v.co).x for v in t.data.vertices), 2),
      [o.name for o in bpy.data.objects if 'Road' in o.name])
""")
    lines = out.splitlines()
    assert lines[:3] == ["SM_OSM_Tower [20.0, 10.0, 12.0] True True", "SM_OSM_11 [15.0, 15.0, 15.0] True True",
                         "SM_OSM_12 [10.0, 8.0, 6.0] True True"], out  # height, levels x 3 m, default; outward even if clockwise
    assert lines[3] == "10.0 ['SM_OSM_Road_14']", out  # 10 m apart as mapped


def test_kit_tiles_without_gaps_after_snap():
    out = run("""
import math, random
draco.scene.clear()
k = draco.make.kit()
g = 2.0; W, D = 3, 2; placed = []
def put(piece, x, y, rot=0):
    o = k[piece].copy(); bpy.context.scene.collection.objects.link(o)
    o.location = (x + random.uniform(-0.4, 0.4), y + random.uniform(-0.4, 0.4), 0); o.rotation_euler.z = rot + math.radians(random.uniform(-20, 20))
    placed.append(o); return o
random.seed(1)
for i in range(W):
    for j in range(D): put('Floor', i * g, j * g)
for i in range(W + 1):
    for j in range(D + 1):
        if i in (0, W) or j in (0, D): put('Post', i * g, j * g)
for i in range(W):
    put('Wall_Door' if i == 1 else 'Wall', i * g, 0); put('Wall_Window', i * g, D * g)
for j in range(D):
    put('Wall', 0, j * g, math.pi / 2); put('Wall_Window', W * g, j * g, math.pi / 2)
print(draco.scene.snap(placed, 2.0))
bpy.context.view_layer.update()
def span(o, ax):
    vs = [(o.matrix_world @ v.co)[ax] for v in o.data.vertices]; return min(vs), max(vs)
# along the south edge (y = 0): posts and walls must cover x from -0.1 to W*g + 0.1 with no gap
south = sorted(span(o, 0) for o in placed if 'Floor' not in o.name and abs(span(o, 1)[0] + 0.1) < 1e-6)
gaps = [round(b[0] - a[1], 6) for a, b in zip(south, south[1:])]
west = sorted(span(o, 1) for o in placed if 'Floor' not in o.name and abs(span(o, 0)[0] + 0.1) < 1e-6)
print(len(south), set(gaps), len(west), set(round(b[0] - a[1], 6) for a, b in zip(west, west[1:])))
fl = [o for o in placed if 'Floor' in o.name]
print(sorted({(round(span(o, 0)[0], 3), round(span(o, 1)[0], 3)) for o in fl}) == [(i * g, j * g) for i in range(W) for j in range(D)])
""")
    lines = out.splitlines()
    assert lines[0] == "snapped 26 to a 2.0 m grid, 90 deg turns", out
    assert lines[1] == "7 {0.0} 5 {0.0}", out  # south: 4 posts + 3 walls, west: 3 + 2, all touching exactly
    assert lines[2] == "True", out  # floors exactly on their cells


def test_fracture_drop_and_unity_rigidbody_tags(tmp_path):
    out = run(f"""
import bmesh
draco.scene.clear()
s = bpy.context.scene; s.frame_set(1)
c = draco.make.crate(seed=1); c.location = (0, 0, 3)
bpy.context.view_layer.update()
bm = bmesh.new(); bm.from_mesh(c.data); vol0 = bm.calc_volume()
p = draco.mesh.fracture(c, pieces=6, seed=2)
vols = []
for o in p:
    bm = bmesh.new(); bm.from_mesh(o.data); vols.append(bm.calc_volume(signed=True))
print(len(p), abs(sum(vols) - vol0) < 1e-4, all(v > 0 for v in vols), c.hide_render, p[0].material_slots[-1].material.name)
print(draco.physics.drop(p, frames=36), s.frame_end)
s.frame_set(1); z0 = min(o.location.z for o in p); s.frame_set(37); z1 = [o.matrix_world.translation.z for o in p]
print(z0 > 2, max(z1) < 1.5, min(z1) > -0.05, s.rigidbody_world is None, 'DracoFloor' in bpy.data.objects)
print(draco.physics.rigidbody(p, mass=2.5))
draco.export.unity_fbx(r"{tmp_path / 'c.fbx'}", p, animations=True)
draco.scene.clear()
bpy.ops.import_scene.fbx(filepath=r"{tmp_path / 'c.fbx'}")
imp = [o for o in bpy.data.objects if '_Piece_' in o.name]
print(len(imp), sum(1 for o in imp if o.animation_data and o.animation_data.action), {{round(o.get('unity_rigidbody', 0), 1) for o in imp}})
""", timeout=180)
    lines = [ln for ln in out.splitlines() if not ln.startswith("FBX version")]
    assert lines[0] == "6 True True True M_Crate_1_Inside", out  # pieces add up to the crate, closed, outward
    assert lines[1] == "6 objects dropped and baked over frames 1-37 37", out  # scene range = the drop, for FBX
    assert lines[2] == "True True True True False", out  # fell, rests on the floor, simulation cleaned up
    assert lines[4] == "6 6 {2.5}", out  # FBX keeps every piece, its fall and the Unity rigidbody tag


def test_building_from_three_room_plan():
    out = run("""
import math
draco.scene.clear()
col = draco.make.building({"living": (0, 0, 3, 2), "kitchen": (3, 0, 2, 2), "bedroom": (0, 2, 3, 2)})
print(col['draco_doors'], col['draco_windows'], sum('Floor' in o.name for o in col.objects))
doors = sorted((round(o.location.x), round(o.location.y), round(math.degrees(o.rotation_euler.z))) for o in col.objects if 'Door' in o.name)
print(doors)
posts = [(round(o.location.x), round(o.location.y)) for o in col.objects if 'Post' in o.name]
ends = set()
for o in col.objects:
    if 'Wall' in o.name:
        x, y = round(o.location.x), round(o.location.y); turn = round(math.degrees(o.rotation_euler.z))
        ends |= {(x, y), (x + 2, y) if turn == 0 else (x, y + 2)}
print(len(posts) == len(set(posts)), set(posts) == ends, 'SM_Building_Wall' in bpy.data.objects)
try:
    draco.make.building({"a": (0, 0, 2, 2), "b": (1, 1, 2, 2)})
except ValueError as e:
    print(e)
""")
    lines = out.splitlines()
    assert lines[0] == "3 9 16", out  # 6 + 4 + 6 floor cells
    assert lines[1] == "[(2, 4, 0), (4, 0, 0), (6, 2, 90)]", out  # living-bedroom, front (south middle), living-kitchen
    assert lines[2] == "True True False", out  # one post at every wall end, kit originals cleaned up
    assert lines[3] == "b overlaps a at cell (1, 1)", out


def test_storyboard_previz_blockouts_and_cameras():
    out = run("""
draco.scene.clear()
print(draco.camera.storyboard([
    {"subject": "home:house", "move": "push", "seconds": 2},
    {"subject": "mia:character", "move": "dolly", "seconds": 1},
    {"subject": ["mia:character", "truck:vehicle"], "move": "orbit", "seconds": 1},
    {"subject": "bridge:span", "move": "rise", "seconds": 1},
    {"subject": ["home", "mia", "truck", "bridge"], "move": "static", "seconds": 1},
], fps=10).splitlines()[-1])
print(sorted((o.name, o.get('draco_blockout'), round(o.location.x)) for o in bpy.data.objects if o.get('draco_blockout')))
print([m.frame for m in sorted(bpy.context.scene.timeline_markers, key=lambda m: m.frame)])
try:
    draco.camera.storyboard([{"move": "static"}])
except ValueError as e:
    print(e)
""")
    lines = [l for l in out.splitlines() if not l.startswith("FBX version")]
    assert lines[0] == "5 shots, 6.0s; render with draco.render.video(path)", out
    assert lines[1] == "[('bridge', 'span', 24), ('home', 'house', 0), ('mia', 'character', 8), ('truck', 'vehicle', 16)]", out
    assert lines[2] == "[1, 21, 31, 41, 51]", out  # one cut per shot; names reused across shots, built once
    assert lines[3] == "shot 1 has no subject", out


def test_furnished_building_keeps_furniture_in_its_room():
    out = run("""
draco.scene.clear()
rooms = {"living": (0, 0, 3, 2), "Kitchen": (3, 0, 2, 2), "master bedroom": (0, 2, 3, 2), "hall": (3, 2, 2, 2)}
col = draco.make.building(rooms, furnish=True)
bpy.context.view_layer.update()
inside = []
for rn, (x, y, w, d) in rooms.items():
    for o in col.objects:
        if f"_{rn}_" in o.name:
            lo = [o.matrix_world @ v.co for v in o.data.vertices]
            inside.append(all(x * 2 + 0.1 < p.x < (x + w) * 2 - 0.1 and y * 2 + 0.1 < p.y < (y + d) * 2 - 0.1 for p in lo))
print(len(inside), all(inside), col['draco_doors'])
try:
    draco.make.furniture("piano")
except ValueError as e:
    print(e)
""")
    lines = out.splitlines()
    assert lines[0] == "9 True 5", out  # sofa+table, table+4 chairs, bed+nightstand, nothing in the hall; 4 shared + front door
    assert lines[1].startswith("furniture kinds: bed, nightstand"), out


def test_material_library_round_trip(tmp_path):
    lib = str(tmp_path / "lib")
    out = run(f"""
m = draco.mat.pbr("M_Lib Steel", (0.4, 0.42, 0.45, 1), metallic=1.0, roughness=0.3)
print(draco.mat.save_to_library(m, folder={lib!r}), m.asset_data is None)
bpy.data.materials.remove(m)  # as in a new project
m = draco.mat.from_library("M_Lib Steel", folder={lib!r})
b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
print(m.name, m.asset_data is not None, b.inputs["Metallic"].default_value, m is draco.mat.from_library("M_Lib Steel", folder={lib!r}))
print(draco.mat.from_library(folder={lib!r}))
try:
    draco.mat.from_library("M_Nope", folder={lib!r})
except FileNotFoundError as e:
    print(str(e).split(";")[0].startswith("no material 'M_Nope'"))
""")
    lines = out.splitlines()
    assert lines[0] == f"1 material(s) -> {lib} True", out  # the open file's material is not left marked as an asset
    assert lines[1] == "M_Lib Steel True 1.0 True", out
    assert lines[2] == "['M_Lib_Steel']", out
    assert lines[3] == "True", out


def test_safety_mode_refuses_writes_outside_the_folders(tmp_path):
    outside = Path.home() / ".draco-safety-test-never-written"
    tries = {
        "open": f"open({str(outside / 'a.txt')!r}, 'w')",
        "save": f"bpy.ops.wm.save_as_mainfile(filepath={str(outside / 'a.blend')!r}, copy=True)",
        "render": f"draco.render.glow.__globals__['_save'](__import__('numpy').zeros((2, 2, 4)), {str(outside / 'a.png')!r})",
        "library": f"draco.mat.save_to_library(draco.mat.pbr('M_Safe'), folder={str(outside)!r})",
        "delete": f"import os; os.remove({str(outside / 'x')!r})",
        "process": "import subprocess; subprocess.run(['true'])",
    }
    errors = {}
    with addon.draco._runtime.safe([str(Path.home() / "Projects" / "game")]):
        for k, code in tries.items():
            r = S.execute_code(code)
            errors[k] = r.get("error", "")
        ok = S.execute_code(f"open({str(tmp_path / 'ok.txt')!r}, 'w').write('x'); print(open({__file__!r}).read(5))")
        addon.draco._runtime.check_write(str(Path.home() / "Projects" / "game" / "level.fbx"))  # listed: allowed
    assert not outside.exists()
    for k, e in errors.items():
        assert "PermissionError: safety mode:" in e, (k, e)
    assert "refused; allowed folders:" in errors["open"] and "Projects" in errors["open"], errors["open"]
    assert "bpy.ops.wm.save_as_mainfile" in errors["save"] and "subprocess.Popen" in errors["process"], errors
    assert ok.get("ok") and (tmp_path / "ok.txt").read_text() == "x", ok  # temp writes and reads anywhere still work
    assert addon.draco._runtime.SAFE is None
    assert run(f"open({str(tmp_path / 'after.txt')!r}, 'w').write('y')") == ""  # off again after the block


def test_crowd_of_500_shares_8_animated_sources():
    out = run("""
draco.scene.clear()
ch = draco.make.character(seed=1)
draco.rig.humanoid(ch); rig = bpy.data.objects["SK_Character_1"]
try:
    draco.scene.crowd(rig, 10)
except ValueError as e:
    print(e)
draco.rig.walk(rig)
agents = draco.scene.crowd(rig, 500, area=(40, 40), variants=8)
sc = bpy.context.scene; sc.frame_set(10); dg = bpy.context.evaluated_depsgraph_get()
srcs = {a.instance_collection for a in agents}
def hand(c):
    r = next(o for o in c.objects if o.type == "ARMATURE").evaluated_get(dg)
    return tuple(round(v, 3) for v in r.matrix_world @ r.pose.bones["mixamorig:RightHand"].head)
print(len(agents), len(srcs), len({hand(c) for c in srcs}), sum(i.is_instance for i in dg.object_instances))
print(rig.hide_get(), ch.hide_render, all(bpy.context.view_layer.layer_collection.children[c.name].exclude for c in srcs))
""")
    lines = [l for l in out.splitlines() if not l.startswith("FBX version")]
    assert lines[0].startswith("SK_Character_1 has no action"), out
    assert lines[1] == "500 8 8 1000", out  # 8 sources at 8 points in the walk; 500 rigs + 500 meshes drawn as instances
    assert lines[2] == "True True True", out


def test_toon_cel_and_outline_hull(tmp_path):
    out = run(f"""
draco.scene.clear()
ch = draco.make.character(seed=2)
draco.rig.humanoid(ch)
crate = draco.make.crate(seed=1); crate.scale = (2, 2, 2)
draco.mat.toon([ch, crate], outline=0.02)
hulls = draco.mat.toon([ch, crate], outline=0.02)  # again: replaces the hulls, doesn't stack
bpy.context.view_layer.update()
h = bpy.data.objects["SM_Crate_1_Outline"]
gap = max((h.matrix_world @ v.co).x for v in h.data.vertices) - max((crate.matrix_world @ v.co).x for v in crate.data.vertices)
print(sorted(o.name for o in bpy.data.objects if o.name.endswith("_Outline")), round(gap, 3), h.parent.name, h.visible_shadow)
print([m.type for m in bpy.data.objects["SM_Character_2_Outline"].modifiers], bpy.data.objects["SM_Character_2_Outline"].parent.type)
m = ch.material_slots[0].material
print(sorted((n.target, n.is_active_output, n.inputs[0].links[0].from_node.type) for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL"))
ink = bpy.data.materials["M_Outline"]
print(sorted((n.is_active_output, n.inputs[0].links[0].from_node.type) for n in ink.node_tree.nodes if n.type == "OUTPUT_MATERIAL"))
draco.export.unity_fbx({str(tmp_path / 'toon.fbx')!r}, objects=[bpy.data.objects["SK_Character_2"], ch, crate] + hulls)
""")
    lines = [l for l in out.splitlines() if not l.startswith("FBX version")]
    assert lines[0] == "['SM_Character_2_Outline', 'SM_Crate_1_Outline'] 0.02 SM_Crate_1 False", out  # world thickness
    assert lines[1] == "['ARMATURE'] ARMATURE", out  # deforms with the rig
    assert lines[2] == "[('CYCLES', True, 'BSDF_PRINCIPLED'), ('EEVEE', False, 'EMISSION')]", out  # exporters see Principled; EEVEE picks its own output
    assert lines[3] == "[(False, 'BSDF_PRINCIPLED'), (True, 'MIX_SHADER')]", out
    assert (tmp_path / "toon.fbx").stat().st_size > 10000



BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")


@pytest.mark.skipif(not os.path.exists(BLENDER), reason="Mantaflow doesn't run in the bpy wheel; set BLENDER=<binary>")
def test_fire_flipbook_from_a_mantaflow_sim(tmp_path):
    import subprocess

    p = tmp_path / "T_FX_Fire_2x2.png"
    code = f"""
import sys; sys.path.insert(0, {str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon")!r})
import bpy, numpy as np
import draco_blender.draco as draco
before = sorted(o.name for o in bpy.data.objects), bpy.context.scene.frame_end
print(draco.render.flipbook({str(p)!r}, kind="fire", frames=4, columns=2, size=32, length=12, resolution=16))
img = bpy.data.images.load({str(p)!r}); w, h = img.size
px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(h, w, 4)
cells = [px[y:y + 32, x:x + 32] for y in (0, 32) for x in (0, 32)]
print(w, h, all(c[..., 3].max() > 0.3 for c in cells), all(c[..., 0][c[..., 3] > 0.3].mean() > c[..., 2][c[..., 3] > 0.3].mean() for c in cells))
print((sorted(o.name for o in bpy.data.objects), bpy.context.scene.frame_end) == before, [m.name for m in bpy.data.materials if "DracoFX" in m.name])
try:
    draco.render.flipbook(kind="water")
except ValueError as e:
    print(e)
"""
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-expr", code], capture_output=True, text=True,
                       timeout=300)
    lines = [l for l in r.stdout.splitlines() if l.startswith(("fire flipbook", "64 ", "True", "False", "kind is"))]
    assert len(lines) == 4, r.stdout[-2000:] + r.stderr[-2000:]
    assert lines[0].startswith("fire flipbook 4 frames 2x2 of 32px"), lines
    assert lines[1] == "64 64 True True", lines  # every cell has flame, and it's warm (red over blue)
    assert lines[2] == "True []", lines  # emitter, domain, material and frame range all cleaned up
    assert lines[3] == "kind is one of fire, smoke, explosion", lines


def test_flag_loops_and_exports_as_generic_rig(tmp_path):
    (tmp_path / "Assets").mkdir()
    out = run(f"""
import json
draco.scene.clear()
r = draco.make.flag(frames=24)
sc = bpy.context.scene
def tip(f):
    sc.frame_set(f); e = bpy.data.objects["SM_Flag"].evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh()
    p = tuple(round(c, 4) for c in max(m.vertices, key=lambda v: (v.co.x, v.co.z)).co); e.to_mesh_clear(); return p
print(sc.frame_start, sc.frame_end, tip(1) == tip(25), tip(1) != tip(7), max(abs(tip(f)[1]) for f in range(1, 25)) > 0.1)
print(draco.export.to_unity({str(tmp_path)!r}, [r]).splitlines()[1])
print(json.load(open({str(tmp_path / 'Assets' / 'Draco' / 'Models' / 'Flag_Rig.fbx.draco.json')!r})))
""")
    lines = [l for l in out.splitlines() if not l.startswith("FBX version")]
    assert lines[0] == "1 25 True True True", out  # last frame = first: seamless; it moves in between
    assert lines[1] == "Flag_Rig.fbx (Generic, clip Flag_Rig_Wave)", out  # not forced to a Humanoid SK_
    assert lines[2] == "{'loop': True, 'events': []}", out


def test_unity_layout_round_trip(tmp_path):
    (tmp_path / "Assets").mkdir()
    out = run(f"""
import json, math
draco.scene.clear()
crate = draco.make.crate(seed=1); crate.location = (2, 1, 0); crate.rotation_euler = (0.3, -0.2, 0.9); crate.scale = (1.5, 1, 0.8)
b = crate.copy(); bpy.context.scene.collection.objects.link(b); b.name = "CrateB"; b.location = (5, -2, 0.5)
draco.export.to_unity({str(tmp_path)!r})
print(draco.export.unity_layout({str(tmp_path)!r}).split(" ->")[0])
bpy.context.view_layer.update()
before = {{o.name: o.matrix_world.copy() for o in (crate, b)}}
path = {str(tmp_path / 'Assets' / 'Draco' / 'layout.json')!r}
data = json.load(open(path))
print([(i["name"], i["prefab"]) for i in data["objects"]])
for i in data["objects"]:
    if i["name"] == "CrateB":
        i["position"]["x"] += 3  # moved in Unity: +x there is -x here
        data["objects"].append(dict(i, name="CrateD"))  # a new instance placed in Unity
data["objects"].append({{"name": "Spawn", "prefab": "Spawn", "position": {{"x": 0, "y": 1, "z": 0}}, "rotation": {{"x": 0, "y": 0, "z": 0, "w": 1}}, "scale": {{"x": 1, "y": 1, "z": 1}}}})
json.dump(data, open(path, "w"))
print(draco.scene.from_unity({str(tmp_path)!r}).split(" from")[0])
bpy.context.view_layer.update()
d = bpy.data.objects["CrateD"]
print(all(abs(a - c) < 1e-5 for r1, r2 in zip(crate.matrix_world, before["SM_Crate_1"]) for a, c in zip(r1, r2)),
      tuple(round(v, 4) for v in b.location - before["CrateB"].translation), d.data == crate.data, tuple(bpy.data.objects["Spawn"].location))
""")
    lines = [l for l in out.splitlines() if not l.startswith("FBX version")]
    assert lines[0] == "2 objects", out
    assert lines[1] == "[('SM_Crate_1', 'SM_Crate_1'), ('CrateB', 'SM_Crate_1')]", out  # the copy places the crate prefab
    assert lines[2] == "2 moved, 1 added as linked copies, 1 added as empties (no prefab here)", out
    assert lines[3] == "True (-3.0, 0.0, 0.0) True (0.0, 0.0, 1.0)", out  # untouched = identical; Unity +x = Blender -x


def test_panelled_crate_keeps_flat_shading(tmp_path):
    fbx = tmp_path / "SM_Panel.fbx"
    out = run(f"""
def worst(o):
    # largest angle error between a big flat face and its corner normals, as the renderer / FBX sees it
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh()
    d = min((m.corner_normals[i].vector.dot(p.normal) for p in m.polygons if p.area > 0.02 for i in p.loop_indices),
            default=1); e.to_mesh_clear(); return round(d, 4)
draco.scene.clear()
bpy.ops.mesh.primitive_cube_add(size=1); c = bpy.context.object; c.name = "SM_Panel"
bpy.ops.mesh.primitive_cylinder_add(radius=0.15, depth=0.4, location=(0, 0, 0.5)); hole = bpy.context.object
print(draco.mesh.panels(c, min_area=0.5))
draco.mesh.cut(c, hole)
c.data.shade_smooth(); print("plain", worst(c) < 0.99)
print(draco.mesh.hard_surface(c))
print("clean", worst(c), [m.type for m in c.modifiers])
draco.export.unity_fbx({str(fbx)!r}, [c])
draco.scene.clear(); bpy.ops.import_scene.fbx(filepath={str(fbx)!r})
print("fbx", worst(bpy.data.objects["SM_Panel"]))
""")
    lines = [ln for ln in out.splitlines() if not ln.startswith("FBX version")]
    assert lines[0] == "SM_Panel: panel lines on 6 faces"
    assert lines[1] == "plain True"
    assert lines[3] == "clean 1.0 ['BOOLEAN', 'BEVEL', 'WEIGHTED_NORMAL']"
    assert lines[4] == "fbx 1.0", out


def test_kit_on_one_trim_sheet_with_decal(tmp_path):
    out = run(f"""
import numpy as np
from mathutils import Vector
draco.scene.clear()
kit = draco.make.kit()
strips = draco.mat.trim_sheet(kit.values(), folder={str(tmp_path)!r})
print(sorted(strips), {{tuple(m.name for m in o.data.materials) for o in kit.values()}})
bad = 0
for o in kit.values():
    uv = o.data.uv_layers[0]
    lo, hi = strips["M_Kit_Floor" if o.name.endswith("Floor") else "M_Kit_Wall"]
    bad += sum(not (lo <= uv.data[i].uv.y <= hi) for i in range(len(o.data.loops)))
print("outside", bad)
img = bpy.data.images.new("sign", 64, 32, alpha=True); img.pixels.foreach_set(np.ones(64 * 32 * 4, np.float32))
img.filepath_raw = {str(tmp_path / 'sign.png')!r}; img.file_format = "PNG"; img.save()
w = kit["Wall"]
d = draco.mat.decal(w, img.filepath_raw, w.matrix_world @ Vector((1.0, -1.0, 1.5)), size=0.5)
bpy.context.view_layer.update()
print(d.parent.name, tuple(round(c, 3) for c in d.matrix_world.translation - w.matrix_world.translation),
      tuple(round(c, 3) for c in d.matrix_world.to_3x3().col[2]), round(d.dimensions.x, 3), round(d.dimensions.y, 3))
""")
    lines = out.splitlines()
    assert lines[0] == "['M_Kit_Floor', 'M_Kit_Wall'] {('M_Trim',)}"
    assert lines[1] == "outside 0"
    assert lines[2] == "SM_Kit_Wall (1.0, -0.102, 1.5) (0.0, -1.0, 0.0) 0.5 0.25", out
    assert (tmp_path / "T_Trim.png").exists()


def test_project_photo_through_camera_and_bake(tmp_path):
    out = run(f"""
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
draco.scene.clear()
# the "photo": red rises left to right, green bottom to top
W, H = 160, 120
y, x = np.mgrid[0:H, 0:W]
px = np.stack([x / (W - 1), y / (H - 1), np.full_like(x, 0.2, dtype=float), np.ones_like(x, dtype=float)], -1)
img = bpy.data.images.new("photo", W, H); img.pixels.foreach_set(px.astype(np.float32).ravel())
img.filepath_raw = {str(tmp_path / 'photo.png')!r}; img.file_format = "PNG"; img.save()
bpy.ops.mesh.primitive_cube_add(size=2); c = bpy.context.object; c.name = "SM_Block"
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.subdivide(number_cuts=3); bpy.ops.object.mode_set(mode="OBJECT")
draco.mat.assign(c, draco.mat.pbr("M_Grey", (0.5, 0.5, 0.5, 1)))
bpy.ops.object.camera_add(location=(4, -5, 3)); cam = bpy.context.object
cam.rotation_euler = (c.location - cam.location).to_track_quat("-Z", "Y").to_euler()
sc = bpy.context.scene; sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = W, H
bpy.context.view_layer.update()
before = {{p.index: world_to_camera_view(sc, cam, c.matrix_world @ p.center) for p in c.data.polygons}}
print(draco.mat.project(c, img.filepath_raw, folder={str(tmp_path)!r}, size=256).split(";")[0])
baked = c.data.materials[0].node_tree.nodes["Image Texture"].image
B = np.array(baked.pixels[:]).reshape(256, 256, 4)
def at(a, u, v):
    return a[min(int(v * a.shape[0]), a.shape[0] - 1), min(int(u * a.shape[1]), a.shape[1] - 1), :3]
uv = c.data.uv_layers[0]
seen_err, back = [], []
for p in c.data.polygons:
    u = sum(uv.data[i].uv.x for i in p.loop_indices) / p.loop_total; v = sum(uv.data[i].uv.y for i in p.loop_indices) / p.loop_total
    got = at(B, u, v)
    facing = p.normal.dot((cam.location - p.center).normalized()) > 0.05
    if facing:
        seen_err.append(np.abs(got[:2] - at(px, before[p.index].x, before[p.index].y)[:2]).max())
    elif p.normal.dot((cam.location - p.center).normalized()) < -0.5:
        back.append(np.abs(got - 0.735).max())  # 0.5 linear, stored as sRGB
print(len(c.data.materials), round(float(np.percentile(seen_err, 90)), 2) < 0.08, round(float(max(back)), 2) < 0.05, len(seen_err))
""")
    lines = [ln for ln in out.splitlines() if not ln.startswith("FBX version")]
    assert lines[0] == "48/96 faces in view", out
    assert lines[1] == "1 True True 48", out


def test_lighting_ao_curvature_bake_prelit(tmp_path):
    out = run(f"""
import numpy as np
draco.scene.clear()
bpy.ops.mesh.primitive_grid_add(x_subdivisions=12, y_subdivisions=12, size=6); g = bpy.context.object; g.name = "SM_Ground"
draco.mat.assign(g, draco.mat.pbr("M_Ground", (0.6, 0.6, 0.55, 1)))
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5)); b = bpy.context.object; b.name = "SM_Box"
draco.mat.assign(b, draco.mat.pbr("M_Box", (0.8, 0.3, 0.2, 1)))
bpy.ops.object.light_add(type="SUN", rotation=(0.6, 0.4, 0)); bpy.context.object.data.energy = 3
print(draco.mat.atlas([g, b], name="Yard", size=256, maps=("lighting", "ao", "curvature"), folder={str(tmp_path)!r}).split(" in ")[0])
m = g.data.materials[0]
outs = [n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL"]
print(m.name, [(o.is_active_output, o.inputs[0].links[0].from_node.type) for o in outs])
img = next(n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
px = np.array(img.pixels[:]).reshape(256, 256, 4)[..., :3].mean(-1)
uv = g.data.uv_layers[0].data
lum = []
for p in g.data.polygons:
    u = sum(uv[i].uv.x for i in p.loop_indices) / 4; v = sum(uv[i].uv.y for i in p.loop_indices) / 4
    lum.append(px[int(v * 256), int(u * 256)])
print("shadow", round(min(lum) / max(lum), 2) < 0.4, round(float(np.median(lum)), 1) > 0.5)
print(sorted(bpy.data.images[f"T_Yard_{{k}}"].colorspace_settings.name for k in ("Lighting", "AO", "Curvature")))
""")
    lines = out.splitlines()
    assert lines[0] == "M_Yard: 2 meshes, 1 material, 256px (T_Yard_Lighting.png, T_Yard_AO.png, T_Yard_Curvature.png)", out
    assert lines[1] == "M_Yard_Prelit [(False, 'BSDF_PRINCIPLED'), (True, 'EMISSION')]", out
    assert lines[2] == "shadow True True", out
    assert lines[3] == "['Non-Color', 'Non-Color', 'sRGB']", out


def test_hair_cards_export_with_alpha(tmp_path):
    out = run(f"""
import json, struct, numpy as np
draco.scene.clear()
bpy.ops.mesh.primitive_plane_add(size=2); g = bpy.context.object; g.name = "SM_Lawn"
grass = draco.make.hair_cards(g, count=50, segments=3, name="Grass", folder={str(tmp_path)!r})
img = next(n.image for n in grass.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
a = np.array(img.pixels[:])[3::4]
z = [v.co.z for v in grass.data.vertices]
print(grass.name, grass.parent.name, len(grass.data.polygons), grass.data.materials[0].name, (a < 0.1).mean() > 0.3, (a > 0.5).mean() > 0.1, min(z) > -0.01, max(z) > 0.15)
# one card per strand of a Curves hair object
hc = bpy.data.hair_curves.new("Strands"); hc.add_curves([4] * 5)
for i, p in enumerate(hc.points):
    p.position = (i // 4 * 0.1, 0, i % 4 * 0.05)
ho = bpy.data.objects.new("Strands", hc); bpy.context.scene.collection.objects.link(ho)
cards = draco.make.hair_cards(ho, folder={str(tmp_path)!r})
print(cards.name, len(cards.data.polygons), cards.data.materials[0].name)
draco.export.glb({str(tmp_path / 'cards.glb')!r}, [grass])
b = open({str(tmp_path / 'cards.glb')!r}, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n])
print([(m["name"], m.get("alphaMode"), m.get("doubleSided", False)) for m in j["materials"]])
""")
    lines = out.splitlines()
    assert lines[0] == "SM_Grass SM_Lawn 300 M_Grass_Cards True True True True", out
    assert lines[1] == "SM_Strands_Cards 30 M_Strands_Cards", out
    assert lines[2] == "[('M_Grass_Cards', 'MASK', False)]", out
    assert (tmp_path / "T_Grass.png").exists()


def test_plugin_helpers_load_in_blender(monkeypatch):
    monkeypatch.setenv("DRACO_BLENDER_PLUGINS", str(Path(__file__).parents[1] / "plugins"))
    out = run("""
draco.scene.clear()
print(draco.load_plugins())
o = draco.stairs.straight(steps=10)
print(o.name, round(o.dimensions.z, 2), round(o.dimensions.y, 2), o.data.materials[0].name)
""")
    assert out.splitlines()[:2] == ["['stairs']", "SM_Stairs 1.8 2.8 M_Stairs"], out


def test_geometry_nodes_building_and_scatter():
    out = run("""
import collections
draco.scene.clear()
b = draco.nodes.building(width=10, depth=6, floors=4)
e = b.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh()
print(collections.Counter(m.materials[p.material_index].name for p in m.polygons)["M_Building_Glass"], tuple(round(v, 1) for v in e.dimensions))
e.to_mesh_clear()
draco.nodes.set_input(b.modifiers[0], "Floors", 6)
print(round(b.evaluated_get(bpy.context.evaluated_depsgraph_get()).dimensions.z, 1))
bpy.ops.mesh.primitive_plane_add(size=20); g = bpy.context.object
col = bpy.data.collections.new("Nature"); bpy.context.scene.collection.children.link(col)
for o in (draco.make.tree(seed=1), draco.make.rock(seed=2)):
    for c in o.users_collection: c.objects.unlink(o)
    col.objects.link(o)
bpy.context.view_layer.layer_collection.children["Nature"].exclude = True
draco.nodes.scatter(g, col, density=0.3, seed=3, scale=(0.8, 1.2))
dg = bpy.context.evaluated_depsgraph_get()
inst = [(i.object.name, i.matrix_world.to_scale().x) for i in dg.object_instances if i.is_instance and i.parent and i.parent.name == g.name]
print(90 < len(inst) < 150, sorted({n for n, s in inst}), 0.8 <= min(s for n, s in inst) and max(s for n, s in inst) <= 1.2)
draco.mesh.bake_modifiers(g)
print(len(g.data.polygons) > 1000, len(g.modifiers))
""")
    lines = out.splitlines()
    assert lines[0] == "48 (10.0, 6.0, 12.0)", out
    assert lines[1] == "18.0", out
    assert lines[2] == "True ['SM_Rock_2', 'SM_Tree_1'] True", out
    assert lines[3] == "True 0", out
