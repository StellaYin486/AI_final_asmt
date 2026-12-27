"""Hidden Tk test for timed holds and immediate cancellation prompts. No camera."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from gesture_lab.protocol import VOID3_LAB, TURN_CUE, direction, duration
from gesture_lab.session import Session
from gesture_lab.void_trial import records
from gesture_lab.void3_trial import TRIALS, CAL, CASTS, CANCELS, preview
from tests.test_gesture_lab import CameraStub, DetectorStub
from tests.test_void3 import hands


@unittest.skipUnless(sys.platform == "darwin", "Mac Tk integration test")
class Void3WindowTests(unittest.TestCase):
    def setUp(self):
        from gesture_lab.window import Lab
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 0.

        def detect(bgr):
            app = self.app
            self.assertEqual(app.state, "sampling")
            app.detector.count += 1
            return bgr, hands(app.session.label, round(self.now - app.start, 6)), 1.

        def open_stub(app):
            app.camera, app.detector = CameraStub(), DetectorStub()
            app.camera.read = lambda: (np.zeros((360,640,3), dtype=np.uint8), self.now)
            app.detector.detect = detect

        self.enterContext(patch.object(Lab, "_open_camera", open_stub))
        self.enterContext(patch("ai_backend.vision.draw_hands", lambda *args: None))
        self.enterContext(patch("gesture_lab.window.time", SimpleNamespace(monotonic=lambda: self.now)))
        self.enterContext(patch("gesture_lab.window.messagebox.showerror", side_effect=AssertionError))

    def make(self):
        from gesture_lab.window import Lab
        app = self.app = Lab(VOID3_LAB, self.home)
        app.root.withdraw()
        self.addCleanup(lambda: app.close() if app.state != "closed" else None)
        self.assertIsNone(app.camera)
        self.assertIn(f"共 {len(TRIALS)} 次", app.summary["text"])
        self.assertIn("并拢或交叉", app.detail["text"])
        self.assertIn("0.3 秒", app.detail["text"])
        self.assertIn("1 秒", app.summary["text"])
        return app

    def tick(self, now):
        self.now = now
        if self.app.timer:
            self.app.root.after_cancel(self.app.timer)
        self.app.tick()

    def test_round_and_resume(self):
        from gesture_lab.window import MINT
        app = self.make()
        self.assertFalse(list(self.home.iterdir()))
        app.next()
        for i,label in enumerate(TRIALS):
            if i == 3:
                app.close()
                app = self.make()
                app.restore()
                self.assertEqual(app.session.index, i)
                self.assertIsNone(app.camera)
                app.next()
            self.assertEqual(app.state, "ready")
            self.assertEqual(app.session.label, label)
            self.assertEqual(app.detail["text"], preview(label))
            before = app.detector.count
            app.next()
            start = app.start
            self.tick(start - 1)
            self.assertEqual(app.detector.count, before)
            self.assertIn(direction(VOID3_LAB,label,0), app.prompt["text"])
            length = duration(VOID3_LAB,label)
            events = []
            for k in range(round(length * 20)):
                # Skip the nominal cue instant to verify the actual green instant.
                if k / 20 == TURN_CUE:
                    continue
                self.tick(start + k / 20)
                self.assertEqual(app.tracker.cue, app.cue)
                event = app.rows[-1]["event"]
                if event:
                    events.append(event)
                if label in CANCELS and "lock" in events:
                    self.assertIn("现在张开五指，解除结印", app.prompt["text"])
                    self.assertEqual(app.prompt["fg"], MINT)
                else:
                    self.assertNotIn("现在张开五指，解除结印", app.prompt["text"])
            if label == CAL:
                self.assertIsNone(app.cue)
            else:
                self.assertAlmostEqual(app.cue, TURN_CUE + .05)
            self.tick(start + length + .05)
            self.assertEqual(app.state, "review")
            if label in CANCELS:
                self.assertEqual(events, ["lock","cancel"])
                self.assertIn("已取消",app.prompt["text"])
            elif label in CASTS:
                self.assertEqual(events, ["lock","cast"])
                self.assertIn("已释放",app.prompt["text"])
            else:
                self.assertEqual(events, [])
            app.next()
        self.assertEqual(app.state, "done")
        self.assertIsNone(app.camera)
        self.assertIsNone(app.detector)
        session = Session(app.session.path)
        self.assertTrue(session.done)
        self.assertTrue(all(t["quality"]["live_match"] for t in records(session)))
        self.assertTrue((session.path/"quality.md").is_file())
