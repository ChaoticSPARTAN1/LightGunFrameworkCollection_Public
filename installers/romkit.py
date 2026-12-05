"""Shared parts of the ROM installers: a low-resolution screen drawn with the ROM's
own font and scaled up, SD card detection, and a careful copy that never overwrites.

Needs Python 3.9+, tkinter and Pillow. Windows and Linux.
"""
import ctypes
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, "frozen", False))


def asset(name):
    base = Path(getattr(sys, "_MEIPASS", HERE)) / "assets"
    return base / name


def app_dir():
    """Folder of the .exe (or of this script when run from source)."""
    return Path(sys.executable).resolve().parent if FROZEN else HERE


# ------------------------------------------------------------------ font ---
class PixelFont:
    """5x7 glyphs in 8-pixel rows. bold = the NES ROM's doubled strokes."""

    def __init__(self, data, bold=False, advance=8):
        self.glyphs, self.wide, self.bold, self.advance = data["glyphs"], data.get("wide", {}), bold, advance
        self.cache = {}

    def mask(self, ch):
        m = self.cache.get(ch)
        if m is None:
            m = Image.new("1", (8, 7), 0)
            px = m.load()
            if self.bold and ch in self.wide:
                for y, row in enumerate(self.wide[ch]):
                    for x in range(7):
                        if row >> (6 - x) & 1:
                            px[x, y] = 1
            else:
                for y, row in enumerate(self.glyphs.get(ch) or self.glyphs["?"]):
                    for x in range(5):
                        if row >> (4 - x) & 1:
                            if self.bold:
                                px[x + 1, y] = px[x + 2, y] = 1
                            else:
                                px[x, y] = 1
            self.cache[ch] = m
        return m

    def draw(self, img, x, y, text, color, shadow=None):
        for i, ch in enumerate(text.upper()):
            if ch == " ":
                continue
            m, px = self.mask(ch), x + i * self.advance
            if shadow:
                img.paste(shadow, (px + 1, y + 1), m)
            img.paste(color, (px, y), m)

    def width(self, text):
        return len(text) * self.advance


def wrap(text, cols):
    lines, line = [], ""
    for word in text.split():
        while len(word) > cols:                      # a path longer than a line
            room = cols - len(line) - (1 if line else 0)
            if room < 4:
                lines.append(line)
                line, room = "", cols
            line += (" " if line else "") + word[:room]
            word = word[room:]
            lines.append(line)
            line = ""
        if len(line) + len(word) + (1 if line else 0) > cols:
            lines.append(line)
            line = word
        else:
            line += (" " if line else "") + word
    if line:
        lines.append(line)
    return lines


def shorten(text, cols):
    return text if len(text) <= cols else ".." + text[-(cols - 2):]


# ----------------------------------------------------------------- cards ---
def list_cards():
    """Removable drives with a card in them: [{'root', 'label', 'free'}]."""
    cards = []
    if sys.platform.startswith("win"):
        k = ctypes.windll.kernel32
        k.SetErrorMode(1)                            # no "insert a disk" pop-ups for empty readers
        bits = k.GetLogicalDrives()
        for i in range(26):
            if not bits >> i & 1:
                continue
            root = "%s:\\" % chr(65 + i)
            if k.GetDriveTypeW(root) != 2:           # DRIVE_REMOVABLE
                continue
            label = ctypes.create_unicode_buffer(64)
            if not k.GetVolumeInformationW(root, label, 64, None, None, None, None, 0):
                continue                             # reader without a card
            free = ctypes.c_ulonglong(0)
            k.GetDiskFreeSpaceExW(root, ctypes.byref(free), None, None)
            cards.append({"root": root, "label": label.value or "NO NAME", "free": free.value})
    else:
        user = os.environ.get("USER", "")
        for base in ("/run/media/" + user, "/media/" + user, "/media"):
            if os.path.isdir(base):
                for name in sorted(os.listdir(base)):
                    path = os.path.join(base, name)
                    if os.path.ismount(path):
                        cards.append({"root": path + "/", "label": name, "free": shutil.disk_usage(path).free})
    return cards


