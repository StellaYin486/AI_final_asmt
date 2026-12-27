"""Synthetic offline geometry and timing tests. No device or model access."""
import math
import unittest

import numpy as np

from gesture_lab.features import flick_trace, measure, vector


def palm():
    # Pixel coordinates. Index root is 20 px to the left of middle root.
    p = np.zeros((21, 3))
    p[0] = (150, 240, 0)
    p[1:5] = [(118, 210, 3), (105, 185, 6), (101, 150, 0), (101, 123, 4)]
    for i, x in enumerate((130, 150, 170, 190)):
        root = 5 + 4*i
        p[root:root + 4, :2] = [(x, 140), (x, 110), (x, 90), (x, 70)]
    return p


def normal(p, w=640, h=360):
    return (p / [w, h, w]).tolist(), w, h


class GeometryTests(unittest.TestCase):
    def test_units_and_angles(self):
        p = palm()
        f = measure(*normal(p))
        self.assertAlmostEqual(f["span"], 100)
        self.assertAlmostEqual(f["pinch8"], math.hypot(29, 53)/100)
        self.assertAlmostEqual(f["pinch12"], math.hypot(49, 53)/100)
        self.assertAlmostEqual(f["cross"], .2)
        self.assertFalse(f["crossed"])
        self.assertAlmostEqual(f["index_angle"], 180)
        p[11] = (165, 110, 0)
        self.assertAlmostEqual(measure(*normal(p))["middle_angle"], 90)

    def test_projection_and_reversed_order_are_distinct(self):
        p = palm()
        p[8, 0], p[12, 0] = 154, 127
        f = measure(*normal(p))
        self.assertLess(f["cross"], 0)
        self.assertTrue(f["crossed"])
        # Reversed tips, but the short finger ends before the crossing.
        p[10:13, 0] = [150, 150, 150]
        p[10:13, 1] = [135, 130, 125]
        f = measure(*normal(p))
        self.assertLess(f["cross"], 0)
        self.assertFalse(f["crossed"])
        # A projected intersection can occur even with uncrossed tips.
        p = palm()
        p[6, 0], p[10, 0] = 160, 125
        f = measure(*normal(p))
        self.assertGreater(f["cross"], 0)
        self.assertTrue(f["crossed"])

    def test_mirror_translation_scale_rotation_and_aspect(self):
        p = palm()
        p[8] = (180, 70, -10)
        v = vector(*normal(p))
        self.assertEqual(v.shape, (72,))
        self.assertTrue(np.isfinite(v).all())
        rotated = p[:, [1, 0, 2]] * [-1, 1, 1] + [255, 0, 0]
        for q in (p, rotated, p * [-1, 1, 1] + [340, 0, 0]):
            changed = q * 1.7 + [33, 102, 14]
            np.testing.assert_allclose(v, vector(*normal(changed, 800, 720)), atol=1.e-7)

    def test_reject_unusable_inputs(self):
        bad = palm()
        bad[12, 2] = np.nan
        for args in (normal(bad), normal(np.zeros_like(bad)), normal(palm()[1:]),
                     (palm(), -1, 480), (palm(), 200, float('nan'))):
            with self.assertRaises(ValueError):
                measure(*args)
            with self.assertRaises(ValueError):
                vector(*args)


class FlickTests(unittest.TestCase):
    def sample(self, gaps, step=.033):
        return flick_trace(np.arange(len(gaps))*step, gaps)

    def test_first_flick_confirmation(self):
        gaps = ([.2]*6 + [.41, .72, .71])*2
        r = self.sample(gaps)
        self.assertTrue(r["fired"])
        self.assertTrue(r["armed"])
        self.assertAlmostEqual(r["release"], 7*.033)
        self.assertAlmostEqual(r["time"], 8*.033)
        self.assertGreater(r["peak_speed"], 2.5)

    def test_reject_steady_noisy_and_slow(self):
        for gaps in ([], [None]*10, [.1]*15, [.8]*10, [.1, .8, .85],
                     [.2]*8 + [.8], [.2]*8 + [.8, .1, .2, .75, .7],
                     [.01, .27]*5 + [.8, .8],
                     [.2]*8 + list(np.linspace(.2, .95, 25))):
            self.assertFalse(self.sample(gaps)["fired"], gaps)

    def test_discontinuity_cannot_fake_motion(self):
        for gap in (None, np.nan, -1):
            self.assertFalse(self.sample([.18]*7+[gap, .9, .85])["fired"])
            self.assertFalse(self.sample([.18]*7+[.9, gap, .85])["fired"])
        t = [0, .03, .06, .10, .13, .65, .69]
        self.assertFalse(flick_trace(t, [.15]*5+[.7, .72])["fired"])
        self.assertTrue(self.sample([.2]*6+[None]+[.2]*6+[.7, .71])["fired"])

    def test_timing_is_in_seconds(self):
        for fps in (15, 24, 30, 60, 120):
            gaps = [.15] * int(fps*.30) + [.8]*4
            self.assertTrue(self.sample(gaps, 1/fps)["fired"], fps)
        # Same shape as positive example but too little preparation time.
        self.assertFalse(self.sample([.2]*6+[.7]*4, 1/100)["fired"])

    def test_malformed_timebase(self):
        for times in ([0, .1], [0, .1, .1], [0, np.inf, .2], [0, .1, -.1]):
            with self.assertRaises(ValueError):
                flick_trace(times, [.1]*3)
