/* 68000 side of the 32X platform layer.
 *
 * Runs from the cartridge at 0x880800 after the 32X boot ROM and the start-up
 * block have brought both SH-2s up. It parks the Z80, gives the Mega Drive
 * VDP an empty H40 picture (the 32X draws over it), then once per frame, at
 * the start of vertical blank, reads control pad 1 and the light gun and
 * publishes them to the SH-2s through the 32X comm registers:
 *
 *   0xA15120 w  frame counter
 *   (then a command interrupt on the master SH-2 says the packet is ready)
 *   0xA15122 w  gun: scanline<<8 | h-counter of the first light pulse
 *   0xA15124 w  gun: pulses<<8 | scanline of the last pulse
 *   0xA15126 w  gun status (JUS_ST_* in src/lightgun/justifier.i)
 *   0xA15128 w  pad 1: bits 0-11 = Up Down Left Right B C A Start Z Y X Mode,
 *               bit 15 = six-button pad
 *   0xA1512A w  light pulses since power-on (debug)
 *   0xA1512C w  from the SH-2: bit 0 = also track the pink gun (the rest is the game's, for the test harness)
 *   0xA1512E w  from the SH-2: HOST_READY once it is listening
 */
        .equ COMM,        0xA15120
        .equ HOST_READY,  0x4C47        /* "LG" */
        .equ VDP_DATA,    0xC00000
        .equ VDP_CTRL,    0xC00004
        .equ PAD_DATA,    0xA10003
        .equ PAD_CTRL,    0xA10009
        .equ RAM,         0xFF0000
        .equ JUS_RAM,     RAM+0
        .equ pad_word,    RAM+28
        .equ telemetry,   RAM+0x20    /* 16 words */
        .equ mirror,      RAM+0x40    /* gun hv, span, status, pad */

        .include "justifier.i"

        .text
        .global entry
entry:                                  /* six bytes each: build.py points the vector table here */
        .word   0x4EF9                  /* 0x880800: jmp start (reset) */
        .long   start
        .word   0x4EF9                  /* 0x880806: jmp jus_ext_int (level-2 interrupt) */
        .long   jus_ext_int
        rte                             /* 0x88080C: everything else */

start:
        move.w  #0x2700,sr
        movea.l #0x00FFFE00,sp
        move.b  #0,0xA15107
1:      cmpi.l  #0x4D5F4F4B,COMM        /* "M_OK" from the master SH-2 */
        bne     1b
2:      cmpi.l  #0x535F4F4B,COMM+4      /* "S_OK" from the slave SH-2 */
        bne     2b
        move.w  #0x8003,0xA15100        /* 32X video belongs to the SH-2s */

        /* Z80 off the bus for good; PSG silent. */
        move.w  #0x100,0xA11100
        move.w  #0x100,0xA11200
        move.b  #0x9F,0xC00011
        move.b  #0xBF,0xC00011
        move.b  #0xDF,0xC00011
        move.b  #0xFF,0xC00011

        /* Mega Drive VDP: H40, display on, all planes empty, black backdrop. */
        lea     vdp_regs(pc),a0
        moveq   #(vdp_regs_end-vdp_regs)/2-1,d0
3:      move.w  (a0)+,VDP_CTRL
        dbra    d0,3b
        move.l  #0x40000000,VDP_CTRL    /* VRAM 0 */
        move.w  #0x7FFF,d0
4:      move.w  #0,VDP_DATA
        dbra    d0,4b
        move.l  #0xC0000000,VDP_CTRL    /* CRAM 0 */
        moveq   #63,d0
5:      move.w  #0,VDP_DATA
        dbra    d0,5b
        move.l  #0x40000010,VDP_CTRL    /* VSRAM 0 */
        moveq   #39,d0
6:      move.w  #0,VDP_DATA
        dbra    d0,6b
        move.w  #0x8144,VDP_CTRL        /* display on */

        move.b  #0x40,PAD_CTRL
        move.b  #0x40,PAD_DATA
        bsr     jus_init

        /* Release the SH-2s and wait until the master is listening. */
        lea     COMM,a4
        clr.l   (a4)
        clr.l   4(a4)
        clr.l   8(a4)
        clr.l   12(a4)
7:      cmpi.w  #HOST_READY,14(a4)
        bne     7b
        move.w  #0x2100,sr              /* level 2 (light gun) enabled */

frame:
1:      btst    #3,VDP_CTRL+1           /* wait for active display ... */
        bne     1b
2:      btst    #3,VDP_CTRL+1           /* ... then for vertical blank */
        beq     2b
        move.w  #0x2700,sr
        lea     COMM,a4
        move.b  13(a4),d0
        and.b   #1,d0
        bsr     jus_frame
        bsr     pad_read
        lea     COMM,a4
        move.w  JUS_PKT_HV,2(a4)
        move.w  JUS_PKT_SPAN,4(a4)
        move.w  JUS_PKT_STAT,6(a4)
        move.w  pad_word,8(a4)
        move.w  jus_total,10(a4)
        addq.w  #1,(a4)
        bset    #0,0xA15103             /* command interrupt: master SH-2 */
        /* Mirror the packet and the SH-2's telemetry words (index in the top
           four bits) into RAM, where an emulator test harness can read them. */
        move.l  2(a4),mirror
        move.l  6(a4),mirror+4
        move.w  12(a4),mirror+8         /* the SH-2's word: pink-gun switch, view turn */
        move.w  14(a4),d0
        move.w  d0,d1
        rol.w   #4,d1
        and.w   #0x000F,d1
        add.w   d1,d1
        and.w   #0x0FFF,d0
        lea     telemetry,a0
        move.w  d0,(a0,d1.w)
        move.w  #0x2100,sr
        bra     frame

/* pad_read: three- or six-button pad on port 1 -> pad_word. */
        .macro pad_th level
        move.b  #\level,(a0)
        nop
        nop
        nop
        nop
        move.b  (a0),d0
        .endm
pad_read:
        lea     PAD_DATA,a0
        moveq   #0,d1
        pad_th  0x40                    /* 1 high: C B R L D U */
        move.b  d0,d1
        and.w   #0x3F,d1
        pad_th  0x00                    /* 1 low: S A */
        move.b  d0,d2
        and.b   #0x0C,d0                /* L/R both low: a pad is plugged in */
        bne     9f
        and.w   #0x30,d2
        lsl.w   #2,d2
        or.w    d2,d1
        eor.w   #0xFF,d1
        pad_th  0x40                    /* 2 high */
        pad_th  0x00                    /* 2 low */
        pad_th  0x40                    /* 3 high */
        pad_th  0x00                    /* 3 low: D3-0 = 0 on a six-button pad */
        and.b   #0x0F,d0
        bne     8f
        pad_th  0x40                    /* 4 high: Mode X Y Z */
        not.b   d0
        and.w   #0x0F,d0
        lsl.w   #8,d0
        or.w    d0,d1
        or.w    #0x8000,d1
        pad_th  0x00                    /* 4 low */
8:      move.b  #0x40,(a0)
        move.w  d1,pad_word
        rts
9:      move.b  #0x40,(a0)
        clr.w   pad_word
        rts

vdp_regs:
        .word 0x8004, 0x8104, 0x8230, 0x832C, 0x8407, 0x857C, 0x8600, 0x8700
        .word 0x8800, 0x8900, 0x8AFF, 0x8B00, 0x8C81, 0x8D3F, 0x8E00, 0x8F02
        .word 0x9001, 0x9100, 0x9200
vdp_regs_end:

        .include "justifier.s"
