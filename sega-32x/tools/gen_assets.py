"""Generate every asset of the 32X demo. Nothing is loaded from disk; all art
and audio is authored as code, here and in gen_art.py / gen_sprites.py.

Output, in build/gen/:
  assets.h   palettes, font, sine table, the 3D chunk models, look-up tables,
             sound effects, and the offsets of everything in data.bin
  data.bin   read in place from the cartridge: the ray-traced room, the
             weapon and muzzle-flash sprites, the creature pictures, the tune
  sound_preview.wav   the tune and every effect, to listen to

Units: models are written in metres (x right, y up, z away from the viewer)
and stored as 1/1024 m. Colours are "ramps" of 16 shades; pictures are matched
to the whole 256-colour palette with an ordered dither.
"""
from pathlib import Path
import hashlib
import math
import pickle
import random
import struct
import sys

# ---------------------------------------------------------------- palette --
RAMPS = {  # name: (index, dark rgb, light rgb); shades 13-15 run on towards white
    'WALL':   (1,  (0.045, 0.040, 0.035), (0.80, 0.75, 0.66)),   # warm concrete
    'FLOOR':  (2,  (0.030, 0.032, 0.036), (0.62, 0.63, 0.64)),   # cold concrete, steel plate
    'RUST':   (3,  (0.070, 0.025, 0.010), (0.82, 0.46, 0.20)),
    'RED':    (4,  (0.090, 0.012, 0.016), (0.78, 0.20, 0.17)),   # raw hide
    'GOLD':   (5,  (0.110, 0.065, 0.000), (1.00, 0.84, 0.28)),
    'FLESH':  (6,  (0.130, 0.055, 0.060), (0.92, 0.64, 0.58)),
    'BLOOD':  (7,  (0.060, 0.000, 0.000), (0.70, 0.035, 0.025)),
    'STEEL':  (8,  (0.025, 0.035, 0.055), (0.74, 0.80, 0.90)),   # blued and bare steel
    'WOOD':   (9,  (0.060, 0.026, 0.010), (0.76, 0.47, 0.24)),
    'BRASS':  (10, (0.090, 0.060, 0.010), (1.00, 0.82, 0.38)),
    'BONE':   (11, (0.110, 0.100, 0.075), (0.98, 0.94, 0.80)),
    'GREEN':  (12, (0.020, 0.050, 0.030), (0.48, 0.74, 0.46)),   # old paint, bile
    'IRON':   (13, (0.018, 0.018, 0.022), (0.46, 0.47, 0.50)),
    'SHELL':  (14, (0.090, 0.012, 0.010), (0.95, 0.26, 0.16)),
    'GREY':   (15, (0.000, 0.000, 0.000), (0.86, 0.86, 0.84)),   # neutral, up to the glare of the lamps
}
FIXED = [  # index 0-15
    (0, 0, 0), (1, 1, 1), (0.05, 0.07, 0.25), (0.6, 0.6, 0.6),
    (1, 0.95, 0.3), (1, 0.6, 0.1), (1, 0.1, 0.1), (1, 0.45, 0.8),
    (0.2, 0.75, 1), (0.2, 0.9, 0.3), (1, 1, 0.75), (0.02, 0.02, 0.025),
    (0.75, 0.05, 0.05), (0.9, 0.9, 0.95), (0.4, 0.4, 0.45), (1, 0.8, 0.2),
]


# The gun light's three tables (middle, ring, rim), each (floor, power): a colour of luminance y is shown with
# luminance floor + (1 - floor) * y ** power, its hue kept as far as the palette can. Every pixel of the middle
# is then at least `floor` of full white, which is what a gun needs, and what was brighter stays brighter.
LIGHT_LIFT = ((0.62, 0.5), (0.42, 0.6), (0.24, 0.75))
# The fainter strengths (lightgun.h, LG_LIGHT_STEPS), faintest first: each ring's floor only. These lift what is
# darker than the floor up to it and leave what is brighter alone, so the patch reads as the picture with its
# shadows opened, not as a pale disc laid over it.
LIGHT_GLOW = ((0.48, 0.34, 0.20), (0.58, 0.40, 0.22))


# Creatures far down the room fade towards the lit dust in its air (gen_art.ROOM_HAZE): (colour kept, haze added)
# beyond 9 m and beyond 15 m. They lose contrast with distance and do not darken.
HAZE_MIX = ((0.84, 0.16), (0.68, 0.32))


def palette_rgb():
    """The 256 colours as floats, exactly as the 15-bit words will show them."""
    out = []
    for w in palette():
        out.append(((w & 31) / 31, (w >> 5 & 31) / 31, (w >> 10 & 31) / 31))
    return out


def palette(lift=1.0):
    """lift < 1 brightens (a gamma): the gun-safe palettes."""
    def word(rgb):
        rgb = [max(0.0, c) ** lift for c in rgb]
        r, g, b = (min(31, max(0, int(round(c * 31)))) for c in rgb)
        return (b << 10) | (g << 5) | r
    pal = [word(c) for c in FIXED] + [0] * 240
    for index, dark, light in RAMPS.values():
        for shade in range(16):
            if shade <= 12:
                t = (shade / 12) ** 1.25
                rgb = [d + (l - d) * t for d, l in zip(dark, light)]
            else:  # highlight: towards white
                t = (shade - 12) / 5
                rgb = [l + (1 - l) * t for l in light]
            pal[index * 16 + shade] = word(rgb)
    return pal


