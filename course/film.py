"""A local 16:9 teaching view synchronised from game and model records."""
from functools import lru_cache
from pathlib import Path
import argparse
import math
import shutil
import subprocess

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont

from .capture import Recording
from .panel import LABEL

ROOT=Path(__file__).resolve().parent.parent
INK="#081424"; PANEL="#102237"; EDGE="#2B4259"
CYAN="#71F4CE"; WHITE="#F5FAFF"; DIM="#A6BBCF"; GOLD="#FFCE80"
COLOR=dict(purple="#CE9DFF",blue="#70CAFF",void="#DEFBFC",red="#FF887E",other=GOLD)
SIZE=1600,900
HAND=((0,1,2,3,4),(5,6,7,8),(9,10,11,12),(13,14,15,16),(17,18,19,20),(0,5,9,13,17,0))


@lru_cache(maxsize=50)
def font(size, kind):
    name,index={"cn":("STHeiti Medium.ttc",1),"text":("STHeiti Light.ttc",1),
                "label":("Avenir Next.ttc",2),"bold":("Avenir Next.ttc",0),
                "num":("Menlo.ttc",0)}[kind]
    return ImageFont.truetype("/System/Library/Fonts/"+name,size,index=index)


def word(d,xy,value,pt=25,color=WHITE,kind="cn",anchor="lm"):
    d.text(xy,str(value),font=font(pt,kind),fill=color,anchor=anchor)


def draw_hand(d,xy,cx,cy,scale,color=CYAN,zoom=1):
    if not xy:return
    coords=[(int(cx+(x-128)*scale),int(cy+(y-128)*scale)) for x,y in xy]
    for path in HAND:
        d.line([coords[i] for i in path],fill=color,width=4*zoom,joint="curve")
    for i,(x,y) in enumerate(coords):
        tip=i>0 and i%4==0
        r=(7 if tip else 5)*zoom
        d.ellipse((x-r,y-r,x+r,y+r),fill=WHITE if tip else INK,outline=color,width=3*zoom)


def foundation(live):
    im=Image.new("RGB",SIZE,INK)
    d=ImageDraw.Draw(im)
    for i,h in enumerate((15,31,22,36,15)):
        x=37+8*i
        d.rounded_rectangle((x,43-h/2,x+4,43+h/2),2,fill=CYAN)
    word(d,(91,45),"FOCUS PROBE",29,WHITE,"bold")
    d.line((323,27,323,62),fill=EDGE,width=2)
    word(d,(348,46),"从手势预测到游戏响应",28,WHITE)
    word(d,(1563,46),"真人输入    /    本机实测" if live else "训练关键点回放    /    游戏实录",24,
         CYAN if live else GOLD,"cn","rm")
    d.rounded_rectangle((1136,88,1568,808),20,fill=PANEL)
    d.line((1164,155,1540,155),fill=EDGE,width=2)
    word(d,(1164,123),"手部关键点",25)
    word(d,(1540,123),"21  POINTS",18,DIM,"label","rm")
    for x in range(1180,1540,22):
        for y in range(184,435,22):
            d.ellipse((x-1,y-1,x+1,y+1),fill="#2A4761")
    d.line((1164,487,1540,487),fill=EDGE,width=2)
    word(d,(1164,528),"SVM 起手预测",23,DIM)
    word(d,(1164,591),"特征与分类",23,DIM)
    word(d,(1164,654),"游戏状态",23,DIM)
    d.line((1164,695,1540,695),fill=EDGE,width=2)
    word(d,(1164,734),"游戏已施放",23,DIM)
    return im


