"""Clover, the bunny who sells flowers in the village: samples/scene/bunny.png (3/4 view, facing left).

    python samples/chibi/source/bunny.py [--samples 96] [--scale 0.5] [--out DIR]
Needs Blender as a Python module (pip install bpy); only the sample art uses it.
"""
import argparse
import math
from pathlib import Path

import bpy                                  # first: it brings mathutils
import numpy as np
from mathutils import Matrix, Vector
from scipy.interpolate import PchipInterpolator

import face
import sculpt as S
import studio
from props import flower, leaf

HERE = Path(__file__).resolve().parent
YAW = -28.0
HEAD = np.array([0.0, 0.0, 1.17])
FUR, CREAM = "#c98a55", "#f3dcb6"
HOLD = np.array([-0.08, -0.33, 0.578])       # where the bouquet is held


def fur(v, n, base=FUR, seed=2):
    col = np.repeat(S.rgb(base)[None], len(v), 0)
    strands = S.fbm(v * (1.0, 1.0, 0.35), 34.0, 3, seed)
    col = col * (1 + 0.09 * strands + 0.07 * S.fbm(v, 6.0, 2, seed + 1))[:, None]
    return S.mix(col, col * np.array([1.12, 0.97, 0.9]), S.smooth01((HEAD[2] - 0.3 - v[:, 2]) / 0.3))


def paint_fur(ob, fn=fur, **kw):
    opts = dict(cavity=0.6, lift=0.4, zenith=0.1, grain=0.04, blotch=0.02, light="#f2c796", edge_at=6,
                rounds=4)
    opts.update(kw)
    return S.paint(ob, fn, "skin", **opts)


def head():
    parts = [S.ball((0, 0.02, 1.19), (0.43, 0.40, 0.385)), S.ball((-0.19, -0.15, 1.07), (0.215, 0.19, 0.17)),
             S.ball((0.19, -0.15, 1.07), (0.215, 0.19, 0.17)), S.ball((0, -0.18, 1.06), (0.2, 0.18, 0.16))]
    for s in (-1, 1):                                             # cheek fluff
        for dx, dz, r in ((0.37, 1.02, 0.075), (0.34, 0.95, 0.055)):
            parts.append(S.tube([(s * 0.26, -0.06, dz + 0.05), (s * dx, -0.08, dz),
                                 (s * (dx + 0.075), -0.08, dz - 0.03)],
                                [0.09, r, 0.006], sides=20, steps=18, flat=0.7))
    parts += [S.ball((-0.072, -0.335, 1.04), (0.1, 0.085, 0.078)), S.ball((0.072, -0.335, 1.04),
        (0.1, 0.085, 0.078)),
              S.ball((0, -0.31, 0.985), (0.07, 0.065, 0.05))]
    h = S.fuse(parts, 0.009, smooth=6, name="head")

    def markings(v, n):
        col = fur(v, n)
        muzzle = np.linalg.norm((v - (0.0, -0.36, 1.03)) * (1.0, 0.75, 1.25), axis=1)
        col = S.mix(col, S.rgb(CREAM), S.smooth01((0.19 - muzzle) / 0.05))
        blaze = np.hypot(v[:, 0] * 2.3, v[:, 2] - 1.23) + 2 * np.clip(v[:, 1] + 0.2, 0, None)
        col = S.mix(col, S.rgb(CREAM), 0.85 * S.smooth01((0.17 - blaze) / 0.08))
        for s in (-1, 1):
            d = np.hypot((v[:, 0] - s * 0.17) / 0.135, (v[:, 2] - 1.19) / 0.125)
            col = S.mix(col, S.rgb("#e8b98a"), 0.6 * np.clip(1.3 - d, 0, 1) * (v[:, 1] < -0.2))
        return face.blush(v, col, [(-0.265, -0.31, 1.055), (0.265, -0.31, 1.055)], radius=(0.095, 0.065),
                          colour="#f07f74", strength=0.5)
    paint_fur(h, markings)
    return h


