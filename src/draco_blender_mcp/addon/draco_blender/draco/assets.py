"""Free assets: Poly Haven, Sketchfab and Poly Pizza (addon handlers), ambientCG, and packs you downloaded yourself.

Results are trimmed to a few fields so searches stay cheap. Poly Haven, Sketchfab and Poly Pizza follow the
Draco MCP sidebar toggles, and Sketchfab and Poly Pizza need a free API key; ambientCG needs neither.
"""

import bpy
from mathutils import Vector

from . import _runtime


def _require(name):
    """Respect the sidebar toggles: return a short message if a library is off."""
    status = getattr(_runtime.server(), f"get_{name}_status")()
    if not status.get("enabled"):
        return {"error": f"{name} is off. Enable it in the Draco MCP sidebar (N panel) > Asset libraries."}
    return None


def _trim(items, keys, limit):
    out = []
    for it in (items or [])[:limit]:
        out.append({k: it.get(k) for k in keys if k in it})
    return out


def polyhaven_search(query=None, asset_type="models", limit=8):
    """Search Poly Haven (free, CC0). asset_type: 'models', 'textures' or 'hdris'."""
    off = _require("polyhaven")
    if off:
        return off
    r = _runtime.server().search_polyhaven_assets(asset_type=asset_type, query=query, limit=limit)
    if isinstance(r, dict) and "assets" in r:
        return _trim(r["assets"], ("id", "name", "category", "dimensions_mm", "max_resolution"), limit)
    return r


def polyhaven(asset_id, asset_type="models", resolution="1k"):
    """Download and import a Poly Haven asset (model/texture/hdri) at resolution '1k'/'2k'/'4k'."""
    off = _require("polyhaven")
    if off:
        return off
    return _runtime.server().download_polyhaven_asset(asset_id, asset_type, resolution=resolution)


def polyhaven_texture(object_name, texture_id):
    """Apply a downloaded Poly Haven texture set to an object."""
    off = _require("polyhaven")
    if off:
        return off
    return _runtime.server().set_texture(object_name, texture_id)


def sketchfab_search(query, limit=8, downloadable=True):
    """Search Sketchfab models (needs Sketchfab API key in the sidebar)."""
    off = _require("sketchfab")
    if off:
        return off
    r = _runtime.server().search_sketchfab_models(query, count=limit, downloadable=downloadable)
    if isinstance(r, dict) and "results" in r:
        return _trim(r["results"], ("uid", "name", "faceCount", "vertexCount", "license"), limit)
    return r


def sketchfab(uid, target_size=1.0):
    """Download and import a Sketchfab model, scaled so its largest side = target_size meters."""
    off = _require("sketchfab")
    if off:
        return off
    return _runtime.server().download_sketchfab_model(uid, normalize_size=True, target_size=target_size)


def polypizza_search(query, limit=8):
    """Search Poly Pizza low-poly models (great for mobile; needs API key in the sidebar)."""
    off = _require("polypizza")
    if off:
        return off
    r = _runtime.server().search_polypizza_models(query=query, limit=limit)
    if isinstance(r, dict) and "results" in r:
        return _trim(r["results"], ("ID", "Title", "Licence", "Tri Count", "Animated"), limit)
    return r


def polypizza(model_id, target_size=1.0):
    """Download and import a Poly Pizza model scaled to target_size meters."""
    off = _require("polypizza")
    if off:
        return off
    return _runtime.server().download_polypizza_model(model_id, normalize_size=True, target_size=target_size)


# ---- ambientCG (CC0 materials, no key) --------------------------------------------------------------------------

_ACG_API = "https://ambientcg.com/api/v2/full_json"
_HEADERS = {"User-Agent": "draco-blender-mcp"}


def _store(*parts):
    """A folder under ~/.draco-blender-mcp/assets that outlives the session, so saved .blend files keep their textures."""
    import os

    path = os.path.join(os.path.expanduser("~/.draco-blender-mcp/assets"), *parts)
    os.makedirs(path, exist_ok=True)
    return path


def _get(url, params=None, timeout=30):
    import requests

    r = requests.get(url, params=params, headers=_HEADERS, timeout=timeout)
    r.raise_for_status()
    return r


