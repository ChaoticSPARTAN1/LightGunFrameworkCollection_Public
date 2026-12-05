# Polymega GC01 light gun on a PC: set-up and how it works

A driver that makes the Polymega GC01 USB light gun work as a pointer on an
ordinary PC monitor, a launcher to run it, a demo, and a ready-made control profile
for [Open Raven](https://github.com/wuzzy450/OpenRaven). Source and the full
technical write-up: [`polymega-gc01/`](../polymega-gc01/README.md).

This is unofficial software. It is not associated with Playmaji (Polymega) or
Sinden Technology and contains none of their code or firmware.

![The launcher](images/polymega-launcher.png)

## What you need

| You need | Notes |
|---|---|
| A Polymega GC01 light gun | Plugged into a USB port of the PC |
| Windows 10 or 11 | Linux and SteamOS code is written but has not been run yet |
| A monitor or television | Any flat panel; the gun's camera looks for a border drawn on it |
| Room to stand back | About 1.5 screen-widths, so the whole border is in the camera's view |

No driver has to be installed. Windows sets up the gun's camera and serial port by
itself (the serial driver arrives through Windows Update the first time).

## Install

1. Download `PolymegaLightGun-0.6.0-windows.zip` from this repository's Releases page.
2. Unzip it anywhere: a folder on the desktop, another drive, a USB stick.
3. Start `PolymegaLightGun.exe`. It is not code-signed, so Windows may show a
   "Windows protected your PC" notice the first time; choose *More info*, then
   *Run anyway*.

That is the whole installation. Nothing is written outside that folder, Python is
not needed, and deleting the folder removes everything.

![The program icons](images/icons.png)

*Top row: the launcher's icon at the sizes Windows shows it. The other two rows are
the NES and 32X installers.*

## The four steps

### 1. Check gun

Looks for the gun's camera and serial port and reports what it found in the log
pane, along with your monitors and whether a calibration exists. If the camera or
port is missing, unplug the gun, plug it in again and press 1 once more.

### 2. Calibrate

Do this once per screen and seat. It takes about half a minute.

First sweep the gun slowly around the whole screen for five seconds. This measures
the camera's lens:

![Calibration, part 1](images/polymega-calibrate-1.png)

Then aim the gun's sights at each of nine targets and pull the trigger (holding
steady for a second also works):

![Calibration, part 2](images/polymega-calibrate-2.png)

The result is saved as `calibration.json` beside the program. Every game and
profile uses the same file. Esc cancels and keeps the earlier calibration.

### 3. Try the demo

A crosshair that follows the gun and a 30-second target game. The small picture in
the corner is what the gun's camera sees, with the border it found outlined:

