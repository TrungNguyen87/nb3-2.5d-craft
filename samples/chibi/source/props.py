"""Six props on one sheet: samples/props/sheet.png (1400x900 on white).

    python samples/chibi/source/props.py [--samples 96] [--work DIR] [--only chest,plant] [--out DIR]

Each prop is rendered by itself with the same camera, then set on the sheet in a
3 x 2 grid, so they stand well apart and can be cut out one by one.
Needs Blender as a Python module (pip install bpy); only the sample art uses it.
"""
import argparse
import math
from pathlib import Path

import bpy                                  # first: it brings mathutils
import numpy as np
from mathutils import Matrix, Vector

import sculpt as S
import studio

HERE = Path(__file__).resolve().parent
CELL = (466, 450)
ORDER = ("potion", "lantern", "stool", "chest", "plant", "signpost")


def flat(colour, amount=0.06, scale=12.0, seed=1):
    def fn(v, n):
        col = np.repeat(S.rgb(colour)[None], len(v), 0)
        return col * (1 + amount * S.fbm(v, scale, 3, seed))[:, None]
    return fn


def wood(colour="#9a6433", along=0, board=0.09, seed=5):
    """Planks with grain running along one axis; seams every `board` units across."""
    other = {0: 2, 1: 2, 2: 0}[along]

    def fn(v, n):
        col = np.repeat(S.rgb(colour)[None], len(v), 0)
        k = np.floor(v[:, other] / board + 0.5)
        stretch = v.copy()
        stretch[:, along] *= 0.18
        grain = np.sin(v[:, other] * 190 + 9 * S.fbm(stretch, 9.0, 2, seed) + k * 2.1)
        col = col * (1 + 0.09 * grain + 0.11 * np.sin(k * 12.7) + 0.1 * S.fbm(stretch, 14.0, 3,
            seed + 1))[:, None]
        if board < 1:
            seam = np.abs((v[:, other] / board) % 1.0 - 0.5) < 0.055
            col[seam] *= 0.55
        return col
    return fn


def fine(profile, rows=150, smooth=True):
    """Many rows along a lathe profile, so that painted bands and spots stay crisp."""
    pts = np.asarray(profile, float)
    if smooth:
        path = S._spline(np.stack([pts[:, 0], 0 * pts[:, 0], pts[:, 1]], 1), rows)[0]
        return list(zip(np.clip(path[:, 0], 0.001, None), path[:, 2]))
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    at = np.sort(np.r_[run, np.linspace(0, run[-1], rows)])
    return list(zip(np.interp(at, run, pts[:, 0]), np.interp(at, run, pts[:, 1])))


def flat_shaded(ob, bevel=0.0):
    if bevel:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width, mod.segments, mod.limit_method = bevel, 3, "ANGLE"
        mod.angle_limit = math.radians(20)
        S._apply(ob)
    ob.data.polygons.foreach_set("use_smooth", np.zeros(len(ob.data.polygons), bool))
    return ob


def grass(spots, seed=3, colour="#74a23e"):
    """Little clumps of thick leaves, one solid shape each, so that a cutout gets no holes."""
    rng = np.random.default_rng(seed)
    out = []
    for x, y, size in spots:
        blades = []
        start = rng.uniform(0, 2 * math.pi)
        for k in range(5):
            a = start + 2 * math.pi * k / 5 + rng.uniform(-0.3, 0.3)
            h = size * rng.uniform(0.7, 1.15) * (1.2 if k == 0 else 1.0)
            lean = rng.uniform(0.3, 0.65)
            base = np.array([x, y, 0.004])
            mid = base + (math.cos(a) * h * lean * 0.3, math.sin(a) * h * lean * 0.3, h * 0.55)
            tip = base + (math.cos(a) * h * lean * 0.85, math.sin(a) * h * lean * 0.85,
                          h * (1.0 - 0.4 * lean))
            blades.append(S.tube([tuple(base), tuple(mid), tuple(tip)], [0.022, 0.018, 0.004], sides=10,
                                 steps=14,
                                 flat=0.55))
        clump = S.fuse(blades, 0.005, smooth=2, name="clump")
        S.paint(clump, lambda v, n, h=size: S.ramp(v[:, 2] / h, [(0.0, "#3f5f28"), (0.55, colour),
            (1.0, "#bcd468")]),
                "foliage", cavity=0.35, lift=0.35, blotch=0.02)
        out.append(clump)
    return out


def flower(at, facing, size, petal="#f7a8b8", heart="#f2b83a", petals=6):
    at, out = Vector(at), Vector(facing).normalized()
    u = Vector((0, 0, 1)).cross(out)
    u = u.normalized() if u.length > 1e-4 else Vector((1, 0, 0))
    w = out.cross(u)
    parts = []
    for k in range(petals):
        a = 2 * math.pi * k / petals
        d = u * math.cos(a) + w * math.sin(a)
        p = S.tube([tuple(at + d * size * 0.15), tuple(at + d * size * 0.6 + out * size * 0.1),
                    tuple(at + d * size)], [size * 0.2, size * 0.38, size * 0.08], sides=12, steps=10,
                    flat=0.35,
                   up=tuple(out.cross(d)))
        S.paint(p, petal, "satin", cavity=0.3, lift=0.35, blotch=0.03)
        parts.append(p)
    eye = S.ball(tuple(at + out * size * 0.14), (size * 0.3,) * 3, sub=3)
    S.paint(eye, flat(heart, 0.2, 60), "matte", cavity=0.3, lift=0.5)
    return parts + [eye]


