"""Pre-export checks for mobile game assets."""

import re

import bmesh
import bpy

from . import scene as _scene

MOBILE_PROP_TRIS = 5000


def _is_collider(o):
    return bool(re.search(r"_Collider$", o.name) or o.name.startswith(("UCX_", "UBX_", "USP_")))


def _moves(o):
    """Animated, skinned, or parented to something that moves: its transform is part of the animation."""
    while o is not None:
        if (o.animation_data and o.animation_data.action) or o.type == "ARMATURE" or \
                any(m.type == "ARMATURE" for m in getattr(o, "modifiers", [])):
            return True
        o = o.parent
    return False


def report(objects=None, max_tris=MOBILE_PROP_TRIS, max_materials=2):
    """Flag problems before export: tri budget, missing UVs, n-gons, unapplied scale, material count."""
    objs = objects or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objs]
    objs = [o for o in objs if not _is_collider(o)]
    lines, bad = [], 0
    by_mesh = {}
    for o in objs:
        if o.type == "MESH":
            by_mesh.setdefault(o.data, []).append(o)
    for me, users in by_mesh.items():
        o = users[0]
        issues = []
        t = _scene.tris(o)
        if t > max_tris:
            issues.append(f"tris {t}>{max_tris}")
        if not me.uv_layers:
            issues.append("no UVs")
        bm = bmesh.new()
        bm.from_mesh(me)
        ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
        bm.free()
        if ngons:
            issues.append(f"{ngons} n-gons")
        # Linked copies (shared mesh) keep rotation/scale on purpose: that's their placement.
        # Animated and skinned objects keep theirs too: it's what the animation moves.
        if len(users) == 1 and not _moves(o) and (any(abs(v - 1.0) > 1e-4 for v in o.scale) or any(abs(r) > 1e-4 for r in o.rotation_euler)):
            issues.append("unapplied rot/scale")
        if len(o.material_slots) > max_materials:
            issues.append(f"{len(o.material_slots)} materials")
        if issues:
            bad += len(users)
            copies = f" (+{len(users) - 1} copies)" if len(users) > 1 else ""
            lines.append(f"{o.name}{copies}: " + ", ".join(issues))
    head = f"{len(objs)} meshes checked ({len(by_mesh)} unique), {bad} with issues"
    out = head + ("\n" + "\n".join(lines) if lines else " - ready to export")
    # Blender 5.0+ lets a file work in Rec.2020 or ACEScg; game engines expect Rec.709, so bakes and colours shift.
    cs = getattr(bpy.data, "colorspace", None)
    if cs is not None and getattr(cs, "working_space_interop_id", "lin_rec709_scene") != "lin_rec709_scene":
        out += (f"\nfile: working colour space is {cs.working_space}; Unity and other engines expect Linear Rec.709, "
                "so baked and exported colours will shift (Render Properties > Color Management > Working Space)")
    return out


def fix(objects=None, max_tris=MOBILE_PROP_TRIS):
    """Auto-fix what report() flags where safe: apply rot/scale, cleanup, decimate over budget, smart UV."""
    from . import mesh as _mesh

    objs = objects or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objs]
    done, seen = [], set()
    for o in objs:
        if o.type != "MESH" or _is_collider(o) or o.data in seen:
            continue
        seen.add(o.data)
        if o.data.users == 1 and not _moves(o):  # never bake an animated pose into the mesh
            _mesh.apply_transforms(o)
        if any(m.type != "ARMATURE" for m in o.modifiers):
            _mesh.bake_modifiers(o)
        _mesh.cleanup(o)
        _mesh.triangulate(o, ngons_only=True)
        if _scene.tris(o) > max_tris:
            _mesh.decimate(o, target_tris=max_tris)
        if not o.data.uv_layers:
            from ._runtime import quiet

            with quiet():
                _mesh._select_only(o)
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_all(action="SELECT")
                bpy.ops.uv.smart_project(angle_limit=1.15)
                bpy.ops.object.mode_set(mode="OBJECT")
        done.append(o.name)
    return f"fixed {len(done)} unique meshes; run report() again to confirm"


def _images(mats):
    seen = []
    for m in mats:
        for n in (m.node_tree.nodes if m and m.node_tree else []):
            if n.type == "TEX_IMAGE" and n.image and n.image not in seen:
                seen.append(n.image)
    return seen


def _image_bytes(img):
    # shortcut: uncompressed RGBA8 plus a third for mipmaps; platform compression (ASTC/ETC2) is 4-8x smaller
    w, h = img.size
    return int(w * h * 4 * 4 / 3)


