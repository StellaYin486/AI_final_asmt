"""Index candidate windows for human review. Never train or decide a true label.

The output points to local trial files. Prompt metadata is for the reviewer only.
No trial is removed for an absent window, a rule disagreement or a missed cast.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from . import training_audit as qa
from .mixed_data import CAL, FORMAL_SCHEDULE
from .session import load_json


def review_item(item, cfg):
    """Use only geometric stability and cue boundaries to select a window."""
    ix = qa.onset(item)
    candidate = None
    if ix is not None:
        first, last = ix
        rows = item["rows"]
        side = rows[first]["side"]
        candidate = dict(start=first, stop=last + 1, first_s=rows[first]["t"],
                         last_s=rows[last]["t"],
                         hand="left" if side == cfg["left_tag"] else "right")
    return dict(trial=item["trial"], prompt=item["label"], intended=item["skill"],
                window=candidate, review="pending")


def build(paths):
    # Reject the entire input set on metadata alone before any trial I/O.
    by_phase = {}
    for path in map(Path, paths):
        meta = load_json(path / "session.json")
        phase = meta["phase"]
        if (phase not in qa.TRAIN or meta["split"] != "train" or
                meta.get("schedule_id") != FORMAL_SCHEDULE or phase in by_phase):
            raise ValueError("请分别指定日常、距离、光照三个不同的 formal-2 训练批次")
        by_phase[phase] = path
    if set(by_phase) != set(qa.TRAIN):
        raise ValueError("缺少正式训练批次")

    sessions, counts, windows = [], Counter(), Counter()
    for phase in qa.TRAIN:
        session, cfg = qa.checked_training(by_phase[phase])
        items = []
        for i, task in enumerate(session.tasks, 1):
            if task.key in CAL:
                continue
            record = load_json(session.path / f"trial_{i:03d}.json")
            row = review_item(record, cfg)
            counts[task.skill] += 1
            if row["window"] is not None:
                windows[task.skill] += 1
            items.append(row)
        sessions.append(dict(id=session.path.name, phase=phase, items=items))
    return dict(schema="training-review-1", split="train", indexing="zero-based [start,stop)",
                actions=dict(counts), candidates=dict(windows), sessions=sessions)


def main():
    parser = argparse.ArgumentParser(description="生成三批训练起手的待复核索引，不修改源文件")
    parser.add_argument("sessions", type=Path, nargs=3)
    try:
        result = build(parser.parse_args().sessions)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
