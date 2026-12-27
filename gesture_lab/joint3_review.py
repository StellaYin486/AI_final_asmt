"""Compare two rules on fixed development recordings. No camera or test search.

Run with python -m gesture_lab.joint3_review. JSON on stdout contains scores
and event times only. Original recordings and prior scores stay read-only.
"""
from collections import Counter
import json

from . import joint, joint_replay as history, mixed_review, model_events
from .mixed_data import CAL, ROOT, SKILLS, Session
from .session import load_json

BATCHES = (
    "20261221T131743740717Z_pilot_ad9e5d34",
    "20261221T133433883212Z_recheck_66c1987f",
    "20261221T134451589127Z_train_desk_bfd0af18",
    "20261221T145149986746Z_train_angle_78b76d30",
    "20261222T094101653879Z_train_light_e9d1b704",
    "20261224T070946506017Z_val_02567174",
)
RULES = (joint.V2, "joint-3")


def check_negatives(n, task, item, cfg):
    # Reuse the original timestamps even when frames are removed. A lost
    # lock is not a false cast. Score wrong locks and unexpected casts apart.
    for period in (2, 5):
        for offset in range(period):
            rows = [r for i, r in enumerate(item["rows"]) if i % period != offset]
            events, _ = model_events._replay(dict(item, rows=rows), cfg, None, rule=RULES[-1])
            yield dict(trial=n, period=period, offset=offset,
                       wrong_lock=any(e["event"] == "lock" and e["skill"] != task.skill for e in events),
                       unexpected_cast=any(e["event"] == "cast" for e in events))


def compare(name):
    if name not in BATCHES:
        raise ValueError("只接受已固定的开发批次")
    session = Session(ROOT / name)
    cfg = session.tracker_config()
    if not session.done or not cfg["ready"] or session.phase == "test":
        raise ValueError("批次未完成或不在开发范围内")
    summary = {v: Counter() for v in RULES}
    changed, trials, controls = [], [], []
    for n, task in enumerate(session.tasks, 1):
        if task.key in CAL:
            continue
        item = load_json(session.path / f"trial_{n:03d}.json")
        if mixed_review.replay(item, cfg)[0] != item["events"]:
            raise ValueError(f"{name} #{n} 采集版本未能复现")
        scores, streams = {}, []
        for v in RULES:
            events = model_events._replay(item, cfg, None, rule=v)[0]
            streams.append(events)
            result = model_events.assess(task, item, cfg, rule=v)
            scores[v] = result
            cnt = summary[v]
            cnt.update({k: int(x) for k, x in result.items() if type(x) is bool})
            cnt["expected"] += int(task.expected is not None)
            cnt["no_cast_expected"] += int(task.expected is None)
            cnt["unwanted"] += int(task.expected is None and result["wrong_cast"])
            cnt["target_locks"] += int(task.skill in SKILLS)
            cnt["attempted_cancel"] += int(task.cancel)
        if streams[0] != streams[1]:
            changed.append(n)
        if not task.expected:
            controls.extend(check_negatives(n, task, item, cfg))
        trials.append(dict(trial=n, title=task.title, target=task.expected, scores=scores))
    return dict(batch=name, summary=summary, changed=changed, trials=trials,
                controls=dict(count=len(controls), errors=[r for r in controls
                                                           if r["wrong_lock"] or r["unexpected_cast"]]))


def stress(n):
    """Drop frames without rewriting timestamps or adding future information."""
    session = Session(ROOT / BATCHES[-1])
    cfg = session.tracker_config()
    task = session.tasks[n - 1]
    item = load_json(session.path / f"trial_{n:03d}.json")
    rows = item["rows"]

    def cast(subset):
        score = model_events.assess(task, dict(item, rows=subset), cfg, rule=RULES[-1])
        return score["cast_s"] if score["timely"] else None

    periodic = {period: [cast([r for i, r in enumerate(rows) if i % period != offset])
                         for offset in range(period)] for period in (2, 3, 4, 5, 10)}
    opportunities = [i for i, r in enumerate(rows) if r["t"] < joint.WAIT_S]
    failures = [i for i in opportunities if cast(rows[:i] + rows[i+1:]) is None]
    return dict(removed_one_at_a_time=len(opportunities), failed_indices=failures,
                periodic_cast_s=periodic)


def prior():
    cfg, cases = history.sessions()
    previous, current = [history.run(cases, dict(cfg, rule=v), joint.VOICE_S) for v in RULES]
    return dict(n=len(current), results=Counter(r.result for r in current),
                changes=[[a.phase, a.number] for a, b in zip(previous, current, strict=True)
                         if a != b])


def main():
    data = dict(mixed=[compare(name) for name in BATCHES], prior=prior(),
                stress={n: stress(n) for n in (16, 22)})
    print(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
