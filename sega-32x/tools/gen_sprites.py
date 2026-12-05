"""Pre-rendered sprites: the three first-person weapons (every animation
frame), their muzzle flashes and the creatures. Everything is modelled here
as signed-distance fields and ray-marched by sdf.py with the game's camera,
so a weapon is seen as the shooter sees it: from behind and above, close to
the eye, running away towards the middle of the screen.
"""
import numpy as np
import sdf
from sdf import F, box, sphere, ellipsoid, cyl, cone, capsule, cone_capsule, smin, rot, to_local, Parts
from gen_art import vnoise, fbm, smooth, mix, hash2

# materials
BLUED, PARK, WOOD, BRASS, COPPER, BLACK, SKIN, WOOL, SHELL, BORE, CASE, BARE, NAIL, BUTTON = range(14)
# creature materials
HIDE, EYE, TOOTH, GUM, HORN, WOUND = range(20, 26)


def n3(q, scale, seed=0.0, octaves=3):
    """Cheap 3D-ish noise from two 2D lookups."""
    return 0.5 * (fbm(q[:, 0] * scale + q[:, 1] * scale * 0.37, q[:, 2] * scale, octaves, seed)
                  + fbm(q[:, 1] * scale, q[:, 2] * scale * 0.61 + q[:, 0] * scale, octaves, seed + 5))


def weapon_shade(local, scene=None):
    """Material look-up for a weapon; `local` maps camera space to gun space.
    Also the bump map: every material has a height field (scratches, pitting,
    grain, weave, skin creases) whose slope tilts the normal the light sees."""
    def fields(q):
        return {
            'grime': 0.72 + 0.56 * n3(q, 34, 1),
            'scratch': smooth(0.84, 0.93, vnoise(q[:, 2] * 40 + q[:, 1] * 420, q[:, 0] * 520 + q[:, 1] * 180, 3)),
            'gouge': smooth(0.86, 0.93, vnoise(q[:, 2] * 260 + q[:, 0] * 90, q[:, 1] * 60 + q[:, 0] * 35, 21)),
            'rust': smooth(0.58, 0.74, n3(q, 48, 4, 4)),
        }

    def height(mat, q):
        """Relief in metres."""
        f = fields(q)
        h = np.zeros(len(q), F)
        steel = (mat == BLUED) | (mat == PARK) | (mat == BARE) | (mat == CASE)
        if steel.any():
            pits = smooth(0.45, 0.80, vnoise(q[:, 0] * 520 + q[:, 2] * 140, q[:, 1] * 520 + q[:, 2] * 310, 22))
            m = 0.0020 * n3(q, 42, 23, 2) - 0.00030 * f['scratch'] - 0.00045 * f['gouge'] - 0.00042 * pits * f['rust']
            m = m + np.where(mat == PARK, 0.00016 * vnoise(q[:, 0] * 700 + q[:, 2] * 333, q[:, 1] * 700 - q[:, 2] * 280, 24), 0)
            h = np.where(steel, m, h)
        sel = mat == WOOD
        if sel.any():
            warp = fbm(q[:, 2] * 7, q[:, 1] * 11, 3, 9)
            grain = vnoise(q[:, 0] * 170 + q[:, 1] * 120 + warp * 9, q[:, 2] * 5, 10)
            dings = smooth(0.70, 0.86, n3(q, 95, 25, 2))
            h = np.where(sel, 0.0011 * grain - 0.0007 * dings - 0.0003 * f['gouge'], h)
        sel = mat == WOOL
        if sel.any():
            twill = np.sin((q[:, 0] + q[:, 1]) * 2500 + q[:, 2] * 1250) * np.sin((q[:, 0] - q[:, 1]) * 900 + q[:, 2] * 2100)
            nap = vnoise(q[:, 0] * 800 + q[:, 2] * 500, q[:, 1] * 800 + q[:, 2] * 240, 26)
            h = np.where(sel, 0.00013 * twill + 0.00030 * nap + 0.0016 * n3(q, 60, 27, 2), h)
        sel = (mat == SKIN) | (mat == NAIL)
        if sel.any():
            crease = smooth(0.0, 0.10, np.abs(n3(q, 420, 15, 2) - 0.5))
            pores = vnoise(q[:, 0] * 900 + q[:, 2] * 410, q[:, 1] * 900 + q[:, 2] * 270, 28)
            h = np.where(mat == SKIN, 0.00007 * crease + 0.00007 * pores + 0.0012 * n3(q, 55, 29, 2), h)
        return h

    def shade(mat, p, n, wear):
        q = local(p)
        count = len(q)
        alb = np.zeros((count, 3), F)
        spec = np.zeros(count, F)
        shiny = np.full(count, 20, F)
        metal = np.zeros(count, F)
        f = fields(q)
        grime, scratch, gouge, rust = f['grime'], f['scratch'], f['gouge'], f['rust']
        edge = smooth(0.30, 0.75, wear + 0.55 * (n3(q, 150, 2, 2) - 0.5))
        # dirt packs into the corners: how much of the space just above the surface is filled
        cavity = np.zeros(count, F) if scene is None else np.clip(1.0 - scene(p + n * 0.006)[0] / 0.006, 0, 1)
        cavity = smooth(0.25, 0.85, cavity + 0.35 * (n3(q, 90, 30, 2) - 0.5))

        def put(which, colour, s, sh, me):
            alb[which] = np.asarray(colour, F)[which] if np.ndim(colour) > 1 else colour
            spec[which], shiny[which], metal[which] = s, sh, me

        for kind, base, bare, s, sh, me, rusty in ((BLUED, (0.075, 0.083, 0.108), (0.56, 0.57, 0.60), 1.25, 60, 1.0, 0.55),
                                                   (PARK, (0.135, 0.142, 0.138), (0.55, 0.55, 0.56), 0.55, 20, 0.8, 0.45),
                                                   (BARE, (0.400, 0.410, 0.430), (0.66, 0.66, 0.68), 1.20, 80, 1.0, 0.30)):
            sel = mat == kind
            if sel.any():
                bright = np.clip(edge + scratch * 0.45 + gouge * 0.8, 0, 1)
                c = mix(np.asarray(base, F) * grime[:, None], bare, bright)
                c = mix(c, np.array([0.30, 0.13, 0.045], F) * grime[:, None], rust * rusty * (1 - edge))
                put(sel, c, s, sh, me)
                spec[sel] *= ((1 - 0.75 * rust * rusty) * (0.55 + 0.45 * grime) * (1 + 0.6 * bright))[sel]
        sel = mat == CASE
        if sel.any():
            cloud = n3(q, 70, 6)
            c = mix(mix([0.16, 0.20, 0.30], [0.40, 0.31, 0.18], smooth(0.35, 0.65, cloud)), [0.30, 0.30, 0.33], smooth(0.5, 0.9, n3(q, 110, 7)))
            scroll = np.abs(np.sin(n3(q, 60, 8, 2) * 60)) < 0.16
            c = c * np.where(scroll, 0.55, 1.0)[:, None]
            put(sel, mix(c, [0.60, 0.60, 0.62], np.clip(edge * 0.8 + scratch * 0.5 + gouge, 0, 1)), 1.1, 60, 1.0)
        sel = mat == WOOD
        if sel.any():
            warp = fbm(q[:, 2] * 7, q[:, 1] * 11, 3, 9)
            grain = vnoise(q[:, 0] * 170 + q[:, 1] * 120 + warp * 9, q[:, 2] * 5, 10)
            fine = vnoise(q[:, 0] * 900 + q[:, 1] * 700, q[:, 2] * 40, 11)
            c = mix([0.13, 0.055, 0.022], [0.36, 0.18, 0.07], smooth(0.2, 0.8, grain)) * (0.75 + 0.35 * fine)[:, None]
            c = mix(c, [0.42, 0.30, 0.17], np.clip(edge * 0.65 + gouge * 0.8, 0, 1))                 # finish rubbed through
            c = c * (0.6 + 0.4 * smooth(0.25, 0.45, n3(q, 26, 12)))[:, None]   # hand grime
            put(sel, c, 0.42, 34, 0.0)                                         # oiled
        sel = mat == BRASS
        if sel.any():
            put(sel, mix([0.70, 0.50, 0.15], [0.30, 0.22, 0.09], smooth(0.4, 0.7, n3(q, 160, 13))), 0.9, 48, 1.0)
        sel = mat == COPPER
        if sel.any():
            put(sel, mix([0.66, 0.33, 0.18], [0.35, 0.22, 0.14], smooth(0.4, 0.7, n3(q, 200, 14))), 0.8, 40, 1.0)
        put(mat == BLACK, np.array([0.035, 0.035, 0.040], F) * grime[:, None] + 0.05 * edge[:, None], 0.35, 22, 0.0)
        put(mat == BORE, (0.008, 0.008, 0.010), 0.0, 10, 0.0)
        sel = mat == SKIN
        if sel.any():
            crease = smooth(0.0, 0.10, np.abs(n3(q, 420, 15, 2) - 0.5))
            blotch = n3(q, 38, 16, 3)
            c = mix([0.60, 0.37, 0.27], [0.50, 0.25, 0.19], smooth(0.35, 0.70, blotch))        # weathered, reddened
            c = mix(c, [0.66, 0.45, 0.35], edge * 0.5)                                          # knuckles and tendons paler
            c = c * (0.93 + 0.07 * crease)[:, None]
            dirt = np.clip(0.75 * cavity + 0.45 * smooth(0.45, 0.85, n3(q, 60, 31, 3)), 0, 1)
            put(sel, mix(c, [0.085, 0.060, 0.045], dirt * 0.8), 0.20, 16, 0.0)
        sel = mat == NAIL
        if sel.any():
            put(sel, mix([0.62, 0.47, 0.40], [0.10, 0.07, 0.05], np.clip(1.3 * cavity + 0.4 * rust, 0, 1)), 0.55, 46, 0.0)
        sel = mat == WOOL
        if sel.any():
            twill = np.sin((q[:, 0] + q[:, 1]) * 2500 + q[:, 2] * 1250) * np.sin((q[:, 0] - q[:, 1]) * 900 + q[:, 2] * 2100)
            c = np.array([0.215, 0.185, 0.095], F) * ((0.86 + 0.14 * twill) * (0.70 + 0.60 * n3(q, 30, 17)))[:, None]   # khaki drab serge
            c = mix(c, [0.33, 0.29, 0.18], edge * 0.45)                                         # nap worn pale on the folds
            c = mix(c, [0.060, 0.040, 0.028], smooth(0.60, 0.74, n3(q, 22, 18)) * 0.8)          # oil and old blood
            put(sel, c * (1 - 0.45 * cavity)[:, None], 0.03, 6, 0.0)
        sel = mat == BUTTON
        if sel.any():
            put(sel, mix([0.34, 0.25, 0.10], [0.12, 0.09, 0.05], cavity), 0.7, 30, 1.0)
        sel = mat == SHELL
        if sel.any():
            rib = 0.82 + 0.18 * np.sin(np.arctan2(q[:, 1], np.abs(q[:, 0]) - 0.0125) * 22)
            put(sel, np.array([0.46, 0.045, 0.035], F) * (rib * grime)[:, None], 0.35, 24, 0.0)
        # grime in the corners of everything hard
        hard = (mat != SKIN) & (mat != NAIL) & (mat != WOOL) & (mat != BORE)
        alb[hard] = mix(alb, np.array([0.045, 0.035, 0.025], F), cavity * 0.7)[hard]
        spec[hard] *= (1 - 0.8 * cavity)[hard]

        # bump: slope of the height field, taken out of the normal
        e = 0.0005
        h0 = height(mat, q)
        grad = np.stack([(height(mat, local(p + np.array(axis, F) * e)) - h0) / e for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))], 1)
        grad -= (grad * n).sum(1)[:, None] * n
        bumped = n - np.clip(grad, -1.5, 1.5)
        bumped /= np.sqrt((bumped * bumped).sum(1))[:, None]
        return alb, spec, shiny, metal, bumped
    return shade


