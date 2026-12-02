"""One-line low-poly props for mobile games: house, tree, rock, crate, fence, vehicle, character.

Each returns one mesh object, origin at the bottom centre, coloured from the shared palette
(one material, a few hundred triangles at most). Same seed, same prop; change it for a variant.
"""

import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import mat


class _Builder:
    """Collect primitives in one bmesh, remembering a palette colour per face."""

    def __init__(self):
        self.bm = bmesh.new()
        self.colors = []

    def _tag(self, color):
        self.bm.faces.ensure_lookup_table()
        self.colors += [color] * (len(self.bm.faces) - len(self.colors))

    def box(self, size, loc, color, rot_z=0.0):
        m = Matrix.LocRotScale(Vector(loc), Matrix.Rotation(rot_z, 3, "Z").to_quaternion(), Vector(size))
        bmesh.ops.create_cube(self.bm, size=1.0, matrix=m)
        self._tag(color)

    def cyl(self, r1, r2, depth, loc, color, segments=8, axis="Z"):
        rot = {"Z": Matrix(), "X": Matrix.Rotation(math.pi / 2, 4, "Y"), "Y": Matrix.Rotation(math.pi / 2, 4, "X")}[axis]
        bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=True, segments=segments, radius1=r1, radius2=r2, depth=depth,
                              matrix=Matrix.Translation(Vector(loc)) @ rot)
        self._tag(color)

    def blob(self, radius, loc, color, squash=(1, 1, 1), subdiv=1, rng=None, noise=0.0):
        before = len(self.bm.verts)
        bmesh.ops.create_icosphere(self.bm, subdivisions=subdiv, radius=radius,
                                   matrix=Matrix.LocRotScale(Vector(loc), None, Vector(squash)))
        if rng and noise:
            self.bm.verts.ensure_lookup_table()
            for v in self.bm.verts[before:]:  # index order, so the same seed gives the same shape
                v.co += (v.co - Vector(loc)).normalized() * rng.uniform(-noise, noise) * radius
        self._tag(color)

    def prism(self, w, d, h, loc, color):
        """Gable roof: ridge along X."""
        x, y, z = loc
        vs = [self.bm.verts.new(c) for c in ((x - w / 2, y - d / 2, z), (x + w / 2, y - d / 2, z), (x + w / 2, y, z + h),
                                              (x - w / 2, y, z + h), (x - w / 2, y + d / 2, z), (x + w / 2, y + d / 2, z))]
        for f in ((0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 5, 2), (0, 4, 5, 1)):
            self.bm.faces.new([vs[i] for i in f])
        self._tag(color)

    def finish(self, name, palette=True):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        zmin = min(v.co.z for v in self.bm.verts)
        for v in self.bm.verts:  # origin at the bottom: sits on the ground
            v.co.z -= zmin
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        if palette:
            m = mat.palette()
            mat.assign(obj, m)
            cells = {c: mat._cell_uv(m, c) for c in set(self.colors)}
            mat._uv_faces(obj, [(i, cells[c]) for i, c in enumerate(self.colors)])
        return obj


def _rng(seed):
    return random.Random(seed)


def house(seed=0, name=None, palette=True):
    """Low-poly house: walls, gable roof, door, windows, chimney (~150 tris)."""
    r = _rng(seed)
    w, d, h = r.uniform(3.5, 5.5), r.uniform(3, 4.5), r.uniform(2.3, 3.0)
    wall = r.choice(["brick", "white", "sand", "light"])
    roof = r.choice(["roof", "dark_wood", "stone", "blue"])
    b = _Builder()
    b.box((w + 0.3, d + 0.3, 0.2), (0, 0, 0.1), "stone")
    b.box((w, d, h), (0, 0, 0.2 + h / 2), wall)
    b.prism(w + 0.5, d + 0.6, r.uniform(1.0, 1.6), (0, 0, 0.2 + h), roof)
    b.box((0.8, 0.08, 1.6), (r.uniform(-w / 4, w / 4), -d / 2 - 0.04, 1.0), "wood")
    for x in (-w / 2 + 0.7, w / 2 - 0.7):
        b.box((0.7, 0.08, 0.6), (x, -d / 2 - 0.04, 0.2 + h * 0.6), "sky")
    if r.random() < 0.7:
        b.box((0.45, 0.45, 1.3), (w / 4, d / 5, 0.2 + h + 0.9), "stone")
    return b.finish(name or f"SM_House_{seed}", palette)


def tree(seed=0, kind=None, name=None, palette=True):
    """Low-poly tree: kind 'round' or 'pine' (random if None)."""
    r = _rng(seed)
    kind = kind or r.choice(["round", "pine"])
    b = _Builder()
    th = r.uniform(0.9, 1.5)
    b.cyl(0.16, 0.11, th, (0, 0, th / 2), "wood", segments=6)
    if kind == "pine":
        z, rad = th * 0.6, r.uniform(1.0, 1.3)
        for i in range(3):
            b.cyl(rad, 0.0, 1.2, (0, 0, z + 0.6), "leaf", segments=7)
            z += 0.75
            rad *= 0.72
    else:
        for i in range(r.randint(1, 3)):
            b.blob(r.uniform(0.8, 1.1), (r.uniform(-0.3, 0.3), r.uniform(-0.3, 0.3), th + 0.6 + i * 0.35),
                   r.choice(["grass", "leaf"]), squash=(1, 1, 0.85), rng=r, noise=0.12)
    return b.finish(name or f"SM_Tree_{seed}", palette)


def rock(seed=0, size=1.0, name=None, palette=True):
    """Low-poly rock with random facets (~80 tris)."""
    r = _rng(seed)
    b = _Builder()
    b.blob(0.6 * size, (0, 0, 0.35 * size), r.choice(["stone", "light"]), subdiv=2,
           squash=(r.uniform(0.9, 1.4), r.uniform(0.8, 1.2), r.uniform(0.5, 0.8)), rng=r, noise=0.25)
    return b.finish(name or f"SM_Rock_{seed}", palette)


def crate(seed=0, size=1.0, name=None, palette=True):
    """Wooden crate with darker edge planks (~150 tris)."""
    r = _rng(seed)
    s = size * r.uniform(0.85, 1.15)
    b = _Builder()
    b.box((s, s, s), (0, 0, s / 2), "wood")
    t = s * 0.1
    for x in (-1, 1):
        for y in (-1, 1):
            b.box((t, t, s), (x * (s - t) / 2 * 1.02, y * (s - t) / 2 * 1.02, s / 2), "dark_wood")
    for z in (t / 2, s - t / 2):
        b.box((s * 1.02, t, t), (0, -(s - t) / 2 * 1.04, z), "dark_wood")
        b.box((s * 1.02, t, t), (0, (s - t) / 2 * 1.04, z), "dark_wood")
    return b.finish(name or f"SM_Crate_{seed}", palette)


