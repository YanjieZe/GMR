#!/usr/bin/env bash
# quick (default): the repository's tests, then the bundled Xsens clip.
# lafan1:          the tests, then LAFAN1 from /data against the paper (about 7 min on 3 cores).
# Any other word is run as a command.
set -uo pipefail
cd /opt/GMR || exit 1
mode="${1:-quick}"
case "$mode" in
  quick | lafan1) shift ;;
  *) exec "$@" ;;
esac
export PYTHONDONTWRITEBYTECODE=1
fail=0
timeout 900 python -m pytest tests -q -p no:cacheprovider || fail=1
if [ "$mode" = quick ]; then
  timeout 900 python docker/quick_demo.py || fail=1
else
  timeout 14400 python docker/lafan1_eval.py all "$@" || fail=1
fi
if [ "$fail" = 0 ]; then echo "[demo] RESULT: PASS"; else echo "[demo] RESULT: FAIL"; fi
exit "$fail"
