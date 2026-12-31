"""wardrobe: one painted body, many outfits, every outfit moving with every clip.

A wardrobe.json lies beside the pictures; its paths are relative to it.

    {"base": "body.png", "rig": "body.rig.json",
     "items": {
       "hat":   {"file": "hat.png", "at": [512, 170], "scale": 0.45},
       "cape":  {"file": "cape.png", "at": [512, 640], "layer": "behind", "role": "sway"},
       "sword": {"file": "sword.png", "at": [700, 500], "rotate": -20, "grip": [668, 560, 28]}},
     "outfits": {"ranger": ["cape", "hat", "sword"]}}

base is the body painting (or a folder made by cutout); without "rig" the .rig.json beside
it is used, or a guess. An item is a painting on flat white, a transparent PNG or a folder
made by cutout; in a painting, white walled in by its dark lines is a hole (a lens, a ring),
not the white of an eye. Its keys:

    at       [x, y]: where the middle of its paint goes, in body-picture pixels
    scale    body pixels per item pixel; or "width": how wide it is on the body
    rotate   degrees, clockwise
    layer    "front" (default) or "behind" the body
    grip     [x, y, radius]: it is held there. The body inside the circle is drawn over it
             (fingers wrap the handle) and it swings on its own layer with that arm
    part     the rig part it rides on (default: the part it lies on; behind: head or body)
    fit      "cloth" bends with the body under it (shirts, trousers), "solid" moves as one
             piece with one part (two boots in one painting each with their own). Default:
             cloth when it lies on the body across several parts and not mostly on one arm or
             foot; pieces that lie on different parts (a pair of boots) are judged one by one
    role     "hat", "sway", "wing", "tail" or "item": it moves by itself as that kind of part
             does, around "pivot": [x, y] (default: where such a thing is attached)
    glows, fx   as in a rig, in body pixels: the lamp on a staff, a burning blade
    floats   true for a thing that is meant not to touch the body (a halo)

Items go on in the order of the outfit's list, each over the ones before; behind items lie
under the body, later ones nearer to it. An item's pixels are only moved, scaled and turned,
never repainted, and with nothing on the figure is the body painting exactly. What the body
painting itself holds stays in front of what is worn.

    chibi.py wardrobe place wardrobe.json [--outfit ranger]     on a numbered grid: tune "at", "scale"
    chibi.py wardrobe render wardrobe.json --outfit ranger --clips idle,walk
    chibi.py wardrobe matrix wardrobe.json [--clip idle]        every outfit side by side
    chibi.py wardrobe check wardrobe.json
"""

import copy
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from . import effects, export, matte, motion, rig as rigs, warp
from .cli import check_clip, clip_list, names as comma_list
from .files import load_picture, load_rig
from .puppet import CLAIM, Animation, Puppet, _shift

ITEM_KEYS = ("file", "at", "scale", "width", "rotate", "layer", "grip", "part", "fit", "role", "pivot",
             "glows", "fx", "floats")
WORN_ROLES = ("hat", "sway", "wing", "tail", "item")
MOTION = {"hat": "bobs like a hat", "sway": "sways", "wing": "flaps", "tail": "wags"}
PAINT = 128                        # alpha from which a pixel counts as paint, not haze
SEAM = 0.012                       # soft edge of what a solid item takes along, share of the height
NOWHERE = [[-30, -30], [-20, -30], [-20, -20]]      # a worn layer's part claims no mesh pixels


@dataclass
class Wardrobe:
    path: Path
    picture: dict                  # the body painting: figure, shadow, backdrop, report
    rig: dict
    items: dict                    # name -> its keys
    outfits: dict                  # name -> [item names]
    guessed: bool = False          # no rig file: the rig is a proposal
    cut: dict = field(default_factory=dict)         # item name -> its painting, off the backdrop
    warnings: list = field(default_factory=list)


# ------------------------------------------------------------------ reading

def _numbers(value, n):
    return isinstance(value, (list, tuple)) and len(value) == n and \
        all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value)


def _item_problems(name, spec, parts):
    if not isinstance(spec, dict):
        return [f'item "{name}": a JSON object like {{"file": "{name}.png", "at": [x, y]}}']
    out = [f'unknown key "{k}" (known: {", ".join(ITEM_KEYS)})' for k in spec if k not in ITEM_KEYS]
    if not isinstance(spec.get("file"), str):
        out.append('needs "file": its painting')
    if not _numbers(spec.get("at"), 2):
        out.append('needs "at": [x, y], where its middle goes in body-picture pixels')
    for key in ("scale", "width"):
        if key in spec and not (_numbers([spec[key]], 1) and spec[key] > 0):
            out.append(f'"{key}" is a number above 0')
    if "scale" in spec and "width" in spec:
        out.append('give "scale" or "width", not both')
    if not _numbers([spec.get("rotate", 0)], 1):
        out.append('"rotate" is a number of degrees')
    if spec.get("layer", "front") not in ("front", "behind"):
        out.append('"layer" is "front" or "behind"')
    if "grip" in spec and not (_numbers(spec["grip"], 3) and spec["grip"][2] > 0):
        out.append('"grip" is [x, y, radius] in body-picture pixels')
    if "part" in spec and spec["part"] not in parts:
        out.append(f'"part" {spec["part"]!r} is not in the rig, which has: {", ".join(parts)}')
    if spec.get("fit", "solid") not in ("cloth", "solid"):
        out.append('"fit" is "cloth" or "solid"')
    if "role" in spec and spec["role"] not in WORN_ROLES:
        out.append(f'"role" is one of {", ".join(WORN_ROLES)}')
    if "pivot" in spec and not _numbers(spec["pivot"], 2):
        out.append('"pivot" is [x, y] in body-picture pixels')
    try:
        rigs.validate({"size": [1, 1], "glows": [dict(g) for g in spec.get("glows", [])],
                       "fx": [dict(f) for f in spec.get("fx", [])]})
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        out.append(f'"glows" or "fx": {error}')
    return [f'item "{name}": {line}' for line in out]


