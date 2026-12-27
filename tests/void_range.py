"""Held seals, an early release and repeated G during a seal in the isolated client."""
import re

from ai_backend import red_replay as rr


def scenarios(replay, manual):
    held = rr.training_replay(trial=12, skill="void") if replay else rr.VOID_DEMO
    if manual:
        return [held]
    released = (rr.training_replay(trial=30, skill="void") if replay
                else rr.Replay(306, 1172, skill="void"))
    # In round three the client sends a second G at 0.9 s, before the scheduled cast.
    return [held, released, rr.VOID_DEMO, rr.VOID_DEMO]


def verify(folder, log, plan):
    print(log)
    assert "Void practice=True" in log and "Finished void practice=False active=False" in log
    assert log.count("tML routed G=True") == 5
    for name in ("charge", "expand", "open", "hold", "close"):
        assert (folder / (name + ".png")).stat().st_size > 1000, name
    ends = [line for line in log.splitlines() if "voidEnd=" in line]
    assert len(ends) == len(plan) == 4
    assert plan[1].charge_ms is None and plan[1].lock_ms is not None
    assert plan[2].lock_ms < 900 < plan[2].end_ms
    for n, (line, action) in enumerate(zip(ends, plan), 1):
        values = dict(re.findall(r"(\w+)=(\S+)", line))
        assert int(values["voidEnd"]) == n and values["active"] == "False", line
        health, initial = map(int, values["life"].split("/"))
        assert health == initial > 0 and float(values["energy"]) == 1., line
        assert abs(float(values["recognition"]) - 1.) < .1, line
        assert int(values["shots"]) == (1, 1, 2, 3)[n-1], line
        success = n in (1, 3, 4)
        assert all(int(values[k]) == int(success) for k in ("bullet", "shattered", "resumed")), line
        if success:
            assert action.charge_ms == action.end_ms - action.lock_ms >= rr.VOID_HOLD_MS
            assert abs(float(values["speed"]) - 1.) < .1, line
            assert 220 <= int(values["frozen"]) <= 240 and float(values["drift"]) == 0., line
            assert float(values["walked"]) > 5 and float(values["friendlyTravel"]) > 30, line
        else:
            assert int(values["frozen"]) == 0 and float(values["speed"]) == 0., line

    restored = re.findall(r"normal=(\d+) world=(\d+) ui=(\d+)", log)
    assert len(restored) == 4
    for n, (attempt, world, ui) in enumerate(restored, 1):
        assert int(attempt) == n and int(world) > 0 and abs(int(world) - int(ui)) < 2, restored
    print("PASS: Void activation, release cancellation, repeated G ignored, freeze, shatter and recovery.")
