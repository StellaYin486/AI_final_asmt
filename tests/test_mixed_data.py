"""Offline session and privacy checks with synthetic landmarks only."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from gesture_lab import joint
from gesture_lab.mixed_data import (CAL, FORMAL_SCHEDULE, ORIGINAL_SCHEDULE, PHASES,
                                    PILOT_PHASES, SEEDS, SKILLS, Session, load_json, plan)


class MixedDataTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "sessions"
        self.hand = (np.zeros((21, 3)), "Left")
        self.row = joint.observation(.1, [self.hand])

    def test_schedule_and_cues(self):
        for phase in PHASES:
            tasks = plan(phase)
            self.assertEqual([t.key for t in tasks[:3]], list(CAL))
            self.assertTrue(all(t.seconds == 2 for t in tasks[:3]))
            self.assertEqual(tasks, plan(phase))
            self.assertNotEqual(tasks, plan(phase, 5))
            for task in tasks:
                self.assertTrue(task.title and task.start)
                times = [s for s, _ in task.steps]
                self.assertEqual(times, sorted(set(times)))
                self.assertEqual(times[0], 0)
                self.assertLess(times[-1], task.seconds)
                if task.skill == "void":
                    self.assertEqual(task.seconds, 5.5)
                    if task.expected:
                        self.assertIn("保持到结束", task.start)
                if task.cancel:
                    self.assertIsNone(task.expected)
                    self.assertEqual(task.skill, "void")
                    self.assertEqual(len(times), 2)
                elif task.expected == "blue":
                    self.assertGreater(max(times), 4)
                elif task.expected:
                    self.assertEqual(task.expected, task.skill)
            self.assertEqual({t.key for t in tasks if t.cancel}, {"cancel_cross", "cancel_pair"})
            if phase == "pilot":
                self.assertEqual(len(tasks), 18)
                self.assertEqual({t.expected for t in tasks}, {None, *SKILLS})
                self.assertEqual({t.key for t in tasks[3:] if t.skill is None}, {"empty", "both"})
            elif phase == "recheck":
                self.assertEqual(len(tasks), 7)
                self.assertEqual({t.key for t in tasks[3:]},
                                 {"blue_left", "blue_right", "cancel_pair", "cancel_cross"})
            else:
                n = 8 if phase == "test" else 6
                self.assertEqual(Counter(t.skill for t in tasks[3:]),
                                 {s: n for s in (*SKILLS, "other")})
                self.assertTrue(all(t.expected is None for t in tasks if t.skill == "other"))
        with self.assertRaises(ValueError):
            plan("pilot2")

    def test_recheck_is_isolated_and_preserves_existing_schedules(self):
        self.assertEqual(PILOT_PHASES, ("pilot", "recheck"))
        old = ("pilot", "train_desk", "train_angle", "train_light", "val", "test")
        for i, phase in enumerate((*old, "recheck")):
            self.assertEqual(SEEDS[phase], 20261221+i)
            for task in plan(phase, schedule_id=ORIGINAL_SCHEDULE):
                if task.key in ("blue_left", "blue_right"):
                    finish, duration = (6.5, 8.5) if phase == "recheck" else (5.8, 7.)
                    self.assertEqual([t for t, _ in task.steps], [0., 1.65, 3., 4.5, finish])
                    self.assertEqual(task.seconds, duration)
        pilot = Session.create("pilot", self.root)
        pilot.commit([self.row], 640, 360)
        recheck = Session.create("recheck", self.root)
        self.assertEqual(recheck.meta["split"], "recheck")
        self.assertEqual(recheck.meta["voice_s"], 1.5)
        self.assertEqual(recheck.meta["cancel_cue"], "on_lock")
        self.assertEqual(Session.latest("recheck", self.root).index, 0)
        self.assertEqual(Session.latest("pilot", self.root).index, 1)
        self.assertFalse(recheck.heldout)
        while not recheck.done:
            recheck.commit([self.row], 640, 360)
        self.assertTrue(Session(recheck.path).done)
        self.assertIsNone(Session.latest("recheck", self.root))
        for path in recheck.path.glob("trial_*.json"):
            self.assertEqual(load_json(path)["split"], "recheck")

    def test_formal_timing_and_legacy_resume(self):
        for phase in PHASES:
            original = plan(phase, schedule_id=ORIGINAL_SCHEDULE)
            if phase in PILOT_PHASES:
                self.assertEqual(plan(phase), original)
                with self.assertRaises(ValueError):
                    plan(phase, schedule_id=FORMAL_SCHEDULE)
                continue
            session = Session.create(phase, self.root)
            self.assertEqual(session.schedule_id, FORMAL_SCHEDULE)
            for old, new in zip(original, session.tasks, strict=True):
                self.assertEqual((old.key, old.skill, old.expected), (new.key, new.skill, new.expected))
                if new.cancel:
                    self.assertEqual((old.steps[1][0], new.steps[1][0]), (1.65, .8))
                    self.assertEqual(session.meta["cancel_cue"], "clock")
                elif new.key in ("blue_left", "blue_right"):
                    self.assertEqual([t for t, _ in new.steps], [0., 1.65, 3., 4.5, 6.5])
                    self.assertEqual(new.seconds, 8.5)
                elif new.key == "blue_center":
                    self.assertEqual(new.seconds-new.steps[-1][0], 2.)
                else:
                    self.assertEqual(new, old)
            # Existing unversioned files must resume under the old timings.
            metadata = session.path/"session.json"
            del session.meta["schedule_id"]
            metadata.write_text(json.dumps(session.meta))
            legacy = Session(session.path)
            self.assertEqual(legacy.tasks, original)
            self.assertEqual(legacy.schedule_id, ORIGINAL_SCHEDULE)
            session.meta["schedule_id"] = "unknown"
            metadata.write_text(json.dumps(session.meta))
            with self.assertRaises(ValueError):
                Session(session.path)

    def test_resume_and_competing_writer(self):
        self.assertIsNone(Session.latest("pilot", self.root))
        self.assertFalse(self.root.exists())
        session = Session.create("pilot", self.root, seed=3)
        other = Session.latest("pilot", self.root)
        self.assertEqual(other.path, session.path)
        self.assertEqual(other.meta["rule"], joint.VERSION)
        self.assertEqual(other.meta["voice_s"], joint.VOICE_S)
        self.assertEqual(other.meta["calibration"], list(CAL))
        self.assertIsNone(Session.latest("val", self.root))
        self.assertEqual(other.tasks, plan("pilot", 3))
        with self.assertRaises(ValueError):
            session.commit([],640,360,interrupted=True)
        session.commit([self.row], 640, 360, cues=[0])
        name = session.path / "trial_001.json"
        before = name.read_bytes()
        with self.assertRaises(FileExistsError):
            other.commit([self.row], 640, 360, cues=[0])
        self.assertEqual(before, name.read_bytes())
        resumed = Session(session.path)
        self.assertEqual(resumed.index, 1)
        self.assertEqual(resumed.task.key, "cal_fist")
        self.assertEqual(resumed.calibrations(), [load_json(name)])
        resumed.commit([self.row], 640, 360)
        name.unlink()
        with self.assertRaises(ValueError):
            Session(session.path)

    def test_no_images_and_no_predicted_labels_in_observations(self):
        session = Session.create("train_angle", self.root)
        self.assertFalse(session.heldout)
        for _ in CAL:
            session.commit([self.row], 640, 360, cues=[0])
        end = session.task.seconds
        frames = [joint.observation(0, []), self.row, joint.observation(.2, [self.hand, self.hand])]
        frames[1].update(image=np.zeros((360,640)), label="red", prediction="void")
        frames[2]["hands"][0]["raw_frame"] = b"blocked"
        action = dict(t=end, seq=1, event="cancel", skill=None, reason="timeout", raw=b"blocked")
        session.commit(frames, 640, 360, [action], [0])
        record = load_json(session.path / "trial_004.json")
        self.assertEqual(record["split"], "train")
        self.assertEqual(record["events"][0]["t"], end)
        self.assertNotIn("raw", record["events"][0])
        self.assertEqual(record["rows"][1], joint.observation(.1, [self.hand]))
        self.assertEqual(record["rows"][2], joint.observation(.2, [self.hand, self.hand]))
        self.assertEqual(session.path.stat().st_mode & 0o777, 0o700)
        for path in session.path.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_bad_order_tampered_metadata_and_invalid_values(self):
        session = Session.create("pilot", self.root)
        for rows in ([self.row, self.row], [dict(self.row,t=2)], [dict(self.row,t=float('nan'))],
                     [dict(self.row,points=[[1.,2.,float("inf")]]*21)],
                     [dict(self.row,count=2)], [dict(self.row,side="unknown")]):
            with self.assertRaises(ValueError):
                session.commit(rows,640,360)
        for invalid in (dict(seq=2), dict(event="unknown"), dict(skill="other"),
                        dict(axis=float("nan")), dict(t=2.1), dict(reason="not a valid reason")):
            action = dict(t=.25, seq=1, event="axis", skill="blue")
            action.update(invalid)
            with self.assertRaises(ValueError):
                session.commit([self.row],640,360,events=[action])
        self.assertEqual(session.index,0)
        session.meta["labels"].reverse()
        (session.path/"session.json").write_text(json.dumps(session.meta))
        with self.assertRaises(ValueError):
            Session(session.path)

    def test_optional_timings_are_numeric_and_exclude_images(self):
        session = Session.create("pilot", self.root)
        with self.assertRaises(ValueError):
            session.commit([dict(self.row, decision_ms=1.)], 640, 360)
        for _ in CAL:
            session.commit([dict(self.row, detect_ms=3.5)], 640, 360)
        self.assertEqual(session.calibrations()[0]["rows"], [dict(self.row, detect_ms=3.5)])
        image = np.zeros((360, 640, 3), dtype=np.uint8)
        for field in ("detect_ms", "decision_ms"):
            for bad in (float("nan"), float("inf"), -1., True, None, "3.2", image):
                with self.subTest(field=field, value_type=type(bad)), self.assertRaises(ValueError):
                    session.commit([dict(self.row, **{field: bad})], 640, 360)
        rows = [self.row, dict(joint.observation(.2, []), detect_ms=0, decision_ms=19.875)]
        session.commit([dict(row, image=image) for row in rows], 640, 360)
        self.assertEqual(load_json(session.path / "trial_004.json")["rows"], rows)

    def test_heldout_completion_and_interruption(self):
        for phase in ("val", "test"):
            session = Session.create(phase, self.root)
            self.assertTrue(session.heldout)
            while not session.done:
                if session.index == 3:
                    session.commit([], 640, 360, interrupted=True)
                else:
                    session.commit([joint.observation(.2, [])], 640, 360, cues=[0])
            record = load_json(session.path / "trial_004.json")
            self.assertTrue(record["interrupted"])
            self.assertEqual(record["rows"], [])
            self.assertEqual(record["split"],phase)
            self.assertTrue(Session(session.path).done)
            self.assertIsNone(Session.latest(phase,self.root))
            self.assertIn("中断", (session.path/"quality.md").read_text())
            self.assertEqual(len(session.calibrations()),3)
            with self.assertRaises(ValueError):
                session.commit([self.row],640,360)

    def test_late_cancel_prompt_and_early_cancellation_are_both_retained(self):
        session = Session.create("pilot", self.root)
        rows = [joint.observation(.1, [])]
        observed = []
        while not session.done:
            task = session.task
            if not task.cancel:
                session.commit(rows, 640, 360, cues=[0])
                continue
            cues = [0, task.seconds+.1] if not observed else [0, .7]
            actions = [dict(t=.65, seq=1, event="lock", skill="void"),
                       dict(t=1.15, seq=2, event="cancel", skill="void", reason="released")]
            session.commit(rows, 640, 360, events=actions, cues=cues)
            record = load_json(session.path/f"trial_{session.index:03d}.json")
            self.assertEqual(record["cues"], cues)
            self.assertEqual(record["events"][-1]["reason"], "released")
            self.assertIsNone(record["expected"])
            self.assertEqual(record["skill"], "void")
            observed.append(record["quality"]["missing_steps"])
        self.assertEqual(observed, [1, 0])
