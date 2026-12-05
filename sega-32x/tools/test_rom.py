"""Emulator checks for build/justifier_demo.32x.

    python tools/test_rom.py

Runs the ROM in the patched PicoDrive core (see tools/emu/) with a scripted
Justifier and control pad, reads the game's state from the telemetry words the
68000 mirrors into its RAM, and saves screenshots to build/test/.

What this can and cannot show: PicoDrive's Justifier model latches the HV
counter once a frame at exactly the aimed pixel, for the blue gun only, with
no brightness test. So these checks prove the driver, the maths and the game
logic, not the behaviour of a real gun on a real CRT.
"""
from pathlib import Path
import array
import math
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from emu32x import Emulator, ROOT  # noqa: E402

ROM = ROOT / 'build/justifier_demo.32x'
OUT = ROOT / 'build/test'
TELEMETRY = 0xFF0020
SETTLE = 40                 # frames for every telemetry item to come round
MG, REVOLVER, SHOTGUN = 0, 1, 2
CALIBRATE, FREE, RANGE = 0, 1, 2

results = []
worst_ticks = 0
least_idle = 255


class Rig:
    def __init__(self, gun=True):
        self.e = Emulator(ROM, gun=gun)

    def run(self, frames=1):
        global worst_ticks, least_idle
        for _ in range(frames):
            self.e.run(1)
            pace = self.item(7)
            if self.e.frames > 120 and pace & 7:
                worst_ticks = max(worst_ticks, pace & 7)
                least_idle = min(least_idle, pace >> 4)

    def item(self, n):
        return self.e.word(TELEMETRY + n * 2) & 0xFFF

    def state(self):
        v = self.item(3)
        return {'scene': v & 3, 'mode': v >> 2 & 3, 'weapon': v >> 4 & 3, 'aim_ok': v >> 6 & 1, 'debug': v >> 7 & 1,
                'reloading': v >> 8 & 1, 'calibrated': v >> 9 & 1, 'two_guns': v >> 10 & 1, 'fresh': v >> 11 & 1,
                'present': self.item(7) >> 3 & 1}

    def gun(self):
        """Frames since the gun saw light (255 = long ago), and the edges it is taken to have left by (1 left, 2 right, 4 top, 8 bottom)."""
        v, w = self.item(10), self.item(11)
        return {'lost': v & 255, 'edge': v >> 8 & 15, 'bright': w & 7, 'no_irq': w >> 3 & 1, 'room_read': w >> 4 & 1,
                'light': w >> 5 & 1, 'room_dim': w >> 6 & 1, 'patch': w >> 7 & 1, 'resume': w >> 8 & 1, 'gone': w >> 9 & 1, 'step': w >> 10 & 3}

    def aim(self):
        return (self.item(4) & 511) - 64, (self.item(5) & 511) - 64

    def look_now(self):
        """The view's turn as of the last frame drawn (look() is the same from the slow telemetry)."""
        v = self.e.word(0xFF0048)
        return (v >> 2 & 63) - 31, (v >> 8 & 63) - 16

    def look(self):
        """How far the view is turned, pixels: (right, down)."""
        return (self.item(4) >> 9 | self.item(5) >> 9 << 3) - 31, (self.item(6) >> 6) - 16

    score = property(lambda self: self.item(0) * 10)
    shots = property(lambda self: self.item(1))
    hits = property(lambda self: self.item(2))
    ammo = property(lambda self: self.item(6) & 63)

    def tap(self, button, hold=4, after=SETTLE):
        self.e.pad = {button}
        self.run(hold)
        self.e.pad = set()
        self.run(after)

    def pull(self, hold=4, after=SETTLE):
        self.e.trigger = True
        self.run(hold)
        self.e.trigger = False
        self.run(after)

    def probe(self):
        """(kind, x, y) of a creature on the screen; kind 0 none, 1 red, 2 gold."""
        y = self.item(9)
        return y >> 10, self.item(8) - 64, (y & 0x3FF) - 64

    def shot(self, name):
        self.e.screenshot(OUT / f'{name}.png')

    def mean_brightness(self):
        total = count = 0
        for y in range(8, 216, 8):
            for x in range(8, 312, 8):
                total += sum(self.e.pixel(x, y))
                count += 3
        return total / count

    def picture(self):
        """The frame on the screen: (pixels, width), 16 bits a pixel."""
        raw, width, height = self.e.frame
        return array.array('H', raw[:width * height * 2]), width

    def inner(self):
        """Mean level of the middle of the picture (clear of the lit frame and the HUD rows)."""
        total = count = 0
        for y in range(40, 184, 8):
            for x in range(40, 284, 8):
                total += sum(self.e.pixel(x, y))
                count += 3
        return total / count

    def red_pixels(self):
        """Strongly red pixels in the middle band of the room (blood, not the HUD)."""
        n = 0
        for y in range(40, 190, 2):
            for x in range(0, 320, 2):
                r, g, b = self.e.pixel(x, y)
                n += r > 60 and r > 2.2 * g and r > 2.2 * b
        return n


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print(('ok    ' if ok else 'FAIL  ') + name + (f'  ({detail})' if detail else ''))


def test_boot(r):
    r.run(120)
    s = r.state()
    check('boots into the calibration scene', s['scene'] == CALIBRATE, str(s))
    levels = [r.mean_brightness()]
    r.shot('01_calibration')
    check('a Justifier in port 2 is detected', s['present'] == 1, str(s))
    g = r.gun()
    check("the game starts in the room's own light: the picture as drawn (level 0), no gun light, nothing added",
          g['light'] == 0 and g['bright'] == 0, str(g))
    levels = [r.mean_brightness()]
    steps = []
    for _ in range(4):
        r.tap('down')
        steps.append((r.gun()['light'], r.gun()['step']))
    check('pad DOWN leads to the gun light (for a gun that needs more than the room gives) and up through its four strengths',
          steps == [(1, 0), (1, 1), (1, 2), (1, 3)], str(steps))
    for step in range(4):                   # then the whole picture, lifted through four palettes
        r.tap('down', after=6)
        levels.append(r.mean_brightness())
    r.shot('01b_brightest_palette')
    r.run(SETTLE)
    g = r.gun()
    check('... then to the whole picture lifted by hand, levels 1 to 4', g['bright'] == 4 and g['light'] == 0, str(g))
    r.tap('down')
    g = r.gun()
    check("... and round to the room's own light: there is no automatic setting", g['bright'] == 0 and g['light'] == 0, str(g))
    r.run(6)
    check('the four lifted levels are each brighter than the last, and the round ends on the picture as drawn',
          35 < levels[0] < levels[1] < levels[2] < levels[3] < levels[4] and abs(r.mean_brightness() - levels[0]) < 2,
          'mean level of 255: ' + ', '.join(f'{v:.0f}' for v in levels))


