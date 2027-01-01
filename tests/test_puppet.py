"""The core puppet kit, tried on a small painted chibi that these tests draw themselves.

A chibi with a held stick, two eyes, a glowing crystal and a soft floor shadow on
flat white. The checks are the promises the kit makes: the cutout rebuilds the
picture, the rest frame is the cutout, the clips move it without tearing it or
leaving the canvas, every format opens, every core command runs. Held things are tried
on figures of their own. The last three classes hold one test for each fault once found in the core.
"""

import contextlib
import dataclasses
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy import ndimage
except ImportError as error:                    # the other tests of this repository need no libraries
    raise unittest.SkipTest(f"{error.name} is not installed")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "kit"))

from puppet import cli, effects, export, files, matte, motion, relief, rig as rigs, warp     # noqa: E402
from puppet.puppet import Animation, Puppet                        # noqa: E402

WIDTH, HEIGHT = 360, 420
EYES = ((140, 205), (200, 205))


# ------------------------------------------------------------------ the painting and its rig

def paint(stick=True):
    """(RGB picture: the chibi and its floor shadow on white, alpha of the painted chibi)."""
    s = 4                                                     # drawn large and shrunk, for soft edges
    big = Image.new("RGBA", (WIDTH * s, HEIGHT * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    ink, skin, sleeve = (70, 40, 35, 255), (250, 212, 182, 255), (84, 122, 200, 255)

    def oval(cx, cy, rx, ry, fill, edge=ink):
        draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill, edge, 3 * s)

    def shape(points, fill, width=3):
        points = [(x * s, y * s) for x, y in points]
        draw.polygon(points, fill)
        draw.line(points + points[:2], ink, width * s, joint="curve")

    for x in (146, 194):
        oval(x, 356, 19, 11, (110, 70, 45, 255))                                   # feet
    shape([(132, 252), (208, 252), (226, 350), (114, 350)], (62, 96, 176, 255))    # robe
    shape([(132, 258), (108, 312), (124, 320), (146, 272)], sleeve)
    oval(115, 318, 10, 10, skin)
    shape([(206, 260), (264, 284), (256, 300), (196, 278)], sleeve)
    oval(170, 188, 76, 72, skin)                                                   # head
    for x, y in EYES:
        oval(x, y, 10, 14, (45, 30, 40, 255), None)
        oval(x + 3, y - 6, 3, 4, (255, 255, 255, 255), None)
    draw.arc([158 * s, 222 * s, 182 * s, 240 * s], 20, 160, ink, 3 * s)
    shape([(100, 140), (178, 36), (240, 140)], (196, 56, 60, 255))                 # hat
    oval(170, 142, 94, 18, (170, 40, 50, 255))
    if stick:
        shape([(280, 176), (288, 178), (266, 346), (258, 344)], (140, 92, 50, 255), 2)     # stick
        oval(268, 292, 11, 11, skin)                                               # the hand on it
        oval(286, 164, 15, 17, (255, 164, 30, 255), (150, 70, 10, 255))            # crystal
        oval(283, 160, 6, 7, (255, 236, 140, 255), None)

    small = big.resize((WIDTH, HEIGHT), Image.BOX)
    art = np.asarray(small, np.float32)
    floor = Image.new("L", (WIDTH, HEIGHT), 0)
    ImageDraw.Draw(floor).ellipse((92, 354, 250, 378), fill=255)
    back = 255.0 * (1 - 0.2 * ndimage.gaussian_filter(np.asarray(floor, np.float32) / 255.0, 5)[..., None])
    alpha = art[..., 3:] / 255.0
    picture = np.clip(art[..., :3] * alpha + back * (1 - alpha) + 0.5, 0, 255).astype(np.uint8)
    return picture, np.asarray(small)[..., 3]


def bare_head():
    """A chibi with a big bare head of hair, catch-lit eyes and a long blade out to one side."""
    s = 4
    big = Image.new("RGBA", (WIDTH * s, HEIGHT * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    ink, skin = (70, 40, 35, 255), (250, 212, 182, 255)

    def oval(cx, cy, rx, ry, fill, edge=ink):
        draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill, edge, 3 * s)

    def shape(points, fill):
        points = [(x * s, y * s) for x, y in points]
        draw.polygon(points, fill)
        draw.line(points + points[:2], ink, 3 * s, joint="curve")

    for x in (146, 194):
        oval(x, 356, 19, 11, (110, 70, 45, 255))
    shape([(132, 252), (208, 252), (226, 350), (114, 350)], (62, 96, 176, 255))
    oval(170, 165, 92, 90, (110, 70, 40, 255))                                     # hair
    oval(170, 188, 76, 70, skin)                                                   # face
    for x, y in EYES:
        oval(x, y, 11, 14, (45, 30, 40, 255), None)
        oval(x + 3, y - 5, 4, 5, (255, 255, 255, 255), None)
    shape([(268, 300), (330, 90), (346, 96), (284, 306)], (180, 186, 200, 255))    # blade
    shape([(206, 260), (264, 284), (256, 300), (196, 278)], (84, 122, 200, 255))
    oval(268, 292, 11, 11, skin)
    art = np.asarray(big.resize((WIDTH, HEIGHT), Image.BOX), np.float32)
    alpha = art[..., 3:] / 255.0
    return np.clip(art[..., :3] * alpha + 255.0 * (1 - alpha) + 0.5, 0, 255).astype(np.uint8)


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def chibi_rig():
    parts = [
        {"name": "body", "pivot": [170, 345]},
        {"name": "head", "pivot": [170, 254], "polygon": box(90, 140, 250, 262)},
        {"name": "hat", "pivot": [170, 135],
         "polygon": [[72, 160], [72, 125], [150, 45], [180, 28], [250, 125], [268, 160]]},
        {"name": "arm_left", "side": "left", "pivot": [138, 265],
         "polygon": [[128, 255], [150, 268], [128, 332], [100, 330], [102, 306]]},
        {"name": "arm_right", "side": "right", "pivot": [204, 268],
         "polygon": [[202, 256], [278, 282], [272, 304], [196, 282]]},
        {"name": "stick", "role": "item", "side": "right", "pivot": [268, 292],
         "polygon": [[266, 144], [306, 144], [306, 184], [292, 188], [282, 280], [282, 306], [270, 350],
                     [254, 348], [256, 306], [254, 280], [266, 278], [276, 184], [266, 180]]},
        {"name": "foot_left", "side": "left", "pivot": [146, 350], "polygon": box(124, 350, 170, 370)},
        {"name": "foot_right", "side": "right", "pivot": [194, 350], "polygon": box(170, 350, 216, 370)}]
    return {"size": [WIDTH, HEIGHT], "anchor": [170, 367], "height": 331, "parts": parts,
            "eyes": [{"center": list(c), "radius": [10, 14]} for c in EYES],
            "glows": [{"center": [286, 164], "radius": 15, "color": "#ffa41e"}]}


def setUpModule():
    global PICTURE, TRUTH, CUT, PUPPET
    PICTURE, TRUTH = paint()
    CUT = matte.separate(PICTURE)
    PUPPET = Puppet(CUT["figure"], chibi_rig(), CUT["shadow"])


# ------------------------------------------------------------------ measuring

def bare_frames(clip, pup=None, step=1):
    """Every frame (or every step-th) of a clip on the padded canvas: no glow, stars or floor shadow."""
    pup = pup or PUPPET
    pad = pup.pad_for([clip])
    return [matte.straight(pup.render(motion.pose(clip, t, pup.rig), t, pad,
                                      glow=False, particles=False, shadow=False))
            for t in motion.times(clip)[::step]]


def pieces(frame, shave=0):
    """How many separate pieces the figure is in, after shaving `shave` pixels off every outline."""
    solid = frame[..., 3] > 128
    if shave:
        solid = ndimage.binary_erosion(solid, iterations=shave)
    labels, _ = ndimage.label(solid, structure=np.ones((3, 3)))
    return int((np.bincount(labels.ravel())[1:] > 30).sum())


def rest_difference(pup, figure):
    """The largest difference between the rest frame and the cutout, over visible pixels."""
    rest = pup.rest().astype(int)
    seen = (figure[..., 3] > 0) | (rest[..., 3] > 0)
    return int(np.abs(rest - figure.astype(int))[seen].max())


def pixels(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGBA"))


def opened(path):
    """Every frame of an animated file as RGBA arrays, and the total duration in ms."""
    frames, total = [], 0
    with Image.open(path) as image:
        for i in range(getattr(image, "n_frames", 1)):
            image.seek(i)
            frames.append(np.array(image.convert("RGBA")))
            total += image.info.get("duration", 0)
    return frames, total


# ------------------------------------------------------------------ the cutout

class Cutout(unittest.TestCase):
    def test_it_rebuilds_the_picture(self):
        rebuilt = matte.compose(CUT["figure"], CUT["shadow"], CUT["backdrop"])
        difference = np.abs(rebuilt.astype(int) - PICTURE)
        self.assertLessEqual(int(difference.max()), 6)
        self.assertLess(float(difference.mean()), 0.5)

    def test_figure_and_floor_shadow_come_apart(self):
        alpha, painted = CUT["figure"][..., 3] > 128, TRUTH > 128
        self.assertGreater((alpha & painted).sum() / (alpha | painted).sum(), 0.98)
        self.assertEqual(int(CUT["figure"][372:, :, 3].max()), 0, "floor shadow stuck to the figure")
        self.assertGreater(int(CUT["shadow"][370:, :, 3].max()), 20, "no floor shadow layer")

    def test_white_paint_inside_paint_stays(self):
        for x, y in EYES:
            self.assertGreaterEqual(int(CUT["figure"][y - 6, x + 3, 3]), 250, "eye highlight see-through")


# ------------------------------------------------------------------ rest, idle, blink

class Still(unittest.TestCase):
    def test_rest_frame_is_the_cutout(self):
        self.assertLessEqual(rest_difference(PUPPET, CUT["figure"]), 2)

    def test_rest_clip_on_the_backdrop_is_the_painting(self):
        animation = PUPPET.animate("rest")
        x, y = (int(round(float(v))) for v in animation.origin)
        h, w = animation.frames[0].shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(WIDTH, x + w), min(HEIGHT, y + h)
        frame = animation.frames[0][y0 - y:y1 - y, x0 - x:x1 - x]
        shown = matte.composite(frame, CUT["backdrop"][y0:y1, x0:x1])
        self.assertLessEqual(int(np.abs(shown.astype(int) - PICTURE[y0:y1, x0:x1]).max()), 6)

    def test_rest_frame_with_a_part_set_behind(self):
        rig = chibi_rig()
        next(p for p in rig["parts"] if p["name"] == "foot_left").update(cut=True, z=-1)
        self.assertLessEqual(rest_difference(Puppet(CUT["figure"], rig, CUT["shadow"]), CUT["figure"]), 2)

    def test_idle_moves(self):
        frames = PUPPET.animate("idle", shadow=False, glow=False).frames
        self.assertEqual(len(frames), motion.CLIPS["idle"].frames)
        moved = max(float(np.abs(f.astype(int) - frames[0]).mean()) for f in frames)
        self.assertGreater(moved, 0.3)
        self.assertGreater(len({f.tobytes() for f in frames}), 12, "idle is nearly a still")

    def test_blink_changes_only_the_eyes(self):
        def draw(openness):
            pose = motion.pose("rest", 0.0, PUPPET.rig)
            pose.eyes = openness
            return matte.straight(PUPPET.render(pose, 0.0, (0, 0, 0, 0), shadow=False)).astype(int)
        changed = np.abs(draw(0.0) - draw(1.0)).max(axis=2) > 8
        yy, xx = np.nonzero(changed)
        near = np.full(len(xx), np.inf)
        for eye in PUPPET.rig["eyes"]:
            (cx, cy), (rx, ry) = eye["center"], eye["radius"]
            off = np.hypot((xx + 0.5 - cx) / rx, (yy + 0.5 - cy) / ry)
            self.assertGreater(int((off <= 1).sum()), 100, "an eye did not shut")
            near = np.minimum(near, off)
        self.assertLessEqual(float(near.max()), 1.5, "the blink painted outside the eyes")


# ------------------------------------------------------------------ walk, hop, cast

class Moving(unittest.TestCase):
    def test_clips_stay_whole_and_on_the_canvas(self):
        painted = int((PUPPET.rest()[..., 3] > 128).sum())
        for clip in ("walk", "hop", "cast"):
            with self.subTest(clip=clip):
                frames = bare_frames(clip)
                self.assertGreater(max(float(np.abs(f.astype(int) - frames[0]).mean()) for f in frames), 0.3)
                for i, frame in enumerate(frames):
                    alpha = frame[..., 3]
                    edge = max(alpha[0].max(), alpha[-1].max(), alpha[:, 0].max(), alpha[:, -1].max())
                    self.assertEqual(int(edge), 0, f"frame {i} is cut off at the canvas edge")
                    self.assertEqual(pieces(frame), 1, f"frame {i}: something came loose")
                    self.assertAlmostEqual((alpha > 128).sum() / painted, 1.0, delta=0.1,
                                           msg=f"frame {i}: paint lost or doubled")
                self.assertEqual(cli.check_clip(PUPPET, clip), [])

    def test_one_shot_clips_start_and_end_at_rest(self):
        for clip in ("hop", "cast"):
            with self.subTest(clip=clip):
                frames = bare_frames(clip)
                np.testing.assert_array_equal(frames[0], frames[-1])

    def test_the_hand_does_not_part_from_the_arm(self):
        whole = pieces(PUPPET.rest(), shave=4)
        for clip in ("walk", "hop", "cast", "cheer"):
            with self.subTest(clip=clip):
                self.assertEqual(max(pieces(f, shave=4) for f in bare_frames(clip)), whole)


# ------------------------------------------------------------------ export formats

class Formats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.walk = PUPPET.animate("walk")            # 12 frames, no two alike
        cls.count = motion.CLIPS["walk"].frames

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def check(self, path, transparent):
        frames, total = opened(path)
        self.assertEqual(len(frames), self.count)
        self.assertAlmostEqual(total, self.count * 1000 / self.walk.fps, delta=10 * self.count)
        self.assertEqual(frames[0].shape[1::-1], self.walk.size)
        self.assertEqual(int(frames[0][0, 0, 3]), 0 if transparent else 255)
        return frames

    def test_webp_and_apng_keep_every_pixel(self):
        for name in ("webp", "apng"):
            with self.subTest(format=name):
                writer, suffix = export.WRITERS[name]
                writer(self.folder / f"clear{suffix}", self.walk)
                for got, want in zip(self.check(self.folder / f"clear{suffix}", True), self.walk.frames):
                    np.testing.assert_array_equal(got[..., 3], want[..., 3])
                    np.testing.assert_array_equal(got[want[..., 3] > 0], want[want[..., 3] > 0])
                writer(self.folder / f"backed{suffix}", self.walk, CUT["backdrop"])
                flat = export.flatten(self.walk, CUT["backdrop"])
                for got, want in zip(self.check(self.folder / f"backed{suffix}", False), flat):
                    np.testing.assert_array_equal(got[..., :3], np.asarray(want))

    def test_gif_with_and_without_a_background(self):
        export.save_gif(self.folder / "clear.gif", self.walk)
        export.save_gif(self.folder / "backed.gif", self.walk, CUT["backdrop"])
        for got, want in zip(self.check(self.folder / "clear.gif", True), self.walk.frames):
            np.testing.assert_array_equal(got[..., 3] > 127, want[..., 3] >= 128)
        flat = export.flatten(self.walk, CUT["backdrop"])
        for got, want in zip(self.check(self.folder / "backed.gif", False), flat):
            self.assertLess(float(np.abs(got[..., :3].astype(int) - np.asarray(want)).mean()), 4.0)

    def test_sheet_with_its_json(self):
        export.save_sheet(self.folder / "walk.png", self.walk)
        meta = json.loads((self.folder / "walk.json").read_text(encoding="utf-8"))
        sheet = pixels(self.folder / meta["image"])
        w, h = meta["frame_width"], meta["frame_height"]
        self.assertEqual(len(meta["frames"]), self.count)
        self.assertEqual((meta["clip"], meta["loop"]), ("walk", True))
        for (x, y), want in zip(meta["frames"], self.walk.frames):
            np.testing.assert_array_equal(sheet[y:y + h, x:x + w], want)

    def test_frames_folder(self):
        export.save_frames(self.folder / "frames", self.walk)
        files = sorted((self.folder / "frames").glob("walk_*.png"))
        self.assertEqual(len(files), self.count)
        for path, want in zip(files, self.walk.frames):
            np.testing.assert_array_equal(pixels(path), want)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is not installed")
    def test_mp4(self):
        def written(**how):
            export.save_mp4(self.folder / "walk.mp4", self.walk, CUT["backdrop"], **how)
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                 "stream=nb_read_frames", "-of", "csv=p=0", str(self.folder / "walk.mp4")],
                capture_output=True, text=True, check=True)
            return int(probe.stdout.strip().strip(","))
        self.assertEqual(written(repeat=1), self.count)
        frames = written()                        # a walk is under a second long: played again and again
        self.assertEqual(frames % self.count, 0)
        self.assertGreaterEqual(frames / self.walk.fps, 3.0)


# ------------------------------------------------------------------ the overlay

class Overlay(unittest.TestCase):
    """Parts are traced by reading the numbered grid, so it has to show inside them and on any paint."""

    def test_the_grid_shows_inside_a_part_and_over_dark_paint(self):
        black = np.zeros((300, 400, 4), np.uint8)
        black[..., 3] = 255                                   # the hardest paint to read black lines on
        part = {"name": "head", "pivot": [200, 150], "polygon": box(0, 0, 400, 300)}
        rig = rigs.validate({"size": [400, 300], "parts": [part]})
        crop = (103, 53, 243, 153)                            # wholly inside the part
        on, off = (np.asarray(rigs.overlay(black, rig, crop=crop, grid=g), int)[..., :3] for g in (True, False))
        drawn, k = np.abs(on - off).max(axis=2), on.shape[1] / 140
        for x in range(110, 241, 10):
            at = int((x - 103) * k)
            self.assertGreater(np.median(drawn[100:, at - 1:at + 3].max(axis=1)), 30, f"no line at x {x}")
            self.assertGreater(on[2:14, at + 2:at + 20].min(axis=2).max(), 150, f"the number {x} does not show")
        for y in range(60, 151, 10):
            at = int((y - 53) * k)
            self.assertGreater(np.median(drawn[at - 1:at + 3, 100:].max(axis=0)), 30, f"no line at y {y}")

    def test_every_grid_number_is_whole_and_none_lies_on_another(self):
        blank = np.zeros((300, 400, 4), np.uint8)
        rig = rigs.validate({"size": [400, 300]})
        real, tags = ImageDraw.ImageDraw.text, []

        def text(draw, where, words, *args, **kwargs):
            if words.isdigit():
                tags.append(draw.textbbox(where, words, stroke_width=kwargs.get("stroke_width", 0)))
            return real(draw, where, words, *args, **kwargs)

        # the whole picture; a crop on the grid's own steps; one off them, ending just past a line
        for crop in (None, (100, 50, 240, 150), (103, 53, 241, 153)):
            tags.clear()
            with mock.patch.object(ImageDraw.ImageDraw, "text", text):
                width, height = rigs.overlay(blank, rig, crop=crop).size
            self.assertGreater(len(tags), 10, f"crop {crop}: hardly any numbers")
            for i, (a, b, c, d) in enumerate(tags):
                self.assertTrue(a >= 0 and b >= 0 and c <= width and d <= height,
                                f"crop {crop}: a number is cut by the edge and would read wrong")
                for e, f, g, h in tags[i + 1:]:
                    self.assertFalse(a < g and e < c and b < h and f < d, f"crop {crop}: two numbers on one spot")


# ------------------------------------------------------------------ the commands

class Commands(unittest.TestCase):
    NAME = "my chibí.png"                                # a space and a non-ASCII letter

    @classmethod
    def setUpClass(cls):
        cls.before = os.getcwd()
        cls.folder = Path(tempfile.mkdtemp(prefix="puppet tests "))
        os.chdir(cls.folder)                             # the commands write their defaults here
        Image.fromarray(PICTURE).save(cls.NAME)
        Path("hand.json").write_text(json.dumps(chibi_rig()), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls.before)
        shutil.rmtree(cls.folder, ignore_errors=True)

    def run_command(self, *words):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = cli.main(list(words))
        self.assertEqual(code, 0, f"{' '.join(words)}\n{said.getvalue()}")
        return said.getvalue()

    def test_clips(self):
        self.assertIn("walk", self.run_command("clips"))

    def test_the_script_runs(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "chibi.py"), "clips"],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("idle", done.stdout)

    def test_cutout_and_its_folder_as_input(self):
        self.run_command("cutout", self.NAME, "-o", "cut out")
        figure = pixels("cut out/figure.png")
        np.testing.assert_array_equal(figure, CUT["figure"])
        for name in ("shadow.png", "backdrop.png", "preview.png", "report.json"):
            self.assertTrue(Path("cut out", name).is_file(), name)
        self.run_command("animate", "cut out", "--rig", "hand.json", "--clips", "hop", "-o", "from folder")
        self.assertEqual(len(opened("from folder/hop.webp")[0]), motion.CLIPS["hop"].frames)
        self.run_command("rig", "cut out")                      # `overlay` redraws the file `rig` wrote
        Path("cut out", "rig_overlay.png").unlink()
        self.run_command("overlay", "cut out")
        self.assertTrue(Path("cut out", "rig_overlay.png").is_file())

    def test_rig_overlay_animate_check_with_the_guessed_rig(self):
        self.run_command("rig", self.NAME)
        self.assertEqual(rigs.load("my chibí.rig.json")["size"], [WIDTH, HEIGHT])
        self.assertTrue(Path("my chibí_overlay.png").is_file())
        Path("my chibí_overlay.png").unlink()
        self.run_command("overlay", self.NAME)
        h, w = pixels("my chibí_overlay.png").shape[:2]          # drawn enlarged, to be read
        self.assertAlmostEqual(w / h, WIDTH / HEIGHT, places=2)
        self.run_command("animate", self.NAME)                   # idle, webp and sheet
        self.assertEqual(len(opened("anim/idle.webp")[0]), motion.CLIPS["idle"].frames)
        self.assertTrue(Path("anim/idle.json").is_file())
        self.run_command("check", self.NAME)
        self.assertIn("clips", json.loads(Path("check/check.json").read_text(encoding="utf-8")))

    def test_animate_every_format(self):
        formats = ["webp", "gif", "apng", "sheet", "frames"] + (["mp4"] if shutil.which("ffmpeg") else [])
        self.run_command("animate", self.NAME, "--rig", "hand.json", "--clips", "walk",
                         "--format", ",".join(formats), "-o", "all formats")
        out = Path("all formats")
        for suffix in ("webp", "gif", "apng"):
            self.assertEqual(len(opened(out / f"walk.{suffix}")[0]), motion.CLIPS["walk"].frames, suffix)
        self.assertEqual(len(list((out / "frames").glob("*.png"))), motion.CLIPS["walk"].frames)
        for name in ["walk.png", "walk.json"] + (["walk.mp4"] if "mp4" in formats else []):
            self.assertGreater((out / name).stat().st_size, 0, name)

    def test_check_finds_nothing_wrong_with_the_hand_rig(self):
        Path("hand check").mkdir(exist_ok=True)
        Path("hand check/holes.png").write_bytes(b"left by an earlier check of another figure")
        self.run_command("check", self.NAME, "--rig", "hand.json", "--clips", "walk,hop,cast",
                         "-o", "hand check", "--strict")
        report = json.loads(Path("hand check/check.json").read_text(encoding="utf-8"))
        self.assertEqual((report["problems"], report["rest_max_difference"]), ([], 0))
        self.assertFalse(Path("hand check/holes.png").exists())
        self.assertEqual(report["picture"], self.NAME)

    def test_open_and_keep_correct_the_cut(self):
        picture = PICTURE.copy()
        picture[296:309, 163:176] = (60, 40, 30)          # a buckle with a tiny see-through hole
        picture[300:305, 167:172] = (255, 255, 255)
        picture[326:342, 226:240] = (251, 251, 253)       # a pale tag sticking out of the robe
        Image.fromarray(picture).save("buckle.png")
        self.run_command("cutout", "buckle.png", "-o", "plain")
        self.run_command("cutout", "buckle.png", "-o", "fixed", "--open", "169,302", "--keep", "233,334")
        plain, fixed = (pixels(f"{d}/figure.png")[..., 3].astype(int) for d in ("plain", "fixed"))
        hole, tag = (slice(300, 305), slice(167, 172)), (slice(328, 340), slice(228, 238))
        self.assertEqual((plain[hole].min(), fixed[hole].max()), (255, 0), "--open")
        self.assertEqual((plain[tag].max(), fixed[tag].min()), (0, 255), "--keep")
        changed_y, changed_x = np.nonzero(np.abs(plain - fixed) > 8)
        self.assertTrue(163 <= changed_x.min() and changed_x.max() < 242, "changed far from the points")
        self.assertTrue(296 <= changed_y.min() and changed_y.max() < 344, "changed far from the points")


