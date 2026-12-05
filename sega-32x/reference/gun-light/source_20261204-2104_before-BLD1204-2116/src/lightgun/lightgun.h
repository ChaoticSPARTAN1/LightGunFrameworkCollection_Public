/* Light-gun library, 32X (SH-2) side: turns the 68000 driver's raw packets
 * into a steady aim point, trigger events and fire modes.
 *
 * HOW TRACKING WORKS
 *   justifier.s (68000) latches the Mega Drive VDP's HV counter each time the
 *   gun sees the CRT beam and sends, once per frame: the counter at the first
 *   pulse, the scanline of the last pulse, the pulse count and the buttons.
 *   lg_feed converts the counter to a pixel (the horizontal counter counts
 *   2-pixel steps, with a jump in the middle of horizontal blanking), removes
 *   the gun's fixed delay (LG_X_BIAS) and the user's calibration, rejects
 *   one-frame glitches and smooths what is left. No screen flash is needed,
 *   but the picture must be bright wherever the player may aim: either all
 *   of it, or (the gun light, LgLight below) just the patch the gun is over.
 *
 * WHAT THE HOST GAME MUST PROVIDE
 *   * md_host.s + justifier.s running on the 68000 (or an equivalent that
 *     fills an LgPacket once per frame).
 *   * One lg_feed() call per packet, in order (60 per second).
 *   * Light under the gun: a bright playfield (mid-to-light colours
 *     everywhere a shot can land), or a dark one with the gun light: call
 *     lg_light_update() each frame and brighten what it asks for.
 *   * A calibration step once per session: have the player aim at a known
 *     point and call lg_calibrate().
 *
 * READING THE RESULT (per gun, guns[LG_BLUE] / guns[LG_PINK])
 *   valid          1 once the gun has given a position. It stays 1: a gun that
 *                  stops reporting (held still over a dark patch, a dropped
 *                  frame, aimed past an edge) keeps its last aim point, so a
 *                  sight drawn at x, y never blinks out.
 *   x, y           filtered aim point in screen pixels, always inside the picture
 *   raw_x, raw_y   this frame's unfiltered reading (calibration applied)
 *   lost           frames since the gun last saw light (0 = saw it this frame)
 *   edge           LG_EDGE_* bits: the light was lost while the aim was leaving
 *                  the picture that way. x, y slide to that edge and wait there.
 *   present        1 once a Justifier has answered in port 2 or sent light. A gun that has been seen
 *                  stays present: over a dark picture nothing can be asked of it but its ID, and a
 *                  failed ID check must not read as the gun being unplugged (`answers` is the raw verdict).
 *   trig, trig_new, trig_hold     trigger held / pressed this frame / frames held
 *   start, start_new, start_hold  the same for the gun's START button
 *
 * Fire modes (LgFire) are independent of the gun: feed them any "trigger
 * held" flag once per frame.
 */
#ifndef LIGHTGUN_H
#define LIGHTGUN_H
#include <stdint.h>

/* ---- packet status bits (same values as JUS_ST_* in justifier.i) ---- */
#define LG_ST_TRIG_A   0x0001
#define LG_ST_START_A  0x0002
#define LG_ST_TRIG_B   0x0004
#define LG_ST_START_B  0x0008
#define LG_ST_PRESENT  0x0100
#define LG_ST_ID_SHIFT 9        /* four bits: the raw peripheral ID read from port 2 */
#define LG_ST_NO_IRQ   0x2000   /* position read from the latched counter: its interrupt never came */
#define LG_ST_TWO      0x4000
#define LG_ST_PINK     0x8000

/* ---- raster geometry (H40, NTSC) ---- */
#define LG_H_GAP       0xB7   /* the h-counter jumps from 0xB6 to 0xE4 (0xE4 lasts one pixel, the */
#define LG_H_RESUME    0xE5   /* rest two): 0xE5 follows 0xB6 by one count; 420 pixels a line      */
#define LG_H_PER_LINE  420
#define LG_X_BIAS      66     /* pixels the gun's electronics lag the beam; PicoDrive's
                                 model of a Justifier. A real gun differs: calibrate. */
