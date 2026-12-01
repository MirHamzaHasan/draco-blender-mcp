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


def viewport(size=384, frame=True, shading="MATERIAL", overlays=False, fmt="jpeg", angle=None):
    """Screenshot the 3D viewport (JPEG, longest side = size px), framed, no gizmos; angle=(yaw, pitch) degrees, e.g. (35, 65) front-left."""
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
    path = os.path.join(tempfile.gettempdir(), f"draco_snap_{int(time.time() * 1000)}.{ext}")
    with quiet():
        r = _runtime.server().get_viewport_screenshot(max_size=size, filepath=path,
                                                      format="jpeg" if ext == "jpg" else "png")
    for obj, attr, value in restore:
        with suppress(Exception):
            setattr(obj, attr, value)
    if isinstance(r, dict) and r.get("error"):
        return f"snap failed: {r['error']}"
    _runtime.add_image(path)
    return f"snapshot {size}px attached"
