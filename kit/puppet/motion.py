"""What moving looks like: named motions for a painted paper puppet.

A clip is a function of t in [0, 1]. It says how far each kind of part turns,
slides or stretches, and what the eyes, glows and particles do. Distances are
shares of the figure's height, angles are degrees clockwise on screen. Loops
end where they begin; one-shots start and end at rest. "rest" is the untouched
painting.
"""

import math
from dataclasses import dataclass

TAU = 2.0 * math.pi


# ------------------------------------------------------------------ little curves

def wave(t, lag=0.0):
    """A sine that starts at zero, `lag` of a loop behind."""
    return math.sin(TAU * (t - lag)) - math.sin(-TAU * lag)


def hump(t):
    """0 -> 1 -> 0 over one loop."""
    return (1.0 - math.cos(TAU * t)) / 2.0


def seg(t, a, b):
    return min(1.0, max(0.0, (t - a) / (b - a)))


def smooth(x):
    return x * x * (3.0 - 2.0 * x)


def bump(t, a, b):
    """0 outside [a, b], 1 in the middle."""
    return math.sin(math.pi * seg(t, a, b)) if a < t < b else 0.0


def hold(t, a, b, c, d):
    """Rise from a to b, stay until c, fall until d."""
    return smooth(seg(t, a, b)) * (1.0 - smooth(seg(t, c, d)))


def arc(t, a, b):
    """A thrown object: 0 at a and b, 1 in the middle."""
    if not a < t < b:
        return 0.0
    u = seg(t, a, b)
    return 4.0 * u * (1.0 - u)


def blink(t, at, width=0.09):
    return 1.0 - bump(t, at - width / 2, at + width / 2)


# ------------------------------------------------------------------ a pose

@dataclass
class Move:
    angle: float = 0.0
    dx: float = 0.0
    dy: float = 0.0
    sx: float = 1.0
    sy: float = 1.0
    shear: float = 0.0

    def add(self, angle=0.0, dx=0.0, dy=0.0, sx=1.0, sy=1.0, shear=0.0):
        self.angle += angle
        self.dx += dx
        self.dy += dy
        self.sx *= sx
        self.sy *= sy
        self.shear += shear


class Pose:
    def __init__(self, rig):
        self.rig = rig
        self.parts = {p["name"]: Move() for p in rig["parts"]}
        self.root = Move()
        self.about_middle = False  # turn the root about the picture's middle, not the anchor
        self.eyes = 1.0            # 1 open, 0 shut
        self.mood = "blink"        # shape of a shut eye: "blink" or "happy"
        self.eye_scale = 1.0
        self.glow = 0.0            # extra light around the glows
        self.lift = 0.0            # height above the ground, for the shadow
        self.particles = []

    def of(self, role, side=None):
        return [p for p in self.rig["parts"] if p["role"] == role and (side is None or p["side"] == side)]

    def move(self, role, side=None, **kw):
        for p in self.of(role, side):
            self.parts[p["name"]].add(**kw)

    def flap(self, degrees):
        """Beat the wings. Seen from the front or back, the right one mirrors the left."""
        for p in self.of("wing"):
            mirrored = p["side"] == "right" and not self.forward
            self.parts[p["name"]].add(angle=-degrees if mirrored else degrees)

    def arms(self, degrees, side=None):
        """Raise (positive) or lower the arms, whichever side they are on."""
        for p in self.of("arm", side):
            self.parts[p["name"]].add(angle=degrees if p["side"] != "right" else -degrees)

    @property
    def forward(self):
        return {"right": 1, "left": -1}.get(self.rig.get("facing"), 0)

    def arm_sides(self, holding):
        """Sides whose arm holds an item (holding=True) or is free."""
        arms = self.of("arm")
        held = {p["parent"] for p in self.of("item")}
        sides = [p["side"] for p in arms if (p["name"] in held) == holding]
        return sides or [p["side"] for p in arms]

    def top(self):
        """Where the top of the figure is, in picture pixels."""
        x, y = self.rig["anchor"]
        return x, y - self.rig["height"]


def _feet(pose, t, lift, stride=0.0):
    """Alternate the feet. A part may give its own "phase" (four-legged pets)."""
    d = pose.forward
    feet = pose.of("foot")
    if d and len(feet) == 2 and not all(p.get("cut") for p in feet):    # one sheet: they must not cross
        stride = min(stride, 0.2 * abs(feet[0]["pivot"][0] - feet[1]["pivot"][0]) / pose.rig["height"])
    for i, p in enumerate(feet):
        phase = p.get("phase", 0.0 if p["side"] != "right" else 0.5)
        u = t + phase
        up = max(0.0, math.sin(TAU * u))
        step = -d * stride * math.cos(TAU * u) if d else 0.0
        pose.parts[p["name"]].add(dy=-lift * up, dx=step)


