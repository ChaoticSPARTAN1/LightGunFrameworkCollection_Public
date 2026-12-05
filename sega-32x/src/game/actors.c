/* Things that live in the range: the "gorbs" (floating one-eyed creatures,
   drawn as scaled pre-rendered pictures), the 3D chunks they burst into, and
   blood / brass / dust particles. */
#define ASSETS_MODELS
#define ASSETS_SPRITES
#define ASSETS_LUTS
#include "game.h"

#define GRAVITY 3                   /* fx10 per tick^2, about 9.8 m/s^2 */

Stats stats;
static int scene;

/* --------------------------------------------------------------- particles */
#define MAX_PARTS 88
typedef struct { uint8_t kind, life, colour, size; int x, y, z; int16_t vx, vy, vz; } Part;
static Part parts[MAX_PARTS];
static int next_part;

void particle_add(int kind, const int at[3], int vx, int vy, int vz, int size, int life, int colour)
{
    Part *p = &parts[next_part];
    next_part = (next_part + 1) % MAX_PARTS;
    p->kind = (uint8_t)kind; p->life = (uint8_t)life; p->colour = (uint8_t)colour; p->size = (uint8_t)size;
    p->x = at[0]; p->y = at[1]; p->z = at[2];
    p->vx = (int16_t)vx; p->vy = (int16_t)vy; p->vz = (int16_t)vz;
}

static void blood_burst(const int at[3], int count, int speed, int toward_z)
{
    while (count--)
        particle_add(PART_BLOOD, at, rnd_range(-speed, speed), rnd_range(-speed / 3, speed), rnd_range(-speed, speed) + toward_z,
                     rnd_range(18, 48), rnd_range(30, 70), SHADE(RAMP_BLOOD, rnd_range(5, 13)));
}

/* Bits of meat knocked off by a hit: they fly out, bounce off the floor and
   the walls a few times, and are painted into the room where they stop. */
static void meat_burst(const int at[3], int count, int speed, int gold)
{
    static unsigned stamp;
    static int budget;
    if (stamp != game_ticks) { stamp = game_ticks; budget = 8; }    /* nine pellets landing at once: not nine handfuls */
    if (count > budget) count = budget;
    budget -= count;
    while (count--)
        particle_add(PART_MEAT, at, rnd_range(-speed, speed), rnd_range(speed / 3, speed + 20), rnd_range(-speed, speed / 2) - 10,
                     rnd_range(34, 80), rnd_range(150, 230),
                     gold ? SHADE(RAMP_GOLD, rnd_range(6, 10)) : rnd() & 3 ? SHADE(RAMP_RED, rnd_range(5, 9)) : SHADE(RAMP_FLESH, rnd_range(6, 9)));
}

static void part_box(const Part *p, int max_half)
{
    int view[3], sx, sy, half;
    mat_point(&cam, p->x, p->y, p->z, view);
    if (!r_project(view, &sx, &sy)) return;
    half = fx_div(p->size * VIEW_FOCAL, view[2]);
    if (half > max_half) half = max_half;
    sx >>= 4; sy >>= 4;
    r_rect(sx - half, sy - half, half * 2 + 1, half * 2 + 1, p->colour);
    if (p->kind == PART_MEAT && half) {         /* a wet highlight and a dark underside */
        r_rect(sx - half, sy - half, half, half, p->colour + 3);
        r_rect(sx - half + 1, sy + half, half * 2, 1, p->colour - 3);
    }
}

static void meat_rest(Part *p)
{
#ifndef PROF_NO_BAKE
    world_paint_begin();
    part_box(p, 4);
    world_paint_end();
#endif
    p->kind = PART_NONE;
}

static int surface_hit(int *x, int *y, int *z)
{
    if (*y <= ROOM_FLOOR) { *y = ROOM_FLOOR; return SURF_FLOOR; }
    if (*z >= ROOM_BACK) { *z = ROOM_BACK; return SURF_BACK; }
    if (*x <= -ROOM_HALF_W) { *x = -ROOM_HALF_W; return SURF_LEFT; }
    if (*x >= ROOM_HALF_W) { *x = ROOM_HALF_W; return SURF_RIGHT; }
    if (*y >= ROOM_CEIL) { *y = ROOM_CEIL; return SURF_CEIL; }
    return -1;
}

