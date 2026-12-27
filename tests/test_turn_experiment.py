"""Isolated phase 2 trials with synthetic sequences and virtual devices only."""
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from gesture_lab.protocol import TURN,TURN_CUE,TURN_TRIALS,CASTS,TURN_LABELS,direction,duration,expected,schedule
from gesture_lab.session import Session,load_json,save_json,diagnostics
from gesture_lab.turn import verdict
from gesture_lab.audit import audit
from tests.test_purple_turn import sequence, WIDTH, HEIGHT, CUE

SAMPLES={"turn_cast":"release","turn_slow":"slow","turn_partial":"partial","turn_lower":"drop",
         "turn_direct":"no_charge","turn_hold":"hold"}


def recording(label):
    rows=sequence(SAMPLES[label],mirror=True)
    # Insert the charge prefix before the experiment cue, then extend final pose.
    shift=TURN_CUE-CUE
    for row in rows:
        row["t"]+=shift
    def timed(row,t):
        return dict(row,t=round(t,6))
    before=[timed(rows[0],i/30) for i in range(int(shift*30))]
    after=[timed(rows[-1],i/30) for i in range(int(rows[-1]["t"]*30)+1,120)]
    return before+rows+after


class TurnSession(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))

    def new(self):
        return Session.create("Left","triple","red_index","desk",TURN,self.home)

    def test_schedule_and_fixed_config(self):
        self.assertEqual(Counter(TURN_TRIALS),Counter(turn_cast=3,turn_slow=2,turn_hold=2,turn_partial=2,
                                                       turn_lower=2,turn_direct=2))
        for label in TURN_TRIALS:
            self.assertEqual(duration(TURN,label),4.)
            self.assertIsNone(expected(label,TURN,"red_index"))
            self.assertNotEqual(direction(TURN,label,.9),direction(TURN,label,1.4))
        for args in [("Right","triple","red_index"),("Left","index","red_index"),
                     ("Left","triple","red_thumb")]:
            with self.assertRaises(ValueError):
                Session.create(*args,"desk",TURN,self.home)
        s=self.new()
        self.assertEqual(s.meta['charge'],[4,8,12])
        self.assertEqual(s.meta['extended_at_charge'],[16,20])
        self.assertEqual(s.meta['palm'],"edge_on_stationary")
        self.assertEqual(s.meta['release'],"full_open_toward_camera")
        self.assertIs(s.meta['speed_required'],False)
        self.assertEqual(s.meta['red_charge'],"back_to_camera_index_up")
        self.assertEqual(s.meta['red_release'],"point_toward_camera")

    def test_detection_has_no_access_to_prompt_or_label(self):
        rows=recording("turn_cast")
        q=diagnostics("turn_cast",rows,WIDTH,HEIGHT,"triple")
        self.assertNotIn('flick',q)
        self.assertTrue(q['turn']['fired'])
        self.assertEqual(q["turn"], diagnostics("turn_direct",rows,WIDTH,HEIGHT,"triple")['turn'])
        example=dict(quality=q,label='turn_cast',cue_s=3.0)
        self.assertEqual(verdict(example),"提前触发")
        self.assertEqual(verdict(dict(example,cue_s=None)),"中断或缺少提示")
        self.assertEqual(verdict(dict(example,cue_s=1.25,label="turn_hold")),"误释放")

    def test_all_thirteen_and_restart(self):
        s=self.new()
        for i,label in enumerate(TURN_TRIALS):
            self.assertEqual(s.label,label)
            dest=s.filename()
            s.commit(recording(label),WIDTH,HEIGHT,TURN_CUE)
            record=load_json(dest)
            self.assertIsNone(record['target'])
            self.assertEqual(verdict(record),"正确释放" if label in CASTS else "正确拒绝")
            s=Session(s.path)
            self.assertEqual(s.index,i+1)
        self.assertTrue(s.done)
        s.report()
        report=(s.path/"quality.md").read_text()
        self.assertIn("完整动作正确释放 5/5",report)
        self.assertIn("对照正确拒绝 8/8",report)
        self.assertIn("自然张开 正确释放 3/3",report)
        self.assertIn("慢慢张开 正确释放 2/2",report)
        self.assertNotIn("转掌",report)
        self.assertIn("对照触发 0 次",audit(self.home))

    def test_two_finger_batches_are_replay_only(self):
        for phase in ("train","val","test"):
            with self.assertRaisesRegex(ValueError, "三指蓄力"):
                Session.create("Left","index","red_index","desk",phase,self.home)
        old = self.home / "fixture_train_old"
        old.mkdir()
        labels = schedule("train","red_index",0,legacy=True)
        save_json(old/"session.json",dict(id=old.name,schema=1,phase="train",finger="index",
                  red="red_index",seed=0,labels=labels))
        self.assertIn("slow_open",Session(old).meta["labels"])

    def test_no_mislabeled_slow_openings_in_future_batches(self):
        for phase,total,positive in [("train",30,5),("val",28,4),("test",40,6)]:
            s=Session.create("Left","triple","red_index","desk",phase,self.home)
            labels=s.meta["labels"]
            self.assertEqual(len(labels),total)
            self.assertEqual(labels,schedule(phase,"red_index",s.meta["seed"]))
            self.assertFalse(set(labels) & {"slow_open","purple","turn_flat"})
            self.assertTrue(set(TURN_LABELS).issubset(labels))
            self.assertEqual(sum(key in CASTS for key in labels),positive)
            for label in labels:
                path=s.filename()
                s.commit([dict(t=.01,points=None,side=None,count=0)],WIDTH,HEIGHT)
                sample=load_json(path)
                if label in TURN_LABELS:
                    self.assertEqual(sample["target"], "purple" if label in CASTS else "none")
                    self.assertEqual(sample["seconds"],4.)
                    if phase!="train":
                        self.assertEqual(direction(phase,label,.2), direction(phase,label,2.))
            s.report()
            self.assertTrue(Session(s.path).done)
        self.assertIn("训练采样 1  验证 1  盲测 1",audit(self.home))

    @unittest.skipUnless(sys.platform=="darwin","Mac Tk")
    def test_hidden_guided_ui(self):
        from tests.test_gesture_lab import DetectorStub, CameraStub
        from gesture_lab.window import Lab
        app=Lab(TURN,self.home)
        app.root.withdraw()
        cam=CameraStub()
        det=DetectorStub()
        def dummy():
            app.camera,app.detector=cam,det
        try:
            self.assertIsNone(app.camera)
            self.assertEqual(app.finger.get(),"拇、食、中指捏合")
            with patch.object(app,"_open_camera",side_effect=dummy),patch(
                "gesture_lab.window.messagebox.showerror",side_effect=AssertionError("Unexpected camera dialog")):
                app.begin()
                self.assertEqual(det.count,0)
                self.assertEqual(app.session.label,"turn_cast")
                app.next()
                app.root.after_cancel(app.timer)
                app.start-=4
                app.tick()
                app.root.after_cancel(app.timer)
                app.start-=1.4
                app.tick()
                self.assertIsNotNone(app.cue)
                self.assertGreater(det.count,0)
                app.rows=recording("turn_cast")
                app.review()
                self.assertIn("已见释放",app.prompt["text"])
                app.next()
                self.assertEqual(app.session.index,1)
        finally:
            app.close()
        self.assertTrue(cam.closed)
        app=Lab(TURN,self.home)
        app.root.withdraw()
        try:
            app.restore()
            self.assertEqual(app.session.index,1)
            self.assertIsNone(app.camera)
        finally:
            app.close()
