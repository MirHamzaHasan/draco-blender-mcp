"""v0.9 in real Blender: animation library, non-human rigs, face, secondary motion, IK, clip tools."""

import os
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
    assert lines[1].startswith("SK_Hero_Run: 20 frames, loops; in place") and lines[5] == "SK_Hero_Death: 40 frames, ends held", out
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


def test_face_blink_look_at_on_blocky_and_smooth():
    out = run("""
draco.scene.clear()
import numpy as np
def pts(o, g):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); me = o.evaluated_get(dg).to_mesh()
    gi = o.vertex_groups[g].index
    p = np.array([(o.matrix_world @ me.vertices[v.index].co)[:] for v in o.data.vertices if any(x.group == gi for x in v.groups)])
    o.evaluated_get(dg).to_mesh_clear(); return p
for smooth in (False, True):
    c = draco.make.character(seed=1, name='SM_S' if smooth else 'SM_B')
    if smooth:  # a smooth, auto-weighted mesh instead of rigid blocks
        del c['draco_blocky']; m = c.modifiers.new('S', 'SUBSURF'); m.levels = 2; draco.mesh.bake_modifiers(c); c.location.x = 2
    draco.rig.humanoid(c); print(draco.face.setup(c).split(' (')[1].split(')')[0])
    kb = c.data.shape_keys.key_blocks
    a = pts(c, 'DracoFace_EyeL'); kb['Blink_L'].value = 1; b = pts(c, 'DracoFace_EyeL'); kb['Blink_L'].value = 0
    t = bpy.data.objects.new('T' + c.name, None); bpy.context.scene.collection.objects.link(t)
    t.location = (c.location.x + 2, -3, 1.6); draco.face.look_at(c, t); bpy.context.scene.frame_set(1)
    p0 = pts(c, 'DracoFace_PupilL').mean(0)
    rig = bpy.data.objects['SK_' + c.name[3:]]; hb = rig.pose.bones['mixamorig:Head']
    hb.rotation_mode = 'XYZ'; hb.rotation_euler.y = 0.8; p1 = pts(c, 'DracoFace_PupilL').mean(0); hb.rotation_euler.y = 0
    print(round(np.ptp(b[:, 2]) / np.ptp(a[:, 2]), 2), round(kb['Look_Left'].value, 2), round(kb['Look_Right'].value, 2),
          float(np.linalg.norm(p1 - p0)) > 0.02, c.data.shape_keys.animation_data.drivers[0].driver.is_simple_expression)
    print(draco.face.expression(c, 'happy', frame=1), round(kb['Smile'].value, 1))
    print(draco.face.blink(c, 1, 250).split(': ')[1])
    print(draco.check.report([c]))
""")
    print(out)
    lines = out.splitlines()
    for i, name in ((0, "SM_B"), (5, "SM_S")):
        assert lines[i] == "52 verts", out
        shut, left, right, follows, simple = lines[i + 1].split()
        assert float(shut) < 0.15 and float(left) > 0.5 and right == "0.0" and follows == "True" and simple == "True", out
        assert lines[i + 2] == f"{name}: happy keyed at 1 1.0", out
        assert lines[i + 3].split()[0] in ("2", "3") and "blinks keyed" in lines[i + 3] and "0 with issues" in lines[i + 4], out


def test_lipsync_loudness_and_rhubarb(tmp_path):
    import math
    import struct
    import wave

    wav = tmp_path / "line.wav"
    rate = 16000
    with wave.open(str(wav), "w") as w:  # 0.5 s "word", 0.5 s silence, 0.5 s "word"
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        on = lambda i: (i // (rate // 2)) % 2 == 0
        w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(i * 0.12)) if on(i) else 0) for i in range(int(rate * 1.5))))
    if os.name == "nt":  # Windows can't run a #! script: fake Rhubarb with a batch file
        fake = tmp_path / "rhubarb.cmd"
        fake.write_text("@echo off\r\necho 0.00\tX\r\necho 0.10\tD\r\necho 0.30\tF\r\necho 0.50\tA\r\n")
    else:
        fake = tmp_path / "rhubarb"
        fake.write_text("#!/bin/sh\nprintf '0.00\\tX\\n0.10\\tD\\n0.30\\tF\\n0.50\\tA\\n'\n")
        fake.chmod(0o755)
    out = run(f"""
draco.scene.clear()
c = draco.make.character(seed=1, name='SM_B'); draco.rig.humanoid(c); draco.face.setup(c)
kb = c.data.shape_keys.key_blocks; sc = bpy.context.scene; fps = sc.render.fps
def at(t, k='Mouth_Open'):
    sc.frame_set(round(1 + t * fps)); return round(kb[k].value, 2)
print(draco.face.lipsync(c, {str(wav)!r}).split(' from ')[1].split(' (')[0])
print(at(0.25), at(0.75), at(1.25))
print(draco.face.lipsync(c, {str(wav)!r}, rhubarb={str(fake)!r}).split(' from ')[1].split(',')[0])
print(at(0.2), at(0.4, 'Mouth_Round'), at(0.6))
""")
    lines = out.splitlines()
    assert lines[0] == "loudness", out
    word, gap, word2 = map(float, lines[1].split())
    assert word > 0.5 and gap < 0.1 and word2 > 0.5, out
    assert lines[2] == "Rhubarb visemes", out
    assert lines[3].split()[1] == "1.0" or float(lines[3].split()[1]) > 0.8, out  # F = rounded lips
    assert float(lines[3].split()[2]) < 0.05, out  # A = closed


