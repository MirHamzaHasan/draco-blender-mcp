"""Geometry Nodes setups as live modifiers with plain inputs: scatter and building. Only nodes that exist from
Blender 4.2 to 5.x, found by type and socket name, so the trees survive version changes."""

import bpy

from . import mat


def _sock(sockets, name):
    """The socket called `name` that the node's current mode uses (Random Value etc. keep hidden twins)."""
    live = [s for s in sockets if s.name == name and getattr(s, "enabled", True) and not getattr(s, "is_unavailable", False)]
    return (live or [s for s in sockets if s.name == name])[0]


def _group(name, inputs):
    """A geometry node group with Geometry in and out plus `inputs` [(name, socket type, default)]."""
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for n, kind, default in inputs:
        s = ng.interface.new_socket(n, in_out="INPUT", socket_type=kind)
        s.default_value = default
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    return ng, ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")


def set_input(modifier, name, value):
    """Set a Geometry Nodes modifier input by its name, e.g. set_input(obj.modifiers["Building"], "Floors", 6).
    Works on 4.2 to 5.x (5.2 moved inputs from mod[id] to mod.properties.inputs)."""
    ident = next((i.identifier for i in modifier.node_group.interface.items_tree
                  if i.item_type == "SOCKET" and i.in_out == "INPUT" and i.name == name), None)
    if ident is None:
        raise ValueError(f"{modifier.node_group.name} has no input {name!r}")
    props = getattr(modifier, "properties", None)
    if props is not None and hasattr(props, "inputs"):
        getattr(props.inputs, ident).value = value
    else:
        modifier[ident] = value
    modifier.id_data.update_tag()  # re-evaluate with the new value
    return modifier


def _modifier(obj, ng, values):
    m = obj.modifiers.new(ng.name, "NODES")
    m.node_group = ng
    for k, v in values.items():
        set_input(m, k, v)
    return m


def scatter(target, instance, density=1.0, seed=0, scale=(0.8, 1.2), name=None):
    """Geometry Nodes scatter: instances of `instance` (an object, or a collection for a random pick of its objects)
    upright with random yaw and size over `target`'s faces, `density` per m2. A live modifier: change Density, Seed,
    Scale Min/Max in it. Thousands are cheap; draco.mesh.bake_modifiers(target) makes them real for export."""
    target = bpy.data.objects[target] if isinstance(target, str) else target
    if isinstance(instance, str):
        instance = bpy.data.collections.get(instance) or bpy.data.objects[instance]
    ng, gin, gout = _group(name or f"Scatter_{instance.name}", [
        ("Density", "NodeSocketFloat", density), ("Seed", "NodeSocketInt", seed),
        ("Scale Min", "NodeSocketFloat", scale[0]), ("Scale Max", "NodeSocketFloat", scale[1])])
    N, L = ng.nodes, ng.links
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    inst = N.new("GeometryNodeInstanceOnPoints")
    if isinstance(instance, bpy.types.Collection):
        info = N.new("GeometryNodeCollectionInfo")
        info.inputs["Collection"].default_value = instance
        info.inputs["Separate Children"].default_value = True
        info.inputs["Reset Children"].default_value = True
        inst.inputs["Pick Instance"].default_value = True
        pick = N.new("FunctionNodeRandomValue")
        pick.data_type = "INT"
        _sock(pick.inputs, "Max").default_value = 1000
        L.new(gin.outputs["Seed"], _sock(pick.inputs, "Seed"))
        L.new(_sock(pick.outputs, "Value"), inst.inputs["Instance Index"])
    else:
        info = N.new("GeometryNodeObjectInfo")
        info.inputs["Object"].default_value = instance
        info.inputs["As Instance"].default_value = True
    yaw, size = N.new("FunctionNodeRandomValue"), N.new("FunctionNodeRandomValue")
    yaw.data_type = size.data_type = "FLOAT"
    _sock(yaw.inputs, "Max").default_value = 6.2832
    _sock(yaw.inputs, "Seed").default_value = 1  # a different stream from the size
    rot = N.new("ShaderNodeCombineXYZ")
    join = N.new("GeometryNodeJoinGeometry")
    L.new(gin.outputs["Geometry"], dist.inputs["Mesh"])
    L.new(gin.outputs["Density"], dist.inputs["Density"])
    L.new(gin.outputs["Seed"], dist.inputs["Seed"])
    L.new(gin.outputs["Scale Min"], _sock(size.inputs, "Min"))
    L.new(gin.outputs["Scale Max"], _sock(size.inputs, "Max"))
    L.new(_sock(yaw.outputs, "Value"), rot.inputs["Z"])
    L.new(dist.outputs["Points"], inst.inputs["Points"])
    L.new(info.outputs[0], inst.inputs["Instance"])
    L.new(rot.outputs[0], inst.inputs["Rotation"])
    L.new(_sock(size.outputs, "Value"), inst.inputs["Scale"])
    L.new(gin.outputs["Geometry"], join.inputs[0])
    L.new(inst.outputs["Instances"], join.inputs[0])
    L.new(join.outputs[0], gout.inputs["Geometry"])
    if isinstance(instance, bpy.types.Object):
        instance.hide_render = True
        instance.hide_set(True)
    return _modifier(target, ng, {"Density": density, "Seed": seed, "Scale Min": scale[0], "Scale Max": scale[1]})


