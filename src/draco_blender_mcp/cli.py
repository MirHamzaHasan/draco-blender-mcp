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


# Optional AI engines: Pixal3D (picture to 3D) and SkinTokens (auto-rig), both installed by AssetFurnace
# (github.com/Bingeljell/image-to-3dlab, Apache-2.0). Nothing is downloaded without a yes from the user.
AF_REPO_RAW = "https://raw.githubusercontent.com/Bingeljell/image-to-3dlab/main"
AI_PARTS = {  # name: (what it is, disk space measured on a Windows install)
    "app": ("AssetFurnace itself (Python and the scripts Draco runs)", 0.5),
    "pixal3d": ("Pixal3D: picture to textured 3D model, for draco.gen.use('assetfurnace')", 9.4),
    "autorig": ("SkinTokens: AI auto-rig for creatures and props, for draco.rig.auto()", 4.5),
}


def _af_home():
    return Path(os.environ.get("ASSETFURNACE_HOME") or Path.home() / "image-to-3dlab")


def _venv_python(root):
    return root / ".venv" / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")


def ai_status(home=None):
    """Which optional AI engines are set up: {'app': bool, 'pixal3d': bool, 'autorig': bool}."""
    home = Path(home or _af_home())
    build = home / "vendor" / "pixal3d-cpp" / "build"
    models = home / "vendor" / "pixal3d-cpp" / "models"
    skin = Path(os.environ.get("SKINTOKENS_HOME") or home / "vendor" / "SkinTokens")
    return {
        "app": _venv_python(home).is_file() and (home / "scripts" / "pixal3d_generate.py").is_file(),
        "pixal3d": any(build.glob("trellis-cli*")) and models.is_dir() and any(models.iterdir()),
        "autorig": _venv_python(skin).is_file() and (skin / "demo.py").is_file(),
    }


def setup_ai(only=None, yes=False, home=None, ask=input, run=None, say=print, interactive=None):
    """Set up Pixal3D and/or the auto-rig after asking. Returns True when everything asked for is ready."""
    import subprocess
    import sys

    run = run or subprocess.run
    home = Path(home or _af_home())
    want = ["pixal3d", "autorig"] if only in (None, "all") else [only]
    status = ai_status(home)
    say(f"AssetFurnace folder: {home}")
    for part in ["app", *want]:
        say(f"  {'ready      ' if status[part] else 'not set up '} {AI_PARTS[part][0]}")
    todo = [p for p in want if not status[p]]
    if not todo:
        say("Everything is set up.")
        return True
    steps = (["app"] if not status["app"] else []) + todo
    size = sum(AI_PARTS[p][1] for p in steps)
    say(f"Setting up {', '.join(steps)} downloads code and model weights, about {size:.1f} GB on disk, and needs an "
        "NVIDIA, AMD or Apple Silicon GPU to run (8 GB of graphics memory or more).")
    say("Pixal3D's and SkinTokens' code is MIT; the model weights come under their own licences, so check them "
        "before you sell what they make. AssetFurnace's anonymous install counts stay off (DO_NOT_TRACK=1).")
    if not yes:
        interactive = sys.stdin.isatty() if interactive is None else interactive
        if not interactive:
            say("Nothing downloaded: nobody here to answer. Ask the user, then run this again with --yes.")
            return False
        try:
            answer = ask("Set these up now? [y/N] ")
        except EOFError:  # Windows reports NUL as a terminal; no answer is a no
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            say("Nothing downloaded.")
            return False
    env = {**os.environ, "I3D_YES": "1", "DO_NOT_TRACK": "1", "I3D_NO_USAGE": "1", "I3D_DIR": str(home)}
    if not status["app"]:
        say("Installing AssetFurnace...")
        if platform.system() == "Windows":
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f"irm {AF_REPO_RAW}/install.ps1 | iex"]
        else:
            cmd = ["bash", "-c", f"curl -fsSL {AF_REPO_RAW}/install.sh | bash"]
        run(cmd, env=env, check=True)
    py = str(_venv_python(home))
    for part in todo:
        script = {"pixal3d": "bootstrap_pixal3d.py", "autorig": "bootstrap_autorig.py"}[part]
        say(f"Setting up {part}...")
        run([py, str(home / "scripts" / script), "--yes"], cwd=str(home), env=env, check=True)
    status = ai_status(home)
    missing = [p for p in want if not status[p]]
    say("Done: " + ("everything is set up." if not missing else f"still missing {', '.join(missing)}; see the output above."))
    return not missing
