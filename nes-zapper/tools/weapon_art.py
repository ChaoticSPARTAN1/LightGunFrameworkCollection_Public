"""First-person weapon art for the demo: small 3D models, ray-cast to pixels.

Each weapon is built from boxes, cylinders and spheres in gun space (units of
about a centimetre: x right, y up, z forward to the muzzle) and rendered
through a perspective camera whose vanishing point is the centre of the
screen. The 48x64 canvas is the lower right corner of the screen, so a gun
held out to the right and below the eye recedes up and to the left exactly
as a first-person view model should. Moving parts (break action, swing-out
cylinder, feed cover) are sub-assemblies that are rotated or shifted per
animation frame, so every frame is a consistent view of the same model.

frames() returns {weapon: [(name, canvas), ...]} where a canvas is 64 rows of
48 NES colour numbers (None = transparent). gen_gfx.py cuts the canvases
into 8x16 sprites and picks the best of the four sprite palettes per sprite,
so one sprite can show steel and wood together (black / light grey / brown)
or three shades of one material, never both.
"""
import math

W, H = 48, 64
K, DG, LG = 0x0F, 0x00, 0x10            # steel: black, dark grey, light grey
BR, OR, YL = 0x17, 0x27, 0x38           # wood, brass, skin, flame: brown, orange, pale yellow
RD, WH, DR = 0x16, 0x30, 0x06           # shotgun shells: red, white, dark red

FOCAL = 500.0                           # a long lens: pixels per unit of x/z at z = 1
VANISH = (-76.0, -28.0)                 # screen centre, in canvas coordinates
LIGHT = (-0.45, 0.76, -0.47)            # towards the light: up, left, behind the viewer

STEEL = (K, DG, LG)
DARK = (K, K, DG)
WOOD = (BR, BR, OR)
BRASS = (BR, OR, YL)
BELT = (K, BR, BR)                      # brass that sits next to steel in one sprite
SKIN = (OR, OR, YL)
HULL = (DR, RD, RD)


# ---------------------------------------------------------------- vectors ---
def rot_x(deg):                         # pitch: +z towards +y
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((1, 0, 0), (0, c, s), (0, -s, c))


def rot_y(deg):                         # yaw: +z towards +x
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def rot_z(deg):                         # roll: +x towards +y
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, -s, 0), (s, c, 0), (0, 0, 1))


IDENT = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def mat_mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def apply(m, v):
    return tuple(m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3))


def apply_t(m, v):                      # transpose = inverse of a rotation
    return tuple(m[0][i] * v[0] + m[1][i] * v[1] + m[2][i] * v[2] for i in range(3))


# ------------------------------------------------------------- primitives ---
# Each returns (distance, normal, point) in its own space, or None.
def hit_box(lo, hi, o, d):
    t0, t1, axis, sign = -1e9, 1e9, 0, 1
    for i in range(3):
        if abs(d[i]) < 1e-9:
            if not lo[i] <= o[i] <= hi[i]:
                return None
            continue
        a, b = (lo[i] - o[i]) / d[i], (hi[i] - o[i]) / d[i]
        s = -1
        if a > b:
            a, b, s = b, a, 1
        if a > t0:
            t0, axis, sign = a, i, s
        t1 = min(t1, b)
    if t0 > t1 or t0 <= 0:
        return None
    n = [0, 0, 0]
    n[axis] = sign
    return t0, tuple(n), tuple(o[i] + d[i] * t0 for i in range(3))


def hit_cyl(c, r, z0, z1, o, d):
    """Capped cylinder along z, centred on (c[0], c[1])."""
    best = None
    ox, oy = o[0] - c[0], o[1] - c[1]
    a = d[0] * d[0] + d[1] * d[1]
    if a > 1e-9:
        b = ox * d[0] + oy * d[1]
        disc = b * b - a * (ox * ox + oy * oy - r * r)
        if disc >= 0:
            t = (-b - math.sqrt(disc)) / a
            z = o[2] + d[2] * t
            if t > 0 and z0 <= z <= z1:
                best = (t, ((ox + d[0] * t) / r, (oy + d[1] * t) / r, 0), (o[0] + d[0] * t, o[1] + d[1] * t, z))
    if abs(d[2]) > 1e-9:
        for zc, nz in ((z0, -1), (z1, 1)):
            t = (zc - o[2]) / d[2]
            if t > 0 and (best is None or t < best[0]):
                x, y = ox + d[0] * t, oy + d[1] * t
                if x * x + y * y <= r * r:
                    best = (t, (0, 0, nz), (o[0] + d[0] * t, o[1] + d[1] * t, zc))
    return best