def features(h):
    skin = S.Skin(h)
    out = []
    for s in (-1, 1):
        patch = face.face_patch(skin, HEAD, (s * 0.39, -1.0, 0.035))
        face.eye(patch, 0.079, 0.086, s, iris="#6b3a1c", gaze=(0.06 * -1, -0.04), tilt=2.0, iris_size=0.92)
        face.brow(patch, [(-s * 0.05, 0.142), (s * 0.012, 0.157), (s * 0.066, 0.145)], [0.012, 0.019, 0.01],
                  "#8a5530", lift=0.012)
    nose = S.fuse([S.ball((-0.021, -0.425, 1.083), (0.03, 0.022, 0.022)),
                   S.ball((0.021, -0.425, 1.083), (0.03, 0.022, 0.022)),
                   S.ball((0.0, -0.424, 1.064), (0.022, 0.02, 0.022))], 0.004, smooth=3, name="nose")
    S.paint(nose, "#e0727a", "gloss", cavity=0.2, lift=0.5, blotch=0.02)
    out.append(nose)
    patch = face.face_patch(skin, HEAD, (0.0, -1.0, -0.34))
    for pts, w in (([(0.0, 0.052), (0.0, 0.016)], [0.008, 0.008]),
                   ([(-0.066, 0.032), (-0.034, 0.006), (0.0, 0.018)], [0.006, 0.01, 0.009]),
                   ([(0.0, 0.018), (0.034, 0.006), (0.066, 0.032)], [0.009, 0.01, 0.006])):
        patch.stroke(pts, w, 0.006, "#7a3b2c")
    tooth = S.rbox((0, -0.385, 0.995), (0.026, 0.012, 0.022), power=5, sub=4)
    S.paint(tooth, "#f4eee2", "gloss", cavity=0, lift=0.2, grain=0, blotch=0)
    out.append(tooth)
    for s in (-1, 1):
        for dz, up in ((0.02, 0.035), (-0.012, -0.012), (-0.04, -0.06)):
            w = S.tube([(s * 0.14, -0.385, 1.04 + dz), (s * 0.27, -0.395, 1.04 + dz + up * 0.6),
                        (s * 0.41, -0.34, 1.04 + dz + up)], [0.0042, 0.0032, 0.0012], sides=6)
            S.paint(w, "#efe2cc", "satin", cavity=0, lift=0, grain=0, blotch=0)
            out.append(w)
    return out


def ear(s, pts, radii):
    k = np.linspace(0, len(pts) - 1, 24)                    # smooth widths: no corners in the outline
    fine = S._spline(np.array(pts, float), 60)[0][np.linspace(0, 59, 24).round().astype(int)]
    wide = PchipInterpolator(np.arange(len(radii)), radii)(k)
    ob = S.tube([tuple(p) for p in fine], wide, sides=64, steps=110, flat=0.42, up=(1, 0, 0))

    def inner(v, n, path=np.array(pts)):
        col = fur(v, n)
        along = S._spline(path, 60)[0]
        nearest = np.argmin(((v[:, None, :] - along[None]) ** 2).sum(-1), axis=1)
        k = nearest / 59.0
        across = np.abs(v[:, 0] - along[nearest, 0])
        width = np.interp(k, np.linspace(0, 1, len(radii)), radii)
        front = (n[:, 1] < -0.25) & (k > 0.1) & (k < 0.96)
        pink = S.ramp(k, [(0.1, "#e58f8a"), (0.6, "#f2aaa2"), (1.0, "#f6c4b4")])
        inside = S.smooth01((width * 0.66 - across) / 0.018) * front
        col = S.mix(col, pink, inside)
        return S.mix(col, S.rgb("#8a5530"), 0.55 * S.smooth01((k - 0.86) / 0.1) * (~front))
    paint_fur(ob, inner, cavity=0.3)
    return ob


def ears():
    up = ear(1, [(0.13, 0.03, 1.47), (0.19, 0.04, 1.72), (0.24, 0.06, 1.96), (0.27, 0.07, 2.14)],
             [0.078, 0.122, 0.108, 0.03])
    bent = ear(-1, [(-0.13, 0.03, 1.47), (-0.22, 0.02, 1.72), (-0.34, -0.01, 1.91), (-0.49, -0.05, 1.93),
                    (-0.58, -0.09, 1.80)], [0.078, 0.118, 0.108, 0.082, 0.028])
    return [bent], [up]


