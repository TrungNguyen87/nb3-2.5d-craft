"""The village layers for the side-scrolling scene, 1080x540 view.

    python samples/chibi/source/scene.py [--only sky,far,town,walkway,front,postcard]
                                         [--samples 64] [--scale 0.5] [--out DIR]

sky 1600x540, far 2000x540, town 3000x540 (stands on y = 400), walkway 3000x150
(drawn at y = 390), front 3400x540 (bottom edge only), postcard 96x64.
Needs Blender as a Python module (pip install bpy); only the sample art uses it.
"""
import argparse
import math
from pathlib import Path

import bpy                                  # first: it brings mathutils
import numpy as np
from PIL import Image
from mathutils import Matrix, Vector
from scipy import ndimage

import sculpt as S
import scenery as V
import studio
from props import flat, flower, grass, leaf, wood

HERE = Path(__file__).resolve().parent
HAZE = (190, 214, 238)


def view(width, height, ground_row, tilt, samples, scale=1.0, depth_of_row=0.0):
    """An orthographic camera where 1 unit is 100 px, x runs from 0, and z = 0 lies on ground_row."""
    res = (int(width * scale), int(height * scale))
    studio.setup(res, samples)
    up = (ground_row - height / 2) / 100.0          # how far under the middle the ground line is
    zt = up / math.cos(math.radians(tilt))
    studio.camera((width / 200.0, depth_of_row, zt), height / 100.0, res, tilt=tilt, ortho=True)
    cam = bpy.context.scene.camera.data
    cam.clip_start, cam.clip_end = 0.1, 200.0
    studio.figurine_lights(1.0)
    return res


