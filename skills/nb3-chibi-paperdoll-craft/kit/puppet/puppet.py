"""The puppet: one painting plus its rig, ready to be posed frame by frame.

Loose items (a staff, a sword) are cut onto their own layer and the body behind
them is filled in, so they can swing freely. Everything else bends as one sheet.
At rest every layer sits exactly where it came from, so the first frame is the
painting.
"""

import math
from dataclasses import dataclass, field, replace

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import effects, held, matte, motion, rig as rigs, warp

# which part claims a pixel first when polygons overlap
CLAIM = ("item", "arm", "hat", "foot", "head", "sway", "wing", "tail", "prop", "body")
SKIRT = math.radians(6), math.radians(20)       # a limb turned this far has no more use for its whole round


@dataclass
class Animation:
    clip: str
    frames: list                 # RGBA uint8, all the same size
    fps: int
    loop: bool
    anchor: tuple                # the ground point, in frame pixels
    origin: tuple                # frame pixel (0, 0) lies here in picture pixels
    scale: float = 1.0
    extra: dict = field(default_factory=dict)

    @property
    def size(self):
        return (self.frames[0].shape[1], self.frames[0].shape[0])


def _stranded(inked, mask, margin):
    """Slivers the cut leaves floating beside the item (its outline, its glow)."""
    labels, n = ndimage.label(inked & ~mask, structure=np.ones((3, 3)))
    if n < 2:
        return np.zeros_like(mask)
    sizes = np.bincount(labels.ravel(), minlength=n + 1)
    sizes[0] = 0
    main = int(sizes.argmax())
    beside = ndimage.binary_dilation(mask, iterations=margin + 2)
    touching = [i for i in np.unique(labels[beside]) if i and i != main and sizes[i] < 0.3 * mask.sum()]
    return np.isin(labels, touching)


def _returned(mask, inked):
    """Scraps of a neighbour that an item's outline clipped: apart from the item, hanging on the rest."""
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n < 2:
        return np.zeros_like(mask)
    sizes = np.bincount(labels.ravel(), minlength=n + 1)
    sizes[0] = 0
    main = int(sizes.argmax())
    beside = ndimage.binary_dilation(inked & ~mask, iterations=2)
    scraps = [i for i in np.unique(labels[beside]) if i and i != main and sizes[i] < 0.02 * sizes[main]]
    return np.isin(labels, scraps)


def _closed_round(mask, radius):
    """Coverage (0..1) of mask with its hollows narrower than twice radius bridged by round edges."""
    pad = radius + 2
    wide = np.pad(mask, pad)
    closed = ndimage.distance_transform_edt(ndimage.distance_transform_edt(~wide) <= radius) > radius
    closed |= wide
    soft = ndimage.gaussian_filter(closed.astype(np.float32), 1.0)
    return np.clip((soft - 0.5) * 2.0 + 0.5, 0, 1)[pad:-pad, pad:-pad]


def _slivers(mask, alpha, pivot, height):
    """Thin scraps of a limb's cut near its joint: a crease or an outline of the body that the trace
    grazed. They stay with the body, or they stick out like fins when the limb turns."""
    r = max(2, int(round(0.009 * height)))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    solid = mask & (alpha > 128)
    opened = ndimage.binary_opening(np.pad(solid, r), structure=(xx * xx + yy * yy) <= r * r)[r:-r, r:-r]
    gy, gx = np.ogrid[:mask.shape[0], :mask.shape[1]]
    return solid & ~opened & (np.hypot(gx - pivot[0], gy - pivot[1]) < 0.14 * height)


def _specks(mask, alpha, pivot, height):
    """Soft scraps of the body's edge by the joint that went with a traced arm: apart from the arm's solid
    paint they would turn with it as specks, so they stay with the body."""
    labels, n = ndimage.label(mask & (alpha > 128), structure=np.ones((3, 3)))
    if not n:
        return np.zeros_like(mask)
    solid = labels == np.bincount(labels.ravel())[1:].argmax() + 1
    yy, xx = np.ogrid[:mask.shape[0], :mask.shape[1]]
    near = np.hypot(xx - pivot[0], yy - pivot[1]) < 0.14 * height
    return mask & (alpha < 250) & ~ndimage.binary_dilation(solid, iterations=2) & near


def _backing(picture, limb, stays, pivot, height):
    """What of a limb behind the body the body hides, made up: the limb's own paint, shaded, carried a
    little way on toward the joint, so that a limb that moves leaves no gap where it went in.

    Returns (paint, outline), or None. The outline is the picture as it stood around there: the made-up
    paint is only ever shown inside it."""
    solid = limb & (picture[..., 3] == 255)
    if not solid.any():
        return None
    ys, xs = np.nonzero(solid)
    reach, travel = max(3, int(round(0.045 * height))), int(round(0.12 * height))

    def around(margin):
        return (slice(max(0, ys.min() - margin), min(limb.shape[0], ys.max() + margin + 1)),
                slice(max(0, xs.min() - margin), min(limb.shape[1], xs.max() + margin + 1)))
    box = around(reach)
    yy, xx = np.mgrid[box]
    cy, cx = ys.mean(), xs.mean()
    toward = (xx - cx) * (pivot[0] - cx) + (yy - cy) * (pivot[1] - cy) > 0
    hidden = (ndimage.distance_transform_edt(~solid[box]) <= reach) & toward & stays[box]
    hidden &= picture[box][..., 3] == 255       # behind a soft pixel it would show at rest
    if not hidden.any():
        return None
    hidden |= solid[box] & ndimage.binary_dilation(stays[box], iterations=3)   # lapped, or a hairline shows
    deep = ndimage.binary_erosion(solid[box], iterations=max(2, int(round(0.01 * height))))
    known = deep if deep.any() else solid[box]                # the rim is no sample, nor is the body's paint
    colour = 0.6 * effects.inpaint(picture[box][..., :3].astype(np.float32), ~known)     # in shadow: a joint
    paint, outline = np.zeros_like(picture), np.zeros_like(picture)
    paint[box][hidden] = np.concatenate([np.clip(colour[hidden] + 0.5, 0, 255),
                                         np.full((int(hidden.sum()), 1), 255.0)], axis=1).astype(np.uint8)
    outline[around(travel)] = picture[around(travel)]
    return paint, outline


