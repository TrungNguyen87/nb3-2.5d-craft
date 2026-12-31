"""Take a picture off its backdrop without changing it.

The promise of this module: put the layers back over the backdrop and you get the
original pixels again (to within rounding). Three layers come out of a picture:

    figure    the thing itself, with soft anti-aliased edges and real transparency
    shadow    the soft contact shadow on the floor, if the picture has one
    backdrop  the empty studio behind them (flat colour or a gentle gradient)

It copes with painted art on flat white or magenta, and with product-style
renders on off-white gradients, including white hair against a white backdrop.
"""

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage, sparse
from scipy.sparse.linalg import cg, spsolve

ALPHA_FLOOR = 3.0 / 255.0
LUMA = np.array([0.299, 0.587, 0.114], np.float32)
KEY_SPREAD = 128.0      # a backdrop whose channels differ by more than this is a key colour (magenta, green)


def load_rgba(path):
    """(rgb float32 0..255, alpha float32 0..1 or None if the file is opaque)."""
    im = ImageOps.exif_transpose(Image.open(path))          # a JPEG may be stored on its side
    if im.mode.startswith(("I", "F")):                      # 16 bit grey: convert() would clip it to white
        grey = np.asarray(im, np.float32)
        grey = grey / 257.0 if grey.max() > 255 else grey
        return np.repeat(np.clip(grey, 0, 255)[..., None], 3, axis=2), None
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        a = np.asarray(im.convert("RGBA"), np.float32)
        if (a[..., 3] < 250).mean() > 0.01:
            return a[..., :3].copy(), a[..., 3] / 255.0
        return a[..., :3].copy(), None
    return np.asarray(im.convert("RGB"), np.float32), None


