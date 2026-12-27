"""Render the opt-in isolated game recording. No camera, desktop audio or music."""
from __future__ import annotations
from pathlib import Path
import argparse
import csv
import json
import mmap
import os
import shutil
import subprocess

import numpy as np
from scipy.io import wavfile

ROOT=Path(__file__).resolve().parents[1]
RATE=44100
SAMPLES=RATE//60


def schedule(folder):
    """Only actual game back-buffer frames. Cut the failed-sign drills, leave play at 60 ticks/s."""
    rows=list(csv.reader((folder/"combat.csv").open()))
    _,width,height=rows[0]
    frames=[r for r in rows if r[0]=="video"]
    events=[(int(t),key,float(gain),float(pan),float(pitch))
            for tag,t,key,gain,pan,pitch in (r for r in rows if r[0]=="audio")]
    ticks=np.array([int(v[1]) for v in frames])
    if not np.all(np.diff(ticks)>0) or np.diff(ticks).max()>10:
        raise RuntimeError("Check recording gaps before rendering.")
    outcome=(folder/"probe.log").read_text()
    # The C# side can win a fight even when steering ends prematurely.
    # Demand the matching protocol evidence before accepting the recording.
    wire=(folder/"gesture.log").read_text().splitlines()
    starts=[r.split()[0] for r in wire if " CAST blue " in r]
    ends=[r.split()[0] for r in wire if " END blue " in r]
    if starts!=ends:
        raise RuntimeError("Missing Blue release evidence. Re-run the gesture test.")
    if "PASS duel proof " in outcome and "PASS duel retry and exit" in outcome and "PASS duel\n" in outcome:
        # No cuts between the opening and the actual end of the match.
        start=int(ticks[0])
        return int(width),int(height),ticks,events,[(start,start+2*((int(ticks[-1])-start)//2+1))]
    if "PASS gesture" not in outcome:
        raise RuntimeError("Only a verified, camera-free run can be exported.")
    first=lambda k: next(t for t,i,*_ in events if i==k)
    red=first("RedLock")
    blue=max(int(v[1]) for v in frames if v[3]=="4" and v[4]=="5")
    field=max(t for t,i,*_ in events if i=="VoidLock")
    melee=min(int(v[1]) for v in frames if v[4]=="6")
    # New targets are placed between the spell and attack checks. Hard cuts
    # at rest keep the test setup change out of the close-up of the hand.
    spans=[(red-52,blue+6),(field-18,melee-2),(melee,int(ticks[-1])+1)]
    spans=[(a,b-(b-a)%2) for a,b in spans]
    return int(width),int(height),ticks,events,spans


def mix(folder,events,last):
    """Reconstruct the mod's local cue mix from the same WAV buffers and game ticks."""
    voice_dir=ROOT/"本地语音"
    if not voice_dir.exists():
        voice_dir=ROOT/"work/impact-audio/dialogue"
    effects_dir=ROOT/"FocusProbe/Assets/Sounds"
    speech=np.zeros((last*SAMPLES,2),np.float32)
    effects=np.zeros_like(speech)
    duck=np.ones(last*SAMPLES,np.float32)
    events_used=[]
    live={}
    for i,(tick,name,gain,pan,pitch) in enumerate(events):
        if name=="@stop": continue
        if name.startswith("@"):
            key=name[1:]
            if gain==0:
                live.pop(key,None)
                continue
            if key not in live:
                sr,data=wavfile.read(effects_dir/(key+".wav"))
                assert sr==RATE and data.ndim==1 and pitch==0
                live[key]=[data.astype(float)/32768,tick]
            sample,first=live[key]
            start=tick*SAMPLES
            stop=min(start+SAMPLES,len(effects))
            idx=(np.arange(start,stop)-first*SAMPLES)%len(sample)
            effects[start:stop]+=sample[idx,None]*gain*np.array([1-max(pan,0),1+min(pan,0)])
            continue
        spoken=name.endswith(("Lock","Cast"))
        path=(voice_dir if spoken else effects_dir)/(name+".wav")
        sr,y=wavfile.read(path)
        if y.ndim!=1 or sr!=RATE or y.dtype!=np.int16:
            raise ValueError(f"Unexpected sample format in {path}")
        x=y.astype(np.float32)/32768
        if pitch:
            x=np.interp(np.arange(0,len(x),2**pitch),np.arange(len(x)),x)
        p=tick*SAMPLES
        if p>=len(duck):continue
        end=min(p+len(x),len(duck))
        if spoken:
            stop=next((t*SAMPLES for t,k,*_ in events[i+1:] if k=="@stop" or k.endswith(("Lock","Cast"))),end)
            if stop<end:
                end=stop
                n=min(end-p,int(.012*RATE))
                if n>0:x[end-p-n:end-p]*=np.linspace(1,0,n)
            duck[p:end+2*SAMPLES]=.55
        volume=gain*np.array([1-max(pan,0),1+min(pan,0)])
        dest=speech if spoken else effects
        dest[p:end]+=x[:end-p,None]*volume
        events_used.append((tick,name))
    raw=speech+effects*duck[:,None]
    sound=np.tanh(raw*1.15)*.965
    print("Used",len(events_used),"game cues, sample peak",round(float(abs(sound).max()),3))
    return sound


def render(folder,output):
    path=ROOT/"work/impact-audio/ffmpeg"
    ffmpeg=str(path) if path.is_file() else shutil.which("ffmpeg")
    if not ffmpeg:raise RuntimeError("ffmpeg is required for opt-in export only")
    width,height,ticks,events,spans=schedule(folder)
    stride=width*height*4
    pixels=folder/"combat.rgba"
    if pixels.stat().st_size!=len(ticks)*stride:raise ValueError("Incomplete recording")
    audio=mix(folder,events,int(ticks[-1])+2)
    frames=[]
    clips=[]
    offsets=[]
    for start,end in spans:
        offsets.append([start,end,len(frames)/30])
        for t in range(start,end,2):
            idx=np.searchsorted(ticks,t)
            if idx>=len(ticks) or (idx and ticks[idx]-t>t-ticks[idx-1]):idx-=1
            frames.append(int(idx))
        section=audio[start*SAMPLES:end*SAMPLES].copy()
        n=min(int(RATE*.028),len(section)//2)
        section[:n]*=np.linspace(0,1,n)[:,None]
        section[-n:]*=np.linspace(1,0,n)[:,None]
        clips.append(section)
    track=np.concatenate(clips)
    assert len(track)*30==RATE*len(frames)
    wav=folder/"demo-mix.wav"
    wavfile.write(wav,RATE,(track*32767).astype(np.int16))
    print("Cuts (source ticks and output second)",offsets)
    print("Frames",len(frames),"duration",round(len(frames)/30,2),"largest step",np.diff(ticks).max())
    output.parent.mkdir(exist_ok=True,parents=True)
    tmp=output.with_name("."+output.name+".partial.mp4")
    args=[ffmpeg,"-v","error","-nostdin","-y","-f","rawvideo","-pix_fmt","rgba",
          "-s",f"{width}x{height}","-r","30","-i","pipe:0","-i",str(wav),
          "-c:v","libx264","-threads","4","-preset","fast","-crf","15","-pix_fmt","yuv420p",
          "-vf","scale=out_color_matrix=bt709","-colorspace","bt709","-color_primaries","bt709",
          "-color_trc","bt709","-c:a","aac","-b:a","192k","-movflags","+faststart",
          "-metadata","title=Focus Probe · 暮色天台","-metadata","comment=FocusLab | tModLoader | Recorded gesture replay and synchronized local game cues",
          str(tmp)]
    with pixels.open("rb") as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
            try:
                for frame in frames:
                    proc.stdin.write(data[stride*frame:stride*(frame+1)])
            finally:
                proc.stdin.close()
            if proc.wait()!=0:raise RuntimeError("ffmpeg export failed")
    subprocess.run([ffmpeg,"-v","error","-xerror","-i",str(tmp),"-f","null","-"],check=True)
    os.replace(tmp,output)
    (folder/"cut-list.json").write_text(json.dumps(dict(frames=len(frames),fps=30,spans=offsets),indent=2))
    print(output)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("output",type=Path)
    opt=parser.parse_args()
    folder=opt.folder.resolve()
    if folder.parent!=ROOT/"work" or not folder.name.startswith("FocusQA.") or not (folder/"focus-test.profile").exists():
        raise SystemExit("Only an isolated FocusQA folder is supported.")
    render(folder,opt.output)
