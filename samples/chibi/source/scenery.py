"""Building blocks for the village scene: trees, cottages, a stall, lamps, islands, a windmill.

Everything is built in world units (1 unit = 100 px in the finished layers), standing on z = 0
and facing -Y. Each builder returns a list of objects.
"""
import math

import bpy                                  # first: it brings mathutils
import numpy as np
from scipy.spatial import cKDTree
from mathutils import Matrix, Vector

import sculpt as S
from props import flat, flat_shaded, flower, grass, leaf, wood

RNG = np.random.default_rng(7)


def tint(colour, amount=0.08, scale=6.0, seed=1, low=None, rise=None):
    """Flat paint with mottling; `low` darkens towards z = 0 over `rise` units."""
    def fn(v, n):
        col = np.repeat(S.rgb(colour)[None], len(v), 0)
        col = col * (1 + amount * S.fbm(v, scale, 3, seed))[:, None]
        if low is not None:
            col = S.mix(col, S.rgb(low), 0.6 * S.smooth01((rise - v[:, 2]) / rise))
        return col
    return fn


def painted(ob, base, kind="matte", **kw):
    opts = dict(cavity=0.5, lift=0.45, grain=0.035, blotch=0.04, edge_at=3.0, edge_range=10.0, rounds=3)
    opts.update(kw)
    return S.paint(ob, base, kind, **opts)


def lumpy(ob, amount, scale, seed=2):
    n = S.normals(ob)
    v = S.coords(ob)
    S.set_coords(ob, v + n * (amount * S.fbm(v, scale, 3, seed))[:, None])
    return ob


# ------------------------------------------------------------------ plants

def canopy(center, radii, colours=("#2e6a3a", "#57983f", "#a9d159"), blobs=16, seed=3, voxel=0.028):
    rng = np.random.default_rng(seed)
    c, r = np.array(center, float), np.array(radii, float)
    parts = [S.ball(tuple(c), tuple(r * 0.72), sub=4)]
    for _ in range(blobs):
        d = rng.normal(size=3)
        d /= np.linalg.norm(d)
        size = float(rng.uniform(0.3, 0.46) * r.min())
        parts.append(S.ball(tuple(c + d * (r - size * 0.55)), (size, size, size * 0.92), sub=3))
    ob = S.fuse(parts, voxel, smooth=3, name="canopy")
    lumpy(ob, 0.035, 11.0, seed)

    def leaves(v, n):
        t = np.clip((v[:, 2] - c[2]) / r[2] * 0.5 + 0.5 + 0.18 * n[:, 2] - 0.08 * n[:, 0], 0, 1)
        col = S.ramp(t, [(0.0, colours[0]), (0.55, colours[1]), (1.0, colours[2])])
        dab = S.fbm(v, 14.0, 2, seed + 5)
        return col * (1 + 0.2 * dab)[:, None]
    painted(ob, leaves, "foliage", cavity=0.75, lift=0.55, light="#e8f08a", edge_at=4, grain=0.05)
    return [ob]


def leaflets(ob, count, size, colours, center, radius, seed=5):
    """Many small painted leaves over a canopy, as one mesh: the dabs of a miniature painter."""
    rng = np.random.default_rng(seed)
    v, n = S.coords(ob), S.normals(ob)
    seen = np.flatnonzero((n[:, 1] < 0.35) & (n[:, 2] > -0.75))
    pick = rng.choice(seen, size=min(count, len(seen)), replace=False)
    shape = np.array([(0.0, 0.0, 0.0), (0.34, 0.26, 0.02), (0.4, 0.6, 0.0), (0.24, 0.9, -0.03),
                      (0.0, 1.14, -0.08),
                      (-0.24, 0.9, -0.03), (-0.4, 0.6, 0.0), (-0.34, 0.26, 0.02), (0.0, 0.55, 0.16)])
    verts, faces, cols = [], [], []
    ramp = np.array([S.rgb(c) for c in colours])
    for k, i in enumerate(pick):
        normal = n[i] * 0.75 + np.array([0.0, -0.5, 0.25])
        normal /= np.linalg.norm(normal)
        along = np.array([rng.uniform(-0.7, 0.7), 0.0, -1.0])
        along -= normal * along.dot(normal)
        along /= np.linalg.norm(along)
        across = np.cross(along, normal)
        s_ = size * rng.uniform(0.75, 1.2)
        root = v[i] + n[i] * size * 0.18 - along * s_ * 0.45
        verts.append(root + (np.outer(shape[:, 0], across) + np.outer(shape[:, 1], along)
                             + np.outer(shape[:, 2], normal)) * s_)
        base = 9 * k
        faces += [(base + j, base + (j + 1) % 8, base + 8) for j in range(8)]
        t = np.clip((v[i][2] - center[2]) / radius[2] * 0.5 + 0.55 + 0.2 * n[i][2] - 0.1 * n[i][0]
                    + rng.uniform(-0.16, 0.16), 0, 1) * (len(ramp) - 1)
        lo = int(min(t, len(ramp) - 1.001))
        colour = ramp[lo] * (1 - (t - lo)) + ramp[lo + 1] * (t - lo)
        shade = np.array([0.8, 0.92, 1.0, 1.08, 1.2, 1.08, 1.0, 0.92, 1.1])[:, None]
        cols.append(np.clip(colour * shade, 0, 1))
    mesh = S.obj("leaflets", np.vstack(verts), faces, smooth=False)
    S.set_colour(mesh, np.vstack(cols))
    mesh.data.materials.clear()
    mesh.data.materials.append(S.material("foliage"))
    return [mesh]


def sprinkle(ob, count, colour, size, seed=4, centre="#ffd75e"):
    """Little blossoms on the side of a canopy that faces us."""
    rng = np.random.default_rng(seed)
    v, n = S.coords(ob), S.normals(ob)
    front = np.flatnonzero(n[:, 1] < -0.25)
    out = []
    picked = []
    for i in rng.permutation(front):
        if all(np.linalg.norm(v[i] - p) > size * 2.6 for p in picked):
            picked.append(v[i])
            normal = n[i] * 0.6 + np.array([0, -0.6, 0.15])
            out += flower(tuple(v[i] + n[i] * size * 0.25), tuple(normal),
                          size * float(rng.uniform(0.8, 1.15)), colour,
                          centre, petals=5)
        if len(picked) >= count:
            break
    return out


