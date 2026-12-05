; Sound effects: short scripts played on three APU channels at once.
;
; An effect has up to three tracks, one each for pulse 1, the triangle and
; the noise channel; a track is a list of steps "hold these register values
; for N frames". sfx_play starts an effect (only on the channels it uses, so
; a hit chime does not cut off a gunshot); sound_update advances the tracks
; and must be called once per frame.
;
; To add an effect: write its tracks with the macros below, give it the next
; SFX_ id in engine.inc and add it to the three pointer tables (0 = unused).
.include "engine/engine.inc"

CH_PULSE = 0
CH_TRI   = 1
CH_NOISE = 2

.zeropage
snd_lo:    .res 3       ; next step of each channel's track (hi = 0: idle)
snd_hi:    .res 3
snd_timer: .res 3

; ---- step macros: 4 bytes each -----------------------------------------------
.macro TONE frames, volume, period      ; pulse, 50% duty
    .byte frames, $B0 | (volume), <(period), >(period)
.endmacro
.macro THIN frames, volume, period      ; pulse, 12.5% duty
    .byte frames, $30 | (volume), <(period), >(period)
.endmacro
.macro TRI frames, period               ; triangle (no volume control)
    .byte frames, $FF, <(period), >(period)
.endmacro
.macro NOI frames, volume, pitch        ; noise, pitch 0 (hiss) - 15 (rumble)
    .byte frames, $30 | (volume), pitch, 0
.endmacro
.macro METAL frames, volume, pitch      ; noise in its short, metallic mode
    .byte frames, $30 | (volume), $80 | (pitch), 0
.endmacro
.macro REST frames
    .byte frames, $30, 0, 0
.endmacro
.macro DONE
    .byte 0
.endmacro

.rodata
; ---- revolver: a sharp crack over a short thump ---------------------------
shot_n:   NOI 1,15,5
          NOI 1,14,7
          NOI 2,11,9
          NOI 2,8,10
          NOI 3,5,11
          NOI 4,3,12
          NOI 4,1,12
          DONE
shot_t:   TRI 1,$0C0
          TRI 1,$120
          TRI 2,$1A0
          TRI 2,$240
          DONE
; ---- machine gun: dry and short, so the bursts stay separate ---------------
burst_n:  NOI 1,15,4
          NOI 1,10,6
          NOI 1,6,8
          NOI 1,3,9
          DONE
burst_t:  TRI 1,$100
          TRI 1,$190
          TRI 1,$230
          DONE
; ---- shotgun: a long boom that rolls off ------------------------------------
boom_n:   NOI 2,15,8
          NOI 2,15,10
          NOI 3,13,11
          NOI 4,10,12
          NOI 5,7,13
          NOI 6,5,13
          NOI 8,3,14
          NOI 8,1,14
          DONE
boom_t:   TRI 2,$180
          TRI 2,$240
          TRI 3,$300
          TRI 4,$3C0
          TRI 4,$480
          DONE
; ---- targets ----------------------------------------------------------------
hit_p:    TONE 3,10,126                 ; A5, E6
          TONE 5,8,84
          TONE 4,3,84
          DONE
gold_p:   TONE 3,12,106                 ; C6 E6 G6 C7
          TONE 3,12,84
          TONE 3,12,70
          TONE 8,10,52
          TONE 6,5,52
          TONE 5,2,52
          DONE
; ---- handling ---------------------------------------------------------------
click_p:  THIN 2,8,80                   ; menu blip
          THIN 2,3,80
          DONE
open_n:   METAL 1,12,3                  ; latch, cylinder or cover coming open
          NOI 1,7,6
          NOI 2,3,8
          DONE
open_t:   TRI 1,$090
          TRI 1,$0D0
          DONE
insert_n: METAL 1,9,2                   ; a round going home
          NOI 1,4,4
          DONE
insert_t: TRI 2,$070
          DONE
close_n:  METAL 1,14,4                  ; snapped shut, ready
          NOI 1,9,7
          NOI 2,4,9
          DONE
close_t:  TRI 1,$0B0
          TRI 2,$140
          DONE
