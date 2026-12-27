"""Start one local FocusLab profile, with live preview OR a camera-free test."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from ai_backend.gesture_link import LiveLink, selected_model

ROOT = Path(__file__).resolve().parents[1]


def setup(folder):
    if (folder.parent != ROOT/"work" or not folder.name.startswith("FocusQA.")
            or not (folder/"focus-test.profile").is_file() or (folder/"probe.log").exists()):
        raise ValueError("需要一个新的隔离练习存档。")
    seed = ROOT / "work/FocusQA.RUkHUn8w"
    if (seed/"focus-test.profile").is_file() and (seed/"Worlds/FocusLab.wld").is_file():
        for sub, pair in (("Players", ("plr", "tplr")), ("Worlds", ("wld", "twld"))):
            (folder/sub).mkdir()
            for ext in pair:
                name = "FocusLab."+ext
                shutil.copyfile(seed/sub/name, folder/sub/name)
    profile = folder/"config.json"
    # Audio is local to the throwaway profile. Automated runs load and exercise
    # the same clips at zero gain without changing the system's sound settings.
    manual = os.environ.get("FOCUS_TEST_KIND") == "gesture-range"
    profile.write_text(json.dumps(dict(json.loads(profile.read_text()), Language="zh-Hans",
                                       VolumeSound=0.68 if manual else 0.0)))
    local = ROOT / "本地语音"
    if not local.exists():
        local = ROOT / "work/impact-audio/dialogue"
    os.environ["FOCUS_VOICE_ROOT"] = str(local)
    if manual:
        os.environ["FOCUS_PREVIEW_ANCHOR"] = "lower-left"
        count = sum((local / (key+edge+".wav")).is_file()
                    for key in ("Red", "Blue", "Void", "Purple") for edge in ("Lock", "Cast"))
        if count < 8:
            print(f"本地台词已找到 {count}/8 条。缺失部分将保留战斗音效。", flush=True)
    os.environ["FOCUS_SILENT_TEST"] = "0" if manual else "1"


def verify(folder, rounds):
    log = (folder/"probe.log").read_text()
    duel = os.getenv("FOCUS_DUEL_TEST","")
    if duel in ("1","2","3","4","5","6"):
        count = {"1":3,"2":2,"3":0,"4":5,"5":4,"6":1}[duel]
        wire=(folder/"gesture.log").read_text()
        if rounds!=count or log.count("tML routed G=True")!=count or not all(line in log for line in (
                "PASS duel proof "+duel,"PASS duel retry and exit","PASS arena reset","PASS duel\n")):
            raise RuntimeError(f"天台决战未通过，请查看 {folder}/probe.log")
        if duel=="1" and ("CAST red" in wire or "LOCK red" not in wire or "CAST purple" not in wire):
            raise RuntimeError("打断后下一轮识别异常。")
        if duel=="2" and ("CAST void" not in wire or "CAST purple" not in wire):
            raise RuntimeError("高压场未完成两次施法。")
        if duel=="4" and ([line.split(" CAST ")[1].split()[0] for line in wire.splitlines() if " CAST " in line]
                          != ["red","blue","void","void","purple"] or " END blue " not in wire):
            raise RuntimeError("四种术式和重复展开的顺序不匹配。")
        if duel=="5" and ([line.split(" CAST ")[1].split()[0] for line in wire.splitlines() if " CAST " in line]
                          != ["red","blue","void","purple"] or " END blue " not in wire):
            raise RuntimeError("决战连续施法的顺序不匹配。")
        if duel=="6" and ("LOCK red" not in wire or "CAST " in wire or "PASS cancel in flight" not in log):
            raise RuntimeError("重置时残留施法。")
        print(f"PASS duel {duel} · 天台、真实伤害、重开和退出通过。")
        return
    if (rounds != 7 or log.count("tML routed G=True") != 8 or
            any("PASS "+key not in log for key in ("impact", "attacks", "black flash", "arena reset", "gesture"))):
        raise RuntimeError(f"自动检查未完成，请查看 {folder}/probe.log")
    wire = (folder/"gesture.log").read_text().splitlines()
    if not any(row.startswith("round=4 ") and row.endswith(" END blue 7841") for row in wire):
        raise RuntimeError("苍未按训练动作收招。")
    if "round=5 seq=3 CANCEL" not in wire or "gestureBlueEnd " not in log:
        raise RuntimeError("缺少领域解除或苍收招记录。")
    for n, (result, shots) in enumerate(zip(
            ("timeout","red","purple","blue","cancel","void","red"), (0,1,2,3,3,4,5)), 1):
        if f"gestureEnd={n} result={result} shots={shots} " not in log:
            raise RuntimeError(f"第 {n} 轮未通过。")
    if os.getenv("FOCUS_STRESS") == "1" and not all(mark in log for mark in (
            "PASS infinity", "PASS target discrimination", "PASS boss freeze ticks=210 drift=0")):
        raise RuntimeError("原版敌人与防御验证检查未完成。")
    if "gestureOverlap Red hit in Void" not in log:
        raise RuntimeError("缺少领域内再次施法记录。")
    for skill in ("red","purple","blue","void","void-red"):
        if (folder / f"gesture-{skill}.png").stat().st_size < 1000:
            raise RuntimeError(f"缺少 {skill} 的画面。")
    print("PASS gesture · 7 轮检查通过，5 次释放，超时与主动取消均未施放。")


def run():
    mode = os.environ["FOCUS_TEST_KIND"]
    if mode not in ("gesture-range", "gesture-test"):
        raise ValueError("未知的手势练习模式。")
    manual = mode == "gesture-range"
    folder = Path(os.environ["FOCUS_QA_ROOT"]).resolve()
    setup(folder)
    with ExitStack() as resources:
        log = resources.enter_context((folder/"gesture.log").open("x"))
        def record(line):
            print(line, file=log, flush=True)
            if not manual:
                print(line, flush=True)
        selection = os.getenv("FOCUS_ONSET", "svm")
        course = os.getenv("FOCUS_COURSE", "off")
        if course != "off" and selection != "svm":
            raise ValueError("课程演示需要启用自训练模型。")
        model = selected_model(selection)
        trace = None
        if course != "off":
            from course.session import configure
            trace = configure(folder, course, manual, resources)
        banner = "RBF SVM · 五类起手 + 时序规则" if model is not None else "纯规则对照"
        print(f"当前识别方式  {banner}", flush=True)
        record(f"model={selection} course={course} source={'live' if manual else 'recorded'}")
        link = resources.enter_context(LiveLink(log=record, model=model, trace=trace, panel=course))
        if manual:
            from ai_backend.gesture_live import open_preview, preview
            camera, detector = open_preview(resources, link)
            print("正在进入中文天台，首次载入可能要等一会儿。请保持游戏窗口在前台。\n"
                  "G 开始结印，V 切换近战与远程。退出整个客户端会关闭预览。", flush=True)
        else:
            from tests.gesture_source import TimedSource
            source = TimedSource()
            duel = os.getenv("FOCUS_DUEL_TEST","")
            if duel in ("1","2","3","4","5","6"):
                take = {"1":(1,5,2), "2":(2,5), "3":(), "4":(1,3,5,5,2), "5":(1,3,5,2), "6":(1,)}[duel]
                source.clips = [source.clips[i] for i in take]
            print("正在检查实时联动，输入来自训练关键点，全程不打开摄像头。", flush=True)
        console = resources.enter_context((folder/"console.log").open("w"))
        game = subprocess.Popen(["./dotnet/dotnet", "tModLoader.dll", "-tmlsavedirectory",
                                 str(folder), "-nosteamworkshop"], cwd=os.environ["TMLHome"],
                                stdout=console, stderr=subprocess.STDOUT)
        try:
            if manual:
                preview(link, camera, detector, lambda: game.poll() is None)
                if game.poll() is None:
                    resources.close()
                    print("预览和手势服务已关闭，可继续普通练习或退出游戏。", flush=True)
                    game.wait()
            else:
                deadline = time.monotonic() + 180
                while game.poll() is None:
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"联动检查超时，请查看 {folder}/probe.log")
                    source.step(link)
        finally:
            if not manual and game.poll() is None:
                game.terminate()
                game.wait(timeout=12)
        if game.returncode:
            raise RuntimeError(f"游戏已退出，请查看 {folder}/console.log")
        if not manual:
            verify(folder, link.rounds)
            if model is not None:
                wire = (folder/"gesture.log").read_text()
                if link.passed != wire.count(" LOCK ") or (link.passed and not link.predictions):
                    raise RuntimeError("锁定缺少对应的 SVM 预测。")
                print(f"PASS svm · {link.predictions} 次预测，{link.passed} 次同意锁定，{link.rejections} 次拒绝。")

    # Read only after the writer, socket and the game process have all closed.
    if manual and course in ("guide","film","demo"):
        from course.audit import save
        try:
            print(save(folder), flush=True)
            print(f"本次独立记录保存在 {folder}/联测记录.md", flush=True)
        except (OSError, ValueError, LookupError, TypeError) as exc:
            print(f"联测未能自动核对，保留原始日志待查。{exc}  {folder}", flush=True)


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError, ValueError) as exc:
        raise SystemExit(f"手势练习停止。{exc}") from exc
