"""Characters that live: painted in the picture, or walking through it.

A "character" is one the painter put there. Its rough trace is snapped to the painted
outline, it is lifted off, the spot behind it filled, and the kit's paper puppet moves
it: breathing, blinking, a waving hand. Only what differs from the rest pose goes onto
the picture, so the first frame is the painting itself and no cut can show at rest.

A "walker" is a separate painting that walks a path there and back once a loop, its
steps matched to the ground it covers. It is added to the picture, like falling petals.

All of them share one stage and are drawn far to near, by where their feet are.
"""

import math
import zlib
from pathlib import Path

import numpy as np
from scipy import ndimage

from . import effects, files, lift, matte, motion, rig as rigs, warp
from .living import TAU, _Mover, _Object, _cycles, _numbers, _premultiplied, _straight, _window
from .puppet import Puppet, _shift

KEYS = {"character": ("name", "kind", "polygon", "rig", "clip", "moves", "front", "snap", "amount", "speed"),
        "walker": ("name", "kind", "picture", "rig", "path", "front", "amount", "speed")}
RIG_KEYS = ("parts", "eyes", "glows", "fx", "view", "facing", "anchor", "height")
PERIOD = {"idle": 4.0, "sway": 3.0, "float": 3.0, "pulse": 2.5}          # seconds for one calm cycle
MOVER = {"anchor": "none", "phase": 0.0}         # what every mover reads; the cast keeps its own beat
LEAPS = ("hop", "jump", "bounce", "cheer", "surprised", "sleep", "cast", "wave")       # need room above
STEP = 0.42                 # one cycle of two steps covers this share of a walker's height


# ------------------------------------------------------------------ the spec

def _polygon(value):
    return isinstance(value, list) and len(value) >= 3 and all(_numbers(q, 2) for q in value)


def _rig(spec, size, anchor, height, where):
    """The region's rig made whole: the kit's puppet rig, anchor and height taken from the cut unless given."""
    parts = []
    for part in spec.get("parts", []):
        if isinstance(part, dict) and "role" not in part and str(part.get("name", "")).split("_")[0] not in rigs.ROLES:
            part = {**part, "role": "item"}           # a magnifier, a paw: lifted off and turned as one piece
        parts.append(part)
    full = {"view": "front", "anchor": list(anchor), "height": height, **spec,
            "parts": parts, "sparkles": False, "size": list(size)}
    try:
        return rigs.validate(full)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
        raise ValueError(f"{where} rig: {error}") from None


def validate(r, where, size, folder=None):
    """A cast region checked and filled in. Like living.validate, what it returns passes it again."""
    kind = r["kind"]
    unknown = [k for k in r if k not in KEYS[kind] + ("note", "comment") and not k.startswith("_")
               and not (k in MOVER and r[k] == MOVER[k]) and not (k == "polygon" and r.get("_shape"))]
    if unknown:
        raise ValueError(f"{where}: unknown key {unknown[0]!r}; the keys of a {kind} are {', '.join(KEYS[kind])}")
    for key, low in (("amount", 0.0), ("speed", -20.0)):
        value = r.setdefault(key, 1.0)
        if not (_numbers([value], 1) and low <= value <= 20.0):
            raise ValueError(f'{where}: "{key}" is a number from {low:g} to 20 (1 is normal)')
    front = r.setdefault("front", [])
    if not (isinstance(front, list) and all(_polygon(p) for p in front)):
        raise ValueError(f'{where}: "front" is a list of polygons: [[[x, y], [x, y], [x, y]], ...]')
    r.update(MOVER)
    (_character_spec if kind == "character" else _walker_spec)(r, where, size, folder)
    return r


def _character_spec(r, where, size, folder):
    w, h = size
    polygon = r.get("polygon")
    if not _polygon(polygon):
        raise ValueError(f'{where}: needs "polygon": [[x, y], ...], traced round the character')
    xs, ys = [q[0] for q in polygon], [q[1] for q in polygon]
    if min(max(xs), w) - max(min(xs), 0) < 8 or min(max(ys), h) - max(min(ys), 0) < 8:
        raise ValueError(f"{where}: lies outside the {w}x{h} picture, or is smaller than 8 pixels")
    r["polygon"] = [[float(x), float(y)] for x, y in polygon]
    r["_shape"] = True
    if r.setdefault("clip", "idle") not in motion.CLIPS:
        raise ValueError(f'{where}: "clip" is one of {", ".join(motion.CLIPS)}')
    snap = r.setdefault("snap", None)
    if snap is not None and not (_numbers([snap], 1) and 0 <= snap <= 50):
        raise ValueError(f'{where}: "snap" is how many pixels around the trace to look for the outline (0 to 50)')
    rig = r.setdefault("rig", {})
    if not isinstance(rig, dict) or any(k not in RIG_KEYS and not k.startswith("_") for k in rig):
        raise ValueError(f'{where}: "rig" is {{"parts": [...], "eyes": [...]}} in picture pixels '
                         f'(keys: {", ".join(RIG_KEYS)})')
    names = [p["name"] for p in _rig(rig, size, [sum(xs) / len(xs), max(ys)], max(ys) - min(ys), where)["parts"]]
    moves = r.get("moves", [])
    if not isinstance(moves, list) or not all(isinstance(m, dict) for m in moves):
        raise ValueError(f'{where}: "moves" is a list: [{{"part": name, "swing": degrees}}, ...]')
    r["moves"] = []
    for move in moves:
        move = {"speed": 1.0, "phase": 0.0, **move}
        if move.get("part") not in names:
            raise ValueError(f'{where}: a move turns a "part" of the rig; there are: {", ".join(names)}')
        if set(move) - {"part", "swing", "speed", "phase"} or not _numbers(
                [move.get("swing"), move["speed"], move["phase"]], 3) or abs(move["swing"]) > 90:
            raise ValueError(f'{where}: a move is {{"part": name, "swing": degrees (up to 90), '
                             f'"speed": 1, "phase": 0}}')
        r["moves"].append(move)


