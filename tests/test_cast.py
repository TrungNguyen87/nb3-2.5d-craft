"""python3 -m unittest tests.test_cast      painted characters that come alive, and a visitor walking (pictures made here)"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'kit'))

from puppet import living

W, H = 260, 200
LINE = (40, 24, 20, 255)
GREEN, RED = (60, 140, 90, 255), (190, 60, 60, 255)


def ground():
    """A speckled floor, so that anything left behind by a moved part would show."""
    rng = np.random.default_rng(3)
    noise = ndimage.gaussian_filter(rng.uniform(0, 1, (H, W, 3)), (1.1, 1.1, 0))
    noise = (noise - noise.mean()) / noise.std()
    rgb = np.clip(np.array([196, 176, 168]) + 11 * noise, 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, 'RGB').convert('RGBA')


def figure(x, y, coat=GREEN):
    """A child 100 high standing with its feet at (x, y), one hand raised: drawn large and averaged down."""
    k = 4
    layer = Image.new('RGBA', (W * k, H * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def box(x0, y0, x1, y1):
        return (k * (x + x0), k * (y + y0), k * (x + x1), k * (y + y1))
    arm = [(k * (x - 14), k * (y - 40)), (k * (x - 38), k * (y - 60))]
    d.line(arm, fill=LINE, width=k * 13)
    d.line(arm, fill=coat, width=k * 9)
    d.ellipse(box(-48, -71, -33, -56), fill=(236, 190, 160, 255), outline=LINE, width=k * 2)
    for left in (-17, 2):
        d.ellipse(box(left, -11, left + 15, 0), fill=(90, 56, 40, 255), outline=LINE, width=k * 2)
    d.ellipse(box(-20, -52, 20, -6), fill=coat, outline=LINE, width=k * 2)
    d.ellipse(box(-24, -98, 24, -48), fill=(244, 204, 172, 255), outline=LINE, width=k * 2)
    d.chord(box(-24, -100, 24, -56), 180, 360, fill=(120, 70, 50, 255), outline=LINE, width=k * 2)
    for dx in (-10, 10):
        d.ellipse(box(dx - 4, -74, dx + 4, -64), fill=(30, 20, 24, 255))
        d.ellipse(box(dx - 2, -73, dx + 1, -70), fill=(255, 255, 255, 255))
    return layer.resize((W, H), Image.BOX)


def trace(x, y):
    """A trace round that child, on its outline or a hair outside, into the gap under its chin."""
    return [[x + dx, y + dy] for dx, dy in (
        (0, -102), (11, -100), (20, -95), (25, -87), (26, -75), (24, -63), (19, -54), (15, -49), (20, -40),
        (22, -29), (20, -18), (18, -12), (19, -4), (14, 1), (6, 1), (2, -3), (-2, -3), (-6, 1), (-14, 1),
        (-19, -4), (-18, -12), (-20, -18), (-22, -29), (-20, -34), (-31, -44), (-43, -54), (-49, -60),
        (-50, -68), (-45, -73), (-37, -73), (-32, -68), (-25, -60), (-15, -49), (-19, -56), (-25, -66),
        (-26, -76), (-25, -87), (-20, -95), (-11, -100))]


def rig(x, y):
    def p(*points):
        return [[x + a, y + b] for a, b in points]
    return {'parts': [
        {'name': 'head', 'pivot': [x, y - 52],
         'polygon': p((-26, -102), (26, -102), (26, -56), (14, -48), (-14, -48), (-26, -56))},
        {'name': 'arm_left', 'side': 'left', 'pivot': [x - 16, y - 40],
         'polygon': p((-52, -74), (-34, -76), (-25, -60), (-13, -46), (-17, -34), (-24, -38), (-51, -58))}],
        'eyes': [{'center': [x - 10, y - 69], 'radius': [4.5, 5.5]}, {'center': [x + 10, y - 69], 'radius': [4.5, 5.5]}]}


def painting(*kids):
    """The floor with children on it: (x, feet, coat), nearer ones over farther ones."""
    picture = ground()
    for x, y, coat in sorted(kids or [(110, 160, GREEN)], key=lambda kid: kid[1]):
        picture.alpha_composite(figure(x, y, coat))
    return np.array(picture)


def walker_picture():
    """A side view creature facing right: white head, red nose, purple body, a green and a blue foot."""
    k = 4
    layer = Image.new('RGBA', (80 * k, 100 * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def box(x0, y0, x1, y1):
        return (k * x0, k * y0, k * x1, k * y1)
    d.ellipse(box(3, 78, 19, 98), fill=(40, 200, 60, 255), outline=LINE, width=k)
    d.ellipse(box(61, 78, 77, 98), fill=(40, 60, 220, 255), outline=LINE, width=k)
    d.ellipse(box(18, 38, 62, 80), fill=(150, 80, 170, 255), outline=LINE, width=2 * k)
    d.ellipse(box(16, 4, 64, 48), fill=(250, 250, 250, 255), outline=LINE, width=2 * k)
    d.ellipse(box(56, 24, 68, 36), fill=(230, 30, 30, 255), outline=LINE, width=k)
    d.ellipse(box(46, 16, 52, 24), fill=LINE)
    return layer.resize((80, 100), Image.BOX)


WALKER_RIG = {'size': [80, 100], 'view': 'side', 'facing': 'right', 'anchor': [40, 98], 'height': 94, 'parts': [
    {'name': 'head', 'pivot': [40, 46], 'polygon': [[10, 0], [74, 0], [74, 46], [10, 46]]},
    {'name': 'foot_left', 'side': 'left', 'pivot': [11, 80], 'polygon': [[0, 75], [23, 75], [23, 100], [0, 100]]},
    {'name': 'foot_right', 'side': 'right', 'pivot': [69, 80], 'polygon': [[57, 75], [80, 75], [80, 100], [57, 100]]}]}


def character(x=110, y=160, **more):
    return {'name': 'kid', 'kind': 'character', 'polygon': trace(x, y), 'rig': rig(x, y), **more}


def render(picture, regions, seconds=4, fps=6):
    movers, count = living._stage(picture, {'size': [W, H], 'regions': regions}, seconds, fps)
    return movers, [living._render(picture, movers, i / count) for i in range(count)]


def colour(frame, test):
    """The centre (x, y) of the pixels of one kind, or None."""
    r, g, b = (frame[..., i].astype(int) for i in range(3))
    ys, xs = np.nonzero(test(r, g, b))
    return (xs.mean(), ys.mean()) if xs.size > 5 else None


def greens(r, g, b):
    return (g > 150) & (r < 110) & (b < 120)


def whites(r, g, b):
    return (r > 236) & (g > 236) & (b > 236)


def noses(r, g, b):
    return (r > 190) & (g < 70) & (b < 70)


class Character(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.painting = painting()
        cls.region = character(moves=[{'part': 'arm_left', 'swing': 22}])
        cls.movers, cls.frames = render(cls.painting, [cls.region], seconds=4, fps=12)
        cls.kid = np.array(figure(110, 160))[..., 3] > 127

    def test_the_first_frame_is_the_painting(self):
        self.assertTrue(np.array_equal(self.frames[0], self.painting))

    def test_the_loop_closes(self):
        start, again = (living._render(self.painting, self.movers, t).astype(int) for t in (0.0, 1.0))
        self.assertTrue(np.array_equal(start, again))
        steps = [np.abs(a.astype(int) - b).mean() for a, b in zip(self.frames, self.frames[1:])]
        self.assertLess(np.abs(self.frames[-1].astype(int) - self.frames[0]).mean(), 1.5 * max(steps))

    def test_the_wave_clip_lifts_the_arm_off_first(self):
        movers, frames = render(self.painting, [character(clip="wave")], seconds=4, fps=6)
        self.assertIn("arm_left", movers[0].puppet.loose)
        self.assertTrue(np.array_equal(frames[0], self.painting))
        self.assertGreater(max(np.abs(f.astype(int) - self.painting).max() for f in frames), 60)

    def test_it_waves_and_blinks(self):
        hand = (slice(90, 104), slice(63, 77))                        # where the raised hand is painted
        changed = [np.abs(f[hand].astype(int) - self.painting[hand]).max(axis=2).mean() for f in self.frames]
        self.assertGreater(max(changed), 60)
        glint = (slice(88, 89), slice(119, 120))                      # the white spot of the right eye
        self.assertGreater(self.painting[glint][..., :3].min(), 200)
        lid = min(self.frames, key=lambda f: int(f[glint][..., 2].max()))[glint][..., :3].astype(int)
        self.assertLess(np.abs(lid - (244, 204, 172)).max(), 30)                # shut: skin over the white spot

    def test_nothing_else_changes(self):
        keep = ~ndimage.binary_dilation(self.kid, iterations=22)
        self.assertGreater(keep.mean(), 0.5)
        for i, frame in enumerate(self.frames):
            self.assertTrue(np.array_equal(frame[keep], self.painting[keep]), f'frame {i}')
        (_, _, mask), = living.reach(self.painting, {'size': [W, H], 'regions': [self.region]}, 4, 12)
        for frame in self.frames:
            self.assertTrue(np.array_equal(frame[~mask], self.painting[~mask]))

    def test_a_moved_hand_leaves_the_floor_behind_it(self):
        floor = np.array(ground())[..., :3].astype(int)
        yy, xx = np.mgrid[0:H, 0:W] + 0.5
        hand = np.hypot(xx - 69.5, yy - 96.5) < 7.0                   # the hand as painted, outline and all
        kid = self.movers[0]
        bare = []
        for i, frame in enumerate(self.frames):
            window, layer = kid.layer_at(i / len(self.frames))
            cover = np.zeros((H, W))
            cover[window[1]:window[3], window[0]:window[2]] = layer[..., 3]
            gone = hand & ~ndimage.binary_dilation(cover > 8, iterations=2)
            if gone.sum() > 60:
                bare.append(float(np.median(np.abs(frame[..., :3].astype(int) - floor)[gone])))
        self.assertTrue(bare, 'the hand never leaves its place')
        self.assertLess(max(bare), 14)                                # the floor's own speckle is about 9

    def test_a_rough_trace_is_snapped_to_the_outline(self):
        loose = [[110 + 1.1 * (x - 110), 110 + 1.08 * (y - 110)] for x, y in trace(110, 160)]
        movers, _ = living._stage(self.painting, {'size': [W, H], 'regions': [character(polygon=loose, snap=7)]}, 4, 6)
        kid = movers[0]
        cut = np.zeros((H, W), bool)
        x0, y0 = kid.window[:2]
        cut[y0:y0 + kid.alpha.shape[0], x0:x0 + kid.alpha.shape[1]] = kid.alpha > 0.5
        traced = np.zeros((H, W), bool)
        traced[y0:y0 + kid.trace.shape[0], x0:x0 + kid.trace.shape[1]] = kid.trace > 0.5

        def iou(a):
            return (a & self.kid).sum() / (a | self.kid).sum()
        self.assertLess(iou(traced), 0.82)
        self.assertGreater(iou(cut), 0.9)

    def test_amount_zero_stands_still(self):
        for frame in render(self.painting, [character(amount=0, moves=[{'part': 'arm_left', 'swing': 22}])])[1]:
            self.assertTrue(np.array_equal(frame, self.painting))

    def test_something_lifted_off_a_character_leaves_the_first_frame_alone(self):
        for kind, extra in (('float', {}), ('spin', {'pivot': [70, 96]})):
            over = {'name': 'over', 'kind': kind, 'box': [54, 82, 30, 30], **extra}
            _, frames = render(self.painting, [character(), over], fps=4)
            self.assertTrue(np.array_equal(frames[0], self.painting), kind)

    def test_nearer_characters_stay_in_front(self):
        picture = painting((110, 150, GREEN), (136, 165, RED))
        regions = [character(110, 150, moves=[{'part': 'arm_left', 'swing': 15}]), character(136, 165, name='friend')]
        movers, frames = render(picture, regions)
        self.assertGreater(movers[1].feet, movers[0].feet)
        self.assertTrue(np.array_equal(frames[0], picture))
        behind = np.array(figure(110, 150))[..., 3] > 127
        shared = 0
        for i, frame in enumerate(frames):                             # wherever the nearer child is
            window, layer = movers[1].layer_at(i / len(frames))        # solid, it is what shows
            x0, y0, x1, y1 = window
            solid = layer[..., 3] > 254.5
            self.assertLess(np.abs(frame[y0:y1, x0:x1, :3][solid] - layer[..., :3][solid]).max(), 20, f'frame {i}')
            shared = max(shared, int((solid & behind[y0:y1, x0:x1]).sum()))
        self.assertGreater(shared, 300)


class Walker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        folder = Path(cls.folder.name)
        walker_picture().save(folder / 'walker.png')
        (folder / 'walker.rig.json').write_text(json.dumps(WALKER_RIG))
        cls.painting = np.array(ground())
        cls.region = {'name': 'visitor', 'kind': 'walker', 'picture': str(folder / 'walker.png'),
                      'rig': str(folder / 'walker.rig.json'), 'path': [[50, 180, 60], [190, 180, 60]]}
        cls.movers, cls.frames = render(cls.painting, [cls.region], seconds=6, fps=16)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_only_the_visitor_is_added(self):
        first = (self.frames[0] != self.painting).any(axis=2)
        ys, xs = np.nonzero(first)
        self.assertGreater(first.sum(), 600, 'it stands there from the start')
        self.assertTrue(20 <= xs.min() and xs.max() <= 80 and 110 <= ys.min() and ys.max() <= 186,
                        (xs.min(), xs.max(), ys.min(), ys.max()))
        band = np.zeros((H, W), bool)
        band[108:190, 18:222] = True                                  # all the path can reach
        for frame in self.frames:
            self.assertTrue(np.array_equal(frame[~band], self.painting[~band]))

    def test_there_and_back_in_one_loop(self):
        heads = [colour(f, whites) for f in self.frames]
        self.assertAlmostEqual(heads[0][0], 50, delta=3)
        self.assertGreater(max(x for x, _ in heads), 185)
        self.assertAlmostEqual(heads[-1][0], 50, delta=6)
        start, again = (living._render(self.painting, self.movers, t).astype(int) for t in (0.0, 1.0))
        self.assertTrue(np.array_equal(start, again))

    def test_it_turns_round_to_walk_back(self):
        out, back = len(self.frames) // 4, 3 * len(self.frames) // 4
        for i, way in ((out, 1), (back, -1)):
            nose, head = colour(self.frames[i], noses), colour(self.frames[i], whites)
            self.assertGreater(way * (nose[0] - head[0]), 8, f'frame {i}')

    def test_the_standing_foot_does_not_slide(self):
        feet = [colour(f, greens) for f in self.frames[:len(self.frames) // 2]]
        heads = [colour(f, whites) for f in self.frames[:len(self.frames) // 2]]
        going, planted = 0, 0
        for a, b, p, q in zip(feet, feet[1:], heads, heads[1:]):
            if q[0] - p[0] > 3.0:                                      # the body is walking on
                going += 1
                planted += abs(b[0] - a[0]) < 0.8 and abs(b[1] - a[1]) < 0.8
        self.assertGreater(going, 20)
        self.assertGreater(planted, 0.3 * going)                       # and half the time this foot stays put

    def test_posts_and_nearer_characters_hide_it(self):
        post = [[120, 100], [128, 100], [128, 195], [120, 195]]
        _, frames = render(self.painting, [dict(self.region, front=[post])], seconds=6, fps=12)
        for frame in frames:
            self.assertTrue(np.array_equal(frame[100:195, 120:128], self.painting[100:195, 120:128]))
        self.assertTrue(any((f[110:180, 120:128] != self.painting[110:180, 120:128]).any() for f in self.frames))
        picture = painting((120, 192, RED))
        r, g = picture[..., 0].astype(int), picture[..., 1].astype(int)
        coat = ndimage.binary_erosion(r > g + 60, iterations=2)
        self.assertGreater(coat.sum(), 300)
        for y, hidden in ((180, True), (199, False)):                  # behind the child, then before it
            walk = dict(self.region, path=[[50, y, 60], [190, y, 60]])
            _, frames = render(picture, [character(120, 192, amount=0), walk], seconds=6, fps=12)
            covered = max(float((np.abs(f[coat].astype(int) - picture[coat]).max(axis=1) > 40).mean()) for f in frames)
            self.assertEqual(covered < 0.02, hidden, f'path at y={y}: {covered:.0%} of the coat covered')

    def test_without_a_rig_file_one_is_proposed(self):
        with tempfile.TemporaryDirectory() as folder:
            walker_picture().save(Path(folder) / 'alone.png')
            region = dict(self.region, picture=str(Path(folder) / 'alone.png'))
            del region['rig']
            _, frames = render(self.painting, [region], seconds=6, fps=6)
        self.assertGreater(len({colour(f, whites)[0] // 10 for f in frames}), 5)

    def test_a_living_file_names_it_from_its_own_folder(self):
        folder = Path(self.folder.name)
        region = dict(self.region, picture='walker.png', rig='walker.rig.json')
        (folder / 'scene.living.json').write_text(json.dumps({'size': [W, H], 'regions': [region]}))
        spec = living.load(folder / 'scene.living.json')
        self.assertEqual(spec['regions'][0]['picture'], str(folder / 'walker.png'))
        frames = living.frames(self.painting, spec, seconds=6, fps=16)
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(frames, self.frames)))

    def test_check_finds_nothing_wrong(self):
        picture = painting((120, 120, GREEN))
        report = living.check(picture, {'size': [W, H], 'regions': [
            character(120, 120, moves=[{'part': 'arm_left', 'swing': 20}]), self.region]}, seconds=6, fps=8)
        self.assertEqual(report['problems'], [])
        self.assertEqual((report['outside_max_difference'], report['rest_max_difference'],
                          report['wrap_difference']), (0, 0, 0))


class Mistakes(unittest.TestCase):
    def test_they_say_what_to_do(self):
        def broken(region, say):
            with self.assertRaisesRegex(ValueError, say):
                living.validate({'size': [W, H], 'regions': [region]})
        kid = character()
        walk = {'kind': 'walker', 'picture': 'w.png', 'path': [[10, 190, 40], [90, 190, 40]]}
        broken({'kind': 'character'}, 'polygon')
        broken({'kind': 'character', 'box': [10, 10, 50, 90]}, 'unknown key')
        broken(dict(kid, clip='dance'), 'idle')
        broken(dict(kid, moves=[{'part': 'tail', 'swing': 9}]), 'there are: ')
        broken(dict(kid, moves=[{'part': 'head'}]), 'swing')
        broken(dict(kid, moves=[{'part': 'head', 'swing': 120}]), 'up to 90')
        broken(dict(kid, moves='head'), 'list')
        broken(dict(kid, rig={'arms': []}), 'parts')
        broken(dict(kid, rig={'parts': [{'name': 'head', 'pivot': [1, 1]}]}), 'polygon')
        broken(dict(kid, snap=-2), 'snap')
        broken(dict(kid, front=[[1, 2]]), 'front')
        broken(dict(kid, picture='w.png'), 'unknown key')
        broken(dict(walk, path=[[10, 190, 40]]), 'two or more')
        broken(dict(walk, path=[[10, 190, 40], [10, 190, 40]]), 'nowhere')
        broken(dict(walk, path=[[-400, 190, 40], [-300, 190, 40]]), 'outside')
        broken(dict(walk, picture=None), 'picture')
        broken(dict(walk, rig={'parts': []}), 'rig')
        broken(dict(walk, amount=99), 'amount')
        with self.assertRaisesRegex(ValueError, 'no picture at'):
            living.frames(painting(), {'size': [W, H], 'regions': [dict(walk, picture='nobody.png')]})
        with self.assertRaisesRegex(ValueError, 'nothing inside'):
            living.frames(painting(), {'size': [W, H], 'regions': [dict(kid, polygon=[[5, 5], [90, 90], [90.3, 90]])]})


if __name__ == '__main__':
    unittest.main()