def test_spring_tail_lags_and_settles():
    out = run("""
draco.scene.clear()
arm = bpy.data.armatures.new("Fox"); rig = bpy.data.objects.new("Fox", arm); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
prev = arm.edit_bones.new("Body"); prev.head, prev.tail = (0, 0, 0.5), (0, -0.5, 0.5)
for i in range(4):
    b = arm.edit_bones.new(f"Tail{i + 1}"); b.head, b.tail, b.parent = (0, 0.25 * i, 0.5), (0, 0.25 * (i + 1), 0.5), prev
    b.use_connect = i > 0; prev = b
bpy.ops.object.mode_set(mode="OBJECT")
sc = bpy.context.scene; sc.frame_start, sc.frame_end = 1, 90
for f, x in ((1, 0.0), (20, 2.0)):  # runs 2 m to the side, then stops
    rig.location.x = x; rig.keyframe_insert("location", index=0, frame=f)
print(draco.rig.spring(rig, "Tail1"))
def off(f):
    sc.frame_set(f); return (rig.matrix_world @ rig.pose.bones["Tail4"].tail).x - rig.matrix_world.translation.x
print(round(off(10), 3), round(max(off(f) for f in range(20, 50)), 3), round(max(abs(off(f)) for f in range(70, 91)), 3))
""")
    lines = out.splitlines()
    assert lines[0] == "Fox: spring on Tail1, Tail2, Tail3, Tail4 baked, frames 1-90", out
    lag, overshoot, rest = map(float, lines[1].split())
    assert lag < -0.3 and overshoot > 0.1 and rest < 0.02, out  # trails while moving, swings past, settles


def test_walk_planted_feet_and_root_motion_fbx(tmp_path):
    proj = tmp_path / "P"
    (proj / "Assets").mkdir(parents=True)
    (proj / "ProjectSettings").mkdir()
    out = run(f"""
draco.scene.clear()
c = draco.make.character(seed=1, name='SM_Hero'); draco.rig.humanoid(c); r = bpy.data.objects['SK_Hero']
sc = bpy.context.scene
for fn in (draco.rig.walk, draco.rig.run):
    print(fn(r, root_motion=True)); n = sc.frame_end
    for sd in ("Left", "Right"):
        pts = []
        for f in range(1, 2 * n + 1):
            sc.frame_set(f); pts.append((r.matrix_world @ r.pose.bones["mixamorig:" + sd + "Foot"].head).copy())
        zmin = min(p.z for p in pts); runs, cur = [], []
        for p in pts + [None]:
            if p is not None and p.z < zmin + 0.003: cur.append(p)
            elif cur: runs.append(cur); cur = []
        print(sd, max(len(x) for x in runs), round(max(max((q - x[0]).length for q in x) for x in runs), 4))
draco.rig.walk(r, root_motion=True)
bpy.data.actions.remove(bpy.data.actions['SK_Hero_Run'])
draco.export.to_unity({str(proj)!r})
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath={str(proj / 'Assets/Draco/Models/SK_Hero@Walk.fbx')!r})
imp = next(o for o in bpy.data.objects if o not in before and o.type == 'ARMATURE')
hips = next(pb for pb in imp.pose.bones if pb.name.endswith('Hips'))
ys = []
for f in (1, 33):
    sc.frame_set(f); ys.append((imp.matrix_world @ hips.head).copy())
print('fbx hips travel', round((ys[1] - ys[0]).length, 2))
""", timeout=120)
    print(out)
    lines = out.splitlines()
    assert "root motion" in lines[0] and "root motion" in lines[3], out
    for i in (1, 2, 4, 5):  # stances last several frames and the foot doesn't move
        _, frames, drift = lines[i].split()
        assert int(frames) >= 7 and float(drift) < 0.005, out
    travel = next(l for l in lines if l.startswith("fbx hips travel"))
    assert float(travel.split()[-1]) > 0.9, out  # the exported clip carries ~1.1 m of forward travel per cycle


