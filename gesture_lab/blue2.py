"""Second Blue trial. Only post-cast steering differs from round one."""
from math import dist

from . import blue

VERSION = "blue-right-steering-v2"
TAG_GRACE = .45
FULL_DEG = 60.
MAX_TILT = 100.


class Tracker(blue.Tracker):
    """Keep a continuous tilted palm through a brief reversal of its side label.

    This exception cannot initiate a cast, close it, recover missing landmarks,
    choose between two detected hands, or revive a previously stopped track.
    """
    full_deg = FULL_DEG
    max_tilt = MAX_TILT

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._trusted_at = None
        self._previous_steering = None
        self.tag_grace = False

    def push_hands(self, t, hands):
        # Retain the original hand count even if one hand can be selected.
        selected = hands if len(hands)==1 else [h for h in hands if h[1]==self.right_tag]
        points, tag = selected[0] if len(selected)==1 else (None, None)
        return self.push(dict(t=t, count=int(points is not None), raw_count=len(hands),
                              points=points, side=tag))

    def push(self, row):
        self.tag_grace = False
        self._single = row.get("raw_count",row["count"]) == 1
        out = super().push(row)
        self._previous_steering = self._last_pose if self.tracked and self._single else None
        if self.tracked and self._sides[-1] == self.right_tag and self._right_hand(self.right_tag):
            self._trusted_at = row["t"]
        return out

    def _steering_hand(self, p, t):
        if self._right_hand(self.right_tag):
            return True
        prev = self._previous_steering
        if (not self._single or prev is None or self._trusted_at is None
                or t-self._trusted_at > TAG_GRACE+blue.EPS
                or t-self._last_open > blue.MAX_GAP_S+blue.EPS
                or self._sides[-1] not in ("Left","Right")):
            return False
        scale = min(p.scale,prev.scale)
        self.tag_grace = (self._normal_sign*p.normal_z >= blue.FACE_START
                          and abs((p.angle-self.center+180.)%360.-180.) >= 30.
                          and abs((p.angle-prev.angle+180.)%360.-180.) <= 18.
                          and max(p.scale,prev.scale) <= 1.20*scale
                          and dist(p.wrist,prev.wrist) <= .30*scale)
        return self.tag_grace
