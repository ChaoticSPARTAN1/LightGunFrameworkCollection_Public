; Zapper tracking: sync, timing kernel, position conversion, filter, trigger.
; See zapper.inc for the interface and the theory.
.include "engine/engine.inc"
.include "zapper/zapper.inc"
.include "tiles.inc"            ; PLAY_LINES

.zeropage
zap_enable:      .res 1 ; 0 = skip tracking (e.g. while rendering is off)
zap_present:     .res 1 ; 0 = no gun on the port (sensor reads "light" in vblank)
zap_valid:       .res 1
zap_lost:        .res 1
zap_x:           .res 1
zap_y:           .res 1
zap_raw_x:       .res 1 ; this frame's unfiltered reading
zap_raw_y:       .res 1
zap_k_phase:     .res 1 ; kernel result: line within the group (0-2), $FF = no light
zap_k_idx:       .res 1 ;                poll that saw the light (0-17)
zap_k_rem:       .res 1 ;                groups that were still to run
zap_cal_x:       .res 1 ; signed calibration offsets
zap_cal_y:       .res 1
zap_window:      .res 1
zap_trig:        .res 1
zap_trig_new:    .res 1
zap_trig_hold:   .res 1 ; frames the trigger has been active (saturates)
zap_trig_invert: .res 1 ; 1 = gun idles high (some clone guns)
zap_dither:      .res 1 ; position in the 6-frame stagger cycle
zap_vec:         .res 2
zap_hpos:        .res 1
zap_sum:         .res 2
zap_y1:          .res 1
zap_y2:          .res 1
zap_y3:          .res 1
zap_count:       .res 1 ; readings in the ring since the last restart
zap_n:           .res 1 ; readings being averaged (whole stagger cycles)
zap_since:       .res 1 ; frames since zap_n last changed
zap_min:         .res 1
zap_max:         .res 1
zap_traw:        .res 1
zap_trel:        .res 1 ; release debounce countdown
zap_learn:       .res 1
zap_learn_ones:  .res 1
zxw:             .res 2
zyw:             .res 2

.bss
zap_hist: .res ZAP_RING

.code
; ---------------------------------------------------------------------------
.proc zap_init
    lda #<zap_frame
    sta nmi_hook
    lda #>zap_frame
    sta nmi_hook+1
    lda #<zap_sled
    sta zap_vec
    lda #>zap_sled
    sta zap_vec+1
    lda #ZAP_WINDOW_DEFAULT
    sta zap_window
    lda #ZAP_DITHER
    sta zap_n
    lda #ZAP_LEARN_FRAMES
    sta zap_learn
    lda #0
    sta zap_learn_ones
    sta zap_valid
    sta zap_trig
    sta zap_trig_new
    sta zap_dither
    lda #1
    sta zap_enable
    ; fall through
.endproc

; Forget the averaged position; the next reading becomes the new position.
.proc zap_restart_filter
    lda #$FF
    sta zap_lost
    rts
.endproc

; ---------------------------------------------------------------------------
; The vblank hook. Entered at a fixed raster time; waits (cycle-counted) for
; the top of the picture, then runs the kernel until the gun sees light or
; the playfield ends. Leaves the raw timing in zap_k_*.
;
; Each frame the kernel starts 0-5 cycles later than the base time, a
; different amount every frame of a 6-frame cycle. The polls are 6 cycles
; apart, so over 6 frames they land on every cycle of the line, and because
; zap_process adds the known offset back, the average of 6 readings has
; 1-cycle (3-pixel) resolution instead of 6-cycle (18-pixel).
.proc zap_frame
    lda #$FF
    sta zap_k_phase
    lda zap_enable
    beq done
    lda #0
    sta zap_present
    lda ZAP_PORT                ; in vblank a real gun must be dark
    and #ZAP_LIGHT
    beq done
    inc zap_present
    ldx zap_dither
    lda zap_dnext,x
    sta zap_dither
    tax
    lda zap_sled_lo,x
    sta zap_vec
    ldx #ZAP_START_DELAY
wait:
    dex
    bne wait
    .assert >wait = >*, error, "zap_frame delay must not cross a page (timing)"
    jmp (zap_vec)
sled:                           ; entered at byte 6-k, this takes 2+k cycles
    .byte $C9, $C9, $C9, $C9, $C9, $C5, $EA
    ldx #0
    ldy #ZAP_GROUPS
    lda #ZAP_LIGHT
    jsr zap_kernel
    sta zap_k_phase
    stx zap_k_idx
    sty zap_k_rem
