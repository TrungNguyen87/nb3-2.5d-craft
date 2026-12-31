"""The dress-up set: a plain chibi and things to wear, all from one camera.

    python samples/chibi/source/wardrobe.py [--only body,hat_wizard] [--samples 96] [--out DIR]

Writes samples/wardrobe/body.png (on white) and hat_wizard.png, hat_straw.png,
cape.png, staff.png, shield.png (transparent, same 1024x1024 canvas): lay an item
over the body at 0,0 and it fits. The cape goes behind the body, the rest in front.
Needs Blender as a Python module (pip install bpy); only the sample art uses it.
"""
import argparse
import math
from pathlib import Path

import bpy                                  # first: it brings mathutils
import numpy as np
from mathutils import Matrix, Vector

import face
import sculpt as S
import studio

HERE = Path(__file__).resolve().parent
RES = (1024, 1024)
HEAD = np.array([0.0, 0.0, 1.30])
GRIP = np.array([0.475, -0.15, 0.60])       # the fist on the viewer's right
ARM_L = np.array([-0.47, -0.12, 0.60])      # the fist on the viewer's left


def noisy(colour, seed=1, amount=0.07, scale=10.0):
    def fn(v, n):
        col = np.repeat(S.rgb(colour)[None], len(v), 0)
        return col * (1 + amount * S.fbm(v, scale, 3, seed))[:, None]
    return fn


def skin(v, n):
    col = np.repeat(S.rgb("#eeac82")[None], len(v), 0)
    col = S.mix(col, S.rgb("#dd9070"), 0.45 * S.smooth01((HEAD[2] - 0.25 - v[:, 2]) / 0.2))
    col = face.blush(v, col, [(-0.245, -0.37, 1.175), (0.245, -0.37, 1.175)], radius=(0.11, 0.075))
    nose = np.linalg.norm(v - (0.0, -0.45, 1.205), axis=1)
    col = S.mix(col, S.rgb("#e8957a"), 0.5 * np.clip(1 - nose / 0.085, 0, 1))
    for x in (-0.16, 0.16):
        d = np.hypot((v[:, 0] - x) / 0.13, (v[:, 2] - 1.31) / 0.11)
        col = S.mix(col, S.rgb("#cc846a"), 0.35 * np.clip(1.25 - d, 0, 1) * (v[:, 1] < -0.2))
    return col


def head():
    parts = [S.ball((0, 0.01, 1.33), (0.455, 0.43, 0.43)), S.ball((0, -0.05, 1.21), (0.40, 0.36, 0.30)),
             S.ball((-0.175, -0.205, 1.185), (0.17, 0.155, 0.145)), S.ball((0.175, -0.205, 1.185),
                 (0.17, 0.155, 0.145)),
             S.ball((0, -0.222, 1.085), (0.13, 0.11, 0.1)), S.ball((0, -0.424, 1.205), (0.036, 0.036, 0.03))]
    h = S.fuse(parts, 0.011, smooth=10, name="head")
    S.paint(h, skin, "skin", cavity=0.45, lift=0.12, zenith=0.06, grain=0.012, blotch=0.015)
    ears = []
    for s in (-1, 1):
        c = np.array([s * 0.45, 0.03, 1.22])
        e = S.fuse([S.ball(c, (0.055, 0.075, 0.098), rot=(0, s * 12, -s * 18)),
                    S.torus(tuple(c + (s * 0.03, -0.01, 0.005)), 0.053, 0.021, squash=(0.8, 1.25),
                            rot=(0, 90, -s * 10))],
                   0.008, smooth=4, name="ear")

        def tone(v, n, c=c, s=s):
            d = np.linalg.norm((v - c - (s * 0.045, -0.012, 0.0)) * (1, 1.2, 0.85), axis=1)
            return S.mix(np.repeat(S.rgb("#eeac82")[None], len(v), 0), S.rgb("#c46853"),
                         np.clip(1 - d / 0.07, 0, 1))
        S.paint(e, tone, "skin", cavity=0.5, lift=0.1)
        ears.append(e)
    return h, ears


def hair_paint(v, n):
    col = S.ramp(v[:, 2], [(1.0, "#2f1a14"), (1.4, "#4a2a1c"), (1.8, "#633a25")])
    col = col * (1 + 0.08 * S.fbm(v * (1, 1, 0.3), 16.0, 2, 8))[:, None]
    sheen = S.smooth01((n[:, 2] - 0.3) / 0.45) * S.smooth01((v[:, 2] - 1.45) / 0.15)
    return S.mix(col, S.rgb("#94603a"), 0.6 * sheen)


