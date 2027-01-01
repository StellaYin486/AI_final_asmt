"""One request, one stream of landmarks, at most one locked skill.

Times are capture seconds relative to the request. This module never opens
a camera, reads a prompt, runs a detector, writes files or calls the game.
"""
from collections import Counter, deque
from math import isfinite

import numpy as np

from . import blue, blue2, fingers3, purple_track, red4, void3, void4
from .session import observation as _single

LEGACY_VERSION = "joint-1"
V2 = "joint-2"
VERSION = "joint-3"
RULES = (LEGACY_VERSION, V2, VERSION)
VOICE_S = 1.50
WAIT_S = 4.
CHARGE_S = 4.
SIDE_WINDOW = .20
# Four observations at nominal 15 Hz can span 200.02 ms on this camera.
# Only use a boundary observation for unanimous hand votes, never for the model.
VOTE_JITTER_S = .001
EPS = 1e-6
TAGS = ("Left", "Right")
LEFT = ("red", "purple")
CAL = ("cal_right", "cal_fist", "cal_left")


def void_rule(version):
    """Use the same per-frame seal evidence for live decisions and diagnosis."""
    if version not in RULES:
        raise ValueError("未知的联合识别规则版本")
    return void4 if version == VERSION else void3


def observation(t, hands):
    """Serialise the detector result once. Keep both hands if they overlap."""
    if not isfinite(t) or t < 0 or len(hands) > 2:
        raise ValueError("无效的相机时间或手数")
    row = _single(t, hands)
    if len(hands) == 2:
        row["hands"] = [dict(points=_single(t, [h])["points"], side=h[1]) for h in hands]
    return row


def calibration(records):
    """Calibrate actual right palm, right fist and left palm, in that order.

    Label mapping, palm orientation and game steering inversion are separate.
    Require a usable majority of the whole clip, not just of detected hands.
    """
    cfg = dict(ready=False, valid=True, right_tag=None, left_tag=None,
               fist_tag=None, mirrored=None, note="等待右手校准")

    def fail(note):
        return dict(cfg, valid=False, note=note)

    if len(records) > len(CAL):
        return fail("校准记录过多")
    notes = []
    for i, clip in enumerate(records):
        if clip["label"] != CAL[i] or clip.get("interrupted"):
            return fail("校准顺序有误或被中断")
        name = ("右手张掌", "右手握拳", "左手张掌")[i]
        votes = Counter()
        for row in clip["rows"]:
            if row["count"] != 1 or row.get("raw_count", 1) != 1 or row.get("side") not in TAGS:
                continue
            pose = blue.measure(row["points"], clip["width"], clip["height"])
            if pose is None or abs(pose.normal_z) < .50:
                continue
            matches = pose.fist if i == 1 else pose.opened
            if matches:
                votes[row["side"], pose.normal_z > 0] += 1
        n = len(clip["rows"])
        if not votes or sum(votes.values()) < max(8, .60 * n):
            return fail(name + "有效帧不足，请只让指定手入镜并朝向屏幕")
        (tag, positive), support = votes.most_common(1)[0]
        if support < .80 * sum(votes.values()):
            return fail(name + "手别或掌向不稳定，请重试")
        if i == 0:
            cfg.update(right_tag=tag, mirrored=bool(positive))
        elif i == 1:
            if positive != cfg["mirrored"] or tag != cfg["right_tag"]:
                return fail("握拳与右手张掌不一致，请保持拳心朝屏幕")
            cfg["fist_tag"] = tag
        else:
            if positive == cfg["mirrored"] or tag == cfg["right_tag"]:
                return fail("两手无法区分，请换左手张掌并正对屏幕")
            cfg["left_tag"] = tag
        notes.append(f"{name} {support}/{n}")
    if notes:
        cfg.update(ready=len(records) == 3, note="，".join(notes))
    return cfg


