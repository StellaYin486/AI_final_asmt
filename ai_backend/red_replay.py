"""Offline FOCUS/2 test source for the single-player Red, Purple and Void range.

From the project root, choose one command and stop with Ctrl-C.

    .venv/bin/python -B -m ai_backend.red_replay --mode demo
    .venv/bin/python -B -m ai_backend.red_replay --mode replay
    .venv/bin/python -B -m ai_backend.red_replay --mode replay --batch train_angle --trial 10
    .venv/bin/python -B -m ai_backend.red_replay --skill purple --mode demo
    .venv/bin/python -B -m ai_backend.red_replay --skill purple --mode replay
    .venv/bin/python -B -m ai_backend.red_replay --skill void --mode replay
    .venv/bin/python -B -m ai_backend.red_replay --skill void --mode replay --trial 30

Demo uses timers. Replay runs joint-2 on one training clip before listening,
then sends only its decisions at their recorded offsets on each new connection.
No camera, detector, model fitting, held-out evaluation or FOCUS/1 service.
"""
import argparse
from dataclasses import dataclass
import re
import select
import socket
import time


HOST, PORT = "127.0.0.1", 47654
MAX_LINE = 160
BEGIN = re.compile(rb"FOCUS/2 ([0-9a-f]{32}) 0 BEGIN\n")
BATCHES = ("train_desk", "train_angle", "train_light")
SKILLS = ("red", "purple", "void")
DEFAULT_TRIAL = {"red": 8, "purple": 16, "void": 12}
VOID_HOLD_MS = 1500


@dataclass(frozen=True)
class Replay:
    lock_ms: int | None
    end_ms: int
    charge_ms: int | None = None  # None means CANCEL, including after a lock.
    skill: str = "red"

    def __post_init__(self):
        if self.skill not in SKILLS:
            raise ValueError("该回放仅支持赫、茈和无量空处")
        start = self.lock_ms if self.lock_ms is not None else 0
        if (type(start) is not int or type(self.end_ms) is not int
                or not 0 <= start < 4000 or not 0 <= self.end_ms - start < 4000):
            raise ValueError("回放阶段时间超出范围")
        if self.charge_ms is not None and (
                self.lock_ms is None or self.end_ms == start or type(self.charge_ms) is not int
                or not 0 <= self.charge_ms <= self.end_ms - start):
            raise ValueError("蓄力时间与锁定、释放时刻不一致")
        if self.skill == "void" and self.charge_ms is not None and (
                self.charge_ms != self.end_ms - start or self.charge_ms < VOID_HOLD_MS):
            raise ValueError("无量空处需要在锁定后持续结印至少 1500 毫秒")

    def messages(self):
        if self.lock_ms is not None:
            yield self.lock_ms, f"LOCK {self.skill} {self.lock_ms}"
        if self.charge_ms is None:
            yield self.end_ms, "CANCEL"
        else:
            yield self.end_ms, f"CAST {self.skill} {self.end_ms} {self.charge_ms}"


DEMO = Replay(350, 2000, 1650)
# Only the timer uses this boundary case. 619 ms at motion onset, 686 ms at confirmation.
PURPLE_DEMO = Replay(350, 1036, 619, "purple")
VOID_DEMO = Replay(310, 1810, 1500, "void")


def recognize(item, cfg, skill="red"):
    """Replay one stream in order. Historical events and task cues have no vote."""
    from gesture_lab import joint

    if skill not in SKILLS:
        raise ValueError("该回放仅支持赫、茈和无量空处")
    if item["interrupted"] or item["quality"]["missing_steps"]:
        return Replay(None, 0, skill=skill)
    tracker = joint.Tracker(item["width"], item["height"], dict(cfg, rule="joint-2"))
    lock = None
    for sample in item["rows"]:
        row = {k: sample[k] for k in ("t", "count", "raw_count", "side", "points") if k in sample}
        if "hands" in sample:
            row["hands"] = [dict(side=h["side"], points=h["points"]) for h in sample["hands"]]
        event = tracker.push(row)
        if not event:
            continue
        # Avoid losing a millisecond to floating-point representation of an
        # exact timestamp. Recorded frames have microsecond precision.
        ms = int(event["t"] * 1000 + 1e-9)
        if event["skill"] != skill or event["event"] == "cancel":
            return Replay(lock, min(ms, (lock or 0) + 3999), skill=skill)
        if event["event"] == "lock":
            lock = ms
        elif event["event"] == "cast":
            if skill == "void":
                # joint-2 confirms the sustained seal on the CAST frame itself.
                # Subtract wire timestamps to avoid flooring their difference twice.
                elapsed = ms - lock
                if elapsed < VOID_HOLD_MS or event["charge_s"] + joint.EPS < VOID_HOLD_MS / 1000:
                    return Replay(lock, ms, skill=skill)
                return Replay(lock, ms, elapsed, skill)
            # Floor the nonnegative motion-onset duration. Never round 619.x up to 620.
            return Replay(lock, ms, int(event["charge_s"] * 1000), skill)
    return Replay(lock, min(int(item["seconds"] * 1000), (lock or 0) + 3999), skill=skill)


