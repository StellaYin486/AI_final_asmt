"""Replay the trained gate against the same development actions, never select a test batch."""
import argparse
from collections import Counter
from pathlib import Path
import json

from threadpoolctl import threadpool_limits
from gesture_lab import (joint, model_events, onset_model, train_onsets,
                         validate_onsets, mixed_data)
from gesture_lab.session import load_json
from ai_backend.personal_model import Onset, DIGEST, load_model

ROOT = Path(__file__).resolve().parent.parent
REVIEW = ROOT / "work/联动规划/起手模型/复核决定.json"
VALIDATION = "20261224T070946506017Z_val_02567174"


def development():
    yield from train_onsets.reviewed(REVIEW)
    session, cfg = validate_onsets.checked_session(mixed_data.ROOT / VALIDATION)
    for n, task in enumerate(session.tasks, 1):
        if task.key in joint.CAL:
            continue
        item = load_json(session.path / f"trial_{n:03}.json")
        yield train_onsets.Sample("val", task, item, cfg, False, [], None)


class CausalReplay:
    """Replay from the preceding observations up to the proposed timestamp only.

    This adapter lets us reuse the original frozen scorer unchanged. It never
    calls the classifier with the prompt, the proposal label or a future row.
    """
    def __init__(self, model, args, rows):
        self.gate = Onset(model, *args)
        self.rows = iter(rows)
        self.votes = []

    def __call__(self, history):
        t = history[-1]["t"]
        for row in self.rows:
            if row["t"] > t:
                raise ValueError("候选帧未出现在输入序列中。")
            p = self.gate.observe(row)
            if row["t"] == t:
                self.votes.append(dict(t=p.t, raw=p.raw, label=p.label, held=p.held, n=p.frames))
                return self.gate(history)
        raise ValueError("候选时间不在输入范围内。")


def compare_one(model, s, stride):
    sample = dict(s.item, rows=s.item["rows"][::stride])
    gate = CausalReplay(model, s.args(), sample["rows"])
    methods = {"rule":None, "single":onset_model.gate(model, *s.args()), "svm":gate}
    scores = {name:model_events.assess(s.task, sample, s.cfg, classifier, rule=joint.VERSION)
              for name, classifier in methods.items()}
    return dict(phase=s.phase, trial=sample["trial"], action=s.task.key,
                label=s.task.skill, expected=s.task.expected, cancel=s.task.cancel,
                stride=stride, votes=gate.votes, scores=scores)


def summarize(records):
    counts = {}
    for row in records:
        split = "validation" if row["phase"] == "val" else "training"
        for mode, result in row["scores"].items():
            key = f"{split}/{row['stride']}/{mode}"
            c = counts.setdefault(key, Counter())
            c["n"] += 1
            c["expected"] += int(bool(row["expected"]))
            c["locks"] += int(row["label"] != "other")
            for tag in ("correct_lock","wrong_lock","timely","wrong_cast","duplicate",
                        "active_cancel","held","blue_sign","blue_stopped","blue_ended"):
                c[tag] += int(result[tag])
            c["unwanted"] += int(not row["expected"] and result["cast"] is not None)
            c["missed"] += int(bool(row["expected"]) and not result["cast"])
            c["changed"] += int(result != row["scores"]["rule"])
    return counts


def run(strides=(1,2)):
    model = load_model()
    data = list(development())
    rows = [compare_one(model, sample, stride) for stride in strides for sample in data]
    return dict(schema="dev-joint3-1", rule=joint.VERSION, model_sha256=DIGEST,
                validation=VALIDATION, totals=summarize(rows), actions=rows)


def main():
    parser = argparse.ArgumentParser(description="只比较训练和开发验证记录，不读独立测试集。")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--native-only", action="store_true")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        result = run((1,) if args.native_only else (1,2))
    for key, c in result["totals"].items():
        print(f"{key:24} 锁定 {c['correct_lock']}/{c['locks']} 按时 {c['timely']}/{c['expected']}"
              f" 误放 {c['unwanted']}/{c['n']-c['expected']} 错招 {c['wrong_cast']} 变化 {c['changed']}")
    for row in result["actions"]:
        if row["scores"]["rule"] != row["scores"]["svm"]:
            print("差异",row["phase"],row["trial"],row["stride"],row["action"],row["votes"][:2])
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False, allow_nan=False)


if __name__ == "__main__":
    main()