def hit_sphere(c, r, o, d):
    oc = tuple(o[i] - c[i] for i in range(3))
    a = sum(v * v for v in d)
    b = sum(oc[i] * d[i] for i in range(3))
    disc = b * b - a * (sum(v * v for v in oc) - r * r)
    if disc < 0:
        return None
    t = (-b - math.sqrt(disc)) / a
    if t <= 0:
        return None
    p = tuple(o[i] + d[i] * t for i in range(3))
    return t, tuple((p[i] - c[i]) / r for i in range(3)), p


SWAP = {'z': (0, 1, 2), 'x': (1, 2, 0), 'y': (2, 0, 1)}     # which axes play x, y, z


class Model:
    """A list of primitives, each with the rotation and offset of its assembly."""

    def __init__(self, rear, muzzle, roll=0.0):
        """rear, muzzle = (gun z, canvas x, canvas y); rear also has the viewing distance.

        The gun is placed so those two points on its bore line land on those
        canvas pixels, which is how the pose of each view model is chosen."""
        (z0, ax, ay, dist), (z1, bx, by) = rear, muzzle
        unproject = lambda cx, cy, d: ((cx - VANISH[0]) * d / FOCAL, -(cy - VANISH[1]) * d / FOCAL, d)
        a, far = unproject(ax, ay, dist), dist + (z1 - z0)
        for _ in range(8):                                  # settle the muzzle's distance
            b = unproject(bx, by, far)
            reach = math.dist(a, b)
            far = dist + (b[2] - a[2]) * (z1 - z0) / reach
        d = tuple((b[i] - a[i]) / reach for i in range(3))
        yaw = math.degrees(math.atan2(d[0], d[2]))
        pitch = math.degrees(math.asin(d[1]))
        self.rot = mat_mul(rot_y(yaw), mat_mul(rot_x(pitch), rot_z(roll)))
        back = apply(self.rot, (0, 0, z0))
        self.pos = tuple(a[i] - back[i] for i in range(3))
        self.prims = []
        self.part()

    def part(self, rot=IDENT, pivot=(0, 0, 0), shift=(0, 0, 0)):
        """Following primitives are rotated about pivot, then shifted (gun space)."""
        turned = apply(rot, pivot)
        local = tuple(pivot[i] - turned[i] + shift[i] for i in range(3))
        world = apply(self.rot, local)
        self.cur = (mat_mul(self.rot, rot), tuple(world[i] + self.pos[i] for i in range(3)))

    def box(self, x, y, z, mat, tex=None):
        self.prims.append(('box', self.cur, ((x[0], y[0], z[0]), (x[1], y[1], z[1])), mat, tex))

    def cyl(self, centre, radius, span, mat, tex=None, axis='z'):
        """axis 'z': centre = (x, y); 'x': centre = (y, z); 'y': centre = (z, x)."""
        self.prims.append(('cyl', self.cur, (centre, radius, span, SWAP[axis]), mat, tex))

    def ball(self, centre, radius, mat, tex=None):
        self.prims.append(('ball', self.cur, (centre, radius), mat, tex))

    def project(self, point):
        """Gun-space point (main assembly) -> canvas x, y."""
        p = apply(self.rot, point)
        p = tuple(p[i] + self.pos[i] for i in range(3))
        return VANISH[0] + p[0] * FOCAL / p[2], VANISH[1] - p[1] * FOCAL / p[2]

    def trace(self, px, py):
        d = (px + 0.5 - VANISH[0], -(py + 0.5 - VANISH[1]), FOCAL)
        best = None
        for kind, (rot, pos), geo, mat, tex in self.prims:
            o = apply_t(rot, (-pos[0], -pos[1], -pos[2]))
            dl = apply_t(rot, d)
            if kind == 'box':
                hit = hit_box(geo[0], geo[1], o, dl)
            elif kind == 'ball':
                hit = hit_sphere(geo[0], geo[1], o, dl)
            else:
                centre, radius, span, order = geo
                hit = hit_cyl(centre, radius, span[0], span[1],
                              (o[order[0]], o[order[1]], o[order[2]]),
                              (dl[order[0]], dl[order[1]], dl[order[2]]))
                if hit:
                    normal, point = [0, 0, 0], [0, 0, 0]
                    for i in range(3):
                        normal[order[i]] = hit[1][i]
                        point[order[i]] = hit[2][i]
                    hit = (hit[0], tuple(normal), tuple(point))
            if hit and (best is None or hit[0] < best[0]):
                best = (hit[0], apply(rot, hit[1]), hit[1], hit[2], mat, tex)
        return best

    def render(self):
        canvas = [[None] * W for _ in range(H)]
        depth = [[None] * W for _ in range(H)]
        for y in range(H):
            for x in range(W):
                hit = self.trace(x, y)
                if not hit:
                    continue
                t, n_view, n_local, point, mat, tex = hit
                depth[y][x] = t
                lam = 0.22 + 0.78 * max(0.0, sum(n_view[i] * LIGHT[i] for i in range(3)))
                colour = tex(point, n_local) if tex else None
                if colour is None:
                    level = min(1.999, lam * 2.0)
                    step = int(level)
                    grit = (0.42, 0.58, 0.66, 0.5)[(x & 1) + (y & 1) * 2]   # a narrow dithered edge
                    colour = mat[min(2, step + (1 if level - step > grit else 0))]
                canvas[y][x] = colour
        # ink: the silhouette, and creases where a nearer part overlaps a farther one
        ink = []
        for y in range(H):
            for x in range(W):
                for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if not (0 <= x + i < W and 0 <= y + j < H):
                        continue
                    other = depth[y + j][x + i]
                    if depth[y][x] is None:
                        if other is not None:
                            ink.append((x, y))
                    elif other is not None and depth[y][x] - other > 0.012:
                        ink.append((x, y))
        for x, y in ink:
            canvas[y][x] = K
        return canvas


