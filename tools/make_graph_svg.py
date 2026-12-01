"""Draw assets/graph.svg from the live knowledge graph: skills -> helper modules -> Blender operators.

Run after changing skills or helpers:  python tools/make_graph_svg.py
"""

import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from draco_blender_mcp import graph  # noqa: E402

g = graph.build()
skills = sorted(n[6:] for n, k in g["nodes"].items() if k == "skill")
mod_helpers = Counter(n.split(".")[1] for n, k in g["nodes"].items() if k == "helper")
mods = sorted(mod_helpers, key=lambda m: -mod_helpers[m])
sk_mod = defaultdict(Counter)
for s in skills:
    for h in g["edges"][f"skill:{s}"]:
        sk_mod[s][h.split(".")[1]] += 1
mod_ops = defaultdict(set)
for n, ts in g["edges"].items():
    if n.startswith("draco."):
        for t in ts:
            if t.startswith("bpy."):
                mod_ops[n.split(".")[1]].add(t.split(".")[2])  # operator category: mesh, object, uv...
cats = sorted({c for v in mod_ops.values() for c in v})

W, H = 1000, 520
COL = {"skill": 150, "mod": 500, "cat": 850}
PAL = ["#FFD86B", "#5ED39A", "#FF9A4D", "#7EC8FF", "#C9B8F0", "#FF6FA8", "#9BEBC0", "#FFB877"]


def ys(n, top=110, bottom=470):
    step = (bottom - top) / max(n - 1, 1)
    return [top + i * step for i in range(n)]


sy = dict(zip(skills, ys(len(skills))))
my = dict(zip(mods, ys(len(mods))))
cy = dict(zip(cats, ys(len(cats), 150, 430)))
colour = {s: PAL[i % len(PAL)] for i, s in enumerate(skills)}

edges = []
for i, s in enumerate(skills):
    for m, w in sk_mod[s].items():
        x1, y1, x2, y2 = COL["skill"] + 92, sy[s], COL["mod"] - 82, my[m]
        edges.append(f'<path class="e" style="animation-delay:{i * 0.25:.2f}s" d="M{x1} {y1} C {x1 + 120} {y1}, {x2 - 120} {y2}, {x2} {y2}" '
                     f'stroke="{colour[s]}" stroke-width="{1.5 + w}" />')
for m, cs in mod_ops.items():
    for c in cs:
        x1, y1, x2, y2 = COL["mod"] + 82, my[m], COL["cat"] - 88, cy[c]
        edges.append(f'<path class="e2" d="M{x1} {y1} C {x1 + 90} {y1}, {x2 - 90} {y2}, {x2} {y2}" stroke="#23173A" stroke-width="2" />')

nodes = []
for s in skills:
    nodes.append(f'<g class="pop"><rect class="ink" x="{COL["skill"] - 92}" y="{sy[s] - 19}" width="184" height="38" rx="19" fill="{colour[s]}"/>'
                 f'<text x="{COL["skill"]}" y="{sy[s] + 6}" text-anchor="middle" font-size="16" font-weight="800">{s}</text></g>')
for m in mods:
    nodes.append(f'<g class="pop"><rect class="ink" x="{COL["mod"] - 82}" y="{my[m] - 19}" width="164" height="38" rx="12" fill="#FFFDF7"/>'
                 f'<text x="{COL["mod"]}" y="{my[m] + 6}" text-anchor="middle" font-size="16" font-weight="800">draco.{m}  ·  {mod_helpers[m]}</text></g>')
for c in cats:
    nodes.append(f'<g class="pop"><rect class="ink" x="{COL["cat"] - 88}" y="{cy[c] - 17}" width="176" height="34" rx="17" fill="#E3F1FF"/>'
                 f'<text x="{COL["cat"]}" y="{cy[c] + 6}" text-anchor="middle" font-size="15" font-weight="700">bpy.ops.{c}</text></g>')

st = graph.stats()
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Knowledge graph: {len(skills)} skills link to {len(mods)} helper modules, which run Blender operators">
  <title>Draco Blender MCP knowledge graph</title>
  <defs><style>
    .ink {{ stroke: #23173A; stroke-width: 3.5; }}
    text {{ font-family: ui-rounded, "SF Pro Rounded", "Nunito", "Varela Round", "Arial Rounded MT Bold", system-ui, sans-serif; fill: #23173A; }}
    .e, .e2 {{ fill: none; stroke-linecap: round; opacity: .85; }}
    .e {{ stroke-dasharray: 6 10; animation: flow 1.6s linear infinite; }}
    .e2 {{ stroke-dasharray: 2 8; opacity: .55; animation: flow 2.4s linear infinite; }}
    @keyframes flow {{ to {{ stroke-dashoffset: -32; }} }}
    @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
  </style></defs>
  <rect width="{W}" height="{H}" rx="26" fill="#F2FBEF"/>
  <text x="40" y="50" font-size="26" font-weight="900">What the MCP knows, and how it connects</text>
  <text x="40" y="78" font-size="15" font-weight="600" fill="#5A4B78">Built from the source on every start: {st["nodes"]["skill"]} skills, {st["nodes"]["helper"]} helpers, {st["edges"]} links. Line width = helpers used.</text>
  <text x="{COL["skill"]}" y="505" text-anchor="middle" font-size="14" font-weight="800" fill="#5A4B78">skills (load on demand)</text>
  <text x="{COL["mod"]}" y="505" text-anchor="middle" font-size="14" font-weight="800" fill="#5A4B78">helper modules · count</text>
  <text x="{COL["cat"]}" y="505" text-anchor="middle" font-size="14" font-weight="800" fill="#5A4B78">Blender operators they run</text>
  {"".join(edges)}
  {"".join(nodes)}
</svg>
'''
(ROOT / "assets" / "graph.svg").write_text(svg, encoding="utf-8")
print("wrote assets/graph.svg", st)