def _walker_spec(r, where, size, folder):
    w, h = size
    path = r.get("path")
    if not (isinstance(path, list) and len(path) >= 2 and all(_numbers(p, 3) and p[2] >= 8 for p in path)):
        raise ValueError(f'{where}: "path" is two or more [x, y, height] points: where its feet are, '
                         "and how tall it stands there (8 pixels or more)")
    if sum(math.dist(a[:2], b[:2]) for a, b in zip(path, path[1:])) < 2:
        raise ValueError(f'{where}: the "path" goes nowhere')
    if not (isinstance(r.get("picture"), str) and r["picture"]):
        raise ValueError(f'{where}: needs "picture": a painting of the walker, named from the living file')
    if not isinstance(r.get("rig"), (str, type(None))):
        raise ValueError(f'{where}: "rig" is the walker\'s rig file, named from the living file')
    for key in ("picture", "rig"):
        if folder is not None and isinstance(r.get(key), str):
            r[key] = str(Path(folder) / r[key])
    x0, y0 = min(x - s / 2 for x, _, s in path), min(y - s for _, y, s in path)
    x1, y1 = max(x + s / 2 for x, _, s in path), max(y + s / 10 for _, y, s in path)
    if min(x1, w) - max(x0, 0) < 2 or min(y1, h) - max(y0, 0) < 2:
        raise ValueError(f"{where}: the path lies outside the {w}x{h} picture")
    r["polygon"] = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    r["_shape"] = True


# ------------------------------------------------------------------ cutting a character out

def _soft_edge(rgb, solid):
    """An anti-aliased rim: how far each rim pixel lies from the paint just outside towards the
    paint just inside, and its colour taken back out of that mix."""
    core = ndimage.binary_erosion(solid)
    near = ndimage.binary_dilation(solid)
    if not core.any() or near.all():
        return solid.astype(np.float32), rgb
    _, (fy, fx) = ndimage.distance_transform_edt(~core, return_indices=True)
    _, (by, bx) = ndimage.distance_transform_edt(near, return_indices=True)
    inner, back = rgb[fy, fx], rgb[by, bx]
    step = inner - back
    span = (step ** 2).sum(axis=2)
    share = np.clip(((rgb - back) * step).sum(axis=2) / np.maximum(span, 1.0), 0.0, 1.0)
    share = np.where(span > 900.0, share, ndimage.gaussian_filter(solid.astype(np.float32), 0.7))
    share = np.where(solid, np.maximum(share, 0.5), np.minimum(share, 0.75))     # the cut's say first
    alpha = np.where(core, 1.0, np.where(near, share, 0.0)).astype(np.float32)
    mixed = alpha[..., None]
    colour = (rgb - (1.0 - mixed) * back) / np.maximum(mixed, 0.3)
    colour = np.clip(colour, np.minimum(inner, rgb), np.maximum(inner, rgb))       # no invented shades
    colour = np.where(mixed < 0.3, inner, np.where(mixed < 0.999, colour, rgb))
    return alpha, colour.astype(np.float32)


def cut_out(pixels, polygon, snap):
    """(alpha 0..1, colour, trace) of what the polygon is traced round. A random walker moves its
    edge to the painted outline, between what is surely inside and surely outside (snap pixels
    either way); snap 0 keeps the trace itself."""
    trace = effects.polygon_mask(pixels.shape[:2], polygon, 4)
    rgb = pixels[..., :3].astype(np.float32)
    inside = trace > 0.5
    if snap <= 0 or not inside.any() or inside.all():
        return trace, rgb, trace
    deep = ndimage.distance_transform_edt(inside)
    # thin things (a handle, a paw) keep a say: never ask for more depth than most of their half width
    local = ndimage.maximum_filter(deep, size=2 * int(math.ceil(snap)) + 1)
    sure = inside & (deep >= np.maximum(np.minimum(snap, 0.6 * local), 1.5))
    if not sure.any():
        return trace, rgb, trace
    outside = ~inside & (ndimage.distance_transform_edt(~inside) > snap)
    solid = matte._random_walker(rgb, sure, outside, trace, 8.0) > 0.5
    labels, _ = ndimage.label(solid, np.ones((3, 3)))
    solid = np.isin(labels, np.setdiff1d(labels[sure], 0))            # loose crumbs are not the figure
    solid |= ndimage.binary_closing(np.pad(solid, 2), np.ones((3, 3)))[2:-2, 2:-2]        # nor are nicks gaps
    holes = ndimage.binary_fill_holes(solid) & ~solid
    labels, n = ndimage.label(holes)
    if n:                                                              # pinholes are paint
        small = np.bincount(labels.ravel()) < max(12, 0.002 * solid.sum())
        solid |= holes & small[labels]
    alpha, colour = _soft_edge(rgb, solid)
    return alpha, colour, trace


