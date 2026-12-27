"""Causal diagnostics for a stationary, edge-on palm and moving fingers.

The module and entry point retain their original names for local replay tools.
All cutoffs are provisional. Relative landmark z is not measured depth.
"""
from collections import deque
from statistics import median
import math
import numpy as np

from .protocol import TURN_LENGTH, CASTS

VERSION = "fingers-v2"
HOLD = .25
MAX_DT = .100
CONFIRM = .045
TIPS = [8, 12, 16, 20]
BASES = [5, 9, 13, 17]


def shape(points, width, height):
    """Estimate contact, extension and fingertip directions in palm units."""
    if points is None:
        return None
    p = np.asarray(points, dtype=float)
    if p.shape != (21, 3) or not np.isfinite(p).all() or width <= 0 or height <= 0:
        return None
    p = p * (width, height, width)
    xy = p[:, :2]
    norm = np.linalg.norm
    cross, up = p[17] - p[5], p[9] - p[0]
    span = max(norm(cross[:2]), norm(up[:2]))
    if span < 14 or not (-.03*width <= xy[0,0] <= 1.03*width and -.03*height <= xy[0,1] <= 1.03*height):
        return None
    scale = max(norm(cross), norm(up))
    digits = p[TIPS] - p[BASES]
    reach = norm(digits, axis=1)
    bones = norm(np.diff(p[5:].reshape(4,4,3), axis=1), axis=2)
    if np.min(reach) < 1e-6 or np.min(bones) < 1e-6:
        return None
    straight = reach / bones.sum(axis=1)
    thumb = norm(p[4]-p[2]) / max(norm(p[3]-p[2])+norm(p[4]-p[3]), 1e-6)
    # Check both contacts in the same frame. A very small projected distance
    # by itself can be a side view of an already open hand.
    pairs = [(4,8), (4,12), (8,12)]
    tri = max(norm(xy[i]-xy[j]) for i,j in pairs) / span
    gaps = norm(p[[8,12]]-p[4], axis=1) / scale
    outer = min(straight[2:])
    inner = min(straight[:2])
    # No wrist angle, palm area, change in 2-D spread or minimum speed gate.
    # Keep thumb apart from BOTH tips, even if they overlap in the image.
    opened = (min(gaps) >= .50 and inner >= .92 and outer >= .80 and thumb >= .78
              and (min(gaps) >= .70 or inner >= .965))
    charging = (tri <= .56 and max(gaps) <= .68 and min(gaps) < .50
                and outer >= .83)
    return dict(tri=float(tri), span=float(span), outer=float(outer), inner=float(inner),
                separation=float(min(gaps)), charging=bool(charging), opened=bool(opened),
                toward=float(np.mean(-digits[:2,2]/reach[:2])),
                # MCP-relative offsets remove translation and scale. The motion
                # of the two active fingers must be seen, not just the thumb.
                fingers=digits[:2]/scale, palm=xy[[0,*BASES]], wrist=tuple(float(v) for v in xy[0]))


def _continuous(a, b, after_gap):
    small = min(a["span"], b["span"])
    if after_gap:
        # When one detection was ambiguous, check the wrist and four MCPs
        # across the gap. No interpolation or choosing one of two hands.
        return (max(a["span"], b["span"]) <= 1.4*small and
                np.max(np.linalg.norm(a["palm"]-b["palm"], axis=1)) <= .55*small)
    return (max(a["span"], b["span"]) < small*2 and
            math.dist(a["wrist"], b["wrist"]) <= .90*small)


def _baseline(hold):
    frames = [m for _,m in hold]
    base = {key: float(median(m[key] for m in frames))
            for key in ("span", "separation", "inner", "toward")}
    base["wrist"] = np.median([m["wrist"] for m in frames], axis=0)
    base["fingers"] = np.median([m["fingers"] for m in frames], axis=0)
    return base


