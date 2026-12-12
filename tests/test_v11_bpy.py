"""v1.1 in real Blender: 4.4-5.x compatibility (action slots, FBX importer, glTF compression, safe mode, colour)."""

import json
import struct
import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

S = addon.DracoMCPServer()

slotted = pytest.mark.skipif(bpy.app.version < (4, 4, 0), reason="slotted actions are Blender 4.4+")


def run(code, **kw):
    r = S.execute_code(code, **kw)
    assert r.get("ok"), r
    return r["output"]


@slotted
def test_borrowed_action_gets_a_slot_and_plays():
    # A clip keyed on one object, played on another: 4.4+ leaves no slot assigned (nothing moves), and
    # Action.fcurves, the old fallback for that case, is gone in 5.0.
    out = run("""
draco.scene.clear()
a = bpy.data.objects.new('SrcObj', None); b = bpy.data.objects.new('DstObj', None)
for o in (a, b): bpy.context.scene.collection.objects.link(o)
a.location = (0, 0, 0); a.keyframe_insert('location', frame=1)
a.location = (2, 0, 0); a.keyframe_insert('location', frame=10)
act = a.animation_data.action
_fcurves, _set_action, _get_action = draco.rig._fcurves, draco.rig._set_action, draco.rig._get_action
b.animation_data_create(); b.animation_data.action = act
print('unassigned', b.animation_data.action_slot is None, len(_fcurves(b)))
print(draco.clip.simplify(b, action=act).split(':')[0] != '')
_set_action(b, act)
bpy.context.scene.frame_set(10)
print('slot', b.animation_data.action_slot is not None, round(b.location.x, 3))
saved = _get_action(b); _set_action(b, None); _set_action(b, *saved)
print('restored', b.animation_data.action == act and b.animation_data.action_slot == saved[1])
""").splitlines()
    assert out[0] == "unassigned True 3", out  # reads the curves without crashing
    assert out[1] == "True", out
    assert out[2] == "slot True 2.0", out  # and the borrowed clip now moves the object
    assert out[3] == "restored True", out


@slotted
def test_sprite_sheet_with_another_rigs_action(tmp_path):
    png = tmp_path / "sheet.png"
    out = run(f"""
draco.scene.clear()
src = draco.make.character(seed=1, name='SM_Src'); draco.rig.humanoid(src); draco.rig.walk(bpy.data.objects['SK_Src'])
dst = draco.make.character(seed=2, name='SM_Dst'); draco.rig.humanoid(dst)
walk = bpy.data.objects['SK_Src'].animation_data.action
rig = bpy.data.objects['SK_Dst']
print(draco.render.sprite_sheet(rig, action=walk, frames=2, size=32, path={str(png)!r}, engine='workbench'))
print('after', rig.animation_data is None or rig.animation_data.action is None)
""").splitlines()
    assert png.exists() and out[1] == "after True", out


def test_import_fbx_falls_back_to_cpp_importer(tmp_path):
    fbx = tmp_path / "crate.fbx"
    out = run(f"""
draco.scene.clear(); c = draco.make.crate(seed=1); draco.export.unity_fbx({str(fbx)!r}, [c]); draco.scene.clear()
rt = draco._runtime
print('ops', rt.has_op(bpy.ops.import_scene.fbx), rt.has_op(bpy.ops.import_scene.no_such_op))
real = rt.has_op
rt.has_op = lambda op: False  # as if Blender removed the Python importer
try:
    rt.import_fbx({str(fbx)!r})
finally:
    rt.has_op = real
print('meshes', len([o for o in bpy.context.scene.objects if o.type == 'MESH']))
""").splitlines()
    assert out[0] == "ops True False", out
    assert out[1] == "meshes 1", out


def _glb_json(path):
    with open(path, "rb") as f:
        f.read(12)
        n, _ = struct.unpack("<II", f.read(8))
        return json.loads(f.read(n))


@pytest.mark.skipif(bpy.app.version < (5, 3, 0), reason="meshopt is 5.2+, KTX2 is 5.3+")
def test_glb_meshopt_and_ktx2(tmp_path):
    plain, packed = tmp_path / "plain.glb", tmp_path / "packed.glb"
    run(f"""
draco.scene.clear(); c = draco.make.crate(seed=1)
img = bpy.data.images.new('T_Test', 32, 32); img.generated_type = 'COLOR_GRID'
img.filepath_raw = {str(tmp_path / 't.png')!r}; img.file_format = 'PNG'; img.save()
m = c.active_material
tex = m.node_tree.nodes.new('ShaderNodeTexImage'); tex.image = img
bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
m.node_tree.links.new(tex.outputs[0], bsdf.inputs['Base Color'])
print(draco.export.glb({str(plain)!r}, [c]))
print(draco.export.glb({str(packed)!r}, [c], meshopt=True, ktx2=True))
""")
    assert not _glb_json(plain).get("extensionsUsed")
    used = _glb_json(packed)["extensionsUsed"]
    assert "EXT_meshopt_compression" in used and "KHR_texture_basisu" in used, used
    r = S.execute_code(f"draco.export.glb({str(tmp_path / 'x.glb')!r}, draco_compression=True, meshopt=True)")
    assert not r["ok"] and "pick one mesh compression" in r["error"], r


def test_safe_mode_keeps_the_operator_api(tmp_path):
    # After a safe-mode script, export operators are wrapped; the wrapper must still have poll() and get_rna_type().
    with addon.draco._runtime.safe([str(tmp_path)]):
        op = bpy.ops.export_scene.gltf
        assert callable(op.poll) and "export_format" in op.get_rna_type().properties
    op = bpy.ops.export_scene.gltf  # and after it, for every later script
    assert callable(op.poll) and "export_format" in op.get_rna_type().properties


def test_execute_reply_has_result_for_upstream_clients():
    r = S.execute_code("print('hello')")
    assert r["ok"] and r["result"] == r["output"] and r["output"].startswith("hello"), r


@pytest.mark.skipif(not hasattr(bpy.data, "colorspace"), reason="working colour space is Blender 5.0+")
def test_report_warns_about_non_rec709_working_space():
    out = run("""
draco.scene.clear(); draco.make.crate(seed=1)
cs = bpy.data.colorspace; keep = cs.working_space
print('default', 'colour space' in draco.check.report())
bpy.ops.wm.set_working_color_space(working_space='Linear Rec.2020', convert_colors=False)
try:
    print('rec2020', 'working colour space is Linear Rec.2020' in draco.check.report())
finally:
    bpy.ops.wm.set_working_color_space(working_space=keep, convert_colors=False)
""").splitlines()
    assert out[:2] == ["default False", "rec2020 True"], out
