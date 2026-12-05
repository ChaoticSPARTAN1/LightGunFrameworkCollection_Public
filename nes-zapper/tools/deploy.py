"""Copy the built ROM to SD cards, keeping every older build.

    python tools/deploy.py E:/ZapperDemo F:/ZapperDemo

For each destination folder, a ROM that is already there is first moved into
its "Backups" sub-folder (named after the time it was built); the same older
build is also kept in the project's own backups/ folder. Nothing is ever
overwritten or deleted. Works for any ROM: pass --rom for another file.
"""
import argparse
import filecmp
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def stamped(path):
    """zapper_demo.nes -> zapper_demo_20261202_153000.nes, from the file's own date."""
    when = time.strftime('%Y%m%d_%H%M%S', time.localtime(path.stat().st_mtime))
    return f'{path.stem}_{when}{path.suffix}'


def keep(path, folder):
    """Put a copy of path in folder under its dated name, unless it is already there."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / stamped(path)
    n = 1
    while target.exists() and not filecmp.cmp(path, target, shallow=False):
        n += 1
        target = folder / f'{Path(stamped(path)).stem}_{n}{path.suffix}'
    if not target.exists():
        shutil.copy2(path, target)
        print(f'  kept {target}')
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('folders', nargs='*', type=Path, help='destination folders (SD cards)')
    parser.add_argument('--rom', type=Path, default=ROOT / 'build' / 'zapper_demo.nes')
    parser.add_argument('--archive', type=Path, default=ROOT / 'backups', help="the project's backups folder")
    args = parser.parse_args()

    print(f'{args.rom} ({args.rom.stat().st_size} bytes)')
    keep(args.rom, args.archive)                    # every deployed build is archived
    for folder in args.folders:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / args.rom.name
        if target.exists():
            if filecmp.cmp(args.rom, target, shallow=False):
                print(f'{target}: already this build')
                continue
            keep(target, args.archive)
            keep(target, folder / 'Backups')
        shutil.copy2(args.rom, target)
        ok = filecmp.cmp(args.rom, target, shallow=False)
        print(f'{target}: {"copied and verified" if ok else "COPY DOES NOT MATCH"}')


if __name__ == '__main__':
    main()
