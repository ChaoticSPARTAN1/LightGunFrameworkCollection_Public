/* The range itself: camera, room geometry and the decals (blood, bullet
   holes) that stay on its surfaces. */
#define ASSETS_LUTS
#include "game.h"

Mat cam;
int cam_pos[3];

/* -------------------------------------------------------------------- room */
/* The camera stands still and the room is a picture: tools/gen_art.py
   ray-traces it with this same camera, so everything the game draws in 3D
   lines up with it. A copy lives in RAM and is copied to the screen each
   frame; blood, bullet holes and chunks that have come to rest are painted
   straight into that copy and therefore never expire. */
static void world_camera(void);
static uint8_t background[BG_W * BG_H] __attribute__((aligned(4)));
int look_x, look_y;

void world_look(int x, int y)
{
    look_x = x < -LOOK_MAX_X ? -LOOK_MAX_X : x > LOOK_MAX_X ? LOOK_MAX_X : x;
    look_y = y < -LOOK_MAX_Y ? -LOOK_MAX_Y : y > LOOK_MAX_Y ? LOOK_MAX_Y : y;
    r_centre_x = VIEW_CX - look_x;
    r_centre_y = VIEW_CY - look_y;
}

void world_paint_begin(void)
{
    r_target = background; r_width = BG_W; r_height = BG_H;
    r_centre_x = VIEW_CX + ROOM_MARGIN_X; r_centre_y = VIEW_CY + ROOM_MARGIN_Y;
}

void world_paint_end(void)
{
    r_target = vid_origin; r_width = SCREEN_W; r_height = SCREEN_H;
    world_look(look_x, look_y);
}

void world_init(void)
{
    world_camera();
    decals_clear();
}

static void world_camera(void)
{
    Mat pose;
    int t[3];
    cam_pos[0] = 0; cam_pos[1] = 0; cam_pos[2] = 0;
    mat_rotate(&pose, 0, 0, 0);
    /* view = pose^-1 (p - cam_pos) */
    cam.m[0] = pose.m[0]; cam.m[1] = pose.m[3]; cam.m[2] = pose.m[6];
    cam.m[3] = pose.m[1]; cam.m[4] = pose.m[4]; cam.m[5] = pose.m[7];
    cam.m[6] = pose.m[2]; cam.m[7] = pose.m[5]; cam.m[8] = pose.m[8];
    cam.t[0] = cam.t[1] = cam.t[2] = 0;
    mat_point(&cam, -cam_pos[0], -cam_pos[1], -cam_pos[2], t);
    cam.t[0] = t[0]; cam.t[1] = t[1]; cam.t[2] = t[2];
}

void world_to_world(const int view[3], int world[3])
{
    mat_rotate_inverse(&cam, view, world);
    world[0] += cam_pos[0]; world[1] += cam_pos[1]; world[2] += cam_pos[2];
}

/* Which surface does the ray through pixel (px,py) hit, and where? */
int world_ray(int px, int py, int hit[3])
{
    const int view[3] = { (px - r_centre_x) * (16384 / VIEW_FOCAL), -(py - r_centre_y) * (16384 / VIEW_FOCAL), 16384 };
    static const struct { uint8_t axis; int16_t at; } planes[5] = {
        { 1, ROOM_FLOOR }, { 1, ROOM_CEIL }, { 0, -ROOM_HALF_W }, { 0, ROOM_HALF_W }, { 2, ROOM_BACK } };
    int dir[3], best = 0x7fffffff, surface = SURF_BACK, i;
    mat_rotate_inverse(&cam, view, dir);
    for (i = 0; i < 5; i++) {
        int d = dir[planes[i].axis], gap = planes[i].at - cam_pos[planes[i].axis], t;
        if (d > -64 && d < 64) continue;
        if ((gap < 0) != (d < 0)) continue;
        t = fx_div(gap << 14, d);
        if (t > 0 && t < best) { best = t; surface = i; }
    }
    if (best > 60000) best = 60000;
    for (i = 0; i < 3; i++) hit[i] = cam_pos[i] + (int)(((long long)dir[i] * best) >> 14);
    return surface;
}