def fence(length=4.0, seed=0, name=None, palette=True):
    """Fence section: posts every ~1 m and two rails, along X."""
    r = _rng(seed)
    color = r.choice(["wood", "white", "dark_wood"])
    n = max(2, round(length) + 1)
    b = _Builder()
    for i in range(n):
        x = -length / 2 + i * length / (n - 1)
        b.box((0.12, 0.12, 1.0), (x, 0, 0.5), color)
    for z in (0.35, 0.75):
        b.box((length, 0.06, 0.12), (0, 0.06, z), color)
    return b.finish(name or f"SM_Fence_{seed}", palette)


def vehicle(seed=0, name=None, palette=True):
    """Low-poly car: body, cabin, windows, four wheels, lights (~200 tris)."""
    r = _rng(seed)
    body = r.choice(["red", "blue", "yellow", "white", "orange", "purple"])
    L, W = r.uniform(3.6, 4.4), r.uniform(1.6, 1.9)
    b = _Builder()
    b.box((W, L, 0.6), (0, 0, 0.65), body)
    cab_l = L * r.uniform(0.45, 0.55)
    b.box((W * 0.9, cab_l, 0.55), (0, L * 0.05, 1.22), body)
    b.box((W * 0.92, cab_l * 0.8, 0.4), (0, L * 0.05, 1.22), "sky")
    for x in (-1, 1):
        for y in (-1, 1):
            b.cyl(0.36, 0.36, 0.28, (x * W / 2, y * L * 0.32, 0.36), "dark", segments=10, axis="X")
    for x in (-1, 1):
        b.box((0.3, 0.05, 0.15), (x * W * 0.32, -L / 2 - 0.02, 0.75), "yellow")
    return b.finish(name or f"SM_Vehicle_{seed}", palette)


def character(seed=0, height=1.8, name=None, palette=True):
    """Blocky low-poly humanoid in T-pose, facing -Y, ready for draco.rig.humanoid (~300 tris)."""
    r = _rng(seed)
    H = height
    shirt, pants = r.choice(["red", "blue", "orange", "purple", "grass", "yellow"]), r.choice(["blue", "dark", "wood", "stone"])
    b = _Builder()
    hip_w = 0.09 * H
    for x in (-hip_w, hip_w):
        b.box((0.11 * H, 0.12 * H, 0.23 * H), (x, 0, 0.385 * H), pants)   # thigh
        b.box((0.1 * H, 0.11 * H, 0.22 * H), (x, 0, 0.16 * H), pants)     # shin
        b.box((0.12 * H, 0.17 * H, 0.05 * H), (x, -0.025 * H, 0.025 * H), "dark")
    b.box((0.3 * H, 0.16 * H, 0.32 * H), (0, 0, 0.5 * H + 0.16 * H), shirt)
    b.box((0.08 * H, 0.08 * H, 0.06 * H), (0, 0, 0.84 * H), "skin")
    b.box((0.17 * H, 0.18 * H, 0.17 * H), (0, 0, 0.92 * H), "skin")
    b.box((0.18 * H, 0.19 * H, 0.05 * H), (0, 0.01 * H, 0.99 * H), r.choice(["dark_wood", "dark", "yellow", "orange"]))
    arm_len = 0.36 * H
    for s in (-1, 1):
        b.box((arm_len * 0.55, 0.08 * H, 0.08 * H), (s * (0.15 * H + arm_len * 0.275), 0, 0.8 * H), shirt)
        b.box((arm_len * 0.45, 0.07 * H, 0.07 * H), (s * (0.15 * H + arm_len * 0.775), 0, 0.8 * H), "skin")
    obj = b.finish(name or f"SM_Character_{seed}", palette)
    obj["draco_blocky"] = True  # rigid parts: draco.rig.humanoid skins each vertex to its nearest bone
    return obj


_KINDS = {"house": house, "tree": tree, "rock": rock, "crate": crate, "fence": fence, "vehicle": vehicle,
          "character": character}


def pack(kind, count=10, seed=0, spacing=None):
    """Make `count` variants of one prop (house, tree, rock, crate, fence, vehicle, character) laid out in a row grid."""
    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {sorted(_KINDS)}")
    fn = _KINDS[kind]
    spacing = spacing or {"house": 8, "vehicle": 5, "fence": 5, "tree": 3.5, "character": 2.5}.get(kind, 2.5)
    cols = max(1, math.ceil(math.sqrt(count)))
    out = []
    for i in range(count):
        o = fn(seed=seed + i)
        o.location = ((i % cols) * spacing, (i // cols) * spacing, 0)
        out.append(o)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in out)
    return f"{count} {kind} variants ({out[0].name}..{out[-1].name}), {tris} tris total, 1 material"


_PROFILES = {
    "road": lambda w: [(-w / 2, 0.0), (w / 2, 0.0)],
    "pipe": lambda w: [(w / 2 * math.cos(a * math.pi / 4), w / 2 * math.sin(a * math.pi / 4)) for a in range(9)],
    "cable": lambda w: [(w / 2 * math.cos(a * math.pi / 3), w / 2 * math.sin(a * math.pi / 3)) for a in range(7)],
    "rail": lambda w: [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, w * 1.5), (-w / 2, w * 1.5), (-w / 2, 0.0)],
}
_WIDTHS = {"road": 4.0, "pipe": 0.3, "cable": 0.06, "rail": 0.1}


def _path_points(path):
    """World points along a curve object, or a Catmull-Rom smoothed list of points."""
    if isinstance(path, (str, bpy.types.Object)):
        o = bpy.data.objects[path] if isinstance(path, str) else path
        me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        pts = [o.matrix_world @ v.co for v in me.vertices]  # curve vertices come out in path order
        o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
        cyclic = o.type == "CURVE" and o.data.splines and o.data.splines[0].use_cyclic_u
        return pts + pts[:1] if cyclic else pts
    p = [Vector(c) for c in path]
    if len(p) < 3:
        return p
    ext = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    out = []
    for i in range(1, len(ext) - 2):
        a, b, c, d = ext[i - 1:i + 3]
        for k in range(16):
            t = k / 16
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [p[-1]]


