; Heads-up display: three text rows under the playfield, refreshed through
; the vblank write queue (one row per frame, so it never costs much time).
;   row 25  scene title and fire mode      (redrawn when hud_dirty is set)
;   row 26/27  chosen by hud_mode          (redrawn alternately every frame)
.include "game/game.inc"

HUD_COLS  = 30
ROW_TITLE = $2000 + (HUD_ROW + 1) * 32 + 1
ROW_A     = ROW_TITLE + 32
ROW_B     = ROW_TITLE + 64

.zeropage
hud_mode:  .res 1
hud_dirty: .res 1
hud_title: .res 1       ; index into hud_titles (= scene id)
hud_phase: .res 1
hud_base:  .res 1
hud_tpl:   .res 1

.macro HUDSTR text
    .assert .strlen(text) <= HUD_COLS, error, "HUD string too long"
    .byte text
    .res HUD_COLS - .strlen(text), ' '
.endmacro

.rodata
hud_rows:                                    ; two rows per hud_mode
    HUDSTR "SC 000000 HIT 000 SH 000 AM 00"
    HUDSTR "AIM X000 Y000   TRIG -  LOCK -"
    HUDSTR "RAW X000 Y000 I00 P0  HOLD 000"
    HUDSTR "AVG X000 Y000 N00  CAL 00 00"
    HUDSTR "SHOOT THE CENTER OF THE TARGET"
    HUDSTR "START SKIP    SELECT FIRE MODE"
hud_row_offset:
    .byte 0, 30, 60, 90, 120, 150
hud_titles:                                  ; 16 characters each
    .byte "CALIBRATION     "
    .byte "FREE AIM        "
    .byte "TARGET RANGE    "
hud_fire:
    .byte "FIRE "
hud_modes:                                   ; 9 characters each
    .byte "SINGLE   "
    .byte "FULL AUTO"
    .byte "SEMI+AUTO"
hex_digits:
    .byte "0123456789ABCDEF"

.code
.proc hud_update
    lda hud_dirty
    beq @dynamic
    lda #>ROW_TITLE
    ldx #<ROW_TITLE
    ldy #HUD_COLS
    jsr vbuf_open
    bcs @busy
    lda hud_title
    asl a
    asl a
    asl a
    asl a
    tay
    lda #16
    sta tmp0
:   lda hud_titles,y
    sta vbuf,x
    inx
    iny
    dec tmp0
    bne :-
    ldy #0
:   lda hud_fire,y
    sta vbuf,x
    inx
    iny
    cpy #5
    bne :-
    lda wpn_mode
    asl a
    asl a
    asl a
    adc wpn_mode
    tay
    lda #9
    sta tmp0
:   lda hud_modes,y
    sta vbuf,x
    inx
    iny
    dec tmp0
    bne :-
    lda #0
    sta hud_dirty
@busy:
    rts

@dynamic:
    inc hud_phase
    lda hud_phase
    and #1
    sta tmp2
    lda hud_mode
    asl a
    ora tmp2
    sta hud_tpl
    ldx #<ROW_A
    lda tmp2
    beq :+
    ldx #<ROW_B
:   lda #>ROW_A
    ldy #HUD_COLS
    jsr vbuf_open
    bcs @busy
    stx hud_base
    ldy hud_tpl
    lda hud_row_offset,y
    tay
    lda #HUD_COLS
    sta tmp0
:   lda hud_rows,y
    sta vbuf,x
    inx
    iny
    dec tmp0
    bne :-
    lda hud_tpl
    beq @stats
    cmp #2
    bcc @aim
    beq @raw
    cmp #3
    beq @avg
    rts

@stats:                         ; score at 3, hits at 14, shots at 21, ammo at 28
    lda hud_base
    clc
    adc #3
    tax
    ldy #0
@field:
    lda stats,y
    ora #'0'
    sta vbuf,x
    inx
    iny
    cpy #6
    beq @gap5
    cpy #9
    beq @gap4
    cpy #12
    bne @field
    ldx ars_weapon
    lda ars_ammo,x
    ldy #28
    jmp put_dec2
@gap5:
    inx
@gap4:
    inx
    inx
    inx
    inx
    bne @field

@aim:
    lda zap_x
    ldy #5
    jsr put_dec3
    lda zap_y
    ldy #10
    jsr put_dec3
    lda zap_trig
    ldy #21
    jsr put_flag
    lda zap_valid
    ldy #29
    jmp put_flag

@raw:
    lda zap_raw_x
    ldy #5
    jsr put_dec3
    lda zap_raw_y
    ldy #10
    jsr put_dec3
    lda zap_k_idx
    ldy #15
    jsr put_dec2
    lda zap_k_phase
    and #3
    ora #'0'
    ldy #19
    jsr put_char
    lda zap_trig_hold
    ldy #27
    jmp put_dec3

@avg:
    lda zap_x
    ldy #5
    jsr put_dec3
    lda zap_y
    ldy #10
    jsr put_dec3
    lda zap_window
    ldy #15
    jsr put_dec2
    lda zap_cal_x
    ldy #23
    jsr put_hex
    lda zap_cal_y
    ldy #26
    jmp put_hex
.endproc

; ---- field writers: A = value, Y = column within the open row ---------------
.proc put_dec3
    sty tmp3
    jsr bin2dec
    jsr column
    lda dec_h
    sta vbuf,x
    lda dec_t
    sta vbuf+1,x
    lda dec_o
    sta vbuf+2,x
    rts
.endproc

.proc put_dec2
    sty tmp3
    jsr bin2dec
    jsr column
    lda dec_t
    sta vbuf,x
    lda dec_o
    sta vbuf+1,x
    rts
.endproc

.proc put_hex
    sty tmp3
    pha
    jsr column
    pla
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    tay
    lda hex_digits,y
    sta vbuf,x
    pla
    and #$0F
    tay
    lda hex_digits,y
    sta vbuf+1,x
    rts
.endproc

.proc put_flag
    cmp #0
    beq :+
    lda #'*'
    bne put_char
:   lda #'-'
    ; fall through
.endproc

.proc put_char
    sty tmp3
    pha
    jsr column
    pla
    sta vbuf,x
    rts
.endproc

.proc column                    ; X = vbuf index of column tmp3
    lda tmp3
    clc
    adc hud_base
    tax
    rts
.endproc
