"""Clock-driven prompts, right-hand calibration, blind replay and Blue cross-check."""
from collections import Counter

from . import blue, blue2, void, void2
from .protocol import TURN_CUE, TURN_LENGTH, VOID2_LAB
from .session import load_json, observation

CAL, CAL_SECONDS = "seal_cal", 2.
CASTS = ("seal_natural", "seal_pair", "seal_tilt")
TRIALS = (
    CAL, "seal_natural", "seal_parallel", "seal_pair", "seal_v",
    "seal_index", "seal_natural", "seal_blue", "seal_parallel_tilt",
    "seal_tilt", "seal_left", "seal_pass", "seal_relax", "seal_natural",
)
TRIALS2 = (
    CAL, "seal_natural", "seal_parallel", "seal_pair", "seal_index",
    "seal_natural", "seal_parallel_tilt", "seal_v", "seal_pair",
    "seal_parallel", "seal_left", "seal_natural",
)
# Preparation and cue text are never provided to the detector.
REST = "右手放在鼠标位置"
PAIR = "右手食指、中指并拢不交叉"
POSES = {
    CAL: ("校准 · 右手张掌", "右手张掌，掌心朝屏幕", "保持右手张掌"),
    "seal_natural": ("右手 · 自然结印", REST, "右手抬起，双指交叉保持"),
    "seal_pair": ("右手 · 并指后结印", PAIR, "右手双指交叉，保持"),
    "seal_tilt": ("右手 · 轻偏结印", REST, "右手结印，稍偏一点保持"),
    "seal_parallel": ("对照 · 并指", REST, "右手双指并拢，不交叉"),
    "seal_parallel_tilt": ("对照 · 并指转动", PAIR, "保持并指，手腕轻转向侧面"),
    "seal_v": ("对照 · 剪刀手", REST, "右手比出 V 字，保持"),
    "seal_index": ("对照 · 只竖食指", REST, "右手只竖食指，保持"),
    "seal_blue": ("对照 · 苍", "右手握拳，拳心朝屏幕", "右手五指张开，掌心朝屏幕"),
    "seal_left": ("对照 · 左手结印", "左手放在键盘位置", "只用左手结印，保持"),
    "seal_pass": ("对照 · 经过镜头", REST, "右手自然经过镜头，再放下"),
    "seal_relax": ("对照 · 自然抬手", REST, "抬起右手，手指放松保持"),
}
TITLES = {key: p[0] for key, p in POSES.items()}


SIDE_CUES = {
    "seal_natural": ("右手留在鼠标处，等绿字", "右手侧掌结印，保持"),
    "seal_pair": ("右手侧掌，双指并拢不交叉", "只交叉食指和中指，保持"),
    "seal_parallel": ("右手留在鼠标处，等绿字", "右手侧掌，双指并拢不交叉"),
    "seal_parallel_tilt": ("右手双指并拢不交叉", "保持并指，掌心转向侧面"),
}


def instruction(label, t, *, second=False):
    if second and label in SIDE_CUES:
        return SIDE_CUES[label][int(t >= TURN_CUE)]
    return POSES[label][1 if label == CAL or t < TURN_CUE else 2]


def preview(label, *, second=False):
    if second and label in SIDE_CUES:
        return {
            "seal_natural": "绿字后抬起右手，掌心朝侧面。食指和中指交叉，其余手指收拢，保持。",
            "seal_pair": "先侧掌并指，绿字后食指和中指交叉，保持。手掌不用转动。",
            "seal_parallel": "绿字后抬起右手，掌心朝侧面。食指和中指紧贴并拢，全程不交叉。",
            "seal_parallel_tilt": "食指和中指并拢。绿字后轻转手腕到平常结印的角度，双指始终不交叉。",
        }[label]
    if label == CAL:
        return "只让右手入镜，张开五指，手腕和指尖完整入镜。保持到结束。"
    if label == "seal_left":
        return "本次仅左手入镜。绿字后左手食指和中指交叉，其余手指收拢。"
    if label in CASTS:
        return {"seal_natural": "右手从鼠标位置自然抬起。", "seal_pair": "先并指，绿字后再交叉。",
                "seal_tilt": "手掌比平时稍偏向侧面。"}[label] + "食指和中指交叉，其余手指收拢。保持到结束。"
    return instruction(label, 0) + "。绿字后" + instruction(label, TURN_CUE) + "。"


def settings(*, second=False):
    spec = dict(rule=void.VERSION, crosscheck_rule=blue2.VERSION, hold_s=void.HOLD_S,
                max_gap_s=void.MAX_GAP_S, weak_s=void.WEAK_S, min_strong=void.MIN_STRONG,
                cal_s=CAL_SECONDS, window_s=TURN_LENGTH, cue_s=TURN_CUE,
                cue_policy="fixed", live_feedback=True, release="cross_and_hold",
                fingers=[8, 12], mirrored=True)
    if second:
        spec.update(rule=void2.VERSION, reference_rule=void.VERSION, palm="side",
                    side_breadth=void2.SIDE_BREADTH, side_depth=void2.SIDE_DEPTH,
                    pip_close=void2.PIP_CLOSE, pip_reversed=void2.PIP_REVERSED,
                    pip_visible=void2.PIP_VISIBLE, occluded_gap=void2.MAX_OCCLUDED_GAP)
    return spec


