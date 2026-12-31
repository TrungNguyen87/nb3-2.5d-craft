"""A small sculpting and miniature-painting kit on top of bpy, for the sample art.

Shapes are real meshes built in the model's own space (facing -Y, +Z up). Each
is painted vertex by vertex the way a miniature is: base colour, a darker wash in
the recesses, lifted edges, light from above and a little grain. The material
adds ambient occlusion on top, so parts that touch shade each other.
"""
import math

import bpy                                  # first: it brings bmesh and mathutils
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

MATERIALS = {}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATERIALS.clear()


# ---------------------------------------------------------------- colour

def rgb(h):
    """'#rrggbb' as sRGB floats."""
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def linear(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def mix(a, b, t):
    """a to b by t (a number or one per vertex)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = np.asarray(t, float)
    if t.ndim == 1:
        t = t[:, None]
    return a + (b - a) * t


def smooth01(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def ramp(x, stops):
    """Colour along x through [(position, '#rrggbb'), ...]."""
    xs = [p for p, _ in stops]
    cols = np.array([rgb(c) for _, c in stops])
    return np.stack([np.interp(x, xs, cols[:, i]) for i in range(3)], axis=-1)


# ---------------------------------------------------------------- noise

def _hash(ix, iy, iz, seed):
    h = (ix * 374761393 + iy * 668265263 + iz * 1442695041 + seed * 1103515245) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFF) / float(0xFFFFFF)


def vnoise(p, scale=1.0, seed=0):
    """Value noise in -1..1 at Nx3 points."""
    q = np.asarray(p, float) * scale
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        wx = f[:, 0] if dx else 1 - f[:, 0]
        for dy in (0, 1):
            wy = f[:, 1] if dy else 1 - f[:, 1]
            for dz in (0, 1):
                wz = f[:, 2] if dz else 1 - f[:, 2]
                out = out + wx * wy * wz * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out * 2 - 1


def fbm(p, scale=1.0, octaves=3, seed=0):
    out, amp, total = 0.0, 1.0, 0.0
    for o in range(octaves):
        out = out + amp * vnoise(p, scale * 2 ** o, seed + 17 * o)
        total += amp
        amp *= 0.5
    return out / total


# ---------------------------------------------------------------- mesh basics

def obj(name, verts, faces, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(int(i) for i in f) for f in faces])
    me.update()
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def coords(ob):
    me = ob.data
    out = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", out)
    return out.reshape(-1, 3).astype(np.float64)


def set_coords(ob, v):
    ob.data.vertices.foreach_set("co", np.asarray(v, np.float32).ravel())
    ob.data.update()


def normals(ob):
    me = ob.data
    out = np.empty(len(me.vertices) * 3, np.float32)
    me.vertex_normals.foreach_get("vector", out)
    return out.reshape(-1, 3).astype(np.float64)


def edges(ob):
    me = ob.data
    out = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", out)
    return out.reshape(-1, 2)


def faces_of(ob):
    return [list(p.vertices) for p in ob.data.polygons]


def move(ob, matrix):
    ob.data.transform(matrix)
    ob.data.update()
    return ob


def shift(ob, dx=0.0, dy=0.0, dz=0.0):
    return move(ob, Matrix.Translation((dx, dy, dz)))


def turn(ob, angle, axis="Z", about=(0, 0, 0)):
    a = Vector(about)
    return move(ob, Matrix.Translation(a) @ Matrix.Rotation(math.radians(angle), 4,
                                                            axis) @ Matrix.Translation(-a))


def euler_matrix(deg):
    rx, ry, rz = (math.radians(d) for d in deg)
    return Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(ry, 4, "Y") @ Matrix.Rotation(rx, 4, "X")


def bent(ob, fn):
    """Move every vertex with fn(Nx3) -> Nx3."""
    set_coords(ob, fn(coords(ob)))
    return ob


# ---------------------------------------------------------------- primitives

_ICO = {}


def _ico(sub):
    if sub not in _ICO:
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        v = np.array([p.co[:] for p in bm.verts])
        f = [[p.index for p in face.verts] for face in bm.faces]
        bm.free()
        _ICO[sub] = (v / np.linalg.norm(v, axis=1, keepdims=True), f)
    return _ICO[sub]


def ball(center, radii, sub=5, rot=None, name="ball"):
    """An ellipsoid; rot is (rx, ry, rz) in degrees."""
    v, f = _ico(sub)
    r = np.broadcast_to(np.asarray(radii, float), (3,))
    ob = obj(name, v * r, f)
    if rot:
        move(ob, euler_matrix(rot))
    return shift(ob, *center)


def rbox(center, half, power=6.0, sub=5, rot=None, name="rbox"):
    """A rounded box (superellipsoid) with half sizes `half`; higher power, sharper."""
    d, f = _ico(sub)
    n = (np.abs(d) ** power).sum(axis=1) ** (-1.0 / power)
    ob = obj(name, d * n[:, None] * np.asarray(half, float), f)
    if rot:
        move(ob, euler_matrix(rot))
    return shift(ob, *center)


def _spline(pts, steps):
    """Catmull-Rom through the points: (positions, tangents, parameter 0..K-1)."""
    pts = np.asarray(pts, float)
    if len(pts) == 2:
        t = np.linspace(0, 1, steps)
        p = pts[0] + (pts[1] - pts[0]) * t[:, None]
        return p, np.repeat((pts[1] - pts[0])[None], steps, 0), t
    ext = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
    t = np.linspace(0, len(pts) - 1, steps)
    i = np.minimum(t.astype(int), len(pts) - 2)
    u = (t - i)[:, None]
    p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
    p = 0.5 * (2 * p1 + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u ** 2
               + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)
    d = 0.5 * ((-p0 + p2) + 2 * (2 * p0 - 5 * p1 + 4 * p2 - p3) * u + 3 * (-p0 + 3 * p1 - 3 * p2 + p3)
               * u ** 2)
    return p, d, t


def tube(pts, radii, sides=24, steps=None, flat=1.0, grooves=0, depth=0.12, twist=0.0, up=None,
         caps=True, name="tube", shape=None):
    """A smooth tube along the points with a radius at each; flat squashes the
    cross-section, grooves cuts that many channels along it (sculpted strands).
    shape(s, theta) -> factor can change the section along the way (s in 0..1)."""
    pts = np.asarray(pts, float)
    radii = np.broadcast_to(np.asarray(radii, float), (len(pts),))
    steps = steps or max(8, int(10 * (len(pts) - 1)))
    path, tangent, t = _spline(pts, steps)
    r = np.interp(t, np.arange(len(pts)), radii)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-9)
    if up is None:
        up = (0.0, -1.0, 0.0) if abs(tangent[0][1]) < 0.9 else (1.0, 0.0, 0.0)
    n1 = np.zeros_like(path)
    prev = np.asarray(up, float)
    for i in range(steps):                              # parallel transport: no sudden twists
        v = prev - tangent[i] * np.dot(prev, tangent[i])
        n = np.linalg.norm(v)
        prev = v / n if n > 1e-9 else prev
        n1[i] = prev
    n2 = np.cross(tangent, n1)
    theta = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    s = t / (len(pts) - 1)
    rings, centers = [], []
    for i in range(steps):
        a = theta + twist * s[i]
        k = np.ones(sides)
        if grooves:
            k = 1.0 - depth * np.maximum(0.0, np.cos(grooves * a)) ** 6
        if shape is not None:
            k = k * shape(s[i], theta)
        ring = path[i] + (np.outer(np.cos(theta), n1[i]) + flat * np.outer(np.sin(theta),
            n2[i])) * (r[i] * k)[:, None]
        rings.append(ring)
        centers.append(path[i])
    if caps:                                            # rounded ends
        head, tail = [], []
        for j in range(1, 5):
            phi = j / 5 * math.pi / 2
            for end, sign, out in ((0, -1.0, head), (steps - 1, 1.0, tail)):
                c = path[end] + sign * tangent[end] * r[end] * flat * math.sin(phi)
                out.append(c + (rings[end] - path[end]) * math.cos(phi))
        rings = head[::-1] + rings + tail
    verts = np.vstack(rings)
    faces = []
    n_r = len(rings)
    for i in range(n_r - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(sides))[::-1])
    faces.append(tuple(range((n_r - 1) * sides, n_r * sides)))
    return obj(name, verts, faces)


def lathe(profile, sides=96, center=(0, 0, 0), squash=(1.0, 1.0), wobble=None, name="lathe"):
    """Revolve [(radius, z), ...] about Z. wobble(theta, i, r, z) -> (r, z)."""
    theta = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    rings = []
    for i, (r, z) in enumerate(profile):
        rr, zz = np.full(sides, float(r)), np.full(sides, float(z))
        if wobble:
            rr, zz = wobble(theta, i, rr, zz)
        rings.append(np.stack([rr * np.cos(theta) * squash[0], rr * np.sin(theta) * squash[1], zz], 1))
    verts = np.vstack(rings) + np.asarray(center, float)
    faces = []
    for i in range(len(rings) - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(sides))[::-1])
    faces.append(tuple(range((len(rings) - 1) * sides, len(rings) * sides)))
    return obj(name, verts, faces)


def sheet(fn, nu=40, nv=40, wrap=False, name="sheet", flip=False):
    """A surface fn(u, v) -> (x, y, z) with u, v in 0..1 (arrays)."""
    u = np.linspace(0, 1, nu, endpoint=not wrap)
    v = np.linspace(0, 1, nv)
    U, V = np.meshgrid(u, v)
    pts = np.stack(fn(U.ravel(), V.ravel()), axis=1)
    faces = []
    for j in range(nv - 1):
        for i in range(nu if wrap else nu - 1):
            a, b = j * nu + i, j * nu + (i + 1) % nu
            f = (a, b, b + nu, a + nu)
            faces.append(f[::-1] if flip else f)
    return obj(name, pts, faces)


def torus(center, R, r, squash=(1.0, 1.0), rot=None, sides=96, around=16, name="torus"):
    u = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    v = np.linspace(0, 2 * math.pi, around, endpoint=False)
    U, V = np.meshgrid(u, v, indexing="ij")
    x = (R + r * np.cos(V)) * np.cos(U) * squash[0]
    y = (R + r * np.cos(V)) * np.sin(U) * squash[1]
    z = r * np.sin(V)
    verts = np.stack([x.ravel(), y.ravel(), z.ravel()], 1)
    faces = []
    for i in range(sides):
        for j in range(around):
            a, b = i * around + j, ((i + 1) % sides) * around + j
            c, d = ((i + 1) % sides) * around + (j + 1) % around, i * around + (j + 1) % around
            faces.append((a, b, c, d))
    ob = obj(name, verts, faces)
    if rot:
        move(ob, euler_matrix(rot))
    return shift(ob, *center)


def extrude(outline, thickness, center=(0, 0, 0), bevel=0.0, rot=None, name="slab", rounds=3):
    """A 2D outline (x, z) given a thickness along Y, with rounded rims."""
    bm = bmesh.new()
    front = [bm.verts.new((x, -thickness / 2, z)) for x, z in outline]
    back = [bm.verts.new((x, thickness / 2, z)) for x, z in outline]
    bm.faces.new(front)
    bm.faces.new(back[::-1])
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[j], front[i], back[i], back[j]))
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if bevel > 0:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width, mod.segments, mod.limit_method = bevel, rounds, "ANGLE"
        mod.angle_limit = math.radians(40)
        _apply(ob)
    ob.data.polygons.foreach_set("use_smooth", np.ones(len(ob.data.polygons), bool))
    if rot:
        move(ob, euler_matrix(rot))
    return shift(ob, *center)


def thicken(ob, thickness, offset=0.0):
    mod = ob.modifiers.new("s", "SOLIDIFY")
    mod.thickness, mod.offset, mod.use_even_offset = thickness, offset, False   # even: spikes at tips
    mod.use_rim = True
    return _apply(ob)


def subdivide(ob, levels=2):
    mod = ob.modifiers.new("d", "SUBSURF")
    mod.levels = mod.render_levels = levels
    return _apply(ob)


def _apply(ob):
    """Bake the object's modifiers into its mesh."""
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    old = ob.data
    ob.modifiers.clear()
    ob.data = new
    bpy.data.meshes.remove(old)
    return ob


def join(objs, name="joined"):
    verts, faces, base = [], [], 0
    for o in objs:
        v = coords(o)
        verts.append(v)
        faces.extend([[i + base for i in f] for f in faces_of(o)])
        base += len(v)
    out = obj(name, np.vstack(verts), faces)
    for o in objs:
        remove(o)
    return out


def remove(ob):
    me = ob.data
    bpy.data.objects.remove(ob)
    if me.users == 0:
        bpy.data.meshes.remove(me)


def smooth_mesh(ob, rounds=6, factor=0.5):
    """Laplacian smoothing: melts the seams of a fused shape."""
    v, e = coords(ob), edges(ob)
    n = len(v)
    a, b = e[:, 0], e[:, 1]
    deg = np.bincount(a, minlength=n) + np.bincount(b, minlength=n)
    deg = np.maximum(deg, 1)[:, None]
    for _ in range(rounds):
        acc = np.stack([np.bincount(a, v[b, k], n) + np.bincount(b, v[a, k], n) for k in range(3)], 1)
        v = v + factor * (acc / deg - v)
    set_coords(ob, v)
    return ob


def fuse(objs, voxel, smooth=6, name="fused"):
    """Union of overlapping shapes as one soft sculpted surface (voxel remesh)."""
    ob = join(objs, name)
    mod = ob.modifiers.new("r", "REMESH")
    mod.mode, mod.voxel_size, mod.adaptivity = "VOXEL", voxel, 0.0
    _apply(ob)
    ob.data.polygons.foreach_set("use_smooth", np.ones(len(ob.data.polygons), bool))
    if smooth:
        smooth_mesh(ob, smooth)
    return ob


# ---------------------------------------------------------------- surface measures

def curvature(ob, rounds=4):
    """Mean curvature per vertex in 1/units: positive on bulges, negative in creases."""
    v, n, e = coords(ob), normals(ob), edges(ob)
    a, b = e[:, 0], e[:, 1]
    d = v[a] - v[b]
    length2 = np.maximum((d * d).sum(1), 1e-12)
    ca = (n[a] * d).sum(1) / length2 * 2
    cb = -(n[b] * d).sum(1) / length2 * 2
    count = len(v)
    deg = np.maximum(np.bincount(a, minlength=count) + np.bincount(b, minlength=count), 1)
    c = (np.bincount(a, ca, count) + np.bincount(b, cb, count)) / deg
    c = np.clip(c, -80, 80)
    for _ in range(rounds):
        c = 0.5 * c + 0.5 * (np.bincount(a, c[b], count) + np.bincount(b, c[a], count)) / deg
    return c


def set_colour(ob, srgb):
    me = ob.data
    col = np.ones((len(me.vertices), 4), np.float32)
    col[:, :3] = linear(srgb)
    att = me.attributes.get("col") or me.attributes.new("col", "FLOAT_COLOR", "POINT")
    att.data.foreach_set("color", col.ravel())
    return ob


def paint(ob, base, kind="matte", cavity=0.75, lift=0.55, zenith=0.13, grain=0.045, shade=None, light=None,
          blotch=0.045, seed=1, edge_at=4.0, edge_range=14.0, rounds=4):
    """Paint the object like a miniature and give it the material of its kind.

    base: '#rrggbb', an Nx3 array, or fn(P, N) -> Nx3 (sRGB)."""
    v, n = coords(ob), normals(ob)
    if callable(base):
        col = np.array(base(v, n), float)
    elif isinstance(base, str):
        col = np.repeat(rgb(base)[None], len(v), 0)
    else:
        col = np.array(base, float)
    c = curvature(ob, rounds) if (cavity or lift) else np.zeros(len(v))
    if blotch:
        col = col * (1 + blotch * fbm(v, 9.0, 3, seed + 5))[:, None]
    if cavity:
        dark = col ** 1.25 * np.array([0.62, 0.52, 0.62]) if shade is None else rgb(shade)
        col = mix(col, dark, cavity * smooth01((-c - 1.0) / 12.0))
    if zenith:
        col = col * (1 + zenith * np.clip(n[:, 2], -1, 1) * 0.9 - zenith * 0.15)[:, None]
    if lift:
        top = col + (np.array([1.0, 0.97, 0.9]) - col) * 0.55 if light is None else rgb(light)
        col = mix(col, top, lift * smooth01((c - edge_at) / edge_range))
    if grain:
        col = col * (1 + grain * vnoise(v, 38.0, seed))[:, None]
    set_colour(ob, np.clip(col, 0, 1))
    ob.data.materials.clear()
    ob.data.materials.append(material(kind))
    return ob


# ---------------------------------------------------------------- materials

# roughness, specular, metallic, wash colour in the deepest shade, occlusion distance
KINDS = {
    "matte": (0.72, 0.22, 0.0, (0.34, 0.26, 0.36), 0.16),
    "skin": (0.55, 0.28, 0.0, (0.72, 0.40, 0.38), 0.10),
    "cloth": (0.80, 0.18, 0.0, (0.30, 0.24, 0.36), 0.16),
    "satin": (0.45, 0.35, 0.0, (0.30, 0.20, 0.28), 0.12),
    "hair": (0.42, 0.34, 0.0, (0.34, 0.18, 0.22), 0.10),
    "metal": (0.30, 0.55, 0.75, (0.30, 0.18, 0.14), 0.12),
    "brass": (0.34, 0.50, 0.55, (0.40, 0.22, 0.12), 0.12),
    "gloss": (0.12, 0.55, 0.0, (0.55, 0.45, 0.50), 0.05),
    "eye": (0.18, 0.35, 0.0, (0.80, 0.70, 0.72), 0.03),
    "ink": (0.55, 0.10, 0.0, (0.85, 0.80, 0.80), 0.02),
    "foliage": (0.62, 0.25, 0.0, (0.18, 0.24, 0.30), 0.22),
}


def material(kind):
    if kind in MATERIALS:
        return MATERIALS[kind]
    m = bpy.data.materials.new(kind)
    m.use_nodes = True
    nt = m.node_tree
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "col"
    if kind.startswith("glow"):
        out = nt.nodes["Material Output"]
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = float(kind.split(":")[1]) if ":" in kind else 1.0
        nt.links.new(attr.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        MATERIALS[kind] = m
        return m
    rough, spec, metal, wash, dist = KINDS[kind]
    bsdf = nt.nodes["Principled BSDF"]
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = dist
    ao.samples = 3
    power = nt.nodes.new("ShaderNodeMath")
    power.operation = "POWER"
    power.inputs[1].default_value = 1.4
    nt.links.new(ao.outputs["AO"], power.inputs[0])
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.inputs["A"].default_value = (*linear(np.array(wash)), 1.0)
    tint.inputs["B"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(power.outputs["Value"], tint.inputs["Factor"])
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    nt.links.new(attr.outputs["Color"], mul.inputs[0])
    nt.links.new(tint.outputs["Result"], mul.inputs[1])
    nt.links.new(mul.outputs["Vector"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    bsdf.inputs["Metallic"].default_value = metal
    MATERIALS[kind] = m
    return m


def glow(ob, colour, strength=1.0):
    """A light-giving surface: colour is '#rrggbb', an array, or fn(P, N)."""
    v, n = coords(ob), normals(ob)
    col = np.array(colour(v, n)) if callable(colour) else np.repeat(rgb(colour)[None], len(v), 0) \
        if isinstance(colour, str) else np.array(colour, float)
    set_colour(ob, col)
    ob.data.materials.clear()
    ob.data.materials.append(material(f"glow:{strength}"))
    return ob


# ---------------------------------------------------------------- decals on a surface

class Skin:
    """Projects painted details (eyes, mouth, stitches) onto a finished surface."""

    def __init__(self, ob):
        self.tree = BVHTree.FromPolygons([tuple(p) for p in coords(ob)], faces_of(ob))

    def hit(self, point, direction, lift=0.0):
        """The surface point seen from `direction` at `point`, raised by `lift`."""
        d = Vector(direction).normalized()
        start = Vector(point) + d * 1.5
        loc, normal, _, _ = self.tree.ray_cast(start, -d)
        if loc is None:
            loc, normal, _, _ = self.tree.find_nearest(Vector(point))
        if normal.dot(d) < 0:
            normal = -normal
        return loc + normal * lift


class Patch:
    """A flat drawing frame on a skin: u to the viewer's right, w up, both in units."""

    def __init__(self, skin, center, forward, up=(0, 0, 1)):
        self.skin = skin
        self.c = Vector(center)
        self.f = Vector(forward).normalized()
        self.r = Vector(up).cross(self.f).normalized()
        if self.r.length < 1e-6:
            self.r = Vector((1, 0, 0))
        self.u = self.f.cross(self.r).normalized()

    def at(self, u, w, lift=0.0):
        return self.skin.hit(self.c + self.r * u + self.u * w, self.f, lift)

    def disc(self, outline, lift, colour, kind="eye", rings=10, name="decal", clip=None):
        """A filled shape given by outline points [(u, w), ...] (counter-clockwise
        around their middle). colour: '#rrggbb' or fn(u, w) -> Nx3 sRGB."""
        outline = np.asarray(outline, float)
        mid = outline.mean(0)
        uv = [mid]
        n = len(outline)
        for k in range(1, rings + 1):
            uv.extend(mid + (outline - mid) * (k / rings))
        uv = np.array(uv)
        if clip is not None:
            uv = clip(uv)
        pts = [self.at(u, w, lift) for u, w in uv]
        faces = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)]
        for k in range(rings - 1):
            a, b = 1 + k * n, 1 + (k + 1) * n
            faces.extend((a + i, b + i, b + (i + 1) % n, a + (i + 1) % n) for i in range(n))
        ob = obj(name, pts, faces)
        col = colour(uv[:, 0], uv[:, 1]) if callable(colour) else np.repeat(rgb(colour)[None], len(uv), 0)
        set_colour(ob, col)
        ob.data.materials.append(material(kind))
        return ob

    def stroke(self, pts, widths, lift, colour, kind="ink", name="stroke", samples=40, across=6):
        """A painted line through [(u, w), ...] with a width at each point."""
        pts = np.asarray(pts, float)
        widths = np.broadcast_to(np.asarray(widths, float), (len(pts),))
        path, tangent, t = _spline(np.c_[pts, np.zeros(len(pts))], samples)
        width = np.interp(t, np.arange(len(pts)), widths)
        tangent = tangent[:, :2] / np.maximum(np.linalg.norm(tangent[:, :2], axis=1, keepdims=True), 1e-9)
        side = np.stack([-tangent[:, 1], tangent[:, 0]], 1)
        rows = []
        for j in range(across + 1):
            k = j / across * 2 - 1
            rows.append(path[:, :2] + side * (k * width / 2)[:, None])
        uv = np.concatenate(rows)
        # rounded ends
        caps = []
        for end, sign in ((0, -1.0), (samples - 1, 1.0)):
            c = path[end, :2]
            a0 = math.atan2(side[end, 1], side[end, 0])
            ring = [c + width[end] / 2 * np.array([math.cos(a0 + sign * math.pi * -i / 8),
                                                   math.sin(a0 + sign * math.pi * -i / 8)])
                    for i in range(9)]
            caps.append((c, ring))
        pos = [self.at(u, w, lift) for u, w in uv]
        faces = []
        for j in range(across):
            for i in range(samples - 1):
                a = j * samples + i
                faces.append((a, a + 1, a + samples + 1, a + samples))
        for c, ring in caps:
            base = len(pos)
            pos.append(self.at(c[0], c[1], lift))
            pos.extend(self.at(u, w, lift) for u, w in ring)
            faces.extend((base, base + 1 + i, base + 2 + i) for i in range(8))
        ob = obj(name, pos, faces)
        col = np.repeat(rgb(colour)[None], len(pos), 0) if isinstance(colour, str) else colour(len(pos))
        set_colour(ob, col)
        ob.data.materials.append(material(kind))
        return ob


def ellipse(a, b, n=40, center=(0, 0), top=2.0, bottom=2.0, tilt=0.0):
    """Outline of a rounded eye or cheek: separate squareness above and below."""
    out = []
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        p = top if s >= 0 else bottom
        x = a * math.copysign(abs(c) ** (2 / p), c)
        y = b * math.copysign(abs(s) ** (2 / p), s)
        out.append((center[0] + x * ct - y * st, center[1] + x * st + y * ct))
    return out
