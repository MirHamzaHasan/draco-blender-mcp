"""v1.2 in real Blender: free asset sources, the addon advisor, photo materials and humanoid auto-rigs. No network."""

import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")

ADDON_DIR = Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"
sys.path.insert(0, str(ADDON_DIR))
import draco_blender as addon  # noqa: E402

S = addon.DracoMCPServer()


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


def _png(path, w=8, h=8):
    img = bpy.data.images.new(path.stem, w, h)
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    return str(path)


# ---- assets -----------------------------------------------------------------------------------------------------

def test_texture_folders_pick_opengl_normals(tmp_path):
    # ambientCG and Poly Haven ship a DirectX normal next to the OpenGL one, and DX sorts first by name
    (tmp_path / "acg").mkdir()
    (tmp_path / "ph").mkdir()
    for name in ("Rock_1K-JPG_Color", "Rock_1K-JPG_NormalDX", "Rock_1K-JPG_NormalGL", "Rock_1K-JPG_Roughness"):
        _png(tmp_path / "acg" / f"{name}.png")
    for name in ("wall_diff_1k", "wall_nor_dx_1k", "wall_nor_gl_1k", "wall_rough_1k"):
        _png(tmp_path / "ph" / f"{name}.png")
    out = run(f"""
print(draco.mat.from_folder({str(tmp_path / 'acg')!r}, name='A'))
print(draco.mat.from_folder({str(tmp_path / 'ph')!r}, name='P'))
""")
    a, p = out.splitlines()[:2]
    assert "Normal=Rock_1K-JPG_NormalGL.png" in a and "Base Color=Rock_1K-JPG_Color.png" in a, out
    assert "Normal=wall_nor_gl_1k.png" in p and "Roughness=wall_rough_1k.png" in p, out


def _acg_zip(folder):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in ("Bark012_1K-JPG_Color.png", "Bark012_1K-JPG_NormalGL.png", "Bark012_1K-JPG_NormalDX.png"):
            z.write(_png(folder / n, 4, 4), n)
        z.writestr("Bark012_1K-JPG.blend", b"not a map")
        z.writestr("../evil_Color.png", b"outside")
        z.writestr("sub/inner_Color.png", b"nested")
    return buf.getvalue()


def test_ambientcg_search_and_material_without_network(tmp_path):
    (tmp_path / "maps").mkdir()
    (tmp_path / "acg.zip").write_bytes(_acg_zip(tmp_path / "maps"))
    found = {"foundAssets": [{"assetId": "Bark012", "displayName": "Bark 012", "displayCategory": "Bark",
                              "downloadFolders": {"default": {"downloadFiletypeCategories": {"zip": {"downloads": [
                                  {"attribute": "2K-JPG"}, {"attribute": "1K-JPG"}, {"attribute": "1K-PNG"}]}}}}}]}
    (tmp_path / "found.json").write_text(json.dumps(found))
    out = run(f"""
import json
class R:
    def __init__(self, body): self.content = body
    def json(self): return json.loads(self.content)
calls = []
def fake_get(url, params=None, timeout=30):
    calls.append((url, params))
    if 'full_json' in url:
        return R(open({str(tmp_path / 'found.json')!r}, 'rb').read())
    return R(open({str(tmp_path / 'acg.zip')!r}, 'rb').read())
real = draco.assets._get, draco.assets._store
draco.assets._get = fake_get
draco.assets._store = lambda *p: __import__('os').makedirs(__import__('os').path.join({str(tmp_path / 'store')!r}, *p), exist_ok=True) or __import__('os').path.join({str(tmp_path / 'store')!r}, *p)
try:
    print(draco.assets.ambientcg_search('bark'))
    draco.scene.clear(); bpy.ops.mesh.primitive_cube_add()
    print(draco.assets.ambientcg('Bark012', obj=bpy.context.object))
    print(draco.assets.ambientcg('Bark012'))   # second time: from the folder, no download
    print(sorted(__import__('os').listdir({str(tmp_path / 'store' / 'ambientcg' / 'Bark012_1K')!r})))
    print(len(calls), calls[1][1])
    try:
        draco.assets.ambientcg('../x')
    except ValueError as e:
        print('refused', e)
finally:
    draco.assets._get, draco.assets._store = real
""")
    lines = out.splitlines()
    assert lines[0] == "[{'id': 'Bark012', 'name': 'Bark 012', 'category': 'Bark', 'sizes': ['1K', '2K']}]", out
    assert "Normal=Bark012_1K-JPG_NormalGL.png" in lines[1] and "(ambientCG, CC0)" in lines[1], out
    # only the maps at the zip's top level: no .blend, nothing outside the folder or from sub-folders
    assert lines[3] == "['Bark012_1K-JPG_Color.png', 'Bark012_1K-JPG_NormalDX.png', 'Bark012_1K-JPG_NormalGL.png']", out
    assert lines[4] == "2 {'file': 'Bark012_1K-JPG.zip'}", out
    assert lines[5].startswith("refused"), out
    assert not (tmp_path / "store" / "evil_Color.png").exists()


