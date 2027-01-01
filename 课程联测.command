#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
unset FOCUS_CONTINUOUS FOCUS_AUTO_KEY FOCUS_DUEL_TEST FOCUS_DUEL FOCUS_FILM FOCUS_STRESS
export FOCUS_ONSET=svm FOCUS_COURSE=guide
echo "课程联测 · 10 轮。每轮按一次 G，按取景窗下方提示操作。"
echo "本轮仅保存数值和游戏事件，不保存相机或游戏画面。退出客户端后自动核对。"
exec ./tools/focus gesture-range
