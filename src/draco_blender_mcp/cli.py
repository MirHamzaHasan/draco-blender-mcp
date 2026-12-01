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


def stats(path) -> str:
    """Summarise the per-call log the server writes (~/.draco-blender-mcp/stats.jsonl)."""
    import json
    import time

    if not os.path.exists(path):
        return "No calls logged yet. Use the server for a bit, then run this again."
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    if not rows:
        return "No calls logged yet."
    by_tool = {}
    for r in rows:
        t = by_tool.setdefault(r["tool"], [0, 0, 0, 0])
        t[0] += 1; t[1] += r["sent"]; t[2] += r["received"]; t[3] += r.get("images", 0)
    days = max(1, (rows[-1]["t"] - rows[0]["t"]) // 86400 + 1)
    lines = [f"{len(rows)} calls over {days} day(s), since {time.strftime('%Y-%m-%d', time.localtime(rows[0]['t']))}"]
    for tool, (n, sent, recv, imgs) in sorted(by_tool.items()):
        lines.append(f"  {tool:8s} {n:5d} calls  ~{sent // 4:,} tokens sent  ~{recv // 4:,} tokens back"
                     + (f"  {imgs} images" if imgs else "") + f"  (avg ~{(sent + recv) // 4 // n:,}/call)")
    total = sum(r["sent"] + r["received"] for r in rows) // 4
    lines.append(f"  total ~{total:,} tokens of tool traffic (chars / 4). Tool definitions add ~580 per request.")
    return "\n".join(lines)
