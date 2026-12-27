"""Offline lab tests. A dummy camera, mock detector and synthetic skeletons only."""
from collections import Counter
from pathlib import Path
import sys
import tempfile
from time import monotonic
import unittest
from unittest.mock import patch

import numpy as np
from gesture_lab.protocol import schedule, duration, direction, expected, PHASES, RED
from gesture_lab.session import Session, diagnostics, load_json, observation
from tests.test_gesture_features import palm, normal


def landmarks():
    return np.asarray(normal(palm())[0])


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rows = [observation(i/30, [(landmarks(),"Left")]) for i in range(45)]

    def create(self, phase="pilot"):
        contact = "middle" if phase=="pilot" else "triple"
        return Session.create("Left",contact,"red_index","desk",phase,self.home)

    def test_batch_sizes_balanced_and_unambiguous(self):
        for red in RED:
            for phase,n in zip(PHASES,(18,30,28,40)):
                labels = schedule(phase,red,0)
                self.assertEqual(len(labels),n)
                self.assertEqual(labels,schedule(phase,red,0))
                if phase == 'pilot':
                    self.assertTrue(set(RED).issubset(labels))
                    self.assertTrue(all(expected(v,phase,red) is None for v in labels))
                else:
                    target=Counter(expected(v,phase,red) for v in labels)
                    self.assertEqual(len(target),5)
                    self.assertEqual(len({target[v] for v in ['blue','red','purple','void']}),1)
                    self.assertEqual(target['none'],{'train':10,'val':12,'test':16}[phase])
                if phase in ('val','test'):
                    self.assertTrue(all(duration(phase,key)==4 for key in labels))

    def test_pilot_is_quarantined_and_restart_does_not_overwrite(self):
        s=self.create()
        other=Session(s.path)
        first=s.filename()
        s.commit(self.rows,640,360)
        saved=load_json(first)
        self.assertIsNone(saved['target'])
        self.assertEqual(set(saved['rows'][0]),{'t','points','count','side'})
        self.assertEqual(len(saved['rows'][0]['points']),21)
        self.assertEqual(Session(s.path).index,1)
        with self.assertRaises(FileExistsError):
            other.commit([],640,360,interrupted=True)
        self.assertEqual(load_json(first),saved)
        self.assertEqual(s.meta['finger'],'middle')
        self.assertNotEqual(self.create().meta['id'],s.meta['id'])
        self.assertEqual(first.stat().st_mode & 0o777,0o600)

    def test_signal_gaps_and_multiple_hands_do_not_get_imputed(self):
        hand = (landmarks(),"Left")
        for hands in ([],[hand,hand],[(np.full((21,3),np.nan),"Left")]):
            self.assertIsNone(observation(.1,hands)["points"])
        rows=[observation(i/30,[]) for i in range(30)]
        self.assertEqual(diagnostics("empty",rows,640,360,"index")["warnings"],[])
        self.assertTrue(diagnostics("void",rows,640,360,"index")["warnings"])
        with self.assertRaises(ValueError):
            diagnostics("void",rows[::-1],640,360,"index")

    def test_dynamic_cue_and_no_release_on_hold(self):
        self.assertNotIn("弹出",direction("pilot","purple",.90))
        self.assertIn("弹出",direction("pilot","purple",.99))
        self.assertIn("慢松",direction("train","slow_open",1.0))
        rows=[]
        for i in range(60):
            p=landmarks()
            p[8]=p[4]
            p[8,0]+=(.02 if i<30 else .12)
            rows.append(observation(i/30,[(p,'Left')]))
        q=diagnostics("purple",rows,640,360,"index")
        self.assertTrue(q["flick"]["pinch8"]["fired"])
        self.assertFalse(q["flick"]["pinch12"]["fired"])
        self.assertFalse(diagnostics("pinch_only",rows[:30],640,360,"index")["flick"]["pinch8"]["fired"])

    def test_interrupted_test_trial_is_not_dropped(self):
        s=self.create("test")
        s.commit([],640,360,interrupted=True)
        self.assertTrue(load_json(s.path/'trial_001.json')['interrupted'])
        self.assertEqual(Session(s.path).index,1)
        self.assertTrue(s.heldout)
        s.report()
        self.assertIn("中断", (s.path/"quality.md").read_text())

    def test_full_batch_and_malformed_time(self):
        s=self.create("train")
        with self.assertRaises(ValueError):
            s.commit([observation(-.1,[])],640,360)
        self.assertEqual(s.index,0)
        while not s.done:
            s.commit(self.rows,640,360)
        s.report()
        self.assertTrue(Session(s.path).done)
        self.assertEqual(len(list(s.path.glob("trial_*.json"))),30)
        with self.assertRaises(ValueError):
            s.commit(self.rows,640,360)


