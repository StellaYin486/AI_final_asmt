"""Synthetic proof of staggered finger separation and direction. No camera."""
import unittest

import numpy as np

from gesture_lab import joint
from tests.test_joint import CONFIG
from tests.test_purple_turn import CHARGE, OPEN, WIDTH, HEIGHT


def pose(hand, degrees, thumb=0):
    points = hand.copy()
    points[:, 0] *= -1
    points[4, 2] += thumb
    c, s = np.cos(np.deg2rad(degrees)), np.sin(np.deg2rad(degrees))
    points = points @ [[1, 0, 0], [0, c, s], [0, -s, c]]
    return (points + [WIDTH/2, HEIGHT/2, 0]) / [WIDTH, HEIGHT, WIDTH]


PINCH = pose(CHARGE, -70, 53)
WIDE = pose(OPEN, -70)
BOTH = pose(OPEN, -65)
DIP = pose(OPEN, -62, -17)


def stream(motion, step=1/30, prefix=15):
    return [joint.observation(i*step, [(p, CONFIG["left_tag"])])
            for i, p in enumerate([PINCH]*prefix + motion)]


def replay(rows, version=joint.VERSION):
    tracker = joint.Tracker(WIDTH, HEIGHT, dict(CONFIG, rule=version))
    return [event for row in rows if (event := tracker.push(row))]


class SpreadTests(unittest.TestCase):
    def no_cast(self, rows):
        out = replay(rows)
        self.assertEqual([e["skill"] for e in out if e["event"] == "lock"], ["purple"])
        self.assertFalse(any(e["event"] == "cast" for e in out))

    def test_staggered_cues_and_original_charge_clock(self):
        for first in (BOTH, DIP):
            rows = stream([WIDE]*3 + [first, DIP, DIP])
            self.assertEqual([e["event"] for e in replay(rows, joint.V2)], ["lock"])
            self.no_cast(rows[:-1])
            lock, cast = replay(rows)
            self.assertEqual((lock["event"], cast["event"]), ("lock", "cast"))
            self.assertEqual(cast["t"], rows[-1]["t"])
            self.assertAlmostEqual(lock["t"] + cast["charge_s"], rows[-3]["t"])

    def test_no_spike_stale_spread_or_reclosing(self):
        for motion in ([WIDE]*2 + [DIP]*6, [WIDE]*8, [DIP]*10,
                       [WIDE]*3 + [pose(OPEN, -70, -17)]*5 + [DIP]*3,
                       [WIDE]*3 + [DIP, pose(OPEN, -62, -32)] + [DIP]*5,
                       [WIDE]*3 + [DIP, PINCH] + [DIP]*6):
            self.no_cast(stream(motion))

    def test_missing_dual_and_tag_conflict_break_relaxed_confirmation(self):
        for hands in ([], [(DIP, CONFIG["right_tag"])],
                      [(DIP, CONFIG["right_tag"]), (DIP, CONFIG["left_tag"])]):
            rows = stream([WIDE]*3 + [DIP]*6)
            rows[19] = joint.observation(rows[19]["t"], hands)
            self.no_cast(rows)
        rows = stream([WIDE]*3 + [DIP, DIP, BOTH])
        rows[-1]["side"] = CONFIG["right_tag"]
        self.no_cast(rows)

    def test_15hz_vote_tolerance_keeps_four_matching_observations(self):
        rows = stream([WIDE]*3 + [DIP]*2, step=.066675, prefix=8)
        self.assertEqual([e["event"] for e in replay(rows)], ["lock", "cast"])
        self.assertFalse(replay(rows, joint.V2))
        self.assertFalse(replay(stream([WIDE]*3 + [DIP]*2, step=.0672, prefix=8)))
        # The fourth vote lies just outside 200 ms and has the wrong tag.
        first = rows[:5]
        first[1]["side"] = CONFIG["right_tag"]
        self.assertFalse(replay(first))
