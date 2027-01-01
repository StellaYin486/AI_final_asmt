"""Local mirrored preview, standalone or paired with an isolated practice game."""
from contextlib import ExitStack
import sys

from .gesture_link import LiveLink, process_frame, selected_model


def _preview_frame(link, camera, detector):
    from .vision import draw_hands

    link.poll()
    item = camera.read()
    if item is None:
        return False
    frame, hands = process_frame(link, detector, *item)
    text, progress = link.status()
    active = link.current is not None
    if active:
        draw_hands(frame, [(p, "") for p, _ in hands], progress)
    if link.panel in ("guide", "demo", "film"):
        from course.panel import render
        frame = render(frame, link, link.panel)
    camera.show(frame, text, active)
    return camera.visible


def preview(link, camera, detector, running=lambda: True):
    while running() and _preview_frame(link, camera, detector):
        pass


def open_preview(resources, link):
    from .camera import MacCamera
    from .vision import Detector

    detector = Detector()
    resources.callback(detector.close)
    camera = resources.enter_context(MacCamera())
    # Fail before launching the game if even the first frame isn't available.
    if not _preview_frame(link, camera, detector):
        raise RuntimeError("相机预览未打开。")
    mode = "自动结印，按 G 暂停或恢复识别。" if getattr(link, "watch", None) else "仅预览，游戏内按 G 后识别。"
    print(f"{camera.name} · 127.0.0.1:{link.port} · {mode}", flush=True)
    return camera, detector


def main():
    with ExitStack() as resources:
        link = resources.enter_context(LiveLink(model=selected_model("svm")))
        camera, detector = open_preview(resources, link)
        preview(link, camera, detector)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(f"无法启动实时手势。{exc}")
