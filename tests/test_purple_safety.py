"""Synthetic coverage for Purple after lock. No camera or participant data."""
import unittest

import numpy as np

from gesture_lab import fingers3, joint
from gesture_lab.turn import CONFIRM
from tests.test_joint import CONFIG, calibration_clips
from tests.test_purple_turn import WIDTH, HEIGHT, sequence


def events(rows, cfg=CONFIG):
    tracker = joint.Tracker(WIDTH, HEIGHT, cfg)
    return [event for row in rows if (event := tracker.push(row))]


def reversed_tag(row):
    return dict(row, side=CONFIG["right_tag"])


def tilted_release():
    # The fixture is exactly edge-on. Tilt it slightly about the wrist so
    # reflecting the entire hand is distinguishable from a tag flicker.
    a = np.deg2rad(24)
    c, s = np.cos(a), np.sin(a)
    rotation = np.array([[c, 0., -s], [0., 1., 0.], [s, 0., c]])
    size = np.array([WIDTH, HEIGHT, WIDTH])
    rows = sequence("release", mirror=True)
    for row in rows:
        p = np.asarray(row["points"]) * size
        row["points"] = (((p-p[0]) @ rotation + p[0]) / size).tolist()
    return rows


class PurpleSafetyTests(unittest.TestCase):
    def assert_no_release(self, rows):
        result = events(rows)
        self.assertEqual([e["skill"] for e in result if e["event"] == "lock"], ["purple"])
        self.assertNotIn("cast", [e["event"] for e in result])

    def test_tag_change_during_continuous_opening(self):
        # At 1.03 s fingers are already moving but the release is unconfirmed.
        # The same tracked hand remains visible under the other tag thereafter.
        for fps in (15, 30):
            for right in joint.TAGS:
                with self.subTest(fps=fps, right=right):
                    cfg = joint.calibration(calibration_clips(right=right))
                    rows = sequence("release", fps=fps, mirror=True)
                    stream = [dict(r, side=cfg["left_tag"] if r["t"] < 1.03 else right)
                              for r in rows]
                    result = events(stream, cfg)
                    self.assertEqual([(e["event"], e["skill"]) for e in result],
                                     [("lock", "purple"), ("cast", "purple")])
                    self.assertGreaterEqual(result[-1]["t"], 1.1 + CONFIRM)

    def test_isolated_bad_tag_does_not_destroy_a_valid_release(self):
        for index in (16, 34):
            with self.subTest(index=index):
                rows = sequence("release", mirror=True)
                rows[index] = reversed_tag(rows[index])
                self.assertEqual([e["event"] for e in events(rows)], ["lock", "cast"])

    def test_conflict_preserves_opening_time_and_charge_duration(self):
        for kind in ("release", "slow", "compact"):
            for fps in (15, 24, 30, 60):
                with self.subTest(kind=kind, fps=fps):
                    rows = sequence(kind, fps=fps, mirror=True)
                    expected = events(rows)
                    self.assertEqual(expected[-1]["event"], "cast")
                    start = expected[0]["t"] + expected[-1]["charge_s"]
                    changed = [reversed_tag(r) if r["t"] >= start-1e-6 else r for r in rows]
                    self.assertEqual(events(changed), expected)

    def test_static_charge_cannot_transfer_to_a_second_hand(self):
        rows = sequence("release", mirror=True)
        # The label changed and stayed wrong well before any uncurling.
        with self.subTest(change="before_motion"):
            self.assert_no_release([r if r["t"] < .55 else reversed_tag(r) for r in rows])
        # A different hand arrives fully open at the same wrist position.
        held = rows[0]
        opened = reversed_tag(rows[-1])
        with self.subTest(change="instant_open"):
            self.assert_no_release([dict(held if r["t"] < 1. else opened, t=r["t"]) for r in rows])

    def test_shift_or_mirror_during_opening_is_not_label_noise(self):
        for swap in ("translate", "reflect"):
            with self.subTest(swap=swap):
                rows = tilted_release() if swap == "reflect" else sequence("release", mirror=True)
                self.assertEqual([e["event"] for e in events(rows)], ["lock", "cast"])
                for i, r in enumerate(rows):
                    if r["t"] < 1.03:
                        continue
                    p = np.asarray(r["points"])
                    if swap == "reflect":
                        p[:, 0] = 2*p[0, 0] - p[:, 0]
                    else:
                        p[:, 0] += 44 / WIDTH
                    rows[i] = dict(reversed_tag(r), points=p.tolist())
                # Both still satisfy the raw opening geometry. The joint
                # tracker must check continuity as well as the fingertips.
                self.assertTrue(fingers3.replay(rows, WIDTH, HEIGHT)["fired"])
                self.assert_no_release(rows)

    def test_substitution_at_identical_palm_position(self):
        left = sequence("release", mirror=True)
        right = sequence("release", mirror=False)
        # The palm is exactly edge-on, so only the fingers show the jump.
        for index in range(31, 36):
            with self.subTest(index=index):
                self.assert_no_release(left[:index] + right[index:])
        # The incoming, fully open hand can inherit a stale tag temporarily.
        for lag in (1, 2):
            with self.subTest(lag=lag):
                self.assert_no_release([
                    dict(left[0] if i < 30 else right[-1], t=r["t"],
                         side=CONFIG["left_tag"] if i < 30 + lag else CONFIG["right_tag"])
                    for i, r in enumerate(left)])

    def test_ambiguity_cannot_hand_off_or_extend_a_deadline(self):
        rows = sequence("release", mirror=True)
        # Start a continuous motion, then stall just short of confirmation.
        for count in (1, 2):
            with self.subTest(count=count):
                split = rows[30]
                hands = [(split["points"], split["side"])] * 2 if count == 2 else []
                changed = rows[:30] + [joint.observation(split["t"], hands)]
                self.assert_no_release(changed + [reversed_tag(r) for r in rows[31:]])
        stalled = rows[:31] + [dict(reversed_tag(rows[32]), t=i/30) for i in range(31, 84)]
        stalled += [dict(reversed_tag(rows[-1]), t=i/30) for i in range(84, 97)]
        self.assert_no_release(stalled)
        self.assertLess(events(stalled)[-1]["t"], 2.8)

    def test_only_a_single_overlapping_detection_is_recoverable(self):
        rows = sequence("release", mirror=True)
        for count, delta, fires in ((1, 0., True), (2, 0., False), (1, .25, False)):
            with self.subTest(count=count, delta=delta):
                changed = rows.copy()
                for j in range(34, 34 + count):
                    r = rows[j]
                    changed[j] = joint.observation(r["t"], [
                        (r["points"], r["side"]),
                        (np.asarray(r["points"]) + [delta, 0., 0.], CONFIG["right_tag"])])
                result = events(changed)
                self.assertEqual(result[-1]["event"], "cast" if fires else "cancel")
                if fires:
                    self.assertGreaterEqual(result[-1]["t"], rows[35]["t"] + CONFIRM)
                    self.assertAlmostEqual(result[-1]["charge_s"], rows[35]["t"]-result[0]["t"])

    def test_multi_hand_conflict_blocks_opening_in_either_order(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                rows = sequence("release", mirror=True)
                for i in range(32, 38):
                    r = rows[i]
                    hands = [(r["points"], r["side"]),
                             (np.asarray(r["points"]) + [.25, 0., 0.], CONFIG["right_tag"])]
                    rows[i] = joint.observation(r["t"], hands[::-1] if reverse else hands)
                self.assert_no_release(rows)

    def test_gap_during_opening_breaks_confirmation(self):
        # The fixture first looks fully open at frame 33. The original hand
        # must not pass on an unconfirmed release across a tracking gap.
        for gap in ("missing", "stale"):
            with self.subTest(gap=gap):
                rows = sequence("release", mirror=True)
                if gap == "missing":
                    for j in range(34, 38):
                        rows[j] = joint.observation(rows[j]["t"], [])
                else:
                    del rows[34:38]
                self.assert_no_release(rows)

    def test_one_ambiguous_sample_cannot_complete_a_release(self):
        # Two isolated frames of an open hand separated by unreliable input
        # are not a continuous confirmation, even if the hand is recovered.
        for kind in ("missing", "dual", "filtered_dual"):
            with self.subTest(kind=kind):
                rows = sequence("release", mirror=True)[:36]
                self.assertEqual(events(rows)[-1]["event"], "cast")
                r = rows[34]
                if kind == "filtered_dual":
                    rows[34] = dict(r, raw_count=2)
                else:
                    hands = [] if kind == "missing" else [
                        (r["points"], r["side"]),
                        (np.asarray(r["points"]) + [.25, 0., 0.], CONFIG["right_tag"])]
                    rows[34] = joint.observation(r["t"], hands)
                self.assert_no_release(rows)

    def test_tag_changes_cannot_substitute_for_complete_motion(self):
        for kind in ("hold", "partial", "one_uncurls", "away"):
            with self.subTest(kind=kind):
                rows = sequence(kind, mirror=True)
                self.assert_no_release([r if r["t"] < 1.03 else reversed_tag(r) for r in rows])
