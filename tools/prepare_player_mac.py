#!/usr/bin/env python3
"""Prepare one local, single-player FocusProbe installation. Never open a camera or game."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
VENV = ROOT / ".venv"
PY = VENV / "bin/python"
FOCUS = ROOT / "tools/focus"
PLAY = ROOT / "自动结印.command"
MANIFEST = WORK / "player-assets-v1.json"
SDK = ROOT / ".tools/dotnet"
STEAM = Path.home() / "Library/Application Support/Steam/steamapps/common/tModLoader"
TASK = ROOT / "models/hand_landmarker.task"
MODEL = ROOT / "models/onset-v1/svm.joblib"
TASK_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
SDK_URL = "https://builds.dotnet.microsoft.com/dotnet/Sdk/8.0.428/dotnet-sdk-8.0.428-osx-x64.tar.gz"
SDK_SHA512 = ("273bfca1f5b5019d4dbec47dce3543ebe825510934e2fb86f5433ca32e0690a8"
              "24261d1e561a9d3140b8f806048dc1a280c979058de0a966c1acc672abf7c0bb")
ZIP_HASH = "fe1102fe346415c54efe496ced20deb376d9fd0e557d4a965c0ffc6b6a915592"
INDEX_HASH = "4b1128ae88ece7103a10f6e1d1c3d8f61c047e41454208efd6addd1fc9535f83"
TASK_HASH = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
MODEL_HASH = "81843da70acc0c28a444c5ef416de9ead07f24a3be165e29f776a8f64318fb48"


def need(ok, message):
    if not ok:
        raise SystemExit(f"未通过 · {message}")


def verify(path, expected, algorithm="sha256"):
    need(path.is_file(), f"文件缺失 {path}")
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, algorithm).hexdigest()
    need(digest == expected, f"{algorithm} 校验失败，保留原文件，请核对来源和版本 {path}")


def run(*cmd, cwd=ROOT, **options):
    return subprocess.run(cmd, cwd=cwd, check=True, **options)


def download(url, dest, digest, algo="sha256"):
    run("/usr/bin/curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
        "--retry", "2", "--connect-timeout", "20", "--max-time", "900", url, "-o", dest)
    verify(dest, digest, algo)


def local(path):
    need(path.resolve() == path and path.is_relative_to(ROOT), f"请使用无符号链接的项目目录 {path}")
    return path


def write_new(path, data, mode=0o600):
    need(not path.is_symlink(), f"不覆盖符号链接 {path}")
    if path.exists():
        need(path.is_file() and path.read_bytes() == data, f"已有不同内容，请换新路径 {path}")
        return
    with path.open("xb") as file:
        file.write(data)
    path.chmod(mode)


def assets(archive):
    local(MANIFEST)
    if archive:
        verify(archive, ZIP_HASH)
        with ZipFile(archive) as z:
            table = {name: hashlib.sha256(z.read(name)).hexdigest() for name in z.namelist()}
            payload = json.dumps(table, sort_keys=True).encode()
            need(hashlib.sha256(payload).hexdigest() == INDEX_HASH, "游戏资源清单不匹配")
            # Check every existing destination before writing a single member.
            for name, digest in table.items():
                dst = local(ROOT / name)
                if dst.exists():
                    verify(dst, digest)
            for name in table:
                dst = ROOT / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                write_new(dst, z.read(name))
            write_new(MANIFEST, payload)
    need(MANIFEST.exists(), "首次配置须用 --assets 指定经授权的 游戏演示资源.zip，详见 agents_readme.md")
    verify(MANIFEST, INDEX_HASH)
    for name, digest in json.loads(MANIFEST.read_bytes()).items():
        verify(local(ROOT / name), digest)
    print("通过 · 游戏资源 46 份", flush=True)


def prepare_files(sdk, install_sdk, archive):
    if not TASK.exists():
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            print("下载并校验 Google Hand Landmarker", flush=True)
            package = Path(tmp) / "model.task"
            download(TASK_URL, package, TASK_HASH)
            write_new(TASK, package.read_bytes())
    if (install_sdk or archive) and not sdk.exists():
        need(sdk == SDK, "自动安装 SDK 仅限本项目 .tools/dotnet")
        local(sdk).parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=sdk.parent) as tmp:
            print("准备 .NET SDK 8.0.428 · macOS x64", flush=True)
            if archive:
                package = archive.expanduser().resolve()
                verify(package, SDK_SHA512, "sha512")
            else:
                package = Path(tmp) / "sdk.tar.gz"
                download(SDK_URL, package, SDK_SHA512, "sha512")
            stage = Path(tmp) / "new"
            stage.mkdir()
            run("/usr/bin/tar", "-xzf", package, "-C", stage)
            need((stage / "dotnet").is_file() and not sdk.exists(), "SDK 解压或目标目录异常")
            stage.rename(sdk)
    for item in (FOCUS, PLAY, ROOT/"按键版练习场.command", ROOT/"实时手势练习场.command",
                 ROOT/"宿傩挑战.command", ROOT/"课程联测.command", ROOT/"课程拍摄.command"):
        if not os.access(local(item), os.X_OK):
            item.chmod(item.stat().st_mode | 0o100)


def python_setup(check):
    managed = VENV / ".focus-player"
    if not VENV.exists() and not check:
        run(sys.executable, "-I", "-m", "venv", VENV)
        managed.touch(exist_ok=False)
    need((VENV / "pyvenv.cfg").is_file() and os.access(PY, os.X_OK), "缺少可用的本地 .venv，请在新目录重新配置")
    run(PY, "-I", "-c",
        "import sys,platform; sys.exit(0 if sys.version_info[:2]==(3,13) and "
        "platform.machine()=='arm64' and sys.prefix!=sys.base_prefix else '需要独立 Python 3.13 arm64 环境')")
    if managed.is_file() and not check:
        run(PY, "-I", "-m", "pip", "--disable-pip-version-check", "install", "--only-binary=:all:",
            "--no-input", "--quiet", "-r", "requirements.txt")
    run(PY, "-I", "-c", """
