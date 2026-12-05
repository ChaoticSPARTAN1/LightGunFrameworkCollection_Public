# 32X Justifier tracking demo

A Sega 32X ROM that tracks where a Konami Justifier light gun is aimed,
continuously and without flashing the screen, in a grimy underground
shooting range drawn in real perspective by the SH-2s. It is the 32X counterpart of the NES Zapper demo in the
project root, with a light-gun library and a small platform layer meant to be
reused in other 32X projects.

- **ROM:** `build/justifier_demo.32x` (4 MB, NTSC, 32X cartridge image).
- **Needs:** Mega Drive/Genesis + 32X, a CRT television, a Justifier (blue gun) in controller port 2, a control pad in port 1. A flash cartridge that runs 32X images.

## Status

**Verified in an emulator and by simulation; seven reports from a real console so far.
The latest: with the faint gun light, aiming off the screen (which is how the weapon is
changed) kept being taken for a gun that needed more light, so the light grew and the
picture was flashed, all the time. Nothing in play changes the light or the picture any
more: the strength is found on the calibration screen, which is one move away (gun START
held + trigger). That has not yet been on hardware. The disc that did track there is
still in the ROM as strength 4 of 4.**

1. First build on a real 32X with a Justifier in port 2 (CRT): the gun tracked on the
   calibration screen (aimed at the white mark) but not in the game, where every shot
   read as off the screen and changed weapon, and the TV gave a high whistle. Taken
   causes: the picture too dark for the gun; the PWM carrier at the 11 kHz sample rate.
   Changed: palette level 2 by default, a 22 kHz carrier, gun detection on screen.
2. That build on hardware: the sight followed the gun in the game, but vanished when
   the gun was held still, vanished before it reached the edges of the screen, and the
   view did not turn at the edges. Changed, and **not yet run on hardware**:
   - *The sight never goes away.* Once the gun has reported, its aim point is kept:
     through dropped frames, held still over something dark, or aimed past an edge
     (`valid` in `lightgun.h` stays set).
   - *Edges.* A reading up to 56 pixels outside the picture is clamped to its edge,
     not dropped. A gun that goes dark close to an edge (20 pixels) or while moving
     towards one (within 72, or coasting on at the speed it had) is taken to have
     left that way: the sight slides to 10 pixels inside that edge (clear of a TV's
     overscan) and waits there.
   - *Edge look* follows the aim position instead of waiting for the last pixels:
     it starts 112 pixels from the left and right edges (78 from the top and
     bottom), is complete 36 (28) before them, and eases back when the aim returns.
   - *Driver.* The H counter's value 0xE4 (one pixel long on a real VDP) is mapped.
     (Three more changes made to the 68000 driver at this point were taken out
     again after the third report, below.)
   - *The picture is the original one and the game never touches it.* The
     decision after this report: the game starts on palette level 0 (the room as
     first drawn), nothing brightens it and nothing flashes it. Pad MODE (or DOWN
     on the calibration screen) is still there as a manual step, 0 to 4.
   - *Shots go where the sight is.* A gun that reports nothing keeps its aim point
     and a pull fires there, however long it has been dark. Only a gun taken to
     have left by an edge (or never seen at all) cannot fire: that pull is the
     shot off the screen, which changes weapon.
