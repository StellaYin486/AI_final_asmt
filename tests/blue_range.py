"""Blue steering scenarios for the isolated tModLoader client in check_red."""
import re

from ai_backend import blue_replay as br


class Disconnect:
    """The shared socket context closes on generator completion, without END."""

    end_ms = 2600

    def messages(self):
        for ms, message in br.demo().messages():
            if ms > self.end_ms:
                return
            yield ms, message


def scenarios(replay, manual):
    first = ([br.training_replay(21), br.training_replay(31)] if manual or replay
             else [br.demo(), br.demo()])
    if manual:
        return [*first, br.demo()]
    # The client presses G in round four. In round five the server drops the link.
    return [*first, br.demo(), br.demo(), Disconnect()]


def verify(folder, log, plan):
    print(log)
    assert "Blue practice=True" in log and "Finished blue practice=False active=False" in log
    assert log.count("tML routed G=True") == 6
    for name in ("charge", "caught", "move", "close"):
        assert (folder / (name + ".png")).stat().st_size > 1000, name
    ends = [line for line in log.splitlines() if "blueEnd=" in line]
    assert len(ends) == len(plan) == 5
    for n, (line, action) in enumerate(zip(ends, plan), 1):
        values = dict(re.findall(r"(\w+)=(\S+)", line))
        assert int(values["blueEnd"]) == int(values["shots"]) == n, line
        health, initial = map(int, values["life"].split("/"))
        assert health == initial > 0 and values["active"] == "False", line
        assert abs(float(values["recognition"]) - 1.) < .1, line
        assert abs(float(values["speed"]) - 1.) < .1, line
        assert int(values["close"]) == 1 and float(values["energy"]) == 1., line
        assert int(values["pulses"]) >= 2 and 0 <= float(values["near"]) <= 16, line
        stop = action.end_ms / 1000
        assert stop - .12 <= float(values["stop"]) <= stop + .45, line
        assert int(values["after4"]) == int(n <= 4), line

        # Compare the directions and world-space displacement separately.
        # A rightward return from a left excursion need not cross the spawn point.
        if n == 5:
            left, right = True, False
        else:
            left = any(x < 0 for _, x, _ in action.axes)
            right = any(x > 0 for _, x, _ in action.axes)
        assert (int(values["left"]), int(values["right"])) == (left, right), line
        start, low, high, end = (float(values[k]) for k in ("start", "min", "max", "end"))
        assert low <= start <= high and low <= end <= high, line
        if left:
            assert start - low > 12, line
            if right:
                assert end - low > 12, line
            else:
                assert end < start - 12, line
        else:
            assert right and end > start + 12, line

    restored = re.findall(r"normal=(\d+) world=(\d+) ui=(\d+)", log)
    assert len(restored) == 5
    for n, (attempt, world, ui) in enumerate(restored, 1):
        assert int(attempt) == n and int(world) > 0 and abs(int(world) - int(ui)) < 2, restored
    print("PASS: Blue steering beyond 4 s, attraction, no damage, repeated G ignored, disconnect and recovery.")
