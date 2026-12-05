#!/bin/bash
# Build a PicoDrive libretro core with the Justifier light gun selectable.
#
#   ./build_core.sh <picodrive source tree> [output folder]
#
# <picodrive source tree> is a checkout of PicoDrive at the revision below (see
# README.md). It is only read: the build happens in a copy. Windows: run this in
# the MSYS2 MINGW64 shell (packages: gcc, make, patch, curl).
set -euo pipefail

REV=1890c2932234c9d30f4cd3851d02228baae8f09e
HERE=$(cd "$(dirname "$0")" && pwd)
PRISTINE=${1:?usage: build_core.sh <picodrive source tree> [output folder]}
OUT=${2:-$HERE/out}
WORK=$OUT/picodrive-build

# The patch was written for one revision; say so if the checkout is another.
if HEAD=$(git -C "$PRISTINE" rev-parse HEAD 2>/dev/null) && [ "$HEAD" != "$REV" ]; then
    echo "warning: this checkout is at $HEAD; the patch was written for $REV" >&2
fi

rm -rf "$WORK"
mkdir -p "$OUT"
cp -r "$PRISTINE" "$WORK"
cd "$WORK"

# A plain checkout has empty submodule folders. The libretro build needs four
# single files from them; fetch each at the commit the pinned revision points to
# and check it. (cyclone is not used on x86, libchdr is switched off below.)
fetch() { # <dest> <url> <sha256>
    mkdir -p "$(dirname "$1")"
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

# No CHD support (libchdr absent), bundled tremor instead of a system vorbis,
# so the Windows DLL only depends on KERNEL32/msvcrt.
case "$(uname -s)" in
    MINGW*|MSYS*) PLATFORM=win; CORE=picodrive_libretro.dll ;;
    *)            PLATFORM=unix; CORE=picodrive_libretro.so ;;
esac
make -f Makefile.libretro platform=$PLATFORM use_libchdr=0 PLATFORM_TREMOR=1 -j"$(nproc)"

cp "$CORE" "$OUT/${CORE/picodrive/picodrive_justifier}"
sha256sum "$OUT/${CORE/picodrive/picodrive_justifier}"