class Tracker:
    """Per-request adapter. push and close each return one event or None.

    In pilot mode the four existing rules propose locks. An optional learned
    classifier may veto a proposal based on recent observations, never on a
    task name. A veto cannot force a different skill to fire.
    """
    def __init__(self, width, height, config, *, voice_s=VOICE_S, invert_x=False,
                 classify=None, continuous=False):
        self.cfg = dict(config)
        self.rule = self.cfg.get("rule", VERSION)
        if self.rule not in RULES:
            raise ValueError("未知的联合识别规则版本")
        if (not self.cfg.get("ready") or not self.cfg.get("valid", True)
                or self.cfg.get("right_tag") not in TAGS
                or self.cfg.get("left_tag") not in TAGS
                or self.cfg["right_tag"] == self.cfg["left_tag"]
                or self.cfg.get("fist_tag") != self.cfg["right_tag"]
                or not isinstance(self.cfg.get("mirrored"), bool)):
            raise ValueError("需要完成左右手校准")
        if not all(isfinite(v) and v > 0 for v in (width, height, voice_s)):
            raise ValueError("画面尺寸与保持时长必须为正")
        self.width, self.height = width, height
        self.voice_s, self.invert_x = voice_s, invert_x
        self.classify = classify
        self.state, self.skill, self.locked_at = "waiting", None, None
        # Only the search phase may be open-ended. Once locked all existing
        # charge, release, seal and tracking limits remain unchanged.
        self.continuous = continuous
        self._last, self._deadline, self._seq = None, (float("inf") if continuous else WAIT_S), 0
        self._recent = deque(maxlen=128)
        self._reset_candidates()

    def _reset_candidates(self):
        size = self.width, self.height
        if self.rule == LEGACY_VERSION:
            purple = fingers3.Tracker(*size)
        else:
            tracker = purple_track.Tracker if self.rule == V2 else purple_track.StableTracker
            purple = tracker(*size, self.cfg["left_tag"])
        self._left = {"red": red4.Tracker(*size), "purple": purple}
        if self.continuous:
            for candidate in self._left.values():
                candidate.window_s = float("inf")
        self._blue = blue2.Tracker(*size, mirrored=self.cfg["mirrored"],
                                   right_tag=self.cfg["right_tag"], fist_tag=self.cfg["fist_tag"],
                                   invert_x=self.invert_x, recover_open=self.continuous)
        self._void = void_rule(self.rule).Tracker(
            *size, right_tag=self.cfg["right_tag"], voice_s=self.voice_s)
        self._recent.clear()

    @property
    def done(self):
        return self.state in ("cast", "cancelled", "ended")

    def blue_release_info(self):
        """Coarse, per-action diagnostics only. No coordinates or camera frames."""
        return (self._blue.release_reset or "none", self._blue.release_max_gap_ms,
                self._blue.release_bridges)

    def _emit(self, t, kind, *, reason=None, charge=None, axis=0., tracked=False):
        self._seq += 1
        return dict(t=t, seq=self._seq, event=kind, skill=self.skill, reason=reason,
                    axis=float(axis), tracked=bool(tracked), charge_s=charge)

    def close(self, t, reason="timeout"):
        """Idempotent cancellation. Use end after Blue has already fired."""
        if self.done:
            return None
        t = float(t)
        if not isfinite(t) or t < 0 or (self._last is not None and t < self._last):
            raise ValueError("结束时间不能早于已接收帧")
        if self.state == "active":
            self._blue.end(reason)
            self.state = "ended"
            return self._emit(t, "end", reason=reason)
        self.state = "cancelled"
        return self._emit(t, "cancel", reason=reason)

    def _cast(self, t, onset):
        self.state = "active" if self.skill == "blue" else "cast"
        return self._emit(t, "cast", charge=onset-self.locked_at, tracked=self.state == "active")

    def _row(self, raw, t):
        # Strip all annotations. In particular, never pass a prior score or
        # task label into either the candidate rules or the classifier.
        count = raw["count"]
        n = max(count, raw.get("raw_count", count))
        p, tag = raw.get("points"), raw.get("side")
        if n > 1:
            # Only a previously locked and already released Blue can coexist
            # with the keyboard hand. Never select the first array element.
            if self.state != "active" or n != 2:
                return dict(t=t, count=2, raw_count=n, side=None, points=None)
            hands = raw.get("hands", ())
            if len(hands) == 2 and {h["side"] for h in hands} == set(TAGS):
                h = next(h for h in hands if h["side"] == self.cfg["right_tag"])
                p, tag, count = h["points"], h["side"], 1
            elif hands or count != 1 or tag != self.cfg["right_tag"]:
                count = 0
        if count == 1 and tag in TAGS and p is not None:
            arr = np.asarray(p, dtype=float)
            if arr.shape == (21, 3) and np.isfinite(arr).all():
                return dict(t=t, count=1, raw_count=n, points=p, side=tag)
        return dict(t=t, count=0, raw_count=n, points=None, side=None)

    def _wait(self, row):
        t = row["t"]
        if row["count"] > 1:
            if self._recent:
                self._reset_candidates()
            return None
        self._recent.append(row)
        expired = None
        while t - self._recent[0]["t"] > SIDE_WINDOW + EPS:
            expired = self._recent.popleft()
        for rule in self._left.values():
            rule.push(row)
        proposals = [k for k, rule in self._left.items() if rule.locked]
        if self._blue.push(row).event == "arm":
            proposals.append("blue")
        if self._void.push(row)["event"] == "lock":
            proposals.append("void")
        if not proposals:
            return None

        votes = Counter(r["side"] for r in self._recent if r["count"] == 1)
        n = sum(votes.values())
        eligible = []
        for k in proposals:
            tag = self.cfg["left_tag" if k in LEFT else "right_tag"]
            boundary = (self.rule == VERSION and k in ("purple", "void")
                        and n == votes[tag] == 3 and len(self._recent) == 3
                        and expired is not None and expired["side"] == tag
                        and t - expired["t"] <= SIDE_WINDOW + VOTE_JITTER_S)
            if (n >= 4 and votes[tag] >= .70*n and row["side"] == tag) or boundary:
                eligible.append(k)
        if len(eligible) != 1:
            self._reset_candidates()
            return None
        skill = eligible[0]
        if self.classify is not None and self.classify(tuple(self._recent)) != skill:
            self._reset_candidates()
            return None
        self.state, self.skill, self.locked_at = "locked", skill, t
        self._deadline = t + (self.voice_s + void3.GRACE_S if skill == "void" else CHARGE_S)
        if skill in LEFT:
            self._left[skill].window_s = self._deadline
        self._recent.clear()
        return self._emit(t, "lock")

    def push(self, raw):
        if self.done:
            return None
        t = float(raw["t"])
        if not isfinite(t) or t < 0 or (self._last is not None and t <= self._last):
            raise ValueError("采集时间应从本轮开始计算并严格递增")
        self._last = t
        if self.state != "active" and t >= self._deadline:
            return self.close(t)
        row = self._row(raw, t)
        if self.state == "waiting":
            return self._wait(row)
        if self.skill in LEFT:
            # Red and legacy Purple treat a tag conflict as a missing frame.
            # New Purple separately checks continuity after the left-hand lock.
            if self.skill == "purple" and self.rule != LEGACY_VERSION:
                if row["count"] == 2 and row["raw_count"] == 2:
                    row["hands"] = raw.get("hands", ())
            elif row["count"] == 1 and row["side"] != self.cfg["left_tag"]:
                row = dict(t=t, count=0, points=None, side=None)
            rule = self._left[self.skill]
            rule.push(row)
            if rule.fired:
                return self._cast(t, rule.release_onset)
            if not rule.locked:
                return self.close(t, "reset")
        elif self.skill == "void":
            out = self._void.push(row)
            if out["event"] == "cast":
                return self._cast(t, t)
            if out["event"] == "cancel":
                return self.close(t, out["reason"])
        else:
            out = self._blue.push(row)
            if out.event == "end":
                return self.close(t, self._blue.end_reason)
            if out.event == "cast":
                return self._cast(t, t)
            if self.state == "active":
                return self._emit(t, "axis", axis=out.axis, tracked=self._blue.tracked)
            if out.state != "armed":
                return self.close(t, "reset")
        return None
