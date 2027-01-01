"""Build the public practice set from geometry and filtered noise, offline.
No reference artwork, game files, samples or recorded voices are read.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
import math
import random
import wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ACTOR = "FocusProbe/Assets/Actor/"
CUE = ("Vacuum RedShot RedBreak Rift Crush Frost Pulse Heavy Black Ink Glass Vortex "
       "Static Step Signal Final Collapse Surge Edge Carve Knell DrawSteel Sever Ignite Inferno").split()
STAMP = ROOT / "work/public-practice.json"
REVISION = "orbit-1"
INK, ARMOR, STEEL = "#0b0d24", "#303361", "#666fab"
ICE, LIGHT, HOT = "#60edff", "#f6ffff", "#ff6458"

def save(im, target, name):
    dst = target/name
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "PNG")

def sky(width, height, warm=False):
    y,x = np.mgrid[:height,:width]
    f=np.minimum(1.,y/height*1.28)
    col=np.array([8,12,31]) if not warm else np.array([20,5,20])
    horizon=np.array([128,89,153]) if not warm else np.array([154,39,39])
    pixels=col+(horizon-col)*f[...,None]**1.65
    dist=np.hypot(x-width*.71,y-height*.305)/height
    pixels+=np.exp(-dist[...,None]*6)*([34,91,141] if not warm else [145,47,4])
    pixels+=np.exp(-np.abs(y-height*.68)[...,None]/(height*.075))*[98,50,19]
    img=Image.fromarray(np.clip(pixels,0,255).astype('uint8'))
    d=ImageDraw.Draw(img)
    rnd=random.Random(49)
    for _ in range(width//2):
        x1,y1=rnd.randrange(width),rnd.randrange(height*6//10)
        d.point((x1,y1),fill=rnd.choice(["#82a8c6","#a5a5cc","#fbdfc0"]))
    cx,cy=int(width*.71),int(height*.305)
    r=int(height*.107)
    for factor in [1.27,1.34,1.65]:
        a=int(r*factor)
        d.arc((cx-a,cy-a,cx+a,cy+a),198,338,fill="#bda6c0")
    for i in range(-r,r):
        a=int(math.sqrt(r*r-i*i))
        if i>0 and i%5==0:continue
        color=("#ffb665" if warm else "#d4f5ff") if i<3 else ("#ff6652" if warm else "#acb7ef")
        d.line((cx-a,cy+i,cx+a,cy+i),fill=color)
    for layer,col in enumerate((["#6b2940","#42192d","#220f22","#100a1a"] if warm else
                                ["#4b497e","#303564","#1c244e","#10152f"])):
        x1=-10
        while x1<width:
            w=rnd.randrange(6,23)+layer*4
            y1=int(height*(.57+layer*.104+rnd.uniform(-.17,.1)))
            if layer>1 and abs(x1-width/2)<width*.26:y1+=height//12
            y1=min(height-1,y1)
            d.rectangle((x1,y1,x1+w,height),fill=col)
            if rnd.random()<.58:
                d.line((x1+w//2,y1-height//16,x1+w//2,y1),fill=col,width=1+layer//2)
                d.rectangle((x1+w//4,y1-4,x1+w*3//4,y1),fill=col)
                d.point((x1+w//2,y1-height//16),fill="#ff9973")
            for i in range(y1+3,height,5):
                for j in range(x1+2,x1+w-1,5):
                    if rnd.random()<.21:
                        d.line((j,i,j+1,i),fill=rnd.choice(["#eb9b7d","#928ac0","#4d72a5"] if not warm else ["#be4753","#df8956"]))
            x1+=w+1
    return img

def aperture(size, focus, warm=False, angle=0):
    w,h=size
    img=sky(w//4,h//4,warm).resize((w,h),Image.Resampling.NEAREST)
    d=ImageDraw.Draw(img,"RGBA")
    d.rectangle((0,0,w,h),fill=(6,7,24,149))
    tone=(255,86,57) if warm else (83,203,255)
    cx,cy=focus
    def box(r):return (cx-r,cy-r,cx+r,cy+r)
    def pt(r,a):return (cx+int(r*math.cos(a)),cy+int(r*math.sin(a)))
    for r in range(480,0,-8):
        d.ellipse(box(r),fill=(*tone,int(5*(1-r/481))))
    for i in range(120):
        a=math.pi*i/60+angle*.013
        d.line((pt(262,a),pt(294 if i%5==0 else 275,a)),fill=(*tone,194),width=4 if i%5==0 else 2)
    for r in (125,202,209,253,357,369,582):
        for i in range(6):
            start=i*60+r//5+angle
            d.arc(box(r),start,start+48,fill=(*tone,212),width=2+(r%5==2)*6)
    for s in (-1,1):
        for i in range(42):
            x1=cx+s*(215+i*15)
            d.line((x1,cy-14,x1+s*83,cy-37-i%9*23),fill=(*tone,68),width=4)
            d.line((x1,cy+14,x1+s*83,cy+37+i%9*23),fill=(*tone,88),width=3)
    for i in range(8):
        a=i*math.pi/4+angle*.02
        d.polygon([pt(173,a),pt(232,a+.21),pt(172,a+.54),pt(87,a+.5),pt(98,a+.08)],
                  fill=(20,18,49,236),outline=(*tone,246),width=6)
    for r,c in ((93,(*tone,232)),(83,(7,14,35,255)),(51,(*tone,251)),(32,(255,244,228,255))):
        d.ellipse(box(r),fill=c)
    d.line((cx-w,cy,cx+w,cy),fill=(*tone,162),width=3)
    return img

def sprites(target):
    layers={k:Image.new("RGBA",(360,56)) for k in ("back","body","legs","front","head","six-eyes")}
    for frame in range(10):
        for row in (0,1):
            def rect(k,x,y,a,b,color):
                if row:x,a=35-a,35-x
                ImageDraw.Draw(layers[k]).rectangle((frame*36+x,28*row+y,frame*36+a,28*row+b),fill=color)
            for x in (14,19):
                rect("legs",x,18,x+2,24,INK)
                rect("legs",x,20,x+1,23,ARMOR)
                rect("legs",x,24,x+3,25,INK)
                rect("legs",x+2,24,x+3,24,STEEL)
            rect("body",13,11,21,19,INK)
            rect("body",14,12,20,17,ARMOR)
            rect("body",15,13,20,14,STEEL)
            rect("body",19,14,20,15,ICE)
            rect("body",15,18,20,18,STEEL)
            rect("back",19,12,23,17,INK)
            rect("back",21,13,22,16,ARMOR)
            reach=(1,3,7,4,5,5,8,6,9,4)[frame]
            tx,ty=16+reach,(18,12,13,9,10,11,13,8,12,10)[frame]
            for j in range(reach+1):
                y=round(13+(ty-13)*j/reach)
                rect("front",13+j,y-1,16+j,y+2,INK)
                rect("front",14+j,y,16+j,y+1,STEEL if j==0 else ARMOR)
            rect("front",tx-1,ty,tx,ty+1,LIGHT if frame else STEEL)
            rect("head",13,5,22,10,INK)
            rect("head",14,4,21,11,INK)
            rect("head",14,5,21,9,STEEL)
            rect("head",15,5,19,5,"#b6d4ea")
            rect("head",15,7,22,10,ARMOR)
            rect("head",16,7,22,9,INK)
            rect("head",19,8,22,8,ICE)
            rect("head",13,8,14,10,"#c58a50")
            rect("six-eyes",18,8,22,8,LIGHT)
            rect("six-eyes",23,8,25,8,(86,240,255,119))
    for k,im in layers.items():save(im,target,ACTOR+k+".png")
    rival=Image.new("RGBA",(80,384))
    d=ImageDraw.Draw(rival)
    for j in range(12):
        for half in (0,1):
            x=20+40*half
            y=16+j*32
            def panel(coords,fill):
                d.polygon([(x+a,y+b) for a,b in coords],fill=LIGHT if half else fill,outline=LIGHT if half else INK)
            for sign in (-1,1):
                dy=(j%4)*2-5
                panel([(sign*5,0),(sign*18,dy-5),(sign*14,dy+3),(sign*6,5)],"#ad3650")
                panel([(sign*5,2),(sign*12,11),(sign*6,10),(0,4)],"#592446")
            panel([(0,-13),(8,-3),(7,4),(0,14),(-8,4),(-9,-2)],"#77233b")
            panel([(0,-7),(6,-1),(0,7),(-6,-1)],HOT)
            panel([(0,-4),(3,-1),(0,3),(-3,-1)],"#ffedd3")
    save(rival,target,ACTOR+"Rival.png")
    for name,size in (("RoofDuel/King.png",64),("RoofDuel/Blade.png",12)):
        im=Image.new("RGBA",(80 if size==64 else size,size))
        x,y=im.width//2,im.height//2
        ImageDraw.Draw(im).polygon([(x,1),(im.width-2,y),(x,size-2),(1,y)],fill=HOT)
        save(im,target,name)
    for path in ("FocusProbe","RoofDuel","tests/FocusBench"):
        for name,size in [("icon.png",80),("icon_small.png",30)]:
            im=Image.new("RGBA",(size,size))
            d=ImageDraw.Draw(im)
            for fraction,col in ((.48,INK),(.40,HOT if path=="RoofDuel" else ICE),(.35,INK),(.17,LIGHT)):
                pad=int(size*(.5-fraction))
                d.ellipse((pad,pad,size-pad-1,size-pad-1),fill=col)
            save(im,target,path+"/"+name)

def cues(target):
    folder=target/"FocusProbe/Assets/Sounds"
    folder.mkdir(parents=True,exist_ok=True)
    for k,name in enumerate(CUE):
        # Aperiodic impacts. No notes, recorded audio or samples.
        sr=44100
        n=int(sr*(.12+(k%7)*.035))
        t=np.arange(n)/sr
        noise=np.random.default_rng(403+k).standard_normal(n)
        grain=np.convolve(noise, np.ones(8+5*(k%6)), 'same')
        edge=np.diff(noise,prepend=0.)
        weight=np.exp(-t*(18+(k%4)*6))
        z=(grain*weight+edge*np.exp(-t*90)) * np.minimum(1,t*600) * np.minimum(1,(n/sr-t)*75)
        samples=(z/np.max(np.abs(z))*11500).astype("<i2")
        with wave.open(str(folder/(name+".wav")),"wb") as stream:
            stream.setparams((1,2,sr,n,"NONE","not compressed"))
            stream.writeframes(samples.tobytes())

def render(target):
    sprites(target)
    save(sky(768,512).resize((1536,1024),Image.Resampling.NEAREST),target,"FocusProbe/Assets/Scene/Twilight.png")
    save(aperture((1536,1024),(768,510)),target,ACTOR+"Panel.png")
    for key,y,a in [("Arrival",510,0),("Pact",345,23),("Refuge",422,49)]:
        save(aperture((1672,941),(836,y),True,a),target,ACTOR+key+".png")
    labels="绯红战甲伏魔御厨子领域展开世界斩解捌灶胜负诅咒之王高压决战观测者"
    sheet=Image.new("RGBA",(896,448))
    d=ImageDraw.Draw(sheet)
    font=ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc",91)
    for k,s in enumerate(labels):
        x,y=112*(k%8)+56,112*(k//8)+56
        l,t,r,b=d.textbbox((0,0),s,font=font)
        d.text((x-(l+r)//2,y-(t+b)//2),s,font=font,fill="white",stroke_width=2)
    save(sheet,target,ACTOR+"Script.png")
    cues(target)

def check_set():
    doc=json.loads(STAMP.read_text())
    if doc.get("revision")!=REVISION or len(doc.get("files",{}))!=46:
        raise ValueError("公开演示素材版本不匹配")
    for key,expected in doc["files"].items():
        p=ROOT/key
        if p.resolve()!=p or not p.is_relative_to(ROOT) or sha256(p.read_bytes()).hexdigest()!=expected:
            raise ValueError("演示素材已变化 "+key)
    print("公开演示资源校验通过，共 46 项。")

def install():
    if STAMP.exists():
        check_set()
        return
    (ROOT/"work").mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="orbit.",dir=ROOT/"work") as tmp:
        tmp=Path(tmp)
        render(tmp)
        files={p.relative_to(tmp).as_posix():sha256(p.read_bytes()).hexdigest() for p in sorted(tmp.rglob("*")) if p.is_file()}
        if len(files)!=46:raise ValueError("演示资源数量不符")
        for key,v in files.items():
            dst=ROOT/key
            if dst.resolve()!=dst or (dst.exists() and sha256(dst.read_bytes()).hexdigest()!=v):
                raise ValueError("保留原文件，请在全新的项目副本中生成公开资源 "+key)
        for key in files:
            dst=ROOT/key
            if dst.exists():continue
            dst.parent.mkdir(parents=True,exist_ok=True)
            with dst.open("xb") as stream:stream.write((tmp/key).read_bytes())
        with STAMP.open("x") as stream:
            json.dump(dict(revision=REVISION,files=files),stream,sort_keys=True)
    check_set()

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--check"]:check_set()
    elif sys.argv[1:]:raise SystemExit("只接受 --check 或无参数生成。")
    else:install()
