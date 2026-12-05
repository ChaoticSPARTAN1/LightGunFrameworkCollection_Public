# Reference: the gun light and automatic brightness

Two ways of giving a light gun enough light on a dark picture, kept here for other
projects. Neither is the default of this demo any more (the room itself is drawn
bright instead; see the main README), but both worked to a degree on a real 32X
with a Justifier and a CRT, and the code, builds and tests are kept.

Nothing in this folder is built or changed by `tools/build.py`. The source here is
under the same licence as the rest of the project: take what is useful.

## Using it in another project

- **Just the idea, in the game as it is now:** the gun light and the lifted levels
  are still in the current tree and in every current ROM, by hand (see below).
  The table under "The gun light" says which functions to lift.
- **A whole tree that builds:** `gun-light/source_BLD1204-2116_ca3db5bf/` is the
  complete source of the last build made for the gun light. Put a `tools-local/`
  beside its `src/` and `tools/` (its README says what goes in it) and run
  `python tools/build.py`. The same tree builds the automatic-brightness game with
  `EXTRA_CFLAGS=-DGUN_LIGHT=0`.
- **Automatic brightness on its own:** `auto-brightness/source_20261204-1842/`
  holds the files as they stood when it was the default, with its tests.
- **Ready-built ROMs** of each experiment are in the `rom/` folders, to try on a
  console or in the patched emulator without building anything. Their SHA-256
  sums are in `SHA256SUMS.txt`.
- In the two whole trees `tools/emu/build_core.sh` takes the PicoDrive source
  folder as its argument.

## The gun light (a lit disc under the aim, "the flashlight")

The picture stays as drawn; only a disc round the gun's aim is repainted brighter
through look-up tables, on every other scanline so the picture shows through.

**It is still in the current code and in every current ROM**, switched on by hand:
pad DOWN on the calibration screen goes room light, gun light 1 to 4, whole picture
lifted 1 to 4. A build that starts on it: `EXTRA_CFLAGS=-DGUN_LIGHT=1 python tools/build.py`.

| Where in the current tree | What |
| --- | --- |
| `src/lightgun/lightgun.h`, `lightgun.c` | `LgLight`, `lg_light_init/step/rest/update/measure`: where the patch is, how big, when it goes out; `LG_LIGHT_STEPS`, `LG_LIGHT_TALL` and the radii |
| `src/platform/render.c` | `r_light()`: a disc and two rings repainted through three tables, every line or every other line; `r_relight()` |
| `tools/gen_assets.py` | `LIGHT_LIFT`, `LIGHT_GLOW` and the `lut_light*` tables: lift the luminance, keep the hue |
| `src/game/main.c` | `light_draw()`, `lights_step()`, the strength test after the calibration shot (`light_test`) |
| `tools/test_rom.py` | `test_gun_light()`; `tools/sim_light.py` runs it against a modelled gun (mode `light`) |

| File here | What it is | On the console |
| --- | --- | --- |
| `gun-light/rom/…BLD1204-1933_1b875db3_wide-disc_tracked-on-console.32x` | One strength: a disc about 54 px in radius lifted to at least 62% of white, painted bright frame for a gun off the screen | **Tracked.** "Way too much": too large, too bright, distracting |
| `gun-light/rom/…BLD1204-2038_f06832e6_four-strengths_grows-in-play.32x` | Four strengths (faint to the wide one), a strength test after calibration, and the game making the light stronger and lighting the whole picture when the gun went dark | **Failed in play**: both fired every time the gun was aimed off the screen (how the weapon is changed), so the picture kept flashing and the light kept growing |
| `gun-light/rom/…BLD1204-2116_ca3db5bf_four-strengths_fixed_edge-glow.32x` | The same four strengths, nothing changing in play, a faint glowing edge instead of the painted frame at strengths 1 to 3 | "OK but not good": the disc still gets in the way of the picture and the aim; the edge glow was not wanted |
| `gun-light/rom/justifier_demo_20261205_d07056e8_current-tree_starts-on-gun-light.32x` | The game as of BLD 1205-1120 (lit room, relit creatures; the weapons not yet relit) built with `-DGUN_LIGHT=1`: starts on the gun light at strength 1, strength test after the calibration shot, no edge glow. Also at `build/justifier_demo_gun_light.32x` | Not run. Checked in the emulator only: boots on the gun light, patch under the aim in the game |
| `gun-light/source_BLD1204-2116_ca3db5bf/` | The whole source tree of that last build, with its tests and simulations. Also the last tree with the edge glow and with the automatic-brightness code path. (The `.zip` of the same name, kept locally, adds its ROM) | |
| `gun-light/source_20261204-2104_before-BLD1204-2116/` | The whole tree just before it: the grow-in-play and search logic of BLD 1204-2038, the one that failed in play. Kept to show what not to do and how it was written (`lights_step()` in `src/game/main.c`, `lg_light_search()` in `src/lightgun/lightgun.c`) | |
| `gun-light/source_20261204-2029/` | The files that changed, as they stood for the one-strength wide disc (BLD 1204-1933) | |