# ----------------------------------------------------------- muzzle flash ---
FLASH_W, FLASH_H = 24, 32               # 3 x 2 sprites
FLASH_AT = (16, 22)                     # where the muzzle sits inside that canvas
EMBER_W, EMBER_H = 16, 16
FLASH_VARIANTS, EMBER_VARIANTS = 4, 2
AIM = (-0.74, -0.67)                    # the barrels' direction on screen

# What the gas does at each muzzle:
#   core     radius of the white-hot middle
#   forward  (length range, tightness) of the jet along the barrel
#   side     (how many, length range, tightness, where) for the other jets;
#            where = 'cross' (flash hider slots), 'gap' (sideways, like the
#            gap in front of a revolver's cylinder) or 'any'
#   sparks   chance of a loose spark per pixel just outside the burst
FLASH_STYLE = {
    'REVOLVER': dict(core=2.6, forward=((7.5, 10.5), 5), side=((2, 3), (4.0, 6.5), 22, 'gap'), sparks=0.02),
    'MG': dict(core=2.0, forward=((11.0, 15.0), 16), side=((3, 4), (5.5, 9.0), 46, 'cross'), sparks=0.012),
    'SHOTGUN': dict(core=4.2, forward=((9.0, 12.5), 2), side=((5, 7), (4.5, 8.5), 9, 'any'), sparks=0.06),
}


def _grain(x, y, seed):                 # repeatable per-pixel noise, 0..1
    v = math.sin(x * 12.9898 + y * 78.233 + seed * 37.719) * 43758.5453
    return v - math.floor(v)