def tree(x, height=2.4, spread=0.75, colours=("#2e6a3a", "#57983f", "#a9d159"), blossom=None, seed=3, y=0.15):
    trunk_h = height - spread * 1.35
    trunk = S.tube([(x, y, 0.0), (x + 0.04, y, trunk_h * 0.55), (x - 0.02, y, trunk_h + spread * 0.3)],
                   [spread * 0.19, spread * 0.13, spread * 0.1], sides=24, grooves=7, depth=0.14, twist=1.5)
    painted(trunk, wood("#8a5a34", 2, 50.0, seed), "matte", cavity=0.6, lift=0.5, light="#c99a68")
    out = [trunk]
    for side in (-1, 1):
        root = S.tube([(x, y - 0.05, 0.14), (x + side * spread * 0.22, y - 0.12, 0.02)],
                      [spread * 0.09, 0.02],
                      sides=10)
        painted(root, wood("#7a4e2c", 2, 50.0, seed), "matte")
        branch = S.tube([(x, y, trunk_h * 0.7), (x + side * spread * 0.45, y, trunk_h + spread * 0.25)],
                        [spread * 0.08, spread * 0.04], sides=12)
        painted(branch, wood("#8a5a34", 2, 50.0, seed), "matte")
        out += [root, branch]
    at, radii = (x, y, height - spread * 0.85), (spread, spread * 0.8, spread * 0.85)
    crown = canopy(at, radii, colours, seed=seed)
    out += crown + leaflets(crown[0], int(620 * spread), 0.11, colours, at, radii, seed=seed + 2)
    if blossom:
        out += sprinkle(crown[0], 34, blossom, 0.065, seed=seed + 1)
    return out


def bush(x, r=0.28, colours=("#2f6b34", "#58953a", "#a5cc55"), bloom=None, seed=5, y=-0.05):
    at, radii = (x, y, r * 0.55), (r * 1.35, r * 0.8, r * 0.75)
    out = canopy(at, radii, colours, blobs=11, seed=seed, voxel=0.02)
    out += leaflets(out[0], int(520 * r), 0.075, colours, at, radii, seed=seed + 1)
    if bloom:
        out += sprinkle(out[0], 9, bloom, 0.05, seed=seed + 2)
    return out


def tufts(xs, y=-0.1, size=0.14, seed=2):
    return grass([(x, y, size) for x in xs], seed=seed)


# ------------------------------------------------------------------ small things

def box(center, half, colour, power=12, kind="matte", sub=5, **kw):
    ob = S.rbox(center, half, power=power, sub=sub)
    return painted(ob, colour, kind, **kw)


def fence(x0, x1, y=0.05, height=0.5):
    out = []
    count = max(2, int(round((x1 - x0) / 0.24)) + 1)
    for x in np.linspace(x0, x1, count):
        h = height * float(RNG.uniform(0.92, 1.06))
        post = S.extrude([(-0.055, 0), (0.055, 0), (0.055, h - 0.06), (0, h), (-0.055, h - 0.06)], 0.07,
                         bevel=0.02, center=(float(x), y, 0))
        out.append(painted(post, wood("#c79a63", 2, 0.5, 3), "satin", light="#f0d0a0"))
    for z in (height * 0.32, height * 0.68):
        out.append(box(((x0 + x1) / 2, y + 0.05, z), ((x1 - x0) / 2 + 0.05, 0.025, 0.035),
                       wood("#a87a48", 0, 0.5, 4),
                       power=14))
    return out


def barrel_prop(x, r=0.2, h=0.46, y=-0.1):
    body = S.lathe([(r * 0.8, 0.0), (r, h * 0.2), (r * 1.08, h * 0.5), (r, h * 0.8), (r * 0.8, h)], sides=64,
                   center=(x, y, 0))
    painted(body, lambda v, n: wood("#a9733f", 2, 0.5, 6)(v, n) * np.where(
        np.sin(np.arctan2(v[:, 1] - y, v[:, 0] - x) * 14) > 0.92, 0.6, 1.0)[:, None], "satin",
        light="#e0ae70")
    out = [body]
    for z, k in ((h * 0.18, 1.02), (h * 0.8, 1.02)):
        hoop = S.torus((x, y, z), r * k, 0.016)
        out.append(painted(hoop, flat("#6a6470", 0.15, 20), "metal", lift=0.8))
    return out


def crate(x, z=0.0, size=0.19, fruit=None, y=-0.15):
    out = [box((x, y, z + size * 0.75), (size, size * 0.8, size * 0.75), wood("#c08a50", 0, size * 0.5, 8),
               power=16)]
    for dz in (0.1, 1.4):
        out.append(box((x, y - size * 0.82, z + size * dz), (size * 1.04, 0.012, size * 0.1),
                       wood("#8f5f34", 0, 0.5, 9), power=8))
    if fruit:
        rng = np.random.default_rng(int(abs(x) * 100))
        for i in range(14):
            fx = x + rng.uniform(-size * 0.75, size * 0.75)
            fy = y + rng.uniform(-size * 0.5, size * 0.4)
            r = size * 0.27
            ball = S.ball((fx, fy, z + size * 1.55 + rng.uniform(0, size * 0.25)), (r, r, r * 0.95), sub=3)
            out.append(painted(ball, flat(fruit, 0.18, 25, i), "gloss", cavity=0.2, lift=0.3, blotch=0.1))
    return out


def bunting(a, b, sag=0.35, flags=11, colours=("#d9493f", "#f2b63c", "#3f9e8f", "#f6e6c3", "#7a6bc4")):
    a, b = np.array(a, float), np.array(b, float)

    def at(t):
        return a + (b - a) * t - np.array([0, 0, sag]) * np.sin(math.pi * t)
    line = S.tube([tuple(at(t)) for t in np.linspace(0, 1, 9)], [0.008] * 9, sides=6, steps=48)
    out = [painted(line, "#6e4a30", "matte", cavity=0, lift=0.2)]
    for i in range(flags):
        t = (i + 0.7) / (flags + 0.4)
        p = at(t)
        flag = S.extrude([(-0.075, 0.0), (0.075, 0.0), (0.0, -0.17)], 0.015, bevel=0.005,
                         center=(p[0], p[1] - 0.01, p[2] - 0.008), rot=(0, float(RNG.uniform(-9, 9)), 0))
        out.append(painted(flag, flat(colours[i % len(colours)], 0.06, 30, i), "cloth"))
    return out


