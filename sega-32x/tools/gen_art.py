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
# The range with every light on. A light gun reads only where the picture is
# bright, and this room is the gun's light: nothing is added to the picture
# while the game is played. So the concrete is pale, every bay has its pair
# of tubes and they all work, and the dirt is carried by colour (rust, sage
# paint, yellow lines, stains a shade or two down) and by thin dark lines
# (joints, cracks, stencils, tape) that a gun's view always reaches past.
# room_check() below measures the result; tools/test_rom.py holds it to it.
TUBES = [  # x, y, z, intensity, colour: a pair of fluorescent tubes on every beam
    (0.0, 2.85, 0.0, 9.0, (1.00, 0.97, 0.88)),      # (over the firing line, behind the eye)
    (0.0, 2.85, 3.0, 9.0, (1.00, 0.97, 0.88)),
    (0.0, 2.85, 6.0, 9.0, (0.97, 1.00, 0.95)),
    (0.0, 2.85, 9.0, 6.5, (1.00, 0.90, 0.72)),      # a tired pair
    (0.0, 2.85, 12.0, 9.0, (1.00, 0.97, 0.88)),
    (0.0, 2.85, 15.0, 9.0, (0.95, 1.00, 0.95)),
    (0.0, 2.85, 18.0, 9.0, (1.00, 0.97, 0.88)),
]
FLOOD = [(0.0, 2.75, 20.6, 13.0, (1.00, 0.95, 0.85))]   # floods the back wall
LAMPS = [                                               # caged wall lamps
    (-4.2, 1.2, 6.0, 1.6, (1.00, 0.62, 0.30)),
    (4.2, 1.2, 12.0, 1.6, (1.00, 0.62, 0.30)),
    (-4.2, 1.2, 18.0, 1.6, (1.00, 0.62, 0.30)),
]
LIGHTS = TUBES + FLOOD + LAMPS
AMBIENT = np.array([0.150, 0.165, 0.175])   # what the room throws back at itself: cooler than the tubes, so shade is not grey
ROOM_HAZE = np.array([0.66, 0.65, 0.58])    # the lit dust in the room's own air
HAZE = ROOM_HAZE                            # what creatures far down the room fade towards (gen_assets.py, lut_haze*)
# The film: a colour of luminance l is first shown with luminance GAIN * l / (l + KNEE), then the tones are spread
# about PIVOT by CONTRAST (with a soft shoulder, so only the tubes and their reflections reach white) and the
# colours deepened by SATURATION. The middle tone sits where the gun needs it; the picture is not pale.
EXPOSURE, KNEE, GAIN = 1.0, 0.48, 1.18
PIVOT, CONTRAST, SATURATION = 0.62, 1.35, 1.15
POOL = 0.20                                 # how much brighter the floor and walls are under each pair of tubes than between


def fixture(x, z):
    """Emission of the ceiling at (x, z): pairs of fluorescent tubes."""
    glow = np.zeros_like(x)
    for lx, ly, lz, power, _ in TUBES:
        tube = (np.abs(np.abs(x - lx) - 0.20) < 0.085) & (np.abs(z - lz) < 0.75)
        glow = np.where(tube, 0.6 + 0.4 * power / 9.0, glow)
    return glow


