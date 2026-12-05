"""The weapons turned towards the aim. Each gun is ray-traced again for a grid
of aim points on the screen, swung about the shooter's shoulder until its
barrel points at that spot, so the game can show the gun truly aimed (in
perspective) where the light gun points. Uses the models, poses and lighting
of gen_sprites.py; cached on its own (build/gen/aim.cache).

    python tools/gen_aim.py        # preview sheet: build/gen/aim_preview.png
"""
import hashlib
import pickle
import sys
from pathlib import Path

import numpy as np

import gen_sprites
import sdf
from sdf import F, rot, to_local

COLS = list(range(0, 321, 40))          # aim x of each column of the grid
ROWS = [12, 62, 112, 162, 212]          # aim y of each row
POSES = {'mg': ['idle', 'idle_hang'], 'rv': ['idle'], 'sg': ['idle']}
FOLLOW = 1.0                            # how much of the way from the screen centre to the aim the barrel is laid
FOLLOW_DOWN = 0.8                       # a little less for aims below the centre: all the way and the gun sinks out of the picture
# Turned down about the grip, a gun lifts its back end and the cut ends of the
# arms into view. So for aims below the centre the turn is made about a point
# further back and lower (towards the elbow), all the way there at the bottom
# of the screen: the whole gun then sinks as it tips down, as a lowered gun does.
BACK = np.array([0.02, -0.08, -0.32], F)
BACK_MOST = 0.35                        # of the way there for the bottom row: further and the gun leaves the screen
CENTRE = (160, 112)
DEPTH = 5.0                             # the barrel is laid on the aim point this far away
CANVAS = (0, 0, 352, 256)


def placed(weapon, name, turn, back=0.0):
    """(origin, matrix, scale) of a pose after the turn `turn` (3x3) about the grip, or `back` (0-1) of the way to the elbow."""
    _, (at, pitch, yaw, roll, scale), _ = gen_sprites.WEAPONS[weapon]
    _, (dx, dy, dz, dp, dyaw, droll), _, _ = next(f for f in gen_sprites.FRAMES[weapon] if f[0] == name)
    matrix = rot(pitch + dp, yaw + dyaw, roll + droll)
    origin = np.array([at[0] + dx, at[1] + dy, at[2] + dz], F)
    pivot = np.array(at, F) + BACK * back   # the grip: the hands stay where they are, the gun turns in them
    return pivot + turn @ (origin - pivot), (turn @ matrix).astype(F), scale


def muzzle(weapon):
    return np.mean(np.array(gen_sprites.WEAPONS[weapon][2], F), 0)


def points_at(weapon, turn, back=0.0):
    """Screen point the barrel's line reaches DEPTH metres away."""
    origin, matrix, scale = placed(weapon, 'idle', turn, back)
    start = origin + (muzzle(weapon) * scale) @ matrix.T
    axis = matrix[:, 2]
    return np.array(sdf.project(start + axis * ((DEPTH - start[2]) / axis[2])))


def solve(weapon, aim, back=0.0):
    """Turn (pitch, yaw in degrees) that lays the barrel on screen point `aim`."""
    angles = np.zeros(2)
    for _ in range(30):
        here = points_at(weapon, rot(angles[0], angles[1]), back)
        error = np.array(aim, float) - here
        if np.abs(error).max() < 0.02:
            break
        jac = np.stack([(points_at(weapon, rot(angles[0] + (i == 0) * 0.1, angles[1] + (i == 1) * 0.1), back) - here) / 0.1 for i in range(2)], 1)
        angles = angles + np.linalg.solve(jac, error)
    return angles


def target(col, row):
    down = ROWS[row] - CENTRE[1]
    return CENTRE[0] + (COLS[col] - CENTRE[0]) * FOLLOW, CENTRE[1] + down * (FOLLOW_DOWN if down > 0 else FOLLOW)


def back_at(row):
    return BACK_MOST * max(0.0, (ROWS[row] - CENTRE[1]) / (ROWS[-1] - CENTRE[1]))