static void particles_tick(void)
{
    int i;
    for (i = 0; i < MAX_PARTS; i++) {
        Part *p = &parts[i];
        int surface;
        if (!p->kind) continue;
        if (!--p->life) {
            if (p->kind == PART_MEAT && p->y < ROOM_FLOOR + 40) meat_rest(p);
            p->kind = PART_NONE;
            continue;
        }
        p->vy = (int16_t)(p->vy - GRAVITY);
        p->x += p->vx; p->y += p->vy; p->z += p->vz;
        if (p->kind == PART_MEAT && p->z < ROOM_NEAR + 300) { p->z = ROOM_NEAR + 300; p->vz = (int16_t)(-p->vz / 2); }
        surface = surface_hit(&p->x, &p->y, &p->z);
        if (surface < 0) continue;
        if (p->kind == PART_MEAT) {
            const int at[3] = { p->x, p->y, p->z };
            if (surface == SURF_FLOOR) {
                if (p->vy > -14) { meat_rest(p); continue; }        /* too slow to bounce again */
                if (p->vy < -40 && !(rnd() & 7)) decal_add(surface, at, p->size + rnd_range(30, 70), DECAL_BLOOD);
                p->vy = (int16_t)(-p->vy * 11 / 20);
                p->vx = (int16_t)(p->vx * 3 / 4); p->vz = (int16_t)(p->vz * 3 / 4);
            } else if (surface == SURF_CEIL) p->vy = (int16_t)(-p->vy / 2);
            else {                                                  /* a wall: a smear, and back into the room */
                if (!(rnd() & 7)) decal_add(surface, at, p->size + rnd_range(30, 70), DECAL_BLOOD);
                if (surface == SURF_BACK) { p->vz = (int16_t)(-p->vz / 2); p->z -= 20; }
                else { p->vx = (int16_t)(-p->vx / 2); p->x += p->x < 0 ? 20 : -20; }
            }
            if (p->life < 2) meat_rest(p);
            continue;
        }
        if (p->kind == PART_BLOOD) {
            if (!(rnd() & 3)) {         /* some drops leave a mark where they land */
                const int at[3] = { p->x, p->y, p->z };
                decal_add(surface, at, p->size * 4 + rnd_range(40, 120), DECAL_BLOOD);
            }
            p->kind = PART_NONE;
        } else if (p->kind == PART_CASING && surface == SURF_FLOOR && p->vy < -20) {
            p->vy = (int16_t)(-p->vy / 3);
            p->vx /= 2; p->vz /= 2;
            snd_play(SFX_TINK);
        } else p->kind = PART_NONE;
    }
}

void particles_draw(void)
{
    int i;
    for (i = 0; i < MAX_PARTS; i++)
        if (parts[i].kind) part_box(&parts[i], parts[i].kind == PART_CASING ? 2 : parts[i].kind == PART_MEAT ? 4 : 5);
}

/* -------------------------------------------------------------------- gibs */
#define MAX_GIBS 12
typedef struct {
    uint8_t used, resting, bounces, gold;
    const Mesh *mesh;
    int x, y, z, view_z;
    int16_t vx, vy, vz, pitch, yaw, spin_p, spin_y;
    unsigned born;
} Gib;
static Gib gibs[MAX_GIBS];
static const uint8_t gold_map[16] = { 0, 1, 2, 3, RAMP_GOLD, 5, RAMP_BRASS, 7, 8, 9, 10, 11, 12, 13, 14, 15 };

static void gib_draw(const Gib *g);

static void gib_add(const Mesh *mesh, const int at[3], int speed, int gold)
{
    Gib *g = 0;
    int i;
    for (i = 0; i < MAX_GIBS && !g; i++) if (!gibs[i].used) g = &gibs[i];
    if (!g) {                           /* all in the air: the oldest lands at once */
        g = &gibs[0];
        for (i = 1; i < MAX_GIBS; i++) if (gibs[i].born < g->born) g = &gibs[i];
    }
    g->used = 1; g->resting = 0; g->bounces = 0; g->gold = (uint8_t)gold; g->mesh = mesh;
    g->x = at[0] + rnd_range(-150, 150); g->y = at[1] + rnd_range(-150, 150); g->z = at[2] + rnd_range(-150, 150);
    g->vx = (int16_t)rnd_range(-speed, speed);
    g->vy = (int16_t)rnd_range(speed / 4, speed);
    g->vz = (int16_t)rnd_range(-speed, speed / 2);
    g->pitch = (int16_t)rnd(); g->yaw = (int16_t)rnd();
    g->spin_p = (int16_t)rnd_range(-40, 40); g->spin_y = (int16_t)rnd_range(-40, 40);
    g->born = game_ticks;
}

