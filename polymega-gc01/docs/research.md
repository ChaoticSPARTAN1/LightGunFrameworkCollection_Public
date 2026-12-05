# Research notes: Sinden light gun and the Polymega GC01

Gathered 2026-12-04 from public sources. "Confirmed" means a source says it;
"inference" is this project's reading. Two sources (sindenwiki.org and the Polymega
product page) were not read directly; claims from them rest on search-result excerpts and are marked.
Nothing here was copied from proprietary software; protocol facts are stated in our own words.

## How it compares with what the gun reports

| Question | Retail Sinden (sources) | Polymega GC01 (measured here) |
|---|---|---|
| Hub | Microchip `0424:2512` | Terminus `1A40:0101` |
| Camera | `16D0:1098` "SindenCamD" (also `32E4:9210`, `05A3:9210` on older guns) | `16D0:1097` "CamE" |
| Controller | ATmega32U4, `16C0:0F01/0F02/0F38/0F39`, CDC serial + HID mouse/keyboard | FTDI FT231X `0403:6015` UART only, no HID |
| Camera modes | 640×480, MJPEG 60 fps, YUYV 30 fps | Same |
| Camera mounting | Upside down (sindenrs notes) | Upright |
| Serial | 115200, 7-byte `AA … BB` frames, button reports after command 50 | Silent; answers the Sinden version query with non-Sinden bytes |

Inference: the camera is a Sinden-family module (same vendor ID, product ID one below
SindenCamD, same modes). The rest of the board is different: a UART-only
microcontroller behind an FTDI chip. Sinden's PC software looks for the `16C0:0F0x`
serial device and its HID interfaces, so it will not recognise this gun.

## 1. Sinden USB identity

- Gun IDs `16c0:0f01`, `0f02`, `0f38`, `0f39` (blue, red, black/P1, P2):
  https://github.com/schlarpc/sindenrs/blob/main/udev/70-sinden-lightgun.rules ,
  https://github.com/schlarpc/sindenrs/blob/main/src/ids.rs ,
  https://github.com/MrLightgun/MiSTerSindenDriver
- Real `dmesg`: hub `0424:2512`, camera `16d0:1098` "SindenCamD", gun `16c0:0f39`
  "SindenLightgun" as `cdc_acm` plus HID keyboard and mouse:
  https://gamingonlinux.com/forum/topic/6164 ;
  matching `lsusb`: https://github.com/batocera-linux/batocera.linux/issues/11251
- Older camera `32e4:9210` "SindenCameraE": https://github.com/SindenLightgun/SindenLightgunLinux ,
  https://www.virtualhere.com/node/3291
- The gun stores the camera name it expects:
  https://github.com/MrLightgun/MiSTerSindenDriver/pull/31
- Not found anywhere: `16d0:1097`, the string "CamE", or any published range of `16d0:109x` IDs.

## 2. How Sinden tracking works

- A thin border is added round the picture as the reference:
  https://www.sindenshop.com/en-us/pages/information-about-the-sinden-lightgun ,
  https://sindenlightgun.com/details/
- 60 fps camera in the gun; the image processing runs on the host:
  same pages; https://hackaday.com/2018/06/28/a-lightgun-for-lcds-thanks-to-maths/
- Patent US 11,314,339 B2 (Andrew James Sinden, priority 2018-05-13): camera on the
  pointing axis, border or partial border, blob/edge/corner/quadrilateral detection,
  position as a percentage of the display, output as an absolute USB mouse:
  https://patents.google.com/patent/US11314339B2/en
- In the retail product the host sends the computed position back to the gun, and
  the gun emits it on its own USB mouse: https://github.com/schlarpc/sindenrs
- Vendor default settings (640×480, white colour match, exposure -7 or auto):
  https://github.com/batocera-linux/batocera.linux/blob/master/package/batocera/controllers/guns/sinden-guns/LightgunMono.exe.config.template
- Advice: stand at least 1.5 display widths back, avoid direct sunlight on the screen (sindenshop page).
- Border options in Batocera: thin/medium/big, white/red/green/blue:
  https://wiki.batocera.org/emulators:lightgun_games

This project's tracker uses the same general idea (border, quadrilateral, homography)
written from scratch with OpenCV; see `pmgun/tracker.py`.

## 3. Retail Sinden serial protocol (public reverse-engineering)