/* ------------------------------------------------------------------ decals */
#define MAX_DRIPS 12
typedef struct { int16_t x, y, z, half, left, speed; uint8_t surface; } Drip;
static Drip drips[MAX_DRIPS];
static int next_drip;

static int16_t build[8][3];
static int build_n, build_surface;
static const int *build_at;

/* A point on the surface being painted, (u,v) from the decal's centre. */
static void point(int u, int v)
{
    int16_t *p = build[build_n++];
    int x = build_at[0], y = build_at[1], z = build_at[2];
    switch (build_surface) {
    case SURF_FLOOR: case SURF_CEIL: x += u; z += v; break;
    case SURF_BACK: x += u; y += v; break;
    default: z += u; y += v; break;
    }
    if (x < -ROOM_HALF_W) x = -ROOM_HALF_W;
    if (x > ROOM_HALF_W) x = ROOM_HALF_W;
    if (y < ROOM_FLOOR) y = ROOM_FLOOR;
    if (y > ROOM_CEIL) y = ROOM_CEIL;
    if (z > ROOM_BACK) z = ROOM_BACK;
    if (z < ROOM_NEAR) z = ROOM_NEAR;
    p[0] = (int16_t)x; p[1] = (int16_t)y; p[2] = (int16_t)z;
}

static void polar(int angle, int radius) { point((fx_cos(angle) * radius) >> 14, (fx_sin(angle) * radius) >> 14); }

/* The points gathered so far, into the background: a flat colour, or (lut
   set) a repaint of what is there, so the surface still shows through. */
static void paint(int colour, const uint8_t *lut)
{
    world_paint_begin();
    r_lut = lut;
    r_quad3(&cam, build, build_n, colour);
    r_lut = 0;
    world_paint_end();
    build_n = 0;
}

/* Two limits on the mess. The gun can only see bright picture, so blood may
   cover no more than BLOOD_FULL percent of the room: new stains shrink from
   BLOOD_EASE percent on. And painting is costly, so stains wait in a short
   queue and world_tick paints about DECAL_WORK of radius every other tick (one large
   stain or a few small ones); when the queue is full, new ones are dropped. */
#define BLOOD_EASE   14
#define BLOOD_FULL   30
#define DECAL_WORK   260
#define DECAL_QUEUE  12
typedef struct { int16_t at[3], radius; uint8_t surface; } Pending;
static Pending pending[DECAL_QUEUE];
static int pending_head, pending_count;
static int blood_cover, scan_row, scan_count;

void decals_clear(void)
{
    int i;
    blood_cover = scan_row = scan_count = pending_count = 0;
    for (i = 0; i < MAX_DRIPS; i++) drips[i].left = 0;
    world_paint_begin();
    r_copy(ROM_DATA(DATA_ROOM));
    world_paint_end();
}

static void blood_paint(int surface, const int at[3], int radius);

void decal_add(int surface, const int at[3], int radius, int kind)
{
    int i;
    build_n = 0; build_surface = surface; build_at = at;
    if (kind == DECAL_HOLE) {           /* chipped ring and the hole itself */
        for (i = 0; i < 6; i++) polar(i * 171 + 40, radius);
        paint(0, lut_chip);
        for (i = 0; i < 6; i++) polar(i * 171, radius * 2 / 5);
        paint(C_HOLE, 0);
        return;
    }
    if (pending_count < DECAL_QUEUE) {
        Pending *p = &pending[(pending_head + pending_count++) % DECAL_QUEUE];
        p->at[0] = (int16_t)at[0]; p->at[1] = (int16_t)at[1]; p->at[2] = (int16_t)at[2];
        p->radius = (int16_t)radius; p->surface = (uint8_t)surface;
    }
}

