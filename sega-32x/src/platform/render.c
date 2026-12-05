/* Software renderer. See render.h. */
#include "render.h"
#include "platform.h"
#include "mars.h"
#define ASSETS_FONT
#define ASSETS_SINE
#include "assets.h"

/* ------------------------------------------------------------------ maths */
int fx_sin(int angle) { return asset_sine[angle & 1023]; }

int fx_div(int a, int b)
{
    if (!b) return a < 0 ? -0x7fffffff : 0x7fffffff;
    SH2_DVSR = b;
    SH2_DVDNT = a;
    return SH2_DVDNT;
}

static unsigned rnd_state = 0x2545F491u;
unsigned rnd(void)
{
    rnd_state ^= rnd_state << 13;
    rnd_state ^= rnd_state >> 17;
    rnd_state ^= rnd_state << 5;
    return rnd_state;
}
int rnd_range(int lo, int hi) { return lo + (int)((rnd() >> 8) % (unsigned)(hi - lo + 1)); }

/* The SH-2 shifts one bit at a time except by 8 and 16, so everything hot
   uses 16.16 products: a 32x32->64 multiply and one "extract middle" op. */
#define MUL16(a, b) ((int)(((long long)(a) * (b)) >> 16))

void mat_identity(Mat *m)
{
    int i;
    for (i = 0; i < 9; i++) m->m[i] = (i % 4) ? 0 : 65536;
    m->t[0] = m->t[1] = m->t[2] = 0;
}

void mat_rotate(Mat *m, int pitch, int yaw, int roll)
{
    int sp = fx_sin(pitch) << 2, cp = fx_cos(pitch) << 2, sy = fx_sin(yaw) << 2, cy = fx_cos(yaw) << 2;
    int sr = fx_sin(roll) << 2, cr = fx_cos(roll) << 2;
    /* Ry * Rx * Rz. Positive pitch lifts +z, positive yaw turns +z towards +x. */
    int a = MUL16(sy, sp), b = MUL16(cy, sp);
    m->m[0] = MUL16(cy, cr) - MUL16(a, sr);  m->m[1] = -MUL16(cy, sr) - MUL16(a, cr); m->m[2] = MUL16(sy, cp);
    m->m[3] = MUL16(cp, sr);                 m->m[4] = MUL16(cp, cr);                 m->m[5] = sp;
    m->m[6] = -MUL16(sy, cr) - MUL16(b, sr); m->m[7] = MUL16(sy, sr) - MUL16(b, cr);  m->m[8] = MUL16(cy, cp);
    m->t[0] = m->t[1] = m->t[2] = 0;
}

void mat_scale(Mat *m, int scale)
{
    int i;
    for (i = 0; i < 9; i++) m->m[i] = MUL16(m->m[i], scale << 2);
}

void mat_mul(Mat *out, const Mat *a, const Mat *b)
{
    Mat r;
    int i, j;
    for (i = 0; i < 3; i++) {
        const int *row = &a->m[i * 3];
        for (j = 0; j < 3; j++)
            r.m[i * 3 + j] = (int)(((long long)row[0] * b->m[j] + (long long)row[1] * b->m[3 + j] + (long long)row[2] * b->m[6 + j]) >> 16);
        r.t[i] = (int)(((long long)row[0] * b->t[0] + (long long)row[1] * b->t[1] + (long long)row[2] * b->t[2]) >> 16) + a->t[i];
    }
    *out = r;
}

void mat_point(const Mat *m, int x, int y, int z, int out[3])
{
    out[0] = (int)(((long long)m->m[0] * x + (long long)m->m[1] * y + (long long)m->m[2] * z) >> 16) + m->t[0];
    out[1] = (int)(((long long)m->m[3] * x + (long long)m->m[4] * y + (long long)m->m[5] * z) >> 16) + m->t[1];
    out[2] = (int)(((long long)m->m[6] * x + (long long)m->m[7] * y + (long long)m->m[8] * z) >> 16) + m->t[2];
}

void mat_rotate_inverse(const Mat *m, const int in[3], int out[3])
{
    out[0] = (int)(((long long)m->m[0] * in[0] + (long long)m->m[3] * in[1] + (long long)m->m[6] * in[2]) >> 16);
    out[1] = (int)(((long long)m->m[1] * in[0] + (long long)m->m[4] * in[1] + (long long)m->m[7] * in[2]) >> 16);
    out[2] = (int)(((long long)m->m[2] * in[0] + (long long)m->m[5] * in[1] + (long long)m->m[8] * in[2]) >> 16);
}

