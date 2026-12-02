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
