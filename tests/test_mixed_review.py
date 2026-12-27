"""Synthetic pilot round trip without a camera, a display or a user's data."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gesture_lab import mixed_review as review
from gesture_lab.mixed_data import BY_KEY, Session
from tests.test_blue import frame, INDEX, OPEN, FIST
from tests.test_joint import calibration_clips, CONFIG, PAIR, SEAL, red, purple, tilt


def samples(task):
    if task.skill in ("red", "purple"):
        motion = red("release") if task.skill == "red" else purple("release", mirror=True)
        start = round((task.steps[1][0] - .70) * 30)
        return [dict(motion[max(0, min(len(motion)-1, i-start))], t=i/30) for i in range(120)]
    result = []
    for i in range(round(task.seconds*30)):
        t = i / 30
        if task.skill == "void":
            pose = tilt(PAIR if task.key.endswith("pair") else SEAL)
            row = frame(t, OPEN if task.cancel and t >= 1.4 else pose)
        elif task.skill == "blue":
            left = task.key == "blue_left"
            angle = (-30 if left else 30) if 3.2 <= t < 4.7 else 0
            # Keep the same response time relative to the actual finish cue.
            after = round(t - task.steps[-1][0], 6)
            row = frame(t, FIST if t < 1.8 or (left and after >= .20) else OPEN, angle)
            if not left and after >= .10:
                if after >= .70:
                    row = frame(t, None)
                else:
                    for p in row["points"]:
                        p[1] += 7*(round(after*30)-2)/360
        elif task.key == "both":
            row = dict(count=2, t=t, hands=[frame(t, FIST), dict(frame(t, OPEN, mirror=True), side="Right")])
        elif task.key == "left_seal":
            row = dict(frame(t, tilt(SEAL), mirror=True), side="Right")
        else:
            row = frame(t, {"right_index": INDEX, "front": PAIR, "empty": None}[task.key])
        result.append(row)
    return result


def trial(key, rows, cues, interrupted=False, *, seconds=None):
    item = dict(width=640, height=360, quality=dict(missing_steps=len(BY_KEY[key].steps)-len(cues),
                frames=len(rows)), rows=rows, cues=cues, seconds=seconds or BY_KEY[key].seconds,
                interrupted=interrupted)
    item["events"], _ = review.replay(item, CONFIG)
    return item


class PilotReportTests(unittest.TestCase):
    def test_complete_pilot(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        s = Session.create("pilot", root)
        for clip in calibration_clips():
            s.commit(clip["rows"], 640, 360, cues=[0.])
        while not s.done:
            task = s.task
            rows = samples(task)
            cues = [0., .4] if task.cancel else [t for t, _ in task.steps]
            rec = trial(task.key, rows, cues)
            s.commit(rows, 640, 360, rec["events"], cues)
        md = review.report(Session(s.path))
        for expected in ("18/18", "按提示释放 8/8", "锁定后主动取消 2/2", "对照未触发 5/5",
                         "误锁 0 次", "误放 0 次", "实时与回放不一致 0 次", "苍方向正确 2/2",
                         "苍回正停稳 2/2", "苍按指令收招 2/2", "橙色提示到首次解除信号 +1.000"):
            self.assertIn(expected, md[:1800])

    def test_do_not_score_heldout_or_incomplete_calibration(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        for phase in ("pilot", "test", "val", "train_light"):
            with self.assertRaises(ValueError):
                review.report(Session.create(phase, root))

    def test_short_recheck_keeps_protective_cancel_separate(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        s = Session.create("recheck", root)
        for clip in calibration_clips():
            s.commit(clip["rows"], 640, 360, cues=[0.])
        while not s.done:
            task = s.task
            rows = samples(task)
            if task.key == "cancel_pair":
                rows = [r if r["t"] < 1.4 else frame(r["t"], None) for r in rows]
            cues = [0., .40] if task.cancel else [t for t, _ in task.steps]
            item = trial(task.key, rows, cues, seconds=task.seconds)
            s.commit(rows, 640, 360, item["events"], cues)
        md = review.report(Session(s.path))
        for line in ("短测复核", "7/7", "阻止施法 2/2", "主动取消 1/2", "保护取消",
                     "苍回正停稳 2/2", "苍按指令收招 2/2", "实时与回放不一致 0 次"):
            self.assertIn(line, md)

    def test_late_stop_and_timeout_are_diagnostic_only(self):
        task = BY_KEY["blue_right"]
        rows = samples(task)
        # Shift the return to neutral close to the finish cue. Keep holding
        # the hand still until the end. No lowering event can be inferred.
        for i, r in enumerate(rows):
            if r["t"] >= 4.5:
                rows[i] = frame(r["t"], OPEN, 30 if r["t"] < 5.6 else 0)
        item = trial(task.key, rows, [t for t, _ in task.steps])
        score = review.assess(task, item, CONFIG)
        self.assertIn("连续零速", " ".join(score["notes"]))
        self.assertIn("窗口超时收招", score["blue"]["finish"])
        self.assertTrue(score["blue"]["armed"])
        self.assertFalse(score["blue"]["stopped"])
        self.assertFalse(score["blue"]["expected_end"])

    def test_wrong_cue_or_loss_does_not_count_as_cancel(self):
        task = BY_KEY["cancel_pair"]
        rows = samples(task)
        lost = [r if r["t"] < 1.4 else frame(r["t"], None) for r in rows]
        for item, want in [(trial(task.key, lost, [0., .45]), "跟踪中断"),
                           (trial(task.key, rows, [0., 1.6]), "提前解除待核"),
                           (trial(task.key, rows, [0.]), "缺提示"),
                           (trial(task.key, rows, [0., .45], True), "中断"),
                           (trial(task.key, samples(BY_KEY["void_pair"]), [0., .4]), "误放")]:
            score = review.assess(task, item, CONFIG)
            self.assertFalse(score["ok"])
            self.assertEqual(score["result"], want)

    def test_controls_need_relevant_observations_and_agreement(self):
        rows = samples(BY_KEY["empty"])
        for key in ("both", "front", "right_index", "left_seal"):
            task = BY_KEY[key]
            item = trial(key, rows, [0.])
            self.assertEqual(review.assess(task, item, CONFIG)["result"], "对照证据不足")
            item["events"].clear()
            self.assertEqual(review.assess(task, item, CONFIG)["result"], "需复核")
