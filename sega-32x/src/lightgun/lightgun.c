/* Light-gun library, SH-2 side. Interface and theory: lightgun.h */
#include "lightgun.h"

static int magnitude(int v) { return v < 0 ? -v : v; }

void lg_init(LgGun guns[LG_GUNS])
{
    int g;
    for (g = 0; g < LG_GUNS; g++) {
        LgGun cleared = { 0 };
        cleared.smooth = LG_SMOOTH_DEFAULT;
        cleared.lost = 255;
        cleared.x = LG_SCREEN_W / 2;
        cleared.y = LG_SCREEN_H / 2;
        guns[g] = cleared;
    }
}

int lg_hv_to_pixel(unsigned hv, unsigned span, int cal_x, int cal_y, int *x, int *y)
{
    int h = hv & 0xff, v = (hv >> 8) & 0xff, pulses = (span >> 8) & 0xff, last = span & 0xff;
    int px, py;
    if (h >= LG_H_GAP) h -= LG_H_RESUME - LG_H_GAP;         /* close the counter's gap (0xE4, one pixel long, lands on 0xB6) */
    px = h * 2 - LG_X_BIAS + cal_x;
    py = v + cal_y;
    /* The gun's delay (and so the correction) can be any part of a line: a
       position off one end of the line belongs on the neighbouring one. */
    while (px < -(LG_H_PER_LINE - LG_SCREEN_W) / 2) { px += LG_H_PER_LINE; py -= 1; }
    while (px >= LG_SCREEN_W + (LG_H_PER_LINE - LG_SCREEN_W) / 2) { px -= LG_H_PER_LINE; py += 1; }
    if (LG_Y_CENTRE && pulses > 1 && last > v && last - v < 64) py += (last - v) / 2;
    py -= LG_Y_BIAS;
    *x = px;
    *y = py;
    return px >= -LG_MARGIN && px < LG_SCREEN_W + LG_MARGIN && py >= -LG_MARGIN && py < LG_SCREEN_H + LG_MARGIN;
}

static void buttons(LgGun *gun, int trig, int start)
{
    gun->trig_new = (uint8_t)(trig && !gun->trig);
    gun->trig = (uint8_t)trig;
    gun->trig_hold = trig ? (uint16_t)(gun->trig_hold < 0xffff ? gun->trig_hold + 1 : 0xffff) : 0;
    gun->start_new = (uint8_t)(start && !gun->start);
    gun->start = (uint8_t)start;
    gun->start_hold = start ? (uint16_t)(gun->start_hold < 0xffff ? gun->start_hold + 1 : 0xffff) : 0;
}

static int clamp(int v, int low, int high) { return v < low ? low : v > high ? high : v; }

/* The light has just gone. Decide once whether the aim left the picture, and
   which way. Uses the last raw reading as well as the filtered point: a fast
   swing reaches the edge in readings the filter has not yet believed. */
static int park_edges(const LgGun *gun)
{
    int x = gun->fx >> 4, y = gun->fy >> 4, edge = 0;
    /* the last reading counts if the filter had accepted it (not a lone glitch) */
    int rx = magnitude(gun->raw_x - x) <= LG_SNAP_PIXELS ? gun->raw_x : x;
    int ry = magnitude(gun->raw_y - y) <= LG_SNAP_PIXELS ? gun->raw_y : y;
    int left = x < rx ? x : rx, right = x > rx ? x : rx;
    int top = y < ry ? y : ry, bottom = y > ry ? y : ry;
    if (gun->edge & (LG_EDGE_LEFT | LG_EDGE_RIGHT)) {}
    else if (left < LG_PARK_NEAR || (left < LG_PARK_ZONE && gun->vx < -LG_PARK_SPEED)) edge |= LG_EDGE_LEFT;
    else if (right >= LG_SCREEN_W - LG_PARK_NEAR || (right >= LG_SCREEN_W - LG_PARK_ZONE && gun->vx > LG_PARK_SPEED)) edge |= LG_EDGE_RIGHT;
    if (gun->edge & (LG_EDGE_TOP | LG_EDGE_BOTTOM)) {}
    else if (top < LG_PARK_NEAR || (top < LG_PARK_ZONE && gun->vy < -LG_PARK_SPEED)) edge |= LG_EDGE_TOP;
    else if (bottom >= LG_SCREEN_H - LG_PARK_NEAR || (bottom >= LG_SCREEN_H - LG_PARK_ZONE && gun->vy > LG_PARK_SPEED)) edge |= LG_EDGE_BOTTOM;
    return edge;
}

