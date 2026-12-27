"""Synthetic model, input-contract and split checks. No device or personal data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from gesture_lab import onset_model as om, train_onsets as tr
from gesture_lab.mixed_data import Session
from tests.test_blue import FIST, OPEN, frame
from tests.test_joint import CONFIG


def window(n=7, fps=30, **opts):
    return [frame(i/fps, FIST, **opts) for i in range(n)]


def samples():
    return [tr.Sample(phase, SimpleNamespace(skill=skill), dict(trial=i), CONFIG, i != 5, [],
                      np.arange(len(om.FEATURES)) + i + (p * 30 if i < 5 else 1000))
            for p, phase in enumerate(tr.qa.TRAIN)
            for i, skill in enumerate((*om.CLASSES, "other"))]


class OnsetTests(unittest.TestCase):
    def test_feature_shape_scale_mirror_and_hand(self):
        ref = om.vector(window(), 640, 360, CONFIG)
        self.assertEqual(ref.shape, (24,))
        self.assertEqual(len(set(om.FEATURES)), len(ref))
        self.assertEqual(ref[0], 1.)
        cfg = dict(CONFIG, right_tag="Right", left_tag="Left", mirrored=False)
        for n in (4, 6, 7):
            rows = [dict(frame(i/30, FIST*.8, mirror=True, dx=40.), side="Right") for i in range(n)]
            np.testing.assert_allclose(ref, om.vector(rows, 640, 360, cfg), atol=1e-10)
        rows = [dict(r, side="Right") for r in window()]
        self.assertEqual(om.vector(rows, 640, 360, CONFIG)[0], 0.)

    def test_metadata_never_becomes_a_feature(self):
        rows = window()
        ref = om.vector(rows, 640, 360, CONFIG)
        changed = [dict(r, t=r["t"]+30, skill="red", label="red_cast", expected="red", trial=15,
                        prompt="red", event="cast", decision_ms=1000) for r in rows]
        np.testing.assert_array_equal(ref, om.vector(changed, 640, 360, CONFIG))

    def test_ineligible_samples_and_bad_calibration(self):
        base = window()
        bad = [window(3), window(fps=20), [base[0], *base[2:], base[0]],
               [*base[:4], *(dict(r, side="Right") for r in base[4:])]]
        for change in (dict(count=2), dict(count=0), dict(raw_count=2), dict(t=1.5),
                       dict(points=None), dict(side=None), dict(points=[[0.]*3]*21),
                       dict(points=[[np.nan]*3]*21)):
            bad.append([dict(base[0], **change), *base[1:]])
        for rows in bad:
            self.assertIsNone(om.vector(rows, 640, 360, CONFIG))
        for cfg in (dict(CONFIG, ready=False), dict(CONFIG, left_tag=CONFIG["right_tag"]),
                    dict(CONFIG, valid=False), dict(CONFIG, mirrored=None)):
            with self.assertRaises(ValueError):
                om.vector(base, 640, 360, cfg)
        model = SimpleNamespace(predict=lambda _: ["blue"])
        gate = om.gate(model, 640, 360, CONFIG)
        self.assertIsNone(gate(bad[0]))
        self.assertEqual(gate(window(6)), "blue")

    def test_group_splits_scaler_and_replay_coverage(self):
        actions = samples()
        seen = []
        for phase, train, held in tr.folds(actions):
            self.assertEqual(len(train), 10)
            self.assertTrue(all(s.include and s.phase != phase for s in train))
            self.assertEqual(len(held), 6)
            self.assertEqual(sum(s.include for s in held), 5)
            self.assertTrue(all(s.phase == phase for s in held))
            seen.extend(id(s) for s in held)
            model = tr.fit("logistic", train)
            np.testing.assert_allclose(model[0].mean_, np.mean([s.x for s in train], axis=0))
        self.assertCountEqual(seen, [id(s) for s in actions])
        with self.assertRaises(ValueError):
            tr.fit("svm", actions)

    def test_all_models_roundtrip_and_exclusive_save(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        actions = [s for s in samples() if s.include]
        x = np.stack([s.x for s in actions])
        for name in om.MODELS:
            model = tr.fit(name, actions)
            om.save(model, name, folder)
            identical = om.load(folder, name)
            np.testing.assert_array_equal(identical.predict(x), model.predict(x))
            with self.assertRaises(FileExistsError):
                om.save(model, name, folder)
        with self.assertRaises(ValueError):
            om.load(folder, "external")

    def test_reject_external_or_unreviewed_data_before_loading_trials(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root/"review.json"
        sessions = [dict(phase=p, id=Session.create(p, root).path.name) for p in tr.qa.TRAIN]
        record = dict(schema="reviewed-onsets-1", split="train", reviewer="local", sessions=sessions)
        with patch.object(tr.qa, "checked_training", side_effect=AssertionError("read a trial")):
            for changed in (dict(record, split="val"), dict(record, reviewer=""),
                            dict(record, schema="training-review-1"), dict(record, sessions=sessions[:2])):
                tr.write_json(path, changed)
                with self.assertRaises(ValueError):
                    tr.reviewed(path, root)
            for invalid in ("../sample", ".", "/tmp", Session.create("test", root).path.name):
                record["sessions"][2]["id"] = invalid
                tr.write_json(path, record)
                with self.assertRaises(ValueError):
                    tr.reviewed(path, root)

    def test_verify_each_decision_and_raw_hash(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        index = dict(indexing="zero-based", actions=dict(blue=3), candidates=dict(blue=3), sessions=[])
        for phase in tr.qa.TRAIN:
            batch = root/phase
            batch.mkdir()
            path = batch/"trial_001.json"
            tr.write_json(path, dict(width=640, height=360, rows=window()))
            row = dict(trial=1, prompt="blue_left", intended="blue", review="pending",
                       window=dict(start=0, stop=7), sha256=tr.digest(path))
            index["sessions"].append(dict(id=phase, phase=phase, items=[row]))
        record = json.loads(json.dumps(index))
        record.update(schema="reviewed-onsets-1", split="train", reviewer="local", fit_counts=dict(blue=3))
        for s in record["sessions"]:
            s["items"][0]["review"] = "include"
        def session(path):
            return SimpleNamespace(phase=path.name, tasks=[SimpleNamespace(skill="blue")]), CONFIG
        check = root/"review.json"
        with patch.object(tr.training_review, "build", return_value=index), \
                patch.object(tr.qa, "checked_training", side_effect=session):
            tr.write_json(check, record)
            self.assertEqual(len(tr.reviewed(check, root)), 3)
            row = record["sessions"][0]["items"][0]
            for key, value in (("intended", "other"), ("prompt", "red"), ("review", "pending"),
                               ("window", None), ("trial", 2), ("sha256", "wrong")):
                old = row[key]
                row[key] = value
                tr.write_json(check, record)
                with self.assertRaises(ValueError):
                    tr.reviewed(check, root)
                row[key] = old

    def test_matrix_rows_are_truth_and_columns_are_prediction(self):
        rows = [dict(truth=k, onset=dict(svm=k)) for k in om.CLASSES]
        rows.append(dict(truth="void", onset=dict(svm="other")))
        sc = tr.classification(rows, "svm")
        self.assertEqual(sc["correct"], 5)
        self.assertEqual(sc["recall"]["void"], .5)
        self.assertEqual(sc["matrix"][3][4], 1)
        self.assertEqual(sc["matrix"][4][3], 0)
        self.assertLess(sc["macro_f1"], 1.)
