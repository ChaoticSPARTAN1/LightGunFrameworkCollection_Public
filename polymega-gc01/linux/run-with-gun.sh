#!/usr/bin/env bash
# Start the light gun driver, run a game, stop the driver when the game exits.
#
#   ./linux/run-with-gun.sh [driver options] -- <game command> [game arguments]
#
# Example (Open Raven; also usable as the Target of a non-Steam game in Steam):
#   /path/to/polymega-gc01/linux/run-with-gun.sh --profile profiles/openraven.json -- /path/to/OpenRaven/start_linux.sh
#
# Driver output goes to pmgun-driver.log next to this project.
set -u
HERE="$(dirname "$(readlink -f "$0")")/.."
PY="$HERE/.venv/bin/python"
[ -x "$PY" ] || PY=python3

opts=()
while [ $# -gt 0 ] && [ "$1" != "--" ]; do opts+=("$1"); shift; done
if [ $# -lt 2 ]; then
  echo "usage: $0 [driver options] -- <game command> [arguments]"
  exit 2
fi
shift

(cd "$HERE" && exec "$PY" gundriver.py --quiet "${opts[@]}") >"$HERE/pmgun-driver.log" 2>&1 &
driver=$!
trap 'kill "$driver" 2>/dev/null' EXIT INT TERM
"$@"
status=$?
kill "$driver" 2>/dev/null
wait "$driver" 2>/dev/null
exit $status
