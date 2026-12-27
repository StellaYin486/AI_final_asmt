"""Single-request right-hand crossed finger detector, independent of trial cues."""
from dataclasses import dataclass
from math import dist, isfinite

import numpy as np

from .features import measure

VERSION = "void-right-hold-v1"
HOLD_S, MAX_GAP_S, WEAK_S = .300, .100, .080
EPS = 1e-6
MIN_STRONG = 5


@dataclass(frozen=True)
class Evidence:
    signal: str
    crossed: bool | None = None
    order: float | None = None
    gap: float | None = None
    depth: float | None = None
    distal: float | None = None
    wrist: tuple[float, float] | None = None
    scale: float | None = None


def shape(points, width, height):
    """Use palm-relative geometry, without assuming a facing direction.

    Both fingers can be almost superimposed edge-on. Depth is an estimate,
    used only to veto strong separation, never to prove physical contact.
    """
    try:
        f = measure(points, width, height)
    except (ValueError, TypeError):
        return Evidence("invalid")
    p = np.asarray(points, dtype=float)
    visible = p[[5, 8, 9, 12, 13, 17], :2]
    if (np.any((visible < 0) | (visible > 1))
            or not (-.03 <= p[0, 0] <= 1.03 and -.03 <= p[0, 1] <= 1.08)):
        return Evidence("invalid")
    scale = f["span"]
    px = p * (width, height, width)
    q = (px-px[0])/scale
    axis = q[17, :2] - q[5, :2]
    breadth = np.linalg.norm(axis)
    if scale < 20 or breadth < .15:
        return Evidence("invalid")
    order = f["cross"]
    distal = float((q[11, :2]-q[7, :2]) @ (axis/breadth))
    depth = float(abs(q[8, 2]-q[12, 2]))
    gap = dist(q[8, :2], q[12, :2])
    crossed = bool(f["crossed"])
    reach = np.linalg.norm(q[[8, 12, 16, 20]], axis=1)
    if (min(f["index_angle"], f["middle_angle"]) < 135
            or max(f["ring_angle"], f["pinky_angle"]) > 135
            or min(reach[:2]) < 1.27 or max(reach[2:]) > 1.42):
        signal = "shape"
    elif depth > .22 or gap > .35:
        signal = "separate"
    elif order <= -.04:
        signal = "strong"
    elif gap <= .12 and order <= .02 and distal <= .04:
        # A simple parallel overlap can have near-zero signed distances.
        # Even when the projected segments meet, require some reversal.
        reversal = min(order, distal)
        signal = "strong" if reversal <= -.01 or (crossed and reversal < -.003) else "weak"
    elif gap <= .15 and order <= .035 and distal <= .055:
        signal = "weak"
    else:
        signal = "separate"
    return Evidence(signal, crossed, order, gap, depth, distal,
                    tuple(px[0, :2].tolist()), scale)


class Tracker:
    """One stable seal produces a single event until a new request is created."""

    def __init__(self, width, height, *, right_tag):
        if right_tag not in ("Left", "Right"):
            raise ValueError("需要先校准右手")
        self.width, self.height = width, height
        self.right_tag = right_tag
        self._last_t = self.time = self.start = None
        self._reset()

    def _reset(self):
        self._first = self._last_strong = self._previous = None
        self._strong = self._total = 0

    def _observe(self, row):
        if row["count"] > 1:
            return Evidence("multi")
        if row["count"] != 1 or row.get("points") is None:
            return Evidence("missing")
        if row.get("side") != self.right_tag:
            return Evidence("side")
        return shape(row["points"], self.width, self.height)

    def push(self, row):
        t = float(row["t"])
        if not isfinite(t) or t < 0 or (self._last_t is not None and t <= self._last_t):
            raise ValueError("帧时间必须非负且严格递增")
        e = self._observe(row)
        if self._last_t is not None and t-self._last_t > MAX_GAP_S+EPS:
            self._reset()
        self._last_t = t
        event = None
        if self.time is None:
            if self._previous and e.wrist is not None:
                p = self._previous
                unit = min(p.scale, e.scale)
                if dist(p.wrist, e.wrist) > .60*unit or max(p.scale, e.scale) > 1.5*unit:
                    self._reset()
            if e.signal == "strong":
                if (self._previous and self._previous.signal == "weak"
                        and t-self._last_strong > MAX_GAP_S+EPS):
                    self._reset()
                if self._first is None:
                    self._first = t
                self._strong += 1
                self._total += 1
                self._last_strong, self._previous = t, e
                if (t-self._first >= HOLD_S-EPS and self._strong >= MIN_STRONG
                        and self._strong >= .7*self._total):
                    self.time, self.start, event = t, self._first, "cast"
            elif (e.signal == "weak" and self._first is not None
                  and t-self._last_strong <= WEAK_S+EPS):
                self._total += 1
                self._previous = e
            else:
                self._reset()
        held = (self.time-self.start if self.time is not None else
                0. if self._first is None else self._last_strong-self._first)
        return dict(event=event, signal=e.signal, crossed=e.crossed,
                    held=round(held, 6), fired=self.time is not None,
                    **{key: round(value, 5) if value is not None else None
                       for key, value in (("order", e.order), ("gap", e.gap),
                                          ("depth", e.depth), ("distal", e.distal))})

    def result(self):
        return dict(fired=self.time is not None, start=self.start, time=self.time)
