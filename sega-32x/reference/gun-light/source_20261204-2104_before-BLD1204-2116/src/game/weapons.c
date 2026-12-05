/* First-person weapons. Each gun is a set of pre-rendered pictures
   (tools/gen_sprites.py): seen from behind and above as the shooter sees it,
   one picture per pose - at rest, lit by its own muzzle flash, kicked back,
   and every stage of its reload. This file picks the picture, slides it with
   the aim and the recoil, and runs the shot patterns, flashes and reloads. */
#define ASSETS_SPRITES
#include "game.h"

const WeaponDef weapon_defs[WEAPONS] = {
    /* name        clip period pellets spread damage sound         reload kick */
    { "MACHINE GUN", 40,  5,    1,      7,     1,     SFX_MG,       96,    70 },
    { "REVOLVER",     6, 16,    1,      0,     2,     SFX_REVOLVER, 88,   200 },
    { "SHOTGUN",      2, 26,    9,     26,     1,     SFX_SHOTGUN,  88,   255 },
};

int weapon_current, weapon_ammo, weapon_reload;
int weapon_bloom;           /* 0-255: how far sustained fire has opened the sight */
static int ammo[WEAPONS];
static int kick;            /* recoil, 0-255, decays */
#define FLASH_TICKS 4       /* two ticks of burst, then two of ember */
static int flash;           /* ticks of muzzle flash left */
static int flash_kind;      /* which burst picture, changed at random with every shot */
static int raise;           /* a newly chosen gun comes up from below */
static int tracer[2], tracer_life;

/* The length of belt hanging from the machine gun is its own picture, drawn
   row by row with a sideways shift: a pendulum (the whole length swinging
   from the feed tray) plus a faster ripple running down it. Both are damped
   springs, pushed by the gun moving with the aim, by every shot and by the
   hands working the reload. Units: 1/256 pixel at the free end. */
static int belt_swing, belt_swing_v, belt_ripple, belt_ripple_v, belt_gun_x, belt_gun_y;

static void belt_push(int swing, int ripple) { belt_swing_v += swing; belt_ripple_v += ripple; }

static void belt_tick(int aim_x, int aim_y)
{
    int gun_x = (aim_x - VIEW_CX) * 256 / 10, gun_y = (aim_y - VIEW_CY) * 256 / 12;
    int moved_x = gun_x - belt_gun_x, moved_y = gun_y - belt_gun_y;
    belt_gun_x = gun_x; belt_gun_y = gun_y;
    if (moved_x > 2000) moved_x = 2000;
    if (moved_x < -2000) moved_x = -2000;
    belt_swing_v -= moved_x * 3 / 4;            /* the gun moves, the belt is left behind */
    belt_ripple_v += moved_x / 3 + moved_y / 2;
    belt_swing_v -= belt_swing / 26 + belt_swing_v / 22;        /* about half a second a swing */
    belt_ripple_v -= belt_ripple / 7 + belt_ripple_v / 14;
    belt_swing += belt_swing_v;
    belt_ripple += belt_ripple_v;
    if (belt_swing > 26 << 8) { belt_swing = 26 << 8; belt_swing_v = -belt_swing_v / 2; }
    if (belt_swing < -(26 << 8)) { belt_swing = -(26 << 8); belt_swing_v = -belt_swing_v / 2; }
    if (belt_ripple > 9 << 8) belt_ripple = 9 << 8;
    if (belt_ripple < -(9 << 8)) belt_ripple = -(9 << 8);
}

/* The gun turns towards the aim. Each gun was ray-traced turned in the hands
   towards every point of a grid of aim positions (tools/gen_aim.py), so the
   picture nearest the aim is a true perspective view of the gun pointing
   that way. Between grid points the picture is slid so that the muzzle moves
   smoothly from one view's muzzle to the next. */
#ifndef WEAPON_LEAN
#define WEAPON_LEAN 1
#endif
#define AIM_STICK 5         /* pixels past a cell's border before the view changes: no flicker on the line */
static int aim_col = AIM_COLS / 2, aim_row = AIM_ROWS / 2;

static const Sprite *aim_view(int first, int col, int row)
{
    return (const Sprite *)ROM_DATA(sprite_data[first + row * AIM_COLS + col]);
}

static int aim_cell(int at, int now, int first, int step, int count)
{
    int cell = (at - first + step / 2) / step, off = at - (first + now * step);
    if (at < first) cell = 0;
    if (cell > count - 1) cell = count - 1;
    if (off < 0) off = -off;
    return off > step / 2 + AIM_STICK ? cell : now;
}

