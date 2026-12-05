; Controller 1 (standard pad). Famicom expansion pads on D1 are merged in.
.include "engine/engine.inc"

.zeropage
pad:     .res 1         ; buttons held this frame (BTN_*)
pad_new: .res 1         ; buttons pressed this frame

.code
.proc input_read
    lda pad
    sta tmp0
    lda #1
    sta JOY1
    sta pad
    lsr a
    sta JOY1
:   lda JOY1
    and #$03
    cmp #$01
    rol pad
    bcc :-
    lda tmp0
    eor #$FF
    and pad
    sta pad_new
    rts
.endproc
