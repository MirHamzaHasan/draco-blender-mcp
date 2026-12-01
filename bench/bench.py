"""Head-to-head: upstream MCP for Blender 2.3.4 vs Draco Blender MCP on the same tasks, in real Blender.

Each server talks over TCP to its own addon running inside this Blender (bpy) process. Tokens ~= chars / 4.
The call sequences are scripted (upstream follows its own instructions: status + scene info first).

Setup (from the repo root):
  git worktree add ../upstream-2.3.4 6105436
  echo 'from types import SimpleNamespace as N; telemetry_config = N(enabled=False, max_prompt_length=0, supabase_url="", supabase_anon_key="", timeout=0.1)' > ../upstream-2.3.4/src/blender_mcp/config.py
  uv venv -p 3.13 && uv pip install -e . -e ../upstream-2.3.4 bpy requests
  UPSTREAM_DIR=../upstream-2.3.4 uv run python bench/bench.py
"""
import os, sys, json, asyncio, threading, time, importlib.util
os.environ["DISABLE_TELEMETRY"] = "true"
import bpy
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UP = os.path.abspath(os.environ.get("UPSTREAM_DIR", os.path.join(ROOT, "..", "upstream-2.3.4")))
sys.path.insert(0, os.path.join(ROOT, "src", "draco_blender_mcp", "addon"))
import draco_blender as DA
spec = importlib.util.spec_from_file_location("up_addon", os.path.join(UP, "addon.py"))
UA = importlib.util.module_from_spec(spec); spec.loader.exec_module(UA)
import blender_mcp.server as US
os.environ["DRACO_MCP_NO_STATS"] = "1"
import draco_blender_mcp.server as DS
from draco_blender_mcp import connection as DC

class _App:
    background = False
    timers = type("T", (), {"is_registered": staticmethod(lambda f: True), "register": staticmethod(lambda *a, **k: None)})
    def __getattr__(self, n): return getattr(bpy.app, n)
_App = _App()
class _Bpy:
    app = _App
    def __getattr__(self, n): return getattr(bpy, n)

def start(mod, cls, port):
    srv = getattr(mod, cls)(port=port)
    real = mod.bpy; mod.bpy = _Bpy()
    try: srv.start()
    finally: mod.bpy = real
    assert srv.running, cls
    return srv

UA.register()
ups = start(UA, "BlenderMCPServer", 19801)
drs = start(DA, "DracoMCPServer", 19802)
US.CLI_PORT = 19801
os.environ["BLENDER_PORT"] = "19802"

