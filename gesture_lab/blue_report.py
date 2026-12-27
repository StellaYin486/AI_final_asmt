"""Read-only scoring of Blue's personal trials. Use actual prompt times."""
from math import isfinite
from statistics import median

from .blue_trial import MOVE, LOWER, CAL, TRIALS, stages

SIGN = {"left_soft": -1, "right_soft": 1, "left_hard": -1, "right_hard": 1}
DASH = "—"


def _ratio(group, field):
    return f"{sum(bool(r[field]) for r in group)}/{len(group)}" if group else DASH


def _event(rows, name):
    return next((r for r in rows if r["event"] == name), None)


def _window(rows, start, end):
    """Require actual steering evidence, including near both window edges."""
    part = [r for r in rows if start <= r["t"] < end]
    valid = [r for r in part if r["state"] == "active" and r.get("tracked", False)]
    if len(valid) < max(3, .75*len(part)):
        return []
    times = [start, *(r["t"] for r in valid), end]
    if any(b-a > .150001 for a, b in zip(times, times[1:])):
        return []
    return [r["axis"] for r in valid]


def _stop_latency(rows, center, finish):
    """Time to the last uninterrupted, tracked, stationary hold before finish."""
    onset = last = None
    for r in rows:
        if not center <= r["t"] < finish:
            continue
        if r["state"] != "active" or not r.get("tracked") or r["axis"] != 0:
            onset = last = None
            continue
        if last is None or r["t"] - last > .100001:
            onset = r["t"]
        last = r["t"]
    if last is None or finish - last > .100001 or last - onset < .25 - 1e-6:
        return None
    return onset - center


def _score(trial, *, second=False):
    key, rows, cues = trial["label"], trial["rows"], trial["cues"]
    n = len(stages(key))
    if trial["interrupted"]:
        return dict(status="中断")
    if key in CAL:
        return dict(status="校准")
    if (not cues or len(cues) != n or any(t is None or not isfinite(t) for t in cues)
            or any(b <= a for a, b in zip([0, *cues], [*cues, trial["seconds"]]))):
        return dict(status="缺提示")
    before = next((r for r in reversed(rows) if r["t"] < cues[0]), None)
    armed = bool(before and before["state"] == "armed" and cues[0]-before["t"] <= .100001)
    cast, end = _event(rows, "cast"), _event(rows, "end")
    info = dict(label=key, armed=armed, fired=bool(cast), timely=False, early=False,
                late=False, sign=False, moved=False, stopped=False, stable=False,
                expected_end=False, lost=False, axis=None, control=DASH, finish=DASH)
    if second:
        info["stop_latency"] = None
    if key not in MOVE:
        return dict(info, status="误释放" if cast else "未触发")
    if not cast:
        return dict(info, status="未释放")
    opened, move, center, finish = cues
    if cast["t"] < opened:
        return dict(info, status="提前释放", early=True)
    if cast["t"] >= move:
        return dict(info, status="过晚释放", late=True)
    info.update(status="按时释放", timely=True)
    if key in SIGN:
        values = _window(rows, (move+center)/2, center)
        if values:
            axis = median(values)
            info.update(axis=axis, moved=axis != 0, sign=SIGN[key]*axis > 0)
        if info["moved"]:
            if second:
                if not end or end["t"] >= finish:
                    info["stop_latency"] = _stop_latency(rows, center, finish)
                info["stopped"] = info["stop_latency"] is not None
            else:
                back = _window(rows, (center+finish)/2, finish)
                info.update(stopped=bool(back) and not any(back) and (not end or end["t"] >= finish))
            info["control"] = "回正停住" if info["stopped"] else "未确认停住"
        else:
            info["control"] = "未检出移动" if values else "跟踪不足"
    else:
        values = _window(rows, move, center)
        info.update(stable=bool(values) and not any(values))
        info["control"] = ("无漂移" if info["stable"] else "有漂移") if values else "跟踪不足"
    if not end:
        info["finish"] = "未结束"
    elif end["t"] < finish:
        info["finish"] = "提前结束"
    else:
        why = end.get("reason")
        info["expected_end"] = why == ("lower" if key in LOWER else "fist")
        info["lost"] = why == "lost"
        name = {"lower": "放下", "fist": "握拳", "lost": "丢失跟踪", "jump": "位置跳变"}
        info["finish"] = f"{name.get(why, '其他')} +{end['t']-finish:.2f} 秒"
    return info


