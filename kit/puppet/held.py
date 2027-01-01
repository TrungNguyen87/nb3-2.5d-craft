"""Arms that hold something, found by outline and paint. rig.propose() asks here before it draws an arm's box.

Held clear of the body, an arm and what is in its hand stick out of the figure as one limb: joined to it
at shoulder height by one narrow join, as thick there as a wrist or a sleeve, reaching much further than
an empty arm, with a bare hand or arm to be seen, and painted toward its end as something that is neither
that sleeve nor skin. Such a limb is traced whole, so that arm and thing turn as one stiff piece.
Whatever does not look exactly like that gets no answer here and keeps the plain box: a still arm is
better than a broken one. So does a thing with a second hand on it, bare or gloved, one whose paint runs
on into the body, one that goes off behind the head, and what has another bare hand beside it, which is
a scarf or a braid. Gloved hands cannot be told from a ribbon's end or a tail's, so they are not traced.
An arm that shows only from halfway down is traced from the shoulder that answers the other arm's.

Lengths given as shares are shares of the figure's height.
"""
import math

import numpy as np
from scipy import ndimage

BODY = 0.08             # a disc of this radius fits in the head and the trunk, not in an arm or a blade
THIN = 0.012            # scraps along the body's outline narrower than twice this are not a limb
REACH = 0.38            # from the shoulder to the fingertips an empty arm is shorter than this
JOIN = (-0.15, 0.24)    # where the middle of the join may lie, below the neck
ARMPIT = (-0.08, 0.31)  # and the lowest of it
EYES = (-0.02, 0.38)    # and its middle below the eyes, when there are eyes
NARROW = 0.12           # no point of the join is further from its middle
TOUCH = 0.15            # nor any other place where arm meets body (a sleeve on a belt is near the
ELSEWHERE = 0.35        # shoulder and small, a second hand on the same thing is neither)
WRIST = 0.07            # an arm is this thick beside the join; a staff, a pole or a strap is not
HANDS = 0.22            # a limb that sets out for a point of the middle lower down is held in front
UNEVEN = 1.35           # hand, guard and blade are not one width; a ribbon, a tail or a bare blade is
LOW = 0.13              # a joint further below the neck than this is down the arm, not at the shoulder
SLIM = 0.06             # no thicker than this is a shaft, a blade or a string, not an arm
ASIDE = 0.14            # a hand this far to one side of the middle is that side's own
THING = 0.045           # what is held is at least this big, as the side of a square,
SHARE = 0.12            # and this much of the far half of the limb
RUNS = 0.055            # its paint runs no further than this into the body
PALM = (0.04, 0.14)     # a hand, as the side of a square
ACROSS = 0.04           # this much bare arm on the line past the joint is one reaching to the thing
EIGHT = np.ones((3, 3), bool)
FOUR = ndimage.generate_binary_structure(2, 1)


