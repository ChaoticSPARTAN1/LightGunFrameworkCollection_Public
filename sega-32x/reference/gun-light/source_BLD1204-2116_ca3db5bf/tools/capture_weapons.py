"""Screenshots of each weapon at rest, on the frame its muzzle flash lights it,
and half way through its reload, plus one sheet of all nine:
build/test/weapon_<name>_<idle|fire|reload>.png and weapons_sheet.png.

    python tools/capture_weapons.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_rom
from test_rom import Rig, OUT, SETTLE
from PIL import Image

NAMES = ['machine_gun', 'revolver', 'shotgun']
RELOAD_AT = [60, 40, 34]        # frames into the reload worth showing


def brightness(r):
    """Mean level of the lower right of the picture, where the weapon is."""
    total = 0
    for y in range(110, 220, 6):
        for x in range(150, 316, 6):
            total += sum(r.e.pixel(x, y))
    return total


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    r = Rig()
    r.run(120)
    r.tap('start')                      # calibration -> free aim
    r.e.gun = (150, 96)
    r.run(SETTLE + 20)
    files = []
    for weapon, name in enumerate(NAMES):
        r.run(40)
        path = OUT / f'weapon_{name}_idle.png'
        r.e.screenshot(path)
        files.append(path)
        # fire once and keep the brightest of the next few frames
        best, path = -1, OUT / f'weapon_{name}_fire.png'
        r.e.trigger = True
        for frame in range(10):
            r.run(1)
            if frame == 4:
                r.e.trigger = False
            level = brightness(r)
            if level > best:
                best = level
                r.e.screenshot(path)
        r.e.trigger = False
        files.append(path)
        r.run(50)
        # empty it, then stop part of the way through the reload
        for _ in range(60):
            if r.state()['reloading']:
                break
            r.pull(hold=4, after=30 if weapon else 2)
        r.run(RELOAD_AT[weapon])
        path = OUT / f'weapon_{name}_reload.png'
        r.e.screenshot(path)
        files.append(path)
        r.run(220)
        r.tap('b')
    sheet = Image.new('RGB', (3 * 640, 3 * 448))
    for i, path in enumerate(files):
        sheet.paste(Image.open(path).convert('RGB').resize((640, 448), Image.NEAREST), ((i % 3) * 640, (i // 3) * 448))
    sheet.save(OUT / 'weapons_sheet.png')
    print('wrote', OUT / 'weapons_sheet.png')


if __name__ == '__main__':
    main()
