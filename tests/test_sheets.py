"""Sheets of props: cut into separate game props, checked and made to move. Synthetic pictures only."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


def shaded(width, height, shadows, shapes):
    """A white sheet: soft shades (x, y, half width, half height, strength) under outlined shapes."""
    floor = np.full((height, width, 3), 255.0, np.float32)
    yy, xx = np.mgrid[0:height, 0:width]
    for x, y, rx, ry, strength in shadows:
        floor *= (1.0 - strength * np.exp(-1.6 * (((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2)))[..., None]
    layer = Image.new("RGBA", (width * UP, height * UP), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for kind, points, fill in shapes:
        getattr(draw, kind)([v * UP for v in points], fill=fill + (255,), outline=DARK + (255,), width=3 * UP)
    small = np.asarray(layer.resize((width, height), Image.BOX), np.float32)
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

    def overlaid(self, picture, *extra):
        """(exit code, what was said, the rig `overlay` drew)."""
        with mock.patch.object(cli.rigs, "overlay") as draw:
            code, said = quietly(cli.main, ["overlay", str(picture), "-o", str(self.root / "o.png"), *extra])
        return code, said, draw.call_args.args[1] if draw.called else None

    def test_overlay_draws_a_prop_as_animate_moves_it(self):
        """The note after `animate` says to look at a prop with `overlay`: no head or feet are guessed over a
        thing, and the anchor drawn is the manifest's, with or without a rig file."""
        entry, picture = self.entries["torch"], self.folder / "torch.png"
        w, h = entry["size"]
        self.assertNotEqual(entry["anchor"], [w / 2, h - 1])
        rig = self.overlaid(picture)[2]
        self.assertEqual([p["name"] for p in rig["parts"]], ["body"])
        self.assertEqual(rig["anchor"], entry["anchor"])

        rig_file, given = self.folder / "torch.rig.json", self.root / "given.rig.json"
        self.addCleanup(rig_file.unlink)
        rig_file.write_text(json.dumps({"size": [w, h]}), encoding="utf-8-sig")        # as Windows saves it
        self.assertEqual(self.overlaid(picture)[2]["anchor"], entry["anchor"])
        self.assertEqual(sheets.load_prop(picture)[1]["anchor"], entry["anchor"])
        given.write_text(json.dumps({"size": [w, h], "anchor": [3, 4]}), encoding="utf-8")
        self.assertEqual(self.overlaid(picture, "--rig", str(given))[2]["anchor"], [3, 4])
        rig_file.write_text(json.dumps({"size": [w, h], "glows": [1]}), encoding="utf-8")
        code, said, _ = self.overlaid(picture)
        self.assertEqual((code, said[:6]), (2, "error:"), said)

    def test_overlay_still_guesses_a_character_where_no_sheet_lists_the_picture(self):
        entry, folder = self.entries["torch"], self.root / "loose"
        folder.mkdir()
        picture = folder / "torch.png"
        picture.write_bytes((self.folder / "torch.png").read_bytes())
        self.assertGreater(len(self.overlaid(picture)[2]["parts"]), 1)
        (folder / "props.json").write_text('{"things": []}', encoding="utf-8")        # somebody else's
        self.assertGreater(len(self.overlaid(picture)[2]["parts"]), 1)
        stale = {**entry, "size": [1, 1], "anchor": [1, 2]}                  # the picture was changed since
        (folder / "props.json").write_text(json.dumps({"props": [stale]}), encoding="utf-8")
        figure = np.asarray(Image.open(picture))
        self.assertEqual(self.overlaid(picture)[2]["anchor"], sheets.anchor_of(figure[..., 3]))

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

    def test_icons_and_a_redrawn_preview(self):
        code, said = quietly(cli.main, ["sheets", "icons", str(self.folder), "--sizes", "96,32"])
        self.assertEqual(code, 0, said)
        for name in NAMES:
            for size in (96, 32):
                with Image.open(self.folder / "icons" / f"{name}_{size}.png") as icon:
                    alpha = np.asarray(icon.convert("RGBA"))[..., 3]
                self.assertEqual(alpha.shape, (size, size))
                ys, xs = np.nonzero(alpha > 128)
                wide = max(np.ptp(ys), np.ptp(xs)) + 1
                self.assertGreater(wide, 0.86 * size, name)                  # it fills the square
                self.assertLess(int(max(alpha[0].max(), alpha[:, 0].max())), 40, name)   # with a margin
                self.assertLessEqual(abs(int(xs.min()) - int(size - 1 - xs.max())), 2, name)     # centred
        (self.folder / "preview.png").unlink()
        code, said = quietly(cli.main, ["sheets", "preview", str(self.folder)])
        self.assertEqual((code, (self.folder / "preview.png").is_file()), (0, True), said)
        code, said = quietly(cli.main, ["sheets", "icons", str(self.folder), "--sizes", "4"])
        self.assertEqual(code, 2, said)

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

    def test_a_filled_gap_is_listed_and_one_spot_of_a_prop_can_be_fixed(self):
        picture = shaded(240, 200, [], [("rectangle", (60, 40, 180, 160), BROWN),
                                        ("rectangle", (110, 90, 120, 100), (255, 255, 255))])
        Image.fromarray(picture).save(self.root / "sheet.png")
        folder = self.root / "props"
        code, said = quietly(cli.main, ["sheets", "cut", str(self.root / "sheet.png"), "-o", str(folder)])
        self.assertEqual(code, 0, said)
        entry = sheets.read_manifest(folder)["props"][0]
        x0, y0 = entry["box"][:2]

        def prop():
            return np.array(Image.open(folder / "prop_01.png").convert("RGBA"))

        before = prop()
        code, said = quietly(cli.main, ["sheets", "check", str(folder)])
        self.assertIn("look:", said)
        look = json.loads((folder / "check.json").read_text(encoding="utf-8"))["look"]
        self.assertEqual(len(look), 1, said)
        x, y = look[0]["open"]
        self.assertTrue(110 <= x + x0 < 120 and 90 <= y + y0 < 100, look)
        self.assertTrue((folder / "patches.png").is_file())
        code, said = quietly(cli.main, ["sheets", "fix", str(folder), "prop_01", "--open", f"{x},{y}"])
        self.assertEqual(code, 0, said)
        after = prop()
        self.assertEqual(int(on_sheet(entry, after, 115, 95)[3]), 0, "the gap stayed filled")
        ys, xs = np.nonzero((before != after).any(axis=2))
        self.assertTrue(105 <= xs.min() + x0 and xs.max() + x0 < 125 and 85 <= ys.min() + y0
                        and ys.max() + y0 < 105, "paint away from the spot changed")
        code, said = quietly(cli.main, ["sheets", "check", str(folder)])
        self.assertEqual(json.loads((folder / "check.json").read_text(encoding="utf-8"))["look"], [], said)
        self.assertFalse((folder / "patches.png").is_file())
        holed = after.copy()                                  # paint that went missing comes back
        holed[65 - y0:75 - y0, 140 - x0:150 - x0, 3] = 0
        Image.fromarray(holed, "RGBA").save(folder / "prop_01.png")
        code, said = quietly(cli.main, ["sheets", "fix", str(folder), "prop_01", "--keep", f"{145 - x0},{70 - y0}"])
        self.assertEqual(code, 0, said)
        np.testing.assert_array_equal(prop(), after)
        for bad in (["--open", "3,3"], ["--open", "900,900"], []):
            code, said = quietly(cli.main, ["sheets", "fix", str(folder), "prop_01"] + bad)
            self.assertEqual(code, 2, said)
            self.assertIn("error:", said)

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

    def test_a_neighbours_floor_shadow_does_not_become_paint(self):
        """A broad shadow reaches past the line between two things, or into the crop of one that stands clear
        of its owner. Cut off there it came out as paint: a faint patch, or a white cloud over the prop."""
        above = shaded(360, 580, [(180, 190, 110, 22, 0.35), (180, 540, 60, 9, 0.34)],
                       [("ellipse", (80, 40, 280, 190), RED), ("rectangle", (170, 265, 190, 540), BROWN),
                        ("ellipse", (165, 225, 195, 269), GREY), ("rectangle", (110, 295, 250, 355), BROWN)])
        beside = shaded(640, 360, [(150, 262, 150, 14, 0.6), (360, 300, 40, 14, 0.34)],
                        [("ellipse", (70, 100, 230, 260), RED), ("ellipse", (330, 240, 390, 300), GREY)])
        for method in ("auto", "drawn"):
            props, _ = sheets.cut(above, method=method)
            self.assertEqual(len(props), 2)
            top = props[1]["box"][1] + np.nonzero(props[1]["figure"][..., 3].any(axis=1))[0][0]
            self.assertGreaterEqual(top, 221, f"{method}: the shadow from above is in the figure")
            props, _ = sheets.cut(beside, method=method)
            self.assertEqual(len(props), 2)
            left = props[1]["box"][0] + np.nonzero(props[1]["figure"][..., 3].any(axis=0))[0][0]
            self.assertGreaterEqual(left, 322, f"{method}: the shadow from beside is in the figure")
        # on one floor a faint shadow runs into a neighbour's dark one: this object keeps its own
        level = shaded(640, 360, [(150, 262, 150, 14, 0.6), (330, 262, 50, 14, 0.2)],
                       [("ellipse", (70, 100, 230, 260), RED), ("rectangle", (300, 120, 360, 260), GREY)])
        props, _ = sheets.cut(level)
        x0, y0 = props[1]["box"][:2]
        for x in (290, 370):
            self.assertGreater(props[1]["shadow"][262 - y0, x - x0, 3], 10, f"its floor shadow is gone at x {x}")

    def test_a_soft_plume_of_its_own_is_not_taken_for_a_neighbours_shadow(self):
        smoke = shaded(360, 460, [(180, 302, 30, 110, 0.3), (180, 420, 80, 10, 0.34)],
                       [("ellipse", (120, 300, 240, 420), RED)])         # densest where it rises, pale above
        props, _ = sheets.cut(smoke)
        figure, top = props[0]["figure"], props[0]["box"][1]
        self.assertGreater((figure[:295 - top, :, 3] > 128).sum(), 1000, "the plume was thrown away")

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

    def test_a_spin_turns_about_the_middle_on_the_same_floor_line(self):
        figure = np.zeros((120, 200, 4), np.uint8)
        figure[20:90, 30:170] = (150, 90, 40, 255)                      # a chest
        figure[90:100, 145:165] = (250, 190, 40, 255)                   # a coin at its foot, off to one side
        Image.fromarray(figure).save(self.root / "chest.png")
        puppet, rig = sheets.load_prop(self.root / "chest.png")
        self.assertEqual(rig["anchor"], [155.0, 100])                   # it stands on the coin
        spin = puppet.animate("spin", shadow=False)
        middles, floors = [], []
        for frame in spin.frames:
            ys, xs = np.nonzero(frame[..., 3] > 128)
            middles.append((xs.min() + xs.max() + 1) / 2 - spin.anchor[0])
            floors.append(ys.max() + 1 - spin.anchor[1])
        self.assertAlmostEqual(middles[0], 100 - 155, delta=1)          # the first frame is the prop as it is
        self.assertLess(np.ptp(middles), 2, "it swings from side to side")
        self.assertAlmostEqual(floors[0], 0, delta=1)
        self.assertLess(max(floors), 2, "it sinks through the floor")

    def test_reading_order_goes_by_rows(self):
        boxes = [(300, 20, 340, 90), (20, 200, 90, 260), (20, 30, 80, 80), (200, 190, 260, 250)]
        self.assertEqual(sheets.reading_order(boxes), [2, 0, 1, 3])


if __name__ == "__main__":
    unittest.main()
