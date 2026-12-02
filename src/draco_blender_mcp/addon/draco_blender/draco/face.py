"""Faces on shape keys: eyes and a mouth added to the head, blinks, look-at, expressions and mouth shapes (visemes)."""

import json

import bmesh
import numpy as np

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import mat, shape

PARTS = ("EyeL", "EyeR", "PupilL", "PupilR", "Mouth")
KEYS = ("Blink_L", "Blink_R", "Look_Left", "Look_Right", "Look_Up", "Look_Down",
        "Mouth_Open", "Mouth_Wide", "Mouth_Round", "Smile", "Frown")
EXPRESSIONS = {
    "neutral": {},
    "happy": {"Smile": 1.0, "Blink_L": 0.25, "Blink_R": 0.25},
    "sad": {"Frown": 1.0, "Look_Down": 0.4},
    "surprised": {"Mouth_Round": 0.8, "Mouth_Open": 0.5},
    "angry": {"Frown": 0.6, "Mouth_Wide": 0.5, "Blink_L": 0.3, "Blink_R": 0.3},
}


def _obj(obj):
    return bpy.data.objects[obj] if isinstance(obj, str) else obj


def _head_box(obj, mw):
    """World bounds of the head: the Head bone's vertex group if rigged, else the top 13% of the mesh."""
    ws = [mw @ v.co for v in obj.data.vertices]
    g = obj.vertex_groups.get("mixamorig:Head")
    pts = []
    if g is not None:
        pts = [ws[v.index] for v in obj.data.vertices if any(x.group == g.index and x.weight > 0.5 for x in v.groups)]
    if not pts:
        top = max(p.z for p in ws)
        cut = top - 0.13 * (top - min(p.z for p in ws))
        pts = [p for p in ws if p.z >= cut]
    return (Vector([min(p[k] for p in pts) for k in range(3)]), Vector([max(p[k] for p in pts) for k in range(3)]))