def flash(weapon, variant):
    """One muzzle flash: a ragged burst of gas, hottest in the middle, blown
    forward along the barrel. Each weapon has its own character and each
    variant its own jets and torn edge, so no two shots look alike."""
    import random
    style = FLASH_STYLE[weapon]
    seed = sum(map(ord, weapon)) * 31 + variant * 7919
    rng = random.Random(seed)
    forward = math.atan2(AIM[1], AIM[0])
    (lo, hi), tight = style['forward']
    jets = [(forward + rng.uniform(-0.12, 0.12), rng.uniform(lo, hi), tight)]
    (n_lo, n_hi), (s_lo, s_hi), s_tight, where = style['side']
    for k in range(rng.randint(n_lo, n_hi)):
        if where == 'cross':
            at = forward + (k + 1) * math.pi / 2 * rng.choice((0.5, 1.0)) * rng.choice((-1, 1))
        elif where == 'gap':
            at = forward + rng.choice((-1, 1)) * rng.uniform(1.2, 1.9)
        else:
            at = forward + rng.uniform(-2.4, 2.4)
        jets.append((at + rng.uniform(-0.1, 0.1), rng.uniform(s_lo, s_hi), s_tight))
    core = style['core']
    canvas = [[None] * FLASH_W for _ in range(FLASH_H)]
    for y in range(FLASH_H):
        for x in range(FLASH_W):
            dx, dy = x + 0.5 - FLASH_AT[0], y + 0.5 - FLASH_AT[1]
            d, ang = math.hypot(dx, dy), math.atan2(dy, dx)
            reach = core
            for at, length, t in jets:
                reach = max(reach, core + length * max(0.0, math.cos(ang - at)) ** t)
            v, n = d / reach, _grain(x, y, seed)
            if v < 0.34:
                canvas[y][x] = YL
            elif v < 0.64:
                canvas[y][x] = YL if n > (v - 0.34) / 0.30 else OR
            elif v < 1.0:
                if n > (v - 0.64) / 0.36 * 0.95:
                    canvas[y][x] = OR if n < 0.93 else YL
            elif v < 1.6 and n > 1.0 - style['sparks']:
                canvas[y][x] = YL if n > 1.0 - style['sparks'] / 2 else OR
    return canvas


def ember(weapon, variant):
    """What is left a frame later: a thin, broken puff drifting forward."""
    size = FLASH_STYLE[weapon]['core'] * 1.5 + 2.5
    seed = sum(map(ord, weapon)) * 17 + variant * 104729
    canvas = [[None] * EMBER_W for _ in range(EMBER_H)]
    for y in range(EMBER_H):
        for x in range(EMBER_W):
            dx, dy = x + 0.5 - 8 - AIM[0] * 2, y + 0.5 - 8 - AIM[1] * 2
            v, n = math.hypot(dx, dy * 1.2) / size, _grain(x, y, seed)
            if v < 1.0 and n > 0.35 + v * 0.6:
                canvas[y][x] = YL if v < 0.3 and n > 0.7 else OR if n > 0.62 + v * 0.2 else BR
    return canvas


# ---------------------------------------------------------------- textures ---
def grain(point, normal):
    v = point[2] * 1.7 + point[1] * 0.9 + math.sin(point[2] * 0.9) * 1.3
    return OR if int(v + 100) % 4 == 0 else None


def checkered(point, normal):
    return K if (int(point[1] * 2.2 + 50) + int(point[2] * 2.2 + 50)) % 2 == 0 and abs(normal[0]) > 0.5 else None


def knuckles(pitch):
    def tex(point, normal):
        return BR if (point[1] + 40) % pitch < 0.32 else None
    return tex


def fist(model, x, y_top, z, fingers=4, pitch=1.05, width=2.3):
    """A hand closed round a grip, seen from behind: back of the hand, thumb, sleeve."""
    y0 = y_top - fingers * pitch
    model.box((x - width, x + width), (y0, y_top), (z - 1.6, z + 2.6), SKIN, knuckles(pitch))
    model.cyl((y_top + 0.2, z + 0.4), 0.62, (x - width - 0.3, x + 0.6), SKIN, axis='x')       # thumb
    model.cyl((x + 0.3, y0 + 0.3), 1.9, (z - 16, z - 1.5), DARK)                               # sleeve


# ---------------------------------------------------------------- revolver ---
REV_POSE = ((0, 39, 52, 100.0), (22, 13, 24), -10.0)
MG_POSE = ((8, 47, 62, 125.0), (60.5, 11, 25), -12.0)
SG_POSE = ((10, 46, 62, 120.0), (56, 10, 25), -12.0)


