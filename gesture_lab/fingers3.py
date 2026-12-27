"""Causal, one-window implementation of the round-two offline candidate."""
from collections import deque
import math
from statistics import median

import numpy as np

from .turn import CONFIRM, HOLD, MAX_DT, TURN_LENGTH, _continuous, shape

VERSION = "fingers-v3"


def _metrics(points, width, height):
    """Allow curled index and middle fingers when side-on depth is noisy."""
    m = shape(points, width, height)
    if m is None:
        return None
    norm = np.linalg.norm
    p = np.asarray(points) * [width, height, width]
    scale = max(norm(p[17] - p[5]), norm(p[9] - p[0]))
    gaps = norm(p[[8, 12]] - p[4], axis=1) / scale
    pair = norm(p[8] - p[12]) / scale
    fingers = p[5:13].reshape(2, 4, 3)
    reach = norm(fingers[:, -1] - fingers[:, 0], axis=1)
    straight = reach / norm(np.diff(fingers, axis=1), axis=2).sum(axis=1)
    near = m["tri"] <= .56 and max(gaps) <= .70 and min(gaps) <= .60
    curled = (max(straight) <= .90 and m["outer"] >= .90 and m["tri"] <= .90
              and max(gaps) <= 1. and pair <= .5)
    m["charge"] = m["outer"] >= .83 and not m["opened"] and (near or curled)
    m["center"] = m["palm"].mean(axis=0)
    m["scale"] = scale
    return m


def _same_hand(a, b, after_gap):
    # Across a missing observation, require either agreement at the wrist
    # and all finger bases, or tighter bounds on drift and hand scale.
    if after_gap and _continuous(a, b, True):
        return True
    scale = min(a["scale"], b["scale"])
    drift = max(math.dist(a[k], b[k]) for k in ("wrist", "center"))
    return (drift <= (.40 if after_gap else .70) * scale and
            max(a["scale"], b["scale"]) <= (1.45 if after_gap else 2.) * scale)


class Tracker:
    """Use a fresh instance per trial. Only time, count and landmarks are read."""

    window_s = TURN_LENGTH

    @property
    def release_onset(self):
        """First frame of the confirmed sequence, excluding abandoned attempts."""
        return self._candidate if self.fired else None

    def __init__(self, width, height):
        self.width, self.height = width, height
        self._history = deque()
        self._base = self._last = self._last_valid_t = None
        self._candidate = self._last_motion = self._last_t = None
        self._missing = 0
        self._events = []
        self._reasons = {}
        self._first_arm = self._first_candidate = self._fire = None

    @property
    def locked(self):
        """Current lock after processing the last frame in this window."""
        return self._base is not None and not self.fired

    @property
    def fired(self):
        return self._fire is not None

    def result(self):
        """JSON-ready snapshot. Historical timestamps survive a lost lock."""
        return {
            "version": VERSION,
            "locked": self.locked,
            "armed": self._first_arm is not None,
            "armed_at": self._first_arm,
            "fired": self.fired,
            "fired_at": self._fire,
            "first_candidate": self._first_candidate,
            "resets": sum(self._reasons.values()),
            "reset_reasons": self._reasons.copy(),
            "events": [item.copy() for item in self._events],
        }

    def _reset(self, t, reason):
        self._history.clear()
        if self.locked:
            self._events.append({"t": t, "kind": "reset"})
            self._reasons[reason] = self._reasons.get(reason, 0) + 1
        self._base = self._candidate = self._last_motion = None

    def _charge(self, t, now):
        history = self._history
        history.append((t, now))
        while len(history) > 3 and t - history[1][0] >= HOLD:
            history.popleft()
        if len(history) < 4 or t - history[0][0] < HOLD - 1e-8 or not now["charge"]:
            return
        group = [m for _, m in history if m["charge"]]
        if len(group) < .75 * len(history):
            return
        mid = np.median([m["wrist"] for m in group], axis=0)
        drift = max(math.dist(m["wrist"], mid) for _, m in history)
        if drift > .35 * median(m["span"] for m in group):
            return
        self._base = {k: np.median([m[k] for m in group], axis=0)
                      for k in ("wrist", "span", "separation", "inner", "fingers")}
        history.clear()
        if self._first_arm is None:
            self._first_arm = t
        self._events.append({"t": t, "kind": "arm"})

    def _separated(self, t, now, delta):
        return delta >= .12

    def _release(self, t, now):
        base = self._base
        if math.dist(now["wrist"], base["wrist"]) > .8 * base["span"]:
            self._reset(t, "drift")
            return
        motion = np.min(np.linalg.norm(now["fingers"] - base["fingers"], axis=1))
        extension = now["inner"] - base["inner"]
        separated = now["separation"] - base["separation"]
        moved = motion >= .20 or extension >= .16
        if moved:
            self._last_motion = t
        directed = (now["toward"] >= .42 or (now["toward"] >= .20 and extension >= .16)
                    or (now["toward"] >= .25 and now["inner"] >= .97 and separated >= .25))
        # Evaluate on every tracked frame, including the approach to the camera.
        spread = self._separated(t, now, separated)
        if not (moved and directed and now["opened"] and spread):
            self._candidate = None
        elif self._candidate is None:
            self._candidate = t
            if self._first_candidate is None:
                self._first_candidate = t
        elif t - self._candidate >= CONFIRM:
            self._fire = t
            self._events.append({"t": t, "kind": "fire"})

    def _observe(self, row):
        if row["count"] == 1:
            return _metrics(row["points"], self.width, self.height)
        return None

    def push(self, row):
        """Consume one observation. The first confirmed release ends scoring."""
        if self.fired:
            return
        t = float(row["t"])
        if not math.isfinite(t) or t < 0 or (self._last_t is not None and t <= self._last_t):
            raise ValueError("Frame time must be finite, nonnegative and increasing")
        self._last_t = t
        if t >= self.window_s:
            return
        count = row["count"]
        now = self._observe(row)
        if now is None:
            self._missing += 1
            self._candidate = None  # missed frames never confirm a release
            recent_motion = self._last_motion is not None and t - self._last_motion <= MAX_DT
            if self._missing > 1 or (count > 1 and not recent_motion):
                self._reset(t, "multi" if count > 1 else "gap")
            return
        if self._last is not None and (
            t - self._last_valid_t > MAX_DT + 1e-8
            or not _same_hand(self._last, now, self._missing > 0)
        ):
            self._reset(t, "jump")
        self._last, self._last_valid_t, self._missing = now, t, 0
        if self.locked:
            self._release(t, now)
        else:
            self._charge(t, now)


def replay(rows, width, height):
    """Replay any prefix, using the same state updates as the live tracker."""
    tracker = Tracker(width, height)
    for row in rows:
        tracker.push(row)
        if tracker.fired or row["t"] >= TURN_LENGTH:
            break
    return tracker.result()