def lock(pts, radii, flat=0.45, twist=0.3):
    """A thick strand lying on the head: wide along the skull, thin away from it."""
    run = np.subtract(pts[-1], pts[0])
    out = np.mean(pts, axis=0) - (0.0, 0.03, 1.35)
    return S.tube(pts, [r * 1.15 for r in radii], sides=40, steps=44, flat=flat, grooves=7, depth=0.09,
                  twist=twist, up=tuple(np.cross(run, out)))


def hair():
    """A short round bob with a side-swept fringe: low enough for any hat to sit on."""
    out = []
    cap = S.ball((0, 0.035, 1.35), (0.485, 0.458, 0.455), sub=6)

    def shape(v):
        d = v - (0, 0.035, 1.35)
        hairline = 0.215 - 0.5 * np.clip(d[:, 1] + 0.06, 0, None) - 0.12 * np.abs(d[:, 0])
        front = (d[:, 1] < -0.05) & (d[:, 2] < hairline)
        low = (d[:, 2] < -0.22)
        inward = front | low
        d[inward] *= 0.86
        swirl = np.arctan2(d[:, 0], -d[:, 1]) * 9 + d[:, 2] * 7
        d *= (1.01 + 0.012 * np.sin(swirl) * ~inward)[:, None]
        return d + (0, 0.035, 1.35)
    S.bent(cap, shape)
    out.append(cap)
    out.append(lock([(0.20, -0.18, 1.78), (0.05, -0.37, 1.71), (-0.15, -0.44, 1.62), (-0.31, -0.40, 1.52),
                     (-0.41, -0.31, 1.45)], [0.07, 0.11, 0.095, 0.06, 0.004]))
    out.append(lock([(0.22, -0.19, 1.77), (0.14, -0.39, 1.68), (0.0, -0.458, 1.58), (-0.15, -0.452, 1.50),
                     (-0.23, -0.43, 1.45)], [0.05, 0.085, 0.07, 0.038, 0.004]))
    out.append(lock([(0.18, -0.21, 1.78), (0.30, -0.37, 1.69), (0.39, -0.34, 1.58), (0.45, -0.26, 1.51)],
                    [0.07, 0.09, 0.06, 0.004]))
    for s in (-1, 1):                                   # the bob: locks curving in under the jaw line
        for i, a in enumerate((74, 100, 128, 156)):
            t = math.radians(a)
            dx, dy = s * math.sin(t), -math.cos(t)
            pts = [(0.17 * dx, 0.035 + 0.17 * dy, 1.77), (0.39 * dx, 0.035 + 0.375 * dy, 1.64),
                   (0.487 * dx, 0.035 + 0.466 * dy, 1.40), (0.475 * dx, 0.035 + 0.45 * dy, 1.20),
                   (0.405 * dx, 0.035 + 0.385 * dy, 1.085 - 0.012 * (i % 2))]
            out.append(lock(pts, [0.07, 0.12, 0.125, 0.095, 0.012], flat=0.45, twist=0.2 * s))
    out.append(lock([(0.0, 0.2, 1.76), (0.0, 0.46, 1.52), (0.0, 0.48, 1.26), (0.0, 0.40, 1.11)],
                    [0.10, 0.15, 0.13, 0.02]))
    mass = S.fuse(out, 0.0062, smooth=7, name="hair")
    S.paint(mass, hair_paint, "hair", cavity=0.6, lift=0.35, zenith=0.1, grain=0.02, edge_at=11,
            edge_range=20,
            light="#a8734a", rounds=3)
    return [mass]


def features(h):
    skin_ = S.Skin(h)
    for s in (-1, 1):
        patch = face.face_patch(skin_, HEAD, (s * 0.37, -1.0, -0.04))
        face.eye(patch, 0.088, 0.08, s, iris="#3c7656", gaze=(-0.04 * s, -0.05), tilt=3.0, iris_size=0.9)
        face.brow(patch, [(-s * 0.07, 0.15), (s * 0.01, 0.168), (s * 0.086, 0.147)], [0.022, 0.028, 0.015],
                  "#4a2a1c", lift=0.012)
    mouth_patch = face.face_patch(skin_, HEAD, (0.0, -1.0, -0.40))
    face.mouth(mouth_patch, 0.058, smile=1.3, width=0.012, open_=0.014)


