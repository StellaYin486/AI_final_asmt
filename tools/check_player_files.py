"""Preflight for Mac source checkouts. No camera, network or graphical session."""
from pathlib import Path
import os
import shutil

ROOT = Path(__file__).resolve().parents[1]

def check():
    game = Path(os.environ.get("TMLHome",Path.home()/"Library/Application Support/Steam/steamapps/common/tModLoader"))
    files=("tModLoader.dll","tMLMod.targets","dotnet/dotnet","tModLoader.runtimeconfig.json")
    if not all((game/k).is_file() for k in files) or not os.access(game/"dotnet/dotnet",os.X_OK):
        raise SystemExit("请从 Steam 启动一次 tModLoader。非默认安装请设置 TMLHome。")
    sdk = Path(os.environ.get("DOTNET_ROOT",ROOT/".tools/dotnet"))/"dotnet"
    if not any(os.access(p,os.X_OK) for p in (sdk,ROOT/".tools/dotnet/dotnet")) and not shutil.which("dotnet"):
        raise SystemExit("首次编译需要 .NET 8 SDK。请按 README.md 执行准备步骤。")
    required=["FocusProbe/Assets/Actor/"+s+".png" for s in
              "back body front head legs six-eyes Panel Arrival Pact Refuge Rival Script".split()]
    required += ["FocusProbe/Assets/Scene/Twilight.png","RoofDuel/King.png","RoofDuel/Blade.png",
                 "models/hand_landmarker.task","models/onset-v1/svm.joblib","tests/profile.json"]
    if any(not (ROOT/k).is_file() for k in required):
        raise SystemExit("资源未就绪。请按 README.md 运行 tools/prepare_player_mac.py 生成公开演示资源。")
    print("运行文件齐全。启动时将从源码构建模组。")

if __name__=="__main__":check()