def ambientcg_search(query, kind="Material", limit=8):
    """Search ambientCG (free, CC0, no key): photo-scanned PBR materials. kind: 'Material', 'Decal', 'HDRI' or '3DModel'."""
    r = _get(_ACG_API, {"q": query, "type": kind, "limit": limit, "include": "downloadData"}).json()
    out = []
    for a in (r.get("foundAssets") or [])[:limit]:
        zips = a.get("downloadFolders", {}).get("default", {}).get("downloadFiletypeCategories", {}).get("zip", {})
        sizes = sorted({d["attribute"].split("-")[0] for d in zips.get("downloads", [])}, key=lambda s: int(s[:-1]))
        out.append({"id": a["assetId"], "name": a.get("displayName"), "category": a.get("displayCategory"),
                    "sizes": sizes})
    return out


def ambientcg(asset_id, resolution="1K", obj=None):
    """Download an ambientCG material (CC0) at '1K'/'2K'/'4K' and build it as a PBR material; obj= assigns it.
    Files stay in ~/.draco-blender-mcp/assets/ambientcg, so a saved .blend keeps them."""
    import io
    import os
    import re
    import zipfile

    from . import mat

    if not re.fullmatch(r"[A-Za-z0-9_]+", asset_id or ""):
        raise ValueError(f"not an ambientCG asset id: {asset_id!r} (ids look like Wood099)")
    res = str(resolution).upper().removesuffix("-JPG")
    folder = _store("ambientcg", f"{asset_id}_{res}")
    if not any(f.lower().endswith((".jpg", ".png")) for f in os.listdir(folder)):
        data = _get("https://ambientcg.com/get", {"file": f"{asset_id}_{res}-JPG.zip"}, timeout=120).content
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():  # the maps only: no .blend/.usdc, never a path out of the folder
                base = os.path.basename(n)
                if base == n and "_" in base and base.lower().endswith((".jpg", ".png")):
                    with open(os.path.join(folder, base), "wb") as f:
                        f.write(z.read(n))
    if not os.listdir(folder):
        raise RuntimeError(f"ambientCG sent no maps for {asset_id} at {res}")
    return mat.from_folder(folder, name=asset_id, obj=obj) + " (ambientCG, CC0)"


# ---- packs you downloaded yourself (Kenney, Quaternius, KayKit, Megascans ...) -----------------------------------

_MODEL_EXT = (".glb", ".gltf", ".fbx", ".obj", ".blend")


def _folders_file():
    import os

    return os.path.join(os.path.expanduser("~/.draco-blender-mcp"), "asset_folders.json")


def folders():
    """Folders of downloaded asset packs that local_search looks in (add_folder adds one; DRACO_ASSET_DIRS too)."""
    import json
    import os

    saved = []
    if os.path.isfile(_folders_file()):
        with open(_folders_file(), encoding="utf-8") as f:
            saved = json.load(f)
    env = [p for p in os.environ.get("DRACO_ASSET_DIRS", "").split(os.pathsep) if p]
    return [p for p in dict.fromkeys(saved + env) if os.path.isdir(p)]


def add_folder(path):
    """Remember a folder of downloaded packs (a Kenney/Quaternius/KayKit zip unpacked, a Megascans export) for local_search."""
    import json
    import os

    path = os.path.normpath(os.path.abspath(os.path.expanduser(path)))
    if not os.path.isdir(path):
        raise FileNotFoundError(f"no folder {path}")
    saved = [p for p in folders() if p != path] + [path]
    os.makedirs(os.path.dirname(_folders_file()), exist_ok=True)
    with open(_folders_file(), "w", encoding="utf-8") as f:
        json.dump(saved, f, indent=1)
    n = sum(1 for _, _, fs in os.walk(path) for x in fs if x.lower().endswith(_MODEL_EXT))
    return f"{path}: {n} model files; local_search finds them now"


