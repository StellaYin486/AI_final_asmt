"""Single-action wrist gesture, on mirrored left-hand landmark streams.

The detector's relative z is an estimate. Require matching projected changes
in the palm and index as well as signed depth, never disappearance alone.
"""
from collections import deque
from math import dist, isfinite
import numpy as np

from .protocol import TURN_LENGTH

VERSION = "wrist-v1"
HOLD, CONFIRM, MAX_DT = .25, .045, .100
EPS = .000001


def shape(points, width, height):
    """Per-frame evidence, independent of trial labels and detector handedness."""
    if points is None:
        return None
    p = np.asarray(points, dtype=float)
    if p.shape != (21, 3) or not np.isfinite(p).all():
        return None
    if (p[0, :2] < 0).any() or (p[0, :2] > 1).any():
        return None
    p = p * [width, height, width]
    wrist = p[0, :2].copy()
    p -= p[0].copy()
    norm = np.linalg.norm
    across = p[17] - p[5]
    scale = max(norm(p[9]), norm(across))
    if scale < 20 or norm(across) < .22 * scale:
        return None
    p /= scale
    fingers = p[5:].reshape(4, 4, 3)
    paths = norm(np.diff(fingers, axis=1), axis=2).sum(axis=1)
    distances = norm(fingers[:, -1] - fingers[:, 0], axis=1)
    palm = p[[5, 9, 13, 17]].mean(axis=0)
    if min(paths) < .15 or distances[0] < .08 or norm(palm) < .25:
        return None
    straight = distances / paths
    index = (p[8] - p[5]) / distances[0]
    # A compact fist can hide its fingertips. Either a curved path or a
    # fingertip close to the wrist is acceptable for the other three fingers.
    folded = bool(np.all((straight[1:] < .86) | (norm(p[[12,16,20]], axis=1) < 1.25)))
    # A proximity proxy only: monocular landmarks cannot prove contact.
    thumb = (norm(p[10:] - p[4], axis=1).min() <= .53 and
             np.dot(p[4]-p[5], across / norm(across)) >= -.16)
    back = p[5, 0]*p[17, 1] - p[5, 1]*p[17, 0]
    charge = (folded and thumb and back > .12 and straight[0] >= .92
              and -index[1] >= .78 and -palm[1] >= .48 and norm(p[8]) >= 1.42)
    return dict(charge=bool(charge), wrist=wrist, scale=scale, palm=palm,
                forward=-index[2], projected=norm(index[:2]),
                palm_up=-palm[1], palm_forward=-palm[2]/norm(palm),
                straight=straight[0], folded=folded)


def endpoint(base, now):
    """Require a forward pointing finger AND a palm that tilted with it."""
    return (now["straight"] >= .87 and now["folded"]
            and now["forward"] >= .80 and now["forward"] - base["forward"] >= .25
            and now["projected"] <= .50 * base["projected"]
            and now["palm_forward"] >= .43
            and now["palm_forward"] - base["palm_forward"] >= .16
            and now["palm_up"] <= .69 * base["palm_up"])


class Tracker:
    """A fresh instance per 4-second window. All thresholds provisional."""

    version = VERSION
    window_s = TURN_LENGTH
    baseline_keys = ("wrist", "scale", "forward", "projected", "palm_up", "palm_forward")

    def _measure(self, points):
        return shape(points, self.width, self.height)

    def __init__(self, width, height):
        self.width, self.height = width, height
        self._history = deque()
        self._last = self._last_t = self._valid_t = None
        self._base = self._candidate = self._invalid_since = None
        self._first_arm = self._fire = None
        self._missing = self.end_frames = 0
        self._events = []

    @property
    def fired(self):
        return self._fire is not None

    @property
    def locked(self):
        return self._base is not None and not self.fired

    def result(self):
        return dict(version=self.version, armed=self._first_arm is not None,
                    armed_at=self._first_arm, fired=self.fired, fired_at=self._fire,
                    locked=self.locked, events=[dict(e) for e in self._events],
                    resets=sum(e["kind"]=="reset" for e in self._events),
                    end_frames=self.end_frames)

    def _reset(self, t, reason):
        if self.locked:
            self._events.append(dict(kind="reset", t=t, reason=reason))
        self._history.clear()
        self._base = self._candidate = self._invalid_since = None

    def _charge(self, t, now):
        history = self._history
        history.append((t, now))
        while len(history) > 1 and t - history[1][0] >= HOLD - EPS:
            history.popleft()
        if not now["charge"] or len(history) < 4 or t-history[0][0] < HOLD-EPS:
            return
        valid = [v for _, v in history if v is not None and v["charge"]]
        if len(valid) < .75 * len(history):
            return
        base = {k: np.median([v[k] for v in valid], axis=0) for k in self.baseline_keys}
        if max(dist(v["wrist"], base["wrist"]) for _, v in history if v is not None) > .35 * base["scale"]:
            return
        self._base = base
        if self._first_arm is None:
            self._first_arm = t
        self._events.append(dict(kind="arm", t=t, reason="stable"))
        history.clear()

    def _release(self, t, now):
        base = self._base
        if (dist(now["wrist"], base["wrist"]) > .85 * base["scale"]
                or not .55 <= now["scale"]/base["scale"] <= 1.65):
            self._reset(t, "drift")
            return
        if now["straight"] < .82 or not now["folded"]:
            if self._invalid_since is None:
                self._invalid_since = t
            elif t - self._invalid_since >= .12:
                self._reset(t, "shape")
                return
        else:
            self._invalid_since = None
        if not endpoint(base, now):
            self._candidate = None
            return
        self.end_frames += 1
        if self._candidate is None:
            self._candidate = t
        elif t - self._candidate >= CONFIRM - EPS:
            self._fire = t
            self._events.append(dict(kind="fire", t=t, reason="point"))

    def push(self, row):
        if self.fired:
            return
        t = float(row["t"])
        if not isfinite(t) or t < 0 or (self._last_t is not None and t <= self._last_t):
            raise ValueError("帧时间须为非负数且严格递增")
        self._last_t = t
        if t >= self.window_s:
            self._reset(t, "timeout")
            return
        count = row["count"]
        now = self._measure(row["points"]) if count == 1 else None
        if self._last is not None and t - self._valid_t > MAX_DT + EPS:
            self._reset(t, "gap")
            self._last = None
        if now is None:
            self._candidate = None
            self._missing += 1
            if count > 1 or self._missing > 1:
                self._reset(t, "multi" if count > 1 else "gap")
            elif self._history:
                # Keep a tolerated dropout in the 75% charge denominator.
                self._history.append((t, None))
            return
        if self._last is not None:
            last = self._last
            limit = .35 if self._missing else .60
            scale = min(now["scale"], last["scale"])
            if (dist(now["wrist"], last["wrist"]) > limit * scale
                    or dist(now["palm"], last["palm"]) > .90
                    or max(now["scale"], last["scale"]) > 1.55 * scale):
                self._reset(t, "jump")
        self._last, self._valid_t, self._missing = now, t, 0
        if self.locked:
            self._release(t, now)
        else:
            self._charge(t, now)


def replay(rows, width, height):
    tracker = Tracker(width, height)
    for row in rows:
        tracker.push(row)
        if tracker.fired or row["t"] >= TURN_LENGTH:
            break
    return tracker.result()
