"""Live FOCUS/2 loopback endpoint. One camera loop owns all session state.

No input labels or future observations. One model per process and a distinct
pre-lock window per request. A socket opens one request. Only timed decisions
and steering are sent to the game. The optional local observer is write-only.
"""
from dataclasses import dataclass
import select
import socket
import time

from gesture_lab import joint
from .red_replay import BEGIN, HOST, MAX_LINE, PORT

# Three mirrored 60-frame checks on this Mac (right palm, right fist, left palm).
# Ship only the mapping. The runtime never searches recorded sessions.
CALIBRATION = dict(ready=True, valid=True, mirrored=True, right_tag="Left",
                   fist_tag="Left", left_tag="Right", rule="joint-3")
CONTROL_MS = 12000
MAX_AGE = .18
# HUD timing only. The detector still accepts an early Purple or Red release.
# This is independent from the four-second safety timeout.
POWER_MS = {"purple": 620, "red": 1120, "void": round(joint.VOICE_S * 1000)}

NAMES = {"red": "赫", "purple": "茈", "blue": "苍", "void": "无量空处"}


def selected_model(mode):
    if mode == "rule":
        return None
    if mode != "svm":
        raise ValueError("FOCUS_ONSET 只接受 svm 或 rule。")
    from .personal_model import load_model
    return load_model()


def milliseconds(t):
    return int(t * 1000 + 1e-9)


@dataclass
class Request:
    key: str
    start: float
    deadline: float
    tracker: joint.Tracker | None = None
    last_frame: float = -1.
    last_ms: int = -1
    locked_ms: int | None = None
    blue_ms: int | None = None
    axis: int = 0
    tracked: bool = False
    seq: int = 0
    onset: object | None = None
    origin_ms: int = 0

    def wire(self, ms):
        # WATCH may be idle for hours. Its event clock starts at LOCK, while
        # the tracker keeps all original camera times and their differences.
        return ms - self.origin_ms