# ------------------------------------------------------------------ potion

def potion():
    body = S.lathe(fine([(0.03, 0.004), (0.15, 0.012), (0.225, 0.07), (0.255, 0.17), (0.228, 0.285),
                         (0.155, 0.365), (0.092, 0.41), (0.078, 0.47), (0.076, 0.522), (0.103, 0.532),
                         (0.108, 0.562), (0.08, 0.575)], 220), sides=360)

    def glass(v, n):
        level = 0.268 + 0.012 * np.sin(np.arctan2(v[:, 1], v[:, 0]) * 3 + 1.0)
        liquid = S.ramp(v[:, 2], [(0.0, "#c81f7e"), (0.07, "#ff5aa6"), (0.17, "#f23c93"), (0.27, "#a8206e")])
        pale = S.ramp(v[:, 2], [(0.27, "#a9d8e0"), (0.45, "#c9ebef"), (0.57, "#dff5f6")])
        col = S.mix(liquid, pale, S.smooth01((v[:, 2] - level) / 0.008 + 0.5))
        col = S.mix(col, S.rgb("#ffc2e2"), np.exp(-((v[:, 2] - level) / 0.008) ** 2))
        edge = np.clip(1 - np.abs(n[:, 1]) * 1.15, 0, 1) ** 1.5           # glass darkens towards the outline
        col = S.mix(col, S.rgb("#4a2f66"), 0.5 * edge)
        core = np.exp(-(((v[:, 0] - 0.02) / 0.13) ** 2 + ((v[:, 2] - 0.11) / 0.075) ** 2)) * (v[:, 1] < 0)
        col = S.mix(col, S.rgb("#ffb6d8"), 0.7 * core)
        for bx, bz, br in ((0.06, 0.19, 0.022), (0.115, 0.13, 0.014), (-0.045, 0.215, 0.012),
                           (0.035, 0.085, 0.01)):
            d = np.hypot(v[:, 0] - bx, v[:, 2] - bz)
            ring = np.exp(-((d - br) / 0.0045) ** 2) * (v[:, 1] < 0)
            col = S.mix(col, S.rgb("#ffd6ec"), ring)
        streak = np.exp(-((v[:, 0] + 0.15 - 0.3 * (v[:, 2] - 0.19) ** 2) / 0.022) ** 2) * (v[:, 1] < 0)
        streak *= S.smooth01((v[:, 2] - 0.08) / 0.05) * S.smooth01((0.31 - v[:, 2]) / 0.05)
        col = S.mix(col, S.rgb("#fff3f9"), 0.85 * streak)
        dot = np.exp(-(((v[:, 0] + 0.105) / 0.016) ** 2 + ((v[:, 2] - 0.335) / 0.016) ** 2)) * (v[:, 1] < 0)
        return S.mix(col, S.rgb("#ffffff"), 0.9 * dot)
    S.paint(body, glass, "gloss", cavity=0.1, lift=0.15, zenith=0.05, grain=0.01, blotch=0.02)
    cork = S.lathe([(0.01, 0.545), (0.07, 0.548), (0.084, 0.645), (0.07, 0.66), (0.01, 0.664)], sides=48)
    S.paint(cork, flat("#b7834e", 0.28, 45, 7), "matte", cavity=0.5, lift=0.5)
    out = [body, cork]
    for z, r in ((0.46, 0.085), (0.485, 0.083)):
        twine = S.torus((0, 0, z), r, 0.012)
        S.paint(twine, flat("#c9a66b", 0.12, 60), "cloth", cavity=0.3, lift=0.5)
        out.append(twine)
    string = S.tube([(0.03, -0.084, 0.47), (0.10, -0.155, 0.43), (0.13, -0.225, 0.36)], [0.006] * 3, sides=6)
    S.paint(string, "#c9a66b", "cloth", cavity=0, lift=0.3)
    tag = S.extrude([(-0.05, -0.06), (0.05, -0.06), (0.05, 0.03), (0.0, 0.065), (-0.05, 0.03)], 0.016,
                    bevel=0.006, rot=(0, -20, 8), center=(0.145, -0.258, 0.30))
    S.paint(tag, flat("#efdcb0", 0.07, 40), "satin", cavity=0.3, lift=0.4)
    mark = S.extrude(star(5, 0.45, 0.028), 0.006, center=(0.142, -0.269, 0.29), rot=(0, -20, 8))
    S.paint(mark, "#c2407e", "satin", cavity=0, lift=0.3)
    return out + [string, tag, mark], {}


def star(n, inner, size):
    return [(size * math.cos(a) * (1 if i % 2 == 0 else inner), size * math.sin(a)
             * (1 if i % 2 == 0 else inner))
            for i, a in enumerate(np.linspace(math.pi / 2, math.pi * 2.5, 2 * n + 1)[:-1])]


