"""Synthetic 21-point wrist rotations, without a camera or personal samples."""
from math import cos, radians, sin
import unittest

import numpy as np

from gesture_lab.session import observation

WIDTH, HEIGHT = 640, 360
CUE = 1.25
NORMAL, SLOW = .45, 1.40
# Mirrored left hand with its back facing the lens. Relative to the wrist,
# x increases to the right, y downward, and negative z points at the lens.
# The three folded fingers curl away from the lens. The thumb crosses them.
UP = np.array([
    [0, 0, 0],
    [-26, -23, 10], [-37, -47, 28], [-22, -62, 42], [-4, -64, 45],
    [-31, -77, -6], [-33, -111, -8], [-34, -132, -10], [-34, -149, -11],
    [-8, -83, -6], [-7, -90, 29], [-6, -66, 35], [-6, -61, 18],
    [14, -78, -3], [14, -84, 30], [13, -62, 34], [12, -58, 18],
    [33, -66, 3], [33, -70, 29], [31, -53, 32], [29, -49, 19],
], dtype=float)


def pitch(degrees):
    """Rotation about the horizontal axis, acting on row vectors."""
    c, s = cos(radians(degrees)), sin(radians(degrees))
    return np.array([[1, 0, 0], [0, c, s], [0, -s, c]])


def sequence(kind, fps=30):
    """Four-second observation stream with one movement after the cue."""
    if kind not in {"release", "slow", "hold", "direct", "partial", "curl",
                    "side", "drop", "gap", "multi", "away", "thumb_out",
                    "front", "fist", "two_fingers", "jump"}:
        raise ValueError(kind)
    duration = SLOW if kind == "slow" else NORMAL
    rows = []
    for i in range(round(4 * fps)):
        t = i / fps
        u = min(1., max(0., (t - CUE) / duration))
        u = u * u * (3 - 2 * u)
        p = UP.copy()
        angle = 82 * u
        if kind in ("hold", "drop", "curl", "side"):
            angle = 0
        elif kind == "direct":
            angle = 82
        elif kind == "partial":
            angle = 35 * u
        elif kind == "away":
            angle = -angle
        elif kind == "front":
            p[:, (0, 2)] *= -1  # rotate about vertical axis, palm faces lens
        elif kind == "thumb_out":
            p[2:5] = [[-52, -34, 6], [-75, -40, 5], [-93, -43, 5]]
        elif kind == "two_fingers":
            p[10:13] = [[-7, -119, -8], [-7, -143, -9], [-7, -161, -10]]
        if kind in ("fist", "curl"):
            # Fold the index in place, rotating individual bones rather
            # than simply shortening the projected fingertip distance.
            bend = u if kind == "curl" else 1.
            for j, a in enumerate((-79, -164, -244), 6):
                p[j] = p[j-1] + (UP[j] - UP[j-1]) @ pitch(a * bend)
        if kind == "side":
            a = radians(82 * u)
            p[:, :2] = p[:, :2] @ [[cos(a), sin(a)], [-sin(a), cos(a)]]
        p = p @ pitch(angle) + [320, 230, 0]
        if kind == "drop":
            p[:, 1] += u * 170
        if kind == "jump" and u >= .5:
            p[:, 0] += 170
        points = p / [WIDTH, HEIGHT, WIDTH]
        hands = [(points, "Right")]
        if kind == "drop" and u >= .75:
            hands = []
        if CUE < t < CUE + duration:
            if kind == "gap":
                hands = []
            if kind == "multi":
                hands.append((points - [.28, 0, 0], "Left"))
        rows.append(observation(t, hands))
    return rows


def analyze(rows):
    from gesture_lab.red import replay
    return replay(rows, WIDTH, HEIGHT)


class RedMotionTests(unittest.TestCase):
    def test_fixed_wrist_rigid_palm_and_straight_index(self):
        p = np.asarray([r["points"] for r in sequence("release")]) * [WIDTH, HEIGHT, WIDTH]
        self.assertTrue(np.all(p[:, 0] == p[0, 0]))
        self.assertGreater(np.cross(p[0, 5]-p[0, 0], p[0, 17]-p[0, 0])[2], 0)
        # Distances to the wrist and finger bones survive the rotation.
        radii = np.linalg.norm(p-p[:, :1], axis=2)
        self.assertLess(np.ptp(radii, axis=0).max(), .003)
        index = p[:, 8] - p[:, 5]
        self.assertLess(index[0, 1], -70)
        self.assertLess(index[-1, 2], -70)
        self.assertLess(p[-1, 5, 2], p[0, 5, 2]-60)

    def test_regular_and_slow_turn(self):
        for kind in ("release", "slow"):
            for fps in (15, 24, 30, 60):
                with self.subTest(kind=kind, fps=fps):
                    event = analyze(sequence(kind, fps))
                    self.assertTrue(event["armed"])
                    self.assertLess(event["armed_at"], CUE)
                    self.assertTrue(event["fired"])
                    self.assertGreater(event["fired_at"], CUE)
                    self.assertLess(event["fired_at"], 4)

    def test_wrong_charge_or_no_charge(self):
        for kind in ("direct", "thumb_out", "front", "fist", "two_fingers"):
            with self.subTest(kind=kind):
                event = analyze(sequence(kind))
                self.assertFalse(event["armed"])
                self.assertFalse(event["fired"])

    def test_foreshortening_or_motion_alone_does_not_release(self):
        for kind in ("hold", "partial", "curl", "side", "drop", "away"):
            with self.subTest(kind=kind):
                event = analyze(sequence(kind))
                self.assertTrue(event["armed"])
                self.assertFalse(event["fired"])

    def test_lost_track_or_changed_hand_cannot_inherit_charge(self):
        for kind in ("gap", "multi", "jump"):
            with self.subTest(kind=kind):
                event = analyze(sequence(kind))
                self.assertTrue(event["armed"])
                self.assertFalse(event["fired"])

    def test_one_frame_and_late_release_do_not_count(self):
        rows = sequence("hold")
        rows[60] = sequence("direct")[60]
        self.assertFalse(analyze(rows)["fired"])
        late = [dict(r, t=r["t"]+4-CUE) for r in sequence("release")]
        self.assertFalse(analyze(late)["fired"])

    def test_replay_one_action_per_window_and_ignore_estimated_side(self):
        rows = sequence("release")
        first = analyze(rows)
        again = rows[:60] + [dict(r, t=r["t"]+2, side="Left") for r in rows[:60]]
        event = analyze(again)
        self.assertEqual(event["fired_at"], first["fired_at"])
        self.assertEqual(sum(e["kind"] == "fire" for e in event["events"]), 1)
        self.assertEqual(analyze([dict(r, side="Left") for r in rows]), first)
