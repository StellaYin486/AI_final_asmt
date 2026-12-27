"""No camera, game, files or model required for the synthetic checks."""
from unittest import TestCase, skipUnless
from unittest.mock import patch

from gesture_lab import joint_replay as jr


class ReplayTests(TestCase):
    def test_epoch_and_input_isolation(self):
        original = dict(t=1.6, count=0, side=None, points=None, raw_count=0, label="hold_pair",
                        event="cast", quality={"fired": True}, axis=1., state="active")
        with patch.object(jr.joint, "Tracker") as tracker:
            tracker.return_value.push.return_value = None
            jr.replay(640, 360, [dict(original, t=.5), original], 1.25, {}, 1.5)
            tracker.return_value.push.assert_called_once_with(
                dict(t=.35, count=0, side=None, points=None, raw_count=0))
        self.assertEqual(original["t"], 1.6)

    def test_cutoff_and_loss_are_distinct(self):
        a = dict(label="seal_parallel", trial=3)
        lock = dict(t=.4, state="locked", event="lock", skill="void", reason=None)
        row = dict(lock, t=1.6, event=None)
        cutoff = jr.score("void2", a, [lock, row], 1.5)
        self.assertEqual(cutoff.result, "记录截断")
        lost = dict(row, event="cancel", state="cancelled", reason="lost")
        self.assertEqual(jr.score("void2", a, [lock, lost], 1.5).result, "跟踪中断")
        self.assertEqual(jr.score("void2", a, [lock, dict(row, event="cast")], 1.).result, "按时释放")

    def test_wrong_skill_cancel_and_duplicate(self):
        a = dict(label="purple", trial=12, cue_s=1.25)
        lock = dict(t=.4, state="locked", event="lock", skill="purple", reason=None)
        cast = dict(lock, event="cast", t=1.9)
        self.assertEqual(jr.score("blue2", a, [lock, cast], 1.5).result, "按时释放")
        self.assertEqual(jr.score("blue2", a, [lock, cast, cast], 1.5).result, "重复事件")
        wrong = jr.score("blue2", a, [dict(lock, skill="blue"), dict(cast, skill="blue")], 1.5)
        self.assertTrue(wrong.wrong_cast and wrong.wrong_lock)
        cancel = dict(label="cancel_pair", trial=5)
        void = dict(lock, skill="void")
        for reason, wanted in (("released", "成功取消"), ("lost", "取消未确认")):
            event = dict(void, event="cancel", reason=reason, t=.9)
            self.assertEqual(jr.score("void3", cancel, [void, event], 1.5).result, wanted)

    @skipUnless(all((jr.HOME / b).is_dir() for b in (jr.LEFT, *jr.SESSIONS.values())),
                "Private development records absent")
    def test_local_regression(self):
        cfg, cases = jr.sessions()
        self.assertEqual(len(cases), 58)
        results = {s: jr.run(cases, cfg, s) for s in (1., 1.5)}
        for delay, rows in results.items():
            by_id = {(r.phase, r.number): r for r in rows}
            self.assertEqual(by_id["blue2",12].skills("cast"), ["purple"])
            self.assertEqual(by_id["void3",5].result, "误释放" if delay == 1. else "成功取消")
            self.assertEqual(by_id["void3",10].result, "成功取消")
            self.assertEqual(len([r for r in rows if r.blue and r.blue["expected_end"]]), 6)
            self.assertEqual(len([r for r in rows if r.blue and r.blue["sign"] and r.blue["stopped"]]), 4)
            self.assertFalse([r for r in rows if r.wrong_lock or r.result == "重复事件"])
        self.assertIn("记录截断", jr.report(results))