# ------------------------------------------------------------------ lantern

def hexa(profile, bevel=0.012):
    ob = S.lathe(profile, sides=6)
    S.turn(ob, 30, "Z")
    return flat_shaded(ob, bevel)


def lantern():
    def iron(ob, seed=2):
        S.paint(ob, flat("#38333f", 0.22, 25, seed), "satin", cavity=0.6, lift=0.55, light="#a2929c",
                edge_at=6)
        return ob
    out = [iron(hexa([(0.17, 0.035), (0.235, 0.05), (0.235, 0.085), (0.20, 0.10), (0.175, 0.14)]))]
    for i in range(3):
        a = math.radians(-90 + 120 * i)
        out.append(iron(S.ball((0.17 * math.cos(a), 0.17 * math.sin(a), 0.028), (0.045, 0.045, 0.032),
                               sub=4)))
    glass = hexa([(0.158, 0.135), (0.183, 0.31), (0.158, 0.485)], bevel=0.02)

    def flame(v, n):
        d = np.hypot(np.hypot(v[:, 0], v[:, 1] + 0.16) * 1.35, (v[:, 2] - 0.285) * 0.85)
        return S.ramp(d, [(0.0, "#fff6c4"), (0.07, "#ffd766"), (0.14, "#ffa531"), (0.24, "#d9691c")])
    mod = glass.modifiers.new("d", "SUBSURF")
    mod.levels = mod.render_levels = 4
    mod.subdivision_type = "SIMPLE"
    S._apply(glass)
    S.glow(glass, flame, 1.05)
    out.append(glass)
    wick = S.tube([(0.0, -0.19, 0.235), (0.004, -0.194, 0.29), (-0.004, -0.19, 0.36)], [0.022, 0.03, 0.002],
                  sides=12, steps=16, flat=0.4)
    S.glow(wick, "#fff3b8", 1.0)
    out.append(wick)
    for i in range(6):
        a = math.radians(60 * i)
        x, y = math.cos(a), math.sin(a)
        post = S.tube([(0.17 * x, 0.17 * y, 0.12), (0.2 * x, 0.2 * y, 0.31), (0.17 * x, 0.17 * y, 0.5)],
                      [0.02, 0.018, 0.02], sides=12)
        out.append(iron(post, 4))
    mid = []
    for i in range(7):
        a = math.radians(60 * i)
        mid.append((0.198 * math.cos(a), 0.198 * math.sin(a), 0.31))
    for p, q in zip(mid, mid[1:]):
        out.append(iron(S.tube([p, q], [0.011, 0.011], sides=8, steps=4), 5))
    out.append(iron(hexa([(0.175, 0.48), (0.245, 0.49), (0.245, 0.52), (0.19, 0.545)]), 6))
    roof = hexa([(0.215, 0.535), (0.10, 0.63), (0.05, 0.665), (0.035, 0.685)], bevel=0.016)
    S.paint(roof, flat("#8c4a3c", 0.14, 30, 8), "metal", cavity=0.5, lift=0.75, light="#e9a58a", edge_at=6)
    out.append(roof)
    out.append(iron(S.ball((0, 0, 0.70), (0.045, 0.045, 0.035), sub=4), 7))
    ring = S.torus((0, 0, 0.775), 0.058, 0.016, rot=(90, 0, 0))
    S.paint(ring, "#d3a345", "brass", cavity=0.4, lift=0.8, light="#fff0b0")
    out.append(ring)
    for z, r in ((0.098, 0.2), (0.545, 0.19)):
        trim = hexa([(r, z - 0.008), (r + 0.014, z), (r, z + 0.008)], bevel=0.004)
        S.paint(trim, "#d3a345", "brass", cavity=0.3, lift=0.8, light="#fff0b0")
        out.append(trim)
    return out + grass([(-0.24, 0.02, 0.09), (0.22, -0.1, 0.07)], seed=9), {"light": ((0, -0.05, 0.3), 0.7),
                                                                            "through": [glass, wick]}


# ------------------------------------------------------------------ mushroom stool

