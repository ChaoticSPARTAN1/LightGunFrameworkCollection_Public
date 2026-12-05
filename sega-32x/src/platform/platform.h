/* Small reusable 32X platform layer (SH-2 side).
 *
 *   video    320x224, 8-bit packed pixels, double buffered
 *   host     once-a-frame packets from the 68000 (pad + light gun), queued by
 *            an interrupt so none is lost when a frame takes longer to draw
 *   sound    PWM: four effect voices and a looping tune, mixed by the slave SH-2
 *
 * The 68000 half is md_host.s; start-up is sh2_start.s. A program supplies
 * game_main() and nothing else.
 */
#ifndef PLATFORM_H
#define PLATFORM_H
#include <stdint.h>

#define SCREEN_W 320
#define SCREEN_H 224

/* ---- video ---- */
void vid_init(void);
void vid_palette(const uint16_t *colours, int first, int count);    /* now: waits for vertical blank */
void vid_palette_next(const uint16_t *colours);     /* all 256, together with the next frame shown: no waiting */
void vid_flip(unsigned min_ticks);       /* show the drawn frame for at least this many vblanks */
extern unsigned vid_idle;                /* spare time in the last frame (loop count, for profiling) */
#define vid_pixels ((uint8_t *)0x24000200) /* the buffer being drawn */
/* The picture may start 0-3 bytes into the buffer, so that a screenful copied
   out of a wider picture can always go long word to long word (the SH-2 reads
   long words only from multiples of four). vid_start sets that for the frame
   about to be drawn: the line table takes the even part, the VDP's one-pixel
   screen shift the odd part, applied when the frame is shown. Row y of the
   picture is then at vid_origin + y*SCREEN_W. */
extern uint8_t *vid_origin;
void vid_start(unsigned offset);

/* ---- host packets ---- */
typedef struct {
    uint16_t gun_hv;      /* scanline<<8 | h-counter at the first light pulse */
    uint16_t gun_span;    /* pulses<<8 | scanline of the last pulse */
    uint16_t gun_stat;    /* JUS_ST_* bits, see lightgun.h */
    uint16_t pad;         /* PAD_* bits */
    uint16_t pulses;      /* light pulses since power-on */
} HostPacket;

#define PAD_UP    0x0001
#define PAD_DOWN  0x0002
#define PAD_LEFT  0x0004
#define PAD_RIGHT 0x0008
#define PAD_B     0x0010
#define PAD_C     0x0020
#define PAD_A     0x0040
#define PAD_START 0x0080
#define PAD_Z     0x0100
#define PAD_Y     0x0200
#define PAD_X     0x0400
#define PAD_MODE  0x0800
#define PAD_SIX   0x8000

extern volatile unsigned plat_ticks;     /* frames (68000 packets) since start-up */
int  host_read(HostPacket *packet);      /* next queued packet; 0 when none is waiting */
void host_config(unsigned word);         /* bit 0: track the pink gun as well */

/* ---- sound ---- */
void snd_play(int effect);               /* SFX_* from the generated assets */
void snd_music(int on);                  /* the looping tune, on by default */

void plat_init(void);
void game_main(void);

#endif