def test_clip_tools_simplify_loop_trim_events(tmp_path):
    import json

    proj = tmp_path / "P"
    (proj / "Assets").mkdir(parents=True)
    out = run(f"""
draco.scene.clear()
c = draco.make.character(seed=1, name='SM_Hero'); draco.rig.humanoid(c); r = bpy.data.objects['SK_Hero']
draco.rig.walk(r); sc = bpy.context.scene
def poses():
    out = []
    for f in range(1, 34):
        sc.frame_set(f); out.append([(r.matrix_world @ pb.tail).copy() for pb in r.pose.bones])
    return out
a = poses(); print(draco.clip.simplify(r)); b = poses()
print(round(max((p - q).length for fa, fb in zip(a, b) for p, q in zip(fa, fb)) * 1000, 2))
print(draco.clip.loop_check(r))
fc = next(fc for fc in draco.rig._fcurves(r) if 'LeftArm' in fc.data_path); fc.keyframe_points[-1].co.y += 0.2; fc.update()
print(draco.clip.loop_check(r)); draco.clip.loop_check(r, fix=True); print(draco.clip.loop_check(r))
draco.clip.event(r, 9, "Footstep"); print(draco.clip.event(r, 25, "Footstep"))
draco.rig.jump(r); print(draco.clip.trim(r, 5, 20)); print(tuple(bpy.data.actions['SK_Hero_Jump'].frame_range))
draco.rig.idle(r); draco.export.to_unity({str(proj)!r})
for clip in ('Idle', 'Walk', 'Jump'):  # each clip FBX carries its own length, not the scene range
    before = set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath={str(proj / 'Assets/Draco/Models')!r} + f'/SK_Hero@{{clip}}.fbx')
    a = next(a for a in bpy.data.actions if a not in before); print(clip, round(a.frame_range[1] - a.frame_range[0]))
""", timeout=120)
    lines = out.splitlines()
    before, after = (int(x) for x in lines[0].split(": ")[1].split(" keys")[0].split(" -> "))
    assert after < before / 2, out  # shrinks...
    assert float(lines[1]) < 5, out  # ...with no visible change (bone tips move < 5 mm on a 1.8 m character)
    assert lines[2] == "SK_Hero_Walk: loops cleanly", out
    assert "1 curves pop (mixamorig:LeftArm rotation_quaternion[0] 0.200)" in lines[3] and lines[4] == lines[2], out
    assert lines[5] == "SK_Hero_Walk: events Footstep@9, Footstep@25", out
    assert lines[6] == "SK_Hero_Jump: frames 5-20 kept, now 1-16" and lines[7] == "(1.0, 16.0)", out
    assert [l for l in lines if l.split(" ")[0] in ("Idle", "Walk", "Jump")] == ["Idle 60", "Walk 32", "Jump 15"], out
    models = proj / "Assets" / "Draco" / "Models"
    walk = json.loads((models / "SK_Hero@Walk.fbx.draco.json").read_text())
    assert walk == {"loop": True, "events": [{"time": 0.25, "name": "Footstep"}, {"time": 0.75, "name": "Footstep"}]}, walk
    assert json.loads((models / "SK_Hero@Jump.fbx.draco.json").read_text())["loop"] is False
    assert "OnPreprocessAnimation" in (proj / "Assets" / "Draco" / "Editor" / "DracoAssetPostprocessor.cs").read_text()


