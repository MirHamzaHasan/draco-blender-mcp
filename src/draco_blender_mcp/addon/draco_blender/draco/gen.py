"""Image-to-3D with whichever free local generator you run (HTTP server or command line), as a background job."""

import json
import os
import sys
import tempfile

import bpy

from . import jobs
from ._runtime import import_fbx, quiet

# AssetFurnace (github.com/Bingeljell/image-to-3dlab, Apache-2.0) installs to ~/image-to-3dlab by default;
# set ASSETFURNACE_HOME if it lives elsewhere. Draco runs its Pixal3D script; the studio doesn't need to be open.
_AF = os.path.normpath(os.environ.get("ASSETFURNACE_HOME") or os.path.expanduser("~/image-to-3dlab"))
_AF_PY = os.path.join(_AF, ".venv", "Scripts", "python.exe") if os.name == "nt" else os.path.join(_AF, ".venv", "bin", "python")

# Pixal3D and SkinTokens are big downloads, so Draco never fetches them itself: the user says yes first.
SETUP = ("isn't set up ({what}). Ask the user whether to set it up: it downloads about {gb} GB of code and model "
         "weights. Only if they say yes, run in a terminal: draco-blender-mcp setup-ai --only {part} --yes "
         "(installed with uvx: uvx --python 3.12 --from git+https://github.com/MirHamzaHasan/draco-blender-mcp "
         "draco-blender-mcp setup-ai --only {part} --yes)")


def _af_ready():
    """AssetFurnace with Pixal3D built and its weights in place."""
    import glob

    pix = os.path.join(_AF, "vendor", "pixal3d-cpp")
    models = os.path.join(pix, "models")
    return (os.path.isfile(_AF_PY) and os.path.isfile(os.path.join(_AF, "scripts", "pixal3d_generate.py"))
            and bool(glob.glob(os.path.join(pix, "build", "trellis-cli*")))
            and os.path.isdir(models) and bool(os.listdir(models)))


# Presets. Any other tool: draco.gen.use("name", kind="command", command=[...]) with {image}, {out}, {outdir}, {front}...
# A list inside the command is optional: it is left out unless every {field} in it was given (e.g. a back view).
PRESETS = {
    # Hunyuan3D-2 / 2.1 (and its Mac port): `python api_server.py --port 8080`, POST /generate returns a GLB
    "hunyuan3d": {"kind": "http", "url": "http://127.0.0.1:8080/generate", "ext": "glb",
                  "payload": {"texture": True, "remove_background": True}},
    # AssetFurnace's Pixal3D: front picture, plus back/right/left views for its multi-view build
    "assetfurnace": {"kind": "command", "cwd": _AF, "ext": "glb",
                     "command": [_AF_PY, os.path.join(_AF, "scripts", "pixal3d_generate.py"), "{image}", "{out}",
                                 ["--back", "{back}"], ["--right", "{right}"], ["--left", "{left}"]]},
    # A game-ready hero in one job: Pixal3D, then AssetFurnace's Finish (its own clean-up to 22k faces, Pixel Match
    # paint from the pictures, normal bake, 2048 maps). Its Hunyuan repaint stage is Apple-only, so it is skipped.
    "assetfurnace_hero": {"kind": "command", "cwd": _AF, "ext": "glb", "steps": [
        {"cwd": _AF, "command": [_AF_PY, os.path.join(_AF, "scripts", "pixal3d_generate.py"), "{image}",
                                 "{outdir}/raw.glb", ["--back", "{back}"], ["--right", "{right}"], ["--left", "{left}"]]},
        {"cwd": _AF, "command": [_AF_PY, os.path.join(_AF, "scripts", "retopo_repaint.py"), "{outdir}/raw.glb", "{image}",
                                 "{out}", "--views", "{outdir}/raw.svviews", "--native-dump", "{outdir}/raw.post.bin",
                                 "--faces", "22000", "--texture-size", "2048", "--skip-paint",
                                 ["--blender", "{blender}"]]}]},
}

def _blender_exe():
    """A Blender that other programs may launch: AssetFurnace's Finish bakes in a background Blender. A Microsoft
    Store install (WindowsApps) refuses to be started by anything but Windows itself (WinError 5), and inside Blender
    it is the one on PATH, so prefer ASSETFURNACE_BLENDER, then a regular install, then any other on PATH."""
    import glob, shutil
    found = [os.environ.get("ASSETFURNACE_BLENDER") or ""]
    if os.name == "nt":
        found += sorted(glob.glob(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                                               "Blender Foundation", "Blender *", "blender.exe")), reverse=True)
    found += [shutil.which("blender") or ""]
    return next((f for f in found if f and os.path.isfile(f) and "WindowsApps" not in f), None)


