"""Continuous loopback tests. No camera, OS events or game process."""
import select
import socket
import time
import unittest
from unittest.mock import Mock
import numpy as np

from ai_backend.always import new_key, Watch
from ai_backend.gesture_link import LiveLink, process_frame
from tests.test_joint import red, purple, tilt, PAIR
from tests.test_blue import frame, OPEN, FIST

IMAGE = np.zeros((360,640,3), np.uint8)


class AutomaticTests(unittest.TestCase):
    def setUp(self):
        self.t=100.
        self.model=Mock()
        self.model.predict.return_value=["void"]
        self.key=new_key()
        self.events=[]
        self.link=self.enterContext(LiveLink(0,clock=lambda:self.t,log=self.events.append,
                                            model=self.model,watch_key=self.key))

    def start(self, verb=None):
        s=self.enterContext(socket.create_connection(("127.0.0.1",self.link.port),timeout=.7))
        self.client=s
        self.prefix="FOCUS/2 "+new_key()+" "
        cmd=verb or "WATCH "+self.key
        s.sendall((self.prefix+"0 "+cmd+"\n").encode("ascii"))
        self.wait(lambda:self.link.current is not None if not verb else self.link.conn is None)
        if verb:
            self.assertEqual(s.recv(10),b"")
            return
        self.req=self.link.current
        self.assertEqual(s.recv(132),(self.prefix+"1 READY\n").encode("ascii"))

    def wait(self,condition):
        for _ in range(500):
            self.link.poll()
            if condition():return
            time.sleep(.001)
        self.fail("Loopback transition failed")

    def feed(self,rows):
        start=self.t
        for row in rows:
            if not self.link.current:break
            stamp=start+row["t"]
            self.t=stamp+.045
            self.link.submit(self.req,stamp,640,360,[] if not row["count"] else [(row["points"],row["side"])])

    def pose(self,points,count=15):
        self.feed([frame(k/30,points) for k in range(count)])

    def assert_idle(self):
        self.assertIs(self.link.poll(),self.req)
        self.assertIsNone(self.req.locked_ms)

    def test_only_matching_game_can_arm(self):
        for cmd in ("BEGIN","WATCH "+new_key(),"WATCH "+self.key+" ","WATCH"):
            self.start(cmd)
        self.assertEqual(self.link.rounds,0)
        self.start()
        self.assertEqual(self.link.rounds,1)
        self.assertNotIn(self.key," ".join(self.events))
        with self.assertRaises(ValueError): Watch("unknown")
        with self.assertRaises(ValueError): LiveLink(0,watch_key=self.key)
        with self.assertRaises(ValueError): LiveLink(0,watch_key=self.key,model=self.model,trace=print)

    def test_hour_long_idle_then_every_skill(self):
        for skill, seq in (("red",red("release")),("purple",purple("release",mirror=True)),
                           ("blue",[frame(i/30,FIST if i<13 or i>=51 else OPEN) for i in range(75)]),
                           ("void",[frame(i/30,tilt(PAIR)) for i in range(68)])):
            self.model.predict.return_value=[skill]
            self.start()
            self.pose(None)
            self.t+=3600
            self.assert_idle()
            self.feed(seq)
            self.assertIsNone(self.link.current)
            self.assertTrue(any(s.endswith(" LOCK "+skill+" 0") for s in self.events))
            self.assertTrue(any(" CAST "+skill+" " in s for s in self.events))
        self.assertEqual(self.link.passed,4)
        self.assertTrue(any(" END blue " in x for x in self.events))

    def test_no_repeat_on_held_seal_or_glitch(self):
        self.start()
        self.pose(tilt(PAIR),68)
        self.assertIsNone(self.link.current)
        self.start()
        self.pose(tilt(PAIR),90)
        self.pose(None,4)
        self.pose(tilt(PAIR),70)
        self.assert_idle()
        self.assertTrue(self.link.watch.await_release)
        self.pose(OPEN,7)
        self.assertTrue(self.link.watch.await_release)
        self.pose(OPEN,5)
        self.assertFalse(self.link.watch.await_release)
        self.pose(tilt(PAIR),68)
        self.assertEqual(self.link.passed,2)
        self.assertEqual(sum(" CAST void " in s for s in self.events),2)

    def test_cast_to_next_watch_does_not_flicker_paused(self):
        self.start()
        self.pose(tilt(PAIR),68)
        self.assertIsNone(self.link.current)
        self.assertTrue(self.link.watch_transition())
        self.assertIn("已发送",self.link.status()[0])
        self.start()
        self.assertFalse(self.link.watch_transition())
        self.assertIn("松印", self.link.status()[0])
        self.pose(None)
        self.assertIn("自动结印", self.link.status()[0])

    def test_close_fist_cannot_rearm_blue(self):
        self.model.predict.return_value=["blue"]
        self.start()
        self.pose(FIST); self.pose(OPEN); self.pose(FIST)
        self.assertIsNone(self.link.current)
        self.start()
        self.pose(FIST,45); self.pose(OPEN,20)
        self.assert_idle()
        self.assertEqual(self.link.passed,1)
        self.pose(FIST); self.pose(OPEN)
        self.assertEqual(self.link.passed,2)
        self.assertIsNotNone(self.req.blue_ms)
        self.t=self.req.deadline+.1
        self.link.poll()
        end=int(self.events[-1].split()[-1])
        cast=int(next(s for s in self.events if "round=2 " in s and " CAST " in s).split()[-2])
        self.assertEqual(end-cast,12000)

    def test_no_rearm_from_dropped_or_mixed_frames(self):
        w=self.link.watch
        w.connect(); w.connect()
        for i in range(4):
            w.allow(i*.5,640,360,[])
        self.assertTrue(w.await_release)
        for i in range(25):
            palm=(frame(0,OPEN)["points"],"Left")
            w.allow(2+i/30,640,360, [] if i%2 else [palm,palm])
        self.assertTrue(w.await_release)
        for i in range(20):
            w.allow(3+i/30,640,360,[(frame(0,OPEN)["points"],"Left" if i%2 else "Right")])
        self.assertTrue(w.await_release)
        for i in range(9): w.allow(4+i/30,640,360,[])
        self.assertFalse(w.await_release)

    def test_pause_or_focus_loss_revokes_lock_and_frames(self):
        self.start()
        self.pose(tilt(PAIR),17)
        self.assertIsNotNone(self.req.locked_ms)
        old=self.req
        self.client.close()
        self.wait(lambda:self.link.current is None)
        detect=Mock()
        for _ in range(600):
            self.t+=1/30
            process_frame(self.link, detect, IMAGE,self.t)
        detect.detect.assert_not_called()
        self.assertIn("暂停",self.link.status()[0])
        self.start()
        self.link.submit(old,self.t,640,360,[])
        self.pose(tilt(PAIR),70)
        self.assert_idle()
        self.assertFalse(any(" CAST " in line for line in self.events))
        self.pose(None)
        self.pose(tilt(PAIR),70)
        self.assertEqual(sum(" CAST " in line for line in self.events),1)

    def test_no_hand_power_save_then_full_speed(self):
        self.start()
        detector=Mock()
        detector.detect.return_value=(IMAGE,[],5)
        start=self.t
        for i in range(120):
            self.t=start+i/30
            process_frame(self.link,detector,IMAGE,self.t)
        self.assertLess(self.link.inferences,80)
        self.assertGreater(self.link.inferences,50)
        before=self.link.inferences
        detector.detect.return_value=(IMAGE,[(frame(0,OPEN)["points"],"Left")],6)
        for i in range(30):
            self.t=start+4+i/30
            process_frame(self.link,detector,IMAGE,self.t)
        self.assertGreaterEqual(self.link.inferences-before,29)
        self.assert_idle()

    def test_svm_still_has_veto_and_deadline_still_cancels(self):
        self.start()
        self.model.predict.return_value=["other"]
        self.t+=86400
        self.pose(tilt(PAIR),45)
        self.assert_idle()
        self.assertGreater(self.link.rejections,0)
        self.model.predict.return_value=["void"]
        self.pose(tilt(PAIR),24)
        self.assertIsNotNone(self.req.locked_ms)
        self.t=self.req.deadline
        self.assertIsNone(self.link.poll())
        self.assertTrue(self.events[-1].endswith(" CANCEL"))

    def test_no_inference_during_close_and_no_preconnect_input(self):
        self.start()
        def close(image):
            self.client.shutdown(socket.SHUT_RDWR)
            # Exercise the actual case where EOF is readable before the
            # detector returns, independently of the kernel's FIN delay.
            self.assertTrue(select.select([self.link.conn],[],[],.6)[0])
            return image,[],1
        detector=Mock()
        detector.detect.side_effect=close
        process_frame(self.link,detector,IMAGE,self.t-.005)
        self.assertEqual(self.link.inferences,0)
        process_frame(self.link,detector,IMAGE,self.t)
        self.wait(lambda:self.link.current is None)
        self.assertEqual(self.link.inferences,1)
        self.assertIsNone(self.req.tracker)

    def test_pending_fin_cannot_reach_next_watch(self):
        self.start()
        self.pose(tilt(PAIR),16)
        old=self.req
        self.assertIsNotNone(old.locked_ms)
        self.client.close()  # FIN may arrive before or after the next sample.
        self.t+=.033
        self.link.submit(old,self.t,640,360,[])
        self.wait(lambda:self.link.current is None)
        self.start()
        self.t+=.045
        self.link.submit(old,self.t,640,360,[])
        self.assert_idle()
        self.assertTrue(self.link.watch.await_release)
        self.assertIsNone(self.req.tracker)
        self.assertFalse(any(" CAST " in s for s in self.events))