def test_room_light():
    """The room is the gun's light: its picture, as the game shows it, must be bright wherever a gun can be aimed."""
    import re
    import numpy as np
    import gen_art
    text = (ROOT / 'build/gen/assets.h').read_text()
    at = int(re.search(r'#define DATA_ROOM (\d+)', text).group(1))
    w, h = 320 + 2 * gen_art.MARGIN_X, 224 + 2 * gen_art.MARGIN_Y
    room = np.frombuffer((ROOT / 'build/gen/data.bin').read_bytes()[at:at + w * h], np.uint8).reshape(h, w)
    words = re.search(r'asset_palette\[6\]\[256\] = \{(.*?)\n\};', text, re.S).group(1)
    pal = np.array([int(v, 16) for v in re.findall(r'0x[0-9a-f]{4}', words)[:256]])
    lum = (np.stack([pal & 31, pal >> 5 & 31, pal >> 10 & 31], -1) / 31.0 @ np.array([0.299, 0.587, 0.114]))[room]
    view = gen_art.view_mean(lum, 8)                                   # what a gun with a narrow view takes in, everywhere
    at55 = gen_art.view_mean((lum >= 0.55).astype(float), 8)
    at65 = gen_art.view_mean((lum >= 0.65).astype(float), 8)
    # The yardstick is the old, dark room lifted to palette level 4, the setting that tracked best on a console:
    # mean 0.63 of white, its dimmest views at 0.46-0.48, and 61% of views a quarter filled at 0.65. The room as
    # drawn now has to give a gun at least that everywhere, without being pale all over (it was once: mean 0.73).
    check('the room as drawn is at least as bright as the old room was at the brightest lifted level (0.63 of white), and not washed out',
          0.63 <= lum.mean() <= 0.70, f'mean {lum.mean():.2f} of white')
    check('... in every part: the dimmest stretch a narrow-view gun can be aimed at is above 0.45, and all but a fiftieth above 0.52',
          view.min() >= 0.45 and np.percentile(view, 2) >= 0.52, f'dimmest view {view.min():.2f}, 2nd centile {np.percentile(view, 2):.2f}, median {np.median(view):.2f}')
    check('99% of such views are at least a quarter filled with picture at 0.55 of white or more, and 80% of them at 0.65 or more',
          (at55 >= 0.25).mean() >= 0.99 and (at65 >= 0.25).mean() >= 0.80,
          f'{(at55 >= 0.25).mean() * 100:.1f}% a quarter filled at 0.55; {(at65 >= 0.25).mean() * 100:.1f}% at 0.65')
    check('the picture has depth: a tenth of it is below 0.57 of white and a tenth above 0.76',
          np.percentile(lum, 10) <= 0.57 and np.percentile(lum, 90) >= 0.76, f'10th centile {np.percentile(lum, 10):.2f}, 90th {np.percentile(lum, 90):.2f}')


def test_tracking(r):
    worst = 0
    bad = []
    for y in (20, 60, 112, 164, 204):
        for x in (20, 90, 160, 230, 300):
            r.e.gun = (x, y)
            r.run(SETTLE + 20)
            ax, ay = r.aim()
            err = max(abs(ax - x), abs(ay - y))
            worst = max(worst, err)
            if err > 2 or not r.state()['aim_ok']:
                bad.append(((x, y), (ax, ay)))
    check('tracked aim within 2 pixels at 25 points across the screen', not bad, f'worst error {worst} px' + (f', bad {bad[:4]}' if bad else ''))
    # a slow sweep: the filtered point must follow without falling far behind
    lag = 0
    for i in range(120):
        r.e.gun = (40 + i * 2, 60 + i)
        r.run(1)
    r.run(SETTLE)
    ax, ay = r.aim()
    lag = max(abs(ax - 278), abs(ay - 179))
    check('aim settles on the end of a sweep', lag <= 2, f'{lag} px off')
    r.e.gun = None
    r.run(2 * SETTLE)                        # (each telemetry item comes round once in SETTLE frames)
    s, g = r.state(), r.gun()
    check('a gun that stops reporting keeps its sight where it was, marked as stale',
          s['aim_ok'] and not s['fresh'] and r.aim() == (ax, ay) and g['lost'] > 30 and g['edge'] == 0, f'{s}, {g}, {r.aim()}')
    r.e.gun = (160, 112)
    r.run(SETTLE)
    check('aim is picked up again', r.state()['aim_ok'])


def test_calibration(r):
    r.e.gun = (166, 108)                    # a gun that reads 6 right, 4 high of the cross
    r.run(SETTLE)
    r.pull(after=10)
    r.shot('02_calibrated')
    r.run(90)
    s = r.state()
    check('a shot at the cross calibrates and moves on to free aim', s['calibrated'] and s['scene'] == FREE, str(s))
    r.e.gun = (106, 148)
    r.run(SETTLE + 20)
    check('the correction is applied to later readings', r.aim() == (100, 152), str(r.aim()))
    r.tap('y')
    check('pad Y returns to calibration', r.state()['scene'] == CALIBRATE)
    r.tap('b')
    r.run(20)
    check('pad B clears the correction', not r.state()['calibrated'] and r.aim() == (106, 148), str(r.aim()))
    r.tap('start')
    check('pad START skips calibration', r.state()['scene'] == FREE)