# ------------------------------------------------------------------- font --
FONT = {
    'A': '01110 10001 10001 11111 10001 10001 10001', 'B': '11110 10001 10001 11110 10001 10001 11110',
    'C': '01111 10000 10000 10000 10000 10000 01111', 'D': '11110 10001 10001 10001 10001 10001 11110',
    'E': '11111 10000 10000 11110 10000 10000 11111', 'F': '11111 10000 10000 11110 10000 10000 10000',
    'G': '01111 10000 10000 10011 10001 10001 01111', 'H': '10001 10001 10001 11111 10001 10001 10001',
    'I': '01110 00100 00100 00100 00100 00100 01110', 'J': '00111 00001 00001 00001 00001 10001 01110',
    'K': '10001 10010 10100 11000 10100 10010 10001', 'L': '10000 10000 10000 10000 10000 10000 11111',
    'M': '10001 11011 10101 10101 10001 10001 10001', 'N': '10001 11001 10101 10011 10001 10001 10001',
    'O': '01110 10001 10001 10001 10001 10001 01110', 'P': '11110 10001 10001 11110 10000 10000 10000',
    'Q': '01110 10001 10001 10001 10101 10010 01101', 'R': '11110 10001 10001 11110 10100 10010 10001',
    'S': '01111 10000 10000 01110 00001 00001 11110', 'T': '11111 00100 00100 00100 00100 00100 00100',
    'U': '10001 10001 10001 10001 10001 10001 01110', 'V': '10001 10001 10001 10001 10001 01010 00100',
    'W': '10001 10001 10001 10101 10101 11011 10001', 'X': '10001 10001 01010 00100 01010 10001 10001',
    'Y': '10001 10001 01010 00100 00100 00100 00100', 'Z': '11111 00001 00010 00100 01000 10000 11111',
    '0': '01110 10001 10011 10101 11001 10001 01110', '1': '00100 01100 00100 00100 00100 00100 01110',
    '2': '01110 10001 00001 00110 01000 10000 11111', '3': '11110 00001 00001 01110 00001 00001 11110',
    '4': '00010 00110 01010 10010 11111 00010 00010', '5': '11111 10000 11110 00001 00001 10001 01110',
    '6': '01110 10000 10000 11110 10001 10001 01110', '7': '11111 00001 00010 00100 01000 01000 01000',
    '8': '01110 10001 10001 01110 10001 10001 01110', '9': '01110 10001 10001 01111 00001 00001 01110',
    '-': '00000 00000 00000 11111 00000 00000 00000', '+': '00000 00100 00100 11111 00100 00100 00000',
    '.': '00000 00000 00000 00000 00000 01100 01100', ',': '00000 00000 00000 00000 00100 00100 01000',
    ':': '00000 01100 01100 00000 01100 01100 00000', '/': '00001 00001 00010 00100 01000 10000 10000',
    '=': '00000 00000 11111 00000 11111 00000 00000', '!': '00100 00100 00100 00100 00100 00000 00100',
    '*': '00000 10101 01110 11111 01110 10101 00000', '<': '00010 00100 01000 10000 01000 00100 00010',
    '>': '01000 00100 00010 00001 00010 00100 01000', '%': '11001 11001 00010 00100 01000 10011 10011',
}


def font_rows():
    rows = []
    for code in range(128):
        glyph = FONT.get(chr(code))
        rows.append([int(r, 2) for r in glyph.split()] if glyph else [0] * 7)
    return rows


# ----------------------------------------------------------------- models --
TWO_SIDED = 1