def finger(h, points, radii, k=0.0032):
    d = None
    for a, b, ra, rb in zip(points, points[1:], radii, radii[1:]):
        seg = cone_capsule(h, a, b, ra, rb) / 0.92
        d = seg if d is None else smin(d, seg, k)
    for a, r in zip(points[:2], radii[:2]):
        d = smin(d, sphere(h, a, r * 1.10), 0.003)          # knuckles stand proud
    return d


def hand(parts, q, at, matrix, forearm, cuff=0.060, left=False, front=0.019, width=0.014, style='pistol'):
    """A bare hand closed round a grip that runs along the hand's y axis and
    is `width` to each side and `front` deep, with the forearm in a wool
    tunic sleeve running off along `forearm` (a vector in the frame q is in).
    'pistol': palm on the outside and behind, fingers round the front, thumb
    along the inside. 'cradle': palm underneath, fingers up the far side,
    thumb up the near side. A left hand is the mirror image."""
    h = to_local(q, at, matrix)
    flip = np.array([-1 if left else 1, 1, 1], F)
    h = h * flip
    W, D = width, front
    if style == 'pistol':
        palm = box(h, (W * 0.5 + 0.006, -0.004, -0.010), (W * 0.5 + 0.010, 0.042, D + 0.006), 0.013)
        palm = smin(palm, ellipsoid(h, (0.002, 0.020, -D - 0.008), (0.017, 0.024, 0.015)), 0.008)      # ball of the thumb
        wrist = np.array([W * 0.5 + 0.006, -0.020, -D - 0.012], F)
        thumb = [(0.004, 0.026, -D - 0.006), (-W - 0.002, 0.036, -D * 0.3), (-W - 0.008, 0.040, D * 0.5), (-W - 0.007, 0.040, D + 0.012)]
        thumb_nail = ((-0.62, 0, 0), (0.45, 0.85, 0.9))
        finger_nail = ((-0.62, 0, 0), (0.45, 0.80, 0.8))
    else:
        palm = box(h, (W + 0.013, -0.002, 0.0), (0.013, 0.043, D + 0.002), 0.012)
        wrist = np.array([W + 0.014, -0.040, -0.004], F)
        thumb = [(W + 0.008, 0.024, -D + 0.004), (W - 0.004, 0.034, -D - 0.008), (W - 0.022, 0.040, -D - 0.009), (W - 0.038, 0.044, -D - 0.004)]
        thumb_nail = ((0, 0, -0.62), (0.9, 0.85, 0.45))
        finger_nail = ((0, 0, 0.62), (0.8, 0.80, 0.45))
    skin = palm
    nails = np.full(len(h), 1e9, F)

    def nail(points, r, spec):
        nonlocal nails
        (ox, oy, oz), (rx, ry, rz) = spec
        tip, before = np.array(points[-1], F), np.array(points[-2], F)
        centre = tip * 0.72 + before * 0.28 + np.array([ox, oy, oz], F) * r
        nails = np.minimum(nails, ellipsoid(h, centre, (max(rx * r, 0.0035) if rx < 0.6 else 0.0068,
                                                         ry * r,
                                                         max(rz * r, 0.0035) if rz < 0.6 else 0.0068)))

    for k, (y, reach, r) in enumerate(((0.030, 1.0, 0.0092), (0.010, 1.08, 0.0096), (-0.010, 1.0, 0.0090), (-0.029, 0.82, 0.0080))):
        if style == 'pistol':
            points = [(W + 0.008, y, D - 0.002), (W * 0.2, y - 0.001, D + 0.011 + (0.004 if k == 0 else 0)),
                      (-W - 0.003, y - 0.002, D + 0.004), (-W - 0.008, y - 0.003, D - 0.014 * reach)]
        else:
            points = [(W + 0.010, y, D - 0.004), (W - 0.006, y, D + 0.009), (W - 0.006 - 0.018 * reach, y, D + 0.009), (W - 0.006 - 0.034 * reach, y, D + 0.004)]
        radii = (r * 1.06, r, r * 0.93, r * 0.84)
        skin = smin(skin, finger(h, points, radii), 0.0045)
        if style == 'pistol':       # tendon across the back of the hand to each knuckle
            skin = smin(skin, capsule(h, wrist + np.array([W * 0.5 + 0.009, 0.004, 0.004], F), (W + 0.013, y, D - 0.008), 0.0042), 0.007)
        nail(points, radii[3], finger_nail)
    radii = (0.0130, 0.0116, 0.0104, 0.0092)
    skin = smin(skin, finger(h, thumb, radii), 0.007)
    nail(thumb, radii[3], thumb_nail)

    # forearm
    end = (np.asarray(forearm, F) @ matrix) * flip
    reach = float(np.linalg.norm(end))
    axis = end / reach
    rel = h - wrist
    along = rel @ axis
    radial = np.sqrt(np.maximum((rel * rel).sum(1) - along * along, 0))
    skin = smin(skin, cone_capsule(h, wrist, wrist + axis * 0.14, 0.0245, 0.031) / 0.92, 0.016)
    parts.add(skin, SKIN)
    parts.add(nails, NAIL)
    # the sleeve: a tube wider than the wrist, open at the cuff, creased where the arm bends
    up = np.array([0, 1, 0], F)
    arm_q = np.asarray(forearm, F) / reach
    u_q = up - (up @ arm_q) * arm_q
    u_q /= np.linalg.norm(u_q)
    w_q = np.cross(arm_q, u_q)
    u, w = (u_q @ matrix) * flip, (w_q @ matrix) * flip
    theta = np.arctan2(rel @ w, rel @ u)                    # 0 on top, negative towards the gun's left
    fold = np.sin(along * 95 + 2.2 * np.sin(theta * 2 + along * 14) + 1.5 * np.sin(theta + 1.0))
    crumple = smooth(cuff + 0.035, cuff + 0.09, along)
    bore = 0.0375 + 0.040 * np.clip(along - cuff, 0, 1)
    band = (along < cuff + 0.034)
    seam_at = 0.9 if left else -0.9
    seam = np.exp(-((theta - seam_at) * bore / 0.0035) ** 2)
    surface = bore + 0.0042 * fold * crumple + np.where(band, 0.0028, 0.0) + 0.0016 * seam
    tube = np.maximum(radial - surface, cuff - along)
    tube = np.maximum(tube, along - reach)
    hollow = np.maximum(radial - (surface - 0.0055), along - (cuff + 0.022))
    parts.add(np.maximum(tube, -hollow) * 0.72, WOOL)
    spot = wrist + axis * (cuff + 0.017) + (u * np.cos(seam_at * 0.55) + w * np.sin(seam_at * 0.55)) * (0.0375 + 0.0028 - 0.0022)
    parts.add(sphere(h, spot, 0.0062), BUTTON)