def _joint(picture, limb, stays, pivot, height):
    """What an arm traced along the body needs at its joint, or None: (under, outline, over, seam).

    over is the body's own paint about the pivot. It stays on top of the arm, which so turns in under
    the shoulder or the cuff. under is a round of the arm's paint, shaded, beneath everything (shown only
    inside outline), so that the arm leaves no notch as it turns. seam is the arm's own paint along the
    cut, which stays where it is while the arm has hardly turned: the outline does not follow the paint
    to the pixel, and the ragged edge would show."""
    yy, xx = np.ogrid[:limb.shape[0], :limb.shape[1]]
    away = np.hypot(xx - pivot[0], yy - pivot[1])
    cut = limb & ndimage.binary_dilation(stays, iterations=3) & (away < 0.12 * height)
    if not cut.any():
        return None
    radius = float(np.clip(np.percentile(away[cut], 95), 0.015 * height, 0.06 * height))
    whole = picture[..., 3] == 255                  # over or under softer paint it would show at rest
    share = np.clip((radius - away) / 2.0 + 0.5, 0, 1)
    over = np.where((stays & whole & (share > 0))[..., None], picture, 0).astype(np.uint8)
    over[..., 3] = np.round(share * over[..., 3])
    round_ = (away <= radius) & whole
    own = round_ & limb
    if not own.any() or not over[..., 3].any():
        return None
    ys, xs = np.nonzero(round_)
    travel = int(round(0.12 * height))
    around = (slice(max(0, ys.min() - travel), ys.max() + travel + 1),
              slice(max(0, xs.min() - travel), xs.max() + travel + 1))
    inner = ndimage.binary_erosion(limb[around], iterations=max(1, int(0.008 * height)))   # not its edge
    clean = own[around] & inner if (own[around] & inner).any() else own[around]
    colour = 0.9 * effects.inpaint(picture[around][..., :3].astype(np.float32), ~clean)
    under, outline = np.zeros_like(picture), np.zeros_like(picture)
    colour *= (1.0 - 0.35 * np.clip((away[around] / radius - 0.55) / 0.45, 0, 1))[..., None]   # turned from the light
    soft = np.clip(radius - away, 0, 1.6)[around] / 1.6
    patch = whole[around] & (soft > 0)
    under[around][patch] = np.concatenate([np.clip(colour[patch] + 0.5, 0, 255),
                                           np.round(255 * soft[patch])[:, None]], axis=1).astype(np.uint8)
    outline[around] = picture[around]
    band = max(3.0, 0.012 * height)
    share = np.clip(2.0 - 2.0 * ndimage.distance_transform_edt(~stays) / band, 0, 1) * (away < 0.12 * height + band)
    seam = np.where((limb & whole & (share > 0))[..., None], picture, 0).astype(np.uint8)
    seam[..., 3] = np.round(share * seam[..., 3])
    return under, outline, over, seam


def _flaps(picture, mask, stays, pivot, height):
    """The body's own paint that the arm's outline took along at the joint: the edge of a lapel or of
    a strap. Turned with the arm it would be a dark scrap lying on the arm."""
    yy, xx = np.ogrid[:mask.shape[0], :mask.shape[1]]
    away = np.hypot(xx - pivot[0], yy - pivot[1])
    by = ndimage.binary_dilation(stays, iterations=max(2, int(0.008 * height)))
    out = mask & by & (away < 0.1 * height)
    deeper = mask & ~by & (away < 0.15 * height)
    if not (out.any() and deeper.any()):
        return np.zeros_like(mask)
    colour = held._lab(picture[..., :3])
    body, arm = (held._palette(colour[where], 0.02) for where in (stays & (away < 0.1 * height), deeper))
    at = colour[out]
    out[out] = (held._close(at, body, 12) | (at[:, 0] < 30)) & ~held._close(at, arm, 16)     # or a dark line
    return out


def _within(placed, outline):
    """A placed patch kept only where another placed patch is painted."""
    (patch, rows, cols), (mask, mask_rows, mask_cols) = placed, outline
    r0, r1 = max(rows.start, mask_rows.start), min(rows.stop, mask_rows.stop)
    c0, c1 = max(cols.start, mask_cols.start), min(cols.stop, mask_cols.stop)
    if r1 <= r0 or c1 <= c0:
        return patch[:0], slice(0, 0), slice(0, 0)
    patch = patch[r0 - rows.start:r1 - rows.start, c0 - cols.start:c1 - cols.start]
    mask = mask[r0 - mask_rows.start:r1 - mask_rows.start, c0 - mask_cols.start:c1 - mask_cols.start]
    return patch * mask[..., 3:4], slice(r0, r1), slice(c0, c1)


def _rim(mask, alpha, margin):
    """The soft edge of an item that its outline ran just inside: it goes with the item."""
    soft = (alpha > 0) & (alpha < 250) & ~mask
    item, body = (alpha >= 250) & mask, (alpha >= 250) & ~mask
    if not (soft.any() and item.any() and body.any()):
        return np.zeros_like(mask)
    near = ndimage.distance_transform_edt(~item)
    return soft & (near <= margin + 3) & (near < ndimage.distance_transform_edt(~body))


def _with_strays(painted, polygons):
    """Hand every loose end to the part it hangs from.

    A curl, a horn or a fingertip that the polygon missed is painted, is claimed
    by no part and reaches the rest of the figure only through one part. Left to
    the body it would stay behind while that part swings.
    """
    if not polygons:
        return polygons
    own = [m > 0.5 for m in polygons]
    loose = painted & ~np.logical_or.reduce(own)
    labels, n = ndimage.label(loose, structure=np.ones((3, 3)))
    if n < 2:
        return polygons
    sizes = np.bincount(labels.ravel(), minlength=n + 1)
    sizes[0] = 0
    body = int(sizes.argmax())
    out = [m.copy() for m in polygons]
    areas = [int((o & painted).sum()) for o in own]
    for i, box in enumerate(ndimage.find_objects(labels), 1):
        if i == body or box is None:
            continue
        near = tuple(slice(max(0, s.start - 3), s.stop + 3) for s in box)
        piece = labels[near] == i
        ring = ndimage.binary_dilation(piece, iterations=2) & painted[near]
        touch = [int((ring & o[near]).sum()) for o in own]
        best = int(np.argmax(touch))
        if touch[best] and sizes[i] < 0.35 * areas[best]:
            out[best][near][piece] = 1.0
    return out


def _shift(rig, dx, dy):
    """The rig with every coordinate moved (used to work inside a crop)."""
    def p(q):
        return [q[0] - dx, q[1] - dy]
    out = dict(rig)
    out["anchor"] = p(rig["anchor"])
    out["parts"] = [{**part, "pivot": p(part["pivot"]),
                     **({"polygon": [p(q) for q in part["polygon"]]} if part.get("polygon") else {})}
                    for part in rig["parts"]]
    out["eyes"] = [{**e, "center": p(e["center"])} for e in rig["eyes"]]
    out["glows"] = [{**g, "center": p(g["center"])} for g in rig["glows"]]
    out["fx"] = [{**f, "polygon": [p(q) for q in f["polygon"]]} for f in rig["fx"]]
    if isinstance(rig.get("sparkles"), list):
        out["sparkles"] = [[x - dx, y - dy, r] for x, y, r in rig["sparkles"]]
    return out