def setup(obj, eye_size=None):
    """Add eyes (white + pupil) and a mouth on the front of the head (facing -Y), skinned to the Head bone if rigged,
    with shape keys Blink_L/R, Look_Left/Right/Up/Down, Mouth_Open/Wide/Round, Smile, Frown."""
    obj = _obj(obj)
    if obj.get("draco_face"):
        return f"{obj.name}: face already set up"
    if obj.data.shape_keys is not None:
        raise ValueError(f"{obj.name} already has shape keys; run draco.face.setup first, then add other keys")
    bpy.context.view_layer.update()
    mw = obj.matrix_world.copy()
    lo, hi = _head_box(obj, mw)
    hw, hh = hi.x - lo.x, hi.z - lo.z
    cx = (lo.x + hi.x) / 2
    tree = BVHTree.FromPolygons([mw @ v.co for v in obj.data.vertices], [p.vertices for p in obj.data.polygons])

    def front(x, z):  # surface point seen from the front
        hit = tree.ray_cast(Vector((x, lo.y - 10 * hh, z)), Vector((0, 1, 0)))[0]
        return hit.y if hit is not None else lo.y

    e = eye_size or 0.16 * hw
    d = 0.15 * e
    ez, mz = lo.z + 0.58 * hh, lo.z + 0.25 * hh
    inv = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    deform = bm.verts.layers.deform.verify()
    head_g = obj.vertex_groups.get("mixamorig:Head")
    parts = {}

    def box(name, size, at, cuts=0):
        start = len(bm.verts)  # bmesh appends new verts, so everything past `start` is this part
        bmesh.ops.create_cube(bm, size=1.0, matrix=inv @ Matrix.LocRotScale(at, None, Vector(size)))
        bm.verts.ensure_lookup_table()
        if cuts:  # extra columns along X so the mouth can curve into a smile
            edges = {ed for v in bm.verts[start:] for ed in v.link_edges
                     if abs((ed.verts[0].co - ed.verts[1].co).normalized().x) > 0.9}
            bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=cuts, use_grid_fill=True)
            bm.verts.ensure_lookup_table()
        new = bm.verts[start:]
        if head_g is not None:
            for v in new:
                v[deform].clear()
                v[deform][head_g.index] = 1.0
        parts[name] = list(range(start, len(bm.verts)))

    for side, s in (("L", 1), ("R", -1)):
        x = cx + s * 0.22 * hw
        y = front(x, ez)
        box(f"Eye{side}", (e, d, e), Vector((x, y - d * 0.4, ez)))
        box(f"Pupil{side}", (0.45 * e, d, 0.45 * e), Vector((x, y - d * 0.75, ez)))
    my = front(cx, mz)
    box("Mouth", (0.38 * hw, d, 0.07 * hh), Vector((cx, my - d * 0.4, mz)), cuts=3)
    old_faces = len(obj.data.polygons)
    idx = parts
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    for k in PARTS:  # remember which verts are which, as vertex groups (exports harmlessly)
        g = obj.vertex_groups.get(f"DracoFace_{k}") or obj.vertex_groups.new(name=f"DracoFace_{k}")
        g.add(idx[k], 1.0, "REPLACE")
    # colour: palette cells on palette objects, two small materials otherwise
    pal = bpy.data.materials.get("M_Palette")
    owner = {i: k for k in PARTS for i in idx[k]}
    faces = {k: [] for k in PARTS}
    for p in obj.data.polygons[old_faces:]:
        faces[owner[p.vertices[0]]].append(p.index)
    if pal is not None and list(obj.data.materials) == [pal]:
        mat.paint(obj, "white", faces["EyeL"] + faces["EyeR"])
        mat.paint(obj, "dark", faces["PupilL"] + faces["PupilR"] + faces["Mouth"])
    else:
        for color, keys in (((0.9, 0.9, 0.88), ("EyeL", "EyeR")), ((0.03, 0.03, 0.03), ("PupilL", "PupilR", "Mouth"))):
            m = mat.pbr(f"M_Face_{'White' if keys[0] == 'EyeL' else 'Dark'}", color)
            obj.data.materials.append(m)
            for f in (f for k in keys for f in faces[k]):
                obj.data.polygons[f].material_index = len(obj.data.materials) - 1
    _keys(obj, idx)
    obj["draco_face"] = json.dumps({"eye": e, "head": [list(lo), list(hi)]})
    return (f"{obj.name}: eyes and mouth added ({sum(len(v) for v in idx.values())} verts), "
            f"shape keys {', '.join(KEYS)}")


def _keys(obj, idx):
    co = np.array([v.co[:] for v in obj.data.vertices])  # local space; the face is built facing -Y, Z up
    to_local = obj.matrix_world.to_3x3().inverted()
    world_x, world_z = np.array(to_local @ Vector((1, 0, 0))), np.array(to_local @ Vector((0, 0, 1)))
    ids = {k: np.array(v) for k, v in idx.items()}
    centre = {k: co[v].mean(axis=0) for k, v in ids.items()}
    e = np.ptp(co[ids["EyeL"]], axis=0).max()

    def squash(part_ids, c, axis, k):
        def fn(p):
            for i in part_ids:
                p[i] = c + (p[i] - c) - axis * (1 - k) * ((p[i] - c) @ axis)
            return p
        return fn

    for side in ("L", "R"):
        c = centre[f"Eye{side}"]
        shape.key(obj, f"Blink_{side}", squash(np.concatenate([ids[f"Eye{side}"], ids[f"Pupil{side}"]]), c,
                                               world_z / np.linalg.norm(world_z), 0.08))
    pupils = np.concatenate([ids["PupilL"], ids["PupilR"]])
    for name, vec in (("Look_Left", world_x), ("Look_Right", -world_x), ("Look_Up", world_z), ("Look_Down", -world_z)):
        def fn(p, vec=vec):
            p[pupils] += vec / np.linalg.norm(vec) * 0.25 * e
            return p
        shape.key(obj, name, fn)
    m, mc = ids["Mouth"], centre["Mouth"]
    ax, az = world_x / np.linalg.norm(world_x), world_z / np.linalg.norm(world_z)
    half = np.abs((co[m] - mc) @ ax).max()
    tall = np.abs((co[m] - mc) @ az).max()
    for name, (kx, kz) in (("Mouth_Open", (1.0, 3.0)), ("Mouth_Wide", (1.4, 0.7)), ("Mouth_Round", (0.55, 2.2))):
        def fn(p, kx=kx, kz=kz):
            r = p[m] - mc
            p[m] = mc + r + np.outer(r @ ax, ax) * (kx - 1) + np.outer(r @ az, az) * (kz - 1)
            return p
        shape.key(obj, name, fn)
    for name, sgn in (("Smile", 1), ("Frown", -1)):
        def fn(p, sgn=sgn):
            t = ((p[m] - mc) @ ax / half) ** 2
            p[m] += np.outer(sgn * t * 2.5 * tall, az)
            return p
        shape.key(obj, name, fn)


