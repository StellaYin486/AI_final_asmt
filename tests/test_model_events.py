"""Whole-action comparisons on synthetic keypoints. No camera or real clips."""
import json
import unittest
from unittest.mock import patch

from gesture_lab import joint, model_events
from gesture_lab.mixed_data import plan
from tests.test_blue import FIST, OPEN, frame
from tests.test_joint import CONFIG, purple
from tests.test_mixed_review import samples


TASKS = {task.key: task for task in plan("train_desk")}


def trial(name, rows=None, cues=None):
    task = TASKS[name]
    if cues is None:
        cues = [t for t, _ in task.steps]
    item = dict(width=640, height=360, rows=samples(task) if rows is None else rows,
                cues=cues, interrupted=False, seconds=task.seconds,
                quality=dict(missing_steps=len(task.steps) - len(cues)))
    return task, item


class ModelEventTests(unittest.TestCase):
    def test_causal_gate_and_leakage_guard(self):
        task, item = trial("purple_cast")
        expected = model_events.assess(task, item, CONFIG)
        self.assertTrue(expected["timely"])
        self.assertEqual(json.loads(json.dumps(expected, allow_nan=False)), expected)
        item.update(label="red_hold", expected="blue", events=[dict(event="lock", skill="blue")])
        for r in item["rows"]:
            r.update(predicted="red", event="lock", decision_ms=10., label="red_hold")
        windows = []

        def approve(window):
            for r in window:
                self.assertEqual(set(r), {"t", "count", "side", "points", "raw_count"})
                self.assertLessEqual(r["t"], expected["lock_s"])
            windows.append(window)
            return "purple"

        self.assertEqual(model_events.assess(task, item, CONFIG, approve), expected)
        self.assertEqual(len(windows), 1)
        self.assertLessEqual(windows[0][-1]["t"] - windows[0][0]["t"], joint.SIDE_WINDOW + joint.EPS)
        rejected = model_events.assess(task, item, CONFIG, lambda _: "red")
        self.assertIsNone(rejected["lock"])
        self.assertIsNone(rejected["cast"])
        self.assertFalse(rejected["timely"])

    def test_legacy_config_does_not_reproduce_historical_error(self):
        motion = purple("release", mirror=True)
        rows = [dict(r, side=CONFIG["right_tag"]) if r["t"] > 1.03 else r for r in motion]
        task, item = trial("purple_cast", rows, [0., .8])
        cfg = dict(CONFIG, rule=joint.LEGACY_VERSION)
        out = model_events.assess(task, item, cfg)
        self.assertTrue(out["timely"])
        self.assertEqual(cfg["rule"], joint.LEGACY_VERSION)
        self.assertEqual((out["lock"], out["cast"]), ("purple", "purple"))
        # Put the prompt during confirmation, after the onset of this cast.
        item["cues"][1] = out["cast_s"] - .01
        early = model_events.assess(task, item, cfg)
        self.assertTrue(early["early"])
        self.assertFalse(early["timely"])
        self.assertFalse(early["wrong_cast"])

    def test_observed_false_cast_and_missing_prompt_are_kept(self):
        task, item = trial("red_cast")
        self.assertTrue(model_events.assess(task, item, CONFIG)["timely"])
        item["quality"]["missing_steps"] = 1
        result = model_events.assess(task, item, CONFIG)
        self.assertTrue(result["incomplete"])
        self.assertFalse(result["timely"])
        self.assertEqual(result["cast"], "red")
        other, wrong = trial("purple_hold", item["rows"])
        out = model_events.assess(other, wrong, CONFIG)
        self.assertTrue(out["wrong_cast"] and out["wrong_lock"])
        self.assertFalse(out["held"] or out["timely"] or out["correct_lock"])

    def test_timeout_hold_and_interrupted_recording(self):
        rows = [frame(i/30, FIST) for i in range(120)]
        task, item = trial("blue_hold", rows)
        out = model_events.assess(task, item, CONFIG)
        self.assertTrue(out["held"] and out["correct_lock"])
        self.assertFalse(out["timely"])
        self.assertEqual(out["reason"], "timeout")
        out = model_events.assess(task, dict(item, interrupted=True), CONFIG)
        self.assertTrue(out["incomplete"])
        self.assertFalse(out["held"])
        self.assertIsNone(out["reason"])

    def test_void_voice_active_protected_or_unarmed(self):
        task, item = trial("void_pair")
        out = model_events.assess(task, item, CONFIG)
        self.assertTrue(out["timely"])
        self.assertGreaterEqual(out["cast_s"] - out["lock_s"], joint.VOICE_S - joint.EPS)
        task, item = trial("cancel_pair")
        out = model_events.assess(task, item, CONFIG)
        self.assertTrue(out["active_cancel"])
        self.assertFalse(out["protected_cancel"] or out["timely"])
        missing = [r if r["t"] < 1.4 else frame(r["t"], None) for r in item["rows"]]
        out = model_events.assess(task, dict(item, rows=missing), CONFIG)
        self.assertTrue(out["protected_cancel"])
        self.assertFalse(out["active_cancel"])
        out = model_events.assess(task, item, CONFIG, lambda _: "other")
        self.assertFalse(out["protected_cancel"] or out["active_cancel"] or out["correct_lock"])
        self.assertIsNone(out["cast_s"])
        early = model_events.assess(task, dict(item, cues=[0., 1.6]), CONFIG)
        self.assertFalse(early["active_cancel"] or early["protected_cancel"])

    def test_blue_timing_and_control_are_separate(self):
        for key in ("blue_left", "blue_right"):
            task, item = trial(key)
            out = model_events.assess(task, item, CONFIG)
            self.assertTrue(out["timely"] and out["blue_sign"] and out["blue_stopped"])
            self.assertTrue(out["blue_ended"])
            cues = item["cues"].copy()
            cues[2] = out["cast_s"] - .01
            late = model_events.assess(task, dict(item, cues=cues), CONFIG)
            self.assertTrue(late["late"])
            self.assertFalse(late["timely"])
        rows = [frame(i/30, OPEN if 2 <= i/30 < 5.5 else FIST) for i in range(210)]
        task, item = trial("blue_center", rows)
        out = model_events.assess(task, item, CONFIG)
        self.assertTrue(out["timely"] and out["blue_stable"] and out["blue_ended"])
        rows[100] = frame(rows[100]["t"], None)
        gap = model_events.assess(task, item, CONFIG)
        self.assertTrue(gap["timely"])
        self.assertFalse(gap["blue_stable"])

    def test_duplicates_are_never_successes(self):
        task, item = trial("red_cast")
        events, timeline = model_events._replay(item, CONFIG, None)
        with patch.object(model_events, "_replay", return_value=(events + [events[-1]], timeline)):
            out = model_events.assess(task, item, CONFIG)
        self.assertTrue(out["duplicate"])
        self.assertFalse(out["timely"])
