"""Viewport screenshots, only when a script asks for one."""

import os
import tempfile
import time
from contextlib import suppress

import bpy

from . import _runtime
from ._runtime import quiet


def _view3d():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region is not None:
                    return window, area, region
    return None


def _capture(size=384, frame=True, shading="MATERIAL", overlays=False, fmt="jpeg", angle=None):
    """Grab the viewport to a temp file. Returns (path, None) or (None, error)."""
    found = _view3d()
    restore = []
    if found:
        window, area, region = found
        space = area.spaces.active
        with suppress(Exception):
            restore.append((space.shading, "type", space.shading.type))
            restore.append((space.shading, "show_xray", space.shading.show_xray))
            restore.append((space.overlay, "show_overlays", space.overlay.show_overlays))
            rv3d = space.region_3d  # framing moves the user's view; put it back afterwards
            restore.append((rv3d, "view_location", rv3d.view_location.copy()))
            restore.append((rv3d, "view_distance", rv3d.view_distance))
            if shading:
                space.shading.type = shading
            space.shading.show_xray = False
            space.overlay.show_overlays = overlays
            if angle is not None:
                import math
                import mathutils

                rv3d = space.region_3d
                restore.append((rv3d, "view_rotation", rv3d.view_rotation.copy()))
                restore.append((rv3d, "view_perspective", rv3d.view_perspective))
                yaw, pitch = angle
                rv3d.view_perspective = "PERSP"
                rv3d.view_rotation = mathutils.Euler((math.radians(pitch), 0, math.radians(-yaw))).to_quaternion()
        with suppress(Exception), quiet(), bpy.context.temp_override(window=window, area=area, region=region):
            if frame:
                if bpy.context.selected_objects:
                    bpy.ops.view3d.view_selected()
                else:
                    bpy.ops.view3d.view_all(center=False)
                bpy.ops.view3d.zoom(delta=-1)  # one step back so nothing touches the edges
            # The capture reads the last drawn frame; draw one now so it shows this script's changes.
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
    ext = "jpg" if fmt.lower() in ("jpg", "jpeg") else "png"
    path = os.path.join(tempfile.gettempdir(), f"draco_snap_{time.time_ns()}.{ext}")
    with quiet():
        r = _runtime.server().get_viewport_screenshot(max_size=size, filepath=path,
                                                      format="jpeg" if ext == "jpg" else "png")
    for obj, attr, value in reversed(restore):
        with suppress(Exception):
            setattr(obj, attr, value)
    if isinstance(r, dict) and r.get("error"):
        return None, r["error"]
    return path, None


def viewport(size=384, frame=True, shading="MATERIAL", overlays=False, fmt="jpeg", angle=None):
    """Screenshot the 3D viewport (JPEG, longest side = size px), framed, no gizmos; angle=(yaw, pitch) degrees, e.g. (35, 65) front-left."""
    path, err = _capture(size, frame, shading, overlays, fmt, angle)
    if err:
        return f"snap failed: {err}"
    _runtime.add_image(path)
    return f"snapshot {size}px attached"


def _save_jpeg(canvas, name):
    """Write a (h, w, 4) float RGBA array to a temp JPEG; returns its path."""
    h, w = canvas.shape[:2]
    out = bpy.data.images.new(name, w, h, alpha=False)
    out.pixels.foreach_set(canvas.ravel())
    path = os.path.join(tempfile.gettempdir(), f"{name}_{time.time_ns()}.jpg")
    out.filepath_raw = path
    out.file_format = "JPEG"
    out.save()
    bpy.data.images.remove(out)
    return path


SHEET_VIEWS = {"front": (0, 88), "right": (-90, 88), "top": (0, 0), "3/4": (35, 65)}