def expression(obj, name, weight=1.0, frame=None):
    """Set an expression (neutral, happy, sad, surprised, angry) on the face keys; frame= keys it."""
    obj = _obj(obj)
    if name not in EXPRESSIONS:
        raise ValueError(f"unknown expression {name!r}; one of {sorted(EXPRESSIONS)}")
    kb = obj.data.shape_keys.key_blocks
    for k in KEYS:
        if k.startswith(("Look_", "Blink_")) and k not in EXPRESSIONS[name]:
            continue  # eyes keep doing what they do unless the expression needs them
        kb[k].value = EXPRESSIONS[name].get(k, 0.0) * weight
        if frame is not None:
            kb[k].keyframe_insert("value", frame=frame)
    return f"{obj.name}: {name}" + (f" keyed at {frame}" if frame is not None else "")


def blink(obj, start=None, end=None, every=3.0, seed=0):
    """Key natural blinks (3 frames shut, every ~`every` seconds, jittered) over the scene range."""
    import random

    obj = _obj(obj)
    sc = bpy.context.scene
    start, end = start or sc.frame_start, end or sc.frame_end
    fps = sc.render.fps / sc.render.fps_base
    kb = obj.data.shape_keys.key_blocks
    rng = random.Random(seed)
    f, n = start + every * fps * rng.uniform(0.3, 1.0), 0
    for k in ("Blink_L", "Blink_R"):
        kb[k].value = 0.0
        kb[k].keyframe_insert("value", frame=start)
    while f + 4 < end:
        for k in ("Blink_L", "Blink_R"):
            for df, v in ((0, 0.0), (2, 1.0), (3, 1.0), (5, 0.0)):
                kb[k].value = v
                kb[k].keyframe_insert("value", frame=round(f) + df)
        n += 1
        f += every * fps * rng.uniform(0.7, 1.3)
    return f"{obj.name}: {n} blinks keyed, frames {start}-{end}"


def look_at(obj, target):
    """Drive the Look_* keys so the eyes follow `target` (an object, e.g. an empty or the camera)."""
    obj, target = _obj(obj), _obj(target)
    info = json.loads(obj["draco_face"])
    lo, hi = Vector(info["head"][0]), Vector(info["head"][1])
    hx, hz, hy = (lo.x + hi.x) / 2, lo.z + 0.58 * (hi.z - lo.z), lo.y
    # shortcut: the head position is fixed at setup, so a walking character's eyes aim slightly off; use the Head bone then
    kb = obj.data.shape_keys.key_blocks
    exprs = {"Look_Left": f"(tx - {hx:.4f})", "Look_Right": f"({hx:.4f} - tx)",
             "Look_Up": f"(tz - {hz:.4f})", "Look_Down": f"({hz:.4f} - tz)"}
    for k, num in exprs.items():
        kb[k].driver_remove("value")
        d = kb[k].driver_add("value").driver
        d.type = "SCRIPTED"
        for n, axis in (("tx", "LOC_X"), ("ty", "LOC_Y"), ("tz", "LOC_Z")):
            v = d.variables.new()
            v.name, v.type = n, "TRANSFORMS"
            v.targets[0].id = target
            v.targets[0].transform_type, v.targets[0].transform_space = axis, "WORLD_SPACE"
        d.expression = f"max(0, min(1, {num} / max(0.2, {hy:.4f} - ty)))"
    return f"{obj.name}: eyes follow {target.name}"


