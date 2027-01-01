"""The rig: which pixels are the hat, the head, the arms, the feet, and where they turn.

A rig is a small JSON file next to the picture. `propose` guesses one from the
silhouette; `overlay` draws it on the picture so that an agent (or a person) can
look, correct the numbers and look again. Coordinates are picture pixels.
"""

import json
import math
import re

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import held

ROLES = ("body", "head", "hat", "arm", "item", "foot", "tail", "wing", "sway", "prop")
Z_BY_ROLE = {"foot": -2, "wing": -1, "tail": -1, "body": 0, "prop": 0, "sway": 1, "head": 2, "hat": 3, "arm": 4, "item": 5}
FEATHER_BY_ROLE = {"foot": 0.012, "hat": 0.016, "head": 0.022, "arm": 0.028, "item": 0.012, "tail": 0.02,
                   "wing": 0.02, "sway": 0.05, "body": 0.02, "prop": 0.02}
VIEWS = ("front", "three_quarter", "side", "back")
FACINGS = ("camera", "right", "left", "away")
FX_KINDS = ("flame", "lightning", "ripple")


class RigError(ValueError):
    pass


def validate(rig):
    """Fill defaults, check names and numbers. Returns a new dict."""
    if not isinstance(rig, dict):
        raise RigError("a rig is a JSON object")
    out = dict(rig)
    size = out.get("size")
    if not (isinstance(size, (list, tuple)) and len(size) == 2 and min(size) > 0):
        raise RigError('rig needs "size": [width, height] of the picture it was made for')
    w, h = size
    out.setdefault("version", 1)
    out.setdefault("view", "front")
    out.setdefault("facing", {"front": "camera", "back": "away"}.get(out["view"], "right"))
    if out["view"] not in VIEWS:
        raise RigError(f'"view" is one of {VIEWS}, not {out["view"]!r}')
    if out["facing"] not in FACINGS:
        raise RigError(f'"facing" is one of {FACINGS}, not {out["facing"]!r}')
    out.setdefault("anchor", [w / 2, h - 1])
    out.setdefault("height", h)
    out.setdefault("eyes", [])
    out.setdefault("glows", [])
    out.setdefault("sparkles", "auto")
    out.setdefault("fx", [])
    for f in out["fx"]:
        if f.get("kind", "flame") not in FX_KINDS or len(f.get("polygon", ())) < 3:
            raise RigError(f'each fx needs "kind" (one of {FX_KINDS}) and a "polygon" with three or more points')

    parts, names = [], set()
    for i, p in enumerate(out.get("parts", [])):
        p = dict(p)
        name = p.get("name")
        if not name or name in names or name == "root":
            raise RigError(f"part {i}: every part needs its own name (not {name!r})")
        names.add(name)
        role = p.get("role", name.split("_")[0])
        if role not in ROLES:
            raise RigError(f'part "{name}": role is one of {ROLES}, not {role!r}')
        p["role"] = role
        p.setdefault("side", None)
        if p["side"] not in (None, "left", "right"):
            raise RigError(f'part "{name}": side is "left" or "right" as seen on screen, not {p["side"]!r}')
        if role != "body":
            poly = p.get("polygon")
            if not (isinstance(poly, list) and len(poly) >= 3 and all(len(q) == 2 for q in poly)):
                raise RigError(f'part "{name}": needs "polygon": [[x, y], ...] with at least three points')
        pivot = p.get("pivot")
        if pivot is None:
            raise RigError(f'part "{name}": needs "pivot": [x, y], the point it turns around')
        if not (-0.2 * w <= pivot[0] <= 1.2 * w and -0.2 * h <= pivot[1] <= 1.2 * h):
            raise RigError(f'part "{name}": pivot {pivot} is far outside the picture')
        p.setdefault("z", Z_BY_ROLE[role])
        p.setdefault("feather", FEATHER_BY_ROLE[role])
        if not all(isinstance(p[key], (int, float)) for key in ("z", "feather")):
            raise RigError(f'part "{name}": "z" and "feather" are numbers')
        if "swing" in p and not (isinstance(p["swing"], (int, float)) and p["swing"] >= 0):
            raise RigError(f'part "{name}": "swing" is a number from 0 up (1 = the full movement)')
        parts.append(p)
    if not any(p["role"] == "body" for p in parts):
        parts.insert(0, {"name": "body", "role": "body", "side": None, "pivot": list(out["anchor"]),
                         "z": 0, "feather": FEATHER_BY_ROLE["body"]})
    by_name = {p["name"]: p for p in parts}
    for p in parts:
        parent = p.get("parent") or default_parent(p, parts)
        if parent != "root" and parent not in by_name:
            raise RigError(f'part "{p["name"]}": unknown parent "{parent}"')
        p["parent"] = parent
    for p in parts:                                    # no loops
        seen, q = set(), p
        while q["parent"] != "root":
            if q["name"] in seen:
                raise RigError(f'part "{p["name"]}": its parents form a circle')
            seen.add(q["name"])
            q = by_name[q["parent"]]
    out["parts"] = parts
    for e in out["eyes"]:
        if len(e.get("center", ())) != 2 or len(e.get("radius", ())) != 2:
            raise RigError('each eye needs "center": [x, y] and "radius": [rx, ry]')
    for g in out["glows"]:
        if len(g.get("center", ())) != 2 or not g.get("radius"):
            raise RigError('each glow needs "center": [x, y] and "radius": r')
        if not re.fullmatch(r"#?[0-9a-fA-F]{6}", str(g.setdefault("color", "#ffd86a"))):
            raise RigError(f'glow colour {g["color"]!r}: write it as "#rrggbb", e.g. "#ffa41e"')
    return out


