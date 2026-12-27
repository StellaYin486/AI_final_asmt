"""No live hardware. Synthetic trajectories enter exactly the same tracker as a pilot."""
import json
import unittest

from gesture_lab import joint, void3
from tests.test_blue import frame, OPEN, FIST
from tests.test_purple_turn import sequence as purple
from tests.test_red2_motion import sequence as red
from tests.test_void3 import tilt, PAIR, SEAL


def calibration_clips(mirror=True, right="Left"):
    clips = []
    for i, key in enumerate(joint.CAL):
        pose = FIST if i == 1 else OPEN
        side = right if i != 2 else ("Left" if right == "Right" else "Right")
        rows = [dict(frame(k/30, pose, mirror=(mirror == (i == 2))), side=side) for k in range(30)]
        clips.append(dict(label=key, width=640, height=360, rows=rows))
    return clips


CONFIG = joint.calibration(calibration_clips())


def stream(rows, **kwargs):
    tr = joint.Tracker(640, 360, CONFIG, **kwargs)
    events = [e for row in rows if (e := tr.push(row))]
    return tr, events


class JointTest(unittest.TestCase):
    def test_incremental_calibration_and_label_inversion(self):
        for mirror in (True, False):
            for side in ("Right", "Left"):
                clips = calibration_clips(mirror, side)
                for count in range(4):
                    cfg = joint.calibration(clips[:count])
                    self.assertTrue(cfg["valid"])
                    self.assertEqual(cfg["ready"], count == 3)
                    if count != 3:
                        with self.assertRaises(ValueError):
                            joint.Tracker(640,360,cfg)
                self.assertEqual(cfg["right_tag"], side)
                self.assertEqual(cfg["mirrored"], mirror)
                tr = joint.Tracker(640, 360, cfg)
                for i in range(25):
                    tr.push(dict(frame(i/30, FIST if i < 12 else OPEN, mirror=not mirror), side=side))
                self.assertEqual(tr.state, "active")

    def test_bad_calibration(self):
        for edit in (dict(interrupted=True), dict(rows=[]),
                     dict(rows=calibration_clips()[0]["rows"]), dict(label="cal_fist")):
            clips = calibration_clips()
            clips[2].update(edit)
            cfg = joint.calibration(clips)
            self.assertFalse(cfg["ready"] or cfg["valid"])
        with self.assertRaises(ValueError):
            joint.Tracker(640, 360, dict(CONFIG, left_tag=CONFIG["right_tag"]))

    def test_all_four_produce_one_lock_and_one_cast(self):
        for name, rows in [("red", red("release")), ("purple", purple("release", mirror=True)),
                           ("blue", [frame(i/30, FIST if i < 15 else OPEN) for i in range(31)]),
                           ("void", [frame(i/30, tilt(SEAL)) for i in range(80)])]:
            with self.subTest(skill=name):
                tracker, events = stream(rows)
                self.assertEqual([e["event"] for e in events if e["event"] != "axis"], ["lock","cast"])
                self.assertEqual({e["skill"] for e in events}, {name})
                self.assertEqual([e["seq"] for e in events], list(range(1, len(events)+1)))
                self.assertEqual(json.loads(json.dumps(events, allow_nan=False)), events)
                self.assertGreater(events[1]["charge_s"], 0)
                if name != "blue":
                    self.assertIsNone(tracker.close(6.))
                    self.assertIsNone(tracker.push(rows[-1]))

    def test_classifier_cannot_see_task_or_override_temporal_gate(self):
        seen = []
        def predict(window):
            seen.extend(window)
            return "blue"
        rows = [dict(row, expected="red", label="red", event="cast", fired=True,
                     lock=0., axis=1.) for row in red("release")]
        self.assertEqual(stream(rows, classify=predict)[1], [])
        self.assertTrue(seen)
        self.assertTrue(all(set(r) == {"t","count","raw_count","points","side"} for r in seen))
        self.assertEqual(stream(rows, classify=lambda _: "red")[0].state, "cast")
        self.assertEqual(stream(red("hold"), classify=lambda _: "red")[0].state, "locked")

    def test_wrong_hand_never_arms_and_cannot_take_over(self):
        for seq in [red("release"), purple("release", mirror=True)]:
            self.assertEqual(stream([dict(r, side="Left") for r in seq])[1], [])
            _, events = stream([dict(r, side="Left") if r["t"] > .56 else r for r in seq])
            self.assertEqual([e["event"] for e in events], ["lock","cancel"])
        seq = red("hold")
        _, events = stream([dict(r, side="Right" if i%2 else "Left") for i,r in enumerate(seq)])
        self.assertFalse(events)

    def test_cancel_repeat_and_never_swap_skills(self):
        rows = red("hold")[:16] + purple("release", mirror=True)[16:]
        tr, events = stream(rows)
        self.assertEqual([(e["skill"],e["event"]) for e in events], [("red","lock"),("red","cancel")])
        self.assertIsNone(tr.close(4.))
        tr, _ = stream(red("release")[:15])
        self.assertEqual(tr.close(.5, "cancel")["event"], "cancel")
        self.assertFalse(any(tr.push(r) for r in red("release")[15:]))

    def test_late_arm_gets_a_full_new_window(self):
        for seq in (red("release"), purple("release", mirror=True)):
            tr, events = stream([dict(r,t=3.52+r["t"]) for r in seq])
            self.assertEqual(tr.state, "cast")
            self.assertLess(events[0]["t"], 4.)
            self.assertGreater(events[1]["t"], 4.)
            _, events = stream([dict(r,t=3.9+r["t"]) for r in seq])
            self.assertEqual([(e["event"],e["skill"]) for e in events], [("cancel",None)])

    def test_interrupted_purple_onset_not_used(self):
        seq = purple("hold", mirror=True)
        opened = purple("release", mirror=True)[-1]
        for i in (14, 30, 31, 32):
            seq[i] = dict(opened, t=seq[i]["t"])
        _, events = stream(seq)
        self.assertEqual(events[-1]["event"], "cast")
        self.assertAlmostEqual(events[-1]["charge_s"], seq[30]["t"]-events[0]["t"])

    def test_void_hold_length_and_deliberate_cancel(self):
        rows = [frame(i/30, tilt(PAIR) if i<48 else OPEN) for i in range(90)]
        self.assertEqual(void3.VOICE_S, 1.)
        self.assertEqual(stream(rows, voice_s=1.)[0].state, "cast")
        tr, ev = stream(rows)
        self.assertEqual((tr.state, ev[-1]["reason"]), ("cancelled","released"))
        rows = [frame(i/30, tilt(SEAL if i%2 else PAIR)) for i in range(90)]
        tr, ev = stream(rows)
        self.assertAlmostEqual(ev[0]["t"], .30)
        self.assertAlmostEqual(ev[1]["t"] - ev[0]["t"], 1.5)
        rows[54] = frame(54/30, None)
        self.assertGreater(stream(rows)[1][-1]["t"], 1.8)

    def test_two_hands_suppress_lock_and_steering_chooses_unique_right(self):
        hand = (frame(0, OPEN, 40)["points"], "Left")
        other = (frame(0, FIST, mirror=True)["points"], "Right")
        self.assertFalse(stream([joint.observation(i/30, [other,hand]) for i in range(100)])[1])
        tr, _ = stream([frame(i/30, FIST if i<15 else OPEN) for i in range(30)])
        for i in range(30, 148):
            event = tr.push(joint.observation(i/30, [other,hand] if i%2 else [hand,other]))
        self.assertTrue(event["tracked"] and event["axis"] > 0)
        event = tr.push(joint.observation(148/30, [hand,hand]))
        self.assertEqual((event["axis"],event["tracked"]), (0.,False))
        for i in range(149, 162):
            if event["event"] != "end":
                event = tr.push(joint.observation(i/30, []))
        self.assertEqual(event["event"], "end")
        self.assertIsNone(tr.close(6., "cancel"))

    def test_axis_and_zero_and_cancellation(self):
        rows = [frame(i/30, FIST if i<15 else OPEN, angle=-35 if i>35 else 0) for i in range(160)]
        for invert in (True,False):
            tr, events = stream(rows, invert_x=invert)
            self.assertTrue(all(e["axis"] == 0 and e["tracked"] for e in events[2:8]))
            self.assertGreater(events[-1]["t"], 4.)
            self.assertEqual(events[-1]["axis"]>0,invert)
            self.assertEqual(tr.close(5.4,"cancel")["event"], "end")
            self.assertIsNone(tr.push(frame(5.5,OPEN)))

    def test_invalid_or_stale_frames(self):
        tr, _ = stream([frame(.05, None)])
        for t in (float("inf"),float("nan"),-.1,.05,.01):
            with self.assertRaises(ValueError):
                tr.push(frame(t, OPEN))
        for i in range(1, 30):
            row = frame(i/10, tilt(SEAL))
            row["points"][0][0] = float("nan")
            self.assertIsNone(tr.push(row))
        self.assertEqual(tr.close(3.3, "interrupted")["reason"], "interrupted")
