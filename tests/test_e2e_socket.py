"""End to end: MCP tools -> TCP socket -> addon server inside Blender -> back.

Blender without a UI never runs bpy.app.timers, so the test pumps the addon's
command queue on the main thread itself, which is what the timer does.
"""

import sys
import threading
import time
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")
pytest.importorskip("requests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon"))
import draco_blender as addon  # noqa: E402

from draco_blender_mcp import connection, server  # noqa: E402

PORT = 19876


def test_execute_and_search_over_socket(monkeypatch):
    monkeypatch.setenv("BLENDER_PORT", str(PORT))
    monkeypatch.setattr(connection, "_connection", None)
    srv = addon.DracoMCPServer(port=PORT)

    class _App:  # pretend there is a UI just for start(); the test pumps the queue itself
        background = False
        timers = type("T", (), {"is_registered": staticmethod(lambda f: True)})

    class _Bpy:
        app = _App

        def __getattr__(self, name):
            return getattr(bpy, name)

    with monkeypatch.context() as m:
        m.setattr(addon, "bpy", _Bpy())
        srv.start()
    assert srv.running
    results = {}

    def client():
        results["exec"] = server.execute("bpy.ops.mesh.primitive_cube_add(); print(draco.scene.stats()['tris'])")
        results["search"] = server.search("bpy.ops.mesh.primitive_cube_add")
        results["err"] = server.execute("1/0")

    t = threading.Thread(target=client)
    t.start()
    deadline = time.time() + 30
    while t.is_alive() and time.time() < deadline:
        srv._drain_command_queue()
        time.sleep(0.01)
    srv.stop()
    connection.get_connection().disconnect() if connection._connection else None

    assert results["exec"][0].text.splitlines()[0].isdigit() and "Δ +1 objects" in results["exec"][0].text
    assert results["search"].startswith("[bpy]") and "size" in results["search"]
    assert "ZeroDivisionError" in results["err"][0].text
