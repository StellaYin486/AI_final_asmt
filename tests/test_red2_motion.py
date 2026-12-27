"""Synthetic side-on left wrist motion. No camera or stored hand data."""
from math import cos, radians, sin
import unittest

import numpy as np

from gesture_lab.session import observation
from tests.test_red_motion import (CUE, HEIGHT, NORMAL, SLOW, UP, WIDTH, pitch,
                                   sequence as original_sequence)

UNITS = np.array([WIDTH, HEIGHT, WIDTH])


def sequence(kind, fps=30, yaw=90):
    """Pinky toward the screen (+90), thumb toward it (-90), or old pose (0)."""
    rows = original_sequence(kind, fps)
    if yaw == 0:
        return rows
    c, s = cos(radians(yaw)), sin(radians(yaw))
    side = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    duration = SLOW if kind == "slow" else NORMAL
    for i, row in enumerate(rows):
        if row["points"] is None:
            continue
        u = min(1., max(0., (i / fps - CUE) / duration))
        u = u * u * (3 - 2 * u)
        angle = {"partial": 35*u, "away": -82*u, "direct": 82,
                 "hold": 0, "drop": 0, "curl": 0}.get(kind, 82*u)
        movement = pitch(angle)
        if kind == "side":
            a = radians(82*u)
            movement = np.array([[cos(a), sin(a), 0], [-sin(a), cos(a), 0], [0,0,1]])
        # Factor out the existing motion and reapply it AFTER yaw, keeping
        # finger articulation, wrist translation, timestamps and gaps intact.
        p = np.asarray(row["points"]) * UNITS
        p = (p - p[0]) @ movement.T @ side @ movement + p[0]
        rows[i] = observation(row["t"], [(p / UNITS, row["side"])])
    return rows


def analyze(rows):
    from gesture_lab.red2 import replay
    return replay(rows, WIDTH, HEIGHT)


class SideWristTests(unittest.TestCase):
    def test_geometry_and_depth_preserved_under_horizontal_mirror(self):
        p = np.asarray([r["points"] for r in sequence("release")]) * UNITS
        self.assertTrue(np.all(p[:, 0] == p[0, 0]))
        radii = np.linalg.norm(p - p[:, :1], axis=2)
        np.testing.assert_allclose(radii[0], np.linalg.norm(UP, axis=1), atol=.003)
        self.assertLess(np.ptp(radii, axis=0).max(), .003)
        self.assertLess(p[0, 17, 2] - p[0, 5, 2], -60)
        self.assertLess(p[0, 8, 1] - p[0, 5, 1], -70)
        self.assertLess(p[-1, 8, 2] - p[-1, 5, 2], -70)
        # Mirroring changes only x. The finger nearer the camera stays nearer.
        mirror = p.copy()
        mirror[:, :, 0] = WIDTH - mirror[:, :, 0]
        self.assertLess(mirror[0, 17, 2], mirror[0, 5, 2])
        self.assertGreater(sequence("hold", yaw=-90)[0]["points"][17][2], 0)

    def test_forward_and_slow_release_across_frame_rates(self):
        for kind in ("release", "slow"):
            for fps in (15, 24, 30, 60):
                with self.subTest(kind=kind, fps=fps):
                    event = analyze(sequence(kind, fps))
                    self.assertTrue(event["armed"])
                    self.assertLess(event["armed_at"], CUE)
                    self.assertTrue(event["fired"])
                    self.assertLess(CUE, event["fired_at"])
                    self.assertLess(event["fired_at"], 4)
                    self.assertEqual(sum(e["kind"] == "fire" for e in event["events"]), 1)

    def test_reject_original_and_reversed_edge(self):
        for yaw in (0, -90):
            for kind in ("release", "slow", "hold"):
                with self.subTest(yaw=yaw, kind=kind):
                    event = analyze(sequence(kind, yaw=yaw))
                    self.assertFalse(event["armed"])
                    self.assertFalse(event["fired"])

    def test_reject_no_charge_or_wrong_fingers(self):
        for kind in ("direct", "fist", "two_fingers"):
            with self.subTest(kind=kind):
                event = analyze(sequence(kind))
                self.assertFalse(event["armed"])
                self.assertFalse(event["fired"])

    def test_charge_but_no_release(self):
        for kind in ("hold", "partial", "curl", "side", "drop", "away",
                     "gap", "multi", "jump"):
            with self.subTest(kind=kind):
                event = analyze(sequence(kind))
                self.assertTrue(event["armed"])
                self.assertLess(event["armed_at"], CUE)
                self.assertFalse(event["fired"])

    def test_hand_label_does_not_determine_orientation(self):
        rows = sequence("release")
        event = analyze(rows)
        self.assertTrue(event["fired"])
        self.assertEqual(event, analyze([dict(r, side="Left") for r in rows]))

    def test_one_frame_and_expired_window_cannot_release(self):
        rows = sequence("hold")
        rows[60] = sequence("direct")[60]
        self.assertFalse(analyze(rows)["fired"])
        late = [dict(r, t=r["t"] + 4 - CUE) for r in sequence("release")]
        self.assertFalse(analyze(late)["fired"])