def _followers(pose, t, angle, lag=0.12):
    """Tails, tassels, ears and wings trail behind the body."""
    for i, p in enumerate(pose.of("sway") + pose.of("tail")):
        pose.parts[p["name"]].add(angle=angle * wave(t, lag + 0.07 * i))


# ------------------------------------------------------------------ the clips

def rest(pose, t):
    pass


def idle(pose, t):
    breath = hump(t)
    pose.move("body", sy=1 + 0.016 * breath, sx=1 - 0.006 * breath)
    pose.move("head", angle=0.9 * wave(t, 0.1))
    pose.move("hat", angle=1.5 * wave(t, 0.22), dy=-0.004 * hump(t - 0.1) + 0.004 * hump(-0.1))
    pose.arms(2.6 * breath)
    _followers(pose, t, 4.0)
    pose.flap(7 * wave(2 * t))
    pose.eyes = blink(t, 0.72)
    pose.glow = 0.75 * hump(2 * t)


def walk(pose, t, speed=1.0, lift=0.045, bob=0.022, swing=7.0, lean=3.0):
    s = math.sin(TAU * t)
    d = pose.forward
    if d:                                                   # seen from the side
        pose.move("body", angle=lean * d, dy=-bob * abs(s))
        pose.move("head", angle=-0.5 * lean * d + 1.2 * math.sin(2 * TAU * t))
        pose.move("hat", angle=-1.8 * speed * math.sin(2 * TAU * (t - 0.08)), dy=-0.007 * abs(math.sin(TAU * (t - 0.1))))
        for p in pose.of("arm"):
            sign = 1 if p["side"] != "right" else -1
            pose.parts[p["name"]].add(angle=-d * sign * 1.5 * swing * s)
        _feet(pose, t, lift, stride=0.045 * speed)
    else:                                                   # front or back: a waddle
        pose.move("body", angle=2.6 * speed * s, dy=-bob * abs(s), dx=0.010 * s)
        pose.move("head", angle=-1.6 * s, dy=0.004 * math.sin(2 * TAU * t))
        pose.move("hat", angle=-2.2 * wave(t, 0.07), dy=-0.006 * abs(math.sin(TAU * (t - 0.08))))
        pose.arms(swing * s, "left")
        pose.arms(-swing * s, "right")
        _feet(pose, t, lift)
    pose.flap(14 * math.sin(2 * TAU * t))
    _followers(pose, t, 7.0 * speed)
    pose.glow = 0.3 * hump(2 * t)


def run(pose, t):
    walk(pose, t, speed=1.6, lift=0.08, bob=0.05, swing=15.0, lean=8.0)


def _jumping(pose, t, height, tuck):
    crouch = bump(t, 0.0, 0.3)
    stretch = bump(t, 0.22, 0.45)
    air = arc(t, 0.25, 0.76)
    land = bump(t, 0.73, 0.94)
    pose.root.add(dy=-height * air,
                  sy=1 - 0.12 * crouch + 0.09 * stretch - 0.11 * land,
                  sx=1 + 0.08 * crouch - 0.05 * stretch + 0.08 * land)
    pose.lift = height * air
    pose.move("head", dy=0.014 * land)
    pose.move("hat", dy=-0.028 * bump(t, 0.5, 0.8) + 0.018 * land, sy=1 - 0.04 * land)
    pose.arms(16 * air - 5 * crouch)
    pose.move("foot", dy=-tuck * air)
    pose.flap(20 * math.sin(4 * TAU * t) * hold(t, 0.2, 0.3, 0.7, 0.8))
    _followers(pose, t, 8.0)


def hop(pose, t):
    _jumping(pose, t, 0.16, 0.02)


def jump(pose, t):
    _jumping(pose, t, 0.42, 0.045)
    pose.eyes = 1 - hold(t, 0.35, 0.42, 0.6, 0.66)
    pose.mood = "happy"


def wave_hand(pose, t):
    up = hold(t, 0.0, 0.2, 0.8, 1.0)
    shake = math.sin(TAU * 3 * seg(t, 0.2, 0.8))
    for side in pose.arm_sides(holding=False)[-1:]:
        pose.arms(30 * up + 12 * shake, side)
        toward = -1 if side == "left" else 1
        pose.move("head", angle=4 * toward * up)
        pose.move("hat", angle=1.5 * toward * wave(seg(t, 0.1, 0.9) * 3, 0.1) * up)
        pose.move("body", angle=1.4 * toward * up)
    pose.eyes = 1 - hold(t, 0.26, 0.31, 0.7, 0.75)
    pose.mood = "happy"
    pose.glow = 0.25 * up