def _cutting(rig, names):
    """The rig with these parts marked "cut"."""
    return {**rig, "parts": [{**p, "cut": True} if p["name"] in names else p for p in rig["parts"]]}


class Puppet:
    def __init__(self, figure, rig, shadow=None, cell=None):
        rig = rigs.validate(rig)
        H_img, W_img = figure.shape[:2]
        if list(rig["size"]) != [W_img, H_img]:
            raise rigs.RigError(f"the rig was made for a {rig['size'][0]}x{rig['size'][1]} picture, "
                                f"this one is {W_img}x{H_img}: propose a new rig or scale its numbers")
        self.picture_size = (W_img, H_img)
        shadow = shadow if shadow is not None and shadow[..., 3].any() else None
        self._made, self._variants = (figure, rig, shadow, cell), {}      # to build it again, arms lifted
        self._torn = None

        painted = figure[..., 3] > 0
        if shadow is not None:
            painted |= shadow[..., 3] > 0
        ys, xs = np.nonzero(painted)
        if not len(ys):
            raise rigs.RigError("the picture is empty: nothing is opaque")
        x0, y0 = max(0, xs.min() - 6), max(0, ys.min() - 6)
        x1, y1 = min(W_img, xs.max() + 7), min(H_img, ys.max() + 7)
        self.offset = (int(x0), int(y0))
        self.rig = _shift(rig, int(x0), int(y0))
        self.figure = figure[y0:y1, x0:x1]
        self.shadow = None if shadow is None else shadow[y0:y1, x0:x1]
        self.ground, self.prints = None, []                 # the floor shadow once things move
        if shadow is not None:
            self.ground = effects.open_shadow(self.shadow, self.figure[..., 3], 0.033 * float(rig["height"]))
        self.H = float(rig["height"])
        self.parts = {p["name"]: p for p in self.rig["parts"]}

        self.swing = self._arm_swing()
        self.spark = self._spark_spot()
        loose, self.sprites = effects.split_sparkles(self.figure, self.rig)
        across = np.nonzero(loose[..., 3] > 128)[1]            # its solid paint, left to right
        self.middle = (across.min() + across.max() + 1) / 2.0 if across.size else self.rig["anchor"][0]
        self.base, layers = self._cut_layers(loose)
        self.cut = self._boxed(layers)
        self.backings = {name: self._boxed([(name, paint), (name, outline)])
                         for name, (paint, outline) in self.backings.items()}
        self.loose = {name for name, _, _ in self.cut}             # parts on layers of their own
        self.caps, self.skirts = {}, {}
        for name, layer, corner in self.cut:
            if name in self.shoulders:                  # traced along the body: that stays on top
                over, seam = self.shoulders[name]
                [(_, cap, at)] = self._boxed([(name, over)])
                self.caps[name] = (cap, at)
                if seam[..., 3].any():
                    [(_, skirt, at)] = self._boxed([(name, seam)])
                    self.skirts[name] = (skirt, at)
            elif self.parts[name]["role"] in ("arm", "foot") and self.parts[name]["z"] >= 0:
                cap, skirt = self._cap(name, layer, corner)
                self.caps[name] = (cap, corner)
                if skirt[..., 3].any():
                    self.skirts[name] = (skirt, corner)

        h, w = self.base.shape[:2]
        self.verts, self.tris = warp.grid(w, h, cell or max(2.0, self.H / 60.0))
        self.mesh_names, self.weights = self._weights()
        alpha = self.base[..., 3] / 255.0
        self.tris = self.tris[warp.painted_triangles(self.verts, self.tris, alpha)]
        part_z = np.array([self.parts[n]["z"] for n in self.mesh_names], float)
        owner = self.weights[self.tris].mean(axis=1).argmax(axis=1)
        order = np.argsort(np.argsort(part_z, kind="stable"), kind="stable")
        self.rank = order[owner]

        self.glow_owner = [self._owner(g["center"]) for g in self.rig["glows"]]
        self.sprite_owner = [self._owner(s["center"]) for s in self.sprites]
        self.sprite_source = [warp.Source(matte.premultiplied(s["rgba"])) for s in self.sprites]
        if self.ground is not None:
            self.prints = self._contacts()
        self._cache = {}

    # -------------------------------------------------------------- building

    def _contacts(self):
        """What the ground layer leaves out of the painted shadow, the dark contact under things,
        one piece for each foot it lies by (the rest goes with the whole figure):
        [(owner, pixels, top-left corner, sole point)]. Each travels with its owner and fades as it
        lifts."""
        painted, broad = self.shadow.astype(np.float32) / 255.0, self.ground[..., 3] / 255.0
        alpha = np.clip((painted[..., 3] - broad) / np.maximum(1.0 - broad, 1e-3), 0, 1)
        alpha[alpha < 2 / 255] = 0
        if not alpha.any():
            return []
        solid = self.figure[..., 3] > 128
        feet = [(p["name"], (effects.polygon_mask(solid.shape, p["polygon"]) > 0.5) & solid)
                for p in self.rig["parts"] if p["role"] == "foot" and p.get("polygon")]
        feet = [(name, mask) for name, mask in feet if mask.any()]
        owner = np.full(solid.shape, -1)
        if feet:
            away = np.stack([ndimage.distance_transform_edt(~mask) for _, mask in feet])
            owner = np.where(away.min(axis=0) < 0.07 * self.H, away.argmin(axis=0), -1)
        held = np.zeros(solid.shape, bool)      # what hugs the outline of a held thing is that thing's own
        for name, layer, (x, y) in self.cut:    # rim, not floor: left behind, it would draw the thing again
            if self.parts[name].get("holds"):
                held[y:y + layer.shape[0], x:x + layer.shape[1]] |= layer[..., 3] > 0
        if held.any():
            alpha[(owner < 0) & ndimage.binary_dilation(held, iterations=max(1, int(0.04 * self.H)))] = 0
        out, under = [], 0.025 * self.H
        for index, (name, mask) in enumerate(feet + [("root", solid)]):
            share = np.where(owner == (index if name != "root" else -1), alpha, 0)
            if not share.any() or not mask.any():
                continue
            # the floor under the sole was never painted: the dark around it runs on underneath
            away, (iy, ix) = ndimage.distance_transform_edt(share < 8 / 255, return_indices=True)
            hidden = ndimage.binary_dilation(mask, iterations=3) & (self.figure[..., 3] > 0) & (away < under)
            share[hidden] = np.maximum(share[hidden], share[iy[hidden], ix[hidden]] * (1 - away[hidden] / under) ** 0.3)
            ys, xs = np.nonzero(share)
            box = (slice(max(0, ys.min() - 2), ys.max() + 3), slice(max(0, xs.min() - 2), xs.max() + 3))
            pixels = np.dstack([self.shadow[box][..., :3], np.round(255 * share[box]).astype(np.uint8)])
            rows, cols = np.nonzero(mask)
            sole = (float(cols[rows >= rows.max() - 2].mean()), float(rows.max()))
            out.append((name, pixels, (box[1].start, box[0].start), sole))
        return out

    def for_clip(self, clip):
        """The puppet that draws this clip. An arm the clip swings far comes off the sheet, onto a
        layer of its own with the body filled in behind it: bent with the sheet it would tear the
        paint. An arm the rig gives a "cut" or "swing" about is left as the rig says.

        If any arm would break something in two, none is lifted: a second hand may hold
        the other end of the same thing."""
        names = tuple(n for n in motion.far_swings(clip, self.rig)      # unless the rig already says
                      if not {"cut", "swing"} & set(self.parts[n]) and self.parts[n].get("polygon"))
        if not names or self.torn_arms():
            return self
        if names not in self._variants:
            self._variants[names] = self._rebuild(set(names))
        return self._variants[names]

    def _sheet(self):
        """Where the paint is that bends as one piece."""
        return self.figure[..., 3] > 128

    def torn_arms(self):
        """The arms whose outline runs through a blade, a sleeve or a flame, so that moving it off
        would leave a second piece loose. Arms the rig gives a "cut" or "swing" about are not asked."""
        if self._torn is None:
            whole = self._whole()
            self._torn = [p["name"] for p in self.rig["parts"]
                          if p["role"] == "arm" and p.get("polygon") and not {"cut", "swing"} & set(p)
                          and self._tears(whole, p["name"])]
        return self._torn

    def kept_arms(self):
        """The arms the rig keeps still ("swing": 0, as the guess does beside a traced arm) that hold
        something too, their outlines running through it: a clip that would move one says so."""
        if not any(p.get("holds") for p in self.rig["parts"]):
            return []
        whole = self._whole()
        return [p["name"] for p in self.rig["parts"]
                if p["role"] == "arm" and p.get("polygon") and p.get("swing") == 0 and not {"cut", "holds"} & set(p)
                and self._tears(whole, p["name"])]

    def _whole(self):
        """The main piece of the sheet: specks were loose already."""
        labels, _ = ndimage.label(self._sheet(), structure=np.ones((3, 3)))
        return labels == np.bincount(labels.ravel())[1:].argmax() + 1

    def _tears(self, whole, name):
        own, other = np.zeros(whole.shape, bool), np.zeros(whole.shape, bool)
        for part in self.rig["parts"]:
            if part.get("polygon"):
                if part["name"] == name or part["parent"] == name and part["role"] == "item":
                    own |= effects.polygon_mask(whole.shape, part["polygon"]) > 0.5
                elif part.get("cut", part["role"] == "item"):          # on a layer of its own anyway
                    other |= effects.polygon_mask(whole.shape, part["polygon"]) > 0.5
        for side in (whole & ~own, whole & own):        # what would stay behind, and what would come off
            pieces, _ = ndimage.label(side, structure=np.ones((3, 3)))
            sizes = np.sort(np.bincount(pieces[~other].ravel(), minlength=pieces.max() + 1)[1:])
            if len(sizes) > 1 and sizes[-2] > (0.03 * self.H) ** 2:     # a second piece, not a crumb
                return True
        return False

    def _rebuild(self, lifted):
        figure, rig, shadow, cell = self._made
        return Puppet(figure, _cutting(rig, lifted), shadow, cell)

    def _arm_swing(self):
        """How much of a clip's arm movement each arm takes.

        An arm that stands clear of the figure can swing all the way. One lying
        across the body is part of the same sheet of paint, and a big swing drags
        the body out with it, so it gets less. "swing" in the rig overrides this.
        """
        painted = self.figure[..., 3] > 40
        shape = painted.shape
        out = {}
        for part in self.rig["parts"]:
            if part["role"] != "arm" or not part.get("polygon"):
                continue
            if "swing" in part or part.get("cut"):
                out[part["name"]] = float(part.get("swing", 1.0))
                continue
            own = effects.polygon_mask(shape, part["polygon"]) > 0.5
            for held in self.rig["parts"]:
                if held["parent"] == part["name"] and held.get("polygon"):
                    own |= effects.polygon_mask(shape, held["polygon"]) > 0.5
            limb = own & painted
            yy, xx = np.nonzero(limb)
            free = 1.0
            if yy.size:
                px, py = part["pivot"]
                ry, rx = np.nonzero(ndimage.binary_dilation(limb, iterations=3) & ~own)
                away = np.hypot(rx - px, ry - py) > 0.4 * np.hypot(xx - px, yy - py).max()
                if away.any():
                    free = 1.0 - painted[ry[away], rx[away]].mean()
            out[part["name"]] = float(np.clip(0.3 + 1.2 * free, 0.3, 1.0))
        return out

    def _spark_spot(self):
        """Where a spell's stars start when nothing glows: the tip of what is held, else a hand."""
        parts = [p for p in self.rig["parts"] if p.get("polygon")]
        side = motion.Pose(self.rig).casting_side()
        arms = [p for p in parts if p["role"] == "arm" and p["side"] in side]
        names = {p["name"] for p in arms}
        items = [p for p in parts if p["role"] == "item"]
        for part in [p for p in items if p["parent"] in names] + items + arms:
            px, py = part["pivot"]
            far = [np.hypot(x - px, y - py) for x, y in part["polygon"]]
            tips = [q for q, d in zip(part["polygon"], far) if d >= 0.7 * max(far)]
            return part["name"], min(tips, key=lambda q: q[1])          # the far end that points up most
        return None

    def _cut_layers(self, figure):
        """Lift held items (or any part marked "cut") off, and fill in what was behind."""
        base = figure.copy()
        layers, self.backings, self.shoulders = [], {}, {}
        wanted = [p for p in self.rig["parts"] if p.get("cut", p["role"] == "item") and p.get("polygon")]
        margin = max(1, int(round(0.006 * self.H)))           # take the item's own outline along
        # the painting's soft fringe has only backdrop behind it, and laid over itself it turns more solid
        clear = ndimage.binary_dilation(figure[..., 3] == 0, np.ones((3, 3)), iterations=3)
        fringe = clear & (figure[..., 3] < 255)
        for part in sorted(wanted, key=lambda p: -p["z"]):
            inked = base[..., 3] > 0
            drawn = effects.polygon_mask(base.shape[:2], part["polygon"]) > 0.5
            mask = ndimage.binary_dilation(drawn, iterations=margin) & inked
            if part["role"] == "arm" and part.get("holds"):    # the margin takes its own soft edge, no one else's
                mask &= drawn | ndimage.binary_dilation(drawn & (base[..., 3] > 128), iterations=2)
                mask &= ~_flaps(base, mask, (base[..., 3] >= 250) & ~mask, part["pivot"], self.H)
            if part["z"] < 0:       # behind the body, so the seam between them is the body's edge, not its own
                mask &= drawn | ndimage.binary_dilation(~inked, iterations=margin + 1)
            if not mask.any():
                continue
            mask |= _stranded(inked, mask, margin)
            mask &= ~_returned(mask, inked)
            mask |= _rim(mask, base[..., 3], margin)
            if part["role"] in ("arm", "foot"):
                grazed = _slivers(mask, base[..., 3], part["pivot"], self.H)
                beside = ndimage.binary_dilation(inked & ~mask, iterations=2)       # no crumbs in mid air
                mask &= ~ndimage.binary_propagation(grazed & beside, mask=grazed)
            specks = np.zeros_like(mask)        # go back to the body after the cut, so they tint no fill
            if part["role"] == "arm" and part.get("holds"):
                specks = _specks(mask, base[..., 3], part["pivot"], self.H)
            layer = np.where((mask & ~specks)[..., None], base, 0).astype(np.uint8)
            stays = (base[..., 3] >= 250) & ~mask
            if part["role"] == "foot" and part["z"] < 0:
                backing = _backing(base, mask, stays, part["pivot"], self.H)
                if backing is not None:
                    self.backings[part["name"]] = backing
            if part["role"] == "arm" and part.get("holds") and part["z"] >= 0:
                joint = _joint(base, mask, stays, part["pivot"], self.H)
                if joint is not None:
                    self.backings[part["name"]] = joint[:2]
                    self.shoulders[part["name"]] = joint[2:]
            reach = max(3, int(0.035 * self.H))
            if part["role"] in ("arm", "foot"):
                cover = _closed_round(stays, 2 * reach)    # wider than an item: round its edge, not steps
            else:
                cover = ndimage.binary_closing(np.pad(stays, reach),
                                               iterations=reach)[reach:-reach, reach:-reach].astype(np.float32)
            behind = mask & (cover > 0) & (base[..., 3] >= 250) & ~fringe
            if part["z"] < 0:
                behind[:] = False          # drawn under the body: a fill would hide it at rest
            colour = effects.inpaint(base[..., :3].astype(np.float32), mask, known=stays)
            # at the grip the two layers overlap a little, or a hairline opens between hand and hilt
            gx, gy = part["pivot"]
            yy, xx = np.ogrid[:base.shape[0], :base.shape[1]]
            lap = mask & ndimage.binary_dilation(stays, iterations=2) & (base[..., 3] >= 250) & ~fringe \
                & (np.hypot(xx - gx, yy - gy) < 0.12 * self.H) & (part["z"] >= 0)
            kept = base[lap | specks].copy()
            base[mask] = 0
            base[behind] = np.concatenate([np.clip(colour[behind] + 0.5, 0, 255),
                                           np.round(255 * cover[behind])[:, None]], axis=1).astype(np.uint8)
            base[lap | specks] = kept
            layers.append((part["name"], layer))
        layers.reverse()                   # pasting order: behind ones nearest first, then front ones upwards
        under = [x for x in layers if self.parts[x[0]]["z"] < 0]
        return base, under[::-1] + [x for x in layers if self.parts[x[0]]["z"] >= 0]

    def _cap(self, name, layer, corner):
        """The round of a lifted limb about its joint, as (cap, skirt). The cap stays with the body and
        is drawn over the limb, so turning the limb shows no flat cut end. The skirt is the rest of the
        round: it covers the cut while the limb is near rest and fades as it turns away. At rest both
        repeat what is under them."""
        ys, xs = np.nonzero(layer[..., 3] > 128)
        px, py = self.parts[name]["pivot"][0] - corner[0], self.parts[name]["pivot"][1] - corner[1]
        far = np.hypot(xs - px, ys - py)
        hand = far >= 0.75 * far.max(initial=1.0)
        along = (xs - px) * (xs[hand].mean() - px) + (ys - py) * (ys[hand].mean() - py)
        back = far[along < 0]                    # the joint's own round: what lies behind it, seen from the hand
        reach = np.percentile(back, 98) + 2 if back.size else 0.0
        reach = np.clip(reach, 0.015 * self.H, 0.07 * self.H)
        yy, xx = np.mgrid[:layer.shape[0], :layer.shape[1]]
        away = np.hypot(xx - px, yy - py)
        share = np.clip((reach - away) / 2.0 + 0.5, 0, 1)
        solid = (layer[..., 3] == 255) & (share > 0)    # only over solid paint of its own
        keep = self._on_body(name, solid, corner)
        cap, skirt = layer.copy(), layer.copy()
        cap[..., 3] = np.where(keep, np.round(255 * share), 0)
        skirt[..., 3] = np.where(solid & ~keep, np.round(255 * share), 0)
        return cap, skirt

    def _on_body(self, name, keep, corner):
        """A shoulder under a sleeve has its pivot on the body: there the round stays on the body, or it
        is left behind as a knob when the limb goes, and thin scraps of it lie over the turned limb as
        threads. A pivot off the body is a ball or knuckle of its own, whose whole round stays."""
        x, y = (int(round(v)) for v in self.parts[name]["pivot"])
        solid = self.base[..., 3] > 127
        x, y = min(max(x, 0), solid.shape[1] - 1), min(max(y, 0), solid.shape[0] - 1)
        ring = max(2, int(round(0.009 * self.H)))
        if not solid.any() or ndimage.distance_transform_edt(~solid)[y, x] > 0.006 * self.H:
            return keep
        body = np.zeros_like(keep)
        under = solid[int(corner[1]):int(corner[1]) + keep.shape[0], int(corner[0]):int(corner[0]) + keep.shape[1]]
        body[:under.shape[0], :under.shape[1]] = under
        yy, xx = np.mgrid[-ring:ring + 1, -ring:ring + 1]
        return ndimage.binary_opening(np.pad(keep & body, ring), structure=(xx * xx + yy * yy) <= ring * ring)[
            ring:-ring, ring:-ring]

    def _boxed(self, layers):
        """Each cut layer trimmed to its own box: (name, pixels, top-left corner)."""
        out = []
        reach = int(0.05 * self.H) + 4
        for name, layer in layers:
            ys, xs = np.nonzero(layer[..., 3])
            x0, y0 = max(0, int(xs.min()) - reach), max(0, int(ys.min()) - reach)
            out.append((name, layer[y0:ys.max() + reach, x0:xs.max() + reach].copy(), (x0, y0)))
        return out

    def _weights(self):
        """How much each mesh corner follows each part (items on their own layer excluded)."""
        cut_names = {name for name, _, _ in self.cut}
        parts = [p for p in self.rig["parts"] if p["name"] not in cut_names and p["role"] != "body"]
        parts.sort(key=lambda p: (CLAIM.index(p["role"]), -p["z"]))
        body = next(p for p in self.rig["parts"] if p["role"] == "body")
        h, w = self.base.shape[:2]
        left = np.ones((h, w), np.float32)
        names, columns = [], []
        coords = [self.verts[:, 1] - 0.5, self.verts[:, 0] - 0.5]
        grips = [(self.parts[n]["parent"], self.parts[n]["pivot"]) for n, _, _ in self.cut]
        yy, xx = np.ogrid[:h, :w]
        # The soft edge of a part is for where it joins other paint. Where it ends against empty
        # space it must move as one piece, or its outline is left behind and drawn out into shards.
        painted = self.base[..., 3] > 40
        paint = painted.astype(np.float32)
        nearest = None
        if painted.any() and not painted.all():
            nearest = tuple(ndimage.distance_transform_edt(~painted, return_distances=False, return_indices=True))
        polygons = [effects.polygon_mask((h, w), p["polygon"], supersample=3) for p in parts]
        polygons = _with_strays(painted, polygons)
        claimed = sum((m > 0.5).astype(np.uint8) for m in polygons) if parts else 0
        grow = max(1, int(round(0.012 * self.H)))
        for part, polygon in zip(parts, polygons):
            own = polygon > 0.5
            free = painted & ((claimed - own) == 0)          # paint no other part has asked for
            mask = np.maximum(polygon, ndimage.binary_dilation(own, iterations=grow, mask=free))
            sigma = max(0.6, part["feather"] * self.H)
            mask = (ndimage.gaussian_filter(mask * paint, sigma)
                    / np.maximum(ndimage.gaussian_filter(paint, sigma), 1e-6)).astype(np.float32)
            if nearest is not None:
                mask = mask[nearest]                          # empty corners follow the nearest paint
            mask = np.clip(mask, 0.0, 1.0)
            for holder, (gx, gy) in grips:          # beside its grip an arm turns fully, as the item does
                if holder == part["name"]:
                    near = np.clip((0.2 * self.H - np.hypot(xx - gx, yy - gy)) / (0.12 * self.H), 0, 1)
                    mask = np.maximum(mask, (np.clip(3.0 * mask, 0, 1) * near).astype(np.float32))
            share = mask * left
            left -= share
            names.append(part["name"])
            columns.append(ndimage.map_coordinates(share, coords, order=1, mode="nearest"))
        names.append(body["name"])
        columns.append(ndimage.map_coordinates(left, coords, order=1, mode="nearest"))
        weights = np.clip(np.stack(columns, axis=1), 0, None)
        return names, weights / np.maximum(weights.sum(axis=1, keepdims=True), 1e-6)

    def _owner(self, point):
        """The part a spot of the picture travels with."""
        x, y = point
        for name, layer, (ox, oy) in self.cut:
            yy, xx = int(y) - oy, int(x) - ox
            if 0 <= yy < layer.shape[0] and 0 <= xx < layer.shape[1] and layer[yy, xx, 3] > 0:
                return name
        best = np.argmin(((self.verts - (x, y)) ** 2).sum(axis=1))
        return self.mesh_names[int(self.weights[best].argmax())]

    # -------------------------------------------------------------- posing

    def _local(self, pivot, move):
        px, py = pivot
        return (warp.translate(px + move.dx * self.H, py + move.dy * self.H) @ warp.rotate(move.angle)
                @ warp.shear(move.shear) @ warp.scale(move.sx, move.sy) @ warp.translate(-px, -py))

    def transforms(self, pose):
        """Picture-to-picture matrix of every part for this pose."""
        ax, ay = self.rig["anchor"]
        root = self._local((self.middle if pose.about_middle else ax, ay), pose.root)
        chain = {}

        def get(name):
            if name not in chain:
                part = self.parts[name]
                above = np.eye(3) if part["parent"] == "root" else get(part["parent"])
                move = pose.parts[name]
                if name in self.swing:
                    turn = move.angle * self.swing[name]
                    far = pose.clip in motion.CLIPS and motion.CLIPS[pose.clip].far
                    if far and name not in self.loose:              # bent with the sheet, more would tear it
                        turn = max(-50.0, min(50.0, turn))
                    move = replace(move, angle=turn)
                    if self.torn_arms() and name not in self.loose:
                        move = motion.Move()                        # even a few degrees would bend the blade
                chain[name] = above @ self._local(part["pivot"], move)
            return chain[name]

        world = {name: root @ get(name) for name in self.parts}
        world["root"] = root
        return world

    def _source(self, key, rgba, t, eyes, corner=(0, 0)):
        """A sampler for a layer, redrawn only when its eyes or flames change."""
        fx = self.rig["fx"]
        if corner != (0, 0):
            fx = [{**f, "polygon": [[x - corner[0], y - corner[1]] for x, y in f["polygon"]]} for f in fx]
        moving = bool(fx) and t % 1.0 != 0.0 and key != "shadow"
        state = (key, eyes if key == "base" else None, round(t, 4) if moving else None)

        def redraw():
            picture = rgba
            if key == "base" and eyes is not None:
                picture = effects.blink(picture, self.rig["eyes"], *eyes)
            return effects.living(picture, fx, t, self.H) if moving else picture
        return self._cached(state, redraw)

    def _cached(self, state, redraw):
        """The sampler for a state. Only a few are kept: each holds some 36 bytes a pixel."""
        source = self._cache.pop(state, None)
        if source is None:
            while len(self._cache) >= max(8, len(self.cut) + len(self.caps) + len(self.skirts) + 2 * len(self.backings) + len(self.prints) + 3):
                self._cache.pop(next(iter(self._cache)))
            source = warp.Source(matte.premultiplied(redraw()))
        self._cache[state] = source                 # most recently used last
        return source

    # -------------------------------------------------------------- drawing

    def render(self, pose, t, pad, scale=1.0, glow=True, sparkles=True, particles=True, shadow="auto", onto=None):
        """One frame on a padded canvas (premultiplied float). pad: (left, top, right, bottom).

        onto=(matrix, (rows, cols)) draws instead through that view of the puppet's own pixels onto a
        canvas of that size (pad is not used; scale is then only the size of glows, stars and shadow).
        """
        h, w = self.base.shape[:2]
        if onto is None:
            left, top, right, bottom = pad
            shape = (int(round((h + top + bottom) * scale)), int(round((w + left + right) * scale)))
            view = warp.scale(scale) @ warp.translate(left, top)
        else:
            view, shape = onto
        world = self.transforms(pose)

        eyes = None
        if self.rig["eyes"] and (pose.eyes < 0.985 or abs(pose.eye_scale - 1) > 0.005):
            eyes = (round(pose.eyes, 2), pose.mood, round(pose.eye_scale, 2))
        source = self._source("base", self.base, t, eyes)

        moved = np.zeros_like(self.verts)
        for i, name in enumerate(self.mesh_names):
            moved += self.weights[:, i:i + 1] * warp.apply(world[name], self.verts)
        dst = warp.apply(view, moved)
        map_x, map_y = warp.rasterize(dst, self.verts, self.tris, shape, self.rank, source.alpha)
        canvas = source.sample(map_x, map_y)
        if particles and pose.trail and pose.clip:
            self._trail(canvas, pose, t, view, scale)

        for name, layer, corner in self.cut:
            placed = warp.place(self._source(name, layer, t, None, corner),
                                view @ world[name] @ warp.translate(*corner), shape)
            warp.paste(canvas, placed, behind=self.parts[name]["z"] < 0)
            if name in self.caps:
                cap, corner = self.caps[name]
                above = self.parts[name]["parent"]
                sheet = self._source("cap " + name, cap, t, None, corner)
                if name in self.shoulders:          # it is part of the sheet, and bends as the sheet does
                    placed = warp.draped(sheet, map_x - corner[0], map_y - corner[1])
                else:
                    placed = warp.place(sheet, view @ world[above] @ warp.translate(*corner), shape)
                warp.paste(canvas, placed)
                if name in self.skirts:
                    skirt, corner = self.skirts[name]
                    turn = np.linalg.inv(world[above]) @ world[name]
                    left = (SKIRT[1] - abs(math.atan2(turn[1, 0], turn[0, 0]))) / (SKIRT[1] - SKIRT[0])
                    if left > 0:
                        sheet = self._source("skirt " + name, skirt, t, None, corner)
                        if name in self.shoulders:
                            placed = warp.draped(sheet, map_x - corner[0], map_y - corner[1])
                        else:
                            placed = warp.place(sheet, view @ world[above] @ warp.translate(*corner), shape)
                        warp.paste(canvas, placed, min(left, 1.0))

        for name, ((_, paint, corner), (_, outline, edge)) in self.backings.items():   # beneath all: gaps only
            placed = warp.place(self._source("backing " + name, paint, t, None, corner),
                                view @ world[name] @ warp.translate(*corner), shape)
            inside = warp.place(self._source("outline " + name, outline, 0.0, None, edge),
                                view @ world[self.parts[name]["parent"]] @ warp.translate(*edge), shape)
            warp.paste(canvas, _within(placed, inside), behind=True)

        if glow:
            for g, owner in zip(self.rig["glows"], self.glow_owner):
                center = warp.apply(view @ world[owner], np.array([g["center"]], float))[0]
                effects.add_glow(canvas, center, g["radius"] * scale, g["color"], pose.glow, g.get("spill", 1.0))

        for i, (sprite, owner) in enumerate(zip(self.sprites, self.sprite_owner)):
            dx, dy, alpha = effects.sprite_motion(i, t, self.H) if sparkles else (0.0, 0.0, 1.0)
            center = np.array([sprite["center"]], float)
            ride = warp.apply(world[owner], center)[0] - center[0]
            matrix = view @ warp.translate(ride[0] + dx, ride[1] + dy) @ warp.translate(*sprite["origin"])
            warp.paste(canvas, warp.place(self.sprite_source[i], matrix, shape), alpha)

        if particles:
            self._particles(canvas, pose, world, view, scale)

        if shadow:
            still = all(np.allclose(m, np.eye(3), atol=1e-4) for m in world.values())
            self._shadow(canvas, pose, view, scale, shadow, still, world)
        return canvas

    def _weapon(self):
        """(part, its far end, halfway there) of what a blow is struck with, in rig pixels."""
        side = motion.Pose(self.rig).casting_side()
        arms = [p for p in self.rig["parts"] if p["role"] == "arm" and p["side"] in side and p.get("polygon")]
        names = {p["name"] for p in arms}
        held = [p for p in self.rig["parts"] if p["parent"] in names and p["role"] == "item" and p.get("polygon")]
        for part in held + arms:
            px, py = part["pivot"]
            tip = max(part["polygon"], key=lambda q: math.hypot(q[0] - px, q[1] - py))
            return part["name"], tip, [px + 0.45 * (tip[0] - px), py + 0.45 * (tip[1] - py)]
        return None

    def _trail(self, canvas, pose, t, view, scale):
        """A soft sweep along the way the weapon's outer half has just come."""
        weapon = self._weapon()
        start, strength = pose.trail
        if weapon is None or strength <= 0.01 or t <= start:
            return
        name, tip, mid = weapon
        edge = []
        for when in np.linspace(start, t, 9):
            world = self.transforms(motion.pose(pose.clip, float(when), self.rig))
            edge.append(warp.apply(view @ world[name], np.array([tip, mid], float)))
        h, w = canvas.shape[:2]
        sweep = Image.new("L", (w * 2, h * 2), 0)
        draw = ImageDraw.Draw(sweep)
        for i, (a, b) in enumerate(zip(edge, edge[1:])):
            quad = [a[0], b[0], b[1], a[1]]
            draw.polygon([(float(x) * 2, float(y) * 2) for x, y in quad], fill=int(255 * ((i + 1) / 8.0) ** 1.6))
        alpha = np.asarray(sweep.resize((w, h), Image.BOX), np.float32) / 255.0
        ys, xs = np.nonzero(alpha > 0)
        if not ys.size:
            return
        pad = int(6 * scale) + 3
        box = (slice(max(0, ys.min() - pad), ys.max() + pad), slice(max(0, xs.min() - pad), xs.max() + pad))
        soft = ndimage.gaussian_filter(alpha[box], max(1.0, 0.004 * self.H * scale)) * 0.62 * strength
        glows = self.rig["glows"]
        tint = effects.hex_rgb(glows[0]["color"]) if glows else np.array([1.0, 0.93, 0.78], np.float32)
        tint = 0.45 * tint + 0.55
        sweep = np.dstack([soft[..., None] * tint[None, None, :], soft])
        canvas[box] = sweep + canvas[box] * (1.0 - sweep[..., 3:4])

    def _shadow(self, canvas, pose, view, scale, mode, still=False, world=None):
        """The picture's own floor shadow (or a soft ellipse) under everything."""
        high = min(1.0, max(0.0, pose.lift) / 0.35)
        ax, ay = self.rig["anchor"]
        if self.shadow is not None and mode in ("auto", "picture"):
            for i, (owner, pixels, corner, sole) in enumerate([] if still or world is None else self.prints):
                at = warp.apply(world[owner], np.array([sole], float))[0]
                fade = 1.0 - max(0.0, sole[1] - at[1]) / (0.045 * self.H)     # gone as it leaves the floor
                if fade > 0:
                    matrix = view @ warp.translate(at[0] - sole[0], 0) @ warp.translate(*corner)
                    placed = warp.place(self._source(f"print {i}", pixels, 0.0, None), matrix, canvas.shape[:2])
                    warp.paste(canvas, placed, min(1.0, fade), behind=True)
            k = 1 - 0.35 * high
            matrix = view @ warp.translate(ax, ay) @ warp.scale(k) @ warp.translate(-ax, -ay)
            key, layer = ("shadow", self.shadow) if still else ("ground", self.ground)
            placed = warp.place(self._source(key, layer, 0.0, None), matrix, canvas.shape[:2])
            warp.paste(canvas, placed, 1 - 0.55 * high, behind=True)
        elif mode in ("soft", True):
            center = warp.apply(view, np.array([[ax, ay]], float))[0]
            under = effects.shadow(canvas.shape[:2], center, 0.62 * self.H * scale, pose.lift)
            canvas[...] = warp.over(canvas, under)

    def _particles(self, canvas, pose, world, view, scale):
        if not pose.particles:
            return
        head = next((p["name"] for p in self.rig["parts"] if p["role"] == "head"), None) or \
            next(p["name"] for p in self.rig["parts"] if p["role"] == "body")
        top = warp.apply(view @ world[head], np.array([[self.rig["anchor"][0], self.rig["anchor"][1] - self.H]]))[0]
        glows = self.rig["glows"]
        colour = glows[0]["color"] if glows else "#ffd86a"
        if glows:
            spark = warp.apply(view @ world[self.glow_owner[0]], np.array([glows[0]["center"]], float))[0]
        elif self.spark:
            spark = warp.apply(view @ world[self.spark[0]], np.array([self.spark[1]], float))[0]
        else:
            spark = warp.apply(view @ world["root"], np.array([[self.rig["anchor"][0],
                                                               self.rig["anchor"][1] - 0.55 * self.H]]))[0]
        for p in pose.particles:
            base = spark if p.get("from") == "glow" else top
            at = (base[0] + p["dx"] * self.H * scale, base[1] + p["dy"] * self.H * scale)
            sprite = effects.particle_sprite(p["kind"], p["size"] * self.H * scale, p.get("angle", 0), colour)
            effects.stamp(canvas, sprite, at, p.get("alpha", 1.0))

    # -------------------------------------------------------------- clips

    def pad_for(self, clips):
        """Room around the picture for jumps, raised arms and particles, and more where what an arm
        holds swings further than that."""
        left, top, right, bottom = (int(share * self.H) for share in (0.55, 0.8, 0.55, 0.15))
        held = [p for p in self.rig["parts"] if p.get("holds") and p.get("polygon")]
        if held:                                                    # follow their outlines through the clips
            h, w = self.base.shape[:2]
            for clip in clips:
                for t in motion.times(clip):
                    world = self.transforms(motion.pose(clip, t, self.rig))
                    xs, ys = np.concatenate([warp.apply(world[p["name"]], np.array(p["polygon"], float))
                                             for p in held]).T
                    left, top = max(left, math.ceil(-xs.min())), max(top, math.ceil(-ys.min()))
                    right, bottom = max(right, math.ceil(xs.max() - w)), max(bottom, math.ceil(ys.max() - h))
        return left, top, right, bottom

    def animate(self, clip, frames=None, scale=1.0, **options):
        """Every frame of one clip, trimmed to a common size."""
        spec = motion.CLIPS.get(clip)
        if spec is None:
            raise ValueError(f"unknown clip {clip!r}; there are: {', '.join(motion.CLIPS)}")
        pup = self.for_clip(clip)
        if pup is not self:
            return pup.animate(clip, frames, scale, **options)
        pad = self.pad_for([clip])
        full = max(1.0, scale)          # sampling at points would alias: draw at full size, average down
        pieces, notes, stilled = [], [], False
        kept, missed = self.kept_arms(), False
        for t in motion.times(clip, frames):          # keep only what each frame painted
            pose = motion.pose(clip, t, self.rig)
            notes += [n for n in pose.notes if n not in notes]
            stilled = stilled or bool(self.torn_arms()) and any(
                name not in self.loose and abs(pose.parts[name].angle * swing) > 8.0
                for name, swing in self.swing.items())
            missed = missed or any(abs(pose.parts[name].angle) > 8.0 for name in kept)
            frame = matte.straight(self.render(pose, t, pad, full, **options))
            ys, xs = np.nonzero(frame[..., 3])
            box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) if ys.size else None
            pieces.append((box, frame[box[1]:box[3], box[0]:box[2]].copy() if box else None))
        boxes = np.array([box for box, _ in pieces if box])      # an edge-on spin frame may be empty
        x0, y0 = np.maximum(boxes[:, :2].min(axis=0) - 2, 0)
        x1, y1 = np.minimum(boxes[:, 2:].max(axis=0) + 2, frame.shape[1::-1])
        drawn = []
        for box, piece in pieces:
            drawn.append(np.zeros((y1 - y0, x1 - x0, 4), np.uint8))
            if box:
                drawn[-1][box[1] - y0:box[3] - y0, box[0] - x0:box[2] - x0] = piece
        if scale < full:
            size = (max(1, int(round((x1 - x0) * scale))), max(1, int(round((y1 - y0) * scale))))
            drawn = [matte.resize(f, size) for f in drawn]
        if stilled:
            notes.append(f"{clip}: the arms are held still, because moving {' and '.join(self.torn_arms())} "
                         f"would break something in two. For a thing held in one hand, `rig --held --force` may trace it "
                         f"(it replaces the rig); or draw that outline round all the arm holds and add \"cut\": true and "
                         f"\"holds\": true. With two hands on one thing, take the arm parts out")
        if missed:
            one = len(kept) == 1
            notes.append(f"{clip}: {' and '.join(kept)} {'is' if one else 'are'} held still, because moving "
                         f"{'it' if one else 'them'} would break something in two. To move an arm, draw its outline round "
                         f"all it holds, add \"cut\": true and \"holds\": true and take out \"swing\"")
        ax, ay = self.rig["anchor"]
        anchor = (round(float((ax + pad[0]) * full - x0) * scale / full, 2),
                  round(float((ay + pad[1]) * full - y0) * scale / full, 2))
        origin = (float(x0 / full - pad[0] + self.offset[0]), float(y0 / full - pad[1] + self.offset[1]))
        return Animation(clip, drawn, spec.fps, spec.loop, anchor, origin, scale, {"notes": notes} if notes else {})

    def rest(self):
        """The untouched pose at picture size: the check that nothing was repainted."""
        h, w = self.base.shape[:2]
        canvas = matte.straight(self.render(motion.pose("rest", 0.0, self.rig), 0.0, (0, 0, 0, 0),
                                            shadow=False, particles=False))
        out = np.zeros((self.picture_size[1], self.picture_size[0], 4), np.uint8)
        out[self.offset[1]:self.offset[1] + h, self.offset[0]:self.offset[0] + w] = canvas
        return out
