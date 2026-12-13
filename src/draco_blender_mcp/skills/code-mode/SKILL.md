---
name: code-mode
description: How to work with this server - one execute per task, the Δ line, state, saved scripts, snapshots, and bpy that runs on any Blender version.
---

# Code Mode

## One script per task

Write the whole job as one `execute`: build, loop, check and export inside Blender, then print a
short summary. Every reply ends with a **Δ line** (objects added/removed, faces, materials, mode),
so a second call just to verify is rarely needed. Each call is one undo step.

- `state` is a dict that survives between calls: `state["crates"] = [o.name for o in made]`.
- Set `result = ...` to return a value; big results are summarised automatically.
- Default output cap is 3,000 characters. Print counts and names, not dumps.
- Errors name the failing line and often carry a `hint:`. Fix and resend only the broken part.
- Look before you build: `draco.scene.stats()` for totals, `draco.scene.summary("Crate*")` for one line
  per object, `draco.scene.objects(pattern, type)` for the objects themselves, `draco.scene.tris(obj)`.
  `draco.scene.clear()` empties the scene.

## Save points

`draco.checkpoint("before roof")` saves the whole scene (a .blend copy in the temp folder; your file isn't
touched). `draco.rollback("before roof")` puts it back exactly, discarding everything since: try a risky change,
look, roll back if it's wrong. `draco.scene.checkpoints()` lists them (`draco.scene.checkpoint` and `draco.scene.rollback` are the same functions). After a rollback Blender is editing the
checkpoint copy, so use File > Save As to save over your own file. Images painted or generated but never saved
aren't in the copy: pack them first.

## Reuse instead of resending

`draco.scripts.save("prep_mobile", code, "decimate + check + export")` once, then
`draco.scripts.run("prep_mobile", max_tris=300)` on later turns. Keyword arguments become
variables inside the script. `draco.scripts.list()` shows what's saved. `draco.scripts.delete(name)` removes one.
`draco.scripts.to_addon("prep_mobile", "prep.zip", params={"max_tris": 300})` turns a saved script into an add-on
anyone can install (Preferences > Add-ons > Install from Disk): a Run button in the sidebar's Draco tab, and the
params as operator settings. Scripts that call `draco.*` need this add-on enabled too.

Community plugins add `draco.<name>` modules and skills: folders in `~/.draco-blender-mcp/plugins/` (or the
`DRACO_BLENDER_PLUGINS` paths), loaded when the add-on starts. `draco.load_plugins()` picks up a new one without a
restart; `search` finds plugin helpers like the built-in ones.

## Seeing the result

`draco.snap.viewport()` attaches a framed 384px JPEG without gizmos. Take one at the end of a task,
not after every step. `viewport(768)` when detail matters.
`draco.snap.sheet()` puts front, right, top and 3/4 views in one image: the cheapest full check of a model.
`draco.snap.compare("front")` puts a reference from `draco.ref.load` on the left and the model on the right,
same orthographic view, cropped to the reference: one look shows what is off.
To review an edit: `draco.snap.before()`, make the change, then `draco.snap.diff()`: before on the left,
after on the right with changed pixels red inside a box, from the same view. It also says how much changed.

## Long work: background jobs

`execute` stops at 60 s and Blender freezes while it runs. Renders, big bakes and simulations go in a job: a
separate background Blender on a copy of the current scene, so this one stays usable.

```python
state["r"] = draco.jobs.start('''
s = bpy.context.scene; s.render.filepath = "/tmp/shot.png"
bpy.ops.render.render(write_still=True); result = s.render.filepath
''', name="hero")            # job code sees bpy, draco, progress(0..1); set `result`
```

Later calls: `state["r"].status()` (`running 40%, frame 2/4 (12s)`: from `progress()` calls, else render
samples and frames for Cycles and Eevee, fresh every second or two; frame totals show from frame 2),
`.result(wait=30)`, `.log()`, `.cancel()`; `draco.jobs.status()` lists all, `draco.jobs.get("hero")` finds one.
The job works on a snapshot: changes made in it stay in its copy unless it saves files.

## Safety mode

If a write fails with `PermissionError: safety mode: ...`, the user has turned on Safety Mode in the add-on
preferences. Write inside one of the allowed folders the error lists (temp and `~/.draco-blender-mcp` always
are), or ask the user to add a folder. Don't try to get round it. Background jobs and external programs don't run
in safety mode.

## Free addons

Draco never needs an addon, but some make a job better (UV packing, texture layers, weight painting, retopology).
When one would help, `draco.addons.suggest("the task")` names them, whether each is on, and what Draco already
does instead. Tell the user and ask; don't install on your own. Bundled ones (Node Wrangler, Rigify) just need
`draco.addons.enable(id)`. For the rest, only after the user says yes: `draco.addons.install(id, yes=True)` installs
from extensions.blender.org (hash-checked) and turns it on. `draco.addons.find("words")` searches that site;
`draco.addons.installed()` lists what's on and `draco.addons.has(id)` checks one. Addons hosted elsewhere get a link for the user to install by hand.

## Several Blenders

Open another Blender, set a different port in its Draco MCP sidebar and click Connect, then
`execute(code, blender="9877")`. With `BLENDER_INSTANCES="main=9876,bake=9877"` in the MCP server's env, use
names: `blender="bake"`. Calls to different instances run in parallel: bake in one while modelling in another.

## bpy that works everywhere

- Find nodes by `type`, never by name (names are localised):
  `next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")`.
- Socket names changed in 4.0: `node.inputs.get("Emission Color") or node.inputs.get("Emission")`.
- Read enum values instead of guessing:
  `[i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]`.
- Prefer `bpy.data`, `bmesh` and modifiers over `bpy.ops`: no context needed and faster.
- If an operator needs the viewport: `with bpy.context.temp_override(area=area, region=region, active_object=obj, selected_objects=[obj]):`.
- `mode_set` needs an active visible object; always return to OBJECT mode (`try/finally`).
- 5.0+ always uses nodes on materials; 4.4+ uses slotted actions (see the animation skill).
- Units are metres. Door 2.1 m, table 0.75 m, person 1.7 m.
- Unsure of a signature? `search("bpy.ops.mesh.bevel")` reads the live API from this Blender.
