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


class _FakeConn:
    host, port = "localhost", 9876

    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error

    def send_command(self, command_type, params=None):
        assert command_type == "get_addon_info"
        if self.error:
            raise Exception(self.error)
        return self.reply


def test_expected_protocol_comes_from_the_bundled_addon():
    src = (connection._ADDON_INIT).read_text(encoding="utf-8")
    assert f"ADDON_PROTOCOL_VERSION = {connection.expected_protocol()}" in src


def test_addon_version_check(monkeypatch):
    want = connection.expected_protocol()
    connection.take_warnings()
    connection._check_addon(_FakeConn({"protocol_version": want, "addon_version": [1, 0, 0]}))
    assert connection.take_warnings() == []  # same protocol: say nothing

    connection._check_addon(_FakeConn({"protocol_version": want - 1, "addon_version": [0, 9, 0]}))
    (note,) = connection.take_warnings()
    assert "addon 0.9.0" in note and f"expects protocol {want}" in note and "install-addon" in note

    connection._check_addon(_FakeConn({"protocol_version": want + 1, "addon_version": [9, 0, 0]}))
    (note,) = connection.take_warnings()
    assert "server is older" in note

    connection._check_addon(_FakeConn(error="Unknown command type: get_addon_info"))
    (note,) = connection.take_warnings()
    assert "old or non-Draco" in note

    connection._check_addon(_FakeConn(error="Connection reset"))  # transient: never blocks or warns
    assert connection.take_warnings() == []


def test_execute_shows_version_note_once(monkeypatch):
    monkeypatch.setattr(connection, "send", lambda t, p: {"ok": True, "output": "done"})
    connection._warnings.append("note: old addon")
    assert server.execute("pass")[0].text == "note: old addon\ndone"
    assert server.execute("pass")[0].text == "done"


def test_search_is_marked_read_only():
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    assert tools["search"].annotations.readOnlyHint is True
    assert tools["execute"].annotations.destructiveHint is True


def test_build_addon_zip(tmp_path):
    import zipfile

    from draco_blender_mcp import cli

    out = tmp_path / "a.zip"
    cli.build_addon(str(out))
    names = zipfile.ZipFile(out).namelist()
    assert "draco_blender/__init__.py" in names
    assert "draco_blender/draco/export.py" in names