def held_arms(rgba, solid, height, neck, eyes, face=None):
    """{"left" or "right": (pivot, polygon)} for each arm that plainly holds something clear of the body.

    rgba: the picture; solid: the figure's pixels; height and neck: the figure's height and the row of
    its neck; eyes: the rig's eyes, maybe none; face: the box found round the face by its colour, if any.
    """
    H = float(height)
    rows, cols = np.nonzero(solid)
    margin = int(0.06 * H) + 4
    y0, x0 = max(0, int(rows.min()) - margin), max(0, int(cols.min()) - margin)
    box = (slice(y0, rows.max() + margin + 1), slice(x0, cols.max() + margin + 1))
    mask, alpha, neck = solid[box], rgba[..., 3][box], neck - y0
    eyes = [(e["center"][0] - x0, e["center"][1] - y0, max(e["radius"])) for e in eyes]
    face = face and (face[0] - x0, face[1] - y0, face[2] - x0, face[3] - y0)

    body = _largest(_opening(mask, BODY * H))
    trunk = body[int(neck):int(neck + 0.2 * H) + 1]
    if not trunk.any():
        return {}
    middle = float(np.median(np.nonzero(trunk)[1]))

    # each limb is a core thick enough to count, with what of the rest lies nearest to it
    rest = mask & ~body
    cores, _ = ndimage.label(_opening(rest, THIN * H), EIGHT)
    sizes = np.bincount(cores.ravel())
    sizes[0] = 0
    cores[sizes[cores] < (0.05 * H) ** 2] = 0
    if not cores.any():
        return {}
    clear = (ndimage.distance_transform_edt(~body) > THIN * H) | \
        (ndimage.distance_transform_edt(cores == 0) <= 0.03 * H)     # not a sliver running round the body
    owner = _spread(cores, rest & clear)[0]

    colour = _lab(rgba[box][..., :3]) * (0.5, 1.0, 1.0)     # light and shade say less than hue what a thing is
    skin = _skin(colour, mask, eyes, face)
    bare = skin if skin.any() else _flesh(rgba[box][..., :3]) & mask     # no face to go by: any flesh tone
    inner = ndimage.binary_erosion(mask, iterations=2)                   # not the blurred rim
    beside = ndimage.binary_dilation(body, EIGHT, iterations=2)
    ground = rows.max() - y0
    found, low = {}, {}             # per side: traced, and clear of the body only halfway down
    for i in np.unique(owner[owner > 0]):
        limb = owner == i
        if limb.sum() < (0.1 * H) ** 2 or not (limb & beside).any():
            continue
        limb = _without_slivers(limb, body, beside, H)
        judged = _judge(limb, limb & beside, mask, H, neck, middle, eyes)
        if not judged:
            continue
        side, pivot, line = judged
        if (bare & limb & inner).sum() < (PALM[0] * H) ** 2:
            continue                    # no hand or bare arm: cloth, hair, a tail, or a glove not told from them
        join = limb & beside
        thing, steps, sleeve = _thing(limb, join, inner, colour, skin, H)
        if thing is None or _runs_on(thing, limb, mask, colour, skin, H):   # an empty arm; two hands on it
            continue
        if (_runs_in(thing, limb, join, inner, colour, sleeve, H)           # it goes behind the head or a beard
                or _into_head(thing, limb, mask, neck, H) or _strung(limb, join, rest, beside, colour, sleeve, neck, H)):
            continue
        flesh = ndimage.binary_opening(bare & body)
        gloves = _gloves(colour, body & ~limb, limb & inner & ~skin, sleeve, H)
        shaft = limb & inner & ~_opening(limb, 0.5 * SLIM * H)         # what is slim in it, if anything
        if (_second_hand(limb, steps, flesh, gloves, neck, line[0], H)      # two hands on it
                or _carries_on(rest & ~limb, beside, line, shaft, colour, H, ground, skin)):
            continue
        if _other_hand(bare & mask & ~limb, side, middle, neck, ground, H):  # a scarf or a braid, not the arm
            continue
        kind = low if pivot[1] - neck > LOW * H else found
        kind.setdefault(side, []).append((limb, join, pivot))

    # an arm that shows only from halfway down (under a scarf or a cape) is traced from the shoulder
    # that answers the other arm's
    for side, other in (("left", "right"), ("right", "left")):
        if side not in found and len(low.get(side, [])) == 1 and len(found.get(other, [])) == 1:
            taken = low[side][0][0] | found[other][0][0]
            grown = _from_shoulder(low[side][0], found[other][0], _axis(mask & ~taken, eyes, neck, ground, H),
                                   1 if side == "right" else -1, mask, H)
            if grown:
                found[side] = [grown]

    out = {}
    for side, limbs in found.items():
        if len(limbs) != 1:                             # two on one side: which of them is the arm?
            continue
        limb, _, (px, py) = limbs[0]
        out[side] = ([round(float(px) + x0, 1), round(float(py) + y0, 1)],
                     [[int(x + x0), int(y + y0)] for x, y in _outline(limb, alpha, mask, H)])
    return out


def _without_slivers(limb, body, beside, H):
    """The limb without thin strips that only run along the body, away from its joint: a crease, or a
    bit of cape that shows between arm and trunk. A thin thing that goes off from the body stays."""
    labels, n = ndimage.label(limb & ~_opening(limb, 0.008 * H), EIGHT)
    if n:
        which = np.arange(1, n + 1)
        along = ndimage.maximum(ndimage.distance_transform_edt(~body), labels, which) <= 0.02 * H
        apart = ndimage.minimum(ndimage.distance_transform_edt(~_largest(limb & beside)), labels, which) > 0.05 * H
        limb = limb & ~np.isin(labels, which[along & apart])
    return _largest(limb)


