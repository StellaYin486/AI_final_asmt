#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
unset FOCUS_DUEL_TEST FOCUS_FILM FOCUS_STRESS FOCUS_COURSE
export FOCUS_DUEL=standard
echo "天台决战 · G 结印，V 近远切换。结束后按 K 再战。/focusreset 回练习场。"
exec ./tools/focus gesture-range