def sweep(path, profile="road", width=None, step=None, name=None):
    """Sweep a profile along a path (points or a curve object): road, pipe, cable, rail or [(x, y), ...]; a ring every step m.
    U runs across the profile, V along the path in profile lengths, so a texture keeps its aspect."""
    width = width or _WIDTHS.get(profile, 1.0)
    prof = _PROFILES[profile](width) if isinstance(profile, str) else [tuple(p) for p in profile]
    pts = _path_points(path)
    # resample by arc length so rings are evenly spaced and V grows with distance
    seg = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(seg)
    step = step or 1.0
    n = max(2, round(total / step) + 1)
    rings, i, acc = [], 0, 0.0
    for k in range(n):
        s = total * k / (n - 1)
        while i < len(seg) - 1 and acc + seg[i] < s:
            acc += seg[i]
            i += 1
        t = (s - acc) / seg[i] if seg[i] else 0.0
        rings.append((pts[i].lerp(pts[i + 1], min(t, 1.0)), s))
    plen = [0.0]
    for a, b in zip(prof, prof[1:]):
        plen.append(plen[-1] + math.dist(a, b))
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    grid, side = [], Vector((1, 0, 0))
    closed = (pts[0] - pts[-1]).length < 1e-5
    for k, (p, s) in enumerate(rings):
        nxt = rings[1][0] if closed and k == n - 1 else rings[min(k + 1, n - 1)][0]
        prv = rings[n - 2][0] if closed and k == 0 else rings[max(k - 1, 0)][0]
        tan = (nxt - prv).normalized()
        # shortcut: frames keep world Z as up, so a path that goes straight up twists; fine for roads, pipes, rails
        sd = tan.cross(Vector((0, 0, 1)))
        side = sd.normalized() if sd.length > 1e-4 else side
        up = side.cross(tan)
        grid.append([(bm.verts.new(p + side * x + up * y), plen[j] / plen[-1], s / plen[-1]) for j, (x, y) in enumerate(prof)])
    for a, b in zip(grid, grid[1:]):
        for j in range(len(prof) - 1):
            quad = (a[j], a[j + 1], b[j + 1], b[j])
            f = bm.faces.new([q[0] for q in quad])
            for loop, q in zip(f.loops, quad):
                loop[uv].uv = (q[1], q[2])
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    f0 = bm.faces[0]
    out = f0.calc_center_median() - rings[0][0] if prof[0] == prof[-1] else up
    if f0.normal.dot(out) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces), flip_multires=False)
    me = bpy.data.meshes.new(name or f"SM_{str(profile).title()}")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _simplify(loop, tol):
    """Douglas-Peucker on a closed loop of (x, y) points."""
    if len(loop) < 4:
        return loop
    far = max(range(len(loop)), key=lambda i: math.dist(loop[0], loop[i]))

    def dp(pts):
        a, b = pts[0], pts[-1]
        ab = math.dist(a, b) or 1e-9
        d = [abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / ab for p in pts[1:-1]]
        if not d or max(d) <= tol:
            return [a, b]
        i = d.index(max(d)) + 1
        return dp(pts[:i + 1])[:-1] + dp(pts[i:])

    return dp(loop[:far + 1])[:-1] + dp(loop[far:] + loop[:1])[:-1]


def _trace(image, threshold=0.5, max_size=256):
    """Outline loops (pixel units, y down) of an image's shape: alpha if it has any, else the dark pixels; plus its colour."""
    import numpy as np

    img = bpy.data.images.load(bpy.path.abspath(image))
    try:
        if max(img.size) > max_size:
            img.scale(*[max(1, round(v * max_size / max(img.size))) for v in img.size])
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[::-1]  # Blender rows run bottom-up
    a = px[..., 3]
    mask = a > threshold if a.min() < 0.99 else px[..., :3].mean(axis=2) < threshold
    color = px[mask][:, :3].mean(axis=0) if mask.any() else np.zeros(3)
    m = np.pad(mask, 1)
    nxt = {}
    # one directed edge per pixel side between inside and outside, inside always on the same hand
    for dy, dx, e in ((-1, 0, ((0, 0), (1, 0))), (0, 1, ((1, 0), (1, 1))), (1, 0, ((1, 1), (0, 1))), (0, -1, ((0, 1), (0, 0)))):
        ys, xs = np.nonzero(m[1:-1, 1:-1] & ~m[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx])
        for y, x in zip(ys.tolist(), xs.tolist()):
            nxt.setdefault((x + e[0][0], y + e[0][1]), []).append((x + e[1][0], y + e[1][1]))
    loops = []
    while nxt:
        start = next(iter(nxt))
        loop, p = [start], start
        while True:
            q = nxt[p].pop()
            if not nxt[p]:
                del nxt[p]
            if q == start:
                break
            loop.append(q)
            p = q
        if len(loop) >= 4:
            loops.append(loop)
    return loops, (w, h), tuple(float(c) for c in color)


def _loops_svg(loops, size, color, path):
    w, h = size
    d = " ".join("M" + " L".join(f"{x} {y}" for x, y in lp) + " Z" for lp in loops)
    hexc = "#" + "".join(f"{round(min(max(c, 0), 1) ** (1 / 2.2) * 255):02x}" for c in color)
    with open(path, "w") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
                f'<path fill="{hexc}" fill-rule="evenodd" d="{d}"/></svg>')


def logo(svg=None, text=None, image=None, depth=0.1, bevel=0.01, size=1.0, font=None, name=None, color="red", detail=1.0):
    """Extruded, bevelled low-poly mesh from an SVG, a line of text, or a traced image (PNG alpha, or dark on light).
    Stands up facing -Y, size m wide, origin at the bottom. detail = tracing tolerance in pixels (higher = fewer tris)."""
    import os
    import tempfile

    import addon_utils

    if image:
        loops, px_size, rgb = _trace(image)
        if not loops:
            raise ValueError(f"no shape found in {image}: needs transparency, or a dark shape on a light background")
        svg = os.path.join(tempfile.mkdtemp(prefix="draco_trace_"), "trace.svg")
        _loops_svg([_simplify(lp, detail) for lp in loops], px_size, rgb, svg)
        name = name or f"SM_{os.path.splitext(os.path.basename(image))[0]}"
    before = set(bpy.data.objects)
    if svg:
        if not hasattr(bpy.ops.import_curve, "svg"):
            addon_utils.enable("io_curve_svg", default_set=True)
        bpy.ops.import_curve.svg(filepath=bpy.path.abspath(svg))
        curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
    else:
        cu = bpy.data.curves.new("Text", "FONT")
        cu.body = text or "Draco"
        if font:
            cu.font = bpy.data.fonts.load(bpy.path.abspath(font), check_existing=True)
        curves = [bpy.data.objects.new("Text", cu)]
        bpy.context.scene.collection.objects.link(curves[0])
        cu.align_x = "CENTER"
    if not curves:
        raise ValueError(f"no shapes found in {svg}")
    # SVG units are tiny: work out the final scale first so depth and bevel are in output metres
    xs = [(o.matrix_world @ Vector(b)).x for o in curves for b in o.bound_box]
    k = size / max(max(xs) - min(xs), 1e-6)
    bm = bmesh.new()
    deps = bpy.context.evaluated_depsgraph_get()
    mats = []
    for c in curves:
        c.data.dimensions = "2D"
        c.data.fill_mode = "BOTH"
        c.data.resolution_u = 3  # low poly: three segments per Bezier span
        c.data.extrude = depth / 2 / k / c.matrix_world.to_scale().x
        c.data.bevel_depth = bevel / k / c.matrix_world.to_scale().x
        c.data.bevel_resolution = 0
        deps.update()
        ev = c.evaluated_get(deps)
        me = ev.to_mesh()
        off = len(mats)
        mats += list(c.data.materials) or [None]  # originals: the evaluated mesh holds temporary copies
        tmp = bmesh.new()
        tmp.from_mesh(me)
        for f in tmp.faces:
            f.material_index += off
        tmp.transform(c.matrix_world)
        tmp_me = bpy.data.meshes.new("_tmp")
        tmp.to_mesh(tmp_me)
        tmp.free()
        bm.from_mesh(tmp_me)
        bpy.data.meshes.remove(tmp_me)
        ev.to_mesh_clear()
    for c in curves:
        data = c.data
        bpy.data.objects.remove(c, do_unlink=True)
        if data.users == 0:
            bpy.data.curves.remove(data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5 / k)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # stand it up facing -Y, scale to size, origin at the bottom centre
    bm.transform(Matrix.Rotation(math.pi / 2, 4, "X") @ Matrix.Scale(k, 4))
    lo = Vector((min(v.co.x for v in bm.verts), min(v.co.y for v in bm.verts), min(v.co.z for v in bm.verts)))
    hi = Vector((max(v.co.x for v in bm.verts), max(v.co.y for v in bm.verts), max(v.co.z for v in bm.verts)))
    bm.transform(Matrix.Scale(size / (hi.x - lo.x), 4) @ Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))))
    name = name or ("SM_Logo" if svg else f"SM_Text_{(text or 'Draco')[:12]}")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if any(mats):
        for m in mats:
            obj.data.materials.append(m)
    else:
        m = mat.palette()
        mat.assign(obj, m)
        cell = mat._cell_uv(m, color)
        mat._uv_faces(obj, [(i, cell) for i in range(len(obj.data.polygons))])
    return obj


