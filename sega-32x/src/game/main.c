/* Light-gun shooting range for the 32X: scenes, input and HUD.
 *
 * One game tick runs per 68000 packet (60 a second) however long a frame
 * takes to draw, so tracking, trigger timing and game speed never depend on
 * the frame rate.
 */
#define ASSETS_PALETTE
#define ASSETS_LUTS
#include "game.h"
#include "mars.h"

#ifndef FRAME_TICKS
#define FRAME_TICKS   2         /* show every frame for two vblanks: steady 30 fps */
#endif
#define CAL_X         160       /* where the calibration mark is */
#define CAL_Y         112
#define START_HOLD    45        /* ticks the gun's START must be held to change scene */
#define C_HOLD        40        /* ticks pad C must be held to toggle the read-out */

unsigned game_ticks;

static LgGun guns[LG_GUNS];
static LgFire fire[LG_GUNS];
static HostPacket packet;
static int scene, debug, two_guns, banner, calibrated;
static int music = 1;
/* Light for the gun. A real Justifier reads only where the picture is
   bright. The room is therefore drawn bright (tools/gen_art.py: a pair of
   tubes on every beam, pale concrete; brighter in every part than the lifted
   picture that tracked best on a console), and that is all the light there
   is: the picture is shown as drawn, nothing is added to it and nothing is
   laid over it, in play or out of it. Only the room was relit. Creatures,
   blood and weapons are as they were, and a gun aimed at the dark middle of
   something large has its sight held (dark_under, below).
   Two older ways are kept for a gun that needs more than the room gives.
   They are chosen by hand, with pad DOWN on the calibration screen, and are
   what tracked on a console before the room was relit:
     the gun light, strengths 1 to 4    a lit patch under the gun's aim
         (lightgun.h, LgLight), with a lit frame for a gun off the screen
     a level by hand, 1 to 4            the whole picture lifted, steady
   Whichever is chosen, the game never changes it. A gun that gives no reading
   is nearly always a gun aimed off the screen (that is how the weapon is
   changed), and the game cannot tell that from a gun that needs more light:
   on a console, taking it for the second kept making the light stronger and
   flashing the picture for no reason. What the gun can read is found on the
   calibration screen instead (the tests below), and that screen is one move
   away at any time: gun START held and a pull of the trigger, or pad Y. */
#ifndef GUN_LIGHT
#define GUN_LIGHT      0        /* 1: a build that starts on the gun light */
#endif
#define CAL_LEVEL      2        /* the calibration screen's own level when the gun light is chosen: as it was proven with it */
#define NOTE_TICKS     150      /* how long a line saying what was chosen stays up */
#define DARK_LEVEL     74       /* of 248: a patch of picture dimmer than this (30%) is taken to be too dark for a gun */
#define FIRE_HOLD      20       /* ticks after the light is lost that the aim still counts as fresh (telemetry) */
#define NO_LIGHT_TICKS 60       /* dark this long: say so on the screen */
#define FACTS_TICKS    150      /* dark this long: add the raw gun facts, so a photograph of the screen shows what the gun is sending */
#ifndef IDLE_SHIFT
#define IDLE_SHIFT     8        /* telemetry: spare time in units of 2^IDLE_SHIFT loops, up to 255 (profiling builds raise it) */
#endif
#ifndef BUILD_STAMP
#define BUILD_STAMP "LOCAL"     /* tools/build.py passes the date and time: the screen says which build is running */
#endif
static int gun_light = GUN_LIGHT;       /* a lit patch under the aim: off unless chosen by hand */
static int bright;                      /* the whole picture's palette level: 0, as drawn, unless raised by hand */
static int bright_note;                 /* ticks left of a line on the screen saying what is chosen ... */
static int note_kind;                   /* ... and which */
enum { NOTE_ROOM, NOTE_ROOM_DIM, NOTE_LIGHT_ON, NOTE_LEVEL };
enum { ROOM_NO_TEST, ROOM_ALL, ROOM_MOST, ROOM_NONE };
static uint8_t room_read;               /* what the calibration screen's test of the room's own light found: ROOM_* */
static uint8_t room_seen;               /* (during the test: bit 0 the usual field was read, bit 1 the dim one) */
static LgLight lights[LG_GUNS];
static uint8_t light_on[LG_GUNS];       /* this gun's light is in use this tick */
static int spent[LG_GUNS];      /* this pull has had its weapon change: nothing more until it is released */
static int pad_x = 160, pad_y = 112, pad_aim, pad_hold;
static uint16_t pad_last;
static int aim_x[LG_GUNS], aim_y[LG_GUNS], aim_ok[LG_GUNS];
static int frame_ticks;
static int c_hold, c_used;
/* What the gun sent over the last second (60 packets), for the read-outs. */
static struct { int frames, seen, pulses, most, no_irq; } tally, second;

/* Edge look: the view turns a little towards wherever the aim is, away from
   the middle of the screen, and comes back with it (lg_look_update). */
static LgLook look;

static void look_reset(void)
{
    LgLook cleared = { 0 };
    look = cleared;
    world_look(0, 0);
}

static const char *const scene_names[SCENES] = { "CALIBRATION", "FREE AIM", "TARGET RANGE" };
static const char *const mode_names[LG_FIRE_MODES] = { "SINGLE", "FULL AUTO", "SEMI+AUTO" };

/* The tests that follow the calibration shot, in the box the cross was in.
   With the room's own light (the default): for LIGHT_TEST_TICKS each, the
   box is a flat field as bright as the room mostly is, then one as dim as
   its dimmest stretch. Which of them the gun read is only told (on the
   screen, and in the read-out): nothing is changed on the strength of it.
   With the gun light chosen: a field as dim as each strength of the patch
   can be, on every other line, faintest first. The first the gun reads as
   well as it read white is the strength the game is played at: nothing in
   play changes it but the player. */
#define LIGHT_TEST_TICKS 10
#define CAL_WAIT 30                 /* ticks after a recalibration is asked for before a pull counts as its shot */
static int light_test;              /* 0 off, else ticks into it, from 1 */
static uint8_t light_test_good;
static int resume = -1;             /* the scene to go back to after a recalibration (-1: none) */
static int cal_wait;
static Stats resume_stats;

static void set_scene(int next)
{
    light_test = 0;
    resume = -1;
    cal_wait = 0;
    scene = next % SCENES;
    banner = 120;
    look_reset();
    decals_clear();
    actors_reset(scene);
    stats.score = stats.shots = stats.hits = stats.kills = 0;
    snd_play(SFX_BLIP);
}

/* To the calibration screen and, after the shot, back to where the player
   was, with the score as it stood. */
