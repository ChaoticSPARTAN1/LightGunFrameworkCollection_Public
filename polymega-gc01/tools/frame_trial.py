"""Which frame colour does the gun's camera see best on this screen, in this room?

Shows the frame in several colours around a bright picture while you aim at the middle of
the screen, measures how often the tracker locks on to each, and prints the best one.
Takes about 15 seconds.  Run it once per screen and room lighting, before calibrating:

    python tools/frame_trial.py
    python tools/frame_trial.py --colors blue,green,white --out captures/frame_trial

Pictures: every image in --pictures (default captures/game_pictures, which is private and
never part of a release) is a candidate; the brightest and a middling one are used.  With
no pictures a synthetic bright picture and a dark one are used.

Only reads from the gun (the input-state command).  Camera frames saved with --out show
the room: keep them private.
"""
import argparse
import collections
import glob
import json
import math
import os
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from pmgun import calibration  # noqa: E402
from pmgun.camera import open_camera  # noqa: E402
from pmgun.gunlink import GunLink  # noqa: E402
from pmgun.overlay import BORDER_COLORS, Layout, screen_size  # noqa: E402
from pmgun.tracker import BorderTracker  # noqa: E402

WIN = "pmgun frame trial"


def synthetic(sw, sh, bright):
    """A busy picture: sky gradient, white blocks at the edges, coloured discs."""
    rng = np.random.default_rng(3)
    img = np.zeros((sh, sw, 3), np.uint8)
    top, bottom = (255, 90) if bright else (70, 15)
    img[:] = np.linspace(top, bottom, sh).astype(np.uint8)[:, None, None]
    if bright:
        img[: sh // 4, : sw // 3] = 255
        img[sh // 2:, sw - sw // 8:] = 250
    for _ in range(24):
        c = (int(rng.integers(0, sw)), int(rng.integers(0, sh)))
        col = [(40, 40, 230), (40, 220, 240), (230, 120, 30), (255, 255, 255), (60, 200, 60)][int(rng.integers(5))]
        cv2.circle(img, c, int(sh * 0.05), col if bright else tuple(v // 3 for v in col), -1)
    return img


def load_pictures(folder, sw, sh):
    files = sorted(glob.glob(os.path.join(folder, "*.png")) + glob.glob(os.path.join(folder, "*.jpg"))) if folder else []
    imgs = []
    for f in files:
        im = cv2.imread(f)
        if im is not None and im.mean() > 12:
            imgs.append((float(im.mean()), f, im))
    if len(imgs) < 2:
        return [("synthetic bright", synthetic(sw, sh, True)), ("synthetic dark", synthetic(sw, sh, False))]
    imgs.sort(key=lambda e: e[0])
    picks = [imgs[-1], imgs[len(imgs) // 2]]            # the brightest and a middling one
    return [(os.path.basename(f), cv2.resize(im, (sw, sh), interpolation=cv2.INTER_LINEAR)) for _, f, im in picks]


def compose(lay, picture):
    scr = lay.render_base()
    if picture is not None:
        x0, y0, x1, y1 = lay.play
        scr[y0:y1, x0:x1] = picture[y0:y1, x0:x1]      # the frame covers the edge of a full-screen picture
    return scr


def banner(img, lines):
    h, w = img.shape[:2]
    s = h / 1080.0
    y = int(h * 0.42)
    for text in lines:
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.3 * s, max(2, int(3 * s)))
        x = (w - tw) // 2
        cv2.rectangle(img, (x - 20, y - th - 16), (x + tw + 20, y + 16), (0, 0, 0), -1)
        cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.3 * s, (255, 255, 255), max(2, int(3 * s)), cv2.LINE_AA)
        y += int(th * 2.2)
    return img


def view_limit(cal):
    """Widest the frame may be in the (undistorted) camera picture.  Aiming at a side edge of the
    screen puts the far side a whole frame-width away from the middle of the camera picture: it
    must still be in view."""
    cw, ch = cal.get("cam_size") or (640, 480)
    d = 0.5 * cw - 12.0                                   # furthest usable pixel from the centre
    return d * (1.0 + float(cal.get("k1") or 0.0) * (d / (0.5 * float(np.hypot(cw, ch)))) ** 2)


def quad_width(res):
    c = np.asarray(res.corners, dtype=float)              # TL TR BR BL, undistorted camera px
    return 0.5 * (np.linalg.norm(c[1] - c[0]) + np.linalg.norm(c[2] - c[3]))


class SimCap:
    """--sim: stands in for the gun's camera; it "sees" whatever was shown last, from a fixed pose."""
    def __init__(self, sw, sh):
        from pmgun.simcam import SimCamera
        self.cam = SimCamera(k1=0.25, k2=-0.03, bloom=0.5, vignette=0.4, noise=4.0, crosstalk=0.12, scale=min(1.0, 960.0 / sw))
        self.sw, self.sh, self.screen = sw, sh, None

    def read(self):
        if self.screen is None:
            return False, None
        return True, self.cam.render(self.screen, (0.5 * self.sw, 0.5 * self.sh), 1.4, 3.0, (0.05, 0.03))

    def release(self):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--colors", default="blue,green,red,white",
                    help="colours to try; when two do equally well the one listed first wins")
    ap.add_argument("--gutter", type=float, default=0.03)
    ap.add_argument("--border", type=float, default=0.035)
    ap.add_argument("--pictures", default=os.path.join(HERE, "captures", "game_pictures"))
    ap.add_argument("--seconds", type=float, default=1.7, help="time per colour and picture")
    ap.add_argument("--settle", type=float, default=0.7, help="part of that time ignored while the camera's exposure settles")
    ap.add_argument("--out", help="folder for the result (result.json, colour.txt) and two camera frames per test")
    ap.add_argument("--camera-name", default="CamE")
    ap.add_argument("--camera-index", type=int)
    ap.add_argument("--no-serial", action="store_true", help="do not wait for the trigger; start after 5 seconds")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--sim", action="store_true", help="no gun: a simulated camera looks at the screen (tests this tool)")
    a = ap.parse_args()
    colors = [c for c in a.colors.split(",") if c in BORDER_COLORS]
    if not colors:
        raise SystemExit("no known colour in --colors (choose from %s)" % ", ".join(BORDER_COLORS))
    sw, sh = screen_size()
    cal = calibration.load(os.path.join(HERE, "calibration.json"))
    if a.sim:
        cap = SimCap(sw, sh)
        cal = dict(cal, k1=0.25, aim_px=[320.0, 240.0], corner_roll=0, rotate=0)
    else:
        cap = open_camera(a.camera_name, a.camera_index)
        if cap is None or not cap.isOpened():
            raise SystemExit("Gun camera %r not found. Is the gun plugged in?" % a.camera_name)
    gun = None if (a.no_serial or a.sim) else GunLink().start()
    if a.out:
        os.makedirs(a.out, exist_ok=True)
    pictures = load_pictures(a.pictures, sw, sh)
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    if a.windowed:
        cv2.resizeWindow(WIN, sw // 2, sh // 2)
    else:
        cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    def show(img, ms=1):
        cap.screen = img
        cv2.imshow(WIN, img)
        k = cv2.waitKeyEx(ms)
        if k in (27, ord("q")):
            raise KeyboardInterrupt

    def close():
        cap.release()
        if gun is not None:
            gun.stop()
        cv2.destroyAllWindows()

    results, widths = [], []
    limit = view_limit(cal)
    try:
        # wait for the trigger with a white frame up, so the user is aiming at the screen; meanwhile
        # say whether they stand far enough back
        lay = Layout(sw, sh, border_frac=a.border, gutter_frac=a.gutter, color="white")
        trk = BorderTracker(k1=cal["k1"], aim_px=cal["aim_px"], corner_roll=cal["corner_roll"], rotate=cal["rotate"])
        trk.set_screen_quad(*lay.inner, outer=lay.outer)
        recent = collections.deque(maxlen=20)
        where = "Looking for the screen ..."
        t0 = time.time()
        while True:
            left = 5.0 - (time.time() - t0)
            msg = ["Aim at the middle of the screen and keep aiming there", where,
                   "Starting in %d ..." % max(0, int(left) + 1) if gun is None or gun.error
                   else "Pull the trigger to start  (Esc cancels)"]
            show(banner(compose(lay, None), msg), 30)
            ok, frame = cap.read()
            if ok:
                res = trk.track(frame, time.time(), smooth=False)
                recent.append(quad_width(res) if res.found else None)
                seen = [w for w in recent if w]
                if len(recent) >= 6 and 2 * len(seen) < len(recent):
                    where = "Frame not seen: aim at the middle, or step back"
                elif len(seen) >= 3:
                    w = float(np.median(seen))
                    where = ("Too close: step back about %.0f%%" % (100.0 * (w / limit - 1.0) + 5.0) if w > limit
                             else "Distance: good")
            if gun is not None and not gun.error:
                if gun.pressed("trigger"):
                    break
                if time.time() - t0 > 180:
                    raise SystemExit("no trigger pull within three minutes: nothing measured")
            elif left <= 0:
                break
        for pname, pic in pictures:
            for color in colors:
                lay = Layout(sw, sh, border_frac=a.border, gutter_frac=a.gutter, color=color)
                trk = BorderTracker(k1=cal["k1"], aim_px=cal["aim_px"], corner_roll=cal["corner_roll"], rotate=cal["rotate"])
                trk.border_color = color
                trk.set_screen_quad(*lay.inner, outer=lay.outer)
                scr = compose(lay, pic)
                t0 = time.time()
                frames = locked = glow = near = 0
                aims, modes, saved, times = [], {}, 0, []
                while time.time() - t0 < a.seconds:
                    show(scr)
                    ok, frame = cap.read()
                    now = time.time()
                    if not ok or now - t0 < a.settle:
                        continue
                    times.append(now)
                    frames += 1
                    res = trk.track(frame, now, smooth=False)
                    if res.found:
                        locked += 1
                        glow += bool(res.glow)
                        near += bool(res.near_edge)
                        modes[res.mode] = modes.get(res.mode, 0) + 1
                        aims.append(res.raw_xy)
                        widths.append(quad_width(res))
                    if a.out and saved < 2 and frames in (3, 12):
                        saved += 1
                        cv2.imwrite(os.path.join(a.out, "%s_%s_%d.jpg" % (color, os.path.splitext(pname)[0].replace(" ", "_"), saved)), frame)
                jitter = float(np.linalg.norm(np.std(np.array(aims), axis=0))) if len(aims) >= 5 else None
                fps = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 2 else 0.0
                results.append({"color": color, "picture": pname, "frames": frames, "locked": locked,
                                "lock": locked / frames if frames else 0.0, "glow": glow, "edge_of_view": near,
                                "modes": modes, "jitter_px": jitter, "camera_fps": fps})
    except KeyboardInterrupt:
        close()
        print("cancelled")
        return 2
    except BaseException:
        close()
        raise

    print("%-8s %-22s %7s %6s %6s %8s %6s  %s" % ("colour", "picture", "lock", "glare", "edge", "jitter", "fps", "edges used"))
    for r in results:
        print("%-8s %-22s %6.0f%% %6d %6d %8s %6.0f  %s" % (
            r["color"], r["picture"][:22], 100 * r["lock"], r["glow"], r["edge_of_view"],
            "%.1f px" % r["jitter_px"] if r["jitter_px"] is not None else "-", r["camera_fps"], r["modes"]))
    # A colour is as good as its worst picture, counted in steps of 10%.  Ties go to the colour listed
    # first: a coloured border stays apart from a bright picture when the camera over-exposes, which
    # this short test with a steady aim cannot fully show; white does not.
    score = {}
    for i, c in enumerate(colors):
        rs = [r for r in results if r["color"] == c]
        worst = min(r["lock"] for r in rs)
        score[c] = (math.floor(worst * 10 + 1e-9) / 10.0, -i, worst)
    best = max(colors, key=lambda c: score[c][:2])
    fps = float(np.mean([r["camera_fps"] for r in results])) if results else 0.0
    usable = score[best][2] >= 0.5
    told = ["Frame colour: %s (seen in %.0f%% of camera frames)" % (best, 100 * score[best][2]) if usable
            else "No frame colour chosen: keep the gun aimed at the middle"]
    if usable:
        print("\nbest frame colour: %s (locks on %.0f%% of camera frames on its worst picture)" % (best, 100 * score[best][2]))
    else:
        print("\nNO COLOUR CHOSEN: the best one (%s) locked on only %.0f%% of camera frames. Was the gun aimed at "
              "the middle of the screen the whole time?" % (best, 100 * score[best][2]))
    if score[best][2] < 0.8:
        print("NOTE: even the best colour loses the frame often. Stand further back, light the room more "
              "(the camera then exposes shorter), or lower the screen brightness.")
    if fps and fps < 45 and not a.sim:
        print("NOTE: the camera delivered only %.0f frames a second, which means it is exposing long because the "
              "room is dark. More room light gives a sharper, faster picture." % fps)
    # How much of the camera's view the frame fills.  Aiming at a side edge of the screen puts the far
    # side a whole frame-width away from the middle of the camera picture: it must still be in view.
    fill = None
    if widths:
        w = float(np.median(widths))
        fill = {"frame_width_px": w, "limit_px": limit}
        told.append("Too close: step back about %.0f%% before calibrating" % (100.0 * (w / limit - 1.0) + 5.0)
                    if w > limit else "Distance: good")
        if w > limit:
            print("NOTE: from where you stood the frame is %.0f px wide in the camera picture; above about %.0f px its "
                  "far side leaves the camera's view when you aim at the left or right edge of the screen. "
                  "Standing about %.0f%% further back fixes that." % (w, limit, 100.0 * (w / limit - 1.0) + 5.0))
        else:
            print("distance: fine (the frame is %.0f px wide in the camera picture, the limit is about %.0f px)" % (w, limit))
    # the result on the screen as well: the person holding the gun is not reading the console
    try:
        lay = Layout(sw, sh, border_frac=a.border, gutter_frac=a.gutter, color=best if usable else "white")
        t0 = time.time()
        while time.time() - t0 <(4.0 if usable and len(told) == 2 and told[1] == "Distance: good" else 9.0):
            show(banner(compose(lay, None), told), 50)
    except KeyboardInterrupt:
        pass
    close()
    if a.out:
        with open(os.path.join(a.out, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"best": best if usable else None, "worst_lock": score[best][2], "camera_fps": fps,
                       "screen": [sw, sh], "gutter": a.gutter, "border": a.border, "view": fill,
                       "results": results}, f, indent=1)
        colour_file = os.path.join(a.out, "colour.txt")
        if usable:
            with open(colour_file, "w", encoding="ascii") as f:
                f.write(best + "\n")
        elif os.path.exists(colour_file):
            os.remove(colour_file)
    return 0 if usable else 3


if __name__ == "__main__":
    sys.exit(main())
