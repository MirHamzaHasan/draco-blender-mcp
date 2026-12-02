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
    return head + ("\n" + "\n".join(lines) if lines else " - ready to export")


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