def frame(job):
    """Render one pose at one grid point. -> (weapon, name, col, row, rgb, mask, (x0, y0), [muzzles])."""
    weapon, name, col, row = job
    model, _, muzzles = gen_sprites.WEAPONS[weapon]
    _, _, args, _ = next(f for f in gen_sprites.FRAMES[weapon] if f[0] == name)
    back = back_at(row)
    pitch, yaw = solve(weapon, target(col, row), back)
    origin, matrix, scale = placed(weapon, name, rot(pitch, yaw), back)
    local = lambda p: to_local(p, origin, matrix, scale)

    def scene(p):
        d, m = model(local(p), **args)
        return d * scale, m

    points = [sdf.project(origin + (np.asarray(m, F) * scale) @ matrix.T) for m in muzzles]
    rgb, mask = sdf.render(scene, gen_sprites.weapon_shade(local, scene), CANVAS, ss=2, t_far=2.6, lights=list(gen_sprites.ROOM_LIGHTS),
                           ambient=0.15, ambient_colour=(0.9, 0.95, 1.0))
    rgb, mask, (ox, oy) = sdf.trim(rgb, mask)
    return weapon, name, col, row, rgb, mask, (CANVAS[0] + ox, CANVAS[1] + oy), points


def jobs():
    return [(w, name, c, r) for w, names in POSES.items() for name in names for r in range(len(ROWS)) for c in range(len(COLS))]


def render_all(cache_file):
    tools = Path(__file__).resolve().parent
    key = hashlib.sha256(b''.join((tools / n).read_bytes() for n in ('gen_aim.py', 'gen_sprites.py', 'sdf.py'))).hexdigest()
    if cache_file.exists():
        with open(cache_file, 'rb') as f:
            cached = pickle.load(f)
        if cached.get('key') == key:
            return cached
    print(f'rendering the weapons at {len(COLS) * len(ROWS)} aim points (cached afterwards)...', flush=True)
    main = sys.modules.get('__main__')
    if getattr(main, '__file__', None):
        import multiprocessing
        with multiprocessing.Pool(min(12, multiprocessing.cpu_count())) as pool:
            frames = pool.map(frame, jobs(), chunksize=1)
    else:
        frames = [frame(j) for j in jobs()]
    out = {'key': key, 'frames': frames}
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_file, 'wb') as f:
        pickle.dump(out, f)
    return out


def preview(picks, to):
    """A sheet of chosen (weapon, col, row) over grey, with the aim point and the muzzle marked."""
    from PIL import Image, ImageDraw
    import time
    sheet = Image.new('RGB', (320 * len(picks[0]), 224 * len(picks)), (70, 70, 70))
    for j, line in enumerate(picks):
        for i, (weapon, col, row) in enumerate(line):
            t = time.time()
            _, _, _, _, rgb, mask, (x0, y0), points = frame((weapon, 'idle', col, row))
            print(weapon, col, row, f'{time.time() - t:.1f}s', 'angles', solve(weapon, target(col, row), back_at(row)).round(1), 'muzzle', np.round(points[0]), flush=True)
            tile = np.full((256, 352, 3), 70, np.uint8)
            h, w = mask.shape
            part = tile[y0:y0 + h, x0:x0 + w]
            part[mask] = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)[mask]
            img = Image.fromarray(tile[:224, :320])
            d = ImageDraw.Draw(img)
            ax, ay = COLS[col], ROWS[row]
            d.line((points[0][0], points[0][1], ax, ay), fill=(255, 240, 200))
            d.ellipse((ax - 3, ay - 3, ax + 3, ay + 3), outline=(80, 160, 255))
            sheet.paste(img, (i * 320, j * 224))
    sheet.save(to)


if __name__ == '__main__':
    out = Path(__file__).resolve().parent.parent / 'build/gen/aim_preview.png'
    preview([[(w, 0, 4), (w, 4, 4), (w, 8, 4), (w, 2, 3), (w, 6, 3)] for w in ('mg', 'rv', 'sg')], out)
    print('wrote', out)
