"""Personal five-class onset recognition. Only active, pre-lock frames enter the model.

The model is shared across requests. History, evidence and latency belong to
one request. No prompt, target class, recording identifier or future sample
is available to either the transform or the classifier.
"""
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter_ns

from gesture_lab import joint, onset_model as om

ROOT = Path(__file__).resolve().parent.parent
DEPLOYED = ROOT / "models/onset-v1/svm.joblib"
DIGEST = "81843da70acc0c28a444c5ef416de9ead07f24a3be165e29f776a8f64318fb48"
MODE = "svm-v1"
SAFETY_S = .15
MAX_GAP = .100001


def load_model():
    """Check the exact bytes before deserialization. Never load a path from a client."""
    import joblib
    import sklearn
    from sklearn.svm import SVC
    try:
        data = DEPLOYED.read_bytes()
    except OSError as e:
        raise RuntimeError("找不到本项目的 models/onset-v1/svm.joblib，请恢复课程模型。") from e
    if sha256(data).hexdigest() != DIGEST:
        raise RuntimeError("个人模型校验失败。已停止加载，请恢复项目随附的 SVM。")
    if sklearn.__version__ != "1.10.0":
        raise RuntimeError("个人模型需要 scikit-learn 1.10.0，请使用项目的 Python 环境。")
    bundle = joblib.load(BytesIO(data))
    model = bundle["pipeline"]
    if (bundle["version"] != om.VERSION or bundle["features"] != om.FEATURES
            or bundle["model"] != "svm" or bundle["sklearn"] != sklearn.__version__
            or bundle["labels"] != om.CLASSES or set(model.classes_) != set(om.CLASSES)
            or model.n_features_in_ != len(om.FEATURES)
            or not isinstance(model[-1], SVC) or model[-1].kernel != "rbf"):
        raise RuntimeError("模型、特征或标签版本不符。")
    return model


@dataclass(frozen=True)
class Prediction:
    t: float
    raw: str | None
    label: str | None
    frames: int
    ms: float | None
    held: bool = False


class Onset:
    """A short, causal buffer, independent of the tracker's hand-side vote.

    At 30 Hz use at most the trailing seven observations. At 15 Hz the fourth
    frame can be 200.02 ms old, so the model accepts up to 250 ms as in
    training. Never pad, extrapolate or cross a detection gap. If the latest
    window is 'other', only a recent pair of matching positive classifications
    can bridge a short occlusion. The tracker must *also* agree on that frame.
    """
    def __init__(self, model, width, height, cfg):
        self.model = model
        self.args = width, height, dict(cfg)
        self.history = deque(maxlen=7)
        self.latest = Prediction(-1., None, None, 0, None)
        self.pair = None
        self.called = False
        self.calls = self.proposals = 0

    def reset(self):
        self.history.clear()
        self.pair = None

    def observe(self, row):
        t = row["t"]
        self.called = False
        if t <= self.latest.t:
            raise ValueError("起手预测收到重复或逆序帧。")
        if (row["count"] != 1 or row.get("raw_count", 1) != 1
                or row.get("side") not in joint.TAGS or row.get("points") is None):
            self.reset()
            self.latest = Prediction(t, None, None, 0, None)
            return self.latest
        if self.history and (t - self.history[-1]["t"] > MAX_GAP
                             or row["side"] != self.history[-1]["side"]):
            self.reset()
        self.history.append({k:row[k] for k in ("t","side","count","points")})
        while t - self.history[0]["t"] > .25:
            self.history.popleft()
        started = perf_counter_ns()
        x = om.vector(self.history, *self.args)
        if x is None:
            self.pair = None
            self.latest = Prediction(t, None, None, len(self.history), None)
            return self.latest
        raw = str(self.model.predict(x[None, :])[0])
        elapsed = (perf_counter_ns()-started) / 1e6
        if raw not in om.CLASSES:
            raise ValueError("无法识别模型输出的类别。")
        self.calls += 1
        if raw != "other":
            self.pair = (raw, t) if self.latest.raw == raw else None
        elif self.pair and t - self.pair[1] > SAFETY_S + joint.EPS:
            self.pair = None
        held = bool(raw == "other" and self.pair)
        label = self.pair[0] if held else raw
        self.latest = Prediction(t, raw, label, len(self.history), elapsed, held)
        return self.latest

    def __call__(self, history):
        # Only a prediction made for this precise observation can open a lock.
        if not history or history[-1]["t"] != self.latest.t:
            raise RuntimeError("起手候选与模型所用帧不一致。")
        self.called = True
        self.proposals += 1
        return self.latest.label