from importlib.metadata import distributions
import re
def key(name):
    return re.sub(r"[-_.]+", "-", name).lower()
found = {key(d.name): d.version for d in distributions() if d.name}
with open("requirements.txt", encoding="utf-8") as f:
    pins = [line.strip().split("==") for line in f if line.strip() and not line.startswith("#")]
missing = [k+"=="+v for k, v in pins if found.get(key(k)) != v]
if missing:
    raise SystemExit("环境版本不符，请在全新目录安装 · " + ", ".join(missing))
""")
    if not check:
        run(PY, "-I", "-m", "pip", "check")
        run(PY, "-B", "tools/check_env.py")
        run(PY, "-B", "-c", "from ai_backend.camera import _native; _native(); "
            "from ai_backend.personal_model import load_model; load_model()")
    print("通过 · Python、模型与依赖版本", flush=True)


def package_mods(game):
    run(FOCUS, "build")
    native = game / "Libraries/Native/OSX"
    env = dict(os.environ, DYLD_LIBRARY_PATH=f"{WORK}/tml-native:{native}",
               VK_ICD_FILENAMES=str(native / "MoltenVK_icd.json"), DOTNET_ROLL_FORWARD="Disable")
    with tempfile.TemporaryDirectory(prefix="player-build.", dir=WORK) as tmp:
        mods = Path(tmp) / "Mods"
        mods.mkdir()
        (mods / "FocusProbe.tmod").write_bytes((WORK / "tml-build/Mods/FocusProbe.tmod").read_bytes())
        for mod in ("RoofDuel", "tests/FocusBench"):
            run("./dotnet/dotnet", "tModLoader.dll", "-server", "-tmlsavedirectory", tmp,
                "-build", ROOT / mod, cwd=game, env=env)
        for name in ("FocusProbe", "RoofDuel", "FocusBench"):
            need((mods / (name + ".tmod")).stat().st_size > 0, f"模组打包失败 {name}")
        cache = local(WORK / "ready")
        cache.mkdir(exist_ok=True)
        for name in ("FocusProbe.tmod", "RoofDuel.tmod", "FocusBench.tmod"):
            local(cache / name)
            os.replace(mods / name, cache / name)
        local(cache / "build.json")
        run(PY, "-IB", "tools/ready_mods.py", "--refresh")
    print("通过 · FocusProbe / RoofDuel / FocusBench 隔离打包和启动缓存", flush=True)


def write_launcher(dest, game, sdk):
    need(dest.suffix == ".command" and dest.parent.is_dir(), "请指定已存在目录中的新 .command 文件")
    quote = lambda path: shlex.quote(str(path))
    script = f"""#!/bin/bash