def hand(c, axis, grip=False, side=1):
    """A mitten hand at c, pointing along axis; grip curls it round an upright handle."""
    axis = np.array(axis, float)
    axis /= np.linalg.norm(axis)
    across = np.cross(axis, (0, -1, 0))
    across /= max(np.linalg.norm(across), 1e-6)
    parts = [S.ball(c - axis * 0.01, (0.066, 0.064, 0.068))]
    for off in (-0.042, -0.014, 0.014, 0.042):
        root = c + across * off + axis * 0.02 + (0, -0.02, 0)
        if grip:
            tip = root + axis * 0.035 + (0, -0.05, 0)
            end = tip + (-side * 0.045, 0.01, -0.004)
        else:
            tip = root + axis * 0.052 + (0, -0.016, 0)
            end = tip + (0, -0.026, -0.004) + axis * 0.004
        parts.append(S.tube([tuple(root), tuple(tip), tuple(end)], [0.026, 0.025, 0.02], sides=12, steps=14))
    thumb = [c + (-side * 0.035, -0.02, 0.02), c + (-side * 0.06, -0.06, 0.0),
             c + (-side * 0.035, -0.082, -0.022)]
    parts.append(S.tube([tuple(p) for p in thumb], [0.029, 0.026, 0.02], sides=12, steps=14))
    ob = S.fuse(parts, 0.0065, smooth=3, name="hand")
    S.paint(ob, lambda v, n: np.repeat(S.rgb("#e8a47c")[None], len(v), 0), "skin", cavity=0.55, lift=0.15,
            zenith=0.04, edge_at=12, blotch=0.02)
    return ob


def arm(s):
    wrist = (GRIP if s > 0 else ARM_L) + (-s * 0.015, 0.035, 0.06)
    shoulder, elbow = (s * 0.14, 0.0, 0.85), (s * 0.34, -0.005, 0.72)
    sleeve = S.tube([shoulder, (s * 0.22, 0.0, 0.822), elbow], [0.07, 0.088, 0.078], sides=32, steps=24)
    S.paint(sleeve, noisy("#c2a577", 2), "cloth", cavity=0.6, lift=0.35, zenith=0.1)
    band = S.torus(tuple(np.array(elbow) - (s * 0.004, 0, -0.004)), 0.078, 0.02, rot=(0, -s * 52, 0))
    S.paint(band, "#8c5a36", "cloth", cavity=0.5, lift=0.4)
    fore = S.tube([elbow, tuple(wrist)], [0.066, 0.052], sides=32, steps=18)
    S.paint(fore, lambda v, n: np.repeat(S.rgb("#eeac82")[None], len(v), 0), "skin", cavity=0.4, lift=0.1)
    cuff = S.tube([tuple(wrist - (wrist - np.array(elbow)) * 0.22),
                   tuple(wrist - (wrist - np.array(elbow)) * 0.04)],
                  [0.064, 0.062], sides=32)
    S.paint(cuff, "#7b4c2c", "satin", cavity=0.5, lift=0.6, light="#c08a55")
    c = GRIP if s > 0 else ARM_L
    return [sleeve, band, fore, cuff, hand(c, (s * 0.25, -0.1, -1.0), grip=True, side=s)]


def tunic():
    def folds(theta, i, r, z):
        k = max(0.0, (4 - i) / 4)
        return r * (1 + 0.05 * k * np.sin(8 * theta + 0.4)), z
    body = S.lathe([(0.255, 0.40), (0.25, 0.44), (0.222, 0.52), (0.196, 0.60), (0.197, 0.68), (0.215, 0.77),
                    (0.216, 0.84), (0.19, 0.905), (0.125, 0.945), (0.04, 0.96)], sides=128, wobble=folds,
                   squash=(1.0, 0.82))

    def linen(v, n):
        col = np.repeat(S.rgb("#c8ab7c")[None], len(v), 0)
        col = col * (1 + 0.05 * S.fbm(v * (1, 1, 3.0), 30.0, 2, 4) + 0.06 * S.fbm(v, 9.0, 2, 5))[:, None]
        return S.mix(col, S.rgb("#a88a5e"), 0.5 * S.smooth01((0.55 - v[:, 2]) / 0.2))
    S.paint(body, linen, "cloth", cavity=0.6, lift=0.35, zenith=0.1)
    hem = S.lathe([(0.259, 0.398), (0.263, 0.415), (0.255, 0.44)], sides=128, wobble=folds,
                  squash=(1.0, 0.82))
    S.thicken(hem, 0.01, offset=1.0)
    S.paint(hem, "#8a5c3a", "cloth", cavity=0.4, lift=0.4)
    rope = []
    for dz, ph in ((0.0, 0.0), (0.022, math.pi)):
        ring = [(0.206 * math.cos(t), 0.206 * 0.84 * math.sin(t), 0.585 + dz * 0.6 + 0.007
                 * math.sin(18 * t + ph))
                for t in np.linspace(0, 2 * math.pi, 120)]
        rope.append(S.tube(ring, [0.012] * len(ring), sides=8, steps=240, caps=False))
    ends = [[(0.07, -0.172, 0.585), (0.085, -0.19, 0.52), (0.08, -0.20, 0.47)],
            [(0.055, -0.178, 0.585), (0.04, -0.20, 0.525), (0.045, -0.21, 0.49)]]
    for e in ends:
        rope.append(S.tube(e, [0.012, 0.011, 0.014], sides=8))
    knot = S.ball((0.062, -0.176, 0.588), (0.032, 0.022, 0.028))
    for o in rope + [knot]:
        S.paint(o, noisy("#9a6b3a", 6, 0.1, 30), "cloth", cavity=0.5, lift=0.5)
    collar = S.torus((0, 0.0, 0.93), 0.12, 0.028, squash=(1.0, 0.85))
    S.paint(collar, "#a9835a", "cloth", cavity=0.5, lift=0.4)
    slit = S.tube([(0, -0.155, 0.93), (0, -0.183, 0.86), (0, -0.19, 0.79)], [0.014, 0.012, 0.006], sides=8,
                  flat=0.5)
    S.paint(slit, "#8a5c3a", "cloth", cavity=0.3, lift=0.3)
    laces = []
    for i, z in enumerate((0.885, 0.845, 0.81)):
        a, b = (-0.024, -0.19, z + 0.012), (0.024, -0.192, z - 0.012)
        for p, q in ((a, b), ((-a[0], a[1], a[2]), (-b[0], b[1], b[2]))):
            lace = S.tube([p, q], [0.006, 0.006], sides=6, steps=6)
            S.paint(lace, "#6b4528", "satin", cavity=0, lift=0.3, grain=0, blotch=0)
            laces.append(lace)
    patch = S.rbox((-0.11, -0.19, 0.50), (0.048, 0.012, 0.04), power=5, rot=(0, 10, -28))
    S.paint(patch, noisy("#9c7248", 9, 0.12, 20), "cloth", cavity=0.3, lift=0.5)
    return [body, hem, knot, collar, slit, patch] + rope + laces


