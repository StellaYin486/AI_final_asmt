"""Course-only lower panel. Composited locally underneath a full, uncropped preview."""
from functools import lru_cache
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ai_backend.gesture_link import NAMES
from .cues import Cues

_cues = Cues()

LABEL = dict(NAMES, other="其他")
MINT, PAPER, MUTED, HONEY = "#6EF2CF","#F5F9FF","#B3C4D9","#FFD28A"


@lru_cache(maxsize=24)
def font(size, bold=False):
    if os.name == "nt":
        directory=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"
        for name in (["msyhbd.ttc"] if bold else []) + ["msyh.ttc","msyh.ttf","simhei.ttf","simsun.ttc","Deng.ttf","segoeui.ttf"]:
            if (directory/name).is_file():
                return ImageFont.truetype(str(directory/name),size)
        return ImageFont.load_default(size=size)
    names = ["STHeiti Medium.ttc" if bold else "STHeiti Light.ttc","PingFang.ttc"]
    for name in names:
        p = Path("/System/Library/Fonts") / name
        if p.is_file():
            return ImageFont.truetype(str(p), size, index=1 if name.startswith("STHeiti") else 0)
    return ImageFont.truetype("DejaVuSans.ttf", size)


def put(draw, x, y, value, size=24, color=PAPER, bold=False, limit=600, right=False):
    face = font(size,bold)
    while draw.textlength(value, font=face) > limit and size>17:
        size -= 1
        face = font(size,bold)
    draw.text((x,y), value, fill=color, font=face, anchor="rm" if right else "lm")


def info(link):
    req = link.current
    recent = req is None and link.clock() < link.outcome_until
    p = link.latest if req or recent else None
    if req is None:
        state = link.last_outcome if recent else "等待 G"
    elif req.locked_ms is not None:
        state = "已锁定" if req.blue_ms is None else "操控中"
    elif link.rejected and p and p.label in ("other",None):
        state = "未通过"
    else:
        state = "待确认" if p and p.raw else "取样中"
    raw = LABEL[p.raw] if p and p.raw else "—"
    if p and p.held:
        raw += " → " + LABEL[p.label]
    cost = f"{p.ms:.2f} ms" if p and p.ms is not None else "—"
    return state,raw,cost


@lru_cache(maxsize=24)
def strip(state, raw, cost, title, instruction, index, active, filming):
    h = 168 if title else 88
    im = Image.new("RGB", (640,h),"#0C1627")
    d = ImageDraw.Draw(im)
    d.rectangle((0,0,639,3),fill=MINT if active else "#364863")
    for start,end,caption,value in ((18,251,"SVM  起手预测",raw),
                                    (267,433,"特征与推理",cost),
                                    (454,625,"当前状态",state)):
        put(d,start,23,caption,20,MUTED)
        color = HONEY if value in ("未通过","预测超时") or "→" in value else MINT
        put(d,start,59,value,28,color if start !=267 else PAPER,True,limit=end-start)
    if title:
        d.line((18,86,621,86),fill="#2D435D",width=2)
        put(d,18,110,index,22,HONEY if filming else MINT,True)
        put(d,135,110,title,24,PAPER,True,limit=380)
        if filming:
            put(d,620,110,"游戏录制",19,HONEY,False,limit=104,right=True)
        put(d,18,145,instruction,27,HONEY if active else PAPER,True,limit=606)
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def render(frame, link, mode):
    title, instruction, index = _cues.message(link, mode)
    tray = strip(*info(link),title,instruction,index,link.current is not None,mode=="film")
    if frame.shape[1] != 640:
        tray = cv2.resize(tray,(frame.shape[1],round(frame.shape[1]*tray.shape[0]/640)))
    return np.concatenate((frame, tray), axis=0)