# ------------------------------------------------------------------ faults once found: the cutout

# ------------------------------------------------------------------ held things

BLADE = (40, 205, 225)                          # a colour nothing else in these figures has


def fighter(*held):
    """A chibi in a tunic. held names what it has: "right" or "left" for a sword in that hand, held
    out from the body ("long" makes it a very long one that slopes down, "raised" lifts it high);
    "both" for a great sword in two hands, "up" for one with the blade rising; "belt" for a long axe
    with one hand out to the side and the other over the belt; "ribbon" for a plain ribbon flying from
    a shoulder, "scarf" for a scarf with a gold end; "cloak" hides the upper arms, so that the arm with
    the sword comes out low. A hand with nothing in it hangs down. "gloves" paints the hands (on
    "left glove" only that one) in leather, "bare" leaves the arms bare. "tan" or "blond" paints the
    ribbon or the scarf so; "level" holds the swords nearly level and "high" lifts hand and sword above
    the shoulder; "spear" puts a long spear in the right hand whose shaft goes up behind the head,
    "staff" one whose top the head hides; "cape" flies behind the right upper arm, which is then clear
    of the body only from halfway down; "inked" draws an empty arm in two outlined pieces."""
    s = 4
    width = 560 if "long" in held else 460
    big = Image.new("RGBA", (width * s, 420 * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    skin, cloth, hide, gold = (238, 190, 156, 255), (70, 100, 160, 255), (80, 56, 44, 255), (214, 170, 60, 255)

    def shape(points, fill):
        draw.polygon([(x * s, y * s) for x, y in points], fill)

    def oval(cx, cy, rx, ry, fill):
        draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill)

    def limb(a, b, width, fill):
        draw.line([(a[0] * s, a[1] * s), (b[0] * s, b[1] * s)], fill, width * s)
        for x, y in (a, b):
            oval(x, y, width / 2, width / 2, fill)

    leather, wood, green = (120, 78, 44, 255), (128, 86, 50, 255), (60, 120, 80, 255)
    sleeve = skin if "bare" in held else cloth
    flying = (214, 162, 112, 255) if "tan" in held else (225, 175, 120, 255) if "blond" in held else \
        (180, 50, 60, 255)

    def hand_of(side, at, size):
        gloved = "gloves" in held or (side == "left" and "left glove" in held)
        oval(at[0], at[1], size, size, leather if gloved else skin)

    if "ribbon" in held:
        limb((258, 262), (350, 250), 24, flying)
        limb((350, 250), (410, 276), 22, flying)
    if "scarf" in held:
        limb((258, 246), (310, 236), 24, flying)
        limb((310, 236), (356, 244), 40, flying)
        limb((356, 244), (388, 226), 16, gold)
    pole = "spear" in held or "staff" in held
    if pole:                                                                                 # behind all
        grip, (ux, uy), length = (338, 310), (-0.47, -0.88), 260                  # out from under the head
        if "staff" in held:
            grip, (ux, uy), length = (314, 300), (-0.616, -0.788), 190
        end = (grip[0] + ux * length, grip[1] + uy * length)
        limb((grip[0] - 54 * ux, grip[1] - 54 * uy), end, 11, wood)
        if "spear" in held:
            shape([(end[0] - 17, end[1] - 29), (end[0] - 12, end[1] + 7), (end[0] + 12, end[1] - 7)],
                  (170, 178, 190, 255))
        else:
            oval(end[0], end[1], 16, 16, (90, 200, 220, 255))
    for x in (208, 252):
        shape([(x - 14, 330), (x + 14, 330), (x + 14, 392), (x - 14, 392)], hide)           # legs
    shape([(193, 244), (267, 244), (280, 340), (180, 340)], cloth)                          # tunic
    oval(230, 175, 76, 72, skin)                                                            # head
    for x in (203, 257):
        oval(x, 192, 10, 13, (45, 30, 40, 255))
        oval(x + 3, 187, 3, 4, (255, 255, 255, 255))
    two = "both" in held or "up" in held
    if "cloak" in held:
        shape([(196, 236), (264, 236), (282, 332), (178, 332)], green)
    if "cape" in held:
        shape([(244, 242), (290, 246), (300, 286), (290, 328), (256, 328)], green)
    for side, sign in (("left", -1), ("right", 1)):
        shoulder = (230 + 36 * sign, 262)
        if "belt" in held:
            continue
        if two:
            limb(shoulder, (230 + 18 * sign, 300), 24, sleeve)
        elif pole and side == "right":
            limb(shoulder, grip, 26, sleeve)
            hand_of(side, grip, 13)
        elif side in held:
            hand = (230 + 92 * sign, 310) if "cloak" in held else (230 + 84 * sign, 296)
            hand = (230 + 108 * sign, 310) if "cape" in held else hand                      # long arms
            hand = (230 + 116 * sign, 208) if "high" in held else hand
            limb((230 + 30 * sign, 298) if "cloak" in held else shoulder, hand, 26, sleeve)
            end = (222, 80) if "long" in held else (100, -104) if "raised" in held else \
                (140, -6) if "level" in held else (100, -30) if "cape" in held else \
                (45, -120) if "high" in held else (140, -40)
            limb((hand[0], hand[1]), (hand[0] + end[0] * sign, hand[1] + end[1]), 13, BLADE + (255,))
            limb((hand[0] + 4 * sign, hand[1] - 16), (hand[0] + 14 * sign, hand[1] + 12), 7, gold)
            hand_of(side, hand, 13)
        elif "inked" in held:                               # an empty arm drawn in two inked pieces
            elbow = (230 + 51 * sign, 287)
            for a, b, thick in ((shoulder, elbow, 24), (elbow, (230 + 66 * sign, 312), 21)):
                limb(a, b, thick + 6, (35, 30, 45, 255))
                limb(a, b, thick, sleeve)
            hand_of(side, (230 + 66 * sign, 312), 11)
        else:
            limb(shoulder, (230 + 66 * sign, 312), 24, sleeve)
            hand_of(side, (230 + 66 * sign, 312), 11)
    if "belt" in held:
        near, far = (246, 316), (315, 276)
        limb((266, 262), far, 26, sleeve)
        limb((222, 330), (402, 226), 12, (130, 88, 48, 255))                              # the haft
        oval(402, 226, 17, 17, (150, 160, 175, 255))
        limb((194, 262), near, 26, sleeve)
        hand_of("left", near, 13)
        hand_of("right", far, 13)
    if two:
        tip = (420, 214) if "up" in held else (420, 300)
        for x in (214, 246):                                                                # the hands
            oval(x, 300 - (x - 150) * (300 - tip[1]) / 270, 12, 12, skin)
        limb((150, 300), tip, 13, BLADE + (255,))
    return np.array(big.resize((width, 420), Image.BOX))


def blade(frame, side=None):
    """The sword's pixels as (how many, angle in degrees, length, spread across it, pieces),
    for the half of the picture on one side."""
    near = (np.abs(frame[..., :3].astype(int) - BLADE).max(axis=2) < 45) & (frame[..., 3] > 200)
    if side:
        half = frame.shape[1] // 2
        near[:, :half if side == "right" else 0] = False
        near[:, half if side == "left" else frame.shape[1]:] = False
    ys, xs = np.nonzero(near)
    points = np.stack([xs - xs.mean(), ys - ys.mean()])
    values, vectors = np.linalg.eigh(np.cov(points))
    axis = vectors[:, -1] * (1 if vectors[0, -1] >= 0 else -1)
    along = axis @ points
    labels, _ = ndimage.label(near, structure=np.ones((3, 3)))
    return (len(xs), float(np.degrees(np.arctan2(axis[1], axis[0]))), float(np.ptp(along)),
            float(np.sqrt(values[0])), int((np.bincount(labels.ravel())[1:] > 30).sum()))


class HeldThings(unittest.TestCase):
    """An arm with something in its hand is guessed as one piece with it; in doubt, as before."""

    def puppet(self, *held, view="front", facing=None):
        figure = fighter(*held)
        rig = rigs.propose(figure, view, facing, trace_held=True)
        arms = {p["side"]: p for p in rig["parts"] if p["role"] == "arm"}
        return figure, Puppet(figure, rig), arms

    def test_nothing_is_traced_unless_it_is_asked_for(self):
        figure = fighter("right")
        plain = {p["name"]: p for p in rigs.propose(figure, "front")["parts"]}
        for name in ("arm_left", "arm_right"):
            self.assertNotIn("holds", plain[name], name)
            self.assertNotIn("cut", plain[name], name)
            self.assertNotIn("swing", plain[name], name)
        with tempfile.TemporaryDirectory() as folder:
            Image.fromarray(figure).save(Path(folder) / "figure.png")
            for flags, traced in (((), False), (("--held",), True)):
                with self.subTest(flags=flags), contextlib.redirect_stdout(io.StringIO()) as said:
                    cli.main(["rig", folder, "--force", *flags])
                    parts = rigs.load(Path(folder) / "rig.json")["parts"]
                    self.assertEqual(any(p.get("holds") for p in parts), traced, said.getvalue())

    def assert_rigid(self, frames, rest, side=None, what=""):
        """The sword is one piece, as long and as straight in every frame as at rest; returns how
        far it turned."""
        count, angle, length, spread, _ = blade(rest, side)
        turned = 0.0
        for i, frame in enumerate(frames):
            now = blade(frame, side)
            where = f"{what} frame {i}"
            self.assertEqual(now[4], 1, f"{where}: the sword is in {now[4]} pieces")
            self.assertAlmostEqual(now[2] / length, 1, delta=0.12, msg=f"{where}: its length changed")
            self.assertLess(now[3], 1.25 * spread, f"{where}: it bent")
            self.assertGreater(now[0], 0.8 * count, f"{where}: part of it is gone")
            turned = max(turned, abs((now[1] - angle + 90) % 180 - 90))
        return turned

    def test_at_rest_a_held_arm_leaves_a_soft_edge_as_painted(self):
        figure = fighter("right")
        edge = (figure[..., 3] == 255) & ndimage.binary_dilation(figure[..., 3] == 0, iterations=2)
        figure[edge, 3] = 251                                   # as the rim of a real cut-out often is
        rig = rigs.propose(figure, "front", trace_held=True)
        self.assertTrue(next(p for p in rig["parts"] if p["name"] == "arm_right").get("holds"))
        self.assertLessEqual(rest_difference(Puppet(figure, rig), figure), 1)

    def test_a_sword_in_one_hand_is_traced_with_its_arm(self):
        figure, pup, arms = self.puppet("right")
        self.assertTrue(arms["right"].get("holds") and arms["right"].get("cut"))
        self.assertNotIn("holds", arms["left"], "an empty arm keeps its box")
        self.assertEqual(arms["left"].get("swing"), 0, "and is not moved, box and all")
        outline = effects.polygon_mask(figure.shape[:2], arms["right"]["polygon"]) > 0.5
        sword = (np.abs(figure[..., :3].astype(int) - BLADE).max(axis=2) < 45) & (figure[..., 3] > 200)
        self.assertEqual(int((ndimage.binary_erosion(sword) & ~outline).sum()), 0,
                         "some of the sword is outside the outline")
        tunic = (np.abs(figure[..., :3].astype(int) - (70, 100, 160)).max(axis=2) < 8) & (figure[..., 3] == 255)
        yy, xx = np.mgrid[:figure.shape[0], :figure.shape[1]]
        self.assertFalse((outline & tunic & (xx < 250)).any(), "the outline takes in the chest")
        for y in (90, 180):                                     # the head
            self.assertFalse(outline[y, 230])
        self.assertEqual(pup.torn_arms(), [])
        self.assertLessEqual(rest_difference(pup, figure), 2)

    def test_the_arm_swings_the_sword_as_one_straight_piece(self):
        clips = (("attack", 25), ("cheer", 25), ("cast", 12), ("wave", 25), ("idle", 0), ("walk", 0))
        for side, tried in (("right", clips), ("left", clips[:1])):     # the other hand: the blow will do
            _, pup, _ = self.puppet(side)
            rest = bare_frames("rest", pup)[0]
            empty = "arm_left" if side == "right" else "arm_right"
            for clip, least in tried:
                with self.subTest(side=side, clip=clip):
                    frames = bare_frames(clip, pup, step=2)
                    turned = self.assert_rigid(frames, rest, what=clip)
                    self.assertGreaterEqual(turned, least, "the arm barely moved")
                    for t in motion.times(clip):
                        world = pup.transforms(motion.pose(clip, t, pup.rig))
                        np.testing.assert_allclose(world[empty], world["body"], atol=1e-9)
                    self.assertEqual([pieces(f, 1) for f in frames], [1] * len(frames), "something came off")
                    self.assertNotIn("held still", " ".join(pup.animate(clip).extra.get("notes", [])))

    def test_the_rim_painted_round_a_held_thing_is_not_left_on_the_floor(self):
        figure = fighter("right")
        sword = (np.abs(figure[..., :3].astype(int) - BLADE).max(axis=2) < 45) & (figure[..., 3] == 255)
        rim = ndimage.binary_dilation(sword, iterations=4) & (figure[..., 3] == 0)
        ground = np.zeros_like(figure)
        ground[rim] = (20, 16, 12, 40)                          # what a cut-out often leaves of the backdrop
        pup = Puppet(figure, rigs.propose(figure, "front", trace_held=True), ground)
        pad = pup.pad_for(["wave"])
        t = motion.times("wave")[10]                            # the sword is up
        frame = matte.straight(pup.render(motion.pose("wave", t, pup.rig), t, pad, glow=False, particles=False))
        ys, xs = np.nonzero(rim)
        there = frame[ys + pad[1] - pup.offset[1], xs + pad[0] - pup.offset[0], 3]
        self.assertLess(float(((there > 15) & (there < 100)).mean()), 0.05, "the sword left its outline behind")

    def test_a_blade_swung_below_the_feet_stays_on_the_canvas(self):
        _, pup, arms = self.puppet("right", "long")
        self.assertTrue(arms["right"].get("holds"))
        for clip in ("attack", "cheer", "wave"):
            for i, frame in enumerate(bare_frames(clip, pup)):
                rim = max(frame[0, :, 3].max(), frame[-1, :, 3].max(), frame[:, 0, 3].max(), frame[:, -1, 3].max())
                self.assertLess(int(rim), 128, f"{clip} frame {i}: cut off at the edge")

    def test_a_wave_takes_the_empty_hand_once_the_rig_lets_it_move(self):
        rig = rigs.propose(fighter("right"), "front", trace_held=True)

        def turns(side):
            return max(abs(motion.pose("wave", t, rig).parts[f"arm_{side}"].angle) for t in motion.times("wave"))
        self.assertEqual(turns("left"), 0)
        self.assertGreater(turns("right"), 25)                  # the sword is waved
        next(p for p in rig["parts"] if p["name"] == "arm_left").pop("swing", None)
        self.assertGreater(turns("left"), 60)
        self.assertEqual(turns("right"), 0)

    def test_with_a_sword_in_each_hand_a_wave_brandishes_them_clear_of_the_face(self):
        _, pup, _ = self.puppet("right", "left")
        pad = pup.pad_for(["wave"])
        eyes = [(e["center"][0] + pad[0] - pup.offset[0], e["center"][1] + pad[1] - pup.offset[1],
                 max(e["radius"])) for e in pup.rig["eyes"]]
        self.assertEqual(len(eyes), 2)
        frames = bare_frames("wave", pup, step=2)
        for side in ("right", "left"):
            turned = self.assert_rigid(frames, bare_frames("rest", pup)[0], side, "wave")
            self.assertGreater(turned, 8, f"the {side} sword did not move")
        yy, xx = np.mgrid[:frames[0].shape[0], :frames[0].shape[1]]
        for i, frame in enumerate(frames):
            sword = np.abs(frame[..., :3].astype(int) - BLADE).max(axis=2) < 45
            for x, y, radius in eyes:
                self.assertFalse((sword & (np.hypot(xx - x, yy - y) < radius)).any(), f"frame {i}")

    def test_a_thing_held_by_the_head_is_not_raised_over_the_eyes(self):
        eyes = [{"center": [x, 100], "radius": [8, 10]} for x in (85, 115)]
        for blade, near in ((150, True), (205, False)):             # an upright sword, by the face or clear
            outline = [[120, 145], [blade, 140], [blade, 40], [blade + 8, 40], [blade + 8, 156], [120, 156]]
            rig = rigs.validate({"size": [240, 260], "height": 200, "eyes": eyes, "parts": [
                {"name": "body", "pivot": [100, 240]},
                {"name": "arm_right", "side": "right", "pivot": [124, 150], "holds": True, "cut": True,
                 "polygon": outline}]})
            highest = 0.0
            for t in motion.times("cheer"):
                angle = motion.pose("cheer", t, rig).parts["arm_right"].angle
                moved = warp.apply(warp.rotate(angle), np.array(outline, float) - (124, 150)) + (124, 150)
                covered = effects.polygon_mask((260, 240), moved.tolist()) > 0.5
                for eye in eyes:
                    self.assertFalse(covered[eye["center"][1], eye["center"][0]], f"{blade}: over an eye")
                highest = max(highest, -angle)
            if near:
                self.assertTrue(5 < highest < 34, highest)
            else:
                self.assertAlmostEqual(highest, 34, delta=0.5)

    def test_the_side_a_figure_faces_strikes_first(self):
        for facing in ("left", "right"):
            _, pup, _ = self.puppet("right", "left", view="side", facing=facing)
            self.assertEqual(motion.Pose(pup.rig).casting_side(), [facing])

    def test_a_weapon_in_both_hands_is_held_still(self):
        for held in ("both", "up"):
            _, pup, arms = self.puppet(held)
            for side, arm in arms.items():
                self.assertNotIn("holds", arm, f"{held}: the {side} arm took the weapon")
                self.assertNotIn("swing", arm, f"{held}: {side}")
            rest = bare_frames("rest", pup)[0]
            for clip in ("attack", "cheer"):
                with self.subTest(held=held, clip=clip):
                    self.assertIn("held still", " ".join(pup.animate(clip).extra.get("notes", [])))
                    for t in motion.times(clip):
                        world = pup.transforms(motion.pose(clip, t, pup.rig))
                        for side in ("left", "right"):              # the arms go where the body goes
                            np.testing.assert_allclose(world[f"arm_{side}"], world["body"], atol=1e-9)
                    self.assert_rigid(bare_frames(clip, pup, step=3), rest, what=clip)

    def test_two_hands_with_one_out_to_the_side_are_held_still(self):
        for held in (("belt",), ("belt", "gloves"), ("belt", "gloves", "bare")):
            with self.subTest(held=held):
                _, pup, arms = self.puppet(*held)
                for side, arm in arms.items():
                    self.assertNotIn("holds", arm, f"the {side} arm took the axe from the other hand")
                for clip in ("attack", "cheer", "wave"):
                    self.assertIn("held still", " ".join(pup.animate(clip, frames=8).extra.get("notes", [])), clip)
                    for t in motion.times(clip):
                        world = pup.transforms(motion.pose(clip, t, pup.rig))
                        for side in ("left", "right"):
                            np.testing.assert_allclose(world[f"arm_{side}"], world["body"], atol=1e-9)

    def test_cloth_of_two_colours_is_not_taken_for_an_arm(self):
        _, _, arms = self.puppet("scarf")
        for side, arm in arms.items():
            self.assertNotIn("holds", arm, f"{side}: a scarf has no hand")
            self.assertNotIn("swing", arm, f"{side}: the real arm is still free to move")

    def test_an_arm_that_comes_out_low_is_not_traced_from_there(self):
        _, _, arms = self.puppet("right", "cloak")
        self.assertNotIn("holds", arms["right"], "a joint halfway down would fold the arm in the middle")
        self.assertNotIn("swing", arms["left"])

    def test_a_raised_sword_beside_a_hanging_arm_is_traced(self):
        for side in ("right", "left"):
            with self.subTest(side=side):
                _, pup, arms = self.puppet(side, "raised")
                self.assertTrue(arms[side].get("holds"), "the hanging arm was taken for the sword's other end")
                rest = bare_frames("rest", pup)[0]
                self.assertGreater(self.assert_rigid(bare_frames("attack", pup, step=3), rest, what="attack"), 12)

    def test_a_gloved_hand_keeps_its_box_and_animate_names_the_arm_it_leaves_still(self):
        _, pup, arms = self.puppet("right", "left", "left glove")
        self.assertTrue(arms["right"].get("holds"))
        self.assertNotIn("holds", arms["left"])
        self.assertEqual(arms["left"].get("swing"), 0)
        self.assertIn("arm_left is held still", " ".join(pup.animate("cheer", frames=8).extra.get("notes", [])))
        self.assertNotIn("held still", " ".join(pup.animate("attack", frames=8).extra.get("notes", [])))

    def test_a_ribbon_is_not_taken_for_an_arm(self):
        _, _, arms = self.puppet("ribbon")
        for side, arm in arms.items():
            self.assertNotIn("holds", arm, side)

    def test_a_long_weapon_that_runs_up_behind_the_head_is_not_cut_in_two(self):
        for held in ("spear", "staff"):
            with self.subTest(held=held):
                _, pup, arms = self.puppet(held)
                for side, arm in arms.items():
                    self.assertNotIn("holds", arm, f"{side}: part of the shaft is behind the head")
                for clip in ("attack", "cheer", "wave"):
                    self.assertIn("held still", " ".join(pup.animate(clip, frames=8).extra.get("notes", [])), clip)
                    for t in motion.times(clip):
                        world = pup.transforms(motion.pose(clip, t, pup.rig))
                        for side in ("left", "right"):
                            np.testing.assert_allclose(world[f"arm_{side}"], world["body"], atol=1e-9)

    def test_a_scarf_the_colour_of_skin_is_not_taken_for_an_arm(self):
        for paint in ("tan", "blond"):
            with self.subTest(paint=paint):
                _, _, arms = self.puppet("scarf", paint)
                for side, arm in arms.items():
                    self.assertNotIn("holds", arm, f"{side}: a scarf has no hand")
                    self.assertNotIn("swing", arm, f"{side}: the real arm is still free to move")
                _, _, arms = self.puppet("left", "scarf", paint)
                self.assertTrue(arms["left"].get("holds"))
                self.assertNotIn("holds", arms["right"], "the scarf was taken for a second weapon")

    def test_an_arm_hidden_at_the_shoulder_is_traced_from_the_other_shoulder(self):
        _, pup, arms = self.puppet("right", "left", "cape")
        self.assertTrue(arms["left"].get("holds"))
        self.assertTrue(arms["right"].get("holds"), "the arm that comes out from under the cape was left still")
        self.assertAlmostEqual(arms["right"]["pivot"][1], arms["left"]["pivot"][1], delta=0.06 * pup.H,
                               msg="it should turn about the shoulder, not where it shows")
        rest = bare_frames("rest", pup)[0]
        frames = bare_frames("cheer", pup, step=3)
        for side in ("right", "left"):
            self.assertGreater(self.assert_rigid(frames, rest, side, "cheer"), 12, side)
        self.assertEqual([pieces(f, 1) for f in frames], [1] * len(frames), "something came off")
        self.assertNotIn("held still", " ".join(pup.animate("cheer", frames=8).extra.get("notes", [])))

    def test_an_empty_sleeve_of_the_same_cloth_does_not_count_as_a_second_hand(self):
        for side in ("right", "left"):
            with self.subTest(side=side):
                _, _, arms = self.puppet(side, "level", "inked")
                self.assertTrue(arms[side].get("holds"))

    def test_the_round_under_a_traced_joint_ends_softly(self):
        _, pup, _ = self.puppet("right", "raised")
        (_, under, _), _ = pup.backings["arm_right"]
        alpha = under[..., 3]
        self.assertGreater(int(((alpha > 30) & (alpha < 225)).sum()), 10, "a hard rim shows as the arm turns")

    def test_a_wave_shows_when_the_weapon_is_up_already(self):
        _, pup, arms = self.puppet("right", "high")
        self.assertTrue(arms["right"].get("holds"))
        self.assertEqual(arms["left"].get("swing"), 0)
        turns = [motion.pose("wave", t, pup.rig).parts["arm_right"].angle for t in motion.times("wave")]
        self.assertGreater(max(turns) - min(turns), 24, "the sword barely stirs")
        rest = bare_frames("rest", pup)[0]
        self.assertGreater(self.assert_rigid(bare_frames("wave", pup, step=2), rest, what="wave"), 10)
        self.assertIn("arm_left is kept still", " ".join(pup.animate("wave", frames=8).extra.get("notes", [])))

    def test_the_3d_model_keeps_an_armed_arm_on_the_body(self):
        figure, pup, _ = self.puppet("right")
        model = relief.build(figure, pup.rig)
        self.assertEqual(sorted(model.pieces), ["body"])


def face():
    """A head with dark-ringed eye whites and teeth, a white collar, on pure white."""
    s = 4
    big = Image.new("RGB", (200 * s, 200 * s), (255, 255, 255))
    draw = ImageDraw.Draw(big)

    def oval(cx, cy, rx, ry, fill):
        draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill, (60, 30, 30), 3 * s)

    oval(100, 80, 54, 50, (240, 196, 165))
    for x in (82, 118):
        oval(x, 74, 11, 12, (255, 255, 255))
        oval(x + 2, 76, 5, 7, (40, 25, 30))
    draw.chord([80 * s, 90 * s, 120 * s, 118 * s], 0, 180, (255, 255, 255), (60, 30, 30), 3 * s)
    draw.polygon([(70 * s, 128 * s), (130 * s, 128 * s), (145 * s, 188 * s), (55 * s, 188 * s)], (40, 60, 120))
    return np.asarray(big.resize((200, 200), Image.BOX))


