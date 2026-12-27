"""Synthetic saved decisions for the first right-hand crossing experiment."""
import unittest

from gesture_lab.void_report import report, summary
from gesture_lab.void_trial import CAL, CASTS, TRIALS


def sample(label, start=None, fired=None, cue=1.4, blue=None, interrupted=False):
    cal = dict(ready=True, note="校准通过", right_tag="Left", mirrored=True)
    q = dict(calibration=cal, live_match=True, fired=fired is not None, start=start,
             time=fired, blue_time=blue)
    return dict(label=label, trial=1, interrupted=interrupted, cue_s=cue, seconds=4.,
                quality=q, rows=[])


class VoidReportTests(unittest.TestCase):
    def test_incomplete_and_actual_green_cue(self):
        self.assertIn("|按时释放|—|", report([]))
        entries = [sample(CAL, cue=None), sample(CASTS[0], 1.4, 1.7),
                   sample(CASTS[0], 1.35, 1.95), sample(CASTS[0], 1.4, 1.68),
                   sample(CASTS[0]), sample(CASTS[0], 1.7, 2., interrupted=True)]
        entries[1]["quality"]["live_match"] = False
        md = report(entries)
        for item in ("|按时释放|1/5|", "|提前释放|2/5|", "|未释放|1/5|", "|结印待复核|1/5|",
                     "中断 1 次，缺提示 0 次", "实时与回放不一致 1 次", "校准通过"):
            self.assertIn(item, md)
        self.assertIn("按时释放 1/5", summary(entries))

    def test_cross_fire_and_missing_cues(self):
        control = next(key for key in TRIALS if key not in (*CASTS, CAL, "seal_blue"))
        md = report([sample("seal_blue", 1.6, 1.95, blue=2.1),
                     sample(control, cue=None), sample(control, .5, .85, cue=None),
                     sample(CASTS[0], 1.7, 2.2, blue=1.8)])
        for item in ("|对照误释放|2/3|", "|对照待复核|1/3|", "缺提示 2 次",
                     "|苍回放按时触发|1/1|", "|苍动作误触无量空处|1/1|", "|其余动作误触苍|1/3|"):
            self.assertIn(item, md)

    def test_diagnostics_start_at_actual_prompt_and_exclude_unmeasured_intersections(self):
        a = sample(CASTS[0])
        a["rows"] = [dict(t=1.3, signal="strong", held=.25, crossed=True),
                     dict(t=1.4, signal="side", held=0., crossed=None),
                     dict(t=1.45, signal="side", held=0., crossed=None),
                     dict(t=1.5, signal="strong", held=.05, crossed=False)]
        self.assertIn("最长 0.050 秒，手别不符 2/3 帧|0/1|", report([a]))
