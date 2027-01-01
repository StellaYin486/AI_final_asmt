"""Join local, consented landmark clips. No camera, labels or cue times enter the detector.

A 1.1 second open interval is represented by empty frames after each clip.
This checks an uninterrupted session and end-of-clip behavior, not daily-life
false positive rates. No original recording or historical score is modified.
"""
from collections import Counter
from pathlib import Path
import json
import socket
import sys
import time

import numpy as np
from ai_backend.gesture_link import LiveLink, process_frame, selected_model
from ai_backend.always import new_key

SOURCE = Path(__file__).resolve().parents[1]/"work/gesture_mixed"


class Playback:
    def __init__(self, model):
        self.key = new_key()
        self.at = 100.
        self.link = LiveLink(0, model=model, watch_key=self.key, clock=lambda:self.at, log=self.record)
        self.image = np.zeros((360,640,3),np.uint8)
        self.client = None
        self.wire = []
        self.last = self.at

    def record(self, message):
        fields=message.split()
        if fields[0].startswith("round=") and fields[2] in ("LOCK","CAST","CANCEL","END"):
            self.wire.append((fields[2],fields[3] if len(fields)>3 else None, self.at))

    def detect(self, raw):
        return raw, self.hands, 0.

    def frame(self, t, hands):
        if self.link.current is None:
            if self.client is not None:
                self.client.close()
            self.at=t-.001
            self.client=socket.create_connection(("127.0.0.1",self.link.port), timeout=1.)
            self.client.sendall(f"FOCUS/2 {new_key()} 0 WATCH {self.key}\n".encode("ascii"))
            for _ in range(500):
                if self.link.poll():break
                time.sleep(.0005)
            if self.link.current is None:raise RuntimeError("WATCH handshake failed")
        self.at=t+.060
        self.hands = hands
        process_frame(self.link,self,self.image,t)
        self.last=t

    def clip(self,rows):
        start = self.last + 1/30
        self.wire.clear()
        for r in rows:
            if r["count"] == 1:
                points = [(r["points"],r["side"])]
            else:
                points=[(h["points"],h["side"]) for h in r.get("hands",())]
            if len(points) != r["count"]:
                raise ValueError("Missing hand evidence")
            self.frame(start+r["t"],points)
        for i in range(33):
            self.frame(self.last+1/30,[])
        return list(self.wire)

    def close(self):
        self.link.__exit__(None,None,None)
        if self.client is not None:self.client.close()


def replay():
    model=selected_model("svm")
    results=[]
    for folder in sorted(SOURCE.glob("*")):
        if not (folder/"session.json").is_file():continue
        phase=json.loads((folder/"session.json").read_text())["phase"]
        if phase not in ("train_desk","train_angle","train_light","val","test"):continue
        machine=Playback(model)
        count=Counter()
        problems=[]
        try:
            # Run label-free detection first. Score only afterward.
            for file in sorted(folder.glob("trial_*.json"))[3:]:
                clip=json.loads(file.read_text())
                if (clip["width"],clip["height"])!=(640,360) or clip["interrupted"]:
                    raise ValueError("Different acquisition conditions")
                events=machine.clip(clip["rows"])
                casts=[label for kind,label,_ in events if kind=="CAST"]
                locks=[label for kind,label,_ in events if kind=="LOCK"]
                intended=clip["expected"]
                desired=[intended] if intended else []
                count["clips"]+=1
                count["expected_casts" if intended else "expected_silent"]+=1
                if casts==desired:count["correct_casts" if intended else "silent_ok"]+=1
                if clip["skill"]=="other":
                    count["negative_controls"]+=1
                    if locks:count["negative_locks"]+=1
                    if casts:count["negative_casts"]+=1
                if len(casts)>1:count["multiple_casts"]+=1
                if casts!=desired or len(locks)>1 or (locks and locks[0]!=clip["skill"]):
                    problems.append(dict(n=clip["trial"],task=clip["label"],expected=desired,locks=locks,casts=casts))
        finally:
            machine.close()
        result=dict(phase=phase, counts=dict(count), edge_cases=problems, inferences=machine.link.inferences,
                    sessions=machine.link.rounds, idle_skips=machine.link.watch.skipped)
        results.append(result)
        print(phase,dict(count),problems,flush=True)
    return results


if __name__=="__main__":
    data=replay()
    if not data:
        raise SystemExit("没有找到本机采集记录。没有生成空成绩。")
    if len(sys.argv)==2:
        Path(sys.argv[1]).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
