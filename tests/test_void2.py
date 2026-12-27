"""Synthetic side-on occlusions, parallel fingers and control coverage."""
import unittest

from gesture_lab import void, void2
from gesture_lab.void_report import report
from gesture_lab.void_trial import TRIALS2, CASTS
from tests.test_void import PAIR, SEAL, frame
from tests.test_void_report import sample


def pose(mode):
    p=PAIR.copy()
    p[17:21,0]-=22
    p[13:17,0]-=10
    p[9,0]=142
    # joint of finger closer to tip may appear on opposite side in the image
    p[6:9,0]=[140,142,144]
    p[10:13,0]=[136,144,151]
    p[10:13,1]=[100,86,73]
    p[10:13,2]=[-11,-13,-15]
    if mode=='depth':
        p[10:13,0]=[141,136,134]
        p[10:13,2]=[-12,-18,-24]
    elif mode=='separate':
        p[10:13,2]=[-13,-22,-32]
    elif mode=='parallel':
        p[10:13,0]=[137,139,140]
        p[10:13,1]=[109,90,70]
    elif mode=='weak_tip':
        p[6:9,0]=[133,138,144]
        p[10:13,0]=[142,141,142]
    return p

class SideSealTests(unittest.TestCase):
    def test_side_evidence_holds_without_reducing_the_clock(self):
        for mirror in (False, True):
            for fps in (15, 30, 60):
                with self.subTest(mirror=mirror, fps=fps):
                    tr = void2.Tracker(640, 360, right_tag="Left")
                    old = void.Tracker(640, 360, right_tag="Left")
                    events = []
                    for i in range(fps):
                        row = frame(i/fps, SEAL if i/fps < .18 else pose("proximal"),
                                    angle=28, mirror=mirror)
                        old.push(row)
                        o = tr.push(row)
                        if o["event"]:
                            events.append(i/fps)
                    self.assertEqual(o["route"], "proximal")
                    self.assertEqual(len(events), 1)
                    self.assertGreaterEqual(events[0], .30)
                    self.assertLess(events[0], .30+1/fps)
                    self.assertFalse(old.result()["fired"])

    def test_parallel_overlap_and_weak_reversal_do_not_start(self):
        for kind, route in (("parallel", "overlap"), ("weak_tip", "parallel")):
            tr = void2.Tracker(640, 360, right_tag="Left")
            for i in range(20):
                o = tr.push(frame(i/30, pose(kind)))
                self.assertEqual(o["route"], route)
                self.assertFalse(o["fired"])
            for i in range(20, 30):
                tr.push(frame(i/30, pose("proximal")))
            self.assertEqual(tr.start, 20/30)
            self.assertAlmostEqual(tr.time - tr.start, .30)

    def test_depth_relaxation_is_conditional(self):
        p = pose("depth")
        tr = void2.Tracker(640, 360, right_tag="Left")
        self.assertEqual(tr.push(frame(.0,p))["route"], "depth")
        p[17:21,0] += 22
        self.assertEqual(tr.push(frame(.04,p))["signal"], "separate")
        self.assertEqual(tr.push(frame(.08,pose("separate")))["signal"], "separate")

    def test_wrong_hand_missing_multi_and_crop_break_continuity(self):
        p = pose("proximal")
        for invalid in (dict(side="Right"), dict(count=2), dict(points=None),
                        dict(points=frame(.25,p,dx=350)["points"])):
            tr = void2.Tracker(640, 360, right_tag="Left")
            for i in range(5):
                tr.push(frame(i/20,p))
            tr.push(dict(frame(.25,p), **invalid))
            for i in range(6,11):
                self.assertFalse(tr.push(frame(i/20,p))["fired"])

    def test_report_keeps_invalid_parallel_control_and_pairs_old_rule(self):
        self.assertEqual(sum(label in CASTS for label in TRIALS2),5)
        a = sample("seal_parallel")
        a["quality"]["reference"] = {"fired": True, "start": 1.6, "time": 1.9}
        a["rows"] = [dict(t=1.5+i/30,signal="invalid",held=0.,crossed=None) for i in range(16)]
        md = report([a],second=True)
        self.assertIn("缺少充分的并指观测",md)
        self.assertIn("|对照误释放|1/1|0/1|",md)
        for r in a["rows"]:
            r.update(signal="separate",crossed=False)
        self.assertIn("1/1 次",report([a],second=True))
