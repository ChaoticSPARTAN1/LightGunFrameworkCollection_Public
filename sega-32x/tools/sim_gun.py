"""Math simulation of the Justifier on a 32X: counter latching -> aim point ->
sight and edge look.

The console's own C (src/lightgun/lightgun.c) is compiled for this PC and fed
by a model of the gun, the CRT raster and the Mega Drive VDP's HV counter, so
what is checked is the code that ships, not a copy of it.

    python tools/sim_gun.py            # needs build/justifier_demo.32x (for the pictures) and a host gcc

Writes build/sim/report.txt and exits 1 if a check fails.

THE MODEL (what is assumed, so it can be argued with)
  Raster, H40: 420 pixel-times a line. The VDP's internal 9-bit H counter runs
    0x000-0x16C, jumps to 0x1C9, runs to 0x1FF; the readable counter is its top
    eight bits (0x00-0xB6, 0xE4-0xFF). The V counter steps at internal H 0x14A,
    before the line ends, so a late latch reads one line high.
  Total delay D: pixel-times from the beam painting picture pixel 0 of a line
    to internal H = 0 plus the gun's own lag. Unknown on hardware (PicoDrive's
    Justifier is 66); every value from 0 to 200 is tried and calibration at
    the middle of the screen must absorb it.
  Gun: sees a disc of radius R pixels round its aim. On each scanline through
    the disc it pulses TH at the first pixel brighter than its threshold T
    (0-1 of full white); dimmer light also reacts K pixel-times later. No
    bright pixel in the disc: no pulse. Hand tremor: gaussian, sigma pixels.
  Driver (src/lightgun/justifier.s), two ways:
    irq     every pulse interrupts: first pulse's counter, last pulse's line, count
    no-irq  no interrupts arrive: only the last latched value is seen, and only
            when it was latched on a picture line (the driver re-latches the
            counter below the picture every vertical blank)
  Dropouts: a frame with no pulse at all, at random and in bursts.
  The picture: screenshots of this ROM at each palette level, from the emulator.
"""
import ctypes
import math
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/sim'
W, H = 320, 224
LINE = 420
LOOK_MAX_X, LOOK_MAX_Y = 31, 16
CAL = (160, 112)
report = []
failed = []


def say(text=''):
    print(text)
    report.append(text)


def check(name, ok, detail=''):
    say(('  ok    ' if ok else '  FAIL  ') + name + (f'  [{detail}]' if detail else ''))
    if not ok:
        failed.append(name)


# ------------------------------------------------------------ the C library --
def library():
    OUT.mkdir(parents=True, exist_ok=True)
    dll = OUT / 'lightgun_sim.dll'
    sources = [ROOT / 'tools/sim/shim.c', ROOT / 'src/lightgun/lightgun.c', ROOT / 'src/lightgun/lightgun.h']
    if not dll.exists() or dll.stat().st_mtime < max(s.stat().st_mtime for s in sources):
        gcc = shutil.which('gcc') or next((c for c in ('C:/msys64/mingw64/bin/gcc.exe', 'C:/msys64/ucrt64/bin/gcc.exe') if Path(c).exists()), None)
        if not gcc:
            raise SystemExit('a host gcc is needed to build the simulation library')
        env = dict(os.environ)
        env['PATH'] = str(Path(gcc).parent) + os.pathsep + env['PATH']
        subprocess.run([gcc, '-O2', '-Wall', '-shared', '-I', str(ROOT / 'src/lightgun'), '-o', str(dll), str(sources[0]), str(sources[1])],
                       check=True, env=env)
    return ctypes.CDLL(str(dll))


LIB = library()
X_BIAS, PARK_NEAR, PARK_ZONE, FROM_X, FULL_X, FROM_Y, FULL_Y, MARGIN, INSET = (LIB.sim_constant(i) for i in range(9))