/* Picks the view for this aim; *sx, *sy: how far to slide it. */
static const Sprite *aim_pick(int first, int barrel, int aim_x, int aim_y, int *sx, int *sy)
{
    const Sprite *view, *a, *b, *c, *d;
    int x = aim_x - AIM_X0, y = aim_y - AIM_Y0, col, row, tx, ty, mx, my;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x > (AIM_COLS - 1) * AIM_DX - 1) x = (AIM_COLS - 1) * AIM_DX - 1;
    if (y > (AIM_ROWS - 1) * AIM_DY - 1) y = (AIM_ROWS - 1) * AIM_DY - 1;
    aim_col = aim_cell(aim_x, aim_col, AIM_X0, AIM_DX, AIM_COLS);
    aim_row = aim_cell(aim_y, aim_row, AIM_Y0, AIM_DY, AIM_ROWS);
    view = aim_view(first, aim_col, aim_row);
    /* where the muzzle would be at exactly this aim: between the four views around it */
    col = x / AIM_DX; tx = (x - col * AIM_DX) * 256 / AIM_DX;
    row = y / AIM_DY; ty = (y - row * AIM_DY) * 256 / AIM_DY;
    a = aim_view(first, col, row); b = aim_view(first, col + 1, row);
    c = aim_view(first, col, row + 1); d = aim_view(first, col + 1, row + 1);
    mx = ((a->mark[barrel][0] * (256 - tx) + b->mark[barrel][0] * tx) * (256 - ty)
        + (c->mark[barrel][0] * (256 - tx) + d->mark[barrel][0] * tx) * ty) >> 16;
    my = ((a->mark[barrel][1] * (256 - tx) + b->mark[barrel][1] * tx) * (256 - ty)
        + (c->mark[barrel][1] * (256 - tx) + d->mark[barrel][1] * tx) * ty) >> 16;
    *sx = mx - view->mark[barrel][0];
    *sy = my - view->mark[barrel][1];
    return view;
}

static void belt_draw(const Sprite *belt, int dx, int dy)
{
    static int8_t shift[256];
    int h = belt->h > 256 ? 256 : belt->h, row;
    for (row = 0; row < h; row++) {
        int t = row * 256 / h;                  /* 0 at the tray, 256 at the free end */
        int swing = ((belt_swing * t) >> 8) * t >> 16;
        int ripple = ((belt_ripple * (fx_sin(t * 5) >> 6)) >> 8) * t >> 16;
        shift[row] = (int8_t)(swing + ripple);
    }
    r_row_shift = shift;
    r_sprite(belt, dx, dy);
    r_row_shift = 0;
}

void weapon_select(int weapon)
{
    ammo[weapon_current] = weapon_ammo;
    weapon_current = weapon % WEAPONS;
    weapon_ammo = ammo[weapon_current];
    weapon_reload = 0;
    kick = flash = 0;
    raise = 16;
    belt_push(rnd_range(-900, 900), 500);
    snd_play(SFX_SWITCH);
}

void weapons_init(void)
{
    int i;
    for (i = 0; i < WEAPONS; i++) ammo[i] = weapon_defs[i].clip;
    weapon_current = 0;
    weapon_ammo = ammo[0];
    weapon_reload = kick = flash = raise = 0;
}

/* Reload scripts: the picture shown from each tick on, ending with a 255. */
typedef struct { uint8_t from, sprite; } Step;
static const Step reload_mg[] = { { 0, SPR_MG_OPEN1 }, { 10, SPR_MG_OPEN2 }, { 20, SPR_MG_EMPTY }, { 48, SPR_MG_BELT },
                                  { 74, SPR_MG_SHUT1 }, { 86, SPR_MG_IDLE }, { 255, 0 } };
static const Step reload_rv[] = { { 0, SPR_RV_OPEN1 }, { 8, SPR_RV_OPEN2 }, { 30, SPR_RV_LOAD2 }, { 44, SPR_RV_LOAD4 },
                                  { 58, SPR_RV_LOAD6 }, { 72, SPR_RV_OPEN1 }, { 80, SPR_RV_IDLE }, { 255, 0 } };
static const Step reload_sg[] = { { 0, SPR_SG_OPEN1 }, { 8, SPR_SG_OPEN2 }, { 28, SPR_SG_LOAD1A }, { 36, SPR_SG_LOAD1 },
                                  { 46, SPR_SG_LOAD2A }, { 54, SPR_SG_LOAD2 }, { 70, SPR_SG_OPEN1 }, { 80, SPR_SG_IDLE }, { 255, 0 } };
static const Step *const reloads[WEAPONS] = { reload_mg, reload_rv, reload_sg };

/* Where spent cases leave each gun (view space) and how they fly. */
static const int16_t ports[WEAPONS][3] = { { FX(0.15), FX(-0.12), FX(0.52) }, { FX(0.05), FX(-0.06), FX(0.40) }, { FX(0.07), FX(-0.07), FX(0.42) } };