done:
    rts
.endproc
zap_sled = zap_frame::sled

.rodata
zap_dnext:   .byte 1, 2, 3, 4, 5, 0
zap_sled_lo: .byte <(zap_sled+6), <(zap_sled+3), <(zap_sled+5), <(zap_sled+2), <(zap_sled+4), <(zap_sled+1)
zap_ddots:   .byte 0, 9, 3, 12, 6, 15       ; the same offsets, in dots
.assert >zap_dnext = >(zap_ddots + 5), error, "dither tables must not cross a page (timing)"
.assert >zap_sled = >(zap_sled + 6), error, "zap_sled must not cross a page"

.code
; ---------------------------------------------------------------------------
; The timing kernel. Three scanlines last exactly 341 CPU cycles on NTSC, so
; the loop is three unrolled lines of 114, 114 and 113 cycles. Every poll is
; "bit port / beq" (6 cycles = 18 pixels); no branch is taken until light is
; found, so the timing does not depend on where this code sits in memory.
;
; Each line is a solid run of polls followed by its loop overhead. The start
; time is chosen so that the polls cover the visible part of the scanline and
; the overhead falls in horizontal blanking, where no light can appear: every
; on-screen poll gap is therefore the same size.
;   in:  A = ZAP_LIGHT, X = 0, Y = groups to scan
;   out: A = line within group (0-2) or $FF if no light,
;        X = poll index, Y = groups remaining
.macro ZPOLLS prefix, first, last
    .repeat (last) - (first) + 1, I
        bit ZAP_PORT
        beq .ident(.sprintf("%s%d", prefix, (first) + I))
    .endrepeat
.endmacro

.macro ZEXITS prefix, count     ; poll N lands N "inx" before the exit code
    .repeat (count) - 1, I
        .ident(.sprintf("%s%d", prefix, (count) - 1 - I)):
        inx
    .endrepeat
    .ident(.sprintf("%s0", prefix)):
.endmacro

.proc zap_kernel
line_a:                         ; 114 cycles: 18 polls + 3 + 3
    ZPOLLS "ka", 0, 17
    bit zap_k_idx               ; 3-cycle filler
    jmp line_b
    ZEXITS "ka", 18
    lda #0
    rts
line_b:                         ; 114 cycles
    ZPOLLS "kb", 0, 17
    bit zap_k_idx
    jmp line_c
    ZEXITS "kb", 18
    lda #1
    rts
line_c:                         ; 113 cycles: 17 polls + 2 + 2 + 2 + 2 + 3
    ZPOLLS "kc", 0, 16
    dey
    nop
    nop
    beq none
    jmp line_a
    ZEXITS "kc", 17
    lda #2
    rts
none:
    lda #$FF
    rts
.endproc

; Horizontal position of each poll in 2-dot units + 8, measured from the
; start of its scanline loop. A poll that sees light means the light arrived
; in the gap since the previous poll, so each entry is the middle of that
; gap: 18k dots for poll k. Poll 0 follows the blanking gap.
.rodata
zap_xtab:
    .byte 4
    .repeat 17, K
        .byte 9 * (K + 1) + 8
    .endrepeat

.code
; ---------------------------------------------------------------------------
; Convert this frame's kernel result and update zap_x/zap_y/zap_valid and
; the trigger state. Call once per frame, after wait_nmi.
.proc zap_process
    jsr read_trigger
    lda zap_k_phase
    bpl @light
    lda zap_lost
    cmp #$FF
    beq :+
    inc zap_lost
:   lda zap_lost
    cmp #ZAP_HOLD_FRAMES
    bcc :+
    lda #0
    sta zap_valid
:   rts

@light:
    ; scanline = 3 * groups elapsed + line within group
    lda #ZAP_GROUPS
    sec
    sbc zap_k_rem
    sta tmp0
    asl a
    adc tmp0
    adc zap_k_phase
    clc
    adc #ZAP_Y_BIAS
    sta zyw
    lda #0
    sta zyw+1
    lda zap_cal_y
    ldx #zyw
    jsr add_s8
    ; pixel = poll position + line-start bias + calibration
    ldx zap_k_idx
    lda zap_xtab,x
    asl a
    sta zxw
    lda #0
    rol a
    sta zxw+1
    lda zap_k_phase             ; lines 1 and 2 of a group start 1 and 2 dots late
    ldx #zxw
    jsr add_s8
    clc
    lda zxw
    adc #<(ZAP_X_BIAS - 16)
    sta zxw
    lda zxw+1
    adc #>(ZAP_X_BIAS - 16)
    sta zxw+1
    ldx zap_dither              ; undo this frame's start offset
    lda zap_ddots,x
    ldx #zxw
    jsr add_s8
    lda zap_cal_x
    ldx #zxw
    jsr add_s8
    ; a reading far outside the picture belongs to the neighbouring line
    lda zxw+1
    beq @x_done
    bmi @x_neg
    lda zxw
    cmp #<299
    bcc @x_done
    sec
    sbc #<341
    sta zxw
    lda zxw+1
    sbc #>341
    sta zxw+1
    inc zyw
    bne @x_done
    inc zyw+1
    jmp @x_done
