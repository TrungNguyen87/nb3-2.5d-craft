"""The small things that make a picture feel alive: blinks, light, sparkles, shadows.

Each one is zero at rest, so the first frame stays the painting.
"""

import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


def hex_rgb(colour):
    return np.array([int(colour.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255.0


def polygon_mask(shape, polygon, supersample=1):
    """A polygon as a float mask (0..1); supersample > 1 gives soft edges."""
    h, w = shape
    s = max(1, int(supersample))
    im = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(im).polygon([(x * s - 0.5, y * s - 0.5) for x, y in polygon], fill=255)
    if s > 1:
        im = im.resize((w, h), Image.BOX)
    return np.asarray(im, np.float32) / 255.0


def inpaint(rgb, hole, known=None, rounds=120):
    """Fill the hole with the colours around it: nearest first, then smoothed."""
    known = ~hole if known is None else known & ~hole
    if not known.any() or not hole.any():
        return rgb.copy()
    _, idx = ndimage.distance_transform_edt(~known, return_indices=True)
    out = rgb[idx[0], idx[1]].astype(np.float32)
    out[~hole] = rgb[~hole]
    padded = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
    inner = np.pad(hole, 1)
    ys, xs = np.nonzero(inner)
    for _ in range(rounds):
        padded[ys, xs] = (padded[ys - 1, xs] + padded[ys + 1, xs] + padded[ys, xs - 1] + padded[ys, xs + 1]) / 4.0
    return padded[1:-1, 1:-1]


# ------------------------------------------------------------------ eyes

def blink(rgba, eyes, openness=1.0, mood="blink", size=1.0):
    """The picture with its eyes partly shut, shut, or wide. openness 1 and size 1 change nothing.

    Glowing eyes on a dark face squash and become a bright curve. Painted eyes get
    a lid in their own skin colour that comes down with a lash line, so nothing
    around the eye is touched. Each eye's ellipse should cover the whole eye,
    whites and lashes included.
    """
    if not eyes or (openness > 0.985 and abs(size - 1.0) < 0.005):
        return rgba
    out = rgba.copy()
    H, W = rgba.shape[:2]
    for eye in eyes:
        cx, cy = eye["center"]
        rx, ry = eye["radius"]
        reach_x = rx * max(size, 1.0) * 1.7 + 6
        reach_y = ry * max(size, 1.0) * 2.4 + 6
        x0, x1 = max(0, int(cx - reach_x)), min(W, int(math.ceil(cx + reach_x)))
        y0, y1 = max(0, int(cy - reach_y)), min(H, int(math.ceil(cy + reach_y)))
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        patch = out[y0:y1, x0:x1, :3].astype(np.float32)
        Y, X = np.mgrid[y0:y1, x0:x1] + 0.5
        lum = patch @ np.array([0.299, 0.587, 0.114], np.float32)
        near = np.hypot((X - cx) / rx, (Y - cy) / ry)
        ring = (near > 1.3) & (near < 1.9)
        core = near <= 0.6
        glowing = core.any() and ring.any() and np.median(lum[ring]) < 90 and \
            np.median(lum[core]) > np.median(lum[ring]) + 70
        if glowing:
            result = _glowing_eye(patch, X, Y, x0, y0, cx, cy, rx, ry, openness, mood, size)
        else:
            result = _painted_eye(patch, lum, X, Y, x0, y0, cx, cy, rx, ry, openness, mood, size)
        out[y0:y1, x0:x1, :3] = np.clip(result + 0.5, 0, 255).astype(np.uint8)
    return out


def _sticker(patch, X, Y, x0, y0, cx, cy, sx, sy, drop, rx, ry, halo):
    """The eye itself, scaled about its centre, with a soft oval edge."""
    cols = cx + (X - cx) / sx - x0 - 0.5
    rows = cy + (Y - cy - drop) / sy - y0 - 0.5
    pixels = np.stack([ndimage.map_coordinates(patch[..., c], [rows, cols], order=1, mode="nearest")
                       for c in range(3)], axis=2)
    reach = np.hypot((X - cx) / (rx * sx + halo), (Y - cy - drop) / (ry * sy + halo))
    return pixels, np.clip((1.12 - reach) / 0.3, 0.0, 1.0)[..., None]


def _glowing_eye(patch, X, Y, x0, y0, cx, cy, rx, ry, openness, mood, size):
    halo = max(1.5, 0.3 * max(rx, ry))
    d = np.hypot((X - cx) / (rx + halo), (Y - cy) / (ry + halo))
    bare = inpaint(patch, d <= 1.0)
    if openness >= 0.3:
        drop = (1.0 - min(openness, 1.0)) * ry * 0.35
        pixels, a = _sticker(patch, X, Y, x0, y0, cx, cy, size, max(openness, 0.3) * size, drop, rx, ry, 0.6 * halo)
        return bare * (1 - a) + pixels * a
    core = np.hypot((X - cx) / (0.6 * rx), (Y - cy) / (0.6 * ry)) <= 1.0
    ink = np.median(patch[core], axis=0)
    line = _closed_eye(X.shape, cx - x0, cy - y0, rx, ry, mood, drop=0.12, bend=0.34)
    result = bare * (1 - line[..., None]) + ink * line[..., None]
    light = ndimage.gaussian_filter(line, max(1.0, ry * 0.3))[..., None]
    return result + (ink - result) * np.clip(light * 0.9, 0, 0.6)


def _painted_eye(patch, lum, X, Y, x0, y0, cx, cy, rx, ry, openness, mood, size):
    result = patch
    if abs(size - 1.0) >= 0.005:
        pixels, a = _sticker(patch, X, Y, x0, y0, cx, cy, size, size, 0.0, rx, ry, 1.0)
        result = patch * (1 - a) + pixels * a
    if openness > 0.985:
        return result
    near = np.hypot((X - cx) / (1.12 * rx), (Y - cy) / (1.3 * ry))
    # the lid's colour: the skin just under the eye, not its dark creases
    under = (near > 1.05) & (near < 1.7) & (Y > cy + 0.5 * ry)
    skin_pixels = patch[under] if under.sum() > 8 else patch[(near > 1.0) & (near < 1.6)]
    brightness = skin_pixels @ np.array([0.299, 0.587, 0.114], np.float32)
    skin = np.median(skin_pixels[brightness >= np.percentile(brightness, 45)], axis=0)
    inside = patch[np.hypot((X - cx) / rx, (Y - cy) / ry) <= 1.0]
    values = inside @ np.array([0.299, 0.587, 0.114], np.float32)
    ink = np.median(inside[values <= np.percentile(values, 12)], axis=0) * 0.85

    closed = min(1.0, 1.0 - max(0.0, openness))
    u = np.clip((X - cx) / (0.98 * rx), -1.0, 1.0)
    # where the lid's edge is: from the eye's own upper outline down to the shut curve
    top = cy - ry * np.sqrt(1.0 - (0.85 * u) ** 2)
    shut = cy + ry * _shut_curve(u, mood)
    if closed > 0.7:
        cover_edge = np.full(X.shape, np.inf)
    else:
        cover_edge = top + closed / 0.7 * (cy + ry * _shut_curve(u, "blink") - top) * 0.8
    cover = np.clip((1.0 - near) / 0.28 + 0.5, 0, 1) * np.clip(cover_edge - Y + 0.5, 0, 1)
    fill = _lid_skin(patch, near, skin, ry, int(cx * 7919 + cy * 31))
    # the lid lies over a ball: lit on top, shaded towards its edge, a soft crease above it
    dome = np.exp(-(((X - cx) / (0.75 * rx)) ** 2 + ((Y - cy + 0.3 * ry) / (0.55 * ry)) ** 2))
    lash = np.minimum(cover_edge, shut)
    shade = np.exp(-((Y - (lash - 0.35 * ry)) / (0.3 * ry)) ** 2)
    crease = np.exp(-((Y - (cy - 1.08 * ry * np.sqrt(1.0 - (0.8 * u) ** 2))) / max(0.9, 0.09 * ry)) ** 2)
    crease *= np.clip((0.92 - np.abs(u)) / 0.3, 0, 1) * np.clip((closed - 0.4) / 0.4, 0, 1)
    socket = np.clip((cy - Y) / (1.3 * ry), 0, 1)
    fill = fill * (1.0 + 0.03 * dome - 0.06 * socket - 0.06 * shade - 0.13 * crease)[..., None]
    result = result * (1 - cover[..., None]) + fill * cover[..., None]

    if closed > 0.7:
        line = _stroke(X.shape, cx - x0, cy - y0, rx, ry, lambda v: _shut_curve(v, mood), 0.34)
    else:
        edge = lambda v: (-np.sqrt(1.0 - (0.85 * v) ** 2) * (1.0 - closed / 0.875)
                          + closed / 0.875 * _shut_curve(v, "blink"))
        line = _stroke(X.shape, cx - x0, cy - y0, rx, ry, edge, 0.3) * min(1.0, closed * 3.0)
    colour = ink * 0.92 + skin * 0.08
    return result * (1 - line[..., None]) + colour * line[..., None]


def _shut_curve(u, mood):
    """The line of a shut eye in eye heights below its centre: a lid for a blink, an arch for a smile."""
    return 0.42 - 0.5 * (1.0 - u * u) if mood == "happy" else 0.3 + 0.42 * (1.0 - u * u)


def _lid_skin(patch, near, skin, ry, seed):
    """Skin over an eye: the light of the skin round it carried across, with its grain."""
    # skin of the same hue, lit or shaded: a socket under a brow is darker than the cheek
    lum = patch @ np.array([0.299, 0.587, 0.114], np.float32)
    base = float(skin @ np.array([0.299, 0.587, 0.114], np.float32)) + 1.0
    hue = np.abs((patch + 1.0) / (lum + 1.0)[..., None] - (skin + 1.0) / base).max(axis=2)
    like = (near > 1.05) & (near < 2.4) & (hue < 0.13) & (lum > 0.55 * base) & (lum < 1.3 * base)
    if like.sum() < 12:
        return np.broadcast_to(skin, patch.shape).astype(np.float32)
    weight = like.astype(np.float32)
    fill = np.broadcast_to(skin, patch.shape).astype(np.float32)
    for sigma in (1.4 * ry, 0.7 * ry, 0.35 * ry):          # wide first, then as fine as skin is near
        w = ndimage.gaussian_filter(weight, max(sigma, 1.0))
        v = np.stack([ndimage.gaussian_filter(patch[..., c] * weight, max(sigma, 1.0)) for c in range(3)], axis=2)
        trust = np.clip(w / 0.12, 0, 1)[..., None]
        fill = fill * (1 - trust) + v / np.maximum(w, 1e-6)[..., None] * trust
    detail = (patch - ndimage.gaussian_filter(patch, (1.5, 1.5, 0))).mean(axis=2)
    core = ndimage.binary_erosion(like, iterations=2)
    core = core if core.sum() > 12 else like
    spread = 1.4826 * float(np.median(np.abs(detail[core] - np.median(detail[core]))))
    noise = ndimage.gaussian_filter(np.random.default_rng(seed % (2 ** 32)).standard_normal(near.shape), 0.8)
    noise *= 0.7 * min(spread, 4.0) / max(float(noise.std()), 1e-6)
    return fill + noise[..., None].astype(np.float32)


def _stroke(shape, cx, cy, rx, ry, curve, weight, s=4):
    """A painted line along cy + ry * curve(u), u -1..1 over the eye: thick in the middle, fine at its ends."""
    u = np.linspace(-1.0, 1.0, 33)
    x = cx + u * rx * 0.98
    y = cy + ry * curve(u)
    half = max(1.6, ry * weight) / 2 * (0.32 + 0.68 * np.sqrt(np.clip(1.0 - u * u, 0, 1)))
    im = Image.new("L", (shape[1] * s, shape[0] * s), 0)
    d = ImageDraw.Draw(im)
    outline = list(zip(x * s, (y - half) * s)) + list(zip(x[::-1] * s, (y + half)[::-1] * s))
    d.polygon([(float(a), float(b)) for a, b in outline], fill=255)
    for i in (0, -1):
        r = float(half[i]) * s
        d.ellipse((float(x[i]) * s - r, float(y[i]) * s - r, float(x[i]) * s + r, float(y[i]) * s + r), fill=255)
    line = np.asarray(im.resize((shape[1], shape[0]), Image.LANCZOS), np.float32) / 255.0
    return ndimage.gaussian_filter(line, 0.5)


def _closed_eye(shape, cx, cy, rx, ry, mood, drop=0.12, bend=0.34, s=4):
    """A shut eye as a soft-edged curve: a lid for a blink, an arch for a smile."""
    im = Image.new("L", (shape[1] * s, shape[0] * s), 0)
    d = ImageDraw.Draw(im)
    pts = []
    for i in range(25):
        u = i / 12.0 - 1.0
        curve = 1.0 - u * u
        y = cy + ry * drop + (ry * bend * curve if mood != "happy" else ry * 0.12 - ry * 1.2 * bend * curve)
        pts.append(((cx + u * rx * 0.98) * s, y * s))
    width = max(1.3, ry * 0.3) * s
    d.line(pts, fill=255, width=int(round(width)), joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=255)
    return np.asarray(im.resize((shape[1], shape[0]), Image.LANCZOS), np.float32) / 255.0


# ------------------------------------------------------------------ sparkles

def split_sparkles(rgba, rig):
    """Lift the little loose specks off the figure so they can float on their own.

    rig["sparkles"]: "auto" (every small detached speck), False, or a list of
    [x, y, radius] circles that name them.
    """
    want = rig.get("sparkles", "auto")
    if want is False or want == []:
        return rgba, []
    alpha = rgba[..., 3]
    labels, n = ndimage.label(alpha > 24, structure=np.ones((3, 3)))
    if n < 2:
        return rgba, []
    sizes = ndimage.sum(np.ones(alpha.shape), labels, np.arange(1, n + 1))
    main = int(np.argmax(sizes)) + 1
    keep = [p for p in rig["parts"] if p["role"] in ("foot", "arm", "item", "wing", "tail", "sway", "prop")]
    guarded = np.zeros(alpha.shape, bool)
    for p in keep:
        guarded |= polygon_mask(alpha.shape, p["polygon"]) > 0.5
    out = rgba.copy()
    sprites = []
    rgb = rgba[..., :3].astype(np.float32)
    tint = (rgb.max(axis=2) - rgb.min(axis=2)) / np.maximum(rgb.max(axis=2), 1.0)
    colourful = ndimage.mean(tint, labels, np.arange(1, n + 1))
    smallest = max(4.0, (0.006 * rig["height"]) ** 2)
    order = [int(i) + 1 for i in np.argsort(-sizes)]
    for i in order:
        if i == main or sizes[i - 1] > 0.015 * sizes[main - 1] or len(sprites) >= 24:
            continue
        if not isinstance(want, list) and (sizes[i - 1] < smallest or colourful[i - 1] < 0.16):
            continue                                   # a grey speck is not a sparkle
        blob = labels == i
        ys, xs = np.nonzero(blob)
        cx, cy = xs.mean() + 0.5, ys.mean() + 0.5
        if isinstance(want, list):
            if not any(math.hypot(cx - x, cy - y) <= r for x, y, r in want):
                continue
        elif guarded[ys, xs].mean() > 0.5:
            continue
        soft = ndimage.binary_dilation(blob, iterations=3) & (out[..., 3] > 0) & ((labels == 0) | blob)
        yy, xx = np.nonzero(soft)
        x0, x1, y0, y1 = xx.min(), xx.max() + 1, yy.min(), yy.max() + 1
        patch = np.where(soft[y0:y1, x0:x1, None], rgba[y0:y1, x0:x1], 0).astype(np.uint8)
        sprites.append({"rgba": patch, "origin": (int(x0), int(y0)), "center": (float(cx), float(cy))})
        out[soft] = 0
    return out, sprites


def sprite_motion(i, t, height):
    """Drift and twinkle of sparkle i at time t: (dx, dy, alpha). All zero-change at t=0."""
    lag = (i * 0.37) % 1.0
    a = 0.014 * height
    dy = -a * (math.sin(2 * math.pi * (t + lag)) - math.sin(2 * math.pi * lag))
    dx = 0.5 * a * (math.cos(2 * math.pi * (t + lag)) - math.cos(2 * math.pi * lag))
    dim = (1 - math.cos(2 * math.pi * t * (1 + i % 2))) / 2
    return dx, dy, 1.0 - 0.45 * dim


# ------------------------------------------------------------------ flames, lightning, water

def _still_paint(patch, saturation, hot, height):
    """Paint a flame or a bolt must leave alone: grey or dark, solid, and more than a speck."""
    rgb, alpha = patch[..., :3], patch[..., 3] / 255.0
    grey = (saturation < 0.25) & (rgb @ np.array([0.299, 0.587, 0.114], np.float32) < 200)  # not white-hot
    still = (alpha > 0.5) & (grey | (rgb.max(axis=2) < 110))
    rim = max(2, int(round(0.008 * height)))           # dim paint between flame and open air is its outline
    still &= ~(ndimage.maximum_filter(alpha < 0.5, size=2 * rim + 1)
               & ndimage.maximum_filter(hot > 0.5, size=2 * rim + 1))
    labels, _ = ndimage.label(still, np.ones((3, 3)))  # a speck of dark is the flame's own shading
    return still & (np.bincount(labels.ravel())[labels] >= max(8, int((0.012 * height) ** 2)))


def living(rgba, regions, t, height):
    """Make painted flames flicker and painted lightning crackle, using their own pixels.

    regions: [{"kind": "flame"|"lightning"|"ripple", "polygon": [[x, y], ...],
    "strength": 1.0, "anchor": "bottom"|"top"|"none"}]. Only the bright, coloured
    paint inside a flame or lightning polygon moves; grey or dark paint (a bar, a
    blade) is held, and the moving paint stops short of it, so nothing bends it.
    "anchor" is the side that is held (flames: their bottom; drips: their top). At
    t = 0 (and 1) nothing changes.
    """
    if not regions or t % 1.0 == 0.0:
        return rgba
    out = rgba
    H, W = rgba.shape[:2]
    for index, region in enumerate(regions):
        kind = region.get("kind", "flame")
        strength = float(region.get("strength", 1.0))
        amp = max(0.6, 0.0065 * height) * strength
        wave_length = max(8.0, 0.12 * height)
        anchor = region.get("anchor", "bottom" if kind == "flame" else "none")
        pts = np.asarray(region["polygon"], float)
        soft = max(3.0, 0.2 * float(min(np.ptp(pts[:, 0]), np.ptp(pts[:, 1]))))       # no hard trace edge
        reach = int(math.ceil(amp * 2 + soft / 2)) + 3
        x0, y0 = max(0, int(pts[:, 0].min()) - reach), max(0, int(pts[:, 1].min()) - reach)
        x1, y1 = min(W, int(pts[:, 0].max()) + reach), min(H, int(pts[:, 1].max()) + reach)
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        patch = out[y0:y1, x0:x1].astype(np.float32)
        inside = polygon_mask((y1 - y0, x1 - x0), pts - (x0, y0)) > 0.5
        edge = ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)
        weight = np.clip(0.5 + edge / soft, 0, 1)
        weight = weight * weight * (3.0 - 2.0 * weight)
        rgb = patch[..., :3]
        top = rgb.max(axis=2)
        saturation = (top - rgb.min(axis=2)) / np.maximum(top, 1.0)
        still = np.zeros(top.shape, bool)
        if kind != "ripple":
            hot = np.clip((saturation - 0.32) / 0.2, 0, 1) * np.clip((top - 110) / 60.0, 0, 1) * (patch[..., 3] / 255.0)
            weight = weight * ndimage.maximum_filter(hot, size=max(3, int(amp * 1.5) | 1))
            still = _still_paint(patch, saturation, hot, height)
        weight = ndimage.gaussian_filter(weight.astype(np.float32), 1.5)
        weight[still] = 0                  # after the blur, which would leak onto it
        if weight.max() < 0.05:
            continue
        Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        if anchor in ("bottom", "top"):               # the held side stays put, the tips move
            low, high = pts[:, 1].min(), pts[:, 1].max()
            far = (high - Y) / max(high - low, 1.0) if anchor == "bottom" else (Y - low) / max(high - low, 1.0)
            weight = weight * np.clip(far * 1.6, 0, 1).astype(np.float32)
        light = 1.0
        if kind == "lightning":
            def jitter(step):
                return np.random.default_rng(1000 * index + step).uniform(-1, 1, 4)
            step = int(t * 12) % 12
            j = jitter(step) - jitter(0) if step else np.zeros(4)
            noise_x = np.sin(Y / (0.22 * wave_length) + 7 * j[2]) - np.sin(Y / (0.22 * wave_length))
            noise_y = np.sin(X / (0.22 * wave_length) + 7 * j[3]) - np.sin(X / (0.22 * wave_length))
            dx = amp * (0.6 * noise_x + 0.3 * j[0])
            dy = amp * (0.6 * noise_y + 0.3 * j[1])
            light = 1.0 + 0.45 * max(0.0, j[2]) * strength - 0.15 * max(0.0, -j[2])
        else:
            def flow(time):
                k = 2 * math.pi / wave_length
                return (np.sin(k * (0.7 * X + Y) + 2 * math.pi * 2 * time)
                        + 0.6 * np.sin(k * (-1.3 * X + 0.8 * Y) + 2 * math.pi * 3 * time))
            d = flow(t) - flow(0.0)
            if kind == "ripple":
                dx, dy = amp * 0.7 * d, amp * 0.15 * d
            else:                                  # flames: lick upwards and sideways
                dx, dy = amp * 0.6 * d, amp * 0.8 * d
                light = 1.0 + 0.10 * strength * (math.sin(2 * math.pi * 3 * t) + 0.5 * math.sin(2 * math.pi * 5 * t))
        dx, dy = dx * weight, dy * weight
        if still.any():                    # nor may the paint beside it be dragged over it
            room = np.maximum(ndimage.distance_transform_edt(~still) - 2.0, 0.0)
            short = np.minimum(1.0, room / np.maximum(np.hypot(dx, dy), 1e-6))
            dx, dy = dx * short, dy * short
        coords = [Y - y0 - dy, X - x0 - dx]
        alpha = patch[..., 3:4] / 255.0
        pm = np.concatenate([patch[..., :3] * alpha, patch[..., 3:4]], axis=2)
        moved = np.stack([ndimage.map_coordinates(pm[..., c], coords, order=1, mode="nearest") for c in range(4)], 2)
        a = moved[..., 3:4] / 255.0
        colour = np.where(a > 1e-3, moved[..., :3] / np.maximum(a, 1e-3), 0)
        lit = np.clip(weight, 0, 1)
        if kind == "flame" and light != 1.0:
            # the flicker sits on the brightest paint, so it follows the flame and not the trace
            lum = colour @ np.array([0.299, 0.587, 0.114], np.float32)
            among = lum[inside & (lit > 0.5) & (a[..., 0] > 0.5)]
            if among.size > 8:
                low, high = np.percentile(among, (50, 95))
                core = np.clip((lum - low) / max(float(high - low), 8.0), 0, 1)
                lit = lit * core * core * (3.0 - 2.0 * core)
        if light > 1.0:                        # towards white, never past it
            colour = colour + (255.0 - colour) * np.clip((light - 1.0) * 1.8 * lit, 0, 1)[..., None]
        elif light < 1.0:                      # towards amber: a dimmed flame is not olive
            colour = colour * (1.0 + (light - 1.0) * lit[..., None] * np.array([0.3, 0.75, 1.0], np.float32))
        new = np.concatenate([np.clip(colour, 0, 255), moved[..., 3:4]], axis=2)
        changed = weight > 0.004
        if out is rgba:
            out = rgba.copy()
        out[y0:y1, x0:x1][changed] = np.clip(new[changed] + 0.5, 0, 255).astype(np.uint8)
    return out


# ------------------------------------------------------------------ light and ground

def add_glow(canvas, center, radius, colour, strength, spill=1.0):
    """Pulsing light around a crystal or lantern, on a premultiplied canvas.

    spill 1 lets the light reach into the air around it (flames, lanterns);
    0 keeps it on the paint (runes on a blade, a gem set in armour).
    """
    if strength <= 0.005:
        return
    H, W = canvas.shape[:2]
    reach = max(3.0, radius * 3.4)
    cx, cy = center
    x0, x1 = max(0, int(cx - reach)), min(W, int(cx + reach) + 1)
    y0, y1 = max(0, int(cy - reach)), min(H, int(cy + reach) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    Y, X = np.mgrid[y0:y1, x0:x1] + 0.5
    d = np.hypot(X - cx, Y - cy) / reach
    light = np.clip(strength * np.exp(-5.0 * d * d) * np.clip(1.0 - d, 0, 1) * 1.3, 0, 1).astype(np.float32)
    tint = hex_rgb(colour)
    tint = tint + (1.0 - tint) * 0.25
    area = canvas[y0:y1, x0:x1]
    a = area[..., 3].copy()
    paint = area[..., :3] / np.maximum(a, 1e-6)[..., None]
    # what is bright swells, in its own hue more than in the light's; dark paint in front
    # of the light (a cage, a setting) stays dark, or the glow would bleach it
    lum = paint @ np.array([0.299, 0.587, 0.114], np.float32)
    middle = (d < 0.3) & (a > 0.5)
    bright = max(float(np.percentile(lum[middle], 95)) if middle.sum() > 8 else 1.0, 0.25)
    own = np.clip((lum / bright - 0.45) / 0.45, 0, 1)
    own = np.maximum(own * own * (3.0 - 2.0 * own), 0.25 * min(spill, 1.0))
    hue = paint / np.maximum(paint.max(axis=2), 0.05)[..., None]
    boost = np.clip(0.7 * light * own, 0, 1)[..., None]
    paint = paint + boost * np.clip(0.55 * hue + 0.45 * tint - paint, 0, 1)
    paint += np.clip(0.45 * light * own * own, 0, 1)[..., None] * tint * np.clip(1.0 - paint, 0, 1)
    halo = 0.55 * spill * light * (1.0 - a)
    area[..., :3] = paint * a[..., None] + tint * halo[..., None]
    area[..., 3] = a + halo


def open_shadow(layer, figure_alpha, margin=2):
    """The painted floor shadow as it would look with the figure lifted off it.

    Nothing was ever painted under the feet, so each hidden stretch of a row is
    blended from the shadow on either side of it. margin: how far around the figure
    counts as hidden; wide enough, and the dark contact under the feet goes too.
    """
    hidden = ndimage.binary_dilation(figure_alpha > 0, iterations=max(1, int(margin)))
    out = layer.astype(np.float32)
    out[..., :3] *= out[..., 3:4] / 255.0
    columns = np.arange(layer.shape[1])
    for y in np.nonzero((layer[..., 3] > 0).any(axis=1))[0]:
        gap = hidden[y]
        if gap.any() and not gap.all():
            for c in range(4):
                out[y, gap, c] = np.interp(columns[gap], columns[~gap], out[y, ~gap, c])
    soft = max(2.0, len(columns) * 0.004)
    out[hidden] = ndimage.gaussian_filter(out, (2 * soft, soft, 0))[hidden]
    out[..., :3] /= np.maximum(out[..., 3:4] / 255.0, 1e-6)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def shadow(shape, center, width, lift):
    """A soft ellipse on the ground, smaller and fainter the higher the figure is."""
    H, W = shape
    out = np.zeros((H, W, 4), np.float32)
    high = min(1.0, max(0.0, lift) / 0.35)
    rx = max(2.0, width / 2.0 * (1 - 0.35 * high))
    ry = max(1.5, rx * 0.17)
    cx, cy = center
    x0, x1 = max(0, int(cx - 1.15 * rx - 1)), min(W, int(cx + 1.15 * rx) + 2)     # the fade ends at 1.15
    y0, y1 = max(0, int(cy - 1.15 * ry - 1)), min(H, int(cy + 1.15 * ry) + 2)
    if x1 <= x0 or y1 <= y0:
        return out
    Y, X = np.mgrid[y0:y1, x0:x1] + 0.5
    d = np.hypot((X - cx) / rx, (Y - cy) / ry)
    a = 0.26 * (1 - 0.6 * high) * np.clip((1.15 - d) / 0.45, 0, 1)
    out[y0:y1, x0:x1, 3] = a
    out[y0:y1, x0:x1, :3] = np.array([0.16, 0.13, 0.2], np.float32) * a[..., None]
    return out


# ------------------------------------------------------------------ particles

STAR = [(0.0, -1.0), (0.22, -0.22), (1.0, 0.0), (0.22, 0.22), (0.0, 1.0), (-0.22, 0.22), (-1.0, 0.0), (-0.22, -0.22)]
ZED = [(-0.8, -1.0), (0.8, -1.0), (0.8, -0.62), (-0.12, 0.58), (0.8, 0.58), (0.8, 1.0),
       (-0.8, 1.0), (-0.8, 0.62), (0.12, -0.58), (-0.8, -0.58)]
BANG = [(-0.24, -1.0), (0.24, -1.0), (0.13, 0.36), (-0.13, 0.36)]

_cache = {}


def particle_sprite(kind, radius, angle, colour="#ffd86a"):
    """An RGBA float premultiplied sprite of a star, a Z or an exclamation mark."""
    r = max(2, int(round(radius)))
    key = (kind, r, int(round(angle / 6.0)), colour)
    if key in _cache:
        return _cache[key]
    s = 4
    side = r * 4
    im = Image.new("RGBA", (side * s, side * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = side * s / 2
    a = math.radians(angle)

    def pts(shape, k=1.0):
        return [(c + k * r * s * (x * math.cos(a) - y * math.sin(a)),
                 c + k * r * s * (x * math.sin(a) + y * math.cos(a))) for x, y in shape]

    ink = (66, 45, 44, 255)
    edge = max(2, int(r * s * 0.2))
    if kind == "star":
        d.polygon(pts(STAR), fill=(255, 244, 186, 255))
        d.polygon(pts(STAR, 0.45), fill=(255, 255, 244, 255))
    elif kind == "z":
        d.polygon(pts(ZED), fill=(226, 236, 255, 255))
        d.line(pts(ZED) + pts(ZED)[:2], fill=ink, width=edge, joint="curve")
    else:
        for shape, extra in ((BANG, None), (None, (0.0, 0.76))):
            if shape:
                d.polygon(pts(shape), fill=(255, 208, 74, 255))
                d.line(pts(shape) + pts(shape)[:2], fill=ink, width=edge, joint="curve")
            else:
                x, y = pts([extra])[0]
                k = r * s * 0.22
                d.ellipse((x - k, y - k, x + k, y + k), fill=(255, 208, 74, 255), outline=ink, width=edge)
    im = im.resize((side, side), Image.LANCZOS)
    out = np.asarray(im, np.float32) / 255.0
    out = out.copy()
    out[..., :3] *= out[..., 3:4]
    if kind == "star":
        halo = np.clip(ndimage.gaussian_filter(out[..., 3], r * 0.4) * 1.1, 0, 0.75)
        tint = hex_rgb(colour)
        under = np.dstack([tint[0] * halo, tint[1] * halo, tint[2] * halo, halo]).astype(np.float32)
        out = out + under * (1 - out[..., 3:4])
    _cache[key] = out
    return out


def stamp(canvas, sprite, center, alpha=1.0):
    """Put a small premultiplied sprite on the canvas, centred at a point."""
    H, W = canvas.shape[:2]
    h, w = sprite.shape[:2]
    x0, y0 = int(round(center[0] - w / 2)), int(round(center[1] - h / 2))
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if ax1 <= ax0 or ay1 <= ay0 or alpha <= 0:
        return
    top = sprite[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] * alpha
    area = canvas[ay0:ay1, ax0:ax1]
    area[...] = top + area * (1 - top[..., 3:4])
