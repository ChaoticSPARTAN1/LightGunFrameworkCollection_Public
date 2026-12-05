; The arsenal: three weapons with their own ammunition, shot pattern, rate
; of fire, reload and first-person view model.
;
; To add a weapon: draw its frames in tools/weapon_art.py (they get their own
; CHR bank), add a column to the w_* tables and its sequences below, and
; bump WEAPONS in game.inc.
;
; Per frame (after weapon_update):
;     jsr arsenal_update      ; trigger -> shots, ammunition, animation
;     ...
;     @pellets:
;         jsr arsenal_pellet  ; carry clear: shot_x/shot_y is where one landed
;         bcs @none_left
;         ...
;     jsr arsenal_draw
.include "game/game.inc"
.include "weapons.inc"

ARS_X = 204             ; top-left corner of the view model
ARS_Y = 128
PHASED = $80            ; frame number flag: add the belt phase (0-3)
SEQ_END = $FF

.zeropage
ars_weapon:  .res 1
ars_reload:  .res 1     ; 1 while reloading
ars_shots:   .res 1     ; 1 on a frame the weapon fired (once per trigger event)
ars_mark:    .res 1     ; bullet-mark sprite of the current weapon
ars_reticle: .res 1     ; reticle sprite of the current weapon
ars_frame:   .res 1
ars_dx:      .res 1
ars_dy:      .res 1
ars_timer:   .res 1     ; frames left in the current animation step, 0 = idle
ars_seq:     .res 2
ars_attr:    .res 2
ars_phase:   .res 1
ars_spread:  .res 1
ars_flash:   .res 1     ; frames of muzzle flash left
ars_flash_t: .res 1     ; its first sprite tile
ars_flash_x: .res 1     ; the muzzle on screen
ars_flash_y: .res 1
shot_n:      .res 1     ; pellets still to hand out this frame
shot_x:      .res 1
shot_y:      .res 1

.bss
ars_ammo: .res WEAPONS

.rodata
;            revolver        machine gun        shotgun
w_cap:     .byte 6,           50,                2
w_period:  .byte 14,          5,                 24     ; frames between automatic shots
w_mode:    .byte WPN_SINGLE,  WPN_AUTO,          WPN_SINGLE
w_pellets: .byte 1,           1,                 7
w_spread:  .byte 0,           3,                 15     ; scatter radius (2^n - 1), 0 = none
w_sound:   .byte SFX_SHOT,    SFX_BURST,         SFX_BOOM
w_idle:    .byte WF_REV_IDLE, WF_MG_IDLE|PHASED, WF_SG_IDLE
w_fire_lo:   .lobytes rev_fire,   mg_fire,   sg_fire
w_fire_hi:   .hibytes rev_fire,   mg_fire,   sg_fire
w_reload_lo: .lobytes rev_reload, mg_reload, sg_reload
w_reload_hi: .hibytes rev_reload, mg_reload, sg_reload

; Animation steps: frame, x offset, y offset, duration in video frames, and
; the sound that starts with the step.
STEP_SIZE = 5
rev_fire:
    .byte WF_REV_COCK, 2, 3, 3, SFX_NONE
    .byte WF_REV_COCK, 4, 6, 3, SFX_NONE
    .byte WF_REV_IDLE, 2, 3, 3, SFX_NONE
    .byte SEQ_END
rev_reload:
    .byte WF_REV_EJECT, 2, 8, 4, SFX_OPEN
    .byte WF_REV_EJECT, 2, 8, 9, SFX_EJECT
    .byte WF_REV_OPEN, 2, 6, 7, SFX_NONE
    .byte WF_REV_LOADED, 2, 6, 7, SFX_INSERT
    .byte WF_REV_LOADED, 2, 6, 7, SFX_INSERT
    .byte WF_REV_LOADED, 2, 6, 7, SFX_INSERT
    .byte WF_REV_COCK, 1, 3, 6, SFX_CLOSE
    .byte SEQ_END
mg_fire:
    .byte WF_MG_IDLE|PHASED, 2, 2, 2, SFX_NONE
    .byte WF_MG_IDLE|PHASED, 1, 1, 2, SFX_NONE
    .byte SEQ_END
mg_reload:
    .byte WF_MG_OPEN, 0, 6, 14, SFX_OPEN
    .byte WF_MG_BELT, 0, 6, 14, SFX_BELT
    .byte WF_MG_BELT, 0, 6, 8, SFX_INSERT
    .byte WF_MG_IDLE|PHASED, 0, 3, 8, SFX_CLOSE
    .byte SEQ_END
sg_fire:
    .byte WF_SG_IDLE, 3, 5, 3, SFX_NONE
    .byte WF_SG_IDLE, 5, 9, 4, SFX_NONE
    .byte WF_SG_IDLE, 3, 5, 4, SFX_NONE
    .byte WF_SG_IDLE, 1, 2, 4, SFX_NONE
    .byte SEQ_END
