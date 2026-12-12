"""build-addon / install-addon commands."""

import os
import platform
import re
import shutil
import zipfile
from pathlib import Path

ADDON_SRC = Path(__file__).parent / "addon" / "draco_blender"


def build_addon(out=None) -> str:
    """Zip the addon package for Blender's Install from Disk."""
    out = Path(out or "draco_blender.zip").resolve()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ADDON_SRC.rglob("*.py"):
            z.write(f, Path("draco_blender") / f.relative_to(ADDON_SRC))
    return f"Built {out}. In Blender: Edit > Preferences > Add-ons > Install from Disk, then enable 'Draco Blender MCP'."


def _blender_config_roots():
    home = Path.home()
    system = platform.system()
    if system == "Darwin":
        return [home / "Library/Application Support/Blender"]
    if system == "Windows":
        return [Path(os.environ.get("APPDATA", home / "AppData/Roaming")) / "Blender Foundation/Blender"]
    return [home / ".config/blender"]


def install_addon():
    """Copy the addon into every installed Blender version's user addons folder."""
    lines = []
    for root in _blender_config_roots():
        if not root.is_dir():
            continue
        for ver in sorted(root.iterdir()):
            if not ver.is_dir() or not re.fullmatch(r"\d+\.\d+", ver.name):
                continue
            dest = ver / "scripts" / "addons" / "draco_blender"
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(ADDON_SRC, dest, ignore=shutil.ignore_patterns("__pycache__"))
            lines.append(f"Installed to {dest}")
    if not lines:
        lines.append("No Blender config folder found. Open Blender once, or use build-addon + Install from Disk.")
    else:
        lines.append("Restart Blender, then enable 'Draco Blender MCP' in Preferences > Add-ons.")
    return lines


