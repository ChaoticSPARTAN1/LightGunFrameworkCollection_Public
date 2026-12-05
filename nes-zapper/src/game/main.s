; Program entry, main loop, scene table and the controls every scene shares.
.include "game/game.inc"

.zeropage
game_debug: .res 1      ; 1 = show raw tracking numbers and markers

.bss
stats: .res 12          ; decimal digits: score[6], hits[3], shots[3]

.segment "CHR"
    .incbin "chr.bin"

.rodata
palette_data: .incbin "palette.bin"
screen_data:  .incbin "screen.nam"

; ---- scene table: add a row here (and an id in game.inc) to add a scene ----
scene_init_lo:   .lobytes cal_init,   free_init,   targets_init
scene_init_hi:   .hibytes cal_init,   free_init,   targets_init
scene_update_lo: .lobytes cal_update, free_update, targets_update
scene_update_hi: .hibytes cal_update, free_update, targets_update

.code
.proc main
    lda #<palette_data
    sta ptr0
    lda #>palette_data
    sta ptr0+1
    jsr ppu_load_palette
    lda #<screen_data
    sta ptr0
    lda #>screen_data
    sta ptr0+1
    jsr ppu_load_screen
    lda #$A5
    sta rng
    sta rng+1
    jsr zap_init
    jsr weapon_init
    jsr arsenal_init
    lda #SCENE_CAL
    jsr scene_set
    jsr ppu_on
@frame:
    jsr wait_nmi                ; returns once the Zapper has scanned the frame
    jsr input_read
    jsr sound_update
    jsr zap_process
    jsr weapon_update
    jsr arsenal_update
    jsr oam_begin
    jsr scene_run
    jsr oam_end
    jmp @frame
.endproc

; Controls shared by the play scenes, then the HUD refresh.
;   SELECT                               next fire mode
;   UP / DOWN                            next weapon
;   trigger pulled off-screen            reload (next weapon if already full)
;   START                                switch demo
;   A                                    toggle the debug read-out
;   B                                    recalibrate
;   LEFT / RIGHT                         less / more smoothing
.proc game_common
    lda pad_new
    and #BTN_SELECT
    beq :+
    jsr cycle_fire_mode
:   lda zap_trig_new
    beq :+
    lda zap_present
    beq :+
    lda zap_lost
    cmp #10
    bcc :+
    jsr arsenal_reload
:   lda pad_new
    and #BTN_UP | BTN_DOWN
    beq :+
    jsr arsenal_next
:   lda pad_new
    and #BTN_START
    beq @no_start
    lda #SCENE_TARGETS
    ldx scene_cur
    cpx #SCENE_FREE
    beq @go
    lda #SCENE_FREE
@go:
    jsr scene_set
@no_start:
    lda pad_new
    and #BTN_A
    beq :+
    lda game_debug
    eor #1
    sta game_debug
    sta hud_mode
:   lda pad_new
    and #BTN_B
    beq :+
    lda #SCENE_CAL
    jsr scene_set
:   lda pad_new
    and #BTN_RIGHT
    beq :+
    lda zap_window
    cmp #ZAP_RING
    bcs :+
    adc #ZAP_DITHER
    sta zap_window
:   lda pad_new
    and #BTN_LEFT
    beq :+
    lda zap_window
    cmp #ZAP_DITHER + 1
    bcc :+
    sbc #ZAP_DITHER
    sta zap_window
:   jmp hud_update
.endproc

.proc cycle_fire_mode
    ldx wpn_mode
    inx
    cpx #WPN_MODES
    bcc :+
    ldx #0
:   stx wpn_mode
    jsr weapon_stop
    lda #1
    sta hud_dirty
    lda #SFX_CLICK
    jmp sfx_play
.endproc

; ---- score keeping (decimal digits so the HUD needs no conversion) ---------
.proc stats_clear
    ldx #11
    lda #0
:   sta stats,x
    dex
    bpl :-
    rts
.endproc

.proc stat_shot
    ldx #11
    ldy #9
    bne bcd_inc
.endproc

.proc stat_hit                  ; one hit; A = 0: 10 points, otherwise 100
    pha
    ldx #8
    ldy #6
    jsr bcd_inc
    ldx #4
    pla
    beq :+
    dex
:   ldy #0
    ; fall through
.endproc

; Increment the digit at stats+X, carrying towards stats+Y (the field's
; most significant digit).
.proc bcd_inc
    sty tmp0
@digit:
    inc stats,x
    lda stats,x
    cmp #10
    bcc @done
    lda #0
    sta stats,x
    cpx tmp0
    beq @done
    dex
    bpl @digit
@done:
    rts
.endproc
