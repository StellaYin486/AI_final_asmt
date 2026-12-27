"""FOCUS/2 with real loopback sockets, synthetic hand poses and no camera."""
from contextlib import ExitStack, redirect_stdout
from io import StringIO
from pathlib import Path
import select
import socket
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np

from ai_backend.gesture_link import LiveLink, process_frame
from tests.test_joint import red, purple, tilt, PAIR
from tests.test_blue import frame, OPEN, FIST

IMAGE = np.zeros((360,640,3), np.uint8)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.at = 100.
        self.link = self.enterContext(LiveLink(0, clock=lambda: self.at, log=lambda _: None))

    def connect(self):
        c = self.enterContext(socket.create_connection(("127.0.0.1", self.link.port), timeout=.3))
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return c

    def until(self, condition):
        limit = time.monotonic() + .3
        while not condition() and time.monotonic() < limit:
            self.link.poll()
            time.sleep(.0005)
        self.assertTrue(condition())

    def begin(self, digit="a"):
        self.client = c = self.connect()
        self.key = "FOCUS/2 " + digit*32 + " "
        c.sendall((self.key + "0 BEGIN\n").encode())
        self.until(lambda: self.link.current is not None)
        self.assertEqual(c.recv(120).decode(), self.key + "1 READY\n")
        self.req = self.link.current
        self.start = self.req.start
        self.seq = 1

    def read(self):
        self.seq += 1
        line = bytearray()
        while not line.endswith(b"\n"):
            char = self.client.recv(1)
            self.assertTrue(char)
            line.extend(char)
        header = self.key + str(self.seq) + " "
        self.assertTrue(line.decode().startswith(header))
        return line.decode()[len(header):-1]

    def feed(self, rows):
        for row in rows:
            if not self.link.current:
                return
            stamp = self.start + row["t"]
            self.at = stamp + .07
            hands = [] if not row["count"] else [(row["points"], row["side"])]
            self.link.submit(self.req, stamp, 640, 360, hands)

    def test_preview_uses_actual_skill_timing_not_timeout(self):
        self.begin("e")
        self.req.tracker = Mock()
        self.req.locked_ms = 300
        for skill, full in (("purple", .62), ("red", 1.12), ("void", 1.5)):
            self.req.tracker.skill = skill
            self.req.last_frame = .30 + full * .50
            self.assertAlmostEqual(self.link.status()[1], .50, places=2)
            self.req.last_frame = .30 + full
            self.assertEqual(self.link.status()[1], 1.)
            if skill != "void":
                self.assertIn("满蓄", self.link.status()[0])
        self.req.tracker.skill = "blue"
        self.assertEqual(self.link.status()[1], 1.)
        self.assertEqual(self.link.inferences, 0)

    def test_four_spells_one_endpoint_and_return_to_preview(self):
        for key, skill, motion in (("a", "red", red("release")),
                                   ("b", "purple", purple("release", mirror=True)),
                                   ("c", "void", [frame(k/30, tilt(PAIR)) for k in range(70)])):
            self.begin(key)
            self.feed(motion)
            self.assertIsNone(self.link.current)
            lock, cast = self.read().split(), self.read().split()
            self.assertEqual(lock[:2], ["LOCK",skill])
            self.assertEqual(cast[:2], ["CAST",skill])
            self.assertLessEqual(int(cast[3]), int(cast[2])-int(lock[2]))
            if skill == "void":
                self.assertEqual(int(cast[3]), 1500)
            self.assertEqual(self.client.recv(50), b"")
        self.begin("d")
        self.feed([frame(k/30, FIST if k<15 or k>=60 else OPEN, 35 if 30<=k<52 else 0)
                   for k in range(80)])
        self.assertTrue(self.read().startswith("LOCK blue "))
        self.assertTrue(self.read().startswith("CAST blue "))
        axes = []
        while True:
            msg = self.read().split()
            if msg[0]=="END":
                self.assertEqual(msg[1], "blue")
                break
            self.assertEqual(msg[:2],["AXIS","blue"])
            axes.append((int(msg[2]),int(msg[3]),int(msg[4])))
        self.assertTrue(any(a>0 and tracked for _,a,tracked in axes))
        self.assertTrue(all(a[0]<b[0] for a,b in zip(axes,axes[1:])))
        self.assertTrue(all(tracked or not a for _,a,tracked in axes))
        self.assertIsNone(self.link.current)

    def test_seal_cancel_and_request_timeout(self):
        self.begin()
        self.feed([frame(k/30,tilt(PAIR) if k<20 else OPEN) for k in range(36)])
        self.assertTrue(self.read().startswith("LOCK void "))
        self.assertEqual(self.read(), "CANCEL")
        self.begin("b")
        self.at += 4.001
        self.link.poll()
        self.assertEqual(self.read(), "CANCEL")
        self.assertIsNone(self.link.current)

    def test_preview_and_no_stale_frames(self):
        d = Mock()
        d.detect.return_value = (IMAGE, [], 9)
        process_frame(self.link,d,IMAGE,self.at)
        self.begin()
        self.at += .08
        for stamp in (self.at-.1, self.at+.01):
            process_frame(self.link,d,IMAGE,stamp)
        self.assertFalse(d.detect.called)
        process_frame(self.link,d,IMAGE,self.at)
        process_frame(self.link,d,IMAGE,self.at)
        self.at += .25
        process_frame(self.link,d,IMAGE,self.at-.22)
        self.assertEqual(d.detect.call_count,1)
        self.assertEqual(self.link.inferences,1)
        self.at += 4.
        process_frame(self.link,d,IMAGE,self.at)
        self.assertIsNone(self.link.current)
        self.assertEqual(d.detect.call_count,1)

    def test_floating_preview_real_detector_camera_replaced(self):
        """Exercise manual mode with a static sample, no hardware or window."""
        import cv2
        from ai_backend.gesture_live import open_preview, preview
        sample = Path(__file__).resolve().parents[1] / "work/right_hands.jpg"
        if not sample.is_file():
            self.skipTest("Optional public hand image not installed")
        frame_bgr = cv2.resize(cv2.imread(str(sample)), (640, 360))
        cam = Mock(visible=True, name="sample")
        cam.read.side_effect = lambda: (frame_bgr, self.at)
        def show_one():
            count = cam.show.call_count
            preview(self.link, cam, detector, lambda: cam.show.call_count == count)
            return cam.show.call_args.args
        with ExitStack() as resources:
            m = resources.enter_context(patch("ai_backend.camera.MacCamera"))
            m.return_value.__enter__.return_value = cam
            with redirect_stdout(StringIO()):
                _, detector = open_preview(resources, self.link)
            self.assertFalse(cam.show.call_args.args[2])
            self.assertEqual(self.link.inferences, 0)
            np.testing.assert_array_equal(cam.show.call_args.args[0], frame_bgr[:, ::-1])
            self.begin()
            self.at += .05
            picture, label, active = show_one()
            self.assertTrue(active)
            self.assertIn("识别", label)
            self.assertEqual(self.link.inferences, 1)
            self.assertTrue(np.any(picture != frame_bgr[:, ::-1]))
            self.at += 5.
            picture, label, active = show_one()
            self.assertFalse(active)
            self.assertEqual(self.read(), "CANCEL")
            self.assertEqual(self.link.inferences, 1)
            np.testing.assert_array_equal(picture, frame_bgr[:, ::-1])
        m.return_value.__exit__.assert_called_once()

    def test_blue_has_a_hard_end_even_if_camera_stalls(self):
        self.begin()
        self.feed([frame(k/30, FIST if k<15 else OPEN) for k in range(45)])
        self.assertTrue(self.read().startswith("LOCK blue "))
        cast = self.read().split()
        self.assertEqual(cast[:2], ["CAST","blue"])
        self.at = self.start + int(cast[2])/1000 + 12.001
        self.link.poll()
        self.assertIsNone(self.link.current)
        msg = self.read()
        while msg.startswith("AXIS "):
            msg = self.read()
        self.assertEqual(msg, f"END blue {int(cast[2]) + 12000}")

    def test_disconnect_during_inference_and_new_session(self):
        self.begin()
        d = Mock()
        def stop(_):
            self.client.shutdown(socket.SHUT_RDWR)
            self.assertTrue(select.select([self.link.conn], [], [], .3)[0])
            return IMAGE,[],1
        d.detect.side_effect = stop
        process_frame(self.link,d,IMAGE,self.at)
        self.assertIsNone(self.link.current)
        old = self.req
        self.at += .1
        self.begin("b")
        self.link.submit(old, self.at,640,360,[])
        self.assertIsNone(self.req.tracker)
        self.feed(red("release"))
        self.assertTrue(self.read().startswith("LOCK red "))
        self.assertTrue(self.read().startswith("CAST red "))

    def test_invalid_or_repeated_request_and_changed_dimensions(self):
        for data in (b"FOCUS/1 bad\n",b"X"*160, b"FOCUS/2 "+b"f"*32+b" 0 BEGIN\nBAD\n"):
            c=self.connect()
            c.sendall(data)
            self.until(lambda: bool(select.select([c], [], [], 0)[0]))
            self.assertIsNone(self.link.current)
            self.assertEqual(c.recv(50),b"")
        self.begin()
        self.client.sendall(b"extra")
        self.until(lambda: self.link.current is None)
        self.assertIsNone(self.link.current)
        self.begin("c")
        self.link.submit(self.req,self.at,640,360,[])
        self.at += .04
        self.link.submit(self.req,self.at,640,480,[])
        self.assertEqual(self.read(),"ERROR")
        self.assertIsNone(self.link.current)
