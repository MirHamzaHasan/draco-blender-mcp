"""Viewport screenshots, only when a script asks for one."""

import os
import tempfile
import time
from contextlib import suppress

import bpy

from . import _runtime


def _view3d():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region is not None:
                    return window, area, region
    return None


def viewport(size=512, frame=True, shading="MATERIAL"):
    """Screenshot the 3D viewport (longest side = size px), framed on the scene, attached to this call's result."""
    found = _view3d()
    if found:
        window, area, region = found
        space = area.spaces.active
        with suppress(Exception):
            if shading:
                space.shading.type = shading
            space.shading.show_xray = False
        if frame:
            with suppress(Exception), bpy.context.temp_override(window=window, area=area, region=region):
                if bpy.context.selected_objects:
                    bpy.ops.view3d.view_selected()
                else:
                    bpy.ops.view3d.view_all(center=False)
        # The capture reads the last drawn frame; draw one now so it shows this script's changes.
        with suppress(Exception), bpy.context.temp_override(window=window, area=area, region=region):
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
    path = os.path.join(tempfile.gettempdir(), f"draco_snap_{int(time.time() * 1000)}.png")
    r = _runtime.server().get_viewport_screenshot(max_size=size, filepath=path, format="png")
    if isinstance(r, dict) and r.get("error"):
        return f"snap failed: {r['error']}"
    _runtime.add_image(path)
    return f"snapshot {size}px attached"
