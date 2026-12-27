"""Read-only inspection of completed training batches. Never fit or relabel.

The candidate selector sees only observations, dimensions and the safe time
interval. A rule failing to lock or cast cannot exclude an onset from review.
"""
import argparse
from collections import Counter, deque
from pathlib import Path

import numpy as np

from . import joint, mixed_review
from .features import measure
from .mixed_data import CAL, FORMAL_SCHEDULE, PHASES, SKILLS, Session
from .session import load_json

TRAIN = ("train_desk", "train_angle", "train_light")
NAMES = dict(purple="茈", red="赫", blue="苍", void="无量空处", other="其他手势")
N_FRAMES = 7
MARGIN = .10
MAX_GAP = .060
MIN_SPAN = 20.
MAX_WRIST = .15
MAX_TIP = .25


def candidate(rows, width, height, until):
    """Return inclusive row indices for the first stable seven-frame onset."""
    run = deque(maxlen=N_FRAMES)
    for i, row in enumerate(rows):
        t = row["t"]
        if t < MARGIN:
            continue
        if t > until - MARGIN:
            break
        if row["count"] != 1 or row.get("side") not in joint.TAGS:
            run.clear()
            continue
        points = np.asarray(row["points"], dtype=float)
        if (points.shape != (21, 3) or not np.isfinite(points).all()
                or np.any((points[:, :2] < 0) | (points[:, :2] > 1))):
            run.clear()
            continue
        try:
            span = measure(points, width, height)["span"]
        except ValueError:
            run.clear()
            continue
        if span < MIN_SPAN:
            run.clear()
            continue
        if run and (run[-1][0] != row["side"] or not 0 < t-run[-1][1] <= MAX_GAP):
            run.clear()
        xy = points[:, :2] * (width, height)
        run.append((row["side"], t, span, xy[0], xy[[4, 8, 12, 16, 20]]-xy[0]))
        if len(run) < N_FRAMES:
            continue
        _, _, spans, wrists, tips = zip(*run)
        offset = np.linalg.norm(np.asarray(wrists)-np.median(wrists, axis=0), axis=1)
        jumps = np.linalg.norm(np.diff(tips, axis=0), axis=2)
        if (np.all(offset <= MAX_WRIST*np.asarray(spans))
                and np.all(jumps <= MAX_TIP*np.asarray(spans[1:])[:, None])):
            return i-N_FRAMES+1, i
    return None


def onset(item):
    """Only the first action, never a release or post-cancellation pose."""
    if item["interrupted"] or item["quality"]["missing_steps"] or not item["cues"]:
        return None
    limit = item["cues"][1] if len(item["cues"]) > 1 else item["seconds"]
    return candidate(item["rows"], item["width"], item["height"], limit)


def _diagnosis(task, item, config):
    # Keep the pilot scorer restricted to the action types it understands.
    # "Hold", "other" and stationary Blue have their own objectives.
    if task.cancel or (task.expected and task.key != "blue_center"):
        score = mixed_review.assess(task, item, config)
        return score["result"], score["notes"], score["mismatch"]
    replay, _ = mixed_review.replay(item, config)
    events = item["events"]
    mismatch = replay != events
    if item["interrupted"] or item["quality"]["missing_steps"] or mismatch:
        return "待复核", [], mismatch
    locks = [e for e in events if e["event"] == "lock"]
    casts = [e for e in events if e["event"] == "cast"]
    if task.skill == "other":
        return ("误放" if casts else "误锁" if locks else "未触发"), [], False
    if [e["skill"] for e in locks] != [task.skill]:
        return "锁定异常", [], False
    if task.expected is None:
        if casts:
            return "误放", [], False
        held = events[-1]["reason"] == "timeout" and events[-1]["t"] >= task.seconds
        return ("保持到结束" if held else "提前失锁"), [], False
    _, opened, finish = item["cues"]
    if ([e["skill"] for e in casts] != ["blue"]
            or not opened <= casts[0]["t"] < finish):
        return "静止题释放异常", [], False
    # Do not confuse loss of tracking with a stationary zero axis.
    axes = [e for e in events if e["event"] == "axis" and casts[0]["t"] <= e["t"] < finish]
    times = [casts[0]["t"], *(e["t"] for e in axes), finish]
    stable = (len(axes) >= 3 and max(np.diff(times)) <= .100001
              and all(e["tracked"] and not e["axis"] for e in axes))
    end = events[-1]
    closed = end["event"] == "end" and end["reason"] == "fist" and end["t"] >= finish
    return "按时释放", ["无漂移" if stable else "静止待核", "握拳收招" if closed else "收招待核"], False


