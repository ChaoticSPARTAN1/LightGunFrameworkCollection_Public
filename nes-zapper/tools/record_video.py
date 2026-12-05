"""Record a gameplay clip with sound: build/test/gameplay.mp4 (needs ffmpeg).

    python tools/record_video.py

Mesen plays the ROM from tools/record_video.lua, saving every frame and every
write to the sound registers; the sound is then rebuilt from those writes
(the demo uses constant-volume pulse, triangle and noise only).
"""
import array
import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MESEN = ROOT / 'tools-local' / 'mesen'
ROM = ROOT / 'build' / 'zapper_demo.nes'
OUT = ROOT / 'build' / 'test'
WORK = ROOT / 'build' / 'video'
SYMBOLS = ['t_state', 't_x', 't_y', 'f_state', 'f_x', 'f_y', 'ars_reload']
CPU = 1789773
FPS = 60.0988
RATE = 44100
NOISE_PERIOD = [4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068]


def sound(writes, frames):
    """Rebuild the audio from (frame, register, value) writes."""
    by_frame = {}
    for frame, reg, value in writes:
        by_frame.setdefault(frame, []).append((reg, value))
    reg = [0] * 16
    reg[0] = reg[12] = 0x30
    tri_on = False
    p_phase = t_phase = n_acc = 0.0
    lfsr, n_out = 1, 0
    out = array.array('h')
    done = 0
    level = 0.0
    for frame in range(1, frames + 1):
        for r, v in by_frame.get(frame, []):
            reg[r - 0x4000] = v
            if r == 0x4008:
                tri_on = v == 0xFF
        want = int(frame * RATE / FPS)
        p_period = reg[2] | (reg[3] & 7) << 8
        p_vol = (reg[0] & 15) / 15 if p_period >= 8 else 0
        p_duty = 0.5 if reg[0] & 0x80 else 0.125
        p_step = CPU / (16 * (p_period + 1)) / RATE
        t_period = reg[10] | (reg[11] & 7) << 8
        t_step = CPU / (32 * (t_period + 1)) / RATE if tri_on and t_period >= 2 else 0
        n_vol = (reg[12] & 15) / 15
        n_step = CPU / NOISE_PERIOD[reg[14] & 15] / RATE
        tap = 6 if reg[14] & 0x80 else 1
        while done < want:
            p_phase = (p_phase + p_step) % 1
            t_phase = (t_phase + t_step) % 1
            n_acc += n_step
            total, count = 0, 0
            while n_acc >= 1:
                n_acc -= 1
                lfsr = lfsr >> 1 | ((lfsr ^ lfsr >> tap) & 1) << 14
                n_out = 1 - (lfsr & 1)
                total += n_out
                count += 1
            noise = total / count if count else n_out
            s = (0.20 * p_vol * (1 if p_phase < p_duty else -1)
                 + 0.30 * (abs(t_phase * 4 - 2) - 1 if t_step else 0)
                 + 0.34 * n_vol * (noise * 2 - 1))
            level += (s - level) * 0.55                 # the console's own low-pass, roughly
            out.append(int(max(-1, min(1, level)) * 30000))
            done += 1
    return out


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (MESEN / 'settings.json').write_text(json.dumps({
        'Debug': {'ScriptWindow': {'AllowIoOsAccess': True}},
        'Nes': {'Port1': {'Type': 'NesController'}, 'Port2': {'Type': 'NesZapper'}}}))
    labels = (ROOT / 'build' / 'labels.txt').read_text()
    syms = {name: int(re.search(r'al ([0-9A-F]+) \.' + name + r'\n', labels)[1], 16) for name in SYMBOLS}
    env = dict(os.environ, T_OUT=WORK.as_posix(), T_SYMS=';'.join(f'{k}={v}' for k, v in syms.items()))
    subprocess.run([str(MESEN / 'Mesen.exe'), '--testRunner', (ROOT / 'tools' / 'record_video.lua').as_posix(),
                    ROM.as_posix(), '--timeout=500'], env=env, timeout=560)
    frames = len(list(WORK.glob('f*.png')))
    writes = [tuple(map(int, line.split())) for line in (WORK / 'apu.txt').read_text().splitlines()]
    print(f'{frames} frames, {len(writes)} sound writes')
    with wave.open(str(WORK / 'sound.wav'), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(sound(writes, frames).tobytes())
    target = OUT / 'gameplay.mp4'
    subprocess.check_call(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', f'{FPS}', '-start_number', '3',
                           '-i', str(WORK / 'f%05d.png'), '-i', str(WORK / 'sound.wav'),
                           '-vf', 'scale=1024:960:flags=neighbor', '-c:v', 'libx264', '-crf', '16',
                           '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', str(target)])
    print(target)


if __name__ == '__main__':
    main()
