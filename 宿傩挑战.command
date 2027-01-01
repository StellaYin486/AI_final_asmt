#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ "$#" -eq 1 && "$1" == --check ]]; then exec ./自动结印.command --check; fi
if [[ "$#" -gt 0 ]]; then echo "仅支持双击或 --check"; exit 2; fi
exec ./自动结印.command --duel
