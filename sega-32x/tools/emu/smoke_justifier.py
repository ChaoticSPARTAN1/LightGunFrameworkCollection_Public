"""Smoke test for picodrive_justifier_libretro.dll (patched PicoDrive core).

Loads the core through the libretro API with picodrive_input2=justifier and
runs a ROM while feeding RETRO_DEVICE_LIGHTGUN state on libretro port 1.

Without --rom it assembles a tiny 68k-only 32X test ROM (needs
tools-local/m68k/as.exe + ld.exe) that switches the 32X adapter on, enables
the port-2 TH interrupt and the VDP external interrupt, and logs into 68k RAM:
  $FF0000.w  number of level-2 (gun) interrupts taken
  $FF0002.w  HV counter word read in the handler
  $FF0006.b  port-2 data register as polled by the main loop
The first LATCH_AFTER interrupts run with VDP reg 0 bit 1 clear (unlatched HV
read), the rest with it set (latched HV read).
"""
from pathlib import Path
import argparse
import ctypes as C
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LOCAL = HERE.parent.parent / 'tools-local'
CORE = LOCAL / 'picodrive' / 'picodrive_justifier_libretro.dll'
WORK = LOCAL / 'justifier-smoke'
LATCH_AFTER = 40

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class Variable(C.Structure):
    _fields_ = [('key', C.c_char_p), ('value', C.c_char_p)]


class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p),
                ('size', C.c_size_t), ('meta', C.c_char_p)]


DEVICE_LIGHTGUN = 4
ID_TRIGGER, ID_START, ID_SCREEN_X, ID_SCREEN_Y, ID_OFFSCREEN = 2, 6, 13, 14, 15


def build_test_rom():
    """Assemble the 68k-only 32X gun test ROM, return its path."""
    WORK.mkdir(parents=True, exist_ok=True)
    # 32X HLE BIOS sends 68k vector n to $880200+(n-1)*6; level 2 = vector 26
    table = '\n'.join(
        f'    jmp (0x880000+{"int2" if vec == 26 else "hang"}).l'
        for vec in range(1, 48))
    source = f'''
    .org 0
    .long 0x00FFFE00, start
    .org 0x100
    .ascii "SEGA 32X        "
    .org 0x1F0
    .ascii "JUE             "
    .org 0x200
{table}
    .org 0x3C0
    .ascii "MARS CHECK MODE "
    .long 0, 0x3F8, 0x06000000, 4       | version, copy src, dst, length
    .long 0x020003F8, 0x020003F8        | master/slave SH2 entry
    .long 0x06000000, 0x06000000        | master/slave VBR
    .org 0x3F8
    .word 0xAFFE, 0x0009                | SH2: bra self; nop
    .org 0x400
start:                                  | still Mega Drive mode here
    move.w  #0x2700,%sr
    move.b  #1,0xA15101                 | ADEN: 32X on, ROM moves to $880000
    jmp     (0x880000+main).l
main:
    clr.l   0xFFFF0000
    clr.l   0xFFFF0004
    lea     0xC00004,%a1
    move.w  #0x8004,(%a1)               | reg 0: HV latch off, no HINT
    move.w  #0x8144,(%a1)               | reg 1: display on, no VINT
    move.w  #0x8B08,(%a1)               | reg 11: external (level 2) int on
    move.w  #0x8C81,(%a1)               | reg 12: H40
    move.b  #0x00,0xA10005              | port 2 data: gun enabled, blue gun
    move.b  #0xB0,0xA1000B              | port 2 ctrl: TH int, D5/D4 outputs
    move.w  #0x2100,%sr
loop:
    move.b  0xA10005,0xFFFF0006
    bra.s   loop
int2:
    move.w  0xC00008,%d0
    move.w  %d0,0xFFFF0002
    addq.w  #1,0xFFFF0000
    cmpi.w  #{LATCH_AFTER},0xFFFF0000
    bne.s   1f
    move.w  #0x8006,0xC00004            | reg 0 bit 1: HV latch on
1:  rte
hang:
    bra.s   hang
    .org 0x20000
'''
    asm, obj, rom = WORK / 'guntest.s', WORK / 'guntest.o', WORK / 'guntest.32x'
    asm.write_text(source)
    tools = LOCAL / 'm68k'
    subprocess.run([str(tools / 'as.exe'), '-m68000', '-o', str(obj), str(asm)],
                   check=True)
    subprocess.run([str(tools / 'ld.exe'), '-Ttext=0', '-e', '0', '--oformat', 'binary',
                    '-o', str(rom), str(obj)], check=True)
    return rom


