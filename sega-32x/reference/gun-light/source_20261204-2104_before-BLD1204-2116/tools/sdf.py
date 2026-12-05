"""A small signed-distance-field ray marcher (numpy) used to pre-render the
weapon view models and the creatures as sprites.

A scene is a function  scene(p) -> (distance, material_index)  over points
p (n, 3) in camera space: x right, y up, z into the screen, metres. The camera
is the game's: eye at the origin, focal length 256 pixels, centre (160, 104).
"""
import numpy as np
from gen_art import vnoise, fbm, smooth, mix, hash2, CX, CY, FOCAL

F = np.float32


# ------------------------------------------------------------ primitives --
def length(v):
    return np.sqrt((v * v).sum(-1))


def box(p, centre, half, r=0.0):
    q = np.abs(p - np.asarray(centre, F)) - (np.asarray(half, F) - r)
    return length(np.maximum(q, 0)) + np.minimum(q.max(-1), 0) - r


def sphere(p, centre, radius):
    return length(p - np.asarray(centre, F)) - radius


def ellipsoid(p, centre, radii):
    radii = np.asarray(radii, F)
    q = (p - np.asarray(centre, F)) / radii
    k = length(q)
    return (k - 1) * radii.min()


def cyl(p, axis, a, b, lo, hi, radius, r=0.0):
    """Capped cylinder along `axis` (0, 1 or 2); (a, b) is its centre line in
    the other two coordinates, taken in x-y-z order."""
    u, v = [i for i in range(3) if i != axis]
    d = np.hypot(p[:, u] - a, p[:, v] - b) - (radius - r)
    e = np.abs(p[:, axis] - (lo + hi) / 2) - ((hi - lo) / 2 - r)
    return np.minimum(np.maximum(d, e), 0) + np.hypot(np.maximum(d, 0), np.maximum(e, 0)) - r


def cone(p, a, b, lo, hi, r_lo, r_hi):
    """Along z, radius changing from r_lo to r_hi."""
    t = np.clip((p[:, 2] - lo) / (hi - lo), 0, 1)
    d = (np.hypot(p[:, 0] - a, p[:, 1] - b) - (r_lo + (r_hi - r_lo) * t)) * 0.9
    e = np.abs(p[:, 2] - (lo + hi) / 2) - (hi - lo) / 2
    return np.minimum(np.maximum(d, e), 0) + np.hypot(np.maximum(d, 0), np.maximum(e, 0))


def capsule(p, a, b, radius):
    a, b = np.asarray(a, F), np.asarray(b, F)
    pa, ba = p - a, b - a
    h = np.clip((pa @ ba) / (ba @ ba), 0, 1)
    return length(pa - ba * h[:, None]) - radius


def cone_capsule(p, a, b, ra, rb):
    """A capsule whose radius runs from ra at a to rb at b."""
    a, b = np.asarray(a, F), np.asarray(b, F)
    pa, ba = p - a, b - a
    h = np.clip((pa @ ba) / (ba @ ba), 0, 1)
    return (length(pa - ba * h[:, None]) - (ra + (rb - ra) * h)) * 0.92


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return np.where(h >= 1, a, np.where(h <= 0, b, a * h + b * (1 - h) - k * h * (1 - h)))


def rot(pitch=0.0, yaw=0.0, roll=0.0):
    """Local -> parent rotation, degrees. Pitch lifts +z, yaw turns +z towards
    +x, roll tips +y towards -x (anticlockwise seen from behind)."""
    p, y, r = np.radians([pitch, yaw, roll])
    rx = np.array([[1, 0, 0], [0, np.cos(p), np.sin(p)], [0, -np.sin(p), np.cos(p)]])
    ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    return (ry @ rx @ rz).astype(F)


def to_local(p, pivot, matrix, scale=1.0):
    """Points in the parent's frame -> the frame of a part placed at `pivot`."""
    return ((p - np.asarray(pivot, F)) @ matrix) / scale


