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
    print(f"DRACO_PROGRESS {float(fraction):.4f} {note}", file=sys.__stdout__, flush=True)
import re, time
# Blender 5.x prints no sample lines in background mode; render handlers still see them.
# Progress goes to the real stdout (the job log): helpers render inside quiet(), which swaps sys.stdout.
_seen = [None]
def _stats(text, *_):
    m = re.search(r"(?:Sample|Rendering) (\d+) ?/ ?(\d+)", text or "")
    left = re.search(r"Remaining: ([\d:.]+)", text or "")
    if m and m.groups() != _seen[0]:
        _seen[0] = m.groups()
        left = sum(float(x) * 60 ** i for i, x in enumerate(reversed(left.group(1).split(":")))) if left else -1
        print(f"DRACO_SAMPLES {m.group(1)}/{m.group(2)} {time.time():.2f} {left:.1f}", file=sys.__stdout__, flush=True)
def _frame(scene, *_):
    print(f"DRACO_FRAME {scene.frame_current} {scene.frame_start} {scene.frame_end} {scene.frame_step}", file=sys.__stdout__, flush=True)
bpy.app.handlers.render_stats.append(_stats)
bpy.app.handlers.render_pre.append(_frame)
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
        """Last reported progress 0..1: from progress() calls, else render samples and frames; None if unknown."""
        return self._progress()[0]

    def _progress(self):
        log = self._log()
        marks = re.findall(r"DRACO_PROGRESS ([\d.]+)", log)
        if marks:
            return float(marks[-1]), ""
        frames = re.findall(r"DRACO_FRAME (-?\d+) (-?\d+) (-?\d+) (\d+)", log)
        tail = log.rsplit("DRACO_FRAME", 1)[-1]
        samples = re.findall(r"DRACO_SAMPLES (\d+)/(\d+) ([\d.]+) (-?[\d.]+)", tail)
        frac = None
        if samples:
            a, b, t, left = samples[-1]
            frac = int(a) / max(1, int(b))
            if float(left) > 0:  # Cycles hands stats over in bursts; move along its own ETA in between
                frac += (1 - frac) * min(0.95, (time.time() - float(t)) / float(left))
        # shortcut: a still and frame 1 of an animation look the same, so the total shows from frame 2 on
        if len({f[0] for f in frames}) > 1:
            cur, start, end, step = map(int, frames[-1])
            i, n = (cur - start) // step, (end - start) // step + 1
            return (i + (frac or 0)) / n, f", frame {i + 1}/{n}"
        return frac, ""

    def status(self):
        """'running 40% (12s)', 'done (31s)', 'failed: ...' or 'cancelled'."""
        took = f"{time.time() - self.started:.0f}s"
        if self.cancelled:
            return "cancelled"
        if self.proc.poll() is None:
            p, where = self._progress()
            return f"running {p:.0%}{where} ({took})" if p is not None else f"running ({took})"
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
