"""Characters: a Mixamo-named humanoid skeleton fitted to a mesh, skinning, walk/idle cycles, retargeting.

Bone names match Mixamo ("mixamorig:Hips" ...), so Unity's Humanoid avatar maps them automatically and
Mixamo animations retarget onto the rig with apply_action().
"""

import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from ._runtime import import_fbx, quiet

P = "mixamorig:"

# name, parent, head, tail  (fractions: x of half-width W, y of height H, z of height H)
_SPINE = [
    ("Hips", None, (0, 0, 0.53), (0, 0, 0.60)),
    ("Spine", "Hips", (0, 0, 0.60), (0, 0, 0.68)),
    ("Spine1", "Spine", (0, 0, 0.68), (0, 0, 0.75)),
    ("Spine2", "Spine1", (0, 0, 0.75), (0, 0, 0.82)),
    ("Neck", "Spine2", (0, 0, 0.82), (0, 0, 0.87)),
    ("Head", "Neck", (0, 0, 0.87), (0, 0, 0.97)),
    ("HeadTop_End", "Head", (0, 0, 0.97), (0, 0, 1.0)),
]


def _layout(H, W, tpose, arms=None):
    """Joint positions (relative to the feet centre) for a humanoid of height H and half-span W; `arms` are fitted
    shoulder, elbow and fingertip per side for arms held out (T- or A-pose)."""
    bones = [(n, p, Vector((0, 0, h[2] * H)), Vector((0, 0, t[2] * H))) for n, p, h, t in _SPINE]
    hip_x, sh_x = 0.09 * H, 0.06 * H
    for side, s in (("Left", 1), ("Right", -1)):
        bones.append((f"{side}UpLeg", "Hips", Vector((s * hip_x, 0, 0.5 * H)), Vector((s * hip_x, 0, 0.27 * H))))
        bones.append((f"{side}Leg", f"{side}UpLeg", Vector((s * hip_x, 0, 0.27 * H)), Vector((s * hip_x, 0.01 * H, 0.05 * H))))
        bones.append((f"{side}Foot", f"{side}Leg", Vector((s * hip_x, 0.01 * H, 0.05 * H)), Vector((s * hip_x, -0.07 * H, 0.015 * H))))
        bones.append((f"{side}ToeBase", f"{side}Foot", Vector((s * hip_x, -0.07 * H, 0.015 * H)), Vector((s * hip_x, -0.11 * H, 0.015 * H))))
        z = 0.8 * H
        if tpose:
            a, tip = Vector((s * 0.15 * H, 0, z)), Vector((s * max(W, 0.3 * H), 0, z))
            a, e, tip = arms[s] if arms else (a, a.lerp(tip, 0.5), tip)
            pts = [a, e + Vector((0, 0.005 * H, 0)), e.lerp(tip, 0.76), tip]
        bones.append((f"{side}Shoulder", "Spine2", Vector((s * 0.02 * H, 0, z)), pts[0] if tpose else Vector((s * 0.15 * H, 0, z))))
        if not tpose:
            x = s * max(W - 0.04 * H, 0.17 * H)
            pts = [Vector((s * 0.17 * H, 0, z - 0.02 * H)), Vector((x, 0.01 * H, 0.62 * H)), Vector((x, 0, 0.47 * H)), Vector((x, 0, 0.4 * H))]
        for n, (a, b) in zip(("Arm", "ForeArm", "Hand"), zip(pts, pts[1:])):
            bones.append((f"{side}{n}", f"{side}Shoulder" if n == "Arm" else f"{side}{'Arm' if n == 'ForeArm' else 'ForeArm'}", a, b))
    return bones


def _dist_to_segment(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-12)))
    return (a + ab * t - p).length


def _arm_lines(pts, H):
    """Shoulder, elbow and fingertip per side, fitted to the vertices out past the torso; None if the arms aren't out."""
    import numpy as np

    pts = np.array(pts)
    out = {}
    for s in (1, -1):
        q = pts[(s * pts[:, 0] > 0.17 * H) & (pts[:, 2] > 0.45 * H)]
        if len(q) < 8:
            return None
        c = q.mean(0)
        d = np.linalg.svd(q - c, full_matrices=False)[2][0]
        d = d if d[0] * s > 0 else -d
        if d[0] * s < 0.5:  # steeper than 60 degrees: not held out, use the proportional layout
            return None
        t = (q - c) @ d
        lo, hi = t.min(), t.max()
        # shoulder and elbow from slices of the arm itself (arms bend and angle forward), fingertip at the far end
        def at(f):  # blocky arms have few vertices: fall back to the fitted line
            k = q[np.abs(t - (lo + f * (hi - lo))) <= 0.06 * (hi - lo)]
            return Vector(k.mean(0) if len(k) >= 3 else c + d * (lo + f * (hi - lo)))

        a, e = at(0.03), at(0.5)
        # shoulder pivot where it always was (x 0.15 H, centred in y), at the height the upper arm points to
        z = a.z + (e.z - a.z) * (0.15 * H * s - a.x) / (e.x - a.x)
        out[s] = (Vector((0.15 * H * s, 0, z)), e, Vector(c + d * hi))
    return out