def expected_h(x):
    """H counter byte PicoVideoTriggerTH latches for pixel x in H40."""
    slot = (x + 66) // 2
    return (slot + 0x2E if slot >= 0xB7 else slot) & 0xFF


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', type=Path, default=CORE)
    parser.add_argument('--rom', type=Path)
    parser.add_argument('--frames', type=int, default=60)
    parser.add_argument('--drc', choices=['enabled', 'disabled'], default='enabled')
    args = parser.parse_args()
    own_rom = args.rom is None
    rom = build_test_rom() if own_rom else args.rom
    system = WORK / 'empty-system'
    system.mkdir(parents=True, exist_ok=True)
    system_bytes = str(system).encode()

    options = {b'picodrive_input1': b'3 button pad',
               b'picodrive_input2': b'justifier',
               b'picodrive_drc': args.drc.encode()}
    advertised = {}
    gun = {'x': 0, 'y': 0, 'off': 0, 'trigger': 0, 'start': 0}
    queries = set()

    def environment(cmd, data):
        if cmd in (9, 31):      # system / save directory
            C.cast(data, C.POINTER(C.c_char_p))[0] = system_bytes
            return True
        if cmd == 10:           # pixel format
            return True
        if cmd == 15:           # GET_VARIABLE
            var = C.cast(data, C.POINTER(Variable)).contents
            value = options.get(var.key)
            if value is None:
                raw = advertised.get(var.key)
                value = raw and raw.split(b'; ', 1)[-1].split(b'|', 1)[0]
            if value is None:
                return False
            var.value = value
            return True
        if cmd == 16:           # SET_VARIABLES
            values = C.cast(data, C.POINTER(Variable))
            index = 0
            while values[index].key:
                advertised[values[index].key] = values[index].value
                index += 1
            return True
        if cmd == 17:           # GET_VARIABLE_UPDATE
            C.cast(data, C.POINTER(C.c_bool))[0] = False
            return True
        if cmd == 52:           # core options version 0 -> SET_VARIABLES
            C.cast(data, C.POINTER(C.c_uint))[0] = 0
            return True
        return False

    def input_state(port, device, index, ident):
        if port == 1 and device == DEVICE_LIGHTGUN:
            queries.add(ident)
            if ident == ID_SCREEN_X:
                return (2 * gun['x'] + 1) * 65536 // 640 - 32768
            if ident == ID_SCREEN_Y:
                return (2 * gun['y'] + 1) * 65536 // 448 - 32768
            if ident == ID_OFFSCREEN:
                return gun['off']
            if ident == ID_TRIGGER:
                return gun['trigger']
            if ident == ID_START:
                return gun['start']
        return 0

    frames_seen = [0]

    def video(data, width, height, pitch):
        frames_seen[0] += 1

    callbacks = [ENV(environment), VIDEO(video), AUDIO(lambda l, r: None),
                 BATCH(lambda data, count: count), POLL(lambda: None),
                 INPUT(input_state)]
    core = C.CDLL(str(args.core.resolve()))
    for name, callback in zip(['environment', 'video_refresh', 'audio_sample',
                               'audio_sample_batch', 'input_poll', 'input_state'],
                              callbacks):
        function = getattr(core, 'retro_set_' + name)
        function.argtypes = [type(callback)]
        function(callback)
    core.retro_load_game.argtypes = [C.POINTER(Game)]
    core.retro_load_game.restype = C.c_bool
    core.retro_get_memory_data.argtypes = [C.c_uint]
    core.retro_get_memory_data.restype = C.c_void_p
    core.retro_init()
    print('retro_init ok')
    values = advertised.get(b'picodrive_input2', b'').decode()
    print('picodrive_input2 advertised as:', values)
    assert 'justifier' in values, 'core does not offer the justifier value'
    game = Game(str(rom.resolve()).encode(), None, 0, None)
    if not core.retro_load_game(C.byref(game)):
        raise SystemExit('core rejected ROM')

    def ram():
        base = core.retro_get_memory_data(2)    # RETRO_MEMORY_SYSTEM_RAM
        raw = C.string_at(base, 8)              # 68k RAM is word-swapped on x86
        word = lambda a: raw[a] | raw[a + 1] << 8
        return word(0), word(2), raw[6 ^ 1]

    def run(count=1):
        for _ in range(count):
            core.retro_run()

    if not own_rom:
        run(args.frames)
        print(f'ran {args.frames} frames of {rom.name}, video callbacks:',
              frames_seen[0])
    else:
        failures = []

        def check(what, ok):
            print(('ok   ' if ok else 'FAIL ') + what)
            if not ok:
                failures.append(what)

        run(4)                                  # let the ROM set itself up
        count0 = ram()[0]
        gun.update(x=100, y=50)
        run(10)
        count, hv, port = ram()
        check(f'one gun irq per frame ({count - count0} in 10 frames)',
              count - count0 == 10)
        delta = (hv & 0xFF) - expected_h(100)
        check(f'unlatched HV read (reg0 bit1=0): {hv:04x}, V=50, '
              f'H={hv & 0xFF:02x} = latched {expected_h(100):02x} + {delta} slots',
              hv >> 8 == 50 and 0 < delta < 60)
        run(LATCH_AFTER)                        # ROM now sets reg 0 bit 1
        for x, y in [(0, 0), (1, 1), (100, 50), (159, 111), (299, 200),
                     (300, 222), (319, 223)]:
            gun.update(x=x, y=y)
            run(2)
            hv = ram()[1]
            want = y << 8 | expected_h(x)
            check(f'latched HV at ({x},{y}): {hv:04x} expect {want:04x}',
                  hv == want)
        before = ram()[0]
        gun.update(off=1)
        run(10)
        check(f'offscreen: {ram()[0] - before} irqs in 10 frames',
              ram()[0] == before)
        gun.update(off=0)
        run(2)
        check(f'idle port 2 data read {ram()[2]:02x} (expect 43)', ram()[2] == 0x43)
        gun.update(trigger=1)
        run(2)
        check(f'trigger held: {ram()[2]:02x} (expect 42, D0 low)', ram()[2] == 0x42)
        gun.update(trigger=0, start=1)
        run(2)
        check(f'start held: {ram()[2]:02x} (expect 41, D1 low)', ram()[2] == 0x41)
        gun.update(start=0)
        run(args.frames)
        print('lightgun ids polled on port 1:', sorted(queries))
        print('video callbacks:', frames_seen[0])
        if failures:
            raise SystemExit(f'{len(failures)} check(s) failed')
    core.retro_unload_game()
    core.retro_deinit()
    print('smoke test passed')


if __name__ == '__main__':
    sys.exit(main())