/* --------------------------------------------------------------------- 2D */
uint8_t *r_target = vid_pixels;                 /* the game sets it to vid_origin every frame */
int r_width = SCREEN_W, r_height = SCREEN_H;
int r_centre_x = VIEW_CX, r_centre_y = VIEW_CY;

static inline void span(uint8_t *row, int x0, int x1, unsigned colour, uint32_t c4)
{
    uint8_t *p;
    int n;
    if (x0 < 0) x0 = 0;
    if (x1 > r_width) x1 = r_width;
    n = x1 - x0;
    if (n <= 0) return;
    p = row + x0;
    if (n >= 8) {
        uint32_t *q;
        int words;
        while ((uintptr_t)p & 3) { *p++ = (uint8_t)colour; n--; }
        q = (uint32_t *)p;
        for (words = n >> 2; words; words--) *q++ = c4;
        p = (uint8_t *)q;
        n &= 3;
    }
    while (n--) *p++ = (uint8_t)colour;
}

void r_rect(int x, int y, int w, int h, int colour)
{
    int y1 = y + h;
    if (y < 0) y = 0;
    if (y1 > r_height) y1 = r_height;
    for (; y < y1; y++) span(r_target + y * r_width, x, x + w, (unsigned)colour, (unsigned)colour * 0x01010101u);
}

void r_copy(const uint8_t *from)
{
    const uint32_t *s = (const uint32_t *)from;
    uint32_t *d = (uint32_t *)r_target;
    int n = r_width * r_height / 16;
    do { d[0] = s[0]; d[1] = s[1]; d[2] = s[2]; d[3] = s[3]; d += 4; s += 4; } while (--n);
}

/* SCREEN_W x SCREEN_H out of a picture `stride` wide (a multiple of 4).
   The source and r_target must sit the same number of bytes past a multiple
   of four (see vid_start): then whole long words can be copied, starting up
   to three bytes early and ending up to three late. The overhang lands in
   the neighbouring rows before they are copied, and just outside the picture
   on the first and last. */
void r_window(const uint8_t *from, int stride)
{
    const uint32_t *s = (const uint32_t *)((uintptr_t)from & ~(uintptr_t)3);
    uint32_t *d = (uint32_t *)((uintptr_t)r_target & ~(uintptr_t)3);
    int extra = ((uintptr_t)from & 3) != 0, y, n;
    for (y = 0; y < SCREEN_H; y++, s += stride / 4, d += SCREEN_W / 4) {
        const uint32_t *q = s;
        uint32_t *o = d;
        for (n = SCREEN_W / 16; n; n--) { o[0] = q[0]; o[1] = q[1]; o[2] = q[2]; o[3] = q[3]; o += 4; q += 4; }
        if (extra) *o = *q;
    }
}

/* Slope of an edge (16.16 pixels per row) and its x at the centre of row y. */
static inline int edge(const int *from, const int *to, int y, int *slope)
{
    int dx = to[0] - from[0], dy = to[1] - from[1], step = (y << 4) + 8 - from[1], d;
    long long advance;
    if (dx > -0x7fff && dx < 0x7fff) d = fx_div(dx << 16, dy);
    else d = fx_div(dx << 12, dy) << 4;                 /* very long edge: fewer fraction bits */
    *slope = d;
    advance = (long long)d * step;                       /* >> 4, without a 64-bit shift */
    return (from[0] << 12) + (int)(((unsigned)(advance >> 32) << 28) | ((unsigned)advance >> 4));
}

/* Convex polygon, either winding. Pixel centres are sampled, so polygons
   that share an edge neither overlap nor leave gaps. Two edge chains are
   walked down from the top vertex. */
