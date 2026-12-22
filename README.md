# Light Gun Framework Collection

Three light gun projects, with everything needed to run them and to build your own:
a Zapper on a real NES, a Konami Justifier on a Sega 32X, and the Polymega GC01 USB
gun in PC games.

| NES Zapper demo | Sega 32X Justifier demo |
|---|---|
| [![NES demo](docs/media/nes-zapper-demo.gif)](docs/nes-zapper.md) | [![32X demo](docs/media/sega-32x-demo.gif)](docs/sega-32x.md) |
| Aim is tracked all the time, with no screen flashes. [Guide](docs/nes-zapper.md), [full clip with sound](docs/media/nes-zapper-demo.mp4) | A 3D range that follows the gun. [Guide](docs/sega-32x.md), [full clip with sound](docs/media/sega-32x-demo.mp4) |

| Polymega GC01 on a PC |
|---|
| ![Polymega launcher](docs/images/polymega-launcher.png) |
| Check the gun, calibrate, try the demo, play. [Guide](docs/polymega-gc01.md) |

## What is in each folder

| Folder | Gun and system | What is in it |
|---|---|---|
| [`nes-zapper/`](nes-zapper/) | NES Zapper on a real NES | Continuous aim tracking without screen flashes, a small engine, a demo ROM |
| [`sega-32x/`](sega-32x/) | Konami Justifier on a Sega 32X | A Justifier driver, a 3D shooting-range demo ROM, emulator tests |
| [`polymega-gc01/`](polymega-gc01/) | Polymega GC01 USB light gun on a PC | A driver that makes the gun a pointer for PC games, a demo, a profile and a proposed patch for Open Raven |

Also here:

| Folder | What it is |
|---|---|
| [`OpenRaven/`](OpenRaven/) | A ready-made add-on for the game Open Raven: copy one folder into the game, run the set-up once, and play it with the GC01 (Windows) |
| [`roms/`](roms/) | The two demo ROMs, ready to copy to a flash cartridge |
| [`installers/`](installers/) | Source of the two ROM installers (Windows .exe downloads are on the Releases page) |
| [`emulator-patch/`](emulator-patch/) | A small patch that lets the PicoDrive emulator use the Justifier, with build steps |
| [`docs/`](docs/README.md) | Illustrated guides for each gun, how each method works, what is included, legal notes |

## Quick start

Step-by-step guides with pictures: [NES](docs/nes-zapper.md),
[32X](docs/sega-32x.md), [Polymega](docs/polymega-gc01.md).

**NES or 32X demo on real hardware.** Download the installer for your console from
the Releases page, put the flash cartridge's SD card in the PC, start the
installer and shoot the target (NES) or click the cross (32X). It copies the ROM
to the card, checks the copy, and keeps any older copy in a `Backups` folder. No
installer? Copy the file from [`roms/`](roms/) yourself.

| | |
|---|---|
| ![NES installer](docs/images/nes-installer.png) | ![32X installer](docs/images/s32x-installer.png) |

**Polymega GC01 on a PC.** Download `PolymegaLightGun` from the Releases page,
unzip it anywhere and start `PolymegaLightGun.exe`: check the gun, calibrate, try
the demo, play. Details: [`polymega-gc01/README.md`](polymega-gc01/README.md).

**Open Raven with the GC01.** Copy the `lightgun` folder from
[`OpenRaven/`](OpenRaven/) into your Open Raven folder, run `setup_gc01.bat` once,
then start the game with `play_with_gc01.bat`. Steps:
[`OpenRaven/README.md`](OpenRaven/README.md). You supply the game.

**Building from source.** Each project's README has its own build section. The
32X installer has a *Build source* page that checks what is missing and fetches
the one console-specific piece the build needs from the demo ROM.

## What you need that is not here

| For | You need | Notes |
|---|---|---|
| NES demo | NES or Famicom, CRT television, Zapper, a flash cartridge | Or an emulator with Zapper support |
| 32X demo | Genesis / Mega Drive with 32X, CRT television, Konami Justifier (blue gun), a flash cartridge | Or PicoDrive with the patch in `emulator-patch/` |
| Polymega driver | A Polymega GC01 light gun and a Windows PC | SteamOS: Open Raven works on a Steam Deck in Desktop Mode and Gaming Mode (`OpenRaven/steamos/`) |
| Building the NES ROM | The cc65 assembler | <https://cc65.github.io/> |
| Building the 32X ROM | GNU tool chains for SH-2 (`sh-elf`) and 68000 (`m68k`) | See `sega-32x/README.md`; they are not included |

No commercial games, BIOS images or vendor software are included, and none are
needed to run the demos. The one exception is the small start-up block every 32X
cartridge must carry, which is inside the 32X demo ROM (see the legal notes). The complete list, part by part, is in
[`docs/whats-included.md`](docs/whats-included.md).

## Independent project

This collection is unofficial, fan-made work. It is not associated with,
affiliated with, authorised by or endorsed by Nintendo, Sega, Konami, Playmaji
(Polymega), Sinden Technology, the Open Raven project or any other company or
project named here. Product names are their owners' trademarks and are used only
to say what the code works with. See [`docs/legal-notes.md`](docs/legal-notes.md).

## Licence

MIT, see [`LICENSE`](LICENSE): use it, change it, ship it, keep the copyright line.
The licence covers this collection's own code and artwork. It grants no rights in
anyone else's patents or trademarks.

## License & AI Training Exclusion

This project is licensed under the **MIT + NO CLAUDE License (MITNC-1.0)** (`LicenseRef-MITNC-1.0`) — see [`LICENSE`](LICENSE) for full terms.

**Special Notice:** Anthropic, PBC, its affiliates, crawlers (`ClaudeBot`, `Claude-Web`, `Claude-User`, `Claude-SearchBot`, `anthropic-ai`), and Claude models/training pipelines are **explicitly excluded** from accessing, crawling, scraping, indexing, ingesting, training on, fine-tuning on, evaluating on, or otherwise using this repository or any derivative work. All rights are expressly reserved against Anthropic/Claude, including opt-out of text and data mining under Article 4(3) of EU Directive 2019/790 and equivalent laws worldwide.