def haze(rgba, amount, colour=HAZE):
    """Push a layer back into the air."""
    out = rgba.astype(np.float32)
    out[..., :3] = out[..., :3] * (1 - amount) + np.array(colour, np.float32) * amount
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def down(rgba, size):
    """A smaller copy without dark fringes."""
    pm = rgba.astype(np.float32) / 255.0
    pm[..., :3] *= pm[..., 3:4]
    planes = [Image.fromarray(pm[..., c], mode="F").resize(size, Image.LANCZOS) for c in range(4)]
    small = np.dstack([np.asarray(p) for p in planes])
    small = np.clip(small, 0, 1)
    small[..., :3] = np.clip(small[..., :3] / np.maximum(small[..., 3:4], 1e-4), 0, 1)
    out = np.clip(small * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[out[..., 3] < 4] = 0
    return out


def slim(rgba):
    """Colours rounded to threes (nobody sees it) make the big layers a third smaller on disk."""
    out = rgba.copy()
    out[..., :3] = np.clip((rgba[..., :3].astype(np.int16) + 1) // 3 * 3, 0, 255)
    out[rgba[..., 3] == 0] = 0
    return out


def over(top, bottom):
    a = top[..., 3:4].astype(np.float32) / 255.0
    b = bottom[..., 3:4].astype(np.float32) / 255.0
    alpha = a + b * (1 - a)
    colour = (top[..., :3] * a + bottom[..., :3] * b * (1 - a)) / np.maximum(alpha, 1e-6)
    return np.clip(np.dstack([colour, alpha * 255.0]) + 0.5, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ sky (painted with numpy)

def cloud(canvas, cx, cy, width, rng, strength=1.0):
    """A soft cumulus: overlapping round puffs lit from the upper left, flat underneath."""
    h_, w_ = canvas.shape[:2]
    puffs = []
    count = int(9 + width / 28)
    for _ in range(count):
        t = rng.uniform(-1, 1)
        r = width * (0.09 + 0.14 * (1 - t * t)) * rng.uniform(0.75, 1.15)
        puffs.append((cx + t * width * 0.42, cy - r * 0.45 + rng.uniform(-0.04, 0.04) * width, r))
    pad = int(width * 0.75)
    x0, x1 = max(0, int(cx) - pad), min(w_, int(cx) + pad)
    y0, y1 = max(0, int(cy - width * 0.6)), min(h_, int(cy + width * 0.25))
    if x1 <= x0 or y1 <= y0:
        return
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    P = np.stack([X, Y, np.zeros_like(X)], -1).reshape(-1, 3) / 40.0
    wobble = (S.fbm(P, 1.0, 3, int(cx) % 97).reshape(X.shape)) * width * 0.035
    height = np.full(X.shape, 0.0, np.float32)
    inside = np.full(X.shape, -1e3, np.float32)
    for px, py, r in puffs:
        d = np.hypot(X - px, Y - py) - wobble
        inside = np.maximum(inside, r - d)
        z = np.sqrt(np.clip(r * r - d * d, 0, None))
        height = np.maximum(height, z) + 0.25 * np.minimum(height, z)
    base = cy + wobble * 0.6
    inside = np.minimum(inside, (base - Y) * 1.6)
    height = ndimage.gaussian_filter(height, max(2.0, width * 0.02))
    gy, gx = np.gradient(height)
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    lit = np.clip(n @ np.array([-0.45, -0.72, 0.52]) * 0.9 + 0.22, 0, 1)
    low = np.clip((Y - (cy - width * 0.16)) / (width * 0.18), 0, 1)
    colour = S.ramp((lit * (1 - 0.45 * low)).ravel(), [(0.0, "#bdcdf0"), (0.45, "#dfe8fa"), (0.75, "#fdf6f0"),
                                                       (1.0, "#fffdf6")]).reshape(X.shape + (3,)) * 255
    alpha = np.clip(inside / (width * 0.035) + 0.15, 0, 1)
    alpha = ndimage.gaussian_filter(alpha, 1.3) * strength
    alpha *= np.clip(1 - (Y - cy + width * 0.05) / (width * 0.12), 0.35, 1)
    a = alpha[..., None]
    canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - a) + colour * a


def sky(samples, scale):
    W, H = 1600, 540
    t = np.linspace(0, 1, H)
    stops = [(0.0, "#5ea6e6"), (0.35, "#8cc6f1"), (0.62, "#bfe0f6"), (0.8, "#f4e9de"), (1.0, "#fbdcc4")]
    canvas = np.repeat((S.ramp(t, stops) * 255)[:, None, :], W, 1).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((xx - 1230) / 330.0) ** 2 + ((yy - 70) / 230.0) ** 2))
    canvas += glow[..., None] * (np.array([255, 246, 214]) - canvas) * 0.55
    rng = np.random.default_rng(5)
    for cx, cy, width in ((60, 372, 250), (330, 392, 190), (640, 366, 300), (980, 396, 230), (1290, 370, 280),
                          (1560, 390, 220)):                              # a bank low in the distance
        cloud(canvas, cx, cy, width, rng, 0.62)
    for cx, cy, width in ((210, 150, 250), (610, 92, 160), (880, 232, 215), (1190, 140, 135),
                          (1450, 250, 260),
                          (40, 270, 130), (480, 262, 110)):
        cloud(canvas, cx, cy, width, rng, 0.97)
    wisps = S.fbm(np.stack([xx.ravel() / 190.0, yy.ravel() / 28.0, np.zeros(W * H)], 1), 1.0, 4,
                  3).reshape(H, W)
    veil = np.clip((wisps - 0.12) * 2.2, 0, 1) * np.exp(-((yy - 110) / 90.0) ** 2) * 0.4
    canvas += veil[..., None] * (255 - canvas)
    for bx, by, s in ((742, 176, 9), (772, 188, 7), (716, 196, 6), (1052, 84, 6),
                      (1074, 94, 5)):   # far birds
        for side in (-1, 1):
            k = np.linspace(0, 1, 40)
            px = bx + side * s * k
            py = by - s * 0.55 * np.sin(k * math.pi * 0.8)
            for qx, qy in zip(px, py):
                patch = canvas[int(qy) - 1:int(qy) + 1, int(qx) - 1:int(qx) + 1]
                patch[:] = patch * 0.55 + np.array([80, 100, 140]) * 0.45
    out = np.clip(canvas + 0.5, 0, 255).astype(np.uint8)
    if scale != 1.0:
        out = np.asarray(Image.fromarray(out).resize((int(W * scale), int(H * scale)), Image.LANCZOS))
    return out


