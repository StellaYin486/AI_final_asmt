#!/bin/bash
# Local filming shortcut for the Mac course demo. No video, desktop or audio recording.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ "$#" -gt 1 || ( "$#" -eq 1 && "$1" != "--check" ) ]]; then
    echo "双击打开实机演示，或传入 --check 仅检查文件。" >&2
    exit 2
fi
export TMLHome="${TMLHome:-$HOME/Library/Application Support/Steam/steamapps/common/tModLoader}"
unset FOCUS_DUEL FOCUS_DUEL_TEST FOCUS_FILM FOCUS_STRESS FOCUS_MELEE_HINTS
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
export FOCUS_ONSET=svm FOCUS_COURSE=demo
lab="$PWD/手势分类实验台.html"
[[ -s "$lab" ]] || lab="$PWD/课程提交/手势分类实验台.html"
for path in ".venv/bin/python" "tools/focus" "$TMLHome/dotnet/dotnet"; do
    [[ -x "$path" ]] || { echo "缺少可执行文件 $path" >&2; exit 1; }
done
for path in "$lab" "$TMLHome/tModLoader.dll" "$TMLHome/tMLMod.targets" \
  models/hand_landmarker.task models/onset-v1/svm.joblib \
  FocusProbe/Assets/Scene/Twilight.png RoofDuel/King.png tests/FocusBench/build.txt; do
    [[ -s "$path" ]] || { echo "缺少文件 $path" >&2; exit 1; }
done
.venv/bin/python -B - <<'PY'
from hashlib import sha256
from pathlib import Path
from ai_backend.camera import _native
from ai_backend.personal_model import load_model
if sha256(Path("models/hand_landmarker.task").read_bytes()).hexdigest() != "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1":
    raise SystemExit("手部检测模型校验失败")
_native()
load_model()
print("模型、相机组件和拍摄入口文件已核对。")
PY
if [[ "$#" -eq 1 ]]; then
    echo "仅自检，未取景、未开游戏。"
    exit 0
fi
if pgrep -f '(^|[ /])tModLoader[.]dll( |$)' >/dev/null; then
    echo "请先正常退出其他 tModLoader 窗口，再双击本入口。" >&2
    exit 1
fi
echo "拍摄演示 · 自由施法。按 G 看实时预测，K 开战，V 切换近远程。"
echo "只在本机保存模型判定与游戏事件。拍摄由同伴进行，本程序不录像、不录音。"
echo "先等三个练习靶出现再开拍。讲模型时可以切回浏览器中的离线实验台。"
open -a "Google Chrome" "$lab" || echo "未自动打开实验台，可稍后从课程提交文件夹双击打开。"
exec ./tools/focus gesture-range
