"""Physics baked for games: rigid-body drops turned into keyframes, and rigid bodies tagged for Unity."""

import bpy
from mathutils import Matrix


def drop(objects, frames=72, floor=0.0, mass=1.0, friction=0.6, bounce=0.1):
    """Simulate `objects` falling as rigid bodies (convex hulls) onto a floor at z=`floor` and bake the motion to
    keyframes from the current frame; the simulation is removed after, so the animation exports to FBX/GLB."""
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    sc = bpy.context.scene
    f0 = sc.frame_current
    had_world = sc.rigidbody_world is not None
    if not had_world:
        bpy.ops.rigidbody.world_add()
    world = sc.rigidbody_world
    world.point_cache.frame_start, world.point_cache.frame_end = f0, f0 + frames
    ground = bpy.data.objects.new("DracoFloor", bpy.data.meshes.new("DracoFloor"))
    ground.data.from_pydata([(-1e3, -1e3, floor), (1e3, -1e3, floor), (1e3, 1e3, floor), (-1e3, 1e3, floor)], [], [(0, 1, 2, 3)])
    sc.collection.objects.link(ground)
    added = []
    try:
        for o in objs + [ground]:
            if o.rigid_body is None:
                with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                    bpy.ops.rigidbody.object_add(type="PASSIVE" if o is ground else "ACTIVE")
                added.append(o)
            rb = o.rigid_body
            rb.collision_shape = "MESH" if o is ground else "CONVEX_HULL"
            rb.friction, rb.restitution = friction, bounce
            if o is not ground:
                rb.mass = mass
        track = {o: [] for o in objs}
        for f in range(f0, f0 + frames + 1):
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            for o in objs:
                track[o].append(o.evaluated_get(dg).matrix_world.copy())
    finally:
        for o in added:
            if o.name in bpy.data.objects and o.rigid_body is not None:
                with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                    bpy.ops.rigidbody.object_remove()
        bpy.data.meshes.remove(ground.data)
        if not had_world:
            bpy.ops.rigidbody.world_remove()
    for o, mats in track.items():
        o.rotation_mode = "XYZ"
        prev = None
        for k, m in enumerate(mats):
            loc, rot, _ = m.decompose()
            o.location = loc
            o.rotation_euler = rot.to_euler("XYZ", prev) if prev else rot.to_euler("XYZ")
            prev = o.rotation_euler.copy()
            o.keyframe_insert("location", frame=f0 + k)
            o.keyframe_insert("rotation_euler", frame=f0 + k)
    others = any(o.animation_data and o.animation_data.action for o in sc.objects if o not in track)
    sc.frame_end = max(sc.frame_end, f0 + frames) if others else f0 + frames  # FBX/GLB bake the scene range
    sc.frame_set(f0)
    return f"{len(objs)} objects dropped and baked over frames {f0}-{f0 + frames}"


def rigidbody(objects, mass=1.0):
    """Tag objects for Unity: the Draco import script (draco.export.unity_setup) gives each a Rigidbody and a convex
    MeshCollider, so a fractured prop breaks live in the game. Export with draco.export.unity_fbx or to_unity."""
    n = 0
    for o in objects:
        o = bpy.data.objects[o] if isinstance(o, str) else o
        o["unity_rigidbody"] = float(mass)
        n += 1
    return f"{n} objects tagged unity_rigidbody (mass {mass})"