class CameraStub:
    def __init__(self):
        self.closed=False

    def read(self):
        return np.zeros((360,640,3),dtype=np.uint8),monotonic()

    def release(self):
        self.closed=True


class DetectorStub:
    def __init__(self):
        self.count=0

    def detect(self,image):
        self.count+=1
        return image,[(landmarks(),"Left")],1.

    def close(self):
        pass


@unittest.skipUnless(sys.platform=="darwin","Mac Tk integration test")
class HiddenWindowTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        from gesture_lab.window import Lab
        self.app=Lab(home=self.home)
        self.app.root.withdraw()
        self.addCleanup(lambda: self.app.close() if self.app.state!='closed' else None)
        self.enterContext(patch("gesture_lab.window.messagebox.showerror",side_effect=AssertionError("Unexpected popup")))
        self.cam=CameraStub()
        self.det=DetectorStub()
        def plug():
            self.app.camera=self.cam
            self.app.detector=self.det
        self.enterContext(patch.object(self.app,"_open_camera",side_effect=plug))

    def step(self):
        app=self.app
        if app.timer:
            app.root.after_cancel(app.timer)
        app.tick()

    def test_hidden_ui_countdown_retry_save_resume_and_close(self):
        app=self.app
        self.assertIsNone(app.camera)
        self.assertIsNone(app.detector)
        self.assertEqual(list(self.home.iterdir()),[])
        app.begin()
        app.next()
        self.step()
        self.assertEqual(self.det.count,0)
        for i in range(2):
            app.start-=4
            self.step()
            self.step()
            self.assertEqual(app.state,"sampling")
            app.start-=2
            self.step()
            self.assertEqual(app.state,"review")
            if i==0:
                app.retry()
                self.assertEqual(app.session.index,0)
                app.next()
        app.next()
        self.assertEqual(app.session.index,1)
        app.close()
        self.assertTrue(self.cam.closed)
        from gesture_lab.window import Lab
        self.app=Lab(home=self.home)
        self.app.root.withdraw()
        self.app.restore()
        self.assertEqual(self.app.state,"setup")
        self.assertIsNone(self.app.camera)
        self.assertEqual(self.app.session.index,1)


class InventoryTests(unittest.TestCase):
    def test_distinct_sessions_and_pilot_only(self):
        from gesture_lab.audit import audit
        with tempfile.TemporaryDirectory() as root:
            home=Path(root)
            self.assertIn("试采 0",audit(home))
            session = Session.create("Left","middle","red_index","desk","pilot",home)
            rows = [observation(i/30, [(landmarks(),"Left")]) for i in range(32)]
            for _ in range(18):
                session.commit(rows,640,360)
            self.assertIn("拇食规则触发",audit(home))
            self.assertIn("指尖相对位置",audit(home))
            self.assertIn("试采 1",audit(home))
            for phase,hand in (('train','Right'),('test','Left')):
                session=Session.create(hand,"triple","red_index","desk",phase,home)
                session.commit(rows,640,360)
            self.assertIn("先分组",audit(home))
