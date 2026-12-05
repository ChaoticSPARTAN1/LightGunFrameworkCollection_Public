/* Konami Justifier driver, 68000 side. Interface and theory: justifier.i */

        .macro jus_settle
        .rept JUS_SETTLE
        nop
        .endr
        .endm

/* jus_identify: the standard Sega peripheral ID of whatever is in port 2
   -> jus_idval, and jus_present = 1 if it is a Justifier (ID 1; 0 when its
   trigger and START are both held). Leaves the port in ID mode: the caller
   puts it back. a0 = JUS_DATA. Trashes d0-d2. */
jus_identify:
        move.b  #JUS_CTRL_ID,JUS_CTRL   /* TH as an output */
        move.b  #0x40,(a0)
        jus_settle
        move.b  (a0),d0                 /* TH=1 */
        move.b  #0x00,(a0)
        jus_settle
        move.b  (a0),d1                 /* TH=0 */
        moveq   #0,d2
        btst    #3,d0
        bne     1f
        btst    #2,d0
        beq     2f
1:      or.b    #8,d2
2:      and.b   #3,d0
        beq     3f
        or.b    #4,d2
3:      btst    #3,d1
        bne     4f
        btst    #2,d1
        beq     5f
4:      or.b    #2,d2
5:      and.b   #3,d1
        beq     6f
        or.b    #1,d2
6:      move.b  d2,jus_idval
        cmp.b   #JUS_ID,d2
        sls     d2
        and.b   #1,d2
        move.b  d2,jus_present
        rts

/* jus_init: identify the gun, switch the port and the VDP to tracking.
   Call with interrupts masked. Trashes d0-d2/a0. */
jus_init:
        lea     JUS_DATA,a0
        bsr     jus_identify
        /* Tracking mode: reset, then enable, the blue gun. */
        clr.b   jus_gun
        clr.b   jus_count
        clr.b   jus_timer
        clr.w   jus_total
        clr.w   jus_first
        move.b  #JUS_DISABLE,(a0)
        move.b  #JUS_CTRL_PLAY,JUS_CTRL
        jus_settle
        move.b  #0,(a0)
        move.w  #JUS_REG0,JUS_VDP_CTRL
        move.w  #JUS_REG11,JUS_VDP_CTRL
        move.w  JUS_VDP_HV,jus_prev_hv
        rts

/* jus_ext_int: level-2 interrupt, one per light pulse. Keeps the first
   latched position of the frame, the scanline of the latest, and a count. */
jus_ext_int:
        move.w  d0,-(sp)
        move.w  JUS_VDP_HV,d0
        tst.b   jus_count
        bne     1f
        move.w  d0,jus_first
1:      addq.b  #1,jus_count
        bne     2f
        subq.b  #1,jus_count            /* saturate at 255 */
2:      addq.w  #1,jus_total
        lsr.w   #8,d0
        move.b  d0,jus_last
        move.w  (sp)+,d0
        rte

/* jus_frame: call at the start of vertical blank, interrupts masked.
   d0.b = 1 for two guns. Builds JUS_PKT from the frame just displayed, checks
   that a gun is there, reads the buttons and arms the gun for the next frame.
   Trashes d0-d3/a0. */
jus_frame:
        lea     JUS_DATA,a0
        move.b  d0,d3
        moveq   #0,d2
        /* If the interrupt handler saw nothing, look at the counter itself: it
           only moves when the gun latches it, so a new value is a pulse whose
           interrupt never arrived (the position of the frame's last pulse). */
        move.w  JUS_VDP_HV,d0
        tst.b   jus_count
        bne     1f
        cmp.w   jus_prev_hv,d0
        beq     1f
        move.w  d0,jus_first
        move.b  #1,jus_count
        move.w  d0,d1
        lsr.w   #8,d1
        move.b  d1,jus_last
        or.w    #JUS_ST_NO_IRQ,d2
1:      move.w  d0,jus_prev_hv
        move.w  jus_first,JUS_PKT_HV
        move.b  jus_count,JUS_PKT_SPAN
        move.b  jus_last,JUS_PKT_SPAN+1
        clr.b   jus_count
        /* Is a gun there? Light pulses say yes, for good. The ID is asked for
           once, in jus_init, and never again: on a real console the ID check
           reported a gun that was plugged in and tracking as absent, and
           asking means driving TH against the gun's own sensor line twice a
           second whenever it is dark. */
        tst.b   JUS_PKT_SPAN
        beq     3f
        move.b  #1,jus_present
3:      tst.b   jus_gun
        beq     4f
        or.w    #JUS_ST_PINK,d2
4:      tst.b   jus_present
        beq     5f
        or.w    #JUS_ST_PRESENT,d2
5:      moveq   #0,d0
        move.b  jus_idval,d0
        lsl.w   #8,d0
        add.w   d0,d0
        or.w    d0,d2
        /* Blue gun's buttons. */
        move.b  #0,(a0)
        jus_settle
        move.b  (a0),d0
        move.b  (a0),d0
        not.b   d0
        and.w   #3,d0
        or.w    d0,d2
        tst.b   d3
        beq     6f
        /* Pink gun's buttons, then swap the tracked gun. */
        or.w    #JUS_ST_TWO,d2
        move.b  #JUS_SEL_PINK,(a0)
        jus_settle
        move.b  (a0),d0
        move.b  (a0),d0
        not.b   d0
        and.w   #3,d0
        lsl.w   #2,d0
        or.w    d0,d2
        eor.b   #1,jus_gun
        bra     7f
6:      clr.b   jus_gun
7:      move.w  d2,JUS_PKT_STAT
        /* Reset, then enable, the gun to track during the coming frame. */
        move.b  jus_gun,d0
        lsl.b   #5,d0
        move.b  d0,d1
        or.b    #JUS_DISABLE,d1
        move.b  d1,(a0)
        moveq   #JUS_RESET,d1
8:      dbra    d1,8b
        move.b  d0,(a0)
        rts