def test_pack_folders_search_and_import(tmp_path, monkeypatch):
    pack = tmp_path / "packs" / "kenney_city"
    (pack / "Models" / "GLB").mkdir(parents=True)
    (pack / "Models" / "OBJ").mkdir(parents=True)
    monkeypatch.setenv("DRACO_ASSET_DIRS", "")
    out = run(f"""
import os
draco.scene.clear()
bpy.ops.mesh.primitive_cube_add(size=2); c = bpy.context.object
with draco._runtime.quiet():
    bpy.ops.export_scene.gltf(filepath={str(pack / 'Models' / 'GLB' / 'building-small-a.glb')!r}, use_selection=True)
    bpy.ops.wm.obj_export(filepath={str(pack / 'Models' / 'OBJ' / 'building-small-a.obj')!r}, export_selected_objects=True)
    bpy.ops.export_scene.gltf(filepath={str(pack / 'Models' / 'GLB' / 'tree-large.glb')!r}, use_selection=True)
draco.scene.clear()
real = draco.assets._folders_file
draco.assets._folders_file = lambda: {str(tmp_path / 'folders.json')!r}
try:
    print(draco.assets.local_search('building'))
    print(draco.assets.add_folder({str(tmp_path / 'packs')!r}))
    print(draco.assets.local_search(''))
    hits = draco.assets.local_search('small building')
    print([(h['name'], h['pack'], os.path.splitext(h['path'])[1]) for h in hits])
    print(draco.assets.local(hits[0]['path'], target_size=4))
    o = [o for o in bpy.data.objects if o.type == 'MESH'][0]
    bpy.context.view_layer.update(); print(round(max(o.dimensions), 2), o.users_collection[0].name)
    print(draco.assets.local('tree large'))
finally:
    draco.assets._folders_file = real
print([s['name'] for s in draco.assets.sources()][:5])
""")
    lines = out.splitlines()
    assert lines[0].startswith("no pack folders yet"), out
    assert "3 model files" in lines[1], out
    assert lines[2] == "[{'pack': 'kenney_city', 'models': 3}]", out
    assert lines[3] == "[('building-small-a', 'kenney_city', '.glb')]", out  # one hit per model, the .glb
    assert "building-small-a.glb: " in lines[4] and "in 'Assets'" in lines[4], out
    assert lines[5] == "4.0 Assets", out
    assert lines[6].startswith("tree-large.glb"), out
    assert lines[7] == "['Poly Haven', 'ambientCG', 'Poly Pizza', 'Sketchfab', 'Kenney']", out


# ---- photo to material ------------------------------------------------------------------------------------------

