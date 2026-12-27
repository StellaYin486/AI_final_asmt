"""Read-only post-pilot checks. Never inspect a training or holdout batch by default."""
import argparse
from pathlib import Path

import numpy as np

from . import blue_report, joint
from .mixed_data import CAL, PILOT_PHASES, ROOT, Session
from .session import load_json


def replay(item, config):
    tr = joint.Tracker(item["width"], item["height"], config)
    events, timeline = [], []
    for row in item["rows"]:
        event = tr.push(row)
        if event:
            events.append(event)
        action = event or {}
        timeline.append(dict(t=row["t"], state=tr.state, event=action.get("event"),
                             reason=action.get("reason"), tracked=action.get("tracked", False),
                             axis=action.get("axis", 0.)))
    if not item["interrupted"]:
        end = tr.close(item["seconds"])
        if end:
            events.append(end)
    return events, timeline


def _control_seen(task, item, config):
    """A control with no relevant input is inconclusive, even with no lock."""
    rows = item["rows"]
    if task.key == "empty":
        return len(rows) >= 8 and all(r["count"] == 0 for r in rows)
    if task.key == "both":
        return sum(r["count"] == 2 for r in rows) >= 8
    tag = config["left_tag" if task.key == "left_seal" else "right_tag"]
    return sum(r["count"] == 1 and r["side"] == tag for r in rows) >= 8


def _blue_notes(timeline, center, finish, last, blue, notes):
    """Keep the original deadline. Show stable holds which crossed that deadline."""
    if last.get("event") == "end" and last["reason"] == "timeout":
        # close() terminates a trial after its last frame. It is deliberately
        # absent from the per-frame timeline used for crediting real endings.
        blue["finish"] = f"{last['t']:.3f} 窗口超时收招"
        blue["expected_end"] = False
    if not blue.get("moved") or blue.get("stopped"):
        return
    start = prev = before = None
    for row in timeline:
        t = row["t"]
        if t < center:
            continue
        still = row["state"] == "active" and row["tracked"] and row["axis"] == 0
        if not still or (prev is not None and t-prev > .100001):
            if t >= finish:
                break
            start = prev = before = None
        if still:
            if start is None:
                start = t
            prev = t
            if t < finish:
                before = t
    if before is not None and prev > before and prev-start >= .25-1e-6:
        notes.append(f"连续零速 {start:.3f}–{prev:.3f}，收招提示前仅 {before-start:.3f} 秒")


def assess(task, item, config):
    events, timeline = replay(item, config)
    actual = item["events"]
    locks = [e for e in actual if e["event"] == "lock"]
    casts = [e for e in actual if e["event"] == "cast"]
    cues = item["cues"]
    out = dict(kind="cancel" if task.cancel else "cast" if task.expected else "control",
               mismatch=events != actual, wrong_lock=any(e["skill"] != task.skill for e in locks),
               wrong_cast=any(e["skill"] != task.expected for e in casts),
               duplicate=len(locks) > 1 or len(casts) > 1, notes=[], blue=None)
    notes = out["notes"]
    if item["quality"]["missing_steps"]:
        notes.append("提示不完整")
    if out["mismatch"]:
        notes.append("实时与回放不一致")
    if item["quality"]["frames"] / task.seconds < 15:
        notes.append("平均帧率低于 15")
    if locks:
        notes.append(f"锁定 {locks[0]['t']:.3f}")
    if casts:
        notes.append(f"释放 {casts[0]['t']:.3f}")
    clear = None
    if task.cancel and locks and len(cues) == 2:
        trigger = cues[1]
        observe = joint.void_rule(config.get("rule", joint.VERSION)).observe
        notes.append(f"锁定到橙色提示 {trigger - locks[0]['t']:+.3f}")
        clear = next((r["t"] for r in item["rows"] if r["t"] >= locks[0]["t"]
                      and observe(r, item["width"], item["height"],
                                  config["right_tag"]).signal == "released"), None)
        if clear is not None:
            notes.append(f"橙色提示到首次解除信号 {clear-trigger:+.3f}")
    last = actual[-1] if actual else {}
    why = last.get("reason")
    out["prevented"] = bool(task.cancel and not item["interrupted"] and not out["mismatch"]
                            and not item["quality"]["missing_steps"] and len(cues) == 2 and len(locks) == 1
                            and not out["wrong_lock"] and not casts
                            and last.get("event") == "cancel" and last["skill"] == task.skill
                            and locks[0]["t"] <= cues[1] <= last["t"] and why != "timeout")
    if out["prevented"] and why == "lost":
        notes.append(f"结印证据超时，{last['t']:.3f} 保护取消")
    if item["interrupted"]:
        result = "中断"
    elif out["mismatch"] or out["duplicate"]:
        result = "需复核"
    elif out["wrong_cast"]:
        result = "误放"
    elif out["wrong_lock"]:
        result = "误锁"
    elif out["kind"] == "control":
        result = "未触发" if _control_seen(task, item, config) else "对照证据不足"
    elif not locks:
        result = "漏锁"
    elif item["quality"]["missing_steps"]:
        result = "缺提示"
    elif task.cancel:
        if out["prevented"] and why == "released":
            result = "主动取消" if clear is not None and clear >= cues[1] else "提前解除待核"
        elif why == "released":
            result = "提前解除待核"
        else:
            result = "跟踪中断" if why == "lost" else "取消未确认"
    elif not casts:
        result = "跟踪中断" if why == "lost" else "未释放"
        if task.skill == "void" and why == "timeout" and item["rows"][-1]["t"] < locks[0]["t"] + joint.VOICE_S:
            result = "记录截断"
    elif task.skill == "blue":
        # Same two directions and endings as the second Blue experiment.
        name = {"blue_left": "left_soft", "blue_right": "right_soft"}[task.key]
        # The standalone scorer calls the pre-cast state 'armed'.
        blue_rows = [dict(row, state="armed") if row["state"] == "locked" else row
                     for row in timeline]
        trial = dict(item, rows=blue_rows, label=name, cues=cues[1:])
        blue = out["blue"] = blue_report._score(trial, second=True)
        _blue_notes(timeline, cues[3], cues[4], last, blue, notes)
        result = blue["status"]
        notes.extend(["方向正确" if blue.get("sign") else "方向未确认",
                      blue.get("control", "—"), blue.get("finish", "—")])
    elif task.skill in joint.LEFT and locks[0]["t"] + casts[0]["charge_s"] + joint.EPS < cues[1]:
        result = "提前释放"
    else:
        result = "按时释放"
    out.update(result=result, ok=result in ("按时释放", "主动取消", "未触发"))
    return out