static void recalibrate(void)
{
    int from = scene;
    Stats kept = stats;
    if (scene == SCENE_CALIBRATE) return;
    set_scene(SCENE_CALIBRATE);
    resume = from;
    resume_stats = kept;
    cal_wait = CAL_WAIT;
}

static void next_mode(void)
{
    fire[0].mode = fire[1].mode = (uint8_t)((fire[0].mode + 1) % LG_FIRE_MODES);
    snd_play(SFX_BLIP);
}

/* The 68000 mirrors what is written here into its RAM, where an emulator
   test harness (tools/test_rom.py) can read it. 12 bits a word, one a frame.
   Items 8 and 9 (where a live creature is on the screen, so the tests can
   shoot it) go out every other frame; the rest take turns in between. */
/* The palette level the picture should be shown at now: its own (0) unless
   the player raised it. With the gun light the game is at its own level too;
   the calibration screen, which has no patch, is then shown at the level it
   was proven with on a console. */
static int level_now(void)
{
    if (!gun_light) return bright;
    if (scene == SCENE_CALIBRATE) return light_test ? 0 : CAL_LEVEL;       /* (the test is of the game's own level) */
    return 0;
}

static void lights_init(void)
{
    lg_light_init(&lights[0]);
    lg_light_init(&lights[1]);
}

/* The player chose the gun light, or a strength of it: a fresh start on that
   strength (what was measured of each gun's view still holds). */
static void lights_step(int step)
{
    lg_light_step(&lights[0], step);
    lg_light_step(&lights[1], step);
}

static void telemetry(void)
{
    static unsigned count;
    static int probe_x, probe_y, probe_kind;
    unsigned step = count++ & 15, item, value;
    if (!(step & 1)) {
        if (!(step & 2)) probe_kind = actors_probe(&probe_x, &probe_y);
        /* 12 and 14 of every 16: the gun's state instead of the creature */
        item = step == 12 ? 10 : step == 14 ? 11 : 8 + ((step >> 1) & 1);
        value = item == 8 ? (unsigned)(probe_x + 64) : item == 9 ? (unsigned)(probe_y + 64) | (unsigned)probe_kind << 10
              : item == 10 ? (unsigned)guns[0].lost | (unsigned)guns[0].edge << 8
              : (unsigned)level_now() | (unsigned)guns[0].no_irq << 3 | (unsigned)(room_read == ROOM_ALL || room_read == ROOM_MOST) << 4 | (unsigned)gun_light << 5
                | (unsigned)(room_read == ROOM_MOST || room_read == ROOM_NONE) << 6 | (unsigned)lights[0].patch << 7 | (unsigned)(resume >= 0) << 8
                | (unsigned)lights[0].gone << 9 | (unsigned)lights[0].step << 10;
    } else {
        item = step >> 1;
        switch (item) {
        case 0: value = (unsigned)stats.score / 10; break;
        case 1: value = (unsigned)stats.shots; break;
        case 2: value = (unsigned)stats.hits; break;
        case 3: value = (unsigned)scene | fire[0].mode << 2 | (unsigned)weapon_current << 4 | (unsigned)aim_ok[0] << 6
                      | (unsigned)debug << 7 | (unsigned)(weapon_reload != 0) << 8 | (unsigned)calibrated << 9 | (unsigned)two_guns << 10 | (unsigned)(aim_ok[0] && (pad_aim || guns[0].lost <= FIRE_HOLD)) << 11; break;
        /* the view's turn rides in the spare bits: x + 31 split over items 4 and 5, y + 16 in item 6 */
        case 4: value = ((unsigned)(aim_x[0] + 64) & 511) | ((unsigned)(look_x + 31) & 7) << 9; break;
        case 5: value = ((unsigned)(aim_y[0] + 64) & 511) | ((unsigned)(look_x + 31) >> 3) << 9; break;
        case 6: value = (unsigned)weapon_ammo | (unsigned)(look_y + 16) << 6; break;
        default: value = ((unsigned)frame_ticks & 7) | (unsigned)guns[LG_BLUE].present << 3 | (vid_idle >> IDLE_SHIFT > 255 ? 255 : vid_idle >> IDLE_SHIFT) << 4; break;
        }
    }
    MARS_COMM[7] = (uint16_t)(item << 12 | (value & 0xfff));
    /* every frame, beside the pink-gun switch: the view's turn (the tests watch it move) */
    MARS_COMM[6] = (uint16_t)((unsigned)two_guns | (unsigned)(look_x + 31) << 2 | (unsigned)(look_y + 16) << 8);
}

/* Is the picture round (x, y) too dark for a gun to read? Sixteen points of
   the last finished frame, clear of the sight's own bars, through the palette
   in use. Only a guess at what a real photodiode needs: it is used to hold
   back a conclusion (lightgun.h, dark_here), never to make one. */
static int dark_under(int x, int y)
{
    static const int8_t at[4] = { -18, -6, 6, 18 };
    const uint16_t *palette = asset_palette[level_now()];
    int i, j, sum = 0;
    for (j = 0; j < 4; j++)
        for (i = 0; i < 4; i++) {
            int px = x + at[i], py = y + at[j];
            unsigned c;
            if (px < 0) px = 0;
            if (px > SCREEN_W - 1) px = SCREEN_W - 1;
            if (py < 0) py = 0;
            if (py > SCREEN_H - 1) py = SCREEN_H - 1;
            c = palette[vid_origin[py * SCREEN_W + px]];
            sum += 2 * (int)(c & 31) + 5 * (int)(c >> 5 & 31) + (int)(c >> 10 & 31);   /* red, green, blue: 0-248 */
        }
    return sum < DARK_LEVEL * 16;
}