class LiveLink:
    """Poll before and after inference, including on disconnect or timeout."""

    def __init__(self, port=PORT, *, clock=time.monotonic, log=print, model=None, trace=None, panel="off", watch_key=None):
        self.watch = None
        if watch_key is not None:
            from .always import Watch
            if model is None or trace is not None or panel != "off":
                raise ValueError("常开识别需要个人模型，且须与课程采集分开启动。")
            self.watch = Watch(watch_key)
        self.panel = panel
        self.clock, self.log = clock, log
        self.model, self.trace = model, trace
        self.latest = None
        self.rejected = False
        self.last_outcome = ""
        self.outcome_until = 0.
        self.predictions = self.passed = self.rejections = 0
        self.listener = socket.create_server((HOST, port), backlog=2)
        self.listener.setblocking(False)
        self.port = self.listener.getsockname()[1]
        self.conn = self.current = None
        self.buffer = bytearray()
        self.rounds = self.inferences = 0
        self.notice, self.until = "", 0.

    def __enter__(self):
        return self

    def __exit__(self, typ, *_):
        try:
            if self.current:
                self._send("ERROR" if typ else "CANCEL")
        finally:
            self._drop()
            self.listener.close()

    def _trace(self, kind, **data):
        if self.trace is not None:
            self.trace(kind, self.rounds, self.clock(), **data)

    def _drop(self, notice=""):
        if self.current:
            self._trace("close", reason=notice)
            self.last_outcome = notice
            self.outcome_until = self.clock() + 1.35
        if self.conn:
            self.conn.close()
        self.conn = self.current = None
        self.buffer.clear()
        if notice:
            self.notice, self.until = notice, self.clock() + .8

    def _send(self, body):
        req = self.current
        req.seq += 1
        payload = f"FOCUS/2 {req.key} {req.seq} {body}\n".encode("ascii")
        try:
            self.conn.sendall(payload)
        except OSError:
            self._drop("连接已断开")
            return False
        if self.watch and body.startswith("CAST "):
            self.watch.commands += 1
        if not body.startswith("AXIS "):
            self.log(f"round={self.rounds} seq={req.seq} {body}")
            self._trace("wire", body=body, sequence=req.seq)
        return True

    def _receive(self, now):
        if self.conn is None:
            try:
                self.conn, _ = self.listener.accept()
            except BlockingIOError:
                return
            self.conn.settimeout(.025)
            self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.handshake_end = now + .5
        if not self.current and now >= self.handshake_end:
            self._drop()
            return
        if not select.select([self.conn], [], [], 0)[0]:
            return
        block = self.conn.recv(MAX_LINE - len(self.buffer))
        # No additional commands are allowed after BEGIN.
        if self.current or not block:
            self._drop("本轮结束" if self.current else "")
            return
        self.buffer.extend(block)
        if b"\n" not in block and len(self.buffer) < MAX_LINE:
            return
        match = (self.watch.begin if self.watch else BEGIN).fullmatch(self.buffer)
        if not match:
            self._drop()
            return
        self.rounds += 1
        start = self.clock()
        self.latest = None
        self.last_outcome, self.notice, self.rejected = "", "", False
        if self.watch:
            self.watch.connect()
        self.current = Request(match[1].decode("ascii"), start,
                               float("inf") if self.watch else start + joint.WAIT_S)
        self._send("READY")

    def poll(self):
        try:
            self._receive(self.clock())
        except OSError:
            self._drop("连接已断开")
        req = self.current
        if req and self.clock() >= req.deadline:
            if req.blue_ms is not None:
                self._send(f"END blue {req.wire(req.blue_ms + CONTROL_MS)}")
                self._drop("苍 · 已收招")
            else:
                self._send("CANCEL")
                self._drop("本轮超时")
        return self.current

    def accepts(self, req, captured):
        return (req is not None and req is self.current and req.start <= captured
                and 0 <= self.clock() - captured <= MAX_AGE
                and round(captured - req.start, 6) > req.last_frame)

    def submit(self, req, captured, width, height, hands, *, detect_ms=None):
        """Discard revoked, delayed and reused frames even after a slow detect()."""
        self.poll()
        if not self.accepts(req, captured):
            return
        if self.watch and not self.watch.allow(captured, width, height, hands):
            req.last_frame = round(captured - req.start, 6)
            return
        if req.tracker is None:
            if self.model is not None:
                from .personal_model import Onset
                req.onset = Onset(self.model, width, height, CALIBRATION)
            req.tracker = joint.Tracker(width, height, CALIBRATION, classify=req.onset,
                                        continuous=self.watch is not None)
        elif (width, height) != (req.tracker.width, req.tracker.height):
            self._send("ERROR")
            self._drop("相机尺寸变化")
            return
        row = joint.observation(captured - req.start, hands)
        req.last_frame = row["t"]
        gate = req.onset if req.locked_ms is None else None
        if gate:
            self.latest = gate.observe(row)
            self.predictions += int(self.latest.ms is not None)
            # A slow inference, cancellation or disconnect may have invalidated
            # this request. Never allow a delayed frame to lock a new request.
            self.poll()
            if self.current is not req:
                return
            if self.clock() - captured > MAX_AGE:
                self._send("CANCEL")
                self._drop("预测超时")
                return
        event = req.tracker.push(row)
        if gate and gate.called:
            accepted = event is not None and event["event"] == "lock"
            self.rejected = not accepted
            self.passed += int(accepted)
            self.rejections += int(not accepted)
            if accepted and self.latest.label != event["skill"]:
                raise RuntimeError("模型与锁定类别不一致。")
            p = self.latest
            cost = "-" if p.ms is None else f"{p.ms:.3f}"
            self.log(f"svm round={self.rounds} t={p.t:.6f} raw={p.raw} vote={p.label} "
                     f"held={int(p.held)} n={p.frames} ms={cost} accept={int(accepted)}")
        if self.trace is not None:
            self._trace("frame", captured=captured, t=row["t"], hands=hands, detect_ms=detect_ms,
                        prediction=self.latest if gate else None,
                        proposal=bool(gate and gate.called), event=event)
        if event:
            if (self.watch and event["skill"] == "blue" and event["event"] in ("cast", "cancel")):
                reset, gap, bridges = req.tracker.blue_release_info()
                self.log(f"blue_release round={self.rounds} result={event['event']} "
                         f"reset={reset} max_gap_ms={gap} recovered={bridges}")
            if event["event"] in ("cancel", "end"):
                self.log(f"detail round={self.rounds} cause={event['reason']} t={event['t']:.6f}")
            self._publish(req, event)

    def _publish(self, req, e):
        kind, skill = e["event"], e["skill"]
        ms = milliseconds(e["t"])
        if kind == "cancel":
            self._send("CANCEL")
            self._drop("已取消")
        elif kind == "lock":
            req.locked_ms = ms
            req.deadline = self.clock() + joint.CHARGE_S
            if self.watch:
                req.origin_ms = ms
            self._send(f"LOCK {skill} {req.wire(ms)}")
        elif kind == "cast":
            elapsed = ms - req.locked_ms
            # Floor motion onset for early Purple/Red. The seal is held
            # through the terminal frame, so subtract its wire timestamps.
            charge = elapsed if skill == "void" else milliseconds(e["charge_s"])
            if not 0 <= charge <= elapsed < 4000 or (skill == "void" and charge < 1500):
                self._send("CANCEL")
                self._drop("本轮已过期")
                return
            if not self._send(f"CAST {skill} {req.wire(ms)} {charge}"):
                return
            if skill == "blue":
                req.blue_ms = req.last_ms = ms
                req.tracked = True
                req.deadline = req.start + (ms + CONTROL_MS)/1000
            else:
                self._drop(NAMES[skill] + " · 已发送")
        elif kind in ("axis", "end"):
            bound = req.blue_ms + CONTROL_MS
            if kind == "end" or ms >= bound:
                self._send(f"END blue {req.wire(min(bound, max(req.last_ms + 1, ms)))}")
                self._drop("苍 · 已收招")
            elif ms > req.last_ms:
                req.last_ms, req.tracked = ms, bool(e["tracked"])
                req.axis = max(-1000, min(1000, round(e["axis"]*1000))) if req.tracked else 0
                self._send(f"AXIS blue {req.wire(ms)} {req.axis} {int(req.tracked)}")

    def watch_transition(self):
        # A normal CAST/CANCEL ends a single request. The next WATCH can
        # arrive a frame later. Do not flash "paused" for this interval.
        return bool(self.watch and not self.current and self.notice
                    and self.notice not in ("本轮结束", "连接已断开")
                    and self.clock() < self.until)

    def status(self):
        req = self.current
        if self.watch and not req:
            if self.watch_transition():
                return self.notice, 0.
            return ("识别暂停  ·  回到游戏或按 G 恢复" if self.watch.attached else "等待进入练习场", 0.)
        if not req:
            return (self.notice if self.clock() < self.until else "仅预览  ·  G 开始识别", 0.)
        if req.blue_ms is not None:
            action = ("跟踪暂停" if not req.tracked else "停驻" if not req.axis
                      else ("向左" if req.axis < 0 else "向右"))
            return "苍  ·  " + action, abs(req.axis)/1000
        if req.locked_ms is None:
            if self.watch:
                if self.watch.await_release:
                    return "请松印  ·  张开五指或放下手", 0.
                return "自动结印  ·  G 暂停", 0.
            return "识别中", 0.
        skill = req.tracker.skill
        if skill == "blue":
            return "苍  ·  已锁定", 1.
        dt_ms = milliseconds(req.last_frame) - req.locked_ms
        fraction = min(1., max(0., dt_ms / POWER_MS[skill]))
        if skill == "void":
            return "无量空处  ·  保持结印", fraction
        return NAMES[skill] + ("  ·  满蓄" if fraction >= 1 else "  ·  已锁定"), fraction


def process_frame(link, detector, bgr, captured):
    """Run at most one local detection per fresh frame, only on a live game request."""
    import cv2
    req = link.poll()
    if not link.accepts(req, captured):
        return cv2.flip(bgr, 1), []
    if link.watch and not link.watch.due(captured, req.locked_ms is not None):
        return cv2.flip(bgr, 1), []
    link.inferences += 1
    frame, hands, detect_ms = detector.detect(bgr)
    h, w = frame.shape[:2]
    link.submit(req, captured, w, h, hands, detect_ms=detect_ms)
    return frame, hands if req is link.current else []
