"""A walkable 2.5D side-view scene made of paintings, as one self-contained web page.

A scene.json beside the paintings says which layers lie behind and in front (each with
its parallax depth), where the ground is, who the player and the residents are, what the
places along the way are called, and what flies about:

    chibi.py scene init    <folder>                 a starter scene.json, every field explained
    chibi.py scene preview <scene.json> [--at x]    a still picture of the view, the player walked to x
    chibi.py scene build   <scene.json> [-o dir]    the playable page: dir/index.html

Everything goes into the page as data URIs, so it opens from a file and asks nothing of
a server. Nothing is repainted: layers are embedded losslessly, characters are moved
with Puppet from their still paintings (at rest they are the painting, scaled to the size
they stand in the scene), and living regions are loops made by `living` out of the
layer's own paint.
"""

import base64
import html
import io
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import living, matte, rig as rigs
from .files import load_picture, load_rig, rig_path_for
from .puppet import Puppet

PAGE = Path(__file__).resolve().parent.parent / "scene"        # page.html and runtime.js
VIEW = (1080, 540)
ATLAS = 4096                                                    # no sheet bigger than this: phones

SCENE_KEYS = ("title", "view", "width", "ground", "walk", "layers", "player", "residents", "areas",
              "flyer", "particles", "text", "sprite_scale")
LAYER_KEYS = ("image", "depth", "x", "y", "front", "living", "drift", "drift_seconds")
PLAYER_KEYS = ("name", "picture", "rig", "x", "height", "speed", "ground", "shadow")
RESIDENT_KEYS = ("name", "picture", "rig", "x", "height", "ground", "lines", "shadow")
AREA_KEYS = ("x", "name", "note")
FLYER_KEYS = ("image", "x", "y", "spots", "messages", "width", "respawn")
PARTICLE_KEYS = ("style", "count", "color", "depth")
SHADOWS = ("auto", "painted", "soft", "none")
TEXT = {"hint": "Tap the planks or hold an arrow to walk", "look": "Drag the sky to look around",
        "center": "Center view", "catch": "Catch the flying postcard!",
        "release": "Hold an arrow to walk, let go to stop", "seen": "Last seen near {name}.",
        "reach": "It is close: tap it, or press the button.",
        "stroll": "Stroll to {name}",
        "chat": "Chat", "hello": "Say hello", "grab": "Catch it", "caught": "A postcard for you!",
        "thanks": "Thank you!"}


# ------------------------------------------------------------------ the scene file

def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _keys(value, keys, where):
    if not isinstance(value, dict):
        raise ValueError(f"{where} is an object {{...}}, not {value!r}")
    unknown = [k for k in value if k not in keys and not k.startswith("_")]
    if unknown:
        raise ValueError(f'{where}: unknown key "{unknown[0]}"; the keys are {", ".join(keys)}')


def _num(obj, key, where, default=None, low=None, high=None):
    value = obj.get(key, default)
    if not _number(value) or (low is not None and value < low) or (high is not None and value > high):
        span = "" if low is None else f" from {low:g}" + ("" if high is None else f" to {high:g}")
        raise ValueError(f'{where}: "{key}" is a number{span}, not {value!r}')
    return float(value)


def _list(obj, key, where):
    value = obj.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f'{where}: "{key}" is a list [...]')
    return value


class _Files:
    """Pictures named by the scene, relative to its folder; the missing ones are reported together."""

    def __init__(self, folder):
        self.folder, self.missing = Path(folder), []

    def __call__(self, obj, key, where):
        name = obj.get(key)
        if not isinstance(name, str) or not name:
            raise ValueError(f'{where}: needs "{key}": a file name beside the scene')
        path = self.folder / name
        if not path.exists():
            self.missing.append(f"{where}: {path}")
        return path


