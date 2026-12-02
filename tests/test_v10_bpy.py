"""v1.0 pipeline in real Blender: headless batch."""

import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
pytest.importorskip("requests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

from draco_blender_mcp import cli  # noqa: E402

S = addon.DracoMCPServer()


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


def test_batch_fix_and_export_and_custom_recipe(tmp_path):
    src, out = tmp_path / "models", tmp_path / "out"
    (src / "sub").mkdir(parents=True)
    run(f"""
for i, k in enumerate(("crate", "rock")):
    draco.scene.clear(); o = getattr(draco.make, k)(seed=i); o.scale = (2, 2, 2)
    draco.export.unity_fbx({str(src)!r} + ("/sub" if i else "") + f"/{{k}}.fbx", [o])
""")
    (src / "broken.obj").write_text("v 0 0\nf 1 2 3\n")  # bad OBJ: Blender imports nothing or fails; either way no crash
    (src / "notes.txt").write_text("ignored")
    lines = []
    with pytest.raises(SystemExit) as e:
        for line in cli.batch("fix-and-export", src, out, blender=sys.executable):
            lines.append(line)
    text = "\n".join(lines)
    assert lines[0].startswith("3 files"), text
    assert any(l.startswith("ok   crate.fbx") and "-> crate.fbx" in l for l in lines), text
    assert any(l.startswith("ok   sub/rock.fbx") for l in lines), text
    assert e.value.code == 1 and "1 failed" in lines[-1], text  # the empty OBJ has no mesh to export
    assert (out / "crate.fbx").exists() and (out / "rock.fbx").exists()
    # fix() applied the 2x scale: the exported crate is twice the size with scale 1
    check = run(f"""
draco.scene.clear(); bpy.ops.import_scene.fbx(filepath={str(out / 'crate.fbx')!r})
o = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
print(tuple(round(s, 3) for s in o.scale), round(o.dimensions.z, 2))
""").splitlines()[-2]
    assert check.startswith("(1.0, 1.0, 1.0)") and float(check.split()[-1]) > 1.0, check
    recipe = tmp_path / "count.py"
    recipe.write_text("result = f'{len(objects)} meshes, first {objects[0].name}'\n")
    lines = list(cli.batch(str(recipe), src / "sub", out, blender=sys.executable))
    assert lines[1].startswith("ok   rock.fbx") and "1 meshes, first SM_Rock" in lines[1], lines
    assert lines[-1].startswith("done: 1 ok, 0 failed"), lines