def terrain(size=100.0, height=20.0, resolution=129, seed=0, roughness=0.5, erosion=30, name=None):
    """Noise terrain size x size m, peaks up to height m, resolution verts a side; erosion = thermal passes that soften slopes."""
    import numpy as np
    from mathutils import noise

    n = int(resolution)
    xs = np.linspace(-size / 2, size / 2, n)
    off = Vector((seed * 13.7, seed * 7.3, 0))
    h = np.array([[noise.hetero_terrain(Vector((x / size * 3, y / size * 3, 0)) + off, 1.0 - roughness * 0.6, 2.0, 6, 0.6)
                   for x in xs] for y in xs], np.float64)
    # thermal erosion: material slides from steep cells to lower neighbours
    talus = 4.0 / n
    h = (h - h.min()) / max(h.max() - h.min(), 1e-9)
    for _ in range(int(erosion)):
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            d = h - np.roll(h, (dy, dx), (0, 1))
            move = np.where(d > talus, (d - talus) * 0.25, 0.0)
            h -= move
            h += np.roll(move, (-dy, -dx), (0, 1))
    h = (h - h.min()) / max(h.max() - h.min(), 1e-9) * height
    return _grid_mesh(xs, h, name or f"SM_Terrain_{seed}")


def _grid_mesh(xs, h, name):
    """Square grid mesh: xs along X and Y, heights h[row = y][col = x], UVs 0-1 over the square."""
    import numpy as np

    n, size = len(xs), xs[-1] - xs[0]
    me = bpy.data.meshes.new(name)
    gx, gy = np.meshgrid(xs, xs)
    me.vertices.add(n * n)
    me.vertices.foreach_set("co", np.stack([gx, gy, h], -1).ravel().astype(np.float32))
    idx = np.arange(n * n).reshape(n, n)
    quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel().astype(np.int32))
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(quads), 4, np.int32))
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", ((np.stack([gx, gy], -1).reshape(-1, 2)[quads.ravel()] - xs[0]) / size).ravel().astype(np.float32))
    me.update(calc_edges=True)
    obj = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


_SERIES = ((0.15, 0.45, 0.85), (0.95, 0.55, 0.1), (0.2, 0.7, 0.35), (0.85, 0.2, 0.3), (0.55, 0.35, 0.8), (0.1, 0.7, 0.75))


def chart(data, height=4.0, width=0.8, gap=0.6, seconds=1.5, stagger=0.12, labels=True, name="Chart"):
    """Animated 3D bar chart from a CSV path (header row; first column labels, each number column a coloured series),
    {label: value} or [(label, v1, v2...)]. Bars grow from zero one after another, eased; the tallest is `height` m.
    Returns the bars; point draco.camera.sequence at them and render with draco.render.video."""
    import csv

    if isinstance(data, str):
        with open(data, newline="", encoding="utf-8-sig") as f:
            table = [r for r in csv.reader(f) if r]
        series, rows = table[0][1:], [(r[0], *[float(x.replace(",", "") or 0) for x in r[1:]]) for r in table[1:]]
    elif isinstance(data, dict):
        series, rows = ["value"], list(data.items())
    else:
        rows = [tuple(r) for r in data]
        series = [f"series {i + 1}" for i in range(len(rows[0]) - 1)]
    top = max(abs(v) for r in rows for v in r[1:]) or 1.0
    ns = len(series)
    step = ns * width + gap
    x0 = -(len(rows) * step - gap) / 2
    sc = bpy.context.scene
    fps = sc.render.fps
    meshes = []
    for j, s in enumerate(series):
        me = bpy.data.meshes.new(f"{name}_{s}")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 0.5))  # origin at the bottom, so scale z grows it up
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat.pbr(f"M_{name}_{s}", (*_SERIES[j % len(_SERIES)], 1), roughness=0.4))
        meshes.append(me)
    bars, end = [], 1
    ink = mat.pbr(f"M_{name}_Label", (0.05, 0.05, 0.06, 1), roughness=0.8)
    for i, (label, *vals) in enumerate(rows):
        gx = x0 + i * step
        for j, v in enumerate(vals):
            o = bpy.data.objects.new(f"{name}_{label}_{series[j]}", meshes[j])
            sc.collection.objects.link(o)
            o.location = (gx + (j + 0.5) * width, 0, 0)
            f0 = 1 + round((i * ns + j) * stagger * fps)
            f1 = f0 + round(seconds * fps)
            o.scale = (width * 0.9, width * 0.9, 1e-4)
            o.keyframe_insert("scale", index=2, frame=f0)
            o.scale.z = v / top * height
            o.keyframe_insert("scale", index=2, frame=f1)
            bars.append(o)
            end = max(end, f1)
        if labels:
            t = bpy.data.objects.new(f"{name}_{label}_label", bpy.data.curves.new(f"{name}_{label}", "FONT"))
            t.data.body, t.data.align_x, t.data.align_y, t.data.size = str(label), "CENTER", "TOP", width * 0.8
            t.data.materials.append(ink)
            t.location = (gx + ns * width / 2, -width, 0.001)
            sc.collection.objects.link(t)
    sc.frame_start, sc.frame_end = 1, end + fps  # hold a second on the finished chart
    sc.frame_set(sc.frame_end)
    return bars


