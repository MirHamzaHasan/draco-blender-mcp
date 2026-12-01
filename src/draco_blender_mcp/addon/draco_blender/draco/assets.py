"""Asset libraries (Poly Haven, Sketchfab, Poly Pizza) via the addon's built-in handlers.

Results are trimmed to a few fields so searches stay cheap. Libraries must be
enabled in the Draco MCP sidebar; Sketchfab and Poly Pizza need a free API key.
"""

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