def repeat(v, origin, step, lo, hi):
    """Fold coordinate v so that copies sit at origin + step*k, k in lo..hi."""
    return v - (origin + step * np.clip(np.round((v - origin) / step), lo, hi))


# ---------------------------------------------------------------- weapons --
def machine_gun(q, cover=0.0, belt=1, feed=0.0, hands=True, left_hand=True, show='gun'):
    """show: 'gun' leaves out the length of belt hanging from the feed tray,
    'hang' is that length alone (the game draws it separately, swinging),
    'all' is both."""
    parts = Parts(len(q))
    hang = Parts(len(q))
    x, y, z = q[:, 0], q[:, 1], q[:, 2]
    body = box(q, (0, -0.008, 0.21), (0.027, 0.036, 0.215), 0.007)
    body = np.maximum(body, -box(q, (-0.03, 0.022, 0.20), (0.02, 0.012, 0.045)))         # feed way
    body = np.maximum(body, -box(q, (0.03, -0.005, 0.24), (0.008, 0.012, 0.05), 0.004))  # ejection port
    rib = repeat(z, 0.06, 0.035, 0, 9)
    body = np.maximum(body, -box(np.stack([np.abs(x), y, rib], 1), (0.0275, -0.012, 0), (0.002, 0.016, 0.006)))
    parts.add(body, PARK)
    parts.add(box(q, (0, -0.008, -0.004), (0.024, 0.030, 0.006), 0.004), BLUED)          # back plate
    parts.add(cyl(q, 0, -0.012, 0.33, 0.026, 0.05, 0.007), BLUED)                        # cocking handle
    parts.add(sphere(q, (0.055, -0.012, 0.33), 0.011), BLACK)
    parts.add(box(q, (-0.05, 0.020, 0.20), (0.026, 0.004, 0.040), 0.002), PARK)          # feed tray
    c = to_local(q, (0, 0.028, 0.37), rot(pitch=-cover))                                 # top cover, hinged in front
    lid = box(c, (0, 0.011, -0.16), (0.030, 0.011, 0.16), 0.006)
    lid = np.maximum(lid, -box(np.stack([c[:, 0], c[:, 1], repeat(c[:, 2], -0.28, 0.04, 0, 5)], 1), (0, 0.023, 0), (0.02, 0.003, 0.008)))
    parts.add(lid, PARK)
    parts.add(box(c, (0, 0.026, -0.30), (0.012, 0.010, 0.004), 0.001), BLUED)            # rear sight leaf
    parts.add(box(c, (0, 0.004, -0.325), (0.010, 0.006, 0.008), 0.002), BLUED)           # latch
    parts.add(cyl(q, 0, 0.028, 0.37, -0.03, 0.03, 0.006), BLUED)                         # hinge pin
    # barrel jacket with cooling slots, the barrel inside it, flash cone
    jacket = cyl(q, 2, 0, 0, 0.43, 0.97, 0.0245, 0.003)
    slot = repeat(z, 0.48, 0.062, 0, 7)
    for angle in (0, 60, 120):
        s = to_local(np.stack([x, y, slot], 1), (0, 0, 0), rot(roll=angle))
        jacket = np.maximum(jacket, -box(s, (0, 0, 0), (0.05, 0.0055, 0.019), 0.005))
    jacket = np.maximum(jacket, -cyl(q, 2, 0, 0, 0.42, 0.99, 0.0205))
    parts.add(jacket, PARK)
    parts.add(cyl(q, 2, 0, 0, 0.40, 1.00, 0.0105), BLUED)
    flash = np.maximum(cone(q, 0, 0, 0.965, 1.035, 0.017, 0.029), -cone(q, 0, 0, 0.975, 1.05, 0.010, 0.024))
    parts.add(flash, BLUED)
    parts.add(cyl(q, 2, 0, 0, 0.415, 0.44, 0.030, 0.003), BLUED)                         # trunnion ring
    parts.add(box(q, (0, 0.036, 0.945), (0.0028, 0.014, 0.006), 0.001), BLUED)           # front sight
    parts.add(box(q, (0, 0.026, 0.945), (0.012, 0.004, 0.010), 0.002), BLUED)
    for side in (-1, 1):                                                                 # folded bipod
        parts.add(capsule(q, (side * 0.012, -0.031, 0.52), (side * 0.016, -0.036, 0.86), 0.0048), BLUED)
    parts.add(box(q, (0, -0.030, 0.50), (0.022, 0.006, 0.012), 0.003), BLUED)
    g = to_local(q, (0, -0.045, 0.045), rot(pitch=-14))                                  # pistol grip
    parts.add(box(g, (0, -0.045, 0), (0.014, 0.048, 0.019), 0.008), WOOD)
    parts.add(box(q, (0, -0.050, 0.095), (0.004, 0.012, 0.020), 0.003), BLUED)           # trigger guard
    stock = to_local(q, (0, -0.010, -0.01), rot(pitch=7))
    parts.add(box(stock, (0, -0.012, -0.16), (0.019, 0.036, 0.15), 0.012), WOOD)
    if belt:
        tray_x = repeat(x, -0.006 + feed * 0.0135, 0.0135, -6, 0)
        t = np.stack([tray_x, y - 0.0305, z], 1)
        hang_y = repeat(y, 0.012 + feed * 0.0135, 0.0135, -22, 0)
        lean = -0.092 - 0.05 * np.clip(-y, 0, 1)
        hg = np.stack([x - lean, hang_y, z], 1)
        for grid, to in ((t, parts), (hg, hang)):
            case = cyl(grid, 2, 0, 0, 0.166, 0.214, 0.0057, 0.001)
            case = np.minimum(case, cone(grid, 0, 0, 0.214, 0.224, 0.0057, 0.0042))
            to.add(case, BRASS)
            to.add(np.minimum(cone(grid, 0, 0, 0.224, 0.244, 0.0041, 0.0012), cyl(grid, 2, 0, 0, 0.220, 0.226, 0.0042)), COPPER)
            to.add(cyl(grid, 2, 0, 0, 0.183, 0.197, 0.0066, 0.001), BLUED)               # link
        parts.add(box(q, (-0.048, 0.0305, 0.190), (0.042, 0.0012, 0.006)), BLUED)
        strap = box(np.stack([x - lean, y, z], 1), (0, -0.142, 0.190), (0.0012, 0.156, 0.006))
        hang.add(strap, BLUED)
    if show == 'hang':
        return hang.d, hang.m
    if hands:
        hand(parts, q, (0.0, -0.090, 0.040), rot(pitch=-14), (0.12, -0.26, -0.40), front=0.019, width=0.014)
        if left_hand:       # steadying the receiver from underneath, ahead of the belt
            grip = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], F)
            hand(parts, q, (0.0, -0.036, 0.345), grip, (-0.12, -0.30, -0.36), left=True, front=0.027, width=0.008, style='cradle')
    if show == 'all':
        closer = hang.d < parts.d
        return np.where(closer, hang.d, parts.d), np.where(closer, hang.m, parts.m)
    return parts.d, parts.m


