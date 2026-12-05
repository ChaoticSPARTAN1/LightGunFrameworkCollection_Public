"""Build the 32X light-gun demo:  python tools/build.py

Generates the assets (the pre-rendered pictures take about a minute the first
time and are cached in build/gen/), compiles the SH-2 program, assembles the 68000 host and
writes build/justifier_demo.32x. Tools are taken from tools-local/ (see
README.md): sh2/ (sh-elf GCC), m68k/ (m68k binutils) and 32x-startup.bin.
"""
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import gen_assets  # noqa: E402

LOCAL = ROOT / 'tools-local'
BUILD = ROOT / 'build'
ROM = BUILD / 'justifier_demo.32x'
BACKUPS = ROOT / 'backups'
HOST_AT = 0x800        # 68000 program, runs at 0x880800
SH2_AT = 0x2000        # SH-2 image, copied to 0x06000000 by the boot ROM
STARTUP_SHA256 = '1560453ebb511bfbec67be147c0c067f926c4012659bf8bf65d9478ae2ac7103'


def run(*command):
    command = [str(c) for c in command]
    result = subprocess.run(command, cwd=BUILD, capture_output=True, text=True)
    if result.returncode:
        sys.exit(' '.join(command) + '\n' + result.stdout + result.stderr)
    return result.stdout


def startup_block():
    """The 32X boot ROM only starts a cartridge that carries Sega's start-up
    block at 0x3F0-0x7FF. It is not part of this repository."""
    path = LOCAL / '32x-startup.bin'
    if not path.exists():
        sys.exit(f'Missing {path}: the 1040-byte 32X start-up block (ROM offsets 0x3F0-0x7FF of any '
                 '32X cartridge you own). See README.md, "Build".')
    data = path.read_bytes()
    if len(data) != 0x410:
        sys.exit(f'{path} must be exactly 1040 bytes')
    if hashlib.sha256(data).hexdigest() != STARTUP_SHA256:
        print('warning: start-up block differs from the one this was tested with')
    return data


def archive(rom):
    """Keep a dated copy of every distinct build in backups/ (never overwritten
    or deleted). Profiling builds (EXTRA_CFLAGS) are not kept."""
    if not rom.exists() or os.environ.get('EXTRA_CFLAGS'):
        return
    data = rom.read_bytes()
    tag = hashlib.sha256(data).hexdigest()[:8]
    BACKUPS.mkdir(exist_ok=True)
    if not any(BACKUPS.glob(f'*_{tag}.32x')):
        stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(rom.stat().st_mtime))
        (BACKUPS / f'{rom.stem}_{stamp}_{tag}.32x').write_bytes(data)


