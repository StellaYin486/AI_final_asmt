"""Offline trajectories for the right-hand seal and its rejection boundaries."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

from gesture_lab.audit import audit
from gesture_lab.protocol import VOID_LAB, TURN_CUE, duration, expected, schedule
from gesture_lab.session import Session, load_json, observation
from gesture_lab.void import Tracker, shape
from gesture_lab.void_trial import CAL, CASTS, TRIALS, Live, calibration, records
from tests.test_blue import frame, OPEN, FIST, INDEX

PAIR = OPEN.copy()
# Fold the two outer fingers. Use extra separation in z for the knuckles.
for root in (13, 17):
    PAIR[root + 1:root + 4, 1:] = [[123., -18.], [146., -23.], [157., -10.]]
SEAL = PAIR.copy()
SEAL[6:9, 0] = [136, 141, 148]
SEAL[10:13, 0] = [143, 138, 132]
SEAL[10:13, 2] = [-3, -5, -8]
VEE = PAIR.copy()
VEE[6:9, 0] = [123, 116, 110]
VEE[10:13, 0] = [157, 164, 170]
WEAK = PAIR.copy()
WEAK[6:9, 0] = [134, 139, 139]
WEAK[10:13, 0] = [146, 141, 141]


def hands(label, t):
    if label == CAL:
        pose = OPEN
    elif t < 1.5:
        if label in ("seal_pair", "seal_parallel_tilt"):
            pose = PAIR
        elif label == "seal_blue":
            pose = FIST
        else:
            return []
    elif label == "seal_pass" and t > 1.8:
        return []
    elif label in CASTS or label == "seal_left":
        pose = SEAL
    else:
        pose = {"seal_parallel": PAIR, "seal_parallel_tilt": PAIR, "seal_v": VEE,
                "seal_index": INDEX, "seal_blue": OPEN, "seal_relax": OPEN,
                "seal_pass": OPEN}[label]
    other = label == "seal_left"
    angle = 18 if label.endswith("_tilt") else 0
    p = frame(t, pose, angle=angle, mirror=other)["points"]
    return [(np.asarray(p), "Right" if other else "Left")]


def tracker():
    return Tracker(640, 360, right_tag="Left")


class VoidTests(unittest.TestCase):
    def test_hold_uses_elapsed_time_and_fires_only_once(self):
        for fps in (15, 20, 24, 30, 60):
            for mirror in (True, False):
                tr = tracker()
                events = []
                for i in range(fps * 2):
                    pose = PAIR if .6 < i/fps < 1. else SEAL
                    if tr.push(frame(i/fps, pose, angle=24, mirror=mirror))["event"]:
                        events.append(i/fps)
                self.assertEqual(len(events), 1)
                self.assertGreaterEqual(events[0], .3)
                self.assertLess(events[0], .3 + 1/fps)
                self.assertEqual(tr.result()["start"], 0)

    def test_weak_evidence_can_bridge_but_never_start_or_finish(self):
        tr = tracker()
        for i in range(12):
            a = tr.push(frame(i/30, WEAK))
            self.assertEqual((a["signal"],a["held"]), ("weak",0))
        for i in range(12, 22):
            a = tr.push(frame(i/30, WEAK if i in (16,21) else SEAL))
            self.assertFalse(a["fired"])
        self.assertEqual(tr.push(frame(22/30, SEAL))["event"], "cast")
        self.assertAlmostEqual(tr.result()["start"], .4)

    def test_reset_on_missing_wrong_hand_ambiguity_gap_and_tracking_jump(self):
        broken = [observation(.25, []), observation(.25, hands(CAL,0)*2),
                  dict(frame(.25, SEAL), side="Right"), frame(.25, SEAL, dx=128),
                  frame(.25, PAIR), frame(.25, FIST), None]
        for bad in broken:
            tr = tracker()
            for i in range(5):
                tr.push(frame(i*.05, SEAL))
            if bad:
                tr.push(bad)
            self.assertFalse(tr.push(frame(.32, SEAL))["fired"])
            self.assertFalse(tr.push(frame(.36, SEAL))["fired"])
        with self.assertRaises(ValueError):
            tr.push(frame(.36, SEAL))
        with self.assertRaises(ValueError):
            tr.push(frame(float('nan'), SEAL))

    def test_near_contact_depth_and_clipped_points(self):
        far = SEAL.copy()
        far[10:13, 2] = [-12, -22, -30]
        for p in [far, VEE, PAIR, OPEN, FIST, INDEX, np.zeros_like(SEAL)]:
            tr = tracker()
            for i in range(15):
                self.assertFalse(tr.push(frame(i/30, p))["fired"])
        clipped = np.array(frame(0, SEAL)["points"])
        clipped[12, 1] = -.02
        self.assertEqual(shape(clipped, 640, 360).signal, "invalid")
        self.assertEqual(shape(frame(0, far)["points"],640,360).signal, "separate")

    def test_touching_in_projection_does_not_prove_a_crossing(self):
        touch = WEAK.copy()
        touch[7:9, 0] = touch[11:13, 0] = 140
        tr = tracker()
        for i in range(16):
            out = tr.push(frame(i/30, touch))
            self.assertTrue(out["crossed"])
            self.assertFalse(out["fired"])

    def test_long_gap_between_strong_frames_is_not_credited(self):
        tr = tracker()
        for i in range(7):
            tr.push(frame(i/30, SEAL))
        tr.push(frame(.27, WEAK))
        self.assertFalse(tr.push(frame(.34, SEAL))["fired"])

    def test_very_brief_and_sparse_crosses_are_rejected(self):
        tr = tracker()
        for i in range(9):
            self.assertFalse(tr.push(frame(i/30, SEAL))["fired"])
        self.assertFalse(tr.push(frame(.30, PAIR))["fired"])
        tr = tracker()
        for i in range(4):
            self.assertFalse(tr.push(frame(i/10, SEAL))["fired"])

    def test_calibration_requires_right_palm_and_uses_observed_tag(self):
        for mirror,tag,ready in ((False,"Right",True),(True,"Right",False),(False,"?",False)):
            rows = [dict(frame(i/20, OPEN, mirror=mirror),side=tag) for i in range(40)]
            c = calibration([dict(rows=rows, label=CAL, width=640, height=360, interrupted=False)])
            self.assertEqual(c["ready"], ready)
            if ready:
                self.assertEqual(c["right_tag"], tag)
        with self.assertRaises(ValueError):
            Live(640, 360, CASTS[0], calibration([]))

    def test_full_mock_experiment_and_blue_crosscheck(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with self.assertRaises(ValueError):
            Session.create("Left", "index", "red_index", "desk", VOID_LAB, home)
        self.assertEqual(schedule(VOID_LAB, "red_index", 0), list(TRIALS))
        s = Session.create("Right", "index", "red_index", "desk", VOID_LAB, home)
        for label in TRIALS:
            self.assertIsNone(expected(label, VOID_LAB, "red_index"))
            n = int(duration(VOID_LAB,label)*20)
            live = Live(640,360,label,calibration(records(s,1)))
            rows = [live.frame(i/20,hands(label, i/20)) for i in range(n)]
            data = s.commit(rows,640,360,None if label==CAL else TURN_CUE,live_result=live.result())
            self.assertTrue(data["live_match"])
            self.assertEqual(data["fired"], label in CASTS)
            self.assertEqual(data["blue_time"] is not None, label == "seal_blue")
        s.report()
        self.assertTrue(Session(s.path).done)
        self.assertIn("无量空处按时释放 5/5", audit(home))
        md = (s.path/"quality.md").read_text()
        for item in ("|对照误释放|0/8|","|苍回放按时触发|1/1|","|其余动作误触苍|0/12|"):
            self.assertIn(item, md)
        self.assertIsNone(load_json(s.path/"trial_002.json")["target"])

    def test_live_outcome_preserved_and_cue_does_not_control_detection(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        s = Session.create("Right", "index", "red_index", "desk", VOID_LAB, home)
        for label in TRIALS[:2]:
            live = Live(640,360,label,calibration(records(s,1)))
            rows = [live.frame(i/20,hands(label, i/20)) for i in range(40)]
            result = live.result()
            if label != CAL:
                self.assertTrue(result["fired"])
                result.update(time=None, fired=False, start=None)
            d = s.commit(rows,640,360,None,live_result=result)
        self.assertFalse(d["live_match"])
        self.assertFalse(d["fired"])
        self.assertTrue(d["replay"]["fired"])
