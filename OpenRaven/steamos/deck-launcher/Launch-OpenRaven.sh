#!/usr/bin/env bash
set -euo pipefail
RAVEN_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAVEN_ROOT"
mkdir -p openraven/run_logs
if [[ ! -f pm/g7/halo/game || ! -d pm/g7/halo/data ]]; then
  printf 'OpenRaven game files are missing from %s\n' "$RAVEN_ROOT" >&2
  exit 1
fi
if ! command -v bwrap >/dev/null; then
  printf 'This native Linux installation requires bubblewrap (included in SteamOS).\n' >&2
  exit 1
fi
# Use the supplied prebuilt Linux hooks; no compiler or system installation is needed.
export MANGOHUD=0 DISABLE_MANGOHUD=1
export RAVENGFX_FPSLOG=1
export RIO2PAD_DEBUG=1
export HALO_FULLSCREEN=0
# Window size: 960x600 by default; OPENRAVEN_WINDOW=WxH, or WxH in desktop-window.txt, for a bigger one
# (e.g. a light gun on a TV in Desktop Mode).
WIN="${OPENRAVEN_WINDOW:-}"
if [[ -z "$WIN" && -f "$RAVEN_ROOT/desktop-window.txt" ]]; then read -r WIN < "$RAVEN_ROOT/desktop-window.txt" || true; fi
[[ "$WIN" =~ ^[0-9]+x[0-9]+$ ]] || WIN=960x600
export HALO_AUDIO_BACKEND="${HALO_AUDIO_BACKEND:-pulse}"
export HALO_VOLUME=100%
unset LD_LIBRARY_PATH
# The arcade binary requests fullscreen after startup even when its graphics hook is
# configured for a window.  Keep undoing that request briefly so Desktop Mode always
# leaves a decorated, movable window with a reachable close button.
keep_window_safe() {
  command -v xdotool >/dev/null 2>&1 || return 0
  unset LD_PRELOAD
  local launcher_pid=$$
  while kill -0 "$launcher_pid" 2>/dev/null; do
    sleep 2
    while read -r window_id; do
      [[ -n "$window_id" ]] || continue
      xdotool windowstate --remove FULLSCREEN "$window_id" 2>/dev/null || true
      xdotool windowsize "$window_id" "${WIN%x*}" "${WIN#*x}" 2>/dev/null || true
      xdotool windowmove "$window_id" 160 80 2>/dev/null || true
    done < <(xdotool search --onlyvisible --class game 2>/dev/null || true)
  done
}
keep_window_safe &
# A 960x600 window fits comfortably on the Deck desktop and keeps the title bar accessible.
# Polymega GC01 light gun: when it is plugged in and set up, calibrate it and play with it as player 1
# (gamepads from player 2). Otherwise - or if anything on the gun side fails - the game starts exactly as
# before. OPENRAVEN_GC01=0 turns this off. See lightgun/polymega-gc01/steamos/README.md.
GC01="$RAVEN_ROOT/lightgun/polymega-gc01/steamos/gc01-openraven.sh"
if [[ -f "$GC01" ]] && bash "$GC01" detect 2>/dev/null; then
  exec bash "$GC01" play "${1:-$WIN}" -- ./openraven/play_halo.sh
fi
exec ./openraven/play_halo.sh "${1:-$WIN}"
