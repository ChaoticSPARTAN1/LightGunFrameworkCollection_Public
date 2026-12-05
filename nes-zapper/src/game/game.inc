; Shared declarations for the demo game layer.
.include "engine/engine.inc"
.include "zapper/zapper.inc"
.include "tiles.inc"

; Scene ids: order matches the tables in main.s.
SCENE_CAL     = 0
SCENE_FREE    = 1
SCENE_TARGETS = 2

WEAPON_REVOLVER = 0     ; order matches the tables in arsenal.s and the CHR banks
WEAPON_MG       = 1
WEAPON_SHOTGUN  = 2
WEAPONS         = 3

HUD_NORMAL  = 0         ; score / aim read-out
HUD_DEBUG   = 1         ; raw tracking numbers, like the reference video
HUD_MESSAGE = 2         ; two lines of instructions

.globalzp hud_mode, hud_dirty, hud_title, game_debug, imp_life
.global   stats
.globalzp ars_weapon, ars_reload, ars_shots, ars_mark, ars_reticle, shot_x, shot_y
.global   ars_ammo
.global   game_common, cycle_fire_mode, stats_clear, stat_shot, stat_hit
.global   hud_update
.global   fx_reset, fx_add_impact, fx_draw_aim, fx_draw_impacts
.global   arsenal_init, arsenal_select, arsenal_next, arsenal_reload
.global   arsenal_update, arsenal_pellet, arsenal_draw
.global   flyer_init, flyer_hit, flyer_tick
.global   cal_init, cal_update, free_init, free_update, targets_init, targets_update
