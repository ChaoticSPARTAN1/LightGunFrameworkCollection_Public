; Small shared helpers: scratch registers, random numbers, decimal output.
.include "engine/engine.inc"

.zeropage
tmp0:  .res 1
tmp1:  .res 1
tmp2:  .res 1
tmp3:  .res 1
ptr0:  .res 2
rng:   .res 2           ; must never be zero
dec_h: .res 1           ; bin2dec result as ASCII digits
dec_t: .res 1
dec_o: .res 1

.code
; 16-bit LFSR, returns 8 fresh bits in A. Clobbers Y, preserves X.
.proc rand
    ldy #8
    lda rng
:   asl a
    rol rng+1
    bcc :+
    eor #$39
:   dey
    bne :--
    sta rng
    cmp #0
    rts
.endproc

; A -> three ASCII digits in dec_h, dec_t, dec_o. Clobbers X.
.proc bin2dec
    ldx #'0' - 1
    sec
:   inx
    sbc #100
    bcs :-
    adc #100
    stx dec_h
    ldx #'0' - 1
    sec
:   inx
    sbc #10
    bcs :-
    adc #10
    stx dec_t
    ora #'0'
    sta dec_o
    rts
.endproc
