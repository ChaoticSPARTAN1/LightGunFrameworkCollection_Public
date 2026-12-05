#!/usr/bin/env bash
set -euo pipefail
# Steam passes its full launch chain through %command%. Execute it first;
# the ELF target calls this script again with no arguments.
if (( $# > 0 )); then
  exec "$@"
fi
RAVEN_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAVEN_ROOT"
mkdir -p openraven/run_logs
exec >>openraven/run_logs/steam-launch.log 2>&1
export MANGOHUD=0 DISABLE_MANGOHUD=1
printf "\nLaunch %s desktop=%s session=%s\n" "$(date -Is)" "${XDG_CURRENT_DESKTOP:-}" "${XDG_SESSION_DESKTOP:-}"
if [[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* || "${XDG_SESSION_DESKTOP:-}" == KDE ]]; then
  exec "$RAVEN_ROOT/Launch-OpenRaven.sh"
fi
export HALO_FULLSCREEN=1
export HALO_AUDIO_BACKEND=pulse
export HALO_VOLUME=100%
export RAVENGFX_FPSLOG=1
export RIO2PAD_DEBUG=1
unset LD_LIBRARY_PATH
# Preserve Steam launch diagnostics inside the portable folder.
# Polymega GC01 light gun: when it is plugged in and set up, calibrate it and play with it as player 1
# (gamepads from player 2). Otherwise - or if anything on the gun side fails - the game starts exactly as
# before. OPENRAVEN_GC01=0 turns this off. See lightgun/polymega-gc01/steamos/README.md.
GC01="$RAVEN_ROOT/lightgun/polymega-gc01/steamos/gc01-openraven.sh"
if [[ -f "$GC01" ]] && bash "$GC01" detect 2>/dev/null; then
  exec bash "$GC01" play 1280x800 -- ./openraven/play_halo.sh
fi
exec ./openraven/play_halo.sh 1280x800
