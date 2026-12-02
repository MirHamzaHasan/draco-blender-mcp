"""Render studio: app icons, store screenshots, sprite sheets and turntables, lit and framed for you."""

import math
import os
import tempfile
import time
from contextlib import contextmanager, suppress

import numpy as np

import bmesh
import bpy
from mathutils import Vector

from . import _runtime
from ._runtime import quiet

DEVICES = {"phone": (1080, 1920), "iphone": (1290, 2796), "tablet": (2048, 2732), "landscape": (1920, 1080)}


def _rgb(c):
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c[:3])


def _objs(objects):
    if objects is None:
        objects = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get() and "draco_ref" not in o]
    elif not isinstance(objects, (list, tuple)):
        objects = [objects]
    objects = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    keep = set(objects)
    for o in objects:
        keep |= set(o.children_recursive)
    return keep


def _corners(keep):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in keep:
        if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
            e = o.evaluated_get(dg)
            pts += [e.matrix_world @ Vector(c) for c in e.bound_box]
    return pts or [o.matrix_world.translation for o in keep]


def _engine(r, engine):
    names = {"eevee": ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"), "cycles": ("CYCLES",), "workbench": ("BLENDER_WORKBENCH",)}
    for e in names.get(engine.lower(), (engine,)):
        with suppress(TypeError):
            r.engine = e
            return


@contextmanager
def _studio(keep, size, yaw=35, pitch=20, pts=None, engine="eevee", margin=1.08, key=-45):
    """Temporary camera, three-point lights and world around `keep`; everything else hidden; all restored after."""
    scene = bpy.context.scene
    r = scene.render
    saved = {a: getattr(r, a) for a in ("engine", "resolution_x", "resolution_y", "resolution_percentage",
                                        "film_transparent", "filepath")}
    saved_cam, saved_world = scene.camera, scene.world
    saved_view = (scene.view_settings.view_transform, scene.view_settings.look)
    hidden = [o for o in scene.objects if o not in keep and not o.hide_render]
    made = []
    world = bpy.data.worlds.new("DracoStudio")
    try:
        for o in hidden:
            o.hide_render = True
        _engine(r, engine)
        r.resolution_x, r.resolution_y = size
        r.resolution_percentage = 100
        r.film_transparent = True
        world.color = (0.5, 0.5, 0.5)
        if bpy.app.version < (5, 0, 0):  # nodes are always on in 5.0+
            world.use_nodes = True
        bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None) if world.node_tree else None
        if bg:
            bg.inputs[0].default_value = (0.6, 0.62, 0.66, 1)
            bg.inputs[1].default_value = 0.35
        scene.world = world

        pts = pts or _corners(keep)
        c = sum(pts, Vector()) / len(pts)
        y, p = math.radians(yaw), math.radians(pitch)
        back = Vector((-math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))  # centre -> camera
        cam = bpy.data.objects.new("DracoStudioCam", bpy.data.cameras.new("DracoStudioCam"))
        scene.collection.objects.link(cam)
        made.append(cam)
        cam.rotation_euler = (-back).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = 50
        bpy.context.view_layer.update()
        right, up = cam.matrix_world.to_3x3() @ Vector((1, 0, 0)), cam.matrix_world.to_3x3() @ Vector((0, 1, 0))
        wide = 2 * math.atan(16 / cam.data.lens)  # 36 mm sensor, AUTO fit: the angle spans the longer side
        long_side, short_side = max(size), min(size)
        tx = math.tan(wide / 2) * (size[0] / long_side)
        ty = math.tan(wide / 2) * (size[1] / long_side)
        dist = max((q - c).dot(back) + max(abs((q - c).dot(right)) / tx, abs((q - c).dot(up)) / ty) * margin for q in pts)
        dist = max(dist, 0.01)
        cam.location = c + back * dist
        cam.data.clip_end = dist * 10 + 100
        scene.camera = cam
        # soft suns: same look at any model size; Standard view keeps palette colours true
        for name, yaw_off, pitch_l, power in (("Key", key, 50, 2.2), ("Fill", -key * 1.5, 20, 0.6), ("Rim", 165, 35, 1.4)):
            ly, lp = y + math.radians(yaw_off), math.radians(pitch_l)
            d = Vector((-math.sin(ly) * math.cos(lp), -math.cos(ly) * math.cos(lp), math.sin(lp)))
            light = bpy.data.objects.new(f"DracoStudio{name}", bpy.data.lights.new(f"DracoStudio{name}", "SUN"))
            scene.collection.objects.link(light)
            made.append(light)
            light.location = c + d * dist
            light.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            light.data.energy = power
            light.data.angle = math.radians(20)
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        yield cam
    finally:
        for o in made:
            data = o.data
            bpy.data.objects.remove(o)
            if data is not None and data.users == 0:
                (bpy.data.cameras if isinstance(data, bpy.types.Camera) else bpy.data.lights).remove(data)
        scene.camera, scene.world = saved_cam, saved_world
        scene.view_settings.view_transform, scene.view_settings.look = saved_view
        bpy.data.worlds.remove(world)
        for a, v in saved.items():
            setattr(r, a, v)
        for o in hidden:
            o.hide_render = False


