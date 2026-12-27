"""Score both frozen rules on the same saved windows, without running a detector."""
from .protocol import CASTS, LABELS, NO_CHARGE
from .session import load_json


def _trials(session):
    for i in range(1, session.index + 1):
        a = load_json(session.path / f"trial_{i:03d}.json")
        if (a["session"], a["trial"], a["label"]) != (
                session.meta["id"], i, session.meta["labels"][i - 1]):
            raise ValueError(f"第三轮记录与批次不符，试次 {i}")
        yield a


def _problem(a):
    if a["interrupted"]:
        return "中断"
    if a["cue_s"] is None:
        return "缺提示"
    return None


def _event(a, version):
    return a["quality"]["turn" if version == "v2" else "v3"]


def _verdict(a, version):
    if _problem(a):
        return _problem(a)
    t = _event(a, version)["fired_at"]
    if t is not None:
        if t < a["cue_s"]:
            return "提前触发"
        return "正确释放" if a["label"] in CASTS else "误释放"
    return "超时未释放" if a["label"] in CASTS else "未触发"


def _ratio(group, test):
    return f"{sum(bool(test(a)) for a in group)}/{len(group)}" if group else "—"


def _scores(trials, version):
    complete = [a for a in trials if not _problem(a)]
    casts = [a for a in complete if a["label"] in CASTS]
    controls = [a for a in complete if a["label"] not in CASTS]
    charged = [a for a in complete if a["label"] not in NO_CHARGE]
    held = [a for a in controls if a["label"] not in NO_CHARGE]
    direct = [a for a in controls if a["label"] in NO_CHARGE]

    def locked(a):
        return a["quality"]["locked_at_cue"][version]

    def fired(a):
        return _event(a, version)["fired_at"] is not None

    def hit(a):
        return _verdict(a, version) == "正确释放"

    return {
        "完整动作正确释放": _ratio(casts, hit),
        "自然张开正确释放": _ratio([a for a in casts if a["label"] == "turn_cast"], hit),
        "慢速张开正确释放": _ratio([a for a in casts if a["label"] == "turn_slow"], hit),
        "完整动作超时未释放": _ratio(casts, lambda a: not fired(a)),
        "需蓄力动作在提示前已锁定": _ratio(charged, locked),
        "蓄力对照在提示前已锁定": _ratio(held, locked),
        "已锁定的蓄力对照误触": _ratio([a for a in held if locked(a)], fired),
        "无需蓄力时曾误锁定": _ratio(direct, lambda a: _event(a, version)["armed_at"] is not None),
        "直接张手误触": _ratio([a for a in controls if a["label"] == "turn_direct"], fired),
        "自然抬手误触": _ratio([a for a in controls if a["label"] == "idle_lift"], fired),
        "经过镜头误触": _ratio([a for a in controls if a["label"] == "idle_pass"], fired),
        "全部对照误触": _ratio(controls, fired),
        "全部可评分试次提前触发": _ratio(complete, lambda a: _verdict(a, version) == "提前触发"),
    }


def _exceptions(trials):
    return (f"中断 {sum(_problem(a) == '中断' for a in trials)} 次，"
            f"缺提示 {sum(_problem(a) == '缺提示' for a in trials)} 次")


def summary(session):
    """One line for the read-only inventory, including incomplete batches."""
    trials = list(_trials(session))
    scores = _scores(trials, "v3")
    return (f"V3 完整动作正确释放 {scores['完整动作正确释放']}，"
            f"超时未释放 {scores['完整动作超时未释放']}，"
            f"提示前锁定 {scores['需蓄力动作在提示前已锁定']}，"
            f"对照误触 {scores['全部对照误触']}，无需蓄力时误锁 {scores['无需蓄力时曾误锁定']}，"
            f"提前触发 {scores['全部可评分试次提前触发']}，{_exceptions(trials)}。")


def _stamp(t):
    return "—" if t is None else f"{t:.2f}"


def _details(a, version):
    event = _event(a, version)
    locked = "—" if _problem(a) else ("是" if a["quality"]["locked_at_cue"][version] else "否")
    return [locked, _stamp(event["armed_at"]), _stamp(event["fired_at"]), _verdict(a, version)]


def report(session):
    trials = list(_trials(session))
    old, new = (_scores(trials, v) for v in ("v2", "v3"))
    lines = [
        f"# 茈 · 第三轮　{len(trials)}/{len(session.meta['labels'])}", "",
        f"同一批动作逐次比较。{_exceptions(trials)}。中断优先标记，缺提示单列，两类均保留原始记录并排除在下表分母之外。", "",
        "|指标|V2 回放|V3 新规则|", "|---|---|---|",
    ]
    lines.extend(f"|{key}|{old[key]}|{new[key]}|" for key in old)
    lines.extend([
        "", "分母包括未锁定、漏检和失去跟踪的完整试次。没有相应试次时显示「—」。"
        "提前触发不算成功，对照提前触发也计入对照误触，两项不可相加。",
        "", "## 每次判定", "",
        "时间从采样开始计，单位为秒。锁定指提示前一刻仍有效。首次蓄力后可能重置，首次时间无法证明提示前仍在蓄力。", "",
        "|次序|动作|提示|V2 锁定|首次蓄力|释放|V2 结果|V3 锁定|首次蓄力|释放|V3 结果|",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ])
    for a in trials:
        cells = [str(a["trial"]), LABELS[a["label"]][0], _stamp(a["cue_s"]),
                 *_details(a, "v2"), *_details(a, "v3")]
        lines.append("|" + "|".join(cells) + "|")
    lines.extend([
        "", "## 关键点与跟踪", "",
        "|次序|有效单手帧 / 总帧|手腕贴边帧|提示前疑似全开帧 / 提示前总帧|V3 重置次数|",
        "|---|---|---|---|---|",
    ])
    for a in trials:
        q = a["quality"]
        spread = f"{q['open_before_cue']}/{q['pre_frames']}" if a["cue_s"] is not None and q["pre_frames"] else "—"
        lines.append(f"|{a['trial']}|{q['turn']['valid']}/{len(a['rows'])}|{q['edge_frames']}|{spread}|{q['v3']['resets']}|")
    mismatch = [str(a["trial"]) for a in trials if a["quality"].get("live_match") is False]
    if mismatch:
        lines.extend(["", "实时与回放结果不一致的试次为 " + "、".join(mismatch) + "。已保留两份记录，V3 统计采用实时事件，提示前锁定按回放复核。"])
    lines.extend([
        "", "贴边和疑似全开仅描述关键点估计，不能推断动作做错。提示到释放的时间包含人的反应与动作耗时，无法代表纯推理延迟。"
        "本轮为个人小样本试验，结果仅用于排查识别问题。"
    ])
    return "\n".join(lines) + "\n"
