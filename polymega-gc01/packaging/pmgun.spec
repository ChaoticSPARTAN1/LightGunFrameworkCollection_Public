# PyInstaller recipe for the packaged app: one folder, two programs sharing it.
#   PolymegaLightGun.exe   the launcher window (no console)
#   pmgun-cli.exe          the same program with a console: pmgun-cli demo|driver [options]
# Build with:  python packaging/build_exe.py
import os

ROOT = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(ROOT, "pmgun_app.py")], pathex=[ROOT],
             datas=[(os.path.join(SPECPATH, "polymega.ico"), "packaging"), (os.path.join(SPECPATH, "polymega.png"), "packaging")],
             excludes=["matplotlib", "PIL", "scipy", "pandas", "pytest", "IPython", "PyQt5", "PyQt6", "PySide6"])
pyz = PYZ(a.pure)
icon = os.path.join(SPECPATH, "polymega.ico")
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PolymegaLightGun", console=False, icon=icon)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="pmgun-cli", console=True, icon=icon)
COLLECT(gui, cli, a.binaries, a.datas, name="PolymegaLightGun")