def dress():
    def folds(theta, i, r, z):
        k = max(0.0, (4 - i) / 4)
        return r * (1 + 0.065 * k * np.sin(9 * theta)), z
    body = S.lathe([(0.30, 0.25), (0.292, 0.29), (0.245, 0.40), (0.19, 0.53), (0.175, 0.61), (0.195, 0.71),
                    (0.19, 0.78), (0.14, 0.84), (0.05, 0.87)], sides=144, wobble=folds, squash=(1.0, 0.86))

    def cloth(v, n):
        col = np.repeat(S.rgb("#d9707a")[None], len(v), 0)
        col = col * (1 + 0.06 * S.fbm(v, 14.0, 3, 6))[:, None]
        dots = (np.sin(np.arctan2(v[:, 1], v[:, 0]) * 17) * np.sin(v[:, 2] * 62)) > 0.82
        col = np.where(dots[:, None], S.rgb("#f6d7c4"), col)
        return S.mix(col, S.rgb("#a84a62"), 0.4 * S.smooth01((0.36 - v[:, 2]) / 0.1))
    S.paint(body, cloth, "cloth", cavity=0.6, lift=0.4, zenith=0.1)
    hem = S.lathe([(0.304, 0.245), (0.31, 0.262), (0.297, 0.29)], sides=144, wobble=folds, squash=(1.0, 0.86))
    S.thicken(hem, 0.012, offset=1.0)
    S.paint(hem, "#f3dcb6", "cloth", cavity=0.4, lift=0.4)
    out = [body, hem]

    def apron(u, v):                                 # a panel that follows the skirt
        z = 0.62 - 0.33 * v
        r = np.interp(z, [0.29, 0.40, 0.53, 0.62], [0.292, 0.245, 0.19, 0.176]) + 0.03
        a = -math.pi / 2 + (u - 0.5) * (1.5 + 0.35 * v)
        r = r * (1 + 0.04 * v * np.sin(9 * a))
        return r * np.cos(a), r * np.sin(a) * 0.86, z - 0.02 * np.sin(u * math.pi) * v
    panel = S.sheet(apron, 50, 30)
    S.thicken(panel, 0.014, offset=0.0)

    def green(v, n):
        col = np.repeat(S.rgb("#7f9e62")[None], len(v), 0)
        col = col * (1 + 0.06 * S.fbm(v, 16.0, 3, 9))[:, None]
        stitch = np.abs(v[:, 2] - 0.33) < 0.006
        return np.where((stitch & (np.sin(v[:, 0] * 190) > 0))[:, None], S.rgb("#e8e0b8"), col)
    S.paint(panel, green, "cloth", cavity=0.4, lift=0.45)
    bib = S.rbox((0.0, -0.172, 0.70), (0.09, 0.02, 0.085), power=8)
    S.paint(bib, green, "cloth", cavity=0.3, lift=0.45)
    sash = S.torus((0, 0, 0.62), 0.184, 0.024, squash=(1.0, 0.88))
    S.paint(sash, "#5f7f4a", "cloth", cavity=0.4, lift=0.45)
    pocket = S.rbox((0.09, -0.255, 0.43), (0.062, 0.018, 0.055), power=5, rot=(-12, 0, 18))
    S.paint(pocket, "#6c8c54", "cloth", cavity=0.4, lift=0.5)
    out += [panel, bib, sash, pocket] + flower((0.092, -0.29, 0.49), (0.25, -1, 0.2), 0.042, "#f4d35e",
                                               "#e8842a")
    for s in (-1, 1):
        strap = S.tube([(s * 0.075, -0.19, 0.76), (s * 0.11, -0.155, 0.83), (s * 0.13, -0.05, 0.855)],
                       [0.022] * 3,
                       sides=10, flat=0.45, up=(1, 0, 0))
        S.paint(strap, "#5f7f4a", "cloth", cavity=0.2, lift=0.4)
        button = S.ball((s * 0.072, -0.196, 0.752), (0.019, 0.012, 0.019), sub=3)
        S.paint(button, "#e2ae45", "brass", cavity=0.2, lift=0.8, light="#fff0b0")
        collar = S.ball((s * 0.068, -0.135, 0.838), (0.085, 0.035, 0.038), rot=(20, s * 18, s * 22))
        S.paint(collar, "#f3dcb6", "cloth", cavity=0.3, lift=0.4)
        out += [strap, button, collar]
    return out


