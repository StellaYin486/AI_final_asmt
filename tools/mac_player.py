"""Launcher for a prebuilt Apple Silicon practice copy. Standard library until verified."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "work"
TML = Path(os.environ.get("TMLHome") or
           Path.home() / "Library/Application Support/Steam/steamapps/common/tModLoader").expanduser().resolve()
MODS = ("FocusProbe", "FocusBench", "RoofDuel")


def fail(msg):
    raise RuntimeError(msg)


def checksum(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate():
    if sys.platform!="darwin" or platform.machine()!="arm64" or sys.version_info[:2]!=(3,13):
        fail("请在 Apple Silicon Mac 上使用原生 Python 3.13。")
    if not os.access(TML/"dotnet/dotnet",os.X_OK):
        fail("没有找到 tModLoader。请先在 Steam 中启动一次，再正常退出。如有自定义路径，请设置 TMLHome。")
    index=json.loads((ROOT/"manifest.json").read_text())
    if index["format"]!="focus-mac-1":
        fail("未知的包版本。")
    for key,expected in index["host"].items():
        if not (TML/key).is_file() or checksum(TML/key)!=expected:
            fail("tModLoader 文件与封装时不同。请使用源码重新编译模组，保留现有存档。")
    for key,expected in index["files"].items():
        path=ROOT/key
        if path.resolve()!=path or not path.is_relative_to(ROOT) or not path.is_file() or checksum(path)!=expected:
            fail("文件损坏或缺失，请重新解压完整目录。异常文件 "+key)
    for lib in ("FNA3D","FAudio"):
        if not (TML/("Libraries/Native/OSX/lib"+lib+".0.dylib")).is_file():
            fail("tModLoader 原生组件缺失 "+lib)
    print("已校验 FocusProbe "+index['version']+" · 三个模组、模型、取景组件与 Python 依赖。",flush=True)


def configure():
    os.chdir(ROOT)
    os.umask(0o077)
    for key in list(os.environ):
        if key.startswith("FOCUS_") or key in ("PYTHONPATH","PYTHONHOME","DOTNET_ROOT","VIRTUAL_ENV"):
            os.environ.pop(key,None)
    if WORK.is_symlink():fail("请使用新解压的完整文件夹。")
    WORK.mkdir(exist_ok=True)
    sys.path[:0] = [str(ROOT),str(ROOT/"deps")]
    os.environ.update(TMLHome=str(TML),FOCUS_ONSET="svm",FOCUS_CONTINUOUS="1",
                      DOTNET_ROLL_FORWARD="Disable",DOTNET_CLI_TELEMETRY_OPTOUT="1",
                      MPLBACKEND="Agg",MPLCONFIGDIR=str(WORK/"matplotlib"),
                      OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")


def running(proc):
    return subprocess.run(["/usr/bin/pgrep",*proc],stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode==0


def launch(duel=False):
    if running(["-f",r"(^|[ /])tModLoader[.]dll( |$)"]):
        fail("已有 tModLoader 正在运行，请保存并正常退出后再启动。")
    if not running(["-x","steam_osx"]):
        subprocess.run(["/usr/bin/open","-g","-a","Steam","--args","-silent"],check=True)
        for _ in range(30):
            if running(["-x","steam_osx"]):break
            time.sleep(1)
        else:fail("请先在 Steam 登录并启动过已购买的游戏。")
    from ai_backend.red_replay import HOST, PORT
    from tests.run_watch import check_listener
    check_listener(HOST, PORT)
    native=TML/"Libraries/Native/OSX"
    qa=Path(tempfile.mkdtemp(dir=WORK,prefix="FocusQA."))
    links=qa/"native"
    links.mkdir()
    for lib in ("FNA3D","FAudio"):
        (links/f"lib{lib}.dylib").symlink_to(native/f"lib{lib}.0.dylib")
    os.environ.update(DYLD_LIBRARY_PATH=f"{links}:{native}",
                      VK_ICD_FILENAMES=str(native/"MoltenVK_icd.json"),
                      FOCUS_TEST_KIND="gesture-range",FOCUS_QA_ROOT=str(qa))
    if duel:os.environ["FOCUS_DUEL"]="standard"
    mods=qa/"Mods"
    mods.mkdir()
    for name in MODS:
        shutil.copyfile(ROOT/"mods"/(name+".tmod"),mods/(name+".tmod"))
    (mods/"enabled.json").write_text(json.dumps(MODS))
    shutil.copyfile(ROOT/"tests/profile.json",qa/"config.json")
    (qa/"focus-test.profile").touch(exist_ok=False)
    from tests.run_watch import run
    print("进入独立天台后自动取景。G 暂停或恢复，V 切换近远程，K 挑战。",flush=True)
    print("首次生成天台需要一些时间。关闭相机小窗后仍可使用键鼠。",flush=True)
    # Pay the first import/font-cache cost before WATCH is connected.
    from ai_backend import vision
    run()


def main():
    if sys.argv[1:] not in ([],["--check"],["--duel"],["--demo"]):
        fail("支持直接启动、--demo、--duel 或 --check。")
    validate()
    configure()
    if sys.argv[1:]==["--check"]:
        from tests.run_watch import check
        check()
        return
    if sys.argv[1:]==["--demo"]:
        subprocess.run(["/usr/bin/open", ROOT.parent/"手势分类实验台.html"],check=False)
    launch(sys.argv[1:]==["--duel"])


if __name__=="__main__":
    try:main()
    except (OSError, KeyError, ValueError, RuntimeError, ImportError, subprocess.CalledProcessError) as exc:
        sys.exit("未能启动 · "+str(exc))
