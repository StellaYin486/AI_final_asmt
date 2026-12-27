"""Red 3 motion tolerances. All inputs are synthetic landmark streams."""
import unittest

from tests.test_red2_motion import CUE, HEIGHT, WIDTH, sequence


def analyze(rows):
    from gesture_lab.red3 import replay
    return replay(rows, WIDTH, HEIGHT)


class SideToleranceTests(unittest.TestCase):
    def test_angled_starts_at_both_speeds(self):
        from gesture_lab.red3 import Tracker
        for yaw in (65, 75, 90, 105):
            for kind in ("release", "slow"):
                with self.subTest(yaw=yaw, kind=kind):
                    rows = sequence(kind, yaw=yaw)
                    tracker = Tracker(WIDTH, HEIGHT)
                    for row in rows:
                        tracker.push(row)
                    event = analyze(rows)
                    self.assertEqual(tracker.result(), event)
                    self.assertTrue(event["armed"] and event["fired"])
                    self.assertLess(event["armed_at"], CUE)
                    self.assertLess(CUE, event["fired_at"])
                    self.assertLess(event["fired_at"], 4.)
                    self.assertEqual(sum(e["kind"] == "fire" for e in event["events"]), 1)

    def test_wrong_edge_old_pose_and_non_charges(self):
        cases = [("release", 0), ("release", -90), ("front", 0),
                 ("direct", 90), ("fist", 90), ("two_fingers", 90), ("thumb_out", 90)]
        for kind, yaw in cases:
            with self.subTest(kind=kind, yaw=yaw):
                event = analyze(sequence(kind, yaw=yaw))
                self.assertFalse(event["armed"])
                self.assertFalse(event["fired"])

    def test_mirror_and_model_label_do_not_swap_edges(self):
        for yaw in (75, -90):
            rows = sequence("release", yaw=yaw)
            original = analyze(rows)
            self.assertEqual(original, analyze([dict(r, side="Left") for r in rows]))
            for row in rows:
                for point in row["points"]:
                    point[0] = 1 - point[0]
            self.assertEqual(analyze(rows), original)

    def test_one_in_five_bad_estimates_vs_one_good_frame(self):
        rows = sequence("release")
        wrong = sequence("two_fingers")
        noisy = [wrong[i] if i % 5 == 2 and r["t"] < CUE else r
                 for i, r in enumerate(rows)]
        event = analyze(noisy)
        self.assertLess(event["armed_at"], CUE)
        self.assertTrue(event["fired"])
        wrong[20] = rows[20]
        self.assertFalse(analyze(wrong)["armed"])

    def test_single_missed_observation_is_not_a_release(self):
        for kind in ("hold", "slow"):
            rows = sequence(kind)
            rows[49] = dict(rows[49], points=None, side=None, count=0)
            prefix = analyze(rows[:50])
            self.assertTrue(prefix["locked"])
            self.assertFalse(prefix["fired"])
            self.assertEqual(analyze(rows)["fired"], kind == "slow")

    def test_locked_controls_and_broken_tracks_cannot_fire(self):
        for kind in ("hold", "partial", "curl", "side", "drop", "away",
                     "gap", "multi", "jump"):
            with self.subTest(kind=kind):
                event = analyze(sequence(kind))
                self.assertTrue(event["armed"])
                self.assertFalse(event["fired"])
                if kind in ("gap", "multi", "jump"):
                    self.assertFalse(event["locked"])
                    self.assertGreaterEqual(event["resets"], 1)

    def test_one_end_frame_and_expired_window_cannot_fire(self):
        rows = sequence("hold")
        rows[60] = sequence("direct")[60]
        self.assertFalse(analyze(rows)["fired"])
        late = [dict(r, t=r["t"] + 4 - CUE) for r in sequence("release")]
        self.assertFalse(analyze(late)["fired"])

    def test_a_new_sign_cannot_borrow_the_previous_lock(self):
        start=sequence("hold")[:20]
        for kind, yaw in (("release",0), ("release",-90), ("thumb_out",90)):
            with self.subTest(kind=kind,yaw=yaw):
                other=sequence(kind,yaw=yaw)
                event=analyze(start+other[20:])
                self.assertTrue(event["armed"])
                self.assertFalse(event["fired"])
                self.assertEqual(event["events"][-1]["reason"],"pose")
                # Three off-angle frames at 30 fps do not erase the original hold.
                event=analyze(start+other[20:23]+sequence("release")[23:])
                self.assertTrue(event["fired"])
                self.assertEqual(event["resets"],0)

    def test_borderline_samples_cannot_initiate_or_end_release(self):
        from gesture_lab.red3 import Tracker
        def make_tracker():
            t=Tracker(WIDTH,HEIGHT)
            for r in sequence("hold")[:20]:
                t.push(r)
            return t
        def push(t,i,tip):
            # Isolate endpoint hysteresis from anatomical variations.
            b=t._base
            now=dict(t._last, tip2d=b["tip2d"]*tip,
                     palm2d=b["palm2d"]*.5, palm_forward=.9)
            t._release(1+i/30,now)
        t=make_tracker()
        for i in range(10):
            push(t,i,.63)
        self.assertFalse(t.fired)
        for i,tip in enumerate([.58,.63,.58,.58],10):
            push(t,i,tip)
            self.assertEqual(t.fired,i==13)
        for ratios in ([.58,.58,.58,.63],[.58,.63,.63,.58],[.58,.58,.68,.58]):
            t=make_tracker()
            for i,tip in enumerate(ratios):
                push(t,i,tip)
            self.assertFalse(t.fired)
