# Polymega GC01 light gun on a PC

Original, clean-room code that makes the Polymega GC01 USB light gun work on an
ordinary PC monitor, outside the Polymega console:

- **`demo.py`**: border, crosshair, calibration and a small target game.
- **`gundriver.py`**: a system-wide driver. It draws the border over whatever is on
  screen and turns the gun into an absolute mouse pointer with buttons and keys, so
  any game that can be aimed with the mouse pointer can be played with the gun.
  A ready-made profile for [Open Raven](https://github.com/wuzzy450/OpenRaven) is included.

Windows is tested. On SteamOS, Open Raven has been played with the gun on a docked Steam
Deck in Desktop Mode (2026-12-05), through a gun feed built for that game: see
[../OpenRaven/steamos/](../OpenRaven/steamos/README.md). Gaming Mode is not tested yet, and
the general Linux path for other games (a virtual pointer through `/dev/uinput`, see
[docs/steamos.md](docs/steamos.md)) has still not been run.

**Independent project.** This is unofficial, fan-made software. It is not associated
with, affiliated with, authorised by or endorsed by Playmaji (Polymega) or Sinden
Technology, nor by the Open Raven project, Valve or any game publisher. "Polymega"
and "Sinden" are their owners' trademarks, used here only to say which hardware the
code works with. No code, firmware or other files of theirs are included. The
licence of this project covers its own source code only and grants no rights in
anyone else's patents or trademarks. See [docs/legal-notes.md](docs/legal-notes.md).

No Python? [Download the packaged Windows app](#packaged-windows-app): unzip it and
double-click `PolymegaLightGun.exe`.

## Status (build 0.6.0, 2026-12-05)

| Part | State |
|---|---|
| Finding the gun over USB, stock drivers only | Verified on a real gun (Windows 11) |
| Aim position on any monitor | Verified on a real gun, white frame, on a 3440x1440 monitor |
| Trigger, 4 side buttons, stick, stick click | Verified on a real gun |
| Calibration (lens, orientation, aim offset) | The 9-point version runs on a real gun and is good enough to play; its fit is rough at the screen corners (about 80 to 115 px mean on a 3440 px wide screen). Fine correction is off and untested live |
| System-wide driver on Windows (border overlay, mouse, keys) | Played in a real game with a real gun (Open Raven, 2026-12-04 and 2026-12-05) |
| Open Raven | Played with the gun on Windows 11, including the bright second mission, with the white frame and the 3% gap. See [docs/open-raven.md](docs/open-raven.md) |
| Frame colours other than white | Experimental. Blue failed on the real camera |
| Linux / SteamOS | Open Raven: played in Desktop Mode on a docked Steam Deck ([details](../OpenRaven/steamos/README.md)); Gaming Mode not yet. Other games (virtual pointer): written, not run |

## What the gun is, as the PC sees it

Read with stock Windows drivers; nothing was installed or swapped. Full dump:
[docs/usb-descriptors.txt](docs/usb-descriptors.txt).

| Device | USB ID | What it is |
|---|---|---|
| Hub inside the gun | `1A40:0101` | 4-port USB 2.0 hub, two ports used |
| Camera | `16D0:1097`, product string `CamE` | Standard UVC camera. 640×480 or 320×240, MJPEG at 60 fps, YUY2 at 30 fps |
| Serial | `0403:6015` | FTDI FT231X USB-UART, appears as a COM port (`/dev/ttyUSB*` on Linux) |

There is no HID mouse, keyboard or joystick interface. The host does all the work:
it finds the border in the camera picture and polls a small microcontroller over
the UART for the controls. (A retail Sinden gun is different: it is its own USB
mouse and keyboard.)

## How it works

### Position: the camera

1. Score image: `min(B, G, R)` per pixel for a white border, or "that channel minus
   the strongest other one" for a coloured border, so picture content of another
   colour scores zero.
2. Threshold (last good value, then high to low) and find contours with holes.
3. Look for the border's **outer edge** (a bright, screen-shaped quadrilateral) and
   its **inner edge** (a four-cornered hole in a thin bright ring).
4. Move each edge point to the sub-pixel position of the steepest brightness step,
   undo lens distortion (one-parameter radial model), fit a line per side and
   intersect the lines for four corners.
5. Use whatever is trustworthy. Both edges agreeing: average the two answers, which
   also cancels the glow of an over-exposed border. Bright picture merged with the
   inner edge: use the outer edge alone. No usable outer edge: use the inner edge.
6. Homography from the corners to the known screen rectangle; push the calibrated
   aim pixel through it; apply calibration's fine correction; smooth with a
   one-euro filter.

Code: [pmgun/tracker.py](pmgun/tracker.py).

### Buttons and stick: the serial port

115200 baud, 8N1. The gun never sends anything on its own; the host sends one
command byte and the gun answers `[command] [payload length] [payload]`.

| Host sends | Gun answers | Meaning |
|---|---|---|
| `01` | `01 03 <buttons> <stick X> <stick Y>` | Read input state. **The only command the driver, demo and launcher send** |
| `AA`, `65`, `BB`, `E0` | `E0 00` | Unknown command |
| `00` | nothing | No-op |
| `02` | nothing | Accepted silently. Meaning unknown |
| `03` + 6 bytes | `03 00` after a pause | Takes six parameter bytes. Meaning unknown; may store a setting |
| `04`..`FF` (others) | not tested | |

| Button bit | Control | | Stick | Raw 8-bit value |
|---|---|---|---|---|
| `0x10` | Trigger | | X | about 35 (left) to 194 (right), centre 119 |
| `0x01` | Side button 1 | | Y | about 46 (down) to 210 (up), centre 122 |
| `0x02` | Side button 2 | | | |
| `0x08` | Side button 3 | | | |
| `0x04` | Side button 4 | | | |
| `0x40` | Stick click | | | |

Side buttons are numbered in the order they were pressed during the capture; which
physical button is which has not been written down. Remap them in a profile if the
default layout does not suit your hand.

Through the stock Windows COM-port driver the gun is polled about 63 times a second
(the driver's 16 ms latency timer). On Linux the driver is asked for 1 ms.

**Do not send `02`, `03` or untested bytes to your gun.** During protocol discovery
six filler bytes were taken as parameters of `03`; the gun still behaves normally,
but whether a stored setting changed is unknown. The full story, with every byte:
[docs/serial-notes.md](docs/serial-notes.md).

## Packaged Windows app

`PolymegaLightGun.exe` is a launcher with four steps: check the gun, calibrate, try
the demo, play a game. It needs no Python and no installation, and runs from any
folder or a USB stick. Calibration, captures and logs are written next to the .exe
and nowhere else; to remove the app, delete its folder. `pmgun-cli.exe` in the same
folder is the command-line form: `pmgun-cli demo ...` and `pmgun-cli driver ...`
take the same options as `demo.py` and `gundriver.py` below.

Build it yourself with `pip install pyinstaller` and `python packaging/build_exe.py`
(output in `dist/PolymegaLightGun/`). The packaged app carries Python, NumPy,
OpenCV and Tcl/Tk; their licences are listed in `THIRD_PARTY_NOTICES.md`.

## Install (running from source)

Python 3.9 or newer with `numpy` and `opencv-python`.

Windows: `ffmpeg` on the PATH is used to find the camera by name; without it pass
`--camera-index N`. The gun needs no driver beyond what Windows installs by itself
(the FTDI COM-port driver comes through Windows Update).

Linux / SteamOS: run `./linux/setup.sh` once. It makes a private Python environment
in `.venv` and installs a udev rule. Details: [docs/steamos.md](docs/steamos.md).

## The demo

```powershell
python demo.py
```

```powershell
python demo.py --start calibrate --then-game
```

```powershell
python demo.py --sim
```

`--sim` needs no gun: the mouse plays the gun through a simulated camera.
Other useful options: `--windowed`, `--aspect 16:9`, `--border-color blue`,
`--quick-cal` (5 targets instead of 9), `--capture-video demo.mp4` (records what the
demo shows), `--record cam.avi` (raw camera video for tuning; shows the room).
`python demo.py --help` lists everything.

Stand about 1.5 screen-widths back. The whole border must be inside the camera's
view, so on a very wide screen use a 16:9 or 4:3 play area (stick click, or `A`).
While the demo window has focus every key goes to it.

| Gun | Keyboard | Action |
|---|---|---|
| Trigger | SPACE, left mouse | Fire |
| Side button 1 | C | Calibrate: sweep the gun for 5 s, then aim at each of 9 targets and fire (holding steady for a second also works) |
| Side button 2 | G | Target game (30 s) |
| Side button 3 | D | Camera view on/off |
| Side button 4 | V | Camera view size |
| Stick click | A | Play area: full screen, 16:9, 4:3 |
| | [ ] | Border thinner / thicker |
| | B | Border colour |
| | X | Flip camera orientation 180° |
| | H | Hover-fire: resting the crosshair on a target shoots it |
| | R | Reset calibration (not saved) |
| | S | Screenshot into `captures/` |
| | Q, Esc | Quit |

Calibration measures four things and saves them in `calibration.json`: the lens
distortion, which way up the camera is, the pixel of the camera picture the barrel
points at, and a fine correction fitted to the 9 targets (kept only if it predicts
targets it was not fitted to better than no correction does).

The status lines at the bottom say which border edge the tracker is locked on and
warn when the border looks over-exposed to the camera or sits at the edge of its view.

## Playing real games: the driver

Calibration belongs to the gun and the screen, not to a game: do it once per screen
and seat, and every game and profile uses the same `calibration.json`. The driver
can run it for you:

```powershell
python gundriver.py --calibrate
```

`--calibrate` shows the calibration screen and then starts the driver;
`--calibrate-if-needed` does so only when there is no calibration yet (handy in
launch scripts). The demo's `C` key writes the same file.

```powershell
python gundriver.py --check
```

```powershell
python gundriver.py --dry-run
```

```powershell
python gundriver.py
```

```powershell
python gundriver.py --profile profiles/openraven.json
```

- `--check` reports what was found: camera, serial port, calibration, monitors.
- `--dry-run` shows the border and prints what would be sent, without touching the mouse.
- `--selftest` needs no gun: a simulated camera looks at a simulated bright game
  picture and the whole chain is checked.
- Stop the driver with Ctrl+Alt+Q from anywhere, or Ctrl+C in its console window. Hold
  side buttons 3 and 4 together for 1.5 s to pause it (border hidden, mouse left alone)
  and again to resume.
- With a profile that names a game window, the frame is shown only while that window is
  in front. It hides, and nothing is sent, while the game is closed or behind another
  window, and the driver stops by itself once the game has been closed for 12 seconds
  (`--stay-open` turns both off). `--run "C:\Games\MyGame\start.bat"` starts the game for you
  once the driver is up, so one command covers a whole session.
- `--save-frames DIR` is for fault finding: it keeps two camera frames a second, the
  calibration recording and a log in `DIR`. They show the room, so keep them private.

The driver puts a frame along the edge of the game picture, with a black gap inside it.
The frame is made of click-through, always-on-top windows that never take keyboard
focus. The game must be a normal or borderless-fullscreen window; exclusive fullscreen
bypasses the desktop and hides any overlay.

**Which colour.** White is the default and the only colour proven with the gun. A camera
that over-exposes (a dark room makes it expose long) can lose a white frame against a
bright game picture, but it also washes colours out: a blue frame tried with the gun in a
dark room showed as near-white in the camera and was not found at all. Treat other
colours as experimental. `python tools/frame_trial.py` shows the
frame in several colours around a bright picture while you aim at the middle of the
screen, and prints the colour the camera locked on to best, along with whether you are
standing far enough back for the whole frame to stay in view when you aim at the
screen's side edges. Its start screen already says "Too close" or "Distance: good"
while you aim, so you can step back before pulling the trigger. It takes about 15
seconds. Pass the result with `--border-color`.

**How wide a gap.** The black gap keeps a white frame apart from bright parts of the game
picture. The built-in default is 1.2% (`--gutter 0.012`); the Open Raven profile uses 3%.
With the real gun, far enough back that the screen was about 270 pixels wide in the
camera picture, a 1.2% gap lost the frame against a bright full-screen scene and a 3%
gap held it. Use 3% for games with bright scenes or when you stand well back.

**Trigger while the lock is lost.** With no lock and none of the frame's colour in the
camera picture, the gun is pointing away: the trigger sends the profile's off-screen
action. With the frame still in the picture it is a tracking dropout: the aim is held
and the trigger keeps firing there for a short while (`dropout_ms`, and
`edge_dropout_ms` near a side of the screen).

| Option | Use |
|---|---|
| `--monitor N` | Which monitor (0 = primary; `--check` lists them) |
| `--window "title"` | Windows: put the frame around that window and follow it |
| `--rect x,y,w,h` | Exact position of the game picture in desktop pixels |
| `--aspect 4:3` | Game picture is 4:3 (or `16:9`, `W:H`) centred in the monitor |
| `--blackout` | Black out the rest of the monitor around the picture |
| `--border 0.05`, `--gutter 0`, `--border-color blue` | Frame thickness, black gap, colour |
| `--no-overlay` | Draw nothing: the game draws its own frame at the same place |

### Profiles

A profile is a small JSON file that maps the gun's controls. Actions are
`mouse:left|right|middle|x1|x2`, `key:<name>` (letters, digits, `f1`..`f12`, `enter`,
`esc`, `space`, `tab`, arrows, `shift`, `ctrl`, `alt`), `driver:pause`,
`driver:border` (frame on/off) or `none`.

```json
{
  "name": "Open Raven",
  "window": "Halo: Fireteam Raven",
  "buttons": {"trigger": "mouse:left", "b1": "mouse:right", "b2": "mouse:middle",
              "b3": "key:enter", "b4": "key:5", "stick": "key:f1"},
  "stick": {"up": "key:up", "down": "key:down", "left": "key:left", "right": "key:right"},
  "offscreen": {"trigger": "mouse:right"}
}
```

`offscreen.trigger` is what the trigger does while the gun points away from the
screen (here: reload). The pointer stays where it last was on screen, so the game
still accepts the click.

Open Raven specifics: [docs/open-raven.md](docs/open-raven.md).

### What games it can and cannot drive

Works with games and emulators that read the system mouse pointer (absolute
position). A game that only reads raw relative mouse movement will not follow an
absolute pointer; such games need their own "light gun" or "absolute mouse" option.
Only one gun (player 1) is supported.

## Accuracy

Simulated camera, 243 poses (distances, angles and aim points, including some where
the border is partly out of the camera's view and no lock is possible), 1920×1080.
Error is the distance between the tracker's answer and the true aim point. "Old" is
build 0.4.0's method (inner edge only, pixel precision). Reproduce with
`python tools/sim_test.py` (a few minutes; `--quick` runs 81 poses).

| Scene | Old: locked / mean / worst | 0.5.0: locked / mean / worst |
|---|---|---|
| Dark play area, ideal camera | 193 / 0.19% of width / 12 px | 193 / 0.09% / 7 px |
| Glow, dark corners, colour leak, noise | 192 / 0.18% / 10 px | 192 / 0.09% / 7 px |
| Border badly over-exposed | 192 / 1.90% / 73 px | 192 / 0.33% / 31 px |
| Bright game picture, white touching the frame | 12 locked | 192 / 0.14% / 9 px |
| Same picture, green frame | 191 / 0.33% / 22 px | 191 / 0.11% / 9 px |
| Same picture, blue frame | 191 / 0.13% / 9 px | 191 / 0.09% / 7 px |

No false locks in any scene (the worst error over all 1,151 locked poses is 31 px,
in the over-exposed scene).

Real gun, build 0.4.0, 3440×1440 ultrawide: calibration fitted its targets to about
2% of the screen width, with two targets far worse in an earlier run. Re-running the
0.5.0 tracker on camera frames saved from those sessions showed why: the live camera
preview (then bright green, bottom right) had merged with the border and bent the
detected bottom edge, and the border was over-exposed, which makes it look thicker
than it is. Both are handled now (dim blue preview drawn under everything, edge
fitting that ignores such bulges, both-edge averaging). How much the live figure
improves has to be measured with the gun in hand.

What still limits accuracy:

- **Over-exposure.** The camera's automatic exposure makes a bright border glow in a
  dark room. Lower the screen brightness a little, or try `--exposure` (below).
- **Border at the edge of the camera's view** (close to a wide screen): step back or
  use a smaller play area.
- **Curved monitors** bend the border; the 9-point fine correction can follow a
  gentle curve but this is untested.

`--exposure N` (demo and driver) switches the camera to manual exposure for the
session and back to automatic on exit. It is a standard camera control, not a
firmware setting, but it has not been tried on a gun yet. On Windows the value is a
power of two in seconds (try `-7`); on Linux it is in units of 100 µs (try `40`).

## Tools

- `tools/sim_test.py`: tracker accuracy against the simulated camera (no gun).
- `tools/frame_trial.py`: which frame colour the camera sees best on this screen in this
  room, and whether you stand far enough back (`--sim` tests the tool without a gun).
- `tools/usb_descriptors.py`: read-only USB descriptor dump of the gun (Windows).
- `tools/cam_probe.py`: camera properties and sample frames.
- `tools/serial_sniff.py --scan`: passive serial listener, never transmits.

The tools used during protocol discovery that can transmit to the gun (a frame
sender and a logic-analyser script) are not published. Nothing in this release
sends the gun anything but the read command `01`.

## Folder layout

- `demo.py`, `gundriver.py`: the two programs.
- `pmgun/`: tracker, layout, camera and serial access, gun link, mouse/keyboard output, overlay windows, simulated camera, calibration.
- `profiles/`: control mappings (`default.json`, `openraven.json`).
- `linux/`: udev rule, set-up script, game launcher wrapper.
- `openraven/`: proposed change to Open Raven (a light gun frame drawn by the game itself). Draft, not yet compiled.
- `docs/`: [open-raven.md](docs/open-raven.md), [steamos.md](docs/steamos.md), [research.md](docs/research.md) (sources), [serial-notes.md](docs/serial-notes.md), [legal-notes.md](docs/legal-notes.md), [usb-descriptors.txt](docs/usb-descriptors.txt).
- `tools/`: listed above.

Not part of the public release (see `.gitignore`): `captures/` (raw evidence from the
test PC, including camera frames of the room), `calibration*.json`, `backups/`.

## Ground rules followed

- Only stock drivers. The driver, demo and launcher send the gun one thing, the
  read command `01`; they never write firmware or settings. During protocol
  discovery other bytes were sent once, including `03` with six filler bytes whose
  effect is unknown; that is written up in [docs/serial-notes.md](docs/serial-notes.md).
- All code here is original. No Sinden or Polymega code, firmware or secrets are
  included or needed. Facts about retail Sinden guns are cited in
  [docs/research.md](docs/research.md); this gun's protocol was measured directly.

## Licence

MIT, see [LICENSE](LICENSE).