def lantern_light(x, y, z, s=1.0):
    """A small hanging lantern with its light."""
    glass = S.lathe([(0.055 * s, z - 0.09 * s), (0.085 * s, z), (0.055 * s, z + 0.09 * s)], sides=6,
                    center=(x, y, 0))
    flat_shaded(glass, 0.012 * s)

    def flame(v, n):
        d = np.hypot(v[:, 0] - x, v[:, 2] - z) / (0.11 * s)
        return S.ramp(d, [(0.0, "#fff7cc"), (0.45, "#ffd268"), (1.0, "#f08a28")])
    S.glow(glass, flame, 1.1)
    out = [glass]
    for dz, r0, r1, h in ((0.085, 0.095, 0.02, 0.08), (-0.12, 0.05, 0.075, 0.035)):
        cap = S.lathe([(r0 * s, z + dz * s), (r1 * s, z + (dz + h) * s)], sides=6, center=(x, y, 0))
        flat_shaded(cap, 0.008)
        out.append(painted(cap, flat("#453c48", 0.1, 20), "satin", lift=0.7, light="#b9aab8"))
    return out


def lamp(x, height=2.0, y=-0.02, facing=1):
    iron = flat("#4a414e", 0.14, 18, 3)
    post = S.tube([(x, y, 0.0), (x, y, height * 0.6), (x, y, height)], [0.05, 0.036, 0.03], sides=20)
    out = [painted(post, iron, "satin", lift=0.7, light="#c1b2c4")]
    base = S.lathe([(0.12, 0.0), (0.11, 0.06), (0.065, 0.1), (0.055, 0.2)], sides=24, center=(x, y, 0))
    out.append(painted(base, iron, "satin", lift=0.7, light="#c1b2c4"))
    arm = S.tube([(x, y, height - 0.04), (x + facing * 0.12, y - 0.02, height + 0.12),
                  (x + facing * 0.3, y - 0.04, height + 0.06), (x + facing * 0.33, y - 0.04, height - 0.08)],
                 [0.026, 0.022, 0.018, 0.012], sides=12)
    out.append(painted(arm, iron, "satin", lift=0.7, light="#c1b2c4"))
    knob = S.ball((x, y, height + 0.04), (0.05,) * 3, sub=3)
    out.append(painted(knob, "#d8a843", "brass", lift=0.8, light="#fff0b0"))
    return out + lantern_light(x + facing * 0.33, y - 0.04, height - 0.22)


# ------------------------------------------------------------------ buildings

def roof_slab(p0, p1, q0, q1, colour, rows=7, cols=9, lift=0.05, seed=1):
    """A shingled roof between the eave edge p0-p1 and the ridge edge q0-q1."""
    p0, p1, q0, q1 = (np.array(v, float) for v in (p0, p1, q0, q1))
    across = p1 - p0
    up = q0 - p0
    out_ = np.cross(across, up)
    out_ /= np.linalg.norm(out_)
    if out_[1] > 0 or (abs(out_[1]) < 1e-3 and out_[2] < 0):
        out_ = -out_

    def saw(u, v):
        row = v * rows
        shift = 0.5 * (np.floor(row) % 2)
        scallop = 0.32 * np.abs(np.sin(math.pi * (u * cols + shift)))
        return np.modf(row + scallop)[0], np.floor(row + scallop), np.floor(u * cols + shift)

    def surface(u, v):
        base = (p0 + np.outer(u, p1 - p0)) * (1 - v)[:, None] + (q0 + np.outer(u, q1 - q0)) * v[:, None]
        step = saw(u, v)[0]
        base = base + np.outer(lift * (1 - step), out_)
        base[:, 2] += 0.07 * (np.abs(u - 0.5) * 2) ** 3 * (1 - v)          # eaves tip up at the ends
        return base[:, 0], base[:, 1], base[:, 2]
    nu, nv = cols * 22, rows * 16
    ob = S.sheet(surface, nu, nv)
    u = np.tile(np.linspace(0, 1, nu), nv)
    v = np.repeat(np.linspace(0, 1, nv), nu)
    step, row, col = saw(u, v)
    shade = np.modf(np.abs(np.sin(row * 12.9898 + col * 78.233 + seed) * 43758.5453))[0]
    cols_ = S.mix(np.repeat(S.rgb(colour[0])[None], len(u), 0), S.rgb(colour[1]), shade)
    cols_ = S.mix(cols_, S.rgb(colour[2]), 0.55 * S.smooth01((0.35 - step) / 0.3))
    cols_ = cols_ * (1 - 0.32 * S.smooth01((step - 0.8) / 0.18))[:, None]
    gap = S.smooth01((np.abs(np.modf(u * cols + 0.5 * (row % 2))[0] - 0.5) - 0.43) / 0.05)
    cols_ = cols_ * (1 - 0.2 * gap)[:, None]
    S.set_colour(ob, np.clip(cols_, 0, 1))
    ob.data.materials.clear()
    ob.data.materials.append(S.material("satin"))
    return ob


def beam(a, b, r, colour="#6b4428"):
    t = S.tube([tuple(a), tuple(b)], [r, r], sides=12, steps=6)
    return painted(t, wood(colour, 2 if abs(b[2] - a[2]) > abs(b[0] - a[0]) else 0, 50.0, 4), "satin",
                   light="#b98a5c")


def stones(x0, x1, y, z=0.07, seed=6):
    rng = np.random.default_rng(seed)
    out, x = [], x0
    while x < x1:
        w = float(rng.uniform(0.09, 0.16))
        s = S.ball((x + w, y, z * float(rng.uniform(0.85, 1.1))), (w, 0.09, z * 1.05), sub=3)
        lumpy(s, 0.012, 9.0, int(x * 100) % 50)
        out.append(painted(s, flat(("#b0a49a", "#9d9290", "#c2b4a2")[rng.integers(3)], 0.12, 15, seed),
                           "matte",
                           lift=0.6))
        x += w * 1.85
    return out