def _render(path):
    r = bpy.context.scene.render
    r.filepath = path
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    with quiet():
        bpy.ops.render.render(write_still=True)
    return path


def _load(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)


def _save(px, path, fmt="PNG"):
    h, w = px.shape[:2]
    img = bpy.data.images.new("draco_render_out", w, h, alpha=True)
    img.pixels.foreach_set(px.astype(np.float32).ravel())
    img.filepath_raw, img.file_format = path, fmt
    _runtime.check_write(path)
    img.save()
    bpy.data.images.remove(img)
    return path


def _over(px, bg):
    out = px.copy()
    a = px[..., 3:]
    out[..., :3] = px[..., :3] * a + np.array(_rgb(bg)) * (1 - a)
    out[..., 3] = 1
    return out


def _preview(px, longest=384):
    """Attach a small JPEG of an RGBA array so the model sees the result cheaply."""
    h, w = px.shape[:2]
    k = max(1, math.ceil(max(w, h) / longest))
    small = _over(px[::k, ::k], (1, 1, 1))
    path = os.path.join(tempfile.gettempdir(), f"draco_preview_{time.time_ns()}.jpg")
    _save(small, path, "JPEG")
    _runtime.add_image(path)


def _out(path, stem, ext="png"):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        return os.path.abspath(path)
    return os.path.join(tempfile.gettempdir(), f"draco_{stem}_{time.time_ns()}.{ext}")


def icon(objects=None, path=None, size=1024, bg=None, yaw=35, pitch=20, engine="eevee", preview=True):
    """App/store icon PNG: lit, framed, size px square; bg=None transparent, or a colour like '#2b6cb0' (stores want opaque)."""
    keep = _objs(objects)
    path = _out(path, "icon")
    with _studio(keep, (size, size), yaw, pitch, engine=engine):
        _render(path)
    px = _load(path)
    if bg is not None:
        px = _over(px, bg)
        _save(px, path)
    if preview:
        _preview(px)
    return f"icon {size}x{size} -> {path}"


def _blur(a, r):
    """Three box blurs (about a gaussian of radius ~1.7 r), zeros outside the image."""
    for _ in range(3):
        for ax in (0, 1):
            pad = [(r + 1, r) if i == ax else (0, 0) for i in range(a.ndim)]
            c = np.cumsum(np.pad(a, pad), axis=ax)
            a = (np.take(c, range(2 * r + 1, c.shape[ax]), ax) - np.take(c, range(c.shape[ax] - 2 * r - 1), ax)) / (2 * r + 1)
    return a


