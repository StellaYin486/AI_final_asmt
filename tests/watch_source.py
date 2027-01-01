"""Opt-in tML rehearsal with training landmarks, no physical device or prompt input."""
from pathlib import Path
import time
from tests.gesture_source import TimedSource, load_clips


def silence(seconds):
    return [(i/30, []) for i in range(round(seconds*30))]


def concat(*clips):
    built = []
    for clip in clips:
        offset = built[-1][0]+1/30 if built else 0
        built.extend((offset+t-clip[0][0],hands) for t,hands in clip)
    return built


class AutoSource(TimedSource):
    def __init__(self):
        import numpy as np
        self.number = self.index = 0
        self.image = np.zeros((360,640,3),np.uint8)
        train = Path(__file__).resolve().parents[1]/"work/gesture_mixed"
        _, red, purple, blue, cancel, seal, follow = load_clips(train)
        release = silence(.50)
        self.clips = [
            concat(silence(9.2), red),  # Exceed both the old 4 s and 8.5 s timers.
            concat(release, purple),
            concat(release, blue),
            concat(release, cancel),
            concat(release, seal),
            concat(seal[55:130], release, follow),   # Held seal must not repeat.
            concat(release, purple),                 # G during lock.
            concat(purple[:46], release, purple),    # Same fingers at resume.
            silence(6), silence(6), silence(6), silence(6),
        ]


def verify(folder, link):
    game = (folder/"probe.log").read_text(encoding="utf-8")
    text = (folder/"gesture.log").read_text(encoding="utf-8")
    releases = [s.split(" CAST ")[1].split()[0] for s in text.splitlines() if " CAST " in s]
    locks = [s.split(" LOCK ")[1].split()[0] for s in text.splitlines() if " LOCK " in s]
    if (releases != ["red","purple","blue","void","red","purple"] or
            locks != ["red","purple","blue","void","void","red","purple","purple"] or
            " END blue " not in text or "round=4 seq=3 CANCEL" not in text or
            "round=7 seq=3 CAST" in text or link.passed != 8 or link.watch.skipped < 40 or
            game.count("tML routed G=True") != 4 or "PASS watch" not in game or
            "PASS arena reset" not in game or "PASS idle combat" not in game):
        raise RuntimeError(f"请核对连续施法记录。{folder}")
    print("PASS auto · 4 招共 6 次，主动松印、保持不重复、G 暂停与恢复、背包中断、普攻与复位。")
