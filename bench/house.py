GEO = '''
import bpy, bmesh, math, mathutils
def box(name, size, loc):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.name = name; o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return o
def bars(name, parts):
    bm = bmesh.new()
    for size, loc in parts:
        g = bmesh.ops.create_cube(bm, size=1)["verts"]
        bmesh.ops.transform(bm, verts=g, matrix=mathutils.Matrix.LocRotScale(mathutils.Vector(loc), None, mathutils.Vector(size)))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
ground = box("SM_Ground", (18, 16, 0.1), (0, -1, -0.05))
floor = box("SM_Foundation", (8.4, 6.4, 0.3), (0, 0, 0.15))
walls = [box("SM_Wall_Front", (8, 0.25, 3), (0, -2.875, 1.8)), box("SM_Wall_Back", (8, 0.25, 3), (0, 2.875, 1.8)),
         box("SM_Wall_Left", (0.25, 5.5, 3), (-3.875, 0, 1.8)), box("SM_Wall_Right", (0.25, 5.5, 3), (3.875, 0, 1.8))]
WIN = [("SM_Wall_Front", "y", (-2.4, -2.875, 2.1)), ("SM_Wall_Front", "y", (2.4, -2.875, 2.1)), ("SM_Wall_Back", "y", (0, 2.875, 2.1)),
       ("SM_Wall_Left", "x", (-3.875, 0, 2.1)), ("SM_Wall_Right", "x", (3.875, 0, 2.1))]
cuts = [("SM_Wall_Front", (1.0, 0.6, 2.1), (0, -2.875, 1.35))] + [(w, (1.2, 0.6, 1.0) if ax == "y" else (0.6, 1.2, 1.0), loc) for w, ax, loc in WIN]
for wall_name, size, loc in cuts:
    c = box("Cutter", size, loc); w = bpy.data.objects[wall_name]
    m = w.modifiers.new("Cut", "BOOLEAN"); m.object = c; m.operation = "DIFFERENCE"; m.solver = "EXACT"
    bpy.context.view_layer.objects.active = w; bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(c, do_unlink=True)
me = bpy.data.meshes.new("SM_Roof")
v = [(-4.5, -3.5, 3.25), (4.5, -3.5, 3.25), (4.5, 0, 5.3), (-4.5, 0, 5.3), (-4.5, 3.5, 3.25), (4.5, 3.5, 3.25)]
me.from_pydata(v, [], [(0, 1, 2, 3), (3, 2, 5, 4)]); roof = bpy.data.objects.new("SM_Roof", me); bpy.context.scene.collection.objects.link(roof)
s = roof.modifiers.new("Thick", "SOLIDIFY"); s.thickness = 0.18
bpy.context.view_layer.objects.active = roof; bpy.ops.object.modifier_apply(modifier=s.name)
gm = bpy.data.meshes.new("SM_Gables"); gv = [(-3.9, -2.9, 3.3), (-3.9, 2.9, 3.3), (-3.9, 0, 5.1), (3.9, -2.9, 3.3), (3.9, 2.9, 3.3), (3.9, 0, 5.1)]
gm.from_pydata(gv, [], [(0, 1, 2), (3, 5, 4)]); gables = bpy.data.objects.new("SM_Gables", gm); bpy.context.scene.collection.objects.link(gables)
chimney = box("SM_Chimney", (0.6, 0.6, 1.8), (2.2, 1.2, 5.0)); cap = box("SM_ChimneyCap", (0.8, 0.8, 0.12), (2.2, 1.2, 5.95))
door = box("SM_Door", (0.95, 0.08, 2.05), (0, -2.93, 1.32))
knob = bpy.ops.mesh.primitive_uv_sphere_add(radius=0.05, segments=12, ring_count=8, location=(0.35, -3.0, 1.3)); knob = bpy.context.object; knob.name = "SM_DoorKnob"
panes = [box(f"SM_Window_{i}", (1.15, 0.04, 0.95) if ax == "y" else (0.04, 1.15, 0.95), loc) for i, (w, ax, loc) in enumerate(WIN)]
fr = []
for w, ax, (x, y, z) in WIN:
    if ax == "y":
        fr += [((1.3, 0.12, 0.08), (x, y, z + 0.52)), ((1.3, 0.12, 0.08), (x, y, z - 0.52)), ((0.08, 0.12, 1.1), (x - 0.62, y, z)),
               ((0.08, 0.12, 1.1), (x + 0.62, y, z)), ((0.05, 0.1, 0.95), (x, y, z))]
    else:
        fr += [((0.12, 1.3, 0.08), (x, y, z + 0.52)), ((0.12, 1.3, 0.08), (x, y, z - 0.52)), ((0.12, 0.08, 1.1), (x, y - 0.62, z)),
               ((0.12, 0.08, 1.1), (x, y + 0.62, z)), ((0.1, 0.05, 0.95), (x, y, z))]
fr += [((1.15, 0.14, 0.1), (0, -2.875, 2.45)), ((0.1, 0.14, 2.2), (-0.55, -2.875, 1.35)), ((0.1, 0.14, 2.2), (0.55, -2.875, 1.35))]
frames = bars("SM_Frames", fr)
sills = bars("SM_Sills", [((1.4, 0.3, 0.08) if ax == "y" else (0.3, 1.4, 0.08), (x, y - 0.1 if ax == "y" and y < 0 else y + (0.1 if ax == "y" else 0), z - 0.58)) for w, ax, (x, y, z) in WIN])
step = box("SM_Step", (1.6, 0.6, 0.15), (0, -3.4, 0.08))
path = bars("SM_Path", [((0.9, 0.6, 0.06), (0.15 * (-1) ** i, -4.1 - i * 0.9, 0.03)) for i in range(4)])
bushes = []
for i, (x, y, r) in enumerate([(-2.0, -3.6, 0.55), (2.0, -3.6, 0.55), (-4.6, -2.0, 0.7), (4.6, 1.5, 0.75)]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=r, location=(x, y, r * 0.75)); b = bpy.context.object; b.name = f"SM_Bush_{i}"; bushes.append(b)
'''
ANIM = '''
scene = bpy.context.scene; scene.frame_start, scene.frame_end = 1, 80; scene.render.fps = 30
cur = scene.cursor.location.copy(); scene.cursor.location = (-0.475, -2.93, 1.32)
bpy.ops.object.select_all(action="DESELECT"); door.select_set(True); bpy.context.view_layer.objects.active = door
bpy.ops.object.origin_set(type="ORIGIN_CURSOR"); scene.cursor.location = cur
knob.parent = door; knob.matrix_parent_inverse = door.matrix_world.inverted()
for f, deg in ((1, 0), (30, -100), (50, -100), (80, 0)):
    door.rotation_euler.z = math.radians(deg); door.keyframe_insert("rotation_euler", index=2, frame=f)
ad = door.animation_data; ad.action.name = "Door_Open"
if hasattr(ad, "action_slot"):
    from bpy_extras import anim_utils
    fcs = list(anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves)
else:
    fcs = list(ad.action.fcurves)
for fc in fcs:
    fc.modifiers.new("CYCLES")
    for k in fc.keyframe_points: k.interpolation = "BEZIER"; k.easing = "EASE_IN_OUT"
door.rotation_euler.z = 0
print("Door_Open: 80 frames, loops")
'''
ASSIGN = '''
def pick(n):
    if n.startswith("SM_Wall"): return brick
    if n == "SM_Gables": return plaster
    if n in ("SM_Roof",): return tiles
    if n in ("SM_Door", "SM_Frames"): return wood
    if n.startswith("SM_Window"): return glass
    if n in ("SM_Ground",) or n.startswith("SM_Bush"): return grass
    if n == "SM_DoorKnob": return metal
    if n == "SM_Sills": return plaster
    return stone
'''
RAW_MATS = '''
def preset(name, cols, rough, metal, tex, tscale, bump):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = m.node_tree; nodes, links = nt.nodes, nt.links
    b = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    for n in [n for n in nodes if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL")]: nodes.remove(n)
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    m.diffuse_color = (*cols[0], 1)
    if tex is None:
        b.inputs["Base Color"].default_value = (*cols[0], 1)
        for key, val in (("Transmission Weight", 1.0), ("IOR", 1.45)):
            if key in b.inputs: b.inputs[key].default_value = val
        b.inputs["Alpha"].default_value = 0.35; return m
    coord = nodes.new("ShaderNodeTexCoord"); mp = nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (tscale,) * 3
    links.new(coord.outputs["Object"], mp.inputs["Vector"])
    if tex in ("brick", "tiles"):
        t = nodes.new("ShaderNodeTexBrick")
        t.inputs["Color1"].default_value = (*cols[0], 1); t.inputs["Color2"].default_value = (*cols[1], 1); t.inputs["Mortar"].default_value = (*cols[2], 1)
        if tex == "tiles":
            for key, val in (("Brick Width", 0.35), ("Row Height", 0.18), ("Mortar Size", 0.01)):
                if key in t.inputs: t.inputs[key].default_value = val
            t.offset = 0.5
        links.new(mp.outputs["Vector"], t.inputs["Vector"]); col, fac = t.outputs["Color"], t.outputs["Fac"]
    else:
        t = nodes.new({"wave": "ShaderNodeTexWave", "noise": "ShaderNodeTexNoise", "voronoi": "ShaderNodeTexVoronoi"}[tex])
        if tex == "wave": t.inputs["Distortion"].default_value = 6.0; t.inputs["Detail"].default_value = 3.0
        links.new(mp.outputs["Vector"], t.inputs["Vector"])
        fac = t.outputs["Fac"] if "Fac" in t.outputs else t.outputs["Distance"]
        ramp = nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].color = (*cols[0], 1); ramp.color_ramp.elements[1].color = (*cols[1], 1)
        links.new(fac, ramp.inputs["Fac"]); col = ramp.outputs["Color"]
    links.new(col, b.inputs["Base Color"])
    if bump:
        bn = nodes.new("ShaderNodeBump"); bn.inputs["Strength"].default_value = bump
        links.new(fac, bn.inputs["Height"]); links.new(bn.outputs["Normal"], b.inputs["Normal"])
    return m
brick = preset("M_Brick", ((0.45, 0.16, 0.1), (0.55, 0.22, 0.13), (0.78, 0.75, 0.7)), 0.85, 0, "brick", 3, 0.4)
tiles = preset("M_RoofTiles", ((0.42, 0.1, 0.07), (0.52, 0.15, 0.09), (0.18, 0.06, 0.04)), 0.7, 0, "tiles", 2.5, 0.6)
wood = preset("M_Wood", ((0.3, 0.17, 0.08), (0.45, 0.27, 0.13)), 0.6, 0, "wave", 2, 0.15)
plaster = preset("M_Plaster", ((0.8, 0.77, 0.7), (0.86, 0.83, 0.77)), 0.9, 0, "noise", 6, 0.1)
stone = preset("M_Stone", ((0.32, 0.32, 0.31), (0.52, 0.51, 0.49)), 0.85, 0, "voronoi", 3, 0.5)
grass = preset("M_Grass", ((0.1, 0.28, 0.06), (0.22, 0.42, 0.1)), 0.9, 0, "noise", 8, 0.2)
metal = preset("M_Metal", ((0.6, 0.6, 0.62), (0.7, 0.7, 0.72)), 0.3, 1, "noise", 10, 0.05)
glass = preset("M_Glass", ((0.55, 0.72, 0.85), (0.6, 0.78, 0.9)), 0.05, 0, None, 1, 0)
''' + ASSIGN + '''
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    o.data.materials.clear(); o.data.materials.append(pick(o.name))
print("8 materials assigned to", len([o for o in bpy.data.objects if o.type == "MESH"]), "meshes")
'''
DRACO_MATS = '''
P = draco.mat.preset
brick, tiles, wood, plaster = P("M_Brick", "brick"), P("M_RoofTiles", "roof_tiles"), P("M_Wood", "wood"), P("M_Plaster", "plaster")
stone, grass, metal, glass = P("M_Stone", "stone"), P("M_Grass", "grass"), P("M_Metal", "metal"), P("M_Glass", "glass")
''' + ASSIGN + '''
for o in draco.scene.objects("SM_*", "MESH"): draco.mat.assign(o, pick(o.name))
'''
