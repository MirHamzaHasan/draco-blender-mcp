"""Reference images (photos, concept art) placed in the scene to build against."""

import math
import os

import bpy
from mathutils import Vector

from . import scene

# view -> Euler rotation (degrees) that turns the image to face that view's camera
VIEWS = {
    "front": (90, 0, 0),     # seen from -Y
    "back": (90, 0, 180),    # seen from +Y
    "right": (90, 0, 90),    # seen from +X
    "left": (90, 0, -90),    # seen from -X
    "top": (0, 0, 0),        # seen from +Z
}
VIEWS["side"] = VIEWS["right"]


def load(path, view="front", height=2.0, opacity=0.5, name=None):
    """Put a reference image in the scene for view front/back/left/right/side/top/camera, height in metres, standing on the ground."""
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(path):
        raise FileNotFoundError(f"reference image not found: {path}")
    img = bpy.data.images.load(path, check_existing=True)
    w, h = img.size
    if not w or not h:
        raise ValueError(f"could not read image size: {path}")
    if view == "camera":
        cam = bpy.context.scene.camera
        if cam is None:
            raise ValueError("view='camera' needs a scene camera")
        bg = next((b for b in cam.data.background_images if b.image == img), None) or cam.data.background_images.new()
        bg.image, bg.alpha, bg.display_depth, bg.frame_method = img, opacity, "BACK", "FIT"
        cam.data.show_background_images = True
        return f"reference {img.name} ({w}x{h}) behind camera {cam.name}"
    if view not in VIEWS:
        raise ValueError(f"view must be one of {sorted(VIEWS) + ['camera']}, got {view!r}")
    o = bpy.data.objects.new(name or f"REF_{view}", None)
    scene.collection("References").objects.link(o)
    o.empty_display_type = "IMAGE"
    o.data = img
    o.empty_display_size = height * max(w, h) / h  # display size is the longer side
    # top view centres on the origin; the others stand on the ground, centred left-right
    o.empty_image_offset = (-0.5, -0.5) if view == "top" else (-0.5, 0.0)
    o.rotation_euler = [math.radians(a) for a in VIEWS[view]]
    o.use_empty_image_alpha = True
    o.color[3] = opacity
    o.empty_image_depth = "BACK"  # always behind the model
    o.show_empty_image_only_axis_aligned = True  # hidden in perspective views and snapshots
    o.hide_select = True
    o.hide_render = True
    o["draco_ref"] = view  # exports and later ref helpers find references by this
    return o


