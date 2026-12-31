"""The clips that move an arm far: wave, attack and cast, on the chibi test_puppet draws."""

import math
import sys
import unittest
from pathlib import Path

try:
    import numpy as np
    from scipy import ndimage  # noqa: F401
except ImportError as error:
    raise unittest.SkipTest(f"{error.name} is not installed")

sys.path.insert(0, str(Path(__file__).resolve().parent))        # however the tests are run
from test_puppet import EYES, bare_frames, chibi_rig, paint, pieces, rest_difference     # noqa: E402

from puppet import cli, matte, motion, warp                     # noqa: E402
from puppet.puppet import Puppet                                # noqa: E402

SHOULDER, HAND = (138, 265), (115, 318)          # of the free arm
TIP, BUTT = (286, 144), (258, 344)               # of the stick


def setUpModule():
    global CUT, PUPPET
    CUT = matte.separate(paint()[0])
    PUPPET = Puppet(CUT["figure"], chibi_rig(), CUT["shadow"])


def rigged(**changes):
    """The test rig with some parts changed: rigged(arm_left={"cut": False})."""
    rig = chibi_rig()
    for name, change in changes.items():
        next(p for p in rig["parts"] if p["name"] == name).update(change)
    return rig


def moved(pup, clip, t, part, point):
    """Where a point of the painting is at time t of a clip."""
    pup = pup.for_clip(clip)
    world = pup.transforms(motion.pose(clip, t, pup.rig))
    local = [point[0] - pup.offset[0], point[1] - pup.offset[1]]
    return warp.apply(world[part], np.array([local], float))[0] + pup.offset


class Lifting(unittest.TestCase):
    def test_a_far_swinging_arm_comes_off_the_sheet(self):
        self.assertNotIn("arm_left", PUPPET.loose)
        self.assertIn("arm_left", PUPPET.for_clip("wave").loose)
        self.assertIs(PUPPET.for_clip("idle"), PUPPET)

    def test_a_rig_that_has_chosen_is_left_alone(self):
        for choice in ({"cut": False}, {"swing": 0.5}):
            pup = Puppet(CUT["figure"], rigged(arm_left=choice), CUT["shadow"])
            self.assertIs(pup.for_clip("wave"), pup, choice)

    def test_the_rest_frame_is_still_the_painting(self):
        self.assertLessEqual(rest_difference(PUPPET.for_clip("wave"), CUT["figure"]), 2)

    def test_the_joint_stays_covered(self):
        """Turning a lifted arm must not open a gap at the shoulder."""
        pup = PUPPET.for_clip("wave")
        pad = pup.pad_for(["wave"])
        frame = matte.straight(pup.render(motion.pose("wave", 0.5, pup.rig), 0.5, pad,
                                          glow=False, particles=False, shadow=False))
        x, y = SHOULDER[0] - pup.offset[0] + pad[0], SHOULDER[1] - pup.offset[1] + pad[1]
        self.assertGreater(int(frame[y - 3:y + 4, x - 3:x + 4, 3].min()), 200)


class Wave(unittest.TestCase):
    def test_the_free_hand_goes_up_beside_the_head(self):
        for t in (0.35, 0.5, 0.65):
            x, y = moved(PUPPET, "wave", t, "arm_left", HAND)
            self.assertLess(y, SHOULDER[1], f"the hand is below the shoulder at {t}")
            self.assertLess(x, SHOULDER[0])
            for eye in EYES:
                self.assertGreater(math.dist((x, y), eye), 24, f"the hand covers an eye at {t}")

    def test_it_stays_whole_and_ends_where_it_began(self):
        frames = bare_frames("wave", PUPPET.for_clip("wave"))
        self.assertEqual(cli.check_clip(PUPPET, "wave"), [])
        for i, frame in enumerate(frames):
            self.assertEqual(pieces(frame), 1, f"frame {i} came apart")
        self.assertLessEqual(int(np.abs(frames[0] - frames[-1].astype(float)).max()), 2)

    def test_full_hands_are_reported(self):
        rig = chibi_rig()
        rig["parts"].append({"name": "cup", "role": "item", "side": "left", "pivot": list(HAND),
                             "polygon": [[96, 306], [134, 306], [134, 334], [96, 334]]})
        pup = Puppet(CUT["figure"], rig, CUT["shadow"])
        animation = pup.animate("wave")
        self.assertIn("both hands are full", " ".join(animation.extra["notes"]))
        self.assertEqual(motion.pose("wave", 0.5, pup.rig).parts["arm_left"].angle, 0)


class Attack(unittest.TestCase):
    def test_it_winds_up_and_strikes_with_what_it_holds(self):
        rest = TIP[0]
        self.assertLess(moved(PUPPET, "attack", 0.32, "stick", TIP)[0], rest - 8, "no wind-up")
        self.assertGreater(moved(PUPPET, "attack", 0.5, "stick", TIP)[0], rest + 20, "no strike")

    def test_a_hanging_thing_is_swung_the_other_way(self):
        pup = Puppet(CUT["figure"], rigged(stick={"pivot": [284, 170]}), CUT["shadow"])
        self.assertEqual(motion.Pose(pup.rig).stands(pup.parts["stick"], 1), -1)
        self.assertGreater(moved(pup, "attack", 0.5, "stick", BUTT)[0], BUTT[0] + 20)

    def test_it_stays_whole_and_ends_where_it_began(self):
        frames = bare_frames("attack", PUPPET.for_clip("attack"))
        self.assertEqual(cli.check_clip(PUPPET, "attack"), [])
        for i, frame in enumerate(frames):
            self.assertEqual(pieces(frame), 1, f"frame {i} came apart")
        self.assertLessEqual(float(np.abs(frames[0] - frames[-1].astype(float)).mean()), 0.2)

    def test_the_sweep_shows_only_during_the_blow(self):
        pup = PUPPET.for_clip("attack")
        self.assertIsNone(motion.pose("attack", 0.2, pup.rig).trail)
        self.assertIsNone(motion.pose("attack", 0.8, pup.rig).trail)
        pose = motion.pose("attack", 0.5, pup.rig)
        pad = pup.pad_for(["attack"])
        with_sweep = pup.render(pose, 0.5, pad, glow=False, sparkles=False, shadow=False)
        without = pup.render(pose, 0.5, pad, glow=False, sparkles=False, shadow=False, particles=False)
        self.assertGreater(int((np.abs(with_sweep - without).max(axis=2) > 0.1).sum()), 200)


class Cast(unittest.TestCase):
    def test_the_arm_by_the_first_light_casts(self):
        rig = chibi_rig()
        rig["parts"].append({"name": "cup", "role": "item", "side": "left", "pivot": list(HAND),
                             "polygon": [[96, 306], [134, 306], [134, 334], [96, 334]]})
        for centre, side in (((286, 164), "right"), ((110, 320), "left")):
            rig["glows"] = [{"center": list(centre), "radius": 15, "color": "#ffa41e"}]
            pup = Puppet(CUT["figure"], rig, CUT["shadow"])
            self.assertEqual(motion.Pose(pup.rig).casting_side(), [side])


if __name__ == "__main__":
    unittest.main()
