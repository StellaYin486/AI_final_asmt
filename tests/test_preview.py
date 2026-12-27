"""Exercise preview and inference through loopback without touching any camera."""
from contextlib import contextmanager
import socket
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np

from ai_backend.pipeline import process_frame
from ai_backend.server import FocusServer


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.server = self.enterContext(FocusServer(port=0))
        self.bgr = np.arange(18, dtype=np.uint8).reshape(2, 3, 3)
        self.mirror = self.bgr[:, ::-1].copy()
        self.detector = Mock()
        self.detector.detect.return_value = (self.mirror.copy(), ["hand"], 3.5)

    @contextmanager
    def request(self, token="a" * 32):
        with socket.create_connection(("127.0.0.1", self.server.port), timeout=2) as sock:
            sock.sendall(f"FOCUS/1 {token}\n".encode())
            with sock.makefile("rb") as stream:
                self.assertEqual(stream.readline(), f"READY {token}\n".encode())
                yield stream

    def frame(self, captured=None):
        if captured is None:
            captured = time.monotonic()
        return process_frame(self.server, self.detector, self.bgr, captured)

    def assert_preview(self, captured=None):
        calls = self.detector.detect.call_count
        image, hands, ms = self.frame(captured)
        self.assertEqual(self.detector.detect.call_count, calls)
        np.testing.assert_array_equal(image, self.mirror)
        self.assertEqual(hands, [])
        self.assertIsNone(ms)

    @patch("ai_backend.server.HOLD", 0.0)  # Four observations still required.
    def test_only_fresh_frames_between_request_and_confirmation(self):
        self.assert_preview()
        before = time.monotonic()
        with self.request() as stream:
            self.assert_preview(before)
            for _ in range(4):
                _, hands, ms = self.frame()
                self.assertEqual((hands, ms), (["hand"], 3.5))
            self.assertEqual(self.detector.detect.call_count, 4)
            self.assert_preview()
            self.assertEqual(stream.readline(), b"HAND " + b"a" * 32 + b"\n")
            self.assert_preview()

    def test_cancel_and_new_request_ignore_old_frames(self):
        with self.request():
            self.frame()
            self.detector.detect.assert_called_once()
            stale = time.monotonic()
        limit = time.monotonic() + 1.0
        while self.server.state()[0] != "IDLE" and time.monotonic() < limit:
            time.sleep(.005)
        self.assert_preview()
        with self.request("b" * 32):
            self.assert_preview(stale)
            self.frame()
            self.assertEqual(self.detector.detect.call_count, 2)

    @patch("ai_backend.server.DEADLINE", .10)
    def test_timeout_stops_inference_even_during_socket_grace(self):
        with self.request():
            self.frame()
            self.detector.detect.assert_called_once()
            time.sleep(.12)
            self.assert_preview()

    def test_local_model_only_sees_frames_during_request(self):
        from pathlib import Path
        import cv2
        sample = Path(__file__).resolve().parents[1] / "work/right_hands.jpg"
        if not sample.is_file():
            self.skipTest("Optional public hand image not installed")
        from ai_backend.vision import Detector
        real = Detector()
        self.addCleanup(real.close)
        self.detector = Mock(wraps=real)
        self.bgr = cv2.resize(cv2.imread(str(sample)), (640, 360))
        self.mirror = cv2.flip(self.bgr, 1)
        self.assert_preview()
        with self.request() as stream:
            # Model a camera delivery delay of 40 ms. Ignore pre-request exposures.
            self.assert_preview(time.monotonic() - .04)
            for _ in range(38):
                time.sleep(.033)
                self.frame(time.monotonic() - .04)
                if self.server.hits:
                    break
            self.assertEqual(stream.readline(), b"HAND " + b"a" * 32 + b"\n")
            self.assertGreaterEqual(self.detector.detect.call_count, 4)
            self.assertEqual(self.server.hits, 1)
        self.assert_preview()