def checked_training(path):
    """Load a complete formal training session without opening any held-out trials."""
    path = Path(path)
    meta = load_json(path/"session.json")
    # Refuse other splits before loading any trial data.
    if meta["phase"] not in TRAIN or meta["split"] != "train":
        raise ValueError("仅检查正式训练批次，不读取验证、测试或开发试采的动作")
    session = Session(path)
    if session.schedule_id != FORMAL_SCHEDULE or not session.done:
        raise ValueError("需要完整的正式训练批次，时序版本 formal-2")
    cfg = session.tracker_config()
    if not cfg["ready"]:
        raise ValueError(cfg["note"])
    return session, cfg


def audit(path):
    session, cfg = checked_training(path)
    path = session.path
    trials, samples, usable = [], Counter(), Counter()
    times = {"detect_ms": [], "decision_ms": []}
    frames = Counter()
    for i, task in enumerate(session.tasks, 1):
        if task.key in CAL:
            continue
        item = load_json(path/f"trial_{i:03d}.json")
        rows = item["rows"]
        samples[task.skill] += 1
        frames.update(r["count"] for r in rows)
        for key, values in times.items():
            values.extend(r[key] for r in rows if key in r)
        indices = onset(item)
        window = "待复核"
        if indices is not None:
            first, last = indices
            side = "左" if rows[first]["side"] == cfg["left_tag"] else "右"
            window = f"{rows[first]['t']:.3f}–{rows[last]['t']:.3f}，{side}"
            usable[task.skill] += 1
        result, notes, mismatch = _diagnosis(task, item, cfg)
        if mismatch:
            notes.append("回放与现场不一致")
        trials.append((i, task.title, window, result, "，".join(notes) or "—", mismatch))
    lines = [f"# {PHASES[session.phase]} · 起手候选与事件核对", "",
             f"批次 `{path.name}`，规则 `{session.meta['rule']}`。{cfg['note']}。",
             f"动作帧共 {sum(frames.values())}，其中单手 {frames[1]}，双手结果 {frames[2]}，无手 {frames[0]}。",
             f"找到起手候选 {sum(usable.values())}/{len(trials)}。现场事件与回放不一致 {sum(x[-1] for x in trials)} 段。",
             "现有规则仅用于诊断，不参与选择起手窗口。候选仍需复核，不用于报告模型准确率。", "",
             "| 提示类别 | 计划动作 | 找到候选 |", "|---|---:|---:|"]
    for skill in (*SKILLS, "other"):
        lines.append(f"| {NAMES[skill]} | {samples[skill]} | {usable[skill]} |")
    lines.extend(["", "时刻以每项绿字出现为零点，单位为秒。手别按本批校准映射。",
                  "跳过头 0.10 秒，在下一提示或结束前留出 0.10 秒。依次找首个同手连续 7 帧，要求 21 点可见、掌尺度至少 20 像素、帧间隔不超过 60 毫秒。"
                  "腕点距窗口中值不超过掌尺度的 15%，相对腕点的各指尖相邻位移不超过 25%。这些条件只标记候选，不删除记录。",
                  "", "| 序号 | 提示 | 起手候选及手别 | 现场规则 | 备注 |", "|---:|---|---|---|---|"])
    lines.extend(f"| {i} | {title} | {window} | {result} | {notes} |"
                 for i, title, window, result, notes, _ in trials)
    lines.append("")
    for key, label in (("detect_ms", "MediaPipe 推理"), ("decision_ms", "曝光至本帧判定完成")):
        if times[key]:
            median, p95 = np.percentile(times[key], [50, 95])
            lines.append(f"- {label}中位数 {median:.1f} 毫秒，第 95 百分位 {p95:.1f} 毫秒，计 {len(times[key])} 帧")
    return "\n".join(lines)+"\n"


def main():
    parser = argparse.ArgumentParser(description="只读核对一批已完成的正式训练数据")
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        print(audit(args.path), end="")
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
