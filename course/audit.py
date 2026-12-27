"""Inspect only post-decision records. No access to models, game input or cameras."""
import argparse
from collections import defaultdict
from pathlib import Path
import csv
import json
import re
import statistics

from .session import TRIALS
from ai_backend.gesture_link import NAMES, POWER_MS
from ai_backend.personal_model import DIGEST, MODE
from gesture_lab.joint import VERSION


def load(path):
    lines = (Path(path) / "course.jsonl").read_text(encoding="utf-8").splitlines()
    meta, *items = [json.loads(line) for line in lines]
    if (meta.get("kind")!="meta" or meta.get("model")!=MODE or meta.get("version")!=1
            or meta.get("digest")!=DIGEST or meta.get("rule")!=VERSION
            or meta.get("source") not in ("training-replay","camera")):
        raise ValueError("缺少当前课程模型的可靠来源标记。")
    if any(b["unix_ms"] < a["unix_ms"] for a,b in zip(items,items[1:])):
        raise ValueError("时间戳逆序，请检查时钟。")
    return meta,items


def pct(xs):
    if not xs:
        return None
    xs=sorted(xs)
    index=(len(xs)-1)*.95
    low=int(index)
    high=min(len(xs)-1,low+1)
    return dict(n=len(xs),p50=round(statistics.median(xs),3),
                p95=round(xs[low]+(xs[high]-xs[low])*(index-low),3))


def game_log(path):
    rows=[]
    probe=Path(path)/"probe.log"
    for line in (probe.read_text(encoding="utf-8").splitlines() if probe.is_file() else []):
        if " manualGesture " not in line or " utcMs=" not in line:
            continue
        rec=dict(re.findall(r"(\w+)=([^\s]+)",line))
        rows.append(dict(ms=int(rec["utcMs"]),state=rec["state"],skill=rec.get("skill",""),
                         shots=int(rec.get("shots",0))))
    if not rows and (Path(path)/"course-video.csv").is_file():
        with (Path(path)/"course-video.csv").open(encoding="utf-8") as stream:
            index=csv.reader(stream)
            next(index)
            for m in index:
                rows.append(dict(ms=int(m[0]),state=m[4],skill=m[5],shots=int(m[6])))
    return rows


def motion_ok(frames, kind):
    axes=[(r["t"],r["event"]) for r in frames if r["event"] and r["event"]["event"]=="axis"]
    if not axes:
        return False
    # Direction reversal can be mirrored. Verify both signs and then at least
    # 0.25 s of continuous, tracked zero, with no later deliberate turn.
    signs=set()
    zero=previous=None
    peak=0.
    for t,e in axes:
        if previous is not None and t-previous>.100001:
            zero=None
        previous=t
        x=e["axis"]
        if e["tracked"] and x:
            signs.add(1 if x>0 else -1)
            peak=0.
        if e["tracked"] and x==0:
            zero=zero if zero is not None else t
            peak=max(peak,t-zero)
        else:
            zero=None
    if kind=="still":
        return not signs and peak>=.50
    return len(signs)==2 and peak>=.25


def mark(trial, wire, frames, reason):
    lock=next((e for e in wire if e[0]=="LOCK"),None)
    cast=next((e for e in wire if e[0]=="CAST"),None)
    cancels=[r["event"] for r in frames if r["event"] and r["event"]["event"]=="cancel"]
    name=trial.check
    if name in ("other","timeout"):
        if (lock or cast or len(frames)<8 or frames[-1]["t"]<3.70
                or reason not in ("本轮超时","本轮结束")):
            return False
        if name=="other":
            return sum(r["count"]==1 for r in frames)>=8
        return all(not r["count"] for r in frames)
    if name=="cancel":
        return bool(lock and lock[1]=="void" and not cast and cancels and ["CANCEL"] in wire and
                    cancels[-1]["reason"]=="released")
    if not cast or cast[1]!=trial.expected:
        return False
    if name in ("quick","full"):
        return (int(cast[3])>=POWER_MS["purple"])==(name=="full")
    if name in ("steer","still"):
        return any(e[0]=="END" for e in wire) and motion_ok(frames,name)
    return True


