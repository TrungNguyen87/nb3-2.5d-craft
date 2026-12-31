"""Making a still scene painting move, region by region, without repainting it.

A small JSON file beside the picture says where the water, the leaves, the flame or
the banner is. Each region then moves in its own calm, looping way:

    water      ripples; with "flow": "down" it pours, for a waterfall
    foliage    sways and rustles, held at its base
    flame      an open fire flickers (only its bright, coloured paint moves)
    glow       breathes light, slowly: the kind for lamps, lanterns, windows and crystals
    smoke      wavers upwards; with "flow": "up" it streams, for soft see-through smoke
    cloud      drifts there and back; with "flow": "left" it goes on and on, for mist
    cloth      a banner or awning waves from its held edge
    float      an object is lifted out, the spot behind it filled, and it bobs
    spin       windmill blades or a wheel turn around a pivot, filled behind
    swing      a lantern, basket, sign or cable car is lifted out and rocks about its pivot
    particles  petals, leaves, fireflies, snow or sparkles inside a box
    character  someone painted in the picture breathes, blinks, waves (cast.py)
    walker     a separate painted character walks a path through the picture (cast.py)

What moves is the painting's own paint, moved; glow, flame, water and cloth also
light or shade it a little. The only new paint is particles, a walker, and the soft
blend of surrounding colours put behind a lifted object (never seen at rest). Nothing
outside a region changes by a byte, every loop closes, and the first frame is the
painting itself (a walker, snow, petals, leaves and fireflies are added to it). "phase"
sets a region out of step with its neighbours; a "camera" then slides the finished
frame by depth, as if the viewer moved a little.
"""

import json
import math
import re
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import effects, export, matte
from .puppet import Animation

