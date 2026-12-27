"""Synthetic keypoints and local socket pairs. No camera, listener or personal data."""
import json
from pathlib import Path
import socket
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from ai_backend import red_replay as rr
from gesture_lab import joint
from tests.test_blue import FIST, frame
from tests.test_joint import CONFIG
from tests.test_purple_turn import sequence as purple
from tests.test_red2_motion import sequence


ID = b"a15e" * 8
PREFIX = b"FOCUS/2 " + ID + b" "
REQUEST = PREFIX + b"0 BEGIN\n"


def clip(rows):
    return dict(width=640, height=360, rows=rows, seconds=4., interrupted=False,
                quality=dict(missing_steps=0))


class ReplayTests(unittest.TestCase):
    def test_purple_uses_landmarks_and_cancels_other_skills(self):
        item = clip(purple("release", mirror=True))
        item.update(skill="red", label="red_hold", events=[dict(event="cancel")])
        p = rr.recognize(item, CONFIG, "purple")
        self.assertEqual(p.skill, "purple")
        self.assertGreater(p.charge_ms, 0)
        self.assertLess(p.charge_ms, p.end_ms - p.lock_ms)
        self.assertEqual(rr.recognize(item, CONFIG).charge_ms, None)
        for rows in (sequence("release"), purple("hold", mirror=True)):
            refused = rr.recognize(clip(rows), CONFIG, "purple")
            self.assertEqual(refused.skill, "purple")
            self.assertEqual(list(refused.messages())[-1][1], "CANCEL")

    def test_purple_floor_effective_charge_before_confirmation(self):
        item = clip([dict(t=.350, count=0), dict(t=1.036, count=0)])
        for charge, result in ((.619, 619), (.619999, 619), (.620, 620)):
            with patch.object(joint, "Tracker") as tracker:
                tracker.return_value.push.side_effect = [
                    dict(t=.350, event="lock", skill="purple"),
                    dict(t=1.036, event="cast", charge_s=charge, skill="purple")]
                p = rr.recognize(item, CONFIG, "purple")
                self.assertEqual(p, rr.Replay(350, 1036, result, "purple"))
        self.assertEqual(list(rr.PURPLE_DEMO.messages()),
                         [(350, "LOCK purple 350"), (1036, "CAST purple 1036 619")])

    def test_only_the_specified_training_skill_can_be_loaded(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root / "123Z_train_desk_abc"
        path.mkdir()
        (path/"session.json").write_text(json.dumps(dict(split="train", phase="train_desk")))
        (path/"trial_016.json").write_text(json.dumps(clip(purple("release", mirror=True))))
        session = SimpleNamespace(tasks=[SimpleNamespace(skill="red")]*15 + [SimpleNamespace(skill="purple")])
        with patch("gesture_lab.training_audit.checked_training", return_value=(session, CONFIG)):
            p = rr.training_replay(skill="purple", root=root)
            self.assertEqual(p.skill, "purple")
            self.assertGreater(p.charge_ms, 0)
            with self.assertRaises(ValueError):
                rr.training_replay("train_desk", 8, root=root, skill="purple")
            with self.assertRaises(ValueError):
                rr.training_replay("train_desk", 16, root=root)
        for unsupported in ("blue", "purple red", "", None):
            with self.assertRaises(ValueError):
                rr.Replay(1, 2, 1, unsupported)
            with self.assertRaises(ValueError):
                rr.training_replay(skill=unsupported, root=root)

    def test_purple_cli_uses_selected_source_without_listening(self):
        with patch.object(rr, "serve") as serve, patch("builtins.print"):
            with patch("sys.argv", ["red_replay", "--skill", "purple"]):
                rr.main()
            serve.assert_called_once_with(rr.PURPLE_DEMO, False)
            with patch("sys.argv", ["red_replay", "--skill", "purple", "--mode", "replay"]), \
                    patch.object(rr, "training_replay", return_value=rr.PURPLE_DEMO) as load:
                rr.main()
            load.assert_called_once_with("train_desk", 16, skill="purple")

    def test_recompute_charge_from_turn_not_confirmation(self):
        item = clip(sequence("release"))
        item.update(events=[dict(event="cancel")], skill="purple", expected=None)
        legacy = dict(CONFIG, rule=joint.LEGACY_VERSION)
        with patch.object(joint, "Tracker", wraps=joint.Tracker) as tracker:
            p = rr.recognize(item, legacy)
        self.assertEqual(tracker.call_args.args[2]["rule"], "joint-2")
        self.assertEqual(legacy["rule"], joint.LEGACY_VERSION)
        self.assertGreater(p.charge_ms, 0)
        self.assertLess(p.charge_ms, p.end_ms - p.lock_ms)
        self.assertEqual(len(list(p.messages())), 2)

    def test_no_cast_for_hold_wrong_skill_or_incomplete_clip(self):
        hold = clip(sequence("hold"))
        hold["events"] = [dict(event="cast", skill="red")]
        p = rr.recognize(hold, CONFIG)
        self.assertIsNotNone(p.lock_ms)
        self.assertEqual(list(p.messages())[-1], (4000, "CANCEL"))
        for item in (clip([frame(i / 30, FIST) for i in range(25)]),
                     clip([frame(i / 30, None) for i in range(25)]),
                     dict(clip(sequence("release")), interrupted=True),
                     dict(clip(sequence("release")), quality=dict(missing_steps=1))):
            p = rr.recognize(item, CONFIG)
            self.assertIsNone(p.lock_ms)
            self.assertEqual(list(p.messages()), [(p.end_ms, "CANCEL")])

    def test_bad_batches_denied_without_opening_trials(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        path = root/"123Z_train_desk_123"
        path.mkdir()
        (path/"session.json").write_text(json.dumps(dict(split="val", phase="val")))
        with patch("gesture_lab.training_audit.checked_training", side_effect=AssertionError("trial read")):
            for batch in ("test", "pilot", "val", "other", "../train_desk", "train_desk"):
                with self.assertRaises(ValueError):
                    rr.training_replay(batch, 8, root=root)
            for trial in (1, 0, -1, 34, True, 5.0):
                with self.assertRaises(ValueError):
                    rr.training_replay("train_desk", trial, root=root)

    def test_reject_wrong_timings(self):
        for fields in [(None, 100, 1), (4000, 4100, 50), (10, 4010, 30),
                       (-1, 100, 20), (50, 60, 11), (10, 5, 0), (1.5, 3, 1)]:
            with self.assertRaises(ValueError):
                rr.Replay(*fields)
        self.assertEqual(list(rr.DEMO.messages()),
                         [(350, "LOCK red 350"), (2000, "CAST red 2000 1650")])

    def exchange(self, replay, request=REQUEST):
        client, server = socket.socketpair()
        with client:
            client.settimeout(.5)
            client.sendall(request)
            with server:
                rr.session(server, replay)
            with client.makefile("rb") as incoming:
                return incoming.readlines()

    def test_ascii_lines_and_sequence(self):
        lines = self.exchange(rr.Replay(1, 5, 3))
        self.assertEqual(lines, [PREFIX + b"1 READY\n", PREFIX + b"2 LOCK red 1\n",
                                 PREFIX + b"3 CAST red 5 3\n"])
        self.assertTrue(all(ln.isascii() and len(ln) <= 160 for ln in lines))
        self.assertEqual(self.exchange(rr.Replay(None, 1))[-1], PREFIX + b"2 CANCEL\n")
        self.assertEqual(self.exchange(rr.Replay(1, 5))[-1], PREFIX + b"3 CANCEL\n")
        self.assertEqual(self.exchange(rr.Replay(1, 5, 3, "purple")),
                         [PREFIX + b"1 READY\n", PREFIX + b"2 LOCK purple 1\n",
                          PREFIX + b"3 CAST purple 5 3\n"])

    def test_malformed_begin_silently_closed(self):
        for bad in [REQUEST.replace(b"FOCUS/2", b"FOCUS/1"), REQUEST.replace(ID, ID.upper()),
                    REQUEST.replace(ID, b"a"*31), PREFIX + b"1 BEGIN\n", PREFIX + b"0  BEGIN\n",
                    REQUEST + REQUEST, b"X"*160, REQUEST[:-1] + b"\r\n"]:
            self.assertEqual(self.exchange(rr.DEMO, bad), [])

    def test_fragmented_begin_then_disconnect_cancels_pending_cast(self):
        client, server = socket.socketpair()
        with server, client:
            client.settimeout(.5)
            worker = threading.Thread(target=rr.session, args=(server, rr.DEMO))
            worker.start()
            client.sendall(REQUEST[:10])
            client.sendall(REQUEST[10:])
            with client.makefile("rb") as incoming:
                self.assertEqual(incoming.readline(), PREFIX + b"1 READY\n")
                client.shutdown(socket.SHUT_WR)
                worker.join(.5)
                self.assertFalse(worker.is_alive())
                server.shutdown(socket.SHUT_WR)
                self.assertEqual(incoming.read(), b"")

    def test_overdue_cast_is_an_error(self):
        # Pretend the computer slept for a second during the final wait.
        with patch.object(rr.time, "monotonic", side_effect=[0., 0., 0., .001, .001, .01, 1.01]):
            replies = self.exchange(rr.Replay(1, 10, 6))
        self.assertEqual(replies[-1], PREFIX + b"3 ERROR\n")