def revolver(q, swing=0.0, turn=0.0, loaded=6, hammer=0.0, hands=True):
    parts = Parts(len(q))
    x, y, z = q[:, 0], q[:, 1], q[:, 2]
    frame = box(q, (0, -0.012, 0.022), (0.0085, 0.020, 0.050), 0.004)
    frame = np.minimum(frame, box(q, (0, 0.0275, 0.026), (0.0075, 0.0045, 0.046), 0.002))     # top strap
    frame = np.minimum(frame, box(q, (0, 0.006, -0.012), (0.0085, 0.026, 0.008), 0.004))      # recoil shield
    frame = np.minimum(frame, box(q, (0, 0.008, 0.064), (0.0085, 0.024, 0.008), 0.003))
    frame = np.maximum(frame, -cyl(q, 2, 0, 0, -0.002, 0.052, 0.0235))                        # cylinder window
    frame = np.maximum(frame, -box(q, (0, 0.034, -0.008), (0.0022, 0.004, 0.02)))             # sight notch
    parts.add(frame, BLUED)
    barrel = np.minimum(cyl(q, 2, 0, 0.012, 0.066, 0.205, 0.0098, 0.001), cyl(q, 2, 0, -0.006, 0.066, 0.185, 0.0068, 0.002))
    barrel = np.minimum(barrel, box(q, (0, 0.0235, 0.135), (0.0035, 0.003, 0.068), 0.001))    # rib
    barrel = np.maximum(barrel, -cyl(q, 2, 0, 0.012, 0.18, 0.21, 0.0056))
    parts.add(barrel, BLUED)
    parts.add(box(q, (0, 0.031, 0.192), (0.0016, 0.007, 0.010), 0.0008), BARE)                # front sight
    c = to_local(q, (-0.034 * swing, -0.016 * swing, 0), rot(roll=turn + 55 * swing))         # cylinder on its crane
    drum = cyl(c, 2, 0, 0, 0.0, 0.049, 0.0222, 0.0015)
    ang = np.arctan2(c[:, 1], c[:, 0])
    rad = np.hypot(c[:, 0], c[:, 1])
    sector = (ang + np.pi / 6) % (np.pi / 3) - np.pi / 6
    cx_, cy_ = rad * np.cos(sector), rad * np.sin(sector)
    cham = np.stack([cx_ - 0.0138, cy_, c[:, 2]], 1)
    drum = np.maximum(drum, -cyl(cham, 2, 0, 0, -0.01, 0.06, 0.0054))
    sector2 = ang % (np.pi / 3) - np.pi / 6
    flute = np.stack([rad * np.cos(sector2) - 0.0245, rad * np.sin(sector2), c[:, 2]], 1)
    drum = np.maximum(drum, -capsule(flute, (0, 0, 0.022), (0, 0, 0.06), 0.0062))
    parts.add(drum, BLUED)
    index = np.floor((ang + np.pi / 6) / (np.pi / 3)).astype(int) % 6
    full = index < loaded
    head = cyl(cham, 2, 0, 0, -0.0012, 0.03, 0.0052, 0.0006)
    parts.add(np.where(full, head, 1e9), BRASS)
    parts.add(np.where(full, cyl(cham, 2, 0, 0, -0.0016, 0.001, 0.0019), 1e9), COPPER)        # primer
    parts.add(cyl(c, 2, 0, 0, -0.004, 0.0, 0.0055, 0.001), BARE)                              # ratchet
    if swing > 0.05:
        parts.add(capsule(q, (0, -0.016, 0.055), (-0.034 * swing, -0.016 * swing, 0.050), 0.004), BLUED)   # crane
    hm = to_local(q, (0, 0.012, -0.020), rot(pitch=-hammer))
    parts.add(np.minimum(box(hm, (0, 0.016, -0.002), (0.0032, 0.014, 0.0055), 0.002),
                         box(hm, (0, 0.030, -0.012), (0.0046, 0.003, 0.008), 0.002)), BARE)
    g = to_local(q, (0, -0.032, -0.014), rot(pitch=-24))
    parts.add(box(g, (0, -0.034, 0), (0.0080, 0.044, 0.017), 0.005), BLUED)                    # grip frame
    for side in (-1, 1):
        parts.add(box(g, (side * 0.0098, -0.036, 0), (0.0048, 0.040, 0.0155), 0.0045), WOOD)
    if hands:
        hand(parts, q, (0.0, -0.058, -0.004), rot(pitch=-24), (0.09, -0.24, -0.38), front=0.021, width=0.0146, cuff=0.034)
    return parts.d, parts.m


