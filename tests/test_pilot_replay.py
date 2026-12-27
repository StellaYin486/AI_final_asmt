import unittest
import numpy as np
from gesture_lab.protocol import schedule,expected
from gesture_lab.replay import candidate
from gesture_lab.features import flick_trace
from gesture_lab.session import observation
from tests.test_gesture_features import palm,normal


class ReplayTests(unittest.TestCase):
    def test_isolated_recheck(self):
        labels=schedule("recheck","red_index",123)
        self.assertEqual(len(labels),8)
        self.assertEqual(labels.count("purple"),3)
        self.assertTrue(all(expected(x,"recheck","red_index") is None for x in labels))

    def rows(self,gaps,shift=0):
        rows=[]
        for i,v in enumerate(gaps):
            p=palm()
            if v is not None:
                p[8]=p[4]+[100*v,0,0]
                if v>.5:
                    p[:,0]+=shift
            rows.append(observation(i/30,[] if v is None else [(np.array(normal(p)[0]),"Left")]))
        return rows

    def test_replay_can_bridge_a_single_short_gap_only(self):
        g=[.2]*7+[.31,.25,None,.8,.84]
        self.assertFalse(flick_trace(np.arange(len(g))/30,g)["fired"])
        self.assertTrue(candidate(self.rows(g),640,360,"pinch8")["fired"])
        self.assertFalse(candidate(self.rows(g,shift=100),640,360,"pinch8")["fired"])
        self.assertFalse(candidate(self.rows(g[:-2]+[None,.8,.84]),640,360,"pinch8")["fired"])

    def test_negative_controls(self):
        for g in [[.2]*15, [.2]*8+[.85,.2], [.2]*8+list(np.linspace(.2,1.,30)),[.31]*9+[.8,.9]]:
            self.assertFalse(candidate(self.rows(g),640,360,"pinch8")["fired"])