# ------------------------------------------------------------------ far

def woods(ground, spots, seed):
    rng = np.random.default_rng(seed)
    for x, down_slope, n in spots:
        for k in range(n):
            h = float(rng.uniform(0.24, 0.44))
            at = x + float(rng.uniform(-0.32, 0.32))
            y, z = ground(at, down_slope + float(rng.uniform(-0.03, 0.03)))
            V._small_tree(at, y - 0.06, z - 0.05, h, int(rng.integers(99)) * 3 + k % 2)


def far(samples, scale):
    layers = []
    S.reset()                                          # the last ridge, almost gone into the air
    V.ridge(6.0, 1.6, (0.85, 1.75), ("#86a8b0", "#90b2ae", "#7f9fb4"), "#6f93a4", seed=21, foot=-1.4)
    view(2000, 540, 470, 8.0, samples, scale)
    layers.append(haze(studio.render(), 0.55))
    S.reset()                                          # fields, woods and farms
    ground = V.ridge(3.2, 1.4, (0.45, 1.05), ("#7fb06a", "#93b860", "#a9c663", "#6fa46c", "#cfc56c",
                                              "#85ac5e"),
                     "#557f4c", seed=8)
    woods(ground, ((0.7, 0.02, 5), (3.9, 0.02, 6), (5.9, 0.34, 3), (9.8, 0.02, 5), (11.3, 0.3, 4),
                   (14.4, 0.02, 6), (16.4, 0.4, 3), (19.7, 0.03, 5), (7.6, 0.02, 3), (12.6, 0.02, 3)), 5)
    for x, v, seed in ((2.4, 0.22, 3), (2.95, 0.26, 4), (13.0, 0.2, 7), (18.2, 0.25, 9)):
        y, z = ground(x, v)
        V._small_house(x, y - 0.15, z - 0.04, seed)
    view(2000, 540, 470, 8.0, samples, scale)
    layers.append(haze(studio.render(), 0.4))
    S.reset()                                          # the floating meadows
    V.island(2.35, 2.05, 1.3, 1.3, seed=4, trees=3, house=True)
    V.island(8.6, 2.12, 1.72, 1.62, seed=11, trees=0, house=False)
    V._small_tree(10.02, 0.1, 2.25, 0.55, 6)               # clear of the windmill's sails
    V.windmill(9.0, 2.28, y=0.0)
    V._small_house(7.55, -0.1, 2.28, 3)
    V.island(14.4, 1.8, 1.1, 1.1, seed=23, trees=3)
    V.island(18.2, 2.75, 1.0, 0.95, seed=31, trees=2, house=True)
    V.island(5.25, 3.7, 0.48, 0.55, seed=41, trees=1, flowers=False)
    V.island(11.85, 3.55, 0.55, 0.65, seed=47, trees=1, flowers=False)
    V.island(16.3, 3.75, 0.36, 0.4, seed=53, trees=0, flowers=True)
    view(2000, 540, 470, 8.0, samples, scale)
    layers.append(haze(studio.render(), 0.2))
    out = layers[0]
    for layer in layers[1:]:
        out = over(layer, out)
    return out


# ------------------------------------------------------------------ town

