"""Presentation-only regression tests. No camera, game or recordings."""
import copy
import sys
import unittest
from types import SimpleNamespace

from ai_backend.gesture_link import Request
from course.cues import Cues, START
from course.session import TRIALS


class CueTests(unittest.TestCase):
    def setUp(self):
        self.ui = Cues()
        self.link = SimpleNamespace(rounds=0, current=None, latest=None, rejected=False,
                                    outcome_until=0, clock=lambda: 101.25)

    def request(self, n, skill=None):
        req = Request("example", 100, 104)
        if skill:
            req.tracker = SimpleNamespace(skill=skill)
            req.locked_ms = 300
            req.last_frame = .300
        self.link.current, self.link.rounds = req, n
        return req

    def cue(self, mode="guide"):
        before = copy.deepcopy(vars(self.link))
        data = self.ui.message(self.link, mode)
        self.assertEqual(before, vars(self.link))
        return data[1]

    def test_ten_fresh_prompts(self):
        self.assertEqual(len(START),len(TRIALS))
        for n in range(10):
            self.link.rounds = n
            self.assertEqual(self.cue(), START[n])
            self.assertEqual(self.cue("film"), START[n])
        self.link.rounds = 10
        self.assertIn("退出",self.cue())

    def test_countdown_stays_nonnegative(self):
        for n in (1,8):
            self.request(n)
            self.assertIn("2.8",self.cue())
            self.link.current.deadline = 101.
            self.assertNotIn("-",self.cue())

    def test_demo_never_uses_answer_key(self):
        for n in range(1,12):
            self.request(n)
            self.assertNotIn("秒",self.cue("demo"))
            self.request(n,"void")
            self.assertIn("别松手",self.cue("demo"))
            self.assertIn("无量空处",self.ui.message(self.link,"demo")[0])
        self.request(6,"red")
        self.assertIn("转腕",self.cue())
        self.assertIn("赫", self.ui.message(self.link,"guide")[0])

    def test_no_false_release_at_end_of_timer(self):
        req = self.request(10,"void")
        self.assertIn("1.5",self.cue())
        req.last_frame = 1.79
        self.assertIn("0.1",self.cue())
        req.last_frame = 1.89
        self.assertIn("继续保持",self.cue())
        self.request(6,"void")
        self.assertIn("摊开",self.cue())

    def test_small_vs_full(self):
        req = self.request(3,"purple")
        req.last_frame = .919
        self.assertIn("保持捏合",self.cue())
        req.last_frame = .920
        self.assertIn("满蓄",self.cue())
        self.request(7,"purple")
        self.assertIn("现在张开",self.cue())

    def test_steering_prompts_reset(self):
        req = self.request(4,"blue")
        self.assertIn("张掌",self.cue())
        req.blue_ms = 400
        req.tracked = True
        req.axis = -500
        self.assertIn("另一侧",self.cue())
        req.axis = 500
        self.assertIn("回正",self.cue())
        req.axis = 0
        for i in range(13):
            req.last_frame = 1. + i*.05
            text = self.cue()
        self.assertIn("握拳收招",text)
        req = self.request(4,"blue")
        req.blue_ms,req.tracked = 500,True
        self.assertIn("先向左",self.cue())

    def test_untracked_or_interrupted_not_steady(self):
        req = self.request(9,"blue")
        req.blue_ms,req.tracked = 400,True
        for i in range(23):
            req.last_frame = 1. + i*.05
            text = self.cue()
        self.assertIn("握拳收招",text)
        req.last_frame += .3
        self.assertNotIn("握拳收招",self.cue())
        req.tracked = False
        self.assertIn("回到镜头",self.cue())

    @unittest.skipUnless(sys.platform=="darwin","Mac Chinese fonts")
    def test_uncropped_preview(self):
        import numpy as np
        from course.panel import render
        frame = np.full((360,640,3),37,np.uint8)
        for mode in ("guide","film","demo"):
            for n in (1,4,6,7,10,11):
                self.request(n,"void")
                out=render(frame,self.link,mode)
                self.assertEqual(out.shape,(528,640,3))
                np.testing.assert_array_equal(out[:360], frame)
