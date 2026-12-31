"""Props: one painted sheet with several objects, cut into clean game props that can move.

    chibi.py sheets cut <sheet.png>     one transparent PNG per object (and its floor shadow), an anchor
                                        where it touches the ground, props.json and a labelled preview.png
    chibi.py sheets check <folder>      cut off at the sheet edge, merged objects, too small, halo left over,
                                        backdrop left inside a prop
    chibi.py sheets fix <folder> <prop> clear a gap that stayed filled, or bring back paint that was cut away
    chibi.py sheets animate <folder>    bounce, float, sway, spin, pulse (a single prop.png works too)

The sheet is painted on flat white or flat magenta. A prop is made of the sheet's own pixels: nothing is
repainted. Loose bits (steam, sparks, a flame tip) stay with their object. A <prop>.rig.json beside a prop
adds glows and living flames; {"size": [w, h]} is already a whole rig.
"""

import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from . import export, matte, motion, rig as rigs
from .cli import clip_list, names as split_names, patch_sheet, point
from .puppet import Puppet

SOLID, FAINT = 128, 20          # alpha levels: the body of a thing, and anything painted at all
BIT_SHARE = 0.05                # a loose piece this small beside a large one belongs to it
GROUP_SIDE = 2000               # bigger sheets are shrunk to find the objects (each is then cut full size)
EIGHT = np.ones((3, 3))
MANIFEST = "props.json"
CLIPS = "bounce,float,sway,spin,pulse"
DARK = (38, 44, 66)


# ------------------------------------------------------------------ floor shadows matte cannot see

def darkening(rgb, field):
    """How bright each pixel is compared with the backdrop behind it (1: untouched)."""
    return (rgb * field).sum(axis=2) / np.maximum((field * field).sum(axis=2), 1.0)


def floor_shading(rgb, field, tau=4.0):
    """Soft darkening of the backdrop that keeps its hue: a floor shadow, on white or on a key colour.

    matte knows neutral shadows on a pale backdrop. On magenta, and on drawn art, it takes them for paint.
    Returns (all of it, the calm part of it: away from any painted edge).
    """
    field = field.astype(np.float32)
    k = darkening(rgb, field)
    shade = (np.abs(rgb - k[..., None] * field).max(axis=2) <= 10.0) & (k > 0.35) & (k < 1.0 - tau / 255.0)
    gy, gx = np.gradient(ndimage.gaussian_filter(np.clip(k, 0.0, 1.2), 0.8))
    labels, n = ndimage.label(shade & (np.hypot(gx, gy) * 255.0 <= 10.0), structure=EIGHT)
    # a shadow fades into the empty floor; the inside of a painted thing is walled off by its edge
    empty = np.abs(rgb - field).max(axis=2) <= tau
    reached = np.unique(labels[ndimage.binary_dilation(empty, iterations=2) & (labels > 0)])
    calm = np.isin(labels, reached) if n else np.zeros(shade.shape, bool)
    return ndimage.binary_dilation(calm, iterations=3, mask=shade), calm


# ------------------------------------------------------------------ which pixels are which object

def _join_bits(lab, gap):
    """Loose pieces join the large object by them: a spark or a drip from any side if it is tiny,
    steam and flame tips from above even when they are larger."""
    h, w = lab.shape
    most = 0.12 * max(h, w)
    look = int(math.ceil(gap if gap is not None else most)) + 1
    for _ in range(3):
        sizes = np.bincount(lab.ravel())
        sizes[0] = 0
        boxes = ndimage.find_objects(lab)
        moved = False
        for g in np.argsort(sizes, kind="stable"):
            if not sizes[g]:
                continue
            rows, cols = boxes[g - 1]
            top, left = max(0, rows.start - look), max(0, cols.start - look)
            window = lab[top:rows.stop + look, left:cols.stop + look]
            hosts = sizes >= sizes[g] / BIT_SHARE
            for j in np.unique(window):
                if j and sizes[j] >= 4 * sizes[g]:
                    hy, hx = boxes[j - 1]
                    over = rows.stop <= hy.start + 0.2 * (hy.stop - hy.start)
                    hosts[j] |= over and cols.start < hx.stop and cols.stop > hx.start
            others = hosts[window]
            if not others.any():
                continue
            dist, (iy, ix) = ndimage.distance_transform_edt(~others, return_indices=True)
            mine = window == g
            nearest = int(np.argmin(dist[mine]))
            host = window[iy[mine][nearest], ix[mine][nearest]]
            hy, hx = boxes[host - 1]
            reach = gap if gap is not None else min(most, 0.22 * max(hy.stop - hy.start, hx.stop - hx.start))
            if dist[mine][nearest] <= reach:
                window[mine] = host
                sizes[host] += sizes[g]
                sizes[g] = 0
                moved = True
        if not moved:
            break
    return lab


def group_objects(alpha, gap=None, speck=12):
    """(labels of the painted pixels, one number per object; how many specks were left out).

    Pieces closer than `gap` pixels are one object. Without a gap: pieces that all but touch, plus
    small bits near a much larger thing.
    """
    h, w = alpha.shape
    solid = alpha > SOLID
    painted = alpha > FAINT
    blobs, m = ndimage.label(solid, structure=EIGHT)
    pieces, _ = ndimage.label(painted, structure=EIGHT)
    soft = painted & ~np.isin(pieces, np.unique(pieces[solid]))      # haze with nothing solid in it
    haze, k = ndimage.label(soft, structure=EIGHT)
    blobs = np.where(soft, haze + m, blobs)
    if not m + k:
        return blobs, 0
    near = gap if gap is not None else max(3.0, 0.004 * max(h, w))
    joined, _ = ndimage.label(ndimage.distance_transform_edt(blobs == 0) <= near / 2.0, structure=EIGHT)
    group = np.zeros(m + k + 1, np.int64)
    group[1:] = ndimage.maximum(joined, blobs, np.arange(1, m + k + 1))
    lab = _join_bits(group[blobs], gap)

    out, count, specks = np.zeros_like(lab), 0, 0
    for i, box in enumerate(ndimage.find_objects(lab), 1):
        if box is None:
            continue
        inside = lab[box] == i
        longest = max(box[0].stop - box[0].start, box[1].stop - box[1].start)
        if longest < speck or (longest < 2 * speck and not solid[box][inside].any()):
            specks += 1
            continue
        count += 1
        out[box][inside] = count
    return out, specks


def _unbridged(alpha, shade):
    """Floor shadows the rough cut kept as paint must not tie two objects into one.

    A thing that is nothing but soft shade (pale, without an edge) is left as it is.
    """
    labels, _ = ndimage.label(alpha > FAINT, structure=EIGHT)
    firm = np.unique(labels[(alpha > SOLID) & ~shade])
    return np.where(shade & np.isin(labels, firm), 0, alpha).astype(np.uint8)


