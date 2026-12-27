"""Continue an already locked Purple opening through a handedness error.

The joint tracker verifies the calibrated left hand before lock. Only a motion
started on that hand may continue on the other tag. The original finger rule
still owns charge, release, timing and all missing-frame resets.
"""
from collections import deque
from math import dist

import numpy as np

from . import fingers3
from .turn import CONFIRM


# A conflict cannot keep a lock alive indefinitely or extend the charge timer.
MAX_CONFLICT_S = 1.50
MOTION_WINDOW_S = .20
MAX_SCALE_RATIO = 1.45


def _near(a, b, wrist, center):
    scale = min(a["scale"], b["scale"])
    return (max(a["scale"], b["scale"]) <= MAX_SCALE_RATIO * scale
            and dist(a["wrist"], b["wrist"]) <= wrist * scale
            and dist(a["center"], b["center"]) <= center * scale)


def _orientation(points, width, height, scale):
    # In edge-on views the index and little finger bases can trade places.
    # Only the plane, not the sign of its normal, is stable in that case.
    p = np.asarray(points, dtype=float)
    p = (p - p[0]) * (width, height, width) / scale
    n = np.cross(p[5], p[17])
    length = np.linalg.norm(n)
    return (n / length if length >= .10 else None), p[[4, 8, 12]]


def _aligned(a, b):
    return a is not None and b is not None and abs(float(a @ b)) >= .85


def _crossed_plane(previous, now):
    # With an exactly edge-on palm a mirrored takeover can leave all four
    # finger bases unchanged. Compare BOTH sets of tips in the previous plane.
    # Ignore near-zero sign noise and never reject for a single fingertip.
    normal = previous["plane"]
    before, after = previous["tips"] @ normal, now["tips"] @ normal
    return np.count_nonzero((before * after < 0) & (np.abs(before - after) > .15)) >= 2


class Tracker(fingers3.Tracker):
    """One instance per joint request. Never use a conflicting tag to arm."""

    def __init__(self, width, height, left_tag):
        super().__init__(width, height)
        self.left_tag = left_tag
        self._anchor = self._conflict_since = None
        self._trusted_motion = deque(maxlen=2)

    def push(self, row):
        super().push(row)
        if not self.locked:
            self._trusted_motion.clear()
            self._anchor = self._conflict_since = None
        elif (row["count"] == 1 and row["side"] == self.left_tag
              and self._last_motion == row["t"] and self._candidate is None):
            # Count motion leading into the opening. Two frames of an
            # already open substitute hand must not authorize a tag change.
            self._trusted_motion.append(row["t"])
        elif row["count"] == 0:
            self._trusted_motion.clear()

    def _overlap(self, hands):
        # Occasionally the detector returns two nearly coincident skeletons.
        # Skip the whole frame. Never choose a hand from a two-hand result.
        if not isinstance(hands, (tuple, list)) or len(hands) != 2:
            return False
        pair = []
        for hand in hands:
            if not isinstance(hand, dict):
                return False
            try:
                m = fingers3._metrics(hand.get("points"), self.width, self.height)
            except (TypeError, ValueError):
                return False
            if m is None or not _near(self._last, m, .25, .30):
                return False
            pair.append(m)
        return _near(*pair, .25, .30)

    def _opening(self, m):
        # Same extension and forward direction evidence as fingers3._release.
        # A tag change itself can never supply the start of a movement.
        return m["inner"] - self._base["inner"] >= .16 and m["toward"] >= .20

    def _observe(self, row):
        now = super()._observe(row)
        if now is not None:
            now["plane"], now["tips"] = _orientation(
                row["points"], self.width, self.height, now["scale"])
        if not self.locked:
            return now
        if self._anchor is None:
            self._anchor = self._last
        t = row["t"]
        if now is None:
            if row["count"] > 1 and not self._overlap(row.get("hands")):
                self._reset(t, "multi")
            return None

        conflict = row["side"] != self.left_tag
        if conflict or self._conflict_since is not None:
            # Compare both the last observation and the original lock. Small
            # steps must not allow a slow transfer to a different trajectory.
            if not (_near(self._last, now, .25, .30)
                    and _near(self._anchor, now, .50, .50)
                    and _aligned(self._last["plane"], now["plane"])
                    and _aligned(self._anchor["plane"], now["plane"])
                    and not _crossed_plane(self._last, now)):
                # A single inconsistent detection may be a landmark spike.
                # Reject it as a gap, clearing confirmation immediately. Two
                # gaps cancel, and only the original tag can recover a gap.
                return None
        if not conflict:
            self._conflict_since = None
            return now

        # The first conflicting frame must follow a trusted opening directly.
        # After an occlusion the original tag must be observed again first.
        if self._missing or not self._opening(self._last) or not self._opening(now):
            return None
        if self._conflict_since is None:
            if len(self._trusted_motion) < 2 or t - self._trusted_motion[0] > MOTION_WINDOW_S + 1e-6:
                return None
            self._conflict_since = t
        if t - self._conflict_since > MAX_CONFLICT_S:
            self._reset(t, "handoff")
            return None
        return now


class StableTracker(Tracker):
    """Hold short-lived evidence of sustained separation during extension.

    The thumb can approach the projected fingertips as the fingers finish
    extending toward the camera. Do not carry evidence across a missing or
    ambiguous hand. The ordinary confirmation clock still starts only once
    movement, direction and a fully open hand coincide.
    """

    SPREAD_MEMORY_S = .15

    def __init__(self, width, height, left_tag):
        super().__init__(width, height, left_tag)
        self._used_memory = False
        self._clear_spread()

    def _clear_spread(self):
        self._spread_frames = 0
        self._spread_since = self._spread_at = None

    def push(self, row):
        super().push(row)
        if not self.locked or self._missing or self._conflict_since is not None:
            self._clear_spread()
        if self._candidate is None or self._conflict_since is not None:
            self._used_memory = False

    def _separated(self, t, now, delta):
        strict = super()._separated(t, now, delta)
        if self._used_memory and self._conflict_since is not None:
            # Never combine the two tolerances. An otherwise valid flipped
            # tag must earn a new 45 ms confirmation using strict frames.
            self._candidate = None
        # Even during the grace period the thumb must remain clear of BOTH
        # fingertips, with strong extension of both fingers on the original hand.
        if (self._conflict_since is not None or not now["opened"]
                or now["inner"] < .97 or now["inner"] - self._base["inner"] < .25
                or now["separation"] < .65):
            self._clear_spread()
            return strict
        if strict and now["separation"] >= .70:
            if not self._spread_frames:
                self._spread_since = t
            self._spread_frames += 1
            if self._spread_frames >= 3 and t - self._spread_since >= CONFIRM:
                self._spread_at = t
        else:
            self._spread_frames = 0
        if not strict and self._spread_at is not None and t - self._spread_at <= self.SPREAD_MEMORY_S:
            self._used_memory = True
            return True
        return strict
