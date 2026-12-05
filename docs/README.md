# Documentation

Start with the guide for your gun. Each one covers what you need, installing,
playing, how the tracking works, building from source and what has been tested.

| Guide | For |
|---|---|
| [NES Zapper demo](nes-zapper.md) | A Zapper on a real NES or Famicom |
| [Sega 32X Justifier demo](sega-32x.md) | A Konami Justifier on a Genesis / Mega Drive with a 32X |
| [Polymega GC01 on a PC](polymega-gc01.md) | The Polymega USB light gun in PC games |

| Also | |
|---|---|
| [What is included](whats-included.md) | Every part you need, and whether it is here, on the Releases page, or yours to supply |
| [Legal notes](legal-notes.md) | Where everything came from and what was decided |
| [Open Raven add-on](../OpenRaven/README.md) | Playing the game Open Raven with the GC01: one folder to copy in, set-up and launch scripts |
| [ROM installers](../installers/README.md) | How the two installers work and how to build them |
| [Emulator patch](../emulator-patch/README.md) | The Justifier in the PicoDrive emulator |

## The three methods side by side

| | NES Zapper | 32X Justifier | Polymega GC01 |
|---|---|---|---|
| Display | CRT television | CRT television | Any monitor or television |
| What the gun senses | The moment its photodiode sees the electron beam | The same, through a lens | A camera picture of the whole screen |
| How the position is found | The program times the beam itself with a polling loop | The video chip latches its beam counter when the gun sees light | The PC finds a bright frame in the camera picture |
| Precision of one reading | 1 line down, 18 pixels across, refined by shifting the timing each frame | 1 line down, 2 pixels across | A fraction of a camera pixel |
| What the picture must do | Be bright wherever the player aims | Give light wherever the player aims | Carry a frame around its edge |
| Who does the work | The NES's CPU | The 68000 and the 32X's SH-2s | The PC |

## Recordings

[![NES demo](media/nes-zapper-demo.gif)](media/nes-zapper-demo.mp4)

NES Zapper demo, full clip with sound: [`media/nes-zapper-demo.mp4`](media/nes-zapper-demo.mp4)

[![32X demo](media/sega-32x-demo.gif)](media/sega-32x-demo.mp4)

32X Justifier demo, full clip with sound: [`media/sega-32x-demo.mp4`](media/sega-32x-demo.mp4)

Both are recordings of the demo ROMs running in emulators with an emulated gun.
