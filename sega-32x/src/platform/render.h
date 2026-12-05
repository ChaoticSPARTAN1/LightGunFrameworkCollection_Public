/* Software renderer for the 32X frame buffer: flat-shaded convex polygons,
 * pre-rendered sprites (run-length coded, or scaled), rectangles, text, and
 * a small fixed-point 3D pipeline.
 *
 * Coordinates: x right, y up, z away from the viewer; 1024 units = 1 metre
 * ("fx10"). Angles: 1024 = a full turn. Rotation matrices are 16.16 fixed
 * point; fx_sin and scale factors are 2.14 (16384 = 1). Screen positions handed to r_poly are in 1/16 pixel.
 */
#ifndef RENDER_H
#define RENDER_H
#include <stdint.h>

#define FX(metres)    ((int)((metres) * 1024))
#define VIEW_CX       160
#define VIEW_CY       104          /* horizon line */
#define VIEW_FOCAL    256          /* pixels at 1 m for 1 m: about 64 degrees wide */
#define VIEW_NEAR     FX(0.12)

typedef struct { int m[9]; int t[3]; } Mat;       /* p' = m*p + t */

typedef struct {
    uint8_t n;            /* 3 or 4 vertices */
    uint8_t ramp;         /* colour = ramp*16 + shade */
    int8_t  bias;         /* added to the shade */
    uint8_t flags;        /* FACE_* */
    uint8_t v[4];
    int8_t  nx, ny, nz;   /* outward normal * 127 */
    uint8_t pad;
} Face;
#define FACE_TWO_SIDED 1

typedef struct { const int16_t (*v)[3]; const Face *f; uint8_t nv, nf; } Mesh;

/* ---- 2D ---- */
extern uint8_t *r_target;                                 /* r_width x r_height bytes being drawn to */
extern int r_width, r_height;                             /* SCREEN_W x SCREEN_H unless r_poly paints elsewhere */
extern int r_centre_x, r_centre_y;                        /* where the view axis meets the target: r_project */
void r_copy(const uint8_t *from);                         /* whole picture -> r_target */
void r_window(const uint8_t *from, int stride);           /* a screenful out of a wider picture, any alignment */
void r_rect(int x, int y, int w, int h, int colour);
void r_poly(const int *xy, int n, int colour);            /* convex, 1/16 pixel */
extern const uint8_t *r_lut;                              /* when set, r_poly repaints what is there through
                                                             this 256-entry table instead of filling */
void r_relight(int x, int y, int w, int h, const uint8_t *lut);   /* the same for a rectangle */
/* A disc repainted through three tables: the middle (radius r) through
   luts[0], then two rings, each `rim` wide, through luts[1] and luts[2].
   every = 2 repaints only the even rows: the picture shows through. */
void r_light(int cx, int cy, int r, int rim, const uint8_t *const luts[3], int every);

/* A run-length coded sprite: this header, a 16-bit offset per row, then per
   row [runs] and runs of [skip][length][pixels]. Written by tools/sdf.py. */
typedef struct { int16_t x, y; uint16_t w, h; int16_t mark[2][2]; } Sprite;
void r_sprite(const Sprite *sprite, int dx, int dy);      /* at its own x,y plus (dx,dy), clipped */
extern const int8_t *r_row_shift;                         /* when set, r_sprite moves row n of the sprite
                                                             sideways by r_row_shift[n] pixels */
/* w x h raw pixels (0 = clear) drawn with its top-left at (x,y), `step`
   source pixels per screen pixel (16.16); lut may be 0. */
void r_scaled(const uint8_t *pixels, int w, int h, int x, int y, int step, const uint8_t *lut);
#define R_DARKEST 11           /* the near-black entry of the fixed palette (tools/gen_assets.py, FIXED) */
extern int r_text_edge;        /* 1: words drawn with shadow >= 0 get a dark edge all round (for words over a bright picture) */
void r_text(int x, int y, const char *text, int colour, int shadow);
void r_number(int x, int y, int value, int digits, int colour, int shadow);

/* ---- maths ---- */
int  fx_sin(int angle);                                   /* 2.14 */
#define fx_cos(a) fx_sin((a) + 256)
int  fx_div(int a, int b);
unsigned rnd(void);
int  rnd_range(int lo, int hi);                           /* inclusive */
void mat_identity(Mat *m);
void mat_rotate(Mat *m, int pitch, int yaw, int roll);    /* roll, then pitch, then yaw */
void mat_scale(Mat *m, int scale);                        /* 2.14 */
void mat_mul(Mat *out, const Mat *a, const Mat *b);       /* out(p) = a(b(p)) */
void mat_point(const Mat *m, int x, int y, int z, int out[3]);
void mat_rotate_inverse(const Mat *m, const int in[3], int out[3]);

/* ---- 3D ---- */
int  r_project(const int view[3], int *sx16, int *sy16);  /* 0 if behind the near plane */
void r_mesh(const Mesh *mesh, const Mat *model_to_view, const uint8_t *ramp_map);
void r_quad3(const Mat *to_view, const int16_t (*points)[3], int n, int colour);

#endif
