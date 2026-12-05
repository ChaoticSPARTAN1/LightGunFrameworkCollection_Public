"""Accuracy test of the border tracker against the synthetic camera (no gun needed).

Renders the real overlay, views it through a simulated gun camera at many aim
points / distances / roll angles, and reports the error between the tracker's
answer and ground truth.  Scenes:

  clean        dark play area, ideal camera
  harsh        screen glow (bloom), dark corners, an extra lens term, colour leak, more noise
  glow         harsh, with the border badly over-exposed (thick halo around it)
  game         harsh camera + a bright "game picture" with white areas right up to the gutter
  game-green   the same picture with a green border
  game-blue    the same picture with a blue border

Usage: python tools/sim_test.py [--screen 1920x1080] [--save-dir captures] [--quick]
Exit code 0 if the current tracker is under 1% of screen width in every scene and
locks on at least 70% of the poses it could lock on in the clean scene.
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pmgun.overlay import Layout  # noqa: E402
from pmgun.simcam import SimCamera  # noqa: E402
from pmgun.tracker import BorderTracker  # noqa: E402


def game_picture(lay, rng):
    """A bright synthetic picture: sky gradient, white blocks at the edges, coloured sprites."""
    img = lay.render_base()
    x0, y0, x1, y1 = lay.play
    h, w = y1 - y0, x1 - x0
    sky = np.linspace(255, 90, h).astype(np.uint8)[:, None, None]
    img[y0:y1, x0:x1] = np.broadcast_to(sky, (h, w, 3))
    img[y0 + int(0.7 * h):y1, x0:x1] = (60, 150, 70)                    # ground
    img[y0:y0 + int(0.25 * h), x0:x0 + int(0.3 * w)] = 255                # white cloud touching two edges
    img[y0 + int(0.5 * h):y1, x1 - int(0.12 * w):x1] = 250                # white wall on the right edge
    for _ in range(18):
        p = lay.play_point(rng.uniform(0.05, 0.95), rng.uniform(0.05, 0.95))
        cv2.circle(img, (int(p[0]), int(p[1])), int(h * 0.04),
                   tuple(int(v) for v in rng.choice([[40, 40, 230], [40, 220, 240], [230, 120, 30], [255, 255, 255]])), -1)
    return img


def poses_for(lay, quick):
    poses = []
    for dist in ((1.4,) if quick else (1.0, 1.4, 2.0)):
        for roll in (-12, 0, 10):
            for off in ((0, 0), (0.35, 0.1), (-0.3, -0.15)):
                for fx in (0.1, 0.5, 0.9):
                    for fy in (0.12, 0.5, 0.88):
                        poses.append((lay.play_point(fx, fy), dist, roll, off))
    return poses


def run(tracker, cam, screen, poses, label, sw, collect=None):
    errs, miss, modes = [], 0, {"hole": 0, "outer": 0, "both": 0}
    t = 0.0
    for aim, dist, roll, off in poses:
        frame = cam.render(screen, aim, dist, roll, off)
        t += 0.02
        r = tracker.track(frame, t, smooth=False)
        if not r.found:
            miss += 1
            continue
        modes[r.mode] += 1
        errs.append(np.linalg.norm(r.raw_xy - np.array(aim)))
        if collect is not None and r.edge_pts is not None:
            collect.append(r.edge_pts)
    errs = np.array(errs) if errs else np.array([np.nan])
    print("  %-30s found %3d/%d (both %3d, outer %3d, inner %3d)  error px: mean %5.1f  median %5.1f  p95 %5.1f  max %6.1f  = %.2f%% of width"
          % (label, len(poses) - miss, len(poses), modes["both"], modes["outer"], modes["hole"], errs.mean(),
             np.median(errs), np.percentile(errs, 95), errs.max(), 100 * errs.mean() / sw))
    return errs, len(poses) - miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--screen", default="1920x1080")
    ap.add_argument("--k1", type=float, default=0.25, help="lens distortion of the simulated camera")
    ap.add_argument("--save-dir")
    ap.add_argument("--quick", action="store_true", help="one distance only")
    a = ap.parse_args()
    sw, sh = (int(v) for v in a.screen.lower().split("x"))
    scale = min(1.0, 960.0 / sw)
    harsh = dict(k1=a.k1, k2=-0.04, bloom=0.5, vignette=0.5, noise=5.0, crosstalk=0.12, scale=scale)
    scenes = [("clean", "white", dict(k1=a.k1, scale=scale), False),
              ("harsh", "white", harsh, False),
              ("glow", "white", dict(harsh, bloom=2.5, gain=1.3), False),
              ("game", "white", harsh, True),
              ("game-green", "green", harsh, True),
              ("game-blue", "blue", harsh, True)]
    worst, base_found, ok = 0.0, None, True
    for name, color, camargs, bright in scenes:
        lay = Layout(sw, sh, color=color)
        rng = np.random.default_rng(7)
        if bright:
            screen = game_picture(lay, rng)
        else:
            screen = lay.render_base()
            for _ in range(25):
                p = lay.play_point(rng.uniform(0.05, 0.95), rng.uniform(0.05, 0.95))
                cv2.circle(screen, (int(p[0]), int(p[1])), int(sh * 0.03),
                           tuple(int(v) for v in rng.choice([[40, 40, 230], [40, 220, 240], [230, 120, 30]])), -1)
        cam = SimCamera(**camargs)
        poses = poses_for(lay, a.quick)
        print("scene: %s" % name)

        def make(subpixel, outer):
            trk = BorderTracker()
            trk.border_color = color
            trk.set_screen_quad(*lay.inner, outer=lay.outer)
            trk.subpixel, trk.allow_outer = subpixel, outer
            trk.legacy_thresholds = not subpixel          # the "old method" row behaves like build 0.4.0
            return trk

        run(make(False, False), cam, screen, poses, "old method (build 0.4.0)", sw)
        sets = []
        trk = make(True, True)
        run(trk, cam, screen, poses, "new method, no lens fix", sw, sets)
        k1 = 0.0
        if len(sets) >= 12:
            k1, _, _ = trk.estimate_k1(sets[::max(1, len(sets) // 25)])
        print("  plumb-line lens estimate: k1=%.3f (simulated k1=%.3f k2=%.3f)" % (k1, cam.k1, cam.k2))
        trk = make(True, True)
        trk.k1 = k1 if len(sets) >= 12 else a.k1
        errs, found = run(trk, cam, screen, poses, "new method + lens fix", sw)
        if base_found is None:
            base_found = found
        worst = max(worst, float(np.nanmean(errs)) / sw)
        if found < 0.7 * base_found:
            ok = False
            print("  ** lock rate too low in this scene")
        if a.save_dir:
            aim, dist, roll, off = poses[len(poses) // 2]
            cv2.imwrite(os.path.join(a.save_dir, "sim_%s.png" % name), cam.render(screen, aim, dist, roll, off))
    ok = ok and worst < 0.01
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
