# ROM installers

Two small programs that put a demo ROM on a flash cartridge's SD card. Each is drawn
with its ROM's own font and pictures at the console's resolution and scaled up, so
it looks like the game it installs.

| Installer | Looks like | How you install |
|---|---|---|
| NES Zapper Demo Installer | The ROM's target range | Shoot (click) the big target |
| 32X Justifier Demo Installer | The ROM's calibration screen | Aim at the cross and click |

![NES installer](pictures/nes_main.png)

![32X installer](pictures/s32x_main.png)

## What they do

1. Find removable drives. With several in the PC they start on the one that already
   has the demo's folder, then on one that looks like a flash cartridge's card; any
   other card or folder can be picked.
2. Copy the ROM into a folder on the card (`Zapper Demo` or `32X Justifier Demo`).
3. If a different ROM of the same name is already there, move it into a `Backups`
   folder first. Nothing is overwritten or deleted.
4. Read the copy back and compare it with the original.

*Save ROM* writes the ROM anywhere, for emulators. The window notices a card being
inserted by itself; F5 looks again, Esc goes back or quits, and Tab, the arrow keys
and Enter work without a mouse.

The 32X installer also has a **Build source** page for people who change the code.
It shows which of the five things the build needs are present (source folder,
Python with NumPy, the SH-2 compiler, the 68000 assembler, the 32X start-up block),
can copy the start-up block out of the demo ROM, runs the build, and then installs
your build instead of the bundled one. The NES project needs no such page: its
build has no console-specific piece.

The installers write only to the folder you choose. They install nothing on the PC
and keep no settings.

## Run from source

Python 3.9 or newer with Pillow (`pip install pillow`); tkinter comes with Python.

```
python nes_installer.py
python sega32x_installer.py
```

## Build the .exe files

```
pip install pyinstaller pillow
python make_assets.py     # fonts and pictures from the projects, ROMs from roms/
python make_icons.py
python build_exes.py      # -> ../dist/
```

Each .exe is a single file of about 21 MB that carries Python, Pillow, Tcl/Tk and
the ROM. Those components keep their own licences (Python Software Foundation
License, the Pillow licence, the Tcl/Tk licence; the PyInstaller bootloader is GPL
with an exception that allows distributing packaged programs).

## Files

| File | What it is |
|---|---|
| `romkit.py` | Shared: pixel font, the scaled screen, card detection, the careful copy |
| `nes_installer.py`, `sega32x_installer.py` | The two installers |
| `make_assets.py` | Collects fonts, backdrops and ROMs into `assets/` |
| `make_icons.py` | Draws the program icons |
| `build_exes.py` | Packages the installers with PyInstaller |
