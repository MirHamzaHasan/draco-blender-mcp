"""Draco Blender MCP: a Code Mode MCP server for Blender.

Two tools instead of dozens:
  search(query)  -> helper signatures, guide snippets, or live bpy API info
  execute(code)  -> runs Python inside Blender, returns only what it prints
"""

import argparse
import base64
import json
import logging
import os

from mcp.server.fastmcp import FastMCP
from mcp.types import ImageContent, TextContent

from . import connection, search as search_index

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("DracoBlenderMCP")

INSTRUCTIONS = """Draco Blender MCP drives the user's live Blender in Code Mode.

1. `search` first when unsure: it returns draco.* helper signatures, short guides, or (for
   bpy paths like "bpy.ops.mesh.primitive_cube_add" / type names like "ShaderNodeTexImage")
   the live API.
2. Then ONE `execute` per task: write a whole script, loop inside Blender, and print only
   a short summary. Scripts see bpy, mathutils, draco and `state` (dict kept between calls);
   set `result = ...` to return a value.
3. Look up shader nodes by type, not name. Before exporting game assets run
   draco.check.report(); draco.snap.viewport(512) attaches a screenshot only when needed."""

mcp = FastMCP("draco-blender-mcp", instructions=INSTRUCTIONS)


@mcp.tool()
def search(query: str, limit: int = 6) -> str:
    """Find draco.* helpers, guide snippets or bpy API details. Use keywords
    ("export unity", "decimate lod", "pbr material") or a bpy path/type name."""
    parts = search_index.search(query, limit=limit)
    if search_index.looks_like_bpy(query):
        try:
            api = connection.send("bpy_api_lookup", {"query": query})
            text = json.dumps(api, separators=(",", ":"))
            parts.insert(0, "[bpy] " + (text if len(text) <= 2500 else text[:2500] + " ..."))
        except Exception as e:
            parts.insert(0, f"[bpy] lookup failed: {e}")
    return "\n\n".join(parts) if parts else "No matches. Try other keywords, or a bpy path."


@mcp.tool()
def execute(code: str, max_output: int = 3000, timeout: int = 60) -> list:
    """Run Python in Blender (bpy, mathutils, draco, state available). Print a short
    summary or set `result`; output is capped at max_output chars. One undo step per call."""
    try:
        reply = connection.send(
            "execute_code",
            {"code": code, "max_output": max_output, "timeout": timeout},
        )
    except Exception as e:
        return [TextContent(type="text", text=f"error: {e}")]

    text = reply.get("output", "") or ""
    if reply.get("error"):
        text = (text + "\n" if text else "") + "error: " + reply["error"]
    elif not text:
        text = "ok"
    content = [TextContent(type="text", text=text)]
    for path in reply.get("images", []) or []:
        try:
            with open(path, "rb") as f:
                content.append(ImageContent(type="image", data=base64.b64encode(f.read()).decode(), mimeType="image/png"))
            os.remove(path)
        except OSError as e:
            content.append(TextContent(type="text", text=f"(snapshot not readable: {e})"))
    return content


def main():
    from . import cli

    parser = argparse.ArgumentParser(prog="draco-blender-mcp", add_help=True)
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "build-addon", "install-addon"])
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--out", default=None, help="build-addon: output zip path")
    args, unknown = parser.parse_known_args()
    if unknown:
        logger.warning(f"Ignoring unrecognized arguments: {unknown}")

    if args.command == "build-addon":
        print(cli.build_addon(args.out))
        return
    if args.command == "install-addon":
        for line in cli.install_addon():
            print(line)
        return

    if args.host or args.port:
        os.environ["BLENDER_HOST"] = args.host or os.getenv("BLENDER_HOST", connection.DEFAULT_HOST)
        if args.port:
            os.environ["BLENDER_PORT"] = str(args.port)
    mcp.run()


if __name__ == "__main__":
    main()
