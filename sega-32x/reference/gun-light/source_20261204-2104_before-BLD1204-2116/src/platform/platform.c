/* 32X platform layer: video, host packets, PWM sound. See platform.h. */
#include "platform.h"
#include "mars.h"
#define ASSETS_SOUND
#include "assets.h"

#define HOST_READY 0x4C47      /* matches md_host.s */

/* ------------------------------------------------------------------ video */
static void line_table(void)
{
    volatile uint16_t *fb = MARS_FRAMEBUFFER;
    uint32_t *p = (uint32_t *)vid_pixels;
    unsigned i;
    for (i = 0; i < 256; i++) fb[i] = (uint16_t)(0x100 + (i < SCREEN_H ? i : 0) * (SCREEN_W / 2));
    for (i = 0; i < SCREEN_W * SCREEN_H / 4; i++) p[i] = 0;
}

static void swap_buffers(void)
{
    unsigned next = (MARS_VDP_FBCTL & MARS_VDP_FS) ^ 1;
    MARS_VDP_FBCTL = (uint16_t)next;
    while ((MARS_VDP_FBCTL & MARS_VDP_FS) != next) {}
}

void vid_init(void)
{
    while (!(MARS_VDP_FBCTL & MARS_VDP_VBLANK)) {}
    MARS_VDP_MODE = 1;
    MARS_VDP_SHIFT = 0;
    line_table();
    while (!(MARS_VDP_FBCTL & MARS_VDP_VBLANK)) {}
    swap_buffers();
    line_table();
}

void vid_palette(const uint16_t *colours, int first, int count)
{
    while (!(MARS_VDP_FBCTL & MARS_VDP_VBLANK)) {}
    while (count--) MARS_PALETTE[first++] = *colours++;
}

unsigned vid_idle;
uint8_t *vid_origin = vid_pixels;
static unsigned vid_shift;
static const uint16_t *vid_colours;

void vid_palette_next(const uint16_t *colours) { vid_colours = colours; }

/* In vertical blank, right after the buffers are swapped. */
static void frame_registers(void)
{
    MARS_VDP_SHIFT = (uint16_t)vid_shift;
    if (vid_colours) {
        int i;
        for (i = 0; i < 256; i++) MARS_PALETTE[i] = vid_colours[i];
        vid_colours = 0;
    }
}

void vid_start(unsigned offset)
{
    volatile uint16_t *fb = MARS_FRAMEBUFFER;
    unsigned i, line = 0x100 + (offset >> 1 & 1);
    for (i = 0; i < SCREEN_H; i++, line += SCREEN_W / 2) fb[i] = (uint16_t)line;
    vid_shift = offset & 1;
    vid_origin = vid_pixels + (offset & 3);
}

/* Frames are paced by the 68000's once-a-frame tick, which arrives just
   after vertical blank begins: swapping then is immediate and tear-free. */
void vid_flip(unsigned min_ticks)
{
    static unsigned shown;
    unsigned idle = 0, now;
    while ((unsigned)(plat_ticks - shown) < min_ticks) idle++;
    now = plat_ticks;
    vid_idle = idle;
    if (MARS_VDP_FBCTL & MARS_VDP_VBLANK) {
        swap_buffers();
        frame_registers();
        shown = now;
    } else {                            /* drawing overran: the swap waits for the next vblank */
        swap_buffers();
        while (plat_ticks == now) {}
        frame_registers();
        shown = plat_ticks;
    }
}

/* ------------------------------------------------------------------- host */
#define QUEUE 16
volatile unsigned plat_ticks;
static volatile HostPacket queue[QUEUE];
static volatile unsigned queue_in, queue_out;

/* Called by sh2_start.s when the 68000 raises its once-a-frame command
   interrupt: the packet for the frame that has just been displayed is ready. */
void irq_host(void)
{
    volatile uint16_t *comm = MARS_COMM;
    volatile HostPacket *p = &queue[queue_in % QUEUE];
    plat_ticks++;
    p->gun_hv = comm[1];
    p->gun_span = comm[2];
    p->gun_stat = comm[3];
    p->pad = comm[4];
    p->pulses = comm[5];
    if (queue_in - queue_out < QUEUE) queue_in++;
}

