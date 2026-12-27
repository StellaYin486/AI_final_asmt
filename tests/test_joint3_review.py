"""Only the pinned development batch is eligible for this regression check."""
from unittest import TestCase, skipUnless
from unittest.mock import patch

from gesture_lab import joint, joint3_review, model_events
from gesture_lab.mixed_data import ROOT, Session
from gesture_lab.session import load_json
from tests.test_joint import CONFIG
from tests.test_model_events import trial
from tests.test_purple_spread import DIP, WIDE, stream


class Joint3ReviewTests(TestCase):
    def test_rejects_other_inputs_before_reading(self):
        with patch.object(joint3_review, "Session", side_effect=AssertionError("read")):
            with self.assertRaises(ValueError):
                joint3_review.compare("another_session")

    def test_current_scorer_and_pinned_experiment_use_distinct_rules(self):
        rows = stream([WIDE]*3 + [DIP]*3)
        task, item = trial("purple_cast", rows, cues=[0., .4])
        self.assertTrue(model_events.assess(task, item, CONFIG)["timely"])
        pinned = model_events.assess(task, item, CONFIG, rule=model_events.V1_RULE)
        self.assertTrue(pinned["correct_lock"])
        self.assertIsNone(pinned["cast"])

    @skipUnless((ROOT / joint3_review.BATCHES[-1]).is_dir(), "Private development records absent")
    def test_new_decisions_are_limited_to_two_misses(self):
        session = Session(ROOT / joint3_review.BATCHES[-1])
        cfg = session.tracker_config()
        self.assertEqual(cfg["rule"], joint.V2)
        changes = []
        for n, task in enumerate(session.tasks, 1):
            if task.key in joint.CAL:
                continue
            item = load_json(session.path / f"trial_{n:03d}.json")
            self.assertEqual(item["events"], model_events._replay(item, cfg, None, rule=joint.V2)[0])
            current = model_events._replay(item, cfg, None)[0]
            if current != item["events"]:
                changes.append(n)
                self.assertTrue(model_events.assess(task, item, cfg)["timely"])
            self.assertEqual([e["skill"] for e in current if e["event"] == "cast"],
                             [task.expected] if task.expected else [])
        self.assertEqual(changes, [16, 22])
