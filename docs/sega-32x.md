# Sega 32X Justifier demo: set-up and how it works

A ROM for a Sega 32X that follows where a Konami Justifier is aimed all the time,
without flashing the screen, in a 3D shooting range. It comes with a Justifier
library and a small 32X platform layer to build other games on. Source and the
full technical write-up: [`sega-32x/`](../sega-32x/README.md).

[![Recording of the 32X demo (animated preview)](media/sega-32x-demo.gif)](media/sega-32x-demo.mp4)

*Preview: the first 20 seconds, no sound. The full 71-second recording
with sound is [`media/sega-32x-demo.mp4`](media/sega-32x-demo.mp4). It was recorded
from the ROM running in the PicoDrive emulator with an emulated gun. The demo is a
shooting gallery with cartoon gore.*

## What you need

| You need | Notes |
|---|---|
| Genesis / Mega Drive with a 32X, NTSC | PAL is not handled |
| A CRT television | The gun cannot see a flat panel |
| A Konami Justifier (the blue gun) in controller port 2 | |
| A control pad in port 1 | A six-button pad gives every setting; the gun alone is enough to play |
| A flash cartridge that runs 32X images, and its SD card | The ROM is 4 MB |

No console? See [Play in an emulator](#play-in-an-emulator) below.

## Put the ROM on the card

### With the installer (Windows)

1. Download `32X Justifier Demo Installer.exe` from this repository's Releases page.
2. Put the flash cartridge's SD card in the PC.
3. Start the installer. It is a single file: nothing is installed on the PC. The
   file is not code-signed, so Windows may show a "Windows protected your PC"
   notice the first time; choose *More info*, then *Run anyway*.
4. The left panel lists the cards it found, with the chosen one lit. **Aim at the
   cross and click** (or press Enter).

![The 32X installer](images/s32x-installer.png)

The installer copies `justifier_demo.32x` into a `32X Justifier Demo` folder on the
card and reads it back to check the copy. If a different build is already there it
is moved to a `Backups` folder first; nothing is overwritten or deleted.

| On screen | What it does |
|---|---|
| The white box with the cross, **INSTALL** | Copy the ROM to the chosen card |
| **SD CARD** panel | Pick another card, or *Other folder* for any folder |
| **SAVE ROM AS** | Save the ROM anywhere, for an emulator |
| **BUILD SOURCE** | For people who change the code, see below |
| **HOW TO PLAY** | The page below |
| F5 | Look for cards again (it also notices a card being inserted) |
| Tab, arrows, Enter, Esc | Everything works without a mouse |

![How to play](images/s32x-installer-help.png)

### By hand

Copy [`roms/justifier_demo.32x`](../roms/) to the card. Its SHA-256 is in
[`roms/SHA256SUMS.txt`](../roms/SHA256SUMS.txt).

## Play

Plug the Justifier into port 2 and a pad into port 1, and start the ROM. It opens
on the calibration screen:

![Calibration](images/s32x-calibration.png)

The **GUN** panel on the left tells you what the console sees: a gun on port 2,
light reaching the gun this frame, trigger, START, and whether it has been aligned.
Aim at the cross in the white box and pull the trigger. The line under the panels
always says what to do next.

After the shot the white box turns into two flat greys for a third of a second:
the room's usual light, then its dimmest. Keep the gun on the box until the game
starts. The game then says whether your gun reads the room's light, reads all but
the dimmest of it, or reads neither. It changes nothing by itself; see
[If the sight will not follow the gun](#if-the-sight-will-not-follow-the-gun).

Then the range:

![The range](images/s32x-range.png)

| Input | Action |
|---|---|
| Gun trigger | Fire |
| Gun trigger while aiming off the screen | Next weapon |
| Gun START, tap | Next fire mode: single, full auto, semi+auto |
| Gun START, hold 3/4 second | Next scene: calibration, free aim, target range |
| Gun START held + trigger | Calibrate again, then back to where you were with the score kept |
| Pad START | Next scene |
| Pad B | Next weapon: machine gun, revolver, shotgun |
| Pad C, tap | Next fire mode |
| Pad X, or hold pad C | Debug read-out |
| Pad Y | Calibrate again (the same, from the pad) |
| Pad Z | Second (pink) gun on or off |
| Pad DOWN on the calibration screen | More light for the gun, if it needs it (see below) |
| Pad MODE, or pad A in the game | Next strength of the extra light, once it has been turned on. In room light it changes nothing and says so |
| Pad direction + A | Aim and fire without a gun |

Red creatures score 10 and the small fast gold ones 100. Each weapon has its own
sight, ammunition display, muzzle flash, sounds and reload:

![The three weapons at rest, firing and reloading](images/s32x-weapons.png)

**Edge look.** Aim towards an edge of the screen and the view turns that way, up
to 31 pixels sideways and 16 up or down, and eases back when the aim returns:

![The view turned left](images/s32x-edge-look.png)

### If the sight will not follow the gun

A light gun only reports where it is aimed when the picture there is bright enough
for its sensor. The range is drawn lit for that: a pair of tubes on every beam,
pale walls, floor and ceiling. By default the game adds nothing to the picture: no
spot under the aim, no glow, no brightened palette.

The sight never disappears. Its colour says what the gun is doing:

| Sight | Meaning |
|---|---|
| Cyan | The gun is reading the screen |
| Orange | No reading for a third of a second: the sight waits where the gun was last seen, usually over a creature or blood, and a shot goes there |
| Orange, blinking | The gun left by that edge: a pull there is a shot off the screen (next weapon) |

If your gun needs more light than the room gives (the test after the calibration
shot will have said so), press pad DOWN on the calibration screen. It goes round:
room light, a lit patch under the aim in four strengths, the whole picture lifted
in four levels, and back to room light. Nothing in play changes the setting by
itself, because a gun that reports nothing cannot be told from a gun aimed off the
screen.

## How the tracking works

1. While its lens sees the television's beam, the Justifier pulls one wire of
   controller port 2 low (the TH line).
2. The console's video chip can be told to **latch its beam counter** when that
   wire changes, and to raise an interrupt. The 68000 then knows the scanline and
   the horizontal position, in 2-pixel steps, at the instant the gun saw light.
3. Each frame the 68000 driver records that reading, the trigger and START, resets
   the gun, and passes three words to the 32X's SH-2 processors.
4. The SH-2 side turns the counter into a pixel: it removes the jump the counter
   makes during horizontal blanking, the gun's own delay and your calibration.
5. A filter throws away single-frame glitches, averages small movements heavily,
   lets large ones through almost directly, and holds the aim through dropouts.

The debug read-out (pad X) shows every stage:

![Debug read-out](images/s32x-debug.png)

What this means for a game built on it:

- The gun needs light wherever the player can aim, every frame. The picture must
  not flash or dim. This demo gets the light from the art itself, and keeps a
  lit patch under the aim and a brighter palette as options chosen by hand.
- A gun that goes dark is usually aimed off the screen. Decide what a gun needs
  on a calibration screen and keep it fixed in play.
- Port 2 belongs to the gun and the external (level 2) interrupt to the driver.
- NTSC, 320 x 224.

How the picture, the weapons and the sound are made (everything is rendered by
the build scripts): [`sega-32x/README.md`](../sega-32x/README.md).

## Play in an emulator

The PicoDrive emulator models the Justifier but its libretro core cannot switch it
on. [`emulator-patch/`](../emulator-patch/README.md) holds a small patch that adds
the switch, with a link to the emulator, the exact revision and build steps.

You need nothing from your own game backups to run this demo in it. The optional
files (the three 32X BIOS images, by file name) are listed in that page; they are
not included here.

## Build it yourself

You need Python 3 with NumPy and Pillow, plus three things that are not in this
repository:

| What | Where it goes | Where to get it |
|---|---|---|
| GCC for SH-2 (`sh-elf`) | `sega-32x/tools-local/sh2/bin/` | Build one, or use a 32X kit such as [marsdev](https://github.com/andwn/marsdev) |
| 68000 assembler and linker, named `as.exe` and `ld.exe` | `sega-32x/tools-local/m68k/` | [SGDK](https://github.com/Stephane-D/SGDK) ships them, or any m68k binutils |
| The 32X start-up block, 1,040 bytes | `sega-32x/tools-local/32x-startup.bin` | The installer copies it out of the demo ROM for you |

The installer's **Build source** page checks all of this, fetches the start-up
block, runs the build and installs the result:

![The Build source page](images/s32x-installer-build.png)

Or by hand, in `sega-32x/`:

```
python tools/build.py
```

The first build ray-traces all the artwork and takes about a quarter of an hour;
later builds use the cache in `build/gen/`. Every build carries its date and time,
shown in the corner of the calibration screen, so a ROM you build differs from the
one in `roms/` by that stamp.

`python tools/test_rom.py` runs 113 automated checks in the patched PicoDrive.
`python tools/sim_gun.py` is a mathematical model of the television, the counters
and a gun, and `python tools/sim_light.py` runs modelled guns and hands over the
game's real pictures to see how much of the room each can read; both need a C
compiler for the PC.

## What has been checked

| Where | State |
|---|---|
| PicoDrive emulator, 113 automated checks | Aim within 2 pixels at 25 points, edges, dropouts, calibration and its room-light test, weapons, fire modes, scoring, edge look, the light level of the room, frame time |
| Mathematical simulation | Counter mapping, a still gun through dropouts, sweeps past every edge; modelled guns over the game's pictures read the lit room on 97% or more of the fields they are aimed at it |
| Real console, eight reports on earlier builds | The gun is detected, calibrates and tracks. On the room as first drawn (dark) it needed help: the whole picture brightened tracked best but looked washed out, and a lit patch under the aim tracked but got in the way of the picture |
| Real console, not yet tried | This build, in which the room itself is drawn lit and nothing is added to the picture; the second (pink) gun |

The full list of open questions is in [`sega-32x/README.md`](../sega-32x/README.md).