def _character_spec(obj, keys, where, files, height, x=None):
    _keys(obj, keys, where)
    spec = {"picture": files(obj, "picture", where),
            "rig": files(obj, "rig", where) if obj.get("rig") else None,
            "height": _num(obj, "height", where, height, 16, 4000), "name": str(obj.get("name") or where),
            "x": _num(obj, "x", where, x), "ground": obj.get("ground"),
            "shadow": obj.get("shadow", "auto")}
    if spec["ground"] is not None:
        spec["ground"] = _num(obj, "ground", where, None)
    if spec["shadow"] not in SHADOWS:
        raise ValueError(f'{where}: "shadow" is one of {", ".join(SHADOWS)}')
    return spec


def _living_entry(entry, where, files):
    """A layer's "living": a spec file, a spec written out, or {"spec": either, "seconds", "fps"}."""
    if entry is None:
        return None
    seconds, fps = 4.0, 12
    if isinstance(entry, dict) and "spec" in entry:
        _keys(entry, ("spec", "seconds", "fps"), f"{where} living")
        seconds = _num(entry, "seconds", f"{where} living", 4.0, 0.5, 60)
        fps = int(_num(entry, "fps", f"{where} living", 12, 1, 30))
        entry = entry["spec"]
    if isinstance(entry, str):
        return {"spec": files({"living": entry}, "living", where), "seconds": seconds, "fps": fps}
    if isinstance(entry, dict) and "regions" in entry:
        return {"spec": entry, "seconds": seconds, "fps": fps}
    raise ValueError(f'{where}: "living" is a spec file, or {{"size": [...], "regions": [...]}}')