def test_mocap_from_landmarks(tmp_path):
    # MediaPipe world landmarks (x right, y down, z away from camera) for a person facing the camera:
    # frame 1 arms down, frame 2 arms up, frame 3 right knee raised forward
    def person(arms, knee):
        p = [[0, 0, 0]] * 33
        for side, x in ((0, 0.12), (1, -0.12)):  # 0 = the person's left (image right)
            p[7 + side], p[11 + side], p[23 + side] = [x * 0.6, -0.72, 0], [x * 1.5, -0.5, 0], [x, 0, 0]
            p[13 + side] = [x * 1.5, -0.5 + 0.28 * arms, 0]
            p[15 + side] = [x * 1.5, -0.5 + 0.55 * arms, 0]
            p[17 + side] = p[19 + side] = [x * 1.5, -0.5 + 0.65 * arms, 0]
            up = knee and side == 1
            p[25 + side] = [x, 0 if up else 0.45, -0.45 if up else 0]
            p[27 + side] = [x, 0.45 if up else 0.9, -0.45 if up else 0]
            p[31 + side] = [x, p[27 + side][1] + 0.05, p[27 + side][2] - 0.15]
        return p
    land = tmp_path / "pose.json"
    out = run(f"""
import json
c = draco.make.character(seed=3); draco.rig.humanoid(c); r = bpy.data.objects['SK_Character_3']
sc = bpy.context.scene; fps = sc.render.fps / sc.render.fps_base
json.dump({{"fps": fps, "frames": [{person(1, False)}, None, {person(-1, False)}, {person(1, True)}]}}, open({str(land)!r}, "w"))
print(draco.rig.mocap(r, {str(land)!r}, smooth=0))
P = 'mixamorig:'
for f in (1, 2, 3, 4):
    sc.frame_set(f); pb = r.pose.bones; w = r.matrix_world
    head = (w @ pb[P+'Head'].head).z
    print(f, round((w @ pb[P+'LeftHand'].head).z - head, 2), round((w @ pb[P+'RightHand'].head).z - head, 2),
          round((w @ pb[P+'LeftFoot'].head).z, 3), round((w @ pb[P+'RightFoot'].head).z, 3), round((w @ pb[P+'RightFoot'].head).y, 2))
rest = r.data.bones[P+'LeftFoot'].head_local.z; print(round(rest, 3))
""")
    lines = out.splitlines()
    assert lines[0] == "SK_Character_3_Mocap: 4 frames at %s fps from 4 video frames (3 tracked)" % lines[0].split(" at ")[1].split(" fps")[0], out
    f1, f2, f3, f4 = ([float(v) for v in l.split()[1:]] for l in lines[1:5])
    rest = float(lines[5])
    assert f1[0] < -0.4 and f1[1] < -0.4, out  # arms down: hands well below the head
    assert f2 == f1, out  # a frame with no detection holds the last pose
    assert f3[0] > 0.2 and f3[1] > 0.2, out  # arms up: hands above the head
    assert abs(f1[2] - rest) < 0.01 and abs(f1[3] - rest) < 0.01, out  # standing: both feet on the ground
    assert abs(f4[2] - rest) < 0.01 and f4[3] > rest + 0.3 and f4[4] < -0.2, out  # knee up: right foot up and forward


def test_humanoid_fits_a_pose_arms():
    # a smooth-ish figure (1.8 m) with arms 35 degrees below horizontal: the arm bones must run inside the arms
    out = run("""
import math, bmesh
from mathutils import Matrix, Vector
bm = bmesh.new()
def part(size, at, rot=Matrix()):
    m = Matrix.Translation(at) @ rot.to_4x4() @ Matrix.Diagonal((*size, 1))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)
part((0.36, 0.22, 0.6), (0, 0, 1.15)); part((0.24, 0.24, 0.26), (0, 0, 1.65))
for s in (1, -1):
    part((0.13, 0.14, 0.85), (s * 0.1, 0, 0.43))
    ang = math.radians(35)
    d = Vector((s * math.cos(ang), 0, -math.sin(ang)))
    root = Vector((s * 0.2, 0, 1.38))
    part((0.62, 0.09, 0.09), root + d * 0.31, Matrix.Rotation(s * ang, 3, 'Y'))
bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=6, use_grid_fill=True)  # dense like a real mesh
me = bpy.data.meshes.new('SM_APose'); bm.to_mesh(me); bm.free()
o = bpy.data.objects.new('SM_APose', me); bpy.context.scene.collection.objects.link(o)
print(draco.rig.humanoid(o, weights='nearest'))
r = bpy.data.objects['SK_APose']; P = 'mixamorig:'
print(round(r['draco_arm_drop'], 1))
for b in ('LeftForeArm', 'LeftHand', 'RightForeArm'):
    h = r.data.bones[P + b].head_local
    s = 1 if b.startswith('Left') else -1
    root = Vector((s * 0.2, 0, 1.38)); d = Vector((s * math.cos(math.radians(35)), 0, -math.sin(math.radians(35))))
    print(b, round(((h - root) - d * (h - root).dot(d)).length, 3))
draco.rig.walk(r); bpy.context.scene.frame_set(1)
hand = r.matrix_world @ r.pose.bones[P + 'LeftHand'].head
print('hand', round(hand.x, 2), round(hand.z, 2))
""")
    lines = out.splitlines()
    assert "T-pose" in lines[0], out  # arms held out
    assert 28 < float(lines[1]) < 42, out  # measured droop
    for l in lines[2:5]:
        assert float(l.split()[1]) < 0.05, out  # joints on the arm's axis
    x, z = (float(v) for v in lines[5].split()[1:])
    assert 0.3 < x < 0.5 and z < 1.0, out  # walk hangs the arms 72 degrees down like a T-pose rig, not across the body
