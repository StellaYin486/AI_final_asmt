"""A side-on two-finger seal. Emit one lock, then one cancel or cast.

The local trial uses VOICE_S as a silent stand-in for a future playback cue.
All timestamps are monotonic capture seconds, independent of world speed.
"""
from dataclasses import dataclass
from math import dist, isfinite

import numpy as np

from .features import measure
from .void import EPS, MIN_STRONG, MAX_GAP_S, HOLD_S as LOCK_S

VERSION = "void-right-pair-sustain-v3"
VOICE_S = 1.0
RELEASE_S = .10
GRACE_S = .20
SIDE_Z = .78
PAIR_GAP = .28
PAIR_DEPTH = .32
OUTER_RATIO = .82


@dataclass(frozen=True)
class Pose:
    signal: str
    wrist: tuple | None = None
    scale: float | None = None


def observe(row, width, height, right_tag, *, refine=None):
    if row["count"] > 1:
        return Pose("multi")
    if row["count"] != 1 or row.get("points") is None:
        return Pose("missing")
    if row.get("side") != right_tag:
        return Pose("side")
    try:
        f = measure(row["points"], width, height)
    except (ValueError, TypeError):
        return Pose("invalid")
    p = np.asarray(row["points"], dtype=float)
    visible = p[[5, 8, 9, 12, 13, 17], :2]
    span = f["span"]
    if (span < 20 or np.any((visible < 0) | (visible > 1)) or
            not (-.03 <= p[0, 0] <= 1.03 and -.03 <= p[0, 1] <= 1.08)):
        return Pose("invalid")
    px = p * (width, height, width)
    q = (px - px[0])/span
    norm = np.linalg.norm
    normal = np.cross(q[5], q[17])
    if norm(normal) < .10:
        return Pose("invalid")
    # Palm normal is unsigned. Foreshortening alone is not proof of a seal.
    nz = abs(float(normal[2])) / norm(normal)
    gap = dist(q[8, :2], q[12, :2])
    depth = abs(q[8, 2]-q[12, 2])
    i, m, r, s = norm(q[[8, 12, 16, 20]], axis=1)
    outer = max(f["ring_angle"], f["pinky_angle"])
    pair = (f["index_angle"] >= 140 and f["middle_angle"] >= 125
            and min(i, m) >= 1.27 and outer <= 135
            and max(r, s) <= OUTER_RATIO * min(i, m))
    if pair and nz <= SIDE_Z and gap <= PAIR_GAP and depth <= PAIR_DEPTH:
        signal = "match"
    elif (min(f["ring_angle"], f["pinky_angle"]) >= 150
          or max(i, m) < 1.27
          or (pair and gap > .42)
          or (f["middle_angle"] < 120 and dist(q[6, :2], q[10, :2]) > .30)):
        # Open palm, closed fist, separated V or clear single finger.
        signal = "released"
    else:
        # An occluded fingertip is inconclusive, never permission to fire.
        signal = "weak"
    if refine is not None and signal != "match":
        signal = refine(signal, q, f, nz, gap, depth, pair)
    return Pose(signal, tuple(px[0, :2].tolist()), span)


class Tracker:
    """One active request. No cue, label, or trial number enters the decision."""

    def __init__(self, width, height, *, right_tag, voice_s=VOICE_S):
        if right_tag not in ("Left", "Right") or not isfinite(voice_s) or voice_s <= 0:
            raise ValueError("请校准右手并设置正的保持时长")
        self.width, self.height = width, height
        self.right_tag, self.voice_s = right_tag, voice_s
        self.lock = self.time = self.cancel = self.reason = None
        self._last_t = self._released = self._previous = None
        self._clear()

    def _clear(self):
        self._start = self._good = self._pose = None
        self._votes = self._total = 0

    @property
    def state(self):
        if self.time is not None:
            return "cast"
        if self.cancel is not None:
            return "cancelled"
        return "holding" if self.lock is not None else "waiting"

    def _stop(self, t, reason):
        self.cancel, self.reason = t, reason
        return "cancel"

    def _step(self, t, p):
        if self.state in ("cast", "cancelled"):
            return None
        jump = False
        if p.wrist is not None and self._pose is not None:
            old = self._pose
            unit = min(old.scale, p.scale)
            jump = (dist(p.wrist, old.wrist) > .70*unit or max(old.scale, p.scale) > 1.6*unit)
        if self.lock is None:
            if jump or (self._good is not None and t-self._good > MAX_GAP_S+EPS):
                self._clear()
            if p.signal == "match":
                if self._start is None:
                    self._start = t
                self._good, self._pose = t, p
                self._votes += 1
                self._total += 1
                if (t-self._start >= LOCK_S-EPS and self._votes >= MIN_STRONG
                        and self._votes >= .70*self._total):
                    self.lock = t
                    return "lock"
            elif p.signal == "weak" and self._start is not None:
                self._total += 1
            else:
                self._clear()
            return None

        # Confirmation and voice timing are separate. An ambiguous frame
        # cannot finish a cast even when the scheduled sound would have ended.
        if t-self._last_t > GRACE_S+EPS:
            return self._stop(t, "lost")
        if p.signal == "released":
            if self._released is None:
                self._released = t
            if t-self._released >= RELEASE_S-EPS:
                return self._stop(t, "released")
        else:
            self._released = None
        if jump and p.signal == "match":
            return self._stop(t, "switched")
        if t-self._good > GRACE_S+EPS:
            return self._stop(t, "lost")
        self._total += 1
        if p.signal == "match":
            self._good, self._pose = t, p
            self._votes += 1
            if t-self.lock >= self.voice_s-EPS:
                if self._votes < .70*self._total:
                    return self._stop(t, "lost")
                if self._previous == "match" and t-self._last_t <= MAX_GAP_S+EPS:
                    self.time = t
                    return "cast"
        return None

    def _observe(self, row):
        return observe(row, self.width, self.height, self.right_tag)

    def push(self, row):
        t = float(row["t"])
        if not isfinite(t) or t < 0 or (self._last_t is not None and t <= self._last_t):
            raise ValueError("帧时间必须非负且严格递增")
        p = self._observe(row)
        event = self._step(t, p)
        self._last_t, self._previous = t, p.signal
        held = 0. if self._start is None else self._good-self._start
        remaining = None if self.lock is None else round(max(0., self.voice_s-(t-self.lock)), 6)
        return dict(signal=p.signal, event=event, state=self.state, held=round(held, 6),
                    remaining=remaining, fired=self.time is not None, reason=self.reason)

    def result(self):
        return dict(fired=self.time is not None, lock=self.lock, time=self.time,
                    cancel=self.cancel, reason=self.reason)