void r_poly(const int *xy, int n, int colour)
{
    const uint32_t c4 = (unsigned)colour * 0x01010101u;
    int top = 0, i, ymin, ymax, y, y_end, guard = n * 2 + 2;
    int ia, ib, xa = 0, xb = 0, da = 0, db = 0, ya_end, yb_end;
    uint8_t *row;

    ymin = ymax = xy[1];
    for (i = 1; i < n; i++) {
        int v = xy[i * 2 + 1];
        if (v < ymin) { ymin = v; top = i; }
        if (v > ymax) ymax = v;
    }
    y = (ymin + 7) >> 4;                /* first row whose centre is inside */
    y_end = (ymax + 7) >> 4;
    if (y < 0) y = 0;
    if (y_end > r_height) y_end = r_height;
    if (y >= y_end) return;
    ia = ib = top;
    ya_end = yb_end = y;
    row = r_target + y * r_width;
    for (;;) {
        int stop;
        while (ya_end <= y) {           /* next edge on chain A (forwards) */
            int next = ia + 1 == n ? 0 : ia + 1;
            if (!guard--) return;
            ya_end = (xy[next * 2 + 1] + 7) >> 4;
            if (ya_end > y) xa = edge(&xy[ia * 2], &xy[next * 2], y, &da);
            ia = next;
        }
        while (yb_end <= y) {           /* next edge on chain B (backwards) */
            int next = ib == 0 ? n - 1 : ib - 1;
            if (!guard--) return;
            yb_end = (xy[next * 2 + 1] + 7) >> 4;
            if (yb_end > y) xb = edge(&xy[ib * 2], &xy[next * 2], y, &db);
            ib = next;
        }
        stop = ya_end < yb_end ? ya_end : yb_end;
        if (stop > y_end) stop = y_end;
        for (; y < stop; y++, row += r_width, xa += da, xb += db) {
            int x0 = (xa + 0x7fff) >> 16, x1 = (xb + 0x7fff) >> 16;
            if (x0 > x1) { int swap = x0; x0 = x1; x1 = swap; }
            if (!r_lut) span(row, x0, x1, (unsigned)colour, c4);
            else {
                uint8_t *p, *end;
                if (x0 < 0) x0 = 0;
                if (x1 > r_width) x1 = r_width;
                for (p = row + x0, end = row + x1; p < end; p++) *p = r_lut[*p];
            }
        }
        if (y >= y_end) return;
    }
}

const uint8_t *r_lut;
const int8_t *r_row_shift;

/* row[x0..x1) through a table, clipped to the row */
static void relight(uint8_t *row, int x0, int x1, const uint8_t *lut)
{
    uint8_t *p, *end;
    if (x0 < 0) x0 = 0;
    if (x1 > r_width) x1 = r_width;
    if (x1 <= x0) return;
    p = row + x0;
    end = row + x1;
    /* four pixels to a long word: the frame buffer is the slow memory here, and this is a quarter of the trips to it */
    while (p < end && ((uintptr_t)p & 3)) { *p = lut[*p]; p++; }
    while (end - p >= 4) {
        uint32_t v = *(uint32_t *)p;
        *(uint32_t *)p = (uint32_t)lut[v >> 24] << 24 | (uint32_t)lut[v >> 16 & 255] << 16 | (uint32_t)lut[v >> 8 & 255] << 8 | lut[v & 255];
        p += 4;
    }
    while (p < end) { *p = lut[*p]; p++; }
}

void r_relight(int x, int y, int w, int h, const uint8_t *lut)
{
    int y1 = y + h;
    if (y < 0) y = 0;
    if (y1 > r_height) y1 = r_height;
    for (; y < y1; y++) relight(r_target + y * r_width, x, x + w, lut);
}

void r_light(int cx, int cy, int r, int rim, const uint8_t *const luts[3], int every)
{
    int radius[3], half[3], i, y, y1;
    if (r < 1 || rim < 0) return;
    for (i = 0; i < 3; i++) { radius[i] = r + i * rim; half[i] = 0; }
    y = cy - radius[2];
    y1 = cy + radius[2];
    if (y < 0) y = 0;
    if (y1 > r_height - 1) y1 = r_height - 1;
    for (; y <= y1; y++) {
        uint8_t *row = r_target + y * r_width;
        int dy = y - cy, h[3];
        for (i = 0; i < 3; i++) {
            /* half the chord of circle i on this row, or -1 where the row
               misses it. The root is carried from row to row, so it takes
               only a step or two each time. */
            int v = radius[i] * radius[i] - dy * dy, s = half[i];
            if (v < 0) { h[i] = -1; continue; }
            while (s * s > v) s--;
            while ((s + 1) * (s + 1) <= v) s++;
            half[i] = h[i] = s;
        }
        if (every == 2 && (y & 1)) continue;
        if (h[0] >= 0) relight(row, cx - h[0], cx + h[0] + 1, luts[0]);
        for (i = 1; i < 3; i++) {
            if (h[i] < 0) continue;
            if (h[i - 1] < 0) relight(row, cx - h[i], cx + h[i] + 1, luts[i]);
            else {
                relight(row, cx - h[i], cx - h[i - 1], luts[i]);
                relight(row, cx + h[i - 1] + 1, cx + h[i] + 1, luts[i]);
            }
        }
    }
}

/* One run of sprite pixels. The source is the cartridge, the slowest memory
   there is, so it is read a long word at a time whatever the two addresses'
   alignment: when they differ, each long written is put together from two
   read (big-endian; the shifts are whole bytes, which the SH-2 does in a
   cycle). May read up to three bytes past the run: still inside the ROM. */
