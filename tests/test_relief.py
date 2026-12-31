"""python3 -m unittest tests.test_relief      3D from one painting (pictures made here, no network)"""
import contextlib
import io
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'kit'))

from puppet import cli, export, matte, relief
from puppet.files import load_picture, load_rig

INK = (60, 40, 40)
SKIN = (240, 198, 168)
BACKDROP = (255, 255, 255)

RIG = {"size": [240, 300], "anchor": [120, 280], "height": 232,
       "eyes": [{"center": [100.5, 110], "radius": [5.5, 8]}, {"center": [139.5, 110], "radius": [5.5, 8]}],
       "parts": [{"name": "body", "role": "body", "pivot": [120, 230]},
                 {"name": "head", "role": "head", "pivot": [120, 158],
                  "polygon": [[62, 46], [178, 46], [178, 162], [62, 162]]},
                 {"name": "staff", "role": "item", "pivot": [72, 214],
                  "polygon": [[28, 52], [62, 52], [90, 264], [68, 268]]}]}


# open a page in headless Chromium and take a picture of it: node -e SHOOT url out.png width height
SHOOT = """
const { chromium } = require('playwright');
(async () => {
  const [url, out, width, height] = process.argv.slice(1);
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader',
                                                 '--enable-unsafe-swiftshader'] });
  const page = await browser.newPage({ viewport: { width: +width, height: +height } });
  await page.goto(url);
  await page.waitForFunction('window.reliefReady');
  await page.screenshot({ path: out });
  await browser.close();
})().catch(error => { console.error(error); process.exit(1); });
"""


def paint(path):
    """A small chibi holding a staff, drawn at twice its size so the edges come out soft like paint."""
    im = Image.new('RGB', (480, 600), BACKDROP)
    d = ImageDraw.Draw(im)

    def oval(box, fill):
        d.ellipse([v * 2 for v in box], fill=fill, outline=INK, width=4)

    def shape(points, fill):
        points = [(x * 2, y * 2) for x, y in points]
        d.polygon(points, fill=fill)
        d.line(points + points[:1], fill=INK, width=4, joint='curve')

    oval((82, 258, 118, 280), (120, 80, 60))
    oval((122, 258, 158, 280), (120, 80, 60))
    shape([(95, 222), (145, 222), (144, 266), (96, 266)], (80, 90, 120))
    shape([(92, 165), (68, 208), (80, 220), (104, 182)], SKIN)
    shape([(148, 165), (172, 208), (160, 220), (136, 182)], SKIN)
    shape([(95, 155), (145, 155), (152, 234), (88, 234)], (90, 160, 170))
    oval((65, 55, 175, 162), SKIN)
    oval((95, 102, 106, 118), (50, 35, 30))
    oval((134, 102, 145, 118), (50, 35, 30))
    shape([(72, 84), (84, 58), (120, 50), (162, 60), (170, 90), (120, 70)], (150, 90, 50))
    shape([(42, 72), (50, 70), (82, 262), (74, 263)], (150, 110, 60))
    oval((36, 58, 58, 80), (240, 200, 60))
    oval((64, 204, 84, 224), SKIN)                                    # the hand, over the staff
    oval((156, 204, 176, 224), SKIN)
    im.resize((240, 300), Image.LANCZOS).save(path)


def body_front_turned_away(model, yaw):
    """The share of the body's front triangles that face away once turned: walls seen from behind."""
    piece = model.pieces['body'][0]
    tris = np.concatenate([model.solid, model.soft])
    mine = tris[((tris >= piece.start) & (tris < piece.stop)).all(axis=1)]
    p = relief.turned(model, yaw)[0][mine]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    return float((e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0] > 1e-9).mean())


class ReliefTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.path, cls.rigfile = cls.dir / 'hero.png', cls.dir / 'hero-rig.json'
        paint(cls.path)
        cls.rigfile.write_text(json.dumps(RIG))
        cls.picture = load_picture(str(cls.path))
        cls.rig = load_rig(str(cls.path), cls.picture['figure'], str(cls.rigfile), 'front', None)[0]
        cls.model = relief.build(cls.picture['figure'], cls.rig)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_head_on_it_is_the_painting(self):
        figure, backdrop = self.picture['figure'], self.picture['backdrop']
        seen = relief.render(self.model, backdrop=backdrop).astype(int)
        off = np.abs(seen - matte.compose(figure, None, backdrop).astype(int)).max(axis=2)
        self.assertLess(off.mean(), 0.1)
        self.assertLess((off > 8).mean(), 0.0005)
        painting = np.asarray(Image.open(self.path).convert('RGB'), int)
        self.assertLess(np.abs(seen - painting).max(axis=2).mean(), 0.6)

    def test_body_is_round_and_held_things_are_flat(self):
        m, H = self.model, self.model.height
        front, back = m.pieces['body']
        self.assertGreater((m.vertices[front, 2] - m.vertices[back, 2]).max(), 0.25 * H)
        front, back = m.pieces['staff']
        self.assertLess((m.vertices[front, 2] - m.vertices[back, 2]).max(), 0.03 * H)
        self.assertGreater((m.vertices[front, 2] - m.vertices[back, 2]).min(), 0.0)

    def test_turning_shows_depth_and_no_walls_or_holes(self):
        m = self.model
        points, _ = relief.turned(m, 30)
        front = m.pieces['body'][0]
        nose = front.start + np.argmin(np.hypot(m.vertices[front, 0] - 120, m.vertices[front, 1] - 125))
        self.assertGreater(points[nose, 0] - m.vertices[nose, 0], 0.08 * m.height)      # parallax
        deeper = relief.build(self.picture['figure'], self.rig, depth=1.6)
        for model in (m, deeper):
            for yaw in (-30, 30):
                self.assertLess(body_front_turned_away(model, yaw), 0.003)
        head = (self.picture['figure'][75:150, 66:, 3] > 128).sum(axis=1)                # widths head-on
        for yaw in (-30, 30):
            seen = relief.render(m, yaw, backdrop='#ff00ff')
            there = (np.abs(seen.astype(int) - (255, 0, 255)).max(axis=2) > 60)[75:150]
            for row, width in zip(there, head):
                runs, n = ndimage.label(row[50:])
                self.assertGreater(max(np.bincount(runs)[1:], default=0), 0.8 * width, n)

    def test_the_far_side_has_no_face(self):
        seen = relief.render(self.model, 180, backdrop='#ffffff').astype(int)
        for x in (100, 139):                                                             # mirrored eyes
            self.assertGreater(seen[110, x, 0], 110)

    def test_glb_is_a_complete_unlit_model(self):
        data = relief.glb_bytes(self.model, 'hero')
        self.assertEqual(struct.unpack('<4sII', data[:12]), (b'glTF', 2, len(data)))
        size, kind = struct.unpack('<I4s', data[12:20])
        self.assertEqual((kind, size % 4), (b'JSON', 0))
        doc = json.loads(data[20:20 + size])
        length, kind = struct.unpack('<I4s', data[20 + size:28 + size])
        blob = data[28 + size:]
        self.assertEqual((kind, length, length % 4), (b'BIN\0', len(blob), 0))
        self.assertIn('KHR_materials_unlit', doc['extensionsUsed'])
        for material in doc['materials']:
            self.assertIn('KHR_materials_unlit', material['extensions'])

        def view(index):
            v = doc['bufferViews'][index]
            return blob[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']]

        texture = Image.open(io.BytesIO(view(doc['images'][0]['bufferView'])))
        np.testing.assert_array_equal(np.asarray(texture.convert('RGBA')), self.model.atlas)
        triangles = 0
        for primitive in doc['meshes'][0]['primitives']:
            corners = doc['accessors'][primitive['attributes']['POSITION']]['count']
            accessor = doc['accessors'][primitive['indices']]
            kind = {5123: np.uint16, 5125: np.uint32}[accessor['componentType']]
            indices = np.frombuffer(view(accessor['bufferView']), kind)
            self.assertEqual(len(indices), accessor['count'])
            self.assertLess(indices.max(), corners)
            triangles += len(indices) // 3
        self.assertEqual(triangles, len(self.model.solid) + len(self.model.soft))

    def test_viewer_needs_nothing_from_outside(self):
        page = self.dir / 'page.html'
        relief.write_viewer(page, self.model, self.picture['backdrop'], title='<hero>')
        text = page.read_text(encoding='utf-8')
        self.assertIn('<title>&lt;hero&gt;</title>', text)
        for outside in ('http://', 'https://', '<link', '<script src', '@import', '__TITLE__', '__SCENE__',
                        '__MODEL__', '__COLOUR__'):
            self.assertNotIn(outside, text)

    def test_only_head_on_shows_the_painted_floor_shadow(self):
        """It has holes where the figure stood: every turned view, the back too, takes the filled one."""
        w, h = self.model.size
        painted, filled = (np.full((h, w, 4), c, np.uint8) for c in ((255, 0, 0, 255), (0, 0, 255, 255)))
        spins = []
        with mock.patch.object(export, 'save_webp', lambda path, animation, **_: spins.append(animation)):
            relief.turntable(self.dir / 'round.webp', self.model, 360, shadow=(painted, filled), frames=4)
        for frame, yaw in zip(spins[0].frames, (0, 90, 180, 270)):
            r, g, b = (frame[..., i].astype(int) for i in range(3))
            red, blue = (r > 200) & (g < 60) & (b < 60), (b > 200) & (r < 60) & (g < 60)
            self.assertEqual((bool(red.any()), bool(blue.any())), (yaw == 0, yaw != 0), yaw)

    def test_the_viewer_has_no_hole_in_the_floor_from_behind(self):
        node = shutil.which('node')
        there = "require('fs').accessSync(require('playwright').chromium.executablePath())"
        if not node or subprocess.run([node, '-e', there], capture_output=True).returncode:
            self.skipTest('no node with playwright and Chromium')
        floor = np.zeros_like(self.picture['figure'])
        floor[self.picture['figure'][..., 3] <= 8] = (255, 0, 0, 255)     # red, with a hole where it stood
        page, shot = self.dir / 'floor.html', self.dir / 'floor.png'
        relief.write_viewer(page, self.model, self.picture['backdrop'], floor)
        w, h = self.model.size
        address = page.as_uri() + '#idle=0&spin=1&yaw=180&ui=0&fit=picture'
        done = subprocess.run([node, '-e', SHOOT, address, str(shot), str(w), str(h)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        with Image.open(shot) as screen:
            seen = np.asarray(screen.convert('RGB'))
        self.assertEqual(seen.shape[:2], (h, w))
        self.assertGreater(int(((seen[..., 0] > 200) & (seen[..., 1] < 60)).sum()), 0.5 * w * h)
        self.assertLess(int((seen.min(axis=2) > 240).sum()), 20)        # no white patch beside the feet

    def test_command_writes_everything(self):
        out = self.dir / 'out'
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = cli.main(['relief', str(self.path), '--rig', str(self.rigfile), '-o', str(out),
                             '--turntable', '20'])
        self.assertEqual(code, 0)
        self.assertIn('Head-on it matches', said.getvalue())
        for name in ('hero.glb', 'hero.html', 'preview.png', 'hero_turntable.webp'):
            self.assertTrue((out / name).is_file(), name)
        with Image.open(out / 'hero_turntable.webp') as animation:
            self.assertGreater(animation.n_frames, 20)
        with contextlib.redirect_stdout(io.StringIO()) as said:                          # no rig at all
            self.assertEqual(cli.main(['relief', str(self.path), '-o', str(self.dir / 'auto')]), 0)
        self.assertIn('no rig', said.getvalue())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as why:
            code = cli.main(['relief', str(self.path), '--depth', '0', '-o', str(out)])
        self.assertEqual(code, 2)
        self.assertIn('--depth', why.getvalue())


if __name__ == '__main__':
    unittest.main()
