"""Deterministic sustained-seal tests with synthetic joints and capture times."""
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np

from gesture_lab import void3
from gesture_lab.audit import audit
from gesture_lab.protocol import VOID3_LAB, duration, schedule, expected, TURN_CUE
from gesture_lab.session import Session, observation
from gesture_lab.void3_trial import (CAL, CASTS, CANCELS, Live, TRIALS, calibration,
                                     records)
from tests.test_blue import OPEN, FIST, INDEX, frame
from tests.test_void import SEAL, PAIR, VEE


def tilt(p, deg=63):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return (p-p[0]) @ [[c,0,s],[0,1,0],[-s,0,c]] + p[0]


def hands(label,t):
    if label == CAL:
        p = OPEN
    elif t < 1.7:
        return []
    elif label in CANCELS and t >= 2.35:
        p = OPEN
    elif label in CASTS + CANCELS:
        p = tilt(SEAL if label.endswith("cross") else PAIR)
    else:
        p = {"test_index": INDEX, "test_v":VEE, "test_front":PAIR,
             "test_left":tilt(SEAL)}[label]
    left = label == "test_left"
    points = frame(t,p,mirror=left)["points"]
    return [(np.asarray(points),"Right" if left else "Left")]


def tracker(**kwargs):
    return void3.Tracker(640,360,right_tag="Left",**kwargs)


class HoldTests(unittest.TestCase):
    def test_pair_cross_and_in_place_change_share_one_lock(self):
        for fps in (15, 24, 30, 60):
            for deg in (47,65,79,-55):
                tr = tracker()
                events = []
                for k in range(fps*2):
                    t = k/fps
                    out = tr.push(frame(t,tilt(PAIR if t<.55 else SEAL,deg)))
                    if out["event"]:
                        events.append(out["event"])
                self.assertEqual(events,["lock","cast"],(fps,deg))
                self.assertTrue(.30-1e-6 <= tr.lock < .30+1/fps)
                self.assertTrue(1-1e-6 <= tr.time-tr.lock < 1+1/fps)

    def test_short_tracking_loss_and_fresh_frame_at_sound_boundary(self):
        tr = tracker()
        for j in range(41):
            t = j/30
            out = tr.push(frame(t,None if j in (14,15,37,38,39) else tilt(PAIR)))
            self.assertFalse(out["fired"])
            self.assertNotEqual(out["state"],"cancelled")
        self.assertEqual(tr.push(frame(41/30,tilt(SEAL)))["event"],"cast")

    def test_cancel_is_terminal_and_never_fires_on_release(self):
        for released in (OPEN,FIST,VEE,None):
            tr = tracker()
            events = []
            for j in range(72):
                out = tr.push(frame(j/30,released if 38<=j<=48 else tilt(PAIR)))
                if out["event"]:
                    events.append(out["event"])
            self.assertEqual(events,["lock","cancel"])
            self.assertEqual(tr.reason,"released" if released is not None else "lost")
            self.assertIsNone(tr.time)

    def test_short_single_bad_frame_and_tunable_voice(self):
        for delay in (.55,1.15):
            tr = tracker(voice_s=delay)
            for k in range(41):
                tr.push(frame(k/20,OPEN if k==10 else tilt(PAIR)))
            self.assertAlmostEqual(tr.time-tr.lock,delay)

    def test_obvious_non_targets_never_lock(self):
        for shape in (OPEN, VEE, INDEX, FIST, PAIR, SEAL, tilt(VEE,55)):
            tr = tracker()
            for j in range(50):
                tr.push(frame(j/30,shape))
            self.assertIsNone(tr.lock)
        tr = tracker()
        for j in range(60):
            r = frame(j/30,tilt(PAIR))
            tr.push(dict(r,side="Right") if j<30 else dict(r,count=2))
        self.assertIsNone(tr.lock)

    def test_no_stale_cast_after_gap_or_jump(self):
        for gap,dx in ((.35,0),(.05,130)):
            tr = tracker()
            for j in range(25):
                tr.push(frame(j*.05,tilt(PAIR)))
            out = tr.push(frame(1.2+gap,tilt(PAIR),dx=dx))
            self.assertEqual(out["event"],"cancel")
            self.assertIsNone(tr.time)
        with self.assertRaises(ValueError):
            tr.push(frame(1.,OPEN))
        with self.assertRaises(ValueError):
            tracker(voice_s=0)

    def test_gate_and_timeout(self):
        live = Live(640,360,"hold_cross",dict(ready=True,right_tag="Left"))
        for i in range(44):
            self.assertIsNone(live.frame(i/30,hands("hold_cross",2.))["event"])
        live.cue = 1.475
        for i in range(44,60):
            live.frame(i/30,hands("hold_cross",2.))
        q = live.result()
        self.assertTrue(q["preposed"])
        self.assertGreaterEqual(q["lock"],live.cue+.3)
        self.assertFalse(q["fired"])
        self.assertEqual(q["reason"],"timeout")

    def test_v3_session_and_replay_isolation(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        session = Session.create("Right","index","red_index","desk",VOID3_LAB,root)
        self.assertEqual(schedule(VOID3_LAB,"red_index",0),list(TRIALS))
        for name in TRIALS:
            self.assertIsNone(expected(name,VOID3_LAB,"red_index"))
            live = Live(640,360,name,calibration(records(session,1)))
            if name != CAL:
                live.cue = TURN_CUE
            rows = [live.frame(k/20,hands(name,k/20))
                    for k in range(int(duration(VOID3_LAB,name)*20))]
            q = session.commit(rows,640,360,live.cue,live_result=live.result())
            self.assertTrue(q["live_match"])
            self.assertEqual(q["fired"],name in CASTS,name)
            self.assertEqual(q["reason"]=="released",name in CANCELS,name)
        self.assertTrue(Session(session.path).done)
        session.report()
        self.assertIn("右手侧掌并指或交叉",audit(root))
        self.assertIn("主动取消成功 2/2",audit(root))
        self.assertIn("目标动作按时释放 6/6",audit(root))
