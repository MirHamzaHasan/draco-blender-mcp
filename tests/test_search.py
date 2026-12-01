from draco_blender_mcp import search


def test_index_has_helpers_and_guides():
    kinds = {e["kind"] for e in search.index()}
    assert kinds == {"helper", "guide"}


def test_export_query_finds_unity_fbx():
    hits = search.search("export unity fbx")
    assert hits and hits[0].startswith("draco.export.unity_fbx(")


def test_lod_query():
    assert any("draco.mesh.lod(" in h for h in search.search("lod decimate"))


def test_bpy_detection():
    assert search.looks_like_bpy("bpy.ops.mesh.primitive_cube_add")
    assert search.looks_like_bpy("ShaderNodeTexImage")
    assert not search.looks_like_bpy("export unity")


def test_every_helper_has_a_summary():
    missing = [e["title"] for e in search.index() if e["kind"] == "helper" and not e["text"]]
    assert not missing, missing
