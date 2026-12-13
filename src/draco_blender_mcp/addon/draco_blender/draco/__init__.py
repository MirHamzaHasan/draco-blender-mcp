"""DracoArts helpers for Code Mode scripts.

Scripts get this module as `draco`. Every public function has a one-line
docstring summary: the MCP server's `search` tool indexes those, so keep the
first line short and specific.
"""

from . import _runtime, scene, mesh, mat, export, check, snap, assets, scripts, make, rig, ref, shape, jobs, render, gen, face, clip, camera, physics, nodes, addons
from .scene import checkpoint, rollback  # draco.checkpoint("before roof") / draco.rollback("before roof")



def load_plugins():
    """Load community plugins: <dir>/<name>/helpers.py becomes draco.<name>, from ~/.draco-blender-mcp/plugins and
    DRACO_BLENDER_PLUGINS paths. Runs when the add-on loads; call again after adding one. Returns the names loaded."""
    import importlib.util
    import os
    import re
    import sys

    roots = [os.path.expanduser("~/.draco-blender-mcp/plugins")]
    roots += [p for p in os.environ.get("DRACO_BLENDER_PLUGINS", "").split(os.pathsep) if p]
    core = {os.path.splitext(f)[0] for f in os.listdir(os.path.dirname(__file__))}
    loaded = []
    for root in roots:
        for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            path = os.path.join(root, name, "helpers.py")
            if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in core or not os.path.isfile(path):
                continue
            spec = importlib.util.spec_from_file_location(f"{__name__}.{name}", path)
            mod = importlib.util.module_from_spec(spec)  # a submodule, so `from . import mat` works in a plugin
            sys.modules[spec.name] = mod
            try:
                spec.loader.exec_module(mod)
            except Exception as e:  # one broken plugin must not stop the add-on
                del sys.modules[spec.name]
                print(f"draco plugin {name!r} not loaded: {e!r}")
                continue
            globals()[name] = mod
            loaded.append(name)
    return loaded


load_plugins()

__all__ = ["scene", "mesh", "mat", "export", "check", "snap", "assets", "scripts", "make", "rig", "ref", "shape", "jobs", "render", "gen", "camera", "physics", "nodes", "addons"]