def load(path, problems=None):
    """Read a wardrobe.json (or the folder holding one). Mistakes in it raise one ValueError that
    lists them all; give a list as `problems` to collect them instead and leave the bad entries out."""
    path = Path(path)
    if path.is_dir():
        path = path / "wardrobe.json"
    if not path.is_file():
        raise FileNotFoundError(f"no wardrobe at {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from None
    if not (isinstance(data, dict) and isinstance(data.get("base"), str)
            and isinstance(data.get("items"), dict) and isinstance(data.get("outfits", {}), dict)):
        raise ValueError(f'{path} needs "base": the body painting, "items": {{name: {{"file": ..., "at": '
                         f'[x, y]}}}} and, if you like, "outfits": {{name: [item names]}}')
    base = path.parent / data["base"]
    picture = load_picture(base)
    given = path.parent / data["rig"] if data.get("rig") else None
    if given and not given.is_file():
        raise FileNotFoundError(f"no rig at {given}")
    rig, rig_file = load_rig(base, picture["figure"], given)
    parts = [p["name"] for p in rig["parts"]]
    known = ("base", "rig", "items", "outfits")
    found = [f'unknown key "{k}" in the wardrobe' for k in data if k not in known]
    items, outfits = {}, {}
    for name, spec in data["items"].items():
        bad = _item_problems(name, spec, parts)
        if not bad and not (path.parent / spec["file"]).exists():
            bad = [f'item "{name}": no picture at {path.parent / spec["file"]}']
        found += bad
        if not bad:
            items[name] = spec
    for label, worn in data.get("outfits", {}).items():
        if not (isinstance(worn, list) and all(isinstance(n, str) for n in worn)):
            found.append(f'outfit "{label}": a list of item names')
            continue
        found += [f'outfit "{label}": no item called "{n}"' for n in worn if n not in data["items"]]
        found += [f'outfit "{label}": "{n}" is listed twice' for n in set(worn) if worn.count(n) > 1]
        outfits[label] = [n for n in dict.fromkeys(worn) if n in items]
    if problems is None:
        if found:
            raise ValueError(f"{path}:\n  " + "\n  ".join(found))
    else:
        problems += found
    return Wardrobe(path, picture, rig, items, outfits, guessed=rig_file is None)


# ------------------------------------------------------------------ the items

def _box(mask):
    ys, xs = np.nonzero(mask)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _paint(rgba):
    """Where an item is really painted (its haze only counts if there is nothing else)."""
    solid = rgba[..., 3] >= PAINT
    return solid if solid.any() else rgba[..., 3] > 0


def art(closet, name):
    """An item's own pixels, off its backdrop and trimmed."""
    if name not in closet.cut:
        source = closet.path.parent / closet.items[name]["file"]
        # a thing has no face: white inside its dark lines is a hole (a lens), not the white of an eye
        picture = load_picture(source, shadows=False) if source.is_dir() else \
            matte.separate(source, shadows=False, face=False)
        if picture["report"].get("warning"):
            closet.warnings.append(f'item "{name}": {picture["report"]["warning"]}')
        figure = picture["figure"]
        if not figure[..., 3].any():
            raise ValueError(f'item "{name}": nothing is painted in {closet.items[name]["file"]}')
        x0, y0, x1, y1 = _box(figure[..., 3] > 0)
        closet.cut[name] = figure[y0:y1, x0:x1]
    return closet.cut[name]


def placed(closet, name):
    """(pixels, x, y, scale): the item at its size and angle, and where its corner lands on the body."""
    spec, paint = closet.items[name], art(closet, name)
    x0, _, x1, _ = _box(_paint(paint))
    scale = spec["width"] / (x1 - x0) if "width" in spec else float(spec.get("scale", 1.0))
    size = (int(round(paint.shape[1] * scale)), int(round(paint.shape[0] * scale)))
    H, W = closet.picture["figure"].shape[:2]
    if max(size) > 4 * max(H, W) or min(size) < 1:
        raise ValueError(f'item "{name}": scale {scale:.3g} makes it {size[0]}x{size[1]} px on a {W}x{H} '
                         f'body picture: change "scale" or "width"')
    if size != (paint.shape[1], paint.shape[0]):
        paint = matte.resize(paint, size)
    x0, y0, x1, y1 = _box(_paint(paint))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ax, ay = spec["at"]
    turn = spec.get("rotate", 0) % 360
    if not turn:                                    # pixels are copied, not resampled
        return paint, int(round(ax - cx)), int(round(ay - cy)), scale
    matrix = warp.translate(ax, ay) @ warp.rotate(turn) @ warp.translate(-cx, -cy)
    h, w = paint.shape[:2]
    corners = warp.apply(matrix, np.array([[0, 0], [w, 0], [w, h], [0, h]], float))
    left, top = (int(v) - 1 for v in np.floor(corners.min(0)))
    right, bottom = (int(v) + 1 for v in np.ceil(corners.max(0)))
    canvas = np.zeros((bottom - top, right - left, 4), np.float32)
    source = warp.Source(matte.premultiplied(paint))
    warp.paste(canvas, warp.place(source, warp.translate(-left, -top) @ matrix, canvas.shape[:2]))
    return matte.straight(canvas), left, top, scale


def _margin(looks, W, H):
    """How far the canvas grows (left, top, right, bottom) so that nothing worn is cut off."""
    out = [0, 0, 0, 0]
    for name, paint, x, y, _ in looks:
        x0, y0, x1, y1 = _box(paint[..., 3] > 0)
        beyond = (-(x + x0), -(y + y0), x + x1 - W, y + y1 - H)
        if max(beyond[0], beyond[2]) > W / 2 or max(beyond[1], beyond[3]) > H / 2:
            raise ValueError(f'item "{name}" lands far outside the {W}x{H} body picture: "at" is in '
                             f'body-picture pixels (look at `wardrobe place`)')
        out = [max(a, b) for a, b in zip(out, beyond)]
    return [v + 2 if v > 0 else 0 for v in out]


def _stamp(shape, paint, x, y):
    """The item on an empty canvas, its corner at (x, y)."""
    out = np.zeros(shape, np.uint8)
    h, w = paint.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(shape[1], x + w), min(shape[0], y + h)
    if x1 > x0 and y1 > y0:
        out[y0:y1, x0:x1] = paint[y0 - y:y1 - y, x0 - x:x1 - x]
    return out


def _moved(spec, dx, dy):
    """The item's keys with their body-picture points moved onto the grown canvas."""
    def p(q):
        return [q[0] + dx, q[1] + dy]
    out = {**spec, "at": p(spec["at"])}
    if "grip" in spec:
        out["grip"] = p(spec["grip"]) + [spec["grip"][2]]
    if "pivot" in spec:
        out["pivot"] = p(spec["pivot"])
    out["glows"] = [{**g, "center": p(g["center"])} for g in spec.get("glows", [])]
    out["fx"] = [{**f, "polygon": [p(q) for q in f["polygon"]]} for f in spec.get("fx", [])]
    return out


# ------------------------------------------------------------------ dressing

def _nearest(mask):
    """For every pixel, the (rows, columns) of the closest pixel inside mask."""
    return tuple(ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True))


