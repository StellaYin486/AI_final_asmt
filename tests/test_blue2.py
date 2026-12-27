"""Motion and label continuity of the second Blue prototype, without a camera."""
import unittest

from gesture_lab import blue2
from tests.test_blue import frame, FIST, OPEN


class BlueSteeringTests(unittest.TestCase):
    def setUp(self):
        self.tr = blue2.Tracker(640,360)
        self.i=0

    def step(self, angle, *, pose=OPEN, tag="Left", dx=0., raw=1):
        row=frame(self.i/30,pose,angle,dx)
        self.i+=1
        row.update(side=tag,raw_count=raw)
        return self.tr.push(row)

    def hold(self, angle, n=15, **kw):
        return [self.step(angle,**kw) for _ in range(n)]

    def start(self, angle=60):
        self.hold(0,pose=FIST)
        self.assertEqual(self.hold(0)[-1].state,"active")
        self.hold(angle)

    def test_speed_and_large_tilt(self):
        self.start(0)
        self.assertEqual(self.hold(8)[-1].axis,0)
        self.assertAlmostEqual(self.hold(33)[-1].axis,.50,places=3)
        for angle in (61,82,98,-82):
            self.assertEqual(self.hold(angle)[-1].axis,1 if angle>0 else -1)
        self.assertEqual(self.hold(0)[-1].axis,0.)
        self.assertTrue(self.tr.tracked)
        self.assertEqual(self.hold(110)[-1].state,"ended")

    def test_valid_open_hand_during_eleven_frame_flip(self):
        self.start()
        outs=self.hold(60,n=11,tag="Right")+self.hold(60,n=4)
        self.assertTrue(all(o.axis>.95 and o.state=="active" for o in outs))
        self.assertFalse(self.tr.tag_grace)
        self.assertEqual(self.hold(0)[-1].axis,0.)
        self.assertEqual(self.hold(0,pose=FIST)[-1].state,"ended")
        self.assertEqual(self.tr.end_reason,"fist")

    def test_no_extension_for_ambiguity_overload_or_dropouts(self):
        for kw in (dict(raw=2),dict(dx=34),dict(pose=None)):
            self.setUp()
            self.start()
            self.hold(60,n=3,tag="Right")
            self.assertTrue(self.tr.tag_grace)
            self.assertEqual(self.step(60,tag="Right",**kw).axis,0)
            self.assertFalse(self.tr.tag_grace)
        self.setUp()
        self.start()
        self.assertEqual(self.hold(60,n=14,tag="Right")[-1].axis,0)
        self.assertEqual(self.hold(60,n=10,tag="Right")[-1].state,"ended")

    def test_cannot_arm_or_cast_under_wrong_tag(self):
        self.hold(0,pose=FIST,tag="Right")
        self.assertEqual(self.tr.state,"idle")
        self.hold(0,pose=FIST)
        self.assertEqual(self.tr.state,"armed")
        self.assertFalse(any(o.event=="cast" for o in self.hold(60,tag="Right")))
