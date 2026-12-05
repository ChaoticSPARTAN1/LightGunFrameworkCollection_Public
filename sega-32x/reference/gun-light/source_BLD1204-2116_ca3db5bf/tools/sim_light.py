"""Statistical simulation of the gun light: a lit patch that follows the gun's
aim over a picture left in its own (dark) colours, against lifting the whole
picture.

    python tools/sim_light.py            # the report: build/sim/light_report.txt, exits 1 if a check fails
    python tools/sim_light.py --tune     # sweep the patch's size and lead instead

The console's own C (src/lightgun/lightgun.c: the filter, parking, and the
light's state machine) is compiled for this PC and driven by a modelled gun, a
modelled hand and the game's real picture, palettes and look-up tables (read
from build/gen/assets.h), with the picture reaching the screen as late as it
does on the console.

THE MODEL (what is assumed, so it can be argued with)
  Gun      sees a disc of radius R pixels round its aim; on each scanline
           through the disc it pulses at the first pixel whose luminance is at
           least T (0-1 of full white). No such pixel on any line: no reading.
           R and T of a real Justifier are not known. The hardware reports so
           far (blind on the picture as drawn, tracking with the whole picture
           lifted to level 2 and better at 3-4) fit T of about 0.45-0.65.
  Hand     aims at a point for 0.4-1.4 s (tremor 0.8 px, a slow wander of
           1.5 px), then swings to another: a minimum-jerk move whose length
           sets its time (a Fitts' law fit), at three paces; the fast pace
           peaks near 1500 pixels a second. One move in seven goes 50-110 px
           off the screen, waits, mostly pulls the trigger there, and comes
           back. Most stops on the screen end with a trigger pull.
  Console  one packet a field (60 a second) into lg_feed and lg_light_update.
           A frame is drawn from the state after a tick and is on the screen
           `draw` ticks later, for `draw` fields: 2 = the game's 30 frames a
           second, 3 = a console drawing slower than the emulator says.
  Picture  one still of the game per run (the room's view does not turn with
           the aim here), as palette indices, repainted exactly as the game
           repaints it: the three light tables inside the patch, the palette
           level for a flood, the painted frame.
What this cannot show: how a real photodiode weighs a small bright patch in a
dark room against a bright screen, and the real R and T. Nothing in play
makes up for them any more (no search of the whole picture, no stronger light
by itself: on a console both fired every time the gun was aimed away): the
strength comes from the calibration screen's test, modelled here, and the
player's own hand. And this hand never does what a player does when the sight
stops following, which is to aim back at it: a gun that outruns its patch here
stays dark until its path happens to cross light again.
"""
import ctypes
import hashlib
import math
import os
import random
import re
import shutil
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/sim'
W, H, LINE = 320, 224, 420
CAL = (160, 112)
C_CREAM = 10
SOURCES = [ROOT / 'tools/sim/shim.c', ROOT / 'src/lightgun/lightgun.c', ROOT / 'src/lightgun/lightgun.h']


# ------------------------------------------------------------ the C library --
def library(defines=()):
    OUT.mkdir(parents=True, exist_ok=True)
    tag = hashlib.md5(' '.join(defines).encode() + b''.join(s.read_bytes() for s in SOURCES)).hexdigest()[:10]
    dll = OUT / f'light_{tag}.dll'
    if not dll.exists():
        gcc = shutil.which('gcc') or next((c for c in ('C:/msys64/mingw64/bin/gcc.exe', 'C:/msys64/ucrt64/bin/gcc.exe') if Path(c).exists()), None)
        if not gcc:
            raise SystemExit('a host gcc is needed to build the simulation library')
        env = dict(os.environ)
        env['PATH'] = str(Path(gcc).parent) + os.pathsep + env['PATH']
        subprocess.run([gcc, '-O2', '-Wall', '-shared', *[f'-D{d}' for d in defines], '-I', str(ROOT / 'src/lightgun'),
                        '-o', str(dll), str(SOURCES[0]), str(SOURCES[1])], check=True, env=env)
    return ctypes.CDLL(str(dll))


