#!/bin/bash
# Rebuild tools-local/picodrive/picodrive_justifier_libretro.dll from a
# pristine PicoDrive 1890c2932234c9d30f4cd3851d02228baae8f09e tree + our patch.
#
# Run in the MSYS2 MINGW64 environment, e.g. from a Windows shell:
#   set MSYSTEM=MINGW64
#   C:\msys64\usr\bin\bash.exe -lc "<this folder>/build_core.sh <picodrive source tree>"
# The argument is the path of the pristine source tree (it is only read).
set -euo pipefail

REV=1890c2932234c9d30f4cd3851d02228baae8f09e
HERE=$(cd "$(dirname "$0")" && pwd)
LOCAL=$HERE/../../tools-local
PRISTINE=${1:?usage: build_core.sh <picodrive source tree>}
WORK=$LOCAL/picodrive-build
OUT=$LOCAL/picodrive/picodrive_justifier_libretro.dll

# Fresh working copy; the pristine tree is never built in or written to.
rm -rf "$WORK"
cp -r "$PRISTINE" "$WORK"
cd "$WORK"

# The tree has empty submodule folders. The libretro build needs three single
# files from them; fetch each at the commit the pinned revision points to.
# (cyclone is not used on x86, libchdr is switched off below.)
fetch() { # <dest> <url> <sha256>
    curl -sSfL -o "$1" "$2"
    echo "$3 *$1" | sha256sum -c -
}
RAW=https://raw.githubusercontent.com
fetch pico/sound/emu2413/emu2413.c \
    $RAW/digital-sound-antiques/emu2413/a2dfc20ff507e4fd075cd325620bcea655e2c1f7/emu2413.c \
    ef302f1d824d23b54cd7e196b9ff53e8567ea63596977060c7b0cfbaa4974113
fetch pico/sound/emu2413/emu2413.h \
    $RAW/digital-sound-antiques/emu2413/a2dfc20ff507e4fd075cd325620bcea655e2c1f7/emu2413.h \
    a6e3adc35034e20afdf0839206be3362c7329bd460b9e90e9116a68ab3a5b9de
fetch platform/libpicofe/plat.h \
    $RAW/irixxxx/libpicofe/9ed5822606dd7ff20a782a882e8fd611cb53ba88/plat.h \
    37793b6c559ad3c3ceaafd0a2c5c22d29de845e4e5834ff29b8b042b2213db5d
fetch platform/common/dr_libs/dr_mp3.h \
    $RAW/mackron/dr_libs/dd762b861ecadf5ddd5fb03e9ca1db6707b54fbb/dr_mp3.h \
    62e71438fc696db0c9cb1b9c7593c00aca1a983b6cd398868a149a35eba40185

# Expose the Justifier light gun through the libretro front end.
patch -p1 < "$HERE/picodrive_justifier.patch"

# No CHD support (libchdr absent), bundled tremor instead of a system vorbis
# so the DLL only depends on KERNEL32/msvcrt. FAME 68k core + SH-2 DRC are the
# x86-64 defaults; picodrive_drc=disabled still selects the SH-2 interpreter.
make -f Makefile.libretro platform=win use_libchdr=0 PLATFORM_TREMOR=1 -j"$(nproc)"

mkdir -p "$(dirname "$OUT")"
cp picodrive_libretro.dll "$OUT"
sha256sum "$OUT"