def on_backdrop(colour, floor=0.3):
    """The chibi over a flat colour, with a soft floor shadow of that colour under its feet."""
    alpha = TRUTH.astype(np.float32)[..., None] / 255.0
    art = np.clip((PICTURE.astype(np.float32) - 255.0 * (1 - alpha)) / np.maximum(alpha, 1e-4), 0, 255)
    oval = Image.new("L", (WIDTH, HEIGHT), 0)
    ImageDraw.Draw(oval).ellipse((92, 354, 250, 384), fill=255)
    soft = ndimage.gaussian_filter(np.asarray(oval, np.float32) / 255.0, 5)[..., None]
    back = np.array(colour, np.float32) * (1 - floor * soft)
    return np.clip(art * alpha + back * (1 - alpha) + 0.5, 0, 255).astype(np.uint8)


class MendedCut(unittest.TestCase):
    def test_an_opened_gap_is_opened_to_its_ends_and_no_further(self):
        picture = np.full((200, 200, 3), 254, np.uint8)
        picture[20:50, 20:120] = (40, 30, 25)
        picture[26:44, 26:114] = 254                    # a long gap inside dark paint,
        picture[26:44, 70:72] = 241                     # crossed by the ringing of a compressed picture
        picture[80:180, 20:120] = (40, 30, 25)
        picture[86:174, 26:114] = 254                   # a wide gap,
        picture[115:145, 55:85] = 236                   # with something pale in it, far from strong contrast
        alpha = matte.separate(picture, open_at=[(40, 35), (35, 95)])["figure"][..., 3]
        self.assertEqual(int(alpha[28:42, 28:112].max()), 0)          # one point opens the whole long gap
        self.assertEqual(int(alpha[88:110, 28:112].max()), 0)
        self.assertEqual(int(alpha[118:142, 58:82].min()), 255)        # and the pale thing is kept

    def test_a_tiny_gap_of_key_colour_opens(self):
        picture = np.full((200, 200, 3), (243, 12, 236), np.uint8)
        picture[40:160, 40:160] = (120, 120, 130)
        picture[98:102, 98:102] = (243, 12, 236)        # no paint is exactly the key colour
        alpha = matte.separate(picture)["figure"][..., 3]
        self.assertEqual(int(alpha[99:101, 99:101].max()), 0)
        self.assertEqual(int(alpha[92:96, 92:96].min()), 255)

    def test_a_soft_edge_on_magenta_keeps_no_pink_rim(self):
        big = Image.new("RGBA", (800, 800), (150, 150, 156, 0))
        ImageDraw.Draw(big).ellipse((120, 120, 680, 680), (150, 150, 156, 255), (40, 30, 30, 255), 8)
        truth = np.asarray(big.resize((200, 200), Image.BOX)).astype(np.float32)
        truth[..., 3] = ndimage.gaussian_filter(truth[..., 3], 0.8)
        truth[..., :3] = np.where(truth[..., 3:] > 0, truth[..., :3], 0)
        share = truth[..., 3:] / 255.0
        picture = np.clip(truth[..., :3] * share + np.array((243, 12, 236)) * (1 - share) + 0.5, 0, 255)
        cut = matte.separate(picture.astype(np.uint8))["figure"].astype(np.float32)

        def on_grey(layer):
            return (layer[..., :3] * layer[..., 3:] + 128.0 * (255 - layer[..., 3:])) / 255

        wrong = np.abs(on_grey(cut) - on_grey(truth)).max(axis=2)
        self.assertLess(int((wrong > 40).sum()), 40, "pixels far from the painting round the edge")

    def test_a_backdrop_colour_that_is_not_there_is_said_aloud(self):
        picture = np.full((200, 200, 3), (243, 12, 236), np.uint8)
        picture[60:140, 60:140] = (60, 40, 30)
        for given in ((0, 255, 0), (255, 0, 255)):                  # another colour, and a near miss
            with self.subTest(given=given):
                self.assertIn("#f30cec", matte.separate(picture, bg=given)["report"].get("warning", ""))
        self.assertNotIn("warning", matte.separate(picture, bg=(243, 12, 236))["report"])

    def test_eye_whites_and_teeth_stay_but_a_marked_gap_opens(self):
        for method in ("studio", "drawn"):
            with self.subTest(method=method):
                alpha = matte.separate(face(), method=method)["figure"][..., 3]
                for point in ((75, 70), (111, 70), (100, 110)):              # eye, eye, teeth
                    self.assertEqual(int(alpha[point[1], point[0]]), 255, point)
                alpha = matte.separate(face(), method=method, open_at=[(111, 70)])["figure"][..., 3]
                self.assertEqual(int(alpha[70, 111]), 0)

    def test_a_dark_walled_gap_by_the_outline_still_opens(self):
        picture = np.full((200, 200, 3), 255, np.uint8)
        picture[20:180, 40:160] = (60, 40, 30)                          # a dark board
        picture[40:60, 46:56] = 255                                     # a gap just inside its edge
        picture[50:70, 90:110] = 255                                    # an eye white, deep inside
        for method in ("studio", "drawn"):
            with self.subTest(method=method):
                alpha = matte.separate(picture, method=method)["figure"][..., 3]
                self.assertEqual((int(alpha[50, 51]), int(alpha[60, 100])), (0, 255))

    def test_floor_shadows_on_key_colours_and_drawn_art_come_off(self):
        for name, colour in (("magenta", (255, 0, 255)), ("green", (0, 255, 0))):
            with self.subTest(colour=name):
                parts = matte.separate(on_backdrop(colour))
                below = (TRUTH == 0) & (np.arange(HEIGHT)[:, None] > 350)
                self.assertLess(int((parts["figure"][..., 3][below] > 20).sum()), 300)
                self.assertGreater(int((parts["shadow"][..., 3] > 8).sum()), 1500)
        parts = matte.separate(on_backdrop((255, 255, 255)), method="drawn")
        self.assertGreater(int((parts["shadow"][..., 3] > 8).sum()), 1500)

    def test_a_figure_filling_the_border_is_not_the_backdrop(self):
        crop = PICTURE[36:371, 100:200]
        parts = matte.separate(crop)
        lost = (TRUTH[36:371, 100:200] > 250) & (parts["figure"][..., 3] < 128)
        self.assertLess(int(lost.sum()), 200)

    def test_16_bit_and_rotated_files_are_read_as_seen(self):
        with tempfile.TemporaryDirectory() as folder:
            grey = np.asarray(Image.fromarray(PICTURE).convert("L"), np.uint16) * 257
            Image.fromarray(grey).save(Path(folder, "grey.png"))
            figure = matte.separate(Path(folder, "grey.png"))["figure"]
            self.assertAlmostEqual(int((figure[..., 3] > 128).sum()) / int((TRUTH > 128).sum()), 1.0, delta=0.05)
            turned = Image.fromarray(PICTURE)
            exif = turned.getexif()
            exif[0x0112] = 6                                                  # stored on its side
            turned.save(Path(folder, "turned.jpg"), exif=exif, quality=95)
            self.assertEqual(matte.separate(Path(folder, "turned.jpg"))["figure"].shape[:2], (WIDTH, HEIGHT))

    def test_a_backdrop_colour_given_for_a_transparent_picture(self):
        figure = matte.separate(CUT["figure"], bg="#ffffff")["figure"]
        self.assertAlmostEqual(int((figure[..., 3] > 250).sum()) / int((TRUTH > 250).sum()), 1.0, delta=0.02)
        self.assertEqual(matte.parse_colour("#f0f").tolist(), [255, 0, 255])
        with self.assertRaisesRegex(ValueError, "#rrggbb"):
            matte.parse_colour("white")

    def test_ink_lines_stay_solid_on_a_dark_backdrop(self):
        figure = matte.separate(on_backdrop((30, 32, 40), floor=0.0))["figure"]
        inner = ndimage.binary_erosion(TRUTH > 250)
        self.assertLess(int((figure[..., 3][inner] < 200).sum()), 250)

    def test_pale_unlined_paint_on_pure_white_is_kept(self):
        s = 4
        big = Image.new("RGB", (320 * s, 400 * s), (255, 255, 255))
        draw = ImageDraw.Draw(big)
        draw.ellipse([70 * s, 70 * s, 250 * s, 230 * s], (232, 232, 236))     # white hair, no outline
        draw.ellipse([98 * s, 110 * s, 222 * s, 230 * s], (238, 190, 160))
        draw.polygon([(120 * s, 225 * s), (200 * s, 225 * s), (225 * s, 320 * s), (95 * s, 320 * s)], (60, 90, 160))
        art = np.asarray(big.resize((320, 400), Image.BOX), np.float32)
        yy, xx = np.mgrid[:400, :320]
        glow = 0.9 * np.exp(-((xx - 252) ** 2 + (yy - 205) ** 2) / 200.0)[..., None]
        picture = np.clip(art * (1 - glow) + np.array([255, 200, 60]) * glow + 0.5, 0, 255).astype(np.uint8)
        figure = matte.separate(picture)["figure"]
        self.assertGreater(int(figure[85, 160, 3]), 250, "the hair was dropped")

    def test_cream_paint_over_a_soft_shadow_is_not_taken_for_flat_art(self):
        s = 4
        big = Image.new("RGB", (320 * s, 400 * s), (255, 255, 255))
        draw = ImageDraw.Draw(big)
        for cx, cy, rx, ry, edge in ((160, 140, 60, 56, (90, 60, 50)), (160, 250, 70, 66, (90, 60, 50)),
                                     (130, 318, 24, 12, None), (190, 318, 24, 12, None)):
            draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], (250, 240, 216), edge, 3 * s)
        art = np.asarray(big.resize((320, 400), Image.BOX), np.float32)
        oval = Image.new("L", (320, 400), 0)
        ImageDraw.Draw(oval).ellipse((86, 312, 234, 340), fill=255)
        shade = 0.18 * ndimage.gaussian_filter(np.asarray(oval, np.float32) / 255.0, 4)[..., None]
        art = np.where((np.abs(art - 255).max(axis=2) < 1)[..., None], art * (1 - shade), art)
        parts = matte.separate(np.clip(art + 0.5, 0, 255).astype(np.uint8))
        self.assertEqual(int((parts["figure"][335:, :, 3] > 20).sum()), 0, "floor shadow in the figure")

    def test_bright_backdrop_left_in_a_pocket_comes_off(self):
        picture = np.full((200, 200, 3), 248, np.uint8)
        picture[40:160, 40:160] = (215, 214, 212)                       # pale paint
        picture[40:54, 96:104] = 255                                    # backdrop a shade brighter, walled in
        alpha = matte.separate(picture, method="studio")["figure"][..., 3]
        self.assertEqual(int((alpha[42:50, 98:102] > 128).sum()), 0, "bright pocket left in")
        self.assertEqual(int(alpha[100, 100]), 255)

    def test_a_noisy_notch_of_backdrop_opens(self):
        picture = np.full((200, 200, 3), 250, np.uint8)
        picture[40:160, 40:160] = (60, 40, 30)
        picture[40:52, 96:104] = 242                                    # compression left it 8 off the backdrop
        alpha = matte.separate(picture, method="studio")["figure"][..., 3]
        self.assertEqual(int((alpha[42:49, 98:102] > 128).sum()), 0, "notch stayed filled")
        self.assertEqual(int(alpha[100, 100]), 255)

    def test_coloured_light_on_the_floor_shade_still_comes_off(self):
        picture = np.full((300, 300, 3), 251, np.uint8)
        picture[30:270, 100:160] = (50, 60, 90)                         # a tall dark figure
        picture[265:270, 160:200] = (196, 207, 219)                     # shade by its sole, tinted blue
        figure = matte.separate(picture, method="studio")["figure"]
        self.assertEqual(int((figure[266:269, 170:196, 3] > 128).sum()), 0, "tinted shade left in the figure")

    def test_a_glint_inside_a_pale_rim_is_not_peeled_as_floor(self):
        picture = np.full((400, 300, 3), 255, np.uint8)
        picture[40:300, 120:180] = (60, 40, 30)
        picture[300:390, 60:240] = (190, 200, 207)                      # a silver plate at the foot
        picture[345:357, 90:210] = (248, 248, 249)                      # with a glint inside its rim
        alpha = matte.separate(picture)["figure"][..., 3]
        self.assertEqual(int(alpha[346:356, 100:200].min()), 255)

    def test_a_highlight_behind_a_pale_lit_rim_stays_solid(self):
        picture = np.full((200, 200, 3), 255, np.uint8)
        picture[60:150, 50:150] = (60, 40, 30)
        picture[60, 60:140] = (220, 224, 232)                           # the lit rim along the top
        picture[61:63, 60:140] = (240, 241, 246)                        # and the highlight behind it
        for method in ("studio", "drawn"):
            with self.subTest(method=method):
                alpha = matte.separate(picture, method=method)["figure"][..., 3]
                self.assertEqual(int(alpha[61:63, 70:130].min()), 255)
                self.assertEqual(int(alpha[:58].max()), 0)

    def test_one_keep_point_brings_back_the_whole_pale_area(self):
        yy, xx = np.ogrid[:300, :300]
        cloak = ((xx - 110) / 50.0) ** 2 + ((yy - 170) / 80.0) ** 2     # under 1 is inside it
        picture = np.full((300, 300, 3), 255, np.uint8)
        picture[cloak <= 1] = (251, 251, 252)                           # unlined, a shade off white
        picture[60:260, 140:200] = (60, 66, 120)
        seen = xx < 136                                                 # the part not behind the figure
        for method in ("studio", "drawn"):
            with self.subTest(method=method):
                plain, kept = (matte.separate(picture, method=method, keep_at=points)["figure"][..., 3]
                               for points in ((), [(85, 170)]))
                self.assertEqual(int(plain[(cloak < 0.9) & seen].max()), 0, "nothing to bring back")
                self.assertEqual(int(kept[(cloak < 0.9) & seen].min()), 255)
                self.assertEqual(int(kept[(cloak > 1.2) & seen].max()), 0, "the backdrop was flooded")

    def test_a_keep_point_beside_a_gap_or_in_soft_shade_fills_neither(self):
        rng = np.random.default_rng(3)
        floor = np.zeros((420, 420))
        floor[310:346, 100:321] = 45                                    # soft shade under the feet
        picture = np.repeat(248.0 - ndimage.gaussian_filter(floor, 6)[..., None], 3, axis=2)
        picture[60:200, 110:310] = picture[200:330, 110:160] = picture[200:330, 260:310] = (60, 40, 30)
        picture[100:140, 310:350] = (60, 40, 30)                        # a loop, with a pale inner lip
        picture[108:132, 312:342] = (236, 236, 238)
        picture[108:132, 321:342] = 248
        grain = ndimage.gaussian_filter(rng.normal(0, 1.0, (420, 420)), 1.5)   # smooth, as renders have
        picture = np.clip(picture + (grain / grain.std())[..., None] + 0.5, 0, 255).astype(np.uint8)
        cut = matte.separate(picture, keep_at=[(175, 318), (315, 120)], shadows=False)["figure"][..., 3]
        self.assertEqual(int(cut[110:130, 325:340].max()), 0, "the loop was filled from its edge")
        self.assertLess(int((cut[312:345, 165:255] > 128).sum()), 600, "the shade between the feet came in")

    def test_a_large_picture_is_cut_with_scipy_older_than_1_12(self):
        asked = {}

        def old_cg(A, b, x0=None, tol=1e-5, maxiter=None, M=None, callback=None, atol=None):
            asked.update(tol=tol)
            return x0, 0                                                # the arguments of 1.10 and 1.11

        fg = np.zeros((640, 640), bool)
        bg = fg.copy()
        fg[0], bg[-1] = True, True                                      # many undecided: solved in steps
        self.addCleanup(setattr, matte, "cg", matte.cg)
        matte.cg = old_cg
        matte._random_walker(np.full((640, 640, 3), 128.0), fg, bg, np.zeros((640, 640)), 4.0)
        self.assertEqual(asked, {"tol": 1e-4})