def reading_order(boxes):
    """Indices of (x0, y0, x1, y1) boxes: rows from the top, each row from the left."""
    rows = []
    for i in sorted(range(len(boxes)), key=lambda i: boxes[i][1] + boxes[i][3]):
        y0, y1 = boxes[i][1], boxes[i][3]
        for row in rows:
            top, bottom = np.median([[boxes[j][1], boxes[j][3]] for j in row], axis=0)
            if min(y1, bottom) - max(y0, top) > 0.4 * min(y1 - y0, bottom - top):
                row.append(i)
                break
        else:
            rows.append([i])
    return [i for row in rows for i in sorted(row, key=lambda j: boxes[j][0] + boxes[j][2])]


# ------------------------------------------------------------------ cutting

def _window(array, box):
    """array[y0:y1, x0:x1] for a box that may reach past the edges (edge values repeat there)."""
    x0, y0, x1, y1 = box
    rows = np.clip(np.arange(y0, y1), 0, array.shape[0] - 1)
    cols = np.clip(np.arange(x0, x1), 0, array.shape[1] - 1)
    return array[rows[:, None], cols[None, :]]


def _cast(crop, field):
    """The crop as translucent shade over the field: the shadow layer that rebuilds it exactly."""
    a = matte.colour_to_alpha(crop, field)
    colour = (crop - (1.0 - a[..., None]) * field) / np.maximum(a, 1e-4)[..., None]
    return np.clip(np.dstack([np.clip(colour, 0, 255), a * 255.0]) + 0.5, 0, 255).astype(np.uint8)


def key_spill(figure, bg):
    """(outline pixels still tinted with a key colour, by how much), for a magenta or green backdrop.

    Spill is a tinted rim round paint that is not tinted a few pixels further in: a purple hat keeps its edge.
    """
    solid = figure[..., 3] > SOLID
    rim = (figure[..., 3] > 0) & ~ndimage.binary_erosion(solid, iterations=2)
    inner = ndimage.binary_erosion(solid, iterations=4)
    if not inner.any():
        return np.zeros_like(rim), np.zeros(rim.shape, np.float32)
    far, near = ndimage.distance_transform_edt(~inner, return_indices=True)
    key = np.asarray(bg, np.float32) - np.mean(bg)
    rgb = figure[..., :3].astype(np.float32)
    tint = ((rgb - rgb.mean(axis=2, keepdims=True)) * key).sum(axis=2) / (key * key).sum()
    excess = tint - tint[tuple(near)]
    return rim & (far <= 8) & (tint > 0.3) & (excess > 0.2), excess


def _despill(figure, bg):
    """Take the backdrop's tint off the rim; brightness and alpha stay."""
    spilt, excess = key_spill(figure, bg)
    key = np.asarray(bg, np.float32) - np.mean(bg)
    clean = figure[..., :3][spilt] - excess[spilt][:, None] * key
    figure[..., :3][spilt] = np.clip(clean + 0.5, 0, 255).astype(np.uint8)


def _floor_crumbs(figure, crop, field):
    """Scraps of floor shadow that stayed in the figure at the foot of a thing."""
    painted = figure[..., 3] > FAINT
    rows = np.nonzero(painted.any(axis=1))[0]
    shade, calm = floor_shading(crop, field)
    if not rows.size or not calm.any():
        return np.zeros_like(painted)
    # only what is exactly as dark as the floor beside it: paint, even pale paint, differs
    k = darkening(crop, field)
    near = ndimage.distance_transform_edt(~calm, return_distances=False, return_indices=True)
    shade &= np.abs(k - k[tuple(near)]) <= 0.05
    # and a sole or a hem has no floor above paint: a highlight on a boot has more boot below
    firm = painted & ~shade & (np.abs(crop - field).max(axis=2) > 30)
    beneath = np.zeros_like(firm)
    beneath[:-1] = np.maximum.accumulate(firm[::-1], axis=0)[::-1][1:]
    low = np.arange(len(painted))[:, None] - rows[0]
    crumbs = painted & shade & ~beneath & (low > 0.85 * (rows[-1] - rows[0]))
    if crumbs.sum() > 0.1 * painted.sum():             # that much is a part of the thing, not a scrap
        crumbs[:] = False
    ghosts = shade & (figure[..., 3] > 0) & (figure[..., 3] <= 64) & (low > 0.5 * (rows[-1] - rows[0]))
    return crumbs | ghosts


def _auto_cut(crop, bg, shadows):
    """matte's own choice of method, unless that choice throws pale paint away.

    A render on pure white with a little coloured light reads as drawn art, and drawn mode then drops white
    hair or armour that has no outline round it. A glow is tinted or near white; such paint is grey.
    """
    part = matte.separate(crop, bg=bg, shadows=shadows)
    if part["report"].get("method") == "drawn":
        studio = matte.separate(crop, bg=bg, shadows=shadows, method="studio")
        solid = studio["figure"][..., 3] > SOLID
        grey = (np.ptp(crop, axis=2) < 32) & ((studio["backdrop"] - crop) @ matte.LUMA > 12)
        lost = ndimage.binary_opening(solid & grey & (part["figure"][..., 3] < 64), iterations=2)
        if lost.sum() > 0.004 * solid.sum():
            return studio
    return part


def _floors(mine):
    """(where a floor shadow can lie, how many large pieces there are) for an object's own pixels."""
    labels, _ = ndimage.label(mine, structure=EIGHT)
    sizes = np.bincount(labels.ravel(), minlength=2)[1:]
    big = [box for box, n in zip(ndimage.find_objects(labels), sizes) if n >= 0.2 * sizes.max()]
    floor = np.zeros(mine.shape, bool)
    for ys, xs in big:
        side = mine.shape[1] if len(big) == 1 else max(ys.stop - ys.start, xs.stop - xs.start)
        floor[ys.start + int(0.55 * (ys.stop - ys.start)):, max(0, xs.start - side):xs.stop + side] = True
    return floor, len(big)


def _neighbours_shade(crop, field, hide, mine):
    """A neighbour's floor shadow that reaches into this object's crop.

    Cut off along the line between the two, or by the crop's edge, it gets a hard edge and passes for paint
    of this object. It is soft shade, away from this object's paint and above where its own floor can be,
    that is darker out there than near this object: a plume or an aura of its own fades the other way.
    """
    ours = _floors(mine)[0] | ndimage.binary_dilation(mine, iterations=3)
    labels, n = ndimage.label(floor_shading(crop, field)[0] & ~ours, structure=EIGHT)
    if not n:
        return np.zeros_like(mine)
    index, dark = np.arange(1, n + 1), 1.0 - darkening(crop, field)
    beyond = hide.copy()
    beyond[[0, -1]] = beyond[:, [0, -1]] = True
    far = ndimage.distance_transform_edt(~mine)
    nearest = np.concatenate([[0.0], ndimage.minimum(far, labels, index)])
    near = np.where(far <= nearest[labels] + 3, labels, 0)
    out = ndimage.maximum(dark, np.where(beyond, labels, 0), index) > ndimage.maximum(dark, near, index)
    return np.isin(labels, index[out])


