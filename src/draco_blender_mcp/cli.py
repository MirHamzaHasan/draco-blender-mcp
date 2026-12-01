"""build-addon / install-addon commands."""

import os
import platform
import re
import shutil
import zipfile
from pathlib import Path

ADDON_SRC = Path(__file__).parent / "addon" / "draco_blender"


def build_addon(out=None) -> str:
    """Zip the addon package for Blender's Install from Disk."""
    out = Path(out or "draco_blender.zip").resolve()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ADDON_SRC.rglob("*.py"):
            z.write(f, Path("draco_blender") / f.relative_to(ADDON_SRC))
    return f"Built {out}. In Blender: Edit > Preferences > Add-ons > Install from Disk, then enable 'Draco Blender MCP'."


def _blender_config_roots():
    home = Path.home()
    system = platform.system()
    if system == "Darwin":
        return [home / "Library/Application Support/Blender"]
    if system == "Windows":
        return [Path(os.environ.get("APPDATA", home / "AppData/Roaming")) / "Blender Foundation/Blender"]
    return [home / ".config/blender"]


def install_addon():
    """Copy the addon into every installed Blender version's user addons folder."""
    lines = []
    for root in _blender_config_roots():
        if not root.is_dir():
            continue
        for ver in sorted(root.iterdir()):
            if not ver.is_dir() or not re.fullmatch(r"\d+\.\d+", ver.name):
                continue
            dest = ver / "scripts" / "addons" / "draco_blender"
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(ADDON_SRC, dest, ignore=shutil.ignore_patterns("__pycache__"))
            lines.append(f"Installed to {dest}")
    if not lines:
        lines.append("No Blender config folder found. Open Blender once, or use build-addon + Install from Disk.")
    else:
        lines.append("Restart Blender, then enable 'Draco Blender MCP' in Preferences > Add-ons.")
    return lines