def default_parent(part, parts):
    names = {p["role"]: p["name"] for p in parts}
    role = part["role"]
    body = names.get("body", "root")
    if role == "body":
        return "root"
    if role in ("foot", "prop"):
        return "root"
    if role == "hat":
        return names.get("head", body)
    if role == "item":
        for p in parts:
            if p["role"] == "arm" and p["side"] == part["side"]:
                return p["name"]
        return body
    return body


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:          # Windows editors add a byte-order mark
            return validate(json.load(f))
    except RigError as error:
        raise RigError(f"{path}: {error}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RigError(f"{path} is not a UTF-8 JSON file: {error}") from None
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        raise RigError(f"{path}: a value has the wrong form (a point is [x, y], a size or radius "
                       "is a number, parts, eyes and glows are objects)") from None


def save(rig, path):
    clean = {k: v for k, v in rig.items()}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=1)
        f.write("\n")


# ------------------------------------------------------------------ proposing

def _hsv(rgb):
    c = rgb.astype(np.float32) / 255.0
    v = c.max(axis=2)
    mn = c.min(axis=2)
    s = np.where(v > 0, (v - mn) / np.maximum(v, 1e-6), 0)
    return s, v


def _main_body(mask):
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        raise RigError("the picture is empty: nothing is opaque")
    sizes = ndimage.sum(mask, labels, np.arange(1, n + 1))
    return labels == (int(np.argmax(sizes)) + 1)


def _extent(mask):
    """Per row: width between the outermost pixels (0 for empty rows)."""
    has = mask.any(axis=1)
    left = np.argmax(mask, axis=1)
    right = mask.shape[1] - 1 - np.argmax(mask[:, ::-1], axis=1)
    return np.where(has, right - left + 1, 0), left, right


def _core(mask, height):
    """The silhouette without its thin parts (a blade, a flame, an antenna), to measure head and body by."""
    reach = 0.05 * height
    deep = ndimage.distance_transform_edt(np.pad(mask, 2)) > reach
    if not deep.any():
        return mask
    return (ndimage.distance_transform_edt(~deep) <= reach)[2:-2, 2:-2] & mask