sg_reload:
    .byte WF_SG_OPEN, 1, 4, 9, SFX_OPEN
    .byte WF_SG_EJECT, 1, 5, 9, SFX_EJECT
    .byte WF_SG_EMPTY, 1, 5, 6, SFX_NONE
    .byte WF_SG_LOAD2, 1, 5, 11, SFX_INSERT
    .byte WF_SG_LOAD1, 1, 5, 11, SFX_INSERT
    .byte WF_SG_OPEN, 1, 4, 6, SFX_NONE
    .byte WF_SG_IDLE, 1, 3, 5, SFX_CLOSE
    .byte SEQ_END

flash_dx: .byte 0, 8, 16, 0, 8, 16      ; a flash is 3 x 2 sprites
flash_dy: .byte 0, 0, 0, 16, 16, 16

cell_x:
    .repeat WEAPON_CELLS, I
        .byte ARS_X + (I .mod 6) * 8
    .endrepeat
cell_y:
    .repeat WEAPON_CELLS, I
        .byte ARS_Y - 1 + (I / 6) * 16     ; OAM y is one line early
    .endrepeat

.code
; ---------------------------------------------------------------------------
.proc arsenal_init
    ldx #WEAPONS - 1
:   lda w_cap,x
    sta ars_ammo,x
    dex
    bpl :-
    lda #WEAPON_REVOLVER
    ; fall through
.endproc

; Switch to weapon A.
.proc arsenal_select
    sta ars_weapon
    tax
    sta chr_bank                ; each weapon's sprites live in their own bank
    lda w_mode,x
    sta wpn_mode
    lda w_period,x
    sta wpn_period
    lda w_spread,x
    sta ars_spread
    txa
    asl a
    adc #TILE_RETICLE
    sta ars_reticle
    txa
    asl a
    adc #TILE_HOLE
    sta ars_mark
    lda #0
    sta ars_reload
    sta shot_n
    sta ars_shots
    sta ars_flash
    lda #1
    sta hud_dirty
    jsr weapon_stop
    ; fall through
.endproc

.proc ars_idle
    ldx ars_weapon
    lda w_idle,x
    sta ars_frame
    lda #0
    sta ars_dx
    sta ars_dy
    sta ars_timer
    rts
.endproc

.proc arsenal_next
    ldx ars_weapon
    inx
    cpx #WEAPONS
    bcc :+
    ldx #0
:   txa
    jsr arsenal_select
    lda #SFX_CLOSE
    jmp sfx_play
.endproc

; The player asked for a reload (trigger pulled off-screen). With a full
; weapon it picks the next weapon instead, so a gun alone can do everything.
.proc arsenal_reload
    lda ars_reload
    bne @done
    ldx ars_weapon
    lda ars_ammo,x
    cmp w_cap,x
    bcs arsenal_next
    bcc ars_start_reload
@done:
    rts
.endproc

.proc ars_start_reload
    lda #1
    sta ars_reload
    jsr weapon_stop
    ldx ars_weapon
    lda w_reload_lo,x
    sta ars_seq
    lda w_reload_hi,x
    sta ars_seq+1
    jmp ars_step
.endproc

; Start the next animation step, or finish the sequence.
.proc ars_step
    ldy #0
    lda (ars_seq),y
    cmp #SEQ_END
    beq @end
    sta ars_frame
    iny
    lda (ars_seq),y
    sta ars_dx
    iny
    lda (ars_seq),y
    sta ars_dy
    iny
    lda (ars_seq),y
    sta ars_timer
    iny
    lda (ars_seq),y
    pha
    lda ars_seq
    clc
    adc #STEP_SIZE
    sta ars_seq
    bcc :+
    inc ars_seq+1
:   pla
    cmp #SFX_NONE
    beq :+
    jmp sfx_play
:   rts
@end:
    ldx ars_weapon
    lda ars_reload
    beq @fired
    lda #0                      ; reload finished
    sta ars_reload
    lda w_cap,x
    sta ars_ammo,x
    jmp ars_idle
@fired:
    lda ars_ammo,x              ; empty: reload by itself
    beq ars_start_reload
    jmp ars_idle
.endproc

; ---------------------------------------------------------------------------
.proc arsenal_update
    lda #0
    sta shot_n
    sta ars_shots
    lda ars_flash
    beq :+
    dec ars_flash
:   lda ars_timer
    beq :+
    dec ars_timer
    bne :+
    jsr ars_step
:   lda ars_reload
    beq @ready
    jmp weapon_stop             ; no firing while reloading
@ready:
    lda wpn_fire
    beq @done
    lda zap_valid
    beq @done
    ldx ars_weapon
    lda ars_ammo,x
    bne :+
    jmp ars_start_reload
:   dec ars_ammo,x
    lda w_pellets,x
    sta shot_n
    inc ars_shots
    inc ars_phase
    lda w_fire_lo,x
    sta ars_seq
    lda w_fire_hi,x
    sta ars_seq+1
    txa                         ; which muzzle: the shotgun's second shell
    tay                         ; comes from the other barrel
    cpx #WEAPON_SHOTGUN
    bne :+
    lda ars_ammo,x
    bne :+
    iny
