"""Generate all graphics for the Zapper demo: CHR tiles, nametable, palettes.

Everything is procedural so the art can be tweaked and rebuilt without an
external editor. Outputs (in build/gfx/):
  chr.bin            4 x 8 KiB CHR banks: the same background and common
                     sprites in each, plus one weapon's view-model sprites
  weapons.inc        view-model frame tables and WF_* frame numbers
  weapons.png        every weapon frame as it will appear (for eyeballing art)
  screen.nam         960-byte nametable + 64-byte attribute table
  palette.bin        32 bytes (4 bg + 4 sprite palettes)
  tiles.inc          tile-index constants for the assembler
  preview.png        mock-up of the composed screen (for eyeballing art)

Design rule that matters for the light gun: every colour in the playfield
(rows 0-23) is NES brightness $2x/$3x so the Zapper photodiode sees the beam
wherever the player aims.  Dark colours are confined to the HUD.
"""
import math
from pathlib import Path
from PIL import Image

import weapon_art

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build' / 'gfx'

NES_RGB = [int(h, 16) for h in (
    '666666 002A88 1412A7 3B00A4 5C007E 6E0040 6C0600 561D00 333500 0B4800 005200 004F08 00404D 000000 000000 000000 '
    'ADADAD 155FD9 4240FF 7527FE A01ACC B71E7B B53120 994E00 6B6D00 388700 0C9300 008F32 007C8D 000000 000000 000000 '
    'FFFEFF 64B0FF 9290FF C676FF F36AFF FE6ECC FE8170 EA9E22 BCBE00 88D800 5CE430 45E082 48CDDE 4F4F4F 000000 000000 '
    'FFFEFF C0DFFF D3D2FF E8C8FF FBC2FF FEC4EA FECCC5 F7D8A5 E4E594 CFEF96 BDF4AB B3F3CC B5EBF2 B8B8B8 000000 000000'
).split()]

BACKDROP = 0x30
BG_PALS = [
    [BACKDROP, 0x31, 0x3C, 0x32],   # 0 sky: blue, cyan, lavender
    [BACKDROP, 0x3A, 0x3B, 0x2A],   # 1 land: pale green, mint, green
    [BACKDROP, 0x0F, 0x11, 0x20],   # 2 HUD white text
    [BACKDROP, 0x0F, 0x17, 0x28],   # 3 HUD gold text
]
SPR_PALS = [
    [BACKDROP, 0x16, 0x30, 0x06],   # 0 reticle / red target / shotgun shells
    [BACKDROP, 0x0F, 0x10, 0x17],   # 1 steel next to wood: black, light grey, brown
    [BACKDROP, 0x0F, 0x00, 0x10],   # 2 steel in three shades / bullet holes
    [BACKDROP, 0x27, 0x38, 0x17],   # 3 gold target / wood, brass, skin, flame / bursts
]

PLAY_ROWS = 24          # rows 0-23 are the bright playfield
SKY_ROWS = 18           # rows 0-17 use the sky palette, 18-23 the land palette

BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


# --------------------------------------------------------------- scenery ---
CLOUDS = [  # (x, y of flat base, [(dx, dy, r), ...])
    (52, 38, [(-22, -6, 8), (-10, -11, 11), (4, -14, 13), (18, -9, 10), (28, -5, 7)]),
    (186, 58, [(-18, -6, 7), (-6, -10, 10), (8, -8, 9), (19, -5, 6)]),
    (132, 22, [(-9, -4, 5), (0, -6, 7), (9, -4, 5)]),
    (232, 26, [(-8, -4, 5), (1, -6, 6), (9, -3, 4)]),
]
RIDGE = [(0, 128), (24, 104), (32, 112), (56, 88), (88, 120), (104, 104), (128, 128)]


def sky(x, y):
    row = y // 8
    b = BAYER[y & 3][x & 3]
    if row < 5:
        return 1
    if row < 9:
        return 2 if b < (3, 6, 10, 13)[row - 5] else 1
    if row < 16:
        return 2
    return 0 if b < (5, 11)[row - 16] else 2


def cloud(x, y):
    for cx, base, puffs in CLOUDS:
        if y > base:
            continue
        for dx, dy, r in puffs:
            if (x - cx - dx) ** 2 + (y - base - dy) ** 2 <= r * r:
                under = base - y < 3 or (base - y < 5 and BAYER[y & 3][x & 3] < 8)
                return 2 if under else 0
    return None


