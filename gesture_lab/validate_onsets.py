"""Evaluate one complete formal validation session against the saved v1 candidates.

No fitting, threshold search, camera, game or automatic test-set discovery.
"""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from threadpoolctl import threadpool_limits

from . import model_events, onset_model as om, train_onsets as training, training_review
from .mixed_data import CAL, FORMAL_SCHEDULE, ROOT, Session
from .session import load_json

V1 = ROOT.parent / "联动规划" / "起手模型" / "v1"
NAMES = ("rule", *om.MODELS)


def checked_session(folder):
    folder = Path(folder).resolve()
    if folder.parent != ROOT.resolve() or (folder / "exclusion.json").exists():
        raise ValueError("需要指定正式记录目录下未归档的验证批次")
    meta = load_json(folder / "session.json")
    if (meta["split"], meta["phase"], meta["rule"], meta["schedule_id"]) != (
            "val", "val", model_events.V1_RULE, FORMAL_SCHEDULE):
        raise ValueError("只读取 v1 实验对应的 formal-2 验证批次")
    session = Session(folder)
    cfg = session.tracker_config()
    if not session.done or not cfg["ready"] or not cfg["valid"]:
        raise ValueError("批次未完成或校准无效")
    return session, cfg


def candidates():
    # Only local v1 models from the reviewed, training-only batches.
    card = load_json(V1 / "metrics.json")
    if (card["version"] != om.VERSION or card["rule"] != model_events.V1_RULE or
            card["review_sha256"] != training.digest(V1.parent / "复核决定.json")):
        raise ValueError("候选版本、规则或训练复核记录已变化")
    ids = {name: training.digest(V1 / f"{name}.joblib") for name in om.MODELS}
    if any(key != card["models"][name]["sha256"] for name, key in ids.items()):
        raise ValueError("候选文件摘要已变化")
    return {name: om.load(V1, name) for name in om.MODELS}, ids


def percentiles(values):
    if not values:
        return {"n": 0}
    p50, p95 = np.percentile(values, [50, 95])
    return {"n": len(values), "p50_ms": float(p50), "p95_ms": float(p95)}


def evaluate_trial(item, task, cfg, models):
    # Freeze the first seven-frame sample before scoring. Missing windows
    # affect coverage; they never exclude a trial from end-to-end replay.
    window = training_review.review_item(item, cfg)["window"]
    rows = item["rows"][window["start"]:window["stop"]] if window else []
    args = item["width"], item["height"], cfg
    x = om.vector(rows, *args)
    out = dict(trial=item["trial"], title=task.title, prompt=task.key, truth=task.skill,
               expected=task.expected, cancel=task.cancel, window=window, cues=item["cues"],
               onset={}, events={}, votes={}, same_as_live={}, quality=item["quality"])
    for name in NAMES:
        votes, gate = [], None
        if name != "rule":
            model = models[name]
            out["onset"][name] = None if x is None else str(model.predict(x[None, :])[0])
            classifier = om.gate(model, *args)

            def gate(history):
                label = classifier(history)
                votes.append(dict(t=history[-1]["t"], n=len(history), label=label))
                return label

        result = model_events.assess(task, item, cfg, gate, rule=model_events.V1_RULE)
        events, _ = model_events._replay(item, cfg, None if name == "rule" else classifier,
                                         rule=model_events.V1_RULE)
        out["same_as_live"][name] = events == item["events"]
        out["events"][name] = result
        out["votes"][name] = votes
        if result["timely"]:
            # The second prompt invites opening or turning. Void instead
            # has a mandatory seal hold that starts at the lock.
            ref = result["lock_s"] if task.skill == "void" else item["cues"][1]
            result["response_ms"] = 1000 * (result["cast_s"] - ref)
    if not out["same_as_live"]["rule"]:
        raise ValueError(f"现场规则和逐帧复现不一致，需复查第 {item['trial']} 项")
    return out, training.Sample("val", task, item, cfg, False, rows, x)


def evaluate(folder):
    session, cfg = checked_session(folder)
    models, ids = candidates()
    records, windows = [], []
    inputs = {"session.json": training.digest(session.path / "session.json")}
    times = {"detect_ms": [], "decision_ms": []}
    counts = Counter()
    for n, task in enumerate(session.tasks, 1):
        file = session.path / f"trial_{n:03d}.json"
        inputs[file.name] = training.digest(file)
        if task.key in CAL:
            continue
        item = load_json(file)
        result, sample = evaluate_trial(item, task, cfg, models)
        records.append(result)
        if sample.x is not None:
            windows.append(sample)
        for row in item["rows"]:
            counts[row["count"]] += 1
            for field in times:
                if field in row:
                    times[field].append(row[field])
    scored = [r for r in records if r["onset"][om.MODELS[0]] is not None]
    stats = dict(session=session.path.name, rule=model_events.V1_RULE, models=ids, calibration=cfg,
                 actions=len(records), windows=len(scored), frames=dict(counts),
                 expected=sum(r["expected"] is not None for r in records),
                 lock_targets=sum(r["truth"] != "other" for r in records),
                 labels=om.CLASSES, inputs=inputs, events={}, onset={}, benchmark={},
                 latency={k: percentiles(v) for k, v in times.items()})
    for name in NAMES:
        results = training.event_summary(records, name)
        results["identical_to_live"] = sum(r["same_as_live"][name] for r in records)
        results["missed"] = [r["trial"] for r in records if r["expected"] and not r["events"][name]["cast"]]
        results["lock_ms"] = percentiles([1000*r["events"][name]["lock_s"] for r in records
                                           if r["events"][name]["correct_lock"]])
        for skill in om.CLASSES[:-1]:
            results["skills"][skill]["response"] = percentiles(
                [r["events"][name]["response_ms"] for r in records
                 if r["truth"] == skill and r["events"][name]["timely"]])
        stats["events"][name] = results
        if name != "rule" and windows:
            stats["onset"][name] = training.classification(scored, name)
            stats["benchmark"][name] = training.benchmark(models[name], windows)
    return stats, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("请指定一个尚不存在的输出目录")
    with threadpool_limits(limits=1):
        stats, records = evaluate(args.session)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        dest = Path(tmp) / "val"
        dest.mkdir(mode=0o700)
        training.write_json(dest / "metrics.json", stats)
        training.write_json(dest / "predictions.json", records)
        dest.rename(args.out)
    for name in NAMES:
        e = stats["events"][name]
        print(name, "timely", e["timely"], "/", stats["expected"], "missed", e["missed"],
              "unwanted", e["unwanted"], "wrong skill", e["wrong_skill"])


if __name__ == "__main__":
    main()
