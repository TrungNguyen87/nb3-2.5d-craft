"""The photo studio: camera, soft lights, Cycles render and the white sweep.

A figure is rendered with a transparent film, then laid on pure white (255) over
a soft contact shadow caught by an invisible floor, so the cutout tools see
exactly the kind of picture a figurine photo is.
"""
import math
import os
import tempfile
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
from PIL import Image
from scipy import ndimage

THREADS = int(os.environ.get("ART_THREADS", "3"))


def setup(res, samples=64):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.012
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 3
    sc.cycles.filter_width = 1.3
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.threads_mode = "FIXED"
    sc.render.threads = THREADS
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    return sc


def camera(target, frame_height, res, tilt=8.0, lens=150.0, shift=(0.0, 0.0), ortho=False):
    """A long lens looking down a little; frame_height is in world units at the target."""
    sc = bpy.context.scene
    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 36.0
    cam.shift_x, cam.shift_y = shift
    ob = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(ob)
    sc.camera = ob
    a = math.radians(tilt)
    back = Vector((0.0, -math.cos(a), math.sin(a)))
    if ortho:
        cam.type = "ORTHO"
        cam.ortho_scale = frame_height
        dist = 30.0
    else:
        cam.lens = lens
        dist = frame_height / 2 * lens / (36.0 / 2)
    ob.location = Vector(target) + back * dist
    ob.rotation_euler = (math.radians(90) - a, 0.0, 0.0)
    cam.clip_end = 1000.0
    bpy.context.view_layer.update()
    return ob


def sun(name, direction, strength, angle=20.0, colour=(1, 1, 1)):
    """A sun light coming FROM `direction`."""
    light = bpy.data.lights.new(name, "SUN")
    light.energy = strength
    light.angle = math.radians(angle)
    light.color = colour
    ob = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = Vector(direction).normalized().to_track_quat("Z", "Y").to_euler()
    return ob


def world(colour=(1.0, 0.98, 0.97), strength=0.42):
    w = bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*colour, 1.0)
    bg.inputs["Strength"].default_value = strength
    return w


def figurine_lights(strength=1.0):
    """Product-photo light: warm key from the upper left, cool fill, bright rim."""
    world(strength=0.34 * strength)
    sun("key", (-0.55, -0.75, 0.75), 2.75 * strength, angle=30, colour=(1.0, 0.945, 0.875))
    sun("fill", (0.85, -0.55, 0.15), 0.5 * strength, angle=60, colour=(0.84, 0.89, 1.0))
    sun("rim", (0.55, 0.75, 0.55), 2.6 * strength, angle=14, colour=(0.93, 0.95, 1.0))


def point_light(location, colour, energy, radius=0.05):
    light = bpy.data.lights.new("lamp", "POINT")
    light.energy = energy
    light.color = colour
    light.shadow_soft_size = radius
    ob = bpy.data.objects.new("lamp", light)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = location
    return ob


def render(samples=None):
    """The current scene as an RGBA uint8 array."""
    sc = bpy.context.scene
    if samples:
        sc.cycles.samples = samples
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    out = np.array(Image.open(path).convert("RGBA"))
    os.unlink(path)
    return out


def shadow_pass(objs, floor_z=0.0, size=8.0, samples=48, softness=36.0, only=None):
    """How dark the invisible floor under the objects gets (0..1 per pixel)."""
    sc = bpy.context.scene
    keep = {}
    for o in sc.collection.objects:
        if o.type == "LIGHT":
            keep[o.name] = o.hide_render
            o.hide_render = True
        elif o.type == "MESH":
            keep[o.name] = (o.hide_render, o.visible_camera)
            if only is not None and o not in only:
                o.hide_render = True
            o.visible_camera = False
    lamp = sun("floorsun", (-0.15, -0.3, 1.0), 2.0, angle=softness)
    world_strength = sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    s = size / 2
    me = bpy.data.meshes.new("floor")
    me.from_pydata([(-s, -s, floor_z), (s, -s, floor_z), (s, s, floor_z), (-s, s, floor_z)], [],
                   [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("floor", me)
    sc.collection.objects.link(floor)
    floor.is_shadow_catcher = True
    out = render(samples)[..., 3].astype(np.float32) / 255.0
    bpy.data.objects.remove(floor)
    bpy.data.objects.remove(lamp)
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = world_strength
    for o in sc.collection.objects:
        if o.name in keep:
            if o.type == "LIGHT":
                o.hide_render = keep[o.name]
            else:
                o.hide_render, o.visible_camera = keep[o.name]
    return out


def soft_shadow(shadow, strength=0.9, limit=0.34, blur=2.0):
    """The caught shadow as a faint, smooth, neutral stain (never darker than limit)."""
    s = ndimage.gaussian_filter(shadow, blur)
    s = np.clip(s - 0.07, 0.0, None) * strength
    return np.minimum(s, limit)


def contact_shadow(feet, everything, samples=24, scale=1.0, strength=0.24, floor_z=0.0):
    """Darkest right under the feet, with a faint wide halo from the whole figure."""
    near = shadow_pass(everything, floor_z, samples=samples, softness=36.0, only=feet)
    wide = shadow_pass(everything, floor_z, samples=samples, softness=60.0)
    near = np.clip(ndimage.gaussian_filter(near, 5.5 * scale) - 0.05, 0, None) * 0.85
    wide = np.clip(ndimage.gaussian_filter(wide, 9.0 * scale) - 0.13, 0, None) * 0.26
    return np.minimum(np.maximum(near, wide) + 0.4 * np.minimum(near, wide), strength)


def on_white(rgba, shadow=None, tone=(58, 56, 66)):
    """The render over pure white with the floor shadow between them, as uint8 RGB."""
    h, w = rgba.shape[:2]
    back = np.full((h, w, 3), 255.0, np.float32)
    if shadow is not None:
        back += (np.array(tone, np.float32) - 255.0) * shadow[..., None]
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    # paint never reaches pure white: a cutout would take such a spot (an eye light) for backdrop
    out = np.minimum(rgba[..., :3].astype(np.float32), 248.0) * a + back * (1 - a)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def project(points):
    """World points to picture pixels (x right, y down)."""
    sc = bpy.context.scene
    w, h = sc.render.resolution_x, sc.render.resolution_y
    out = []
    for p in points:
        co = world_to_camera_view(sc, sc.camera, Vector(p))
        out.append((co.x * w, (1 - co.y) * h))
    return out


def save_png(path, array):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "RGBA" if array.shape[2] == 4 else "RGB"
    Image.fromarray(array, mode).save(path, optimize=True, compress_level=9)


def clean_alpha(rgba, floor=3):
    """Drop invisible haze and its colour, so transparent pictures compress."""
    out = rgba.copy()
    out[out[..., 3] <= floor] = 0
    return out
