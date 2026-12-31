"""python3 -m unittest tests.test_wardrobe      paper doll (no key, no network, pictures made here)"""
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'kit'))

from puppet import cli, matte, motion, wardrobe
from puppet.files import load_picture
from puppet.puppet import Puppet

INK = (60, 40, 40)


class Art:
    """A picture drawn at twice its size on white, so that its edges come out soft like paint."""

    def __init__(self, w, h, mode='RGB'):
        self.size = (w, h)
        self.im = Image.new(mode, (w * 2, h * 2), (255, 255, 255) if mode == 'RGB' else (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def oval(self, box, fill, outline=INK, width=2):
        self.d.ellipse([v * 2 for v in box], fill=fill, outline=outline, width=width * 2)

    def shape(self, points, fill, outline=INK):
        points = [(x * 2, y * 2) for x, y in points]
        self.d.polygon(points, fill=fill)
        self.d.line(points + points[:1], fill=outline, width=4, joint='curve')

    def save(self, path):
        self.im.resize(self.size, Image.LANCZOS).save(path)


def paint_body(path):
    a = Art(240, 300)
    a.oval((82, 258, 118, 280), (120, 80, 60))
    a.oval((122, 258, 158, 280), (120, 80, 60))
    a.shape([(95, 222), (116, 222), (114, 265), (96, 265)], (230, 180, 150))
    a.shape([(124, 222), (145, 222), (144, 265), (126, 265)], (230, 180, 150))
    a.shape([(92, 165), (70, 210), (80, 220), (102, 180)], (235, 190, 160))
    a.shape([(148, 165), (170, 210), (160, 220), (138, 180)], (235, 190, 160))
    a.oval((66, 206, 84, 224), (235, 190, 160))
    a.oval((156, 206, 174, 224), (235, 190, 160))
    a.shape([(95, 155), (145, 155), (150, 232), (90, 232)], (90, 160, 170))
    a.oval((65, 55, 175, 160), (240, 198, 168))
    a.oval((95, 102, 106, 118), (50, 35, 30), width=1)
    a.oval((134, 102, 145, 118), (50, 35, 30), width=1)
    a.shape([(75, 80), (85, 59), (120, 50), (160, 60), (168, 88), (120, 68)], (150, 90, 50))
    a.save(path)


def paint_items(folder):
    a = Art(150, 140)                                                       # a tall pointed hat
    a.shape([(75, 5), (115, 108), (35, 108)], (80, 60, 160))
    a.oval((10, 98, 140, 130), (95, 72, 180))
    a.save(folder / 'hat.png')
    a = Art(150, 150)                                                       # a cape
    a.shape([(48, 10), (102, 10), (140, 130), (110, 120), (90, 142), (70, 122), (45, 140), (10, 128)],
            (190, 40, 50))
    a.save(folder / 'cape.png')
    a = Art(45, 165)                                                        # a sword, blade up
    a.shape([(22, 3), (31, 20), (30, 120), (15, 120), (14, 20)], (195, 205, 215))
    a.shape([(4, 118), (41, 118), (41, 127), (4, 127)], (220, 180, 60))
    a.shape([(18, 127), (27, 127), (27, 160), (18, 160)], (120, 70, 40))
    a.save(folder / 'sword.png')
    a = Art(110, 45)                                                        # two boots in one painting
    for x in (5, 60):
        boot = [(9, 4), (35, 4), (36, 26), (45, 35), (44, 42), (4, 42)]
        a.shape([(x + dx, dy) for dx, dy in boot], (60, 110, 70))
    a.save(folder / 'boots.png')
    a = Art(120, 95)                                                        # a shirt with sleeves
    a.shape([(31, 6), (89, 6), (114, 56), (99, 65), (85, 40), (89, 88), (31, 88), (35, 40), (21, 65),
             (6, 56)], (245, 150, 40))
    a.save(folder / 'shirt.png')
    a = Art(86, 30, 'RGBA')                                                 # glasses, already transparent
    for x in (5, 50):
        a.d.ellipse([v * 2 for v in (x, 4, x + 30, 28)], outline=(30, 30, 30, 255), width=6,
                    fill=(180, 220, 255, 70))
    a.d.line([(70, 28), (100, 28)], fill=(30, 30, 30, 255), width=6)
    a.save(folder / 'glasses.png')
    a = Art(80, 30)                                                         # a halo
    a.d.ellipse((10, 12, 150, 48), outline=(235, 190, 40), width=10)
    a.save(folder / 'halo.png')
    a = Art(200, 80)                                                        # a pair of wings
    a.shape([(95, 40), (10, 5), (25, 60), (80, 62)], (210, 225, 250))
    a.shape([(105, 40), (190, 5), (175, 60), (120, 62)], (210, 225, 250))
    a.save(folder / 'wings.png')


RIG = {'version': 1, 'size': [240, 300], 'view': 'front', 'facing': 'camera', 'anchor': [120, 278],
       'height': 225, 'parts': [
           {'name': 'head', 'role': 'head', 'pivot': [120, 156],
            'polygon': [[61, 46], [179, 46], [179, 159], [61, 159]]},
           {'name': 'arm_left', 'role': 'arm', 'side': 'left', 'pivot': [96, 167],
            'polygon': [[100, 161], [89, 161], [60, 205], [60, 228], [86, 229], [104, 181]]},
           {'name': 'arm_right', 'role': 'arm', 'side': 'right', 'pivot': [144, 167],
            'polygon': [[140, 161], [151, 161], [180, 205], [180, 228], [154, 229], [136, 181]]},
           {'name': 'foot_left', 'role': 'foot', 'side': 'left', 'pivot': [104, 252],
            'polygon': [[80, 250], [119, 250], [119, 282], [80, 282]]},
           {'name': 'foot_right', 'role': 'foot', 'side': 'right', 'pivot': [136, 252],
            'polygon': [[121, 250], [160, 250], [160, 282], [121, 282]]}],
       'eyes': [{'center': [100.5, 110], 'radius': [6.5, 8.5]},
                {'center': [139.5, 110], 'radius': [6.5, 8.5]}]}

ITEMS = {
    'hat': {'file': 'hat.png', 'at': [120, 28], 'role': 'hat'},
    'plume': {'file': 'hat.png', 'at': [120, 28]},                  # the same art, no role of its own
    'cape': {'file': 'cape.png', 'at': [120, 222], 'layer': 'behind', 'role': 'sway'},
    'sword': {'file': 'sword.png', 'at': [176, 167], 'rotate': 18, 'grip': [165, 214, 10]},
    'boots': {'file': 'boots.png', 'at': [120, 268], 'width': 90},
    'shirt': {'file': 'shirt.png', 'at': [120, 193]},
    'glasses': {'file': 'glasses.png', 'at': [120, 110]},
    'halo': {'file': 'halo.png', 'at': [120, 28], 'floats': True},
    'wings': {'file': 'wings.png', 'at': [120, 180], 'layer': 'behind', 'role': 'wing'}}

OUTFITS = {'ranger': ['cape', 'boots', 'shirt', 'hat', 'sword'], 'scholar': ['shirt', 'glasses', 'halo'],
           'angel': ['wings', 'plume']}


def quiet(*argv):
    """(exit code, what it printed) of a chibi.py command."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        paint_body(cls.folder / 'body.png')
        paint_items(cls.folder)
        (cls.folder / 'body.rig.json').write_text(json.dumps(RIG))
        cls.write('wardrobe.json', ITEMS, OUTFITS)
        cls.closet = wardrobe.load(cls.folder)
        cls.body = cls.closet.picture['figure']

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def write(cls, name, items, outfits, **more):
        data = {'base': 'body.png', 'rig': 'body.rig.json', 'items': items, 'outfits': outfits, **more}
        (cls.folder / name).write_text(json.dumps(data))
        return cls.folder / name

    def dress(self, *names):
        return wardrobe.dress(self.closet, names)

    def stamped(self, pup, name):
        """The item alone on the canvas the puppet works on (its margins included)."""
        paint, x, y, _ = wardrobe.placed(self.closet, name)
        left, top = pup.margin
        h, w = pup.solid.shape
        return wardrobe._stamp((h, w, 4), paint, x + left, y + top)

    def grown(self, pup):
        """The body painting on the canvas the puppet works on."""
        left, top = pup.margin
        out = np.zeros(pup.solid.shape + (4,), np.uint8)
        out[top:top + self.body.shape[0], left:left + self.body.shape[1]] = self.body
        return out

    def part_of_vertices(self, pup, mask, part, edge=8):
        """How much the mesh corners `edge` pixels inside `mask` (a canvas mask) follow `part`."""
        x0, y0 = pup.offset
        h, w = pup.figure.shape[:2]
        deep = ndimage.binary_erosion(mask[y0:y0 + h, x0:x0 + w], iterations=edge)
        at = np.clip(pup.verts.astype(int), 0, [w - 1, h - 1])
        hit = deep[at[:, 1], at[:, 0]]
        self.assertGreater(hit.sum(), 3)
        return pup.weights[hit, pup.mesh_names.index(part)]


class Looks(Base):
    def test_nothing_worn_is_the_painting(self):
        pup = self.dress()
        core = Puppet(self.body, self.closet.rig, self.closet.picture['shadow'])
        self.assertTrue(np.array_equal(pup.rest(), self.body))
        self.assertEqual(pup.margin, (0, 0))
        for clip in ('idle', 'walk', 'cast'):
            ours, theirs = pup.animate(clip, frames=4), core.animate(clip, frames=4)
            for a, b in zip(ours.frames, theirs.frames):
                self.assertTrue(np.array_equal(a, b), clip)
        shown = matte.compose(pup.rest(), self.closet.picture['shadow'], self.closet.picture['backdrop'])
        with Image.open(self.folder / 'body.png') as source:
            off = np.abs(shown.astype(int) - np.asarray(source.convert('RGB'))).max(axis=2)
        self.assertLessEqual(int(off[self.body[..., 3] > 0].max()), 2)      # paint is as it was
        self.assertLessEqual(int(off.max()), 8)                             # backdrop, but for faint ringing

    def test_a_lens_painted_on_white_is_a_hole_in_an_item(self):
        a = Art(80, 40)                                                 # glasses on white, heavy rims
        for x in (3, 43):
            a.oval((x, 3, x + 34, 37), (255, 255, 255), (20, 20, 20), width=6)
        a.d.line([(70, 40), (90, 40)], fill=(20, 20, 20), width=8)
        a.save(self.folder / 'specs.png')
        self.write('specs.json', {'specs': {'file': 'specs.png', 'at': [120, 110]}}, {})
        rest = wardrobe.dress(wardrobe.load(self.folder / 'specs.json'), ['specs']).rest()
        for x in (100, 140):                                            # the eyes show through them
            eye = (slice(106, 115), slice(x - 4, x + 5))
            self.assertTrue(np.array_equal(rest[eye], self.body[eye]), x)

    def test_an_item_is_only_moved_never_repainted(self):
        paint = wardrobe.placed(self.closet, 'hat')[0]
        self.assertTrue(np.array_equal(paint, wardrobe.art(self.closet, 'hat')))
        with Image.open(self.folder / 'hat.png') as picture:
            source = np.asarray(picture.convert('RGB')).astype(int)
        whole = load_picture(self.folder / 'hat.png', shadows=False)['figure']
        x0, y0 = wardrobe._box(whole[..., 3] > 0)[:2]                   # where the trimmed art sat
        ys, xs = np.nonzero(paint[..., 3] == 255)
        self.assertGreater(len(ys), 1000)
        self.assertLessEqual(int(np.abs(source[ys + y0, xs + x0] - paint[ys, xs, :3]).max()), 2)

    def test_rest_frame_is_the_painting_plus_the_items(self):
        pup = self.dress(*OUTFITS['ranger'])
        rest, body = pup.rest(), self.grown(pup)
        items = {n: self.stamped(pup, n) for n in OUTFITS['ranger']}
        touched = np.logical_or.reduce([i[..., 3] > 0 for i in items.values()])
        self.assertEqual(rest.shape, body.shape)
        self.assertTrue(np.array_equal(rest[~touched], body[~touched]))
        for name in ('hat', 'sword'):                   # where nothing else is, the item as painted
            others = [i[..., 3] > 0 for n, i in items.items() if n != name] + [body[..., 3] > 0]
            alone = (items[name][..., 3] == 255) & ~np.logical_or.reduce(others)
            self.assertGreater(alone.sum(), 100)
            self.assertLessEqual(int(np.abs(rest[alone].astype(int) - items[name][alone]).max()), 1, name)

    def test_an_item_that_glows_and_burns_is_still_the_painting_at_rest(self):
        torch = {**ITEMS['sword'], 'glows': [{'center': [183, 110], 'radius': 14, 'color': '#ffcc55'}],
                 'fx': [{'kind': 'flame', 'polygon': [[170, 90], [196, 90], [196, 130], [170, 130]]}]}
        closet = wardrobe.load(self.write('torch.json', {'torch': torch}, {}))
        pup = wardrobe.dress(closet, ['torch'])
        self.assertEqual((len(pup.rig['glows']), len(pup.rig['fx'])), (1, 1))
        still = pup.animate('rest', shadow=False)
        x, y = [int(round(float(v))) for v in still.origin]
        h, w = still.frames[0].shape[:2]
        self.assertTrue(np.array_equal(still.frames[0], pup.rest()[y:y + h, x:x + w]))

    def test_behind_items_stay_behind(self):
        pup = self.dress('cape')
        rest, body, cape = pup.rest(), self.grown(pup), self.stamped(pup, 'cape')
        covered = (body[..., 3] == 255) & (cape[..., 3] == 255)
        beside = (body[..., 3] == 0) & (cape[..., 3] == 255)
        self.assertGreater(min(covered.sum(), beside.sum()), 100)
        self.assertLessEqual(int(np.abs(rest[covered].astype(int) - body[covered]).max()), 1)
        self.assertLessEqual(int(np.abs(rest[beside].astype(int) - cape[beside]).max()), 1)

    def test_the_fingers_wrap_the_handle(self):
        pup = self.dress('sword')
        sword, body = self.stamped(pup, 'sword'), self.grown(pup)
        left, top = pup.margin
        x, y, r = ITEMS['sword']['grip']
        disc = wardrobe._disc(pup.solid.shape, (x + left, y + top, r - 1)) >= 1
        hand = disc & (body[..., 3] == 255) & (sword[..., 3] == 255)
        self.assertGreater(hand.sum(), 20)
        self.assertLessEqual(int(np.abs(pup.rest()[hand].astype(int) - body[hand]).max()), 1)
        self.assertEqual(pup.parts['worn:sword']['parent'], 'arm_right')
        self.assertIn('held', pup.worn[0]['does'])
        follows = self.part_of_vertices(pup, disc & (body[..., 3] > 0), 'arm_right', edge=2)
        self.assertGreater(float(follows.min()), 0.95)                  # hand and handle cannot part

    def test_held_behind_or_far_from_any_arm(self):
        items = {'hat': ITEMS['hat'], 'back': {**ITEMS['sword'], 'layer': 'behind'},
                 'bell': {'file': 'boots.png', 'at': [120, 40], 'width': 30, 'grip': [120, 40, 8]}}
        closet = wardrobe.load(self.write('held.json', items, {}))
        self.assertEqual(wardrobe.dress(closet, ['back']).parts['worn:back']['parent'], 'arm_right')
        pup = wardrobe.dress(closet, ['hat', 'bell'])                   # held, but on top of the hat
        self.assertEqual(pup.parts['worn:bell']['parent'], 'worn:hat')
        pup.animate('cast', frames=4)


class Moving(Base):
    def test_a_tall_item_moves_with_its_part(self):
        pup = self.dress('plume')
        self.assertEqual(pup.worn[0]['does'], 'follows head')
        self.assertGreater(pup.margin[1], 0)                            # it rises above the picture
        item = self.stamped(pup, 'plume')[..., 3] == 255
        left, top = pup.margin
        above = item & (np.arange(item.shape[0])[:, None] < RIG['parts'][0]['polygon'][0][1] + top)
        self.assertGreater(above.sum(), 500)                            # far outside the head's polygon
        self.assertGreater(float(self.part_of_vertices(pup, above, 'head').min()), 0.98)

    def test_a_hat_rides_along(self):
        pup = self.dress('hat')
        self.assertEqual(pup.parts['worn:hat']['parent'], 'head')
        anim = pup.animate('hop', shadow=False, particles=False, sparkles=False, glow=False)

        def top_of(frame, colour):
            near = (np.abs(frame[..., :3].astype(int) - colour).sum(axis=2) < 40) & (frame[..., 3] > 200)
            return np.nonzero(near)[0].min()
        hat = [top_of(f, (80, 60, 160)) for f in anim.frames]
        eyes = [top_of(f, (50, 35, 30)) for f in anim.frames]
        self.assertGreater(max(hat) - min(hat), 8)
        for h, e in zip(hat, eyes):
            self.assertLess(abs((h - hat[0]) - (e - eyes[0])), 12)

    def test_canvas_growth_keeps_the_body_where_it_was(self):
        pup = self.dress('hat')
        anim = pup.animate('idle', shadow=False, particles=False, sparkles=False, glow=False)
        ox, oy = [int(round(float(v))) for v in anim.origin]
        self.assertLess(oy, 0)
        first = anim.frames[0]
        ys, xs = np.nonzero(self.body[..., 3])                  # every painted pixel of the body picture
        left, top = pup.margin
        bare = self.stamped(pup, 'hat')[ys + top, xs + left, 3] == 0
        ys, xs = ys[bare], xs[bare]                             # ... that the hat does not cover
        self.assertGreater(len(ys), 5000)
        self.assertTrue(np.array_equal(first[ys - oy, xs - ox], self.body[ys, xs]))

    def waders(self, art, x, y):
        """A tall boot drawn with its corner near (x, y): about a third of it goes up the leg."""
        art.shape([(x + 5, y + 3), (x + 25, y + 3), (x + 26, y + 40), (x + 28, y + 54), (x + 2, y + 54),
                   (x + 4, y + 40)], (60, 110, 70))

    def test_a_pair_in_one_painting_goes_each_with_its_own_limb(self):
        a = Art(70, 58)
        self.waders(a, 2, 0)
        self.waders(a, 40, 0)
        a.save(self.folder / 'waders.png')
        a = Art(32, 58)
        self.waders(a, 1, 0)
        a.save(self.folder / 'wader.png')
        a = Art(110, 24)                                                    # two gloves
        for x in (3, 87):
            a.oval((x, 2, x + 20, 22), (200, 90, 60))
        a.save(self.folder / 'gloves.png')
        # at every size: how far it sticks out must not turn it into cloth, which the steps stretch
        for name, at, widths, limb in (('waders', [120, 255], (56, 64, 70), 'foot'),
                                       ('gloves', [120, 215], (96, 104, 116), 'arm'),
                                       ('wader', [105, 255], (None,), 'foot')):         # one alone
            for width in widths:
                spec = {'file': f'{name}.png', 'at': at, **({'width': width} if width else {})}
                closet = wardrobe.load(self.write('pair.json', {name: spec}, {}))
                pup = wardrobe.dress(closet, [name])
                lumps, n = ndimage.label(pup.worn[0]['mask'])
                sides = ['left' if np.nonzero(lumps == i)[1].mean() < RIG['anchor'][0] + pup.margin[0]
                         else 'right' for i in range(1, n + 1)]
                self.assertEqual(sorted(sides), ['left'] if name == 'wader' else ['left', 'right'])
                does = pup.worn[0]['does']
                self.assertTrue(does.startswith('follows '), (name, width, does))
                self.assertEqual(sorted(does.removeprefix('follows ').split(' and ')),
                                 sorted(f'{limb}_{s}' for s in sides))
                for i, side in enumerate(sides, 1):             # all of it goes: nothing stretches
                    follows = self.part_of_vertices(pup, lumps == i, f'{limb}_{side}', edge=4)
                    self.assertGreater(float(follows.min()), 0.95, (name, width, side))

    def test_a_shirt_painted_together_with_boots_still_bends(self):
        a = Art(240, 300)                                       # drawn where they are worn
        a.shape([(91, 152), (149, 152), (174, 196), (159, 205), (145, 184), (149, 218), (91, 218),
                 (95, 184), (81, 205), (66, 196)], (245, 150, 40))
        self.waders(a, 85, 228)
        self.waders(a, 125, 228)
        a.save(self.folder / 'suit.png')
        with Image.open(self.folder / 'suit.png') as picture:
            ys, xs = np.nonzero((np.asarray(picture.convert('RGB')) < 250).any(axis=2))
        at = [float(xs.min() + xs.max() + 1) / 2, float(ys.min() + ys.max() + 1) / 2]
        closet = wardrobe.load(self.write('suit.json', {'suit': {'file': 'suit.png', 'at': at}}, {}))
        pup = wardrobe.dress(closet, ['suit'])
        boots, _, rest = pup.worn[0]['does'].partition('; ')
        self.assertEqual(sorted(boots.removeprefix('follows ').split(' and ')), ['foot_left', 'foot_right'])
        self.assertEqual(rest, 'the rest bends with the body under it')
        left, top = pup.margin
        sleeve = np.zeros_like(pup.solid)                       # the end of one sleeve goes with its arm
        sleeve[188 + top:206 + top, 64 + left:84 + left] = True
        sleeve &= pup.worn[0]['mask']
        self.assertGreater(float(self.part_of_vertices(pup, sleeve, 'arm_left', edge=2).mean()), 0.8)

    def test_two_wings_from_one_painting(self):
        pup = self.dress('wings')
        worn = {n for n in pup.parts if n.startswith('worn:')}
        self.assertEqual(worn, {'worn:wings/left', 'worn:wings/right'})

    def test_every_clip_moves_every_outfit_without_cutting_it_off(self):
        for label, items in OUTFITS.items():
            pup = self.dress(*items)
            for clip in motion.CLIPS:
                anim = pup.animate(clip, frames=4, shadow=False, particles=False, sparkles=False, glow=False)
                for f in anim.frames:
                    edge = np.concatenate([f[0, :, 3], f[-1, :, 3], f[:, 0, 3], f[:, -1, 3]])
                    self.assertLess(int(edge.max()), 32, (label, clip))
                if clip in ('walk', 'cast', 'hop'):
                    self.assertTrue(any(not np.array_equal(f, anim.frames[0]) for f in anim.frames[1:]))


class Commands(Base):
    def test_place_render_matrix_check(self):
        w, to = self.folder / 'wardrobe.json', self.folder
        code, out = quiet('wardrobe', 'place', w, '--outfit', 'ranger', '--parts', '-o', to / 'p.png')
        self.assertEqual(code, 0, out)
        self.assertIn('held, swings with arm_right', out)
        code, out = quiet('wardrobe', 'render', w, '--outfit', 'ranger,none', '--clips', 'idle,walk',
                          '--frames', 4, '--format', 'sheet,webp', '-o', self.folder / 'anim')
        self.assertEqual(code, 0, out)
        for name in ('ranger/idle.png', 'ranger/walk.webp', 'bare/idle.json'):
            self.assertTrue((self.folder / 'anim' / name).is_file(), name)
        code, out = quiet('wardrobe', 'matrix', w, '-o', self.folder / 'm.png', '--height', 200)
        self.assertEqual(code, 0, out)
        with Image.open(self.folder / 'm.png') as sheet:
            self.assertGreater(sheet.width, 300)
        code, out = quiet('wardrobe', 'matrix', w, '--clip', 'hop', '-o', to / 'm.gif', '--height', 150)
        self.assertEqual(code, 0, out)
        with Image.open(to / 'm.gif') as sheet:
            self.assertGreater(sheet.n_frames, 1)
        code, out = quiet('wardrobe', 'check', w, '--strict')
        self.assertEqual(code, 0, out)
        self.assertIn('0 problem(s)', out)

    def test_mistakes_say_what_to_do(self):
        w = self.folder / 'wardrobe.json'
        code, out = quiet('wardrobe', 'render', w, '--outfit', 'pirate')
        self.assertEqual(code, 2)
        self.assertIn('ranger', out)
        bad = self.write('bad.json', {'hat': {'file': 'hat.png', 'at': [120, 28], 'sclae': 2},
                                      'ghost': {'file': 'ghost.png', 'at': [1, 1]}},
                         {'odd': ['hat', 'wings']}, colour='red')
        code, out = quiet('wardrobe', 'render', bad)
        self.assertEqual(code, 2)
        for words in ('"sclae"', 'ghost.png', 'no item called "wings"', '"colour"'):
            self.assertIn(words, out)
        far = self.write('far.json', {'hat': {'file': 'hat.png', 'at': [900, 28]}}, {'x': ['hat']})
        code, out = quiet('wardrobe', 'place', far, '-o', self.folder / 'far.png')
        self.assertEqual(code, 2)
        self.assertIn('far outside', out)

    def test_check_finds_what_looks_wrong(self):
        items = {'cape': {'file': 'cape.png', 'at': [120, 190], 'width': 40, 'layer': 'behind'},
                 'halo': {'file': 'halo.png', 'at': [120, 10]},
                 'sword': {'file': 'sword.png', 'at': [176, 167], 'grip': [20, 20, 5]},
                 'boots': {'file': 'boots.png', 'at': [260, 150]}}
        path = self.write('faults.json', items, {'all': list(items)})
        code, out = quiet('wardrobe', 'check', path, '--strict')
        self.assertEqual(code, 1, out)
        for words in ('"cape" is completely hidden', '"halo" floats free', '"grip" circle does not touch',
                      'no body inside', '"boots" is mostly outside'):
            self.assertIn(words, out)

    def test_check_notes_a_picture_in_pieces_or_with_a_hole(self):
        notes = '\n'.join(wardrobe.check(self.closet)[1])
        self.assertIn('"boots": its picture is in 2 separate pieces', notes)
        self.assertIn('"halo": its picture has a see-through hole', notes)
        for whole in ('sword', 'shirt', 'cape'):
            self.assertNotIn(f'"{whole}": its picture', notes)


if __name__ == '__main__':
    unittest.main()
