"""Create a compact grading dataset from the five local batches.

The compact table has no camera, 3D landmarks, frame times, identity,
study prompts, recorded actions or raw filesystem information. It is still
derived from one person's hand poses. Keep the course repository private.
"""
from pathlib import Path
import json
import argparse

from gesture_lab import joint, mixed_data as md, training_review, onset_model as om
from gesture_lab.session import load_json
from .compare import development,ROOT
from .retrospective import NAME,check_index

GROUPS={"train_desk":"A","train_angle":"B","train_light":"C","val":"V","test":"H"}


def build():
    signature=check_index()
    rows=[]
    def add(group,i,truth,x):
        if x is None:
            raise ValueError(f"未找到 {group} {i} 的候选窗。")
        rows.append(dict(group=GROUPS[group],trial=i,target=truth,x=x.tolist()))
    def first(item,cfg):
        window=training_review.review_item(item,cfg)["window"]
        if not window:
            return None
        return om.vector(item["rows"][window["start"]:window["stop"]],item["width"],item["height"],cfg)
    for s in development():
        if s.include or s.phase=="val":
            x=first(s.item,s.cfg) if s.phase=="val" else s.x
            add(s.phase,s.item["trial"],s.task.skill,x)
    session=md.Session(md.ROOT/NAME)
    cfg=session.tracker_config()
    meta=load_json(ROOT/"work/联动规划/独立测试/成绩.json")
    for n,task in enumerate(session.tasks,1):
        if task.key in joint.CAL:continue
        path=session.path/f"trial_{n:03d}.json"
        from hashlib import sha256
        if sha256(path.read_bytes()).hexdigest()!=meta["inputs"][path.name]:
            raise ValueError("旧测试记录不一致。")
        add("test",n,task.skill,first(load_json(path),cfg))
    return dict(schema=om.VERSION,algorithm=signature,classes=list(om.CLASSES),
                features=list(om.FEATURES),rows=rows)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    out=p.parse_args().out
    table=build()
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as f:
        json.dump(table,f,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        f.write("\n")
    from hashlib import sha256
    print(len(table["rows"]),sha256(out.read_bytes()).hexdigest())


if __name__=="__main__":
    main()