#define LG_Y_BIAS      0      /* scanlines to subtract */
#define LG_Y_CENTRE    1      /* 1: aim at the middle of the lit lines, 0: at the first */
#define LG_SCREEN_W    320
#define LG_SCREEN_H    224
#define LG_MARGIN      56     /* readings this far outside the picture still count: they are clamped to its edge */

/* ---- filter tuning ---- */
#define LG_SMOOTH_LEVELS  3
#define LG_SMOOTH_DEFAULT 1   /* 0 light, 1 medium, 2 heavy */
#define LG_SMOOTH_GAIN    { 10, 6, 3 }  /* sixteenths of the error removed per frame */
#define LG_FAST_PIXELS    10  /* further than this from the filtered point: gain is doubled */
#define LG_SNAP_PIXELS    28  /* further than this: treat as a new aim point ...          */
#define LG_CONFIRM_PIXELS 12  /* ... once two readings in a row agree this closely        */
#define LG_REACQ_FRAMES   4   /* after this many dark frames the next reading is taken as is */

/* ---- leaving the picture ----
   A real gun stops reporting before its aim reaches the edge: half of what it
   sees is then the dark border. So a gun that goes dark close to an edge, or
   on its way to one, is taken to have crossed it. */
#define LG_PARK_FRAMES    3   /* dark frames before the decision is first made ... */
#define LG_COAST_FRAMES   48  /* ... and until when it is made again, as the aim point coasts on */
#define LG_COAST_SPEED    12  /* moving faster than this (1/16 pixel a frame) when the light went: keep going, slowing */
#define LG_PARK_NEAR      20  /* closer to an edge than this: it has left that way */
#define LG_PARK_ZONE      72  /* closer than this and moving outwards: the same */
#define LG_PARK_INSET     10  /* where a parked sight waits: this far inside the edge, clear of a TV's overscan */
#define LG_PARK_SPEED     12  /* "moving": sixteenths of a pixel a frame, smoothed */
#define LG_EDGE_LEFT   1
#define LG_EDGE_RIGHT  2
#define LG_EDGE_TOP    4
#define LG_EDGE_BOTTOM 8

/* ---- edge look ----
   How far a view turns for an aim point: nothing in the middle of the screen,
   then more and more over a wide band, all of it well before the edge (where
   a real gun has already stopped reporting). The turn follows the aim both
   ways, so it eases back by itself when the aim returns to the middle. */
#define LG_LOOK_FROM_X    112 /* pixels from the left or right edge where the turn starts */
#define LG_LOOK_FULL_X    36  /* ... and where it is complete */
#define LG_LOOK_FROM_Y    78
#define LG_LOOK_FULL_Y    28
#define LG_LOOK_STIFF     16  /* 1/N of the distance still to turn is the speed asked for */
#define LG_LOOK_SOFT      4   /* 1/N of the change of speed is made each frame (4 x STIFF: no overshoot) */
#define LG_LOOK_SPEED     560 /* fastest turn, 1/256 pixel a frame */
#define LG_LOOK_JOLT      128 /* most the turn's speed may change in one frame */

/* ---- gun light ----
   A gun reads only where the picture is bright, and lifting a whole dark
   picture until it does washes the game out. The gun light lifts only what
   the gun is looking at:
     patch   a lit disc that follows the aim, like a torch on the gun. The
             gun's view (some 10-25 pixels across) sits inside it, so it reads
             as it would on a picture lit all over. The rest stays as drawn.
     flood   the gun went dark anyway, in the open (a swing faster than the
             picture can follow, light lost for no reason): the whole picture
             is lifted for a moment (and, if that does not find it, shown
             all white for a moment more), the gun is found wherever it is,
             and the patch takes over there as the flood fades. A gun that
             went dark at an edge, or swinging fast enough to be past one by
             now, has left: no flood for that.
     frame   the gun is off the screen (gone). The picture is in its own
             colours with only a bright frame round its edge, which a
             returning gun has to cross (no patch meanwhile). A trigger pull
             is a shot off the screen; the third in a row with still no sign
             of the gun floods again, in case it is on the screen after all.
   The patch is drawn on every other scanline, so the picture shows through
   it and the target under the sight can still be seen: the gun pulses once
   for each lit line it sees, and half the lines are nearly as good as all
   of them (the sight is a pixel or two less exact; a gun with a very tall
   view would lose more, and gets the patch solid).
   It is made as wide as the gun's view needs: the view's height is the
   number of scanlines the gun pulses on over a fully lit picture (a flood,
   or the calibration screen: lg_light_measure). If the flood still keeps
   finding the gun inside its own patch, the patch does not light this gun
   enough: first it is drawn solid, on every line, and if that is not enough
   either the light gives up (failed) and the picture stays lifted, with the
   patch on top of it, which is at least what a game without the gun light
   has to do all the time.
   (The numbers that tools/sim_light.py tunes can be set from the compiler's command line.) */