def _behind(pixels, hole):
    """What a character stands in front of. A moving part uncovers only a narrow band along its
    outline: there the paint just outside is mirrored in, so grain and lines run on; deeper down
    the kit's quiet fill takes over."""
    soft = _straight(lift.behind(_premultiplied(pixels), hole))
    soft[~hole] = pixels[~hole]
    depth = ndimage.distance_transform_edt(hole)
    ys, xs = np.nonzero(hole)
    if not ys.size or hole.all():
        return soft
    gy, gx = (g[ys, xs] for g in np.gradient(ndimage.gaussian_filter(depth, 2.0)))
    norm = np.maximum(np.hypot(gx, gy), 1e-6)
    step = 2.0 * depth[ys, xs]                                       # outwards, as far again
    at = np.stack([ys - gy / norm * step, xs - gx / norm * step])
    seen = ndimage.map_coordinates(hole.astype(np.float32), at, order=1, mode="nearest") < 0.01
    paint = _premultiplied(pixels)
    mirrored = np.stack([ndimage.map_coordinates(paint[..., c], at, order=1, mode="nearest")
                         for c in range(4)], axis=1)
    share = np.clip((depth[ys, xs] - 7.0) / 9.0, 0.0, 1.0) * seen + (1.0 - seen)
    blended = mirrored + (_premultiplied(soft)[ys, xs] - mirrored) * share[:, None]
    out = soft.copy()
    out[ys, xs] = _straight(blended.astype(np.float32))
    return out


def _front(polygons, window):
    """How much of each pixel of a window is in front of the cast (0..1, soft edged)."""
    x0, y0, x1, y1 = window
    mask = np.zeros((y1 - y0, x1 - x0), np.float32)
    for polygon in polygons:
        np.maximum(mask, effects.polygon_mask(mask.shape, [(x - x0, y - y0) for x, y in polygon], 4), out=mask)
    return mask


def _over(under, top, cover):
    """Premultiplied 0..255 `top` in front of `under`, both changed in place; cover sums what is hidden."""
    share = top[..., 3:4] / 255.0
    under[...] = top + under * (1.0 - share)
    cover[...] = 1.0 - (1.0 - cover) * (1.0 - share[..., 0])


# ------------------------------------------------------------------ a character of the painting

def _blink(t, duration, when):
    """One blink every few seconds, open or shut: at a few frames a second a half-shut eye
    reads as a sulk."""
    blinks = max(1, int(round(duration / 3.5)))
    width = min(0.25 * blinks / duration, 0.2)                     # never shut on the first frame
    return 0.0 if motion.blink((blinks * t) % 1.0, 0.25 + 0.6 * when, width) < 0.5 else 1.0


