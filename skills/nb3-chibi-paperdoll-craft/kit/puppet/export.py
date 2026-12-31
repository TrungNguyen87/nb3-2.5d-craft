"""Writing animations out: sprite sheet, GIF, WebP, APNG, MP4.

PNG sheets, WebP and APNG keep the exact colours and soft edges. GIF is limited
to 256 colours and 1-bit transparency, so give it a background.
"""

import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from . import matte


def backdrop_for(animation, field):
    """The backdrop (a colour or the picture's own studio gradient) behind the frames."""
    w, h = animation.size
    if field is None or isinstance(field, (str, tuple, list)) or np.ndim(field) == 1:
        return np.broadcast_to(matte.parse_colour(field if field is not None else "#ffffff"), (h, w, 3))
    ox, oy = animation.origin
    ys = np.clip(np.floor(oy + (np.arange(h) + 0.5) / animation.scale).astype(int), 0, field.shape[0] - 1)
    xs = np.clip(np.floor(ox + (np.arange(w) + 0.5) / animation.scale).astype(int), 0, field.shape[1] - 1)
    return field[ys[:, None], xs[None, :]]


def flatten(animation, background):
    """RGB frames over a background."""
    back = backdrop_for(animation, background)
    return [Image.fromarray(matte.composite(f, back), "RGB") for f in animation.frames]


def _duration(animation):
    return max(20, int(round(1000.0 / animation.fps)))


def save_gif(path, animation, background=None):
    """One shared palette for all frames, so still areas do not shimmer."""
    d = _duration(animation)
    if background is not None:
        rgb = flatten(animation, background)
        mosaic = Image.new("RGB", (rgb[0].width, rgb[0].height * min(8, len(rgb))))
        picks = np.linspace(0, len(rgb) - 1, min(8, len(rgb))).astype(int)
        for i, k in enumerate(picks):
            mosaic.paste(rgb[k], (0, i * rgb[0].height))
        palette = mosaic.quantize(colors=255, method=Image.Quantize.MEDIANCUT, kmeans=2)
        frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in rgb]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=d, loop=0, optimize=False, disposal=1)
        return
    stack = np.concatenate([animation.frames[k] for k in
                            np.linspace(0, len(animation.frames) - 1, min(8, len(animation.frames))).astype(int)])
    palette = Image.fromarray(stack[..., :3], "RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT, kmeans=2)
    frames = []
    for f in animation.frames:
        p = Image.fromarray(f[..., :3], "RGB").quantize(palette=palette, dither=Image.Dither.NONE)
        index = np.array(p)
        index[f[..., 3] < 128] = 255
        q = Image.fromarray(index, "P")
        q.putpalette(p.getpalette()[:255 * 3] + [255, 0, 255])
        frames.append(q)
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=d, loop=0, transparency=255, disposal=2,
                   optimize=False)


def save_webp(path, animation, background=None, lossless=True):
    frames = flatten(animation, background) if background is not None else \
        [Image.fromarray(f, "RGBA") for f in animation.frames]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=_duration(animation), loop=0,
                   lossless=lossless, quality=50 if lossless else 92,      # lossless: effort, not looks
                   method=2 if lossless else 4)


def save_apng(path, animation, background=None):
    frames = flatten(animation, background) if background is not None else \
        [Image.fromarray(f, "RGBA") for f in animation.frames]
    frames[0].save(path, format="PNG", save_all=True, append_images=frames[1:], duration=_duration(animation),
                   loop=0, disposal=1, blend=0)


def save_mp4(path, animation, background=None, repeat=None):
    """Needs ffmpeg. Video has no transparency, so there is always a background. A video does not loop
    by itself, so a clip that does is written over and over, to last three seconds or more."""
    tool = shutil.which("ffmpeg")
    if not tool:
        raise RuntimeError("ffmpeg is not installed: export gif, webp or apng instead")
    frames = flatten(animation, background if background is not None else "#ffffff")
    w, h = frames[0].width // 2 * 2, frames[0].height // 2 * 2
    if repeat is None:
        repeat = math.ceil(3.0 * animation.fps / len(frames)) if animation.loop else 1
    process = subprocess.Popen(
        [tool, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
         "-r", str(animation.fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(path)],
        stdin=subprocess.PIPE)
    try:
        with process.stdin:                   # closed even when ffmpeg gave up
            for _ in range(max(1, repeat)):
                for frame in frames:
                    process.stdin.write(np.asarray(frame)[:h, :w].tobytes())
    except BrokenPipeError:
        pass                                  # the exit code below says that it gave up
    if process.wait():
        raise RuntimeError(f"ffmpeg could not write {path}: see its message above")


def save_sheet(path, animation, columns=None):
    """Frames in a grid plus a JSON file that a game can read."""
    n = len(animation.frames)
    w, h = animation.size
    columns = columns or int(math.ceil(math.sqrt(n * h / max(w, 1))))
    columns = max(1, min(columns, n))
    rows = int(math.ceil(n / columns))
    sheet = Image.new("RGBA", (columns * w, rows * h), (0, 0, 0, 0))
    cells = []
    for i, f in enumerate(animation.frames):
        x, y = (i % columns) * w, (i // columns) * h
        sheet.paste(Image.fromarray(f, "RGBA"), (x, y))
        cells.append([x, y])
    sheet.save(path)
    meta = {"image": Path(path).name, "clip": animation.clip, "frame_width": w, "frame_height": h,
            "frames": cells, "fps": animation.fps, "loop": animation.loop,
            "anchor": [animation.anchor[0], animation.anchor[1]], "scale": animation.scale}
    Path(path).with_suffix(".json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta


def save_frames(folder, animation):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{animation.clip}_[0-9][0-9][0-9].png"):   # a shorter clip than last time
        old.unlink()
    for i, f in enumerate(animation.frames):
        Image.fromarray(f, "RGBA").save(folder / f"{animation.clip}_{i:03d}.png")


WRITERS = {"sheet": (save_sheet, ".png"), "gif": (save_gif, ".gif"), "webp": (save_webp, ".webp"),
           "apng": (save_apng, ".apng"), "mp4": (save_mp4, ".mp4")}
