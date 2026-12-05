# NES Zapper demo: set-up and how it works

A ROM for a real NES that follows where the Zapper is aimed all the time, without
flashing the screen, and a small engine and Zapper library to build other games on.
Source and the full technical write-up: [`nes-zapper/`](../nes-zapper/README.md).

[![Recording of the NES demo (animated preview)](media/nes-zapper-demo.gif)](media/nes-zapper-demo.mp4)

*Preview, no sound. The full 50-second recording with sound is
[`media/nes-zapper-demo.mp4`](media/nes-zapper-demo.mp4). It was recorded from the
ROM running in the Mesen emulator with an emulated Zapper.*

## What you need

| You need | Notes |
|---|---|
| NES or Famicom, NTSC | PAL timing is not handled |
| A CRT television | A Zapper cannot see a flat panel |
| A Zapper in controller port 2 | Or a Famicom gun on the expansion port |
| A control pad in port 1 | For weapon, mode and scene changes |
| A flash cartridge and its SD card | The ROM is mapper 3 (CNROM), 32K PRG + 32K CHR |

No console? The ROM runs in the Mesen emulator with its Zapper turned on. That is
how the project's own checks run.

## Put the ROM on the card

### With the installer (Windows)

1. Download `NES Zapper Demo Installer.exe` from this repository's Releases page.
2. Put the flash cartridge's SD card in the PC.
3. Start the installer. It is a single file: nothing is installed on the PC. The
   file is not code-signed, so Windows may show a "Windows protected your PC"
   notice the first time; choose *More info*, then *Run anyway*.
4. The black bar at the bottom shows the card it found and the folder it will use.
   **Shoot the big target** (click it, or press Enter).

![The NES installer](images/nes-installer.png)

The installer copies `zapper_demo.nes` into a `Zapper Demo` folder on the card and
reads it back to check the copy. If a different build is already there it is moved
to a `Backups` folder first; nothing is overwritten or deleted.

| On screen | What it does |
|---|---|
| Big target, **INSTALL** | Copy the ROM to the card shown in the bar |
| **NEXT** | Step to the next removable drive |
| **CHANGE** | Pick any folder yourself |
| **SAVE ROM** | Save the ROM anywhere, for an emulator |
| **HELP** | The page below |
| F5 | Look for cards again (it also notices a card being inserted) |
| Tab, arrows, Enter, Esc | Everything works without a mouse |

![The installer's help page](images/nes-installer-help.png)

With no card in the PC the installer says so and waits; *Save ROM* and *Change*
still work.

![The installer with no card](images/nes-installer-no-card.png)

### By hand

Copy [`roms/zapper_demo.nes`](../roms/) to the card. Its SHA-256 is in
[`roms/SHA256SUMS.txt`](../roms/SHA256SUMS.txt).

## Play

Put the card in the cartridge, plug the Zapper into port 2 and start the ROM. It
opens on the calibration screen:

![Calibration](images/nes-calibration.png)

Shoot the centre of the target once. The demo measures how far your gun and
television read from the true position and corrects for it. START skips this.

Then choose between **Free Aim** (a sight that follows the gun) and the **Target
Range** with START:

![Target range](images/nes-target-range.png)

| Input | Action |
|---|---|
| Trigger | Fire |
| Trigger while aiming off the screen | Reload (next weapon if already full) |
| UP / DOWN | Next weapon: revolver, machine gun, shotgun |
| SELECT | Next fire mode: single, full auto, semi+auto |
| START | Switch between Free Aim and Target Range |
| A | Debug read-out |
| B | Recalibrate |
| LEFT / RIGHT | Less / more smoothing of the aim |

Red targets score 10 and gold ones 100. A duck (100) and a clay disc take turns
crossing the range. Every weapon reloads by itself when it runs dry and has its
own reload animation and sounds:

![Shotgun reload](images/nes-shotgun-reload.png)

**Automatic fire with an official Zapper.** An official Zapper cannot report that
its trigger is held: it sends one short pulse per pull. So in *full auto* you pull
once to start firing and pull again to stop. Guns that can hold their trigger
signal fire while held.

## How the tracking works

A Zapper has no idea where it points. It holds one photodiode that trips when the
television's electron beam paints something bright inside its narrow field of view.
Classic games black out the screen and flash a white box per target to use that.
This demo does not flash anything. It measures *when* in the frame the gun first
sees the beam:

1. Each frame the code counts CPU cycles from the start of the picture and polls the
   gun every 6 cycles.
2. The scanline of the first detection is **Y**.
3. The poll that caught it gives **X**, at first only in steps of 18 pixels.
4. The start time is shifted by one cycle each frame, over a cycle of 6 frames, and
   the known shift is added back. Averaging those 6 readings resolves X far finer
   than one step.
5. A filter averages over more cycles while the gun is still and falls back to one
   cycle as soon as it moves, which keeps the sight steady without making it lag.

The debug read-out (pad A) shows the raw and averaged readings:

![Debug read-out](images/nes-debug.png)

What this means for a game built on it:

- The playfield must be bright everywhere the player can aim; dark art belongs in
  the status bar.
- Nothing black may sit exactly on the aim point, so the sight has a bright centre.
- The tracker owns the CPU from the top of the picture until the gun sees light, so
  game logic runs after that each frame.

More detail, with the numbers: [`nes-zapper/README.md`](../nes-zapper/README.md).

## Build it yourself

You need Python 3 with Pillow, and the cc65 assembler (<https://cc65.github.io/>).

1. Put cc65 where the build looks for it: `nes-zapper/tools-local/cc65/bin/` must
   hold `ca65.exe` and `ld65.exe`.
2. In `nes-zapper/`:

```
python tools/build.py
```

The result is `nes-zapper/build/zapper_demo.nes`. All graphics are generated by the
build scripts; there are no binary assets to fetch. Built from an unchanged copy of
this repository, the ROM is byte-for-byte the one in `roms/`.

`python tools/test_rom.py` runs the automated checks. It needs a portable copy of
the Mesen emulator in `nes-zapper/tools-local/mesen/` (<https://www.mesen.ca/>).

## What has been checked

| Where | State |
|---|---|
| Mesen emulator, automated checks | Position within 4 pixels across the screen, exact in Y; fire modes, weapons, reloads, hits, scoring, calibration |
| Real console | Tracking and single shots confirmed working |
| Real console, not yet tried | The weapons, the reworked automatic fire, the newest aim filter, the sound |
