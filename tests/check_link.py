"""Isolated tML integration. Invoked only by tools/focus link-test or live-test."""
import os
from pathlib import Path
import re
import subprocess
import time

import cv2
import numpy as np
from ai_backend.server import FocusServer
from ai_backend.camera import MacCamera
from ai_backend.pipeline import process_frame
from ai_backend.vision import Detector, ROOT
from tests.check_focus import verify_signal


def verify(text, live):
    print(text)
    assert "Link end hands=1 active=False" in text, "No confirmed hand, or multiple confirmations"
    rows = re.findall(r"result=(\d+) elapsedMs=(\d+) hands=(\d+) world=(\d+) ui=(\d+)", text)
    assert len(rows) in ((4, 5, 6) if live else (4,))
    assert text.count("tML routed G=True") == len(rows) + 1
    for num, elapsed, count, ticks, ui in rows:
        assert f"round={num} state=Ready" in text, "Missing READY"
        assert abs(int(ticks) / int(ui) - 1) < 0.10, "Unexpected world speed"
        assert int(count) <= 1
    recovery = re.findall(r"restored=\d+ world=(\d+) ui=(\d+)", text)
    assert len(recovery) == len(rows) and all(abs(int(w)-int(u))<=1 for w,u in recovery)
    assert all(row[2]=='0' for row in rows[:-4]) and all(row[2]=='1' for row in rows[-4:])
    hit, repeated, timeout, failed = [int(row[1]) for row in rows[-4:]]
    assert 195 <= hit < 4030 if live else 400 <= hit < 2500
    assert 3900 <= repeated <= 4300 and 3900 <= timeout <= 4300 and 400 <= failed < 2300
    verify_signal(text, "Recognition")
    assert "stage=6 tint=False" in text
    print("PASS: confirmed hand, normal speed and brightness, repeated G ignored, timeout, error and recovery")


def run():
    root = Path(os.environ['FOCUS_QA_ROOT'])
    assert root.parent == ROOT/'work' and (root/'focus-test.profile').exists()
    live = os.environ['FOCUS_TEST_KIND'] == 'live-test'
    log = root/'probe.log'
    env = dict(os.environ)
    cam = None
    sample = None if live else cv2.imread(str(ROOT/'work/right_hands.jpg'))
    if not live and sample is None:
        raise FileNotFoundError("Offline sample is required for link-test")
    blank = np.zeros((360,640,3),dtype=np.uint8)
    detector = Detector()
    frames = hits = current = 0
    confirmed_at = 0
    active_since = None
    millis = []
    try:
        with FocusServer() as server, (root/'console.log').open('w') as console:
            proc = subprocess.Popen(['./dotnet/dotnet','tModLoader.dll','-tmlsavedirectory',str(root),'-nosteamworkshop'],
                                    cwd=env['TMLHome'],env=env,stdout=console,stderr=subprocess.STDOUT)
            start = time.monotonic()
            try:
                while proc.poll() is None:
                    if time.monotonic() - start > 300 or (active_since and time.monotonic() - active_since > 75):
                        raise TimeoutError("Isolated test client timed out. Check console.log and probe.log.")
                    if active_since is None:
                        if not log.exists() or "Window active." not in log.read_text():
                            time.sleep(.1)
                            continue
                        active_since = time.monotonic()
                    if not confirmed_at and server.hits:
                        confirmed_at = server.rounds
                        if cam is not None:
                            cam.release()
                            cam = None
                            print(f"Camera off. frames={frames} hand_frames={hits} p50={np.median(millis):.2f}ms p95={np.percentile(millis,95):.2f}ms",flush=True)
                    if live and not confirmed_at:
                        if cam is None:
                            cam = MacCamera().start()
                            began=time.monotonic()
                            print(cam.name, "Camera on. Hold up one hand while recognition is active.")
                        if time.monotonic()-began > 26:
                            raise TimeoutError("Camera verification stopped after 26 seconds")
                        frame = cam.read()
                        if frame is None: raise RuntimeError("No camera frame")
                        bgr, captured = frame
                    else:
                        time.sleep(.024)
                        if current != server.rounds:
                            current = server.rounds
                            t0 = time.monotonic()
                        dt = (time.monotonic()-t0) if current else 0
                        # A hand on round 1. Wait for a repeated G and two blank timeouts,
                        # then report a camera failure during the last round.
                        if confirmed_at and current == confirmed_at + 3 and dt >= .55:
                            server.fail()
                        bgr = sample if not live and current == 1 and dt >= .32 else blank
                        captured = time.monotonic()
                    _, hands, ms = process_frame(server, detector, bgr, captured)
                    if ms is not None:
                        millis.append(ms)
                    frames += 1
                    hits += int(bool(hands))
                if proc.returncode:
                    raise RuntimeError(f"tML failed. See {root/'console.log'}")
            finally:
                if cam is not None:
                    cam.release()
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=10)
            if millis:
                print(f"frames={frames} hand_frames={hits} p50={np.median(millis):.2f}ms p95={np.percentile(millis,95):.2f}ms")
            assert server.hits == 1, f"Confirmed {server.hits} hands"
            assert server.rounds == confirmed_at + 3, "Repeated G opened an extra request"
            verify(log.read_text(), live)
    finally:
        detector.close()


if __name__ == '__main__':
    run()