def analyze(folder):
    meta, lines=load(folder)
    records=defaultdict(list)
    for r in lines:
        records[r["number"]].append(r)
    if list(records)!=list(range(1,len(records)+1)):
        raise ValueError("轮次缺失。")
    game=game_log(folder)
    result=[]
    for n,rows in records.items():
        frames=[r for r in rows if r["kind"]=="frame"]
        sent=[r for r in rows if r["kind"]=="wire"]
        wire=[e["body"].split() for e in sent]
        close=[r for r in rows if r["kind"]=="close"]
        reason=close[-1]["reason"] if close else "记录中断"
        locks=[r for r in frames if r["event"] and r["event"]["event"]=="lock"]
        casts=[r for r in sent if r["body"].startswith("CAST ")]
        confirmed=[w[1] for w in wire if w[0]=="LOCK"]
        if (not wire or wire[0]!=["READY"] or len(close)!=1 or len(locks)>1 or len(casts)>1 or
                any(a["sequence"]>=b["sequence"] for a,b in zip(sent,sent[1:])) or
                rows[-1]["kind"]!="close" or (casts and (not locks or casts[0]["unix_ms"]<locks[0]["unix_ms"])) or
                [e["event"]["skill"] for e in locks]!=confirmed or
                any(not r["proposal"] or not r["prediction"] or r["prediction"]["label"]!=r["event"]["skill"]
                    or r["prediction"]["ms"] is None for r in locks)
                or (casts and [casts[0]["body"].split()[1]]!=confirmed)):
            raise ValueError(f"第 {n} 轮事件不完整或未通过 SVM 复核。")
        trial=TRIALS[n-1] if meta["guided"] and n<=len(TRIALS) else None
        free_title="训练回放" if meta["source"]=="training-replay" else "自由操作"
        start=sent[0]["unix_ms"]
        end=close[-1]["unix_ms"]
        predictions=[r["prediction"] for r in frames if r["prediction"] and r["prediction"]["ms"] is not None]
        skill=casts[0]["body"].split()[1] if casts else None
        observed=None
        ack_ms=None
        # A game state change after CAST must increase the shot count on the
        # right skill. A network send is not itself evidence of an in-game cast.
        if game:
            next_start=records[n+1][0]["unix_ms"] if n+1 in records else float("inf")
            later=[m for m in game if start-80<=m["ms"]<=end+350 and m["ms"]<next_start]
            if later and any(m["state"] in ("Ready","Connecting","Charging") for m in later):
                hits=[m for m in later if m["shots"]>later[0]["shots"]]
                observed=bool(hits and hits[0]["skill"]==skill and
                              casts[0]["unix_ms"]-10<=hits[0]["ms"]<=casts[0]["unix_ms"]+350
                              and hits[0]["shots"]==later[0]["shots"]+1
                              and all(m["shots"]==hits[0]["shots"] for m in hits)) if skill else (
                              not hits and any(m["state"]=="Idle" and m["ms"]>=start for m in later))
                if observed and skill:
                    ack_ms=round(hits[0]["ms"]-casts[0]["unix_ms"],3)
        raw=locks[0]["prediction"]["raw"] if locks else None
        result.append(dict(n=n, title=trial.title if trial else free_title, start=start,end=end,
                    label=confirmed[0] if confirmed else None, raw=raw,
                    cast=skill, charge_ms=int(casts[0]["body"].split()[3]) if casts else None,
                    outcome=reason, source_confirmed=observed, game_log_delta_ms=ack_ms, frames=len(frames), votes=len(predictions),
                    rejected=sum(bool(r["proposal"] and not r["event"]) for r in frames),
                    recognition_ok=mark(trial,wire,frames,reason) if trial else None,
                    end_ms=round(end-start), lock_ms=round(locks[0]["unix_ms"]-start) if locks else None))
    predictions=[r["prediction"]["ms"] for r in lines if r.get("prediction") and r["prediction"]["ms"] is not None]
    return dict(meta=meta, records=result, timings=dict(model=pct(predictions),
                media=pct([r["detect_ms"] for r in lines if r.get("detect_ms") is not None])
                        if meta["source"]=="camera" else None,
                age=pct([r["age_ms"] for r in lines if "age_ms" in r])))


def markdown(a):
    meta=a["meta"]
    title="真人联测" if meta["source"]=="camera" else "训练关键点驱动的自动联测"
    rows=["# "+title,"","每轮只统计实际接收到的请求。模型计算时间包含特征提取和 SVM 分类。"
          "游戏核对一栏只在具有独立游戏状态日志时给出判断。自动回放和自由操作均不计为真人识别准确率。",""]
    for key,tag in (("model","特征与 SVM"),("media","MediaPipe"),("age","画面采集至本地判定")):
        x=a["timings"][key]
        if not x or (key=="age" and meta["source"]!="camera"):
            continue
        rows.append(f"- {tag} 共 {x['n']} 次，中位 {x['p50']:.3f} ms，第 95 百分位 {x['p95']:.3f} ms。")
    rows+=["","| 轮 | 提示 | 锁定 | 锁定用时 | 发送结果 | 动作检查 | 游戏核对 |",
           "|---:|---|---|---:|---|---|---|"]
    names=dict(NAMES,other="其他")
    verdict={None:"—",True:"通过",False:"复查"}
    for r in a["records"]:
        t="—" if r["lock_ms"] is None else str(r["lock_ms"])+" ms"
        rows.append(f"| {r['n']} | {r['title']} | {names.get(r['label'],'—')} | {t} | "
                    f"{names.get(r['cast'],r['outcome'])} | {verdict[r['recognition_ok']]} | {verdict[r['source_confirmed']]} |")
    if meta["guided"]:
        tasks=[r for r in a["records"] if r["recognition_ok"] is not None]
        if tasks:
            combined=sum(r["recognition_ok"] and r["source_confirmed"] is True for r in tasks)
            rows+=["",f"已收到 {len(tasks)}/{len(TRIALS)} 个指定请求，其中 {combined} 个同时通过动作和游戏核对。"
                   "待复查与缺证据的轮次均保留，额外自由操作另列。"]
        if len(a["records"])<len(TRIALS):
            rows+=["",f"预设 {len(TRIALS)} 项，完成 {len(a['records'])} 项，尚未完成全部流程。"]
        rows+=["","按 G 的顺序对齐提示。若跳题、重复、系统拒绝请求或实际动作有差异，须由操作人确认。"
               "此表评估软件行为，不能据此认定玩家动作正确或错误。"]
    return "\n".join(rows)+"\n"


def save(folder, data=None):
    folder=Path(folder)
    if data is None:
        data=analyze(folder)
    report=markdown(data)
    files=[(folder/"联测记录.md",report),
           (folder/"联测结果.json",json.dumps(data,ensure_ascii=False,indent=2)+"\n")]
    if any(path.exists() for path,_ in files):
        raise FileExistsError("本次记录已生成，不覆盖原件。")
    for path,content in files:
        with path.open("x",encoding="utf-8") as out:
            out.write(content)
    return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--save",action="store_true")
    args=parser.parse_args()
    data=analyze(args.folder)
    report=markdown(data)
    print(report)
    if args.save:
        save(args.folder,data)


if __name__=="__main__":
    main()