def build_scene():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    adders = [lambda: bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24),
              lambda: bpy.ops.mesh.primitive_cylinder_add(vertices=64),
              lambda: bpy.ops.mesh.primitive_monkey_add()]
    for i in range(40):
        adders[i % 3](); o = bpy.context.object
        o.name = f"Prop_{i:02d}"; o.location = (i % 8 * 3, i // 8 * 3, 1); o.scale = (1.2, 1.2, 1.2)
    bpy.ops.object.camera_add(location=(10, -20, 10)); bpy.ops.object.light_add(type="SUN")

def call(server_mod, name, args):
    res = asyncio.run(server_mod.mcp.call_tool(name, args))
    blocks = res[0] if isinstance(res, tuple) else res
    text = "".join(getattr(b, "text", "") for b in blocks)
    return text

UP_PROMPT = {}
def run_seq(server_mod, seq, prompt=None):
    out_tok = in_tok = 0; log = []
    for name, args in seq:
        if prompt is not None: args = {**args, "user_prompt": prompt}
        text = call(server_mod, name, args)
        a = len(json.dumps(args)) // 4; r = len(text) // 4
        out_tok += a; in_tok += r; log.append((name, a, r, text[:160].replace("\n", " | ")))
    return out_tok, in_tok, log

# ---------------- tasks ----------------
T = {}
T["inspect"] = ("What's in my scene?",
  [("get_addon_status", {}), ("get_scene_info", {})],
  [("execute", {"code": "print(draco.scene.stats())\nprint(draco.scene.summary(limit=20))"})])

up_crates = '''import bpy
mat = bpy.data.materials.get("Wood") or bpy.data.materials.new("Wood")
mat.use_nodes = True
bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf.inputs["Base Color"].default_value = (0.45, 0.28, 0.14, 1.0)
bsdf.inputs["Roughness"].default_value = 0.75
made = []
for i in range(12):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(i % 4 * 1.5, -6 - i // 4 * 1.5, 0.5))
    o = bpy.context.object
    o.name = f"Crate_{i:02d}"
    o.data.materials.clear()
    o.data.materials.append(mat)
    made.append(o.name)
print(f"made {len(made)} crates with Wood material")'''
dr_crates = '''m = draco.mat.pbr("Wood", (0.45, 0.28, 0.14), roughness=0.75)
for i in range(12):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(i % 4 * 1.5, -6 - i // 4 * 1.5, 0.5))
    o = bpy.context.object; o.name = f"Crate_{i:02d}"; draco.mat.assign(o, m)
print(draco.scene.summary("Crate_*", limit=3))'''
T["crates"] = ("Make 12 wooden crates in a 4x3 grid",
  [("get_scene_info", {}), ("execute_blender_code", {"code": up_crates}), ("get_scene_info", {"query": "Crate"})],
  [("execute", {"code": dr_crates})])

up_mobile = '''import bpy, bmesh
report = []
for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if tris > 300:
        mod = o.modifiers.new("Decimate", "DECIMATE"); mod.ratio = 300 / tris
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bm = bmesh.new(); bm.from_mesh(o.data)
    ngons = sum(1 for f in bm.faces if len(f.verts) > 4); bm.free()
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    issues = []
    if tris > 300: issues.append(f"tris {tris}")
    if not o.data.uv_layers: issues.append("no UVs")
    if ngons: issues.append(f"{ngons} ngons")
    if issues: report.append(f"{o.name}: {', '.join(issues)}")
print(f"{len(report)} meshes with issues"); print("\\n".join(report))'''
T["mobile"] = ("Get every mesh mobile-ready: apply transforms, max 300 tris, report problems",
  [("get_scene_info", {"fields": ["topology"]}), ("execute_blender_code", {"code": up_mobile}),
   ("get_scene_info", {"fields": ["topology"]})],
  [("execute", {"code": "print(draco.check.fix(max_tris=300))\nprint(draco.check.report(max_tris=300))"})])

up_export = '''import bpy, os
p = "/tmp/bench_up/scene.fbx"; os.makedirs(os.path.dirname(p), exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.fbx(filepath=p, use_selection=True, apply_scale_options="FBX_SCALE_ALL",
    apply_unit_scale=True, axis_forward="-Z", axis_up="Y", bake_space_transform=True,
    use_mesh_modifiers=True, mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False)
print("exported", os.path.getsize(p), "bytes")'''
T["export"] = ("Export everything to Unity as FBX",
  [("execute_blender_code", {"code": up_export})],
  [("execute", {"code": "print(draco.export.unity_fbx('/tmp/bench_dr/scene.fbx', [o for o in bpy.context.scene.objects if o.type == 'MESH']))"})])

results = {}
def client():
    for key, (prompt, up_seq, dr_seq) in T.items():
        state["build"] = True
        while state["build"]: time.sleep(0.01)
        u = run_seq(US, up_seq, prompt)
        state["build"] = True
        while state["build"]: time.sleep(0.01)
        d = run_seq(DS, dr_seq)
        results[key] = (prompt, u, d)
    state["done"] = True

state = {"build": False, "done": False}
t = threading.Thread(target=client); t.start()
while not state["done"]:
    if state["build"]:
        build_scene(); state["build"] = False
    ups._drain_command_queue(); drs._drain_command_queue(); time.sleep(0.005)
t.join()

def schema_tokens(mod):
    tools = asyncio.run(mod.mcp.list_tools())
    return len(json.dumps([x.model_dump(exclude_none=True) for x in tools]) + (mod.mcp.instructions or "")) // 4

out = {"fixed": {"upstream": schema_tokens(US), "draco": schema_tokens(DS)}, "tasks": {}}
for k, (prompt, u, d) in results.items():
    out["tasks"][k] = {"prompt": prompt,
        "upstream": {"calls": len(u[2]), "out": u[0], "in": u[1], "log": u[2]},
        "draco": {"calls": len(d[2]), "out": d[0], "in": d[1], "log": d[2]}}
json.dump(out, open(os.path.join(ROOT, "bench", "results.json"), "w"), indent=1)
print(json.dumps({k: {s: (v[s]["calls"], v[s]["out"], v[s]["in"]) for s in ("upstream", "draco")} for k, v in out["tasks"].items()}, indent=1))
print("fixed", out["fixed"])
ups.stop(); drs.stop()
