# PicoDrive patch: Konami Justifier light gun in the libretro core

The 32X demo reads a Konami Justifier. PicoDrive, the emulator the demo's tests
run in, already models that gun, but its libretro core has no way to switch it
on. This folder holds a 55-line patch that adds the switch. Nothing else is here:
no emulator, no emulator source, no BIOS, no Sega files.

| File | What it is |
|---|---|
| `picodrive_justifier.patch` | The patch (two files touched: `platform/libretro/libretro.c`, `platform/libretro/libretro_core_options.h`) |
| `build_core.sh` | Builds a patched core from a PicoDrive checkout you supply |

## What the patch does

- Adds the value **Konami Justifier** (`justifier`) to the core option
  **Input device 2** (`picodrive_input2`).
- When it is selected, the core reads a libretro light gun on port 2: screen
  position, off-screen flag, trigger and Start, and feeds them to PicoDrive's
  existing Justifier model (blue gun, control port 2).

## Get the emulator

PicoDrive is developed at <https://github.com/irixxxx/picodrive> (the same code
is mirrored at <https://github.com/libretro/picodrive>). The patch was written
against this exact revision:

```
1890c2932234c9d30f4cd3851d02228baae8f09e   (2026-09-26)
```

PicoDrive has its own licence (see `COPYING` in its source): free to use and
redistribute, not for commercial use. That licence covers PicoDrive; this
project only distributes the small patch above. The unchanged context lines
inside the patch file are PicoDrive's own and stay under its licence.

## Build

Needs `git`, `gcc`, `make`, `patch`, `curl` and `sha256sum`. On Windows use the
MSYS2 **MINGW64** shell (<https://www.msys2.org/>), which is where this was built.

```bash
git clone https://github.com/irixxxx/picodrive.git
git -C picodrive checkout 1890c2932234c9d30f4cd3851d02228baae8f09e
./build_core.sh picodrive
```

The script copies the checkout, downloads four single source files the build
needs from PicoDrive's submodules (each checked against a SHA-256), applies the
patch and builds. Result: `out/picodrive_justifier_libretro.dll` (Windows) or
`out/picodrive_justifier_libretro.so` (Linux; the Linux build has not been run
by this project).

To apply the patch by hand instead: `patch -p1 < picodrive_justifier.patch` in
the PicoDrive folder, then `make -f Makefile.libretro`.

## Use

- **With this project's tests:** put the built core at
  `sega-32x/tools-local/picodrive/picodrive_justifier_libretro.dll` and run
  `python tools/test_rom.py`. This is how the patch has been used and checked.
- **In a libretro front end (RetroArch and others):** load the built core, load
  `justifier_demo.32x`, set the core option *Input device 2* to *Konami
  Justifier*, and give port 2 a light gun (a mouse works). This is how the patch
  is meant to be used, but it has only been run through this project's own test
  harness, not in RetroArch itself.

## What you need from your own legal backups

Nothing, to run this demo: the demo ROM is included in this collection and
PicoDrive starts 32X software without BIOS files.

Not included, and only needed if you want them:

| What | Why you might want it | File names PicoDrive looks for |
|---|---|---|
| The three 32X BIOS images | PicoDrive uses the real ones instead of its built-in replacement when they are in the front end's system folder | `32X_G_BIOS.BIN`, `32X_M_BIOS.BIN`, `32X_S_BIOS.BIN` |
| Commercial Justifier games | To try the gun model with the games it was written for | your own cartridge dumps |

Dump these from hardware you own. This project does not provide them and cannot
tell you where to get them.