MESH_EXT = (".glb", ".gltf", ".obj", ".ply", ".stl", ".fbx")

_RUNNER = r'''
import base64, glob, json, os, subprocess, sys, traceback, urllib.request
cfg = json.load(open(sys.argv[1]))
out = cfg["fields"]["out"]
try:
    if cfg["kind"] == "command":
        for step in cfg.get("steps") or [{"command": cfg["command"], "cwd": cfg.get("cwd")}]:
            argv = []
            for a in step["command"]:
                if isinstance(a, list):  # optional group: only when all its fields were given
                    try:
                        argv += [x.format(**cfg["fields"]) for x in a]
                    except KeyError:
                        pass
                else:
                    argv.append(a.format(**cfg["fields"]))
            print("running", " ".join(argv), flush=True)
            done = subprocess.run(argv, cwd=step.get("cwd") or None)
            if done.returncode and step.get("optional"):  # e.g. bone names: the rig is still good without them
                print("optional step failed, going on", flush=True)
            elif done.returncode:
                raise subprocess.CalledProcessError(done.returncode, argv)
        if not os.path.exists(out):  # tools that write into an output folder
            found = [p for p in glob.glob(os.path.join(cfg["fields"]["outdir"], "**", "*"), recursive=True)
                     if p.lower().endswith(tuple(cfg["mesh_ext"]))]
            if found:
                out = max(found, key=os.path.getmtime)
    else:
        b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
        body = dict(cfg.get("payload") or {})
        body[cfg.get("image_field", "image")] = b64(cfg["fields"]["image"])
        if cfg.get("views"):
            body[cfg.get("views_field", "views")] = {v: b64(p) for v, p in cfg["views"].items()}
        print("POST", cfg["url"], flush=True)
        req = urllib.request.Request(cfg["url"], data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=cfg.get("timeout", 3600)) as r:
            data = r.read()
        if data[:1] in (b"{", b"["):
            raise RuntimeError("server answered JSON, not a model: " + data[:300].decode(errors="replace"))
        open(out, "wb").write(data)
    if not os.path.exists(out) or not os.path.getsize(out):
        raise RuntimeError("the generator wrote no model (expected " + out + ")")
    json.dump({"ok": True, "result": out}, open(cfg["out_json"], "w"))
except BaseException:
    json.dump({"ok": False, "error": traceback.format_exc(limit=2)}, open(cfg["out_json"], "w"))
'''

_PENDING = {}  # job name -> object name to give the result


def _config_path():
    return os.environ.get("DRACO_GEN_CONFIG") or os.path.expanduser("~/.draco-blender-mcp/generators.json")


def _config():
    try:
        with open(_config_path()) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.setdefault("active", "hunyuan3d")
    cfg["generators"] = {**PRESETS, **cfg.get("generators", {})}
    return cfg


def use(name, **settings):
    """Pick the image-to-3D generator (saved for next time); new ones: kind='http', url=... or kind='command', command=[...]."""
    cfg = _config()
    gens = cfg["generators"]
    if settings:
        gens[name] = {**gens.get(name, {}), **settings}
    if name not in gens:
        raise ValueError(f"unknown generator {name!r}; known: {sorted(gens)}. Add it with settings, e.g. "
                         f"use('{name}', kind='command', command=['python', 'run.py', '{{image}}', '{{out}}'])")
    if gens[name].get("kind") not in ("http", "command"):
        raise ValueError("kind must be 'http' or 'command'")
    cfg["active"] = name
    path = _config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    saved = {"active": name, "generators": {k: v for k, v in gens.items() if PRESETS.get(k) != v}}
    with open(path, "w") as f:
        json.dump(saved, f, indent=2)
    return f"image-to-3D generator: {name} ({gens[name]['kind']})"