def shotgun(q, open_=0.0, shells=2, slide=(0.0, 0.0), cock=0.0, left_hand=True, hands=True):
    parts = Parts(len(q))
    b = to_local(q, (0, -0.030, 0.030), rot(pitch=-open_)) + np.array([0, -0.030, 0.030], F)  # barrels, about the hinge pin
    bx = np.abs(b[:, 0])
    pair = np.stack([bx - 0.0128, b[:, 1], b[:, 2]], 1)
    tubes = cyl(pair, 2, 0, 0, 0.001, 0.66, 0.0122, 0.001)
    tubes = np.maximum(tubes, -cyl(pair, 2, 0, 0, -0.01, 0.10, 0.0101))
    tubes = np.maximum(tubes, -cyl(pair, 2, 0, 0, 0.60, 0.67, 0.0096))
    tubes = np.minimum(tubes, box(b, (0, 0.0105, 0.33), (0.0040, 0.0030, 0.328), 0.001))      # top rib
    tubes = np.minimum(tubes, box(b, (0, -0.012, 0.33), (0.0040, 0.0030, 0.30), 0.001))
    tubes = np.minimum(tubes, box(b, (0, -0.020, 0.030), (0.012, 0.012, 0.030), 0.004))       # lump
    parts.add(tubes, BLUED)
    parts.add(sphere(b, (0, 0.0165, 0.648), 0.0032), BRASS)                                   # bead
    fore = box(b, (0, -0.026, 0.205), (0.0235, 0.0135, 0.105), 0.011)
    fore = np.maximum(fore, -cyl(pair, 2, 0, 0, 0.05, 0.40, 0.0126))
    parts.add(fore, WOOD)
    parts.add(box(b, (0, -0.028, 0.092), (0.020, 0.012, 0.012), 0.004), CASE)                 # fore-end iron
    for k in range(2):
        s = b - np.array([(-0.0128, 0.0128)[k], 0, 0], F)
        if shells > k or slide[k] > 0:
            back = slide[k] * 0.062
            parts.add(cyl(s, 2, 0, 0, -0.0030 - back, 0.004 - back, 0.0112, 0.0008), BRASS)
            parts.add(cyl(s, 2, 0, 0, -0.0036 - back, -0.002 - back, 0.0032), COPPER)
            if slide[k] > 0:
                parts.add(cyl(s, 2, 0, 0, 0.004 - back, 0.004, 0.0099), SHELL)
    x, y, z = q[:, 0], q[:, 1], q[:, 2]
    recv = box(q, (0, -0.010, -0.040), (0.0265, 0.0255, 0.040), 0.008)
    recv = np.minimum(recv, box(q, (0, -0.034, 0.030), (0.016, 0.008, 0.045), 0.004))         # action bar
    parts.add(recv, CASE)
    parts.add(box(q, (0, -0.002, -0.0015), (0.0262, 0.0200, 0.0016)), BARE)                   # standing breech
    lv = to_local(q, (0, 0.0165, -0.030), rot(yaw=-28 * min(1.0, open_ / 12.0)))
    parts.add(np.minimum(box(lv, (0, 0.002, -0.022), (0.0042, 0.0028, 0.024), 0.002), cyl(lv, 1, 0, 0, -0.002, 0.005, 0.0062, 0.001)), BLUED)
    for side in (-1, 1):                                                                      # outside hammers
        hm = to_local(q, (side * 0.0225, 0.004, -0.030), rot(pitch=-38 * cock))
        parts.add(np.minimum(box(hm, (0, 0.016, 0.004), (0.0034, 0.015, 0.0048), 0.002), box(hm, (0, 0.032, -0.006), (0.0050, 0.0032, 0.0075), 0.002)), BLUED)
        parts.add(cyl(q, 0, 0.004, -0.030, side * 0.0265 - 0.003, side * 0.0265 + 0.003, 0.0075, 0.001), CASE)
    parts.add(np.maximum(sdf_torus_x(q, (0, -0.048, -0.030), 0.019, 0.0028), -(y + 0.036)), BLUED)   # trigger guard
    st = to_local(q, (0, -0.014, -0.078), rot(pitch=14))
    wrist = cone_capsule(st, (0, 0, 0.0), (0, 0, -0.11), 0.0235, 0.021)
    butt = box(st, (0, -0.018, -0.25), (0.0215, 0.052, 0.15), 0.016)
    parts.add(smin(wrist, butt, 0.03), WOOD)
    if hands:
        hand(parts, q, (0.0, -0.022, -0.118), rot(pitch=-64), (0.12, -0.20, -0.42), front=0.022, width=0.021, cuff=0.034)
        if left_hand:
            grip = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], F)        # hand x -> up, y -> along the barrels, z -> right
            hand(parts, b, (0.0, -0.030, 0.215), grip, (-0.24, -0.26, -0.36), left=True, front=0.0235, width=0.010, style='cradle')
    return parts.d, parts.m


def sdf_torus_x(p, centre, major, minor):
    d = p - np.asarray(centre, F)
    ring = np.hypot(d[:, 1], d[:, 2]) - major
    return np.hypot(ring, d[:, 0]) - minor


# name: (model, placement (position, pitch, yaw, roll, scale), muzzles in gun space)
WEAPONS = {
    'mg': (machine_gun, ((0.112, -0.132, 0.30), 1.6, -2.6, -3.0, 1.2), [(0, 0, 1.04)]),
    'rv': (revolver, ((0.078, -0.066, 0.40), 2.0, -2.0, -3.0, 1.45), [(0, 0.012, 0.207)]),
    'sg': (shotgun, ((0.098, -0.112, 0.40), 1.4, -3.0, -4.0, 1.45), [(-0.0128, 0, 0.662), (0.0128, 0, 0.662)]),
}
# frame name: (pose change (dx, dy, dz, pitch, yaw, roll), model arguments, lit by the muzzle flash)
FRAMES = {
    'mg': [
        ('idle',   (0, 0, 0, 0, 0, 0), {}, 0),
        ('fire',   (0, 0, -0.006, 0.4, 0, 0), {}, 1),
        ('kick',   (0.002, -0.002, -0.016, 1.2, 0.3, 0.5), {'feed': 0.5}, 0),
        ('open1',  (0.0, -0.02, 0, -2, 1, 8), {'cover': 22, 'left_hand': False}, 0),
        ('open2',  (0.0, -0.03, 0, -3, 2, 14), {'cover': 42, 'left_hand': False, 'belt': 0}, 0),
        ('empty',  (0.0, -0.03, 0, -3, 2, 14), {'cover': 50, 'left_hand': False, 'belt': 0}, 0),
        ('belt',   (0.0, -0.03, 0, -3, 2, 14), {'cover': 50, 'left_hand': False}, 0),
        ('shut1',  (0.0, -0.02, 0, -2, 1, 8), {'cover': 20, 'left_hand': False}, 0),
    ],
    'rv': [
        ('idle',   (0, 0, 0, 0, 0, 0), {}, 0),
        ('fire',   (0, 0.002, -0.008, 2.5, 0, 0), {}, 1),
        ('kick',   (0, 0.012, -0.03, 13, 0.5, -1), {'turn': 30, 'hammer': 0}, 0),
        ('cock',   (0, 0.004, -0.01, 4, 0, 0), {'turn': 45, 'hammer': 40}, 0),
        ('open1',  (-0.01, 0.01, -0.02, 14, -4, 16), {'swing': 0.5}, 0),
        ('open2',  (-0.016, 0.02, -0.04, 26, -8, 30), {'swing': 1.0, 'loaded': 0}, 0),
        ('load2',  (-0.016, 0.02, -0.04, 26, -8, 30), {'swing': 1.0, 'loaded': 2, 'turn': 0}, 0),
        ('load4',  (-0.016, 0.02, -0.04, 26, -8, 30), {'swing': 1.0, 'loaded': 4, 'turn': 0}, 0),
        ('load6',  (-0.016, 0.02, -0.04, 26, -8, 30), {'swing': 1.0, 'loaded': 6}, 0),
    ],
    'sg': [
        ('idle',   (0, 0, 0, 0, 0, 0), {}, 0),
        ('fire',   (0, 0.002, -0.012, 2.0, 0, 0), {}, 1),
        ('kick',   (0, 0.014, -0.05, 11, 0.6, -2), {}, 0),
        ('open1',  (-0.004, 0.012, -0.03, 6, -2, 10), {'open_': 16, 'shells': 2}, 0),
        ('open2',  (-0.01, 0.03, -0.06, 14, -5, 22), {'open_': 38, 'shells': 0, 'left_hand': False}, 0),
        ('load1a', (-0.01, 0.03, -0.06, 14, -5, 22), {'open_': 38, 'shells': 0, 'slide': (0.9, 0), 'left_hand': False}, 0),
        ('load1',  (-0.01, 0.03, -0.06, 14, -5, 22), {'open_': 38, 'shells': 1, 'left_hand': False}, 0),
        ('load2a', (-0.01, 0.03, -0.06, 14, -5, 22), {'open_': 38, 'shells': 1, 'slide': (0, 0.9), 'left_hand': False}, 0),
        ('load2',  (-0.01, 0.03, -0.06, 14, -5, 22), {'open_': 38, 'shells': 2, 'left_hand': False}, 0),
    ],
}
# The lit range as the weapon in the shooter's hands sees it (camera space = room space): the pair of tubes on
# the next beam ahead (three points along it, the first casting the shadows), the pair over the firing line
# itself, the pale walls either side, the floor underneath, the flooded far wall, and the nearest caged lamp,
# which in a room this bright is only a warm touch on the left. With the ambient term it is gen_art.py's room.
ROOM_LIGHTS = [
    (None, (0.0, 2.85, 3.0), (1.00, 0.97, 0.88), 22.0, 0.002),
    (None, (-0.9, 2.85, 2.6), (1.00, 0.97, 0.88), 8.0, 0.002),
    (None, (0.9, 2.85, 3.4), (1.00, 0.97, 0.88), 8.0, 0.002),
    (None, (0.0, 2.85, 0.0), (1.00, 0.97, 0.88), 18.0, 0.002),
    (None, (-4.2, 1.2, 6.0), (1.00, 0.62, 0.30), 5.0, 0.002),
    ((-1.00, 0.15, 0.15), None, (0.92, 0.95, 0.92), 0.40),
    ((1.00, 0.15, 0.15), None, (0.92, 0.95, 0.92), 0.40),
    ((0.10, 0.05, 1.00), None, (1.00, 0.95, 0.85), 0.28),
    ((0.10, -1.00, 0.10), None, (0.78, 0.80, 0.82), 0.30),
]
WEAPON_AMBIENT = 0.38
# the machine gun's hanging belt, once for every pose that has a belt
FRAMES['mg'] += [(name + '_hang', pose, dict(args, show='hang'), lit) for name, pose, args, lit in FRAMES['mg'] if args.get('belt', 1)]
CANVAS = (64, 36, 352, 256)        # screen rectangle the weapon may occupy (32 px spill right and below)