static void park(LgGun *gun)
{
    gun->edge |= (uint8_t)(park_edges(gun) | gun->leaving);    /* an axis already parked stays parked */
    gun->leaving = 0;
}

static int near_edge(int x, int y)
{
    return x < LG_PARK_NEAR || x >= LG_SCREEN_W - LG_PARK_NEAR || y < LG_PARK_NEAR || y >= LG_SCREEN_H - LG_PARK_NEAR;
}

static void position(LgGun *gun, const LgPacket *packet)
{
    static const uint8_t gains[LG_SMOOTH_LEVELS] = LG_SMOOTH_GAIN;
    int x, y, seen, old_fx = gun->fx, old_fy = gun->fy;

    gun->raw_hv = packet->hv;
    gun->raw_span = packet->span;
    gun->pulses = (uint8_t)(packet->span >> 8);
    seen = gun->pulses && lg_hv_to_pixel(packet->hv, packet->span, gun->cal_x, gun->cal_y, &x, &y);
    if (!seen) {
        /* Nothing this frame. The aim point stays where it was: the gun may be
           held still over something dark. Only a gun that was leaving the
           picture is moved, to the edge it was leaving by. */
        if (gun->lost < 255) gun->lost++;
        if (gun->lost > LG_REACQ_FRAMES) gun->pending = 0;   /* (a gun that reports every few frames can still confirm a jump) */
        if (!gun->valid) return;
        if (gun->lost <= LG_COAST_FRAMES) {
            /* A gun that was swinging when the light went carries on for a
               moment, slowing: over a dark patch the sight keeps moving, and
               a swing off the screen is followed to the edge. A still gun
               (no speed) stays exactly where it was. */
            if (magnitude(gun->vx) > LG_COAST_SPEED || magnitude(gun->vy) > LG_COAST_SPEED) {
                if (!(gun->edge & (LG_EDGE_LEFT | LG_EDGE_RIGHT))) gun->fx = clamp(gun->fx + gun->vx, 0, (LG_SCREEN_W - 1) << 4);
                if (!(gun->edge & (LG_EDGE_TOP | LG_EDGE_BOTTOM))) gun->fy = clamp(gun->fy + gun->vy, 0, (LG_SCREEN_H - 1) << 4);
                gun->raw_x = (int16_t)(gun->fx >> 4);
                gun->raw_y = (int16_t)(gun->fy >> 4);
                gun->x = (int16_t)((gun->fx + 8) >> 4);
                gun->y = (int16_t)((gun->fy + 8) >> 4);
            }
            /* Did it leave the picture? Not a question to ask while the aim is
               over a part of the picture the gun cannot read anyway: there the
               light going out proves nothing, and the sight is simply held.
               Only a last reading at the very edge still counts. */
            if (gun->lost >= LG_PARK_FRAMES) {
                if (!gun->dark_here || near_edge(gun->seen_x, gun->seen_y)) park(gun);
                /* a verdict is on its way (lightgun.h, LG_DARK_WAIT): note which way it was going while that is
                   still known, and act on it when the wait ends without a reading */
                else if (gun->dark_here == LG_DARK_WAIT) gun->leaving |= (uint8_t)park_edges(gun);
                else gun->leaving = 0;
            }
            /* slow down, always by at least one step, so it does stop */
            if (gun->lost > LG_PARK_FRAMES) { gun->vx -= (gun->vx + (gun->vx > 0 ? 11 : -11)) / 12; gun->vy -= (gun->vy + (gun->vy > 0 ? 11 : -11)) / 12; }
        } else {
            gun->vx = gun->vy = 0;
            if (gun->leaving && !gun->dark_here) park(gun);     /* (a wait that outlasted the coast) */
        }
        if (gun->edge) {
            int tx = gun->edge & LG_EDGE_LEFT ? LG_PARK_INSET << 4 : gun->edge & LG_EDGE_RIGHT ? (LG_SCREEN_W - 1 - LG_PARK_INSET) << 4 : gun->fx;
            int ty = gun->edge & LG_EDGE_TOP ? LG_PARK_INSET << 4 : gun->edge & LG_EDGE_BOTTOM ? (LG_SCREEN_H - 1 - LG_PARK_INSET) << 4 : gun->fy;
            gun->fx += (tx - gun->fx + (tx > gun->fx ? 3 : 0)) / 4;
            gun->fy += (ty - gun->fy + (ty > gun->fy ? 3 : 0)) / 4;
            gun->x = (int16_t)((gun->fx + 8) >> 4);
            gun->y = (int16_t)((gun->fy + 8) >> 4);
        }
        return;
    }
    /* A reading past the edge is the edge: never a reason to drop the aim. */
    x = clamp(x, 0, LG_SCREEN_W - 1);
    y = clamp(y, 0, LG_SCREEN_H - 1);
    gun->raw_x = gun->seen_x = (int16_t)x;
    gun->raw_y = gun->seen_y = (int16_t)y;
    if (!gun->valid || gun->lost > LG_REACQ_FRAMES) {
        gun->fx = x << 4;                       /* fresh start */
        gun->fy = y << 4;
        gun->pending = 0;
        old_fx = gun->fx; old_fy = gun->fy;
        gun->vx = gun->vy = 0;
    } else {
        int dx = (x << 4) - gun->fx, dy = (y << 4) - gun->fy;
        int far = magnitude(dx) > magnitude(dy) ? magnitude(dx) : magnitude(dy);
        if (far > LG_SNAP_PIXELS << 4) {
            /* A big jump: a glitch, or the player swung the gun. Believe it
               when the next reading lands in the same place. */
            if (gun->pending && magnitude(x - gun->pend_x) <= LG_CONFIRM_PIXELS
                             && magnitude(y - gun->pend_y) <= LG_CONFIRM_PIXELS) {
                gun->fx = x << 4;
                gun->fy = y << 4;
                gun->pending = 0;
                old_fx = gun->fx; old_fy = gun->fy;     /* a jump is not a speed */
                gun->vx = gun->vy = 0;
            } else {
                gun->pending = 1;
                gun->pend_x = (int16_t)x;
                gun->pend_y = (int16_t)y;
            }
        } else {
            int gain = gains[gun->smooth < LG_SMOOTH_LEVELS ? gun->smooth : 0];
            if (far > LG_FAST_PIXELS << 4) gain *= 2;
            if (gain > 16) gain = 16;
            gun->fx += (dx * gain) / 16;
            gun->fy += (dy * gain) / 16;
            gun->pending = 0;
        }
    }
    /* which way it is moving, for park() and coasting: a quarter of each frame's step (less, and tremor reads as movement) */
    gun->vx += (clamp(gun->fx - old_fx, -320, 320) - gun->vx) / 4;
    gun->vy += (clamp(gun->fy - old_fy, -320, 320) - gun->vy) / 4;
    gun->x = (int16_t)((gun->fx + 8) >> 4);
    gun->y = (int16_t)((gun->fy + 8) >> 4);
    gun->lost = 0;
    gun->edge = 0;
    gun->leaving = 0;
    gun->valid = 1;
}

