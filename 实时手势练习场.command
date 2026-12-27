#!/bin/bash
set -eu
cd "$(dirname "$0")"
unset FOCUS_DUEL FOCUS_DUEL_TEST FOCUS_FILM FOCUS_STRESS FOCUS_COURSE
exec ./tools/focus gesture-range