@x_neg:
    lda zxw
    cmp #<(-43)
    bcs @x_done
    clc
    adc #<341
    sta zxw
    lda zxw+1
    adc #>341
    sta zxw+1
    lda zyw
    bne :+
    dec zyw+1
:   dec zyw
@x_done:
    lda zxw+1
    beq @x_store
    bmi :+
    lda #255
    bne @x_set
:   lda #0
    beq @x_set
@x_store:
    lda zxw
@x_set:
    sta zap_raw_x
    lda zyw+1
    beq @y_low
    bmi :+
    lda #PLAY_LINES - 1
    bne @y_set
:   lda #0
    beq @y_set
@y_low:
    lda zyw
    cmp #PLAY_LINES
    bcc @y_set
    lda #PLAY_LINES - 1
@y_set:
    sta zap_raw_y

    ; ---- filter -------------------------------------------------------
    ; A real gun's X reading is noisy (tens of pixels), its Y reading is
    ; not. X is the mean of the newest zap_n readings with the lowest and
    ; highest left out. zap_n counts whole stagger cycles: it grows by one
    ; cycle for every cycle the aim stays put (up to zap_window) and drops
    ; back to a single cycle the moment the newest cycle disagrees with the
    ; mean by more than the readings' own scatter. tools/filter_sim.py is
    ; the model this was chosen with.
    lda zap_lost
    cmp #ZAP_REACQ_FRAMES
    bcs @restart
    lda zap_raw_y
    sec
    sbc zap_y
    bcs :+
    eor #$FF
    adc #1
:   cmp #ZAP_SNAP_Y
    bcc @push
@restart:
    lda #0
    sta zap_count
    sta zap_since
    lda #ZAP_DITHER
    sta zap_n
    lda zap_raw_y
    sta zap_y1
    sta zap_y2
    sta zap_y3
@push:
    ldx zap_hpos
    inx
    cpx #ZAP_RING
    bcc :+
    ldx #0
:   stx zap_hpos
    lda zap_raw_x
    sta zap_hist,x
    lda zap_count
    cmp #ZAP_RING
    bcs :+
    inc zap_count
:   lda zap_count               ; how many readings to use
    cmp #ZAP_DITHER
    bcc @have                   ; first cycle after a restart: all of them
    lda zap_n
    cmp zap_window
    bcc :+
    lda zap_window
    sta zap_n
:   cmp zap_count               ; never more than we have, in whole cycles
    bcc @have
    beq @have
    sbc #ZAP_DITHER
    bne :-
@have:
    sta zyw
    lda #0                      ; walk back through them: sum, lowest, highest
    sta zap_sum
    sta zap_sum+1
    sta zap_max
    lda #$FF
    sta zap_min
    ldx zap_hpos
    ldy #0
@walk:
    lda zap_hist,x
    cmp zap_min
    bcs :+
    sta zap_min
:   cmp zap_max
    bcc :+
    sta zap_max
:   clc
    adc zap_sum
    sta zap_sum
    bcc :+
    inc zap_sum+1
:   dex
    bpl :+
    ldx #ZAP_RING - 1
:   iny
    cpy #ZAP_DITHER
    bne :+
    lda zap_sum                 ; the newest cycle on its own
    sta zxw
    lda zap_sum+1
    sta zxw+1
:   cpy zyw
    bne @walk
    lda zyw
    cmp #2 * ZAP_DITHER
    bcc @mean
    sec                         ; leave out the lowest and the highest
    lda zap_sum
    sbc zap_min
    sta zap_sum
    bcs :+
    dec zap_sum+1
:   sec
    lda zap_sum
    sbc zap_max
    sta zap_sum
    bcs :+
    dec zap_sum+1
:   lda zyw
    sec
    sbc #2
