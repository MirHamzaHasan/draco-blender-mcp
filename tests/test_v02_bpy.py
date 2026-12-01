"""v0.2 features in real Blender: change line, log filter, result summary, hints, saved scripts, new helpers."""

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
    return S.execute_code(code, **kw)


def fresh():
    run("draco.scene.clear()")


def test_change_line():
    fresh()
    r = run("for i in range(3): bpy.ops.mesh.primitive_cube_add(location=(i*2,0,0))")
    assert "Δ +3 objects" in r["output"] and "faces 0→18" in r["output"]
    assert "Δ" not in run("x = 1")["output"]


def test_noise_filtered():
    fresh()
    r = run("print('Info: Deleted 5 data-block(s)'); print('Warning: 1 × Draw window and swap: 1 ms'); print('kept')")
    assert r["output"].splitlines()[0] == "kept"


def test_big_result_is_summarised():
    r = run("result = list(range(5000))", max_output=400)
    assert r["output"].startswith("list of 5000 items, first 5: [0,1,2,3,4]")


def test_error_hint():
    fresh()
    r = run("bpy.data.objects['Nope']")
    assert 'hint: Nothing named "Nope"' in r["error"]


def test_saved_scripts(tmp_path, monkeypatch):
    from draco_blender.draco import scripts

    monkeypatch.setattr(scripts, "DIR", tmp_path)
    fresh()
    run('draco.scripts.save("rowof", "for i in range(n): bpy.ops.mesh.primitive_cube_add(location=(i*2,0,0))\\nresult = n", "row of cubes")')
    r = run('result = draco.scripts.run("rowof", n=4)')
    assert r["output"].startswith("4") and "+4 objects" in r["output"]
    assert run("result = draco.scripts.list()")["output"] == '["rowof: row of cubes"]'


def test_grid_scatter_collider_lightmap():
    fresh()
    r = run("""
bpy.ops.mesh.primitive_cube_add(size=1); c = bpy.context.object; c.name = "Crate"
g = draco.scene.grid(c, 2, 3, spacing=1.5)
s = draco.scene.scatter(g[0], 10, area=(20, 20), seed=1, min_distance=1)
col = draco.mesh.collider(g[0]); hull = draco.mesh.collider(g[1], kind="convex", prefix="UCX_")
print(len(g), len(s), col.name, hull.name, len(col.data.polygons))
print(draco.mesh.lightmap_uv(g[0]))
""")
    assert r["ok"], r
    assert "6 10 Crate_00_Collider UCX_Crate_01_00 6" in r["output"]
    assert "['UVMap', 'Lightmap']" in r["output"]


def test_from_folder(tmp_path):
    for nm in ("wood_basecolor", "wood_roughness", "wood_normal_gl"):
        img = bpy.data.images.new(nm, 4, 4)
        img.filepath_raw = str(tmp_path / f"{nm}.png"); img.file_format = "PNG"; img.save()
    r = run(f"print(draco.mat.from_folder(r'{tmp_path}', 'Wood'))")
    assert "Base Color=wood_basecolor.png" in r["output"] and "Roughness=wood_roughness.png" in r["output"]
    assert "Normal=wood_normal_gl.png" in r["output"]


def test_prefab_set_groups_lods(tmp_path):
    fresh()
    r = run(f"""
bpy.ops.mesh.primitive_uv_sphere_add(); o = bpy.context.object; o.name = "Rock"
draco.mesh.lod(o, ratios=(1, .5)); draco.mesh.collider(bpy.data.objects["Rock_LOD0"])
bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name = "Crate"
for line in draco.export.unity_prefab_set(r"{tmp_path}"): print(line)
""")
    assert r["ok"], r
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Crate.fbx", "Rock.fbx"]


def test_v021_live_findings(tmp_path):
    """From the first live v0.2 run on macOS: unwrap log leak, collider flagged, double-counted export."""
    fresh()
    r = run(f"""
bpy.ops.mesh.primitive_cube_add(size=1); c = bpy.context.object; c.name = "Crate"
draco.mesh.collider(c); print(draco.mesh.lightmap_uv(c))
print(draco.check.report())
for line in draco.export.unity_prefab_set(r"{tmp_path}"): print(line)
""")
    assert r["ok"], r
    out = r["output"]
    assert "Starting unwrap" not in out and "Packing Boxes" not in out
    assert "0 with issues" in out and "Collider: no UVs" not in out
    assert "(2 objects" in out


