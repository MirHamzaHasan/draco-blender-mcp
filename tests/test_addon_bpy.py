"""Runs the addon's execute_code and draco helpers in real Blender.

Needs the `bpy` wheel (pip install bpy, matching its Python version);
skipped otherwise.
"""

import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
pytest.importorskip("requests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

S = addon.DracoMCPServer()


def run(code, **kw):
    return S.execute_code(code, **kw)


def test_helpers_pipeline(tmp_path):
    r = run(f"""
draco.scene.clear()
bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32)
s = bpy.context.object; s.name = "Rock"; s.scale = (2, 2, 2)
draco.mesh.apply_transforms(s)
draco.mesh.decimate(s, target_tris=1500)
print(draco.mesh.lod(s, ratios=(1, .5)))
print(draco.check.report())
print(draco.export.unity_fbx(r"{tmp_path / 'rock.fbx'}", ["Rock_LOD0", "Rock_LOD1"]))
""")
    assert r["ok"], r
    assert "Rock_LOD1" in r["output"] and "ready to export" in r["output"]
    assert (tmp_path / "rock.fbx").exists()
    assert "INFO" not in r["output"]  # exporter noise stays out of the context


def test_state_and_result():
    run("state['k'] = 41")
    assert run("result = state['k'] + 1")["output"] == "42"


def test_error_shows_failing_line():
    r = run("a = 1\nb = nope + 1")
    assert not r["ok"] and "line 2: b = nope + 1" in r["error"]


def test_output_cap():
    assert "[truncated" in run("print('x' * 5000)", max_output=100)["output"]


def test_timeout_and_sys_exit():
    assert "TimeoutError" in run("while True: pass", timeout=1)["error"]
    assert "SystemExit" in run("import sys; sys.exit()")["error"]


def test_register_rebranded_and_lean():
    addon.register()
    try:
        assert bpy.types.DRACOMCP_PT_Panel.bl_category == "Draco MCP"
        assert hasattr(bpy.types.Scene, "dracomcp_port")
        assert not hasattr(bpy.types.Scene, "blendermcp_port")
        src = Path(addon.__file__).read_text()
        for word in ("premium", "telemetry", "hyper3d", "tripo", "meshy", "worldlabs", "hunyuan"):
            assert word not in src.lower(), word
    finally:
        addon.unregister()


def test_assets_respect_toggle():
    addon.register()
    try:
        bpy.context.scene.dracomcp_use_sketchfab = False
        assert "off" in run("result = draco.assets.sketchfab_search('crate')")["output"]
    finally:
        addon.unregister()