#define SHIFTED(L, R) do { \
        uint32_t prev = *in++; \
        for (; n >= 4; n -= 4) { uint32_t next = *in++; *out++ = prev << (L) | next >> (R); prev = next; } \
    } while (0)
static void run_copy(uint8_t *to, const uint8_t *from, int n)
{
    if (n >= 16) {
        const uint32_t *in;
        uint32_t *out;
        int skew;
        while ((uintptr_t)to & 3) { *to++ = *from++; n--; }
        skew = (int)((uintptr_t)from & 3);
        out = (uint32_t *)to;
        in = (const uint32_t *)(from - skew);
        from += n & ~3; to += n & ~3;
        switch (skew) {
        case 0: for (; n >= 4; n -= 4) *out++ = *in++; break;
        case 1: SHIFTED(8, 24); break;
        case 2: SHIFTED(16, 16); break;
        default: SHIFTED(24, 8); break;
        }
    }
    while (n-- > 0) *to++ = *from++;
}

void r_sprite(const Sprite *sprite, int dx, int dy)
{
    const uint8_t *table = (const uint8_t *)(sprite + 1);
    int x = sprite->x + dx, y = sprite->y + dy, row;
    for (row = 0; row < sprite->h; row++, y++) {
        const uint8_t *p;
        uint8_t *line;
        int runs, at = r_row_shift ? x + r_row_shift[row] : x;
        if (y < 0) continue;
        if (y >= SCREEN_H) break;
        p = table + (table[row * 2] << 8 | table[row * 2 + 1]);
        line = r_target + y * SCREEN_W;
        for (runs = *p++; runs; runs--) {
            const uint8_t *from;
            uint8_t *to;
            int a, b, n;
            at += *p++;
            n = *p++;
            from = p; p += n;
            a = at; b = at + n; at = b;
            if (a >= SCREEN_W) break;
            if (b > SCREEN_W) b = SCREEN_W;
            if (a < 0) { from -= a; a = 0; }
            n = b - a;
            if (n <= 0) continue;
            to = line + a;
            run_copy(to, from, n);
        }
    }
}

void r_scaled(const uint8_t *data, int w, int h, int x, int y, int step, const uint8_t *lut)
{
    const uint8_t *pixels = data + h * 2;       /* data starts with two bytes a row: first opaque column, last + 1 */
    int x1 = x + fx_div(w << 16, step), y1 = y + fx_div(h << 16, step), u0 = step >> 1, v = step >> 1;
    uint32_t inverse = (uint32_t)(0xFFFFFFFFu / (uint32_t)step);   /* screen pixels per source column, 0.32 */
    if (x < 0) { u0 -= x * step; x = 0; }
    if (y < 0) { v -= y * step; y = 0; }
    if (x1 > SCREEN_W) x1 = SCREEN_W;
    if (y1 > SCREEN_H) y1 = SCREEN_H;
    if (x >= x1) return;
    for (; y < y1; y++, v += step) {
        const uint8_t *extent = data + (v >> 16) * 2;
        const uint8_t *from = pixels + (v >> 16) * w;
        /* Only the screen columns that can land on the row's opaque part
           (a column either side to spare: the test below still decides). */
        int a = ((int)extent[0] << 16) - u0, b = ((int)extent[1] << 16) - u0, n = x1 - x, u;
        uint8_t *to;
        if (b <= 0) continue;
        a = a <= 0 ? 0 : (int)(((uint64_t)(uint32_t)a * inverse) >> 32) - 1;
        b = (int)(((uint64_t)(uint32_t)b * inverse) >> 32) + 2;
        if (a < 0) a = 0;
        if (b > n) b = n;
        if (a >= b) continue;
        to = r_target + y * SCREEN_W + x + a;
        u = u0 + a * step;
        n = b - a;
        if (lut) do { unsigned c = from[u >> 16]; if (c) *to = lut[c]; to++; u += step; } while (--n);
        else do { unsigned c = from[u >> 16]; if (c) *to = (uint8_t)c; to++; u += step; } while (--n);
    }
}

/* Words over the picture (r_text_edge set, shadow >= 0) get a dark edge all
   round, so that light letters read on a bright room as well as on blood.
   Each pixel of a letter's 7 x 9 cell is written once at most. On the black
   panels the edge is left out: it could not be seen and it costs time. (A
   shadow of colour 0 is not drawn either: the frame buffer does not store a
   byte write of 0.) */
int r_text_edge;

