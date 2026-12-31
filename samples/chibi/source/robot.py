"""Bolt, the little brass robot: samples/chibi/robot.png (front view).

    python samples/chibi/source/robot.py [--samples 96] [--scale 0.5] [--out DIR]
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
BRASS, COPPER, DARK = "#b9842a", "#b0602e", "#3b2c27"
EYE_X, EYE_Z = 0.155, 1.325


def brass(base=BRASS, seed=3, patina=0.55):
    """Painted metal: dark below, lit above, a bright band like polished brass, a touch of verdigris."""
    def fn(v, n):
        b = S.rgb(base)
        col = S.mix(b * 0.62, np.clip(b * 1.28 + 0.03, 0, 1), S.smooth01((n[:, 2] + 0.55) / 1.3))
        band = np.exp(-((n[:, 2] - 0.42) / 0.11) ** 2) * S.smooth01((-n[:, 1] + 0.2) / 0.8)
        col = S.mix(col, S.rgb("#ffe08c"), 0.55 * band)
        low = np.exp(-((n[:, 2] + 0.45) / 0.14) ** 2)
        col = S.mix(col, S.rgb("#d9822f"), 0.25 * low)                  # warm bounce light underneath
        wear = S.fbm(v, 7.0, 3, seed)
        col = col * (1 + 0.14 * wear + 0.09 * S.fbm(v, 24.0, 2, seed + 2))[:, None]
        turned = v @ np.array([[0.8, -0.3, 0.52], [0.36, 0.93, -0.02], [-0.48, 0.2, 0.85]])
        scratch = S.smooth01((S.vnoise(turned * (1.0, 1.0, 0.12), 75.0, seed + 4) - 0.62) / 0.12)
        col = S.mix(col, S.rgb("#ffdf94"), 0.45 * scratch * S.smooth01((S.fbm(v, 5.0, 2,
            seed + 7) - 0.05) / 0.2))
        chip = S.smooth01((S.fbm(v, 19.0, 3, seed + 11) - 0.36) / 0.1)
        col = S.mix(col, S.rgb("#5a3418"), 0.5 * chip)
        green = S.smooth01((S.fbm(v, 11.0, 3, seed + 9) - 0.22) / 0.2) * S.smooth01((0.15 - n[:, 2]) / 0.5)
        return S.mix(col, S.rgb("#5f8a6c"), patina * green)
    return fn


def metal(ob, base=BRASS, seed=3, patina=0.55, **kw):
    opts = dict(cavity=0.85, lift=0.75, zenith=0.05, grain=0.05, blotch=0.03, light="#fff0b6", edge_at=4.5,
                shade="#4a2710")
    opts.update(kw)
    return S.paint(ob, brass(base, seed, patina), "brass", **opts)


def rubber(ob):
    return S.paint(ob, DARK, "satin", cavity=0.6, lift=0.55, light="#8d6a55", zenith=0.12)


def surface_point(center, half, p, ang, k):
    """A point of a superellipsoid at azimuth ang and height fraction k (-1..1)."""
    s = (1 - abs(k) ** p) ** (1 / p)
    c, n = math.cos(ang), math.sin(ang)
    return (center[0] + half[0] * s * math.copysign(abs(c) ** (2 / p), c),
            center[1] + half[1] * s * math.copysign(abs(n) ** (2 / p), n),
            center[2] + half[2] * k)


def rivet(at, r=0.018, col="#d9a847"):
    b = S.ball(at, (r, r, r), sub=3)
    return metal(b, col, patina=0, lift=0.8)


HEAD_C, HEAD_H, HEAD_P = (0.0, 0.0, 1.35), (0.46, 0.39, 0.375), 3.0


def head():
    out = [metal(S.rbox(HEAD_C, HEAD_H, power=HEAD_P, sub=6), seed=4)]
    seam = [surface_point(HEAD_C, (0.465, 0.395, 0.375), HEAD_P, a, 0.70) for a in np.linspace(0,
        2 * math.pi, 73)]
    out.append(metal(S.tube(seam, [0.014] * len(seam), sides=10, steps=290, caps=False), COPPER, patina=0.2))
    for i in range(16):
        a = 2 * math.pi * (i + 0.5) / 16
        out.append(rivet(surface_point(HEAD_C, (0.468, 0.398, 0.375), HEAD_P, a, 0.80), 0.017))
    # the face screen: dark glass in a brass frame
    screen = S.rbox((0.0, -0.352, 1.315), (0.345, 0.062, 0.215), power=6, sub=6)

    def glass(v, n):
        col = np.repeat(S.rgb("#121a26")[None], len(v), 0)
        d = (v[:, 0] * 0.55 + (v[:, 2] - 1.315)) - 0.2
        col = S.mix(col, S.rgb("#2e4260"), 0.8 * np.exp(-(d / 0.05) ** 2))
        col = S.mix(col, S.rgb("#23334e"), 0.7 * np.exp(-((d + 0.12) / 0.018) ** 2))
        return S.mix(col, S.rgb("#0b0f17"), 0.6 * S.smooth01((1.25 - v[:, 2]) / 0.15))
    S.paint(screen, glass, "gloss", cavity=0, lift=0.1, zenith=0, grain=0, blotch=0)
    out.append(screen)
    frame = []
    for i in range(65):
        a = 2 * math.pi * i / 64
        c, s = math.cos(a), math.sin(a)
        x = 0.352 * math.copysign(abs(c) ** (2 / 6), c)
        z = 1.315 + 0.224 * math.copysign(abs(s) ** (2 / 6), s)
        frame.append((x, -0.388, z))
    out.append(metal(S.tube(frame, [0.036] * len(frame), sides=20, steps=256, caps=False, flat=0.8),
                     "#d29c38",
                     patina=0.15))
    for x, z in ((-0.385, 1.315), (0.385, 1.315)):
        out.append(rivet((x, -0.36, z), 0.022))
    return out


def eyes():
    out = []
    for s in (-1, 1):
        iris = S.ball((s * EYE_X, -0.418, EYE_Z), (0.078, 0.022, 0.096), sub=5)

        def light(v, n, cx=s * EYE_X):
            d = np.hypot((v[:, 0] - cx) / 0.078, (v[:, 2] - EYE_Z) / 0.096)
            return S.ramp(d, [(0.0, "#f2fff8"), (0.3, "#a8fff0"), (0.68, "#3fe3dc"), (1.0, "#14a3b4")])
        S.glow(iris, light, 1.05)
        catch = S.ball((s * EYE_X - 0.028, -0.44, EYE_Z + 0.038), (0.02, 0.006, 0.022), sub=3)
        S.glow(catch, "#f4fffd", 1.0)
        out += [iris, catch]
    smile = [(x, -0.418, 1.185 - 0.022 * (1 - (x / 0.052) ** 2)) for x in np.linspace(-0.052, 0.052, 9)]
    mouth = S.tube(smile, [0.011] * 9, sides=10, steps=40)
    S.glow(mouth, "#38c6c2", 0.95)
    for s in (-1, 1):                                     # two little lights on the cheeks
        dot = S.ball((s * 0.27, -0.413, 1.205), (0.022, 0.006, 0.016), sub=3)
        S.glow(dot, "#e06a4a", 0.8)
        out.append(dot)
    return out + [mouth]


def ears():
    out = []
    for s in (-1, 1):
        prof = [(0.02, 0.0), (0.135, 0.005), (0.14, 0.04), (0.115, 0.055), (0.085, 0.06), (0.07, 0.085),
                (0.045, 0.092), (0.01, 0.094)]
        disc = S.lathe(prof, sides=64)
        S.move(disc, Matrix.Translation((s * 0.445, 0.0, 1.32)) @ Matrix.Rotation(math.radians(s * 90), 4,
            "Y"))
        out.append(metal(disc, COPPER, seed=7))
        ring = S.torus((s * 0.503, 0.0, 1.32), 0.075, 0.014, rot=(0, 90, 0))
        out.append(metal(ring, "#d9a643", patina=0.1))
        bolt = S.rbox((s * 0.542, 0.0, 1.32), (0.012, 0.05, 0.011), power=4)
        out.append(rubber(bolt))
    return out


def antenna():
    out = []
    collar = S.lathe([(0.10, 1.70), (0.105, 1.735), (0.075, 1.75), (0.05, 1.775), (0.02, 1.78)], sides=48)
    out.append(metal(collar, COPPER))
    coil = [(0.034 * math.cos(t), 0.034 * math.sin(t), 1.77 + t * 0.0062) for t in np.linspace(0,
        8 * math.pi, 120)]
    out.append(metal(S.tube(coil, [0.014] * len(coil), sides=10, steps=360), "#cfae6a", patina=0))
    cup = S.lathe([(0.02, 1.915), (0.05, 1.93), (0.062, 1.955), (0.05, 1.965)], sides=40)
    out.append(metal(cup, COPPER))
    bulb = S.ball((0, 0, 2.02), (0.078, 0.078, 0.078), sub=5)

    def light(v, n):
        front = np.clip((-n[:, 1] - 0.1) * 0.9 + 0.35 * n[:, 2], 0, 1)
        return S.ramp(front, [(0.0, "#e05a1e"), (0.45, "#ff9a2a"), (0.8, "#ffd05a"), (1.0, "#fff2b8")])
    S.glow(bulb, light, 1.0)
    out.append(bulb)
    return out


def neck():
    profile = []
    for i in range(9):
        z = 0.90 + i * 0.019
        profile += [(0.155, z), (0.135, z + 0.0095)]
    ring = S.lathe(profile, sides=64)
    return [rubber(ring)]


def body():
    out = []
    shell = S.lathe([(0.11, 0.425), (0.22, 0.445), (0.295, 0.50), (0.33, 0.60), (0.33, 0.70), (0.305, 0.80),
                     (0.255, 0.875), (0.17, 0.92), (0.09, 0.93)], sides=128, squash=(1.0, 0.86))
    out.append(metal(shell, seed=5))
    for z, r in ((0.515, 0.308), (0.835, 0.29)):
        band = S.torus((0, 0, z), r, 0.02, squash=(1.0, 0.86))
        out.append(metal(band, COPPER, patina=0.3))
        for i in range(14):
            a = 2 * math.pi * (i + 0.25) / 14
            out.append(rivet(((r + 0.014) * math.cos(a), (r + 0.014) * 0.86 * math.sin(a), z), 0.014))
    plate = S.rbox((0.0, -0.262, 0.68), (0.165, 0.04, 0.132), power=5)
    out.append(metal(plate, "#c28f34", seed=9))
    for x in (-0.128, 0.128):
        for z in (0.58, 0.78):
            out.append(rivet((x, -0.303, z), 0.016))
    dial = S.torus((0.0, -0.31, 0.715), 0.07, 0.019, rot=(90, 0, 0))
    out.append(metal(dial, "#d9a643", patina=0.1))
    face = S.ball((0.0, -0.298, 0.715), (0.064, 0.02, 0.064), sub=4)

    def lens(v, n):
        d = np.hypot(v[:, 0], v[:, 2] - 0.715) / 0.064
        return S.ramp(d, [(0.0, "#e8fff6"), (0.45, "#7ef0dd"), (1.0, "#1f9fa6")])
    S.glow(face, lens, 0.95)
    needle = S.tube([(0.0, -0.323, 0.715), (0.032, -0.323, 0.748)], [0.008, 0.003], sides=8)
    hub = S.ball((0.0, -0.322, 0.715), (0.014, 0.01, 0.014), sub=3)
    out += [face, rubber(needle), rubber(hub)]
    for x, col in ((-0.05, "#c4452e"), (0.05, "#e8d9ae")):
        b = S.ball((x, -0.30, 0.597), (0.024, 0.018, 0.024), sub=4)
        S.paint(b, col, "gloss", cavity=0.2, lift=0.6, blotch=0)
        out.append(b)
    for x in (-0.12, 0.12):
        slot = S.rbox((x * 0.9, -0.297, 0.645), (0.03, 0.012, 0.007), power=4)
        out.append(rubber(slot))
    hips = S.lathe([(0.10, 0.37), (0.19, 0.385), (0.205, 0.425), (0.17, 0.45)], sides=64, squash=(1.0, 0.86))
    out.append(rubber(hips))
    return out


def hose(pts, r, folds=6.5):
    """A bellows limb: a tube whose radius ripples."""
    n = len(pts) - 1
    ob = S.tube(pts, [r] * len(pts), sides=40, steps=90, caps=False,
                shape=lambda s, th: np.full(len(th), 1 + 0.17 * math.sin(s * folds * 2 * math.pi * n / 2)))
    return rubber(ob)


def arm(s):
    shoulder, elbow, wrist = (s * 0.31, 0.0, 0.81), (s * 0.455, -0.01, 0.685), (s * 0.505, -0.05, 0.545)
    out = [metal(S.ball(shoulder, (0.092, 0.092, 0.092)), seed=11)]
    if s > 0:
        star = [(0.052 * math.cos(a) * (1 if i % 2 == 0 else 0.45), 0.052 * math.sin(a)
                 * (1 if i % 2 == 0 else 0.45))
                for i, a in enumerate(np.linspace(math.pi / 2, math.pi / 2 + 2 * math.pi, 11)[:-1])]
        badge = S.extrude(star, 0.02, center=(s * 0.33, -0.092, 0.815), bevel=0.006, rot=(0, 0, 14))
        S.paint(badge, "#c4452e", "satin", cavity=0.2, lift=0.8, blotch=0.05)
        out.append(badge)
    else:
        out.append(rivet((s * 0.345, -0.088, 0.815), 0.022, "#c4773a"))
    out.append(hose([shoulder, elbow, wrist], 0.052))
    cuff = S.tube([(s * 0.50, -0.043, 0.565), (s * 0.515, -0.058, 0.50)], [0.082, 0.09], sides=48, flat=1.0)
    out.append(metal(cuff, "#c7902f", seed=12))
    c = np.array([s * 0.53, -0.068, 0.442])
    parts = [S.ball(c, (0.09, 0.083, 0.076))]
    for dx, dy in ((-0.055, 0.01), (0.055, 0.01), (-s * 0.01, -0.06)):     # two fingers and a thumb
        tip = c + (dx * 1.1, dy * 1.15, -0.12)
        parts.append(S.tube([tuple(c + (dx * 0.5, dy * 0.45, -0.025)), tuple(c + (dx * 1.18, dy * 1.15,
            -0.075)),
                             tuple(tip)], [0.038, 0.035, 0.026], sides=16, steps=16))
    claw = S.fuse(parts, 0.007, smooth=3, name="claw")
    out.append(metal(claw, "#b9842a", seed=13))
    out.append(metal(S.torus(tuple(c + (0, 0, 0.038)), 0.07, 0.013), COPPER, patina=0.3))
    return out


def leg(s):
    out = [hose([(s * 0.135, 0.0, 0.40), (s * 0.165, -0.01, 0.30), (s * 0.19, -0.02, 0.185)], 0.066, folds=4)]
    foot = []
    boot = S.fuse([S.rbox((s * 0.20, -0.055, 0.108), (0.125, 0.165, 0.074), power=2.8),
                   S.ball((s * 0.195, -0.01, 0.15), (0.098, 0.105, 0.062))], 0.008, smooth=4, name="boot")
    foot.append(metal(boot, seed=14))
    sole = S.rbox((s * 0.20, -0.058, 0.035), (0.138, 0.18, 0.036), power=5)
    foot.append(rubber(sole))
    toe = [(s * 0.20 + 0.117 * math.cos(a), -0.055 + 0.15 * math.sin(a),
            0.093) for a in np.linspace(math.pi, 2 * math.pi, 25)]
    foot.append(metal(S.tube(toe, [0.012] * 25, sides=8, steps=80), COPPER, patina=0.2))
    foot.append(metal(S.torus((s * 0.19, -0.015, 0.19), 0.088, 0.018), COPPER, patina=0.2))
    for x in (-0.055, 0.055):
        foot.append(rivet((s * 0.20 + x, -0.212, 0.13), 0.016))
    return out, foot


def build():
    groups = {"head": head() + ears(), "antenna": antenna(), "body": neck() + body()}
    groups["head"] += eyes()
    for s, name in ((-1, "left"), (1, "right")):
        groups["arm_" + name] = arm(s)
        hose_, foot = leg(s)
        groups["body"] += hose_
        groups["foot_" + name] = foot
    marks = {"eye_left": (-EYE_X, -0.43, EYE_Z), "eye_right": (EYE_X, -0.43, EYE_Z), "bulb": (0, -0.07, 2.02),
             "dial": (0, -0.31, 0.715), "antenna_base": (0, 0, 1.76)}
    return groups, marks


def stage(res, samples):
    studio.setup(res, samples)
    studio.camera((0.0, 0.0, 1.065), 2.47, res, tilt=9.0, lens=135)
    studio.figurine_lights(0.97)


def render(out, samples=96, scale=1.0):
    S.reset()
    res = (int(1024 * scale), int(1024 * scale))
    groups, marks = build()
    stage(res, samples)
    lamp = studio.point_light(marks["bulb"], (1.0, 0.6, 0.2), 0.5, radius=0.1)
    for o in groups["antenna"][-1:]:
        o.visible_shadow = False
    beauty = studio.render()
    lamp.hide_render = True
    shadow = studio.contact_shadow(groups["foot_left"] + groups["foot_right"],
                                   [o for g in groups.values() for o in g],
                                   samples=max(16, samples // 4), scale=scale)
    picture = studio.on_white(beauty, shadow)
    studio.save_png(Path(out) / "robot.png", picture)
    return picture


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=HERE.parent)
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    render(args.out, args.samples, args.scale)
