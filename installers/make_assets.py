"""Collect what the installers need from the two ROM projects into installers/assets/.

    python make_assets.py

Reads (never writes) the NES and 32X project folders:
  fonts      the 5x7 fonts defined in each project's asset generator
  pictures   one emulator screenshot of each ROM, used as the installer backdrop
  ROMs       the newest build of each demo
Everything it writes is original work of these projects.
"""
import ast
import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "assets"
# The projects sit beside installers/ in the published collection (nes-zapper/, sega-32x/, roms/)
# and two folders up in the author's working layout.
if (HERE.parent / "nes-zapper").is_dir():
    ROOT = HERE.parent
    NES, S32X = ROOT / "nes-zapper", ROOT / "sega-32x"
    NES_ROM, S32X_ROM = ROOT / "roms/zapper_demo.nes", ROOT / "roms/justifier_demo.32x"
else:
    ROOT = HERE.parents[1]
    NES, S32X = ROOT, ROOT / "sega32x"
    NES_ROM, S32X_ROM = NES / "build/zapper_demo.nes", S32X / "build/justifier_demo.32x"

# Glyphs the ROM fonts do not have but file paths and messages need (5 bits per row).
EXTRA = {
    "\\": [0x10, 0x10, 0x08, 0x04, 0x02, 0x01, 0x01], "_": [0, 0, 0, 0, 0, 0, 0x1F],
    "[": [0x0E, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0E], "]": [0x0E, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0E],
    "'": [0x04, 0x04, 0x08, 0, 0, 0, 0], '"': [0x0A, 0x0A, 0, 0, 0, 0, 0],
    "&": [0x0C, 0x12, 0x14, 0x08, 0x15, 0x12, 0x0D], ";": [0, 0x0C, 0x0C, 0, 0x0C, 0x04, 0x08],
    "@": [0x0E, 0x11, 0x17, 0x15, 0x17, 0x10, 0x0E], "|": [4, 4, 4, 4, 4, 4, 4],
    "~": [0, 0, 0x08, 0x15, 0x02, 0, 0], "^": [0x04, 0x0A, 0x11, 0, 0, 0, 0],
    "$": [0x04, 0x0F, 0x14, 0x0E, 0x05, 0x1E, 0x04],
    "(": [0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02], ")": [0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08],
    "?": [0x0E, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04], "#": [0x0A, 0x0A, 0x1F, 0x0A, 0x1F, 0x0A, 0x0A],
}


def literal(path, name):
    """The value of a top-level `name = {...}` assignment in a Python source file."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return ast.literal_eval(node.value)
    raise SystemExit("%s: no %s" % (path, name))


def fonts():
    nes = {ch: [int(v, 16) for v in rows.split()] for ch, rows in literal(NES / "tools/gen_gfx.py", "FONT").items()}
    wide = {ch: [int(v, 16) for v in rows.split()] for ch, rows in literal(NES / "tools/gen_gfx.py", "WIDE").items()}
    s32x = {ch: [int(v, 2) for v in rows.split()] for ch, rows in literal(S32X / "tools/gen_assets.py", "FONT").items()}
    for ch, rows in EXTRA.items():
        nes.setdefault(ch, rows)
        s32x.setdefault(ch, rows)
    s32x.setdefault(" ", [0] * 7)
    return {"nes": {"glyphs": nes, "wide": wide}, "s32x": {"glyphs": s32x, "wide": {}}}


def pictures():
    """Backdrops from the projects' own test screenshots (python tools/test_rom.py makes them).
    Without them the pictures already in assets/ are kept."""
    if not (NES / "build/test/2_free_aim.png").exists() or not (S32X / "build/test/09_range.png").exists():
        print("no test screenshots found: keeping the pictures in assets/")
        return
    # NES: the Free Aim screen with the sight painted out and the status bar blacked.
    im = Image.open(NES / "build/test/2_free_aim.png").convert("RGB")
    sky = im.getpixel((104, 50))
    im.paste(sky, (92, 58, 116, 82))
    im.paste((0, 0, 0), (0, 194, 256, 240))
    im.save(OUT / "nes_bg.png")
    # NES: a target, cut out of the Target Range screen.
    shot = Image.open(NES / "build/test/9_duck.png").convert("RGBA")
    cx, cy, r = 70.5, 112.5, 12.7
    target = Image.new("RGBA", (27, 27), (0, 0, 0, 0))
    for y in range(27):
        for x in range(27):
            sx, sy = 57 + x, 99 + y
            if (sx - cx) ** 2 + (sy - cy) ** 2 <= r * r:
                target.putpixel((x, y), shot.getpixel((sx, sy)))
    target.save(OUT / "nes_target.png")
    # 32X: the range, as the room behind the panels.
    Image.open(S32X / "build/test/09_range.png").convert("RGB").save(OUT / "s32x_bg.png")


def roms():
    info = {}
    for key, path in (("nes", NES_ROM), ("s32x", S32X_ROM)):
        data = path.read_bytes()
        shutil.copy2(path, OUT / path.name)
        info[key] = {"file": path.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    (OUT / "roms.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


def main():
    OUT.mkdir(exist_ok=True)
    (OUT / "fonts.json").write_text(json.dumps(fonts()), encoding="utf-8")
    pictures()
    for key, rom in roms().items():
        print(key, rom["file"], rom["bytes"], "bytes", rom["sha256"][:8])
    print("assets in", OUT)


if __name__ == "__main__":
    main()
