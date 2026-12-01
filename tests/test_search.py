from draco_blender_mcp import search


def test_index_has_helpers_and_guides():
    kinds = {e["kind"] for e in search.index()}
    assert kinds == {"helper", "skill"}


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


def test_skill_playbook_and_fallback():
    body = search.skill("unity")
    assert body.startswith("# Unity export") and "Helpers in this skill:" in body
    assert search.skill("nope").startswith("Skills: ")


def test_related_hint_from_graph():
    out = search.search("prefab set export")
    assert any(l.strip().startswith("related → skills: unity-export") for l in out)


def test_graph_covers_every_helper():
    from draco_blender_mcp import graph
    g = graph.build()
    helpers = [n for n, k in g["nodes"].items() if k == "helper"]
    linked = {h for s, ts in g["edges"].items() if s.startswith("skill:") for h in ts}
    assert set(helpers) <= linked, set(helpers) - linked
