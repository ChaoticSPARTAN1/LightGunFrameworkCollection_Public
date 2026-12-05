"""Run the ROM in Mesen with an emulated Zapper and check what it reports.

    python tools/test_rom.py

Uses the portable Mesen in tools-local/mesen (its own settings file, so your
normal emulator setup is untouched). Results and screenshots go to
build/test/. Exit code is non-zero if a check fails.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MESEN = ROOT / 'tools-local' / 'mesen'
ROM = ROOT / 'build' / 'zapper_demo.nes'
OUT = ROOT / 'build' / 'test'
SYMBOLS = ['scene_cur', 'zap_present', 'zap_trig_invert', 'zap_x', 'zap_y', 'zap_raw_x', 'zap_raw_y',
           'zap_valid', 'zap_lost', 'zap_cal_x', 'zap_cal_y', 'wpn_mode', 'stats', 't_state', 't_x', 't_y', 't_gold',
           'ars_weapon', 'ars_ammo', 'ars_reload', 'ars_flash', 'imp_age', 'zap_kernel',
           'zap_trig', 'zap_trig_new', 'wpn_fire', 'wpn_auto', 'wait_nmi', 'input_read', 'sound_update',
           'zap_process', 'weapon_update', 'arsenal_update', 'oam_begin', 'scene_run', 'arsenal_draw', 'hud_update', 'fx_draw_aim', 'fx_draw_impacts', 'target_tick',
           'oam_end', 'f_state', 'f_x', 'f_y', 'flyer_tick']


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (MESEN / 'settings.json').write_text(json.dumps({
        'Debug': {'ScriptWindow': {'AllowIoOsAccess': True}},
        'Nes': {'Port1': {'Type': 'NesController'}, 'Port2': {'Type': 'NesZapper'},
                'RamPowerOnState': 'Random', 'EnablePpuOamRowCorruption': True,
                'EnableOamDecay': True, 'EnablePpuSpriteEvalBug': True}}))
    labels = (ROOT / 'build' / 'labels.txt').read_text()
    syms = {}
    for name in SYMBOLS:
        syms[name] = int(re.search(r'al ([0-9A-F]+) \.' + name + r'\n', labels)[1], 16)
    result = OUT / 'result.txt'
    result.unlink(missing_ok=True)
    tiles = dict(re.findall(r'TILE_(\w+)\s*= \$([0-9A-F]+)', (ROOT / 'build' / 'gfx' / 'tiles.inc').read_text()))
    env = dict(os.environ, T_TILE0=str(int(tiles['BULL'], 16)), T_TILE1=str(int(tiles['DUCK'], 16)),
               T_OUT=OUT.as_posix(), T_SYMS=';'.join(f'{k}={v}' for k, v in syms.items()))
    subprocess.run([str(MESEN / 'Mesen.exe'), '--testRunner', (ROOT / 'tools' / 'test_rom.lua').as_posix(),
                    ROM.as_posix(), '--timeout=400'], env=env, timeout=460)
    lines = result.read_text().splitlines()
    failures = []

    def check(ok, message):
        if not ok:
            failures.append(message)

    worst = 0
    for line in lines:
        f = dict(re.findall(r'(\w+)=(-?[\d,>-]+)', line))
        kind = line.split()[0]
        if kind == 'boot':
            check(f['present'] == '1' and f['invert'] == '0', 'gun not detected: ' + line)
        elif kind == 'track':
            ax, ay = map(int, f['aim'].split(','))
            gx, gy = map(int, f['got'].split(','))
            worst = max(worst, abs(gx - ax), abs(gy - ay))
            check(f['valid'] == '1' and abs(gx - ax) <= 4 and abs(gy - ay) <= 2, line)
        elif kind == 'sweep':
            worst = max(worst, abs(int(f['got']) - int(f['aim'])))
            check(abs(int(f['got']) - int(f['aim'])) <= 5, line)
        elif kind == 'settle':
            check(0 < int(f['frames']) <= 24, line)
        elif kind == 'single':
            check((f['weapon'], f['mode'], f['tap'], f['hold60'], f['ammo']) == ('0', '0', '1', '1', '4'), line)
        elif kind == 'select':
            check((f['weapon'], f['mode'], f['ammo']) == ('1', '1', '50'), line)
        elif kind == 'auto':        # 5 frames a shot; a hold stops on release, a click latches
            check(11 <= int(f['hold60']) <= 13 and f['after_release'] == '0'
                  and 7 <= int(f['latched40']) <= 9 and f['after_stop'] == '0', line)
        elif kind == 'reload':
            check(int(f['before']) < 50 and f['reloading'] == '1' and f['after'] == '50'
                  and f['shots'] == '0' and f['weapon'] == '1', line)
        elif kind == 'hybrid':
            check(f['mode'] == '2' and f['tap'] == '1' and 8 <= int(f['hold60']) <= 10
                  and f['after_release'] == '0' and 7 <= int(f['latched40']) <= 9 and f['after_stop'] == '0', line)
        elif kind == 'next':
            check((f['weapon'], f['mode'], f['ammo']) == ('2', '0', '2'), line)
        elif kind == 'shotgun':     # two shells, several pellet marks each, then it reloads itself
            check(f['shots'] == '2' and int(f['marks']) >= 5 and f['ammo'] == '1,0,2' and f['reloading'] == '1', line)
        elif kind == 'targets':
            check(f['hits'] == '4' and f['score'] == f['expect'], line)
        elif kind == 'flyer':
            check(f['seen'] == f['kind'] and f['hits_added'] == '1', 'duck or clay not hit: ' + line)
        elif kind == 'tear':
            check(f['target_parts_dropped'] == '0', 'target sprites lost to the scanline limit: ' + line)
        elif kind == 'miss':
            check(f['hits_added'] == '0', line)
        elif kind == 'cal' and 'offsets' in f:
            ox, oy = map(int, f['offsets'].split(','))
            check(abs(ox + 12) <= 3 and abs(oy + 4) <= 2 and f['scene'] == '1', line)
        elif kind == 'cal':
            gx, gy = map(int, f['got'].split(','))
            check(abs(gx - 128) <= 4 and abs(gy - 96) <= 2, line)
        elif kind == 'load':
            check(int(f['frames']) - int(f['scanned']) <= 1, 'slow frames with the gun off-screen: ' + line)
        elif kind == 'frames':
            check(int(f['total']) - int(f['scanned']) <= 4, 'dropped frames: ' + line)
        elif kind == 'error':
            failures.append(line)
    check(lines and lines[-1] == 'done', 'script did not finish')
    print('\n'.join(lines))
    print(f'\nworst tracking error: {worst} px')
    print('FAILED:\n  ' + '\n  '.join(failures) if failures else 'ALL CHECKS PASSED')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