def _catch_lights(rgba, region, height):
    """Big glossy eyes: two small white lights side by side, each in the dark of an iris. Returns the two
    eyes, or []. Small eyes are left alone: armour and buckles glint in just the same way."""
    lum = rgba[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32) / 255.0
    s, _ = _hsv(rgba[..., :3])
    opaque = rgba[..., 3] > 200
    h, w = lum.shape
    labels, _ = ndimage.label(opaque & region & (lum > 0.72) & (s < 0.35))
    lights = []
    for i, box in enumerate(ndimage.find_objects(labels), 1):
        spot = labels[box] == i
        area, (bh, bw) = int(spot.sum()), spot.shape
        if not (0.008 * height) ** 2 <= area <= (0.045 * height) ** 2 or area < 0.45 * bw * bh \
                or max(bw, bh) > 2.5 * min(bw, bh):
            continue
        cy, cx = ndimage.center_of_mass(spot)
        cx, cy = cx + box[1].start, cy + box[0].start
        near = max(bw, bh) / 2 + 1
        far = near + max(2.0, 0.012 * height)
        yy, xx = np.mgrid[max(0, int(cy - far)):min(h, int(cy + far) + 2), max(0, int(cx - far)):min(w, int(cx + far) + 2)]
        away = np.hypot(xx - cx, yy - cy)
        ring = (away > near) & (away <= far) & opaque[yy, xx]
        if ring.sum() >= 8 and np.percentile(lum[yy, xx][ring], 60) <= 0.25:
            lights.append((area, cx, cy))
    pairs = [(min(a[0], b[0]) - abs(a[2] - b[2]), a, b) for i, a in enumerate(lights) for b in lights[i + 1:]
             if abs(a[2] - b[2]) <= 0.05 * height and 0.07 * height < abs(a[1] - b[1]) < 0.45 * height
             and max(a[0], b[0]) <= 4 * min(a[0], b[0])]
    if not pairs:
        return []
    eyes = []
    reach = int(0.08 * height)
    for _, cx, cy in sorted(max(pairs)[1:], key=lambda light: light[1]):
        x0, y0 = max(0, int(cx) - reach), max(0, int(cy) - reach)
        window = (slice(y0, int(cy) + reach + 1), slice(x0, int(cx) + reach + 1))
        yy, xx = np.mgrid[window[0].start:min(h, window[0].stop), window[1].start:min(w, window[1].stop)]
        disc = np.hypot(xx - cx, yy - cy) <= reach
        for limit in (0.3, 0.45):                       # pupil and lashes; else the iris too
            dark = (lum[yy, xx] < limit) & opaque[yy, xx] & disc
            parts, _ = ndimage.label(ndimage.binary_opening(dark, iterations=max(1, int(0.004 * height))))
            beside = parts[(np.hypot(xx - cx, yy - cy) <= 0.03 * height) & (parts > 0)]
            if not beside.size:
                continue
            iris = ndimage.binary_fill_holes(parts == np.bincount(beside).argmax())
            rows, cols = np.nonzero(iris)
            rx, ry = (np.ptp(cols) + 1) / 2, (np.ptp(rows) + 1) / 2
            if ry >= 0.5 * rx:
                break
        else:
            return []
        if max(rx, ry) < 0.025 * height:                # a glint in a crevice, not an eye
            return []
        eyes.append({"center": [round(float(cols.mean()) + x0, 1), round(float(rows.mean()) + y0, 1)],
                     "radius": [round(float(rx), 1), round(float(ry), 1)]})
    return eyes


def _face(rgba, top, bottom, height):
    """The box (x0, y0, x1, y1) round the face, found by its skin colour, or None."""
    c = rgba[..., :3].astype(np.float32)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    high, low = c.max(axis=2), c.min(axis=2)
    s, _ = _hsv(rgba[..., :3])
    hue = np.where((r >= g) & (g >= b) & (high > low), 60 * (g - b) / np.maximum(high - low, 1), 400)
    skin = (rgba[..., 3] > 200) & (hue >= 8) & (hue <= 33) & (s >= 0.22) & (s <= 0.68) & (high >= 110)
    skin[:max(0, int(top))] = skin[int(bottom):] = False
    labels, n = ndimage.label(ndimage.binary_opening(skin))
    if not n:
        return None
    sizes = np.bincount(labels.ravel())[1:]
    rows, cols = ndimage.find_objects(labels)[int(np.argmax(sizes))]
    w, h = cols.stop - cols.start, rows.stop - rows.start
    if sizes.max() < (0.06 * height) ** 2 or not 0.1 * height <= w <= 0.45 * height or h > 0.45 * height:
        return None                                     # a button, or skin, hair and leather run together
    return cols.start, rows.start, cols.stop, rows.stop


