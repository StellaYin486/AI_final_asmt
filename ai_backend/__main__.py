"""Mac camera preview. Hand inference is active only during a game request."""
import argparse
from collections import deque
from contextlib import ExitStack
import subprocess
import sys
import time
import cv2
import numpy as np
from .camera import MacCamera, camera_name
from .pipeline import process_frame
from .server import FocusServer


def run(args):
    if args.camera_info:
        print("将使用 Mac 内置相机", camera_name(), "（未开启摄像头）")
        return
    from .vision import Detector, draw_hands
    frames = inferred = positive = confirmed = visible = 0
    times = deque(maxlen=1800)
    confirm_until = 0
    with ExitStack() as resources:
        server = resources.enter_context(FocusServer())
        # Load weights once for a quick first response. No preview frames go to
        # MediaPipe until the game has explicitly started a new focus round.
        detector = Detector()
        resources.callback(detector.close)
        camera = resources.enter_context(MacCamera())
        print(f"相机已开启 · {camera.name}  |  仅预览，等待游戏请求  |  127.0.0.1:{server.port}")
        print("游戏中按 G 开始识别。关闭预览小窗或在此终端按 Ctrl+C 退出。", flush=True)
        start = last = time.monotonic()
        try:
            while not args.seconds or time.monotonic() - start < args.seconds:
                item = camera.read()
                if item is None:
                    break
                bgr, captured = item
                frame, hands, ms = process_frame(server, detector, bgr, captured)
                frames += 1
                if ms is not None:
                    inferred += 1
                    times.append(ms)
                    positive += int(bool(hands))
                now = time.monotonic()
                if server.hits != confirmed:
                    confirmed = server.hits
                    confirm_until = now + .85
                if not args.no_preview:
                    state, fraction = server.state()
                    active = state in ('READY', 'HOLD')
                    if active:
                        draw_hands(frame, hands, fraction)
                        text = "识别中  ·  请举手" if not hands else "识别中  ·  请保持手势"
                    elif now < confirm_until or state == 'HAND':
                        text = "已确认  ·  回到预览"
                    else:
                        text = "仅预览  ·  在游戏中按 G 开始识别"
                    camera.show(frame, text, active)
                    visible += int(camera.visible)
                if frames == 1:
                    print(f"Video: {bgr.shape[1]} x {bgr.shape[0]} | age_ms={(now-captured)*1000:.1f}", flush=True)
                if args.seconds and now - last >= 3:
                    print(f"elapsed {now-start:.1f}s frames={frames} inference_calls={inferred}", flush=True)
                    last = now
        finally:
            server.fail()
            elapsed = max(.001, time.monotonic() - start)
            stats = (f" p50_ms={np.median(times):.2f} p95_ms={np.percentile(times,95):.2f}" if times else "")
            print(f"SUMMARY frames={frames} visible={visible} inference_calls={inferred} "
                  f"hand_frames={positive} fps={frames/elapsed:.2f} requests={server.rounds} "
                  f"confirmed={server.hits}{stats}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera-info", action="store_true", help="Show the selected camera without opening it")
    parser.add_argument("--seconds", type=float, default=0, help="0 runs until closed or Ctrl+C")
    parser.add_argument("--no-preview", action="store_true", help="Keep the camera running without a floating window")
    try:
        run(parser.parse_args())
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError, cv2.error, ValueError, subprocess.CalledProcessError) as exc:
        print("FocusProbe:", exc, file=sys.stderr)
        sys.exit(1)