/* A chunk that has stopped moving is painted into the background picture,
   where it stays for good, and its slot is freed. */
static void gib_rest(Gib *g)
{
#ifndef PROF_NO_BAKE
    world_paint_begin();
    gib_draw(g);
    world_paint_end();
#endif
    g->used = 0;
}

static void gibs_tick(void)
{
    int i;
    for (i = 0; i < MAX_GIBS; i++) {
        Gib *g = &gibs[i];
        int at[3];
        if (!g->used || g->resting) continue;
        g->vy = (int16_t)(g->vy - GRAVITY);
        g->x += g->vx; g->y += g->vy; g->z += g->vz;
        g->pitch = (int16_t)(g->pitch + g->spin_p); g->yaw = (int16_t)(g->yaw + g->spin_y);
        if (g->x < -ROOM_HALF_W + 150 || g->x > ROOM_HALF_W - 150) {
            g->x = g->x < 0 ? -ROOM_HALF_W + 150 : ROOM_HALF_W - 150;
            at[0] = g->x < 0 ? -ROOM_HALF_W : ROOM_HALF_W; at[1] = g->y; at[2] = g->z;
            decal_add(g->x < 0 ? SURF_LEFT : SURF_RIGHT, at, rnd_range(180, 320), DECAL_BLOOD);
            g->vx = (int16_t)(-g->vx / 3);
        }
        if (g->z > ROOM_BACK - 150) {
            g->z = ROOM_BACK - 150;
            at[0] = g->x; at[1] = g->y; at[2] = ROOM_BACK;
            decal_add(SURF_BACK, at, rnd_range(200, 380), DECAL_BLOOD);
            g->vz = (int16_t)(-g->vz / 3);
        }
        if (g->z < ROOM_NEAR + 600) { g->z = ROOM_NEAR + 600; g->vz = (int16_t)(-g->vz / 2); }
        if (g->y < ROOM_FLOOR + 110) {
            g->y = ROOM_FLOOR + 110;
            at[0] = g->x; at[1] = ROOM_FLOOR; at[2] = g->z;
            if (g->bounces < 2) {
                decal_add(SURF_FLOOR, at, rnd_range(160, 340), DECAL_BLOOD);
                snd_play(SFX_THUD);
            }
            if (++g->bounces >= 3 || g->vy > -24) { gib_rest(g); continue; }
            g->vy = (int16_t)(-g->vy * 2 / 5);
            g->vx = (int16_t)(g->vx * 3 / 5); g->vz = (int16_t)(g->vz * 3 / 5);
            g->spin_p /= 2; g->spin_y /= 2;
        } else if (!(game_ticks & 3) && g->bounces == 0) {      /* trail of drops in flight */
            at[0] = g->x; at[1] = g->y; at[2] = g->z;
            particle_add(PART_BLOOD, at, g->vx / 3, g->vy / 3, g->vz / 3, rnd_range(14, 30), 40, SHADE(RAMP_BLOOD, rnd_range(6, 12)));
        }
    }
}

/* --------------------------------------------------------------- creatures */
#define MAX_GORBS 6
enum { GORB_NONE, GORB_IN, GORB_ALIVE, GORB_OUT };
typedef struct {
    uint8_t state, gold, hp, flash;
    int x, y, z, base_y, view_z;
    int16_t vx, scale, size, timer, phase, sx, sy, radius;
    int16_t respawn;
    int16_t pulse, pulse_v;     /* the body's swelling: a damped spring kicked at random */
    uint16_t anim;              /* runs the bulging frames at an uneven pace */
} Gorb;
static Gorb gorbs[MAX_GORBS];
static int spawn_wait;
static int16_t gaze_x, gaze_y;

