#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ "$#" -gt 1 || ( "$#" -eq 1 && "$1" != --check ) ]]; then echo "仅支持双击或 --check"; exit 2; fi
lab="$PWD/手势分类实验台.html"
[[ -s "$lab" ]] || lab="$PWD/课程提交/手势分类实验台.html"
[[ -s "$lab" ]] || { echo "未找到手势分类实验台.html"; exit 1; }
./自动结印.command --check
if [[ "$#" == 1 ]]; then echo "拍摄入口检查完成。未启动相机、浏览器或游戏。"; exit 0; fi
if pgrep -f '(^|[ /])tModLoader[.]dll( |$)' >/dev/null; then echo "请先退出其他 tModLoader。"; exit 1; fi
echo "本人拍摄 · 打开离线实验台和自动结印天台。本入口不录像、不录音。"
open "$lab" || echo "实验台可稍后从项目目录打开。"
exec ./自动结印.command