def surface(expr="sin(x) * cos(y)", size=10.0, resolution=101, name=None):
    """Math surface z = expr over x, y in [-size/2, size/2]; expr uses numpy names (sin, exp, sqrt, pi, r = hypot(x, y))."""
    import numpy as np

    xs = np.linspace(-size / 2, size / 2, int(resolution))
    x, y = np.meshgrid(xs, xs)
    names = {k: getattr(np, k) for k in dir(np) if not k.startswith("_")}
    z = np.broadcast_to(eval(expr, {"__builtins__": {}}, {**names, "x": x, "y": y, "r": np.hypot(x, y)}), x.shape)
    o = _grid_mesh(xs, np.nan_to_num(z.astype(float)), name or "SM_Surface")
    for p in o.data.polygons:
        p.use_smooth = True
    return o


_ATOMS = {  # covalent radius (A), CPK colour
    "H": (0.31, (0.9, 0.9, 0.9)), "C": (0.76, (0.2, 0.2, 0.2)), "N": (0.71, (0.13, 0.2, 0.9)),
    "O": (0.66, (0.9, 0.1, 0.1)), "S": (1.05, (0.95, 0.8, 0.15)), "P": (1.07, (1.0, 0.5, 0.0)),
    "F": (0.57, (0.3, 0.85, 0.3)), "CL": (1.02, (0.12, 0.85, 0.12)), "BR": (1.20, (0.6, 0.13, 0.13)),
    "I": (1.39, (0.4, 0.0, 0.7)), "FE": (1.32, (0.88, 0.4, 0.2)), "ZN": (1.22, (0.49, 0.5, 0.69)),
    "MG": (1.41, (0.13, 0.55, 0.13)), "CA": (1.76, (0.24, 1.0, 0.0)), "NA": (1.66, (0.67, 0.36, 0.95)),
}


def molecule(path, scale=1.0, name=None):
    """Ball-and-stick molecule from a PDB file (1 A = scale m): CPK colours, bonds from CONECT records plus covalent
    distances (so proteins get their backbone). First model and first alternate location only.
    obj["draco_formula"], obj["draco_atoms"], obj["draco_bonds"] hold the counts."""
    from mathutils.kdtree import KDTree

    atoms, serial, conect = [], {}, set()
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            rec = line[:6].strip()
            if rec == "ENDMDL":
                break
            if rec in ("ATOM", "HETATM") and line[16] in " A":
                el = (line[76:78].strip() or line[12:16].strip().lstrip("0123456789")[:1]).upper()
                serial[int(line[6:11])] = len(atoms)
                atoms.append((el, Vector((float(line[30:38]), float(line[38:46]), float(line[46:54])))))
            elif rec == "CONECT":
                ids = [int(line[i:i + 5]) for i in range(6, 31, 5) if line[i:i + 5].strip()]
                conect |= {tuple(sorted((serial[ids[0]], serial[j]))) for j in ids[1:] if ids[0] in serial and j in serial}
    if not atoms:
        raise ValueError(f"no ATOM/HETATM records in {path}")
    rad = [_ATOMS.get(e, (0.75, None))[0] for e, _ in atoms]
    kd = KDTree(len(atoms))
    for i, (_, p) in enumerate(atoms):
        kd.insert(p, i)
    kd.balance()
    bonds = set(conect)
    for i, (_, p) in enumerate(atoms):
        for _, j, d in kd.find_range(p, rad[i] + max(rad) + 0.4):
            if j > i and 0.4 < d < rad[i] + rad[j] + 0.4:
                bonds.add((i, j))
    centre = sum((p for _, p in atoms), Vector()) / len(atoms)
    kinds = sorted({e for e, _ in atoms})
    bm = bmesh.new()

    def tag(verts, index):
        for fc in {fc for v in verts for fc in v.link_faces}:
            fc.material_index = index

    for e, p in atoms:
        r = 0.5 * _ATOMS.get(e, (0.75, None))[0] * scale
        tag(bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r, matrix=Matrix.Translation((p - centre) * scale))["verts"],
            kinds.index(e))
    for i, j in bonds:
        a, b = (atoms[i][1] - centre) * scale, (atoms[j][1] - centre) * scale
        rot = (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
        tag(bmesh.ops.create_cone(bm, cap_ends=False, segments=8, radius1=0.1 * scale, radius2=0.1 * scale,
                                  depth=(b - a).length, matrix=Matrix.Translation((a + b) / 2) @ rot)["verts"], len(kinds))
    stem = os.path.splitext(os.path.basename(path))[0]
    me = bpy.data.meshes.new(name or f"SM_{stem}")
    bm.to_mesh(me)
    bm.free()
    for e in kinds:
        me.materials.append(mat.pbr(f"M_Atom_{e}", (*(_ATOMS.get(e, (0, (1.0, 0.4, 0.7)))[1]), 1), roughness=0.35))
    me.materials.append(mat.pbr("M_Bond", (0.55, 0.55, 0.55, 1), roughness=0.5))
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(obj)
    counts = {e: sum(1 for x, _ in atoms if x == e) for e in kinds}
    order = [e for e in ("C", "H") if e in counts] + [e for e in kinds if e not in ("C", "H")]
    formula = "".join(f"{e.capitalize()}{counts[e] if counts[e] > 1 else ''}" for e in order)
    obj["draco_formula"], obj["draco_atoms"], obj["draco_bonds"] = formula, len(atoms), len(bonds)
    return obj


def _osm_height(tags, default):
    for key, k in (("height", 1.0), ("building:height", 1.0), ("building:levels", 3.0)):
        try:
            return float(tags[key].split()[0].rstrip("m")) * k
        except (KeyError, ValueError, IndexError):
            pass
    return default


def osm(path, default_height=6.0, roads=True, name="OSM"):
    """City block from an OpenStreetMap .osm file (export one at openstreetmap.org > Export): buildings extruded to
    `height` or `building:levels` x 3 m, roads as draco.make.sweep strips. Metres around the data's centre, +Y north.
    Returns the building objects."""
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    nodes = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.iter("node")}
    if not nodes:
        raise ValueError(f"no nodes in {path}")
    lat0 = sum(v[0] for v in nodes.values()) / len(nodes)
    lon0 = sum(v[1] for v in nodes.values()) / len(nodes)
    k = math.cos(math.radians(lat0))
    # shortcut: equirectangular projection around the centre, fine for a few km; use UTM for city-sized areas

    def xy(i):
        lat, lon = nodes[i]
        return Vector((math.radians(lon - lon0) * 6378137 * k, math.radians(lat - lat0) * 6378137, 0))

    wall = mat.pbr(f"M_{name}_Building", (0.78, 0.76, 0.72, 1), roughness=0.8)
    asphalt = mat.pbr(f"M_{name}_Road", (0.08, 0.08, 0.09, 1), roughness=0.9)
    buildings = []
    for w in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in w.iter("tag")}
        refs = [r.get("ref") for r in w.iter("nd") if r.get("ref") in nodes]
        if "building" in tags and len(refs) >= 4 and refs[0] == refs[-1]:
            pts = [xy(i) for i in refs[:-1]]
            h = _osm_height(tags, default_height)
            bm = bmesh.new()
            face = bm.faces.new([bm.verts.new(p) for p in pts])
            bmesh.ops.recalc_face_normals(bm, faces=[face])
            if face.normal.z < 0:
                face.normal_flip()
            top = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
            bmesh.ops.translate(bm, verts=[v for v in top if isinstance(v, bmesh.types.BMVert)], vec=(0, 0, h))
            face.normal_flip()  # the original face is now the floor, facing down
            me = bpy.data.meshes.new(f"SM_{name}_{tags.get('name', w.get('id'))}")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(wall)
            o = bpy.data.objects.new(me.name, me)
            bpy.context.scene.collection.objects.link(o)
            o["osm_height"] = h
            buildings.append(o)
        elif roads and "highway" in tags and len(refs) >= 2:
            pts = [xy(i) for i in refs]
            width = {"motorway": 12, "primary": 10, "secondary": 8, "residential": 6, "footway": 2, "path": 1.5}.get(tags["highway"], 5)
            road = sweep([tuple(p) for p in pts], "road", width=width, name=f"SM_{name}_Road_{w.get('id')}")
            road.data.materials.append(asphalt)
    return buildings