void lg_feed(LgGun guns[LG_GUNS], const LgPacket *packet)
{
    unsigned stat = packet->stat;
    int tracked = (stat & LG_ST_PINK) ? LG_PINK : LG_BLUE;

    position(&guns[tracked], packet);
    buttons(&guns[LG_BLUE], stat & LG_ST_TRIG_A, stat & LG_ST_START_A);
    guns[LG_BLUE].answers = (uint8_t)((stat & LG_ST_PRESENT) != 0);
    guns[LG_BLUE].present = (uint8_t)(guns[LG_BLUE].answers || guns[LG_BLUE].valid);
    guns[LG_BLUE].id = (uint8_t)(stat >> LG_ST_ID_SHIFT & 15);
    guns[LG_BLUE].no_irq = (uint8_t)((stat & LG_ST_NO_IRQ) != 0);
    if (stat & LG_ST_TWO) {
        buttons(&guns[LG_PINK], stat & LG_ST_TRIG_B, stat & LG_ST_START_B);
        guns[LG_PINK].present = guns[LG_BLUE].present;
    } else {
        buttons(&guns[LG_PINK], 0, 0);
        guns[LG_PINK].valid = 0;
        guns[LG_PINK].lost = 255;
        guns[LG_PINK].edge = 0;
        guns[LG_PINK].leaving = 0;
    }
}