# ----------------------------------------------------------------- pictures --
def pictures():
    """Luminance (0-1) of the calibration screen and of the range at each palette level."""
    cache = OUT / 'pictures.npz'
    rom = ROOT / 'build/justifier_demo.32x'
    if cache.exists() and cache.stat().st_mtime > rom.stat().st_mtime:
        data = np.load(cache)
        return {k: data[k] for k in data.files}
    sys.path.insert(0, str(ROOT / 'tools'))
    from test_rom import Rig

    def grab(r):
        px = np.array([[r.e.pixel(x, y) for x in range(W)] for y in range(H)], dtype=np.float32) / 255
        return px @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    def to_range(r):
        r.tap('start')
        r.e.start = True
        r.run(60)
        r.e.start = False
        r.run(240)                           # the range, creatures in
    r = Rig()
    r.run(120)
    out = {'cal': grab(r)}
    assert r.gun()['light'] == 0 and r.gun()['bright'] == 0, r.gun()    # the game starts in the room's own light: level 0
    to_range(r)
    out['level0'] = grab(r)
    r = Rig()                                # (one emulator at a time) the whole picture lifted, by hand: levels 1 to 4
    r.run(120)
    for _ in range(5):
        r.tap('down')                        # past the gun light's four strengths
    to_range(r)
    for level in range(1, 5):
        assert r.gun()['light'] == 0 and r.gun()['bright'] == level, r.gun()
        out[f'level{level}'] = grab(r)
        r.tap('mode')
    np.savez(cache, **out)
    return out


# ------------------------------------------------------------------ the gun --
def counter(t, line, v_step=True):
    """HV word the VDP latches t pixel-times after the start of `line`'s picture."""
    line += t // LINE
    h9 = t % LINE
    v = line + (1 if v_step and h9 >= 0x14A else 0)
    h = h9 if h9 <= 0x16C else h9 + (0x1C9 - 0x16D)
    return ((v & 255) << 8) | (h >> 1)


class Gun:
    def __init__(self, lum, radius=10, threshold=0.3, delay=66, dim_lag=0.0, tremor=0.0, irq=True, v_step=True, seed=1):
        self.lum, self.r, self.t, self.d, self.k = lum, radius, threshold, delay, dim_lag
        self.tremor, self.irq, self.v_step = tremor, irq, v_step
        self.rng = random.Random(seed)

    def packet(self, aim):
        """(hv, span) the driver would send for a frame with the gun aimed at aim (None: away)."""
        if aim is None:
            return 0, 0
        ax = aim[0] + self.rng.gauss(0, self.tremor) if self.tremor else aim[0]
        ay = aim[1] + self.rng.gauss(0, self.tremor) if self.tremor else aim[1]
        pulses = []                          # (the driver ignores any latched on line 226 or later)
        for y in range(max(0, math.ceil(ay - self.r)), min(H - 1, math.floor(ay + self.r)) + 1):
            half = math.sqrt(max(0.0, self.r * self.r - (y - ay) ** 2))
            x0, x1 = max(0, math.ceil(ax - half)), min(W - 1, math.floor(ax + half))
            if x1 < x0:
                continue
            row = self.lum[y, x0:x1 + 1]
            hit = np.nonzero(row >= self.t)[0]
            if len(hit):
                x = x0 + int(hit[0])
                lag = self.k * (1.0 - float(row[hit[0]]))
                hv = counter(int(round(x + self.d + lag)), y, self.v_step)
                if hv >> 8 < 226:
                    pulses.append(hv)
        if not pulses:
            return 0, 0
        if self.irq:
            return pulses[0], (min(len(pulses), 255) << 8) | (pulses[-1] >> 8)
        last = pulses[-1]
        if last >> 8 >= 226:                 # latched below the picture: the driver takes it for its own re-latch
            return 0, 0
        return last, (1 << 8) | (last >> 8)


class Console:
    """The library as the game drives it, plus a log of every frame."""

    def __init__(self, smooth=1):
        LIB.sim_reset(smooth)
        self.log = []

    def frame(self, gun, aim, drop=False):
        hv, span = (0, 0) if drop else gun.packet(aim)
        LIB.sim_feed(hv, span, 0x0100, LOOK_MAX_X, LOOK_MAX_Y)
        s = tuple(LIB.sim_get(i) for i in range(11))
        self.log.append((aim,) + s)
        return s

    def calibrate(self, gun):
        for _ in range(40):
            self.frame(gun, CAL)
        ok = LIB.sim_calibrate(*CAL)
        return ok, LIB.sim_get(11), LIB.sim_get(12)


X, Y, VALID, LOST, EDGE, RAWX, RAWY, LOOKX, LOOKY, LOOKPX, LOOKPY = range(11)
WHITE = np.ones((H, W), dtype=np.float32)