# ------------------------------------------------------------------ faults once found: the puppet

class MendedPuppet(unittest.TestCase):
    def test_specks_in_one_haze_are_not_drawn_twice(self):
        image = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((20, 30, 80, 110), fill=(60, 90, 160, 255))
        draw.ellipse((86, 26, 112, 52), fill=(255, 230, 150, 20))
        for x in (92, 99):
            draw.rectangle((x, 36, x + 3, 39), fill=(255, 200, 40, 255))
        figure = np.array(image)
        rig = {"size": [120, 120], "parts": [{"name": "body", "pivot": [50, 110]}], "height": 90}
        self.assertLessEqual(rest_difference(Puppet(figure, rig), figure), 2)

    def test_the_floor_oval_fades_out_without_a_step(self):
        alpha = effects.shadow((200, 600), (300, 100), 400, 0.0)[..., 3]
        self.assertLess(float(np.abs(np.diff(alpha[100])).max()), 0.03)

    def test_a_small_size_is_averaged_down_not_sampled(self):
        full, small = PUPPET.animate("rest"), PUPPET.animate("rest", scale=0.25)
        self.assertEqual(small.size, tuple(int(round(v * 0.25)) for v in full.size))
        want = matte.resize(full.frames[0], small.size).astype(int)
        self.assertLessEqual(int(np.abs(small.frames[0].astype(int) - want).max()), 2)
        self.assertAlmostEqual(small.anchor[0], full.anchor[0] * 0.25, delta=1)

    def test_only_a_few_samplers_are_kept(self):
        pup = Puppet(CUT["figure"], chibi_rig())
        for i in range(20):
            pup._source("base", pup.base, 0.0, (i / 20, "blink", 1.0))
        self.assertLessEqual(len(pup._cache), max(8, len(pup.cut) + 3))

    def test_wings_beat_in_mirror_image_from_the_front(self):
        rig = chibi_rig()
        for side, x in (("left", 120), ("right", 220)):
            rig["parts"].append({"name": f"wing_{side}", "side": side, "pivot": [x, 270],
                                 "polygon": box(x - 30, 250, x + 30, 290)})
        front = motion.pose("idle", 0.125, rigs.validate(rig)).parts
        self.assertAlmostEqual(front["wing_left"].angle, -front["wing_right"].angle)
        self.assertNotEqual(front["wing_left"].angle, 0.0)
        side = motion.pose("idle", 0.125, rigs.validate({**rig, "view": "side", "facing": "right"})).parts
        self.assertAlmostEqual(side["wing_left"].angle, side["wing_right"].angle)

    def test_feet_close_together_take_short_steps_seen_from_the_side(self):
        rig = rigs.validate({**chibi_rig(), "view": "side", "facing": "right"})
        for p in rig["parts"]:
            if p["role"] == "foot":
                p["pivot"] = [164 if p["side"] == "left" else 176, 350]
        steps = [motion.pose("walk", t, rig).parts["foot_left"].dx for t in motion.times("walk")]
        self.assertLessEqual(max(map(abs, steps)) * rig["height"], 0.2 * 12 + 1e-6)

    def test_an_arm_across_the_body_swings_less_unless_the_rig_says_otherwise(self):
        figure = np.zeros((220, 240, 4), np.uint8)
        figure[40:200, 40:160] = (60, 90, 160, 255)
        figure[100:116, 160:210] = (250, 212, 182, 255)                 # an arm that stands clear
        arm = {"name": "arm_left", "side": "left", "pivot": [60, 100], "polygon": box(55, 95, 120, 130)}
        rig = {"size": [240, 220], "anchor": [100, 199], "height": 160, "parts": [
            {"name": "body", "pivot": [100, 199]},
            {"name": "arm_right", "side": "right", "pivot": [160, 108], "polygon": box(158, 98, 212, 118)}, arm]}
        swing = Puppet(figure, rig).swing
        self.assertGreater(swing["arm_right"], 0.9)
        self.assertLess(swing["arm_left"], 0.5)                         # it lies on the body
        arm["swing"] = 0.8
        pup = Puppet(figure, rig)
        self.assertEqual(pup.swing["arm_left"], 0.8)
        pose = motion.pose("rest", 0.0, pup.rig)
        pose.parts["arm_left"].angle = 40.0
        turn = pup.transforms(pose)["arm_left"]
        self.assertAlmostEqual(float(np.degrees(np.arctan2(turn[1, 0], turn[0, 0]))), 32.0, places=3)
        for bad in (-1, "a lot"):
            arm["swing"] = bad
            with self.assertRaises(rigs.RigError):
                rigs.validate(rig)

    def test_stars_of_a_spell_start_at_the_tip_of_what_is_held(self):
        pup = Puppet(CUT["figure"], {**chibi_rig(), "glows": []}, CUT["shadow"])
        name, point = pup.spark
        self.assertEqual(name, "stick")
        self.assertLess(point[1] + pup.offset[1], 200)                  # its top, not the hand at y 292
        pad = pup.pad_for(["cast"])
        pose = motion.pose("cast", 0.6, pup.rig)
        with_stars, without = (pup.render(pose, 0.6, pad, glow=False, shadow=False, particles=on)
                               for on in (True, False))
        xs = np.nonzero(np.abs(with_stars - without).max(axis=2) > 0.2)[1]
        tip = pup.transforms(pose)["stick"] @ [point[0], point[1], 1.0]         # where the raised stick put it
        self.assertLess(abs(float(xs.mean()) - pad[0] - tip[0]), 0.06 * 331)    # not out in front of the face

    def test_a_curl_the_polygon_missed_turns_with_its_head(self):
        image = Image.new("RGBA", (200, 220), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rectangle((60, 100, 140, 200), fill=(60, 90, 160, 255))
        draw.ellipse((65, 35, 135, 105), fill=(240, 196, 165, 255))
        draw.line((128, 54, 142, 46), fill=(120, 60, 30, 255), width=3)
        draw.ellipse((138, 40, 152, 54), fill=(120, 60, 30, 255))       # beyond the head's polygon
        rig = {"size": [200, 220], "anchor": [100, 199], "height": 165, "parts": [
            {"name": "body", "pivot": [100, 199]},
            {"name": "head", "pivot": [100, 102], "polygon": box(60, 30, 134, 108)}]}
        pup = Puppet(np.array(image), rig)
        self.assertEqual(pup._owner(np.array([145, 47]) - pup.offset), "head")

    def test_the_outline_of_a_part_moves_with_it(self):
        figure = np.zeros((220, 240, 4), np.uint8)
        figure[40:200, 40:140] = (60, 90, 160, 255)
        figure[100:116, 140:210] = (250, 212, 182, 255)                 # an arm out into empty space
        rig = {"size": [240, 220], "anchor": [90, 199], "height": 160, "parts": [
            {"name": "body", "pivot": [90, 199]},
            {"name": "arm_right", "side": "right", "pivot": [140, 108], "polygon": box(136, 100, 210, 116)}]}
        pup = Puppet(figure, rig)
        arm = pup.mesh_names.index("arm_right")
        for point in ((180, 100), (180, 115), (209, 108)):              # where its polygon runs along it
            corner = np.argmin(((pup.verts - (np.array(point) - pup.offset)) ** 2).sum(axis=1))
            self.assertGreater(float(pup.weights[corner, arm]), 0.9, point)

    def test_a_corner_an_item_outline_clipped_stays_behind(self):
        figure = np.zeros((220, 240, 4), np.uint8)
        figure[40:200, 40:120] = (60, 90, 160, 255)                     # body
        figure[92:128, 112:220] = (200, 160, 90, 255)                   # a club held out from it
        outline = [[130, 88], [224, 88], [224, 132], [130, 132], [130, 42], [116, 42], [116, 36], [134, 36], [134, 88]]
        rig = {"size": [240, 220], "anchor": [80, 199], "height": 160, "parts": [
            {"name": "body", "pivot": [80, 199]},
            {"name": "club", "role": "item", "pivot": [122, 110], "polygon": outline}]}
        pup = Puppet(figure, rig)
        x, y = np.array([118, 40]) - pup.offset                         # the body's own corner
        self.assertEqual(int(pup.base[y, x, 3]), 255, "the corner left with the club")
        self.assertLessEqual(rest_difference(pup, figure), 0)

    def test_no_hairline_opens_between_a_hand_and_what_it_holds(self):
        figure = np.zeros((220, 260, 4), np.uint8)
        figure[60:200, 40:100] = (60, 90, 160, 255)                     # body
        figure[100:130, 100:230] = (200, 160, 90, 255)                  # arm and rod in one straight bar
        outline = [[150, 90], [236, 90], [236, 140], [170, 140]]        # the rod, cut aslant
        rig = {"size": [260, 220], "anchor": [70, 199], "height": 180, "parts": [
            {"name": "body", "pivot": [70, 199]},
            {"name": "arm_right", "side": "right", "pivot": [104, 115], "polygon": box(98, 96, 176, 134)},
            {"name": "rod", "role": "item", "side": "right", "parent": "arm_right", "pivot": [160, 115],
             "polygon": outline}]}
        pup = Puppet(figure, rig)
        self.assertLessEqual(rest_difference(pup, figure), 0)
        for angle in (3.0, 7.0, -5.0):
            pose = motion.pose("rest", 0.0, pup.rig)
            pose.parts["arm_right"].angle = angle
            pad = (20, 20, 20, 20)
            alpha = pup.render(pose, 0.0, pad, shadow=False)[..., 3]
            turn = pup.transforms(pose)["arm_right"]
            middle = [(turn @ [x - pup.offset[0], y - pup.offset[1], 1.0])[:2] + pad[:2]
                      for x, y in zip(np.linspace(152, 168, 24), np.linspace(104, 126, 24))]   # along the cut
            seam = [float(ndimage.map_coordinates(alpha, [[y - 0.5], [x - 0.5]], order=1)[0]) for x, y in middle]
            self.assertGreater(min(seam), 0.98, angle)

    def test_the_soft_edge_of_an_item_outlined_a_little_tight_goes_with_it(self):
        figure = np.zeros((220, 240, 4), np.uint8)
        figure[40:200, 40:120] = (60, 90, 160, 255)                     # body
        figure[100:110, 120:220] = (200, 160, 90, 255)                  # a rod with a soft edge
        for step, alpha in enumerate((150, 100, 50), 1):
            figure[100 - step, 120:220] = figure[109 + step, 120:220] = (200, 160, 90, alpha)
        rig = {"size": [240, 220], "anchor": [80, 199], "height": 160, "parts": [
            {"name": "body", "pivot": [80, 199]},
            {"name": "rod", "role": "item", "pivot": [124, 105], "polygon": box(128, 100, 224, 110)}]}
        pup = Puppet(figure, rig)
        for y in (97, 112):
            col, row = np.array([170, y]) - pup.offset
            self.assertEqual(int(pup.base[row, col, 3]), 0, "a ghost edge stayed on the body")
        self.assertLessEqual(rest_difference(pup, figure), 0)

    def test_the_soft_outline_of_a_held_item_is_not_laid_over_itself(self):
        figure = np.zeros((220, 240, 4), np.uint8)
        figure[40:200, 40:100] = figure[40:200, 104:160] = (60, 90, 160, 255)   # a body with a narrow slit
        figure[104:108, 70:220] = (200, 160, 90, 255)                           # a rod across it
        for y in (103, 108):
            figure[y, np.r_[100:104, 160:220]] = (200, 160, 90, 250)            # soft where it meets the backdrop
        rig = {"size": [240, 220], "anchor": [80, 199], "height": 200, "parts": [
            {"name": "body", "pivot": [80, 199]},
            {"name": "rod", "role": "item", "pivot": [156, 106], "polygon": box(70, 104, 224, 108)}]}
        # neither the fill behind the slit nor the overlap at the grip may make it solid
        self.assertLessEqual(rest_difference(Puppet(figure, rig), figure), 0)

    def test_a_flame_does_not_bend_the_dark_paint_across_it(self):
        figure = np.zeros((200, 160, 4), np.uint8)
        figure[40:180, 30:130] = (250, 150, 30, 255)                    # the glow of a lantern
        for x in range(36, 130, 14):
            figure[50:170, x:x + 5] = (255, 225, 80, 255)               # tongues of flame in it
        figure[112:117, 30:130] = (128, 118, 122, 255)                  # a grey bar across it
        figure[50:170, 77:80] = (70, 30, 20, 255)                       # and a thin dark one
        for kind in ("flame", "lightning"):
            region = [{"kind": kind, "polygon": box(36, 60, 124, 170), "anchor": "none"}]
            moved = 0
            for step in (1, 5, 9):
                out = effects.living(figure, region, step / 12 + 0.01, 400)
                np.testing.assert_array_equal(out[112:117, 36:124], figure[112:117, 36:124], kind)
                np.testing.assert_array_equal(out[60:170, 77:80], figure[60:170, 77:80], kind)
                moved += int((np.abs(out.astype(int) - figure.astype(int)).max(axis=2) > 8).sum())
            self.assertGreater(moved, 1000, f"the {kind} itself stopped moving")


    def test_a_hard_edge_is_not_brightened_between_pixels(self):
        flat = np.zeros((20, 20, 4), np.float32)
        flat[:, :10] = (0.5, 0.4, 0.3, 1.0)                             # opaque paint with a hard edge
        y, x = np.mgrid[4:16:0.25, 6:13:0.25]
        out = warp.Source(flat).sample(x, y)
        seen = out[..., 3] > 0.05
        self.assertLessEqual(float((out[seen][:, 0] / out[seen][:, 3]).max()), 0.5 + 1e-3)

    def test_no_knob_is_left_at_a_shoulder_on_the_body(self):
        figure = np.zeros((220, 220, 4), np.uint8)
        figure[60:200, 80:140] = (60, 90, 160, 255)                     # a body
        yy, xx = np.mgrid[:220, :220]
        along = np.clip(((xx - 84) * -46 + (yy - 96) * 34) / (46.0 * 46 + 34 * 34), 0, 1)
        figure[np.hypot(xx - (84 - 46 * along), yy - (96 + 34 * along)) <= 14] = (200, 90, 60, 255)     # a sleeve
        rig = {"size": [220, 220], "anchor": [110, 199], "height": 180, "parts": [
            {"name": "body", "pivot": [110, 199]},
            {"name": "arm_left", "side": "left", "pivot": [82, 96], "polygon":
                [[81, 70], [81, 122], [46, 156], [14, 140], [16, 108], [60, 70]]}]}
        pup = Puppet(figure, rig).for_clip("wave")
        pad = pup.pad_for(["wave"])
        frame = matte.straight(pup.render(motion.pose("wave", 0.5, pup.rig), 0.5, pad,
                                          glow=False, particles=False, shadow=False))
        ox, oy = pad[0] - pup.offset[0], pad[1] - pup.offset[1]
        under = frame[oy + 100:oy + 120, ox + 60:ox + 78]      # under the raised arm, where the sleeve hung
        self.assertLess(int((under[..., 3] > 40).sum()), 20)

    def test_an_arm_that_would_break_a_blade_is_held_still(self):
        figure = np.zeros((220, 260, 4), np.uint8)
        figure[60:200, 80:140] = (60, 90, 160, 255)                     # a body
        figure[24:62, 92:130] = (240, 196, 160, 255)                    # a head
        figure[108:118, 20:240] = (180, 186, 200, 255)                  # a long blade, held across it
        yy, xx = np.mgrid[:220, :260]
        along = np.clip(((xx - 136) * 30 + (yy - 74) * 38) / (30.0 * 30 + 38 * 38), 0, 1)
        figure[np.hypot(xx - (136 + 30 * along), yy - (74 + 38 * along)) <= 11] = (200, 90, 60, 255)    # the arm

        def puppet(reach):              # the arm's outline, round the blade as far as x = reach
            return Puppet(figure, {"size": [260, 220], "anchor": [110, 199], "height": 180, "parts": [
                {"name": "body", "pivot": [110, 199]},
                {"name": "arm_right", "side": "right", "pivot": [136, 76],
                 "polygon": [[134, 62], [reach, 98], [reach, 128], [146, 128]]}]})

        short = puppet(184)                                             # the point sticks out past it
        self.assertEqual(short.torn_arms(), ["arm_right"])
        for clip in ("attack", "cheer"):
            self.assertIs(short.for_clip(clip), short, "lifted all the same")
            animation = short.animate(clip)
            self.assertIn("held still", " ".join(animation.extra["notes"]))
            for frame in bare_frames(clip, short):
                labels, _ = ndimage.label(frame[..., 3] > 128, structure=np.ones((3, 3)))
                sizes = np.bincount(labels.ravel())[1:]
                self.assertGreater(sizes.max() / sizes.sum(), 0.99, f"{clip}: a piece came off")
        whole = puppet(246)                                             # round the whole of it
        self.assertEqual(whole.torn_arms(), [])
        self.assertIsNot(whole.for_clip("attack"), whole, "a sound arm no longer comes off to strike")

    def test_a_foot_on_its_own_layer_leaves_no_gap_under_the_body(self):
        figure = np.zeros((220, 200, 4), np.uint8)
        figure[40:150, 60:140] = (60, 90, 160, 255)                     # a body
        figure[150:185, 70:110] = (70, 55, 50, 255)                     # a boot showing below it
        rig = {"size": [200, 220], "anchor": [100, 184], "height": 145, "parts": [
            {"name": "body", "pivot": [100, 150]},
            {"name": "foot_left", "side": "left", "pivot": [90, 150], "cut": True,
             "polygon": [[68, 151], [112, 151], [112, 188], [68, 188]]}]}
        pup = Puppet(figure, rig)
        self.assertLessEqual(rest_difference(pup, figure), 2)
        pose = motion.pose("rest", 0.0, pup.rig)
        pose.parts["foot_left"] = dataclasses.replace(pose.parts["foot_left"], dy=6 / pup.H)     # the boot drops
        frame = matte.straight(pup.render(pose, 0.0, (0, 0, 0, 0), glow=False, particles=False, shadow=False))
        ox, oy = pup.offset
        seam = frame[150 - oy:156 - oy, 80 - ox:100 - ox]
        self.assertTrue((seam[..., 3] == 255).all())                    # no gap opened
        self.assertLess(int(seam[..., :3].max()), 90)                   # what fills it is the boot's, not the body's
        hem = frame[149 - oy, 80 - ox:100 - ox].astype(int)
        self.assertLessEqual(int(np.abs(hem - (60, 90, 160, 255)).max()), 6)        # and the body kept its edge


# ------------------------------------------------------------------ faults once found: files and messages

def armoured(glints=False):
    """A small-headed figure in bright armour with no eyes on its face, but two dark gaps in the plates,
    or two tiny glints in two crevices."""
    s = 4
    big = Image.new("RGBA", (WIDTH * s, HEIGHT * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    ink, skin, plate = (60, 56, 60, 255), (240, 196, 160, 255), (202, 206, 216, 255)

    def oval(cx, cy, rx, ry, fill, edge=ink):
        draw.ellipse([(cx - rx) * s, (cy - ry) * s, (cx + rx) * s, (cy + ry) * s], fill, edge, 2 * s)

    for x in (148, 192):
        draw.rectangle([(x - 16) * s, 290 * s, (x + 16) * s, 340 * s], plate, ink, 2 * s)      # legs
        oval(x, 345, 20, 10, (110, 70, 45, 255))
    draw.rectangle([118 * s, 126 * s, 222 * s, 296 * s], plate, ink, 2 * s)                     # armour
    oval(170, 90, 40, 40, skin)                                                                 # head
    for x in (150, 190):
        if glints:
            oval(x, 180, 7, 7, ink, None)
            oval(x, 180, 2.5, 2.5, (255, 255, 255, 255), None)
        else:
            oval(x, 180, 6, 6, ink, None)
    art = np.asarray(big.resize((WIDTH, HEIGHT), Image.BOX), np.float32)
    alpha = art[..., 3:] / 255.0
    return np.clip(art[..., :3] * alpha + 255.0 * (1 - alpha) + 0.5, 0, 255).astype(np.uint8)


class MendedRig(unittest.TestCase):
    """The first guess at a rig: where the head and eyes are, and whether there is a hat."""

    def guess(self, picture):
        if isinstance(picture, np.ndarray):
            figure = matte.separate(picture)["figure"]
        else:
            figure = files.load_picture(Path(__file__).resolve().parent.parent / "samples" / picture)["figure"]
        rig = rigs.propose(figure)
        return rig, {p["name"]: p for p in rig["parts"]}

    def test_a_big_bare_head_is_not_taken_for_a_hat(self):
        rig, parts = self.guess(bare_head())
        self.assertNotIn("hat", parts, "the chin is not a brim, nor is a blade beside the head")
        head = np.array(parts["head"]["polygon"])
        self.assertLess(head[:, 1].min(), 80, "the top of the head is left out")
        self.assertAlmostEqual(parts["head"]["pivot"][1], 253, delta=8, msg="the neck is under the chin")
        self.assertEqual(len(rig["eyes"]), 2)
        for eye, (x, y) in zip(rig["eyes"], EYES):
            self.assertLess(np.hypot(eye["center"][0] - x, eye["center"][1] - y), 4, rig["eyes"])

    def test_gaps_and_glints_in_armour_are_not_eyes(self):
        for glints in (False, True):
            rig, parts = self.guess(armoured(glints))
            self.assertEqual(rig["eyes"], [], "taken for eyes: " + ("glints" if glints else "gaps"))
            self.assertLess(parts["head"]["pivot"][1], 160, "the neck is under the face, not in the armour")

    def test_a_real_brim_is_a_hat_and_the_face_stays_with_the_head(self):
        rig, parts = self.guess(paint(stick=False)[0])
        self.assertIn("hat", parts)
        hat = Image.new("L", (WIDTH, HEIGHT))
        ImageDraw.Draw(hat).polygon([tuple(p) for p in parts["hat"]["polygon"]], fill=255)
        for x, y in EYES:
            self.assertEqual(hat.getpixel((x, y)), 0, "an eye went with the hat")

    def test_catch_lights_find_the_eyes(self):
        figure = matte.separate(PICTURE)["figure"]
        region = np.zeros(figure.shape[:2], bool)
        region[140:260] = True
        eyes = rigs._catch_lights(figure, region, 331)
        self.assertEqual(len(eyes), 2)
        for eye, (x, y) in zip(eyes, EYES):
            self.assertLess(np.hypot(eye["center"][0] - x, eye["center"][1] - y), 4, eyes)
            self.assertAlmostEqual(eye["radius"][0], 10, delta=3)

    def test_the_samples_get_a_whole_head_and_their_eyes(self):
        for name in ("chibi/robot.png", "scene/bunny.png"):
            with self.subTest(picture=name):
                rig, parts = self.guess(name)
                self.assertNotIn("hat", parts)
                self.assertEqual(len(rig["eyes"]), 2)
                top, bottom = np.array(parts["head"]["polygon"])[:, 1].min(), parts["head"]["pivot"][1]
                for eye in rig["eyes"]:
                    self.assertTrue(top < eye["center"][1] < bottom, "the eyes are not on the head")
                self.assertGreater(bottom - top, 0.35 * rig["height"])


class MendedCommands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="puppet faults "))
        Image.fromarray(PICTURE).save(cls.folder / "chibi.png")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def refused(self, *words):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = cli.main(list(words))
        self.assertEqual(code, 2, said.getvalue())
        self.assertIn("error:", said.getvalue())

    def test_bad_numbers_and_files_end_with_a_message(self):
        picture, text = str(self.folder / "chibi.png"), self.folder / "text.png"
        text.write_text("not a picture")
        out = str(self.folder / "out")
        self.refused("animate", picture, "--scale", "0", "-o", out)
        self.refused("animate", picture, "--fps", "-5", "-o", out)
        self.refused("cutout", str(text), "-o", out)
        self.refused("cutout", picture, "-o", str(text))

    def test_rig_mistakes_name_the_file_and_a_byte_order_mark_is_fine(self):
        path = self.folder / "bad.rig.json"
        for wrong in ({"size": [10, 10], "parts": [5]}, {"size": ["10", "10"]}, {"size": [10, 10], "eyes": [[1, 2]]},
                      {"size": [10, 10], "parts": [{"name": "body", "pivot": [1, 1], "z": "1"}]},
                      {"size": [10, 10], "glows": [{"center": [1, 1], "radius": 2, "color": "orange"}]}):
            path.write_text(json.dumps(wrong))
            with self.subTest(rig=wrong), self.assertRaisesRegex(rigs.RigError, "bad.rig.json"):
                rigs.load(path)
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps(chibi_rig()).encode())
        self.assertEqual(rigs.load(path)["size"], [WIDTH, HEIGHT])

    def test_backdrop_left_inside_a_cut_is_pointed_out(self):
        for name, colour in (("white", (255, 255, 255)), ("magenta", (255, 0, 255))):
            with self.subTest(backdrop=name):
                picture = np.full((200, 200, 3), colour, np.uint8)
                picture[30:170, 40:160] = (60, 40, 30)
                # a gap walled in by dark paint; on magenta one a shade off, as a reflection leaves it
                picture[60:80, 60:90] = colour if name == "white" else (247, 8, 247)
                Image.fromarray(picture).save(self.folder / f"{name}.png")
                out, said = self.folder / f"{name}_cut", io.StringIO()
                with contextlib.redirect_stdout(said):
                    cli.main(["cutout", str(self.folder / f"{name}.png"), "-o", str(out)])
                point = re.search(r"--open (\d+),(\d+)", said.getvalue())
                if name == "white":                                 # someone has to look: a picture of each
                    self.assertTrue((out / "patches.png").exists(), said.getvalue())
                    cut = matte.separate(picture)
                    found = matte.leftovers(picture.astype(np.float32), cut["backdrop"], cut["figure"], 0.0)
                    self.assertEqual((found[0], len(found[1])), (False, 1))
                    x, y = found[1][0]
                else:                                               # nothing else looks like the key colour
                    self.assertIsNotNone(point, said.getvalue())
                    self.assertFalse((out / "patches.png").exists())
                    x, y = int(point[1]), int(point[2])
                self.assertTrue(60 <= x < 90 and 60 <= y < 80, (x, y))
                with contextlib.redirect_stdout(said):
                    cli.main(["cutout", str(self.folder / f"{name}.png"), "-o", str(out), "--open", f"{x},{y}"])
                self.assertFalse((out / "patches.png").exists())        # cleared, so nothing left to say

    def test_a_cut_folder_refuses_the_cutting_options(self):
        Image.fromarray(CUT["figure"]).save(self.folder / "figure.png")
        with self.assertRaisesRegex(ValueError, "cutout"):
            files.load_picture(self.folder, bg="#ff00ff")

    def test_a_shorter_clip_leaves_no_old_frames(self):
        frames = [CUT["figure"]] * 12
        export.save_frames(self.folder / "frames", Animation("walk", frames, 10, True, (0, 0), (0, 0)))
        export.save_frames(self.folder / "frames", Animation("walk", frames[:6], 10, True, (0, 0), (0, 0)))
        self.assertEqual(len(list((self.folder / "frames").glob("walk_*.png"))), 6)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_a_video_that_cannot_be_written_says_so(self):
        blank = [np.zeros((720, 720, 4), np.uint8)] * 40
        with self.assertRaisesRegex(RuntimeError, "missing"):
            export.save_mp4(self.folder / "missing" / "a.mp4", Animation("idle", blank, 12, True, (0, 0), (0, 0)))


if __name__ == "__main__":
    unittest.main()
