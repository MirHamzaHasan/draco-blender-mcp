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
state['job'] = draco.jobs.start(r'''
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
j = draco.jobs.start(r'''
s = bpy.context.scene; s.render.engine = "BLENDER_WORKBENCH"; s.render.resolution_x = s.render.resolution_y = 64
s.render.filepath = {png!r}; bpy.ops.render.render(write_still=True); result = s.render.filepath
''', name='render')
print(j.result(wait=120))
""", timeout=150)
    assert out.splitlines()[0] == png and Path(png).stat().st_size > 0, out


def _rgba(path):
    img = bpy.data.images.load(path)
    import numpy as np
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32); img.pixels.foreach_get(px)
    size = tuple(img.size); bpy.data.images.remove(img)
    return size, px.reshape(size[1], size[0], 4)


def test_render_icon_transparent_and_opaque(tmp_path):
    run("draco.scene.clear(); draco.make.crate(seed=1, name='Crate'); draco.make.rock(seed=2, name='Other').location = (9, 0, 0)")
    a, b = str(tmp_path / "a.png"), str(tmp_path / "b.png")
    out = run(f"""
n = len(bpy.data.objects); cam = bpy.context.scene.camera
print(draco.render.icon('Crate', {a!r}, size=128))
print(draco.render.icon('Crate', {b!r}, size=128, bg='#2b6cb0'))
print(len(bpy.data.objects) == n, bpy.context.scene.camera == cam, bpy.data.objects['Other'].hide_render)
""", timeout=120)
    assert out.splitlines()[2] == "True True False", out  # studio cleaned up, nothing left hidden
    (w, h), px = _rgba(a)
    alpha = px[..., 3] > 0.5
    assert (w, h) == (128, 128) and 0.15 < alpha.mean() < 0.9, alpha.mean()  # crate fills the frame, corners clear
    assert not alpha[0, 0] and not alpha[-1, -1]
    ys, xs = alpha.nonzero()
    assert xs.min() > 0 and xs.max() < 127 and ys.min() > 0 and ys.max() < 127  # nothing clipped
    _, px = _rgba(b)
    assert px[..., 3].min() == 1 and abs(px[0, 0, 2] - 0xb0 / 255) < 0.02  # opaque, corner is the background colour


def test_render_store_shots_and_sprite_sheet(tmp_path):
    run("draco.scene.clear()")
    sheet = str(tmp_path / "walk.png")
    out = run(f"""
c = draco.make.character(seed=1); print(draco.rig.humanoid(c)); rig = c.parent
print(draco.rig.walk(rig, frames=16))
print(draco.render.store_shots([c], {str(tmp_path / 'store')!r}, device=(90, 160), angles=((35, 20), (0, 5))))
print(draco.render.sprite_sheet(rig, frames=4, size=64, path={sheet!r}))
""", timeout=180)
    assert "2 store shots 90x160" in out, out
    shots = sorted((tmp_path / "store").glob("*.png"))
    assert len(shots) == 2 and _rgba(str(shots[0]))[0] == (90, 160)
    (w, h), px = _rgba(sheet)
    assert (w, h) == (256, 64), (w, h)
    cells = [px[:, i * 64:(i + 1) * 64, 3] > 0.5 for i in range(4)]
    assert all(c.any() for c in cells)
    assert any((cells[0] != c).sum() > 10 for c in cells[1:])  # the pose changes between frames


def test_render_turntable_mp4_inline_and_as_job(tmp_path):
    run("draco.scene.clear(); draco.make.crate(seed=1)")
    a, b = str(tmp_path / "a.mp4"), str(tmp_path / "b.mp4")
    out = run(f"""
end = bpy.context.scene.frame_end
print(draco.render.turntable(path={a!r}, seconds=1, fps=8, size=64))
# workbench: a fresh EEVEE recompiles its shaders, which outlasts the timeout on CI's software GL
state['tt'] = draco.render.turntable(path={b!r}, seconds=1, fps=8, size=64, engine="workbench", background=True)
print(state['tt'].result(wait=150))
print(bpy.context.scene.frame_end == end, 'DracoTurntable' in bpy.data.objects)
""", timeout=200)
    assert "turntable 8 frames 64x64 8fps" in out, out
    assert Path(a).stat().st_size > 1000 and Path(b).stat().st_size > 1000, out
    assert out.splitlines()[2] == "True False", out  # scene settings restored


def test_render_icon_variants(tmp_path):
    run("draco.scene.clear(); draco.make.crate(seed=1)")
    out = run(f"print(draco.render.icon_variants(folder={str(tmp_path)!r}, n=10, size=64))", timeout=300)
    assert out.startswith("10 icon variants"), out
    pngs = sorted(p.name for p in tmp_path.glob("icon_*.png"))
    assert len(pngs) == 10 and len(set(pngs)) == 10, pngs
    (w, h), _ = _rgba(str(tmp_path / "variants_sheet.png"))
    assert (w, h) == (5 * 24, 2 * 24), (w, h)
