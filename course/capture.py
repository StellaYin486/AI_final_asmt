"""Reader for the opt-in game capture. No camera, desktop or microphones."""
from bisect import bisect_right
import csv
from dataclasses import dataclass
from pathlib import Path
import zlib

import numpy as np

from .audit import analyze, load


@dataclass(frozen=True)
class Shot:
    time: int
    start: int
    size: int
    tick: int
    state: str
    skill: str
    count: int
    axis: int
    void: int


class Recording:
    def __init__(self, folder):
        self.path = Path(folder)
        meta, items = load(self.path)
        self.results = analyze(self.path)
        self.live = meta["source"]=="camera"
        self.frames = self.path/"course.frames"
        self.shots = []
        with (self.path/"course-video.csv").open(encoding="utf-8") as stream:
            rows = csv.reader(stream)
            header, width, height, source = next(rows)
            if header!="size" or source!=("live" if self.live else "replay"):
                raise ValueError("录像与输入来源不匹配。")
            self.size = int(width),int(height)
            if min(self.size)<1 or self.size[0]*self.size[1]>2100000:
                raise ValueError("画面尺寸异常。")
            pos=0
            for row in rows:
                t,start,size,tick,state,key,count,axis,void=row
                shot=Shot(int(t),int(start),int(size),int(tick),state,key,int(count),int(axis),int(void))
                if (shot.start!=pos or shot.size<=0 or (self.shots and shot.time<=self.shots[-1].time)):
                    raise ValueError("录像索引或时间不连续。")
                self.shots.append(shot)
                pos+=shot.size
        if not self.shots or pos!=self.frames.stat().st_size:
            raise ValueError("录像未写完或末帧不完整。")
        self.times=[s.time for s in self.shots]
        self.items=items
        self.timing=[r["unix_ms"] for r in items]
        self.rounds=self.results["records"]
        self.poses=[s for s in items if s["kind"]=="frame"]
        self.pt=[s["unix_ms"] for s in self.poses]
        self.actions=[s for s in items if s["kind"]=="wire" and s["body"].startswith(("CAST ","LOCK "))]
        self.wall_gaps=[i for i in range(1,len(self.times)) if self.times[i]-self.times[i-1]>300]
        self.current=None

    def spans(self):
        # Timestamp gaps in scripted footage occur during still-image export.
        # Never stretch the preceding frame across the export/reset interval.
        if not self.live:
            end=self.shots[self.wall_gaps[0]-1] if self.wall_gaps else self.shots[-1]
            if self.rounds and end.time<self.rounds[-1]["end"]-100:
                raise ValueError("连战录像在最后一个动作前中断。")
            return [(self.shots[0].time,end.time+30)]
        spans=[]
        for lo,hi in zip([0,*self.wall_gaps],[*self.wall_gaps,len(self.shots)]):
            if hi-lo>2:
                spans.append((self.times[lo],self.times[hi-1]+30))
        return spans

    def read_frame(self,f,index):
        item=self.shots[index]
        f.seek(item.start)
        z=zlib.decompressobj()
        width,height=self.size
        pixels=z.decompress(f.read(item.size),width*height*4+1)
        if not z.eof or z.unused_data or len(pixels)!=width*height*4:
            raise ValueError(f"游戏画面 {index} 无法解压。")
        return np.frombuffer(pixels,np.uint8).reshape((height,width,4))

    def index(self,t):
        return max(0,bisect_right(self.times,t)-1)

    def context(self,t):
        stage=self.shots[self.index(t)]
        query=bisect_right(self.timing,t)-1
        if query<0:
            return stage,None,None,None
        record=self.items[query]
        n=record["number"]
        idx=bisect_right(self.pt,t)-1
        pose=self.poses[idx] if idx>=0 and self.poses[idx]["number"]==n else None
        # A cast image may remain up to 1.35 s in the recap, explicitly marked.
        if record["kind"]=="close" and t-record["unix_ms"]>1350:
            return stage,None,None,None
        pred=None
        for j in range(idx,-1,-1):
            x=self.poses[j]
            if x["number"]!=n:
                break
            if x.get("prediction") is not None:
                pred=x["prediction"]
                break
        return stage,record,pose,pred

    def verify(self):
        with self.frames.open("rb") as f:
            for index in range(len(self.shots)):
                self.read_frame(f,index)
        for row in self.rounds:
            if row["cast"] and not row["source_confirmed"]:
                raise ValueError(f"游戏未确认第 {row['n']} 轮。")
        return dict(frames=len(self.times),duration_ms=sum(b-a for a,b in self.spans()),
                    spans=self.spans(),gaps=self.wall_gaps,source="camera" if self.live else "training-replay")
