---
name: characters
description: Characters for games - a quick low-poly humanoid, a Mixamo-named skeleton with skinning, walk and idle cycles, Mixamo retargeting, and Unity Humanoid export.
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
  T-pose or A-pose both work; `humanoid` measures the mesh and fits the joints to it.
- `draco.rig.humanoid(obj)` builds the skeleton, parents the mesh with automatic weights, and gives any
  vertex the automatic weights missed to its nearest bone, so nothing is left behind.
- Check the bends with `draco.snap.sheet()` on a few frames of `walk`. Bad deformation is almost always
  the mesh: very thin parts or intersecting pieces. Joining loose parts with a bit of geometry at the
  joints helps.

## Animations

- `draco.rig.walk(rig, frames=32, stride=1.0)` and `draco.rig.idle(rig, frames=60)` key looping clips,
  named `<rig>_Walk` and `<rig>_Idle`.
- Mixamo: download "FBX for Unity", **Without Skin**, then
  `draco.rig.apply_action(rig, "/path/Running.fbx", name="Run")`. Bones are matched by name, the motion
  is copied in world space (so different bone rolls and sizes still line up) and scaled to the rig's
  hip height. The imported file is cleaned out of the scene afterwards.
- Another rig in the scene works too: `draco.rig.apply_action(rig, other_rig)`.

## Unity

`draco.export.to_unity(project)` writes `SK_Name.fbx` (the mesh and skeleton) and one
`SK_Name@Clip.fbx` per action. The Draco import script marks every `SK_` file Humanoid, so Unity builds
the avatar from the Mixamo bone names; drag the clips into an Animator Controller.