def _disc(shape, circle):
    """A soft-edged disc, 0..1."""
    x, y, r = circle
    Y, X = np.ogrid[:shape[0], :shape[1]]
    return np.clip(r + 0.5 - np.hypot(X + 0.5 - x, Y + 0.5 - y), 0, 1).astype(np.float32)


def _on_top(layer, top):
    """top laid onto a layer, inside the layer's own shape (premultiplied). This stays exact at
    rest when the same top also lies on what is under the layer: the fingers over a handle."""
    return layer * (1.0 - top[..., 3:4]) + top * layer[..., 3:4]


def _paint_over(under, item):
    """item over under (straight alpha): pixels it does not touch keep their exact values."""
    hit = item[..., 3] > 0
    top, bottom = item[hit].astype(np.float32) / 255.0, under[hit].astype(np.float32) / 255.0
    a = top[:, 3:] + bottom[:, 3:] * (1 - top[:, 3:])
    under_share = bottom[:, 3:] * (1 - top[:, 3:])
    colour = (top[:, :3] * top[:, 3:] + bottom[:, :3] * under_share) / np.maximum(a, 1e-6)
    out = under.copy()
    out[hit] = np.clip(np.concatenate([colour, a], 1) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return out


def _owner_map(body, rig, cut):
    """Which part every painted body pixel belongs to (-1: nothing), claimed as the puppet claims
    them. Parts the painting itself holds are passed over: what is worn there rides on the arm."""
    solid = body[..., 3] >= PAINT
    root = next(p["name"] for p in rig["parts"] if p["role"] == "body")
    parts = [p for p in rig["parts"] if p["role"] != "body" and p["name"] not in cut]
    parts.sort(key=lambda p: (CLAIM.index(p["role"]), -p["z"]))
    names = [p["name"] for p in parts] + [root]
    owners = np.where(solid, len(names) - 1, -1)
    free = solid.copy()
    for i, part in enumerate(parts):
        mine = free & (effects.polygon_mask(solid.shape, part["polygon"]) > 0.5)
        owners[mine] = i
        free &= ~mine
    return owners, names


def _pieces(paint, height):
    """The separate lumps of an item (two boots), each with the crumbs nearest to it."""
    reach = max(1, int(round(0.01 * height)))
    labels, n = ndimage.label(ndimage.binary_dilation(paint, iterations=reach), structure=np.ones((3, 3)))
    if n < 2:
        return [paint]
    sizes = ndimage.sum(paint, labels, np.arange(1, n + 1))
    big = np.flatnonzero(sizes >= 0.1 * sizes.max()) + 1
    nearest = labels[_nearest(np.isin(labels, big))]
    return [paint & (nearest == i) for i in big]


def _side(mask, anchor_x):
    xs = np.nonzero(mask)[1]
    off = xs.mean() - anchor_x
    return None if abs(off) <= 0.1 * (xs.max() - xs.min() + 1) else "left" if off < 0 else "right"


def _pivot(role, spec, mask, anchor_x):
    """Where a thing that moves by itself turns: the grip, else where such a thing is attached."""
    if "pivot" in spec or "grip" in spec:
        return list(spec.get("pivot") or spec["grip"][:2])
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    middle = (x0 + x1) / 2
    if role == "sway":                                  # it hangs from its top
        return [middle, y0]
    if role == "hat":
        return [middle, y1 - 0.2 * (y1 - y0)]
    if role in ("wing", "tail") and abs(middle - anchor_x) > 0.15 * (x1 - x0):
        end = x0 if middle > anchor_x else x1          # the end that is at the body
        return [float(end), float(ys[np.abs(xs - end) <= 0.15 * (x1 - x0) + 1].mean())]
    return [middle, (y0 + y1) / 2]


def _specks(body, rig):
    """The painting's own floating specks, by name, so that no worn trinket drifts off as one."""
    if rig["sparkles"] != "auto":
        return rig["sparkles"]
    return [[*s["center"], 1.5] for s in effects.split_sparkles(body, rig)[1]] or False


class _Dressing:
    """The figure while it is being dressed: what lies where, and how each thing will move."""

    def __init__(self, body, rig):
        self.body, self.rig = body, rig
        self.H = float(rig["height"])
        self.specks = _specks(body, rig)
        self.front = matte.premultiplied(body)          # the body and all that is worn over it
        self.behind = np.zeros_like(self.front)
        self.composed, self.layers, self.claims, self.worn, self.glows, self.fx = [], [], [], [], [], []
        self.cover = np.zeros(body.shape[:2], bool)     # where worn things hide the painting
        self.cut = {p["name"] for p in rig["parts"] if p.get("cut", p["role"] == "item") and p.get("polygon")}
        self.owners, self.names = _owner_map(body, rig, self.cut)
        self.limbs = {p["name"] for p in rig["parts"] if p["role"] in ("arm", "foot")}

    def put_on(self, name, spec, full):
        """One item over everything so far. full: the item alone on the canvas."""
        paint = _paint(full)
        grip, behind = spec.get("grip"), spec.get("layer") == "behind"
        role = spec.get("role") or ("item" if grip else None)
        host = spec.get("part") or (self._arm_at(grip) if grip else
                                    self._behind_host(paint) if behind else self._sits_on(paint))
        if not behind:
            self.cover |= paint
        if behind or role or host in self.cut or host.startswith("worn:"):
            does = self._layers(name, spec, full, paint, host, role or "prop", behind)
        else:
            does = self._compose(spec, full, paint, host)
        self.glows += spec["glows"]
        self.fx += spec["fx"]
        self.worn.append({"name": name, "does": does, "mask": paint, "behind": behind, "at": spec["at"],
                          "grip": grip, "floats": bool(spec.get("floats"))})

    def _sits_on(self, mask):
        """The part (or worn layer) most of this lies on; off the figure, the nearest one."""
        under = self.owners[mask]
        if not (under >= 0).any():
            iy, ix = _nearest(self.owners >= 0)
            under = self.owners[iy[mask], ix[mask]]
        return self.names[int(np.bincount(under[under >= 0]).argmax())]

    def _arm_at(self, grip):
        disc = _disc(self.body.shape, grip) > 0.5
        arms = [p for p in self.rig["parts"] if p["role"] == "arm"]
        if arms:
            def near(part):
                held = 0 if part["name"] not in self.names else \
                    int((self.owners[disc] == self.names.index(part["name"])).sum())
                return held, -math.dist(part["pivot"], grip[:2])
            best = max(arms, key=near)
            if near(best)[0] or -near(best)[1] < 0.35 * self.H:
                return best["name"]
        return self._sits_on(disc)

    def _behind_host(self, mask):
        """What is behind rides on the head when it is mostly above the neck, else on the body."""
        head = next((p for p in self.rig["parts"] if p["role"] == "head"), None)
        if head and (np.nonzero(mask)[0] < head["pivot"][1]).mean() >= 0.6:
            return head["name"]
        return next(p["name"] for p in self.rig["parts"] if p["role"] == "body")

    def _garment(self, mask):
        """Whether it bends with what is under it: a shirt lies across parts, none with 85% of it. An
        arm or a foot needs only half: a boot or a glove reaches up the limb, past its part."""
        under = self.owners[mask]
        if (under >= 0).mean() < 0.75:                 # it sticks out: a hat, not a shirt
            return False
        counts = np.bincount(under[under >= 0])
        most = 0.5 if self.names[int(counts.argmax())] in self.limbs else 0.85
        return counts.max() < most * counts.sum()

    def _compose(self, spec, full, paint, host):
        """Painted onto the body itself: it bends with the body, or follows one part."""
        self.composed.append(full)
        pm = matte.premultiplied(full)
        self.front = warp.over(pm, self.front)
        for layer in self.layers:                       # what lies over a layer travels with it there
            if not layer["behind"]:
                layer["pm"] = _on_top(layer["pm"], pm)
        pieces = _pieces(paint, self.H)
        rides = [host if "part" in spec else self._sits_on(piece) for piece in pieces]
        rides = [host if r.startswith("worn:") or r in self.cut else r for r in rides]
        if "fit" in spec or "part" in spec:
            bends = [spec.get("fit") == "cloth"] * len(pieces)
        elif len(set(rides)) > 1:      # a pair of boots or gloves is not one garment: judge each
            bends = [self._garment(piece) for piece in pieces]
        else:
            bends = [self._garment(paint)] * len(pieces)
        if any(bends):
            self.claims.append((None, np.logical_or.reduce([p for p, soft in zip(pieces, bends) if soft])))
        hosts = []
        for piece, part, soft in zip(pieces, rides, bends):
            if not soft:
                self.claims.append((part, piece))
                self.owners[piece] = self.names.index(part)
                hosts.append(part)
        said = ["follows " + " and ".join(dict.fromkeys(hosts))] if hosts else []
        if any(bends):
            said.append(("the rest " if hosts else "") + "bends with the body under it")
        return "; ".join(said)

    def _layers(self, name, spec, full, paint, host, role, behind):
        """A layer of its own (two for a pair of wings), hung on its host as a part of that role."""
        anchor_x = self.rig["anchor"][0]
        pm = matte.premultiplied(full)
        if "grip" in spec:
            disc = _disc(pm.shape, spec["grip"])
            if not behind:                                        # the fingers go over the handle
                pm = _on_top(pm, self.front * disc[..., None])
            if not host.startswith("worn:") and host not in self.cut:    # hand and handle move as one
                self.claims.append((host, (disc > 0.5) & (self.body[..., 3] >= PAINT)))
        halves = [("", paint, pm)]
        if role == "wing":
            left = np.arange(paint.shape[1])[None, :] < anchor_x
            if min((paint & left).sum(), (paint & ~left).sum()) >= 0.25 * paint.sum():
                halves = [("/left", paint & left, pm * left[..., None]),
                          ("/right", paint & ~left, pm * ~left[..., None])]
        if any(p["name"] == host and p["role"] == role for p in self.rig["parts"]):
            role = "prop"                              # a hat on a hat moves with it, not twice
        for suffix, piece, pixels in halves:
            part = f"worn:{name}{suffix}"
            self.rig["parts"].append({"name": part, "role": role, "side": _side(piece, anchor_x),
                                      "parent": host, "pivot": _pivot(role, spec, piece, anchor_x),
                                      "polygon": NOWHERE, "z": -1 if behind else 6, "cut": False})
            self.layers.append({"part": part, "pm": pixels, "behind": behind})
            if behind:
                self.behind = warp.over(pixels, self.behind)
            else:
                self.front = warp.over(pixels, self.front)
                self.owners[pixels[..., 3] > 0.5] = len(self.names)
                self.names.append(part)
        on = host.removeprefix("worn:")
        how = f"held, swings with {on}" if role == "item" else \
            f"{MOTION[role]} on {on}" if role in MOTION else f"rides on {on}"
        return ("behind, " if behind else "") + how

    def puppet(self, shadow):
        figure = matte.straight(warp.over(self.front, self.behind)) if self.worn else self.body
        kept = []
        for glow in self.rig["glows"]:                   # no light from under a hat
            disc = _disc(self.cover.shape, (*glow["center"], glow["radius"])) > 0.5
            if not disc.any() or self.cover[disc].mean() < 0.6:
                kept.append(glow)
        rig = {**self.rig, "sparkles": self.specks, "glows": kept + self.glows,
               "fx": self.rig["fx"] + self.fx}
        layers = [(layer["part"], matte.straight(layer["pm"])) for layer in self.layers]
        body_fx = len(self.rig["fx"])
        return Dressed(figure, rig, shadow, self.body, self.composed, layers, self.claims, body_fx)


def dress(closet, names):
    """The puppet wearing these items, put on in this order. pup.worn says what each one does,
    pup.margin how far the canvas grew (left, top) beyond the body picture."""
    names = list(names)
    unknown = [n for n in names if n not in closet.items]
    if unknown:
        raise ValueError(f"no item {', '.join(unknown)!r}; there are: {', '.join(closet.items)}")
    looks = [(n, *placed(closet, n)) for n in dict.fromkeys(names)]
    H, W = closet.picture["figure"].shape[:2]
    left, top, right, bottom = _margin(looks, W, H)
    pads = ((top, bottom), (left, right), (0, 0))
    body = np.pad(closet.picture["figure"], pads)
    rig = _shift(closet.rig, -left, -top)
    rig["size"] = [W + left + right, H + top + bottom]
    state = _Dressing(body, rig)
    for name, paint, x, y, scale in looks:
        full = _stamp(body.shape, paint, x + left, y + top)
        state.put_on(name, _moved(closet.items[name], left, top), full)
        ys, xs = np.nonzero(_paint(paint))
        beyond = (xs + x < 0) | (xs + x >= W) | (ys + y < 0) | (ys + y >= H)
        info = state.worn[-1]
        info.update(scale=scale, outside=float(beyond.mean()),
                    at=closet.items[name]["at"], size=(int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1))
    pup = state.puppet(np.pad(closet.picture["shadow"], pads))
    pup.worn, pup.margin, pup.solid = state.worn, (left, top), body[..., 3] >= PAINT

    def rebuild(lifted):                 # an arm lifted for a clip: dress again, so gloves follow it
        closet_up = copy.copy(closet)
        closet_up.rig = {**closet.rig, "parts": [{**p, "cut": True} if p["name"] in lifted else p
                                                 for p in closet.rig["parts"]]}
        return dress(closet_up, names)
    pup._rebuild = rebuild
    return pup


# ------------------------------------------------------------------ the dressed puppet

class Dressed(Puppet):
    """A puppet with things on: painted onto the body where they ride along, on their own layers
    where they swing by themselves."""

    def __init__(self, figure, rig, shadow, body, composed, layers, claims, body_fx):
        self._body, self._composed, self._layers, self._claims = body, composed, layers, claims
        self._body_fx = body_fx                         # how many of rig["fx"] belong to the body
        super().__init__(figure, rig, shadow)

    def _window(self, canvas):
        """The part of a whole-picture array that the puppet works in."""
        x0, y0 = self.offset
        h, w = self.figure.shape[:2]
        return canvas[y0:y0 + h, x0:x0 + w]

    def _sheet(self):
        """Worn things on layers of their own do not bend with the painting, held staves least of all."""
        alpha = self._window(self._body)[..., 3]
        for item in self._composed:
            alpha = np.maximum(alpha, self._window(item)[..., 3])
        return alpha > 128

    def _cut_layers(self, figure):
        floating = (self.figure[..., 3] > 0) & (figure[..., 3] == 0)      # specks that drift on their own

        def here(canvas):
            return np.where(floating[..., None], 0, self._window(canvas)).astype(np.uint8)

        self.under, own = super()._cut_layers(here(self._body))           # what the painting itself holds
        self._over = [here(item) for item in self._composed]
        base = self.under
        for item in self._over:
            base = _paint_over(base, item)
        worn = [(part, here(pixels)) for part, pixels in self._layers]
        worn = [(part, pixels) for part, pixels in worn if pixels[..., 3].any()]

        def z(layer):
            return self.parts[layer[0]]["z"]
        # behind layers nearest first (that is how they are pasted), then the front ones upwards
        behind = sorted((x for x in own if z(x) < 0), key=lambda x: -z(x))
        behind += [x for x in worn[::-1] if z(x) < 0]
        return base, behind + [x for x in worn if z(x) >= 0] + [x for x in own if z(x) >= 0]

    def _weights(self):
        names, weights = super()._weights()
        h, w = self.base.shape[:2]
        across = len(np.unique(self.verts[:, 0]))
        coords = [self.verts[:, 1] - 0.5, self.verts[:, 0] - 0.5]
        sigma = max(0.6, SEAM * self.H)
        body = self.under[..., 3] >= PAINT
        for host, mask in self._claims:
            mask = self._window(mask)
            grown = ndimage.binary_dilation(mask, iterations=max(1, int(round(1.5 * sigma))))
            if host is None:                            # cloth: past the body it follows what it lies on
                on = mask & body
                if not on.any():
                    continue
                grown &= ~body
            soft = ndimage.gaussian_filter(grown.astype(np.float32), sigma)
            share = np.clip(ndimage.map_coordinates(soft, coords, order=1, mode="nearest"), 0, 1)[:, None]
            if host is None:
                iy, ix = _nearest(on)
                at = np.clip(np.round(self.verts[:, ::-1] - 0.5).astype(int), 0, [h - 1, w - 1])
                lattice = weights.reshape(-1, across, len(names))
                spot = [(iy[at[:, 0], at[:, 1]] + 0.5) / h * (lattice.shape[0] - 1),
                        (ix[at[:, 0], at[:, 1]] + 0.5) / w * (across - 1)]
                target = np.stack([ndimage.map_coordinates(lattice[..., k], spot, order=1)
                                   for k in range(len(names))], axis=1)
            else:
                target = np.eye(len(names))[names.index(host)]
            weights = weights * (1 - share) + target * share
        return names, weights

    def _source(self, key, rgba, t, eyes, corner=(0, 0)):
        """Eyes blink and painted flames flicker underneath what is worn, not through it."""
        if key != "base" or not self._over:
            return super()._source(key, rgba, t, eyes, corner)
        moving = bool(self.rig["fx"]) and t % 1.0 != 0.0

        def redraw():
            picture = self.under
            if eyes is not None:
                picture = effects.blink(picture, self.rig["eyes"], *eyes)
            if moving:
                picture = effects.living(picture, self.rig["fx"][:self._body_fx], t, self.H)
            for item in self._over:
                picture = _paint_over(picture, item)
            if moving:
                picture = effects.living(picture, self.rig["fx"][self._body_fx:], t, self.H)
            return picture
        return self._cached((key, eyes, round(t, 4) if moving else None), redraw)

    def _owner(self, point):
        x, y = point

        def shows(layer, corner):
            row, col = int(y) - corner[1], int(x) - corner[0]
            return 0 <= row < layer.shape[0] and 0 <= col < layer.shape[1] and layer[row, col, 3] > 0
        front = [c for c in self.cut if self.parts[c[0]]["z"] >= 0]
        for name, layer, corner in front[::-1]:          # topmost first
            if shows(layer, corner):
                return name
        if not shows(self.base, (0, 0)):
            for name, layer, corner in self.cut:
                if shows(layer, corner):
                    return name
        nearest = np.argmin(((self.verts - (x, y)) ** 2).sum(axis=1))
        return self.mesh_names[int(self.weights[nearest].argmax())]

    def pad_for(self, clips):
        """A long thing that swings needs more room than the figure does."""
        left, top, right, bottom = super().pad_for(clips)
        reach = 0.0
        for name, layer, (ox, oy) in self.cut:
            if name.startswith("worn:"):
                ys, xs = np.nonzero(layer[..., 3] > 32)
                px, py = self.parts[name]["pivot"]
                reach = max(reach, float(np.hypot(xs + ox - px, ys + oy - py).max(initial=0)))
        side = int(0.7 * reach)
        return max(left, side), max(top, int(0.9 * reach)), max(right, side), bottom

    def animate(self, clip, frames=None, scale=1.0, **options):
        animation = super().animate(clip, frames, scale, **options)
        animation.origin = (animation.origin[0] - self.margin[0], animation.origin[1] - self.margin[1])
        return animation


# ------------------------------------------------------------------ looking

def _field(closet):
    """The body's backdrop, or a plain grey for a painting that came transparent."""
    if closet.picture["backdrop"] is not None:
        return closet.picture["backdrop"]
    return np.full(closet.picture["figure"].shape[:2] + (3,), (222, 226, 232), np.float32)


def preview(closet, pup, crop=None, parts=False, grid=True, min_side=1200):
    """The dressed painting over its backdrop, a grid numbered in body-picture pixels, every item
    outlined with its name, its "at" and its grip."""
    left, top = pup.margin
    rest = pup.rest()
    H, W = closet.picture["figure"].shape[:2]
    pads = ((top, rest.shape[0] - H - top), (left, rest.shape[1] - W - left), (0, 0))
    field = np.pad(_field(closet), pads, mode="edge")
    shot = matte.compose(rest, np.pad(closet.picture["shadow"], pads), field)
    x0, y0, x1, y1 = crop or (-left, -top, rest.shape[1] - left, rest.shape[0] - top)
    x0, y0 = max(-left, int(x0)), max(-top, int(y0))
    x1, y1 = min(rest.shape[1] - left, int(x1)), min(rest.shape[0] - top, int(y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        raise ValueError("--crop is x0,y0,x1,y1 in body-picture pixels")
    k = max(1.0, min_side / max(x1 - x0, y1 - y0))
    window = (slice(y0 + top, y1 + top), slice(x0 + left, x1 + left))
    size = (int(round((x1 - x0) * k)), int(round((y1 - y0) * k)))
    smooth = Image.LANCZOS if k < 3 else Image.BICUBIC
    board = Image.fromarray(shot[window]).resize(size, smooth).convert("RGBA")
    marks = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(marks)

    def at(x, y):
        return ((x - x0) * k, (y - y0) * k)

    def tag(spot, text, colour=(0, 0, 0, 255)):
        d.rectangle(d.textbbox(spot, text), fill=(255, 255, 255, 215))
        d.text(spot, text, fill=colour)

    if grid:
        step = next(s for s in (5, 10, 20, 25, 50, 100, 200, 500, 1000) if s * k >= 55)
        for x in range(x0 - x0 % step, x1 + 1, step):
            d.line([at(x, y0), at(x, y1)], fill=(0, 0, 0, 34))
            if at(x, y0)[0] >= 30:                          # the corner is left to the row numbers
                tag((at(x, y0)[0] + 2, 2), str(x))
        for y in range(y0 - y0 % step, y1 + 1, step):
            d.line([at(x0, y), at(x1, y)], fill=(0, 0, 0, 34))
            if at(x0, y)[1] >= 0:
                tag((2, at(x0, y)[1] + 2), str(y))
    if parts:
        for p in closet.rig["parts"]:
            if p.get("polygon"):
                corners = [at(x, y) for x, y in p["polygon"]]
                d.line(corners + corners[:1], fill=(90, 90, 90, 190), width=1)
                d.text((corners[0][0] + 3, corners[0][1] + 3), p["name"], fill=(70, 70, 70, 255))
    for i, item in enumerate(pup.worn):
        colour = rigs.COLOURS[i % len(rigs.COLOURS)] + (255,)
        mask = Image.fromarray(item["mask"][window].astype(np.uint8) * 255).resize(size, Image.NEAREST)
        inside = np.asarray(mask) > 0
        if inside.any():
            edge = inside & ~ndimage.binary_erosion(inside, iterations=2)
            marks.paste(colour, mask=Image.fromarray(edge.astype(np.uint8) * 255))
            bx, by = _box(inside)[:2]
            tag((bx + 2, max(14, by - 13)), f'{item["name"]}: {item["does"]}', colour)
        ax, ay = at(*item["at"])
        d.line((ax - 8, ay, ax + 8, ay), fill=colour, width=2)
        d.line((ax, ay - 8, ax, ay + 8), fill=colour, width=2)
        if item["grip"]:
            (gx, gy), r = at(item["grip"][0] - left, item["grip"][1] - top), item["grip"][2] * k
            d.ellipse((gx - r, gy - r, gx + r, gy + r), outline=colour, width=2)
    board.alpha_composite(marks)
    return board.convert("RGB")


def _sheet(looks, labels, colour, cell_height):
    """Contact sheets: looks is one list of equally sized RGBA frames per outfit, all as long."""
    h, w = looks[0][0].shape[:2]
    k = min(1.0, cell_height / h)
    cw, ch = max(1, int(round(w * k))), max(1, int(round(h * k)))
    n, band = len(looks), 26

    def poor(c):                                        # a wide sheet with few empty cells
        rows = math.ceil(n / c)
        return abs(math.log(c * cw / (rows * (ch + band)) / 1.6)) + 0.3 * (rows * c - n)
    columns = min(range(1, n + 1), key=poor)
    ink = (20, 20, 20) if np.dot(colour, matte.LUMA) > 128 else (240, 240, 240)
    try:
        font = ImageFont.load_default(16)
    except TypeError:                                   # Pillow 10.0 has one size only
        font = ImageFont.load_default()
    sheets = []
    for i in range(len(looks[0])):
        rows = math.ceil(n / columns)
        sheet = Image.new("RGB", (columns * cw, rows * (ch + band)), tuple(int(c) for c in colour))
        d = ImageDraw.Draw(sheet)
        for j, (frames, label) in enumerate(zip(looks, labels)):
            x, y = (j % columns) * cw, (j // columns) * (ch + band)
            flat = Image.fromarray(matte.composite(frames[i], colour), "RGB")
            sheet.paste(flat.resize((cw, ch), Image.LANCZOS) if k < 1 else flat, (x, y))
            d.text((x + (cw - d.textlength(label, font=font)) / 2, y + ch + 3), label, fill=ink, font=font)
        sheets.append(sheet)
    return sheets


def _together(shots):
    """Equal-sized canvases from (frames, (x, y) of a shared point in them), lined up on that point."""
    left = max(int(round(p[0])) for _, p in shots)
    top = max(int(round(p[1])) for _, p in shots)
    right = max(f[0].shape[1] - int(round(p[0])) for f, p in shots)
    bottom = max(f[0].shape[0] - int(round(p[1])) for f, p in shots)
    out = []
    for frames, (px, py) in shots:
        x, y = left - int(round(px)), top - int(round(py))
        canvases = []
        for f in frames:
            canvas = np.zeros((top + bottom, left + right, 4), np.uint8)
            canvas[y:y + f.shape[0], x:x + f.shape[1]] = f
            canvases.append(canvas)
        out.append(canvases)
    return out


def matrix(closet, looks=None, clip=None, cell_height=420):
    """Every outfit side by side, standing or moving through one clip: (sheets, fps, loop)."""
    if looks is None:
        looks = [("bare", [])] + (list(closet.outfits.items()) or [(n, [n]) for n in closet.items])
    pups = [dress(closet, items) for _, items in looks]
    if clip:
        moving = [pup.animate(clip, shadow=False) for pup in pups]
        shots = _together([(a.frames, a.anchor) for a in moving])
        fps, loop = moving[0].fps, moving[0].loop
    else:
        shots = _together([([pup.rest()], pup.margin) for pup in pups])      # (0, 0) of the body picture
        used = np.logical_or.reduce([frames[0][..., 3] > 0 for frames in shots])
        x0, y0, x1, y1 = _box(used)
        window = (slice(max(0, y0 - 8), y1 + 8), slice(max(0, x0 - 8), x1 + 8))     # a little air
        shots = [[frames[0][window]] for frames in shots]
        fps, loop = 1, True
    colour = _field(closet).reshape(-1, 3).mean(axis=0)
    return _sheet(shots, [label for label, _ in looks], colour, cell_height), fps, loop


# ------------------------------------------------------------------ checking

def _floating(pup):
    """Items that touch neither the body nor anything else that touches it."""
    union = np.logical_or.reduce([pup.solid] + [item["mask"] for item in pup.worn])
    reach = max(2, int(round(0.008 * pup.H)))
    labels, _ = ndimage.label(ndimage.binary_dilation(union, iterations=reach), structure=np.ones((3, 3)))
    home = np.bincount(labels[pup.solid]).argmax()
    out = []
    for item in pup.worn:
        loose = float((labels[item["mask"]] != home).mean())
        if loose > 0.05 and not item["floats"]:
            out.append(f'item "{item["name"]}" floats free of the body ({loose:.0%} of it touches nothing): '
                       f'move "at" or change "scale" ("floats": true if it is meant to hover)')
    return out


def _flaws(paint):
    """What in an item's own picture shows once it is worn elsewhere or moved."""
    solid = paint[..., 3] > 128
    total = int(solid.sum())
    out = []
    labels, _ = ndimage.label(solid, structure=np.ones((3, 3)))
    pieces = int((np.bincount(labels.ravel())[1:] > max(30, 0.02 * total)).sum())
    if pieces > 1:
        out.append(f"its picture is in {pieces} separate pieces: fine for a pair, else repaint it whole "
                   f"(the gap shows as soon as it moves)")
    labels, _ = ndimage.label(ndimage.binary_fill_holes(solid) & (paint[..., 3] < 20))
    sizes = np.bincount(labels.ravel())[1:]
    if sizes.size and sizes.max() > max(60, 0.004 * total):
        ys, xs = np.nonzero(labels == 1 + int(sizes.argmax()))
        out.append(f"its picture has a see-through hole of {int(sizes.max())} px near x {int(np.median(xs))}, "
                   f"y {int(np.median(ys))} of the trimmed item: fine for a ring, else repaint it closed")
    return out


def check(closet, clips=()):
    """(problems, notes) for every outfit, and for every item that no outfit wears."""
    problems, notes = [], []
    looks = dict(closet.outfits)
    for name in closet.items:
        if not any(name in worn for worn in closet.outfits.values()):
            looks[name] = [name]
            notes.append(f'item "{name}" is in no outfit')
    for name in closet.items:
        try:
            notes += [f'item "{name}": {flaw}' for flaw in _flaws(art(closet, name))]
        except (ValueError, FileNotFoundError):
            pass                                            # reported below, where the item is worn
    for label, items in looks.items():
        try:
            pup = dress(closet, items)
        except (ValueError, FileNotFoundError) as error:
            problems.append(str(error))
            continue
        for i, item in enumerate(pup.worn):
            name, mask = item["name"], item["mask"]
            if item["outside"] > 0.5:
                problems.append(f'item "{name}" is mostly outside the body picture: check its "at"')
            elif item["outside"] > 0.002:
                notes.append(f'item "{name}" sticks out of the body picture ({item["outside"]:.0%} of it); '
                             f'the frames grow to hold it')
            if item["behind"]:
                over = [pup.solid] + [x["mask"] for x in pup.worn if not x["behind"]]
                if (mask & ~pup.solid).sum() < 0.02 * mask.sum():
                    problems.append(f'item "{name}" is completely hidden behind the body')
                elif (mask & ~np.logical_or.reduce(over)).sum() < 0.02 * mask.sum():
                    problems.append(f'outfit "{label}": item "{name}" is completely hidden behind the body '
                                    f'and what is worn in front')
            later = [x["mask"] for x in pup.worn[i + 1:] if not x["behind"]]
            if later and not item["behind"]:
                if (mask & ~np.logical_or.reduce(later)).sum() < 0.02 * mask.sum():
                    problems.append(f'outfit "{label}": item "{name}" is completely covered '
                                    f'by what comes after it')
            if item["grip"]:
                disc = _disc(mask.shape, item["grip"]) > 0.5
                if not (disc & mask).any():
                    problems.append(f'item "{name}": its "grip" circle does not touch the item')
                if item["behind"]:
                    notes.append(f'item "{name}" is behind the body, so its "grip" draws nothing over it')
                elif not (disc & pup.solid).any():
                    problems.append(f'item "{name}": there is no body inside its "grip" circle to hold it')
        problems += _floating(pup)
        for clip in clips:
            problems += [f'outfit "{label}", {clip}: {w}' for w in check_clip(pup, clip)]
    problems += closet.warnings
    return list(dict.fromkeys(problems)), list(dict.fromkeys(notes))


# ------------------------------------------------------------------ commands

def _open(path, problems=None):
    closet = load(path, problems)
    if closet.picture["report"].get("warning"):
        print("warning: body:", closet.picture["report"]["warning"])
    if closet.guessed:
        print("note: no rig file for the body, using an automatic guess. Run `rig` on the body painting, "
              "correct the parts, and dressing gets better.")
    return closet


def _looks(closet, outfit, items=None):
    """[(label, item names)] for --outfit (names, all or none) or --items."""
    if items:
        chosen = comma_list(items)
        return [("+".join(chosen), chosen)]
    if outfit == "all":
        return list(closet.outfits.items()) or [("all", list(closet.items))]
    looks = []
    for label in comma_list(outfit):
        if label not in closet.outfits and label != "none":
            raise ValueError(f"no outfit {label!r}; there are: {', '.join(closet.outfits) or 'none yet'} "
                             f"(or all, none)")
        looks.append((label, closet.outfits[label]) if label in closet.outfits else ("bare", []))
    return looks


def run_place(args):
    closet = _open(args.wardrobe)
    first = next(iter(closet.outfits), "all")
    looks = _looks(closet, args.outfit or first, args.items)
    if len(looks) != 1:
        raise ValueError("place shows one outfit at a time: --outfit NAME")
    label, items = looks[0]
    pup = dress(closet, items)
    crop = [float(v) for v in comma_list(args.crop)] if args.crop else None
    if crop and len(crop) != 4:
        raise ValueError("--crop is x0,y0,x1,y1")
    out = Path(args.out or f"{label.replace('/', '_')}_place.png")
    preview(closet, pup, crop, args.parts, not args.no_grid).save(out)
    for item in pup.worn:
        (x, y), (w, h) = item["at"], item["size"]
        print(f'{item["name"]}: at {x:g},{y:g}, {w}x{h} px on the body (scale {item["scale"]:.3g}), '
              f'{item["does"]}')
    for line in closet.warnings:
        print("warning:", line)
    print(f'wrote {out}. LOOK at it: change "at", "width" (or "scale"), "rotate" and "grip" until all sits right.'
          if pup.worn else f"wrote {out}: the bare body.")
    return 0


def run_render(args):
    clips, formats = clip_list(args.clips), comma_list(args.format)
    unknown = [f for f in formats if f not in export.WRITERS and f != "frames"]
    if unknown:
        known = ", ".join(export.WRITERS)
        raise ValueError(f"unknown format {', '.join(unknown)}; there are: {known}, frames")
    closet = _open(args.wardrobe)
    background = {"none": None, "auto": closet.picture["backdrop"]}.get(args.background, args.background)
    shadow = {"auto": "auto", "soft": "soft", "none": False}[args.shadow]
    for label, items in _looks(closet, args.outfit, args.items):
        pup = dress(closet, items)
        folder = Path(args.out) / label.replace("/", "_")
        folder.mkdir(parents=True, exist_ok=True)
        for clip in clips:
            frames = args.frames
            if args.fps and not frames:                 # keep the clip's length in seconds
                spec = motion.CLIPS[clip]
                frames = 1 if spec.frames == 1 else max(2, round(spec.frames / spec.fps * args.fps))
            animation = pup.animate(clip, frames=frames, scale=args.scale, shadow=shadow,
                                    glow=not args.no_glow, sparkles=not args.no_sparkles,
                                    particles=not args.no_particles)
            animation.fps = args.fps or animation.fps
            for note in animation.extra.get("notes", ()):
                print(f"note ({label}):", note)
            for name in formats:
                if name == "frames":
                    export.save_frames(folder / "frames", animation)
                    continue
                writer, suffix = export.WRITERS[name]
                writer(folder / f"{clip}{suffix}", animation, *(() if name == "sheet" else (background,)))
            print(f"{label}, {clip}: {len(animation.frames)} frames at {animation.fps} fps, "
                  f"{animation.size[0]}x{animation.size[1]} -> {folder}")
    for line in closet.warnings:
        print("warning:", line)
    return 0


def run_matrix(args):
    if args.clip and args.clip not in motion.CLIPS:
        raise ValueError(f"unknown clip {args.clip!r}; there are: {', '.join(motion.CLIPS)}")
    out = Path(args.out or ("matrix.webp" if args.clip else "matrix.png"))
    kinds = (".webp", ".gif", ".apng") if args.clip else (".png", ".webp", ".jpg")
    if out.suffix.lower() not in kinds:
        raise ValueError(f"a {'moving' if args.clip else 'still'} matrix is written as {', '.join(kinds)}")
    closet = _open(args.wardrobe)
    sheets, fps, loop = matrix(closet, clip=args.clip, cell_height=args.height)
    if args.clip:
        frames = [np.asarray(s.convert("RGBA")) for s in sheets]
        writer = export.WRITERS[out.suffix.lower()[1:]][0]
        writer(out, Animation(args.clip, frames, fps, loop, (0, 0), (0, 0)))
    else:
        sheets[0].save(out)
    print(f"wrote {out}: {sheets[0].width}x{sheets[0].height}")
    return 0


def run_check(args):
    clips = clip_list(args.clips) if args.clips else []
    problems = []
    closet = _open(args.wardrobe, problems)
    found, notes = check(closet, clips)
    problems += found
    for line in notes:
        print("note:", line)
    for line in problems:
        print("problem:", line)
    print(f"{len(problems)} problem(s). Numbers do not judge the look: see `wardrobe matrix` and "
          f"the animations too.")
    return 1 if problems and args.strict else 0


def add_cli(sub):
    parser = sub.add_parser("wardrobe", help="dress one painted body in painted items; every outfit moves")
    actions = parser.add_subparsers(dest="action", metavar="place|render|matrix|check", required=True)

    def action(name, run, text):
        p = actions.add_parser(name, help=text, description=text)
        p.add_argument("wardrobe", help="wardrobe.json, or the folder that holds it")
        p.set_defaults(run=run)
        return p

    p = action("place", run_place, "preview an outfit on a numbered grid, to tune at, scale and grip")
    p.add_argument("--outfit", help="an outfit, or none for the bare body (default: the first)")
    p.add_argument("--items", help="instead of an outfit: item names, comma separated")
    p.add_argument("--parts", action="store_true", help="also draw the parts of the rig")
    p.add_argument("--crop", help="x0,y0,x1,y1 in body-picture pixels: zoom in")
    p.add_argument("--no-grid", action="store_true")
    p.add_argument("-o", "--out", help="PNG to write (default: <outfit>_place.png)")

    p = action("render", run_render, "animate outfits")
    p.add_argument("--outfit", default="all", help="outfit names, comma separated; all (default) or none")
    p.add_argument("--items", help="instead of an outfit: item names, comma separated")
    p.add_argument("--clips", default="idle", help="comma separated, or all (see the clips command)")
    p.add_argument("-o", "--out", default="anim", help="folder: one folder per outfit inside")
    p.add_argument("--format", default="webp,sheet",
                   help="webp, gif, apng, mp4, sheet, frames (comma separated)")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--fps", type=int, help="smoother or choppier; the clip keeps its length")
    p.add_argument("--frames", type=int, help="number of frames per clip")
    p.add_argument("--background", default="auto",
                   help="auto: the body's own backdrop; none: transparent; or a colour (not for sheets)")
    p.add_argument("--shadow", default="auto", choices=("auto", "soft", "none"))
    p.add_argument("--no-glow", action="store_true")
    p.add_argument("--no-sparkles", action="store_true")
    p.add_argument("--no-particles", action="store_true")

    p = action("matrix", run_matrix, "every outfit side by side in one picture, still or moving")
    p.add_argument("--clip", help="move them all through this clip (writes an animation)")
    p.add_argument("--height", type=int, default=420, help="height of one cell in pixels, at most")
    p.add_argument("-o", "--out", help="default: matrix.png, or matrix.webp with --clip")

    p = action("check", run_check, "items off the body, floating or hidden; unknown names; clips")
    p.add_argument("--clips", default="", help="also run every outfit through these clips for faults")
    p.add_argument("--strict", action="store_true", help="exit 1 when there are problems")
