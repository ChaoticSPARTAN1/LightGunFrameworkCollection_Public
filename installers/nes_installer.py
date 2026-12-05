"""NES Zapper demo: ROM installer. Looks like the ROM's Target Range; the targets are the buttons.

    python nes_installer.py            open the installer
    python nes_installer.py --shot f.png [--page help] [--no-card]
"""
import json

from PIL import Image

import romkit
from romkit import Installer, PixelFont, asset, shorten, size_text

WHITE, BLACK = (255, 254, 255), (0, 0, 0)
YELLOW, BROWN = (188, 190, 0), (153, 78, 0)
BLUE, RED, DARK_RED = (21, 95, 217), (181, 49, 32), (108, 6, 0)

HELP = [
    ("WHAT YOU NEED", YELLOW),
    ("A REAL NES OR FAMICOM", WHITE),
    ("A CRT TELEVISION. LIGHT GUNS", WHITE),
    ("DO NOT SEE FLAT SCREENS.", WHITE),
    ("A ZAPPER IN CONTROLLER PORT 2", WHITE),
    ("A FLASH CARTRIDGE THAT RUNS", WHITE),
    ("MAPPER 3 ROMS: EVERDRIVE N8", WHITE),
    ("AND MOST OTHERS.", WHITE),
    ("", WHITE),
    ("THEN", YELLOW),
    ("PUT THE CARD IN THE CARTRIDGE,", WHITE),
    ("START ZAPPER_DEMO.NES AND", WHITE),
    ("SHOOT THE CALIBRATION TARGET.", WHITE),
    ("", WHITE),
    ("NO CONSOLE?", YELLOW),
    ("SAVE ROM, THEN OPEN IT IN AN", WHITE),
    ("EMULATOR WITH A ZAPPER, FOR", WHITE),
    ("EXAMPLE MESEN.", WHITE),
]


class NesInstaller(Installer):
    VW, VH = 256, 240
    TITLE = "NES Zapper Demo - ROM installer"
    ICON = "nes.ico"
    ROM_KEY = "nes"
    FOLDER_NAME = "Zapper Demo"
    CARD_HINTS = ("EDN8", "EDFC", "EVERDRIVE", "POWERPAK")
    COLS = 30

    def __init__(self):
        self.font = PixelFont(json.loads(asset("fonts.json").read_text(encoding="utf-8"))["nes"], bold=True, advance=8)
        self.bg = Image.open(asset("nes_bg.png")).convert("RGB")
        self.target = Image.open(asset("nes_target.png")).convert("RGBA")
        self.target_big = self.target.resize((54, 54), Image.NEAREST)
        super().__init__()

    def install_hint(self):
        return "SHOOT THE BIG TARGET TO INSTALL."

    # -- drawing
    def text(self, x, y, s, color=WHITE, shadow=BLUE):
        self.font.draw(self.img, x, y, s, color, shadow)

    def centered(self, y, s, color=WHITE, shadow=BLUE):
        self.text((self.VW - len(s) * 8) // 2, y, s, color, shadow)

    def target_button(self, cx, cy, big, key, label, action):
        sprite = self.target_big if big else self.target
        r = sprite.width // 2
        lit = self.hot((cx - r - 2, cy - r - 2, cx + r + 3, cy + r + 14), key, action)
        if lit:
            self.d.ellipse((cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3), outline=YELLOW, width=2)
        self.img.paste(sprite, (cx - r, cy - r), sprite)
        w = len(label) * 8 + 4
        self.box((cx - w // 2, cy + r + 4, cx - w // 2 + w, cy + r + 14), fill=BLACK)
        self.text(cx - w // 2 + 2, cy + r + 6, label, YELLOW if lit else WHITE, BROWN if lit else BLUE)

    def sight(self):
        if self.mouse is None:
            return
        x, y = self.mouse
        for dx, dy, w, h, c in ((-8, 0, 5, 1, RED), (4, 0, 5, 1, RED), (0, -8, 1, 5, RED), (0, 4, 1, 5, RED), (0, 0, 1, 1, DARK_RED)):
            self.d.rectangle((x + dx, y + dy, x + dx + w - 1, y + dy + h - 1), fill=c)
        self.d.ellipse((x - 5, y - 5, x + 5, y + 5), outline=RED)

    def paint(self):
        self.img.paste(self.bg)
        if self.page == "help":
            self.paint_help()
        else:
            self.paint_main()
        self.sight()

    def paint_main(self):
        self.centered(8, "NES ZAPPER DEMO")
        self.centered(19, "ROM INSTALLER", YELLOW, BROWN)
        self.target_button(128, 92, True, "install", "INSTALL", self.do_install)
        self.target_button(40, 120, False, "save", "SAVE ROM", self.do_save_as)
        self.target_button(216, 120, False, "help", "HELP", lambda: self.go("help"))
        # status bar, laid out like the ROM's
        self.box((0, 186, 256, 240), fill=BLACK)
        if self.custom:
            self.text(8, 189, "TO", WHITE)
            self.text(32, 189, shorten(self.custom, 20), YELLOW, BROWN)
        elif self.cards:
            card = self.cards[self.sel]
            line = "%s %s" % (card["root"][:2], card["label"])
            self.text(8, 189, "CARD", WHITE)
            self.text(48, 189, shorten(line, 14), YELLOW, BROWN)
            if len(self.cards) > 1:
                lit = self.hot((168, 187, 200, 198), "next", self.next_card)
                self.text(168, 189, "NEXT", YELLOW if lit else WHITE, BROWN if lit else BLUE)
        else:
            self.text(8, 189, "CARD", WHITE)
            self.text(48, 189, "NONE", YELLOW, BROWN)
        lit = self.hot((200, 187, 252, 198), "change", self.choose_folder)
        self.text(204, 189, "CHANGE", YELLOW if lit else WHITE, BROWN if lit else BLUE)
        dest = self.destination()
        if dest is not None and not self.custom:
            self.text(8, 199, "TO", WHITE)
            self.text(32, 199, shorten(str(dest), 20), WHITE)
            self.text(200, 199, shorten(size_text(self.cards[self.sel]["free"]), 7), WHITE)
        for i, line in enumerate(self.status[:3]):
            self.text(8, 211 + 9 * i, line, YELLOW, BROWN)

    def paint_help(self):
        self.box((4, 4, 252, 194), fill=BLACK)
        for i, (line, color) in enumerate(HELP):
            self.text(8, 9 + 10 * i, line, color, BROWN if color == YELLOW else BLUE)
        self.box((0, 198, 256, 240), fill=BLACK)
        self.text(8, 203, self.rom_name, WHITE)
        self.text(8, 213, "%d KB  MAPPER 3 (CNROM)" % (len(self.rom) // 1024), WHITE)
        self.text(8, 223, self.rom_note, WHITE)
        lit = self.hot((196, 200, 252, 236), "back", lambda: self.go("main"))
        self.text(212, 213, "BACK", YELLOW if lit else WHITE, BROWN if lit else BLUE)


if __name__ == "__main__":
    romkit.main(NesInstaller)
