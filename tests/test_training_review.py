"""Tests of the training-only, no-label-inference review index."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gesture_lab import training_review as review
from gesture_lab.mixed_data import Session
from tests.test_blue import OPEN, frame
from tests.test_joint import CONFIG


class ReviewTests(unittest.TestCase):
    def test_refuse_other_splits_before_opening_trials(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        paths = [Session.create(p, root).path for p in review.qa.TRAIN]
        with patch.object(review.qa, "checked_training", side_effect=AssertionError("trial read")):
            for phase in ("val", "test", "pilot", "recheck"):
                with self.assertRaises(ValueError):
                    review.build([*paths[:2], Session.create(phase, root).path])
            for invalid in (paths[:2], [*paths[:2], paths[0]]):
                with self.assertRaises(ValueError):
                    review.build(invalid)
        with self.assertRaises(ValueError):
            review.build(paths)

    def test_no_outcome_leak_or_automatic_approval(self):
        rows = [frame(i/30, OPEN) for i in range(30)]
        item = dict(trial=5, skill="other", label="right_open", cues=[0.], events=[],
                    rows=rows, interrupted=False, width=640, height=360, seconds=1.,
                    quality=dict(missing_steps=0))
        initial = review.review_item(item, CONFIG)
        self.assertEqual(initial["review"], "pending")
        win = initial["window"]
        self.assertEqual((win["start"], win["stop"]), (3, 10))
        self.assertEqual(win["last_s"], rows[9]["t"])
        item.update(events=[dict(event="cast", skill="red")], label="red_cast", skill="red")
        changed = review.review_item(item, CONFIG)
        self.assertEqual(changed["window"], win)
        self.assertNotIn("events", changed)
        self.assertNotIn("points", json.dumps(changed))
        item["cues"] = [0., .35]
        self.assertIsNone(review.review_item(item, CONFIG)["window"])
        item["interrupted"] = True
        self.assertEqual(review.review_item(item, CONFIG)["review"], "pending")

    def test_three_local_training_batches_if_present(self):
        root = Path(__file__).resolve().parents[1] / "work" / "gesture_mixed"
        paths = [root / p for p in (
            "20261221T134451589127Z_train_desk_bfd0af18",
            "20261221T145149986746Z_train_angle_78b76d30",
            "20261222T094101653879Z_train_light_e9d1b704")]
        if not all(p.is_dir() for p in paths):
            self.skipTest("No local training sessions")
        manifest = review.build(reversed(paths))
        self.assertEqual(manifest["actions"], dict.fromkeys(("blue", "red", "purple", "void", "other"), 18))
        self.assertEqual(manifest["candidates"], dict(blue=18, red=18, purple=17, void=17, other=18))
        self.assertEqual([(s["phase"], r["trial"]) for s in manifest["sessions"] for r in s["items"]
                          if r["window"] is None], [("train_desk", 13), ("train_light", 6)])
        self.assertTrue(all(len(s["items"]) == 30 for s in manifest["sessions"]))
        self.assertEqual(manifest["sessions"][1]["items"][9-4]["review"], "pending")