def test_fire_modes(r):
    r.e.gun = (150, 96)
    r.run(SETTLE)
    s = r.state()
    check('starts with the machine gun in single fire', s['weapon'] == MG and s['mode'] == 0, str(s))
    r.e.peak = 0
    before = r.shots
    r.pull(hold=60)
    check('single: a long pull fires one shot', r.shots - before == 1, f'{r.shots - before}')
    check('firing makes sound', r.e.peak > 2000, f'peak {r.e.peak}')
    r.tap('c')
    check('pad C selects full auto', r.state()['mode'] == 1)
    before = r.shots
    r.e.trigger = True
    r.run(30)
    r.shot('03_machine_gun_firing')
    r.run(30)
    r.e.trigger = False
    r.run(SETTLE)
    n = r.shots - before
    check('full auto: 60 frames held fires 12 or 13 shots (one every 5)', n in (12, 13), f'{n}')
    r.e.start = True                         # the gun's own START, tapped
    r.run(6)
    r.e.start = False
    r.run(SETTLE)
    check('gun START tap selects semi+auto', r.state()['mode'] == 2)
    before = r.shots
    r.pull(hold=6)
    check('semi+auto: a short pull fires one shot', r.shots - before == 1, f'{r.shots - before}')
    before = r.shots
    r.pull(hold=70)
    n = r.shots - before
    check('semi+auto: a held trigger turns automatic', 8 <= n <= 13, f'{n}')
    r.tap('c')
    check('fire mode wraps back to single', r.state()['mode'] == 0)


def empty(r, pulls):
    for _ in range(pulls):
        r.pull(hold=4, after=36)


def test_weapons(r):
    r.e.gun = (150, 96)
    # machine gun: run the belt out in full auto
    r.tap('c')
    r.e.trigger = True
    saw_reload = False
    for _ in range(300):
        r.run(1)
        if r.state()['reloading']:
            saw_reload = True
            break
    r.e.trigger = False
    r.run(8)
    r.shot('04_machine_gun_reload')
    check('machine gun reloads when the belt runs out', saw_reload)
    r.run(200)
    check('machine gun has 40 rounds after reloading', r.ammo == 40 and not r.state()['reloading'], f'{r.ammo}')
    r.tap('c')
    r.tap('c')                               # back to single
    r.tap('b')
    check('pad B selects the revolver', r.state()['weapon'] == REVOLVER and r.ammo == 6, f'{r.state()} ammo {r.ammo}')
    r.shot('05_revolver')
    before = r.shots
    empty(r, 6)
    check('revolver fires six shots, then reloads', r.shots - before == 6 and r.state()['reloading'], f'{r.shots - before}')
    r.run(10)
    r.shot('06_revolver_reload')
    r.run(200)
    check('revolver has 6 rounds after reloading', r.ammo == 6 and not r.state()['reloading'], f'{r.ammo}')
    for x in range(180, 292, 4):             # swing out past the right edge: a shot off the screen changes weapon
        r.e.gun = (x, 96)
        r.run(1)
    r.e.gun = None
    r.run(30)
    r.pull()
    r.e.gun = (150, 96)
    r.run(SETTLE + 30)
    check('a shot off the screen selects the next weapon (shotgun)', r.state()['weapon'] == SHOTGUN and r.ammo == 2, f'{r.state()}')
    r.e.trigger = True
    r.run(4)
    r.shot('07_shotgun_firing')
    r.e.trigger = False
    r.run(40)
    r.pull(after=30)
    r.shot('08_shotgun_reload')
    check('shotgun fires two shells, then reloads', r.state()['reloading'] or r.ammo == 2)
    r.run(200)
    check('shotgun has 2 shells after reloading', r.ammo == 2 and not r.state()['reloading'], f'{r.ammo}')
    r.tap('b')
    check('weapons wrap back to the machine gun', r.state()['weapon'] == MG)