def calibrated(gun, cal_picture=None, smooth=1):
    c = Console(smooth)
    picture = gun.lum
    gun.lum = cal_picture if cal_picture is not None else picture
    ok, cx, cy = c.calibrate(gun)
    gun.lum = picture
    return c, ok, cx, cy


# -------------------------------------------------------------------- tests --
def test_mapping():
    say('1. COUNTER -> PIXEL, whole screen, every delay (white picture, point-sized view, no noise)')
    say('   The gun is calibrated once at the middle; then aimed at a 9x9 grid that includes all four')
    say('   edges and corners. Error is the sight\'s distance from the true aim after it settles.')
    worst, worst_at, lost_any, crossed, dropped = 0, None, 0, set(), []
    xs = [0, 1, 40, 80, 120, 160, 200, 240, 280, 318, 319]
    ys = [0, 1, 28, 56, 112, 168, 196, 222, 223]
    for irq in (True, False):
        for delay in range(0, 201, 3):
            gun = Gun(WHITE, radius=0.5, delay=delay, irq=irq)
            c, ok, cx, cy = calibrated(gun)
            if not ok:
                lost_any += 1
                continue
            for ay in ys:
                for ax in xs:
                    for _ in range(30):
                        s = c.frame(gun, (ax, ay))
                    if s[LOST] or not s[VALID]:
                        lost_any += 1
                        dropped.append((delay, ax, ay, irq))
                    err = max(abs(s[X] - ax), abs(s[Y] - ay))
                    if err > worst:
                        worst, worst_at = err, (delay, ax, ay, s[X], s[Y], irq)
                    if (ax + delay) % LINE > 0x16C or ax + delay >= LINE:
                        crossed.add(delay)
    check('sight within 2 px of the aim at every grid point, every delay 0-200, both driver modes', worst <= 2,
          f'worst error {worst} px at (delay, aim x, aim y, sight x, sight y, irq) = {worst_at}')
    check('no reading dropped anywhere on the screen, edges and corners included', lost_any == 0, f'{lost_any} dropped' + (f', first {dropped[:4]}' if dropped else ''))
    say(f'   Delays whose readings crossed the H counter\'s jump (0xB6 -> 0xE4) or the end of the line somewhere')
    say(f'   on the screen: {min(crossed)} to {max(crossed)} px ({len(crossed)} of 67 tried). All mapped correctly.')
    # a reading a little off the picture is clamped, not dropped
    gun = Gun(WHITE, radius=0.5, delay=66)
    c, ok, cx, cy = calibrated(gun)
    LIB.sim_calibrate(CAL[0] + 30, CAL[1] + 20)       # as if calibration were 30 px and 20 lines out
    reach = []
    for aim in ((0, 0), (319, 223), (0, 223), (319, 0)):
        for _ in range(30):
            s = c.frame(gun, aim)
        reach.append((s[X], s[Y], s[VALID], s[LOST]))
    check('with a calibration 30 px / 20 lines out, corner readings are clamped to the picture, never dropped',
          all(v and not lost and 0 <= x < W and 0 <= y < H for x, y, v, lost in reach), str(reach))
    say()


THRESHOLDS = (0.45, 0.55, 0.65, 0.75, 0.85)


