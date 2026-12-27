"""Timed landmarks for the isolated client only. No held-out or camera input."""
from pathlib import Path
import time

import numpy as np

from ai_backend.gesture_link import CALIBRATION, process_frame
from gesture_lab import joint, mixed_data
from gesture_lab.session import load_json

DESK = "20261221T134451589127Z_train_desk_bfd0af18"
CLIPS = (None, 8, 16, 31, 30, 12, 15)


def load_clips(root=mixed_data.ROOT):
    folder = Path(root) / DESK
    def read(n=None):
        file = folder / ("session.json" if n is None else f"trial_{n:03d}.json")
        if folder.is_symlink() or file.is_symlink():
            raise ValueError("训练记录的路径不正确。")
        data = load_json(file)
        if data["phase"] != "train_desk" or data["split"] != "train":
            raise ValueError("自动检查只使用指定的第一批训练动作。")
        if n is not None and (data["session"] != DESK or data["trial"] != n or
                               data["interrupted"] or data["quality"]["missing_steps"]):
            raise ValueError("训练片段不完整。")
        return data
    meta = read()
    if meta["id"] != DESK or not meta["mirrored"]:
        raise ValueError("缺少第一批镜像采集。")
    cal = joint.calibration([read(i) for i in (1,2,3)])
    if any(cal[k] != CALIBRATION[k] for k in CALIBRATION if k != "rule"):
        raise ValueError("实机校准与镜像预览不匹配。")
    clips = []
    for n in CLIPS:
        if n is None:
            clips.append([(i/30, []) for i in range(120)])
            continue
        item = read(n)
        if (item["width"], item["height"]) != (640, 360):
            raise ValueError("片段尺寸不一致。")
        sequence = []
        for row in item["rows"]:
            samples = row.get("hands", ()) if row["count"] != 1 else (row,)
            if len(samples) != row["count"]:
                raise ValueError("缺少完整关键点。")
            sequence.append((row["t"], [(np.asarray(h["points"]), h["side"]) for h in samples]))
        clips.append(sequence)
    return clips


class TimedSource:
    """Substitute only the landmark detector. Exercise the actual decision loop."""

    def __init__(self):
        self.clips = load_clips()
        self.number = self.index = 0
        self.image = np.zeros((360,640,3), np.uint8)

    def detect(self, frame):
        return frame, self.hands, 0.

    def step(self, link):
        req = link.poll()
        if req is None:
            time.sleep(.004)
            return
        if link.rounds > len(self.clips):
            raise RuntimeError("游戏产生了多余的识别请求。")
        if link.rounds != self.number:
            self.index, self.number = 0, link.rounds
        samples = self.clips[self.number-1]
        if self.index < len(samples):
            delta, self.hands = samples[self.index]
        else:
            delta, self.hands = samples[-1][0]+(self.index+1-len(samples))/30, []
        captured = req.start + delta
        delay = captured + .070 - time.monotonic()
        if delay > 0:
            time.sleep(min(delay, .005))
            return
        self.index += 1
        process_frame(link, self, self.image, captured)