def _judge(limb, join, mask, H, neck, middle, eyes):
    """(side, pivot, (join, direction)) when this limb is an arm with something in its hand, else None."""
    if not join.any():
        return None
    main = _largest(join)
    jy, jx = np.nonzero(main)
    rx, ry = jx.mean(), jy.mean()
    ay, ax = np.nonzero(join)
    if np.hypot(ax - rx, ay - ry).max() > TOUCH * H or ax.size - jx.size > ELSEWHERE * jx.size:
        return None                                                     # two hands hold it
    y, x = np.nonzero(limb)
    far = np.hypot(x - rx, y - ry)
    if far.max() < REACH * H:                                           # an empty arm, an ear, a boot
        return None
    if not (JOIN[0] * H <= ry - neck <= JOIN[1] * H and ARMPIT[0] * H <= jy.max() - neck <= ARMPIT[1] * H):
        return None
    if eyes and not EYES[0] * H <= ry - sum(e[1] for e in eyes) / len(eyes) <= EYES[1] * H:
        return None
    if np.hypot(jx - rx, jy - ry).max() > NARROW * H:
        return None
    side = "left" if x.mean() < middle else "right"
    out = -1 if side == "left" else 1
    if out * (rx - middle) <= 0:
        return None
    steps = _spread(main.astype(np.int32), limb)[1]                    # how far along the limb, from the join
    near, off = int(0.02 * H), int(0.09 * H) + 1
    width = np.count_nonzero((steps >= near) & (steps < off)) / (off - near)
    if width < WRIST * H or not 0.02 <= x.size / mask.sum() <= 0.45:
        return None
    stretch = max(int(0.04 * H), 1)
    widths = np.bincount(steps[limb & (steps >= 0)] // stretch)[1:-2]   # not the join, nor the very tip
    if widths.size < 2 or widths.max() < UNEVEN * widths.min():
        return None                                                     # no telling arm from thing
    if ((np.abs(x - middle) < 0.05 * H) & (y > neck)).any():            # it lies across the trunk
        return None
    if any((np.hypot(x - ex, y - ey) < 2 * radius).any() for ex, ey, radius in eyes):
        return None
    pieces, n = ndimage.label(mask & ~limb, EIGHT)
    if n > 1 and np.sort(np.bincount(pieces.ravel())[1:])[-2] > (0.05 * H) ** 2:
        return None                                                     # something would be left loose
    tip = int(far.argmax())
    ux, uy = (x[tip] - rx) / far[tip], (y[tip] - ry) / far[tip]
    if out * ux < -0.35:                                                # it points back across the figure
        return None
    near = far <= 0.15 * H                                              # how it sets out from the body
    vx, vy = x[near].mean() - rx, y[near].mean() - ry
    span = max(math.hypot(vx, vy), 1e-6)
    if abs(vx) > 0.35 * span and ry + vy / vx * (middle - rx) - neck > HANDS * H:
        return None
    half = min(max(np.hypot(jx - rx, jy - ry).max(), 0.015 * H), 0.06 * H)
    back = 0.35 * half / span                       # the joint turns a little inside the body, as a shoulder does
    pivot = (rx - back * vx, ry - back * vy)
    return side, pivot, ((rx, ry), (ux, uy))


def _thing(limb, join, inner, colour, skin, H):
    """(thing, steps, sleeve): the pixels toward the end of the limb that are neither the paint of the
    sleeve by the joint nor bare skin, or None when they are too few to be something held (an empty
    arm); how many steps along the limb each pixel is from the joint; and the sleeve's colours."""
    joins, _ = ndimage.label(join, EIGHT)
    main = np.bincount(joins.ravel())[1:].argmax() + 1
    nearest = _spread(joins, limb)[0]
    steps = _spread((joins == main).astype(np.int32), limb)[1]
    by_joint = limb & inner & (nearest == main) & (steps >= 0) & (steps < 0.1 * H)
    thick = by_joint & _opening(limb, 0.03 * H)                         # not a shaft that passes there
    sleeve = _palette(colour[thick if thick.sum() > (0.03 * H) ** 2 else by_joint], 0.02)
    own = limb & inner & ~skin
    own[own] = ~_close(colour[own], sleeve, 14)
    far = limb & inner & (steps >= 0.5 * steps.max())
    thing = own & far
    return (thing if thing.sum() >= max((THING * H) ** 2, SHARE * far.sum()) else None), steps, sleeve


def _lie(thing):
    """(middle, direction): the line along which the thing lies."""
    y, x = np.nonzero(thing)
    cx, cy = x.mean(), y.mean()
    return (cx, cy), tuple(np.linalg.eigh(np.cov(np.stack([x - cx, y - cy])))[1][:, -1])


def _runs_in(thing, limb, join, inner, colour, sleeve, H):
    """Whether something slim of the limb meets the body somewhere else than at the shoulder: a shaft
    or a blade that goes up behind the head, a haft under a beard, a bow string. Turning the arm would
    cut it off there and leave the far end standing."""
    labels, n = ndimage.label(join, EIGHT)
    if n < 2:
        return False
    sizes = np.bincount(labels.ravel())[1:]
    deep = ndimage.distance_transform_edt(np.pad(limb, 1))[1:-1, 1:-1]      # half the limb's thickness
    (cx, cy), (ux, uy) = _lie(thing)
    for i in range(n):
        contact = labels == i + 1
        if i == sizes.argmax() or sizes[i] < 3:
            continue
        away = ndimage.distance_transform_edt(~contact)
        width = 2.0 * deep[limb & (away <= 0.05 * H)].max()
        py, px = np.nonzero(contact)
        on_line = abs((px.mean() - cx) * uy - (py.mean() - cy) * ux) <= 0.035 * H
        if not (width <= SLIM * H or on_line and width <= 1.6 * SLIM * H):    # an arm, a bracer
            continue
        near = limb & (away <= 0.02 * H)
        near = near & inner if (near & inner).any() else near
        if _close(colour[near], sleeve, 14).mean() <= 0.75:                  # not a fold of the sleeve
            return True
    return False


def _into_head(thing, limb, mask, neck, H):
    """Whether the thing's line, followed from its middle, goes from a slim part of the limb straight
    into the figure at the neck or above: a staff whose top the head hides."""
    (cx, cy), (ux, uy) = _lie(thing)
    for way in (1, -1):
        gap, seen = 0, False
        for far in range(int(0.8 * H)):
            x, y = int(round(cx + way * ux * far)), int(round(cy + way * uy * far))
            if not (0 <= x < mask.shape[1] and 0 <= y < mask.shape[0]):
                break
            if limb[y, x]:
                gap, seen = 0, True
                continue
            if not seen:
                continue
            gap += 1
            if gap > max(2, int(0.02 * H)):
                break
            if mask[y, x]:
                r = int(0.035 * H) + 1
                box = (slice(max(0, y - r), y + r + 1), slice(max(0, x - r), x + r + 1))
                near = limb[box]
                deep = ndimage.distance_transform_edt(np.pad(limb, 1))[1:-1, 1:-1][box]
                if y <= neck and near.any() and 2.0 * deep[near].max() < SLIM * H:
                    return True
                break
    return False


def _strung(limb, join, rest, beside, colour, sleeve, neck, H):
    """Whether a thread of other paint runs from the limb into the head: the string of a drawn bow, of
    which the limb leaves out the end that comes close to the face."""
    labels, _ = ndimage.label(rest, EIGHT)
    extra = np.isin(labels, np.unique(labels[limb])) & rest & ~limb
    pieces, n = ndimage.label(extra, EIGHT)
    if not n:
        return False
    deep = ndimage.distance_transform_edt(np.pad(extra, 1))[1:-1, 1:-1]
    far = ndimage.distance_transform_edt(~_largest(join))
    round_ = ndimage.binary_dilation(limb, EIGHT)
    for i, box in enumerate(ndimage.find_objects(pieces)):
        piece = pieces[box] == i + 1
        contact = piece & beside[box]
        if not contact.any() or not (piece & round_[box]).any():
            continue
        if (2.0 * deep[box][piece].max() <= 0.04 * H and far[box][contact].min() > 0.03 * H
                and np.nonzero(contact)[0].mean() + box[0].start < neck + 0.03 * H
                and _close(colour[box][piece], sleeve, 14).mean() < 0.5):
            return True
    return False


def _runs_on(thing, limb, mask, colour, skin, H):
    """Whether the thing's paint goes on from the limb into the body: the shaft of something that runs
    under the arm to a second hand or to the belt, which turning the arm would break off."""
    paint = _palette(colour[thing], 0.03)
    paint = paint[paint[:, 0] > 14]                             # shadow and outline are everywhere
    edge = np.zeros(mask.shape, bool)                           # where the paint changes sharply
    jump = (np.diff(colour, axis=0) ** 2).sum(axis=-1) > 14 ** 2
    edge[:-1] |= jump
    edge[1:] |= jump
    jump = (np.diff(colour, axis=1) ** 2).sum(axis=-1) > 14 ** 2
    edge[:, :-1] |= jump
    edge[:, 1:] |= jump
    like = mask & ~skin & ~edge
    like[like] = _close(colour[like], paint, 10)
    seeds = like & limb & ndimage.binary_dilation(mask & ~limb, EIGHT, iterations=2)
    if not seeds.any():
        return False
    reached = ndimage.binary_propagation(seeds, EIGHT, mask=like) & ~limb
    return bool(reached.any()) and ndimage.distance_transform_edt(~limb)[reached].max() >= RUNS * H


def _gloves(colour, body, limb, sleeve, H):
    """The places on the body painted like something on the limb, hafts and outlines shaved off: where
    a second glove would show. What is painted like the sleeve is no sign of one: the other sleeve is."""
    paint = _palette(colour[limb], 0.04)
    paint = paint[~_close(paint, sleeve, 14)]
    like = body.copy()
    like[body] = _close(colour[body], paint[paint[:, 0] > 4], 10)
    return _opening(like, 0.028 * H)


def _second_hand(limb, steps, skin, gloves, neck, at, H):
    """Whether a hand lies on the body in line with the limb and near its joint: another hand on the
    same shaft, with the chest or the belt behind it. Or a bare arm reaches across that line to it.
    skin and gloves: what on the body may be a hand, bare or gloved."""
    y, x = np.nonzero(limb & (steps >= 0.3 * steps.max()))
    cx, cy = x.mean(), y.mean()
    ux, uy = np.linalg.eigh(np.cov(np.stack([x - cx, y - cy])))[1][:, -1]
    for some in (skin, gloves):
        some = some.copy()
        some[:max(0, int(neck + 0.08 * H))] = False             # the face and the throat
        labels, _ = ndimage.label(some, EIGHT)
        for i, box in enumerate(ndimage.find_objects(labels), 1):
            spot = _hand_like(labels[box] == i, box, 7, 0.45, H)
            if (spot and abs((spot[0] - cx) * uy - (spot[1] - cy) * ux) <= 0.06 * H
                    and math.hypot(spot[0] - at[0], spot[1] - at[1]) <= 0.35 * H):
                return True
    start = (at[0] - cx) * ux + (at[1] - cy) * uy       # on along the line, from the joint into the body
    if start < 0:
        ux, uy, start = -ux, -uy, -start
    along = np.arange(start, start + 0.22 * H)[:, None]  # short of the other side of the body
    across = np.arange(-0.02 * H, 0.02 * H + 0.5)
    px = np.clip(np.round(cx + along * ux - across * uy).astype(int), 0, limb.shape[1] - 1)
    py = np.clip(np.round(cy + along * uy + across * ux).astype(int), 0, limb.shape[0] - 1)
    arm = _opening(skin, 0.025 * H)                     # skin as thick as an arm, not a speck
    arm[:max(0, int(neck + 0.04 * H))] = False          # an arm may cross high on the chest
    yy, xx = np.ogrid[:limb.shape[0], :limb.shape[1]]
    arm &= np.hypot(xx - at[0], yy - at[1]) > 0.09 * H  # not the limb's own root
    return bool(arm[py, px].any(axis=1).sum() >= ACROSS * H)


def _hand_like(patch, box, longest, filled, H):
    """The middle (x, y) of this patch when it has the size and the shape of a hand, else None.
    longest: how much longer than broad it may be, as a ratio of variances (a strap, a seam is long)."""
    size = int(patch.sum())
    if not (PALM[0] * H) ** 2 <= size <= (PALM[1] * H) ** 2:
        return None
    py, px = np.nonzero(patch)
    short, long = np.linalg.eigvalsh(np.cov(np.stack([px, py])))
    full = ndimage.binary_fill_holes(patch).sum() / (4 * math.pi * math.sqrt(max(short * long, 0)) + 1)
    if long > longest * short or full < filled:
        return None
    return px.mean() + box[1].start, py.mean() + box[0].start


def _other_hand(skin, side, middle, neck, ground, H):
    """Whether a bare hand shows on this side of the figure apart from the limb: then the limb is not
    that side's arm, but a scarf, a braid or a tail painted much like skin.
    skin: the pixels painted like skin, the limb's own left out."""
    out = -1 if side == "left" else 1
    labels, _ = ndimage.label(ndimage.binary_opening(skin), EIGHT)
    for i, box in enumerate(ndimage.find_objects(labels), 1):
        spot = _hand_like(labels[box] == i, box, 4, 0.55, H)
        if spot and out * (spot[0] - middle) >= ASIDE * H and neck + 0.1 * H <= spot[1] <= ground - 0.1 * H:
            return True
    return False


def _axis(body, eyes, neck, ground, H):
    """The column the figure is built about, from between the eyes, the middle of the head's top and
    the middle of the feet, or None when they do not agree. body: the figure without the arms in
    question."""
    found = [sum(e[0] for e in eyes) / len(eyes)] if eyes else []
    for band in (body[:max(1, int(neck - 0.1 * H))], body[max(0, int(ground - 0.12 * H)):]):
        cols = np.nonzero(band.any(axis=0))[0]
        if cols.size:
            found.append((cols.min() + cols.max()) / 2.0)
    if not found or max(found) - min(found) > 0.1 * H:
        return None
    return float(np.median(found))


def _from_shoulder(low, other, axis, out, mask, H):
    """The arm that is clear of the body only halfway down, carried up to the shoulder that answers
    the other arm's across the figure. The other arm, mirrored and slid onto this one, says which
    paint on the way is arm. Returns (limb, join, pivot), or None when the two are not alike enough."""
    limb, join, _ = low
    if axis is None:
        return None
    ys, xs = np.nonzero(other[0])
    xs = np.round(2 * axis - xs).astype(int)
    cut_y, cut_x = np.nonzero(_largest(join))                       # where the limb leaves the body
    jx, jy = cut_x.mean(), cut_y.mean()
    reach = int(0.07 * H)
    near = np.hypot(np.arange(mask.shape[1])[None, :] - jx, np.arange(mask.shape[0])[:, None] - jy) <= 0.2 * H
    wide = np.pad(np.zeros_like(mask), reach)
    there = (xs >= -reach) & (xs < mask.shape[1] + reach)
    wide[ys[there] + reach, xs[there] + reach] = True
    twin, fit = None, 1.0               # the share of what should agree that does not, at the best slide
    part = max(int((limb & near).sum()), 1)
    for dy in range(-reach, reach + 1, max(1, int(0.006 * H))):
        for dx in range(-reach, reach + 1, max(1, int(0.006 * H))):
            slid = wide[reach - dy:reach - dy + mask.shape[0], reach - dx:reach - dx + mask.shape[1]]
            off = (np.count_nonzero(slid & near & ~mask) + np.count_nonzero(limb & near & ~slid)) / part
            if off < fit:
                twin, fit, shift = slid, off, (dx, dy)
    if twin is None or fit > 0.25:
        return None
    px, py = 2 * axis - other[2][0] + shift[0], other[2][1] + shift[1]
    if not (0 <= px < mask.shape[1] - 0.5 and 0 <= py < mask.shape[0] - 0.5 and mask[int(py), int(px)]):
        return None
    long = math.hypot(jx - px, jy - py)
    if out * (jx - px) <= 0 or jy < py or long > 0.25 * H:
        return None
    yy, xx = np.ogrid[:mask.shape[0], :mask.shape[1]]
    round_ = (np.hypot(xx - px, yy - py) <= long + 0.04 * H) & (out * (xx - axis) > 0.02 * H)
    twin = ndimage.binary_dilation(twin, EIGHT, iterations=max(1, int(0.008 * H)))
    across = lambda x, y: (y - jy) * (jx - px) / long - (x - jx) * (jy - py) / long
    low_side, high_side = np.percentile(across(cut_x, cut_y), [1, 99])
    wide_as = (across(xx, yy) >= low_side - 0.012 * H) & (across(xx, yy) <= high_side + 0.012 * H)
    grown = _largest(limb | (mask & twin & round_ & wide_as & ~other[0]))   # no broader than at the cut
    if (grown & ~limb).sum() > limb.sum() or not grown[np.hypot(xx - px, yy - py) <= 0.04 * H].any():
        return None
    return grown, join, (px, py)


def _skin(colour, mask, eyes, face):
    """The pixels painted like the face, or none when the face was not found."""
    if eyes:
        yy, xx = np.ogrid[:mask.shape[0], :mask.shape[1]]
        ring = np.zeros_like(mask)                              # just round the eyes is face
        for x, y, radius in eyes:
            away = np.hypot(xx - x, yy - y)
            ring |= (away > 1.6 * radius) & (away < 2.6 * radius)
        sample = colour[ring & mask]
    elif face:
        sample = colour[max(0, face[1]):face[3], max(0, face[0]):face[2]].reshape(-1, 3)
    else:
        sample = colour[:0].reshape(-1, 3)
    if not len(sample) or np.median(sample[:, 0]) < 12:      # none, or the dark under a hood or a helm
        return np.zeros_like(mask)
    off = (colour - np.median(sample, axis=0)) * (0.6, 1.0, 1.0)
    return mask & ((off ** 2).sum(axis=-1) < 12 ** 2)


def _flesh(rgb):
    """The pixels of any flesh tone, for a figure whose face was not found. Leather and fair hair pass
    as well, so this is only good for telling that there may be a hand."""
    c = rgb.astype(np.float32)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    high, low = c.max(axis=-1), c.min(axis=-1)
    saturation = (high - low) / np.maximum(high, 1)
    hue = np.where((r >= g) & (g >= b) & (high > low), 60 * (g - b) / np.maximum(high - low, 1), 400)
    return (hue >= 8) & (hue <= 33) & (saturation >= 0.22) & (saturation <= 0.68) & (high >= 110)


def _carries_on(others, beside, line, shaft, colour, H, ground, skin):
    """Whether a short thin end sticks out on the far side of the body, in line with the limb and
    pointing on along that line: the pommel of something that runs right through, held by another
    hand. A leg, or an empty arm that hangs there, is thicker than that or ends in a bare hand. An
    end in line with a shaft the limb holds, and painted like it, may be shorter: its butt."""
    (rx, ry), (ux, uy) = line
    lines = [(rx, ry, ux, uy, 0.05, None)]     # (a point on it, its direction, the least length, the paint)
    if shaft.sum() > (0.03 * H) ** 2:
        (sx, sy), (vx, vy) = _lie(shaft)
        y, x = np.nonzero(shaft)
        long = np.ptp(np.percentile((x - sx) * vx + (y - sy) * vy, [2, 98]))
        if long > 0.15 * H and np.abs((x - sx) * vy - (y - sy) * vx).mean() < 0.02 * H:    # one straight shaft
            way = 1 if (sx - rx) * vx + (sy - ry) * vy > 0 else -1
            paint = _palette(colour[shaft], 0.04)
            lines.append((sx, sy, way * vx, way * vy, 0.03, paint[paint[:, 0] > 14]))
    labels, _ = ndimage.label(others, EIGHT)
    for i, box in enumerate(ndimage.find_objects(labels), 1):
        stub = labels[box] == i
        if stub.sum() < (0.025 * H) ** 2:
            continue
        y, x = np.nonzero(stub)
        x, y = x + box[1].start, y + box[0].start
        join = stub & beside[box]
        if not join.any() or y.max() > ground - 0.03 * H:       # nothing of the sword: a leg
            continue
        if 2 * ndimage.distance_transform_edt(np.pad(stub, 1)).max() > 0.065 * H:
            continue                                            # as thick as an arm
        jy, jx = np.nonzero(join)
        jx, jy = jx.mean() + box[1].start, jy.mean() + box[0].start
        reach = np.hypot(x - jx, y - jy)
        length = reach.max()
        end = reach > length - 0.03 * H
        if skin[y[end], x[end]].mean() > 0.3:                   # a bare hand
            continue
        for px, py, ux, uy, least, paint in lines:
            if paint is not None and _close(colour[box][stub], paint, 12).mean() < 0.5:
                continue
            heading = math.atan2(y.mean() - jy, x.mean() - jx) - math.atan2(-uy, -ux)
            along = (x - rx) * ux + (y - ry) * uy
            across = np.abs((x - px) * uy - (y - py) * ux)
            if (least * H <= length <= 0.25 * H and math.cos(heading) > 0.8
                    and ((along < -0.1 * H) & (across < 0.05 * H)).sum() > (0.02 * H) ** 2):
                return True
    return False


def _outline(limb, alpha, mask, H):
    """The limb as a polygon: loose round its paint where nothing else is, tight against the body."""
    away = ndimage.distance_transform_edt(~limb)
    mine = away < ndimage.distance_transform_edt(~(mask & ~limb))
    edge = ~mask & mine & ((away <= 0.012 * H) | ((alpha > 8) & (away <= 0.05 * H)))    # glows go along
    region = _largest(ndimage.binary_fill_holes(limb | edge), FOUR)
    return _simplify(_trace(region), max(1.0, 0.004 * H))


def _lab(rgb):
    """sRGB as CIE Lab, in which distances are near how different two paints look."""
    c = rgb.astype(np.float32) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4339, 0.3762, 0.1899], [0.2126, 0.7152, 0.0722], [0.0177, 0.1095, 0.8728]],
                       np.float32).T
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def _palette(colours, share):
    """The colours that make up at least this share of the pixels."""
    if not len(colours):
        return np.zeros((0, 3))
    _, which, count = np.unique(np.floor(colours / 6.0).astype(np.int32), axis=0, return_inverse=True,
                                return_counts=True)
    which = which.ravel()
    means = np.stack([np.bincount(which, colours[:, i]) for i in range(3)], axis=1) / count[:, None]
    return means[count >= max(3, share * len(colours))]


