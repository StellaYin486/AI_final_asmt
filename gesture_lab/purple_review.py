"""Read-only before/after replay of Purple on explicit training sessions only."""
import argparse
from pathlib import Path

from . import joint, mixed_review, training_audit
from .mixed_data import CAL
from .session import load_json


def compare(path):
    session, recorded = training_audit.checked_training(path)
    rows = []
    for i, task in enumerate(session.tasks, 1):
        if task.key in CAL:
            continue
        item = load_json(session.path / f"trial_{i:03d}.json")
        if item["interrupted"] or item["quality"]["missing_steps"]:
            raise ValueError(f"{session.phase} 第 {i} 项不完整，需单独复核")
        # Both trackers see the same original observations only. Score prompts
        # and compare the recorded events after both streams are complete.
        runs = {rule: mixed_review.replay(item, dict(recorded, rule=rule))[0]
                for rule in dict.fromkeys((joint.LEGACY_VERSION, joint.V2, recorded["rule"]))}
        if runs[recorded["rule"]] != item["events"]:
            raise ValueError(f"{session.phase} 第 {i} 项与采集版本回放不一致")
        rows.append((task, item, runs[joint.LEGACY_VERSION], runs[joint.V2]))
    return rows


def _casts(events):
    return [e for e in events if e["event"] == "cast"]


def _timely(item, events):
    locks = [e for e in events if e["event"] == "lock"]
    casts = _casts(events)
    return (len(locks) == len(casts) == 1 and locks[0]["skill"] == casts[0]["skill"] == "purple"
            and locks[0]["t"] + casts[0]["charge_s"] + joint.EPS >= item["cues"][1])


def _describe(events):
    names = {"lock": "锁定", "cast": "释放", "cancel": "取消", "end": "收招"}
    return "，".join(f"{names[e['event']]} {e['t']:.3f}" for e in events
                     if e["event"] != "axis") or "无"


def report(paths):
    paths = list(paths)
    if not paths or len({Path(p).resolve() for p in paths}) != len(paths):
        raise ValueError("请选择不重复的训练目录")
    lines = ["# 茈的手别冲突 · 同段对照", "",
             f"旧版 `{joint.LEGACY_VERSION}`，新版 `{joint.V2}`。"
             "现场记录逐项按采集版本核对。以下数字来自训练素材回放，不代表独立测试。", "",
             "| 训练批次 | 旧版按时释放茈 | 新版按时释放茈 | 其他术式及对照事件不变 |",
             "|---|---:|---:|---:|"]
    changes, total, blocked, before, after = [], 0, 0, 0, 0
    labels = {"train_desk": "日常距离", "train_angle": "距离或角度变化", "train_light": "光照变化"}
    sources = []
    for path in paths:
        trials = compare(path)
        target = [r for r in trials if r[0].expected == "purple"]
        others = [r for r in trials if r[0].skill != "purple"]
        old_ok = sum(_timely(item, old) for _, item, old, _ in target)
        new_ok = sum(_timely(item, new) for _, item, _, new in target)
        unchanged = sum(old == new for _, _, old, new in others)
        phase = trials[0][1]["phase"]
        sources.append(f"- {labels[phase]} `{Path(path).name}`")
        lines.append(f"| {labels[phase]} | {old_ok}/{len(target)} | "
                     f"{new_ok}/{len(target)} | {unchanged}/{len(others)} |")
        for task, item, old, new in trials:
            total += 1
            if not task.expected:
                blocked += 1
                before += bool(_casts(old))
                after += bool(_casts(new))
            if old != new:
                changes.append(f"| {labels[phase]} | {item['trial']} | {task.title} | "
                               f"{_describe(old)} | {_describe(new)} |")
    lines += ["", f"共 {total} 个动作，{len(changes)} 个动作的事件发生变化。"
              f"不应释放的动作中，旧版误放 {before}/{blocked}，新版误放 {after}/{blocked}。", "",
              "下表只列有变化的记录，单位为从绿字出现起经过的秒数。", "",
              "| 批次 | 序号 | 任务 | 旧版事件 | 新版事件 |", "|---|---:|---|---|---|", *changes,
              "", "## 原始批次", "", *sources]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="只读比较训练素材中新旧茈判定器的事件")
    parser.add_argument("paths", type=Path, nargs="+")
    try:
        print(report(parser.parse_args().paths), end="")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
