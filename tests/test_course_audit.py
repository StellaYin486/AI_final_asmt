"""Synthetic, deterministic event tests. These fixtures are never scored as human data."""
import json
from pathlib import Path
import tempfile
import unittest

from course import audit
from course.session import TRIALS


def step(check):
    return next(t for t in TRIALS if t.check==check)


class CourseTests(unittest.TestCase):
    def test_cancellation_has_to_be_intentional_and_sent(self):
        cancel = step("cancel")
        stop = [{"event":{"event":"cancel","reason":"released"}}]
        wire = [["READY"],["LOCK","void","334"],["CANCEL"]]
        self.assertTrue(audit.mark(cancel,wire,stop,"已取消"))
        self.assertFalse(audit.mark(cancel,wire[:-1],stop,"已取消"))
        self.assertFalse(audit.mark(cancel,wire,[],"本轮超时"))
        self.assertFalse(audit.mark(cancel,wire+[["CAST","void","1834","1500"]],stop,""))

    def test_short_timeout_or_hand_loss_cannot_pass_as_open_control(self):
        rows=[dict(t=i*.04,count=1,event=None) for i in range(100)]
        self.assertTrue(audit.mark(step("other"),[],rows,"本轮结束"))
        self.assertFalse(audit.mark(step("timeout"),[],rows,"本轮结束"))
        self.assertFalse(audit.mark(step("other"),[],rows[:14],"本轮结束"))
        for r in rows: r["count"]=0
        self.assertFalse(audit.mark(step("other"),[],rows,"本轮超时"))
        self.assertTrue(audit.mark(step("timeout"),[],rows,"本轮超时"))
        self.assertFalse(audit.mark(step("timeout"),[],rows,"连接已断开"))

    def test_quick_and_full_use_wire_charge(self):
        for charge in (619,620):
            w=[["LOCK","purple","345"],["CAST","purple","1900",str(charge)]]
            self.assertEqual(audit.mark(step("full"),w,[],""),charge==620)
            self.assertEqual(audit.mark(step("quick"),w,[],""),charge==619)

    def test_neutral_must_be_tracked_after_both_turns(self):
        def axis(t,x,tracked=True):
            return {"t":t,"event":{"event":"axis","tracked":tracked,"axis":x}}
        frames=[axis(0,1),axis(.04,-1)]+[axis(i*.04,0) for i in range(2,18)]
        self.assertTrue(audit.motion_ok(frames,"steer"))
        self.assertFalse(audit.motion_ok(frames,"still"))
        self.assertTrue(audit.motion_ok(frames[2:],"still"))
        self.assertFalse(audit.motion_ok(frames[:4]+[axis(2,0)],"steer"))
        self.assertFalse(audit.motion_ok(frames[:4]+[axis(i*.04,0,False) for i in range(4,15)],"steer"))
        self.assertFalse(audit.motion_ok(frames+[axis(1,1)],"steer"))

    def card(self, folder, label="red"):
        header=dict(kind="meta",source="training-replay",version=1,model=audit.MODE,
                    digest=audit.DIGEST,rule=audit.VERSION,guided=False)
        rows=[dict(kind="wire",sequence=1,body="READY",unix_ms=1000),
              dict(kind="frame",t=.31,unix_ms=1310,age_ms=30,count=1,proposal=True,
                   event=dict(event="lock",skill="red"),prediction=dict(ms=.2,label=label,raw=label)),
              dict(kind="wire",sequence=2,body="LOCK red 310",unix_ms=1311),
              dict(kind="wire",sequence=3,body="CAST red 1650 1320",unix_ms=2650),
              dict(kind="close",reason="已发送",unix_ms=2651)]
        (folder/"course.jsonl").write_text("\n".join(json.dumps(line) for line in
                        [header]+[dict(row,number=1) for row in rows]),encoding="utf8")

    def test_release_must_be_confirmed_by_the_game(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            self.card(folder)
            def record():
                return audit.analyze(folder)["records"][0]
            self.assertIsNone(record()["source_confirmed"])
            for count,skill,time,ok in [(1,"red",2660,True),(0,"red",2670,False),
                         (1,"blue",2670,False),(1,"red",2110,False),(2,"red",2670,False)]:
                (folder/"probe.log").write_text(
                    "12:01 manualGesture state=Ready shots=0 skill=- utcMs=1004\n"
                    f"12:02 manualGesture state=Idle shots={count} skill={skill} utcMs={time}\n")
                self.assertEqual(record()["source_confirmed"],ok)
                self.assertEqual(record()["game_log_delta_ms"],10 if ok else None)

    def test_conflicting_model_vote_invalidates_result(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            self.card(folder,"void")
            with self.assertRaises(ValueError):audit.analyze(folder)

    def test_export_keeps_original_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            self.card(folder)
            self.assertIn("训练关键点",audit.save(folder))
            result=(folder/"联测结果.json").read_bytes()
            with self.assertRaises(FileExistsError):audit.save(folder)
            self.assertEqual((folder/"联测结果.json").read_bytes(),result)
