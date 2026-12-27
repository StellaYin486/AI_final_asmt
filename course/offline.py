"""One-file offline model inspector. Ships no game assets or camera coordinates."""
import argparse
import json
from pathlib import Path
from ai_backend.personal_model import load_model
from .reproduce import read_features

HERE=Path(__file__).resolve().parent


def export():
    pipeline=load_model()
    model=pipeline[-1]
    scaler=pipeline[0]
    data,x,_,g=read_features()
    train=x[(g!="V") & (g!="H")]
    if model.kernel!="rbf" or model.break_ties or len(model.classes_)!=5:
        raise ValueError("本演示只支持当前五分类 RBF 管线。")
    return dict(mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),
                lo=train.min(axis=0).tolist(),hi=train.max(axis=0).tolist(),
                gamma=model._gamma, classes=model.classes_.tolist(),
                support=model.support_vectors_.tolist(),
                counts=model.n_support_.tolist(),coef=model.dual_coef_.tolist(),
                bias=model.intercept_.tolist(),
                rows=[s for s in data if s["group"] in ("V","H")])


def write(dest):
    payload=json.dumps(export(),separators=(",",":"),ensure_ascii=False,allow_nan=False)
    template=(HERE/"offline.template.html").read_text(encoding="utf-8")
    if template.count("/*EXPERIMENT*/")!=1:
        raise ValueError("缺少数据占位")
    output=template.replace("/*EXPERIMENT*/",payload)
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(output,encoding="utf-8")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("html",type=Path)
    write(ap.parse_args().html)
