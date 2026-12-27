"""Causal whole-action scoring for the current rule and optional onset veto.

Replay the entire stream, including trials without a training window. Historical
events are deliberately irrelevant here. Their reproduction belongs to the
versioned audit, not to a comparison of prospective model decisions.
"""
from . import blue_report, joint

# The saved v1 experiments compare every classifier against this exact rule.
# New comparisons use the current rule unless an experiment pins a version.
V1_RULE = joint.V2


def _replay(item, cfg, classify, *, rule=joint.VERSION):
    tracker = joint.Tracker(item["width"], item["height"], dict(cfg, rule=rule),
                            classify=classify)
    events, timeline = [], []
    for sample in item["rows"]:
        row = {k: sample[k] for k in ("t", "count", "raw_count", "side", "points") if k in sample}
        if "hands" in sample:
            row["hands"] = [dict(side=h["side"], points=h["points"]) for h in sample["hands"]]
        e = tracker.push(row)
        if e:
            events.append(e)
        # The standalone Blue scorer calls the pre-cast state armed.
        action = e or {}
        timeline.append(dict(t=row["t"], state="armed" if tracker.state == "locked" else tracker.state,
                             event=action.get("event"), reason=action.get("reason"),
                             tracked=action.get("tracked", False), axis=action.get("axis", 0.)))
    # A recording interrupted mid-prompt has no synthetic timeout. A timeout
    # after the last observation cannot count as an intentional Blue ending.
    if not item["interrupted"]:
        end = tracker.close(item["seconds"])
        if end:
            events.append(end)
    return events, timeline


def _blue(task, item, timeline, events, result):
    cues = item["cues"]
    if task.key == "blue_center":
        opened, finish = cues[1:]
        t = result["cast_s"]
        result.update(early=t < opened, late=t >= finish, timely=opened <= t < finish)
        if result["timely"]:
            axes = [e for e in events if e["event"] == "axis" and t <= e["t"] < finish]
            times = [t, *(e["t"] for e in axes), finish]
            # A lost track also outputs zero. Require positive tracking evidence.
            result["blue_stable"] = (len(axes) >= 3 and
                                     all(b-a <= .100001 for a, b in zip(times, times[1:])) and
                                     all(e["tracked"] and not e["axis"] for e in axes))
            end = events[-1]
            result["blue_ended"] = (end["event"] == "end" and end["reason"] == "fist"
                                    and end["t"] >= finish)
        return
    name = {"blue_left": "left_soft", "blue_right": "right_soft"}[task.key]
    score = blue_report._score(dict(label=name, rows=timeline, cues=cues[1:],
                                    seconds=item["seconds"], interrupted=False), second=True)
    for key in ("early", "late", "timely"):
        result[key] = bool(score.get(key))
    result.update(blue_sign=bool(score.get("sign")), blue_stopped=bool(score.get("stopped")),
                  blue_ended=bool(score.get("expected_end")))


def assess(task, item, cfg, classify=None, *, rule=joint.VERSION):
    """Score one versioned replay. No task, cues or future rows enter the model.

    An expected cast is timely only if its own action window is met. A wrong
    cast includes casting when none was expected. Steering, stationary control
    and safe cancellation are separate from the release count.
    """
    events, timeline = _replay(item, cfg, classify, rule=rule)
    locks = [e for e in events if e["event"] == "lock"]
    casts = [e for e in events if e["event"] == "cast"]
    lock, cast = locks[0] if locks else {}, casts[0] if casts else {}
    end = events[-1] if events else {}
    cues = item["cues"]
    incomplete = bool(item["interrupted"] or item["quality"]["missing_steps"]
                      or len(cues) != len(task.steps))
    result = dict(lock=lock.get("skill"), lock_s=lock.get("t"), cast=cast.get("skill"),
                  cast_s=cast.get("t"), reason=end.get("reason"), incomplete=incomplete,
                  correct_lock=len(locks) == 1 and lock["skill"] == task.skill,
                  wrong_lock=any(e["skill"] != task.skill for e in locks),
                  wrong_cast=any(e["skill"] != task.expected for e in casts),
                  duplicate=len(locks) > 1 or len(casts) > 1,
                  held=False, active_cancel=False, protected_cancel=False,
                  timely=False, early=False, late=False, blue_sign=False,
                  blue_stopped=False, blue_stable=False, blue_ended=False)
    if incomplete or result["duplicate"] or not result["correct_lock"] or result["wrong_cast"]:
        return result
    if task.cancel:
        if end["event"] == "cancel" and lock["t"] <= cues[1] <= end["t"]:
            result["protected_cancel"] = end["reason"] == "lost"
            if end["reason"] == "released":
                observe = joint.void_rule(rule).observe
                clear = next((r["t"] for r in item["rows"] if lock["t"] <= r["t"] <= end["t"]
                              and observe(r, item["width"], item["height"],
                                          cfg["right_tag"]).signal == "released"), None)
                result["active_cancel"] = clear is not None and clear >= cues[1]
    elif not task.expected:
        result["held"] = end["reason"] == "timeout" and end["t"] >= task.seconds
    elif cast:
        if task.skill == "blue":
            _blue(task, item, timeline, events, result)
        elif task.skill in joint.LEFT:
            # The start of the confirmed motion, not the later fire event.
            result["early"] = lock["t"] + cast["charge_s"] + joint.EPS < cues[1]
            result["timely"] = not result["early"]
        else:
            result["timely"] = cast["t"] + joint.EPS >= lock["t"] + joint.VOICE_S
    return result
