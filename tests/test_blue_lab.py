"""Full Blue flow on simulated frames and clock. Never opens a camera."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from gesture_lab.blue_trial import (TRIALS, MOVE, LOWER, seconds, stages, records,
                                    calibration, Live)
from gesture_lab.session import Session
from tests.test_blue import frame, OPEN, FIST
from tests.test_gesture_lab import CameraStub, DetectorStub


def hands(label,t, *, second=False):
    other = label in ("left_open","purple")
    pose = OPEN if label in ("direct","cal_open") else FIST
    angle=dx=dy=0
    if label in MOVE or other:
        if t>=1.45:
            pose=OPEN
        if second:
            # Ramp to each tilt and back over 0.6 s with a stationary wrist.
            fraction=max(0.,min(1.,(t-3.1)/.6,(6.8-t)/.6))
            angle=fraction*{"left_soft":-25,"left_hard":-60,"right_soft":25,"right_hard":60}.get(label,0)
            if label=="translate":
                dx=36*fraction
        elif 3.1<=t<4.8:
            angle={"left_soft":-17,"left_hard":-36,"right_soft":17,"right_hard":36}.get(label,0)
            if label=="translate":
                dx=36
        close=9.2 if second else 6.15
        if t>=close:
            if label in LOWER:
                dy=(t-close)*300
                if dy>122:
                    return []
            else:
                pose=FIST
    points=np.asarray(frame(t,pose,angle,dx,other)["points"])
    points[:,1]+=dy/360
    return [(points,"Left" if other else "Right")]


class BlueFlowTests(unittest.TestCase):
    def test_empty_calibration_and_stalled_clock(self):
        config=calibration([])
        self.assertFalse(config["ready"])
        live=Live(640,360,"center",config)
        live.prompt(1.4)
        live.prompt(4.7)
        self.assertEqual(live.cues,[1.4,4.7])
        self.assertEqual(live.frame(1.,[])["axis"],0)

    @unittest.skipUnless(sys.platform=="darwin","Mac Tk")
    def test_full_lab_and_resume(self):
        self._run_lab("blue1")

    @unittest.skipUnless(sys.platform=="darwin","Mac Tk")
    def test_second_lab_and_resume(self):
        self._run_lab("blue2")

    def _run_lab(self, phase):
        from gesture_lab.window import Lab
        second=phase=="blue2"
        now=0.
        detector=DetectorStub()
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        def open_stub(lab):
            lab.camera,lab.detector=CameraStub(),detector
            lab.camera.read=lambda:(np.zeros((360,640,3),dtype=np.uint8),now)
        def detect(bgr):
            self.assertFalse(bgr.any())
            detector.count+=1
            return bgr.copy(),hands(name,round(now-app.start,6),second=second),1.
        def tick(stamp):
            nonlocal now
            now=stamp
            if app.timer:
                app.root.after_cancel(app.timer)
            app.tick()
        def make():
            lab=Lab(phase,home)
            lab.root.withdraw()
            self.addCleanup(lambda: lab.close() if lab.state!="closed" else None)
            self.assertIsNone(lab.camera)
            return lab
        detector.detect=detect
        self.enterContext(patch.object(Lab,"_open_camera",open_stub))
        self.enterContext(patch("gesture_lab.window.time",SimpleNamespace(monotonic=lambda:now)))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror",side_effect=AssertionError))
        app=make()
        self.assertFalse(list(home.iterdir()))
        app.next()
        for i,name in enumerate(TRIALS):
            if i==3:
                app.close()
                app=make()
                app.restore()
                self.assertEqual(app.session.index,i)
                app.next()
            self.assertEqual(app.session.label,name)
            self.assertEqual(app.state,"ready")
            count=detector.count
            start=now+2.
            app.next()
            tick(start-1.)
            self.assertEqual(count,detector.count)
            length=seconds(name,second=True) if second else seconds(name)
            cues=stages(name,second=True) if second else stages(name)
            if second and name in MOVE:
                self.assertEqual(length,11.5)
                self.assertEqual(list(cues),[1.25,2.9,5.9,8.9])
            for j in range(round(length*15)):
                tick(start+j/15.)
            tick(start+length+.05)
            self.assertEqual(app.state,"review")
            self.assertEqual(len(app.tracker.cues),len(cues))
            for actual,planned in zip(app.tracker.cues,cues):
                self.assertGreaterEqual(actual,planned)
                self.assertLessEqual(actual-planned,1/15+.000001)
            app.next()
        self.assertEqual(app.state,"done")
        self.assertIsNone(app.camera)
        s=Session(app.session.path)
        self.assertEqual(s.meta["phase"],phase)
        all_trials=records(s)
        self.assertEqual([a["label"] for a in all_trials],list(TRIALS))
        self.assertTrue(all(a["live_match"] for a in all_trials))
        self.assertTrue(calibration(all_trials)["ready"])
        self.assertEqual(calibration(all_trials)["right_tag"],"Right")
        md=(s.path/"quality.md").read_text()
        if second:
            self.assertIn("第二轮",md)
            speed={}
            for a in all_trials:
                name=a["label"]
                if name not in MOVE:
                    self.assertFalse(any(r["event"]=="cast" for r in a["rows"]))
                    continue
                rows=a["rows"]
                self.assertEqual([r["event"] for r in rows if r["event"]],["arm","cast","end"])
                ended=next(r for r in rows if r["event"]=="end")
                self.assertGreater(ended["t"],a["cues"][-1])
                self.assertEqual(ended["reason"],"lower" if name in LOWER else "fist")
                speed[name]=np.median([r["axis"] for r in rows if 4.<r["t"]<5.8])
                still=[r for r in rows if 7.3<r["t"]<8.8]
                self.assertTrue(still and all(r["tracked"] and not r["axis"] for r in still))
            self.assertTrue(speed["left_hard"]<speed["left_soft"]<0)
            self.assertTrue(speed["right_hard"]>speed["right_soft"]>0)
            self.assertEqual((speed["center"],speed["translate"]),(0,0))
            return
        for field in ("按时释放|6/6","对照误释放|0/4","已移动后回正停住|4/4",
                      "按时释放后按提示握拳结束|4/4","按时释放后检出放下手并结束|2/2",
                      "保持或平移时无漂移|2/2","移动方向符合当前画面约定|4/4"):
            self.assertIn(field,md)