def room_surface(surface, p, font):
    """Albedo, emission and the surface normal for points p (n, 3)."""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    n = len(x)
    emit = np.zeros(n)
    gloss = np.zeros(n)
    if surface == 'floor':
        tone = 0.62 + 0.16 * (fbm(x * 0.9, z * 0.9, 5, 1) - 0.5) + 0.08 * (fbm(x * 9, z * 9, 3, 2) - 0.5)
        alb = np.stack([tone * 0.95, tone, tone * 1.06], 1)
        oil = smooth(0.58, 0.70, fbm(x * 0.45 + 3, z * 0.3, 4, 3))
        alb = mix(alb, alb * [0.76, 0.74, 0.74], oil * 0.8)
        gloss = oil * 0.5
        rust = smooth(0.62, 0.74, fbm(x * 0.7 - 9, z * 0.5 + 4, 4, 4))
        alb = mix(alb, alb * [0.96, 0.80, 0.66], rust * 0.6)
        crack = np.abs(fbm(x * 0.33, z * 0.33, 5, 5) - 0.5)
        alb = alb * (0.40 + 0.60 * smooth(0.0, 0.006, crack))[:, None]
        joint = np.minimum(np.abs((z + 1.5) % 3.0 - 1.5), np.abs(np.abs(x) - 3.0))
        alb = alb * (0.34 + 0.66 * smooth(0.012, 0.05, joint))[:, None]
        # lane lines and distance marks in tired yellow paint
        paint = (np.abs(np.abs(x) - 1.5) < 0.06) | ((np.abs(x) < 1.5) & (np.abs((z + 2.5) % 5.0 - 2.5) < 0.07) & (z > 4))
        worn = smooth(0.38, 0.62, fbm(x * 6, z * 2.2, 3, 7))
        alb = mix(alb, [0.95, 0.74, 0.16], paint * worn * 0.85)
        # spent brass and grit
        speck = hash2(np.floor(x * 14), np.floor(z * 14), 8)
        alb = mix(alb, [0.95, 0.74, 0.28], (speck > 0.992) * 0.9)
        alb = alb * (1 - 0.28 * (speck < 0.03))[:, None]
        puddle = smooth(0.66, 0.70, fbm(x * 0.6 + 20, z * 0.35 + 8, 3, 9)) * (z > 3)
        alb = mix(alb, alb * [0.74, 0.76, 0.80], puddle * (1 - 0.7 * oil))
        gloss = np.maximum(gloss, puddle)
        normal = (0, 1, 0)
    elif surface == 'ceil':
        tone = 0.67 + 0.12 * (fbm(x * 1.4, z * 1.4, 4, 11) - 0.5)
        alb = np.stack([tone, tone * 0.98, tone * 0.94], 1)
        beam = np.abs((z + 1.5) % 3.0 - 1.5) < 0.22
        alb = alb * np.where(beam, 0.72, 1.0)[:, None]
        stain = smooth(0.55, 0.75, fbm(x * 0.8 + 5, z * 0.5, 4, 12))
        alb = mix(alb, alb * [0.90, 0.80, 0.66], stain * 0.7)
        duct = np.abs(x + 2.9)                                  # a round duct along the room
        on = duct < 0.42
        shade = np.sqrt(np.clip(1 - (duct / 0.42) ** 2, 0, 1))
        band = np.abs(z % 2.0 - 1.0) < 0.05
        metal = (0.44 + 0.30 * shade) * np.where(band, 0.7, 1.0) * (0.85 + 0.3 * fbm(x * 8, z * 3, 3, 13))
        alb = np.where(on[:, None], np.stack([metal, metal * 1.02, metal * 1.06], 1), alb)
        alb = alb * np.where((duct >= 0.42) & (duct < 0.62), 0.84, 1.0)[:, None]
        emit = fixture(x, z)
        normal = (0, -1, 0)
    elif surface in ('left', 'right'):
        side = -1 if surface == 'left' else 1
        seed = 20 if surface == 'left' else 40
        tone = 0.66 + 0.14 * (fbm(z * 1.1, y * 1.1, 5, seed) - 0.5) + 0.07 * (fbm(z * 10, y * 10, 3, seed + 1) - 0.5)
        alb = np.stack([tone * 1.02, tone, tone * 0.93], 1)
        board = np.abs((y - FLOOR) % 0.6 - 0.3)                 # formwork lines and tie holes
        alb = alb * (0.66 + 0.34 * smooth(0.27, 0.295, 0.3 - np.abs(board - 0.3) + 0.27))[:, None]
        alb = alb * (0.64 + 0.36 * smooth(0.0, 0.02, np.abs(board)))[:, None]
        hole = np.hypot((z % 1.2) - 0.6, ((y - FLOOR) % 0.6) - 0.3)
        alb = alb * (0.40 + 0.60 * smooth(0.02, 0.04, hole))[:, None]
        streak = smooth(0.50, 0.80, fbm(z * 5.0, y * 0.22, 4, seed + 2)) * smooth(-1.0, 3.0, y)
        alb = mix(alb, alb * [0.80, 0.76, 0.68], streak)
        # peeling sage paint on the lower part of the wall
        band = y < -0.45
        peel = smooth(0.60, 0.68, fbm(z * 1.6, y * 1.6, 4, seed + 3) + 0.22 * smooth(-0.9, -1.6, y))       # chipped, mostly near the floor
        grime = 0.95 + 0.30 * (fbm(z * 4, y * 4, 3, seed + 4) - 0.5) - 0.06 * smooth(-1.1, -1.6, y)
        paint = np.stack([0.55 * grime, 0.76 * grime, 0.61 * grime], 1)
        alb = np.where(band[:, None], mix(paint, alb * 1.04, peel), alb)
        alb = alb * np.where(np.abs(y + 0.45) < 0.035, 0.45, 1.0)[:, None]
        text = stencil(z - (7.0 if side < 0 else 13.0), 1.25 - y, 'LANE 07' if side < 0 else 'LIVE FIRE', font, 0.075)
        alb = mix(alb, [0.10, 0.09, 0.08], text * smooth(0.25, 0.5, fbm(z * 9, y * 9, 2, seed + 5)) * 0.85)
        # conduit with brackets, the rust it weeps and the shadow it throws
        pipe = np.abs(y - 1.95)
        on = pipe < 0.085
        shade = 0.45 + 0.55 * np.clip((1.95 - y) / 0.085 * -0.6 + 0.5, 0, 1)
        rusty = mix([0.46, 0.45, 0.45], [0.66, 0.34, 0.14], smooth(0.4, 0.7, fbm(z * 3, y * 20, 3, seed + 6))) * shade[:, None]
        bracket = np.abs(z % 2.0 - 1.0) < 0.05
        rusty = rusty * np.where(bracket, 0.6, 1.0)[:, None]
        weep = smooth(0.55, 0.8, fbm(z * 7, 0.0 * y, 3, seed + 7)) * smooth(1.87, 1.2, y) * (y < 1.87) * smooth(0.0, 0.9, 1.87 - y + fbm(z * 7, y, 2, seed + 8))
        alb = mix(alb, alb * [0.86, 0.60, 0.42], np.clip(weep, 0, 1) * 0.8)
        alb = alb * np.where((y < 1.865) & (y > 1.70), 0.78, 1.0)[:, None]
        alb = np.where(on[:, None], rusty, alb)
        # pillars
        pz = (z + 3.0) % 6.0 - 3.0
        pillar = np.abs(pz) < 0.28
        alb = np.where(pillar[:, None], alb * 1.08, alb)
        alb = alb * np.where((pz > 0.28) & (pz < 0.60), 0.80 + 0.20 * (pz - 0.28) / 0.32, 1.0)[:, None]
        alb = alb * np.where(np.abs(np.abs(pz) - 0.28) < 0.02, 0.6, 1.0)[:, None]
        for lx, ly, lz, power, colour in LAMPS:                # caged lamps
            if (lx < 0) == (side < 0):
                d = np.hypot(z - lz, (y - ly) * 1.0)
                cage = (np.abs(z - lz) < 0.11) & (np.abs(y - ly) < 0.17)
                bars = cage & ((np.abs((y - ly) % 0.085 - 0.0425) < 0.012) | (np.abs(z - lz) < 0.012))
                emit = np.where(cage & ~bars, 1.0, emit) + 0.10 * np.exp(-d * 3.5)
                alb = np.where(bars[:, None], [0.05, 0.05, 0.05], alb)
        normal = (-side, 0, 0)
    else:  # back wall: a rusting steel bullet trap set in concrete
        tone = 0.66 + 0.14 * (fbm(x * 1.2, y * 1.2, 5, 60) - 0.5)
        alb = np.stack([tone * 1.02, tone, tone * 0.93], 1)
        streak = smooth(0.5, 0.8, fbm(x * 5.0, y * 0.25, 4, 61))
        alb = mix(alb, alb * [0.80, 0.72, 0.60], streak)
        plate = (np.abs(x) < 3.1) & (y > -1.05) & (y < 2.45)
        steel = 0.58 + 0.14 * (fbm(x * 2.5, y * 2.5, 4, 62) - 0.5)
        rust = smooth(0.40, 0.66, fbm(x * 1.3, y * 0.9, 5, 63) + 0.12 * fbm(x * 12, y * 12, 2, 64))
        metal = mix(np.stack([steel * 0.90, steel, steel * 1.14], 1), [0.62, 0.40, 0.26], rust * 0.8)
        run = smooth(0.55, 0.85, fbm(x * 8.0, y * 0.3, 3, 65))
        metal = mix(metal, metal * [0.90, 0.70, 0.54], run * 0.6)
        sx, sy = (x + 3.1) % 1.55, (y + 1.05) % 1.75
        edge = np.minimum(np.minimum(sx, 1.55 - sx), np.minimum(sy, 1.75 - sy))
        metal = metal * (0.45 + 0.55 * smooth(0.0, 0.025, edge))[:, None]
        rivet = np.hypot((sx % 0.3875) - 0.19, np.minimum(sy, 1.75 - sy) - 0.09)
        metal = metal * (0.60 + 0.40 * smooth(0.02, 0.035, rivet))[:, None]
        metal = metal + (0.25 * smooth(0.02, 0.0, np.hypot((sx % 0.3875) - 0.185, np.minimum(sy, 1.75 - sy) - 0.095)))[:, None]
        cell = hash2(np.floor(x * 5), np.floor(y * 5), 66)       # old strikes
        cxp, cyp = (x * 5) % 1 - 0.5, (y * 5) % 1 - 0.5
        pock = np.hypot(cxp - 0.5 * (hash2(np.floor(x * 5), np.floor(y * 5), 67) - 0.5), cyp - 0.5 * (cell - 0.5)) * (cell < 0.55)
        hit = (cell < 0.55)
        metal = np.where((hit & (pock < 0.10))[:, None], metal * 0.40, metal)
        metal = np.where((hit & (pock >= 0.10) & (pock < 0.15))[:, None], metal * 1.3 + 0.06, metal)
        alb = np.where(plate[:, None], metal, alb)
        frame = (np.abs(x) < 3.25) & (y > -1.2) & (y < 2.6) & ~plate
        alb = np.where(frame[:, None], [0.36, 0.36, 0.39], alb)
        hazard = (y <= -1.2)
        stripe = ((x + y) * 2.2 % 1.0) < 0.5
        chip = smooth(0.35, 0.6, fbm(x * 5, y * 5, 3, 68))
        tape = mix(np.where(stripe[:, None], [1.00, 0.82, 0.16], [0.30, 0.30, 0.32]), [0.70, 0.67, 0.60], (1 - chip) * 0.8)
        alb = np.where(hazard[:, None], tape, alb)
        text = stencil(x + 0.85, 2.92 - y, 'TRAP 07', font, 0.04)
        alb = mix(alb, [0.12, 0.11, 0.10], text * 0.7)
        normal = (0, 0, -1)
    return np.clip(alb, 0, 1.5), emit, gloss, np.array(normal, float)


