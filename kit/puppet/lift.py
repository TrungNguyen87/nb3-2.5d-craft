"""Lifting a painted thing out of its picture: what is the thing, and what is behind it.

A thing that floats, turns or swings has to leave its place. Two questions decide
whether that looks like the painting:

    behind(values, hole)   what shows where the thing was. Every pixel is drawn across the gap along
                           the directions whose two ends agree, so an edge or a stripe that runs into a
                           thin gap carries straight on, and nothing is copied from somewhere else.
    cut(values, inside, back)   which paint is the thing. A rough trace is enough: the outline settles
                           on the painted edge, pale paint inside it stays with the thing, and the
                           background's share is taken out of the edge pixels, so no halo travels.

Both work on premultiplied RGBA (floats, 0..255), the trace and the hole as bool masks.
"""

import math

import numpy as np
from scipy import ndimage

from . import matte

ANGLES = 24                 # directions, over half a turn
SOFT = 5.0                  # how sharply the direction with the closest ends wins


def _ease(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def behind(values, hole, avoid=None):
    """`values` with the hole filled. `avoid`: other things, not to be smeared into it.

    A thing alone on a clear layer has nothing behind it: where most of what is left is
    clear, there is nothing past the edges either, and nothing is made up.
    """
    rest = values[..., 3][~hole]
    if (values[..., 3] == 0).any() and (not rest.size or (rest == 0).mean() > 0.5):
        avoid = None if avoid is None else np.pad(avoid, 1)
        return _across(np.pad(values, ((1, 1), (1, 1), (0, 0))), np.pad(hole, 1), avoid)[1:-1, 1:-1]
    return _across(values, hole, avoid)


def _ends(values, known, ys, xs, uy, ux):
    """For the pixels (ys, xs), the first known pixel each way along (uy, ux): (colours, distances).

    The picture is sheared so that the direction runs along its rows, where "the last known
    one so far" is a running maximum: one pass, however wide the gap.
    """
    if abs(uy) > abs(ux):                                           # steep: turn the picture instead
        values, known, ys, xs, uy, ux = values.swapaxes(0, 1), known.T, xs, ys, ux, uy
    h, w = known.shape
    slope = uy / ux
    columns = np.arange(w, dtype=np.int32)
    shift = np.rint(columns * slope).astype(np.int32)
    low, high = -int(shift.max()), h - int(shift.min())
    lines = np.arange(low, high, dtype=np.int32)[:, None] + shift   # the row of line i in column x
    seen = (lines >= 0) & (lines < h)
    seen &= known[np.clip(lines, 0, h - 1), columns]
    before = np.maximum.accumulate(np.where(seen, columns, -1), axis=1)
    after = np.minimum.accumulate(np.where(seen, columns, w)[:, ::-1], axis=1)[:, ::-1]
    line = ys - shift[xs] - low
    length = math.hypot(1.0, slope)
    for found in (after[line, xs], before[line, xs]):
        there = (found >= 0) & (found < w)
        col = np.where(there, found, 0)
        row = np.clip(line + low + shift[col], 0, h - 1)
        yield np.where(there[:, None], values[row, col], 0.0), np.where(there, np.abs(found - xs) * length, np.inf)


def _across(values, hole, avoid):
    if not hole.any() or hole.all():
        return values.copy()
    ys, xs = np.nonzero(hole)
    blind = hole if avoid is None else hole | avoid
    if blind.all():
        blind = hole
    n = ys.size
    end = np.zeros((2, ANGLES, n, values.shape[2]), np.float32)
    far = np.full((2, ANGLES, n), np.inf, np.float32)
    for a in range(ANGLES):
        t = np.pi * a / ANGLES
        for side, (colour, distance) in enumerate(_ends(values, ~blind, ys, xs, math.sin(t), math.cos(t))):
            end[side, a], far[side, a] = colour, distance
    both = np.isfinite(far[0]) & np.isfinite(far[1])
    d0, d1 = (np.where(np.isfinite(d), d, 1e6) for d in far)
    mix = (end[0] * d1[..., None] + end[1] * d0[..., None]) / (d0 + d1)[..., None]
    apart = np.abs(end[0] - end[1]).max(axis=2)
    cost = np.where(both, apart + 0.08 * (d0 + d1), 400.0 + np.minimum(d0, d1))
    weight = np.exp(-(cost - cost.min(axis=0)) / SOFT)
    total = weight.sum(axis=0)
    out = values.astype(np.float32).copy()
    out[ys, xs] = (mix * weight[..., None]).sum(axis=0) / total[:, None]
    depth = ndimage.distance_transform_edt(hole)[ys, xs]
    for i in range(10):              # take the grain off; deep inside, where the directions fan out, more
        deep = depth > 2 * i - 2
        out[ys[deep], xs[deep]] = ndimage.uniform_filter(out, (3, 3, 1) if i < 4 else (5, 5, 1))[ys[deep], xs[deep]]
    return out


def hub(inside, pivot_xy):
    """The round middle of a turning thing, which can stay put: empty unless it is small."""
    y, x = np.mgrid[:inside.shape[0], :inside.shape[1]] + 0.5
    from_pivot = np.hypot(x - pivot_xy[0], y - pivot_xy[1])
    if not inside.any() or inside.all():
        return np.zeros_like(inside)
    round_part = from_pivot[~inside].min()
    if round_part >= 0.25 * from_pivot[inside].max():              # a wheel or a disc: all of it turns
        return np.zeros_like(inside)
    return from_pivot < round_part


def cut(values, inside, back, grow=3):
    """(premultiplied RGBA of the thing alone, its coverage) from a trace and what lies behind it.

    Sure of being the thing: the trace's middle where it differs from what is behind,
    and anything far from the outline. Sure of not being it: beyond the trace. The
    pixels between go with whichever they can reach without crossing an edge.
    """
    colour = values[..., :3].astype(np.float32)
    apart = np.abs(values - back).max(axis=2).astype(np.float32)
    reach = ndimage.binary_dilation(inside, iterations=grow)
    depth = ndimage.distance_transform_edt(inside)
    typical = float(np.percentile(apart[inside], 60)) if inside.any() else 0.0
    strong = max(10.0, 0.5 * typical)
    ridge = inside & (depth >= np.maximum(ndimage.maximum_filter(depth, 5) - 0.01, 2.0))
    core = ndimage.binary_erosion(inside, iterations=grow) & (apart > strong)
    thing = core | (ridge & (apart > 0.6 * strong)) | (inside & (depth > 4 * grow))
    if not thing.any():
        thing = ridge if ridge.any() else inside
    other = ~reach | (~inside & (apart < 0.5 * strong))
    other &= ~thing
    lean = np.where(inside, _ease((apart - 6.0) / strong), 0.0).astype(np.float32)
    share = matte._random_walker(colour, thing, other, lean, sigma=max(5.0, 0.4 * strong))
    share[thing] = 1.0
    share[other] = 0.0
    share = ndimage.gaussian_filter(share.astype(np.float32), 0.9)     # an outline, not every speckle of it
    cover = _ease((share - 0.25) / 0.5).astype(np.float32)
    cover[ndimage.binary_erosion(thing)] = 1.0
    cover[~reach] = 0.0
    alpha = cover[..., None]
    layer = np.clip(values - (1.0 - alpha) * back, 0.0, 255.0 * alpha)      # take the backdrop out of it
    layer[..., :3] = np.minimum(layer[..., :3], layer[..., 3:4])
    return layer, cover