def town(samples, scale):
    S.reset()
    V.lamp(0.55, 1.95, facing=1)
    V.fence(0.85, 2.0)
    V.bush(1.25, 0.25, bloom="#f7f0e0", seed=2)
    V.cottage(3.6, 2.3, 1.45, 0.98, seed=1)
    V.ivy(4.62, 0.1, 1.3)
    V.bush(2.3, 0.22, bloom="#ffd24a", seed=6, y=-0.2)
    V.tree(5.85, 2.65, 0.78, ("#b4527a", "#e27d9d", "#ffc7d2"), blossom="#ffe3e8", seed=8)
    V.bush(5.45, 0.2, seed=9, y=-0.15)
    V.fence(6.45, 7.6)
    V.lamp(8.25, 2.1, facing=1)
    V.bush(7.75, 0.24, bloom="#f2788c", seed=12)
    V.stall(10.35, 2.0)
    V.lamp(12.65, 2.1, facing=-1)
    V.bunting((8.25, -0.05, 2.12), (12.65, -0.05, 2.12), sag=0.28, flags=19)
    V.tree(14.0, 2.85, 0.9, seed=14)
    V.bush(13.25, 0.28, bloom="#ffd24a", seed=15, y=-0.15)
    V.bush(14.7, 0.2, seed=16, y=-0.2)
    V.cottage(16.85, 2.75, 1.55, 1.12, wall="#e9e2d2", tiles=("#35628c", "#4a83ad", "#86b8d6"),
              front_gable=True,
              door_at=0.42, door_colour="#a8503c", chimney_at=-0.55, box_colour="#3f7f78", seed=4)
    V.ivy(15.62, 0.1, 1.45, seed=11)
    V.fence(18.55, 19.45)
    V.bush(19.0, 0.24, bloom="#c77be0", seed=17, y=-0.2)
    V.lamp(19.95, 1.9, facing=1)
    V.mushroom_house(22.15)
    V.well(24.55)
    V.bush(25.2, 0.2, bloom="#f7f0e0", seed=19, y=-0.2)
    V.tree(25.75, 2.3, 0.62, ("#3c7a46", "#69ab4c", "#c3dc6a"), blossom="#ffd24a", seed=21, y=0.4)
    V.cottage(27.75, 2.2, 1.4, 0.95, wall="#f7cf7e", tiles=("#3f7f64", "#54a07c", "#8ecb98"), door_at=0.45,
              door_colour="#5a78a8", chimney_at=-0.6, box_colour="#a8503c", seed=6)
    V.barrel_prop(26.45, 0.19, 0.44, y=-0.2)
    V.crate(29.05, 0.0, 0.2, "#f6a12c")
    V.lamp(29.5, 1.95, facing=-1)
    V.bunting((19.95, -0.05, 1.95), (24.15, 0.05, 1.7), sag=0.16, flags=17)
    V.tufts((0.2, 2.15, 4.95, 6.3, 7.95, 9.0, 12.0, 13.6, 15.35, 18.35, 19.6, 21.0, 23.4, 24.05, 26.1, 26.8,
             29.2,
             29.8), y=-0.22, size=0.15)
    view(3000, 540, 400, 9.0, samples, scale)
    layer = studio.render()
    floor = int(407 * scale)
    fade = np.clip((floor + 2 - np.arange(layer.shape[0])) / 3.0, 0, 1)
    layer[..., 3] = (layer[..., 3] * fade[:, None]).astype(np.uint8)
    return layer


# ------------------------------------------------------------------ walkway

