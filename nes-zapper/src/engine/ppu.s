; PPU helpers: bulk loads (rendering off) and the per-frame VRAM write queue.
.include "engine/engine.inc"

.code
; Turn on NMI and rendering. Background tiles at $0000, 8x16 sprites.
.proc ppu_on
    lda #$1E
    sta ppu_mask
    lda #$A8
    sta ppu_ctrl
    sta PPUCTRL
    rts
.endproc

; Copy a 1024-byte nametable + attribute image at ptr0 to $2000.
; Rendering must be off.
.proc ppu_load_screen
    lda #$20
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #4
    ldy #0
:   lda (ptr0),y
    sta PPUDATA
    iny
    bne :-
    inc ptr0+1
    dex
    bne :-
    rts
.endproc

; Copy 32 palette bytes at ptr0 to $3F00. Rendering must be off.
.proc ppu_load_palette
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    tay
:   lda (ptr0),y
    sta PPUDATA
    iny
    cpy #32
    bne :-
    lda #$3F            ; park the address so the backdrop is not palette data
    sta PPUADDR
    lda #$00
    sta PPUADDR
    sta PPUADDR
    sta PPUADDR
    rts
.endproc

; Queue a horizontal run of bytes for the next vblank.
;   in:  A = address high, X = address low, Y = length
;   out: carry clear, X = index into vbuf where the caller stores Y bytes
;        carry set if the queue is full this frame (nothing queued)
.proc vbuf_open
    sta tmp0
    sty tmp1
    tya
    clc
    adc vbuf_len
    adc #4
    cmp #VBUF_SIZE + 1
    bcs @full
    ldy vbuf_len
    lda tmp0
    sta vbuf,y
    txa
    sta vbuf+1,y
    lda tmp1
    sta vbuf+2,y
    tya
    clc
    adc #3
    tax
    adc tmp1
    sta vbuf_len
    tay
    lda #0
    sta vbuf,y
    clc
@full:
    rts
.endproc
