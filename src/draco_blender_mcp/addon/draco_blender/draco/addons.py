"""Free Blender addons: which ones are on, which would help a task, and installing one once the user says yes.

suggest("uv unwrap") names the free addons for a job, whether each is on, and what Draco already does instead.
Installing runs someone else's code inside Blender, so install() only asks until it gets yes=True, which the AI
passes after the user agreed in chat; it installs only from extensions.blender.org (Blender's reviewed site),
checks the download's hash, and never runs in safety mode. Addons that live elsewhere get a link to install by hand.
Draco never needs any of these: every helper works without them.
"""

import hashlib
import os
import re
import sys
import tempfile

import bpy

from . import _runtime

_API = "https://extensions.blender.org/api/v1/extensions/"
_SITE = "https://extensions.blender.org/add-ons/"

# id: (name, what it does, task words, what Draco already does, where it comes from)
# where: "core" ships with Blender (enable only), "ext" is on extensions.blender.org, a URL means install by hand.
CATALOG = {
    "node_wrangler": ("Node Wrangler", "shortcuts for shader nodes: preview a node, load a texture set in one go",
                      "material shader nodes texture pbr", "", "core"),
    "rigify": ("Rigify", "full animator rigs (IK/FK, face) generated from a metarig",
               "rig rigging character humanoid animation ik", "rig.humanoid makes a game rig with Mixamo names", "core"),
    "looptools": ("LoopTools", "relax, circle, space and bridge edge loops by hand",
                  "model modeling mesh loops circle relax retopology", "", "ext"),
    "univ": ("UniV", "fast UV tools: stack, straighten, pack, quadrify", "uv uvs unwrap pack texel",
             "mesh.unwrap, mesh.texel_density", "ext"),
    "mio3_uv": ("Mio3 UV", "UV align, straighten and mirror tools", "uv uvs unwrap align", "mesh.unwrap", "ext"),
    "texel_density_checker": ("Texel Density Checker", "see and set texel density per object",
                              "texel density uv texture resolution", "mesh.texel_density", "ext"),
    "ucupaint": ("Ucupaint", "Photoshop-style texture layers and masks, bakes to images", "texture paint painting layers",
                 "mat.paint fills palette colors; mat.project projects a picture", "ext"),
    "gamiflow": ("GamiFlow", "low/high-poly bake set-up for game props", "bake baking normal map high poly low poly game",
                 "mat.bake_detail bakes high to low", "ext"),
    "yl_vertexcolforge": ("Vertex Color Forge", "paint and edit vertex colors (masks for shaders, cheap color)",
                          "vertex color colour mask", "mat.vertex_ao bakes AO to vertex colors", "ext"),
    "easyweight": ("EasyWeight", "weight painting made easier: cleanup, mirror, smooth", "weight weights skin skinning paint",
                   "rig.humanoid and rig.auto skin for you", "ext"),
    "unity_rig": ("Unity Rig", "rigs set up for Unity's Humanoid", "unity humanoid rig",
                  "rig.humanoid + export.to_unity already map Humanoid", "ext"),
    "mpfb": ("MPFB (MakeHuman)", "realistic human bodies from sliders", "human people character realistic body",
             "make.character (stylised)", "ext"),
    "wiggle_2": ("Wiggle 2", "jiggle bones for hair, tails, antennae", "jiggle hair tail secondary physics bones",
                 "rig.spring bakes spring motion", "ext"),
    "animall": ("AnimAll", "keyframe vertices, UVs and vertex colors", "animate keyframe vertex shape", "shape.key", "ext"),
    "sapling_tree_gen": ("Sapling Tree Gen", "realistic tree shapes", "tree trees foliage plant forest", "make.tree", "ext"),
    "tree_wind_paint": ("Tree Wind Paint", "paint wind-sway masks into vertex colors for game shaders",
                        "wind sway tree foliage grass", "", "ext"),
    "noise_nodes": ("Noise Nodes", "extra noise textures for procedural materials", "noise procedural material shader",
                    "mat.preset", "ext"),
    "blender_magicavoxel": ("MagicaVoxel VOX format", "import .vox voxel models", "voxel vox magicavoxel", "", "ext"),
    "PolyQuilt_Fork": ("PolyQuilt", "draw new topology over a scan or sculpt", "retopo retopology topology quads scan",
                       "mesh.remesh / scan_cleanup (automatic)", "ext"),
    "EdgeFlow": ("EdgeFlow", "smooth edge loops along the surface", "retopo edge loops flow model", "", "ext"),
    "Blockout": ("Blockout", "grey-box level blockout tools", "level blockout greybox graybox layout",
                 "make.kit, scene.grid", "ext"),
    "bool_tool": ("Bool Tool", "quick boolean cuts", "boolean cut hard surface", "mesh.cut, mesh.hard_surface", "ext"),
    "extra_mesh_objects": ("Extra Mesh Objects", "gears, gems, pipes, more primitives", "primitive gear model shapes",
                           "", "ext"),
    "sun_position": ("Sun Position", "real sun angle for a place and time", "sun sky lighting light daylight", "", "ext"),
    "camera_shakify": ("Camera Shakify", "realistic handheld camera shake", "camera shake trailer video handheld",
                       "camera.sequence", "ext"),
    "screencast_keys": ("Screencast Keys", "show pressed keys on screen for tutorials", "tutorial record keys screencast",
                        "", "ext"),
    "simple_renaming_panel": ("Simple Renaming", "rename many objects at once", "rename naming names prefix",
                              "", "ext"),
    "auto_reload": ("Auto Reload", "reload textures when an outside app saves them", "reload texture photoshop substance",
                    "", "ext"),
    "gaffer": ("Gaffer", "manage every light from one panel", "lighting light lights", "",
               "https://github.com/gregzaal/Gaffer"),
    "blendergis": ("BlenderGIS", "real terrain and buildings from maps", "map gis terrain real world city",
                   "make.osm, make.terrain", "https://github.com/domlysz/BlenderGIS"),
    "expy_kit": ("Expy Kit", "convert and retarget Mixamo, Rigify and Unreal rigs", "retarget mixamo rig convert",
                 "rig.apply_action retargets", "https://github.com/pKrime/Expy-Kit"),
    "rokoko": ("Rokoko Studio Live", "free mocap retargeting", "mocap retarget motion capture",
               "rig.mocap (video), rig.apply_action", "https://github.com/Rokoko/rokoko-studio-live-blender"),
    "blenderkit": ("BlenderKit", "big model and material library (free tier)", "assets library models materials",
                   "draco.assets (Poly Haven, ambientCG, Poly Pizza ...)", "https://www.blenderkit.com/get-blenderkit/"),
}