static void gorb_spawn(Gorb *g, int x, int y, int z, int gold)
{
    g->state = GORB_IN; g->gold = (uint8_t)gold; g->hp = 2; g->flash = 0;
    g->x = x; g->base_y = g->y = y; g->z = z;
    g->size = (int16_t)(gold ? 9500 : 16384);          /* gold ones are small */
    g->vx = (int16_t)(gold ? (rnd() & 1 ? 26 : -26) : rnd_range(-7, 7));
    g->scale = 0; g->timer = (int16_t)(gold ? 240 : 480);
    g->phase = (int16_t)rnd();
    g->radius = 0;
    g->pulse = g->pulse_v = 0;
    g->anim = (uint16_t)rnd();
}

void actors_reset(int new_scene)
{
    static const int16_t dummies[3][3] = { { FX(-2.3), FX(-0.1), FX(7) }, { FX(0.4), FX(0.5), FX(12) }, { FX(2.5), FX(-0.3), FX(17) } };
    int i;
    scene = new_scene;
    for (i = 0; i < MAX_GORBS; i++) gorbs[i].state = GORB_NONE, gorbs[i].respawn = 0;
    for (i = 0; i < MAX_GIBS; i++) gibs[i].used = 0;
    for (i = 0; i < MAX_PARTS; i++) parts[i].kind = PART_NONE;
    spawn_wait = 40;
    if (scene == SCENE_FREE)
        for (i = 0; i < 3; i++) gorb_spawn(&gorbs[i], dummies[i][0], dummies[i][1], dummies[i][2], 0);
}

static void gorb_die(Gorb *g, int px, int py)
{
    static const Mesh *const chunks[3] = { &mesh_gib0, &mesh_gib1, &mesh_gib2 };
    const int at[3] = { g->x, g->y, g->z };
    int behind[3], i, surface;
    for (i = 0; i < (g->gold ? 3 : 5); i++) gib_add(chunks[i % 3], at, g->gold ? 60 : 85, g->gold);
    gib_add(&mesh_gib_eye, at, 95, 0);
    gib_add(&mesh_gib_horn, at, 80, 0);
    blood_burst(at, 26, 80, 30);
    meat_burst(at, 7, 75, g->gold);
    surface = world_ray(px, py, behind);            /* the mess on whatever is behind it */
    decal_add(surface, behind, rnd_range(440, 660), DECAL_BLOOD);
    snd_play(SFX_SPLAT);
    snd_play(g->gold ? SFX_CHIME : SFX_SQUEAL);
    g->state = GORB_NONE;
    g->respawn = 100;
    stats.kills++;
    if (scene == SCENE_RANGE) stats.score += g->gold ? 100 : 10;
}

int actors_probe(int *sx, int *sy)
{
    int i, kind = 0;
    for (i = 0; i < MAX_GORBS; i++) {
        const Gorb *g = &gorbs[i];
        if (g->state != GORB_ALIVE || g->radius < 4 || g->sx < 30 || g->sx > 290 || g->sy < 30 || g->sy > 170) continue;
        if (kind > g->gold) continue;           /* a gold one, if there is one */
        kind = 1 + g->gold; *sx = g->sx; *sy = g->sy;
    }
    return kind;
}

int actors_shoot(int px, int py, int damage)
{
    Gorb *best = 0;
    int i, at[3], view[3];
    for (i = 0; i < MAX_GORBS; i++) {
        Gorb *g = &gorbs[i];
        int dx = px - g->sx, dy = py - g->sy;
        if (g->state == GORB_NONE || g->radius <= 0) continue;
        if (dx * dx + dy * dy > g->radius * g->radius) continue;
        if (!best || g->view_z < best->view_z) best = g;
    }
    if (!best) {                        /* missed everything: mark the wall */
        int surface = world_ray(px, py, at);
        decal_add(surface, at, 70, DECAL_HOLE);
        for (i = 0; i < 3; i++)
            particle_add(PART_DUST, at, rnd_range(-25, 25), rnd_range(5, 45), surface == SURF_BACK ? -rnd_range(10, 40) : rnd_range(-20, 20),
                         rnd_range(14, 26), 18, SHADE(RAMP_WALL, 15));
        return 0;
    }
    /* Where on the creature: along the aim ray at its depth. */
    view[2] = best->view_z - 300;
    view[0] = (px - r_centre_x) * view[2] / VIEW_FOCAL;
    view[1] = -(py - r_centre_y) * view[2] / VIEW_FOCAL;
    world_to_world(view, at);
    blood_burst(at, 5 + damage * 3, 55, -25);
    meat_burst(at, 2 + (int)(rnd() & 1), 50, best->gold);
    best->flash = 3;
    if (best->hp <= damage) gorb_die(best, px, py);
    else {
        best->hp = (uint8_t)(best->hp - damage);
        snd_play(best->gold ? SFX_PING : SFX_HIT);
        if (rnd() & 1) { int behind[3]; decal_add(world_ray(px, py, behind), behind, rnd_range(220, 380), DECAL_BLOOD); }
    }
    return 1;
}

