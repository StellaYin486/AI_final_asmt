#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV FOCUS_CONTINUOUS FOCUS_AUTO_KEY FOCUS_DUEL FOCUS_DUEL_TEST FOCUS_FILM FOCUS_STRESS FOCUS_COURSE FOCUS_MELEE_HINTS
export FOCUS_ONSET=svm
echo "按键版练习场 · 每次按 G 识别一招。如需自动识别，请打开自动结印.command。"
exec ./tools/focus gesture-range