def legs(s):
    hip, ankle = (s * 0.10, 0.0, 0.47), (s * 0.145, -0.015, 0.12)
    shorts = S.tube([hip, (s * 0.12, -0.004, 0.31)], [0.1, 0.088], sides=32, steps=18, caps=False)
    S.paint(shorts, noisy("#6f5442", 8), "cloth", cavity=0.6, lift=0.35)
    hem = S.torus((s * 0.12, -0.004, 0.315), 0.083, 0.016)
    S.paint(hem, "#5a4030", "cloth", cavity=0.4, lift=0.4)
    shin = S.tube([(s * 0.118, -0.004, 0.34), ankle], [0.07, 0.056], sides=32, steps=18)
    S.paint(shin, lambda v, n: np.repeat(S.rgb("#eeac82")[None], len(v), 0), "skin", cavity=0.4, lift=0.1)
    boot = S.fuse([S.tube([(s * 0.147, -0.012, 0.15), (s * 0.148, -0.015, 0.05)], [0.074, 0.082], sides=32),
                   S.ball((s * 0.152, -0.085, 0.058), (0.088, 0.122, 0.062)),
                   S.ball((s * 0.148, 0.0, 0.065), (0.08, 0.08, 0.068))], 0.008, smooth=5, name="boot")
    S.paint(boot, noisy("#83502c", 9, 0.12, 12), "satin", cavity=0.6, lift=0.55, light="#c48b52")
    fold = S.torus((s * 0.147, -0.012, 0.155), 0.07, 0.022, squash=(1.02, 1.06))
    S.paint(fold, "#9c6a3e", "satin", cavity=0.5, lift=0.6)
    sole = S.lathe([(0.05, 0.0), (0.094, 0.004), (0.097, 0.018), (0.087, 0.03)], sides=64)
    S.bent(sole, lambda v: np.stack([v[:, 0] + s * 0.151, v[:, 1] * np.where(v[:, 1] < 0, 1.95, 1.05) - 0.015,
                                     v[:, 2]], 1))
    S.paint(sole, "#44291a", "matte", cavity=0.3, lift=0.5, light="#8a6040")
    foot = [boot, fold, sole]
    for ob in [shorts, hem, shin] + foot:
        S.turn(ob, s * 7.0, "Z", (s * 0.145, -0.015, 0))
    return [shorts, hem, shin], foot


def build_body():
    groups = {}
    h, ears = head()
    groups["head"] = [h] + ears + hair()
    before = set(o.name for o in _meshes())
    features(h)
    groups["head"] += [o for o in _meshes() if o.name not in before]
    neck = S.tube([(0, 0.02, 0.90), (0, 0.0, 1.05)], [0.105, 0.115], sides=32)
    S.paint(neck, skin, "skin", cavity=0.4, lift=0.1)
    groups["head"].append(neck)
    groups["body"] = tunic()
    hips = S.ball((0, 0.0, 0.46), (0.19, 0.15, 0.11))
    S.paint(hips, noisy("#6f5442", 8), "cloth", cavity=0.6, lift=0.3)
    groups["body"].append(hips)
    for s, name in ((-1, "left"), (1, "right")):
        groups["arm_" + name] = arm(s)
        top, foot = legs(s)
        groups["body"] += top
        groups["foot_" + name] = foot
    return groups


# ------------------------------------------------------------------ things to wear

