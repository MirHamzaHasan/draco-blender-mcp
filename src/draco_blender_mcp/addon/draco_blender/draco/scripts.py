"""Reusable scripts: save a script once, run it by name later without resending it.

Scripts live in ~/.draco-blender-mcp/scripts/<name>.py on the machine running Blender.
Inside a saved script, keyword arguments passed to run() are plain variables and also
available as `args`; set `result` to return a value.
"""

import os
import re
from pathlib import Path

import bpy
import mathutils

DIR = Path(os.path.expanduser("~/.draco-blender-mcp/scripts"))
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _path(name):
    if not _NAME.match(name):
        raise ValueError("script names use letters, digits, - and _ (max 64)")
    return DIR / f"{name}.py"


def save(name, code, description=""):
    """Save a script under a name so later calls can run it without resending the code."""
    DIR.mkdir(parents=True, exist_ok=True)
    head = f'"""{description.strip()}"""\n' if description else ""
    _path(name).write_text(head + code, encoding="utf-8")
    return f"saved script '{name}' ({len(code)} chars)"


def run(name, **kwargs):
    """Run a saved script by name; keyword args become variables (and `args`). Returns its `result`."""
    import sys
    from . import _runtime
    draco_mod = sys.modules[__package__]

    p = _path(name)
    if not p.exists():
        raise FileNotFoundError(f"no saved script '{name}'; see draco.scripts.list()")
    ns = {"bpy": bpy, "mathutils": mathutils, "draco": draco_mod, "state": _runtime.STATE,
          "args": kwargs, **kwargs}
    exec(compile(p.read_text(encoding="utf-8"), f"<script:{name}>", "exec"), ns)
    return ns.get("result")


def list():  # noqa: A001 - mirrors the user-facing name
    """Names and descriptions of saved scripts."""
    if not DIR.exists():
        return []
    out = []
    for p in sorted(DIR.glob("*.py")):
        first = p.read_text(encoding="utf-8").split("\n", 1)[0]
        desc = first.strip('"') if first.startswith('"""') else ""
        out.append(f"{p.stem}: {desc}" if desc else p.stem)
    return out


def delete(name):
    """Delete a saved script."""
    p = _path(name)
    if p.exists():
        p.unlink()
        return f"deleted '{name}'"
    return f"no script '{name}'"


_ADDON = '''bl_info = {{"name": {title!r}, "author": "Draco Blender MCP", "version": (1, 0, 0), "blender": (2, 93, 0),
           "location": "View3D > Sidebar > {category}", "description": {desc!r}, "category": "3D View"}}

import sys

import bpy
import mathutils

CODE = {code!r}
PARAMS = {params!r}


def _draco():
    return next((m for n, m in sys.modules.items() if n.endswith("draco_blender.draco")), None)


class DRACO_OT_{ident}(bpy.types.Operator):
    bl_idname = "draco.{ident}"
    bl_label = {title!r}
    bl_description = {desc!r}
    bl_options = {{"REGISTER", "UNDO"}}

    def execute(self, context):
        args = {{k: getattr(self, k) for k in PARAMS}}
        ns = {{"bpy": bpy, "mathutils": mathutils, "draco": _draco(), "state": {{}}, "args": args, **args}}
        if ns["draco"] is None and "draco." in CODE:
            self.report({{"ERROR"}}, "this script needs the Draco Blender MCP add-on enabled")
            return {{"CANCELLED"}}
        exec(compile(CODE, "<{ident}>", "exec"), ns)
        if ns.get("result") is not None:
            self.report({{"INFO"}}, str(ns["result"])[:200])
        return {{"FINISHED"}}


class DRACO_PT_{ident}(bpy.types.Panel):
    bl_space_type, bl_region_type, bl_category, bl_label = "VIEW_3D", "UI", {category!r}, {title!r}

    def draw(self, context):
        self.layout.operator(DRACO_OT_{ident}.bl_idname, text="Run")


_TYPES = {{bool: bpy.props.BoolProperty, int: bpy.props.IntProperty, float: bpy.props.FloatProperty,
           str: bpy.props.StringProperty}}
DRACO_OT_{ident}.__annotations__ = {{k: _TYPES[type(v)](name=k.replace("_", " ").title(), default=v)
                                    for k, v in PARAMS.items()}}


def register():
    bpy.utils.register_class(DRACO_OT_{ident})
    bpy.utils.register_class(DRACO_PT_{ident})


def unregister():
    bpy.utils.unregister_class(DRACO_PT_{ident})
    bpy.utils.unregister_class(DRACO_OT_{ident})
'''


def to_addon(name, path=None, params=None, category="Draco", title=None):
    """Turn a saved script into an installable add-on zip (Edit > Preferences > Add-ons > Install from Disk): a sidebar
    panel with a Run button; params={"count": 10, "size": 1.0} become operator settings (bool, int, float, str)."""
    import zipfile

    p = _path(name)
    if not p.exists():
        raise FileNotFoundError(f"no saved script '{name}'; see draco.scripts.list()")
    code = p.read_text(encoding="utf-8")
    params = dict(params or {})
    bad = [k for k, v in params.items() if type(v) not in (bool, int, float, str) or not k.isidentifier()]
    if bad:
        raise ValueError(f"params must be identifier names with bool, int, float or str defaults: {bad}")
    ident = re.sub(r"\W", "_", name.lower())
    first = code.split("\n", 1)[0]
    desc = first.strip('"') if first.startswith('"""') else f"Runs the saved script {name}"
    src = _ADDON.format(title=title or name.replace("_", " ").replace("-", " ").title(), category=category, desc=desc,
                        code=code, params=params, ident=ident)
    compile(src, "__init__.py", "exec")  # fail here, not in the user's Blender
    path = os.path.abspath(path or str(DIR / f"{ident}_addon.zip"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"draco_{ident}/__init__.py", src)
    return f"add-on '{ident}' -> {path}; install it with Edit > Preferences > Add-ons > Install from Disk"
