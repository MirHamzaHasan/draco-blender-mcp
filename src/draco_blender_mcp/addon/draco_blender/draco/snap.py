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
        out = bpy.data.images.new("draco_sheet", 2 * w, 2 * h, alpha=False)
        out.pixels.foreach_set(canvas.ravel())
        path = os.path.join(tempfile.gettempdir(), f"draco_sheet_{time.time_ns()}.jpg")
        out.filepath_raw = path
        out.file_format = "JPEG"
        out.save()
        bpy.data.images.remove(out)
    finally:
        for img in imgs:
            bpy.data.images.remove(img)
        for p in shots:
            with suppress(OSError):
                os.remove(p)
    _runtime.add_image(path)
    return f"sheet {2 * w}x{2 * h} attached ({', '.join(str(v) for v in views[:4])})"