static void tick(void)
{
    LgPacket raw = { packet.gun_hv, packet.gun_span, packet.gun_stat };
    unsigned pad = packet.pad, pressed = pad & ~pad_last;
    int g, shoot = 0, shooter = 0;

    game_ticks++;
    pad_last = (uint16_t)pad;
    for (g = 0; g < LG_GUNS; g++) {
        /* with its light on, the picture under a gun is never too dark; it can only have outrun the patch */
        if (light_on[g]) guns[g].dark_here = (uint8_t)(lights[g].hold ? LG_DARK_WAIT : LG_DARK_NO);
        else guns[g].dark_here = (uint8_t)(guns[g].valid && guns[g].lost && dark_under(guns[g].x, guns[g].y) ? LG_DARK_HERE : LG_DARK_NO);
    }
    lg_feed(guns, &raw);
    for (g = 0; g < LG_GUNS; g++) {
        int tracked = g == (raw.stat & LG_ST_PINK ? LG_PINK : LG_BLUE);    /* with two guns, each is read every other tick */
        /* The blue gun's light is on unless the pad has the aim and no gun has
           ever shown itself: a gun that has not been seen yet (only light
           proves one) must be looked for too, and a touch of the pad must not
           leave a gun in the dark. The pink gun's whenever it is in use. */
        light_on[g] = (uint8_t)(gun_light && scene != SCENE_CALIBRATE && (g == LG_BLUE ? guns[g].present || !pad_aim : two_guns));
        if (scene == SCENE_CALIBRATE && tracked) lg_light_measure(&lights[g], &guns[g]);   /* over the white box: how tall its view is */
        if (!light_on[g]) lg_light_rest(&lights[g]);
        else if (tracked) lg_light_update(&lights[g], &guns[g]);
    }
    if (!(raw.stat & LG_ST_PINK)) {
        int pulses = raw.span >> 8;
        if (pulses) tally.seen++;
        tally.pulses += pulses;
        if (pulses > tally.most) tally.most = pulses;
        if (raw.stat & LG_ST_NO_IRQ) tally.no_irq++;
    }
    if (++tally.frames == 60) { second = tally; tally.frames = tally.seen = tally.pulses = tally.most = tally.no_irq = 0; }

    /* Control pad: a stand-in aim point when no gun is tracking. */
    if (pad & (PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT)) {
        int step = pad_hold > 20 ? 4 : 2;
        if (scene != SCENE_CALIBRATE) {
            if (pad & PAD_LEFT) pad_x -= step;
            if (pad & PAD_RIGHT) pad_x += step;
            if (pad & PAD_UP) pad_y -= step;
            if (pad & PAD_DOWN) pad_y += step;
            pad_aim = 1;
        }
        pad_hold++;
    } else pad_hold = 0;
    if (pad_x < 0) pad_x = 0;
    if (pad_x > SCREEN_W - 1) pad_x = SCREEN_W - 1;
    if (pad_y < 0) pad_y = 0;
    if (pad_y > SCREEN_H - 1) pad_y = SCREEN_H - 1;
    if (!guns[LG_BLUE].lost) pad_aim = 0;       /* the gun is seeing the screen: it has the aim */
    for (g = 0; g < LG_GUNS; g++) {
        aim_ok[g] = guns[g].valid;         /* stays set once the gun has been seen: the sight never blinks out */
        aim_x[g] = guns[g].x;
        aim_y[g] = guns[g].y;
    }
    if (pad_aim) { aim_ok[0] = 1; aim_x[0] = pad_x; aim_y[0] = pad_y; }

    /* Pad buttons. */
    if (pressed & PAD_START) set_scene(scene + 1);
    if (pressed & PAD_B && scene != SCENE_CALIBRATE) weapon_select(weapon_current + 1);
    if (pad & PAD_C) {
        if (++c_hold == C_HOLD) { debug ^= 1; c_used = 1; snd_play(SFX_BLIP); }
    } else {
        if (c_hold && !c_used) next_mode();
        c_hold = c_used = 0;
    }
    if (pressed & PAD_X) debug ^= 1;
    if (pressed & PAD_Y) { recalibrate(); cal_wait = 0; }
    if (pressed & PAD_Z) { two_guns ^= 1; host_config((unsigned)two_guns); snd_play(SFX_BLIP); }
    if (scene == SCENE_CALIBRATE && pressed & PAD_DOWN) {
        /* the setting, in full: the room's own light and nothing else; then, for a gun that needs more, the gun
           light at each of its strengths and the whole picture lifted to levels 1 to 4; and round again */
        light_test = 0;
        if (gun_light && lights[LG_BLUE].step < LG_LIGHT_STEPS - 1) lights_step(lights[LG_BLUE].step + 1);
        else if (gun_light) { gun_light = 0; bright = 1; }
        else if (!bright) { gun_light = 1; lights_step(0); }
        else if (bright < BRIGHT_LEVELS - 1) bright++;
        else bright = 0;
        bright_note = 0;
        snd_play(SFX_BLIP);
    } else if (pressed & PAD_MODE || (scene != SCENE_CALIBRATE && !pad_aim && pressed & PAD_A)) {
        /* anywhere: says what is chosen. With the gun light or a lifted picture chosen (on the calibration
           screen) it also steps to its next strength or level; with the room's own light there is nothing to step. */
        if (gun_light) { lights_step((lights[LG_BLUE].step + 1) % LG_LIGHT_STEPS); note_kind = NOTE_LIGHT_ON; }
        else if (bright) { bright = bright % (BRIGHT_LEVELS - 1) + 1; note_kind = NOTE_LEVEL; }
        else note_kind = NOTE_ROOM;
        bright_note = NOTE_TICKS;
        snd_play(SFX_BLIP);
    }
    if (bright_note) bright_note--;

    /* The gun's own START: tap for the next fire mode, hold for the next
       scene, and held with a pull of the trigger to calibrate again. */
    for (g = 0; g < LG_GUNS; g++) {
        static uint16_t held[LG_GUNS];
        static uint8_t used[LG_GUNS];          /* this press has done its work: nothing more until it is let go */
        if (!guns[g].start) {
            if (held[g] && held[g] < START_HOLD && !used[g]) next_mode();
            used[g] = 0;
        } else if (guns[g].trig_new && scene != SCENE_CALIBRATE) {
            recalibrate();
            used[g] = 1;
        } else if (guns[g].start_hold == START_HOLD && !used[g]) {
            set_scene(scene + 1);
            used[g] = 1;
        }
        held[g] = guns[g].start_hold;
    }

    if (scene == SCENE_CALIBRATE) {
        if (pressed & PAD_LEFT && guns[0].smooth) guns[0].smooth = guns[1].smooth = (uint8_t)(guns[0].smooth - 1);
        if (pressed & PAD_RIGHT && guns[0].smooth < LG_SMOOTH_LEVELS - 1) guns[0].smooth = guns[1].smooth = (uint8_t)(guns[0].smooth + 1);
        if (pressed & PAD_UP) { two_guns ^= 1; host_config((unsigned)two_guns); snd_play(SFX_BLIP); }
        if (pressed & PAD_A) { music ^= 1; snd_music(music); snd_play(SFX_BLIP); }
        if (pressed & PAD_B) { lg_calibrate_clear(&guns[0]); lg_calibrate_clear(&guns[1]); calibrated = 0; snd_play(SFX_CLICK); }
        if (cal_wait) cal_wait--;       /* (the pull that asked for this screen is not the shot at the cross) */
        for (g = 0; g < LG_GUNS; g++)
            if (guns[g].trig_new && !cal_wait && !guns[g].start) {
                if (lg_calibrate(&guns[g], CAL_X, CAL_Y)) {
                    calibrated = 1;
                    snd_play(SFX_CHIME);
                    if (g == 0) {
                        banner = -50;
                        if (!two_guns && (gun_light ? lights[LG_BLUE].lines < LG_LIGHT_TALL : !bright)) { light_test = 1; light_test_good = 0; room_seen = 0; }
                    }
                }
                else snd_play(SFX_CLICK);
            }
        if (light_test) {
            /* each field is on the screen two to four ticks after it is asked for: only the later readings count */
            int s = (light_test - 1) / LIGHT_TEST_TICKS, t = (light_test - 1) % LIGHT_TEST_TICKS;
            const LgGun *b = &guns[LG_BLUE];
            if (t >= LIGHT_TEST_TICKS - 5 && b->valid && !b->lost && b->pulses * 3 >= lights[LG_BLUE].lines / 2) light_test_good++;
            if (t < LIGHT_TEST_TICKS - 1) light_test++;
            else if (!gun_light) {
                /* the room's own light: its usual level, then its dimmest. The answer is only told. */
                if (light_test_good >= 4) room_seen |= (uint8_t)(1 << s);
                if (s == 0) { light_test++; light_test_good = 0; }
                else {
                    room_read = (uint8_t)(room_seen == 3 ? ROOM_ALL : room_seen ? ROOM_MOST : ROOM_NONE);
                    light_test = 0;
                    if (room_read != ROOM_ALL) { note_kind = NOTE_ROOM_DIM; bright_note = 2 * NOTE_TICKS - banner; }
                }
            }
            else if (light_test_good >= 4 || s == LG_LIGHT_STEPS - 2) {
                /* read: this strength. Not even the strong one: the strong and wide one, as proven on a console. */
                lights_step(light_test_good >= 4 ? s : LG_LIGHT_STEPS - 1);
                light_test = 0;
                note_kind = NOTE_LIGHT_ON;                  /* and the game says which, as it starts */
                bright_note = NOTE_TICKS - banner;
            } else { light_test++; light_test_good = 0; }
        }
        if (banner < 0 && ++banner == 0) {                  /* a moment to see the result */
            if (resume >= 0) {
                int to = resume;
                Stats kept = resume_stats;
                set_scene(to);
                stats = kept;
            } else set_scene(SCENE_FREE);
        }
        world_tick();
        return;
    }
    if (banner > 0) banner--;

    /* Triggers -> fire modes -> the weapon. */
    for (g = 0; g < LG_GUNS; g++) {
        int held;
        /* The sight is where the shot goes. A gun that reports nothing (held
           still, over a dark part of the picture, a dropped frame) keeps its
           aim point, the sight stays drawn there, and a pull fires there.
           Only a gun taken to have left by an edge of the picture, or one
           never seen at all, cannot fire: that pull is the shot off the
           screen, which changes weapon. */
        int can_fire = aim_ok[g] && ((g == 0 && pad_aim) || (!guns[g].edge && !guns[g].leaving && !(light_on[g] && lights[g].gone)));
        if (!guns[g].trig) spent[g] = 0;
        if (guns[g].trig_new && !can_fire) {
            spent[g] = 1;
            weapon_select(weapon_current + 1);
        }
        /* The fire mode sees the trigger itself, so light that flickers under a
           held trigger is not a new pull; a shot due while the gun cannot
           place it is simply not fired. */
        held = (guns[g].trig && !spent[g]) || (g == 0 && pad_aim && (pad & PAD_A));
        lg_fire_update(&fire[g], held, weapon_defs[weapon_current].period);
        if (fire[g].fire && can_fire && !shoot) { shoot = 1; shooter = g; }
    }
    lg_look_update(&look, aim_ok[0], aim_x[0], aim_y[0], LOOK_MAX_X, LOOK_MAX_Y);
    world_look(look.x, look.y);
    weapon_tick(shoot, aim_ok[shooter], aim_x[shooter], aim_y[shooter]);
    actors_tick(aim_x[0], aim_y[0]);
    world_tick();
}