def stats(path) -> str:
    """Summarise the per-call log the server writes (~/.draco-blender-mcp/stats.jsonl)."""
    import json
    import time

    if not os.path.exists(path):
        return "No calls logged yet. Use the server for a bit, then run this again."
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    if not rows:
        return "No calls logged yet."
    by_tool = {}
    for r in rows:
        t = by_tool.setdefault(r["tool"], [0, 0, 0, 0])
        t[0] += 1; t[1] += r["sent"]; t[2] += r["received"]; t[3] += r.get("images", 0)
    days = max(1, (rows[-1]["t"] - rows[0]["t"]) // 86400 + 1)
    lines = [f"{len(rows)} calls over {days} day(s), since {time.strftime('%Y-%m-%d', time.localtime(rows[0]['t']))}"]
    for tool, (n, sent, recv, imgs) in sorted(by_tool.items()):
        lines.append(f"  {tool:8s} {n:5d} calls  ~{sent // 4:,} tokens sent  ~{recv // 4:,} tokens back"
                     + (f"  {imgs} images" if imgs else "") + f"  (avg ~{(sent + recv) // 4 // n:,}/call)")
    total = sum(r["sent"] + r["received"] for r in rows) // 4
    lines.append(f"  total ~{total:,} tokens of tool traffic (chars / 4). Tool definitions add ~580 per request.")
    return "\n".join(lines)


# Runs inside background Blender (or a Python with the bpy module): one file at a time on an empty scene.
_BATCH_RUNNER = r'''
import json, os, sys, time, traceback
helpers, recipe, out, listfile = sys.argv[sys.argv.index("--") + 1:]
import bpy
sys.path.insert(0, helpers)
import draco
LOAD = {".fbx": lambda p: draco._runtime.import_fbx(p), ".obj": lambda p: bpy.ops.wm.obj_import(filepath=p),
        ".glb": lambda p: bpy.ops.import_scene.gltf(filepath=p), ".gltf": lambda p: bpy.ops.import_scene.gltf(filepath=p),
        ".stl": lambda p: bpy.ops.wm.stl_import(filepath=p), ".ply": lambda p: bpy.ops.wm.ply_import(filepath=p),
        ".blend": lambda p: bpy.ops.wm.open_mainfile(filepath=p)}
code = compile(open(recipe).read(), recipe, "exec")
for path in json.load(open(listfile)):
    t = time.time()
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        with draco._runtime.quiet():
            LOAD[os.path.splitext(path)[1].lower()](path)
        ns = {"bpy": bpy, "draco": draco, "os": os, "path": path, "out": out,
              "name": os.path.splitext(os.path.basename(path))[0], "result": None,
              "objects": [o for o in bpy.context.scene.objects if o.type == "MESH"]}
        exec(code, ns)
        print("DRACO_OK " + json.dumps([path, round(time.time() - t, 2), str(ns["result"] or "")]), flush=True)
    except BaseException as e:
        msg = traceback.format_exception_only(type(e), e)[-1].strip()
        print("DRACO_FAIL " + json.dumps([path, round(time.time() - t, 2), msg]), flush=True)
'''

RECIPES = {
    "fix-and-export": """
if not objects:
    raise ValueError("no meshes in the file")
fixed = draco.check.fix(objects)
draco.export.unity_fbx(os.path.join(out, name + ".fbx"), objects)
result = f"{sum(draco.scene.tris(o) for o in objects)} tris, {len(objects)} meshes -> {name}.fbx"
""",
    "report": """
result = draco.check.report(objects).replace("\\n", " | ")
""",
}
BATCH_EXTS = (".fbx", ".obj", ".glb", ".gltf", ".stl", ".ply", ".blend")


def _blender_cmd(blender=None):
    """How to run a Blender script headless: Blender's own binary, or a Python with the bpy module (CI)."""
    import subprocess
    import sys

    exe = blender or os.environ.get("BLENDER")
    if exe:
        return [exe] if "python" in Path(exe).name else [exe, "-b", "--factory-startup", "--python"]
    if subprocess.run([sys.executable, "-c", "import bpy"], capture_output=True).returncode == 0:
        return [sys.executable]
    for c in (shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender",
              r"C:\Program Files\Blender Foundation\Blender\blender.exe"):
        if c and Path(c).exists():
            return [c, "-b", "--factory-startup", "--python"]
    raise SystemExit("No Blender found: pass --blender /path/to/blender or set BLENDER")


def batch(recipe, folder, out=None, blender=None):
    """Run a recipe (built-in name or a .py file) on every model in a folder, headless. Yields report lines."""
    import json
    import subprocess
    import tempfile
    import time

    src = Path(folder).expanduser().resolve()
    files = sorted(str(p) for p in src.rglob("*") if p.suffix.lower() in BATCH_EXTS)
    if not files:
        raise SystemExit(f"No models ({', '.join(BATCH_EXTS)}) in {src}")
    out = Path(out or src / "draco_out").resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        runner, listfile = Path(tmp) / "runner.py", Path(tmp) / "files.json"
        runner.write_text(_BATCH_RUNNER)
        listfile.write_text(json.dumps(files))
        if recipe in RECIPES:
            (Path(tmp) / f"{recipe}.py").write_text(RECIPES[recipe])
            recipe = str(Path(tmp) / f"{recipe}.py")
        elif not Path(recipe).is_file():
            raise SystemExit(f"Unknown recipe {recipe!r}: use {', '.join(RECIPES)} or a .py file")
        cmd = _blender_cmd(blender) + [str(runner), "--", str(ADDON_SRC), str(Path(recipe).resolve()), str(out), str(listfile)]
        # shortcut: one Blender process for the whole folder; split the folder over several calls for parallelism
        t0, ok, failed = time.time(), 0, 0
        yield f"{len(files)} files -> {out}"
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as p:
            for line in p.stdout:
                for tag in ("DRACO_OK ", "DRACO_FAIL "):
                    if line.startswith(tag):
                        path, secs, msg = json.loads(line[len(tag):])
                        rel = os.path.relpath(path, src).replace(os.sep, "/")  # same report on every OS
                        if tag == "DRACO_OK ":
                            ok += 1
                            yield f"ok   {rel} ({secs}s) {msg}"
                        else:
                            failed += 1
                            yield f"FAIL {rel} ({secs}s) {msg}"
        missing = len(files) - ok - failed
        if missing:
            failed += missing
            yield f"Blender stopped with {missing} files left (exit code {p.returncode})"
        yield f"done: {ok} ok, {failed} failed in {time.time() - t0:.1f}s"
        if failed:
            raise SystemExit(1)
