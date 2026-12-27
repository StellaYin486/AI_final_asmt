"""One-command training and scoring with no camera, game, network or original sessions."""
from collections import Counter
from hashlib import sha256
import json
import argparse
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits
from sklearn.metrics import confusion_matrix, f1_score
from gesture_lab import onset_model as om
from ai_backend.personal_model import load_model

DATA=Path(__file__).resolve().parent/"data/onsets-v1.json"
ARTIFACT_SHA="c71e88f6406fac951915d1bb7dc6e8216f0bc5389389462413b6c0b9a9e0bf7d"
TRAIN=("A","B","C")


def read_features():
    data=DATA.read_bytes()
    if sha256(data).hexdigest()!=ARTIFACT_SHA:
        raise ValueError("课程数据摘要不匹配。")
    table=json.loads(data)
    if (table["schema"]!=om.VERSION or table["classes"]!=list(om.CLASSES)
            or table["features"]!=list(om.FEATURES)):
        raise ValueError("特征版本或类别顺序错误。")
    rows=table["rows"]
    if Counter(r["group"] for r in rows)!=Counter(A=29,B=29,C=29,V=30,H=40):
        raise ValueError("数据划分不符合实验记录。")
    if len(set((r['group'],r['trial']) for r in rows))!=len(rows):
        raise ValueError("检测到重复动作。")
    x=np.array([r["x"] for r in rows],dtype=float)
    y=np.array([r["target"] for r in rows])
    groups=np.array([r["group"] for r in rows])
    if (x.shape!=(157,24) or not np.isfinite(x).all()
            or not set(y)==set(om.CLASSES) or len(np.unique(x,axis=0))!=len(rows)):
        raise ValueError("存在异常特征或完全重复的向量。")
    return rows,x,y,groups


def score(truth,prediction):
    cm=confusion_matrix(truth,prediction,labels=om.CLASSES)
    if int(cm.sum())!=len(truth):
        raise ValueError("出现未知类别。")
    return dict(correct=int(np.trace(cm)),n=len(truth),accuracy=float(np.mean(truth==prediction)),
                macro_f1=float(f1_score(truth,prediction,labels=om.CLASSES,
                                        average="macro",zero_division=0)),matrix=cm.tolist())


def run(out=None):
    rows,x,y,g=read_features()
    train=np.isin(g,TRAIN)
    if out:
        out.mkdir(parents=True,exist_ok=False)
    stats=dict(classes=list(om.CLASSES),features=24,training=87,groups=list(TRAIN),models={})
    for key in om.MODELS:
        preds=np.empty_like(y)
        for held in TRAIN:
            fit=train & (g!=held)
            if fit.sum()!=58 or (g==held).sum()!=29:
                raise ValueError("分组训练规模错误")
            # Fit normalization inside each fold with the training batches only.
            clf=om.new_pipeline(key).fit(x[fit],y[fit].tolist())
            preds[g==held]=clf.predict(x[g==held])
        model=om.new_pipeline(key).fit(x[train],y[train].tolist())
        preds[g=="V"]=model.predict(x[g=="V"])
        info=dict(out_of_fold=score(y[train],preds[train]),validation=score(y[g=="V"],preds[g=="V"]))
        if out:
            om.save(model,key,out)
            if not np.array_equal(om.load(out,key).predict(x[g!="H"]),model.predict(x[g!="H"])):
                raise ValueError("训练产物重载后预测改变。")
        if key=="svm":
            # Historical batch is scored only on the chosen pipeline.
            preds[g=="H"]=model.predict(x[g=="H"])
            info["historical_replay"]=score(y[g=="H"],preds[g=="H"])
            shipped=load_model()
            same=shipped.predict(x)==model.predict(x)
            if not same.all():
                raise ValueError("重训模型与部署模型预测不一致，请检查数据与环境。")
            info["refit_matches_deployment"]=int(same.sum())
        stats["models"][key]=info
    if out:
        (out/"metrics.json").write_text(json.dumps(stats,indent=2,ensure_ascii=False),encoding="utf8")
    return stats


def main():
    p=argparse.ArgumentParser(description="仅用 24 维特征从零训练并复验。H 为已查看过的历史测试集。")
    p.add_argument("--out",type=Path,help="可选，保存至新目录，不能覆盖原模型。")
    args=p.parse_args()
    with threadpool_limits(limits=1):
        report=run(args.out)
    for key,stats in report["models"].items():
        for where,tag in (("out_of_fold","训练分批留出"),("validation","新时段验证"),("historical_replay","旧测试回放")):
            if where in stats:
                x=stats[where]
                print(f"{key:10} {tag}   {x['correct']}/{x['n']}   macro-F1 {x['macro_f1']:.3f}")
    print("重训 SVM 与部署版对全部 157 个窗口的预测一致。此项只检查复现，不计为预测准确率。")


if __name__=="__main__":
    main()