static void gorbs_tick(void)
{
    int i, alive = 0;
    for (i = 0; i < MAX_GORBS; i++) {
        Gorb *g = &gorbs[i];
        int view[3], sx, sy;
        if (g->state == GORB_NONE) {
            if (scene == SCENE_FREE && i < 3 && g->respawn && !--g->respawn) gorb_spawn(g, g->x, g->base_y, g->z, 0);
            continue;
        }
        alive++;
        g->phase = (int16_t)(g->phase + 1);
        /* The meat pulses at random: now and then a spasm of random strength
           (more often, and harder, once wounded) kicks a spring that swells
           the body and lets it sag back; the bulging frames stall and lurch. */
        if (!(rnd() % (g->hp < 2 ? 14 : 26))) g->pulse_v = (int16_t)(g->pulse_v + rnd_range(120, g->hp < 2 ? 520 : 380));
        else if (!(rnd() % 90)) g->pulse_v = (int16_t)(g->pulse_v - rnd_range(100, 260));
        g->pulse_v = (int16_t)(g->pulse_v - g->pulse / 5 - g->pulse_v / 5);
        g->pulse = (int16_t)(g->pulse + g->pulse_v);
        g->anim = (uint16_t)(g->anim + (rnd() & 7 ? rnd() & 3 : 0) + (g->pulse > 300 ? 3 : 0));
        if (g->flash) g->flash--;
        if (g->state == GORB_IN) {      /* pop in with a little overshoot */
            g->scale = (int16_t)(g->scale + 1900);
            if (g->scale >= 18500) g->state = GORB_ALIVE;
        } else if (g->state == GORB_ALIVE) {
            if (g->scale > 16384) g->scale = (int16_t)(g->scale - 500);
            if (scene == SCENE_RANGE && --g->timer <= 0) g->state = GORB_OUT;
        } else {
            g->scale = (int16_t)(g->scale - 1600);
            if (g->scale <= 0) { g->state = GORB_NONE; continue; }
        }
        g->x += g->vx;
        if (g->x < -FX(3.6) || g->x > FX(3.6)) { g->vx = (int16_t)-g->vx; g->x += g->vx * 2; }
        g->y = g->base_y + (fx_sin(g->phase * 9) >> 7) + (g->gold ? fx_sin(g->phase * 23) >> 6 : 0);
        mat_point(&cam, g->x, g->y, g->z, view);
        g->view_z = view[2];
        g->radius = 0;
        if (r_project(view, &sx, &sy)) {
            g->sx = (int16_t)(sx >> 4); g->sy = (int16_t)(sy >> 4);
            g->radius = (int16_t)fx_div(((FX(0.40) * g->scale) >> 14) * (g->size >> 6) / 256 * VIEW_FOCAL, view[2]);
        }
    }
    if (scene != SCENE_RANGE) return;
    if (spawn_wait) spawn_wait--;
    if (!spawn_wait && alive < 3 + (stats.kills > 8)) {
        for (i = 0; i < MAX_GORBS; i++)
            if (gorbs[i].state == GORB_NONE) {
                gorb_spawn(&gorbs[i], rnd_range(-FX(3.3), FX(3.3)), rnd_range(-FX(0.7), FX(1.5)), rnd_range(FX(5), FX(20)), !(rnd() % 6));
                break;
            }
        spawn_wait = rnd_range(25, 70);
    }
}

/* A creature is a pre-rendered picture (tools/gen_sprites.py) scaled to its
   distance: three stored sizes, the nearest larger one is shrunk. Far ones
   are dimmed into the haze; a hit flashes it pale; a wounded one changes
   to the torn-open pictures. */