def weapon_frame(job):
    """Render one frame. Returns (weapon, name, rgb, mask, (x0, y0), [(mx, my), ...])."""
    weapon, name = job
    model, (at, pitch, yaw, roll, scale), muzzles = WEAPONS[weapon]
    _, (dx, dy, dz, dp, dyaw, droll), args, lit = next(f for f in FRAMES[weapon] if f[0] == name)
    matrix = rot(pitch + dp, yaw + dyaw, roll + droll)
    origin = np.array([at[0] + dx, at[1] + dy, at[2] + dz], F)
    local = lambda p: to_local(p, origin, matrix, scale)

    def scene(p):
        d, m = model(local(p), **args)
        return d * scale, m

    world = lambda q: origin + (np.asarray(q, F) * scale) @ matrix.T
    points = [sdf.project(world(m)) for m in muzzles]
    lights = list(ROOM_LIGHTS)
    ambient, tint = WEAPON_AMBIENT, (0.94, 0.97, 1.0)
    if lit:     # the fireball: close, warm, reaching round corners, fading towards the shooter
        colour, power, soft = {'mg': ((1.0, 0.80, 0.46), 4.5, 0.14), 'rv': ((1.0, 0.66, 0.30), 1.1, 0.06), 'sg': ((1.0, 0.60, 0.26), 7.0, 0.16)}[weapon]
        centre = np.mean([world(m) for m in muzzles], 0) + matrix[:, 2] * 0.04 * scale + matrix[:, 1] * 0.07 * scale - matrix[:, 0] * 0.03 * scale
        lights.append((None, centre, colour, power, soft, 0.9))
        ambient, tint = WEAPON_AMBIENT + 0.20, (1.0, 0.84, 0.62)
    rgb, mask = sdf.render(scene, weapon_shade(local, scene), CANVAS, ss=2, t_far=2.6, lights=lights, ambient=ambient, ambient_colour=tint)
    rgb, mask, (ox, oy) = sdf.trim(rgb, mask)
    return weapon, name, rgb, mask, (CANVAS[0] + ox, CANVAS[1] + oy), points


# -------------------------------------------------------------- creatures --
CREATURE_Z = 3.6            # rendered this far away: 256 / 3.6 = 71.1 pixels to the metre
CREATURE_BOX = (106, 46, 214, 178)
# frame: (sway phase, eyelid 0 open .. 1 shut, wounded)
CREATURE_FRAMES = [(0.0, 0.0, 0), (0.25, 0.0, 0), (0.5, 0.0, 0), (0.75, 0.0, 0), (0.1, 1.0, 0), (0.0, 0.25, 1), (0.5, 0.25, 1)]


def creature(q, phase=0.0, lid=0.0, wounded=0):
    """A "gorb": a floating knot of raw muscle round one eye. Faces -z."""
    parts = Parts(len(q))
    # Meat: big bulges that swell and sink in turn as the frames go round (the
    # throb), corded muscle running over them, and fat veins standing proud.
    beat = np.sin(phase * 6.283)
    swell = np.sin(phase * 6.283 + 7.0 * n3(q, 2.4, 34, 2))
    cords = np.abs(np.sin(q[:, 0] * 9.5 + q[:, 2] * 4 + 5.0 * n3(q, 3.2, 40, 2)))
    veins = smooth(0.040, 0.0, np.abs(n3(q, 9, 42, 3) - 0.5))
    lump = (0.085 * (n3(q, 3.6, 30, 3) - 0.5) * (1.0 + 0.5 * swell) + 0.010 * (n3(q, 17, 31, 2) - 0.5)
            - 0.020 * swell - 0.030 * cords ** 0.5 - 0.012 * veins * (1.0 + 0.5 * beat))
    girth = 1.0 + 0.030 * beat
    body = ellipsoid(q, (0, 0, 0), (0.40 * girth, 0.37 * girth, 0.38 * girth)) + lump
    body = smin(body, ellipsoid(q, (0, 0.06, -0.24), (0.27, 0.25, 0.20)) + lump, 0.08)       # brow round the eye
    socket = sphere(q, (0, 0.06, -0.335), 0.165)
    body = np.maximum(body, -socket)
    mouth = ellipsoid(q, (0, -0.215, -0.30), (0.215, 0.050 + 0.012 * np.sin(phase * 6.283), 0.16))
    body = np.maximum(body, -mouth)
    if wounded:
        body = np.maximum(body, -(sphere(q, (-0.27, 0.20, -0.22), 0.13) + 0.03 * (n3(q, 30, 32, 2) - 0.5)))
        body = np.maximum(body, -(sphere(q, (0.30, -0.02, -0.22), 0.07) + 0.02 * (n3(q, 40, 33, 2) - 0.5)))
    sway = np.sin(phase * 6.283)
    sway2 = np.cos(phase * 6.283)
    for k, (tx, tz, long) in enumerate(((-0.24, 0.02, 0.50), (-0.10, -0.10, 0.62), (0.05, 0.06, 0.70), (0.19, -0.06, 0.55), (0.27, 0.08, 0.42))):
        a = np.array([tx, -0.28, tz])
        b = a + [0.05 * sway * (1 if k % 2 else -1), -long * 0.45, 0.04 * sway2]
        c = b + [0.09 * sway2 * (1 if k % 2 else -1), -long * 0.55, -0.05 * sway]
        body = smin(body, cone_capsule(q, a, b, 0.060, 0.034), 0.05)
        body = smin(body, cone_capsule(q, b, c, 0.034, 0.010), 0.02)
    parts.add(body, HIDE)
    parts.add(np.maximum(np.minimum(socket + 0.012, mouth + 0.010), body - 0.012), GUM)      # raw lining
    if wounded:
        parts.add(np.maximum(np.minimum(sphere(q, (-0.27, 0.20, -0.22), 0.14), sphere(q, (0.30, -0.02, -0.22), 0.08)), body - 0.015), WOUND)
    eye = sphere(q, (0, 0.06, -0.325), 0.150)
    parts.add(eye, EYE)
    if lid > 0:                                                                               # lids close from above and below
        shut = np.maximum(sphere(q, (0, 0.06, -0.325), 0.158), np.minimum(q[:, 1] - 0.06 - 0.16 * (1 - lid), -(q[:, 1] - 0.06) - 0.20 * (1 - lid)) * -1)
        parts.add(shut, HIDE)
    for row, (ty, up) in enumerate(((-0.172, -1), (-0.262, 1))):                              # teeth
        tx = repeat(q[:, 0], 0.0 if row else 0.03, 0.058, -3, 2 if not row else 3)
        size = 0.062 - 0.03 * np.abs(q[:, 0]) / 0.2
        t = np.stack([tx, q[:, 1] - ty, q[:, 2] + 0.385 - 0.25 * q[:, 0] ** 2 * 6], 1)
        parts.add(cone_capsule(t, (0, 0, 0), (0, -0.07 * up, -0.012), 0.017, 0.003) * 0.8, TOOTH)
    for side in (-1, 1):                                                                      # horns
        a = np.array([side * 0.24, 0.26, -0.05])
        b = a + [side * 0.16, 0.20, -0.02]
        c = b + [side * 0.03, 0.22, -0.08]
        parts.add(np.minimum(cone_capsule(q, a, b, 0.070, 0.042), cone_capsule(q, b, c, 0.042, 0.006)), HORN)
    for k in range(4):                                                                        # bony studs along the top
        parts.add(cone_capsule(q, (-0.12 + 0.08 * k, 0.33, -0.05 + 0.02 * k), (-0.13 + 0.085 * k, 0.43, -0.02), 0.03, 0.004), HORN)
    return parts.d, parts.m


