"""Sheets of props: cut into separate game props, checked and made to move. Synthetic pictures only."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kit"))

from puppet import cli, sheets  # noqa: E402

W, H, UP = 480, 360, 3
NAMES = ["crate", "torch", "potion", "rock", "box"]
# where each thing stands on the sheet: (middle x, y of its lowest pixel)
FEET = {"crate": (80, 140), "torch": (240, 150), "potion": (400, 148), "rock": (118, 300), "box": (340, 300)}
BROWN, DARK, RED, ORANGE, GREY = (150, 90, 40), (45, 20, 12), (195, 30, 60), (250, 140, 20), (125, 128, 135)


def paint(backdrop=(255, 255, 255)):
    """Five things with soft floor shadows: a crate, a torch with loose sparks, a potion, a rock, a box."""
    floor = np.empty((H, W, 3), np.float32)
    floor[:] = backdrop
    yy, xx = np.mgrid[0:H, 0:W]
    for name, (x, y) in FEET.items():
        d2 = ((xx - x) / {"torch": 34.0, "rock": 66.0}.get(name, 46.0)) ** 2 + ((yy - y) / 9.0) ** 2
        floor *= 1.0 - 0.34 * np.exp(-1.6 * d2)[..., None]
    floor = ndimage.gaussian_filter(floor, (2.0, 2.0, 0))
    floor += np.random.default_rng(1).normal(0.0, 0.6, floor.shape[:2])[..., None]

    layer = Image.new("RGBA", (W * UP, H * UP), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    def shape(kind, points, fill, line=DARK):
        at = [v * UP for v in points]
        getattr(draw, kind)(at, fill=fill + (255,), outline=line + (255,), width=3 * UP)

    for x0, y0, x1, y1 in ((40, 60, 120, 140), (305, 230, 375, 300)):        # crate and box
        shape("rectangle", (x0, y0, x1, y1), BROWN)
        draw.line([v * UP for v in (x0, y0, x1, y1)], fill=DARK + (255,), width=4 * UP)
    shape("rectangle", (232, 80, 248, 150), BROWN)                           # torch
    shape("polygon", (222, 82, 240, 46, 258, 82), ORANGE, ORANGE)
    shape("ellipse", (236, 30, 244, 40), ORANGE, ORANGE)                     # a loose flame tip
    shape("ellipse", (220, 40, 225, 45), ORANGE, ORANGE)                     # and two sparks
    shape("ellipse", (260, 50, 265, 55), ORANGE, ORANGE)
    shape("rectangle", (390, 55, 410, 85), (160, 195, 230))                  # potion
    shape("ellipse", (362, 72, 438, 148), RED)
    shape("polygon", (60, 300, 75, 240, 125, 225, 165, 250, 175, 300), GREY)  # rock

    small = np.asarray(layer.resize((W, H), Image.BOX), np.float32)
    a = small[..., 3:] / 255.0
    return np.clip(small[..., :3] * a + floor * (1 - a) + 0.5, 0, 255).astype(np.uint8)


def quietly(call, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = call(*args)
    return result, out.getvalue() + err.getvalue()


def on_sheet(entry, picture, x, y):
    """The prop picture's pixel that lies at (x, y) of the sheet."""
    return picture[y - entry["box"][1], x - entry["box"][0]]


