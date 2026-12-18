"""v1.1 in real Blender: generated meshes (inner shells, edges shared by 3+ faces) and the AssetFurnace preset."""

import json
import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

S = addon.DracoMCPServer()


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


def test_repair_removes_inner_shells_only_when_asked():
    # Pixal3D's models are hollow: an outer skin plus an inner wall facing inwards. The wall is half the faces,
    # stops the decimator early and spoils the bake. A piece inside the outer piece's bounding box but outside
    # its surface (the corner ball) and a piece beside it must stay.
    out = run("""
import bmesh
def shell():
    me = bpy.data.meshes.new('Gen'); bm = bmesh.new()
    def ball(r, at, flip=False):
        made = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r)['verts']
        bmesh.ops.translate(bm, verts=made, vec=at)
        if flip:
            bmesh.ops.reverse_faces(bm, faces=list({f for v in made for f in v.link_faces}))
    ball(1.0, (0, 0, 0)); ball(0.9, (0, 0, 0), flip=True)       # skin + inner wall
    ball(0.05, (0.9, 0.9, 0.9)); ball(0.3, (3, 0, 0))            # corner ball, ball beside it
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new('Gen', me); bpy.context.scene.collection.objects.link(o); return o
draco.scene.clear()
a = shell(); n = len(a.data.polygons)
print(draco.mesh.repair(a, fill_holes=False))
print(len(a.data.polygons) == n)
b = shell()
print(draco.mesh.repair(b, fill_holes=False, inner_shells=True))
print(n - len(b.data.polygons))
""")
    lines = out.splitlines()
    assert "flipped" in lines[0] and "inner shell" not in lines[0], out  # default unchanged: the wall gets flipped
    assert lines[1] == "True", out
    assert "removed 1 inner shell (512 faces)" in lines[2] and "flipped" not in lines[2], out
    assert lines[3] == "512", out  # only the 32x16 inner wall went


def test_lod_gets_past_edges_shared_by_three_faces():
    # Three pages on one spine: every spine edge has 3 faces, which the decimator won't collapse, so a plain
    # decimate stops at twice the target. lod() splits those edges and tries again.
    out = run("""
import bmesh, math
def book(name, n=200, pages=3, w=0.03):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    spine = [bm.verts.new((0, i / n, 0)) for i in range(n + 1)]
    for k in range(pages):
        a = 2 * math.pi * k / pages
        row = [bm.verts.new((math.cos(a) * w, i / n, math.sin(a) * w)) for i in range(n + 1)]
        for i in range(n):
            bm.faces.new((spine[i], spine[i + 1], row[i + 1], row[i]))
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o
draco.scene.clear()
print(draco.mesh.decimate(book('Plain'), ratio=0.25))
for line in draco.mesh.lod(book('Book'), ratios=(1, 0.25)):
    print(line)
""")
    plain, lod0, lod1 = out.splitlines()[:3]
    assert int(plain) > 300 * 1.2, out  # the stall this guards against
    assert lod0 == "Book_LOD0: 1200 tris", out
    assert lod1.startswith("Book_LOD1: ") and "split 200 edges" in lod1, out
    assert int(lod1.split()[1]) <= 300 * 1.2, out


FAKE = '''
import json, sys
json.dump(sys.argv[1:], open(sys.argv[2] + ".argv.json", "w"))
open(sys.argv[2], "w").write("v 0 0 0\\nv 1 0 0\\nv 0 1 0\\nv 0 0 1\\nf 1 2 3\\nf 1 2 4\\nf 1 3 4\\nf 2 3 4\\n")
'''


def _png(path):
    img = bpy.data.images.new("gen_in", 8, 8)
    img.filepath_raw, img.file_format = str(path), "PNG"
    img.save()
    bpy.data.images.remove(img)
    return str(path)


def test_command_groups_are_optional_and_assetfurnace_preset(tmp_path, monkeypatch):
    monkeypatch.setenv("DRACO_GEN_CONFIG", str(tmp_path / "gen.json"))
    (tmp_path / "fake.py").write_text(FAKE)
    front, back = _png(tmp_path / "front.png"), _png(tmp_path / "back.png")
    out = run(f"""
import sys
print(draco.gen.use('fake', kind='command', ext='obj',
      command=[sys.executable, {str(tmp_path / 'fake.py')!r}, '{{image}}', '{{out}}', ['--back', '{{back}}']]))
for views in (None, {{'back': {back!r}}}):
    j = draco.gen.image_to_3d({front!r}, views=views, name='Pup'); j.proc.wait(30); draco.gen.land()
    print(j.folder)
p = draco.gen.PRESETS['assetfurnace']
print(p['kind'], p['command'][1].replace(chr(92), '/').endswith('scripts/pixal3d_generate.py'), p['command'][4:])
print([l for l in draco.gen.generators().splitlines() if 'assetfurnace' in l][0])
h = draco.gen.PRESETS['assetfurnace_hero']['steps']
print(len(h), h[1]['command'][1].replace(chr(92), '/').endswith('scripts/retopo_repaint.py'), h[1]['command'][2], h[1]['command'][4],
      '--native-dump' in h[1]['command'], '--skip-paint' in h[1]['command'], h[1]['command'][-1])
print([l for l in draco.gen.generators().splitlines() if 'assetfurnace_hero' in l][0])
""", timeout=90)
    lines = out.splitlines()
    assert lines[0] == "image-to-3D generator: fake (command)", out
    argvs = [json.loads(next(Path(folder, "out").glob("*.argv.json")).read_text()) for folder in lines[1:3]]
    assert len(argvs[0]) == 2 and argvs[0][0] == front, argvs  # no back view: the group is left out
    assert argvs[1][2:] == ["--back", back], argvs
    assert lines[3] == "command True [['--back', '{back}'], ['--right', '{right}'], ['--left', '{left}']]", out
    assert "[--back {back}]" in lines[4], out
    assert lines[5] == "2 True {outdir}/raw.glb {out} True True ['--blender', '{blender}']", out  # hero preset: Pixal3D, then Finish
    assert "pixal3d_generate.py -> retopo_repaint.py (steps)" in lines[6], out


