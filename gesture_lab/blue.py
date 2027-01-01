"""Offline Blue prototype. One tracker per request, no camera or game calls.

Inputs are timestamped single-hand landmark observations. The signed axis is
expressed in capture coordinates; flip only the outgoing control if desired.
The cutoffs below are starting values for a personal gesture trial.
"""
from collections import deque
from dataclasses import dataclass
from math import atan2, degrees, dist, exp, isfinite
from statistics import median

import numpy as np

VERSION = "blue-right-prototype-3"
# In the current Mac capture path a known physical left palm produced
# "Right" on 54/54 pilot frames. Confirm this provisional mapping with a
# physical right hand. It is independent of the outgoing movement sign.
RIGHT_TAG = "Left"
FACE_START, FACE_HOLD, FIST_FACE = .70, .55, .55
EPS = 1e-6
HOLD_S, OPEN_S, CLOSE_S = .22, .10, .13
MAX_GAP_S, LOST_S = .10, .30
# Automatic mode only, after a confirmed fist and before steering. An
# occluded palm must return close to the old wrist and prove opening anew.
OPEN_GAP_S = .18
START_DEG, STOP_DEG, FULL_DEG = 10., 6., 35.


@dataclass(frozen=True)
class Pose:
    fist: bool
    opened: bool
    angle: float
    wrist: tuple[float, float]
    scale: float
    normal_z: float


def measure(points, width, height):
    """Palm direction projected into the image, independent of finger spread."""
    if points is None or not (width > 0 and height > 0):
        return None
    p = np.asarray(points, dtype=float)
    if p.shape != (21, 3) or not np.isfinite(p).all():
        return None
    bases = [5, 9, 13, 17]
    if np.any((p[bases, :2] < 0) | (p[bases, :2] > 1)):
        return None
    dim = np.array([width, height, width])
    wrist = tuple((p[0, :2] * dim[:2]).tolist())
    rel = (p - p[0]) * dim
    norm = np.linalg.norm
    scale = float(max(norm(rel[9]), norm(rel[17]-rel[5])))
    if scale < 20 or not (-.03 <= p[0, 0] <= 1.03 and -.03 <= p[0, 1] <= 1.08):
        return None
    axis = rel[bases, :2].mean(axis=0)
    if norm(axis) < .45*scale or norm(rel[17, :2]-rel[5, :2]) < .30*scale:
        return None
    # Signed area of the wrist/index/pinky triangle. In the mirrored
    # image a right palm has a positive z component, even when tilted.
    normal = np.cross(rel[5], rel[17])
    area = norm(normal)
    if area < .10*scale*scale:
        return None
    angle = degrees(atan2(axis[0], -axis[1]))
    fingers = rel[5:].reshape(4, 4, 3)
    lengths = norm(np.diff(fingers, axis=1), axis=2).sum(axis=1)
    if min(lengths) < .15*scale:
        return None
    straight = norm(fingers[:, -1] - fingers[:, 0], axis=1) / lengths
    reach = norm(fingers[:, -1], axis=1) / scale
    # The thumb is often occluded in a fist. A single raised index vetoes it.
    closed = (max(reach) < 1.27 and np.count_nonzero(straight < .85) >= 3
              and median(straight) <= .72)
    extended = (min(straight) >= .82 and np.count_nonzero(straight >= .91) >= 3
                and min(reach) >= 1.29 and norm(rel[4]-rel[8]) >= .42*scale)
    return Pose(bool(closed), bool(extended), angle, wrist, scale, float(normal[2]/area))


@dataclass(frozen=True)
class Output:
    state: str
    event: str | None = None
    axis: float = 0.