def _matte_one(crop, field, mine, bg, method, shadows):
    """(figure, shadow, method used) for one object's crop, its floor shadow kept out of the figure."""
    chromatic = np.ptp(field.reshape(-1, 3).mean(axis=0)) >= 80
    where, several = _floors(mine)
    if several > 1 and not chromatic and method == "auto":
        method = "studio"                              # matte looks for one floor: paint the others out
    part = None
    if method != "drawn" and not chromatic and several <= 1:
        part = _auto_cut(crop, bg, shadows) if method == "auto" else \
            matte.separate(crop, bg=bg, shadows=shadows, method=method)
        method = part["report"]["method"]
        if method == "studio":
            figure, shadow = part["figure"], part["shadow"]
            crumbs = _floor_crumbs(figure, crop, field)
            figure[crumbs] = 0
            if shadows:
                shadow[crumbs] = _cast(crop, field)[crumbs]
            return figure, shadow, method
    # drawn art, or a key colour behind it: matte would keep a floor shadow as paint
    shade = floor_shading(crop, field)[0] & where
    flat = np.where(shade[..., None], field, crop)
    both = chromatic and method == "auto"
    if part is None or shade.any():
        part = matte.separate(flat, bg=bg, shadows=shadows, method="studio" if both else method)
    figure, shadow = part["figure"], part["shadow"]
    used = part["report"]["method"]
    if chromatic:
        shadow = np.zeros_like(shadow)                 # matte only knows grey floor shadows
    if both:
        # studio opens the gaps walled in by paint, drawn keeps a glow soft: take whichever sees more through
        other = matte.separate(flat, bg=bg, shadows=False, method="drawn")["figure"]
        thinner = other[..., 3] < figure[..., 3]
        figure[thinner] = other[thinner]
        used = "studio+drawn"
    if chromatic:
        _despill(figure, field.reshape(-1, 3).mean(axis=0))
    inside = shade & (figure[..., 3] > SOLID)          # walled in by paint after all: it is paint
    figure[..., :3][inside] = np.clip(crop[inside] + 0.5, 0, 255).astype(np.uint8)
    floor = shade & ~inside & (figure[..., 3] <= FAINT)
    figure[floor] = 0
    if shadows and floor.any():
        shadow[floor] = _cast(crop, field)[floor]
    return figure, shadow, used


def _without_strays(figure, mine, reach):
    """Drop what the close cut found that is no part of this object: noise, a neighbour's crumbs."""
    labels, n = ndimage.label(figure[..., 3] > 0, structure=EIGHT)
    if not n:
        return figure
    index = np.arange(1, n + 1)
    far = ndimage.minimum(ndimage.distance_transform_edt(~mine), labels, index)
    size = ndimage.sum(np.ones(labels.shape), labels, index)
    stray = index[(far > reach) | ((size < 8) & (far > 2))]
    figure[np.isin(labels, stray)] = 0
    return figure


def _own_shadow(shadow, territory):
    """The floor shadow on this object's side, fading out where it has to be cut so that no edge shows."""
    reach = max(8.0, 0.06 * max(territory.shape))
    ramp = np.clip(ndimage.distance_transform_edt(np.pad(territory, 1))[1:-1, 1:-1] / reach, 0.0, 1.0)
    shadow[..., 3] = (shadow[..., 3] * ramp + 0.5).astype(np.uint8)
    return shadow


def anchor_of(alpha):
    """Where it stands: the middle of the lowest part of the biggest piece, on the line under it."""
    solid = alpha > SOLID if (alpha > SOLID).any() else alpha > 0
    labels, _ = ndimage.label(solid, structure=EIGHT)
    ys, xs = np.nonzero(labels == np.bincount(labels.ravel())[1:].argmax() + 1)
    low = ys >= ys.max() - max(1, int(round(0.06 * (ys.max() - ys.min() + 1))))
    return [round((int(xs[low].min()) + int(xs[low].max()) + 1) / 2.0, 1), int(ys.max()) + 1]


def solid_size(alpha):
    """(width, height) of the solid part."""
    ys, xs = np.nonzero(alpha > SOLID if (alpha > SOLID).any() else alpha > 0)
    return (int(xs.max() - xs.min()) + 1, int(ys.max() - ys.min()) + 1) if len(xs) else (0, 0)


def _trim(figure, shadow, origin, sheet):
    """One prop on its own canvas with a clear margin. origin: where the crop's corner is on the sheet."""
    (ox, oy), (W, H) = origin, sheet
    ys, xs = np.nonzero(figure[..., 3] > SOLID)
    touches = {"left": xs.size and xs.min() + ox <= 0, "top": ys.size and ys.min() + oy <= 0,
               "right": xs.size and xs.max() + ox >= W - 1, "bottom": ys.size and ys.max() + oy >= H - 1}
    ys, xs = np.nonzero((figure[..., 3] > 0) | (shadow[..., 3] > 0))
    # over 1% of the canvas stays clear, so that matte reads the file as already cut out
    margin = max(4, int(math.ceil(0.008 * max(np.ptp(xs), np.ptp(ys)))))
    box = (int(xs.min()) - margin, int(ys.min()) - margin,
           int(xs.max()) + 1 + margin, int(ys.max()) + 1 + margin)
    x0, y0 = max(0, box[0]), max(0, box[1])
    x1, y1 = min(figure.shape[1], box[2]), min(figure.shape[0], box[3])
    layers = []
    for layer in (figure, shadow):
        canvas = np.zeros((box[3] - box[1], box[2] - box[0], 4), np.uint8)
        canvas[y0 - box[1]:y1 - box[1], x0 - box[0]:x1 - box[0]] = layer[y0:y1, x0:x1]
        layers.append(canvas)
    figure, shadow = layers
    return {"figure": figure, "shadow": shadow if shadow[..., 3].any() else None,
            "box": [box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy], "anchor": anchor_of(figure[..., 3]),
            "edges": [side for side, touch in touches.items() if touch],
            "pieces": int(ndimage.label(figure[..., 3] > SOLID, structure=EIGHT)[1])}


