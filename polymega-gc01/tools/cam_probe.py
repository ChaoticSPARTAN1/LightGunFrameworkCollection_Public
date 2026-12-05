"""Open the gun camera read-only, report formats/properties and save sample frames.

Usage: python tools/cam_probe.py [--name CamE] [--frames 60] [--out captures]
Only reads UVC properties and frames; changes no camera settings.
"""
import argparse
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pmgun.camera import find_camera_index, open_camera  # noqa: E402

PROPS = ["FRAME_WIDTH", "FRAME_HEIGHT", "FPS", "FOURCC", "BRIGHTNESS", "CONTRAST", "SATURATION",
         "HUE", "GAIN", "EXPOSURE", "AUTO_EXPOSURE", "GAMMA", "SHARPNESS", "BACKLIGHT",
         "WB_TEMPERATURE", "AUTO_WB", "FOCUS", "AUTOFOCUS", "ZOOM"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="CamE")
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--out", default="captures")
    a = ap.parse_args()
    idx = find_camera_index(a.name)
    print("camera index for %r: %s" % (a.name, idx))
    cap = open_camera(a.name)
    if cap is None:
        print("could not open camera")
        return 1
    for p in PROPS:
        v = cap.get(getattr(cv2, "CAP_PROP_" + p))
        if p == "FOURCC":
            iv = int(v)
            v = "".join(chr((iv >> (8 * i)) & 0xFF) for i in range(4))
        print("  %-16s %s" % (p, v))
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    n = 0
    last = None
    for i in range(a.frames):
        ok, f = cap.read()
        if not ok:
            print("read failed at", i)
            break
        n += 1
        last = f
        if i in (5, a.frames // 2):
            cv2.imwrite(os.path.join(a.out, "cam_probe_%s_%03d.png" % (time.strftime("%H%M%S"), i)), f)
    dt = time.time() - t0
    if last is not None:
        print("frames=%d in %.2fs (%.1f fps) shape=%s mean=%.1f min=%d max=%d"
              % (n, dt, n / dt, last.shape, last.mean(), last.min(), last.max()))
        cv2.imwrite(os.path.join(a.out, "cam_probe_%s_last.png" % time.strftime("%H%M%S")), last)
    cap.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