def creature_shade(local, gold):
    def shade(mat, p, n, wear):
        q = local(p)
        count = len(q)
        alb = np.zeros((count, 3), F)
        spec = np.full(count, 0.5, F)
        shiny = np.full(count, 30, F)
        metal = np.zeros(count, F)
        sel = mat == HIDE
        fibre = vnoise(q[:, 0] * 26 + 3.0 * n3(q, 6, 40), q[:, 1] * 7 + q[:, 2] * 5, 41)      # muscle strands
        vein = np.abs(n3(q, 9, 42, 3) - 0.5)
        blotch = n3(q, 5, 43)
        cords = np.abs(np.sin(q[:, 0] * 9.5 + q[:, 2] * 4 + 5.0 * n3(q, 3.2, 40, 2)))
        marble = smooth(0.60, 0.72, vnoise(q[:, 0] * 30 + 4 * n3(q, 7, 50), q[:, 1] * 13 + q[:, 2] * 11, 51))
        if gold:
            c = mix([0.42, 0.26, 0.03], [0.80, 0.62, 0.16], smooth(0.2, 0.8, fibre))
            c = mix(c, [0.20, 0.10, 0.02], smooth(0.03, 0.0, vein) * 0.8)
            metal[sel], spec[sel], shiny[sel] = 0.7, 0.9, 40
        else:
            c = mix([0.26, 0.030, 0.035], [0.62, 0.15, 0.13], smooth(0.2, 0.8, fibre))        # raw red muscle
            c = mix(c, [0.10, 0.008, 0.015], smooth(0.22, 0.0, cords) * 0.9)                  # dark between the cords
            c = mix(c, [0.56, 0.40, 0.32], smooth(0.55, 0.75, blotch) * 0.45)                 # pale fat
            c = mix(c, [0.66, 0.52, 0.40], marble * 0.7)                                      # threads of gristle
            c = mix(c, [0.16, 0.02, 0.10], smooth(0.040, 0.0, vein) * 0.9)                    # purple veins
            c = mix(c, [0.10, 0.004, 0.008], smooth(0.62, 0.80, n3(q, 13, 52, 3)) * 0.7)      # clotted patches
            spec[sel], shiny[sel] = 1.0, 55                                                   # wet
            c = mix(c, [0.10, 0.03, 0.04], smooth(-0.15, -0.6, q[:, 1]) * 0.6)                # blackening tentacles
        alb[sel] = c[sel]
        sel = mat == EYE
        if sel.any():
            e = q - np.array([0, 0.06, -0.325], F)
            ang = np.arccos(np.clip(-e[:, 2] / 0.150, -1, 1))                                 # from the pole that faces the viewer
            around = np.arctan2(e[:, 1], e[:, 0])
            white = mix([0.74, 0.70, 0.56], [0.55, 0.10, 0.08], smooth(0.5, 0.0, np.abs(vnoise(around * 5, ang * 9, 44) - 0.5) * 8) * smooth(0.45, 1.1, ang))
            iris = mix([0.55, 0.60, 0.10], [0.16, 0.30, 0.06], smooth(0.2, 0.9, vnoise(around * 14, ang * 5, 45)))
            iris = mix(iris, [0.06, 0.08, 0.02], smooth(0.44, 0.52, ang))
            c = np.where((ang < 0.52)[:, None], iris, white)
            slit = (np.abs(e[:, 0]) < 0.018 * np.clip(1 - (e[:, 1] / 0.075) ** 2, 0, 1) ** 0.5 + 0.002) & (np.abs(e[:, 1]) < 0.075)
            c = np.where(slit[:, None], [0.01, 0.01, 0.01], c)
            alb[sel] = c[sel]
            spec[sel], shiny[sel] = 1.3, 90
        for kind, colour, s in ((TOOTH, mix([0.70, 0.64, 0.42], [0.40, 0.30, 0.16], smooth(0.4, 0.8, n3(q, 40, 46))), 0.6),
                                (GUM, np.array([0.22, 0.02, 0.035], F) * (0.6 + 0.8 * n3(q, 30, 47))[:, None], 0.8),
                                (WOUND, np.array([0.34, 0.01, 0.012], F) * (0.5 + 1.0 * n3(q, 45, 48))[:, None], 1.2),
                                (HORN, mix([0.46, 0.41, 0.29], [0.20, 0.16, 0.10], smooth(0.3, 0.7, vnoise(q[:, 1] * 55 + q[:, 0] * 20, q[:, 0] * 6, 49))), 0.35)):
            sel = mat == kind
            alb[sel] = np.broadcast_to(colour, alb.shape)[sel]
            spec[sel] = s

        def height(q):      # strands and cords for the light to catch
            return 0.012 * vnoise(q[:, 0] * 26 + 3.0 * n3(q, 6, 40), q[:, 1] * 7 + q[:, 2] * 5, 53)
        e = 0.004
        h0 = height(q)
        grad = np.stack([(height(local(p + np.array(axis, F) * e)) - h0) / e for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))], 1)
        grad -= (grad * n).sum(1)[:, None] * n
        bumped = n - np.clip(grad, -1.2, 1.2) * (mat == HIDE)[:, None]
        bumped /= np.sqrt((bumped * bumped).sum(1))[:, None]
        return alb, spec, shiny, metal, bumped
    return shade