:   lda w_muzzle_x,y
    clc
    adc #ARS_X - FLASH_AT_X
    sta ars_flash_x
    lda w_muzzle_y,y
    clc
    adc #ARS_Y - 1 - FLASH_AT_Y
    sta ars_flash_y
    jsr rand                    ; a different flash every shot
    and #FLASH_VARIANTS - 1
    sta tmp0
    asl a
    adc tmp0
    asl a
    asl a
    adc #TILE_FLASH
    sta ars_flash_t
    lda #3
    sta ars_flash
    ldx ars_weapon
    lda ars_ammo,x
    bne :+
    jsr weapon_stop             ; that was the last round
    ldx ars_weapon
:   lda w_sound,x
    pha
    jsr ars_step
    pla
    jmp sfx_play
@done:
    rts
.endproc

; Hand out one pellet of this frame's shot: carry clear and its position in
; shot_x/shot_y, or carry set when there are none left. A pellet scattered
; off the playfield is dropped.
.proc arsenal_pellet
@again:
    lda shot_n
    beq @none
    dec shot_n
    lda zap_x
    sta shot_x
    lda zap_y
    sta shot_y
    lda ars_spread
    beq @ok
    jsr scatter
    bmi @left
    clc
    adc zap_x
    bcs @again
    bcc @x_ok
@left:
    clc
    adc zap_x
    bcc @again
@x_ok:
    sta shot_x
    jsr scatter
    bmi @up
    clc
    adc zap_y
    bcs @again
    bcc @y_ok
@up:
    clc
    adc zap_y
    bcc @again
@y_ok:
    cmp #PLAY_LINES
    bcs @again
    sta shot_y
@ok:
    clc
    rts
@none:
    sec
    rts
.endproc

; A = random signed offset within +-ars_spread, denser towards the middle.
.proc scatter
    jsr rand
    pha
    and ars_spread
    sta tmp3
    pla
    lsr a
    lsr a
    lsr a
    lsr a
    and ars_spread
    clc
    adc tmp3
    sec
    sbc ars_spread
    rts
.endproc

; ---------------------------------------------------------------------------
; Draw the view model. Call before anything that may lose sprites to the
; eight-per-scanline limit (the weapon should win). Writes the sprite list
; directly: this runs every frame and frame time is short when the tracker
; has had to scan the whole playfield.
.proc arsenal_draw
    lda ars_frame
    bpl :+
    and #$7F
    sta tmp0
    lda ars_phase
    and #3
    clc
    adc tmp0
:   tax
    lda wf_lo,x
    sta ptr0
    clc
    adc #WEAPON_CELLS
    sta ars_attr
    lda wf_hi,x
    sta ptr0+1
    adc #0
    sta ars_attr+1
    ldx oam_pos
    beq @done
    ldy #WEAPON_CELLS - 1
@cell:
    lda (ptr0),y
    beq @skip
    sta oam+1,x
    lda (ars_attr),y
    sta oam+2,x
    lda cell_x,y
    clc
    adc ars_dx
    sta oam+3,x
    lda cell_y,y
    clc
    adc ars_dy
    sta oam,x
    inx
    inx
    inx
    inx
    beq @full
@skip:
    dey
    bpl @cell
@full:
    stx oam_pos
    jmp draw_flash              ; after the weapon, so it never covers it
@done:
    rts
.endproc

; The muzzle flash: two frames of burst, then one of ember. Drawn after the
; weapon, so it shows behind it: only the part that sticks out past the gun's
; outline is seen.
.proc draw_flash
    lda ars_flash
    beq @done
    ldx oam_pos
    beq @done
    cmp #1
    beq @ember
    ldy #5
@part:
    lda ars_flash_y
    clc
    adc flash_dy,y
    clc
    adc ars_dy
    sta oam,x
    tya
    asl a
    adc ars_flash_t
    sta oam+1,x
    lda #3
    sta oam+2,x
    lda ars_flash_x
    clc
    adc flash_dx,y
    clc
    adc ars_dx
    sta oam+3,x
    inx
    inx
    inx
    inx
    beq @full
    dey
    bpl @part
@full:
    stx oam_pos
@done:
    rts
@ember:
    lda ars_flash_t             ; one of the two embers, centred on the muzzle
    and #4
    clc
    adc #TILE_EMBER
    sta spr_tile
    lda #3
    sta spr_attr
    lda ars_flash_y
    clc
    adc #FLASH_AT_Y - 7
    sta spr_y
    lda ars_flash_x
    clc
    adc #FLASH_AT_X - 8
    sta spr_x
    jsr oam_sprite
    inc spr_tile
    inc spr_tile
    lda spr_x
    clc
    adc #8
    sta spr_x
    jmp oam_sprite
.endproc