def parse_colour(value):
    """"#rrggbb", "#rgb" or (r, g, b) as a float array."""
    if not isinstance(value, str):
        return np.asarray(value, np.float32)
    digits = value.strip().lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    if len(digits) != 6 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        raise ValueError(f"{value!r} is not a colour: write it as #rrggbb, e.g. #ffffff or #ff00ff")
    return np.array([int(digits[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def to_hex(colour):
    return "#%02x%02x%02x" % tuple(int(min(255, max(0, round(float(x))))) for x in colour[:3])


# ------------------------------------------------------------------ backdrop

def _ring(h, w, share=0.02):
    k = max(2, int(min(h, w) * share))
    m = np.zeros((h, w), bool)
    m[:k] = m[-k:] = True
    m[:, :k] = m[:, -k:] = True
    return m


def fit_backdrop(rgb):
    """The empty studio behind the subject, as a smooth colour field.

    Fits a gentle quadratic surface to the border, ignoring what sticks into it.
    Returns (field HxWx3, residuals of the border samples that agree with it).
    """
    h, w = rgb.shape[:2]
    ys, xs = np.nonzero(_ring(h, w, 0.04))
    step = max(1, len(ys) // 20000)
    ys, xs = ys[::step], xs[::step]
    u = xs / max(w - 1, 1) * 2 - 1
    v = ys / max(h - 1, 1) * 2 - 1
    A = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], 1)
    samples = rgb[ys, xs].astype(np.float64)
    bins = (samples // 16).astype(int) @ np.array([256, 16, 1])
    common = np.median(samples[bins == np.bincount(bins).argmax()], 0)     # the figure may fill the border
    keep = np.abs(samples - common).max(1) < 12
    if keep.mean() < 0.25:                                                 # a strong gradient: start wider
        keep = np.abs(samples - common).max(1) < 40
    if keep.sum() < 12:
        keep[:] = True
    for _ in range(4):
        coef, *_ = np.linalg.lstsq(A[keep], samples[keep], rcond=None)
        res = np.abs(A @ coef - samples).max(1)
        keep = res <= max(2.0, 2.5 * np.median(res[keep]) + 1.0)
        if keep.sum() < 12:
            keep = res <= np.percentile(res, 60)
    gx = np.arange(w) / max(w - 1, 1) * 2 - 1
    gy = np.arange(h) / max(h - 1, 1) * 2 - 1
    X, Y = np.meshgrid(gx, gy)
    terms = (np.ones_like(X), X, Y, X * X, X * Y, Y * Y)
    field = np.zeros((h, w, 3), np.float32)
    for c in range(3):
        field[..., c] = np.clip(sum(coef[i, c] * t for i, t in enumerate(terms)), 0, 255)
    return field, res[keep]


def _wrong_colour(rgb, given):
    """What to say when the backdrop colour a person gave is not the one round the picture, or None.

    The cut bears a colour about 10 levels off. Much further and the backdrop is taken for paint.
    """
    ring = rgb[_ring(*rgb.shape[:2])]
    right = np.abs(ring - given).max(axis=1) <= 10
    if right.mean() >= 0.1:                                    # the colour is there: paint runs off the edges
        return None
    rest = ring[~right]
    bins = (rest // 16).astype(int) @ np.array([256, 16, 1])
    actual = np.median(rest[bins == np.bincount(bins).argmax()], 0)
    if np.abs(actual - given).max() <= 64:                     # a near miss: the colour was read by eye
        return (f"--bg {to_hex(given)} is not the backdrop's colour, the border is {to_hex(actual)}: cut again "
                f"with --bg \"{to_hex(actual)}\", or leave --bg out")
    return (f"--bg {to_hex(given)} does not match the border of the picture, which shows {to_hex(actual)} most: "
            f"check the colour, or leave --bg out")


def colour_to_alpha(rgb, backdrop):
    """The smallest alpha that explains each pixel as some colour over the backdrop.

    Where the backdrop is nearly white, "brighter than it" is noise, not paint,
    so only darkening counts there (and the other way round near black).
    """
    out = np.zeros(rgb.shape[:2], np.float32)
    b_all = np.broadcast_to(backdrop, rgb.shape)
    for c in range(3):
        b, v = b_all[..., c], rgb[..., c]
        up = np.where(b < 200, (v - b) / np.maximum(255.0 - b, 1.0), 0.0)
        down = np.where(b > 55, (b - v) / np.maximum(b, 1.0), 0.0)
        out = np.maximum(out, np.where(v > b, up, down).astype(np.float32))
    return np.clip(out, 0.0, 1.0)


# ------------------------------------------------------------------ where is the subject

def _gradient(gray):
    s = ndimage.gaussian_filter(gray, 0.8)
    gy, gx = np.gradient(s)
    return np.hypot(gx, gy)


def _random_walker(colour, fg, bg, lean, sigma):
    """Probability that each undecided pixel belongs to the subject.

    Neighbours agree unless an edge separates them, so the boundary settles on the
    strongest edge between what is surely subject and what is surely backdrop.
    """
    h, w = fg.shape
    out = fg.astype(np.float32)
    unknown = ~(fg | bg)
    n = int(unknown.sum())
    if n == 0:
        return out
    index = np.full(h * w, -1, np.int64)
    flat_unknown = unknown.ravel()
    index[flat_unknown] = np.arange(n)
    pix = colour.reshape(-1, 3).astype(np.float32)
    known_value = fg.ravel().astype(np.float64)
    ids = np.arange(h * w).reshape(h, w)

    degree = np.zeros(n)
    rhs = np.zeros(n)
    rows, cols, vals = [], [], []
    for a, b in ((ids[:, :-1], ids[:, 1:]), (ids[:-1, :], ids[1:, :])):
        a, b = a.ravel(), b.ravel()
        near = flat_unknown[a] | flat_unknown[b]
        a, b = a[near], b[near]
        d2 = ((pix[a] - pix[b]) ** 2).sum(1)
        weight = np.exp(-d2 / (2.0 * sigma * sigma)) + 1e-5
        for p, q in ((a, b), (b, a)):
            mine = flat_unknown[p]
            i, j, wt = index[p[mine]], q[mine], weight[mine]
            np.add.at(degree, i, wt)
            other = index[j]
            inside = other >= 0
            rows.append(i[inside])
            cols.append(other[inside])
            vals.append(-wt[inside])
            np.add.at(rhs, i[~inside], wt[~inside] * known_value[j[~inside]])

    prior = lean.ravel()[flat_unknown].astype(np.float64)       # a gentle pull from colour alone
    gamma = 0.004
    degree += gamma
    rhs += gamma * prior
    rows.append(np.arange(n))
    cols.append(np.arange(n))
    vals.append(degree)
    A = sparse.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))
    if n <= 400_000:
        x = spsolve(A.tocsc(), rhs)
    else:
        precondition = sparse.diags(1.0 / A.diagonal())
        try:
            x, _ = cg(A, rhs, x0=prior, rtol=1e-4, maxiter=600, M=precondition)
        except TypeError:       # SciPy before 1.12, which requirements.txt allows, calls it tol
            x, _ = cg(A, rhs, x0=prior, tol=1e-4, atol=0.0, maxiter=600, M=precondition)
    flat = out.ravel()
    flat[flat_unknown] = np.clip(x, 0, 1)
    return flat.reshape(h, w)


def _touching_border(mask):
    labels, _ = ndimage.label(mask, structure=np.ones((3, 3)))
    edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    return np.isin(labels, edge[edge > 0])


def _components(mask):
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    sizes = ndimage.sum(mask, labels, np.arange(1, n + 1)) if n else np.zeros(0)
    return labels, sizes


def _spots(shape, points, radius):
    """Small discs around the points a person marked."""
    mask = np.zeros(shape, bool)
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    for x, y in points:
        x, y = int(round(float(x))), int(round(float(y)))
        if not (0 <= x < shape[1] and 0 <= y < shape[0]):
            raise ValueError(f"point {x},{y} is outside the {shape[1]}x{shape[0]} picture")
        mask |= (xx - x) ** 2 + (yy - y) ** 2 <= radius * radius
    return mask


def _marked_area(rgb, field, noise, points):
    """What a person asks to keep: a spot at each point, and the pale patch round it up to its outline.

    The patch grows from the point over smooth paint and stops at edges. The faintest edge that stops
    it is chosen as high as it can be without reaching the open backdrop, so a faint outline holds it
    and the backdrop is not flooded. In a grainy picture, soft shading is about as faint as the grain:
    it is no outline, or a floor shadow would hold the patch and let it fill a gap between the legs.
    """
    h, w = rgb.shape[:2]
    spot = max(3, int(0.004 * max(h, w)))
    spots = _spots((h, w), points, spot)
    area = spots.copy()
    if not len(points):
        return area
    away = np.abs(rgb - field).max(axis=2)
    bare = away <= 1.0 + noise
    backdrop = _touching_border(bare)
    beside = ndimage.binary_dilation(backdrop, np.ones((3, 3)))
    steep = np.max([_gradient(rgb[..., c]) for c in range(3)], axis=0)
    waiting = [(int(round(float(x))), int(round(float(y)))) for x, y in points]
    for level in (12.0, 8.0, 5.0, 3.5, 2.5, 1.8, 1.2, 0.8, 0.55, 0.35):
        if not waiting or level < 1.5 * noise:
            break
        labels, _ = ndimage.label((steep <= level) & ~backdrop)
        for x, y in list(waiting):
            ys, xs = np.nonzero(labels * _spots((h, w), [(x, y)], spot))
            if not ys.size:                 # the point sits on an edge: try a finer level
                continue
            near = np.argmin((xs - x) ** 2 + (ys - y) ** 2)
            patch = labels == labels[ys[near], xs[near]]
            if not (patch & beside).any():
                edge = (steep > level) & ~bare      # over its edge, but not on into what lies beyond
                area |= ndimage.binary_dilation(patch, iterations=3, mask=patch | edge)
                waiting.remove((x, y))
    # backdrop walled in by strong paint is a gap (a loop, between the legs), measured as the cut
    # measures it: only a point on it fills it, not one on the paint beside it
    tau = float(np.clip(noise + 2.0, 4.0, 14.0))
    pockets, _ = ndimage.label(ndimage.binary_opening((away <= tau + 1.0) & ~backdrop))
    sizes, boxes = np.bincount(pockets.ravel()), ndimage.find_objects(pockets)
    asked = {pockets[y, x] for x, y in ((int(round(float(x))), int(round(float(y)))) for x, y in points)
             if 0 <= x < w and 0 <= y < h}
    for i in set(np.unique(pockets[area])) - asked - {0}:
        box = tuple(slice(max(0, s.start - 5), s.stop + 5) for s in boxes[i - 1])
        comp = pockets[box] == i
        ring = ndimage.binary_dilation(comp, iterations=4) & ~ndimage.binary_dilation(comp)
        if sizes[i] >= max(24, h * w * 3e-5) and ring.any() and np.median(away[box][ring]) > max(30.0, 3 * tau):
            area[box] &= ~comp | spots[box]
    return area


def _floor_shade(rgb, field, tau, floor_from, smooth=True):
    """A floor shadow of any hue: the backdrop darkened, softly shaded, down where the feet stand."""
    k = (rgb * field).sum(axis=2) / np.maximum((field * field).sum(axis=2), 1.0)
    shade = (np.abs(rgb - k[..., None] * field).max(axis=2) <= 12.0) & (k > 0.55) & (k < 1.0 - 0.5 * tau / 255.0)
    if smooth:
        keyed = np.ptp(field.reshape(-1, 3).mean(axis=0)) > 80           # no paint looks like a shaded key
        grad = _gradient(rgb @ LUMA)
        shade &= (grad <= 3.0) | ((grad <= 7.0) & (keyed | (k >= 0.8)))
    shade[:floor_from] = False
    return shade


def _segment(rgb, field, noise, keep=(), face=True):
    """(solid subject mask, shadow-like pixels, tolerance used), judged from the edges."""
    h, w = rgb.shape[:2]
    area = h * w
    diff = rgb - field
    r = np.abs(diff).max(axis=2)
    chroma = diff.max(axis=2) - diff.min(axis=2)
    gray = rgb @ LUMA
    grad = _gradient(gray)
    tau = float(np.clip(noise + 2.0, 4.0, 14.0))

    bg_like = (r <= tau) & (grad <= 3.5)
    rough = ndimage.binary_opening((r > max(40.0, 4 * tau)), iterations=1)
    rows = np.nonzero(rough.any(axis=1))[0]
    floor_from = int(rows[0] + 0.55 * (rows[-1] - rows[0])) if rows.size else h // 2
    # the studio floor under the feet: neutral, light, shaded gently (no sharp edge inside it)
    shadow_like = (diff.mean(axis=2) < -0.5 * tau) & (chroma <= 16) & (r <= 110) & \
        ((grad <= 3.0) | ((grad <= 7.0) & (gray >= 205)))
    shadow_like[:floor_from] = False
    # magenta, green: their shadows are not grey. A shaded key colour is never paint, sharp edge or not.
    keyshade = np.zeros((h, w), bool)
    if np.ptp(field.reshape(-1, 3).mean(axis=0)) > 80:
        shadow_like |= _floor_shade(rgb, field, tau, floor_from)
        keyshade = _floor_shade(rgb, field, tau, floor_from, smooth=False)

    passable = bg_like | shadow_like
    wide = ndimage.binary_erosion(passable, iterations=2, border_value=1)      # thin leaks stay shut
    outside = ndimage.binary_dilation(_touching_border(wide), iterations=2, mask=passable)

    bg_seed = ndimage.binary_erosion(outside, iterations=1, border_value=1)
    fg_seed = (r > max(36.0, 4 * tau)) & ~shadow_like
    fg_seed |= (grad > 10.0) & (r > 3 * tau)
    fg_seed &= ~(outside | keyshade)
    kept = _spots((h, w), keep, max(3, int(0.004 * max(h, w))))
    fg_seed |= kept

    # enclosed pockets of pure backdrop (between an arm and the body) open again
    pockets = (r <= tau + 1.0) & ~outside
    pockets = ndimage.binary_opening(pockets)
    labels, sizes = _components(pockets)
    opened = np.zeros((h, w), bool)
    marked = np.unique(labels[kept])                          # a marked point keeps its whole patch
    white = np.isin(labels, marked[marked > 0])               # backdrop-coloured, but paint
    tall = rows[-1] - rows[0] if rows.size else h
    chin = rows[0] + 0.62 * tall if rows.size else 0
    depth = ndimage.distance_transform_edt(~outside)          # how far inside the silhouette
    for i in np.flatnonzero(sizes >= max(24, area * 3e-5)):
        comp = labels == i + 1
        ys, xs = np.nonzero(comp)
        y0, y1, x0, x1 = max(0, ys.min() - 5), min(h, ys.max() + 6), max(0, xs.min() - 5), min(w, xs.max() + 6)
        c = comp[y0:y1, x0:x1]
        ring = ndimage.binary_dilation(c, iterations=4) & ~ndimage.binary_dilation(c, iterations=1)
        if not ring.any():
            continue
        walls = r[y0:y1, x0:x1][ring]
        # walled in by paint on nearly every side: white hair beside a dark line is not
        if np.median(walls) > max(30.0, 3 * tau) and np.mean(walls > 2.5 * tau) >= 0.7 \
                and np.mean(r[comp]) <= tau * 0.85:
            in_face = face and np.mean(ys) < chin and depth[comp].min() > 0.08 * tall
            if in_face and np.median(gray[y0:y1, x0:x1][ring]) < 120:
                white |= comp                  # deep in the head, in dark lines: eyes, teeth, not a gap
            else:
                opened |= ndimage.binary_erosion(comp)
    fg_seed |= white
    bg_seed &= ~(kept | white)
    opened &= ~(kept | white)
    bg_seed |= opened
    # inside a pocket, carry "this is backdrop" across its soft shading up to the first
    # real edge (only there: outside, the same rule would eat white hair on white)
    pocket = opened
    if opened.any():
        calm = (r <= 2.5 * tau) & (grad <= 3.0) & ~fg_seed
        pocket = ndimage.binary_dilation(opened, mask=calm | opened, iterations=0)
        # a few steps more through the contact shading that lines such a gap
        shaded = (r <= 4 * tau) & ~fg_seed
        opened = ndimage.binary_dilation(opened, mask=shaded | opened, iterations=max(4, int(0.005 * max(h, w))))
        pocket |= opened
        bg_seed |= pocket
    lean = np.clip((r - 0.5 * tau) / (2.5 * tau), 0.0, 1.0)
    prob = _random_walker(rgb, fg_seed, bg_seed, lean, sigma=max(4.0, 0.8 * tau))
    solid = (prob > 0.5) & ~opened

    holes = ndimage.binary_fill_holes(solid) & ~solid & ~opened
    labels, sizes = _components(holes)
    if sizes.size:
        solid |= np.isin(labels, np.flatnonzero(sizes < max(40, area * 4e-4)) + 1)
    labels, sizes = _components(solid)
    if sizes.size:
        solid &= ~np.isin(labels, np.flatnonzero(sizes < max(6, area * 2e-5)) + 1)

    # grow back the pale rim the walker shaved off: touching pixels that are clearly not backdrop
    floorish = (diff.mean(axis=2) < 0) & (chroma <= 16) & (r <= 110)          # soft floor shading under the feet
    floorish[:floor_from] = False
    floorish |= keyshade                                    # right up to the soles: no ring of dark key
    rim = (r > max(12.0, 2.5 * tau)) & ~floorish & ~opened
    solid |= ndimage.binary_dilation(solid, iterations=max(2, int(0.003 * max(h, w))), mask=rim | solid)
    # pale paint on a pale backdrop (white hair, a white sleeve): take it when it is a
    # broad patch against the figure; soft shading beside an edge is only a thin band
    pale = (r > tau + 1.0) & ~floorish & ~pocket & ~shadow_like
    broad = ndimage.binary_opening(pale & ~solid, iterations=max(3, int(0.0025 * max(h, w))))
    if broad.any():
        grown = ndimage.binary_dilation(broad, iterations=max(4, int(0.004 * max(h, w))), mask=pale)
        labels, sizes = _components(grown)
        touching = np.unique(labels[ndimage.binary_dilation(solid, iterations=2) & grown])
        added = np.isin(labels, touching[touching > 0])
        solid |= added
        # pinholes left inside such a patch are paint too, not windows to the backdrop
        closed = ndimage.binary_closing(solid, iterations=4) & ~pocket
        solid |= closed & ndimage.binary_dilation(added, iterations=4)
        holes = ndimage.binary_fill_holes(solid) & ~solid & ~pocket
        labels, sizes = _components(holes)
        if sizes.size:
            solid |= np.isin(labels, np.flatnonzero(sizes < area * 1e-3) + 1)

    # peel off slivers of studio floor: smooth, neutral, pale, at foot height, reachable from outside
    if rows.size:
        spread = np.sqrt(np.maximum(ndimage.uniform_filter(gray.astype(np.float64) ** 2, 5)
                                    - ndimage.uniform_filter(gray.astype(np.float64), 5) ** 2, 0))
        floor = solid & (chroma <= 12) & (r <= 90) & (gray >= 165) & (diff.mean(axis=2) <= 2) & (spread < 9.0)
        floor[:int(rows[0] + 0.8 * (rows[-1] - rows[0]))] = False
        peeled = ndimage.binary_dilation(~solid, mask=floor | ~solid, iterations=0) & solid
        # the contact shadow under a sole has a soft edge of its own: take thin pale bands too,
        # but keep anything pale that is thick enough to be a real shoe or hem
        # coloured light (a lamp, a glowing blade) tints the floor shadow: less colour than shade
        tinted = (chroma <= 32) & (chroma <= 0.6 * -diff.mean(axis=2)) & (gray >= 175)
        pale = solid & ~peeled & ((chroma <= 18) | tinted) & (gray >= 135) & (diff.mean(axis=2) <= 4)
        pale[:int(rows[0] + 0.86 * (rows[-1] - rows[0]))] = False
        # floor shading is smooth even at its edges; painted grey metal or stone is grainy
        grain = np.abs(gray - ndimage.median_filter(gray, 3))
        pale &= ndimage.uniform_filter(grain.astype(np.float64), 7) < 2.5
        # floor lies under a sole; a highlight on a boot has more boot beneath it
        paint = (solid & ~peeled & ((gray < 120) | ((chroma > 24) & ~tinted))).astype(np.uint8)
        look = max(5, int(round(0.07 * (rows[-1] - rows[0]))))
        beneath = ndimage.maximum_filter1d(paint, size=look, axis=0, origin=-(look // 2), mode="constant")
        pale &= beneath == 0
        gone = ~solid | peeled
        reached = ndimage.binary_dilation(gone, mask=pale | gone, iterations=0) & pale
        if reached.any():
            half = max(3, int(round(0.012 * (rows[-1] - rows[0]))))
            thick = ndimage.binary_opening(pale & (diff.mean(axis=2) < -10.0), iterations=half)
            # what is thick enough to stay also shields what lies behind it: a highlight inside a
            # pale rim is not floor just because it is thin
            thin = pale & ~ndimage.binary_dilation(thick, iterations=2)
            peeled |= ndimage.binary_dilation(gone, mask=thin | gone, iterations=0) & thin
        solid &= ~peeled
        labels, sizes = _components(solid)
        if sizes.size:
            solid &= ~np.isin(labels, np.flatnonzero(sizes < max(12, area * 6e-5)) + 1)
        shadow_like |= peeled
    if kept.any():                                  # a marked spot spreads over paint like itself
        like = np.zeros((h, w), bool)
        for x, y in keep:
            tone = rgb[int(round(float(y))), int(round(float(x)))]
            like |= (np.abs(rgb - tone).max(axis=2) <= max(6.0, tau)) & (r > 1.0 + noise)
        solid |= ndimage.binary_dilation(kept, mask=like | kept, iterations=max(6, int(0.02 * max(h, w))))
    return solid, shadow_like & ~solid, tau


def _foot_shade(diff, solid):
    """Grey shading down where the feet stand may be floor, so the rules for pale paint leave it."""
    rows = np.nonzero(solid.any(axis=1))[0]
    shade = (diff.mean(axis=2) < 0) & (diff.max(axis=2) - diff.min(axis=2) <= 16)
    shade[:int(rows[0] + 0.75 * (rows[-1] - rows[0])) if rows.size else 0] = False
    return shade


def _pale_paint(d, solid):
    """Narrow strips of pale paint along the outline on white: a lit rim, the edge beside a highlight.

    Paint ends in a sharp edge and a glow fades out, which tells them apart. A piece that reaches far
    from the figure (a sparkle, a wisp of light) stays soft, and so does anything only a pixel or two
    thick: that is the soft edge of the line beside it.
    """
    labels, sizes = _components((d > 12.0) & ~solid)
    if not sizes.size:
        return np.zeros_like(solid)
    index = np.arange(1, sizes.size + 1)
    held = ndimage.maximum(ndimage.binary_dilation(solid), labels, index) > 0
    far = ndimage.maximum(ndimage.distance_transform_edt(~solid), labels, index)
    # the backdrop right beside paint sees strong colour within two pixels, beside a glow it does not
    beside = np.where((d <= 8.0) & ~solid, ndimage.grey_dilation(labels, size=(3, 3)), 0)
    sharp = ndimage.maximum_filter(np.where(solid, 0.0, d), size=5) >= 30.0
    around = np.bincount(beside.ravel(), minlength=sizes.size + 1)[1:]
    crisp = np.bincount(beside[sharp].ravel(), minlength=sizes.size + 1)[1:]
    narrow = far <= max(4, int(round(0.008 * max(solid.shape))))
    found = np.isin(labels, index[held & narrow & (around > 0) & (crisp >= 0.7 * around)])
    square = np.ones((3, 3))
    return found & ndimage.binary_dilation(ndimage.binary_opening(found, square), square, iterations=2)


def _segment_drawn(rgb, colour, keep=(), face=True):
    """Drawn art on one exact colour: everything clearly not backdrop, gaps reopened.

    Strict about soft light: pale glows stay outside the subject and become real
    transparency instead of a white patch.
    """
    d = np.abs(rgb - colour).max(axis=2)
    core = d > 70.0
    if colour.min() > 200:                       # on white, a pale glow is not part of the body
        core &= ~((rgb @ LUMA > 232) & (d < 130))
    st = ndimage.generate_binary_structure(2, 1)
    solid = ndimage.binary_closing(core, st, iterations=1) | core
    solid = ndimage.binary_fill_holes(solid)
    gaps = solid & ~core & (d <= 8)              # enclosed but still pure backdrop
    labels, sizes = _components(gaps)
    if sizes.size:
        rows = np.nonzero(solid.any(axis=1))[0]
        tall = rows[-1] - rows[0]
        chin = rows[0] + 0.62 * tall
        depth = ndimage.distance_transform_edt(solid)
        gray, marked = rgb @ LUMA, set(labels[_spots(solid.shape, keep, 3)].tolist())
        opening = []
        for i, (ys, xs) in enumerate(ndimage.find_objects(labels)):
            box = (slice(max(0, ys.start - 3), ys.stop + 3), slice(max(0, xs.start - 3), xs.stop + 3))
            comp = labels[box] == i + 1
            walls = gray[box][ndimage.binary_dilation(comp, iterations=2) & ~comp]
            eye = face and (ys.start + ys.stop) / 2 < chin and depth[box][comp].min() > 0.08 * tall \
                and walls.size and np.median(walls) < 120                       # eyes, teeth
            if sizes[i] >= max(8, solid.size * 0.00012) and i + 1 not in marked and not eye:
                opening.append(i + 1)
        solid &= ~(ndimage.binary_dilation(np.isin(labels, opening), st, iterations=1) & ~core)
    if colour.min() > 200:
        solid |= _pale_paint(d, solid) & ~_foot_shade(rgb - colour, solid)
    labels, sizes = _components(solid)
    if sizes.size:                               # specks and sparkle cores stay soft
        solid &= ~np.isin(labels, np.flatnonzero(sizes < max(6, solid.size * 0.00012)) + 1)
    return solid


def _soft_glow_share(rgb, field):
    """How much pale coloured light fades into the backdrop with no edge at all."""
    diff = rgb - field
    away = np.abs(diff).max(axis=2)
    tone = diff.max(axis=2) - diff.min(axis=2)
    gray = rgb @ LUMA
    reach = _touching_border((away <= 3) | ((_gradient(gray) < 6.0) & (gray > 190)))
    subject = max(1, int((away > 60).sum()))
    return float((reach & (tone > 30) & (away > 20)).sum()) / subject


# ------------------------------------------------------------------ cutting

def _trim_pale(solid, diff, tau, kept):
    """Take backdrop the cut left on the outline off the figure.

    Two kinds, both reached from outside without crossing any paint: the pale
    halo a sharpened render leaves along its outline (the backdrop's colour or a
    shade brighter), and narrow notches of plain backdrop between two pieces of
    clearly coloured paint, too fine for the walker to follow.
    """
    away = np.abs(diff).max(axis=2)
    size = max(solid.shape)
    outside = ~solid
    halo = (diff.mean(axis=2) >= -1.0) & (away <= max(10.0, 2.5 * tau)) & ~kept
    reach = ndimage.binary_dilation(outside, mask=halo | outside, iterations=max(6, int(0.009 * size)))
    solid = solid & ~reach

    plain = (away <= max(10.0, 2.5 * tau)) & ~kept          # compressed pictures are noisy beside paint
    outside = ~solid
    reach = ndimage.binary_dilation(outside, mask=plain | outside, iterations=max(12, int(0.03 * size)))
    labels, sizes = _components(reach & solid)
    if not sizes.size:
        return solid
    index = np.arange(1, sizes.size + 1)
    walls = ndimage.grey_dilation(labels, size=(5, 5))
    walls[~solid | (labels > 0)] = 0
    total = np.maximum(ndimage.sum_labels(walls > 0, walls, index), 1.0)
    painted = ndimage.sum_labels(away > 2.5 * tau, walls, index) / total
    strong = ndimage.sum_labels(away > max(30.0, 3.0 * tau), walls, index) / total
    notch = (sizes >= 6) & (painted >= 0.7) & (strong > 0.5)
    return solid & ~np.isin(labels, index[notch])


def _barrier(away, solid):
    """For each pixel near the outline, the strongest colour any way in from the backdrop must cross.

    A soft edge only fades outwards. So where this is well above a pixel's own colour, the pixel is
    not an edge: it is something pale behind paint, like a highlight on a lit rim.
    """
    level = np.where(solid, np.inf, away)
    cross = ndimage.generate_binary_structure(2, 1)     # no slipping through diagonally
    for _ in range(4):                                  # the edge band is at most four such steps deep
        level = np.where(solid, np.minimum(level, np.maximum(away, ndimage.minimum_filter(level, footprint=cross))),
                         away)
    return level


def _drop_flecks(a, inner, away, limit):
    """Remove dots of nearly backdrop colour left floating beside the outline.

    On the plain backdrop they cannot be seen; on any other colour they are a
    speckled rim. A dot that reaches the inside of the figure is left alone.
    """
    labels, sizes = _components(a > 0.5)
    if not sizes.size:
        return a
    index = np.arange(1, sizes.size + 1)
    loose = (ndimage.maximum(inner, labels, index) == 0) & (ndimage.maximum(away, labels, index) <= limit) \
        & (sizes <= max(12, 3e-5 * a.size))
    if not loose.any():
        return a
    flecks = np.isin(labels, index[loose])
    body = ndimage.binary_dilation((a > 0.5) & ~flecks, iterations=1)
    return np.where(flecks | (ndimage.binary_dilation(flecks, iterations=1) & ~body & (away <= limit)), 0.0, a)


def _key_spill(rgb, key, solid, zone, tau, reach=4):
    """Edge pixels in `zone` that a key colour shows through, and how much of each of them is paint.

    Pink and purple paint carry the key's tint too, so tint alone proves nothing. Each pixel is held
    against the paint just inside it. It is a mix of that paint and the backdrop only if it matches
    none of the paint further in, some paint mixed with the key gives its colour, and it is more
    tinted than that paint.
    """
    h, w = solid.shape
    strong = key > (key.max() + key.min()) / 2                  # red and blue for magenta, green for green
    tint = rgb[..., strong].min(axis=2) - rgb[..., ~strong].max(axis=2)
    ys, xs = np.nonzero(zone)
    depth = ndimage.distance_transform_edt(solid)
    here = rgb[ys, xs] - key
    deeper = np.maximum(depth[ys, xs], 1.5)                     # not with paint that touches the backdrop
    best, like = np.full(ys.size, np.inf), np.full(ys.size, np.inf)
    share, misfit, paint = np.zeros(ys.size), np.zeros(ys.size), np.zeros(ys.size)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            y, x = np.clip(ys + dy, 0, h - 1), np.clip(xs + dx, 0, w - 1)
            i = np.flatnonzero(depth[y, x] > deeper)
            if not i.size:
                continue
            y, x = y[i], x[i]
            line = rgb[y, x] - key
            mix = np.clip((here[i] * line).sum(axis=1) / np.maximum((line * line).sum(axis=1), 1.0), 0.0, 1.0)
            off = np.abs(here[i] - mix[:, None] * line).max(axis=1)
            apart = np.where(depth[y, x] >= 3.5, np.abs(here[i] - line).max(axis=1), np.inf)    # well inside
            like[i] = np.minimum(like[i], apart)
            cost = off + 0.3 * np.maximum(tint[y, x], 0.0) + np.hypot(dy, dx)     # untinted and near wins
            win = cost < best[i]
            j = i[win]
            best[j], share[j], misfit[j], paint[j] = cost[win], mix[win], off[win], tint[y[win], x[win]]
    found = np.isfinite(best) & (like > 20.0) & (misfit <= max(24.0, 3 * tau)) & \
        (tint[ys, xs] - np.maximum(paint, 0.0) > max(12.0, 2 * tau))
    spill, out = np.zeros((h, w), bool), np.zeros((h, w), np.float32)
    spill[ys, xs], out[ys, xs] = found, share
    return spill, out


def _empty(shape):
    return np.zeros(shape + (4,), np.uint8)


def _unmix(rgb, backdrop, alpha):
    safe = np.maximum(alpha, 1e-4)[..., None]
    colour = np.clip((rgb - (1.0 - alpha[..., None]) * backdrop) / safe, 0.0, 255.0)
    colour[alpha <= 0] = 0
    return np.clip(np.dstack([colour, alpha * 255.0]) + 0.5, 0, 255).astype(np.uint8)


def _drawn_loses_paint(rgb, field, noise, colour, keep, face):
    """Would drawn mode drop pale paint that has no outline round it (white hair, a cream body)?
    A glow is tinted or near white, so lost grey paint tells; so does losing much of any paint."""
    studio = _segment(rgb, field, noise, keep, face)[0]
    lost = studio & ~_segment_drawn(rgb, colour, keep, face) & (np.abs(rgb - field).max(axis=2) > 12)
    grey = (np.ptp(rgb, axis=2) < 32) & ((field - rgb) @ LUMA > 12)
    area = studio.sum()
    return bool(ndimage.binary_opening(lost & grey, iterations=2).sum() > 0.004 * area
                or ndimage.binary_opening(lost, iterations=2).sum() > 0.1 * area)


def separate(source, bg=None, shadows=True, method="auto", open_at=(), keep_at=(), face=True):
    """Split a picture into figure, shadow and backdrop.

    source: a path or an HxWx3/4 array. bg: "#rrggbb" or (r, g, b) if the backdrop
    is a known flat colour. method: "drawn" for painted art with soft glows on one
    flat colour, "studio" for renders, figurines and product shots, "auto" to tell
    them apart. Returns a dict with "figure" (RGBA uint8), "shadow"
    (RGBA uint8, empty if none), "backdrop" (HxWx3 float, or None for pictures
    that were already transparent) and "report".

    face: the picture is of someone, so backdrop-coloured patches in dark lines deep in the head
    are eyes and teeth. Give False for a thing (glasses, a hoop): there they are holes.

    Two corrections for what the automatic cut gets wrong, as [(x, y), ...]:
    open_at makes the patch of backdrop around a point transparent (a gap that
    stayed filled), keep_at keeps the paint around a point (something pale that
    was taken for backdrop).
    """
    if isinstance(source, np.ndarray):
        rgb, alpha = source[..., :3].astype(np.float32), None
        if source.shape[2] == 4 and (source[..., 3] < 250).mean() > 0.01:
            alpha = source[..., 3].astype(np.float32) / 255.0
    else:
        rgb, alpha = load_rgba(source)
    h, w = rgb.shape[:2]

    if alpha is not None and bg is not None:        # keyed after all: see-through shows the given colour
        rgb = rgb * alpha[..., None] + parse_colour(bg) * (1.0 - alpha[..., None])
        alpha = None
    if alpha is not None:
        out = np.dstack([rgb, alpha * 255.0])
        out[alpha <= ALPHA_FLOOR] = 0
        figure = np.clip(out + 0.5, 0, 255).astype(np.uint8)
        return {"figure": figure, "shadow": _empty((h, w)), "backdrop": None,
                "report": {"source": "already transparent", "background": None}}

    if bg is not None:
        field = np.broadcast_to(parse_colour(bg), rgb.shape).astype(np.float32)
        ring = np.abs(rgb - field).max(axis=2)[_ring(h, w)]
        agree = ring[ring <= 24]
    else:
        field, agree = fit_backdrop(rgb)
        ring = np.abs(rgb - field).max(axis=2)[_ring(h, w)]
    flatness = float((ring <= 24).mean())
    noise = float(np.percentile(agree, 99)) if len(agree) else 8.0
    mean_colour = field.reshape(-1, 3).mean(axis=0, dtype=np.float64).astype(np.float32)
    report = {"source": "keyed", "background": to_hex(mean_colour), "flatness": round(flatness, 3),
              "backdrop_noise": round(noise, 2),
              "backdrop_range": round(float(np.ptp(field.reshape(-1, 3), axis=0).max()), 1)}
    wrong = None if bg is None else _wrong_colour(rgb, parse_colour(bg))
    if wrong:
        report["warning"] = wrong
    elif flatness < 0.9:
        report["warning"] = "the border is not a plain backdrop: use a picture on flat white or flat magenta for a clean cut"

    flat = noise < 0.6 and report["backdrop_range"] < 1.5     # one exact colour
    if method == "auto":
        method = "drawn" if flat and _soft_glow_share(rgb, field) > 0.0005 else "studio"
        if method == "drawn" and _drawn_loses_paint(rgb, field, noise, mean_colour, keep_at, face):
            method = "studio"
    if method not in ("drawn", "studio"):
        raise ValueError(f'method is "auto", "drawn" or "studio", not {method!r}')
    report["method"] = method
    if method == "drawn":
        solid = _segment_drawn(rgb, mean_colour, keep_at, face)
        rows, tau = np.nonzero(solid.any(axis=1))[0], 4.0
        feet = int(rows[0] + 0.75 * (rows[-1] - rows[0])) if rows.size else h
        labels, sizes = _components(_floor_shade(rgb, field, tau, feet) & ~solid)
        shadow_like = np.isin(labels, np.flatnonzero(sizes > max(50, 1e-4 * h * w)) + 1)    # not faint specks
    else:
        solid, shadow_like, tau = _segment(rgb, field, noise, keep_at, face)
    holes = np.zeros((h, w), bool)
    kept = _marked_area(rgb, field, noise, keep_at)
    if len(open_at) or len(keep_at):
        away = np.abs(rgb - field).max(axis=2)
        # beside strong contrast a compressed picture rings: a looser limit there, or slivers are left
        ringing = (away <= 6.0 * tau) & ndimage.binary_dilation(away > 80, iterations=8)
        for point in open_at:                       # flood the backdrop patch under the point
            seed = _spots((h, w), [point], 1)
            patch = ndimage.binary_dilation(seed, mask=(away <= 2.5 * tau) | seed, iterations=0)
            holes |= ndimage.binary_dilation(patch, mask=ringing | patch,
                                             iterations=max(16, int(0.02 * max(h, w))))
        solid = (solid | kept) & ~holes
    on_key = np.ptp(mean_colour) > KEY_SPREAD
    if on_key:                                  # no paint is exactly a key colour: a gap of any size opens
        solid &= kept | (np.abs(rgb - field).max(axis=2) > tau)
    if method == "studio":
        solid = _trim_pale(solid, rgb - field, tau, kept)
    st = ndimage.generate_binary_structure(2, 2)
    inner = ndimage.binary_erosion(solid, st, iterations=2)
    grown = ndimage.binary_dilation(solid, st, iterations=1)
    band = grown & ~inner

    diff = rgb - field
    chroma = diff.max(axis=2) - diff.min(axis=2)
    soft = colour_to_alpha(rgb, field)
    soft[soft < max(7.0, tau) / 255.0] = 0.0                 # backdrop noise, not paint

    # Outside the subject: painted art keeps every soft stroke; in a studio shot
    # only coloured light (glows, sparks) is paint, the rest is backdrop.
    glowing = ~shadow_like if method == "drawn" else (chroma > max(34.0, 3.5 * tau)) & ~shadow_like
    a = np.zeros((h, w), np.float32)
    a[inner] = 1.0
    a[~grown] = np.where(glowing, soft, 0.0)[~grown]

    # The edge band: alpha judged against the strongest paint just inside.
    paint = np.empty_like(rgb)
    for c in range(3):
        if mean_colour[c] > 127:
            paint[..., c] = ndimage.minimum_filter(np.where(solid, rgb[..., c], 255.0), size=5)
        else:
            paint[..., c] = ndimage.maximum_filter(np.where(solid, rgb[..., c], 0.0), size=5)
    v = field - paint
    u = field - rgb
    est = np.clip((u * v).sum(axis=2) / np.maximum((v * v).sum(axis=2), 1e-3), 0.0, 1.0)
    reliable = np.abs(v).max(axis=2) > 60
    edge = np.where(reliable, np.maximum(est, soft), np.where(solid, 1.0, soft))
    if on_key or mean_colour @ LUMA < 128:  # ink not touching a dark or key backdrop would turn see-through
        away = np.abs(diff).max(axis=2) > max(6.0, 2 * tau)
        full = solid & ndimage.binary_erosion(away, st)
        if on_key:                          # except where the key colour shows through an edge
            zone = ndimage.binary_dilation(solid, st, iterations=2) & ~inner & ~kept
            spill, share = _key_spill(rgb, mean_colour, solid, zone, tau)
            share = np.maximum(share, soft)
            edge = np.where(spill, share, edge)
            full &= ~spill
            faint = spill & ~band & (a > 0)             # further out, unmixed against the same paint
            a[faint] = share[faint]
        edge = np.where(full, 1.0, edge)
    elif np.ptp(mean_colour) < 80:      # white, grey: a highlight on a pale rim is not a soft edge
        away = np.abs(diff).max(axis=2)
        way = _barrier(away, solid)     # only between pale paint: between dark lines it may be a gap
        lit = solid & ~_foot_shade(diff, solid) & (away > max(12.0, 3.0 * tau))
        lit &= ndimage.minimum_filter(away, size=3) > tau       # nothing that touches plain backdrop
        labels, sizes = _components(band & lit & (way > away + tau) & (way < 96.0) & (edge < 0.9))
        edge[np.isin(labels, np.flatnonzero(sizes >= 4) + 1)] = 1.0     # a slit, not a lone dot
    a[band] = edge[band]
    a[holes] = 0.0
    if method == "studio":
        a = _drop_flecks(a, inner, np.abs(diff).max(axis=2), max(16.0, 3.0 * tau))
    a[a < 3.5 / 255.0] = 0.0                                # would round to an invisible 3/255
    figure = _unmix(rgb, field, a)

    shadow = _empty((h, w))
    if shadows:
        near = ndimage.binary_dilation(solid, iterations=max(3, int(0.03 * max(h, w))))
        dark = np.clip(((field - rgb) / np.maximum(field, 1.0)).max(axis=2), 0.0, 1.0)
        floor = shadow_like & (dark > 0.6 * tau / 255.0) & (a < 0.02)
        labels, sizes = _components(floor)
        if sizes.size:
            touching = np.unique(labels[near & floor])
            # specks away from the figure are noise; scraps against it are its contact shadow
            against = np.unique(labels[ndimage.binary_dilation(solid, iterations=2) & floor])
            floor &= np.isin(labels, touching[touching > 0]) & \
                (np.isin(labels, np.flatnonzero(sizes > 24) + 1) | np.isin(labels, against[against > 0]))
        if floor.any():
            spread = ndimage.binary_dilation(floor, iterations=2) & (a < 0.98)
            s = np.where(spread, np.clip(dark - 1.0 / 255.0, 0, 1), 0.0).astype(np.float32)
            s = np.where(floor, s, np.minimum(s, ndimage.gaussian_filter(np.where(floor, s, 0.0), 1.5) * 1.5))
            s[a > 0.02] = 0.0
            if (s > ALPHA_FLOOR).sum() > max(50, 1e-4 * h * w):
                shadow = _unmix(rgb, field, s)

    back = compose(figure, shadow, field)
    err = np.abs(back.astype(np.float32) - rgb).max(axis=2)
    report.update(max_error=float(err.max()), mean_error=round(float(err.mean()), 3),
                  has_shadow=bool(shadow[..., 3].any()))
    return {"figure": figure, "shadow": shadow, "backdrop": field, "report": report}


def cutout(path_or_rgb, bg=None, report=None, method="auto"):
    """Just the figure, as an RGBA uint8 array."""
    parts = separate(path_or_rgb, bg=bg, method=method)
    if report is not None:
        report.update(parts["report"])
    return parts["figure"]


# ------------------------------------------------------------------ putting back

def composite(rgba, bg):
    """rgba over a flat colour or a backdrop field, as uint8 RGB."""
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    bg = parse_colour(bg)
    return np.clip(rgba[..., :3].astype(np.float32) * a + bg * (1.0 - a) + 0.5, 0, 255).astype(np.uint8)


def compose(figure, shadow, backdrop):
    """Figure over shadow over backdrop: the original picture again."""
    under = composite(shadow, backdrop).astype(np.float32) if shadow is not None and shadow[..., 3].any() else \
        np.broadcast_to(parse_colour(backdrop), figure.shape[:2] + (3,))
    return composite(figure, under)


def premultiplied(rgba):
    out = rgba.astype(np.float32) / 255.0
    out[..., :3] *= out[..., 3:4]
    return out


def straight(pm):
    """premultiplied float (0..1) back to straight-alpha uint8."""
    a = pm[..., 3:4]
    colour = np.where(a > 1e-4, pm[..., :3] / np.maximum(a, 1e-4), 0.0)
    out = np.concatenate([colour, a], axis=2)
    out[out[..., 3] <= ALPHA_FLOOR] = 0
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


def resize(rgba, size):
    """High-quality resize without dark or light fringes."""
    pm = premultiplied(rgba)
    chans = [np.asarray(Image.fromarray(pm[..., c], mode="F").resize(size, Image.LANCZOS)) for c in range(4)]
    pm2 = np.clip(np.dstack(chans), 0.0, 1.0)
    pm2[..., :3] = np.minimum(pm2[..., :3], pm2[..., 3:4])
    return straight(pm2)


def halo_check(rgba, bg_hex):
    """Share of faint pixels that still carry the key colour (should be ~0 after cutting)."""
    bg = parse_colour(bg_hex)
    a = rgba[..., 3]
    edge = (a > 8) & (a < 250)
    if not edge.any() or bg.max() - bg.min() < 80:       # white, black, grey: no key spill to see
        return 0.0
    near = np.abs(rgba[..., :3].astype(np.float32) - bg).max(axis=2) < 60
    return float((edge & near).sum()) / float(edge.sum())


def leftovers(rgb, field, figure, noise, least=None):
    """Backdrop colour still opaque inside a cut and walled in by contrast: gaps the cut may have taken
    for paint. Returns (keyed, [(x, y), ...]), largest first, each point as deep in its patch as it can be.

    On a magenta or green backdrop (keyed) nothing but a gap looks like that. On white or grey a highlight
    or an eye white measures the same, so someone has to look.
    """
    h, w = rgb.shape[:2]
    away = np.abs(rgb - field).max(axis=2)
    keyed = float(np.ptp(field.reshape(-1, 3).mean(axis=0))) > 80
    near = 12.0 if keyed else 2.5 * min(max(noise + 2.0, 4.0), 14.0)
    labels, count = ndimage.label((away <= near) & (figure[..., 3] > 200))
    sizes, boxes = np.bincount(labels.ravel()), ndimage.find_objects(labels)
    least = least or (8 if keyed else max(24, 4e-5 * h * w))
    found = []
    for i in range(1, count + 1):
        if sizes[i] < least:
            continue
        box = tuple(slice(max(0, s.start - 6), s.stop + 6) for s in boxes[i - 1])
        patch = labels[box] == i
        if not keyed:
            ring = ndimage.binary_dilation(patch, iterations=4) & ~ndimage.binary_dilation(patch)
            if not (ring.any() and np.median(away[box][ring]) > 30.0):
                continue
        depth = ndimage.distance_transform_edt(np.pad(patch, 1))[1:-1, 1:-1]
        y, x = np.unravel_index(np.argmax(depth), depth.shape)
        found.append((int(sizes[i]), int(x + box[1].start), int(y + box[0].start)))
    return keyed, [(x, y) for _, x, y in sorted(found, reverse=True)]
