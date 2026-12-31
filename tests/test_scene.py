"""puppet.scene: scene files, the built page, the loops inside it and the still preview.

Every picture is drawn here; nothing is downloaded and no browser is needed.
"""

import base64
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "kit"))

from puppet import cli, living, matte, scene   # noqa: E402
from puppet.files import load_picture          # noqa: E402

LAMP = {"size": [640, 160], "regions": [{"name": "lamp", "kind": "glow", "box": [180, 40, 44, 44]},
                                        {"name": "flag", "kind": "cloth", "box": [380, 40, 60, 44],
                                         "anchor": "left"}]}


def chibi(folder, name, facing="right", arms=True):
    """A small flat chibi on white, with its rig (without arm parts if it cannot wave)."""
    im = Image.new("RGB", (200, 240), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for foot in ((64, 194, 96, 222), (104, 194, 136, 222)):
        d.ellipse(foot, fill=(92, 60, 40))
    d.rounded_rectangle((70, 128, 130, 206), 18, fill=(58, 108, 180))
    d.line((76, 142, 44, 180), fill=(214, 150, 108), width=14)
    d.line((124, 142, 156, 180), fill=(214, 150, 108), width=14)
    d.ellipse((50, 40, 150, 138), fill=(238, 186, 146))
    d.pieslice((46, 22, 154, 112), 180, 360, fill=(196, 66, 58))
    for eye in ((76, 82, 90, 102), (110, 82, 124, 102)):
        d.ellipse(eye, fill=(42, 30, 32))
    im.save(folder / f"{name}.png")
    square = [[0, 0], [1, 0], [1, 1], [0, 1]]

    def box(x0, y0, x1, y1):
        return [[x0 + (x1 - x0) * u, y0 + (y1 - y0) * v] for u, v in square]
    rig = {"size": [200, 240], "view": "three_quarter", "facing": facing, "anchor": [100, 222], "height": 200,
           "parts": [{"name": "body", "role": "body", "pivot": [100, 200]},
                     {"name": "head", "role": "head", "pivot": [100, 134], "polygon": box(44, 20, 156, 138)},
                     {"name": "arm_left", "role": "arm", "side": "left", "pivot": [76, 142],
                      "polygon": [[70, 134], [84, 148], [48, 192], [34, 178]]},
                     {"name": "arm_right", "role": "arm", "side": "right", "pivot": [124, 142],
                      "polygon": [[130, 134], [116, 148], [152, 192], [166, 178]]},
                     {"name": "foot_left", "role": "foot", "side": "left", "pivot": [80, 198],
                      "polygon": box(60, 190, 98, 226)},
                     {"name": "foot_right", "role": "foot", "side": "right", "pivot": [120, 198],
                      "polygon": box(102, 190, 140, 226)}],
           "eyes": [{"center": [83, 92], "radius": [9, 11]}, {"center": [117, 92], "radius": [9, 11]}]}
    rig["parts"] = [part for part in rig["parts"] if arms or part["role"] != "arm"]
    (folder / f"{name}.rig.json").write_text(json.dumps(rig), encoding="utf-8")


def layers(folder):
    y, x = np.mgrid[0:160, 0:400]
    sky = np.dstack([70 + y // 2, 140 + x // 8, np.full_like(x, 230)]).astype(np.uint8)
    Image.fromarray(sky).save(folder / "sky.png")
    town = Image.new("RGBA", (640, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(town)
    for left in range(10, 620, 130):
        d.rectangle((left, 70, left + 60, 130), fill=(226, 200, 160, 255))
        d.polygon([(left - 8, 70), (left + 30, 38), (left + 68, 70)], fill=(168, 80, 60, 255))
    d.ellipse((190, 50, 214, 74), fill=(214, 150, 60, 255))
    d.ellipse((196, 55, 208, 69), fill=(255, 224, 130, 255))     # a glow needs a brighter heart
    for i in range(6):
        stripe = (230, 80, 80, 255) if i % 2 else (250, 240, 220, 255)
        d.rectangle((384 + 8 * i, 48, 392 + 8 * i, 76), fill=stripe)
    town.save(folder / "town.png")
    walk = Image.new("RGBA", (640, 40), (190, 130, 76, 255))
    d = ImageDraw.Draw(walk)
    for left in range(0, 640, 48):
        d.line((left, 0, left, 40), fill=(120, 78, 44, 255), width=2)
    walk.save(folder / "walkway.png")
    front = Image.new("RGBA", (720, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(front)
    for left in range(20, 720, 150):
        d.ellipse((left, 146, left + 50, 175), fill=(52, 116, 62, 255))
    front.save(folder / "front.png")
    card = Image.new("RGBA", (36, 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rectangle((6, 4, 30, 20), fill=(255, 196, 206, 255), outline=(150, 80, 90, 255))
    d.ellipse((15, 9, 21, 15), fill=(210, 60, 70, 255))
    card.save(folder / "postcard.png")


def the_scene():
    return {"title": "Test <walk> </script>", "view": [320, 160], "ground": 140, "walk": [20, 620],
            "sprite_scale": 1.5,
            "layers": [{"image": "sky.png", "depth": 0.1}, {"image": "town.png", "living": "town.living.json"},
                       {"image": "walkway.png", "y": 120}, {"image": "front.png", "depth": 1.3}],
            "player": {"picture": "hero.png", "height": 60, "x": 90},
            "residents": [{"name": "Pip", "picture": "pip.png", "x": 250, "height": 50,
                           "lines": ["Hi </script> there.", "Bye."]},
                          {"name": "Bo", "picture": "bo.png", "x": 430}],
            "areas": [{"x": 300, "name": "Far end"}, {"x": 0, "name": "Start", "note": "here"}],
            "flyer": {"image": "postcard.png", "spots": [[200, 60]], "messages": ["Hello."]},
            "particles": [{"style": "petals", "count": 5}]}


def decode(uri):
    assert uri.startswith("data:image/webp;base64,"), uri[:40]
    return np.array(Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGBA"))


def frame_of(grid, atlases, i, w, h):
    u = grid["seq"][i]
    sheet, j = atlases[u // grid["per"]], u % grid["per"]
    x, y = j % grid["cols"] * w, j // grid["cols"] * h
    return sheet[y:y + h, x:x + w]


def quiet(function, *args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        result = function(*args)
    return result, out.getvalue() + err.getvalue()


class Workspace(unittest.TestCase):
    """One built scene shared by the tests (building renders the characters)."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        layers(cls.folder)
        chibi(cls.folder, "hero")
        chibi(cls.folder, "pip", facing="left")
        chibi(cls.folder, "bo", arms=False)
        (cls.folder / "town.living.json").write_text(json.dumps(LAMP), encoding="utf-8")
        (cls.folder / "scene.json").write_text("// a comment\n" + json.dumps(the_scene()), encoding="utf-8")
        cls.scene = scene.load(cls.folder / "scene.json")
        cls.notes = []
        cls.page = scene.build(cls.scene, cls.folder / "game", log=cls.notes.append).read_text(encoding="utf-8")
        cls.data = json.loads(cls.page.split('type="application/json">', 1)[1].split("</script>", 1)[0])

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()


class TestSceneFile(Workspace):
    def test_defaults_and_order(self):
        s = self.scene
        self.assertEqual(s["world"], 640)
        self.assertEqual(s["walk"], [20.0, 620.0])
        self.assertEqual([a["name"] for a in s["areas"]], ["Start", "Far end"])
        self.assertEqual(s["player"]["speed"], 90.0)
        self.assertEqual(s["residents"][0]["ground"], 140)
        self.assertEqual([layer["front"] for layer in s["layers"]], [False, False, False, True])
        self.assertEqual(s["text"]["center"], "Center view")

    def test_missing_pictures_are_listed_together(self):
        data = the_scene()
        data["layers"][0]["image"] = "no_sky.png"
        data["residents"][0]["picture"] = "nobody.png"
        with self.assertRaises(FileNotFoundError) as caught:
            scene.validate(data, self.folder)
        self.assertIn("no_sky.png", str(caught.exception))
        self.assertIn("nobody.png", str(caught.exception))

    def test_mistakes_are_named(self):
        for change, words in (({"layres": []}, "unknown key"), ({"walk": [0, 9000]}, "walk"),
                              ({"layers": [{"image": "sky.png", "depth": 9}]}, "depth"),
                              ({"particles": [{"style": "rain"}]}, "style"),
                              ({"player": {"picture": "hero.png", "height": "tall"}}, "height"),
                              ({"text": {"centre": "Centre"}}, "unknown key")):
            data = {**the_scene(), **change}
            with self.subTest(change=change), self.assertRaises(ValueError) as caught:
                scene.validate(data, self.folder)
            self.assertIn(words, str(caught.exception))

    def test_init_starter_follows_the_art_contract(self):
        folder = self.folder / "new"
        scene.init(folder, log=lambda *a: None)
        data = living.read_json((folder / "scene.json").read_text(encoding="utf-8"))
        self.assertEqual([layer["image"] for layer in data["layers"]],
                         ["sky.png", "far.png", "town.png", "walkway.png", "front.png"])
        with self.assertRaises(FileNotFoundError):       # valid, only the paintings are missing
            scene.validate(data, folder)
        with self.assertRaises(ValueError):
            scene.init(folder, log=lambda *a: None)

    def test_a_letter_without_messages_speaks_the_scenes_language(self):
        data = the_scene()
        del data["flyer"]["messages"]
        data["text"] = {"caught": "Une carte pour toi !"}
        self.assertEqual(scene.validate(data, self.folder)["flyer"]["messages"], ["Une carte pour toi !"])

    def test_shipped_sample_scene_is_well_formed(self):
        path = ROOT / "samples" / "scene" / "scene.json"
        data = living.read_json(path.read_text(encoding="utf-8"))
        try:
            checked = scene.validate(data, path.parent)
        except FileNotFoundError as error:               # the art may not be there; the fields still must be
            self.assertIn("missing", str(error))
        else:
            self.assertGreaterEqual(checked["world"], 2000)
            for layer in checked["layers"]:              # loops drawn for another size would miss their mark
                if layer["living"]:
                    with Image.open(layer["path"]) as painting:
                        self.assertEqual(living.load(layer["living"]["spec"])["size"], list(painting.size))


class TestPage(Workspace):
    def test_page_is_one_file_with_everything_inside(self):
        self.assertNotIn("http://", self.page)
        self.assertNotIn("https://", self.page)
        self.assertNotIn("<link", self.page)
        self.assertNotIn(" src=", self.page)
        self.assertNotIn("__DATA__", self.page)
        self.assertNotIn("__RUNTIME__", self.page)
        self.assertEqual(self.page.count("</script>"), 2)        # text in the scene cannot close a script
        self.assertIn("Test &lt;walk&gt;", self.page)
        self.assertEqual(self.data["residents"][0]["lines"][0], "Hi </script> there.")

    def test_layers_are_the_very_pixels(self):
        for layer, name in zip(self.data["layers"], ("sky", "town", "walkway", "front")):
            original = np.array(Image.open(self.folder / f"{name}.png").convert("RGBA"))
            self.assertTrue(np.array_equal(decode(layer["src"]), original), name)
        self.assertEqual(self.data["world"], 640)

    def test_the_resting_sprite_is_the_painting(self):
        sprite = self.data["player"]
        figure = load_picture(self.folder / "hero.png")["figure"]
        k = 60 * 1.5 / 200
        small = matte.resize(figure, (round(200 * k), round(240 * k)))
        clip = sprite["clips"]["idle"]
        first = frame_of(clip, [decode(a) for a in clip["atlases"]], 0, clip["w"], clip["h"])
        # where pixel (0, 0) of the scaled painting lies in the frame: the two anchors coincide
        anchor = [100 * small.shape[1] / 200, 222 * small.shape[0] / 240]
        x, y = np.round(np.subtract(clip["anchor"], anchor)).astype(int) + 60

        def on_canvas(picture, left, top):
            canvas = np.zeros((300, 300, 4))
            canvas[top:top + picture.shape[0], left:left + picture.shape[1]] = picture
            return canvas[..., :3] * canvas[..., 3:] / 255
        painting, frame = on_canvas(small, x, y), on_canvas(first, 60, 60)
        self.assertLessEqual(np.abs(painting - frame).max(), 4.0)
        self.assertAlmostEqual(sprite["draw"], 1 / 1.5, places=2)

    def test_clips_facing_and_shadow(self):
        player, friend = self.data["player"], self.data["residents"][0]
        self.assertEqual(sorted(player["clips"]), ["cheer", "idle", "walk"])
        self.assertEqual(sorted(friend["clips"]), ["idle", "wave"])
        self.assertEqual(sorted(self.data["residents"][1]["clips"]), ["hop", "idle"])     # no arms
        self.assertEqual((player["facing"], friend["facing"]), (1, -1))
        walk = player["clips"]["walk"]
        frames = [frame_of(walk, [decode(a) for a in walk["atlases"]], i, walk["w"], walk["h"])
                  for i in range(len(walk["seq"]))]
        self.assertGreater(np.abs(frames[0].astype(int) - frames[3]).max(), 100)
        self.assertGreater(player["shadow"], 5)           # no painted floor shadow here: one is drawn
        x, y, side, _ = player["portrait"]
        self.assertTrue(0 <= x and 0 <= y and 20 < side)

    def test_living_patches_rebuild_the_loop(self):
        layer = self.data["layers"][1]
        rgba = np.array(Image.open(self.folder / "town.png").convert("RGBA"))
        expected = living.frames(rgba, LAMP, 4.0, 12)
        self.assertEqual(len(layer["patches"]), 2)
        sheets = [[decode(a) for a in p["atlases"]] for p in layer["patches"]]
        for i in (0, 7, 25):
            frame = rgba.copy()
            for patch, atlases in zip(layer["patches"], sheets):
                x, y, w, h = patch["box"]
                frame[y:y + h, x:x + w] = frame_of(patch, atlases, i, w, h)
            self.assertTrue(np.array_equal(frame, expected[i]), f"frame {i}")
        self.assertFalse(np.array_equal(expected[0], expected[12]))


class TestPieces(unittest.TestCase):
    def test_pack_keeps_each_frame_once_within_the_limit(self):
        frames = [np.full((10, 12, 4), v % 7, np.uint8) for v in range(20)]
        atlases, cols, per, seq = scene.pack(frames, limit=30)
        self.assertEqual(len(seq), 20)
        self.assertEqual(max(seq), 6)
        self.assertTrue(all(a.shape[0] <= 30 and a.shape[1] <= 30 for a in atlases))
        for i, frame in enumerate(frames):
            sheet, j = atlases[seq[i] // per], seq[i] % per
            y, x = j // cols * 10, j % cols * 12
            self.assertTrue(np.array_equal(sheet[y:y + 10, x:x + 12], frame))

    def test_scale_rig_keeps_places(self):
        rig = {"size": [100, 200], "anchor": [50, 190], "height": 180, "fx": [], "sparkles": False,
               "eyes": [{"center": [40, 60], "radius": [4, 6]}], "glows": [{"center": [10, 10], "radius": 8}],
               "parts": [{"name": "body", "role": "body", "pivot": [50, 150]}]}
        small = scene.scale_rig(rig, (50, 100))
        self.assertEqual(small["size"], [50, 100])
        self.assertEqual(small["anchor"], [25, 95])
        self.assertEqual(small["height"], 90)
        self.assertEqual(small["eyes"][0]["radius"], [2, 3])
        self.assertEqual(small["glows"][0]["radius"], 4)
        self.assertEqual(rig["anchor"], [50, 190])

    def test_only_a_layer_meant_to_span_the_walk_is_called_too_narrow(self):
        def clear(size, *paint):
            picture = Image.new("RGBA", size, (0, 0, 0, 0))
            for kind, box in paint:
                getattr(ImageDraw.Draw(picture), kind)(box, fill=(150, 110, 70, 255))
            return picture

        cases = [(False, "sails", clear((100, 100), ("line", (15, 15, 85, 85)), ("line", (15, 85, 85, 15)))),
                 (False, "sails cut close", clear((100, 100), ("line", (0, 0, 99, 99)), ("line", (0, 99, 99, 0)))),
                 (True, "planks that stop short", clear((200, 40), ("rectangle", (0, 10, 199, 39)))),
                 (True, "narrow hills", clear((200, 160), ("ellipse", (20, 90, 180, 200)))),
                 (True, "a narrow sky", Image.new("RGB", (200, 100), (120, 180, 240)))]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "layer.png"
            layer = {"path": path, "depth": 1.0, "x": 0.0, "y": 0.0, "front": False, "drift": 0.0,
                     "drift_seconds": 80.0, "living": None}
            for warns, what, picture in cases:
                picture.save(path)
                notes = []
                scene._layer({"view": [320, 160], "world": 640.0}, layer, notes.append)
                self.assertEqual(any("at both ends" in note for note in notes), warns, what)

    def test_sample_walkway_is_whole(self):
        folder = ROOT / "samples" / "scene"
        if not (folder / "walkway.png").is_file():
            self.skipTest("the sample art is not here")
        data = living.read_json((folder / "scene.json").read_text(encoding="utf-8"))
        layer = next(layer for layer in data["layers"] if layer["image"] == "walkway.png")
        with Image.open(folder / "walkway.png") as picture:
            alpha = np.array(picture.convert("RGBA"))[..., 3]
        self.assertEqual(int((alpha[0] > 0).sum()), 0, "grass and flowers are cut off at the top edge")
        self.assertEqual(layer["y"] + alpha.shape[0], data["view"][1], "it no longer ends at the view's bottom")

    def test_sample_robot_keeps_its_name(self):
        data = living.read_json((ROOT / "samples" / "scene" / "scene.json").read_text(encoding="utf-8"))
        robot = next(r for r in data["residents"] if r["picture"].endswith("robot.png"))
        self.assertEqual(robot["name"], "Bolt")


# runtime.js in Node with a make-believe page: enough of the DOM to run the walk and read the card
PRETEND_PAGE = r"""
const fs = require("fs");
const [runtime, input] = process.argv.slice(2);
const {data, size, steps} = JSON.parse(fs.readFileSync(input, "utf8"));
const none = () => {};
const brush = new Proxy({}, {get: () => () => ({addColorStop: none}), set: () => true});
const element = () => ({textContent: "", hidden: false, on: {}, classList: {add: none, remove: none, toggle: none},
  style: {setProperty(key, value) { this[key] = value; }}, getContext: () => brush, appendChild: none,
  getBoundingClientRect: () => ({left: 0, top: 0, width: 0, height: 0, bottom: 0}),
  addEventListener(type, heard) { this.on[type] = heard; }});
const byId = {}, $ = (id) => byId[id] || (byId[id] = element());
$("scene-data").textContent = JSON.stringify(data);
global.document = {getElementById: $, documentElement: element(), body: element(), addEventListener: none};
global.window = {innerWidth: size[0], innerHeight: size[1], devicePixelRatio: 1, addEventListener: none};
global.Image = class { set src(_) { this.width = 36; this.height = 24; queueMicrotask(() => this.onload()); } };
const frames = [];
global.requestAnimationFrame = (frame) => frames.push(frame);
require(runtime);
setTimeout(() => {
  let now = 0;
  const read = () => ({...window.chibiScene.state(), ui: +document.documentElement.style["--s"],
    text: $("card-text").textContent, button: $("action").textContent});
  const out = [{...read(), seen: []}];
  for (const [step, seconds] of steps) {
    if (step === "press") $("action").on.click();
    const seen = new Set();
    for (let i = 0; i < 20 * (seconds || 0); i++) { frames.shift()((now += 50)); seen.add(read().card); }
    out.push({...read(), seen: [...seen]});
  }
  console.log(JSON.stringify(out));
}, 20);
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestRuntime(Workspace):
    def run_page(self, x, spot, steps=(), size=(1280, 720), view=(1080, 540)):
        """A 3000 px walk through areas A, B and C with the postcard at `spot` and the player at x."""
        data = json.loads(json.dumps(self.data))
        data.update(view=list(view), world=3000, walk=[60, 2940], layers=[], residents=[], particles=[],
                    areas=[{"x": 0, "name": "A", "note": ""}, {"x": 800, "name": "B", "note": "Fruit"},
                           {"x": 1950, "name": "C", "note": ""}])
        data["player"].update(x=x, speed=900)
        data["flyer"]["spots"] = [[spot, 190]]
        (self.folder / "pretend.js").write_text(PRETEND_PAGE, encoding="utf-8")
        given = {"data": data, "size": list(size), "steps": list(steps)}
        (self.folder / "pretend.json").write_text(json.dumps(given), encoding="utf-8")
        done = subprocess.run([shutil.which("node"), str(self.folder / "pretend.js"),
                               str(ROOT / "kit" / "scene" / "runtime.js"), str(self.folder / "pretend.json")],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_card_holds_still_while_the_player_does(self):
        # the postcard bobs to and fro about a place just at the edge of "near"
        after = self.run_page(1375, 1900, [("wait", 30)])[1]
        self.assertEqual(len(after["seen"]), 1, after["seen"])

    def test_the_button_goes_where_the_card_says(self):
        start, there = self.run_page(100, 2450, [("press", 6)])
        self.assertEqual((start["text"], start["button"]), ("Last seen near C.", "Stroll to C"))
        self.assertAlmostEqual(there["x"], 2450, delta=1)
        self.assertEqual(there["button"], "Catch it")

    def test_the_card_never_sends_you_to_where_you_are(self):
        here, caught = self.run_page(1000, 1900, [("press", 6)])
        self.assertEqual((here["area"], here["text"], here["button"]), ("B", "Fruit", "Catch it"))
        self.assertEqual(caught["letters"], 1)

    def test_words_keep_their_size_whatever_the_view_height(self):
        for size in ((1280, 720), (1000, 850), (390, 844)):
            small = self.run_page(100, 2450, size=size)[0]
            large = self.run_page(100, 2450, size=size, view=(1920, 1080))[0]
            self.assertAlmostEqual(large["ui"], small["ui"], places=3, msg=str(size))
            self.assertGreaterEqual(large["ui"], 0.95, str(size))


class TestPreviewAndCommands(Workspace):
    def test_preview_places_layers_by_depth(self):
        picture = np.array(scene.preview(self.scene, at=300, log=lambda *a: None)).astype(int)
        self.assertEqual(picture.shape, (160, 320, 3))
        sky = np.array(Image.open(self.folder / "sky.png").convert("RGB")).astype(int)
        left = round(320 / 2 - 400 / 2 - (300 - 640 / 2) * 0.1)          # nothing stands at the top
        self.assertTrue(np.array_equal(picture[2, :], sky[2, -left:-left + 320]))

    def test_commands(self):
        out = self.folder / "cli"
        code, text = quiet(cli.main, ["scene", "preview", str(self.folder), "-o", str(out / "p.png"), "--guides"])
        self.assertEqual(code, 0, text)
        self.assertTrue((out / "p.png").is_file())
        code, text = quiet(cli.main, ["scene", "build", str(self.folder / "scene.json"), "-o", str(out)])
        self.assertEqual(code, 0, text)
        self.assertIn("works from the file", text)
        self.assertIn("catch the postcard", text)
        self.assertTrue((out / "index.html").is_file())
        code, text = quiet(cli.main, ["scene", "build", str(self.folder / "nowhere")])
        self.assertEqual(code, 2, text)
        self.assertIn("scene init", text)
        code, text = quiet(cli.main, ["scene"])
        self.assertEqual(code, 0, text)

    def test_build_speaks_of_the_postcard_only_when_there_is_one(self):
        data = the_scene()
        del data["flyer"]
        data["residents"] = []
        (self.folder / "quiet.json").write_text(json.dumps(data), encoding="utf-8")
        code, text = quiet(cli.main, ["scene", "build", str(self.folder / "quiet.json"), "-o",
                                      str(self.folder / "quiet")])
        self.assertEqual(code, 0, text)
        self.assertIn("drag the sky", text)
        self.assertNotIn("postcard", text)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_runtime_parses(self):
        done = subprocess.run([shutil.which("node"), "--check", str(ROOT / "kit" / "scene" / "runtime.js")],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
