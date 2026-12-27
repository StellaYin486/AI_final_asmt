"""Model deployment, request separation and UI privacy. No camera or game."""
from io import StringIO
import json
from pathlib import Path
import socket
import time
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from ai_backend import personal_model as pm
from ai_backend.gesture_link import CALIBRATION, LiveLink, selected_model, process_frame
from course import session
from gesture_lab import joint
from tests.gesture_source import DESK, load_clips
from tests.test_blue import frame, FIST
from tests.test_joint import red

ROOT = Path(__file__).resolve().parents[1]


class ModelChecks(unittest.TestCase):
    def test_check_before_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"svm.joblib"
            with patch.object(pm,"DEPLOYED",p), patch("joblib.load") as read:
                with self.assertRaises(RuntimeError):
                    pm.load_model()
                p.write_bytes(b"not a project model")
                with self.assertRaises(RuntimeError):
                    pm.load_model()
                read.assert_not_called()
        self.assertIsNone(selected_model("rule"))
        with self.assertRaises(ValueError):
            selected_model("unexpected")
        self.assertEqual(set(pm.load_model().classes_),set(pm.om.CLASSES))

    def test_15hz_does_not_pad_or_reuse_frames(self):
        model = Mock()
        model.predict.return_value=["blue"]
        gate = pm.Onset(model,640,360,CALIBRATION)
        for n in range(4):
            p=gate.observe(frame(n*.06668,FIST))
        self.assertEqual(p.frames,4)
        self.assertEqual(p.raw,"blue")
        self.assertEqual(model.predict.call_count,1)
        with self.assertRaises(ValueError):
            gate.observe(frame(3*.06668,FIST))
        with self.assertRaises(RuntimeError):
            gate((frame(.9,FIST),))

    def test_two_matching_windows_can_bridge_only_short_other(self):
        model=Mock()
        model.predict.side_effect=[[k] for k in ["void","void","other","other","other","other",
                                                  "other","blue","void","other"]]
        g=pm.Onset(model,640,360,CALIBRATION)
        p=[g.observe(frame(n/30,FIST)) for n in range(13)]
        self.assertEqual([p[n].label for n in (5,8,9,10,11,12)],
                         ["void","void","other","blue","void","other"])
        self.assertTrue(p[5].held)
        self.assertFalse(p[9].held)
        self.assertEqual(p[5].raw,"other")

    def test_no_carry_after_hand_change_gaps_or_two_hands(self):
        for change in ("hand","gap","two","empty"):
            m=Mock()
            m.predict.side_effect=[["blue"],["blue"],["other"]]
            g=pm.Onset(m,640,360,CALIBRATION)
            for n in range(5):
                r=frame(n/30,FIST)
                g.observe(r)
            t=(.35 if change=="gap" else 5/30)
            first=frame(t,FIST)
            if change=="hand":
                first.update(side="Right" if r["side"]=="Left" else "Left")
            if change in ("two","empty"):
                first.update(count=2 if change=="two" else 0)
            self.assertIsNone(g.observe(first).label)
            self.assertIsNone(g.pair)
            self.assertEqual(m.predict.call_count,2)