def test_photo_becomes_a_tiling_material(tmp_path):
    out = run(f"""
import numpy as np
rng = np.random.default_rng(3)
h, w = 96, 128
noise = rng.normal(0, 1, (h + 20, w + 20))
k = np.ones(7) / 7
for ax in (0, 1):
    noise = np.apply_along_axis(lambda r: np.convolve(r, k, 'same'), ax, noise)
b = 0.5 + 0.2 * noise[10:-10, 10:-10] / noise.std() + np.mgrid[0:h, 0:w][1] / w * 0.3  # a light gradient
img = bpy.data.images.new('wall', w, h)
img.pixels.foreach_set(np.dstack([b, b * 0.8, b * 0.6, np.ones((h, w))]).clip(0, 1).astype(np.float32).ravel())
img.filepath_raw = {str(tmp_path / 'wall.png')!r}; img.file_format = 'PNG'; img.save(); bpy.data.images.remove(img)
draco.scene.clear(); bpy.ops.mesh.primitive_plane_add(); p = bpy.context.object
print(draco.mat.from_photo({str(tmp_path / 'wall.png')!r}, obj=p))
def load(n):
    i = bpy.data.images.load({str(tmp_path / 'wall_pbr')!r} + '/wall_' + n + '.png')
    a = np.empty(i.size[0] * i.size[1] * 4, np.float32); i.pixels.foreach_get(a)
    return a.reshape(i.size[1], i.size[0], 4)[..., :3]
c = load('color')
seam = max(np.abs(c[:, 0] - c[:, -1]).mean(), np.abs(c[0] - c[-1]).mean())
near = np.abs(c[:, 1:] - c[:, :-1]).mean()
raw = abs(b[:, :32].mean() - b[:, -32:].mean()) * 0.8   # the photo's own left-right light difference
print(seam < 1.5 * near, abs(c[:, :32].mean() - c[:, -32:].mean()) < raw / 3, round(raw, 3))
n = load('normal_gl').reshape(-1, 3).mean(0)
print(abs(n[0] - 0.5) < 0.03, abs(n[1] - 0.5) < 0.03, n[2] > 0.9)
m = p.active_material
print(m.name, sorted(l.to_socket.name for l in m.node_tree.links if l.to_node.type == 'BSDF_PRINCIPLED'))
print(sorted(__import__('os').listdir({str(tmp_path / 'wall_pbr')!r})))
""")
    lines = out.splitlines()
    assert lines[0].startswith("M_wall: color, normal, roughness from wall.png (128x96, tiles)"), out
    assert lines[1].startswith("True True"), out  # no seam at the wrap; the light gradient is mostly gone
    assert lines[2] == "True True True", out
    assert lines[3] == "M_wall ['Base Color', 'Normal', 'Roughness']", out
    assert lines[4] == "['wall_ao.png', 'wall_color.png', 'wall_height.png', 'wall_normal_gl.png', 'wall_roughness.png']", out


# ---- addon advisor ----------------------------------------------------------------------------------------------

def test_addon_suggestions_say_what_draco_already_does():
    out = run("""
s = draco.addons.suggest('uv unwrapping')
print([x['id'] for x in s][:2], s[0]['draco_already'])
print([x['id'] for x in draco.addons.suggest('rigging a character')][:3])
print([x['id'] for x in draco.addons.suggest('')])
nw = [x for x in draco.addons.suggest('shader nodes') if x['id'] == 'node_wrangler'][0]
print(nw['status'] in ('on', 'installed, off'), 'nothing to download' in nw['get'] or nw['get'] == 'ready')
g = [x for x in draco.addons.suggest('lighting') if x['id'] == 'gaffer'][0]
print(g['get'])
print(draco.addons.suggest('quantum flux'))
""")
    lines = out.splitlines()
    assert lines[0] == "['univ', 'mio3_uv'] mesh.unwrap, mesh.texel_density", out
    assert "rigify" in lines[1], out
    assert lines[2] == "['node_wrangler', 'looptools', 'univ', 'ucupaint', 'gamiflow', 'easyweight']", out
    assert lines[3] == "True True", out
    assert lines[4].startswith("by hand from https://github.com/gregzaal/Gaffer"), out
    assert lines[5].startswith("no addon in Draco's list"), out


