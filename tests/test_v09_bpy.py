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
