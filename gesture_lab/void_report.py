"""Summarize the saved decisions without opening a detector or exposing landmarks."""
from collections import Counter

from .void import EPS, HOLD_S, MAX_GAP_S
from .void_trial import CAL, CASTS, TRIALS, TRIALS2, TITLES

DASH = "—"
BLUE = "seal_blue"


def _has_cue(a):
    return a["cue_s"] is not None and 0 < a["cue_s"] < a["seconds"]


def _complete(a):
    return not a["interrupted"] and _has_cue(a) and a["quality"]["calibration"]["ready"]


def _verdict(a):
    q = a["quality"]
    if a["label"] == CAL:
        return "校准完成" if q["calibration"]["ready"] else "校准未通过"
    if a["label"] not in CASTS:
        if q["fired"]:
            return "误释放"
        return "未触发" if _complete(a) else "待复核"
    if not _complete(a):
        return "待复核"
    if not q["fired"]:
        return "未释放"
    if q["time"] is None or q["start"] is None or q["time"] >= a["seconds"]:
        return "待复核"
    if q["start"] < a["cue_s"] or q["time"] - q["start"] < HOLD_S - EPS:
        return "提前释放"
    return "按时释放"


def _ratio(group, predicate):
    if not group:
        return DASH
    return f"{sum(bool(predicate(a)) for a in group)}/{len(group)}"


def _scores(trials):
    actions = [a for a in trials if a["label"] != CAL]
    casts = [a for a in actions if a["label"] in CASTS]
    controls = [a for a in actions if a["label"] not in CASTS]
    blue = [a for a in controls if a["label"] == BLUE]
    other = [a for a in actions if a["label"] != BLUE]

    def blue_on_time(a):
        t = a["quality"]["blue_time"]
        return _complete(a) and t is not None and a["cue_s"] <= t < a["seconds"]

    return {
        "按时释放": _ratio(casts, lambda a: _verdict(a) == "按时释放"),
        "提前释放": _ratio(casts, lambda a: _verdict(a) == "提前释放"),
        "未释放": _ratio(casts, lambda a: _verdict(a) == "未释放"),
        "结印待复核": _ratio(casts, lambda a: _verdict(a) == "待复核"),
        "对照误释放": _ratio(controls, lambda a: a["quality"]["fired"]),
        "对照待复核": _ratio(controls, lambda a: _verdict(a) == "待复核"),
        "苍动作误触无量空处": _ratio(blue, lambda a: a["quality"]["fired"]),
        "苍回放按时触发": _ratio(blue, blue_on_time),
        "其余动作误触苍": _ratio(other, lambda a: a["quality"]["blue_time"] is not None),
    }


def _issues(trials):
    interrupted = sum(a["interrupted"] for a in trials)
    missing = sum(a["label"] != CAL and not _has_cue(a) for a in trials)
    mismatch = sum(not a["quality"]["live_match"] for a in trials)
    return f"中断 {interrupted} 次，缺提示 {missing} 次，实时与回放不一致 {mismatch} 次。"


def summary(trials):
    stats = _scores(trials)
    return (f"无量空处按时释放 {stats['按时释放']}，提前释放 {stats['提前释放']}，"
            f"未释放 {stats['未释放']}，对照误释放 {stats['对照误释放']}，"
            f"非苍动作误触苍 {stats['其余动作误触苍']}。{_issues(trials)}")


def _stamp(t):
    return DASH if t is None else f"{t:.3f}"


def _diagnostic(rows):
    if not rows:
        return "提示后无帧"
    freq = Counter(r["signal"] for r in rows)
    reasons = {"side": "手别不符", "multi": "多手", "missing": "未检出手",
               "invalid": "关键点不完整", "shape": "手形不符", "separate": "交叉证据不足",
               "weak": "弱证据", "strong": "强证据"}
    common, n = freq.most_common(1)[0]
    best = max(r["held"] for r in rows)
    return f"最长 {best:.3f} 秒，{reasons.get(common, common)} {n}/{len(rows)} 帧"


def _parallel_coverage(a):
    """Check that a visible, unambiguous hand could have held for 300 ms."""
    if not _complete(a):
        return False
    start = previous = None
    for row in a["rows"]:
        t = row["t"]
        if t < a["cue_s"]:
            continue
        if row["crossed"] is None:
            start = previous = None
            continue
        if previous is None or t - previous > MAX_GAP_S + EPS:
            start = t
        if t - start >= HOLD_S - EPS:
            return True
        previous = t
    return False