def coverage(pics):
    say('2. HOW MUCH OF THE PICTURE A GUN CAN SEE, by palette level')
    say('   Share of aim points (8 px grid) where the modelled gun pulses at all. The threshold of a real')
    say('   Justifier is not known. On the room as it was first drawn (dark: mean level 63 of 255) the')
    say('   hardware reports were: level 0 did not track in the game, the white calibration mark did, level 2')
    say('   and up tracked but dropped out towards the edges. In this model those fit thresholds 0.45 to 0.55,')
    say('   which saw 41-47% of that picture. The room has since been relit (tools/gen_art.py) so that level 0')
    say('   is the bright one; the levels above it are a lift by hand. tools/sim_light.py tests that in play.')
    say('   radius 10 px.            threshold:   0.45   0.55   0.65   0.75   0.85')
    table = {}
    for name in ['level0', 'level1', 'level2', 'level3', 'level4']:
        row = []
        for t in THRESHOLDS:
            gun = Gun(pics[name], radius=10, threshold=t)
            seen = total = edge_seen = edge_total = 0
            for ay in range(4, H, 8):
                for ax in range(4, W, 8):
                    hit = gun.packet((ax, ay))[1] != 0
                    total += 1
                    seen += hit
                    if ax < 40 or ax >= W - 40 or ay < 28 or ay >= H - 28:
                        edge_total += 1
                        edge_seen += hit
            row.append((seen / total, edge_seen / edge_total))
        table[name] = row
        say(f'   {name}  whole picture            ' + '  '.join(f'{a * 100:4.0f}%' for a, _ in row))
        say(f'           outer band (40 px / 28)  ' + '  '.join(f'{b * 100:4.0f}%' for _, b in row))
    mean = {k: float(v.mean()) for k, v in pics.items()}
    say('   mean level (0-255): ' + ', '.join(f'{k} {v * 255:.0f}' for k, v in sorted(mean.items())))
    say('   THE PICTURE THE GAME STARTS ON (level 0, the light of the room itself, creatures in):')
    for i, t in enumerate(THRESHOLDS):
        say(f'   - threshold {t}: the gun reports over {table["level0"][i][0] * 100:.0f}% of the picture ({table["level0"][i][1] * 100:.0f}% of the outer band)')
    fits = [0.45, 0.55]                      # the thresholds that fitted the hardware reports on the old room
    for i, t in enumerate(THRESHOLDS):
        if t in fits:
            check(f'a gun of threshold {t} (inside what the hardware reports fit) reports over at least 90% of the picture the game starts on',
                  table['level0'][i][0] >= 0.90, f'{table["level0"][i][0] * 100:.0f}%; the rest is creatures and what they leave')
    say()
    return fits


def test_still(pics):
    say('3. A GUN HELD STILL: 60 s at each of 9 points, tremor 0.8 px, 20% of frames dropped at random')
    say('   plus bursts of 0.2-1.5 s with no reading. Both driver modes; and exactly still (no tremor) with')
    say('   no interrupts, where the latched counter is identical frame after frame.')
    points = [(160, 112), (40, 112), (280, 112), (160, 36), (160, 188), (40, 36), (280, 36), (40, 188), (280, 188)]
    worst_move, vanished, parked, look_wobble = 0, 0, 0, 0
    for mode, irq, tremor in (('irq', True, 0.8), ('no-irq', False, 0.8), ('no-irq, exactly still', False, 0.0)):
        for i, p in enumerate(points):
            gun = Gun(WHITE, radius=10, delay=45, tremor=tremor, irq=irq, seed=10 + i)
            c, ok, _, _ = calibrated(gun)
            rng = random.Random(50 + i)
            for _ in range(60):
                c.frame(gun, p)
            burst = 0
            look_seen = set()
            for f in range(3600):
                if burst:
                    burst -= 1
                    drop = True
                else:
                    drop = rng.random() < 0.2
                    if rng.random() < 1 / 300:
                        burst = rng.randrange(12, 90)
                s = c.frame(gun, p, drop)
                vanished += not s[VALID]
                parked += s[EDGE] != 0
                worst_move = max(worst_move, abs(s[X] - p[0]), abs(s[Y] - p[1]))
                look_seen.add((s[LOOKX], s[LOOKY]))
            look_wobble = max(look_wobble, max(a for a, _ in look_seen) - min(a for a, _ in look_seen),
                              max(b for _, b in look_seen) - min(b for _, b in look_seen))
    check('the sight never vanishes (valid stays 1 through every dropout and burst)', vanished == 0, f'{vanished} frames without a sight in 27 runs of 3600')
    check('the sight stays within 4 px of where the gun points', worst_move <= 4, f'worst {worst_move} px')
    check('a still gun 36-40 px from an edge is never taken to have left the picture', parked == 0, f'{parked} frames parked')
    check('the view does not wander while the gun is still (at most 1 px)', look_wobble <= 1, f'{look_wobble} px')
    say()


def sweep(gun, c, path, hold=0):
    out = []
    for p in path:
        out.append(c.frame(gun, p))
    return out