class Mesh:
    """Convex pieces in painter's order (far first). Faces are wound so that
    the stored normal points out of the piece."""

    def __init__(self):
        self.verts = []
        self.faces = []  # (indices, ramp, bias, flags)

    def _index(self, p):
        key = tuple(int(round(c * 1024)) for c in p)
        if key not in self.verts:
            self.verts.append(key)
        return self.verts.index(key)

    def piece(self, points, faces, ramp, bias=0, flags=0):
        """faces: lists of indices into points, any winding; bias/ramp may be
        per-face lists."""
        cx = [sum(p[i] for p in points) / len(points) for i in range(3)]
        for number, face in enumerate(faces):
            pts = [points[i] for i in face]
            n = normal(pts)
            mid = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
            if sum((mid[i] - cx[i]) * n[i] for i in range(3)) < 0:
                face = face[::-1]
            r = ramp[number] if isinstance(ramp, list) else ramp
            b = bias[number] if isinstance(bias, list) else bias
            self.faces.append(([self._index(points[i]) for i in face], r, b, flags))

    def flat(self, points, ramp, bias=0, flags=TWO_SIDED):
        self.faces.append(([self._index(p) for p in points], ramp, bias, flags))

    def box(self, centre, size, ramp, bias=0):
        cx, cy, cz = centre
        hx, hy, hz = (s / 2 for s in size)
        pts = [(cx + sx * hx, cy + sy * hy, cz + sz * hz)
               for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)]
        self.piece(pts, [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]], ramp, bias)

    def prism(self, centre_xy, z0, z1, radius, sides, ramp, bias=0, r1=None, stripe=0, phase=0.5):
        """Prism along z; r1 gives a taper; stripe alternates facet shades."""
        cx, cy = centre_xy
        r1 = radius if r1 is None else r1
        ring = lambda z, r: [(cx + r * math.cos((k + phase) * math.tau / sides),
                              cy + r * math.sin((k + phase) * math.tau / sides), z) for k in range(sides)]
        pts = ring(z0, radius) + ring(z1, r1)
        faces = [[k, (k + 1) % sides, sides + (k + 1) % sides, sides + k] for k in range(sides)]
        biases = [bias + (stripe if k % 2 else 0) for k in range(sides)]
        for cap in (list(range(sides)), list(range(sides, 2 * sides))):
            # caps as fans of quads/tris keep every face at 4 vertices or fewer
            for k in range(1, sides - 1, 2):
                faces.append([cap[0], cap[k], cap[k + 1]] + ([cap[k + 2]] if k + 2 < sides else []))
                biases.append(bias - 1)
        self.piece(pts, faces, ramp, biases)

    def emit(self, name, shift=0):
        assert len(self.verts) <= 255 and len(self.faces) <= 255, name
        out = [f'static const int16_t {name}_v[][3] = {{']
        out += ['  ' + ','.join('{%d,%d,%d}' % v for v in self.verts[i:i + 6]) + ',' for i in range(0, len(self.verts), 6)]
        out += ['};', f'static const Face {name}_f[] = {{']
        for idx, ramp, bias, flags in self.faces:
            pts = [[c / 1024 for c in self.verts[i]] for i in idx]
            n = normal(pts)
            ids = idx + [0] * (4 - len(idx))
            out.append('  {%d,%d,%d,%d,{%d,%d,%d,%d},%d,%d,%d,0},' % (
                len(idx), RAMPS[ramp][0], bias + shift, flags, *ids, *(int(round(c * 127)) for c in n)))
        out += ['};', f'static const Mesh {name} = {{ {name}_v, {name}_f, {len(self.verts)}, {len(self.faces)} }};', '']
        return out


def normal(pts):
    a, b, c = pts[0], pts[1], pts[2]
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    length = math.sqrt(sum(c * c for c in n)) or 1
    return [c / length for c in n]


