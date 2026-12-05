/* Konami Justifier light gun: Mega Drive (68000) side driver.
 *
 * HOW IT WORKS
 *   The blue gun plugs into controller port 2; the pink gun daisy-chains into
 *   the blue one. The gun's photodiode pulls the port's TH pin low when the
 *   CRT beam paints something bright in front of the barrel. With bit 7 of the
 *   port control register set, that edge reaches the Mega Drive VDP, which
 *   (a) freezes its HV counter (register 0 bit 1) and (b) raises a level-2
 *   "external" interrupt (register 11 bit 3). jus_ext_int reads the frozen
 *   counter: the high byte is the scanline, the low byte the horizontal
 *   position in 2-pixel steps. Nothing is flashed on screen; the picture just
 *   has to be bright wherever the player may aim.
 *
 *   The 32X draws on top of the Mega Drive picture but the Mega Drive VDP and
 *   its counter keep running underneath, so the 68000 must own the gun. The
 *   32X side receives one packet per frame (see JUS_PKT_* and lightgun.h).
 *
 * PORT 2 PINS (data 0xA10005, control 0xA1000B = JUS_CTRL_PLAY)
 *   TH  bit 6  in   light sensor, falling edge = light seen
 *   TR  bit 5  out  gun select: 0 = blue, 1 = pink
 *   TL  bit 4  out  0 = gun enabled, 1 = gun reset/disabled
 *   D1  bit 1  in   START, 0 = pressed
 *   D0  bit 0  in   trigger, 0 = pressed
 *
 * WHAT THE HOST PROGRAM MUST PROVIDE
 *   * Mega Drive VDP in H40 mode with the display enabled, vertical and
 *     horizontal interrupts off, and nothing else using the level-2 interrupt.
 *   * The level-2 autovector pointing at jus_ext_int (on a 32X cartridge: the
 *     jump-table entry at ROM offset 0x296) and the 68000 interrupt mask at 1
 *     or lower during the visible part of the frame.
 *   * JUS_RAM: 20 bytes of RAM.
 *   * Calls:  jus_init   once, interrupts masked, VDP already set up
 *             jus_frame  once per frame, at the start of vertical blank;
 *                        d0.b = 1 to track the pink gun on alternate frames
 *   * A bright picture. Each gun is then sampled 60 times a second (30 with
 *     two guns).
 *
 * Only what both emulators and the published reverse-engineering notes agree
 * on is relied upon; see README.md for what has been tried on real hardware.
 */

/* ---- hardware ---------------------------------------------------------- */
        .equ JUS_DATA,      0xA10005    /* port 2 data */
        .equ JUS_CTRL,      0xA1000B    /* port 2 control */
        .equ JUS_CTRL_PLAY, 0xB0        /* TH->VDP latch on, TR and TL outputs */
        .equ JUS_CTRL_ID,   0x40        /* TH output, for the ID check */
        .equ JUS_SEL_PINK,  0x20        /* TR */
        .equ JUS_DISABLE,   0x10        /* TL */
        .equ JUS_ID,        0x01        /* peripheral ID of a Justifier */
        .equ JUS_VDP_CTRL,  0xC00004
        .equ JUS_VDP_HV,    0xC00008
        .equ JUS_REG0,      0x8006      /* VDP reg 0: HV counter latch on */
        .equ JUS_REG11,     0x8B08      /* VDP reg 11: external interrupt on */

/* ---- tuning ------------------------------------------------------------ */
        .equ JUS_SETTLE,    4           /* nops between a port write and read */
        .equ JUS_RESET,     120         /* loops the gun is held in reset each frame, about 0.15 ms */

/* ---- RAM (host supplies JUS_RAM) --------------------------------------- */
        .equ jus_first,     JUS_RAM+0   /* w  HV counter at the first pulse */
        .equ jus_count,     JUS_RAM+2   /* b  pulses seen this frame */
        .equ jus_last,      JUS_RAM+3   /* b  scanline of the latest pulse */
        .equ jus_gun,       JUS_RAM+4   /* b  gun being tracked: 0 blue, 1 pink */
        .equ jus_present,   JUS_RAM+5   /* b  1 = a Justifier answered the ID check */
        .equ jus_total,     JUS_RAM+6   /* w  pulses since power-on (debug) */
        .equ jus_idval,     JUS_RAM+14  /* b  the peripheral ID last read from the port (0-15) */
        .equ jus_timer,     JUS_RAM+15  /* b  (unused) */
        .equ jus_prev_hv,   JUS_RAM+16  /* w  HV counter as read at the last vertical blank */
/* The packet jus_frame leaves for the host to pass on: */
        .equ JUS_PKT,       JUS_RAM+8
        .equ JUS_PKT_HV,    JUS_RAM+8   /* w  scanline<<8 | h-counter, first pulse */
        .equ JUS_PKT_SPAN,  JUS_RAM+10  /* w  pulses<<8 | scanline of last pulse */
        .equ JUS_PKT_STAT,  JUS_RAM+12  /* w  status bits below */
        .equ JUS_ST_TRIG_A,  0x0001     /* blue trigger held */
        .equ JUS_ST_START_A, 0x0002     /* blue START held */
        .equ JUS_ST_TRIG_B,  0x0004     /* pink trigger held (two-gun mode) */
        .equ JUS_ST_START_B, 0x0008     /* pink START held (two-gun mode) */
        .equ JUS_ST_PRESENT, 0x0100     /* a Justifier answered the ID check at start-up, or has sent light pulses since */
        .equ JUS_ST_ID_SHIFT, 9         /* bits 9-12: the raw peripheral ID (1 or 0 = Justifier, 15 = nothing, 13 = a pad) */
        .equ JUS_ST_NO_IRQ,  0x2000     /* this position came from the latched counter without an interrupt */
        .equ JUS_ST_TWO,     0x4000     /* two-gun mode was on for this frame */
        .equ JUS_ST_PINK,    0x8000     /* this packet's position is the pink gun's */
