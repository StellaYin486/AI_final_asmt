"""Create a Mac player bundle from one verified source checkout, never from a whole project tree.
Use .venv/bin/python -IB tools/package_mac.py --out /path/to/new-folder
"""
import argparse
import base64
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

SOURCE=Path(__file__).resolve().parents[1]
HEADER="""#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
unset VIRTUAL_ENV PYTHONPATH PYTHONHOME DYLD_LIBRARY_PATH VK_ICD_FILENAMES
py="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13"
if [[ ! -x "$py" ]]; then py="$(command -v python3.13 || true)"; fi
if [[ ! -x "$py" ]]; then echo "请安装 Mac 原生 Python 3.13 后重试。"; exit 1; fi
"""

def copy(src,dst):
    if not src.is_file() or src.is_symlink():
        raise ValueError("缺少常规文件 "+str(src))
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():
        if digest(src)!=digest(dst):raise ValueError("重复文件 "+dst.name)
        return
    shutil.copyfile(src,dst)
    dst.chmod(0o700 if os.access(src,os.X_OK) else 0o600)

def digest(p):
    with p.open("rb") as s:return hashlib.file_digest(s,"sha256").hexdigest()

def dependencies(folder):
    # Select only the exact pinned wheel members. Never archive a venv, scripts,
    # installer state, user caches, working files or direct URL metadata.
    pins=[s.split("==") for s in (SOURCE/"requirements.txt").read_text().splitlines() if s and not s.startswith("#")]
    for name,version in pins:
        dist=metadata.distribution(name)
        if dist.version!=version or not dist.files:
            raise ValueError("依赖版本不符 "+name)
        for item in dist.files:
            if (item.is_absolute() or ".." in item.parts or "__pycache__" in item.parts or
                item.name in ("RECORD","direct_url.json","INSTALLER","REQUESTED") or
                item.suffix in (".pyc",".pth",".pyo") or any(q in item.parts for q in ("tests","examples"))):
                continue
            src=Path(dist.locate_file(item))
            if item.hash and item.hash.mode=="sha256":
                got=base64.urlsafe_b64encode(bytes.fromhex(digest(src))).decode().rstrip("=")
                if item.hash.value!=got:raise ValueError("依赖已变化 "+str(item))
            copy(src,folder/item)