def line(a, b, step):
    n = max(1, int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) / step))
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def reach_runs(pics, level, thresholds, speeds, seed0=0):
    """Sweep out past every edge and corner, wait, come back. Returns per-run records and smoothness figures."""
    targets = {'left': (-80, 112), 'right': (399, 112), 'top': (160, -80), 'bottom': (160, 303),
               'top left': (-80, -80), 'top right': (399, -80), 'bottom left': (-80, 303), 'bottom right': (399, 303)}
    L, R, T, B = INSET, W - 1 - INSET, INSET, H - 1 - INSET       # where a parked sight waits
    want = {'left': (L, None), 'right': (R, None), 'top': (None, T), 'bottom': (None, B),
            'top left': (L, T), 'top right': (R, T), 'bottom left': (L, B), 'bottom right': (R, B)}
    runs, figures = [], {'jerk': 0, 'over': 0, 'vanished': 0, 'slow_return': 0, 'blind': []}
    n = seed0
    for t in thresholds:
        for radius in (10, 20):
            for speed in speeds:
                for irq in (True, False):
                    for name, far in targets.items():
                        gun = Gun(pics[level], radius=radius, threshold=t, delay=45, tremor=0.8, irq=irq, dim_lag=4, seed=n)
                        c, ok, _, _ = calibrated(gun, pics['cal'])
                        n += 1
                        for _ in range(60):
                            c.frame(gun, (160, 112))
                        out = sweep(gun, c, line((160, 112), far, speed))
                        seen = [aim for (aim, *q) in c.log[-len(out):] if q[LOST] == 0]
                        if seen:
                            figures['blind'].append(min(seen[-1][0], W - 1 - seen[-1][0], seen[-1][1], H - 1 - seen[-1][1]))
                        out += sweep(gun, c, [far] * 120)
                        s = out[-1]
                        wx, wy = want[name]
                        off = [abs(s[X] - wx) if wx is not None else 0, abs(s[Y] - wy) if wy is not None else 0]
                        corner = wx is not None and wy is not None
                        # an edge: on it. A corner: on one of its edges and within 24 px of the other.
                        reached = bool(s[VALID]) and (min(off) <= 2 and max(off) <= 24 if corner else max(off) <= 2)
                        turned = (wx is None or s[LOOKX] == (-LOOK_MAX_X if wx == L else LOOK_MAX_X)) and \
                                 (wy is None or s[LOOKY] == (-LOOK_MAX_Y if wy == T else LOOK_MAX_Y))
                        back = sweep(gun, c, line(far, (160, 112), speed) + [(160, 112)] * 240)
                        figures['slow_return'] += bool(back[-1][LOOKX] or back[-1][LOOKY])
                        figures['vanished'] += sum(not q[VALID] for q in out + back)
                        for axis, limit in ((LOOKPX, LOOK_MAX_X), (LOOKPY, LOOK_MAX_Y)):
                            p = [q[axis] for q in out + back]
                            v = [b2 - a2 for a2, b2 in zip(p, p[1:])]
                            figures['jerk'] = max(figures['jerk'], max(abs(b2 - a2) for a2, b2 in zip(v, v[1:])))
                            figures['over'] = max(figures['over'], max(abs(q) for q in p) - limit * 256)
                        runs.append({'t': t, 'radius': radius, 'speed': speed, 'irq': irq, 'name': name, 'reached': reached, 'turned': turned,
                                     'end': (s[X], s[Y]), 'look': (s[LOOKX], s[LOOKY])})
    return runs, figures


def tally(runs):
    bad = [r for r in runs if not (r['reached'] and r['turned'])]
    return bad, f'{len(runs) - len(bad)} of {len(runs)}'


