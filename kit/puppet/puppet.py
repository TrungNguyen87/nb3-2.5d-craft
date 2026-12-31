"""The puppet: one painting plus its rig, ready to be posed frame by frame.

Loose items (a staff, a sword) are cut onto their own layer and the body behind
them is filled in, so they can swing freely. Everything else bends as one sheet.
At rest every layer sits exactly where it came from, so the first frame is the
painting.
"""

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from . import effects, matte, motion, rig as rigs, warp

# which part claims a pixel first when polygons overlap
CLAIM = ("item", "arm", "hat", "foot", "head", "sway", "wing", "tail", "prop", "body")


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


class Puppet:
    def __init__(self, figure, rig, shadow=None, cell=None):
        rig = rigs.validate(rig)
        H_img, W_img = figure.shape[:2]
        if list(rig["size"]) != [W_img, H_img]:
            raise rigs.RigError(f"the rig was made for a {rig['size'][0]}x{rig['size'][1]} picture, "
                                f"this one is {W_img}x{H_img}: propose a new rig or scale its numbers")
        self.picture_size = (W_img, H_img)
        shadow = shadow if shadow is not None and shadow[..., 3].any() else None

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
        self.ground = None if shadow is None else effects.open_shadow(self.shadow, self.figure[..., 3])
        self.H = float(rig["height"])
        self.parts = {p["name"]: p for p in self.rig["parts"]}

        loose, self.sprites = effects.split_sparkles(self.figure, self.rig)
        self.base, layers = self._cut_layers(loose)
        self.cut = self._boxed(layers)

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
        self._cache = {}

    # -------------------------------------------------------------- building

    def _cut_layers(self, figure):
        """Lift held items (or any part marked "cut") off, and fill in what was behind."""
        base = figure.copy()
        layers = []
        wanted = [p for p in self.rig["parts"] if p.get("cut", p["role"] == "item") and p.get("polygon")]
        margin = max(1, int(round(0.006 * self.H)))           # take the item's own outline along
        for part in sorted(wanted, key=lambda p: -p["z"]):
            inked = base[..., 3] > 0
            drawn = effects.polygon_mask(base.shape[:2], part["polygon"]) > 0.5
            mask = ndimage.binary_dilation(drawn, iterations=margin) & inked
            if not mask.any():
                continue
            mask |= _stranded(inked, mask, margin)
            layer = np.where(mask[..., None], base, 0).astype(np.uint8)
            stays = (base[..., 3] >= 250) & ~mask
            reach = max(3, int(0.035 * self.H))
            inside = ndimage.binary_closing(np.pad(stays, reach), iterations=reach)[reach:-reach, reach:-reach]
            behind = mask & inside & (base[..., 3] >= 250)
            colour = effects.inpaint(base[..., :3].astype(np.float32), mask, known=stays)
            base[mask] = 0
            base[behind] = np.concatenate([np.clip(colour[behind] + 0.5, 0, 255),
                                           np.full((int(behind.sum()), 1), 255)], axis=1).astype(np.uint8)
            layers.append((part["name"], layer))
        return base, layers[::-1]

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
        for part in parts:
            mask = effects.polygon_mask((h, w), part["polygon"], supersample=3)
            mask = ndimage.gaussian_filter(mask, max(0.6, part["feather"] * self.H))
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
        root = self._local(self.rig["anchor"], pose.root)
        chain = {}

        def get(name):
            if name not in chain:
                part = self.parts[name]
                above = np.eye(3) if part["parent"] == "root" else get(part["parent"])
                chain[name] = above @ self._local(part["pivot"], pose.parts[name])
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
        if state not in self._cache:
            if key == "base" and eyes is not None:
                rgba = effects.blink(rgba, self.rig["eyes"], eyes[0], eyes[1], eyes[2])
            if moving:
                rgba = effects.living(rgba, fx, t, self.H)
            if len(self._cache) > 48:
                self._cache.clear()
            self._cache[state] = warp.Source(matte.premultiplied(rgba))
        return self._cache[state]

    # -------------------------------------------------------------- drawing

    def render(self, pose, t, pad, scale=1.0, glow=True, sparkles=True, particles=True, shadow="auto"):
        """One frame on a padded canvas (premultiplied float). pad: (left, top, right, bottom)."""
        h, w = self.base.shape[:2]
        left, top, right, bottom = pad
        shape = (int(round((h + top + bottom) * scale)), int(round((w + left + right) * scale)))
        view = warp.scale(scale) @ warp.translate(left, top)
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

        for name, layer, corner in self.cut:
            placed = warp.place(self._source(name, layer, t, None, corner),
                                view @ world[name] @ warp.translate(*corner), shape)
            warp.paste(canvas, placed, behind=self.parts[name]["z"] < 0)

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
            self._shadow(canvas, pose, view, scale, shadow, still)
        return canvas

    def _shadow(self, canvas, pose, view, scale, mode, still=False):
        """The picture's own floor shadow (or a soft ellipse) under everything."""
        high = min(1.0, max(0.0, pose.lift) / 0.35)
        ax, ay = self.rig["anchor"]
        if self.shadow is not None and mode in ("auto", "picture"):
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
        """Room around the picture for jumps, raised arms and particles."""
        return (int(0.55 * self.H), int(0.8 * self.H), int(0.55 * self.H), int(0.15 * self.H))

    def animate(self, clip, frames=None, scale=1.0, **options):
        """Every frame of one clip, trimmed to a common size."""
        spec = motion.CLIPS.get(clip)
        if spec is None:
            raise ValueError(f"unknown clip {clip!r}; there are: {', '.join(motion.CLIPS)}")
        pad = self.pad_for([clip])
        drawn = []
        for t in motion.times(clip, frames):
            pose = motion.pose(clip, t, self.rig)
            drawn.append(matte.straight(self.render(pose, t, pad, scale, **options)))
        stack = np.zeros(drawn[0].shape[:2], bool)
        for frame in drawn:
            stack |= frame[..., 3] > 0
        ys, xs = np.nonzero(stack)
        x0, y0 = max(0, xs.min() - 2), max(0, ys.min() - 2)
        x1, y1 = min(stack.shape[1], xs.max() + 3), min(stack.shape[0], ys.max() + 3)
        drawn = [f[y0:y1, x0:x1].copy() for f in drawn]
        ax, ay = self.rig["anchor"]
        anchor = (round((ax + pad[0]) * scale - x0, 2), round((ay + pad[1]) * scale - y0, 2))
        origin = (x0 / scale - pad[0] + self.offset[0], y0 / scale - pad[1] + self.offset[1])
        return Animation(clip, drawn, spec.fps, spec.loop, anchor, origin, scale)

    def rest(self):
        """The untouched pose at picture size: the check that nothing was repainted."""
        h, w = self.base.shape[:2]
        canvas = matte.straight(self.render(motion.pose("rest", 0.0, self.rig), 0.0, (0, 0, 0, 0),
                                            shadow=False, particles=False))
        out = np.zeros((self.picture_size[1], self.picture_size[0], 4), np.uint8)
        out[self.offset[1]:self.offset[1] + h, self.offset[0]:self.offset[0] + w] = canvas
        return out
