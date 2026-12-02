"""v0.9 in real Blender: animation library, non-human rigs, face, secondary motion, IK, clip tools."""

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


def test_clip_library_ends_cleanly_and_exports(tmp_path):
    proj = tmp_path / "P"
    (proj / "Assets").mkdir(parents=True)
    (proj / "ProjectSettings").mkdir()
    out = run(f"""
draco.scene.clear()
c = draco.make.character(seed=1, name='SM_Hero'); draco.rig.humanoid(c); r = bpy.data.objects['SK_Hero']
for fn in (draco.rig.walk, draco.rig.run, draco.rig.jump, draco.rig.attack, draco.rig.hit, draco.rig.death):
    print(fn(r))
sc = bpy.context.scene
def pose_at(act, f):
    r.animation_data.action = act; sc.frame_set(f)
    return [tuple(round(x, 4) for x in pb.matrix.translation) for pb in r.pose.bones]
for n in ('Walk', 'Run', 'Jump', 'Attack', 'Hit', 'Death'):
    a = bpy.data.actions['SK_Hero_' + n]; end = int(a.frame_range[1])
    first, mid, last = pose_at(a, 1), pose_at(a, end // 2), pose_at(a, end)
    print(n, first == last, mid != first,
          round(r.pose.bones['mixamorig:Hips'].matrix.translation.z, 2))
print(draco.export.to_unity({str(proj)!r}))
""", timeout=120)
    lines = out.splitlines()
    assert lines[1] == "SK_Hero_Run: 20 frames, loops" and lines[5] == "SK_Hero_Death: 40 frames, ends held", out
    res = {l.split()[0]: l.split()[1:] for l in lines[6:12]}
    for n in ("Walk", "Run", "Jump", "Attack", "Hit"):  # loops close; one-shots start and end at rest; all move
        assert res[n][:2] == ["True", "True"], out
    assert res["Death"][0] == "False" and float(res["Death"][2]) < 0.3, out  # ends lying on the ground
    assert "clips Attack, Death, Hit, Jump, Run, Walk" in out, out
    for n in ("Run", "Jump", "Attack", "Hit", "Death"):
        assert (proj / "Assets" / "Draco" / "Models" / f"SK_Hero@{n}.fbx").exists()


def test_vehicle_rig_wheels_spin_with_speed():
    out = run("""
draco.scene.clear()
import math
car = draco.make.vehicle(seed=1, name='SM_Car'); car.location = (2, 3, 0)
print(draco.rig.vehicle(car))
rig = bpy.data.objects['RIG_Car']; sc = bpy.context.scene
def verts():
    bpy.context.view_layer.update()
    me = car.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    co = [(car.matrix_world @ v.co).copy() for v in me.vertices]; car.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    return co
group = lambda n: [v.index for v in car.data.vertices if any(g.group == car.vertex_groups[n].index for g in v.groups)]
wheel, body = group('Wheel_FL'), group('Body')
sc.frame_set(1); a = verts()
sc.frame_set(12); b = verts()
rig['speed'] = 1.0; rig.update_tag(); sc.frame_set(13); c = verts()
moved = lambda x, y, ids: max((x[i] - y[i]).length for i in ids)
print('still', round(moved(a, b, wheel), 4), 'spin', round(moved(a, c, wheel), 3), 'body', round(moved(a, c, body), 4))
pb = rig.pose.bones['Wheel_FL']; print('angle', round(pb.rotation_euler.y, 2), 'expected', round(1 * 13 / sc.render.fps / pb.bone.length, 2))
rig['steer'] = 30.0; rig.keyframe_insert('["steer"]', frame=14); sc.frame_set(14); print('steer', round(math.degrees(rig.pose.bones['Wheel_FL'].rotation_euler.z)), round(math.degrees(rig.pose.bones['Wheel_RL'].rotation_euler.z)))
c2 = sum((v for v in [car.matrix_world @ car.data.vertices[i].co for i in wheel]), __import__('mathutils').Vector()) / len(wheel)
print('fl front-left', c2.x > 2, c2.y < 3)
""")
    print(out)
    lines = out.splitlines()
    assert lines[0].startswith("RIG_Car: 4 wheels (") and all(w in lines[0] for w in ("Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR")), out
    still, spin, body = (float(lines[1].split()[i]) for i in (1, 3, 5))
    assert still < 1e-4 and spin > 0.1 and body < 1e-4, out
    angle, expected = lines[2].split()[1], lines[2].split()[3]
    assert angle == expected, out
    assert lines[3] == "steer 30 0" and lines[4] == "fl front-left True True", out