# shown by suggest() with no task: the biggest help for game assets
_STARTERS = ("node_wrangler", "looptools", "univ", "ucupaint", "easyweight", "gamiflow")


def _enabled():
    return {a.module for a in bpy.context.preferences.addons}


def _module(addon_id):
    """The module an addon id is enabled as: core addons by name, extensions as bl_ext.<repo>.<id>."""
    for m in _enabled():
        if m == addon_id or m.endswith("." + addon_id):
            return m
    import addon_utils

    for mod in addon_utils.modules(refresh=False):
        if mod.__name__ == addon_id or mod.__name__.endswith("." + addon_id):
            return mod.__name__
    return None


def _status(addon_id):
    m = _module(addon_id)
    if m is None:
        return "not installed"
    return "on" if m in _enabled() else "installed, off"


def installed():
    """Addons and extensions that are on, and the ones installed but off (short ids)."""
    import addon_utils

    on = _enabled()
    short = lambda m: m.rsplit(".", 1)[-1]
    off = [short(mod.__name__) for mod in addon_utils.modules(refresh=False) if mod.__name__ not in on]
    return {"on": sorted(short(m) for m in on), "installed_off": sorted(set(off))}


def has(name):
    """True when an addon (id like 'looptools', or its name) is on."""
    addon_id = _resolve(name) or name
    return _status(addon_id) == "on"


def _resolve(name):
    key = re.sub(r"[^a-z0-9]", "", str(name).lower())
    for addon_id, entry in CATALOG.items():
        if key in (re.sub(r"[^a-z0-9]", "", addon_id.lower()), re.sub(r"[^a-z0-9]", "", entry[0].lower())):
            return addon_id
    return None


def _how(addon_id, where, status):
    if status == "on":
        return "ready"
    if where == "core" or status == "installed, off":
        return f"draco.addons.enable('{addon_id}') (already on this PC, nothing to download)"
    if where == "ext":
        return f"ask the user; if yes: draco.addons.install('{addon_id}', yes=True)"
    return f"by hand from {where} (not on extensions.blender.org, Draco won't install it)"


def _stem(w):
    for suffix in ("ging", "ing", "s"):  # rigging, texturing, trees: match rig, texture, tree
        if w.endswith(suffix) and len(w) > len(suffix) + 2:
            return w[: -len(suffix)]
    return w


def suggest(task="", limit=6):
    """Free addons that would help a task ('uv', 'texture paint', 'rig a creature', 'trees'...): status, what Draco
    already does, and how to get each. Ask the user before installing any; Draco works without all of them."""
    words = {_stem(w) for w in re.findall(r"[a-z0-9]+", task.lower())}
    scored = []
    for addon_id, (name, what, tasks, draco, where) in CATALOG.items():
        hay = {_stem(w) for w in tasks.split() + re.findall(r"[a-z0-9]+", name.lower())}
        score = len(words & hay) + sum(0.5 for w in words for t in hay if w != t and len(w) > 3 and (w in t or t in w))
        if (score if words else addon_id in _STARTERS):
            scored.append((-score, list(CATALOG).index(addon_id), addon_id))
    out = []
    for _, _, addon_id in sorted(scored)[:limit]:
        name, what, _, draco, where = CATALOG[addon_id]
        status = _status(addon_id)
        item = {"addon": name, "id": addon_id, "does": what, "status": status, "get": _how(addon_id, where, status)}
        if draco:
            item["draco_already"] = draco
        out.append(item)
    if not out:
        return f"no addon in Draco's list for {task!r}; draco.addons.find('{task}') searches extensions.blender.org"
    return out