def star(n, inner, size):
    return [(size * math.cos(a) * (1 if i % 2 == 0 else inner), size * math.sin(a)
             * (1 if i % 2 == 0 else inner))
            for i, a in enumerate(np.linspace(math.pi / 2, math.pi * 2.5, 2 * n + 1)[:-1])]


def hat_wizard():
    seat = Matrix.Translation((0, 0.03, 1.645)) @ Matrix.Rotation(math.radians(-13), 4, "X") \
        @ Matrix.Rotation(math.radians(-6), 4, "Y")

    def wavy(theta, i, r, z):
        k = np.clip((r - 0.45) / 0.3, 0, 1)
        return r, z + k * (0.03 * np.sin(2 * theta - 0.5) + 0.012 * np.sin(5 * theta))
    brim = S.lathe([(0.43, 0.02), (0.55, -0.012), (0.66, -0.02), (0.73, 0.004), (0.75, 0.022)], sides=128,
                   wobble=wavy)
    S.thicken(brim, 0.035, offset=0.0)

    def bend(v):
        h = np.clip(v[:, 2] / 0.84, 0, 1)
        out = v.copy()
        out[:, 0] += 0.34 * h ** 2.6
        out[:, 1] += 0.16 * h ** 2.0
        out[:, 2] -= 0.16 * h ** 3.2
        wrinkle = 0.018 * np.sin(v[:, 2] * 34 + 3 * np.arctan2(v[:, 1],
            v[:, 0])) * np.exp(-((h - 0.55) / 0.13) ** 2)
        out[:, 0] *= 1 + wrinkle
        out[:, 1] *= 1 + wrinkle
        return out
    cone = S.lathe([(0.48, 0.0), (0.455, 0.08), (0.40, 0.17), (0.32, 0.27), (0.25, 0.37), (0.19, 0.47),
                    (0.14, 0.57), (0.10, 0.66), (0.065, 0.74), (0.035, 0.81), (0.015, 0.84)], sides=128)
    mod = cone.modifiers.new("d", "SUBSURF")
    mod.levels = mod.render_levels = 2
    mod.subdivision_type = "SIMPLE"
    S._apply(cone)
    S.bent(cone, bend)
    band = S.lathe([(0.482, 0.012), (0.474, 0.055), (0.452, 0.105)], sides=128)
    S.thicken(band, 0.014, offset=1.0)

    def felt(v, n):
        col = S.ramp(v[:, 2], [(1.6, "#2f2a62"), (2.0, "#3f3a86"), (2.45, "#5a52ab")])
        return col * (1 + 0.1 * S.fbm(v, 11.0, 3, 21))[:, None]
    parts = [brim, cone]
    for ob in parts + [band]:
        S.move(ob, seat)
    for ob in parts:
        S.paint(ob, felt, "cloth", cavity=0.55, lift=0.45, zenith=0.16, edge_at=5)
    S.paint(band, noisy("#c99a3a", 5), "satin", cavity=0.4, lift=0.6)
    emblem = S.extrude(star(5, 0.45, 0.085), 0.03, bevel=0.01, center=(0, -0.482, 0.07))
    S.move(emblem, seat)
    S.paint(emblem, "#f3c34a", "brass", cavity=0.3, lift=0.8, light="#fff3bd")
    dots = []
    for a, z, r in ((-2.05, 0.30, 0.034), (-1.0, 0.43, 0.026), (-1.85, 0.56, 0.018)):
        k = np.interp(z, [0.27, 0.37, 0.47, 0.57], [0.32, 0.25, 0.19, 0.14])
        d = S.extrude(star(4, 0.3, r * 1.4), 0.012, bevel=0.004, rot=(0, 0, math.degrees(a) + 90))
        h = z / 0.84
        S.shift(d, k * math.cos(a) * 1.02 + 0.34 * h ** 2.6, k * math.sin(a) * 1.02 + 0.16 * h ** 2.0,
                z - 0.16 * h ** 3.2)
        S.move(d, seat)
        S.paint(d, "#f6dc86", "brass", cavity=0.2, lift=0.6)
        dots.append(d)
    return parts + [band, emblem] + dots


def straw(v, n):
    a = np.arctan2(v[:, 1], v[:, 0])
    r = np.hypot(v[:, 0], v[:, 1])
    weave = np.sign(np.sin(a * 54)) * np.sign(np.sin((r + v[:, 2]) * 150))
    col = np.repeat(S.rgb("#d9b25a")[None], len(v), 0)
    col = col * (1 + 0.13 * weave + 0.08 * S.fbm(v, 13.0, 3, 31))[:, None]
    return S.mix(col, S.rgb("#b88a38"), 0.6 * S.smooth01((np.sin(r * 75) - 0.55) / 0.4))