def _close(colours, palette, reach):
    """Which colours are within reach of one of the palette's."""
    close = np.zeros(len(colours), bool)
    for one in palette:
        close |= ((colours - one) ** 2).sum(axis=1) <= reach ** 2
    return close


def _opening(mask, reach):
    """mask opened with a disc: all that a disc of this radius, kept inside it, can cover."""
    deep = ndimage.distance_transform_edt(np.pad(mask, 2)) > reach
    if not deep.any():
        return np.zeros_like(mask)
    return (ndimage.distance_transform_edt(~deep) <= reach)[2:-2, 2:-2] & mask


def _largest(mask, structure=EIGHT):
    labels, n = ndimage.label(mask, structure)
    if n < 2:
        return mask
    return labels == np.bincount(labels.ravel())[1:].argmax() + 1


def _spread(seeds, mask):
    """Grow the labelled seeds through the mask, one pixel at a time (corners count): (each pixel's
    nearest label, how many steps away it is; -1 where none arrives)."""
    wide = seeds.shape[1] + 2
    labels = np.pad(seeds, 1).ravel()
    inside = np.pad(mask, 1).ravel()
    steps = np.full(labels.shape, -1, np.int32)
    front = np.flatnonzero(labels)
    steps[front] = 0
    around = np.array([-wide - 1, -wide, -wide + 1, -1, 1, wide - 1, wide, wide + 1])
    step = 0
    while front.size:
        step += 1
        near = (front[:, None] + around).ravel()
        value = np.repeat(labels[front], len(around))
        free = inside[near] & (labels[near] == 0)
        front, first = np.unique(near[free], return_index=True)
        labels[front] = value[free][first]
        steps[front] = step
    shape = (seeds.shape[0] + 2, wide)
    return labels.reshape(shape)[1:-1, 1:-1], steps.reshape(shape)[1:-1, 1:-1]


