"""End-to-end fourth-round check with a simulated clock and camera."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

from gesture_lab.protocol import RED4_TRIALS, RED4_LOW
from gesture_lab.report_red import report, summary
from gesture_lab.session import Session, load_json
from tests.test_gesture_lab import CameraStub, DetectorStub
from tests.test_red2_motion import sequence
from tests.test_red4_motion import low_rows


@unittest.skipUnless(sys.platform=="darwin", "Mac Tk")
class Red4LabTest(unittest.TestCase):
    def test_low_and_standard_height(self):
        from gesture_lab.window import Lab
        now = 0.
        home = Path(self.enterContext(TemporaryDirectory()))
        detector = DetectorStub()

        def fake_open(lab):
            lab.camera, lab.detector = CameraStub(), detector
            lab.camera.read = lambda: (np.zeros((360,640,3), dtype=np.uint8), now)

        def detect(frame):
            self.assertFalse(frame.any())
            detector.count += 1
            hands = [(np.asarray(row["points"]), "Right")] if row["count"] else []
            return frame.copy(), hands, 1.

        def tick(time):
            nonlocal now
            now = time
            if lab.timer:
                lab.root.after_cancel(lab.timer)
            lab.tick()

        self.enterContext(patch.object(Lab, "_open_camera", fake_open))
        self.enterContext(patch("gesture_lab.window.time", SimpleNamespace(monotonic=lambda:now)))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror", side_effect=AssertionError))
        detector.detect = detect
        lab = Lab("red4", home)
        lab.root.withdraw()
        self.addCleanup(lab.close)
        self.assertIsNone(lab.camera)
        self.assertFalse(list(home.iterdir()))
        lab.begin()
        self.assertEqual(lab.session.meta["bottom_tolerance"], .08)
        for i, key in enumerate(RED4_TRIALS, 1):
            self.assertEqual(lab.session.label, key)
            low = i in RED4_LOW
            self.assertIn("低位" if low else "常规", lab.title["text"])
            kind = {"side_cast":"release", "side_lower":"drop"}.get(key,key[5:])
            rows = low_rows(kind) if low else sequence(kind)
            start = now + 2
            lab.next()
            tick(start-1.)
            self.assertEqual(detector.count, (i-1)*60)
            for j,row in enumerate(rows[::2]):
                tick(start+j/15)
                self.assertNotIn("抬高", lab.hint["text"])
            tick(start+4.1)
            self.assertEqual(lab.state,"review")
            dest = lab.session.filename()
            lab.next()
            q = load_json(dest)["quality"]
            self.assertTrue(q["live_match"])
            self.assertEqual(q["pre_extra"]>0,low)
            self.assertEqual(q["locked_at_cue"],kind!="direct")
            self.assertEqual(q["v3_locked_at_cue"],not low and kind!="direct")
            self.assertEqual(q["red"]["fired"],kind in ("slow","release"))
        self.assertEqual(lab.state, "done")
        self.assertIsNone(lab.camera)
        session = Session(lab.session.path)
        self.assertEqual(report(session), (session.path/"quality.md").read_text())
        for text in ("提示前锁定 7/7","低位起手实际覆盖新增容差 5/5","完整动作正确释放 3/3",
                     "对照误触 0/5","已锁定后放下手成功取消 2/2"):
            self.assertIn(text, summary(session))
