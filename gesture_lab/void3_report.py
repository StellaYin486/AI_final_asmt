"""Score the live side-on hold experiment from its saved events and timestamps."""
from statistics import median

from .void import EPS, MAX_GAP_S, MIN_STRONG
from .void3 import LOCK_S, VOICE_S
from .void3_trial import CAL, CASTS, CANCELS, TRIALS, TITLES

DASH = "—"
REASONS = {"released": "松手", "lost": "跟踪中断", "timeout": "超时", "switched": "换手"}


def _cue(a):
    return a["cue_s"] is not None and 0 < a["cue_s"] < a["seconds"]


def _issues(a):
    q = a["quality"]
    notes = []
    if a["interrupted"]:
        notes.append("中断")
    if a["label"] != CAL and not _cue(a):
        notes.append("缺提示")
    if not q["live_match"]:
        notes.append("回放不一致")
    if not q["calibration"]["ready"]:
        notes.append("校准未通过")
    return notes


def _locked(a):
    t = a["quality"]["lock"]
    return (not _issues(a) and t is not None
            and a["cue_s"] + LOCK_S - EPS <= t < a["seconds"])


def _observed(a):
    """A control needs enough usable hand observations to test a lock."""
    if _issues(a):
        return False
    previous = None
    for r in a["rows"]:
        t = r["t"]
        if not a["cue_s"] <= t < a["seconds"] or r["signal"] not in ("match", "weak", "released", "side"):
            previous = None
            continue
        if previous is None or t - previous > MAX_GAP_S + EPS:
            start, count = t, 0
        count += 1
        previous = t
        if count >= MIN_STRONG and t - start >= LOCK_S - EPS:
            return True
    return False


def _verdict(a):
    q, label = a["quality"], a["label"]
    if label == CAL:
        return "校准通过" if not _issues(a) else "待复核"
    if label not in CASTS:
        if q["fired"]:
            return "误释放"
        if label not in CANCELS:
            if q["lock"] is not None:
                return "误锁定"
            return "未触发" if _observed(a) else "待复核"
    if _issues(a):
        return "待复核"
    if not _locked(a):
        return "未锁定" if q["lock"] is None and not q["fired"] else "锁定异常"
    if label in CANCELS:
        if (q["reason"] == "released" and q["time"] is None and q["cancel"] is not None
                and q["lock"] < q["cancel"] < a["seconds"]):
            return "主动取消成功"
        return "未确认主动取消"
    if not q["fired"]:
        return "锁定后未释放"
    t = q["time"]
    if (t is None or q["cancel"] is not None or not q["lock"] + VOICE_S - EPS <= t < a["seconds"]
            or not any(abs(r["t"] - t) <= EPS and r["signal"] == "match" for r in a["rows"])):
        return "释放异常"
    return "按时释放"


def _ratio(group, test):
    return f"{sum(bool(test(a)) for a in group)}/{len(group)}" if group else DASH


def _scores(trials):
    casts = [a for a in trials if a["label"] in CASTS]
    cancels = [a for a in trials if a["label"] in CANCELS]
    controls = [a for a in trials if a["label"] not in (CAL, *CASTS, *CANCELS)]

    def success(a):
        return _verdict(a) == "按时释放"

    return {
        "目标动作锁定": _ratio(casts, _locked),
        "目标动作按时释放": _ratio(casts, success),
        "交叉按时释放": _ratio([a for a in casts if a["label"] == "hold_cross"], success),
        "并指按时释放": _ratio([a for a in casts if a["label"] == "hold_pair"], success),
        "主动取消成功": _ratio(cancels, lambda a: _verdict(a) == "主动取消成功"),
        "取消时误释放": _ratio(cancels, lambda a: a["quality"]["fired"]),
        "对照误锁定": _ratio(controls, lambda a: a["quality"]["lock"] is not None),
        "对照误释放": _ratio(controls, lambda a: a["quality"]["fired"]),
        "对照观测不足或待复核": _ratio(controls, lambda a: not _observed(a)),
    }


def _warnings(trials):
    notes = [_issues(a) for a in trials]
    return "，".join(f"{name} {sum(name in n for n in notes)} 次"
                    for name in ("中断", "缺提示", "回放不一致")) + "。"


def summary(trials):
    stats = _scores(trials)
    return "，".join(f"{name} {value}" for name, value in stats.items()) + "。" + _warnings(trials)


def _stamp(t):
    return DASH if t is None else f"{t:.3f}"


def report(trials):
    cal = next((a["quality"]["calibration"]["note"] for a in trials if a["label"] == CAL), "尚未校准")
    lines = [f"# 无量空处 · 第三轮持续结印验证　{len(trials)}/{len(TRIALS)}", "", cal, "",
             f"右手侧掌交叉或并指稳定 {LOCK_S:.2f} 秒后锁定。随后继续保持 {VOICE_S:.2f} 秒，"
             "到点仍识别到有效手势才释放。台词时段为静音模拟。", "",
             _warnings(trials) + "各类分母包括该类已保存的全部试次。中断、缺提示和回放不一致时不计成功，"
             "已发生的误锁定和误释放仍计入。对照缺少足够时长的连续单手观测时需复核。", "",
             "|指标|次数 / 已记录次数|", "|---|---:|"]
    lines.extend(f"|{k}|{v}|" for k, v in _scores(trials).items())
    delays = [a["quality"]["lock"] - a["cue_s"] for a in trials if a["label"] in CASTS
              and not a["quality"]["preposed"] and _locked(a)]
    lines += ["", f"绿字到锁定的中位用时（秒）　{_stamp(median(delays) if delays else None)}"
              f"　共 {len(delays)} 次。包含反应与起手时间。提示前已摆好手势的试次仍计入结果，不计入用时。", "",
              "## 逐次结果", "", "时间从采样开始计算，单位为秒。只有锁定后主动松手且未释放才算取消成功。", "",
              "|序号|动作|绿字|锁定|释放|取消|判定|备注|", "|---:|---|---:|---:|---:|---:|---|---|"]
    for a in trials:
        q = a["quality"]
        notes = _issues(a)
        if q["preposed"]:
            notes.append("提前摆好")
        if q["reason"]:
            notes.append(REASONS.get(q["reason"], q["reason"]))
        if a["label"] not in (CAL, *CASTS, *CANCELS) and not _observed(a):
            notes.append("对照需复核")
        cells = [str(a["trial"]), TITLES[a["label"]], _stamp(a["cue_s"]), _stamp(q["lock"]),
                 _stamp(q["time"]), _stamp(q["cancel"]), _verdict(a), "、".join(notes) or DASH]
        lines.append("|" + "|".join(cells) + "|")
    return "\n".join(lines) + "\n"
