"""Red and Purple use the same isolated client. These cases differ in timings and metrics."""
import re

from ai_backend import red_replay as rr


def scenarios(replay, manual):
    full = rr.training_replay(skill="purple") if replay else rr.Replay(343, 2610, 2200, "purple")
    early = rr.Replay(350, 727, 310, "purple")
    if manual:
        return [full, early]
    hold = (rr.training_replay(skill="purple", trial=19) if replay
            else rr.Replay(280, 4000, skill="purple"))
    return [full, early, rr.PURPLE_DEMO, rr.Replay(350, 1036, 620, "purple"), hold, rr.DEMO]


def verify(folder, log, plan):
    print(log)
    assert "Purple practice=True" in log and "Finished practice=False active=False" in log
    assert len(plan) == 6 and log.count("tML routed G=True") == 7
    for name in ("fusion", "hover", "launch", "early", "flight", "rift", "closing"):
        assert (folder/(name+".png")).stat().st_size > 1000, name
    ends = re.findall(r"done=(\d+) shots=(\d+) impacts=(\d+) active=False life=(\d+)/(\d+) contacts=(\d+) range=([\d.]+)", log)
    assert len(ends) == 6
    for n, row in enumerate(ends, 1):
        attempt, shots, impacts, hp, initial, contacts = map(int, row[:6])
        assert attempt == n and shots == (min(n, 4) if n != 6 else 1), row
        assert hp == initial and impacts == int(n == 6), row
        assert re.search(rf"shot={n} state=Charging/Idle", log)
        if n <= 4:
            assert float(row[6]) == 720 and re.search(rf"shot={n} state=Idle/Closing", log), row
            if n != 3:
                assert contacts >= 3, row  # orb and repeated fissure contacts
            m = re.search(rf"shot={n} state=Idle/Flying .*?charge=(\d+) radius=([\d.]+) energy=0.00 world=(\d+) ui=(\d+)", log)
            assert m, n
            ms = plan[n-1].charge_ms
            radius = 21*(2.2 if ms >= 620 else 1.1 + .7*ms/620)
            assert int(m[1]) == ms and abs(float(m[2]) - radius) < .002, m.groups()
            assert abs(int(m[3])/int(m[4]) - 1.) < .1
        elif n == 5:
            assert contacts == 0 and not re.search(r"shot=5 state=Idle/Flying", log)
        else:
            assert re.search(r"shot=6 state=Idle/Enemy", log)
    restored = re.findall(r"normal=\d+ world=(\d+) ui=(\d+)", log)
    assert len(restored) == 6 and all(abs(int(w)-int(u)) < 2 for w,u in restored)
    print("PASS: Purple full, half, 619 vs 620, range, sustained contacts, no cast on hold, recovery and Red.")
