/* Shooting-range demo: shared declarations. */
#ifndef GAME_H
#define GAME_H
#include "platform.h"
#include "render.h"
#include "lightgun.h"
#include "assets.h"

/* Fixed palette entries (see tools/gen_assets.py) */
enum { C_BLACK, C_WHITE, C_INK, C_GREY, C_YELLOW, C_ORANGE, C_RED, C_PINK,
       C_CYAN, C_GREEN, C_CREAM, C_HOLE, C_DARKRED, C_SILVER, C_SLATE, C_AMBER };
#define SHADE(ramp, shade) ((ramp) * 16 + (shade))

enum { SCENE_CALIBRATE, SCENE_FREE, SCENE_RANGE, SCENES };

/* ---- room ---- */
#define ROOM_HALF_W  FX(4.5)
#define ROOM_FLOOR   FX(-1.6)
#define ROOM_CEIL    FX(3.0)
#define ROOM_BACK    FX(22.0)
#define ROOM_NEAR    FX(1.0)
enum { SURF_FLOOR, SURF_CEIL, SURF_LEFT, SURF_RIGHT, SURF_BACK };
enum { DECAL_BLOOD, DECAL_HOLE };

extern Mat cam;                 /* world -> view */
extern int cam_pos[3];
extern unsigned game_ticks;

void world_init(void);
void world_draw(void);
void world_tick(void);
int  world_ray(int px, int py, int hit[3]);            /* surface under a pixel */
void world_to_world(const int view[3], int world[3]);  /* view space -> world */
void decal_add(int surface, const int at[3], int radius, int kind);
void decals_clear(void);
/* The room picture is wider and taller than the screen, and the screen shows
   a window of it that world_look slides: the view turns a little without the
   camera moving. Everything in 3D follows through r_centre_x/y. */
#define BG_W (SCREEN_W + 2 * ROOM_MARGIN_X)
#define BG_H (SCREEN_H + 2 * ROOM_MARGIN_Y)
#define LOOK_MAX_X 31           /* pixels the view may turn each way */
#define LOOK_MAX_Y ROOM_MARGIN_Y
extern int look_x, look_y;      /* right and down are positive */
void world_look(int x, int y);
void world_paint_begin(void);                          /* r_poly, r_mesh and r_project -> the room picture */
void world_paint_end(void);

/* ---- creatures, gibs, blood ---- */
typedef struct { int score, shots, hits, kills; } Stats;
extern Stats stats;

void actors_reset(int scene);
void actors_tick(int aim_x, int aim_y);
void actors_draw(void);
void particles_draw(void);
int  actors_probe(int *sx, int *sy);                   /* a live creature on screen: 0 none, 1 red, 2 gold */
int  actors_shoot(int px, int py, int damage);         /* 1 if a creature was hit */
void particle_add(int kind, const int at[3], int vx, int vy, int vz, int size, int life, int colour);
enum { PART_NONE, PART_BLOOD, PART_CASING, PART_DUST, PART_MEAT };

/* ---- weapons ---- */
enum { WPN_MG, WPN_REVOLVER, WPN_SHOTGUN, WEAPONS };
typedef struct {
    const char *name;
    uint8_t clip, period, pellets, spread, damage, sound, reload_ticks, kick;
} WeaponDef;
extern const WeaponDef weapon_defs[WEAPONS];
extern int weapon_current, weapon_ammo, weapon_reload, weapon_bloom;

void weapons_init(void);
void weapon_select(int weapon);
int  weapon_tick(int fire, int aim_valid, int aim_x, int aim_y);  /* 1 if a shot left the gun */
void weapon_draw(int aim_x, int aim_y);

#endif