def sheet(size=768, views=("front", "right", "top", "3/4"), shading="MATERIAL", isolate=True):
    """One 2x2 contact sheet of four views (front, right, top, 3/4); with a selection, only the selected objects show."""
    import numpy as np

    keep = set(bpy.context.selected_objects)
    for o in list(keep):
        keep |= set(o.children_recursive)
        if o.parent:
            keep.add(o.parent)
    hidden = [o for o in bpy.context.view_layer.objects if keep and isolate and o not in keep and not o.hide_get()]
    for o in hidden:
        o.hide_set(True)
    shots = []
    try:
        for v in views[:4]:
            path, err = _capture(size // 2, True, shading, False, "png", SHEET_VIEWS.get(v, v))
            if err:
                return f"sheet failed: {err}"
            shots.append(path)
    finally:
        for o in hidden:
            o.hide_set(False)
    imgs = [bpy.data.images.load(p) for p in shots]
    try:
        w = max(i.size[0] for i in imgs)
        h = max(i.size[1] for i in imgs)
        canvas = np.full((2 * h, 2 * w, 4), 1.0, dtype=np.float32)
        # Blender rows run bottom-up: the first two views go on the top row
        spots = [(h, 0), (h, w), (0, 0), (0, w)]
        for img, (y, x) in zip(imgs, spots):
            iw, ih = img.size
            px = np.empty(iw * ih * 4, dtype=np.float32)
            img.pixels.foreach_get(px)
            canvas[y:y + ih, x:x + iw] = px.reshape(ih, iw, 4)
        canvas[h - 1:h + 1, :, :3] = 1.0  # thin white gutters
        canvas[:, w - 1:w + 1, :3] = 1.0
        path = _save_jpeg(canvas, "draco_sheet")
    finally:
        for img in imgs:
            bpy.data.images.remove(img)
        for p in shots:
            with suppress(OSError):
                os.remove(p)
    _runtime.add_image(path)
    return f"sheet {2 * w}x{2 * h} attached ({', '.join(str(v) for v in views[:4])})"


def compare(view=None, size=512, shading="MATERIAL"):
    """Reference on the left, the model on the right, one image, same view and framing; view picks the reference (front/side/...)."""
    import numpy as np
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector

    from . import ref as _ref

    r = _ref._find(view)
    if r is None:
        return f"compare failed: no {view + ' ' if view else ''}reference, add one with draco.ref.load"
    found = _view3d()
    if not found:
        return "compare failed: No 3D viewport found"
    _, area, region = found
    rv3d = area.spaces.active.region_3d
    saved = [(a, getattr(rv3d, a)) for a in ("view_perspective", "view_rotation", "view_location", "view_distance")]
    saved = [(a, v.copy() if hasattr(v, "copy") else v) for a, v in saved]
    refs = [o for o in bpy.context.scene.objects if "draco_ref" in o and not o.hide_get()]
    pts = _ref._corners(r)
    for o in refs:
        o.hide_set(True)
    try:
        # look straight at the reference, the way it faces, with its whole rectangle in frame
        rv3d.view_perspective = "ORTHO"
        rv3d.view_rotation = r.matrix_world.to_quaternion()
        rv3d.view_location = sum(pts, Vector()) / 4
        rv3d.view_distance = max((pts[1] - pts[0]).length, (pts[3] - pts[0]).length) * 1.2
        path, err = _capture(size * 2, False, shading, False, "png")
        if err:
            return f"compare failed: {err}"
        px = [location_3d_to_region_2d(region, rv3d, p) for p in pts]
    finally:
        for o in refs:
            o.hide_set(False)
        for a, v in saved:
            setattr(rv3d, a, v)
    shot = bpy.data.images.load(path)
    tmp = r.data.copy()
    try:
        sw, sh = shot.size
        k = sw / region.width
        x0, x1 = (max(0, min(sw, round(f(p.x for p in px) * k))) for f in (min, max))
        y0, y1 = (max(0, min(sh, round(f(p.y for p in px) * k))) for f in (min, max))
        cw, ch = x1 - x0, y1 - y0
        if cw < 2 or ch < 2:
            return "compare failed: reference is out of view"
        model = np.empty(sw * sh * 4, dtype=np.float32)
        shot.pixels.foreach_get(model)
        model = model.reshape(sh, sw, 4)[y0:y1, x0:x1]
        tmp.scale(cw, ch)
        pic = np.empty(cw * ch * 4, dtype=np.float32)
        tmp.pixels.foreach_get(pic)
        pic = pic.reshape(ch, cw, 4)
        pic[..., :3] = pic[..., :3] * pic[..., 3:] + (1 - pic[..., 3:])  # transparent -> white
        canvas = np.ones((ch, 2 * cw + 4, 4), dtype=np.float32)  # 4px white gutter
        canvas[:, :cw] = pic
        canvas[:, cw + 4:] = model
        canvas[..., 3] = 1
        out = _save_jpeg(canvas, "draco_compare")
    finally:
        bpy.data.images.remove(shot)
        bpy.data.images.remove(tmp)
        with suppress(OSError):
            os.remove(path)
    _runtime.add_image(out)
    return f"compare {r['draco_ref']} {2 * cw + 4}x{ch} attached (reference left, model right)"


_BEFORE = {}


def _view_state():
    found = _view3d()
    if not found:
        return None
    rv3d = found[1].spaces.active.region_3d
    return {a: (lambda v: v.copy() if hasattr(v, "copy") else v)(getattr(rv3d, a))
            for a in ("view_perspective", "view_rotation", "view_location", "view_distance")}


def _pixels(path):
    import numpy as np

    img = bpy.data.images.load(path)
    try:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        return px.reshape(h, w, 4)
    finally:
        bpy.data.images.remove(img)


def _highlight(a, b, threshold=0.08):
    """Before | after side by side; on the after half changed pixels go red, the rest dims, a box frames the change."""
    import numpy as np

    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    a, b = a[:h, :w], b[:h, :w]
    changed = np.abs(a[..., :3] - b[..., :3]).max(axis=2) > threshold
    after = b.copy()
    after[..., :3] = np.where(changed[..., None], after[..., :3] * 0.4 + np.array([0.6, 0.0, 0.0]), after[..., :3] * 0.45)
    ys, xs = np.nonzero(changed)
    if len(ys):
        y0, y1, x0, x1 = max(ys.min() - 3, 0), min(ys.max() + 3, h - 1), max(xs.min() - 3, 0), min(xs.max() + 3, w - 1)
        for sl in ((slice(y0, y0 + 2), slice(x0, x1)), (slice(y1 - 1, y1 + 1), slice(x0, x1)),
                   (slice(y0, y1), slice(x0, x0 + 2)), (slice(y0, y1), slice(x1 - 1, x1 + 1))):
            after[sl][..., :3] = (1.0, 0.85, 0.0)
    canvas = np.concatenate([a, np.ones((h, 4, 4), np.float32), after], axis=1)
    canvas[..., 3] = 1.0
    return canvas, float(changed.mean())


def before(size=512, shading="MATERIAL"):
    """Remember the viewport as it looks now; draco.snap.diff() after your edits shows what changed."""
    path, err = _capture(size, False, shading, False, "png")
    if err:
        return f"before failed: {err}"
    _BEFORE.update(path=path, view=_view_state(), size=size, shading=shading)
    return "before captured; make the change, then draco.snap.diff()"


def diff(threshold=0.08):
    """One image: the before shot and the current view from the same angle, changed areas in red with a box."""
    if not _BEFORE:
        return "diff failed: call draco.snap.before() first"
    found = _view3d()
    if found and _BEFORE.get("view"):
        rv3d = found[1].spaces.active.region_3d
        for a, v in _BEFORE["view"].items():
            setattr(rv3d, a, v)
    path, err = _capture(_BEFORE["size"], False, _BEFORE["shading"], False, "png")
    if err:
        return f"diff failed: {err}"
    try:
        canvas, share = _highlight(_pixels(_BEFORE["path"]), _pixels(path))
    finally:
        for p in (path, _BEFORE.pop("path")):
            with suppress(OSError):
                os.remove(p)
        _BEFORE.clear()
    _runtime.add_image(_save_jpeg(canvas, "draco_diff"))
    return f"diff attached: {share:.1%} of the view changed" if share else "diff attached: no visible change"
