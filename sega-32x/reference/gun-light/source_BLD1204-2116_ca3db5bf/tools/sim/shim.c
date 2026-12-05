/* Host-side wrapper round src/lightgun/lightgun.c for tools/sim_gun.py: the
   same C the console runs, driven by a modelled gun. Flat functions only, so
   the Python side needs no struct layouts. */
#include "lightgun.h"

static LgGun guns[LG_GUNS];
static LgLook look;
static LgLight light;

void sim_reset(int smooth)
{
    LgLook cleared = { 0 };
    lg_init(guns);
    guns[0].smooth = (uint8_t)smooth;
    look = cleared;
    lg_light_init(&light);
}

/* One frame the way the game runs it with the gun light on: dark_here from
   the light, the packet, then the light. dark_here: -1 = from the light,
   otherwise the LG_DARK_* value to use (a game without the light). */
void sim_measure(void) { lg_light_measure(&light, &guns[0]); }
void sim_step(int step) { lg_light_step(&light, step); }

void sim_frame(unsigned hv, unsigned span, unsigned stat, int dark_here, int use_light)
{
    LgPacket packet = { (uint16_t)hv, (uint16_t)span, (uint16_t)stat };
    guns[0].dark_here = (uint8_t)(dark_here >= 0 ? dark_here : light.hold ? LG_DARK_WAIT : LG_DARK_NO);
    lg_feed(guns, &packet);
    if (use_light) lg_light_update(&light, &guns[0]); else lg_light_rest(&light);
}

/* 0 x, 1 y, 2 radius, 3 patch, 4 whole-picture lift (none now: 0), 5 frame, 6 hold, 7 (was: failed) 0, 8 lines, 9 dark, 10 gun.leaving,
   11 gun vx, 12 gun vy (1/16 pixel a frame), 13 gone */
int sim_light(int what)
{
    switch (what) {
    case 0: return light.x;      case 1: return light.y;     case 2: return light.radius;
    case 3: return light.patch;  case 4: return 0;           case 5: return light.frame;
    case 6: return light.hold;   case 7: return 0;            case 8: return light.lines;
    case 9: return light.dark;   case 10: return guns[0].leaving; case 11: return guns[0].vx;
    case 12: return guns[0].vy;  case 13: return light.gone;     case 14: return light.solid;
    case 15: return light.step;  case 16: return light.wide ? LG_LIGHT_RIM : LG_LIGHT_RIM_FAINT;
    default: return 0;
    }
}

void sim_feed(unsigned hv, unsigned span, unsigned stat, int max_x, int max_y)
{
    LgPacket packet = { (uint16_t)hv, (uint16_t)span, (uint16_t)stat };
    lg_feed(guns, &packet);
    lg_look_update(&look, guns[0].valid, guns[0].x, guns[0].y, max_x, max_y);
}

int sim_calibrate(int x, int y) { return lg_calibrate(&guns[0], x, y); }

/* 0 x, 1 y, 2 valid, 3 lost, 4 edge, 5 raw_x, 6 raw_y, 7 look x, 8 look y,
   9 look x in 1/256, 10 look y in 1/256, 11 cal_x, 12 cal_y */
int sim_get(int what)
{
    const LgGun *g = &guns[0];
    switch (what) {
    case 0: return g->x;      case 1: return g->y;     case 2: return g->valid;
    case 3: return g->lost;   case 4: return g->edge;  case 5: return g->raw_x;
    case 6: return g->raw_y;  case 7: return look.x;   case 8: return look.y;
    case 9: return look.px;   case 10: return look.py; case 11: return g->cal_x;
    default: return g->cal_y;
    }
}

int sim_constant(int what)
{
    switch (what) {
    case 0: return LG_X_BIAS;       case 1: return LG_PARK_NEAR;   case 2: return LG_PARK_ZONE;
    case 3: return LG_LOOK_FROM_X;  case 4: return LG_LOOK_FULL_X; case 5: return LG_LOOK_FROM_Y;
    case 6: return LG_LOOK_FULL_Y;  case 7: return LG_MARGIN;      case 8: return LG_PARK_INSET;
    case 9: return LG_LIGHT_RIM;    case 10: return LG_LIGHT_BAND; case 11: return LG_LIGHT_SEARCH;
    case 12: return 4;              case 13: return LG_LIGHT_CORE;  case 14: return LG_LIGHT_AWAY;
    default: return 0;
    }
}