def window(x, y, z, w=0.3, h=0.34, glass="#ffd77a", frame="#7a4e2e", box_colour=None, arched=False):
    def outline(a, b):
        if not arched:
            return [(-a, -b), (a, -b), (a, b), (-a, b)]
        arc = [(a * math.cos(t), b - a + a * math.sin(t)) for t in np.linspace(0, math.pi, 14)]
        return [(-a, -b), (a, -b)] + arc
    out = []
    rim = S.extrude(outline(w / 2 + 0.05, h / 2 + 0.05), 0.07, bevel=0.022, center=(x, y, z))
    out.append(painted(rim, wood(frame, 2, 0.5, 2), "satin", light="#bf9060"))
    pane = S.extrude(outline(w / 2, h / 2), 0.012, center=(x, y - 0.042, z))
    mod = pane.modifiers.new("d", "SUBSURF")
    mod.levels = mod.render_levels = 4
    mod.subdivision_type = "SIMPLE"
    S._apply(pane)

    def light(v, n):
        d = np.hypot((v[:, 0] - x) / (w * 0.75), (v[:, 2] - z + h * 0.12) / (h * 0.75))
        col = S.ramp(d, [(0.0, "#fff2bb"), (0.5, glass), (1.0, "#c9702e")])
        shine = np.exp(-(((v[:, 0] - x) + (v[:, 2] - z) * 0.8 + w * 0.12) / (w * 0.09)) ** 2)
        return S.mix(col, S.rgb("#fffbe4"), 0.55 * shine)
    S.glow(pane, light, 0.92)
    out.append(pane)
    for a, b in (((0, -h / 2), (0, h / 2)), ((-w / 2, 0), (w / 2, 0))):
        out.append(beam((x + a[0], y - 0.05, z + a[1]), (x + b[0], y - 0.05, z + b[1]), 0.016, frame))
    sill = box((x, y - 0.07, z - h / 2 - 0.05), (w / 2 + 0.08, 0.07, 0.024), wood("#a5744a", 0, 0.5, 5),
               power=10)
    out.append(sill)
    if box_colour:
        out.append(box((x, y - 0.14, z - h / 2 - 0.13), (w / 2 + 0.05, 0.075, 0.06),
                       tint(box_colour, 0.1, 14),
                       power=8, kind="satin"))
        rng = np.random.default_rng(int(x * 97) % 1000)
        for i, dx in enumerate(np.linspace(-w / 2, w / 2, 6)):
            leafy = S.ball((x + dx, y - 0.15, z - h / 2 - 0.06), (0.055, 0.05, 0.05), sub=3)
            lumpy(leafy, 0.015, 30.0, i)
            out.append(painted(leafy, flat("#5e9a3c", 0.25, 30, i), "foliage"))
            colour = ("#f2637e", "#ffd24a", "#f7f0e0", "#c77be0")[int(rng.integers(4))]
            out += flower((x + dx + float(rng.uniform(-0.02, 0.02)), y - 0.21, z - h / 2 - 0.03
                           + float(rng.uniform(-0.01, 0.04))), (0, -1, 0.25), 0.045, colour, petals=5)
    return out


def door(x, y, w=0.46, h=0.9, colour="#8a5a30", stone=True):
    a = w / 2
    arc = [(a * math.cos(t), h - a + a * math.sin(t)) for t in np.linspace(0, math.pi, 18)]
    leaf_ = S.extrude([(-a, 0.0), (a, 0.0)] + arc, 0.07, bevel=0.02, center=(x, y - 0.02, 0.02))
    mod = leaf_.modifiers.new("d", "SUBSURF")
    mod.levels = mod.render_levels = 4
    mod.subdivision_type = "SIMPLE"
    S._apply(leaf_)

    def planks(v, n):
        col = wood(colour, 2, 0.11, 12)(v - (x, 0, 0), n)
        return col
    out = [painted(leaf_, planks, "satin", light="#d29a62")]
    ring = [(x + (a + 0.035) * math.cos(t), y - 0.06, h - a + 0.02 + (a + 0.035) * math.sin(t))
            for t in np.linspace(0, math.pi, 18)]
    ring = [(x + a + 0.035, y - 0.06, 0.02)] + ring + [(x - a - 0.035, y - 0.06, 0.02)]
    arch = S.tube(ring, [0.05] * len(ring), sides=12, steps=80)
    lumpy(arch, 0.008, 14.0, 3)
    out.append(painted(arch, tint("#c9b59a" if stone else "#7a4e2e", 0.14, 11, 7), "matte", lift=0.6))
    knob = S.ball((x + a * 0.55, y - 0.08, h * 0.42), (0.038,) * 3, sub=3)
    out.append(painted(knob, "#e2ae45", "brass", lift=0.8, light="#fff0b0"))
    for z in (h * 0.22, h * 0.66):
        strap = box((x - a * 0.35, y - 0.062, z), (a * 0.62, 0.012, 0.022), flat("#4b434c", 0.1, 20), power=8,
                    kind="satin", lift=0.7)
        out.append(strap)
    step = box((x, y - 0.14, 0.035), (a + 0.12, 0.13, 0.035), tint("#b6a898", 0.12, 10, 3), power=8)
    return out + [step]


def chimney(x, y, z0, z1, w=0.15):
    def brick(v, n):
        row = np.floor(v[:, 2] / 0.075)
        k = np.floor(v[:, 0] / 0.13 + 0.5 * (row % 2))
        shade = np.modf(np.abs(np.sin(row * 12.99 + k * 78.2) * 437.5))[0]
        col = S.mix(np.repeat(S.rgb("#a9503c")[None], len(v), 0), S.rgb("#c97350"), shade)
        mortar = (np.abs(np.modf(v[:, 2] / 0.075)[0] - 0.5) > 0.4) | (np.abs(np.modf(v[:,
            0] / 0.13 + 0.5 * (row % 2))[0]
                                                                              - 0.5) > 0.44)
        return np.where(mortar[:, None], S.rgb("#d9b79a"), col)
    shaft = box((x, y, (z0 + z1) / 2), (w, w * 0.9, (z1 - z0) / 2), brick, power=16, sub=6, cavity=0.3)
    cap = box((x, y, z1 + 0.035), (w * 1.25, w * 1.15, 0.045), tint("#8c7a72", 0.1, 15), power=8)
    pot = S.lathe([(0.055, z1 + 0.06), (0.048, z1 + 0.17), (0.062, z1 + 0.19)], sides=24, center=(x, y, 0))
    return [shaft, cap, painted(pot, flat("#b8603c", 0.15, 20), "matte")]


def walls(x, w, h, colour, depth=0.5, y=0.45, shade="#b08a6a"):
    """The body of a house; its front face is at y - depth."""
    ob = S.rbox((x, y, h / 2), (w / 2, depth, h / 2), power=18, sub=6)
    return painted(ob, tint(colour, 0.07, 3.5, 11, low=shade, rise=h * 0.3), "matte", cavity=0.2, lift=0.25,
                   grain=0.045, blotch=0.06)