def generators():
    """Known generators, the active one marked with *."""
    cfg = _config()
    show = lambda a: "[" + " ".join(a) + "]" if isinstance(a, list) else a
    note = lambda n: "  (not set up: draco-blender-mcp setup-ai, after the user agrees)" \
        if n.startswith("assetfurnace") and not _af_ready() else ""
    steps = lambda g: " -> ".join(os.path.basename(st["command"][1]) for st in g["steps"]) + " (steps)"
    return "\n".join(f"{'*' if n == cfg['active'] else ' '} {n}: {g['kind']} "
                     f"{g.get('url') or (steps(g) if g.get('steps') else ' '.join(show(a) for a in g.get('command', [])))}"
                     f"{note(n)}" for n, g in cfg["generators"].items())


def image_to_3d(image=None, views=None, name=None, generator=None):
    """Send an image (or views={'front':..., 'side':...}) to the active generator as a background job; the model lands in the scene when done."""
    views = {k: os.path.abspath(os.path.expanduser(v)) for k, v in (views or {}).items()}
    image = os.path.abspath(os.path.expanduser(image)) if image else views.get("front") or next(iter(views.values()), None)
    if not image or not os.path.isfile(image):
        raise FileNotFoundError(f"image not found: {image}")
    cfg = _config()
    gname = generator or cfg["active"]
    gen = cfg["generators"].get(gname)
    if gen is None:
        raise ValueError(f"unknown generator {gname!r}; see draco.gen.generators()")
    if gname in ("assetfurnace", "assetfurnace_hero") and gen == PRESETS[gname] and not _af_ready():
        raise FileNotFoundError("Pixal3D " + SETUP.format(what=f"AssetFurnace in {_AF}", gb=10, part="pixal3d"))
    name = name or os.path.splitext(os.path.basename(image))[0]
    extra = {"blender": _blender_exe()} if _blender_exe() else {}
    return _start(f"gen_{name}", name, gen, {"image": image, **views, **extra}, views=views)


def _start(prefix, label, gen, fields, views=None, folder=None, land_as=None):
    """Run a generator config (one command, several `steps`, or an HTTP call) as a background job; its model lands
    by itself. land_as={'rig': source_name} lands it as an auto-rig result instead of a generated mesh."""
    job_name = f"{prefix}_{len(jobs.JOBS) + 1}"
    folder = folder or tempfile.mkdtemp(prefix=f"draco_{job_name}_")
    outdir = os.path.join(folder, "out")
    os.makedirs(outdir, exist_ok=True)
    fields = {"out": os.path.join(outdir, f"{label}.{gen.get('ext', 'glb')}"), "outdir": outdir, **fields}
    run = {**gen, "fields": fields, "views": views or {}, "out_json": os.path.join(folder, "out.json"),
           "mesh_ext": MESH_EXT}
    with open(os.path.join(folder, "job.json"), "w") as f:
        json.dump(run, f)
    with open(os.path.join(folder, "runner.py"), "w") as f:
        f.write(_RUNNER)
    job = jobs._spawn([sys.executable, os.path.join(folder, "runner.py"), os.path.join(folder, "job.json")], job_name, folder)
    _PENDING[job_name] = {"label": label, **(land_as or {})}
    if not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=2.0)
    return job


def _import(path):
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    with quiet():
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == ".obj":
            bpy.ops.wm.obj_import(filepath=path)
        elif ext == ".ply":
            bpy.ops.wm.ply_import(filepath=path)
        elif ext == ".stl":
            bpy.ops.wm.stl_import(filepath=path)
        elif ext == ".fbx":
            import_fbx(path)
        else:
            raise ValueError(f"can't import {ext} files")
    return [o for o in bpy.data.objects if o not in before]


def land(job=None):
    """Import finished generator results into the 'Generated' collection (runs by itself in Blender; call it in scripts/tests)."""
    from . import scene

    names = [job.name] if job is not None else list(_PENDING)
    lines = []
    for jn in names:
        j = jobs.JOBS[jn]
        if not j.done() or jn not in _PENDING:
            continue
        info = _PENDING.pop(jn)
        label = info["label"]
        try:
            path = j.result()
        except RuntimeError as e:
            lines.append(f"{label}: failed: {str(e).splitlines()[0]}")
            continue
        new = _import(path)
        if "rig" in info:
            lines.append(_land_rig(label, info["rig"], new, humanoid=info.get("humanoid", False)))
            continue
        meshes = [o for o in new if o.type == "MESH"]
        for i, o in enumerate(meshes):
            o.name = f"GEN_{label}" + (f"_{i + 1}" if len(meshes) > 1 else "")
        for o in new:
            if o.parent is None:
                scene.move_to(o, "Generated")
        tris = sum(scene.tris(o) for o in meshes)
        lines.append(f"{label}: {len(meshes)} mesh(es), {tris} tris in 'Generated' "
                     f"(next: draco.mesh.repair, remesh or scan_cleanup)")
    return "\n".join(lines) or "nothing finished yet"


