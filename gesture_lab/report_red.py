"""Read-only scoring of wrist gestures, including misses and premature casts."""
from .protocol import (LABELS, RED_CASTS, RED_NO_CHARGE, RED3_LAB, RED4_LAB, SIDE_LABS,
                       RED2_CASTS, RED2_NO_CHARGE)
from .session import load_json


def _trials(session):
    for i in range(1, session.index + 1):
        a = load_json(session.path / f"trial_{i:03d}.json")
        if (a["session"], a["trial"], a["label"]) != (
                session.meta["id"], i, session.meta["labels"][i - 1]):
            raise ValueError(f"赫的记录与批次不符，试次 {i}")
        yield a


def _verdict(a):
    if a["interrupted"]:
        return "中断"
    if a["cue_s"] is None:
        return "缺提示"
    t = a["quality"]["red"]["fired_at"]
    cast = a["label"] in RED_CASTS or a["label"] in RED2_CASTS
    if t is None:
        return "超时未释放" if cast else "未触发"
    if t < a["cue_s"]:
        return "提前触发"
    return "正确释放" if cast else "误释放"


def _ratio(group, test):
    return f"{sum(bool(test(a)) for a in group)}/{len(group)}" if group else "—"


def _cancelled(a):
    """A missed lock or a timeout does not demonstrate cancellation."""
    result = a["quality"]["red"]
    if not a["quality"]["locked_at_cue"] or result["fired"] or result["locked"]:
        return False
    events = result["events"]
    return bool(events and events[-1]["kind"] == "reset"
                and events[-1]["reason"] != "timeout" and events[-1]["t"] >= a["cue_s"])


def _scores(trials, second=False, low_trials=None):
    actions, no_charge = (RED2_CASTS, RED2_NO_CHARGE) if second else (RED_CASTS, RED_NO_CHARGE)
    complete = [a for a in trials if not a["interrupted"] and a["cue_s"] is not None]
    casts = [a for a in complete if a["label"] in actions]
    controls = [a for a in complete if a["label"] not in actions]
    charged = [a for a in complete if a["label"] not in no_charge]
    held = [a for a in controls if a["label"] not in no_charge]
    direct = [a for a in controls if a["label"] in no_charge]
    purple = [a for a in complete if a["label"] == "side_purple"]
    non_purple = [a for a in complete if a["label"] != "side_purple"]

    def locked(a):
        return a["quality"]["locked_at_cue"]

    def fired(a):
        return a["quality"]["red"]["fired"]

    def hit(a):
        return _verdict(a) == "正确释放"

    scores = {
        "完整动作正确释放": _ratio(casts, hit),
        "自然转腕正确释放": _ratio([a for a in casts if a["label"] == actions[0]], hit),
        "慢速转腕正确释放": _ratio([a for a in casts if a["label"] == actions[1]], hit),
        "超时未释放": _ratio(casts, lambda a: not fired(a)),
        "提示前锁定": _ratio(charged, locked),
        "蓄力对照在提示前锁定": _ratio(held, locked),
        "提示前已锁定的蓄力对照误触": _ratio([a for a in held if locked(a)], fired),
        "无需蓄力时误锁": _ratio(direct, lambda a: a["quality"]["red"]["armed"]),
        "对照误触": _ratio(controls, fired),
        "提前触发": _ratio(complete, lambda a: _verdict(a) == "提前触发"),
    }
    if low_trials is not None:
        low = [a for a in charged if a["trial"] in low_trials]
        extra = [a for a in low if a["quality"]["pre_extra"] > 0]
        lower = [a for a in held if a["label"] == "side_lower"]
        scores.update({
            "低位起手提示前锁定": _ratio(low, locked),
            "低位起手实际覆盖新增容差": _ratio(low, lambda a: a["quality"]["pre_extra"] > 0),
            "覆盖新增容差时提示前锁定": _ratio(extra, locked),
            "放下手前已锁定": _ratio(lower, locked),
            "已锁定后放下手成功取消": _ratio([a for a in lower if locked(a)], _cancelled),
        })
        return scores
    scores["茈回放误触"] = _ratio(non_purple, lambda a: a["quality"]["purple_fired"])
    if second:
        scores["旧姿势误触"] = _ratio([a for a in controls if a["label"] == "side_legacy"], fired)
        scores["茈动作误触赫"] = _ratio(purple, fired)
        scores["茈动作回放触发茈"] = _ratio(purple, lambda a: a["quality"]["purple_fired"])
    return scores