int lg_calibrate(LgGun *gun, int target_x, int target_y)
{
    if (!gun->valid || gun->lost > LG_REACQ_FRAMES) return 0;   /* (the pull itself may cost a frame or two of light) */
    gun->cal_x = (int16_t)(gun->cal_x + target_x - gun->x);
    gun->cal_y = (int16_t)(gun->cal_y + target_y - gun->y);
    gun->fx = target_x << 4;
    gun->fy = target_y << 4;
    gun->x = (int16_t)target_x;
    gun->y = (int16_t)target_y;
    gun->vx = gun->vy = 0;
    gun->pending = 0;
    gun->edge = 0;
    gun->leaving = 0;
    return 1;
}

void lg_calibrate_clear(LgGun *gun)
{
    gun->cal_x = gun->cal_y = 0;
    gun->edge = 0;
    gun->leaving = 0;
    gun->pending = 0;
    gun->vx = gun->vy = 0;
    gun->lost = 255;        /* the sight stays; the next reading is taken as it comes */
}

void lg_fire_update(LgFire *fire, int held, int auto_period)
{
    int pressed = held && !fire->was_held;
    fire->was_held = (uint8_t)(held != 0);
    fire->fire = 0;
    if (!held) { fire->hold = 0; fire->wait = 0; return; }
    if (fire->hold < 0xffff) fire->hold++;
    if (fire->wait) fire->wait--;
    switch (fire->mode) {
    case LG_FIRE_SINGLE:
        fire->fire = (uint8_t)pressed;
        break;
    case LG_FIRE_AUTO:
        if (pressed || !fire->wait) { fire->fire = 1; fire->wait = (uint8_t)auto_period; }
        break;
    default:
        if (pressed) { fire->fire = 1; fire->wait = (uint8_t)auto_period; }
        else if (fire->hold > LG_HYBRID_DELAY && !fire->wait) { fire->fire = 1; fire->wait = (uint8_t)auto_period; }
        break;
    }
}

/* ---------------------------------------------------------------- gun light */
/* each strength's patch: how much wider than the gun's view its middle is, and its least radius */
static const uint8_t light_margin[LG_LIGHT_STEPS] = { LG_LIGHT_MARGIN0, LG_LIGHT_MARGIN1, LG_LIGHT_MARGIN1, LG_LIGHT_MARGIN };
static const uint8_t light_least[LG_LIGHT_STEPS] = { LG_LIGHT_LEAST0, LG_LIGHT_LEAST1, LG_LIGHT_LEAST1, LG_LIGHT_CORE };

void lg_light_init(LgLight *light)
{
    LgLight cleared = { 0 };
    *light = cleared;
    light->step = LG_LIGHT_START;
    lg_light_rest(light);
}

void lg_light_step(LgLight *light, int step)
{
    uint8_t lines = light->lines;
    lg_light_init(light);
    light->lines = lines;                       /* what was measured of the gun's view still holds */
    light->step = (uint8_t)(step < 0 ? 0 : step > LG_LIGHT_STEPS - 1 ? LG_LIGHT_STEPS - 1 : step);
    if (lines >= LG_LIGHT_TALL) { light->solid = 1; light->step = LG_LIGHT_STEPS - 1; }
}