![The demo's target game](images/polymega-demo-game.png)

| Gun | Keyboard | Action |
|---|---|---|
| Trigger | Space, left mouse | Fire |
| Side button 1 | C | Calibrate |
| Side button 2 | G | Target game |
| Side button 3 | D | Camera view on / off |
| Side button 4 | V | Camera view size |
| Stick click | A | Play area: full screen, 16:9, 4:3 |
| | B | Border colour |
| | Q, Esc | Quit |

### 4. Play a game

1. Pick the controls in *Controls for*: the default mouse layout, or Open Raven.
2. Press **Start driver**. A white frame appears around the screen and the gun now
   moves the mouse pointer.
3. Start your game, or switch to it. The game must run in a window or in
   borderless full screen; exclusive full screen hides the frame.
4. Press **Stop driver** when you are done. Holding side buttons 3 and 4 together
   for a second and a half pauses and resumes the driver from the gun.

*Practice run* shows the frame and prints what would be sent, without touching the
mouse or keyboard. Use it to see that everything lines up before a real game.

The driver works with games and emulators that read the mouse pointer's position.
A game that only reads relative mouse movement needs its own "light gun" or
"absolute mouse" option. One gun, player 1.

### Open Raven

Choose *Open Raven* in the launcher, start the driver, then start the game.
Trigger fires, trigger while aiming off the screen reloads, and the side buttons
are reload, grenade, start and coin. You supply the game; nothing of it is
included. The full guide is [`polymega-gc01/docs/open-raven.md`](../polymega-gc01/docs/open-raven.md).

For a ready-made version, [`OpenRaven/`](../OpenRaven/README.md) holds a folder to
copy into the game, with a set-up script and a script that calibrates and then
starts the driver and the game together.

## How it works

Unlike a retail camera light gun, the GC01 is not a USB mouse. To the PC it is
three plain devices behind a small hub, and the PC does all the work:

| Device | What it gives |
|---|---|
| A standard USB camera in the barrel, 640 x 480 at 60 frames a second | Where the gun points |
| A USB serial port | Trigger, four side buttons, the stick and its click |

**Position.** The driver draws a bright frame around the picture. This is what the
gun's camera sees (simulated here):

![The camera's view of the frame](images/polymega-camera-view.png)

For each camera frame the tracker:

1. Finds the frame's outer and inner edges in the picture.
2. Refines every edge point to a fraction of a pixel and undoes the lens distortion.
3. Fits a straight line to each side and intersects them for four exact corners.
4. Works out, from the corners, which point of the screen the middle of the
   barrel's view lands on.
5. Applies the calibration and a smoothing filter, and moves the pointer there.

If the game picture is so bright that it merges with the inner edge, the outer
edge alone is used, and the other way round. A coloured frame (blue, green) can be
chosen when the picture has a lot of white.

**Buttons.** The gun never sends anything by itself. About 60 times a second the
driver sends one byte asking for the input state and gets the buttons and stick
back. That read command is the only thing the driver, demo and launcher ever send to the
gun: they never write settings or firmware.

**Calibration** stores four things: the lens distortion, which way up the camera
is, which pixel of the camera picture the barrel points at, and a fine correction
fitted to the nine targets.

The USB details, the serial protocol byte by byte and the accuracy measurements
are in [`polymega-gc01/README.md`](../polymega-gc01/README.md) and
[`polymega-gc01/docs/`](../polymega-gc01/docs/).

## Run from source instead

Python 3.9 or newer with `numpy` and `opencv-python`, in `polymega-gc01/`:

```
python gundriver.py --check
python demo.py
python gundriver.py --calibrate-if-needed --profile profiles/openraven.json
```

`python demo.py --sim` needs no gun: the mouse plays the gun through a simulated
camera. `python gundriver.py --selftest` checks the whole chain the same way.
To package the Windows app yourself: `pip install pyinstaller`, then
`python packaging/build_exe.py`.

Linux and SteamOS: [`polymega-gc01/docs/steamos.md`](../polymega-gc01/docs/steamos.md).

## If something is wrong

| What you see | What to try |
|---|---|
| "No lock", or the pointer jumps | Step back until the whole frame is inside the camera view (side button 3 in the demo shows it). On a very wide screen use a 16:9 or 4:3 play area |
| Aim is off by the same amount everywhere | Calibrate again from where you will stand |
| The frame glows or looks thick to the camera | Lower the screen brightness a little. It happens most in a dark room |
| Bright game picture confuses it | Choose a blue frame (`--border-color blue`, or B in the demo) |
| No frame over the game | Run the game windowed or borderless, not in exclusive full screen |
| Camera or serial port not found | Replug the gun; close other programs that use a camera |

## What has been checked

| Part | State |
|---|---|
| Finding the gun, reading its buttons and stick | Checked on a real gun, Windows 11 |
| Aim position | Checked on a real gun with an earlier build; the current tracker in simulation and on saved camera frames |
| The driver's frame, mouse and key output | Each part checked on Windows; self-test passes |
| The packaged app | Starts, self-test passes, finds the gun; the launcher's buttons have not been pressed with the gun in hand |
| A real game with the gun | Not yet played |
| Linux / SteamOS | Written, not run |