class CutAndMove(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.sheet = paint()
        Image.fromarray(cls.sheet).save(cls.root / "sheet.png")
        cls.folder = cls.root / "props"
        command = ["sheets", "cut", str(cls.root / "sheet.png"), "-o", str(cls.folder)]
        cls.code, cls.said = quietly(cli.main, command + ["--names", ",".join(NAMES)])
        cls.manifest = sheets.read_manifest(cls.folder)
        cls.entries = {e["name"]: e for e in cls.manifest["props"]}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def picture(self, name, key="image"):
        return np.asarray(Image.open(self.folder / self.entries[name][key]).convert("RGBA"))

    def test_five_props_in_reading_order(self):
        self.assertEqual(self.code, 0, self.said)
        self.assertEqual([e["name"] for e in self.manifest["props"]], NAMES)
        for name, (x, y) in FEET.items():
            x0, y0, x1, y1 = self.entries[name]["box"]
            self.assertTrue(x0 < x < x1 and y0 < y <= y1, f"{name} is not where it was painted")
            self.assertEqual(self.entries[name]["edges"], [])
        self.assertTrue((self.folder / "preview.png").is_file())
        self.assertNotIn("problem:", self.said)

    def test_loose_bits_stay_with_their_object(self):
        torch, entry = self.picture("torch"), self.entries["torch"]
        for x, y in ((240, 35), (222, 42), (262, 52), (240, 120)):
            self.assertGreater(on_sheet(entry, torch, x, y)[3], 200, f"lost the bit at {x},{y}")
        self.assertGreaterEqual(entry["pieces"], 3)

    def test_pixels_are_the_sheets_own(self):
        for name in NAMES:
            figure = self.picture(name)
            core = ndimage.binary_erosion(figure[..., 3] == 255, iterations=3)
            x0, y0, x1, y1 = self.entries[name]["box"]
            crop = sheets._window(self.sheet, (x0, y0, x1, y1))
            np.testing.assert_array_equal(figure[..., :3][core], crop[core], err_msg=name)

    def test_floor_shadow_is_a_layer_of_its_own(self):
        for name, (x, y) in FEET.items():
            entry = self.entries[name]
            beside = x + {"torch": 24, "rock": 66}.get(name, 49), y     # floor in the shadow, off the thing
            figure, shadow = self.picture(name), self.picture(name, "shadow")
            self.assertEqual(on_sheet(entry, figure, *beside)[3], 0, f"{name}: floor left in the figure")
            self.assertGreater(on_sheet(entry, shadow, *beside)[3], 5, f"{name}: no shadow")

    def test_anchor_is_where_it_touches_the_ground(self):
        for name, (x, y) in FEET.items():
            entry = self.entries[name]
            ax, ay = entry["anchor"][0] + entry["box"][0], entry["anchor"][1] + entry["box"][1]
            self.assertLess(abs(ay - y), 4, f"{name}: anchor height")
            self.assertLess(abs(ax - x), 8, f"{name}: anchor side")

    def test_rest_frame_is_the_prop(self):
        for name in ("torch", "rock"):
            puppet, rig = sheets.load_prop(self.folder / f"{name}.png")
            np.testing.assert_array_equal(puppet.rest(), self.picture(name), err_msg=name)

    def test_a_prop_moves_and_its_rig_adds_a_glow(self):
        h, w = self.picture("potion").shape[:2]
        x, y = 400 - self.entries["potion"]["box"][0], 110 - self.entries["potion"]["box"][1]
        rig = {"size": [w, h], "glows": [{"center": [x, y], "radius": 25, "color": "#ffd86a"}]}
        rig_file = self.folder / "potion.rig.json"
        rig_file.write_text(json.dumps(rig), encoding="utf-8")
        self.addCleanup(rig_file.unlink)
        out = self.root / "anim"
        code, said = quietly(cli.main, ["sheets", "animate", str(self.folder / "potion.png"), "--clips",
                                        "bounce,pulse", "--format", "gif,sheet", "-o", str(out)])
        self.assertEqual(code, 0, said)
        self.assertNotIn("no glows", said)
        for clip in ("bounce", "pulse"):
            meta = json.loads((out / f"potion_{clip}.json").read_text(encoding="utf-8"))
            strip = np.asarray(Image.open(out / f"potion_{clip}.png").convert("RGBA"), np.int32)
            fw, fh = meta["frame_width"], meta["frame_height"]
            frames = [strip[y0:y0 + fh, x0:x0 + fw] for x0, y0 in meta["frames"]]
            self.assertGreater(max(np.abs(f - frames[0]).mean() for f in frames), 0.2, f"{clip} stands still")
            self.assertTrue((out / f"potion_{clip}.gif").is_file())
            if clip == "pulse":                  # the flat red middle of the flask changes only if it glows
                ax, ay = self.entries["potion"]["anchor"]
                u, v = int(meta["anchor"][0] + x - ax), int(meta["anchor"][1] + y - ay)
                middle = [f[v - 2:v + 3, u - 2:u + 3, :3].mean(axis=(0, 1)) for f in frames]
                self.assertGreater(max(np.abs(m - middle[0]).max() for m in middle), 25, "no glow")

    def test_whole_folder_animates_and_shadows_can_be_dropped(self):
        out = self.root / "all"
        options = (self.folder, ["float"], ["webp"], out, 0.5, None, "auto", "none")
        written, said = quietly(sheets.animate, *options)
        self.assertEqual(sorted(f.name for f in written), sorted(f"{n}_float.webp" for n in NAMES), said)

    def test_check_command_and_bad_input(self):
        code, said = quietly(cli.main, ["sheets", "check", str(self.folder), "--strict"])
        self.assertEqual(code, 0, said)
        for bad in (["sheets", "cut", str(self.root / "sheet.png"), "--names", "a/b"],
                    ["sheets", "cut", str(self.root / "nothing.png")],
                    ["sheets", "check", str(self.root)],
                    ["sheets", "animate", str(self.folder), "--format", "avi"],
                    ["sheets", "animate", str(self.folder), "--scale", "0"],
                    ["sheets", "animate", str(self.root / "sheet.png")]):
            code, said = quietly(cli.main, bad)
            self.assertEqual(code, 2, said)
            self.assertIn("error:", said)


class OtherSheets(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_magenta_sheet_keeps_shadows_out_of_the_figure(self):
        props, info = sheets.cut(paint((255, 0, 255)))
        self.assertEqual(len(props), 5)
        for prop, (x, y) in zip(props, FEET.values()):
            figure, shadow = prop["figure"].astype(int), prop["shadow"]
            solid = figure[..., 3] > 128
            magenta = (figure[..., 0] > 200) & (figure[..., 2] > 200) & (figure[..., 1] < 60)
            self.assertLess((magenta & solid).sum(), 0.005 * solid.sum(), "backdrop left in the figure")
            self.assertIsNotNone(shadow)
            foot = prop["box"][1] + prop["anchor"][1]
            self.assertLess(abs(foot - y), 4, "the shadow is counted as part of the thing")

    def test_check_reports_cut_off_small_and_merged(self):
        img = Image.new("RGB", (420, 240), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle((-10, 40, 90, 140), fill=BROWN, outline=DARK, width=4)      # leaves the sheet
        draw.ellipse((170, 50, 250, 150), fill=RED, outline=DARK, width=4)
        draw.ellipse((270, 50, 350, 150), fill=GREY, outline=DARK, width=4)        # 20 px from the last
        draw.ellipse((385, 190, 405, 210), fill=RED, outline=DARK, width=2)        # tiny
        img.save(self.root / "bad.png")

        def problems(gap):
            props, info = sheets.cut(self.root / "bad.png", gap=gap)
            sheets.save(self.root / "out", props, info)
            return len(props), sheets.check(self.root / "out")

        count, found = problems(None)
        self.assertEqual(count, 4)
        self.assertTrue(any(name == "prop_01" and "left edge" in line for name, line in found), found)
        self.assertTrue(any("too small" in line for _, line in found), found)
        self.assertFalse(any("two objects" in line for _, line in found), found)
        count, found = problems(30)
        self.assertEqual(count, 3)
        self.assertTrue(any(name == "prop_02" and "two objects" in line for name, line in found), found)

    def test_steam_rising_over_a_mug_stays_with_it(self):
        img = Image.new("RGB", (400, 240), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        for x in (40, 240):
            draw.rectangle((x, 100, x + 100, 200), fill=BROWN, outline=DARK, width=4)
        for cx, cy, r in ((70, 76, 12), (92, 56, 16), (118, 36, 11)):           # puffs, too big to be specks
            box = (cx - r, cy - r, cx + r, cy + r)
            draw.ellipse(box, fill=(225, 232, 240), outline=(90, 100, 115), width=3)
        props, info = sheets.cut(np.asarray(img))
        self.assertEqual(len(props), 2)
        steaming, plain = props
        self.assertLess(steaming["box"][1], 25, "the top puff went missing")
        self.assertGreaterEqual(steaming["pieces"], 3)
        self.assertEqual(plain["pieces"], 1)

    def test_transparent_sheet_and_blank_sheet(self):
        canvas = np.zeros((200, 320, 4), np.uint8)
        canvas[40:120, 30:100] = (150, 90, 40, 255)
        canvas[60:140, 200:260] = (195, 30, 60, 255)
        props, info = sheets.cut(canvas)
        self.assertEqual([p["method"] for p in props], ["already transparent"] * 2)
        self.assertEqual([p["box"][0] + p["anchor"][0] for p in props], [65.0, 230.0])
        with self.assertRaises(RuntimeError):
            sheets.cut(np.full((100, 100, 3), 255, np.uint8))

    def test_reading_order_goes_by_rows(self):
        boxes = [(300, 20, 340, 90), (20, 200, 90, 260), (20, 30, 80, 80), (200, 190, 260, 250)]
        self.assertEqual(sheets.reading_order(boxes), [2, 0, 1, 3])


if __name__ == "__main__":
    unittest.main()
