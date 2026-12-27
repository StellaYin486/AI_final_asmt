"""Second-round scoring on synthetic timelines. No device or saved data."""
import unittest

from gesture_lab.blue_report import _score, report


def turn(label="left_soft", speed=-.5, stop=8.6):
    rows = []
    for i in range(230):
        t = i/20
        state = "armed" if t < 1.8 else "active" if t < 9.4 else "ended"
        rows.append(dict(t=t, event={.25:"arm", 1.8:"cast", 9.4:"end"}.get(t),
                         state=state, tracked=state=="active", reason="fist",
                         axis=speed if 3.3 <= t < stop else 0.))
    return dict(label=label, trial=1, title=label, cues=[1.25, 2.9, 5.9, 8.9],
                rows=rows, seconds=11.5, interrupted=False, live_match=True)


class SecondBlueReportTests(unittest.TestCase):
    def test_last_hold_and_latency(self):
        a = turn()
        score = _score(a, second=True)
        self.assertTrue(score["stopped"])
        self.assertAlmostEqual(score["stop_latency"], 2.70)
        self.assertIn("|2.700|", report([a], {}, second=True))
        self.assertFalse(_score(turn(stop=8.65), second=True)["stopped"])
        self.assertFalse(_score(turn(speed=0), second=True)["stopped"])
        # Restart the hold after a late wobble, without backdating it.
        a = turn(stop=6.8)
        a["rows"][160]["axis"] = -.3
        self.assertAlmostEqual(_score(a,second=True)["stop_latency"], 8.05-5.9)

    def test_tracking_gaps_early_end_and_inactive_zero(self):
        for why in ("untracked", "premature", "inactive", "truncated", "gap"):
            with self.subTest(why):
                a = turn()
                late = a["rows"][174]  # 8.70 s
                if why=="untracked":
                    late["tracked"]=False
                elif why=="premature":
                    late["event"]="end"
                elif why=="inactive":
                    late["state"]="ended"
                elif why=="truncated":
                    a["rows"]=a["rows"][:175]
                else:
                    del a["rows"][174:176]
                score=_score(a, second=True)
                self.assertFalse(score["stopped"])
                self.assertIsNone(score["stop_latency"])

    def test_speed_gap_direction_and_missing_pairs(self):
        labels=["left_soft","left_hard","right_soft","right_hard"]
        actions=[turn(label, speed) for label,speed in zip(labels,[-.6,-.7,.5,.59])]
        key="|同侧多倾同向提速至少 10 个百分点|"
        self.assertIn(key+"1/2|", report(actions, {}, second=True))
        actions[3]["interrupted"]=True
        md=report(actions, {}, second=True)
        self.assertIn(key+"1/1|",md)
        self.assertIn("右侧缺少完整试次",md)
        for speed in (0., .9):
            actions[1]=turn("left_hard", speed)
            self.assertIn(key+"0/1|",report(actions,{},second=True))
        self.assertIn(key+"—|",report([],{},second=True))
