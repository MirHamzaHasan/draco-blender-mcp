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