def size_text(n):
    for unit, step in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= step:
            return ("%.1f %s" if n < 10 * step else "%.0f %s") % (n / step, unit)
    return "%d B" % n


def install_rom(data, name, folder):
    """Copy the ROM into folder. A different file of the same name already there is
    moved into folder/Backups first; nothing is overwritten or deleted. Returns
    (state, target, kept): state is 'installed' or 'same'."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target, kept = folder / name, None
    if target.exists():
        if target.read_bytes() == data:
            return "same", target, None
        stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(target.stat().st_mtime))
        backups = folder / "Backups"
        backups.mkdir(exist_ok=True)
        kept, n = backups / ("%s_%s%s" % (target.stem, stamp, target.suffix)), 1
        while kept.exists():
            n += 1
            kept = backups / ("%s_%s_%d%s" % (target.stem, stamp, n, target.suffix))
        os.replace(target, kept)
    if shutil.disk_usage(folder).free < len(data) + 65536:
        if kept:
            os.replace(kept, target)                 # put the old one back
        raise OSError("not enough free space")
    part = folder / (name + ".part")
    with open(part, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, target)
    if hashlib.sha256(target.read_bytes()).digest() != hashlib.sha256(data).digest():
        raise OSError("the copy on the card does not match")
    return "installed", target, kept


# ---------------------------------------------------------------- screen ---
class App:
    """A fixed low-resolution picture, redrawn by paint() and shown scaled up.
    paint() registers clickable areas with hot(); the mouse or the keyboard picks one."""
    VW, VH = 256, 240
    TITLE = "Installer"
    ICON = None

    def __init__(self):
        self.img = Image.new("RGB", (self.VW, self.VH))
        self.d = ImageDraw.Draw(self.img)
        self.hots = []                               # (rect, key, action) in paint order
        self.focus = None
        self.mouse = None                            # in picture pixels
        self.root = None
        self.scale = 3

    # -- drawing helpers
    def hot(self, rect, key, action):
        self.hots.append((rect, key, action))
        return self.focus == key

    def box(self, rect, fill=None, outline=None):
        x0, y0, x1, y1 = rect
        self.d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=fill, outline=outline)

    def paint(self):
        raise NotImplementedError

    def render(self, scale=None):
        self.hots = []
        self.paint()
        s = scale or self.scale
        return self.img.resize((self.VW * s, self.VH * s), Image.NEAREST)

    # -- window
    def run(self):
        import tkinter as tk
        from PIL import ImageTk
        if sys.platform.startswith("win"):
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        self.root = root = tk.Tk()
        root.title(self.TITLE)
        self.scale = max(2, min(4, (root.winfo_screenheight() - 140) // self.VH, (root.winfo_screenwidth() - 40) // self.VW))
        w, h = self.VW * self.scale, self.VH * self.scale
        root.geometry("%dx%d+%d+%d" % (w, h, (root.winfo_screenwidth() - w) // 2, max(0, (root.winfo_screenheight() - h) // 2 - 30)))
        root.resizable(False, False)
        if self.ICON and asset(self.ICON).exists() and sys.platform.startswith("win"):
            try:
                root.iconbitmap(str(asset(self.ICON)))
            except Exception:
                pass
        self.canvas = tk.Canvas(root, width=w, height=h, highlightthickness=0, bd=0, cursor="none", bg="black")
        self.canvas.pack()
        self._tk_image = ImageTk.PhotoImage(self.render())
        self._item = self.canvas.create_image(0, 0, anchor="nw", image=self._tk_image)
        self._ImageTk = ImageTk
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda e: self._set_mouse(None))
        self.canvas.bind("<Button-1>", self._on_click)
        root.bind("<Key>", self._on_key)
        root.after(100, self._tick)
        root.mainloop()

    def refresh(self):
        if self.root is None:
            return
        self._tk_image = self._ImageTk.PhotoImage(self.render())
        self.canvas.itemconfig(self._item, image=self._tk_image)

    def _hit(self, pos):
        if pos is not None:
            for rect, key, _ in self.hots:
                if rect[0] <= pos[0] < rect[2] and rect[1] <= pos[1] < rect[3]:
                    return key
        return None

    def _set_mouse(self, pos):
        self.mouse = pos
        if pos is not None:
            self.focus = self._hit(pos)
        self.refresh()

    def _on_motion(self, e):
        self._set_mouse((e.x // self.scale, e.y // self.scale))

    def _on_click(self, e):
        self._set_mouse((e.x // self.scale, e.y // self.scale))
        self._activate(self.focus)

    def _activate(self, key):
        for _, k, action in self.hots:
            if k == key and action:
                action()
                self.refresh()
                return

    def _on_key(self, e):
        keys = [k for _, k, _ in self.hots]
        if e.keysym in ("Tab", "Down", "Right", "ISO_Left_Tab", "Up", "Left") and keys:
            back = e.keysym in ("ISO_Left_Tab", "Up", "Left") or (e.keysym == "Tab" and e.state & 1)
            i = keys.index(self.focus) if self.focus in keys else (0 if back else -1)
            self.focus = keys[(i + (-1 if back else 1)) % len(keys)]
            self.refresh()
        elif e.keysym in ("Return", "space", "KP_Enter"):
            self._activate(self.focus if self.focus is not None else self.default_key())
        else:
            self.on_key(e.keysym)

    def default_key(self):
        return None

    def on_key(self, keysym):
        if keysym == "Escape":
            self.root.destroy()

    def _tick(self):
        self.on_tick()
        self.root.after(1500, self._tick)

    def on_tick(self):
        pass

    def background(self, work, done):
        """Run work() off the window's thread, then done(result or exception) on it."""
        def runner():
            try:
                result = work()
            except Exception as error:               # shown to the user by done()
                result = error
            if self.root is not None:
                self.root.after(0, lambda: (done(result), self.refresh()))
            else:
                done(result)
        if self.root is None:                        # no window (pictures, tests): do it now
            runner()
        else:
            threading.Thread(target=runner, daemon=True).start()