class Tracker:
    """One cast followed by continuous steering. Times use real seconds.

    A caller can cancel at any time via end(). It must provide a zero-hand
    observation for loss of tracking and expire stale output at the receiver.
    tracked separates a valid neutral hand from suspended steering. The first
    stop sets end_reason and emits the only end event for this request.
    """
    full_deg = FULL_DEG
    max_tilt = 80.

    def __init__(self, width, height, *, invert_x=False, mirrored=True, right_tag=RIGHT_TAG,
                 fist_tag=None, recover_open=False):
        if right_tag not in ("Left", "Right") or fist_tag not in (None, "Left", "Right"):
            raise ValueError("Expected a calibrated Left or Right label")
        self.right_tag = right_tag
        self.fist_tag = right_tag if fist_tag is None else fist_tag
        self._normal_sign = 1 if mirrored else -1
        self._sides = deque(maxlen=5)
        self.width, self.height = width, height
        self.sign = -1 if invert_x else 1
        self.state = "idle"
        self.tracked = False
        self.end_reason = None
        self.recover_open = recover_open
        self.release_reset = None
        self.release_max_gap_ms = self.release_bridges = 0
        self._closing = None
        self._wrist_path = deque(maxlen=40)
        self.center = None
        self._last_t = self._last_good = self._last_pose = None
        self._start = self._armed_at = self._last_open = None
        self._angles = []
        self._filtered = 0.
        self._moving = False

    def push_hands(self, t, hands):
        """Use before observations discard two-hand input. Never pick by order.

        The keyboard hand is allowed in the frame. Ambiguous pairs contribute
        no steering and cannot start a cast. The usual jump check still applies.
        """
        selected = hands if len(hands) == 1 else [h for h in hands if h[1] == self.right_tag]
        if len(selected) != 1:
            return self.push(dict(t=t, count=0, side=None, points=None))
        points, tag = selected[0]
        return self.push(dict(t=t, count=1, points=points, side=tag))

    def _right_hand(self, tag):
        return len(self._sides) >= 3 and self._sides.count(tag) > len(self._sides)/2

    def _fist(self, p):
        return p is not None and p.fist and self._normal_sign * p.normal_z >= FIST_FACE

    def _palm_open(self, p, threshold):
        return (p is not None and p.opened and
                self._normal_sign * p.normal_z >= threshold)

    def end(self, reason="cancel"):
        if self.state == "ended":
            return Output(self.state)
        self.end_reason = reason
        self.tracked = False
        self.state = "ended"
        return Output(self.state, "end")

    def _clear(self):
        self.state, self._start, self._armed_at = "idle", None, None
        self._angles.clear()
        self._sides.clear()

    def _release_gap(self, row, t, current, prev, jump):
        """A short gap may preserve the lock, never the open-hand proof."""
        dt = t - self._last_good
        self.release_max_gap_ms = max(self.release_max_gap_ms, round(dt * 1000))
        if row["count"] > 1 or row.get("raw_count", 0) > 1:
            return "multiple"
        if jump:
            return "jump"
        if dt > OPEN_GAP_S + EPS:
            return "track_gap"
        if dt <= MAX_GAP_S + EPS:
            return None
        # Do not carry angles across missing frames. After the gap we still
        # need a fresh stable open palm and a fresh majority hand-side vote.
        self._angles.clear()
        self._sides.clear()
        if current is None:
            return None
        if prev is None or row.get("side") != self.right_tag:
            return "side_after_gap"
        scale = min(prev.scale, current.scale)
        if (max(prev.scale, current.scale) > 1.40 * scale
                or dist(prev.wrist, current.wrist) > .50 * scale):
            return "shift_after_gap"
        self.release_bridges += 1
        return None

    def _loss_reason(self, t):
        # Only credit a downward exit when the wrist crossed toward the
        # bottom shortly before disappearing. A stationary dropout is loss.
        if self._wrist_path:
            last, y, scale = self._wrist_path[-1]
            if (t-last <= LOST_S+MAX_GAP_S and y >= .90*self.height
                    and any(last-u <= .40 and y-v >= .30*scale
                            for u,v,_ in self._wrist_path)):
                return "lower"
        return "lost"

    def _steering_hand(self, p, t):
        return self._right_hand(self.right_tag)

    def _steer(self, p, t, visible):
        expired = t-self._last_open >= LOST_S-EPS
        if self._fist(p):
            # Allow a close that began inside the tracking grace period to
            # finish its own confirmation, even after a slow finger curl.
            if self._closing is None and not expired:
                self._closing = t
            if self._closing is not None:
                if t-self._closing < CLOSE_S-EPS:
                    self._filtered, self._moving = 0., False
                    return Output(self.state)
                if self._right_hand(self.fist_tag):
                    return self.end("fist")
        else:
            self._closing = None
        if expired:
            return self.end("pose" if visible else self._loss_reason(t))
        if not self._palm_open(p, FACE_HOLD) or not self._steering_hand(p, t):
            self._filtered, self._moving = 0., False
            return Output(self.state)
        delta = (p.angle-self.center+180.) % 360. - 180.
        if abs(delta) > self.max_tilt:
            self._filtered, self._moving = 0., False
            return Output(self.state)
        dt = min(t-self._last_open, MAX_GAP_S)
        self._last_open = t
        self.tracked = True
        self._wrist_path.append((t,p.wrist[1],p.scale))
        self._filtered += (1.-exp(-dt/.045))*(delta-self._filtered)
        deg = abs(self._filtered)
        self._moving = deg > STOP_DEG+EPS if self._moving else deg >= START_DEG-EPS
        speed = min(1., (deg-STOP_DEG)/(self.full_deg-STOP_DEG)) if self._moving else 0.
        axis = self.sign * (speed if self._filtered > 0 else -speed)
        return Output(self.state, axis=axis)

    def push(self, row):
        t = float(row["t"])
        if not isfinite(t) or t < 0 or (self._last_t is not None and t <= self._last_t):
            raise ValueError("Expected strictly increasing timestamps in seconds")
        stale = self._last_t is not None and t-self._last_t >= LOST_S-EPS
        self._last_t = t
        self.tracked = False
        if self.state == "ended":
            return Output(self.state)
        if stale and self.state == "active":
            return self.end(self._loss_reason(t))
        current = measure(row["points"], self.width, self.height) if row["count"] == 1 else None
        prev = self._last_pose
        jump = current and prev and (dist(prev.wrist,current.wrist) > .70*min(prev.scale,current.scale)
                                     or max(prev.scale,current.scale) > 1.60*min(prev.scale,current.scale))
        gap = self._last_good is not None and t-self._last_good > MAX_GAP_S+EPS
        if self.recover_open and self.state == "armed":
            # A valid previous fist establishes _last_good before this branch.
            reason = self._release_gap(row, t, current, prev, jump)
            if reason:
                self.release_reset = reason
                self._clear()
                self._last_pose = None
                return Output(self.state)
            gap = False
        if row["count"] > 1 or jump or gap:
            if self.state == "active":
                if row["count"] > 1 or jump:
                    return self.end("multi" if row["count"] > 1 else "jump")
                self._closing = None
                self._moving, self._filtered = False, 0.
            else:
                self._clear()
            self._last_pose = None
        if current is not None:
            self._last_pose, self._last_good = current, t
            # A transient model label flip should not change hands.
            self._sides.append(row.get("side"))
        if self.state == "active":
            return self._steer(current, t, row["count"] == 1 and row["points"] is not None)
        if self.state == "idle":
            if self._fist(current):
                if self._start is None:
                    self._start = t
                if t-self._start >= HOLD_S-EPS and self._right_hand(self.fist_tag):
                    self.state, self._armed_at = "armed", t
                    self.release_reset = None
                    self.release_max_gap_ms = self.release_bridges = 0
                    return Output(self.state, "arm")
            else:
                self._start = None
        elif self.state == "armed":
            if self._fist(current) and self._right_hand(self.fist_tag):
                self._armed_at = t
            if t-self._armed_at > 1.25:
                if self.recover_open:
                    self.release_reset = "open_unconfirmed"
                self._clear()
            elif not self._palm_open(current, FACE_START):
                self._angles.clear()
            else:
                if not self._angles:
                    self._sides.clear()
                    self._sides.append(row.get("side"))
                self._angles.append((t,current.angle))
                # Require fresh evidence on the open hand, even after a
                # valid fist. Do not borrow the fist's hand label to cast.
                if (len(self._angles) >= 3 and t-self._angles[0][0] >= OPEN_S-EPS
                        and self._right_hand(self.right_tag)):
                    origin = self._angles[0][1]
                    relative = [(a-origin+180.) % 360. - 180. for _,a in self._angles]
                    self.center = origin + median(relative)
                    self.state, self._last_open = "active", t
                    self.tracked = True
                    self._wrist_path.append((t,current.wrist[1],current.scale))
                    return Output(self.state, "cast")
        return Output(self.state)
