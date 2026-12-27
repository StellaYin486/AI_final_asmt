"""Offline regression on fixed development sessions, including negative actions.

Run from the project root with .venv/bin/python -B -m gesture_lab.joint_replay.
Only stored capture times, hand counts, side tags and landmarks enter Tracker.
"""
from dataclasses import dataclass

from . import blue_report, blue_trial, joint, void_trial
from .session import HOME, load_json


# Pin this comparison to the original sessions even after new trials appear.
LEFT = "20261215T081059Z_pilot_b0fc901b"
SESSIONS = {
    "purple3": "20261218T090654Z_purple3_3ebfcd03",
    "red4": "20261220T015815Z_red4_46b7fe43",
    "blue2": "20261220T105913Z_blue2_db034d77",
    "void2": "20261220T120802Z_void2_c1515c12",
    "void3": "20261221T105926Z_void3_deb7b374",
}
NAMES = {"purple": "茈", "red": "赫", "blue": "苍", "void": "无量空处", None: "—"}
TITLES = dict(zip(SESSIONS, ("茈三", "赫四", "苍二", "无量二", "无量三")))
CAL = {*blue_trial.CAL, void_trial.CAL}
CASES = {
    ("purple", "cast"): {"turn_cast", "turn_slow", "purple"},
    ("purple", "cancel"): {"turn_lower"},
    ("purple", "hold"): {"turn_hold", "turn_partial"},
    ("red", "cast"): {"side_cast", "side_slow"},
    ("red", "cancel"): {"side_lower"},
    ("red", "hold"): {"side_hold", "side_partial"},
    ("blue", "cast"): set(blue_trial.MOVE),
    ("blue", "hold"): {"hold"},
    ("void", "cast"): {"seal_natural", "seal_pair", "seal_parallel", "seal_parallel_tilt",
                       "hold_cross", "hold_pair"},
    ("void", "cancel"): {"cancel_cross", "cancel_pair"},
    (None, "idle"): {"turn_direct", "side_direct", "idle_lift", "idle_pass", "direct",
                     "left_open", "seal_index", "seal_v", "seal_left", "test_index",
                     "test_v", "test_front", "test_left"},
}
EXPECTED = {k: target for target, labels in CASES.items() for k in labels}


def sessions(home=HOME):
    data = {}
    for phase, name in SESSIONS.items():
        path = home / name
        meta = load_json(path / "session.json")
        data[phase] = []
        for i, label in enumerate(meta["labels"], 1):
            a = load_json(path / f"trial_{i:03d}.json")
            if ((meta["phase"], a["session"], a["trial"], a["label"]) != (phase, name, i, label)
                    or a["interrupted"] or not a["rows"] or not meta["mirrored"]):
                raise ValueError(f"{phase} #{i} 批次或记录不完整")
            data[phase].append(a)
    left = load_json(home / LEFT / "trial_001.json")
    clips = [*data["blue2"][:2], left]
    if (load_json(home / LEFT / "session.json")["hand"] != "Left"
            or left["session"] != LEFT or [r["label"] for r in clips] != [*blue_trial.CAL, "blue"]):
        raise ValueError("缺少左右手校准")
    config = joint.calibration([dict(r, label=k) for r, k in zip(clips, joint.CAL, strict=True)])
    if not config["ready"]:
        raise ValueError(config["note"])
    for phase in ("void2", "void3"):
        cal = void_trial.calibration(data[phase][:1])
        if not cal["ready"] or cal["right_tag"] != config["right_tag"]:
            raise ValueError(f"{phase} 右手校准不一致")
    return config, [(k, a) for k, group in data.items() for a in group if a["label"] not in CAL]


def replay(width, height, rows, start, config, voice):
    """The caller sets the request epoch. Never pad an incomplete recording."""
    tracker = joint.Tracker(width, height, config, voice_s=voice)
    timeline = []
    for source in rows:
        if source["t"] < start:
            continue
        row = {k: source[k] for k in ("t", "count", "side", "points", "raw_count") if k in source}
        row["t"] = round(source["t"] - start, 6)
        event = tracker.push(row) or {}
        timeline.append(dict(t=row["t"], event=event.get("event"), skill=event.get("skill"),
                             reason=event.get("reason"), state=tracker.state,
                             axis=event.get("axis", 0.), tracked=event.get("tracked", False)))
    if not timeline:
        raise ValueError("请求开始后缺少观测")
    return timeline