def package(dest,voices=False):
    if sys.platform!="darwin" or platform.machine()!="arm64" or sys.version_info[:2]!=(3,13):
        raise RuntimeError("需要 Mac arm64 Python 3.13")
    zfile=dest.parent/(dest.name+".zip")
    if dest.exists() or zfile.exists():raise FileExistsError("请选择新目录")
    os.environ.setdefault("TMLHome",str(Path.home()/"Library/Application Support/Steam/steamapps/common/tModLoader"))
    subprocess.run([sys.executable,"-IB",SOURCE/"tools/ready_mods.py"],check=True)
    subprocess.run([sys.executable,"-B","-c","from ai_backend.camera import _native; _native()"],cwd=SOURCE,check=True)
    ready=SOURCE/"work/ready"
    build=json.loads((ready/"build.json").read_text())
    version=re.search(r"(?m)^version\s*=\s*(\S+)",(SOURCE/"FocusProbe/build.txt").read_text()).group(1)
    dest.mkdir(mode=0o700,parents=True)
    run=dest/"Engine"
    copy(SOURCE/"tools/mac_player.py",run/"player.py")
    for folder in ("ai_backend","gesture_lab"):
        for p in (SOURCE/folder).iterdir():
            if p.suffix in (".py",".m"):copy(p,run/folder/p.name)
    for k in ("tests/__init__.py","tests/check_gestures.py","tests/run_watch.py","tests/profile.json",
              "models/onset-v1/svm.joblib","models/hand_landmarker.task","requirements.txt"):
        copy(SOURCE/k,run/k)
    cam="work/camera/preview-arm64-"+digest(SOURCE/"ai_backend/mac_camera.m")[:16]+".dylib"
    copy(SOURCE/cam,run/cam)
    if voices:
        for key in ("Red","Blue","Purple","Void"):
            for phase in ("Lock","Cast"):
                part="本地语音/"+key+phase+".wav"
                copy(SOURCE/part,run/part)
    for k in ("FocusProbe","RoofDuel","FocusBench"):
        copy(ready/(k+".tmod"),run/"mods"/(k+".tmod"))
    dependencies(run/"deps")
    copy(SOURCE/"手势分类实验台.html",dest/"手势分类实验台.html")
    copy(SOURCE/"SOURCES.md",dest/"SOURCES.md")
    for name,option in (("启动游戏",None),("课程拍摄","--demo"),("天台挑战","--duel"),("环境自检","--check")):
        path=dest/(name+".command")
        path.write_text(HEADER+('exec "$py" -IBS -u -X utf8 Engine/player.py "$@"\n' if option is None else
            'if [[ "$#" != 0 ]]; then echo "请直接双击此文件。"; exit 2; fi\nexec "$py" -IBS -u -X utf8 Engine/player.py '+option+'\n'))
        path.chmod(0o700)
        subprocess.run(["/bin/bash","-n",path],check=True)
    (dest/"README.md").write_text(f"""# FocusProbe {version} · Mac 自动结印

此副本用于本机单人演示。{'含本机台词，请勿公开上传。' if voices else '不附角色台词。'}
保留整个目录，先解压到可写的本地文件夹。双击「环境自检.command」核对依赖和游戏版本，全程不会打开摄像头。双击「启动游戏.command」进入自动结印天台。「课程拍摄.command」还会打开离线实验台，本程序不会录像或录音。

## 运行条件

Apple Silicon Mac、macOS 15 或更新版本、原生 Python 3.13、已登录 Steam 并启动过的 Terraria 与封装时同版本的 tModLoader。默认安装在 Steam 主库，其他位置可设置 TMLHome。依赖、手部模型和三个模组已封装，运行时无需重新安装 Python 库或 .NET SDK。更新 tModLoader 后若提示版本变化，请从源码重新编译。

首次生成独立世界需要等待。游戏进入前台天台后打开 Mac 内置摄像头，预览镜像，左右以本人为准。仅在本机识别。G 暂停或恢复识别，暂停期间保留取景。关取景窗会停止相机，本局仍可用键鼠。结束时在游戏中正常退出。练习场与个人存档分离，运行记录位于 Engine/work/FocusQA.*。

## 操作

- 左手竖食指，转腕朝向镜头释放赫。左手掌心向上捏合再张手释放茈。两招均由鼠标瞄准。
- 右手握拳，锁定后掌心向镜头张开放苍。左右倾腕控制移动，回正停止，握拳收招。
- 右手侧掌交叉或并拢食指中指，锁定后继续保持约 1.5 秒，看到领域展开再松手。
- 每招后把双手放下约半秒。V 切换近远程，左键攻击，K 进入挑战。减弱闪光和震屏可输入 /focusfx low。

个人模型以作者本人训练。换玩家或照明后可能误判。外发请使用公开源码版，勿上传这个本地运行目录。
""")
    files={p.relative_to(run).as_posix():digest(p) for p in sorted(run.rglob("*")) if p.is_file()}
    host={k[4:]:v for k,v in build.items() if k.startswith("tML/")}
    assert set(host)=={"tModLoader.dll","tModLoader.runtimeconfig.json","tMLMod.targets"}
    (run/"manifest.json").write_text(json.dumps(dict(format="focus-mac-1",version=version,host=host,files=files),indent=1,ensure_ascii=False))
    with ZipFile(zfile,"x",compression=ZIP_DEFLATED,compresslevel=5) as z:
        for p in sorted(dest.rglob("*")):
            if p.is_file():z.write(p,p.relative_to(dest.parent).as_posix())
    with ZipFile(zfile) as z:
        if z.testzip() is not None:raise ValueError("ZIP 校验失败")
        print(zfile,len(z.infolist()),zfile.stat().st_size,digest(zfile),flush=True)

if __name__=="__main__":
    os.umask(0o077)
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--include-local-voices",action="store_true",help="只给本人设备打包已授权台词，禁止上传成品包")
    a=cli.parse_args()
    package(a.out.expanduser().resolve(),a.include_local_voices)