def validate(data, folder="."):
    """Fill defaults, check names and numbers. Returns a new dict with full paths."""
    _keys(data, SCENE_KEYS, "the scene")
    view = data.get("view", list(VIEW))
    if not (isinstance(view, list) and len(view) == 2 and all(_number(v) and v >= 64 for v in view)):
        raise ValueError('"view" is [width, height] in pixels, for example [1080, 540]')
    vw, vh = int(view[0]), int(view[1])
    files = _Files(folder)
    title = str(data.get("title") or "A little walk")

    layers = []
    for i, item in enumerate(_list(data, "layers", "the scene")):
        where = f"layer {i + 1}"
        _keys(item, LAYER_KEYS, where)
        depth = _num(item, "depth", where, 1.0, 0.0, 3.0)
        layers.append({"path": files(item, "image", where), "depth": depth, "x": _num(item, "x", where, 0),
                       "y": _num(item, "y", where, 0), "front": bool(item.get("front", depth > 1)),
                       "drift": _num(item, "drift", where, 0, 0, 2000),
                       "drift_seconds": _num(item, "drift_seconds", where, 80, 2, 3600),
                       "living": _living_entry(item.get("living"), where, files)})
    if not layers:
        raise ValueError('the scene needs "layers": [{"image": "sky.png", "depth": 0.1}, ...]')

    if "player" not in data:
        raise ValueError('the scene needs "player": {"picture": "player.png", "height": 140}')
    player = _character_spec(data["player"], PLAYER_KEYS, "player", files, round(vh * 0.27), x=vw * 0.4)
    player["speed"] = _num(data["player"], "speed", "player", player["height"] * 1.5, 1, 5000)
    residents = []
    for i, item in enumerate(_list(data, "residents", "the scene")):
        where = f"resident {i + 1}"
        if isinstance(item, dict) and "x" not in item:
            raise ValueError(f'{where}: needs "x", where it stands')
        spec = _character_spec(item, RESIDENT_KEYS, where, files, round(player["height"] * 0.85))
        lines = item.get("lines", ["..."])
        if not (isinstance(lines, list) and lines and all(isinstance(t, str) for t in lines)):
            raise ValueError(f'{where}: "lines" is a list of sentences')
        spec.update(lines=lines, name=str(item.get("name") or f"Friend {i + 1}"))
        residents.append(spec)

    text = data.get("text", {})
    _keys(text, tuple(TEXT), "text")
    text = {**TEXT, **{k: str(v) for k, v in text.items()}}

    flyer = None
    if data.get("flyer"):
        item = data["flyer"]
        _keys(item, FLYER_KEYS, "flyer")
        spots = item.get("spots") or [[item.get("x", vw), item.get("y", vh * 0.42)]]
        if not all(isinstance(p, list) and len(p) == 2 and all(map(_number, p)) for p in spots):
            raise ValueError('flyer: "spots" is [[x, y], ...], the places it flies around')
        flyer = {"path": files(item, "image", "flyer"), "spots": [[float(x), float(y)] for x, y in spots],
                 "width": _num(item, "width", "flyer", 0, 0, 2000),
                 "respawn": _num(item, "respawn", "flyer", 12, 1, 3600),
                 "messages": [str(t) for t in _list(item, "messages", "flyer")] or [text["caught"]]}

    particles = []
    for i, item in enumerate(_list(data, "particles", "the scene")):
        where = f"particles {i + 1}"
        _keys(item, PARTICLE_KEYS, where)
        if item.get("style") not in living.STYLES:
            raise ValueError(f'{where}: "style" is one of {", ".join(living.STYLES)}')
        colour = item.get("color")
        if colour is not None and not (isinstance(colour, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", colour)):
            raise ValueError(f'{where}: "color" is "#rrggbb"')
        particles.append({"style": item["style"], "count": int(_num(item, "count", where, 16, 0, 300)),
                          "color": colour, "depth": _num(item, "depth", where, 1.15, 0.0, 3.0)})

    if files.missing:
        raise FileNotFoundError("these files are missing (paint them, or fix their names in the scene):\n  "
                                + "\n  ".join(files.missing))
    sizes = [(_size(layer["path"]), layer) for layer in layers]
    flat = [size[0] for size, layer in sizes if layer["depth"] == 1.0]
    width = _num(data, "width", "the scene", max(flat or [vw]), 64, 100000)
    ground = _num(data, "ground", "the scene", round(vh * 440 / 540), 0, vh)
    margin = min(60.0, width / 10)
    walk = data.get("walk", [margin, width - margin])
    if not (isinstance(walk, list) and len(walk) == 2 and all(map(_number, walk)) and
            0 <= walk[0] < walk[1] <= width):
        raise ValueError(f'"walk" is [from, to] in world pixels, inside 0 and {width:g}')
    walk = [float(walk[0]), float(walk[1])]
    for who in [player] + residents:
        who["ground"] = ground if who["ground"] is None else who["ground"]
    player["x"] = min(max(player["x"], walk[0]), walk[1])

    areas = []
    for i, item in enumerate(_list(data, "areas", "the scene")):
        _keys(item, AREA_KEYS, f"area {i + 1}")
        areas.append({"x": _num(item, "x", f"area {i + 1}", 0), "name": str(item.get("name") or title),
                      "note": str(item.get("note", ""))})
    areas.sort(key=lambda a: a["x"])
    return {"title": title, "view": [vw, vh], "world": width, "ground": ground, "walk": walk, "layers": layers,
            "player": player, "residents": residents, "areas": areas or [{"x": 0.0, "name": title, "note": ""}],
            "flyer": flyer, "particles": particles, "text": text,
            "sprite_scale": _num(data, "sprite_scale", "the scene", 2.0, 0.5, 4.0)}


def scene_file(path):
    """A scene.json, or the folder that holds one."""
    path = Path(path)
    return path / "scene.json" if path.is_dir() else path


def load(path):
    """Read a scene file (JSON, // comments allowed) and validate it."""
    path = scene_file(path)
    if not path.is_file():
        raise FileNotFoundError(f"no scene at {path}: make one with `chibi.py scene init {path.parent}`")
    try:
        data = living.read_json(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON (line {error.lineno}: {error.msg})") from None
    return validate(data, path.parent)


# ------------------------------------------------------------------ pictures

def _size(path):
    try:
        with Image.open(path) as image:
            return image.size
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read {path} as a picture: {error}") from None


def _profile(path):
    """The picture's colour profile, so that the browser shows its colours as it shows the painting."""
    if Path(path).is_dir():
        path = Path(path) / "figure.png"
    with Image.open(path) as image:
        return image.info.get("icc_profile")


def _rgba(path):
    try:
        with Image.open(path) as image:
            return np.array(image.convert("RGBA"))
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read {path} as a picture: {error}") from None


def data_uri(rgba, profile=None):
    """Lossless WebP as a data URI: the very same pixels, much smaller than PNG."""
    opaque = bool((rgba[..., 3] == 255).all())
    image = Image.fromarray(rgba[..., :3] if opaque else rgba)
    out = io.BytesIO()
    extra = {"icc_profile": profile} if profile else {}
    image.save(out, "WEBP", lossless=True, exact=True, quality=80, method=4, **extra)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def pack(frames, limit=ATLAS):
    """Equal-sized frames on grids no larger than limit x limit, each different frame once.

    Returns (atlases, columns, frames per atlas, sequence): frame i of the loop is
    number sequence[i] on the grids, read left to right, top to bottom.
    """
    unique, seen, sequence = [], {}, []
    for frame in frames:
        key = frame.tobytes()
        if key not in seen:
            seen[key] = len(unique)
            unique.append(frame)
        sequence.append(seen[key])
    h, w = unique[0].shape[:2]
    columns = max(1, min(len(unique), limit // w, int(math.ceil(math.sqrt(len(unique) * h / w)))))
    per = columns * max(1, limit // h)
    atlases = []
    for start in range(0, len(unique), per):
        group = unique[start:start + per]
        sheet = np.zeros((int(math.ceil(len(group) / columns)) * h, columns * w, 4), np.uint8)
        for i, frame in enumerate(group):
            row, column = divmod(i, columns)
            sheet[row * h:(row + 1) * h, column * w:(column + 1) * w] = frame
        atlases.append(sheet)
    return atlases, columns, per, sequence


# ------------------------------------------------------------------ characters

def scale_rig(rig, size):
    """The rig of the same picture resized to size (width, height)."""
    sx, sy = size[0] / rig["size"][0], size[1] / rig["size"][1]

    def point(q):
        return [q[0] * sx, q[1] * sy]
    out = dict(rig, size=[size[0], size[1]], anchor=point(rig["anchor"]), height=rig["height"] * sy)
    out["parts"] = [{**p, "pivot": point(p["pivot"]),
                     **({"polygon": [point(q) for q in p["polygon"]]} if p.get("polygon") else {})}
                    for p in rig["parts"]]
    out["eyes"] = [{**e, "center": point(e["center"]), "radius": [e["radius"][0] * sx, e["radius"][1] * sy]}
                   for e in rig["eyes"]]
    out["glows"] = [{**g, "center": point(g["center"]), "radius": g["radius"] * sx} for g in rig["glows"]]
    out["fx"] = [{**f, "polygon": [point(q) for q in f["polygon"]]} for f in rig["fx"]]
    if isinstance(rig.get("sparkles"), list):
        out["sparkles"] = [[x * sx, y * sy, r * sx] for x, y, r in rig["sparkles"]]
    return out


def _painting(spec, height, sharpest, log=print):
    """A character's cutout and rig, scaled so that the figure is `height` pixels tall (never enlarged
    beyond the painting when sharpest). Returns (figure, shadow or None, rig)."""
    path = spec["picture"]
    picture = load_picture(path)
    if picture["report"].get("warning"):
        log(f"warning: {path.name}: {picture['report']['warning']}")
    figure, shadow = picture["figure"], picture["shadow"]
    if rig_path_for(path, spec["rig"]) is None:
        log(f"note: {path.name} has no rig, so one is guessed. Run `rig` and `overlay` to correct it.")
    rig, _ = load_rig(path, figure, spec["rig"])
    rig = rigs.validate(rig)
    k = height / rig["height"]
    if sharpest:
        k = min(1.0, k)
    size = (max(1, round(figure.shape[1] * k)), max(1, round(figure.shape[0] * k)))
    has_shadow = spec["shadow"] in ("auto", "painted") and bool(shadow[..., 3].any())
    if size != (figure.shape[1], figure.shape[0]):
        figure = matte.resize(figure, size)
        shadow = matte.resize(shadow, size) if has_shadow else shadow
        rig = scale_rig(rig, size)
    return figure, shadow if has_shadow else None, rig


def _portrait(rig, frame, origin):
    """A square around the head, in the pixels of the first idle frame."""
    heads = [p for p in rig["parts"] if p["role"] in ("head", "hat") and p.get("polygon")]
    ys, xs = np.nonzero(frame[..., 3] > 64)
    if heads:
        points = np.array([q for p in heads for q in p["polygon"]], float) - origin
        x0, y0 = points.min(0)
        x1, y1 = points.max(0)
    else:
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.min() + 0.55 * (ys.max() - ys.min())
    side = min(1.1 * max(x1 - x0, y1 - y0), max(frame.shape[:2]))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    left = min(max(cx - side / 2, 0), max(0, frame.shape[1] - side))
    top = min(max(cy - side / 2, 0), max(0, frame.shape[0] - side))
    return [round(float(v), 1) for v in (left, top, side, side)]


def character(spec, sheet_scale=2.0, player=False, log=print):
    """Render one character's clips from its still painting.

    Returns what the page needs: sprite grids per clip, "draw" (scene pixels per sheet
    pixel), which way the painting faces and the ground shadow to draw (0: the painting's
    own shadow is in the frames, or none is wanted).
    """
    figure, shadow, rig = _painting(spec, spec["height"] * sheet_scale, True, log)
    puppet = Puppet(figure, rig, shadow)
    arms = any(p["role"] == "arm" for p in puppet.rig["parts"])
    clips = ["idle", "walk", "cheer" if arms else "hop"] if player else ["idle", "wave" if arms else "hop"]
    draw = spec["height"] / rig["height"]
    profile = _profile(spec["picture"])
    xs = np.nonzero((figure[..., 3] > 128).any(axis=0))[0]
    soft = shadow is None and spec["shadow"] != "none" and xs.size
    out = {"draw": round(draw, 6), "facing": {"right": 1, "left": -1}.get(rig["facing"], 0),
           "shadow": round(float(np.ptp(xs) + 1) * draw * 0.38, 1) if soft else 0,
           "height": spec["height"], "clips": {}}
    for clip in clips:
        animation = puppet.animate(clip)
        atlases, columns, per, sequence = pack(animation.frames)
        w, h = animation.size
        out["clips"][clip] = {"w": w, "h": h, "cols": columns, "per": per, "seq": sequence,
                              "fps": animation.fps, "loop": animation.loop,
                              "anchor": [float(v) for v in animation.anchor],
                              "atlases": [data_uri(a, profile) for a in atlases]}
        if clip == "idle":
            out["portrait"] = _portrait(rig, animation.frames[0], np.array(animation.origin))
    return out


# ------------------------------------------------------------------ layers

def living_patches(rgba, entry, profile=None):
    """The moving parts of a layer as grids of frames; a region that never changes is left out."""
    spec = entry["spec"]
    spec = living.load(spec) if isinstance(spec, Path) else living.validate(spec)
    out = []
    for patch in living.patches(rgba, spec, entry["seconds"], entry["fps"]):
        x, y, w, h = patch["box"]
        atlases, columns, per, sequence = pack(patch["frames"])
        if max(sequence) == 0 and np.array_equal(patch["frames"][0], rgba[y:y + h, x:x + w]):
            continue
        out.append({"box": [x, y, w, h], "fps": patch["fps"], "cols": columns, "per": per, "seq": sequence,
                    "atlases": [data_uri(a, profile) for a in atlases]})
    return out


def _needed(scene, depth):
    """How wide a layer must be to cover the view from one end of the walk to the other."""
    vw = scene["view"][0]
    return vw + max(0.0, scene["world"] - vw) * depth


def _piece(rgba, view):
    """A cut piece on a clear layer of its own (sails, a sign, an islet): smaller than the view and not painted
    out to its sides, so it was never meant to cover the view from one end of the walk to the other."""
    h, w = rgba.shape[:2]
    sides = max((rgba[:, edge, 3] > 16).mean() for edge in (0, -1))
    return w < view[0] and h < view[1] and sides <= 0.25


def _layer(scene, layer, log):
    rgba = _rgba(layer["path"])
    h, w = rgba.shape[:2]
    profile = _profile(layer["path"])
    out = {"src": data_uri(rgba, profile), "w": w, "h": h, "depth": layer["depth"], "x": layer["x"],
           "y": layer["y"], "front": layer["front"], "drift": [layer["drift"], layer["drift_seconds"]]}
    if layer["living"]:
        out["patches"] = living_patches(rgba, layer["living"], profile)
    need = _needed(scene, layer["depth"]) + 2 * (layer["drift"] + abs(layer["x"]))
    if not layer["front"] and w + 0.5 < need and not _piece(rgba, scene["view"]):
        log(f"warning: {layer['path'].name} is {w} px wide; at depth {layer['depth']:g} it needs "
            f"{need:.0f} to cover the view at both ends")
    moving = sum(len(a) for p in out.get("patches", []) for a in p["atlases"])
    log(f"layer {layer['path'].name}: {w}x{h}, depth {layer['depth']:g}, {len(out['src']) / 1e6:.2f} MB" +
        (f", living {len(out['patches'])} regions {moving / 1e6:.2f} MB" if layer["living"] else ""))
    if moving > 4e6:
        log(f"warning: the living loops of {layer['path'].name} are large; give it smaller regions, "
            f'or {{"spec": ..., "seconds": 3, "fps": 8}}')
    return out


def _flyer(flyer):
    rgba = _rgba(flyer["path"])
    h, w = rgba.shape[:2]
    width = flyer["width"] or (w if w <= 200 else 96)
    if w > 3 * width:                               # a big painting: scale it well here, once
        rgba = matte.resize(rgba, (int(2 * width), max(1, round(2 * width * h / w))))
        h, w = rgba.shape[:2]
    return {"src": data_uri(rgba, _profile(flyer["path"])), "w": w, "h": h, "draw": round(width / w, 6),
            "spots": flyer["spots"], "messages": flyer["messages"], "respawn": flyer["respawn"]}


# ------------------------------------------------------------------ build

def page(data):
    """The page with the runtime and every picture inside it."""
    parts = {"TITLE": html.escape(data["title"]),
             "RUNTIME": (PAGE / "runtime.js").read_text(encoding="utf-8"),
             "DATA": json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")}
    text = (PAGE / "page.html").read_text(encoding="utf-8")
    return re.sub(r"__(TITLE|RUNTIME|DATA)__", lambda m: parts[m.group(1)], text)


def build(scene, out, log=print):
    """Write out/index.html for a validated scene (from `load`). Returns its path."""
    keys = ("title", "view", "world", "ground", "walk", "areas", "particles", "text")
    data = {key: scene[key] for key in keys}
    data["layers"] = [_layer(scene, layer, log) for layer in scene["layers"]]
    who = [scene["player"]] + scene["residents"]
    made = []
    for i, spec in enumerate(who):
        sprite = character(spec, scene["sprite_scale"], player=i == 0, log=log)
        sprite.update(name=spec["name"], x=spec["x"], ground=spec["ground"])
        size = sum(len(a) for clip in sprite["clips"].values() for a in clip["atlases"])
        log(f"{'player' if i == 0 else 'resident'} {spec['picture'].name}: "
            f"{', '.join(sprite['clips'])} from the painting, {size / 1e6:.2f} MB")
        made.append(sprite)
    data["player"] = {**made[0], "speed": scene["player"]["speed"]}
    data["residents"] = [{**s, "lines": spec["lines"]} for s, spec in zip(made[1:], scene["residents"])]
    data["flyer"] = _flyer(scene["flyer"]) if scene["flyer"] else None
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    target = out / "index.html"
    target.write_text(page(data), encoding="utf-8")
    log(f"wrote {target} ({target.stat().st_size / 1e6:.1f} MB). Open it in a browser: it works from the file.")
    return target


# ------------------------------------------------------------------ a still

def _paste(frame, image, x, y):
    """alpha_composite that lets the picture hang over any edge of the frame."""
    x, y = int(round(x)), int(round(y))
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(image.width, frame.width - x), min(image.height, frame.height - y)
    if right > left and bottom > top:
        frame.alpha_composite(image.crop((left, top, right, bottom)), (x + left, y + top))


def preview(scene, at=None, guides=False, log=print):
    """A still of the view with `at` in the middle, the player standing there as if they had walked to it.

    Without `at` the player stands where the game starts them.
    """
    vw, vh = scene["view"]
    world = scene["world"]
    player = scene["player"]
    if at is not None:
        player = {**player, "x": min(max(at, scene["walk"][0]), scene["walk"][1])}
    at = player["x"] if at is None else at
    centre = min(max(at, vw / 2), world - vw / 2) if world > vw else world / 2
    frame = Image.new("RGBA", (vw, vh), (43, 35, 50, 255))

    def layers(front):
        for layer in scene["layers"]:
            if layer["front"] == front:
                image = Image.fromarray(_rgba(layer["path"]))
                x = vw / 2 - image.width / 2 - (centre - world / 2) * layer["depth"] + layer["x"]
                _paste(frame, image, x, layer["y"])

    layers(False)
    for spec in scene["residents"] + [player]:
        figure, shadow, rig = _painting(spec, spec["height"], False, log)
        x = spec["x"] - centre + vw / 2 - rig["anchor"][0]
        y = spec["ground"] - rig["anchor"][1]
        for picture in (shadow, figure):
            if picture is not None:
                _paste(frame, Image.fromarray(picture), x, y)
    flyer = scene["flyer"]
    if flyer:
        image = Image.fromarray(_rgba(flyer["path"]))
        width = flyer["width"] or (image.width if image.width <= 200 else 96)
        size = (int(width), round(image.height * width / image.width))
        image = Image.fromarray(matte.resize(np.array(image), size))
        for fx, fy in flyer["spots"] if guides else flyer["spots"][:1]:     # the game shows one
            _paste(frame, image, fx - centre + vw / 2 - image.width / 2, fy - image.height / 2)
    layers(True)
    if guides:
        d = ImageDraw.Draw(frame, "RGBA")
        left = centre - vw / 2
        d.line([(0, scene["ground"]), (vw, scene["ground"])], fill=(255, 0, 180, 200))
        d.text((4, scene["ground"] + 3), f"ground y={scene['ground']:g}   view x {left:.0f}..{left + vw:.0f}",
               fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
        marks = [(a["x"], a["name"], 6) for a in scene["areas"]] + [(x, "walk limit", 22) for x in scene["walk"]]
        for x, label, row in marks:                  # two rows, so that close labels stay readable
            d.line([(x - left, 0), (x - left, vh)], fill=(0, 200, 255, 170))
            d.text((x - left + 4, row), f"{label} x={x:g}", fill=(255, 255, 255, 255), stroke_width=2,
                   stroke_fill=(0, 0, 0, 255))
    return frame.convert("RGB")


# ------------------------------------------------------------------ a starter

STARTER = """\
// A walkable side-view scene. Paint the pictures, then:
//   chibi.py scene preview scene.json --guides      look at one view (--at x for another place)
//   chibi.py scene build scene.json -o game         write game/index.html, open it in a browser
// Coordinates are pixels of the view (1080x540) and of the world, which is as wide as the
// depth-1 layers. Paths are relative to this file. Lines that start with // are ignored.
{
 "title": "My little town",
 "view": [1080, 540],
 "ground": 440,                       // the line the characters' feet walk on
 "walk": [60, 2940],                  // how far left and right the player may go
 // Back to front. "depth": 0.1 barely moves (sky), 1 moves with the ground, over 1 is in front.
 // Behind the player a layer must be at least 1080 + (3000 - 1080) * depth wide, or a gap shows.
 "layers": [
  {"image": "sky.png", "depth": 0.1, "drift": 30},                  // 1600x540, opaque
  {"image": "far.png", "depth": 0.35},                              // 2000x540, transparent
  {"image": "town.png", "depth": 1.0},                              // 3000x540, standing on y=400
  {"image": "walkway.png", "depth": 1.0, "y": 400},                 // 3000x140, the planks
  {"image": "front.png", "depth": 1.3, "front": true}               // 3400x540, leaves at the bottom only
  // To make a layer move, give it a living spec (see `chibi.py living init town.png`):
  //   {"image": "town.png", "depth": 1.0, "living": "town.living.json"}
  // Paint spinning sails or wheels on a clear layer of their own: whatever lies under a lifted
  // object has to be guessed, and under them there is then nothing to guess.
 ],
 // Characters are still paintings on plain white (or a cutout folder), with their rig beside them
 // (player.rig.json). "height" is how tall they stand, in view pixels.
 "player": {"picture": "player.png", "height": 140, "x": 420},
 "residents": [
  {"name": "Pip", "picture": "npc.png", "x": 860, "height": 118,
   "lines": ["Oh, hello! Lovely morning for a walk.", "Did you see that letter fly past?"]}
 ],
 "areas": [
  {"x": 0, "name": "Lantern Square", "note": "Where the walk begins"},
  {"x": 1100, "name": "Honeycomb Row", "note": "Market day"},
  {"x": 2100, "name": "Kite Hill", "note": "The windy end"}
 ],
 "flyer": {"image": "postcard.png", "spots": [[1300, 230], [2500, 200], [500, 220]],
           "messages": ["The kites are back! Come and see.", "Tea at four. Bring nothing but yourself."]},
 "particles": [{"style": "petals", "count": 18}]
}
"""


def init(folder, force=False, log=print):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "scene.json"
    if target.exists() and not force:
        raise ValueError(f"{target} exists already; add --force to replace it")
    target.write_text(STARTER, encoding="utf-8")
    log(f"wrote {target}. Paint sky.png, far.png, town.png, walkway.png, front.png, player.png, npc.png and "
        f"postcard.png beside it, then `chibi.py scene preview {target} --guides`.")
    return target


# ------------------------------------------------------------------ commands

def run_init(args):
    init(args.folder, args.force)
    return 0


def run_build(args):
    scene = load(args.scene)
    build(scene, args.out)
    catch = ", catch the postcard" if scene["flyer"] else ""
    print(f"Play it and look: walk to both ends, drag the sky{catch}.")
    return 0


def run_preview(args):
    image = preview(load(args.scene), args.at, args.guides)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    print(f"wrote {out}")
    return 0


def add_cli(subparsers):
    parser = subparsers.add_parser("scene", help="a walkable 2.5D side-view page from layer paintings")
    actions = parser.add_subparsers(dest="action", metavar="action")
    parser.set_defaults(run=lambda args: parser.print_help() or 0)
    p = actions.add_parser("init", help="write a starter scene.json with every field explained")
    p.add_argument("folder")
    p.add_argument("--force", action="store_true", help="replace an existing scene.json")
    p.set_defaults(run=run_init)
    p = actions.add_parser("build", help="write one self-contained index.html")
    p.add_argument("scene", help="scene.json, or the folder that holds it")
    p.add_argument("-o", "--out", default="scene_build", help="folder to write (default: scene_build)")
    p.set_defaults(run=run_build)
    p = actions.add_parser("preview", help="a still picture of the view")
    p.add_argument("scene", help="scene.json, or the folder that holds it")
    p.add_argument("--at", type=float,
                   help="walk the player to this world x and look there (default: the start)")
    p.add_argument("-o", "--out", default="scene_preview.png")
    p.add_argument("--guides", action="store_true",
                   help="draw the ground line, areas, walk limits and every flyer spot")
    p.set_defaults(run=run_preview)