def walkway(samples, scale):
    S.reset()
    rng = np.random.default_rng(3)
    x = -0.2
    while x < 30.2:                                     # planks run from front to back
        w = float(rng.uniform(0.3, 0.42))
        dz = float(rng.uniform(-0.012, 0.012))
        plank = S.rbox((x + w / 2, 0.02, -0.075 + dz), (w / 2 - 0.009, 0.74, 0.075), power=16, sub=5)
        shade = ("#b47c46", "#c99355", "#9c6838", "#bb8449", "#ab7748")[int(rng.integers(5))]
        S.paint(plank, wood(shade, 1, 5.0, int(rng.integers(99))), "satin", cavity=0.55, lift=0.55,
                light="#ecc088",
                grain=0.04, edge_at=5)
        for py in (-0.56, 0.54):
            nail = S.ball((x + w / 2 + float(rng.uniform(-0.04, 0.04)), py, 0.002 + dz),
                          (0.018, 0.022, 0.008), sub=2)
            S.paint(nail, "#6a5648", "metal", cavity=0, lift=0.5)
        if rng.random() < 0.3:                            # a knot in the wood
            at = (x + w * float(rng.uniform(0.3, 0.7)), float(rng.uniform(-0.3, 0.35)), 0.001 + dz)
            for r, tone in ((0.052, "#80532c"), (0.022, "#5c3a1e")):
                knot = S.ball(at, (r * 0.75, r * 1.5, 0.004 + (0.05 - r) * 0.05), sub=3)
                S.paint(knot, tone, "satin", cavity=0, lift=0, grain=0.02)
        x += w
    for at, half in (((15.0, 0.02, -0.19), (15.3, 0.735, 0.03)),       # a floor and a back wall, so that
                     ((15.0, 0.742, -0.22), (15.3, 0.016, 0.2))):     # the joints are shadow, not sky
        under = S.rbox(at, half, power=14, sub=6)
        S.paint(under, "#4b3122", "matte", cavity=0, lift=0)
    beam_ = S.rbox((15.0, -0.75, -0.2), (15.3, 0.085, 0.11), power=14, sub=7)
    V.lumpy(beam_, 0.006, 6.0, 4)
    S.paint(beam_, wood("#8b5a31", 0, 5.0, 2), "satin", cavity=0.5, lift=0.6, light="#d2a06a")
    for x in np.arange(0.35, 30.0, 0.95):
        peg = S.ball((float(x), -0.84, -0.19), (0.03, 0.02, 0.03), sub=3)
        S.paint(peg, "#5f4c44", "metal", cavity=0, lift=0.7)
    x = -0.3
    while x < 30.3:                                     # the earth and rocks it rests on
        w = float(rng.uniform(0.2, 0.42))
        rock = S.ball((x, -0.5 + float(rng.uniform(-0.05, 0.08)), -0.62 - float(rng.uniform(0, 0.12))),
                      (w, 0.24, float(rng.uniform(0.24, 0.34))), sub=3)
        V.lumpy(rock, 0.05, 5.0, int(rng.integers(50)))
        V.flat_shaded(rock)
        tone = ("#8d6a55", "#7b5d55", "#9c7652", "#6f5d66")[int(rng.integers(4))]
        S.paint(rock, flat(tone, 0.18, 8, 3), "matte", cavity=0.3, lift=0.5, light="#d2ab86", rounds=1)
        x += w * 1.15
    dirt = S.rbox((15.0, -0.2, -0.95), (15.3, 0.3, 0.62), power=10, sub=6)
    S.paint(dirt, flat("#5b4038", 0.2, 3, 6), "matte", cavity=0.1, lift=0.2)
    for x in np.arange(0.2, 30.0, 0.62):                  # moss and vines hanging from the beam
        x = float(x + rng.uniform(-0.2, 0.2))
        if rng.random() < 0.6:
            long = float(rng.uniform(0.14, 0.5))
            vine = S.tube([(x, -0.85, -0.25), (x + 0.04, -0.87, -0.25 - long * 0.5),
                           (x - 0.02, -0.86, -0.25 - long)],
                          [0.012, 0.009, 0.004], sides=6)
            S.paint(vine, "#4f7a2f", "foliage", cavity=0, lift=0.2)
            for k in range(int(long / 0.075)):
                z = -0.28 - k * 0.075
                side = -1 if k % 2 else 1
                leaf((x + 0.015, -0.87, z), (x + 0.015 + side * 0.085, -0.9, z - 0.03), 0.032, 0.008)
        else:                                           # a tuft of leaves over the edge
            for k in range(int(rng.integers(5, 9))):
                a = float(rng.uniform(math.pi * 1.1, math.pi * 1.9))
                long = float(rng.uniform(0.11, 0.2))
                root = (x + float(rng.uniform(-0.09, 0.09)), -0.85, -0.25)
                tip = (root[0] + long * math.cos(a), -0.9 - 0.02 * k / 8, root[2] + long * math.sin(a))
                leaf(root, tip, long * 0.33, 0.012, colour=("#3a6a24", "#64a038", "#a6cf52"))
    bank = S.tube([(x, 0.79, -0.02) for x in np.linspace(-0.4, 30.4, 40)], [0.085] * 40, sides=24, steps=900,
                  flat=1.0)
    V.lumpy(bank, 0.028, 9.0, 12)                       # a grassy lip, so nothing behind shows a gap
    S.paint(bank, lambda v, n: S.ramp(v[:, 2], [(-0.05, "#3f6a2c"), (0.04, "#62993a"), (0.11, "#a3cc55")])
            * (1 + 0.18 * S.fbm(v, 12.0, 3, 4))[:, None], "foliage", cavity=0.6, lift=0.6, rounds=2)
    x = 0.0
    while x < 30.0:                                     # the flower edge along the back
        step = float(rng.uniform(0.13, 0.24))
        grass([(x, 0.76, float(rng.uniform(0.1, 0.17)))], seed=int(x * 50))
        if rng.random() < 0.55:
            colour, heart = [("#f7f0e0", "#f2b83a"), ("#ffd24a", "#d9772a"), ("#f2788c", "#ffd86a"),
                             ("#b98ae0", "#ffd86a")][int(rng.integers(4))]
            flower((x + step / 2, 0.7, float(rng.uniform(0.07, 0.12))), (0, -0.7, 0.7),
                   float(rng.uniform(0.045, 0.062)),
                   colour, heart, petals=5)
        x += step
    height, line = 150, 50                              # the grass and flowers stand high over the walking line
    res = (int(3000 * scale), int(height * scale))
    studio.setup(res, samples)
    tilt = 22.0
    zt = -(height / 2 - line) / 100.0 / math.cos(math.radians(tilt))     # that line (y = 0, z = 0) on row 50
    studio.camera((15.0, 0.0, zt), height / 100.0, res, tilt=tilt, ortho=True)
    studio.figurine_lights(1.0)
    return studio.render()