def hat_straw():
    seat = Matrix.Translation((0, 0.035, 1.655)) @ Matrix.Rotation(math.radians(-12), 4, "X") \
        @ Matrix.Rotation(math.radians(4), 4, "Y")

    def wavy(theta, i, r, z):
        k = np.clip((r - 0.45) / 0.35, 0, 1)
        return r, z + k * (0.04 * np.sin(2 * theta + 1.2) + 0.012 * np.sin(7 * theta)) - 0.03 * k ** 2
    flat = lambda profile: [(r, z) for r, z in profile]
    brim_profile = []
    for i in range(14):
        r = 0.43 + i * 0.029
        brim_profile.append((r, 0.008 * math.sin(i * 2.4) - 0.002 * i))
    brim = S.lathe(flat(brim_profile), sides=160, wobble=wavy)
    S.thicken(brim, 0.03, offset=0.0)
    crown = S.lathe([(0.475, 0.0), (0.47, 0.07), (0.45, 0.15), (0.40, 0.225), (0.31, 0.285), (0.2, 0.32),
                     (0.08, 0.333), (0.01, 0.335)], sides=160)
    band = S.lathe([(0.478, 0.018), (0.482, 0.06), (0.468, 0.118)], sides=160)
    S.thicken(band, 0.014, offset=1.0)
    for ob in (brim, crown):
        S.move(ob, seat)
        S.paint(ob, straw, "matte", cavity=0.6, lift=0.45, zenith=0.14, edge_at=6)
    S.move(band, seat)
    S.paint(band, noisy("#b5402f", 3), "cloth", cavity=0.4, lift=0.5)
    flower = []
    centre = Vector((0.40, -0.27, 0.075))
    out = Vector((0.83, -0.55, 0.12)).normalized()
    u = Vector((0, 0, 1)).cross(out).normalized()
    w = out.cross(u)
    for k in range(9):
        a = 2 * math.pi * k / 9
        d = u * math.cos(a) + w * math.sin(a)
        petal = S.tube([tuple(centre + d * 0.02), tuple(centre + d * 0.07 + out * 0.012),
                        tuple(centre + d * 0.115)],
                       [0.02, 0.036, 0.008], sides=12, flat=0.35, up=tuple(out))
        S.paint(petal, "#f4e2c4", "satin", cavity=0.4, lift=0.3, blotch=0.02)
        flower.append(petal)
    eye_ = S.ball(tuple(centre + out * 0.025), (0.038, 0.038, 0.038))
    S.paint(eye_, noisy("#eda428", 2, 0.2, 60), "matte", cavity=0.4, lift=0.6)
    flower.append(eye_)
    for k, (a, l) in enumerate(((-0.6, 0.17), (-2.3, 0.14))):
        d = u * math.cos(a) + w * math.sin(a)
        leaf = S.tube([tuple(centre - out * 0.02), tuple(centre + d * l * 0.55), tuple(centre + d * l)],
                      [0.015, 0.045, 0.004], sides=12, flat=0.3, up=tuple(out))
        S.paint(leaf, "#5d8c3c", "satin", cavity=0.4, lift=0.6)
        flower.append(leaf)
    for ob in flower:
        S.move(ob, Matrix.Translation(centre) @ Matrix.Scale(1.4, 4) @ Matrix.Translation(-centre))
        S.move(ob, seat)
    return [brim, crown, band] + flower


def cape():
    def surface(u, v):
        a = math.pi / 2 + (u - 0.5) * math.radians(230)           # round the back, open in front
        r = 0.21 + 0.45 * v ** 0.8 + 0.055 * v * np.sin(u * math.pi * 2 * 6.5) + 0.02 * np.sin(u
            * 40) * v ** 2
        x = r * np.cos(a) * (1.0 + 0.08 * v)
        y = 0.035 + r * np.sin(a) * 0.62 + 0.05 * v
        z = 0.93 - 0.84 * v + 0.03 * np.sin(u * math.pi * 13) * v ** 3
        return x, y, z
    cloth_ob = S.sheet(surface, 160, 60)

    def red(v, n):
        col = S.ramp(v[:, 2], [(0.1, "#7e1f24"), (0.55, "#a92d2c"), (0.95, "#c2463a")])
        return col * (1 + 0.08 * S.fbm(v, 9.0, 3, 41))[:, None]
    S.thicken(cloth_ob, 0.02, offset=0.0)
    S.paint(cloth_ob, red, "cloth", cavity=0.5, lift=0.45, zenith=0.1)
    trim = []
    for edge in ([(u, 1.0) for u in np.linspace(0, 1, 160)], [(0.0, v) for v in np.linspace(0, 1, 40)],
                 [(1.0, v) for v in np.linspace(0, 1, 40)]):
        uv = np.array(edge)
        pts = np.stack(surface(uv[:, 0], uv[:, 1]), 1)
        t = S.tube([tuple(p) for p in pts], [0.022] * len(pts), sides=10, steps=len(pts) * 2)
        S.paint(t, noisy("#d9a640", 6, 0.1, 40), "brass", cavity=0.4, lift=0.7)
        trim.append(t)
    collar = S.sheet(lambda u, v: (0.2 * (1 + 0.25 * v) * np.cos(math.pi / 2 + (u - 0.5) * 3.6),
                                   0.035 + 0.15 * (1 + 0.3 * v) * np.sin(math.pi / 2 + (u - 0.5) * 3.6),
                                   0.91 + 0.15 * v * (0.5 + 0.5 * np.sin(u * math.pi))), 60, 10)
    S.thicken(collar, 0.022, offset=0.0)
    S.paint(collar, red, "cloth", cavity=0.5, lift=0.5)
    return [cloth_ob, collar] + trim