class Parts:
    """Collects (distance, material) and keeps the nearest."""

    def __init__(self, n):
        self.d = np.full(n, 1e9, F)
        self.m = np.zeros(n, np.int16)

    def add(self, d, material):
        closer = d < self.d
        self.m = np.where(closer, material, self.m)
        self.d = np.where(closer, d, self.d)


# -------------------------------------------------------------- renderer --
def project(p):
    return CX + FOCAL * p[0] / p[2], CY - FOCAL * p[1] / p[2]


def render(scene, shade, bbox, ss=2, t_near=0.06, t_far=4.0, steps=96, lights=None, ambient=0.16, sun_shadow=True,
           ambient_colour=(0.9, 0.95, 1.0)):
    """Ray-march `scene` over the screen rectangle bbox = (x0, y0, x1, y1).
    shade(material, p, n, wear) -> (albedo (n,3), specular (n,), shininess (n,), metal (n,))
    and optionally a fifth item, the bump-mapped normal to light with.
    A light is (direction, position, colour, power) plus, optionally, a
    softening term for the fall-off and a wrap amount (light reaching a
    little round the back, for a fireball rather than a point).
    Returns rgb (h, w, 3) floats and a boolean mask (h, w)."""
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    ys, xs = np.mgrid[0:h * ss, 0:w * ss]
    sx, sy = x0 + (xs + 0.5) / ss, y0 + (ys + 0.5) / ss
    rd = np.stack([(sx - CX) / FOCAL, -(sy - CY) / FOCAL, np.ones_like(sx)], -1).reshape(-1, 3).astype(F)
    rd /= length(rd)[:, None]
    n_rays = len(rd)
    t = np.full(n_rays, t_near, F)
    hit = np.zeros(n_rays, bool)
    alive = np.arange(n_rays)
    for _ in range(steps):
        if not len(alive):
            break
        d, _m = scene(rd[alive] * t[alive, None])
        t[alive] += d * 0.9
        done = d < 0.0005 * t[alive]
        hit[alive[done]] = True
        alive = alive[~done & (t[alive] < t_far)]
    idx = np.nonzero(hit)[0]
    rgb = np.zeros((n_rays, 3), F)
    if len(idx):
        p = rd[idx] * t[idx, None]
        d0, mat = scene(p)
        e = 0.0006
        k = np.array([[1, -1, -1], [-1, -1, 1], [-1, 1, -1], [1, 1, 1]], F)
        n = sum(k[i] * scene(p + k[i] * e)[0][:, None] for i in range(4))
        n /= np.maximum(length(n), 1e-9)[:, None]
        v = -rd[idx]
        n = np.where(((n * v).sum(1) < 0)[:, None], -n, n)
        occl = np.ones(len(idx), F)
        for dist, weight in ((0.006, 0.5), (0.018, 0.3), (0.045, 0.2)):
            occl -= weight * np.clip(1 - scene(p + n * dist)[0] / dist, 0, 1)
        occl = np.clip(occl, 0, 1) ** 1.3
        wear = np.clip((scene(p - n * 0.0035)[0] + 0.0035) / 0.0035, 0, 1)
        shaded = shade(mat, p, n, wear)
        albedo, spec, shiny, metal = shaded[:4]
        flat = n
        if len(shaded) > 4:                 # bump map: light with the detailed normal
            n = shaded[4]
        colour = albedo * (ambient * (0.45 + 0.55 * np.clip(n[:, 1] * 0.5 + 0.6, 0, 1)) * occl)[:, None] * np.asarray(ambient_colour, F)
        lights = lights or LIGHTS
        for number, light in enumerate(lights):
            ldir, lpos, lcol, power = light[:4]
            soft = light[4] if len(light) > 4 else 0.002
            wrap = light[5] if len(light) > 5 else 0.0
            if lpos is not None:
                to = np.asarray(lpos, F) - p
                dist2 = (to * to).sum(1)
                l = to / np.sqrt(dist2)[:, None]
                strength = power / (dist2 + soft)
            else:
                l = np.broadcast_to(np.asarray(ldir, F) / np.linalg.norm(ldir), p.shape)
                strength = np.full(len(p), power, F)
            ndl = np.clip(((n * l).sum(1) + wrap) / (1 + wrap), 0, 1)
            ndl = ndl * np.clip(((flat * l).sum(1) + wrap) * 8 + 1, 0, 1)      # no bump light on faces turned away
            if number == 0 and sun_shadow:
                shadow = np.ones(len(p), F)
                travelled = np.full(len(p), 0.004, F)
                for _ in range(22):
                    dd = scene(p + flat * 0.002 + l * travelled[:, None])[0]
                    shadow = np.minimum(shadow, np.clip(10 * dd / travelled, 0, 1))
                    travelled += np.clip(dd, 0.003, 0.05)
                strength = strength * (0.12 + 0.88 * shadow)
            hv = l + v
            hv /= length(hv)[:, None]
            ndh = np.clip((n * hv).sum(1), 0, 1)
            lit = (strength * ndl)[:, None] * np.asarray(lcol, F)
            colour += albedo * lit * (1 - 0.6 * metal)[:, None]
            colour += (spec * ndh ** shiny * strength * (ndl > 0))[:, None] * mix(np.ones(3, F), albedo * 2.2, metal) * np.asarray(lcol, F)
        # metal mirrors the room: dark floor below, strip lights above
        r = 2 * (n * v).sum(1)[:, None] * n - v
        strip = smooth(0.55, 0.95, r[:, 1]) * (0.55 + 0.45 * np.sin(r[:, 2] * 9 + r[:, 0] * 4))
        env = 0.05 + 0.10 * np.clip(r[:, 1] + 0.3, 0, 1) + 0.9 * strip
        colour += (env * metal * spec * occl)[:, None] * albedo * 1.6
        colour = colour / (1 + colour * 0.55)
        rgb[idx] = np.clip(colour, 0, 1) ** 0.85
    cover = hit.reshape(h, ss, w, ss).mean((1, 3))
    total = rgb.reshape(h, ss, w, ss, 3).sum((1, 3))
    out = total / np.maximum(cover * ss * ss, 1e-6)[..., None]
    return out, cover >= 0.5


