"""Build the two installers into ../dist/ as single .exe files (needs: pip install pyinstaller pillow).

    python make_assets.py      # fonts, pictures and the two ROMs from the projects
    python make_icons.py
    python build_exes.py

Each .exe carries its ROM, runs without Python and installs nothing on the PC.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(os.path.dirname(HERE), "dist")
APPS = [
    ("NES Zapper Demo Installer", "nes_installer.py", "nes.ico",
     ["fonts.json", "roms.json", "nes_bg.png", "nes_target.png", "nes.ico", "zapper_demo.nes"]),
    ("32X Justifier Demo Installer", "sega32x_installer.py", "s32x.ico",
     ["fonts.json", "roms.json", "s32x_bg.png", "s32x.ico", "justifier_demo.32x"]),
]


def main():
    for rom in ("zapper_demo.nes", "justifier_demo.32x"):       # in the collection the ROMs live in ../roms
        if not os.path.exists(os.path.join(HERE, "assets", rom)):
            shutil.copy2(os.path.join(os.path.dirname(HERE), "roms", rom), os.path.join(HERE, "assets", rom))
    for name, script, icon, files in APPS:
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
                   "--name", name, "--icon", os.path.join(HERE, "assets", icon),
                   "--distpath", DIST, "--workpath", os.path.join(HERE, "build", script[:-3]),
                   "--specpath", os.path.join(HERE, "build"),
                   "--exclude-module", "numpy", "--exclude-module", "cv2", "--exclude-module", "matplotlib"]
        for f in files:
            command += ["--add-data", os.path.join(HERE, "assets", f) + os.pathsep + "assets"]
        subprocess.check_call(command + [os.path.join(HERE, script)], cwd=HERE)
    for f in sorted(os.listdir(DIST)):
        print("%8.1f MB  %s" % (os.path.getsize(os.path.join(DIST, f)) / 1e6, f))


if __name__ == "__main__":
    main()