set -eu
cd -- {quote(ROOT)}
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV
export TMLHome={quote(game)}
export DOTNET_ROOT={quote(sdk)}
export FOCUS_ONSET=svm
./.venv/bin/python -I tools/prepare_player_mac.py --check --tml "$TMLHome" --sdk-root "$DOTNET_ROOT"
if [[ "$#" -eq 1 && "$1" == --check ]]; then exit 0; fi
if [[ "$#" -ne 0 ]]; then echo '仅支持 --check 或直接双击启动' >&2; exit 2; fi
exec ./自动结印.command
"""
    run("/bin/bash", "-n", input=script, text=True)
    write_new(dest, script.encode(), 0o700)
    need(os.access(dest, os.X_OK), f"已有文件不可执行，请检查 {dest}")
    print(f"已生成双击入口 {dest}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="在 Apple Silicon Mac 上准备独立练习场，全程不取景、不启动游戏")
    parser.add_argument("--assets", type=Path, help="可选的本地演示资源包。省略时默认生成独立的几何演示资源")
    parser.add_argument("--tml", type=Path, default=os.getenv("TMLHome") or STEAM, help="含 tModLoader.dll 的目录")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--install-sdk", action="store_true", help="按需从 Microsoft 下载到 .tools/dotnet")
    group.add_argument("--sdk-archive", type=Path, help="同版本微软 macOS x64 tar.gz，仍校验 SHA-512")
    group.add_argument("--sdk-root", type=Path, help="已有 .NET SDK 的目录，内含 dotnet")
    parser.add_argument("--launcher", type=Path, default=WORK / "启动手势练习场.command", help="新建双击入口的路径")
    parser.add_argument("--check", action="store_true", help="仅检查已有安装，不下载、不构建、不生成入口")
    args = parser.parse_args()
    need(sys.platform == "darwin" and platform.machine() == "arm64", "当前仅验证 Apple Silicon Mac，请使用原生终端")
    need(sys.version_info[:2] == (3, 13), "请用 python3.13 运行")
    need(int(platform.mac_ver()[0].split(".")[0]) >= 15, "建议 macOS 15 或更新版本，请先核对 OpenCV 安装包")
    need(not (args.check and (args.assets or args.install_sdk or args.sdk_archive)), "--check 不能与安装选项混用")
    game = args.tml.expanduser().resolve()
    sdk = (args.sdk_root or SDK).expanduser().resolve()
    need(not SDK.exists() or sdk == SDK.resolve(), "tools/focus 优先使用项目 .tools/dotnet，请使用该 SDK 或新目录")
    need(sdk.exists() or args.install_sdk or args.sdk_archive, "缺少 .NET SDK，请用 --install-sdk 或 --sdk-root")
    for path in (WORK, VENV, TASK, MODEL, SDK):
        local(path)
    for item in ("tMLMod.targets", "tModLoader.dll", "Libraries/Native/OSX/libFNA3D.0.dylib",
                 "Libraries/Native/OSX/libFAudio.0.dylib", "Libraries/Native/OSX/MoltenVK_icd.json"):
        need((game / item).is_file(), f"请核对 --tml 指定的安装目录，缺少 {game / item}")
    need(os.access(game / "dotnet/dotnet", os.X_OK), "请先用 Steam 启动一次 tModLoader，确认它已配置运行时")
    for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "DYLD_LIBRARY_PATH", "VK_ICD_FILENAMES"):
        os.environ.pop(key, None)
    os.environ.update(TMLHome=str(game), DOTNET_ROOT=str(sdk),
                      DOTNET_CLI_HOME=str(WORK / "dotnet-home"), NUGET_PACKAGES=str(WORK / "nuget"),
                      DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1",
                      DOTNET_GENERATE_ASPNET_CERTIFICATE="false", DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="true")
    verify(MODEL, MODEL_HASH)
    if not args.check:
        run("/usr/bin/xcrun", "--find", "clang")
        WORK.mkdir(exist_ok=True)
        prepare_files(sdk, args.install_sdk, args.sdk_archive)
    verify(TASK, TASK_HASH)
    need(os.access(PLAY, os.X_OK) and os.access(FOCUS, os.X_OK), "缺少执行权限，请重新运行配置命令")
    version = run(sdk / "dotnet", "--version", stdout=subprocess.PIPE, text=True).stdout.strip()
    need(version.startswith("8.0.4"), f"请核对 global.json，当前 .NET SDK 为 {version}")
    print(f"通过 · 编译 SDK {version}，游戏目录 {game}", flush=True)
    python_setup(args.check)
    public = WORK / "public-practice.json"
    if args.assets or MANIFEST.exists():
        need(not public.exists(), "此目录已安装公开演示素材。请在干净副本导入本机资源。")
        assets(args.assets.expanduser() if args.assets else None)
    elif args.check:
        need(public.is_file(), "本机尚未配置，请先执行不含 --check 的准备命令。")
        run(PY, "-IB", "tools/demo_skin.py", "--check")
    else:
        run(PY, "-IB", "tools/demo_skin.py")
    if not args.check:
        package_mods(game)
        run(PLAY, "--check")
        write_launcher(args.launcher.expanduser().absolute(), game, sdk)
    run(PY, "-IB", "tools/ready_mods.py")
    print("本机准备检查通过 · 未打开相机、未进入游戏，真人联动另行验收")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"步骤失败 · {error.cmd[0]} 退出码 {error.returncode}，请查看上方输出")
    except (OSError, BadZipFile) as error:
        sys.exit(f"本地文件或系统环境错误 · {error}")