def _land_rig(label, source, new, humanoid=False):
    from . import rig as _rig, scene

    arms = [o for o in new if o.type == "ARMATURE"]
    meshes = [o for o in new if o.type == "MESH"]
    if not arms:
        return f"{label}: the rigger returned no skeleton ({len(meshes)} mesh(es) imported)"
    rig = arms[0]
    rig.name = rig.data.name = f"RIG_{label}"
    # the glTF importer draws bones with an "Icosphere" mesh in a glTF_not_exported collection: not a part of the
    # model, and an exporter would ship it as a prop
    shapes = {pb.custom_shape.name for a in arms for pb in a.pose.bones if pb.custom_shape}
    new = [o for o in new if o.name not in shapes]
    meshes = [o for o in meshes if o.name not in shapes]
    for a in arms:
        for pb in a.pose.bones:
            pb.custom_shape = None
    for n in shapes:
        o = bpy.data.objects.get(n)
        if o is not None:
            me = o.data
            bpy.data.objects.remove(o)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    hidden = bpy.data.collections.get("glTF_not_exported")
    if hidden is not None and not hidden.all_objects:
        bpy.data.collections.remove(hidden)
    for i, o in enumerate(meshes):
        o.name = label + (f"_{i + 1}" if len(meshes) > 1 else "")
    person, note = _rig._as_humanoid(rig, meshes) if humanoid else (False, "")
    if person:
        rig.name = rig.data.name = f"SK_{label}"
    for o in new:  # skeleton and skinned meshes together
        scene.move_to(o, "Rigged")
    src = bpy.data.objects.get(source)
    if src is not None and src not in new:
        src.hide_set(True)
        src.hide_render = True
    weighted = sum(1 for o in meshes for v in o.data.vertices if v.groups)
    total = sum(len(o.data.vertices) for o in meshes) or 1
    head = (f"{label}: {rig.name} with {len(rig.data.bones)} bones, {len(meshes)} skinned mesh(es), "
            f"{weighted * 100 // total}% of vertices weighted, in 'Rigged'" + (f"; {source} hidden" if src is not None else ""))
    if person:
        return head + f"; {note} (Unity: Humanoid; draco.rig.walk/run/jump/idle and apply_action work on it)"
    return head + (f"; {note}" if note else "") + " (Unity: Generic; animate with keyframes or draco.rig.spring)"


def _poll():
    if not _PENDING:
        return None  # unregister
    try:
        if any(jobs.JOBS[n].done() for n in _PENDING):
            print(land())
    except Exception as e:  # never let a timer raise
        print(f"[draco.gen] {e}")
    return 2.0


def to_asset(obj, target_tris=5000, height=None, size=1024, lods=(1.0, 0.5, 0.25), collider="box", export=None):
    """Generated (or any dense) mesh to game asset in one call: clean, scale, decimate, UV, bake color+normal,
    LODs, collider, budget check; export='path.fbx' also writes the Unity FBX."""
    from . import check, export as _export, mesh

    src = bpy.data.objects[obj] if isinstance(obj, str) else obj
    if src.parent:  # glTF imports hang meshes under an empty
        bpy.context.view_layer.update()
        mw = src.matrix_world.copy()
        src.parent = None
        src.matrix_world = mw
    lines = [mesh.scan_cleanup(src, target_tris=target_tris, height=height, size=size,
                               name=src.name.removeprefix("GEN_"))]
    base = f"SM_{src.name.removeprefix('GEN_').removeprefix('SM_')}"
    low = bpy.data.objects[base]
    lines += mesh.lod(low, ratios=lods) if len(lods) > 1 else []
    objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name == base or o.name.startswith(base + "_LOD"))]
    if collider:
        objs.append(mesh.collider(low, kind=collider))
        lines.append(f"collider: {objs[-1].name} ({collider})")
    lines.append(check.report(objs, max_tris=target_tris, max_materials=1))
    if export:
        lines.append(_export.unity_fbx(export, objects=objs))
    return "\n".join(lines)