static void eject(int colour, int size, int count)
{
    const int16_t *port = ports[weapon_current];
    const int view[3] = { port[0], port[1], port[2] };
    int at[3], vel_view[3], vel[3];
    world_to_world(view, at);
    while (count--) {
        if (weapon_current == WPN_MG) { vel_view[0] = rnd_range(18, 42); vel_view[1] = rnd_range(20, 46); vel_view[2] = rnd_range(-12, 8); }
        else { vel_view[0] = rnd_range(-22, 6); vel_view[1] = rnd_range(-8, 12); vel_view[2] = rnd_range(-14, 2); }
        mat_rotate_inverse(&cam, vel_view, vel);
        particle_add(PART_CASING, at, vel[0], vel[1], vel[2], size, 60, colour);
    }
}

int weapon_tick(int fire, int aim_valid, int aim_x, int aim_y)
{
    const WeaponDef *def = &weapon_defs[weapon_current];
    int shot = 0, i;

    if (kick) kick -= (kick + 5) / 6;
    if (weapon_bloom) weapon_bloom -= (weapon_bloom + 15) / 16;
    if (flash) flash--;
    if (raise) raise--;
    if (tracer_life) tracer_life--;
    belt_tick(aim_valid ? aim_x : VIEW_CX, aim_valid ? aim_y : VIEW_CY);

    if (weapon_reload) {
        int t = def->reload_ticks - weapon_reload;
        switch (weapon_current) {
        case WPN_REVOLVER:          /* latch, cylinder out, cases dumped, three pairs of rounds, shut */
            if (t == 2) snd_play(SFX_OPEN);
            if (t == 14) { eject(SHADE(RAMP_BRASS, 11), 12, 6); snd_play(SFX_EJECT); }
            if (t == 30 || t == 44 || t == 58) snd_play(SFX_INSERT);
            if (t == 73) snd_play(SFX_CLOSE);
            break;
        case WPN_SHOTGUN:           /* lever, break, two hulls out, two shells in, shut */
            if (t == 2) snd_play(SFX_OPEN);
            if (t == 12) { eject(SHADE(RAMP_SHELL, 10), 18, 2); snd_play(SFX_EJECT); }
            if (t == 34 || t == 52) snd_play(SFX_INSERT);
            if (t == 71) snd_play(SFX_CLOSE);
            break;
        default:                    /* cover up, old belt out, new belt laid in, cover slammed */
            if (t == 2) { snd_play(SFX_OPEN); belt_push(500, 300); }
            if (t == 20 || t == 48) snd_play(SFX_BELT);
            if (t == 48) belt_push(2200, 900);         /* the new belt is thrown in and swings */
            if (t == 60) belt_push(-700, -500);
            if (t == 76) { snd_play(SFX_CLOSE); belt_push(-900, 700); }
            break;
        }
        if (!--weapon_reload) weapon_ammo = def->clip;
        return 0;
    }
    if (fire && !raise) {
        if (!weapon_ammo) { weapon_reload = def->reload_ticks; snd_play(SFX_EMPTY); return 0; }
        weapon_ammo--;
        shot = 1;
        stats.shots++;
        kick = def->kick;
        weapon_bloom = weapon_bloom > 175 ? 255 : weapon_bloom + 80;
        flash = FLASH_TICKS;
        flash_kind = (flash_kind + 1 + (int)(rnd() % (FLASH_BURSTS - 1))) % FLASH_BURSTS;    /* never the same twice running */
        snd_play(def->sound);
        if (weapon_current == WPN_MG) { eject(SHADE(RAMP_BRASS, 11), 12, 1); belt_push(rnd_range(-260, 120), rnd_range(-420, 420)); }
        if (aim_valid) {
            int hit = 0;
            for (i = 0; i < def->pellets; i++) {
                int dx = 0, dy = 0;
                if (def->spread) {                  /* inside a circle */
                    do { dx = rnd_range(-def->spread, def->spread); dy = rnd_range(-def->spread, def->spread); }
                    while (dx * dx + dy * dy > def->spread * def->spread);
                }
                hit |= actors_shoot(aim_x + dx, aim_y + dy, def->damage);
            }
            stats.hits += hit;
            tracer[0] = aim_x; tracer[1] = aim_y;
            tracer_life = 2;
        }
        if (!weapon_ammo) weapon_reload = def->reload_ticks + 14;      /* empty: reload by itself */
    }
    return shot;
}