def test_reach(pics, fits):
    say('4. REACHING THE EDGES, AND THE VIEW TURNING, on the picture the game starts on (level 0): the aim sweeps from')
    say('   the middle past each edge and corner and 80 px beyond, waits there 2 s, then comes back. A view of')
    say('   10 and of 20 px radius, tremor 0.8 px, both driver modes. The gun goes blind at the edge or before')
    say('   it (a creature, the weapon, the dark border); the sight has to cover the rest. "Reached": the sight ends')
    say(f'   parked {INSET} px inside the edge, clear of overscan (a corner: on one of its edges, within 24 px of the other)')
    say('   and the view is fully turned.')
    say('   Required: the guns the hardware reports fit (thresholds 0.45 and 0.55).')
    runs, f = reach_runs(pics, 'level0', fits, [2, 6])
    bad, score = tally(runs)
    check('thresholds 0.45 and 0.55, sweeps of 2 and 6 px a frame: every edge and corner reached, every run', not bad,
          score + (': ' + str([(r['name'], r['radius'], r['speed'], r['irq'], r['end'], r['look']) for r in bad[:4]]) if bad else ''))
    check('the sight is never without a position during any trip', f['vanished'] == 0, f'{f["vanished"]} frames')
    check('the view is straight ahead again 4 s after the aim is back in the middle', f['slow_return'] == 0, f'{f["slow_return"]} runs')
    check('the turn never passes its limit', f['over'] <= 0, f'{f["over"] / 256:.2f} px over')
    check('the turn\'s speed never changes by more than 0.6 px/frame in one frame (no jolt)', f['jerk'] <= 154, f'worst {f["jerk"] / 256:.2f} px/frame per frame')
    blind = sorted(f['blind'])
    say(f'   In these runs the modelled gun gave its last reading between {blind[0]:.0f} and {blind[-1]:.0f} px inside the edge')
    say(f'   (median {blind[len(blind) // 2]:.0f}; negative = already past it): the sight covers the rest.')
    say('   NOT REQUIRED TO PASS, measured so the limits are known (level 0, sweeps of 2, 6 and 15 px a frame):')
    runs, _ = reach_runs(pics, 'level0', fits, [15], 1000)
    say(f'   - thresholds 0.45 and 0.55, a flick of 15 px a frame (screen crossed in a third of a second): {tally(runs)[1]} reached')
    for t in (0.65, 0.75, 0.85):
        runs, _ = reach_runs(pics, 'level0', [t], [2, 6, 15], 2000)
        runs_n = [r for r in runs]
        vanished = 0
        say(f'   - a gun that needs more light, threshold {t}: {tally(runs_n)[1]} reached')
    say('     A miss is a sight left where the gun went blind, in the picture, with the view part turned: the')
    say('     gun stopped reporting too far from the edge to tell it had left. The sight is still drawn, and')
    say('     a pull fires where it is drawn.')
    say()


def test_look_shape():
    say('5. THE EDGE-LOOK CURVE: turn asked for at each aim position (white picture, no noise, settled)')
    gun = Gun(WHITE, radius=0.5, delay=66)
    c, ok, _, _ = calibrated(gun)
    xs = list(range(0, W, 8)) + [W - 1]
    row = []
    for x in xs:
        for _ in range(200):
            s = c.frame(gun, (x, 112))
        row.append(s[LOOKX])
    say('   aim x : ' + ' '.join(f'{x:4d}' for x in xs))
    say('   turn x: ' + ' '.join(f'{v:4d}' for v in row))
    ys = list(range(0, H, 8)) + [H - 1]
    col = []
    for y in ys:
        for _ in range(200):
            s = c.frame(gun, (160, y))
        col.append(s[LOOKY])
    say('   aim y : ' + ' '.join(f'{y:4d}' for y in ys))
    say('   turn y: ' + ' '.join(f'{v:4d}' for v in col))
    check('the turn rises steadily from the middle to each edge (no step, no dip)',
          all(a <= b for a, b in zip(row, row[1:])) and all(a <= b for a, b in zip(col, col[1:])))
    check('largest step between neighbouring 8 px positions is 5 px of turn or less', max(abs(a - b) for a, b in zip(row, row[1:])) <= 5 and max(abs(a - b) for a, b in zip(col, col[1:])) <= 5,
          f'x {max(abs(a - b) for a, b in zip(row, row[1:]))}, y {max(abs(a - b) for a, b in zip(col, col[1:]))}')
    check(f'full turn is reached {FULL_X} px before the left/right edge and {FULL_Y} px before the top/bottom',
          row[xs.index(32)] == -LOOK_MAX_X and row[xs.index(280)] == 0 + LOOK_MAX_X - 0 and col[ys.index(24)] == -LOOK_MAX_Y and col[ys.index(200)] == LOOK_MAX_Y,
          f'{row[xs.index(32)]}, {row[xs.index(280)]}, {col[ys.index(24)]}, {col[ys.index(200)]}')
    check('no turn at all in the middle of the screen', row[xs.index(160)] == 0 and row[xs.index(120)] == 0 and row[xs.index(200)] == 0 and col[ys.index(112)] == 0)
    # step response: jump the aim from the middle to the edge and watch the turn
    for _ in range(300):
        c.frame(gun, (160, 112))
    trace = [c.frame(gun, (4, 112))[LOOKPX] / 256 for _ in range(150)]
    t90 = next(i for i, v in enumerate(trace) if v <= -0.9 * LOOK_MAX_X)
    say(f'   Aim jumped from the middle to the left edge: turn after 5, 10, 20, 30, 45, 60 frames = '
        + ', '.join(f'{trace[i]:.1f}' for i in (4, 9, 19, 29, 44, 59)) + f' px; 90% after {t90} frames ({t90 / 60:.2f} s).')
    check('a full turn takes between 0.3 and 1.5 s to 90% and never overshoots', 18 <= t90 <= 90 and min(trace) >= -LOOK_MAX_X, f'{t90} frames')
    # tremor in the middle of the band must not shake the view
    gun = Gun(WHITE, radius=0.5, delay=66, tremor=1.2, seed=3)
    c, ok, _, _ = calibrated(gun)
    for _ in range(200):
        c.frame(gun, (70, 112))
    turns = [c.frame(gun, (70, 112))[LOOKX] for _ in range(1800)]
    changes = sum(a != b for a, b in zip(turns, turns[1:]))
    check('with 1.2 px of tremor half way up the band, the view moves by at most 1 px and changes fewer than once a second',
          max(turns) - min(turns) <= 1 and changes < 30, f'range {max(turns) - min(turns)} px, {changes} changes in 30 s')
    say()