def stool():
    stem = S.lathe([(0.02, 0.002), (0.17, 0.012), (0.165, 0.05), (0.125, 0.13), (0.118, 0.22), (0.132, 0.31),
                    (0.16, 0.35)], sides=96,
                   wobble=lambda t, i, r, z: (r * (1 + 0.035 * np.sin(5 * t + i) * (i < 4)), z))
    S.paint(stem, lambda v, n: S.ramp(v[:, 2], [(0.0, "#cdb48c"), (0.12, "#eadbbd"), (0.36, "#f3e9d2")])
            * (1 + 0.07 * S.fbm(v * (1, 1, 0.3), 30.0, 3, 4))[:, None], "satin", cavity=0.5, lift=0.3)
    gills = S.lathe([(0.12, 0.345), (0.24, 0.318), (0.345, 0.318), (0.375, 0.34)], sides=200,
                    wobble=lambda t, i, r, z: (r, z + 0.012 * (i in (1, 2)) * np.sign(np.sin(46 * t))))
    S.paint(gills, lambda v, n: np.where((np.sin(np.arctan2(v[:, 1], v[:, 0]) * 46) > 0)[:, None],
                                         S.rgb("#eed3ad"), S.rgb("#bd9372")), "satin", cavity=0.3, lift=0.2)
    cap = S.lathe(fine([(0.355, 0.33), (0.398, 0.355), (0.402, 0.40), (0.365, 0.455), (0.29, 0.502),
                        (0.185, 0.537), (0.08, 0.553), (0.004, 0.556)], 200), sides=420)
    spots = [(-1.9, 0.30, 0.075), (-0.75, 0.26, 0.055), (-2.7, 0.25, 0.048), (-1.35, 0.10, 0.052),
             (0.3, 0.17, 0.07),
             (2.3, 0.22, 0.06), (1.4, 0.31, 0.05), (-0.2, 0.34, 0.034), (-1.25, 0.345, 0.03),
             (3.0, 0.06, 0.038)]

    def red(v, n):
        col = S.ramp(v[:, 2], [(0.33, "#8f2119"), (0.42, "#c2342a"), (0.56, "#df5138")])
        col = col * (1 + 0.08 * S.fbm(v, 13.0, 3, 6))[:, None]
        for a, r, size in spots:
            d = np.hypot(v[:, 0] - r * math.cos(a), v[:, 1] - r * math.sin(a))
            d = d * (1 + 0.14 * S.fbm(v, 24.0, 2, 9))
            col = S.mix(col, S.rgb("#efd8ac"), S.smooth01((size - d) / 0.006))
        lip = S.smooth01((0.362 - v[:, 2]) / 0.012)
        return S.mix(col, S.rgb("#e9b08c"), 0.7 * lip)
    S.paint(cap, red, "satin", cavity=0.4, lift=0.35, zenith=0.1, grain=0.02, rounds=3, edge_at=9)
    out = [stem, gills, cap]
    small_stem = S.lathe([(0.01, 0.0), (0.045, 0.006), (0.033, 0.06), (0.036, 0.11)], sides=48,
                         center=(0.30, -0.17, 0))
    S.paint(small_stem, "#efe3c8", "satin", cavity=0.4, lift=0.3)
    small_cap = S.lathe([(0.085, 0.102), (0.095, 0.118), (0.082, 0.15), (0.05, 0.175), (0.008, 0.185)],
                        sides=64,
                        center=(0.30, -0.17, 0))
    S.paint(small_cap, flat("#d8552f", 0.1, 25), "satin", cavity=0.4, lift=0.5)
    out += [small_stem, small_cap]
    for o in (small_stem, small_cap):
        S.shift(o, -0.115, -0.04)
    for a, z in ((-1.9, 0.163), (-0.9, 0.152), (-2.9, 0.142)):
        dot = S.ball((0.185 + 0.062 * math.cos(a), -0.21 + 0.062 * math.sin(a), z), (0.016, 0.016, 0.008),
                     sub=3)
        S.paint(dot, "#efd8ac", "satin", cavity=0, lift=0.3)
        out.append(dot)
    out += grass([(-0.2, -0.12, 0.13), (-0.3, 0.02, 0.09), (0.27, -0.19, 0.08)], seed=4)
    return out + flower((-0.25, -0.18, 0.06), (-0.2, -0.8, 0.5), 0.05, "#ffdf7e", "#ee8a2e"), {}


# ------------------------------------------------------------------ treasure chest

def barrel(half, p=10, sub=6):
    """A rounded drum lying along X: flat ends, round in Y-Z."""
    d, f = S._ico(sub)
    round_ = np.hypot(d[:, 1], d[:, 2])
    k = (np.abs(d[:, 0]) ** p + round_ ** p) ** (-1.0 / p)
    return S.obj("barrel", d * k[:, None] * np.asarray(half, float), f)