def local_search(query="", limit=12):
    """Search the model files in your pack folders by name (words in the file and folder names); empty query lists packs."""
    import os
    import re

    words = [w for w in re.split(r"[^a-z0-9]+", query.lower()) if w]
    roots = folders()
    if not roots:
        return "no pack folders yet: download a free pack (draco.assets.sources()), unzip it, then draco.assets.add_folder(path)"
    hits, packs = [], {}
    for root in roots:
        for d, _, files in os.walk(root):
            for f in files:
                if not f.lower().endswith(_MODEL_EXT):
                    continue
                path = os.path.join(d, f)
                rel = os.path.relpath(path, root)
                pack = rel.split(os.sep)[0] if os.sep in rel else os.path.basename(root)
                packs[pack] = packs.get(pack, 0) + 1
                hay = re.sub(r"[^a-z0-9]+", " ", rel.lower())
                if not words or not all(w in hay for w in words):
                    continue
                stem = re.sub(r"[^a-z0-9]+", " ", os.path.splitext(f.lower())[0])
                score = sum(2 if re.search(rf"\b{re.escape(w)}", stem) else 1 for w in words)
                hits.append((-score, len(rel), {"name": os.path.splitext(f)[0], "pack": pack, "path": path}))
    if not words:
        return [{"pack": p, "models": n} for p, n in sorted(packs.items())]
    # a pack ships one model as .fbx, .obj and .glb: keep the best format of each
    best = {}
    for s, n, h in sorted(hits, key=lambda x: (x[0], x[1])):
        key = (h["pack"], h["name"].lower())
        ext = os.path.splitext(h["path"])[1].lower()
        rank = (".glb", ".gltf", ".fbx", ".blend", ".obj").index(ext)
        if key not in best or rank < best[key][0]:
            best[key] = (rank, s, h)
    return [h for _, _, h in sorted(best.values(), key=lambda x: (x[1], x[0]))][:limit]


def local(path, target_size=None, collection="Assets"):
    """Import a model from your packs (a path from local_search) into `collection`; target_size scales its largest side (m)."""
    import os

    from . import scene
    from .gen import _import

    if not os.path.isfile(path):
        hits = local_search(path, limit=1)
        if not isinstance(hits, list) or not hits or "path" not in hits[0]:
            raise FileNotFoundError(f"no file or pack model matches {path!r}")
        path = hits[0]["path"]
    if path.lower().endswith(".blend"):
        before = set(bpy.data.objects)
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        new = [o for o in dst.objects if o is not None and o not in before]
        for o in new:
            bpy.context.scene.collection.objects.link(o)
    else:
        new = _import(path)
    roots = [o for o in new if o.parent is None or o.parent not in new]
    for o in roots:
        scene.move_to(o, collection)
    if target_size and new:
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
        if pts:
            big = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)) or 1.0
            for o in roots:
                o.scale = o.scale * (target_size / big)
    tris = sum(scene.tris(o) for o in new if o.type == "MESH")
    return f"{os.path.basename(path)}: {len(new)} object(s), {tris} tris in '{collection}'"


# ---- where to get free assets -------------------------------------------------------------------------------------

SOURCES = [
    # name, licence, what, how Draco gets it, url
    ("Poly Haven", "CC0", "models, textures and HDRIs, high quality", "polyhaven_search / polyhaven", "https://polyhaven.com"),
    ("ambientCG", "CC0", "2,000+ scanned PBR materials, decals, HDRIs", "ambientcg_search / ambientcg", "https://ambientcg.com"),
    ("Poly Pizza", "CC0 or CC-BY (per model)", "low-poly models, includes many Quaternius and Kenney uploads",
     "polypizza_search / polypizza (free key)", "https://poly.pizza"),
    ("Sketchfab", "per model (CC-BY, CC0, ...)", "huge library; check each licence", "sketchfab_search / sketchfab (free key)",
     "https://sketchfab.com"),
    ("Kenney", "CC0", "game-ready low-poly packs (city, space, nature, UI)", "download a pack, unzip, add_folder",
     "https://kenney.nl/assets"),
    ("Quaternius", "CC0", "stylised low-poly packs and the Universal Animation Library (130+ clips)",
     "download, unzip, add_folder; clips: draco.rig.apply_action", "https://quaternius.com"),
    ("KayKit", "CC0", "cute low-poly packs (dungeon, city, characters) for mobile", "download, unzip, add_folder",
     "https://kaylousberg.itch.io"),
    ("Megascans on Fab", "free Fab licence (read it)", "23,000 photo scans; heavy: run draco.gen.to_asset after",
     "export from Fab, add_folder", "https://www.fab.com"),
    ("Smithsonian Open Access", "CC0", "scanned museum objects", "download, add_folder", "https://3d.si.edu"),
]


def sources():
    """Free asset sources: what each has, its licence and how Draco gets it (API, or download a pack once + add_folder)."""
    return [{"name": n, "licence": lic, "has": what, "how": how, "url": url} for n, lic, what, how, url in SOURCES]