static void blood_paint(int surface, const int at[3], int radius)
{
    int i;
    build_n = 0; build_surface = surface; build_at = at;
    if (blood_cover >= BLOOD_FULL) return;
    if (blood_cover > BLOOD_EASE) radius = radius * (BLOOD_FULL + 6 - blood_cover) / (BLOOD_FULL + 6 - BLOOD_EASE);
    for (i = 0; i < 3; i++) {           /* streaks thrown outwards */
        int a = rnd_range(0, 1023);
        polar(a - 50, radius * 3 / 4); polar(a + 50, radius * 3 / 4); polar(a + rnd_range(-20, 20), radius * rnd_range(17, 32) / 10);
        paint(0, lut_blood);
    }
    for (i = 0; i < 4; i++) {           /* stray drops */
        int a = rnd_range(0, 1023), r = radius * rnd_range(14, 30) / 10, s = radius * rnd_range(8, 24) / 100 + 8;
        int u = (fx_cos(a) * r) >> 14, v = (fx_sin(a) * r) >> 14;
        point(u - s, v - s); point(u + s, v - s / 2); point(u + s / 2, v + s); point(u - s, v + s / 2);
        paint(0, rnd() & 1 ? lut_blood : lut_blood_deep);
    }
    for (i = 0; i < 8; i++) polar(i * 128, radius * rnd_range(86, 110) / 100);    /* the pool */
    paint(0, lut_blood);
    for (i = 0; i < 8; i++) polar(i * 128 + 64, radius * rnd_range(45, 62) / 100);    /* its darker heart */
    paint(0, lut_blood_deep);
    if (surface >= SURF_LEFT && radius > 150) {         /* on a wall: drips run down */
        for (i = 0; i < 2; i++) {
            Drip *d = &drips[next_drip];
            int u = rnd_range(-radius * 2 / 3, radius * 2 / 3);
            next_drip = (next_drip + 1) % MAX_DRIPS;
            d->x = (int16_t)at[0]; d->y = (int16_t)(at[1] - radius / 3); d->z = (int16_t)at[2];
            if (surface == SURF_BACK) d->x = (int16_t)(d->x + u); else d->z = (int16_t)(d->z + u);
            d->half = (int16_t)(radius / 10 + 10);
            d->left = (int16_t)(radius * rnd_range(12, 40) / 10);
            d->speed = (int16_t)rnd_range(8, 20);
            d->surface = (uint8_t)surface;
        }
    }
}

void world_tick(void)
{
    int i;
    const uint8_t *row = background + scan_row * BG_W;
    for (i = game_ticks & 1 ? DECAL_WORK : 0; pending_count && i < DECAL_WORK; ) {  /* waiting stains, every other tick */
        const Pending *p = &pending[pending_head];
        static int at[3];
        at[0] = p->at[0]; at[1] = p->at[1]; at[2] = p->at[2];
        i += p->radius;
        pending_head = (pending_head + 1) % DECAL_QUEUE;
        pending_count--;
        blood_paint(p->surface, at, p->radius);
    }
    for (i = 0; i < BG_W; i += 2)   /* how much of the room is blood: a row a tick */
        scan_count += (row[i] >> 4) == RAMP_BLOOD;
    if (++scan_row == BG_H) { blood_cover = scan_count * 200 / (BG_W * BG_H); scan_row = scan_count = 0; }
    for (i = 0; i < MAX_DRIPS; i++) {
        Drip *d = &drips[i];
        int at[3];
        if (d->left <= 0) continue;
        at[0] = d->x; at[1] = d->y; at[2] = d->z;
        build_n = 0; build_surface = d->surface; build_at = at;
        point(-d->half, 0); point(d->half, 0); point(d->half, -d->speed - 4); point(-d->half, -d->speed - 4);
        paint(0, lut_blood_deep);
        d->y = (int16_t)(d->y - d->speed);
        d->left = (int16_t)(d->left - d->speed);
        if (d->y <= ROOM_FLOOR) d->left = 0;
        if (!(game_ticks & 7) && d->speed > 3) d->speed--;
        if (d->left < 200 && d->half > 8) d->half--;
    }
}

uint8_t *world_background(void) { return background; }

/* The first thing drawn in a frame: it also decides where in the frame
   buffer this frame's picture starts. */
void world_draw(void)
{
    vid_start((unsigned)look_x & 3);
    r_target = vid_origin;
    r_window(background + (ROOM_MARGIN_Y + look_y) * BG_W + ROOM_MARGIN_X + look_x, BG_W);
}
