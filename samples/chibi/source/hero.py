"""Pip, the lantern traveller: samples/chibi/hero.png (3/4 view, facing right).

    python samples/chibi/source/hero.py [--samples 96] [--scale 0.5] [--out DIR]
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
YAW = 30.0                                  # turned towards screen right
HEAD = np.array([0.0, 0.0, 1.30])
HAND_FAR = np.array([0.49, -0.20, 0.70])      # holds the lantern (screen right)
HAND_NEAR = np.array([-0.435, -0.07, 0.565])


def skin_tone(v, n):
    col = np.repeat(S.rgb("#f2b48c")[None], len(v), 0)
    col = S.mix(col, S.rgb("#e89673"), 0.5 * S.smooth01((HEAD[2] - 0.22 - v[:, 2]) / 0.2))   # jaw and neck
    for c in ((-0.245, -0.36, 1.19), (0.245, -0.36, 1.19)):
        col = face.blush(v, col, [c], radius=(0.12, 0.08))
    nose = np.linalg.norm(v - (0.0, -0.45, 1.215), axis=1)
    col = S.mix(col, S.rgb("#ef9b7c"), 0.55 * np.clip(1 - nose / 0.085, 0, 1))
    for x, z in ((-0.17, 1.30), (0.17, 1.30)):            # soft shading round the eyes
        d = np.hypot((v[:, 0] - x) / 0.13, (v[:, 2] - z - 0.02) / 0.11)
        col = S.mix(col, S.rgb("#d48a6e"), 0.35 * np.clip(1.25 - d, 0, 1) * (v[:, 1] < -0.2))
    d = np.hypot((v[:, 0] - 0.028) / 0.035, (v[:, 2] - 1.19) / 0.03)
    col = S.mix(col, S.rgb("#c97a5c"), 0.45 * np.clip(1.2 - d, 0, 1) * (v[:, 1] < -0.35))
    rng = np.random.default_rng(5)
    for side in (-1, 1):
        for _ in range(9):
            c = (side * (0.16 + 0.1 * rng.random()), -0.39, 1.19 + 0.05 * rng.random())
            d = np.hypot(v[:, 0] - c[0], v[:, 2] - c[2])
            col = S.mix(col, S.rgb("#b8684a"), 0.55 * np.clip(1 - d / 0.011, 0, 1) * (v[:, 1] < -0.25))
    return col


def head():
    parts = [
        S.ball((0, 0.01, 1.33), (0.455, 0.43, 0.43)),
        S.ball((0, -0.05, 1.21), (0.40, 0.36, 0.30)),
        S.ball((-0.18, -0.21, 1.19), (0.17, 0.155, 0.145)),
        S.ball((0.18, -0.21, 1.19), (0.17, 0.155, 0.145)),
        S.ball((0, -0.225, 1.09), (0.13, 0.11, 0.1)),
        S.ball((0, -0.422, 1.215), (0.036, 0.036, 0.03)),
    ]
    h = S.fuse(parts, 0.011, smooth=10, name="head")
    S.paint(h, skin_tone, "skin", cavity=0.45, lift=0.12, zenith=0.06, grain=0.012)
    return h


def ear(sign):
    c = np.array([sign * 0.452, 0.05, 1.23])
    outer = S.ball(c, (0.055, 0.075, 0.10), rot=(0, sign * 12, -sign * 18))
    rim = S.torus(c + (sign * 0.03, -0.01, 0.005), 0.055, 0.022, squash=(0.8, 1.25), rot=(0, 90, -sign * 10))
    e = S.fuse([outer, rim], 0.008, smooth=4, name="ear")

    def tone(v, n):
        d = np.linalg.norm((v - c - (sign * 0.045, -0.012, 0.0)) * (1, 1.2, 0.85), axis=1)
        return S.mix(np.repeat(S.rgb("#f0ab85")[None], len(v), 0), S.rgb("#c96a55"),
                     np.clip(1 - d / 0.07, 0, 1))
    S.paint(e, tone, "skin", cavity=0.5, lift=0.1)
    return e


def hair_paint(v, n):
    base = S.ramp(v[:, 2], [(1.0, "#6b3019"), (1.35, "#83401d"), (1.62, "#964b21"), (1.85, "#a95a27")])
    base = base * (1 + 0.08 * S.fbm(v * (1, 1, 0.3), 16.0, 2, 3))[:, None]
    sheen = S.smooth01((n[:, 2] - 0.3) / 0.45) * S.smooth01((v[:, 2] - 1.45) / 0.15)    # painted top light
    return S.mix(base, S.rgb("#d98a3e"), 0.55 * sheen)


def lock(pts, radii, flat=0.5, grooves=7, depth=0.1, twist=0.6, up=(0, -1, 0)):
    radii = [r * 1.2 for r in radii]
    return S.tube(pts, radii, sides=40, steps=48, flat=flat * 0.95, grooves=grooves, depth=depth, twist=twist,
                  up=up)


def hair():
    out = []
    # the back and crown: a cap that stops short of the face
    cap = S.ball((0, 0.045, 1.355), (0.49, 0.455, 0.455), sub=6)

    def shape(v):
        d = v - (0, 0.045, 1.355)
        hairline = 0.205 - 0.55 * np.clip(d[:, 1] + 0.06, 0, None) - 0.1 * np.abs(d[:, 0])
        front = (d[:, 1] < -0.05) & (d[:, 2] < hairline)
        low = (d[:, 2] < -0.19)
        inward = front | low
        d[inward] *= 0.86
        swirl = np.arctan2(d[:, 0], -d[:, 1]) * 11 + d[:, 2] * 9
        d *= (1.012 + 0.022 * np.sin(swirl) * ~inward)[:, None]
        return d + (0, 0.045, 1.355)
    S.bent(cap, shape)
    out.append(cap)
    # fringe: locks sweeping from the crown across the forehead
    out.append(lock([(0.08, -0.22, 1.77), (-0.02, -0.40, 1.70), (-0.17, -0.445, 1.60), (-0.30, -0.42, 1.49),
                     (-0.41, -0.33, 1.45)], [0.085, 0.115, 0.095, 0.055, 0.004], flat=0.42, up=(0, -1, 0.3)))
    out.append(lock([(0.04, -0.25, 1.77), (0.06, -0.42, 1.68), (-0.02, -0.46, 1.57), (-0.12, -0.455, 1.49),
                     (-0.17, -0.44, 1.44)], [0.07, 0.09, 0.07, 0.035, 0.004], flat=0.4, up=(0, -1, 0.3)))
    out.append(lock([(0.10, -0.24, 1.76), (0.18, -0.40, 1.69), (0.27, -0.42, 1.58), (0.36, -0.37, 1.52),
                     (0.44, -0.27, 1.53)], [0.08, 0.10, 0.075, 0.045, 0.004], flat=0.42, up=(0, -1, 0.3)))
    out.append(lock([(0.12, -0.33, 1.73), (0.14, -0.445, 1.62), (0.12, -0.462, 1.53), (0.16, -0.45, 1.46)],
                    [0.055, 0.065, 0.04, 0.004], flat=0.42))
    out.append(lock([(-0.03, -0.18, 1.81), (0.04, -0.38, 1.735), (0.07, -0.452, 1.64),
                     (0.045, -0.465, 1.555)],
                    [0.07, 0.085, 0.055, 0.004], flat=0.4, up=(0, -1, 0.3)))
    out.append(lock([(-0.10, -0.16, 1.81), (-0.24, -0.34, 1.72), (-0.34, -0.36, 1.60), (-0.36, -0.36, 1.52)],
                    [0.07, 0.08, 0.05, 0.004], flat=0.42, up=(0, -1, 0.3)))
    # side locks in front of the ears
    for s in (-1, 1):
        out.append(lock([(s * 0.36, -0.18, 1.66), (s * 0.455, -0.20, 1.48), (s * 0.475, -0.20, 1.29),
                         (s * 0.43, -0.245, 1.13), (s * 0.40, -0.27, 1.11)],
                         [0.085, 0.09, 0.062, 0.03, 0.004],
                        flat=0.5, up=(s, -0.4, 0)))
        out.append(lock([(s * 0.42, -0.04, 1.62), (s * 0.51, -0.05, 1.45), (s * 0.50, -0.03, 1.30),
                         (s * 0.54, -0.02, 1.18)], [0.08, 0.07, 0.04, 0.004], flat=0.55, up=(s, 0, 0)))
    # back of the head: thick locks flicking out at the nape
    for i, a in enumerate((-132, -98, -64, -30, 0, 30, 64, 98, 132)):
        t = math.radians(a)
        dx, dy = math.sin(t), math.cos(t)
        flick = 0.06 + 0.03 * (i % 2)
        pts = [(0.30 * dx, 0.05 + 0.30 * dy, 1.66), (0.47 * dx, 0.05 + 0.45 * dy, 1.42),
               (0.47 * dx, 0.05 + 0.45 * dy, 1.19), ((0.47 + flick) * dx, 0.06 + (0.45 + flick) * dy,
                                                     1.07 - 0.02 * (i % 3))]
        out.append(lock(pts, [0.11, 0.13, 0.085, 0.004], flat=0.55, twist=0.3 if i % 2 else -0.3,
                        up=(dx, dy, 0)))
    # smaller strands laid over the joins, so it reads as one flowing mass
    for s in (-1, 1):
        out.append(lock([(s * 0.20, -0.20, 1.80), (s * 0.38, -0.20, 1.69), (s * 0.47, -0.14, 1.52),
                         (s * 0.47, -0.12, 1.40)], [0.05, 0.075, 0.045, 0.004], flat=0.5, up=(s, -0.3, 0.3)))
        out.append(lock([(s * 0.10, 0.1, 1.82), (s * 0.40, 0.04, 1.69), (s * 0.52, 0.03, 1.48),
                         (s * 0.52, 0.02, 1.34)], [0.06, 0.09, 0.06, 0.004], flat=0.5, up=(s, 0, 0.3)))
    mass = S.fuse(out, 0.0058, smooth=3, name="hair")
    S.paint(mass, hair_paint, "hair", cavity=0.6, lift=0.32, zenith=0.12, grain=0.02, edge_at=11,
            edge_range=20,
            light="#eaa85a", rounds=3)
    return [mass]


def eyes(h):
    skin = S.Skin(h)
    obs = []
    for s in (-1, 1):
        patch = face.face_patch(skin, HEAD, (s * 0.40, -1.0, -0.035))
        face.eye(patch, 0.089, 0.079, s, iris="#8a5424", gaze=(0.16 - 0.04 * s, -0.06), tilt=4.0,
                 iris_size=0.9)
        face.brow(patch, [(-s * 0.072, 0.152), (s * 0.008, 0.172), (s * 0.088, 0.146)],
                  [0.026, 0.033, 0.017], "#6c3216", lift=0.012)
    mouth_patch = face.face_patch(skin, HEAD, (0.0, -1.0, -0.40))
    face.mouth(mouth_patch, 0.062, smile=1.25, width=0.012, open_=0.020)
    return obs


def hat():
    tilt = Matrix.Translation((0, 0.11, 1.685)) @ Matrix.Rotation(math.radians(-17), 4, "X") \
        @ Matrix.Rotation(math.radians(5), 4, "Y")
    felt = "#2c6d6a"

    def droop(theta, i, r, z):
        k = np.clip((r - 0.36) / 0.3, 0, 1)
        return r, z + k * (0.035 * np.sin(2 * theta + 0.6) + 0.018 * np.sin(5 * theta + 1.7))
    brim = S.lathe([(0.34, 0.035), (0.43, 0.006), (0.54, -0.012), (0.615, -0.004), (0.645, 0.018)],
                   sides=128, wobble=droop, squash=(1.0, 0.97), name="brim")
    S.thicken(brim, 0.036, offset=0.0)

    def dent(theta, i, r, z):
        front_back = np.cos(theta - math.pi / 2)
        return r, z - (i >= 5) * 0.018 * (1 - front_back ** 2)
    crown = S.lathe([(0.375, 0.0), (0.372, 0.07), (0.355, 0.15), (0.315, 0.225), (0.24, 0.283), (0.15, 0.30),
                     (0.07, 0.292), (0.015, 0.285)], sides=128, wobble=dent, squash=(1.0, 0.95), name="crown")
    band = S.lathe([(0.378, 0.038), (0.388, 0.06), (0.384, 0.105), (0.367, 0.125)], sides=128,
                   squash=(1.0, 0.955), name="band")
    S.thicken(band, 0.012, offset=1.0)
    for ob, col in ((brim, felt), (crown, felt), (band, "#b4482b")):
        S.move(ob, tilt)

        def felt_paint(v, n, c=col):
            return np.repeat(S.rgb(c)[None], len(v), 0) * (1 + 0.09 * S.fbm(v, 12.0, 3, 11))[:, None]
        S.paint(ob, felt_paint, "cloth", cavity=0.55, lift=0.42, zenith=0.14, grain=0.02, edge_at=6)
    stitches = []
    for k in range(34):                                   # stitching round the brim edge
        a = 2 * math.pi * (k + 0.5) / 34
        r = 0.595
        droop_z = (r - 0.36) / 0.3 * (0.035 * math.sin(2 * a + 0.6) + 0.018 * math.sin(5 * a + 1.7))
        pts = []
        for da in (-0.03, 0.03):
            p = Vector((r * math.cos(a + da), r * 0.97 * math.sin(a + da), -0.0 + droop_z + 0.019))
            p.z += 0.007
            pts.append(tilt @ p)
        st = S.tube(pts, [0.0065, 0.0065], sides=6, steps=6, name="stitch")
        S.paint(st, "#d8c48c", "matte", cavity=0, lift=0, grain=0)
        stitches.append(st)
    # a button and a feather on the near side
    pin = tilt @ Vector((-0.34, -0.19, 0.08))
    button = S.ball(pin, (0.042, 0.042, 0.042))
    S.paint(button, "#d6a13c", "brass", cavity=0.4, lift=0.6)
    feather_objs = feather(tilt)
    return [brim, crown, band, button] + stitches, feather_objs


def feather(tilt):
    base = np.array(tilt @ Vector((-0.36, -0.14, 0.10)))
    spine = [base, base + (-0.09, 0.02, 0.145), base + (-0.17, 0.07, 0.25), base + (-0.29, 0.15, 0.30)]
    path, _, _ = S._spline(spine, 40)
    side = np.array([0.62, -0.25, 0.74])
    side /= np.linalg.norm(side)

    def fn(u, v):
        i = np.clip((u * (len(path) - 1)).astype(int), 0, len(path) - 1)
        p = path[i]
        notch = 1 - 0.28 * np.exp(-((u - 0.55) / 0.025) ** 2) - 0.2 * np.exp(-((u - 0.34) / 0.022) ** 2)
        width = 0.085 * np.sin(math.pi * np.clip(u, 0, 1) ** 0.75) ** 0.8 * notch + 0.004
        k = v * 2 - 1
        width = width * np.where(k > 0, 1.0, 0.72)
        bow = 0.018 * (1 - k * k)
        q = p + (side[None] * (k * width)[:, None]) + np.array([0.0, -1.0, 0.0])[None] * bow[:, None]
        q[:, 2] -= 0.02 * np.abs(k) * u
        return q[:, 0], q[:, 1], q[:, 2]
    vane = S.sheet(fn, 48, 15, name="feather")
    S.thicken(vane, 0.012)

    def paint(v, n):
        t = np.clip((v[:, 2] - base[2]) / 0.38, 0, 1)
        col = S.ramp(t, [(0.0, "#f0b23c"), (0.35, "#e0702c"), (0.7, "#c43f27"), (1.0, "#7c2320")])
        barbs = 0.5 + 0.5 * np.sin((v[:, 0] * 0.8 + v[:, 2]) * 150)
        return col * (0.9 + 0.14 * barbs)[:, None]
    S.paint(vane, paint, "satin", cavity=0.3, lift=0.3, zenith=0.05, grain=0.0)
    quill = S.tube([tuple(p + (0, -0.02, 0)) for p in spine], [0.011, 0.008, 0.006, 0.002], sides=8)
    S.paint(quill, "#f6dfa6", "satin", cavity=0, lift=0.2, grain=0)
    return [vane, quill]


def cloth(colour, seed=1, variation=0.07, scale=10.0):
    def fn(v, n):
        col = np.repeat(S.rgb(colour)[None], len(v), 0)
        return col * (1 + variation * S.fbm(v, scale, 3, seed))[:, None]
    return fn


def tunic():
    def folds(theta, i, r, z):
        k = max(0.0, (4 - i) / 4)
        return r * (1 + 0.05 * k * np.sin(9 * theta + 1.0)), z - 0.015 * k * (i == 0) * np.sin(9 * theta
            + 1.0)
    body = S.lathe([(0.268, 0.385), (0.262, 0.42), (0.228, 0.50), (0.198, 0.58), (0.198, 0.66), (0.218, 0.76),
                    (0.222, 0.84), (0.195, 0.91), (0.13, 0.955), (0.04, 0.975)], sides=128, wobble=folds,
                   squash=(1.0, 0.84), name="tunic")
    S.paint(body, cloth("#b4532e"), "cloth", cavity=0.6, lift=0.35, zenith=0.1)
    hem = S.lathe([(0.272, 0.383), (0.277, 0.40), (0.268, 0.425)], sides=128, wobble=folds,
                  squash=(1.0, 0.84))
    S.thicken(hem, 0.012, offset=1.0)
    S.paint(hem, "#dca647", "satin", cavity=0.4, lift=0.5)
    belt = S.lathe([(0.205, 0.545), (0.216, 0.56), (0.216, 0.60), (0.205, 0.615)], sides=128,
                   squash=(1.0, 0.85))
    S.thicken(belt, 0.02, offset=1.0)
    S.paint(belt, "#5a341f", "satin", cavity=0.5, lift=0.6, light="#b07a44")
    buckle = [S.torus((0, -0.205, 0.578), 0.042, 0.011, squash=(1.15, 1.0), rot=(90, 0, 0)),
              S.tube([(0, -0.214, 0.545), (0, -0.216, 0.61)], [0.008, 0.008], sides=8)]
    for b in buckle:
        S.paint(b, "#e2b354", "brass", cavity=0.3, lift=0.7)
    buttons = []
    for z in (0.70, 0.79):
        b = S.ball((0.0, -0.19 - 0.008 * (z < 0.75), z), (0.022, 0.014, 0.022))
        S.paint(b, "#e2b354", "brass", cavity=0.3, lift=0.7)
        buttons.append(b)
    placket = S.tube([(0, -0.185, 0.62), (0, -0.19, 0.72), (0, -0.188, 0.82), (0, -0.162, 0.90)],
                     [0.012] * 4, sides=8, flat=0.6)
    S.paint(placket, "#8c3b22", "cloth", cavity=0.3, lift=0.3)
    return [body, hem, belt, placket] + buckle + buttons + details(body), body


def stitches(skin, path, colour, length=0.018, gap=0.014, width=0.0045, lift=0.004):
    """Short sewn dashes along a path on a surface, seen from the front."""
    pts, _, _ = S._spline(path, 200)
    step = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    out = []
    at = 0.0
    while at + length < step[-1]:
        seg = [np.array([np.interp(a, step, pts[:, k]) for k in range(3)]) for a in (at, at + length / 2,
            at + length)]
        hit = [skin.hit(p, (p[0] * 1.2, p[1] - 0.05, 0.0), lift) for p in seg]
        st = S.tube([tuple(h) for h in hit], [width] * 3, sides=6, steps=6)
        S.paint(st, colour, "matte", cavity=0, lift=0, grain=0)
        out.append(st)
        at += length + gap
    return out


def details(body):
    skin = S.Skin(body)
    out = []
    for x in (-0.045, 0.045):
        out += stitches(skin, [(x, -0.2, 0.63), (x, -0.2, 0.74), (x, -0.2, 0.86)], "#f0d9a0")
    out += stitches(skin, [(-0.2, -0.1, 0.44), (-0.1, -0.2, 0.445), (0.0, -0.22, 0.45), (0.1, -0.2, 0.445),
                           (0.2, -0.1, 0.44)], "#f0d9a0")
    badge = skin.hit((0.11, -0.2, 0.75), (0.45, -1.0, 0.1), 0.012)
    ring = S.torus(tuple(badge), 0.036, 0.011, rot=(90, 0, 25))
    disc = S.ball(tuple(badge), (0.034, 0.012, 0.034), rot=(0, 0, 25))
    needle = S.tube([tuple(badge + Vector((-0.006, -0.015, -0.02))), tuple(badge + Vector((0.006, -0.017,
        0.022)))],
                    [0.008, 0.001], sides=8)
    S.paint(ring, "#d9a742", "brass", cavity=0.3, lift=0.7)
    S.paint(disc, "#efe4c8", "satin", cavity=0.2, lift=0.2, grain=0)
    S.paint(needle, "#c2382a", "satin", cavity=0, lift=0, grain=0)
    return out + [ring, disc, needle]


def scarf():
    def ring(z, R, r, lift, phase, col, squash=(1.0, 0.86)):
        u = np.linspace(0, 2 * math.pi, 41)
        pts = [(R * math.cos(t) * squash[0], R * math.sin(t) * squash[1] + 0.005,
                z + lift * math.sin(t + phase) + 0.008 * math.sin(5 * t)) for t in u]
        ob = S.tube(pts, [r * (1 + 0.14 * math.sin(3 * t + phase)) for t in u], sides=20, steps=160,
                    caps=False,
                    flat=0.85, grooves=2, depth=0.08, name="wrap")
        S.paint(ob, cloth(col, 4, 0.08, 14), "cloth", cavity=0.6, lift=0.35, zenith=0.12)
        return ob
    wraps = [ring(0.935, 0.148, 0.062, 0.022, -1.2, "#dd9f2c"), ring(0.985, 0.12, 0.052, -0.012, 0.8,
        "#e6ab36")]
    knot = S.fuse([S.ball((-0.115, -0.115, 0.93), (0.07, 0.055, 0.06)),
                   S.ball((-0.135, -0.11, 0.90), (0.05, 0.045, 0.05))], 0.01, smooth=4)
    S.paint(knot, cloth("#dd9f2c", 4), "cloth", cavity=0.6, lift=0.4)
    front = tail([(-0.12, -0.13, 0.93), (-0.15, -0.20, 0.82), (-0.14, -0.215, 0.71), (-0.17, -0.22, 0.62)],
                 [0.055, 0.062, 0.066, 0.07], flat=0.3)
    flying = tail([(-0.02, 0.11, 0.95), (-0.14, 0.25, 0.935), (-0.28, 0.33, 0.99), (-0.44, 0.40, 0.975),
                   (-0.56, 0.45, 1.01)], [0.055, 0.07, 0.078, 0.082, 0.074], flat=0.26, up=(0.2, 0, 1),
                   fringe=True)
    return wraps + [knot] + front, flying


def tail(pts, radii, flat, up=(0, -1, 0), fringe=False):
    ob = S.tube(pts, radii, sides=28, steps=40, flat=flat, up=up, grooves=3, depth=0.06, name="scarf_end")
    S.paint(ob, cloth("#dd9f2c", 6, 0.08, 14), "cloth", cavity=0.5, lift=0.35, zenith=0.1)
    out = [ob]
    end, before = np.array(pts[-1]), np.array(pts[-2])
    d = (end - before) / np.linalg.norm(end - before)
    side = np.cross(d, np.array(up, float))
    side /= np.linalg.norm(side)
    other = np.cross(d, side)
    stripe = S.tube([tuple(end - d * 0.085), tuple(end - d * 0.045)], [radii[-1] * 1.04, radii[-1] * 1.02],
                    sides=28, flat=flat * 1.12, up=up, caps=False)
    S.paint(stripe, "#b4532e", "cloth", cavity=0.3, lift=0.3)
    out.append(stripe)
    if fringe:
        across = other if abs(other[2]) > abs(side[2]) else side
        for k in range(-2, 3):
            a = end - d * 0.012 + across * (k * radii[-1] * 0.36)
            b = a + d * 0.066 + across * (k * 0.008) + np.array([0, 0, -0.01])
            f = S.tube([tuple(a), tuple(b)], [0.016, 0.009], sides=10)
            S.paint(f, "#c8871f", "cloth", cavity=0.2, lift=0.4)
            out.append(f)
    return out


def arm(shoulder, elbow, wrist, grip_dir, holding):
    """A sleeve with a cuff and a mitten hand; grip_dir is where the fingers point."""
    sleeve = S.tube([shoulder, elbow, wrist], [0.088, 0.072, 0.066], sides=32, steps=30, name="sleeve")
    S.paint(sleeve, cloth("#b4532e", 2), "cloth", cavity=0.6, lift=0.35, zenith=0.1)
    w, d = np.array(wrist, float), np.array(grip_dir, float)
    d /= np.linalg.norm(d)
    axis = w - np.array(elbow, float)
    axis /= np.linalg.norm(axis)
    cuff_pts = [tuple(w - axis * 0.052), tuple(w + axis * 0.006)]
    cuff = S.tube(cuff_pts, [0.08, 0.078], sides=32, caps=True, flat=1.0, name="cuff")
    S.paint(cuff, "#e9d3a3", "cloth", cavity=0.4, lift=0.45)
    palm_c = w + axis * 0.07
    side = np.cross(axis, d)
    side /= max(np.linalg.norm(side), 1e-6)
    parts = [S.ball(palm_c, (0.064, 0.062, 0.07))]
    for k, off in enumerate((-0.042, -0.014, 0.014, 0.042)):
        root = palm_c + axis * 0.02 + side * off
        if holding:                                      # fingers curled round the handle
            tip = root + d * 0.05 + axis * 0.045
            end = tip - d * 0.035 + axis * 0.02
        else:                                             # relaxed, curling a little
            tip = root + axis * 0.047 + d * 0.022
            end = tip + axis * 0.004 + d * 0.028
        parts.append(S.tube([tuple(root), tuple(tip), tuple(end)], [0.026, 0.025, 0.02], sides=12, steps=14))
    thumb = [palm_c - side * 0.045, palm_c - side * 0.055 + d * 0.045 + axis * 0.02,
             palm_c - side * 0.03 + d * 0.062 + axis * 0.045]
    parts.append(S.tube([tuple(p) for p in thumb], [0.028, 0.025, 0.019], sides=12, steps=14))
    hand = S.fuse(parts, 0.0065, smooth=3, name="hand")
    S.paint(hand, lambda v, n: np.repeat(S.rgb("#eea884")[None], len(v), 0), "skin", cavity=0.55, lift=0.15,
            zenith=0.04, edge_at=12)
    return [sleeve, cuff, hand]


def legs():
    out = {}
    for s, x, y in ((-1, -0.206, 0.035), (1, 0.218, -0.045)):     # apart, so a stride does not collide
        leg = S.tube([(s * 0.102, 0.0, 0.47), (x * 0.86, y * 0.6, 0.30), (x, y, 0.16)], [0.095, 0.08, 0.07],
                     sides=32, steps=26)
        S.paint(leg, cloth("#4c5873", 8), "cloth", cavity=0.6, lift=0.35)
        ankle = S.tube([(x, y, 0.20), (x, y, 0.06)], [0.078, 0.083], sides=32)
        toe = S.ball((x, y - 0.072, 0.064), (0.084, 0.122, 0.067))
        heel = S.ball((x, y + 0.018, 0.07), (0.078, 0.074, 0.074))
        boot = S.fuse([ankle, toe, heel], 0.008, smooth=5, name="boot")
        S.paint(boot, cloth("#7b4a28", 9, 0.12, 12), "satin", cavity=0.6, lift=0.55, light="#c48b52")
        cuff = S.torus((x, y, 0.19), 0.072, 0.025, squash=(1.02, 1.05))
        S.paint(cuff, "#9a6438", "satin", cavity=0.5, lift=0.6)
        sole = S.lathe([(0.046, 0.0), (0.09, 0.004), (0.093, 0.02), (0.083, 0.034)], sides=64, name="sole")
        S.bent(sole, lambda v: np.stack([v[:, 0] + x, v[:, 1] * np.where(v[:, 1] < 0, 1.95, 1.05) + y,
                                         v[:, 2]], 1))
        S.paint(sole, "#3f2719", "matte", cavity=0.3, lift=0.5, light="#8a6040")
        lace = S.torus((x, y - 0.01, 0.135), 0.076, 0.012, squash=(1.02, 1.08), rot=(-8, 0, 0))
        S.paint(lace, "#e0b060", "satin", cavity=0.3, lift=0.4)
        foot = [boot, cuff, sole, lace]
        for ob in [leg] + foot:
            S.turn(ob, s * 9.0, "Z", (x, y, 0))
        out["leg_near" if s < 0 else "leg_far"] = [leg]
        out["foot_near" if s < 0 else "foot_far"] = foot
    hips = S.ball((0, 0.0, 0.46), (0.19, 0.15, 0.12))
    S.paint(hips, cloth("#4c5873", 8), "cloth", cavity=0.6, lift=0.3)
    out["hips"] = [hips]
    return out


def satchel(body):
    skin = S.Skin(body)
    bag = S.rbox((-0.268, -0.035, 0.47), (0.066, 0.11, 0.096), power=5, rot=(0, 9, -16))
    flap = S.rbox((-0.289, -0.042, 0.513), (0.063, 0.117, 0.054), power=4.5, rot=(0, 9, -16))
    S.paint(bag, cloth("#94592f", 12, 0.12, 14), "satin", cavity=0.6, lift=0.6, light="#d49a5c")
    S.paint(flap, cloth("#7d4626", 13, 0.12, 14), "satin", cavity=0.6, lift=0.6, light="#c4854c")
    knob = S.ball((-0.355, -0.07, 0.49), (0.022, 0.022, 0.022))
    S.paint(knob, "#e2b354", "brass", cavity=0.3, lift=0.7)
    pts = []
    for x, z in ((-0.27, 0.56), (-0.17, 0.64), (-0.06, 0.73), (0.05, 0.81), (0.14, 0.885)):
        d = Vector((x * 0.9, -1.0, 0.05)).normalized()
        pts.append(tuple(skin.hit((x, 0.0, z), d, 0.012)))
    pts = [(-0.30, -0.10, 0.54)] + pts + [(0.17, -0.06, 0.93), (0.17, 0.06, 0.95)]
    strap = S.tube(pts, [0.026] * len(pts), sides=12, flat=0.35, up=(0, -1, 0), steps=70)
    S.paint(strap, "#6e3f22", "satin", cavity=0.4, lift=0.5, light="#b88050")
    return [bag, flap, knob, strap]


def backpack():
    bag = S.rbox((0.0, 0.265, 0.685), (0.17, 0.115, 0.17), power=4.5)
    S.paint(bag, cloth("#6f7a41", 14, 0.12, 12), "cloth", cavity=0.6, lift=0.45)
    pocket = S.rbox((-0.17, 0.27, 0.64), (0.035, 0.07, 0.085), power=4)
    S.paint(pocket, cloth("#5d672f", 15), "cloth", cavity=0.5, lift=0.45)
    roll = S.tube([(-0.235, 0.255, 0.885), (0.235, 0.255, 0.885)], [0.082, 0.082], sides=40, steps=80,
                  caps=False)

    def plaid(v, n):
        col = np.repeat(S.rgb("#a8412f")[None], len(v), 0)
        stripe = (np.abs(((v[:, 0] * 11.0) % 1.0) - 0.5) < 0.12)
        col[stripe] = S.rgb("#e6b95a")
        return col * (1 + 0.06 * S.fbm(v, 14.0, 2, 2))[:, None]
    S.paint(roll, plaid, "cloth", cavity=0.5, lift=0.3)
    ends = []
    for x in (-0.236, 0.236):
        disc = S.ball((x, 0.255, 0.885), (0.012, 0.079, 0.079))
        S.paint(disc, "#7e2f24", "cloth", cavity=0, lift=0)
        u = np.linspace(0, 4.2 * math.pi, 60)
        coil = [(x + math.copysign(0.012, x), 0.255 + 0.072 * (1 - t / 17) * math.cos(t),
                 0.885 + 0.072 * (1 - t / 17) * math.sin(t)) for t in u]
        spiral = S.tube(coil, [0.009] * len(coil), sides=8, steps=120)
        S.paint(spiral, "#c2553c", "cloth", cavity=0, lift=0.5)
        ends += [disc, spiral]
    straps = []
    for x in (-0.11, 0.11):
        st = S.torus((x, 0.255, 0.885), 0.086, 0.014, rot=(0, 90, 0))
        S.paint(st, "#5a341f", "satin", cavity=0.3, lift=0.5)
        straps.append(st)
    return [bag, pocket, roll] + ends + straps


def lantern():
    """Hangs from the far hand. Returns (objects, the flame's place, the grip)."""
    x, y, z = HAND_FAR + (0.03, -0.045, -0.035)
    brass, dark = "#c08a2e", "#8c5a1f"
    handle = S.torus((x, y, z - 0.035), 0.05, 0.012, rot=(90, 0, -25))
    cap = S.lathe([(0.012, z - 0.078), (0.036, z - 0.083), (0.05, z - 0.108), (0.10, z - 0.142),
                   (0.112, z - 0.16), (0.09, z - 0.17)], sides=64, center=(x, y, 0))
    knob = S.ball((x, y, z - 0.082), (0.028, 0.028, 0.024))
    glass = S.lathe([(0.066, z - 0.17), (0.084, z - 0.20), (0.091, z - 0.24), (0.084, z - 0.285),
                     (0.068, z - 0.31)], sides=64, center=(x, y, 0))

    def flame(v, n):
        dz = (v[:, 2] - (z - 0.25)) / 0.07
        ang = np.arctan2(v[:, 1] - y, v[:, 0] - x)
        front = np.clip(np.cos(ang + math.pi / 2 + 0.35), 0, 1)
        core = np.clip(1.15 - np.sqrt(dz ** 2 + (1 - front) ** 2 * 5.0), 0, 1)
        return S.ramp(core, [(0.0, "#d0701c"), (0.35, "#f79a26"), (0.65, "#ffc247"), (1.0, "#fff3b0")])
    S.glow(glass, flame, 1.05)
    posts = []
    for k in range(4):
        a = math.radians(-70 + 90 * k)
        c, s = math.cos(a), math.sin(a)
        p = S.tube([(x + 0.083 * c, y + 0.083 * s, z - 0.165), (x + 0.102 * c, y + 0.102 * s, z - 0.24),
                    (x + 0.083 * c, y + 0.083 * s, z - 0.315)], [0.012] * 3, sides=8)
        posts.append(p)
    hoop = S.torus((x, y, z - 0.24), 0.097, 0.007)
    base = S.lathe([(0.072, z - 0.308), (0.102, z - 0.322), (0.104, z - 0.34), (0.08, z - 0.352),
                    (0.044, z - 0.36), (0.03, z - 0.385), (0.012, z - 0.39)], sides=64, center=(x, y, 0))
    for ob, col in [(handle, brass), (cap, brass), (knob, brass), (base, brass),
                    (hoop, dark)] + [(p, dark) for p in posts]:
        S.paint(ob, col, "brass", cavity=0.5, lift=0.75, zenith=0.22, light="#ffe9a8", edge_at=7)
    tassel = []
    for dx in (-0.012, 0.012):
        t = S.tube([(x, y, z - 0.388), (x + dx, y, z - 0.425), (x + dx * 2.2, y - 0.004, z - 0.465)],
                   [0.012, 0.014, 0.006], sides=10)
        S.paint(t, "#b4482b", "cloth", cavity=0.3, lift=0.4)
        tassel.append(t)
    return [handle, cap, knob, glass, hoop, base] + posts + tassel, (x, y, z - 0.245), (x, y, z)


def build():
    """Every object, grouped by the part of the rig it belongs to."""
    groups = {}
    h = head()
    groups["head"] = [h] + [ear(-1), ear(1)] + hair()
    before = set(o.name for o in _meshes())
    eyes(h)
    groups["head"] += [o for o in _meshes() if o.name not in before]
    neck = S.tube([(0, 0.02, 0.90), (0, 0.0, 1.05)], [0.11, 0.12], sides=32)
    S.paint(neck, skin_tone, "skin", cavity=0.4, lift=0.1)
    groups["head"].append(neck)
    groups["hat"], groups["feather"] = hat()
    groups["body"], body = tunic()
    wraps, flying = scarf()
    groups["body"] += wraps
    groups["scarf_end"] = flying
    groups.update(legs())
    groups["body"] += groups.pop("hips") + groups.pop("leg_near") + groups.pop("leg_far")
    groups["body"] += satchel(body) + backpack()
    groups["arm_near"] = arm((-0.175, 0.005, 0.855), (-0.33, 0.015, 0.70),
                             tuple(HAND_NEAR + (0.01, 0.0, 0.065)),
                             (0.35, -0.9, -0.1), holding=False)
    groups["arm_far"] = arm((0.175, -0.01, 0.855), (0.335, -0.07, 0.69),
                            tuple(HAND_FAR + (-0.055, 0.035, 0.012)),
                            (0.2, -0.85, -0.45), holding=True)
    items, flame, grip = lantern()
    groups["lantern"] = items
    marks = {"flame": flame, "grip": grip}
    return groups, marks


def _meshes():
    return [o for o in bpy.context.scene.collection.objects if o.type == "MESH"]


def stage(res, samples):
    studio.setup(res, samples)
    studio.camera((0.0, 0.0, 1.06), 2.45, res, tilt=9.0, lens=135)
    studio.figurine_lights()


def turned(groups, marks):
    rot = Matrix.Rotation(math.radians(YAW), 4, "Z")
    for obs in groups.values():
        for o in obs:
            S.move(o, rot)
    return {k: tuple(rot @ Vector(v)) for k, v in marks.items()}


def render(out, samples=96, scale=1.0):
    S.reset()
    res = (int(1024 * scale), int(1024 * scale))
    groups, marks = build()
    marks = turned(groups, marks)
    stage(res, samples)
    lamp = studio.point_light(marks["flame"], (1.0, 0.55, 0.18), 0.9, radius=0.05)
    for o in groups["lantern"]:                       # the glass does not shade its own flame
        if o.data.materials and o.data.materials[0].name.startswith("glow"):
            o.visible_shadow = False
    beauty = studio.render()
    lamp.hide_render = True
    shadow = studio.contact_shadow(groups["foot_near"] + groups["foot_far"],
                                   [o for g in groups.values() for o in g],
                                   samples=max(16, samples // 4), scale=scale)
    picture = studio.on_white(beauty, shadow)
    studio.save_png(Path(out) / "hero.png", picture)
    return picture


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=HERE.parent)
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    render(args.out, args.samples, args.scale)