3. The build with all of the above (and the 4 MB weapon views) on hardware: **no
   working aim** with the Justifier in port 2. Not yet known from that report whether
   the gun gave no readings at all or only over the bright parts of the picture. What
   differs from the build of report 2, and what was done about each:
   - *The picture starts on level 0*, the level of report 1, where the gun read only
     on the white calibration mark. **The most likely cause.** It is a deliberate
     choice and has been left alone. What changed is that the game now says so: the
     sight is cyan while the gun is reading and turns orange when it is only being
     held (blinking while parked at an edge); after a second without a reading the
     game writes "GUN SEES NO LIGHT HERE: SIGHT HELD", the brightness level and the
     button that raises it (pad A in the game, MODE, or DOWN on the calibration
     screen); after 2.5 seconds a line of raw gun facts is added.
   - *The 68000 driver had three changes that only an emulator had seen*: the
     interrupt handler ignored latches from line 226 down, `jus_frame` waited three
     lines before reading, and the HV latch was switched off and on every vertical
     blank. None should stop a real gun, but none can be shown not to. **All three
     are reverted**: `justifier.s` and `justifier.i` are again, byte for byte, the
     ones that tracked on hardware in report 2.
   - *The Y-centre limit* (the reading is the middle of the lit lines only when
     they span less than this) had been raised from 64 lines to 120 on the
     simulation's word alone; it is back at 64, as on the build that tracked.
   - *The sight was held, coasted and parked by the new filter*, which made a gun
     giving no readings look like a sight that had merely stopped. The filter is
     unchanged; the sight colour and the messages above now tell the two apart.
     Known and left for a decision: over a dark picture a swing that loses the
     light within reach of an edge is taken to have left by it, the sight goes to
     that edge and the pull changes weapon. The game now writes "NO LIGHT: GUN
     TAKEN TO BE OFF THE PICTURE" there, with the brightness level.
   - *Follow-up the same day: calibration worked, in the game it would
     not aim or "lost connection", and the screen kept saying no Justifier was in
     port 2.* That settles two things. (1) The gun, the latch and the interrupt
     work; the failure is the dark game picture. **The game now starts on level 2
     again**, the level at which it tracked on hardware; `build/justifier_demo_original_picture.32x`
     is the same build starting on level 0, and pad A / MODE steps the level either
     way. (2) The driver's twice-a-second ID check, which runs only while the gun
     is dark, reports a real, plugged-in Justifier as absent. **The periodic ID
     check is removed** (the ID is read once at start-up; light pulses prove a gun
     for good), the game never says "no Justifier" any more, and a gun that has
     been seen stays present. Also: while the picture under the sight is too dark
     for a gun (the game measures the frame it drew), a loss of light is no longer
     taken for leaving by an edge; the sight is held and a pull fires.
   - *Then: a fixed level 2 was still much less responsive than the earlier build.*
     That build had also lifted the picture a step on every blind shot, so it
     did not stay on 2. **Automatic brightness** is back, without the flash: the
     game starts on level 2 and goes one level brighter each time the gun, having
     been reading, stays dark for 0.4 s with its sight inside the picture (not
     parked at an edge), up to level 4. It never goes down by itself. Pad DOWN on
     the calibration screen sets a level by hand (0-4) or returns to automatic.
     Run on the console: it tracked better, but from level 2 up the whole game
     looks washed out.
   - *Then: keep the picture's own colours and still aim accurately.* Measured
     first: the build that played well the night before showed the game at the
     level-2 look (mean level 100 of 255, a quarter of the picture dark); the
     picture as drawn is 59 with three quarters dark, and has never tracked on
     the console by itself. So the fix cannot be a level. It is the **gun
     light**, now the default: the game is shown as drawn (level 0) and only a
     disc under the gun's aim is lit, on every other scanline so the picture
     shows through it. See "The gun light" below. Automatic brightness is still
     in the ROM (pad A or MODE in the game swaps the two) and is the default of
     `justifier_demo_auto_brightness.32x`. Run on the console (BLD 1204-1933,
     a disc about 54 pixels in radius lifted to at least 62% of white): **it
     tracked**, but the disc was "way too much": too large, too bright and
     distracting. Automatic brightness was also too bright at its top level.
   - *Then: a light that is not distracting.* The gun light now has **four
     strengths**. 1 is faint and small, 2 medium and small, 3 strong and small,
     4 strong and wide: 4 is the disc that tracked on the console, unchanged.
     The game starts on 1 and finds out what the gun needs: straight after the
     calibration shot the white box turns into three dim striped fields, a
     sixth of a second each, and the faintest one the gun reads is the strength
     the game plays at (none of them: strength 4). Pad A in the game steps it
     by hand. Run on the console (BLD 1204-2038): that build also made the
     light stronger by itself in play, and lit the whole picture to look for a
     gun that had gone dark. **Both fired every time the gun was aimed off the
     screen**, which is how the weapon is changed and happens all the time: the
     picture kept being flashed and the light kept growing.
   - *Then: aiming off the screen must cost the picture nothing.* A gun that
     gives no reading cannot be told from one aimed away, so the game no longer
     concludes anything from it but "off the screen". In play **the strength
     never changes by itself, the whole picture is never lifted or flashed, and
     automatic brightness is gone from the settings.** What the gun needs is
     settled on the calibration screen (the strength test), and that screen is
     one move away: **gun START held and a pull of the trigger** (or pad Y),
     then the shot at the cross, and the game carries on where it was with the
     score as it stood. The lit frame for a gun off the screen is, at strengths
     1 to 3, no longer a painted border: the picture's own edge glows faintly
     on every other line. If the gun went dark in the open its patch stays
     under the held sight, so aiming back at the sight picks it up. The price:
     a gun that outruns its light in a fast swing is not searched for; the
     sight waits where it was until the gun is aimed back at it or crosses the
     edge. The small patches widen more with speed to make that rarer.
     **Not yet run on hardware:** strengths 1 to 3, the strength test, the
     edge glow, the quick recalibration. Only strength 4 (disc and painted
     frame) is proven there; pad A in the game steps 1, 2, 3, 4 and round
     again.
   - *The read-out* (pad X, or hold pad C) was rebuilt to settle this from a
     photograph of the television: see "Reading the gun read-out" below. The
     calibration screen also shows the build's date and time, top right.