#ifndef LG_LIGHT_CORE
#define LG_LIGHT_CORE      44  /* radius of the fully lit middle of the patch, pixels */
#endif
#ifndef LG_LIGHT_RIM
#define LG_LIGHT_RIM       5   /* width of each of the two softer rings round it */
#endif
#define LG_LIGHT_MARGIN    20  /* the middle is at least this much wider than the gun's view, all round ... */
#define LG_LIGHT_CORE_MAX  72  /* ... up to this radius */
#ifndef LG_LIGHT_LEAD
#define LG_LIGHT_LEAD      10  /* the patch is drawn ahead of a moving aim by speed x LEAD/2 frames: the picture is 3-4 frames late, the filtered aim a little more */
#endif
#ifndef LG_LIGHT_LEAD_MAX
#define LG_LIGHT_LEAD_MAX  44  /* ... at most this far, pixels */
#endif
#ifndef LG_LIGHT_AHEAD
#define LG_LIGHT_AHEAD     4   /* in a swing too fast for the sight (LgGun.pending) the patch goes this many frames ahead of the last reading */
#endif
#define LG_LIGHT_SWING     48  /* the fastest swing believed, pixels a frame */
#define LG_LIGHT_PAST      8   /* a gun that went dark is taken to have left if it would be this far past an edge by the time of the flood */
#ifndef LG_LIGHT_REACH
#define LG_LIGHT_REACH     2   /* a moving aim gets a wider patch: pixels of radius per pixel-a-frame of speed ... */
#endif
#ifndef LG_LIGHT_REACH_MAX
#define LG_LIGHT_REACH_MAX 20  /* ... at most this much */
#endif
#ifndef LG_LIGHT_SEARCH
#define LG_LIGHT_SEARCH    5   /* dark frames before the flood */
#endif
#ifndef LG_LIGHT_FLOOD
#define LG_LIGHT_FLOOD     16  /* frames of flood (the second half all white) before the gun is taken to be off the screen:
                                  a flood is on the screen 3-6 frames after it is asked for */
#endif
#define LG_LIGHT_LEVEL     4   /* how far the flood lifts the picture (the host's scale; 0 = as drawn). LEVEL + 1 = all white */
#define LG_LIGHT_FADE      2   /* frames per level as the flood dies away */
#ifndef LG_LIGHT_HOLD
#define LG_LIGHT_HOLD      16  /* frames after the light goes in which the gun may only have outrun its patch:
                                  the flood has not yet had its say (LgLight.hold, LG_DARK_WAIT) */
#endif
#define LG_LIGHT_TALL      52  /* a view of this many scanlines or more gets a solid patch (see lg_light_measure) */
#define LG_LIGHT_PULLS     3   /* pulls in a row with the gun gone before the picture is flooded to look for it again */
#define LG_LIGHT_WEAK      3   /* found by the flood well inside its own patch this many times ... */
#define LG_LIGHT_WEAK_GAP  300 /* ... each within this many frames of the one before: the patch is not enough */
#define LG_LIGHT_SURE      3   /* a search has been on the screen this many frames before a find there counts against the patch */
#ifndef LG_LIGHT_FRESH
#define LG_LIGHT_FRESH     12  /* a gun picked up again and lost within this many readings is searched for, whatever way it seemed to go */
#endif
/* The patch comes in LG_LIGHT_STEPS strengths. The last is the one proven on a
   console (a wide, bright disc); the first is as small and faint as a gun can
   be hoped to read, and is where the game starts. A gun that goes dark under
   its patch while it is not moving is given the next strength there and then,
   and keeps it if that brings it back: so the patch ends no stronger than the
   gun needs, without the whole picture being lit to find that out. */
