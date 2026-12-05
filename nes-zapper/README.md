# NES Zapper tracking demo

An NES ROM that tracks where a Zapper light gun is aimed, continuously, without
flashing the screen, plus a small engine and Zapper library meant to be reused
in other projects. (The Sega 32X / Justifier version is in [`../sega-32x/`](../sega-32x/).)

- **ROM:** `build/zapper_demo.nes` once built; a ready-built copy is in [`../roms/`](../roms/) (mapper 3 / CNROM, 32K PRG + 32K CHR, NTSC). Copy it to a flash cartridge's SD card or use the installer. Illustrated guide: [`../docs/nes-zapper.md`](../docs/nes-zapper.md).
- **Needs:** a CRT television, and a Zapper in controller port 2 (or a Famicom gun on the expansion port).

## Status

Verified in the Mesen emulator with its Zapper model (`python tools/test_rom.py`):
tracked position within 4 pixels across the screen, exact in Y, fire modes,
weapons, reloads, target hits, ducks and clays, scoring and calibration all checked. On a real
console, tracking and single shots have been confirmed working; the weapons,
the reworked automatic fire, the new aim filter and the sound have not been
tried there yet (the emulator checks do not listen to the audio).

## Controls

| Input | Action |
| --- | --- |
| Trigger | Fire |
| Trigger while aiming off-screen | Reload (next weapon if already full) |
| UP / DOWN | Next weapon: revolver, machine gun, shotgun |
| SELECT | Next fire mode (single, full auto, semi+auto) |
| START | Switch between Free Aim and Target Range (skips calibration) |
| A | Debug read-out: raw and averaged position, poll index, trigger hold time |
| B | Recalibrate (B again on the calibration screen clears the correction) |
| LEFT / RIGHT | Less / more smoothing (6, 12, 18 or 24 frames; shown as `N` in the debug read-out) |

Weapons (each sets its usual fire mode when picked; SELECT overrides it):

| Weapon | Rounds | Shot | Reload |
| --- | --- | --- | --- |
| Revolver | 6 | one exact shot, large mark | swing-out cylinder |
| Machine gun | 50 | automatic, 12 a second, small spread | new belt under the feed cover |
| Shotgun | 2 | 7 pellets scattered up to 15 pixels | break action, two shells |

Each weapon has its own muzzle flashes (one of four picked at random per shot,
drawn behind the weapon, never over it), its own shot sound, and sounds for every step
of its reload. A weapon reloads by itself when it runs dry. In the Target Range, targets
appear at three distances (far ones are smaller and drift more slowly); red
targets score 10, gold targets 100. Every pellet is judged on its own.
A duck (100 points) and a clay disc take turns crossing the range: the clay is
thrown away from the player and shrinks as it goes, scoring 10 while it is
still close and 100 after that. A hit leaves no bullet mark; marks are drawn
last, so where a scanline runs out of sprites it is a mark that goes missing
and never part of a target.

### Fire modes and the official Zapper

An official NES Zapper cannot report "trigger held". Its trigger bit is set
only while the trigger passes the half-way point, so a normal pull is one
short pulse however long you squeeze. Automatic fire therefore works like this:

- **Single** - one shot per pull.
- **Full auto** - pull once and it keeps firing; pull again to stop. It also stops when you aim off the screen or the weapon runs dry. A gun that can hold its trigger signal (clone guns with a plain switch, or an official gun held exactly at half pull for more than 0.4 s) fires while held and stops on release.
- **Semi+auto** - one shot per pull. Two quick pulls, or holding the trigger, switch to automatic as above.

Clone guns that idle "pressed" are detected at start-up.

## Build and test

```
python tools/build.py       # graphics + assemble + link -> build/zapper_demo.nes
python tools/test_rom.py    # run the emulator checks, screenshots in build/test/
python tools/filter_sim.py  # the aim-filter comparison behind the tracker's smoothing
python tools/deploy.py <card folder>...   # copy the ROM to SD cards
```

`deploy.py` never overwrites a build: the ROM already on a card is moved into
a `Backups` folder next to it, and every build is also kept in `backups/` here.
`T_DEBUG=1 python tools/test_rom.py` adds the CPU time of each stage of the
main loop for any slow frame to `build/test/result.txt`.

The assembler and the emulator are not included. Put cc65 in `tools-local/cc65/bin/` (`ca65.exe`, `ld65.exe`; <https://cc65.github.io/>) and, for the tests, a portable Mesen in `tools-local/mesen/` (<https://www.mesen.ca/>). Python needs Pillow.

## How the tracking works

The gun's photodiode trips when the CRT beam paints something bright inside
its field of view. Each frame the tracker counts CPU cycles from vblank to the
top of the picture, then polls the sensor every 6 cycles: the scanline of the
first detection is Y, and the poll that caught it gives X in 18-pixel steps.
The start time is shifted by one cycle each frame over a 6-frame cycle and the
known shift is added back, so the average resolves X far finer than one step.

X is then averaged over whole 6-frame cycles, leaving out the lowest and
highest reading. The window grows (up to the smoothing setting) while the aim
stays put and falls back to a single cycle as soon as the newest cycle
disagrees with the average by more than the readings' own scatter. In
`tools/filter_sim.py` this roughly halves the reticle's jitter and its
response time to a jump compared with a fixed 12-frame average, at the cost
of about a pixel more lag while drifting slowly at the widest setting.

Consequences for anything built on it:

- The playfield must be bright everywhere (NES colours `$2x`/`$3x`). Dark art belongs in the HUD.
- Nothing black may sit exactly on the aim point (reticle centre, bullet marks), or the gun stops seeing the beam there.
- The tracker owns the CPU from vblank until the gun sees light (or the playfield ends), so game logic runs after that point each frame. With the gun off-screen or aimed low that leaves about 5,700 CPU cycles; the heaviest frame in the test run finishes 8 scanlines (about 900 cycles) inside it.
- NTSC timing only.

## Layout

```
src/engine/   reusable NES layer: reset, constant-time NMI + hook, VRAM queue,
              sprites, pad, sound effects (3-channel scripts, see sound.s),
              scene manager, CHR bank  (engine.inc)
src/zapper/   the light-gun library: tracking, trigger, fire control (zapper.inc)
src/game/     this demo: scenes, HUD, effects, arsenal (weapons), flyers (duck, clay)
tools/        gen_gfx.py + weapon_art.py (all art is generated), build.py,
              test_rom.py/.lua, filter_sim.py, deploy.py
backups/      every build that was copied to a card
cfg/          linker layout
```

`src/zapper/zapper.inc` documents what a host game must provide and every
tuning constant; `src/zapper/weapon.s` explains the fire control. To add a
scene, write an init and an update routine and add a row to the scene table in
`src/game/main.s`. To add a weapon, model it in `tools/weapon_art.py` (the
view models are small 3D models ray-cast into sprites) and add a column to the
tables in `src/game/arsenal.s`. Any new `.s` file under `src/` is built
automatically.

The view model is 6 sprites wide because the NES shows 8 sprites per scanline
and the reticle needs the other 2.