def staff():
    x, y, _ = GRIP + (0.0, -0.03, 0.0)
    shaft_pts = [(x + 0.012, y + 0.01, 0.015), (x - 0.004, y, 0.35), (x, y, 0.62), (x + 0.012, y, 1.05),
                 (x - 0.006, y, 1.42), (x + 0.02, y, 1.60)]
    shaft = S.tube(shaft_pts, [0.028, 0.03, 0.03, 0.032, 0.036, 0.042], sides=24, steps=90, grooves=5,
                   depth=0.14,
                   twist=14.0)

    def wood(v, n):
        col = np.repeat(S.rgb("#8a5a2e")[None], len(v), 0)
        grain = np.sin(np.arctan2(v[:, 1] - y, v[:, 0] - x) * 9 + v[:, 2] * 40 + 2 * S.fbm(v, 8.0, 2, 3))
        return col * (1 + 0.13 * grain + 0.08 * S.fbm(v, 20.0, 3, 5))[:, None]
    S.paint(shaft, wood, "satin", cavity=0.6, lift=0.55, light="#d4a065")
    crook = [(x + 0.02, y, 1.60), (x - 0.075, y, 1.69), (x - 0.095, y, 1.80), (x - 0.03, y, 1.875),
             (x + 0.07, y, 1.87), (x + 0.11, y, 1.79), (x + 0.085, y, 1.72)]
    curl = S.tube(crook, [0.042, 0.038, 0.033, 0.029, 0.025, 0.019, 0.01], sides=20, steps=70, grooves=4,
                  depth=0.1,
                  twist=8.0)
    S.paint(curl, wood, "satin", cavity=0.6, lift=0.55, light="#d4a065")
    out = [shaft, curl]
    crystal = S.ball((x + 0.008, y - 0.005, 1.745), (0.064, 0.064, 0.09), sub=2)
    crystal.data.polygons.foreach_set("use_smooth", np.zeros(len(crystal.data.polygons), bool))

    def light(v, n):
        lit = np.clip(n @ np.array([-0.45, -0.75, 0.45]) * 0.5 + 0.55, 0, 1)
        return S.ramp(lit, [(0.0, "#1c6fb4"), (0.45, "#36aee6"), (0.75, "#8fe4ff"), (1.0, "#eafcff")])
    S.glow(crystal, light, 1.0)
    out.append(crystal)
    for z, r in ((0.11, 0.038), (1.47, 0.048), (1.56, 0.052)):
        band = S.torus((x + (0.004 if z > 1 else 0.008), y, z), r - 0.006, 0.014)
        S.paint(band, "#d2a043", "brass", cavity=0.4, lift=0.8, light="#fff0b0")
        out.append(band)
    for k, dz in enumerate((0.0, 0.035)):
        ribbon = S.tube([(x + 0.03, y - 0.03, 1.52 - dz), (x + 0.09 + k * 0.02, y - 0.05, 1.42 - dz * 2),
                         (x + 0.075 + k * 0.05, y - 0.05, 1.31 - dz * 3)], [0.016, 0.02, 0.012], sides=10,
                         flat=0.3)
        S.paint(ribbon, ["#b5402f", "#d9a640"][k], "cloth", cavity=0.3, lift=0.5)
        out.append(ribbon)
    return out