def cut(source, bg=None, method="auto", gap=None, shadows=True):
    """Every object on a sheet, in reading order. source: a path or an HxWx3/4 array.

    Returns (props, info). A prop has figure and shadow (RGBA uint8, shadow may be None), box in sheet
    pixels, anchor in its own pixels, the sheet edges it touches and its number of loose pieces.
    """
    if isinstance(source, np.ndarray):
        rgb, alpha = source[..., :3].astype(np.float32), None
        if source.shape[2] == 4 and (source[..., 3] < 250).mean() > 0.01:
            alpha = source[..., 3].astype(np.float32) / 255.0
    else:
        rgb, alpha = matte.load_rgba(source)
    H, W = rgb.shape[:2]
    info = {"sheet_size": [W, H], "background": None, "warnings": []}
    if gap is not None and gap < 0:
        raise ValueError("--gap is a number of pixels, 0 or more")

    k = min(1.0, GROUP_SIDE / max(H, W))
    size = (max(1, int(round(W * k))), max(1, int(round(H * k))))
    keyed = alpha is None or bg is not None
    if not keyed:
        whole = np.clip(np.dstack([rgb, alpha * 255.0]) + 0.5, 0, 255).astype(np.uint8)
        whole[whole[..., 3] <= 3] = 0
        rough = (whole if k == 1.0 else matte.resize(whole, size))[..., 3]
    else:
        field = matte.fit_backdrop(rgb)[0] if bg is None else \
            np.broadcast_to(matte.parse_colour(bg), rgb.shape).astype(np.float32)
        small = rgb
        if k < 1.0:
            picture = Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8))
            small = np.asarray(picture.resize(size, Image.BOX), np.float32)
        if np.ptp(field.reshape(-1, 3).mean(axis=0)) >= 80:    # on a key colour, shadows look like paint
            under = _nearest(field, size)
            small = np.where(floor_shading(small, under)[0][..., None], under, small)
        # objects are found with the cut that keeps pale paint; each is then cut its own best way
        first = matte.separate(small, bg=bg, shadows=False, method="studio" if method == "auto" else method)
        under = _nearest(field, size)
        shade, _ = floor_shading(small, under)
        fringe = np.abs(small - under).max(axis=2) <= 14       # and the ragged rim where it fades out
        shade = ndimage.binary_dilation(shade, iterations=5, mask=shade | fringe)
        rough = _unbridged(first["figure"][..., 3], shade)
        info["background"] = first["report"]["background"]
        if "warning" in first["report"]:
            info["warnings"].append(first["report"]["warning"])

    labels, specks = group_objects(rough, None if gap is None else gap * k, max(4, int(round(12 * k))))
    if specks:
        info["warnings"].append(f"{specks} tiny speck(s) far from any object were left out")
    if not labels.any():
        raise RuntimeError("no objects found on the sheet: paint them on flat white or flat magenta, "
                           "apart from each other, with no frames or captions")
    nearest = ndimage.distance_transform_edt(labels == 0, return_distances=False, return_indices=True)
    owner = labels[tuple(nearest)]
    rough_solid = rough > SOLID
    if k < 1.0:
        labels, owner, rough_solid = (_nearest(a, (W, H)) for a in (labels, owner, rough_solid))
    found = ndimage.find_objects(labels)
    boxes = [(s[1].start, s[0].start, s[1].stop, s[0].stop) for s in found]

    props = []
    for i in reading_order(boxes):
        o = i + 1
        x0, y0, x1, y1 = boxes[i]
        longest = max(x1 - x0, y1 - y0)
        most = max(H, W)
        reach = float(gap) if gap is not None else max(0.004 * most, min(0.12 * most, 0.22 * longest))
        room = max(32, int(0.2 * longest), int(reach) + 8)
        side = max(room, int(0.65 * (y1 - y0)) - (x1 - x0) // 2)      # a thin thing casts a wide shadow
        area = (x0 - side, y0 - room, x1 + side, y1 + room)
        yy, xx = np.arange(area[1], area[3]), np.arange(area[0], area[2])
        inside = ((yy >= 0) & (yy < H))[:, None] & ((xx >= 0) & (xx < W))[None, :]
        territory = (_window(owner, area) == o) & inside
        here = _window(labels, area)
        mine = (here == o) & inside
        if not keyed:
            figure = np.where(territory[..., None], _window(whole, area), 0).astype(np.uint8)
            shadow, used = np.zeros_like(figure), "already transparent"
        else:
            under = _window(field, area).astype(np.float32)
            crop = np.where(inside[..., None], _window(rgb, area), under)
            # matte judges the floor under one thing: what is nearer to a neighbour becomes plain backdrop
            others = (here > 0) & (here != o) & inside
            hide = ~territory | ndimage.binary_dilation(others, iterations=3)
            hide &= ~ndimage.binary_dilation(mine, iterations=3)
            hide |= _neighbours_shade(crop, under, hide, mine)
            crop[hide] = under[hide]
            figure, shadow, used = _matte_one(crop, under, mine, bg, method, shadows)
            figure[~territory] = 0
            shadow = _own_shadow(shadow, territory)
        figure = _without_strays(figure, mine, reach)
        if not (figure[..., 3] > FAINT).any():
            if (rough_solid[found[i]] & (labels[found[i]] == o)).any():
                info["warnings"].append(f"something near x {(x0 + x1) // 2}, y {(y0 + y1) // 2} "
                                        f"could not be cut out")
            continue
        props.append({**_trim(figure, shadow, (area[0], area[1]), (W, H)), "method": used})
    return props, info


def _nearest(array, size):
    """A label map or field stretched to another (width, height) without inventing values."""
    W, H = size
    rows = (np.arange(H) * array.shape[0]) // H
    cols = (np.arange(W) * array.shape[1]) // W
    return array[rows[:, None], cols[None, :]]


# ------------------------------------------------------------------ writing the folder

def prop_names(given, count):
    """The names asked for, then prop_01, prop_02..., all usable as file names."""
    out = []
    for i in range(count):
        name = given[i] if i < len(given) else f"prop_{i + 1:02d}"
        bad = any(c in name for c in '/\\:*?"<>|') or name.startswith(".") or name.endswith("_shadow")
        if bad or name.lower() in ("preview", "props", "check"):
            raise ValueError(f"{name!r} cannot be a prop name: use plain words (not preview, props, check "
                             f"or ...{'_shadow'})")
        if name.lower() in (other.lower() for other in out):
            raise ValueError(f"two props are called {name!r}: give each its own name")
        out.append(name)
    return out


def _clear_old(folder):
    """Remove the files an earlier cut wrote here (rig files and everything else stay)."""
    try:
        old = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))["props"]
    except (OSError, ValueError, KeyError, TypeError):
        return
    for entry in old:
        for file in (entry.get("image"), entry.get("shadow")):
            if file and Path(file).name == file:
                (folder / file).unlink(missing_ok=True)
    (folder / "check.json").unlink(missing_ok=True)      # it spoke of the props that were just removed


def _compact(path):
    """A JSON file's text with uniform spacing; unreadable JSON comes out empty."""
    try:
        return json.dumps(json.loads(path.read_text(encoding="utf-8")))
    except ValueError:
        return ""


def save(folder, props, info, names=(), sheet=None):
    """Write the props, their manifest and the preview. Returns the manifest."""
    folder = Path(folder)
    labels = prop_names(list(names), len(props))
    if len(names) > len(props):
        info["warnings"].append(f"{len(names)} names for {len(props)} objects: the last ones are not used")
    elif names and len(names) < len(props):
        info["warnings"].append(f"{len(names)} names for {len(props)} objects: the rest are numbered")
    if sheet is not None:
        targets = {(folder / f"{n}{end}").resolve() for n in labels for end in (".png", "_shadow.png")}
        if Path(sheet).resolve() in targets | {(folder / "preview.png").resolve()}:
            raise ValueError("this would overwrite the sheet itself: choose another -o folder or other names")
    folder.mkdir(parents=True, exist_ok=True)
    _clear_old(folder)
    entries = []
    for name, prop in zip(labels, props):
        Image.fromarray(prop["figure"], "RGBA").save(folder / f"{name}.png")
        if prop["shadow"] is not None:
            Image.fromarray(prop["shadow"], "RGBA").save(folder / f"{name}_shadow.png")
        h, w = prop["figure"].shape[:2]
        rig_file = folder / f"{name}.rig.json"                 # a hand-made rig outlives a new cut
        if rig_file.is_file() and f'"size": [{w}, {h}]' not in _compact(rig_file):
            info["warnings"].append(f"{rig_file.name} was not made for this {w}x{h} picture: "
                                    f"correct or remove it")
        entries.append({"name": name, "image": f"{name}.png",
                        "shadow": f"{name}_shadow.png" if prop["shadow"] is not None else None,
                        "size": [w, h], "anchor": prop["anchor"], "box": prop["box"],
                        "pieces": prop["pieces"], "edges": prop["edges"], "method": prop["method"]})
    manifest = {"sheet": Path(sheet).name if sheet is not None else None, **info, "props": entries}
    if sheet is not None:
        try:
            way = Path(os.path.relpath(sheet, folder)).as_posix()
        except ValueError:                                  # another drive: nothing to write down
            way = ""
        if way and way.count("../") <= 2:                   # not a walk through someone's whole disk
            manifest["sheet_file"] = way
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    preview(folder, manifest).save(folder / "preview.png")
    return manifest