Source: the MIT-licensed https://github.com/schlarpc/sindenrs (its `docs/notes.md`
and protocol module), partly corroborated by
https://github.com/MrLightgun/MiSTerSindenDriver/pull/31 .

- 115200 8N1, DTR and RTS asserted, over the ATmega32U4's CDC port.
- Host frames are 7 bytes: `AA cmd p1 p2 p3 p4 BB`. Replies are unframed.
- Position: command 40, X and Y as 16-bit big-endian, 0..32767 = 0..100%.
- Buttons: `FE state1 state2 96` on each press and release, only after command 50.
  Bit 0 of `state1` is the trigger; other bits are not publicly assigned.
- Read-only queries include 101 (firmware version), 102 (camera name), 111/113/115 (ID, colour, date).
- Write commands exist (103 camera name, 105/107 calibration to EEPROM, 60 button map). Never send these.
- Streaming needs a SHA-256 challenge-response using secrets embedded in the vendor
  software. **Not used here; reusing them would not be clean-room work.**

## 4. The Polymega gun

- Announced 5 June 2019 as "Retro Gun Controller RGC01", "Powered by Sinden Technology":
  https://polymega.com/blogs/system-software-updates/a-light-gun-for-the-hdtv-generation ;
  now "GC01": https://polymega.com/blogs/system-software-updates/gc01-light-gun-now-available-for-preorder
- Playmaji licensed the technology from Andy Sinden; trigger, four side buttons, a
  clickable analogue stick, no pump and no recoil, 8 ft USB-A cable:
  https://www.timeextension.com/reviews/polymega-gc01-gun-controller-is-this-next-gen-light-gun-worth-the-four-year-wait
- Console support arrived in System Update 1.1.35 (7 July 2025):
  https://www.timeextension.com/news/2025/07/polymegas-1-1-35-update-finally-brings-light-gun-support-here-are-the-games-you-can-play
- The retail Sinden does not work on Polymega (same review); a Japanese blog says the
  GC01 was heavily customised and cannot be used on PCs:
  https://note.com/369chronicle/n/n21aedd26f193?hl=en
- **Official Windows support is reported to exist now:** Polymega App 0.7.25.19
  (4 September 2026) lists "GC01 now functional in Polymega App for NES, SNES, PS1, SS":
  https://polymega.com/blogs/system-software-updates/polymega-app-0-7-25-19-now-available
  (not tested here). That app would be the best source for the serial handshake.
- Not found: an FCC filing, a teardown, PCB photos, schematics, any report of the GC01
  with Sinden's PC software or on Linux, or any public note on its serial link.

## 5. How the Polymega console draws its border

- Blue border; display aspect must be "Border Fit"; calibration under HOME > Controller > Aim
  (Time Extension review and the note.com guide above). No thickness or RGB value is published.
- Emulated peripherals: Zapper, Super Scope, Menacer, Justifier, Virtua Gun/Stunner, GunCon (pre-order page).

This project draws a white border by default; blue and other pure colours are
available (`--border-color`) and separate better from bright picture content.

## 6. Open Raven (first target game)

Read from the project's public source and README on 2026-12-04 (v1.1.4, commit `e268fc9`):
https://github.com/wuzzy450/OpenRaven (MIT licence).

- A loader that runs the arcade game's own binaries on Windows and Linux; the user
  supplies the game archive.
- Aim: "Mouse aim" setting, `screen` by default. Windows reads `GetCursorPos`
  (`openraven/win/rio2pad_win.c`, `poll_mouse`), Linux reads `XQueryPointer`
  (`openraven/rio2pad.c`). The pointer position is mapped onto the game picture with
  the black bars excluded. Mouse input is ignored while the game window is not
  focused, while the pointer is outside the window, and while the F1 menu is open.
- Buttons: left = fire, right = reload, middle = grenade; Enter or `1` = start,
  `5` = coin, F1 = settings. The mouse drives player 1 only.
- Windows "fullscreen" is a borderless pop-up window the size of the monitor (one
  pixel taller by default), titled "Halo: Fireteam Raven"; rendering is OpenGL.
  Linux runs the game in a bubblewrap sandbox and asks the window manager for fullscreen.
- Its F1 overlay is drawn into the game picture before the picture is scaled into
  the window (`ravengfx_overlay_draw`), which is where a built-in light gun frame can go.
- It has no light gun frame and no support for camera light guns of its own. Open
  issues at the time: two-player raw input (#23), recoil (#24), aim drift under Wayland (#19).
