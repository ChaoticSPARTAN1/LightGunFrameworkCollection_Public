# What is included

Every part needed to use each project, and where it is: **here** (in this
repository), on the **Releases** page (program downloads too large for the
repository), or **yours to supply** (hardware, and other people's software that
this project may not redistribute).

## To play the NES Zapper demo

| Part | Where |
|---|---|
| The demo ROM, `roms/zapper_demo.nes` | Here |
| Installer for Windows, `NES Zapper Demo Installer.exe` | Releases (its source is here, in `installers/`) |
| NES or Famicom, CRT television, Zapper, control pad, flash cartridge | Yours |

## To play the 32X Justifier demo

| Part | Where |
|---|---|
| The demo ROM, `roms/justifier_demo.32x` | Here |
| Installer for Windows, `32X Justifier Demo Installer.exe` | Releases (its source is here, in `installers/`) |
| Genesis / Mega Drive, 32X, CRT television, Justifier, control pad, flash cartridge | Yours |

## To play the 32X demo in an emulator

| Part | Where |
|---|---|
| The demo ROM | Here |
| The patch that switches the Justifier on in PicoDrive, and its build script | Here, in `emulator-patch/` |
| PicoDrive itself | Its own repository, linked from `emulator-patch/README.md` |
| 32X BIOS images | Not needed. Optional, from your own console; the file names are in `emulator-patch/README.md` |

## To use the Polymega GC01 on a PC

| Part | Where |
|---|---|
| The driver, demo and launcher as a ready-to-run Windows app, `PolymegaLightGun-0.6.0-windows.zip` | Releases |
| The same as Python source | Here, in `polymega-gc01/` |
| Control profiles (default, Open Raven) | Here, in `polymega-gc01/profiles/`, and inside the app |
| Linux / SteamOS set-up files | Here, in `polymega-gc01/linux/` |
| A Polymega GC01 gun and a PC | Yours |
| Gun drivers or firmware | None needed; Windows' own camera and serial drivers are used |
| Open Raven and its game files, to play that game | Open Raven from its own repository; the game files are yours |

## To play Open Raven with the GC01

| Part | Where |
|---|---|
| The add-on folder with the driver, the control profile, the set-up script and the launch script (Windows) | Here, in `OpenRaven/lightgun/` |
| Python 3.12 or newer, NumPy, OpenCV | <https://www.python.org/>; the set-up script offers to install Python and fetches the two packages with `pip` |
| Open Raven and its game files | Open Raven from its own repository; the game files are yours |
| A Polymega GC01 gun and a Windows PC | Yours |

## To rebuild everything from source

| Part | Where |
|---|---|
| All source code of the three projects, the installers and the tools | Here |
| All artwork, fonts and sound | Here, as code: the build scripts draw, render and synthesise them. There are no binary art or sound files to fetch |
| Fonts, backdrops and icons used by the installers | Here, in `installers/assets/` (and the scripts that make them) |
| Python 3 with Pillow, NumPy, OpenCV, PyInstaller as each part needs | <https://www.python.org/>, `pip` |
| cc65 assembler, for the NES ROM | <https://cc65.github.io/> |
| GCC for SH-2 and 68000 binutils, for the 32X ROM | See [the 32X guide](sega-32x.md#build-it-yourself) |
| The 32X start-up block, for the 32X ROM | Copied out of `roms/justifier_demo.32x` by the installer's *Build source* page |
| Mesen and the patched PicoDrive, for the automated checks only | Their own sites; see each project's README |

## Checked

On 2026-12-04 a fresh copy of this folder, with only the outside tool chains above
added, rebuilt both ROMs:

| ROM | Result |
|---|---|
| `zapper_demo.nes` | Identical to the copy in `roms/`, byte for byte |
| `justifier_demo.32x` | Identical to the copy in `roms/`, byte for byte. Builds made since carry their date and time (shown on the calibration screen), so a rebuild of the current ROM differs from the copy in `roms/` by that stamp |

From the same fresh copy both installers ran from source and the Polymega
self-test passed.

Not covered by that check: the automated emulator tests were not re-run from the
fresh copy, and nothing was built or run on Linux.