def test_edge_dropout(pics):
    say('6. DROPOUTS NEAR AN EDGE: the gun is still, 24-40 px from an edge, and reports nothing for 2 s')
    moved, parked, view = 0, 0, 0
    for p in ((24, 112), (295, 112), (160, 24), (160, 199), (40, 112), (280, 112), (24, 24), (295, 199)):
        for irq in (True, False):
            gun = Gun(WHITE, radius=10, delay=45, tremor=0.8, irq=irq, seed=7)
            c, ok, _, _ = calibrated(gun)
            for _ in range(240):
                s = c.frame(gun, p)
            at, turn = (s[X], s[Y]), (s[LOOKPX], s[LOOKPY])
            for _ in range(120):
                s = c.frame(gun, p, drop=True)
                moved = max(moved, abs(s[X] - at[0]), abs(s[Y] - at[1]))
                parked += s[EDGE] != 0
            view = max(view, abs(s[LOOKPX] - turn[0]), abs(s[LOOKPY] - turn[1]))
    check('the sight holds its position exactly through the dropout', moved == 0, f'moved {moved} px')
    check('it is not taken to have left the picture', parked == 0)
    check('the view holds too (within 1 px)', view <= 256, f'{view / 256:.2f} px')
    # and a gun that IS leaving: blind 30 px before the edge while moving out at 4 px a frame
    gun = Gun(WHITE, radius=10, delay=45, tremor=0.5, seed=9)
    c, ok, _, _ = calibrated(gun)
    for x in range(160, 290, 4):
        c.frame(gun, (x, 112))
    for _ in range(90):
        s = c.frame(gun, None)
    check('a gun that goes blind 30 px from the right edge while moving out is carried to the edge, view fully right',
          s[VALID] and s[X] == W - 1 - INSET and s[LOOKX] == LOOK_MAX_X, f'sight {s[X]}, turn {s[LOOKX]}, edge bits {s[EDGE]}')
    say()


def main():
    say('JUSTIFIER / 32X GUN SIMULATION  (tools/sim_gun.py; the C under test is src/lightgun/lightgun.c)')
    say(f'constants: X bias {X_BIAS}, margin {MARGIN}, park near {PARK_NEAR} / zone {PARK_ZONE}, look from {FROM_X}/{FROM_Y} full at {FULL_X}/{FULL_Y} px from the edge')
    say()
    pics = pictures()
    test_mapping()
    fits = coverage(pics)
    test_still(pics)
    test_reach(pics, fits)
    test_look_shape()
    test_edge_dropout(pics)
    say(f'{"ALL CHECKS PASSED" if not failed else "FAILED: " + "; ".join(failed)}')
    (OUT / 'report.txt').write_text('\n'.join(report) + '\n', encoding='utf-8')
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