/* ---------------------------------------------------------------------- HUD */
/* Each weapon has its own sight. Whatever the shape, the middle stays a
   bright block and the dark edging is thin: the gun can only be tracked
   where the picture under it is light. */
static void bar(int x, int y, int w, int h, int colour)      /* a bright bar with a dark edge */
{
    r_rect(x - 1, y - 1, w + 2, h + 2, C_INK);
    r_rect(x, y, w, h, colour);
}

static void reticle_plain(int x, int y, int colour)          /* calibration and anything unarmed */
{
    bar(x - 8, y, 4, 1, colour); bar(x + 5, y, 4, 1, colour);
    bar(x, y - 8, 1, 4, colour); bar(x, y + 5, 1, 4, colour);
    r_rect(x - 1, y - 1, 3, 3, colour);
}

static void reticle_mg(int x, int y, int colour, int spread)  /* four corner brackets that open as it fires */
{
    int r = 9 + spread, i;
    for (i = 0; i < 4; i++) {
        int sx = i & 1 ? 1 : -1, sy = i & 2 ? 1 : -1;
        int cx = x + sx * r, cy = y + sy * r;
        bar(sx > 0 ? cx - 5 : cx, cy, 6, 1, colour);
        bar(cx, sy > 0 ? cy - 5 : cy, 1, 6, colour);
    }
    r_rect(x - 1, y - 1, 3, 3, colour);
    r_rect(x - 4, y, 2, 1, colour); r_rect(x + 3, y, 2, 1, colour);
}

static void reticle_revolver(int x, int y, int colour)       /* fine cross, range ticks below, a dot */
{
    bar(x - 14, y, 9, 1, colour); bar(x + 6, y, 9, 1, colour);
    bar(x, y - 14, 1, 9, colour);  bar(x, y + 6, 1, 13, colour);
    r_rect(x - 3, y + 10, 7, 1, colour); r_rect(x - 2, y + 14, 5, 1, colour); r_rect(x - 1, y + 18, 3, 1, colour);
    r_rect(x - 1, y - 1, 3, 3, C_WHITE);
    r_rect(x, y, 1, 1, colour);
}

static void reticle_shotgun(int x, int y, int colour, int radius)    /* a broken ring the size of the pattern */
{
    int i;
    for (i = 0; i < 20; i++) {
        int a = i * 1024 / 20 + 26;
        if (i % 5 == 2) continue;       /* four gaps */
        bar(x + ((fx_cos(a) * radius) >> 14) - 1, y + ((fx_sin(a) * radius) >> 14) - 1, 2, 2, colour);
    }
    bar(x - 4, y, 3, 1, colour); bar(x + 2, y, 3, 1, colour);
    r_rect(x, y - 1, 1, 3, colour);
}

