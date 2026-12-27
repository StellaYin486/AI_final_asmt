"""Offline checks for the Void range. Synthetic gestures and logs only."""
from pathlib import Path
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

from ai_backend import red_replay as rr
from gesture_lab import joint
from tests import void_range
from tests.test_blue import OPEN, frame
from tests.test_joint import CONFIG
from tests.test_void3 import PAIR, SEAL, tilt


def clip(pose=SEAL, release=False):
    rows = [frame(k/30, OPEN if release and k >= 29 else tilt(pose)) for k in range(90)]
    return dict(width=640, height=360, rows=rows, seconds=3., interrupted=False,
                quality=dict(missing_steps=0), events=[dict(event="cancel")], label="red_cast")


def client_log():
    lines = ["Void practice=True"] + ["tML routed G=True"] * 5
    for n in range(1, 5):
        active = int(n in (1, 3, 4))
        lines.append(f"voidEnd={n} shots={max(1, n-1)} active=False life=25/25 recognition=1.00 "
                     f"speed={active}.00 frozen={240 * active} drift=0.00 bullet={active} "
                     f"shattered={active} resumed={active} energy=1.00 walked={18*active} friendlyTravel={612*active}")
        lines.append(f"normal={n} world=30 ui=30")
    return "\n".join([*lines, "Finished void practice=False active=False"])


class VoidReplayTests(unittest.TestCase):
    def test_cross_and_pair_hold_for_full_joint_voice_after_lock(self):
        for pose in (PAIR, SEAL):
            p = rr.recognize(clip(pose), dict(CONFIG, rule="joint-1"), "void")
            self.assertEqual(p, rr.Replay(300, 1800, 1500, "void"))
            self.assertEqual(list(p.messages()), [(300, "LOCK void 300"), (1800, "CAST void 1800 1500")])

    def test_open_hand_cancels_and_cannot_restart_same_request(self):
        item = clip(release=True)
        item["events"] = [dict(event="cast", skill="void")]
        p = rr.recognize(item, CONFIG, "void")
        self.assertEqual(p.lock_ms, 300)
        self.assertLess(p.end_ms, 1800)
        self.assertIsNone(p.charge_ms)
        self.assertEqual(list(p.messages())[-1], (p.end_ms, "CANCEL"))
        self.assertEqual(rr.recognize(clip(), CONFIG, "red").lock_ms, None)

    def test_wire_hold_boundary_and_short_rejection(self):
        for lock, end, charge in ((300, 1799, 1499), (300, 1800, 1499), (300, 1810, 1500)):
            with self.assertRaises(ValueError):
                rr.Replay(lock, end, charge, "void")
        # Binary cancellation error at 1.5 s must not shorten a confirmed seal.
        for end, duration, expected in [(1.8, 1.4999999999999998, 1500),
                                        (1.799999, 1.499999, None), (1.8345, 1.5345, 1534)]:
            with patch.object(joint, "Tracker") as tracker:
                tracker.return_value.push.side_effect = [
                    dict(t=.3, event="lock", skill="void"),
                    dict(t=end, event="cast", skill="void", charge_s=duration)]
                self.assertEqual(rr.recognize(clip(), CONFIG, "void").charge_ms, expected)

    def test_manual_and_auto_source_selection(self):
        held = rr.Replay(311, 1811, 1500, "void")
        released = rr.Replay(306, 1172, skill="void")
        with patch.object(rr, "training_replay", side_effect=[held, held, released]) as read:
            self.assertEqual(void_range.scenarios(True, True), [held])
            self.assertEqual(void_range.scenarios(True, False), [held, released, rr.VOID_DEMO, rr.VOID_DEMO])
            self.assertEqual(len(void_range.scenarios(False, False)), 4)
            self.assertEqual(void_range.scenarios(False, True), [rr.VOID_DEMO])
            self.assertEqual(read.call_args_list, [call(trial=n, skill="void") for n in (12, 12, 30)])

    def test_void_wire_lines_on_socket_pair(self):
        prefix = b"FOCUS/2 " + b"a"*32 + b" "
        for p, last in ((rr.VOID_DEMO, b"3 CAST void 1810 1500"), (rr.Replay(310, 1120, skill="void"), b"3 CANCEL")):
            client, server = socket.socketpair()
            with client:
                client.settimeout(.5)
                client.sendall(prefix + b"0 BEGIN\n")
                with server, patch.object(rr.select, "select", return_value=([], [], [])):
                    rr.session(server, p)
                with client.makefile("rb") as stream:
                    self.assertEqual(stream.readlines(), [prefix + x + b"\n"
                                     for x in (b"1 READY", b"2 LOCK void 310", last)])

    def test_client_requires_freeze_shatter_recovery_and_no_side_effects_on_cancel(self):
        log = client_log()
        plan = void_range.scenarios(False, False)
        with patch.object(Path, "stat", return_value=SimpleNamespace(st_size=4096)), patch("builtins.print"):
            void_range.verify(Path("."), log, plan)
            for original, change in (("life=25/25", "life=24/25"), ("shattered=1", "shattered=0"),
                                     ("bullet=0", "bullet=1"), ("resumed=1", "resumed=0"),
                                     ("frozen=240", "frozen=100"), ("drift=0.00", "drift=0.10"),
                                     ("recognition=1.00", "recognition=0.50"),
                                     ("voidEnd=3 shots=2", "voidEnd=3 shots=1"),
                                     ("walked=18", "walked=0"), ("friendlyTravel=612", "friendlyTravel=0"),
                                     ("world=30", "world=15"), ("voidEnd=2 shots=1", "voidEnd=2 shots=2")):
                with self.subTest(change=change), self.assertRaises(AssertionError):
                    void_range.verify(Path("."), log.replace(original, change, 1), plan)