void lg_light_rest(LgLight *light)
{
    /* nothing lit; when it is next used the patch is up at once where the sight is */
    light->patch = light->frame = light->hold = light->gone = light->out = 0;
    light->radius = 0;
    light->dark = 1;
}

void lg_light_measure(LgLight *light, const LgGun *gun)
{
    if (gun->valid && !gun->lost && gun->pulses > light->lines) light->lines = gun->pulses;
    /* A gun with a tall view takes its position from the first line it sees
       light on, and on every other line that is a line late half the time:
       a few pixels' wobble sideways, more the taller the view. Solid for it.
       And all the light there is: lit in scraps, a wide view reads well off the aim. */
    if (light->lines >= LG_LIGHT_TALL) { light->solid = 1; light->step = LG_LIGHT_STEPS - 1; }
}

void lg_light_update(LgLight *light, const LgGun *gun)
{
    int reading = gun->valid && !gun->lost;

    light->ticks++;
    if (reading) {
        /* Where the gun itself is and how fast it is going, from its raw
           readings: the sight is filtered and waits to believe a big jump,
           but the light has to be wherever the gun may be. */
        light->swing_x = (int16_t)(light->dark ? 0 : clamp(gun->raw_x - light->raw_x, -LG_LIGHT_SWING, LG_LIGHT_SWING));
        light->swing_y = (int16_t)(light->dark ? 0 : clamp(gun->raw_y - light->raw_y, -LG_LIGHT_SWING, LG_LIGHT_SWING));
        light->raw_x = gun->raw_x;
        light->raw_y = gun->raw_y;
        light->dark = 0;
        light->out = 0;
    } else {
        if (light->dark < 0xffff) light->dark++;
        if (light->dark == LG_LIGHT_SEARCH && gun->valid) {
            /* Was it on its way off the screen? Carried on at the speed it had, is it past an edge by now? */
            int x = light->raw_x + light->swing_x * LG_LIGHT_SEARCH, y = light->raw_y + light->swing_y * LG_LIGHT_SEARCH;
            if (x < -LG_LIGHT_PAST || x >= LG_SCREEN_W + LG_LIGHT_PAST || y < -LG_LIGHT_PAST || y >= LG_SCREEN_H + LG_LIGHT_PAST) {
                light->dark = LG_LIGHT_AWAY;
                light->out = 1;
            }
        }
        if (gun->edge) {                        /* parked: it left by an edge */
            light->out = 1;
            if (light->dark < LG_LIGHT_AWAY) light->dark = LG_LIGHT_AWAY;
        }
    }
    /* Dark for long enough, wherever: taken to be off the screen. That is all
       that is ever concluded from darkness. The picture is not lifted to make
       sure and the patch is not made stronger: a gun aimed away, which is
       what this nearly always is, must cost the picture nothing. */
    light->gone = light->frame = (uint8_t)(light->dark >= LG_LIGHT_AWAY);
    light->hold = (uint8_t)(gun->valid && light->dark && light->dark < LG_LIGHT_HOLD);

    /* The patch: under the sight, a little ahead of it and wider while it
       moves. It stays under a sight that is being held (a gun that went dark
       in the open: if it is still there, or comes back there, it reads at
       once), and goes only when the gun left by an edge. */
    /* the patch: under the sight, a little ahead of it and wider while it moves */
    light->patch = (uint8_t)(gun->valid && !light->out);
    if (!light->patch) light->radius = 0;
    else {
        int speed = (magnitude(gun->vx) > magnitude(gun->vy) ? magnitude(gun->vx) : magnitude(gun->vy)) >> 4;
        /* (a gun whose view was never measured gets the widest patch whatever the strength: a patch
           smaller than the view would be read at its own top, not the view's, and drag the sight) */
        int s = light->lines ? light->step : LG_LIGHT_STEPS - 1;
        int per = s == LG_LIGHT_STEPS - 1 ? LG_LIGHT_REACH : LG_LIGHT_REACH_SMALL;
        int most = s == LG_LIGHT_STEPS - 1 ? LG_LIGHT_REACH_MAX : LG_LIGHT_REACH_SMALL_MAX;
        int extra = speed * per > most ? most : speed * per;
        int core = light->lines / 2 + light_margin[s], r;
        light->wide = (uint8_t)(s == LG_LIGHT_STEPS - 1);
        if (core < light_least[s]) core = light_least[s];
        if (core > LG_LIGHT_CORE_MAX) core = LG_LIGHT_CORE_MAX;
        light->x = gun->x;
        light->y = gun->y;
        if (reading && gun->pending) {
            /* a jump the sight has not yet believed: a fast swing (or a glitch, which costs one frame of patch) */
            extra = most;
            light->x = (int16_t)(gun->pend_x + light->swing_x * LG_LIGHT_AHEAD);
            light->y = (int16_t)(gun->pend_y + light->swing_y * LG_LIGHT_AHEAD);
        } else if (reading) {
            light->x = (int16_t)(light->x + clamp(gun->vx * LG_LIGHT_LEAD / 32, -LG_LIGHT_LEAD_MAX, LG_LIGHT_LEAD_MAX));
            light->y = (int16_t)(light->y + clamp(gun->vy * LG_LIGHT_LEAD / 32, -LG_LIGHT_LEAD_MAX, LG_LIGHT_LEAD_MAX));
        }
        r = core + (reading ? extra : 0);
        light->radius = (int16_t)(r >= light->radius ? r : light->radius - LG_LIGHT_SHRINK < r ? r : light->radius - LG_LIGHT_SHRINK);
    }
}

