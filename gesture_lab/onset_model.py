"""Personal onset classifiers. Training and causal inference share this transform."""
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from . import joint
from .mixed_data import SKILLS

VERSION = "onset-1"
CLASSES = (*SKILLS, "other")
MODELS = ("logistic", "svm", "forest")
SEED = 20261222
FINGERS = ("thumb", "index", "middle", "ring", "little")
FEATURES = ("right_hand", "normal_x", "normal_y", "normal_z", "frontality",
            "palm_x", "palm_y", "palm_z",
            *(f"bend_{f}" for f in FINGERS), *(f"reach_{f}" for f in FINGERS),
            "thumb_index_xy", "thumb_middle_xy", "index_middle_xy",
            "index_middle_depth", "tip_motion", "bend_motion")


def new_pipeline(name):
    """One fixed configuration per family. Fit the scaler inside each fold."""
    common = dict(class_weight="balanced", random_state=SEED)
    if name == "logistic":
        estimator = LogisticRegression(solver="lbfgs", max_iter=2000, **common)
    elif name == "svm":
        estimator = SVC(kernel="rbf", C=1., gamma="scale", **common)
    elif name == "forest":
        estimator = RandomForestClassifier(n_estimators=200, max_features="sqrt", n_jobs=1, **common)
    else:
        raise ValueError("未知的起手分类模型")
    return make_pipeline(StandardScaler(), estimator)


def vector(rows, width, height, cfg):
    """One observation per action. Only calibrated hand, timing and xyz are read.

    The live proposal history covers ~0.20 s and can contain just 4-6 frames.
    Never pad it with future/repeated samples. Return None for an unusable hand.
    """
    rows = tuple(rows)
    if (not cfg.get("ready") or not cfg.get("valid", True)
            or {cfg.get("left_tag"), cfg.get("right_tag")} != set(joint.TAGS)
            or not isinstance(cfg.get("mirrored"), bool)):
        raise ValueError("需要有效的左右手校准")
    if len(rows) < 4 or width <= 0 or height <= 0:
        return None
    times = np.asarray([r["t"] for r in rows], dtype=float)
    dt = np.diff(times)
    if (not np.isfinite(times).all() or np.any(dt <= 0) or np.any(dt > .100001)
            or times[-1] - times[0] > .25):
        return None
    if any(r["count"] != 1 or r.get("raw_count", 1) != 1 or r.get("side") not in joint.TAGS
           for r in rows):
        return None
    tag = rows[-1]["side"]
    if sum(r["side"] == tag for r in rows) < .70 * len(rows):
        return None
    try:
        p = np.asarray([r["points"] for r in rows], dtype=float)
    except (KeyError, TypeError, ValueError):
        return None
    if p.shape != (len(rows), 21, 3) or not np.isfinite(p).all():
        return None
    # Center on the wrist, use image width for relative z, keep the signed
    # palm direction in the same camera convention as the mirrored recordings.
    p = (p - p[:, :1]) * (width if cfg["mirrored"] else -width, height, width)
    norm = np.linalg.norm
    lateral, palm = p[:, 17] - p[:, 5], p[:, 9]
    span = np.maximum(norm(lateral[:, :2], axis=1), norm(palm[:, :2], axis=1))
    if np.any(span < 20):
        return None
    q = p / span[:, None, None]
    normal = np.cross(q[:, 5], q[:, 17])
    mag = norm(normal, axis=1)
    if np.any(mag < 1e-6):
        return None
    normal /= mag[:, None]

    joints = np.array([3, 6, 10, 14, 18])
    u = q[:, joints - 1] - q[:, joints]
    v = q[:, joints + 1] - q[:, joints]
    denom = norm(u, axis=2) * norm(v, axis=2)
    if np.any(denom < 1e-8):
        return None
    angles = np.arccos(np.clip((u * v).sum(axis=2) / denom, -1., 1.)) / np.pi
    tips = q[:, [4, 8, 12, 16, 20]]
    gaps = tips[:, [0, 0, 1]] - tips[:, [1, 2, 2]]
    pose = np.column_stack((normal, np.abs(normal[:, 2]), q[:, 9], angles,
                            norm(tips, axis=2), norm(gaps[:, :, :2], axis=2), np.abs(gaps[:, 2, 2])))
    motion = (np.median(norm(tips - np.median(tips, axis=0), axis=2)),
              np.median(np.abs(angles - np.median(angles, axis=0))))
    x = np.r_[float(tag == cfg["right_tag"]), np.median(pose, axis=0), motion]
    return x if np.isfinite(x).all() else None


def gate(model, width, height, cfg):
    """Adapter for joint.Tracker(classify=...). A prediction can only veto."""
    def predict(history):
        x = vector(history, width, height, cfg)
        return None if x is None else str(model.predict(x[None, :])[0])
    return predict


def save(model, name, directory):
    path = Path(directory) / f"{name}.joblib"
    bundle = dict(version=VERSION, model=name, labels=CLASSES, features=FEATURES,
                  sklearn=sklearn.__version__, seed=SEED, pipeline=model)
    with path.open("xb") as f:
        path.chmod(0o600)
        joblib.dump(bundle, f, compress=3)


def load(directory, name):
    """Load our own trusted local output only. Never accept external pickle files."""
    if name not in MODELS:
        raise ValueError("未知的起手分类模型")
    data = joblib.load(Path(directory) / f"{name}.joblib")
    if (data["version"] != VERSION or data["features"] != FEATURES or data["model"] != name
            or data["sklearn"] != sklearn.__version__ or data["labels"] != CLASSES
            or set(data["pipeline"].classes_) != set(CLASSES)
            or data["pipeline"].n_features_in_ != len(FEATURES)):
        raise ValueError("模型与输入特征或环境不匹配")
    return data["pipeline"]
