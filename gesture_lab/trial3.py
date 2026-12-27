"""Paired, label-blind replay on the same observations as the live tracker."""
from .turn import analyze_turn, shape, MAX_DT
from .protocol import TURN_LENGTH
from .fingers3 import replay

# Normalized margins. A visual aid only, never a recognition or scoring gate.
MARGINS = (.06, .07, .94, .90)


def near_edge(row):
    points = row.get("points")
    if row.get("count") != 1 or points is None:
        return False
    x, y = points[0][:2]
    left, top, right, bottom = MARGINS
    return not (left <= x <= right and top <= y <= bottom)


def live_status(tracker, row):
    """Do not let the requested action influence the displayed state."""
    if tracker.fired:
        return "已确认释放"
    if tracker.locked:
        return "蓄力完成"
    if row["count"] > 1:
        return "检测到多手"
    if row["points"] is None:
        return "未跟踪到手"
    return "等待蓄力"


def compare(rows, width, height, cue, baseline=None):
    # Evaluate complete sequences first. Only the subsequent diagnostics
    # inspect the instant at which the on-screen instruction changed.
    if baseline is None:
        baseline = analyze_turn(rows, width, height)
    current = replay(rows, width, height)
    has_cue = cue is not None and 0 < cue < TURN_LENGTH
    before = [r for r in rows if r["t"] < cue] if has_cue else []
    locked = {"v2": False, "v3": False}
    if before and cue - before[-1]["t"] <= MAX_DT:
        ref = analyze_turn(before, width, height, include_state=True)
        candidate = replay(before, width, height)
        locked = {"v2": ref["locked"], "v3": candidate["locked"]}
    observed = [shape(row["points"], width, height) for row in before if row["count"] == 1]
    return {
        "turn": baseline, "v3": current, "locked_at_cue": locked,
        "edge_frames": sum(near_edge(row) for row in rows),
        "pre_frames": len(before),
        "open_before_cue": sum(m is not None and m["opened"] for m in observed),
        "pre_valid": sum(m is not None for m in observed),
    }
