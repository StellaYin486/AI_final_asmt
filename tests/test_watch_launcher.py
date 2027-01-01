"""Lifecycle of the actual Mac launcher, using a local socket and a synthetic camera."""
from contextlib import redirect_stdout
from io import StringIO
import select
import socket
import unittest
from unittest.mock import Mock, patch

import numpy as np

from ai_backend.always import new_key
from ai_backend.gesture_link import LiveLink
from tests.run_watch import manual_loop


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.key = new_key()
        self.t = 17.
        self.link = self.enterContext(LiveLink(
            0, model=Mock(), log=lambda _: None, clock=lambda:self.t, watch_key=self.key))
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.game = Mock()
        self.game.poll.return_value = None
        self.camera_type = self.enterContext(patch("ai_backend.camera.MacCamera"))
        self.detector_type = self.enterContext(patch("ai_backend.vision.Detector"))
        self.camera = self.camera_type.return_value.__enter__.return_value
        self.detector = self.detector_type.return_value
        self.detector.detect.side_effect = lambda frame: (frame, [], 2)
        self.camera.name = "synthetic"
        self.camera.visible = True

    def connect(self, key):
        client = self.enterContext(socket.create_connection(("127.0.0.1", self.link.port), timeout=.3))
        client.sendall(f"FOCUS/2 {new_key()} 0 WATCH {key}\n".encode("ascii"))
        return client

    def test_failed_game_does_not_open_or_allocate_camera(self):
        self.game.poll.return_value = 1
        manual_loop(self.game, self.link)
        self.camera_type.assert_not_called()
        self.detector_type.assert_not_called()
        self.assertIn("没有打开摄像头", self.output.getvalue())

    def test_unrelated_session_cannot_open_camera(self):
        self.connect(new_key())
        self.game.poll.side_effect = [None, None, 0, 0]
        manual_loop(self.game, self.link)
        self.camera_type.assert_not_called()
        self.detector_type.assert_not_called()
        self.assertFalse(self.link.watch.attached)

    def test_pause_keeps_preview_restart_requires_clear_exit_releases_once(self):
        client = self.connect(self.key)
        black = np.zeros((360, 640, 3), dtype=np.uint8)
        def read():
            self.t += 1/30
            n = self.camera.read.call_count
            if n == 3:
                self.assertIn(b" READY\n", client.recv(130))
                client.shutdown(socket.SHUT_RDWR)
                self.assertTrue(select.select([self.link.conn], [], [], .5)[0])
            if n == 18:
                self.assertEqual(self.detector.detect.call_count, 2)
                self.connect(self.key)
                self.assertTrue(select.select([self.link.listener], [], [], .5)[0])
            if n == 32:
                self.game.poll.return_value = 0
            if n > 32:
                self.fail("preview continued after the client quit")
            return black.copy(), self.t
        self.camera.read.side_effect = read
        manual_loop(self.game, self.link)
        statuses = [(c.args[1], c.args[2]) for c in self.camera.show.call_args_list]
        self.assertEqual(len(statuses), 32)
        self.assertIn("自动结印", statuses[0][0])
        self.assertTrue(all(not enabled and "暂停" in text for text,enabled in statuses[2:17]))
        self.assertTrue(any("松印" in text for text,_ in statuses[17:]))
        self.assertIn("自动结印", statuses[-1][0])
        self.assertEqual(self.link.rounds, 2)
        self.camera_type.assert_called_once()
        self.camera_type.return_value.__exit__.assert_called_once()
        self.detector_type.assert_called_once()
        self.detector.close.assert_called_once()

    def test_close_button_frees_camera_before_game_exit(self):
        self.connect(self.key)
        self.camera.read.side_effect = [(np.zeros((360,640,3),np.uint8), self.t), None]
        manual_loop(self.game, self.link)
        self.assertIsNone(self.game.poll())
        self.camera_type.return_value.__exit__.assert_called_once()
        self.detector.close.assert_called_once()

    def test_camera_start_failure_does_not_leak_detector_or_stop_game(self):
        self.connect(self.key)
        self.camera_type.return_value.__enter__.side_effect = RuntimeError("no device")
        with self.assertRaisesRegex(RuntimeError, "no device"):
            manual_loop(self.game, self.link)
        self.assertIsNone(self.game.poll())
        self.detector.close.assert_called_once()
        self.detector.detect.assert_not_called()
        self.game.terminate.assert_not_called()
