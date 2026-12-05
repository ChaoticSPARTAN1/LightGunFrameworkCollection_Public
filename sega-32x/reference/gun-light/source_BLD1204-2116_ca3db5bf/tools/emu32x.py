"""Drive a libretro PicoDrive core from Python: scripted pad and light gun in,
screenshots, sound level and 68000 RAM out. Used by test_rom.py.

The gun needs tools-local/picodrive/picodrive_justifier_libretro.dll: the
stock libretro build has PicoDrive's Justifier model compiled in but no way
to select it (tools/emu/ holds the small patch and the build script).
"""
from pathlib import Path
import array
import ctypes as C

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'tools-local/picodrive/picodrive_justifier_libretro.dll'

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class Variable(C.Structure):
    _fields_ = [('key', C.c_char_p), ('value', C.c_char_p)]


class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]


# Mega Drive button -> libretro joypad id, as PicoDrive maps them
PAD = {'up': 4, 'down': 5, 'left': 6, 'right': 7, 'b': 0, 'c': 8, 'a': 1, 'start': 3, 'z': 11, 'y': 9, 'x': 10, 'mode': 2}
LIGHTGUN, GUN_TRIGGER, GUN_START, GUN_X, GUN_Y, GUN_OFFSCREEN = 4, 2, 6, 13, 14, 15


class Emulator:
    def __init__(self, rom, core=CORE, drc='enabled', gun=True):
        self.pad = set()            # held pad-1 buttons, names from PAD
        self.gun = None             # (x, y) in pixels, or None = aimed off the screen
        self.trigger = self.start = False
        self.frame = None           # (rgb565 bytes, width, height)
        self.frames = 0
        self.peak = 0               # loudest sound sample since last reset
        self.record = None          # a list here collects the sound (16-bit stereo) as bytes
        system = ROOT / 'build/test/system'
        system.mkdir(parents=True, exist_ok=True)
        directory = str(system).encode()
        options = {b'picodrive_region': b'US', b'picodrive_renderer': b'accurate', b'picodrive_drc': drc.encode(),
                   b'picodrive_frameskip': b'disabled', b'picodrive_input1': b'6 button pad',
                   b'picodrive_input2': b'justifier' if gun else b'None', b'picodrive_overclk68k': b'disabled'}
        defaults = {}

        def environment(cmd, data):
            if cmd in (9, 31):
                C.cast(data, C.POINTER(C.c_char_p))[0] = directory
                return True
            if cmd == 10:
                return C.cast(data, C.POINTER(C.c_int))[0] == 2      # RGB565
            if cmd == 15:
                var = C.cast(data, C.POINTER(Variable)).contents
                value = options.get(var.key, defaults.get(var.key))
                if value is None:
                    return False
                var.value = value
                return True
            if cmd == 16:
                variables = C.cast(data, C.POINTER(Variable))
                i = 0
                while variables[i].key:
                    defaults[variables[i].key] = variables[i].value.split(b'; ', 1)[-1].split(b'|', 1)[0]
                    i += 1
                return True
            if cmd == 17:
                C.cast(data, C.POINTER(C.c_bool))[0] = False
                return True
            if cmd in (35, 52):
                C.cast(data, C.POINTER(C.c_uint))[0] = 0
                return True
            if cmd in (18, 36):
                C.cast(data, C.POINTER(C.c_bool))[0] = False
                return True
            return cmd in (1, 8, 11, 12, 13, 32, 37, 44)

        def video(data, width, height, pitch):
            if data:
                self.frame = (b''.join(C.string_at(data + y * pitch, width * 2) for y in range(height)), width, height)

        def audio_batch(data, count):
            samples = array.array('h', C.string_at(data, count * 4))
            if self.record is not None:
                self.record.append(samples.tobytes())
            self.peak = max(self.peak, max(abs(s) for s in samples) if samples else 0)
            return count

        def input_state(port, device, index, ident):
            if port == 0 and device == 1:
                if ident == 256:
                    return sum(1 << PAD[name] for name in self.pad)
                return int(any(PAD[name] == ident for name in self.pad))
            if port == 1 and device == LIGHTGUN:
                if ident == GUN_TRIGGER:
                    return int(self.trigger)
                if ident == GUN_START:
                    return int(self.start)
                if ident == GUN_OFFSCREEN:
                    return int(self.gun is None)
                if self.gun and ident == GUN_X:
                    return (2 * self.gun[0] + 1) * 65536 // 640 - 32768
                if self.gun and ident == GUN_Y:
                    return (2 * self.gun[1] + 1) * 65536 // 448 - 32768
            return 0

        self._callbacks = [ENV(environment), VIDEO(video), AUDIO(lambda a, b: None), BATCH(audio_batch),
                           POLL(lambda: None), INPUT(input_state)]
        self.core = core = C.CDLL(str(core))
        names = ['environment', 'video_refresh', 'audio_sample', 'audio_sample_batch', 'input_poll', 'input_state']
        for name, callback in zip(names, self._callbacks):
            function = getattr(core, 'retro_set_' + name)
            function.argtypes = [type(callback)]
            function(callback)
        core.retro_load_game.argtypes = [C.POINTER(Game)]
        core.retro_load_game.restype = C.c_bool
        core.retro_get_memory_data.argtypes = [C.c_uint]
        core.retro_get_memory_data.restype = C.c_void_p
        core.retro_init()
        game = Game(str(Path(rom).resolve()).encode(), None, 0, None)
        if not core.retro_load_game(C.byref(game)):
            raise SystemExit('emulator rejected the ROM')
        self.ram = core.retro_get_memory_data(2)

    def run(self, frames=1):
        for _ in range(frames):
            self.core.retro_run()
            self.frames += 1

    def reset(self):
        self.core.retro_reset()

    def word(self, address):
        """Big-endian word from 68000 RAM (PicoDrive keeps it word-swapped)."""
        raw = C.string_at(self.ram + (address & 0xFFFE), 2)
        return raw[1] << 8 | raw[0]

    def pixel(self, x, y):
        raw, width, _ = self.frame
        value = int.from_bytes(raw[(y * width + x) * 2:(y * width + x) * 2 + 2], 'little')
        return ((value >> 11) * 255 // 31, ((value >> 5) & 63) * 255 // 63, (value & 31) * 255 // 31)

    def screenshot(self, path):
        from PIL import Image
        raw, width, height = self.frame
        pixels = array.array('H', raw)
        rgb = bytes(c for v in pixels for c in ((v >> 11) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31))
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Image.frombytes('RGB', (width, height), rgb).save(path)

    def close(self):
        self.core.retro_unload_game()
        self.core.retro_deinit()
