; Boot code, iNES header and vectors.
.include "engine/engine.inc"

.segment "HEADER"
    .byte "NES", $1A
    .byte 2             ; 2 x 16 KiB PRG
    .byte 4             ; 4 x 8 KiB CHR
    .byte $30, $00      ; mapper 3 (CNROM), horizontal mirroring
    .res 8, 0

.segment "VECTORS"
    .addr nmi, reset, irq

.segment "CODE"
.proc reset
    sei
    cld
    ldx #$40
    stx JOY2            ; APU frame counter: no IRQ
    ldx #$FF
    txs
    inx
    stx PPUCTRL
    stx PPUMASK
    stx $4010
    bit PPUSTATUS
:   bit PPUSTATUS
    bpl :-
    txa
:   sta $00,x
    sta $0100,x
    sta $0300,x
    sta $0400,x
    sta $0500,x
    sta $0600,x
    sta $0700,x
    inx
    bne :-
    lda #$FF            ; park every sprite off screen
:   sta oam,x
    inx
    bne :-
:   bit PPUSTATUS
    bpl :-
    lda #<idle_hook
    sta nmi_hook
    lda #>idle_hook
    sta nmi_hook+1
    jsr sound_init
    jmp main
.endproc

irq:
    rti

idle_hook:
    rts