# Rhubarb Lip Sync mouth shapes (https://github.com/DanielSWolf/rhubarb-lip-sync) as face key weights
VISEMES = {
    "A": {}, "X": {},                                    # closed (M, B, P) / rest
    "B": {"Mouth_Open": 0.3, "Mouth_Wide": 0.3},         # most consonants
    "C": {"Mouth_Open": 0.6, "Mouth_Wide": 0.4},         # EH, AE
    "D": {"Mouth_Open": 1.0},                            # AA
    "E": {"Mouth_Open": 0.5, "Mouth_Round": 0.6},        # AO, ER
    "F": {"Mouth_Open": 0.2, "Mouth_Round": 1.0},        # UW, OW, W
    "G": {"Mouth_Open": 0.15, "Mouth_Wide": 0.5},        # F, V
    "H": {"Mouth_Open": 0.5},                            # L
}
MOUTH = ("Mouth_Open", "Mouth_Wide", "Mouth_Round")


def _rhubarb_cues(audio, exe):
    import subprocess

    out = subprocess.run([exe, "-f", "tsv", "--machineReadable", audio], capture_output=True, text=True, check=True).stdout
    return [(float(t), shape.strip()) for t, shape in (line.split("\t") for line in out.splitlines() if "\t" in line)]


def _loudness_cues(audio, fps):
    """Mouth opening from loudness, one cue per frame (no tool needed; 16-bit PCM WAV)."""
    import wave

    with wave.open(audio) as w:
        n, ch, rate, width = w.getnframes(), w.getnchannels(), w.getframerate(), w.getsampwidth()
        if width != 2:
            raise ValueError("lipsync needs 16-bit PCM WAV without Rhubarb (or install rhubarb for any WAV/OGG)")
        x = np.frombuffer(w.readframes(n), dtype=np.int16).reshape(-1, ch).mean(axis=1) / 32768.0
    hop = rate / fps
    rms = np.array([np.sqrt(np.mean(x[int(i * hop):int((i + 1) * hop)] ** 2) + 1e-12) for i in range(int(len(x) / hop))])
    loud = np.clip((rms - 0.02) / max(np.percentile(rms, 95) - 0.02, 1e-6), 0, 1)
    return [(i / fps, float(v)) for i, v in enumerate(loud)]


def lipsync(obj, audio, start=1, rhubarb=None):
    """Key the mouth to a voice line (WAV): Rhubarb Lip Sync visemes when installed (PATH, rhubarb= or
    DRACO_RHUBARB), else mouth opening from loudness."""
    import os
    import shutil

    obj = _obj(obj)
    kb = obj.data.shape_keys.key_blocks
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    exe = rhubarb or os.environ.get("DRACO_RHUBARB") or shutil.which("rhubarb")
    if exe:
        cues = [(t, VISEMES.get(s, {})) for t, s in _rhubarb_cues(audio, exe)]
        how = "Rhubarb visemes"
    else:
        cues = [(t, {"Mouth_Open": v * 0.9, "Mouth_Wide": v * 0.2}) for t, v in _loudness_cues(audio, fps)]
        how = "loudness (install Rhubarb Lip Sync for real mouth shapes)"
    from .rig import _fcurves

    for fc in _fcurves(obj.data.shape_keys):  # redo: drop earlier mouth keys
        if any(f'"{k}"' in fc.data_path for k in MOUTH):
            fc.keyframe_points.clear()

    def key(vals, t):
        for k, v in zip(MOUTH, vals):
            kb[k].value = v
            kb[k].keyframe_insert("value", frame=start + t * fps)

    last, prev_t = None, None
    for t, w in cues:
        vals = tuple(round(w.get(k, 0.0), 2) for k in MOUTH)
        if vals == last:
            continue
        if last is not None and t - 1.5 / fps > prev_t:  # hold the previous shape until just before this one
            key(last, t - 1.5 / fps)
        key(vals, t)
        last, prev_t = vals, t
    end = start + (cues[-1][0] if cues else 0) * fps
    return f"{obj.name}: mouth keyed from {how}, frames {start}-{round(end)}"