def cottage(x, w=2.2, h=1.45, roof=0.95, wall="#f2ddb4", tiles=("#c4463a", "#e06a48", "#f29a62"),
            front_gable=False, timber=True, box_colour="#8c5432", door_at=-0.45, door_colour="#8a5a30",
            chimney_at=0.62, seed=1):
    face_y = -0.05
    out = [walls(x, w, h, wall, depth=0.45, y=face_y + 0.45)]
    over = 0.2
    if front_gable:
        gable = S.extrude([(-w / 2 + 0.03, 0.0), (w / 2 - 0.03, 0.0), (0.0, roof * 0.93)], 0.2,
                          center=(x, face_y + 0.11, h - 0.02))
        out.append(painted(gable, tint(wall, 0.07, 3.5, 12), "matte", cavity=0.2, lift=0.25))
        for s in (-1, 1):
            eave = (x + s * (w / 2 + over), face_y - 0.22, h - 0.14)
            ridge = (x, face_y - 0.22, h + roof + 0.05)
            back_e, back_r = (eave[0], face_y + 0.8, eave[2]), (ridge[0], face_y + 0.8, ridge[2])
            slab = roof_slab(eave, back_e, ridge, back_r, tiles, rows=8, cols=6, seed=seed)
            out.append(slab)
            out.append(beam((eave[0], face_y - 0.23, eave[2]), (x, face_y - 0.23, ridge[2]), 0.065,
                            "#7c4c2c"))
        out.append(beam((x, face_y - 0.04, h), (x, face_y - 0.04, h + roof * 0.82), 0.035))
        out += window(x, face_y - 0.06, h + roof * 0.3, 0.24, 0.26, arched=True)
        finial = S.ball((x, face_y - 0.23, h + roof + 0.1), (0.075, 0.075, 0.09), sub=3)
        out.append(painted(finial, "#e2ae45", "brass", lift=0.8, light="#fff0b0"))
    else:
        e0, e1 = (x - w / 2 - over, face_y - 0.3, h - 0.1), (x + w / 2 + over, face_y - 0.3, h - 0.1)
        r0, r1 = (x - w / 2 - 0.02, face_y + 0.55, h + roof), (x + w / 2 + 0.02, face_y + 0.55, h + roof)
        out.append(roof_slab(e0, e1, r0, r1, tiles, rows=7, cols=int(w * 5), lift=0.06, seed=seed))
        ridge = S.tube([(r0[0] - 0.06, r0[1], r0[2] + 0.02), (x, r0[1], r0[2] - 0.03),
                        (r1[0] + 0.06, r1[1], r1[2] + 0.02)],
                       [0.075, 0.068, 0.075], sides=16)
        out.append(painted(ridge, flat(tiles[0], 0.15, 12, seed), "satin", lift=0.5))
        for e, r in ((e0, r0), (e1, r1)):
            out.append(beam((e[0], e[1], e[2] + 0.02), (r[0], r[1], r[2] + 0.03), 0.06, "#7c4c2c"))
        out.append(beam((e0[0] + 0.02, e0[1] + 0.03, e0[2] - 0.035), (e1[0] - 0.02, e1[1] + 0.03,
            e1[2] - 0.035),
                        0.045, "#7c4c2c"))
    if chimney_at:
        cx = x + chimney_at * w / 2
        out += chimney(cx, face_y + 0.42, h + 0.2, h + roof + (0.3 if not front_gable else 0.05))
    if timber:
        for dx in (-w / 2 + 0.05, w / 2 - 0.05):
            out.append(beam((x + dx, face_y - 0.015, 0.1), (x + dx, face_y - 0.015, h - 0.06), 0.052))
        out.append(beam((x - w / 2 + 0.05, face_y - 0.015, h - 0.12), (x + w / 2 - 0.05, face_y - 0.015,
            h - 0.12),
                        0.045))
    out += door(x + door_at * w / 2, face_y - 0.02, 0.48, 0.92, door_colour)
    free = x - door_at * w / 2 * 0.75
    out += window(free, face_y - 0.02, h * 0.52, 0.42, 0.4, box_colour=box_colour)
    if w > 2.5:
        out += window(x - door_at * w / 2 * 0.05, face_y - 0.02, h * 0.55, 0.26, 0.36, arched=True)
    out += lantern_light(x + door_at * w / 2 + 0.36, face_y - 0.1, 0.78, 0.8)
    out.append(beam((x + door_at * w / 2 + 0.36, face_y, 0.9), (x + door_at * w / 2 + 0.36, face_y - 0.1,
        0.88), 0.012,
                    "#453c48"))
    out += stones(x - w / 2 - 0.02, x + door_at * w / 2 - 0.34, face_y - 0.03, seed=seed)
    out += stones(x + door_at * w / 2 + 0.3, x + w / 2 - 0.05, face_y - 0.03, seed=seed + 1)
    return out


def ivy(x0, z0, z1, y=-0.09, seed=8):
    rng = np.random.default_rng(seed)
    out = []
    path = [(x0 + 0.1 * math.sin(k * 1.9), y, z0 + (z1 - z0) * k / 7) for k in range(8)]
    stem = S.tube(path, [0.018] * 6 + [0.012, 0.006], sides=8)
    out.append(painted(stem, "#6b5a30", "matte"))
    for p in path:
        for _ in range(5):
            c = np.array(p) + (rng.uniform(-0.13, 0.13), -0.02, rng.uniform(-0.1, 0.1))
            a = rng.uniform(0, 2 * math.pi)
            tip = c + (0.11 * math.cos(a), -0.03, 0.11 * math.sin(a))
            out.append(leaf(tuple(c), tuple(tip), 0.045, 0.01))
    return out