def _corners(o):
    """World corners of a reference image: bottom-left, bottom-right, top-right, top-left."""
    w, h = o.data.size
    k = o.empty_display_size / max(w, h)
    ox, oy = o.empty_image_offset
    return [o.matrix_world @ Vector(((ox + x) * w * k, (oy + y) * h * k, 0)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]


def _find(view=None):
    """The scene's reference for a view (any reference when view is None), or None."""
    bpy.context.view_layer.update()  # matrix_world is stale right after load or a move in the same script
    return next((o for o in bpy.context.scene.objects if "draco_ref" in o and view in (None, o["draco_ref"])), None)


def _plane(r):
    """Reference rectangle as (origin, U edge, V edge) numpy vectors."""
    import numpy as np

    c = [np.array(p) for p in _corners(r)]
    return c[0], c[1] - c[0], c[3] - c[0]


def _grid(r, res):
    w, h = r.data.size
    return max(2, round(res * w / h)), res


def _fill(m):
    """m plus every cell the border can't reach without crossing m (the inside of drawn outlines)."""
    import numpy as np

    out = np.zeros_like(m)
    out[0], out[-1], out[:, 0], out[:, -1] = ~m[0], ~m[-1], ~m[:, 0], ~m[:, -1]
    for _ in range(m.size):
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        grown &= ~m
        if (grown == out).all():
            break
        out = grown
    return ~out


def _ref_mask(r, res):
    """Foreground of the reference image on a res-tall grid: alpha if it has any, else 'differs from the border colour';
    a line sketch counts as the shape its outline encloses."""
    import numpy as np

    img = r.data
    gw, gh = _grid(r, res)
    key = (img.filepath, img.size[0], img.size[1], gw, gh)
    if _MASKS.get(img.name, (None,))[0] == key:
        return _MASKS[img.name][1]
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    if px[..., 3].min() < 0.5:
        full = px[..., 3] > 0.5
    else:
        border = np.concatenate([px[0], px[-1], px[:, 0], px[:, -1]])[:, :3]
        full = np.abs(px[..., :3] - np.median(border, axis=0)).max(axis=2) > 0.12
    rows, cols = (np.arange(gh) * h // gh), (np.arange(gw) * w // gw)
    m = full[((np.arange(gh) + 0.5) * h / gh).astype(int)][:, ((np.arange(gw) + 0.5) * w / gw).astype(int)]
    # thin pen lines fall between sample points: pool them (any pixel in the cell) before filling the outline
    pooled = np.logical_or.reduceat(np.logical_or.reduceat(full, rows, axis=0), cols, axis=1)
    filled = _fill(pooled)
    if filled.sum() > 2 * pooled.sum():  # mostly enclosed space, little ink: a drawing, not a photo
        m = filled
    _MASKS[img.name] = (key, m)
    return m


_MASKS = {}


def _mesh_data(objects):
    """World-space vertices and triangle indices of the evaluated meshes, merged."""
    import numpy as np

    dg = bpy.context.evaluated_depsgraph_get()
    cos, tris, n = [], [], 0
    for o in objects:
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        me.calc_loop_triangles()
        co = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        t = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", t)
        m = np.array(e.matrix_world)
        cos.append(co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])
        tris.append(t.reshape(-1, 3) + n)
        n += len(me.vertices)
        e.to_mesh_clear()
    if not cos:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    return np.concatenate(cos), np.concatenate(tris)


def _raster(co, tris, plane, gw, gh):
    """Orthographic silhouette of triangles on the reference rectangle, as a (gh, gw) bool grid."""
    # shortcut: one Python iteration per triangle; fine for blockouts (~1k tris), decimate a copy for dense meshes
    import numpy as np

    o, u, v = plane
    d = co - o
    xy = np.stack([d @ u / (u @ u) * gw, d @ v / (v @ v) * gh], axis=1)
    m = np.zeros((gh, gw), dtype=bool)
    t = xy[tris]
    lo = np.floor(t.min(axis=1) - 0.5).astype(int).clip(0, [gw, gh])
    hi = np.ceil(t.max(axis=1) + 0.5).astype(int).clip(0, [gw, gh])
    for (a, b, c), (x0, y0), (x1, y1) in zip(t, lo, hi):
        if x1 <= x0 or y1 <= y0:
            continue
        py, px = np.mgrid[y0:y1, x0:x1] + 0.5
        w0 = (b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])
        w1 = (c[0] - b[0]) * (py - b[1]) - (c[1] - b[1]) * (px - b[0])
        w2 = (a[0] - c[0]) * (py - c[1]) - (a[1] - c[1]) * (px - c[0])
        m[y0:y1, x0:x1] |= ((w0 >= 0) & (w1 >= 0) & (w2 >= 0)) | ((w0 <= 0) & (w1 <= 0) & (w2 <= 0))
    return m


def _iou(a, b):
    union = (a | b).sum()
    return float((a & b).sum() / union) if union else 0.0


def _targets(objects):
    if objects is None:
        return [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get() and "draco_ref" not in o]
    return [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]


def score(view=None, objects=None, res=128):
    """Outline match (overlap %) between the model's silhouette and the reference image, plus which way it is off; no screenshot."""
    import numpy as np

    bpy.context.view_layer.update()
    refs = [r for r in bpy.context.scene.objects if "draco_ref" in r and view in (None, r["draco_ref"])]
    if not refs:
        return f"score failed: no {view + ' ' if view else ''}reference, add one with draco.ref.load"
    co, tris = _mesh_data(_targets(objects))
    lines = []
    for r in refs:
        gw, gh = _grid(r, res)
        want, got = _ref_mask(r, res), _raster(co, tris, _plane(r), gw, gh)
        line = f"outline match {_iou(want, got):.0%} ({r['draco_ref']})"
        if want.any() and got.any():
            hints = []
            for axis, (wide, narrow) in ((0, ("wide", "narrow")), (1, ("tall", "short"))):
                ws, gs = (np.nonzero(x.any(axis=axis))[0] for x in (want, got))
                k = (gs[-1] - gs[0] + 1) / (ws[-1] - ws[0] + 1) - 1
                if abs(k) >= 0.05:
                    hints.append(f"{abs(k):.0%} too {wide if k > 0 else narrow}")
            line += ": model " + ", ".join(hints) if hints else ""
        lines.append(line)
    return "\n".join(lines)


def _lattice_weights(t, n):
    """(V, n^3) trilinear weights of points t in [0,1]^3 for an n*n*n linear lattice (index = x + y*n + z*n*n)."""
    import numpy as np

    g = t.clip(0, 1) * (n - 1)
    i = np.minimum(np.floor(g).astype(int), n - 2)
    f = g - i
    W = np.zeros((len(t), n ** 3))
    rows = np.arange(len(t))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                np.add.at(W, (rows, (i[:, 0] + dx) + (i[:, 1] + dy) * n + (i[:, 2] + dz) * n * n), w)
    return W


