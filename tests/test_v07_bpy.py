"""v0.7 in real Blender: background jobs."""

import sys
import time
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


def test_job_runs_in_background_with_progress_and_result():
    run("draco.scene.clear(); draco.make.crate(seed=1, name='Crate')")
    run("""
state['job'] = draco.jobs.start('''
import time
for i in range(10):
    progress(i / 10); time.sleep(0.4)
result = {"objects": [o.name for o in bpy.data.objects], "tris": draco.scene.tris(bpy.data.objects["Crate"])}
''', name='slow')
""")
    t0 = time.time()
    seen = set()
    while time.time() - t0 < 60:
        s = run("print(state['job'].status())").splitlines()[0]
        seen.add(s.split()[0])
        if "running" in s and "%" in s:
            seen.add("progress")
        if s.startswith("done"):
            break
        assert "Crate" in run("print([o.name for o in bpy.data.objects])")  # other calls still work meanwhile
        time.sleep(0.3)
    assert {"running", "progress", "done"} <= seen, seen
    out = run("print(state['job'].result()); print(draco.jobs.status())")
    assert "{'objects': ['Crate'], 'tris':" in out and "slow: done" in out, out


def test_job_cancel_and_failure():
    out = run("""
import time
j = draco.jobs.start('import time; time.sleep(60)', name='forever'); time.sleep(0.5)
print(j.cancel(), j.status())
f = draco.jobs.start('raise ValueError("boom")', name='bad'); f.proc.wait(60)
print(f.status())
try:
    f.result()
except RuntimeError as e:
    print('raised', 'boom' in str(e))
""", timeout=90)
    lines = out.splitlines()
    assert lines[0] == "job forever cancelled cancelled", out
    assert lines[1] == "failed: ValueError: boom", out
    assert lines[2] == "raised True", out


def test_job_renders_a_frame(tmp_path):
    png = str(tmp_path / "frame.png")
    run("""
draco.scene.clear(); draco.make.crate(seed=1)
cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam')); bpy.context.scene.collection.objects.link(cam)
cam.location = (3, -3, 2.5); cam.rotation_euler = (1.1, 0, 0.785); bpy.context.scene.camera = cam
""")
    out = run(f"""
r = bpy.context.scene.render
j = draco.jobs.start('''
s = bpy.context.scene; s.render.engine = "BLENDER_WORKBENCH"; s.render.resolution_x = s.render.resolution_y = 64
s.render.filepath = {png!r}; bpy.ops.render.render(write_still=True); result = s.render.filepath
''', name='render')
print(j.result(wait=120))
""", timeout=150)
    assert out.splitlines()[0] == png and Path(png).stat().st_size > 0, out
