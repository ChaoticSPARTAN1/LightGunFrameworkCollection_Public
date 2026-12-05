# Linux and SteamOS (Steam Deck, Steam Machine)

**Update 2026-12-05:** Open Raven has now been played with the gun on a docked Steam Deck
(Desktop Mode), through a different route from the one on this page: the game draws the
frame and reads the gun from a feed file, with no virtual pointer. What was done and what
was found is in [../../OpenRaven/steamos/README.md](../../OpenRaven/steamos/README.md). The
camera, the serial port and the Python set-up below are confirmed by that run; the
`/dev/uinput` pointer and the X11 frame windows are still untested.

**Status of this page: written, never run.** Everything on this page is the intended procedure
and the list of things most likely to need fixing on the first real test. The Linux
code paths were only checked for syntax and for the layout of the kernel structures
they send.

For the first session on a Deck or Steam Machine, follow
[steamos-first-run.md](steamos-first-run.md): the steps in order, what to write down,
and what must stay the same as on Windows.

## What the gun needs from Linux

| Part of the gun | Linux side | Driver needed |
|---|---|---|
| Camera `16d0:1097` | `/dev/video*` through V4L2 | None (standard UVC) |
| Serial `0403:6015` | `/dev/ttyUSB*` through `ftdi_sio` | In the mainline kernel; must be present in the SteamOS kernel (not checked) |
| Pointer and keys sent to games | `/dev/uinput` | In the kernel; Steam itself uses it |

## One-time set-up

In Desktop Mode, in a terminal, from this project's folder:

```bash
./linux/setup.sh
```

It does two things:

1. Creates `.venv` and installs `numpy` and `opencv-python` into it with pip (needs
   internet). Nothing is installed system-wide, so SteamOS's read-only system image
   is not touched and the set-up survives system updates.
2. Copies `linux/70-pmgun-lightgun.rules` to `/etc/udev/rules.d/` (needs `sudo`; on a
   Steam Deck set a password first with `passwd`). The rule lets the logged-in user
   open the gun's serial port and `/dev/uinput`, and asks the FTDI driver for a 1 ms
   latency timer instead of 16 ms.

Then unplug and replug the gun and check:

```bash
.venv/bin/python gundriver.py --check
```

## Calibrate and play

```bash
.venv/bin/python gundriver.py --calibrate --dry-run
```

This shows the calibration screen, then runs the driver as a dry run (it prints what
it would send; Ctrl+C stops it). Calibration is for the gun and this screen, not per
game. `run-with-gun.sh` starts the game straight away, so calibrate before using it.

```bash
./linux/run-with-gun.sh --profile profiles/openraven.json -- /path/to/OpenRaven/start_linux.sh
```

Calibrate on the screen you will play on (docked: the TV or monitor). With two
screens active, pick the right one with `--monitor N` (`--check` lists them) or
switch the dock to "external display only".

## Desktop Mode first, then Game Mode

Desktop Mode is an ordinary desktop: the frame is drawn as always-on-top X11
windows and should behave as on Windows.

Game Mode runs everything inside Valve's Gamescope compositor, which shows only the
game and overlays it knows about. The driver marks its frame windows with the
`GAMESCOPE_EXTERNAL_OVERLAY` property, which is how external overlays ask Gamescope
to be shown. Whether Gamescope accepts these particular windows is not known. If the
frame does not show in Game Mode there are two ways forward:

- Play in Desktop Mode.
- Have the game draw the frame itself and run the driver with `--no-overlay`. That is
  what the proposed Open Raven change in `openraven/` is for.

## What is most likely to need fixing

| Risk | How it would show | First thing to try |
|---|---|---|
| `ftdi_sio` missing from the SteamOS kernel | `--check` says the serial port was not found; `ls /dev/ttyUSB*` is empty | `sudo modprobe ftdi_sio`; if the module does not exist, the buttons need a user-space FTDI path (not written) |
| `python3 -m venv` or pip unavailable | `setup.sh` stops at step 1 | Install Python packages another way (for example a distrobox) |
| OpenCV picks the wrong camera | Demo shows the Deck's or another webcam | `--camera-index N` |
| Camera at 30 fps instead of 60 | Status line shows about 30 fps | Found and fixed 2026-12-05: the format was right (MJPEG), but one capture buffer halves the rate on V4L2. `pmgun/camera.py` now asks for two on Linux |
| Virtual pointer not treated as a pointer | Driver runs, pointer does not move | `sudo libinput debug-events` shows what the device is seen as |
| Pointer mapped across the wrong area with two screens | Aim scaled or shifted | One screen only, or `--monitor` / `--rect` |
| Frame windows not click-through or not on top under Wayland | Clicks land on the frame, or frame hidden | Use an X11 session |
| Frame not shown in Game Mode | No white frame over the game | See the section above |
| Serial latency rule not applied | Works, trigger feels late | `cat /sys/bus/usb-serial/devices/ttyUSB0/latency_timer` should print 1 |

When something fails, the most useful things to put in a bug report are the output of
`--check`, the driver's console output (or `pmgun-driver.log` when started through
`run-with-gun.sh`), and `dmesg | tail -30` after plugging the gun in.

## Removing it again

```bash
sudo rm /etc/udev/rules.d/70-pmgun-lightgun.rules && sudo udevadm control --reload
```

and delete the project folder (the `.venv` is inside it).
