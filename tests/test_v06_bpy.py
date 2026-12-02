"""v0.6 in real Blender: reference images."""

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


def _png(path, w, h):
    img = bpy.data.images.new("tmp_ref", w, h)
    img.filepath_raw, img.file_format = str(path), "PNG"
    img.save()
    bpy.data.images.remove(img)
    return str(path)


def test_ref_load_front_and_side(tmp_path):
    run("draco.scene.clear()")
    front, side = _png(tmp_path / "front.png", 400, 800), _png(tmp_path / "side.png", 300, 600)
    out = run(f"""
from mathutils import Vector
for path, view in (({front!r}, 'front'), ({side!r}, 'side')):
    o = draco.ref.load(path, view=view, height=1.8)
    bpy.context.view_layer.update()
    # image corners in local space: offset (-0.5, 0) * size, spanning size * aspect
    s = o.empty_display_size; w, h = o.data.size; sx, sy = s * w / max(w, h), s * h / max(w, h)
    corners = [o.matrix_world @ Vector((x * sx, y * sy, 0)) for x in (-0.5, 0.5) for y in (0, 1)]
    normal = (o.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    print(view, round(min(c.z for c in corners), 3), round(max(c.z for c in corners), 3),
          [round(v) for v in normal], o.users_collection[0].name, o.hide_select, o.hide_render)
draco.ref.load({front!r}, view='front')  # same file again reuses the image
print(len([i for i in bpy.data.images if i.filepath.endswith('front.png')]))
cube = bpy.data.objects.new('Box', bpy.data.meshes.new('Box')); bpy.context.scene.collection.objects.link(cube)
bpy.ops.object.select_all(action='DESELECT')
print(sorted(draco.export._resolve(None), key=lambda o: o.name) == [cube])
""")
    lines = out.splitlines()
    assert lines[0] == "front 0.0 1.8 [0, -1, 0] References True True", lines[0]
    assert lines[1] == "side 0.0 1.8 [1, 0, 0] References True True", lines[1]
    assert lines[2] == "1" and lines[3] == "True", out


def test_ref_corners_fresh_in_same_script(tmp_path):
    run("draco.scene.clear()")
    p = _png(tmp_path / "f.png", 100, 200)
    out = run(f"""
draco.ref.load({p!r}, view='front', height=1.8)
print([tuple(round(v, 3) + 0 for v in c) for c in draco.ref._corners(draco.ref._find('front'))])
print(draco.ref._find('side'))
""")
    assert out.splitlines()[0] == "[(-0.45, 0.0, 0.0), (0.45, 0.0, 0.0), (0.45, 0.0, 1.8), (-0.45, 0.0, 1.8)]", out
    assert out.splitlines()[1] == "None", out


def test_compare_without_reference_or_viewport(tmp_path):
    run("draco.scene.clear()")
    assert "compare failed: no side reference" in run("print(draco.snap.compare('side'))")
    p = _png(tmp_path / "f.png", 100, 200)
    assert run(f"draco.ref.load({p!r}); print(draco.snap.compare())").startswith("compare failed:")


def test_ref_load_errors(tmp_path):
    r = S.execute_code(f"draco.ref.load({str(tmp_path / 'nope.png')!r})")
    assert not r.get("ok") and "not found" in str(r)
    p = _png(tmp_path / "a.png", 10, 10)
    r = S.execute_code(f"draco.ref.load({p!r}, view='diagonal')")
    assert not r.get("ok") and "view must be one of" in str(r)


def test_ref_load_camera(tmp_path):
    run("draco.scene.clear()")
    p = _png(tmp_path / "shot.png", 160, 90)
    out = run(f"""
cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam')); bpy.context.scene.collection.objects.link(cam)
bpy.context.scene.camera = cam
print(draco.ref.load({p!r}, view='camera')); draco.ref.load({p!r}, view='camera')
print(len(cam.data.background_images), cam.data.show_background_images)
""")
    assert "behind camera Cam" in out and "\n1 True\n" in out, out


