"""Isolated client checks, including the ink, guard and melee combat drills."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

from ai_backend import red_replay as rr
from tests import blue_range, purple_range, void_range
from tests.check_focus import verify_signal

ROOT = Path(__file__).resolve().parents[1]


def verify_kick(path):
    """Catch long strips of the training player's shoe highlight in 3A."""
    import cv2
    frame = cv2.imread(str(path))
    if frame is None:
        raise RuntimeError(f"Missing kick frame {path}")
    # The unmodified training outfit has a warm ankle highlight. A badly
    # scaled source rectangle draws it from the hip to the frame boundary.
    field = frame[frame.shape[0] // 4:]
    mask = cv2.inRange(field, (136, 205, 220), (209, 255, 255))
    stats = cv2.connectedComponentsWithStats(mask)[2][1:]
    if any(max(width, height) > 150 and area > 900 for _, _, width, height, area in stats):
        raise RuntimeError(f"Oversized kick sprite in {path}")


def verify(folder, log):
    print(log)
    assert "Red practice=True" in log and "Finished red practice=False active=False" in log
    assert log.count("tML routed G=True") == 6
    assert re.search(r"round=1 .*?state=Idle/Enemy", log)
    assert re.search(r"round=2 .*?state=Idle/Wall", log)
    assert re.search(r"round=3 .*?state=Idle/Enemy", log)
    assert all((folder/(name + ".png")).is_file() for name in ("charge", "flight", "impact"))
    data = re.findall(r"redEnd=(\d+) shots=(\d+) impacts=(\d+) active=False life=(\d+)/(\d+)", log)
    assert len(data) == 5
    for i, row in enumerate(data, 1):
        n, shots, hits, health, initial = map(int, row)
        assert i == n and shots == hits == min(i, 3) and health == initial, row
    for n in (1, 2, 3):
        # A wall inside the first 32 px can detonate in the spawning tick.
        m = re.search(rf"round={n} .*?state=Idle/(?:None|Wall) energy=0.00 .*?world=(\d+) ui=(\d+)", log)
        assert m and abs(int(m[1])/int(m[2]) - 1.) < .10, n
    for n in (1, 2, 3, 5):
        assert re.search(rf"round={n} .*?state=Charging/Idle", log), n
    recovery = re.findall(r"normal=\d+ world=(\d+) ui=(\d+)", log)
    assert len(recovery) == 5 and all(abs(int(a)-int(b)) < 2 for a, b in recovery)
    print("PASS: single release, target with no damage, terrain, repeated G ignored, disconnect, hold, recovery.")


def run(replay):
    folder = Path(os.environ["FOCUS_QA_ROOT"])
    assert folder.parent == ROOT/"work" and (folder/"focus-test.profile").is_file()
    mode = os.environ["FOCUS_TEST_KIND"]
    assert mode in ("red-test", "red-range", "purple-test", "purple-range", "blue-test", "blue-range",
                    "void-test", "void-range", "ink-test", "ink-range", "guard-test", "guard-range",
                    "melee-test", "melee-range")
    manual = mode.endswith("-range")
    purple = mode.startswith("purple-")
    blue = mode.startswith("blue-")
    void = mode.startswith("void-")
    ink = mode.startswith("ink-")
    guard = mode.startswith("guard-")
    melee = mode.startswith("melee-")
    if melee:
        # Manual G can only demonstrate waiting. The automated combo sends no requests.
        plan = [rr.Replay(None, 1700)] if manual else []
    elif guard:
        # The client interrupts the first seal on hit. Both requests use
        # exactly the same held seal so only the combat outcome differs.
        held = rr.training_replay(trial=12, skill="void") if replay else rr.VOID_DEMO
        plan = [held] if manual else [held, held]
    elif ink:
        plan = [rr.Replay(None, 1700)]
    elif void:
        plan = void_range.scenarios(replay, manual)
    elif blue:
        plan = blue_range.scenarios(replay, manual)
    elif purple:
        plan = purple_range.scenarios(replay, manual)
    else:
        first = rr.training_replay() if replay else rr.DEMO
        hold = rr.training_replay(trial=14) if replay and not manual else rr.Replay(300, 4000)
        plan = [first] if manual else [first, rr.Replay(330, 1000, 570), rr.DEMO, None, hold]
    if manual and guard:
        source = "第一批第 12 项无量空处结印" if replay else "无量空处定时模拟"
        print(f"无下限自动拦截普通攻击。按住左键发射墨弹，按 G 回放{source}。"
              "金色双线停止跟踪后按 A 或 D 躲避，特殊攻击命中会打断结印。"
              "全程不启用摄像头。", flush=True)
    elif manual and ink:
        print("左键瞄准右侧最低的蓝史莱姆。G 模拟等待识别，世界保持常速，1.7 秒后自动退出识别。无需摄像头。", flush=True)
    elif manual and void:
        source = "第一批第 12 项交叉结印实录" if replay else "定时结印模拟"
        print(f"无量空处的独立练习世界正在启动。按 G 回放{source}，识别中重复按 G 不会中断。"
              "无需鼠标或摄像头，退出游戏后服务会关闭。", flush=True)
    elif manual and blue:
        print("苍的独立练习世界正在启动。按 G 依次循环第一批第 21 项左倾握拳收招、第 31 项右倾放手收招和双向定时模拟。"
              "无需鼠标，识别和操控中重复按 G 不会中断。退出游戏后服务会关闭。", flush=True)
    elif manual and not melee:
        print("独立练习世界正在启动。进入后按 G 开始，鼠标瞄准，重复按 G 不会中断。退出游戏后服务会关闭。", flush=True)
        if purple:
            print("每次开始一轮交替演示满蓄和半蓄，半蓄使用定时模拟。", flush=True)
    elif not manual:
        print("Scenarios", plan, flush=True)
    # A clone of the project's earlier disposable QA world speeds up repeat runs.
    # Never look inside the normal character or world folders.
    seed = ROOT/"work/FocusQA.RUkHUn8w"
    if (seed/"focus-test.profile").is_file() and (seed/"Worlds/FocusLab.wld").is_file():
        for sub, pair in (("Players", ("plr", "tplr")), ("Worlds", ("wld", "twld"))):
            (folder/sub).mkdir(exist_ok=True)
            for ext in pair:
                name = "FocusLab."+ext
                shutil.copyfile(seed/sub/name, folder/sub/name)
    config = folder/"config.json"
    config.write_text(json.dumps(dict(json.loads(config.read_text()), Language="zh-Hans")))
    with socket.create_server((rr.HOST, rr.PORT), backlog=2) as server, (folder/"console.log").open("w") as console:
        server.settimeout(.1)
        proc = subprocess.Popen(["./dotnet/dotnet", "tModLoader.dll", "-tmlsavedirectory", str(folder), "-nosteamworkshop"],
                                cwd=os.environ["TMLHome"], stdout=console, stderr=subprocess.STDOUT)
        start = time.monotonic()
        connections = 0
        try:
            while proc.poll() is None:
                if not manual and time.monotonic()-start > 180:
                    raise TimeoutError(f"Client timeout. See {folder}")
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    if manual:
                        action = plan[connections % len(plan)]
                        connections += 1
                        try:
                            rr.session(conn, action)
                        except OSError:
                            pass
                        continue
                    if connections >= len(plan):
                        raise RuntimeError("Unexpected extra round")
                    action = plan[connections]
                    connections += 1
                    print("QA connection", connections, flush=True)
                    if action is not None:
                        rr.session(conn, action)
                    else:
                        rr._begin(conn)  # deliberate peer close before READY
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
        if proc.returncode or (not manual and connections != len(plan)):
            raise RuntimeError(f"Client failed. See {folder}")
    if not manual:
        log = (folder/"probe.log").read_text()
        if not guard and not melee:
            verify_signal(log, "Practice")
        if melee:
            print(log)
            if ("PASS melee" not in log or log.count("melee click=") != 4 or
                    "melee switch back to idle melee, routed V twice" not in log):
                raise RuntimeError(f"Missing verified four-flash combo in {folder}")
            for result in ("Held", "Early", "Expired"):
                if f"melee feedback={result} " not in log:
                    raise RuntimeError(f"Missing melee feedback test {result}")
            verify_kick(folder / "melee-kick.png")
            for name in ("melee-held", "melee-early", "melee-timeout",
                         "melee-charge", "melee-blast", "melee-window", "melee-impact", "melee-chase",
                         "melee-cut", "melee-trail", "melee-slam", "melee-end"):
                if (folder / (name + ".png")).stat().st_size <= 1000:
                    raise RuntimeError(f"Missing melee capture {name} in {folder}")
            print("PASS: kick bounds, four strikes, four flashes, no fifth cue, ranged volley, two V switches, hold, early tap and visible expired cue.")
        elif guard:
            print(log)
            assert "PASS guard" in log and log.count("tML routed G=True") == 2
            for name in ("block", "locked", "hit", "frozen", "dodge"):
                assert (folder / (name + ".png")).stat().st_size > 1000, name
            print("PASS: guard interception, warning, interrupted seal, freeze and dodge.")
        elif ink:
            print(log)
            assert "PASS ink" in log and log.count("tML routed G=True") == 2
            for name in ("flight", "impact", "area", "critical"):
                assert (folder/(name+".png")).stat().st_size > 1000
            print("PASS: ink cadence, single hits, splash, outside miss, crit, G and release.")
        elif void:
            void_range.verify(folder, log, plan)
        elif blue:
            blue_range.verify(folder, log, plan)
        elif purple:
            purple_range.verify(folder, log, plan)
        else:
            verify(folder, log)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--replay", action="store_true", help="在自动检查中回放本地训练动作，苍的手动练习始终包含左右转向实录")
    run(p.parse_args().replay)
