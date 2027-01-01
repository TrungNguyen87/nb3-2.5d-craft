"""Bending a painting without redrawing it.

A grid of small triangles lies over the picture. Each corner follows the parts it
belongs to, and every pixel of a new frame is fetched from the painting through
the triangle it landed in. Nothing is repainted: colours and line work stay the
artist's own, and when nothing moves the frame is the picture.
"""

import numpy as np
from scipy import ndimage

PAD = 4                      # transparent margin around a source, for clean cubic sampling
FAINT = 1.5 / 255.0          # alpha below this is ringing from the sampler, not paint


# ------------------------------------------------------------------ 3x3 moves

def identity():
    return np.eye(3)


def translate(x, y):
    return np.array([[1.0, 0.0, x], [0.0, 1.0, y], [0.0, 0.0, 1.0]])


def rotate(degrees):
    """Clockwise on screen (y points down)."""
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def scale(sx, sy=None):
    return np.diag([sx, sx if sy is None else sy, 1.0])


def shear(k):
    """Lean: points above the pivot move right for positive k."""
    return np.array([[1.0, -k, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])


def apply(matrix, points):
    return points @ matrix[:2, :2].T + matrix[:2, 2]


# ------------------------------------------------------------------ the grid

def grid(width, height, cell):
    """Corners (n x 2) and triangles (m x 3) of a grid covering width x height."""
    nx = max(2, int(np.ceil(width / cell)) + 1)
    ny = max(2, int(np.ceil(height / cell)) + 1)
    X, Y = np.meshgrid(np.linspace(0, width, nx), np.linspace(0, height, ny))
    verts = np.stack([X.ravel(), Y.ravel()], axis=1)
    r, c = np.divmod(np.arange((ny - 1) * (nx - 1)), nx - 1)
    a = r * nx + c
    b, d, e = a + 1, a + nx, a + nx + 1
    tris = np.concatenate([np.stack([a, b, e], 1), np.stack([a, e, d], 1)])
    return verts, tris


def painted_triangles(verts, tris, alpha):
    """Which triangles have any paint under them (the rest never need drawing)."""
    h, w = alpha.shape
    solid = ndimage.maximum_filter((alpha > 0).astype(np.uint8), size=3)
    total = np.zeros((h + 1, w + 1), np.int64)
    total[1:, 1:] = solid.cumsum(0).cumsum(1)
    pts = verts[tris]
    x0 = np.clip(np.floor(pts[..., 0].min(1)).astype(int), 0, w)
    x1 = np.clip(np.ceil(pts[..., 0].max(1)).astype(int), 0, w)
    y0 = np.clip(np.floor(pts[..., 1].min(1)).astype(int), 0, h)
    y1 = np.clip(np.ceil(pts[..., 1].max(1)).astype(int), 0, h)
    return (total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0]) > 0


def rasterize(dst, src, tris, shape, rank, alpha):
    """For every output pixel covered by a moved triangle: which source point shows there.

    Where the grid folds over itself, the triangle with the higher rank wins, and
    paint wins over empty. Returns (map_x, map_y) with nan where nothing lands.
    """
    H, W = shape
    map_x = np.full(H * W, np.nan)
    map_y = np.full(H * W, np.nan)
    p, s = dst[tris], src[tris]
    x0 = np.clip(np.floor(p[..., 0].min(1) - 0.5).astype(np.int64), 0, W)
    x1 = np.clip(np.ceil(p[..., 0].max(1) + 0.5).astype(np.int64), 0, W)
    y0 = np.clip(np.floor(p[..., 1].min(1) - 0.5).astype(np.int64), 0, H)
    y1 = np.clip(np.ceil(p[..., 1].max(1) + 0.5).astype(np.int64), 0, H)
    bw, bh = x1 - x0, y1 - y0
    d1, d2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    live = np.nonzero((bw > 0) & (bh > 0) & (np.abs(det) > 1e-9))[0]
    if live.size == 0:
        return map_x.reshape(shape), map_y.reshape(shape)

    count = bw[live] * bh[live]
    t = np.repeat(live, count)
    local = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    px = x0[t] + local % bw[t]
    py = y0[t] + local // bw[t]
    qx = px + 0.5 - p[t, 0, 0]
    qy = py + 0.5 - p[t, 0, 1]
    l1 = (qx * d2[t, 1] - qy * d2[t, 0]) / det[t]
    l2 = (d1[t, 0] * qy - d1[t, 1] * qx) / det[t]
    l0 = 1.0 - l1 - l2
    inside = (l0 >= -1e-7) & (l1 >= -1e-7) & (l2 >= -1e-7)
    t, px, py, l0, l1, l2 = (v[inside] for v in (t, px, py, l0, l1, l2))

    sx = l0 * s[t, 0, 0] + l1 * s[t, 1, 0] + l2 * s[t, 2, 0]
    sy = l0 * s[t, 0, 1] + l1 * s[t, 1, 1] + l2 * s[t, 2, 1]
    ah, aw = alpha.shape
    painted = alpha[np.clip(sy.astype(np.int64), 0, ah - 1), np.clip(sx.astype(np.int64), 0, aw - 1)] > 0.35
    key = rank[t] * 2 + painted
    lin = py * W + px
    order = np.lexsort((key, lin))
    ordered = lin[order]
    last = np.ones(ordered.size, bool)
    last[:-1] = ordered[1:] != ordered[:-1]
    win = order[last]
    map_x[lin[win]] = sx[win]
    map_y[lin[win]] = sy[win]
    return map_x.reshape(shape), map_y.reshape(shape)


