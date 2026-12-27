"""First right-hand Blue experiment. Commands depend on the clock only."""
from bisect import bisect_right
from collections import Counter
from statistics import median

from . import blue, blue2
from .protocol import BLUE2_LAB
from .session import load_json, observation

CAL = ("cal_open", "cal_fist")
MOVE = {
    "center": "保持张掌，手腕不动",
    "left_soft": "指尖向你的左边轻倾，保持",
    "right_soft": "指尖向你的右边轻倾，保持",
    "left_hard": "向你的左边多倾一些，保持",
    "right_hard": "向你的右边多倾一些，保持",
    "translate": "整只手向右平移，指尖仍朝上",
}
LOWER = ("right_soft", "left_hard")
CONTROLS = {
    "hold": ("只握拳", "右手握拳，拳心朝屏幕", "继续握拳，不张开"),
    "direct": ("直接张掌", "右手直接张掌，不握拳", "保持张掌，指尖向左倾"),
    "left_open": ("左手对照", "只用左手握拳，拳心朝屏幕", "左手向屏幕张掌，右手不动"),
    "purple": ("左手茈", "左手掌心朝上，三指捏合", "左手张开五指，掌心仍朝上"),
}
TITLES = {
    "cal_open": "校准 · 右手张掌", "cal_fist": "校准 · 右手握拳",
    "center": "张掌静止", "translate": "向右平移",
    "left_soft": "向左轻倾", "right_soft": "向右轻倾",
    "left_hard": "向左多倾", "right_hard": "向右多倾",
    **{k: "对照 · "+v[0] for k,v in CONTROLS.items()},
}
TRIALS = (*CAL, "center", "left_soft", "hold", "right_soft", "direct",
          "left_hard", "right_hard", "translate", "left_open", "purple")
CUES = (1.25, 2.80, 4.60, 6.00)
SECOND_CUES = (1.25, 2.90, 5.90, 8.90)


def seconds(label, *, second=False):
    if label in MOVE:
        return 11.5 if second else 7.6
    return 2. if label in CAL else 4.


def stages(label, *, second=False):
    cues = SECOND_CUES if second else CUES
    return () if label in CAL else cues if label in MOVE else cues[:1]


def instruction(label, elapsed, *, second=False):
    if label in CAL:
        return "右手张掌，掌心朝屏幕" if label == "cal_open" else "右手握拳，拳心朝屏幕"
    if label in CONTROLS:
        return CONTROLS[label][1 + int(elapsed >= CUES[0])]
    move = MOVE[label]
    if second and label.endswith("_hard"):
        move = move.replace("多倾一些", "明显倾斜")
    return ("右手握拳，拳心朝屏幕", "张开五指，掌心朝屏幕",
            move, "回正停住，保持张掌" if second else "回正，继续张掌", "放下右手，离开画面" if label in LOWER
            else "重新握拳，保持到结束")[bisect_right(stages(label,second=second), elapsed)]


def preview(label):
    if label in CAL:
        return "只让右手入镜，保持 2 秒。手腕与四个指根都留在画面里。"
    if label == "purple":
        return "左手做茈，拇指、食指和中指捏合，另两指伸直。掌心朝上。"
    if label in CONTROLS:
        return instruction(label,0)+"。绿字后"+instruction(label,2)+"。"
    return "右手握拳 → 张掌 → " + MOVE[label].split("，")[0] + " → 回正 → " + (
        "放下手" if label in LOWER else "重新握拳")


def settings(*, second=False):
    if second:
        return dict(rule=blue2.VERSION, cue_plan=list(SECOND_CUES), invert_x=False,
                    direction="raw_image", open_hand="Right", angle_limits=[
                        blue.STOP_DEG, blue.START_DEG, blue2.FULL_DEG],
                    tilt_limit=blue2.MAX_TILT, tag_grace_s=blue2.TAG_GRACE,
                    move_seconds=seconds("center",second=True))
    return dict(rule=blue.VERSION, cue_plan=list(CUES), invert_x=False,
                direction="raw_image", open_hand="Right", angle_limits=[
                    blue.STOP_DEG, blue.START_DEG, blue.FULL_DEG])