def analyze_turn(rows, width, height, *, include_state=False):
    """One possible event per window. No access to class, cue or future rows."""
    out = dict(version=VERSION, armed=False, armed_at=None, fired=False, fired_at=None,
               valid=0, missing=0, multi=0, resets=0, reset_reasons={},
               first_motion=None, first_open=None, first_candidate=None,
               peak_motion=None, peak_toward=None, min_tri=None)
    hold = deque()
    baseline = last = candidate = previous_t = last_t = None
    lost = 0

    def reset(reason):
        nonlocal baseline, candidate
        if baseline is not None:
            out["resets"] += 1
            reasons = out["reset_reasons"]
            reasons[reason] = reasons.get(reason, 0) + 1
        hold.clear()
        baseline = candidate = None

    for row in rows:
        t = float(row["t"])
        if not math.isfinite(t) or t < 0 or (previous_t is not None and t <= previous_t):
            raise ValueError("Frame time must be finite and increasing")
        previous_t = t
        if t >= TURN_LENGTH:
            break
        n = row.get("count", int(row.get("points") is not None))
        m = shape(row.get("points"), width, height) if n == 1 else None
        if m is None:
            out["missing"] += 1
            out["multi"] += int(n > 1)
            lost += 1
            # Ambiguity always breaks confirmation. A single multi-hand
            # frame can preserve a charge only if opening had already begun.
            can_bridge = n <= 1 or candidate is not None
            candidate = None
            if not out["fired"] and (not can_bridge or lost > 1):
                reset("multi" if n > 1 else "gap")
            continue
        out["valid"] += 1
        if out["fired"]:
            continue
        if last is not None:
            if t-last_t > MAX_DT + 1e-8:
                reset("gap")
            elif not _continuous(last,m,lost > 0):
                reset("jump")
        last, last_t, lost = m, t, 0
        out["min_tri"] = m["tri"] if out["min_tri"] is None else min(m["tri"], out["min_tri"])
        if baseline is None:
            if not m["charging"]:
                hold.clear()
                continue
            hold.append((t,m))
            while len(hold) > 3 and t-hold[1][0] >= HOLD:
                hold.popleft()
            if len(hold) < 4 or t-hold[0][0] < HOLD-1e-8:
                continue
            if max(b["tri"] for _,b in hold)-min(b["tri"] for _,b in hold) > .24:
                continue
            base = _baseline(hold)
            if any(math.dist(b["wrist"],base["wrist"]) > .35*base["span"] for _,b in hold):
                continue
            baseline = base
            hold.clear()
            if not out["armed"]:
                out.update(armed=True, armed_at=t)
            continue
        if math.dist(m["wrist"],baseline["wrist"]) > .80*baseline["span"]:
            reset("drift")
            continue
        # Compare directly to the held pose, even on a long, slow opening.
        # Neither a foreshortened projection nor lost tracking counts as motion.
        displacement = np.linalg.norm(m["fingers"]-baseline["fingers"], axis=1)
        motion = float(np.min(displacement))
        out["peak_motion"] = max(motion, out["peak_motion"] or 0.)
        out["peak_toward"] = max(m["toward"], out["peak_toward"] if out["peak_toward"] is not None else -1.)
        moved = motion >= .20 or m["inner"]-baseline["inner"] >= .16
        if moved and out["first_motion"] is None:
            out["first_motion"] = t
        if m["opened"] and out["first_open"] is None:
            out["first_open"] = t
        # Signed depth is a corroborating cue, not a required *change* of
        # direction. A clearly uncurled pair can tolerate noisier depth.
        toward_screen = (m["toward"] >= .42 or
                         (m["toward"] >= .20 and m["inner"]-baseline["inner"] >= .16))
        released = (moved and m["opened"] and toward_screen and
                    m["separation"]-baseline["separation"] >= .12)
        if not released:
            candidate = None
        elif candidate is None:
            candidate = t
            if out["first_candidate"] is None:
                out["first_candidate"] = t
        elif t-candidate >= CONFIRM:
            out.update(fired=True, fired_at=t)
    if include_state:
        # For paired evaluation only. "armed" records a past lock even if
        # a tracking break has cancelled it before the instruction appeared.
        out["locked"] = baseline is not None and not out["fired"]
    return out


def verdict(trial):
    """Compare only after inference. Keep false activations before the cue."""
    if trial.get("interrupted") or trial.get("cue_s") is None:
        return "中断或缺少提示"
    result = trial["quality"]["turn"]
    if result["fired"]:
        if result["fired_at"] < trial["cue_s"]:
            return "提前触发"
        return "正确释放" if trial["label"] in CASTS else "误释放"
    return "未释放" if trial["label"] in CASTS else "正确拒绝"


def report(session):
    """Render the diagnostic table only for the exploratory batch."""
    from .session import load_json
    from .protocol import LABELS
    trials = [load_json(session.path/f"trial_{i:03d}.json") for i in range(1,session.index+1)]
    casts = [a for a in trials if a["label"] in CASTS]
    controls = [a for a in trials if a["label"] not in CASTS]
    ok = sum(verdict(a)=="正确释放" for a in casts)
    rejected = sum(verdict(a)=="正确拒绝" for a in controls)
    false = sum(a["quality"]["turn"]["fired"] for a in controls)
    early = sum(verdict(a)=="提前触发" for a in trials)
    interrupted = sum(verdict(a)=="中断或缺少提示" for a in trials)
    lines = [f"# 茈 · 指尖实验　{len(trials)}/{len(session.meta['labels'])}", "",
             "左手侧立，手掌基本固定。拇、食、中指捏合，无名指和小指伸直。快慢全开均计为释放。", "",
             f"完整动作正确释放 {ok}/{len(casts)}，对照正确拒绝 {rejected}/{len(controls)}，对照触发 {false} 次，提前触发 {early} 次，中断或缺提示 {interrupted} 次。", ""]
    for key in CASTS:
        subset = [a for a in casts if a["label"] == key]
        hits = sum(verdict(a)=="正确释放" for a in subset)
        lines.append(f"- {LABELS[key][0]} 正确释放 {hits}/{len(subset)}")
    lines += ["", "以采样开始为零点，单位为秒。算法只读取关键点及时间，事后才核对动作和提示。提示到确认的间隔包括人的反应时间。",
              "", "|次序|动作|提示|蓄力|指尖运动|全开|满足条件|释放|单手帧|多手帧|重置原因|结果|",
              "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    names = {"multi":"多手","gap":"断帧","jump":"跳变","drift":"手腕移动"}
    def stamp(t):
        return "—" if t is None else f"{t:.2f}"
    for a in trials:
        r = a["quality"]["turn"]
        timing = [a["cue_s"],r["armed_at"],r["first_motion"],r["first_open"],r["first_candidate"],r["fired_at"]]
        reasons = "、".join(f"{names[k]}×{v}" for k,v in r["reset_reasons"].items()) or "—"
        cells = [str(a["trial"]), LABELS[a["label"]][0], *map(stamp,timing),
                 f"{r['valid']}/{len(a['rows'])}", str(r["multi"]), reasons, verdict(a)]
        lines.append("|"+"|".join(cells)+"|")
    lines += ["", "各列显示对应证据首次出现的时间。重置后须重新蓄力。未检出手或多手的帧不作为释放证据。",
              "", "本批仅用于调试，不能当作独立测试准确率。"]
    return "\n".join(lines)+"\n"