# ------------------------------------------------------------------ fetching

class Source:
    """A premultiplied picture ready to be sampled anywhere, sharply."""

    def __init__(self, premultiplied):
        padded = np.pad(premultiplied, ((PAD, PAD), (PAD, PAD), (0, 0)))
        self.coeffs = [ndimage.spline_filter(padded[..., c].astype(np.float64), order=3, mode="mirror")
                       for c in range(4)]
        self.alpha = premultiplied[..., 3]
        self.shape = premultiplied.shape[:2]
        rows, cols = np.nonzero(self.alpha > 0)
        self.box = (cols.min(), rows.min(), cols.max() + 1, rows.max() + 1) if rows.size else (0, 0, 0, 0)

    def sample(self, map_x, map_y):
        """Premultiplied colours at continuous source points; nan means nothing."""
        hit = np.isfinite(map_x)
        out = np.zeros(map_x.shape + (4,), np.float32)
        if not hit.any():
            return out
        coords = np.stack([map_y[hit] - 0.5 + PAD, map_x[hit] - 0.5 + PAD])
        vals = np.stack([ndimage.map_coordinates(c, coords, order=3, mode="constant", prefilter=False)
                         for c in self.coeffs], axis=1)
        a = np.clip(vals[:, 3], 0.0, 1.0)
        a[a < FAINT] = 0.0
        vals[:, :3] /= np.maximum(vals[:, 3], 1.0)[:, None]    # overshoot at a hard edge would brighten it
        vals[:, 3] = a
        vals[:, :3] = np.clip(vals[:, :3], 0.0, a[:, None])
        out[hit] = vals
        return out


def place(source, matrix, shape):
    """The whole source moved rigidly by `matrix` (source points to canvas points).

    Returns (patch, rows, columns): only the part of the canvas it covers.
    """
    H, W = shape
    nothing = (np.zeros((0, 0, 4), np.float32), slice(0, 0), slice(0, 0))
    x0, y0, x1, y1 = source.box
    if x1 <= x0 or abs(np.linalg.det(matrix[:2, :2])) < 1e-9:
        return nothing
    corners = apply(matrix, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float))
    ax0, ay0 = np.maximum(np.floor(corners.min(0) - 2).astype(int), 0)
    ax1, ay1 = np.minimum(np.ceil(corners.max(0) + 2).astype(int), [W, H])
    if ax1 <= ax0 or ay1 <= ay0:
        return nothing
    X, Y = np.meshgrid(np.arange(ax0, ax1) + 0.5, np.arange(ay0, ay1) + 0.5)
    back = apply(np.linalg.inv(matrix), np.stack([X.ravel(), Y.ravel()], 1))
    h, w = source.shape
    inside = (back[:, 0] >= -1) & (back[:, 0] <= w + 1) & (back[:, 1] >= -1) & (back[:, 1] <= h + 1)
    back[~inside] = np.nan
    patch = source.sample(back[:, 0].reshape(X.shape), back[:, 1].reshape(X.shape))
    return patch, slice(ay0, ay1), slice(ax0, ax1)


def draped(source, map_x, map_y):
    """A patch of the sheet's own pixels, drawn where the bent sheet carries them (map_x, map_y as
    rasterize gives them, counted from the patch's corner). Returns (patch, rows, columns)."""
    h, w = source.shape
    near = (map_x > -1) & (map_x < w + 1) & (map_y > -1) & (map_y < h + 1)
    rows, cols = np.flatnonzero(near.any(axis=1)), np.flatnonzero(near.any(axis=0))
    if not rows.size:
        return np.zeros((0, 0, 4), np.float32), slice(0, 0), slice(0, 0)
    window = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
    near = near[window]
    patch = source.sample(np.where(near, map_x[window], np.nan), np.where(near, map_y[window], np.nan))
    return patch, window[0], window[1]


def paste(canvas, placed, alpha=1.0, behind=False):
    """Composite a placed patch onto the canvas, in front (or behind what is there)."""
    patch, rows, cols = placed
    if not patch.size or alpha <= 0:
        return
    area = canvas[rows, cols]
    top = patch * alpha
    if behind:
        area[...] = area + top * (1.0 - area[..., 3:4])
    else:
        area[...] = top + area * (1.0 - top[..., 3:4])


def over(top, bottom):
    """Premultiplied `top` in front of premultiplied `bottom`."""
    return top + bottom * (1.0 - top[..., 3:4])
