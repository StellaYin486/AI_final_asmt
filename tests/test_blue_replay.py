"""Synthetic Blue streams and socket pairs only. No camera, listener or personal data."""
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ai_backend import blue_replay as br
from gesture_lab import joint, mixed_data as md
from gesture_lab.session import save_json
from tests.test_joint import CONFIG, calibration_clips
from tests.test_mixed_review import samples


def action(key):
    task = next(t for t in md.plan("train_desk") if t.key == key)
    return dict(width=640, height=360, rows=samples(task), seconds=task.seconds, interrupted=False,
                quality=dict(missing_steps=0))


def start():
    return [dict(t=.3, event="lock", skill="blue"), dict(t=1.2, event="cast", skill="blue", charge_s=.9)]


def axis(t, value=.4, tracked=True):
    return dict(t=t, event="axis", skill="blue", axis=value, tracked=tracked)


class BlueReplayTests(unittest.TestCase):
    def test_demo_reverses_after_four_seconds(self):
        plan = br.demo()
        self.assertEqual((plan.lock_ms, plan.cast_ms, plan.charge_ms, plan.end_ms), (300, 1200, 900, 6500))
        self.assertEqual(len(plan.axes), 158)
        last = plan.cast_ms
        for t, value, tracked in plan.axes:
            self.assertIn(t - last, (33, 34))
            self.assertTrue(tracked)
            self.assertEqual(value, -500 if 1800 <= t < 3300 else 500 if 4300 <= t < 5800 else 0)
            last = t
        self.assertEqual(list(plan.messages())[-1], (6500, "END blue 6500"))

    def test_synthetic_direction_return_and_termination(self):
        for key, sign, reason in [("blue_left", -1, "fist"), ("blue_right", 1, "lower")]:
            clip = action(key)
            clip.update(events=[dict(event="cancel")], skill="red", expected="purple")
            cfg = dict(CONFIG, rule="joint-1")
            with patch.object(joint, "Tracker", wraps=joint.Tracker) as tracker:
                p = br.recognize(clip, cfg)
            self.assertEqual(tracker.call_args.args[2]["rule"], "joint-2")
            self.assertEqual(cfg["rule"], "joint-1")
            self.assertEqual(p.reason, reason)
            self.assertTrue(any(t > 4000 and x * sign > 0 for t, x, _ in p.axes))
            self.assertTrue(any(t > 5100 and x == 0 and tracked for t, x, tracked in p.axes))
            self.assertTrue(all(x == 0 for t, x, tracked in p.axes if not tracked))
            self.assertGreater(p.end_ms, 6000)

    def test_same_millisecond_and_12_second_limit(self):
        events = start() + [axis(1.2001), axis(1.23), axis(1.2305), axis(1.27, tracked=False),
                            axis(13.1999, -1.), axis(13.2001), axis(13.25)]
        p = br._build(events, 14.)
        self.assertEqual(p.axes, ((1230, 400, True), (1270, 0, False), (13199, -1000, True)))
        self.assertEqual(p.end_ms, 13200)
        self.assertEqual(p.end_ms - p.cast_ms, 12000)
        events = start() + [axis(1.3001), dict(t=1.3005, skill="blue", event="end", reason="fist")]
        p = br._build(events, 3.)
        self.assertEqual(p.axes, ())
        self.assertEqual(p.end_ms, 1300)

    def test_bad_data_cannot_generate_axis_or_cast(self):
        for axes in (((1200, 0, True),), ((1201, 1, False),), ((1300, 0, True),),
                     ((1210, 900, True), (1210, 0, True)), ((1201, 1001, True),)):
            with self.assertRaises(ValueError):
                br.Replay(300, 1200, 900, 1300, axes)
        with self.assertRaises(ValueError):
            br.Replay(300, 1200, 900, 13201)
        with self.assertRaises(ValueError):
            br._build(start()+[axis(1.33, float("nan"))], 2.)
        for clip in (dict(action("blue_left"), interrupted=True), action("red_cast")):
            p = br.recognize(clip, CONFIG)
            self.assertIsNone(p.cast_ms)
            self.assertEqual(list(p.messages())[-1][1], "CANCEL")

    def test_session_only_reads_desk_calibration_and_requested_clip(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        s = md.Session.create("train_desk", root)
        for c in calibration_clips():
            s.commit(c["rows"], 640, 360, cues=[0.])
        n = next(i for i, task in enumerate(s.tasks, 1) if task.key == "blue_left")
        save_json(s.path/f"trial_{n:03}.json",
                  dict(action("blue_left"), schema=md.VERSION, session=s.path.name, trial=n, label="blue_left",
                       phase="train_desk", split="train", skill="blue"))
        p = br.training_replay(n, root=root)
        self.assertEqual(p.reason, "fist")
        other = next(i for i, task in enumerate(s.tasks, 1) if task.skill == "purple")
        for invalid in (other, 0, 3, 34, None, False):
            with self.assertRaises(ValueError):
                br.training_replay(invalid, root=root)
        with patch("gesture_lab.session.load_json", return_value=dict(phase="train_desk", split="test")) as read:
            with self.assertRaises(ValueError):
                br.training_replay(n, root=root)
            read.assert_called_once_with(s.path/"session.json")

    def test_socket_sequence_and_cancel(self):
        prefix = b"FOCUS/2 " + b"d" * 32 + b" "
        for p, expected in (
            (br.Replay(1, 2, 1, 8, ((3, -750, True), (4, 500, True), (5, 0, True), (6, 0, False))),
             ["LOCK blue 1", "CAST blue 2 1", "AXIS blue 3 -750 1", "AXIS blue 4 500 1",
              "AXIS blue 5 0 1", "AXIS blue 6 0 0", "END blue 8"]),
            (br.Replay(1, None, None, 5), ["LOCK blue 1", "CANCEL"])):
            client, server = socket.socketpair()
            with client:
                client.settimeout(.5)
                client.sendall(prefix + b"0 BEGIN\n")
                with server:
                    br.session(server, p)
                with client.makefile("rb") as stream:
                    self.assertEqual(stream.readlines(),
                                     [prefix + f"{i} {message}\n".encode("ascii")
                                      for i, message in enumerate(["READY", *expected], 1)])