def stall(x, w=2.0, stripes=("#d8483e", "#fbf0d4")):
    out = []
    for dx in (-w / 2, w / 2):
        out.append(beam((x + dx, -0.25, 0), (x + dx, -0.25, 1.62), 0.05, "#8a5a32"))
        out.append(beam((x + dx, 0.45, 0), (x + dx, 0.45, 1.9), 0.05, "#8a5a32"))
    out.append(box((x, -0.02, 0.33), (w / 2 - 0.02, 0.3, 0.33), wood("#b57e48", 2, 0.16, 13), power=18,
                   sub=6))
    out.append(box((x, -0.06, 0.69), (w / 2 + 0.09, 0.38, 0.04), wood("#d9a667", 0, 0.5, 14), power=12,
                   kind="satin"))
    cloth = box((x, -0.335, 0.34), (w * 0.2, 0.01, 0.25), tint("#f2e2bd", 0.08, 8, 2), power=6, kind="cloth")
    out.append(cloth)
    mark = S.extrude([(0.1 * math.cos(a) * (1 if i % 2 == 0 else 0.5), 0.1 * math.sin(a)
                       * (1 if i % 2 == 0 else 0.5))
                      for i, a in enumerate(np.linspace(math.pi / 2, 2.5 * math.pi, 13)[:-1])], 0.02,
                     bevel=0.006, center=(x, -0.355, 0.35))
    out.append(painted(mark, "#d8483e", "satin"))
    # the awning, striped and scalloped
    n_stripes = 9

    def surface(u, v):
        px = x + (u - 0.5) * (w + 0.36)
        py = 0.5 - 0.98 * v
        pz = 1.98 - 0.42 * v - 0.06 * np.sin(math.pi * v) + 0.015 * np.cos(u * math.pi * 2 * n_stripes) * v
        return px, py, pz

    def valance(u, v):
        px, py, pz = surface(u, np.ones_like(u))
        drop = 0.1 + 0.075 * np.abs(np.sin(u * math.pi * n_stripes))
        return px, py - 0.005, pz - drop * v
    for fn, nv in ((surface, 24), (valance, 12)):
        ob = S.sheet(fn, n_stripes * 20, nv)
        u = np.tile(np.linspace(0, 1, n_stripes * 20), nv)
        band = (np.floor(np.clip(u * n_stripes, 0, n_stripes - 1e-3)) % 2 == 0)
        col = np.where(band[:, None], S.rgb(stripes[0]), S.rgb(stripes[1]))
        S.set_colour(ob, col * (1 + 0.04 * S.fbm(S.coords(ob), 9.0, 2, 3))[:, None])
        ob.data.materials.clear()
        ob.data.materials.append(S.material("cloth"))
        out.append(ob)
    out += crate(x - w * 0.3, 0.73, 0.16, "#e8413a", y=-0.14)
    out += crate(x + w * 0.02, 0.73, 0.16, "#f6a12c", y=-0.12)
    out += crate(x + w * 0.32, 0.73, 0.16, "#8fbf3a", y=-0.14)
    for i, dx in enumerate((-w * 0.22, w * 0.18)):
        string = beam((x + dx, -0.3, 1.55), (x + dx, -0.3, 1.38), 0.006, "#6e4a30")
        cheese = S.ball((x + dx, -0.3, 1.3), (0.085, 0.07, 0.11 if i else 0.085), sub=3)
        out += [string, painted(cheese, flat(("#f0c14b", "#c98a58")[i], 0.15, 20, i), "satin")]
    return out + barrel_prop(x + w / 2 + 0.33) + crate(x - w / 2 - 0.34, 0.0, 0.2, "#c8456a")


def mushroom_house(x, seed=9):
    y = 0.4
    stem = S.lathe([(0.82, 0.0), (0.74, 0.18), (0.66, 0.7), (0.68, 1.15), (0.78, 1.55)], sides=128,
                   center=(x, y, 0),
                   wobble=lambda t, i, r, z: (r * (1 + 0.025 * np.sin(5 * t + i)), z))
    painted(stem, tint("#f3e6c8", 0.07, 4.0, 4, low="#c7a77e", rise=0.5), "matte", cavity=0.2, lift=0.25)
    gills = S.lathe([(0.7, 1.55), (1.1, 1.42), (1.42, 1.45)], sides=256, center=(x, y, 0))
    painted(gills, lambda v, n: np.where((np.sin(np.arctan2(v[:, 1] - y, v[:, 0] - x) * 70) > 0)[:, None],
                                         S.rgb("#eccfa6"), S.rgb("#c29872")), "satin", cavity=0.2, lift=0.2)
    profile = [(1.42, 1.44), (1.52, 1.56), (1.47, 1.74), (1.26, 2.02), (0.98, 2.28), (0.64, 2.48),
               (0.3, 2.59),
               (0.02, 2.62)]
    path = S._spline(np.array([(r, 0.0, z) for r, z in profile]), 90)[0]
    cap = S.lathe([(max(r, 0.005), z) for r, _, z in path], sides=300, center=(x, y, 0),
                  wobble=lambda t, i, r, z: (r * (1 + 0.018 * np.sin(4 * t + 1)),
                                             z + 0.03 * np.sin(3 * t) * (r > 1.0)))
    spots = [(-1.75, 2.0, 0.23), (-0.75, 1.72, 0.15), (-2.45, 1.68, 0.17), (-1.1, 2.35, 0.14),
             (-2.3, 2.3, 0.1),
             (-0.15, 2.1, 0.19), (-1.45, 1.62, 0.09), (-2.95, 2.05, 0.15), (-1.7, 2.53, 0.1),
             (-0.5, 2.45, 0.08)]

    def red(v, n):
        col = S.ramp(v[:, 2], [(1.45, "#98241b"), (1.9, "#cc3a2d"), (2.6, "#e8613f")])
        col = col * (1 + 0.09 * S.fbm(v, 5.0, 3, seed))[:, None]
        zs = [p[1] for p in profile]
        rs = [p[0] for p in profile]
        for a, z, size in spots:
            r = np.interp(z, zs, rs)
            centre = np.array([x + r * math.cos(a), y + r * math.sin(a), z])
            d = np.linalg.norm(v - centre, axis=1) * (1 + 0.12 * S.fbm(v, 9.0, 2, seed + 1))
            col = S.mix(col, S.rgb("#f6e3bd"), S.smooth01((size - d) / 0.02))
        return S.mix(col, S.rgb("#eab088"), 0.6 * S.smooth01((1.55 - v[:, 2]) / 0.06))
    painted(cap, red, "satin", cavity=0.3, lift=0.35, rounds=3)
    out = [stem, gills, cap]
    out += door(x - 0.2, y - 0.72, 0.44, 0.84, "#4f8a72", stone=False)
    out += window(x + 0.35, y - 0.64, 0.82, 0.26, 0.3, arched=True, box_colour="#8c5432")
    out += chimney(x + 0.72, y + 0.05, 1.9, 2.55, 0.11)
    out += lantern_light(x - 0.62, y - 0.72, 0.82, 0.8)
    out.append(beam((x - 0.62, y - 0.62, 0.95), (x - 0.62, y - 0.72, 0.93), 0.012, "#453c48"))
    out += bush(x - 0.93, 0.2, bloom="#ffd24a", seed=seed + 2, y=-0.2) + bush(x + 0.82, 0.24, bloom="#f7f0e0",
                                                                             seed=seed + 3, y=-0.15)
    return out