def glow(path, strength=1.0, radius=0.05, threshold=0.75, out=None, preview=True):
    """Bloom on a transparent PNG that stays transparent: bright pixels (emissive parts) spill a soft halo whose
    alpha is kept, so the glow shows on any background. radius is a fraction of the image size."""
    px = _load(path)
    a = px[..., 3:]
    prem = px[..., :3] * a
    mask = np.clip((prem.max(-1, keepdims=True) - threshold) / max(1 - threshold, 1e-6), 0, 1)
    g = np.clip(_blur(prem * mask, max(1, round(radius * max(px.shape[:2]) / 1.7))) * strength, 0, 1)
    out_a = a + g.max(-1, keepdims=True) * (1 - a)
    res = np.concatenate([np.clip((1 - (1 - prem) * (1 - g)) / np.maximum(out_a, 1e-6), 0, 1), out_a], -1)
    path = _save(res, _out(out, "glow") if out else path)
    if preview:
        _preview(res)
    return f"glow -> {path} ({int((out_a > 0.02).sum() - (a > 0.02).sum())} px of halo)"


def pixelate(path, colors=16, outline="#1a1020", out=None, preview=True):
    """Pixel art from any small transparent render (e.g. sprite_sheet(size=32)): hard alpha, a k-means palette of
    `colors` shared by the whole image, and a 1 px outline (None for none)."""
    px = _load(path)
    solid = px[..., 3] > 0.5
    rgb = px[..., :3][solid]
    res = np.zeros_like(px)
    if len(rgb):
        fit = rgb[np.linspace(0, len(rgb) - 1, min(len(rgb), 20000)).astype(int)]
        fit = fit[np.argsort(fit @ [0.3, 0.59, 0.11])]
        c = fit[np.linspace(0, len(fit) - 1, min(colors, len(fit))).astype(int)]  # start spread over brightness
        for _ in range(15):
            lab = ((fit[:, None] - c[None]) ** 2).sum(-1).argmin(1)
            c = np.array([fit[lab == i].mean(0) if (lab == i).any() else c[i] for i in range(len(c))])
        lab = np.concatenate([((ch[:, None] - c[None]) ** 2).sum(-1).argmin(1) for ch in np.array_split(rgb, len(rgb) // 65536 + 1)])
        res[solid, :3], res[solid, 3] = c[lab], 1
    if outline is not None:
        s = np.pad(solid, 1)
        edge = ~solid & (s[:-2, 1:-1] | s[2:, 1:-1] | s[1:-1, :-2] | s[1:-1, 2:])
        res[edge] = (*_rgb(outline), 1)
    path = _save(res, _out(out, "pixel") if out else path)
    if preview:
        h, w = res.shape[:2]
        k = max(1, 384 // max(w, h))
        _preview(res.repeat(k, 0).repeat(k, 1))  # blown up with hard pixels
    n = len(np.unique(res[res[..., 3] > 0][:, :3], axis=0))
    return f"pixel art {res.shape[1]}x{res.shape[0]}, {n} colours -> {path}"


VARIANT_ANGLES = ((35, 20), (-35, 20), (20, 10), (50, 30), (0, 12))
VARIANT_BGS = ("#2b6cb0", "#ffd166", "#ef476f", "#06d6a0", "#1e293b", "#ffffff", "#8338ec", "#ff8c42")


def icon_variants(objects=None, folder=None, n=10, size=512, seed=0, engine="eevee"):
    """N store-icon variants for A/B tests (angle, background colour, key light side): PNGs plus one contact sheet."""
    import itertools
    import random

    keep = _objs(objects)
    folder = folder or tempfile.mkdtemp(prefix="draco_icons_")
    os.makedirs(folder, exist_ok=True)
    combos = list(itertools.product(VARIANT_ANGLES, (-45, 45), VARIANT_BGS))
    random.Random(seed).shuffle(combos)
    combos = sorted(combos[:n], key=lambda c: (c[0], c[1]))  # same angle and light share one render
    renders, thumbs = {}, []
    for i, ((yaw, pitch), key, bg) in enumerate(combos, 1):
        if (yaw, pitch, key) not in renders:
            tmp = _out(None, "variant")
            with _studio(keep, (size, size), yaw, pitch, engine=engine, key=key):
                _render(tmp)
            renders[(yaw, pitch, key)] = _load(tmp)
            os.remove(tmp)
        px = _over(renders[(yaw, pitch, key)], bg)
        _save(px, os.path.join(folder, f"icon_{i:02d}_yaw{yaw}_pitch{pitch}_{'left' if key < 0 else 'right'}_{bg[1:]}.png"))
        thumbs.append(px[::4, ::4])
    t = size // 4 + (size % 4 > 0)
    cols = min(5, len(thumbs))
    rows = math.ceil(len(thumbs) / cols)
    sheet = np.ones((rows * (t + 8), cols * (t + 8), 4), dtype=np.float32)
    for i, th in enumerate(thumbs):
        r_, c_ = divmod(i, cols)
        y = (rows - 1 - r_) * (t + 8) + 4
        sheet[y:y + th.shape[0], c_ * (t + 8) + 4:c_ * (t + 8) + 4 + th.shape[1]] = th
    sheet_path = _save(sheet, os.path.join(folder, "variants_sheet.png"))
    _preview(sheet, 768)
    return f"{len(combos)} icon variants ({len(renders)} renders) in {folder}; sheet {sheet_path}"


def store_shots(objects=None, folder=None, device="phone", angles=((35, 20), (-35, 12), (0, 5)), bg="#1e293b",
                engine="eevee"):
    """Store screenshots, one per (yaw, pitch) angle, on a solid background; device phone/iphone/tablet/landscape or (w, h)."""
    keep = _objs(objects)
    size = DEVICES.get(device, device) if isinstance(device, str) else tuple(device)
    folder = folder or tempfile.mkdtemp(prefix="draco_store_")
    os.makedirs(folder, exist_ok=True)
    paths, shots = [], []
    for i, (yaw, pitch) in enumerate(angles):
        p = os.path.join(folder, f"shot_{i + 1}_{size[0]}x{size[1]}.png")
        with _studio(keep, size, yaw, pitch, engine=engine, margin=1.1):
            _render(p)
        px = _over(_load(p), bg)
        _save(px, p)
        paths.append(p)
        shots.append(px[::4, ::4])
    _preview(np.concatenate([np.pad(s, ((0, 0), (0, 8), (0, 0)), constant_values=1) for s in shots], axis=1))
    return f"{len(paths)} store shots {size[0]}x{size[1]} in {folder}"


def sprite_sheet(obj, action=None, frames=8, size=128, path=None, yaw=90, pitch=0, columns=8, engine="eevee"):
    """Sprite sheet PNG of an animation: `frames` evenly spaced frames, side view by default, transparent, framed for all frames."""
    rig = bpy.data.objects[obj] if isinstance(obj, str) else obj
    scene = bpy.context.scene
    saved_frame = scene.frame_current
    ad = rig.animation_data
    saved_action = ad.action if ad else None
    if action is not None:
        rig.animation_data_create()
        rig.animation_data.action = bpy.data.actions[action] if isinstance(action, str) else action
    act = rig.animation_data.action if rig.animation_data else None
    f0, f1 = (int(act.frame_range[0]), int(act.frame_range[1])) if act else (scene.frame_start, scene.frame_end)
    # a looping clip repeats its first frame at the end; leave that one out
    picks = [round(f0 + (f1 - f0) * i / frames) for i in range(frames)]
    keep = _objs([rig])
    path = _out(path, "sprites")
    cells = []
    try:
        pts = []
        for f in picks:
            scene.frame_set(f)
            pts += _corners(keep)
        with _studio(keep, (size, size), yaw, pitch, pts=pts, engine=engine):
            for f in picks:
                scene.frame_set(f)
                cells.append(_load(_render(_out(None, "cell"))))
    finally:
        scene.frame_set(saved_frame)
        if rig.animation_data:
            rig.animation_data.action = saved_action
    cols, rows = _sheet(cells, columns, size, path)
    return f"sprite sheet {frames} frames {cols}x{rows} of {size}px -> {path}"


def _sheet(cells, columns, size, path):
    cols = min(columns, len(cells))
    rows = math.ceil(len(cells) / cols)
    sheet = np.zeros((rows * size, cols * size, 4), dtype=np.float32)
    for i, c in enumerate(cells):
        r_, c_ = divmod(i, cols)
        y = (rows - 1 - r_) * size  # first frame top-left (Blender rows run bottom-up)
        sheet[y:y + size, c_ * size:(c_ + 1) * size] = c
    _save(sheet, path)
    _preview(sheet)
    return cols, rows


def _fx_cells(cells, size):
    """Premultiplied linear renders -> straight sRGB cells cropped to one square around the effect in every frame.
    Flames only emit (no alpha in a transparent render), so alpha is the larger of coverage and brightness."""
    a = np.clip(np.maximum(cells[..., 3], cells[..., :3].max(-1)), 0, 1)
    rgb = np.clip(cells[..., :3] / np.maximum(a[..., None], 1e-4), 0, 1)
    rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)  # Standard view: sRGB curve
    cells = np.concatenate([rgb, a[..., None]], -1).astype(np.float32)
    ys, xs = np.nonzero(a.max(0) > 0.02)
    n, h, w = a.shape
    if len(ys):
        side = int(max(ys.max() - ys.min(), xs.max() - xs.min()) * 1.1) + 2
        cy, cx = (ys.max() + ys.min()) // 2, (xs.max() + xs.min()) // 2
        pad = np.zeros((n, h + 2 * side, w + 2 * side, 4), np.float32)
        pad[:, side:side + h, side:side + w] = cells
        y0, x0 = cy - side // 2 + side, cx - side // 2 + side
        cells = pad[:, y0:y0 + side, x0:x0 + side]
    out = []
    for c in cells:
        img = bpy.data.images.new("draco_fx_cell", c.shape[1], c.shape[0], alpha=True)
        img.pixels.foreach_set(c.ravel())
        img.scale(size, size)
        px = np.empty(size * size * 4, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        out.append(px.reshape(size, size, 4))
    return out


# kind: (Mantaflow flow type, frames the flow runs (0 = all), outward speed, domain (x, y, z) m, volume density,
# emitter radius, burning rate)
_FX = {"fire": ("FIRE", 0, 0.0, (1.6, 1.6, 3.0), 5.0, 0.25, 0.75),
       "smoke": ("SMOKE", 0, 0.0, (1.6, 1.6, 3.0), 5.0, 0.25, 0.75),
       "explosion": ("BOTH", 6, 3.0, (3.0, 3.0, 3.0), 10.0, 0.4, 0.35)}


def flipbook(path=None, kind="fire", frames=16, columns=4, size=128, length=48, resolution=48, engine="eevee"):
    """Simulate fire, smoke or an explosion with Mantaflow and render `frames` of its `length` to a transparent
    flipbook sheet (first frame top-left, `columns` wide) for a particle system's texture sheet animation. Name it
    T_FX_<name>_<cols>x<rows>.png and the Unity import script builds the particle prefab. Scene is put back after."""
    import shutil

    if kind not in _FX:
        raise ValueError(f"kind is one of {', '.join(_FX)}")
    flow_type, burst, speed, dom, density, radius, burn = _FX[kind]
    scene = bpy.context.scene
    saved = (scene.frame_current, scene.frame_start, scene.frame_end)
    cache = tempfile.mkdtemp(prefix="draco_fx_")
    path = _out(path, f"T_FX_{kind.title()}_{min(columns, frames)}x{math.ceil(frames / min(columns, frames))}")
    made = []

    def obj(name, bm):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        scene.collection.objects.link(o)
        made.append(o)
        return o

    try:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius)
        em = obj("DracoFX_Emitter", bm)
        em.location.z = 0.3 if burst == 0 else dom[2] / 2
        fs = em.modifiers.new("Fluid", "FLUID")
        fs.fluid_type = "FLOW"
        fl = fs.flow_settings
        fl.flow_type, fl.flow_behavior, fl.surface_distance = flow_type, "INFLOW", 1.0
        if speed:
            fl.use_initial_velocity, fl.velocity_normal = True, speed
        if burst:
            for f, on in ((1, True), (burst, True), (burst + 1, False)):
                fl.use_inflow = on
                fl.keyframe_insert("use_inflow", frame=f)
        em.hide_render = True

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=dom, verts=bm.verts)
        bmesh.ops.translate(bm, vec=(0, 0, dom[2] / 2), verts=bm.verts)
        domain = obj("DracoFX_Domain", bm)
        ds = domain.modifiers.new("Fluid", "FLUID")
        ds.fluid_type = "DOMAIN"
        d = ds.domain_settings
        d.domain_type, d.resolution_max, d.cfl_condition, d.burning_rate = "GAS", resolution, 4.0, burn
        d.cache_directory, d.cache_type = cache, "REPLAY"
        d.cache_frame_start, d.cache_frame_end = 1, length
        m = bpy.data.materials.new("DracoFX_Volume")
        nt = m.node_tree if bpy.app.version >= (5, 0, 0) else (setattr(m, "use_nodes", True) or m.node_tree)
        nt.nodes.clear()
        vol, out = nt.nodes.new("ShaderNodeVolumePrincipled"), nt.nodes.new("ShaderNodeOutputMaterial")
        vol.inputs["Density"].default_value = density
        vol.inputs["Blackbody Intensity"].default_value = 0.0 if kind == "smoke" else 1.0
        vol.inputs["Color"].default_value = (0.3, 0.3, 0.32, 1)
        nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
        domain.data.materials.append(m)

        scene.frame_start, scene.frame_end = 1, length
        picks = {round(1 + (length - 1) * i / max(frames - 1, 1)) for i in range(frames)}
        cells = []
        big = size * 2
        with _studio({domain}, (big, big), yaw=0, pitch=0, engine=engine, margin=1.0):
            with suppress(AttributeError):
                scene.eevee.volumetric_tile_size = "2"
            r = scene.render
            fmt = (r.image_settings.file_format, r.image_settings.color_mode)
            r.image_settings.file_format, r.image_settings.color_mode = "OPEN_EXR", "RGBA"
            try:
                for f in range(1, length + 1):
                    scene.frame_set(f)  # REPLAY cache: the sim steps forward frame by frame
                    if f in picks:
                        r.filepath = _out(None, "fx", "exr")
                        with quiet():
                            bpy.ops.render.render(write_still=True)
                        cells.append(_load(r.filepath))  # scene-linear, premultiplied
            finally:
                r.image_settings.file_format, r.image_settings.color_mode = fmt
        cols, rows = _sheet(_fx_cells(np.array(cells), size), columns, size, path)
    finally:
        for o in made:
            me = o.data
            bpy.data.objects.remove(o)
            bpy.data.meshes.remove(me)
        m = bpy.data.materials.get("DracoFX_Volume")
        if m:
            bpy.data.materials.remove(m)
        scene.frame_start, scene.frame_end = saved[1], saved[2]
        scene.frame_set(saved[0])
        shutil.rmtree(cache, ignore_errors=True)
    return f"{kind} flipbook {len(cells)} frames {cols}x{rows} of {size}px -> {path}"


def _res(size, aspect):
    """"16:9" / "9:16" / "1:1" with `size` the short side, both even (H.264)."""
    w, h = (float(v) for v in aspect.split(":"))
    long_side = round(size * max(w, h) / min(w, h)) // 2 * 2
    return (long_side, size // 2 * 2) if w >= h else (size // 2 * 2, long_side)


def turntable(objects=None, path=None, seconds=4, fps=30, size=720, pitch=20, engine="eevee", background=False, aspect="1:1"):
    """Turntable MP4 orbiting the model once; aspect "9:16" for Shorts/Reels/TikTok, size = short side.
    background=True renders it as a draco.jobs job and returns the Job."""
    path = _out(path, "turntable", "mp4")
    if background:
        from . import jobs

        names = [o.name for o in _objs(objects)] if objects is not None else None
        return jobs.start(f"result = draco.render.turntable({names!r}, {path!r}, {seconds}, {fps}, {size}, {pitch}, "
                          f"{engine!r}, aspect={aspect!r})", name=f"turntable_{len(jobs.JOBS) + 1}")
    keep = _objs(objects)
    scene = bpy.context.scene
    r = scene.render
    frames = max(2, int(seconds * fps))
    saved = (scene.frame_start, scene.frame_end, r.fps)
    pts = _corners(keep)
    c = sum(pts, Vector()) / len(pts)
    # the camera rigs around a spinning pivot so the model never moves; framed for every angle
    radius = max((q - c).length for q in pts)
    ring = [c + Vector((math.cos(a) * radius, math.sin(a) * radius, z - c.z)) for a in np.linspace(0, 2 * math.pi, 16)
            for z in (min(q.z for q in pts), max(q.z for q in pts))]
    pivot = bpy.data.objects.new("DracoTurntable", None)
    scene.collection.objects.link(pivot)
    pivot.location = c
    try:
        with _studio(keep, _res(size, aspect), 0, pitch, pts=ring, engine=engine) as cam:
            bpy.context.view_layer.update()  # matrix_world is stale until then; parenting below would pin the camera at 0,0,0
            lights = [o for o in scene.objects if o.name.startswith("DracoStudio")]  # camera and lights orbit together
            for o in lights:
                mw = o.matrix_world.copy()
                o.parent = pivot
                o.matrix_parent_inverse = pivot.matrix_world.inverted()
                o.matrix_world = mw
            fc = pivot.driver_add("rotation_euler", 2)
            fc.driver.expression = f"(frame - {scene.frame_start}) * {2 * math.pi / frames}"
            scene.frame_end = scene.frame_start + frames - 1
            r.fps = fps
            _mp4(path)
            for o in lights:
                o.parent = None
    finally:
        bpy.data.objects.remove(pivot)
        scene.frame_start, scene.frame_end, r.fps = saved
    w, h = _res(size, aspect)
    return f"turntable {frames} frames {w}x{h} {fps}fps -> {path} ({os.path.getsize(path) // 1024} KB)"


def _mp4(path):
    """Render the scene's frame range to an H.264 MP4 at path, then put the output settings back."""
    r = bpy.context.scene.render
    saved = (r.image_settings.file_format, r.filepath)
    try:
        with suppress(AttributeError, TypeError):
            r.image_settings.media_type = "VIDEO"  # 5.0+
        r.image_settings.file_format = "FFMPEG"
        r.ffmpeg.format = "MPEG4"
        r.ffmpeg.codec = "H264"
        r.ffmpeg.constant_rate_factor = "HIGH"
        r.filepath = path
        with quiet():
            bpy.ops.render.render(animation=True)
    finally:
        with suppress(AttributeError, TypeError):
            r.image_settings.media_type = "IMAGE"
        with suppress(TypeError):
            r.image_settings.file_format = saved[0]
        r.filepath = saved[1]
    # Blender may append the frame range to the name
    if not os.path.exists(path):
        stem = os.path.splitext(path)[0]
        found = [f for f in os.listdir(os.path.dirname(path)) if os.path.join(os.path.dirname(path), f).startswith(stem)]
        if found:
            os.replace(os.path.join(os.path.dirname(path), found[0]), path)


def video(path=None, size=720, engine="eevee", background=False, aspect="16:9"):
    """MP4 of the scene's frame range through its cameras (markers switch shots, see draco.camera); size = short side,
    aspect "9:16" for vertical clips; background=True: a job."""
    path = _out(path, "video", "mp4")
    if background:
        from . import jobs

        return jobs.start(f"result = draco.render.video({path!r}, {size}, {engine!r}, aspect={aspect!r})",
                          name=f"video_{len(jobs.JOBS) + 1}")
    scene = bpy.context.scene
    r = scene.render
    saved = (r.resolution_x, r.resolution_y, r.resolution_percentage, r.engine)
    if not scene.camera:
        return "video failed: no camera; make shots with draco.camera.sequence"
    try:
        (r.resolution_x, r.resolution_y), r.resolution_percentage = _res(size, aspect), 100
        _engine(r, engine)
        _mp4(path)
    finally:
        r.resolution_x, r.resolution_y, r.resolution_percentage, r.engine = saved
    n = scene.frame_end - scene.frame_start + 1
    w, h = _res(size, aspect)
    return f"video {n} frames {w}x{h} {r.fps}fps -> {path} ({os.path.getsize(path) // 1024} KB)"


def panorama(path=None, location=None, size=2048, samples=64):
    """360 equirectangular PNG (size x size/2, Cycles) from `location`: default the scene camera, else 1.7 m above the
    middle of the scene. For skyboxes, VR viewers and 360 posts; the image centre looks along the camera (or +Y)."""
    scene = bpy.context.scene
    r = scene.render
    src = scene.camera
    if location is None and src is None:
        pts = _corners(_objs(None)) or [Vector()]
        c = sum(pts, Vector()) / len(pts)
        location = (c.x, c.y, min(p.z for p in pts) + 1.7)
    cam = bpy.data.objects.new("DracoPano", bpy.data.cameras.new("DracoPano"))
    scene.collection.objects.link(cam)
    cam.data.type = "PANO"
    if hasattr(cam.data, "panorama_type"):
        cam.data.panorama_type = "EQUIRECTANGULAR"
    else:  # Blender < 4.0 kept it under cycles
        cam.data.cycles.panorama_type = "EQUIRECTANGULAR"
    yaw = src.matrix_world.to_euler().z if src else 0.0
    cam.location = location if location is not None else src.matrix_world.translation
    cam.rotation_euler = (math.pi / 2, 0, yaw)  # level horizon, facing where the camera faced
    saved = (r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.film_transparent, scene.cycles.samples)
    path = _out(path, "panorama")
    try:
        scene.camera = cam
        r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage = "CYCLES", size, size // 2, 100
        r.film_transparent, scene.cycles.samples = False, samples
        _render(path)
    finally:
        scene.camera = src
        r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.film_transparent, scene.cycles.samples = saved
        data = cam.data
        bpy.data.objects.remove(cam)
        bpy.data.cameras.remove(data)
    px = _load(path)
    _preview(px)
    return f"panorama {size}x{size // 2} -> {path}"


def product(objects=None, path=None, size=1024, bg="#ffffff", yaw=35, pitch=15, samples=64, preview=True):
    """Product shot: soft studio light, the model on `bg` (white) with its soft contact shadow (Cycles shadow catcher)."""
    import bmesh

    keep = _objs(objects)
    pts = _corners(keep)
    lo = min(p.z for p in pts)
    span = max((p - q).length for p in pts for q in pts[:8]) or 1.0
    me = bpy.data.meshes.new("DracoFloor")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, size=span * 10)
    bm.to_mesh(me)
    bm.free()
    floor = bpy.data.objects.new("DracoFloor", me)
    bpy.context.scene.collection.objects.link(floor)
    floor.location = (sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts), lo - span * 1e-3)  # flat parts would z-fight
    floor.is_shadow_catcher = True
    path = _out(path, "product")
    sc = bpy.context.scene
    saved = sc.cycles.samples
    try:
        sc.cycles.samples = samples
        with _studio(keep | {floor}, (size, size), yaw, pitch, pts=pts, engine="cycles"):
            for name in ("DracoStudioFill", "DracoStudioRim"):  # one soft key shadow, like a softbox overhead
                bpy.data.objects[name].data.use_shadow = False
            _render(path)
    finally:
        sc.cycles.samples = saved
        bpy.data.objects.remove(floor)
        bpy.data.meshes.remove(me)
    px = _over(_load(path), bg)
    _save(px, path)
    if preview:
        _preview(px)
    return f"product {size}x{size} on {bg} -> {path}"
