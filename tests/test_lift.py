"""python3 -m unittest tests.test_lift      taking a painted thing out of its picture (pictures made here)"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'kit'))

from puppet import lift, living

SKY = (244, 196, 162)


def blades(angle=0.0, size=(160, 160), pivot=(80, 80), fill=(228, 214, 196), line=(188, 160, 140), k=4):
    """Pale blades with a faint outline on a pale sky, drawn large and shrunk so their edges are soft."""
    w, h = size
    picture = Image.new('RGB', (w * k, h * k), SKY)
    d = ImageDraw.Draw(picture)
    px, py = pivot
    traces = []
    for i in range(3):
        a = math.radians(angle + 90 + 120 * i)
        ux, uy = math.cos(a), -math.sin(a)
        corners = [(px + 6 * ux + 4 * uy, py + 6 * uy - 4 * ux), (px + 54 * ux + 4 * uy, py + 54 * uy - 4 * ux),
                   (px + 54 * ux - 4 * uy, py + 54 * uy + 4 * ux), (px + 6 * ux - 4 * uy, py + 6 * uy + 4 * ux)]
        d.polygon([(x * k, y * k) for x, y in corners], fill=fill, outline=line, width=k)
        traces.append(corners)
    d.ellipse(((px - 8) * k, (py - 8) * k, (px + 8) * k, (py + 8) * k), fill=fill, outline=line, width=k)
    picture = picture.resize(size, Image.BOX).convert('RGBA')
    return np.array(picture), traces


def mask(size, polygon, grow=0):
    image = Image.new('L', size, 0)
    ImageDraw.Draw(image).polygon([(x, y) for x, y in polygon], fill=255)
    out = np.array(image) > 0
    return ndimage.binary_dilation(out, iterations=grow) if grow else out


class Cut(unittest.TestCase):
    def test_a_pale_thin_blade_stays_whole(self):
        picture, traces = blades()
        truth = mask((160, 160), traces[0])
        loose = mask((160, 160), traces[0], grow=2)          # a hand trace is a little outside
        values = living._premultiplied(picture)
        back = lift.behind(values, ndimage.binary_dilation(loose, iterations=5))
        _, cover = lift.cut(values, loose, back)
        core = ndimage.binary_erosion(truth, iterations=1)
        self.assertGreater((cover[core] > 0.9).mean(), 0.95, 'the blade keeps its paint')
        self.assertLess(cover[~ndimage.binary_dilation(truth, iterations=4)].max(), 0.05, 'no sky comes along')

    def test_the_backdrop_is_taken_out_of_soft_edges(self):
        big = Image.new('RGB', (400, 400), (255, 255, 255))
        ImageDraw.Draw(big).ellipse((100, 100, 300, 300), fill=(200, 30, 30))
        picture = np.array(big.resize((100, 100), Image.BOX).convert('RGBA'))
        inside = mask((100, 100), [(50 + 27 * math.cos(t / 8), 50 + 27 * math.sin(t / 8)) for t in range(51)])
        values = living._premultiplied(picture)
        back = lift.behind(values, ndimage.binary_dilation(inside, iterations=5))
        layer, cover = lift.cut(values, inside, back)
        on_black = layer[..., :3]                             # premultiplied: exactly what black shows
        edge = (cover > 0.2) & (cover < 0.8)
        self.assertTrue(edge.any())
        self.assertLess(on_black[edge][:, 1].mean(), 60, 'no white fringe')


class Behind(unittest.TestCase):
    def test_a_stripe_runs_on_behind_a_thin_gap(self):
        truth = np.zeros((80, 80, 4), np.float32) + (240, 190, 160, 255)
        yy, xx = np.mgrid[0:80, 0:80]
        truth[(yy - 0.5 * xx > 8) & (yy - 0.5 * xx < 20)] = (90, 70, 120, 255)      # a sloping dark band
        hole = np.zeros((80, 80), bool)
        hole[10:70, 36:46] = True
        seen = truth.copy()
        seen[hole] = (0, 255, 0, 255)
        filled = lift.behind(seen, hole)
        self.assertLess(np.abs(filled - truth)[hole][:, :3].mean(), 12)
        self.assertTrue(np.array_equal(filled[~hole], seen[~hole]))

    def test_other_things_are_not_smeared_in(self):
        picture = np.zeros((60, 60, 4), np.float32) + (200, 200, 200, 255)
        other = np.zeros((60, 60), bool)
        other[20:40, 36:50] = True
        picture[other] = (255, 0, 0, 255)
        hole = np.zeros((60, 60), bool)
        hole[20:40, 20:34] = True
        filled = lift.behind(picture, hole, avoid=other)
        self.assertLess(np.abs(filled - (200, 200, 200, 255))[hole].max(), 8)


    def test_nothing_is_made_up_around_a_thing_alone_on_a_clear_layer(self):
        alone = np.zeros((60, 60, 4), np.float32)
        alone[10:50, 25:35] = (90, 60, 30, 255)
        hole = np.zeros((60, 60), bool)
        hole[8:52, 23:37] = True
        self.assertEqual(float(lift.behind(alone, hole)[hole].max()), 0.0)
        self.assertEqual(float(lift.behind(alone, np.ones((60, 60), bool)).max()), 0.0)


class Hub(unittest.TestCase):
    def test_a_small_round_middle_stays_put_but_a_wheel_turns_whole(self):
        yy, xx = np.mgrid[0:101, 0:101] + 0.5
        from_middle = np.hypot(xx - 50.5, yy - 50.5)
        mill = (from_middle < 8) | ((np.abs(yy - 50.5) < 3) & (xx > 50) & (xx < 95))
        hub = lift.hub(mill, (50.5, 50.5))
        self.assertTrue(hub[50, 50] and not hub[50, 70])
        self.assertFalse(lift.hub(from_middle < 30, (50.5, 50.5)).any())


class Turning(unittest.TestCase):
    def test_pale_blades_keep_their_shape_as_they_turn(self):
        picture, traces = blades()
        polygon = []
        for c in traces:
            polygon += [(80, 80)] + [c[0], c[1], c[2], c[3]] + [(80, 80)]
        region = {'kind': 'spin', 'polygon': [list(p) for p in polygon], 'pivot': [80, 80]}
        frames = living.frames(picture, {'size': [160, 160], 'regions': [region]}, seconds=4, fps=6)
        self.assertTrue(np.array_equal(frames[0], picture))

        def painted(frame):
            return int((np.abs(frame[..., :3].astype(int) - SKY).max(axis=2) > 14).sum())

        for frame in frames[1:]:
            self.assertAlmostEqual(painted(frame) / painted(picture), 1.0, delta=0.15)


if __name__ == '__main__':
    unittest.main()