def well(x):
    ring = S.lathe([(0.42, 0.0), (0.45, 0.1), (0.43, 0.46), (0.45, 0.5), (0.36, 0.53), (0.33, 0.48),
                    (0.33, 0.3)],
                   sides=160, center=(x, 0.1, 0))

    def stonework(v, n):
        row = np.floor(v[:, 2] / 0.12)
        a = np.arctan2(v[:, 1] - 0.1, v[:, 0] - x) * 7 + 0.5 * (row % 2)
        shade = np.modf(np.abs(np.sin(row * 12.99 + np.floor(a) * 78.2) * 437.5))[0]
        col = S.mix(np.repeat(S.rgb("#9e938d")[None], len(v), 0), S.rgb("#c3b5a4"), shade)
        joint = (np.abs(np.modf(v[:, 2] / 0.12)[0] - 0.5) > 0.42) | (np.abs(np.modf(a)[0] - 0.5) > 0.45)
        return np.where(joint[:, None], S.rgb("#6f625c"), col)
    out = [painted(ring, stonework, "matte", cavity=0.3, lift=0.55)]
    for s in (-1, 1):
        out.append(beam((x + s * 0.4, 0.1, 0.4), (x + s * 0.4, 0.1, 1.34), 0.045, "#7c4c2c"))
    out.append(beam((x - 0.4, 0.1, 1.08), (x + 0.4, 0.1, 1.08), 0.03, "#a5744a"))
    rope = beam((x + 0.06, 0.08, 1.08), (x + 0.06, 0.08, 0.74), 0.008, "#c9a66b")
    pail = S.lathe([(0.07, 0.6), (0.095, 0.62), (0.11, 0.76), (0.095, 0.77)], sides=24,
                   center=(x + 0.06, 0.08, 0))
    out += [rope, painted(pail, wood("#a9733f", 2, 0.5, 6), "satin")]
    for s in (-1, 1):
        e0, e1 = (x + s * 0.66, -0.28, 1.28), (x + s * 0.66, 0.5, 1.28)
        r0, r1 = (x, -0.28, 1.7), (x, 0.5, 1.7)
        out.append(roof_slab(e0, e1, r0, r1, ("#3f7f78", "#55a196", "#86c9b8"), rows=5, cols=4, seed=s + 5))
        out.append(beam((x + s * 0.66, -0.29, 1.28), (x, -0.29, 1.7), 0.04, "#7c4c2c"))
    return out


# ------------------------------------------------------------------ far away: islands and a windmill

def island(x, z, r, depth, y=0.0, seed=1, trees=3, house=False, flowers=True):
    """A floating meadow: a grassy top at height z on a rocky root."""
    rng = np.random.default_rng(seed)
    top = S.lathe([(0.02, -0.16), (r * 0.8, -0.14), (r * 1.02, -0.04), (r, 0.06), (r * 0.82, 0.12),
                   (r * 0.4, 0.17),
                   (0.02, 0.19)], sides=96, squash=(1.0, 0.55),
                  wobble=lambda t, i, rr, zz: (rr
                      * (1 + 0.07 * np.sin(3 * t + seed) + 0.04 * np.sin(7 * t)), zz))
    S.shift(top, x, y, z)
    lumpy(top, 0.03, 5.0, seed)
    painted(top, lambda v, n: S.ramp(v[:, 2] - z, [(-0.12, "#4a7a33"), (0.05, "#6ca83f"), (0.2, "#a7d65a")])
            * (1 + 0.14 * S.fbm(v, 5.0, 3, seed))[:, None], "foliage", cavity=0.4, lift=0.3)
    rock = S.lathe([(r * 0.96, -0.08), (r * 0.82, -depth * 0.28), (r * 0.55, -depth * 0.55),
                    (r * 0.36, -depth * 0.68),
                    (r * 0.18, -depth * 0.9), (0.03, -depth)], sides=72, squash=(1.0, 0.55),
                   wobble=lambda t, i, rr, zz: (rr * (1 + 0.16 * np.sin(5 * t + i * 1.7 + seed) * (i > 0)),
                                                zz))
    S.shift(rock, x, y, z)
    mod = rock.modifiers.new("r", "REMESH")
    mod.mode, mod.voxel_size = "VOXEL", 0.035
    S._apply(rock)
    lumpy(rock, 0.07, 3.6, seed + 1)

    def earth(v, n):
        t = np.clip((z - v[:, 2]) / depth, 0, 1)
        col = S.ramp(t, [(0.0, "#b07b4c"), (0.35, "#8d6a55"), (1.0, "#6a5a6a")])
        strata = np.sin(v[:, 2] * 17 + 2.5 * S.fbm(v, 2.0, 2, seed))
        return col * (1 + 0.13 * strata + 0.12 * S.fbm(v, 6.0, 3, seed + 2))[:, None]
    painted(rock, earth, "matte", cavity=0.7, lift=0.6, light="#d9b38a", edge_at=4)
    flat_shaded(rock)
    out = [top, rock]
    for i in range(int(r * 9)):                                   # grass hanging over the edge
        a = rng.uniform(math.pi * 1.02, math.pi * 1.98)
        px, py = x + r * 0.98 * math.cos(a), y + r * 0.98 * 0.55 * math.sin(a)
        drip = S.tube([(px, py, z + 0.02), (px + rng.uniform(-0.04, 0.04), py - 0.02,
                                            z - rng.uniform(0.1, 0.34))],
                      [0.055, 0.008], sides=8, flat=0.5)
        out.append(painted(drip, flat("#5d9438", 0.2, 8, i), "foliage", cavity=0.1))
    used = []
    for i in range(trees):
        tx = x + (i - (trees - 1) / 2) * r * 1.3 / max(trees, 1) + rng.uniform(-0.12, 0.12)
        used.append(tx)
        h = rng.uniform(0.55, 0.95)
        out += _small_tree(tx, y + rng.uniform(-0.05, 0.2), z + 0.13, h, seed + i)
    if house:
        out += _small_house(x + r * 0.45, y - 0.05, z + 0.14, seed)
    if flowers:
        for i in range(int(r * 14)):
            a, k = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0, 1))
            p = (x + r * 0.85 * k * math.cos(a), y + r * 0.45 * k * math.sin(a), z + 0.18 - 0.09 * k * k)
            dot = S.ball(p, (0.035, 0.035, 0.028), sub=2)
            out.append(painted(dot, ("#f7f0e0", "#ffd24a", "#f2788c")[i % 3], "matte", cavity=0, lift=0.2))
    return out


def _small_tree(x, y, z, h, seed):
    trunk = S.tube([(x, y, z), (x, y, z + h * 0.45)], [0.05, 0.035], sides=10)
    painted(trunk, "#8a5a34", "matte")
    palettes = [("#2e6a3a", "#57983f", "#a9d159"), ("#3c7a46", "#69ab4c", "#c3dc6a"),
                ("#b85a7a", "#e688a2", "#ffc4cf")]
    crown = canopy((x, y, z + h * 0.66), (h * 0.34, h * 0.3, h * 0.36), palettes[seed % 3], blobs=8,
                   seed=seed,
                   voxel=0.035)
    return [trunk] + crown