def read_manifest(folder):
    path = Path(folder) / MANIFEST
    if not path.is_file():
        raise FileNotFoundError(f"{folder} has no {MANIFEST}: make it with `sheets cut`")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        ok = all({"name", "image", "size", "box", "anchor"} <= set(e) for e in manifest["props"])
    except (ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise ValueError(f"{path} is damaged: run `sheets cut` again")
    return manifest


def _picture(path):
    if not path.is_file():
        raise FileNotFoundError(f"no picture at {path}")
    return np.array(Image.open(path).convert("RGBA"))


def preview(folder, manifest, dark=DARK):
    """Each prop where it was on the sheet, over a dark floor, with its box, name and anchor."""
    W, H = manifest["sheet_size"]
    entries = manifest["props"]
    x0 = min([0] + [e["box"][0] for e in entries])
    y0 = min([0] + [e["box"][1] for e in entries])
    W = max([W] + [e["box"][2] for e in entries]) - x0
    H = max([H] + [e["box"][3] for e in entries]) - y0
    canvas = Image.new("RGBA", (W, H), dark + (255,))
    for e in entries:
        for file in (e.get("shadow"), e["image"]):
            if file:
                canvas.alpha_composite(Image.open(Path(folder) / file).convert("RGBA"),
                                       (e["box"][0] - x0, e["box"][1] - y0))
    k = min(3.0, 1000.0 / max(W, H)) if max(W, H) < 1000 else min(1.0, 1800.0 / max(W, H))
    canvas = canvas.resize((int(round(W * k)), int(round(H * k))), Image.LANCZOS)
    draw = ImageDraw.Draw(canvas)
    text = max(13, int(min(canvas.size) / 45))
    try:
        font = ImageFont.load_default(size=text)
    except TypeError:                                    # Pillow before 10.1 has one size only
        font = ImageFont.load_default()
    for i, e in enumerate(entries):
        a, b = (e["box"][0] - x0) * k, (e["box"][1] - y0) * k
        c, d = (e["box"][2] - x0) * k, (e["box"][3] - y0) * k
        colour = rigs.COLOURS[i % len(rigs.COLOURS)]
        draw.rectangle((a, b, c - 1, d - 1), outline=colour, width=2)
        label = f"{i + 1} {e['name']}"
        left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
        at = max(0, b - (bottom - top) - 8)
        draw.rectangle((a, at, a + right - left + 8, at + bottom - top + 8), fill=colour)
        draw.text((a + 4 - left, at + 4 - top), label, fill=(255, 255, 255), font=font)
        x, y = a + e["anchor"][0] * k, b + e["anchor"][1] * k
        for width, ink in ((4, (0, 0, 0)), (2, (255, 236, 80))):
            draw.line((x - 9, y, x + 9, y), fill=ink, width=width)
            draw.line((x, y - 9, x, y + 4), fill=ink, width=width)
    return canvas.convert("RGB")


# ------------------------------------------------------------------ faults

def icons(folder, sizes):
    """Square icons of every prop: trimmed to its paint and centred with a little margin. Returns the files."""
    folder = Path(folder)
    entries = read_manifest(folder)["props"]
    (folder / "icons").mkdir(exist_ok=True)
    written = []
    for entry in entries:
        paint = _picture(folder / entry["image"])
        ys, xs = np.nonzero(paint[..., 3] > 8)
        if not ys.size:
            continue
        cut = paint[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        side = int(round(max(cut.shape[:2]) * 1.08))
        square = np.zeros((side, side, 4), np.uint8)
        y, x = (side - cut.shape[0]) // 2, (side - cut.shape[1]) // 2
        square[y:y + cut.shape[0], x:x + cut.shape[1]] = cut
        for size in sizes:
            written.append(folder / "icons" / f"{entry['name']}_{size}.png")
            Image.fromarray(matte.resize(square, (size, size)), "RGBA").save(written[-1])
    return written


def find_sheet(folder, manifest, given=None):
    """The painted sheet a folder was cut from, as (rgb, backdrop field, noise). None if it cannot be found."""
    folder = Path(folder)
    if given:
        places = [Path(given)]
        if not places[0].is_file():
            raise FileNotFoundError(f"no picture at {given}")
    else:
        name, way = manifest.get("sheet"), manifest.get("sheet_file")
        places = ([folder / way] if way else []) + ([folder.parent / name, folder / name, Path(name)] if name else [])
    for place in places:
        if not place.is_file():
            continue
        with Image.open(place) as picture:
            fits = list(picture.size) == manifest.get("sheet_size")
        if not fits:
            if given:
                raise ValueError(f"{place} is not the sheet of this folder: its size is another")
            continue
        rgb, alpha = matte.load_rgba(place)
        if alpha is not None and (alpha < 250 / 255.0).mean() > 0.01:
            return None                                     # see-through: there was no backdrop to leave
        field = matte.fit_backdrop(rgb)[0]
        ring = np.abs(rgb - field).max(axis=2)[matte._ring(*rgb.shape[:2])]
        noise = float(np.percentile(ring[ring <= 24], 99)) if (ring <= 24).any() else 8.0
        return rgb, field, noise
    return None


def _on_sheet(sheet, entry, figure, margin=16):
    """A prop's own patch of the sheet: (rgb, field, the prop laid on it, where its corner (0, 0) is)."""
    rgb, field, _ = sheet
    H, W = rgb.shape[:2]
    x0, y0, x1, y1 = entry["box"]
    a, b, c, d = max(0, x0 - margin), max(0, y0 - margin), min(W, x1 + margin), min(H, y1 + margin)
    laid = np.zeros((d - b, c - a, 4), np.uint8)
    left, top = x0 - a, y0 - b
    part = figure[max(0, -top):d - b - top, max(0, -left):c - a - left]
    laid[max(0, top):max(0, top) + part.shape[0], max(0, left):max(0, left) + part.shape[1]] = part
    return rgb[b:d, a:c], field[b:d, a:c], laid, (left, top)


def left_inside(folder, manifest, sheet):
    """{prop name: (keyed, [(x, y), ...])}: backdrop colour still inside a prop, in the prop's own pixels."""
    found = {}
    for entry in manifest["props"]:
        crop, under, laid, (left, top) = _on_sheet(sheet, entry, _picture(Path(folder) / entry["image"]))
        keyed, points = matte.leftovers(crop, under, laid, sheet[2], least=6)
        points = [(x - left, y - top) for x, y in points]
        if points:
            found[entry["name"]] = (keyed, points)
    return found


def fix(folder, name, open_at=(), keep_at=(), sheet=None):
    """Clear a gap that stayed filled, or bring back paint that was cut away, in one prop. Only the spot
    asked for changes. Returns (pixels cleared, pixels brought back)."""
    folder = Path(folder)
    manifest = read_manifest(folder)
    entry = next((e for e in manifest["props"] if e["name"] == name), None)
    if entry is None:
        raise ValueError(f"no prop called {name!r} in {folder}: there are "
                         f"{', '.join(e['name'] for e in manifest['props'])}")
    if not open_at and not keep_at:
        raise ValueError("say where: --open X,Y on backdrop that stayed, --keep X,Y on paint that went")
    found = find_sheet(folder, manifest, sheet)
    if found is None:
        raise FileNotFoundError("the sheet this folder was cut from is not there (or has no backdrop): "
                                "name it with --sheet")
    figure = _picture(folder / entry["image"])
    crop, under, laid, (left, top) = _on_sheet(found, entry, figure)
    h, w = crop.shape[:2]
    open_at = [(int(round(x)), int(round(y))) for x, y in open_at]
    keep_at = [(int(round(x)), int(round(y))) for x, y in keep_at]
    for x, y in open_at + keep_at:
        if not (0 <= x < entry["size"][0] and 0 <= y < entry["size"][1]):
            raise ValueError(f"{x},{y} is not on {name}.png, which is {entry['size'][0]}x{entry['size'][1]}")
    method = "drawn" if entry.get("method") == "drawn" else "studio"
    again = matte.separate(crop, shadows=False, method=method, face=False,
                           open_at=[(x + left, y + top) for x, y in open_at],
                           keep_at=[(x + left, y + top) for x, y in keep_at])["figure"]
    if method != entry.get("method") and entry.get("method") != "already transparent" \
            and np.ptp(under.reshape(-1, 3).mean(axis=0)) >= 80:
        _despill(again, under.reshape(-1, 3).mean(axis=0))

    def spot(mask, x, y, what):
        labels = ndimage.label(mask, structure=EIGHT)[0]
        near = labels[max(0, y + top - 3):y + top + 4, max(0, x + left - 3):x + left + 4]
        if not near.any():
            raise ValueError(f"nothing at {x},{y} to {what}")
        here = labels[min(y + top, h - 1), min(x + left, w - 1)] or np.bincount(near[near > 0]).argmax()
        return ndimage.binary_dilation(labels == here, iterations=3)

    cleared = brought = 0
    new = laid.copy()
    backdrop = np.abs(crop - under).max(axis=2) <= max(14.5, 2.5 * min(max(found[2] + 2.0, 4.0), 14.0))
    for x, y in open_at:
        region = spot(backdrop & (laid[..., 3] > SOLID), x, y, "clear: no backdrop colour is left there")
        lower = region & (again[..., 3] < new[..., 3])
        cleared += int((lower & (again[..., 3] <= SOLID)).sum())
        new[lower] = again[lower]
    for x, y in keep_at:
        region = spot((again[..., 3] > SOLID) & (laid[..., 3] <= SOLID), x, y, "bring back")
        higher = region & (again[..., 3] > new[..., 3])
        brought += int((higher & (again[..., 3] > SOLID)).sum())
        new[higher] = again[higher]

    part = new[max(0, top):top + figure.shape[0], max(0, left):left + figure.shape[1]]
    figure[max(0, -top):max(0, -top) + part.shape[0], max(0, -left):max(0, -left) + part.shape[1]] = part
    Image.fromarray(figure, "RGBA").save(folder / entry["image"])
    preview(folder, manifest).save(folder / "preview.png")
    (folder / "check.json").unlink(missing_ok=True)
    return cleared, brought


def looks_merged(alpha, typical_height=None):
    """Two large masses apart or joined by next to nothing: side by side, or one on another."""
    solid = alpha > SOLID
    if not solid.any():
        return False
    whole = np.sort(np.bincount(ndimage.label(solid, structure=EIGHT)[0].ravel())[1:])
    if len(whole) > 1 and whole[-2] >= 0.3 * whole[-1]:       # not a loose bit: a second thing
        return True
    w, h = solid_size(alpha)
    top = np.nonzero(solid.any(axis=1))[0][0]
    core = ndimage.binary_erosion(solid, iterations=max(2, int(round(0.025 * max(w, h)))))
    labels, n = ndimage.label(core, structure=EIGHT)
    if n < 2:
        return False
    sizes = np.bincount(labels.ravel())[1:]
    boxes = ndimage.find_objects(labels)
    big = [boxes[i] for i in np.flatnonzero(sizes >= 0.18 * sizes.sum())]
    for i, (ya, xa) in enumerate(big):
        for yb, xb in big[i + 1:]:
            across = min(xa.stop, xb.stop) - max(xa.start, xb.start)
            down = min(ya.stop, yb.stop) - max(ya.start, yb.start)
            beside = across < 0.35 * min(xa.stop - xa.start, xb.stop - xb.start)
            if beside and min(ya.stop, yb.stop) - top > 0.6 * h:
                return True
            stacked = down < 0.15 * min(ya.stop - ya.start, yb.stop - yb.start)
            if stacked and typical_height and h > 1.6 * typical_height:
                return True
    return False


def halo_share(figure, background):
    """Share of the outline still wearing the backdrop's colour round paint of quite another colour."""
    bg = matte.parse_colour(background)
    solid = figure[..., 3] > SOLID
    ring = solid & ~ndimage.binary_erosion(solid, iterations=2)
    inner = ndimage.binary_erosion(solid, iterations=4)
    if ring.sum() < 16 or not inner.any():
        return 0.0
    if np.ptp(bg) >= 80:                                 # a key colour spills as a tint
        left = ring & key_spill(figure, bg)[0]
    else:
        far, near = ndimage.distance_transform_edt(~inner, return_indices=True)
        off = np.abs(figure[..., :3].astype(np.float32) - bg).max(axis=2)
        left = ring & (far <= 8) & (off < 40) & (off[tuple(near)] > 100)
    return max(float(left.sum()) / float(ring.sum()), matte.halo_check(figure, matte.to_hex(bg)))


def check(folder):
    """[(prop name, what is wrong), ...] for a folder written by `cut`."""
    folder = Path(folder)
    manifest = read_manifest(folder)
    background = manifest.get("background")
    pictures = [(e, _picture(folder / e["image"])) for e in manifest["props"]]
    heights = [solid_size(f[..., 3])[1] for _, f in pictures]
    typical = float(np.median(heights)) if len(heights) > 2 else None
    problems = []
    for entry, figure in pictures:
        name = entry["name"]
        w, h = solid_size(figure[..., 3])
        if not w:
            problems.append((name, "the picture is empty"))
            continue
        if entry.get("edges"):
            problems.append((name, f"cut off at the {' and '.join(entry['edges'])} edge of the sheet: "
                                   f"repaint it with clear space all round"))
        if max(w, h) < 48:
            problems.append((name, f"only {w}x{h} px: too small for a clean prop, "
                                   f"paint fewer things per sheet"))
        if looks_merged(figure[..., 3], typical):
            problems.append((name, "looks like two objects touching: paint them further apart "
                                   "(or cut again with a smaller --gap)"))
        if background:
            share = halo_share(figure, background)
            if share > 0.03:
                problems.append((name, f"halo left over: {share:.0%} of its outline is still "
                                       f"the backdrop colour"))
    return problems


# ------------------------------------------------------------------ moving

def prop_rig(picture, figure, entry=None, given=None):
    """The rig a prop moves with: <prop>.rig.json (or `given`) if there is one, anchor and height filled in."""
    h, w = figure.shape[:2]
    rig = {"size": [w, h]}
    path = Path(given or Path(picture).with_suffix(".rig.json"))
    if given or path.is_file():
        try:
            rig = json.loads(path.read_text(encoding="utf-8-sig"))     # Windows editors add a byte-order mark
        except ValueError as error:
            raise rigs.RigError(f"{path} is not valid JSON: {error}") from error
        if not isinstance(rig, dict) or list(rig.get("size", ())) != [w, h]:
            raise rigs.RigError(f'{path} needs "size": [{w}, {h}], the size of {Path(picture).name}')
    if not (figure[..., 3] > 0).any():
        raise rigs.RigError(f"{picture} is empty: nothing is opaque")
    width, height = solid_size(figure[..., 3])
    rig.setdefault("anchor", (entry or {}).get("anchor") or anchor_of(figure[..., 3]))
    rig.setdefault("height", max(height, int(0.45 * width), 8))      # a flat thing still needs room to move
    return rig


def listed_entry(picture):
    """What props.json beside a prop picture says of it, or None if it is not listed."""
    picture = Path(picture)
    if not (picture.parent / MANIFEST).is_file():
        return None
    return next((e for e in read_manifest(picture.parent)["props"] if e["image"] == picture.name), None)


def listed_rig(picture, figure, given=None):
    """(rig, its file or None) for `overlay` of a prop that props.json lists, else None.

    A prop has no head or feet to guess, and the anchor drawn has to be the one `animate` stands it on.
    """
    try:
        entry = listed_entry(picture)
    except ValueError:                                   # another tool's props.json: not a listed prop
        return None
    if entry is None:
        return None
    path = Path(given or Path(picture).with_suffix(".rig.json"))
    if path.is_file():
        rigs.load(path)                                  # the same complaints as for any rig file
    if list(entry["size"]) != [figure.shape[1], figure.shape[0]]:
        entry = None                                     # the picture was changed by hand since the cut
    return rigs.validate(prop_rig(picture, figure, entry, given)), path if path.is_file() else None


def load_prop(picture, entry=None):
    """(Puppet of one prop PNG, its rig). The shadow is the one listed, or <prop>_shadow.png."""
    picture = Path(picture)
    figure = _picture(picture)
    if (figure[..., 3] == 255).all():
        raise ValueError(f"{picture.name} still has its backdrop: cut it out first with `sheets cut`")
    if entry is None:
        entry = listed_entry(picture)
    if entry is not None and list(entry.get("size", ())) != [figure.shape[1], figure.shape[0]]:
        entry = None                                     # the picture was changed by hand since the cut
    shadow_file = picture.parent / ((entry or {}).get("shadow") or f"{picture.stem}_shadow.png")
    shadow = _picture(shadow_file) if shadow_file.is_file() else None
    if shadow is not None and shadow.shape != figure.shape:
        raise ValueError(f"{shadow_file.name} and {picture.name} are not the same size: cut the sheet again")
    rig = prop_rig(picture, figure, entry)
    return Puppet(figure, rig, shadow), rig


def animate(target, clips, formats, out=None, scale=1.0, fps=None, background="auto", shadow="auto"):
    """Render clips of one prop.png or of every prop in a folder. Returns the files written."""
    target = Path(target)
    if target.is_dir():
        manifest = read_manifest(target)
        jobs, base = [(target / e["image"], e) for e in manifest["props"]], target
    elif target.is_file():
        manifest = read_manifest(target.parent) if (target.parent / MANIFEST).is_file() else {}
        jobs, base = [(target, None)], target.parent
    else:
        raise FileNotFoundError(f"no prop picture or folder at {target}")
    out = Path(out) if out else base / "anim"
    out.mkdir(parents=True, exist_ok=True)

    paper = matte.parse_colour(manifest.get("background") or "#ffffff")
    paper = matte.to_hex(paper) if np.ptp(paper) < 80 else "#ffffff"    # nobody wants a magenta video
    written = []
    for picture, entry in jobs:
        puppet, rig = load_prop(picture, entry)
        if "pulse" in clips and not rig.get("glows"):
            print(f"note: {picture.stem} has no glows, so pulse only breathes. Add them in "
                  f"{picture.stem}.rig.json (see it with: overlay {picture})")
        for clip in clips:
            spec, frames = motion.CLIPS[clip], None
            if fps and spec.frames > 1:                   # the clip keeps its length in seconds
                frames = max(2, round(spec.frames / spec.fps * fps))
            animation = puppet.animate(clip, frames=frames, scale=scale,
                                       shadow={"auto": "auto", "soft": "soft", "none": False}[shadow])
            animation.fps = fps or animation.fps
            files = []
            for name in formats:
                if name == "frames":
                    export.save_frames(out / f"{picture.stem}_frames", animation)
                    files.append(out / f"{picture.stem}_frames")
                    continue
                writer, suffix = export.WRITERS[name]
                file = out / f"{picture.stem}_{clip}{suffix}"
                if name == "sheet":
                    writer(file, animation)
                else:
                    under = background
                    if background == "auto":
                        under = paper if name in ("gif", "mp4") else None
                    writer(file, animation, None if under == "none" else under)
                files.append(file)
            print(f"{picture.stem} {clip}: {len(animation.frames)} frames at {animation.fps} fps, "
                  f"{animation.size[0]}x{animation.size[1]} -> {', '.join(f.name for f in files)}")
            written += files
    return written


# ------------------------------------------------------------------ commands

def run_cut(args):
    sheet = Path(args.sheet)
    if not sheet.is_file():
        raise FileNotFoundError(f"no sheet at {sheet}")
    given = split_names(args.names) if args.names else []
    prop_names(given, len(given))                        # a bad name should fail before the slow work
    props, info = cut(sheet, args.bg, args.method, args.gap, not args.no_shadow)
    out = Path(args.out or f"{sheet.stem}_props")
    manifest = save(out, props, info, given, sheet)
    for i, e in enumerate(manifest["props"]):
        x, y = e["box"][:2]
        print(f"{i + 1:3} {e['name']:16} {e['size'][0]}x{e['size'][1]} at {x},{y}"
              f"{', with shadow' if e['shadow'] else ''}")
    for line in manifest["warnings"]:
        print("warning:", line)
    for name, line in check(out):
        print(f"problem: {name}: {line}")
    print(f"wrote {len(props)} prop(s) and {MANIFEST} to {out}. LOOK at {out}/preview.png: one object per "
          f"box, nothing missing, no backdrop left around or inside them.")
    return 0


def run_check(args):
    folder = Path(args.folder)
    problems = check(folder)
    manifest = read_manifest(folder)
    sheet = find_sheet(folder, manifest, args.sheet)
    looks = []
    (folder / "patches.png").unlink(missing_ok=True)
    if sheet is None and manifest.get("background"):
        print("note: the sheet is not there, so backdrop left inside a prop was not looked for (--sheet)")
    elif sheet is not None:
        for name, (keyed, points) in left_inside(folder, manifest, sheet).items():
            if keyed:
                problems.append((name, "backdrop colour is left inside: sheets fix " + args.folder + " " +
                                 name + " " + " ".join(f"--open {x},{y}" for x, y in points[:8])))
            else:
                looks += [(name, x, y) for x, y in points[:8]]
    if looks:
        boxes = {e["name"]: e["box"] for e in manifest["props"]}
        patch_sheet(sheet[0], [(x + boxes[n][0], y + boxes[n][1]) for n, x, y in looks[:40]],
                    labels=[f"{n}  --open {x},{y}" for n, x, y in looks[:40]]).save(folder / "patches.png")
        print(f"look: {len(looks)} patch(es) of backdrop colour are inside props. See {folder}/patches.png: for "
              f"each one that is a gap, not paint, run `sheets fix {args.folder} NAME --open X,Y` with its values.")
    report = {"problems": [{"prop": name, "problem": line} for name, line in problems],
              "look": [{"prop": n, "open": [x, y]} for n, x, y in looks]}
    (folder / "check.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    for name, line in problems:
        print(f"problem: {name}: {line}")
    print(f"{len(problems)} problem(s). Report in {folder}/check.json. Numbers do not judge the look: "
          f"open {folder}/preview.png too.")
    return 1 if problems and args.strict else 0


def run_icons(args):
    sizes = [int(v) for v in split_names(args.sizes)]
    if not sizes or min(sizes) < 8 or max(sizes) > 1024:
        raise ValueError("--sizes are pixels from 8 to 1024, comma separated")
    written = icons(args.folder, sizes)
    print(f"wrote {len(written)} icon(s) to {Path(args.folder) / 'icons'}. LOOK at them at their own size.")
    return 0


def run_fix(args):
    cleared, brought = fix(args.folder, args.name, args.open, args.keep, args.sheet)
    print(f"{args.name}: {cleared} pixel(s) cleared, {brought} brought back. LOOK at {args.folder}/preview.png "
          f"and at {args.name}.png over a dark colour.")
    return 0


def run_preview(args):
    folder = Path(args.folder)
    preview(folder, read_manifest(folder)).save(folder / "preview.png")
    print(f"wrote {folder / 'preview.png'}")
    return 0


def run_animate(args):
    clips = clip_list(args.clips)
    formats = split_names(args.format)
    unknown = [f for f in formats if f not in export.WRITERS and f != "frames"]
    if unknown or not formats:
        known = ", ".join(export.WRITERS)
        raise ValueError(f"unknown format {', '.join(unknown)!r}; there are: {known}, frames")
    if args.scale <= 0 or (args.fps is not None and args.fps < 1):
        raise ValueError("--scale and --fps must be above 0")
    if args.background not in ("auto", "none"):
        matte.parse_colour(args.background)
    written = animate(args.target, clips, formats, args.out, args.scale, args.fps,
                      args.background, args.shadow)
    folder = written[0].parent if written else Path(args.out or ".")
    print(f"wrote {len(written)} file(s) to {folder}. Watch them: the prop must look like the painting.")
    return 0


def add_cli(sub):
    parser = sub.add_parser("sheets", help="cut a sheet of painted props into game props and make them move")
    parser.set_defaults(run=lambda args: parser.print_help() or 0)
    inner = parser.add_subparsers(dest="sheets_command", metavar="cut|check|fix|animate|icons|preview")

    p = inner.add_parser("cut", help="one transparent PNG per object, with shadow, anchor and manifest")
    p.add_argument("sheet", help="a picture with several objects on flat white or flat magenta")
    p.add_argument("-o", "--out", help="folder to write (default: <sheet>_props)")
    p.add_argument("--names", help="comma separated, left to right and top to bottom")
    p.add_argument("--gap", type=int, help="pieces closer than this many pixels are one object "
                                           "(default: touching pieces, and small loose bits near an object)")
    p.add_argument("--bg", help="the backdrop colour if it is one flat colour, e.g. #ffffff or #ff00ff")
    p.add_argument("--method", default="auto", choices=("auto", "studio", "drawn"),
                   help="drawn: flat art with soft glows; studio: renders, product shots (default: decide)")
    p.add_argument("--no-shadow", action="store_true", help="drop the floor shadows")
    p.set_defaults(run=run_cut)

    p = inner.add_parser("check", help="cut off, merged, too small, or a halo left over")
    p.add_argument("folder", help="a folder written by sheets cut")
    p.add_argument("--strict", action="store_true", help="exit 1 when there are problems")
    p.add_argument("--sheet", help="the sheet it was cut from, if it has moved")
    p.set_defaults(run=run_check)

    p = inner.add_parser("fix", help="clear a gap that stayed filled, or bring back paint, in one prop")
    p.add_argument("folder", help="a folder written by sheets cut")
    p.add_argument("name", help="the prop")
    p.add_argument("--open", action="append", default=[], type=point, metavar="X,Y",
                   help="a point on backdrop that stayed, in the prop's own pixels (repeat for more)")
    p.add_argument("--keep", action="append", default=[], type=point, metavar="X,Y",
                   help="a point on pale paint that was cut away (repeat for more)")
    p.add_argument("--sheet", help="the sheet it was cut from, if it has moved")
    p.set_defaults(run=run_fix)

    p = inner.add_parser("icons", help="square icons of the props, at the sizes a game wants")
    p.add_argument("folder", help="a folder written by sheets cut")
    p.add_argument("--sizes", default="256,128,64")
    p.set_defaults(run=run_icons)

    p = inner.add_parser("preview", help="draw preview.png again, after a prop was fixed by hand")
    p.add_argument("folder", help="a folder written by sheets cut")
    p.set_defaults(run=run_preview)

    p = inner.add_parser("animate", help="make the props move (bounce, float, sway, spin, pulse)")
    p.add_argument("target", help="a folder written by sheets cut, or one prop PNG")
    p.add_argument("--clips", default=CLIPS, help=f"comma separated, or all (default {CLIPS})")
    p.add_argument("--format", default="webp,sheet",
                   help="webp, gif, apng, mp4, sheet, frames (comma separated)")
    p.add_argument("-o", "--out", help="folder to write (default: anim/ beside the props)")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--fps", type=int, help="smoother or choppier; the clip keeps its length")
    p.add_argument("--background", default="auto",
                   help="auto: transparent, but gif and mp4 on white; none: transparent; or a colour")
    p.add_argument("--shadow", default="auto", choices=("auto", "soft", "none"),
                   help="auto: the sheet's own floor shadow; soft: a drawn ellipse")
    p.set_defaults(run=run_animate)
