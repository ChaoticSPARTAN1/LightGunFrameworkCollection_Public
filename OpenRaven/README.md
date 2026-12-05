# Open Raven with the Polymega GC01 light gun

This folder is a ready-made add-on for [Open Raven](https://github.com/wuzzy450/OpenRaven).
Copy one folder into your Open Raven folder, run the set-up once, and the game plays
with a Polymega GC01 light gun on a Windows PC.

The same files have been offered to the Open Raven project as
[pull request #25](https://github.com/wuzzy450/OpenRaven/pull/25). Whether or not
that is merged, they are kept here so they are always available in one place.

| | |
|---|---|
| Tested with | Open Raven v1.1.4 on Windows 11, one GC01 gun, a 3440x1440 monitor, Python 3.14 |
| Works | Aim, fire, reload, grenade, start, coin, the F1 menu |
| SteamOS | Played on a Steam Deck (2026-12-05) in Desktop Mode and in Gaming Mode: the gun as player 1 docked, a Steam Controller with gyro as player 2, and handheld without the gun unchanged. It needs changes to Open Raven itself: see [`steamos/`](steamos/README.md) |
| Players | One gun, player 1 |

## What is in here

| Path | What it is |
|---|---|
| `lightgun/polymega-gc01/` | The add-on: the gun driver, the Open Raven control profile, a set-up script and a launch script |
| `lightgun/polymega-gc01/README.md` | The full instructions: set-up, playing, controls, tips, troubleshooting |

There is nothing of Open Raven itself in this folder and none of the game's files.
Get Open Raven from its own project page; the game files are yours to supply, as
that project explains.

## Install

1. Get Open Raven working with the mouse first (`start_windows.bat`).
2. Copy the `lightgun` folder from here into your Open Raven folder, next to
   `start_windows.bat`. You should end up with:

   ```
   OpenRaven\
     start_windows.bat
     lightgun\
       polymega-gc01\
         setup_gc01.bat
         play_with_gc01.bat
         ...
   ```

   The folder has to sit exactly there: the launch script looks for the game two
   folders above itself.
3. Plug the gun in and double-click `lightgun\polymega-gc01\setup_gc01.bat`. It
   finds or offers to install Python, installs NumPy and OpenCV into a private
   folder of its own, tests the driver, checks the gun, and offers to switch the
   game to the 2-player cabinet. It asks before installing or changing anything.

## Play

Double-click `lightgun\polymega-gc01\play_with_gc01.bat`. It checks the gun, runs
the calibration (about a minute), then starts the driver and the game together.
`play_with_gc01.bat nocal` skips the calibration and reuses the last one.

Everything else, including what each button on the gun does, is in
[`lightgun/polymega-gc01/README.md`](lightgun/polymega-gc01/README.md).

## How this relates to `polymega-gc01/`

The driver files in `lightgun/polymega-gc01/` (`gundriver.py`, `demo.py`, `pmgun/`,
`profiles/`) are copies of the ones in [`../polymega-gc01/`](../polymega-gc01/), so
that this folder works by itself once it is copied into the game. If you want the
driver for other games, the launcher, the packaged Windows app or the Linux files,
use [`../polymega-gc01/`](../polymega-gc01/) instead.

More about Open Raven and the gun:

- [`../polymega-gc01/docs/open-raven.md`](../polymega-gc01/docs/open-raven.md):
  notes on the game's settings, the frame and what was measured.
- [`../polymega-gc01/openraven/`](../polymega-gc01/openraven/): a draft patch to
  Open Raven's source that would have the game draw the white frame itself. It
  has not been compiled or run yet, and the add-on in this folder does not need
  it.

## Independent work

This add-on is unofficial. It is not affiliated with or endorsed by the Open Raven
project, Playmaji (Polymega), Sinden Technology or the owners of the game. The
names are used only to say what it works with. It contains no code, firmware or
files from any of them.

## Licence

MIT, copyright (c) 2026 ChaoticSPARTAN1; see
[`lightgun/polymega-gc01/LICENSE`](lightgun/polymega-gc01/LICENSE).
