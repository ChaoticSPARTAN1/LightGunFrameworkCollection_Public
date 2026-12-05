/* 32X hardware registers as seen from the SH-2s. */
#ifndef MARS_H
#define MARS_H
#include <stdint.h>

#define MARS_REG16(a)    (*(volatile uint16_t *)(a))
#define MARS_REG8(a)     (*(volatile uint8_t *)(a))

#define MARS_INT_MASK    MARS_REG8(0x20004001)   /* bit 3 V, 2 H, 1 command, 0 PWM (per CPU) */
#define MARS_INT_V       0x08
#define MARS_INT_CMD     0x02
#define MARS_COMM        ((volatile uint16_t *)0x20004020)  /* 8 words shared with the 68000 */

#define MARS_PWM_CTRL    MARS_REG16(0x20004030)
#define MARS_PWM_CYCLE   MARS_REG16(0x20004032)
#define MARS_PWM_MONO    MARS_REG16(0x20004038)
#define MARS_PWM_FULL    0x8000

#define MARS_VDP_MODE    MARS_REG16(0x20004100)  /* 1 = 8-bit packed pixels */
#define MARS_VDP_SHIFT   MARS_REG16(0x20004102)
#define MARS_VDP_FBCTL   MARS_REG16(0x2000410A)
#define MARS_VDP_VBLANK  0x8000
#define MARS_VDP_FS      0x0001                  /* which frame buffer is displayed */
#define MARS_PALETTE     ((volatile uint16_t *)0x20004200)
#define MARS_FRAMEBUFFER ((volatile uint16_t *)0x24000000)

#define MARS_CLOCK       23011361                /* SH-2 clock, NTSC */

/* SH7604 divider: 32/32 signed divide in 39 cycles. */
#define SH2_DVSR         (*(volatile int32_t *)0xFFFFFF00)
#define SH2_DVDNT        (*(volatile int32_t *)0xFFFFFF04)

/* The same SDRAM address without going through this CPU's cache; use it for
   anything the two SH-2s share. */
#define UNCACHED(p)      ((__typeof__(p))((uintptr_t)(p) | 0x20000000))

#endif
