"""Synthetic side-on seals. No camera, files or participant data."""
import unittest

from gesture_lab import void3, void4
from tests.test_blue import FIST, INDEX, OPEN, frame
from tests.test_void import PAIR, SEAL, VEE
from tests.test_void3 import tilt


# The hidden middle fingertip is projected short along the palm axis.
SHORT = tilt(PAIR, 75)
SHORT[11, 1], SHORT[12, 1] = 105, 100
# The same proximal joints are visible, but the tip now looks folded.
PARTIAL = SHORT.copy()
PARTIAL[11, :2], PARTIAL[12, :2] = (138, 103), (142, 120)
WEAK = SHORT.copy()
WEAK[12, 0] += 15


def tracker():
    return void4.Tracker(640, 360, right_tag="Left")


def locked():
    tr = tracker()
    for k in range(10):
        tr.push(frame(k / 30, SHORT))
    assert tr.lock == .30
    return tr


class OccludedSealTests(unittest.TestCase):
    def test_side_shortening_is_scale_rotation_and_mirror_invariant(self):
        self.assertEqual(void3.observe(frame(0, SHORT), 640, 360, "Left").signal, "weak")
        for fps in (15, 24, 30, 60):
            for mirror in (True, False):
                tr = tracker()
                signals = []
                for k in range(2 * fps):
                    pose = SHORT if k < fps else tilt(SEAL)
                    out = tr.push(frame(k / fps, pose * .8, angle=21, mirror=mirror))
                    if out["event"]:
                        signals.append(out["event"])
                self.assertEqual(signals, ["lock", "cast"])
                self.assertTrue(.30 - 1e-6 <= tr.lock < .30 + 1 / fps)
                self.assertTrue(1.5 - 1e-6 <= tr.time - tr.lock < 1.5 + 1 / fps)

    def test_lateral_depth_knuckle_and_handedness_exclusions(self):
        depth = SHORT.copy()
        depth[12, 2] += 20
        apart = SHORT.copy()
        apart[10, 0] += 26
        for shape in (OPEN, INDEX, FIST, PAIR, SEAL, VEE, tilt(INDEX, 75), tilt(VEE, 75),
                      PARTIAL, WEAK, depth, apart):
            tr = tracker()
            for k in range(30):
                tr.push(frame(k / 30, shape))
            self.assertIsNone(tr.lock)
        for overrides in (dict(side="Right"), dict(count=2)):
            tr = tracker()
            for k in range(30):
                tr.push(dict(frame(k / 30, SHORT), **overrides))
            self.assertIsNone(tr.lock)

    def test_knuckles_bridge_only_a_short_visible_run(self):
        self.assertEqual(void4.observe(frame(0, PARTIAL), 640, 360, "Left").signal, "proximal")
        self.assertEqual(void4.observe(frame(0, WEAK), 640, 360, "Left").signal, "weak")
        tr = locked()
        for k in range(10, 56):
            pose = PARTIAL if k < 18 else (WEAK if k == 18 else SHORT)
            tr.push(frame(k / 30, pose))
        self.assertAlmostEqual(tr.time, 1.80)
        tr = locked()
        for k in range(10, 56):
            tr.push(frame(k / 30, PARTIAL if k < 24 else SHORT))
        self.assertEqual(tr.reason, "lost")
        self.assertLessEqual(tr.cancel - tr.lock, void4.MAX_VISIBLE_GAP_S + 1/30)
        self.assertIsNone(tr.time)

    def test_partial_never_completes_a_cast_or_supplies_final_vote(self):
        tr = locked()
        for k in range(10, 55):
            tr.push(frame(k / 30, PARTIAL if k >= 52 else SHORT))
        self.assertIsNone(tr.time)
        self.assertIsNone(tr.push(frame(55 / 30, SHORT))["event"])
        self.assertEqual(tr.push(frame(56 / 30, SHORT))["event"], "cast")

    def test_ambiguity_does_not_restart_clock_after_visible_overlap(self):
        for bad in (frame(0, None), frame(0, WEAK), dict(frame(0, SHORT), side="Right"),
                    dict(frame(0, SHORT), count=2)):
            tr = locked()
            for k in range(10, 14):
                tr.push(frame(k / 30, PARTIAL))
            for k in range(14, 24):
                tr.push(dict(bad, t=k / 30))
            self.assertEqual(tr.reason, "lost")
            self.assertAlmostEqual(tr.cancel - tr.lock, .2 + 1/30)
            self.assertIsNone(tr.time)

    def test_cancel_after_visible_overlap_or_wrist_jump(self):
        for shape in (OPEN, INDEX, VEE, FIST):
            tr = locked()
            tr.push(frame(10 / 30, PARTIAL))
            for k in range(11, 57):
                tr.push(frame(k / 30, shape if k < 20 else SHORT))
            self.assertEqual(tr.reason, "released")
            self.assertAlmostEqual(tr.cancel, 11/30 + .1)
            self.assertIsNone(tr.time)
        tr = locked()
        tr.push(frame(10 / 30, PARTIAL, dx=130))
        self.assertEqual(tr.reason, "switched")