def _boxes(name, boxes, material):
    """One mesh from axis-aligned boxes [(x0, y0, z0, x1, y1, z1)], origin at 0."""
    bm = bmesh.new()
    for x0, y0, z0, x1, y1, z1 in boxes:
        m = Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    return me


def kit(grid=2.0, height=3.0, wall=0.2, name="Kit"):
    """Modular kit that tiles with no gaps on a `grid` m grid. Floor: origin at its -X-Y corner, top at z=0.
    Wall, Wall_Door, Wall_Window: origin on a grid point, run along +X to the next one, centred on the grid line,
    stopping half a post short at each end. Post: centred on grid points (put one wherever walls meet).
    Copy pieces (obj.copy() keeps the mesh linked) and line them up with draco.scene.snap(objs, grid).
    Returns {piece: object}, laid out in a row."""
    g, t, h = grid, wall / 2, height
    plaster = mat.pbr(f"M_{name}_Wall", (0.8, 0.77, 0.7, 1), roughness=0.8)
    stone = mat.pbr(f"M_{name}_Floor", (0.45, 0.43, 0.4, 1), roughness=0.7)
    a, b = t, g - t  # wall span between posts
    door, win = min(1.0, g * 0.5), min(1.2, g * 0.6)
    dl, wl = (g - door) / 2, (g - win) / 2
    shapes = {
        "Floor": ([(0, 0, -0.1, g, g, 0)], stone),
        "Wall": ([(a, -t, 0, b, t, h)], plaster),
        "Wall_Door": ([(a, -t, 0, dl, t, h), (g - dl, -t, 0, b, t, h), (dl, -t, min(2.1, h - 0.2), g - dl, t, h)], plaster),
        "Wall_Window": ([(a, -t, 0, wl, t, h), (g - wl, -t, 0, b, t, h), (wl, -t, 0, g - wl, t, 0.9),
                         (wl, -t, min(2.1, h - 0.2), g - wl, t, h)], plaster),
        "Post": ([(-t, -t, 0, t, t, h)], plaster),
    }
    out = {}
    for i, (piece, (boxes, m)) in enumerate(shapes.items()):
        o = bpy.data.objects.new(f"SM_{name}_{piece}", _boxes(f"SM_{name}_{piece}", boxes, m))
        bpy.context.scene.collection.objects.link(o)
        o.location = (i * g * 1.5, -g * 2, 0)
        out[piece] = o
    return out


# piece: (colour, boxes) in metres, origin at the floor centre, front facing -Y
_FURNITURE = {
    "bed": ((0.85, 0.85, 0.9, 1), [(-0.8, -1.0, 0, 0.8, 1.0, 0.45), (-0.8, 0.9, 0, 0.8, 1.0, 1.0)]),
    "nightstand": ((0.45, 0.3, 0.2, 1), [(-0.25, -0.2, 0, 0.25, 0.2, 0.5)]),
    "sofa": ((0.3, 0.4, 0.55, 1), [(-1.1, -0.45, 0.15, 1.1, 0.45, 0.45), (-1.1, 0.25, 0.15, 1.1, 0.45, 0.9),
                                   (-1.1, -0.45, 0, -0.9, 0.45, 0.65), (0.9, -0.45, 0, 1.1, 0.45, 0.65)]),
    "coffee_table": ((0.45, 0.3, 0.2, 1), [(-0.6, -0.3, 0.35, 0.6, 0.3, 0.42), (-0.55, -0.25, 0, 0.55, 0.25, 0.35)]),
    "table": ((0.55, 0.38, 0.25, 1), [(-0.8, -0.45, 0.7, 0.8, 0.45, 0.76)]
              + [(x - 0.04, y - 0.04, 0, x + 0.04, y + 0.04, 0.7) for x in (-0.72, 0.72) for y in (-0.37, 0.37)]),
    "chair": ((0.55, 0.38, 0.25, 1), [(-0.22, -0.22, 0.42, 0.22, 0.22, 0.47), (-0.22, 0.17, 0.47, 0.22, 0.22, 0.95)]
              + [(x - 0.03, y - 0.03, 0, x + 0.03, y + 0.03, 0.42) for x in (-0.19, 0.19) for y in (-0.19, 0.19)]),
    "desk": ((0.55, 0.38, 0.25, 1), [(-0.7, -0.35, 0.72, 0.7, 0.35, 0.76), (-0.7, -0.35, 0, -0.62, 0.35, 0.72),
                                    (0.62, -0.35, 0, 0.7, 0.35, 0.72)]),
    "tub": ((0.95, 0.95, 0.97, 1), [(-0.8, -0.38, 0, 0.8, 0.38, 0.55)]),
}
# room-name keyword: [(piece, dx, dy, turn in degrees)] around the room centre
_ROOMS = {
    "bed": [("bed", 0, 0, 0), ("nightstand", 1.15, 0.7, 0)],
    "living": [("sofa", 0, 0.6, 0), ("coffee_table", 0, -0.4, 0)],
    "lounge": [("sofa", 0, 0.6, 0), ("coffee_table", 0, -0.4, 0)],
    "kitchen": [("table", 0, 0, 0)] + [("chair", x, y, t) for x, y, t in ((-0.35, 0.7, 0), (0.35, 0.7, 0),
                                                                          (-0.35, -0.7, 180), (0.35, -0.7, 180))],
    "dining": [("table", 0, 0, 0)] + [("chair", x, y, t) for x, y, t in ((-0.35, 0.7, 0), (0.35, 0.7, 0),
                                                                         (-0.35, -0.7, 180), (0.35, -0.7, 180))],
    "office": [("desk", 0, 0.3, 0), ("chair", 0, -0.3, 180)],
    "study": [("desk", 0, 0.3, 0), ("chair", 0, -0.3, 180)],
    "bath": [("tub", 0, 0, 0)],
}


