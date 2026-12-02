"""Image-to-3D with whichever free local generator you run (HTTP server or command line), as a background job."""

import json
import os
import sys
import tempfile

import bpy

from . import jobs
from ._runtime import quiet

# Presets. Any other tool: draco.gen.use("name", kind="command", command=[...]) with {image}, {out}, {outdir}, {front}...
PRESETS = {
    # Hunyuan3D-2 / 2.1 (and its Mac port): `python api_server.py --port 8080`, POST /generate returns a GLB
    "hunyuan3d": {"kind": "http", "url": "http://127.0.0.1:8080/generate", "ext": "glb",
                  "payload": {"texture": True, "remove_background": True}},
}

MESH_EXT = (".glb", ".gltf", ".obj", ".ply", ".stl", ".fbx")

_RUNNER = r'''
import base64, glob, json, os, subprocess, sys, traceback, urllib.request
cfg = json.load(open(sys.argv[1]))
out = cfg["fields"]["out"]
try:
    if cfg["kind"] == "command":
        argv = [a.format(**cfg["fields"]) for a in cfg["command"]]
        print("running", " ".join(argv), flush=True)
        subprocess.run(argv, check=True, cwd=cfg.get("cwd") or None)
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
    return "\n".join(f"{'*' if n == cfg['active'] else ' '} {n}: {g['kind']} {g.get('url') or ' '.join(g.get('command', []))}"
                     for n, g in cfg["generators"].items())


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
    name = name or os.path.splitext(os.path.basename(image))[0]
    job_name = f"gen_{name}_{len(jobs.JOBS) + 1}"
    folder = tempfile.mkdtemp(prefix=f"draco_{job_name}_")
    outdir = os.path.join(folder, "out")
    os.makedirs(outdir)
    fields = {"image": image, "out": os.path.join(outdir, f"{name}.{gen.get('ext', 'glb')}"), "outdir": outdir, **views}
    run = {**gen, "fields": fields, "views": views, "out_json": os.path.join(folder, "out.json"), "mesh_ext": MESH_EXT}
    with open(os.path.join(folder, "job.json"), "w") as f:
        json.dump(run, f)
    with open(os.path.join(folder, "runner.py"), "w") as f:
        f.write(_RUNNER)
    job = jobs._spawn([sys.executable, os.path.join(folder, "runner.py"), os.path.join(folder, "job.json")], job_name, folder)
    _PENDING[job_name] = name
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
            bpy.ops.import_scene.fbx(filepath=path)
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
        label = _PENDING.pop(jn)
        try:
            path = j.result()
        except RuntimeError as e:
            lines.append(f"{label}: failed: {str(e).splitlines()[0]}")
            continue
        new = _import(path)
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
