"""Per-call runtime state shared between execute_code and the helpers."""

import contextlib
import io

STATE = {}  # survives between execute calls; scripts see it as `state`

_server = None
_images = []


def begin(server):
    global _server
    _server = server
    _images.clear()


def end():
    images = list(_images)
    _images.clear()
    return images


def server():
    if _server is None:
        raise RuntimeError("draco helpers only work inside an execute call")
    return _server


def add_image(path):
    _images.append(path)


@contextlib.contextmanager
def quiet():
    """Swallow operator/exporter log spam so it never reaches the model."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        yield


def has_op(op):
    """True if the operator is registered (bpy.ops.x.y always resolves; calling a missing one fails late)."""
    try:
        op.get_rna_type()
        return True
    except (KeyError, AttributeError, RuntimeError):
        return False


def import_fbx(path, **legacy_options):
    """Import an FBX. Uses the Python importer while Blender ships it (deprecated in 5.0, still the one the
    retarget and batch results were verified with); falls back to the C++ `wm.fbx_import` once it is removed.
    `legacy_options` (e.g. automatic_bone_orientation) apply only to the Python importer."""
    import bpy

    if has_op(bpy.ops.import_scene.fbx):
        return bpy.ops.import_scene.fbx(filepath=path, **legacy_options)
    return bpy.ops.wm.fbx_import(filepath=path)


# ---- safety mode: scripts may only write inside whitelisted folders ----------------------------------------------
# shortcut: guard rails against accidents, not a sandbox against hostile code (ctypes and Blender's C writers called
# outside draco helpers, like image.save(), are not intercepted); use OS-level sandboxing for untrusted users.
SAFE = None  # list of real folder paths while a safe-mode script runs
_WRITE_EVENTS = {"os.remove": (0,), "os.unlink": (0,), "os.rmdir": (0,), "os.mkdir": (0,), "shutil.rmtree": (0,),
                 "os.rename": (0, 1), "os.replace": (0, 1), "os.truncate": (0,), "os.symlink": (1,), "os.link": (1,)}
_PROCESS_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty")
_installed = []


def _inside(path):
    import os
    p = os.path.realpath(os.fsdecode(path))
    return any(p == f or p.startswith(f + os.sep) for f in SAFE)


def check_write(path, what="write"):
    """Raise PermissionError when safety mode is on and `path` is outside the write folders."""
    if SAFE is None or isinstance(path, int) or not path:
        return
    if str(path).startswith("//"):
        import bpy
        path = bpy.path.abspath(path)
    if not _inside(path):
        raise PermissionError(f"safety mode: {what} to {path} refused; allowed folders: {', '.join(SAFE)} "
                              "(add one in the add-on preferences under Safety)")


def _audit(event, args):
    if SAFE is None:
        return
    import os
    if event == "open":
        path, mode, flags = args
        writes = bool(set(mode or "") & set("wax+")) if mode is not None else \
            bool((flags or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC))
        if writes:
            check_write(path)
    elif event in _WRITE_EVENTS:
        for i in _WRITE_EVENTS[event]:
            check_write(args[i], event)
    elif event in _PROCESS_EVENTS:
        raise PermissionError(f"safety mode: {event} refused (no external programs or background jobs); "
                              "turn safety mode off in the add-on preferences to run them")


def _guard_ops():
    import bpy
    ops = bpy.ops
    orig = getattr(ops, "_bpy_ops_submodule__getattr__", None)
    if orig is None:
        return  # shortcut: Blender before 4.4 builds operators differently, so ops aren't checked there; upgrade Blender

    def getattr_(module, func):
        op = orig(module, func)
        writes = "export" in module or "export" in func or "save" in func or (module, func) in (
            ("render", "render"), ("render", "opengl"))
        if not writes:
            return op

        def call(*a, **kw):
            if SAFE is not None:
                name = f"bpy.ops.{module}.{func}"
                if module == "render":
                    if kw.get("write_still") or kw.get("animation"):
                        check_write(bpy.context.scene.render.filepath or bpy.app.tempdir, name)
                else:
                    for k in ("filepath", "directory"):
                        if kw.get(k):
                            check_write(kw[k], name)
                    if "save" in func and not kw.get("filepath"):
                        check_write(bpy.data.filepath or "untitled.blend", name)
            return op(*a, **kw)
        # keep the operator's own API, or op.poll() / get_rna_type() break for every script after safe mode ran once
        for attr in ("poll", "get_rna_type", "idname", "idname_py", "bl_options"):
            if hasattr(op, attr):
                setattr(call, attr, getattr(op, attr))
        return call

    ops._bpy_ops_submodule__getattr__ = getattr_


@contextlib.contextmanager
def safe(folders):
    """Safety mode for one script: writes only inside `folders` (plus temp and ~/.draco-blender-mcp)."""
    global SAFE
    import os
    import sys
    import tempfile
    if not _installed:
        sys.addaudithook(_audit)  # can't be removed; it does nothing while SAFE is None
        _guard_ops()
        _installed.append(True)
    base = [tempfile.gettempdir(), os.path.expanduser("~/.draco-blender-mcp")]
    SAFE = sorted({os.path.realpath(os.path.expanduser(f.strip())) for f in [*base, *folders] if f and f.strip()})
    try:
        yield
    finally:
        SAFE = None
