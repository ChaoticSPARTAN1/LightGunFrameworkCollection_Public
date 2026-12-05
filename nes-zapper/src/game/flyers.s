; Things that fly through the target range: ducks crossing the sky and clay
; discs thrown away from the player, which shrink as they go.
;
; There is one flyer at a time (a duck and a clay take turns), because a
; scanline shows only eight sprites: the reticle (2), a near target (4) and
; one flyer (2) fill it exactly.
.include "game/game.inc"

F_WAIT  = 0
F_DUCK  = 1
F_CLAY  = 2
F_BURST = 3

DUCK_SPEED = $0120      ; pixels per frame, 8.8
CLAY_VX    = $00C0
CLAY_VY    = $0280      ; upwards at launch
CLAY_DRAG  = 6          ; taken off the climb every frame
CLAY_LIFE  = 100        ; frames until it is out of sight
CLAY_Y     = 176        ; launched from the bottom of the playfield

.bss
f_state: .res 1
f_kind:  .res 1         ; what flew last
f_timer: .res 1
f_age:   .res 1
f_x:     .res 1
f_xs:    .res 1
f_y:     .res 1
f_ys:    .res 1
f_vx:    .res 2         ; signed 8.8
f_vy:    .res 2
f_size:  .res 1         ; clay: 0 = near, 2 = far

.rodata
duck_bob: .byte <-1, 0, 1, 0            ; a slow rise and fall
f_reach:  .byte 10, 8, 7                ; a pellet this close to a clay breaks it

.code
.proc flyer_init
    lda #F_WAIT
    sta f_state
    sta f_kind
    lda #90
    sta f_timer
    rts
.endproc

; A pellet at shot_x/shot_y: carry set if it brought the flyer down.
.proc flyer_hit
    ldy f_state
    cpy #F_DUCK
    beq @duck
    cpy #F_CLAY
    bne @miss
    ldy f_size
    lda f_reach,y
    bne :+
@duck:
    lda #10
:   sta tmp0
    lda shot_x
    sec
    sbc f_x
    bcs :+
    eor #$FF
    adc #1
:   cmp tmp0
    bcs @miss
    lda shot_y
    sec
    sbc f_y
    bcs :+
    eor #$FF
    adc #1
:   cmp tmp0
    bcs @miss
    lda #1                      ; a duck or a far clay: 100 points
    ldy f_state
    cpy #F_DUCK
    beq :+
    ldy f_size
    bne :+
    lda #0                      ; a clay that has only just been thrown: 10
:   pha
    jsr stat_hit
    pla
    clc
    adc #SFX_HIT                ; SFX_GOLD follows SFX_HIT
    jsr sfx_play
    lda #F_BURST
    sta f_state
    lda #0
    sta f_timer
    sec
    rts
@miss:
    clc
    rts
.endproc

; Advance and draw the flyer.
.proc flyer_tick
    lda f_state
    beq @waiting
    cmp #F_DUCK
    bne :+
    jmp duck_tick
:   cmp #F_CLAY
    bne :+
    jmp clay_tick
:   inc f_timer                 ; breaking up: two frames of four ticks each
    lda f_timer
    cmp #9
    bcc :+
    jmp flyer_gone
:   and #4
    lsr a
    clc
    adc #TILE_SHARD
    jmp draw_round
@waiting:
    dec f_timer
    bne @done
    lda #0
    sta f_age
    sta f_xs
    sta f_ys
    sta f_size
    lda f_kind
    eor #F_DUCK ^ F_CLAY
    cmp #F_CLAY
    beq @clay
    lda #F_DUCK
    sta f_kind
    sta f_state
    jsr rand                    ; a height in the sky
    and #$3F
    clc
    adc #28
    sta f_y
    ldx #8                      ; from the left, heading right
    lda #<DUCK_SPEED
    ldy #>DUCK_SPEED
    bit rng
    bpl :+
    ldx #247
    lda #<-DUCK_SPEED
    ldy #>-DUCK_SPEED
:   stx f_x
    sta f_vx
    sty f_vx+1
@done:
    rts
@clay:
    sta f_kind
    sta f_state
    lda #CLAY_Y
    sta f_y
    lda #<-CLAY_VY
    sta f_vy
    lda #>-CLAY_VY
    sta f_vy+1
    jsr rand
    and #$3F
    sta tmp0
    bit rng+1
    bpl :+
    lda #180                    ; from the right, heading left
    sec
    sbc tmp0
    sta f_x
    lda #<-CLAY_VX
    sta f_vx
    lda #>-CLAY_VX
    sta f_vx+1
    rts
:   lda tmp0
    clc
    adc #24
    sta f_x
    lda #<CLAY_VX
    sta f_vx
    lda #>CLAY_VX
    sta f_vx+1
    rts
.endproc

.proc flyer_gone
    lda #F_WAIT
    sta f_state
    jsr rand
    and #$7F
    adc #50
    sta f_timer
    rts
.endproc

.proc move_x
    clc
    lda f_xs
    adc f_vx
    sta f_xs
    lda f_x
    adc f_vx+1
    sta f_x
    rts
.endproc

.proc duck_tick
    jsr move_x
    cmp #8
    bcc flyer_gone
    cmp #248
    bcs flyer_gone
    inc f_age
    lda f_age
    and #3
    bne :+
    lda f_age
    lsr a
    lsr a
    lsr a
    lsr a
    and #3
    tax
    lda f_y
    clc
    adc duck_bob,x
    sta f_y
:   lda f_age                   ; wings up, wings down
    and #8
    lsr a
    clc
    adc #TILE_DUCK
    sta spr_tile
    lda f_y
    sec
    sbc #8
    sta spr_y
    lda f_x
    sec
    sbc #8
    sta spr_x
    lda f_vx+1
    bmi @left
    lda #3
    sta spr_attr
    jsr oam_sprite
    inc spr_tile
    inc spr_tile
    bne @second
@left:
    lda #3 | SPR_HFLIP          ; mirrored: the halves change places
    sta spr_attr
    inc spr_tile
    inc spr_tile
    jsr oam_sprite
    dec spr_tile
    dec spr_tile
@second:
    lda f_x
    sta spr_x
    jmp oam_sprite
.endproc

.proc clay_tick
    jsr move_x
    clc
    lda f_ys
    adc f_vy
    sta f_ys
    lda f_y
    adc f_vy+1
    sta f_y
    clc                         ; the climb dies away
    lda f_vy
    adc #CLAY_DRAG
    sta f_vy
    bcc :+
    inc f_vy+1
:   inc f_age
    lda f_age
    cmp #CLAY_LIFE
    bcc :+
    jmp flyer_gone
:   and #$1F                    ; every 32 frames it is a size smaller and,
    bne @show                   ; being further away, crosses the screen slower
    lda f_size
    cmp #2
    bcs @show
    inc f_size
    lda f_vx+1
    cmp #$80
    ror f_vx+1
    ror f_vx
@show:
    lda f_size
    asl a
    clc
    adc #TILE_CLAY
    ; fall through
.endproc

; A = tile of a mirrored 16x16 object, drawn at the flyer's position.
.proc draw_round
    sta spr_tile
    lda #3
    sta spr_attr
    lda f_x
    sta spr_x
    lda f_y
    sta spr_y
    jmp oam_quad
.endproc