void r_text(int x, int y, const char *text, int colour, int shadow)
{
    const int edge = shadow >= 0 && r_text_edge;
    for (; *text; text++, x += 6) {
        const uint8_t *glyph = asset_font[*text & 127];
        int row, col;
        if (x < 1 || x > SCREEN_W - 7 || y < 1 || y > SCREEN_H - 9) continue;
        if (!edge) {
            for (row = 0; row < 7; row++) {
                uint8_t *p = r_target + (y + row) * SCREEN_W + x;
                unsigned bits = glyph[row];
                if (!bits) continue;
                for (col = 0; col < 5; col++, p++)
                    if (bits & (16u >> col)) {
                        if (shadow > 0) p[SCREEN_W + 1] = (uint8_t)shadow;
                        *p = (uint8_t)colour;
                    }
            }
            continue;
        }
        for (row = -1; row < 8; row++) {
            uint8_t *p = r_target + (y + row) * SCREEN_W + x - 1;
            unsigned bits = row >= 0 && row < 7 ? (unsigned)glyph[row] << 1 : 0;        /* 7 columns: one either side of the letter */
            unsigned all = bits | (row > 0 ? (unsigned)glyph[row - 1] << 1 : 0) | (row < 6 ? (unsigned)glyph[row + 1] << 1 : 0);
            unsigned near = all | all << 1 | all >> 1;
            if (!near) continue;
            for (col = 0; col < 7; col++, p++) {
                const unsigned bit = 64u >> col;
                if (bits & bit) *p = (uint8_t)colour;
                else if (near & bit) *p = R_DARKEST;
            }
        }
    }
}

void r_number(int x, int y, int value, int digits, int colour, int shadow)
{
    char text[12];
    int i, negative = value < 0;
    if (negative) value = -value;
    text[digits] = 0;
    for (i = digits - 1; i >= 0; i--) { text[i] = (char)('0' + value % 10); value /= 10; }
    if (negative) text[0] = '-';
    r_text(x, y, text, colour, shadow);
}

/* --------------------------------------------------------------------- 3D */
/* Light direction in view space: from above, left and behind the viewer. */
#define LIGHT_X (-1625)      /* length 4096: a face square to the light gains 8 shades */
#define LIGHT_Y 3000
#define LIGHT_Z (-2250)

int r_project(const int view[3], int *sx16, int *sy16)
{
    int z = view[2], scale;
    if (z < VIEW_NEAR) return 0;
    scale = fx_div(VIEW_FOCAL << 20, z);        /* one divide, two multiplies */
    *sx16 = r_centre_x * 16 + (int)(((long long)view[0] * scale) >> 16);
    *sy16 = r_centre_y * 16 - (int)(((long long)view[1] * scale) >> 16);
    return 1;
}

void r_mesh(const Mesh *mesh, const Mat *mv, const uint8_t *ramp_map)
{
    static int sx[256], sy[256];
    static uint8_t ok[256];
    const Face *f = mesh->f;
    const int light[3] = { LIGHT_X, LIGHT_Y, LIGHT_Z };
    int local[3], i, k;

    mat_rotate_inverse(mv, light, local);       /* light in model space */
    for (i = 0; i < mesh->nv; i++) {
        int p[3];
        mat_point(mv, mesh->v[i][0], mesh->v[i][1], mesh->v[i][2], p);
        ok[i] = (uint8_t)r_project(p, &sx[i], &sy[i]);
    }
    for (i = 0; i < mesh->nf; i++, f++) {
        int xy[8], shade, ramp;
        for (k = 0; k < f->n; k++) {
            int v = f->v[k];
            if (!ok[v]) break;
            xy[k * 2] = sx[v];
            xy[k * 2 + 1] = sy[v];
        }
        if (k < f->n) continue;
        if (!(f->flags & FACE_TWO_SIDED)) {
            long long area = (long long)(xy[2] - xy[0]) * (xy[5] - xy[1]) - (long long)(xy[4] - xy[0]) * (xy[3] - xy[1]);
            if (area >= 0) continue;            /* facing away */
        }
        shade = 8 + f->bias + ((f->nx * local[0] + f->ny * local[1] + f->nz * local[2]) >> 16);
        if (shade < 0) shade = 0;
        if (shade > 15) shade = 15;
        ramp = ramp_map ? ramp_map[f->ramp] : f->ramp;
        r_poly(xy, f->n, ramp * 16 + shade);
    }
}

void r_quad3(const Mat *to_view, const int16_t (*points)[3], int n, int colour)
{
    int xy[16], i;
    for (i = 0; i < n; i++) {
        int p[3];
        mat_point(to_view, points[i][0], points[i][1], points[i][2], p);
        if (!r_project(p, &xy[i * 2], &xy[i * 2 + 1])) return;
    }
    r_poly(xy, n, colour);
}
