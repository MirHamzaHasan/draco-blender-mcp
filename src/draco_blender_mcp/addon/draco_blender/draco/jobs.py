"""Background jobs: long work (renders, bakes, simulations) in a separate Blender process, so Blender stays usable."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time

import bpy

JOBS = {}

# Runs inside the background process: open the snapshot, run the job code, write the result.
_WRAPPER = r'''
import json, sys, traceback
blend, code_path, out_path, helpers = sys.argv[sys.argv.index("--") + 1:]
import bpy
if bpy.data.filepath != blend:
    bpy.ops.wm.open_mainfile(filepath=blend)
sys.path.insert(0, helpers)
import draco
def progress(fraction, note=""):
    """Report progress 0..1 to draco.jobs.status()."""
    print(f"DRACO_PROGRESS {float(fraction):.4f} {note}", flush=True)
ns = {"bpy": bpy, "draco": draco, "progress": progress, "__name__": "__draco_job__"}
try:
    exec(compile(open(code_path).read(), "<job>", "exec"), ns)
    value = ns.get("result")
    try:
        json.dumps(value)
    except TypeError:
        value = repr(value)
    out = {"ok": True, "result": value}
except BaseException:
    out = {"ok": False, "error": traceback.format_exc(limit=3)}
json.dump(out, open(out_path, "w"))
'''


class Job:
    """A background job; status() is cheap, result() waits."""

    def __init__(self, name, proc, folder):
        self.name, self.proc, self.folder, self.started = name, proc, folder, time.time()
        self.cancelled = False

    def _log(self):
        try:
            with open(os.path.join(self.folder, "log.txt"), errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def progress(self):
        """Last reported progress 0..1: from progress() calls, render samples or frames; None if unknown."""
        log = self._log()
        marks = re.findall(r"DRACO_PROGRESS ([\d.]+)", log)
        if marks:
            return float(marks[-1])
        samples = re.findall(r"Sample (\d+)/(\d+)", log)
        if samples:
            a, b = samples[-1]
            return int(a) / max(1, int(b))
        return None

    def status(self):
        """'running 40% (12s)', 'done (31s)', 'failed: ...' or 'cancelled'."""
        took = f"{time.time() - self.started:.0f}s"
        if self.cancelled:
            return "cancelled"
        if self.proc.poll() is None:
            p = self.progress()
            return f"running {p:.0%} ({took})" if p is not None else f"running ({took})"
        out = self._out()
        if out.get("ok"):
            return f"done ({took})"
        return "failed: " + (out.get("error") or self._log()[-400:]).strip().splitlines()[-1]

    def _out(self):
        try:
            with open(os.path.join(self.folder, "out.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def done(self):
        return self.proc.poll() is not None

    def result(self, wait=0):
        """The job's `result` value once done; waits up to `wait` seconds. Raises if it failed."""
        deadline = time.time() + wait
        while not self.done() and time.time() < deadline:
            time.sleep(0.2)
        if not self.done():
            raise TimeoutError(f"job {self.name} still {self.status()}")
        out = self._out()
        if not out.get("ok"):
            raise RuntimeError(f"job {self.name} {self.status()}\n{out.get('error') or self._log()[-1500:]}")
        return out.get("result")

    def log(self, tail=20):
        """Last lines of the job's output."""
        return "\n".join(self._log().splitlines()[-tail:])

    def cancel(self):
        """Stop the job."""
        if not self.done():
            self.proc.kill()
            self.proc.wait()
        self.cancelled = True
        return f"job {self.name} cancelled"

    def __repr__(self):
        return f"<job {self.name}: {self.status()}>"


def _command(wrapper, blend, code_path, out_path):
    helpers = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = [wrapper, "--", blend, code_path, out_path, helpers]
    exe = bpy.app.binary_path
    if exe and os.path.isfile(exe):
        return [exe, "-b", "--factory-startup", blend, "--python", *args]
    return [sys.executable, *args]  # bpy as a Python module (tests, pip bpy)


def start(code, name=None):
    """Run `code` (bpy, draco, progress(f) available; set `result`) in a background Blender on a copy of this scene; returns a Job."""
    name = name or f"job{len(JOBS) + 1}"
    folder = tempfile.mkdtemp(prefix=f"draco_{name}_")
    blend = os.path.join(folder, "scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True, check_existing=False)
    paths = {k: os.path.join(folder, k) for k in ("job.py", "wrapper.py", "out.json")}
    with open(paths["job.py"], "w") as f:
        f.write(code)
    with open(paths["wrapper.py"], "w") as f:
        f.write(_WRAPPER)
    return _spawn(_command(paths["wrapper.py"], blend, paths["job.py"], paths["out.json"]), name, folder)


def _spawn(argv, name, folder):
    """Start argv as a Job whose output goes to folder/log.txt; it reports by writing folder/out.json."""
    log = open(os.path.join(folder, "log.txt"), "w")
    proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    log.close()
    job = JOBS[name] = Job(name, proc, folder)
    return job


def get(name):
    """A job by name (jobs survive between execute calls)."""
    return JOBS[name]


def status():
    """One line per job."""
    return "\n".join(f"{n}: {j.status()}" for n, j in JOBS.items()) or "no jobs"
