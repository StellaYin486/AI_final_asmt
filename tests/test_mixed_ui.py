"""Hidden UI integration. Synthetic hands with a fake device and capture clock."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from gesture_lab.mixed_data import CAL, PHASES, Session, plan
from tests.test_blue import OPEN, FIST, frame
from tests.test_gesture_lab import CameraStub, DetectorStub
from tests.test_void import PAIR
from tests.test_void3 import tilt


def poses(key, elapsed):
    left = key == "cal_left"
    if key in CAL:
        p = FIST if key == "cal_fist" else OPEN
    elif key.startswith("cancel_"):
        p = tilt(PAIR) if elapsed < .7 else OPEN
    elif key.startswith("void_"):
        p = tilt(PAIR)
    elif key.startswith("blue_"):
        p = FIST if elapsed < 1 or elapsed >= 5.75 else OPEN
    elif key == "both":
        return poses("cal_left", elapsed) + poses("cal_fist", elapsed)
    else:
        return []
    row = frame(elapsed, p, mirror=left)
    return [(np.array(row["points"]), "Right" if left else "Left")]


@unittest.skipUnless(sys.platform == "darwin", "Tk macOS")
class MixedWindowTests(unittest.TestCase):
    def setUp(self):
        from gesture_lab import mixed_ui
        self.ui = mixed_ui
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 1.
        self.lag = 0.
        self.pose = poses

        def open_stub(app):
            app.camera = CameraStub()
            image = np.zeros((360, 640, 3), dtype=np.uint8)
            app.camera.read = lambda: (image, self.now-self.lag)
            app.detector = DetectorStub()

            def detect(bgr):
                self.assertEqual(app.state, "sampling")
                app.detector.count += 1
                hands = self.pose(app.task.key, round(self.now-self.lag-app.start, 6))
                return bgr, hands, 1.

            app.detector.detect = detect

        self.enterContext(patch.object(mixed_ui.MixedLab, "_open_camera", open_stub))
        self.enterContext(patch.object(mixed_ui, "time", SimpleNamespace(monotonic=lambda: self.now)))
        self.enterContext(patch("ai_backend.vision.draw_hands", lambda *args: None))
        self.enterContext(patch.object(mixed_ui.messagebox, "showerror", side_effect=AssertionError))

    def make(self, phase="pilot"):
        app = self.app = self.ui.MixedLab(phase, self.home)
        app.root.withdraw()
        self.addCleanup(lambda: app.close() if app.state != "closed" else None)
        self.assertIsNone(app.camera)
        self.assertIsNone(app.detector)
        return app

    def tick(self, now, lag=0.):
        self.now, self.lag = now, lag
        if self.app.timer:
            self.app.root.after_cancel(self.app.timer)
        self.app.tick()

    def start(self):
        app = self.app
        self.assertEqual(app.state, "ready")
        before = app.detector.count
        app.next()
        self.tick(app.countdown_end - .15)
        self.assertEqual(app.state, "countdown")
        if app.prepare_pose:
            self.assertIn(app.task.steps[0][1], app.prompt["text"])
        else:
            self.assertIn("键鼠", app.prompt["text"])
        # First capture after the UI prompt may have been exposed just before it.
        self.tick(app.countdown_end, lag=.04)
        self.assertEqual(app.state, "sampling")
        self.assertEqual(app.cues, [0.])
        self.assertEqual(app.detector.count, before)
        return app.start

    def run_task(self):
        app = self.app
        number, task = app.session.index, app.task
        start = self.start()
        before = app.detector.count
        rate = 20 if task.skill in ("void", "blue") else 10
        length = round(rate * task.seconds)
        for k in range(length):
            self.tick(start + k/rate)
            if k == 0:
                self.tick(start)
            self.assertEqual(app.detector.count, before+k+1)
            if task.cancel and app.live and app.events:
                self.assertEqual(app.prompt["bg"], self.ui.ALERT)
                self.assertIn("张开五指", app.prompt["text"])
                self.assertAlmostEqual(app.cues[1], app.events[0]["t"])
            if not app.live and not app.calibrating:
                self.assertEqual(app.signal["text"], "采集中")
        self.tick(start + task.seconds + .02)
        if app.state == "review":
            self.assertTrue(task.key in CAL or not app.session.heldout)
            before = app.detector.count
            self.tick(self.now + .1)
            self.assertEqual(app.detector.count, before)
            app.next()
        self.assertEqual(app.session.index, number+1)
        record = json.loads((app.session.path / f"trial_{number+1:03d}.json").read_text())
        self.assertEqual(record["label"], task.key)
        self.assertEqual(record["quality"]["frames"], length)
        self.assertEqual(record["quality"]["missing_steps"], 0)
        self.assertFalse(record["interrupted"])
        for row in record["rows"]:
            self.assertEqual(row["detect_ms"], 1.)
            self.assertEqual("decision_ms" in row, task.key not in CAL)
        return record

    def test_capture_to_decision_excludes_ui_and_keeps_late_cues(self):
        app = self.make()
        app.next()
        for _ in CAL:
            self.run_task()
        task = app.task
        start = self.start()
        original_push = app.tracker.push

        def detect(bgr):
            self.now += .005
            return bgr, [], 4.25

        def push(row):
            # No metadata, latency or prompt details are sent to the tracker.
            self.assertEqual(row, self.ui.joint.observation(row["t"], []))
            self.now += .003
            return original_push(row)

        def slow_feedback(t, event):
            self.now += .020

        def slow_prompt():
            self.now = start + task.seconds + .125

        with patch.object(app.detector, "detect", detect), patch.object(app.tracker, "push", push), \
                patch.object(app, "_feedback", slow_feedback), \
                patch.object(app.root, "update_idletasks", slow_prompt):
            self.tick(start + .30, lag=.08)
            self.tick(start + task.steps[1][0] + .01, lag=.08)
        self.tick(start + task.seconds + .25)
        app.next()
        rec = json.loads((app.session.path / "trial_004.json").read_text())
        self.assertEqual(rec["rows"][0]["t"], .22)
        self.assertEqual(len(rec["rows"]), 2)
        for row in rec["rows"]:
            self.assertEqual(row["detect_ms"], 4.25)
            self.assertEqual(row["decision_ms"], 88.)
        self.assertEqual(rec["cues"], [0., task.seconds + .125])
        self.assertEqual(rec["quality"]["missing_steps"], 1)

    def test_pilot_and_resume(self):
        app = self.make()
        for name in PHASES:
            app.select(name)
            self.assertEqual(app.phase_name.get(), PHASES[name])
            self.assertIsNone(app.camera)
        app.select("pilot")
        self.assertFalse(list(self.home.iterdir()))
        app.next()
        self.assertEqual(app.detector.count, 0)
        for _ in CAL:
            self.run_task()
        initial = app.session.path
        app.close()
        app = self.make()
        self.assertEqual(app.session.path, initial)
        self.assertEqual(app.session.index, len(CAL))
        app.next()
        cam = app.camera
        while not app.session.done:
            rec = self.run_task()
            key = rec["label"]
            actions = [e["event"] for e in rec["events"]]
            if key.startswith("cancel_"):
                self.assertEqual(actions, ["lock", "cancel"])
                self.assertLess(rec["cues"][1], .5)
            if key.startswith("void_"):
                self.assertEqual(actions, ["lock", "cast"])
                self.assertAlmostEqual(rec["events"][1]["t"] - rec["events"][0]["t"], 1.50)
            if key.startswith("blue_"):
                self.assertEqual(actions[:2], ["lock", "cast"])
                self.assertEqual(actions[-1], "end")
                self.assertGreater(rec["events"][-1]["t"], 4.)
            if key == "both":
                self.assertEqual(len(rec["rows"][0]["hands"]), 2)
            if key.startswith("red_") or key.startswith("purple_"):
                # Empty observations must not trigger the advertised skill.
                self.assertNotIn("lock", actions)
                self.assertNotIn("cast", actions)
        self.assertTrue(cam.closed)
        self.assertIsNone(app.detector)
        self.assertIsNone(app.timer)
        self.assertEqual(app.state, "done")
        self.assertTrue(Session(initial).done)
        self.assertTrue((initial / "quality.md").exists())

    def test_recheck_uses_live_cancel_and_allows_late_blue_endings(self):
        def recheck_poses(key, elapsed):
            if not key.startswith("blue_"):
                return poses(key, elapsed)
            left = key == "blue_left"
            if not left and elapsed >= 7.8:
                return []
            point = FIST if elapsed < 1.8 or (left and elapsed >= 7.5) else OPEN
            angle = (-30 if left else 30) if 3.3 <= elapsed < 5.3 else 0
            points = np.array(frame(elapsed, point, angle)["points"])
            if not left and elapsed >= 7.2:
                points[:, 1] += (elapsed-7.2)*.5
            return [(points, "Left")]

        self.pose = recheck_poses
        app = self.make("recheck")
        self.assertEqual(app.panel_title["text"], "识别反馈")
        app.next()
        self.assertEqual(len(app.session.tasks), 7)
        for _ in CAL:
            self.run_task()
        while not app.session.done:
            self.assertTrue(app.live)
            rec = self.run_task()
            self.assertEqual(rec["split"], "recheck")
            events = rec["events"]
            if rec["skill"] == "void":
                self.assertEqual([e["event"] for e in events], ["lock", "cancel"])
                self.assertEqual(events[-1]["reason"], "released")
                self.assertAlmostEqual(rec["cues"][1], events[0]["t"])
                self.assertLess(rec["cues"][1], .5)
            else:
                self.assertEqual(rec["seconds"], 8.5)
                # Prompts are submitted on the next frame of this 20 Hz simulation.
                for actual, scheduled in zip(rec["cues"], [0., 1.65, 3., 4.5, 6.5], strict=True):
                    self.assertGreaterEqual(actual, scheduled)
                    self.assertLessEqual(actual - scheduled, .050001)
                self.assertEqual(events[-1]["event"], "end")
                self.assertEqual(events[-1]["reason"], "fist" if rec["label"] == "blue_left" else "lower")
                self.assertGreater(events[-1]["t"], 7.)
        self.assertEqual(app.state, "done")
        self.assertIsNone(app.camera)

    def test_failed_calibration_and_nonselective_holdout(self):
        app = self.make("test")
        app.next()
        self.pose = lambda key, t: []
        start = self.start()
        self.tick(start + .1)
        self.tick(start + 2.1)
        self.assertEqual(app.state, "recalibrate")
        self.assertEqual(app.session.index, 0)
        app.retry()
        self.pose = poses
        for _ in CAL:
            self.run_task()
        # Calibration can be retried. Once a held-out task starts, even an
        # interrupted window must be saved exactly once and cannot be redone.
        self.run_task()
        n = app.session.index
        app.retry()
        self.assertEqual(app.session.index, n)
        start = self.start()
        self.tick(start + .25)
        app.close()
        entry = json.loads((app.session.path / f"trial_{n+1:03d}.json").read_text())
        self.assertTrue(entry["interrupted"])
        resumed = self.make("test")
        self.assertEqual(resumed.session.index, n+1)

    def test_training_uses_timed_prompts_not_locks(self):
        app = self.make("train_desk")
        app.next()
        for _ in CAL:
            self.run_task()
        observed = []
        tasks = plan("train_desk")
        for number, task in enumerate(tasks[len(CAL):], len(CAL) + 1):
            self.assertEqual(app.task, task)
            self.assertTrue(app.prepare_pose)
            self.assertFalse(app.live)
            if task.cancel:
                if observed:
                    # The same orange cue must appear even with no hand.
                    self.pose = lambda key, t: []
                else:
                    self.pose = lambda key, t: poses(key, max(0., t-.70))
                rec = self.run_task()
                self.assertGreaterEqual(rec["cues"][1], .80)
                self.assertLessEqual(rec["cues"][1], .850001)
                observed.append([e["event"] for e in rec["events"]])
                if len(observed) == 1:
                    self.assertLess(rec["events"][0]["t"], .5)
                    self.assertEqual(rec["events"][-1]["reason"], "released")
                continue
            # Advance using synthetic missed trials without relabelling.
            start = self.start()
            self.tick(start + task.seconds + .05)
            self.assertEqual(app.state, "done" if number == len(tasks) else "ready")
        self.assertTrue(app.session.done)
        self.assertIsNone(app.camera)
        self.assertEqual(observed, [["lock", "cancel"], ["cancel"]])
