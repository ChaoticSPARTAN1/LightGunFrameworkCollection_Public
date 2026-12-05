; Shared visuals: the aim reticle and bullet impacts.
.include "game/game.inc"

IMPACTS = 8

.zeropage
imp_next: .res 1
imp_life: .res 1        ; frames an impact stays on screen, 0 = until overwritten
fx_i:     .res 1

.bss
imp_x:   .res IMPACTS
imp_y:   .res IMPACTS
imp_age: .res IMPACTS   ; 0 = unused
imp_tile: .res IMPACTS  ; the mark it leaves

.code
.proc fx_reset
    ldx #IMPACTS - 1
    lda #0
:   sta imp_age,x
    dex
    bpl :-
    sta imp_next
    rts
.endproc

; Leave a mark where a pellet landed (shot_x, shot_y), shaped for the weapon.
.proc fx_add_impact
    ldx imp_next
    lda ars_mark
    sta imp_tile,x
    lda shot_x
    sta imp_x,x
    lda shot_y
    sta imp_y,x
    lda #1
    sta imp_age,x
    inx
    cpx #IMPACTS
    bcc :+
    ldx #0
:   stx imp_next
    rts
.endproc

; Draw the reticle at the tracked aim point. In debug mode draw what the
; reference video shows instead: a ring at the average, a cross at the raw
; reading.
.proc fx_draw_aim
    lda zap_valid
    beq @done
    lda zap_x
    sta spr_x
    lda zap_y
    sta spr_y
    lda game_debug
    bne @debug
    lda ars_reticle
    sta spr_tile
    lda #0
    sta spr_attr
    jmp oam_quad
@debug:
    lda #TILE_RING
    sta spr_tile
    lda #3
    sta spr_attr
    jsr oam_quad
    lda zap_lost
    bne @done
    lda zap_raw_x
    sec
    sbc #4
    bcc @done
    sta spr_x
    lda zap_raw_y
    sbc #4
    bcc @done
    sta spr_y
    lda #TILE_RAWCROSS
    sta spr_tile
    lda #0
    sta spr_attr
    jmp oam_sprite
@done:
    rts
.endproc

; Age and draw the impacts: a two-step spark, then a bullet mark.
.proc fx_draw_impacts
    ldy oam_pos                 ; written straight into the sprite list: this
    beq @done                   ; loop runs for every mark, every frame
    ldx #IMPACTS - 1
@loop:
    lda imp_age,x
    beq @next
    cmp #$FF
    beq :+
    inc imp_age,x
:   lda imp_life
    beq @alive
    cmp imp_age,x
    bcs @alive
    lda #0
    sta imp_age,x
    beq @next
@alive:
    lda imp_x,x
    sec
    sbc #4
    bcc @next
    sta oam+3,y
    lda imp_y,x
    sbc #5                      ; sprites appear one line below their Y
    bcc @next
    sta oam,y
    lda imp_age,x
    cmp #9
    bcs @mark
    cmp #5                      ; a spark first, in the flame palette
    lda #TILE_SPARK0
    bcc :+
    lda #TILE_SPARK1
:   sta oam+1,y
    lda #3
    bne @attr
@mark:
    lda imp_tile,x
    sta oam+1,y
    lda #2                      ; steel palette: black and grey
@attr:
    sta oam+2,y
    iny
    iny
    iny
    iny
    beq @full
@next:
    dex
    bpl @loop
@full:
    sty oam_pos
@done:
    rts
.endproc
