"""Give the painting real depth: a 3D model that looks exactly like it from the front.

The model's front is the painting itself, projected straight on and unlit, so seen head-on it is
the painting. Depth comes from the silhouette: rounded domes whose slopes stay gentle enough that
a turn of about 30 degrees shows no smeared walls, shaped by the rig (round head, flat held things,
sparkles as thin cards). The back is the mirrored painting, a little darker and without the face.
Nothing is painted anew. A rig part may set "depth" (how deep, 1 is normal) and "lift" (how far
forward, as a share of the figure's height, negative is backwards).

    model = build(figure, rig)              # mesh and texture, in picture pixels
    write_glb("chibi.glb", model)           # binary glTF 2.0, unlit, the PNG inside
    write_viewer("chibi.html", model)       # one file that turns it in any browser
    render(model, yaw=20)                   # the same view, drawn with numpy
"""

import base64
import html
import io
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from . import effects, export, matte
from .files import load_picture, load_rig
from .puppet import CLAIM, Animation, Puppet

VIEWER = Path(__file__).resolve().parent.parent / "viewer" / "relief.html"

# per kind of part: (depth for its width, widest dome as a share of the height, step forward)
SHAPE = {"body": (0.7, 0.2, 0.0), "head": (0.8, 0.24, 0.03), "hat": (0.85, 0.24, 0.03),
         "arm": (0.75, 0.2, 0.045), "foot": (0.8, 0.1, 0.02), "tail": (0.6, 0.1, -0.08),
         "wing": (0.2, 0.05, -0.09), "sway": (0.55, 0.14, -0.05), "prop": (0.75, 0.25, 0.0)}
SLOPE = 1.5          # steepest change of depth per pixel: at 30 degrees nothing becomes a wall
BACK = 0.9           # the back is this share of the front's depth
SHADE = 0.72         # and this much darker
MAX_TEXTURE = 4096   # larger sheets fail on many phones
NEUTRAL = "#eef0f3"  # backdrop for a picture that came without one


@dataclass
class Relief:
    """The model in picture pixels: x right, y down, z towards the viewer."""
    vertices: np.ndarray                # (n, 3)
    uvs: np.ndarray                     # (n, 2), 0..1, (0, 0) is the top left of the sheet
    solid: np.ndarray                   # (m, 3) triangles that show only opaque paint
    soft: np.ndarray                    # (k, 3) triangles with soft edges, sorted back to front
    atlas: np.ndarray                   # RGBA uint8, the texture sheet
    size: tuple                         # the picture's (width, height)
    anchor: tuple                       # the ground point (x, y) in picture pixels
    height: float                       # the figure's height in pixels: 1 unit in the GLB
    pivot: np.ndarray                   # the point it turns around
    pieces: dict                        # layer name -> (front vertices, back vertices) as slices
    covered: np.ndarray = None          # picture pixels the figure hides at rest
    notes: list = field(default_factory=list)
    _textures: dict = field(default_factory=dict)

    def texture(self, scale=1.0):
        """The sheet as premultiplied floats, filtered down first for small renders."""
        k = 1.0 if scale > 0.75 else max(0.125, round(scale * 8) / 8)
        if k not in self._textures:
            sheet = self.atlas if k == 1.0 else matte.resize(
                self.atlas, (max(1, round(self.atlas.shape[1] * k)), max(1, round(self.atlas.shape[0] * k))))
            self._textures[k] = matte.premultiplied(sheet)
        return self._textures[k]


# ------------------------------------------------------------------ how deep

