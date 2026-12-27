"""Offline environment check. No webcam, downloads, or persistent training artifacts.

Use Python 3.13. Run from the project root: .venv/bin/python tools/check_env.py
Model: https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
Optional sample: https://storage.googleapis.com/mediapipe-assets/right_hands.jpg
Place the model in models/ and the sample in work/.
"""
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile


def check(root, tmp):
    os.environ.setdefault("MPLCONFIGDIR", str(root / "work" / "matplotlib"))
    os.environ["MPLBACKEND"] = "Agg"
    import cv2
    import joblib
    import matplotlib.pyplot as plt
    import mediapipe as mp
    import numpy as np
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier

    print(f"Python {sys.version.split()[0]} / OpenCV {cv2.__version__} / MediaPipe {mp.__version__}")
    model = root / "models/hand_landmarker.task"
    if sha256(model.read_bytes()).hexdigest() != "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1":
        raise ValueError("Unexpected hand landmark model checksum")
    vision = mp.tasks.vision
    options = vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
    )
    sample = root / "work/right_hands.jpg"
    with vision.HandLandmarker.create_from_options(options) as detector:
        blank = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), dtype=np.uint8))
        if detector.detect_for_video(blank, 0).hand_landmarks:
            raise RuntimeError("Unexpected hand detection in an empty frame")
        if sample.is_file():
            rgb = cv2.cvtColor(cv2.imread(str(sample)), cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = detector.detect_for_video(image, 34)
            counts = [len(points) for points in result.hand_landmarks]
            if counts != [21, 21]:
                raise RuntimeError(f"Unexpected landmark counts: {counts}")
            print("OK: two sample hands, 21 landmarks per hand. Empty frame: 0 hands.")
        else:
            print("OK: empty frame. Skipped optional Google sample (work/right_hands.jpg).")

    # These synthetic rows only exercise the interfaces. They do not measure accuracy.
    rng = np.random.default_rng(42)
    y = np.repeat(np.arange(4), 20)
    X = rng.normal(size=(4, 63))[y] + 0.1 * rng.normal(size=(len(y), 63))
    for clf in (LogisticRegression(max_iter=300), RandomForestClassifier(n_estimators=10, random_state=42),
                MLPClassifier(hidden_layer_sizes=(16,), solver="lbfgs", random_state=42)):
        clf.fit(X, y)
        path = tmp / "test.joblib"
        joblib.dump(clf, path)
        loaded = joblib.load(path)
        np.testing.assert_allclose(loaded.predict_proba(X), clf.predict_proba(X))
        print(f"OK: {type(clf).__name__} fit, save, reload and inference on synthetic inputs")
    figure, ax = plt.subplots(figsize=(2, 2))
    ax.plot([0, 1], [0, 1])
    buf = BytesIO()
    figure.savefig(buf, format="png")
    plt.close(figure)
    if not buf.getvalue().startswith(b"\x89PNG"):
        raise RuntimeError("Expected PNG output")
    print("OK: Matplotlib PNG rendering")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        check(Path(__file__).resolve().parents[1], Path(folder))