def report(session):
    if session.phase not in PILOT_PHASES:
        raise ValueError("仅复核联合试采，正式批次不在此处评分")
    config = session.tracker_config()
    if not config["ready"]:
        raise ValueError(config["note"])
    results, rows, detail = [], [], []
    for i in range(len(CAL), session.index):
        task = session.tasks[i]
        item = load_json(session.path / f"trial_{i+1:03d}.json")
        score = assess(task, item, config)
        results.append(score)
        rows.extend(item["rows"])
        notes = "，".join(score["notes"]) or "—"
        label = score["result"]
        if label == "跟踪中断" and score["prevented"]:
            label = "保护取消"
        detail.append(f"| {i+1} | {task.title} | {label} | {notes} |")
    title = "四术式联合试采复核" if session.phase == "pilot" else "苍与无量空处短测复核"
    lines = [f"# {title}", "", f"批次 `{session.path.name}`，已保存 {session.index}/{len(session.tasks)} 项。",
             "仅根据已保存记录检查开发规则。中断、提示缺失与对照证据不足不算通过。", ""]
    for key, label in (("cast", "按提示释放"), ("cancel", "锁定后主动取消"), ("control", "对照未触发")):
        group = [s for s in results if s["kind"] == key]
        if group:
            if key == "cancel":
                lines.append(f"- 取消题锁定后阻止施法 {sum(s['prevented'] for s in group)}/{len(group)}（含保护取消）")
            lines.append(f"- {label} {sum(s['ok'] for s in group)}/{len(group)}")
    for key, label in (("wrong_lock", "误锁"), ("wrong_cast", "误放"), ("duplicate", "重复锁定或释放"),
                       ("mismatch", "实时与回放不一致")):
        lines.append(f"- {label} {sum(s[key] for s in results)} 次")
    blue = [s for s in results if s["blue"]]
    nblue = sum(t.skill == "blue" for t in session.tasks[:session.index])
    if nblue:
        for key, label in (("sign", "方向正确"), ("stopped", "回正停稳"), ("expected_end", "按指令收招")):
            lines.append(f"- 苍{label} {sum(bool(s['blue'].get(key)) for s in blue)}/{nblue}")
    for key, label in (("detect_ms", "MediaPipe 推理"), ("decision_ms", "相机曝光到判定完成")):
        times = [r[key] for r in rows if key in r]
        if times:
            p50, p95 = np.percentile(times, [50, 95])
            lines.append(f"- {label}中位数 {p50:.1f} ms，第 95 百分位 {p95:.1f} ms，共 {len(times)} 帧")
    return "\n".join([*lines, "", "事件取采集时间，单位为秒。提示取界面提交时间。解除信号可能受跟踪误差影响，不能直接当作人的反应时间。",
                     "", "| 序号 | 提示 | 结果 | 记录 |", "|---:|---|---|---|", *detail, ""])


def main():
    cmd = argparse.ArgumentParser(description="只读复核联合试采或短测，默认最近一批四术式联合试采")
    cmd.add_argument("path", nargs="?", type=Path)
    cmd.add_argument("--phase", choices=PILOT_PHASES, help="选择最近一批的类型")
    args = cmd.parse_args()
    path = args.path
    if path is None:
        phase = args.phase or "pilot"
        latest = max(ROOT.glob(f"*Z_{phase}_*/session.json"), default=None)
        if not latest:
            cmd.error("还没有该类型的试采记录")
        path = latest.parent
    elif args.phase:
        cmd.error("指定批次目录后无需再选择类型")
    try:
        print(report(Session(path)), end="")
    except (OSError, ValueError, KeyError) as exc:
        cmd.error(str(exc))


if __name__ == "__main__":
    main()