int host_read(HostPacket *packet)
{
    if (queue_out == queue_in) return 0;
    *packet = *(HostPacket *)&queue[queue_out % QUEUE];
    queue_out++;
    return 1;
}

void host_config(unsigned word)
{
    MARS_COMM[6] = (uint16_t)word;
}

/* ------------------------------------------------------------------ sound */
/* The master queues effect numbers; the slave mixes them into the PWM FIFO.
   Everything the two share is touched through UNCACHED(). */
#define VOICES 4
#define SOUND_QUEUE 16
static volatile uint8_t sound_queue[SOUND_QUEUE];
static volatile unsigned sound_in;
static volatile unsigned slave_ready;
static volatile unsigned music_on = 1;

void snd_music(int on) { *UNCACHED(&music_on) = (unsigned)on; }

void snd_play(int effect)
{
    volatile uint8_t *q = UNCACHED(&sound_queue[0]);
    volatile unsigned *in = UNCACHED(&sound_in);
    q[*in % SOUND_QUEUE] = (uint8_t)effect;
    *in = *in + 1;
}

void main_slave(void)
{
    static struct { const int8_t *data; unsigned left; } voice[VOICES];
    volatile uint8_t *q = UNCACHED(&sound_queue[0]);
    volatile unsigned *in = UNCACHED(&sound_in);
    const int8_t *music = (const int8_t *)ROM_DATA(DATA_MUSIC);     /* a loop, played straight from the cartridge */
    unsigned out = 0, next = 0, i, beat = 0;
    /* Two PWM cycles a sample. One cycle a sample would put the carrier at
       the sample rate, 11 kHz: a loud whistle on a real console. At twice
       that it is above what a TV speaker and most ears pass. */
    const int cycle = MARS_CLOCK / (SFX_RATE * 2);
    int last = 0;

    MARS_PWM_CTRL = 0x0185;                 /* left and right on, timer 1 */
    MARS_PWM_CYCLE = (uint16_t)cycle;
    *UNCACHED(&slave_ready) = 1;
    for (;;) {
        int mix = *UNCACHED(&music_on) ? music[beat] * 5 >> 3 : 0;
        if (++beat == MUSIC_LENGTH) beat = 0;
        while (out != *in) {                /* start queued effects */
            unsigned id = q[out++ % SOUND_QUEUE];
            if (id < SFX_COUNT) {
                voice[next].data = sfx_table[id].data;
                voice[next].left = sfx_table[id].length;
                next = (next + 1) % VOICES;
            }
        }
        for (i = 0; i < VOICES; i++)
            if (voice[i].left) { mix += *voice[i].data++; voice[i].left--; }
        mix = cycle / 2 + mix * 2;
        if (mix < 1) mix = 1;
        if (mix > cycle - 1) mix = cycle - 1;
        if (!last) last = mix;
        for (i = 0; i < 2; i++) {           /* half way from the last sample, then the sample */
            unsigned level = i ? (unsigned)mix : (unsigned)(last + mix) >> 1;
            while (MARS_PWM_MONO & MARS_PWM_FULL) {}
            MARS_PWM_MONO = (uint16_t)level;
        }
        last = mix;
    }
}

/* ------------------------------------------------------------------ start */
void plat_init(void)
{
    vid_init();
    while (!*UNCACHED(&slave_ready)) {}
    MARS_COMM[6] = 0;
    MARS_COMM[7] = HOST_READY;              /* the 68000 starts publishing */
    MARS_INT_MASK = MARS_INT_CMD;
}

void main_master(void)
{
    plat_init();
    game_main();
}

/* The compiler may emit calls to these. */
void *memcpy(void *to, const void *from, __SIZE_TYPE__ n)
{
    uint8_t *d = to; const uint8_t *s = from;
    while (n--) *d++ = *s++;
    return to;
}
void *memset(void *to, int value, __SIZE_TYPE__ n)
{
    uint8_t *d = to;
    while (n--) *d++ = (uint8_t)value;
    return to;
}