def light_at(p, normal, ceiling=False):
    """Direct light on points p with the given normal, plus what the room throws back."""
    total = np.zeros((len(p), 3))
    for lx, ly, lz, power, colour in LIGHTS:
        d = np.array([lx, ly, lz]) - p
        dist2 = (d * d).sum(1)
        ln = d / np.sqrt(dist2)[:, None]
        cos = np.clip(ln @ normal, 0, 1)
        if ceiling:
            cos = 0.22 + 0 * cos
            dist2 = dist2 * 0.55 + 6.0          # (and evenly: it is all second-hand light)
        total += np.array(colour) * (power * cos / (dist2 + 1.2))[:, None]
    return total + AMBIENT


def film(colour):
    """Linear light to what is shown: bright all over, as the gun needs, with the colours kept. The curve is
    applied to the luminance and the hue carried along; where a channel would pass full, the others make up the
    light (as glare does)."""
    weights = np.array([0.299, 0.587, 0.114])
    lum = np.maximum((colour * EXPOSURE) @ weights, 1e-6)
    target = GAIN * lum / (lum + KNEE)
    target = PIVOT + (target - PIVOT) * CONTRAST
    over = np.clip(target - 0.80, 0, None)                      # the shoulder: from 0.80 up the rise is halved and halved
    target = np.clip(np.where(target > 0.80, 0.80 + 0.20 * (1 - np.exp(-over / 0.20)), target), 0.0, 1.0)
    c = colour * EXPOSURE * (target / lum)[:, None]
    c = target[:, None] + (c - target[:, None]) * SATURATION
    for _ in range(6):
        c = np.clip(c, 0, 1)
        c = c + np.clip(target - c @ weights, 0, None)[:, None]
    return np.clip(c, 0, 1)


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
        light = light_at(p, normal, surface == 'ceil')
        # corners gather a little dirt and shadow
        gaps = [p[:, 1] - FLOOR, CEIL - p[:, 1], ROOM_W - np.abs(p[:, 0]), BACK - p[:, 2]]
        own = {'floor': 0, 'ceil': 1, 'left': 2, 'right': 2, 'back': 3}[surface]
        near = np.min([g for k, g in enumerate(gaps) if k != own], 0)
        occl = 1 - 0.26 * np.exp(-near / 0.30)
        if surface != 'ceil':                                   # pools of light under the tubes, gloom between the beams
            light = light * (1 + POOL * np.cos(p[:, 2] * (2 * np.pi / 3.0)))[:, None]
        if surface == 'floor':                                  # the walls light the floor at their feet
            light = light * (1 + 0.30 * smooth(1.2, 4.0, np.abs(p[:, 0])))[:, None]
        if surface == 'back':                                   # ... the far wall beside the plate
            light = light * (1 + 0.45 * smooth(2.4, 4.2, np.abs(p[:, 0])))[:, None]
        if surface in ('left', 'right'):                        # ... and the floor lights the foot of the walls
            light = light * (1 + 0.22 * smooth(-0.3, -1.6, p[:, 1]))[:, None]
        if surface == 'ceil':                                   # ... and the ceiling above them
            light = light * (1 + 0.35 * smooth(1.0, 4.0, np.abs(p[:, 0])))[:, None]
        colour = alb * light * occl[:, None]
        if surface == 'floor':                                  # wet patches mirror the tubes
            r = d[sel] * [1, -1, 1]
            hit = p + r * ((CEIL - FLOOR) / r[:, 1])[:, None]
            colour += (gloss * fixture(hit[:, 0], hit[:, 2]) * (hit[:, 2] < BACK) * 0.9)[:, None] * [1.0, 0.97, 0.9]
        colour = film(colour)
        colour += emit[:, None] * np.array([1.0, 0.96, 0.84]) if surface == 'ceil' else emit[:, None] * np.array([1.0, 0.60, 0.25])
        fog = 1 - np.exp(-p[:, 2] / 38.0)
        out[sel] = mix(colour, ROOM_HAZE, fog * 0.38)
    out = np.clip(out, 0, 1).reshape(high, scale, wide, scale, 3).mean((1, 3))
    return np.clip(out, 0, 1)


def view_mean(values, radius=8):
    """The mean of `values` (h, w) over a gun's round view of `radius` pixels, centred on every pixel whose view
    lies wholly inside the picture: (h - 2 * radius, w - 2 * radius)."""
    yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    disc = (yy * yy + xx * xx <= radius * radius).astype(np.float64)
    h, w = values.shape
    size = (h + 2 * radius, w + 2 * radius)
    out = np.fft.irfft2(np.fft.rfft2(values, size) * np.fft.rfft2(disc, size), size)
    return out[2 * radius:h, 2 * radius:w] / disc.sum()