def _shrink(mask, q):
    """A mask on a grid q times coarser (a cell is on when most of it is)."""
    if q == 1:
        return mask
    h, w = mask.shape
    padded = np.zeros((-(-h // q) * q, -(-w // q) * q), np.float32)
    padded[:h, :w] = mask
    return padded.reshape(padded.shape[0] // q, q, padded.shape[1] // q, q).mean(axis=(1, 3)) >= 0.5


def _sample(values, points, q):
    """A field on a grid of q pixels, read at picture points."""
    coords = [points[:, 1] / q - 0.5, points[:, 0] / q - 0.5]
    return ndimage.map_coordinates(values, coords, order=1, mode="nearest")


def _shape_fields(rig, shape, q, H):
    """(depth factor, widest dome, step forward) everywhere, blended between neighbouring parts."""
    def values(part, role):
        factor, cap, step = SHAPE[role]
        return np.array([factor * float(part.get("depth", 1.0)), cap * H,
                         float(part.get("lift", step)) * H], np.float32)[:, None, None]

    body = next(p for p in rig["parts"] if p["role"] == "body")
    parts = [p for p in rig["parts"]
             if p is not body and p.get("polygon") and not p.get("cut", p["role"] == "item")]
    parts.sort(key=lambda p: (CLAIM.index(p["role"]), -p["z"]))
    left = np.ones(shape, np.float32)
    out = np.zeros((3,) + shape, np.float32)
    for part in parts:
        mask = effects.polygon_mask(shape, [(x / q, y / q) for x, y in part["polygon"]], supersample=2)
        share = ndimage.gaussian_filter(mask, max(part["feather"], 0.04) * H / q) * left
        left -= share
        out += share * values(part, "arm" if part["role"] == "item" else part["role"])
    return out + left * values(body, "body")


def _thickness(solid, factor, cap, q, rim):
    """Half depth in pixels: the rounded domes that fit inside the silhouette, never too steep.

    The outermost `rim` pixels stay flat, so that front and back meet where the paint ends.
    """
    if not solid.any():
        return np.zeros(solid.shape, np.float32)
    edge = np.maximum(ndimage.distance_transform_edt(np.pad(solid, 1))[1:-1, 1:-1] - 0.5, 0.0) * q
    radius_here = np.minimum(edge, cap)
    dome = np.zeros(solid.shape)
    for radius in np.linspace(radius_here.max(), 0.0, 24, endpoint=False):
        away = ndimage.distance_transform_edt(radius_here < radius) * q
        np.maximum(dome, radius - away * away / radius, out=dome)
    limit = SLOPE * np.maximum(edge - rim, 0.0)
    thick = ndimage.gaussian_filter(np.minimum(dome * factor, limit), 1.2)
    return np.where(solid, np.minimum(thick, limit), 0.0).astype(np.float32)


def _card_depth(card, held, base_solid, front, q, H, part, rim, depth):
    """A held thing is a thin slab: (depth of its middle, half thickness), as fields.

    It stays at the depth of the hand that holds it (held: where the body reaches under it) and
    bends forward only where the body behind it would otherwise poke through.
    """
    solid = _shrink(card[..., 3] >= 128, q)
    edge = np.maximum(ndimage.distance_transform_edt(np.pad(solid, 1))[1:-1, 1:-1] - 0.5, 0.0) * q
    most = float(np.clip(0.3 * edge.max(), 1.0, max(1.0, 0.012 * H))) * float(part.get("depth", 1.0))
    half = np.minimum(SLOPE * np.maximum(edge - rim, 0.0), most * depth).astype(np.float32)
    px, py = part["pivot"][0] / q, part["pivot"][1] / q
    ys, xs = np.nonzero(_shrink(held, q) & base_solid)
    if not ys.size:
        ys, xs = np.nonzero(base_solid)
    plane = 0.0
    if ys.size:
        near = np.hypot(xs - px, ys - py)
        grip = near <= near.min() + 0.04 * H / q
        plane = float(np.median(front[ys[grip], xs[grip]]))
    under = ndimage.binary_dilation(solid, iterations=1) & base_solid
    if part["z"] < 0 and not under.any():                              # carried behind the back
        plane = -0.04 * H
    if "lift" in part:
        plane = float(part["lift"]) * H
    need = np.where(under, np.maximum(front + max(1.0, 0.004 * H) - plane - half, 0.0), 0.0)
    bend = ndimage.gaussian_filter(ndimage.grey_dilation(need, size=5), max(1.0, 0.012 * H / q))
    return (plane + np.maximum(bend, need)).astype(np.float32), half


# ------------------------------------------------------------------ the mesh

def _marching_cases():
    """Triangles per cell code. Corners TL TR BR BL are bits 1 2 4 8; points 0-3 are the corners,
    4-7 the crossings on the edge after each. Wound counter-clockwise on screen."""
    table = {}
    for code in range(1, 16):
        on = [bool(code >> i & 1) for i in range(4)]
        ring = []
        for c in range(4):
            if on[c]:
                ring.append(c)
            if on[c] != on[(c + 1) % 4]:
                ring.append(4 + c)
        table[code] = [(ring[0], ring[i + 1], ring[i]) for i in range(1, len(ring) - 1)]
    return table


CASES = _marching_cases()
APART = {5: [(0, 7, 4), (5, 6, 2)], 10: [(4, 5, 1), (6, 7, 3)]}     # opposite corners not joined


def _contour(paint, cell, margin):
    """(points, triangles) over the painted pixels, with a smooth rim `margin` pixels outside them."""
    h, w = paint.shape
    pad = int(margin + cell) + 2
    away = ndimage.distance_transform_edt(~np.pad(paint, pad))
    xs = -pad + np.arange(int(math.ceil((w + 2 * pad) / cell)) + 1) * cell
    ys = -pad + np.arange(int(math.ceil((h + 2 * pad) / cell)) + 1) * cell
    X, Y = np.meshgrid(xs, ys)
    level = margin - ndimage.map_coordinates(away, [Y + pad - 0.5, X + pad - 0.5], order=1, mode="nearest")
    level[level == 0] = -1e-6
    on = level > 0
    ids = np.full(on.shape, -1, np.int64)
    ids[on] = np.arange(on.sum())
    points = [np.stack([X[on], Y[on]], 1)]
    total = [int(on.sum())]

    def crossings(a, b):
        cut = on[a] != on[b]
        t = level[a][cut] / (level[a][cut] - level[b][cut])
        points.append(np.stack([X[a][cut] + t * (X[b][cut] - X[a][cut]),
                                Y[a][cut] + t * (Y[b][cut] - Y[a][cut])], 1))
        out = np.full(cut.shape, -1, np.int64)
        out[cut] = total[0] + np.arange(cut.sum())
        total[0] += int(cut.sum())
        return out

    across = crossings(np.s_[:, :-1], np.s_[:, 1:])
    down = crossings(np.s_[:-1, :], np.s_[1:, :])
    local = np.stack([ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1],
                      across[:-1], down[:, 1:], across[1:], down[:, :-1]], axis=-1)
    code = on[:-1, :-1] * 1 + on[:-1, 1:] * 2 + on[1:, 1:] * 4 + on[1:, :-1] * 8
    middle = level[:-1, :-1] + level[:-1, 1:] + level[1:, 1:] + level[1:, :-1]
    tris = []
    for c, shapes in CASES.items():
        pick = code == c
        if c in APART:
            split = pick & (middle <= 0)
            pick &= ~split
            tris += [local[split][:, list(t)] for t in APART[c]]
        tris += [local[pick][:, list(t)] for t in shapes]
    points, tris = np.concatenate(points), np.concatenate(tris)
    used = np.zeros(len(points), bool)
    used[tris] = True
    renumber = np.cumsum(used) - 1
    return points[used], renumber[tris]


# ------------------------------------------------------------------ the texture

def _bleed(rgba):
    """Transparent pixels take the nearest paint's colour, so filtering never pulls in black."""
    empty = rgba[..., 3] == 0
    if not empty.any() or empty.all():
        return rgba
    iy, ix = ndimage.distance_transform_edt(empty, return_distances=False, return_indices=True)
    out = rgba.copy()
    out[..., :3] = rgba[iy, ix, :3]
    return out


def _face(rig, shape):
    """Where the face is, judged from the eyes, so that the back of the head does not show it."""
    head = next((p for p in rig["parts"] if p["role"] == "head" and p.get("polygon")), None)
    if len(rig["eyes"]) < 2 or head is None:
        return np.zeros(shape, bool)
    a, b = rig["eyes"][0], rig["eyes"][1]
    gap = math.dist(a["center"], b["center"])
    cx, cy = (a["center"][0] + b["center"][0]) / 2, (a["center"][1] + b["center"][1]) / 2 + 0.3 * gap
    rx = 0.5 * gap + 1.8 * max(a["radius"][0], b["radius"][0])
    ry = 0.6 * gap + 1.8 * max(a["radius"][1], b["radius"][1])
    Y, X = np.mgrid[:shape[0], :shape[1]] + 0.5
    oval = ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2 <= 1.0
    return oval & (effects.polygon_mask(shape, head["polygon"]) > 0.5)


def _back_paint(rgba, face):
    """The painting for the far side: face smoothed over, pale rim cleaned off, a little darker."""
    rgb = rgba[..., :3].astype(np.float32)
    alpha = rgba[..., 3]
    solid = alpha >= 128
    hole = face & solid
    if hole.any():                                              # fill from lit paint: hair, hood, hat
        around = solid & ~ndimage.binary_dilation(hole, iterations=2)
        lit = around & (rgb @ matte.LUMA > 70)
        rgb = effects.inpaint(rgb, hole, known=lit if lit.sum() > 0.2 * around.sum() else around, rounds=250)
    core = ndimage.binary_erosion(solid, iterations=2)
    near = ndimage.binary_dilation(solid, iterations=3) & (alpha > 0)
    if core.any():
        far, (iy, ix) = ndimage.distance_transform_edt(~core, return_indices=True)
        rim = near & ~core & (far <= 4)
        rgb[rim] = rgb[iy[rim], ix[rim]]
    rgb = np.where(near[..., None], rgb * SHADE, rgb)          # soft light keeps its brightness
    return np.dstack([np.clip(rgb + 0.5, 0, 255).astype(np.uint8), alpha])


def _pack(tiles, gap=4):
    """All tiles on one sheet, in shelves: (sheet, [(x, y), ...])."""
    widest = max(t.shape[1] for t in tiles) + 2 * gap
    area = sum((t.shape[0] + gap) * (t.shape[1] + gap) for t in tiles)
    width = max(widest, int(math.sqrt(area) * 1.15))
    places = [None] * len(tiles)
    x, y, shelf = gap, gap, 0
    for i in sorted(range(len(tiles)), key=lambda i: -tiles[i].shape[0]):
        h, w = tiles[i].shape[:2]
        if x + w + gap > width:
            x, y, shelf = gap, y + shelf + gap, 0
        places[i] = (x, y)
        x, shelf = x + w + gap, max(shelf, h)
    sheet = np.zeros((y + shelf + gap, width, 4), np.uint8)
    for (x, y), tile in zip(places, tiles):
        sheet[y:y + tile.shape[0], x:x + tile.shape[1]] = tile
    return sheet, places


def _only_opaque(points, tris, alpha):
    """Which triangles (points in tile pixels) never touch a pixel that is not fully opaque."""
    h, w = alpha.shape
    total = np.zeros((h + 1, w + 1), np.int64)
    total[1:, 1:] = (alpha < 255).cumsum(0).cumsum(1)
    p = points[tris]
    low, high = np.floor(p.min(axis=1)).astype(int) - 1, np.ceil(p.max(axis=1)).astype(int) + 1
    inside = (low >= 0).all(axis=1) & (high[:, 0] <= w) & (high[:, 1] <= h)
    x0, x1 = np.clip(low[:, 0], 0, w), np.clip(high[:, 0], 0, w)
    y0, y1 = np.clip(low[:, 1], 0, h), np.clip(high[:, 1], 0, h)
    return inside & (total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0] == 0)


# ------------------------------------------------------------------ building

def _give_halos(base, cards, H):
    """Soft light around a held thing (a glowing staff tip) travels with it, not with the body."""
    if not cards:
        return
    solids = [base[..., 3] >= 128] + [c[..., 3] >= 128 for _, c in cards]
    far = np.stack([ndimage.distance_transform_edt(~s) if s.any() else np.full(s.shape, np.inf)
                    for s in solids])
    owner = far.argmin(axis=0)
    faint = (base[..., 3] > 0) & ~solids[0]
    for i, (_, card) in enumerate(cards, 1):
        move = faint & (owner == i) & (far[i] < 0.06 * H) & (card[..., 3] == 0)
        card[move] = base[move]
        base[move] = 0


def _crumbs(mask, share):
    """Small separate bits of a mask: [(boolean mask, bounding box)]."""
    labels, count = ndimage.label(mask, structure=np.ones((3, 3)))
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    sizes[0] = 0
    return [(labels == i, box) for i, box in enumerate(ndimage.find_objects(labels), 1)
            if sizes[i] < share * sizes.max()]


def _tidy(base, cards, reach, thin):
    """Bits the cut put on the wrong side go back: they would hang in the air after a turn."""
    wide = ndimage.binary_opening(base[..., 3] >= 128, iterations=thin)
    for _, card in cards:                                   # the thing's own outline, traced too tight
        near = ndimage.binary_dilation(card[..., 3] >= 128, iterations=thin + 2)
        move = near & ~wide & (base[..., 3] > 0) & (card[..., 3] == 0)
        card[move] = base[move]
        base[move] = 0
    for _, card in cards:                                   # a tip of the body caught in a polygon
        body = base[..., 3] >= 128
        for bit, _box in _crumbs(card[..., 3] > 0, 0.05):
            if (ndimage.binary_dilation(bit, iterations=2) & body).any():
                base[bit & (base[..., 3] == 0)] = card[bit & (base[..., 3] == 0)]
                card[bit] = 0
    for bit, box in _crumbs(base[..., 3] > 0, 0.004):       # a tip of the thing left on the body
        grown = tuple(slice(max(0, s.start - reach), s.stop + reach) for s in box)
        for _, card in cards:
            if (card[grown][..., 3] >= 128).any():
                card[bit & (card[..., 3] == 0)] = base[bit & (card[..., 3] == 0)]
                base[bit] = 0
                break


def _split(pup):
    """(body, [(name, held thing, underlap)]), each a full-size layer of the puppet's crop.

    The puppet's body stops where a held thing was lifted off, and turning would open a slit
    there. So the body reaches a little way under it, carrying its own edge colours on: hidden
    at rest, and filling the gap when the thing moves against the body.
    """
    base = pup.base.copy()
    cards = []
    for name, layer, (cx, cy) in pup.cut:
        card = np.zeros_like(base)
        card[cy:cy + layer.shape[0], cx:cx + layer.shape[1]] = layer
        cards.append((name, card))
    if not cards:
        return base, []
    H = pup.H
    _tidy(base, cards, int(0.04 * H) + 1, max(1, round(0.003 * H)))
    body = base[..., 3] >= 128
    empty = base[..., 3] == 0
    yy, xx = np.mgrid[:base.shape[0], :base.shape[1]]
    out = []
    for name, card in cards:                                # grow from the body through paint only
        px, py = pup.parts[name]["pivot"]
        opaque = (card[..., 3] >= 250) & empty
        grip = opaque & (np.hypot(xx - px, yy - py) < 0.12 * H)
        narrow = ndimage.binary_dilation(body, iterations=max(2, round(0.012 * H)), mask=body | opaque)
        wide = ndimage.binary_dilation(body, iterations=max(2, round(0.03 * H)), mask=body | grip)
        out.append((name, card, (narrow | wide) & opaque))
    under, hidden = np.zeros(body.shape, bool), np.zeros(body.shape, bool)
    for _, card, held in out:
        under |= held
        hidden |= (card[..., 3] >= 250) & body
    # under and behind the things: the body's colour from just inside the cut, not the outline on it
    fill = under | hidden
    inside = body & ~ndimage.binary_dilation(fill, iterations=2)
    colour = effects.inpaint(base[..., :3].astype(np.float32), fill, known=inside, rounds=40)
    base[fill, :3] = np.clip(colour[fill] + 0.5, 0, 255)
    base[under, 3] = 255
    return base, out


def build(figure, rig, depth=1.0, cell=None):
    """The painted figure (RGBA) and its rig as a textured mesh.

    depth scales how far everything stands out; cell is the mesh spacing in picture pixels.
    """
    if not depth > 0:
        raise ValueError("--depth must be above 0: 1 is normal, 0.6 flatter, 1.4 rounder")
    # an arm traced round what it holds is lifted only to be swung: the model keeps it rounded, as any arm
    rig = {**rig, "parts": [{k: v for k, v in p.items() if k != "cut"} if p.get("holds") else p
                            for p in rig["parts"]]}
    pup = Puppet(figure, rig)                       # items lifted off, the body behind them filled
    rig, H, (ox, oy) = pup.rig, pup.H, pup.offset
    base, cards = _split(pup)
    _give_halos(base, [(name, card) for name, card, _ in cards], H)
    cell = float(cell or max(1.5, H / 170.0))
    margin = 0.8 * cell + 0.5
    q = max(1, int(math.ceil(max(base.shape[:2]) / 700)))
    base_solid = _shrink(base[..., 3] >= 128, q)
    factor, cap, step = _shape_fields(rig, base_solid.shape, q, H)
    thick = _thickness(base_solid, factor * depth, cap, q, cell)     # depth never makes it steeper
    front = step * depth + thick

    sheets, parts = [], []                          # tiles; (name, points, z, tris, tile, back?)

    def add(name, layer, z_front, z_back, face):
        if not layer[..., 3].any():
            return
        points, tris = _contour(layer[..., 3] > 0, cell, margin)
        low = np.floor(points.min(axis=0)).astype(int) - 3
        high = np.ceil(points.max(axis=0)).astype(int) + 3
        tile = np.zeros((high[1] - low[1], high[0] - low[0], 4), np.uint8)
        x0, y0 = max(0, low[0]), max(0, low[1])
        x1, y1 = min(layer.shape[1], high[0]), min(layer.shape[0], high[1])
        tile[y0 - low[1]:y1 - low[1], x0 - low[0]:x1 - low[0]] = layer[y0:y1, x0:x1]
        hidden = np.zeros(tile.shape[:2], bool)
        hidden[y0 - low[1]:y1 - low[1], x0 - low[0]:x1 - low[0]] = face[y0:y1, x0:x1]
        back = _back_paint(tile, hidden)
        for paint, z, flipped in ((tile, z_front(points), False), (back, z_back(points), True)):
            sheets.append((_bleed(paint), low.astype(float), (tile.shape[1], tile.shape[0])))
            parts.append((name, points, z, tris[:, ::-1] if flipped else tris, len(sheets) - 1, flipped))

    face = _face(rig, base.shape[:2])
    gap = 0.0004 * H            # front and back never coincide: ray tracers would flicker between them
    add("body", base, lambda p: _sample(front, p, q) + gap,
        lambda p: _sample(step * depth - BACK * thick, p, q) - gap, face)
    nothing = np.zeros(base.shape[:2], bool)
    for name, card, held in cards:
        middle, half = _card_depth(card, held, base_solid, front, q, H, pup.parts[name], cell, depth)
        add(name, card, lambda p: _sample(middle, p, q) + _sample(half, p, q) + gap,
            lambda p: _sample(middle, p, q) - _sample(half, p, q) - gap, nothing)

    for i, sprite in enumerate(pup.sprites):        # floating sparkles: flat cards, a little forward
        (sx, sy), rgba = sprite["origin"], sprite["rgba"]
        h, w = rgba.shape[:2]
        tile = np.zeros((h + 6, w + 6, 4), np.uint8)
        tile[3:-3, 3:-3] = rgba
        x0, y0, x1, y1 = sx - 1, sy - 1, sx + w + 1, sy + h + 1
        points = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
        floor = _sample(step * depth, np.array([sprite["center"]]), q)[0]
        z = np.full(4, floor + (0.03 + 0.004 * (i % 5)) * H)
        tris = np.array([[0, 2, 1], [0, 3, 2]])
        sheets.append((_bleed(tile), np.array([sx - 3, sy - 3], float), (w + 6, h + 6)))
        for flipped in (False, True):
            parts.append((f"sparkle_{i}", points, z - gap if flipped else z + gap,
                          tris[:, ::-1] if flipped else tris, len(sheets) - 1, flipped))

    return _assemble(figure, pup, sheets, parts)


def _assemble(figure, pup, sheets, parts):
    """Pack the tiles, give every corner its place on the sheet, sort the triangles."""
    notes = []
    tiles = [s[0] for s in sheets]
    atlas, places = _pack(tiles)
    scale = 1.0
    while max(atlas.shape[:2]) > MAX_TEXTURE:
        scale *= 0.98 * MAX_TEXTURE / max(atlas.shape[:2])
        tiles = [matte.resize(s[0], (max(1, int(s[0].shape[1] * scale)), max(1, int(s[0].shape[0] * scale))))
                 for s in sheets]
        atlas, places = _pack(tiles)
    if scale < 1.0:
        notes.append(f"the texture was reduced to {scale:.2f} of full size to fit {MAX_TEXTURE} pixels")

    ox, oy = pup.offset
    vertices, uvs, solid, soft, pieces = [], [], [], [], {}
    count = 0
    for name, points, z, tris, t, flipped in parts:
        _, origin, extent = sheets[t]
        (ax, ay), tile = places[t], tiles[t]
        on_tile = (points - origin) * (tile.shape[1] / extent[0], tile.shape[0] / extent[1])
        uvs.append((on_tile + (ax, ay)) / (atlas.shape[1], atlas.shape[0]))
        vertices.append(np.column_stack([points[:, 0] + ox, points[:, 1] + oy, z]))
        opaque = _only_opaque(on_tile, tris, tile[..., 3])
        solid.append(tris[opaque] + count)
        soft.append(tris[~opaque] + count)
        span = slice(count, count + len(points))
        first, second = pieces.get(name, (None, None))
        pieces[name] = (first, span) if flipped else (span, second)
        count += len(points)
    vertices = np.concatenate(vertices).astype(np.float64)
    soft = np.concatenate(soft)
    soft = soft[np.argsort(vertices[soft, 2].mean(axis=1), kind="stable")]
    rig = pup.rig
    anchor = (float(rig["anchor"][0] + ox), float(rig["anchor"][1] + oy))
    pivot = np.array([anchor[0], anchor[1] - 0.5 * pup.H, 0.0])
    return Relief(vertices, np.concatenate(uvs), np.concatenate(solid), soft, atlas,
                  (figure.shape[1], figure.shape[0]), anchor, pup.H, pivot, pieces, figure[..., 3] > 8, notes)


# ------------------------------------------------------------------ looking at it

def turned(model, yaw=0.0, pitch=0.0):
    """(where each corner appears, in picture pixels; its depth) after turning the model.

    Positive yaw moves the front to the right, positive pitch moves it down (degrees).
    """
    v = model.vertices - model.pivot
    x, y, z = v[:, 0], -v[:, 1], v[:, 2]
    a, b = math.radians(yaw), math.radians(pitch)
    x, z = x * math.cos(a) + z * math.sin(a), -x * math.sin(a) + z * math.cos(a)
    y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
    return np.stack([x + model.pivot[0], model.pivot[1] - y], axis=1), z + model.pivot[2]


def _fragments(points, depth, uvs, tris, width, height):
    """Every pixel each front-facing triangle covers: (pixel, depth, uv)."""
    p = points[tris]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    x0 = np.clip(np.floor(p[..., 0].min(axis=1) - 0.5).astype(np.int64), 0, width)
    x1 = np.clip(np.ceil(p[..., 0].max(axis=1) + 0.5).astype(np.int64), 0, width)
    y0 = np.clip(np.floor(p[..., 1].min(axis=1) - 0.5).astype(np.int64), 0, height)
    y1 = np.clip(np.ceil(p[..., 1].max(axis=1) + 0.5).astype(np.int64), 0, height)
    bw, bh = x1 - x0, y1 - y0
    live = np.nonzero((det < -1e-9) & (bw > 0) & (bh > 0))[0]
    count = bw[live] * bh[live]
    t = np.repeat(live, count)
    local = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    px, py = x0[t] + local % bw[t], y0[t] + local // bw[t]
    qx = px + 0.50013 - p[t, 0, 0]              # a hair off centre: a pixel on a shared edge
    qy = py + 0.50007 - p[t, 0, 1]              # belongs to one triangle only
    l1 = (qx * e2[t, 1] - qy * e2[t, 0]) / det[t]
    l2 = (e1[t, 0] * qy - e1[t, 1] * qx) / det[t]
    inside = (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
    t, l1, l2, pixel = t[inside], l1[inside, None], l2[inside, None], (py * width + px)[inside]
    corners = tris[t]
    weights = np.concatenate([1 - l1 - l2, l1, l2], axis=1)
    z = (depth[corners] * weights).sum(axis=1)
    uv = (uvs[corners] * weights[..., None]).sum(axis=1)
    return pixel, z, uv


def _texels(sheet, uv):
    """Bilinear samples of a premultiplied sheet."""
    h, w = sheet.shape[:2]
    x = np.clip(uv[:, 0] * w - 0.5, 0, w - 1)
    y = np.clip(uv[:, 1] * h - 0.5, 0, h - 1)
    x0, y0 = np.minimum(x.astype(np.int64), w - 2), np.minimum(y.astype(np.int64), h - 2)
    fx, fy = (x - x0)[:, None].astype(np.float32), (y - y0)[:, None].astype(np.float32)
    top = sheet[y0, x0] * (1 - fx) + sheet[y0, x0 + 1] * fx
    bottom = sheet[y0 + 1, x0] * (1 - fx) + sheet[y0 + 1, x0 + 1] * fx
    return top * (1 - fy) + bottom * fy


def _behind(frame, scale, width, height, size, backdrop, shadow):
    """What lies behind the figure in a render: the backdrop and the floor shadow."""
    xs = np.floor(frame[0] + (np.arange(width) + 0.5) / scale).astype(int)
    ys = np.floor(frame[1] + (np.arange(height) + 0.5) / scale).astype(int)
    cx, cy = np.clip(xs, 0, size[0] - 1), np.clip(ys, 0, size[1] - 1)
    if isinstance(backdrop, np.ndarray) and backdrop.ndim == 3:
        out = backdrop[cy[:, None], cx[None, :]].astype(np.float32)
    else:
        colour = matte.parse_colour(NEUTRAL if backdrop is None else backdrop)
        out = np.ones((height, width, 3), np.float32) * colour
    if shadow is not None and shadow[..., 3].any():
        seen = ((ys >= 0) & (ys < size[1]))[:, None] & ((xs >= 0) & (xs < size[0]))[None, :]
        layer = shadow[cy[:, None], cx[None, :]].astype(np.float32)
        a = (layer[..., 3] * seen)[..., None] / 255.0
        out = layer[..., :3] * a + out * (1 - a)
    return out


def render(model, yaw=0.0, pitch=0.0, scale=1.0, frame=None, backdrop="#ffffff", shadow=None):
    """The model seen head-on after turning it, as RGB uint8.

    frame: (x0, y0, x1, y1) in picture pixels (default: the whole picture); backdrop: a colour or
    the picture's own backdrop field; shadow: a floor shadow as a picture-sized RGBA layer.
    """
    frame = frame or (0, 0) + model.size
    width, height = max(1, round((frame[2] - frame[0]) * scale)), max(1, round((frame[3] - frame[1]) * scale))
    points, depth = turned(model, yaw, pitch)
    points = (points - frame[:2]) * scale
    sheet = model.texture(scale)
    near = np.full(width * height, -np.inf)
    out = np.zeros((width * height, 4), np.float32)

    pixel, z, uv = _fragments(points, depth, model.uvs, model.solid, width, height)
    order = np.lexsort((z, pixel))
    last = order[np.append(pixel[order][1:] != pixel[order][:-1], True)] if order.size else order
    out[pixel[last]] = _texels(sheet, uv[last])
    near[pixel[last]] = z[last]

    pixel, z, uv = _fragments(points, depth, model.uvs, model.soft, width, height)
    seen = z > near[pixel] - 1e-3
    pixel, z, uv = pixel[seen], z[seen], uv[seen]
    if pixel.size:
        order = np.lexsort((z, pixel))                    # far to near within each pixel
        starts = np.flatnonzero(np.append(True, pixel[order][1:] != pixel[order][:-1]))
        rank = np.arange(order.size) - np.repeat(starts, np.diff(np.append(starts, order.size)))
        colour = _texels(sheet, uv)
        for k in range(int(rank.max()) + 1):
            i = order[rank == k]
            out[pixel[i]] = colour[i] + out[pixel[i]] * (1 - colour[i, 3:4])
    out = out.reshape(height, width, 4)
    behind = _behind(frame, scale, width, height, model.size, backdrop, shadow)
    return np.clip(out[..., :3] * 255.0 + behind * (1 - out[..., 3:4]) + 0.5, 0, 255).astype(np.uint8)


def framing(model, yaw=40.0, pitch=10.0, pad=0.05, include=None):
    """A rectangle of the picture plane that holds the model at every angle up to these."""
    low, high = np.full(2, np.inf), np.full(2, -np.inf)
    for a in (-yaw, -yaw / 2, 0, yaw / 2, yaw):
        for b in (-pitch, 0, pitch):
            points, _ = turned(model, a, b)
            low, high = np.minimum(low, points.min(axis=0)), np.maximum(high, points.max(axis=0))
    if include:
        low, high = np.minimum(low, include[:2]), np.maximum(high, include[2:])
    edge = pad * model.height
    low, high = np.floor(low - edge), np.ceil(high + edge)
    return int(low[0]), int(low[1]), int(high[0]), int(high[1])


def ground_shadow(model, painted=None):
    """The floor shadow as picture-sized RGBA layers: (seen head-on, seen turned).

    The painting's own shadow has holes where the figure stood; turned views get them filled in.
    A picture without a shadow gets a soft oval under its ground point.
    """
    if painted is None or not painted[..., 3].any():
        w, h = model.size
        rx = 0.29 * model.height
        Y, X = np.mgrid[:h, :w] + 0.5
        d = np.hypot((X - model.anchor[0]) / rx, (Y - model.anchor[1]) / (0.17 * rx))
        fade = np.clip((1.3 - d) / 0.9, 0.0, 1.0)
        oval = np.zeros((h, w, 4), np.uint8)
        oval[..., :3] = (41, 33, 51)
        oval[..., 3] = (255 * 0.2 * fade * fade * (3 - 2 * fade) + 0.5).astype(np.uint8)
        return oval, oval
    ys, xs = np.nonzero(painted[..., 3])
    box = np.s_[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    under = matte.premultiplied(painted[box])
    # a few pixels more than the figure: the shadow was also thinned along its soft edge
    hole = ndimage.binary_dilation(model.covered, iterations=max(3, int(0.008 * model.height)))[box]
    colour = effects.inpaint(under[..., :3], hole)
    alpha = effects.inpaint(np.repeat(under[..., 3:], 3, axis=2), hole)[..., :1]
    filled = painted.copy()
    filled[box] = matte.straight(np.concatenate([colour, alpha], axis=2).astype(np.float32))
    return painted, filled


def turntable(path, model, degrees=35.0, backdrop="#ffffff", shadow=None, side=640, frames=48, fps=16):
    """An animated WebP: the model swinging `degrees` to each side, or all round for 360.
    shadow: the pair from ground_shadow, or None."""
    full = degrees >= 180
    frame = framing(model, 90.0 if full else degrees, 0.0)
    scale = min(2.0, side / max(frame[2] - frame[0], frame[3] - frame[1]))
    drawn = []
    for i in range(frames):
        yaw = 360.0 * i / frames if full else degrees * math.sin(2 * math.pi * i / frames)
        a = math.radians(yaw)                                   # the back is turned too, though sin is 0
        floor = None if shadow is None else shadow[abs(math.sin(a)) > 0.01 or math.cos(a) < 0]
        rgb = render(model, yaw, 0.0, scale, frame, backdrop, floor)
        drawn.append(np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)]))
    export.save_webp(path, Animation("turntable", drawn, fps, True, (0, 0), (frame[0], frame[1]), scale),
                     lossless=False)


def preview(path, model, backdrop="#ffffff", shadow=None, angle=30.0, side=600):
    """Turned left, head-on and turned right beside each other: the picture to look at."""
    frame = framing(model, angle, 0.0)
    scale = min(2.0, side / max(frame[2] - frame[0], frame[3] - frame[1]))
    views = [render(model, yaw, 0.0, scale, frame, backdrop, None if shadow is None else shadow[yaw != 0])
             for yaw in (-angle, 0.0, angle)]
    Image.fromarray(np.concatenate(views, axis=1)).save(path)


# ------------------------------------------------------------------ files

def _png(rgba_or_rgb):
    buffer = io.BytesIO()
    Image.fromarray(rgba_or_rgb).save(buffer, format="PNG", optimize=False, compress_level=7)
    return buffer.getvalue()


def glb_bytes(model, name="chibi"):
    """The model as binary glTF 2.0: unlit, one PNG texture, +Y up, +Z towards the viewer,
    the figure 1 unit tall with its ground point at the origin, and a camera that sees the painting."""
    (ax, ay), H = model.anchor, model.height
    positions = ((model.vertices - (ax, ay, 0)) * (1, -1, 1) / H).astype("<f4")
    uvs = model.uvs.astype("<f4")
    kind, code = (5123, "<u2") if len(positions) < 65535 else (5125, "<u4")
    blob, views, accessors = bytearray(), [], []

    def view(data, target=None):
        blob.extend(b"\0" * (-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data),
                      **({"target": target} if target else {})})
        blob.extend(data)
        return len(views) - 1

    def accessor(array, ctype, atype, target, **extra):
        accessors.append({"bufferView": view(array.tobytes(), target), "componentType": ctype,
                          "count": len(array), "type": atype, **extra})
        return len(accessors) - 1

    attributes = {"POSITION": accessor(positions, 5126, "VEC3", 34962, min=positions.min(axis=0).tolist(),
                                       max=positions.max(axis=0).tolist()),
                  "TEXCOORD_0": accessor(uvs, 5126, "VEC2", 34962)}
    primitives, materials = [], []
    for label, tris, mode in (("paint", model.solid, "OPAQUE"), ("soft edges", model.soft, "BLEND")):
        if not len(tris):
            continue
        indices = accessor(tris.ravel().astype(code), kind, "SCALAR", 34963)
        primitives.append({"attributes": attributes, "indices": indices, "material": len(materials)})
        materials.append({"name": label, "alphaMode": mode, "doubleSided": False,
                          "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0.0,
                                                   "roughnessFactor": 1.0},
                          "extensions": {"KHR_materials_unlit": {}}})
    image = view(_png(model.atlas))
    w, h = model.size
    document = {
        "asset": {"version": "2.0", "generator": "chibi relief"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0, "scenes": [{"nodes": [0, 1]}],
        "nodes": [{"mesh": 0, "name": name},
                  {"camera": 0, "name": "painting view",
                   "translation": [(w / 2 - ax) / H, (ay - h / 2) / H, 10.0]}],
        "cameras": [{"type": "orthographic",
                     "orthographic": {"xmag": w / 2 / H, "ymag": h / 2 / H, "znear": 0.1, "zfar": 100.0}}],
        "meshes": [{"name": name, "primitives": primitives}],
        "materials": materials,
        "textures": [{"source": 0, "sampler": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [{"bufferView": image, "mimeType": "image/png", "name": "painting"}],
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    total = 12 + 8 + len(text) + 8 + len(blob)
    return b"".join([struct.pack("<4sII", b"glTF", 2, total), struct.pack("<I4s", len(text), b"JSON"), text,
                     struct.pack("<I4s", len(blob), b"BIN\0"), bytes(blob)])


def write_glb(path, model, name=None):
    Path(path).write_bytes(glb_bytes(model, name or Path(path).stem))


def write_viewer(path, model, backdrop="#ffffff", shadow=None, title=None, limit=40.0):
    """One self-contained HTML page: drag to turn, idle motion, floor shadow, the painting's backdrop."""
    if not VIEWER.is_file():
        raise RuntimeError(f"the viewer page is missing: copy the kit's viewer folder to {VIEWER.parent}")
    w, h = model.size
    if isinstance(backdrop, np.ndarray) and backdrop.ndim == 3:
        xs = ((np.arange(48) + 0.5) * w / 48).astype(int)
        ys = ((np.arange(48) + 0.5) * h / 48).astype(int)
        patch = np.clip(backdrop[ys[:, None], xs[None, :]] + 0.5, 0, 255).astype(np.uint8)
    else:
        patch = np.full((2, 2, 3), matte.parse_colour(NEUTRAL if backdrop is None else backdrop), np.uint8)
    colour = matte.to_hex(patch.reshape(-1, 3).mean(axis=0))

    def url(data):
        return "data:image/png;base64," + base64.b64encode(data).decode()

    floor = ground_shadow(model, shadow)
    ys, xs = np.nonzero((floor[0][..., 3] > 0) | (floor[1][..., 3] > 0))
    rect = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if ys.size else None
    (ax, ay), H = model.anchor, model.height
    scene = {"picture": [w, h], "anchor": [ax, ay], "height": H, "limit": limit,
             "pivot": [0.0, float((ay - model.pivot[1]) / H), float(model.pivot[2] / H)],
             "frame": list(framing(model, limit, 10.0, include=rect)), "backdrop": url(_png(patch)),
             "shadow": None}
    if rect:
        cut = np.s_[rect[1]:rect[3], rect[0]:rect[2]]
        scene["shadow"] = {"rect": rect, "url": url(_png(floor[0][cut])), "turned": url(_png(floor[1][cut])),
                           "painted": shadow is not None and bool(shadow[..., 3].any())}
    name = title or Path(path).stem
    values = {"__TITLE__": html.escape(name), "__COLOUR__": colour,
              "__SCENE__": json.dumps(scene).replace("</", "<\\/"),
              "__MODEL__": base64.b64encode(glb_bytes(model, name)).decode()}
    page = VIEWER.read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace(key, value)
    Path(path).write_text(page, encoding="utf-8")


# ------------------------------------------------------------------ the command

def run_relief(args):
    picture = load_picture(args.picture, args.bg, args.method)
    if picture["report"].get("warning"):
        print("warning:", picture["report"]["warning"])
    figure, backdrop = picture["figure"], picture["backdrop"]
    rig, found = load_rig(args.picture, figure, args.rig, args.view, args.facing)
    if found is None:
        print("note: no rig file found, using an automatic guess. With a corrected rig (see `rig` and "
              "`overlay`) the head is rounder and held things stay flat.")
    model = build(figure, rig, depth=args.depth)
    name = Path(args.picture).resolve().stem
    out = Path(args.out or f"{name}_relief")
    out.mkdir(parents=True, exist_ok=True)
    painted = picture["shadow"] if picture["shadow"][..., 3].any() else None
    write_glb(out / f"{name}.glb", model)
    write_viewer(out / f"{name}.html", model, backdrop, painted, title=name)
    floor = ground_shadow(model, painted)
    preview(out / "preview.png", model, backdrop, floor)
    if args.turntable is not None:
        turntable(out / f"{name}_turntable.webp", model, abs(args.turntable), backdrop, floor)

    under = backdrop if backdrop is not None else matte.parse_colour(NEUTRAL)
    seen = render(model, backdrop=under, shadow=painted).astype(int)
    off = np.abs(seen - matte.compose(figure, painted, under).astype(int)).max(axis=2)
    for note in model.notes:
        print("note:", note)
    sheet_h, sheet_w = model.atlas.shape[:2]
    print(f"{len(model.solid) + len(model.soft)} triangles, texture {sheet_w}x{sheet_h}. "
          f"Head-on it matches the cut-out painting to {off.mean():.2f} of 255 on average "
          f"({(off > 8).mean() * 100:.2f}% of pixels differ by more than 8).")
    written = [f"{name}.glb", f"{name}.html", "preview.png"]
    written += [f"{name}_turntable.webp"] if args.turntable is not None else []
    print(f"wrote {', '.join(written)} in {out}/. LOOK at preview.png, then open {name}.html and drag.")
    return 0


def add_cli(subparsers):
    from .cli import add_picture_options, add_rig_options

    p = subparsers.add_parser("relief", help="give the painting depth: a 3D model (GLB) and an HTML viewer")
    add_picture_options(p)
    add_rig_options(p)
    p.add_argument("-o", "--out", help="folder to write (default: <name>_relief)")
    p.add_argument("--depth", type=float, default=1.0, help="how far it stands out: 0.6 flatter, 1.4 rounder")
    p.add_argument("--turntable", nargs="?", const=35.0, type=float, metavar="DEGREES",
                   help="also an animated WebP swinging this far to each side (360: all round)")
    p.set_defaults(run=run_relief)
