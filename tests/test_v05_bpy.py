"""v0.5 in real Blender: generators, palette, bake/atlas, humanoid rig, walk/idle, retarget, Unity drop-in, contact sheet."""

import os
import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
pytest.importorskip("requests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

S = addon.DracoMCPServer()
KINDS = ("house", "tree", "rock", "crate", "fence", "vehicle", "character")


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


def fresh():
    run("draco.scene.clear()")


def test_generators_are_small_palette_props_and_deterministic():
    fresh()
    out = run(f"""
for k in {KINDS!r}:
    a = getattr(draco.make, k)(seed=4); dims = tuple(round(v, 4) for v in a.dimensions)
    zmin = min((a.matrix_world @ v.co).z for v in a.data.vertices)
    print(k, draco.scene.tris(a), [m.name for m in a.data.materials], round(zmin, 3),
          dims == tuple(round(v, 4) for v in getattr(draco.make, k)(seed=4, name='again').dimensions))
print(draco.make.pack('rock', 6, seed=1))
""")
    for line in out.splitlines()[:len(KINDS)]:
        kind, tris, mats, zmin, same = line.split()
        assert mats == "['M_Palette']" and same == "True", line
        assert 0 < int(tris) < 400, line
        assert abs(float(zmin)) < 0.01, line  # sits on the ground
    assert "6 rock variants" in out and "1 material" in out


def test_palette_paint_and_convert():
    fresh()
    out = run("""
o = draco.make.crate(seed=1, palette=False); draco.mat.assign(o, draco.mat.pbr('Teal', (0.0, 0.5, 0.5)))
print(draco.mat.to_palette([o]))
m = draco.mat.palette(); uv = tuple(o.data.uv_layers[0].data[0].uv)
print(o.data.materials[0].name, uv == draco.mat._cell_uv(m, (0.0, 0.5, 0.5)))
draco.mat.paint(o, 'red', faces=[0]); print(tuple(o.data.uv_layers[0].data[o.data.polygons[0].loop_indices[0]].uv) == draco.mat._cell_uv(m, 'red'))
""")
    assert "-> M_Palette" in out and "M_Palette True" in out and out.splitlines()[2] == "True"


def test_bake_and_atlas(tmp_path):
    fresh()
    out = run(f"""
a = draco.make.crate(seed=1, palette=False); draco.mat.assign(a, draco.mat.preset('Bricks', 'brick'))
b = draco.make.rock(seed=2, palette=False); b.location.x = 3; draco.mat.assign(b, draco.mat.preset('Rocky', 'stone'))
print(draco.mat.bake(a, size=128, maps=('color', 'roughness', 'normal'), folder={str(tmp_path)!r}))
print(draco.mat.atlas([a, b], name='Yard', size=256, folder={str(tmp_path)!r}))
import numpy as np
img = bpy.data.images['T_Yard_BaseColor']; px = np.empty(len(img.pixels), np.float32); img.pixels.foreach_get(px)
print('filled', round(float((px.reshape(-1, 4)[:, :3].sum(1) > 0.05).mean()), 2), [o.data.materials[0].name for o in (a, b)],
      [u.name for u in a.data.uv_layers])
""", timeout=300)
    assert "M_Crate_1: 1 mesh, 1 material" in out and "M_Yard: 2 meshes, 1 material" in out
    assert {"T_Crate_1_BaseColor.png", "T_Crate_1_Roughness.png", "T_Crate_1_Normal.png", "T_Yard_BaseColor.png"} <= set(os.listdir(tmp_path))
    assert "['M_Yard', 'M_Yard']" in out and "DracoSrcUV" not in out
    assert float(out.split("filled ")[1].split()[0]) > 0.3


def test_humanoid_walk_idle_and_retarget(tmp_path):
    fresh()
    out = run("""
a = draco.make.character(seed=1, name='SM_A'); print(draco.rig.humanoid(a)); ra = bpy.data.objects['SK_A']
need = ['Hips', 'Spine', 'Spine2', 'Neck', 'Head', 'LeftUpLeg', 'LeftLeg', 'LeftFoot', 'RightArm', 'RightForeArm', 'RightHand']
print('bones ok', all('mixamorig:' + n in ra.data.bones for n in need))
gi = {g.index for g in a.vertex_groups}
print('unweighted', sum(1 for v in a.data.vertices if not any(g.group in gi and g.weight > 0 for g in v.groups)))
print(draco.rig.walk(ra))
sc = bpy.context.scene; ys = []
for f in (1, 9, 25):
    sc.frame_set(f); ys.append((ra.matrix_world @ ra.pose.bones['mixamorig:LeftFoot'].head).y)
print('stride', round(max(ys) - min(ys), 2))
b = draco.make.character(seed=2, height=2.2, name='SM_B'); b.location.x = 3; draco.rig.humanoid(b); rb = bpy.data.objects['SK_B']
bpy.ops.object.select_all(action='DESELECT'); rb.select_set(True); bpy.context.view_layer.objects.active = rb
bpy.ops.object.mode_set(mode='EDIT')
for e in rb.data.edit_bones: e.roll = 0.7
bpy.ops.object.mode_set(mode='OBJECT')
print(draco.rig.apply_action(rb, ra, name='Walk'))
err = 0
for f in (1, 5, 13, 21):
    sc.frame_set(f)
    for bn in ('LeftHand', 'RightFoot', 'Head'):
        pa = ra.matrix_world @ ra.pose.bones['mixamorig:' + bn].head - ra.matrix_world.translation
        pb = rb.matrix_world @ rb.pose.bones['mixamorig:' + bn].head - rb.matrix_world.translation
        err = max(err, (pa * (2.2 / 1.8) - pb).length)
print('err', round(err, 4))
print(draco.rig.idle(ra))
""")
    assert "SK_A: 23 bones" in out and "bones ok True" in out and "unweighted 0" in out
    assert float(out.split("stride ")[1].split()[0]) > 0.3
    assert "23/23 bones matched" in out and float(out.split("err ")[1].split()[0]) < 0.01
    assert "SK_A_Idle: 60 frames, loops" in out


def test_to_unity_and_fbx_retarget(tmp_path):
    fresh()
    proj = tmp_path / "Game"
    (proj / "Assets").mkdir(parents=True)
    out = run(f"""
c = draco.make.character(seed=3, name='SM_Hero'); draco.rig.humanoid(c); r = bpy.data.objects['SK_Hero']
draco.rig.walk(r); draco.rig.idle(r)
h = draco.make.house(seed=1); h.location.x = 6
print(draco.export.to_unity({str(proj)!r}))
""")
    models = proj / "Assets" / "Draco" / "Models"
    names = set(os.listdir(models))
    assert {"SK_Hero.fbx", "SK_Hero@Walk.fbx", "SK_Hero@Idle.fbx", "SM_House_1.fbx", "Textures"} <= names, names
    assert not any(n.endswith(".fbm") for n in names)
    assert os.listdir(models / "Textures") == ["T_Palette.png"]
    cs = (proj / "Assets" / "Draco" / "Editor" / "DracoAssetPostprocessor.cs").read_text()
    assert "ModelImporterAnimationType.Human" in cs and "FilterMode.Point" in cs
    assert "Textures: T_Palette.png" in out
    assert "Assets/Draco/Models: 4 FBX" in out and "SK_Hero.fbx (Humanoid) + clips" in out and "1 prop FBX: SM_House_1" in out, out
    out = run(f"""
x = draco.make.character(seed=9, height=1.6, name='SM_X'); draco.rig.humanoid(x); rx = bpy.data.objects['SK_X']
print(draco.rig.apply_action(rx, {str(models / 'SK_Hero@Walk.fbx')!r}, name='Walk'))
print(sorted(o.name for o in bpy.data.objects if o.name.startswith('SK_')))
""")
    assert "SK_X_Walk: frames" in out and "bones matched from" in out
    assert "['SK_Hero', 'SK_X']" in out  # the imported armature was cleaned up


def test_sheet_without_a_viewport_fails_politely():
    out = run("print(draco.snap.sheet())")
    assert out.startswith("sheet failed:")


def test_rig_follows_a_mesh_moved_in_the_same_script():
    fresh()
    out = run("""
c = draco.make.character(seed=3); c.location = (-1, 2, 0)
draco.rig.humanoid(c); r = bpy.data.objects['SK_Character_3']; draco.rig.walk(r)
bpy.context.scene.frame_set(9); bpy.context.view_layer.update()
ev = c.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
zs = [(c.matrix_world @ v.co).z for v in ev.vertices]; xs = [(c.matrix_world @ v.co).x for v in ev.vertices]
print('rig at', tuple(round(v, 2) for v in r.location), 'height', round(max(zs) - min(zs), 2), 'x', round(min(xs), 2), round(max(xs), 2))
""")
    assert "rig at (-1.0, 2.0, 0.0)" in out
    h = float(out.split("height ")[1].split()[0])
    assert 1.6 < h < 1.9, out  # still standing mid-stride, not flung around a far pivot


def test_bake_keeps_glass_and_metal_colour_and_groups_export(tmp_path):
    fresh()
    (tmp_path / "P" / "Assets").mkdir(parents=True)
    out = run(f"""
g = draco.make.crate(seed=1, palette=False, name='SM_Pane'); draco.mat.assign(g, draco.mat.preset('Glass', 'glass'))
k = draco.make.rock(seed=1, palette=False, name='SM_Knob'); k.location.x = 2; draco.mat.assign(k, draco.mat.pbr('Gold', (0.9, 0.6, 0.1), metallic=1))
print(draco.mat.atlas([g, k], name='Bits', size=128, folder={str(tmp_path)!r}))
import numpy as np
img = bpy.data.images['T_Bits_BaseColor']; px = np.empty(len(img.pixels), np.float32); img.pixels.foreach_get(px); px = px.reshape(-1, 4)[:, :3]
lit = px[px.sum(1) > 0.05]
print('blue', bool((lit[:, 2] > lit[:, 0] + 0.1).any()), 'gold', bool(((lit[:, 0] > 0.7) & (lit[:, 2] < 0.4)).any()))
print(draco.export.to_unity({str(tmp_path / "P")!r}, [g, k], name='SM_Bits'))
""", timeout=300)
    assert "blue True gold True" in out
    assert "Assets/Draco/Models: 1 FBX" in out and "SM_Bits.fbx (2 parts)" in out


def test_fix_leaves_animation_and_skinning_alone():
    fresh()
    out = run("""
import math
d = draco.make.fence(length=4, name='SM_Lid')  # long in X, so a baked-in 90 degree turn shows
for f, deg in ((1, 0), (20, 90)):
    d.rotation_euler.z = math.radians(deg); d.keyframe_insert('rotation_euler', index=2, frame=f)
bpy.context.scene.frame_set(20)
c = draco.make.character(seed=1, name='SM_Guy'); c.location.x = 3; draco.rig.humanoid(c); draco.rig.walk('SK_Guy')
c.modifiers.new('Bevel', 'BEVEL')
print(draco.check.fix(max_tris=5000)); print(draco.check.report(max_tris=5000))
bpy.context.scene.frame_set(1)
print([m.type for m in c.modifiers])
xs = [abs(v.co.x) for v in d.data.vertices]; ys = [abs(v.co.y) for v in d.data.vertices]
print('lid rot at 1', round(math.degrees(d.rotation_euler.z), 1), 'mesh dims', round(max(xs), 3), round(max(ys), 3))
""")
    assert "0 with issues" in out
    assert "['ARMATURE']" in out  # bevel baked in, skinning kept live
    assert "lid rot at 1 0.0" in out
    dims = out.split("mesh dims ")[1].split()
    assert float(dims[0]) > 1.5 > float(dims[1]), out  # still long in X: the 90 degree pose wasn't applied