@dataclass
class Score:
    phase: str
    number: int
    label: str
    target: str | None
    goal: str
    result: str
    events: list
    blue: dict | None = None

    def skills(self, kind):
        return [r["skill"] for r in self.events if r["event"] == kind]

    @property
    def wrong_lock(self):
        return any(s != self.target for s in self.skills("lock"))

    @property
    def wrong_cast(self):
        return any(self.goal != "cast" or s != self.target for s in self.skills("cast"))


def score(phase, a, timeline, voice):
    target, goal = EXPECTED[a["label"]]
    events = [r for r in timeline if r["event"] and r["event"] != "axis"]
    s = Score(phase, a["trial"], a["label"], target, goal, "", events)
    lock, cast = s.skills("lock"), s.skills("cast")
    if target == "blue" and goal == "cast":
        s.blue = blue_report._score(dict(a, rows=timeline), second=True)
    if len(lock) > 1 or len(cast) > 1:
        s.result = "重复事件"
    elif s.wrong_cast:
        s.result = "误释放"
    elif s.wrong_lock:
        s.result = "误锁"
    elif goal == "idle":
        s.result = "未触发"
    elif not lock:
        s.result = "漏锁"
    elif goal == "hold":
        s.result = "锁定未放"
    elif goal == "cancel":
        ok = any(r["event"] == "cancel" and r["skill"] == target and
                 (r["reason"] == "released" if target == "void" else
                  r["reason"] == "reset" and r["t"] >= a["cue_s"]) for r in events)
        s.result = "成功取消" if ok else "取消未确认"
    elif not cast:
        due = next(r["t"] for r in events if r["event"] == "lock") + voice
        if target == "void" and timeline[-1]["state"] == "locked" and timeline[-1]["t"] < due:
            s.result = "记录截断"
        else:
            s.result = "跟踪中断" if any(r["reason"] == "lost" for r in events) else "未释放"
    elif s.blue:
        s.result = s.blue["status"]
    else:
        fired = next(r["t"] for r in events if r["event"] == "cast")
        earliest = (next(r["t"] for r in events if r["event"] == "lock") + voice
                    if target == "void" else a["cue_s"])
        s.result = "按时释放" if fired >= earliest - 1e-6 else "提前释放"
    return s


def run(cases, config, voice):
    results = []
    for phase, a in cases:
        # Red, Purple and Blue recordings begin *before* their release prompts.
        # Only Void had an explicit simulated start key.
        start = a["cue_s"] if phase in ("void2", "void3") else 0.
        timeline = replay(a["width"], a["height"], a["rows"], start, config, voice)
        results.append(score(phase, a, timeline, voice))
    return results


def ratio(rows, passed):
    return f"{sum(bool(passed(r)) for r in rows)}/{len(rows)}" if rows else "—"