def building(width=10.0, depth=8.0, floors=4, floor_height=3.0, bay=2.5, window=0.6, name="Building"):
    """Geometry Nodes building: a block of `floors` storeys with a recessed glass window in every `bay` m of every
    wall, origin at the ground centre. All live inputs on its modifier (Width, Depth, Floors, Floor Height, Bay,
    Window = window size as a fraction of the bay). draco.mesh.bake_modifiers(obj) for a plain mesh."""
    ng, gin, gout = _group(name, [
        ("Width", "NodeSocketFloat", width), ("Depth", "NodeSocketFloat", depth), ("Floors", "NodeSocketInt", floors),
        ("Floor Height", "NodeSocketFloat", floor_height), ("Bay", "NodeSocketFloat", bay),
        ("Window", "NodeSocketFloat", window)])
    N, L = ng.nodes, ng.links

    def math(op, a, b=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                L.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]

    height = math("MULTIPLY", gin.outputs["Floors"], gin.outputs["Floor Height"])
    cube = N.new("GeometryNodeMeshCube")
    size = N.new("ShaderNodeCombineXYZ")
    for axis, s in (("X", gin.outputs["Width"]), ("Y", gin.outputs["Depth"]), ("Z", height)):
        L.new(s, size.inputs[axis])
    L.new(size.outputs[0], cube.inputs["Size"])
    # one face per bay and per floor: vertices = round(length / bay) + 1
    for axis, s in (("X", gin.outputs["Width"]), ("Y", gin.outputs["Depth"])):
        L.new(math("ADD", math("ROUND", math("MAXIMUM", math("DIVIDE", s, gin.outputs["Bay"]), 1.0)), 1.0),
              cube.inputs[f"Vertices {axis}"])
    L.new(math("ADD", gin.outputs["Floors"], 1.0), cube.inputs["Vertices Z"])
    lift = N.new("GeometryNodeTransform")
    up = N.new("ShaderNodeCombineXYZ")
    L.new(math("MULTIPLY", height, 0.5), up.inputs["Z"])
    L.new(cube.outputs["Mesh"], lift.inputs["Geometry"])
    L.new(up.outputs[0], lift.inputs["Translation"])
    # walls only: faces whose normal is horizontal
    normal, sep = N.new("GeometryNodeInputNormal"), N.new("ShaderNodeSeparateXYZ")
    L.new(normal.outputs[0], sep.inputs[0])
    walls = math("LESS_THAN", math("ABSOLUTE", sep.outputs["Z"]), 0.5)
    ext1, shrink, ext2 = N.new("GeometryNodeExtrudeMesh"), N.new("GeometryNodeScaleElements"), N.new("GeometryNodeExtrudeMesh")
    for e in (ext1, ext2):
        e.mode = "FACES"
        e.inputs["Individual"].default_value = True
    ext1.inputs["Offset Scale"].default_value = 0.0  # a copy of each wall face to shrink into the window
    ext2.inputs["Offset Scale"].default_value = -0.15  # push the glass in
    L.new(lift.outputs[0], ext1.inputs["Mesh"])
    L.new(walls, ext1.inputs["Selection"])
    L.new(ext1.outputs["Mesh"], shrink.inputs["Geometry"])
    L.new(ext1.outputs["Top"], shrink.inputs["Selection"])
    L.new(gin.outputs["Window"], shrink.inputs["Scale"])
    L.new(shrink.outputs[0], ext2.inputs["Mesh"])
    L.new(ext1.outputs["Top"], ext2.inputs["Selection"])
    wall = mat.pbr(f"M_{name}_Wall", (0.75, 0.72, 0.66, 1), roughness=0.85)
    glass = mat.pbr(f"M_{name}_Glass", (0.2, 0.3, 0.4, 1), metallic=0.3, roughness=0.1)
    # materials on the geometry itself: exporters read the evaluated mesh, not the object's slots
    wall_m, glass_m = N.new("GeometryNodeSetMaterial"), N.new("GeometryNodeSetMaterial")
    wall_m.inputs["Material"].default_value, glass_m.inputs["Material"].default_value = wall, glass
    L.new(ext2.outputs["Mesh"], wall_m.inputs["Geometry"])
    L.new(wall_m.outputs[0], glass_m.inputs["Geometry"])
    L.new(ext2.outputs["Top"], glass_m.inputs["Selection"])
    L.new(glass_m.outputs[0], gout.inputs["Geometry"])
    me = bpy.data.meshes.new(f"SM_{name}")
    obj = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(obj)
    _modifier(obj, ng, {})
    return obj