`python tools/sim_gun.py` is a math simulation of the whole chain (CRT raster, the
VDP's H and V counters with the H jump and the early V step, a gun with a field of
view, a brightness threshold, tremor and dropouts, both ways the driver can get its
reading) feeding this folder's own `lightgun.c`, compiled for the PC. Its report is
`build/sim/report.txt`. It checks: the counter maps to the right pixel within 2 at
every edge and corner for every gun delay from 0 to 200 pixel-times; a still gun
keeps its sight for a minute through 20% dropped frames and bursts of up to 1.5 s;
the sight ends on the edge and the view fully turned for sweeps past every edge and
corner; the turn has no step, jolt or overshoot; a still gun near an edge that
drops out stays put. It also measures what it does not require: very fast flicks,
and how much of the original picture a gun of each sensitivity can see.

`python tools/sim_light.py` is the statistical test of the gun light: this
folder's `lightgun.c` compiled for the PC, the game's real stills, palettes and
light tables, a modelled gun (a view of 8 to 48 pixels' radius, a threshold of
45% to 90% of white) and a modelled hand (smooth swings between targets, tremor,
trips off the screen, trigger pulls), ten 90-second runs for each gun, with
bootstrap intervals. It compares the gun light with the whole picture at level 4
(the most a level can do). Latest report (`build/sim/light_report.txt`), for the
six guns inside the range the console reports fit, with the strength test
modelled and nothing in play to make up for a wrong strength: the whole picture
is never lifted and the strength never changes; the gun reads on 92.9-99.7% of
the fields it is aimed at the screen and 95.6-100% of those in which it is
stopped on a point (the picture as drawn: 22-59%; before, with the search,
99.6-100%); shots land within 8 px of the aim 82.6-97.9% of the time (level 4:
66-100%); the sight is within 2 px of level 4's at the 95th centile; a pull off
the screen is recognised 96-100% of the time (level 4: 81-93%); 90-96% of the
picture, over time, is in its own colours. The losses are the small-view guns
on the two faintest strengths outrunning their patch in a fast swing, and the
modelled hand never does what a player would (aim back at the held sight), so
they are worst cases. The strength the test picks depends on the gun: 1 or 2 for
a threshold of 45-55% of white, 3 or 4 above that. A gun with a threshold above
about 75% does not read even strength 4 everywhere (at 90%, hardly at all): for
that gun the whole picture has to be lifted by hand on the calibration screen.
What it cannot know: the real gun's view and threshold, and the real
television, so it cannot say which strength the real gun will get.