def training_replay(batch="train_desk", trial=None, *, root=None, skill="red"):
    """Require one unambiguous local training session. Never search by outcome."""
    from gesture_lab.mixed_data import ROOT
    from gesture_lab.session import load_json
    from gesture_lab.training_audit import checked_training

    if skill not in SKILLS:
        raise ValueError("该回放仅支持赫、茈和无量空处")
    if trial is None:
        trial = DEFAULT_TRIAL[skill]
    if batch not in BATCHES or type(trial) is not int or not 4 <= trial <= 33:
        raise ValueError("请选择正式训练批次中编号 4 至 33 的动作")
    paths = list((root or ROOT).glob(f"*Z_{batch}_*"))
    if len(paths) != 1 or paths[0].is_symlink():
        raise ValueError(f"需要唯一的本地 {batch} 训练批次")
    path = paths[0]
    if any(p.is_symlink() for p in path.glob("*.json")):
        raise ValueError("训练资料不可使用符号链接")
    meta = load_json(path / "session.json")
    if meta["phase"] != batch or meta["split"] != "train":
        raise ValueError("只允许指定批次的正式训练记录")
    session, cfg = checked_training(path)
    if session.tasks[trial - 1].skill != skill:
        raise ValueError("题号与所选术式不匹配，请指定同一术式的训练记录")
    return recognize(load_json(path / f"trial_{trial:03d}.json"), cfg, skill)


def _begin(conn):
    data = bytearray()
    deadline = time.monotonic() + 1.
    while len(data) < MAX_LINE:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        conn.settimeout(left)
        block = conn.recv(MAX_LINE - len(data))
        if not block:
            return None
        data.extend(block)
        if b"\n" in block:
            match = BEGIN.fullmatch(data)
            return match[1].decode("ascii") if match else None
    return None


def session(conn, replay):
    """A closed socket or extra input revokes this round, including pending CAST."""
    request = _begin(conn)
    if request is None:
        return
    conn.settimeout(.25)
    start = time.monotonic()

    def reply(seq, body):
        conn.sendall(f"FOCUS/2 {request} {seq} {body}\n".encode("ascii"))

    reply(1, "READY")
    for seq, (ms, message) in enumerate(replay.messages(), 2):
        delay = max(0., start + ms / 1000 - time.monotonic())
        if select.select([conn], [], [], delay)[0]:
            return
        # A suspended computer must not emit a stale shot on wakeup.
        if time.monotonic() - start - ms / 1000 > .25:
            reply(seq, "ERROR")
            return
        reply(seq, message)


def serve(replay, once=False):
    with socket.create_server((HOST, PORT), backlog=2) as server:
        print(f"FOCUS/2  {replay.skill}  {HOST}:{PORT}  已就绪，按 Ctrl-C 结束", flush=True)
        while True:
            conn, _ = server.accept()
            with conn:
                try:
                    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    session(conn, replay)
                except OSError:
                    pass  # A cancelled round has no effect on the next connection.
            if once:
                return


def main():
    parser = argparse.ArgumentParser(description="仅限本机的赫、茈与无量空处测试场。全程不使用摄像头。")
    parser.add_argument("--skill", choices=SKILLS, default="red", help="默认赫。茈的定时模拟为 619 毫秒早放")
    parser.add_argument("--mode", choices=("demo", "replay"), default="demo",
                        help="demo 定时模拟，replay 从训练记录重新识别并回放")
    parser.add_argument("--batch", choices=BATCHES, help="默认 train_desk")
    parser.add_argument("--trial", type=int, help="训练记录原题号，默认赫第 8 项，茈第 16 项，无量空处第 12 项")
    parser.add_argument("--once", action="store_true", help="单次连接结束后关闭服务")
    args = parser.parse_args()
    try:
        if args.mode == "demo":
            if args.batch is not None or args.trial is not None:
                parser.error("指定批次或试次需使用 --mode replay")
            replay = {"red": DEMO, "purple": PURPLE_DEMO, "void": VOID_DEMO}[args.skill]
            print("定时模拟，不读取手势记录。")
        else:
            batch = args.batch or "train_desk"
            trial = DEFAULT_TRIAL[args.skill] if args.trial is None else args.trial
            replay = training_replay(batch, trial, skill=args.skill)
            print(f"本地训练记录回放  {batch}  第 {trial} 项  joint-2")
        print(" · ".join(f"{ms} ms  {body}" for ms, body in replay.messages()))
        serve(replay, args.once)
    except KeyboardInterrupt:
        print("\n测试场服务已关闭。")
    except (OSError, TypeError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