static void reticle(int x, int y, int colour)
{
    if (scene == SCENE_CALIBRATE) { reticle_plain(x, y, colour); return; }
    if (weapon_reload) colour = C_GREY;
    switch (weapon_current) {
    case WPN_MG: reticle_mg(x, y, colour, weapon_bloom >> 5); break;
    case WPN_REVOLVER: reticle_revolver(x, y, colour); break;
    default: reticle_shotgun(x, y, colour, weapon_defs[WPN_SHOTGUN].spread); break;
    }
}

/* The ammunition, drawn the way each weapon holds it. */
static void ammo_readout(int x, int y)
{
    int i;
    if (weapon_current == WPN_MG) {             /* the belt: a row of rounds, and the count */
        r_rect(x - 1, y - 1, 82, 8, C_INK);
        for (i = 0; i < 40; i++) r_rect(x + i * 2, y + (i < weapon_ammo ? 0 : 4), 1, i < weapon_ammo ? 6 : 2, i < weapon_ammo ? (i % 5 == 4 ? C_ORANGE : C_AMBER) : C_SLATE);
        r_number(x + 86, y - 1, weapon_ammo, 2, weapon_ammo > 8 ? C_YELLOW : C_RED, C_BLACK);
    } else if (weapon_current == WPN_REVOLVER) { /* the cylinder from behind: six chambers */
        r_rect(x + 2, y - 8, 15, 19, C_INK); r_rect(x - 1, y - 4, 21, 11, C_INK);
        for (i = 0; i < 6; i++) {
            int a = i * 1024 / 6 - 256;
            int cx = x + 8 + ((fx_cos(a) * 6) >> 14), cy = y + 1 + ((fx_sin(a) * 6) >> 14);
            r_rect(cx - 1, cy - 1, 4, 4, i < weapon_ammo ? C_AMBER : C_SLATE);
            if (i < weapon_ammo) r_rect(cx, cy, 2, 2, C_CREAM);
        }
        r_number(x + 26, y - 1, weapon_ammo, 1, weapon_ammo > 1 ? C_YELLOW : C_RED, C_BLACK);
        r_text(x + 34, y - 1, "/6", C_CREAM, C_BLACK);
    } else {                                    /* two shells standing: brass head, red hull */
        for (i = 0; i < 2; i++) {
            int sx = x + i * 13;
            r_rect(sx - 1, y - 9, 11, 20, C_INK);
            if (i < weapon_ammo) { r_rect(sx, y - 8, 9, 12, C_RED); r_rect(sx + 2, y - 8, 2, 12, C_PINK); r_rect(sx, y + 4, 9, 6, C_AMBER); }
            else r_rect(sx + 1, y - 7, 7, 16, C_SLATE);
        }
    }
}

static void signed_number(int x, int y, int value)
{
    r_text(x, y, value < 0 ? "-" : "+", C_CREAM, C_BLACK);
    r_number(x + 6, y, value < 0 ? -value : value, 3, C_CREAM, C_BLACK);
}

/* The raw gun facts, laid out to be read off a photograph of the television:
   is a gun there, how many light pulses (interrupts) each frame, the counter
   it latched, how long since the last reading, and the picture's brightness. */
static void fact(int y, const char *label, int a, int digits_a, int b, int digits_b)
{
    r_text(8, y, label, C_CREAM, C_BLACK);                     /* up to six letters, then two columns of three digits */
    if (digits_a) r_number(66 - digits_a * 6, y, a, digits_a, C_YELLOW, C_BLACK);
    if (digits_b) r_number(90 - digits_b * 6, y, b, digits_b, C_YELLOW, C_BLACK);
}

/* The read-out's panel goes down before the gun light and its text after:
   a black panel on top of the patch would leave a gun aimed at it in the
   dark, and that would be taken for a patch too weak for the gun. */
static void debug_panel(void)
{
    r_rect(2, (scene == SCENE_CALIBRATE ? 30 : 34) - 4, 90, 148, C_BLACK);
}

static void debug_readout(void)
{
    const LgGun *g = &guns[two_guns && (game_ticks & 64) ? LG_PINK : LG_BLUE];
    int y = scene == SCENE_CALIBRATE ? 30 : 34;
    r_text(8, y, g == &guns[LG_PINK] ? "PINK" : "BLUE", C_YELLOW, C_BLACK);
    r_text(38, y, !g->present ? "NO GUN" : !g->answers ? "NO ID" : g->no_irq ? "NO IRQ" : "GUN OK", !g->present ? C_RED : !g->answers || g->no_irq ? C_ORANGE : C_GREEN, C_BLACK);
    fact(y + 10, "PORT ID", g->id, 2, 0, 0);                    /* 1 or 0 a Justifier, 15 nothing, 13 a pad */
    fact(y + 20, "IRQ", g->pulses, 3, second.most, 3);       /* light pulses this frame; the most in a frame of the last second */
    fact(y + 30, "LATCH", g->raw_hv >> 8, 3, g->raw_hv & 255, 3);   /* the counter at the frame's first pulse: line, then H count */
    fact(y + 40, "LAST", g->raw_span & 255, 3, 0, 0);        /* the line of the frame's last pulse */
    fact(y + 50, "SEEN", second.seen, 2, second.no_irq, 2);  /* frames of the last 60 with light; of them, read without an interrupt */
    fact(y + 60, "DARK", g->lost, 3, g->edge + (g->dark_here ? 16 : 0), 2);               /* frames since the last reading; the edge it is parked at (1 L 2 R 4 T 8 B) */
    fact(y + 70, "TOTAL", 0, 0, packet.pulses, 5);              /* pulses since power-on, mod 65536 */
    fact(y + 80, "RAW", g->raw_x, 3, g->raw_y, 3);
    fact(y + 90, "AIM", g->x, 3, g->y, 3);
    r_text(8, y + 100, "CAL", C_CREAM, C_BLACK);  signed_number(32, y + 100, g->cal_x); signed_number(62, y + 100, g->cal_y);
    fact(y + 110, "LEVEL", level_now(), 1, g->smooth, 1);       /* picture brightness 0-4; smoothing */
    fact(y + 120, "TRG FR", g->trig_hold > 999 ? 999 : g->trig_hold, 3, frame_ticks, 1);
    {   /* the gun light: the patch's radius (0 = none; +500 = drawn solid); how tall the gun's view is, lines */
        const LgLight *l = &lights[g - guns];
        static const char *const names[LG_LIGHT_STEPS] = { "LIGHT1", "LIGHT2", "LIGHT3", "LIGHT4" };     /* its strength */
        if (gun_light) fact(y + 130, names[l->step], l->patch ? l->radius + (l->solid ? 500 : 0) : 0, 3, l->lines, 3);
        else {      /* no gun light: what the calibration screen's test of the room's own light found */
            r_text(8, y + 130, "ROOM", C_CREAM, C_BLACK);
            r_text(38, y + 130, room_read == ROOM_ALL ? "READ" : room_read == ROOM_MOST ? "MOST" : room_read == ROOM_NONE ? "NOT READ" : "NO TEST",
                   room_read == ROOM_ALL ? C_GREEN : C_YELLOW, C_BLACK);
        }
    }
    if (!g->lost) {                     /* this frame's unfiltered reading */
        r_rect(g->raw_x - 3, g->raw_y, 7, 1, C_RED);
        r_rect(g->raw_x, g->raw_y - 3, 1, 7, C_RED);
    }
}