#define LG_LIGHT_STEPS     4   /* faint, medium, strong (all three small), and strong and wide: the proven one */
#ifndef LG_LIGHT_START
#define LG_LIGHT_START     0   /* the strength the game starts on */
#endif
#define LG_LIGHT_STILL     3   /* pixels a frame: a gun slower than this when its light went did not outrun the patch */
#ifndef LG_LIGHT_MARGIN0
#define LG_LIGHT_MARGIN0   12  /* the two fainter strengths: how much wider than the gun's view the middle is ... */
#define LG_LIGHT_MARGIN1   16
#define LG_LIGHT_LEAST0    16  /* ... and its least radius */
#define LG_LIGHT_LEAST1    20
#endif
#define LG_LIGHT_RIM_FAINT 3   /* width of each of their two rings (the strongest has LG_LIGHT_RIM) */
#define LG_LIGHT_THIN      20  /* readings on a third of the scanlines the gun's view should give, more than full ones by
                                  this many: the patch is lighting only scraps of the picture, and the sight cannot be trusted */
#ifndef LG_LIGHT_TRY
#define LG_LIGHT_TRY       3   /* extra frames a stronger patch is given to reach the screen and be read, on top of LG_LIGHT_SEARCH */
#endif
#define LG_LIGHT_STAY      3   /* the level the whole picture is left at when no patch is enough for the gun */
#define LG_LIGHT_BAND      16  /* the frame: this wide, in from the picture's edge. A television hides up to ten of them */

/* LgGun.dark_here */
#define LG_DARK_NO     0
#define LG_DARK_HERE   1      /* the picture under the aim cannot be read: light going out there proves nothing */
#define LG_DARK_WAIT   2      /* the same for now, but a verdict is coming (the gun light's flood): if the gun
                                 still has not read when this clears, it left the way it was heading */

/* ---- fire modes ---- */
enum { LG_FIRE_SINGLE, LG_FIRE_AUTO, LG_FIRE_HYBRID, LG_FIRE_MODES };
#define LG_HYBRID_DELAY   20  /* frames a pull must be held before semi+auto goes automatic */

enum { LG_BLUE, LG_PINK, LG_GUNS };

typedef struct {
    uint16_t hv;      /* scanline<<8 | h-counter at the first pulse */
    uint16_t span;    /* pulses<<8 | scanline of the last pulse */
    uint16_t stat;    /* LG_ST_* */
} LgPacket;

typedef struct {
    /* results */
    int16_t  x, y, raw_x, raw_y;
    uint8_t  valid, lost, pulses, present;
    uint8_t  edge;            /* LG_EDGE_*: parked at an edge of the picture */
    uint8_t  leaving;         /* LG_EDGE_*: looked to be leaving that way when the light went, verdict postponed (LG_DARK_WAIT).
                                 Treat as edge for firing: a pull now is most likely the shot off the screen */
    uint8_t  id, no_irq;      /* port 2's peripheral ID (1 or 0 = Justifier, 15 = empty); 1 = pulses arrive without interrupts */
    uint8_t  answers;         /* 1 = the driver's own verdict this frame (ID check or pulses); `present` also stays set once the gun has been seen */
    int16_t  seen_x, seen_y;  /* the last real reading (x, y move on while the aim coasts) */
    uint8_t  trig, trig_new, start, start_new;
    uint16_t trig_hold, start_hold, raw_hv;
    uint16_t raw_span;        /* this frame's pulses<<8 | scanline of the last pulse, as the driver sent it */
    /* settings */
    int16_t  cal_x, cal_y;
    uint8_t  smooth;
    uint8_t  dark_here;       /* set by the game each frame, LG_DARK_*: the picture where the aim now is is too dark for a gun to
                                 read. A gun that goes dark there has not shown that it left the screen. 0 if the game cannot tell. */
    /* filter state */
    uint8_t  pending;
    int16_t  pend_x, pend_y;
    int      fx, fy;          /* filtered position, 1/16 pixel */
    int      vx, vy;          /* its smoothed movement, 1/16 pixel a frame */
} LgGun;

typedef struct {
    uint8_t  mode;    /* LG_FIRE_* */
    uint8_t  fire;    /* 1 on each frame a shot is released */
    uint8_t  wait;    /* frames until the next automatic shot */
    uint8_t  was_held;
    uint16_t hold;    /* frames the trigger has been held */
} LgFire;

