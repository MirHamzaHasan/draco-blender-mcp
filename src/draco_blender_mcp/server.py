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
import sys
import time

from mcp.server.fastmcp import FastMCP
from mcp.types import ImageContent, TextContent, ToolAnnotations

from . import connection, search as search_index

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("DracoBlenderMCP")

INSTRUCTIONS = """Draco Blender MCP drives the user's live Blender in Code Mode.
Do each task in ONE `execute`: a whole script that loops inside Blender and prints a short
summary. Scripts see bpy, mathutils, draco and `state` (dict kept between calls); set
`result = ...` to return a value. Every reply ends with a Δ line of what changed, so you
rarely need a call just to verify.

Helpers:
{cheats}

Skills - playbooks per section; load one with search(skill="name") when a task needs it:
{skills}

search("words") gives exact signatures; search("bpy.ops.x.y") reads the live API.
Find shader nodes by type, not name."""

mcp = FastMCP("draco-blender-mcp", instructions=INSTRUCTIONS.format(cheats=search_index.cheat_sheet(),
                                                                      skills=search_index.skills_list()))


STATS = os.path.expanduser("~/.draco-blender-mcp/stats.jsonl")


def _log(tool, sent, received, images=0):
    """Append one line per call so `draco-blender-mcp stats` can show real usage. Never fails a call."""
    if os.getenv("DRACO_MCP_NO_STATS"):
        return
    try:
        os.makedirs(os.path.dirname(STATS), exist_ok=True)
        with open(STATS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "tool": tool, "sent": sent,
                                "received": received, "images": images}) + "\n")
    except OSError:
        pass


@mcp.tool(annotations=ToolAnnotations(title="Search Draco helpers and the Blender API", readOnlyHint=True,
                                      idempotentHint=True, openWorldHint=False))
def search(query: str = "", skill: str = "", limit: int = 5) -> str:
    """Exact draco.* signatures and a related-skills hint for keywords; the live bpy API for a path
    ("bpy.ops.mesh.bevel") or type; or a whole section playbook with skill="unity-export"."""
    if skill:
        out = search_index.skill(skill)
        _log("search", len(skill), len(out))
        return out
    if search_index.looks_like_bpy(query):
        # A bpy path or type: answer with the live API only, compacted.
        try:
            parts = [search_index.compact_api(connection.send("bpy_api_lookup", {"query": query}))]
        except Exception as e:
            parts = [f"bpy lookup failed: {e}"]
    else:
        parts = search_index.search(query, limit=limit)
    out = "\n".join(parts) if parts else "No matches. Try other keywords, or a bpy path."
    _log("search", len(query), len(out))
    return out


_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def execute(code: str, max_output: int = 3000, timeout: int = 60, blender: str = "") -> list:
    """Run one whole script in Blender (bpy, mathutils, draco, state). Print a short summary
    or set `result`. Output is capped, ends with a Δ change line, one undo step per call.
    blender: another instance, by port or BLENDER_INSTANCES name; calls to different ones run in parallel."""
    try:
        port = connection.instance_port(blender)
        params = {"code": code, "max_output": max_output, "timeout": timeout}
        reply = connection.send("execute_code", params, port=port) if port else connection.send("execute_code", params)
    except Exception as e:
        _log("execute", len(code), len(str(e)))
        return [TextContent(type="text", text=f"error: {e}")]

    text = reply.get("output", "") or ""
    notes = connection.take_warnings()
    if notes:  # e.g. the addon in Blender is older than this server
        text = "\n".join(notes) + ("\n" + text if text else "")
    if reply.get("error"):
        text = (text + "\n" if text else "") + "error: " + reply["error"]
    elif not text:
        text = "ok"
    content = [TextContent(type="text", text=text)]
    images = reply.get("images", []) or []
    for path in images:
        try:
            with open(path, "rb") as f:
                mime = _MIME.get(os.path.splitext(path)[1].lower(), "image/png")
                content.append(ImageContent(type="image", data=base64.b64encode(f.read()).decode(), mimeType=mime))
            os.remove(path)
        except OSError as e:
            content.append(TextContent(type="text", text=f"(snapshot not readable: {e})"))
    _log("execute", len(code), len(text), len(images))
    return content


@mcp.tool(name="execute", description=execute.__doc__,
          annotations=ToolAnnotations(title="Run a script in Blender", readOnlyHint=False, destructiveHint=True,
                                      idempotentHint=False, openWorldHint=True))  # scripts may download assets
async def _execute_tool(code: str, max_output: int = 3000, timeout: int = 60, blender: str = "") -> list:
    import anyio

    return await anyio.to_thread.run_sync(lambda: execute(code, max_output, timeout, blender))


def main():
    from . import cli

    parser = argparse.ArgumentParser(prog="draco-blender-mcp", add_help=True)
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "build-addon", "install-addon", "stats", "graph", "batch", "setup-ai"])
    parser.add_argument("recipe", nargs="?", help="batch: fix-and-export, report, or a .py file (sees path, name, out, objects)")
    parser.add_argument("folder", nargs="?", help="batch: folder of models (.fbx .obj .glb .gltf .stl .ply .blend)")
    parser.add_argument("--blender", default=None, help="batch: Blender binary (default: $BLENDER, PATH, /Applications)")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--out", default=None, help="build-addon: output zip path; batch: output folder")
    parser.add_argument("--only", choices=["pixal3d", "autorig"], default=None, help="setup-ai: just one engine")
    parser.add_argument("--yes", action="store_true", help="setup-ai: the user already said yes, don't ask again")
    args, unknown = parser.parse_known_args()
    if unknown:
        logger.warning(f"Ignoring unrecognized arguments: {unknown}")

    if args.command == "batch":
        if not (args.recipe and args.folder):
            parser.error("batch needs a recipe and a folder: draco-blender-mcp batch fix-and-export ./models")
        for line in cli.batch(args.recipe, args.folder, args.out, args.blender):
            print(line, flush=True)
        return
    if args.command == "build-addon":
        print(cli.build_addon(args.out))
        return
    if args.command == "graph":
        from . import graph
        print(graph.dump(args.out or "draco_graph.json"), graph.stats())
        return
    if args.command == "stats":
        print(cli.stats(STATS))
        return
    if args.command == "setup-ai":
        sys.exit(0 if cli.setup_ai(only=args.only, yes=args.yes) else 1)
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
