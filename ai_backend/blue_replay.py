"""Blue control data for the local FOCUS/2 range. No camera or listener.

Hand an accepted socket to session(conn, demo()) or session(conn, training_replay(21)).
Trial 21 is left then fist, 31 is right then lower. These are fixed training
examples. Only new joint-2 decisions on recorded landmarks are sent.
"""
from dataclasses import dataclass, field
from math import isfinite

from . import red_replay


CONTROL_MS = 12_000


@dataclass(frozen=True)
class Replay:
    lock_ms: int | None
    cast_ms: int | None
    charge_ms: int | None
    end_ms: int
    axes: tuple[tuple[int, int, bool], ...] = field(default=(), repr=False)
    reason: str = "timeout"
    skill = "blue"

    def __post_init__(self):
        lock, cast, charge, end = self.lock_ms, self.cast_ms, self.charge_ms, self.end_ms
        if type(end) is not int or (lock is not None and (type(lock) is not int or not 0 <= lock < 4000)):
            raise ValueError("锁定或结束时间无效")
        if cast is None:
            if (charge is not None or self.axes or not (lock or 0) <= end < (lock or 0) + 4000):
                raise ValueError("取消前不得产生控制事件")
            return
        if (type(cast) is not int or lock is None or not lock < cast < lock + 4000
                or type(charge) is not int or not 0 <= charge <= cast - lock
                or not cast < end <= cast + CONTROL_MS):
            raise ValueError("苍的施放时序无效")
        last = cast
        for ms, value, tracked in self.axes:
            if (type(ms) is not int or not last < ms < end or type(value) is not int
                    or not -1000 <= value <= 1000 or type(tracked) is not bool or (not tracked and value)):
                raise ValueError("苍的操控时间、速度或跟踪状态无效")
            last = ms

    def messages(self):
        if self.lock_ms is not None:
            yield self.lock_ms, f"LOCK blue {self.lock_ms}"
        if self.cast_ms is None:
            yield self.end_ms, "CANCEL"
            return
        yield self.cast_ms, f"CAST blue {self.cast_ms} {self.charge_ms}"
        for ms, value, tracked in self.axes:
            yield ms, f"AXIS blue {ms} {value} {int(tracked)}"
        yield self.end_ms, f"END blue {self.end_ms}"


def session(conn, replay):
    """Reuse the BEGIN parser, per-request clock, sequence numbers and disconnect guard."""
    red_replay.session(conn, replay)


def demo():
    """A six-and-a-half second timer with an intentional reversal after four seconds."""
    axes = []
    for frame in range(1, 159):
        ms = 1200 + frame * 1000 // 30
        value = -500 if 1800 <= ms < 3300 else 500 if 4300 <= ms < 5800 else 0
        axes.append((ms, value, True))
    return Replay(300, 1200, 900, 6500, tuple(axes), "demo")


def _build(events, seconds):
    """Encode in capture order, preserving distinct tracked-neutral and lost states."""
    lock = cast = charge = None
    axes = []
    end, reason = int(seconds * 1000), "timeout"
    for event in events:
        ms = int(event["t"] * 1000)
        kind = event["event"]
        if event["skill"] != "blue" or kind in ("cancel", "end"):
            end, reason = ms, event.get("reason") or "cancel"
            break
        if kind == "lock":
            lock = ms
        elif kind == "cast":
            cast, charge = ms, int(event["charge_s"] * 1000)
        elif kind == "axis" and cast is not None:
            if ms >= cast + CONTROL_MS:
                end, reason = cast + CONTROL_MS, "limit"
                break
            if ms <= (axes[-1][0] if axes else cast):
                continue
            tracked = event["tracked"]
            value = event["axis"] if tracked else 0.
            if not isfinite(value) or abs(value) > 1:
                raise ValueError("苍的控制量超出范围")
            axes.append((ms, round(1000 * value), tracked))
    if cast is None:
        return Replay(lock, None, None, min(end, (lock or 0) + 3999), reason=reason)
    end = min(max(end, cast + 1), cast + CONTROL_MS)
    # A final frame can share the END millisecond after quantization. END wins.
    return Replay(lock, cast, charge, end, tuple(a for a in axes if a[0] < end), reason)


def recognize(item, cfg):
    from gesture_lab import joint

    if item["interrupted"] or item["quality"]["missing_steps"]:
        return Replay(None, None, None, 0, reason="incomplete")
    tracker = joint.Tracker(item["width"], item["height"], dict(cfg, rule="joint-2"))

    def events():
        for sample in item["rows"]:
            row = {k: sample[k] for k in ("t", "count", "raw_count", "side", "points") if k in sample}
            if "hands" in sample:
                row["hands"] = [dict(side=h["side"], points=h["points"]) for h in sample["hands"]]
            event = tracker.push(row)
            if event:
                yield event
        last = tracker.close(item["seconds"])
        if last:
            yield last

    return _build(events(), item["seconds"])


def training_replay(trial=21, *, root=None):
    """Read the desk training manifest, three calibrations and just the selected Blue trial."""
    from gesture_lab import joint, mixed_data as md
    from gesture_lab.session import load_json

    if type(trial) is not int or not 4 <= trial <= 33:
        raise ValueError("请选择第一批训练中的苍动作")
    paths = list((root or md.ROOT).glob("*Z_train_desk_*"))
    if len(paths) != 1 or paths[0].is_symlink():
        raise ValueError("需要唯一的本地日常训练批次")
    path = paths[0]

    def read(filename):
        source = path / filename
        if source.is_symlink():
            raise ValueError("训练资料不可使用符号链接")
        return load_json(source)

    meta = read("session.json")
    if (meta["phase"] != "train_desk" or meta["split"] != "train" or meta["id"] != path.name
            or meta["schema"] != md.VERSION or meta["schedule_id"] != md.FORMAL_SCHEDULE
            or not meta["mirrored"] or meta["calibration"] != list(joint.CAL)):
        raise ValueError("只支持第一批正式训练记录")
    tasks = md.plan("train_desk", meta["seed"], schedule_id=md.FORMAL_SCHEDULE)
    if meta["labels"] != [task.key for task in tasks] or tasks[trial - 1].skill != "blue":
        raise ValueError("该训练记录与苍不匹配")

    def record(n):
        item = read(f"trial_{n:03d}.json")
        task = tasks[n - 1]
        if (item["schema"] != md.VERSION or item["split"] != "train" or item["phase"] != "train_desk"
                or item["session"] != path.name or item["trial"] != n or item["label"] != task.key
                or item["skill"] != task.skill or item["seconds"] != task.seconds):
            raise ValueError("训练记录与批次不一致")
        return item

    cfg = joint.calibration([record(i) for i in (1, 2, 3)])
    if not cfg["ready"]:
        raise ValueError(cfg["note"])
    return recognize(record(trial), cfg)