def find_eyes(rgba, top, bottom, height, face=None):
    """Two eyes between rows top and bottom: glowing ones on a dark face, ones with a catch-light in
    each, or dark ones on a light face. With a face box, dark ones are only looked for on the face."""
    rgb = rgba[..., :3]
    opaque = rgba[..., 3] > 200
    s, v = _hsv(rgb)
    region = np.zeros(opaque.shape, bool)
    region[max(0, int(top)):int(bottom)] = True
    candidates = (("glow", (v > 0.82) & (s > 0.25)), ("dark", v < 0.34))
    for kind, m in candidates:
        if kind == "dark":
            lit = _catch_lights(rgba, region, height)
            if lit:
                return lit
            if face:                    # gaps in armour and hair look just like eyes: keep to the face
                x0, y0, x1, y1 = face
                inside = np.zeros(region.shape, bool)
                inside[y0:y1, x0:x1] = True
                region = region & inside
        m = ndimage.binary_opening(m & opaque & region)
        labels, n = ndimage.label(m)
        blobs = []
        for i in range(1, n + 1):
            ys, xs = np.nonzero(labels == i)
            area = len(ys)
            if area < max(4, (height * 0.012) ** 2) or area > (height * 0.14) ** 2:
                continue
            bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
            if bw > 2.2 * bh or bh > 3.0 * bw or area < 0.5 * bw * bh:
                continue
            blob = labels == i
            ring = ndimage.binary_dilation(blob, iterations=max(2, int(height * 0.02))) & ~ndimage.binary_dilation(blob) & opaque
            if ring.sum() < 4:
                continue
            if kind == "dark":
                if float(np.median(v[ring])) <= 0.55:
                    continue
            # a big glow lights much of the ring round it, so the darker part of the ring speaks for it;
            # a small one must sit in the dark outright, or every glint on gilding would count
            elif float(np.percentile(v[ring], 35 if max(bw, bh) >= 0.044 * height else 50)) >= 0.45:
                continue
            blobs.append((area, float(xs.mean()), float(ys.mean()), bw / 2 + 0.5, bh / 2 + 0.5))
        best, score = None, 1e9
        for i, a in enumerate(blobs):
            for b in blobs[i + 1:]:
                dx, dy = abs(a[1] - b[1]), abs(a[2] - b[2])
                ratio = max(a[0], b[0]) / min(a[0], b[0])
                if dy > 0.045 * height or not 0.07 * height < dx < 0.45 * height or ratio > 3.0:
                    continue
                sc = dy / height + 0.05 * (ratio - 1) - 0.1 * min(a[0], b[0]) / height ** 2 * 100
                if sc < score:
                    best, score = (a, b), sc
        if best:
            eyes = sorted(best, key=lambda e: e[1])
            return [{"center": [round(e[1], 1), round(e[2], 1)], "radius": [round(e[3], 1), round(e[4], 1)]} for e in eyes]
    return []


def find_glows(rgba, height, skip):
    """Bright, saturated blobs that are not eyes: crystals, lanterns, sparkles."""
    rgb = rgba[..., :3]
    s, v = _hsv(rgb)
    m = (v > 0.88) & (s > 0.42) & (rgba[..., 3] > 150)
    labels, n = ndimage.label(ndimage.binary_closing(m, iterations=1))
    out = []
    for i in range(1, n + 1):
        ys, xs = np.nonzero(labels == i)
        area = len(ys)
        if area < (height * 0.025) ** 2 or area > (height * 0.2) ** 2:
            continue
        cx, cy = float(xs.mean()), float(ys.mean())
        if any(math.hypot(cx - e["center"][0], cy - e["center"][1]) < max(e["radius"]) * 2 for e in skip):
            continue
        col = np.median(rgb[ys, xs], axis=0)
        out.append((area, {"center": [round(cx, 1), round(cy, 1)], "radius": round(math.sqrt(area / math.pi), 1),
                           "color": "#%02x%02x%02x" % tuple(int(c) for c in col)}))
    out.sort(key=lambda g: -g[0])
    return [g for _, g in out[:4]]