def shield():
    c = Vector((ARM_L[0] - 0.015, ARM_L[1] - 0.125, ARM_L[2] + 0.015))
    place = Matrix.Translation(c) @ Matrix.Rotation(math.radians(-16), 4,
                                                    "Z") @ Matrix.Rotation(math.radians(-4), 4, "X")
    R = 0.265
    disc = S.lathe([(0.001, -0.052), (R * 0.35, -0.046), (R * 0.65, -0.032), (R * 0.9, -0.012), (R, 0.004),
                    (R * 0.98, 0.022), (R * 0.6, 0.012), (0.001, 0.0)], sides=128)
    mod = disc.modifiers.new("d", "SUBSURF")
    mod.levels = mod.render_levels = 2
    mod.subdivision_type = "SIMPLE"
    S._apply(disc)
    S.bent(disc, lambda v: np.stack([v[:, 0], v[:, 2], v[:, 1]], 1))   # lay it facing the viewer (-Y)
    disc.data.flip_normals()

    def planks(v, n):
        x = v[:, 0]
        board = np.floor((x + 1) / 0.093)
        col = np.repeat(S.rgb("#96602f")[None], len(v), 0)
        col = col * (1 + 0.12 * np.sin(board * 12.9) + 0.12 * np.sin(v[:, 2] * 70 + 9 * S.fbm(v, 7.0, 2,
            4) + board))[:, None]
        gap = np.abs(((x + 1) / 0.093) % 1.0 - 0.5) > 0.465
        col[gap] *= 0.5
        half = np.clip((0.62 - np.hypot(x, v[:, 2]) / R) / 0.02, 0, 1)
        paint_ = np.where((x > 0)[:, None], S.rgb("#2f6b6a"), S.rgb("#357a78")) * (1 + 0.1 * S.fbm(v, 12.0,
            3, 9))[:, None]
        return S.mix(col, paint_, half)
    S.paint(disc, planks, "satin", cavity=0.5, lift=0.5, light="#e0b070")
    out = [disc]
    rim = S.torus((0, 0, 0), R, 0.033, rot=(90, 0, 0))
    ring = S.torus((0, -0.03, 0), R * 0.63, 0.012, rot=(90, 0, 0))
    for o, col in ((rim, "#aab2bd"), (ring, "#d2a043")):
        S.paint(o, noisy(col, 12, 0.12, 18), "metal", cavity=0.7, lift=0.85, light="#ffffff", edge_at=8)
        out.append(o)
    for k in range(10):
        a = 2 * math.pi * (k + 0.5) / 10
        r = S.ball((R * math.cos(a), -0.028, R * math.sin(a)), (0.02, 0.018, 0.02), sub=3)
        S.paint(r, "#d5dbe2", "metal", cavity=0.3, lift=0.8, light="#ffffff")
        out.append(r)
    leaf = []
    for i in range(41):
        t = i / 40
        w = 0.078 * math.sin(math.pi * t ** 0.8) * (1 - 0.3 * t)
        leaf.append((w, -0.12 + 0.245 * t))
    outline = leaf + [(-x, z) for x, z in leaf[::-1][1:-1]]
    emblem = S.extrude(outline, 0.03, bevel=0.01, center=(0.0, -0.058, 0.0), rot=(0, 28, 0))
    S.paint(emblem, "#e3b13f", "brass", cavity=0.4, lift=0.8, light="#fff0b0")
    vein = S.tube([(-0.055, -0.078, -0.105), (0.0, -0.078, 0.0), (0.05, -0.076, 0.095)],
                  [0.008, 0.007, 0.003], sides=8)
    S.paint(vein, "#8c5a1f", "brass", cavity=0, lift=0.4)
    out += [emblem, vein]
    for o in out:
        S.move(o, place)
    return out


ITEMS = {"hat_wizard": hat_wizard, "hat_straw": hat_straw, "cape": cape, "staff": staff, "shield": shield}


def _meshes():
    return [o for o in bpy.context.scene.collection.objects if o.type == "MESH"]


def stage(res, samples):
    studio.setup(res, samples)
    studio.camera((0.0, 0.0, 1.22), 2.72, res, tilt=8.0, lens=135)
    studio.figurine_lights()


def render(name, out, samples=96, scale=1.0):
    S.reset()
    res = (int(RES[0] * scale), int(RES[1] * scale))
    groups = build_body()
    body = [o for g in groups.values() for o in g]
    stage(res, samples)
    if name == "body":
        beauty = studio.render()
        shadow = studio.contact_shadow(groups["foot_left"] + groups["foot_right"], body,
                                       samples=max(16, samples // 4), scale=scale)
        picture = studio.on_white(beauty, shadow)
    else:
        item = ITEMS[name]()
        for o in body:
            if name == "shield":
                o.is_holdout = True                   # what the body covers is left out
            else:
                o.hide_render = True                  # drawn whole: a hole where this body was
                                                      # would show on any other
        if name.startswith("hat"):                    # a hat still ends where a head begins, but a
            S.ball((0, 0.035, 1.35), (0.50, 0.475, 0.47), sub=6).is_holdout = True     # smooth one
        picture = studio.clean_alpha(studio.render())
        picture[..., :3] = np.minimum(picture[..., :3], 248)
    studio.save_png(Path(out) / f"{name}.png", picture)
    return picture


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default="body," + ",".join(ITEMS))
    ap.add_argument("--out", default=HERE.parent.parent / "wardrobe")
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    for name in args.only.split(","):
        render(name, args.out, args.samples, args.scale)
