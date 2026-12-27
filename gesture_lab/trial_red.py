"""Read-only diagnostics. Cue time never enters either recognizer."""
from dataclasses import asdict

from .fingers3 import VERSION as PURPLE_VERSION, replay as replay_purple
from . import red, red2, red3, red4
from .protocol import TURN_CUE, TURN_LENGTH, RED_LAB, RED2_LAB, RED3_LAB, RED4_LAB, RED4_LOW, SIDE_LABS

RULES = {RED_LAB: red, RED2_LAB: red2, RED3_LAB: red3, RED4_LAB: red4}


def settings(phase=RED_LAB):
    spec = dict(rule=red.VERSION, crosscheck_rule=PURPLE_VERSION, window_s=TURN_LENGTH,
                cue_s=TURN_CUE, cue_policy="fixed", live_feedback=True,
                red_charge="back_to_camera_index_up", thumb="over_curled_fingers",
                red_release="wrist_tilt_toward_screen", index_straight=True,
                arm="steady", speed_required=False, mirrored=True)
    if phase in SIDE_LABS:
        spec.update(rule=red2.VERSION, red_charge="left_edge_index_up",
                    near_edge="little_finger", back_facing="player_left",
                    old_pose="negative", bottom_tolerance=.03)
    if phase == RED3_LAB:
        spec.update(rule=red3.VERSION, reference_rule=red2.VERSION,
                    tolerance=asdict(red3.DEFAULT), hold_s=red.HOLD,
                    max_gap_s=red3.MAX_DT, slight_angle_trials=[9, 12, 13])
    if phase == RED4_LAB:
        spec.update(rule=red4.VERSION, reference_rule=red3.VERSION,
                    tolerance=asdict(red3.DEFAULT), hold_s=red.HOLD,
                    max_gap_s=red4.MAX_DT, bottom_tolerance=red4.BOTTOM_MARGIN,
                    baseline_margin=red4.BASE_MARGIN, extra_visible=list(red4.REQUIRED),
                    low_trials=list(RED4_LOW))
    return spec


def diagnose(rows, width, height, cue, live_result=None, *, phase=RED_LAB):
    rule = RULES[phase]
    times = [r["t"] for r in rows]
    if any(b <= a for a,b in zip(times,times[1:])):
        raise ValueError("帧时间必须递增")
    if cue is not None and not 0 < cue < TURN_LENGTH:
        raise ValueError("提示时刻超出本次窗口")
    result = rule.replay(rows, width, height)
    purple = replay_purple(rows, width, height)
    before = [r for r in rows if cue is not None and r["t"] < cue]
    shapes = [rule.shape(r["points"], width, height) if r["count"] == 1 else None for r in rows]
    valid = sum(m is not None for m in shapes)
    pre = shapes[:len(before)]
    last = next((r["t"] for r, m in reversed(list(zip(before, pre))) if m is not None), None)
    locked = (last is not None and cue - last <= rule.MAX_DT + 1e-6
              and rule.replay(before, width, height)["locked"])
    fps = (len(rows)-1)/(times[-1]-times[0]) if len(rows)>1 else 0
    q = dict(red=result, purple_fired=purple["fired"], locked_at_cue=locked,
             frames=len(rows), valid=valid, pre_frames=len(pre),
             pre_valid=sum(m is not None for m in pre),
             pre_charge=sum(m is not None and m["charge"] for m in pre),
             end_frames=result["end_frames"], fps=round(fps, 2),
             single_fraction=round(valid/max(len(rows),1), 4), warnings=[])
    if phase in SIDE_LABS:
        q.update(pre_side=sum(v is not None and v["side"] for v in pre),
                 pre_edge=sum(v is not None and v["edge"] for v in pre))
    if phase == RED3_LAB:
        # Observe the same trial under the earlier rule without changing the
        # live decision. A past lock no longer active at the cue does not count.
        q.update(v2=red2.replay(rows, width, height),
                 v2_locked_at_cue=bool(last is not None and cue-last <= red2.MAX_DT+1e-6
                                       and red2.replay(before, width, height)["locked"]),
                 pre_compact=sum(v is not None and v["charge"] and not v["folded"] for v in pre))
    if phase == RED4_LAB:
        # An expanded-margin frame cannot refresh the old rule's last valid time.
        old_last = next((r["t"] for r in reversed(before) if r["count"] == 1
                         and red3.shape(r["points"], width, height) is not None), None)
        q.update(v3=red3.replay(rows, width, height),
                 v3_locked_at_cue=bool(old_last is not None and cue-old_last <= red3.MAX_DT+red.EPS
                                       and red3.replay(before, width, height)["locked"]),
                 pre_extra=sum(bool(m and m.get("extra")) for m in pre))
    if live_result is not None:
        q["live_match"] = live_result == result
        if not q["live_match"]:
            q["red_replay"], q["red"] = result, live_result
            q["warnings"].append("实时结果与回放不一致")
    return q
