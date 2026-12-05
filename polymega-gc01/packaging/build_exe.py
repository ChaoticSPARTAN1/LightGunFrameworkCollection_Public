"""Build the portable Windows app into dist/PolymegaLightGun/ (needs: pip install pyinstaller).

    python packaging/build_exe.py

The folder runs from anywhere, also from a USB stick: no Python and no installer needed.
Calibration, captures and the driver log are written next to the .exe, nowhere else.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DIST = os.path.join(ROOT, "dist")
APP = os.path.join(DIST, "PolymegaLightGun")


def main():
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", DIST,
                           "--workpath", os.path.join(ROOT, "build", "pyinstaller"), os.path.join(HERE, "pmgun.spec")])
    for name in ("README.md", "LICENSE", os.path.join("packaging", "THIRD_PARTY_NOTICES.md")):
        shutil.copy2(os.path.join(ROOT, name), APP)
    for name in ("profiles", "docs"):
        target = os.path.join(APP, name)
        if os.path.isdir(target):
            shutil.rmtree(target)
        shutil.copytree(os.path.join(ROOT, name), target, ignore=shutil.ignore_patterns("PLAN.md", "release-checklist.md"))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(APP) for f in files)
    print("built %s (%.0f MB)" % (APP, size / 1e6))


if __name__ == "__main__":
    main()
