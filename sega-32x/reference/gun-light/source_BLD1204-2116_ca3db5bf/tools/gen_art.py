"""Pre-rendered art for the 32X demo, authored as code: shared helpers
(noise, palette matching with ordered dither) and the room picture.

The room is ray-traced here with the game's own camera (focal length 256
pixels, centre 160,104, eye at the origin looking down +z), so the picture
lines up exactly with the 3D things the game draws over it: creatures, chunks,
blood stains and bullet holes.
"""
import numpy as np

W, H = 320, 224
MARGIN_X, MARGIN_Y = 32, 16     # the room picture reaches this far past the screen, for the edge look
CX, CY, FOCAL = 160.0, 104.0, 256.0
ROOM_W, FLOOR, CEIL, BACK = 4.5, -1.6, 3.0, 22.0     # as in src/game/game.h


# ----------------------------------------------------------------- noise --
def hash2(i, j, seed=0.0):
    return np.modf(np.sin(i * 127.1 + j * 311.7 + seed * 74.7) * 43758.5453)[0] % 1.0


def vnoise(x, y, seed=0.0):
    """Smooth value noise, 0..1."""
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = hash2(xi, yi, seed), hash2(xi + 1, yi, seed)
    c, d = hash2(xi, yi + 1, seed), hash2(xi + 1, yi + 1, seed)
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy


def fbm(x, y, octaves=4, seed=0.0):
    total, amp, norm = 0.0, 0.5, 0.0
    for o in range(octaves):
        total = total + vnoise(x, y, seed + o * 13.0) * amp
        norm += amp
        x, y, amp = x * 2.03, y * 2.03, amp * 0.5
    return total / norm