static int centre_x = 160;

static void centred(int y, const char *text, int colour)
{
    int n = 0;
    while (text[n]) n++;
    r_text(centre_x - n * 3, y, text, colour, C_BLACK);
}

/* Is there a gun, and can it see? The two things a player cannot tell apart
   when the sight does not follow. */
static void facts_line(int y)
{
    const LgGun *g = &guns[LG_BLUE];
    int x = 46;
    r_rect(x - 4, y - 2, 236, 11, C_BLACK);
    r_text(x, y, "ID", C_CREAM, C_BLACK);        r_number(x + 16, y, g->id, 2, C_YELLOW, C_BLACK);
    r_text(x + 36, y, "IRQ", C_CREAM, C_BLACK);  r_number(x + 58, y, second.most, 3, C_YELLOW, C_BLACK);
    r_text(x + 84, y, "SEEN", C_CREAM, C_BLACK); r_number(x + 112, y, second.seen, 2, C_YELLOW, C_BLACK);
    r_text(x + 132, y, "V", C_CREAM, C_BLACK);   r_number(x + 142, y, g->raw_hv >> 8, 3, C_YELLOW, C_BLACK);
    r_text(x + 166, y, "H", C_CREAM, C_BLACK);   r_number(x + 176, y, g->raw_hv & 255, 3, C_YELLOW, C_BLACK);
    r_text(x + 200, y, "L", C_CREAM, C_BLACK);   r_number(x + 210, y, level_now(), 1, C_YELLOW, C_BLACK);
}

static void gun_status(int y)
{
    static const char *const levels[BRIGHT_LEVELS] = { "ROOM LIGHT ONLY: NOTHING ADDED TO THE PICTURE", "WHOLE PICTURE LIFTED: 1 OF 4", "WHOLE PICTURE LIFTED: 2 OF 4",
                                                       "WHOLE PICTURE LIFTED: 3 OF 4", "WHOLE PICTURE LIFTED: 4 OF 4" };
    static const char *const more = "MORE LIGHT FOR THE GUN: PAD Y, THEN PAD DOWN";
    static const char *const light_names[LG_LIGHT_STEPS] = { "GUN LIGHT 1 OF 4: FAINT", "GUN LIGHT 2 OF 4: MEDIUM", "GUN LIGHT 3 OF 4: STRONG",
                                                              "GUN LIGHT 4 OF 4: STRONG AND WIDE" };
    const LgGun *g = &guns[LG_BLUE];
    /* (never "no gun": only light proves a gun, and its absence proves nothing) */
    if (!g->present) centred(y, "NO LIGHT FROM A GUN YET: AIM IT AT THE SCREEN", C_YELLOW);
    else if (bright_note && g->lost < NO_LIGHT_TICKS) {
        switch (note_kind) {
        case NOTE_LIGHT_ON:
            centred(y, light_names[lights[LG_BLUE].step], C_GREEN);
            centred(y + 10, lights[LG_BLUE].step < LG_LIGHT_STEPS - 1 ? "PAD A: A STRONGER LIGHT" : "PAD A: BACK TO THE FAINTEST", C_CREAM);
            centred(y + 20, "GUN START + TRIGGER: CALIBRATE AGAIN", C_CREAM);
            break;
        case NOTE_LEVEL:
            centred(y, levels[bright], C_GREEN);
            centred(y + 10, bright < BRIGHT_LEVELS - 1 ? "PAD A: THE NEXT LEVEL" : "PAD A: BACK TO LEVEL 1", C_CREAM);
            centred(y + 20, "GUN START + TRIGGER: CALIBRATE AGAIN", C_CREAM);
            break;
        case NOTE_ROOM_DIM:
            centred(y, room_read == ROOM_MOST ? "THE GUN DID NOT READ THE DIMMEST OF THE ROOM" : "THE GUN DID NOT READ THE ROOM LIGHT TEST", C_YELLOW);
            centred(y + 10, more, C_CREAM);
            break;
        default: centred(y, levels[0], C_GREEN); centred(y + 10, more, C_CREAM); break;
        }
        return;
    }
    else if (g->lost < NO_LIGHT_TICKS) return;
    else if (g->edge) {
        /* parked: the light went while the aim was near an edge or heading for one. In the room's own light
           that is a gun aimed away, the commonest thing there is, and the sight blinking at the edge says so:
           nothing is written over the picture for it. With something added by hand it is said, with what. */
        if (!gun_light && !bright) return;
        centred(y, "NO LIGHT: GUN TAKEN TO BE OFF THE PICTURE", C_YELLOW);
        centred(y + 10, gun_light ? "AIM BACK IN OVER THE LIT EDGE" : levels[bright], C_CREAM);
    }
    else if (gun_light) {
        /* off the screen, covered, or on the screen with too faint a light: the game does not guess which */
        centred(y, g->valid ? "GUN SEES NO LIGHT: SIGHT HELD" : "GUN HAS NOT SEEN THE SCREEN YET", C_YELLOW);
        centred(y + 10, g->valid ? "AIM AT THE SIGHT OR THE LIT EDGE" : "AIM AT THE LIT EDGE", C_CREAM);
    }
    else {
        /* dark in the open: aimed away, covered, over the dark middle of something large, or a gun that
           needs more than this picture gives. The game does not guess which. */
        centred(y, g->valid ? "GUN SEES NO LIGHT HERE: SIGHT HELD" : "GUN HAS NOT SEEN THE SCREEN YET", C_YELLOW);
        if (bright) {
            centred(y + 10, levels[bright], C_CREAM);
            centred(y + 20, bright < BRIGHT_LEVELS - 1 ? "PAD A: THE NEXT LEVEL" : "PAD A: BACK TO LEVEL 1", C_CREAM);
        } else centred(y + 10, more, C_CREAM);
    }
    if (g->lost >= FACTS_TICKS && !debug) facts_line(y + 32);  /* (the read-out, when it is up, has them all) */
}