def _exceptions(trials):
    return (f"中断 {sum(_verdict(a) == '中断' for a in trials)} 次，"
            f"缺提示 {sum(_verdict(a) == '缺提示' for a in trials)} 次")


def summary(session):
    trials = list(_trials(session))
    second = session.meta.get("phase") in SIDE_LABS
    fourth = session.meta.get("phase") == RED4_LAB
    scores = _scores(trials, second, session.meta["low_trials"] if fourth else None)
    keys = ("完整动作正确释放", "超时未释放", "提示前锁定", "对照误触",
            "无需蓄力时误锁", "提前触发")
    if fourth:
        keys += ("低位起手提示前锁定", "低位起手实际覆盖新增容差", "已锁定后放下手成功取消")
    else:
        keys += ("茈回放误触",)
    if second and not fourth:
        keys += ("旧姿势误触", "茈动作误触赫", "茈动作回放触发茈")
    return "赫 " + "，".join(f"{key} {scores[key]}" for key in keys) + f"，{_exceptions(trials)}。"


def _stamp(t):
    return "—" if t is None else f"{t:.3f}"


def report(session):
    trials = list(_trials(session))
    second = session.meta.get("phase") in SIDE_LABS
    third = session.meta.get("phase") == RED3_LAB
    fourth = session.meta.get("phase") == RED4_LAB
    low_trials = session.meta["low_trials"] if fourth else None
    title = "第三轮蓄力验证" if third else ("第二轮侧立验证" if second else "第一轮")
    if fourth:
        title = "第四轮腕点验证"
    lines = [
        f"# 赫 · {title}　{len(trials)}/{len(session.meta['labels'])}", "",
        f"{_exceptions(trials)}。这两类保留记录，单独列出，不计入比例。中断时未出现提示只计中断。", "",
        "|指标|次数 / 可评分次数|", "|---|---:|",
    ]
    current = _scores(trials, second, low_trials)
    lines.extend(f"|{key}|{value}|" for key, value in current.items())
    if third or fourth:
        ref = "v3" if fourth else "v2"
        baseline = [dict(a, quality=dict(a["quality"], red=a["quality"][ref],
                        locked_at_cue=a["quality"][ref + "_locked_at_cue"])) for a in trials]
        old = _scores(baseline, True, low_trials)
        header = "|指标|第三轮 3%|第四轮 8%|" if fourth else "|指标|第二轮规则|第三轮规则|"
        lines.extend(["", "## 同批关键点回放", "", header, "|---|---:|---:|"])
        keys = ("提示前锁定", "无需蓄力时误锁", "完整动作正确释放", "对照误触", "提前触发")
        if fourth:
            keys += ("低位起手提示前锁定", "覆盖新增容差时提示前锁定", "已锁定后放下手成功取消")
        for key in keys:
            lines.append(f"|{key}|{old[key]}|{current[key]}|")
    if fourth:
        lines.extend(["", "低位起手按实验安排统计。若提示前至少有一帧有效腕点越过画面下沿超过画面高度的 3% 且在 8% 内，"
                      "该次计为覆盖新增容差。两版规则比较同一组试次。",
                      "", "放下手只在提示前已锁定的试次中评估取消。提示后须出现解除锁定事件，结束时未锁定，"
                      "全程未释放。超时不算成功取消。"])
    if third:
        angled = [a for a in trials if a["trial"] in session.meta["slight_angle_trials"]
                  and not a["interrupted"] and a["cue_s"] is not None]
        ratio = _ratio(angled, lambda a: a["quality"]["locked_at_cue"])
        lines.extend(["", f"第 9、12、13 次提示起手角度略偏。已完成的这些试次中，提示前锁定 {ratio}。"])
    if second and not fourth:
        lines.extend(["", "手背朝镜头的旧姿势与茈都属于赫的对照。茈动作自身触发茈单独统计，"
                      "茈回放误触只统计其余动作。"])
    extra_info = "" if fourth else "茈一栏记录 V3 对同一段关键点的离线判定。"
    extra_header = "低位起手" if fourth else "茈触发"
    lines.extend([
        "", "所有完整试次都计入，包括未锁定、漏检和跟踪丢失。没有相应试次时显示「—」。"
        "提前触发不算正确释放。对照中提前触发也计入误触，两项不可相加。",
        "", "## 每次判定", "",
        "时间从采样开始计，单位为秒。提示前锁定指绿色提示出现前仍有有效蓄力。"
        "无需蓄力的对照只要曾经锁定就记一次误锁。" + extra_info, "",
        f"|次序|动作|首次蓄力|提示|提示前锁定|释放|赫的结果|{extra_header}|",
        "|---:|---|---:|---:|---|---:|---|---|",
    ])
    for a in trials:
        q = a["quality"]
        event = q["red"]
        lock = "是" if q["locked_at_cue"] else "否"
        if a["cue_s"] is None:
            lock = "—"
        extra = a["trial"] in low_trials if fourth else q["purple_fired"]
        verdict = _verdict(a)
        if fourth and a["label"] == "side_lower" and verdict == "未触发":
            verdict = ("未按时锁定" if not q["locked_at_cue"] else
                       "已取消" if _cancelled(a) else "未确认取消")
        cells = [str(a["trial"]), LABELS[a["label"]][0], _stamp(event["armed_at"]),
                 _stamp(a["cue_s"]), lock, _stamp(event["fired_at"]), verdict,
                 "是" if extra else "否"]
        lines.append("|" + "|".join(cells) + "|")
    headers = ["次序", "有效单手帧 / 总帧", "提示前有效帧 / 总帧", "提示前蓄力手形帧"]
    if second:
        headers.extend(["提示前侧立帧", "提示前腕点容错帧"])
    if third:
        headers.append("提示前因指尖相对位置补认的帧")
    if fourth:
        headers.append("提示前新增容差有效帧")
    headers.extend(["释放候选帧", "重置次数"])
    lines.extend(["", "## 关键点与跟踪", "", "|" + "|".join(headers) + "|",
                  "|" + "---:|" * len(headers)])
    for a in trials:
        q = a["quality"]
        pre = f"{q['pre_valid']}/{q['pre_frames']}" if a["cue_s"] is not None else "—"
        charge = q["pre_charge"] if a["cue_s"] is not None else "—"
        cells = [a["trial"], f"{q['valid']}/{len(a['rows'])}", pre, charge]
        if second:
            cells.extend([q["pre_side"], q["pre_edge"]] if a["cue_s"] is not None else ["—", "—"])
        if third:
            cells.append(q["pre_compact"] if a["cue_s"] is not None else "—")
        if fourth:
            cells.append(q["pre_extra"] if a["cue_s"] is not None else "—")
        cells.extend([q["end_frames"], q["red"]["resets"]])
        lines.append("|" + "|".join(map(str, cells)) + "|")
    mismatch = [str(a["trial"]) for a in trials if a["quality"].get("live_match") is False]
    if mismatch:
        lines.extend(["", "实时与回放结果不一致的试次为 " + "、".join(mismatch) +
                      "。两份结果都已保留。赫的释放统计采用实时事件，提示前锁定由回放复核。"])
    lines.extend([
        "", "关键点估计会受遮挡影响，不能据此推断动作做错。"
        "从提示到确认释放的时间包含人的反应和转腕耗时，无法代表纯推理延迟。"
        "本轮只用于个人动作验证。"
    ])
    return "\n".join(lines) + "\n"