def _small_house(x, y, z, seed):
    body = box((x, y, z + 0.16), (0.2, 0.16, 0.17), tint("#f2ddb4", 0.08, 8, seed), power=14, sub=4)
    roof = S.lathe([(0.33, z + 0.3), (0.19, z + 0.47), (0.02, z + 0.62)], sides=4, center=(x, y, 0))
    S.turn(roof, 45, "Z", (x, y, 0))
    flat_shaded(roof, 0.02)
    painted(roof, flat("#c4533f", 0.15, 8, seed), "satin")
    door_ = box((x - 0.04, y - 0.165, z + 0.1), (0.05, 0.01, 0.1), "#7a4a28", power=6, sub=3)
    win = box((x + 0.1, y - 0.165, z + 0.19), (0.045, 0.01, 0.045), "#ffd77a", power=6, sub=3)
    return [body, roof, door_, win]


def windmill(x, z, y=0.0, turn=18.0):
    tower = S.lathe([(0.46, 0.0), (0.43, 0.15), (0.34, 0.85), (0.27, 1.45), (0.29, 1.52)], sides=96,
                    center=(x, y, z))

    def masonry(v, n):
        row = np.floor((v[:, 2] - z) / 0.11)
        a = np.arctan2(v[:, 1] - y, v[:, 0] - x) * 8 + 0.5 * (row % 2)
        shade = np.modf(np.abs(np.sin(row * 12.99 + np.floor(a) * 78.2) * 437.5))[0]
        return S.mix(np.repeat(S.rgb("#e7d3b0")[None], len(v), 0), S.rgb("#f6e8cc"), shade) \
            * (1 - 0.1 * ((np.abs(np.modf((v[:, 2] - z) / 0.11)[0] - 0.5) > 0.42)))[:, None]
    out = [painted(tower, masonry, "matte", cavity=0.3, lift=0.4)]
    roof = S.lathe([(0.4, 1.47), (0.34, 1.62), (0.2, 1.86), (0.08, 2.02), (0.01, 2.14)], sides=64,
                   center=(x, y, z))
    out.append(painted(roof, lambda v, n: S.ramp(v[:, 2] - z, [(1.45, "#9c3328"), (1.8, "#c94a36"),
        (2.1, "#e8714a")])
                       * (1 - 0.14 * (np.sin((v[:, 2] - z) * 55) > 0.6))[:, None], "satin"))
    d = box((x, y - 0.43, z + 0.19), (0.11, 0.04, 0.19), wood("#8a5a30", 2, 0.07, 2), power=5, sub=4)
    out.append(d)
    for px, pz, yy in ((0.0, 0.72, 0.35), (-0.08, 1.12, 0.3)):
        out += window(x + px, y - yy - 0.02, z + pz, 0.13, 0.15, arched=True)
    hub = Vector((x, y - 0.46, z + 1.42))
    for k in range(4):
        spin = math.radians(turn + 90 * k)
        place = Matrix.Translation(hub) @ Matrix.Rotation(spin, 4, "Y")
        spar = beam((0, -0.02, 0.08), (0, -0.02, 1.12), 0.026, "#8a5a32")
        sail = S.extrude([(0.02, 0.24), (0.27, 0.3), (0.31, 1.1), (0.02, 1.1)], 0.02, bevel=0.006)
        mod = sail.modifiers.new("d", "SUBSURF")
        mod.levels = mod.render_levels = 4
        mod.subdivision_type = "SIMPLE"
        S._apply(sail)

        def canvas(v, n):
            col = np.repeat(S.rgb("#f4e7c8")[None], len(v), 0)
            lattice = (np.abs(np.modf(v[:, 2] / 0.17)[0] - 0.5) > 0.43) | (np.abs(np.modf(v[:,
                0] / 0.11 + 0.3)[0] - 0.5)
                                                                           > 0.43)
            return np.where(lattice[:, None], S.rgb("#a8774a"), col)
        painted(sail, canvas, "cloth", cavity=0.2, lift=0.3)
        for o in (spar, sail):
            S.move(o, place)
            out.append(o)
    nose = S.ball(tuple(hub + Vector((0, -0.05, 0))), (0.085, 0.07, 0.085), sub=4)
    out.append(painted(nose, "#c94a36", "satin", lift=0.6))
    return out


def ridge(y, depth, heights, fields, hedge, seed=1, x0=-0.8, x1=20.8, foot=-1.0):
    """Rolling country as one sheet: the crest follows noise and the slope falls forwards below the frame.

    Returns ground(x, v) -> (y, z) of the point v of the way down from the crest, for placing things on it."""
    def crest(x):
        x = np.atleast_1d(np.asarray(x, float))
        wave = S.fbm(np.stack([x, 0 * x, 0 * x], 1), 0.42, 2, seed)
        return heights[0] + (heights[1] - heights[0]) * np.clip(0.5 + 0.85 * wave, 0, 1)

    def surface(u, v):
        x = x0 + u * (x1 - x0)
        a = v * math.pi / 2
        roll = 0.07 * S.fbm(np.stack([x, v * 3, 0 * x], 1), 1.3, 3, seed + 2) * np.sin(math.pi * v)
        return x, y - depth * np.sin(a), foot + (crest(x) - foot) * np.cos(a) + roll

    sheet = S.sheet(surface, 900, 90, flip=True)
    rng = np.random.default_rng(seed)
    spots = np.stack([rng.uniform(x0, x1, 150), rng.uniform(foot, heights[1], 150) * 2.6], 1)
    tones = np.array([S.rgb(c) for c in fields])[rng.integers(len(fields), size=len(spots))]
    ploughed = rng.random(len(spots)) < 0.35
    tree = cKDTree(spots)

    def meadow(v, n):
        warp = np.stack([S.fbm(v, 1.6, 3, seed + 4), S.fbm(v, 1.6, 3, seed + 5)], 1)
        at = np.stack([v[:, 0], v[:, 2] * 2.6], 1) + 0.3 * warp
        dist, near = tree.query(at, k=2)
        col = tones[near[:, 0]] * (1 + 0.1 * S.fbm(v, 2.4, 3, seed))[:, None]
        furrow = ploughed[near[:, 0]] & (np.sin((v[:, 0] * 1.1 + v[:, 2] * 3.0 + near[:, 0]) * 11) > 0.45)
        col = S.mix(col, col * 1.13, furrow.astype(float))
        col = S.mix(col, S.rgb(hedge), 0.55 * S.smooth01(1 - (dist[:, 1] - dist[:, 0]) / 0.09))
        below = crest(v[:, 0]) - v[:, 2]
        return S.mix(col, S.rgb("#e4ee9c"), 0.3 * S.smooth01(1 - below / 0.16))
    painted(sheet, meadow, "foliage", cavity=0, lift=0, grain=0.025, blotch=0.02)

    def ground(x, v):
        a = v * math.pi / 2
        return float(y - depth * math.sin(a)), float(foot + (crest(x)[0] - foot) * math.cos(a))
    return ground
