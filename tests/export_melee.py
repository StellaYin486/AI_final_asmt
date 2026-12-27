"""Archive one verified, opt-in FocusLab capture at its game tick rate."""
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

import cv2

WORK = Path(__file__).resolve().parents[1] / "work"


def export(session: Path) -> Path:
    session = session.resolve()
    if session.parent != WORK or not (session / "focus-test.profile").is_file():
        raise ValueError("Expected a project-local FocusLab session")
    log = (session / "probe.log").read_text()
    count = re.search(r"melee end .*recorded=(\d+)", log)
    if not count or "PASS melee" not in log or "routed V twice" not in log:
        raise ValueError("The game test did not finish successfully")
    n = int(count[1])
    if n == 0:
        raise ValueError("Run FOCUS_MELEE_RECORD=1 ./tools/focus melee-test first")
    shots = [session / f"melee-{label}.png" for label in
             ("kick", "charge", "blast", "window", "chase", "impact", "cut", "trail", "slam", "end",
              "held", "early", "timeout")]
    files = [*shots, session / "probe.log", session / "Mods" / "FocusProbe.tmod"]
    out = WORK / "melee-lab"
    out.mkdir(exist_ok=True)
    # Publish only once every source frame has been read and the whole movie
    # has decoded. Never record a desktop, camera or microphone here.
    with TemporaryDirectory(dir=out) as staging:
        tmp = Path(staging)
        for item in files:
            shutil.copy2(item, tmp / item.name)
        size = cv2.imread(str(shots[0])).shape[1::-1]
        movie = tmp / "melee.mp4"
        writer = cv2.VideoWriter(str(movie), cv2.VideoWriter_fourcc(*"avc1"), 30, size)
        if not writer.isOpened():
            raise RuntimeError("H.264 encoder unavailable")
        try:
            for i in range(n):
                frame = cv2.imread(str(session / "frames" / f"{i:04d}.png"))
                if frame is None or frame.shape[1::-1] != size:
                    raise ValueError(f"Missing or resized frame {i}")
                writer.write(frame)
        finally:
            writer.release()
        result = cv2.VideoCapture(str(movie))
        try:
            if result.get(cv2.CAP_PROP_FPS) != 30 or not all(result.read()[0] for _ in range(n)):
                raise RuntimeError("Incomplete replay")
        finally:
            result.release()
        for saved in tmp.iterdir():
            saved.replace(out / saved.name)
    print(f"{n} frames · {size[0]} × {size[1]} · {n / 30:.2f} s")
    return out / "melee.mp4"


if __name__ == "__main__":
    print(export(Path(sys.argv[1])))