def revolver(cocked=False, opened=False, rounds=0, casings=False):
    m = Model(*REV_POSE)

    def cyl_tex(point, normal):
        if normal[2] < -0.5:                                    # rear face: six chambers
            ang = math.atan2(point[1] + 0.3, point[0])
            r = math.hypot(point[0], point[1] + 0.3)
            if 0.75 <= r <= 1.75 and abs(((ang * 3 / math.pi) + 0.5) % 1 - 0.5) < 0.3:
                return (YL if r < 1.25 else OR) if rounds else K
            return LG
        if abs(normal[2]) < 0.5 and point[2] > 4.3:             # flutes
            if abs(((math.atan2(normal[1], normal[0]) * 3 / math.pi) + 0.5) % 1 - 0.5) < 0.2:
                return K
        return None

    def bore(point, normal):
        return K if normal[2] > 0.5 and math.hypot(point[0], point[1]) < 0.55 else None

    m.cyl((0, 0), 0.95, (9.5, 22), STEEL, bore)                 # barrel
    m.box((-0.5, 0.5), (-2.0, -0.7), (9.5, 18.5), DARK)         # ejector shroud
    m.box((-0.3, 0.3), (0.85, 1.25), (9.5, 22), STEEL)          # rib
    m.box((-0.2, 0.2), (1.25, 2.1), (20.4, 22), DARK)           # front sight
    m.box((-1.05, 1.05), (-3.0, 2.0), (0, 2.6), STEEL)          # recoil shield
    m.box((-0.7, 0.7), (1.75, 2.25), (0.4, 9.6), STEEL)         # top strap
    m.box((-0.75, 0.75), (-3.0, -2.35), (2.0, 9.6), STEEL)      # bottom of the frame
    m.box((-0.8, 0.8), (-3.0, 2.25), (8.2, 9.6), STEEL)         # front of the frame
    m.box((-0.75, -0.3), (2.25, 2.7), (0.4, 1.3), DARK)         # rear sight
    m.box((0.3, 0.75), (2.25, 2.7), (0.4, 1.3), DARK)
    m.box((-0.3, 0.3), (-5.4, -5.0), (2.6, 7.2), DARK)          # trigger guard
    m.box((-0.3, 0.3), (-5.4, -3.0), (6.9, 7.3), DARK)
    m.box((-0.2, 0.2), (-4.6, -3.0), (4.4, 4.9), DARK)          # trigger
    m.part(rot_x(-38 if cocked else 0), (0, 1.2, 0.2))
    m.box((-0.3, 0.3), (1.2, 3.3), (-0.7, 0.5), DARK)           # hammer
    m.box((-0.45, 0.45), (2.9, 3.4), (-1.4, -0.3), STEEL)       # spur
    m.part(shift=(-3.4, -1.6, 0) if opened else (0, 0, 0))
    m.cyl((0, -0.3), 2.0, (2.8, 8.0), STEEL, cyl_tex)           # cylinder
    m.part(rot_x(-17), (0, -3.0, 0.5))
    m.box((-1.15, 1.15), (-9.5, -2.6), (-2.6, 1.4), WOOD, checkered)    # grip
    m.part()
    fist(m, 0.0, -3.4, -1.0, fingers=4, pitch=1.1, width=1.9)
    if casings:
        for x, y, z in ((-4.8, -4.5, 3.5), (-5.6, -7.0, 2.5), (-3.9, -8.4, 4.0), (-5.0, -10.5, 3.0),
                        (-6.4, -9.4, 1.5), (-4.2, -12.0, 2.0)):
            m.cyl((x, y), 0.42, (z, z + 1.5), BRASS)
    return m.render()


