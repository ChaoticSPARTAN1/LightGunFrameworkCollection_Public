"""Compare aim filters for the Zapper tracker against a model of the measurement.

    python tools/filter_sim.py

What the tracker measures each frame (see src/zapper/zapper.inc): the true X
plus the gun's own timing noise, rounded down onto an 18-pixel grid whose
phase is shifted by a known amount in a 6-frame cycle. The filter has to turn
that into a steady reticle that still follows a moving hand.

Each candidate is run over the same scenarios (several noise levels, with and
without outliers) and scored on:
  still    RMS frame-to-frame movement of the reticle while the hand is still
  wander   standard deviation of the reticle about the true position, still
  bias     mean error while still (precision)
  step     frames until the reticle first comes within 8 px of a 100 px jump
  slow     mean error following a slow 20 px/s drift (must not be ignored)
  sweep    mean error following a 120 px/s sweep
The filters only use what a 6502 can do cheaply: sums over a ring of bytes.
"""
import math
import random
import statistics

DITHER = (0, 9, 3, 12, 6, 15)       # this frame's poll offset in pixels
GRID = 18


def measure(x, frame, sigma, outlier, rng):
    noise = rng.gauss(0, sigma)
    if rng.random() < outlier:
        noise += rng.choice((-1, 1)) * rng.uniform(30, 70)
    off = DITHER[frame % 6]
    # the poll that sees the light is the first one after it; report the gap's middle
    return math.floor((x + noise - off) / GRID) * GRID + off + GRID // 2


class Boxcar:
    """The original filter: mean of the last n samples, snap when the newest 6 disagree."""
    def __init__(self, n=12, snap=32):
        self.n, self.snap, self.h, self.out = n, snap, [], None

    def step(self, m):
        self.h = (self.h + [m])[-self.n:]
        out = round(sum(self.h) / len(self.h))
        if len(self.h) >= 12 and abs(round(sum(self.h[-6:]) / 6) - out) >= self.snap:
            self.h = self.h[-6:]
            out = round(sum(self.h) / 6)
        self.out = out
        return out


class Adaptive:
    """Window grows in whole dither cycles while the hand is still (6 -> max),
    drops back to one cycle when the newest cycle has moved away. Optional
    trimming of the extreme samples and a dead band on the output."""
    def __init__(self, max_n=24, snap=20, trim=True, dead=1, hold=6, spread=0.0, lead=0.0):
        self.max_n, self.snap, self.trim, self.dead, self.hold = max_n, snap, trim, dead, hold
        self.spread = spread        # snap threshold also scales with the samples' range
        self.lead = lead            # how much of a steady drift to extrapolate
        self.h, self.n, self.since, self.out = [], 6, 0, None

    def mean(self, samples):
        if self.trim and len(samples) >= 12:
            s = sorted(samples)
            samples = s[1:-1]                   # drop the lowest and the highest
        return sum(samples) / len(samples)

    def step(self, m):
        self.h = (self.h + [m])[-self.max_n:]
        if len(self.h) < 6:
            self.out = round(sum(self.h) / len(self.h))
            return self.out
        recent = sum(self.h[-6:]) / 6
        n = min(self.n, len(self.h) // 6 * 6)
        est = self.mean(self.h[-n:])
        window = self.h[-n:]
        limit = max(self.snap, (max(window) - min(window)) * self.spread)
        if n >= 12 and self.lead:               # steady drift: lean towards the newer half
            drift = sum(window[n // 2:]) / (n // 2) - sum(window[:n // 2]) / (n // 2)
            if abs(drift) * 2 >= limit / 2:
                est += drift * self.lead
        if n > 6 and abs(recent - est) >= limit:
            self.n = n = 6                      # the hand moved: forget the old position
            self.since = 0
            est = recent
        else:
            self.since += 1
            if self.since >= self.hold and self.n < self.max_n:
                self.n += 6                     # still for a whole cycle: widen by one cycle
                self.since = 0
        est = round(est)
        if self.out is None or abs(est - self.out) > self.dead:
            self.out = est
        return self.out


SCENARIOS = {
    'still': lambda t: 120.3,
    'step': lambda t: 60.0 if t < 120 else 160.0,
    'slow': lambda t: 80 + t / 3.0,             # 20 px/s
    'sweep': lambda t: 30 + (t * 2.0) % 200,    # 120 px/s, wrapping
}


def run(make, sigma, outlier, seed):
    rng = random.Random(seed)
    res = {}
    for name, path in SCENARIOS.items():
        f, outs, truth = make(), [], []
        for t in range(360):
            x = path(t)
            outs.append(f.step(measure(x, t, sigma, outlier, rng)))
            truth.append(x)
        if name == 'still':
            tail = outs[60:]
            res['still'] = math.sqrt(statistics.fmean((a - b) ** 2 for a, b in zip(tail, tail[1:])))
            res['wander'] = statistics.pstdev(tail)
            res['bias'] = statistics.fmean(tail) - truth[0]
        elif name == 'step':
            res['step'] = next((t - 120 for t in range(120, 360) if abs(outs[t] - 160) <= 8), 240)
        else:
            errs = [abs(o - x) for o, x, t in zip(outs, truth, range(360))
                    if t > 60 and not (name == 'sweep' and (t * 2.0) % 200 < 40)]
            res[name] = statistics.fmean(errs)
    return res


CANDIDATES = [
    ('boxcar 12 (the first release)', lambda: Boxcar(12)),
    ('boxcar 24', lambda: Boxcar(24)),
    ('adaptive 6-24, fixed snap 20', lambda: Adaptive(24, trim=False, dead=0)),
    ('  + trimmed', lambda: Adaptive(24, trim=True, dead=0)),
    ('  + trimmed + 1 px dead band', lambda: Adaptive(24, trim=True, dead=1)),
    ('  + trimmed, snap = max(14, range/4)', lambda: Adaptive(24, snap=14, trim=True, dead=0, spread=0.25)),
    ('  + trimmed, snap = max(14, range/2)', lambda: Adaptive(24, snap=14, trim=True, dead=0, spread=0.5)),
    ('  range/4 + half drift lead', lambda: Adaptive(24, snap=14, trim=True, dead=0, spread=0.25, lead=0.5)),
    ('adaptive 6-18, trimmed, range/4', lambda: Adaptive(18, snap=14, trim=True, dead=0, spread=0.25)),
    ('adaptive 6-12, trimmed, range/4', lambda: Adaptive(12, snap=14, trim=True, dead=0, spread=0.25)),
]
CONDITIONS = [
    ('emulator: no noise', 0.0, 0.0),
    ('good gun: sigma 4', 4.0, 0.0),
    ('typical gun: sigma 10', 10.0, 0.02),
    ('bad gun: sigma 18 + outliers', 18.0, 0.06),
]


def main():
    keys = ('still', 'wander', 'bias', 'step', 'slow', 'sweep')
    for label, sigma, outlier in CONDITIONS:
        print(f'\n{label}')
        print(f'  {"filter":<38}' + ''.join(f'{k:>8}' for k in keys))
        for name, make in CANDIDATES:
            runs = [run(make, sigma, outlier, seed) for seed in range(40)]
            row = {k: statistics.fmean(r[k] for r in runs) for k in keys}
            row['bias'] = statistics.fmean(abs(r['bias']) for r in runs)
            print(f'  {name:<38}' + ''.join(f'{row[k]:8.2f}' for k in keys))


if __name__ == '__main__':
    main()
