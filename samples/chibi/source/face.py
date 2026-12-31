"""Painted chibi faces: big eyes with whites, irises and catchlights, brows, mouth, blush."""
import math

import numpy as np

import sculpt as S
from mathutils import Vector

LASH = "#2b1712"


def _sclera_inside(a, b, top, bottom):
    def clip(uv):
        u, w = uv[:, 0] / a, uv[:, 1] / b
        p = np.where(w >= 0, top, bottom)
        val = np.abs(u) ** p + np.abs(w) ** p
        k = np.where(val > 1, val ** (-1 / p), 1.0)
        return uv * k[:, None]
    return clip


def eye(patch, a, b, side, iris="#6a4020", gaze=(0.0, -0.05), lash=LASH, top=2.5, bottom=2.1,
        iris_size=0.84, lash_width=1.0, lower=True, tilt=0.0, lid_shadow=True, lift=0.0016):
    """One eye on the face patch. a, b: half width and height; side: -1 left, +1 right
    on screen (where the outer corner is)."""
    outline = S.ellipse(a, b, 56, top=top, bottom=bottom, tilt=tilt * side)

    def white(u, w):
        shade = np.clip((w / b - 0.15) / 0.85, 0, 1) if lid_shadow else np.zeros_like(w)
        corner = np.clip(np.abs(u / a) - 0.55, 0, 0.45) / 0.45
        c = S.mix(S.rgb("#f4efec"), S.rgb("#9d8f9c"), np.clip(shade * 1.1 + corner * 0.45, 0, 1))
        return c

    patch.disc(outline, lift, white, "eye", rings=8, name="sclera")
    r = b * iris_size
    cx, cy = gaze[0] * a, gaze[1] * b
    clip = _sclera_inside(a * 0.985, b * 0.985, top, bottom)
    base = S.rgb(iris)

    def iris_colour(u, w):
        du, dw = (u - cx) / r, (w - cy) / (r * 1.06)
        d = np.hypot(du, dw)
        c = S.mix(base * 0.42, np.clip(base * 1.75 + 0.06, 0, 1), S.smooth01((-dw + 0.25) / 1.1))
        c = S.mix(c, base * 0.22, S.smooth01((d - 0.72) / 0.22))
        return c

    circle = [(cx + r * math.cos(t), cy + r * 1.06 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 48,
        endpoint=False)]
    patch.disc(circle, lift * 1.9, iris_colour, "eye", rings=10, name="iris", clip=clip)
    pr = r * 0.52
    pupil = [(cx + pr * math.cos(t), cy + r * 0.04 + pr * 1.08 * math.sin(t)) for t in np.linspace(0,
        2 * math.pi, 32, endpoint=False)]
    patch.disc(pupil, lift * 2.7, "#160b09", "eye", rings=5, name="pupil", clip=clip)
    spark = [(cx - r * 0.34 + r * 0.27 * math.cos(t), cy + r * 0.42 + r * 0.29 * math.sin(t))
             for t in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
    patch.disc(spark, lift * 3.6, "#fff6ec", "glow:1.0", rings=3, name="catch", clip=clip)
    dot = [(cx + r * 0.36 + r * 0.12 * math.cos(t), cy - r * 0.42 + r * 0.12 * math.sin(t))
           for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
    patch.disc(dot, lift * 3.6, "#ffe9d0", "glow:0.95", rings=2, name="catch2", clip=clip)

    # the upper lid: a thick lash line along the top, with a small flick outwards
    ct, st = math.cos(math.radians(tilt * side)), math.sin(math.radians(tilt * side))
    pts = []
    for t in np.linspace(math.pi * 0.97, math.pi * 0.03, 13):
        c, s = math.cos(t), math.sin(t)
        x = a * 1.02 * math.copysign(abs(c) ** (2 / top), c)
        y = b * 1.02 * math.copysign(abs(s) ** (2 / top), s)
        pts.append((x * ct - y * st, x * st + y * ct))
    if side < 0:
        pts = pts[::-1]                                  # from the inner corner outwards
    tip = pts[-1]
    pts.append((tip[0] + side * a * 0.22, tip[1] + b * 0.22))
    w = np.array([0.20, 0.3, 0.34, 0.37, 0.4, 0.42, 0.44, 0.46, 0.48, 0.48, 0.45, 0.42, 0.36,
                  0.1]) * b * lash_width
    patch.stroke(pts, w, lift * 4.4, lash)
    if lower:
        low = [(side * a * x, -b * y) for x, y in ((0.15, 1.0), (0.55, 0.9), (0.88, 0.55), (1.0, 0.18))]
        patch.stroke(low, np.array([0.04, 0.12, 0.13, 0.05]) * b, lift * 4.2, "#7a4332")
    crease = [(a * x, b * y) for x, y in ((-0.55 * side, 1.22), (0.05 * side, 1.38), (0.6 * side, 1.25))]
    patch.stroke(crease, np.array([0.03, 0.1, 0.05]) * b, lift * 1.2, "#b8705c")


def brow(patch, pts, widths, colour, lift=0.01, samples=30):
    """A sculpted eyebrow: a raised painted stroke."""
    return patch.stroke(pts, widths, lift, colour, "hair", name="brow", samples=samples)


def mouth(patch, half, smile=1.0, width=0.011, colour="#8d3f33", open_=0.0):
    w = half
    pts = [(-w, 0.010 * smile), (-w * 0.5, -0.008 * smile), (0, -0.013 * smile), (w * 0.5, -0.008 * smile),
           (w, 0.012 * smile)]
    if open_ > 0:
        inside = [(u, v) for u, v in pts] + [(w * 0.55, -0.013 - open_ * 0.8), (0, -0.013 - open_),
                                             (-w * 0.55, -0.013 - open_ * 0.8)]
        patch.disc(inside[::-1], 0.002, "#7a2b26", "ink", rings=4)
        tongue = S.ellipse(w * 0.45, open_ * 0.32, 24, center=(0, -0.011 - open_ * 0.68))
        patch.disc(tongue, 0.0035, "#d9776b", "ink", rings=3)
    patch.stroke(pts, np.array([0.35, 0.8, 1.0, 0.8, 0.35]) * width, 0.004, colour)
    low = [(-w * 0.45, -0.036 - open_), (0, -0.042 - open_), (w * 0.45, -0.036 - open_)]
    patch.stroke(low, np.array([0.3, 0.9, 0.3]) * width, 0.002, "#d98577")


def blush(v, col, centres, radius=(0.11, 0.075), colour="#ef7a6c", strength=0.42):
    """Warm the cheeks: paint onto head vertex colours (call inside the paint fn)."""
    for c in centres:
        d = v - np.asarray(c)
        r = np.sqrt((d[:, 0] / radius[0]) ** 2 + (d[:, 2] / radius[1]) ** 2 + (d[:,
            1] / (radius[0] * 1.6)) ** 2)
        col = S.mix(col, S.rgb(colour), strength * np.clip(1 - r, 0, 1) ** 1.2)
    return col


def face_patch(skin, head_center, direction):
    """A drawing frame on the face, seen from `direction` (from the head's middle)."""
    d = Vector(direction).normalized()
    hit = skin.hit(Vector(head_center) + d * 0.4, d)
    return S.Patch(skin, hit, d)