def _islands(me):
    parent = list(range(len(me.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            parent[a] = b
    out = {}
    for i in range(len(me.vertices)):
        out.setdefault(find(i), []).append(i)
    return list(out.values())


def humanoid(obj, name=None, tpose=None, weights=None):
    """Fit a Mixamo-named humanoid skeleton to a standing mesh facing -Y and skin it; weights 'auto' or 'nearest' (blocky)."""
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()  # a location set earlier in the same script isn't in matrix_world yet
    ws = [obj.matrix_world @ v.co for v in obj.data.vertices]
    lo = Vector((min(v.x for v in ws), min(v.y for v in ws), min(v.z for v in ws)))
    hi = Vector((max(v.x for v in ws), max(v.y for v in ws), max(v.z for v in ws)))
    H, W = hi.z - lo.z, (hi.x - lo.x) / 2
    tpose = (W > 0.33 * H) if tpose is None else tpose
    base = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    rig_name = name or "SK_" + obj.name.removeprefix("SM_").removeprefix("SK_")
    old = bpy.data.objects.get(rig_name)
    if old is not None and old.type == "ARMATURE":
        bpy.data.objects.remove(old, do_unlink=True)
    arm = bpy.data.armatures.new(rig_name)
    rig = bpy.data.objects.new(rig_name, arm)
    bpy.context.scene.collection.objects.link(rig)
    rig.location = base
    rig["draco_tpose"] = bool(tpose)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    arms = _arm_lines([v - base for v in ws], H) if tpose else None
    # how far the rest arms already droop below horizontal (A-pose); clips hang them by the rest of the way
    rig["draco_arm_drop"] = (sum(math.degrees(math.atan2(a.z - t.z, abs(t.x - a.x))) for a, _, t in arms.values()) / 2) if arms else 0.0
    layout = _layout(H, W, tpose, arms)
    with quiet():
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.edit_bones
        for n, parent, head, tail in layout:
            b = eb.new(P + n)
            b.head, b.tail = head, tail
            b.roll = 0.0
            if parent:
                b.parent = eb[P + parent]
                b.use_connect = (b.parent.tail - b.head).length < 1e-4
            b.use_deform = n not in ("HeadTop_End",)
        bpy.ops.object.mode_set(mode="OBJECT")
    # skin: Blender's bone heat first, then nearest bone for anything it missed
    for vg in list(obj.vertex_groups):
        if vg.name.startswith(P):
            obj.vertex_groups.remove(vg)
    for m in [m for m in obj.modifiers if m.type == "ARMATURE"]:
        obj.modifiers.remove(m)
    mw = obj.matrix_world.copy()
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    method = weights or ("nearest" if obj.get("draco_blocky") else "auto")
    with quiet():
        try:
            bpy.ops.object.parent_set(type="ARMATURE_AUTO" if method == "auto" else "ARMATURE_NAME")
        except RuntimeError:
            method = "nearest"
            bpy.ops.object.parent_set(type="ARMATURE_NAME")
    obj.matrix_world = mw
    deform = [(b.name, rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local) for b in arm.bones if b.use_deform]
    groups = {n: (obj.vertex_groups.get(n) or obj.vertex_groups.new(name=n)) for n, _, _ in deform}
    gidx = {g.index for g in groups.values()}
    if method == "nearest":  # rigid: every vertex follows exactly one bone
        for g in groups.values():
            g.remove(list(range(len(obj.data.vertices))))
    if obj.get("draco_blocky"):  # each separate block follows the bone nearest its centre
        for island in _islands(obj.data):
            c = sum((obj.matrix_world @ obj.data.vertices[i].co for i in island), Vector()) / len(island)
            n = min(deform, key=lambda d: _dist_to_segment(c, d[1], d[2]))[0]
            groups[n].add(list(island), 1.0, "REPLACE")
        method = "rigid blocks"
    fixed = 0
    for v in obj.data.vertices:
        if not any(g.group in gidx and g.weight > 1e-3 for g in v.groups):
            p = obj.matrix_world @ v.co
            n = min(deform, key=lambda d: _dist_to_segment(p, d[1], d[2]))[0]
            groups[n].add([v.index], 1.0, "REPLACE")
            fixed += 1
    if fixed and method == "auto":
        method = f"auto + nearest bone for {fixed} verts"
    elif method == "nearest":
        method = "nearest bone"
    if not any(m.type == "ARMATURE" for m in obj.modifiers):
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
    return (f"{rig.name}: {len(arm.bones)} bones (Mixamo names, {'T' if tpose else 'A'}-pose), "
            f"{len(obj.data.vertices)} verts skinned ({method}); mesh {obj.name} parented")


def vehicle(obj, name=None):
    """Rig a car facing -Y: wheels (round islands touching the ground) spin from the rig's `speed` property (m/s),
    front wheels turn with `steer` (degrees). Bones Root, Body, Wheel_FL/FR/RL/RR."""
    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    bpy.context.view_layer.update()
    mw = obj.matrix_world.copy()
    ws = [mw @ v.co for v in obj.data.vertices]
    ground = min(v.z for v in ws)
    height = max(v.z for v in ws) - ground
    wheels = []
    for island in _islands(obj.data):
        pts = [ws[i] for i in island]
        lo = Vector([min(p[k] for p in pts) for k in range(3)])
        hi = Vector([max(p[k] for p in pts) for k in range(3)])
        d = hi - lo
        if abs(d.y - d.z) < 0.15 * max(d.y, d.z) and d.x < 0.8 * d.y and lo.z - ground < 0.05 * height:
            wheels.append(((lo + hi) / 2, d.z / 2, island))
    if not wheels:
        raise ValueError(f"no wheels found on {obj.name}: wheels must be separate round parts touching the ground")
    cx = sum(c.x for c, _, _ in wheels) / len(wheels)
    cy = sum(c.y for c, _, _ in wheels) / len(wheels)
    rig_name = name or "RIG_" + obj.name.removeprefix("SM_")
    old = bpy.data.objects.get(rig_name)
    if old is not None and old.type == "ARMATURE":
        bpy.data.objects.remove(old, do_unlink=True)
    rig = bpy.data.objects.new(rig_name, bpy.data.armatures.new(rig_name))
    for c in obj.users_collection:
        c.objects.link(rig)
    rig.location = (cx, cy, ground)
    rig["speed"] = 0.0
    rig["steer"] = 0.0
    names = []
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = rig
    with quiet():
        bpy.ops.object.mode_set(mode="EDIT")
        eb = rig.data.edit_bones
        root = eb.new("Root")
        root.head, root.tail = (0, 0, 0), (0, -0.5, 0)
        body = eb.new("Body")
        body.head, body.tail, body.parent = (0, 0, 0.5 * height), (0, 0, 0.8 * height), root
        for c, r, _ in wheels:
            n = f"Wheel_{'F' if c.y < cy else 'R'}{'L' if c.x > cx else 'R'}"
            n = n if n not in names else f"{n}{len(names)}"
            names.append(n)
            b = eb.new(n)  # points along the axle (+X), so spin is the bone's Y rotation
            b.head = c - rig.location
            b.tail = b.head + Vector((r, 0, 0))
            b.roll, b.parent = 0.0, root
        bpy.ops.object.mode_set(mode="OBJECT")
    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    for n, (c, r, _) in zip(names, wheels):
        pb = rig.pose.bones[n]
        pb.rotation_mode = "YXZ"  # spin about the axle first, then steer about Z
        # shortcut: angle = speed * time, so changing speed mid-clip jumps the wheel; key speed only at rest or bake
        d = pb.driver_add("rotation_euler", 1).driver
        v = d.variables.new()
        v.name, v.targets[0].id, v.targets[0].data_path = "speed", rig, '["speed"]'
        d.expression = f"speed * frame / {fps:g} / {r:.4f}"
        if n.startswith("Wheel_F"):
            d = pb.driver_add("rotation_euler", 2).driver
            v = d.variables.new()
            v.name, v.targets[0].id, v.targets[0].data_path = "steer", rig, '["steer"]'
            d.expression = "steer * 0.0174533"
    # skin: each wheel island to its bone, everything else to Body
    for vg in [g for g in obj.vertex_groups if g.name in names or g.name == "Body"]:
        obj.vertex_groups.remove(vg)
    in_wheel = set()
    for n, (_, _, island) in zip(names, wheels):
        obj.vertex_groups.new(name=n).add(island, 1.0, "REPLACE")
        in_wheel.update(island)
    obj.vertex_groups.new(name="Body").add([i for i in range(len(ws)) if i not in in_wheel], 1.0, "REPLACE")
    for m in [m for m in obj.modifiers if m.type == "ARMATURE"]:
        obj.modifiers.remove(m)
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    obj.parent = rig
    obj.matrix_parent_inverse = rig.matrix_world.inverted()
    return (f"{rig.name}: {len(names)} wheels ({', '.join(names)}); set {rig.name}['speed'] (m/s) to spin them, "
            f"['steer'] (degrees) to turn the front ones")


# --- animation helpers ----------------------------------------------------------------------------

def _skintokens():
    """SkinTokens' folder and Python: SKINTOKENS_HOME, else the copy AssetFurnace installs (vendor/SkinTokens)."""
    import os

    from .gen import _AF

    home = os.path.normpath(os.environ.get("SKINTOKENS_HOME") or os.path.join(_AF, "vendor", "SkinTokens"))
    py = os.path.join(home, ".venv", "Scripts", "python.exe") if os.name == "nt" else os.path.join(home, ".venv", "bin", "python")
    return home, py


def auto(obj, name=None, clean=True, humanoid=False):
    """AI auto-rig with SkinTokens (MIT), as a background job: creatures, tails, plants land as RIG_<name> (Unity
    Generic); humanoid=True also names a person's bones (AssetFurnace's mapper) so it lands as SK_<name> with Mixamo
    names: Unity Humanoid, and draco.rig.walk/run/idle work on it. The original is hidden."""
    import os
    import tempfile

    from . import gen

    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    if obj.type != "MESH":
        raise ValueError(f"{obj.name} is a {obj.type}, not a mesh")
    home, py = _skintokens()
    if not (os.path.isfile(py) and os.path.isfile(os.path.join(home, "demo.py"))):
        raise FileNotFoundError("Auto-rig " + gen.SETUP.format(what=f"SkinTokens in {home}", gb=5, part="autorig")
                                + "; a SkinTokens folder of your own works too: set SKINTOKENS_HOME")
    label = name or obj.name.removeprefix("SM_").removeprefix("GEN_")
    folder = tempfile.mkdtemp(prefix=f"draco_rig_{label}_")
    source = os.path.join(folder, "source.glb")
    bpy.ops.object.mode_set(mode="OBJECT") if bpy.context.mode != "OBJECT" else None
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    with quiet():
        bpy.ops.export_scene.gltf(filepath=source, export_format="GLB", use_selection=True, export_apply=True,
                                  export_animations=False)
    steps = [{"command": [py, "demo.py", "--input", "{source}", "--output", "{out}", "--use_transfer"], "cwd": home}]
    tidy = os.path.join(gen._AF, "scripts", "clean_skin_weights.py")  # AssetFurnace's: stray weights to far bones
    if clean and os.path.isfile(tidy):
        steps.append({"command": [py, tidy, "--in", "{out}", "--out", "{out}"], "cwd": gen._AF})
    if humanoid:  # AssetFurnace's mapper finds the body by the tree's shape and writes Unity Humanoid names
        names = os.path.join(gen._AF, "scripts", "name_bones.py")
        if not (os.path.isfile(names) and os.path.isfile(gen._AF_PY)):
            raise FileNotFoundError("The humanoid bone mapper " + gen.SETUP.format(
                what=f"AssetFurnace's {names}", gb=5, part="autorig"))
        steps.append({"command": [gen._AF_PY, names, "{out}", "{out}", "--preset", "unity"], "cwd": gen._AF,
                      "optional": True})
    return gen._start(f"rig_{label}", label, {"kind": "command", "steps": steps, "ext": "glb"}, {"source": source},
                      folder=folder, land_as={"rig": obj.name, "humanoid": bool(humanoid)})


# Unity Humanoid names (what AssetFurnace's name_bones writes) -> Mixamo names, Draco's humanoid convention
_UNITY_TO_MIXAMO = {"Hips": "Hips", "Spine": "Spine", "Chest": "Spine1", "UpperChest": "Spine2", "Neck": "Neck",
                    "Head": "Head"}
for _sd in ("Left", "Right"):
    _UNITY_TO_MIXAMO.update({f"{_sd}Shoulder": f"{_sd}Shoulder", f"{_sd}UpperArm": f"{_sd}Arm",
                             f"{_sd}LowerArm": f"{_sd}ForeArm", f"{_sd}Hand": f"{_sd}Hand",
                             f"{_sd}UpperLeg": f"{_sd}UpLeg", f"{_sd}LowerLeg": f"{_sd}Leg",
                             f"{_sd}Foot": f"{_sd}Foot", f"{_sd}Toes": f"{_sd}ToeBase"})
    for _u, _m in (("Thumb", "Thumb"), ("Index", "Index"), ("Middle", "Middle"), ("Ring", "Ring"), ("Little", "Pinky")):
        for _i, _ph in enumerate(("Proximal", "Intermediate", "Distal")):
            _UNITY_TO_MIXAMO[f"{_sd}{_u}{_ph}"] = f"{_sd}Hand{_m}{_i + 1}"
_NEEDED = ("Hips", "Spine", "Head", *(f"{s}{b}" for s in ("Left", "Right")
                                      for b in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")))


def _as_humanoid(rig, meshes):
    """Turn an auto-rig with Unity Humanoid names into a Draco humanoid: Mixamo names, a HeadTop_End bone, and the arm
    pose the clips need. Returns (True, note), or (False, why) when the body bones aren't all there (it stays Generic)."""
    bones = rig.data.bones
    missing = [b for b in _NEEDED if b not in bones]
    if missing:
        return False, f"no full humanoid body found (missing {', '.join(missing[:4])}{' ...' if len(missing) > 4 else ''})"
    renamed = 0
    for unity, mixamo in _UNITY_TO_MIXAMO.items():
        b = bones.get(unity)
        if b is not None:
            b.name = P + mixamo  # Blender renames the meshes' vertex groups with it
            renamed += 1
    inv = rig.matrix_world.inverted()
    pts = [inv @ (o.matrix_world @ v.co) for o in meshes for v in o.data.vertices]
    top = max((p.z for p in pts), default=0.0)
    bpy.context.view_layer.objects.active = rig
    with quiet():
        bpy.ops.object.mode_set(mode="EDIT")
        eb = rig.data.edit_bones
        head = eb[P + "Head"]
        if P + "HeadTop_End" not in eb:
            end = eb.new(P + "HeadTop_End")
            end.head = head.tail.copy()
            end.tail = head.tail.copy()
            end.tail.z = max(top, head.tail.z + 0.02)
            if (end.tail - end.head).length < 1e-3:
                end.tail.z += 0.05
            end.parent = head
            end.use_deform = False
        bpy.ops.object.mode_set(mode="OBJECT")
    a, t = bones[P + "LeftArm"].head_local, bones[P + "LeftHand"].head_local
    drop = math.degrees(math.atan2(a.z - t.z, abs(t.x - a.x) + 1e-6))
    rig["draco_tpose"] = drop < 60
    rig["draco_arm_drop"] = drop if drop < 60 else 0.0
    toes = [bones.get(P + f"{s}ToeBase") for s in ("Left", "Right")]
    feet = [(bones[P + f"{s}Foot"].head_local, tb.head_local) for s, tb in zip(("Left", "Right"), toes) if tb]
    facing = ""
    if feet and sum((t - f).y for f, t in feet) > 0:
        facing = "; it faces +Y but the clips walk towards -Y: turn the model 180 degrees before rig.auto"
    pose = f"{'T' if drop < 30 else 'A'}-pose" if drop < 60 else "arms down"
    return True, f"Mixamo names on {renamed} bones, {pose}{facing}"


def _slot_for(ad, act):
    """The slot `act` should play through on this AnimData (Blender 4.4+ slotted actions): the assigned one,
    else one made for this kind of ID (e.g. another rig's clip), else the action's first slot. None before 4.4."""
    if not hasattr(ad, "action_slot") or act is None:
        return None
    if ad.action == act and ad.action_slot is not None:
        return ad.action_slot
    if ad.action == act:
        suitable = list(ad.action_suitable_slots)
        if suitable:
            return suitable[0]
    return act.slots[0] if len(act.slots) else None


def _set_action(idblock, act, slot=None):
    """Assign an action AND a slot. Since Blender 4.4 `ad.action = act` alone can leave no slot assigned (a clip
    made on another object, an imported clip), and then nothing animates and nothing errors.
    Pass `slot` to restore a saved (action, slot) pair exactly."""
    ad = idblock.animation_data or idblock.animation_data_create()
    ad.action = act
    if act is None or not hasattr(ad, "action_slot"):
        return
    if slot is not None and slot.handle in {s.handle for s in act.slots}:
        ad.action_slot = slot
    elif ad.action_slot is None:
        best = _slot_for(ad, act)
        if best is not None:
            try:
                ad.action_slot = best
            except (TypeError, RuntimeError):  # a slot made for another ID type (e.g. shape keys)
                pass


def _get_action(idblock):
    """(action, slot) currently assigned, for putting back later with _set_action(idblock, *saved)."""
    ad = idblock.animation_data
    if ad is None:
        return None, None
    return ad.action, getattr(ad, "action_slot", None)


def _fcurves(idblock):
    ad = idblock.animation_data
    if ad is None or ad.action is None:
        return []
    if hasattr(ad, "action_slot"):
        from bpy_extras import anim_utils

        # No slot assigned: read the slot it would play through. Action.fcurves is gone in 5.0, so no fallback.
        slot = _slot_for(ad, ad.action)
        if slot is None:
            return []
        bag = anim_utils.action_get_channelbag_for_slot(ad.action, slot)
        return list(bag.fcurves) if bag else []
    return list(ad.action.fcurves)


def _start_action(rig, label):
    rig.animation_data_create()
    name = f"{rig.name}_{label}"
    old = bpy.data.actions.get(name)
    if old is not None:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    return act


def _key(rig, bone, frame, world_rot=None, loc=None):
    """Key a pose bone with a rotation given in armature space (about the bone's head)."""
    pb = rig.pose.bones.get(P + bone)
    if pb is None:
        return
    if world_rot is not None:
        m = pb.bone.matrix_local.to_3x3()
        local = (m.inverted() @ world_rot.to_matrix() @ m).to_quaternion()
        pb.rotation_quaternion = local
        pb.keyframe_insert("rotation_quaternion", frame=frame)
    if loc is not None:
        m = pb.bone.matrix_local.to_3x3()
        pb.location = m.inverted() @ Vector(loc)
        pb.keyframe_insert("location", frame=frame)


def _loop(rig, frames):
    for fc in _fcurves(rig):
        fc.modifiers.new("CYCLES")
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames


def _rot(axis, deg):
    return Quaternion(Vector(axis), math.radians(deg))


def _hang(rig):
    """Degrees about Y that bring a rig's rest arms down to the sides (0 for arms already down)."""
    return 72 - rig.get("draco_arm_drop", 0.0) if rig.get("draco_tpose", True) else 0.0


def _elbow(sgn, deg, tpose, drop=0.0):
    """Bend the forearm forward: about the axis across a held-out arm (Z for a level T-pose arm), about X for arms
    hanging down."""
    d = math.radians(drop)
    return _rot((-math.sin(d), 0, -sgn * math.cos(d)), deg) if tpose else _rot((1, 0, 0), -deg)


def _leg_ik(rig, side, hip, target):
    """Thigh and knee bends (about X, armature axes) that put the ankle at `target`; legs swing in the YZ plane."""
    bones = rig.data.bones
    k0, a0 = bones[P + side + "Leg"].head_local, bones[P + side + "Foot"].head_local
    h0 = bones[P + side + "UpLeg"].head_local
    v1, v2 = (k0 - h0).yz, (a0 - k0).yz
    l1, l2 = v1.length, v2.length
    t = (target - hip).yz
    d = min(max(t.length, abs(l1 - l2) + 1e-4), (l1 + l2) * 0.999)
    t = t.normalized() * d
    alpha = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
    ang = math.atan2(t.y, t.x)
    thigh = ang - alpha  # knee forward (-Y): the bend that puts the knee in front of the hip-ankle line
    kx, ky = l1 * math.cos(thigh), l1 * math.sin(thigh)
    if kx > t.x * l1 / d:
        thigh = ang + alpha
        kx, ky = l1 * math.cos(thigh), l1 * math.sin(thigh)
    shin = math.atan2(t.y - ky, t.x - kx)
    a = thigh - math.atan2(v1.y, v1.x)
    return a, shin - math.atan2(v2.y, v2.x) - a


def _gait(rig, label, frames, stride, lift, stance, lean, elbow, root_motion):
    """Looping gait from foot paths: each foot slides back on the ground at constant speed during stance (planted
    once the body moves at that speed) and arcs forward in the air; two-bone IK solves the legs."""
    rig = bpy.data.objects[rig] if isinstance(rig, str) else rig
    _start_action(rig, label)
    bones = rig.data.bones
    H = (bones[P + "HeadTop_End"].tail_local.z) or 1.8
    down = rig.get("draco_tpose", True)
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    hips0 = bones[P + "Hips"].head_local
    leg = {sd: (bones[P + sd + "Leg"].head_local - bones[P + sd + "UpLeg"].head_local).length
           + (bones[P + sd + "Foot"].head_local - bones[P + sd + "Leg"].head_local).length for sd in ("Left", "Right")}
    L = 0.36 * H * stride  # how far a foot travels backwards while on the ground
    speed = L / (stance * frames)  # per frame; the body must move this fast for the feet to stay planted

    def foot(sd, ph):
        a0 = bones[P + sd + "Foot"].head_local
        if ph < stance:  # on the ground, front to back
            return Vector((a0.x, a0.y - L / 2 + L * ph / stance, a0.z)), True
        u = (ph - stance) / (1 - stance)  # in the air, back to front
        return Vector((a0.x, a0.y + L / 2 - L * (0.5 - 0.5 * math.cos(math.pi * u)), a0.z + lift * H * math.sin(math.pi * u))), False

    for f in range(1, frames + 2):
        ph = (f - 1) / frames
        feet = {"Left": foot("Left", ph % 1.0), "Right": foot("Right", (ph + 0.5) % 1.0)}
        # hips as high as the planted legs allow (a slight bob), never so high a planted leg can't reach
        drop = 0.0
        for sd, (p, planted) in feet.items():
            hip = bones[P + sd + "UpLeg"].head_local
            reach = 0.97 * leg[sd]
            dy = p.y - hip.y
            need = hip.z - p.z - math.sqrt(max(reach * reach - dy * dy, 0.0))
            if planted or need > drop:
                drop = max(drop, need)
        loc = Vector((0, -speed * (f - 1) if root_motion else 0.0, -drop))
        _key(rig, "Hips", f, _rot(Z, 0), loc=loc)
        for sd, (p, _) in feet.items():
            hip = bones[P + sd + "UpLeg"].head_local + Vector((0, 0, -drop))
            a, b = _leg_ik(rig, sd, hip, p)
            _key(rig, sd + "UpLeg", f, _rot(X, math.degrees(a)))
            _key(rig, sd + "Leg", f, _rot(X, math.degrees(b)))
        s = math.sin(ph * 2 * math.pi)
        arm = 22 * stride * s
        for sd, sgn, swing in (("Left", 1, -arm), ("Right", -1, arm)):
            _key(rig, f"{sd}Arm", f, _rot(X, swing) @ _rot(Y, _hang(rig) * sgn))
            _key(rig, f"{sd}ForeArm", f, _elbow(sgn, elbow + 10 * max(0, -s * sgn), down, rig.get("draco_arm_drop", 0.0)))
        _key(rig, "Spine1", f, _rot(X, lean) @ _rot(Z, -6 * s))
    for fc in _fcurves(rig):
        m = fc.modifiers.new("CYCLES")
        if root_motion and fc.data_path.endswith('"].location') and P + "Hips" in fc.data_path:
            m.mode_before = m.mode_after = "REPEAT_OFFSET"  # keeps walking forward when it loops
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames
    fps = sc.render.fps / sc.render.fps_base
    return (f"{rig.animation_data.action.name}: {frames} frames, loops; "
            + (f"root motion {speed * fps:.2f} m/s" if root_motion else f"in place, move it at {speed * fps:.2f} m/s for planted feet"))


def walk(rig, frames=32, stride=1.0, root_motion=False):
    """Looping walk with planted feet (leg IK); root_motion=True moves the Hips forward so Unity's Apply Root Motion walks it."""
    return _gait(rig, "Walk", frames, stride, lift=0.06, stance=0.6, lean=0, elbow=15, root_motion=root_motion)


def run(rig, frames=20, stride=1.0, root_motion=False):
    """Looping run: longer stride, flight phase, forward lean, elbows pumping; root_motion as in walk."""
    return _gait(rig, "Run", frames, 1.5 * stride, lift=0.12, stance=0.38, lean=12, elbow=70, root_motion=root_motion)


def _clip(rig, label, frames, poses):
    """One-shot clip from [(t 0..1, {bone: rotation or (rotation, loc as fraction of height)})]; bones not named rest."""
    rig = bpy.data.objects[rig] if isinstance(rig, str) else rig
    _start_action(rig, label)
    H = (rig.data.bones[P + "HeadTop_End"].tail_local.z) or 1.8
    down = rig.get("draco_tpose", True)
    names = {b for _, pose in poses for b in pose} | {"LeftArm", "RightArm"}
    for t, pose in poses:
        f = 1 + t * (frames - 1)
        for b in names:
            v = pose.get(b, Quaternion())
            q, loc = v if isinstance(v, tuple) else (v, None)
            if b in ("LeftArm", "RightArm") and down:  # T-pose rigs: arms hang at the sides unless posed
                q = q @ _rot((0, 1, 0), _hang(rig) if b == "LeftArm" else -_hang(rig))
            _key(rig, b, f, q, loc=tuple(x * H for x in (loc or (0, 0, 0))))
    for fc in _fcurves(rig):
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames
    return f"{rig.animation_data.action.name}: {frames} frames, ends {'at rest' if not poses[-1][1] else 'held'}"


def jump(rig, frames=30):
    """Jump in place: crouch, take off, airborne with knees tucked, land, recover to rest."""
    X = (1, 0, 0)
    crouch = {"Hips": (_rot(X, 10), (0, 0, -0.08)), "LeftUpLeg": _rot(X, -45), "RightUpLeg": _rot(X, -45),
              "LeftLeg": _rot(X, 75), "RightLeg": _rot(X, 75), "LeftFoot": _rot(X, -30), "RightFoot": _rot(X, -30),
              "Spine1": _rot(X, 15), "LeftArm": _rot(X, 30), "RightArm": _rot(X, 30)}
    air = {"Hips": (Quaternion(), (0, 0, 0.25)), "LeftUpLeg": _rot(X, -30), "RightUpLeg": _rot(X, -30),
           "LeftLeg": _rot(X, 50), "RightLeg": _rot(X, 50), "LeftArm": _rot(X, -60), "RightArm": _rot(X, -60)}
    return _clip(rig, "Jump", frames, [(0, {}), (0.2, crouch), (0.5, air), (0.75, crouch), (1, {})])


def attack(rig, frames=24, side="Right"):
    """Melee swing: wind up behind the shoulder, strike forward and across, recover to rest."""
    X, Z = (1, 0, 0), (0, 0, 1)
    sgn = 1 if side == "Right" else -1
    wind = {"Spine1": _rot(Z, -25 * sgn), f"{side}Arm": _rot(X, -150), f"{side}ForeArm": _rot(X, -60),
            "Hips": (_rot(Z, -10 * sgn), (0, 0, -0.02))}
    hit = {"Spine1": _rot(Z, 30 * sgn) @ _rot(X, 15), f"{side}Arm": _rot(X, -70) @ _rot(Z, 40 * sgn),
           f"{side}ForeArm": _rot(X, -10), "Hips": (_rot(Z, 12 * sgn), (0, 0, -0.04)),
           "LeftUpLeg": _rot(X, -15), "RightLeg": _rot(X, 20)}
    return _clip(rig, "Attack", frames, [(0, {}), (0.3, wind), (0.5, hit), (0.65, hit), (1, {})])


def hit(rig, frames=16):
    """Hit reaction: knocked back at the chest and head, recover to rest."""
    X = (1, 0, 0)
    back = {"Spine1": _rot(X, -18), "Spine2": _rot(X, -10), "Head": _rot(X, -20), "Hips": (_rot(X, 5), (0, 0.02, -0.02)),
            "LeftArm": _rot(X, 25), "RightArm": _rot(X, 35)}
    return _clip(rig, "Hit", frames, [(0, {}), (0.2, back), (1, {})])


def death(rig, frames=40):
    """Death: buckle at the knees, fall backwards and lie flat on the ground; ends held."""
    X = (1, 0, 0)
    knees = {"Hips": (_rot(X, 10), (0, 0, -0.2)), "LeftUpLeg": _rot(X, -50), "RightUpLeg": _rot(X, -40),
             "LeftLeg": _rot(X, 90), "RightLeg": _rot(X, 80), "Spine1": _rot(X, 20), "Head": _rot(X, 15)}
    flat = {"Hips": (_rot(X, -88), (0, 0.15, -0.44)), "Spine1": _rot(X, -4), "Head": _rot(X, -10),
            "LeftUpLeg": _rot(X, 6), "RightUpLeg": _rot(X, -4), "LeftArm": _rot(X, 40), "RightArm": _rot(X, -20)}
    return _clip(rig, "Death", frames, [(0, {}), (0.3, knees), (0.75, flat), (1, flat)])


def idle(rig, frames=60):
    """Procedural looping idle: breathing chest, slight sway, arms relaxed."""
    rig = bpy.data.objects[rig] if isinstance(rig, str) else rig
    _start_action(rig, "Idle")
    H = (rig.data.bones[P + "HeadTop_End"].tail_local.z) or 1.8
    down = rig.get("draco_tpose", True)
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    for i in range(3):
        f = 1 + i * frames / 2
        b = 1 if i == 1 else 0
        _key(rig, "Spine1", f, _rot(X, -3 * b))
        _key(rig, "Spine2", f, _rot(X, -2 * b))
        _key(rig, "Head", f, _rot(X, 2 * b) @ _rot(Z, 3 * b))
        _key(rig, "Hips", f, _rot(Y, 1.5 * b), loc=(0, 0, -0.006 * H * b))
        for side, sgn in (("Left", 1), ("Right", -1)):
            _key(rig, f"{side}Arm", f, (_rot(Y, (_hang(rig) + 3 - 3 * b) * sgn) if down else _rot(X, 3 * b)))
            _key(rig, f"{side}ForeArm", f, _elbow(sgn, 10 + 5 * b, down, rig.get("draco_arm_drop", 0.0)))
    _loop(rig, frames)
    return f"{rig.animation_data.action.name}: {frames} frames, loops"


def spring(rig, bones, stiffness=0.15, damping=0.4, start=None, end=None):
    """Secondary motion baked to keys: tails, hair, antennae, jiggle. `bones` is a list of bone names or one name
    (that bone and its child chain). Each tip springs toward where it would be if rigid, so it lags and settles."""
    rig = bpy.data.objects[rig] if isinstance(rig, str) else rig
    sc = bpy.context.scene
    start, end = start or sc.frame_start, end or sc.frame_end
    if isinstance(bones, str):
        chain, b = [], rig.pose.bones[bones]
        while b is not None:
            chain.append(b)
            b = b.children[0] if b.children else None
    else:
        chain = [rig.pose.bones[n] for n in bones]
    if rig.animation_data is None or rig.animation_data.action is None:
        _start_action(rig, "Spring")
    for fc in _fcurves(rig):  # redo from scratch: drop earlier keys on the chain
        if any(f'"{pb.name}"' in fc.data_path for pb in chain):
            fc.keyframe_points.clear()
    for pb in chain:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
    mw = rig.matrix_world
    tip, prev = {}, {}
    for f in range(start, end + 1):
        sc.frame_set(f)
        for pb in chain:
            pb.rotation_quaternion = (1, 0, 0, 0)
            bpy.context.view_layer.update()
            head, rigid = mw @ pb.head, mw @ pb.tail  # rigid: where the tip would be with no lag
            if pb.name not in tip:
                tip[pb.name] = prev[pb.name] = rigid.copy()
            p, q = tip[pb.name], prev[pb.name]
            # shortcut: stiffness and damping are per frame, so 60 fps springs feel stiffer than 24 fps; scale by fps if it matters
            new = p + (p - q) * (1 - damping) + (rigid - p) * stiffness
            new = head + (new - head).normalized() * (rigid - head).length  # bones don't stretch
            prev[pb.name], tip[pb.name] = p, new
            world = (rigid - head).rotation_difference(new - head)
            m = (mw @ pb.matrix).to_quaternion()
            pb.rotation_quaternion = m.inverted() @ world @ m
            pb.keyframe_insert("rotation_quaternion", frame=f)
    sc.frame_set(start)
    return f"{rig.name}: spring on {', '.join(pb.name for pb in chain)} baked, frames {start}-{end}"


# --- retargeting ----------------------------------------------------------------------------------

def _fk(rig, deltas, shift=Vector()):
    """Armature-space bone matrices from armature-space rotation deltas off the rest pose (bones without one follow
    their parent); `shift` moves the root."""
    pose = {}
    for b in rig.data.bones:  # parents come before children
        rest = b.matrix_local
        delta = deltas[b.name] if b.name in deltas else pose[b.parent.name][1] if b.parent else Quaternion()
        if b.parent is None:
            head = rest.translation + shift
        else:
            head = (pose[b.parent.name][0] @ b.parent.matrix_local.inverted() @ rest).translation
        pose[b.name] = (Matrix.Translation(head) @ (delta @ rest.to_quaternion()).to_matrix().to_4x4(), delta)
    return pose


def _key_pose(rig, pose, f):
    for b in rig.data.bones:
        rel = b.matrix_local if b.parent is None else b.parent.matrix_local.inverted() @ b.matrix_local
        parent_pose = Matrix() if b.parent is None else pose[b.parent.name][0]
        basis = rel.inverted() @ parent_pose.inverted() @ pose[b.name][0]
        pb = rig.pose.bones[b.name]
        pb.rotation_quaternion = basis.to_quaternion()
        pb.keyframe_insert("rotation_quaternion", frame=f)
        if b.parent is None:
            pb.location = basis.translation
            pb.keyframe_insert("location", frame=f)


def _short(n):
    return n.split(":")[-1]


def apply_action(rig, source, name=None, frames=None):
    """Retarget an animation onto a humanoid rig from a Mixamo FBX path or another armature (matched by bone name)."""
    rig = bpy.data.objects[rig] if isinstance(rig, str) else rig
    bpy.context.view_layer.update()
    imported = []
    kinds = ("actions", "materials", "meshes", "armatures", "images")
    data_before = {k: set(getattr(bpy.data, k)) for k in kinds}
    if isinstance(source, str) and source.lower().endswith(".fbx"):
        before = set(bpy.data.objects)
        with quiet():
            import_fbx(source, automatic_bone_orientation=False)
        imported = [o for o in bpy.data.objects if o not in before]
        src = next((o for o in imported if o.type == "ARMATURE"), None)
        if src is None:
            for o in imported:
                bpy.data.objects.remove(o, do_unlink=True)
            return f"no armature in {source}"
        label = name or bpy.path.display_name_from_filepath(source)
    else:
        src = bpy.data.objects[source] if isinstance(source, str) else source
        label = name or (src.animation_data.action.name if src.animation_data and src.animation_data.action else "Anim")
    try:
        act = src.animation_data.action if src.animation_data else None
        if act is None:
            return f"{src.name} has no animation"
        f0, f1 = (int(act.frame_range[0]), int(act.frame_range[1])) if frames is None else frames
        smap = {_short(b.name): b for b in src.pose.bones}
        order = [b for b in rig.data.bones]  # parents come before children
        # hips height ratio scales root motion to the target's size
        sh = (src.matrix_world @ smap["Hips"].bone.head_local).z if "Hips" in smap else 1.0
        th = (rig.matrix_world @ rig.data.bones[order[0].name].head_local).z or 1.0
        ratio = th / sh if sh else 1.0
        _start_action(rig, label)
        sc = bpy.context.scene
        rw_inv, rw_q = rig.matrix_world.inverted(), rig.matrix_world.to_quaternion()
        keyed = set()
        for f in range(f0, f1 + 1):
            sc.frame_set(f)
            deltas, shift = {}, Vector()
            for b in order:
                s = smap.get(_short(b.name))
                if s is None:
                    continue
                s_rest = (src.matrix_world @ s.bone.matrix_local).to_quaternion()
                s_pose = (src.matrix_world @ s.matrix).to_quaternion()
                deltas[b.name] = rw_q.inverted() @ (s_pose @ s_rest.inverted()) @ rw_q  # world delta -> armature space
                keyed.add(b.name)
                if b.parent is None:
                    shift = rw_inv.to_3x3() @ (((src.matrix_world @ s.head) - (src.matrix_world @ s.bone.head_local)) * ratio)
            _key_pose(rig, _fk(rig, deltas, shift), f)
        sc.frame_start, sc.frame_end = f0, f1
        return f"{rig.animation_data.action.name}: frames {f0}-{f1}, {len(keyed)}/{len(order)} bones matched from {src.name}"
    finally:
        if imported:
            for o in imported:
                if o.name in bpy.data.objects:
                    bpy.data.objects.remove(o, do_unlink=True)
            keep = rig.animation_data.action if rig.animation_data else None
            for k in kinds:
                coll = getattr(bpy.data, k)
                for item in [x for x in coll if x not in data_before[k] and x is not keep]:
                    coll.remove(item)


# Runs in a Python that has mediapipe (not Blender's): video -> per-frame world landmarks (metres, hip-centred).
_TRACK = r'''
import json, sys
import cv2, mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision
video, model, out = sys.argv[1:4]
cap = cv2.VideoCapture(video)
fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
opts = vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=model),
                                    running_mode=vision.RunningMode.VIDEO)
frames = []
with vision.PoseLandmarker.create_from_options(opts) as lm:
    while True:
        ok, img = cap.read()
        if not ok:
            break
        r = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB)),
                                int(len(frames) * 1000 / fps))
        frames.append([[p.x, p.y, p.z] for p in r.pose_world_landmarks[0]] if r.pose_world_landmarks else None)
json.dump({"fps": fps, "frames": frames}, open(out, "w"))
'''
_POSE_MODEL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task"

# bone -> (from, to) MediaPipe landmarks; "mh"/"ms"/"me" are the hip, shoulder and ear midpoints
_MOCAP = [("Spine", "mh", "ms"), ("Spine1", "mh", "ms"), ("Spine2", "mh", "ms"), ("Neck", "ms", "me"),
          ("LeftArm", 11, 13), ("LeftForeArm", 13, 15), ("LeftHand", 15, "lh"),
          ("RightArm", 12, 14), ("RightForeArm", 14, 16), ("RightHand", 16, "rh"),
          ("LeftUpLeg", 23, 25), ("LeftLeg", 25, 27), ("LeftFoot", 27, 31),
          ("RightUpLeg", 24, 26), ("RightLeg", 26, 28), ("RightFoot", 28, 32)]


def _track(video, python, model):
    """Run MediaPipe on the video in a Python that has it; returns {"fps", "frames"}."""
    import json
    import os
    import shutil
    import subprocess
    import sys
    import tempfile
    import urllib.request

    cands = [python, os.environ.get("DRACO_MEDIAPIPE_PYTHON"), sys.executable, shutil.which("python3")]
    py = next((c for c in cands if c and subprocess.run([c, "-c", "import mediapipe, cv2"], capture_output=True).returncode == 0), None)
    if py is None:
        raise RuntimeError("mocap needs a Python with mediapipe: `python3 -m pip install mediapipe`, then pass python= "
                           "or set DRACO_MEDIAPIPE_PYTHON to it")
    model = model or os.environ.get("DRACO_POSE_MODEL") or os.path.expanduser("~/.cache/draco/pose_landmarker_full.task")
    if not os.path.exists(model):
        os.makedirs(os.path.dirname(model), exist_ok=True)
        urllib.request.urlretrieve(_POSE_MODEL, model + ".part")
        os.replace(model + ".part", model)
    with tempfile.TemporaryDirectory() as tmp:
        script, out = os.path.join(tmp, "track.py"), os.path.join(tmp, "pose.json")
        open(script, "w").write(_TRACK)
        r = subprocess.run([py, script, video, model, out], capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:
            raise RuntimeError(f"tracking failed: {r.stderr.strip()[-800:]}")
        return json.load(open(out))


def mocap(rig, video, name="Mocap", smooth=2, python=None, model=None):
    """Motion capture from a video of one person (full body in frame, facing the camera is best): MediaPipe pose
    tracking, retargeted onto the rig and keyed at the scene's fps. `video` may also be a landmarks .json saved from
    an earlier run (rig[\"draco_mocap\"] names it). `smooth` averages that many frames either side."""
    import json
    import os

    import numpy as np

    rig = bpy.data.objects[rig] if isinstance(rig, str) else rig
    if video.lower().endswith(".json"):
        data = json.load(open(video))
    else:
        data = _track(video, python, model)
        saved = os.path.splitext(video)[0] + ".pose.json"
        json.dump(data, open(saved, "w"))
    frames = data["frames"]
    if not any(frames):
        return f"no person found in {video}"
    last = next(f for f in frames if f)
    filled = []
    for f in frames:  # frames without a detection hold the previous pose
        last = f or last
        filled.append(last)
    lm = np.array(filled, dtype=float)[:, :, [0, 2, 1]] * (1, 1, -1)  # image x right, y down, z away -> Blender
    if smooth:
        k = 2 * smooth + 1
        pad = np.concatenate([lm[:1].repeat(smooth, 0), lm, lm[-1:].repeat(smooth, 0)])
        lm = np.stack([pad[i:i + len(lm)] for i in range(k)]).mean(0)

    bones = rig.data.bones
    rest_dir = {b: (bones[P + b].tail_local - bones[P + b].head_local).normalized() for b, _, _ in _MOCAP if P + b in bones}
    rest_hips = _frame(bones[P + "LeftUpLeg"].head_local - bones[P + "RightUpLeg"].head_local, Vector((0, 0, 1)))
    ankle_z = min(bones[P + s + "Foot"].head_local.z for s in ("Left", "Right"))
    act = _start_action(rig, name)
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    n = max(1, round(len(lm) / data["fps"] * fps))
    for f in range(n):
        p = lm[min(round(f * data["fps"] / fps), len(lm) - 1)]
        pt = {i: Vector(p[i]) for i in range(len(p))}
        pt.update(mh=(pt[23] + pt[24]) / 2, ms=(pt[11] + pt[12]) / 2, me=(pt[7] + pt[8]) / 2,
                  lh=(pt[17] + pt[19]) / 2, rh=(pt[18] + pt[20]) / 2)
        hips = (_frame(pt[23] - pt[24], pt["ms"] - pt["mh"]) @ rest_hips.transposed()).to_quaternion()
        deltas = {P + "Hips": hips}
        for b, a, c in _MOCAP:
            if b not in rest_dir:
                continue
            parent = bones[P + b].parent
            inherit = deltas.get(parent.name) if parent else None
            if inherit is None:  # parent not driven (e.g. arm under the shoulder): use its nearest driven ancestor
                anc = parent
                while anc is not None and anc.name not in deltas:
                    anc = anc.parent
                inherit = deltas[anc.name] if anc else Quaternion()
            # shortest swing from the inherited direction: no twist about the bone (shortcut: forearm/shin twist is lost)
            deltas[P + b] = (inherit @ rest_dir[b]).rotation_difference(pt[c] - pt[a]) @ inherit
        pose = _fk(rig, deltas)
        # shortcut: no root travel or jumps; the lower foot stays on the ground and the clip plays in place
        low = min(pose[P + s + "Foot"][0].translation.z for s in ("Left", "Right"))
        _key_pose(rig, _fk(rig, deltas, Vector((0, 0, ankle_z - low))), f + 1)
    sc.frame_start, sc.frame_end = 1, n
    rig["draco_mocap"] = video if video.lower().endswith(".json") else saved
    return f"{act.name}: {n} frames at {fps:g} fps from {len(frames)} video frames ({sum(1 for f in frames if f)} tracked)"


def _frame(across, up):
    """Rotation matrix whose X is `across` and Z is `up` (orthonormalised)."""
    z = up.normalized()
    x = (across - z * across.dot(z)).normalized()
    return Matrix((x, z.cross(x), z)).transposed()
