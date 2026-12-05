"""Draw the three program icons (original artwork, made by this script).

    python make_icons.py

  assets/nes.ico, assets/s32x.ico                      the two ROM installers
  polymega.ico in the Polymega project's packaging/     the Polymega GC01 launcher
PNG previews are written beside them.
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
if (HERE.parent / "polymega-gc01").is_dir():        # the published collection
    SHOTS, POLYMEGA = HERE / "pictures", HERE.parent / "polymega-gc01" / "packaging"
else:                                               # the author's working layout
    SHOTS, POLYMEGA = HERE.parent / "shots", HERE.parents[1] / "polymega-lightgun" / "packaging"
SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def polymega(size=1024):
    """A screen with the white tracking border and the gun's aim point on it."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = size / 256.0

    def r(*v):
        return [int(round(x * u)) for x in v]
    d.rounded_rectangle(r(8, 8, 248, 248), radius=int(46 * u), fill=(13, 18, 38, 255))          # tile
    d.rounded_rectangle(r(30, 52, 226, 204), radius=int(14 * u), fill=(255, 255, 255, 255))    # the border...
    d.rounded_rectangle(r(48, 70, 208, 186), radius=int(5 * u), fill=(9, 12, 24, 255))         # ...around the picture
    cx, cy = 128, 128
    blue = (47, 155, 255, 255)
    d.ellipse(r(cx - 34, cy - 34, cx + 34, cy + 34), outline=blue, width=int(9 * u))           # sight ring
    for x0, y0, x1, y1 in ((cx - 50, cy - 5, cx - 18, cy + 5), (cx + 18, cy - 5, cx + 50, cy + 5),
                           (cx - 5, cy - 50, cx + 5, cy - 18), (cx - 5, cy + 18, cx + 5, cy + 50)):
        d.rectangle(r(x0, y0, x1, y1), fill=blue)
    d.ellipse(r(cx - 10, cy - 10, cx + 10, cy + 10), fill=(255, 72, 60, 255))                  # aim point
    return im.resize((256, 256), Image.LANCZOS)


def nes():
    """The ROM's own target on its sky."""
    im = Image.new("RGBA", (32, 32), (192, 223, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 25, 31, 31), fill=(189, 244, 171, 255))
    d.rectangle((0, 24, 31, 24), fill=(92, 228, 48, 255))
    for x0, x1, y in ((3, 9, 4), (2, 11, 5), (20, 27, 8), (19, 29, 9)):                        # two clouds
        d.rectangle((x0, y, x1, y), fill=(255, 254, 255, 255))
    target = Image.open(ASSETS / "nes_target.png").convert("RGBA")
    im.paste(target, (3, 1), target)
    d.rectangle((0, 0, 31, 31), outline=(0, 0, 0, 255))
    return im.resize((256, 256), Image.NEAREST)


def s32x():
    """The ROM's calibration mark: white box, navy cross, red centre."""
    im = Image.new("RGBA", (32, 32), (0, 0, 0, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 31, 31), outline=(41, 48, 106, 255))
    d.rectangle((1, 1, 30, 30), outline=(255, 242, 123, 255))
    d.rectangle((4, 4, 27, 27), fill=(255, 250, 255, 255))
    d.rectangle((8, 15, 23, 16), fill=(41, 48, 106, 255))
    d.rectangle((15, 8, 16, 23), fill=(41, 48, 106, 255))
    d.rectangle((14, 14, 17, 17), fill=(255, 64, 65, 255))
    return im.resize((256, 256), Image.NEAREST)


def preview(icon, path):
    """The icon at the sizes Windows shows it, on light and dark."""
    sheet = Image.new("RGB", (760, 168), (240, 240, 240))
    ImageDraw.Draw(sheet).rectangle((380, 0, 760, 168), fill=(32, 32, 32))
    for half in (0, 380):
        x = half + 16
        for s in (128, 64, 48, 32, 24, 16):
            small = icon.resize((s, s), Image.LANCZOS)
            sheet.paste(small, (x, 20 + 128 - s), small)
            x += s + 12
    sheet.save(path)


def main():
    SHOTS.mkdir(exist_ok=True)
    POLYMEGA.mkdir(exist_ok=True)
    for icon, ico, png in ((polymega(), POLYMEGA / "polymega.ico", "icon_polymega"),
                           (nes(), ASSETS / "nes.ico", "icon_nes"), (s32x(), ASSETS / "s32x.ico", "icon_s32x")):
        icon.save(ico, sizes=SIZES)
        icon.save(SHOTS / (png + ".png"))
        preview(icon, SHOTS / (png + "_sizes.png"))
        print(ico)
    polymega().save(POLYMEGA / "polymega.png")


if __name__ == "__main__":
    main()