def _extension_zip(addon_id):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("blender_manifest.toml", f'''schema_version = "1.0.0"
id = "{addon_id}"
version = "1.0.0"
name = "Draco Test Addon"
tagline = "Only for Draco's tests"
maintainer = "Draco"
type = "add-on"
blender_version_min = "4.2.0"
license = ["SPDX:GPL-3.0-or-later"]
''')
        z.writestr("__init__.py", "def register():\n    pass\n\ndef unregister():\n    pass\n")
    return buf.getvalue()


INSTALL = r'''
import hashlib, json, sys
sys.path.insert(0, sys.argv[1])
import bpy, draco_blender as addon
S = addon.DracoMCPServer()
data = open(sys.argv[2], "rb").read()
good = "sha256:" + hashlib.sha256(data).hexdigest()
code = """
entry = {"id": "draco_test_addon", "name": "Draco Test Addon", "version": "1.0.0", "tagline": "Only for Draco's tests",
         "type": "add-on", "license": ["SPDX:GPL-3.0-or-later"], "archive_size": %d,
         "archive_url": "https://extensions.blender.org/download/x/draco_test_addon-1.0.0.zip", "archive_hash": "HASH"}
downloads = []
draco.addons._index = lambda: ({"draco_test_addon": entry}, set())
draco.addons._download = lambda url: downloads.append(url) or open(%r, "rb").read()
print(draco.addons.install("draco_test_addon"))
print(len(downloads))
entry["archive_hash"] = "sha256:" + "0" * 64
try:
    draco.addons.install("draco_test_addon", yes=True)
except RuntimeError as e:
    print("refused:", e)
print(draco.addons.has("draco_test_addon"))
entry["archive_hash"] = %r
print(draco.addons.install("draco_test_addon", yes=True))
print(draco.addons.has("draco_test_addon"), [m for m in draco.addons.installed()["on"] if "draco_test" in m])
""" % (len(data), sys.argv[2], good)
r = S.execute_code(code.replace("HASH", good), timeout=120)
print(r.get("output") if r.get("ok") else r)
'''


def test_addon_install_asks_first_checks_the_hash_then_installs(tmp_path):
    # its own Blender profile (BLENDER_USER_RESOURCES), so the user's real Blender never gets the test addon
    (tmp_path / "ext.zip").write_bytes(_extension_zip("draco_test_addon"))
    (tmp_path / "install.py").write_text(INSTALL)
    env = {**os.environ, "BLENDER_USER_RESOURCES": str(tmp_path / "profile"), "PYTHONIOENCODING": "utf-8",
           "DRACO_MCP_NO_STATS": "1"}
    p = subprocess.run([sys.executable, str(tmp_path / "install.py"), str(ADDON_DIR), str(tmp_path / "ext.zip")],
                       capture_output=True, text=True, env=env, timeout=240)
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    out = p.stdout + p.stderr[-2000:]
    i = next(n for n, l in enumerate(lines) if l.startswith("Not installed yet"))
    assert "Ask the user" in lines[i] and "draco.addons.install('draco_test_addon', yes=True)" in lines[i], out
    assert lines[i + 1] == "0", out  # asking downloads nothing
    assert lines[i + 2].startswith("refused:") and "checksum" in lines[i + 2], out
    assert lines[i + 3] == "False", out
    assert "installed from extensions.blender.org and on" in lines[i + 4], out
    assert lines[i + 5] == "True ['draco_test_addon']", out
    assert (tmp_path / "profile" / "extensions" / "blender_org" / "draco_test_addon").is_dir(), out