def cast(pose, t):
    wind = bump(t, 0.0, 0.3)
    up = hold(t, 0.2, 0.4, 0.72, 0.96)
    for side in pose.arm_sides(holding=True)[:1]:
        pose.arms(-6 * wind + 20 * up, side)
    pose.root.add(sy=1 - 0.05 * wind + 0.025 * up, sx=1 + 0.03 * wind - 0.012 * up)
    pose.move("head", dy=-0.006 * up)
    pose.move("hat", dy=-0.022 * bump(t, 0.34, 0.66), angle=1.8 * math.sin(TAU * 5 * t) * up)
    pose.glow = 2.2 * hold(t, 0.2, 0.46, 0.66, 0.97)
    pose.eye_scale = 1 + 0.08 * up
    _followers(pose, t, 9.0)
    spread = smooth(seg(t, 0.4, 0.92))
    fade = hold(t, 0.4, 0.45, 0.66, 0.94)
    if fade > 0.01:
        for k in range(10):
            a = TAU * (k / 10.0 + 0.11 * (k % 3))
            r = 0.05 + (0.2 + 0.07 * (k % 3)) * spread
            pose.particles.append({"kind": "star", "from": "glow", "dx": math.cos(a) * r,
                                   "dy": math.sin(a) * r - 0.06 * spread, "size": 0.028 + 0.012 * (k % 3),
                                   "alpha": fade, "angle": 40 * spread + 17 * k})


def cheer(pose, t):
    up = hold(t, 0.0, 0.16, 0.84, 1.0)
    hops = abs(math.sin(TAU * seg(t, 0.15, 0.85)))
    pose.arms(34 * up)
    pose.root.add(dy=-0.08 * hops, sy=1 - 0.07 * bump(t, 0.0, 0.16), sx=1 + 0.05 * bump(t, 0.0, 0.16))
    pose.lift = 0.08 * hops
    pose.move("hat", dy=-0.012 * hops)
    pose.move("foot", dy=-0.012 * hops)
    pose.eyes = 1 - hold(t, 0.18, 0.23, 0.77, 0.82)
    pose.mood = "happy"
    pose.glow = 0.8 * up
    for k, (x, y) in enumerate(((-0.34, 0.16), (0.34, 0.08), (-0.2, -0.03), (0.22, -0.06))):
        pop = hold(t, 0.2 + 0.07 * k, 0.3 + 0.07 * k, 0.5 + 0.07 * k, 0.65 + 0.07 * k)
        if pop > 0.01:
            pose.particles.append({"kind": "star", "from": "top", "dx": x, "dy": y, "size": 0.05 * pop,
                                   "alpha": pop, "angle": 20 * k + 60 * t})


def bow(pose, t):
    b = hold(t, 0.1, 0.36, 0.66, 0.92)
    d = pose.forward
    pose.move("body", sy=1 - 0.05 * b, angle=16 * d * b)
    pose.move("head", dy=0.045 * b, sy=1 - 0.07 * b)
    pose.move("hat", dy=0.012 * b)
    pose.arms(-5 * b)
    pose.eyes = 1 - hold(t, 0.28, 0.35, 0.65, 0.72)


def surprised(pose, t):
    jolt = bump(t, 0.05, 0.42)
    pose.root.add(dy=-0.07 * jolt, sy=1 + 0.05 * bump(t, 0.05, 0.25) - 0.07 * bump(t, 0.4, 0.56),
                  sx=1 - 0.03 * bump(t, 0.05, 0.25) + 0.05 * bump(t, 0.4, 0.56))
    pose.lift = 0.07 * jolt
    pose.move("hat", dy=-0.05 * hold(t, 0.08, 0.2, 0.34, 0.56))
    pose.eye_scale = 1 + 0.24 * hold(t, 0.05, 0.12, 0.74, 0.92)
    pose.arms(18 * hold(t, 0.06, 0.18, 0.62, 0.9))
    pop = hold(t, 0.08, 0.16, 0.7, 0.86)
    if pop > 0.01:
        pose.particles.append({"kind": "bang", "from": "top", "dx": 0.26, "dy": 0.04,
                               "size": 0.14 * (0.6 + 0.4 * pop) + 0.02 * bump(t, 0.12, 0.3), "alpha": pop, "angle": 10})


def sleep(pose, t):
    breath = hump(t)
    pose.eyes = 0.0
    pose.move("body", sy=1 + 0.022 * breath, sx=1 - 0.008 * breath)
    pose.move("head", angle=5.5 + 0.9 * breath, dy=0.02)
    pose.move("hat", angle=2.5 + 0.6 * wave(t, 0.15), dy=0.006)
    pose.arms(-3.0)
    pose.glow = 0.2 * breath
    for k in range(3):
        u = (t + k / 3.0) % 1.0
        pose.particles.append({"kind": "z", "from": "top", "dx": 0.24 + 0.14 * u + 0.02 * math.sin(TAU * u),
                               "dy": 0.16 - 0.26 * u, "size": 0.045 + 0.05 * u, "alpha": math.sin(math.pi * u), "angle": -8})


