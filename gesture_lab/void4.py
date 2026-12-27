"""Sustained seal with a second geometric check for edge-on occlusion.

Distances use projected palm spans. Depth only rejects separation. A
proximal-only frame can support a recent confirmed pair during the hold,
but cannot start or complete a seal.
"""
from dataclasses import replace

import numpy as np

from . import void3

VERSION = "void-right-occlusion-v4"
VOICE_S = 1.50
MAX_VISIBLE_GAP_S = .35


def _refine(signal, q, f, nz, gap, depth, pair):
    # On an edge-on palm the detector can shorten the hidden middle finger.
    # Accept separation along the palm only. A sideways V, one folded finger,
    # an open palm or separation in depth should still fail.
    norm = np.linalg.norm
    if (nz > .55 or norm(q[17, :2] - q[5, :2]) > .45 or depth > .24 or gap > .90
            or f["index_angle"] < 150 or f["middle_angle"] < 105
            or max(f["ring_angle"], f["pinky_angle"]) > 130):
        return signal
    palm = q[9, :2]                 # Unit axis since breadth < 1.
    across = np.array([-palm[1], palm[0]])
    spacing = norm(q[6, :2] - q[10, :2])
    if (spacing > .20 or abs((q[12, :2] - q[8, :2]) @ across) > .15
            or q[10, :2] @ palm < 1.15 or norm(q[8]) < 1.45):
        return signal
    a, b = q[6] - q[5], q[10] - q[9]
    alignment = (a @ b) / max(norm(a)*norm(b), 1e-9)
    # Keep every V3 extension, outer-finger and reach condition for a vote.
    if pair and gap <= .70 and spacing <= .15 and alignment >= .88:
        return "match"
    if alignment >= .82:
        return "proximal"
    return signal


def observe(row, width, height, right_tag):
    return void3.observe(row, width, height, right_tag, refine=_refine)


class Tracker(void3.Tracker):
    """Use V3's lock, release, jump, cancellation and final-frame checks."""

    def __init__(self, width, height, *, right_tag, voice_s=VOICE_S):
        super().__init__(width, height, right_tag=right_tag, voice_s=voice_s)
        self._last_pair = None
        self._aligned = False

    def _observe(self, row):
        return observe(row, self.width, self.height, self.right_tag)

    def _step(self, t, p):
        if self.state in ("cancelled", "cast"):
            return None
        if self.lock is not None:
            # A visible run of aligned knuckles may span a slightly longer
            # gap. A tracking fault or repeated weak pose restores V3's
            # 200 ms deadline from the last full pair, not the last bridge.
            age = t - self._last_pair
            if (t - self._last_t > void3.MAX_GAP_S + void3.EPS
                    or age > MAX_VISIBLE_GAP_S + void3.EPS
                    or (p.signal not in ("match", "proximal")
                        and not (p.signal == "weak" and self._previous == "proximal"))):
                self._aligned = False
            if not self._aligned:
                self._good = self._last_pair
        if p.signal == "match":
            self._last_pair = t
            self._aligned = True
        elif p.signal == "proximal":
            # _previous retains the original signal. A cast still needs two
            # consecutive full matches, including at the end of the hold.
            bridge = (self.lock is not None and self._aligned
                      and t - self._last_pair <= void3.GRACE_S + void3.EPS
                      and t - self.lock < self.voice_s - void3.EPS)
            p = replace(p, signal="match" if bridge else "weak")
        return super()._step(t, p)
