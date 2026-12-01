import asyncio

from draco_blender_mcp import connection, server


def test_only_two_tools():
    tools = asyncio.run(server.mcp.list_tools())
    assert sorted(t.name for t in tools) == ["execute", "search"]
    assert "draco.export: unity_fbx" in server.mcp.instructions


def test_execute_formats_output_and_error(monkeypatch):
    monkeypatch.setattr(connection, "send", lambda t, p: {"ok": False, "output": "hi", "error": "NameError: x"})
    out = server.execute("print('hi'); x")
    assert out[0].text == "hi\nerror: NameError: x"


def test_execute_empty_is_ok(monkeypatch):
    monkeypatch.setattr(connection, "send", lambda t, p: {"ok": True, "output": ""})
    assert server.execute("pass")[0].text == "ok"


def test_build_addon_zip(tmp_path):
    import zipfile

    from draco_blender_mcp import cli

    out = tmp_path / "a.zip"
    cli.build_addon(str(out))
    names = zipfile.ZipFile(out).namelist()
    assert "draco_blender/__init__.py" in names
    assert "draco_blender/draco/export.py" in names
