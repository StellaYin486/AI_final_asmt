"""Optional replay diagnostic. No reassignment of multi-hand frames and no interpolation."""
import numpy as np
from .features import flick_trace, measure


def candidate(rows, width, height, pair):
    if pair not in ("pinch8", "pinch12"):
        raise ValueError("请选择一对指尖")
    t, gaps, sizes, anchors = [], [], [], []
    for row in rows:
        t.append(row["t"])
        p = row["points"]
        try:
            m = measure(p,width,height) if p is not None else None
        except ValueError:
            m = None
        gaps.append(None if m is None else m[pair])
        sizes.append(None if m is None else m["span"])
        anchors.append(None if m is None else
                       np.asarray(p)[[0,5,9,17],:2] * [width,height])
    keep = [True]*len(t)
    for i in range(1,len(t)-1):
        if gaps[i] is not None or gaps[i-1] is None or gaps[i+1] is None:
            continue
        if t[i+1]-t[i-1] > .085:
            continue
        before,after = sizes[i-1],sizes[i+1]
        if not .7<after/before<1.4:
            continue
        if np.max(np.linalg.norm(anchors[i-1]-anchors[i+1], axis=1)) > .6*min(before,after):
            continue
        keep[i] = False
    result = flick_trace([v for k,v in zip(keep,t) if k],
                         [g for k,g in zip(keep,gaps) if k],hold_exit=.35)
    result["bridged"] = keep.count(False)
    return result
