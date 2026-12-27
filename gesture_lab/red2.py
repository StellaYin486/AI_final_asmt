"""Red 2. Mirrored left hand, little-finger edge toward the screen.

Each tracker sees one window. Estimated depth gives direction, while the two
2-D distances are relative to this player's own stable starting pose.
"""
from math import dist
import numpy as np

from . import red
from .protocol import TURN_LENGTH

VERSION = "wrist-side-v2"
MAX_DT = red.MAX_DT
CONFIRM = .075
BASES = [5, 9, 13, 17]


def shape(points, width, height):
    if points is None:
        return None
    p = np.asarray(points, dtype=float)
    if p.shape != (21, 3) or not np.isfinite(p).all():
        return None
    # A small overshoot of the estimated wrist is common along the lower
    # edge. Keep actual relative coordinates; never clamp individual joints.
    over = max(0., p[0, 1] - 1.)
    if over and (over > .030001 or (p[BASES, :2] < 0).any() or (p[BASES, :2] > 1).any()):
        return None
    m = red.shape(p - [0, over, 0], width, height)
    if m is None:
        return None
    m["wrist"] = p[0, :2] * [width, height]
    q = (p - p[0]) * [width, height, width]
    norm = np.linalg.norm
    scale = m["scale"]
    cross = (q[17] - q[5]) / scale
    # A horizontal flip changes x, not the near/far ordering along z.
    # Demand both a narrow projected palm and the correct signed depth.
    depth = -cross[2]
    spread = norm(cross[:2])
    side = depth >= .12 and spread <= .55 and (spread <= .40 or depth > .8 * spread)
    digit = q[8] - q[5]
    tip = norm(q[8, :2])
    palm = norm(q[BASES, :2].mean(axis=0))
    # The thumb may be hidden behind the other fingers. A clear extended
    # thumb can veto a lock, but exact thumb contact is not required.
    thumb_out = (norm(q[4] - q[2]) > .56 * scale and
                 norm(q[10:] - q[4], axis=1).min() > .70 * scale)
    raised = (m["straight"] >= .90 and -digit[1] >= .72 * norm(digit)
              and m["palm_up"] >= .45 and tip >= 1.30 * scale)
    m.update(side=bool(side), edge=bool(over), tip2d=tip, palm2d=palm,
             charge=bool(side and raised and m["folded"] and not thumb_out))
    return m


class Tracker(red.Tracker):
    """Side-on lock, motion toward the lens and one confirmed release."""

    version = VERSION
    baseline_keys = ("wrist", "scale", "palm_forward", "palm2d", "tip2d")

    def _measure(self, points):
        return shape(points, self.width, self.height)

    def _release(self, t, now):
        b = self._base
        if (dist(now["wrist"], b["wrist"]) > .85 * b["scale"]
                or not .55 <= now["scale"] / b["scale"] <= 1.65):
            self._reset(t, "drift")
            return
        tilted = (now["palm_forward"] >= .50
                  and now["palm_forward"] - b["palm_forward"] >= .25)
        # As the palm turns, the estimates for the three folded fingers
        # become unreliable. Still reject obvious index curls.
        if now["straight"] < .70 or (not tilted and not now["folded"]):
            if self._invalid_since is None:
                self._invalid_since = t
            elif t - self._invalid_since >= .12:
                self._reset(t, "shape")
                return
        else:
            self._invalid_since = None
        if (not tilted or now["straight"] < .75
                or now["palm2d"] > .65 * b["palm2d"]
                or now["tip2d"] > .60 * b["tip2d"]):
            self._candidate = None
            return
        self.end_frames += 1
        if self._candidate is None:
            self._candidate = t
        elif t - self._candidate >= CONFIRM - red.EPS:
            self._fire = t
            self._events.append(dict(kind="fire", t=t, reason="side_point"))


def replay(rows, width, height):
    tracker = Tracker(width, height)
    for row in rows:
        tracker.push(row)
        if tracker.fired or row["t"] >= TURN_LENGTH:
            break
    return tracker.result()
