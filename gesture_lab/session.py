"""Local skeleton-only data. No camera, model, image loader or network dependency."""
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
from statistics import median
from uuid import uuid4

import numpy as np

from .features import measure, flick_trace
from .protocol import (VOID_LABS, VOID2_LAB, VOID3_LAB, BLUE_LABS, BLUE2_LAB, RED_LABS, TURN, TRI, TURN_LABELS, THIRD, IDLE_ACTIONS, TURN_CUE, TURN_LENGTH, FORMAL, PHASES, LEVELS, HANDS, FINGERS, LABELS, RED, schedule,
                       duration, expected)

HOME = Path(__file__).resolve().parents[1] / "work/gesture_lab"
VERSION = 1


def _void_settings(phase):
    if phase == VOID3_LAB:
        from .void3_trial import settings
        return settings()
    from .void_trial import settings
    return settings(second=phase == VOID2_LAB)


def save_json(path, payload):
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    tmp = path.with_suffix(".tmp-" + secrets.token_hex(4))
    with tmp.open("x", encoding="utf8") as f:
        tmp.chmod(0o600)
        f.write(data)
    try:
        # Atomic creation; never overwrite a committed attempt after restart.
        path.hardlink_to(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def load_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def observation(t, hands):
    """Drop ambiguous frames, retain their timestamps so misses stay measurable."""
    p = side = None
    if len(hands) == 1:
        points, side = hands[0]
        a = np.asarray(points, dtype=float)
        if a.shape == (21, 3) and np.isfinite(a).all():
            p = a.round(6).tolist()
    return dict(t=round(float(t),6), count=len(hands), side=side, points=p)


def diagnostics(label, rows, w, h, finger):
    """Quality markers are not class labels. Never remove failed test windows."""
    valid = []
    gaps = {k: [] for k in ("pinch8","pinch12")}
    times = [r['t'] for r in rows]
    if any(b <= a for a,b in zip(times,times[1:])):
        raise ValueError("帧时间必须递增")
    for r in rows:
        m = None
        if r["points"] is not None:
            try:
                m = measure(r["points"], w, h)
            except ValueError:
                pass
        if m is not None:
            valid.append(m)
        for k in gaps:
            gaps[k].append(m[k] if m else None)
    n = len(times)
    observed = len(valid) / max(1, n)
    dt = np.diff(times)
    fps = float((n-1)/(times[-1]-times[0])) if n>1 else 0
    span = float(median(v["span"] for v in valid)) if valid else None
    warnings = []
    if fps < 18 or (len(dt) and max(dt) > .15):
        warnings.append("采集帧率偏低或有停顿")
    if label == "empty":
        if observed > .1:
            warnings.append("无手对照里检出了手")
    elif label not in ("transition","turn_lower") and label not in IDLE_ACTIONS:
        if observed < .7:
            warnings.append("有效单手帧不足七成")
        if span is not None and span < 42:
            warnings.append("手在画面里偏小")
    if n and sum(r['count']>1 for r in rows)/n > .1:
        warnings.append("检测到多只手")
    if label in TURN_LABELS or label in IDLE_ACTIONS:
        from .turn import analyze_turn
        result = analyze_turn(rows,w,h)
        return {"frames":n,"single_fraction":round(observed,4),"fps":round(fps,2),
                "max_dt":float(max(dt, default=0.0)),"span":span,"turn":result,
                "warnings":warnings}
    events = {}
    for key, seq in gaps.items():
        if n:
            result = flick_trace(times, seq)
            events[key] = dict(fired=bool(result["fired"]),
                               time=float(result["time"]) if result["time"] is not None else None)
    primary = "pinch8" if finger=="index" else "pinch12"
    return {"frames":n, "single_fraction":round(observed,4), "fps":round(fps,2),
            "max_dt":float(max(dt, default=0.0)), "span":span,
            "crossed_fraction":round(float(np.mean([m["crossed"] for m in valid])),4) if valid else None,
            "cross_median":float(median(m['cross'] for m in valid)) if valid else None,
            "flick":events, "selected_gap":primary, "warnings":warnings}


class Session:
    def __init__(self, path):
        self.path = Path(path)
        self.meta = load_json(self.path/'session.json')
        m = self.meta
        if m["schema"] != VERSION or self.path.name != m["id"]:
            raise ValueError("采集记录版本或目录不匹配")
        if m["labels"] != schedule(m["phase"], m["red"], m["seed"], legacy=m["finger"] != "triple"):
            raise ValueError("采集顺序与记录不一致")
        if m["phase"] in (TURN, THIRD) and (m["hand"],m["finger"],m["red"]) != ("Left","triple","red_index"):
            raise ValueError("指尖实验的手势设置不匹配")
        if m["phase"] in VOID_LABS:
            if ((m["hand"],m["finger"],m["red"]) != ("Right","index","red_index")
                    or any(m.get(k) != v for k,v in _void_settings(m["phase"]).items())):
                raise ValueError("无量空处的实验版本或手势设置不匹配")
        if m["phase"] in BLUE_LABS:
            from .blue_trial import settings
            if m["hand"] != "Right" or any(m.get(k)!=v for k,v in settings(second=m["phase"]==BLUE2_LAB).items()):
                raise ValueError("苍的实验版本或手势设置不匹配")
        if m["phase"] == THIRD:
            from .fingers3 import VERSION as rule
            if m.get("rule") != rule or m.get("cue_s") != TURN_CUE or m.get("window_s") != TURN_LENGTH:
                raise ValueError("第三轮记录与当前规则或采样时间不一致")
        if m["phase"] in RED_LABS:
            from .trial_red import settings
            if ((m["hand"], m["finger"], m["red"]) != ("Left", "index", "red_index")
                    or any(m.get(k) != v for k,v in settings(m["phase"]).items())):
                raise ValueError("赫的手形、采样设置或识别版本不一致")
        self.index = 0
        while self.index < len(m["labels"]) and self.filename().is_file():
            self.index += 1

    @classmethod
    def create(cls, hand, finger, red, condition, phase="pilot", home=HOME):
        if phase in VOID_LABS and (hand,finger,red) != ("Right","index","red_index"):
            raise ValueError("无量空处固定使用右手食指和中指")
        if phase in BLUE_LABS and hand != "Right":
            raise ValueError("苍的操控手固定为右手")
        if phase in RED_LABS and (hand, finger, red) != ("Left", "index", "red_index"):
            raise ValueError("赫的转腕实验固定左手食指")
        if phase in FORMAL and finger != "triple":
            raise ValueError("正式批次只接受三指蓄力，旧双指批次仅供回放")
        fingers = {"triple":TRI} if phase in (TURN, THIRD) or phase in FORMAL else FINGERS
        if phase in (TURN, THIRD) and (hand,red)!=("Left","red_index"):
            raise ValueError("本轮固定左手，赫为食指版")
        if any(value not in choices for value,choices in [(hand,HANDS),(finger,fingers),
                (red,RED),(condition,LEVELS),(phase,PHASES)]):
            raise ValueError("请选择此次采集的手、弹指、赫和环境")
        now = datetime.now(timezone.utc)
        sid = now.strftime("%Y%m%dT%H%M%SZ_") + phase + "_" + uuid4().hex[:8]
        folder = Path(home)/sid
        folder.mkdir(parents=True,mode=0o700)
        seed = secrets.randbits(32)
        meta = dict(schema=VERSION, id=sid, phase=phase, hand=hand, finger=finger,
                    red=red, condition=condition, seed=seed, created=now.isoformat(),
                    mirrored=True, labels=schedule(phase,red,seed))
        if finger=="triple":
            from .turn import VERSION as turn_version
            meta.update(rule=turn_version,charge=[4,8,12],extended_at_charge=[16,20],
                        palm="edge_on_stationary",release="full_open_toward_camera",
                        speed_required=False)
        if phase == THIRD:
            from .fingers3 import VERSION as rule
            meta.update(rule=rule, reference_rule=turn_version, window_s=TURN_LENGTH,
                        cue_s=TURN_CUE, cue_policy="fixed", live_feedback=True)
        if phase in RED_LABS:
            from .trial_red import settings
            meta.update(settings(phase))
        if phase in BLUE_LABS:
            from .blue_trial import settings
            meta.update(settings(second=phase==BLUE2_LAB))
        if phase in VOID_LABS:
            meta.update(_void_settings(phase))
        if phase==TURN:
            meta.update(red_charge="back_to_camera_index_up",red_release="point_toward_camera")
        save_json(folder/"session.json",meta)
        return cls(folder)

    @property
    def done(self):
        return self.index >= len(self.meta["labels"])

    @property
    def label(self):
        return self.meta["labels"][self.index]

    @property
    def heldout(self):
        return self.meta["phase"] in ("val","test")

    def filename(self):
        return self.path/f"trial_{self.index+1:03d}.json"

    def commit(self, rows, width, height, cue=None, interrupted=False, *, live_result=None):
        if self.done or width<=0 or height<=0:
            raise ValueError("无可用试次或尺寸不正确")
        label, m = self.label, self.meta
        seconds = duration(m["phase"], label)
        if not interrupted and not rows:
            raise ValueError("没有帧数据")
        if any(r["t"] < 0 or r["t"] >= seconds for r in rows):
            raise ValueError("帧时间超出本次窗口")
        extra={}
        if m["phase"] in VOID_LABS:
            if m["phase"] == VOID3_LAB:
                from .void3_trial import diagnose
            else:
                from .void_trial import diagnose
            d = diagnose(self, rows, width, height, cue, live_result, interrupted)
        elif m["phase"] in BLUE_LABS:
            from .blue_trial import extra_fields
            extra=extra_fields(self,rows,width,height,live_result)
            d=extra.pop("quality")
        elif m["phase"] in RED_LABS:
            from .trial_red import diagnose
            d = diagnose(rows, width, height, cue, live_result, phase=m["phase"])
        else:
            d = diagnostics(label,rows,width,height,m["finger"])
        if m["phase"] == THIRD:
            from .trial3 import compare
            if cue is not None and not 0 < cue < seconds:
                raise ValueError("提示时刻超出本次窗口")
            d.update(compare(rows, width, height, cue, d["turn"]))
            if live_result is not None:
                d["live_match"] = live_result == d["v3"]
                if not d["live_match"]:
                    # Preserve the actual outcome instead of dropping or
                    # silently replacing a discrepancy on replay.
                    d["v3_replay"], d["v3"] = d["v3"], live_result
                    d["warnings"].append("实时结果与回放不一致")
        data = dict(schema=VERSION, session=m["id"], trial=self.index+1,
                    label=label, target=expected(label,m["phase"],m["red"]),
                    seconds=seconds, width=width, height=height, cue_s=cue,
                    interrupted=interrupted, quality=d, rows=rows, **extra)
        save_json(self.filename(),data)
        self.index += 1
        return d

    def report(self):
        m = self.meta
        if m["phase"] in VOID_LABS:
            from .void_trial import records
            if m["phase"] == VOID3_LAB:
                from .void3_report import report
                text = report(records(self))
            else:
                from .void_report import report
                text = report(records(self), second=m["phase"]==VOID2_LAB)
            (self.path/"quality.md").write_text(text, encoding="utf8")
            return
        if m["phase"] in BLUE_LABS:
            from .blue_trial import records, calibration
            from .blue_report import report
            trials=records(self)
            (self.path/"quality.md").write_text(report(trials,calibration(trials),second=m["phase"]==BLUE2_LAB), encoding="utf8")
            return
        if m["phase"] in RED_LABS:
            from .report_red import report
            (self.path/"quality.md").write_text(report(self), encoding="utf8")
            return
        if m["phase"] == THIRD:
            from .report3 import report
            (self.path/"quality.md").write_text(report(self), encoding="utf8")
            return
        if m["phase"]==TURN:
            from .turn import report
            (self.path/"quality.md").write_text(report(self),encoding="utf8")
            return
        if m["finger"] == "triple":
            lines = [f"# {PHASES[m['phase']]} · {self.index}/{len(m['labels'])} 次", "",
                     f"{HANDS[m['hand']]} · {TRI} · {LEVELS[m['condition']]} · 自然及慢速全开均有效", "",
                     "每行对应一次完整采样。仅报告采样质量，不用于挑选验证或测试样本。", "",
                     "|次序|动作|帧率|单手占比|备注|", "|---:|---|---:|---:|---|"]
            for i in range(self.index):
                item = load_json(self.path/f"trial_{i+1:03d}.json")
                q = item["quality"]
                note = "中断，保留记录" if item["interrupted"] else "、".join(q["warnings"])
                lines.append(f"|{i+1}|{LABELS[item['label']][0]}|{q['fps']:.1f}|{q['single_fraction']:.0%}|{note}|")
            (self.path/"quality.md").write_text("\n".join(lines)+"\n", encoding="utf8")
            return
        lines = [f"# {PHASES[m['phase']]} · {self.index}/{len(m['labels'])} 次",
                 "", f"批次 `{m['id']}` · {HANDS[m['hand']]} · {FINGERS[m['finger']]} · {LEVELS[m['condition']]}", "",
                 "单手占比按所有采样帧计算。交叉为两根手指在画面上的投影交叉率。弹出时间是规则首次确认的时刻，单位为秒。以下数据用于检查采集质量，不能当作模型准确率或施法延迟。","",
                 "| 次序 | 动作 | 帧率 | 单手占比 | 交叉 | 拇食弹出 | 拇中弹出 | 备注 |",
                 "|---:|---|---:|---:|---:|---:|---:|---|"]
        for i in range(self.index):
            item = load_json(self.path/f"trial_{i+1:03d}.json")
            q=item["quality"]
            def moment(key):
                v=q["flick"].get(key,{}).get("time")
                return "—" if v is None else f"{v:.2f}"
            cross=q.get("crossed_fraction")
            note="中断，保留记录" if item["interrupted"] else "、".join(q["warnings"])
            lines.append(f"| {i+1} | {LABELS[item['label']][0]} | {q['fps']:.1f} | {q['single_fraction']:.0%} | "
                         + ("—" if cross is None else f"{cross:.0%}") +
                         f" | {moment('pinch8')} | {moment('pinch12')} | {note} |")
        (self.path/"quality.md").write_text("\n".join(lines)+"\n",encoding="utf8")
