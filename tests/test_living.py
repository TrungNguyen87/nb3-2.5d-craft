"""python3 -m unittest tests.test_living      still scenes that move (no key, no network, pictures made here)"""
import argparse
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'kit'))

from puppet import lift, living

W, H = 320, 240


def painting():
    """A busy little picture: textured everywhere, with a flame, a lamp, a balloon and a windmill on it."""
    rng = np.random.default_rng(5)
    noise = ndimage.gaussian_filter(rng.uniform(0, 1, (H, W, 3)), (1.1, 1.1, 0))
    noise = (noise - noise.mean()) / noise.std()
    base = np.clip(np.array([90, 140, 190]) + 16 * noise, 0, 255).astype(np.uint8)
    picture = Image.fromarray(base, 'RGB').convert('RGBA')
    d = ImageDraw.Draw(picture)
    d.polygon([(150, 60), (158, 30), (166, 46), (172, 24), (182, 60)], fill=(255, 140, 30, 255))     # flame
    d.rectangle((196, 40, 214, 62), fill=(255, 214, 110, 255), outline=(60, 40, 30, 255), width=2)   # lamp
    d.ellipse((240, 30, 280, 74), fill=(220, 60, 60, 255), outline=(90, 20, 20, 255), width=2)       # balloon
    for k in range(4):                                                                              # windmill
        a = math.radians(45 + 90 * k)
        ux, uy = math.cos(a), math.sin(a)
        d.line([(262, 150), (262 + 40 * ux, 150 + 40 * uy)], fill=(245, 235, 200, 255), width=7)
    d.ellipse((256, 144, 268, 156), fill=(70, 50, 40, 255))
    return np.array(picture)


def mill_polygon():
    points = []
    for k in range(4):
        a = math.radians(45 + 90 * k)
        ux, uy = math.cos(a), math.sin(a)
        points += [(262 + 3 * ux + 5 * uy, 150 + 3 * uy - 5 * ux), (262 + 43 * ux + 5 * uy, 150 + 43 * uy - 5 * ux),
                   (262 + 43 * ux - 5 * uy, 150 + 43 * uy + 5 * ux), (262 + 3 * ux - 5 * uy, 150 + 3 * uy + 5 * ux)]
    return [[round(x, 1), round(y, 1)] for x, y in points]