def float_(pose, t):
    up = hump(t)
    pose.root.add(dy=-0.07 * up)
    pose.lift = 0.07 * up
    pose.move("body", sy=1 + 0.01 * wave(t, 0.1))
    pose.move("head", angle=1.2 * wave(t, 0.12))
    pose.move("hat", angle=2.2 * wave(t, 0.22))
    pose.arms(7 * up)
    pose.move("foot", dy=0.012 * hump(t - 0.15) - 0.012 * hump(-0.15))
    pose.flap(18 * wave(3 * t))
    _followers(pose, t, 9.0)
    pose.eyes = blink(t, 0.55)
    pose.glow = 0.6 * hump(2 * t)


def sway(pose, t):
    loose = pose.of("sway") + pose.of("tail") + pose.of("wing")
    for i, p in enumerate(loose):
        pose.parts[p["name"]].add(angle=6.0 * wave(t, 0.09 * i))
    if not loose:                                            # a tree, a sign: the whole thing leans
        pose.root.add(shear=0.035 * math.sin(TAU * t))
    pose.move("head", angle=1.0 * wave(t, 0.1))
    pose.move("hat", angle=1.6 * wave(t, 0.2))
    pose.glow = 0.4 * hump(2 * t)


def pulse(pose, t):
    pose.glow = 1.4 * hump(t)
    pose.root.add(sx=1 + 0.012 * hump(t), sy=1 + 0.012 * hump(t))


def bounce(pose, t):
    down = bump(t, 0.0, 0.26)
    air = arc(t, 0.22, 0.74)
    land = bump(t, 0.72, 0.96)
    pose.root.add(dy=-0.12 * air, sy=1 - 0.1 * down + 0.06 * bump(t, 0.2, 0.48) - 0.09 * land,
                  sx=1 + 0.08 * down - 0.04 * bump(t, 0.2, 0.48) + 0.07 * land)
    pose.lift = 0.12 * air
    pose.move("hat", dy=-0.015 * bump(t, 0.45, 0.8) + 0.012 * land)
    _followers(pose, t, 8.0)
    pose.glow = 0.5 * air


def spin(pose, t):
    """A coin or pickup turning on the spot."""
    c = math.cos(TAU * t)
    pose.about_middle = True       # the anchor is where it stands, which can be well off to one side
    pose.root.add(sx=math.copysign(max(0.07, abs(c)), c), dy=-0.04 * hump(2 * t))
    pose.lift = 0.04 * hump(2 * t)
    pose.glow = 0.7 * hump(2 * t)


@dataclass(frozen=True)
class Clip:
    fn: object
    frames: int
    fps: int
    loop: bool
    does: str


CLIPS = {
    "rest": Clip(rest, 1, 1, True, "the untouched painting"),
    "idle": Clip(idle, 24, 10, True, "breathes, sways the hat, blinks, glows pulse"),
    "walk": Clip(walk, 12, 14, True, "waddle (front, back) or stride (side, three-quarter)"),
    "run": Clip(run, 10, 16, True, "a faster walk with a lean"),
    "hop": Clip(hop, 16, 18, False, "crouch, small jump, soft landing"),
    "jump": Clip(jump, 20, 18, False, "a high jump with happy eyes"),
    "wave": Clip(wave_hand, 24, 16, False, "raises the free hand and waves"),
    "cast": Clip(cast, 30, 16, False, "lifts the held item, lights flare, stars burst"),
    "cheer": Clip(cheer, 26, 16, False, "arms up, two hops, stars"),
    "bow": Clip(bow, 20, 12, False, "a polite bow"),
    "surprised": Clip(surprised, 20, 16, False, "startled jump with an exclamation mark"),
    "sleep": Clip(sleep, 32, 10, True, "eyes shut, slow breath, Z letters"),
    "float": Clip(float_, 24, 12, True, "hovers, wings or tassels moving"),
    "sway": Clip(sway, 24, 12, True, "loose parts, or the whole thing, lean to and fro"),
    "pulse": Clip(pulse, 20, 12, True, "lamps and crystals breathe light"),
    "bounce": Clip(bounce, 16, 16, True, "squash, spring, land"),
    "spin": Clip(spin, 16, 14, True, "turns like a coin"),
}


def times(clip, frames=None):
    """The moments of a clip: loops leave out the last (it equals the first)."""
    n = max(1, int(frames or CLIPS[clip].frames))
    if CLIPS[clip].loop or n == 1:
        return [i / n for i in range(n)]
    return [i / (n - 1) for i in range(n)]


def pose(clip, t, rig):
    if clip not in CLIPS:
        raise ValueError(f"unknown clip {clip!r}; there are: {', '.join(CLIPS)}")
    p = Pose(rig)
    CLIPS[clip].fn(p, t)
    return p