# ------------------------------------------------------------- installer ---
class Installer(App):
    """State and actions both installers share. Subclasses draw the pages."""
    ROM_KEY = "nes"
    FOLDER_NAME = "Light Gun Demo"                   # default folder on the card
    COLS = 30                                        # characters per status line
    CARD_HINTS = ()                                  # folders a flash cartridge's own card has

    def __init__(self):
        super().__init__()
        info = json.loads(asset("roms.json").read_text(encoding="utf-8"))[self.ROM_KEY]
        self.rom_name = info["file"]
        rom = asset(info["file"])
        if not rom.exists():                         # run from source inside the collection
            rom = HERE.parent / "roms" / info["file"]
        self.rom = rom.read_bytes()
        self.rom_note = "BUILD " + info["sha256"][:8].upper()
        self.cards = []
        self.sel = 0
        self.custom = None                           # a folder picked by hand
        self.page = "main"
        self.busy = False
        self.status = []
        self.fake_cards = None                       # set for documentation pictures
        self.rescan(say=True)

    # -- state
    def say(self, text):
        self.status = wrap(text, self.COLS)

    def rescan(self, say=False):
        cards = self.fake_cards if self.fake_cards is not None else list_cards()
        changed = [c["root"] for c in cards] != [c["root"] for c in self.cards]
        self.cards = cards
        self.sel = self.best_card() if changed else min(self.sel, max(0, len(cards) - 1))
        if (changed or say) and not self.busy and self.page == "main":
            if self.custom:
                self.say("READY. INSTALL COPIES THE ROM TO THE FOLDER YOU PICKED.")
            elif cards:
                self.say("CARD FOUND. %s" % self.install_hint())
            else:
                self.say("NO SD CARD FOUND. INSERT ONE, OR PICK ANY FOLDER WITH CHANGE.")
        return changed

    def install_hint(self):
        return "SHOOT INSTALL."

    def best_card(self):
        """With several cards in the PC, start on the likeliest: one that already has this
        ROM's folder, then one that looks like the flash cartridge's own card."""
        for names in ((self.FOLDER_NAME,), self.CARD_HINTS):
            for i, card in enumerate(self.cards):
                try:
                    if any(os.path.isdir(os.path.join(card["root"], name)) for name in names):
                        return i
                except OSError:
                    pass
        return 0

    def destination(self):
        if self.custom:
            return Path(self.custom)
        if self.cards:
            return Path(self.cards[self.sel]["root"]) / self.FOLDER_NAME
        return None

    def on_tick(self):
        if not self.busy and self.rescan():
            self.refresh()

    # -- actions
    def next_card(self, step=1):
        if self.cards:
            self.custom = None
            self.sel = (self.sel + step) % len(self.cards)
            self.rescan(say=True)

    def pick_card(self, index):
        self.custom, self.sel = None, index
        self.rescan(say=True)

    def choose_folder(self):
        from tkinter import filedialog
        start = self.cards[self.sel]["root"] if self.cards else str(Path.home())
        folder = filedialog.askdirectory(parent=self.root, title="Folder to put the ROM in", initialdir=start)
        if folder:
            self.custom = os.path.normpath(folder)
            self.rescan(say=True)

    def do_install(self):
        if self.busy:
            return
        if self.destination() is None:
            self.choose_folder()
            if self.destination() is None:
                return
        dest = self.destination()
        self.busy = True
        self.say("COPYING...")
        self.refresh()
        self.background(lambda: install_rom(self.rom, self.rom_name, dest), self._installed)

    def _installed(self, result):
        self.busy = False
        if isinstance(result, Exception):
            self.say("COULD NOT INSTALL: %s" % str(result).upper())
            return
        state, target, kept = result
        if state == "same":
            self.say("THIS BUILD IS ALREADY THERE: %s" % target)
        elif kept:
            self.say("INSTALLED AND CHECKED. THE OLDER ROM WAS KEPT IN BACKUPS. EJECT THE CARD SAFELY.")
        else:
            self.say("INSTALLED AND CHECKED: %s  EJECT THE CARD SAFELY." % target)

    def do_save_as(self):
        from tkinter import filedialog
        ext = os.path.splitext(self.rom_name)[1]
        path = filedialog.asksaveasfilename(parent=self.root, title="Save the ROM as", initialfile=self.rom_name,
                                            defaultextension=ext, filetypes=[("ROM", "*" + ext), ("All files", "*.*")])
        if path:
            try:
                state, target, kept = install_rom(self.rom, os.path.basename(path), os.path.dirname(path))
                self.say("SAVED: %s" % target if state == "installed" else "THIS BUILD IS ALREADY THERE: %s" % target)
            except OSError as error:
                self.say("COULD NOT SAVE: %s" % str(error).upper())

    def go(self, page):
        self.page = page
        self.focus = None
        if page == "main":
            self.rescan(say=True)

    def on_key(self, keysym):
        if keysym == "Escape":
            if self.page != "main":
                self.go("main")
                self.refresh()
            else:
                self.root.destroy()
        elif keysym == "F5":
            self.rescan(say=True)
            self.refresh()

    def default_key(self):
        return "install" if self.page == "main" else "back"


def main(app_class):
    """--shot FILE [--page NAME] [--no-card] writes a picture of a page instead of opening the window."""
    args = sys.argv[1:]
    if "--shot" in args:
        app = app_class()
        app.fake_cards = [] if "--no-card" in args else [{"root": "E:\\", "label": "EVERDRIVE", "free": 29 << 30}]
        app.rescan(say=True)
        if "--page" in args:
            app.go(args[args.index("--page") + 1])
        if "--focus" in args:
            app.focus = args[args.index("--focus") + 1]
        app.render(3).save(args[args.index("--shot") + 1])
        return
    app_class().run()
