# First run on SteamOS: hand-off note and checklist

For the first session on a Steam Deck (docked) or a Steam Machine, after this project
has been pushed and cloned there. [steamos.md](steamos.md) explains each part; this page
is the order to do things in, what to write down, and what must stay the same as on
Windows.

## Where things stand at hand-off (2026-12-05)

| Part | State |
|---|---|
| Windows 11, Open Raven v1.1.4 | Played with the gun, including the bright second mission |
| Settings that are proven with the gun | White frame, 3.5% thick, 3% black gap (`profiles/openraven.json`). Keep them |
| Linux / SteamOS code (`pmgun/mouseout.py`, `pmgun/overlaywin.py`, `pmgun/serialport.py`, `linux/`) | Written, never run |
| Calibration | Belongs to one gun and one screen. It is not in the repository: calibrate again on the SteamOS screen |

Things already known from Windows that apply here too:

- A blue frame failed on the real camera; a 1.2% gap lost the frame in bright scenes
  from far back. Do not change colour or gap while getting Linux to work, or two
  things change at once.
- The gun's camera needs the whole frame in view. On a wide screen, stand well back.
- Use Open Raven's 2-player cabinet with one gun (`players = 2`).

## What to have ready

- The Deck in its dock (or the Steam Machine) on the TV or monitor you will play on.
  The gun's camera cannot use the Deck's own small screen from arm's length.
- The gun on a USB port of the dock. A keyboard and mouse for the first session.
- Desktop Mode, with a password set (`passwd`), for the one `sudo` step.
- Internet access for the one-time set-up (pip downloads numpy and OpenCV).
- Open Raven for Linux already working with the mouse (`./start_linux.sh`), with your
  own game files. Play a minute with the mouse first so game problems and gun problems
  are not mixed up.

## Steps, in order

Write the result of each step in the table at the end. Stop at the first step that
fails, and collect the three things listed under "If a step fails".

1. **Get the project.** While the repository is private, `git clone` needs you to be
   signed in (`gh auth login`, or copy the folder over on a USB stick).

   ```bash
   git clone https://github.com/ChaoticSPARTAN1/LightGunFrameworkCollection_Public.git
   cd LightGunFrameworkCollection_Public/polymega-gc01
   ```

2. **One-time set-up.**

   ```bash
   chmod +x linux/*.sh
   ./linux/setup.sh
   ```

   It makes `.venv` inside the project, installs numpy and OpenCV into it, and installs
   one udev rule (asks for your password). Then unplug the gun and plug it back in.

3. **Is the gun found?**

   ```bash
   .venv/bin/python gundriver.py --check
   ```

   Wanted: the camera `CamE` found, a serial port `/dev/ttyUSB0` found, both
   "readable/writable: yes", `/dev/uinput writable: yes`.

4. **Self-test (no gun needed).**

   ```bash
   .venv/bin/python gundriver.py --profile profiles/openraven.json --selftest
   ```

   Wanted: `PASS`. This is the same simulated run that passes on Windows.

5. **Calibrate, then a dry run.**

   ```bash
   .venv/bin/python gundriver.py --profile profiles/openraven.json --calibrate --dry-run
   ```

   Sweep the gun, shoot the nine targets. The driver then prints what it would send
   instead of sending it. Wanted: the status line shows `ON SCREEN`, a lock near 100%
   and about 50 fps while you aim at the screen. Ctrl+C stops it.

6. **Live pointer in Desktop Mode.** The same without `--calibrate --dry-run`:

   ```bash
   .venv/bin/python gundriver.py --profile profiles/openraven.json
   ```

   Wanted: the white frame around the screen, and the desktop pointer follows the gun.
   Trigger = left click.

7. **Open Raven in Desktop Mode.** Set `players = 2` in Open Raven's
   `openraven/graphics.ini` (or F1 > Cabinet > Players), then:

   ```bash
   ./linux/run-with-gun.sh --profile profiles/openraven.json -- /path/to/OpenRaven/start_linux.sh
   ```

   Wanted: frame over the game, aim follows the gun, trigger fires, trigger off screen
   reloads, side button 2 throws a grenade. The driver's output is in
   `pmgun-driver.log`.

8. **As a non-Steam game.** In Steam (Desktop Mode): Add a Non-Steam Game. Target =
   the full path of `linux/run-with-gun.sh`, Start In = this project's folder, Launch
   Options = `--profile profiles/openraven.json -- /path/to/OpenRaven/start_linux.sh`.
   Start it from Steam, still in Desktop Mode.

9. **Game Mode.** Start the same entry in Game Mode. This is the least certain step:
   Gamescope may not show the driver's frame. If the game runs but there is no white
   frame, that is the expected failure, not a broken install. Write it down and play in
   Desktop Mode for now.

## Differences from Windows to expect

| On Windows | On SteamOS |
|---|---|
| `play-openraven.local.bat` does check, calibration and game in one go | Calibrate once by hand (step 5); `run-with-gun.sh` starts driver and game |
| The frame shows only while the game window is in front, and the driver stops when the game closes | Not written for Linux yet: the frame is drawn around the whole monitor from the moment the driver starts and stays until it stops. `run-with-gun.sh` stops the driver when the game exits |
| Ctrl+Alt+Q stops the driver | Not written for Linux yet. Closing the game stops it through `run-with-gun.sh`; from a terminal, Ctrl+C |
| Pointer and keys are sent with Windows' input functions | Sent through `/dev/uinput` as a virtual pointer and keyboard. Open Raven issue #19 reports aim drift under Wayland: try an X11 session if the aim is offset |

## If a step fails

Collect these three and keep them with the step number:

```bash
.venv/bin/python gundriver.py --check > check.txt 2>&1
dmesg | tail -30 > dmesg.txt          # right after plugging the gun in
cp pmgun-driver.log driver-log.txt    # if the step used run-with-gun.sh
```

The table "What is most likely to need fixing" in [steamos.md](steamos.md) lists the
likely causes and the first thing to try for each. Camera frames and logs show your
room and name your device: keep them out of the repository (`captures/` and
`pmgun-driver.log` are already ignored).

## Result sheet

| Step | Result (works / fails / not tried) | Notes |
|---|---|---|
| 1 Project copied | | |
| 2 Set-up | | |
| 3 Gun found (camera, serial, uinput) | | |
| 4 Self-test | | |
| 5 Calibration and dry run (lock %, fps) | | |
| 6 Pointer follows the gun in Desktop Mode | | |
| 7 Open Raven in Desktop Mode | | |
| 8 Started from Steam in Desktop Mode | | |
| 9 Game Mode (frame visible?) | | |

Also note: SteamOS version, Deck or Steam Machine model, screen size and resolution,
X11 or Wayland session, and how far from the screen you stood.

## After the first run

- Update the status table in the top-level `README.md` and the status line at the top
  of [steamos.md](steamos.md) with what was actually run.
- A second pull request to Open Raven (Linux / SteamOS launcher and instructions)
  follows only when steps 1 to 8 work.