def view(rec,f,ts,start,finish,back):
    index=rec.index(ts)
    im=back.copy()
    pic=rec.read_frame(f,index)
    if pic.shape[:2]!=(720,1080):
        sf=min(1080/pic.shape[1],720/pic.shape[0])
        pic=cv2.resize(pic,None,fx=sf,fy=sf,interpolation=cv2.INTER_AREA)
    im.paste(Image.fromarray(pic).convert("RGB"),(32+(1080-pic.shape[1])//2,88+(720-pic.shape[0])//2))
    d=ImageDraw.Draw(im)
    game,record,pose,pred=rec.context(ts)
    frozen=bool(record and record["kind"]=="close")
    label=pred.get("label") if pred else None
    color=COLOR.get(label,CYAN)
    if pose and pose.get("xy"):
        zoom=3
        region=(1180,163,1524,434)
        layer=im.crop(region).resize((344*zoom,271*zoom),Image.Resampling.NEAREST)
        draw_hand(ImageDraw.Draw(layer),pose["xy"],172*zoom,135*zoom,1.06*zoom,color,zoom)
        im.paste(layer.resize((344,271),Image.Resampling.LANCZOS),region)
        status="上一轮末帧" if frozen else "关节投影"
    else:
        d.ellipse((1290,236,1414,360),outline=EDGE,width=2)
        word(d,(1352,299),"G",48,DIM,"label","mm")
        status="等待单手" if record and not frozen else "待机  ·  不推理"
    word(d,(1352,455),status,22,DIM,"text","mm")
    raw=LABEL.get(pred.get("raw"),"—") if pred else "—"
    if pred and pred["held"]:
        raw+=" → "+LABEL[label]
    word(d,(1540,528),raw,25 if len(raw)>5 else 30,color,"cn","rm")
    ms=f"{pred['ms']:.2f} ms" if pred and pred["ms"] is not None else "—"
    word(d,(1540,591),ms,25,WHITE,"num","rm")
    state={"Connecting":"连接中","Ready":"识别中","Charging":"已锁定",
           "Controlling":"操控中","Pending":"待出招","Idle":"自由行动"}.get(game.state,game.state)
    if game.state=="Controlling":
        state={0:"苍  ·  停驻",1:"苍  ·  向右",-1:"苍  ·  向左"}[game.axis]
    elif game.void>=0 and game.state=="Idle": state="领域展开"
    elif game.skill and game.state=="Idle": state=LABEL.get(game.skill,"")+"  ·  生效"
    elif game.skill and game.state=="Charging": state=LABEL.get(game.skill,"")+"  ·  锁定"
    word(d,(1540,654),state,24,WHITE,"cn","rm")
    word(d,(1540,734),f"{game.count:02d}",36,CYAN,"bold","rm")
    note=("保留锁定帧的预测，后续由动作控制" if record and game.state in ("Charging","Controlling")
          else "右侧展示同一局的模型和游戏记录")
    word(d,(1164,777),note,19,DIM,"text")
    now=(ts-start)/1000
    word(d,(34,855),f"{int(now//60):02d}:{now%60:04.1f}",22,WHITE,"num")
    x0,x1=165,1565
    d.line((x0,853,x1,853),width=4,fill=EDGE)
    mark=int(x0+(x1-x0)*max(0,min(1,(ts-start)/(finish-start))))
    d.line((x0,853,mark,853),width=4,fill=CYAN)
    for a in rec.actions:
        kind,key,*_=a['body'].split()
        if kind!="CAST" or not start<=a["unix_ms"]<finish:continue
        x=int(x0+(x1-x0)*(a["unix_ms"]-start)/(finish-start))
        d.ellipse((x-7,846,x+7,860),fill=COLOR[key])
        word(d,(x,878),LABEL[key],18,COLOR[key],"cn","mm")
    d.ellipse((mark-6,847,mark+6,859),fill=WHITE)
    return im


def binary():
    path=ROOT/"work/impact-audio/ffmpeg"
    ffmpeg=str(path) if path.is_file() else shutil.which("ffmpeg")
    if not ffmpeg:raise RuntimeError("导出录像需要本机 FFmpeg。")
    return ffmpeg


def encode(out,images,rate=30):
    ff=binary()
    cmd=[ff,"-loglevel","error","-nostdin","-n","-f","rawvideo","-pix_fmt","rgb24",
         "-s","1600x900","-r",str(rate),"-i","pipe:0","-an","-c:v","libx264","-preset","veryfast",
         "-crf","17","-pix_fmt","yuv420p","-movflags","+faststart",str(out)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
        try:
            for im in images:
                p.stdin.write(im.tobytes())
        finally:
            p.stdin.close()
        if p.wait()!=0:raise RuntimeError("录像导出失败。")
    subprocess.run([ff,"-loglevel","error","-xerror","-i",str(out),"-f","null","-"],check=True)


def frames(rec):
    back=foundation(rec.live)
    with rec.frames.open("rb") as f:
        for start,end in rec.spans():
            n=math.ceil((end-start)*.03)
            for i in range(n):
                yield view(rec,f,start+i*1000/30,start,end,back)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--at",type=float)
    args=parser.parse_args()
    if args.out.exists():raise ValueError("请选择新输出文件。")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    rec=Recording(args.folder)
    if args.at is not None:
        a,b=rec.spans()[0]
        with rec.frames.open("rb") as f:
            view(rec,f,min(a+1000*args.at,b),a,b,foundation(rec.live)).save(args.out)
    else:
        print(rec.verify(),flush=True)
        encode(args.out,frames(rec))


if __name__=="__main__":main()
