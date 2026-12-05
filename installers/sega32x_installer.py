"""Sega 32X Justifier demo: ROM installer and source builder. Laid out like the ROM's
calibration screen: aim at the cross and click.

    python sega32x_installer.py            open the installer
    python sega32x_installer.py --shot f.png [--page help|build] [--no-card]
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

import romkit
from romkit import FROZEN, HERE, Installer, PixelFont, app_dir, asset, shorten, size_text

WHITE, BLACK = (255, 250, 255), (0, 0, 0)
YELLOW, NAVY = (255, 242, 123), (41, 48, 106)
RED, GREEN, GREY, DIM = (255, 64, 65), (98, 234, 123), (139, 129, 123), (84, 80, 78)
CYAN = (0, 220, 255)

# The 32X only starts a cartridge that carries this block at ROM offsets 0x3F0-0x7FF.
BLOCK_AT, BLOCK_END = 0x3F0, 0x800
BLOCK_SHA256 = "1560453ebb511bfbec67be147c0c067f926c4012659bf8bf65d9478ae2ac7103"

HELP = [
    ("WHAT YOU NEED", YELLOW),
    ("A GENESIS OR MEGA DRIVE WITH A 32X", WHITE),
    ("A CRT TELEVISION. LIGHT GUNS DO NOT SEE FLAT SCREENS.", WHITE),
    ("A KONAMI JUSTIFIER (THE BLUE GUN) IN CONTROL PORT 2", WHITE),
    ("A FLASH CARTRIDGE THAT RUNS 32X ROMS", WHITE),
    ("", WHITE),
    ("THEN", YELLOW),
    ("PUT THE CARD IN THE CARTRIDGE AND START", WHITE),
    ("JUSTIFIER_DEMO.32X. AIM AT THE CROSS, PULL THE TRIGGER.", WHITE),
    ("", WHITE),
    ("NO CONSOLE?", YELLOW),
    ("SAVE ROM AS, THEN SEE THE EMULATOR-PATCH FOLDER: THE", WHITE),
    ("PICODRIVE EMULATOR NEEDS A SMALL PATCH FOR THE GUN.", WHITE),
    ("", WHITE),
    ("STATE OF THIS DEMO", YELLOW),
    ("CHECKED IN THE EMULATOR. ON A REAL 32X IT IS STILL", WHITE),
    ("BEING TUNED: SEE THE README.", WHITE),
]

NEEDS = [("source", "SOURCE FOLDER"), ("python", "PYTHON 3 + NUMPY"), ("sh", "SH-ELF GCC"),
         ("m68k", "M68K AS + LD"), ("block", "START-UP BLOCK")]
MISSING = {"source": "PICK IT WITH SOURCE", "python": "INSTALL PYTHON AND NUMPY", "sh": "TOOLS-LOCAL\\SH2\\BIN",
           "m68k": "TOOLS-LOCAL\\M68K", "block": "CLICK GET BLOCK"}


def is_source(folder):
    return (folder / "tools/build.py").exists() and (folder / "src/platform/sh2.ld").exists()


def find_source():
    base = app_dir()
    for folder in (base, base.parent, base / "sega-32x", base.parent / "sega-32x", base.parent / "sega32x",
                   HERE.parent / "sega-32x", HERE.parents[1] / "sega32x"):
        if is_source(folder):
            return folder
    return None


def python_command():
    if not FROZEN:
        return [sys.executable]
    for name in ("python", "python3", "py"):
        path = shutil.which(name)
        if path:
            return [path]
    return None


def quiet():
    return {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}   # no console window


def check_needs(source):
    found = {key: False for key, _ in NEEDS}
    python = python_command()
    if python:
        try:
            found["python"] = subprocess.run(python + ["-c", "import numpy"], capture_output=True, timeout=30, **quiet()).returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass
    if source:
        exe = ".exe" if sys.platform.startswith("win") else ""
        local = source / "tools-local"
        found["source"] = True
        found["sh"] = (local / "sh2/bin" / ("sh-elf-gcc" + exe)).exists()
        found["m68k"] = (local / "m68k" / ("as" + exe)).exists() and (local / "m68k" / ("ld" + exe)).exists()
        found["block"] = (local / "32x-startup.bin").exists()
    return found


def startup_block(rom):
    """The start-up block of a 32X ROM image, or None if it does not look like one."""
    block = rom[BLOCK_AT:BLOCK_END]
    if len(block) != BLOCK_END - BLOCK_AT or rom[0x100:0x104] != b"SEGA" or not any(block):
        return None
    return block


def write_block(source, rom):
    """Put the start-up block from rom into source/tools-local. Never replaces a file."""
    target = source / "tools-local/32x-startup.bin"
    if target.exists():
        return "THE START-UP BLOCK IS ALREADY THERE."
    block = startup_block(rom)
    if block is None:
        raise OSError("that file is not a 32X ROM")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(block)
    known = hashlib.sha256(block).hexdigest() == BLOCK_SHA256
    return "START-UP BLOCK SAVED (%d BYTES%s)." % (len(block), ", THE TESTED ONE" if known else ", NOT THE TESTED ONE BUT USABLE")


class Sega32xInstaller(Installer):
    VW, VH = 320, 224
    TITLE = "32X Justifier Demo - ROM installer"
    ICON = "s32x.ico"
    ROM_KEY = "s32x"
    FOLDER_NAME = "32X Justifier Demo"
    CARD_HINTS = ("MEGA", "MEGASD", "EDMD")
    COLS = 50

    def __init__(self):
        self.font = PixelFont(json.loads(asset("fonts.json").read_text(encoding="utf-8"))["s32x"], advance=6)
        room = Image.open(asset("s32x_bg.png")).convert("RGB")
        self.bg = Image.eval(room, lambda v: v * 45 // 100)
        self.source = find_source()
        self.source_label = r"..\SEGA-32X" if "--shot" in sys.argv else None   # no local paths in pictures
        self.needs = None                            # filled when the build page opens
        self.log = []
        super().__init__()

    def install_hint(self):
        return "AIM AT THE CROSS AND CLICK TO INSTALL."

    # -- drawing
    def text(self, x, y, s, color=WHITE):
        self.font.draw(self.img, x, y, s, color)

    def centered(self, y, s, color=WHITE, x0=0, x1=None):
        x1 = self.VW if x1 is None else x1
        self.text(x0 + (x1 - x0 - len(s) * 6) // 2, y, s, color)

    def panel(self, rect, title):
        self.box(rect, fill=BLACK, outline=NAVY)
        self.text(rect[0] + 4, rect[1] + 4, title, YELLOW)

    def lamp(self, x, y, on, color=GREEN):
        self.box((x, y, x + 6, y + 6), fill=color if on else BLACK, outline=color if on else DIM)

    def item(self, x, y, w, key, label, action, on=None):
        lit = self.hot((x, y - 3, x + w, y + 10), key, action)
        if lit:
            self.box((x, y - 3, x + w, y + 10), fill=NAVY)
        if on is not None:
            self.lamp(x + 3, y, on)
        self.text(x + (13 if on is not None else 4), y, label, YELLOW if lit else WHITE)

    def button(self, x, y, w, key, label, action, enabled=True):
        lit = self.hot((x, y, x + w, y + 15), key, action if enabled else None) and enabled
        self.box((x, y, x + w, y + 15), fill=NAVY if lit else BLACK, outline=YELLOW if lit else (GREY if enabled else DIM))
        self.centered(y + 4, label, YELLOW if lit else (WHITE if enabled else DIM), x, x + w)

    def sight(self):
        if self.mouse is None:
            return
        x, y = self.mouse
        for dx, dy, w, h in ((-9, 0, 6, 1), (4, 0, 6, 1), (0, -9, 1, 6), (0, 4, 1, 6)):
            self.d.rectangle((x + dx, y + dy, x + dx + w - 1, y + dy + h - 1), fill=CYAN)
        self.d.rectangle((x - 3, y - 3, x + 3, y + 3), outline=CYAN)
        self.d.point((x, y), fill=WHITE)

    def paint(self):
        self.img.paste(self.bg)
        self.box((0, 0, 320, 36), fill=BLACK)        # black bands, as on the ROM's calibration screen
        self.box((0, 202, 320, 224), fill=BLACK)
        {"help": self.paint_help, "build": self.paint_build}.get(self.page, self.paint_main)()
        self.sight()

    def status_box(self, rect, lines, color=YELLOW):
        self.box(rect, fill=BLACK, outline=GREY)
        for i, line in enumerate(lines):
            self.centered(rect[1] + 5 + 9 * i, line, color)

    def paint_main(self):
        self.centered(4, "32X JUSTIFIER DEMO", YELLOW)
        self.centered(14, "ROM INSTALLER")
        self.centered(27, "AIM AT THE CROSS AND CLICK TO INSTALL" if not self.busy else "COPYING...")
        # left: where it goes
        self.panel((4, 40, 98, 150), "SD CARD")
        y = 58
        for i, card in enumerate(self.cards[:4]):
            label = shorten("%s %s" % (card["root"][:2], card["label"]), 12)
            self.item(6, y, 90, "card%d" % i, label, lambda i=i: self.pick_card(i), on=(not self.custom and i == self.sel))
            y += 14
        if not self.cards:
            self.text(10, y, "NONE FOUND", GREY)
            y += 14
        self.item(6, y, 90, "change", "OTHER FOLDER", self.choose_folder, on=bool(self.custom))
        if self.cards and not self.custom:
            self.text(10, 138, size_text(self.cards[self.sel]["free"]) + " FREE", GREY)
        # middle: the mark from the calibration screen is the install button
        lit = self.hot((104, 40, 218, 150), "install", self.do_install)
        self.box((104, 40, 218, 150), fill=WHITE, outline=YELLOW if lit else WHITE)
        if lit:
            self.box((105, 41, 217, 149), outline=YELLOW)
        self.d.rectangle((133, 94, 189, 96), fill=NAVY)
        self.d.rectangle((160, 67, 162, 123), fill=NAVY)
        self.d.rectangle((158, 92, 164, 98), fill=RED)
        self.centered(136, "INSTALL", NAVY, 104, 218)
        # right: the rest
        self.panel((224, 40, 316, 150), "MORE")
        self.item(226, 58, 88, "save", "SAVE ROM AS", self.do_save_as)
        self.item(226, 72, 88, "build", "BUILD SOURCE", lambda: self.go("build"))
        self.item(226, 86, 88, "help", "HOW TO PLAY", lambda: self.go("help"))
        self.text(230, 114, "%d MB ROM" % (len(self.rom) >> 20), GREY)
        self.text(230, 126, shorten(self.rom_note, 14), GREY)
        dest = self.destination()
        self.centered(156, "TO  " + shorten(str(dest), 44) if dest else "INSERT A CARD OR PICK OTHER FOLDER")
        self.status_box((4, 168, 316, 202), self.status[:3])
        self.centered(210, "ENTER INSTALL    F5 LOOK AGAIN    ESC QUIT", GREY)

    def paint_help(self):
        self.centered(4, "HOW TO PLAY", YELLOW)
        self.box((4, 16, 316, 200), fill=BLACK, outline=NAVY)
        for i, (line, color) in enumerate(HELP):
            self.text(10, 22 + 10 * i, line, color)
        self.button(130, 204, 60, "back", "BACK", lambda: self.go("main"))

    def paint_build(self):
        self.centered(4, "BUILD FROM SOURCE", YELLOW)
        self.centered(14, "ONLY NEEDED IF YOU CHANGE THE CODE")
        self.panel((4, 26, 316, 110), "NEEDED")
        needs = self.needs or {}
        for i, (key, label) in enumerate(NEEDS):
            y = 42 + 13 * i
            ok = needs.get(key)
            self.lamp(10, y, bool(ok), GREEN if ok else RED)
            self.text(22, y, label)
            if self.needs is None:
                state = "LOOKING..."
            elif key == "source" and ok:
                state = shorten(self.source_label or str(self.source), 30)
            else:
                state = "FOUND" if ok else "MISSING: " + MISSING[key]
            self.text(130, y, state, WHITE if ok else YELLOW)
        ready = bool(self.needs) and all(self.needs.values()) and not self.busy
        self.button(4, 116, 74, "source", "SOURCE", self.pick_source, not self.busy)
        self.button(82, 116, 74, "block", "GET BLOCK", self.get_block, bool(self.source) and not self.busy)
        self.button(160, 116, 74, "run", "BUILD", self.do_build, ready)
        self.button(242, 116, 74, "back", "BACK", lambda: self.go("main"), not self.busy)
        self.box((4, 136, 316, 220), fill=BLACK, outline=GREY)
        for i, line in enumerate(self.log[-9:]):
            self.text(8, 140 + 9 * i, shorten(line, 50), YELLOW if i == len(self.log[-9:]) - 1 else WHITE)

    # -- build page
    def note(self, text):
        self.log += romkit.wrap(text, 50)

    def go(self, page):
        super().go(page)
        if page == "build":
            if not self.log:
                self.note("THE SH-ELF AND M68K TOOLS ARE NOT INCLUDED: THE README SAYS WHERE TO GET THEM. "
                          "GET BLOCK TAKES THE START-UP BLOCK FROM THE ROM INSIDE THIS INSTALLER.")
            self.recheck()

    def recheck(self):
        self.needs = None
        self.background(lambda: check_needs(self.source), self._checked)

    def _checked(self, result):
        self.needs = result if isinstance(result, dict) else {key: False for key, _ in NEEDS}

    def pick_source(self):
        from tkinter import filedialog
        folder = filedialog.askdirectory(parent=self.root, title="The 32X demo's source folder (it has src and tools in it)")
        if folder:
            if is_source(Path(folder)):
                self.source = Path(folder)
                self.note("SOURCE FOLDER SET.")
            else:
                self.note("THAT FOLDER HAS NO TOOLS\\BUILD.PY AND SRC\\PLATFORM IN IT.")
            self.recheck()

    def get_block(self):
        try:
            self.note(write_block(self.source, self.rom))
        except OSError as error:
            self.note("COULD NOT SAVE THE BLOCK: %s" % str(error).upper())
        self.recheck()

    def do_build(self):
        self.busy = True
        self.note("BUILDING. THE FIRST BUILD DRAWS THE PICTURES AND TAKES SEVERAL MINUTES...")
        self.refresh()

        def work():
            result = subprocess.run(python_command() + ["tools/build.py"], cwd=self.source, capture_output=True,
                                    text=True, errors="replace", **quiet())
            return result.returncode, (result.stdout + result.stderr).strip().splitlines()
        self.background(work, self._built)

    def _built(self, result):
        self.busy = False
        if isinstance(result, Exception):
            self.note("COULD NOT START THE BUILD: %s" % str(result).upper())
            return
        code, lines = result
        for line in lines[-4:]:
            self.note(line)
        built = self.source / "build" / self.rom_name
        if code == 0 and built.exists():
            self.rom = built.read_bytes()
            self.rom_note = "YOUR BUILD " + hashlib.sha256(self.rom).hexdigest()[:8].upper()
            self.note("BUILT. INSTALL AND SAVE ROM AS NOW USE YOUR BUILD (%s)." % self.rom_note[11:])
        else:
            self.note("THE BUILD FAILED. THE LINES ABOVE SAY WHY.")


if __name__ == "__main__":
    romkit.main(Sega32xInstaller)
