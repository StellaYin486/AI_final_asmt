"""Wrist tolerance checks with synthetic hands, independent of the camera."""
import unittest

import numpy as np

from gesture_lab import red3, red4
from tests.test_red2_motion import CUE, WIDTH, HEIGHT, sequence


def low_rows(kind):
    rows = sequence(kind)
    delta = 1.06 - rows[0]["points"][0][1]
    for row in rows:
        if row["points"] is None:
            continue
        # Keep the initial offset during drops. During a real turn the
        # wrist can rise slightly, keeping all four knuckles in view.
        lift = .14 * np.clip((row["t"] - (CUE - .25)) / .5, 0, 1) if kind in ("release", "slow") else 0
        p = np.asarray(row["points"])
        p[:, 1] += delta - lift
        row["points"] = p.tolist()
    return rows


class LowerWristTests(unittest.TestCase):
    def test_boundary_geometry_and_original_wrist(self):
        p = np.array(sequence("hold")[0]["points"])
        reference = red3.shape(p, WIDTH, HEIGHT)
        p[:, 1] += 1.08 - p[0, 1]
        original = p.copy()
        self.assertIsNone(red3.shape(p, WIDTH, HEIGHT))
        m = red4.shape(p, WIDTH, HEIGHT)
        self.assertTrue(m["edge"] and m["charge"])
        np.testing.assert_array_equal(p, original)
        np.testing.assert_allclose(m["wrist"], p[0, :2] * [WIDTH, HEIGHT])
        for key in ("palm", "scale", "tip2d", "palm2d", "width", "depth"):
            np.testing.assert_allclose(m[key], reference[key], atol=1e-10)
        p[:, 1] += .00001
        self.assertIsNone(red4.shape(p, WIDTH, HEIGHT))

    def test_extra_tolerance_requires_visible_bases_and_index_tip(self):
        p = np.array(low_rows("hold")[0]["points"])
        for joint in (5, 9, 13, 17, 8):
            for axis, value in ((0, -.001), (0, 1.001), (1, -.001), (1, 1.001)):
                with self.subTest(joint=joint, axis=axis, value=value):
                    outside = p.copy()
                    outside[joint, axis] = value
                    self.assertIsNone(red4.shape(outside, WIDTH, HEIGHT))

    def test_low_release_live_replay_and_mirror(self):
        rows = low_rows("release")
        event = red4.replay(rows, WIDTH, HEIGHT)
        self.assertTrue(event["fired"])
        self.assertLess(event["armed_at"], CUE)
        self.assertGreater(event["fired_at"], CUE)
        self.assertEqual(event["resets"], 0)
        tracker = red4.Tracker(WIDTH, HEIGHT)
        for row in rows:
            for point in row["points"]:
                point[0] = 1 - point[0]
            tracker.push(row)
        self.assertEqual(tracker.result(), event)

    def test_hold_partial_and_drop_never_trigger(self):
        for kind in ("hold", "partial", "drop"):
            with self.subTest(kind=kind):
                rows = low_rows(kind)
                event = red4.replay(rows, WIDTH, HEIGHT)
                self.assertTrue(event["armed"])
                self.assertFalse(event["fired"])
                self.assertFalse(red3.replay(rows, WIDTH, HEIGHT)["armed"])
                if kind == "drop":
                    self.assertFalse(event["locked"])
                    self.assertGreater(event["resets"], 0)

    def test_normal_range_unchanged(self):
        for kind in ("release", "slow", "hold", "direct", "partial", "curl"):
            with self.subTest(kind=kind):
                rows = sequence(kind)
                previous = red3.replay(rows, WIDTH, HEIGHT)
                current = red4.replay(rows, WIDTH, HEIGHT)
                self.assertEqual(current, dict(previous, version=red4.VERSION))
