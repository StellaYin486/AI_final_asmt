"""Red 4. Preserve the third-round motion rule and extend only the wrist margin."""
import numpy as np

from . import red, red2, red3
from .protocol import TURN_LENGTH

VERSION = "wrist-side-v4"
MAX_DT = red3.MAX_DT
BASE_MARGIN = .03
BOTTOM_MARGIN = .08
REQUIRED = (*red2.BASES, 8)


def shape(points, width, height):
    if points is None:
        return None
    p = np.asarray(points, dtype=float)
    if p.shape != (21, 3) or not np.isfinite(p).all():
        return None
    over = p[0, 1] - 1.
    if over <= BASE_MARGIN + red.EPS:
        return red3.shape(p, width, height)
    if over > BOTTOM_MARGIN + red.EPS:
        return None
    visible = p[list(REQUIRED), :2]
    if (visible < 0).any() or (visible > 1).any():
        return None
    # Same operation as red2.shape for an overhanging wrist. Translate all
    # points equally; never shorten the hand or hide drift from the tracker.
    m = red3.shape(p - [0., over, 0.], width, height)
    if m is not None:
        m.update(wrist=p[0, :2] * [width, height], edge=True, extra=True)
    return m


class Tracker(red3.Tracker):
    version = VERSION

    def __init__(self, width, height):
        super().__init__(width, height)

    def _measure(self, points):
        return shape(points, self.width, self.height)


def replay(rows, width, height):
    tracker = Tracker(width, height)
    for row in rows:
        tracker.push(row)
        if tracker.fired or row["t"] >= TURN_LENGTH:
            break
    return tracker.result()
