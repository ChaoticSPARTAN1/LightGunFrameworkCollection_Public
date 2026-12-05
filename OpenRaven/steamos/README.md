# Open Raven with the GC01 on SteamOS: what it took

Everything that had to change to play [Open Raven](https://github.com/wuzzy450/OpenRaven)
with the Polymega GC01 light gun on SteamOS (Steam Deck docked, Steam Machine), in one
place. The same changes are offered to Open Raven as
[pull request #26](https://github.com/wuzzy450/OpenRaven/pull/26). Until that is merged, this folder has what you need to apply them
yourself.

For how to set it up and play, read
[`../lightgun/polymega-gc01/steamos/README.md`](../lightgun/polymega-gc01/steamos/README.md).
This page is the record of what changed and why.

## Status (2026-12-05)

| | |
|---|---|
| Tested | Steam Deck OLED, SteamOS, docked to a 4K TV, Open Raven v1.1.4 + the patches here, **Desktop Mode**: gun detected, calibration, aim (accurate), trigger, reload, grenade, start, coin. A used gamepad takes player 2. Game without the gun unchanged |
| Gaming Mode, first try | Calibration screen on the TV and calibration OK. A real Steam Controller joined as player 2 and aimed with its gyro. **The gun's aim and buttons did not reach the game:** about 16 s in, the gun's serial port was hung up (`[Errno 5] Input/output error`) |
| Gaming Mode, with the fix below | **All checks pass.** Docked: calibration on the TV (mean error 21 px), the gun as player 1 (join, aim, trigger; camera 60 fps, no serial errors), a real Steam Controller (2nd gen) as player 2 with gyro aiming. Handheld, fresh start without the gun: the Deck's controls and gyro on player 1, 1280x800, 60 fps. The step-by-step setup is in [`../lightgun/polymega-gc01/steamos/README.md`](../lightgun/polymega-gc01/steamos/README.md#tested-setup-steam-deck-in-gaming-mode-step-by-step) |
| Not yet tested | A Steam Machine |

## Gaming Mode: the serial port hang-up

In Gaming Mode a Wine/Proton program was running next to the game. Wine scans the serial
ports at start-up and opens each one without `O_NOCTTY`. A program in its own session that
does that makes the port its controlling terminal; when it exits, the kernel hangs the port
up, and every later read by the gun driver fails with `EIO`. The camera kept aiming, but no
button reached the game, so player 1 never joined and no crosshair appeared. Reproduced on
the Deck with a few lines of Python doing the same open from a `setsid` child.

Fix, in `pmgun/serialport.py` and `pmgun/gunlink.py` (both copies of the add-on here):

- The driver locks the port for itself (`TIOCEXCL`): other programs' opens now fail with
  `EBUSY` and cannot hang it up.
- If the port fails anyway (USB hiccup, gun replugged), the driver releases the buttons and
  reopens it every half second; `driver.log` shows `(reopened Nx)`.

Both were tested with the real gun: with the lock, the scan is refused and polling carries on;
with the lock removed on purpose, the hang-up happens and the driver is back within a second.

## Why Windows' way does not carry over

On Windows the driver draws the white frame as an always-on-top window and moves the mouse
pointer. On SteamOS:

- In Gaming Mode, Gamescope shows only the game's own windows, so an overlay frame would not
  appear. **The game has to draw the frame.**
- The mouse is what a second player's gyro uses (Steam Input "gyro to mouse"). If the gun
  moved the pointer too, the two would fight. **The gun needs its own way into the game.**

## What changed

### 1. Open Raven itself (`openraven-patches/`, against v1.1.4 `e268fc9`)

| Patch | What it does |
|---|---|
| `rio2pad-gun-feed.patch` | `RIO2PAD_GUNFEED=<file>`: the driver writes player 1's aim and buttons into a 32-byte file on a RAM disk, and the game reads it. While a gun is live, the mouse aims for the player whose gamepad was used last, and a used gamepad takes an idle player slot (a docked Deck's own controls are gamepad 1). It also stops "Motion Sensors" joystick nodes being opened as players |
| `ravenui-gun-border.patch` | "Light gun border" (F1 > Input) or `RAVEN_GUN_BORDER="0.035,0.03"`: a white frame with a black gap, drawn by the game |
| `start_linux-gc01-hook.patch` | `start_linux.sh` hands over to the gun script when the gun is plugged in and ready |

Apply and rebuild (needs gcc/g++, libx11-dev, libvulkan-dev; on SteamOS use a container):

```bash
cd OpenRaven
for p in /path/to/steamos/openraven-patches/*.patch; do patch -p1 < "$p"; done
./openraven/fsr2/build_fsr2.sh && ./openraven/build.sh
```

Feed file layout (little endian): `u32 magic` (the bytes `GRUN`), `u32 seq`, `i32 player`
(1..4), `u32 flags` (1 = aim valid), `f32 x`, `f32 y` (0..1 across the picture, top-left
origin), `u32 buttons` (1 fire, 2 reload, 4 grenade, 8 start, 16 coin), `u32 seq` again.
The driver bumps `seq` 100 times a second. The game drops the gun after 500 ms without a
change.

### 2. The driver (`../lightgun/polymega-gc01/`, also in `../../polymega-gc01/`)

| File | Change |
|---|---|
| `gundriver.py` | `--feed FILE` and `--feed-player N`: write the gun feed instead of moving the pointer. Stops cleanly on SIGTERM |
| `pmgun/feedout.py` | new: the feed writer |
| `profiles/openraven-steamos.json` | new: buttons for the feed (the stick is unused) |

### 3. SteamOS scripts (`../lightgun/polymega-gc01/steamos/`)

| File | |
|---|---|
| `gc01-openraven.sh` | `detect`, `check`, `play`: calibration, driver, game, and a fall-back to a normal start on any problem |
| `setup-steamos.sh` | one-time set-up: Python environment next to the game, udev rule |
| `70-pmgun-lightgun.rules` | serial port access and 1 ms latency (no `/dev/uinput`) |
| `steam_window.py` | labels the calibration window with `STEAM_GAME` so Gamescope shows it |
| `gc01.conf` | settings |
| `feed_test.py` | a simulated gun, to test the game side without the hardware |

### 4. A portable Steam Deck install (`deck-launcher/`)

The two launcher scripts from a portable SD-card install (Open Raven, the game files and this
add-on in one folder), as an example of hooking the gun into your own launcher:

- `Launch-OpenRaven-GamingMode.real.sh`: the Steam shortcut's launch option
  (`bash ".../Launch-OpenRaven-GamingMode.real.sh" %command%`), 1280x800 fullscreen.
- `Launch-OpenRaven.sh`: Desktop Mode, a 960x600 window (`OPENRAVEN_WINDOW=WxH` or a
  `desktop-window.txt` for a bigger one with the gun).

Both call `gc01-openraven.sh detect` and then `play`. The line that starts the game without
the gun is unchanged.

## Found on the first real run

Things `../../polymega-gc01/docs/steamos.md` listed as unknown, now known for a Steam Deck:

| Question | Answer |
|---|---|
| Is `ftdi_sio` in the SteamOS kernel? | Yes. `/dev/ttyUSB0` appears |
| Can the user open the serial port? | Yes on the test Deck, even without the udev rule, and the latency timer was already 1 ms. The rule is still installed by the set-up for machines where that differs |
| Does `python3 -m venv` + pip work? | Yes (Python 3.14). Pin numpy 2.4.4 / OpenCV 4.13.0: pip's default was OpenCV 5.1, which is untested |
| Camera format | MJPEG 640x480 at 60 fps, once the driver asks for two capture buffers. With one buffer (fine on Windows) V4L2 delivers only 30 fps, which is what the first test ran at |
| Virtual pointer through `/dev/uinput` | Not used. The gun feed replaced it |
| Frame in Game Mode | Drawn by the game. Confirmed in Gaming Mode |
| Calibration fit on a 4K TV | mean 73-84 px, worst 120-209 px of 3840 before the fine correction; aim felt accurate |
| Game resolution in Gaming Mode | With a Steam Deck docked to a 4K TV, Gamescope gave the game 1280x720 at a steady 30 fps (handheld: 1280x800 at 60). Fine to play. This is specific to that Deck + 4K TV setup, not a SteamOS limit: other machines, TVs and display settings may well allow a higher resolution or frame rate, and are open to experiment |