BOX = """
import bmesh
def box(name, size, at=(0, 0, 0)):
    me = bpy.data.meshes.new(name); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bmesh.ops.translate(bm, vec=(at[0], at[1], at[2] + size[2] / 2), verts=bm.verts); bm.to_mesh(me); bm.free(); return o
def silhouette_ref(path, view, target, height):
    # a transparent reference whose foreground is exactly the target's outline
    r = draco.ref.load(path, view=view, height=height); draco.ref._find(view)
    gw, gh = r.data.size
    m = draco.ref._raster(*draco.ref._mesh_data([target]), draco.ref._plane(r), gw, gh)
    import numpy as np
    px = np.zeros((gh, gw, 4), np.float32); px[m] = (0.2, 0.3, 0.8, 1); r.data.pixels.foreach_set(px.ravel())
    draco.ref._MASKS.clear(); return r
"""


def test_ref_score_rises_as_model_gets_closer(tmp_path):
    run("draco.scene.clear()")
    front, side = _png(tmp_path / "front.png", 200, 200), _png(tmp_path / "side.png", 200, 200)
    out = run(BOX + f"""
t = box('Target', (1.0, 2.0, 1.2))
silhouette_ref({front!r}, 'front', t, 2.0); silhouette_ref({side!r}, 'side', t, 2.0)
print(draco.ref.score()); print(draco.ref.score('front'))
t.scale = (1.4, 1, 0.8); print(draco.ref.score('front'))
t.scale = (1.2, 1, 0.9); print(draco.ref.score('front'))
bpy.data.objects.remove(t); print(draco.ref.score('front'))
""")
    lines = out.splitlines()
    assert lines[0] == "outline match 100% (front)" and lines[1] == "outline match 100% (side)", out
    assert lines[2] == lines[0], out  # stable
    bad, closer = (int(lines[i].split()[2][:-1]) for i in (3, 4))
    assert bad < closer < 100, out
    assert "% too wide" in lines[3] and "% too short" in lines[3], out
    assert lines[5] == "outline match 0% (front)", out


def test_ref_score_plain_background(tmp_path):
    run("draco.scene.clear()")
    img = bpy.data.images.new("plain", 100, 200)  # white photo with a dark 50x160 block, no alpha
    import numpy as np
    px = np.ones((200, 100, 4), np.float32); px[0:160, 25:75, :3] = 0.1
    img.pixels.foreach_set(px.ravel()); img.filepath_raw, img.file_format = str(tmp_path / "plain.png"), "PNG"
    img.save(); bpy.data.images.remove(img)
    out = run(BOX + f"""
draco.ref.load({str(tmp_path / 'plain.png')!r}, view='front', height=2.0)
box('Door', (0.5, 0.2, 1.6)); print(draco.ref.score())
""")
    assert out.splitlines()[0] == "outline match 100% (front)", out


def test_ref_fit_wrong_car_blockout(tmp_path):
    run("draco.scene.clear()")
    paths = {v: _png(tmp_path / f"{v}.png", w, h) for v, w, h in (("front", 256, 256), ("side", 512, 256), ("top", 512, 512))}
    out = run(BOX + f"""
import time
t = draco.make.vehicle(seed=1, name='Target')
silhouette_ref({paths['front']!r}, 'front', t, 3.0); silhouette_ref({paths['side']!r}, 'side', t, 3.0)
silhouette_ref({paths['top']!r}, 'top', t, 6.0)
car = draco.make.vehicle(seed=1, name='Car'); bpy.data.objects.remove(t)
for v in car.data.vertices:  # deliberately wrong: too long, too narrow, cabin far too tall
    v.co.x *= 0.75; v.co.y *= 1.3; v.co.z += 0.4 * max(0.0, v.co.z - 0.9)
counts = (len(car.data.vertices), len(car.data.polygons))
t0 = time.perf_counter(); print(draco.ref.fit()); took = time.perf_counter() - t0
print('took', round(took, 1), counts == (len(car.data.vertices), len(car.data.polygons)))
draco.ref._MASKS.clear()
print(min(int(l.split()[2][:-1]) for l in draco.ref.score().splitlines()))
print(sorted(o.name for o in draco.export._resolve(None)))
""", timeout=60)
    lines = out.splitlines()
    print(out)
    assert lines[0].startswith("fit 1 object(s): outline match"), out
    took, same = lines[4].split()[1:]
    assert float(took) < 5 and same == "True", out
    assert int(lines[5]) >= 90, out  # worst view, scored at full res on Blender's own lattice result
    assert lines[6] == "['Car']", out