# ------------------------------------------------------------- machine gun ---
def machine_gun(phase=0, cover_open=False, belt=True):
    m = Model(*MG_POSE)

    def holes(point, normal):
        if abs(normal[2]) > 0.5:
            return K if math.hypot(point[0], point[1]) < 1.0 else None
        ang = math.atan2(normal[1], normal[0]) * 4 / math.pi
        if abs((ang + 0.5) % 1 - 0.5) < 0.24 and 0.7 <= (point[2] - 30) % 3.6 < 2.6:
            return K
        return None

    def rivets(point, normal):
        if abs(normal[0]) > 0.5 and abs(point[1] + 2.2) < 0.3 and (point[2] + 1) % 4.5 < 0.7:
            return K
        if abs(normal[0]) > 0.5 and abs(point[1] - 0.2) < 0.25 and 8 < point[2] < 27:
            return K                                            # ejection slot
        if normal[1] > 0.5 and (abs(abs(point[0]) - 1.2) < 0.22 or point[2] % 5.0 < 0.5):
            return K                                            # ribs pressed into the top
        return None

    m.cyl((0, 0), 2.1, (30, 55), STEEL, holes)                  # barrel jacket
    m.cyl((0, 0), 1.3, (55, 58), DARK)                          # booster
    m.cyl((0, 0), 1.9, (58, 60.5), STEEL, holes)                # flash cone
    m.box((-0.2, 0.2), (2.0, 3.9), (51, 52.2), DARK)            # front sight
    m.cyl((-0.9, -2.5), 0.35, (32, 53), DARK)                   # folded bipod legs
    m.cyl((0.9, -2.5), 0.35, (32, 53), DARK)
    m.box((-2.2, 2.2), (-3.0, 2.8), (0, 30), STEEL, rivets)     # receiver
    m.box((-0.9, -0.3), (3.6, 5.0), (2.5, 3.5), DARK)           # rear sight
    m.box((0.3, 0.9), (3.6, 5.0), (2.5, 3.5), DARK)
    m.box((2.2, 3.6), (0.2, 1.0), (15, 17), DARK)               # cocking handle
    m.box((-5.6, -2.2), (0.6, 1.2), (13.5, 22.5), DARK)         # feed tray
    m.part(rot_x(-20 if cover_open else 0), (0, 2.8, 28.5))
    m.box((-2.0, 2.0), (2.8, 3.6), (9.5, 28.5), STEEL, rivets)  # feed cover
    m.box((-0.6, 0.6), (3.6, 4.0), (10.0, 12.0), DARK)          # latch
    m.part()
    m.box((-1.5, 1.5), (-4.5, 2.0), (-30, 0), WOOD, grain)      # butt stock
    m.part(rot_x(-12), (0, -3.0, 4.0))
    m.box((-1.2, 1.2), (-10.0, -3.0), (2.0, 6.0), WOOD, grain)  # pistol grip
    m.part()
    fist(m, 0.0, -3.8, 3.4, fingers=4, pitch=1.15, width=2.1)
    def glint(point, normal):
        return LG if normal[1] > 0.75 and abs(normal[2]) < 0.5 else None

    if belt:                                                    # cartridges lie along the gun
        pitch, slot = 1.55, 0
        while True:
            s = (slot + phase / 4.0) * pitch
            if s > 24:
                break
            if s < 3.0:                                         # across the tray
                x, y = -2.4 - s, 1.75
            else:                                               # then hanging down
                drop = s - 3.0
                x, y = -5.6 - 0.9 * math.sin(min(drop, 6) * 0.26), 1.75 - drop
            if s >= 0.4:
                m.cyl((x, y), 0.5, (14.0, 19.6), BELT, glint)
                m.cyl((x, y), 0.36, (19.6, 22.0), DARK)
                m.box((x - 0.7, x + 0.7), (y - 0.7, y + 0.7), (15.6, 16.8), DARK)       # link
            slot += 1
    return m.render()