FAKE_RIGGER = '''
import argparse, bpy
ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
ap.add_argument("--use_transfer", action="store_true"); a = ap.parse_args()
assert a.use_transfer
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.input)
mesh = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
arm = bpy.data.armatures.new("Armature"); rig = bpy.data.objects.new("Armature", arm)
bpy.context.scene.collection.objects.link(rig); bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
root = arm.edit_bones.new("root"); root.head, root.tail = (0, 0, 0), (0, 0, 0.5)
tail = arm.edit_bones.new("tail"); tail.head, tail.tail, tail.parent = (0, 0, 0.5), (0, 0, 1), root
bpy.ops.object.mode_set(mode="OBJECT")
mesh.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
bpy.ops.export_scene.gltf(filepath=a.output, export_format="GLB")
'''


def test_auto_rig_runs_in_background_and_lands_as_generic_rig(tmp_path):
    home = tmp_path / "SkinTokens"
    home.mkdir()
    (home / "demo.py").write_text(FAKE_RIGGER)
    out = run(f"""
import sys
draco.scene.clear()
bpy.ops.mesh.primitive_cylinder_add(vertices=16, depth=1, radius=0.2, location=(0, 0, 0.5))
tail = bpy.context.object; tail.name = 'SM_Tail'
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.subdivide(number_cuts=6); bpy.ops.object.mode_set(mode='OBJECT')
real = draco.rig._skintokens
draco.rig._skintokens = lambda: ({str(home)!r}, sys.executable)
try:
    j = draco.rig.auto(tail, clean=False)
finally:
    draco.rig._skintokens = real
print(j.status().split()[0])
j.proc.wait(120); print(draco.gen.land())
rig = bpy.data.objects['RIG_Tail']; m = bpy.data.objects['Tail']
print(rig.type, len(rig.data.bones), m.parent == rig, m.users_collection[0].name, tail.hide_get())
print([o.name for o in bpy.data.objects if o.name.startswith('Icosphere')])
""", timeout=150)
    lines = out.splitlines()
    assert lines[0] == "running", out
    assert lines[1].startswith("Tail: RIG_Tail with 2 bones, 1 skinned mesh(es), 100% of vertices weighted"), out
    assert "SM_Tail hidden" in lines[1] and "Generic" in lines[1], out
    assert lines[2] == "ARMATURE 2 True Rigged True", out
    assert lines[3] == "[]", out  # the importer's bone-shape mesh is gone


def test_auto_rig_says_how_to_install_skintokens(tmp_path, monkeypatch):
    monkeypatch.setenv("SKINTOKENS_HOME", str(tmp_path / "nowhere"))
    r = S.execute_code("""
draco.scene.clear()
bpy.ops.mesh.primitive_cube_add()
draco.rig.auto(bpy.context.object)
""")
    assert not r.get("ok") and "Ask the user" in str(r) and "setup-ai --only autorig" in str(r), r


def test_missing_pixal3d_asks_the_user_first(tmp_path, monkeypatch):
    monkeypatch.setenv("DRACO_GEN_CONFIG", str(tmp_path / "gen.json"))
    img = _png(tmp_path / "pic.png")
    r = S.execute_code(f"""
real = draco.gen._AF, draco.gen._AF_PY
draco.gen._AF, draco.gen._AF_PY = {str(tmp_path / 'none')!r}, {str(tmp_path / 'none' / 'python')!r}
try:
    print([l for l in draco.gen.generators().splitlines() if 'assetfurnace' in l][0])
    draco.gen.image_to_3d({img!r}, generator='assetfurnace')
finally:
    draco.gen._AF, draco.gen._AF_PY = real
""")
    assert not r.get("ok"), r
    assert "not set up: draco-blender-mcp setup-ai" in r["output"], r
    assert "Pixal3D isn't set up" in str(r) and "Ask the user" in str(r) and "setup-ai --only pixal3d --yes" in str(r), r