# Room light as the view models and creatures see it: (direction, position,
# colour, power). The first one casts shadows.
LIGHTS = [
    ((-0.30, 0.90, -0.38), None, (1.00, 0.96, 0.86), 1.55),     # tubes overhead, a little behind
    ((0.15, 0.10, 1.00), None, (0.55, 0.62, 0.70), 0.22),       # glow off the far wall
    ((-1.00, 0.15, 0.25), None, (1.00, 0.60, 0.30), 0.28),      # a caged lamp to the left
    ((0.30, -1.00, 0.10), None, (0.50, 0.46, 0.40), 0.10),      # bounce off the floor
]


def rle(indices, mask):
    """Rows of (skip, length, pixels) runs. Returns bytes: for each row a
    16-bit offset table entry, then the rows; a row is [runs][skip len px...]."""
    h, w = mask.shape
    rows = []
    for y in range(h):
        row, x, runs = bytearray(), 0, 0
        last = 0
        while x < w:
            if not mask[y, x]:
                x += 1
                continue
            start = x
            while x < w and mask[y, x] and x - start < 255:
                x += 1
            skip = start - last
            while skip > 255:
                row += bytes([255, 0])
                runs += 1
                skip -= 255
            row += bytes([skip, x - start]) + bytes(indices[y, start:x].tolist())
            runs += 1
            last = x
        rows.append(bytes([runs]) + bytes(row))
    table, at = bytearray(), 2 * h
    for row in rows:
        table += at.to_bytes(2, 'big')
        at += len(row)
    assert at < 65536
    return bytes(table) + b''.join(rows)


def trim(rgb, mask):
    """Crop to the mask. Returns rgb, mask, (dx, dy) of the new top-left."""
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return rgb[:1, :1], mask[:1, :1], (0, 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    return rgb[y0:y1, x0:x1], mask[y0:y1, x0:x1], (int(x0), int(y0))