def test_addon_install_is_off_in_safety_mode():
    out = run("""
entry = {"id": "x_addon", "name": "X", "version": "1", "archive_url": "u", "archive_hash": "sha256:0", "license": []}
draco.addons._index, real = (lambda: ({"x_addon": entry}, set())), draco.addons._index
try:
    with draco._runtime.safe([]):
        print(draco.addons.install("x_addon", yes=True))
finally:
    draco.addons._index = real
""")
    assert out.startswith("safety mode is on"), out


# ---- humanoid auto-rig ------------------------------------------------------------------------------------------

FAKE_HUMAN_RIGGER = '''
import argparse, bpy
ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
ap.add_argument("--use_transfer", action="store_true"); a = ap.parse_args()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.input)
mesh = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
arm = bpy.data.armatures.new("Armature"); rig = bpy.data.objects.new("Armature", arm)
bpy.context.scene.collection.objects.link(rig); bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
J = [("hips", None, (0, 0, .95), (0, 0, 1.05)), ("spine", "hips", (0, 0, 1.05), (0, 0, 1.2)),
     ("chest", "spine", (0, 0, 1.2), (0, 0, 1.4)), ("neck", "chest", (0, 0, 1.4), (0, 0, 1.5)),
     ("head", "neck", (0, 0, 1.5), (0, 0, 1.7))]
for s, x in (("l", 1), ("r", -1)):
    J += [(s + "arm", "chest", (.18 * x, 0, 1.38), (.45 * x, 0, 1.2)), (s + "fore", s + "arm", (.45 * x, 0, 1.2), (.7 * x, 0, 1.02)),
          (s + "hand", s + "fore", (.7 * x, 0, 1.02), (.78 * x, 0, .96)),
          (s + "thigh", "hips", (.1 * x, 0, .95), (.1 * x, 0, .5)), (s + "shin", s + "thigh", (.1 * x, 0, .5), (.1 * x, 0, .08)),
          (s + "foot", s + "shin", (.1 * x, 0, .08), (.1 * x, -.12, .02)), (s + "toe", s + "foot", (.1 * x, -.12, .02), (.1 * x, -.2, .02))]
J.append(("ponytail", "head", (0, .1, 1.6), (0, .2, 1.4)))
for i, (n, p, h, t) in enumerate(J):
    b = arm.edit_bones.new("bone_%d" % i); b.head, b.tail = h, t
    if p:
        b.parent = arm.edit_bones["bone_%d" % [j[0] for j in J].index(p)]
bpy.ops.object.mode_set(mode="OBJECT")
mesh.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
for v in mesh.data.vertices:  # envelopes can miss: every vertex to its nearest bone
    if not v.groups:
        mesh.vertex_groups["bone_0"].add([v.index], 1.0, "REPLACE") if "bone_0" in mesh.vertex_groups else None
bpy.ops.export_scene.gltf(filepath=a.output, export_format="GLB")
'''

# stands in for AssetFurnace's name_bones.py: Unity Humanoid names on the body, the ponytail keeps its own
FAKE_NAME_BONES = '''
import sys, bpy
src, out = sys.argv[sys.argv.index("--") + 1:][:2] if "--" in sys.argv else sys.argv[1:3]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
U = ["Hips", "Spine", "Chest", "Neck", "Head"]
for s in ("Left", "Right"):
    U += [s + "UpperArm", s + "LowerArm", s + "Hand", s + "UpperLeg", s + "LowerLeg", s + "Foot", s + "Toes"]
rig = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"][0]
for i, n in enumerate(U):
    rig.data.bones["bone_%d" % i].name = n
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB")
print("Unity Humanoid names on %d of %d bones." % (len(U), len(rig.data.bones)))
'''