def box(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


REGIONS = [
    {'name': 'pond', 'kind': 'water', 'polygon': box(8, 160, 110, 60)},
    {'name': 'falls', 'kind': 'water', 'polygon': box(126, 150, 30, 80), 'flow': 'down'},
    {'name': 'tree', 'kind': 'foliage', 'polygon': [[10, 90], [50, 20], [100, 40], [96, 100], [40, 120]]},
    {'name': 'flag', 'kind': 'cloth', 'polygon': box(104, 70, 40, 50), 'anchor': 'left'},
    {'name': 'sky', 'kind': 'cloud', 'polygon': box(4, 2, 80, 24)},
    {'name': 'haze', 'kind': 'cloud', 'polygon': box(92, 2, 60, 20), 'flow': 'left'},
    {'name': 'chimney', 'kind': 'smoke', 'polygon': box(164, 130, 36, 80)},
    {'name': 'torch', 'kind': 'flame', 'polygon': box(146, 20, 42, 46)},
    {'name': 'lamp', 'kind': 'glow', 'polygon': box(188, 32, 34, 40)},
    {'name': 'balloon', 'kind': 'float', 'polygon': [[250, 31], [270, 31], [279, 42], [281, 62], [270, 73],
                                                    [250, 74], [240, 62], [239, 42]]},
    {'name': 'mill', 'kind': 'spin', 'polygon': mill_polygon(), 'pivot': [262, 150]},
    {'name': 'petals', 'kind': 'particles', 'style': 'petals', 'box': [20, 120, 90, 110], 'count': 9},
    {'name': 'stars', 'kind': 'sparkles', 'box': [200, 180, 100, 50], 'count': 8},
]


def spec(*names, size=(W, H)):
    chosen = [r for r in REGIONS if not names or r['name'] in names]
    return {'size': list(size), 'regions': [dict(r) for r in chosen]}


def outline(region, grow):
    """The test's own idea of where a region may change pixels: its polygon grown by `grow` pixels."""
    mask = Image.new('L', (W, H), 0)
    polygon = region.get('polygon') or box(*region['box'])
    ImageDraw.Draw(mask).polygon([(x, y) for x, y in polygon], fill=255)
    return ndimage.binary_dilation(np.array(mask) > 0, iterations=grow)


def may_change():
    allowed = np.zeros((H, W), bool)
    yy, xx = np.mgrid[0:H, 0:W] + 0.5
    for region in REGIONS:
        if region['name'] == 'mill':
            px, py = region['pivot']
            radius = max(math.hypot(x - px, y - py) for x, y in region['polygon'])
            allowed |= np.hypot(xx - px, yy - py) <= radius + 7
        elif region['name'] == 'balloon':
            allowed |= outline(region, 4 + 9)                # taken along, then bobbed a few pixels
        else:
            allowed |= outline(region, 1)
    return allowed


class Loop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.painting = painting()
        cls.frames = living.frames(cls.painting, spec(), seconds=4, fps=6)

    def test_frames_are_whole_pictures(self):
        self.assertEqual(len(self.frames), 24)
        for frame in self.frames:
            self.assertEqual(frame.shape, self.painting.shape)
            self.assertEqual(frame.dtype, np.uint8)
            self.assertEqual(frame[..., 3].min(), 255, 'an opaque painting stays opaque')

    def test_outside_the_regions_not_one_byte_changes(self):
        keep = ~may_change()
        self.assertGreater(keep.mean(), 0.2)
        for i, frame in enumerate(self.frames):
            self.assertTrue(np.array_equal(frame[keep], self.painting[keep]), f'frame {i}')

    def test_reach_says_where(self):
        union = np.zeros((H, W), bool)
        for name, kind, mask in living.reach(self.painting, spec(), seconds=4, fps=6):
            union |= mask
        self.assertFalse((union & ~may_change()).any())
        for frame in self.frames:
            self.assertTrue(np.array_equal(frame[~union], self.painting[~union]))

    def test_every_region_moves(self):
        moved = np.zeros((H, W), bool)
        for frame in self.frames:
            moved |= np.abs(frame.astype(int) - self.painting).max(axis=2) > 6
        for name, kind, mask in living.reach(self.painting, spec(), seconds=4, fps=6):
            self.assertGreater((moved & mask).sum(), 12, name)

    def test_the_first_frame_is_the_painting(self):
        different = (self.frames[0] != self.painting).any(axis=2)
        self.assertFalse((different & ~outline(REGIONS[11], 1)).any(), 'only falling petals are on frame 0')
        still = [r['name'] for r in REGIONS if r['name'] != 'petals']
        first = living.frames(self.painting, spec(*still), seconds=4, fps=6)[0]
        self.assertTrue(np.array_equal(first, self.painting))

    def test_the_loop_closes(self):
        for name in [r['name'] for r in REGIONS]:
            movers, count = living._stage(self.painting, spec(name), 4, 6)
            start, again = (living._render(self.painting, movers, t).astype(int) for t in (0.0, 1.0))
            self.assertLessEqual(np.abs(again - start).max(), 1, name)
        steps = [np.abs(a.astype(int) - b).mean() for a, b in zip(self.frames, self.frames[1:])]
        seam = np.abs(self.frames[-1].astype(int) - self.frames[0]).mean()
        self.assertLess(seam, 1.5 * max(steps))

    def test_patches_rebuild_every_frame(self):
        patches = living.patches(self.painting, spec(), seconds=4, fps=6)
        self.assertEqual([p['name'] for p in patches if p['name'] == 'mill'], ['mill'])
        self.assertEqual(len(patches), len(REGIONS))
        for i, frame in enumerate(self.frames):
            built = self.painting.copy()
            for patch in patches:
                x, y, w, h = patch['box']
                self.assertEqual(patch['frames'][i].shape, (h, w, 4))
                self.assertEqual(patch['fps'], 6.0)
                built[y:y + h, x:x + w] = patch['frames'][i]
            self.assertTrue(np.array_equal(built, frame), f'frame {i}')


class Kinds(unittest.TestCase):
    def test_a_floating_thing_leaves_clean_paint_behind(self):
        flat = np.full((120, 120, 4), (120, 170, 220, 255), np.uint8)
        picture = Image.fromarray(flat, 'RGBA')
        ImageDraw.Draw(picture).rectangle((45, 45, 74, 74), fill=(200, 40, 40, 255))
        picture = np.array(picture)
        region = {'kind': 'float', 'box': [45, 45, 30, 30], 'amount': 3}
        frames = living.frames(picture, {'size': [120, 120], 'regions': [region]}, seconds=4, fps=4)
        red = [(f[..., 0] > 180) & (f[..., 2] < 90) for f in frames]
        top = [np.nonzero(r.any(axis=1))[0][0] for r in red]
        self.assertEqual(top[0], 45)
        self.assertLess(top[4], 45)                                   # up first,
        self.assertGreater(top[12], 45)                               # then down
        for r in red:                                                  # the same thing all the way round
            self.assertAlmostEqual(int(r.sum()), 900, delta=130)
        for f, r in zip(frames, red):
            empty = ~ndimage.binary_dilation(r, iterations=2)
            self.assertLessEqual(np.abs(f[empty].astype(int) - flat[empty]).max(), 3)

    def test_a_panorama_moves_like_a_small_picture(self):
        def rise(width):
            picture = np.full((300, width, 4), (120, 170, 220, 255), np.uint8)
            picture[140:170, 100:130] = (200, 40, 40, 255)
            region = {'kind': 'float', 'box': [100, 140, 30, 30]}
            frames = living.frames(picture, {'size': [width, 300], 'regions': [region]}, seconds=4, fps=4)
            return max(140 - np.nonzero(((f[..., 0] > 180) & (f[..., 2] < 90)).any(axis=1))[0][0] for f in frames)

        self.assertLessEqual(abs(int(rise(3600)) - int(rise(600))), 1)

    def test_water_keeps_moving_behind_a_floating_thing_at_rest(self):
        picture = painting()
        sea = {'name': 'sea', 'kind': 'water', 'box': [200, 10, 110, 90], 'amount': 2, 'speed': 0.5}
        frames = living.frames(picture, {'size': [W, H], 'regions': [sea, dict(REGIONS[9])]}, seconds=4, fps=6)
        self.assertTrue(np.array_equal(frames[0], picture))
        beside = outline(REGIONS[9], 3) & ~outline(REGIONS[9], 2)     # in the spot around the balloon
        moved = (frames[12] != picture).any(axis=2)[beside].mean()     # back at rest, the water is not:
        self.assertGreater(moved, 0.5)                                  # no still paint is stamped over it

    def test_a_thing_alone_on_a_clear_layer_has_nothing_behind_it(self):
        """Sails on their own clear layer: no paint is made up behind them, none is left, check has no complaint."""
        for reach, box in ((90, [0, 0, 200, 200]), (90, [3, 3, 194, 194]), (128, [0, 0, 200, 200]),
                           (90, [20, 20, 160, 160])):
            picture = Image.new('RGBA', (200, 200), (0, 0, 0, 0))
            draw = ImageDraw.Draw(picture)
            for dx, dy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                tip = (100 + 0.707 * reach * dx, 100 + 0.707 * reach * dy)
                draw.line([(100, 100), tip], fill=(240, 225, 190, 255), width=14)
            spec = {'size': [200, 200], 'regions': [{'kind': 'spin', 'box': box, 'pivot': [100, 100]}]}
            turned = living.frames(np.array(picture), spec, seconds=4, fps=8)[4]        # an eighth of a turn
            moved = np.array(picture.rotate(-45, resample=Image.BILINEAR, center=(100, 100)))[..., 3] > 8
            left = (turned[..., 3] > 128) & ~ndimage.binary_dilation(moved, iterations=2)
            self.assertEqual(int(left.sum()), 0, f'paint stays behind: reach {reach}, box {box}')
            report = living.check(np.array(picture), spec, seconds=4, fps=8)
            self.assertEqual(report['problems'], [], f'reach {reach}, box {box}')

    def test_paint_that_runs_off_a_clear_layer_is_still_continued(self):
        wall = np.full((100, 100, 4), (170, 120, 90, 255), np.uint8)
        wall[70:, 70:] = 0                                              # the layer is clear somewhere else
        hole = np.zeros((100, 100), bool)
        hole[:20, :20] = True                                           # a thing in the painted corner
        wall[hole] = (60, 90, 200, 255)
        filled = lift.behind(living._premultiplied(wall), hole)
        self.assertTrue((filled[hole, 3] > 254.5).all())

    def test_check_still_reports_fill_that_will_show(self):
        opaque = painting()
        wall = np.zeros((200, 200, 4), np.uint8)                        # a clear layer with a painted wall on it
        wall[:180, 10:190] = (170, 120, 90, 255)
        wall[50:130, 60:140] = (60, 90, 200, 255)                       # and a window on the wall, lifted
        for picture, box in ((opaque, [40, 40, 160, 120]), (wall, [60, 50, 80, 80])):
            spec = {'size': [picture.shape[1], picture.shape[0]], 'regions': [{'kind': 'float', 'box': box}]}
            problems = living.check(picture, spec, seconds=2, fps=4)['problems']
            self.assertTrue(any('lifts' in p for p in problems), problems)

    def test_blades_turn_clockwise_round_the_pivot(self):
        picture = np.full((100, 100, 4), 255, np.uint8)
        picture[47:53, 50:90, :3] = (30, 30, 30)                      # one blade, pointing right
        region = {'kind': 'spin', 'box': [50, 47, 40, 6], 'pivot': [50, 50]}
        frames = living.frames(picture, {'size': [100, 100], 'regions': [region]}, seconds=4, fps=2)
        self.assertEqual(len(frames), 8)
        for i, (x, y) in {0: (70, 50), 2: (50, 70), 4: (30, 50), 6: (50, 30)}.items():
            dark = np.nonzero(frames[i][..., 0] < 100)
            self.assertAlmostEqual(dark[1].mean() + 0.5, x, delta=2, msg=f'frame {i}')
            self.assertAlmostEqual(dark[0].mean() + 0.5, y, delta=2, msg=f'frame {i}')

    def test_alike_blades_may_turn_by_one_blade(self):
        picture = painting()
        slow = dict(REGIONS[10], speed=0.25, count=4)
        movers, _ = living._stage(picture, {'size': [W, H], 'regions': [slow]}, 4, 12)
        self.assertEqual(movers[0].turns, 0.25)
        self.assertEqual(living._stage(picture, spec('mill'), 4, 12)[0][0].turns, 1.0)

    def test_flame_leaves_the_dull_paint_alone(self):
        picture = painting()
        frames = living.frames(picture, spec('torch'), seconds=2, fps=8)
        flame = (picture[..., 0] > 200) & (picture[..., 1] < 170) & (picture[..., 2] < 90)
        near = ndimage.binary_dilation(flame, iterations=6)
        for frame in frames:
            self.assertTrue(np.array_equal(frame[~near], picture[~near]))
        self.assertTrue(any((f != picture).any() for f in frames))

    def test_glow_only_adds_light(self):
        picture = painting()
        for frame in living.frames(picture, spec('lamp'), seconds=4, fps=4):
            self.assertTrue((frame.astype(int) >= picture).all())

    def test_transparent_pictures(self):
        picture = np.zeros((H, W, 4), np.uint8)
        picture[..., :3] = (7, 99, 13)                               # colour hiding in clear pixels
        picture[30:200, 40:280] = painting()[30:200, 40:280]
        movers = living.frames(picture, spec(), seconds=2, fps=6)
        keep = ~may_change()
        for frame in movers:
            self.assertTrue(np.array_equal(frame[keep], picture[keep]))
        self.assertTrue(np.array_equal(living.frames(picture, spec('pond', 'balloon'), 2, 6)[0], picture))

    def test_speed_and_amount_zero_stand_still(self):
        picture = painting()
        regions = [dict(r, amount=0) for r in REGIONS]
        for frame in living.frames(picture, {'size': [W, H], 'regions': regions}, seconds=2, fps=4):
            self.assertTrue(np.array_equal(frame, picture))


class Specs(unittest.TestCase):
    def test_comments_and_trailing_commas(self):
        text = '{"size": [10, 10], // the picture\n "regions": [ /* none, yet */ {"name": "a//b", "kind": "snow",' \
               ' "box": [1, 1, 5, 5]}, ]}'
        got = living.validate(living.read_json(text))
        self.assertEqual(got['regions'][0]['name'], 'a//b')
        self.assertEqual((got['regions'][0]['kind'], got['regions'][0]['style']), ('particles', 'snow'))
        self.assertEqual(len(got['regions'][0]['polygon']), 4)
        self.assertEqual(living.validate(got), got)

    def test_mistakes_say_what_to_do(self):
        def broken(change, say):
            one = {'kind': 'water', 'box': [1, 1, 40, 40], **change}
            with self.assertRaisesRegex(ValueError, say):
                living.validate({'size': [100, 100], 'regions': [one]})
        broken({'kind': 'wave'}, 'water, foliage')
        broken({'kind': 'spin'}, 'pivot')
        broken({'amout': 2}, 'unknown key')
        broken({'box': [500, 500, 10, 10]}, 'outside')
        broken({'box': [1, 1, 0, 10]}, 'polygon')
        broken({'anchor': 'up'}, 'bottom, top')
        broken({'color': 'pink'}, '#rrggbb')
        broken({'amount': -1}, 'amount')
        with self.assertRaisesRegex(ValueError, 'two regions'):
            living.validate({'size': [9, 9], 'regions': [{'name': 'a', 'kind': 'glow', 'box': [0, 0, 5, 5]}] * 2})
        with self.assertRaisesRegex(ValueError, 'made for a 640x480'):
            living.frames(painting(), spec(size=(640, 480)))

    def test_check_reports_what_does_not_move(self):
        picture = painting()
        picture[:60, :60] = (10, 20, 30, 255)
        flat = {'size': [W, H], 'regions': [{'name': 'dull', 'kind': 'water', 'box': [5, 5, 50, 50]}]}
        report = living.check(picture, flat, seconds=2, fps=6)
        self.assertTrue(any('does not visibly move' in p for p in report['problems']))
        report = living.check(picture, spec('pond', 'balloon', 'stars'), seconds=4, fps=6)
        self.assertEqual(report['problems'], [])
        self.assertEqual((report['outside_max_difference'], report['rest_max_difference']), (0, 0))


# ------------------------------------------------------------------ hanging things, phases, the camera

def sky():
    """Textured paint with nothing on it."""
    rng = np.random.default_rng(9)
    noise = ndimage.gaussian_filter(rng.uniform(0, 1, (H, W, 3)), (1.1, 1.1, 0))
    noise = (noise - noise.mean()) / noise.std()
    return Image.fromarray(np.clip(np.array([90, 140, 190]) + 16 * noise, 0, 255).astype(np.uint8)).convert('RGBA')


def hanging(*centres):
    """Orange lanterns on cords under beams."""
    picture = sky()
    d = ImageDraw.Draw(picture)
    for cx in centres or (160,):
        d.rectangle((cx - 40, 18, cx + 40, 27), fill=(90, 60, 40, 255))
        d.line([(cx, 28), (cx, 82)], fill=(40, 30, 20, 255), width=3)
        d.ellipse((cx - 16, 80, cx + 16, 116), fill=(255, 140, 30, 255), outline=(110, 50, 10, 255), width=2)
    return np.array(picture)


def lantern(cx=160, **more):
    half = [(4, 29), (4, 78), (14, 81), (19, 92), (19, 104), (14, 115), (4, 119)]
    points = [[cx + x, y] for x, y in half] + [[cx - x, y] for x, y in reversed(half)]
    return {'name': f'lantern{cx}', 'kind': 'swing', 'polygon': points, 'pivot': [cx, 28], **more}


def lit(frame, left=0, right=W):
    """Where the lanterns' orange is, between two columns: (mean x, how many pixels)."""
    part = frame[:, left:right]
    ys, xs = np.nonzero((part[..., 0] > 200) & (part[..., 1] > 90) & (part[..., 1] < 180) & (part[..., 2] < 90))
    return xs.mean() + left, xs.size


def scene_of(*regions, **more):
    return {'size': [W, H], 'regions': list(regions), **more}


class Seamless(unittest.TestCase):
    def closes(self, picture, spec_, seconds, fps, frames):
        movers, count = living._stage(picture, spec_, seconds, fps)
        camera = living._camera_for(picture, spec_, count / fps)
        again = living._render(picture, movers, 1.0)
        if camera:
            again = camera.view(again, 1.0)
        self.assertLessEqual(np.abs(again.astype(int) - frames[0]).max(), 1)
        steps = [np.abs(a.astype(int) - b).mean() for a, b in zip(frames, frames[1:])]
        self.assertLess(np.abs(frames[-1].astype(int) - frames[0]).mean(), 1.6 * max(steps))


class Swinging(Seamless):
    def test_it_rocks_round_the_pivot_and_the_loop_closes(self):
        picture = hanging()
        spec_ = scene_of(lantern(amount=2))                                  # 8 degrees each way
        frames = living.frames(picture, spec_, seconds=3, fps=8)
        self.assertEqual(len(frames), 24)
        self.assertTrue(np.array_equal(frames[0], picture))
        xs, sizes = zip(*[lit(f) for f in frames])
        self.assertGreater(max(xs) - min(xs), 14)                            # 70 px under the pivot
        self.assertLess(max(xs) - min(xs), 24)
        self.assertAlmostEqual(xs[6] + xs[18], 2 * xs[0], delta=1.5)         # as far one way as the other
        self.assertTrue(np.array_equal(frames[12], picture))                 # one cycle: through rest half way
        self.assertLess(max(sizes) - min(sizes), 0.08 * sizes[0])            # the same lantern all the way
        self.closes(picture, spec_, 3, 8, frames)

    def test_only_the_sweep_changes_and_the_support_stays(self):
        picture = hanging()
        spec_ = scene_of(lantern(amount=2))
        (name, kind, mask), = living.reach(picture, spec_, 3, 8)
        yy, xx = np.mgrid[0:H, 0:W] + 0.5
        self.assertFalse((mask & ((np.abs(xx - 160) > 40) | (yy > 135))).any())
        frames = living.frames(picture, spec_, seconds=3, fps=8)
        for frame in frames:
            self.assertTrue(np.array_equal(frame[~mask], picture[~mask]))
            self.assertLessEqual(np.abs(frame[18:28, 120:201].astype(int) - picture[18:28, 120:201]).max(), 6)
        behind = np.array(sky()).astype(float)
        for i, (left, right) in ((6, (170, 176)), (18, (144, 150))):      # where its side was, sky again
            now, clean = frames[i][94:103, left:right, :3], behind[94:103, left:right, :3]
            self.assertLess(np.abs(now.mean(axis=(0, 1)) - clean.mean(axis=(0, 1))).max(), 30, f'frame {i}')

    def test_what_a_swing_needs(self):
        with self.assertRaisesRegex(ValueError, 'hangs from'):
            living.validate(scene_of({'kind': 'swing', 'box': [1, 1, 30, 30]}))
        with self.assertRaisesRegex(ValueError, 'pivot is far away'):
            living.frames(hanging(), scene_of(lantern(pivot=[160, -900])), seconds=1, fps=2)


class Phases(Seamless):
    def test_neighbours_fall_out_of_step(self):
        picture = hanging(90, 230)
        spec_ = scene_of(lantern(90, amount=2), lantern(230, amount=2, phase=0.5))
        frames = living.frames(picture, spec_, seconds=3, fps=8)
        self.assertTrue(np.array_equal(frames[0], picture))
        one, other = lit(frames[6], 0, 160)[0] - 90, lit(frames[6], 160, W)[0] - 230
        self.assertGreater(abs(one), 5)
        self.assertGreater(abs(other), 5)
        self.assertLess(one * other, 0)                                      # they part ways
        self.closes(picture, spec_, 3, 8, frames)

    def test_every_phased_kind_starts_on_the_painting_and_closes(self):
        picture = painting()
        for name in ('pond', 'tree', 'flag', 'torch', 'chimney', 'sky', 'lamp', 'balloon'):
            with self.subTest(name):
                plain, late = spec(name), spec(name)
                late['regions'][0]['phase'] = 0.3
                frames = living.frames(picture, late, seconds=4, fps=6)
                self.assertTrue(np.array_equal(frames[0], picture))
                self.closes(picture, late, 4, 6, frames)
                other = living.frames(picture, plain, seconds=4, fps=6)
                self.assertTrue(any(np.abs(a.astype(int) - b).max() > 6 for a, b in zip(frames, other)))
                self.assertTrue(any((f != picture).any() for f in frames))

    def test_a_lamp_started_at_its_peak_dims_from_the_painted_light(self):
        picture = painting()
        late = spec('lamp')
        late['regions'][0]['phase'] = 0.5
        frames = living.frames(picture, late, seconds=4, fps=4)
        self.assertTrue(all((f <= picture.astype(int) + 0).all() for f in frames))
        darkest = min(frames, key=lambda f: int(f[40:62, 196:214, :3].sum()))
        self.assertLess(int(darkest[40:62, 196:214, :3].sum()), 0.97 * int(picture[40:62, 196:214, :3].sum()))
        r, g, b = darkest[50, 205, :3].astype(float) / picture[50, 205, :3]
        self.assertGreater(r, b)                                             # warmer, not greyer

    def test_a_bad_phase_is_named(self):
        for wrong in (1.5, -0.1, 'late', True):
            with self.assertRaisesRegex(ValueError, '"phase" is a number from 0 to 1'):
                living.validate(scene_of({'kind': 'glow', 'box': [1, 1, 30, 30], 'phase': wrong}))


class Cameras(Seamless):
    def bars(self):
        """Two dark posts on flat paint, one where the camera area will be and one outside it."""
        picture = np.full((H, W, 4), (170, 190, 215, 255), np.uint8)
        picture[80:160, 158:163, :3] = 40
        picture[80:160, 38:43, :3] = 40
        return picture

    def view(self, depth=0.2, **more):
        camera = {'depth': depth, 'areas': [{'box': [80, 50, 160, 140], 'depth': 2}], **more}
        return scene_of(camera=camera)

    def post(self, frame, left, right):
        dark = np.clip(170.0 - frame[120, left:right, 0], 0, None)
        return float((dark * np.arange(left, right)).sum() / dark.sum())

    def test_frame_0_is_the_painting_and_the_loop_closes(self):
        picture = painting()
        spec_ = self.view()
        frames = living.frames(picture, spec_, seconds=8, fps=3)
        self.assertEqual(len(frames), 24)
        self.assertTrue(np.array_equal(frames[0], picture))
        self.assertTrue(np.abs(frames[6].astype(int) - picture).mean() > 2)
        self.closes(picture, spec_, 8, 3, frames)

    def test_near_slides_against_far_sharp_and_the_border_holds(self):
        picture = self.bars()
        frames = living.frames(picture, self.view(), seconds=8, fps=3)
        near, far = self.post(frames[6], 140, 185), self.post(frames[6], 20, 65)
        self.assertGreater(near - 160.5, 3)
        self.assertLess(far - 40.5, -2)
        self.assertLess(frames[6][120, 140:185, 0].min(), 55, 'the post is as dark as painted')
        self.assertLessEqual(int((frames[6][120, 140:185, 0] < 105).sum()), 6, 'and no wider')
        for frame in frames:
            for edge, was in ((frame[0], picture[0]), (frame[-1], picture[-1]),
                              (frame[:, 0], picture[:, 0]), (frame[:, -1], picture[:, -1])):
                self.assertTrue(np.array_equal(edge, was))

    def test_fine_paint_keeps_its_contrast(self):
        picture = self.bars()
        picture[90:150, 130:190, :3] = np.where((np.arange(60) // 2 % 2)[None, :, None], 200, 60)
        frame = living.frames(picture, self.view(), seconds=8, fps=3)[6]
        self.assertTrue((frame[100:140, 140:180] != picture[100:140, 140:180]).any())
        self.assertGreater(frame[100:140, 140:180, 0].std(), 0.85 * picture[100:140, 140:180, 0].std())

    def test_what_is_at_the_still_depth_stays(self):
        picture = painting()
        frames = living.frames(picture, self.view(depth=1.0), seconds=8, fps=3)
        for frame in frames:
            self.assertTrue(np.array_equal(frame[:, :30], picture[:, :30]))
        self.assertTrue((frames[6] != picture).any())

    def test_check_judges_the_regions_without_it(self):
        report = living.check(painting(), dict(spec('pond', 'balloon'), camera=self.view()['camera']), 8, 3)
        self.assertEqual((report['outside_max_difference'], report['rest_max_difference']), (0, 0))
        self.assertEqual(report['problems'], [])
        self.assertGreater(report['camera']['slides_px'], 3)
        report = living.check(painting(), scene_of(camera={}), 4, 3)
        self.assertEqual(len(report['problems']), 1)
        self.assertIn('camera: moves nothing', report['problems'][0])

    def test_a_walkable_layer_says_no(self):
        with self.assertRaisesRegex(ValueError, 'walkable page'):
            living.patches(painting(), dict(spec('pond'), camera=self.view()['camera']), 4, 6)

    def test_mistakes_say_what_to_do(self):
        for camera, say in (([1], '"camera" is an object'), ({'zoom': 2}, 'camera: unknown key'),
                            ({'amount': 9}, 'camera: "amount"'), ({'areas': {}}, '"areas" is a list'),
                            ({'areas': [{'box': [1, 1, 30, 30]}]}, 'needs "depth"'),
                            ({'areas': [{'depth': 1}]}, 'camera area 1: needs "polygon"')):
            with self.assertRaisesRegex(ValueError, say):
                living.validate(scene_of(camera=camera))

    def test_overlay_shows_the_areas(self):
        picture = painting()
        plain = np.array(living.overlay(picture, scene_of()))
        shown = np.array(living.overlay(picture, self.view()))
        self.assertTrue((plain != shown).any())


class Commands(unittest.TestCase):
    def run_command(self, *words):
        parser = argparse.ArgumentParser()
        living.add_cli(parser.add_subparsers())
        args = parser.parse_args(['living', *[str(w) for w in words]])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = args.run(args)
        return code, out.getvalue()

    def test_init_overlay_animate_check(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            picture = folder / 'scene.png'
            Image.fromarray(painting(), 'RGBA').convert('RGB').save(picture)
            self.assertEqual(self.run_command('init', picture)[0], 0)
            starter = folder / 'scene.living.json'
            self.assertEqual(living.load(starter)['regions'], [])
            with self.assertRaisesRegex(ValueError, 'no regions yet'):
                self.run_command('animate', picture, '-o', folder / 'anim')
            with self.assertRaisesRegex(ValueError, '--force'):
                self.run_command('init', picture)
            every = starter.read_text().replace('  // {', '  {')              # all examples switched on
            (folder / 'every.json').write_text(every.replace('// "camera"', '"camera"'))
            self.assertEqual(len(living.load(folder / 'every.json')['regions']), 14)
            self.assertEqual(len(living.load(folder / 'every.json')['camera']['areas']), 1)
            friend = Image.new('RGBA', (40, 60), (0, 0, 0, 0))                 # the walker the example names
            ImageDraw.Draw(friend).ellipse((8, 4, 32, 58), fill=(120, 70, 160, 255))
            friend.save(folder / 'walker.png')
            self.run_command('overlay', picture, '--spec', folder / 'every.json', '-o', folder / 'o.png')
            with Image.open(folder / 'o.png') as shown:
                self.assertGreaterEqual(shown.width, 1200)

            starter.write_text(json.dumps(spec('pond', 'balloon', 'mill')))
            code, said = self.run_command('animate', picture, '-o', folder / 'anim', '--seconds', 1,
                                          '--fps', 6, '--format', 'webp,gif,frames')
            self.assertEqual(code, 0)
            saved = Image.open(folder / 'anim' / 'living.webp')
            self.assertEqual((saved.n_frames, saved.size), (6, (W, H)))
            frames = living.frames(painting(), spec('pond', 'balloon', 'mill'), 1, 6)
            saved.seek(3)
            self.assertTrue(np.array_equal(np.array(saved.convert('RGBA')), frames[3]))
            self.assertTrue((folder / 'anim' / 'living.gif').is_file())
            self.assertEqual(len(list((folder / 'anim' / 'frames').glob('*.png'))), 6)
            code, said = self.run_command('check', picture, '-o', folder / 'check', '--strict', '--fps', 6)
            self.assertEqual(code, 0, said)
            self.assertTrue((folder / 'check' / 'motion.png').is_file())
            self.assertTrue((folder / 'check' / 'living_check.json').is_file())

            starter.write_text(json.dumps({'size': [W, H], 'regions': [], 'camera': {
                'depth': 0.3, 'areas': [{'box': [80, 60, 160, 120], 'depth': 1.5}]}}))
            code, said = self.run_command('animate', picture, '-o', folder / 'sway', '--seconds', 2,
                                          '--fps', 4, '--format', 'frames')
            self.assertEqual(code, 0)
            self.assertIn('a camera', said)
            self.assertEqual(len(list((folder / 'sway' / 'frames').glob('*.png'))), 8)


if __name__ == '__main__':
    unittest.main()
