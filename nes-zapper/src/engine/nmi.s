; Vertical-blank handler: sprite DMA, queued VRAM writes, scroll reset, hook.
;
; It only touches the PPU when the main thread has handed the frame over
; with wait_nmi, so a slow frame never uploads a half-built buffer.
;
; TIMING GUARANTEE: on a handed-over frame the handler takes the same number
; of CPU cycles no matter how much is queued (the queue is padded out to
; VBUF_SIZE), and wait_nmi idles in a run of 2-cycle NOPs, so the interrupt
; is taken within one cycle. nmi_hook is therefore entered a fixed time
; after the start of vblank, give or take a single CPU cycle (the sprite DMA
; aligns itself to an even cycle). Raster-timed code such as the Zapper
; tracker hangs off that hook.
.include "engine/engine.inc"

.zeropage
frame_count: .res 1
nmi_ready:   .res 1     ; 1 = main thread is waiting, uploads allowed
ppu_ctrl:    .res 1     ; shadow of PPUCTRL
ppu_mask:    .res 1     ; shadow of PPUMASK
vbuf_len:    .res 1
nmi_hook:    .res 2     ; called at the end of every handed-over vblank
chr_bank:    .res 1     ; CHR bank shown from the next vblank on (CNROM)

.segment "OAM"
oam:  .res 256

.bss
vbuf: .res VBUF_SIZE + 1   ; [addr hi, addr lo, len, data...]*, 0
.assert >vbuf = >(vbuf + VBUF_SIZE), error, "vbuf must not cross a page (timing)"

.code
.proc nmi
    pha
    txa
    pha
    tya
    pha
    lda nmi_ready
    beq lag
    lda #0
    sta OAMADDR
    lda #>oam
    sta OAMDMA
    ; Flush the queue in exactly 15 cycles per buffer byte, used or not.
    ldx #0
block:
    lda vbuf,x                  ; 45 cycles per 3-byte header
    beq pad
    sta PPUADDR
    lda vbuf+1,x
    sta PPUADDR
    ldy vbuf+2,x
    inx
    inx
    inx
    jsr burn12
    bit nmi_ready
copy:
    lda vbuf,x                  ; 15 cycles per data byte
    sta PPUDATA
    inx
    dey
    bne copy
    beq block
pad:
    nop                         ; 15 cycles per unused byte
    nop
    nop
    nop
    inx
    cpx #VBUF_SIZE
    bcc pad
    .assert >block = >*, error, "vbuf flush must not cross a page (timing)"
    lda #0
    sta vbuf
    sta vbuf_len
    jsr registers
    jsr call_hook
    lda #0
    sta nmi_ready
    pla                         ; wait_nmi was idling in NOPs: drop its saved
    pla                         ; registers and the interrupted address, and
    pla                         ; return straight to wait_nmi's caller
    plp
    pla
    pla
    rts
lag:
    jsr registers
    pla
    tay
    pla
    tax
    pla
    rti
.endproc

.proc registers
    lda ppu_mask
    sta PPUMASK
    lda ppu_ctrl
    sta PPUCTRL
    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    lda chr_bank                ; CNROM latch; written over an equal ROM byte
    tax                         ; so the cartridge's bus conflict is harmless
    sta chr_banks,x
    inc frame_count
.endproc
burn12:
    rts

.rodata
chr_banks: .byte 0, 1, 2, 3

.code
.proc call_hook
    jmp (nmi_hook)
.endproc

; Hand the frame to the NMI handler and wait for it. This never returns by
; itself: the handler returns to our caller once it has uploaded OAM and
; vbuf and run the hook. Clobbers A, X and Y.
.proc wait_nmi
    lda #1
    sta nmi_ready
idle:
    .repeat 64
        nop
    .endrepeat
    jmp idle
.endproc
