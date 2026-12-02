"""Shape keys (blendshapes): sliders, damage states, expressions and variants that export to Unity in the FBX."""

import numpy as np

import bpy


def _coords(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def key(obj, name, fn, group=None, value=0.0):
    """Add (or redo) shape key `name`: fn gets the (N,3) rest coords and returns new ones; group limits it to a vertex group."""
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk = obj.data.shape_keys.key_blocks.get(name) or obj.shape_key_add(name=name, from_mix=False)
    rest = _coords(obj)
    new = np.asarray(fn(rest.copy()), dtype=float).reshape(-1, 3)
    if group is not None:
        gi = obj.vertex_groups[group].index
        w = np.array([next((g.weight for g in v.groups if g.group == gi), 0.0) for v in obj.data.vertices])
        new = rest + (new - rest) * w[:, None]
    sk.data.foreach_set("co", new.ravel())
    sk.value = value
    obj.data.update()
    return sk


def slider(obj, name, scale=(1.25, 1.25, 1.0), pivot="bottom", group=None):
    """Body or prop slider (Heavy, Tall, Long...): scale about the bottom centre (or 'center'); 0..1 in Unity."""
    def fn(co):
        lo, hi = co.min(axis=0), co.max(axis=0)
        p = (lo + hi) / 2
        if pivot == "bottom":
            p[2] = lo[2]
        return p + (co - p) * np.array(scale)
    return key(obj, name, fn, group)


def damage(obj, name="Damaged", dents=3, depth=0.08, radius=None, seed=0):
    """Damage state: `dents` dents pushed in along the normals at random spots, smooth falloff, deterministic by seed."""
    rng = np.random.default_rng(seed)
    nor = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("normal", nor)
    nor = nor.reshape(-1, 3)

    def fn(co):
        size = float((co.max(axis=0) - co.min(axis=0)).max())
        r = radius or size * 0.25
        push = np.zeros(len(co))
        for c in co[rng.choice(len(co), size=min(dents, len(co)), replace=False)]:
            d = np.linalg.norm(co - c, axis=1)
            push = np.maximum(push, np.clip(1 - d / r, 0, 1) ** 2)
        return co - nor * (push * depth * size)[:, None]
    return key(obj, name, fn)


def drive(obj, name, target, prop, expression="var"):
    """Drive shape key `name` from a custom property, e.g. drive(car, 'Damaged', car, 'damage') so car['damage']=0.7 dents it."""
    if prop not in target:
        target[prop] = 0.0
    sk = obj.data.shape_keys.key_blocks[name]
    fc = sk.driver_add("value")
    d = fc.driver
    d.type = "SCRIPTED"
    var = d.variables.get("var") or d.variables.new()
    var.name = "var"
    var.targets[0].id_type = "OBJECT"
    var.targets[0].id = target
    var.targets[0].data_path = f'["{prop}"]'
    d.expression = expression
    return fc


def summary(obj):
    """Shape key names and current values of an object."""
    if obj.data.shape_keys is None:
        return f"{obj.name}: no shape keys"
    return f"{obj.name}: " + ", ".join(f"{k.name}={k.value:.2f}" for k in obj.data.shape_keys.key_blocks[1:])