@mean:
    sta tmp1                    ; (sum + n/2) / n
    lsr a
    clc
    adc zap_sum
    sta tmp0
    lda zap_sum+1
    adc #0
    jsr divide
    lda tmp0
    sta zyw+1
    lda zap_count
    cmp #ZAP_DITHER
    bcc @filtered
    lda #ZAP_DITHER             ; mean of the newest cycle
    sta tmp1
    lda zxw
    clc
    adc #ZAP_DITHER / 2
    sta tmp0
    lda zxw+1
    adc #0
    jsr divide
    lda zyw
    cmp #2 * ZAP_DITHER
    bcc @steady
    lda zap_max                 ; has the aim moved? compare against the
    sec                         ; scatter of the readings (a quarter of
    sbc zap_min                 ; their range), at least ZAP_SNAP_X
    lsr a
    lsr a
    cmp #ZAP_SNAP_X
    bcs :+
    lda #ZAP_SNAP_X
:   sta tmp2
    lda tmp0
    sec
    sbc zyw+1
    bcs :+
    eor #$FF
    adc #1
:   cmp tmp2
    bcc @steady
    lda #ZAP_DITHER             ; moved: only the newest cycle counts
    sta zap_n
    lda #0
    sta zap_since
    lda tmp0
    sta zyw+1
    jmp @filtered
@steady:
    inc zap_since
    lda zap_since
    cmp #ZAP_DITHER
    bcc @filtered
    lda #0
    sta zap_since
    lda zap_n
    cmp zap_window
    bcs @filtered
    adc #ZAP_DITHER
    sta zap_n
@filtered:
    lda zyw+1
    sta zap_x

@y:
    lda zap_raw_y               ; Y is steady: a 4-frame average is plenty
    clc
    adc zap_y1
    ror a
    sta tmp0
    lda zap_y2
    clc
    adc zap_y3
    ror a
    clc
    adc tmp0
    ror a
    sta zap_y
    lda zap_y2
    sta zap_y3
    lda zap_y1
    sta zap_y2
    lda zap_raw_y
    sta zap_y1
    lda #0
    sta zap_lost
    lda #1
    sta zap_valid
    rts
.endproc

; tmp0 = (A * 256 + tmp0) / tmp1, for results that fit in 8 bits. Clobbers X.
.proc divide
    ldx #8
:   asl tmp0
    rol a
    cmp tmp1
    bcc :+
    sbc tmp1
    inc tmp0
:   dex
    bne :--
    rts
.endproc

; Add signed A to the 16-bit zero-page value at X.
.proc add_s8
    ldy #0
    cmp #$80
    bcc :+
    dey
:   clc
    adc 0,x
    sta 0,x
    tya
    adc 1,x
    sta 1,x
    rts
.endproc

; ---------------------------------------------------------------------------
; Trigger: learn the idle level at start-up (official guns idle low, some
; clones idle high), then debounce: two "down" readings in a row press it,
; ZAP_RELEASE_FRAMES "up" readings in a row release it, so a contact that
; chatters while held does not look like a string of new pulls.
.proc read_trigger
    lda ZAP_PORT
    and #ZAP_TRIG
    beq :+
    lda #1
:   eor zap_trig_invert
    sta tmp0
    lda zap_learn
    beq @run
    dec zap_learn
    lda tmp0
    clc
    adc zap_learn_ones
    sta zap_learn_ones
    lda zap_learn
    bne @idle
    lda zap_learn_ones
    cmp #ZAP_LEARN_FRAMES * 3 / 4
    bcc @idle
    lda zap_trig_invert
    eor #1
    sta zap_trig_invert
@idle:
    lda #0
    sta zap_trig
    sta zap_trig_new
    sta zap_trig_hold
    rts
@run:
    lda zap_trig
    sta tmp1
    lda tmp0
    beq @up
    ldx zap_traw                ; down now; down last frame too?
    sta zap_traw
    beq @edge
    sta zap_trig
    lda #ZAP_RELEASE_FRAMES
    sta zap_trel
    bne @edge
@up:
    sta zap_traw
    lda zap_trel
    beq :+
    dec zap_trel
    bne @edge
    lda #0
:   sta zap_trig
@edge:
    lda tmp1
    eor #1
    and zap_trig
    sta zap_trig_new
    lda zap_trig
    beq @released
    inc zap_trig_hold
    bne :+
    dec zap_trig_hold
:   rts
@released:
    sta zap_trig_hold
    rts
.endproc