`python tools/test_rom.py` runs the ROM in PicoDrive (patched so its Justifier
can be selected) and passes 110 checks: boot with the gun light on at its faintest, the settings cycle (the four strengths of the gun light, five levels by hand, and no automatic setting), the strength test after the calibration shot (the faintest field read becomes the strength; a gun that reads none gets strength 4 and the painted frame), the gun light itself
(only a small disc round the aim changes, on every other line and only upwards; a gun
that goes dark in the open costs the picture nothing: no lift, no white, no
stronger light; after a third of a second the picture's edge glows and the patch
stays under the held sight; every pull there changes weapon; an edge exit gets the
glow at once and no patch; six trips off the screen and back, with a pull each time,
leave the picture and the strength as they were; the pad cannot put the light out;
the debug panel does not cover it; pad A and MODE step its strength round and lead
nowhere else), the quick recalibration (gun START held + trigger, or pad Y: no shot
fired, the asking pull not taken as the shot at the cross, back to the same scene
with the score, the new correction and the strength the test found), gun detection (present and absent), aim within 2
pixels at 25 points (the emulator's gun is exact, so the measured error is 0),
a sight that stays through a dropout, 20 seconds perfectly still and 20 seconds of
no light at all, the sight at all four edges and corners, a dropout near an edge
holding position, a swing past an edge parked on it, calibration set/apply/clear,
all three fire modes with shot counts, the three weapons with ammunition and
reloads, the off-screen shot (a swing past an edge, then a pull), a pull just after
the light is lost and one after seconds of darkness both firing at the sight, no
white frame and no change of brightness ever, gun
START tap and hold, red = 10 and gold = 100 scoring, blood that stays, the edge
look (part turn for part of the way, full turn at each edge and two corners, no
jump larger than 8 pixels in 4 frames, easing back, holding when a still gun goes
dark, bullet holes and kills under the aim while turned), debug read-out, two-gun
switching, console reset, pad-only play, sound output, and every frame finishing
inside two vblanks (30 frames a second). Spare time, measured by building at 20
and 30 frames a second: two vblanks are about 384 units. In the worst automated
case (shotgun fired as fast as it reloads into a full room while the aim jumps
between targets) the busiest frame had 90 units to spare without the gun light
and 21 with the strong, wide one (strength 4, about 5%; the smaller strengths
repaint a quarter of that area or less); an ordinary frame with the light on has
about half its time to spare. A frame that does run over is shown a vblank late
and nothing else changes.

A second review of the code after this pass, looking for ways
the four complaints could still fail on hardware, led to these fixes: coasting that
never stopped, jumps counted as speed, a second shot from one pull, pulls by an edge
that could only change weapon, a jump that was never confirmed when readings came
every few frames, the pad's aim dead once a gun had been seen, calibration refused
on a single dark frame, and gun-reset edges that could have been read as light.
What it raised that is **not** fixed:

- A gun that goes dark more than 20 pixels from an edge while moving slower than
  about 45 pixels a second is left where it went dark; nothing tells it from a gun
  held still.
- (The white frame it objected to is gone: see above.) With no flash, a gun that is over a dark part of the picture cannot be told from one that has drifted: the shot goes where the sight is drawn.
- Without interrupts the driver reports the bottom of the lit spot, not its middle.
- Two-gun mode with no pink gun, and the half-second ID check, rest on how a real
  gun's lines settle. PAL is not handled.
- Whether switching the VDP's latch off and on freezes the counter where it stands
  (the no-interrupt path needs it), and how much of the level-0 picture a real gun sees.

What the emulator cannot tell us, and so is **untested**:

| Question | Why it is open |
| --- | --- |
| Does the HV latch work with a 32X attached? | It should (the 68000 owns the Mega Drive VDP and port 2), but no released 32X game uses a light gun. |
| The horizontal offset in 320-pixel mode (`LG_X_BIAS`) | Every Justifier game runs in 256-pixel mode. The value is PicoDrive's; a real gun will differ. The calibration step absorbs any constant error. |
| Is the gun detected? | The calibration screen says whether a Justifier answers in port 2 (peripheral ID read twice a second while no light is seen; any light pulse also counts as a gun) and whether it sees light this frame; in the game a line appears when it does not. The ID read is from documentation and emulator sources, unconfirmed on hardware: tracking never depends on it. If the gun's light pulses arrive without their interrupt, the driver falls back to the latched counter whenever its value has changed since the last frame (the fallback as it was on the build that tracked on hardware). |
| How many pulses a real gun gives per frame, and on which lines | PicoDrive gives exactly one, on the aimed line. The driver takes the first pulse for X and the middle of the lit lines for Y (`LG_Y_CENTRE`). |
| Is the picture bright enough for the gun? | **Probably not everywhere, by choice.** Level 0 (the original room, mean level 63 of 255) is the default again; on hardware the first build tracked only on the white calibration mark at this level, and at level 2 it tracked but dropped out towards the edges. The simulation's reading of those reports: a gun with a threshold that fits them reports over only 33-41% of the level-0 picture (35-38% of the outer band), mostly the far wall, the lit floor, the lamps and the creatures; a more sensitive gun (threshold 0.35 / 0.25) would see 65% / 91%. What the game does about it without touching the picture: the sight never goes away, holds its last position while the gun is dark, coasts on if the gun was moving, is parked by the edge it left by, and a pull fires where the sight is. So over dark parts the sight lags until the gun crosses something it can see. Pad MODE steps the palette (0-4) for anyone who would rather have the tracking. Nothing here is measured on a real gun. |
| The pink (second) gun | PicoDrive models the blue gun only. The alternating read is written from documentation and never exercised. |
| Frame rate on hardware | Emulated SH-2 timing is approximate. In the worst automated case (shotgun fired as fast as it reloads into a full room) the busiest frame has about 5% of its time to spare with the gun light at strength 4 (21 of 384 units; 23% without it; the smaller strengths fall between), so the heaviest moments may drop a frame on hardware. If hardware is slower, build with `EXTRA_CFLAGS=-DFRAME_TICKS=3` for a locked 20 frames a second. |
| The edge look's fine scroll | The view pans by starting each frame 0-3 bytes into the frame buffer: the line table takes the even part and the 32X VDP's one-pixel screen-shift bit the odd part, set in vertical blank with the buffer swap. PicoDrive models both; untested on hardware. If a real console shows a one-pixel horizontal shimmer while turning, that bit is the suspect. |
| Gun detection | The ID check is reported in the read-out (`GUN OK` / `NO GUN`, and the raw `PORT ID`) and does not block anything. |

One thing is not in this folder: the Sega 32X start-up block (ROM `0x3F0-0x7FF`),
which every 32X cartridge must carry. `tools/build.py` reads it from
`tools-local/32x-startup.bin` (ignored by git) and checks its SHA-256.

## Controls

| Input | Action |
| --- | --- |
| Gun trigger | Fire |
| Gun trigger while aiming off the screen | Next weapon |
| Gun START, tap | Next fire mode (single, full auto, semi+auto) |
| Gun START, hold 3/4 second | Next scene (calibration, free aim, target range) |
| Gun START held + trigger | Calibrate again: to the calibration screen, and after the shot at the cross back to where you were, score kept |
| Pad START | Next scene (skips calibration) |
| Pad B | Next weapon: machine gun, revolver, shotgun |
| Pad C, tap | Next fire mode |
| Pad C, hold / pad X | Debug read-out on/off |
| Pad Y | Calibrate again (the same, from the pad) |
| Pad Z | Second (pink) gun on/off |
| Pad MODE, or pad A in the game | With the gun light on (the default: picture as drawn, a lit disc under the aim): the next strength, 1 to 4 and round to 1. With a whole-picture level set by hand (chosen on the calibration screen) it steps the level (0-4, wraps). Nothing else changes either |
| Pad direction + A | Aim and fire without a gun (green reticle) |

**Edge look.** The view turns towards wherever the aim is, away from the middle
of the screen: up to 31 pixels sideways and 16 up or down. Nothing in the
middle; it starts 112 pixels from the left and right edges (78 from the top and
bottom), grows smoothly and is complete 36 (28) pixels before the edge, which a
real gun may never reach. It follows the aim both ways, so it eases back when
the aim returns to the middle, and it holds if the gun stops reporting. Shots, hits, blood and
bullet holes all land under the aim whichever way the view is turned.

**Sights and ammunition.** Each weapon has its own sight: corner brackets
that open with sustained fire for the machine gun, a fine cross with range
ticks for the revolver, a broken ring the size of the pellet pattern for the
shotgun; all grey while reloading. The middle of every sight is a bright
block with only a thin dark edge, so the gun still sees light where it is
aimed. The ammunition is drawn as the weapon holds it: a 40-round belt that
empties, the six chambers of the cylinder, two shells.

On the calibration screen: aim at the cross and fire. LEFT/RIGHT change the
smoothing, UP turns the pink gun on, DOWN goes round the picture settings (gun
light strengths 1 to 4, then whole-picture levels 0 to 4 by hand, and round),
A turns the music on and off, B clears the correction. With the gun light chosen
the calibration screen itself is shown at level 2, as it was when it was proven
on the console. After the shot the white box becomes three dim striped fields
for half a second ("HOLD STILL, MEASURING THE GUN LIGHT"): keep the gun on the
box until the game starts; the game then says which strength it found. A
strength chosen by hand afterwards (pad A in the game) is kept until the next
calibration. A pull while the gun's START is held does not count as the shot.

**The gun light.** A light gun reports where it is aimed only when the picture
there is bright enough for its sensor, and this game's picture is mostly dark.
Instead of brightening all of it, the game lights what the gun is looking at:

- *The patch.* A disc under the aim, repainted on every other scanline through
  a table that keeps each colour's hue, softer in two rings at the rim. It
  leads a moving gun (the picture is two to four fields behind the reading) and
  grows with speed. It comes in four strengths:

  | Strength | Lifts what is darker than | Radius at rest |
  | --- | --- | --- |
  | 1 faint | 48% of white (brighter colours are left alone) | half the gun's view + 12, at least 16; rings 3 wide |
  | 2 medium | 58% of white (the same way) | half the gun's view + 16, at least 20; rings 3 wide |
  | 3 strong | every colour to at least 62% of white | as 2 |
  | 4 strong and wide | as 3 | half the gun's view + 20, at least 44; rings 5 wide: about 54 in all, the disc that tracked on the console |

  The gun's view is the number of scanlines it pulsed on over the white
  calibration box. The strength is the one the calibration test found (see
  above) or the one chosen by hand, and **nothing in play changes it**. The
  small patches (1 to 3) widen by up to 44 pixels while the gun swings fast and
  narrow again in a third of a second. A gun whose view is taller than 52 lines
  gets strength 4 on every line.
- *A gun that gives no reading.* It cannot be told whether it is aimed off the
  screen or just cannot see, and off the screen is the usual reason by far
  (that is how the weapon is changed). So nothing is done to find out: the
  whole picture is never lifted and the light never grows. For a third of a
  second the patch waits where it is. Then the gun is taken to be off the
  screen: a pull is a shot off the screen (next weapon), and the edge of the
  picture is lit for it to come back over. If it left by an edge the patch goes
  out; if it went dark in the open the patch stays under the held sight, and
  aiming back at the sight picks the gun up at once.
- *The lit edge.* At strengths 1 to 3 it is the picture's own outer 16 pixels
  lifted through the patch's table on every other line: a faint glow, and on a
  television that hides the outer ten pixels, a thin one. At strength 4 it is
  the painted bright frame that was proven on the console with that strength.
- *If the sight keeps getting left behind:* the light is too faint or too
  small for this gun. Pad A in the game gives the next strength; gun START
  held + trigger runs the calibration and its test again.

The read-out's `LIGHT1` to `LIGHT4` row (the number is the strength) shows the patch radius (500 more when on every line) and the height of the gun's view in lines.

| Weapon | Rounds | Shot | Reload |
| --- | --- | --- | --- |
| Belt-fed machine gun | 40 | 12 a second in automatic, 7-pixel spread | cover up, old belt out, new belt in, cover down |
| Revolver | 6 | one exact shot, double damage | cylinder swings out, cases fall, rounds go in two at a time |
| Double-barrel shotgun | 2 | 9 pellets scattered up to 26 pixels | breaks open, two shells slide in |

Each weapon has its own muzzle flash, drawn at its muzzle and behind the gun (the barrel hides the near part of it): thin
ragged spikes from the machine gun's flash cone, a compact ball with side jets
for the revolver, a big rolling fireball with sparks for the shotgun. One of
four bursts is picked at random per shot (never the same twice running),
followed by a dull ember and a curl of smoke, and the gun is lit by it.

Fire modes: **single** fires once per pull; **full auto** fires while the
trigger is held; **semi+auto** fires once per pull and turns automatic after
the trigger has been held for a third of a second. A weapon reloads by itself
when it runs dry. In the target range red creatures score 10 and the small,
fast gold ones 100.

**The sight's colour** says what the gun is doing: cyan, it is reading the
screen; orange, it has given no reading for a third of a second and the sight
is being held where it last was; orange and blinking, it is parked at the edge
the gun left by (a pull there changes weapon).

**Reading the gun read-out** (pad X, or hold pad C; a red cross marks the
unfiltered reading). Each line is a label and up to two numbers:

| Line | First number | Second number |
| --- | --- | --- |
| `BLUE` | `GUN OK`; `NO GUN` (nothing has answered as a Justifier in port 2 or sent light); `NO ID` (the gun has been seen but is not answering the ID check now: harmless, and worth knowing); `NO IRQ` (light read from the latched counter, its interrupt never came) | |
| `PORT ID` | The peripheral ID read from port 2: 1 or 0 a Justifier, 15 nothing, 13 a control pad | |
| `IRQ` | Light pulses (level-2 interrupts) in the last frame. A real gun gives one per scanline it can see: tens. 0 = no light | The most in any frame of the last second |
| `LATCH` | The scanline latched at the frame's first pulse (0-223 in the picture) | The H counter latched there |
| `LAST` | The scanline of the frame's last pulse | |
| `SEEN` | How many of the last 60 frames had light: 60 solid, 0 none, anything between is a gun over a picture too dark for it | How many of those were read without an interrupt |
| `DARK` | Frames since the last reading (255 = long ago or never) | The edge the sight is parked at: 1 left, 2 right, 4 top, 8 bottom; plus 16 while the game judges the picture under the sight too dark for a gun |
| `TOTAL` | | Light pulses since power-on (wraps at 65536): it must climb while the gun sees the screen |
| `RAW` / `AIM` | Unfiltered and filtered aim, x | y |
| `CAL` | Calibration offsets, x and y | |
| `LEVEL` | Picture brightness, 0 (the original) to 4 | Smoothing, 0-2 |
| `TRG FR` | Frames the trigger has been held | Vertical blanks per drawn frame (2 = 30 a second) |

After 2.5 seconds without a reading the game also prints the short form by
itself: `ID` (port ID), `IRQ` (most pulses in a frame of the last second), `SEEN`
(frames of the last 60 with light), `V` and `H` (the last latch) and `L` (level).

## Build and test

```
python tools/build.py       # art + sound + SH-2 + 68000 -> build/justifier_demo.32x
python tools/test_rom.py    # emulator checks, screenshots in build/test/
python tools/sim_gun.py     # math simulation of the gun and counters (needs a host gcc); report in build/sim/report.txt
python tools/sim_light.py   # statistical test of the gun light (needs a host gcc and numpy); report in build/sim/light_report.txt
python tools/capture_weapons.py   # each weapon at rest, firing, reloading -> build/test/weapons_sheet.png
python tools/record_video.py      # a scripted play-through with sound -> build/test/gameplay.mp4 (needs ffmpeg)
```

Every distinct build is also copied to `backups/` with its date and a short
hash in the name; nothing there is ever overwritten or deleted (profiling
builds with `EXTRA_CFLAGS` are not kept). `build/justifier_demo.32x` is always
the newest.

Python 3 with numpy (the art is ray-traced at build time: about a minute the
first time, cached in `build/gen/` afterwards) and Pillow (for the test
screenshots). `build/gen/sound_preview.wav` is the tune followed by every
sound effect, to listen to. Everything else comes from
`tools-local/`, which is not included in this collection:

| `tools-local/` | What | Where to get it |
| --- | --- | --- |
| `sh2/` | GCC for SH-2: `sh2/bin/sh-elf-gcc.exe`, `sh-elf-as`, `sh-elf-ld`, `sh-elf-nm`, `sh-elf-objcopy` (built and tested with GCC 15.2) | build an `sh-elf` GCC yourself, or take the one from a 32X development kit such as [marsdev](https://github.com/andwn/marsdev) |
| `m68k/` | 68000 assembler and linker named `as.exe` and `ld.exe` (GNU binutils), with their DLLs | SGDK releases that ship `as.exe` and `ld.exe` in `bin` ([SGDK](https://github.com/Stephane-D/SGDK)), or any m68k binutils copied under those names |
| `32x-startup.bin` | the 32X start-up block (1,040 bytes) | the installer's *Build source* page copies it out of `roms/justifier_demo.32x`, or out of any 32X ROM image you pick |
| `picodrive/picodrive_justifier_libretro.dll` | emulator core for the tests | built by `tools/emu/build_core.sh <PicoDrive checkout>`; see `emulator-patch/README.md` |

The stock libretro PicoDrive contains a Justifier model but no way to select
it; `tools/emu/picodrive_justifier.patch` adds a `picodrive_input2=justifier`
option fed from the libretro light-gun device. `build_core.sh` rebuilds the
core (MSYS2 MinGW64, needs the network for four small files).

All art and sound are generated by the scripts in `tools/`; there are no
binary assets in the tree.

## How the tracking works

The Justifier holds the Mega Drive's TH line (port 2, pin 7) low while its
lens sees the CRT beam. With TH set as an input that latches the video chip's
HV counter and raises a level-2 interrupt, the 68000 gets the beam position
at that instant: the scanline, and the horizontal position in 2-pixel steps.

Each frame `justifier.s` records the first latch, the last lit scanline and
the pulse count, reads the trigger and START, pulses the gun's reset line and
hands a three-word packet to the SH-2 through the 32X COMM registers.
`lightgun.c` turns the counter into a pixel (removing the jump the counter
makes during horizontal blanking, the gun's fixed delay and the calibration),
throws away single-frame glitches, and smooths the rest: small movements are
averaged heavily, large ones pass almost straight through, and a jump is
accepted once a second reading confirms it. The aim is held for a few frames
through dropouts and then reported lost.

The 68000 raises a command interrupt on the SH-2 when each packet is ready,
so the game always processes exactly one packet per video frame (60 a
second) even though it draws at 30.

For anything built on it:

- The gun needs light wherever the player can aim. This demo trades some of that for its look and offers brighter palettes instead; a game that must track everywhere should keep its playfield light.
- The picture must not flash or dim: the gun needs light every frame.
- NTSC, 320x224. The Mega Drive display stays on (its own layers are blank; the 32X picture covers them).
- Port 2 belongs to the gun; the level-2 (external) interrupt belongs to the driver.

## Layout

```
src/platform/  reusable 32X layer: SH-2 start-up, linker script, video, frame
               pacing, pad, PWM sound mixer (slave SH-2), renderer (polygons,
               run-length and scaled sprites, look-up-table fills), fixed-point
               maths, and md_host.s, the 68000 program
src/lightgun/  the Justifier library: justifier.s/.i (68000 driver) and
               lightgun.c/.h (SH-2: tracking filter, calibration, fire modes)
src/game/      this demo: room and blood (world.c), creatures, particles and
               chunks (actors.c), weapons (weapons.c), scenes and HUD (main.c)
tools/         build.py; gen_assets.py (palette, font, chunk models, sound,
               data block), gen_art.py (room), gen_sprites.py + sdf.py
               (weapons, creatures, muzzle flashes); test_rom.py, emu32x.py
               (libretro harness), emu/ (the PicoDrive patch)
```

`src/lightgun/lightgun.h` lists what a host game must provide and every tuning
constant; `src/lightgun/justifier.i` does the same for the 68000 side. A game
that does not want `md_host.s` needs only to call `jus_init` once, `jus_frame`
once per frame, and point the level-2 vector at `jus_ext_int`.

### How the picture is made

Everything is authored as code and rendered at build time; the 32X only
copies, scales and paints.

- **Room.** `tools/gen_art.py` ray-traces the room with the game's own camera, 32 pixels wider on each side and 16 taller than the screen (the edge look slides the screen over it; 3D objects follow by moving the projection centre, an off-axis view, so nothing has to be redrawn or rotated): cracked and oil-stained concrete, peeling paint, a rusting steel bullet trap, a weeping conduit, stencilled lettering, tube lights and caged lamps with their fall-off, wet patches that mirror the tubes, haze with distance. It is matched to the 256-colour palette with an ordered dither and stored in the cartridge. The camera never moves, so the game keeps a copy in RAM and copies a screenful of it to the screen each frame.
- **Blood and damage.** Stains are polygons painted into that copy through look-up tables that redden what is already there, so cracks and joints still show through wet blood, pooled blood is darker, and bullet holes chip the surface pale. Chunks that come to rest are painted in too. None of it costs anything afterwards and none of it disappears until the scene changes.
- **Weapons.** `tools/gen_sprites.py` models each gun and the arms holding it as signed-distance fields and `tools/sdf.py` ray-marches them with the same camera, from where the shooter's eye is: behind and above the gun, close to it, the barrel running away towards the middle of the screen. One picture per pose (rest, lit by the flash, kicked back, each stage of the reload), stored run-length coded and copied to the screen; the game slides the picture a little with the aim and the recoil.
  - *Hands and sleeves.* Bare hands with separate jointed fingers, knuckles, tendons, thumb and nails: a pistol grip for the trigger hand, a cradling left hand under the shotgun's fore-end and the machine gun's receiver. The forearms wear khaki wool serge tunic sleeves with a doubled cuff band, a brass button, a seam and creases.
  - *Baked lighting.* Every material has a height field (scratches, gouges, rust pitting, the grain of parkerising, wood grain and dings, the twill of the wool, skin) and its slope tilts the normal the light sees: a normal map, baked into the picture. The lights are the room's own, at their real positions: the first pair of ceiling tubes ahead (casting the shadows), the lamp over the firing line, the nearest caged wall lamp, the glow off the range and the floor. Steel gets tight highlights and a mirrored strip of the tubes, worn bright on edges and in scratches; grime and oil collect in the corners.
  - *The belt.* The length of belt hanging from the machine gun is a separate picture drawn row by row with a sideways shift: a pendulum swinging from the feed tray plus a faster ripple, both damped springs pushed by the gun moving with the aim, by each shot and by the steps of the reload.
  - *Muzzle-flash light.* The picture shown on the frame of the shot is rendered again with a warm fireball light at the muzzle, strong at the front of the gun and fading towards the hands and sleeves.
- **Creatures.** The "gorbs" are ray-marched the same way: wet, bulging raw muscle in fat cords with gristle, purple veins and clotted patches, a slit-pupilled eye, stained teeth, horns, trailing tentacles. Seven frames (four in which the bulges swell and sink in turn, a blink, two torn open once wounded), red and gold, at three sizes. The game scales the nearest size to the creature's distance, dims far ones into the haze, and makes each one pulse at random: now and then a spasm of random strength kicks a damped spring that swells the body and lets it sag back (more often and harder once it is wounded), and the bulging frames stall and lurch instead of cycling evenly.
- **Meat bits.** Every hit knocks two or three bits off a creature and a kill throws seven more: particles that bounce off the floor, walls and ceiling, lose speed, and are painted into the room where they stop.
- **Chunks, blood drops, brass.** Real 3D: flat-shaded polygons and particles with gravity and bounces.
- **Sound.** Two-operator FM voices and stepped noise, clipped hard, 8 bits at 11 kHz through the PWM: a different shot for each weapon, every reload step (catch, cases or hulls falling, rounds pushed home, belt rattle, the action slammed shut), a wet hit, a ricochet ping off the gold ones, death squeal and splat, weapon change, dry fire, menu blips, and a looping four-bar tune. The slave SH-2 mixes four effect voices over the tune.

The game writes a few state words per frame to a COMM register, which the
68000 copies to RAM at `$FF0020` for `test_rom.py`.

Profiling: `EXTRA_CFLAGS=-DPROF_NO_ACTORS` (or `_PARTICLES`, `_WEAPON`,
`_WORLD`, `_BAKE`) leaves a stage out; the debug read-out and telemetry item
7 give the frame time and spare time.
