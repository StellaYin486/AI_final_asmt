"""Reviewed training windows and leave-one-recording-batch-out comparison.

Run from the project root with --review PATH --out NEW_DIRECTORY.
No camera, validation/test discovery, game connection or model deployment.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import joblib
import numpy as np
import sklearn
from sklearn.metrics import confusion_matrix, f1_score
from threadpoolctl import threadpool_limits

from . import model_events, onset_model as om, training_audit as qa, training_review
from .mixed_data import ROOT, Task
from .session import load_json


@dataclass
class Sample:
    phase: str
    task: Task
    item: dict
    cfg: dict
    include: bool
    rows: list
    x: np.ndarray | None

    def args(self):
        return self.item["width"], self.item["height"], self.cfg


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reviewed(path, root=ROOT):
    """Rebuild the index, match all actions and verify raw file digests before fitting."""
    review = load_json(path)
    if (review["schema"] != "reviewed-onsets-1" or review["split"] != "train"
            or not review.get("reviewer") or len(review["sessions"]) != len(qa.TRAIN)):
        raise ValueError("需要已复核的三批正式训练清单")
    paths = []
    for s in review["sessions"]:
        name = s["id"]
        if (not name or name in (".", "..") or Path(name).name != name
                or (root / name).is_symlink() or s["phase"] not in qa.TRAIN):
            raise ValueError("只允许本地正式训练批次")
        paths.append(root / name)
    rebuilt = training_review.build(paths)
    for key in ("indexing", "actions", "candidates"):
        if rebuilt[key] != review[key]:
            raise ValueError("起手索引不匹配")
    samples = []
    for expected, actual, folder in zip(rebuilt["sessions"], review["sessions"], paths, strict=True):
        if expected["id"] != actual["id"] or expected["phase"] != actual["phase"]:
            raise ValueError("训练批次顺序或名称不匹配")
        session, cfg = qa.checked_training(folder)
        for source, row in zip(expected["items"], actual["items"], strict=True):
            if any(row[k] != source[k] for k in ("trial", "prompt", "intended", "window")):
                raise ValueError("复核标签或时间窗口与原始记录不符")
            if row["review"] not in ("include", "hold") or (row["review"] == "hold" and not row["note"]):
                raise ValueError("每项均需复核，单列动作需说明原因")
            include = row["review"] == "include"
            index = source["trial"]
            path = folder / f"trial_{index:03d}.json"
            if digest(path) != row["sha256"]:
                raise ValueError(f"原始记录已变化，需重新复核 {path.name}")
            item = load_json(path)
            w = source["window"]
            rows = item["rows"][w["start"]:w["stop"]] if w else []
            x = om.vector(rows, item["width"], item["height"], cfg)
            if (w or include) and x is None:
                raise ValueError(f"纳入训练或待比较的窗口无有效特征 {path.name}")
            samples.append(Sample(session.phase, session.tasks[index-1], item, cfg, include, rows, x))
    if Counter(s.task.skill for s in samples if s.include) != review["fit_counts"]:
        raise ValueError("纳入数量与清单不符")
    return samples


def folds(samples):
    for phase in qa.TRAIN:
        train = [s for s in samples if s.phase != phase and s.include]
        held = [s for s in samples if s.phase == phase]  # include all holds in event replay
        if (set(s.task.skill for s in train) != set(om.CLASSES)
                or not any(s.include for s in held)):
            raise ValueError("该轮缺少完整的训练类别或评分样本")
        yield phase, train, held


def fit(name, samples):
    if any(not s.include for s in samples):
        raise ValueError("单列样本不可参与训练")
    return om.new_pipeline(name).fit(np.stack([s.x for s in samples]), [s.task.skill for s in samples])


def replay(sample, model=None):
    gate = om.gate(model, *sample.args()) if model is not None else None
    return model_events.assess(sample.task, sample.item, sample.cfg, gate,
                               rule=model_events.V1_RULE)


def compare(samples):
    results, splits = [], {}
    for phase, train, held in folds(samples):
        splits[phase] = dict(fit=Counter(s.task.skill for s in train),
                             score=Counter(s.task.skill for s in held if s.include), replay=len(held))
        models = {name: fit(name, train) for name in om.MODELS}
        for s in held:
            r = dict(phase=phase, trial=s.item["trial"], prompt=s.task.key, truth=s.task.skill,
                     expected=s.task.expected, cancel=s.task.cancel, include=s.include,
                     onset={}, events={"rule": replay(s)})
            for name, model in models.items():
                r["onset"][name] = None if s.x is None else str(model.predict(s.x[None, :])[0])
                r["events"][name] = replay(s, model)
            results.append(r)
    return results, splits


def classification(records, name):
    truth = [r["truth"] for r in records]
    pred = [r["onset"][name] for r in records]
    cm = confusion_matrix(truth, pred, labels=om.CLASSES)
    if cm.sum() != len(records):
        raise ValueError("分类结果中含未知类别或缺失值")
    n = int(cm.trace())
    return dict(n=len(records), correct=n, accuracy=n/len(records),
                macro_f1=float(f1_score(truth, pred, labels=om.CLASSES, average="macro", zero_division=0)),
                matrix=cm.tolist(), recall={k: float(cm[i, i] / cm[i].sum()) if cm[i].sum() else None
                                            for i, k in enumerate(om.CLASSES)})


def event_summary(records, name):
    events = [r["events"][name] for r in records]
    keys = ("correct_lock", "wrong_lock", "timely", "wrong_cast", "early", "late", "duplicate",
            "held", "active_cancel", "protected_cancel", "blue_sign", "blue_stable", "blue_ended",
            "blue_stopped", "incomplete")
    out = {key: sum(bool(e[key]) for e in events) for key in keys}
    out["wrong_skill"] = sum(bool(r["expected"] and e["wrong_cast"]) for r, e in zip(records, events))
    out["unwanted"] = out["wrong_cast"] - out["wrong_skill"]
    deltas = [1000*(e["lock_s"] - r["events"]["rule"]["lock_s"])
              for r, e in zip(records, events) if e["correct_lock"] and r["events"]["rule"]["correct_lock"]]
    out.update(shared_locks=len(deltas), delayed=sum(t > 1e-6 for t in deltas),
               max_delay_ms=max(deltas, default=None))
    out["skills"] = {}
    for label in om.CLASSES:
        pairs = [(r, e) for r, e in zip(records, events) if r["truth"] == label]
        out["skills"][label] = dict(n=len(pairs), locked=sum(e["correct_lock"] for r, e in pairs),
                                    expected=sum(r["expected"] is not None for r, e in pairs),
                                    timely=sum(e["timely"] for r, e in pairs))
    return out


def summarize(records):
    main = [r for r in records if r["include"]]
    extra = [r for r in records if r["onset"][om.MODELS[0]] is not None]
    scores = {name: dict(main=classification(main, name), all_windows=classification(extra, name),
                         folds={p: classification([r for r in main if r["phase"] == p], name)
                                for p in qa.TRAIN}) for name in om.MODELS}
    counts = dict(actions=len(records), included=len(main), windows=len(extra),
                  target=sum(r["truth"] != "other" for r in records),
                  expected=sum(r["expected"] is not None for r in records),
                  cancel=sum(r["cancel"] for r in records),
                  holds=sum(r["truth"] != "other" and not (r["expected"] or r["cancel"]) for r in records),
                  steering=sum(r["prompt"] in ("blue_left", "blue_right") for r in records),
                  stationary=sum(r["prompt"] == "blue_center" for r in records))
    events = {name: event_summary(records, name) for name in ("rule", *om.MODELS)}
    return dict(counts=counts, scores=scores, events=events)


def benchmark(model, samples, repeats=3):
    """One in-memory prediction per call. No frame acquisition, training or disk I/O."""
    def measure(s):
        start = perf_counter_ns()
        x = om.vector(s.rows, *s.args())
        middle = perf_counter_ns()
        model.predict(x[None, :])
        end = perf_counter_ns()
        return middle-start, end-middle, end-start
    for s in samples[:10]:
        measure(s)
    ms = np.array([measure(s) for _ in range(repeats) for s in samples]) / 1e6
    result = dict(n=len(ms), warmup=10)
    for key, col in zip(("vector", "predict", "total"), ms.T):
        result[key] = dict(p50_ms=float(np.median(col)), p95_ms=float(np.percentile(col, 95)))
    return result


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)+"\n", encoding="utf-8")


def verify(directory, samples):
    """Only for trusted local output. Prediction identity checks serialization, not accuracy."""
    report = load_json(directory/"metrics.json")
    x = np.stack([s.x for s in samples if s.include])
    for name in om.MODELS:
        card = report["models"][name]
        if digest(directory/f"{name}.joblib") != card["sha256"]:
            raise ValueError(f"{name} 文件摘要不符")
        model = om.load(directory, name)
        if model.predict(x).tolist() != card["roundtrip_predictions"]:
            raise ValueError(f"{name} 重载预测不一致")
    print(f"重载检查通过，每个模型均复现 {len(x)} 个预测")


def run(review, output):
    if output.exists():
        raise ValueError("输出已存在，请选择新的目录名")
    samples = reviewed(review)
    results, splits = compare(samples)
    report = summarize(results)
    report.update(version=om.VERSION, rule=model_events.V1_RULE, seed=om.SEED, labels=om.CLASSES,
                  features=om.FEATURES, splits=splits, review_sha256=digest(review),
                  env=dict(python=platform.python_version(), numpy=np.__version__,
                           sklearn=sklearn.__version__, joblib=joblib.__version__, cpu=platform.machine()),
                  models={})
    main = [s for s in samples if s.include]
    x = np.stack([s.x for s in main])
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp)/"candidate"
        dest.mkdir(mode=0o700)
        for name in om.MODELS:
            model = fit(name, main)
            om.save(model, name, dest)
            report["models"][name] = dict(sha256=digest(dest/f"{name}.joblib"),
                                           estimator=repr(model[-1]), latency=benchmark(model, main),
                                           roundtrip_predictions=model.predict(x).tolist())
        write_json(dest/"predictions.json", results)
        write_json(dest/"metrics.json", report)
        verify(dest, samples)
        dest.rename(output)
    print(output)


def main():
    parser = argparse.ArgumentParser(description="按批次对比三种起手模型，仅读取已复核训练记录")
    parser.add_argument("--review", required=True, type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--out", type=Path, help="新的本地候选目录")
    actions.add_argument("--verify", type=Path, help="仅载入本机可信的自训练结果")
    opts = parser.parse_args()
    try:
        with threadpool_limits(limits=1):
            if opts.out:
                run(opts.review, opts.out)
            else:
                if load_json(opts.verify/"metrics.json")["review_sha256"] != digest(opts.review):
                    raise ValueError("复核版本不匹配")
                verify(opts.verify, reviewed(opts.review))
    except (KeyError, ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
