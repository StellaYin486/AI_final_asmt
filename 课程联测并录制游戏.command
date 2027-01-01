#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
unset FOCUS_CONTINUOUS FOCUS_AUTO_KEY FOCUS_DUEL_TEST FOCUS_DUEL FOCUS_FILM FOCUS_STRESS
export FOCUS_ONSET=svm FOCUS_COURSE=film
echo "课程实录 · 10 轮。录制游戏画面及识别时的二维手骨架，全程保存在本地。"
echo "不录相机原图、桌面、麦克风或系统声音。退出客户端自动核对。"
exec ./tools/focus gesture-range
