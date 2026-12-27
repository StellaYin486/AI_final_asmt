"""Offline checks only. No participant data, camera, network or game."""
import unittest
import math
import numpy as np

from gesture_lab.blue import Tracker
from tests.test_red_motion import sequence
from tests.test_gesture_features import palm

SIZE = np.array([640.,360.,640.])
FIST = np.array(sequence("fist")[0]["points"]) * SIZE
INDEX = np.array(sequence("hold")[0]["points"]) * SIZE
OPEN = palm()


def frame(t, points, angle=0., dx=0., mirror=False):
    if points is None:
        return dict(t=t, count=0, points=None)
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    p = (points-points[0]) @ [[c, s, 0.], [-s, c, 0.], [0., 0., 1.]]
    p += [320.+dx, 240., 0.]
    if mirror:
        p[:,0] = 640.-p[:,0]
    return dict(t=t, count=1, side="Left", points=(p/SIZE).tolist())


class Trace:
    def __init__(self, fps=30, mirror=False, invert_x=False):
        self.fps, self.mirror, self.i = fps, mirror, 0
        self.tracker = Tracker(640,360,invert_x=invert_x,mirrored=not mirror)
        self.events = []
        self.samples = []

    def feed(self, p, angle=0, seconds=.40, dx=0):
        for _ in range(max(1,round(seconds*self.fps))):
            out = self.tracker.push(frame(self.i/self.fps,p,angle,dx,self.mirror))
            self.i += 1
            if out.event:
                self.events.append(out.event)
            self.samples.append(out.axis)
        return out

    def activate(self, angle=-12):
        self.feed(FIST,angle)
        return self.feed(OPEN,angle)


