#!/usr/bin/env bash
# One-time set-up on Linux / SteamOS (run from Desktop Mode, in a terminal):
#   1. a private Python environment in ./.venv with numpy and OpenCV (nothing is installed system-wide)
#   2. a udev rule so the gun's serial port and /dev/uinput can be used without root
# Usage:  ./linux/setup.sh
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

if ! command -v python3 >/dev/null; then
  echo "python3 is missing. Install it with your distribution's package manager, then run this again."
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "== creating the Python environment in $(pwd)/.venv"
  python3 -m venv .venv
fi
echo "== installing numpy and OpenCV into .venv (downloads from pypi.org)"
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install numpy opencv-python

echo "== installing the udev rule (asks for your password; on a Steam Deck set one first with: passwd)"
sudo cp linux/70-pmgun-lightgun.rules /etc/udev/rules.d/
sudo udevadm control --reload
sudo udevadm trigger
sudo modprobe uinput 2>/dev/null || true
sudo modprobe ftdi_sio 2>/dev/null || true

echo
echo "== done. Unplug the gun and plug it back in, then check:"
echo "   .venv/bin/python gundriver.py --check"