def _trace(mask):
    """The outline of a mask in one piece, without holes, as the pixel corners where it turns."""
    m = np.pad(mask, 1)
    y = int(np.argmax(m.any(axis=1)))
    x = int(np.argmax(m[y]))
    start, (dx, dy), points = (x, y), (1, 0), []
    while True:
        x, y = x + dx, y + dy
        rx, ry = -dy, dx                                    # to the right of the way, where the inside is
        if not m[y if dy + ry > 0 else y - 1, x if dx + rx > 0 else x - 1]:
            points.append((x - 1, y - 1))
            dx, dy = rx, ry
        elif m[y if dy - ry > 0 else y - 1, x if dx - rx > 0 else x - 1]:
            points.append((x - 1, y - 1))
            dx, dy = -rx, -ry
        if (x, y) == start and (dx, dy) == (1, 0):
            return points


def _simplify(points, tolerance):
    """A closed outline with fewer corners, none of the dropped ones further off than tolerance."""
    ring = np.array(points + points[:1], float)
    split = int(np.argmax(((ring - ring[0]) ** 2).sum(axis=1)))
    keep = np.zeros(len(ring), bool)
    keep[[0, split, len(ring) - 1]] = True
    spans = [(0, split), (split, len(ring) - 1)]
    while spans:
        a, b = spans.pop()
        if b <= a + 1:
            continue
        (px, py), (qx, qy) = ring[a], ring[b]
        x, y = ring[a + 1:b].T
        length = math.hypot(qx - px, qy - py)
        off = np.abs((qx - px) * (y - py) - (qy - py) * (x - px)) / length if length else np.hypot(x - px, y - py)
        i = int(off.argmax())
        if off[i] > tolerance:
            keep[a + 1 + i] = True
            spans += [(a, a + 1 + i), (a + 1 + i, b)]
    return [(int(x), int(y)) for x, y in ring[keep][:-1]]
