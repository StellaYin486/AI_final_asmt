"""Prompt schedule and local, append-only landmark records for mixed trials.

The prescribed start pose (skill) is separate from the intended release
(expected). Both refer to a whole trial, never to each individual frame.
Neither field is an input to the recognizer.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from random import Random
from uuid import uuid4
import os
import re
import tempfile

import numpy as np

from . import joint
from .session import load_json, save_json

ROOT = Path(__file__).resolve().parents[1] / "work" / "gesture_mixed"
VERSION = "mixed-1"
PHASES = {
    "pilot": "四术式联合验证",
    "train_desk": "训练 · 日常坐姿",
    "train_angle": "训练 · 距离或角度变化",
    "train_light": "训练 · 不同光照",
    "val": "验证 · 新时段",
    "test": "独立测试 · 新时段",
    "recheck": "专项复核 · 苍与无量空处",
}
PILOT_PHASES = ("pilot", "recheck")
ORIGINAL_SCHEDULE = "original"
FORMAL_SCHEDULE = "formal-2"
FORMAL_CANCEL_S = .80
CAL = joint.CAL
SKILLS = ("purple", "red", "blue", "void")
SEEDS = {name: 20261221 + i for i, name in enumerate(PHASES)}


@dataclass(frozen=True)
class Task:
    key: str
    title: str
    skill: str | None
    expected: str | None
    steps: tuple[tuple[float, str], ...]
    seconds: float = 4.
    cancel: bool = False

    @property
    def start(self):
        return " → ".join(text for _, text in self.steps)


def _single(key, title, prompt, skill="other", seconds=4.):
    return Task(key, title, skill, None, ((0., prompt),), seconds)


def _cast(skill, key, title, first, *steps, seconds=4.):
    return Task(key, title, skill, skill, ((0., first), *steps), seconds)


def _blue(direction, *, finish=5.8, seconds=7.):
    return _cast("blue", "blue_" + direction, "苍 · " + ("左倾" if direction == "left" else "右倾"),
                 FIST, (1.65, "张掌朝屏幕"), (3., "向左倾手腕" if direction == "left" else "向右倾手腕"),
                 (4.5, "回正并保持"), (finish, "重新握拳" if direction == "left" else "向下放手"),
                 seconds=seconds)


PURPLE = "左手掌心向上，拇食中三指捏合，另两指伸直"
RED = "左手小指侧靠屏幕，只竖食指"
FIST = "右手拳心朝屏幕握拳"
TASKS = [
    _single("cal_right", "校准 · 右手张掌", "仅右手入镜，掌心朝屏幕张开五指", None, 2.),
    _single("cal_fist", "校准 · 右手握拳", FIST, None, 2.),
    _single("cal_left", "校准 · 左手张掌", "仅左手入镜，掌心朝屏幕张开五指", None, 2.),
    _cast("purple", "purple_cast", "茈 · 张手", PURPLE, (1.85, "掌心不转，自然张开五指")),
    _cast("purple", "purple_slow", "茈 · 慢放", PURPLE, (1.65, "掌心不转，缓慢张开五指")),
    _cast("purple", "purple_quick", "茈 · 快放", PURPLE, (1.15, "掌心不转，立即张开五指")),
    _single("purple_hold", "茈 · 只蓄力", PURPLE + "，保持", "purple"),
    _cast("red", "red_cast", "赫 · 转腕", RED, (1.85, "转腕，食指指向屏幕")),
    _cast("red", "red_slow", "赫 · 慢放", RED, (1.65, "缓慢转腕，食指指向屏幕")),
    _cast("red", "red_quick", "赫 · 快放", RED, (1.15, "立即转腕，食指指向屏幕")),
    _single("red_hold", "赫 · 只蓄力", RED + "，保持", "red"),
    _blue("left"), _blue("right"),
    _cast("blue", "blue_center", "苍 · 静止", FIST, (1.65, "张掌朝屏幕，保持不动"),
          (5., "重新握拳"), seconds=6.2),
    _single("blue_hold", "苍 · 只握拳", FIST + "，不张掌", "blue"),
    _single("right_index", "对照 · 右手单指", "右手侧掌，只竖食指，保持"),
    _single("left_seal", "对照 · 左手结印", "左手侧掌，食指和中指交叉，保持"),
    _single("front", "对照 · 正面并指", "右手掌心朝屏幕，食指和中指并拢，保持"),
    _single("vee", "对照 · 剪刀手", "右手食指和中指张成 V 形，保持"),
    _single("right_open", "对照 · 直接张掌", "右手直接张掌朝屏幕，保持，不握拳"),
    _single("relaxed", "对照 · 自然抬手", "左手自然抬起，五指放松，保持"),
    _single("both", "对照 · 双手同时入镜", "同时抬手，左手只竖食指，右手握拳，保持", None),
    _single("empty", "对照 · 无手", "双手都留在镜头外", None),
]
for form, word in (("cross", "交叉"), ("pair", "并拢")):
    pose = "右手侧掌，食指中指" + word + "，其余收拢"
    TASKS.extend([
        _cast("void", "void_" + form, "无量空处 · " + word, pose + "，保持到结束", seconds=5.5),
        Task("cancel_" + form, "无量空处 · " + word + "后取消", "void", None,
             ((0., pose), (1.65, "立即张开五指，解除结印")), seconds=5.5, cancel=True),
    ])
BY_KEY = {task.key: task for task in TASKS}
PILOT = ("purple_cast", "purple_quick", "red_cast", "red_slow", "blue_left", "blue_right",
         "void_cross", "void_pair", "cancel_cross", "cancel_pair", "right_index",
         "left_seal", "front", "both", "empty")
GROUPS = (
    ("purple_cast", "purple_cast", "purple_slow", "purple_slow", "purple_quick", "purple_hold"),
    ("red_cast", "red_cast", "red_slow", "red_slow", "red_quick", "red_hold"),
    ("blue_left", "blue_left", "blue_right", "blue_right", "blue_center", "blue_hold"),
    ("void_cross", "void_cross", "void_pair", "void_pair", "cancel_cross", "cancel_pair"),
    ("right_index", "left_seal", "front", "vee", "right_open", "relaxed"),
)


def default_schedule(phase):
    return ORIGINAL_SCHEDULE if phase in PILOT_PHASES else FORMAL_SCHEDULE


def _formal_task(task):
    """New recordings only. Keep all prompts independent of model output."""
    if task.key in ("blue_left", "blue_right"):
        return _blue(task.key.removeprefix("blue_"), finish=6.5, seconds=8.5)
    if task.key == "blue_center":
        return replace(task, seconds=7.)  # Two seconds after the fist cue.
    if task.cancel:
        return replace(task, steps=(task.steps[0], (FORMAL_CANCEL_S, task.steps[1][1])))
    return task


def plan(phase, seed=None, *, schedule_id=None):
    """Three calibration trials followed by shuffled full gestures."""
    if phase not in PHASES:
        raise ValueError("未知采样阶段")
    if schedule_id is None:
        schedule_id = default_schedule(phase)
    if schedule_id not in (ORIGINAL_SCHEDULE, default_schedule(phase)):
        raise ValueError("该阶段不支持此提示时序")
    rng = Random(SEEDS[phase] if seed is None else seed)
    if phase == "recheck":
        # Its own fixed protocol, independent of changes to formal collection.
        tasks = [_blue(direction, finish=6.5, seconds=8.5) for direction in ("left", "right")]
        tasks.extend([BY_KEY["cancel_pair"], BY_KEY["cancel_cross"]])
        rng.shuffle(tasks)
        return [BY_KEY[k] for k in CAL] + tasks
    keys = list(PILOT) if phase == "pilot" else [k for g in GROUPS for k in g]
    if phase == "test":
        for group in GROUPS:
            keys.extend(rng.sample(sorted(set(group)), 2))
    for _ in range(100):
        rng.shuffle(keys)
        if all(a != b for a, b in zip(keys, keys[1:])):
            break
    tasks = [BY_KEY[k] for k in (*CAL, *keys)]
    return [_formal_task(t) for t in tasks] if schedule_id == FORMAL_SCHEDULE else tasks


def _time(value, seconds):
    value = float(value)
    if not 0 <= value <= seconds:
        raise ValueError("记录时间超出试次范围")
    return value


def _hand(hand):
    side = hand["side"]
    if side not in ("Left", "Right", "?", None):
        raise ValueError("未知手别标签")
    points = np.asarray(hand["points"], dtype=float)
    if points.shape != (21, 3) or not np.isfinite(points).all():
        raise ValueError("手部关键点异常")
    return dict(points=points.tolist(), side=side)


def _frames(rows, seconds, *, calibrating=False):
    """Keep landmarks and optional timing scalars. Never retain source images."""
    clean = []
    for row in rows:
        t = _time(row["t"], seconds)
        n = row["count"]
        if t >= seconds or (clean and clean[-1]["t"] >= t):
            raise ValueError("帧时间应严格递增且在采样窗口内")
        if type(n) is not int or n not in (0, 1, 2):
            raise ValueError("手数异常")
        item = dict(t=t, count=n, points=None, side=None)
        if calibrating and "decision_ms" in row:
            raise ValueError("校准时不进行手势决策")
        for key in ("detect_ms", "decision_ms"):
            if key in row:
                value = row[key]
                if type(value) not in (float, int) or not 0 <= value < float("inf"):
                    raise ValueError("帧耗时必须为非负有限数值")
                item[key] = float(value)
        if n == 1:
            item.update(_hand(row))
        elif n == 2:
            if len(row.get("hands", ())) != n:
                raise ValueError("双手记录缺少关键点")
            item["hands"] = [_hand(h) for h in row["hands"]]
        clean.append(item)
    return clean


def _events(events, seconds):
    out = []
    for seq, event in enumerate(events, 1):
        t = _time(event["t"], seconds)
        action, skill = event["event"], event["skill"]
        axis, tracked = float(event.get("axis", 0.)), event.get("tracked", False)
        reason, charge = event.get("reason"), event.get("charge_s")
        if (event["seq"] != seq or (out and t < out[-1]["t"])
                or action not in ("lock", "cast", "cancel", "axis", "end")
                or skill not in (*SKILLS, None) or type(tracked) is not bool
                or not -1 <= axis <= 1 or (action != "axis" and axis != 0)
                or (reason is not None and not re.fullmatch("[a-z_]{1,32}", reason))
                or (charge is not None and (action != "cast" or not 0 <= charge <= t + 1e-6))):
            raise ValueError("事件格式、顺序或参数异常")
        out.append(dict(t=t, seq=seq, event=action, skill=skill, tracked=tracked,
                        axis=axis, reason=reason, charge_s=charge))
    return out


class Session:
    """A committed trial can never be replaced, including an interrupted one."""

    def __init__(self, path):
        self.path = Path(path)
        self.meta = load_json(self.path / "session.json")
        m = self.meta
        self.phase = m["phase"]
        # Files collected before schedules were versioned must continue to
        # replay and resume with their original timings.
        self.schedule_id = m.get("schedule_id", ORIGINAL_SCHEDULE)
        if not isinstance(self.schedule_id, str):
            raise ValueError("批次提示时序无效")
        self.tasks = plan(self.phase, m["seed"], schedule_id=self.schedule_id)
        if (m["schema"] != VERSION or m["id"] != self.path.name
                or m["rule"] not in joint.RULES or m["voice_s"] != joint.VOICE_S
                or m["calibration"] != list(CAL) or not m["mirrored"]
                or m["cancel_cue"] != ("on_lock" if self.phase in PILOT_PHASES else "clock")
                or m["split"] != ("train" if self.phase.startswith("train_") else self.phase)
                or m["labels"] != [t.key for t in self.tasks]):
            raise ValueError("批次版本、目录或动作顺序不一致")
        files = sorted(self.path.glob("trial_*.json"))
        if len(files) > len(self.tasks):
            raise ValueError("试次数超出计划")
        self.index = len(files)
        self._summary = []
        for n, path in enumerate(files, 1):
            if path != self._file(n):
                raise ValueError("试次不连续，不能覆盖原记录")
            item = load_json(path)
            task = self.tasks[n-1]
            if item["seconds"] != task.seconds:
                raise ValueError("采样时长与批次提示时序不一致")
            if (item["schema"], item["session"], item["trial"], item["label"], item["phase"],
                item["skill"], item["expected"], item["split"]) != (
                    VERSION, m["id"], n, task.key, self.phase, task.skill, task.expected, m["split"]):
                raise ValueError("试次与批次不一致")
            self._summary.append(item["quality"])

    @classmethod
    def create(cls, phase, root=ROOT, *, seed=None):
        tasks = plan(phase, seed)
        now = datetime.now(timezone.utc)
        path = Path(root) / (now.strftime("%Y%m%dT%H%M%S%fZ_") + phase + "_" + uuid4().hex[:8])
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.mkdir(mode=0o700)
        split = "train" if phase.startswith("train_") else phase
        save_json(path / "session.json", dict(schema=VERSION, id=path.name, phase=phase,
                  created=now.isoformat(), mirrored=True, split=split,
                  schedule_id=default_schedule(phase),
                  rule=joint.VERSION, voice_s=joint.VOICE_S, calibration=list(CAL),
                  cancel_cue="on_lock" if phase in PILOT_PHASES else "clock",
                  seed=SEEDS[phase] if seed is None else seed, labels=[t.key for t in tasks]))
        return cls(path)

    @classmethod
    def latest(cls, phase, root=ROOT):
        if phase not in PHASES:
            raise ValueError("未知采样阶段")
        for folder in sorted(Path(root).glob("*Z_" + phase + "_*"), reverse=True):
            if (folder / "session.json").is_file():
                session = cls(folder)
                if not session.done:
                    return session
        return None

    def _file(self, n):
        return self.path / f"trial_{n:03d}.json"

    @property
    def heldout(self):
        return self.phase in ("val", "test")

    @property
    def done(self):
        return self.index == len(self.tasks)

    @property
    def task(self):
        if self.done:
            raise ValueError("本批已完成")
        return self.tasks[self.index]

    def calibrations(self):
        return [load_json(self._file(n)) for n in range(1, min(self.index, len(CAL)) + 1)]

    def tracker_config(self):
        """Resume and audit with the original policy, even after an upgrade."""
        return dict(joint.calibration(self.calibrations()), rule=self.meta["rule"])

    def commit(self, rows, width, height, events=(), cues=(), interrupted=False):
        task = self.task
        if width <= 0 or height <= 0 or (not rows and not interrupted):
            raise ValueError("缺少有效的帧尺寸或记录")
        if task.key in CAL and interrupted:
            raise ValueError("校准中断，请重试")
        clean = _frames(rows, task.seconds, calibrating=task.key in CAL)
        actions = _events(events, task.seconds)
        # A stalled UI can submit a cue after the last camera frame. Keep the
        # actual timestamp for diagnosis instead of losing the entire attempt.
        cues = [float(c) for c in cues]
        if (len(cues) > len(task.steps) or any(not isfinite(c) or c < 0 for c in cues)
                or any(a >= b for a, b in zip(cues, cues[1:]))):
            raise ValueError("提示时刻数量或顺序异常")
        q = dict(frames=len(clean), single=sum(r["count"] == 1 for r in clean),
                 multi=sum(r["count"] > 1 for r in clean), interrupted=bool(interrupted),
                 missing_steps=len(task.steps)-sum(c < task.seconds for c in cues))
        record = dict(schema=VERSION, session=self.path.name, trial=self.index+1,
                      phase=self.phase, split=self.meta["split"], label=task.key,
                      skill=task.skill, expected=task.expected, seconds=task.seconds,
                      width=int(width), height=int(height), cues=cues,
                      interrupted=bool(interrupted), quality=q, rows=clean, events=actions)
        save_json(self._file(self.index+1), record)
        self.index += 1
        self._summary.append(q)
        self.report()
        return q

    def report(self):
        lines = [f"# {PHASES[self.phase]} · {self.index}/{len(self.tasks)}", "",
                 "前三次只校准。各行按完整动作记录。漏检和中断保留，未给出识别分数。",
                 "起手类别仅标记整段的目标姿势。校准、双手冲突与无手试次排除在五类起手训练之外。", "",
                 "| 序号 | 任务 | 帧数 | 单手 | 双手 | 缺提示 | 中断 |",
                 "|---:|---|---:|---:|---:|---:|---|"]
        for n, (task, q) in enumerate(zip(self.tasks, self._summary), 1):
            lines.append(f"| {n} | {task.title} | {q['frames']} | {q['single']} | {q['multi']} "
                         f"| {q['missing_steps']} | {'是' if q['interrupted'] else '否'} |")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=self.path, delete=False) as f:
            f.write("\n".join(lines)+"\n")
        os.replace(f.name, self.path / "quality.md")