def fit(objects=None, points=3, seconds=4.0, res=64):
    """Fit the model's proportions to the references with a lattice (topology unchanged); reports outline match before and after."""
    import time as _time

    import numpy as np

    start = _time.perf_counter()
    bpy.context.view_layer.update()
    refs = [r for r in bpy.context.scene.objects if "draco_ref" in r]
    if not refs:
        return "fit failed: no reference, add one with draco.ref.load"
    objs = _targets(objects)
    for o in objs:  # refit from scratch
        for m in [m for m in o.modifiers if m.type == "LATTICE" and m.name == "DracoFit"]:
            o.modifiers.remove(m)
    old = bpy.data.objects.get("DracoFit")
    if old is not None and old.type == "LATTICE":
        bpy.data.objects.remove(old)
    bpy.context.view_layer.update()
    co, tris = _mesh_data(objs)
    if not len(tris):
        return "fit failed: no mesh to fit"
    lo, hi = co.min(axis=0), co.max(axis=0)
    pad = np.maximum(hi - lo, 1e-3) * 0.01
    lo, hi = lo - pad, hi + pad
    size = hi - lo
    n = max(2, int(points))
    g = np.stack(np.meshgrid(*[np.linspace(0, 1, n)] * 3, indexing="ij"), axis=-1)  # [x][y][z]
    rest = lo + g.transpose(2, 1, 0, 3).reshape(-1, 3) * size  # flat, x fastest
    W = _lattice_weights((co - lo) / size, n)
    views = [(_ref_mask(r, res), _plane(r), *_grid(r, res)) for r in refs]

    def score_of(P):
        c = W @ P
        return sum(_iou(want, _raster(c, tris, pl, gw, gh)) for want, pl, gw, gh in views) / len(views)

    before = score_of(rest)
    # 1. scale and move the box so each silhouette spans what the references show
    t_lo, t_hi = [[] for _ in range(3)], [[] for _ in range(3)]
    for want, (o, u, v), gw, gh in views:
        if not want.any():
            continue
        cols, rows = np.nonzero(want.any(axis=0))[0], np.nonzero(want.any(axis=1))[0]
        for edge, (a, b), cells in ((u, (cols[0], cols[-1] + 1), gw), (v, (rows[0], rows[-1] + 1), gh)):
            ax = int(np.argmax(np.abs(edge)))
            ends = sorted((o + edge * a / cells)[ax:ax + 1].tolist() + (o + edge * b / cells)[ax:ax + 1].tolist())
            t_lo[ax].append(ends[0])
            t_hi[ax].append(ends[1])
    mlo, mhi = co.min(axis=0), co.max(axis=0)
    k = np.ones(3)
    off = np.zeros(3)
    for ax in range(3):
        if t_lo[ax] and mhi[ax] - mlo[ax] > 1e-6:
            k[ax] = (np.mean(t_hi[ax]) - np.mean(t_lo[ax])) / (mhi[ax] - mlo[ax])
            off[ax] = np.mean(t_lo[ax]) - mlo[ax] * k[ax]
    P = rest * k + off
    best = score_of(P)
    if best < before:
        P, best = rest.copy(), before
    # 2. nudge lattice points along the axes the references can see, halving the step when nothing helps
    axes = [ax for ax in range(3) if t_lo[ax]]
    step = 0.1 * size * k
    while (step[axes] > 0.002 * size[axes]).any() and _time.perf_counter() - start < seconds:
        improved = False
        for i in range(len(P)):
            for ax in axes:
                for s in (step[ax], -step[ax]):
                    P[i, ax] += s
                    sc = score_of(P)
                    if sc > best + 1e-9:
                        best, improved = sc, True
                        break
                    P[i, ax] -= s
            if _time.perf_counter() - start > seconds:
                break
        if not improved:
            step = step * 0.5
    # 3. write it as a real lattice + modifier so Blender shows the same shape
    lat = bpy.data.lattices.new("DracoFit")
    lat.points_u = lat.points_v = lat.points_w = n
    lat.interpolation_type_u = lat.interpolation_type_v = lat.interpolation_type_w = "KEY_LINEAR"
    lo_obj = bpy.data.objects.new("DracoFit", lat)
    scene.collection("References").objects.link(lo_obj)
    lo_obj.location = lo + size / 2
    lo_obj.scale = size / 2  # a new lattice spans -1..1
    for p, q in zip(lat.points, P):
        p.co_deform = (q - (lo + size / 2)) / (size / 2)
    lo_obj.hide_render = True
    for o in objs:
        m = o.modifiers.new("DracoFit", "LATTICE")
        m.object = lo_obj
    return (f"fit {len(objs)} object(s): outline match {before:.0%} -> {best:.0%} in {_time.perf_counter() - start:.1f}s "
            f"(lattice {n}x{n}x{n} 'DracoFit'; apply with draco.mesh.bake_modifiers)\n" + score())