def chest():
    W, D = 0.36, 0.215

    def plank(ob, seed=5, along=0, board=0.085):
        S.paint(ob, wood("#9b602f", along, board, seed), "satin", cavity=0.5, lift=0.5, light="#dba56a")
        return ob

    def band(ob):
        S.paint(ob, flat("#d4a03e", 0.14, 30, 6), "brass", cavity=0.5, lift=0.85, light="#fff2bd", edge_at=5)
        return ob
    base = plank(S.rbox((0, 0, 0.165), (W, D, 0.15), power=14, sub=6))
    out = [base]
    for x in (-W + 0.045, W - 0.045):
        out.append(band(S.rbox((x, 0, 0.165), (0.043, D + 0.012, 0.158), power=14)))
    out.append(band(S.rbox((0, -D - 0.002, 0.03), (W + 0.008, 0.016, 0.026), power=8)))
    out.append(band(S.rbox((0, -D - 0.002, 0.30), (W + 0.008, 0.02, 0.024), power=8)))
    for x in (-W + 0.045, W - 0.045):
        for z in (0.065, 0.165, 0.265):
            stud = S.ball((x, -D - 0.018, z), (0.016, 0.012, 0.016), sub=3)
            out.append(band(stud))
    lock = S.extrude([(-0.055, 0.05), (0.055, 0.05), (0.055, -0.02), (0.0, -0.065), (-0.055, -0.02)], 0.035,
                     bevel=0.01, center=(0, -D - 0.015, 0.27))
    out.append(band(lock))
    hole = S.ball((0, -D - 0.036, 0.272), (0.015, 0.008, 0.015), sub=3)
    slot = S.rbox((0, -D - 0.035, 0.248), (0.006, 0.006, 0.022), power=4)
    for o in (hole, slot):
        S.paint(o, "#3a2414", "matte", cavity=0, lift=0.2)
    out += [hole, slot]
    # the lid, open a little on its back hinge
    hinge = (0.0, D, 0.315)
    lid_parts = []
    lid = barrel((W, D, 0.15))
    S.bent(lid, lambda v: np.stack([v[:, 0], v[:, 1], np.clip(v[:, 2], 0, None)], 1))
    lid_parts.append(plank(S.shift(lid, 0, 0, 0.318), seed=11, board=0.075))
    for x in (-W + 0.045, W - 0.045):
        hoop = barrel((0.043, D + 0.012, 0.162))
        S.bent(hoop, lambda v: np.stack([v[:, 0], v[:, 1], np.clip(v[:, 2], 0, None)], 1))
        lid_parts.append(band(S.shift(hoop, x, 0, 0.318)))
    lip = S.rbox((0, -D - 0.002, 0.333), (W + 0.008, 0.02, 0.022), power=8)
    lid_parts.append(band(lip))
    hasp = S.rbox((0, -D - 0.022, 0.335), (0.032, 0.014, 0.035), power=5)
    lid_parts.append(band(hasp))
    for o in lid_parts:
        S.turn(o, -38, "X", hinge)
    out += lid_parts
    # what is inside
    rng = np.random.default_rng(12)
    coins = []
    for i in range(150):
        x, y = rng.uniform(-W + 0.07, W - 0.07), rng.uniform(-D + 0.045, D - 0.05)
        top = 0.325 + 0.075 * max(0, 1 - (x / 0.3) ** 2) * max(0, 1 - (y / 0.22) ** 2)
        z = rng.uniform(0.31, top)
        coin = S.lathe([(0.003, -0.006), (0.033, -0.006), (0.037, 0.0), (0.033, 0.006), (0.003, 0.006)],
                       sides=20)
        S.move(coin, Matrix.Translation((x, y, z)) @ S.euler_matrix((rng.uniform(-35, 35),
            rng.uniform(-35, 35), 0)))
        coins.append(coin)
    pile = S.join(coins, "coins")
    S.paint(pile, flat("#f0bb3c", 0.22, 22, 3), "brass", cavity=0.35, lift=0.8, light="#fff4c0", edge_at=8)
    out.append(pile)
    for (x, y, z), col, r in (((-0.13, -0.14, 0.40), "#d8323c", 0.048),
                              ((0.1, -0.12, 0.405), "#2f8fd6", 0.04),
                              ((0.19, -0.05, 0.385), "#36b25c", 0.033)):
        gem = flat_shaded(S.ball((x, y, z), (r * 1.15, r * 0.9, r), sub=1, rot=(12, 20, 8)))
        S.paint(gem, col, "gloss", cavity=0, lift=0.3, zenith=0.45, grain=0, blotch=0.12)
        out.append(gem)
    for x, y, a in ((0.30, -0.33, 0), (0.365, -0.27, 20), (-0.34, -0.29, -12), (0.31, -0.325, 40)):
        coin = S.lathe([(0.004, 0.0), (0.036, 0.0), (0.04, 0.007), (0.036, 0.014), (0.004, 0.015)], sides=32,
                       center=(x, y, 0.0 if a != 40 else 0.016))
        S.paint(coin, "#f0bb3c", "brass", cavity=0.35, lift=0.8, light="#fff4c0")
        out.append(coin)
    return out, {"light": ((0, -0.06, 0.47), 0.45)}


# ------------------------------------------------------------------ potted plant

def leaf(base, tip, width, droop, seed=1, colour=("#2f6b35", "#4f9a3f", "#9fca52")):
    base, tip = np.array(base, float), np.array(tip, float)
    run = tip - base
    side = np.cross(run, (0, 0, 1))
    side /= max(np.linalg.norm(side), 1e-6)
    up = np.cross(side, run)
    up /= max(np.linalg.norm(up), 1e-6)

    def surface(u, v):
        w = width * np.sin(np.pi * np.clip(u, 0.001, 0.999) ** 0.75) ** 0.8 * (1 - 0.25 * u)
        across = (v - 0.5) * 2
        p = base + np.outer(u, run) + np.outer(across * w, side)
        p += np.outer(np.sin(np.pi * u) * droop + np.abs(across) ** 1.6 * w * 0.45, up)
        return p[:, 0], p[:, 1], p[:, 2]
    ob = S.sheet(surface, 28, 17)
    v_coord = np.tile(np.linspace(0, 1, 17).repeat(28), 1)
    u_coord = np.tile(np.linspace(0, 1, 28), 17)
    S.thicken(ob, 0.011, offset=0.0)
    n_half = len(v_coord)
    across = np.abs(v_coord - 0.5) * 2
    cols = S.ramp(u_coord, [(0.0, colour[0]), (0.55, colour[1]), (1.0, colour[2])])
    vein = np.exp(-(across / 0.09) ** 2)
    ribs = np.exp(-(np.sin((u_coord * 5.5 - across * 1.6) * math.pi) / 0.22) ** 2) * (across > 0.1)
    cols = S.mix(cols, S.rgb("#c3dd74"), np.clip(0.85 * vein + 0.3 * ribs, 0, 1))
    both = np.concatenate([cols, cols * 0.85])[:len(ob.data.vertices)]
    S.set_colour(ob, both)
    ob.data.materials.clear()
    ob.data.materials.append(S.material("foliage"))
    assert len(ob.data.vertices) >= n_half
    return ob


