"""Hidden Tk flow with a synthetic clock, skeletons and camera. No capture."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from gesture_lab.protocol import VOID_LAB, VOID2_LAB, TURN_CUE, direction, duration
from gesture_lab.session import Session
from gesture_lab.void_trial import CAL, CASTS, TRIALS, TRIALS2, calibration, preview, records
from tests.test_gesture_lab import CameraStub, DetectorStub
from tests.test_void import hands


@unittest.skipUnless(sys.platform == "darwin", "Mac Tk integration test")
class VoidWindowTests(unittest.TestCase):
    def setUp(self):
        from gesture_lab.window import Lab
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 0.
        self.missing = False
        self.detector = DetectorStub()
        self.detector.detect = self.detect

        def open_stub(app):
            app.detector = self.detector
            app.camera = CameraStub()
            app.camera.read = lambda: (np.zeros((360,640,3), dtype=np.uint8), self.now)

        def draw(image, overlay, fraction):
            self.assertTrue(all(tag == "" for _, tag in overlay))

        clock = SimpleNamespace(monotonic=lambda: self.now)
        self.enterContext(patch.object(Lab, "_open_camera", open_stub))
        self.enterContext(patch("ai_backend.vision.draw_hands", draw))
        self.enterContext(patch("gesture_lab.window.time", clock))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror", side_effect=AssertionError))

    def make(self, phase):
        from gesture_lab.window import Lab
        app = self.app = Lab(phase, self.home)
        app.root.withdraw()
        self.addCleanup(lambda: app.close() if app.state != "closed" else None)
        self.assertIsNone(app.camera)
        self.assertIsNone(app.detector)

    def start(self, phase=VOID_LAB):
        self.make(phase)
        self.assertFalse(list(self.home.iterdir()))
        if phase == VOID2_LAB:
            self.assertIn(f"共 {len(TRIALS2)} 次", self.app.summary["text"])
            self.assertIn("侧面", self.app.detail["text"])
        self.app.next()

    def detect(self, bgr):
        app = self.app
        self.assertEqual(app.state, "sampling")
        self.detector.count += 1
        t = round(self.now - app.start, 6)
        return bgr, [] if self.missing else hands(app.session.label, t), 1.

    def tick(self, now):
        self.now = now
        if self.app.timer:
            self.app.root.after_cancel(self.app.timer)
        self.app.tick()

    def sample(self):
        app = self.app
        label = app.session.label
        self.assertEqual(app.state, "ready")
        before = self.detector.count
        app.next()
        start = app.start
        self.tick(start - 1.)
        self.assertEqual(self.detector.count, before)
        self.assertIn(direction(app.phase,label,0), app.prompt["text"])
        length = duration(app.phase, label)
        for frame in range(round(length * 20)):
            self.tick(start + frame / 20)
        self.assertGreater(self.detector.count, before)
        if label == CAL:
            self.assertIsNone(app.cue)
        else:
            self.assertAlmostEqual(app.cue, TURN_CUE)
            self.assertIn(direction(app.phase,label,length-.1), app.prompt["text"])
        self.tick(start + length + .05)
        self.tick(start + length + .10)

    def test_interrupted_calibration_is_not_saved(self):
        self.start()
        app = self.app
        app.next()
        self.tick(app.start)
        self.assertEqual(app.state, "sampling")
        path = app.session.path
        app.close()
        self.assertEqual(Session(path).index, 0)

    def test_failed_calibration_requires_retry(self):
        self.start()
        app = self.app
        self.missing = True
        self.sample()
        self.assertEqual(app.state, "recalibrate")
        self.assertEqual(str(app.main["state"]), "disabled")
        app.next()
        self.assertEqual(app.session.index, 0)
        app.retry()
        self.missing = False
        self.sample()
        self.assertEqual(app.state, "review")
        app.next()
        self.assertEqual(app.session.index, 1)

    def test_full_round_and_resume(self):
        self._full_round(VOID_LAB, TRIALS)

    def test_side_on_round_and_resume(self):
        self._full_round(VOID2_LAB, TRIALS2)

    def test_low_wrist_hint_only_on_invalid_frames(self):
        self.start(VOID2_LAB)
        self.sample()
        app = self.app
        app.next()
        app.next()
        self.tick(app.start)
        normal = app.detail["text"]
        prompt = app.prompt["text"]
        points, _ = hands(CAL, 0)[0]
        row = dict(signal="invalid", held=0., fired=False, points=points)
        app._live_feedback(row)
        self.assertEqual(app.hint["text"], normal)
        points[0, 1] = 1.09
        app._live_feedback(row)
        self.assertIn("手腕偏低", app.hint["text"])
        self.assertEqual(app.prompt["text"], prompt)
        app._live_feedback(dict(row, signal="shape"))
        self.assertEqual(app.hint["text"], normal)

    def _full_round(self, phase, trials):
        self.start(phase)
        self.assertEqual(self.app.session.meta["hand"], "Right")
        self.assertEqual(self.app.session.meta["phase"], phase)
        for i, label in enumerate(trials):
            if i == 2:
                self.app.close()
                self.make(phase)
                self.app.restore()
                self.assertEqual(self.app.session.index, i)
                self.assertIsNone(self.app.camera)
                self.app.next()
            app = self.app
            self.assertEqual(app.session.label, label)
            self.assertEqual(app.detail["text"], preview(label, second=phase == VOID2_LAB))
            if phase == VOID2_LAB and label == "seal_natural":
                self.assertIn("绿字", app.hint["text"])
                self.assertIn("鼠标", app.hint["text"])
            if phase == VOID2_LAB and label in ("seal_parallel", "seal_parallel_tilt"):
                self.assertIn("手腕和指尖", app.hint["text"])
            self.sample()
            self.assertEqual(app.state, "review")
            self.assertEqual(sum(r["event"] == "cast" for r in app.rows), int(label in CASTS))
            app.next()
        self.assertEqual(app.state, "done")
        self.assertIsNone(app.camera)
        self.assertIsNone(app.detector)
        session = Session(app.session.path)
        self.assertTrue(session.done)
        config = calibration(records(session, 1))
        self.assertTrue(config["ready"])
        self.assertEqual(config["right_tag"], "Left")
        self.assertTrue(all(t["quality"]["live_match"] for t in records(session)))
        self.assertTrue((session.path / "quality.md").is_file())