# The lit range as a creature anywhere in it is lit (directions, so it holds for the whole room): the rows of
# tubes overhead (casting the shadows), the pale walls either side, the floor underneath, the flooded far wall
# behind (a wet rim), and the room behind the shooter. With the ambient term it is the light of gen_art.py's
# room, which is bright all over: flesh in it is lit flesh with soft shade underneath, not a dark shape.
CREATURE_LIGHTS = [
    ((-0.12, 1.00, -0.22), None, (1.00, 0.97, 0.88), 2.10),
    ((-1.00, 0.20, -0.10), None, (0.92, 0.95, 0.92), 0.50),
    ((1.00, 0.20, -0.10), None, (0.92, 0.95, 0.92), 0.50),
    ((0.00, -1.00, -0.15), None, (0.78, 0.80, 0.82), 0.48),
    ((0.10, 0.25, 1.00), None, (1.00, 0.95, 0.85), 0.55),
    ((0.05, 0.30, -1.00), None, (0.95, 0.95, 0.92), 0.55),
]
CREATURE_AMBIENT = 0.50


def creature_frame(job):
    """Returns (gold, frame, rgb, mask, coverage) at full size."""
    gold, frame = job
    phase, lid, wounded = CREATURE_FRAMES[frame]
    origin = np.array([0, 0, CREATURE_Z], F)
    matrix = rot(4 * np.sin(phase * 6.283), 0, 3 * np.cos(phase * 6.283))
    local = lambda p: to_local(p, origin, matrix)
    scene = lambda p: (lambda r: (r[0] * 0.8, r[1]))(creature(local(p), phase, lid, wounded))
    rgb, mask = sdf.render(scene, creature_shade(local, gold), CREATURE_BOX, ss=3, t_near=2.4, t_far=4.8, steps=110,
                           ambient=CREATURE_AMBIENT, ambient_colour=(0.94, 0.97, 1.0), lights=CREATURE_LIGHTS)
    return gold, frame, rgb, mask


# ---------------------------------------------------------- muzzle flashes --
FLASH_BURSTS = 4            # pictures 0..3 are bursts, picked at random per shot; picture 4 is the dying ember
FLASH_SIZE = {'mg': 84, 'rv': 72, 'sg': 124}


def flash(weapon, variant):
    """A muzzle flash as the shooter sees it, looking along the barrel:
    burning gas thrown outwards, white-hot at the muzzle and thinning to dull
    orange, with no outline. Returns rgb and a mask; the mask is stippled where
    the gas thins so the room shows through."""
    size = FLASH_SIZE[weapon]
    seed = {'mg': 11, 'rv': 23, 'sg': 37}[weapon] + variant * 7
    rng = np.random.default_rng(seed)
    ys, xs = np.mgrid[0:size, 0:size]
    x, y = (xs + 0.5 - size / 2) / (size / 2), (ys + 0.5 - size / 2) / (size / 2)
    r, a = np.hypot(x, y), np.arctan2(y, x)
    turb = fbm(x * 4 + seed, y * 4 - seed, 4, seed)
    fine = fbm(x * 11 - seed, y * 11, 3, seed + 1)
    smoke = np.zeros_like(r)

    def jet(angle, length, width):
        """A tongue of gas from the centre: thin, ragged, fading along its length."""
        along = x * np.cos(angle) + y * np.sin(angle)
        across = -x * np.sin(angle) + y * np.cos(angle)
        w = width * (0.35 + 1.1 * np.clip(along, 0, 1) ** 0.6)
        body = np.exp(-(across / w) ** 2) * np.exp(-np.clip(along, 0, 9) / length) * (along > -0.02)
        return body * (0.45 + 1.1 * fbm(along * 9 + seed, across * 30 + angle * 5, 3, seed + 2))

    if variant >= FLASH_BURSTS:                 # ember: a dull glow and a curl of smoke
        heat = 0.42 * np.exp(-(r / 0.16) ** 2) * (0.6 + 0.8 * fine)
        smoke = np.exp(-(((x - 0.05) / 0.34) ** 2 + ((y + 0.22) / 0.42) ** 2)) * smooth(0.38, 0.62, turb) * (0.9 if weapon == 'sg' else 0.6)
    elif weapon == 'mg':                        # slotted flash cone: three or four thin spikes, a small core
        count = 3 + variant % 2
        start = rng.uniform(0, 6.283)
        heat = 1.35 * np.exp(-(r / 0.12) ** 2)
        for k in range(count):
            heat = heat + jet(start + k * 6.283 / count + rng.uniform(-0.3, 0.3), rng.uniform(0.20, 0.42), rng.uniform(0.035, 0.06))
        heat = heat + 0.25 * np.exp(-(r / 0.30) ** 2) * turb
    elif weapon == 'rv':                        # short barrel: a compact ball, side jets from the cylinder gap, a lick upwards
        lump = 0.26 + 0.12 * fbm(a * 2.2 + seed, r * 3, 3, seed + 3)
        heat = 1.4 * np.exp(-(r / lump) ** 2) * (0.55 + 0.9 * turb)
        heat = heat + 0.8 * jet(rng.uniform(-0.15, 0.15), rng.uniform(0.16, 0.26), 0.05) + 0.8 * jet(3.1416 + rng.uniform(-0.15, 0.15), rng.uniform(0.16, 0.26), 0.05)
        heat = heat + 0.6 * jet(-1.5708 + rng.uniform(-0.4, 0.4), rng.uniform(0.14, 0.24), 0.07)
    else:                                       # two bores of slow powder: a big rolling fireball, torn at the edge, throwing sparks
        reach = 0.42 + 0.22 * fbm(a * 1.6 + seed, 0.5, 3, seed + 4) + 0.10 * np.cos(2 * a)
        heat = 1.3 * np.exp(-(r / reach) ** 2.4) * (0.35 + 1.25 * turb) + 0.5 * np.exp(-(r / 0.16) ** 2)
        for k in range(5):
            heat = heat + 0.5 * jet(rng.uniform(0, 6.283), rng.uniform(0.22, 0.40), rng.uniform(0.05, 0.09))
        smoke = 0.5 * np.exp(-(r / 0.8) ** 4) * smooth(0.50, 0.70, fbm(x * 3 - seed, y * 3, 3, seed + 5))
    heat = np.clip(heat * (0.85 + 0.3 * fine), 0, 1.6)
    stops = [(0.00, (0.35, 0.10, 0.02)), (0.25, (0.80, 0.34, 0.08)), (0.50, (1.00, 0.66, 0.24)), (0.80, (1.00, 0.90, 0.62)), (1.10, (1.00, 0.98, 0.90))]
    rgb = np.zeros(heat.shape + (3,))
    for (h0, c0), (h1, c1) in zip(stops, stops[1:]):
        t = np.clip((heat - h0) / (h1 - h0), 0, 1)
        rgb = np.where((heat >= h0)[..., None], np.asarray(c0) + (np.asarray(c1) - c0) * t[..., None], rgb)
    alpha = smooth(0.10, 0.42, heat)
    grey = np.array([0.30, 0.28, 0.25]) * (0.6 + 0.8 * fine)[..., None]
    rgb = np.where((alpha < 0.3)[..., None] & (smoke[..., None] > 0.1), grey, rgb)
    alpha = np.maximum(alpha, smoke * 0.75)
    if weapon == 'sg' and variant < FLASH_BURSTS or (weapon == 'rv' and variant < FLASH_BURSTS):
        for _ in range(46 if weapon == 'sg' else 10):       # sparks: short bright streaks flying outwards
            ang, rad = rng.uniform(0, 6.283), rng.uniform(0.35, 0.97)
            for step in range(int(rng.integers(1, 4))):
                px = int(size / 2 + np.cos(ang) * (rad - step * 0.035) * size / 2)
                py = int(size / 2 + np.sin(ang) * (rad - step * 0.035) * size / 2)
                if 0 <= px < size and 0 <= py < size:
                    rgb[py, px] = (1.0, 0.86 - 0.2 * step, 0.45 - 0.15 * step)
                    alpha[py, px] = 1.0
    threshold = (sdf_bayer(xs, ys) + 0.5) / 16.0
    return np.clip(rgb, 0, 1), alpha > threshold


def sdf_bayer(xs, ys):
    table = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
    return table[ys & 3, xs & 3]