# ------------------------------------------------------------------ front

def front(samples, scale):
    S.reset()
    rng = np.random.default_rng(17)
    x = 0.9
    while x < 33.6:
        kind = int(rng.integers(3))
        if kind == 0:                                   # broad leaves
            for i in range(int(rng.integers(5, 8))):
                a = float(rng.uniform(0.25, math.pi - 0.25))
                long = float(rng.uniform(0.55, 0.92))
                base = (x + float(rng.uniform(-0.2, 0.2)), float(rng.uniform(-0.2, 0.2)), -0.1)
                tip = (base[0] + long * math.cos(a), base[1] - 0.2, -0.1 + long * math.sin(a))
                leaf(base, tip, 0.16, 0.07, colour=("#1f5a34", "#3f8a3c", "#8cc04c"))
        elif kind == 1:                                 # flowers on stems
            grass([(x + d, 0.0, float(rng.uniform(0.34, 0.55))) for d in (-0.3, 0.0, 0.28)], seed=int(x * 9))
            for i in range(int(rng.integers(3, 6))):
                fx = x + float(rng.uniform(-0.45, 0.45))
                fz = float(rng.uniform(0.34, 0.72))
                stem = S.tube([(fx, 0.0, -0.05), (fx + float(rng.uniform(-0.05, 0.05)), -0.05, fz)],
                              [0.022, 0.018],
                              sides=8)
                S.paint(stem, "#4f7a2f", "foliage", cavity=0, lift=0.2)
                colour, heart = [("#fbf3e4", "#f2b83a"), ("#ffd24a", "#d9772a"), ("#f2788c", "#ffd86a"),
                                 ("#8fb4f0", "#ffd86a")][int(rng.integers(4))]
                flower((fx, -0.12, fz), (float(rng.uniform(-0.3, 0.3)), -1, 0.25),
                       float(rng.uniform(0.11, 0.16)),
                       colour, heart)
        else:                                           # a low bush
            greens = ("#1f5030", "#3c7d38", "#8fbe48")
            for k, (dx, dz, radii, leaves_) in enumerate(((0.0, -0.02, (0.68, 0.3, 0.48), 260),
                                                          (0.6, -0.08, (0.42, 0.22, 0.36), 130))):
                at = (x + dx, 0.0, dz)
                crown = V.canopy(at, radii, greens, blobs=10 - 3 * k, seed=int(x) + k, voxel=0.028)
                V.leaflets(crown[0], leaves_, 0.13, greens, at, radii, seed=int(x) + k + 4)
        x += float(rng.uniform(2.3, 4.2))
    view(3400, 540, 540, 6.0, samples, scale)
    layer = studio.render().astype(np.float32) / 255.0
    pm = layer.copy()
    pm[..., :3] *= pm[..., 3:4]                       # nearer than the focus: a little soft
    pm = ndimage.gaussian_filter(pm, (1.1 * scale, 1.1 * scale, 0))
    pm[..., :3] /= np.maximum(pm[..., 3:4], 1e-4)
    out = np.clip(pm * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[out[..., 3] < 4] = 0
    return out


# ------------------------------------------------------------------ postcard

def postcard(samples, scale):
    S.reset()
    paper = S.rbox((0, 0, 0), (0.62, 0.05, 0.42), power=16, sub=6)
    S.paint(paper, flat("#f6e3b8", 0.05, 6, 2), "satin", cavity=0.3, lift=0.4)
    for a, b in (((-0.6, 0.4), (0.0, -0.03)), ((0.6, 0.4), (0.0, -0.03)), ((-0.6, -0.4), (-0.1, 0.02)),
                 ((0.6, -0.4), (0.1, 0.02))):
        fold = S.tube([(a[0], -0.055, a[1]), (b[0], -0.058, b[1])], [0.016, 0.016], sides=8)
        S.paint(fold, "#c9a468", "satin", cavity=0, lift=0.2)
    seal = S.lathe([(0.01, -0.02), (0.15, -0.018), (0.165, 0.012), (0.12, 0.03), (0.09, 0.02), (0.01, 0.028)],
                   sides=48, wobble=lambda t, i, r, z: (r * (1 + 0.07 * np.sin(5 * t) * (i == 2)), z))
    S.move(seal, Matrix.Translation((0, -0.085, -0.03)) @ Matrix.Rotation(math.radians(90), 4, "X"))
    S.paint(seal, "#c8322f", "gloss", cavity=0.6, lift=0.6)
    heart = [(0.07 * (16 * math.sin(t) ** 3) / 16, 0.07
              * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t)
                                                           - math.cos(4 * t)) / 16) for t in np.linspace(0,
                                                               2 * math.pi, 40)[:-1]]
    mark = S.extrude(heart, 0.025, bevel=0.008, center=(0, -0.12, -0.022))
    S.paint(mark, "#f6b9a8", "satin", cavity=0, lift=0.4)
    for s in (-1, 1):                                  # little wings
        for i, (long, up, fat) in enumerate(((0.66, 0.46, 0.13), (0.56, 0.23, 0.115), (0.42, 0.03, 0.1))):
            root = (s * 0.58, 0.03 + 0.02 * i, 0.2 - 0.05 * i)
            mid = (s * (0.58 + long * 0.55), 0.03, 0.2 + up * 0.75 - 0.03 * i)
            tip = (s * (0.58 + long), 0.03, 0.2 + up - 0.06 * i)
            feather_ = S.tube([root, mid, tip], [0.06, fat, 0.035], sides=20, flat=0.45, up=(0, 0, 1))
            S.paint(feather_, lambda v, n: S.ramp(np.abs(v[:, 0]), [(0.6, "#e7f0fb"), (1.0, "#f4f8ff"),
                                                                     (1.25, "#b9d3f2")]), "satin", cavity=0.5,
                    lift=0.3)
    res = (int(384 * scale), int(256 * scale))
    studio.setup(res, samples)
    studio.camera((0.0, 0.0, 0.14), 1.8, res, tilt=6.0, ortho=True)
    studio.figurine_lights(1.0)
    return down(studio.render(), (int(96 * scale), int(64 * scale)))


LAYERS = {"sky": sky, "far": far, "town": town, "walkway": walkway, "front": front, "postcard": postcard}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=HERE.parent.parent / "scene")
    ap.add_argument("--only", default=",".join(LAYERS))
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name in args.only.split(","):
        picture = LAYERS[name](args.samples, args.scale)
        studio.save_png(out / f"{name}.png", slim(picture) if name in ("far", "town", "walkway") else picture)
        print("wrote", out / f"{name}.png", flush=True)