What it taught, for any other light-gun game:

- A gun that reports nothing cannot be told from a gun aimed off the screen. Anything
  the game does by itself when the gun goes dark (more light, a flash, a brighter
  picture) will fire on every off-screen shot. Decide what the gun needs on a
  calibration screen and keep it fixed in play.
- The disc has to lead a moving gun (the picture is two to four fields behind the
  reading) and widen with speed, or a fast swing outruns it and the sight is left behind.
- A small faint disc is kinder to the picture and loses the gun more often; the wide
  bright one tracks and hides what is being aimed at.

## Automatic brightness (the whole picture lifted a level at a time)

The palette has five levels (0 the picture as drawn, 4 the brightest; a gamma lift).
The game started on level 2 and went one level brighter each time the gun, having
been reading, stayed dark for 0.4 s with its sight inside the picture and not parked
at an edge; it never went down by itself. Pad DOWN on the calibration screen set a
level by hand or returned to automatic.

The lifted levels are still in the current code, by hand (pad DOWN on the calibration
screen, then pad A or MODE in the game). The automatic stepping is not; it is in the
files below.

| File here | What it is | On the console |
| --- | --- | --- |
| `auto-brightness/rom/justifier_demo_auto_brightness_20261204-1935_ce8ca6df.32x` | Starts on level 2, automatic up to level 4 | **Tracked better than a fixed level**, but from level 2 up the whole game looks washed out, and the top level was too bright to look at |
| `auto-brightness/rom/justifier_demo_auto_brightness_20261204-2042_189c20cc.32x` | The same with the automatic stepping stopped at level 3 | Not reported on separately |
| `auto-brightness/source_20261204-1842/` | The files that differ, as they stood when automatic brightness was the default: `main.c` (search for `bright_auto`), `test_rom.py` with **`test_auto_brightness()`** (one level more after a moment and not at once; one for each time the light goes; stops at the top; an edge exit is not darkness; pad A still steps by hand), `sim_gun.py`, and the rest | |
| `gun-light/source_BLD1204-2116_ca3db5bf/` | A whole tree that still builds an automatic-brightness ROM: `EXTRA_CFLAGS=-DGUN_LIGHT=0 python tools/build.py` (see the comment at the top of its `src/game/main.c`) | |

The same lesson applies: the step up is triggered by a dark gun, so it must be
guarded against the gun simply being aimed away (here: only while the sight is
inside the picture and not parked at an edge), and it only ever goes one way.

## Notes

- The ROMs here are homebrew builds of this project, published like the demo ROM
  itself; like every 32X cartridge image they carry the 32X start-up block. The
  zips are local duplicates of the source folders and are ignored by git.
- The READMEs inside the source folders are the project's README as it stood at
  that build: read them for how that version behaved, not for the present state.
- Dated copies of every build are kept in the author's `backups/` folder, which is
  not published; the names above give the hash of each build.