def arm(s):
    """Both paws come forward to the bouquet."""
    shoulder = (s * 0.165, -0.01, 0.775)
    elbow = (s * 0.285, -0.11, 0.655)
    wrist = tuple(HOLD + (s * 0.105, 0.035, 0.0 - 0.02 * (s < 0)))
    sleeve = S.ball(shoulder, (0.098, 0.095, 0.085), sub=5)
    S.paint(sleeve, "#d9707a", "cloth", cavity=0.4, lift=0.45)
    band = S.torus(tuple(np.array(shoulder) + (s * 0.035, -0.035, -0.045)), 0.062, 0.016,
                   rot=(28, -s * 42, 0))
    S.paint(band, "#f3dcb6", "cloth", cavity=0.3, lift=0.4)
    limb = S.tube([shoulder, elbow, wrist], [0.064, 0.057, 0.052], sides=32)
    paint_fur(limb)
    c = np.array(wrist) + (-s * 0.028, -0.025, 0.0)
    parts = [S.ball(tuple(c), (0.064, 0.06, 0.062))]
    for dz in (-0.03, 0.0, 0.03):
        parts.append(S.ball(tuple(c + (-s * 0.042, -0.035, dz)), (0.028, 0.028, 0.021), sub=3))
    paw = S.fuse(parts, 0.005, smooth=2, name="paw")
    paint_fur(paw, lambda v, n: fur(v, n, "#e8b98a", 5), cavity=0.7)
    return [sleeve, band, limb, paw]


def bouquet():
    out = []
    base, top = HOLD + (0.0, -0.035, -0.155), HOLD + (0.0, -0.045, 0.095)
    cone = S.lathe([(0.012, 0.0), (0.05, 0.08), (0.095, 0.19), (0.135, 0.26)], sides=96, squash=(1.0, 0.75),
                   wobble=lambda t, i, r, z: (r * (1 + 0.05 * np.sin(7 * t) * i / 3),
                                              z + 0.028 * np.sin(5 * t) * (i == 3)))
    S.thicken(cone, 0.008, offset=0.0)
    S.shift(cone, *base)
    S.paint(cone, lambda v, n: np.repeat(S.rgb("#e9cfa0")[None], len(v),
                                         0) * (1 + 0.1 * S.fbm(v, 15.0, 3, 2))[:, None],
            "satin", cavity=0.5, lift=0.4)
    ribbon = S.torus(tuple(base + (0, 0, 0.105)), 0.068, 0.016, squash=(1.0, 0.78))
    S.paint(ribbon, "#c8454f", "satin", cavity=0.3, lift=0.6)
    out += [cone, ribbon]
    for s in (-1, 1):
        tail = S.tube([tuple(base + (0.0, -0.065, 0.105)), tuple(base + (s * 0.05, -0.085, 0.065)),
                       tuple(base + (s * 0.062, -0.085, -0.005))], [0.016, 0.018, 0.008], sides=10, flat=0.3)
        S.paint(tail, "#c8454f", "satin", cavity=0.2, lift=0.5)
        out.append(tail)
    centre = base + (0.0, 0.0, 0.27)
    rng = np.random.default_rng(5)
    for k in range(9):
        a = 2 * math.pi * k / 9
        tip = centre + (0.17 * math.cos(a), 0.07 * math.sin(a), 0.045 + 0.05 * math.sin(a * 2))
        out.append(leaf(tuple(centre + (0, 0, -0.04)), tuple(tip), 0.045, 0.012))
    heads = [((0.0, -0.05, 0.11), "#f58fa8", "#ffd04a"), ((-0.095, -0.03, 0.065), "#ffd24a", "#d9772a"),
             ((0.095, -0.035, 0.07), "#b98ae0", "#ffd86a"), ((-0.05, -0.075, 0.03), "#f6ead2", "#f2b83a"),
             ((0.055, -0.08, 0.025), "#f2663f", "#ffd86a"), ((0.04, 0.0, 0.14), "#f6ead2", "#f2b83a"),
             ((-0.055, 0.01, 0.13), "#f2663f", "#ffd86a"), ((0.0, -0.095, -0.005), "#8fb4f0", "#ffd86a")]
    for d, petal, heart in heads:
        at = centre + d
        facing = (d[0] * 2.5, -1.0, 0.2 + d[2] * 2)
        out += flower(tuple(at), facing, float(rng.uniform(0.052, 0.064)), petal, heart)
    return out


def legs(s):
    """A wide stance: feet that stand apart can step past each other without colliding."""
    shin = S.tube([(s * 0.125, 0.0, 0.34), (s * 0.19, -0.005, 0.12)], [0.078, 0.065], sides=32, steps=16)
    paint_fur(shin)
    parts = [S.ball((s * 0.21, -0.075, 0.066), (0.096, 0.165, 0.066)),
             S.ball((s * 0.19, 0.0, 0.095), (0.08, 0.085, 0.072))]
    for dx in (-0.044, 0.0, 0.044):
        parts.append(S.ball((s * 0.21 + dx, -0.218, 0.052), (0.032, 0.04, 0.038), sub=3))
    foot = S.fuse(parts, 0.007, smooth=3, name="foot")

    def toes(v, n):
        col = fur(v, n, FUR, 7)
        tip = S.smooth01((-v[:, 1] - 0.155) / 0.035)
        return S.mix(col, S.rgb(CREAM), tip)
    paint_fur(foot, toes, cavity=0.75)
    for ob in (shin, foot):
        S.turn(ob, s * 12.0, "Z", (s * 0.19, 0.0, 0))
    return [shin], [foot]


