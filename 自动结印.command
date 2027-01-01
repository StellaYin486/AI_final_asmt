#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
unset FOCUS_DUEL FOCUS_DUEL_TEST FOCUS_FILM FOCUS_STRESS FOCUS_COURSE FOCUS_MELEE_HINTS FOCUS_AUTO_KEY FOCUS_QA_ROOT FOCUS_TEST_KIND
export FOCUS_CONTINUOUS=1 FOCUS_ONSET=svm
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export TMLHome="${TMLHome:-$HOME/Library/Application Support/Steam/steamapps/common/tModLoader}"
if [[ "$#" -gt 1 ]]; then echo "仅接受 --check 或 --duel。"; exit 2; fi
case "${1:-}" in
  --check|"") ;;
  --duel) export FOCUS_DUEL=standard ;;
  *) echo "支持双击启动，或加 --check 自检、--duel 直接挑战。"; exit 2 ;;
esac
if [[ ! -x .venv/bin/python || ! -x tools/focus ]]; then
    echo "请先按 README.md 配置本机环境。可运行 python3.13 -I tools/prepare_player_mac.py --install-sdk。" >&2
    exit 1
fi
if [[ "${1:-}" == "--check" ]]; then
    .venv/bin/python -Bu -X utf8 -m tests.run_watch --check
    if .venv/bin/python -IB tools/ready_mods.py; then
        echo "三个模组与当前 tModLoader 版本相符。"
    else
        .venv/bin/python -IB tools/check_player_files.py
    fi
    exit 0
fi
if ! .venv/bin/python -IB tools/ready_mods.py; then
    .venv/bin/python -IB tools/check_player_files.py
fi
echo "FocusProbe · 自动结印。进入天台并切回前台后开启内置摄像头。"
echo "G 暂停或恢复识别 · V 切换近远程 · K 挑战。收招后请先松手。关闭取景窗即可关闭相机。"
exec ./tools/focus gesture-range
