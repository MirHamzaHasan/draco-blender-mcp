---
name: rendering
description: Store graphics and media from 3D - app icons, store screenshots, sprite sheets, turntable videos, cutscene cameras, and long renders as background jobs.
---

# Rendering

Every `draco.render` call builds a temporary studio: a camera framed tight on the model, three soft suns, a
neutral world and the Standard view transform (palette colours stay true). Everything else in the scene is
hidden for the render, and all of it is put back after. EEVEE by default; `engine="cycles"` or `"workbench"`.

| Need | Call |
|---|---|
| App or store icon | `draco.render.icon(obj, "/out/icon.png", size=1024, bg="#2b6cb0")` |
| Transparent icon or thumbnail | `draco.render.icon(obj, path, bg=None)` |
| Product shot on white | `draco.render.product(obj, path, size=2048)`: soft studio light, one soft key shadow on a Cycles shadow catcher, composited on `bg` (white by default) |
| 360 panorama / skybox | `draco.render.panorama(path, size=4096)`: equirectangular 2:1 from the scene camera (or 1.7 m above the middle), Cycles; pair with `draco.export.usd("scene.usdz")` for AR |
| Glow that survives transparency | `draco.render.glow(path, strength=1, radius=0.05)` after any PNG render: bright/emissive parts get a halo with its own alpha, so it shows on any background |
| Icon A/B test set | `draco.render.icon_variants(obj, "/out/icons", n=10)`: angle, background, light side; plus a sheet |
| Store screenshots | `draco.render.store_shots(objs, "/out/store", device="phone", angles=((35, 20), (-35, 12)))` |
| Sprite sheet of a clip | `draco.render.sprite_sheet(rig, "SK_Hero_Walk", frames=8, size=128, path=...)` |
| Pixel-art sprites | `sprite_sheet(rig, size=32, path=p)` then `draco.render.pixelate(p, colors=16)`: hard alpha, one shared palette, 1 px outline (`outline=None` to skip); import in the engine with point filtering, no compression |
| Fire, smoke, explosion flipbook | `draco.render.flipbook("/out/T_FX_Fire_4x4.png", kind="fire", frames=16, columns=4, size=128)`: Mantaflow sim (`resolution=48`, `length=48` frames) rendered transparent and cropped to the effect, first frame top-left; flames get alpha from their brightness, so they blend without an additive shader. About 10 s at the defaults |
| Turntable video (MP4) | `draco.render.turntable(obj, "/out/spin.mp4", seconds=4)` |
| 9:16 clip for Shorts, Reels, TikTok | `draco.render.turntable(obj, path, aspect="9:16")` or, after `draco.camera.sequence(...)`, `draco.render.video(path, aspect="9:16")`; `size` is the short side |

Devices: `phone` 1080x1920, `iphone` 1290x2796, `tablet` 2048x2732, `landscape` 1920x1080, or `(w, h)`.
Stores reject icons with transparency: pass `bg`. Angles are `(yaw, pitch)` in degrees: `(0, 5)` front,
`(35, 20)` front-left three-quarter, `(90, 0)` right side (sprite sheets default to the side).

Each call attaches a small preview. Sprite sheets frame every frame of the clip the same way, so the
character doesn't jump between cells.

## Cutscenes

```python
print(draco.camera.sequence([
    {"move": "dolly", "target": house, "seconds": 3},
    {"move": "orbit", "target": hero, "line": "We leave before dark."},   # length from the line
    {"move": "static", "target": hero, "shake": 0.3, "seconds": 2, "angle": 20},
], fps=24))
job = draco.render.video("/out/cut.mp4", size=720, background=True)
```

Moves: `static`, `dolly` (in), `push` (out), `orbit`, `rise`. Each shot gets its own camera aimed at the
target (an object or a list), framed from its bounds, keys eased in and out. Timeline markers cut between
cameras. `line` sets the shot length from the words (~2.5 a second plus a beat); `seconds` overrides it.
`angle` is the yaw in degrees (default -30, front-left), plus `pitch`, `lens`, `shake` (0-1). Running it
again replaces the shots.

## Previz from a storyboard

```python
print(draco.camera.storyboard([
    {"subject": "home:house", "move": "push", "seconds": 2},
    {"subject": "mia:character", "move": "dolly", "line": "I told you the bridge would not hold."},
    {"subject": ["mia", "truck:vehicle"], "move": "orbit"},
    {"subject": "bridge:span", "move": "rise"},          # unknown kind: a 1 m grey box
    {"subject": ["home", "mia", "truck", "bridge"], "move": "static", "pitch": 25},
]))
draco.render.video("/out/previz.mp4", size=540, engine="workbench")
```

`name:kind` makes one blockout per name (`draco.make.<kind>` for character, house, tree, rock, crate, vehicle,
fence; a box otherwise; an existing object of that name is used as is), new ones in a row `spacing` m apart. Later
shots reuse a name without the kind. The other keys go straight to `sequence()`. Move the blockouts and run it again
to re-cut.

## Charts from data

`bars = draco.make.chart("sales.csv")` turns a CSV (header row, first column labels, each number column a
coloured series; "1,340" style numbers are fine), a `{label: value}` dict or `[(label, v1, v2)]` rows into 3D
bars that grow one after another, the tallest `height` m, labels on the floor. Then
`draco.camera.sequence([{"move": "static", "target": bars, "seconds": 3.5}])` and `draco.render.video(path)`.

## Long renders

`execute` stops at 60 s and Blender freezes while rendering. Anything longer goes to a background job:
`job = draco.render.turntable(obj, path, background=True)` returns a `draco.jobs` job; check it on later
calls with `job.status()` and `job.result(wait=30)`. Any other render works the same way through
`draco.jobs.start("draco.render.icon('Car', '/out/icon.png', size=2048, engine='cycles')")`.
