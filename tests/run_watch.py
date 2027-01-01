"""Isolated automatic gesture launcher. Never open the camera for replay tests."""
from contextlib import ExitStack
from pathlib import Path
import os
import socket
import subprocess
import sys
import time

from ai_backend.always import new_key
from ai_backend.gesture_link import LiveLink, selected_model
from tests.check_gestures import setup


def check_listener(host, port):
    # Use the same bind/listen behavior as LiveLink. On macOS an ordinary
    # socket.bind can fail after the previous game has already shut down.
    try:
        with socket.create_server((host,port),backlog=2):
            pass
    except OSError as exc:
        raise RuntimeError(f"无法监听本机端口 {port}，请先关闭之前的手势程序。") from exc


def check():
    from ai_backend.camera import _native
    from ai_backend.gesture_link import CALIBRATION
    from ai_backend.red_replay import HOST, PORT
    from ai_backend.vision import Detector
    import numpy as np
    from hashlib import sha256
    root = Path(__file__).resolve().parents[1]
    digest = sha256((root/"models/hand_landmarker.task").read_bytes()).hexdigest()
    if digest != "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1":
        raise RuntimeError("请恢复原手部关键点模型。")
    _native()  # Compile/load the capture adapter. Never enumerate or open a device.
    model = selected_model("svm")
    with LiveLink(0, model=model, watch_key=new_key()) as link:
        if not CALIBRATION["ready"] or link.poll() is not None:
            raise RuntimeError("初始化未完成。")
    check_listener(HOST, PORT)
    detector = Detector()
    try:
        if detector.detect(np.zeros((360,640,3),dtype=np.uint8))[1]:
            raise RuntimeError("空白输入的识别结果异常。")
    finally:
        detector.close()
    print("常开版自检通过。未连接摄像头，未打开游戏。")


def manual_loop(game, link):
    # The first validated WATCH comes from an active, foreground arena.
    # The camera stays off throughout loading and on failed game startup.
    from ai_backend.gesture_live import open_preview, preview
    print("进入天台后自动取景 · G 暂停或恢复 · V 切换近远程 · K 挑战", flush=True)
    while game.poll() is None:
        if link.poll() is not None:
            break
        time.sleep(.015)
    if game.poll() is not None:
        if not link.rounds:
            print("未收到练习场的自动识别请求，没有打开摄像头。", flush=True)
        return
    with ExitStack() as vision:
        camera, detector = open_preview(vision, link)
        preview(link, camera, detector, lambda: game.poll() is None)


def run():
    mode = os.environ["FOCUS_TEST_KIND"]
    if mode not in ("gesture-test", "gesture-range"):
        raise ValueError("只允许独立训练场。")
    manual = mode == "gesture-range"
    folder = Path(os.environ["FOCUS_QA_ROOT"]).resolve()
    setup(folder)
    if os.environ.get("FOCUS_COURSE", "off") != "off" or os.environ.get("FOCUS_FILM"):
        raise ValueError("自动结印与课程采集必须分开运行。")
    key = new_key()
    model = selected_model("svm")
    env = dict(os.environ, FOCUS_AUTO_KEY=key)
    if not manual:
        from tests.watch_source import AutoSource, verify
        source = AutoSource()
        print("测试输入来自已有训练关键点，不连接摄像头。", flush=True)
    with ExitStack() as app:
        sink = app.enter_context((folder/"gesture.log").open("x", encoding="utf-8"))
        def record(line):
            print(line, file=sink, flush=True)
        record(f"source={'live' if manual else 'training-replay'} model=svm automatic=1")
        vision = app.enter_context(ExitStack())
        link = vision.enter_context(LiveLink(model=model, watch_key=key, log=record))
        console = app.enter_context((folder/"console.log").open("x"))
        game = subprocess.Popen(["./dotnet/dotnet", "tModLoader.dll", "-tmlsavedirectory",
                                 str(folder), "-nosteamworkshop"], cwd=env["TMLHome"], env=env,
                                stdout=console, stderr=subprocess.STDOUT)
        try:
            if manual:
                try:
                    manual_loop(game, link)
                except (RuntimeError, OSError, ValueError, ImportError) as exc:
                    print(f"未能继续识别。{exc}", file=sys.stderr, flush=True)
                finally:
                    vision.close()
                if game.poll() is None:
                    print("摄像头与识别已关闭，键鼠仍可用。请在游戏里正常退出。", flush=True)
                    game.wait()
            else:
                deadline = time.monotonic()+145
                while game.poll() is None:
                    if time.monotonic()>deadline:
                        raise TimeoutError("独立检查超时。")
                    source.step(link)
        finally:
            if not manual and game.poll() is None:
                game.terminate()
                game.wait(timeout=12)
            record(f"sessions={link.rounds} inferences={link.inferences} locks={link.passed} skipped={link.watch.skipped}")
        if game.returncode:
            raise RuntimeError(f"客户端异常退出，请看 {folder}/console.log")
        if not manual:
            verify(folder, link)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--check"]:
            check()
        else:
            run()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError) as exc:
        raise SystemExit(f"自动结印已停止。{exc}") from exc