def build():
    sh = LOCAL / 'sh2/bin'
    m68k = LOCAL / 'm68k'
    obj = BUILD / 'obj'
    obj.mkdir(parents=True, exist_ok=True)
    boot = startup_block()
    gen_assets.generate(BUILD / 'gen/assets.h')

    # ---- SH-2 program ----
    folders = [ROOT / 'src/platform', ROOT / 'src/lightgun', ROOT / 'src/game']
    flags = ['-m2', '-mb', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-Werror', '-Wno-unused-const-variable', '-ffreestanding', '-fno-builtin',
             '-fno-common', '-fno-stack-protector', '-fno-asynchronous-unwind-tables', '-ffunction-sections',
             '-fdata-sections', '-I', BUILD / 'gen']
    flags += os.environ.get('EXTRA_CFLAGS', '').split()     # e.g. EXTRA_CFLAGS=-DFRAME_TICKS=1
    # shown on the calibration screen, so the television itself says which build is running
    flags += ['-DBUILD_STAMP="BLD ' + time.strftime('%m%d-%H%M') + '"']
    for folder in folders:
        flags += ['-I', folder]
    objects = []
    for source in sorted(s for folder in folders for s in folder.glob('*.c')):
        target = obj / (source.stem + '.o')
        run(sh / 'sh-elf-gcc.exe', *flags, '-c', source, '-o', target)
        objects.append(target)
    run(sh / 'sh-elf-as.exe', '--big', '--isa=sh2', '--small', ROOT / 'src/platform/sh2_start.s', '-o', obj / 'sh2_start.o')
    libgcc = run(sh / 'sh-elf-gcc.exe', '-m2', '-mb', '-print-libgcc-file-name').strip()
    run(sh / 'sh-elf-ld.exe', '-EB', '--gc-sections', '-T', ROOT / 'src/platform/sh2.ld', obj / 'sh2_start.o', *objects,
        libgcc, '-Map', obj / 'sh2.map', '-o', obj / 'sh2.elf')
    if run(sh / 'sh-elf-nm.exe', '-u', obj / 'sh2.elf').strip():
        sys.exit('SH-2 program has unresolved symbols')
    run(sh / 'sh-elf-objcopy.exe', '-O', 'binary', obj / 'sh2.elf', obj / 'sh2.bin')
    program = (obj / 'sh2.bin').read_bytes()
    program += bytes(-len(program) & 3)
    data = (BUILD / 'gen/data.bin').read_bytes()
    if SH2_AT + len(program) > gen_assets.DATA_BASE:
        sys.exit('SH-2 image runs into the data block')

    # ---- 68000 host ----
    run(m68k / 'as.exe', '-m68000', '--register-prefix-optional', '-I', ROOT / 'src/lightgun', '-I', ROOT / 'src/platform',
        ROOT / 'src/platform/md_host.s', '-o', obj / 'md_host.o')
    run(m68k / 'ld.exe', '-e', 'entry', f'-Ttext={0x880000 + HOST_AT:#x}', '--oformat=binary', obj / 'md_host.o', '-o', obj / 'md_host.bin')
    host = (obj / 'md_host.bin').read_bytes()
    if len(host) > SH2_AT - HOST_AT:
        sys.exit('68000 host does not fit')

    # ---- cartridge image ----
    size = 0x20000
    while size < gen_assets.DATA_BASE + len(data):
        size *= 2
    rom = bytearray(size)

    def u32(offset, value):
        struct.pack_into('>I', rom, offset, value)

    def text(offset, length, value):
        rom[offset:offset + length] = value.encode('ascii').ljust(length)[:length]

    u32(0, 0x01000000)                                  # initial stack
    for offset in range(4, 0x100, 4):
        u32(offset, 0x3F0)                              # every vector: the start-up block
    text(0x100, 16, 'SEGA 32X')
    text(0x110, 16, '(C)     2026.DEC')
    text(0x120, 48, 'JUSTIFIER LIGHT GUN RANGE')
    text(0x150, 48, 'JUSTIFIER LIGHT GUN RANGE')
    text(0x180, 14, 'GM LGDEMO32-00')
    text(0x190, 16, 'J6')
    u32(0x1A0, 0)
    u32(0x1A4, size - 1)
    u32(0x1A8, 0xFF0000)
    u32(0x1AC, 0xFFFFFF)
    text(0x1B0, 0x40, '')
    text(0x1F0, 16, 'JUE')
    # The 32X boot ROM owns the 68000 vectors and forwards them to this jump
    # table: entry n serves vector n+1 (entry 0 = reset, entry 25 = level 2).
    base = 0x880000 + HOST_AT
    for entry in range((0x3C0 - 0x200) // 6):
        target = base if entry == 0 else base + 6 if entry == 25 else base + 12
        rom[0x200 + entry * 6:0x202 + entry * 6] = b'\x4e\xf9'
        u32(0x202 + entry * 6, target)
    text(0x3C0, 16, 'MARS LIGHTGUN')
    for offset, value in [(0x3D0, 0), (0x3D4, SH2_AT), (0x3D8, 0), (0x3DC, len(program)),
                          (0x3E0, 0x06000240), (0x3E4, 0x06000244), (0x3E8, 0x06000000), (0x3EC, 0x06000120)]:
        u32(offset, value)
    rom[0x3F0:0x800] = boot
    rom[HOST_AT:HOST_AT + len(host)] = host
    rom[SH2_AT:SH2_AT + len(program)] = program
    rom[gen_assets.DATA_BASE:gen_assets.DATA_BASE + len(data)] = data    # pictures and music, read in place
    checksum = sum(struct.unpack(f'>{(size - 0x200) // 2}H', rom[0x200:])) & 0xFFFF
    struct.pack_into('>H', rom, 0x18E, checksum)
    archive(ROM)                    # the build this one replaces, if it was never kept
    ROM.write_bytes(rom)
    archive(ROM)
    symbols = {parts[2]: int(parts[0], 16) for line in run(sh / 'sh-elf-nm.exe', obj / 'sh2.elf').splitlines()
               if len(parts := line.split()) == 3}
    used = symbols['__bss_end'] - 0x06000000
    print(f'{ROM.relative_to(ROOT)}: {size // 1024}K, SH-2 image {len(program)} bytes, '
          f'SDRAM used {used} of {0x3C000}, data {len(data)} bytes, 68000 host {len(host)} bytes')


if __name__ == '__main__':
    build()