eject_p:  THIN 2,6,40                   ; brass on the ground
          THIN 2,4,34
          REST 2
          THIN 1,5,45
          THIN 2,3,38
          REST 3
          THIN 1,3,42
          DONE
belt_n:   METAL 1,7,2                   ; a belt being laid in
          REST 2
          METAL 1,7,3
          REST 2
          METAL 1,7,2
          REST 2
          METAL 1,6,3
          REST 1
          METAL 1,5,2
          DONE

;           SHOT     BURST     BOOM     HIT    GOLD    CLICK    OPEN     INSERT     CLOSE     EJECT    BELT
sfx_p_lo: .lobytes 0,      0,        0,      hit_p, gold_p, click_p, 0,      0,        0,       eject_p, 0
sfx_p_hi: .hibytes 0,      0,        0,      hit_p, gold_p, click_p, 0,      0,        0,       eject_p, 0
sfx_t_lo: .lobytes shot_t, burst_t,  boom_t, 0,     0,      0,       open_t, insert_t, close_t, 0,       0
sfx_t_hi: .hibytes shot_t, burst_t,  boom_t, 0,     0,      0,       open_t, insert_t, close_t, 0,       0
sfx_n_lo: .lobytes shot_n, burst_n,  boom_n, 0,     0,      0,       open_n, insert_n, close_n, 0,       belt_n
sfx_n_hi: .hibytes shot_n, burst_n,  boom_n, 0,     0,      0,       open_n, insert_n, close_n, 0,       belt_n

.code
.proc sound_init
    lda #$0F
    sta APUSTATUS
    lda #$08                    ; no pulse sweep
    sta $4001
    lda #0
    ldx #2
:   sta snd_hi,x
    dex
    bpl :-
    rts
.endproc

; A = SFX_* id. Clobbers A and X.
.proc sfx_play
    tax
    lda sfx_p_hi,x
    beq :+
    sta snd_hi + CH_PULSE
    lda sfx_p_lo,x
    sta snd_lo + CH_PULSE
    lda #1
    sta snd_timer + CH_PULSE
:   lda sfx_t_hi,x
    beq :+
    sta snd_hi + CH_TRI
    lda sfx_t_lo,x
    sta snd_lo + CH_TRI
    lda #1
    sta snd_timer + CH_TRI
:   lda sfx_n_hi,x
    beq :+
    sta snd_hi + CH_NOISE
    lda sfx_n_lo,x
    sta snd_lo + CH_NOISE
    lda #1
    sta snd_timer + CH_NOISE
:   rts
.endproc

; Advance every track by one frame. Clobbers A, X, Y and ptr0.
.proc sound_update
    ldx #2
@channel:
    lda snd_hi,x
    beq @next
    dec snd_timer,x
    bne @next
    sta ptr0+1
    lda snd_lo,x
    sta ptr0
    ldy #0
    lda (ptr0),y
    beq @finished
    sta snd_timer,x
    clc                         ; the track moves on by one step
    lda snd_lo,x
    adc #4
    sta snd_lo,x
    bcc :+
    inc snd_hi,x
:   cpx #CH_TRI
    beq @triangle
    bcs @noise
    iny                         ; pulse 1
    lda (ptr0),y
    sta $4000
    iny
    lda (ptr0),y
    sta $4002
    iny
    lda (ptr0),y
    ora #$08
    sta $4003
    bne @next
@triangle:
    iny
    lda (ptr0),y
    sta $4008
    iny
    lda (ptr0),y
    sta $400A
    iny
    lda (ptr0),y
    ora #$08
    sta $400B
    bne @next
@noise:
    iny
    lda (ptr0),y
    sta $400C
    iny
    lda (ptr0),y
    sta $400E
    lda #$08
    sta $400F
    bne @next
@finished:
    sta snd_hi,x                ; A = 0: idle, and silence the channel
    cpx #CH_TRI
    beq :+
    lda #$30
    bcs @quiet_noise
    sta $4000
    bne @next
@quiet_noise:
    sta $400C
    bne @next
:   lda #$80
    sta $4008
@next:
    dex
    bmi :+
    jmp @channel
:   rts
.endproc