def test_shape_keys_slider_damage_drive_and_fbx(tmp_path):
    run("draco.scene.clear()")
    fbx = str(tmp_path / "crate.fbx")
    out = run(f"""
import numpy as np
o = draco.make.crate(seed=2, name='Crate')
draco.shape.slider(o, 'Heavy', scale=(1.3, 1.3, 1.0)); draco.shape.damage(o, 'Damaged', seed=1)
rest = np.array([v.co[:] for v in o.data.vertices]); kb = o.data.shape_keys.key_blocks
heavy = np.array([v.co[:] for v in kb['Heavy'].data]); dmg = np.array([v.co[:] for v in kb['Damaged'].data])
print(round(float(np.ptp(heavy[:, 0]) / np.ptp(rest[:, 0])), 2), round(float(heavy[:, 2].min() - rest[:, 2].min()), 4),
      int((np.linalg.norm(dmg - rest, axis=1) > 1e-4).sum()) > 0, len(o.data.vertices) == len(dmg))
draco.shape.drive(o, 'Damaged', o, 'damage'); o['damage'] = 0.7; bpy.context.view_layer.update()
bpy.context.scene.frame_set(bpy.context.scene.frame_current)
print(round(kb['Damaged'].value, 2), draco.shape.summary(o))
draco.export.unity_fbx({fbx!r}, [o])
draco.scene.clear(); bpy.ops.import_scene.fbx(filepath={fbx!r})
m = next(x for x in bpy.context.scene.objects if x.type == 'MESH')
print(sorted(k.name for k in m.data.shape_keys.key_blocks))
""")
    lines = out.splitlines()
    assert lines[0] == "1.3 0.0 True True", out  # wider, still on the ground; dents moved vertices
    assert lines[1].startswith("0.7 Crate: Heavy=0.00, Damaged=0.70"), out
    assert "['Basis', 'Damaged', 'Heavy']" in lines, out  # names survive FBX


def test_ref_fit_front_and_side_sketches(tmp_path):
    """Line drawings (outline only, 1px pen, white paper) work as references: fit improves both views."""
    run("draco.scene.clear()")
    paths = {v: _png(tmp_path / f"{v}.png", w, 512) for v, w in (("front", 512), ("side", 1024))}
    out = run(BOX + f"""
import numpy as np
def sketch_ref(path, view, target, height):
    r = silhouette_ref(path, view, target, height)
    w, h = r.data.size
    px = np.empty(w * h * 4, np.float32); r.data.pixels.foreach_get(px)
    m = px.reshape(h, w, 4)[..., 3] > 0.5
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    px = np.ones((h, w, 4), np.float32); px[edge, :3] = 0.1; r.data.pixels.foreach_set(px.ravel())
    draco.ref._MASKS.clear()
t = draco.make.vehicle(seed=2, name='Target')
sketch_ref({paths['front']!r}, 'front', t, 3.0); sketch_ref({paths['side']!r}, 'side', t, 3.0)
print('ink', round(float(draco.ref._ref_mask(draco.ref._find('front'), 64).mean()), 2))
car = draco.make.vehicle(seed=2, name='Car'); bpy.data.objects.remove(t)
for v in car.data.vertices:
    v.co.x *= 0.7; v.co.y *= 1.35; v.co.z *= 1.3
print(draco.ref.score())
draco.ref.fit()
print(draco.ref.score())
""", timeout=60)
    print(out)
    lines = out.splitlines()
    assert float(lines[0].split()[1]) > 0.2, out  # the enclosed shape, not just the 1px outline
    def pct(rows):
        return {r.split("(")[1].split(")")[0]: int(r.split()[2][:-1]) for r in rows}
    before, after = pct(lines[1:3]), pct(lines[3:5])
    assert after["front"] > before["front"] and after["side"] > before["side"], out
    assert min(after.values()) >= 85, out
