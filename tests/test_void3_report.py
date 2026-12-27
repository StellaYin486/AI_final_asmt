"""Offline scoring checks for the side-on lock, release and cancellation experiment."""
import unittest

from gesture_lab.void3 import LOCK_S, VOICE_S
from gesture_lab.void3_report import report, summary
from gesture_lab.void3_trial import CAL, CASTS, CANCELS, TRIALS

CONTROL = next(k for k in TRIALS if k not in (CAL, *CASTS, *CANCELS))


def sample(label, lock=2., *, cast=None, cancel=None, reason=None, cue=1.4, preposed=False):
    cal = dict(ready=True, note="校准记录")
    q = dict(calibration=cal, live_match=True, preposed=preposed, lock=lock,
             time=cast, cancel=cancel, reason=reason, fired=cast is not None)
    rows = [dict(t=2.+i/30, signal="match") for i in range(20)]
    if cast is not None:
        rows.append(dict(t=cast, signal="match"))
    return dict(label=label, trial=1, interrupted=False, cue_s=cue, seconds=5.25,
                quality=q, rows=rows)


class HoldReportTests(unittest.TestCase):
    def test_empty_and_partial_batches_and_preposed_latency(self):
        self.assertIn("|目标动作按时释放|—|", report([]))
        entries = [sample(CAL, None, cue=None),
                   sample("hold_cross", 1.4+LOCK_S, cast=1.4+LOCK_S+VOICE_S, preposed=True),
                   sample("hold_pair", cast=2.+VOICE_S), sample("hold_pair", None)]
        md = report(entries)
        for text in ("校准记录", "|目标动作锁定|2/3|", "|交叉按时释放|1/1|", "|并指按时释放|1/2|",
                     "提前摆好", "未锁定", "0.600　共 1 次"):
            self.assertIn(text, md)
        self.assertIn("目标动作按时释放 2/3", summary(entries))

    def test_output_must_have_strong_evidence_and_meet_both_clocks(self):
        entries = [sample(CASTS[0], cast=2.+VOICE_S-.02),
                   sample(CASTS[0], cast=2.+VOICE_S, cue=1.9),
                   sample(CASTS[0], cast=5.25),
                   sample(CASTS[0], cast=2.+VOICE_S),
                   sample(CASTS[0], cancel=2.35, reason="lost")]
        entries[3]["rows"][-1]["signal"] = "weak"
        md = report(entries)
        self.assertIn("|目标动作按时释放|0/5|", md)
        self.assertIn("锁定后未释放", md)
        self.assertIn("锁定异常", md)
        self.assertIn("释放异常", md)

    def test_intentional_release_only_between_lock_and_end(self):
        entries = [sample(CANCELS[0], cancel=t, reason="released") for t in (2.4, 2., 5.25)]
        entries += [sample(CANCELS[1], cancel=2.45, reason=r) for r in ("timeout", "lost", "switched")]
        entries += [sample(CANCELS[0], cast=2.+VOICE_S, cancel=2.4, reason="released"),
                    sample(CANCELS[0], None, cancel=2.4, reason="released")]
        md = report(entries)
        self.assertIn("|主动取消成功|1/8|", md)
        self.assertIn("|取消时误释放|1/8|", md)

    def test_incomplete_controls_cannot_hide_false_positives(self):
        entries = [sample(CONTROL, cast=2.+VOICE_S, cue=None), sample(CONTROL),
                   sample(CONTROL, None), sample(CASTS[0], cast=2.+VOICE_S)]
        entries[1]["interrupted"] = True
        entries[2]["rows"] = [dict(t=2., signal="missing")]
        entries[3]["quality"]["live_match"] = False
        md = report(entries)
        for text in ("|对照误锁定|2/3|", "|对照误释放|1/3|", "|对照观测不足或待复核|3/3|",
                     "|目标动作按时释放|0/1|", "中断 1 次，缺提示 1 次，回放不一致 1 次"):
            self.assertIn(text, md)

    def test_control_observation_requires_continuity(self):
        absent, observed = sample(CONTROL, None), sample(CONTROL, None)
        absent["rows"] = [dict(t=t, signal="released") for t in (1.5, 1.6, 1.7, 3., 3.1)]
        observed["rows"] = [dict(t=1.5+i/30, signal="side") for i in range(12)]
        self.assertIn("|对照观测不足或待复核|1/2|", report([absent, observed]))
