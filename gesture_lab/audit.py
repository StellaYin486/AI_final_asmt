"""Read-only inventory and pilot diagnostics. No fitting, inference or camera."""
from collections import Counter, defaultdict
from statistics import median
from .session import Session, HOME, load_json
from .protocol import VOID_LABS, VOID3_LAB, BLUE_LABS, TURN, THIRD, TRI, RED_LABS, EXPLORATORY, PHASES, LABELS, HANDS, FINGERS, LEVELS


def audit(home=HOME):
    lines = []
    formal = set()
    counts = Counter()
    meta_seen = set()
    for manifest in sorted(home.glob("*/session.json")):
        s = Session(manifest.parent)
        m = s.meta
        part = m["phase"]
        if m["id"] in meta_seen:
            raise ValueError("同一批次出现多次")
        meta_seen.add(m["id"])
        if part not in EXPLORATORY:
            formal.add((m["hand"],m["finger"],m["red"]))
        if part in VOID_LABS:
            from .void_trial import records
            if part == VOID3_LAB:
                from .void3_report import summary
            else:
                from .void_report import summary
            pose = "右手侧掌并指或交叉" if part == VOID3_LAB else "右手双指交叉"
            lines.append(f"{PHASES[part]} {m['id']} {s.index}/{len(m['labels'])}　{pose}")
            lines.append(summary(records(s)))
            if s.done:
                counts[part] += 1
            continue
        if part in BLUE_LABS:
            from .blue_trial import records, calibration
            lines.append(f"{PHASES[part]} {m['id']} {s.index}/{len(m['labels'])}　右手握拳张掌")
            lines.append(calibration(records(s,2))["note"])
            if s.done:
                counts[part]+=1
            continue
        if part in RED_LABS:
            from .report_red import summary
            lines.append(f"{PHASES[part]} {m['id']} {s.index}/{len(m['labels'])}　左手竖食指转腕")
            lines.append(summary(s))
            if s.done:
                counts[part]+=1
            continue
        if part==THIRD:
            from .report3 import summary
            lines.append(f"{PHASES[part]} {m['id']} {s.index}/{len(m['labels'])}　{TRI}")
            lines.append(summary(s))
            if s.done:
                counts[part]+=1
            continue
        if part==TURN:
            from .turn import report
            lines.append(f"{PHASES[part]} {m['id']} {s.index}/{len(m['labels'])}　{TRI}")
            lines.append(report(s).splitlines()[4])
            if s.done:
                counts[part]+=1
            continue
        prefix = f"{PHASES[part]} {m['id']} {s.index}/{len(m['labels'])}"
        contact = TRI if m['finger']=="triple" else FINGERS[m['finger']]
        lines.append(f"{prefix}  {HANDS[m['hand']]}  {contact}  {LEVELS[m['condition']]}")
        if s.done:
            counts[part] += 1
        grouped = defaultdict(list)
        interruptions=0
        for i in range(s.index):
            a = load_json(s.path/f"trial_{i+1:03d}.json")
            if (a["session"]!=m["id"] or a['trial']!=i+1 or a["label"]!=m["labels"][i]):
                raise ValueError(f"记录与批次不符 {s.path.name} / {i+1}")
            interruptions += int(a["interrupted"])
            grouped[a["label"]].append(a["quality"])
        if interruptions:
            lines.append(f"  中断 {interruptions} 次，请单独报告。")
        if part not in EXPLORATORY:
            continue  # never tune a rule by browsing the held-out conditions
        for name, group in grouped.items():
            q=median(v["single_fraction"] for v in group)
            line=f"  {LABELS[name][0]} {len(group)} 次，单手比例中位数 {q:.0%}"
            if name in ("parallel","v","void"):
                valid=[v for v in group if v["crossed_fraction"] is not None]
                if valid:
                    line+=f"，投影相交比例中位数 {median(v['crossed_fraction'] for v in valid):.0%}"
                    line+=f"，指尖相对位置中位数 {median(v['cross_median'] for v in valid):.2f}"
            if name in ("purple","slow_open","pinch_only"):
                for key,title in [("pinch8","拇食"),("pinch12","拇中")]:
                    n=sum(v["flick"].get(key,{}).get("fired",False) for v in group)
                    line+=f"，{title}规则触发 {n}/{len(group)}"
            lines.append(line)
    if len(formal)>1:
        lines.append("注意，正式批次使用了不同的手、弹指或赫映射，先分组再比较。")
    lines.append("完整批次  "+"  ".join(f"{name} {counts[phase]}" for phase,name in PHASES.items()))
    lines.append("仅显示采集与试采诊断，不代表手势准确率。")
    return "\n".join(lines)


if __name__ == "__main__":
    print(audit())