/* ------------------------------------------------------ calibration screen */
/* Three columns between two bars: what the gun is doing, the mark to shoot,
   and the settings with the pad button that changes each. One line under
   them says the one thing to do next. */
static void lamp(int x, int y, int on, int colour)
{
    r_rect(x, y, 7, 7, C_SLATE);
    r_rect(x + 1, y + 1, 5, 5, on ? colour : C_INK);
}

static void status_row(int y, const char *label, const char *value, int on, int colour)
{
    lamp(8, y, on, colour);
    r_text(19, y, label, C_CREAM, C_BLACK);
    if (value) r_text(55, y, value, on ? colour : C_GREY, C_BLACK);
}

static void setting_row(int y, const char *label, const char *button)
{
    r_text(232, y, label, C_CREAM, C_BLACK);
    r_text(232, y + 9, button, C_GREY, C_BLACK);
}

static void calibration_screen(void)
{
    const LgGun *g = &guns[LG_BLUE];
    int sees = g->present && !g->lost;

    r_rect(0, 0, 320, 24, C_BLACK);
    centred(4, "CALIBRATION", C_YELLOW);
    r_text(236, 4, BUILD_STAMP, C_GREY, C_BLACK);
    centred(14, "AIM AT THE CROSS AND PULL THE TRIGGER", C_CREAM);

    /* the mark, in a white box: the gun reads the way it will on a lit picture */
    r_rect(CAL_X - 66, CAL_Y - 50, 133, 101, C_BLACK);
    if (light_test && !gun_light) {
        r_rect(CAL_X - 64, CAL_Y - 48, 129, 97, light_test > LIGHT_TEST_TICKS ? ROOM_TEST_DIM : ROOM_TEST_USUAL);
    } else if (light_test) {
        int row;
        r_rect(CAL_X - 64, CAL_Y - 48, 129, 97, C_BLACK);
        for (row = -48; row <= 48; row += 2) r_rect(CAL_X - 64, CAL_Y + row, 129, 1, lut_light_test[(light_test - 1) / LIGHT_TEST_TICKS]);
    } else {
        r_rect(CAL_X - 64, CAL_Y - 48, 129, 97, C_WHITE);
        r_rect(CAL_X - 22, CAL_Y - 1, 45, 3, C_INK);
        r_rect(CAL_X - 1, CAL_Y - 22, 3, 45, C_INK);
    }
    r_rect(CAL_X - 4, CAL_Y - 4, 9, 9, C_RED);

    /* left: the gun */
    if (debug) { debug_panel(); debug_readout(); }
    else {
        r_rect(2, 62, 90, 101, C_BLACK);
        r_text(8, 68, "GUN", C_YELLOW, C_BLACK);
        r_rect(8, 77, 78, 1, C_SLATE);
        status_row(83, "GUN", g->present ? "FOUND" : "NOT YET", g->present, C_GREEN);
        status_row(96, "LIGHT", sees ? "SEEN" : "NONE", sees, C_GREEN);
        status_row(109, "TRIGGER", 0, g->trig, C_YELLOW);
        status_row(122, "START", 0, g->start, C_YELLOW);
        status_row(135, "ALIGNED", 0, calibrated, C_GREEN);
        signed_number(19, 148, g->cal_x); signed_number(49, 148, g->cal_y);
    }

    /* right: settings, each with its pad button */
    r_rect(228, 62, 90, 101, C_BLACK);
    r_text(232, 68, "SETTINGS", C_YELLOW, C_BLACK);
    r_rect(232, 77, 82, 1, C_SLATE);
    setting_row(83, gun_light ? "GUN LIGHT" : bright ? "LIFTED" : "ROOM LIGHT", "PAD DOWN");
    if (gun_light || bright) r_number(304, 83, gun_light ? lights[LG_BLUE].step + 1 : bright, 1, C_YELLOW, C_BLACK);
    setting_row(103, "SMOOTHING", "LEFT / RIGHT");   r_number(304, 103, g->smooth, 1, C_YELLOW, C_BLACK);
    setting_row(123, "GUNS", "PAD UP");              r_number(304, 123, two_guns ? 2 : 1, 1, C_YELLOW, C_BLACK);
    setting_row(143, "MUSIC", "PAD A");              r_text(music ? 298 : 292, 143, music ? "ON" : "OFF", C_YELLOW, C_BLACK);

    /* the one thing to do next */
    r_rect(0, 170, 320, 16, C_BLACK);
    if (light_test) centred(175, gun_light ? "CALIBRATED: HOLD STILL, MEASURING THE GUN LIGHT" : "CALIBRATED: HOLD STILL, TESTING THE ROOM LIGHT", C_GREEN);
    else if (banner < 0 && !gun_light && !bright && room_read == ROOM_NONE) centred(175, "CALIBRATED. ROOM LIGHT NOT READ: PAD DOWN ADDS MORE", C_YELLOW);
    else if (banner < 0 && !gun_light && !bright && room_read == ROOM_MOST) centred(175, "CALIBRATED. THE DIMMEST OF THE ROOM WAS NOT READ", C_YELLOW);
    else if (banner < 0) centred(175, gun_light ? "CALIBRATED: GUN LIGHT SET" : !bright && room_read == ROOM_ALL ? "CALIBRATED: THE GUN READS THE ROOM LIGHT" : "CALIBRATED", C_GREEN);
    else if (!g->present) centred(175, "NO GUN SEEN YET: POINT IT AT THE WHITE BOX", C_YELLOW);
    else if (!sees) centred(175, "GUN SEES NO LIGHT: POINT IT AT THE WHITE BOX", C_YELLOW);
    else if (second.seen < 45) centred(175, "GUN SEES LIGHT ONLY NOW AND THEN", C_YELLOW);
    else centred(175, "GUN IS TRACKING: FIRE AT THE CROSS", C_GREEN);

    r_rect(0, 204, 320, 20, C_BLACK);
    centred(211, "B CLEAR ALIGNMENT   START SKIP   X GUN DETAILS", C_GREY);
}

/* The gun light (lightgun.h), when the player has chosen it: the picture
   just drawn, repainted brighter under the gun's aim. Under the HUD, which
   is bright enough already. */
static uint8_t frame_up;            /* the painted frame (the last strength's) is on this picture: the HUD's words on it go dark */