def plant():
    pot = S.lathe(fine([(0.02, 0.004), (0.14, 0.01), (0.158, 0.03), (0.197, 0.225), (0.232, 0.233),
                        (0.236, 0.292), (0.215, 0.305), (0.19, 0.298), (0.18, 0.27)], 200, smooth=False),
                        sides=300)

    def clay(v, n):
        col = np.repeat(S.rgb("#c4683f")[None], len(v), 0)
        col = col * (1 + 0.13 * S.fbm(v, 9.0, 4, 14))[:, None]
        stripe = np.abs(v[:, 2] - 0.125 - 0.018 * np.sin(np.arctan2(v[:, 1], v[:, 0]) * 9)) < 0.012
        col[stripe] = S.rgb("#eed9b4")
        chalk = S.smooth01((S.fbm(v, 16.0, 3, 2) - 0.2) / 0.25) * S.smooth01((0.12 - v[:, 2]) / 0.1)
        return S.mix(col, S.rgb("#d9a07c"), 0.6 * chalk)
    S.paint(pot, clay, "matte", cavity=0.6, lift=0.5, light="#f0a878")
    soil = S.lathe([(0.19, 0.272), (0.12, 0.29), (0.01, 0.296)], sides=64)
    S.paint(soil, flat("#4c3224", 0.35, 45, 8), "matte", cavity=0.3, lift=0.2)
    out = [pot, soil]
    leaves = [  # (base, tip, width, droop): broad leaves fanning out of the pot
        ((0.0, 0.03, 0.55), (0.05, 0.14, 0.86), 0.105, 0.03), ((-0.05, 0.0, 0.50), (-0.33, 0.04, 0.73),
            0.11, 0.06),
        ((0.06, 0.01, 0.52), (0.34, 0.0, 0.70), 0.105, 0.07), ((-0.04, -0.05, 0.42), (-0.30, -0.17, 0.48),
            0.10, 0.075),
        ((0.05, -0.05, 0.40), (0.31, -0.18, 0.44), 0.095, 0.075), ((0.0, -0.07, 0.47), (-0.05, -0.27, 0.62),
            0.10, 0.06),
        ((-0.02, 0.05, 0.50), (-0.20, 0.17, 0.66), 0.09, 0.04), ((0.04, 0.05, 0.48), (0.24, 0.16, 0.60),
            0.085, 0.04)]
    for i, (a, b, w, droop) in enumerate(leaves):
        stem = S.tube([(a[0] * 0.3, a[1] * 0.3, 0.27), (a[0] * 0.8, a[1] * 0.8, a[2] - 0.08), a],
                      [0.017, 0.014, 0.01], sides=10)
        S.paint(stem, "#55843a", "foliage", cavity=0.2, lift=0.4)
        out += [stem, leaf(a, b, w, droop, seed=i)]
    for at, facing, size in (((-0.12, -0.17, 0.72), (-0.25, -0.9, 0.35), 0.062),
                             ((0.155, -0.14, 0.64), (0.3, -0.9, 0.3), 0.052),
                             ((0.02, -0.1, 0.80), (0, -0.8, 0.6), 0.045)):
        stem = S.tube([(at[0] * 0.2, 0.0, 0.29), (at[0] * 0.8, at[1] * 0.5, at[2] - 0.12),
                       (at[0], at[1] + 0.02, at[2])],
                      [0.012, 0.01, 0.008], sides=8)
        S.paint(stem, "#6c9641", "foliage", cavity=0.2, lift=0.4)
        out += [stem] + flower(at, facing, size, "#f58fa8", "#ffd04a", petals=5)
    return out, {}


# ------------------------------------------------------------------ signpost

