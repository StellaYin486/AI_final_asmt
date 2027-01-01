"""CPU inference in VIDEO mode. No recording or network image transport."""
import os
from pathlib import Path
from time import monotonic, perf_counter
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "work/matplotlib"))
os.environ["MPLBACKEND"] = "Agg"
import mediapipe as mp

LINKS = ((0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),
         (9,13),(13,14),(14,15),(15,16),(13,17),(0,17),(17,18),(18,19),(19,20))


class Detector:
    def __init__(self):
        vision = mp.tasks.vision
        model = ROOT / "models/hand_landmarker.task"
        # The Windows C API can misread non-ASCII profile paths. Keep the input
        # bytes alive as long as the detector, leaving the Mac path untouched.
        self._windows_asset = model.read_bytes() if os.name == "nt" else None
        options = (mp.tasks.BaseOptions(model_asset_buffer=self._windows_asset)
                   if self._windows_asset is not None else mp.tasks.BaseOptions(model_asset_path=str(model)))
        self.detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=options,
            running_mode=vision.RunningMode.VIDEO, num_hands=2))
        self.last_ms = -1

    def close(self):
        self.detector.close()

    def detect(self, bgr):
        frame = cv2.flip(bgr, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        self.last_ms = max(self.last_ms + 1, int(monotonic() * 1000))
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        t = perf_counter()
        result = self.detector.detect_for_video(img, self.last_ms)
        elapsed = 1000 * (perf_counter() - t)
        hands = []
        for marks, side in zip(result.hand_landmarks, result.handedness):
            if len(marks) != 21:
                continue
            points = np.asarray([(p.x,p.y,p.z) for p in marks], dtype=np.float32)
            if np.isfinite(points).all():
                hands.append((points, side[0].category_name if side else "?"))
        return frame, hands, elapsed


def draw_hands(frame, hands, fraction):
    h, w = frame.shape[:2]
    for points, label in hands:
        coords = (points[:,:2] * (w,h)).astype(int)
        for i,j in LINKS:
            cv2.line(frame, tuple(coords[i]), tuple(coords[j]), (175,236,89), 2, cv2.LINE_AA)
        for pt in coords:
            cv2.circle(frame, tuple(pt), 3, (34,195,255), -1, cv2.LINE_AA)
        x,y = coords[0]
        cv2.putText(frame,label,(int(x),int(y)),0,.6,(255,255,255),2,cv2.LINE_AA)
    if fraction > 0:
        cv2.rectangle(frame,(0,h-6),(int(w*fraction),h-1),(188,240,84),-1)
    return frame
