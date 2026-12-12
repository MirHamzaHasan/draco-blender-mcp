"""Code Mode runner: executes a script and shapes what goes back to the model.

Everything here exists to save tokens or calls:
- a one-line change summary, so the model rarely needs a follow-up call to verify;
- Blender's operator/exporter log lines filtered out of the output;
- oversized `result` values summarised instead of cut mid-JSON;
- common errors get a one-line hint on how to fix them.
"""

import builtins
import ctypes
import io
import json
import re
import sys
import threading
import traceback
from contextlib import redirect_stdout, suppress

import bpy
import mathutils

from . import draco as _draco

_NOISE = [re.compile(p) for p in (
    r"^Info: ",
    r"^Warning: \d+ × ",
    r"^(FBX export starting|export finished in)",
    r"^\d\d:\d\d:\d\d \| (INFO|WARNING|DEBUG)",
    r"^ERROR (Draco|MeshOptimizer) is not available",
    r"^\[DracoMCP\] offscreen capture failed",
    r"^(Executing handler|Handler execution complete)",
    r"^(Server thread (started|stopped)|Client handler stopped|DracoMCP server (started|stopped))",
)]

_HINTS = [
    (re.compile(r"poll\(\) failed, context is incorrect"),
     "That operator needs a different context (mode, selection or area). Prefer bpy.data or draco.* helpers; "
     "otherwise select and activate the object first."),
    (re.compile(r'key "([^"]+)" not found'),
     'Nothing named "{0}" there. List names with draco.scene.summary() or draco.scene.objects("pattern*"); '
     "node input names also differ between Blender versions, so check with search."),
    (re.compile(r"'NoneType' object has no attribute"),
     "Something was None, often bpy.context.object when nothing is active. Use the object a helper returns "
     "or bpy.data.objects[name]."),
    (re.compile(r"TimeoutError"),
     "Split the job into smaller scripts, or pass a larger timeout."),
    (re.compile(r"context is incorrect|restricted context"),
     "Blender blocks this here. Avoid UI-only operators; use the data API."),
]


def _snapshot():
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    return {
        "names": {o.name for o in bpy.data.objects},
        "faces": sum(len(o.data.polygons) for o in meshes),
        "materials": len(bpy.data.materials),
        "mode": bpy.context.mode,
    }


def _fmt_k(n):
    return f"{n / 1000:.1f}k" if n >= 10000 else str(n)


def _names(items, limit=3):
    items = sorted(items)
    shown = ", ".join(items[:limit])
    return shown + (f" +{len(items) - limit} more" if len(items) > limit else "")


def change_summary(before, after):
    """One line describing what the script changed, or '' if nothing visible did."""
    parts = []
    added = after["names"] - before["names"]
    removed = before["names"] - after["names"]
    if added:
        parts.append(f"+{len(added)} objects ({_names(added)})")
    if removed:
        parts.append(f"-{len(removed)} objects ({_names(removed)})")
    if after["faces"] != before["faces"]:
        parts.append(f"faces {_fmt_k(before['faces'])}→{_fmt_k(after['faces'])}")
    if after["materials"] != before["materials"]:
        parts.append(f"materials {before['materials']}→{after['materials']}")
    if after["mode"] != before["mode"]:
        parts.append(f"mode {after['mode']}")
    return "Δ " + "; ".join(parts) if parts else ""


def _clean(text):
    lines = [l for l in text.splitlines() if not any(p.search(l) for p in _NOISE)]
    out, blank = [], False
    for l in lines:
        if not l.strip():
            if blank:
                continue
            blank = True
        else:
            blank = False
        out.append(l)
    return "\n".join(out).strip()


def summarize_result(value, budget):
    """Serialise `result`; if it's too big for the budget, describe it instead of cutting it."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        text = json.dumps(value, default=str, separators=(",", ":"))
    except Exception:
        text = str(value)
    if len(text) <= budget:
        return text
    if isinstance(value, (list, tuple)):
        head = json.dumps(list(value)[:5], default=str, separators=(",", ":"))
        return f"list of {len(value)} items, first 5: {head[:budget]}"
    if isinstance(value, dict):
        keys = list(value)[:15]
        return f"dict with {len(value)} keys: {keys}" + (" …" if len(value) > 15 else "")
    return text[:budget] + " …"


def _hint(error):
    for pattern, hint in _HINTS:
        m = pattern.search(error)
        if m:
            return hint.format(*m.groups())
    return ""


def run(code, namespace_extra=None, max_output=3000, timeout=60, undo=True, script_context=None):
    namespace = {
        "bpy": bpy,
        "mathutils": mathutils,
        "draco": _draco,
        "state": _draco._runtime.STATE,
    }
    if namespace_extra:
        namespace.update(namespace_extra)

    before = None
    with suppress(Exception):
        before = _snapshot()

    buf = io.StringIO()

    # A watchdog raises TimeoutError in this thread: sys.settrace never fires inside `while True: pass`.
    # shortcut: it can't interrupt a single long C call (a bpy operator); it lands when that call returns.
    class TimeoutError(builtins.TimeoutError):  # same name in the error line and hint
        def __init__(self):
            super().__init__(f"Script stopped after {timeout}s (timeout).")

    lock, done, tid = threading.Lock(), [False], threading.get_ident()

    def _fire():
        with lock:
            if not done[0]:
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(tid), ctypes.py_object(TimeoutError))

    timer = threading.Timer(float(timeout), _fire) if timeout else None
    error = None
    ctx = script_context() if script_context else suppress()
    try:
        with redirect_stdout(buf), ctx:
            if timer:
                timer.daemon = True
                timer.start()
            try:
                exec(compile(code, "<draco>", "exec"), namespace)
            finally:
                with lock:
                    done[0] = True
                if timer:
                    timer.cancel()
                    timer.join()  # bpy as a module segfaults if this thread is still exiting during the undo push
    except BaseException as e:
        if isinstance(e, SystemExit):
            error = "SystemExit: the script called sys.exit(); Blender kept running."
        else:
            src = code.splitlines()
            tb = traceback.extract_tb(e.__traceback__)
            lines = [
                f"  line {f.lineno}: {src[f.lineno - 1].strip() if 0 < f.lineno <= len(src) else ''}"
                for f in tb if f.filename == "<draco>"
            ][-3:]
            if isinstance(e, SyntaxError) and e.lineno:
                lines = [f"  line {e.lineno}: {(e.text or '').strip()}"]
            error = f"{type(e).__name__}: {e}" + ("\n" + "\n".join(lines) if lines else "")
            hint = _hint(error)
            if hint:
                error += f"\n  hint: {hint}"

    if undo:
        with suppress(Exception), (script_context() if script_context else suppress()):
            bpy.ops.ed.undo_push(message="Draco MCP script")

    out = _clean(buf.getvalue())
    res = summarize_result(namespace.get("result"), max(200, max_output - len(out) - 100))
    if res:
        out = (out + "\n" if out else "") + res
    if before is not None:
        with suppress(Exception):
            delta = change_summary(before, _snapshot())
            if delta:
                out = (out + "\n" if out else "") + delta
    if len(out) > max_output:
        out = out[:max_output] + f"\n…[truncated {len(out) - max_output} chars; print less or filter in the script]"
    # "result" mirrors "output" for clients written against upstream's reply shape, e.g. unity-mcp's Blender
    # Bridge (BlenderSocketClient reads result["result"] after an execute_code).
    reply = {"ok": error is None, "output": out, "result": out}
    if error:
        reply["error"] = error
    images = _draco._runtime.end()
    if images:
        reply["images"] = images
    return reply
