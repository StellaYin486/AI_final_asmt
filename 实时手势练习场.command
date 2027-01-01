#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
exec ./自动结印.command "$@"