class BlueTest(unittest.TestCase):
    def test_neutral_then_left_stop_right_and_no_second_cast(self):
        for fps in (15, 24, 30, 60):
            with self.subTest(fps=fps):
                r=Trace(fps)
                self.assertEqual(r.activate().state, 'active')
                self.assertEqual(max(map(abs, r.samples)),0)
                self.assertLess(r.feed(OPEN,-37).axis,-.50)
                self.assertEqual(r.feed(OPEN,-12).axis,0)
                self.assertGreater(r.feed(OPEN,22).axis,.90)
                self.assertEqual(r.feed(FIST).state,'ended')
                self.assertEqual(r.tracker.end_reason,'fist')
                self.assertFalse(r.tracker.tracked)
                self.assertEqual(r.feed(OPEN,30).axis,0)
                self.assertEqual(r.events,['arm','cast','end'])

    def test_threshold_distinguishes_tremor_from_sustained_tilt(self):
        r=Trace()
        r.activate(0)
        for a in [-5,4,-8,6,0,9]:
            self.assertEqual(r.feed(OPEN,a,seconds=.13).axis,0)
        slow=r.feed(OPEN,14).axis
        fast=r.feed(OPEN,27).axis
        self.assertTrue(0 < slow < fast < 1)
        self.assertEqual(r.feed(OPEN,42).axis,1.)
        self.assertGreater(r.feed(OPEN,8).axis,0)
        self.assertEqual(r.feed(OPEN,5).axis,0)

    def test_open_only_index_and_short_fist_do_not_arm(self):
        for pose,seconds in [(FIST,.1),(OPEN,.4),(INDEX,.6),(None,.6)]:
            r=Trace()
            r.feed(pose,seconds=seconds)
            r.feed(OPEN,35)
            self.assertEqual(r.events,[])

    def test_mirror_only_changes_output_sign(self):
        def steer(mirror,invert):
            r=Trace(mirror=mirror,invert_x=invert)
            r.activate()
            return r.feed(OPEN,12).axis
        self.assertAlmostEqual(steer(False,False),-steer(True,False))
        self.assertAlmostEqual(steer(False,False),steer(True,True))

    def test_translation_does_not_steer(self):
        r=Trace()
        r.activate()
        for dx in range(-5,-100,-5):
            self.assertEqual(r.feed(OPEN,-12,.04,dx).axis,0)

    def test_loss_stops_immediately_and_expires(self):
        r=Trace()
        r.activate()
        self.assertGreater(r.feed(OPEN,14).axis,0)
        self.assertEqual(r.feed(None,seconds=.05).axis,0)
        self.assertGreater(r.feed(OPEN,14).axis,0)
        self.assertEqual(r.feed(None,seconds=.4).state,'ended')
        self.assertEqual(r.tracker.end_reason,'lost')
        self.assertEqual(r.tracker.end().event,None)
        self.assertEqual(r.tracker.end_reason,'lost')
        self.assertEqual(r.events,['arm','cast','end'])

    def test_multi_hand_jump_and_timeout(self):
        for bad in [dict(t=1.,count=2,points=None),frame(.81,OPEN,dx=200),frame(1.31,OPEN)]:
            r=Trace()
            r.activate()
            self.assertEqual(r.tracker.push(bad).event,"end")
        r=Trace()
        r.feed(FIST)
        r.feed(INDEX,seconds=1.6)
        r.feed(OPEN)
        self.assertNotIn('cast',r.events)

    def test_upward_palm_cannot_cast_after_correct_fist(self):
        r=Trace()
        r.feed(FIST)
        # Tilt out of the image plane. Fingers stay straight and separated.
        a=math.radians(55)
        c,s=math.cos(a),math.sin(a)
        up=(OPEN-OPEN[0]) @ [[1,0,0],[0,c,s],[0,-s,c]]
        from gesture_lab.blue import measure
        m=measure(frame(0,up)['points'],640,360)
        self.assertTrue(m.opened)
        self.assertLess(m.normal_z,.70)
        self.assertEqual(r.feed(up).state,"armed")
        self.assertEqual(r.events,["arm"])
        self.assertEqual(r.feed(OPEN).state,"active")

    def test_hand_choice_screen_normal_and_output_sign_are_separate(self):
        for tag,mirror in [('Right',False),('Left',True),('Right',True)]:
            for invert in (False,True):
                tr=Tracker(640,360,invert_x=invert)
                for i in range(30):
                    r=frame(i/30,FIST if i<12 else OPEN,mirror=mirror)
                    tr.push(dict(r,side=tag))
                self.assertNotEqual(tr.state,'active')
        # Camera label mapping can be recalibrated independently.
        t=Tracker(640,360,right_tag='Right')
        for i in range(30):
            r=frame(i/30,FIST if i<12 else OPEN)
            t.push(dict(r,side='Right' if i%5 else 'Left'))
        self.assertEqual(t.state,'active')

    def test_no_cast_on_hand_swap(self):
        r=Trace()
        r.feed(FIST)
        self.assertEqual(r.events,['arm'])
        for i in range(12,30):
            r.tracker.push(dict(frame(i/30,OPEN),side='Right'))
        self.assertNotEqual(r.tracker.state,'active')

    def test_keyboard_hand_and_detection_order(self):
        tr=Tracker(640,360)
        events=[]
        for i in range(36):
            right=frame(i/30,FIST if i<12 else OPEN,angle=30 if i>=20 else 0)
            left=frame(i/30,OPEN,angle=-25,dx=140,mirror=True)
            hands=[(right['points'],'Left'),(left['points'],'Right')]
            out=tr.push_hands(i/30,hands if i%2 else hands[::-1])
            if out.event:
                events.append(out.event)
        self.assertEqual(events,['arm','cast'])
        self.assertGreater(out.axis,.75)
        ambiguous=[(h[0],'Left') for h in hands]
        self.assertEqual(tr.push_hands(1.2,ambiguous).axis,0)
        self.assertEqual(tr.push_hands(1.55,ambiguous).event,'end')

    def test_exact_boundaries_after_smoothing(self):
        r=Trace()
        r.activate(0)
        self.assertGreater(r.feed(OPEN,10,seconds=1).axis,0)
        self.assertEqual(r.feed(OPEN,6,seconds=1).axis,0)

    def test_fist_orientation_for_arm_and_end(self):
        from gesture_lab.blue import FIST_FACE, measure
        c,s=math.cos(math.radians(55)),math.sin(math.radians(55))
        sideways=(FIST-FIST[0]) @ [[c,0,s],[0,1,0],[-s,0,c]]
        pose=measure(frame(0,sideways)['points'],640,360)
        self.assertTrue(pose.fist)
        self.assertLess(pose.normal_z,FIST_FACE)
        r=Trace()
        r.feed(sideways)
        r.feed(OPEN)
        self.assertEqual(r.events,[])
        r.activate()
        self.assertEqual(r.feed(sideways).state,'ended')
        self.assertEqual(r.tracker.end_reason,'pose')

    def test_reclose_must_be_continuous_and_neutral_is_tracked(self):
        r=Trace()
        r.activate(0)
        self.assertTrue(r.tracker.tracked)
        for p,frames in [(FIST,3),(None,1),(FIST,3)]:
            self.assertEqual(r.feed(p,seconds=frames/30).state,'active')
            self.assertFalse(r.tracker.tracked)
        self.assertEqual(r.feed(OPEN,seconds=.1).axis,0)
        self.assertTrue(r.tracker.tracked)
        r.feed(FIST,seconds=.17)
        self.assertEqual(r.tracker.end_reason,'fist')
        self.assertEqual(r.events,['arm','cast','end'])

    def test_lower_requires_downward_exit_not_just_lost_hand(self):
        for moving in (False, True):
            r=Trace()
            r.activate(0)
            for i in range(18):
                sample=frame(r.i/r.fps,OPEN)
                if moving:
                    for point in sample['points']:
                        point[1] += (i+1)*7/360
                r.tracker.push(sample)
                r.i += 1
            self.assertEqual(r.feed(None,seconds=.4).state,'ended')
            self.assertEqual(r.tracker.end_reason,'lower' if moving else 'lost')

    def test_different_fist_and_palm_labels(self):
        tracker=Tracker(640,360,fist_tag='Right',right_tag='Left')
        events=[]
        for i,p in enumerate([FIST]*12+[OPEN]*12+[FIST]*9):
            row=frame(i/30,p)
            row['side']='Right' if p is FIST else 'Left'
            out=tracker.push(row)
            if out.event:
                events.append(out.event)
                self.assertEqual(tracker.tracked,out.event=='cast')
        self.assertEqual(events,['arm','cast','end'])
        self.assertEqual(tracker.end_reason,'fist')
        with self.assertRaises(ValueError):
            Tracker(640,360,fist_tag='?')

    def test_curl_before_closing_and_stale_input(self):
        r=Trace()
        r.activate()
        r.feed(INDEX,seconds=.20)
        self.assertEqual(r.feed(FIST,seconds=.17).event,'end')
        self.assertEqual(r.tracker.end_reason,'fist')
        r=Trace()
        r.activate()
        self.assertEqual(r.tracker.push(frame(1.4,OPEN)).event,'end')
        self.assertEqual(r.tracker.end_reason,'lost')
        self.assertFalse(r.tracker.tracked)
