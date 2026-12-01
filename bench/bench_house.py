"""House benchmark: the same textured, animated house through upstream MCP for Blender 2.3.4 and Draco, in real Blender.

Same setup as bench.py, then:  UPSTREAM_DIR=../upstream-2.3.4 uv run python bench/bench_house.py
Upstream builds it the way its instructions suggest (status, scene info, one piece per execute, raw
node trees); Draco does it in one execute with draco.mat.preset, check.fix and export.unity_fbx.
"""
import os, sys, json, time, asyncio, threading, importlib.util
os.environ["DISABLE_TELEMETRY"] = "true"; os.environ["DRACO_MCP_NO_STATS"] = "1"
import bpy
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UP = os.path.abspath(os.environ.get("UPSTREAM_DIR", os.path.join(ROOT, "..", "upstream-2.3.4")))
sys.path.insert(0, os.path.join(ROOT, "src", "draco_blender_mcp", "addon")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import draco_blender as DA
spec = importlib.util.spec_from_file_location("up_addon", os.path.join(UP, "addon.py"))
UA = importlib.util.module_from_spec(spec); spec.loader.exec_module(UA)
import blender_mcp.server as US, draco_blender_mcp.server as DS
from house import GEO, ANIM, RAW_MATS, DRACO_MATS

class _App:
    background = False
    timers = type("T", (), {"is_registered": staticmethod(lambda f: True), "register": staticmethod(lambda *a, **k: None)})
    def __getattr__(self, n): return getattr(bpy.app, n)
_App = _App()
class _Bpy:
    app = _App
    def __getattr__(self, n): return getattr(bpy, n)
def start(mod, cls, port):
    srv = getattr(mod, cls)(port=port); real = mod.bpy; mod.bpy = _Bpy()
    try: srv.start()
    finally: mod.bpy = real
    return srv
UA.register()
ups = start(UA, "BlenderMCPServer", 19811); drs = start(DA, "DracoMCPServer", 19812)
US.CLI_PORT = 19811; os.environ["BLENDER_PORT"] = "19812"

PROMPT = "Build a house that looks like a house: brick walls, tiled roof, chimney, wooden door and window frames, glass, a path, bushes and grass, real textures, an opening door animation, check it for mobile and export it for Unity with the animation."
PRE = "import bpy, bmesh, math, mathutils\n" + GEO.split("for o in list")[0]
FIND = "\n".join(f"{v} = bpy.data.objects['{n}']" for v, n in (("door", "SM_Door"), ("knob", "SM_DoorKnob")))
RAW_CHECK_EXPORT = '''
import bmesh, os
issues = []
for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    bm = bmesh.new(); bm.from_mesh(o.data); ng = [f for f in bm.faces if len(f.verts) > 4]
    if ng: bmesh.ops.triangulate(bm, faces=ng); bm.to_mesh(o.data)
    bm.free()
    if not o.data.uv_layers:
        bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(angle_limit=1.15); bpy.ops.object.mode_set(mode="OBJECT")
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if tris > 2000: issues.append(f"{o.name}: {tris} tris")
p = "/tmp/draco_bench/house_up/SM_House.fbx"; os.makedirs(os.path.dirname(p), exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.fbx(filepath=p, use_selection=True, apply_scale_options="FBX_SCALE_ALL", apply_unit_scale=True, axis_forward="-Z", axis_up="Y",
    bake_space_transform=True, use_mesh_modifiers=True, mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=True)
print("issues:", issues or "none", "| exported", os.path.getsize(p), "bytes")
'''
UPSTREAM = [
    ("get_addon_status", {}),
    ("get_scene_info", {}),
    ("execute_blender_code", {"code": GEO.split("WIN = [")[0] + 'print("ground, foundation, 4 walls")'}),
    ("execute_blender_code", {"code": PRE + "WIN = [" + GEO.split("WIN = [")[1].split("me = bpy.data.meshes.new")[0] + 'print("door + 5 window openings cut")'}),
    ("execute_blender_code", {"code": PRE + 'me = bpy.data.meshes.new("SM_Roof")' + GEO.split('me = bpy.data.meshes.new("SM_Roof")', 1)[1].split("door = box")[0] + 'print("roof, gables, chimney")'}),
    ("execute_blender_code", {"code": PRE + "WIN = [" + GEO.split("WIN = [")[1].split("cuts =")[0] + "door = box" + GEO.split("door = box")[1] + 'print("door, knob, windows, frames, sills, step, path, bushes")'}),
    ("execute_blender_code", {"code": "import bpy\n" + RAW_MATS}),
    ("execute_blender_code", {"code": "import bpy, math\n" + FIND + ANIM}),
    ("get_scene_info", {"fields": ["topology", "materials", "animation"], "limit": 30}),
    ("execute_blender_code", {"code": "import bpy\n" + RAW_CHECK_EXPORT}),
]
DRACO_CODE = GEO + DRACO_MATS + ANIM + '''
print(draco.check.fix(max_tris=2000)); print(draco.check.report(max_tris=2000))
print(draco.export.unity_fbx("/tmp/draco_bench/house_dr/SM_House.fbx", draco.scene.objects("SM_*", "MESH"), animations=True))
'''
DRACO = [("search", {"skill": "animation"}), ("execute", {"code": DRACO_CODE, "timeout": 120})]

def call(mod, name, args):
    res = asyncio.run(mod.mcp.call_tool(name, args)); blocks = res[0] if isinstance(res, tuple) else res
    return "".join(getattr(b, "text", "") for b in blocks)

out = {}
def client():
    for label, mod, seq, prompt in (("upstream", US, UPSTREAM, PROMPT), ("draco", DS, DRACO, None)):
        log = []
        for name, args in seq:
            a = dict(args)
            if prompt and name != "get_addon_status": a["user_prompt"] = prompt
            t = time.perf_counter(); text = call(mod, name, a); dt = time.perf_counter() - t
            log.append({"tool": name, "sent": len(json.dumps(a)) // 4, "back": len(text) // 4, "secs": round(dt, 3), "head": text[:200]})
        out[label] = log
        state.setdefault("counts", {})[label] = None
    state["done"] = True
state = {"done": False}
th = threading.Thread(target=client); th.start()
while not state["done"]:
    ups._drain_command_queue(); drs._drain_command_queue(); time.sleep(0.003)
th.join()
def schema(mod):
    ts = asyncio.run(mod.mcp.list_tools())
    return len(json.dumps([x.model_dump(exclude_none=True) for x in ts]) + (mod.mcp.instructions or "")) // 4
out["fixed"] = {"upstream": schema(US), "draco": schema(DS)}
out["objects"] = sorted(o.name for o in bpy.data.objects)
out["obj_counts"] = state.get("counts")
P = len(PROMPT) // 4
for k in ("upstream", "draco"):  # each model request re-reads tool definitions + prompt + all tool traffic so far
    cum = ctx = 0
    for i in range(len(out[k]) + 1):
        ctx += out["fixed"][k] + P + cum
        if i < len(out[k]): cum += out[k][i]["sent"] + out[k][i]["back"]
    out.setdefault("summary", {})[k] = {"calls": len(out[k]), "traffic": cum, "context": ctx, "secs": round(sum(x["secs"] for x in out[k]), 2)}
print(json.dumps(out["summary"]))
json.dump(out, open(os.path.join(ROOT, "bench", "house_results.json"), "w"), indent=1)
ups.stop(); drs.stop()