def _platform():
    m = __import__("platform").machine().lower()
    arch = "arm64" if m in ("arm64", "aarch64") else "x64"
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux") + "-" + arch


def _index():
    """The extensions.blender.org list for this Blender and OS: ({id: entry}, blocklist)."""
    import requests

    v = ".".join(str(x) for x in bpy.app.version)
    r = requests.get(_API, params={"blender_version": v, "platform": _platform()},
                     headers={"User-Agent": "draco-blender-mcp"}, timeout=30)
    r.raise_for_status()
    d = r.json()
    return {e["id"]: e for e in d.get("data", []) if e.get("type") == "add-on"}, set(d.get("blocklist") or [])


def _download(url):
    import requests

    r = requests.get(url, headers={"User-Agent": "draco-blender-mcp"}, timeout=120)
    r.raise_for_status()
    return r.content


def find(query, limit=8):
    """Search extensions.blender.org for add-ons that work on this Blender (any, not only Draco's list)."""
    words = re.findall(r"[a-z0-9]+", query.lower())
    index, blocked = _index()
    hits = []
    for e in index.values():
        hay = " ".join([e["id"], e.get("name", ""), e.get("tagline", ""), " ".join(e.get("tags", []))]).lower()
        if e["id"] not in blocked and words and all(w in hay for w in words):
            hits.append(e)
    hits.sort(key=lambda e: (e["id"] not in CATALOG, e.get("name", "").lower()))
    return [{"id": e["id"], "addon": e["name"], "does": e.get("tagline", ""), "status": _status(e["id"]),
             "licence": ", ".join(x.removeprefix("SPDX:") for x in e.get("license", []))} for e in hits[:limit]]


def enable(name):
    """Turn on an addon that is already on this PC (Node Wrangler, Rigify, or one installed earlier). No download."""
    addon_id = _resolve(name) or name
    m = _module(addon_id)
    if m is None:
        where = CATALOG.get(addon_id, ("", "", "", "", "ext"))[4]
        return f"{addon_id} isn't installed: {_how(addon_id, where, 'not installed')}"
    if m not in _enabled():
        bpy.ops.preferences.addon_enable(module=m)
        _save_prefs()
    return f"{CATALOG.get(addon_id, (addon_id,))[0]} is on"


def _save_prefs():
    if bpy.context.preferences.use_preferences_save:  # the user keeps preferences: keep this one too
        bpy.ops.wm.save_userpref()


def install(name, yes=False):
    """Install a free addon from extensions.blender.org and turn it on, only with yes=True after the user agreed in chat
    (it runs its own code in Blender). Without yes it says what would be installed and asks."""
    addon_id = _resolve(name) or name
    entry = CATALOG.get(addon_id)
    if entry and entry[4] == "core":
        return enable(addon_id)
    if entry and entry[4] not in ("core", "ext"):
        return f"{entry[0]} isn't on extensions.blender.org: install it by hand from {entry[4]}"
    if _status(addon_id) != "not installed":
        return enable(addon_id)
    index, blocked = _index()
    e = index.get(addon_id)
    if e is None or addon_id in blocked:
        return (f"{addon_id} isn't on extensions.blender.org for Blender {bpy.app.version_string} on {_platform()}"
                + (" (it is blocklisted)" if addon_id in blocked else "") + "; draco.addons.find('words') searches it")
    lic = ", ".join(x.removeprefix("SPDX:") for x in e.get("license", []))
    what = f"{e['name']} {e['version']} ({e.get('tagline', '')}; {lic}; {e.get('archive_size', 0) // 1024} KB)"
    if not yes:
        return (f"Not installed yet. Ask the user: install {what} from extensions.blender.org? It runs its own code "
                f"inside Blender. Only if they say yes: draco.addons.install('{addon_id}', yes=True)")
    if _runtime.SAFE is not None:
        return "safety mode is on: installing addons is off. The user can install it in Edit > Preferences > Get Extensions"
    data = _download(e["archive_url"])
    algo, _, want = e.get("archive_hash", "").partition(":")
    if algo != "sha256" or hashlib.sha256(data).hexdigest() != want:
        raise RuntimeError(f"{addon_id}: the download doesn't match extensions.blender.org's checksum; nothing installed")
    path = os.path.join(tempfile.mkdtemp(prefix="draco_addon_"), os.path.basename(e["archive_url"]))
    with open(path, "wb") as f:
        f.write(data)
    repos = [r.module for r in bpy.context.preferences.extensions.repos]
    repo = "blender_org" if "blender_org" in repos else "user_default"
    with _runtime.quiet():
        bpy.ops.extensions.package_install_files(filepath=path, repo=repo, enable_on_install=True, url=e["archive_url"])
    if _status(addon_id) != "on":
        return f"{e['name']}: installed but didn't turn on; check Edit > Preferences > Add-ons"
    _save_prefs()
    return f"{what} installed from extensions.blender.org and on" + (f". {entry[1]}" if entry else "")
