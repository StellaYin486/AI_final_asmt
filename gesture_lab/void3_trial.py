"""A silent, standalone test of two ways to form the same sustained seal."""
from . import void3
from .protocol import TURN_CUE, TURN_LENGTH
from .session import observation
from .void_trial import CAL, CAL_SECONDS, Live as EarlierLive, calibration, records

CASTS = ("hold_cross", "hold_pair")
CANCELS = ("cancel_cross", "cancel_pair")
TRIALS = (
    CAL, "hold_cross", "hold_pair", "test_index", "cancel_pair",
    "hold_cross", "test_v", "hold_pair", "test_front", "cancel_cross",
    "test_left", "hold_cross", "hold_pair",
)
TITLES = {
    CAL: "校准 · 右手张掌", "hold_cross": "右手 · 交叉保持", "hold_pair": "右手 · 并指保持",
    "cancel_cross": "取消 · 交叉后松手", "cancel_pair": "取消 · 并指后松手",
    "test_index": "对照 · 只竖食指", "test_v": "对照 · 剪刀手",
    "test_front": "对照 · 正面并指", "test_left": "对照 · 左手结印",
}
ACTIONS = {
    "hold_cross": "右手侧掌，双指交叉保持", "hold_pair": "右手侧掌，双指并拢保持",
    "cancel_cross": "侧掌双指交叉，等解除提示", "cancel_pair": "侧掌双指并拢，等解除提示",
    "test_index": "右手侧掌，只竖食指", "test_v": "右手做剪刀手，保持",
    "test_front": "右手掌心朝屏幕，双指并拢", "test_left": "只用左手侧掌结印，保持",
}


def instruction(label, elapsed):
    if label == CAL:
        return "右手张掌，掌心朝屏幕"
    if elapsed < TURN_CUE:
        return "左手放在键盘位置" if label == "test_left" else "右手留在鼠标位置"
    return ACTIONS[label]


def preview(label):
    if label == CAL:
        return "只让右手入镜，张开五指，手腕和指尖完整入镜。保持到结束。"
    if label in CASTS + CANCELS:
        form = "交叉" if label.endswith("cross") else "并拢"
        action = "绿字提示解除时立刻张开五指。" if label in CANCELS else "锁定后保持到释放。"
        return f"右手掌心朝侧面，食指和中指{form}，其余手指收拢。" + action
    return "绿字后" + ACTIONS[label] + "。全程保持到结束。"


def settings():
    return dict(rule=void3.VERSION, hold_s=void3.LOCK_S, voice_s=void3.VOICE_S,
                grace_s=void3.GRACE_S, release_s=void3.RELEASE_S, side_z=void3.SIDE_Z,
                pair_gap=void3.PAIR_GAP, pair_depth=void3.PAIR_DEPTH,
                outer_ratio=void3.OUTER_RATIO, cal_s=CAL_SECONDS, window_s=TURN_LENGTH,
                cue_s=TURN_CUE, cue_policy="start_at_green", live_feedback=True,
                release="side_pair_or_cross_sustained", fingers=[8,12], mirrored=True)


class Live:
    """Before the simulated key press, measure prepositioning only.

    The recognition clock starts on the first captured frame at or after
    the actual cue. Every non-calibration action uses the same recognizer.
    """
    def __init__(self, w, h, label, config):
        self.width, self.height, self.config = w, h, config
        self.cue = self._pre_match = None
        self._cal = EarlierLive(w, h, CAL, config) if label == CAL else None
        self.tracker = None
        if not self._cal:
            if not config["ready"]:
                raise ValueError("需要先校准右手")
            self.tracker = void3.Tracker(w, h, right_tag=config["right_tag"])

    def annotate(self, row):
        if self._cal:
            self._cal.annotate(row)
            row.update(state="cal", reason=None, remaining=None)
        elif self.cue is None or row["t"] < self.cue:
            p = void3.observe(row, self.width, self.height, self.config["right_tag"])
            if p.signal == "match":
                self._pre_match = row["t"]
            row.update(signal="idle", state="ready", event=None, reason=None,
                       held=0., remaining=None, fired=False)
        else:
            row.update(self.tracker.push(row))
        return row

    def frame(self, t, hands):
        return self.annotate(observation(t, hands))

    def result(self):
        if self._cal:
            return dict(**self._cal.result(), lock=None, cancel=None, reason=None, preposed=False)
        pre = (self.cue is not None and self._pre_match is not None
               and self.cue-self._pre_match <= void3.MAX_GAP_S+void3.EPS)
        outcome = self.tracker.result()
        if self.tracker.state == "holding":
            outcome.update(reason="timeout", cancel=TURN_CUE+TURN_LENGTH)
        return dict(**outcome, calibration=self.config, preposed=pre)


def status(row):
    if row["state"] == "cal":
        return "校准中" if row["count"] == 1 else "仅右手入镜"
    if row["state"] == "holding":
        if row["signal"] != "match":
            return "确认手势中"
        if row["remaining"] < .05:
            return "即将释放"
        return f"锁定 · 余 {row['remaining']:.1f} 秒"
    if row["state"] == "waiting":
        if row["signal"] == "match":
            return f"结印 {min(99, int(100*row['held']/void3.LOCK_S))}%"
        return {"missing":"等待入镜", "side":"手别不符", "multi":"检测到多手",
                "invalid":"关键点不全"}.get(row["signal"], "等待结印")
    return {"ready":"等待绿字", "cast":"已释放", "cancelled":"已取消"}[row["state"]]


def diagnose(session, rows, w, h, cue, live_result, interrupted):
    cal = session.label == CAL
    if cue is not None and (cal or not 0 < cue < TURN_CUE + TURN_LENGTH):
        raise ValueError("提示时刻不符合本轮设置")
    if any(b["t"] <= a["t"] for a,b in zip(rows, rows[1:])):
        raise ValueError("帧时间必须严格递增")
    replay = Live(w,h,session.label,calibration(records(session,1)))
    replay.cue = cue
    match = True
    for row in rows:
        clean = {key:row[key] for key in ("count","points","side","t")}
        match &= replay.annotate(clean) == row
    result = replay.result()
    if cal and (interrupted or not result["check"]["ready"]):
        raise ValueError("右手校准未通过")
    if live_result is None or live_result["calibration"] != result["calibration"]:
        raise ValueError("缺少实时结果或校准与当前批次不符")
    quality = dict(frames=len(rows), live_match=match and live_result == result, **live_result)
    if not quality["live_match"]:
        quality["replay"] = result
    if interrupted and quality["reason"] == "timeout":
        quality.update(reason=None, cancel=None)
    return quality