def _comparison(trials):
    reference = [dict(a, quality={**a["quality"], **a["quality"]["reference"]})
                 for a in trials if a["label"] != CAL]
    before, after = _scores(reference), _scores(trials)
    lines = ["", "## 同一批关键点上的两版对比", "",
             "|指标|第一版回放|第二版实时|", "|---|---:|---:|"]
    for key in ("按时释放", "提前释放", "未释放", "对照误释放"):
        lines.append(f"|{key}|{before[key]}|{after[key]}|")
    pairs = [a for a in trials if a["label"] in ("seal_parallel", "seal_parallel_tilt")]
    insufficient = [str(a["trial"]) for a in pairs if not _parallel_coverage(a)]
    lines.extend(["", f"并指对照中，绿字后能连续测量至少 0.30 秒的有 {_ratio(pairs, _parallel_coverage)} 次。"])
    if insufficient:
        lines.append("第 " + "、".join(insufficient) + " 次缺少充分的并指观测，未触发不能证明已分清并指。")
    return lines


def report(trials, *, second=False):
    """Use actual green cue times for scoring, never the nominal prompt schedule."""
    cal = next((a["quality"]["calibration"] for a in trials if a["label"] == CAL), None)
    title, total = ("第二轮侧掌验证", len(TRIALS2)) if second else ("第一轮结印验证", len(TRIALS))
    lines = [f"# 无量空处 · {title}　{len(trials)}/{total}", "",
             "右手校准记录　" + (cal["note"] if cal else "尚未采集"), "",
             _issues(trials) + "除校准外，已保存试次全部纳入分母。中断或缺提示时不计成功，"
             "对照中已经发生的误释放仍计入。无量空处采用实时记录，苍按同一批关键点单独回放。", "",
             "|指标|次数 / 已记录次数|", "|---|---:|"]
    lines.extend(f"|{key}|{value}|" for key, value in _scores(trials).items()
                 if not second or not key.startswith("苍"))
    if second:
        lines.extend(_comparison(trials))
    lines += ["", "## 逐次结果", "",
              "|序号|动作|绿字|结印起点|释放|无量空处判定|苍触发|备注|",
              "|---:|---|---:|---:|---:|---|---:|---|"]
    for a in trials:
        q = a["quality"]
        notes = []
        if a["interrupted"]:
            notes.append("中断")
        if a["label"] != CAL and not _has_cue(a):
            notes.append("缺提示")
        if not q["live_match"]:
            notes.append("回放不一致")
        cells = [str(a["trial"]), TITLES[a["label"]], _stamp(a["cue_s"]), _stamp(q["start"]),
                 _stamp(q["time"]), _verdict(a), _stamp(q["blue_time"]), "、".join(notes) or DASH]
        lines.append("|" + "|".join(cells) + "|")
    lines += ["", "时刻从采样开始算，单位为秒。结印起点仅显示最终触发的那段保持。"
              f"绿字出现后开始结印，稳定保持至少 {HOLD_S:.2f} 秒并在采样结束前触发，计为按时释放。"
              "提示至释放还包含反应和动作时间。" +
              ("本轮只在后台检查是否误触苍。" if second else "苍的对照动作要求在绿字出现后触发苍。"), "",
              "## 绿字后的手势证据", "",
              "|序号|最长保持与最常见判定|投影相交帧 / 可测帧|", "|---:|---|---:|"]
    for a in trials:
        if a["label"] == CAL:
            continue
        rows = [r for r in a["rows"] if r["t"] >= a["cue_s"]] if _has_cue(a) else []
        observed = [r for r in rows if r["crossed"] is not None]
        diagnostic = _diagnostic(rows) if _has_cue(a) else DASH
        lines.append(f"|{a['trial']}|{diagnostic}|{_ratio(observed, lambda r: r['crossed'])}|")
    lines += ["", "保持计时在触发时停止。投影相交只描述画面内的指骨线段。帧数用于排查跟踪和手形判断，不能据此推断动作做错。"
              "本轮仅供个人识别诊断，尚未验证游戏内表现。"]
    return "\n".join(lines) + "\n"
