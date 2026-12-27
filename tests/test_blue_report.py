"""Synthetic event streams only. No camera or saved participant data."""
import unittest
from gesture_lab.blue_report import report
from gesture_lab.blue_trial import TITLES, stages, seconds


def attempt(label, axis=0., cast=1.8, end=6.4, reason="fist"):
    rows = []
    for i in range(round(seconds(label)*20)):
        t = i/20
        state = "idle" if t < .3 else "armed"
        event = "arm" if t == .3 else None
        if cast is not None and t >= cast:
            state = "active"
            event = "cast" if t == cast else None
            if end is not None and t >= end:
                state = "ended"
                event = "end" if t == end else None
        rows.append(dict(t=t, event=event, state=state, axis=axis if 3.4<=t<4.8 else 0.,
                         reason=reason if event=="end" else None, tracked=state=="active"))
    return dict(label=label, trial=1, title=TITLES[label], cues=list(stages(label)),
                rows=rows, seconds=seconds(label), interrupted=False, live_match=True)


class BlueReportTests(unittest.TestCase):
    def test_direction_drift_and_exit_modes(self):
        md = report([attempt("left_soft", -.3), attempt("right_soft", .4, reason="lost"),
                     attempt("right_hard", -.8), attempt("left_hard", -.9, reason="lower"),
                     attempt("center"), attempt("translate", .2)], {})
        for item in ("|按时释放|6/6|", "|移动方向符合当前画面约定|3/4|", "|已移动后回正停住|4/4|",
                     "|保持或平移时无漂移|1/2|", "|按时释放后按提示握拳结束|4/4|",
                     "|按时释放后检出放下手并结束|1/2|", "|放下手提示后仅丢失跟踪|1/2|",
                     "|-30%|", "|+40%|"):
            self.assertIn(item, md)

    def test_pairs_compare_magnitudes_regardless_of_mirror(self):
        md = report([attempt("left_soft", .2), attempt("left_hard", .7, reason="lower"),
                     attempt("right_soft", -.5, reason="lower"), attempt("right_hard", -.4)], {})
        self.assertIn("|同侧两档均有同向输出且多倾更快|1/2|",md)
        self.assertIn("|移动方向符合当前画面约定|0/4|",md)

    def test_untracked_zero_never_counts_as_stopped(self):
        a=attempt("left_soft", -.6)
        for r in a["rows"]:
            if r["t"]>5:
                r["tracked"]=False
        md=report([a, attempt("left_soft", -.4,end=5.)], {})
        self.assertIn("|已移动后回正停住|0/2|", md)
        self.assertIn("|按时释放后按提示握拳结束|1/2|", md)
        self.assertIn("提前结束", md)

    def test_interrupted_missing_early_late_negative_and_calibration(self):
        end=attempt("left_open")
        end["interrupted"]=True
        bad=attempt("right_soft")
        bad["cues"].pop()
        md=report([attempt("cal_open",cast=None), attempt("cal_fist",cast=None), end, bad,
                   attempt("hold",cast=None),attempt("direct",cast=1.),attempt("purple",cast=None),
                   attempt("center",cast=1.),attempt("center",cast=3.),attempt("center",cast=None)],
                  dict(ready=True,right_tag="Left",fist_tag="Right"))
        for expected in ("中断 1 次，缺提示 1 次", "|按时释放|0/3|", "|过晚释放|1/3|",
                         "|提前释放|1/3|", "|对照误释放|1/3|", "左右手标签不同", "未释放"):
            self.assertIn(expected,md)
