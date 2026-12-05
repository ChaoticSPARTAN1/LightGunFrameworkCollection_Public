# Open Raven with the GC01 light gun

[Open Raven](https://github.com/wuzzy450/OpenRaven) is an MIT-licensed loader that
runs the arcade game's own files on a PC. You supply the game archive; nothing from
the game or from Open Raven is included here. This page was written from Open
Raven's source code as of v1.1.4 (2026-11-25). It has been played with the gun on
Windows 11 (2026-12-04 and 2026-12-05): its menus and missions, including the bright
second mission, tracked with the settings in `profiles/openraven.json`.

## Why it fits

- Open Raven's default "Mouse aim = screen" mode reads the system pointer's position
  and maps it onto the game picture (bars excluded). That is exactly what the driver
  provides.
- Mouse buttons: left = fire, right = reload, middle = grenade. Keys: Enter or `1` =
  start, `5` = coin, F1 = settings, arrows/Tab/Enter/Esc inside the menu.
- On Windows its "fullscreen" is a borderless window, so the driver's frame shows on top.
- The mouse drives player 1 only. One gun, one player.

## Files for Open Raven in this project

| File | What it is |
|---|---|
| `profiles/openraven.json` | Control mapping for the driver |
| `linux/run-with-gun.sh` | Starts the driver, runs the game, stops the driver afterwards |
| `openraven/lightgun-border.patch` | Proposed change to Open Raven: a frame drawn by the game itself (draft, not yet compiled) |

One line in Open Raven's `openraven/graphics.ini` is worth adding, and two are optional:

```ini
players = 2
mouse = screen
pad_start = 2
```

`players = 2` selects the original 2-player cabinet (also F1 > Cabinet > Players). The
default 4-player cabinet starts with four player slots and, in its "hybrid" picture,
rescales the pointer's height during missions; with one gun the 2-player cabinet is the
one to use. `mouse = screen` is already the default. `pad_start = 2` keeps a connected
gamepad from sharing player 1 with the gun (the gamepad becomes player 2).

## Controls with `profiles/openraven.json`

| Gun | Sends | In the game |
|---|---|---|
| Trigger, aiming at the screen | Left mouse button | Fire |
| Trigger, aiming off the screen | Right mouse button | Reload |
| Side button 1 | Right mouse button | Reload |
| Side button 2 | Middle mouse button | Grenade |
| Side button 3 | Enter | Start |
| Side button 4 | `5` | Coin |
| Stick click | F1 | Settings menu |
| Stick | Arrow keys | Menu navigation (in a mission the arrows also nudge the aim) |
| Side buttons 3 + 4 held 1.5 s | (driver) | Pause / resume the driver |

Everything needed in play is on the gun. Two menu keys are not: Esc (back / close the F1
menu) and Tab (next tab in the F1 menu) still need the keyboard, because every control
on the gun is already in use.

Side buttons are numbered in the order they were pressed during protocol capture.
Edit the profile once you know which physical button is which.

## Windows

1. Get Open Raven working with mouse and keyboard (its README: `start_windows.bat`).
2. Start the driver, then the game:

```powershell
python gundriver.py --profile profiles/openraven.json --calibrate-if-needed
```

The first time, the driver shows its calibration screen (sweep the gun, then shoot
nine targets) before it starts. Calibration is for the gun and this screen, not for
Open Raven: it is done once and is not repeated per game. Use `--calibrate` to redo
it after moving your seat or changing screens. Open Raven itself needs no gun
calibration; it only sees a pointer.

The driver looks for a window titled "Halo: Fireteam Raven" and puts the frame
around its picture. The frame is shown only while the game is in front: it stays
hidden until the game is up, hides again when you switch to another window, and the
driver stops by itself once the game has been closed for 12 seconds. Ctrl+Alt+Q
stops it at any time. To start both with one command, let the driver start the game:

```powershell
python gundriver.py --profile profiles/openraven.json --calibrate-if-needed --run "C:\Games\OpenRaven\start_windows.bat"
```

Things to know:

- The profile uses a white frame, the only colour proven with the gun. A blue frame was
  tried with the gun on 2026-12-04 in a dark room and failed: the camera over-exposes and
  sees blue as near-white, so the tracker did not find it. `python tools/frame_trial.py`
  can measure other colours for your camera and room (experimental); a colour is only
  worth passing with `--border-color` if the calibration screen locks on with it.
- On a very wide screen stand well back (the frame trial says whether you are far enough):
  when you aim at the left or right edge, the far side of the frame must still be in the
  gun camera's view.
- The frame covers the outer 3.5% of the picture plus a black gap of 3%. The gap keeps
  the white frame apart from bright parts of the game picture. Both gaps were tried with
  the gun on 2026-12-05 in the bright second mission, standing far enough back that the
  screen was about 270 pixels wide in the gun's 640-pixel camera picture: with a 1.2% gap
  the white frame ran into the picture and the lock went to 0% until the player stepped
  closer; with the 3% gap the same scene tracked from the same distance (lock 90% or more
  in two thirds of the driver's once-a-second readings). `--border 0.025` gives a thinner
  frame and `--gutter 0.012` a thinner gap, but the thinner gap is known to fail as
  described.
- The driver used a little over one processor core (of 32 on the test PC) and 0.1 GB of
  memory while the game ran; it does not use the graphics card for tracking. Whether the
  always-on-top frame slows a borderless game's drawing has not been measured.
- Reload by pointing the gun clearly away from the screen and pulling the trigger, or
  with side button 1. If the lock drops while the screen is still in the camera's view,
  the trigger keeps firing at the last aim for a moment instead of reloading.
- Open Raven ignores mouse clicks while its window is not in front, and while its F1
  menu is open the mouse works the menu instead of the gun.
- If Open Raven shows the picture with black bars (its `resolution` setting has a
  different shape than the monitor), tell the driver the picture's shape, for example
  `--aspect 16:9`, so the frame sits on the picture and not on the bars.
- Use the 2-player cabinet (`players = 2`, see above) when playing with the gun.
- The stick click opens the F1 menu. While that menu is open Open Raven ignores the gun
  for aiming and firing: close it (Esc) before playing on.
- Do not run the game or the driver "as administrator" unless both are; Windows
  blocks injected input from a normal program into an elevated one.

## Linux / Steam Deck

See [steamos.md](steamos.md) for set-up. Then:

```bash
./linux/run-with-gun.sh --profile profiles/openraven.json -- /path/to/OpenRaven/start_linux.sh
```

As a non-Steam game: Target = the full path of `run-with-gun.sh`, Start In = this
project's folder, Launch Options = `--profile profiles/openraven.json -- /path/to/OpenRaven/start_linux.sh`.

Open Raven on Linux reads the pointer through X11 (`XQueryPointer`), inside a
bubblewrap sandbox. The driver's virtual pointer is a kernel input device, so it
arrives through the normal desktop input path. Open issue #19 in the Open Raven
tracker reports aim drift under Wayland; if the aim is offset there, try an X11 session.

## If something is off

| Symptom | Likely cause |
|---|---|
| Frame not visible over the game | Game in exclusive fullscreen (not the case for Open Raven on Windows), or another always-on-top window in front |
| Aim correct in the demo, shifted in the game | The game picture does not fill the monitor: set `--aspect` or `--rect` |
| Aim does not move at all | Open Raven "Mouse aim" set to `relative` or off; or its window is not in front |
| Trigger does nothing, aim works | Serial port not found or busy: `python gundriver.py --check`; close the demo first |
| Reload on every shot | The driver thinks the gun is off screen: lock is being lost (see the status line), usually glare or the border out of the camera's view |
