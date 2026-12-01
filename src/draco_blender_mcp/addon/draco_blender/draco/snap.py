"""Viewport screenshots, only when a script asks for one."""

import os
import tempfile
import time

from . import _runtime


def viewport(size=512):
    """Screenshot the 3D viewport (longest side = size px), attached to this call's result."""
    path = os.path.join(tempfile.gettempdir(), f"draco_snap_{int(time.time() * 1000)}.png")
    r = _runtime.server().get_viewport_screenshot(max_size=size, filepath=path, format="png")
    if isinstance(r, dict) and r.get("error"):
        return f"snap failed: {r['error']}"
    _runtime.add_image(path)
    return f"snapshot {size}px attached"