def report(results):
    """Summarise both delayed-release settings, always retaining failures."""
    rows = results[1.5]
    out = ["# 四术式联合回放", "",
           f"版本 `{joint.VERSION}`。同一位玩家的 {len(rows)} 段历史关键点，已排除校准。"
           "五个批次均用于开发，结果不代表独立测试或实机准确率。",
           "", "## 两种等待时长", "",
           "|锁定后等待|应放且按时释放|误锁|误放|重复锁定或释放|无量三正常释放|无量三主动取消|无量二截断|",
           "|---|---|---|---|---|---|---|---|"]
    def success(r):
        return r.result == "按时释放"

    for delay, group in results.items():
        v3 = [r for r in group if r.phase == "void3"]
        cells = [f"{delay:.1f} 秒", ratio([r for r in group if r.goal == "cast"], success),
                 ratio(group, lambda r: r.wrong_lock), ratio(group, lambda r: r.wrong_cast),
                 ratio(group, lambda r: r.result == "重复事件"),
                 ratio([r for r in v3 if r.goal == "cast"], success),
                 ratio([r for r in v3 if r.goal == "cancel"], lambda r: r.result == "成功取消"),
                 ratio([r for r in group if r.phase == "void2" and r.goal == "cast"],
                       lambda r: r.result == "记录截断")]
        out.append("|" + "|".join(cells) + "|")
    out += ["", "误锁指锁到错误术式或无起手时锁定。误放指不该释放时释放或释放其他术式。"
            "两个指标均以全部试次为分母。按时释放仅统计目标术式，截断和跟踪中断保留在分母中。",
            "", "无量三第 5 次的原始成绩仍为 1 秒时误放。本人确认当次反应较慢。"
            "对比只改变同批数据的等待时长，没有重新采集或改写原成绩。"
            "无量二以第三轮的手形定义评分，并指也有效。旧记录到期时若还未覆盖整个等待时间，"
            "标记为记录截断。跟踪中断另列，均不补帧。", "",
            "## 1.5 秒设置下的专项检查", "",
            "|批次|有效起手锁对技能|按时释放|取消确认|无需释放且未放|",
            "|---|---|---|---|---|"]
    for phase, title in TITLES.items():
        batch = [r for r in rows if r.phase == phase]
        cells = [title, ratio([r for r in batch if r.target], lambda r: r.skills("lock") == [r.target]),
                 ratio([r for r in batch if r.goal == "cast"], success),
                 ratio([r for r in batch if r.goal == "cancel"], lambda r: r.result == "成功取消"),
                 ratio([r for r in batch if r.goal != "cast"], lambda r: not r.skills("cast"))]
        out.append("|" + "|".join(cells) + "|")
    blue = [r.blue for r in rows if r.blue]
    turns = [b for b in blue if b.get("label") in blue_report.SIGN]
    still = [b for b in blue if b.get("label") not in blue_report.SIGN]
    out += ["", f"应锁定的试次中，锁定正确 {ratio([r for r in rows if r.target], lambda r: r.skills('lock') == [r.target])}。"
            f"无需锁定且无触发 {ratio([r for r in rows if r.goal == 'idle'], lambda r: r.result == '未触发')}。"
            f"所有无需释放的试次中，正确未放 {ratio([r for r in rows if r.goal != 'cast'], lambda r: not r.skills('cast'))}。",
            "", "苍二的左手茈对照按应释放茈计分。取消包括茈和赫放下手，以及无量空处锁定后张手。",
            "", f"苍保留整段 11.5 秒，按原始动作提示分段。方向正确 {ratio(turns, lambda b: b['sign'])}，"
            f"回正停住 {ratio(turns, lambda b: b['stopped'])}，保持或平移无漂移 {ratio(still, lambda b: b['stable'])}，"
            f"按指令握拳或放下结束 {ratio(blue, lambda b: b['expected_end'])}。沿用苍第二轮的停稳标准，失去跟踪不计为回正。",
            "", "## 每次施法", "",
            "事件时间按请求起点计算，单位为秒。无量空处以起手提示为零点，其他试次从采集起点计时。"
            "每次使用新的联合识别器。判定器只接收校准、画面尺寸、手数、关键点、手别与相对时间。"
            "任务名、历史检测输出与预期术式不参与识别。", "",
            "|批次与次序|预期|1 秒结果|1.5 秒结果|1.5 秒事件|操控与收招|",
            "|---|---|---|---|---|---|"]
    names = {"lock": "锁", "cast": "放", "cancel": "取消", "end": "结束"}
    goals = {"cast": "释放", "hold": "仅蓄力", "cancel": "取消", "idle": "无施法"}
    for base, r in zip(results[1.], rows, strict=True):
        trace = "、".join(f"{NAMES[e['skill']]}{names[e['event']]} {e['t']:.3f}" for e in r.events)
        target = (NAMES[r.target] if r.target else "") + goals[r.goal]
        detail = ""
        if r.blue:
            b = r.blue
            speed = f"{b['axis']:+.0%} " if b["axis"] is not None else ""
            detail = f"{speed}{b['control']}，{b['finish']}"
        out.append(f"|{TITLES[r.phase]} {r.number}|{target}|{base.result}|{r.result}|{trace or '—'}|{detail or '—'}|")
    out += ["", "旧版相机校准取自首轮左手张掌、苍二的右手张掌与握拳，并核对两批无量空处的右手校准。"
            "历史试次中无法恢复已丢弃的双手关键点，仍需单独做双手同框和现场混合验证。",
            "", "复核命令为 `.venv/bin/python -B -m gesture_lab.joint_replay`，需本机原始关键点记录。"]
    return "\n".join(out) + "\n"


def main():
    config, cases = sessions()
    results = {delay: run(cases, config, delay) for delay in (1., 1.5)}
    path = HOME.parent / "联动规划" / "四术式联合回放.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report(results), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
