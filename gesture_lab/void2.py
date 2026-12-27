"""Side-on seal. Keep V1's one-shot clock, hand checks and finger posture gates."""
from dataclasses import replace
from math import hypot

import numpy as np

from . import void

VERSION = "void-right-side-v2"
# Distances use V1's projected palm span. The depth relaxation applies only
# to a foreshortened palm with convergent index and middle proximal joints.
SIDE_BREADTH = .45
PIP_CLOSE = .04
PIP_REVERSED = -.015
PIP_VISIBLE = .08
SIDE_DEPTH = .26
MAX_OCCLUDED_GAP = .25


def refine(e, points, width, height):
    """Return revised evidence and which geometry influenced the decision."""
    if e.signal not in ("strong", "weak", "separate"):
        return e, None, None, None
    q = np.asarray(points, dtype=float)[:, :2] * (width, height) / e.scale
    axis = q[17] - q[5]
    breadth = hypot(*axis)  # Already validated as >= .15 by V1.
    delta = q[10] - q[6]
    proximal = float(delta @ axis / breadth)
    spacing = hypot(*delta)
    side = breadth <= SIDE_BREADTH
    signal, route = e.signal, "base"
    if side and spacing < PIP_VISIBLE and e.gap <= .12:
        # When both tips AND proximal joints collapse to the same image
        # positions, a tiny reversal cannot distinguish adjacent fingers.
        signal, route = "weak" if e.depth <= .22 else "separate", "overlap"
    elif e.signal == "strong" and e.order > -.04 and proximal > PIP_CLOSE:
        # Only the tips seem reversed. The hand may still be parallel.
        signal, route = "weak", "parallel"
    elif side and proximal <= PIP_CLOSE and e.depth <= SIDE_DEPTH:
        if proximal <= PIP_REVERSED and (e.gap <= .12 or
                                          (e.crossed and e.gap <= MAX_OCCLUDED_GAP)):
            # The far tip may be estimated on either side of the near one.
            signal, route = "strong", "proximal"
        elif e.gap <= .15 and e.order <= -.01 and e.distal <= -.01 and e.depth > .22:
            signal, route = "strong", "depth"
    return replace(e, signal=signal), route, round(proximal, 5), round(spacing, 5)


class Tracker(void.Tracker):
    def _observe(self, row):
        e = super()._observe(row)
        revised, self.route, self.proximal, self.spacing = refine(
            e, row.get("points"), self.width, self.height)
        return revised

    def push(self, row):
        result = super().push(row)
        result.update(route=self.route, proximal=self.proximal, spacing=self.spacing)
        return result
