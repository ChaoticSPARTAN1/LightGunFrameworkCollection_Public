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
 *   but the picture must be bright wherever the player may aim.
 *
 * WHAT THE HOST GAME MUST PROVIDE
 *   * md_host.s + justifier.s running on the 68000 (or an equivalent that
 *     fills an LgPacket once per frame).
 *   * One lg_feed() call per packet, in order (60 per second).
 *   * A bright playfield: mid-to-light colours everywhere a shot can land.
 *     Dark art belongs in small HUD elements.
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
    uint8_t  id, no_irq;      /* port 2's peripheral ID (1 or 0 = Justifier, 15 = empty); 1 = pulses arrive without interrupts */
    uint8_t  answers;         /* 1 = the driver's own verdict this frame (ID check or pulses); `present` also stays set once the gun has been seen */
    int16_t  seen_x, seen_y;  /* the last real reading (x, y move on while the aim coasts) */
    uint8_t  trig, trig_new, start, start_new;
    uint16_t trig_hold, start_hold, raw_hv;
    uint16_t raw_span;        /* this frame's pulses<<8 | scanline of the last pulse, as the driver sent it */
    /* settings */
    int16_t  cal_x, cal_y;
    uint8_t  smooth;
    uint8_t  dark_here;       /* set by the game each frame: the picture where the aim now is is too dark for a gun to read. A gun
                                 that goes dark there has not shown that it left the screen. 0 if the game cannot tell. */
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
    int16_t x, y;             /* the turn, pixels: right and down are positive */
    int     px, py, vx, vy;   /* position and speed, 1/256 pixel */
} LgLook;
/* Call once a frame with the aim point (known = 0: straight ahead). */
void lg_look_update(LgLook *look, int known, int x, int y, int max_x, int max_y);
/* Where a turn of `max` pixels should stand for an aim at `at` (the function the view eases towards), 1/256 pixel. */
int  lg_look_target(int at, int size, int from, int full, int max);

#endif