class _Character(_Mover):
    """One painted character: cut out along its own outline and moved as a paper puppet."""

    layer = 2.5

    def __init__(self, rgba, region, duration):
        super().__init__(rgba, region, duration)
        self.clip = region["clip"]
        x0, y0, x1, y1 = self.bbox
        tall = y1 - y0
        leap = 0.6 * tall if self.clip in LEAPS else 0.0
        self.window = _window((x0, y0 - leap, x1, y1), int(0.3 * max(tall, x1 - x0)) + 12, self.size)
        pixels = self.cut(rgba)
        polygon = [(x - self.window[0], y - self.window[1]) for x, y in region["polygon"]]
        snap = region["snap"] if region["snap"] is not None else min(max(0.03 * tall, 3.0), 10.0)
        self.alpha, self.colour, self.trace = cut_out(pixels, polygon, snap)
        self.front = _front(region["front"], self.window)
        rows = np.nonzero((self.alpha > 0.5).any(axis=1))[0]
        if not rows.size:
            raise ValueError(f'region "{self.name}": there is nothing inside its polygon')
        self.feet = self.window[1] + rows[-1] + 1                     # lower feet are nearer the viewer
        share = (self.alpha > 0.5).sum() / max((self.trace > 0.5).sum(), 1)
        if not 0.7 < share < 1.2:
            self.note = (f"the cut is {share:.0%} of the trace: trace closer to the outline and look at it "
                         "with `living overlay`, or set \"snap\"")
        seed = zlib.crc32(self.name.encode("utf-8"))
        self.seed = (seed % 1009) / 1009.0                            # so no two breathe or blink in step
        self.cached = None

    def settle(self, rgba, nearer, everyone):
        """Where nearer characters or its "front" stand before it, it goes on behind them: its shape
        carried on from what shows, painted with its own colours. Then its spot is filled, with no
        paint borrowed from any character or from what is in front, and its puppet is built.
        nearer, everyone: the pixels of the nearer characters and of all of them, here."""
        pixels = self.cut(rgba)
        # and a rim more: its soft edge must not travel along on what is behind
        blocked = ndimage.binary_dilation(nearer | (self.front > 0.5), iterations=2)
        alpha, colour = np.where(blocked, 0.0, self.alpha).astype(np.float32), self.colour
        hidden = blocked & (self.trace > 0.5)
        if hidden.any() and (alpha > 0.9).any():
            colour = effects.inpaint(colour, hidden, known=alpha > 0.9)
            carried = effects.inpaint(alpha[..., None], blocked, rounds=300)[..., 0]
            alpha = np.where(hidden & (carried > 0.5), self.trace, alpha)
        self.visible = (self.alpha > 0.5) & ~blocked
        self.hole = ndimage.binary_dilation((self.alpha > 0.004) & ~nearer, iterations=2) & (self.front < 0.5)
        self.fill = _behind(pixels, self.hole | ndimage.binary_dilation(everyone | (self.front > 0.5), iterations=2))
        self.painted = pixels.copy()

        figure = np.dstack([colour, alpha * pixels[..., 3]])
        figure = np.where(figure[..., 3:4] >= 1.0, np.clip(figure + 0.5, 0, 255), 0).astype(np.uint8)
        rows, cols = np.nonzero(figure[..., 3] > 127)
        if not rows.size:
            raise ValueError(f'region "{self.name}": all of it is behind other characters or its "front"')
        bottom, tall = rows.max() + 1, rows.max() + 1 - rows.min()
        feet = cols[rows >= bottom - max(2, tall // 10)]
        x0, y0 = self.window[:2]
        where = f'region "{self.name}"'
        rig = dict(self.region["rig"])
        anchor = rig.get("anchor", [x0 + float(np.median(feet)) + 0.5, float(y0 + bottom)])
        rig = _rig(rig, self.size, anchor, rig.get("height", float(tall)), where)
        rig = {**_shift(rig, x0, y0), "size": [figure.shape[1], figure.shape[0]]}
        try:
            self.puppet = Puppet(figure, rig).for_clip(self.clip)       # a wave lifts its arm off first
        except rigs.RigError as error:
            raise ValueError(f"{where}: {error}") from None

    def prepare(self):
        """The rest render and every pixel the loop may change."""
        self.rest = self._draw(motion.Pose(self.puppet.rig), 0.0)
        busy = [abs(_cycles(self.duration, self.speed * m["speed"], 1.0)) for m in self.region["moves"]]
        samples = max([48] + [12 * n for n in busy])
        cover = (self.rest[..., 3] > 0.5) | self.hole
        for i in range(samples):
            cover |= self._draw(self.pose(i / samples), i / samples)[..., 3] > 0.5
        self.reach = ndimage.binary_dilation(cover, iterations=2) & (self.front < 1.0)

    def _clock(self, t):
        """Where the clip is at loop time t. A looping clip runs whole cycles; a one-off (a wave, a
        cheer) plays at its own pace now and then and rests in between."""
        clip = motion.CLIPS[self.clip]
        natural = clip.frames / clip.fps
        if clip.loop:
            return (_cycles(self.duration, self.speed, PERIOD.get(self.clip, natural)) * t + self.seed) % 1.0
        if not self.speed:
            return 0.0
        times = max(1, int(round(abs(self.speed) * self.duration / 4.0)))
        share = min(1.0, natural * times / self.duration)
        return min(max(((t * times) % 1.0 - (1.0 - share) * self.seed) / share, 0.0), 1.0)

    def pose(self, t):
        """The clip and the moves at loop time t, measured from time 0: the first frame is the painting."""
        rig = self.puppet.rig
        pose = motion.Pose(rig)
        k = self.amount
        if not k:
            return pose
        now, then = (motion.pose(self.clip, self._clock(u), rig) for u in (t, 0.0))
        pairs = [(pose.root, now.root, then.root)]
        pairs += [(pose.parts[n], now.parts[n], then.parts[n]) for n in pose.parts]
        for move, a, b in pairs:
            for key in ("angle", "dx", "dy", "shear"):
                setattr(move, key, k * (getattr(a, key) - getattr(b, key)))
            move.sx, move.sy = 1.0 + k * (a.sx / b.sx - 1.0), 1.0 + k * (a.sy / b.sy - 1.0)
        pose.about_middle, pose.mood = now.about_middle, now.mood
        pose.eye_scale = 1.0 + k * (now.eye_scale - then.eye_scale)
        pose.glow = k * max(0.0, now.glow - then.glow)
        pose.lift = k * max(0.0, now.lift - then.lift)
        fade = min(1.0, min(t % 1.0, 1.0 - t % 1.0) / 0.08)         # nothing new on the first frame
        shut = (1.0 - now.eyes) * (1.0 if then.eyes > 0.99 else fade)
        pose.eyes = 0.0 if shut > 0.5 else 1.0
        if self.clip == "idle":
            pose.eyes = _blink(t, self.duration, (self.seed * 7.0) % 1.0) if self.speed else 1.0
        if fade > 0:
            pose.particles = [{**p, "alpha": p.get("alpha", 1.0) * fade} for p in now.particles]
        for move in self.region["moves"]:
            n = _cycles(self.duration, self.speed * move["speed"], 1.0)
            angle = k * move["swing"] * (math.sin(TAU * (n * t + move["phase"])) - math.sin(TAU * move["phase"]))
            name = move["part"]                                       # degrees as asked, also for a held arm
            pose.parts[name].add(angle=angle / self.puppet.swing.get(name, 1.0))
        return pose

    def _draw(self, pose, t):
        """The puppet over its window, premultiplied 0..255, without what stands in front."""
        x, y = self.puppet.offset
        h, w = self.puppet.base.shape[:2]
        H, W = self.front.shape
        canvas = self.puppet.render(pose, t, (x, y, W - x - w, H - y - h), shadow=False)
        return (canvas * (255.0 * (1.0 - self.front))[..., None]).astype(np.float32)

    def depth(self, t):
        return self.feet

    def layer_at(self, t):
        """(window, premultiplied pixels) at loop time t."""
        if self.cached is None or self.cached[0] != t:
            self.cached = (t, self._draw(self.pose(t), t))
        return self.window, self.cached[1]

    def lift(self, frame):
        self.stage.fresh()
        area = self.cut(frame)
        clean = self.hole & (area == self.painted).all(axis=2)        # leave what an earlier lift filled
        area[clean] = self.cut(self.stage.lifted)[clean]

    def draw(self, frame, t):
        self.stage.compose(self, frame, t, self.window)

    def sketch(self, d, at, colour):
        """The trace (thin), the outline the cut found (white), and the rig, for `living overlay`."""
        points = [at(x, y) for x, y in self.region["polygon"]]
        d.line(points + points[:1], fill=colour + (120,), width=1)
        x0, y0 = self.window[:2]
        solid = self.alpha > 0.5
        for y, x in zip(*np.nonzero(solid & ~ndimage.binary_erosion(solid))):
            px, py = at(x + x0 + 0.5, y + y0 + 0.5)
            d.ellipse((px - 1, py - 1, px + 1, py + 1), fill=(255, 255, 255, 230))
        ox, oy = x0 + self.puppet.offset[0], y0 + self.puppet.offset[1]
        for part in self.puppet.rig["parts"]:
            if part.get("polygon"):
                points = [at(x + ox, y + oy) for x, y in part["polygon"]]
                d.line(points + points[:1], fill=colour + (255,), width=2)
            px, py = at(part["pivot"][0] + ox, part["pivot"][1] + oy)
            d.ellipse((px - 4, py - 4, px + 4, py + 4), fill=colour + (255,), outline=(255, 255, 255, 255))
        for eye in self.puppet.rig["eyes"]:
            (x, y), (rx, ry) = eye["center"], eye["radius"]
            d.ellipse((*at(x + ox - rx, y + oy - ry), *at(x + ox + rx, y + oy + ry)), outline=(0, 255, 255, 255))


# ------------------------------------------------------------------ a visitor walking through

def _scaled(rig, kx, ky):
    """A rig drawn at another size."""
    def p(q):
        return [q[0] * kx, q[1] * ky]
    out = {**rig, "anchor": p(rig["anchor"]), "height": rig["height"] * ky}
    out["parts"] = [{**part, "pivot": p(part["pivot"]),
                     **({"polygon": [p(q) for q in part["polygon"]]} if part.get("polygon") else {})}
                    for part in rig["parts"]]
    out["eyes"] = [{**e, "center": p(e["center"]), "radius": p(e["radius"])} for e in rig["eyes"]]
    out["glows"] = [{**g, "center": p(g["center"]), "radius": g["radius"] * ky} for g in rig["glows"]]
    out["fx"] = [{**f, "polygon": [p(q) for q in f["polygon"]]} for f in rig["fx"]]
    if isinstance(rig.get("sparkles"), list):
        out["sparkles"] = [[x * kx, y * ky, r * ky] for x, y, r in rig["sparkles"]]
    return out


def _visitor(region, tall):
    """The walker's painting as a puppet `tall` pixels high."""
    where = f'region "{region["name"]}"'
    source, given = Path(region["picture"]), region.get("rig")
    if not source.exists():
        raise ValueError(f"{where}: no picture at {source} (it is named from the living file)")
    if given and not Path(given).is_file():
        raise ValueError(f"{where}: no rig at {given} (it is named from the living file)")
    try:
        picture = files.load_picture(source)
        figure, shadow = picture["figure"], picture["shadow"]
        rig = files.load_rig(source, figure, given)[0]
        k = tall / rig["height"]
        if abs(k - 1.0) > 0.01:
            h, w = figure.shape[:2]
            size = (max(8, int(round(w * k))), max(8, int(round(h * k))))
            figure, shadow = matte.resize(figure, size), matte.resize(shadow, size)
            rig = {**_scaled(rig, size[0] / w, size[1] / h), "size": list(size)}
        return Puppet(figure, rig, shadow)
    except (rigs.RigError, OSError) as error:
        raise ValueError(f"{where}: {error}") from None


def _pace(x, ramp):
    """(share of the way, speed 0..1) at share x of a leg's time: off, up to pace, and to a stop."""
    if x > 0.5:
        share, speed = _pace(1.0 - x, ramp)
        return 1.0 - share, speed
    top = 1.0 / (1.0 - ramp)
    if x < ramp:
        u = x / ramp
        return top * ramp * (u ** 3 - u ** 4 / 2), u * u * (3.0 - 2.0 * u)
    return top * (ramp / 2 + x - ramp), 1.0


class _Walker(_Mover):
    """A separate painted character walking its path there and back, once a loop."""

    layer = 2.5
    adds = True                       # something added to the picture, as drifting petals are
    rest = None                       # it is not in the painting, so there is nothing to take away

    def __init__(self, rgba, region, duration):
        super().__init__(rgba, region, duration)
        path = np.array(region["path"], float)
        path = path[np.concatenate([[True], np.hypot(*np.diff(path[:, :2], axis=0).T) > 1e-6])]
        if self.speed < 0:
            path = path[::-1]
        self.path = path
        self.at = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path[:, :2], axis=0).T))])
        self.length = float(self.at[-1])
        # the steps follow the ground covered: a cycle is STEP of the height the walker has there
        self.s = np.linspace(0.0, self.length, int(self.length) + 2)
        rate = 1.0 / (STEP * np.interp(self.s, self.at, path[:, 2]))
        cycles = np.concatenate([[0.0], np.cumsum((rate[1:] + rate[:-1]) / 2 * np.diff(self.s))])
        steps = max(1, int(round(2 * cycles[-1])))                   # a leg ends on a whole step
        self.stride = STEP * cycles[-1] / (steps / 2)
        self.cycles = cycles * (steps / 2) / cycles[-1]
        self.rounds = abs(_cycles(duration, self.speed, duration))
        seconds = duration / max(self.rounds, 1)
        self.pause = min(0.5 / seconds, 0.1)                          # at each end, to turn round
        self.leg = 0.5 - self.pause
        self.ramp = min(0.5, 0.35 / (self.leg * seconds))

        self.puppet = _visitor(region, float(path[:, 2].max()))
        rig = self.puppet.rig
        self.looks = {"right": 1.0, "left": -1.0}.get(rig["facing"], 0.0)
        self.shadow = "soft" if self.puppet.shadow is None else "picture"
        h, w = self.puppet.figure.shape[:2]
        ax, ay = rig["anchor"]
        tall = self.puppet.H
        self.half = max(ax, w - ax, 0.4 * tall) + 0.1 * tall
        self.up, self.down = ay + 0.15 * tall, max(h - ay, 0.1 * tall) + 0.05 * tall
        self.seed = (zlib.crc32(self.name.encode("utf-8")) % 1009) / 1009.0
        self.cached = None
        self._lay_out(region["front"])
        if self.rounds:
            speed = 2 * self.length * self.rounds / (duration * 2 * self.leg) / float(path[:, 2].mean())
            if speed > 1.3:
                self.note = (f"walks {speed:.1f} of its own heights a second: make the loop longer "
                             f"(--seconds {math.ceil(duration * speed / 0.8)})")

    def _box(self, x, y, tall):
        k = tall / self.puppet.H
        return (x - self.half * k, y - self.up * k, x + self.half * k, y + self.down * k)

    def _lay_out(self, front):
        """The window and reach: everywhere along the path its box can be, but not what is in front."""
        s = np.union1d(np.linspace(0.0, self.length, int(self.length / 4) + 2), self.at)
        boxes = [_window(self._box(*(np.interp(u, self.at, self.path[:, i]) for i in range(3))), 4, self.size)
                 for u in s]
        boxes = np.array(boxes)
        self.window = (int(boxes[:, 0].min()), int(boxes[:, 1].min()),
                       int(boxes[:, 2].max()), int(boxes[:, 3].max()))
        x0, y0, x1, y1 = self.window
        self.reach = np.zeros((y1 - y0, x1 - x0), bool)
        for bx0, by0, bx1, by1 in boxes:
            self.reach[by0 - y0:by1 - y0, bx0 - x0:bx1 - x0] = True
        self.front = _front(front, self.window)
        self.reach &= self.front < 1.0

    def place(self, t):
        """At loop time t: (x, y, height, heading (unit x, y), walking 0..1, step cycles)."""
        u = (self.rounds * t) % 1.0
        share, pace = 0.0, 0.0
        if u < self.leg:
            share, pace = _pace(u / self.leg, self.ramp)
        elif u < self.leg + self.pause:
            share = 1.0
        elif u < 2 * self.leg + self.pause:
            share, pace = _pace((u - self.leg - self.pause) / self.leg, self.ramp)
            share = 1.0 - share
        s = share * self.length
        x, y, tall = (float(np.interp(s, self.at, self.path[:, i])) for i in range(3))
        cycles = float(np.interp(s, self.s, self.cycles))
        if u >= self.leg + self.pause:                                # on the way back the steps go on
            cycles = 2 * float(self.cycles[-1]) - cycles
        i = int(np.clip(np.searchsorted(self.at, s, "right") - 1, 0, len(self.at) - 2))
        way = self.path[i + 1, :2] - self.path[i, :2]
        way = way / np.hypot(*way)
        if not (u < self.leg + self.pause / 2 or u >= 1.0 - self.pause / 2):
            way = -way
        return x, y, tall, way, min(1.0, pace / 0.6), cycles

    def facing(self, t):
        """How a sideways painting is drawn: 1 as painted, -1 mirrored, and a quick turn between."""
        if not self.looks or not self.rounds:
            return 1.0
        along = self.path[-1, 0] - self.path[0, 0]                    # which way, where the path goes straight up
        turns = []
        for shift in np.linspace(-0.14, 0.14, 9):
            way = self.place(t + shift / self.duration)[3]
            x = way[0] if abs(way[0]) > 0.2 else along
            turns.append(math.copysign(1.0, x or 1.0))
        mean = float(np.mean(turns)) * self.looks
        return math.copysign(max(abs(mean), 0.2), mean or 1.0)

    def pose(self, t, way, walking, cycles, mirrored):
        """The kit's walk at this step, with the feet set on the ground: the foot that stands stays
        where it was put while the body goes past it, the other swings on ahead."""
        rig = self.puppet.rig
        pose = motion.Pose(rig)
        motion.walk(pose, cycles % 1.0)
        w = walking * self.amount
        for move in pose.parts.values():
            move.angle, move.dx, move.dy, move.shear = w * move.angle, w * move.dx, w * move.dy, w * move.shear
            move.sx, move.sy = 1.0 + w * (move.sx - 1.0), 1.0 + w * (move.sy - 1.0)
        reach = self.stride / 4                        # a foot goes this far ahead of the body, and behind
        for part in pose.of("foot"):
            u = (cycles + part.get("phase", 0.0 if part["side"] != "right" else 0.5)) % 1.0
            if u < 0.5:                                # swinging forward, off the ground
                along, up = reach * (8 * u * u * (3 - 4 * u) - 1), 0.05 * math.sin(TAU * u)
            else:                                      # standing: back as fast as the body goes on
                along, up = reach * (1 - 4 * (u - 0.5)), 0.0
            pose.parts[part["name"]] = motion.Move(dx=walking * along * way[0] * (-1 if mirrored else 1),
                                                   dy=walking * along * way[1] - w * up)
        pose.glow *= w
        pose.eyes = _blink(t, self.duration, self.seed)
        return pose

    def depth(self, t):
        return self.place(t)[1]

    def layer_at(self, t):
        """(window, premultiplied pixels) at loop time t, drawn twice as fine and averaged down."""
        if self.cached is not None and self.cached[0] == t:
            return self.cached[1:]
        x, y, tall, way, walking, cycles = self.place(t)
        turn = self.facing(t)
        window = _window(self._box(x, y, tall), 2, self.size)
        x0, y0, x1, y1 = window
        k = tall / self.puppet.H
        ax, ay = self.puppet.rig["anchor"]
        view = warp.scale(2) @ warp.translate(x - x0, y - y0) @ warp.scale(turn * k, k) @ warp.translate(-ax, -ay)
        canvas = self.puppet.render(self.pose(t, way, walking, cycles, turn < 0), t, (0, 0, 0, 0), 2 * k,
                                    particles=False, shadow=self.shadow, onto=(view, ((y1 - y0) * 2, (x1 - x0) * 2)))
        layer = canvas.reshape(y1 - y0, 2, x1 - x0, 2, 4).mean(axis=(1, 3))
        front = self.front[y0 - self.window[1]:y1 - self.window[1], x0 - self.window[0]:x1 - self.window[0]]
        layer = (layer * (255.0 * (1.0 - front))[..., None]).astype(np.float32)
        self.cached = (t, window, layer)
        return window, layer

    def lift(self, frame):
        self.stage.fresh()

    def draw(self, frame, t):
        if self.amount:
            self.stage.compose(self, frame, t, self.layer_at(t)[0])

    def sketch(self, d, at, colour):
        """The path, how tall the walker is at its points, and what is drawn over it."""
        points = [at(x, y) for x, y, _ in self.region["path"]]
        d.line(points, fill=colour + (255,), width=3)
        for x, y, tall in self.region["path"]:
            d.line([at(x, y), at(x, y - tall)], fill=colour + (200,), width=2)
            px, py = at(x, y)
            d.ellipse((px - 5, py - 5, px + 5, py + 5), fill=colour + (255,), outline=(255, 255, 255, 255))
        for polygon in self.region["front"]:
            points = [at(x, y) for x, y in polygon]
            d.line(points + points[:1], fill=(255, 255, 255, 255), width=2)