def records(session, limit=None):
    n = session.index if limit is None else min(limit, session.index)
    trials = []
    for i, label in enumerate(session.meta["labels"][:n], 1):
        a = load_json(session.path / f"trial_{i:03d}.json")
        if (a["session"], a["trial"], a["label"]) != (session.meta["id"], i, label):
            raise ValueError("无量空处的批次或动作与记录不一致")
        trials.append(a)
    return trials


def calibration(trials):
    """Only a known physical right palm may establish the model's handedness tag."""
    result = dict(ready=False, right_tag=None, mirrored=True, note="等待右手张掌校准")
    if not trials:
        return result
    a = trials[0]
    if a["label"] != CAL or a["interrupted"]:
        raise ValueError("需要从右手张掌开始校准")
    tags = Counter()
    for row in a["rows"]:
        if row["count"] == 1 and row["side"] in ("Left", "Right"):
            pose = blue.measure(row["points"], a["width"], a["height"])
            # The input to our detector is already mirrored. This sign is
            # checked ONLY on the calibration palm, never on the seal itself.
            if pose and pose.opened and pose.normal_z >= .55:
                tags[row["side"]] += 1
    n = len(a["rows"])
    if sum(tags.values()) < max(8, .6*n):
        result.update(note="右手张掌有效帧不足。请让掌心朝屏幕，腕部和五指都入镜。")
        return result
    tag, count = tags.most_common(1)[0]
    if count < .8*sum(tags.values()):
        result.update(note="右手标签不稳定。请只让右手入镜，保持张掌。")
        return result
    result.update(ready=True, right_tag=tag, note=f"右手校准通过，模型标签 {tag}（{count}/{n} 帧）")
    return result


class Live:
    def __init__(self, w, h, label, config, *, second=False):
        self.width, self.height = w, h
        self.config = config
        self._cal_rows = []
        if label != CAL and not config["ready"]:
            raise ValueError("需要先校准右手")
        rule = void2 if second else void
        self.tracker = None if label == CAL else rule.Tracker(w, h, right_tag=config["right_tag"])

    def annotate(self, row):
        if self.tracker is None:
            self._cal_rows.append(row)
            row.update(signal="cal", crossed=None, held=0., event=None, fired=False)
        else:
            row.update(self.tracker.push(row))
        return row

    def frame(self, t, hands):
        return self.annotate(observation(t, hands))

    def result(self):
        if self.tracker is None:
            check = calibration([dict(label=CAL, interrupted=False, width=self.width,
                                      height=self.height, rows=self._cal_rows)])
            return dict(fired=False, time=None, start=None, calibration=check, check=check)
        return dict(calibration=self.config, **self.tracker.result())


def status(row):
    if row["signal"] == "cal":
        return "校准中" if row["count"] == 1 else "仅右手入镜"
    if row["fired"]:
        return "已触发"
    if row["held"] or row["signal"] == "strong":
        return f"结印 {min(99, int(100*row['held']/void.HOLD_S))}%"
    return {"side": "手别不符", "missing": "等待入镜", "multi": "检测到多手",
            "invalid": "关键点不全"}.get(row["signal"], "等待结印")


def diagnose(session, rows, w, h, cue, live_result, interrupted):
    is_cal = session.label == CAL
    if cue is not None and (is_cal or not 0 < cue < TURN_LENGTH):
        raise ValueError("提示时刻与窗口不符")
    if any(b["t"] <= a["t"] for a,b in zip(rows,rows[1:])):
        raise ValueError("帧时间必须严格递增")
    config = calibration(records(session, 1))
    second = session.meta["phase"] == VOID2_LAB
    replay = Live(w, h, session.label, config, second=second)
    reference = void.Tracker(w, h, right_tag=config["right_tag"]) if second and not is_cal else None
    other = None if is_cal else blue2.Tracker(w, h, right_tag=config["right_tag"],
                                             mirrored=config["mirrored"])
    blue_time = None
    match = True
    for r in rows:
        # Replay only the measured landmarks, excluding all live decisions.
        clean = {key: r[key] for key in ("count", "points", "side", "t")}
        if reference:
            reference.push(clean)
        match &= replay.annotate(clean) == r
        if other and other.push(r).event == "cast":
            blue_time = r["t"]
    outcome = replay.result()
    if is_cal and (interrupted or not outcome["check"]["ready"]):
        raise ValueError("右手校准未通过，请重新校准")
    if live_result is None or live_result["calibration"] != outcome["calibration"]:
        raise ValueError("缺少实时结果或校准与本批次不一致")
    quality = dict(frames=len(rows), live_match=match and outcome == live_result,
                   blue_time=blue_time, **live_result)
    if not quality["live_match"]:
        quality["replay"] = outcome
    if reference:
        quality["reference"] = reference.result()
    return quality