def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = np.asarray(t)[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


# --------------------------------------------------------------- palette --
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16 - 0.47


def quantize(rgb, pal, x0=0, y0=0, first=1, dither=0.055):
    """rgb: (h, w, 3) floats 0..1 -> palette indices, ordered dither. Entries
    below `first` are never used (0 is transparent in sprites)."""
    h, w, _ = rgb.shape
    ys, xs = np.mgrid[y0:y0 + h, x0:x0 + w]
    src = np.clip(rgb + (BAYER[ys & 3, xs & 3] * dither)[..., None], 0, 1).reshape(-1, 3).astype(np.float32)
    weight = np.array([0.55, 1.0, 0.35], np.float32)
    table = (pal[first:] * weight).astype(np.float32)
    out = np.empty(len(src), np.uint8)
    for at in range(0, len(src), 8192):
        d = ((src[at:at + 8192, None, :] * weight - table[None]) ** 2).sum(2)
        out[at:at + 8192] = d.argmin(1) + first
    return out.reshape(h, w)


def stencil(u, v, text, font, size):
    """1 where (u,v), in units from the text's top-left, falls on a stencilled
    letter; u right, v down; each letter is 6*size wide and 8*size high."""
    cell = np.floor(u / (6 * size)).astype(int)
    col = np.floor(u / size).astype(int) - cell * 6
    row = np.floor(v / size).astype(int)
    inside = (cell >= 0) & (cell < len(text)) & (col >= 0) & (col < 5) & (row >= 0) & (row < 7)
    rows = [(font.get(ch) or '00000 ' * 7).split() for ch in text]
    glyphs = np.array([[[bit == '1' for bit in row] for row in glyph] for glyph in rows])
    return inside & glyphs[np.clip(cell, 0, len(text) - 1), np.clip(row, 0, 6), np.clip(col, 0, 4)]


# ------------------------------------------------------------------ room --
LIGHTS = [  # x, y, z, intensity, colour
    (0.0, 2.85, 3.0, 9.0, (1.00, 0.97, 0.88)),
    (0.0, 2.85, 9.0, 3.0, (1.00, 0.90, 0.72)),      # a tired tube
    (0.0, 2.85, 15.0, 9.0, (0.95, 1.00, 0.95)),
    (0.0, 2.75, 20.6, 13.0, (1.00, 0.95, 0.85)),    # floods the back wall
    (-4.2, 1.2, 6.0, 1.6, (1.00, 0.62, 0.30)),      # caged wall lamps
    (4.2, 1.2, 12.0, 1.6, (1.00, 0.62, 0.30)),
    (-4.2, 1.2, 18.0, 1.6, (1.00, 0.62, 0.30)),
]
HAZE = np.array([0.34, 0.31, 0.26])


def fixture(x, z):
    """Emission of the ceiling at (x, z): pairs of fluorescent tubes."""
    glow = np.zeros_like(x)
    for lx, ly, lz, power, _ in LIGHTS[:3]:
        tube = (np.abs(np.abs(x - lx) - 0.20) < 0.085) & (np.abs(z - lz) < 0.75)
        glow = np.where(tube, power / 9.0, glow)
    return glow


def room_surface(surface, p, font):
    """Albedo, emission and the surface normal for points p (n, 3)."""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    n = len(x)
    emit = np.zeros(n)
    gloss = np.zeros(n)
    if surface == 'floor':
        tone = 0.36 + 0.20 * (fbm(x * 0.9, z * 0.9, 5, 1) - 0.5) + 0.10 * (fbm(x * 9, z * 9, 3, 2) - 0.5)
        alb = np.stack([tone * 1.05, tone, tone * 0.92], 1)
        oil = smooth(0.58, 0.70, fbm(x * 0.45 + 3, z * 0.3, 4, 3))
        alb = mix(alb, alb * [0.42, 0.40, 0.38], oil * 0.8)
        gloss = oil * 0.5
        rust = smooth(0.62, 0.74, fbm(x * 0.7 - 9, z * 0.5 + 4, 4, 4))
        alb = mix(alb, alb * [1.25, 0.72, 0.42], rust * 0.7)
        crack = np.abs(fbm(x * 0.33, z * 0.33, 5, 5) - 0.5)
        alb = alb * (0.40 + 0.60 * smooth(0.0, 0.006, crack))[:, None]
        joint = np.minimum(np.abs((z + 1.5) % 3.0 - 1.5), np.abs(np.abs(x) - 3.0))
        alb = alb * (0.30 + 0.70 * smooth(0.012, 0.05, joint))[:, None]
        # lane lines and distance marks in tired yellow paint
        paint = (np.abs(np.abs(x) - 1.5) < 0.06) | ((np.abs(x) < 1.5) & (np.abs((z + 2.5) % 5.0 - 2.5) < 0.07) & (z > 4))
        worn = smooth(0.38, 0.62, fbm(x * 6, z * 2.2, 3, 7))
        alb = mix(alb, [0.62, 0.50, 0.12], paint * worn * 0.85)
        # spent brass and grit
        speck = hash2(np.floor(x * 14), np.floor(z * 14), 8)
        alb = mix(alb, [0.75, 0.58, 0.22], (speck > 0.992) * 0.9)
        alb = alb * (1 - 0.5 * (speck < 0.03))[:, None]
        puddle = smooth(0.66, 0.70, fbm(x * 0.6 + 20, z * 0.35 + 8, 3, 9)) * (z > 3)
        alb = mix(alb, alb * 0.45, puddle)
        gloss = np.maximum(gloss, puddle)
        normal = (0, 1, 0)
    elif surface == 'ceil':
        tone = 0.24 + 0.12 * (fbm(x * 1.4, z * 1.4, 4, 11) - 0.5)
        alb = np.stack([tone, tone * 0.98, tone * 0.94], 1)
        beam = np.abs((z + 1.5) % 3.0 - 1.5) < 0.22
        alb = alb * np.where(beam, 0.55, 1.0)[:, None]
        stain = smooth(0.55, 0.75, fbm(x * 0.8 + 5, z * 0.5, 4, 12))
        alb = mix(alb, alb * [0.9, 0.6, 0.4], stain * 0.8)
        duct = np.abs(x + 2.9)                                  # a round duct along the room
        on = duct < 0.42
        shade = np.sqrt(np.clip(1 - (duct / 0.42) ** 2, 0, 1))
        band = np.abs(z % 2.0 - 1.0) < 0.05
        metal = (0.20 + 0.34 * shade) * np.where(band, 0.6, 1.0) * (0.8 + 0.4 * fbm(x * 8, z * 3, 3, 13))
        alb = np.where(on[:, None], np.stack([metal, metal * 1.02, metal * 1.05], 1), alb)
        alb = alb * np.where((duct >= 0.42) & (duct < 0.62), 0.55, 1.0)[:, None]
        emit = fixture(x, z)
        housing = (np.abs(x) < 0.42) & (np.abs((z + 3.0) % 6.0 - 3.0) < 0.85) & (emit == 0) & (z < 18)
        alb = np.where(housing[:, None], [0.30, 0.31, 0.30], alb)
        normal = (0, -1, 0)
    elif surface in ('left', 'right'):
        side = -1 if surface == 'left' else 1
        seed = 20 if surface == 'left' else 40
        tone = 0.40 + 0.16 * (fbm(z * 1.1, y * 1.1, 5, seed) - 0.5) + 0.08 * (fbm(z * 10, y * 10, 3, seed + 1) - 0.5)
        alb = np.stack([tone * 1.06, tone, tone * 0.90], 1)
        board = np.abs((y - FLOOR) % 0.6 - 0.3)                 # formwork lines and tie holes
        alb = alb * (0.62 + 0.38 * smooth(0.27, 0.295, 0.3 - np.abs(board - 0.3) + 0.27))[:, None]
        alb = alb * (0.6 + 0.4 * smooth(0.0, 0.02, np.abs(board)))[:, None]
        hole = np.hypot((z % 1.2) - 0.6, ((y - FLOOR) % 0.6) - 0.3)
        alb = alb * (0.35 + 0.65 * smooth(0.02, 0.04, hole))[:, None]
        streak = smooth(0.50, 0.80, fbm(z * 5.0, y * 0.22, 4, seed + 2)) * smooth(-1.0, 3.0, y)
        alb = mix(alb, alb * [0.50, 0.46, 0.40], streak)
        # peeling olive paint on the lower part of the wall
        band = y < -0.45
        peel = smooth(0.42, 0.52, fbm(z * 1.6, y * 1.6, 4, seed + 3) + 0.25 * smooth(-0.9, -1.6, y))
        grime = 0.75 + 0.5 * (fbm(z * 4, y * 4, 3, seed + 4) - 0.5)
        paint = np.stack([0.16 * grime, 0.24 * grime, 0.17 * grime], 1)
        alb = np.where(band[:, None], mix(paint, alb * 0.9, peel), alb)
        alb = alb * np.where(np.abs(y + 0.45) < 0.035, 0.35, 1.0)[:, None]
        text = stencil(z - (7.0 if side < 0 else 13.0), 1.25 - y, 'LANE 07' if side < 0 else 'LIVE FIRE', font, 0.075)
        alb = mix(alb, [0.10, 0.09, 0.08], text * smooth(0.25, 0.5, fbm(z * 9, y * 9, 2, seed + 5)) * 0.85)
        # conduit with brackets, the rust it weeps and the shadow it throws
        pipe = np.abs(y - 1.95)
        on = pipe < 0.085
        shade = 0.25 + 0.75 * np.clip((1.95 - y) / 0.085 * -0.6 + 0.5, 0, 1)
        rusty = mix([0.26, 0.25, 0.25], [0.42, 0.20, 0.08], smooth(0.4, 0.7, fbm(z * 3, y * 20, 3, seed + 6))) * shade[:, None]
        bracket = np.abs(z % 2.0 - 1.0) < 0.05
        rusty = rusty * np.where(bracket, 0.5, 1.0)[:, None]
        weep = smooth(0.55, 0.8, fbm(z * 7, 0.0 * y, 3, seed + 7)) * smooth(1.87, 1.2, y) * (y < 1.87) * smooth(0.0, 0.9, 1.87 - y + fbm(z * 7, y, 2, seed + 8))
        alb = mix(alb, alb * [1.05, 0.55, 0.28], np.clip(weep, 0, 1) * 0.85)
        alb = alb * np.where((y < 1.865) & (y > 1.70), 0.6, 1.0)[:, None]
        alb = np.where(on[:, None], rusty, alb)
        # pillars
        pz = (z + 3.0) % 6.0 - 3.0
        pillar = np.abs(pz) < 0.28
        alb = np.where(pillar[:, None], alb * 1.12, alb)
        alb = alb * np.where((pz > 0.28) & (pz < 0.75), 0.45 + 0.55 * (pz - 0.28) / 0.47, 1.0)[:, None]
        alb = alb * np.where(np.abs(np.abs(pz) - 0.28) < 0.02, 0.5, 1.0)[:, None]
        for lx, ly, lz, power, colour in LIGHTS[4:]:           # caged lamps
            if (lx < 0) == (side < 0):
                d = np.hypot(z - lz, (y - ly) * 1.0)
                cage = (np.abs(z - lz) < 0.11) & (np.abs(y - ly) < 0.17)
                bars = cage & ((np.abs((y - ly) % 0.085 - 0.0425) < 0.012) | (np.abs(z - lz) < 0.012))
                emit = np.where(cage & ~bars, 1.0, emit) + 0.35 * np.exp(-d * 3.5)
                alb = np.where(bars[:, None], [0.05, 0.05, 0.05], alb)
        normal = (-side, 0, 0)
    else:  # back wall: a rusting steel bullet trap set in concrete
        tone = 0.42 + 0.16 * (fbm(x * 1.2, y * 1.2, 5, 60) - 0.5)
        alb = np.stack([tone * 1.03, tone, tone * 0.93], 1)
        streak = smooth(0.5, 0.8, fbm(x * 5.0, y * 0.25, 4, 61))
        alb = mix(alb, alb * [0.5, 0.45, 0.4], streak)
        plate = (np.abs(x) < 3.1) & (y > -1.05) & (y < 2.45)
        steel = 0.30 + 0.16 * (fbm(x * 2.5, y * 2.5, 4, 62) - 0.5)
        rust = smooth(0.40, 0.66, fbm(x * 1.3, y * 0.9, 5, 63) + 0.12 * fbm(x * 12, y * 12, 2, 64))
        metal = mix(np.stack([steel * 0.95, steel, steel * 1.08], 1), [0.50, 0.24, 0.09], rust * 0.85)
        run = smooth(0.55, 0.85, fbm(x * 8.0, y * 0.3, 3, 65))
        metal = mix(metal, metal * [0.9, 0.55, 0.35], run * 0.6)
        sx, sy = (x + 3.1) % 1.55, (y + 1.05) % 1.75
        edge = np.minimum(np.minimum(sx, 1.55 - sx), np.minimum(sy, 1.75 - sy))
        metal = metal * (0.40 + 0.60 * smooth(0.0, 0.025, edge))[:, None]
        rivet = np.hypot((sx % 0.3875) - 0.19, np.minimum(sy, 1.75 - sy) - 0.09)
        metal = metal * (0.55 + 0.45 * smooth(0.02, 0.035, rivet))[:, None]
        metal = metal + (0.25 * smooth(0.02, 0.0, np.hypot((sx % 0.3875) - 0.185, np.minimum(sy, 1.75 - sy) - 0.095)))[:, None]
        cell = hash2(np.floor(x * 5), np.floor(y * 5), 66)       # old strikes
        cxp, cyp = (x * 5) % 1 - 0.5, (y * 5) % 1 - 0.5
        pock = np.hypot(cxp - 0.5 * (hash2(np.floor(x * 5), np.floor(y * 5), 67) - 0.5), cyp - 0.5 * (cell - 0.5)) * (cell < 0.55)
        hit = (cell < 0.55)
        metal = np.where((hit & (pock < 0.10))[:, None], metal * 0.35, metal)
        metal = np.where((hit & (pock >= 0.10) & (pock < 0.15))[:, None], metal * 1.5 + 0.06, metal)
        alb = np.where(plate[:, None], metal, alb)
        frame = (np.abs(x) < 3.25) & (y > -1.2) & (y < 2.6) & ~plate
        alb = np.where(frame[:, None], [0.13, 0.12, 0.12], alb)
        hazard = (y <= -1.2)
        stripe = ((x + y) * 2.2 % 1.0) < 0.5
        chip = smooth(0.35, 0.6, fbm(x * 5, y * 5, 3, 68))
        tape = mix(np.where(stripe[:, None], [0.70, 0.55, 0.08], [0.07, 0.07, 0.07]), [0.33, 0.31, 0.28], (1 - chip) * 0.8)
        alb = np.where(hazard[:, None], tape, alb)
        text = stencil(x + 0.85, 2.92 - y, 'TRAP 07', font, 0.04)
        alb = mix(alb, [0.75, 0.70, 0.55], text * 0.7)
        normal = (0, 0, -1)
    return np.clip(alb, 0, 1.5), emit, gloss, np.array(normal, float)


def light_at(p, normal, ceiling=False):
    """Direct light on points p with the given normal, plus a little bounce."""
    total = np.zeros((len(p), 3))
    for lx, ly, lz, power, colour in LIGHTS:
        d = np.array([lx, ly, lz]) - p
        dist2 = (d * d).sum(1)
        ln = d / np.sqrt(dist2)[:, None]
        cos = np.clip(ln @ normal, 0, 1)
        if ceiling:
            cos = 0.22 + 0 * cos
        total += np.array(colour) * (power * cos / (dist2 + 1.2))[:, None]
    return total


def render_room(font, scale=3):
    """The room as float RGB, supersampled scale x scale: the screen plus a
    margin all round."""
    high, wide = H + 2 * MARGIN_Y, W + 2 * MARGIN_X
    ys, xs = np.mgrid[0:high * scale, 0:wide * scale]
    sx, sy = (xs + 0.5) / scale - MARGIN_X, (ys + 0.5) / scale - MARGIN_Y
    d = np.stack([(sx - CX) / FOCAL, -(sy - CY) / FOCAL, np.ones_like(sx)], -1).reshape(-1, 3)
    with np.errstate(divide='ignore', invalid='ignore'):
        t = {'floor': FLOOR / d[:, 1], 'ceil': CEIL / d[:, 1], 'left': -ROOM_W / d[:, 0], 'right': ROOM_W / d[:, 0], 'back': BACK / d[:, 2]}
    stack = np.stack([np.where(v > 0, v, np.inf) for v in t.values()], 1)
    which = stack.argmin(1)
    dist = stack.min(1)
    out = np.zeros((len(d), 3))
    for index, surface in enumerate(t):
        sel = which == index
        if not sel.any():
            continue
        p = d[sel] * dist[sel][:, None]
        alb, emit, gloss, normal = room_surface(surface, p, font)
        light = light_at(p, normal, surface == 'ceil') + [0.062, 0.060, 0.060]
        # corners gather dirt and shadow
        gaps = [p[:, 1] - FLOOR, CEIL - p[:, 1], ROOM_W - np.abs(p[:, 0]), BACK - p[:, 2]]
        own = {'floor': 0, 'ceil': 1, 'left': 2, 'right': 2, 'back': 3}[surface]
        near = np.min([g for k, g in enumerate(gaps) if k != own], 0)
        occl = 1 - 0.62 * np.exp(-near / 0.45)
        colour = alb * light * occl[:, None]
        if surface == 'floor':                                  # wet patches mirror the tubes
            r = d[sel] * [1, -1, 1]
            hit = p + r * ((CEIL - FLOOR) / r[:, 1])[:, None]
            colour += (gloss * fixture(hit[:, 0], hit[:, 2]) * (hit[:, 2] < BACK) * 0.55)[:, None] * [1.0, 0.97, 0.9]
        colour = colour * 1.35
        colour = colour / (1 + colour) * 1.75
        colour += emit[:, None] * np.array([1.0, 0.96, 0.84]) if surface == 'ceil' else emit[:, None] * np.array([1.0, 0.60, 0.25])
        fog = 1 - np.exp(-p[:, 2] / 38.0)
        out[sel] = mix(colour, HAZE, fog * 0.75)
    out = np.clip(out, 0, 1).reshape(high, scale, wide, scale, 3).mean((1, 3))
    # the tubes bloom a little in the dusty air
    return np.clip(out, 0, 1)
