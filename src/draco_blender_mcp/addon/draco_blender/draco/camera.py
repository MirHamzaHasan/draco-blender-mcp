"""Cutscene cameras: shots with eased moves, cut on timeline markers, timed by seconds or by a line of dialogue."""

import math

import bpy
from mathutils import Vector

from .rig import _fcurves

MOVES = ("static", "dolly", "push", "orbit", "rise")


def _bounds(target):
    bpy.context.view_layer.update()  # objects moved in the same script still have a stale matrix_world
    objs = [bpy.data.objects[t] if isinstance(t, str) else t for t in (target if isinstance(target, (list, tuple)) else [target])]
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2, max((hi - lo).length / 2, 0.1)


def _seconds(shot):
    if "seconds" in shot:
        return float(shot["seconds"])
    words = len(str(shot.get("line", "")).split())
    return max(1.5, words / 2.5 + 0.8) if words else 3.0  # ~150 words a minute, plus a beat to react


def sequence(shots, fps=24, lens=35, start=1):
    """Build a cut: shots = [{"move": "dolly", "target": obj, "seconds": 3 | "line": "...", "angle": 30, "shake": 0.2}].
    Moves: static, dolly (in), push (out), orbit, rise. One camera per shot, eased keys, markers cut between them."""
    scene = bpy.context.scene
    scene.render.fps = fps
    for m in [m for m in scene.timeline_markers if m.name.startswith("Shot")]:
        scene.timeline_markers.remove(m)
    f, out = start, []
    for i, shot in enumerate(shots, 1):
        move = shot.get("move", "static")
        if move not in MOVES:
            raise ValueError(f"move must be one of {MOVES}")
        n = max(2, round(_seconds(shot) * fps))
        centre, radius = _bounds(shot["target"])
        name = f"CAM_Shot{i}"
        for old in [bpy.data.objects.get(name), bpy.data.objects.get(name + "_Aim")]:
            if old:
                bpy.data.objects.remove(old)
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        cam.data.lens = shot.get("lens", lens)
        aim = bpy.data.objects.new(name + "_Aim", None)
        for o in (cam, aim):
            scene.collection.objects.link(o)
        aim.location = centre + Vector((0, 0, radius * 0.15))
        tan_v = 18 / cam.data.lens * 9 / 16  # 36 mm spans the long side of 16:9 or 9:16 (sensor fit AUTO): fit the short one
        dist = radius / tan_v * 1.05
        yaw, pitch = math.radians(shot.get("angle", -30)), math.radians(shot.get("pitch", 10))

        def at(yaw_deg, d, h=0.0):
            return aim.location + Vector((math.sin(yaw_deg) * math.cos(pitch), -math.cos(yaw_deg) * math.cos(pitch),
                                          math.sin(pitch) + h)) * d

        a, b = {"static": (at(yaw, dist), at(yaw, dist)),
                "dolly": (at(yaw, dist * 1.6), at(yaw, dist * 0.9)),
                "push": (at(yaw, dist * 0.9), at(yaw, dist * 1.6)),
                "orbit": (at(yaw - 0.5, dist), at(yaw + 0.5, dist)),
                "rise": (at(yaw, dist, -0.25), at(yaw, dist, 0.45))}[move]
        if move == "orbit":  # arc through the middle so the distance holds
            for k, t in enumerate((0.0, 0.5, 1.0)):
                cam.location = at(yaw - 0.5 + t, dist)
                cam.keyframe_insert("location", frame=f + round(t * (n - 1)))
        else:
            cam.location = a
            cam.keyframe_insert("location", frame=f)
            cam.location = b
            cam.keyframe_insert("location", frame=f + n - 1)
        for fc in _fcurves(cam):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"  # eases in and out
        c = cam.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
        if shot.get("shake"):
            aim.keyframe_insert("location", frame=f)
            for fc in _fcurves(aim):
                mod = fc.modifiers.new("NOISE")
                mod.scale, mod.strength = 6.0, shot["shake"] * radius * 0.15
                mod.phase = fc.array_index * 17 + i * 3
        scene.timeline_markers.new(f"Shot{i}", frame=f).camera = cam
        out.append(f"{name} {move} {n / fps:.1f}s (frames {f}-{f + n - 1})" + (f" '{shot['line']}'" if shot.get("line") else ""))
        f += n
    scene.frame_start, scene.frame_end = start, f - 1
    scene.camera = bpy.data.objects["CAM_Shot1"]
    return "\n".join(out + [f"{len(shots)} shots, {(f - start) / fps:.1f}s; render with draco.render.video(path)"])


_KINDS = ("character", "house", "tree", "rock", "crate", "vehicle", "fence")


def storyboard(shots, spacing=8.0, fps=24, lens=35):
    """Previz from a storyboard: shots = [{"subject": "hero:character" or ["hero:character", "car:vehicle"],
    "move": "dolly", "line": "..."}, ...]. Each name becomes one blockout (draco.make.<kind>, a 1 m box for other
    kinds, or the existing object of that name), new ones in a row `spacing` m apart; then sequence() frames each shot
    on its subjects. Render with draco.render.video(path)."""
    from . import make, mat

    made, out = {}, []
    for shot in shots:
        subs = shot.get("subject") or []
        targets = []
        for s in [subs] if isinstance(subs, str) else subs:
            name, _, kind = s.partition(":")
            kind = kind or name
            if name not in made:
                o = bpy.data.objects.get(name)
                if o is None:
                    if kind in _KINDS:
                        o = getattr(make, kind)(seed=len(made))
                    else:
                        o = bpy.data.objects.new(name, make._boxes(name, [(-0.5, -0.5, 0, 0.5, 0.5, 1)],
                                                                   mat.pbr("M_Blockout", (0.6, 0.6, 0.62, 1))))
                        bpy.context.scene.collection.objects.link(o)
                    o.name = name
                    o.location.x = sum(1 for m in made.values() if m.get("draco_blockout")) * spacing
                    o["draco_blockout"] = kind
                made[name] = o
            targets.append(made[name])
        if not targets:
            raise ValueError(f"shot {len(out) + 1} has no subject")
        out.append({**{k: v for k, v in shot.items() if k != "subject"}, "target": targets})
    return sequence(out, fps=fps, lens=lens)