def propose(rgba, view="front", facing=None, trace_held=False):
    """A first rig from the silhouette of a chibi: big head (maybe a hat), small
    body, two feet. Look at the overlay and correct it."""
    h_img, w_img = rgba.shape[:2]
    mask = _main_body(rgba[..., 3] > 128)
    ys, xs = np.nonzero(mask)
    y0, y1 = int(ys.min()), int(ys.max())
    H = y1 - y0 + 1
    if H < 24:
        raise RigError(f"the figure is only {H} pixels tall: too small to rig")
    ext, left, right = _extent(mask)
    smooth = ndimage.uniform_filter1d(ext.astype(np.float32), max(3, H // 40))

    feet_top = int(y1 - 0.08 * H)
    fy, fx = np.nonzero(mask[feet_top:y1 + 1])
    cx = float(np.median(fx)) if len(fx) else float(xs.mean())
    anchor = [round(cx, 1), y1]

    core = _core(mask, H)
    core_ext, core_left, core_right = _extent(core)
    core_smooth = ndimage.uniform_filter1d(core_ext.astype(np.float32), max(3, H // 40))
    top = y0 + int(np.argmax(core_smooth[y0:y0 + int(0.6 * H)]))         # the widest row of the head
    face_box = _face(rgba, y0, y0 + 0.62 * H, H)
    if face_box and not 0.2 * H <= face_box[3] - y0 <= 0.62 * H:
        face_box = None
    skin_box = face_box
    for low, high in ((0.15, 0.55), (0.1, 0.6)):     # the upper half: lower down are hands and buckles
        eyes = find_eyes(rgba, y0 + low * H, y0 + high * H, H, face_box)
        if eyes:
            face_box = None                          # the eyes say better where the neck is
            break

    # the neck: under the eyes, or under the face, or where the head narrows
    if eyes:
        apart = abs(eyes[1]["center"][0] - eyes[0]["center"][0])
        guess = (eyes[0]["center"][1] + eyes[1]["center"][1]) / 2 + max(1.1 * apart, 0.16 * H)
        low, high = guess - 0.07 * H, guess + 0.07 * H
    elif face_box:
        guess = face_box[3] + 0.03 * H
        low, high = guess, guess                          # the chin is there, whatever the outline does
    else:
        narrow = np.nonzero(core_smooth[top:y0 + int(0.7 * H)] < 0.68 * core_smooth[top])[0]
        guess = top + narrow[0] + 0.03 * H if narrow.size else y0 + 0.56 * H
        low, high = guess - 0.03 * H, guess + 0.1 * H
    low, high = int(max(y0, low)), int(min(y0 + 0.7 * H, high))
    neck = int(guess)
    if high - low > 3:
        least = int(np.argmin(core_smooth[low:high]))
        if 0 < least < high - low - 1:                                   # a true waist, not a slope
            neck = low + least
    neck = min(max(neck, y0 + int(0.25 * H)), y0 + int(0.68 * H))

    # the hat brim: the widest row of the upper part, much wider than the face under it, then a sharp narrowing
    brim = y0 + int(np.argmax(smooth[y0:y0 + int(0.6 * H)]))
    hat_end = None
    for y in range(brim, y0 + int(0.72 * H)):
        if smooth[y] < 0.74 * smooth[brim]:
            hat_end = y
            break
    # a hat brim sits high and ends high; a wide row further down is a weapon or a cape. A big bare head
    # also narrows sharply, at the chin, but it is no wider at its widest than it is across the eyes; and a
    # blade beside the head sticks out on one side only, where a brim overhangs the face on both
    across = int((eyes[0]["center"][1] + eyes[1]["center"][1]) / 2) if eyes else neck - int(0.12 * H)
    spare = 0.05 * core_ext[across]
    if hat_end is not None and ((brim - y0) < 0.04 * H or brim > y0 + 0.46 * H or hat_end > y0 + 0.6 * H
                                or smooth[brim] < 1.15 * core_smooth[across]
                                or left[brim] > core_left[across] - spare
                                or right[brim] < core_right[across] + spare):
        hat_end = None

    rows = core_ext[neck:feet_top]
    half = float(np.median(rows[rows > 0])) / 2 if (rows > 0).any() else 0.3 * H

    def rect(x_a, y_a, x_b, y_b):
        return [[round(x_a, 1), round(y_a, 1)], [round(x_b, 1), round(y_a, 1)],
                [round(x_b, 1), round(y_b, 1)], [round(x_a, 1), round(y_b, 1)]]

    # a wide brim may hang lower at its sides than the face does
    parts = [{"name": "body", "role": "body", "pivot": [anchor[0], feet_top]}]
    head_top = hat_end if hat_end is not None else y0 - 2
    face = None
    if hat_end is not None and eyes:
        eye_top = min(e["center"][1] - e["radius"][1] for e in eyes) - 0.07 * H
        if eye_top < hat_end:
            face = (min(e["center"][0] - e["radius"][0] for e in eyes) - 0.07 * H,
                    max(e["center"][0] + e["radius"][0] for e in eyes) + 0.07 * H, eye_top)
            head_top = eye_top
    above = slice(int(min(hat_end or y0, neck - 1)), neck)
    filled = core_ext[above] > 0
    head_a = float(core_left[above][filled].min()) if filled.any() else cx - half
    head_b = float(core_right[above][filled].max()) if filled.any() else cx + half
    if face_box:                                         # hair sits on top; plates and capes sit beside
        fx0, fy0, fx1, fy1 = face_box
        crown = slice(y0, max(y0 + 1, int(fy0 + 0.25 * (fy1 - fy0))))
        top_filled = core_ext[crown] > 0
        reach_a, reach_b = fx0 - 0.2 * (fx1 - fx0), fx1 + 0.2 * (fx1 - fx0)
        if top_filled.any():
            reach_a = min(reach_a, float(core_left[crown][top_filled].min()))
            reach_b = max(reach_b, float(core_right[crown][top_filled].max()))
        head_a, head_b = max(head_a, reach_a), min(head_b, reach_b)
    if eyes:                                             # shoulder plates and hair may reach far out
        middle = (eyes[0]["center"][0] + eyes[1]["center"][0]) / 2
        spread = max(3.0 * apart, 0.22 * H)
        head_a, head_b = max(head_a, middle - spread), min(head_b, middle + spread)
    parts.append({"name": "head", "role": "head", "pivot": [anchor[0], neck],
                  "polygon": rect(head_a - 2, head_top, head_b + 2, neck)})
    if hat_end is not None:
        band = mask[y0:hat_end]
        hx = np.nonzero(band)[1]
        a, b = float(hx.min()) - 2, float(hx.max()) + 2
        shape = rect(a, y0 - 2, b, hat_end)
        if face:                                     # leave the face out of the hat
            fa, fb, top = face
            shape = [[round(v, 1) for v in q] for q in
                     ([a, y0 - 2], [b, y0 - 2], [b, hat_end], [fb, hat_end], [fb, top], [fa, top], [fa, hat_end], [a, hat_end])]
        parts.append({"name": "hat", "role": "hat", "pivot": [anchor[0], min(hat_end - 0.06 * H, head_top)],
                      "polygon": shape})
    arm_bottom = neck + 0.62 * (feet_top - neck)
    inner = 0.55 * half
    for side, sign in (("left", -1), ("right", 1)):
        outer = cx + sign * (half + 0.25 * H)
        parts.append({"name": f"arm_{side}", "role": "arm", "side": side,
                      "pivot": [round(cx + sign * inner, 1), round(neck + 0.05 * H, 1)],
                      "polygon": [[round(cx + sign * inner, 1), round(neck + 0.02 * H, 1)],
                                  [round(outer, 1), round(neck + 0.02 * H, 1)],
                                  [round(outer, 1), round(arm_bottom, 1)],
                                  [round(cx + sign * inner * 1.2, 1), round(arm_bottom, 1)]]})
    traced = held.held_arms(rgba, mask, H, neck, eyes, skin_box) if trace_held else {}
    for side, (pivot, polygon) in traced.items():
        arm = next(p for p in parts if p["name"] == f"arm_{side}")    # arm and what it holds, as one piece
        arm.update(pivot=pivot, polygon=polygon, cut=True, holds=True)
    if len(traced) == 1:        # the other box was never tried on the paint and may drag some along: still
        next(p for p in parts if p["role"] == "arm" and not p.get("holds"))["swing"] = 0
    foot_rows = mask[feet_top:y1 + 1]
    fxs = np.nonzero(foot_rows)[1]
    if len(fxs):
        lo, hi = float(fxs.min()), float(fxs.max())
        for side, a, b in (("left", lo - 2, cx), ("right", cx, hi + 2)):
            if b - a > 2:
                parts.append({"name": f"foot_{side}", "role": "foot", "side": side,
                              "pivot": [round((a + b) / 2, 1), feet_top],
                              "polygon": rect(a, feet_top + 0.01 * H, b, y1 + 3)})
    glows = find_glows(rgba, H, eyes)
    if not facing:
        facing = {"front": "camera", "back": "away"}.get(view, "right")
    return validate({"version": 1, "size": [w_img, h_img], "view": view, "facing": facing,
                     "anchor": anchor, "height": H, "parts": parts, "eyes": eyes, "glows": glows,
                     "sparkles": "auto"})


# ------------------------------------------------------------------ looking

COLOURS = [(230, 60, 60), (40, 130, 230), (30, 170, 90), (230, 150, 30), (150, 80, 220), (0, 170, 170),
           (220, 70, 160), (120, 130, 30), (90, 90, 90)]


def overlay(rgba, rig, path=None, min_side=1200, crop=None, grid=True):
    """The picture with its parts, pivots, eyes, glows, effects and anchor drawn on it,
    over a grid numbered in picture pixels. crop=(x0, y0, x1, y1) zooms in."""
    h, w = rgba.shape[:2]
    x0, y0, x1, y1 = crop if crop else (0, 0, w, h)
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(w, int(x1)), min(h, int(y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        raise RigError("crop is x0, y0, x1, y1 inside the picture")
    k = max(1.0, min_side / max(x1 - x0, y1 - y0))
    base = Image.new("RGBA", (x1 - x0, y1 - y0), (222, 226, 232, 255))
    base.alpha_composite(Image.fromarray(rgba[y0:y1, x0:x1], "RGBA"))
    base = base.resize((int((x1 - x0) * k), int((y1 - y0) * k)), Image.LANCZOS if k < 3 else Image.BICUBIC)

    def at(x, y):
        return ((x - x0) * k, (y - y0) * k)

    # the washes of the parts go on the picture first, each blended: drawn on the layer of the lines, a fill
    # would replace what is under it, and the parts are traced by reading the grid inside them
    for i, p in enumerate(rig["parts"]):
        if p.get("polygon"):
            wash = Image.new("RGBA", base.size, (0, 0, 0, 0))
            points, tint = [at(x, y) for x, y in p["polygon"]], COLOURS[i % len(COLOURS)] + (30,)
            ImageDraw.Draw(wash).polygon(points, fill=tint)
            base.alpha_composite(wash)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    numbers = []
    if grid:
        step = next(s for s in (5, 10, 20, 25, 50, 100, 200, 500) if s * k >= 55)
        dark, light = (0, 0, 0, 34), (255, 255, 255, 50)   # each line is a pair: seen on dark paint and on light
        for x in range(x0 + -x0 % step, x1 + 1, step):    # from the first line inside: no half numbers
            u, bottom = at(x, y1)
            d.line([(u, 0), (u, bottom)], fill=dark)
            d.line([(u + 1, 0), (u + 1, bottom)], fill=light)
            numbers.append(((u + 2, 2), str(x)))
        for y in range(y0 + -y0 % step, y1 + 1, step):
            right, v = at(x1, y)
            d.line([(0, v), (right, v)], fill=dark)
            d.line([(0, v + 1), (right, v + 1)], fill=light)
            numbers.append(((2, max(v + 2, 14)), str(y)))  # the top one goes under the row of x numbers

    for i, p in enumerate(rig["parts"]):
        col = COLOURS[i % len(COLOURS)]
        if p.get("polygon"):
            pts = [at(x, y) for x, y in p["polygon"]]
            d.polygon(pts, outline=col + (255,))
            d.text((pts[0][0] + 3, pts[0][1] + 3), p["name"], fill=col + (255,))
        px, py = at(*p["pivot"])
        d.ellipse((px - 5, py - 5, px + 5, py + 5), fill=col + (255,), outline=(255, 255, 255, 255))
    for e in rig["eyes"]:
        (x, y), (rx, ry) = e["center"], e["radius"]
        d.ellipse((*at(x - rx, y - ry), *at(x + rx, y + ry)), outline=(0, 255, 255, 255), width=2)
    for g in rig["glows"]:
        (x, y), r = g["center"], g["radius"]
        d.ellipse((*at(x - r, y - r), *at(x + r, y + r)), outline=(255, 0, 255, 255), width=2)
    for f in rig.get("fx", []):
        pts = [at(x, y) for x, y in f["polygon"]]
        d.line(pts + [pts[0]], fill=(255, 120, 0, 255), width=2)
        d.text((pts[0][0] + 3, pts[0][1] - 12), f.get("kind", "flame"), fill=(255, 100, 0, 255))
    ax, ay = at(*rig["anchor"])
    d.line((ax - 14, ay, ax + 14, ay), fill=(0, 0, 0, 255), width=3)
    d.line((ax, ay - 14, ax, ay + 4), fill=(0, 0, 0, 255), width=3)
    for where, text in numbers:                           # last and haloed: read over any paint
        _, _, right, bottom = d.textbbox(where, text, stroke_width=2)
        if right <= base.width and bottom <= base.height:    # a number cut by the edge would read wrong
            d.text(where, text, fill=(0, 0, 0, 255), stroke_width=2, stroke_fill=(255, 255, 255, 220))
    base.alpha_composite(layer)
    if path:
        base.convert("RGB").save(path)
    return base