# ------------------------------------------------- the game's own pictures --
def assets():
    text = (ROOT / 'build/gen/assets.h').read_text()

    def table(name):
        m = re.search(name + r'\[256\] = \{([^}]*)\}', text)
        return np.array([int(v) for v in m.group(1).split(',')], dtype=np.uint8)
    m = re.search(r'asset_palette\[6\]\[256\] = \{(.*?)\n\};', text, re.S)
    pal = np.array([int(v, 16) for v in re.findall(r'0x[0-9a-f]{4}', m.group(1))], dtype=np.int32).reshape(6, 256)
    rgb = np.stack([pal & 31, pal >> 5 & 31, pal >> 10 & 31], -1) / 31.0
    return {'luts': [[table(f'lut_light{s}_{ring}') for ring in ('core', 'mid', 'rim')] for s in ('0', '1', '', '')],     # by strength
            'test': [int(v) for v in re.search(r'lut_light_test\[3\] = \{([^}]*)\}', text).group(1).split(',')],
            'rgb': rgb, 'lum': (rgb @ np.array([0.299, 0.587, 0.114])).astype(np.float32),
            'dark': 2 * (pal & 31) + 5 * (pal >> 5 & 31) + (pal >> 10 & 31)}        # as the game's dark_under(): 0-248


def pictures(a):
    """Stills of the game as drawn (level 0, no gun light), as palette indices."""
    cache = OUT / 'light_pictures.npz'
    rom = ROOT / 'build/justifier_demo.32x'
    if cache.exists() and cache.stat().st_mtime > rom.stat().st_mtime:
        data = np.load(cache)
        return {k: data[k] for k in data.files}
    sys.path.insert(0, str(ROOT / 'tools'))
    from test_rom import Rig
    shown = np.round(a['rgb'][0] * 31).astype(np.int32)                             # 5 bits a channel

    def grab(r):
        px = np.array([[r.e.pixel(x, y) for x in range(W)] for y in range(H)], dtype=np.int32) >> 3
        flat = px.reshape(-1, 3)
        colours, inverse = np.unique(flat, axis=0, return_inverse=True)
        nearest = np.array([int(((shown[16:] - c) ** 2).sum(1).argmin()) + 16 for c in colours], dtype=np.uint8)
        return nearest[inverse.reshape(-1)].reshape(H, W)
    r = Rig()
    r.run(120)
    while r.gun()['light']:                  # past the gun light's strengths to level 0 by hand: the picture as drawn
        r.tap('down')
    assert r.gun()['light'] == 0 and r.gun()['bright'] == 0, r.gun()
    r.e.gun = CAL
    r.run(60)
    r.pull()
    r.run(100)
    out = {}
    for name, aim in (('free', (160, 112)), ('free_left', (40, 70)), ('free_right', (285, 170))):
        r.e.gun = aim
        r.run(120)
        out[name] = grab(r)
    r.e.gun = (160, 112)
    r.tap('start')
    r.run(240)
    out['range'] = grab(r)
    np.savez(cache, **out)
    return out


# ------------------------------------------------------------------ the gun --
def counter(t, line):
    """HV word the VDP latches t pixel-times after the start of `line`'s picture (as tools/sim_gun.py)."""
    line += t // LINE
    h9 = t % LINE
    v = line + (1 if h9 >= 0x14A else 0)
    h = h9 if h9 <= 0x16C else h9 + (0x1C9 - 0x16D)
    return ((v & 255) << 8) | (h >> 1)