def models():
    meshes = {}

    # The chunks a creature bursts into. (The creatures themselves and the
    # weapons are pre-rendered pictures: see gen_sprites.py.)
    rng = random.Random(7)
    for n, (ramp_a, ramp_b, size) in enumerate([('RED', 'FLESH', 0.16), ('FLESH', 'BLOOD', 0.12), ('RED', 'BLOOD', 0.20)]):
        m = Mesh()
        ring = [(size * (0.7 + 0.5 * rng.random()) * math.cos(k * math.tau / 4), size * 0.3 * (rng.random() - 0.5),
                 size * (0.7 + 0.5 * rng.random()) * math.sin(k * math.tau / 4)) for k in range(4)]
        pts = [(0, size * 0.7, 0)] + ring + [(0, -size * 0.6, 0)]
        faces = [[0, 1 + k, 1 + (k + 1) % 4] for k in range(4)] + [[5, 1 + k, 1 + (k + 1) % 4] for k in range(4)]
        m.piece(pts, faces, [ramp_a, ramp_b] * 4, [0, 1, -1, 0, -1, 0, 1, -1])
        meshes[f'mesh_gib{n}'] = m
    m = Mesh()  # eyeball
    r = 0.13
    pts = [(0, r, 0), (r, 0, 0), (0, 0, r), (-r, 0, 0), (0, 0, -r), (0, -r, 0)]
    faces = [[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [5, 1, 2], [5, 2, 3], [5, 3, 4], [5, 4, 1]]
    m.piece(pts, faces, ['BONE', 'BONE', 'GREEN', 'GREEN', 'BONE', 'BONE', 'GREEN', 'BLOOD'], [2, 1, 0, 1, 0, -1, -1, 0])
    meshes['mesh_gib_eye'] = m
    m = Mesh()  # horn
    base = [(-0.07, 0, -0.06), (0.07, 0, -0.06), (0, 0, 0.08)]
    m.piece(base + [(0.05, 0.36, 0)], [[0, 1, 3], [1, 2, 3], [2, 0, 3], [0, 1, 2]], ['BONE', 'BONE', 'BONE', 'BLOOD'], [1, 0, -1, 0])
    meshes['mesh_gib_horn'] = m

    out = []
    for name, mesh in meshes.items():
        out += mesh.emit(name)
    return out


# ------------------------------------------------------------------ sound --
# Synthesised the way a Mega Drive would: two-operator FM voices, a stepped
# noise source like the PSG's, hard clipping, 8 bits at 11 kHz through the
# 32X's PWM. Nothing is sampled from anywhere.
RATE = 11025
SFX_NAMES = ['MG', 'REVOLVER', 'SHOTGUN', 'SPLAT', 'SQUEAL', 'CLICK', 'CLUNK', 'BLIP', 'CHIME', 'TINK', 'THUD',
             'OPEN', 'EJECT', 'INSERT', 'BELT', 'CLOSE', 'HIT', 'PING', 'SWITCH', 'EMPTY']


def synth():
    """-> ({effect name: float samples}, music loop as float samples)."""
    import numpy as np
    rng = np.random.default_rng(1996)

    def clock(seconds):
        return np.arange(int(seconds * RATE)) / RATE

    def fm(t, carrier, ratio, index, feedback=0.0):
        """One modulator into one carrier; carrier and index may be arrays."""
        phase = 2 * np.pi * np.cumsum(np.broadcast_to(carrier, t.shape)) / RATE
        mod = np.sin(phase * ratio)
        if feedback:
            mod = np.sin(phase * ratio + feedback * mod)
        return np.sin(phase + index * mod)

    def psg_noise(t, rate):
        """Noise held for RATE/rate samples at a time: the PSG's hiss."""
        hold = max(1, int(RATE / rate))
        return np.repeat(rng.uniform(-1, 1, len(t) // hold + 1), hold)[:len(t)]

    def crush(x, drive=1.0):
        return np.clip(x * drive, -1, 1)

    def shot(seconds, decay, thump, hiss, crack, drive):
        t = clock(seconds)
        boom = np.sin(2 * np.pi * np.cumsum(thump * (0.35 + 0.65 * np.exp(-t * 18))) / RATE) * np.exp(-t * decay * 0.7)
        blast = psg_noise(t, hiss) * np.exp(-t * decay)
        snap = fm(t, crack, 1.41, 9 * np.exp(-t * 60)) * np.exp(-t * 45)
        return crush(0.9 * boom + 0.8 * blast + 0.5 * snap, drive)

    t = clock(0.30)
    splat = crush(psg_noise(t, 1900) * (1 - t / 0.30) ** 2 * (0.6 + 0.4 * np.sin(t * 150)) + 0.5 * fm(t, 70 + 40 * np.sin(t * 60), 0.5, 4) * np.exp(-t * 14), 1.6)
    t = clock(0.42)
    squeal = fm(t, 880 * np.exp(-t * 2.6) * (1 + 0.06 * np.sin(t * 190)), 2.01, 3.5 + 2 * np.sin(t * 37), 1.2) * (1 - t / 0.42) * 0.7
    t = clock(0.035)
    click = fm(t, 1500, 3.3, 3) * (1 - t / 0.035) * 0.8
    t = clock(0.18)
    clunk = crush(fm(t, 190, 2.7, 5 * np.exp(-t * 50)) * np.exp(-t * 45)
                  + np.where(t > 0.09, fm(t, 330, 1.9, 4) * np.exp(-(t - 0.09) * 60), 0) * 0.8 + 0.2 * psg_noise(t, 3000) * np.exp(-t * 70), 1.3)
    t = clock(0.07)
    blip = fm(t, 740, 2.0, 2.2) * (1 - t / 0.07) * 0.55
    t = clock(0.42)
    chime = (fm(t, 988, 3.5, 2.5 * np.exp(-t * 6)) + np.where(t > 0.09, fm(t, 1480, 3.5, 2.5), 0)) * np.exp(-t * 7) * 0.42
    t = clock(0.08)
    tink = fm(t, 2600, 2.76, 2) * np.exp(-t * 55) * 0.5
    t = clock(0.14)
    thud = crush((psg_noise(t, 900) * 0.6 + np.sin(2 * np.pi * 75 * t)) * (1 - t / 0.14) ** 2, 1.4)
    def ticks(seconds, times, pitch, ratio, gain=1.0):
        """Several short metallic taps: (time, relative pitch, level) each."""
        t = clock(seconds)
        out = np.zeros(len(t))
        for at, rel, level in times:
            u = np.clip(t - at, 0, None)
            out += np.where(t >= at, fm(u, pitch * rel, ratio, 4 * np.exp(-u * 90)) * np.exp(-u * 70) * level, 0)
        return crush(out * gain, 1.4)

    latch = ticks(0.14, [(0.0, 1.0, 0.7), (0.055, 1.5, 1.0)], 900, 3.73)                      # a catch thumbed open
    eject = ticks(0.34, [(0.02 * k + 0.01 * rng.random(), 1 + 0.5 * rng.random(), 1.0 - 0.1 * k) for k in range(7)], 2300, 2.76, 0.8)
    t = clock(0.10)
    insert = crush(fm(t, 240 * np.exp(-t * 9), 1.0, 2.5) * np.exp(-t * 38) * 0.9
                   + np.where(t > 0.055, fm(t - 0.055, 1300, 3.3, 3) * np.exp(-(t - 0.055) * 110), 0), 1.3)   # a round pushed home
    belt = ticks(0.36, [(0.03 * k, 0.8 + 0.4 * rng.random(), 0.5 + 0.5 * rng.random()) for k in range(11)], 1500, 4.07, 0.9) \
        + 0.12 * psg_noise(clock(0.36), 5000) * np.exp(-clock(0.36) * 8)
    t = clock(0.22)
    close = crush(fm(t, 130, 2.7, 6 * np.exp(-t * 40)) * np.exp(-t * 30) + 0.9 * fm(t, 620, 3.4, 4 * np.exp(-t * 70)) * np.exp(-t * 60)
                  + 0.3 * psg_noise(t, 2500) * np.exp(-t * 50), 1.9)                               # the action slammed shut
    t = clock(0.13)
    hit = crush(psg_noise(t, 1400) * np.exp(-t * 34) + 0.9 * fm(t, 150 * np.exp(-t * 14), 0.5, 3) * np.exp(-t * 26), 1.8)   # a round going into meat
    t = clock(0.26)
    ping = fm(t, 1900 * (1 + 0.25 * np.exp(-t * 22)), 3.01, 3 * np.exp(-t * 10)) * np.exp(-t * 15) * 0.6     # and off something hard
    t = clock(0.20)
    switch = crush(0.35 * psg_noise(t, 2600) * np.sin(np.pi * np.clip(t / 0.11, 0, 1)) ** 2
                   + np.where(t > 0.11, fm(t - 0.11, 420, 2.9, 5 * np.exp(-(t - 0.11) * 60)) * np.exp(-(t - 0.11) * 50), 0), 1.4)
    empty = ticks(0.07, [(0.0, 1.0, 0.8), (0.03, 0.7, 0.5)], 1700, 3.3)
    effects = {
        'MG':       shot(0.15, 34, 150, 5500, 700, 2.6),
        'REVOLVER': shot(0.40, 12, 105, 3800, 520, 3.0),
        'SHOTGUN':  shot(0.70, 6.5, 72, 2400, 300, 3.6),
        'SPLAT': splat, 'SQUEAL': squeal, 'CLICK': click, 'CLUNK': clunk, 'BLIP': blip, 'CHIME': chime, 'TINK': tink, 'THUD': thud,
        'OPEN': latch, 'EJECT': eject, 'INSERT': insert, 'BELT': belt, 'CLOSE': close, 'HIT': hit, 'PING': ping,
        'SWITCH': switch, 'EMPTY': empty,
    }

    # ---- music: four bars at 104 beats a minute, sixteenth-note steps ----
    step = int(RATE * 60 / 104 / 4)
    steps = 64
    song = np.zeros(step * steps + RATE)

    def put(at, samples, gain):
        start = at * step
        song[start:start + len(samples)] += samples * gain

    def note(semitone):
        return 41.2 * 2 ** (semitone / 12)        # from the low E

    def bass(semitone, length):
        t = clock(length * step / RATE * 0.95)
        return crush(fm(t, note(semitone), 1.0, 2.2 + 3.5 * np.exp(-t * 16), 0.9) * np.minimum(1, (t[-1] - t) * 40) * np.exp(-t * 2.5), 1.5)

    def stab(semitones, length):
        t = clock(length * step / RATE)
        return sum(fm(t, note(n + 24) * (1 + 0.002 * k), 2.0, 2.8 * np.exp(-t * 5), 0.6) for k, n in enumerate(semitones)) * np.exp(-t * 4) / len(semitones)

    t = clock(0.16)
    kick = crush(np.sin(2 * np.pi * np.cumsum(150 * np.exp(-t * 28) + 42) / RATE) * np.exp(-t * 16), 1.8)
    t = clock(0.13)
    snare = crush(psg_noise(t, 4200) * np.exp(-t * 26) + 0.5 * fm(t, 185, 1.6, 3) * np.exp(-t * 34), 1.5)
    t = clock(0.03)
    hat = psg_noise(t, 5500) * np.exp(-t * 120)
    line = [0, None, 0, None, None, 0, None, 3, 0, None, 0, None, None, 5, 3, None,
            0, None, 0, None, None, 0, None, 7, 6, None, 5, None, 3, None, 1, None]
    for bar in range(2):
        for i, n in enumerate(line):
            if n is not None:
                put(bar * 32 + i, bass(n + (0 if bar == 0 or i < 24 else -2) + 12, 2 if line[(i + 1) % 32] is None else 1), 0.62)
        for beat in range(8):
            put(bar * 32 + beat * 4, kick, 0.85)
            if beat % 2:
                put(bar * 32 + beat * 4, snare, 0.6)
            put(bar * 32 + beat * 4 + 2, hat, 0.22)
            if beat % 4 == 3:
                put(bar * 32 + beat * 4 + 3, kick, 0.6)
        put(bar * 32 + 0, stab((0, 7, 15), 6), 0.26)
        put(bar * 32 + 14, stab((0, 6, 13) if bar else (0, 7, 12), 6), 0.24)
        put(bar * 32 + 22, stab((1, 8, 13), 8), 0.22)
    loop = song[:step * steps].copy()
    loop[:RATE] += song[step * steps:]               # tails wrap into the start
    return effects, crush(loop, 1.1)


def to_bytes(samples, level=120):
    peak = max(1e-9, float(abs(samples).max()))
    return bytes(int(round(v)) & 255 for v in (samples / peak * level).clip(-127, 127))


def sounds():
    effects, _ = synth()
    out, names = [], []
    for name, samples in effects.items():
        data = [b - 256 if b > 127 else b for b in to_bytes(samples)]
        out.append(f'static const int8_t sfx_{name.lower()}[] = {{')
        out += ['  ' + ','.join(map(str, data[i:i + 24])) + ',' for i in range(0, len(data), 24)]
        out.append('};')
        names.append(name)
    out.append('static const struct { const int8_t *data; unsigned length; } sfx_table[SFX_COUNT] = {')
    out += [f'  {{ sfx_{n.lower()}, sizeof sfx_{n.lower()} }},' for n in names]
    out.append('};')
    assert names == SFX_NAMES
    return out


# ------------------------------------------------- pre-rendered pictures --
DATA_BASE = 0x20000     # ROM offset of the data block (the SH-2 reads it at 0x02000000 + this)


def render_all(cache_file):
    """Every ray-traced picture, as float images. Slow (about a minute on
    eight cores), so the result is cached until one of the art sources changes."""
    import numpy as np
    import gen_art
    import gen_sprites
    tools = Path(__file__).resolve().parent
    key = hashlib.sha256(b''.join((tools / n).read_bytes() for n in ('gen_art.py', 'gen_sprites.py', 'sdf.py'))).hexdigest()
    if cache_file.exists():
        with open(cache_file, 'rb') as f:
            cached = pickle.load(f)
        if cached.get('key') == key:
            return cached
    print('rendering the room, weapons and creatures (cached afterwards)...', flush=True)
    weapon_jobs = [(w, frame[0]) for w, frames in gen_sprites.FRAMES.items() for frame in frames]
    creature_jobs = [(gold, n) for gold in (0, 1) for n in range(len(gen_sprites.CREATURE_FRAMES))]
    main = sys.modules.get('__main__')
    if getattr(main, '__file__', None):
        import multiprocessing
        with multiprocessing.Pool(min(12, multiprocessing.cpu_count())) as pool:
            weapons = pool.map_async(gen_sprites.weapon_frame, weapon_jobs, chunksize=1)
            creatures = pool.map_async(gen_sprites.creature_frame, creature_jobs, chunksize=1)
            weapons, creatures = weapons.get(), creatures.get()
    else:
        weapons = [gen_sprites.weapon_frame(j) for j in weapon_jobs]
        creatures = [gen_sprites.creature_frame(j) for j in creature_jobs]
    out = {'key': key, 'room': gen_art.render_room(FONT, 3), 'weapons': weapons, 'creatures': creatures,
           'flashes': {(w, v): gen_sprites.flash(w, v) for w in gen_sprites.FRAMES for v in range(gen_sprites.FLASH_BURSTS + 1)}}
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_file, 'wb') as f:
        pickle.dump(out, f)
    return out


def pictures(build):
    """-> (data block bytes, header lines)."""
    import numpy as np
    import gen_art
    import gen_sprites
    import sdf
    art = render_all(build / 'gen/art.cache')
    pal = np.array(palette_rgb())
    blob = bytearray()
    out = ['', f'#define DATA_BASE {DATA_BASE:#x}', '#define ROM_DATA(offset) ((const uint8_t *)(0x02000000 + DATA_BASE + (offset)))']

    def add(data):
        blob.extend(bytes(-len(blob) & 3))
        at = len(blob)
        blob.extend(data)
        return at

    room = gen_art.quantize(art['room'], pal, first=16)
    out.append(f'#define DATA_ROOM {add(room.tobytes())}')
    # The room is the gun's light. Two flat greys for the calibration screen to show a gun, which then says
    # whether it read them: the room as a gun with a narrow view (8 pixels) mostly finds it (the median of the
    # view's mean), and its dimmest stretch (the 2nd centile).
    grey = (pal * [0.30, 0.59, 0.11]).sum(1)
    views = gen_art.view_mean(grey[room], 8)
    for name, level in (('USUAL', float(np.median(views))), ('DIM', float(np.percentile(views, 2)))):
        score = np.abs(grey - level) * 10 + (pal.max(1) - pal.min(1))
        score[:16] = 99
        out.append(f'#define ROOM_TEST_{name} {int(score.argmin())}   /* luminance {grey[int(score.argmin())]:.2f} of white; the room: {level:.2f} */')
    out.append(f'#define ROOM_MARGIN_X {gen_art.MARGIN_X}\n#define ROOM_MARGIN_Y {gen_art.MARGIN_Y}')

    def sprite(rgb, mask, x0, y0, points):
        index = gen_art.quantize(rgb, pal, x0, y0, first=16)
        points = (list(points) + list(points))[:2]
        head = struct.pack('>hhHH4h', x0, y0, mask.shape[1], mask.shape[0], *[int(round(c)) for p in points for c in p])
        return add(head + sdf.rle(index, mask))

    out.append('enum {')
    table = []
    for weapon, frames in gen_sprites.FRAMES.items():
        for name, *_ in frames:
            _, _, rgb, mask, (x0, y0), points = next(w for w in art['weapons'] if w[0] == weapon and w[1] == name)
            # keep only what can ever be shown: 32 pixels of spill right and below
            rgb, mask = rgb[:256 - y0, :352 - x0], mask[:256 - y0, :352 - x0]
            table.append(sprite(rgb, mask, x0, y0, points))
            out.append(f'  SPR_{weapon.upper()}_{name.upper()},')
    for (weapon, variant), (rgb, mask) in art['flashes'].items():
        h, w = mask.shape
        table.append(sprite(rgb, mask, -(w // 2), -(h // 2), [(0, 0)]))
        out.append(f'  SPR_FLASH_{weapon.upper()}_{variant},')
    # the guns turned towards each point of a grid of aim positions (gen_aim.py), row by row
    import gen_aim
    aimed = {(f[0], f[1], f[2], f[3]): f for f in gen_aim.render_all(build / 'gen/aim.cache')['frames']}
    for weapon, names in gen_aim.POSES.items():
        for name in names:
            out.append(f'  SPR_AIM_{weapon.upper()}_{name.upper()},')
            out.append(f'  SPR_AIM_{weapon.upper()}_{name.upper()}_LAST = SPR_AIM_{weapon.upper()}_{name.upper()} + {len(gen_aim.ROWS) * len(gen_aim.COLS) - 1},')
            for row in range(len(gen_aim.ROWS)):
                for col in range(len(gen_aim.COLS)):
                    _, _, _, _, rgb, mask, (x0, y0), points = aimed[weapon, name, col, row]
                    rgb, mask = rgb[:256 - y0, :352 - x0], mask[:256 - y0, :352 - x0]
                    table.append(sprite(rgb, mask, x0, y0, points))
    grid = [f'#define AIM_COLS {len(gen_aim.COLS)}', f'#define AIM_ROWS {len(gen_aim.ROWS)}', f'#define AIM_X0 {gen_aim.COLS[0]}',
            f'#define AIM_DX {gen_aim.COLS[1] - gen_aim.COLS[0]}', f'#define AIM_Y0 {gen_aim.ROWS[0]}', f'#define AIM_DY {gen_aim.ROWS[1] - gen_aim.ROWS[0]}']
    out += ['  SPR_COUNT', '};'] + grid + [f'#define FLASH_BURSTS {gen_sprites.FLASH_BURSTS}   /* then one ember picture, per weapon */', '#ifdef ASSETS_SPRITES', 'static const uint32_t sprite_data[SPR_COUNT] = {',
            '  ' + ','.join(map(str, table)), '};']

    # creatures: a table of each row's opaque extent, then raw pixels (0 = clear), at three sizes, for the scaling blitter
    x0, y0, x1, y1 = gen_sprites.CREATURE_BOX
    frames = len(gen_sprites.CREATURE_FRAMES)
    out += [f'#define CREATURE_FRAMES {frames}', f'#define CREATURE_W {x1 - x0}', f'#define CREATURE_H {y1 - y0}',
            f'#define CREATURE_CX {int(gen_art.CX) - x0}', f'#define CREATURE_CY {int(gen_art.CY) - y0}',
            f'#define CREATURE_PPM {int(round(gen_art.FOCAL / gen_sprites.CREATURE_Z * 256))}   /* pixels per metre * 256 at full size */',
            'static const uint32_t creature_data[2][CREATURE_FRAMES][3] = {']
    for gold in (0, 1):
        row = []
        for n in range(frames):
            _, _, rgb, mask = next(c for c in art['creatures'] if c[0] == gold and c[1] == n)
            sizes = []
            for mip in range(3):
                k = 1 << mip
                h, w = mask.shape[0] // k, mask.shape[1] // k
                cover = mask[:h * k, :w * k].reshape(h, k, w, k).mean((1, 3))
                colour = (rgb[:h * k, :w * k] * mask[:h * k, :w * k, None]).reshape(h, k, w, k, 3).sum((1, 3)) / np.maximum(cover * k * k, 1e-6)[..., None]
                index = gen_art.quantize(colour, pal, first=16)
                index[cover < 0.5] = 0
                # in front of the pixels: each row's first opaque column and the one after its last
                spans = bytearray()
                for line in index:
                    solid = np.nonzero(line)[0]
                    spans += bytes([int(solid[0]), int(solid[-1]) + 1] if len(solid) else [0, 0])
                sizes.append(add(bytes(spans) + index.tobytes()))
            row.append('{' + ','.join(map(str, sizes)) + '}')
        out.append('  {' + ','.join(row) + '},')
    out += ['};', '#endif']

    # look-up tables that repaint what is already on the screen
    lum = (pal * [0.30, 0.59, 0.11]).sum(1)
    weight = np.array([0.55, 1.0, 0.35])

    def nearest(colours):
        return [int((((pal[16:] - c) * weight) ** 2).sum(1).argmin()) + 16 for c in colours]

    def lit(floor, power):
        """As under a strong lamp: brighter, not greyer. See LIGHT_LIFT. power None: only what is darker than
        the floor is lifted (a smooth maximum of the two). See LIGHT_GLOW."""
        target = floor + (1 - floor) * lum ** power if power else (lum ** 4 + floor ** 4) ** 0.25
        c = pal * (target / np.maximum(lum, 0.02))[:, None]
        for _ in range(8):                  # where a channel is already full, the others make up the light
            c = np.clip(c, 0, 1)
            c = c + np.clip(target - (c * [0.30, 0.59, 0.11]).sum(1), 0, None)[:, None]
        c = np.clip(c, 0, 1)
        bright = np.nonzero(lum[16:] >= floor - 0.02)[0] + 16      # only colours a gun can see
        return [int(bright[(((pal[bright] - x) * weight) ** 2).sum(1).argmin()]) for x in c]

    blood = RAMPS['BLOOD'][0] * 16
    luts = {
        'lut_blood': [blood + int(min(13, round(3.0 + l ** 0.7 * 10))) for l in lum],          # wet, the surface shows through
        'lut_blood_deep': [blood + int(min(9, round(1.5 + l ** 0.7 * 6))) for l in lum],       # pooled
        'lut_chip': nearest(np.clip(pal * 0.5 + np.array([0.42, 0.40, 0.36]), 0, 1)),          # fresh broken concrete
        'lut_flash': nearest(np.clip(pal * 0.5 + np.array([0.60, 0.52, 0.40]), 0, 1)),         # a creature being hit
        'lut_haze1': nearest(pal * HAZE_MIX[0][0] + gen_art.HAZE * HAZE_MIX[0][1]),            # things far down the room
        'lut_haze2': nearest(pal * HAZE_MIX[1][0] + gen_art.HAZE * HAZE_MIX[1][1]),
        'lut_shadow': nearest(pal * [0.70, 0.72, 0.76]),                                        # the floor under a creature
        'lut_shadow_faint': nearest(pal * [0.84, 0.85, 0.88]),
        # the gun light (lightgun.h): what the patch under a light gun is repainted with. The middle is lifted
        # further than the brightest whole-picture palette, since it is only a patch; two softer rings round it.
        'lut_light_core': lit(*LIGHT_LIFT[0]),
        'lut_light_mid': lit(*LIGHT_LIFT[1]),
        'lut_light_rim': lit(*LIGHT_LIFT[2]),
        'lut_light0_core': lit(LIGHT_GLOW[0][0], None), 'lut_light0_mid': lit(LIGHT_GLOW[0][1], None), 'lut_light0_rim': lit(LIGHT_GLOW[0][2], None),
        'lut_light1_core': lit(LIGHT_GLOW[1][0], None), 'lut_light1_mid': lit(LIGHT_GLOW[1][1], None), 'lut_light1_rim': lit(LIGHT_GLOW[1][2], None),
    }
    music = to_bytes(synth()[1], 100)
    out += [f'#define DATA_MUSIC {add(music)}', f'#define MUSIC_LENGTH {len(music)}']
    out.append('#ifdef ASSETS_LUTS')
    for name, values in luts.items():
        out.append(f'static const uint8_t {name}[256] = {{' + ','.join(map(str, values)) + '};')
    # One flat colour for each strength of the gun light, as dim as the dimmest thing its middle can show:
    # the calibration screen shows a gun these to find the faintest strength it can read.
    test = []
    for floor in (LIGHT_GLOW[0][0], LIGHT_GLOW[1][0], LIGHT_LIFT[0][0]):
        want = floor - 0.02
        spread = pal.max(1) - pal.min(1)                         # (grey for choice: no hue to flatter the sensor)
        score = np.abs(lum - want) * 10 + spread
        score[:16] = 99
        test.append(int(score.argmin()))
    out.append('static const uint8_t lut_light_test[3] = {' + ','.join(map(str, test)) + '};')
    out.append('#endif')
    return bytes(blob), out


def generate(path):
    out = ['/* Generated by tools/gen_assets.py - do not edit. */', '#ifndef ASSETS_H', '#define ASSETS_H',
           '#include <stdint.h>', '#include "render.h"', '']
    out += [f'#define RAMP_{name} {index}' for name, (index, _, _) in RAMPS.items()]
    blob, picture_lines = pictures(path.parents[1])
    out += picture_lines
    out += [f'#define SFX_RATE {RATE}', 'enum { ' + ', '.join(f'SFX_{n}' for n in SFX_NAMES) + ', SFX_COUNT };', '', '#ifdef ASSETS_PALETTE', '/* [0] as drawn; [1]-[4] lifted more and more for a gun that cannot see the dark; [5] all white, to find a blind gun */', '#define BRIGHT_LEVELS 5', '#define PALETTE_WHITE 5', 'static const uint16_t asset_palette[6][256] = {']
    for lift in (1.0, 0.78, 0.60, 0.45, 0.33, None):
        pal = palette(lift) if lift else [0x7fff] * 256
        out += ['  {'] + ['  ' + ','.join('0x%04x' % c for c in pal[i:i + 8]) + ',' for i in range(0, 256, 8)] + ['  },']
    out += ['};', '#endif', '', '#ifdef ASSETS_FONT', 'static const uint8_t asset_font[128][7] = {']
    out += ['  {' + ','.join(map(str, row)) + '},' for row in font_rows()]
    out += ['};', '#endif', '', '#ifdef ASSETS_SINE', 'static const int16_t asset_sine[1024] = {']
    sine = [int(round(math.sin(i * math.tau / 1024) * 16384)) for i in range(1024)]
    out += ['  ' + ','.join(map(str, sine[i:i + 16])) + ',' for i in range(0, 1024, 16)]
    out += ['};', '#endif', '', '#ifdef ASSETS_MODELS'] + models() + ['#endif', '', '#ifdef ASSETS_SOUND'] + sounds() + ['#endif', '', '#endif']
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(out) + '\n')
    (path.parent / 'data.bin').write_bytes(blob)
    # the same sounds as a file to listen to: the tune, then each effect
    import wave
    import numpy as np
    effects, loop = synth()
    gap = np.zeros(RATE // 3)
    track = np.concatenate([loop * 0.6, gap] + [part for e in effects.values() for part in (e, gap)])
    with wave.open(str(path.parent / 'sound_preview.wav'), 'wb') as f:
        f.setnchannels(1); f.setsampwidth(1); f.setframerate(RATE)
        f.writeframes(bytes(int(v * 110 + 128) & 255 for v in track.clip(-1, 1)))


if __name__ == '__main__':
    generate(Path(__file__).resolve().parents[1] / 'build/gen/assets.h')
