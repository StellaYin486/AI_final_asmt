"""Reproduce old recordings while new live sessions use the guarded tracker."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gesture_lab import joint, mixed_review, purple_review
from gesture_lab.mixed_data import ROOT, Session
from gesture_lab.session import load_json
from tests.test_joint import CONFIG, calibration_clips, purple


class PurpleVersionTests(unittest.TestCase):
    def test_new_old_and_resume(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        s = Session.create("train_desk", root)
        for clip in calibration_clips():
            s.commit(clip["rows"], 640, 360, cues=[0.])
        cfg = s.tracker_config()
        self.assertEqual(cfg["rule"], joint.VERSION)
        rows = [dict(r, side=cfg["right_tag"]) if r["t"] >= 1.03 else r
                for r in purple("release", mirror=True)]
        item = dict(rows=rows, width=640, height=360, interrupted=False, seconds=4.)
        new = mixed_review.replay(item, cfg)[0]
        self.assertEqual([e["event"] for e in new], ["lock", "cast"])
        # Alter only the synthetic fixture, before any non-calibration trials.
        meta = s.path / "session.json"
        meta.write_text(json.dumps(dict(s.meta, rule=joint.LEGACY_VERSION)))
        resumed = Session.latest("train_desk", root)
        old = mixed_review.replay(item, resumed.tracker_config())[0]
        self.assertEqual(old[0], new[0])
        self.assertEqual([e["event"] for e in old], ["lock", "cancel"])
        meta.write_text(json.dumps(dict(s.meta, rule="invalid")))
        with self.assertRaises(ValueError):
            Session(s.path)
        with self.assertRaises(ValueError):
            joint.Tracker(640, 360, dict(CONFIG, rule="invalid"))

    def test_no_test_or_validation_recordings(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        sessions = [Session.create(p, root) for p in ["test", "val", "recheck", "pilot"]]
        with patch("gesture_lab.training_audit.Session", side_effect=AssertionError("trial read")):
            for s in sessions:
                with self.assertRaises(ValueError):
                    purple_review.compare(s.path)
        with self.assertRaises(ValueError):
            purple_review.report([root, root])

    def test_local_training_regression_if_available(self):
        paths = [ROOT / name for name in (
            "20261221T134451589127Z_train_desk_bfd0af18",
            "20261221T145149986746Z_train_angle_78b76d30",
            "20261222T094101653879Z_train_light_e9d1b704")]
        if not all(p.is_dir() for p in paths):
            self.skipTest("Local training data absent")
        for path, changed in zip(paths, (set(), {11, 14}, {14, 18, 25, 33}), strict=True):
            trials = purple_review.compare(path)
            self.assertEqual(len(trials), 30)
            self.assertEqual({r["trial"] for _, r, a, b in trials if a != b}, changed)
            for task, item, old, new in trials:
                self.assertEqual(item["events"], old)
                if task.expected == "purple":
                    self.assertEqual([e["event"] for e in new], ["lock", "cast"])
                    self.assertEqual(new[0], old[0])
                    self.assertGreaterEqual(new[0]["t"] + new[1]["charge_s"], item["cues"][1])
                elif task.expected is None:
                    self.assertFalse(any(e["event"] == "cast" for e in new))

    def test_earlier_pilot_spike_does_not_erase_the_lock(self):
        path = ROOT / "20261221T131743740717Z_pilot_ad9e5d34"
        if not path.is_dir():
            self.skipTest("Local pilot data absent")
        item = load_json(path / "trial_016.json")
        cfg = Session(path).tracker_config()
        current = mixed_review.replay(item, dict(cfg, rule=joint.VERSION))[0]
        self.assertEqual(current, item["events"])
        self.assertEqual(current[-1]["event"], "cast")