void lg_init(LgGun guns[LG_GUNS]);
void lg_feed(LgGun guns[LG_GUNS], const LgPacket *packet);
/* The player is aiming at (target_x, target_y): store the correction.
   Returns 0 (and changes nothing) if the gun cannot see the screen. */
int  lg_calibrate(LgGun *gun, int target_x, int target_y);
void lg_calibrate_clear(LgGun *gun);
/* Convert a raw HV word to a pixel. Returns 0 if it is not on the screen. */
int  lg_hv_to_pixel(unsigned hv, unsigned span, int cal_x, int cal_y, int *x, int *y);

void lg_fire_update(LgFire *fire, int trigger_held, int auto_period);

typedef struct {
    /* what to light in the frame about to be drawn */
    int16_t  x, y;            /* middle of the patch */
    int16_t  radius;          /* of its fully lit middle; the rings lie outside it */
    uint8_t  patch;           /* 1: draw the patch */
    uint8_t  flood;           /* 0 to LG_LIGHT_LEVEL: lift the whole picture this far. LG_LIGHT_LEVEL + 1: all white */
    uint8_t  frame;           /* 1: light the frame round the picture */
    uint8_t  gone;            /* 1: the gun is taken to be off the screen: a pull now is a shot off the screen */
    uint8_t  hold;            /* 1: just gone dark, perhaps only out of its patch: set the gun's dark_here to LG_DARK_WAIT */
    uint8_t  solid;           /* 0: draw the patch on every other scanline; 1: on all of them (the gun needed more) */
    uint8_t  failed;          /* 1: the patch does not light this gun enough; the picture stays lifted (flood) as well */
    uint8_t  lines;           /* how tall the gun's view is, scanlines (0: not yet measured) */
    /* state */
    uint8_t  weak, fade, pulls;
    uint8_t  look;              /* the next loss is searched for in full: do not take the gun to have left by an edge */
    uint8_t  step;            /* strength of the patch, 0 to LG_LIGHT_STEPS - 1: the host draws it with that step's tables */
    uint8_t  wide;            /* 1: the rings are LG_LIGHT_RIM wide; 0: LG_LIGHT_RIM_FAINT */
    uint8_t  raised;          /* set when the game raised `step` for the gun; the host may clear it once it has said so */
    uint8_t  trial, base;     /* a stronger step is being tried; the step to go back to if it does not bring the gun back */
    uint8_t  grace;           /* frames left before a trial's dark frames start to count */
    uint8_t  thin;            /* see LG_LIGHT_THIN */
    uint16_t ticks;
    int16_t  raw_x, raw_y, swing_x, swing_y;    /* the last raw reading, and how far it was from the one before */
    uint16_t dark;            /* frames since the gun last read */
    uint16_t weak_age;        /* frames since the flood last found it inside the patch */
    int16_t  left_x, left_y, left_r;   /* the patch as it was when the light went */
} LgLight;
void lg_light_init(LgLight *light);                       /* once, and to try the patch again after it failed */
void lg_light_step(LgLight *light, int step);             /* the player chose a strength: a fresh start on it */
void lg_light_rest(LgLight *light);                       /* each frame the light is not in use (another scene, no gun) */
void lg_light_update(LgLight *light, const LgGun *gun);   /* each frame it is, after lg_feed */
void lg_light_measure(LgLight *light, const LgGun *gun);  /* each frame the gun is aimed at a picture that is bright all
                                                             over (the calibration screen): how tall is its view? */
void lg_light_search(LgLight *light);                     /* the trigger was pulled (lg_light_update sees that itself, from
                                                             gun->trig_new: this is for a frame in which it is not called) */

typedef struct {
    int16_t x, y;             /* the turn, pixels: right and down are positive */
    int     px, py, vx, vy;   /* position and speed, 1/256 pixel */
} LgLook;
/* Call once a frame with the aim point (known = 0: straight ahead). */
void lg_look_update(LgLook *look, int known, int x, int y, int max_x, int max_y);
/* Where a turn of `max` pixels should stand for an aim at `at` (the function the view eases towards), 1/256 pixel. */
int  lg_look_target(int at, int size, int from, int full, int max);

#endif