static void gorb_draw(const Gorb *g)
{
    const uint8_t *lut = g->flash ? lut_flash : g->view_z > FX(15) ? lut_haze2 : g->view_z > FX(9) ? lut_haze1 : 0;
    int ppm, step, mip = 0, frame;
    if (g->radius <= 0 || g->scale <= 0) return;
    ppm = fx_div(VIEW_FOCAL << 18, g->view_z);          /* screen pixels per metre * 256, here */
    ppm = (ppm * (g->scale >> 4)) >> 10;
    ppm = (ppm * (g->size >> 4)) >> 10;
    ppm += (ppm * g->pulse) >> 14;                      /* a spasm swells it by up to about a tenth */
    if (ppm < 256) return;
    step = fx_div(CREATURE_PPM << 16, ppm);
    while (step >= 0x20000 && mip < 2) { step >>= 1; mip++; }
    frame = g->hp < 2 ? 5 + ((g->phase >> 4) & 1) : (g->phase & 127) < 6 ? 4 : (g->anim >> 4) & 3;
    r_scaled(ROM_DATA(creature_data[g->gold][frame][mip]), CREATURE_W >> mip, CREATURE_H >> mip,
             g->sx - fx_div((CREATURE_CX >> mip) << 16, step), g->sy - fx_div((CREATURE_CY >> mip) << 16, step), step, lut);
}

static void gib_draw(const Gib *g)
{
    Mat model, mv;
    mat_rotate(&model, g->pitch, g->yaw, 0);
    model.t[0] = g->x; model.t[1] = g->y; model.t[2] = g->z;
    mat_mul(&mv, &cam, &model);
    r_mesh(g->mesh, &mv, g->gold ? gold_map : 0);
}

void actors_tick(int aim_x, int aim_y)
{
    gaze_x = (int16_t)aim_x; gaze_y = (int16_t)aim_y;
    gorbs_tick();
    gibs_tick();
    particles_tick();
}

/* The rows of tubes overhead put a soft shadow on the floor under each
   creature: an octagon lying on the floor, repainted a shade darker (two
   shades under one that hangs low). It is what sets them in the lit room. */
static void gorb_shadow(const Gorb *g)
{
    static const int8_t ring[8][2] = { { 32, 0 }, { 23, 23 }, { 0, 32 }, { -23, 23 }, { -32, 0 }, { -23, -23 }, { 0, -32 }, { 23, -23 } };
    const int low = g->y - ROOM_FLOOR < FX(1.7);
    int xy[16], i, r;
    if (g->radius <= 0 || g->scale <= 0) return;
    r = ((FX(0.36) * g->scale) >> 14) * (g->size >> 6) / 256;
    if (!low) r += r >> 2;                              /* higher up: wider and fainter */
    for (i = 0; i < 8; i++) {
        int view[3];
        mat_point(&cam, g->x + r * ring[i][0] / 32, ROOM_FLOOR, g->z + r * ring[i][1] / 32, view);
        if (!r_project(view, &xy[i * 2], &xy[i * 2 + 1])) return;
    }
    r_lut = low ? lut_shadow : lut_shadow_faint;
    r_poly(xy, 8, 0);
    r_lut = 0;
}

/* Shadows first; then far to near, creatures and chunks together. */
void actors_draw(void)
{
    struct { int z; int16_t index; } order[MAX_GORBS + MAX_GIBS], swap;
    int count = 0, i, j;
    for (i = 0; i < MAX_GORBS; i++)
        if (gorbs[i].state != GORB_NONE) gorb_shadow(&gorbs[i]);
    for (i = 0; i < MAX_GORBS; i++)
        if (gorbs[i].state != GORB_NONE) { order[count].z = gorbs[i].view_z; order[count++].index = (int16_t)i; }
    for (i = 0; i < MAX_GIBS; i++)
        if (gibs[i].used) {
            int view[3];
            mat_point(&cam, gibs[i].x, gibs[i].y, gibs[i].z, view);
            if (view[2] < VIEW_NEAR + 300) continue;
            order[count].z = view[2]; order[count++].index = (int16_t)(MAX_GORBS + i);
        }
    for (i = 1; i < count; i++)
        for (j = i; j > 0 && order[j].z > order[j - 1].z; j--) { swap = order[j]; order[j] = order[j - 1]; order[j - 1] = swap; }
    for (i = 0; i < count; i++) {
        if (order[i].index < MAX_GORBS) gorb_draw(&gorbs[order[i].index]);
        else gib_draw(&gibs[order[i].index - MAX_GORBS]);
    }
}