static void light_draw(void)
{
    /* the tables for each strength of the patch (lightgun.h, LG_LIGHT_STEPS): middle, ring, rim */
    static const uint8_t *const luts[LG_LIGHT_STEPS][3] = { { lut_light0_core, lut_light0_mid, lut_light0_rim },
                                                             { lut_light1_core, lut_light1_mid, lut_light1_rim },
                                                             { lut_light_core, lut_light_mid, lut_light_rim },
                                                             { lut_light_core, lut_light_mid, lut_light_rim } };
    const int b = LG_LIGHT_BAND;
    int g, frame = 0, strength = 0;
    if (!gun_light) { frame_up = 0; return; }
    for (g = 0; g < LG_GUNS; g++) {
        int s = lights[g].lines ? lights[g].step : LG_LIGHT_STEPS - 1;     /* (a gun never measured: the most there is, as for its patch) */
        if (!light_on[g]) continue;
        if (lights[g].frame && s > strength) strength = s;
        frame |= lights[g].frame;
        if (lights[g].patch) r_light(lights[g].x, lights[g].y, lights[g].radius, lights[g].wide ? LG_LIGHT_RIM : LG_LIGHT_RIM_FAINT,
                                     luts[lights[g].step], lights[g].solid ? 1 : 2);
    }
    frame_up = 0;
    /* A frame for a gun off the screen to come back over: only at the last
       strength, where it is part of what was proven on a console. At the
       others nothing is drawn round the edge (it used to glow on every other
       line): the room's own edge is bright now, and a gun that can read a
       patch that faint reads that too. */
    if (!frame || strength < LG_LIGHT_STEPS - 1) return;
    /* At the last strength, as it was proven on a console: paint, not
       repainted picture, as bright as the screen goes, so a gun coming back
       cannot miss it. A thin softer line inside it, so it sits on the picture
       like a border. The HUD's words on it go dark. */
    frame_up = 1;
    r_rect(0, 0, SCREEN_W, b, C_CREAM);
    r_rect(0, SCREEN_H - b, SCREEN_W, b, C_CREAM);
    r_rect(0, b, b, SCREEN_H - 2 * b, C_CREAM);
    r_rect(SCREEN_W - b, b, b, SCREEN_H - 2 * b, C_CREAM);
    r_relight(b, b, SCREEN_W - 2 * b, 3, lut_light_mid);
    r_relight(b, SCREEN_H - b - 3, SCREEN_W - 2 * b, 3, lut_light_mid);
    r_relight(b, b + 3, 3, SCREEN_H - 2 * b - 6, lut_light_mid);
    r_relight(SCREEN_W - b - 3, b + 3, 3, SCREEN_H - 2 * b - 6, lut_light_mid);
}

static void hud(void)
{
    const WeaponDef *def = &weapon_defs[weapon_current];
    int g;

    r_text_edge = 0;                /* (the calibration screen's words are all on black panels) */
    if (scene == SCENE_CALIBRATE) {
        calibration_screen();
    } else {
        r_text_edge = 1;            /* words over the room: light, with a dark edge, to read on bright wall and on blood alike */
        /* on the lit frame, light words would vanish: dark ones there, with no shadow
           (C_INK, not C_BLACK: a byte of 0 written to the 32X frame buffer is not stored) */
        const int ink = frame_up ? C_INK : C_CREAM, gold = frame_up ? C_INK : C_YELLOW, shade = frame_up ? -1 : C_BLACK;
        if (scene == SCENE_RANGE) {
            r_text(8, 8, "SCORE", ink, shade);
            r_number(44, 8, stats.score, 6, gold, shade);
        }
        r_text(200, 8, "SHOTS", ink, shade);  r_number(236, 8, stats.shots % 10000, 4, ink, shade);
        r_text(200, 18, "HITS", C_CREAM, C_BLACK);  r_number(236, 18, stats.hits % 10000, 4, C_CREAM, C_BLACK);
        {
            static const uint8_t tint[WEAPONS] = { C_AMBER, C_SILVER, C_ORANGE };
            r_rect(6, 197, 2, 22, tint[weapon_current]);
            r_text(12, 198, def->name, tint[weapon_current], C_BLACK);
            r_text(12, 209, mode_names[fire[0].mode], ink, shade);
            if (weapon_reload) r_text(100, 204, "RELOADING", game_ticks & 16 ? C_YELLOW : C_CREAM, C_BLACK);
            else ammo_readout(100, 205);
        }
        if (banner > 0) r_text(160 - 3 * 12, 30, scene_names[scene], C_YELLOW, C_BLACK);
        if (debug) centre_x = 206;      /* clear of the read-out's panel */
        if (!pad_aim) gun_status(42);
        centre_x = 160;
        r_text_edge = 0;
        if (debug) debug_readout();
    }
    for (g = LG_GUNS - 1; g >= 0; g--)
        if (aim_ok[g]) {
            /* cyan: the gun is reading. Orange: no reading for a while, the
               sight is being held where the gun last was. Blinking: parked at
               the edge the gun left by. So a frozen sight never passes for a
               tracking one. */
            int held = !(g == 0 && pad_aim) && guns[g].lost > FIRE_HOLD;
            if (held && guns[g].edge && (game_ticks & 16)) continue;
            reticle(aim_x[g], aim_y[g], g ? (held ? C_RED : C_PINK) : pad_aim ? C_GREEN : held ? C_ORANGE : C_CYAN);
        }
}

void game_main(void)
{
    unsigned drawn = 0;
    int level_shown = level_now();
    vid_palette(asset_palette[level_shown], 0, 256);
    lg_init(guns);
    lights_init();
    world_init();
    weapons_init();
    fire[0].mode = fire[1].mode = LG_FIRE_SINGLE;
    set_scene(SCENE_CALIBRATE);
    for (;;) {
        while (host_read(&packet)) tick();
        telemetry();
#ifndef PROF_NO_WORLD
        world_draw();
#endif
#ifndef PROF_NO_ACTORS
        actors_draw();
#endif
#ifndef PROF_NO_PARTICLES
        particles_draw();
#endif
#ifndef PROF_NO_WEAPON
        if (scene != SCENE_CALIBRATE) weapon_draw(aim_ok[0] ? aim_x[0] : VIEW_CX, aim_ok[0] ? aim_y[0] : VIEW_CY);
#endif
        if (scene != SCENE_CALIBRATE) {
            if (debug) debug_panel();
            light_draw();
        } else frame_up = 0;
        hud();
        if (level_now() != level_shown) { level_shown = level_now(); vid_palette_next(asset_palette[level_shown]); }
        vid_flip(FRAME_TICKS);
        frame_ticks = (int)(plat_ticks - drawn);
        drawn = plat_ticks;
    }
}
