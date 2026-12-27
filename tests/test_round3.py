"""Camera-free round 3 tests. Only synthetic landmarks and temporary sessions."""
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from gesture_lab.audit import audit
from gesture_lab.fingers3 import Tracker, replay
from gesture_lab.protocol import (THIRD, THIRD_TRIALS, TURN_CUE, TURN_TRIALS,
                                  IDLE_ACTIONS, CASTS, NO_CHARGE, direction,
                                  duration, expected, schedule)
from gesture_lab.report3 import report, summary
from gesture_lab.session import Session, load_json, observation
from gesture_lab.trial3 import compare, live_status, near_edge
from tests.test_purple_turn import sequence, WIDTH, HEIGHT
from tests.test_turn_experiment import recording


def data(label):
    if label not in IDLE_ACTIONS:
        return recording(label)
    # A relaxed, non-pinching hand enters the frame for the second half.
    hand = sequence("no_charge")[0]
    return [dict(hand, t=i/30) if 44 <= i < (73 if label=="idle_pass" else 120)
            else observation(i/30,[]) for i in range(120)]


class TrackerTests(unittest.TestCase):
    def test_both_speeds_and_narrow_projection(self):
        for kind in ("release", "slow", "compact"):
            for fps in (15,24,30,60):
                with self.subTest(kind=kind,fps=fps):
                    tracker = Tracker(WIDTH, HEIGHT)
                    rows = sequence(kind,fps,mirror=True)
                    for i,row in enumerate(rows):
                        tracker.push(row)
                        if i in (0, fps//2, fps, len(rows)-1):
                            self.assertEqual(tracker.result(),replay(rows[:i+1],WIDTH,HEIGHT))
                    ev=tracker.result()
                    self.assertEqual([v["kind"] for v in ev["events"]],["arm","fire"])
                    self.assertTrue(ev["fired"])
                    self.assertFalse(tracker.locked)
                    self.assertEqual(ev,json.loads(json.dumps(ev,allow_nan=False)))
                    self.assertEqual(live_status(tracker,rows[-1]),"已确认释放")

    def test_negatives(self):
        for kind in ("hold","no_charge","index_only","middle_only","one_uncurls","partial",
                     "rigid","away","folded","drop","missing","two_hands","gap","jump"):
            with self.subTest(kind=kind):
                self.assertFalse(replay(sequence(kind),WIDTH,HEIGHT)["fired"])
        rows=sequence("hold")
        rows[-2]=sequence("release")[-2]
        self.assertFalse(replay(rows,WIDTH,HEIGHT)["fired"])

    def test_deadline_and_frame_times(self):
        rows=sequence("release")
        self.assertFalse(replay([dict(r,t=r["t"]+3.2) for r in rows],WIDTH,HEIGHT)["fired"])
        for t in (-1,float("nan"),0):
            with self.assertRaises(ValueError):
                replay([rows[0],dict(rows[0],t=t)],WIDTH,HEIGHT)

    def test_status_is_current_and_can_rearm(self):
        rows=sequence("hold")
        for i in (15,16):
            rows[i]=observation(rows[i]["t"],[])
        q=compare(rows,WIDTH,HEIGHT,.61)
        self.assertTrue(q["v3"]["armed"])
        self.assertEqual([e["kind"] for e in q["v3"]["events"]],["arm","reset","arm"])
        self.assertEqual(q["locked_at_cue"],{"v2":False,"v3":False})
        q2=compare(rows,WIDTH,HEIGHT,1.25)
        self.assertEqual(q2["locked_at_cue"],{"v2":True,"v3":True})
        self.assertEqual(q["v3"],q2["v3"])
        self.assertEqual(q["turn"],q2["turn"])

    def test_absent_or_stale_hand_is_not_counted_as_ready(self):
        rows=sequence("hold")[:14]
        self.assertTrue(replay(rows,WIDTH,HEIGHT)["locked"])
        self.assertFalse(any(compare(rows,WIDTH,HEIGHT,1.25)["locked_at_cue"].values()))
        self.assertFalse(any(compare(rows,WIDTH,HEIGHT,None)["locked_at_cue"].values()))

    def test_edge_hint_is_not_a_rule(self):
        rows=data("turn_cast")
        self.assertFalse(near_edge(rows[0]))
        for r in rows:
            for p in r['points']:
                p[1]+=.42
        q=compare(rows,WIDTH,HEIGHT,TURN_CUE)
        self.assertEqual(q["edge_frames"],len(rows))
        self.assertTrue(q["v3"]["fired"])
        self.assertFalse(near_edge(observation(.2,[])))

    def test_majority_handles_an_outlier(self):
        rows=sequence("hold")[:10]
        rows[4]=sequence("no_charge")[4]
        q=compare(rows,WIDTH,HEIGHT,.32)
        self.assertTrue(q["locked_at_cue"]["v3"])
        self.assertFalse(q["locked_at_cue"]["v2"])
        self.assertEqual(q["open_before_cue"],1)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.s=Session.create("Left","triple","red_index","desk",THIRD,self.home)

    def test_17_guided_trials_and_fixed_settings(self):
        self.assertEqual(Counter(THIRD_TRIALS),Counter(TURN_TRIALS)+Counter(idle_pass=2,idle_lift=2))
        self.assertEqual(sum(k in NO_CHARGE for k in THIRD_TRIALS),6)
        self.assertEqual(sum(k in CASTS for k in THIRD_TRIALS),5)
        for k in schedule(THIRD,"red_index",2):
            self.assertIsNone(expected(k,THIRD,"red_index"))
            self.assertEqual(duration(THIRD,k),4)
            self.assertNotEqual(direction(THIRD,k,1.24),direction(THIRD,k,1.25))
        self.assertEqual(self.s.meta["rule"],"fingers-v3")
        self.assertEqual(self.s.meta["reference_rule"],"fingers-v2")
        self.assertFalse(self.s.meta["speed_required"])
        for hand,finger in (("Right","triple"),("Left","index")):
            with self.assertRaises(ValueError):
                Session.create(hand,finger,"red_index","desk",THIRD,self.home)

    def test_complete_controls_and_restart(self):
        s=self.s
        for i,k in enumerate(THIRD_TRIALS):
            self.assertEqual(s.label,k)
            rows=data(k)
            f=s.filename()
            q=s.commit(rows,WIDTH,HEIGHT,TURN_CUE,live_result=replay(rows,WIDTH,HEIGHT))
            self.assertTrue(q["live_match"])
            self.assertEqual(q["v3"]["fired"],k in CASTS)
            self.assertIsNone(load_json(f)["target"])
            s.report()
            s=Session(s.path)
            self.assertEqual(s.index,i+1)
        self.assertTrue(s.done)
        self.assertIn("完整动作正确释放 5/5",summary(s))
        self.assertIn("对照误触 0/12",summary(s))
        self.assertIn("提示前锁定 11/11",summary(s))
        self.assertIn("无需蓄力时误锁 0/6",summary(s))
        self.assertIn("第三轮验证 1",audit(self.home))
        self.assertEqual((s.path/"quality.md").read_text(),report(s))

    def test_early_control_misses_interruption_and_missing_cue(self):
        s=self.s
        s.commit([],WIDTH,HEIGHT,interrupted=True)
        s.commit(data("turn_cast"),WIDTH,HEIGHT,3.8)
        s.commit(data("idle_pass"),WIDTH,HEIGHT,None)
        s.commit(data("turn_hold"),WIDTH,HEIGHT,TURN_CUE)
        s.commit(data("turn_direct"),WIDTH,HEIGHT,TURN_CUE)
        line=summary(s)
        for fragment in ("正确释放 0/1","超时未释放 1/1","对照误触 1/2",
                         "提前触发 1/3","中断 1 次","缺提示 1 次"):
            self.assertIn(fragment,line)
        self.assertIn("超时未释放",report(s))
        before = sum(r["t"] < TURN_CUE for r in data("turn_direct"))
        self.assertIn(f"|{before}/{before}|",report(s))

    def test_keep_live_and_offline_if_disagree(self):
        q=self.s.commit(data("turn_cast"),WIDTH,HEIGHT,TURN_CUE,
                        live_result=replay(data("turn_hold"),WIDTH,HEIGHT))
        self.assertFalse(q["live_match"])
        self.assertTrue(q["v3_replay"]["fired"])
        self.assertFalse(q["v3"]["fired"])
        self.assertIn("实时与回放结果不一致",report(self.s))


@unittest.skipUnless(sys.platform=="darwin","Mac Tk")
class GuidedTests(unittest.TestCase):
    """Simulate time and exposure. Never instantiate an actual camera."""

    def setUp(self):
        from gesture_lab.window import Lab
        from tests.test_gesture_lab import CameraStub, DetectorStub
        from types import SimpleNamespace
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now=100.
        self.n=0
        self.next_hand=None
        self.cam,self.det=CameraStub(),DetectorStub()
        self.cam.read=lambda: (np.zeros((HEIGHT,WIDTH,3),dtype=np.uint8),self.now)
        def detect(image):
            self.n+=1
            self.assertFalse(image.any(),"guide leaked into detector")
            if self.next_hand is None:
                return image.copy(),[],1.
            return image.copy(),[(np.array(self.next_hand),"Right")],1.
        self.det.detect=detect
        def plug(lab):
            lab.camera,lab.detector=self.cam,self.det
        self.enterContext(patch.object(Lab,"_open_camera",plug))
        self.enterContext(patch("gesture_lab.window.time",SimpleNamespace(monotonic=lambda:self.now)))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror",side_effect=AssertionError("unexpected dialog")))
        self.app=Lab(THIRD,self.home)
        self.app.root.withdraw()
        self.addCleanup(lambda: self.app.close() if self.app.state!="closed" else None)

    def tick(self, t):
        a=self.app
        self.now=t
        if a.timer:
            a.root.after_cancel(a.timer)
        a.tick()

    def test_preview_countdown_lock_cue_save_and_resume(self):
        from gesture_lab.window import Lab, MINT
        a=self.app
        self.assertIsNone(a.camera)
        self.assertIsNone(a.tracker)
        self.assertEqual(a.signal['text'],"镜头关闭")
        self.assertEqual(list(self.home.iterdir()),[])
        a.begin()
        self.assertIn("仅预览",a.signal["text"])
        a.next()
        self.tick(101)
        self.assertEqual(self.n,0)
        self.assertIsNone(a.tracker)
        rows=sequence("release")
        for i in range(120):
            self.next_hand=rows[min(max(i-14,0),len(rows)-1)]["points"]
            self.tick(102+i/30)
            if i==28:
                self.assertEqual(a.signal["text"],"蓄力完成")
                self.assertIsNone(a.cue)
            if i==38:
                self.assertGreaterEqual(a.cue,TURN_CUE)
                self.assertEqual(a.prompt["fg"],MINT)
        self.assertEqual(a.signal['text'],"已确认释放")
        self.tick(106.01)
        self.assertEqual(a.state,"review")
        self.assertEqual(self.n,120)
        self.tick(106.3)
        self.assertEqual(self.n,120)
        dest=a.session.filename()
        a.next()
        self.assertTrue(load_json(dest)["quality"]["live_match"])
        self.assertIsNone(a.tracker)
        self.assertEqual(a.session.index,1)
        a.close()
        self.assertTrue(self.cam.closed)
        b=Lab(THIRD,self.home)
        b.root.withdraw()
        self.addCleanup(b.close)
        b.restore()
        self.assertEqual(b.session.index,1)
        self.assertIsNone(b.camera)
        self.assertIsNone(b.tracker)

    def test_unlocked_cue_no_hand_and_interruption(self):
        a=self.app
        a.begin()
        a.next()
        for i in range(120):
            self.tick(102+i/30)
        self.assertEqual(a.signal["text"],"未跟踪到手")
        self.assertAlmostEqual(a.cue,38/30,places=5)
        self.tick(106.1)
        a.next()
        self.assertIn("超时未释放 1/1",summary(a.session))
        a.next()
        self.tick(109)
        dest=a.session.filename()
        a.close()
        self.assertTrue(self.cam.closed)
        self.assertTrue(load_json(dest)["interrupted"])
        self.assertIn("中断 1 次",summary(a.session))