def kill(r, want, frames=1500):
    """Shoot a creature of the wanted kind with the revolver; the score change, or None.
    While only the other kind is about, shoot those: a new one (one in six is gold)
    only arrives when there is room."""
    for _ in range(frames):
        r.run(1)
        kind, x, y = r.probe()
        if not kind or r.state()['reloading']:
            continue
        r.e.gun = (x, y)
        r.run(6)
        seen = kind
        kind, x2, y2 = r.probe()
        if kind != seen:
            continue
        # lead it: the shot lands about nine frames after this second sighting, and the gold ones are quick
        x, y = (x2 + (x2 - x) * 3 // 2, y2 + (y2 - y) * 3 // 2) if abs(x2 - x) < 20 and abs(y2 - y) < 20 else (x2, y2)
        r.e.gun = (x, y)
        before = r.score
        r.run(4)
        r.pull(hold=4, after=SETTLE)
        if r.score != before and kind == want:
            return r.score - before
        if r.score == before and '-v' in sys.argv:
            print(f'   kill({want}) missed at {x},{y}: aim {r.aim()}, {r.state()}, ammo {r.ammo}, view {r.look()}')
    return None


def test_range(r):
    r.tap('b')                               # revolver: one exact shot kills
    r.e.start = True                         # the gun's START, held, changes scene
    r.run(60)
    r.e.start = False
    r.run(SETTLE)
    s = r.state()
    check('gun START held moves to the target range', s['scene'] == RANGE and s['mode'] == 0, str(s))
    r.run(120)
    clean = r.red_pixels()
    r.shot('09_range')
    gained = kill(r, 1)
    check('a red creature scores 10', gained == 10, f'{gained}')
    r.run(20)
    r.shot('10_range_kill')
    check('hits are counted', r.hits >= 1 and r.shots >= r.hits, f'{r.hits} of {r.shots}')
    for _ in range(3):                       # (a red one drifting in front can take the bullet)
        gained = kill(r, 2, frames=6000)
        if gained == 100:
            break
    check('a gold creature scores 100', gained == 100, f'{gained}')
    r.shot('11_range_gold')
    # a miss costs nothing and scores nothing
    r.e.gun = (6, 200)
    r.run(SETTLE)
    for _ in range(40):                      # (the kills above may have emptied the cylinder)
        if not r.state()['reloading']:
            break
        r.run(10)
    before = (r.score, r.shots, r.ammo)
    r.pull()
    check('a miss counts a shot and no score', r.score == before[0] and r.shots == before[1] + 1, f'score, shots, rounds {before} -> {(r.score, r.shots, r.ammo)}')
    # the mess stays: with the shotgun in full auto, make plenty, then wait
    r.tap('b')
    for i in range(400):
        kind, x, y = r.probe()
        if kind:
            r.e.gun = (x, y)
            r.run(4)
            r.e.trigger = not r.e.trigger
        r.run(3)
        if i % 40 == 39:                     # worst cases for the frame time: aim at the bottom edge, then off the screen
            r.e.gun = (160, 220)
            r.run(8)
            r.e.gun = None
            r.run(8)
    r.e.trigger = False
    r.shot('12_range_gore')
    r.e.gun = None
    r.run(600)
    stains = r.red_pixels()
    r.shot('13_range_stains')
    check('blood stays on the room after ten quiet seconds', stains > clean + 150, f'{clean} red pixels before, {stains} after')
    b = r.mean_brightness()
    check('the room is not blacked out by the gore', b > 35, f'mean level {b:.0f} of 255')


def test_sticky(r):
    """The sight never blinks out: still gun, long dropouts, every edge and corner."""
    r.e.gun = (200, 90)
    r.run(SETTLE + 20)
    bad = []
    for i in range(120):                     # 20 seconds, not moving at all
        r.run(10)
        s = r.state()
        if not (s['aim_ok'] and s['fresh']) or r.aim() != (200, 90):
            bad.append((i, s['aim_ok'], s['fresh'], r.aim()))
    check('a gun held perfectly still keeps its sight for 20 seconds', not bad, str(bad[:3]))
    r.e.gun = None
    bad = []
    for i in range(120):                     # 20 seconds with no light at all
        r.run(10)
        if not r.state()['aim_ok'] or r.aim() != (200, 90):
            bad.append((i, r.state()['aim_ok'], r.aim()))
    # a held sight is orange, a reading one cyan: a frozen sight must not look like a tracking one
    orange = lambda x, y: r.e.pixel(x, y)[0] > 200 and r.e.pixel(x, y)[2] < 100
    cyan = lambda x, y: r.e.pixel(x, y)[2] > 140 and r.e.pixel(x, y)[0] < 140
    check('with no light for 20 seconds the sight is still drawn where it was, in the held colour', not bad and orange(200, 90), f'{bad[:3]}, pixel {r.e.pixel(200, 90)}')
    r.shot('19_sight_kept')
    before = r.mean_brightness()
    r.tap('a')
    g = r.gun()
    check("pad A in the game changes nothing in the room's own light (it only says what is chosen)",
          g['bright'] == 0 and g['light'] == 0 and abs(r.mean_brightness() - before) < 12, f"{g}, mean level {before:.0f} -> {r.mean_brightness():.0f}")
    r.run(160)                               # (its line goes away again)
    r.e.gun = (200, 90)
    r.run(SETTLE)
    check('the sight goes back to the reading colour when the gun sees light again', cyan(200, 90) and r.aim() == (200, 90), f'pixel {r.e.pixel(200, 90)}')
    bad = []
    for x, y in ((0, 112), (319, 112), (160, 0), (160, 223), (0, 0), (319, 0), (0, 223), (319, 223)):
        r.e.gun = (x, y)
        r.run(SETTLE + 20)
        ax, ay = r.aim()
        s = r.state()
        if not (s['aim_ok'] and s['fresh']) or max(abs(ax - x), abs(ay - y)) > 2 or not cyan(x, y):
            bad.append(((x, y), (ax, ay), s['aim_ok'], s['fresh'], r.e.pixel(x, y)))
        if (x, y) == (319, 223):
            r.shot('19b_sight_in_corner')
    check('the sight reaches all four edges and all four corners (within 2 px) and is drawn there', not bad, str(bad[:3]))
    # a dropout near an edge: still gun, 30 px in, three seconds of nothing
    r.e.gun = (30, 112)
    r.run(SETTLE + 60)
    look = r.look()
    r.e.gun = None
    r.run(180)
    g = r.gun()
    check('a still gun 30 px from an edge that stops reporting holds its sight and the view', r.aim() == (30, 112) and g['edge'] == 0 and r.look() == look,
          f'{r.aim()}, {g}, view {look} -> {r.look()}')
    # a gun that swings out past the right edge: the last reading is well short of it. The room is bright there,
    # so the light going out means the gun left. (A creature drifting under the sight would hold it instead,
    # as anything dark does: another height is tried then.)
    def swing_out(y):
        r.e.gun = (160, y)
        r.run(SETTLE)
        for x in range(180, 292, 4):
            r.e.gun = (x, y)
            r.run(1)
        r.e.gun = None
        r.run(SETTLE + 40)
    for y in (112, 70, 150):
        swing_out(y)
        g, s = r.gun(), r.state()
        if g['edge'] & 2:
            break
    check("in the room's own light a gun that goes dark 30 px short of the right edge while swinging out is carried to the edge (parked 10 px inside it)",
          s['aim_ok'] and r.aim()[0] == 309 and g['edge'] & 2 and g['bright'] == 0 and not g['light'] and r.look()[0] == 31, f'{r.aim()}, {g}, view {r.look()}')
    r.shot('19c_parked_right')
    weapon, shots = s['weapon'], r.shots
    r.pull()
    s, g = r.state(), r.gun()
    check('a pull after leaving by an edge is a shot off the screen: next weapon, no shot',
          s['weapon'] == (weapon + 1) % 3 and r.shots == shots, f'{s}, {g}')
    r.e.gun = (160, 100)
    r.run(SETTLE)
    r.tap('b')
    r.tap('b')                               # back to the weapon it had


def test_blind_shot(r):
    """Pulls while the gun reports nothing: the shot goes where the sight is, and
    the picture is never touched (no brightening, no white frame)."""
    r.e.gun = (150, 100)
    r.run(SETTLE)
    while r.state()['reloading']:
        r.run(10)
    r.run(SETTLE)
    level = r.mean_brightness()
    weapon, before = r.state()['weapon'], r.shots
    r.e.gun = None
    r.run(8)
    r.pull()
    check('a pull a moment after the light is lost fires at the held aim', r.shots == before + 1 and r.state()['weapon'] == weapon, f'{r.shots - before} shots')
    r.run(120)                               # reloads if that emptied it
    while r.state()['reloading']:
        r.run(10)
    before = r.shots
    r.e.trigger = True
    white = bright = 0
    for frame in range(16):
        r.run(1)
        if frame == 4:
            r.e.trigger = False
        if all(min(r.e.pixel(x, y)) > 240 for x, y in ((20, 20), (300, 30), (160, 112), (40, 200), (280, 210))):
            white += 1
    r.run(SETTLE)
    s, g = r.state(), r.gun()
    check('a pull after seconds of darkness in the picture still fires where the sight is, and keeps the weapon',
          r.shots == before + 1 and s['weapon'] == weapon and s['aim_ok'] and r.aim() == (150, 100), f'shots {before} -> {r.shots}, {s}, {r.aim()}')
    check('no white frame is shown', white == 0, f'{white} white fields')
    r.e.gun = (150, 100)
    r.run(SETTLE)
    check('the picture is exactly as it was: nothing adjusts it but the player', g['bright'] == 0 and abs(r.mean_brightness() - level) < 12,      # (dark creatures wander over a bright room; one level of lift is about 20)
          f'level {g["bright"]}, mean {level:.0f} -> {r.mean_brightness():.0f}')


def test_debug(r):
    r.e.gun = (200, 80)
    r.tap('x')
    check('pad X shows the debug read-out', r.state()['debug'])
    r.shot('14_debug')
    r.tap('x')
    r.tap('z')
    check('pad Z turns the second (pink) gun on', r.state()['two_guns'])
    r.run(60)
    check('the blue gun still tracks while the guns alternate', r.state()['aim_ok'] and max(abs(r.aim()[0] - 200), abs(r.aim()[1] - 80)) <= 2, str(r.aim()))
    r.tap('z')


def test_reset(r):
    r.e.reset()
    r.run(200)
    s = r.state()
    check('console reset restarts the demo', s['scene'] == CALIBRATE and r.mean_brightness() > 40, str(s))


def test_pad_only():
    r = Rig(gun=False)
    r.run(120)
    check('boots with nothing in port 2', r.state()['scene'] == CALIBRATE and not r.state()['aim_ok'])
    r.run(SETTLE)
    check('an empty port 2 is reported as no gun', r.state()['present'] == 0, str(r.state()))
    r.shot('15_no_gun')
    r.tap('start')
    r.run(SETTLE)
    g = r.gun()
    check('with no gun seen yet nothing is added to the picture to look for one', not g['light'] and not g['patch'] and g['bright'] == 0, str(g))
    r.e.pad = {'right', 'down'}
    r.run(30)
    r.e.pad = set()
    r.run(SETTLE)
    ax, ay = r.aim()
    check('the control pad steers a stand-in aim point', r.state()['aim_ok'] and ax > 180 and ay > 130, f'{ax},{ay}')
    before = r.shots
    r.tap('a')
    check('pad A fires at it', r.shots == before + 1)
    r.shot('15_pad_only')


def test_by_hand():
    """What the player can do in play: nothing to the picture (in the room's own light), and a quick way back to
    calibration, where the room-light test is. Then the two older ways, chosen by hand."""
    r = Rig()
    r.run(120)
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull(after=6)
    r.shot('22_room_light_test')
    box = [r.e.pixel(x, y) for x, y in ((110, 80), (111, 81), (200, 140), (201, 141))]
    r.run(100)
    s, g = r.state(), r.gun()
    check("after the calibration shot the box becomes a flat field as bright as the room mostly is, then one as dim as its dimmest stretch; the gun reads both, and nothing is changed",
          s['scene'] == FREE and g['room_read'] and not g['room_dim'] and not g['light'] and g['bright'] == 0
          and len(set(box)) == 1 and 110 < min(box[0]) and max(box[0]) < 230, f'{s}, {g}, box {box[0]}')
    r.e.gun = (200, 90)
    r.run(SETTLE + 20)
    seen = []
    for button in ('a', 'a', 'mode'):
        r.tap(button)
        seen.append((r.gun()['light'], r.gun()['step'], r.gun()['bright']))
    r.shot('20_room_light_note')
    check("pad A and pad MODE in the game change nothing in the room's own light", seen == [(0, 0, 0)] * 3, str(seen))
    # the quick way back to calibration, from the gun: START held and a pull
    r.e.start = True                         # (held alone it changes scene: to the range)
    r.run(60)
    r.e.start = False
    r.run(SETTLE)
    r.e.gun = (120, 100)
    r.run(SETTLE)
    r.pull()
    r.pull()
    s = r.state()
    shots, mode, weapon = r.shots, s['mode'], s['weapon']
    r.e.start = True
    r.run(6)
    r.e.trigger = True
    r.run(4)
    r.e.trigger = False
    r.run(20)
    r.e.start = False
    r.run(SETTLE)
    s, g = r.state(), r.gun()
    check('gun START held and a pull of the trigger goes to the calibration screen: no shot, no change of fire mode or weapon, and the pull is not taken as the shot at the cross',
          shots == 2 and s['scene'] == CALIBRATE and g['resume'] and s['mode'] == mode and s['weapon'] == weapon and r.aim() == (120, 100), f'{s}, {g}, shots {shots} -> {r.shots}, aim {r.aim()}')
    r.shot('23_recalibrate')
    r.e.gun = (164, 110)                     # this time the gun reads 4 right, 2 high of the cross
    r.run(SETTLE)
    r.pull(after=1)
    r.e.gun = None                           # ... and nothing at all of the room-light field
    r.run(30)
    r.shot('22b_room_light_not_read')
    r.run(80)
    s, g = r.state(), r.gun()
    r.e.gun = (104, 148)
    r.run(SETTLE + 20)
    check('... and after the shot at the cross the game is back where it was, with the score as it stood and the new correction',
          s['scene'] == RANGE and not g['resume'] and r.shots == shots and r.aim() == (100, 150), f'{s}, {g}, shots {r.shots}, aim {r.aim()}')
    check('a gun that reads neither room-light field is told so, and still nothing is added to the picture by the game',
          g['room_dim'] and not g['room_read'] and not g['light'] and g['bright'] == 0, str(g))
    r.shot('22c_room_light_not_read_note')
    r.tap('y')
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull(after=9)
    r.e.gun = None                           # the usual field read, the dim one not
    r.run(100)
    g = r.gun()
    r.e.gun = (104, 148)
    r.run(SETTLE)
    check('a gun that reads the usual field and not the dim one is told that the dimmest of the room was not read',
          g['room_read'] and g['room_dim'] and r.state()['scene'] == RANGE, str(g))
    r.tap('y')
    s, g = r.state(), r.gun()
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull(after=8)
    r.run(100)
    check('pad Y does the same from the pad', s['scene'] == CALIBRATE and g['resume'] and r.state()['scene'] == RANGE and r.shots == shots and r.gun()['room_read'],
          f'{s}, {g}, then {r.state()}, {r.gun()}, shots {r.shots}')
    r.e.start = True
    r.run(60)
    r.e.start = False
    r.run(SETTLE)
    check('gun START held alone still moves on to the next scene', r.state()['scene'] == CALIBRATE and not r.gun()['resume'], f'{r.state()}, {r.gun()}')
    # the two older ways, by hand: the gun light ...
    r.tap('down')
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull()
    r.run(100)
    r.e.gun = (200, 90)
    r.run(SETTLE + 20)
    steps = [(r.gun()['light'], r.gun()['step'], r.gun()['bright'])]
    for i in range(4):
        r.tap('a')
        steps.append((r.gun()['light'], r.gun()['step'], r.gun()['bright']))
        if i == 2:
            r.shot('20b_gun_light_strongest')
    check('with the gun light chosen on the calibration screen, pad A in the game goes up through its strengths and round to the faintest',
          steps == [(1, 0, 0), (1, 1, 0), (1, 2, 0), (1, 3, 0), (1, 0, 0)], str(steps))
    # ... and the whole picture lifted
    r.tap('y')
    for _ in range(4):
        r.tap('down')
    g = r.gun()
    r.tap('start')
    r.e.gun = (200, 90)
    r.run(SETTLE + 20)
    steps = [(g['light'], g['bright'])]
    for i in range(4):
        r.tap('a')
        steps.append((r.gun()['light'], r.gun()['bright']))
    check('with a lifted picture chosen there, pad A in the game steps its level, 1 to 4 and round to 1: never by itself, and never back into the gun light',
          steps == [(0, 1), (0, 2), (0, 3), (0, 4), (0, 1)], str(steps))


def to_game(r, light):
    """Boot, choose the gun light (by hand) or stay in the room's own light, calibrate, and wait in the first scene."""
    r.run(120)
    if light:
        r.tap('down')
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull()
    r.run(100)


def watch(r, frames, trigger=0):
    """Run and return (highest, lowest) level of the middle of the picture; the trigger is held for the first few fields if asked."""
    levels = []
    r.e.trigger = trigger > 0
    for f in range(frames):
        r.run(1)
        if f + 1 == trigger:
            r.e.trigger = False
        levels.append(r.inner())
    return max(levels), min(levels), levels


def test_gun_light():
    """The gun light, for a gun that needs more than the room gives and a player who chooses it: lit only under the
    gun's aim, never changed by the game, and nothing drawn round the edge of the picture below its last strength."""
    global least_idle
    # the strength test that follows the calibration shot
    r = Rig()
    r.run(120)
    for _ in range(3):
        r.tap('down')                        # the gun light, strength 3, chosen by hand; the test should find better
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull(after=8)
    r.shot('22d_strength_test')
    stripes = [sum(r.e.pixel(120, y)) for y in range(80, 90)]
    r.run(100)
    s, g = r.state(), r.gun()
    check('with the gun light chosen, the box turns into dim striped test fields after the calibration shot, and the faintest the gun reads becomes the strength',
          s['scene'] == FREE and g['light'] and g['step'] == 0 and max(stripes) > 150 and min(stripes) < 60, f'{s}, {g}, box rows {stripes}')
    r = Rig()
    r.run(120)
    r.tap('down')
    r.e.gun = (160, 112)
    r.run(SETTLE)
    r.pull(after=1)
    r.e.gun = None                           # a gun that reads none of the test fields
    r.run(110)
    g = r.gun()
    check('a gun that reads none of the test fields gets the strong, wide light proven on the console', r.state()['scene'] == FREE and g['step'] == 3, str(g))
    r.run(SETTLE)
    g = r.gun()
    painted = all(min(r.e.pixel(x, y)) > 150 for x, y in ((4, 112), (160, 4), (315, 112), (160, 219), (8, 8), (4, 113)))
    words = sum(sum(r.e.pixel(x, y)) < 300 for y in range(8, 15) for x in range(200, 262))
    r.shot('21e_painted_frame')
    check('... and at that strength the frame for a gun off the screen is the painted one proven with it, the shot counter dark on it',
          g['gone'] and painted and words > 60, f'{g}, {words} dark pixels in the counter row')
    plain = Rig()                            # the same run in the room's own light, to compare with
    to_game(plain, False)
    plain.e.gun = (200, 90)
    plain.run(200)                           # (long enough for the view to stop turning)
    p = plain.gun()
    b, _ = plain.picture()
    plain.e.gun = None
    plain.run(60 + SETTLE)
    plain_inner = plain.inner()
    lit = Rig()                              # (one emulator at a time: this replaces the other)
    to_game(lit, True)
    lit.e.gun = (200, 90)
    lit.run(SETTLE)
    lit.tap('a')
    lit.tap('a')                             # strength 3 by hand: on a room this bright the faint ones lift only what is dark
    lit.run(200)
    g = lit.gun()
    check('in the game the gun light is on and the picture is at its own level', lit.state()['scene'] == FREE and g['light'] and g['patch'] and not g['gone']
          and g['bright'] == 0 and g['step'] == 2 and not p['light'] and p['bright'] == 0, f'{g}, plain {p}')
    lit.shot('21_gun_light')
    a, width = lit.picture()
    level = lambda v: (v >> 11) * 2 + (v >> 5 & 63) + (v & 31) * 2
    # The light is drawn on every other line, so one picture shows it by itself: under the aim the lit lines stand
    # above the lines between them, and away from the aim the two sets of lines are alike. (Comparing two pictures
    # would not do: the creatures wander and the weapon turns with the aim.) The room's own light, measured well
    # away from the aim, is that of the run without the gun light.
    def lines(picture, inside):
        sums, counts = [0, 0], [0, 0]
        for y in range(224):
            for x in range(width):
                if inside(math.hypot(x - 200, y - 90)):
                    sums[y & 1] += level(picture[y * width + x])
                    counts[y & 1] += 1
        return sums[0] / counts[0], sums[1] / counts[1]
    disc = lines(a, lambda d: 4 < d <= 18)                      # (not the sight itself)
    ring = lines(a, lambda d: 40 < d <= 70)
    far, far_plain = lines(a, lambda d: d > 40), lines(b, lambda d: d > 40)
    gain, stray = abs(disc[0] - disc[1]), abs(ring[0] - ring[1])
    drift = abs(sum(far) - sum(far_plain)) / 2
    check('the gun light lifts every other line of a disc round the aim; the rest is the picture as drawn',
          gain > 8 and stray < 3 and drift < 8,
          f'under the aim the lit lines stand {gain:.0f} of 189 above the others; 40 to 70 px away the two sets of lines differ by {stray:.1f}; '
          f'beyond 40 px the picture is {sum(far) / 2:.0f} against {sum(far_plain) / 2:.0f} without the light (creatures wander)')
    base = lit.inner()
    step = g['step']
    # The gun stops reporting in the open. For all the game can know it has been aimed away (that is how
    # the weapon is changed): nothing may be done to the picture or to the light on the strength of that.
    lit.e.gun = None
    levels = []
    for _ in range(60):
        lit.run(1)
        levels.append(lit.inner())
    lit.run(SETTLE)
    g = lit.gun()
    check('a gun that goes dark in the open costs the picture nothing: it is not lifted, not flashed white, and the light is no stronger',
          max(levels) < base + 20 and g['bright'] == 0 and g['step'] == step, f'middle of the picture {base:.0f}, at most {max(levels):.0f} of 255 after; {g}')
    c, _ = lit.picture()
    band = [(x, y) for y in range(0, 224) for x in range(0, 320, 3) if (x < 16 or x >= 304 or y < 16 or y >= 208) and not (y < 30 and x >= 196) and y < 190]
    changed = sum(c[y * width + x] != b[y * width + x] for x, y in band) / len(band)
    check('... after a third of a second it is taken to be off the screen, with the patch left under the held sight; and nothing is drawn round the edge of the picture: no glow, no lines, no border',
          g['gone'] and g['patch'] and changed < 0.04 and abs(lit.inner() - plain_inner) < 20,
          f'{g}; {changed * 100:.1f}% of the edge differs from the plain picture (the creatures); middle {lit.inner():.0f} against {plain_inner:.0f}')
    lit.shot('21b_gun_off_screen')
    s = lit.state()
    weapon, shots = s['weapon'], lit.shots
    seen = []
    for _ in range(4):
        high, low, _ = watch(lit, SETTLE + 20, trigger=4)
        seen.append((lit.state()['weapon'], lit.shots - shots, round(high)))
    check('while it is taken to be off the screen every pull is a shot off the screen (next weapon, nothing fired), and none of them touches the picture',
          all(seen[i][:2] == ((weapon + 1 + i) % 3, 0) for i in range(4)) and max(v[2] for v in seen) < base + 20 and lit.gun()['step'] == step,
          f'weapon, shots, peak level: {seen}; {lit.gun()}')
    lit.run(SETTLE)
    lit.e.gun = (100, 150)
    lit.run(SETTLE + 20)
    g, s = lit.gun(), lit.state()
    check('aimed back at the screen the gun is picked up off the room and the light follows it again',
          g['patch'] and not g['gone'] and s['aim_ok'] and s['fresh'] and lit.aim() == (100, 150), f'{g}, {s}, {lit.aim()}')
    while lit.state()['reloading']:
        lit.run(10)
    weapon, shots = lit.state()['weapon'], lit.shots
    lit.e.gun = None
    lit.run(8)
    lit.pull(after=2)
    lit.run(SETTLE)
    check('a pull a moment after the light is lost still fires at the held aim', lit.shots == shots + 1 and lit.state()['weapon'] == weapon, f'shots {shots} -> {lit.shots}, {lit.state()}')
    # out past the right edge: that is leaving, and needs no search
    lit.run(60)
    lit.e.gun = (160, 112)
    lit.run(SETTLE + 20)
    base = lit.inner()
    for x in range(180, 318, 6):
        lit.e.gun = (x, 112)
        lit.run(1)
    lit.e.gun = None
    high, low, _ = watch(lit, SETTLE + 40)
    g = lit.gun()
    check('a gun taken off the screen by an edge is taken to be off it at once: no patch, and the picture is left alone',
          g['gone'] and not g['patch'] and high < base + 30 and g['step'] == step, f'{g}, peak level {high:.0f} against {base:.0f}')
    weapon, shots = lit.state()['weapon'], lit.shots
    lit.pull()
    check('... and a pull there changes weapon', lit.state()['weapon'] == (weapon + 1) % 3 and lit.shots == shots, f'{lit.state()}')
    lit.e.gun = (300, 112)
    lit.run(SETTLE + 20)
    g = lit.gun()
    check('... and it is picked up again as it comes back in over the edge', g['patch'] and not g['gone'] and lit.state()['fresh'] and abs(lit.aim()[0] - 300) <= 2, f'{g}, {lit.aim()}')
    # back and forth over the edge, again and again, as in play: the picture and the light must stay as they are
    peaks = []
    for _ in range(6):
        for x in range(300, 318, 6):
            lit.e.gun = (x, 112)
            lit.run(1)
        lit.e.gun = None
        peaks.append(round(watch(lit, SETTLE, trigger=4)[0]))
        lit.e.gun = (312, 112)                   # seen at the edge for an instant, then nothing
        lit.run(2)
        lit.e.gun = None
        peaks.append(round(watch(lit, 30)[0]))
        lit.e.gun = (300, 112)
        lit.run(12)
    g = lit.gun()
    check('six trips off the screen and back, with a pull each time and a glimpse of the edge on the way: the picture is never lifted and the light is no stronger',
          max(peaks) < base + 40 and g['step'] == step and g['bright'] == 0,     # (the view turns at the edge and the weapon flashes)
          f'{g}, peak levels {peaks} against {base:.0f} looking straight ahead')
    lit.e.gun = None
    lit.run(SETTLE + 20)
    g = lit.gun()
    lit.tap('right')
    after = lit.gun()
    check('a touch of the control pad does not put the gun light out', g['gone'] and after['gone'] and after['light'], f'{g} -> {after}')
    lit.e.gun = (50, 80)
    lit.run(SETTLE + 20)
    g = lit.gun()
    check('... and the gun takes the aim back', g['patch'] and not g['gone'] and lit.aim() == (50, 80), f'{g}, {lit.aim()}')
    lit.tap('x')                             # the debug read-out, right under the aim
    lit.shot('21d_light_on_readout')
    panel = max(max(lit.e.pixel(x, y)) for x in (44, 50, 56) for y in (71, 72, 73))
    check('the debug read-out does not cover the gun light', lit.state()['debug'] and panel > 40, f'brightest of the panel between its rows: {panel} of 255')
    lit.tap('x')
    lit.e.gun = (160, 112)
    lit.run(SETTLE)
    # the busiest picture with the light on: gore, the shotgun, the patch at the bottom edge and the frame
    lit.e.start = True
    lit.run(60)
    lit.e.start = False
    lit.run(SETTLE)
    while lit.state()['weapon'] != SHOTGUN:
        lit.tap('b')
    lit.tap('c')
    kept, least_idle = least_idle, 255
    aimed = away = 255
    for i in range(300):
        kind, x, y = lit.probe()
        if kind:
            lit.e.gun = (x, y)
            lit.run(4)
            lit.e.trigger = not lit.e.trigger
        lit.run(3)
        if i % 40 == 39:
            lit.e.gun = (160, 220)
            lit.run(8)
            aimed, least_idle = min(aimed, least_idle), 255
            lit.e.gun = None
            lit.run(40)
            away, least_idle = min(away, least_idle), 255
    lit.e.trigger = False
    aimed = min(aimed, least_idle)
    least_idle = min(kept, aimed, away)
    lit.shot('21c_gun_light_range')
    check('the range with gore and the gun light still draws every frame in time', lit.state()['scene'] == RANGE and worst_ticks == 2,
          f'worst {worst_ticks} vblanks; least spare time {aimed} while aiming, {away} with the gun off the screen (notes up)')


def trace_look(r, frames, every=4):
    out = []
    for _ in range(frames // every):
        r.run(every)
        out.append(r.look_now())
    return out


def test_look(r):
    """Aiming towards an edge turns the view that way, smoothly; it comes back with the aim."""
    r.e.gun = (160, 100)
    r.run(SETTLE + 60)
    check('view is straight ahead while the aim is in the middle', r.look() == (0, 0), str(r.look()))
    strip = lambda: [r.e.pixel(x, 60) for x in range(216, 312, 3)]     # (a stretch of the right wall: one pixel can be the same colour after the turn)
    ahead = strip()
    r.e.gun = (60, 100)                      # part of the way into the band: part of the turn
    r.run(120)
    part = r.look()
    check('aiming part of the way to the left edge turns the view part of the way', -30 < part[0] < -8 and part[1] == 0, str(part))
    r.e.gun = (160, 100)
    r.run(120)
    r.e.gun = (3, 100)
    xs = [x for x, _ in trace_look(r, 120)]
    steps = [abs(a - b) for a, b in zip([0] + xs, xs)]
    check('aiming at the left edge turns the view left to its limit: steadily, no jump, no overshoot',
          xs[-1] == -31 and all(a >= b for a, b in zip(xs, xs[1:])) and max(steps) <= 8 and xs[0] > -16, f'{xs[:12]}, largest step {max(steps)} px in 4 frames')
    check('the picture moved with the turn', strip() != ahead)
    r.shot('16_look_left')
    # a shot while turned: the hole must appear under the aim, not where it would be straight ahead.
    # The revolver, which has no spread; and up to three places, since a creature drifting past takes the bullet.
    r.tap('b')
    for spot in ((24, 140), (24, 152), (30, 128)):
        patch = lambda: [r.e.pixel(spot[0] + dx, spot[1] + dy) for dy in range(-4, 5) for dx in range(-4, 5)]
        r.e.gun = (24, 96)                   # same turn, sight clear of the spot
        r.run(SETTLE)
        turned = r.look()
        before = patch()
        r.e.gun = spot
        r.run(SETTLE)
        r.pull()
        r.e.gun = (24, 96)
        r.run(SETTLE)
        changed = sum(a != b for a, b in zip(before, patch()))
        if changed >= 4:
            break
    check('a bullet hole lands under the aim while the view is turned', turned == (-31, 0) and r.look() == turned and changed >= 4, f'view {turned}, {changed} of 81 pixels changed at {spot}')
    r.tap('b')
    r.tap('b')                               # back to the machine gun
    r.e.gun = (160, 100)
    back = trace_look(r, 160)
    xs = [x for x, _ in back]
    check('the view eases back to straight ahead when the aim returns to the middle',
          back[-1] == (0, 0) and all(a <= b for a, b in zip(xs, xs[1:])) and max(abs(a - b) for a, b in zip([-31] + xs, xs)) <= 8, str(xs[:14]))
    for name, at, want in (('right', (316, 100), (31, 0)), ('top', (160, 2), (0, -16)), ('bottom', (160, 221), (0, 16)),
                           ('top left corner', (2, 2), (-31, -16)), ('bottom right corner', (317, 221), (31, 16))):
        r.e.gun = at
        got = trace_look(r, 160)
        steps = max(max(abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(got, got[1:]))
        check(f'aiming at the {name} turns the view to its limit, smoothly', got[-1] == want and steps <= 8, f'{got[-1]}, largest step {steps} px in 4 frames')
        if name == 'top':
            r.shot('17_look_up')
        r.e.gun = (160, 100)
        got = trace_look(r, 160)
        check(f'... and it comes back from the {name}', got[-1] == (0, 0), str(got[-1]))
    # the gun stops reporting 40 px short of the edge, still: the view must stay as it is, not snap or drift
    r.e.gun = (279, 100)
    r.run(160)
    held = r.look()
    r.e.gun = None
    r.run(200)
    check('a still gun that goes dark inside the band leaves the view where it was', r.look() == held and held[0] > 20, f'{held} -> {r.look()}')
    r.e.gun = (160, 100)
    r.run(SETTLE + 100)


def test_look_hit(r):
    """In the range: a creature can still be shot while the view is turned."""
    r.e.gun = (317, 221)
    r.run(240)
    turned = r.look()
    hits = r.hits
    gained = kill(r, 1)
    check('a creature is hit and scores after the view has been turned', turned == (31, 16) and gained in (10, 20) and r.hits > hits,
          f'turned {turned}, gained {gained}, now {r.look()}')
    r.shot('18_look_kill')


def main():
    if not ROM.exists():
        raise SystemExit('build the ROM first: python tools/build.py')
    OUT.mkdir(parents=True, exist_ok=True)
    r = Rig()
    test_room_light()
    for test in (test_boot, test_tracking, test_calibration, test_fire_modes, test_weapons, test_sticky, test_look, test_range, test_look_hit, test_blind_shot, test_debug, test_reset):
        test(r)
    test_pad_only()
    test_by_hand()
    test_gun_light()
    check('every frame took 2 vblanks (30 frames a second)', worst_ticks == 2, f'worst {worst_ticks}, least spare time {least_idle} of about 240')
    failed = [name for name, ok, _ in results if not ok]
    print(f'\n{len(results) - len(failed)} of {len(results)} checks passed; screenshots in {OUT}')
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