class World:
    """One picture, the tables that repaint it, and a gun looking at it."""

    def __init__(self, a, idx, radius, threshold, rim, band, delay=66):
        self.a, self.idx, self.r, self.t, self.rim, self.band, self.delay = a, idx, radius, threshold, rim, band, delay

    def luminance(self, show, y0, y1, x0, x1):
        """What is on the screen in rows y0..y1-1, columns x0..x1-1. show = (level, patch, x, y, radius, frame)."""
        level, patch, px, py, pr, frame, solid, step, rim = show
        idx = self.idx[y0:y1, x0:x1]
        yy = np.arange(y0, y1)[:, None]
        xx = np.arange(x0, x1)[None, :]
        if patch:
            d2 = (yy - py) ** 2 + (xx - px) ** 2
            out = idx.copy()
            for i in (2, 1, 0):                              # rim, middle ring, core: the game paints each pixel once
                r = pr + i * rim
                m = d2 <= r * r
                if not solid:
                    m = m & (yy % 2 == 0)                    # every other scanline
                out[m] = self.a['luts'][step][i][idx[m]]
            idx = out
        if frame and step < len(self.a['luts']) - 1:
            # the three smaller strengths: the picture's own edge through the patch's middle table, every other line
            b = self.band
            edge = ((yy < b) | (yy >= H - b) | (xx < b) | (xx >= W - b)) & (yy % 2 == 0)
            edge = np.broadcast_to(edge, idx.shape)
            idx = idx.copy()
            idx[edge] = self.a['luts'][step][0][idx[edge]]
        elif frame:
            b = self.band
            edge = (yy < b) | (yy >= H - b) | (xx < b) | (xx >= W - b)
            line = ~edge & ((yy < b + 3) | (yy >= H - b - 3) | (xx < b + 3) | (xx >= W - b - 3))
            idx = idx.copy()
            idx[line] = self.a['luts'][-1][1][idx[line]]
            idx[np.broadcast_to(edge, idx.shape)] = C_CREAM
        return self.a['lum'][level][idx]

    def packet(self, aim, show, white=False, tall=None):
        """(hv, span) the driver sends for a field with the gun aimed at `aim`. white: a white picture (tall: only
        a box that many lines tall round the aim, the calibration screen's)."""
        ax, ay = aim
        y0, y1 = max(0, math.ceil(ay - self.r)), min(H - 1, math.floor(ay + self.r))
        x0, x1 = max(0, math.ceil(ax - self.r)), min(W - 1, math.floor(ax + self.r))
        if y1 < y0 or x1 < x0:
            return 0, 0
        yy = np.arange(y0, y1 + 1)[:, None] - ay
        xx = np.arange(x0, x1 + 1)[None, :] - ax
        lit = yy * yy + xx * xx <= self.r * self.r
        if not white:
            lit = lit & (self.luminance(show, y0, y1 + 1, x0, x1 + 1) >= self.t)
        elif tall:
            lit = lit & (np.abs(yy) <= tall // 2)
        rows = np.nonzero(lit.any(1))[0]
        if not len(rows):
            return 0, 0
        first = lit.argmax(1)
        hv = counter(x0 + int(first[rows[0]]) + self.delay, y0 + int(rows[0]))
        last = counter(x0 + int(first[rows[-1]]) + self.delay, y0 + int(rows[-1]))
        return hv, (min(len(rows), 255) << 8) | (last >> 8)

    def dark_under(self, level, x, y):
        """The game's own guess (main.c, dark_under) at whether a gun can read the picture round (x, y)."""
        total = 0
        for dy in (-18, -6, 6, 18):
            for dx in (-18, -6, 6, 18):
                total += int(self.a['dark'][level][self.idx[min(H - 1, max(0, y + dy)), min(W - 1, max(0, x + dx))]])
        return total < 74 * 16


# ----------------------------------------------------------------- the hand --
def hand(rng, seconds):
    """A list of fields: (x, y, trigger held, kind, age). kind: 'aim' (stopped on a point, age = fields since it
    stopped), 'move', 'away' (stopped off the screen)."""
    path = []
    pos = CAL
    wander = [0.0, 0.0]

    def stop(at, fields, kind, pull_at):
        for i in range(fields):
            for k in (0, 1):
                wander[k] = wander[k] * 0.967 + rng.gauss(0, 0.38)
            path.append((at[0] + wander[0] + rng.gauss(0, 0.8), at[1] + wander[1] + rng.gauss(0, 0.8),
                         pull_at is not None and pull_at <= i < pull_at + 5, kind, i))

    def move(a, b):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        pace = rng.choice((0.6, 0.6, 1.0, 1.0, 1.0, 1.8))
        n = max(3, int(round((0.10 + 0.085 * math.log2(d / 16 + 1)) * pace * 60)))
        for i in range(1, n + 1):
            u = i / n
            s = u * u * u * (10 - 15 * u + 6 * u * u)
            path.append((a[0] + (b[0] - a[0]) * s + wander[0], a[1] + (b[1] - a[1]) * s + wander[1], False, 'move', i))

    stop(pos, 40, 'aim', None)
    while len(path) < seconds * 60:
        if rng.random() < 0.15:
            side = rng.choice('LRTB')
            out = rng.uniform(50, 110)
            to = {'L': (-out, rng.uniform(20, 203)), 'R': (W - 1 + out, rng.uniform(20, 203)),
                  'T': (rng.uniform(20, 299), -out), 'B': (rng.uniform(20, 299), H - 1 + out)}[side]
            move(pos, to)
            n = rng.randrange(24, 72)
            stop(to, n, 'away', rng.randrange(4, n - 8) if rng.random() < 0.7 else None)
        else:
            to = (rng.uniform(12, W - 13), rng.uniform(12, H - 13))
            move(pos, to)
            n = rng.randrange(24, 84)
            stop(to, n, 'aim', n - 8 if rng.random() < 0.8 else None)
        pos = to
    return path


# -------------------------------------------------------------- the console --
def play(job):
    """One run. Returns its figures."""
    defines, mode, radius, threshold, draw, seed, seconds, scene = job
    lib = library(defines)
    a = assets()
    pics = pictures(a)
    names = sorted(pics)
    rng = random.Random(seed)
    world = World(a, pics[scene or names[seed % len(names)]], radius, threshold, lib.sim_constant(9), lib.sim_constant(10))
    lib.sim_reset(1)
    for _ in range(40):
        hv, span = world.packet(CAL, None, white=True, tall=97)
        lib.sim_frame(hv, span, 0x0100, 0, 0)
        lib.sim_measure()                    # as the game does on its calibration screen
    assert lib.sim_calibrate(*CAL)
    if mode == 'light':
        # the strength test that follows the calibration shot (main.c): a flat field for each strength, faintest first
        found = next((s for s, c in enumerate(a['test']) if a['lum'][0][c] >= threshold), len(a['test']))
        lib.sim_step(found)
    level = {'light': 0, 'level0': 0, 'level2': 2, 'level4': 4}[mode]
    path = hand(rng, seconds)
    snaps = {}
    nothing = (level, 0, 0, 0, 0, 0, 0, 0, 0)
    f = dict(on=0, read=0, aim=0, aim_read=0, flood=0, frame=0, lit_area=0.0, floods=0, pulls_on=0, fired=0, fired_near=0,
             pulls_off=0, off_ok=0, grown=0, failed=0, fields=len(path))
    errors, shot_errors, returns, settle = [], [], [], []
    f.update(flood_move=0, flood_aim=0, flood_away=0)
    settled = True
    was_flood = was_trig = 0
    outside_since = None
    waiting = None
    for i, (x, y, trig, kind, age) in enumerate(path):
        show = snaps.get(draw * (i // draw) - draw, nothing)
        hv, span = world.packet((x, y), show)
        stat = 0x0100 | (1 if trig else 0)
        if mode == 'light':
            lib.sim_frame(hv, span, stat, -1, 1)
        else:
            sx, sy, valid, lost = (lib.sim_get(k) for k in range(4))
            lib.sim_frame(hv, span, stat, int(bool(valid and lost and world.dark_under(level, sx, sy))), 0)
        if (i + 1) % draw == 0:
            snaps[i + 1] = (lib.sim_light(4), lib.sim_light(3), lib.sim_light(0), lib.sim_light(1), lib.sim_light(2), lib.sim_light(5),
                            lib.sim_light(14), lib.sim_light(15), lib.sim_light(16)) if mode == 'light' else nothing
            snaps.pop(i + 1 - 4 * draw, None)
        sx, sy, valid, lost, edge = (lib.sim_get(k) for k in range(5))
        leaving = lib.sim_light(10)
        inside = 0 <= x < W and 0 <= y < H
        # the picture: how much of it is not in its own colours this field
        lvl, patch, _, _, pr, frame, solid, _, rim = show
        if mode == 'light':
            f['flood'] += lvl > 0
            f['frame'] += bool(frame)
            if lvl > 0 and not was_flood:
                f['floods'] += 1
                f['flood_' + (kind if inside else 'away')] += 1
            was_flood = lvl > 0
            f['lit_area'] += 1.0 if lvl else min(1.0, (math.pi * (pr + 2 * rim) ** 2 * (1.0 if solid else 0.5) if patch else 0) / (W * H)
                                                  + ((1 - (W - 2 * world.band) * (H - 2 * world.band) / (W * H)) * (1.0 if show[7] == 3 else 0.5) if frame else 0))
        else:
            f['lit_area'] += 1.0 if level else 0.0
        if inside:
            f['on'] += 1
            f['read'] += not lost
            if kind == 'aim':
                if age == 0:
                    settled = False
                if not settled and not lost and math.hypot(sx - x, sy - y) <= 8:
                    settle.append(age)               # fields from the hand stopping to the sight being on the point
                    settled = True
            if kind == 'aim' and age >= 15:
                f['aim'] += 1
                f['aim_read'] += not lost
                errors.append(math.hypot(sx - x, sy - y))
            if outside_since is not None and 10 <= x < W - 10 and 10 <= y < H - 10:
                waiting = i                          # back in, clear of the edge: how long until it reads?
                outside_since = None
            if waiting is not None and not lost:
                returns.append(i - waiting)
                waiting = None
        else:
            outside_since = i
            waiting = None
        if trig and not was_trig:                    # the pull, as main.c decides it
            can_fire = bool(valid) and not edge and not leaving and not (mode == 'light' and lib.sim_light(13))
            if kind == 'aim':
                f['pulls_on'] += 1
                f['fired'] += can_fire
                if can_fire:
                    e = math.hypot(sx - x, sy - y)
                    shot_errors.append(e)
                    f['fired_near'] += e <= 8
            elif kind == 'away':
                f['pulls_off'] += 1
                f['off_ok'] += not can_fire
        was_trig = trig
    f['grown'], f['failed'], f['solid'], f['step'] = lib.sim_light(8), lib.sim_light(7), lib.sim_light(14), lib.sim_light(15)
    f['errors'], f['shot_errors'], f['returns'], f['settle'] = errors, shot_errors, returns, settle
    return job, f


# ------------------------------------------------------------------ figures --
def gather(results):
    """Figures per configuration (everything in the job but the seed), with the runs kept for the intervals."""
    table = {}
    for job, f in results:
        table.setdefault(job[:5] + job[6:], []).append(f)
    return table


def share(runs, top, bottom):
    b = sum(r[bottom] for r in runs)
    return sum(r[top] for r in runs) / b if b else float('nan')


def interval(runs, top, bottom, rng=random.Random(7)):
    """95% bootstrap interval of a share, resampling whole runs."""
    values = []
    for _ in range(400):
        pick = [rng.choice(runs) for _ in runs]
        values.append(share(pick, top, bottom))
    values.sort()
    return values[10], values[389]


def centile(runs, key, q):
    values = sorted(v for r in runs for v in r[key])
    return values[min(len(values) - 1, int(q * len(values)))] if values else float('nan')


def line(runs):
    lo, hi = interval(runs, 'read', 'on')
    minutes = sum(r['fields'] for r in runs) / 3600
    return (f"{share(runs, 'read', 'on') * 100:5.1f}% ({lo * 100:4.1f}-{hi * 100:4.1f})  {share(runs, 'aim_read', 'aim') * 100:5.1f}%  "
            f"{centile(runs, 'errors', 0.5):4.1f} {centile(runs, 'errors', 0.95):5.1f}   {share(runs, 'fired', 'pulls_on') * 100:5.1f}% {share(runs, 'fired_near', 'pulls_on') * 100:5.1f}%  "
            f"{share(runs, 'off_ok', 'pulls_off') * 100:5.1f}%   {centile(runs, 'returns', 0.5):3.0f} {centile(runs, 'returns', 0.95):3.0f}   "
            f"{centile(runs, 'settle', 0.5):3.0f} {centile(runs, 'settle', 0.95):3.0f}   "
            f"{(1 - share(runs, 'lit_area', 'fields')) * 100:5.1f}%  {sum(r['floods'] for r in runs) / minutes:5.1f} ({sum(r['flood_move'] for r in runs) / minutes:4.1f} {sum(r['flood_aim'] for r in runs) / minutes:4.1f} {sum(r['flood_away'] for r in runs) / minutes:4.1f})  {share(runs, 'flood', 'fields') * 100:4.1f}%  "
            f"{max(r['grown'] for r in runs)}{'F' if any(r['failed'] for r in runs) else 'S' if any(r['solid'] for r in runs) else ' '}"
            f"  {min(r['step'] for r in runs) + 1}-{max(r['step'] for r in runs) + 1}")


HEAD = ('reads on screen (95% int.)  aimed  err px 50/95  fires  <=8px  off-ok  back 50/95  settle 50/95  own-col  fl/min (swing stop off)  flood  grown  strength\n'
        '   reads on screen: fields with the aim on the picture in which the gun gave a position (all of them: stops and swings)\n'
        '   aimed: the same for a gun stopped on a point; err: sight to true aim there, median and 95th centile, pixels\n'
        '   fires / <=8px: pulls on a point that fired at all / fired within 8 px of it; off-ok: pulls off the screen taken as such\n'
        '   back: fields from the aim coming back 10 px inside the picture to the first reading, median and 95th centile\n'
        '   settle: fields from the hand stopping on a point to the sight being within 8 px of it (60 fields = 1 s)\n'
        '   own-col: share of the picture, over time, shown in its own colours; fl/min: whole-picture lifts a minute (begun in a swing,\n'
        '   on a point, with the aim off the screen); flood: share of time the whole picture is lifted\n'
        '   strength: the patch strength (1 faint and small, 4 the wide bright one) the runs ended on, least-most\n'
        '   grown: the tallest the gun\'s view was measured, lines (the patch is sized from it); F = the gun light gave up in some run\n'
        '          (the picture then stays lifted, with the patch on top)')


def main():
    report = []
    failed = []

    def say(text=''):
        print(text, flush=True)
        report.append(text)

    def check(name, ok, detail=''):
        say(('  ok    ' if ok else '  FAIL  ') + name + (f'  [{detail}]' if detail else ''))
        if not ok:
            failed.append(name)
    assets_ = assets()
    pictures(assets_)                        # (the emulator runs here, once, not in every worker)
    seeds, seconds = 10, 90
    pool = Pool(max(1, (os.cpu_count() or 4) - 2))

    def runs(configs):
        for defines in sorted({c[0] for c in configs}):
            library(defines)                 # built here, once, not by every worker at the same moment
        jobs = [(d, m, r, t, draw, s, seconds, None) for (d, m, r, t, draw) in configs for s in range(seeds)]
        return gather(pool.map(play, jobs, chunksize=2))

    if '--tune' in sys.argv:
        say('PATCH SIZE AND LEAD (gun R 12 T 0.55 and R 18 T 0.6; 30 and 20 frames a second)')
        say(HEAD)
        configs = []
        for core in (28, 36, 44, 52):
            for lead in (0, 7, 10, 14):
                for gun in ((12, 0.55), (18, 0.6)):
                    for draw in (2, 3):
                        configs.append(((f'LG_LIGHT_CORE={core}', f'LG_LIGHT_LEAD={lead}'), 'light', gun[0], gun[1], draw))
        table = runs(configs)
        for key in configs:
            say(f'core {key[0][0][14:]:>2} lead {key[0][1][14:]:>2} R{key[2]:>2} T{key[3]} draw {key[4]}: ' + line(table[key + (seconds, None)]))
        (OUT / 'light_tune.txt').write_text('\n'.join(report) + '\n')
        return 0

    if '--reach' in sys.argv:
        say('HOW MUCH THE SMALL PATCHES GROW WITH SPEED (px of radius per px a frame, and the most)')
        say(HEAD)
        configs = []
        for per, most in ((4, 44), (6, 60)):
            for lead in (1, 2, 4):
                for gun in ((8, 0.45), (12, 0.55), (24, 0.6)):
                    configs.append(((f'LG_LIGHT_REACH_SMALL={per}', f'LG_LIGHT_REACH_SMALL_MAX={most}', f'LG_LIGHT_SHRINK={lead}'), 'light', gun[0], gun[1], 2))
        table = runs(configs)
        for key in configs:
            say(f'{key[0][0][21:]:>2} {key[0][1][25:]:>2} shrink {key[0][2][16:]:>2} R{key[2]:>2} T{key[3]}: ' + line(table[key + (seconds, None)]))
        (OUT / 'light_reach.txt').write_text(chr(10).join(report) + chr(10))
        return 0

    guns = [(8, 0.45), (12, 0.55), (12, 0.65), (18, 0.55), (18, 0.65), (24, 0.6)]
    say('THE GUN LIGHT AGAINST A LIFTED PICTURE')
    say(f'{seeds} runs of {seconds} s for every row, each with its own hand and one of {len(pictures(assets_))} stills of the game.')
    say(HEAD)
    configs = [((), mode, r, t, 2) for r, t in guns for mode in ('level0', 'level2', 'level4', 'light')]
    configs += [((), 'light', r, t, 3) for r, t in guns]
    hard = [(36, 0.55), (48, 0.55), (12, 0.8), (12, 0.9), (30, 0.75)]
    configs += [((), mode, r, t, 2) for r, t in hard for mode in ('level4', 'light')]
    table = runs(configs)
    t = {key[:5]: value for key, value in table.items()}
    say()
    say('1. GUNS INSIDE THE RANGE THE HARDWARE REPORTS FIT (R = radius of view, T = threshold)')
    for r, th in guns:
        for mode, name in (('level0', 'picture as drawn      '), ('level2', 'whole picture level 2'), ('level4', 'whole picture level 4'), ('light', 'gun light            ')):
            say(f'R{r:>2} T{th:<4} {name}: ' + line(t[((), mode, r, th, 2)]))
    say()
    say('2. THE SAME GUNS, GUN LIGHT, IF THE CONSOLE DRAWS ONLY 20 FRAMES A SECOND')
    for r, th in guns:
        say(f'R{r:>2} T{th:<4} gun light, 20 fps    : ' + line(t[((), 'light', r, th, 3)]))
    say()
    say('3. GUNS THE PATCH SHOULD NOT BE ABLE TO HOLD (a view wider than the patch, or needing more than it gives)')
    for r, th in hard:
        for mode, name in (('level4', 'whole picture level 4'), ('light', 'gun light            ')):
            say(f'R{r:>2} T{th:<4} {name}: ' + line(t[((), mode, r, th, 2)]))
    say()
    say('CHECKS')
    for r, th in guns:
        light, lit, drawn = t[((), 'light', r, th, 2)], t[((), 'level4', r, th, 2)], t[((), 'level0', r, th, 2)]
        minutes = sum(x['fields'] for x in light) / 3600
        floods = sum(x['floods'] for x in light) / minutes
        steps = {x['step'] for x in light}
        check(f'R{r} T{th}: the whole picture is never lifted, and the strength the calibration found is never changed',
              floods == 0 and len(steps) == 1, f'{floods:.1f} lifts a minute, strength {sorted(s + 1 for s in steps)}')
        # (With nothing lit to look for it, a gun that outruns its patch stays dark until it is aimed back at
        # the held sight or crosses the frame, and this hand never goes looking: so these are worst cases.)
        a, b = share(light, 'aim_read', 'aim'), share(lit, 'aim_read', 'aim')
        check(f'R{r} T{th}: a gun stopped on a point reads at least 95% of the time under the gun light',
              a >= 0.95, f'{a * 100:.1f}%; whole picture at level 4: {b * 100:.1f}%; the picture as drawn: {share(drawn, "aim_read", "aim") * 100:.1f}%')
        a, b = share(light, 'fired_near', 'pulls_on'), share(lit, 'fired_near', 'pulls_on')
        check(f'R{r} T{th}: shots land within 8 px of the aim as often as at level 4 (within 5 points)', a >= b - 0.05, f'{a * 100:.1f}% against {b * 100:.1f}%')
        a, b = centile(light, 'errors', 0.95), centile(lit, 'errors', 0.95)
        check(f'R{r} T{th}: the sight is as close to the true aim (95th centile within 2 px)', a <= b + 2, f'{a:.1f} px against {b:.1f} px')
        own = 1 - share(light, 'lit_area', 'fields')
        check(f'R{r} T{th}: at least 85% of the picture, over time, keeps its own colours (level 4 keeps none)', own >= 0.85, f'{own * 100:.1f}%')
        a, b = share(light, 'off_ok', 'pulls_off'), share(lit, 'off_ok', 'pulls_off')
        check(f'R{r} T{th}: a pull off the screen is taken as one at least as often', a >= b - 0.02, f'{a * 100:.1f}% against {b * 100:.1f}%')
        slow = t[((), 'light', r, th, 3)]
        a, b = share(slow, 'fired_near', 'pulls_on'), share(lit, 'fired_near', 'pulls_on')
        check(f'R{r} T{th}: at 20 frames a second shots still land (within 8 points of level 4)', a >= b - 0.08, f'{a * 100:.1f}% against {b * 100:.1f}%')
    for r, th in hard:
        light, lit = t[((), 'light', r, th, 2)], t[((), 'level4', r, th, 2)]
        a, b = share(light, 'fired_near', 'pulls_on'), share(lit, 'fired_near', 'pulls_on')
        check(f'R{r} T{th}: a gun the plain patch cannot hold ends up no worse off than with the whole picture at level 4 (shots within 8 px, within 3 points)',
              a >= b - 0.03, f'{a * 100:.1f}% against {b * 100:.1f}%; view measured at up to {max(x["grown"] for x in light)} lines, gave up in {sum(x["failed"] for x in light)} of {len(light)} runs')
    say()
    say('ALL CHECKS PASSED' if not failed else f'{len(failed)} CHECK(S) FAILED: ' + '; '.join(failed))
    (OUT / 'light_report.txt').write_text('\n'.join(report) + '\n')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