TAU = 2.0 * math.pi
KINDS = ("water", "foliage", "flame", "glow", "smoke", "cloud", "cloth", "float", "spin", "swing", "particles")
STYLES = ("petals", "leaves", "fireflies", "snow", "sparkles")
ANCHORS = ("bottom", "top", "left", "right", "none")
HELD = {"foliage": "bottom", "flame": "bottom", "cloth": "top", "smoke": "bottom"}
FLOWS = {"down": (0.0, 1.0), "up": (0.0, -1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}
PERIOD = {"water": 2.0, "pour": 1.0, "foliage": 4.0, "flame": 1.0, "glow": 4.0, "smoke": 2.0, "cloud": 8.0,
          "cloth": 2.0, "float": 4.0, "spin": 4.0, "swing": 3.0, "fireflies": 4.0, "sparkles": 2.0,
          "camera": 8.0}                                                                     # seconds
KEYS = ("name", "kind", "polygon", "box", "amount", "speed", "anchor", "pivot", "count", "style", "color", "flow",
        "phase")
CAMERA_KEYS = ("amount", "speed", "depth", "still", "areas", "note", "comment")
AREA_KEYS = ("name", "polygon", "box", "depth", "note", "comment")
SWING = math.radians(4.0)                      # how far "amount": 1 rocks a hanging thing, each way
TINTS = {"petals": ("#ffc4d8", "#ffe3ec", "#ff9fbd"), "leaves": ("#9cc44a", "#c9b347", "#e2963a", "#6fa63a"),
         "snow": ("#ffffff", "#e9f2ff"), "fireflies": ("#fff0a0", "#dcff94"),
         "sparkles": ("#fff3bd", "#ffffff", "#c9ecff")}
CAST = ("character", "walker")                  # people of the painting and visitors to it: cast.py
KINDS += CAST


# ------------------------------------------------------------------ the spec

def read_json(text):
    """JSON that may carry // and /* */ comments and trailing commas, so a spec can explain itself."""
    def drop(pattern, source):
        def blank(found):
            piece = found.group(0)
            return piece if piece.startswith('"') else "\n" * piece.count("\n") + " "
        return re.sub(pattern, blank, source, flags=re.S)
    text = drop(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', text)
    return json.loads(drop(r'"(?:\\.|[^"\\])*"|,(?=\s*[\]}])', text))


def _numbers(value, count):
    ok = isinstance(value, (list, tuple)) and len(value) == count
    return ok and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                      for v in value)


def validate(spec, folder=None):
    """Fill defaults, check names and numbers. Returns a new dict; every region gets a polygon.
    Files a region names (a walker's picture) are looked for from folder."""
    if not isinstance(spec, dict):
        raise ValueError('a living spec is a JSON object: {"size": [width, height], "regions": [...]}')
    size = spec.get("size")
    if not (_numbers(size, 2) and min(size) >= 1):
        raise ValueError('the spec needs "size": [width, height] of the picture it was made for')
    if not isinstance(spec.get("regions"), list):
        raise ValueError('the spec needs "regions": a list (it may be empty)')
    w, h = int(size[0]), int(size[1])
    regions, names = [], set()
    for i, region in enumerate(spec["regions"]):
        if not isinstance(region, dict):
            raise ValueError(f"region {i + 1} is not an object")
        r = dict(region)
        kind = r.get("kind")
        if kind in STYLES:                             # "kind": "snow" is short for particles of snow
            r["style"], kind = kind, "particles"
        if kind not in KINDS:
            raise ValueError(f'region {i + 1}: "kind" is one of {", ".join(KINDS)}, not {kind!r}')
        name = str(r.get("name") or f"{kind}_{i + 1}")
        where = f'region "{name}"'
        if name in names:
            raise ValueError(f"{where}: two regions have this name")
        names.add(name)
        if kind in CAST:                               # their own keys and checks
            from . import cast
            regions.append(cast.validate({**r, "name": name, "kind": kind}, where, (w, h), folder))
            continue
        unknown = [k for k in r if k not in KEYS and not k.startswith("_") and k not in ("note", "comment")]
        if unknown:
            raise ValueError(f"{where}: unknown key {unknown[0]!r}; the keys are {', '.join(KEYS)}")
        r.update(name=name, kind=kind, polygon=_outline(r, where, w, h))
        for key, low in (("amount", 0.0), ("speed", -20.0)):
            value = r.setdefault(key, 1.0)
            if not (_numbers([value], 1) and low <= value <= 20.0):
                raise ValueError(f'{where}: "{key}" is a number from {low:g} to 20 (1 is normal)')
        r.setdefault("anchor", HELD.get(kind, "none"))
        if r["anchor"] not in ANCHORS:
            raise ValueError(f'{where}: "anchor" (the held side) is one of {", ".join(ANCHORS)}')
        if r.get("flow") not in (None, *FLOWS):
            raise ValueError(f'{where}: "flow" is one of {", ".join(FLOWS)}')
        count = r.get("count")
        if count is not None and not (isinstance(count, int) and 1 <= count <= 1000):
            raise ValueError(f'{where}: "count" is a whole number from 1 to 1000')
        if kind in ("spin", "swing") and not _numbers(r.get("pivot"), 2):
            what = "the hub it turns around" if kind == "spin" else "the point it hangs from"
            raise ValueError(f'{where}: needs "pivot": [x, y], {what}')
        phase = r.setdefault("phase", 0.0)
        if not (_numbers([phase], 1) and 0.0 <= phase <= 1.0):
            raise ValueError(f'{where}: "phase" is a number from 0 to 1, how far into its cycle it is')
        if kind == "particles" and r.setdefault("style", "petals") not in STYLES:
            raise ValueError(f'{where}: "style" is one of {", ".join(STYLES)}')
        colour = r.get("color")
        if colour is not None:
            colours = [colour] if isinstance(colour, str) else colour
            if not (isinstance(colours, list) and colours and
                    all(isinstance(c, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", c) for c in colours)):
                raise ValueError(f'{where}: "color" is "#rrggbb" or a list of them')
        regions.append(r)
    out = {**spec, "size": [w, h], "regions": regions}
    if spec.get("camera") is not None:
        out["camera"] = _camera_spec(spec["camera"], w, h)
    return out


def _outline(r, where, w, h):
    """The polygon of a region or a camera area: its "polygon", or the corners of its "box"."""
    polygon = r.get("polygon")
    if polygon is None:
        box = r.get("box")
        if not (_numbers(box, 4) and box[2] > 0 and box[3] > 0):
            raise ValueError(f'{where}: needs "polygon": [[x, y], ...] or "box": [x, y, width, height]')
        x, y, bw, bh = box
        polygon = [[x, y], [x + bw, y], [x + bw, y + bh], [x, y + bh]]
    if not (isinstance(polygon, list) and len(polygon) >= 3 and all(_numbers(q, 2) for q in polygon)):
        raise ValueError(f'{where}: "polygon" is three or more [x, y] points')
    xs, ys = [q[0] for q in polygon], [q[1] for q in polygon]
    if min(max(xs), w) - max(min(xs), 0) < 2 or min(max(ys), h) - max(min(ys), 0) < 2:
        raise ValueError(f"{where}: lies outside the {w}x{h} picture, or is thinner than 2 pixels")
    return [[float(x), float(y)] for x, y in polygon]


def _camera_spec(camera, w, h):
    """The "camera" of a spec, checked, with its defaults filled in."""
    if not isinstance(camera, dict):
        raise ValueError('"camera" is an object: {"depth": 0.5, "areas": [{"box": [x, y, w, h], "depth": 1}]}')
    unknown = [k for k in camera if k not in CAMERA_KEYS and not k.startswith("_")]
    if unknown:
        raise ValueError(f"camera: unknown key {unknown[0]!r}; the keys are {', '.join(CAMERA_KEYS)}")
    out = dict(camera)
    for key, usual, low, high in (("amount", 1.0, 0.0, 3.0), ("speed", 1.0, -20.0, 20.0),
                                  ("depth", 1.0, 0.0, 3.0), ("still", 1.0, 0.0, 3.0)):
        value = out.setdefault(key, usual)
        if not (_numbers([value], 1) and low <= value <= high):
            raise ValueError(f'camera: "{key}" is a number from {low:g} to {high:g}, not {value!r}')
    areas = out.setdefault("areas", [])
    if not isinstance(areas, list):
        raise ValueError('camera: "areas" is a list of {"polygon" or "box", "depth"}')
    out["areas"] = []
    for i, area in enumerate(areas):
        where = f"camera area {i + 1}"
        if not isinstance(area, dict):
            raise ValueError(f"{where} is not an object")
        unknown = [k for k in area if k not in AREA_KEYS and not k.startswith("_")]
        if unknown:
            raise ValueError(f"{where}: unknown key {unknown[0]!r}; the keys are {', '.join(AREA_KEYS)}")
        depth = area.get("depth")
        if not (_numbers([depth], 1) and 0.0 <= depth <= 3.0):
            raise ValueError(f'{where}: needs "depth": a number from 0 (far) to 3 (near)')
        out["areas"].append(dict(area, polygon=_outline(area, where, w, h)))
    return out


def load(path):
    """Read a spec file (JSON, // comments allowed) and validate it."""
    try:
        spec = read_json(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON (line {error.lineno}: {error.msg})") from None
    return validate(spec, Path(path).parent)


# ------------------------------------------------------------------ pixels

def _bytes(values):
    return np.clip(values + 0.5, 0, 255).astype(np.uint8)


def _ease(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _premultiplied(pixels):
    out = pixels.astype(np.float32)
    out[..., :3] *= out[..., 3:4] / 255.0
    return out


def _straight(pm):
    """Premultiplied 0..255 values back to straight RGBA bytes."""
    a = pm[..., 3:4]
    colour = np.where(a > 0.5, pm[..., :3] * 255.0 / np.maximum(a, 0.5), 0.0)
    return _bytes(np.concatenate([colour, a], axis=-1))


class _Patch:
    """A window of a picture, ready to be read anywhere near it with cubic sharpness."""

    def __init__(self, picture, window, margin):
        x0, y0, x1, y1 = window
        H, W = picture.shape[:2]
        ax0, ay0, ax1, ay1 = x0 - margin, y0 - margin, x1 + margin, y1 + margin
        cut = picture[max(0, ay0):min(H, ay1), max(0, ax0):min(W, ax1)]
        cut = np.pad(cut, ((max(0, -ay0), max(0, ay1 - H)), (max(0, -ax0), max(0, ax1 - W)), (0, 0)),
                     mode="symmetric")
        channels = 3 if (cut[..., 3] == 255).all() else 4
        values = _premultiplied(cut)
        self.coeffs = [ndimage.spline_filter(values[..., c].astype(np.float64), order=3, mode="mirror")
                       for c in range(channels)]
        self.origin = (ax0, ay0)

    def fetch(self, xs, ys):
        """Premultiplied RGBA (n x 4) at picture points; pixel centres lie at +0.5."""
        coords = np.stack([ys - 0.5 - self.origin[1], xs - 0.5 - self.origin[0]])
        out = np.full((xs.size, 4), 255.0, np.float32)
        for c, coeff in enumerate(self.coeffs):
            out[:, c] = ndimage.map_coordinates(coeff, coords, order=3, mode="mirror", prefilter=False)
        np.clip(out, 0.0, 255.0, out=out)
        np.minimum(out[:, :3], out[:, 3:4], out=out[:, :3])
        return out


def _seen(values, known, dy, dx):
    """Walking along (dy, dx): for every pixel the last known colour passed and how far back it was."""
    if dy == 0:                                        # a sideways walk is a downward one, transposed
        colour, far = _seen(values.swapaxes(0, 1), known.T, dx, 0)
        return colour.swapaxes(0, 1), far.T
    colour = values.copy()
    far = np.where(known, 0.0, np.inf)
    for y in range(1, len(known)) if dy > 0 else range(len(known) - 2, -1, -1):
        before, steps = np.roll(colour[y - dy], dx, axis=0), np.roll(far[y - dy], dx)
        if dx:
            steps[0 if dx > 0 else -1] = np.inf
        unknown = ~known[y]
        colour[y][unknown] = before[unknown]
        far[y][unknown] = steps[unknown] + 1
    return colour, far


def fill_behind(pixels, hole):
    """What lay behind a lifted object: the colours round the hole, drawn inwards.

    Each pixel takes the middle colour of what lies eight ways from it, so edges stay
    fairly clean, and the result is softened. Soft on purpose: behind a moving thing
    a quiet haze looks calm, invented detail does not.

    Where the thing stands on a clear layer with mostly nothing round it, there is nothing
    past the picture's edges either, and that counts as a way too: nothing is made up.
    """
    rest = pixels[..., 3][~hole]
    # 1: a border of nothing round the picture
    edge = int((pixels[..., 3] == 0).any() and (not rest.size or (rest == 0).mean() > 0.5))
    if not hole.any() or (hole.all() and not edge):
        return pixels.copy()
    values = _premultiplied(pixels)
    ys, xs = np.nonzero(hole)
    around = np.pad(values, ((edge, edge), (edge, edge), (0, 0)))
    known = np.pad(~hole, edge, constant_values=True)
    ways = [_seen(around, known, dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
    colours = np.stack([colour[ys + edge, xs + edge] for colour, _ in ways], axis=1)     # n x 8 x 4
    near = np.stack([1.0 / far[ys + edge, xs + edge] for _, far in ways], axis=1).astype(np.float32)   # 0: nothing
    apart = np.stack([np.abs(colours - colours[:, i:i + 1]).sum(axis=2) for i in range(8)], axis=1)
    cost = np.where(near > 0, (apart * near[:, None, :]).sum(axis=2), np.inf)
    values[ys, xs] = colours[np.arange(ys.size), cost.argmin(axis=1)]
    for _ in range(16):
        values[ys, xs] = ndimage.uniform_filter(values, (3, 3, 1))[ys, xs]
    return np.where(hole[..., None], _straight(values), pixels)


# ------------------------------------------------------------------ geometry

def _window(bbox, margin, size):
    """A box of whole pixels around bbox (x0, y0, x1, y1), inside a (w, h) picture."""
    w, h = size
    x0 = min(w - 1, max(0, int(math.floor(bbox[0])) - margin))
    y0 = min(h - 1, max(0, int(math.floor(bbox[1])) - margin))
    x1 = max(x0 + 1, min(w, int(math.ceil(bbox[2])) + margin))
    y1 = max(y0 + 1, min(h, int(math.ceil(bbox[3])) + margin))
    return (x0, y0, x1, y1)


def _inside(polygon, window):
    x0, y0, x1, y1 = window
    return effects.polygon_mask((y1 - y0, x1 - x0), [(x - x0, y - y0) for x, y in polygon], 4) > 0.5


def _feather(inside, width):
    """0 outside and on the rim, 1 from `width` pixels in. The picture's own edge is not a rim."""
    if inside.all():
        return np.ones(inside.shape, np.float32)
    distance = ndimage.distance_transform_edt(np.pad(inside, 1, mode="edge"))[1:-1, 1:-1]
    return _ease((distance - 0.5) / max(width, 1.0)).astype(np.float32)


def _overlap(a, b, gap):
    return a[0] - gap < b[2] and b[0] < a[2] + gap and a[1] - gap < b[3] and b[1] < a[3] + gap


def _cycles(duration, speed, period):
    """Whole cycles in one loop, so that it closes. A negative speed runs backwards."""
    if speed == 0:
        return 0
    return int(math.copysign(max(1, math.floor(abs(speed) * duration / period + 0.5)), speed))


def _unit(size):
    """About one pixel of a 1000 px painting, in this one."""
    w, h = size
    long = min(max(w, h), 2 * max(min(w, h), 540))           # a panorama is not a huge painting
    return max(0.7, long / 1000.0)


def _from_start(cycles, phase):
    """A sine that has run `cycles` since it was `phase` of a cycle on, measured from where it was then."""
    return math.sin(TAU * (cycles + phase)) - math.sin(TAU * phase)


def _later(field, at):
    """A bend taken `at` (a share of the loop) later, but still measured from the painting, so frame 0
    stays exact: neighbours with another "phase" do not move in step."""
    rest, rest_light = field(at)

    def shifted(t):
        copies, light = field(t + at)
        copies = [(w, dx - x, dy - y) for (w, dx, dy), (_, x, y) in zip(copies, rest)]
        if light is not None:
            light = light - rest_light + 1.0
        return copies, light
    return shifted


class _Mover:
    """One region at work. `window` is what it looks at, `reach` the pixels it may ever change."""

    layer = 1
    note = None
    adds = False                        # something added to the picture (a walker), not a part of it

    def __init__(self, rgba, region, duration):
        H, W = rgba.shape[:2]
        self.size = (W, H)
        self.region, self.name, self.kind = region, region["name"], region["kind"]
        self.amount, self.speed = float(region["amount"]), float(region["speed"])
        self.anchor, self.flow = region["anchor"], region.get("flow")
        self.duration = duration
        self.phase = float(region["phase"])
        self.unit = _unit(self.size)
        xs, ys = zip(*region["polygon"])
        self.bbox = (min(xs), min(ys), max(xs), max(ys))
        self.width, self.height = self.bbox[2] - self.bbox[0], self.bbox[3] - self.bbox[1]

    def amp(self, share, extent, low, high):
        """A distance in pixels: a share of the region, within calm bounds, times "amount"."""
        return min(max(share * extent, low * self.unit), high * self.unit) * self.amount

    def cut(self, array):
        x0, y0, x1, y1 = self.window
        return array[y0:y1, x0:x1]

    @property
    def box(self):
        """[x, y, w, h] around the pixels it may change."""
        x0, y0 = self.window[:2]
        rows, cols = np.nonzero(self.reach)
        if not rows.size:
            return [x0, y0, 1, 1]
        return [int(x0 + cols.min()), int(y0 + rows.min()), int(np.ptp(cols)) + 1, int(np.ptp(rows)) + 1]

    def lift(self, frame):
        pass


# ------------------------------------------------------------------ paint that bends

def _held(m):
    """0 on the held side of the region, 1 at the far side (1 everywhere if nothing is held)."""
    x0, y0, x1, y1 = m.bbox
    if m.anchor == "none":
        return np.ones_like(m.X)
    far = {"bottom": (y1 - m.Y, m.height), "top": (m.Y - y0, m.height),
           "left": (m.X - x0, m.width), "right": (x1 - m.X, m.width)}[m.anchor]
    return np.clip(far[0] / max(far[1], 1.0), 0.0, 1.0)


def _sliding(phase, distance, direction):
    """Two copies of the paint sliding one way, cross-faded so that neither is ever seen to jump."""
    copies = []
    for p in ((phase + 0.5) % 1.0 - 0.5, phase % 1.0 - 0.5):
        copies.append((math.cos(math.pi * p) ** 2, p * distance * direction[0], p * distance * direction[1]))
    return copies


def _water(m):
    u = m.unit
    if m.flow:                                         # pouring water, or a river seen running
        n = _cycles(m.duration, m.speed, PERIOD["pour"])
        way = FLOWS[m.flow]
        along = m.Y if way[0] == 0 else m.X
        far = m.amp(0.2, m.height if way[0] == 0 else m.width, 7, 24)
        side, a = 0.45 * u * m.amount, TAU * along / (20 * u)

        def pour(t):
            q = TAU * n * t
            ripple = side * (np.sin(a - q) - np.sin(a))
            across = (ripple, 0.0) if way[0] == 0 else (0.0, ripple)
            return [(w, dx + across[0], dy + across[1]) for w, dx, dy in _sliding(n * t, far, way)], None
        return pour, far / 2 + 2 * side
    n = _cycles(m.duration, m.speed, PERIOD["water"])
    A = m.amp(0.04, min(m.width, m.height), 0.7, 1.1)
    a1 = TAU * (m.Y + 0.15 * m.X) / (24 * u)
    a2 = TAU * (m.Y - 0.1 * m.X) / (11 * u) + 2.0
    a3 = TAU * m.X / (70 * u)
    glint = np.clip((m.lum - 150) / 80.0, 0, 1) * 0.06 * min(m.amount, 1.5)

    def ripple(t):
        q = TAU * n * t
        d1 = np.sin(a1 - q) - np.sin(a1)
        dx = A * (d1 + 0.5 * (np.sin(a2 - 2 * q) - np.sin(a2)))
        dy = 0.35 * A * (np.sin(a3 + q) - np.sin(a3))
        return [(1.0, dx, dy)], 1.0 + glint * d1
    return ripple, 3 * A


def _foliage(m):
    u = m.unit
    n = _cycles(m.duration, m.speed, PERIOD["foliage"])
    sideways = m.anchor in ("left", "right")
    A = m.amp(0.016, m.width if sideways else m.height, 1.1, 4.0)
    far = _held(m)
    bend = far ** 1.5 if m.anchor != "none" else 0.6
    late = 0.5 * math.pi * (m.X - m.bbox[0]) / max(m.width, 1.0)         # the breeze arrives in turn
    a1 = TAU * (m.X + 0.6 * m.Y) / (23 * u)
    a2 = TAU * (0.7 * m.X - m.Y) / (19 * u) + 1.3
    small = 0.3 * A * (0.3 + 0.7 * far if m.anchor != "none" else 1.0)

    def sway(t):
        q = TAU * n * t
        gust = A * bend * (np.sin(q - late) + np.sin(late))
        d1 = small * (np.sin(a1 + 3 * q) - np.sin(a1))
        d2 = 0.6 * small * (np.sin(a2 + 2 * q) - np.sin(a2))
        dx, dy = (d2, gust + d1) if sideways else (gust + d1, d2)
        return [(1.0, dx, dy)], None
    return sway, 2.6 * A


def _cloth(m):
    u = m.unit
    n = _cycles(m.duration, m.speed, PERIOD["cloth"])
    hanging = m.anchor == "top" and m.height > 1.05 * m.width   # a banner swings, an awning flaps
    flag = m.anchor in ("left", "right")
    A = m.amp(0.028, m.width if flag else m.height, 1.0, 3.0)
    far = _held(m) ** 1.2 if m.anchor != "none" else 0.8
    along = m.Y if hanging else m.X
    wave = min(max((m.height if hanging else m.width) / 1.2, 36 * u), 110 * u)
    a = TAU * (along / wave + 0.6 * (0.0 if hanging else _held(m)))

    def flap(t):
        q = TAU * n * t
        lift = A * far * (np.sin(a - q) - np.sin(a))
        fold = np.cos(a - q) - np.cos(a)
        drag = 0.3 * A * far * fold
        dx, dy = (lift, drag) if hanging else (drag, lift)
        return [(1.0, dx, dy)], 1.0 + 0.05 * min(m.amount, 1.5) * far * fold * m.paint   # folds catch light
    return flap, 2.1 * A


def _cloud(m):
    n = _cycles(m.duration, m.speed, PERIOD["cloud"])
    if m.flow:                                         # onwards for ever: for soft clouds and mist
        far = 0.0 if not n else min(4.0 * m.unit * m.duration / abs(n), 0.2 * m.width) * m.amount
        return (lambda t: (_sliding(n * t, far, FLOWS[m.flow]), None)), far / 2
    A = m.amp(0.03, m.width, 3.0, 9.0)                 # there and back: crisp, never a doubled edge

    def drift(t):
        return [(1.0, A * math.sin(TAU * n * t), 0.0)], None
    return drift, A


def _smoke(m):
    u = m.unit
    n = _cycles(m.duration, m.speed, PERIOD["smoke"])
    A = m.amp(0.07, m.width, 1.0, 4)
    high = np.clip((m.bbox[3] - m.Y) / max(m.height, 1.0), 0, 1)
    loose = np.clip(3 * high, 0, 1) * (0.4 + 0.6 * high) if m.anchor != "none" else 0.8   # held below
    a = TAU * m.Y / min(max(0.7 * m.height, 36 * u), 90 * u)
    b = TAU * (m.Y + 0.4 * m.X) / min(max(0.5 * m.height, 28 * u), 60 * u)
    far = m.amp(0.15, m.height, 5, 20) if m.flow else 0.0

    def rise(t):
        q = TAU * n * t                                  # both waves travel upwards
        dx = A * loose * (np.sin(a + q) - np.sin(a))
        dy = 0.45 * A * loose * (np.sin(b + q) - np.sin(b))
        if not m.flow:
            return [(1.0, dx, dy)], None
        return [(w, x + dx, y + dy) for w, x, y in _sliding(n * t, far, FLOWS[m.flow])], None
    return rise, far / 2 + 2 * A


def _flame(m):
    u = m.unit
    n = _cycles(m.duration, m.speed, PERIOD["flame"])
    A = m.amp(0.035, m.height, 0.7, 2.2)
    k = TAU / min(max(0.7 * m.height, 16 * u), 34 * u)
    a1 = k * (0.7 * m.X + m.Y)
    a2 = k * (-1.3 * m.X + 0.8 * m.Y)

    def lick(t):
        q = TAU * n * t
        d = np.sin(a1 + 2 * q) - np.sin(a1) + 0.6 * (np.sin(a2 + 3 * q) - np.sin(a2))
        light = 1.0 + 0.09 * min(m.amount, 1.5) * (math.sin(2 * q) + 0.6 * math.sin(3 * q))
        return [(1.0, 0.5 * A * d, 0.7 * A * d)], light
    return lick, 2.4 * A


BENDS = {"water": _water, "foliage": _foliage, "cloth": _cloth, "cloud": _cloud, "smoke": _smoke,
         "flame": _flame}


def _hot_paint(pixels, inside):
    """Where the bright paint of a flame is, in the flame's own colour (with room to flicker into)."""
    rgb = pixels[..., :3].astype(np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    top = rgb.max(axis=2)
    saturation = (top - rgb.min(axis=2)) / np.maximum(top, 1.0)
    hot = np.clip((saturation - 0.32) / 0.2, 0, 1) * np.clip((top - 110) / 60.0, 0, 1) * (pixels[..., 3] / 255.0)
    score = hot * saturation * top * inside
    if not (score > 0).any():
        return None
    hue = np.arctan2(math.sqrt(3.0) * (g - b), 2 * r - g - b)
    best = score >= np.percentile(score[score > 0], 80)              # orange, or a blue magic fire
    own = np.angle(np.sum(score[best] * np.exp(1j * hue[best])))
    apart = np.abs(np.angle(np.exp(1j * (hue - own))))
    hot = hot * np.clip((math.radians(75) - apart) / math.radians(25), 0, 1)
    low, high = np.percentile(top[inside], (40, 90))
    if high - low > 20:                        # brass and gold beside the flame are warm too, but dimmer
        hot = hot * np.clip((top - low) / (high - low) * 1.3 - 0.15, 0, 1)
    if (hot * inside).sum() < max(4.0, 0.005 * inside.sum()):
        return None
    return np.clip(ndimage.gaussian_filter(ndimage.maximum_filter(hot, size=3), 0.8) * 1.2, 0, 1)


class _Warp(_Mover):
    """Water, leaves, cloth, cloud, smoke and flame: the paint inside the region, displaced."""

    def __init__(self, rgba, region, duration):
        super().__init__(rgba, region, duration)
        if self.kind == "flame":
            self.layer = 3
        self.window = _window(self.bbox, 1, self.size)
        self.reach = _inside(region["polygon"], self.window)
        pixels = self.cut(rgba)
        self.rows, self.cols = np.nonzero(self.reach)
        self.X = (self.cols + self.window[0] + 0.5).astype(np.float32)
        self.Y = (self.rows + self.window[1] + 0.5).astype(np.float32)
        rgb = pixels[..., :3].astype(np.float32)
        self.lum = rgb[self.rows, self.cols] @ matte.LUMA
        if self.kind == "cloth":            # what stands out from the region's surroundings is cloth
            behind = effects.inpaint(rgb, self.reach, rounds=60)
            apart = np.abs(rgb - behind).max(axis=2)[self.rows, self.cols]
            self.paint = np.clip((apart - 12.0) / 30.0, 0.0, 1.0).astype(np.float32)
        self.field, peak = BENDS[self.kind](self)
        if self.phase and not self.flow:               # a stream or a running river is never "in step"
            n = _cycles(duration, self.speed, PERIOD[self.kind])
            if n:
                self.field = _later(self.field, self.phase / n)
        small = max(min(self.width, self.height), 1.0)
        rim = {"cloud": min(0.25 * small, 40 * self.unit), "flame": min(0.15 * small, 6 * self.unit)}
        rim = rim.get(self.kind, min(0.2 * small, 18 * self.unit))
        weight = _feather(self.reach, max(2.0, rim, min(2.0 * peak, 0.4 * small)))
        if self.kind == "flame":
            hot = _hot_paint(pixels, self.reach)
            if hot is None:
                self.note = "no bright coloured paint in it, so all of it flickers: is the flame inside?"
            else:
                weight = weight * hot.astype(np.float32)
        self.weight = weight[self.rows, self.cols]
        if self.kind == "flame" and self.anchor != "none":
            self.weight = self.weight * np.clip(_held(self) * 1.6, 0, 1)
        self.margin = int(math.ceil(peak)) + 4
        self.source = None

    def draw(self, frame, t):
        copies, light = self.field(t)
        w = self.weight
        moved = sum(blend * w * (np.abs(dx) + np.abs(dy)) for blend, dx, dy in copies)
        changed = moved > 1e-3
        if light is not None:
            light = 1.0 + (np.broadcast_to(light, w.shape) - 1.0) * w
            changed |= np.abs(light - 1.0) > 2e-3
        pick = np.flatnonzero(changed)
        if not pick.size or self.amount == 0:
            return
        source = self.source or _Patch(frame, self.window, self.margin)
        total = np.zeros((pick.size, 4), np.float32)
        for blend, dx, dy in copies:
            if blend > 1e-6:
                total += blend * source.fetch(self.X[pick] - (dx * w)[pick], self.Y[pick] - (dy * w)[pick])
        if light is not None:
            total[:, :3] = np.minimum(total[:, :3] * light[pick, None], total[:, 3:4])
        self.cut(frame)[self.rows[pick], self.cols[pick]] = _straight(total)


# ------------------------------------------------------------------ light

class _Glow(_Mover):
    """Lamps, windows and crystals: the bright paint swells with light of its own colour.

    With a "phase" the breath starts part way and so also falls below the painted
    light; the lamp is then dimmed in its own hue (a warm one turns amber, not grey)."""

    layer = 3

    def __init__(self, rgba, region, duration):
        super().__init__(rgba, region, duration)
        self.window = _window(self.bbox, 1, self.size)
        self.reach = _inside(region["polygon"], self.window)
        pixels = self.cut(rgba)
        rgb = pixels[..., :3].astype(np.float32)
        lum = rgb @ matte.LUMA
        small = max(min(self.width, self.height), 1.0)
        solid = self.reach & (pixels[..., 3] > 0)
        light, bright = np.zeros(lum.shape, np.float32), np.zeros(lum.shape, np.float32)
        tint = np.full(3, 255.0, np.float32)
        if solid.any():
            low, high = np.percentile(lum[solid], (60, 97))
            bright = np.clip((lum - low) / max(high - low, 12.0), 0, 1) * solid
            halo = ndimage.gaussian_filter(bright, min(max(0.12 * small, 1.5), 12 * self.unit))
            light = np.maximum(bright * 0.85, halo / max(float(halo.max()), 1e-6))
            edge = _feather(self.reach, min(max(0.2 * small, 2.0), 14 * self.unit)) * solid
            light, bright = light * edge, bright * edge
            tint = rgb[solid & (lum >= np.percentile(lum[solid], 90))].mean(axis=0)
            tint = tint * (255.0 / max(float(tint.max()), 1.0))
            tint = tint + (255.0 - tint) * 0.2
        if region.get("color"):
            colour = region["color"]
            tint = matte.parse_colour(colour if isinstance(colour, str) else colour[0])
        self.rows, self.cols = np.nonzero(light > 1.0 / 255.0)
        self.light = light[self.rows, self.cols][:, None] * (tint / 255.0)
        own = 0.75 * bright[self.rows, self.cols] + 0.25 * light[self.rows, self.cols]    # less of the halo
        warm = float(np.clip((tint[0] - tint[2]) / 60.0, -1.0, 1.0))       # a dim warm lamp turns amber
        dims = np.array([0.8 - 0.5 * warm, 0.85 + 0.15 * max(warm, 0.0), 0.8 + 0.5 * warm], np.float32)
        self.shade = own[:, None].astype(np.float32) * dims
        self.cycles = _cycles(duration, abs(self.speed), PERIOD["glow"])

    def draw(self, frame, t):
        breath = math.cos(TAU * self.phase) - math.cos(TAU * (self.cycles * t + self.phase))
        swell = 0.5 * self.amount * breath / 2.0
        if abs(swell) < 1e-4:
            return
        area = self.cut(frame)
        pixels = area[self.rows, self.cols].astype(np.float32)
        if swell > 0:
            pixels[:, :3] = 255.0 - (255.0 - pixels[:, :3]) * (1.0 - np.minimum(swell * self.light, 1.0))
        else:
            pixels[:, :3] *= 1.0 - np.minimum(-0.5 * swell * self.shade, 1.0)
        area[self.rows, self.cols] = _bytes(pixels)


# ------------------------------------------------------------------ things that are lifted out

def _alien(solid, band, inner, ring, span=12):
    """How surely a pixel of the band is the surroundings' paint: much nearer in colour to something
    just outside than to anything well inside the object. So a loose trace takes little of it along."""
    h, w = band.shape
    ys, xs = np.nonzero(band)
    own = solid[ys, xs]
    inside, outside = np.full(ys.size, 255.0, np.float32), np.full(ys.size, 255.0, np.float32)
    for dy in range(-span, span + 1):
        y = np.clip(ys + dy, 0, h - 1)
        for dx in range(-span, span + 1):
            x = np.clip(xs + dx, 0, w - 1)
            apart = np.abs(solid[y, x] - own).max(axis=1)
            np.minimum(inside, np.where(inner[y, x], apart, 255.0), out=inside)
            np.minimum(outside, np.where(ring[y, x], apart, 255.0), out=outside)
    alien = np.zeros((h, w), np.float32)
    sure = _ease((inside - outside - 6.0) / 30.0) * _ease((50.0 - outside) / 20.0)
    alien[ys, xs] = np.where(inside < 255.0, sure, 0.0)      # no object near to compare with: no say
    return alien


def _runs_on(solid, hole, band, span=8, like=12.0):
    """The pixels of the hole (among "band") that look like paint just outside it, so were never behind."""
    h, w = hole.shape
    ys, xs = np.nonzero(hole & band)
    own = solid[ys, xs]
    nearest = np.full(ys.size, 255.0, np.float32)
    for dy in range(-span, span + 1):
        y = np.clip(ys + dy, 0, h - 1)
        for dx in range(-span, span + 1):
            x = np.clip(xs + dx, 0, w - 1)
            np.minimum(nearest, np.where(hole[y, x], 255.0, np.abs(solid[y, x] - own).max(axis=1)), out=nearest)
    stays = np.zeros((h, w), bool)
    stays[ys, xs] = nearest < like
    return stays


class _Object(_Mover):
    """float, spin and swing: the object leaves its place, the place is filled, the object moves."""

    layer = 2

    def __init__(self, rgba, region, duration):
        super().__init__(rgba, region, duration)
        grow = max(1, int(round(1.5 * self.unit)))              # take its outline and soft edge along
        spill = grow + 2                        # and fill from a little further out: clean paint
        travel = self.amp(0.05, self.height, 2.0, 8.0) if self.kind == "float" else 0.0
        near = _window(self.bbox, spill + 1, self.size)
        inside = _inside(region["polygon"], near)
        rows, cols = np.nonzero(ndimage.binary_dilation(inside, iterations=spill))
        if not rows.size:
            raise ValueError(f'region "{self.name}": there is nothing inside its polygon')
        rows, cols = rows + near[1], cols + near[0]
        if self.kind == "float":
            self.travel = travel
            self.cycles = _cycles(duration, self.speed, PERIOD["float"])
            travel *= 1.0 + abs(math.sin(TAU * self.phase))      # from where it started, it may go further
            pad = int(math.ceil(travel)) + 3
            self.window = _window((cols.min(), rows.min(), cols.max() + 1, rows.max() + 1), pad, self.size)
        elif self.kind == "swing":
            self._hang(region, rows, cols, duration)
        else:
            self.pivot = px, py = [float(v) for v in region["pivot"]]
            radius = float(np.hypot(cols + 0.5 - px, rows + 0.5 - py).max()) + 2.0
            if radius > 1.5 * max(self.size):
                raise ValueError(f'region "{self.name}": the pivot is far away from the polygon')
            self.window = _window((px - radius, py - radius, px + radius, py + radius), 1, self.size)
            self.turns = self._turns(region.get("count") or 1)
        inside = _inside(region["polygon"], self.window)
        self.mask = ndimage.binary_dilation(inside, iterations=spill)
        pixels = self.cut(rgba).copy()
        self.opaque = bool((pixels[..., 3] == 255).all())
        fill = fill_behind(pixels, self.mask)
        self.original, self.fill = pixels[self.mask], fill[self.mask]
        if self.kind == "float":
            pad = int(math.ceil(travel)) + 3
            self.reach = ndimage.maximum_filter1d(self.mask, 2 * pad + 1, axis=0, mode="constant")
            self.reach = ndimage.maximum_filter1d(self.reach, 5, axis=1, mode="constant")
        elif self.kind == "swing":
            self.reach = self._swept()
        else:
            x0, y0, x1, y1 = self.window
            Y, X = np.mgrid[y0:y1, x0:x1] + 0.5
            self.reach = (np.hypot(X - px, Y - py) <= radius) | self.mask
        self.rows, self.cols = np.nonzero(self.reach)
        core = ndimage.binary_erosion(inside, iterations=grow)
        layer = self._separate(pixels, fill, core, ndimage.binary_dilation(inside, iterations=grow), self.mask)
        self.missed = None
        if self.kind == "swing":
            self._hinge(pixels)
            self._carry(pixels, fill, layer, inside, grow)
            self.fill = fill[self.mask]
        self.soft = [np.pad(layer[..., c], 4) for c in range(5)]
        self.coeffs = [ndimage.spline_filter(channel, order=3, mode="mirror") for channel in self.soft[:4]]
        self.deep = ndimage.minimum_filter(self.soft[4], 3)                  # where cubic cannot ring

    def _hang(self, region, rows, cols, duration):
        """A pendulum: how far it rocks, and a window that holds all of its sweep."""
        self.pivot = px, py = [float(v) for v in region["pivot"]]
        dx, dy = cols + 0.5 - px, rows + 0.5 - py
        radius = float(np.hypot(dx, dy).max()) + 2.0
        if radius > 1.5 * max(self.size):
            raise ValueError(f'region "{self.name}": the pivot is far away from the polygon')
        self.cycles = _cycles(duration, self.speed, PERIOD["swing"])
        self.swing = SWING * self.amount / TAU                             # the amplitude, in turns
        lean = math.sin(TAU * self.phase)                                  # from where it started, lopsided
        low, high = -self.swing * (1.0 + lean), self.swing * (1.0 - lean)
        flat = np.zeros((rows.max() - rows.min() + 1, cols.max() - cols.min() + 1), bool)
        flat[rows - rows.min(), cols - cols.min()] = True
        y, x = np.nonzero(flat & ~ndimage.binary_erosion(flat))           # its outline sweeps all that is new
        dx, dy = x + cols.min() + 0.5 - px, y + rows.min() + 0.5 - py
        angles = TAU * np.linspace(low, high, 2 + int((high - low) * TAU * radius))[:, None]
        c, s = np.cos(angles), np.sin(angles)
        self.sweep = (px + c * dx - s * dy, py + s * dx + c * dy)      # where its pixels go, angle by angle
        xs, ys = self.sweep
        self.window = _window((xs.min(), ys.min(), xs.max(), ys.max()), 3, self.size)

    def _hinge(self, pixels):
        """Near the pivot the swing moves next to nothing, and there the thing meets its support:
        the painting stays there, fading into the moved thing where the move passes a pixel."""
        x0, y0, x1, y1 = self.window
        Y, X = np.mgrid[y0:y1, x0:x1] + 0.5
        most = max(TAU * self.swing, 1e-3)                            # radians
        near, far = min(0.5 / most, 8 * self.unit), min(1.6 / most, 20 * self.unit)
        keep = 1.0 - _ease((np.hypot(X - self.pivot[0], Y - self.pivot[1]) - near) / max(far - near, 1.0))
        self.hinge = np.nonzero((keep > 0) & self.reach)
        self.kept = keep[self.hinge].astype(np.float32)[:, None], _premultiplied(pixels[self.hinge])

    def _carry(self, pixels, fill, layer, inside, grow):
        """Changes "fill" and "layer" in place. Away from the thing, paint in the hole that runs on
        from just outside it (a beam, a post beside the thing) stays as it is. What the cut-out still
        misses of the traced paint (thin cords) and right round the thing (its painted rim) rides
        along, so a small swing flows out of the painting instead of a rim flashing back at rest."""
        solid = _premultiplied(pixels)
        far = ndimage.distance_transform_edt(layer[..., 4] <= 0.5)         # from the thing itself
        stays = _runs_on(solid, self.mask, (layer[..., 4] < 0.15) & (far > grow))
        fill[stays], layer[stays] = pixels[stays], 0.0
        cover = layer[..., 4:]
        missed = solid - layer[..., :4] - _premultiplied(fill) * (1.0 - cover)
        missed *= np.maximum(1.0 - _ease((far - grow - 1.0) / 3.0), _feather(inside, 2.0))[..., None]
        self.missed = [ndimage.spline_filter(np.pad(missed[..., c].astype(np.float64), 4), order=3, mode="mirror")
                       for c in range(4)]

    def _swept(self):
        """Every pixel the rocking thing, or the hole it leaves, can touch."""
        x0, y0, x1, y1 = self.window
        reach = np.zeros((y1 - y0, x1 - x0), bool)
        xs, ys = (np.floor(v).astype(np.intp) for v in self.sweep)
        ok = (xs >= x0) & (xs < x1) & (ys >= y0) & (ys < y1)
        reach[ys[ok] - y0, xs[ok] - x0] = True
        del self.sweep
        return ndimage.binary_dilation(reach, iterations=2) | self.mask

    @staticmethod
    def _separate(pixels, fill, core, body, hole):
        """The object alone: premultiplied RGBA and coverage. Well inside the trace it is all object;
        along the rim only what differs from the paint around is, so no halo travels with it."""
        solid, behind = _premultiplied(pixels), _premultiplied(fill)
        differs = np.abs(solid - behind).max(axis=2)
        if not hole.all():                          # nor does the paint just outside the hole count
            _, (ny, nx) = ndimage.distance_transform_edt(hole, return_indices=True)
            differs = np.minimum(differs, np.abs(solid - solid[ny, nx]).max(axis=2))
        soft = _ease((differs - 10.0) / 40.0)
        cover = np.where(core, 1.0, soft)
        # however loose the trace, paint that runs in from outside looking like the surroundings stays
        deep = ndimage.binary_erosion(core, iterations=3)
        around = ndimage.binary_propagation(~hole, mask=~hole | ((differs < 30.0) & ~deep)) & hole
        rim = ndimage.binary_dilation(around, iterations=2) & ~around & ~deep
        cover = np.where(around, 0.5 * soft, cover)
        cover = np.where(rim, _ease((differs - 12.0) / 70.0), cover) * body
        ring = ~hole & ndimage.binary_dilation(hole, iterations=10)
        cover = cover * (1.0 - _alien(solid, (cover > 0) & ~deep, deep, ring))
        return np.dstack([solid * cover[..., None], cover]).astype(np.float64)

    def _turns(self, alike):
        """Turns in one loop: whole ones, or steps of 1/count when that many blades look alike."""
        if self.speed == 0 or self.amount == 0:
            return 0.0
        steps = max(1, math.floor(abs(self.speed) * self.duration / PERIOD["spin"] * alike + 0.5))
        return math.copysign(steps / alike, self.speed)

    def lift(self, frame):
        self.cut(frame)[self.mask] = self.fill

    def moved(self, turns_or_offset):
        """The object's layer (premultiplied RGBA, coverage) at the pixels of its reach."""
        x = self.cols + self.window[0] + 0.5
        y = self.rows + self.window[1] + 0.5
        if self.kind == "float":
            y = y - turns_or_offset
        else:
            c, s = math.cos(TAU * turns_or_offset), math.sin(TAU * turns_or_offset)
            px, py = self.pivot
            x, y = px + c * (x - px) + s * (y - py), py - s * (x - px) + c * (y - py)
        coords = every = np.stack([y - 0.5 - self.window[1] + 4, x - 0.5 - self.window[0] + 4])

        def read(channel, at, order=1):
            return ndimage.map_coordinates(channel, at, order=order, mode="constant", prefilter=False)

        cover = np.clip(read(self.soft[4], coords), 0.0, 1.0).astype(np.float32)
        pick = np.flatnonzero(cover > 1.0 / 512)                 # colours only where the object is
        coords = coords[:, pick]
        values = np.stack([read(channel, coords) for channel in self.soft[:4]], 1)
        deep = read(self.deep, coords) > 0.999
        for c in range(4):                                  # sharp inside, plain along the cut edge
            values[deep, c] = read(self.coeffs[c], coords[:, deep], 3)
        obj = np.zeros((cover.size, 4), np.float32)
        full = 255.0 * cover[pick]                  # an opaque painting stays opaque to the last level
        a = full if self.opaque else np.clip(values[:, 3], 0.0, full)
        obj[pick, :3], obj[pick, 3] = np.clip(values[:, :3], 0.0, a[:, None]), a
        if self.missed:
            obj += np.stack([read(channel, every, 3) for channel in self.missed], 1)
        return obj, cover

    def draw(self, frame, t):
        if self.kind == "float":
            at = -self.travel * _from_start(self.cycles * t, self.phase)
            resting = abs(at) < 1e-6
        else:                                               # turns: all round, or rocking
            at = self.turns * t if self.kind == "spin" else self.swing * _from_start(self.cycles * t, self.phase)
            resting = abs(at - round(at)) < 1e-9
        area = self.cut(frame)
        # at rest the painting's own pixels go back, unless something behind has moved meanwhile
        untouched = (area[self.mask] == self.fill).all(axis=1) if resting else None
        if not resting or not untouched.all():
            obj, cover = self.moved(at)
            pick = np.flatnonzero((cover > 1.0 / 512) | (np.abs(obj).max(axis=1) > 0.5))
            rows, cols = self.rows[pick], self.cols[pick]
            under = _premultiplied(area[rows, cols])
            area[rows, cols] = _straight(obj[pick] + under * (1.0 - cover[pick, None]))
            if self.kind == "swing" and not resting:
                keep, painted = self.kept
                area[self.hinge] = _straight(painted * keep + _premultiplied(area[self.hinge]) * (1.0 - keep))
        if resting:
            here = area[self.mask]
            here[untouched] = self.original[untouched]
            area[self.mask] = here


# ------------------------------------------------------------------ particles

def _particle(style, r, angle, flip, offset, colour):
    """One particle, its centre `offset` pixels from the middle of the middle pixel: (alpha, rgb)."""
    half = int(math.ceil(r * (3.0 if style == "fireflies" else 2.0))) + 1
    s = 4
    line = (np.arange((2 * half + 1) * s) + 0.5) / s - half - 0.5
    X, Y = np.meshgrid(line - offset[0], line - offset[1])
    c, sn = math.cos(angle), math.sin(angle)
    u, v = c * X + sn * Y, c * Y - sn * X
    d = np.hypot(X, Y)
    rgb = np.broadcast_to(colour, X.shape + (3,))
    if style == "petals":
        wide = 0.66 * r * max(0.3, abs(math.cos(flip)))
        along = np.clip(u / r, -1, 1)
        alpha = ((np.abs(u) <= r) & (np.abs(v) <= wide * np.sqrt(1 - along * along) * (1 + 0.3 * along))) * 0.95
        rgb = colour + (255.0 - colour) * (0.45 * np.clip(-along, 0, 1))[..., None]
    elif style == "leaves":
        length, wide = 1.35 * r, 0.64 * r * max(0.35, abs(math.cos(flip)))
        along = np.clip(u / length, -1, 1)
        alpha = ((np.abs(u) <= length) & (np.abs(v) <= wide * (1 - along * along))) * 0.97
        vein = (np.abs(v) < 0.35) & (np.abs(u) < 0.85 * length)
        rgb = colour * np.where(vein, 0.72, np.where(v > 0, 0.88, 1.06))[..., None]
    elif style == "snow":
        alpha = np.clip(1.35 - d / (0.8 * r), 0, 1) * 0.92
    elif style == "fireflies":
        core = np.clip(1.6 - d / (0.5 * r), 0, 1)
        alpha = np.maximum(core, 0.6 * np.exp(-(d / (1.35 * r)) ** 2))
        rgb = colour + (255.0 - colour) * (0.7 * core)[..., None]
    else:                                              # a four-pointed glint
        star = (np.abs(u) / (1.8 * r)) ** 0.55 + (np.abs(v) / (1.8 * r)) ** 0.55 <= 1.0
        rays = star * np.clip(1.35 - d / (1.6 * r), 0, 1)
        alpha = np.maximum(np.maximum(rays, np.clip(1.7 - d / (0.3 * r), 0, 1)),
                           0.45 * np.exp(-(d / (0.9 * r)) ** 2))
    n = 2 * half + 1
    sum_a = alpha.reshape(n, s, n, s).sum(axis=(1, 3))
    sum_c = (rgb * alpha[..., None]).reshape(n, s, n, s, 3).sum(axis=(1, 3))
    return (sum_a / (s * s)).astype(np.float32), (sum_c / np.maximum(sum_a, 1e-6)[..., None]).astype(np.float32)


class _Particles(_Mover):
    """Small things drifting inside the region. They never leave it, and they loop."""

    layer = 4
    FALL = {"petals": 36.0, "leaves": 46.0, "snow": 28.0}          # pixels a second, per unit
    SIZE = {"petals": 4.6, "leaves": 4.8, "snow": 2.6, "fireflies": 2.8, "sparkles": 4.2}
    ROOM = {"petals": 5500.0, "leaves": 8000.0, "snow": 2200.0, "fireflies": 9000.0, "sparkles": 7000.0}

    def __init__(self, rgba, region, duration):
        super().__init__(rgba, region, duration)
        self.style = style = region["style"]
        self.window = _window(self.bbox, 1, self.size)
        self.reach = _inside(region["polygon"], self.window)
        small = max(min(self.width, self.height), 1.0)
        self.weight = _feather(self.reach, min(max(0.1 * small, 2.0), 16 * self.unit))
        area = self.width * self.height / self.unit ** 2
        count = region.get("count") or int(min(max(area / self.ROOM[style], 5), 80))
        colour = region.get("color")
        tints = TINTS[style] if colour is None else [colour] if isinstance(colour, str) else colour
        radius = max(1.3, self.SIZE[style] * self.unit * self.amount)
        rng = np.random.default_rng(zlib.crc32(self.name.encode("utf-8")))
        self.path = 1                                  # loops one particle takes to cross the box
        if style in self.FALL and self.speed:
            seconds = self.height / (self.FALL[style] * self.unit * abs(self.speed))
            self.path = max(1, int(round(seconds / duration)))
        lanes = max(1, int(round(count / self.path))) if style in self.FALL else count
        self.lanes = []
        for i in range(lanes):                         # spread the lanes evenly, then shake them
            self.lanes.append({
                "x": (i + rng.uniform(0.1, 0.9)) / lanes, "y": rng.uniform(0.08, 0.92),
                "phase": rng.uniform(0, 1), "r": radius * rng.uniform(0.72, 1.18),
                "colour": matte.parse_colour(tints[i % len(tints)]),
                "a": rng.uniform(0, TAU), "b": rng.uniform(0, TAU), "sway": rng.uniform(5, 13) * self.unit,
                "waves": rng.uniform(1.0, 2.5), "turns": rng.choice([-2, -1, 1, 2]),
                "late": rng.uniform(0.3, 1.0)})
        if style in self.FALL:
            order = rng.permutation(lanes)             # phases spread out too, so none bunch up
            for lane, k in zip(self.lanes, order):
                lane["phase"] = (k + rng.uniform(0, 0.8)) / lanes

    def _now(self, lane, t):
        """(x, y, alpha, radius, angle, flip) of every particle of one lane at time t."""
        x0, y0, x1, y1 = self.bbox
        style, r = self.style, lane["r"]
        if style in self.FALL:
            if not self.speed:
                t = 0.0
            out = []
            for k in range(self.path):                 # evenly spaced, so a loop later each has moved up one
                p = ((k + lane["phase"] + math.copysign(t, self.speed)) / self.path) % 1.0
                swing = math.sin(TAU * lane["waves"] * p + lane["a"])
                x = x0 + lane["x"] * self.width + lane["sway"] * swing + 0.12 * self.height * (p - 0.5)
                y = y0 - r + p * (self.height + 2 * r)
                fade = min(1.0, p / 0.08, (1.0 - p) / 0.12)
                angle = lane["b"] + TAU * lane["turns"] * 0.5 * p + 0.5 * swing
                out.append((x, y, fade, r, angle, lane["a"] + TAU * 2 * p))
            return out
        n = _cycles(self.duration, self.speed, PERIOD[style])
        x, y = x0 + lane["x"] * self.width, y0 + lane["y"] * self.height
        if style == "fireflies":
            q = TAU * n * t
            x += lane["sway"] * (math.sin(q + lane["a"]) + 0.4 * math.sin(2 * q + lane["b"]))
            y += 0.7 * lane["sway"] * (math.cos(q + lane["b"]) + 0.4 * math.sin(2 * q + lane["a"]))
            glow = 0.3 + 0.7 * (0.5 + 0.5 * math.sin(2 * q + lane["phase"] * TAU)) ** 2
            return [(x, y, glow, r, 0.0, 0.0)]
        f = (n * t + lane["late"]) % 1.0               # dark at t = 0: every "late" is 0.3 or more
        lit = math.sin(math.pi * f / 0.3) ** 2 if f < 0.3 else 0.0
        return [(x, y, lit, r * (0.5 + 0.5 * lit), 0.3 * math.sin(math.pi * f / 0.3), 0.0)]

    def draw(self, frame, t):
        if not self.amount:
            return
        light = self.style in ("fireflies", "sparkles")
        x0, y0, x1, y1 = self.window
        area = self.cut(frame)
        for lane in self.lanes:
            for x, y, alpha, r, angle, flip in self._now(lane, t):
                if alpha <= 0.004:
                    continue
                ix, iy = int(math.floor(x)), int(math.floor(y))
                half = int(math.ceil(3 * r)) + 2
                if ix + half < x0 or ix - half >= x1 or iy + half < y0 or iy - half >= y1:
                    continue
                cover, rgb = _particle(self.style, r, angle, flip, (x - ix - 0.5, y - iy - 0.5), lane["colour"])
                half = cover.shape[0] // 2
                left, top = ix - half - x0, iy - half - y0
                ax0, ay0 = max(0, left), max(0, top)
                ax1, ay1 = min(x1 - x0, left + cover.shape[1]), min(y1 - y0, top + cover.shape[0])
                if ax1 <= ax0 or ay1 <= ay0:
                    continue
                a = cover[ay0 - top:ay1 - top, ax0 - left:ax1 - left] * alpha * self.weight[ay0:ay1, ax0:ax1]
                hit = a > 1.0 / 512
                if not hit.any():
                    continue
                part = area[ay0:ay1, ax0:ax1]
                a, rgb = a[hit][:, None], rgb[ay0 - top:ay1 - top, ax0 - left:ax1 - left][hit]
                under = part[hit].astype(np.float32)
                there = under[:, 3:4] / 255.0
                over = a + there * (1 - a)
                if light:                              # light adds to the paint under it
                    lit = 255.0 - (255.0 - under[:, :3]) * (1 - a * rgb / 255.0)
                    colour = (lit * there + rgb * a * (1 - there)) / np.maximum(over, 1e-6)
                else:
                    colour = (rgb * a + under[:, :3] * there * (1 - a)) / np.maximum(over, 1e-6)
                part[hit] = _bytes(np.concatenate([colour, over * 255.0], axis=1))


# ------------------------------------------------------------------ the camera

class _Camera:
    """The finished frame seen as if the viewer had moved a little: near paint slides against far.

    Every pixel slides by (its depth - "still") times one small ellipse, from one depth map.
    Near paint is spread a little and the map softened, so a near thing keeps its shape, the
    far paint round it gives way, and nothing tears or opens. Toward an edge the motion across
    it dies away and the outermost pixels are held, so no edge ever shows; at t = 0 nothing
    moves at all. Cubic sampling keeps it sharp.
    """

    def __init__(self, rgba, camera, duration):
        H, W = rgba.shape[:2]
        self.amount = float(camera["amount"])
        self.cycles = _cycles(duration, camera["speed"], PERIOD["camera"])
        step = 8.0 * _unit((W, H)) * self.amount       # pixels one step of depth slides, each way
        depth = np.full((H, W), camera["depth"], np.float32)
        for area in camera["areas"]:
            depth[effects.polygon_mask((H, W), area["polygon"]) > 0.5] = area["depth"]
        if np.ptp(depth) > 0:
            soft = max(2.0, 1.2 * step * float(np.ptp(depth)))  # the slide changes slowly, pixel to pixel
            depth = ndimage.maximum_filter(depth, 2 * int(round(1.5 * soft)) + 1)
            depth = ndimage.gaussian_filter(depth, soft)
        slide = (depth - camera["still"]) * step
        margin = max(1.0, min(6.0 * float(np.abs(slide).max()), 0.25 * min(W, H)))
        x, y = np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32)
        left, top = np.minimum(x, W - 1 - x)[None, :], np.minimum(y, H - 1 - y)[:, None]   # to the edges
        along = slide * (_ease(left / margin) * _ease(top / 2.0)).astype(np.float32)
        down = slide * (_ease(top / margin) * _ease(left / 2.0)).astype(np.float32)
        if min(H, W) > 1:                                    # whatever was asked, the picture never folds
            steepest = max(float(np.abs(np.diff(along, axis=1)).max()), float(np.abs(np.diff(down, axis=0)).max()))
            if steepest > 0.6:
                along *= 0.6 / steepest
                down *= 0.6 / steepest
        self.moving = np.nonzero((np.abs(along) > 0.02) | (np.abs(down) > 0.02))
        self.slide = along[self.moving], down[self.moving]
        self.most = max(float(np.abs(v).max()) for v in self.slide) if self.moving[0].size else 0.0

    def view(self, frame, t):
        q = TAU * self.cycles * t
        sx, sy = math.sin(q), 0.3 * (1.0 - math.cos(q))      # a small ellipse through the painting
        if self.most * max(abs(sx), sy) < 0.02:
            return frame
        rows, cols = self.moving
        along, down = self.slide
        source = _Patch(frame, (0, 0, frame.shape[1], frame.shape[0]), 4)
        out = frame.copy()
        out[rows, cols] = _straight(source.fetch(cols + 0.5 - along * sx, rows + 0.5 - down * sy))
        return out


def _camera_for(rgba, spec, duration):
    camera = validate(spec).get("camera")
    return _Camera(rgba, camera, duration) if camera else None


# ------------------------------------------------------------------ the animation

def _make(rgba, region, duration):
    kind = region["kind"]
    if kind in CAST:
        from . import cast
        return cast.make(rgba, region, duration)
    maker = {"float": _Object, "spin": _Object, "swing": _Object, "glow": _Glow, "particles": _Particles}
    maker = maker.get(kind, _Warp)
    return maker(rgba, region, duration)


def _stage(rgba, spec, seconds, fps):
    """(movers in drawing order, number of frames). Checks the picture against the spec."""
    if not (isinstance(rgba, np.ndarray) and rgba.ndim == 3 and rgba.shape[2] == 4 and rgba.dtype == np.uint8):
        raise ValueError("the picture is an HxWx4 uint8 RGBA array")
    if not (seconds > 0 and fps > 0):
        raise ValueError("seconds and fps are numbers above zero")
    spec = validate(spec)
    size = [rgba.shape[1], rgba.shape[0]]
    if spec["size"] != size:
        raise ValueError(f"the spec was made for a {spec['size'][0]}x{spec['size'][1]} picture, this one is "
                         f"{size[0]}x{size[1]}: correct \"size\" and the coordinates")
    count = max(2, int(round(seconds * fps)))
    movers = sorted((_make(rgba, r, count / fps) for r in spec["regions"]), key=lambda m: m.layer)
    if any(m.kind in CAST for m in movers):            # one stage for all of them: they hide each other
        from . import cast
        cast.join(rgba, movers)
    touched = [m.window for m in movers if isinstance(m, _Object) or m.kind in CAST]
    for m in movers:
        if isinstance(m, _Warp):                       # read the painting, or what earlier movers made of it
            if not any(_overlap(m.window, other, m.margin) for other in touched):
                m.source = _Patch(rgba, m.window, m.margin)
            touched.append(m.window)
    return movers, count


def _render(rgba, movers, t):
    frame = rgba.copy()
    for m in movers:
        m.lift(frame)
    for m in movers:
        m.draw(frame, t)
    return frame


def frames(rgba, spec, seconds=4.0, fps=12):
    """Full HxWx4 uint8 frames of one seamless loop, seen through the "camera" if the spec has one."""
    movers, count = _stage(rgba, spec, seconds, fps)
    camera = _camera_for(rgba, spec, count / fps)
    drawn = []
    for i in range(count):
        frame = _render(rgba, movers, i / count)
        drawn.append(camera.view(frame, i / count) if camera else frame)
    return drawn


def patches(rgba, spec, seconds=4.0, fps=12):
    """Only what changes: for every region its box and that box's pixels in every frame.

    Replacing (not blending) each box of the painting with frame i of its patch
    gives frame i of the animation. A "camera" moves everything, so it has no patches.
    """
    if validate(spec).get("camera"):
        raise ValueError('a walkable page has a parallax of its own and cannot take a "camera", which moves '
                         "the whole picture: take \"camera\" out of this layer's living file")
    movers, count = _stage(rgba, spec, seconds, fps)
    out = [{"name": m.name, "box": m.box, "fps": float(fps), "frames": []} for m in movers]
    for i in range(count):
        frame = _render(rgba, movers, i / count)
        for patch in out:
            x, y, w, h = patch["box"]
            patch["frames"].append(frame[y:y + h, x:x + w].copy())
    return out


def reach(rgba, spec, seconds=4.0, fps=12):
    """[(name, kind, HxW bool mask)]: the only pixels each region can ever change (camera aside)."""
    out = []
    for m in _stage(rgba, spec, seconds, fps)[0]:
        mask = np.zeros(rgba.shape[:2], bool)
        m.cut(mask)[...] = m.reach
        out.append((m.name, m.kind, mask))
    return out


# ------------------------------------------------------------------ looking

COLOURS = {"water": (30, 110, 240), "foliage": (20, 150, 60), "flame": (240, 90, 20), "glow": (240, 190, 0),
           "smoke": (110, 110, 130), "cloud": (90, 170, 230), "cloth": (210, 40, 90), "float": (150, 60, 220),
           "spin": (0, 150, 150), "swing": (170, 90, 30), "particles": (230, 80, 190),
           "character": (214, 40, 40), "walker": (96, 82, 20)}


def _dashed(draw, points, fill, dash=8.0):
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / (2 * dash)))
        for k in range(n):
            a, b = k / n, (k + 0.55) / n
            draw.line([(ax + (bx - ax) * a, ay + (by - ay) * a), (ax + (bx - ax) * b, ay + (by - ay) * b)],
                      fill=fill, width=2)


def overlay(rgba, spec=None, path=None, crop=None, min_side=1200):
    """The picture under a grid numbered in picture pixels, with the regions drawn on it.

    A region's polygon is filled; where it may change pixels beyond that (float,
    spin, swing) a thin line shows how far. A camera's areas are dashed, each with
    its depth. crop=(x0, y0, x1, y1) zooms in.
    """
    h, w = rgba.shape[:2]
    x0, y0, x1, y1 = crop if crop else (0, 0, w, h)
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(w, int(x1)), min(h, int(y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        raise ValueError("--crop is x0,y0,x1,y1 inside the picture")
    k = max(1.0, min_side / max(x1 - x0, y1 - y0))
    base = Image.new("RGBA", (x1 - x0, y1 - y0), (222, 226, 232, 255))
    base.alpha_composite(Image.fromarray(rgba[y0:y1, x0:x1], "RGBA"))
    base = base.resize((int((x1 - x0) * k), int((y1 - y0) * k)), Image.LANCZOS if k < 3 else Image.BICUBIC)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def at(x, y):
        return ((x - x0) * k, (y - y0) * k)

    step = next((s for s in (5, 10, 20, 25, 50, 100, 200, 500) if s * k >= 55), 1000)
    across, down = range(x0 - x0 % step, x1 + 1, step), range(y0 - y0 % step, y1 + 1, step)
    for x in across:
        d.line([at(x, y0), at(x, y1)], fill=(0, 0, 0, 60))
    for y in down:
        d.line([at(x0, y), at(x1, y)], fill=(0, 0, 0, 60))
    movers = _stage(rgba, spec, 4.0, 12)[0] if spec else []
    for m in movers:
        colour = COLOURS[m.kind]
        if m.kind in CAST:
            m.sketch(d, at, colour)
            continue
        points = [at(x, y) for x, y in m.region["polygon"]]
        d.polygon(points, fill=colour + (36,))
        d.line(points + points[:1], fill=colour + (255,), width=2)
        if isinstance(m, _Object):
            rim = m.reach & ~ndimage.binary_erosion(m.reach, border_value=1)
            for y, x in zip(*np.nonzero(rim)):
                px, py = at(x + m.window[0] + 0.5, y + m.window[1] + 0.5)
                d.ellipse((px - 1, py - 1, px + 1, py + 1), fill=colour + (200,))
        if m.kind in ("spin", "swing"):
            px, py = at(*m.pivot)
            dot = (px - 6, py - 6, px + 6, py + 6)
            d.ellipse(dot, fill=colour + (255,), outline=(255, 255, 255, 255), width=2)
    placed = []
    for m in movers:                                 # names and numbers last, so no fill hides them
        if m.bbox[2] <= x0 or m.bbox[0] >= x1 or m.bbox[3] <= y0 or m.bbox[1] >= y1:
            continue
        vx, vy = m.region["polygon"][0]
        px, py = at(min(max(vx, x0), x1), min(max(vy, y0), y1))
        px, py = min(max(30, px + 3), max(30, base.width - 130)), max(16, py + 3)      # clear of the numbers
        while any(abs(py - qy) < 13 and abs(px - qx) < 130 for qx, qy in placed):
            py += 13
        placed.append((px, py))
        label = f"{m.name}: {m.region.get('style') or m.kind}"
        held = f" ({m.anchor} held)" if m.anchor != "none" else ""
        d.text((px, py), label + held, fill=(255, 255, 255, 255), stroke_width=2,
               stroke_fill=COLOURS[m.kind] + (255,))
    camera = validate(spec).get("camera") if spec else None
    if camera:
        for area in camera["areas"]:
            points = [at(x, y) for x, y in area["polygon"]]
            _dashed(d, points, (20, 20, 20, 255))
            d.text((min(max(30, points[0][0] + 3), base.width - 80), min(max(16, points[0][1] - 14), base.height - 30)),
                   f"depth {area['depth']:g}", fill=(20, 20, 20, 255), stroke_width=2, stroke_fill=(255, 255, 255, 255))
        d.text((30, base.height - 16), f"camera: depth {camera['depth']:g} outside the dashed areas, "
               f"{camera['still']:g} stays still", fill=(20, 20, 20, 255), stroke_width=2,
               stroke_fill=(255, 255, 255, 255))
    ink, halo = (0, 0, 0, 255), (255, 255, 255, 220)
    for x in across:
        d.text((at(x, y0)[0] + 2, 2), str(x), fill=ink, stroke_width=2, stroke_fill=halo)
    for y in down:
        d.text((2, at(x0, y)[1] + 2), str(y), fill=ink, stroke_width=2, stroke_fill=halo)
    base.alpha_composite(layer)
    if path:
        base.convert("RGB").save(path)
    return base


# ------------------------------------------------------------------ a starter and the faults

STARTER = """\
// What moves in {picture}, and how. Lines that start with // are ignored: take the // off
// an example, give it your own coordinates, and add as many regions as you like.
//   see coordinates and regions:   chibi.py living overlay {picture}
//   render the loop:               chibi.py living animate {picture} --format webp,mp4
//
// Every region: "name", "kind", and "polygon": [[x, y], ...] or "box": [x, y, width, height].
//   Draw bending things (water, foliage, cloth, cloud, smoke) a little LOOSE: their rim stays still.
//   Draw float, spin and swing objects TIGHT: what is inside them is lifted off the picture.
//   "flame" is for open fire; a lamp or lantern keeps its shape with "glow" (or "swing" if it hangs).
// Optional: "amount" (1 normal, 0.5 gentler), "speed" (1 normal, -1 the other way),
//   "anchor" (the side that is held: bottom, top, left, right, none), "color": "#rrggbb",
//   "phase" (0 to 1: start part way through the cycle, so neighbours do not move in step).
// "character" is someone painted in the picture, who then breathes and blinks: trace it closely.
//   "rig" names its parts (name, polygon, pivot) and eyes in picture pixels, "moves" turns parts,
//   "clip" is idle (the default) or another clip of `animate`, such as wave or cheer.
// "walker" is a separate painting of a character (a file beside this one) that walks "path", [x and y
//   of its feet, height] points, there and back once a loop; "front" polygons are drawn over it.
{{
 "size": [{w}, {h}],
 // As if you moved a little: near things slide against far ones. The depth outside the areas,
 // the depth that stays still, and areas listed far to near (0 far, 1 middle, up to 3 near).
 // "camera": {{"depth": 0.4, "still": 1, "areas": [{{"box": [{a}, {d}, {s}, {s}], "depth": 1.4}}]}},
 "regions": [
  // {{"name": "pond", "kind": "water", "polygon": [[{a}, {e}], [{c}, {e}], [{c}, {f}], [{a}, {f}]]}},
  // {{"name": "falls", "kind": "water", "box": [{b}, {d}, {s}, {t}], "flow": "down"}},
  // {{"name": "tree", "kind": "foliage", "box": [{a}, {d}, {s}, {s}], "anchor": "bottom"}},
  // {{"name": "campfire", "kind": "flame", "box": [{b}, {d}, {t}, {t}]}},
  // {{"name": "window", "kind": "glow", "box": [{b}, {d}, {t}, {t}]}},
  // {{"name": "chimney", "kind": "smoke", "box": [{b}, {g}, {t}, {s}]}},
  // {{"name": "clouds", "kind": "cloud", "box": [{a}, {g}, {s}, {t}], "speed": 1}},
  // {{"name": "awning", "kind": "cloth", "box": [{a}, {d}, {s}, {t}], "anchor": "top"}},
  // {{"name": "balloon", "kind": "float", "polygon": [[{a}, {d}], [{b}, {d}], [{b}, {e}], [{a}, {e}]]}},
  // {{"name": "mill", "kind": "spin", "polygon": [[{a}, {d}], [{b}, {d}], [{b}, {e}]], "pivot": [{a}, {e}]}},
  // {{"name": "lantern", "kind": "swing", "box": [{b}, {d}, {t}, {s}], "pivot": [{hx}, {d}], "phase": 0.3}},
  // {{"name": "petals", "kind": "particles", "style": "petals", "box": [{a}, {g}, {c}, {e}], "count": 20}},
  // {{"name": "friend", "kind": "character", "polygon": [[{q}, {d}], [{c}, {d}], [{c}, {e}], [{q}, {e}]], "clip": "idle", "rig": {{"parts": [{{"name": "head", "pivot": [{q}, {e}], "polygon": [[{q}, {d}], [{c}, {d}], [{c}, {e}]]}}]}}, "moves": [{{"part": "head", "swing": 5}}]}},
  // {{"name": "visitor", "kind": "walker", "picture": "walker.png", "path": [[{a}, {f}, {s}], [{b}, {f}, {s}]], "front": [[[{a}, {f}], [{a}, {e}], [{b}, {f}]]]}},
 ]
}}
"""


def starter(size, picture="scene.png"):
    """The text of a new spec: nothing moving yet, one commented example of every kind."""
    w, h = size
    s, t = max(2, min(w, h) // 4), max(2, min(w, h) // 8)
    return STARTER.format(picture=picture, w=w, h=h, a=w // 8, b=w // 3, c=w * 7 // 8, d=h // 3, e=h * 2 // 3,
                          f=h * 7 // 8, g=h // 10, s=s, t=t, hx=w // 3 + t // 2, q=w * 5 // 8)


def check(rgba, spec, seconds=4.0, fps=12):
    """Measure one loop for faults. Returns a report; "motion" is how far each pixel ever changed, and
    "drifting" where that is only petals, leaves, snow or fireflies passing. The regions are judged
    without the "camera", which moves the whole picture."""
    movers, count = _stage(rgba, spec, seconds, fps)
    camera = _camera_for(rgba, spec, count / fps)
    base = rgba.astype(np.int16)
    motion = np.zeros(rgba.shape[:2], np.int16)
    steps = []
    first = previous = None
    for i in range(count):
        frame = _render(rgba, movers, i / count)
        np.maximum(motion, np.abs(frame.astype(np.int16) - base).max(axis=2), out=motion)
        if first is None:
            first = frame
        else:
            steps.append(float(np.abs(frame.astype(np.int16) - previous).mean()))
        previous = frame
    seam = float(np.abs(previous.astype(np.int16) - first).mean())
    wrap = int(np.abs(_render(rgba, movers, 1.0).astype(np.int16) - first).max())
    allowed = np.zeros(motion.shape, bool)
    falling = np.zeros(motion.shape, bool)
    others = np.zeros(motion.shape, bool)
    problems, regions = [], {}
    if not movers and not camera:
        problems.append("there are no regions: nothing moves")
    for m in movers:
        m.cut(allowed)[...] |= m.reach
        if m.adds or (m.kind == "particles" and m.style != "sparkles"):
            m.cut(falling)[...] |= m.reach
        else:
            m.cut(others)[...] |= m.reach
        moving = int(((m.cut(motion) > 6) & m.reach).sum())
        regions[m.name] = {"kind": m.kind, "box": m.box, "pixels_that_move": moving}
        if moving < max(8, 0.002 * m.reach.sum()):
            problems.append(f"{m.name}: does not visibly move (flat colour there, or \"amount\" too small)")
        if m.note:
            problems.append(f"{m.name}: {m.note}")
        if m.amount > 2 and m.kind not in ("glow", "particles"):
            problems.append(f"{m.name}: amount {m.amount:g} will look rubbery; stay near 1")
        if isinstance(m, _Object):
            share = m.mask.sum() / motion.size
            shows = m.fill[:, 3].sum() / 255.0 / motion.size     # clear fill cannot be seen: nothing is behind
            if shows > 0.06:
                problems.append(f"{m.name}: lifts {share:.0%} of the picture; so much fill behind it will show")
            if m.kind == "spin" and (m.turns % 1.0):
                alike = m.region.get("count") or 1
                (there, cover), (here, _) = m.moved(1.0 / alike), m.moved(0.0)
                off = float(np.abs(there - here)[cover > 0.5].mean()) if (cover > 0.5).any() else 0.0
                if off > 18:
                    problems.append(f"{m.name}: turned 1/{alike} of a circle it does not look the same "
                                    f"(by {off:.0f} of 255): the loop will jump. Drop \"count\" or fix \"pivot\"")
    outside = int(motion[~allowed].max()) if (~allowed).any() else 0
    rest = np.abs(first.astype(np.int16) - base).max(axis=2)[~falling]
    report = {"frames": count, "fps": fps, "outside_max_difference": outside,
              "rest_max_difference": int(rest.max()) if rest.size else 0,
              "seam_step": round(seam, 4), "typical_step": round(float(np.median(steps)), 4),
              "wrap_difference": wrap, "regions": regions, "problems": problems}
    if outside:
        problems.append(f"pixels outside the regions change (up to {outside} of 255): a fault in the kit")
    if report["rest_max_difference"]:
        problems.append(f"the first frame differs from the painting (up to {report['rest_max_difference']})")
    if seam > 3 * max(float(np.percentile(steps, 90)), 0.01):
        problems.append("the loop jumps between its last and first frame")
    if camera:
        report["camera"] = {"slides_px": round(camera.most, 1), "cycles": camera.cycles}
        if camera.most < 0.5 or not camera.cycles:
            problems.append('camera: moves nothing; give its areas a "depth" unlike "still", or more "amount"')
        if camera.amount > 2:
            problems.append(f"camera: amount {camera.amount:g} will look rubbery; stay near 1")
    report["motion"], report["drifting"] = motion, falling & ~others
    return report


# ------------------------------------------------------------------ commands

def save_webp(path, drawn, fps):
    """Exact colours. A scene is large, so the encoder is asked for less effort than export's."""
    opaque = all((f[..., 3] == 255).all() for f in drawn)
    pictures = [Image.fromarray(f[..., :3] if opaque else f) for f in drawn]
    pictures[0].save(path, "WEBP", save_all=True, append_images=pictures[1:], loop=0, lossless=True, quality=50,
                     method=2, exact=True, duration=max(20, int(round(1000.0 / fps))))


def open_painting(path):
    path = Path(path)
    if path.is_dir():
        raise ValueError(f"give the painting file itself, not the folder {path}")
    if not path.is_file():
        raise FileNotFoundError(f"no picture at {path}")
    try:
        return np.array(Image.open(path).convert("RGBA"))
    except OSError as error:
        raise ValueError(f"cannot read {path} as a picture: {error}") from None


def spec_path_for(picture, given=None):
    """The spec that belongs to a picture: the one given, or one lying beside it (else None)."""
    if given:
        return Path(given)
    picture = Path(picture)
    for candidate in (picture.with_suffix(".living.json"), picture.parent / "living.json"):
        if candidate.is_file():
            return candidate
    return None


def _open(args):
    rgba = open_painting(args.picture)
    path = spec_path_for(args.picture, args.spec)
    if path is None:
        raise FileNotFoundError(f"no spec beside {args.picture}: make one with `living init`, then edit it")
    if not path.is_file():
        raise FileNotFoundError(f"no spec at {path}")
    spec = load(path)
    if not spec["regions"] and not spec.get("camera"):
        raise ValueError(f"{path} has no regions yet: take the // off an example, or add your own")
    return rgba, spec


def run_overlay(args):
    rgba = open_painting(args.picture)
    path = spec_path_for(args.picture, args.spec)
    spec = load(path) if path else None
    crop = None
    if args.crop:
        crop = [float(v) for v in args.crop.split(",") if v.strip()]
        if len(crop) != 4:
            raise ValueError("--crop is x0,y0,x1,y1")
    out = Path(args.out or Path(args.picture).with_suffix("").name + "_living.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    overlay(rgba, spec, out, crop=crop)
    if path is None:
        print("no spec yet: `living init` writes a starter to edit")
    print(f"wrote {out}")
    return 0


def run_init(args):
    rgba = open_painting(args.picture)
    out = Path(args.spec) if args.spec else Path(args.picture).with_suffix(".living.json")
    if out.exists() and not args.force:
        raise ValueError(f"{out} exists already; add --force to replace it")
    out.write_text(starter((rgba.shape[1], rgba.shape[0]), Path(args.picture).name), encoding="utf-8")
    print(f"wrote {out} ({rgba.shape[1]}x{rgba.shape[0]}). It moves nothing yet: run `living overlay` to read "
          f"coordinates, fill in regions, then `living animate`.")
    return 0


def run_animate(args):
    formats = [f.strip() for f in args.format.split(",") if f.strip()]
    unknown = [f for f in formats if f not in export.WRITERS and f != "frames"]
    if unknown or not formats:
        raise ValueError(f"unknown format {', '.join(unknown)}; there are: {', '.join(export.WRITERS)}, frames")
    rgba, spec = _open(args)
    drawn = frames(rgba, spec, args.seconds, args.fps)
    h, w = rgba.shape[:2]
    animation = Animation("living", drawn, args.fps, True, (w / 2, float(h)), (0.0, 0.0))
    background = "#ffffff" if (rgba[..., 3] == 255).all() else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name in formats:
        if name == "frames":
            export.save_frames(out / "frames", animation)
            written.append(str(out / "frames"))
            continue
        writer, suffix = export.WRITERS[name]
        target = out / f"living{suffix}"
        if name == "sheet":
            writer(target, animation)
        elif name == "webp":
            save_webp(target, drawn, args.fps)
        else:
            writer(target, animation, background)
        written.append(f"{target} ({target.stat().st_size / 1e6:.1f} MB)")
    made = ", ".join(written)
    moving = f"{len(spec['regions'])} regions" + (" and a camera" if spec.get("camera") else "")
    print(f"{moving}, {len(drawn)} frames at {args.fps} fps, {w}x{h} -> {made}")
    print("LOOK at it: calm movement, no doubled edges, nothing smeared. Lower \"amount\" where it is rubbery.")
    return 0


def run_check(args):
    rgba, spec = _open(args)
    report = check(rgba, spec, args.seconds, args.fps)
    motion, drifting = report.pop("motion"), report.pop("drifting")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    heat = np.clip(motion.astype(np.float32) / 24.0, 0, 1)[..., None]
    shown = matte.composite(rgba, "#ffffff").astype(np.float32) * 0.45
    tint = np.where(drifting[..., None], np.float32([255, 205, 40]), np.float32([255, 30, 170]))
    shown = shown * (1 - heat) + tint * heat
    Image.fromarray(_bytes(shown), "RGB").save(out / "motion.png")
    overlay(rgba, spec, out / "regions.png")
    (out / "living_check.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    for line in report["problems"]:
        print("problem:", line)
    print(f"{len(report['problems'])} problem(s). {out}/motion.png shows in pink what moves (yellow: what only "
          f"drifts past), {out}/regions.png the regions. Numbers do not judge the look: watch the animation too.")
    return 1 if report["problems"] and args.strict else 0


def add_cli(subparsers):
    parser = subparsers.add_parser("living", help="make a still scene move: water, leaves, flames, clouds, mills")
    actions = parser.add_subparsers(dest="action", metavar="action")
    parser.set_defaults(run=lambda args: parser.print_help() or 0)

    def action(name, run, help):
        p = actions.add_parser(name, help=help)
        p.add_argument("picture", help="the scene painting")
        p.add_argument("--spec",
                       help="the regions file (default: <picture>.living.json or living.json beside it)")
        p.set_defaults(run=run)
        return p

    p = action("overlay", run_overlay, "draw a coordinate grid and the regions on the picture")
    p.add_argument("-o", "--out", help="picture to write (default: <name>_living.png)")
    p.add_argument("--crop", help="x0,y0,x1,y1 in picture pixels: zoom in")
    p = action("init", run_init, "write a starter spec with commented examples")
    p.add_argument("--force", action="store_true", help="replace an existing spec")
    for name, run, help, folder in (("animate", run_animate, "render the loop", "anim"),
                                    ("check", run_check, "measure the loop for faults", "check")):
        p = action(name, run, help)
        p.add_argument("-o", "--out", default=folder, help=f"folder to write (default: {folder})")
        p.add_argument("--seconds", type=float, default=4.0, help="length of the loop (default 4)")
        p.add_argument("--fps", type=int, default=12)
        if name == "animate":
            p.add_argument("--format", default="webp",
                           help="webp (exact colours), gif, mp4, apng, sheet, frames (comma separated)")
        else:
            p.add_argument("--strict", action="store_true", help="exit 1 when there are problems")
