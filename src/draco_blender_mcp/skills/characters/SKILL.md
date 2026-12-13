---
name: characters
description: Characters for games - a quick low-poly humanoid, a Mixamo-named skeleton with skinning, walk, run, idle, jump, attack, hit and death clips, Mixamo retargeting, mocap from video, and Unity Humanoid export.
---

# Characters

## A character in four lines

```python
c = draco.make.character(seed=3)            # blocky low-poly humanoid, T-pose, facing -Y, palette colours
print(draco.rig.humanoid(c))                # SK_Character_3: 23 Mixamo-named bones, skinned
rig = bpy.data.objects["SK_Character_3"]
print(draco.rig.walk(rig)); print(draco.rig.idle(rig))
print(draco.export.to_unity("<UnityProject>"))   # SK_Character_3.fbx + @Walk + @Idle, Humanoid
```

## Your own mesh

- Stand it upright on the ground, facing -Y (Blender's front view looks at its face).
  T-pose or A-pose both work; `humanoid` measures the mesh and fits the joints to it (held-out arms are fitted
  to the arm vertices, so the elbow lands on the elbow).
- `draco.rig.humanoid(obj)` builds the skeleton, parents the mesh with automatic weights, and gives any
  vertex the automatic weights missed to its nearest bone, so nothing is left behind.
- Not a person (an animal, a monster, a plant)? `draco.rig.auto(obj)` rigs it with an AI rigger; see the
  animation skill. An AI-made or scanned person with hair, capes or loose clothes: `draco.rig.auto(obj,
  humanoid=True)` gives a Unity Humanoid that Draco's clips drive.
- Check the bends with `draco.snap.sheet()` on a few frames of `walk`. Bad deformation is almost always
  the mesh: very thin parts or intersecting pieces. Joining loose parts with a bit of geometry at the
  joints helps.

## Animations

- `draco.rig.walk(rig, frames=32, stride=1.0)`, `draco.rig.run(rig, frames=20)` and `draco.rig.idle(rig, frames=60)`
  key looping clips, named `<rig>_Walk`, `<rig>_Run`, `<rig>_Idle`.
- Walk and run are built from foot paths with leg IK, so feet don't slide. In place (default) they report the
  speed to move the character at, e.g. `move it at 0.82 m/s for planted feet`. `root_motion=True` moves the Hips
  forward at that speed instead: tick Apply Root Motion on Unity's Animator and the clip walks the character.
- One-shots that start and end at rest: `draco.rig.jump(rig)`, `draco.rig.attack(rig, side="Right")`,
  `draco.rig.hit(rig)`. `draco.rig.death(rig)` ends held, lying on the ground. Each becomes
  `SK_Name@Clip.fbx` in `draco.export.to_unity`.
- Mixamo: download "FBX for Unity", **Without Skin**, then
  `draco.rig.apply_action(rig, "/path/Running.fbx", name="Run")`. Bones are matched by name, the motion
  is copied in world space (so different bone rolls and sizes still line up) and scaled to the rig's
  hip height. The imported file is cleaned out of the scene afterwards.
- Another rig in the scene works too: `draco.rig.apply_action(rig, other_rig)`.

## Mocap from a video

`draco.rig.mocap(rig, "/path/clip.mp4", name="Jacks")` tracks one person with MediaPipe (free, local) and keys
the pose onto the rig at the scene's fps. A 5-second clip takes about 5 seconds.

- MediaPipe runs in a separate Python: `python3 -m pip install mediapipe` (3.9-3.12), then `python=` or
  `DRACO_MEDIAPIPE_PYTHON` points at it. The pose model downloads once to `~/.cache/draco/`.
- Film the whole body, facing the camera or at an angle, steady camera, good light. Loose clothes are fine.
- The landmarks are saved next to the video as `clip.pose.json`; pass that instead of the video to retarget again
  without tracking (`smooth=` frames either side, default 2).
- Plays in place: the lower foot is kept on the ground, so jumps and travel are lost (add root motion by hand or
  use `walk`/`run`). No forearm or head twist. Clean it up with the clip tools (animation skill): `simplify`,
  `trim`, `loop_check`.

## Face: blinks, look-at, expressions

```python
print(draco.face.setup(mesh))             # after draco.rig.humanoid; before any other shape keys
draco.face.blink(mesh)                    # natural blinks keyed over the scene range
draco.face.look_at(mesh, bpy.data.objects["Camera"])   # eyes follow an object (drivers)
draco.face.expression(mesh, "happy", frame=1)          # neutral, happy, sad, surprised, angry
```

`setup` adds eyes (white + pupil) and a mouth on the front of the head, placed on the surface so it works on
blocky and smooth meshes, skinned to the Head bone. Shape keys: `Blink_L/R`, `Look_Left/Right/Up/Down`
(the character's own left), `Mouth_Open/Wide/Round`, `Smile`, `Frown`. They export as Unity blendshapes. Drivers
don't: in Unity, set the Look_* weights from a script. Look-at aims from where the head was at setup.

Lip sync: `draco.face.lipsync(mesh, "/path/line.wav", start=1)` keys the mouth keys to a voice line. With
[Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) (free) on PATH, `rhubarb=` or
`DRACO_RHUBARB`, you get its mouth shapes (A-H, X, mapped in `draco.face.VISEMES`); without it, the mouth opens
with loudness (16-bit WAV). Calling it again replaces the earlier mouth keys.

## Shape keys (blendshapes)

- `draco.shape.slider(obj, "Heavy", scale=(1.3, 1.3, 1))`: character-creator sliders and prop variants.
- `draco.shape.damage(obj, "Damaged", dents=3, seed=0)`: a dented state to blend in at runtime.
- `draco.shape.key(obj, "Smile", fn, group="Mouth")`: anything else; `fn` maps the (N,3) rest coords to new
  ones, `group` limits it to a vertex group (expressions, visemes).
- `draco.shape.drive(obj, "Damaged", obj, "damage")` links a key to a custom property for previews in Blender; `draco.shape.summary(obj)` lists the keys.

They export in the same FBX and show up as blendshapes on Unity's SkinnedMeshRenderer, names intact. Blender's
FBX exporter drops shape keys from objects with modifiers: bake other modifiers first.

## Hair and fur (cards)

`draco.make.hair_cards(scalp, count=400, length=0.35, width=0.08, droop=0.6)` grows alpha cards from a mesh (use a
copy of the head with only the scalp faces, hidden in renders), or `hair_cards(curves_obj)` turns each strand of a
Curves hair object into a card. Brown by default (`color=`). You get one mesh parented to the target, both sides
as real faces, `M_<name>_Cards` with a generated strand texture `T_<name>.png`. glTF exports it as alpha MASK, and
the Unity import script makes `*_Cards` materials cutout. For a skinned head, join the cards into the head mesh
before `rig.humanoid` so they get weights.

## Unity

`draco.export.to_unity(project)` writes `SK_Name.fbx` (the mesh and skeleton) and one
`SK_Name@Clip.fbx` per action. The Draco import script marks every `SK_` file Humanoid, so Unity builds
the avatar from the Mixamo bone names; drag the clips into an Animator Controller.
