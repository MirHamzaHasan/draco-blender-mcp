"""Search index for the `search` tool.

Indexes the public `draco.*` helpers (signature + first docstring line) and the section skills
(skills/<name>/SKILL.md, split by heading). Results get a one-line "related" hint from the
knowledge graph (graph.py). `search(skill=name)` returns a whole playbook.
"""

import ast
import re
from pathlib import Path

from . import graph

HERE = Path(__file__).parent
HELPERS_DIR = HERE / "addon" / "draco_blender" / "draco"

_WORD = re.compile(r"[a-z0-9]+")
_index = None


def _words(text):
    return set(_WORD.findall(text.lower().replace("_", " ").replace("-", " ")))


def _signature(fn: ast.FunctionDef) -> str:
    args = fn.args
    parts = []
    defaults = [None] * (len(args.args) - len(args.defaults)) + list(args.defaults)
    for a, d in zip(args.args, defaults):
        parts.append(a.arg if d is None else f"{a.arg}={ast.unparse(d)}")
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")
    return f"({', '.join(parts)})"


def _helper_entries():
    for path in sorted(HELPERS_DIR.glob("*.py")):
        if path.name.startswith("_"):
            continue
        mod = path.stem
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                doc = (ast.get_docstring(node) or "").strip().splitlines()
                summary = doc[0] if doc else ""
                yield {
                    "kind": "helper",
                    "id": f"draco.{mod}.{node.name}",
                    "title": f"draco.{mod}.{node.name}{_signature(node)}",
                    "text": summary,
                    "words": _words(f"{mod} {node.name} {summary}"),
                }


def _skill_entries():
    for name, sk in graph.skills().items():
        section, lines = name, []

        def flush():
            body = "\n".join(lines).strip()
            if body:
                return {
                    "kind": "skill",
                    "id": f"skill:{name}",
                    "title": f"skill:{name} / {section}",
                    "text": body,
                    "words": _words(f"{name} {section} {sk['description']} {body}"),
                }

        for line in sk["body"].splitlines():
            if line.startswith("#"):
                entry = flush()
                if entry:
                    yield entry
                section, lines = line.lstrip("#").strip(), []
            else:
                lines.append(line)
        entry = flush()
        if entry:
            yield entry


def index():
    global _index
    if _index is None:
        _index = list(_helper_entries()) + list(_skill_entries())
    return _index


def search(query: str, limit: int = 5, excerpt_chars: int = 280):
    """Helper signatures first (with a graph hint on the best one), then one short skill excerpt."""
    q = _words(query)
    if not q:
        return []
    scored = []
    for e in index():
        hits = len(q & e["words"])
        if hits:
            scored.append((hits, e))
    scored.sort(key=lambda t: -t[0])
    helpers = [e for _, e in scored if e["kind"] == "helper"][:limit]
    skill_hits = [e for _, e in scored if e["kind"] == "skill"][:1]
    out = [f"{e['title']}  # {e['text']}" for e in helpers]
    if helpers:
        rel = graph.related_line(helpers[0]["id"])
        if rel:
            out.insert(1, rel)
    for e in skill_hits:
        text = " ".join(e["text"].split())
        text = text if len(text) <= excerpt_chars else text[:excerpt_chars].rsplit(" ", 1)[0] + " ..."
        out.append(f"[{e['title']}] {text}  (full playbook: search(skill=\"{e['id'][6:]}\"))")
    return out


def skill(name: str, max_chars: int = 7000) -> str:
    """The whole playbook for one section, or the list of sections if the name is unknown."""
    all_ = graph.skills()
    key = name.strip().lower().removeprefix("skill:")
    if key not in all_:
        close = [n for n in all_ if key and (key in n or n in key)]
        if len(close) == 1:
            key = close[0]
        else:
            return "Skills: " + ", ".join(all_) + ". Pass one as search(skill=...)."
    body = all_[key]["body"].strip()
    if len(body) > max_chars:
        body = body[:max_chars].rsplit("\n", 1)[0] + "\n…"
    helpers = graph.build()["edges"].get(f"skill:{key}", [])
    tail = f"\n\nHelpers in this skill: {', '.join(h.replace('draco.', '') for h in helpers)}" if helpers else ""
    return body + tail


