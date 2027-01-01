"""The commands: cutout, rig, overlay, animate, check, clips, and one per extra module.

An extra module (relief, living, scene, sheets, wardrobe) adds its own commands
with add_cli(subparsers) and set_defaults(run=function); a skill that does not
carry the module simply does not offer them.
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import export, matte, motion, rig as rigs
from .files import load_picture, load_rig
from .puppet import Puppet

EXTRAS = ("relief", "living", "scene", "sheets", "wardrobe")


# ------------------------------------------------------------------ helpers

def add_picture_options(parser):
    parser.add_argument("picture", help="a picture file, or a folder made by cutout")
    parser.add_argument("--bg", help="the backdrop colour if it is one flat colour, e.g. #ffffff or #ff00ff")
    parser.add_argument("--method", default="auto", choices=("auto", "studio", "drawn"),
                        help="drawn: flat art with soft glows; studio: renders and product shots (default: decide)")


def add_rig_options(parser):
    parser.add_argument("--rig", help="rig JSON (default: <picture>.rig.json or rig.json beside the picture)")
    parser.add_argument("--view", default="front", choices=rigs.VIEWS, help="used only when no rig exists yet")
    parser.add_argument("--facing", choices=rigs.FACINGS, help="used only when no rig exists yet")


def names(text):
    return [t.strip() for t in text.split(",") if t.strip()]


def point(text):
    values = [float(v) for v in names(text)]
    if len(values) != 2:
        raise argparse.ArgumentTypeError("a point is x,y in picture pixels")
    return tuple(values)


def clip_list(text):
    clips = list(motion.CLIPS) if text == "all" else names(text)
    unknown = [c for c in clips if c not in motion.CLIPS]
    if unknown or not clips:
        raise ValueError(f"unknown clip {', '.join(unknown)!r}; there are: {', '.join(motion.CLIPS)}")
    return clips


def open_puppet(args, shadows=True):
    picture = load_picture(args.picture, args.bg, args.method, shadows)
    warning = picture["report"].get("warning")
    if warning:
        print("warning:", warning)
    rig, path = load_rig(args.picture, picture["figure"], args.rig, args.view, args.facing)
    if path is None:
        print("note: no rig file found, using an automatic guess. Run `rig`, look at the overlay and correct it.")
    return picture, rig, Puppet(picture["figure"], rig, picture["shadow"])


def on_dark_and_checker(figure):
    h, w = figure.shape[:2]
    dark = matte.composite(figure, (38, 44, 66))
    yy, xx = np.mgrid[0:h, 0:w]
    cell = max(8, max(h, w) // 48)
    checker = np.where((((yy // cell) + (xx // cell)) % 2)[..., None], 205, 245).astype(np.float32)
    light = matte.composite(figure, np.repeat(checker, 3, axis=2))
    return Image.fromarray(np.concatenate([light, dark], axis=1 if h >= w else 0))


def patch_sheet(rgb, points, across=4, side=240, labels=None):
    """The picture close up around each point, each labelled with the option that would clear it."""
    rows = (len(points) + across - 1) // across
    sheet = Image.new("RGB", (across * (side + 8), rows * (side + 28)), (38, 44, 66))
    draw = ImageDraw.Draw(sheet)
    painting = Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8), "RGB")
    for i, (x, y) in enumerate(points):
        left, top = (i % across) * (side + 8), (i // across) * (side + 28)
        close = painting.crop((x - 30, y - 30, x + 30, y + 30)).resize((side, side), Image.BICUBIC)
        sheet.paste(close, (left, top))
        mid = side // 2
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):          # ticks that leave the spot itself bare
            draw.line((left + mid + 10 * ox, top + mid + 10 * oy, left + mid + 24 * ox, top + mid + 24 * oy),
                      fill=(0, 90, 255), width=3)
        draw.text((left + 6, top + side + 8), labels[i] if labels else f"--open {x},{y}", fill=(255, 255, 255))
    return sheet


# ------------------------------------------------------------------ commands

def run_cutout(args):
    picture = load_picture(args.picture, args.bg, args.method, not args.no_shadow, args.open, args.keep)
    out = Path(args.out or Path(args.picture).with_suffix("").name + "_cutout")
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(picture["figure"], "RGBA").save(out / "figure.png")
    for stale in ("shadow.png", "backdrop.png", "patches.png"):
        (out / stale).unlink(missing_ok=True)
    if picture["shadow"][..., 3].any():
        Image.fromarray(picture["shadow"], "RGBA").save(out / "shadow.png")
    if picture["backdrop"] is not None:
        Image.fromarray(np.clip(picture["backdrop"] + 0.5, 0, 255).astype(np.uint8), "RGB").save(out / "backdrop.png")
    on_dark_and_checker(picture["figure"]).save(out / "preview.png")
    (out / "report.json").write_text(json.dumps(picture["report"], indent=1) + "\n", encoding="utf-8")
    print(json.dumps(picture["report"], indent=1))
    print(f"wrote {out}/figure.png. LOOK at {out}/preview.png: nothing missing, no backdrop left in gaps.")
    if picture["backdrop"] is not None:
        say_leftovers(args, picture, out)
    return 0


def say_leftovers(args, picture, out, most=16):
    """Point at backdrop colour that may be left inside the figure."""
    rgb = matte.load_rgba(args.picture)[0]
    keyed, points = matte.leftovers(rgb, picture["backdrop"], picture["figure"],
                                    picture["report"]["backdrop_noise"])
    if not points:
        return
    more = f" (and {len(points) - most} smaller)" if len(points) > most else ""
    options = " ".join(f"--open {x},{y}" for x, y in points[:most])
    if keyed:
        print(f"backdrop colour is left inside the figure{more}. To clear it, cut again with: {options}")
    else:
        patch_sheet(rgb, points[:most]).save(out / "patches.png")
        print(f"{len(points)} patch(es) of backdrop colour are inside the figure. LOOK at {out}/patches.png: "
              f"for each one that is a gap, not paint, cut again with its --open{more}.")


def run_rig(args):
    picture = load_picture(args.picture, args.bg, args.method)
    figure = picture["figure"]
    rig = rigs.propose(figure, args.view, args.facing, trace_held=args.held)
    base = Path(args.picture)
    out = Path(args.out) if args.out else (base / "rig.json" if base.is_dir() else base.with_suffix(".rig.json"))
    if out.exists() and not args.force:
        print(f"{out} exists already; add --force to replace it", file=sys.stderr)
        return 1
    rigs.save(rig, out)
    view = out.with_name(out.stem.replace(".rig", "") + "_overlay.png")
    rigs.overlay(figure, rig, view)
    print(f"wrote {out}: parts {', '.join(p['name'] for p in rig['parts'])}; "
          f"{len(rig['eyes'])} eyes, {len(rig['glows'])} glows")
    if args.held:
        traced = [p["name"] for p in rig["parts"] if p.get("holds")]
        print(f"traced with what it holds: {', '.join(traced)}. Check that each outline takes the whole thing and "
              f"nothing else, and that nothing is held in both hands." if traced else
              "--held: no arm was traced; draw the outline by hand if one holds something (see rigging)")
    print(f"LOOK at {view}. It is a first guess: correct polygons, pivots and eyes in the JSON, "
          f"then run `overlay` again until every part is right.")
    return 0


def run_overlay(args):
    picture = load_picture(args.picture, args.bg, args.method)
    sheets = sys.modules.get(f"{__package__}.sheets")        # loaded by build_parser if this skill has it
    prop = sheets and sheets.listed_rig(args.picture, picture["figure"], args.rig)   # no head, no feet
    rig, path = prop or load_rig(args.picture, picture["figure"], args.rig, args.view, args.facing)
    crop = [float(v) for v in names(args.crop)] if args.crop else None
    if crop and len(crop) != 4:
        raise ValueError("--crop is x0,y0,x1,y1")
    base = Path(args.picture)
    # the name `rig` gave it (rig.json -> rig_overlay.png), so the file looked at is the one redrawn
    name = path.stem.replace(".rig", "") if path else base.with_suffix("").name
    folder = path.parent if path else (base if base.is_dir() else base.parent)
    out = Path(args.out) if args.out else folder / f"{name}_overlay{'_crop' if crop else ''}.png"
    rigs.overlay(picture["figure"], rig, out, crop=crop, grid=not args.no_grid)
    print(f"wrote {out}")
    return 0


def run_animate(args):
    if args.scale <= 0 or any(v is not None and v <= 0 for v in (args.fps, args.frames)):
        raise ValueError("--scale, --fps and --frames must be above zero")
    clips = clip_list(args.clips)
    formats = names(args.format)
    unknown = [f for f in formats if f not in export.WRITERS and f != "frames"]
    if unknown:
        raise ValueError(f"unknown format {', '.join(unknown)}; there are: {', '.join(export.WRITERS)}, frames")
    picture, rig, pup = open_puppet(args, args.shadow != "none")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    field = picture["backdrop"]
    if args.background == "none":
        background = None
    elif args.background == "auto":
        background = field
    else:
        background = matte.parse_colour(args.background)
    shadow = {"auto": "auto", "soft": "soft", "none": False}[args.shadow]
    for clip in clips:
        frames = args.frames
        if args.fps and not frames:                       # keep the clip's length in seconds
            spec = motion.CLIPS[clip]
            frames = 1 if spec.frames == 1 else max(2, round(spec.frames / spec.fps * args.fps))
        animation = pup.animate(clip, frames=frames, scale=args.scale, glow=not args.no_glow,
                                sparkles=not args.no_sparkles, particles=not args.no_particles, shadow=shadow)
        if args.fps:
            animation.fps = args.fps
        for note in animation.extra.get("notes", ()):
            print("note:", note)
        written = []
        for name in formats:
            if name == "frames":
                export.save_frames(out / "frames", animation)
                written.append(str(out / "frames"))
                continue
            writer, suffix = export.WRITERS[name]
            target = out / f"{clip}{suffix}"
            if name == "sheet":
                writer(target, animation)
            else:
                writer(target, animation, background)
            written.append(str(target))
        print(f"{clip}: {len(animation.frames)} frames at {animation.fps} fps, "
              f"{animation.size[0]}x{animation.size[1]} -> {', '.join(written)}")
    return 0


def holes_behind_items(pup):
    """Where a held item was lifted off and nothing fills the body behind it.

    Returns [(part name, pixel count, (x, y) in the picture, mask)]. A pixel counts
    when the item covered it, nothing is left there, and there is body on at least
    three of its four sides.
    """
    solid = pup.base[..., 3] > 128
    reach = max(4, int(0.06 * pup.H))
    around = np.zeros(solid.shape, np.uint8)
    for axis in (0, 1):
        for origin in (-(reach // 2), (reach - 1) // 2):
            around += ndimage.maximum_filter1d(solid.astype(np.uint8), size=reach, axis=axis,
                                               origin=origin, mode="constant")
    found = []
    for name, layer, (ox, oy) in pup.cut:
        item = np.zeros(solid.shape, bool)
        item[oy:oy + layer.shape[0], ox:ox + layer.shape[1]] = layer[..., 3] > 128
        px, py = pup.parts[name]["pivot"]              # at the grip hand and item turn together
        yy, xx = np.ogrid[:solid.shape[0], :solid.shape[1]]
        away = (xx - px) ** 2 + (yy - py) ** 2 > (0.09 * pup.H) ** 2
        hole = ndimage.binary_opening(item & ~solid & (around >= 3) & away)
        if hole.sum() > max(20, 0.0008 * (pup.figure[..., 3] > 128).sum()):
            ys, xs = np.nonzero(hole)
            where = (int(np.median(xs)) + pup.offset[0], int(np.median(ys)) + pup.offset[1])
            found.append((name, int(hole.sum()), where, hole))
    return found


def check_clip(pup, clip):
    """Faults a viewer would notice in one clip."""
    pup = pup.for_clip(clip)
    pad = pup.pad_for([clip])
    warnings, frames = [], []
    for i, t in enumerate(motion.times(clip)):
        frame = pup.render(motion.pose(clip, t, pup.rig), t, pad, particles=False, shadow=False, glow=False)
        frames.append(frame)
        alpha = frame[..., 3]
        if max(alpha[0].max(), alpha[-1].max(), alpha[:, 0].max(), alpha[:, -1].max()) > 0.5 and not warnings:
            warnings.append(f"frame {i}: the figure reaches the edge of the canvas and is cut off")
    moved = max(float(np.abs(f - frames[0]).mean()) for f in frames)
    if len(frames) > 1 and moved < 1e-4:
        warnings.append("nothing moves: this clip needs parts the rig does not have")
    if motion.CLIPS[clip].loop and len(frames) > 3:
        steps = [float(np.abs(a - b).mean()) for a, b in zip(frames, frames[1:])]
        seam = float(np.abs(frames[-1] - frames[0]).mean())
        if seam > 3 * max(np.percentile(steps, 90), 1e-5):
            warnings.append("the loop jumps between its last and first frame")
    return warnings


def run_check(args):
    picture, rig, pup = open_puppet(args)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"picture": str(args.picture), "cutout": picture["report"], "clips": {}}
    (out / "holes.png").unlink(missing_ok=True)             # an earlier figure's, it would be read as this one's
    problems = []
    figure, rest = picture["figure"].astype(int), pup.rest().astype(int)
    faint = matte.ALPHA_FLOOR * 255                          # this faint and less is cleared on purpose
    seen = (figure[..., 3] > faint) | (rest[..., 3] > faint)
    difference = np.abs(figure - rest)[seen]
    report["rest_max_difference"] = int(difference.max()) if difference.size else 0
    if report["rest_max_difference"] > 2:
        problems.append(f"the rest frame differs from the painting (up to {report['rest_max_difference']} of 255)")
    if picture["report"].get("mean_error", 0) > 3:
        problems.append(f"the cutout does not rebuild the picture (mean error {picture['report']['mean_error']})")
    if not pup.rig["eyes"]:
        problems.append("no eyes in the rig: the character cannot blink (fine for things without eyes)")
    marked = matte.composite(pup.base, (38, 44, 66))
    holes = holes_behind_items(pup)
    for name, size, where, mask in holes:
        fix = ("Trace the item more tightly, or remove this part so that it bends with its arm."
               if pup.parts[name]["role"] == "item" else
               'Trace it more tightly, or take "cut" off this part so that it bends with the body.')
        problems.append(f"{name}: lifting it leaves a {size} px hole in the body near x {where[0]}, "
                        f"y {where[1]}. {fix}")
        marked[mask] = (255, 0, 255)
    if holes:
        Image.fromarray(marked).save(out / "holes.png")
    for clip in clip_list(args.clips):
        report["clips"][clip] = check_clip(pup, clip)
        problems += [f"{clip}: {w}" for w in report["clips"][clip]]
    on_dark_and_checker(picture["figure"]).save(out / "cutout.png")
    report["problems"] = problems
    (out / "check.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    rigs.overlay(picture["figure"], rig, out / "overlay.png")
    for line in problems:
        print("problem:", line)
    print(f"{len(problems)} problem(s). Report in {out}/check.json. Numbers do not judge the look: "
          f"watch the animation too.")
    return 1 if problems and args.strict else 0


def run_clips(args):
    for name, spec in motion.CLIPS.items():
        print(f"{name:10} {spec.frames:3} frames {spec.fps:3} fps  {'loop' if spec.loop else 'once'}  {spec.does}")
    return 0


# ------------------------------------------------------------------ parser

def build_parser():
    parser = argparse.ArgumentParser(prog="chibi.py", description="Make a painted chibi move without repainting it.")
    sub = parser.add_subparsers(dest="command", metavar="command")

    p = sub.add_parser("cutout", help="take the picture off its backdrop (figure, shadow, backdrop)")
    add_picture_options(p)
    p.add_argument("-o", "--out", help="folder to write (default: <name>_cutout)")
    p.add_argument("--no-shadow", action="store_true", help="drop the floor shadow")
    p.add_argument("--open", type=point, action="append", default=[], metavar="X,Y",
                   help="make the backdrop patch at this point transparent (repeatable)")
    p.add_argument("--keep", type=point, action="append", default=[], metavar="X,Y",
                   help="keep the pale paint at this point that was taken for backdrop (repeatable)")
    p.set_defaults(run=run_cutout)

    p = sub.add_parser("rig", help="guess a rig from the silhouette and draw it")
    add_picture_options(p)
    p.add_argument("--view", default="front", choices=rigs.VIEWS)
    p.add_argument("--facing", choices=rigs.FACINGS)
    p.add_argument("-o", "--out", help="rig file (default: <picture>.rig.json)")
    p.add_argument("--force", action="store_true", help="replace an existing rig")
    p.add_argument("--held", action="store_true", help="also trace a thing held in ONE hand (a sword, a staff) with "
                   "its arm, so that they swing as one; a guess: look at the overlay")
    p.set_defaults(run=run_rig)

    p = sub.add_parser("overlay", help="draw the rig on the picture, to check or correct it")
    add_picture_options(p)
    add_rig_options(p)
    p.add_argument("-o", "--out")
    p.add_argument("--crop", help="x0,y0,x1,y1 in picture pixels: zoom in")
    p.add_argument("--no-grid", action="store_true")
    p.set_defaults(run=run_overlay)

    p = sub.add_parser("animate", help="render clips to GIF, WebP, APNG, MP4, sprite sheet or frames")
    add_picture_options(p)
    add_rig_options(p)
    p.add_argument("--clips", default="idle", help="comma separated, or all (see the clips command)")
    p.add_argument("-o", "--out", default="anim")
    p.add_argument("--format", default="webp,sheet", help="webp, gif, apng, mp4, sheet, frames (comma separated)")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--fps", type=int, help="smoother or choppier; the clip keeps its length")
    p.add_argument("--frames", type=int, help="number of frames per clip")
    p.add_argument("--background", default="auto",
                   help="auto: the picture's own backdrop; none: transparent; or a colour (sheets are always transparent)")
    p.add_argument("--shadow", default="auto", choices=("auto", "soft", "none"),
                   help="auto: the picture's own floor shadow; soft: a drawn ellipse")
    p.add_argument("--no-glow", action="store_true")
    p.add_argument("--no-sparkles", action="store_true")
    p.add_argument("--no-particles", action="store_true")
    p.set_defaults(run=run_animate)

    p = sub.add_parser("check", help="measure the cutout and the clips for faults")
    add_picture_options(p)
    add_rig_options(p)
    p.add_argument("--clips", default="idle,walk")
    p.add_argument("-o", "--out", default="check")
    p.add_argument("--strict", action="store_true", help="exit 1 when there are problems")
    p.set_defaults(run=run_check)

    p = sub.add_parser("clips", help="list the clips")
    p.set_defaults(run=run_clips)

    for name in EXTRAS:
        try:
            module = importlib.import_module(f".{name}", __package__)
        except ModuleNotFoundError as error:
            if error.name != f"{__package__}.{name}":
                raise
            continue
        module.add_cli(sub)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "run", None):
        parser.print_help()
        return 0
    try:
        return args.run(args) or 0
    except (ValueError, OSError, RuntimeError) as error:     # RigError is a ValueError
        print(f"error: {error}", file=sys.stderr)
        return 2