# ------------------------------------------------------------------ the stage they share

class _Stage:
    """The painting with the characters lifted off, and the drawing of the whole cast over it."""

    def __init__(self, rgba, movers):
        members = [m for m in movers if m.kind in KEYS]
        self.rgba, self.members, self.under = rgba, members, None
        characters = sorted((m for m in members if m.kind == "character"), key=lambda m: -m.feet)
        taken, everyone = np.zeros(rgba.shape[:2], bool), np.zeros(rgba.shape[:2], bool)
        for m in characters:
            m.cut(everyone)[...] |= m.alpha > 0.004
        for m in characters:                                          # nearest first
            m.settle(rgba, m.cut(taken).copy(), m.cut(everyone))
            m.cut(taken)[m.visible] = True
        self.lifted = rgba.copy()                                     # what lies under the cast at rest
        for m in characters:
            m.cut(self.lifted)[m.hole] = m.fill[m.hole]
        for m in movers:
            if isinstance(m, _Object):                   # by then these have put their own paint back
                m.cut(self.lifted)[m.mask] = m.cut(rgba)[m.mask]
        for m in members:
            m.stage = self
        for m in characters:
            m.prepare()

    def fresh(self):
        """A new frame is begun: forget what lay under the last one."""
        self.under = None

    def compose(self, mover, frame, t, window):
        """What the cast looks like in a window, put on the pixels there that the mover may change."""
        if self.under is None:                    # the frame before any of the cast was drawn on it
            self.under = frame.copy()
        near, far = 3, 2 * max(2, int(round(1.3 * mover.unit))) + 1
        x0, y0 = max(0, window[0] - far), max(0, window[1] - far)
        x1, y1 = min(mover.size[0], window[2] + far), min(mover.size[1], window[3] + far)
        area = (slice(y0, y1), slice(x0, x1))
        now = _premultiplied(self.under[area])
        bare = _premultiplied(self.lifted[area])
        mine, still = np.zeros_like(now), np.zeros_like(now)        # the cast alone, now and at rest
        covered, before = np.zeros((y1 - y0, x1 - x0), np.float32), np.zeros((y1 - y0, x1 - x0), np.float32)
        unused = np.zeros_like(covered)
        for member in sorted(self.members, key=lambda m: m.depth(t)):
            a0, b0, a1, b1 = member.window
            if a0 >= x1 or a1 <= x0 or b0 >= y1 or b1 <= y0 or not (member.amount or member.kind == "character"):
                continue
            at, layer = member.layer_at(t)
            left, top = max(x0, at[0]), max(y0, at[1])
            right, bottom = min(x1, at[2]), min(y1, at[3])
            if right <= left or bottom <= top:
                continue
            there = (slice(top - y0, bottom - y0), slice(left - x0, right - x0))
            part = (slice(top - at[1], bottom - at[1]), slice(left - at[0], right - at[0]))
            _over(now[there], layer[part], covered[there])
            _over(mine[there], layer[part], unused[there])
            if member.rest is not None:
                _over(bare[there], member.rest[part], before[there])
                _over(still[there], member.rest[part], unused[there])
        a0, b0 = mover.window[:2]
        rows, cols = np.nonzero(mover.reach[window[1] - b0:window[3] - b0, window[0] - a0:window[2] - a0])
        rows, cols = rows + window[1] - y0, cols + window[0] - x0
        painted = self.rgba[area][rows, cols]
        original = _premultiplied(painted)
        # What the cut does not reproduce at rest (a painted rim of light, say) goes back, except where
        # the cast there has changed, or has drawn away: left alone it would hang there as a ghost
        # outline. Next to the ground it left it is gone, a little further off half faded.
        lost = np.clip(before - covered, 0.0, 1.0)
        gone = (ndimage.maximum_filter(lost, near) + ndimage.maximum_filter(lost, far)) / 2
        kept = (1.0 - np.clip(np.abs(mine - still).max(axis=2) / 24.0, 0.0, 1.0)) * (1.0 - gone)
        out = now[rows, cols] + (original - bare[rows, cols]) * kept[rows, cols, None]
        out[:, 3] = np.clip(out[:, 3], 0.0, 255.0)
        out[:, :3] = np.clip(out[:, :3], 0.0, out[:, 3:4])
        pixels = _straight(out)
        same = (np.abs(out - original) < 0.25).all(axis=1)
        pixels[same] = painted[same]
        frame[area][rows, cols] = pixels


def make(rgba, region, duration):
    return (_Character if region["kind"] == "character" else _Walker)(rgba, region, duration)


def join(rgba, movers):
    """One stage for all the characters and walkers among the movers."""
    _Stage(rgba, movers)