def ridge(x):
    x %= 128
    for (x0, y0), (x1, y1) in zip(RIDGE, RIDGE[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0), y1 < y0
    return 128, True


def mountain(x, y):
    top, lit = ridge(x)
    if y < top:
        return None
    b = BAYER[y & 3][x & 3]
    if y >= 136 and b < 11:          # haze swallows the base
        return 0
    if y >= 128 and b < 5:
        return 0
    depth = y - top
    snow = 7 + (2 if (x // 4) & 1 else 0)
    if top < 112 and depth < snow and y < 112:
        return 0 if lit else 2
    return 3 if lit else 1


def land(x, y):
    far = 154 + 6 * math.sin(2 * math.pi * x / 128) + 3 * math.sin(2 * math.pi * x / 64 + 1)
    near = 173 + 7 * math.sin(2 * math.pi * x / 256 + 2) + 3 * math.sin(2 * math.pi * 3 * x / 256)
    b = BAYER[y & 3][x & 3]
    if y >= near:
        d = y - near
        if d < 1.2:
            return 3
        if (x % 16, y % 8) in ((3, 5), (4, 4), (5, 5), (11, 1), (12, 0), (13, 1)) and d > 4:
            return 3
        if y >= 186 and b < 4:
            return 3
        return 1
    if y >= far:
        return 1 if (y - far > 9 and b < 3) else 2
    return 0


def playfield_pixel(x, y):
    if y < SKY_ROWS * 8:
        c = cloud(x, y)
        if c is None:
            c = mountain(x, y)
        return sky(x, y) if c is None else c
    return land(x, y)


# ------------------------------------------------------------------ font ---
FONT = {
    ' ': '00 00 00 00 00 00 00', 'A': '0E 11 11 1F 11 11 11', 'B': '1E 11 11 1E 11 11 1E',
    'C': '0E 11 10 10 10 11 0E', 'D': '1E 11 11 11 11 11 1E', 'E': '1F 10 10 1E 10 10 1F',
    'F': '1F 10 10 1E 10 10 10', 'G': '0E 11 10 17 11 11 0F', 'H': '11 11 11 1F 11 11 11',
    'I': '0E 04 04 04 04 04 0E', 'J': '07 02 02 02 02 12 0C', 'K': '11 12 14 18 14 12 11',
    'L': '10 10 10 10 10 10 1F', 'N': '11 19 15 13 11 11 11', 'O': '0E 11 11 11 11 11 0E',
    'P': '1E 11 11 1E 10 10 10', 'Q': '0E 11 11 11 15 12 0D', 'R': '1E 11 11 1E 14 12 11',
    'S': '0F 10 10 0E 01 01 1E', 'T': '1F 04 04 04 04 04 04', 'U': '11 11 11 11 11 11 0E',
    'V': '11 11 11 11 11 0A 04', 'X': '11 11 0A 04 0A 11 11', 'Y': '11 11 0A 04 04 04 04',
    'Z': '1F 01 02 04 08 10 1F', '0': '0E 11 13 15 19 11 0E', '1': '04 0C 04 04 04 04 0E',
    '2': '0E 11 01 02 04 08 1F', '3': '1F 02 04 02 01 11 0E', '4': '02 06 0A 12 1F 02 02',
    '5': '1F 10 1E 01 01 11 0E', '6': '06 08 10 1E 11 11 0E', '7': '1F 01 02 04 08 08 08',
    '8': '0E 11 11 0E 11 11 0E', '9': '0E 11 11 0F 01 02 0C', '!': '04 04 04 04 04 00 04',
    '+': '00 04 04 1F 04 04 00', '-': '00 00 00 1F 00 00 00', '.': '00 00 00 00 00 0C 0C',
    ':': '00 0C 0C 00 0C 0C 00', '/': '00 01 02 04 08 10 00', '%': '18 19 02 04 08 13 03',
    '<': '02 04 08 10 08 04 02', '>': '08 04 02 01 02 04 08', '=': '00 00 1F 00 1F 00 00',
    '?': '0E 11 01 02 04 00 04', '*': '00 04 15 0E 15 04 00', '#': '0A 0A 1F 0A 1F 0A 0A',
    '(': '02 04 08 08 08 04 02', ')': '08 04 02 02 02 04 08', ',': '00 00 00 00 0C 04 08',
}
WIDE = {  # 7-pixel glyphs that a simple embolden would turn into blobs
    'M': '63 77 7F 6B 63 63 63', 'W': '63 63 63 6B 7F 77 63',
}


def glyph_tile(ch):
    """8x8 tile: colour 3 = bold glyph, 2 = drop shadow, 1 = panel fill."""
    body = [[False] * 8 for _ in range(8)]
    if ch in WIDE:
        for y, row in enumerate(int(v, 16) for v in WIDE[ch].split()):
            for x in range(7):
                body[y][x] = bool(row >> (6 - x) & 1)
    else:
        for y, row in enumerate(int(v, 16) for v in FONT[ch].split()):
            for x in range(5):
                if row >> (4 - x) & 1:
                    body[y][x + 1] = body[y][x + 2] = True
    tile = [[1] * 8 for _ in range(8)]
    for y in range(8):
        for x in range(8):
            if body[y][x]:
                tile[y][x] = 3
            elif x and y and body[y - 1][x - 1]:
                tile[y][x] = 2
    return tile


# --------------------------------------------------------------- sprites ---
# Sprites are 8x16. Symmetric objects store only their left half (16x16
# objects) or top-left quarter (32x32 objects); the engine mirrors the rest.
def half16(fn):
    """16x16 object: left half as one 8x16 sprite (two tiles)."""
    img = [[fn(math.hypot(7.5 - x, 7.5 - y), x, min(y, 15 - y)) for x in range(8)] for y in range(16)]
    return [img[:8], img[8:]]


def quarter32(fn):
    """32x32 object: top-left quarter as two 8x16 sprites (four tiles)."""
    img = [[fn(math.hypot(15.5 - x, 15.5 - y), x, y) for x in range(16)] for y in range(16)]
    tiles = []
    for cx in (0, 8):
        tiles += [[row[cx:cx + 8] for row in img[:8]], [row[cx:cx + 8] for row in img[8:]]]
    return tiles


def small(fn):
    """8x8 object in the top half of an 8x16 sprite."""
    return [[[fn(math.hypot(3.5 - x, 3.5 - y), x, y) for x in range(8)] for y in range(8)], [[0] * 8] * 8]


# Reticles keep their centre clear (or white): anything dark exactly where
# the gun points hides the beam from it and the tracker would lose its lock.
def s_reticle_dot(d, x, y):      # revolver: small ring and a white centre dot
    if 3.4 <= d < 4.6:
        return 1
    return 2 if d < 1.0 else 0


def s_reticle_wide(d, x, y):     # shotgun: wide broken ring
    if 6.3 <= d < 7.7 and not (x == y or abs(x - y) == 1):
        return 1
    return 2 if d < 1.0 else 0


def s_reticle(d, x, y):
    if 5.4 <= d < 6.6:
        return 1
    if (x == 7 and y <= 1) or (y == 7 and x <= 1):          # outer ticks
        return 1
    if (x == 7 and 3 <= y <= 4) or (y == 7 and 3 <= x <= 4):  # inner ticks
        return 3
    return 0


def s_ring(d, x, y):
    return 1 if 6.0 <= d < 7.3 else 0


def s_rawcross(d, x, y):
    return 1 if ((x in (3, 4)) != (y in (3, 4))) and d > 1.5 else 0


# Bullet marks, steel palette (2 = dark grey, 3 = light grey), with no black:
# an emulated gun samples the single pixel it points at, and a black mark
# right under the aim point would make the tracker lose its lock on its own
# bullet hole. Dark grey is still bright enough to be seen.
def dent(radius):
    def fn(d, x, y):
        if d >= radius:
            return 0
        return 3 if d >= radius - 1.0 and x + y > 8 else 2
    return fn


s_hole_large, s_hole, s_hole_small = dent(3.4), dent(2.5), dent(1.6)


def s_spark0(d, x, y):
    return 1 if d < 1.3 else 2 if d < 3.0 and (x in (3, 4) or y in (3, 4)) else 0


def s_spark1(d, x, y):
    diag = abs(3.5 - x) == abs(3.5 - y)
    return 3 if 2.0 <= d < 4.2 and (diag or x in (3, 4) or y in (3, 4)) else 0


def s_bullseye(d, x, y):
    return (3 if d < 2.0 else 1 if d < 5.0 else 2 if d < 8.5 else 1 if d < 12.0
            else 2 if d < 14.6 else 3 if d < 16.0 else 0)


def spoke(x, y, count):
    return int(math.atan2(15.5 - y, 15.5 - x) * count / math.pi + 0.5) & 1


def s_pop0(d, x, y):
    return 2 if d < 5.0 else 1 if d < 9.0 else 3 if d < 10.5 else 0


def s_pop1(d, x, y):
    if d < 4.0:
        return 2 if (x + y) & 1 else 0
    if d < 9.0:
        return 2 if spoke(x, y, 6) else 0
    return (1 if spoke(x, y, 6) else 3) if d < 13.5 else 0


def s_pop2(d, x, y):
    if 10.0 <= d < 16.0 and spoke(x, y, 6):
        return 1 if d < 13.0 else 3
    return 2 if 6.0 <= d < 8.0 and not spoke(x, y, 6) and (x + y) & 1 else 0


# Flying things for the target range, all in the flame palette
# (1 = orange, 2 = pale yellow, 3 = brown).
def full16(img):
    """16x16 object that is not symmetric: left half, then right half (two 8x16 sprites)."""
    tiles = []
    for cx in (0, 8):
        tiles += [[row[cx:cx + 8] for row in img[:8]], [row[cx:cx + 8] for row in img[8:]]]
    return tiles


def duck(wing_up):
    """A bird seen from the side, flying right; the engine mirrors it to fly left."""
    img = [[0] * 16 for _ in range(16)]

    def blob(cx, cy, rx, ry, fill, edge=3):
        for y in range(16):
            for x in range(16):
                v = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if v <= 1:
                    img[y][x] = edge if v > 0.55 else fill(x, y)

    blob(6.5, 9.5, 6.2, 3.2, lambda x, y: 2 if y >= 10 else 1)       # body, pale belly
    for x, y in ((0, 7), (0, 8), (1, 8)):                             # tail
        img[y][x] = 3
    for x, y in ((10, 7), (11, 7), (10, 8), (11, 8)):                 # neck ring
        img[y][x] = 2
    blob(12.0, 5.5, 2.4, 2.4, lambda x, y: 3, edge=3)                 # head
    img[5][12] = 2                                                    # eye
    for x, y in ((14, 6), (15, 6), (14, 5)):                          # bill
        img[y][x] = 1
    rows = range(2, 9) if wing_up else range(10, 16)
    for y in rows:                                                    # wing: a tapering blade
        t = (8 - y) / 6 if wing_up else (y - 10) / 5
        half = 3.2 * (1 - t) + 0.6
        mid = 6.5 - 3.0 * t
        for x in range(16):
            if abs(x - mid) <= half:
                img[y][x] = 3 if abs(x - mid) > half - 1 or t > 0.85 else 1
    return img


def clay(a, b):
    """A clay disc seen nearly edge-on, a x b pixels in half-size."""
    def fn(d, x, y):
        v = ((7.5 - x) / a) ** 2 + ((7.5 - y) / b) ** 2
        if v > 1:
            return 0
        return 3 if v > 0.6 else 2 if abs(7.5 - y) < 1 and b > 2 else 1
    return fn


def s_shard0(d, x, y):
    return 2 if d < 2.5 else 1 if d < 5.5 and spoke16(x, y) else 3 if 5.5 <= d < 6.5 and not spoke16(x, y) else 0


def s_shard1(d, x, y):
    if 4.0 <= d < 8.0 and spoke16(x, y):
        return 1 if d < 6.0 else 3
    return 2 if 2.0 <= d < 3.2 and (x + y) & 1 else 0


def spoke16(x, y):
    return int(math.atan2(7.5 - y, 7.5 - x) * 5 / math.pi + 0.5) & 1


SPRITES = [  # (name, tiles) - TILE_<name> is the OAM tile number of the first sprite
    ('BLANK', small(lambda d, x, y: 0)),
    ('RETICLE', half16(s_reticle_dot) + half16(s_reticle) + half16(s_reticle_wide)),  # one per weapon
    ('RING', half16(s_ring)),
    ('RAWCROSS', small(s_rawcross)),
    ('HOLE', small(s_hole_large) + small(s_hole) + small(s_hole_small)),              # one per weapon
    ('SPARK0', small(s_spark0)),
    ('SPARK1', small(s_spark1)),
    ('BULL', quarter32(s_bullseye)),                                # near: 32 px
    ('BULLM', quarter32(lambda d, x, y: s_bullseye(d * 16 / 12, x, y))),   # middle: 24 px
    ('BULLS', half16(lambda d, x, y: s_bullseye(d * 2, x, y))),     # far: 16 px
    ('POP', quarter32(s_pop0) + quarter32(s_pop1) + quarter32(s_pop2)),  # 3 frames, 4 apart
    ('DUCK', full16(duck(True)) + full16(duck(False))),            # wings up, wings down: 4 apart
    ('CLAY', half16(clay(7.5, 3.4)) + half16(clay(5.0, 2.4)) + half16(clay(3.0, 1.6))),  # near to far
    ('SHARD', half16(s_shard0) + half16(s_shard1)),                 # a duck or a clay breaking up
]


# --------------------------------------------------------------- weapons ---
WEAPON_COLS, WEAPON_ROWS = 6, 4     # view model = 6 x 4 sprites of 8x16


def colour_distance(a, b):
    a, b = NES_RGB[a], NES_RGB[b]
    return sum(((a >> s & 255) - (b >> s & 255)) ** 2 for s in (16, 8, 0))


def quantize(canvas):
    """Cut a 48x48 canvas into 8x16 sprites; each gets the palette that fits it best.

    Returns 24 entries, row by row: None or (two 8x8 tiles, palette number)."""
    cells = []
    for cy in range(WEAPON_ROWS):
        for cx in range(WEAPON_COLS):
            block = [[canvas[cy * 16 + y][cx * 8 + x] for x in range(8)] for y in range(16)]
            if all(c is None for row in block for c in row):
                cells.append(None)
                continue
            best = None
            for n, pal in enumerate(SPR_PALS):
                def nearest(c):
                    return min(range(1, 4), key=lambda i: colour_distance(c, pal[i]))
                mapped = [[0 if c is None else nearest(c) for c in row] for row in block]
                # outlines only need to stay dark, so black counts for little
                error = sum(colour_distance(c, pal[m]) * (0.3 if c == 0x0F else 1)
                            for row, mrow in zip(block, mapped)
                            for c, m in zip(row, mrow) if c is not None)
                if best is None or error < best[0]:
                    best = (error, mapped, n)
            cells.append(((best[1][:8], best[1][8:]), best[2]))
    return cells


def cut(canvas, palette):
    """A flash canvas -> 8x16 sprites (two 8x8 tiles each), column by column within each row."""
    pal = SPR_PALS[palette]
    tiles = []
    for cy in range(len(canvas) // 16):
        for cx in range(len(canvas[0]) // 8):
            block = [[0 if c is None else pal.index(c) for c in row[cx * 8:cx * 8 + 8]]
                     for row in canvas[cy * 16:cy * 16 + 16]]
            tiles += [block[:8], block[8:]]
    return tiles


# ----------------------------------------------------------------- build ---
def encode(tile):
    lo = bytes(sum((tile[y][x] & 1) << (7 - x) for x in range(8)) for y in range(8))
    hi = bytes(sum((tile[y][x] >> 1) << (7 - x) for x in range(8)) for y in range(8))
    return lo + hi


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tiles = [None] * 256
    for ch in list(FONT) + list(WIDE):
        tiles[ord(ch)] = encode(glyph_tile(ch))
    free = [i for i in range(256) if tiles[i] is None]
    lookup = {}

    def alloc(tile):
        data = encode(tile)
        if data not in lookup:
            if not free:
                raise SystemExit('background tile budget exceeded')
            lookup[data] = free.pop(0)
            tiles[lookup[data]] = data
        return lookup[data]

    names = [[0] * 32 for _ in range(30)]
    for ty in range(PLAY_ROWS):
        for tx in range(32):
            names[ty][tx] = alloc([[playfield_pixel(tx * 8 + x, ty * 8 + y) for x in range(8)] for y in range(8)])
    hud_top = alloc([[3] * 8, [2] * 8] + [[1] * 8] * 6)
    for tx in range(32):
        names[PLAY_ROWS][tx] = hud_top
    for ty in range(PLAY_ROWS + 1, 30):
        names[ty] = [0x20] * 32
    scenery = len(lookup)

    def pal_of(ty):
        return 0 if ty < SKY_ROWS else 1 if ty < PLAY_ROWS else 2 if ty < PLAY_ROWS + 2 else 3

    attrs = bytearray(64)
    for ay in range(15):
        for ax in range(16):
            attrs[(ay // 2) * 8 + ax // 2] |= pal_of(ay * 2) << (((ay & 1) * 2 + (ax & 1)) * 2)
    (OUT / 'screen.nam').write_bytes(bytes(t for row in names for t in row) + bytes(attrs))
    bg = b''.join(t or bytes(16) for t in tiles)
    spr = b''.join(encode(t) for _, group in SPRITES for t in group)
    common = len(spr) // 16

    # One CHR bank per weapon: background + common sprites + that weapon's cells.
    weapon_inc = ['; Generated by tools/gen_gfx.py - do not edit.',
                  '; A frame is 24 sprite tiles (6 x 4, row by row, 0 = none) then 24 attributes.']
    records, banks, sheet = [], [], []
    flash_art = []
    for weapon, frames in weapon_art.frames().items():
        # the weapon's own muzzle flashes come first, at the same tile numbers in every bank
        flashes = [weapon_art.flash(weapon, v) for v in range(weapon_art.FLASH_VARIANTS)]
        embers = [weapon_art.ember(weapon, v) for v in range(weapon_art.EMBER_VARIANTS)]
        flash_art.append(flashes + embers)
        cell_ids, chr_data = {}, bytearray(spr)
        for art in flashes + embers:
            chr_data += b''.join(encode(t) for t in cut(art, 3))
        for name, canvas in frames:
            cells = quantize(canvas)
            tile_bytes, attr_bytes = [], []
            for cell in cells:
                if cell is None:
                    tile_bytes.append(0)
                    attr_bytes.append(0)
                    continue
                data = encode(cell[0][0]) + encode(cell[0][1])
                if data not in cell_ids:
                    cell_ids[data] = len(chr_data) // 16
                    chr_data += data
                tile_bytes.append(cell_ids[data] | 1)
                attr_bytes.append(cell[1])
            top_row = sum(1 for cell in cells[:WEAPON_COLS] if cell)
            # The top row shares scanlines with the lowest targets (4 sprites)
            # and the reticle (2).
            if top_row > 2:
                print(f'gfx: WARNING {name}: {top_row} sprites in the top row')
            weapon_inc.append(f'WF_{name:<11}= {len(records)}')
            records.append((tile_bytes, attr_bytes))
            sheet.append((name, cells))
        if len(chr_data) > 4096:
            raise SystemExit(f'{weapon}: sprite tile budget exceeded ({len(chr_data) // 16} tiles)')
        print(f'gfx: {weapon:<8} {len(frames):2} frames, {len(cell_ids):3} sprites, '
              f'{256 - len(chr_data) // 16} sprite tiles free')
        banks.append(bytes(chr_data).ljust(4096, b'\0'))
    banks.append(banks[0])
    (OUT / 'chr.bin').write_bytes(b''.join(bg + bank for bank in banks))
    muzzles = weapon_art.muzzles()
    weapon_inc += ['', '.rodata',
                   '; muzzle position inside the view model: revolver, machine gun, shotgun left, right',
                   'w_muzzle_x: .byte ' + ', '.join(str(x) for x, _ in muzzles),
                   'w_muzzle_y: .byte ' + ', '.join(str(y) for _, y in muzzles),
                   'wf_lo: .lobytes ' + ', '.join(f'wf_{i}' for i in range(len(records))),
                   'wf_hi: .hibytes ' + ', '.join(f'wf_{i}' for i in range(len(records)))]
    for i, (tile_bytes, attr_bytes) in enumerate(records):
        weapon_inc.append(f'wf_{i}: .byte ' + ', '.join(f'${b:02X}' for b in tile_bytes))
        weapon_inc.append('      .byte ' + ', '.join(str(b) for b in attr_bytes))
    (OUT / 'weapons.inc').write_text('\n'.join(weapon_inc) + '\n')
    (OUT / 'palette.bin').write_bytes(bytes(c for p in BG_PALS + SPR_PALS for c in p))
    inc = ['; Generated by tools/gen_gfx.py - do not edit.']
    at = 0
    for name, group in SPRITES:
        inc.append(f'TILE_{name:<9}= ${at | 1:02X}')   # bit 0 selects the sprite pattern table
        at += len(group)
    inc.append(f'WEAPON_CELLS = {WEAPON_COLS * WEAPON_ROWS}')
    inc += [f'TILE_FLASH   = ${at | 1:02X}         ; per-weapon flashes: 12 tiles each, then embers, 4 each',
            f'TILE_EMBER   = ${(at + weapon_art.FLASH_VARIANTS * 12) | 1:02X}',
            f'FLASH_VARIANTS = {weapon_art.FLASH_VARIANTS}', f'EMBER_VARIANTS = {weapon_art.EMBER_VARIANTS}',
            f'FLASH_AT_X   = {weapon_art.FLASH_AT[0]}         ; the muzzle inside a flash sprite group',
            f'FLASH_AT_Y   = {weapon_art.FLASH_AT[1]}']
    inc += [f'HUD_ROW      = {PLAY_ROWS}          ; first nametable row of the HUD',
            f'PLAY_LINES   = {PLAY_ROWS * 8}         ; playfield height in scanlines']
    (OUT / 'tiles.inc').write_text('\n'.join(inc) + '\n')

    # ------------------------------------------------------- preview ---
    img = Image.new('RGB', (256, 240))
    px = img.load()

    def rgb(c):
        v = NES_RGB[c]
        return (v >> 16, v >> 8 & 255, v & 255)

    demo = {25: ' FREE AIM        FIRE SEMI+AUTO', 26: ' SCORE 012300  HIT 012 SHOT 034', 27: ' AIM X128 Y096   TRIG *  LOCK *'}
    for ty in range(30):
        for tx in range(32):
            t = names[ty][tx]
            if ty in demo and tx < len(demo[ty]):
                t = ord(demo[ty][tx])
            data, pal = tiles[t], BG_PALS[pal_of(ty)]
            for y in range(8):
                for x in range(8):
                    v = (data[y] >> (7 - x) & 1) | (data[y + 8] >> (7 - x) & 1) << 1
                    px[tx * 8 + x, ty * 8 + y] = rgb(pal[v])

    def draw_cells(target, cells, ox, oy):
        for n, cell in enumerate(cells):
            if cell is None:
                continue
            (top, bottom), pal = cell
            for y, row in enumerate(top + bottom):
                for x, v in enumerate(row):
                    if v:
                        target[ox + (n % WEAPON_COLS) * 8 + x, oy + (n // WEAPON_COLS) * 16 + y] = rgb(SPR_PALS[pal][v])

    draw_cells(px, sheet[0][1], 204, 128)
    img.resize((768, 720), Image.NEAREST).save(OUT / 'preview.png')

    per_row = 7
    rows = -(-len(sheet) // per_row)
    grid = Image.new('RGB', (per_row * 52 + 4, rows * 68 + 4), rgb(0x3A))
    gpx = grid.load()
    for i, (_, cells) in enumerate(sheet):
        draw_cells(gpx, cells, 4 + (i % per_row) * 52, 4 + (i // per_row) * 68)
    grid.resize((grid.width * 4, grid.height * 4), Image.NEAREST).save(OUT / 'weapons.png')

    count = weapon_art.FLASH_VARIANTS + weapon_art.EMBER_VARIANTS
    strip = Image.new('RGB', (count * 28 + 4, len(flash_art) * 36 + 4), rgb(0x31))
    spx = strip.load()
    for j, arts in enumerate(flash_art):
        for i, art in enumerate(arts):
            for y, row in enumerate(art):
                for x, c in enumerate(row):
                    if c is not None:
                        spx[4 + i * 28 + x, 4 + j * 36 + y] = rgb(c)
    strip.resize((strip.width * 6, strip.height * 6), Image.NEAREST).save(OUT / 'flashes.png')
    fl = Image.new('RGB', (7 * 20 + 4, 24), rgb(0x31))
    fpx = fl.load()
    arts = [duck(True), duck(False)]
    for fn in (clay(7.5, 3.4), clay(5.0, 2.4), clay(3.0, 1.6), s_shard0, s_shard1):
        arts.append([[fn(math.hypot(7.5 - min(x, 15 - x), 7.5 - min(y, 15 - y)), min(x, 15 - x), min(y, 15 - y))
                      for x in range(16)] for y in range(16)])
    for i, art in enumerate(arts):
        for y, row in enumerate(art):
            for x, v in enumerate(row):
                if v:
                    fpx[4 + i * 20 + x, 4 + y] = rgb(SPR_PALS[3][v])
    fl.resize((fl.width * 8, fl.height * 8), Image.NEAREST).save(OUT / 'flyers.png')
    print(f'gfx: {scenery} scenery tiles, {len(free)} background tiles free, {common} common sprite tiles')


if __name__ == '__main__':
    main()