/* ---------------------------------------------------------------- edge look */
int lg_look_target(int at, int size, int from, int full, int max)
{
    int d = at < size - 1 - at ? at : size - 1 - at;        /* distance to the nearer edge */
    int u, s;
    if (d >= from) return 0;
    u = d <= full ? 256 : (from - d) * 256 / (from - full);
    s = u * u * (768 - 2 * u) >> 16;                        /* smoothstep, 0..256 */
    s *= max;
    return at < size - 1 - at ? -s : s;
}

static void look_axis(int *p, int *v, int want, int limit)
{
    int ask = (want - *p) / LG_LOOK_STIFF, d;
    if (ask > LG_LOOK_SPEED) ask = LG_LOOK_SPEED;
    if (ask < -LG_LOOK_SPEED) ask = -LG_LOOK_SPEED;
    d = ask - *v;
    d = d / LG_LOOK_SOFT ? d / LG_LOOK_SOFT : d > 0 ? 1 : d < 0 ? -1 : 0;
    *v += d > LG_LOOK_JOLT ? LG_LOOK_JOLT : d < -LG_LOOK_JOLT ? -LG_LOOK_JOLT : d;
    *p += *v;
    if (*p > limit) { *p = limit; *v = 0; }
    if (*p < -limit) { *p = -limit; *v = 0; }
    if (magnitude(want - *p) < 8 && magnitude(*v) < 8) { *p = want; *v = 0; }
}

void lg_look_update(LgLook *look, int known, int x, int y, int max_x, int max_y)
{
    int wx = known ? lg_look_target(x, LG_SCREEN_W, LG_LOOK_FROM_X, LG_LOOK_FULL_X, max_x) : 0;
    int wy = known ? lg_look_target(y, LG_SCREEN_H, LG_LOOK_FROM_Y, LG_LOOK_FULL_Y, max_y) : 0;
    look_axis(&look->px, &look->vx, wx, max_x << 8);
    look_axis(&look->py, &look->vy, wy, max_y << 8);
    look->x = (int16_t)((look->px + (look->px < 0 ? -128 : 128)) / 256);
    look->y = (int16_t)((look->py + (look->py < 0 ? -128 : 128)) / 256);
}
