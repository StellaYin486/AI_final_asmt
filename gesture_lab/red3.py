"""Causal, single-window left-hand charge and wrist release for Red, version 3."""
from dataclasses import dataclass
from math import dist, hypot

import numpy as np

from . import red, red2
from .protocol import TURN_LENGTH

VERSION = "wrist-side-v3"
MAX_DT = red.MAX_DT


@dataclass(frozen=True)
class Tolerance:
    """Ratios are dimensionless. Width, depth and lead use the palm scale."""
    narrow: float = .40
    max_width: float = .55
    min_depth: float = .12
    min_depth_ratio: float = .80
    index_lead: float = .50
    compact_radius: float = .75
    invalid_s: float = .16
    tip_ratio: float = .60
    palm_ratio: float = .65
    min_tilt: float = .50
    min_tilt_change: float = .25
    straight: float = .75
    marginal: float = .05
    confirm_s: float = .075


DEFAULT = Tolerance()


def shape(points, width, height, limits=DEFAULT):
    """Measure width across the hand, ignoring offsets along its long axis."""
    m = red2.shape(points, width, height)
    if m is None:
        return None
    p = np.asarray(points, dtype=float)
    v = (p-p[0]) * [width, height, width] / m["scale"]
    a, b = v[5], v[17]
    axis = (a+b)*.5
    span = b-a
    across = abs(a[0]*b[1] - a[1]*b[0]) / max(1e-6, hypot(*axis[:2]))
    depth = -span[2]
    side = (depth >= limits.min_depth and across <= limits.max_width
            and (across <= limits.narrow or depth > limits.min_depth_ratio * across))
    norm = np.linalg.norm
    digit = v[8]-a
    raised = (m["straight"] >= .90 and -digit[1] >= .72*norm(digit)
              and m["palm_up"] >= .45 and norm(v[8, :2]) >= 1.30)
    thumb_out = (norm(v[10:]-v[4], axis=1).min() > .70 and
                 (norm(v[4]-v[2]) > .56 or np.dot(v[4]-a, span) < -.20*norm(span)))
    # A visibly leading index with a tight cluster of other tips is also
    # credible when one of the curled fingers is poorly reconstructed.
    others = v[[12, 16, 20]]
    lead = others[:, 1].min()-v[8, 1]
    radius = norm(others[:, :2], axis=1).max()/max(.01, norm(v[8, :2]))
    compact = lead >= limits.index_lead and radius <= limits.compact_radius
    m.update(side=bool(side), raised=bool(raised), thumb_out=bool(thumb_out),
             compact=bool(compact), lead=lead, width=across, depth=depth,
             charge=bool(side and raised and not thumb_out and (m["folded"] or compact)))
    return m


class Tracker(red2.Tracker):
    """Reuse the 250 ms / 75% stable charge and the original continuity checks."""
    version = VERSION

    def __init__(self, width, height, limits=DEFAULT):
        super().__init__(width, height)
        self.limits = limits

    @property
    def release_onset(self):
        """First strong endpoint in the sequence that actually fired."""
        return self._candidate[0] if self.fired else None

    @property
    def charging(self):
        """Only indicate a pending lock while the current sample supports it."""
        return bool(not self.locked and not self.fired and self._history
                    and self._history[-1][1] and self._history[-1][1]["charge"])

    def _measure(self, points):
        return shape(points, self.width, self.height, self.limits)

    def _release(self, t, now):
        b, cfg = self._base, self.limits
        if (dist(now["wrist"], b["wrist"]) > .85 * b["scale"]
                or not .55 <= now["scale"]/b["scale"] <= 1.65):
            self._reset(t, "drift")
            return
        tip = now["tip2d"]/b["tip2d"]
        palm = now["palm2d"]/b["palm2d"]
        tilt = now["palm_forward"]
        change = tilt - b["palm_forward"]
        onset = palm <= .93 or change >= .06
        turning = tilt >= cfg.min_tilt and change >= cfg.min_tilt_change
        plausible = (now["folded"] or now["compact"] or
                     (onset and now["straight"] >= .90 and now["lead"] >= cfg.index_lead))
        # Before a tilt, discard a sustained change to a different upright
        # sign. Do not impose the starting orientation at the end of a turn.
        changed = (now["raised"] and tip > .85 and palm > .85 and
                   (now["width"] > cfg.max_width+.05 or now["depth"] < 0 or now["thumb_out"]))
        if changed or now["straight"] < .70 or (not turning and not plausible):
            if self._invalid_since is None:
                self._invalid_since = t
            if t-self._invalid_since >= cfg.invalid_s-red.EPS:
                self._reset(t, "pose" if changed else "shape")
                return
        else:
            self._invalid_since = None

        # Margin cannot start or finish a release. Allow just one marginal
        # observation between strong ones. Missing data breaks confirmation.
        slack = max(tip-cfg.tip_ratio, palm-cfg.palm_ratio, cfg.min_tilt-tilt,
                    cfg.min_tilt_change-change, cfg.straight-now["straight"])
        if slack > cfg.marginal+red.EPS:
            self._candidate = None
            return
        if slack > red.EPS:
            if self._candidate is not None:
                start, strong, used = self._candidate
                self._candidate = None if used else (start, strong, True)
            return
        self.end_frames += 1
        start, strong, used = self._candidate or (t, 0, False)
        strong += 1
        self._candidate = (start, strong, used)
        if strong >= 3 and t-start >= cfg.confirm_s-red.EPS:
            self._fire = t
            self._events.append(dict(kind="fire", t=t, reason="side_point"))


def replay(rows, width, height, limits=DEFAULT):
    tracker = Tracker(width, height, limits)
    for row in rows:
        tracker.push(row)
        if tracker.fired or row["t"] >= TURN_LENGTH:
            break
    return tracker.result()
