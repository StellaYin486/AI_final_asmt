"""Loopback tests. Run from the project root with python -m unittest discover -s tests -p test_protocol.py."""
import select
import socket
import time
import unittest
from unittest.mock import patch
from contextlib import contextmanager

from ai_backend.server import FocusServer


FIRST = "0123456789abcdef" * 2
SECOND = "fedcba9876543210" * 2


class FocusProtocolTests(unittest.TestCase):
    def setUp(self):
        self.server = self.enterContext(FocusServer(port=0))
        self.address = ("127.0.0.1", self.server.port)

    @contextmanager
    def session(self, token=FIRST):
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.sendall(f"FOCUS/1 {token}\n".encode("ascii"))
            with sock.makefile("rb", buffering=0) as stream:
                self.assertEqual(stream.readline(128), f"READY {token}\n".encode())
                yield sock, stream

    def quiet(self, sock):
        self.assertFalse(select.select([sock], [], [], 0.035)[0], "premature response or EOF")

    def positives(self, count=7, step=0.045):
        for index in range(count):
            if index:
                time.sleep(step)
            self.server.observe(True)

    def test_only_fresh_stable_frames_trigger_once(self):
        self.positives()  # No active request.
        with self.session() as (sock, stream):
            self.positives(3, 0.105)  # Enough duration, insufficient samples.
            self.quiet(sock)
            self.server.observe(False)
            self.positives(5, 0.015)  # Enough samples, insufficient duration.
            self.quiet(sock)
            self.positives()
            self.assertEqual(stream.readline(128), f"HAND {FIRST}\n".encode())
            self.assertEqual(stream.read(1), b"")

    def test_absence_and_long_gap_each_reset_stability(self):
        with self.session() as (sock, stream):
            self.positives(4)
            self.server.observe(False)
            self.positives(4)
            self.quiet(sock)
            time.sleep(0.15)
            self.positives(4)
            self.quiet(sock)
            self.positives()
            self.assertEqual(stream.readline(128), f"HAND {FIRST}\n".encode())

    def test_cancel_and_reconnect_isolate_request_ids(self):
        with self.session():
            self.positives(4)
        with self.session(SECOND) as (sock, stream):
            self.positives(3)
            self.quiet(sock)
            self.positives()
            self.assertEqual(stream.readline(128), f"HAND {SECOND}\n".encode())

    def test_detector_failure_is_terminal(self):
        with self.session() as (_, stream):
            self.server.fail()
            self.assertEqual(stream.readline(128), f"ERROR {FIRST}\n".encode())
            self.assertEqual(stream.read(1), b"")

    def test_invalid_header_rejected(self):
        for request in (f"FOCUS/2 {FIRST}", "FOCUS/1 abc", f"FOCUS/1 {'z' * 32}"):
            with self.subTest(request=request), socket.create_connection(self.address, timeout=2) as sock:
                sock.sendall((request + "\n").encode())
                self.assertEqual(sock.recv(1), b"")

    def test_timeout_grace_allows_game_to_close_first(self):
        with patch("ai_backend.server.DEADLINE", .25):
            with self.session() as (sock, stream):
                time.sleep(.27)
                self.server.observe(True)
                self.quiet(sock)
            with self.session(SECOND) as (sock, stream):
                self.quiet(sock)

    def test_no_hand_times_out(self):
        with self.session() as (sock, stream):
            sock.settimeout(5.5)
            start = time.monotonic()
            reply = stream.readline(128)
            self.assertGreaterEqual(time.monotonic() - start, 3.7)
            self.assertIn(reply, (b"", f"TIMEOUT {FIRST}\n".encode(), f"ERROR {FIRST}\n".encode()))
            self.assertEqual(stream.read(1), b"")


if __name__ == "__main__":
    unittest.main()
