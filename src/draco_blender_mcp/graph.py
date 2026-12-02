"""A small knowledge graph of the toolkit, built from the source at startup (offline, ~ms).

Nodes:  skill:<name>        a section playbook in skills/<name>/SKILL.md
        draco.<mod>.<fn>    a helper in the Blender addon
        bpy.ops.<a>.<b>     a Blender operator a helper calls
Edges:  skill   -> helper   the skill names the helper
        helper  -> helper   the helper calls another helper
        helper  -> bpy op   the helper runs that operator

`search` uses it to add a one-line "related" hint; `draco-blender-mcp graph` writes it out.
"""

import ast
import json
import os
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
HELPERS_DIR = HERE / "addon" / "draco_blender" / "draco"
SKILLS_DIR = HERE / "skills"

PLUGINS_DIR = Path.home() / ".draco-blender-mcp" / "plugins"
_HELPER_RE = re.compile(r"draco\.([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)")
_graph = None


def _frontmatter(text):
    meta, body = {}, text
    if text.startswith("---"):
        head, _, body = text[3:].partition("\n---")
        for line in head.strip().splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return meta, body.lstrip("\n")


def plugin_dirs():
    """Community plugins: each folder in ~/.draco-blender-mcp/plugins or a DRACO_BLENDER_PLUGINS path (os.pathsep
    separated) with helpers.py (the module draco.<folder> in Blender) and/or SKILL.md (a skill)."""
    roots = [PLUGINS_DIR] + [Path(p) for p in os.environ.get("DRACO_BLENDER_PLUGINS", "").split(os.pathsep) if p]
    core = {p.stem for p in HELPERS_DIR.glob("*.py")}
    return [d for r in roots if r.is_dir() for d in sorted(r.iterdir())
            if d.is_dir() and re.fullmatch(r"[a-z][a-z0-9_]*", d.name) and d.name not in core]


def helper_modules():
    """[(module name, path)]: the add-on's helper modules, then plugin helpers."""
    core = [(p.stem, p) for p in sorted(HELPERS_DIR.glob("*.py")) if not p.name.startswith("_")]
    return core + [(d.name, d / "helpers.py") for d in plugin_dirs() if (d / "helpers.py").is_file()]


def skills():
    """{name: {"description", "body", "path"}} for every skills/<name>/SKILL.md and plugin SKILL.md."""
    out = {}
    for p in sorted(SKILLS_DIR.glob("*/SKILL.md")) + [d / "SKILL.md" for d in plugin_dirs() if (d / "SKILL.md").is_file()]:
        meta, body = _frontmatter(p.read_text(encoding="utf-8"))
        name = meta.get("name") or p.parent.name
        out[name] = {"description": meta.get("description", ""), "body": body, "path": p}
    return out


def _attr_chain(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return list(reversed(parts))


def _helper_edges():
    """helper -> helper and helper -> bpy.ops edges from the addon's helper modules."""
    edges = defaultdict(set)
    publics = {}
    trees = {}
    for mod, path in helper_modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        trees[mod] = tree
        publics[mod] = {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")}
    for mod, tree in trees.items():
        aliases = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.level == 1:
                for a in n.names:
                    if a.name in publics:
                        aliases[a.asname or a.name] = a.name
        for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]:
            src = f"draco.{mod}.{fn.name}"
            for call in [c for c in ast.walk(fn) if isinstance(c, ast.Call)]:
                chain = _attr_chain(call.func)
                if len(chain) >= 4 and chain[:2] == ["bpy", "ops"]:
                    edges[src].add("bpy.ops." + ".".join(chain[2:4]))
                elif len(chain) == 2 and chain[0] in aliases and chain[1] in publics[aliases[chain[0]]]:
                    edges[src].add(f"draco.{aliases[chain[0]]}.{chain[1]}")
                elif len(chain) == 1 and chain[0] in publics[mod] and chain[0] != fn.name:
                    edges[src].add(f"draco.{mod}.{chain[0]}")
            edges.setdefault(src, set())
    return edges


def build():
    """{"nodes": {id: kind}, "edges": {id: [ids]}} — cached after the first call."""
    global _graph
    if _graph is not None:
        return _graph
    edges = _helper_edges()
    helpers = set(edges)
    nodes = {h: "helper" for h in helpers}
    for name, sk in skills().items():
        sid = f"skill:{name}"
        nodes[sid] = "skill"
        mentioned = {f"draco.{m}.{f}" for m, f in _HELPER_RE.findall(sk["body"])} & helpers
        edges[sid] = mentioned
    for targets in list(edges.values()):
        for t in targets:
            nodes.setdefault(t, "bpy" if t.startswith("bpy.") else "helper")
    _graph = {"nodes": nodes, "edges": {k: sorted(v) for k, v in edges.items()}}
    return _graph


def neighbors(node_id):
    """(skills that use it, helpers it uses, bpy ops it runs, helpers that use it)."""
    g = build()
    out_ = g["edges"].get(node_id, [])
    inbound = [s for s, ts in g["edges"].items() if node_id in ts]
    return (
        [s[6:] for s in inbound if s.startswith("skill:")],
        [t for t in out_ if t.startswith("draco.")],
        [t for t in out_ if t.startswith("bpy.")],
        [s for s in inbound if s.startswith("draco.")],
    )


def related_line(node_id):
    skills_, uses, ops, used_by = neighbors(node_id)
    parts = []
    if skills_:
        parts.append("skills: " + ", ".join(skills_))
    if uses:
        parts.append("calls: " + ", ".join(u.replace("draco.", "") for u in uses[:4]))
    if ops:
        parts.append("runs: " + ", ".join(o.replace("bpy.ops.", "") for o in ops[:3]))
    return "  related → " + " · ".join(parts) if parts else ""


def stats():
    g = build()
    kinds = defaultdict(int)
    for k in g["nodes"].values():
        kinds[k] += 1
    return {"nodes": dict(kinds), "edges": sum(len(v) for v in g["edges"].values())}


def dump(path):
    Path(path).write_text(json.dumps(build(), indent=1), encoding="utf-8")
    return path
