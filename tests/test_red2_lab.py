"""Synthetic round-two gesture checks. No physical camera or personal records."""
from collections import Counter
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

from gesture_lab.protocol import (RED2_LAB, RED2_TRIALS, RED2_CASTS, RED2_NO_CHARGE,
                                  direction, duration, expected)
from gesture_lab.red2 import replay, shape
from gesture_lab.report_red import report, summary
from gesture_lab.session import Session, load_json
from gesture_lab.trial_red import diagnose
from tests.test_red2_motion import sequence, WIDTH, HEIGHT, CUE
from tests.test_purple_turn import sequence as purple
from tests.test_gesture_lab import CameraStub, DetectorStub


def trial(label, fps=15):
    if label=="side_legacy":
        return sequence("release",fps,yaw=0)
    if label=="side_purple":
        source=purple("release",fps)
        return [dict(source[min(len(source)-1,max(0,i-fps//2))],t=i/fps) for i in range(fps*4)]
    kind={"side_cast":"release","side_lower":"drop","idle_lift":"two_fingers",
          "idle_pass":"fist"}.get(label,label.removeprefix("side_"))
    return sequence(kind,fps)


class Red2Tests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(Counter(RED2_TRIALS), Counter(
            side_cast=3,side_slow=2,side_hold=2,side_partial=2,side_curl=1,
            side_lower=1,side_direct=1,side_legacy=2,side_purple=1,idle_lift=1,idle_pass=1))
        for name in RED2_TRIALS:
            self.assertEqual(duration(RED2_LAB,name),4)
            self.assertIsNone(expected(name,RED2_LAB,"red_index"))
            self.assertNotEqual(direction(RED2_LAB,name,CUE-.001),direction(RED2_LAB,name,CUE))
        self.assertIn("旧版",direction(RED2_LAB,"side_legacy",0))
        self.assertIn("小指侧靠屏幕",direction(RED2_LAB,"side_cast",0))

    def test_mirrored_input_and_lower_edge(self):
        rows=sequence("hold")
        def moved(y):
            p=np.array(rows[0]["points"])
            p[:,0]=1-p[:,0]
            p[:,1]+=y-p[0,1]
            return p.tolist()
        valid=shape(moved(1.02),WIDTH,HEIGHT)
        self.assertTrue(valid["edge"] and valid["charge"])
        self.assertIsNone(shape(moved(1.04),WIDTH,HEIGHT))
        off=moved(1.02)
        off[17][1]=1.01
        self.assertIsNone(shape(off,WIDTH,HEIGHT))
        q=diagnose([dict(r,points=moved(1.02)) for r in rows],
                   WIDTH,HEIGHT,CUE,phase=RED2_LAB)
        self.assertEqual(q["pre_edge"],38)
        self.assertTrue(q["locked_at_cue"])
        self.assertFalse(q["red"]["fired"])
        for r in (seq:=sequence("release")):
            for p in r["points"]:
                p[0]=1-p[0]
        self.assertTrue(replay(seq,WIDTH,HEIGHT)["fired"])

    def test_isolation_misses_and_interruptions(self):
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        for hand, finger, red in [("Right","index","red_index"), ("Left","triple","red_index"),
                                  ("Left","index","red_thumb")]:
            with self.assertRaises(ValueError):
                Session.create(hand,finger,red,"desk",RED2_LAB,home)
        s=Session.create("Left","index","red_index","desk",RED2_LAB,home)
        self.assertEqual(s.meta["near_edge"],"little_finger")
        s.commit(sequence("hold"),WIDTH,HEIGHT,CUE)
        s.commit([],WIDTH,HEIGHT,interrupted=True)
        s.commit(sequence("release"),WIDTH,HEIGHT,CUE)
        s.commit(sequence("hold"),WIDTH,HEIGHT,None)
        for item in ["中断 1 次","缺提示 1 次","旧姿势误触 1/1","超时未释放 1/1"]:
            self.assertIn(item,summary(s))


@unittest.skipUnless(sys.platform=="darwin","Mac Tk")
class SideWindowTests(unittest.TestCase):
    phase, title, version = RED2_LAB, "第二轮", "wrist-side-v2"

    def test_entire_mock_run_and_resume(self):
        from gesture_lab.window import Lab,MINT
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        det=DetectorStub()
        now=100.
        def detect(frame):
            self.assertFalse(frame.any())
            det.count+=1
            hands=[(np.asarray(row["points"]),"Right")] if row["points"] else []
            return frame.copy(),hands,1.
        det.detect=detect
        def plug(lab):
            lab.camera,lab.detector=CameraStub(),det
            lab.camera.read=lambda: (np.zeros((HEIGHT,WIDTH,3),dtype=np.uint8),now)
        self.enterContext(patch.object(Lab,"_open_camera",plug))
        self.enterContext(patch("gesture_lab.window.time",SimpleNamespace(monotonic=lambda:now)))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror",side_effect=AssertionError("dialog")))
        def create():
            a=Lab(self.phase,home)
            a.root.withdraw()
            self.addCleanup(lambda: a.close() if a.state!="closed" else None)
            self.assertIsNone(a.camera)
            return a
        def tick(t):
            nonlocal now
            now=t
            if a.timer:
                a.root.after_cancel(a.timer)
            a.tick()
        a=create()
        self.assertIn(self.title,a.title["text"])
        self.assertEqual(list(home.iterdir()),[])
        a.begin()
        for i,key in enumerate(RED2_TRIALS):
            if i==2:
                a.close()
                a=create()
                a.restore()
                self.assertEqual(a.session.index,i)
                self.assertIsNone(a.camera)
                a.begin()
            self.assertEqual(a.session.label,key)
            if self.phase == "red3" and i+1 in (9,12,13):
                self.assertIn("偏一点",a.hint["text"])
            self.assertEqual(a.signal["text"],"仅预览")
            start=now+2
            a.next()
            tick(start-1)
            self.assertEqual(det.count,i*60)
            for j,row in enumerate(trial(key)):
                tick(start+j/15)
                if i==0 and j==2 and self.phase=="red3":
                    self.assertEqual(a.signal["text"],"正在蓄力")
                if j==15:
                    self.assertIsNone(a.cue)
                    self.assertEqual(a.tracker.locked,key not in RED2_NO_CHARGE)
                if j==20:
                    self.assertEqual(a.prompt["fg"],MINT)
                    self.assertIn(direction(self.phase,key,2.),a.prompt["text"])
            self.assertEqual(a.tracker.fired,key in RED2_CASTS)
            tick(start+4.1)
            self.assertEqual(a.state,"review")
            dest=a.session.filename()
            tick(start+4.2)
            self.assertEqual(det.count,(i+1)*60)
            a.next()
            saved=load_json(dest)
            self.assertIsNone(saved["target"])
            self.assertTrue(saved["quality"]["live_match"])
            self.assertEqual(saved["quality"]["red"]["version"],self.version)
        self.assertIsNone(a.camera)
        self.assertEqual(a.state,"done")
        s=Session(a.session.path)
        self.assertTrue(s.done)
        self.assertEqual((s.path/"quality.md").read_text(),report(s))
        if self.phase=="red3":
            self.assertIn("同批关键点回放",report(s))
            self.assertIn("提示前锁定 3/3",report(s))
            self.assertEqual(s.meta["reference_rule"],"wrist-side-v2")
        for stat in ["完整动作正确释放 5/5","对照误触 0/12","提示前锁定 11/11",
                     "无需蓄力时误锁 0/6","旧姿势误触 0/2","茈动作误触赫 0/1",
                     "茈回放误触 0/16","茈动作回放触发茈 1/1"]:
            self.assertIn(stat,summary(s))


class Red3WindowTests(SideWindowTests):
    phase, title, version = "red3", "第三轮", "wrist-side-v3"
