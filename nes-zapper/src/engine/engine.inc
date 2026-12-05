; Public interface of the engine layer. Include this from any module.
;
;   Frame flow (see game/main.s):
;     wait_nmi -> input_read -> ... -> oam_begin -> scene_run -> oam_end
;
;   wait_nmi          hand the frame to the NMI handler (OAM + vbuf upload) and wait
;   nmi_hook          routine run at a fixed raster time each vblank (see nmi.s)
;   vbuf_open         queue a nametable/palette write for the next vblank
;   oam_sprite        append an 8x16 sprite to the shadow OAM (slot 0 is left free)
;   oam_quad/oam_big  append a mirrored 16x16 / 32x32 object
;   scene_set         switch scene at the start of the next frame
;   chr_bank          8 KiB CHR bank (0-3), switched in vblank together with the sprites
.include "engine/nes.inc"

VBUF_SIZE = 80          ; bytes of queued VRAM writes per frame (headers included)

.globalzp frame_count, nmi_ready, ppu_ctrl, ppu_mask, nmi_hook, chr_bank
.globalzp tmp0, tmp1, tmp2, tmp3, ptr0
.globalzp pad, pad_new, vbuf_len, oam_pos
.globalzp spr_x, spr_y, spr_tile, spr_attr
.globalzp dec_h, dec_t, dec_o, rng
.globalzp scene_cur, scene_next
.global   oam, vbuf

.global reset, nmi, wait_nmi
.global ppu_on, ppu_load_screen, ppu_load_palette, vbuf_open
.global oam_begin, oam_end, oam_sprite, oam_quad, oam_big
.global input_read, rand, bin2dec
.global sound_init, sound_update, sfx_play
.global scene_set, scene_run

; Provided by the game: entry point and the scene tables.
.global main
.global scene_init_lo, scene_init_hi, scene_update_lo, scene_update_hi

SFX_SHOT   = 0          ; order matches the tables in sound.s
SFX_BURST  = 1
SFX_BOOM   = 2
SFX_HIT    = 3
SFX_GOLD   = 4
SFX_CLICK  = 5
SFX_OPEN   = 6
SFX_INSERT = 7
SFX_CLOSE  = 8
SFX_EJECT  = 9
SFX_BELT   = 10
SFX_NONE   = $FF
