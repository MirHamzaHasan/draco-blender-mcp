---
name: animation
description: Animation for games - keyframing on any Blender version, loops and clips, simple mechanical rigs, exporting to Unity.
---

# Animation

## Keyframes

```python
scene = bpy.context.scene; scene.frame_start, scene.frame_end = 1, 60; scene.render.fps = 30
obj.location = (0, 0, 0); obj.keyframe_insert("location", frame=1)
obj.location = (0, 0, 2); obj.keyframe_insert("location", frame=30)
obj.rotation_euler.z = 3.1416; obj.keyframe_insert("rotation_euler", index=2, frame=60)
```

## Fcurves (version-safe)

4.4 added slotted actions; 5.0 removed `Action.fcurves`:

```python
def fcurves(obj):
    ad = obj.animation_data
    if not ad or not ad.action:
        return []
    if hasattr(ad, "action_slot"):
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
        return list(cb.fcurves) if cb else []
    return list(ad.action.fcurves)
```

Easing per key: `kp.interpolation = "BEZIER"`; `"LINEAR"` for constant motion (wheels, conveyors);
`"CONSTANT"` for stepped blocking.

## Game clips

- Loops: first and last keys identical, plus `fc.modifiers.new("CYCLES")`.
- One action per clip, named for the engine: `Door_Open`, `Coin_Spin`, `Crate_Break`.
- Push finished actions to NLA strips to keep several clips on one object.
- Feel: anticipation before big moves, overshoot and settle after, secondary parts offset 2–4 frames.

## Clip tools

- `draco.clip.simplify(obj, tolerance=0.001)` drops keys the curve doesn't need; every removal is checked
  against the original at each frame (a baked walk: 1419 -> 330 keys, bone tips within 3 mm).
- `draco.clip.loop_check(obj)` lists the curves whose last key differs from the first (the loop "pop");
  `fix=True` copies frame 1 onto the end. Root-motion curves are skipped.
- `draco.clip.trim(obj, start, end)` keeps a range and moves it to start at frame 1.
- `draco.clip.event(obj, frame, "Footstep")` adds a Unity animation event. `draco.export.to_unity` writes
  `SK_Hero@Walk.fbx.draco.json` beside the clip, and the Draco import script turns it into the clip's events and
  Loop Time flag.

All take `action=` to work on a clip that isn't the current one.

## Secondary motion (tails, hair, jiggle)

Animate the body first, then `draco.rig.spring(rig, "Tail1")` bakes spring motion onto that bone and its child
chain (or a list of bone names) over the scene range: the tip trails moves, swings past and settles. `stiffness`
(0.15) pulls it back each frame, `damping` (0.4) takes out bounce; floppier ears and hair want 0.08 / 0.25. Keys
are plain rotations, so they export to Unity. Run it again after changing the body animation.

## Flags, banners, cloth loops

`rig = draco.make.flag(width=1.5, height=1.0, frames=48, sway=12)` builds a flag on a pole as one skinned mesh on a
bone chain, with a seamless looping wave (the last frame is the first). It costs a few bones at runtime instead of
a cloth sim. `draco.export.to_unity(project, [rig])` writes `Flag_Rig.fbx` as a Generic rig with Loop Time on. Any
rig without Mixamo bones goes this way, as one FBX with its clip inside.

## Mechanical rigs (no skinning)

Doors, wheels, turrets and robots: parent rigid parts to bones or empties
(`part.parent = rig; part.parent_type = "BONE"; part.parent_bone = "arm"`). Nothing deforms, nothing
breaks. Pivots go where the real hinge is: set the origin there before parenting.

Creatures and anything that isn't a person (dragons, crabs, tails, tentacles, plants): `job =
draco.rig.auto(obj)` sends the mesh to SkinTokens, an AI rigger (MIT; installed with AssetFurnace's Auto-rig, or
set `SKINTOKENS_HOME`). It runs in the background, about a minute or two; the result lands by itself as
`RIG_<name>` with the mesh skinned to it in 'Rigged', and the original is hidden. Unity imports it as Generic.
Bone names are SkinTokens' own, so animate with keyframes, or `draco.rig.spring(rig, bones)` for tails and ears.

AI-made people (a Pixal3D character, a scan): `draco.rig.auto(obj, humanoid=True)`. After SkinTokens, AssetFurnace's
mapper finds the body by the skeleton's shape and Draco gives it Mixamo names, a HeadTop_End bone and the arm pose,
so it lands as `SK_<name>`: Unity Humanoid, and `walk`, `run`, `jump`, `idle`, `attack` and `apply_action` work on
it. Hair, capes and gear keep their own bones. If no full body is found it lands as Generic and says what was
missing. The model must face -Y, like every Draco character. For simple stylised people `rig.humanoid` is still
quicker and needs no AI. If SkinTokens isn't set
up, ask the user before running `draco-blender-mcp setup-ai --only autorig --yes` (about 5 GB); never unasked.

Cars: `draco.rig.vehicle(car)` finds the wheels (round parts touching the ground, car facing -Y) and makes
`RIG_<name>` with bones Root, Body and Wheel_FL/FR/RL/RR. `rig["speed"]` (m/s) spins the wheels and `rig["steer"]`
(degrees) turns the front ones, through drivers. Key those properties to animate; when you set them from a
script, call `rig.update_tag()` afterwards or Blender keeps the old value. Drivers don't reach Unity: bake
the clip (`bpy.ops.nla.bake(visual_keying=True, bake_types={"POSE"})`) or spin wheels from a game script.

## Export

`draco.export.unity_fbx(path, [rig, *parts], animations=True)`. In Unity set the clip to Loop Time
for loops.