def tail():
    parts = [S.ball((0.0, 0.265, 0.43), (0.115, 0.105, 0.11))]
    rng = np.random.default_rng(3)
    for _ in range(12):
        d = rng.normal(size=3)
        d /= np.linalg.norm(d)
        parts.append(S.ball(tuple(np.array((0.0, 0.265, 0.43)) + d * 0.085), (0.052,) * 3, sub=3))
    ob = S.fuse(parts, 0.007, smooth=2, name="tail")
    paint_fur(ob, lambda v, n: fur(v, n, "#f0d8b4", 9), cavity=0.7)
    return [ob]


def build():
    h = head()
    before = set(o.name for o in _meshes())
    features(h)
    decals = [o for o in _meshes() if o.name not in before]
    left_ear, right_ear = ears()
    groups = {"head": [h] + decals, "ear_left": left_ear, "ear_right": right_ear, "body": dress()}
    groups["head"] += flower((0.235, -0.215, 1.49), (0.4, -0.85, 0.45), 0.085, "#f6ead2", "#f2b83a", petals=6)
    groups["head"].append(leaf((0.24, -0.19, 1.485), (0.38, -0.2, 1.46), 0.045, 0.01))
    for s, name in ((-1, "left"), (1, "right")):
        groups["arm_" + name] = arm(s)
        shin, foot = legs(s)
        groups["body"] += shin
        groups["foot_" + name] = foot
    groups["bouquet"] = bouquet()
    groups["tail"] = tail()
    marks = {"eye_left": (-0.16, -0.385, 1.185), "eye_right": (0.16, -0.385, 1.185), "neck": (0, -0.02, 0.86),
             "hold": tuple(HOLD), "ear_left_root": (-0.14, 0.02, 1.53), "ear_right_root": (0.14, 0.02, 1.53),
             "shoulder_left": (-0.17, -0.01, 0.77), "shoulder_right": (0.17, -0.01, 0.77),
             "ankle_left": (-0.19, -0.02, 0.13), "ankle_right": (0.19, -0.02, 0.13),
             "tail_root": (0, 0.2, 0.43)}
    return groups, marks


def _meshes():
    return [o for o in bpy.context.scene.collection.objects if o.type == "MESH"]


def turned(groups, marks):
    turn = Matrix.Rotation(math.radians(YAW), 4, "Z")
    for objs in groups.values():
        for o in objs:
            S.move(o, turn)
    return {k: tuple(turn @ Vector(p)) for k, p in marks.items()}


def stage(res, samples):
    studio.setup(res, samples)
    studio.camera((0.0, 0.0, 1.075), 2.5, res, tilt=9.0, lens=135)
    studio.figurine_lights()


def render(out, samples=96, scale=1.0):
    S.reset()
    res = (int(1024 * scale), int(1024 * scale))
    groups, marks = build()
    turned(groups, marks)
    stage(res, samples)
    everything = [o for g in groups.values() for o in g]
    beauty = studio.render()
    shadow = studio.contact_shadow(groups["foot_left"] + groups["foot_right"], everything,
                                   samples=max(16, samples // 4), scale=scale)
    # A faint patch of floor tone reaching the foot of the frame, two levels under white. On a perfectly
    # clean backdrop the cutout can take this cream fur for a painted glow and keep the shadow as part of
    # the figure.
    down, across = np.linspace(0.0, 1.0, res[1])[:, None], np.linspace(-1.0, 1.0, res[0])[None, :]
    patch = S.smooth01((down - 0.95) / 0.05) * S.smooth01((0.5 - np.abs(across)) / 0.3)
    shadow = np.maximum(shadow, 0.01 * patch)
    picture = studio.on_white(beauty, shadow)
    studio.save_png(Path(out) / "bunny.png", picture)
    return picture


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=HERE.parent.parent / "scene")
    ap.add_argument("--samples", type=int, default=96)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    Path(args.out).mkdir(parents=True, exist_ok=True)
    render(args.out, args.samples, args.scale)