class ModelLink(unittest.TestCase):
    def setup_link(self,model,draw=False):
        self.t=100.
        self.stream=StringIO()
        trace=session.Trace(self.stream,source="training-replay",draw_hands=draw)
        self.logs=[]
        self.link=self.enterContext(LiveLink(0, clock=lambda:self.t, model=model,
                                             log=self.logs.append,trace=trace))

    def start_round(self):
        self.sock=self.enterContext(socket.create_connection(("127.0.0.1",self.link.port),timeout=1))
        self.sock.sendall(b"FOCUS/2 "+b"c"*32+b" 0 BEGIN\n")
        until=time.monotonic()+.50
        self.req=self.link.poll()
        while self.req is None and time.monotonic()<until:
            time.sleep(.0005)
            self.req=self.link.poll()
        self.assertIsNotNone(self.req)
        answer=bytearray()
        while len(answer)<256 and not answer.endswith(b"\n"):
            part=self.sock.recv(256)
            self.assertTrue(part)
            answer.extend(part)
        self.assertIn(b"READY",answer)
        self.start=self.req.start

    def feed(self, motion):
        for delta,hands in motion:
            if self.link.current is None:
                break
            captured=self.start+delta
            self.t=captured+.070
            self.link.submit(self.req,captured,640,360,hands)

    def test_conflict_changes_decision_and_cannot_force_another_skill(self):
        motion=[(r["t"],[(r["points"],r["side"])]) for r in red("release")]
        m=Mock()
        m.predict.return_value=["blue"]
        self.setup_link(m)
        self.start_round()
        self.feed(motion)
        self.assertTrue(self.link.rejections)
        self.assertFalse(any(' LOCK ' in l or ' CAST ' in l for l in self.logs))
        self.t=self.start+4.1
        self.link.poll()
        self.assertIn("CANCEL",self.logs[-1])
        m.predict.return_value=["red"]
        self.start_round()
        self.assertIsNone(self.link.latest)
        self.feed(motion)
        self.assertEqual(self.link.passed,1)
        self.assertTrue(any(' CAST red ' in l for l in self.logs))
        data=self.stream.getvalue()
        self.assertNotIn('"xy":',data)
        self.assertNotIn('"points":',data)

    def test_slow_model_cannot_lock_a_stale_candidate(self):
        m=Mock()
        def late(x):
            self.t+=.2
            return ["red"]
        m.predict.side_effect=late
        self.setup_link(m)
        self.start_round()
        self.feed([(r["t"],[(r["points"],r["side"])]) for r in red("release")])
        self.assertIsNone(self.link.current)
        self.assertTrue(self.logs[-1].endswith("CANCEL"))
        self.assertEqual(self.link.passed,0)

    def test_g_starts_inference_closing_stops_it(self):
        m=Mock()
        m.predict.return_value=["red"]
        self.setup_link(m)
        d=Mock()
        im=np.zeros((360,640,3),np.uint8)
        process_frame(self.link,d,im,self.t)
        self.start_round()
        process_frame(self.link,d,im,self.t-.01)
        self.feed([(r["t"],[(r["points"],r["side"])]) for r in red("release")])
        process_frame(self.link,d,im,self.t)
        d.detect.assert_not_called()
        self.assertEqual(m.predict.call_count,self.link.predictions)
        self.assertTrue(self.link.predictions)
        trace=[json.loads(r) for r in self.stream.getvalue().splitlines()]
        seen_lock=False
        for r in trace:
            if r["kind"]=="wire" and r["body"].startswith("LOCK"):
                seen_lock=True
            if seen_lock and r["kind"]=="frame":
                self.assertIsNone(r["prediction"])
        self.assertTrue(seen_lock)

    @unittest.skipUnless((ROOT/"work/gesture_mixed"/DESK).exists(),"no local training samples")
    def test_actual_weights_all_four_links(self):
        self.setup_link(pm.load_model(),draw=True)
        clips=load_clips()
        for i,key in ((1,"red"),(2,"purple"),(3,"blue"),(5,"void")):
            self.start_round()
            self.feed(clips[i])
            self.assertIsNone(self.link.current)
            self.assertTrue(any(f' CAST {key} ' in l for l in self.logs))
        self.assertEqual(self.link.passed,4)
        self.assertIn('"xy":[[',self.stream.getvalue())
        self.assertNotIn('"side":',self.stream.getvalue())

    def test_panel_does_not_cover_preview_or_call_model(self):
        from course.panel import render
        m=Mock()
        self.setup_link(m)
        im=np.zeros((360,640,3),np.uint8)
        for n in range(len(session.TRIALS)+1):
            self.link.rounds=n
            panel=render(im,self.link,"film")
            self.assertEqual(panel.shape,(528,640,3))
            np.testing.assert_array_equal(panel[:360],im)
        m.predict.assert_not_called()


if __name__ == "__main__":
    unittest.main()