# ----------------------------------------------------------------- shotgun ---
def shotgun(opened=False, shells=2, flying=False, hand=0):
    """shells: cartridges in the chambers; hand: fresh ones on their way in."""
    m = Model(*SG_POSE)

    def breech(side):
        def tex(point, normal):
            r = math.hypot(point[0] - side * 1.3, point[1])
            if normal[2] < -0.5:                                # chamber, seen from behind
                if r < 0.95:
                    if shells > (0 if side < 0 else 1):
                        return K if r < 0.25 else YL if r < 0.7 else OR
                    return K
                return DG
            if normal[2] > 0.5:
                return K if r < 0.85 else None                  # muzzle
            return None
        return tex

    def engraving(point, normal):
        if abs(normal[0]) > 0.5 or normal[1] > 0.5:
            v = math.sin(point[2] * 2.6) + math.cos(point[1] * 3.1 + point[2])
            return LG if v > 0.9 else None
        return None

    # Breaking the gun open drops the stock and action away from the barrels,
    # which stay pointing down range, so the chambers face the shooter.
    hinge = (0, -3.2, 22.5)
    m.part(rot_x(56 if opened else 0), hinge)
    m.box((-2.5, 2.5), (-3.4, 1.5), (12, 22), STEEL, engraving)         # receiver
    m.box((-0.4, 0.4), (1.5, 2.0), (12.5, 17.5), DARK)                  # top lever
    m.box((-0.3, 0.3), (-5.6, -5.2), (11, 17), DARK)                    # trigger guard
    m.box((-0.3, 0.3), (-5.6, -3.4), (16.7, 17.1), DARK)
    m.box((-0.2, 0.2), (-4.9, -3.4), (13.0, 13.5), DARK)                # triggers
    m.box((-0.2, 0.2), (-4.9, -3.4), (14.6, 15.1), DARK)
    fist(m, 0.0, 0.4, 8.5, fingers=4, pitch=1.15, width=2.3)
    m.part(rot_x(49 if opened else -7), hinge if opened else (0, -1.0, 12))
    m.box((-1.9, 1.9), (-4.6, 0.9), (-28, 12), WOOD, grain)             # stock
    m.part()
    m.cyl((-1.3, 0), 1.25, (22, 56), STEEL, breech(-1))
    m.cyl((1.3, 0), 1.25, (22, 56), STEEL, breech(1))
    m.box((-0.35, 0.35), (0.9, 1.35), (22, 56), DARK)                   # rib
    m.ball((0, 1.6, 55.2), 0.4, BRASS)                                  # bead
    m.box((-2.3, 2.3), (-3.3, -0.9), (25, 44), WOOD, grain)             # forend
    for n in range(hand):                                               # fresh shells sliding in
        side = 1 if n == 0 else -1
        back = 4.5 + n * 5.0
        m.cyl((side * 1.3, 0), 0.9, (22 - back - 5.2, 22 - back - 0.9), HULL)
        m.cyl((side * 1.3, 0), 0.95, (22 - back - 6.0, 22 - back - 5.2), BRASS)
    m.part()
    if flying:                                                          # spent hulls thrown clear
        for x, y, z, turn in ((-3.5, 6.5, 14.0, 35), (2.0, 10.5, 8.0, -50)):
            m.part(rot_x(turn), (x, y, z))
            m.cyl((x, y), 0.9, (z - 2.4, z + 2.4), HULL)
            m.cyl((x, y), 0.95, (z - 3.2, z - 2.4), BRASS)
        m.part()
    return m.render()


def muzzles():
    """Canvas position of each muzzle: revolver, machine gun, shotgun left, shotgun right."""
    points = ((REV_POSE, (0, 0, 22.5)), (MG_POSE, (0, 0, 61.0)),
              (SG_POSE, (-1.3, 0, 56.5)), (SG_POSE, (1.3, 0, 56.5)))
    return [tuple(round(v) for v in Model(*pose).project(point)) for pose, point in points]


def frames():
    """{weapon: [(frame name, canvas)]}. MG_IDLE is a run of four belt phases."""
    return {
        'REVOLVER': [
            ('REV_IDLE', revolver()),
            ('REV_COCK', revolver(cocked=True)),
            ('REV_EJECT', revolver(opened=True, casings=True)),
            ('REV_OPEN', revolver(opened=True)),
            ('REV_LOADED', revolver(opened=True, rounds=1)),
        ],
        'MG': [(f'MG_IDLE{p}' if p else 'MG_IDLE', machine_gun(phase=p)) for p in range(4)] + [
            ('MG_OPEN', machine_gun(cover_open=True, belt=False)),
            ('MG_BELT', machine_gun(cover_open=True)),
        ],
        'SHOTGUN': [
            ('SG_IDLE', shotgun()),
            ('SG_OPEN', shotgun(opened=True)),
            ('SG_EJECT', shotgun(opened=True, shells=0, flying=True)),
            ('SG_EMPTY', shotgun(opened=True, shells=0)),
            ('SG_LOAD2', shotgun(opened=True, shells=0, hand=2)),
            ('SG_LOAD1', shotgun(opened=True, shells=1, hand=1)),
        ],
    }
