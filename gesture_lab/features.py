"""Camera-independent geometric measurements and preliminary flick diagnostics."""
from collections import deque
from math import isfinite
import numpy as np


def _segments_meet(a, b, c, d):
    """Closed line segments in the image, including contact at a joint."""
    def side(u, v, w):
        return (v[0]-u[0])*(w[1]-u[1]) - (v[1]-u[1])*(w[0]-u[0])

    for axis in (0, 1):
        if (max(a[axis], b[axis]) < min(c[axis], d[axis]) or
                max(c[axis], d[axis]) < min(a[axis], b[axis])):
            return False
    return side(a, b, c)*side(a, b, d) <= 0 and side(c, d, a)*side(c, d, b) <= 0


def _geometry(points, width, height):
    p = np.asarray(points, dtype=float)
    dims = np.asarray((width, height, width), dtype=float)
    if (p.shape != (21, 3) or not np.isfinite(p).all() or
            not np.isfinite(dims).all() or min(dims) <= 0):
        raise ValueError("Expected 21 finite xyz landmarks and positive image dimensions")
    # MediaPipe x and z use frame width as their scale. y uses frame height.
    p = (p - p[0]) * dims
    lateral = p[17, :2] - p[5, :2]
    longitudinal = p[9, :2]
    norm = np.linalg.norm
    span = float(max(norm(lateral), norm(longitudinal)))
    if span < 1e-6:
        raise ValueError("Degenerate palm scale")
    # Both axes transform with the projected palm under a horizontal reflection.
    def projection(axis):
        return p[:, :2] @ axis / (max(norm(axis), 1e-6*span) * span)
    local = np.column_stack((projection(lateral), projection(longitudinal), p[:, 2]/span))
    q = p / span

    def angle(joint):
        a, b = q[joint-1] - q[joint], q[joint+1] - q[joint]
        cosine = np.dot(a, b) / max(norm(a)*norm(b), 1e-12)
        return float(np.degrees(np.arccos(np.clip(cosine, -1, 1))))

    crossed = any(_segments_meet(q[i], q[i+1], q[j], q[j+1])
                  for i in range(5, 8) for j in range(9, 12))
    features = {
        "span": span,
        "pinch8": float(norm(q[4, :2] - q[8, :2])),
        "pinch12": float(norm(q[4, :2] - q[12, :2])),
        "cross": float(local[12, 0] - local[8, 0]),
        "crossed": float(crossed),
        "index_angle": angle(6),
        "middle_angle": angle(10),
        "ring_angle": angle(14),
        "pinky_angle": angle(18),
        "thumb_angle": angle(3),
    }
    return local, features


def measure(points, width, height):
    """PIP/IP angles in degrees (180 = straight) and palm-relative 2D gaps.

    span is the larger of projected palm breadth and wrist-to-middle MCP in pixels.
    cross is negative for reversed tip order along the index-to-pinky MCP axis.
    crossed is only a projected intersection; it cannot establish depth or contact.
    """
    return _geometry(points, width, height)[1]


def vector(points, width, height):
    """72 features without pixel scale. No learned parameters or handedness label."""
    local, f = _geometry(points, width, height)
    extra = [v/180 if key.endswith("_angle") else v for key, v in f.items() if key != "span"]
    return np.concatenate((local.ravel(), extra))


def flick_trace(times, gaps, *, hold_exit=.28):
    """Detect the first pinch → fast spread → confirmation in one trial, offline.

    Input is a strictly increasing sequence in seconds and the matching pinch8
    OR pinch12 values (never alternate fingers mid-trial). These are pilot
    thresholds, not estimates from the player's data. hold_exit permits slight drift once armed. A missing sample breaks
    continuity. 'release' is the first open observation, 'time' the confirmation.
    """
    # Distances in palm spans, times in seconds.
    close, opened, sustained = .28, .60, .50
    minimum_hold, rise_limit, max_gap = .12, .14, .10
    eps = 1e-9
    previous = last_close = candidate = None
    hold = deque()
    ready = False
    result = dict(fired=False, time=None, release=None, armed=False,
                  peak_speed=0., min_gap=None, max_gap=None)

    for t, gap in zip(times, gaps, strict=True):
        t = float(t)
        if not isfinite(t) or (previous is not None and t <= previous):
            raise ValueError("Frame timestamps must increase strictly")
        missing = gap is None or not isfinite(float(gap)) or float(gap) < 0
        if missing or (previous is not None and t - previous > max_gap + eps):
            last_close = candidate = None
            ready = False
            hold.clear()
        previous = t
        if missing:
            continue
        g = float(gap)
        for name, reduce in (("min_gap", min), ("max_gap", max)):
            result[name] = g if result[name] is None else reduce(result[name], g)
        if result["fired"]:
            continue
        if candidate is not None:
            if g >= sustained:
                if t - candidate >= .012 - eps:
                    result.update(fired=True, time=t, release=candidate)
                continue
            # A one-frame jump must not fire or carry an armed state forward.
            last_close = candidate = None
            ready = False
            hold.clear()
        if g <= (hold_exit if ready else close):
            # A visually unstable pinch should not arm a release. Keep the
            # shortest window covering the hold with at least three samples.
            hold.append((t, g))
            while len(hold) > 3 and t - hold[1][0] >= minimum_hold - eps:
                hold.popleft()
            last_close = (t, g)
            low = min(v for _, v in hold)
            high = max(v for _, v in hold)
            ready = (len(hold) >= 3 and t - hold[0][0] >= minimum_hold - eps
                     and high - low <= .15 + eps)
            if ready:
                result["armed"] = True
            continue
        hold.clear()
        if not ready:
            continue
        duration = t - last_close[0]
        if duration > rise_limit + eps:
            ready = False
            continue
        speed = (g - last_close[1]) / duration
        result["peak_speed"] = max(result["peak_speed"], speed)
        if g >= opened and speed >= 2.5:
            candidate = t
    return result
