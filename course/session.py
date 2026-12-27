"""Local course demonstration only. Cues and score sheets are downstream of recognition."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time

from ai_backend.personal_model import DIGEST, MODE
from gesture_lab import joint


@dataclass(frozen=True)
class Trial:
    title: str
    instruction: str
    expected: str | None
    check: str


# Neither the classifier nor the tracker has a reference to this list.
TRIALS = (
    Trial("空手", "手放在画面外，等 4 秒", None, "timeout"),
    Trial("左手  ·  赫", "侧掌竖食指，锁定后指向屏幕", "red", "cast"),
    Trial("左手  ·  满蓄茈", "捏合，等满蓄后张开五指", "purple", "full"),
    Trial("右手  ·  苍", "握拳再张掌，左倾、右倾、回正、握拳", "blue", "steer"),
    Trial("右手  ·  无量空处", "侧掌交叉双指，保持到领域展开", "void", "cast"),
    Trial("右手  ·  主动取消", "交叉双指，刚锁定就主动松开", None, "cancel"),
    Trial("左手  ·  速发茈", "捏合，刚锁定就张开五指", "purple", "quick"),
    Trial("右手  ·  对照", "掌心朝前、五指张开，等 4 秒", None, "other"),
    Trial("右手  ·  苍", "握拳再张掌，停住 1 秒，再握拳", "blue", "still"),
    Trial("右手  ·  无量空处", "侧掌并拢双指，保持到领域展开", "void", "cast"),
)


def silhouette(hands):
    """Only a rescaled 2D skeleton for the teaching film. No camera image or depth."""
    if len(hands) != 1:
        return None
    import numpy as np
    xy = np.asarray(hands[0][0], dtype=float)
    if xy.shape != (21,3) or not np.isfinite(xy).all():
        return None
    xy = xy[:, :2] * (16., 9.)
    xy -= xy.min(axis=0)
    side = max(xy.max(axis=0))
    if side < 1e-6:
        return None
    xy = (xy - .5*xy.max(axis=0))/side
    return np.rint(xy * 220 + 128).astype(int).tolist()


class Trace:
    """Never accepts camera pixels. Wall time aligns with the separate game recorder."""
    def __init__(self, stream, *, source, draw_hands=False, guided=False):
        self.stream = stream
        self.draw_hands = draw_hands
        self.offset = time.time() - time.monotonic()
        self.write(dict(kind="meta", version=1, source=source, model=MODE, digest=DIGEST,
                        rule=joint.VERSION, guided=guided, silhouette=draw_hands,
                        voice_s=joint.VOICE_S, expected=len(TRIALS) if guided else 0))

    def write(self, value):
        self.stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False,
                                     separators=(",",":")) + "\n")
        if value["kind"] != "frame" or value.get("event"):
            self.stream.flush()

    def __call__(self, kind, number, now, **kw):
        rec = dict(kind=kind, number=number, unix_ms=round((self.offset+now)*1000, 3))
        if kind == "frame":
            pred = kw["prediction"]
            rec.update(t=kw["t"], count=len(kw["hands"]), detect_ms=kw["detect_ms"],
                       age_ms=round((now-kw["captured"])*1000, 3),
                       prediction=asdict(pred) if pred else None, proposal=kw["proposal"],
                       event=kw["event"])
            if self.draw_hands:
                rec["xy"] = silhouette(kw["hands"])
        elif kind == "wire":
            rec.update(body=kw["body"], sequence=kw["sequence"])
        elif kind == "close":
            rec.update(reason=kw["reason"])
        else:
            raise ValueError("未知的演示事件。")
        self.write(rec)


def configure(folder, mode, manual, stack):
    if mode not in ("off","demo","guide","film","proof"):
        raise ValueError("未知的课程演示模式。")
    if mode == "off":
        return None
    if manual == (mode == "proof"):
        raise ValueError("自动输入与真人演示不能混用。")
    f = stack.enter_context((Path(folder)/"course.jsonl").open("x", encoding="utf-8"))
    return Trace(f, source="camera" if manual else "training-replay",
                 draw_hands=mode in ("film","proof"), guided=mode in ("guide","film"))