def asset_report(path=None, objects=None):
    """Cost of every asset: tris, verts, materials, draw calls, texture memory. path=.csv or .html writes a report file."""
    import csv
    import html

    objs = objects or [o for o in bpy.context.scene.objects if o.type == "MESH"]
    objs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objs]
    by_mesh = {}
    for o in objs:
        if o.type == "MESH" and not _is_collider(o):
            by_mesh.setdefault(o.data, []).append(o)
    rows, all_images = [], []
    for me, users in by_mesh.items():
        o = users[0]
        mats = [s.material for s in o.material_slots if s.material]
        imgs = _images(mats)
        all_images += [i for i in imgs if i not in all_images]
        rows.append({"asset": o.name, "instances": len(users), "tris": _scene.tris(o), "verts": len(me.vertices),
                     "materials": len(mats), "draw_calls": max(1, len(o.material_slots)) * len(users),
                     "textures": len(imgs), "texture_mb": round(sum(map(_image_bytes, imgs)) / 2**20, 2)})
    rows.sort(key=lambda r: (-r["tris"] * r["instances"], r["asset"]))
    total = {"asset": "TOTAL (textures shared once)", "instances": sum(r["instances"] for r in rows),
             "tris": sum(r["tris"] * r["instances"] for r in rows), "verts": sum(r["verts"] * r["instances"] for r in rows),
             "materials": len({s.material for o in objs for s in getattr(o, "material_slots", []) if s.material}),
             "draw_calls": sum(r["draw_calls"] for r in rows), "textures": len(all_images),
             "texture_mb": round(sum(map(_image_bytes, all_images)) / 2**20, 2)}
    cols = list(total)
    if path:
        path = bpy.path.abspath(path)
        if path.lower().endswith(".csv"):
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, cols)
                w.writeheader()
                w.writerows(rows + [total])
        else:
            cell = lambda r, c: f"<td>{html.escape(str(r[c]))}</td>"  # noqa: E731
            body = "".join(f"<tr>{''.join(cell(r, c) for c in cols)}</tr>" for r in rows)
            with open(path, "w") as f:
                f.write(f"<!doctype html><meta charset=utf-8><title>Asset report: {html.escape(bpy.context.scene.name)}</title>"
                        "<style>body{font:14px system-ui;margin:2em}table{border-collapse:collapse}td,th{padding:4px 10px;"
                        "border-bottom:1px solid #ddd;text-align:right}td:first-child,th:first-child{text-align:left}"
                        "tfoot td{font-weight:600}</style>"
                        f"<h1>Asset report: {html.escape(bpy.context.scene.name)}</h1>"
                        "<p>Tris and draw calls count every instance. Texture memory is uncompressed RGBA8 with mipmaps.</p>"
                        f"<table><thead><tr>{''.join(f'<th>{c}</th>' for c in cols)}</tr></thead><tbody>{body}</tbody>"
                        f"<tfoot><tr>{''.join(cell(total, c) for c in cols)}</tr></tfoot></table>")
    lines = [f"{r['asset']}: {r['tris']} tris x{r['instances']}, {r['draw_calls']} draw calls, {r['texture_mb']} MB tex"
             for r in rows[:10]]
    lines.append(f"total: {total['tris']} tris, {total['draw_calls']} draw calls, {total['textures']} textures "
                 f"{total['texture_mb']} MB" + (f"; report: {path}" if path else ""))
    return "\n".join(lines)


def printable(obj, min_wall=0.8, overhang=45, unit="mm"):
    """3D-print check: open edges, walls thinner than min_wall, overhangs past `overhang` degrees, volume. Sizes in unit."""
    import math

    from mathutils.bvhtree import BVHTree

    from .mesh import UNITS

    obj = bpy.data.objects[obj] if isinstance(obj, str) else obj
    k = UNITS[unit]
    bm = bmesh.new()
    bm.from_object(obj, bpy.context.evaluated_depsgraph_get())
    bm.transform(obj.matrix_world)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.normal_update()
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    tree = BVHTree.FromBMesh(bm)
    zmin = min(v.co.z for v in bm.verts)
    thin, thin_area, thinnest, over_area, area = 0, 0.0, None, 0.0, 0.0
    limit = -math.cos(math.radians(90 - overhang))
    for f in bm.faces:
        a = f.calc_area()
        area += a
        c, n = f.calc_center_median(), f.normal
        # thickness: shoot a ray inward from just under the surface to the opposite wall
        hit = tree.ray_cast(c - n * 1e-5, -n, min_wall * k * 4)
        if hit[0] is not None:
            t = (hit[0] - c).length
            if t < min_wall * k:
                thin += 1
                thin_area += a
                thinnest = t if thinnest is None else min(thinnest, t)
        if n.z < limit and min(v.co.z for v in f.verts) > zmin + 1e-4:
            over_area += a
    vol = bm.calc_volume(signed=True) / k ** 3 if not open_edges else None
    bm.free()
    lines = [f"{obj.name}: " + ("watertight" if not open_edges else f"NOT watertight: {open_edges} open edges")]
    if vol is not None:
        lines.append(f"volume {vol:.1f} {unit}3" + (" (normals inside out)" if vol < 0 else ""))
    lines.append(f"thin walls: {thin} faces, {thin_area / area:.0%} of the surface under {min_wall} {unit}"
                 + (f", thinnest {thinnest / k:.2f} {unit}" if thinnest is not None else "") if thin else
                 f"no walls under {min_wall} {unit}")
    lines.append(f"overhangs past {overhang} deg: {over_area / area:.0%} of the surface (needs supports)" if over_area
                 else f"no overhangs past {overhang} deg")
    return "\n".join(lines)
