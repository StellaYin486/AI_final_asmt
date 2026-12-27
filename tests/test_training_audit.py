"""Offline training QA. No collection, fitting or access to real held-out data."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gesture_lab import training_audit as qa
from gesture_lab.mixed_data import Session, plan
from tests.test_blue import frame, OPEN, FIST
from tests.test_joint import CONFIG
from tests.test_mixed_review import trial


class TrainingAuditTests(unittest.TestCase):
    def test_delayed_window_before_cue_only(self):
        rows = [frame(i/30, None if i < 36 else OPEN) for i in range(60)]
        self.assertEqual(qa.candidate(rows, 640, 360, 2.), (36, 42))
        self.assertIsNone(qa.candidate(rows, 640, 360, 1.4))
        item = dict(rows=rows, width=640, height=360, seconds=2., cues=[0., 1.4],
                    interrupted=False, quality=dict(missing_steps=0))
        self.assertIsNone(qa.onset(item))
        for skill in ("unknown", "blue", "purple"):
            item.update(label=skill, events=[dict(event="cast", skill=skill)], cues=[0.])
            self.assertEqual(qa.onset(item), (36, 42))
        item["interrupted"] = True
        self.assertIsNone(qa.onset(item))

    def test_bad_points_multi_hand_and_spikes_not_bridged(self):
        rows = [frame(.15+i/30, OPEN) for i in range(7)]
        self.assertEqual(qa.candidate(rows, 640, 360, 1.), (0, 6))
        for changed in (dict(count=2), dict(side="Right"), dict(t=.28), dict(count=0),
                        dict(points=[[0, 0, 0]]*21)):
            bad = rows.copy()
            bad[3] = dict(rows[3], **changed)
            self.assertIsNone(qa.candidate(bad, 640, 360, 1.))
        for x in (.9, 1.2, float("nan")):
            rows[3]["points"][12][0] = x
            self.assertIsNone(qa.candidate(rows, 640, 360, 1.))

    def test_nontraining_refused_before_trial_load_and_incomplete_training_refused(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        sessions = [Session.create(name, root) for name in ("pilot", "recheck", "val", "test")]
        with patch.object(qa, "Session", side_effect=AssertionError("read held-out trial")):
            for s in sessions:
                with self.assertRaises(ValueError):
                    qa.audit(s.path)
        with self.assertRaises(ValueError):
            qa.audit(Session.create("train_angle", root).path)

    def test_stationary_blue_hold_and_cancel_are_different(self):
        for name in ("blue_center", "blue_hold", "cancel_pair"):
            task = next(t for t in plan("train_desk") if t.key == name)
            if name == "blue_center":
                rows = [frame(i/30, OPEN if 2 <= i/30 < 5.50 else FIST) for i in range(210)]
            elif name == "blue_hold":
                rows = [frame(i/30, FIST) for i in range(120)]
            else:
                rows = [frame(i/30, OPEN) for i in range(165)]
            rec = trial(name, rows, [t for t, _ in task.steps], seconds=task.seconds)
            result, notes, mismatch = qa._diagnosis(task, rec, CONFIG)
            self.assertFalse(mismatch)
            if name == "blue_center":
                self.assertEqual((result, notes), ("按时释放", ["无漂移", "握拳收招"]))
            elif name == "blue_hold":
                self.assertEqual(result, "保持到结束")
            else:
                self.assertEqual(result, "漏锁")

    def test_local_training_regression_if_present(self):
        path = Path(__file__).resolve().parents[1]/"work"/"gesture_mixed"/"20261221T134451589127Z_train_desk_bfd0af18"
        if not path.is_dir():
            self.skipTest("No local user training batch")
        before = {p: p.read_bytes() for p in path.iterdir() if p.is_file()}
        md = qa.audit(path)
        for text in ("29/30", "不一致 0 段", "动作帧共 4500", "并拢后取消 | 待复核 | 漏锁",
                     "0.111–0.311，右 | 跟踪中断", "1.277–1.477，左 | 未触发"):
            self.assertIn(text, md)
        self.assertEqual(before, {p: p.read_bytes() for p in path.iterdir() if p.is_file()})