def signpost():
    post = S.rbox((0.0, 0.02, 0.45), (0.052, 0.046, 0.45), power=8, sub=6)
    S.bent(post, lambda v: v + np.stack([0.012 * np.sin(v[:, 2] * 5), np.zeros(len(v)), np.zeros(len(v))], 1))
    S.paint(post, wood("#8b572b", 2, 5.0, 21), "satin", cavity=0.5, lift=0.5, light="#c98f55")
    cap = flat_shaded(S.lathe([(0.082, 0.885), (0.082, 0.91), (0.008, 0.975)], sides=4), 0.008)
    S.turn(cap, 45, "Z")
    S.paint(cap, flat("#6b4222", 0.14, 30), "satin", cavity=0.3, lift=0.6, light="#c98f55")
    out = [post, cap]

    def board(z, way, tilt, turn, colour, seed, emblem):
        pts = [(-0.24, -0.082), (0.17, -0.088), (0.29, 0.0), (0.17, 0.088), (-0.24, 0.082), (-0.205, 0.028),
               (-0.245, -0.022)]
        outline = [(x * way, zz) for x, zz in (pts if way > 0 else pts[::-1])]
        ob = S.extrude(outline, 0.052, bevel=0.012)
        mod = ob.modifiers.new("d", "SUBSURF")
        mod.levels = mod.render_levels = 4
        mod.subdivision_type = "SIMPLE"
        S._apply(ob)
        S.paint(ob, wood(colour, 0, 0.088, seed), "satin", cavity=0.5, lift=0.65, light="#f0c488", edge_at=6)
        nails = []
        for x in (-0.035, 0.035):
            nail = S.ball((x * way, -0.031, 0.0), (0.013, 0.009, 0.013), sub=3)
            S.paint(nail, "#4a4048", "metal", cavity=0, lift=0.8, light="#d5ccd8")
            nails.append(nail)
        if emblem == "leaf":
            mark = [(0.04 * math.sin(math.pi * t ** 0.75) * s_, -0.075 + 0.15 * t) for s_, ts in
                    ((1, np.linspace(0, 1, 14)), (-1, np.linspace(1, 0, 14)[1:-1])) for t in ts]
            sign = S.extrude(mark, 0.012, bevel=0.004, center=(0.13 * way, -0.03, 0), rot=(0, 62, 0))
            S.paint(sign, "#5a9a42", "satin", cavity=0.2, lift=0.4)
            rib = S.tube([(0.13 * way - 0.05, -0.04, -0.027), (0.13 * way, -0.04, 0.0),
                          (0.13 * way + 0.058, -0.04, 0.031)], [0.007, 0.005, 0.001], sides=8)
            S.paint(rib, "#d8ec9a", "satin", cavity=0, lift=0.3)
            nails.append(rib)
        else:
            sign = S.extrude(star(5, 0.46, 0.055), 0.012, bevel=0.004, center=(0.13 * way, -0.03, 0))
            S.paint(sign, "#f2c14a", "brass", cavity=0.2, lift=0.6)
        place = Matrix.Translation((0.03 * way, -0.055, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z") \
            @ Matrix.Rotation(math.radians(tilt), 4, "Y")
        for o in [ob, sign] + nails:
            S.move(o, place)
        return [ob, sign] + nails
    out += board(0.765, 1, -5, 10, "#c1884a", 23, "star")
    out += board(0.555, -1, -4, -12, "#a86e3c", 27, "leaf")
    out += bird((0.0, 0.0, 0.975))
    for at, r in (((-0.12, -0.09, 0.025), 0.055), ((0.115, -0.06, 0.02), 0.042),
                  ((0.06, -0.13, 0.014), 0.026)):
        stone = S.ball(at, (r, r * 0.9, r * 0.62), sub=3)
        S.bent(stone, lambda v: v + 0.008 * np.stack([S.fbm(v, 30.0, 2, k) for k in (1, 2, 3)], 1))
        S.paint(stone, flat("#9c7a5c", 0.2, 30, 5), "matte", cavity=0.4, lift=0.4)
        out.append(stone)
    out += grass([(0.0, -0.1, 0.11), (0.09, -0.04, 0.15), (-0.2, -0.01, 0.09)], seed=31)
    out += flower((0.14, -0.13, 0.085), (0.2, -0.85, 0.45), 0.046, "#ffdf7e", "#ee8a2e")
    return out, {}


def bird(at):
    """A small round blue bird sitting on the post."""
    at = np.array(at, float)
    body = S.fuse([S.ball(tuple(at + (0.0, 0.0, 0.06)), (0.078, 0.066, 0.062)),
                   S.ball(tuple(at + (0.028, -0.012, 0.118)), (0.058, 0.056, 0.054))], 0.006, smooth=6,
                   name="bird")

    def plumage(v, n):
        col = S.ramp(v[:, 2] - at[2], [(0.0, "#3d8fc4"), (0.1, "#4aa7d8"), (0.18, "#62c0e6")])
        belly = S.smooth01((-(v[:, 1] - at[1]) - 0.028) / 0.02) * S.smooth01((at[2] + 0.1 - v[:, 2]) / 0.025)
        return S.mix(col, S.rgb("#f7d9a8"), belly)
    S.paint(body, plumage, "satin", cavity=0.3, lift=0.35, grain=0.03)
    out = [body]
    for x in (0.008, 0.064):
        eye = S.ball(tuple(at + (x, -0.062 + 0.006 * (x > 0.05), 0.13)), (0.0105, 0.007, 0.012), sub=3)
        S.paint(eye, "#1c1210", "eye", cavity=0, lift=0, zenith=0, grain=0, blotch=0)
        glint = S.ball(tuple(at + (x - 0.004, -0.069 + 0.006 * (x > 0.05), 0.135)), (0.0036,) * 3, sub=2)
        S.glow(glint, "#f6fbff", 1.0)
        out += [eye, glint]
    beak = S.tube([tuple(at + (0.042, -0.058, 0.112)), tuple(at + (0.052, -0.098, 0.106))], [0.018, 0.002],
                  sides=12)
    S.paint(beak, "#f2a23a", "satin", cavity=0, lift=0.4)
    wing = S.tube([tuple(at + (-0.015, -0.058, 0.084)), tuple(at + (-0.06, -0.062, 0.062)),
                   tuple(at + (-0.115, -0.035, 0.066))], [0.018, 0.03, 0.004], sides=16, flat=0.35,
                   up=(0, 0, 1))
    S.paint(wing, "#2f7cb0", "satin", cavity=0.2, lift=0.5)
    tail = S.tube([tuple(at + (-0.055, 0.0, 0.055)), tuple(at + (-0.115, 0.0, 0.083)),
                   tuple(at + (-0.162, 0.0, 0.115))], [0.026, 0.022, 0.005], sides=16, flat=0.35,
                   up=(0, 1, 0))
    S.paint(tail, "#2f7cb0", "satin", cavity=0.2, lift=0.5)
    out += [beak, wing, tail]
    for x in (0.0, 0.04):
        leg_ = S.tube([tuple(at + (x, -0.02, 0.012)), tuple(at + (x, -0.026, -0.008))], [0.006, 0.006],
                      sides=6)
        S.paint(leg_, "#c87d2a", "satin", cavity=0, lift=0.3)
        out.append(leg_)
    return out


PROPS = {"potion": potion, "lantern": lantern, "stool": stool, "chest": chest, "plant": plant,
         "signpost": signpost}
TURN = {"potion": 0.0, "lantern": 8.0, "stool": 0.0, "chest": -22.0, "plant": 0.0, "signpost": -6.0}
SCALE = {"potion": 1.12, "lantern": 1.02, "stool": 1.08, "chest": 1.08, "plant": 1.05, "signpost": 1.0}


def render(name, samples):
    """One prop as (RGBA, shadow) in a cell."""
    S.reset()
    objs, extra = PROPS[name]()
    grow = Matrix.Rotation(math.radians(TURN[name]), 4, "Z") @ Matrix.Scale(SCALE[name], 4)
    for o in objs:
        S.move(o, grow)
    studio.setup(CELL, samples)
    studio.camera((0.0, 0.0, 0.50), 1.36, CELL, tilt=15.0, lens=135)
    studio.figurine_lights()
    lamp = None
    if "light" in extra:
        at, energy = extra["light"]
        lamp = studio.point_light(tuple(grow @ Vector(at)), (1.0, 0.6, 0.22), energy, radius=0.08)
    for o in extra.get("through", []):
        o.visible_shadow = False
    beauty = studio.render()
    if lamp:
        lamp.hide_render = True
    shadow = 0.72 * studio.contact_shadow(objs, objs, samples=max(16, samples // 4), scale=1.1, strength=0.34)
    y, x = np.mgrid[0:CELL[1], 0:CELL[0]]
    edge = np.minimum.reduce([x, y, CELL[0] - 1 - x, CELL[1] - 1 - y])
    return beauty, shadow * S.smooth01((edge - 2) / 30.0)


def cache(folder, name, data=None):
    path = Path(folder) / f"prop_{name}.npz"
    if data is None:
        with np.load(path) as f:
            return f["beauty"], f["shadow"]
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, beauty=data[0], shadow=data[1])
    return data


def sheet(out, samples=96, only=None, work=None):
    """Render the named props (all by default) and put the sheet together. With `work`,
    finished cells are kept there and reused for the props not named."""
    page = np.full((900, 1400, 3), 255, np.uint8)
    for i, name in enumerate(ORDER):
        if only and name not in only and work and (Path(work) / f"prop_{name}.npz").exists():
            beauty, shadow = cache(work, name)
        else:
            beauty, shadow = render(name, samples)
            if work:
                cache(work, name, (beauty, shadow))
        beauty = beauty.copy()
        beauty[..., :3] = np.minimum(beauty[..., :3], 238)
        cell = studio.on_white(beauty, shadow)
        x, y = 1 + (i % 3) * CELL[0], (i // 3) * CELL[1]
        page[y:y + CELL[1], x:x + CELL[0]] = cell
    Path(out).mkdir(parents=True, exist_ok=True)
    studio.save_png(Path(out) / "sheet.png", page)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=HERE.parent.parent / "props")
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--only", help="re-render only these (needs --work from an earlier run)")
    ap.add_argument("--work", help="folder for finished cells")
    args = ap.parse_args()
    if args.only and not args.work:
        ap.error("--only needs --work: give the folder an earlier full run kept its cells in")
    sheet(args.out, args.samples, args.only.split(",") if args.only else None, args.work)