def skills_list() -> str:
    """One line per skill for the server instructions."""
    return "\n".join(f"  {n}: {s['description'].split(' - ')[0]}" for n, s in graph.skills().items())


def looks_like_bpy(query: str) -> bool:
    """bpy paths or RNA type names go to Blender's live API lookup."""
    q = query.strip()
    return q.startswith("bpy.") or bool(re.fullmatch(r"[A-Z][A-Za-z0-9]+(\.[a-z_]+)?", q))


def cheat_sheet() -> str:
    """Every helper by module, names only, for the server instructions."""
    mods = {}
    for e in index():
        if e["kind"] == "helper":
            mod, fn = e["id"].split(".")[1:3]
            mods.setdefault(mod, []).append(fn)
    return "\n".join(f"  draco.{m}: {', '.join(fns)}" for m, fns in mods.items())


_GENERIC = {
    "type", "location", "location_absolute", "width", "width_hidden", "height", "dimensions", "name", "label",
    "inputs", "outputs", "internal_links", "parent", "use_custom_color", "color", "color_tag", "select",
    "show_options", "show_preview", "hide", "mute", "show_texture", "is_active_output", "warning_propagation",
    "rna_type", "bl_idname", "bl_label", "bl_description", "bl_icon", "bl_static_type", "bl_width_default",
    "bl_width_min", "bl_width_max", "bl_height_default", "bl_height_min", "bl_height_max",
}


def _param(p):
    s = p.get("identifier", "?") + ":" + str(p.get("type", "")).lower()
    if p.get("array_length"):
        s += f"[{p['array_length']}]"
    d = p.get("default")
    if isinstance(d, float):
        d = float(f"{d:.4g}")
    elif isinstance(d, list):
        d = [float(f"{v:.4g}") if isinstance(v, float) else v for v in d]
    if d not in (None, "", [], False, 0, 0.0) and not p.get("is_required"):
        s += f"={d!r}" if isinstance(d, str) else f"={d}"
    if p.get("enum_items"):
        items = p["enum_items"]
        s += " {" + "|".join(items[:8]) + ("|…" if len(items) > 8 else "") + "}"
    return s


def compact_api(api, limit=1400):
    """Turn bpy_api_lookup's verbose JSON into a few readable lines."""
    if not isinstance(api, dict):
        return str(api)[:limit]
    if api.get("error"):
        return "error: " + str(api["error"])
    kind = api.get("kind")
    lines = []
    if kind == "operator":
        lines.append(f"{api.get('idname')}({', '.join(_param(p) for p in api.get('parameters', []))})")
        lines.append(f"  {api.get('label', '')}: {api.get('description', '')}")
    elif kind == "function":
        rets = ", ".join(_param(p) for p in api.get("returns", []))
        lines.append(f"{api.get('owner_type')}.{api.get('identifier')}({', '.join(_param(p) for p in api.get('parameters', []))})"
                     + (f" -> {rets}" if rets else ""))
        lines.append(f"  {api.get('description', '')}")
    elif kind == "type":
        props = [p for p in api.get("properties", []) if p.get("identifier") not in _GENERIC and not p.get("is_readonly")]
        lines.append(f"{api.get('bl_idname')}: {api.get('description', '')}")
        lines.append("  props: " + ", ".join(_param(p) for p in props))
        funcs = [f.get("identifier", f) if isinstance(f, dict) else f for f in api.get("functions", [])]
        funcs = [f for f in funcs if not str(f).startswith(("draw", "init", "copy", "free", "socket_value_update", "update", "poll", "is_registered"))]
        if funcs:
            lines.append("  functions: " + ", ".join(map(str, funcs[:12])))
    else:  # a single property
        lines.append(f"{api.get('owner_type', '')}.{_param(api)}")
        if api.get("description"):
            lines.append(f"  {api['description']}")
    text = "\n".join(lines)
    return text if len(text) <= limit else text[:limit].rsplit(", ", 1)[0] + ", …"