def test_humanoid_auto_rig_lands_as_sk_rig_that_walks(tmp_path):
    home = tmp_path / "SkinTokens"
    (home).mkdir()
    (home / "demo.py").write_text(FAKE_HUMAN_RIGGER)
    af = tmp_path / "AF"
    (af / "scripts").mkdir(parents=True)
    (af / "scripts" / "name_bones.py").write_text(FAKE_NAME_BONES)
    out = run(f"""
import sys
draco.scene.clear()
parts = []
for loc, size in (((0, 0, 1.3), (.35, .2, .5)), ((0, 0, 1.6), (.2, .2, .2)), ((.45, 0, 1.2), (.5, .1, .1)),
                  ((-.45, 0, 1.2), (.5, .1, .1)), ((.1, 0, .5), (.12, .12, .9)), ((-.1, 0, .5), (.12, .12, .9))):
    bpy.ops.mesh.primitive_cube_add(location=loc); o = bpy.context.object; o.scale = size; parts.append(o)
bpy.ops.object.select_all(action='DESELECT')
for o in parts: o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]; bpy.ops.object.join(); body = bpy.context.object; body.name = 'SM_Hero'
bpy.ops.object.transform_apply(scale=True)
real = draco.rig._skintokens, draco.gen._AF, draco.gen._AF_PY
draco.rig._skintokens = lambda: ({str(home)!r}, sys.executable)
draco.gen._AF, draco.gen._AF_PY = {str(af)!r}, sys.executable
try:
    j = draco.rig.auto(body, clean=False, humanoid=True)
finally:
    draco.rig._skintokens, draco.gen._AF, draco.gen._AF_PY = real
j.proc.wait(200); print(draco.gen.land())
rig = bpy.data.objects['SK_Hero']
names = set(rig.data.bones.keys())
print(all('mixamorig:' + n in names for n in ('Hips', 'Spine1', 'LeftArm', 'RightForeArm', 'LeftUpLeg', 'RightToeBase', 'HeadTop_End')))
print('bone_19' in names, rig['draco_tpose'])
m = bpy.data.objects['Hero']
print(sorted(g.name for g in m.vertex_groups if g.name.startswith('mixamorig:'))[:2])
print(draco.rig.walk(rig).split(':')[0])
""", timeout=260)
    lines = out.splitlines()
    assert lines[0].startswith("Hero: SK_Hero with 21 bones"), out  # 20 + HeadTop_End
    assert "Mixamo names on 19 bones, A-pose" in lines[0] and "Unity: Humanoid" in lines[0], out
    assert lines[1] == "True", out
    assert lines[2] == "True True", out  # the ponytail keeps its own name; arms 34 degrees down
    assert lines[3] == "['mixamorig:Head', 'mixamorig:Hips']", out  # the vertex groups were renamed with the bones
    assert lines[4] == "SK_Hero_Walk", out


def test_humanoid_auto_rig_stays_generic_when_no_body_is_found(tmp_path):
    from test_v12_bpy import FAKE_RIGGER  # a two-bone tail: the name step finds no person

    home = tmp_path / "SkinTokens"
    home.mkdir()
    (home / "demo.py").write_text(FAKE_RIGGER)
    af = tmp_path / "AF"
    (af / "scripts").mkdir(parents=True)
    (af / "scripts" / "name_bones.py").write_text("import sys\nsys.exit('tail: no humanoid body found in the skeleton')\n")
    out = run(f"""
import sys
draco.scene.clear()
bpy.ops.mesh.primitive_cylinder_add(vertices=8, depth=1, radius=0.2, location=(0, 0, 0.5)); t = bpy.context.object
t.name = 'SM_Worm'
real = draco.rig._skintokens, draco.gen._AF, draco.gen._AF_PY
draco.rig._skintokens = lambda: ({str(home)!r}, sys.executable)
draco.gen._AF, draco.gen._AF_PY = {str(af)!r}, sys.executable
try:
    j = draco.rig.auto(t, clean=False, humanoid=True)
finally:
    draco.rig._skintokens, draco.gen._AF, draco.gen._AF_PY = real
j.proc.wait(150); print(draco.gen.land())
""", timeout=200)
    assert out.startswith("Worm: RIG_Worm with 2 bones"), out
    assert "no full humanoid body found" in out and "Unity: Generic" in out, out