def test_v031_scatter_exports_one_prefab(tmp_path):
    """Live v0.3 run: scattered copies were flagged and exported as 12 separate FBX files."""
    fresh()
    r = run(f"""
bpy.ops.mesh.primitive_ico_sphere_add(radius=0.5, location=(3, 4, 0)); rock = bpy.context.object; rock.name = "SM_Rock"
draco.mesh.apply_transforms(rock)
draco.scene.scatter(rock, 6, area=(10, 10), seed=1)
draco.mesh.lod(rock, ratios=(1, 0.5)); draco.mesh.collider(bpy.data.objects["SM_Rock_LOD0"])
print(draco.check.report())
for l in draco.export.unity_prefab_set(r"{tmp_path}"): print(l)
print(tuple(round(v, 3) for v in bpy.data.objects["SM_Rock_LOD0"].location))
""")
    assert r["ok"], r
    assert "unapplied rot/scale" not in r["output"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["SM_Rock.fbx"]
    assert "linked copies left for Unity to place as prefab instances" in r["output"]
    assert "(3.0, 4.0, 0.0)" in r["output"]  # location restored after exporting at the origin


def test_v032_live_benchmark_findings():
    """Live benchmark on macOS: copies listed one by one, decimate ignored modifiers, n-gons left."""
    fresh()
    r = run("""
bpy.ops.mesh.primitive_cylinder_add(vertices=16); b = bpy.context.object; b.name = "SM_Barrel"
draco.scene.scatter(b, 5, seed=1)
print(draco.check.report())
bpy.ops.mesh.primitive_monkey_add(location=(5, 0, 0)); m = bpy.context.object; m.name = "SM_Statue"
m.modifiers.new("S", "SUBSURF").levels = 3
print(draco.check.fix(max_tris=1500))
print(draco.check.report(max_tris=1500))
print("statue", draco.scene.tris(m), "mods", len(m.modifiers))
""")
    assert r["ok"], r
    out = r["output"]
    assert "SM_Barrel (+5 copies): 2 n-gons" in out
    body = out.split("Δ")[0]
    assert body.count("SM_Barrel_s") == 0 and "Server thread" not in body
    assert "0 with issues" in out
    tris = int(out.split("statue ")[1].split()[0])
    assert tris <= 1500 and "mods 0" in out


def test_compact_api_on_real_bpy():
    from draco_blender_mcp.search import compact_api

    text = compact_api(S.bpy_api_lookup("bpy.ops.mesh.bevel"))
    assert text.startswith("bpy.ops.mesh.bevel(offset_type:enum='OFFSET'")
    assert "spread:float=0.1" in text and len(text) < 900


def test_v040_presets_and_house(tmp_path):
    import importlib.util
    fresh()
    kinds = ["brick", "roof_tiles", "wood", "plaster", "stone", "grass", "metal", "glass"]
    r = run("ms = [draco.mat.preset('P_' + k, k) for k in %r]; ms = [draco.mat.preset('P_' + k, k) for k in %r]\n"
            "result = (len(ms), len([m for m in bpy.data.materials if m.name.startswith('P_')]), "
            "sorted({n.type for n in bpy.data.materials['P_brick'].node_tree.nodes}))" % (kinds, kinds))
    assert "[8,8," in r["output"] and "TEX_BRICK" in r["output"] and "BUMP" in r["output"], r
    assert "kind must be one of" in str(run("draco.mat.preset('X', 'lava')"))
    spec = importlib.util.spec_from_file_location("house", Path(__file__).parents[1] / "bench" / "house.py")
    h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
    out = tmp_path / "SM_House.fbx"
    r = run(h.GEO + h.DRACO_MATS + h.ANIM + "print(draco.check.fix(max_tris=2000)); print(draco.check.report(max_tris=2000))\n"
            f"print(draco.export.unity_fbx({str(out)!r}, draco.scene.objects('SM_*', 'MESH'), animations=True))", timeout=120)
    assert "0 with issues" in r["output"] and out.exists(), r
    assert bpy.data.actions.get("Door_Open") and len(bpy.data.materials) >= 8
    bpy.context.scene.frame_set(30)
    assert abs(bpy.data.objects["SM_Door"].rotation_euler.z + 1.745) < 0.02  # -100 degrees, door open
