"""The Unity import script compiles against a real Unity editor's assemblies (skipped without Unity and mcs)."""

import glob
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "src" / "draco_blender_mcp" / "addon" / "draco_blender" / "draco" / "export.py"


def test_postprocessor_compiles_against_unity(tmp_path):
    managed = sorted(glob.glob("/Applications/Unity/Hub/Editor/*/Unity.app/Contents/Resources/Scripting/Managed"))
    if not managed or not shutil.which("mcs"):
        pytest.skip("needs a Unity editor install and Mono's mcs")
    m = Path(managed[-1])
    ns = m.parent / "NetStandard" / "ref" / "2.1.0" / "netstandard.dll"
    cs = tmp_path / "DracoAssetPostprocessor.cs"
    cs.write_text(re.search(r'_POSTPROCESSOR = """(.*?)"""', SRC.read_text(), re.S).group(1))
    refs = [f"-r:{d}" for d in sorted((m / "UnityEngine").glob("*.dll"))]
    r = subprocess.run(["mcs", "-target:library", "-nostdlib", f"-r:{ns}", *refs, f"-out:{tmp_path / 'pp.dll'}", str(cs)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
