"""Offline wrist experiment, including a synthetic camera for the Tk window."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

from gesture_lab.audit import audit
from gesture_lab.protocol import (RED_LAB, RED_TRIALS, RED_CASTS, RED_NO_CHARGE,
                                  direction, duration, expected, schedule)
from gesture_lab.red import replay
from gesture_lab.report_red import report, summary
from gesture_lab.session import Session, load_json, observation
from gesture_lab.trial_red import diagnose
from tests.test_red_motion import CUE, WIDTH, HEIGHT, UP, pitch, sequence
from tests.test_purple_turn import sequence as purple
from tests.test_gesture_lab import CameraStub, DetectorStub


def samples(label):
    kind = {"wrist_cast":"release", "wrist_thumb":"thumb_out", "wrist_lower":"drop",
            "idle_pass":"fist", "idle_lift":"two_fingers"}.get(label, label.removeprefix("wrist_"))
    return sequence(kind)


class WristLabTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.s = Session.create("Left","index","red_index","desk",RED_LAB,self.home)

    def test_protocol_and_isolation(self):
        labels = schedule(RED_LAB,"red_index",0)
        self.assertEqual(labels, list(RED_TRIALS))
        self.assertEqual(len(labels),17)
        self.assertEqual(sum(k in RED_CASTS for k in labels),5)
        self.assertEqual(sum(k in RED_NO_CHARGE for k in labels),5)
        for key in labels:
            self.assertEqual(duration(RED_LAB,key),4.)
            self.assertNotEqual(direction(RED_LAB,key,CUE-.001),direction(RED_LAB,key,CUE))
            self.assertIsNone(expected(key,RED_LAB,"red_index"))
        self.assertEqual(self.s.meta["rule"],"wrist-v1")
        self.assertFalse(self.s.meta["speed_required"])
        self.assertNotIn("palm",self.s.meta)
        for hand, finger, red in [("Right","index","red_index"), ("Left","triple","red_index"),
                                  ("Left","index","red_thumb")]:
            with self.assertRaises(ValueError):
                Session.create(hand,finger,red,"desk",RED_LAB,self.home)

    def test_complete_save_reload_report(self):
        s=self.s
        for index, key in enumerate(RED_TRIALS):
            self.assertEqual(s.label,key)
            rows=samples(key)
            f=s.filename()
            q=s.commit(rows,WIDTH,HEIGHT,CUE,live_result=replay(rows,WIDTH,HEIGHT))
            self.assertTrue(q["live_match"])
            self.assertEqual(q["locked_at_cue"],key not in RED_NO_CHARGE)
            self.assertEqual(q["red"]["fired"],key in RED_CASTS)
            self.assertIsNone(load_json(f)["target"])
            s.report()
            s=Session(s.path)
            self.assertEqual(s.index,index+1)
        self.assertTrue(s.done)
        for text in ("完整动作正确释放 5/5","对照误触 0/12","提示前锁定 12/12",
                     "无需蓄力时误锁 0/5","茈回放误触 0/17"):
            self.assertIn(text,summary(s))
        self.assertIn("赫 · 第一轮验证 1",audit(self.home))
        self.assertEqual((s.path/"quality.md").read_text(),report(s))

    def test_live_vs_replay_exceptions_and_misses(self):
        s=self.s
        q=s.commit(sequence("release"),WIDTH,HEIGHT,CUE,
                   live_result=replay(sequence("hold"),WIDTH,HEIGHT))
        self.assertFalse(q["live_match"])
        self.assertFalse(q["red"]["fired"])
        self.assertTrue(q["red_replay"]["fired"])
        s.commit(sequence("release"),WIDTH,HEIGHT,2.9)
        s.commit([],WIDTH,HEIGHT,interrupted=True)
        s.commit(sequence("hold"),WIDTH,HEIGHT,None)
        s.commit(sequence("slow"),WIDTH,HEIGHT,CUE)
        for text in ("正确释放 1/2","超时未释放 1/2","对照误触 1/1","提前触发 1/3",
                     "中断 1 次","缺提示 1 次"):
            self.assertIn(text,summary(s))
        self.assertIn("实时与回放结果不一致",report(s))
        with self.assertRaises(ValueError):
            s.commit(sequence("slow"),WIDTH,HEIGHT,4.)
        with self.assertRaises(ValueError):
            s.commit(sequence("hold")[::-1],WIDTH,HEIGHT,CUE)

    def test_valid_at_cue_and_crosscheck(self):
        rows=sequence("release")[:24]
        self.assertTrue(diagnose(rows,WIDTH,HEIGHT,.8)["locked_at_cue"])
        self.assertFalse(diagnose(rows,WIDTH,HEIGHT,CUE)["locked_at_cue"])
        rows += [observation(.82,[]),observation(.86,[])]
        q=diagnose(rows,WIDTH,HEIGHT,.87)
        self.assertTrue(q["red"]["armed"])
        self.assertFalse(q["locked_at_cue"])
        event=diagnose(purple("release"),WIDTH,HEIGHT,.8)
        self.assertTrue(event["purple_fired"])
        self.assertFalse(event["red"]["armed"])

    def test_halfway_finger_only_and_camera_push(self):
        for kind in ("halfway","tilted","finger","push"):
            rows=[]
            for i in range(120):
                u=np.clip((i-38)/16,0,1)
                p=UP.copy()
                if kind == "halfway":
                    p=p @ pitch(45*u)
                elif kind == "tilted":
                    p=p @ pitch(10 + 40*u)
                elif kind == "finger":
                    p[6:9]=(p[6:9] - p[5]) @ pitch(85*u) + p[5]
                else:
                    p*=1+.35*u
                rows.append(observation(i/30,[((p+[320,230,0])/[WIDTH,HEIGHT,WIDTH],"Left")]))
            event=replay(rows,WIDTH,HEIGHT)
            self.assertTrue(event["armed"])
            self.assertFalse(event["fired"],kind)

    def test_alternating_dropouts_and_discontinuous_pointing(self):
        rows=[observation(r["t"],[]) if i%2 else r
              for i,r in enumerate(sequence("release"))]
        self.assertFalse(replay(rows,WIDTH,HEIGHT)["armed"])
        rows=sequence("hold")[:40]+sequence("direct")[40:]
        event=replay(rows,WIDTH,HEIGHT)
        self.assertTrue(event["armed"])
        self.assertFalse(event["fired"])
        self.assertEqual(event["events"][-1]["reason"],"jump")

    def test_single_lost_frame_does_not_confirm_or_cancel_slow_turn(self):
        rows=sequence("slow")
        rows[49]=observation(rows[49]["t"],[])
        event=replay(rows,WIDTH,HEIGHT)
        self.assertTrue(event["fired"])
        self.assertGreater(event["fired_at"],rows[49]["t"])
        self.assertEqual(event["resets"],0)


@unittest.skipUnless(sys.platform=="darwin","Mac Tk integration")
class WristWindowTests(unittest.TestCase):
    def test_preview_live_review_resume_and_exit(self):
        from gesture_lab.window import Lab, MINT
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        cam,det=CameraStub(),DetectorStub()
        now=100.
        rows=sequence("release")
        cam.read=lambda: (np.zeros((HEIGHT,WIDTH,3),dtype=np.uint8),now)
        def detect(frame):
            self.assertFalse(frame.any())
            det.count+=1
            return frame.copy(),[(np.asarray(row["points"]),"Right")],1.
        det.detect=detect
        def plug(lab):
            lab.camera,lab.detector=cam,det
        self.enterContext(patch.object(Lab,"_open_camera",plug))
        self.enterContext(patch("gesture_lab.window.time",SimpleNamespace(monotonic=lambda:now)))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror",side_effect=AssertionError("dialog")))
        def create():
            a=Lab(RED_LAB,home)
            a.root.withdraw()
            self.addCleanup(lambda: a.close() if a.state!="closed" else None)
            return a
        def tick(t):
            nonlocal now
            now=t
            if a.timer:
                a.root.after_cancel(a.timer)
            a.tick()
        a=create()
        self.assertIsNone(a.camera)
        self.assertIn("赫",a.title["text"])
        self.assertEqual(list(home.iterdir()),[])
        a.begin()
        self.assertIn("只竖食指",a.hint["text"])
        self.assertEqual(a.signal["text"],"仅预览")
        a.next()
        tick(101)
        self.assertEqual(det.count,0)
        for i,row in enumerate(rows):
            tick(102+i/30)
            if i==30:
                self.assertIsNone(a.cue)
                self.assertEqual(a.signal["text"],"蓄力完成")
            if i==38:
                self.assertIn("自然转腕",a.prompt["text"])
                self.assertEqual(a.prompt["fg"],MINT)
        self.assertEqual(a.signal["text"],"已确认释放")
        tick(106.1)
        self.assertEqual(a.state,"review")
        tick(106.3)
        self.assertEqual(det.count,120)
        dest=a.session.filename()
        a.next()
        self.assertTrue(load_json(dest)["quality"]["live_match"])
        self.assertEqual(a.session.index,1)
        a.close()
        self.assertTrue(cam.closed)
        a=create()
        a.restore()
        self.assertEqual(a.session.index,1)
        self.assertIsNone(a.camera)
        a.begin()
        a.next()
        tick(109)
        tick(110.3)
        self.assertIsNotNone(a.cue)
        self.assertFalse(a.tracker.locked)
        dest=a.session.filename()
        a.close()
        self.assertTrue(load_json(dest)["interrupted"])
        self.assertIn("中断 1 次",summary(a.session))
