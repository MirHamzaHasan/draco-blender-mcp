"""Search index for the `search` tool.

Indexes (1) the public `draco.*` helpers from the addon source, by signature
and first docstring line, and (2) the short guides in guides/*.md, split by
heading. Built once, on first search, with plain keyword scoring: small,
predictable, no embeddings.
"""

import ast
import re
from pathlib import Path

HERE = Path(__file__).parent
HELPERS_DIR = HERE / "addon" / "draco_blender" / "draco"
GUIDES_DIR = HERE / "guides"

_WORD = re.compile(r"[a-z0-9]+")
_index = None


def _words(text):
    return set(_WORD.findall(text.lower().replace("_", " ")))


def _signature(fn: ast.FunctionDef) -> str:
    args = fn.args
    parts = []
    defaults = [None] * (len(args.args) - len(args.defaults)) + list(args.defaults)
    for a, d in zip(args.args, defaults):
        parts.append(a.arg if d is None else f"{a.arg}={ast.unparse(d)}")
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
                title = f"draco.{mod}.{node.name}{_signature(node)}"
                yield {
                    "kind": "helper",
                    "title": title,
                    "text": summary,
                    "words": _words(f"{mod} {node.name} {summary}"),
                }


def _guide_entries():
    for path in sorted(GUIDES_DIR.glob("*.md")):
        section, lines = path.stem, []

        def flush():
            body = "\n".join(lines).strip()
            if body:
                return {
                    "kind": "guide",
                    "title": f"guide:{path.stem} / {section}",
                    "text": body,
                    "words": _words(f"{path.stem} {section} {body}"),
                }

        for line in path.read_text(encoding="utf-8").splitlines():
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
        _index = list(_helper_entries()) + list(_guide_entries())
    return _index


def search(query: str, limit: int = 5, guide_chars: int = 280):
    """Top matches as compact text: helper signatures first, then at most one short guide excerpt."""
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
    guides = [e for _, e in scored if e["kind"] == "guide"][:1]
    out = [f"{e['title']}  # {e['text']}" for e in helpers]
    for e in guides:
        text = " ".join(e["text"].split())
        text = text if len(text) <= guide_chars else text[:guide_chars].rsplit(" ", 1)[0] + " ..."
        out.append(f"[{e['title']}] {text}")
    return out


def looks_like_bpy(query: str) -> bool:
    """bpy paths or RNA type names go to Blender's live API lookup."""
    q = query.strip()
    return q.startswith("bpy.") or bool(re.fullmatch(r"[A-Z][A-Za-z0-9]+(\.[a-z_]+)?", q))


def cheat_sheet() -> str:
    """Every helper by module, names only, for the server instructions (~100 tokens)."""
    mods = {}
    for e in index():
        if e["kind"] == "helper":
            mod, fn = e["title"].split("(")[0].split(".")[1:3]
            mods.setdefault(mod, []).append(fn)
    return "\n".join(f"  draco.{m}: {', '.join(fns)}" for m, fns in mods.items())
