"""Build the ROM: regenerate graphics, assemble every src/**/*.s, link.

    python tools/build.py

Output: build/zapper_demo.nes (+ .dbg and labels.txt for debugging/tests).
Any new .s file dropped under src/ is picked up automatically.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CC65 = ROOT / 'tools-local' / 'cc65' / 'bin'
BUILD = ROOT / 'build'
ROM = BUILD / 'zapper_demo.nes'


def run(*args):
    result = subprocess.run([str(a) for a in args], cwd=ROOT)
    if result.returncode:
        sys.exit(result.returncode)


def main():
    run(sys.executable, ROOT / 'tools' / 'gen_gfx.py')
    obj_dir = BUILD / 'obj'
    obj_dir.mkdir(parents=True, exist_ok=True)
    objects = []
    for source in sorted((ROOT / 'src').rglob('*.s')):
        obj = obj_dir / ('_'.join(source.relative_to(ROOT / 'src').with_suffix('.o').parts))
        run(CC65 / 'ca65.exe', '-g', '-I', 'src', '-I', 'build/gfx', '--bin-include-dir', 'build/gfx',
            '-o', obj, source)
        objects.append(obj)
    run(CC65 / 'ld65.exe', '-C', 'cfg/cnrom.cfg', '-o', ROM, '--dbgfile', ROM.with_suffix('.dbg'),
        '-Ln', BUILD / 'labels.txt', '-m', BUILD / 'map.txt', *objects)
    print(f'built {ROM.relative_to(ROOT)} ({ROM.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