def calibration(records):
    """Infer input handedness and normal sign only from two known right-hand poses."""
    result = dict(ready=False, right_tag=blue.RIGHT_TAG, fist_tag=blue.RIGHT_TAG,
                  mirrored=True, note="等待右手张掌和握拳校准")
    notes=[]
    valid=True
    for a in records[:2]:
        q=a["label"]
        values=[]
        for r in a["rows"]:
            if r["count"] != 1 or r["side"] not in ("Left", "Right"):
                continue
            m=blue.measure(r["points"],a["width"],a["height"])
            if m and abs(m.normal_z) >= .50 and (m.opened if q=="cal_open" else m.fist):
                values.append((r["side"],m.normal_z))
        name="张掌" if q=="cal_open" else "握拳"
        if a["interrupted"] or len(values)<8:
            valid=False
            notes.append(name+"有效帧不足")
            continue
        tag,n=Counter(t for t,z in values).most_common(1)[0]
        z=median(z for t,z in values)
        if n < .7*len(values) or abs(z)<.50:
            valid=False
            notes.append(name+"标签或掌面方向不稳定")
            continue
        if q=="cal_open":
            result.update(right_tag=tag, mirrored=z>0, fist_tag=tag)
        else:
            result["fist_tag"]=tag
            if (z>0) != result["mirrored"]:
                valid=False
                notes.append("握拳与张掌的掌面朝向不一致")
        notes.append(f"{name}标签 {tag}（{n}/{len(values)}）")
    if notes:
        result.update(ready=bool(len(records)>=2 and valid),note="，".join(notes))
    if len(records)>=2 and not result["ready"]:
        result["note"]+="。校准未完整通过，未确认项使用暂定值，本轮仅供诊断"
    return result


def records(session, limit=None):
    out=[]
    for i,key in enumerate(session.meta["labels"][:session.index],1):
        if limit and i>limit:
            break
        a=load_json(session.path/f"trial_{i:03d}.json")
        if (a["session"],a["trial"],a["label"]) != (session.meta["id"],i,key):
            raise ValueError("苍的实验编号或动作与记录不一致")
        out.append(a)
    return out


def sample(t, hands, config, calibrating):
    # Retain at most one hand's landmarks. During calibration a second hand
    # is ambiguous. Later, an unambiguous right hand may coexist with WASD.
    chosen=hands
    if len(hands)>1 and not calibrating:
        chosen=[h for h in hands if h[1]==config["right_tag"]]
        if len(chosen)!=1:
            chosen=[]
    row=observation(t,chosen)
    row["raw_count"]=len(hands)
    return row


class Live:
    def __init__(self, w,h, label, config, *, second=False):
        self.second=second
        self.width,self.height=w,h
        self.label=label
        self.config=config
        self.cues=[]
        self.next_stage=0
        rule=blue2 if second else blue
        self.tracker=None if label in CAL else rule.Tracker(w,h, **{
            k:config[k] for k in ("right_tag","fist_tag","mirrored")})

    def prompt(self, elapsed):
        stage=bisect_right(stages(self.label,second=self.second),elapsed)
        if stage>self.next_stage:
            # Only prompts actually shown count, even after a stalled UI.
            if elapsed<seconds(self.label,second=self.second):
                self.cues.append(min(seconds(self.label,second=self.second)-.000001,round(elapsed,6)))
            self.next_stage=stage
        return instruction(self.label,elapsed,second=self.second)

    def annotate(self,row):
        if self.tracker is None:
            row.update(state="cal",event=None,axis=0.,reason=None,tracked=False)
            return
        o=self.tracker.push(row)
        if self.second:
            row["tag_grace"]=self.tracker.tag_grace
        row.update(state=o.state,event=o.event,axis=round(float(o.axis),6),
                   reason=self.tracker.end_reason,tracked=bool(self.tracker.tracked))

    def frame(self,t,hands):
        row=sample(t,hands,self.config,self.tracker is None)
        self.annotate(row)
        return row

    def result(self):
        return dict(cues=self.cues,calibration=self.config)


def status(row):
    if row["state"]=="cal":
        return "校准中" if row["count"]==1 else "仅右手入镜"
    if row["state"]=="active":
        if not row["tracked"]:
            return "暂停移动"
        v=row["axis"]
        if abs(v)<.001:
            return "已释放 · 停住"
        return ("←" if v<0 else "→")+f"  {abs(v):.0%}"
    if row["state"]=="ended":
        return {"fist":"握拳结束","lower":"放下结束"}.get(row["reason"],"跟踪结束")
    return "已握拳" if row["state"]=="armed" else "等待握拳"


def extra_fields(session,rows,w,h,live):
    config=calibration(records(session,2))
    if live["calibration"]!=config:
        raise ValueError("校准与当前批次不一致")
    replay=Live(w,h,session.label,config,second=session.meta["phase"]==BLUE2_LAB)
    match=True
    for r in rows:
        check=dict(r)
        replay.annotate(check)
        match &= (check==r)
    return dict(title=TITLES[session.label],cues=live["cues"],calibration=config,
                live_match=match,quality=dict(frames=len(rows),live_match=match))
