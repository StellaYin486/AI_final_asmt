"""One fixed retrospective replay of the original test batch, which has been seen before.

No parameter selection, fitting, writing over results, or claiming fresh live evidence.
"""
import argparse
from pathlib import Path
import json

from threadpoolctl import threadpool_limits
from gesture_lab import (joint, model_events, onset_model as om, mixed_data as md,
                         train_onsets as tr, training_review)
from gesture_lab.session import load_json
from ai_backend import personal_model as pm
from .compare import CausalReplay, ROOT

INDEX = ROOT / "course/algorithm-v1.json"
NAME = "20261224T073632506754Z_test_f6385874"
REPORT = ROOT / "work/联动规划/独立测试"


def check_index():
    manifest=load_json(INDEX)
    for name,expected in manifest["sha256"].items():
        if tr.digest(ROOT/name)!=expected:
            raise ValueError(f"文件与固定方案不一致 {name}。请保持历史评估版本独立。")
    return tr.digest(INDEX)


def run():
    version=check_index()
    model=pm.load_model()
    previous=load_json(REPORT/"成绩.json")
    freeze=load_json(REPORT/(NAME+"_freeze.json"))
    folder=md.ROOT/NAME
    if (freeze["classify"] is not None or freeze["rule"]!=joint.VERSION
            or freeze["metadata_sha256"]!=tr.digest(folder/"session.json")
            or previous["batch"]!=NAME
            or previous["freeze_sha256"]!=tr.digest(REPORT/(NAME+"_freeze.json"))):
        raise ValueError("独立测试的原始配置不符。")
    session=md.Session(folder)
    cfg=session.tracker_config()
    if (not session.done or session.phase!=session.meta["split"] or session.phase!="test"
            or not cfg["ready"] or not cfg["valid"] or len(session.tasks)!=43):
        raise ValueError("独立测试未完成。")
    records=[]
    for i,task in enumerate(session.tasks,1):
        path=folder/f"trial_{i:03d}.json"
        if tr.digest(path)!=previous["inputs"][path.name]:
            raise ValueError("试次文件与原记录不一致。")
        if task.key in joint.CAL:
            continue
        item=load_json(path)
        args=item["width"],item["height"],cfg
        win=training_review.review_item(item,cfg)["window"]
        x=om.vector(item["rows"][win["start"]:win["stop"]],*args) if win else None
        replay,_=model_events._replay(item,cfg,None)
        if replay!=item["events"]:
            raise ValueError(f"原规则无法复现第 {i} 项。")
        stream=CausalReplay(model,args,item["rows"])
        scores={name:model_events.assess(task,item,cfg,gate,rule=joint.VERSION)
                for name,gate in (("rule",None),("svm",stream))}
        records.append(dict(trial=i, key=task.key, truth=task.skill, expected=task.expected,
                            window=win, onset={"svm":str(model.predict(x[None,:])[0]) if x is not None else None},
                            proposals=stream.votes, events=scores))
    valid=[r for r in records if r["onset"]["svm"] is not None]
    changes=[r["trial"] for r in records if r["events"]["rule"]!=r["events"]["svm"]]
    return dict(analysis="retrospective-only", session=NAME, signature=version, model=pm.DIGEST,
                classes=list(om.CLASSES), n=len(records), expected=sum(bool(r["expected"]) for r in records),
                onset=tr.classification(valid,"svm") if valid else None,
                events={key:tr.event_summary(records,key) for key in ("rule","svm")},
                changed=changes, trials=records)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    with threadpool_limits(limits=1):
        data=run()
    print("旧测试回放，不能作为新版独立真人评估。")
    print("首窗",data["onset"])
    for key in ("rule","svm"):
        stats=data["events"][key]
        print(key,"锁定",stats["correct_lock"],"按时",stats["timely"],"误放",stats["unwanted"],
              "错招",stats["wrong_skill"],"变慢",stats["delayed"])
    print("发生变化的动作编号",data["changed"])
    if args.out:
        with args.out.open("x",encoding="utf-8") as f:
            json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)


if __name__=="__main__":
    main()
