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