def furniture(kind, name=None):
    """One blockout furniture piece: bed, nightstand, sofa, coffee_table, table, chair, desk or tub. Origin at the
    floor centre, front facing -Y."""
    if kind not in _FURNITURE:
        raise ValueError(f"furniture kinds: {', '.join(_FURNITURE)}")
    rgba, boxes = _FURNITURE[kind]
    name = name or f"SM_{kind.title().replace('_', '')}"
    o = bpy.data.objects.new(name, _boxes(name, boxes, mat.pbr(f"M_Furniture_{kind}", rgba, roughness=0.7)))
    bpy.context.scene.collection.objects.link(o)
    return o


def building(rooms, grid=2.0, height=3.0, wall=0.2, name="Building", furnish=False):
    """Rooms to a walled building in one call, from draco.make.kit pieces. rooms = {"living": (x, y, w, d), ...} in grid
    cells. Each run of wall two rooms share gets a door in its middle. Outside walls alternate plain and window,
    with a front door in the middle of the south side. furnish=True puts furniture in the middle of each room by its
    name (bed, living/lounge, kitchen/dining, office/study, bath). Returns the collection."""
    rooms = dict(rooms) if isinstance(rooms, dict) else {f"room{i + 1}": r for i, r in enumerate(rooms)}
    owner = {}
    for rn, (x, y, w, d) in rooms.items():
        for i in range(x, x + w):
            for j in range(y, y + d):
                if (i, j) in owner:
                    raise ValueError(f"{rn} overlaps {owner[(i, j)]} at cell {(i, j)}")
                owner[(i, j)] = rn
    # unit edges: ("x", i, j) runs from (i, j) to (i + 1, j); ("y", i, j) from (i, j) to (i, j + 1)
    sides = {}
    for (i, j), rn in owner.items():
        for e in (("x", i, j), ("x", i, j + 1), ("y", i, j), ("y", i + 1, j)):
            sides.setdefault(e, []).append(rn)
    piece = {}
    shared = {}
    for e, who in sides.items():
        if len(who) == 2 and who[0] == who[1]:
            continue  # inside one room: no wall
        if len(who) == 2:
            shared.setdefault(tuple(sorted(who)), []).append(e)
        else:
            piece[e] = "Wall"
    for run in shared.values():
        run.sort()
        for e in run:
            piece[e] = "Wall"
        piece[run[len(run) // 2]] = "Wall_Door"
    outside = sorted(e for e, who in sides.items() if len(who) == 1)
    for k, e in enumerate(outside):
        piece[e] = "Wall_Window" if k % 2 else "Wall"
    south = min(j for (a, _, j) in outside if a == "x")
    front = [e for e in outside if e[0] == "x" and e[2] == south]
    piece[front[len(front) // 2]] = "Wall_Door"

    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    k = kit(grid, height, wall, name=name)

    def put(kind, x, y, rot=0.0):
        o = k[kind].copy()
        col.objects.link(o)
        o.location, o.rotation_euler = (x * grid, y * grid, 0), (0, 0, rot)

    for (i, j) in owner:
        put("Floor", i, j)
    posts = set()
    for (a, i, j), kind in piece.items():
        put(kind, i, j, 0.0 if a == "x" else math.pi / 2)
        posts |= {(i, j), (i + 1, j) if a == "x" else (i, j + 1)}
    for p in posts:
        put("Post", *p)
    for o in k.values():
        bpy.data.objects.remove(o)
    if furnish:
        # shortcut: one fixed layout at the room centre, no clearance check; rooms under 2x2 cells may clip walls
        for rn, (x, y, w, d) in rooms.items():
            for kind, dx, dy, turn in next((v for key, v in _ROOMS.items() if key in rn.lower()), []):
                o = furniture(kind, name=f"SM_{name}_{rn}_{kind}")
                bpy.context.scene.collection.objects.unlink(o)
                col.objects.link(o)
                o.location = ((x + w / 2) * grid + dx, (y + d / 2) * grid + dy, 0)
                o.rotation_euler.z = math.radians(turn)
    col["draco_doors"] = sum(1 for v in piece.values() if v == "Wall_Door")
    col["draco_windows"] = sum(1 for v in piece.values() if v == "Wall_Window")
    return col


def flag(width=1.5, height=1.0, pole=3.0, frames=48, sway=12.0, bones=6, color=(0.75, 0.1, 0.1, 1), name="Flag"):
    """A flag on a pole that waves in a seamless loop, baked to a bone chain so it costs nothing at runtime: cloth
    and pole in one skinned mesh SM_<name>, armature <name>_Rig with clip <name>_Rig_Wave (`frames` long, each
    bone swinging up to `sway` degrees). draco.export.to_unity exports it as a Generic rig whose clip loops. Returns the rig."""
    from . import rig as _rig

    top, seg = pole - 0.05, width / bones
    arm = bpy.data.armatures.new(f"{name}_Rig")
    r = bpy.data.objects.new(f"{name}_Rig", arm)
    bpy.context.scene.collection.objects.link(r)
    bpy.context.view_layer.objects.active = r
    bpy.ops.object.mode_set(mode="EDIT")
    root = arm.edit_bones.new("Root")
    root.head, root.tail = (0, 0, 0), (0, 0, 0.3)
    prev = root
    for i in range(bones):
        b = arm.edit_bones.new(f"Cloth{i + 1}")
        b.head, b.tail = (i * seg, 0, top - height / 2), ((i + 1) * seg, 0, top - height / 2)
        b.roll, b.parent, b.use_connect = 0.0, prev, i > 0
        prev = b
    bpy.ops.object.mode_set(mode="OBJECT")

    bm = bmesh.new()
    cols, rows = bones * 4, 6
    grid = [[bm.verts.new((x * width / cols, 0, top - height + z * height / rows)) for z in range(rows + 1)]
            for x in range(cols + 1)]
    for x in range(cols):
        for z in range(rows):
            bm.faces.new((grid[x][z], grid[x + 1][z], grid[x + 1][z + 1], grid[x][z + 1]))
    back = bmesh.ops.duplicate(bm, geom=list(bm.faces))["geom"]  # back side: the cloth shows from behind in Unity too
    bmesh.ops.reverse_faces(bm, faces=[g for g in back if isinstance(g, bmesh.types.BMFace)])
    cloth = len(bm.verts)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.03, radius2=0.03, depth=pole,
                          matrix=Matrix.Translation((-0.03, 0, pole / 2)))
    me = bpy.data.meshes.new(f"SM_{name}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat.pbr(f"M_{name}", color, roughness=0.8))
    me.materials.append(mat.pbr(f"M_{name}_Pole", (0.55, 0.55, 0.58, 1), metallic=1.0, roughness=0.4))
    for p in me.polygons:
        p.material_index = 1 if p.vertices[0] >= cloth else 0
    o = bpy.data.objects.new(f"SM_{name}", me)
    bpy.context.scene.collection.objects.link(o)
    o.parent = r
    o.modifiers.new("Armature", "ARMATURE").object = r
    groups = [o.vertex_groups.new(name=n) for n in ["Root"] + [f"Cloth{i + 1}" for i in range(bones)]]
    for v in me.vertices:
        if v.index >= cloth or v.co.x <= 1e-6:
            groups[0].add([v.index], 1.0, "REPLACE")  # pole and the hem on it stay put
            continue
        k = min(int(v.co.x / seg), bones - 1)
        t = v.co.x / seg - k
        groups[k + 1].add([v.index], 1.0 - 0.5 * t if k + 1 < bones else 1.0, "REPLACE")
        if k + 1 < bones:
            groups[k + 2].add([v.index], 0.5 * t, "REPLACE")  # blend into the next bone: no kinks at joints

    act = _rig._start_action(r, "Wave")
    for i in range(bones):
        pb = r.pose.bones[f"Cloth{i + 1}"]
        pb.rotation_mode = "XYZ"
        amp = math.radians(sway) * (0.5 + 0.5 * i / bones)  # wider towards the free end
        for k in range(13):  # one full period: the last key repeats the first, so the loop is seamless
            ph = 2 * math.pi * (k / 12 - i * 0.12)
            pb.rotation_euler = (0.25 * amp * math.sin(2 * ph), 0, amp * math.sin(ph))
            pb.keyframe_insert("rotation_euler", frame=1 + frames * k / 12)
    _rig._loop(r, frames + 1)
    act["draco_generic"] = True
    return r


def _strand_texture(name, color, folder, size=256, strands=40, seed=0):
    """T_<name>.png: tapered strands on transparent, darker at the root, alpha in the PNG."""
    import numpy as np

    r = _rng(seed)
    img = np.zeros((size, size, 4), np.float32)
    v = np.linspace(0, 1, size)[:, None]  # 0 root (bottom row) to 1 tip
    x = np.arange(size)[None, :]
    for _ in range(strands):
        cx, w, top = r.uniform(0.08, 0.92) * size, r.uniform(4, 9), r.uniform(0.7, 1.0)
        bend = r.uniform(-0.08, 0.08) * size
        half = w * (1 - v / top).clip(0, 1)  # taper to a point at `top`
        a = (1 - np.abs(x - cx - bend * v ** 2) / np.maximum(half, 1e-3)).clip(0, 1) * (v < top)
        img[..., 3] = np.maximum(img[..., 3], a)
    shade = 0.55 + 0.45 * v  # dark roots fake the occlusion inside the clump
    img[..., :3] = [mat._srgb(c) for c in color[:3]] * shade[..., None]
    path = os.path.join(mat._out_folder(folder, "textures"), f"T_{name}.png")
    im = bpy.data.images.get(f"T_{name}") or bpy.data.images.new(f"T_{name}", size, size, alpha=True)
    im.pixels.foreach_set(img.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    from . import _runtime

    _runtime.check_write(path)
    im.save()
    return path


def hair_cards(target, count=300, length=0.2, width=0.05, droop=0.3, segments=3, color=(0.25, 0.15, 0.08), seed=0,
               name=None, folder=None):
    """Game hair, fur or grass as alpha cards: `count` strips grown from a mesh's surface (area-weighted, along the
    normals, bending down by `droop`), or one strip per strand of a Curves hair object. Both sides are real faces, so
    no engine needs two-sided materials. The material clips the alpha of a generated strand texture, T_<name>.png
    (glTF alphaMode MASK). Grass: hair_cards(ground, length=0.3, droop=0.05, color=(0.2, 0.45, 0.1)).
    Returns the mesh object, parented to the target."""
    target = bpy.data.objects[target] if isinstance(target, str) else target
    r = _rng(seed)
    name = name or f"{target.name.removeprefix('SM_')}_Cards"
    mw = target.matrix_world
    strands = []  # (points, side vector)
    if target.type == "CURVES":
        for c in target.data.curves:
            pts = [mw @ Vector(p.position) for p in c.points]
            t = (pts[-1] - pts[0]).normalized()
            side = t.cross(Vector((0, 0, 1))) if abs(t.z) < 0.99 else Vector((1, 0, 0))
            strands.append((pts, side.normalized()))
    else:
        me = target.data
        polys = list(me.polygons)
        weights = [p.area for p in polys]
        nm = mw.inverted().transposed().to_3x3()
        for _ in range(count):
            p = r.choices(polys, weights)[0]
            vs = [mw @ me.vertices[i].co for i in p.vertices]
            a, b = r.random(), r.random()
            a, b = (1 - a, 1 - b) if a + b > 1 else (a, b)
            k = r.randrange(1, len(vs) - 1)  # random triangle of the fan
            root = vs[0] + (vs[k] - vs[0]) * a + (vs[k + 1] - vs[0]) * b
            n = (nm @ p.normal).normalized()
            tan = n.orthogonal().normalized()
            side = Matrix.Rotation(r.uniform(0, math.pi), 3, n) @ tan
            ln = length * r.uniform(0.75, 1.25)
            pts = [root + n * ln * (i / segments) + Vector((0, 0, -droop * ln)) * (i / segments) ** 2
                   for i in range(segments + 1)]
            strands.append((pts, side))
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    for pts, side in strands:
        off = side * width / 2
        n = len(pts) - 1
        for back in (False, True):  # own verts per side: bmesh refuses a second face on the same verts
            left = [bm.verts.new(p - off) for p in pts]
            right = [bm.verts.new(p + off) for p in pts]
            for i in range(n):
                quad = [left[i], right[i], right[i + 1], left[i + 1]]
                uvs = [(0, i / n), (1, i / n), (1, (i + 1) / n), (0, (i + 1) / n)]
                f = bm.faces.new(quad[::-1] if back else quad)
                for loop, c in zip(f.loops, uvs[::-1] if back else uvs):
                    loop[uv].uv = c
    me = bpy.data.meshes.new(f"SM_{name}")
    bm.to_mesh(me)
    bm.free()
    mname = f"M_{name.removesuffix('_Cards')}_Cards"  # the Unity import script cuts out *_Cards materials
    m = bpy.data.materials.get(mname)
    if m is None:
        m = mat.pbr(mname, color, roughness=0.6)
        m.use_backface_culling = True  # the back is real faces; two-sided would z-fight with them
        tex = mat.image_texture(m, _strand_texture(name, color, folder, seed=seed))
        clip = m.node_tree.nodes.new("ShaderNodeMath")
        clip.operation = "ROUND"  # alpha clip at 0.5: glTF exports this as alphaMode MASK
        m.node_tree.links.new(tex.outputs["Alpha"], clip.inputs[0])
        m.node_tree.links.new(clip.outputs[0], mat._bsdf(m).inputs["Alpha"])
    me.materials.append(m)
    o = bpy.data.objects.new(me.name, me)
    for col in target.users_collection:
        col.objects.link(o)
    o.parent = target
    o.matrix_parent_inverse = mw.inverted()
    return o
