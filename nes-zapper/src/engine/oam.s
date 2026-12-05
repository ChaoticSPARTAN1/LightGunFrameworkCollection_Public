; Shadow-OAM sprite list. Slot 0 is never used, so a game can claim it for
; sprite-0 hit effects.
.include "engine/engine.inc"

.zeropage
oam_pos:  .res 1        ; next free byte in oam (0 = full)
oam_mark: .res 1        ; where last frame's list ended
spr_x:    .res 1
spr_y:    .res 1
spr_tile: .res 1
spr_attr: .res 1

.code
.proc oam_begin
    lda #4
    sta oam_pos
    rts
.endproc

; Hide whatever last frame drew beyond this frame's list.
.proc oam_end
    ldx oam_pos
    beq @store
    lda #$FF
@loop:
    cpx oam_mark
    bcs @store
    sta oam,x
    inx
    inx
    inx
    inx
    bne @loop
@store:
    lda oam_pos
    bne :+
    lda #$FC
:   sta oam_mark
    rts
.endproc

; Append one 8x16 sprite. spr_x/spr_y = top-left pixel. Preserves Y.
.proc oam_sprite
    ldx oam_pos
    beq @full
    lda spr_y
    sec
    sbc #1
    sta oam,x
    lda spr_tile
    sta oam+1,x
    lda spr_attr
    sta oam+2,x
    lda spr_x
    sta oam+3,x
    inx
    inx
    inx
    inx
    stx oam_pos
@full:
    rts
.endproc

; Append a 16x16 object: one sprite (its left half) and its mirror image.
; spr_x/spr_y = centre, spr_attr = palette. Parts that would leave the top
; or left edge are dropped instead of wrapping.
.proc oam_quad
    lda spr_x
    sta tmp0
    lda spr_y
    sta tmp1
    sec
    sbc #8
    bcc @done
    sta spr_y
    lda tmp0
    sec
    sbc #8
    bcc :+
    sta spr_x
    jsr oam_sprite
:   lda tmp0
    sta spr_x
    lda spr_attr
    pha
    ora #SPR_HFLIP
    sta spr_attr
    jsr oam_sprite
    pla
    sta spr_attr
@done:
    lda tmp0
    sta spr_x
    lda tmp1
    sta spr_y
    rts
.endproc

; Append a 32x32 object: two sprites (its top-left quarter, tiles spr_tile
; and spr_tile+2) mirrored four ways. spr_x/spr_y = centre. No clipping:
; keep the centre at least 16 pixels inside the screen.
.proc oam_big
    ldx oam_pos
    bne :+
    rts
:   cpx #$E1                    ; room for all eight parts?
    bcc :+
    jmp oam_big_partial
:
    ; Unrolled: every value is shared by two or four of the parts.
    lda spr_y
    sec
    sbc #17
    .repeat 4, i
    sta oam + i * 4,x
    .endrepeat
    adc #15                     ; carry is set: + 16
    .repeat 4, i
    sta oam + 16 + i * 4,x
    .endrepeat
    lda spr_tile                ; outer columns, then the inner ones
    sta oam + 1,x
    sta oam + 13,x
    sta oam + 17,x
    sta oam + 29,x
    clc
    adc #2
    sta oam + 5,x
    sta oam + 9,x
    sta oam + 21,x
    sta oam + 25,x
    lda spr_attr
    sta oam + 2,x
    sta oam + 6,x
    ora #SPR_HFLIP
    sta oam + 10,x
    sta oam + 14,x
    ora #SPR_VFLIP
    sta oam + 26,x
    sta oam + 30,x
    and #<~SPR_HFLIP
    sta oam + 18,x
    sta oam + 22,x
    lda spr_x
    sec
    sbc #16
    .repeat 4, i
    sta oam + 3 + i * 4,x
    sta oam + 19 + i * 4,x
    .if i < 3
    clc
    adc #8
    .endif
    .endrepeat
    txa
    clc
    adc #32
    sta oam_pos
    rts
.endproc

; The same, part by part, for when the sprite list is nearly full.
.proc oam_big_partial
    ldy #7
@part:
    lda spr_y
    clc
    adc big_dy,y
    sta oam,x
    lda spr_tile
    clc
    adc big_tile,y
    sta oam+1,x
    lda spr_attr
    ora big_flip,y
    sta oam+2,x
    lda spr_x
    clc
    adc big_dx,y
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
    rts
.endproc

.rodata
big_dx:   .byte <-16, <-8, 0, 8, <-16, <-8, 0, 8
big_dy:   .byte <-17, <-17, <-17, <-17, <-1, <-1, <-1, <-1
big_tile: .byte 0, 2, 2, 0, 0, 2, 2, 0
big_flip: .byte 0, 0, SPR_HFLIP, SPR_HFLIP
          .byte SPR_VFLIP, SPR_VFLIP, SPR_HFLIP | SPR_VFLIP, SPR_HFLIP | SPR_VFLIP