def report(trials, calibration, *, second=False):
    """Return a Chinese Markdown report without rendering private landmarks."""
    trials = list(trials)
    results = [_score(a, second=second) for a in trials]
    complete = [r for r in results if "label" in r]
    casts = [r for r in complete if r["label"] in MOVE]
    controls = [r for r in complete if r["label"] not in MOVE]
    turns = [r for r in casts if r["label"] in SIGN]
    moved = [r for r in turns if r["moved"]]
    down = [r for r in casts if r["label"] in LOWER]
    fist = [r for r in casts if r["label"] not in LOWER]
    steady = [r for r in casts if r["label"] not in SIGN]
    responses = {r["label"]: r["axis"] for r in moved}
    pairs = []
    side_notes = []
    recorded = {r["label"] for r in turns}
    for side, name in (("left", "左"), ("right", "右")):
        soft, hard = (responses.get(side+"_"+degree) for degree in ("soft", "hard"))
        if second:
            if not {side+"_soft", side+"_hard"} <= recorded:
                side_notes.append(name+"侧缺少完整试次")
                continue
            if soft is None or hard is None or soft*hard <= 0:
                pairs.append(dict(faster=False))
                side_notes.append(name+"侧未检出两档同向移动")
                continue
            diff = abs(hard)-abs(soft)
            pairs.append(dict(faster=diff >= .10-1e-9))
            side_notes.append(f"{name}侧速度差 {100*diff:+.1f} 个百分点")
        elif soft and hard and soft*hard > 0:
            pairs.append(dict(faster=abs(hard) > abs(soft)))
    cal = calibration or {}
    phase = "第二轮" if second else "第一轮"
    pair_title = "同侧多倾同向提速至少 10 个百分点" if second else "同侧两档均有同向输出且多倾更快"
    lines = [f"# 苍 · {phase}右手控制验证　{len(trials)}/{len(TRIALS)}", "",
             f"右手校准{'完成' if cal.get('ready') else '尚未确认'}，模型标签 {cal.get('right_tag') or DASH}。"
             + str(cal.get("note") or ""), ""]
    if cal.get("fist_tag") and cal["fist_tag"] != cal.get("right_tag"):
        lines.extend(["张掌与握拳时模型给出的主要左右手标签不同，请结合手形复核校准结果。", ""])
    lines += [f"中断 {sum(r['status']=='中断' for r in results)} 次，"
              f"缺提示 {sum(r['status']=='缺提示' for r in results)} 次。两类记录和校准均不计入下表。"
              "漏检及跟踪中断保留在相应分母内。", "",
              "|指标|次数 / 可评分次数|", "|---|---:|"]
    for title, group, field in (
        ("释放任务在张掌提示前已预识别", casts, "armed"),
        ("只握拳对照在提示前已预识别", [r for r in controls if r["label"] == "hold"], "armed"),
        ("按时释放", casts, "timely"), ("提前释放", casts, "early"),
        ("过晚释放", casts, "late"), ("对照误释放", controls, "fired"),
        ("按时释放并检出移动", turns, "moved"),
        ("移动方向符合当前画面约定", turns, "sign"),
        (pair_title, pairs, "faster"),
        ("已移动后回正停住", moved, "stopped"),
        ("保持或平移时无漂移", steady, "stable"),
        ("按时释放后按提示握拳结束", fist, "expected_end"),
        ("按时释放后检出放下手并结束", down, "expected_end"),
        ("放下手提示后仅丢失跟踪", down, "lost"),
    ):
        lines.append(f"|{title}|{_ratio(group, field)}|")
    if second:
        lines += ["", "，".join(side_notes)+"。仅轻倾和多倾都完成的方向计入速度比较，"
                  "两档未检出同向移动则未通过。速度差按多倾减轻倾的速度绝对值计算。"]
    lines += ["", "## 逐次结果", "",
              "|序号|动作|预识别|释放|判定|水平速度中位数|操控|结束|",
              "|---:|---|---:|---:|---|---:|---|---|"]
    if second:
        lines[-2] += "回正耗时（秒）|"
        lines[-1] += "---:|"
    for a, r in zip(trials, results):
        stamps = [_event(a["rows"], key) for key in ("arm", "cast")]
        velocity = r.get("axis")
        cells = [str(a["trial"]), a["title"], *(f"{e['t']:.3f}" if e else DASH for e in stamps),
                 r["status"], f"{velocity:+.0%}" if velocity is not None else DASH,
                 r.get("control", DASH), r.get("finish", DASH)]
        if second:
            cells.append(f"{r['stop_latency']:.3f}" if r.get("stop_latency") is not None else DASH)
        lines.append("|" + "|".join(cells) + "|")
    lines += ["", "预识别、释放为采样起点后的秒数。张掌提示后、移动提示前释放算按时。"
              "结束时间从结束提示算起。仅丢失跟踪时无法确认是否主动放下手。", ""]
    window = "移动取提示阶段的后半段，" if second else "移动和回正分别取相应提示阶段的后半段，"
    stop = ("速度中位数非零计为移动。回正耗时从回正提示到最后一次稳定停住的起点，包含人的反应和动作时间。"
            "已移动后须在结束提示前连续有效跟踪且零速至少 250 毫秒，帧间隔和末帧至结束提示均不超过 100 毫秒。"
            "提前结束或仅因丢失跟踪而归零均不算停住。" if second else
            "速度中位数非零计为移动，回正后有效帧速度均为零才计为停住。")
    lines += ["速度按画面左负右正记录，最终游戏方向尚未确定。" + window +
              "至少 3 帧且有效跟踪占比不低于 75%，有效帧间隔及边界空缺均不超过 0.15 秒。" +
              stop + "保持和平移按整个移动阶段检查。", ""]
    mismatch = [str(a["trial"]) for a in trials if a.get("live_match") is False]
    if mismatch:
        lines.append("实时与回放不一致的试次为 " + "、".join(mismatch) + "。上表保留实时判定。")
    return "\n".join(lines).rstrip() + "\n"