static int picture(void)
{
    static const uint8_t idle[WEAPONS] = { SPR_MG_IDLE, SPR_RV_IDLE, SPR_SG_IDLE };
    static const uint8_t lit[WEAPONS] = { SPR_MG_FIRE, SPR_RV_FIRE, SPR_SG_FIRE };
    static const uint8_t back[WEAPONS] = { SPR_MG_KICK, SPR_RV_KICK, SPR_SG_KICK };
    static const uint8_t back_until[WEAPONS] = { 24, 95, 80 };      /* recoil level where the kicked picture ends */
    if (weapon_reload) {
        const Step *step = reloads[weapon_current];
        int t = weapon_defs[weapon_current].reload_ticks - weapon_reload;
        if (t < 0) return kick > back_until[weapon_current] ? back[weapon_current] : idle[weapon_current];
        while (step[1].from <= t) step++;
        return step->sprite;
    }
    if (flash > FLASH_TICKS - 2) return lit[weapon_current];
    if (kick > back_until[weapon_current]) return back[weapon_current];
    if (weapon_current == WPN_REVOLVER && kick > 30) return SPR_RV_COCK;    /* the hammer comes back for the next shot */
    return idle[weapon_current];
}

void weapon_draw(int aim_x, int aim_y)
{
    static const uint16_t aimed[WEAPONS] = { SPR_AIM_MG_IDLE, SPR_AIM_RV_IDLE, SPR_AIM_SG_IDLE };
    int shown = picture();
    const Sprite *gun = (const Sprite *)ROM_DATA(sprite_data[shown]), *belt = 0;
    /* The gun drops back with the recoil, and a newly chosen one rises into
       view. The pictures carry 32 pixels of spill to the right and below, so
       these shifts never show an edge. */
    int dx = kick / 28;
    int dy = kick / 22 + raise * raise / 2;
    int barrel = weapon_current == WPN_SHOTGUN && !(weapon_ammo & 1);
    int mx, my;

    if (WEAPON_LEAN && !weapon_reload) {    /* turned towards the aim; the recoil is the slide alone */
        int sx, sy;
        gun = aim_pick(aimed[weapon_current], barrel, aim_x, aim_y, &sx, &sy);
        dx += sx; dy += sy + kick / 16;
        if (weapon_current == WPN_MG) belt = aim_view(SPR_AIM_MG_IDLE_HANG, aim_col, aim_row);
        shown = -1;
    } else {            /* as drawn, following the aim a little */
        dx += (aim_x - VIEW_CX) / 10;
        dy += (aim_y - VIEW_CY) / 12;
        if (dx > 28) dx = 28;
    }
    mx = gun->mark[barrel][0] + dx; my = gun->mark[barrel][1] + dy;
    if (tracer_life && weapon_current != WPN_SHOTGUN) {     /* bullet streak */
        int line[8];
        line[0] = mx * 16 - 16; line[1] = my * 16; line[2] = mx * 16 + 16; line[3] = my * 16;
        line[4] = tracer[0] * 16 + 4; line[5] = tracer[1] * 16 + 4; line[6] = tracer[0] * 16 - 4; line[7] = tracer[1] * 16 - 4;
        r_poly(line, 4, C_CREAM);
    }
    if (flash) {    /* at the muzzle and behind the gun, which hides the near part of it: a random burst, then its ember */
        int kind = flash > FLASH_TICKS - 2 ? flash_kind : FLASH_BURSTS;
        r_sprite((const Sprite *)ROM_DATA(sprite_data[SPR_FLASH_MG_0 + weapon_current * (FLASH_BURSTS + 1) + kind]), mx, my);
    }
    r_sprite(gun, dx, dy);
    if (belt) belt_draw(belt, dx, dy);
    switch (shown) {    /* the machine gun's hanging belt, over the gun */
    case SPR_MG_IDLE: belt_draw((const Sprite *)ROM_DATA(sprite_data[SPR_MG_IDLE_HANG]), dx, dy); break;
    case SPR_MG_FIRE: belt_draw((const Sprite *)ROM_DATA(sprite_data[SPR_MG_FIRE_HANG]), dx, dy); break;
    case SPR_MG_KICK: belt_draw((const Sprite *)ROM_DATA(sprite_data[SPR_MG_KICK_HANG]), dx, dy); break;
    case SPR_MG_OPEN1: belt_draw((const Sprite *)ROM_DATA(sprite_data[SPR_MG_OPEN1_HANG]), dx, dy); break;
    case SPR_MG_BELT: belt_draw((const Sprite *)ROM_DATA(sprite_data[SPR_MG_BELT_HANG]), dx, dy); break;
    case SPR_MG_SHUT1: belt_draw((const Sprite *)ROM_DATA(sprite_data[SPR_MG_SHUT1_HANG]), dx, dy); break;
    default: break;
    }
}
