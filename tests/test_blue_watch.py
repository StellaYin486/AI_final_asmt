"""Regression for a right fist opening during the automatic practice session.
No camera, key presses, or interactive coaching.
"""
import unittest

from ai_backend.gesture_link import CALIBRATION
from gesture_lab import blue, joint
from tests.test_blue import FIST, OPEN, INDEX, frame


def armed(automatic=True):
    tracker=joint.Tracker(640,360,CALIBRATION,continuous=automatic)
    events=[tracker.push(frame(i/30,FIST)) for i in range(16)]
    assert [(e["event"],e["skill"]) for e in events if e]==[("lock","blue")]
    return tracker


class BlueOpenTests(unittest.TestCase):
    def test_short_occlusion_needs_fresh_open_palm(self):
        for duration in (.101,.133,.1668,.18):
            with self.subTest(duration=duration):
                tr=armed()
                self.assertIsNone(tr.push(frame(.535,OPEN)))
                self.assertIsNone(tr.push(frame(.570,OPEN)))
                self.assertIsNone(tr.push(frame(.620,None)))
                self.assertIsNone(tr.push(frame(.670,None)))
                back=.570+duration
                for t in (0,.042,.080,.099):
                    self.assertIsNone(tr.push(frame(back+t,OPEN)))
                e=tr.push(frame(back+.101,OPEN))
                self.assertEqual((e["event"],e["skill"]),("cast","blue"))
                self.assertEqual(tr.blue_release_info(),("none",round(1000*duration),1))
                self.assertEqual(tr.push(frame(back+.14,OPEN))["event"],"axis")

    def test_no_borrowed_open_time_if_camera_stalls(self):
        tr=armed()
        tr.push(frame(.535,OPEN))
        tr.push(frame(.570,OPEN))
        for t in (.710,.745,.780):
            self.assertIsNone(tr.push(frame(t,OPEN)))
        self.assertEqual(tr.push(frame(.815,OPEN))["event"],"cast")

    def test_held_fist_and_single_finger_cannot_become_a_cast(self):
        tr=armed()
        self.assertIsNone(tr.push(frame(.625,FIST)))
        events=[tr.push(frame(.625+i/30,INDEX)) for i in range(1,40)]
        self.assertEqual([e["event"] for e in events if e],["cancel"])
        self.assertEqual(tr.blue_release_info()[0],"open_unconfirmed")

    def test_hard_breaks_still_cancel(self):
        for row,why in [
            (frame(.681,OPEN),"track_gap"),
            (frame(.681,None),"track_gap"),
            (frame(.625,OPEN,dx=48),"shift_after_gap"),
            (dict(frame(.625,OPEN),side="Right"),"side_after_gap"),
            (dict(frame(.625,OPEN),raw_count=2),"multiple"),
            (frame(.54,OPEN,dx=100),"jump"),
            (frame(.54,OPEN*1.60),"jump"),
        ]:
            with self.subTest(why=why):
                tr=armed()
                self.assertEqual(tr.push(row)["event"],"cancel")
                self.assertEqual(tr.blue_release_info()[0],why)
                self.assertTrue(tr.done)
                for i in range(15):
                    self.assertIsNone(tr.push(frame(1+i/30,OPEN)))

    def test_wrong_hand_or_unconfirmed_pose_cannot_recover(self):
        tr=armed()
        self.assertIsNone(tr.push(frame(.65,OPEN)))
        for i in range(1,31):
            self.assertIsNone(tr.push(dict(frame(.65+i/30,OPEN),side="Right")))
        self.assertEqual(tr.push(frame(1.80,OPEN))["event"],"cancel")
        self.assertTrue(tr.done)

    def test_repeated_holes_cannot_extend_the_release_deadline(self):
        tr=armed()
        events=[tr.push(frame(.5+i*.15,OPEN)) for i in range(1,11)]
        self.assertEqual([e["event"] for e in events if e],["cancel"])
        self.assertEqual(tr.blue_release_info()[0],"open_unconfirmed")

    def test_unchanged_manual_and_pre_lock_thresholds(self):
        tr=armed(False)
        self.assertEqual(tr.push(frame(.635,OPEN))["event"],"cancel")
        self.assertFalse(blue.Tracker(640,360).recover_open)
        tr=joint.Tracker(640,360,CALIBRATION,continuous=True)
        for t in (0.,.05,.10,.15,.284,.319,.354,.389,.424):
            self.assertIsNone(tr.push(frame(t,FIST)))
        for i in range(20):
            self.assertIsNone(tr.push(frame(.45+i/30,OPEN)))
        self.assertEqual(tr.state,"waiting")

    def test_control_still_expires_and_never_relaunches(self):
        tr=armed()
        for t in (.632,.666,.700):
            self.assertIsNone(tr.push(frame(t,OPEN)))
        self.assertEqual(tr.push(frame(.734,OPEN))["event"],"cast")
        self.assertEqual(tr.push(frame(1.08,OPEN))["event"],"end")
        self.assertTrue(tr.done)
        self.assertIsNone(tr.push(frame(1.12,OPEN)))

    def test_local_protocol_reports_only_a_summary(self):
        from tests.continuous_audit import Playback
        from unittest.mock import Mock
        learned=Mock()
        learned.predict.return_value=["blue"]
        for missing,expected,reason in ((3,"CAST","none"),(8,"CANCEL","track_gap")):
            machine=Playback(learned)
            lines=[]
            def record(line):
                lines.append(line)
                machine.record(line)
            machine.link.log=record
            try:
                # A new fist after an intentional open-palm reset is a
                # distinct command. Close with a fist only when steering.
                row_data=[FIST]*18+[None]*missing+[OPEN]*19
                if expected=="CAST":
                    row_data += [FIST]*10
                events=machine.clip([frame(i/30,p) for i,p in enumerate(row_data)])
                self.assertEqual([e[0] for e in events],
                    ["LOCK","CAST","END"] if expected=="CAST" else ["LOCK","CANCEL"])
                self.assertEqual(sum(e[0]=="CAST" for e in events),int(expected=="CAST"))
                details=[line for line in lines if line.startswith("blue_release ")]
                self.assertEqual(len(details),1)
                self.assertIn("reset="+reason,details[0])
                self.assertIn("recovered="+str(int(expected=="CAST")),details[0])
                self.assertNotIn(machine.key," ".join(lines))
                self.assertFalse(any(s in details[0] for s in ("points", "wrist", "image")))
            finally:
                machine.close()
