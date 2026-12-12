"""Production clip tools: simplify curves, trim, check and fix loops, Unity animation events."""

import json
from contextlib import contextmanager

import bpy

from .rig import _fcurves, _get_action, _set_action


def _obj(obj):
    return bpy.data.objects[obj] if isinstance(obj, str) else obj


@contextmanager
def _curves(obj, action):
    """The action's fcurves for this object (action=None: its current one); the current action is put back after."""
    obj = _obj(obj)
    ad = obj.animation_data
    if ad is None or (action is None and ad.action is None):
        raise ValueError(f"{obj.name} has no animation")
    act = bpy.data.actions[action] if isinstance(action, str) else (action or ad.action)
    keep = _get_action(obj)
    _set_action(obj, act)
    try:
        yield act, _fcurves(obj)
    finally:
        _set_action(obj, *keep)


def _keys(fcs):
    return sum(len(fc.keyframe_points) for fc in fcs)


def simplify(obj, tolerance=0.001, action=None):
    """Drop keys the curve doesn't need: each removal is kept only if no frame moves more than `tolerance`
    (radians-ish for rotations, metres for locations). Returns keys before -> after."""
    with _curves(obj, action) as (act, fcs):
        before = _keys(fcs)
        for fc in fcs:
            kp = fc.keyframe_points
            if len(kp) < 3:
                continue
            lo, hi = int(kp[0].co.x), int(kp[-1].co.x)
            ref = [fc.evaluate(f) for f in range(lo, hi + 1)]
            i = 1
            while i < len(kp) - 1:
                k = kp[i]
                saved = (k.co.x, k.co.y, k.interpolation, k.handle_left_type, k.handle_right_type,
                         k.handle_left.copy(), k.handle_right.copy())
                kp.remove(k)
                fc.update()
                # neighbours' auto handles move too, so check the whole curve against the original
                if max(abs(fc.evaluate(f) - v) for f, v in zip(range(lo, hi + 1), ref)) <= tolerance:
                    continue
                k = kp.insert(saved[0], saved[1], options={"FAST"})
                k.interpolation, k.handle_left_type, k.handle_right_type = saved[2:5]
                k.handle_left, k.handle_right = saved[5], saved[6]
                fc.update()
                i += 1
        after = _keys(fcs)
    return f"{act.name}: {before} -> {after} keys ({1 - after / max(before, 1):.0%} smaller)"


def trim(obj, start, end, action=None):
    """Keep frames start..end of a clip and move it to start at frame 1; the poses at the cut points are kept."""
    with _curves(obj, action) as (act, fcs):
        for fc in fcs:
            edge = [(f, fc.evaluate(f)) for f in (start, end)]
            kp = fc.keyframe_points
            for i in reversed([i for i, k in enumerate(kp) if k.co.x < start - 1e-3 or k.co.x > end + 1e-3]):
                kp.remove(kp[i])  # by index from the end: removing shifts the others
            for f, v in edge:
                kp.insert(f, v, options={"FAST"})
            for k in kp:
                k.co.x -= start - 1
                k.handle_left.x -= start - 1
                k.handle_right.x -= start - 1
            fc.update()
        if act.get("draco_events"):
            act["draco_events"] = json.dumps([[f - start + 1, n] for f, n in json.loads(act["draco_events"]) if start <= f <= end])
    return f"{act.name}: frames {start}-{end} kept, now 1-{end - start + 1}"


def loop_check(obj, action=None, fix=False, tolerance=1e-3):
    """Does the clip's last frame match its first? Lists the curves that pop; fix=True copies the first values onto
    the last keys. Curves that loop with an offset (root motion) are skipped."""
    with _curves(obj, action) as (act, fcs):
        bad = []
        for fc in fcs:
            kp = fc.keyframe_points
            if len(kp) < 2 or any(m.type == "CYCLES" and m.mode_after == "REPEAT_OFFSET" for m in fc.modifiers):
                continue
            d = abs(kp[-1].co.y - kp[0].co.y)
            if d > tolerance:
                bad.append((d, fc.data_path.replace('pose.bones["', "").replace('"].', " ") + f"[{fc.array_index}]"))
                if fix:
                    kp[-1].co.y = kp[0].co.y
                    fc.update()
        if not bad:
            return f"{act.name}: loops cleanly"
        bad.sort(reverse=True)
        names = ", ".join(f"{n} {d:.3f}" for d, n in bad[:5]) + (f" +{len(bad) - 5} more" if len(bad) > 5 else "")
        return f"{act.name}: {len(bad)} curves pop ({names})" + ("; fixed" if fix else "; fix=True copies frame 1 onto the end")


def event(obj, frame, name, action=None):
    """Add a Unity animation event (calls `name` on the character's scripts) at `frame`; to_unity writes it for the importer."""
    with _curves(obj, action) as (act, _):
        ev = json.loads(act.get("draco_events", "[]"))
        ev = sorted([e for e in ev if e != [frame, name]] + [[frame, name]])
        act["draco_events"] = json.dumps(ev)
    return f"{act.name}: events " + ", ".join(f"{n}@{f}" for f, n in ev)


def _unity_info(act):
    """Import hints for the Unity postprocessor: loop flag and events at normalized times."""
    lo, hi = act.frame_range
    loops = any(m.type == "CYCLES" for fc in _action_fcurves(act) for m in fc.modifiers)
    ev = [{"time": round((f - lo) / max(hi - lo, 1), 5), "name": n} for f, n in json.loads(act.get("draco_events", "[]"))]
    return {"loop": loops, "events": ev}


def _action_fcurves(act):
    if hasattr(act, "layers") and act.layers:  # slotted actions (Blender 4.4+)
        return [fc for layer in act.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves]
    return list(getattr(act, "fcurves", []))
