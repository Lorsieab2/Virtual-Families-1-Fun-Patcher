/* Upscaled Art -- shared by Fish Tycoon's and Plant Tycoon's "Upscaled Art.dll": the game drawn with its pictures
   made 4x bigger by waifu2x into a 4x picture (3200x2400), shown fitted to the window.

   THE IDEA.  The game keeps drawing its own 800x600 picture exactly as before (the mouse, the game's logic and the
   pixels it reads back stay stock).  Each draw of a picture onto the screen is drawn a second time, 4x, into a
   3200x2400 "shadow" of the screen on the GPU: a quad from the picture's 4x art (a PNG beside the DLL, "Upscaled
   Art\<name>.png", a texture on the GPU) or from a recolored copy of such art (the game's colored text: the art
   times the color).  When the frame is shown, the shadow is shown instead of the 800x600 picture, fitted to the
   window.  What has no art is never made 4x by repeating pixels: its blocks are the screen made 4x by the AI 4K
   style's edge-directed 2x, twice (sharp_picture.hlsl, on the GPU).

   AS FAST AS THE GAME.  Nothing 4x is drawn or copied by the CPU.  A picture's art is decoded and checked by a
   worker thread the first time it is drawn (until it is ready, its draws are made from the screen); it is uploaded
   to the GPU once and kept there (UA_TEX_BUDGET, least recently drawn let go first).  Each frame the CPU only
   compares the 800x600 screen with what it was (row by row, a memcmp), uploads the 40x40 tiles that changed, and
   asks the GPU to redo only those tiles and the tiles the frame's draws touched.

   NEVER WRONG.  The shadow may only be less upscaled than it could be, never different from what the game drew:
     * The screen's reference (ua_ref) holds, for every screen pixel, the pixel the shadow's 4x4 block stands for.
       A screen pixel that is not its reference when the frame is shown -- something the game drew another way:
       direct pixel writes, fills, its own blitters, a picture with no art -- has its block made again from the
       screen.  Such a pixel under a blended draw is made again too (what showed through was not the shadow's).
       After a mirrored draw the reference is the real pixel the draw left.
     * Every block of the tiles the frame touched must fit its pixel: its average within UA_TOL of the pixel's 3x3
       neighborhood, channel by channel.  A block that does not is moved to its pixel's value when that is a small
       move (at most UA_SHIFT a channel, keeping its detail), else made again from the screen (and moved, if that
       is off a little), else is the pixel itself (the GPU's decide and apply passes).
     * A picture's art is checked when it is loaded: each 4x4 block's average must be within UA_TOL of the original
       pixel's 3x3 neighborhood (premultiplied); a block that is not is made from the original pixels (smoothly),
       and a picture with more than UA_MAX_BAD of its blocks off is not used at all (another picture of the same
       name, a tinted sheet).  A picture the game changes after loading has its art checked again against its new
       pixels (UA_MAX_CHANGES times; then it is drawn from the screen).

   The includer defines UA_SDL2 (0: SDL 1.2, 1: SDL 2.0) before including this, gives ua_fn its SDL functions and
   calls the ua_* hooks.  No debug output; nothing is written. */
#ifndef FTFP_UPSCALED_ART_H
#define FTFP_UPSCALED_ART_H

#define COBJMACROS
#include <windows.h>
#include <d3d9.h>
#include <emmintrin.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

/* 1 if the n bytes at a and b are the same: SSE2, 64 bytes a step (the compiler's own memcmp here is 4 bytes a step,
   and these compares run on every draw). */
static int ua_same(const void *a, const void *b, size_t n) {
    const unsigned char *p = (const unsigned char *)a, *q = (const unsigned char *)b;
    while (n >= 64) {
        __m128i d = _mm_or_si128(
            _mm_or_si128(_mm_xor_si128(_mm_loadu_si128((const __m128i *)p), _mm_loadu_si128((const __m128i *)q)),
                         _mm_xor_si128(_mm_loadu_si128((const __m128i *)(p + 16)), _mm_loadu_si128((const __m128i *)(q + 16)))),
            _mm_or_si128(_mm_xor_si128(_mm_loadu_si128((const __m128i *)(p + 32)), _mm_loadu_si128((const __m128i *)(q + 32))),
                         _mm_xor_si128(_mm_loadu_si128((const __m128i *)(p + 48)), _mm_loadu_si128((const __m128i *)(q + 48)))));
        if (_mm_movemask_epi8(_mm_cmpeq_epi8(d, _mm_setzero_si128())) != 0xFFFF) return 0;
        p += 64;
        q += 64;
        n -= 64;
    }
    while (n >= 16) {
        if (_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_loadu_si128((const __m128i *)p), _mm_loadu_si128((const __m128i *)q))) != 0xFFFF) return 0;
        p += 16;
        q += 16;
        n -= 16;
    }
    while (n > 0) {
        if (*p++ != *q++) return 0;
        --n;
    }
    return 1;
}
/* The game's screen: 800x600, or 1024x768 (VV5, VF2), chosen by the includer with ua_size() before ua_start().  The
   tables are sized for the biggest; the tiles are 40x40 at 800x600 and 32x32 at 1024x768 (both divide the screen). */
#define UA_MAX_W 1024
#define UA_MAX_H 768
static int ua_w = 800, ua_h = 600, ua_ts = 40, ua_tx = 20, ua_ty = 15, ua_cx = 100, ua_cy = 75, ua_sw = 3200, ua_sh = 2400;
#define UA_W ua_w
#define UA_H ua_h
/* 1 if the game's screen is one Upscaled Art draws (800x600 or 1024x768); call before ua_start(). */
static int ua_size(int w, int h) {
    if (w == 800 && h == 600) ua_ts = 40;
    else if (w == 1024 && h == 768) ua_ts = 32;
    else return 0;
    ua_w = w;
    ua_h = h;
    ua_tx = w / ua_ts;   /* (worked out once: the per-frame loops use them) */
    ua_ty = h / ua_ts;
    ua_cx = w / 8;
    ua_cy = h / 8;
    ua_sw = w * 4;
    ua_sh = h * 4;
    return 1;
}
#define UA_K 4                          /* the art's scale */
#define UA_SW ua_sw
#define UA_SH ua_sh
#define UA_TOL 24                       /* a 4x4 block's average may differ this much from the pixel's neighbors */
#define UA_SHIFT 12                     /* an off block is moved to its pixel's value when the move is this small */
#define UA_MAX_BAD 20                   /* percent of a picture's blocks that may be off before its art is unused */
#define UA_MAX_CHANGES 3                /* times a picture's art is made again after the game changed it */
/* art kept on the GPU (bytes), least recently drawn going first: half the card's free texture memory, 512 MB to
   1.5 GB (set with the device) */
static size_t ua_tex_budget = 768u << 20;
#define UA_TEX_BUDGET ua_tex_budget
#define UA_BUCKETS 1024
#define UA_SYNC_STEP 4                  /* rows looked at first under a blended draw: one in this many (see ua_sync) */
#define UA_ROW_STEP 8                   /* a big picture's rows compared per draw: one in this many (see ua_art_for) */
static unsigned int ua_frame_no;        /* frames shown */
#define UA_TS ua_ts                     /* the screen's tiles (UA_TX x UA_TY of them) */
#define UA_TX ua_tx
#define UA_TY ua_ty
#define UA_CS 8                         /* the screen's cells: the smooth 4x is made in those that need it */
#define UA_CX ua_cx
#define UA_CY ua_cy
#define UA_MAX_TILES ((UA_MAX_W / 32) * (UA_MAX_H / 32))   /* tables of tiles and cells, sized for the biggest screen */
#define UA_MAX_CELLS ((UA_MAX_W / UA_CS) * (UA_MAX_H / UA_CS))
#if UA_CS != 8
#error "the screen scan reads 8 pixels at a time"
#endif

/* ------------------------------------------------------------------------------------------------ SDL surfaces */

#if UA_SDL2
#define UA_PITCH(s) (*(const int *)((const char *)(s) + 0x10))
#define UA_BPP(f) (*((const unsigned char *)(f) + 8))
#define UA_MASKS 0x0C
#define UA_CLIP_RECT(s, r)                                                                                     \
    do {                                                                                                       \
        const int *c_ = (const int *)((const char *)(s) + 0x24);                                               \
        (r)[0] = c_[0]; (r)[1] = c_[1]; (r)[2] = c_[2]; (r)[3] = c_[3];                                        \
    } while (0)
#else
#define UA_PITCH(s) ((int)*(const unsigned short *)((const char *)(s) + 0x10))
#define UA_BPP(f) (*((const unsigned char *)(f) + 4))
#define UA_MASKS 0x10
#define UA_CLIP_RECT(s, r)                                                                                     \
    do {                                                                                                       \
        const short *c_ = (const short *)((const char *)(s) + 0x20);                                           \
        (r)[0] = c_[0]; (r)[1] = c_[1];                                                                        \
        (r)[2] = (unsigned short)c_[2]; (r)[3] = (unsigned short)c_[3];                                        \
    } while (0)
#endif
#define UA_FLAGS(s) (*(const unsigned int *)(s))
#define UA_FORMAT(s) (*(const void *const *)((const char *)(s) + 4))
#define UA_SURF_W(s) (*(const int *)((const char *)(s) + 8))
#define UA_SURF_H(s) (*(const int *)((const char *)(s) + 12))
#define UA_PIXELS(s) (*(void *const *)((const char *)(s) + 0x14))
#define UA_MASK(f, i) (*(const unsigned int *)((const char *)(f) + UA_MASKS + 4 * (i)))

typedef struct ua_sdl {
    int(__cdecl *lock)(void *);
    void(__cdecl *unlock)(void *);
#if UA_SDL2
    int(__cdecl *get_blend)(void *, int *);
    int(__cdecl *get_color_key)(void *, unsigned int *);
    int(__cdecl *get_alpha_mod)(void *, unsigned char *);
    int(__cdecl *get_color_mod)(void *, unsigned char *, unsigned char *, unsigned char *);
#endif
} ua_sdl;

static ua_sdl ua_fn;

/* A 32-bit format whose masks are whole bytes: the shift of each channel (alpha -1 when there is none). */
typedef struct ua_format {
    int r, g, b, a;
    int argb;                           /* exactly 0xAARRGGBB or 0x00RRGGBB */
} ua_format;

static int ua_shift(unsigned int mask) {
    switch (mask) {
    case 0xFFu: return 0;
    case 0xFF00u: return 8;
    case 0xFF0000u: return 16;
    case 0xFF000000u: return 24;
    default: return -1;
    }
}

static int ua_read_format(const void *surface, ua_format *f) {
    const void *format = UA_FORMAT(surface);
    if (format == NULL || UA_BPP(format) != 32 || UA_PIXELS(surface) == NULL) return 0;
    f->r = ua_shift(UA_MASK(format, 0));
    f->g = ua_shift(UA_MASK(format, 1));
    f->b = ua_shift(UA_MASK(format, 2));
    f->a = UA_MASK(format, 3) == 0 ? -1 : ua_shift(UA_MASK(format, 3));
    if (f->r < 0 || f->g < 0 || f->b < 0 || (UA_MASK(format, 3) != 0 && f->a < 0)) return 0;
    f->argb = f->r == 16 && f->g == 8 && f->b == 0 && (f->a == 24 || f->a == -1);
    return 1;
}

/* A pixel of that format as straight 0xAARRGGBB (opaque when the format has no alpha). */
static __forceinline unsigned int ua_argb(const ua_format *f, unsigned int p) {
    if (f->argb) return f->a < 0 ? (p | 0xFF000000u) : p;
    return (((p >> f->r) & 0xFFu) << 16) | (((p >> f->g) & 0xFFu) << 8) | ((p >> f->b) & 0xFFu) |
           ((f->a < 0 ? 0xFFu : ((p >> f->a) & 0xFFu)) << 24);
}

static __forceinline unsigned int ua_div255(unsigned int x) { return (x + 1u + (x >> 8)) >> 8; }

/* ------------------------------------------------------------------------------- the smooth 4x (art check only) */

/* A block of art that is off its picture is made from the picture's own pixels by the AI 4K style's edge-directed
   2x (native/common/vv4k_filters.c, after Hyllian's Super-xBR) run twice, here on premultiplied ARGB so
   see-through edges stay clean, then moved a pixel and a half (4x) so each 4x4 block stands centered on its pixel.
   It works on tiles of up to UA_T x UA_T pixels (with UA_M pixels around them read too), only where pixels are
   marked.  Only the worker thread runs it (the buffers are its own). */
#define UA_T 32
#define UA_M 3
#define UA_G (UA_T + 2 * UA_M)

typedef struct ua_px {
    float a, r, g, b;                   /* premultiplied, 0..255 */
} ua_px;

static ua_px ua_g1[UA_G * UA_G], ua_g2[4 * UA_G * UA_G], ua_g4[16 * UA_G * UA_G];
static float ua_l1[UA_G * UA_G], ua_l2[4 * UA_G * UA_G], ua_l4[16 * UA_G * UA_G];

static __forceinline float ua_lum(const ua_px *p) {
    return 0.2126f * p->r + 0.7152f * p->g + 0.0722f * p->b + 0.25f * p->a;
}

static __forceinline float ua_absf(float v) { return v < 0.0f ? -v : v; }

/* One new point from a 4x4 window: "\" is P0 P5 P10 P15, "/" is P3 P6 P9 P12; along the one that changes less,
   clamped between its four nearest known points. */
static __forceinline float ua_minf(float a, float b) { return a < b ? a : b; }
static __forceinline float ua_maxf(float a, float b) { return a > b ? a : b; }

static void ua_window(const ua_px *const *P, const float *L, float wa, float wb, ua_px *out) {
    float am, aa, k, lo, hi;
    ua_px m, n;
    if (P[0]->a + P[1]->a + P[2]->a + P[3]->a + P[4]->a + P[5]->a + P[6]->a + P[7]->a + P[8]->a + P[9]->a +
            P[10]->a + P[11]->a + P[12]->a + P[13]->a + P[14]->a + P[15]->a <= 0.0f) {
        out->a = out->r = out->g = out->b = 0.0f;
        return;
    }
    if (L[0] == L[5] && L[5] == L[10] && L[10] == L[15] && L[3] == L[6] && L[6] == L[9] && L[9] == L[12] &&
        L[0] == L[3] && L[1] == L[2] && L[4] == L[8] && L[7] == L[11] && L[13] == L[14] && L[1] == L[4] &&
        L[7] == L[13] && L[1] == L[7] && L[0] == L[1] && P[5]->a == P[6]->a && P[5]->r == P[6]->r &&
        P[5]->g == P[6]->g && P[5]->b == P[6]->b && P[9]->r == P[10]->r && P[5]->r == P[9]->r &&
        P[5]->g == P[10]->g && P[5]->b == P[9]->b && P[5]->a == P[10]->a) {
        *out = *P[5];   /* a flat window */
        return;
    }
    am = 4.0f * ua_absf(L[5] - L[10]) +
         2.0f * (ua_absf(L[1] - L[6]) + ua_absf(L[6] - L[11]) + ua_absf(L[4] - L[9]) + ua_absf(L[9] - L[14])) +
         ua_absf(L[0] - L[5]) + ua_absf(L[10] - L[15]) + ua_absf(L[2] - L[7]) + ua_absf(L[8] - L[13]);
    aa = 4.0f * ua_absf(L[6] - L[9]) +
         2.0f * (ua_absf(L[2] - L[5]) + ua_absf(L[5] - L[8]) + ua_absf(L[7] - L[10]) + ua_absf(L[10] - L[13])) +
         ua_absf(L[3] - L[6]) + ua_absf(L[9] - L[12]) + ua_absf(L[1] - L[4]) + ua_absf(L[11] - L[14]);
    k = 0.5f + (aa - am) / (2.0f * (0.1f * (aa + am) + 0.0001f));
    k = k < 0.0f ? 0.0f : (k > 1.0f ? 1.0f : k);
#define UA_CH(c)                                                                                                    \
    m.c = wa * (P[0]->c + P[15]->c) + wb * (P[5]->c + P[10]->c);                                                    \
    n.c = wa * (P[3]->c + P[12]->c) + wb * (P[6]->c + P[9]->c);                                                     \
    out->c = k * m.c + (1.0f - k) * n.c;                                                                            \
    lo = ua_minf(ua_minf(P[5]->c, P[6]->c), ua_minf(P[9]->c, P[10]->c));                                           \
    hi = ua_maxf(ua_maxf(P[5]->c, P[6]->c), ua_maxf(P[9]->c, P[10]->c));                                           \
    out->c = out->c < lo ? lo : (out->c > hi ? hi : out->c);
    UA_CH(a)
    UA_CH(r)
    UA_CH(g)
    UA_CH(b)
#undef UA_CH
}

static __forceinline int ua_clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

/* Into [0, n) keeping v's parity (n even). */
static __forceinline int ua_reflect(int v, int n) {
    if (v < 0) v = -v;
    if (v >= n) v = 2 * (n - 1) - v;
    return ua_clampi(v, 0, n - 1);
}

/* in (w x h) doubled into out (2w x 2h), only as far as the places in (rx0, ry0)-(rx1, ry1) of out need: the
   originals at even/even, step 1 the odd/odd places, step 2 the rest. */
static void ua_ed2(const ua_px *in, const float *lin, int w, int h, ua_px *out, float *lout, int rx0, int ry0,
                   int rx1, int ry1) {
    static const int s2x[16] = {-3, -2, -1, 0, -2, -1, 0, 1, -1, 0, 1, 2, 0, 1, 2, 3};
    static const int s2y[16] = {0, -1, -2, -3, 1, 0, -1, -2, 2, 1, 0, -1, 3, 2, 1, 0};
    const ua_px *P[16];
    float L[16];
    int W = 2 * w, H = 2 * h, x, y, k;
    int kx0 = ua_clampi(rx0 - 3, 0, W), ky0 = ua_clampi(ry0 - 3, 0, H), kx1 = ua_clampi(rx1 + 3, 0, W),
        ky1 = ua_clampi(ry1 + 3, 0, H);
    rx0 = ua_clampi(rx0, 0, W);
    ry0 = ua_clampi(ry0, 0, H);
    rx1 = ua_clampi(rx1, 0, W);
    ry1 = ua_clampi(ry1, 0, H);
    for (y = ky0 / 2; 2 * y < ky1; ++y) {
        for (x = kx0 / 2; 2 * x < kx1; ++x) {
            out[(size_t)2 * y * W + 2 * x] = in[(size_t)y * w + x];
            lout[(size_t)2 * y * W + 2 * x] = lin[(size_t)y * w + x];
        }
    }
    for (y = ky0 / 2; 2 * y + 1 < ky1; ++y) {
        for (x = kx0 / 2; 2 * x + 1 < kx1; ++x) {
            ua_px *o = &out[(size_t)(2 * y + 1) * W + 2 * x + 1];
            for (k = 0; k < 16; ++k) {
                size_t at = (size_t)ua_clampi(y - 1 + (k >> 2), 0, h - 1) * w + ua_clampi(x - 1 + (k & 3), 0, w - 1);
                P[k] = &in[at];
                L[k] = lin[at];
            }
            ua_window(P, L, -0.129633f, 0.629633f, o);
            lout[(size_t)(2 * y + 1) * W + 2 * x + 1] = ua_lum(o);
        }
    }
    for (y = ry0; y < ry1; ++y) {
        for (x = rx0 + ((rx0 + y + 1) & 1); x < rx1; x += 2) {
            ua_px *o = &out[(size_t)y * W + x];
            for (k = 0; k < 16; ++k) {
                size_t at = (size_t)ua_reflect(y + s2y[k], H) * W + ua_reflect(x + s2x[k], W);
                P[k] = &out[at];
                L[k] = lout[at];
            }
            ua_window(P, L, -0.175068f, 0.675068f, o);
            lout[(size_t)y * W + x] = ua_lum(o);
        }
    }
}

/* Pixels (straight ARGB, w x h) to make 4x where marked, and where the 4x goes. */
typedef struct ua_plane {
    const unsigned int *pixels;
    int w, h;
    unsigned int *out;                  /* 4w x 4h: straight ARGB */
    int out_pitch;                      /* in pixels */
    unsigned char *mask;                /* w x h: 1 where a block is to be made; cleared as they are */
    int x0, y0, x1, y1;                 /* the marks' bounds (x1, y1 past them) */
} ua_plane;

static __forceinline unsigned int ua_byte(float v) {
    return v <= 0.0f ? 0u : (v >= 255.0f ? 255u : (unsigned int)(v + 0.5f));
}

/* Makes the marked pixels' blocks in the box (bx0, by0)-(bx1, by1), at most UA_T square. */
static void ua_smooth_box(ua_plane *p, int bx0, int by0, int bx1, int by1) {
    int gx0 = bx0 - UA_M, gy0 = by0 - UA_M, gw = bx1 - bx0 + 2 * UA_M, gh = by1 - by0 + 2 * UA_M, x, y, i, j;
    for (j = 0; j < gh; ++j) {
        int sy = ua_clampi(gy0 + j, 0, p->h - 1);
        for (i = 0; i < gw; ++i) {
            unsigned int c = p->pixels[(size_t)sy * p->w + ua_clampi(gx0 + i, 0, p->w - 1)];
            ua_px *q = &ua_g1[j * gw + i];
            float a = (float)(c >> 24);
            q->a = a;
            q->r = (float)((c >> 16) & 0xFFu) * a * (1.0f / 255.0f);
            q->g = (float)((c >> 8) & 0xFFu) * a * (1.0f / 255.0f);
            q->b = (float)(c & 0xFFu) * a * (1.0f / 255.0f);
            ua_l1[j * gw + i] = ua_lum(q);
        }
    }
    {
        /* the 4x places the blocks read (a pixel and a half up-left, and the next), and the 2x places those need */
        int ax = UA_K * (bx0 - gx0) - 2, ay = UA_K * (by0 - gy0) - 2, bx = UA_K * (bx1 - gx0) - 1,
            by = UA_K * (by1 - gy0) - 1;
        ua_ed2(ua_g1, ua_l1, gw, gh, ua_g2, ua_l2, ax / 2 - 5, ay / 2 - 5, bx / 2 + 5, by / 2 + 5);
        ua_ed2(ua_g2, ua_l2, 2 * gw, 2 * gh, ua_g4, ua_l4, ax, ay, bx, by);
    }
    for (y = by0; y < by1; ++y) {
        unsigned char *m = p->mask + (size_t)y * p->w;
        for (x = bx0; x < bx1; ++x) {
            if (!m[x]) continue;
            m[x] = 0;
            for (j = 0; j < UA_K; ++j) {
                int Y = UA_K * (y - gy0) + j - 2, W4 = 4 * gw;
                unsigned int *d = p->out + (size_t)(y * UA_K + j) * p->out_pitch + (size_t)x * UA_K;
                for (i = 0; i < UA_K; ++i) {
                    int X = UA_K * (x - gx0) + i - 2;   /* the 4x point a pixel and a half up-left, and the next */
                    const ua_px *q0 = &ua_g4[(size_t)Y * W4 + X], *q1 = q0 + W4;
                    float a = (q0[0].a + q0[1].a + q1[0].a + q1[1].a) * 0.25f;
                    float r = (q0[0].r + q0[1].r + q1[0].r + q1[1].r) * 0.25f;
                    float g = (q0[0].g + q0[1].g + q1[0].g + q1[1].g) * 0.25f;
                    float b = (q0[0].b + q0[1].b + q1[0].b + q1[1].b) * 0.25f;
                    if (a < 0.5f) {
                        d[i] = 0;
                    } else {
                        float k = 255.0f / a;
                        d[i] = (ua_byte(a) << 24) | (ua_byte(r * k) << 16) | (ua_byte(g * k) << 8) | ua_byte(b * k);
                    }
                }
            }
        }
    }
}

/* The marks' bounds within (x0, y0)-(x1, y1); their count (0: none). */
static int ua_marks_in(const ua_plane *p, int x0, int y0, int x1, int y1, int b[4]) {
    int x, y, n = 0;
    b[0] = x1;
    b[1] = y1;
    b[2] = x0;
    b[3] = y0;
    for (y = y0; y < y1; ++y) {
        const unsigned char *m = p->mask + (size_t)y * p->w;
        for (x = x0; x < x1; ++x) {
            if (m[x]) {
                ++n;
                if (x < b[0]) b[0] = x;
                if (x >= b[2]) b[2] = x + 1;
                if (y < b[1]) b[1] = y;
                b[3] = y + 1;
            }
        }
    }
    return n;
}

/* Makes the marked pixels' blocks: tile by tile, a sparse tile's marks in small boxes. */
static void ua_smooth(ua_plane *p) {
    int tx, ty;
    if (p->x0 >= p->x1 || p->y0 >= p->y1) return;
    for (ty = p->y0; ty < p->y1; ty += UA_T) {
        for (tx = p->x0; tx < p->x1; tx += UA_T) {
            int ex = tx + UA_T < p->x1 ? tx + UA_T : p->x1, ey = ty + UA_T < p->y1 ? ty + UA_T : p->y1, b[4], c[4];
            int n = ua_marks_in(p, tx, ty, ex, ey, b), cx, cy;
            if (n == 0) continue;
            if (n * 4 >= (b[2] - b[0]) * (b[3] - b[1])) {
                ua_smooth_box(p, b[0], b[1], b[2], b[3]);
                continue;
            }
            for (cy = b[1]; cy < b[3]; cy += 8) {
                for (cx = b[0]; cx < b[2]; cx += 8) {
                    if (ua_marks_in(p, cx, cy, cx + 8 < b[2] ? cx + 8 : b[2], cy + 8 < b[3] ? cy + 8 : b[3], c)) {
                        ua_smooth_box(p, c[0], c[1], c[2], c[3]);
                    }
                }
            }
        }
    }
    p->x0 = p->y0 = 0;
    p->x1 = p->y1 = 0;
}

/* Marks pixel (x, y) of the plane. */
static __forceinline void ua_mark(ua_plane *p, int x, int y) {
    p->mask[(size_t)y * p->w + x] = 1;
    if (p->x0 >= p->x1) {
        p->x0 = x;
        p->y0 = y;
        p->x1 = x + 1;
        p->y1 = y + 1;
        return;
    }
    if (x < p->x0) p->x0 = x;
    if (x >= p->x1) p->x1 = x + 1;
    if (y < p->y0) p->y0 = y;
    if (y >= p->y1) p->y1 = y + 1;
}

/* Premultiplied channels of a straight ARGB pixel: out[0..3] = a, r*a, g*a, b*a (each / 255). */
static __forceinline void ua_premul(unsigned int p, int out[4]) {
    unsigned int a = p >> 24;
    out[0] = (int)a;
    out[1] = (int)ua_div255(((p >> 16) & 0xFFu) * a);
    out[2] = (int)ua_div255(((p >> 8) & 0xFFu) * a);
    out[3] = (int)ua_div255((p & 0xFFu) * a);
}

static void ua_fill_block(unsigned int *art, int pitch, int x, int y, unsigned int p) {
    unsigned int *row = art + (size_t)y * UA_K * pitch + (size_t)x * UA_K;
    int j, i;
    for (j = 0; j < UA_K; ++j, row += pitch) {
        for (i = 0; i < UA_K; ++i) row[i] = p;
    }
}

/* Is the 4x4 block at `row` (straight ARGB, or opaque RGB when `opaque`; `big_pitch` pixels a row) within UA_TOL of
   the neighborhood of pixel (x, y) of `px` (w x h, straight ARGB), premultiplied, channel by channel? */
static int ua_block_fits_at(const unsigned int *row, int big_pitch, int opaque, const unsigned int *px, int w,
                            int h, int x, int y) {
    int sum[4] = {0, 0, 0, 0}, lo[4] = {255, 255, 255, 255}, hi[4] = {0, 0, 0, 0}, c[4], i, j;
    for (j = 0; j < UA_K; ++j, row += big_pitch) {
        for (i = 0; i < UA_K; ++i) {
            ua_premul(opaque ? (row[i] | 0xFF000000u) : row[i], c);
            sum[0] += c[0];
            sum[1] += c[1];
            sum[2] += c[2];
            sum[3] += c[3];
        }
    }
    for (j = y - 1; j <= y + 1; ++j) {
        if (j < 0 || j >= h) continue;
        for (i = x - 1; i <= x + 1; ++i) {
            int k;
            if (i < 0 || i >= w) continue;
            ua_premul(opaque ? (px[(size_t)j * w + i] | 0xFF000000u) : px[(size_t)j * w + i], c);
            for (k = 0; k < 4; ++k) {
                if (c[k] < lo[k]) lo[k] = c[k];
                if (c[k] > hi[k]) hi[k] = c[k];
            }
        }
    }
    for (i = 0; i < 4; ++i) {
        int avg = (sum[i] + UA_K * UA_K / 2) / (UA_K * UA_K);
        if (avg < lo[i] - UA_TOL || avg > hi[i] + UA_TOL) return 0;
    }
    return 1;
}

/* Checks the art against the original pixels `orig` (straight ARGB): off blocks made from the pixels (smoothly); 0
   when too many are off. */
static int ua_check_art(unsigned int *art, int pitch, const unsigned int *orig, int w, int h) {
    int x, y, bad = 0;
    ua_plane p;
    memset(&p, 0, sizeof p);
    p.w = w;
    p.h = h;
    p.mask = (unsigned char *)calloc((size_t)w * h, 1);
    for (y = 0; y < h; ++y) {
        for (x = 0; x < w; ++x) {
            if (!ua_block_fits_at(art + (size_t)y * UA_K * pitch + (size_t)x * UA_K, pitch, 0, orig, w, h, x, y)) {
                if (p.mask != NULL) {
                    ua_mark(&p, x, y);
                } else {
                    ua_fill_block(art, pitch, x, y, orig[(size_t)y * w + x]);
                }
                ++bad;
            }
        }
    }
    if (p.mask != NULL) {
        if ((long long)bad * 100 <= (long long)UA_MAX_BAD * w * h) {
            /* and the blocks two pixels around them: where the art is missing a part (a cell the patcher added to
               a sheet), the part's edge passes the check against its see-through neighbors */
            int pass;
            for (pass = 0; pass < 2 && bad > 0; ++pass) {
                for (y = 0; y < h; ++y) {
                    for (x = 0; x < w; ++x) {
                        unsigned char *m = p.mask + (size_t)y * w + x;
                        if (*m != 0) continue;
                        if ((x > 0 && m[-1] == pass + 1) || (x + 1 < w && m[1] == pass + 1) ||
                            (y > 0 && m[-w] == pass + 1) || (y + 1 < h && m[w] == pass + 1)) {
                            *m = (unsigned char)(pass + 2);
                        }
                    }
                }
            }
            for (y = 0; y < h; ++y) {
                for (x = 0; x < w; ++x) {
                    if (p.mask[(size_t)y * w + x] != 0) ua_mark(&p, x, y);
                }
            }
            p.pixels = orig;
            p.out = art;
            p.out_pitch = pitch;
            ua_smooth(&p);
        }
        free(p.mask);
    }
    return (long long)bad * 100 <= (long long)UA_MAX_BAD * w * h;
}

/* ---------------------------------------------------------------------------------------------- tracked surfaces */

/* A surface the game draws from: loaded from a named picture, or a recolored copy of another.  (Any other surface
   has no art: its draws are made from the screen.) */
enum { UA_NEW, UA_ART, UA_NONE, UA_WAIT };

typedef struct ua_entry {
    void *surface;
    struct ua_entry *next;              /* in its bucket */
    char *name;                         /* the game's name of the picture */
    int w, h;
    int state;                          /* UA_NEW art not tried (or let go), UA_ART on the GPU, UA_NONE none, UA_WAIT
                                           being decoded */
    unsigned int serial;                /* this art's number (a decoding's result finds its entry by it) */
    int changes;                        /* times the game changed the picture after its art was made */
    unsigned int *ref;                  /* w x h: the surface's pixels the art stands for (raw) */
    IDirect3DTexture9 *tex;             /* the art (straight ARGB, 4w x 4h) */
    void *parent;                       /* a recolored copy: the surface it was copied from, */
    unsigned int tint;                  /* and the color (0xRRGGBB) its pixels were multiplied by */
    int tone, bx, by;                   /* a toned copy of the sheet `name`: its tone (1..99) and place in the sheet */
    unsigned int used;                  /* the draw count when it was last drawn */
} ua_entry;

static ua_entry *ua_table[UA_BUCKETS];
static wchar_t ua_dir[1024];            /* "<DLL folder>\Upscaled Art\" */
static size_t ua_tex_bytes;
static int ua_compressed;                /* HDCompressed=1: art kept as DXT5/DXT1 (see ua_upload_art) */
#define UA_PX_BYTES ((size_t)(ua_compressed ? 1 : 4))   /* GPU bytes per art pixel (DXT1 counted as DXT5) */
static unsigned int ua_clock, ua_serial;

static unsigned int ua_bucket(const void *surface) { return (unsigned int)(((UINT_PTR)surface >> 4) % UA_BUCKETS); }

static ua_entry *ua_find(const void *surface) {
    ua_entry *e;
    for (e = ua_table[ua_bucket(surface)]; e != NULL; e = e->next) {
        if (e->surface == surface) return e;
    }
    return NULL;
}

static void ua_release(void *unknown) {
    if (unknown != NULL) IUnknown_Release((IUnknown *)unknown);
}

#define UA_RELEASE(x)        \
    do {                     \
        ua_release(x);       \
        (x) = NULL;          \
    } while (0)

static void ua_drop_art(ua_entry *e) {
    if (e->tex != NULL) ua_tex_bytes -= (size_t)e->w * e->h * UA_K * UA_K * UA_PX_BYTES;
    UA_RELEASE(e->tex);
    if (e->state == UA_ART) e->state = UA_NEW;
}

/* The surface is freed (or loaded again under another name): forget it. */
static void ua_forget(const void *surface) {
    ua_entry **at = &ua_table[ua_bucket(surface)];
    while (*at != NULL) {
        ua_entry *e = *at;
        if (e->surface == surface) {
            *at = e->next;
            ua_drop_art(e);
            free(e->ref);
            free(e->name);
            free(e);
            return;
        }
        at = &e->next;
    }
}

static ua_entry *ua_track(void *surface) {
    ua_entry *e = (ua_entry *)calloc(1, sizeof *e);
    if (e == NULL) return NULL;
    e->surface = surface;
    e->serial = ++ua_serial;
    e->next = ua_table[ua_bucket(surface)];
    ua_table[ua_bucket(surface)] = e;
    return e;
}

static int ua_skin_name(char *name);

/* The game's loader made `surface` from the picture `name`. */
static void ua_loaded(void *surface, const char *name) {
    ua_entry *e;
    size_t n;
    if (surface == NULL || name == NULL) return;
    ua_forget(surface);
    n = strlen(name);
    if (n == 0 || n > 200) return;
    e = ua_track(surface);
    if (e == NULL) return;
    e->name = (char *)malloc(n + 1);
    if (e->name == NULL) {
        ua_forget(surface);
        return;
    }
    memcpy(e->name, name, n + 1);
    e->tone = ua_skin_name(e->name);   /* (VV's toned sheets) */
}

/* The game made `surface` as a toned copy (tone 1..99) of the part of `base` (a loaded sheet) from (bx, by) on, its
   size (VF: skin toned in memory): its art is the sheet's art toned (see ua_tone_pixels). */
static void ua_toned(void *surface, void *base, int tone, int bx, int by) {
    ua_entry *b = ua_find(base), *e;
    size_t n;
    if (surface == NULL || surface == base || b == NULL || b->name == NULL || tone < 1 || tone > 99 || bx < 0 ||
        by < 0) {
        return;
    }
    e = ua_find(surface);
    if (e != NULL && e->tone == tone && e->bx == bx && e->by == by && e->name != NULL && strcmp(e->name, b->name) == 0) {
        return;
    }
    ua_forget(surface);
    e = ua_track(surface);
    if (e == NULL) return;
    n = strlen(b->name);
    e->name = (char *)malloc(n + 1);
    if (e->name == NULL) {
        ua_forget(surface);
        return;
    }
    memcpy(e->name, b->name, n + 1);
    e->tone = tone;
    e->bx = bx;
    e->by = by;
}

/* The game made `surface` as a copy of `parent` with each pixel's color times `rgb` (0xRRGGBB; its text in a
   color): its art is the parent's art in that color. */
static void ua_recolored(void *surface, void *parent, unsigned int rgb) {
    ua_entry *e;
    if (surface == NULL || parent == NULL || surface == parent) return;
    e = ua_find(surface);
    if (e != NULL && e->parent == parent && e->tint == (rgb & 0xFFFFFFu)) return;
    ua_forget(surface);
    e = ua_track(surface);
    if (e == NULL) return;
    e->parent = parent;
    e->tint = rgb & 0xFFFFFFu;
}

/* "<dir>\<key>.png" for the picture name (lower case, '/' as '\'), with prefix ("" or "images\") first. */
static int ua_art_path(wchar_t *path, const char *prefix, const char *name) {
    size_t at = wcslen(ua_dir), i;
    if (at == 0) return 0;
    memcpy(path, ua_dir, at * sizeof(wchar_t));
    for (i = 0; prefix[i] != 0; ++i) path[at++] = (wchar_t)prefix[i];
    for (i = 0; name[i] != 0; ++i) {
        unsigned char c = (unsigned char)name[i];
        if (at + 8 >= 1024 || c < 0x20 || c >= 0x80 || c == ':' || (c == '.' && name[i + 1] == '.')) return 0;
        if (c == '/') c = '\\';
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c - 'A' + 'a');
        if (c == '\\' && at > 0 && path[at - 1] == L'\\') continue;
        path[at++] = (wchar_t)c;
    }
    memcpy(path + at, L".png", 5 * sizeof(wchar_t));
    return 1;
}

#ifndef UA_HARNESS   /* (the test harness reads its art from memory) */
#include <wincodec.h>

typedef HRESULT(WINAPI *ua_co_init_fn)(LPVOID, DWORD);
typedef HRESULT(WINAPI *ua_co_create_fn)(REFCLSID, LPUNKNOWN, DWORD, REFIID, LPVOID *);

static const GUID UA_CLSID_WIC = {0xcacaf262, 0x9370, 0x4615, {0xa1, 0x3b, 0x9f, 0x55, 0x39, 0xda, 0x4c, 0x0a}};
static const GUID UA_IID_WIC = {0xec5ec8a9, 0xc395, 0x4314, {0x9c, 0x77, 0x54, 0xd7, 0xa9, 0x35, 0xff, 0x70}};
static const GUID UA_WIC_BGRA = {0x6fddc324, 0x4e03, 0x4bfe, {0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, 0x0f}};

/* The art file decoded (Windows Imaging Component, on the worker thread) as straight ARGB, w x h (malloc); NULL
   when there is none. */
static unsigned int *ua_decode(const wchar_t *path, int *w, int *h) {
    static IWICImagingFactory *factory;
    static int tried;
    IWICBitmapDecoder *decoder = NULL;
    IWICBitmapFrameDecode *frame = NULL;
    IWICFormatConverter *converter = NULL;
    unsigned int *pixels = NULL;
    UINT fw = 0, fh = 0;
    if (!tried) {
        HMODULE ole = LoadLibraryExW(L"ole32.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
        ua_co_init_fn co_init = ole != NULL ? (ua_co_init_fn)GetProcAddress(ole, "CoInitializeEx") : NULL;
        ua_co_create_fn co_create = ole != NULL ? (ua_co_create_fn)GetProcAddress(ole, "CoCreateInstance") : NULL;
        tried = 1;
        if (co_init == NULL || co_create == NULL || FAILED(co_init(NULL, COINIT_MULTITHREADED)) ||
            FAILED(co_create(&UA_CLSID_WIC, NULL, CLSCTX_INPROC_SERVER, &UA_IID_WIC, (void **)&factory))) {
            factory = NULL;
        }
    }
    if (factory == NULL) return NULL;
    if (SUCCEEDED(IWICImagingFactory_CreateDecoderFromFilename(factory, path, NULL, GENERIC_READ,
                                                               WICDecodeMetadataCacheOnDemand, &decoder)) &&
        SUCCEEDED(IWICBitmapDecoder_GetFrame(decoder, 0, &frame)) &&
        SUCCEEDED(IWICBitmapFrameDecode_GetSize(frame, &fw, &fh)) && fw > 0 && fh > 0 && fw <= 16384 &&
        fh <= 16384 && (unsigned long long)fw * fh <= (64ull << 20) &&
        SUCCEEDED(IWICImagingFactory_CreateFormatConverter(factory, &converter)) &&
        SUCCEEDED(IWICFormatConverter_Initialize(converter, (IWICBitmapSource *)frame, &UA_WIC_BGRA,
                                                 WICBitmapDitherTypeNone, NULL, 0.0, WICBitmapPaletteTypeCustom)) &&
        (pixels = (unsigned int *)malloc((size_t)fw * fh * 4)) != NULL &&
        FAILED(IWICFormatConverter_CopyPixels(converter, NULL, fw * 4, fw * fh * 4, (BYTE *)pixels))) {
        free(pixels);
        pixels = NULL;
    }
    if (converter != NULL) IWICFormatConverter_Release(converter);
    if (frame != NULL) IWICBitmapFrameDecode_Release(frame);
    if (decoder != NULL) IWICBitmapDecoder_Release(decoder);
    *w = (int)fw;
    *h = (int)fh;
    return pixels;
}
#endif

/* --------------------------------------------------------------------------------------------- the worker thread */

/* A picture's art to decode, check and upload (the worker), then hand to its entry (ua_collect). */
typedef struct ua_job {
    struct ua_job *next;
    void *surface;
    unsigned int serial;
    char *name;
    int w, h;
    unsigned int *ref;                  /* the picture's pixels (raw, of format f) */
    ua_format f;
    int tone, bx, by;                   /* a toned copy (see ua_tone_pixels) */
    IDirect3DDevice9Ex *dev;
    unsigned int dev_serial;
    IDirect3DTexture9 *tex;             /* the result, or NULL: no art */
} ua_job;

static CRITICAL_SECTION ua_jobs_lock;
static HANDLE ua_jobs_wake;
static ua_job *ua_todo, *ua_done;
static int ua_jobs;                     /* queued or being done */
static int ua_worker_state;             /* 0 not started, 1 running, 2 could not start */
static IDirect3DDevice9Ex *ua_dev;
static unsigned int ua_dev_serial;

/* HDCompressed=1 (the owner: "Both: a setting"): art is kept on the GPU as DXT5 (DXT1 where it is all opaque), a
   quarter of the memory or less, a little softer -- for weak computers, where all the art then stays loaded.  The
   GPU block check still holds: a block the compression made too far off falls back like any other. */

static unsigned short ua_565(int r, int g, int b) {
    return (unsigned short)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
}

static unsigned int ua_from565(unsigned short v) {
    unsigned int r = (v >> 11) & 0x1Fu, g = (v >> 5) & 0x3Fu, b = v & 0x1Fu;
    return ((r << 3 | r >> 2) << 16) | ((g << 2 | g >> 4) << 8) | (b << 3 | b >> 2);
}

/* One 4x4 block's colors (DXT1 4-color mode: bounding box inset by 1/16, nearest of 4), 8 bytes. */
static void ua_dxt_color(const unsigned int px[16], unsigned char *out) {
    int lo[3] = {255, 255, 255}, hi[3] = {0, 0, 0}, i, c, k;
    unsigned int pal[4], idx = 0;
    unsigned short c0, c1;
    for (i = 0; i < 16; ++i) {
        for (c = 0; c < 3; ++c) {
            int v = (int)((px[i] >> (16 - 8 * c)) & 0xFFu);
            if (v < lo[c]) lo[c] = v;
            if (v > hi[c]) hi[c] = v;
        }
    }
    for (c = 0; c < 3; ++c) {
        int in = (hi[c] - lo[c]) >> 4;
        lo[c] += in;
        hi[c] -= in;
    }
    c0 = ua_565(hi[0], hi[1], hi[2]);
    c1 = ua_565(lo[0], lo[1], lo[2]);
    if (c0 < c1) {
        unsigned short s = c0;
        c0 = c1;
        c1 = s;
    }
    pal[0] = ua_from565(c0);
    pal[1] = ua_from565(c1);
    pal[2] = pal[3] = 0;
    for (c = 0; c < 24; c += 8) {
        unsigned int a = (pal[0] >> c) & 0xFFu, b = (pal[1] >> c) & 0xFFu;
        pal[2] |= ((2 * a + b + 1) / 3) << c;
        pal[3] |= ((a + 2 * b + 1) / 3) << c;
    }
    if (c0 != c1) {
        for (i = 0; i < 16; ++i) {
            int best = 0, bd = 1 << 30;
            for (k = 0; k < 4; ++k) {
                int d = 0;
                for (c = 0; c < 24; c += 8) {
                    int e = (int)((px[i] >> c) & 0xFFu) - (int)((pal[k] >> c) & 0xFFu);
                    d += e * e;
                }
                if (d < bd) {
                    bd = d;
                    best = k;
                }
            }
            idx |= (unsigned int)best << (2 * i);
        }
    }
    out[0] = (unsigned char)c0;
    out[1] = (unsigned char)(c0 >> 8);
    out[2] = (unsigned char)c1;
    out[3] = (unsigned char)(c1 >> 8);
    memcpy(out + 4, &idx, 4);
}

/* One block's alpha (DXT5, 8-value mode), 8 bytes. */
static void ua_dxt_alpha(const unsigned int px[16], unsigned char *out) {
    int a0 = 0, a1 = 255, i, k, pal[8];
    unsigned long long bits = 0;
    for (i = 0; i < 16; ++i) {
        int a = (int)(px[i] >> 24);
        if (a > a0) a0 = a;
        if (a < a1) a1 = a;
    }
    out[0] = (unsigned char)a0;
    out[1] = (unsigned char)a1;
    pal[0] = a0;
    pal[1] = a1;
    for (k = 1; k < 7; ++k) pal[k + 1] = ((7 - k) * a0 + k * a1 + 3) / 7;
    if (a0 != a1) {
        for (i = 0; i < 16; ++i) {
            int a = (int)(px[i] >> 24), best = 0, bd = 1 << 30;
            for (k = 0; k < 8; ++k) {
                int d = a > pal[k] ? a - pal[k] : pal[k] - a;
                if (d < bd) {
                    bd = d;
                    best = k;
                }
            }
            bits |= (unsigned long long)best << (3 * i);
        }
    }
    for (i = 0; i < 6; ++i) out[2 + i] = (unsigned char)(bits >> (8 * i));
}

/* The art as DXT5 (or DXT1) blocks into the locked texture; w, h multiples of 4. */
static void ua_dxt(const unsigned int *art, int w, int h, int dxt1, unsigned char *bits, int pitch) {
    unsigned int px[16];
    int bx, by, i;
    for (by = 0; by < h; by += 4) {
        unsigned char *out = bits + (size_t)(by / 4) * pitch;
        for (bx = 0; bx < w; bx += 4) {
            for (i = 0; i < 16; ++i) px[i] = art[(size_t)(by + i / 4) * w + bx + i % 4];
            if (!dxt1) {
                ua_dxt_alpha(px, out);
                out += 8;
            }
            ua_dxt_color(px, out);
            out += 8;
        }
    }
}

/* The checked art as a texture of `dev` (the device is multithreaded): as it is, or compressed (HDCompressed). */
static IDirect3DTexture9 *ua_upload_art(IDirect3DDevice9Ex *dev, const unsigned int *art, int w, int h) {
    IDirect3DDevice9 *d = (IDirect3DDevice9 *)dev;
    IDirect3DTexture9 *sys = NULL, *tex = NULL;
    D3DLOCKED_RECT locked;
    D3DFORMAT fmt = D3DFMT_A8R8G8B8;
    int y;
    if (ua_compressed && w % 4 == 0 && h % 4 == 0 && w >= 16 && h >= 16) {
        size_t i, n = (size_t)w * h;
        fmt = D3DFMT_DXT1;
        for (i = 0; i < n; ++i) {
            if ((art[i] >> 24) != 0xFFu) {
                fmt = D3DFMT_DXT5;
                break;
            }
        }
    }
    if (FAILED(IDirect3DDevice9_CreateTexture(d, w, h, 1, 0, fmt, D3DPOOL_SYSTEMMEM, &sys, NULL))) {
        if (fmt == D3DFMT_A8R8G8B8) return NULL;
        fmt = D3DFMT_A8R8G8B8;   /* (no DXT: as it is) */
        if (FAILED(IDirect3DDevice9_CreateTexture(d, w, h, 1, 0, fmt, D3DPOOL_SYSTEMMEM, &sys, NULL))) return NULL;
    }
    if (SUCCEEDED(IDirect3DTexture9_LockRect(sys, 0, &locked, NULL, 0))) {
        if (fmt != D3DFMT_A8R8G8B8) {
            ua_dxt(art, w, h, fmt == D3DFMT_DXT1, (unsigned char *)locked.pBits, locked.Pitch);
        } else {
            for (y = 0; y < h; ++y) {
                memcpy((unsigned char *)locked.pBits + (size_t)y * locked.Pitch, art + (size_t)y * w, (size_t)w * 4);
            }
        }
        IDirect3DTexture9_UnlockRect(sys, 0);
        if (SUCCEEDED(IDirect3DDevice9_CreateTexture(d, w, h, 1, 0, fmt, D3DPOOL_DEFAULT, &tex, NULL)) &&
            FAILED(IDirect3DDevice9_UpdateTexture(d, (IDirect3DBaseTexture9 *)sys, (IDirect3DBaseTexture9 *)tex))) {
            UA_RELEASE(tex);
        }
    }
    IDirect3DTexture9_Release(sys);
    return tex;
}

/* ---------------------------------------------------------------------------------- skin tones (kit v8) */

/* A toned copy of a sheet (VV: a toned sheet loaded as "vvfp_skin_NN_<sheet>"; VF: ua_toned, a part of a sheet
   recolored in memory): its art is the sheet's 4x art toned on the worker with the sheet's data in the art folder,
   written by each patcher at patch time (the format agreed by the FP, VV and VF chats, 2026-12-10):
     hd_mask_<sheet>.png     1x, the sheet's size: the skin share 0..255 in red (r=g=b=a)
     hd_lut_NN_<sheet>.png   256 wide, one row per cell (row = cell y * columns + cell x): the toned color of each
                             luminance (77R + 150G + 29B) >> 8 of the untoned color, for tone NN
     hd_cells_<sheet>.txt    "cw ch": the sheet's cell size
   Each 4x pixel: lerp(art, lut[its cell][its luminance], the mask at that point (bilinear from 1x)).  The toned art
   is then checked against the toned picture the game drew like any art (each 4x4 block must average back to it), so
   data that is off loses detail, never shows wrong; only the tones on screen are made, and the art cache keeps them. */
static void ua_tone_pixels(const unsigned int *art, int aw, int ah, const unsigned int *mask, const unsigned int *lut,
                           int lut_rows, int cw, int ch, int bx, int by, int ow, int oh, unsigned int *out) {
    int cols = cw > 0 ? (aw / UA_K) / cw : 0, mw = aw / UA_K, mh = ah / UA_K, X, Y, c;
    for (Y = 0; Y < oh; ++Y) {
        int gy = by * UA_K + Y;
        float fy = ((float)gy + 0.5f) / UA_K - 0.5f;
        int y0 = fy < 0.0f ? 0 : (int)fy, y1 = y0 + 1 < mh ? y0 + 1 : mh - 1;
        float wy = fy < 0.0f ? 0.0f : fy - (float)y0;
        for (X = 0; X < ow; ++X) {
            int gx = bx * UA_K + X, cell, lum, m;
            float fx = ((float)gx + 0.5f) / UA_K - 0.5f, wx, top, bot;
            int x0 = fx < 0.0f ? 0 : (int)fx, x1 = x0 + 1 < mw ? x0 + 1 : mw - 1;
            unsigned int a = art[(size_t)gy * aw + gx], t, r = 0;
            wx = fx < 0.0f ? 0.0f : fx - (float)x0;
            top = (float)((mask[(size_t)y0 * mw + x0] >> 16) & 0xFFu) * (1.0f - wx) +
                  (float)((mask[(size_t)y0 * mw + x1] >> 16) & 0xFFu) * wx;
            bot = (float)((mask[(size_t)y1 * mw + x0] >> 16) & 0xFFu) * (1.0f - wx) +
                  (float)((mask[(size_t)y1 * mw + x1] >> 16) & 0xFFu) * wx;
            m = (int)(top * (1.0f - wy) + bot * wy + 0.5f);
            cell = cols > 0 && (gx / UA_K) / cw < cols ? (gx / UA_K) / cw + ((gy / UA_K) / ch) * cols : lut_rows;
            if (m <= 0 || cell >= lut_rows) {
                out[(size_t)Y * ow + X] = a;
                continue;
            }
            lum = (int)((77u * ((a >> 16) & 0xFFu) + 150u * ((a >> 8) & 0xFFu) + 29u * (a & 0xFFu)) >> 8);
            t = lut[(size_t)cell * 256 + lum];
            for (c = 0; c < 24; c += 8) {
                int v = (int)((a >> c) & 0xFFu), w = (int)((t >> c) & 0xFFu);
                r |= (unsigned int)(v + ((w - v) * m + (w >= v ? 127 : -127)) / 255) << c;
            }
            out[(size_t)Y * ow + X] = (a & 0xFF000000u) | r;
        }
    }
}

/* "...vvfp_skin_NN_<sheet>" (or vffp_): the name made "...<sheet>" and NN returned; else 0. */
static int ua_skin_name(char *name) {
    char *base = name, *p;
    for (p = name; *p != 0; ++p) {
        if (*p == '/' || *p == '\\') base = p + 1;
    }
    if ((_strnicmp(base, "vvfp_skin_", 10) == 0 || _strnicmp(base, "vffp_skin_", 10) == 0) && base[10] >= '0' &&
        base[10] <= '9' && base[11] >= '0' && base[11] <= '9' && base[12] == '_' && base[13] != 0) {
        int tone = (base[10] - '0') * 10 + (base[11] - '0');
        memmove(base, base + 13, strlen(base + 13) + 1);
        return tone;
    }
    return 0;
}

/* ------------------------------------------------------------------------------- the art cache (kit v8) */

/* Checked art kept on disk (the owner: "cache all the graphics once and load once"): a picture's art, once decoded
   and checked against the game's picture, is written to "%LOCALAPPDATA%\picture_kit\art-cache\<game>\" packed
   losslessly (Windows' XPRESS; raw where that is missing), keyed by the art file's path, size and time, and by the
   game's pixels.  A later run reads it back instead of decoding and checking (several times faster), and loads the
   most recently used art onto the GPU while the worker has nothing else to do, so a new screen's art is ready when
   it is first drawn.  Each file carries a checksum and is made again when it does not match; the folder may be
   deleted at any time.  Never the game's folder or its saves. */
#ifndef UA_HARNESS
#define UA_CACHE_MAGIC 0x32434155u               /* "UAC2" */
#define UA_PRELOAD_BUDGET (ua_tex_budget / 3)   /* art loaded ahead onto the GPU (bytes) */
#define UA_MAX_PRELOAD 2048

typedef struct {
    unsigned int magic, w, h, raw_crc;
    unsigned long long art_size, art_time;
    unsigned int packed, packed_size;
} ua_cache_head;

typedef BOOL(WINAPI *ua_mk_fn)(DWORD, void *, void **);
typedef BOOL(WINAPI *ua_pack_fn)(void *, const void *, SIZE_T, void *, SIZE_T, SIZE_T *);
static ua_pack_fn ua_compress, ua_decompress;
static void *ua_compressor, *ua_decompressor;
static wchar_t ua_cache_dir[1024];
static int ua_cache_state;                       /* 0 not tried, 1 ready, 2 none */
static unsigned int ua_crc_table[256];

static unsigned int ua_crc32(const void *data, size_t n, unsigned int crc) {
    const unsigned char *p = (const unsigned char *)data;
    crc = ~crc;
    while (n-- > 0) crc = ua_crc_table[(crc ^ *p++) & 0xFFu] ^ (crc >> 8);
    return ~crc;
}

static int ua_cache_ready(void) {
    wchar_t base[600];
    DWORD n;
    unsigned int k, c, i;
    if (ua_cache_state != 0) return ua_cache_state == 1;
    ua_cache_state = 2;
    for (k = 0; k < 256; ++k) {
        for (c = k, i = 0; i < 8; ++i) c = (c & 1u) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        ua_crc_table[k] = c;
    }
    n = GetEnvironmentVariableW(L"LOCALAPPDATA", base, 600);
    if (n == 0 || n >= 500) return 0;
    wcscat_s(base, 600, L"\\picture_kit");
    CreateDirectoryW(base, NULL);
    wcscat_s(base, 600, L"\\art-cache");
    CreateDirectoryW(base, NULL);
    swprintf_s(ua_cache_dir, 1024, L"%s\\%08x\\", base, ua_crc32(ua_dir, wcslen(ua_dir) * sizeof(wchar_t), 0));
    CreateDirectoryW(ua_cache_dir, NULL);
    if (GetFileAttributesW(ua_cache_dir) == INVALID_FILE_ATTRIBUTES) return 0;
    {
        HMODULE cab = LoadLibraryExW(L"cabinet.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
        ua_mk_fn mk_c = cab ? (ua_mk_fn)GetProcAddress(cab, "CreateCompressor") : NULL;
        ua_mk_fn mk_d = cab ? (ua_mk_fn)GetProcAddress(cab, "CreateDecompressor") : NULL;
        ua_compress = cab ? (ua_pack_fn)GetProcAddress(cab, "Compress") : NULL;
        ua_decompress = cab ? (ua_pack_fn)GetProcAddress(cab, "Decompress") : NULL;
        /* XPRESS (3), raw (no block header: the size is in our own header) */
        if (mk_c == NULL || mk_d == NULL || ua_compress == NULL || ua_decompress == NULL ||
            !mk_c(3u | 0x20000000u, NULL, &ua_compressor) || !mk_d(3u | 0x20000000u, NULL, &ua_decompressor)) {
            ua_compressor = ua_decompressor = NULL;
        }
    }
    ua_cache_state = 1;
    return 1;
}

static void ua_cache_name(wchar_t *out, unsigned int key_path, unsigned int key_pixels, int w, int h) {
    swprintf_s(out, 1024, L"%s%08x-%08x-%dx%d.uac", ua_cache_dir, key_path, key_pixels, w, h);
}

/* The cached art (malloc, w x h straight ARGB) if it is there and right; NULL otherwise. */
static unsigned int *ua_cache_read(const wchar_t *file, int w, int h, unsigned long long size, unsigned long long time) {
    HANDLE f = CreateFileW(file, GENERIC_READ | FILE_WRITE_ATTRIBUTES, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                           FILE_FLAG_SEQUENTIAL_SCAN, NULL);
    ua_cache_head head;
    unsigned int *art = NULL;
    void *packed = NULL;
    DWORD got = 0;
    size_t bytes = (size_t)w * h * 4;
    SIZE_T out = 0;
    if (f == INVALID_HANDLE_VALUE) return NULL;
    if (ReadFile(f, &head, sizeof head, &got, NULL) && got == sizeof head && head.magic == UA_CACHE_MAGIC &&
        head.w == (unsigned int)w && head.h == (unsigned int)h && head.art_size == size && head.art_time == time &&
        head.packed_size <= bytes && (!head.packed || ua_decompressor != NULL) &&
        (art = (unsigned int *)malloc(bytes)) != NULL) {
        if (head.packed) {
            packed = malloc(head.packed_size);
            if (packed == NULL || !ReadFile(f, packed, head.packed_size, &got, NULL) || got != head.packed_size ||
                !ua_decompress(ua_decompressor, packed, head.packed_size, art, bytes, &out) || out != bytes) {
                out = 0;
            }
            free(packed);
        } else if (ReadFile(f, art, (DWORD)bytes, &got, NULL) && got == bytes) {
            out = bytes;
        }
        if (out != bytes || ua_crc32(art, bytes, 0) != head.raw_crc) {
            free(art);
            art = NULL;
        } else {   /* (its time is the order art is loaded ahead next run: most recently used first) */
            FILETIME now;
            GetSystemTimeAsFileTime(&now);
            SetFileTime(f, NULL, NULL, &now);
        }
    }
    CloseHandle(f);
    return art;
}

static void ua_cache_write(const wchar_t *file, const unsigned int *art, int w, int h, unsigned long long size,
                           unsigned long long time) {
    wchar_t temp[1040];
    ua_cache_head head;
    size_t bytes = (size_t)w * h * 4;
    void *packed = NULL;
    SIZE_T packed_size = 0;
    HANDLE f;
    DWORD put = 0;
    int ok;
    memset(&head, 0, sizeof head);
    head.magic = UA_CACHE_MAGIC;
    head.w = (unsigned int)w;
    head.h = (unsigned int)h;
    head.raw_crc = ua_crc32(art, bytes, 0);
    head.art_size = size;
    head.art_time = time;
    if (ua_compressor != NULL && (packed = malloc(bytes)) != NULL &&
        ua_compress(ua_compressor, art, bytes, packed, bytes, &packed_size) && packed_size > 0 && packed_size < bytes) {
        head.packed = 1;
        head.packed_size = (unsigned int)packed_size;
    } else {
        head.packed_size = (unsigned int)bytes;
    }
    swprintf_s(temp, 1040, L"%s.tmp", file);
    f = CreateFileW(temp, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f != INVALID_HANDLE_VALUE) {
        ok = WriteFile(f, &head, sizeof head, &put, NULL) && put == sizeof head &&
             WriteFile(f, head.packed ? packed : art, head.packed_size, &put, NULL) && put == head.packed_size;
        CloseHandle(f);
        if (!ok || !MoveFileExW(temp, file, MOVEFILE_REPLACE_EXISTING)) DeleteFileW(temp);
    }
    free(packed);
}

/* Art loaded ahead onto the GPU (the worker's own: only it uses this list). */
static struct {
    wchar_t name[64];                            /* the cache file's name (its keys) */
    unsigned long long art_size, art_time;       /* the stamp it was made for (a take must match it) */
    size_t bytes;
    IDirect3DTexture9 *tex;
} ua_pre[UA_MAX_PRELOAD];
static int ua_npre, ua_pre_next = -1;            /* -1: not listed yet */
static wchar_t ua_pre_list[UA_MAX_PRELOAD][64];
static int ua_pre_count;
static IDirect3DDevice9Ex *ua_pre_dev;
static unsigned int ua_pre_serial;
static size_t ua_pre_bytes;

static void ua_pre_drop(void) {
    int i;
    for (i = 0; i < ua_npre; ++i) ua_release(ua_pre[i].tex);
    ua_npre = 0;
    ua_pre_next = -1;
    ua_pre_bytes = 0;
    UA_RELEASE(ua_pre_dev);
}

/* The cache files, most recently used first. */
static void ua_pre_listing(void) {
    static FILETIME times[UA_MAX_PRELOAD];
    WIN32_FIND_DATAW fd;
    wchar_t pattern[1040];
    HANDLE h;
    int i, k;
    ua_pre_count = 0;
    ua_pre_next = 0;
    swprintf_s(pattern, 1040, L"%s*.uac", ua_cache_dir);
    h = FindFirstFileW(pattern, &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        if (wcslen(fd.cFileName) >= 64 || ua_pre_count == UA_MAX_PRELOAD) continue;
        for (i = ua_pre_count; i > 0 && CompareFileTime(&times[i - 1], &fd.ftLastWriteTime) < 0; --i) {
            times[i] = times[i - 1];
            wcscpy_s(ua_pre_list[i], 64, ua_pre_list[i - 1]);
        }
        times[i] = fd.ftLastWriteTime;
        wcscpy_s(ua_pre_list[i], 64, fd.cFileName);
        ++ua_pre_count;
    } while (FindNextFileW(h, &fd));
    FindClose(h);
    (void)k;
}

/* Loads the next cached art ahead (the worker, when it has nothing else to do).  0 when there is no more to load. */
static int ua_pre_load_one(void) {
    wchar_t file[1040];
    unsigned int kp, kx;
    int w, h;
    unsigned int *art;
    if (ua_pre_dev == NULL || ua_pre_next < 0 || ua_pre_next >= ua_pre_count || ua_npre == UA_MAX_PRELOAD) return 0;
    if (swscanf_s(ua_pre_list[ua_pre_next], L"%8x-%8x-%dx%d.uac", &kp, &kx, &w, &h) == 4 && w > 0 && h > 0 &&
        w <= 4096 * UA_K && h <= 4096 * UA_K) {
        HANDLE f;
        ua_cache_head head;
        DWORD got = 0;
        swprintf_s(file, 1040, L"%s%s", ua_cache_dir, ua_pre_list[ua_pre_next]);
        f = CreateFileW(file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        if (f != INVALID_HANDLE_VALUE) {
            int ok = ReadFile(f, &head, sizeof head, &got, NULL) && got == sizeof head && head.magic == UA_CACHE_MAGIC;
            CloseHandle(f);
            if (ok && (size_t)w * h * UA_PX_BYTES + ua_pre_bytes <= UA_PRELOAD_BUDGET &&
                (art = ua_cache_read(file, w, h, head.art_size, head.art_time)) != NULL) {
                IDirect3DTexture9 *tex = ua_upload_art(ua_pre_dev, art, w, h);
                free(art);
                if (tex != NULL) {
                    wcscpy_s(ua_pre[ua_npre].name, 64, ua_pre_list[ua_pre_next]);
                    ua_pre[ua_npre].art_size = head.art_size;
                    ua_pre[ua_npre].art_time = head.art_time;
                    ua_pre[ua_npre].bytes = (size_t)w * h * UA_PX_BYTES;
                    ua_pre_bytes += ua_pre[ua_npre].bytes;
                    ua_pre[ua_npre++].tex = tex;
                }
            }
        }
    }
    ++ua_pre_next;
    return 1;
}

/* The art loaded ahead for this cache file and stamp (its texture handed over), or NULL.  Art loaded ahead for an
   older stamp (the patcher wrote new art or skin data since) is let go. */
static IDirect3DTexture9 *ua_pre_take(const wchar_t *file, unsigned long long art_size, unsigned long long art_time) {
    const wchar_t *name = wcsrchr(file, L'\\');
    int i;
    name = name != NULL ? name + 1 : file;
    for (i = 0; i < ua_npre; ++i) {
        if (wcscmp(ua_pre[i].name, name) == 0) {
            IDirect3DTexture9 *tex = ua_pre[i].tex;
            int same = ua_pre[i].art_size == art_size && ua_pre[i].art_time == art_time;
            ua_pre_bytes -= ua_pre[i].bytes;
            ua_pre[i] = ua_pre[--ua_npre];
            if (same) return tex;
            ua_release(tex);
            return NULL;
        }
    }
    return NULL;
}
#endif

/* The sheet's skin data file `prefix`<sheet>`ext` beside its art file. */
static int ua_skin_file(wchar_t *out, const wchar_t *art_path, const wchar_t *prefix, const wchar_t *ext) {
    const wchar_t *slash = wcsrchr(art_path, L'\\');
    size_t dir = slash != NULL ? (size_t)(slash - art_path) + 1 : 0, len = wcslen(art_path);
    if (len < dir + 5) return 0;
    return swprintf_s(out, 1040, L"%.*s%s%.*s%s", (int)dir, art_path, prefix, (int)(len - dir - 4), art_path + dir,
                      ext) > 0;
}

/* The toned art's own stamp (its mask, tone table and cells files' sizes and times, folded into the art file's), so a
   cached toned art is made again when the patcher writes new skin data.  0 when a file is missing. */
static int ua_skin_stamp(const wchar_t *art_path, int tone, unsigned long long *size, unsigned long long *time) {
    wchar_t f[1040], lut[16];
    WIN32_FILE_ATTRIBUTE_DATA fa;
    int i;
    swprintf_s(lut, 16, L"hd_lut_%02d_", tone);
    for (i = 0; i < 3; ++i) {
        if (!ua_skin_file(f, art_path, i == 0 ? L"hd_mask_" : i == 1 ? lut : L"hd_cells_", i == 2 ? L".txt" : L".png") ||
            !GetFileAttributesExW(f, GetFileExInfoStandard, &fa)) {
            return 0;
        }
        *size = *size * 31u + (((unsigned long long)fa.nFileSizeHigh << 32) | fa.nFileSizeLow);
        *time = *time * 131u + (((unsigned long long)fa.ftLastWriteTime.dwHighDateTime << 32) |
                                fa.ftLastWriteTime.dwLowDateTime);
    }
    return 1;
}

/* The job's toned art (malloc, its w x h times 4) from the sheet's art and skin data; NULL when they don't fit. */
static unsigned int *ua_tone_job(const wchar_t *art_path, const unsigned int *art, int aw, int ah, const ua_job *j) {
    wchar_t f[1040], lut_name[16];
    unsigned int *mask = NULL, *lut = NULL, *out = NULL;
    int mw = 0, mh = 0, lw = 0, lh = 0, cw = 0, ch = 0;
    char text[64];
    DWORD got = 0;
    HANDLE h;
    if (!ua_skin_file(f, art_path, L"hd_cells_", L".txt")) return NULL;
    h = CreateFileW(f, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (h == INVALID_HANDLE_VALUE) return NULL;
    if (!ReadFile(h, text, sizeof text - 1, &got, NULL)) got = 0;
    CloseHandle(h);
    text[got] = 0;
    {   /* "cw ch" */
        const char *s = text;
        while (*s == ' ' || *s == '\t') ++s;
        while (*s >= '0' && *s <= '9' && cw < 100000) cw = cw * 10 + (*s++ - '0');
        while (*s == ' ' || *s == '\t' || *s == ',') ++s;
        while (*s >= '0' && *s <= '9' && ch < 100000) ch = ch * 10 + (*s++ - '0');
    }
    if (cw <= 0 || ch <= 0) return NULL;
    swprintf_s(lut_name, 16, L"hd_lut_%02d_", j->tone);
    if (ua_skin_file(f, art_path, L"hd_mask_", L".png")) mask = ua_decode(f, &mw, &mh);
    if (ua_skin_file(f, art_path, lut_name, L".png")) lut = ua_decode(f, &lw, &lh);
    if (mask != NULL && lut != NULL && mw * UA_K == aw && mh * UA_K == ah && lw == 256 && lh > 0 &&
        (out = (unsigned int *)malloc((size_t)j->w * j->h * UA_K * UA_K * 4)) != NULL) {
        ua_tone_pixels(art, aw, ah, mask, lut, lh, cw, ch, j->bx, j->by, j->w * UA_K, j->h * UA_K, out);
    }
    free(mask);
    free(lut);
    return out;
}

/* The picture's art file (by its name, then without "images\", then in "images\"), checked against its pixels:   from the cache when it is there (loaded ahead, or read back), else decoded, checked and cached. */
static void ua_do_job(ua_job *j) {
    static const char *const prefixes[3] = {"", "images\\", ""};
    const char *bare = j->name;
    wchar_t path[1024];
    unsigned int *art = NULL, *orig;
    int aw = 0, ah = 0, i;
#ifndef UA_HARNESS
    wchar_t cache_file[1040];
    unsigned long long art_size = 0, art_time = 0;
    int cached = 0;
    if (ua_cache_ready() && (ua_pre_dev != j->dev || ua_pre_serial != j->dev_serial)) {   /* (a new device) */
        ua_pre_drop();
        ua_pre_dev = j->dev;
        IDirect3DDevice9Ex_AddRef(ua_pre_dev);
        ua_pre_serial = j->dev_serial;
    }
#endif
    while (*bare == '/' || *bare == '\\' || *bare == '.') ++bare;
    if (_strnicmp(bare, "images", 6) == 0 && (bare[6] == '/' || bare[6] == '\\')) bare += 7;
    for (i = 0; i < 3 && art == NULL; ++i) {
        const char *name = i == 0 ? j->name : bare;
        if (i == 2 && bare == j->name) break;
        if (!ua_art_path(path, prefixes[i], name)) continue;
#ifndef UA_HARNESS
        if (ua_cache_state == 1) {
            WIN32_FILE_ATTRIBUTE_DATA fa;
            if (!GetFileAttributesExW(path, GetFileExInfoStandard, &fa)) continue;
            art_size = ((unsigned long long)fa.nFileSizeHigh << 32) | fa.nFileSizeLow;
            art_time = ((unsigned long long)fa.ftLastWriteTime.dwHighDateTime << 32) | fa.ftLastWriteTime.dwLowDateTime;
            if (j->tone > 0 && !ua_skin_stamp(path, j->tone, &art_size, &art_time)) continue;   /* (no skin data) */
            ua_cache_name(cache_file, ua_crc32(path, wcslen(path) * sizeof(wchar_t), 0),
                          ua_crc32(j->ref, (size_t)j->w * j->h * 4, (unsigned int)(j->w * 65536 + j->h)),
                          j->w * UA_K, j->h * UA_K);
            if ((j->tex = ua_pre_take(cache_file, art_size, art_time)) != NULL) return;   /* loaded ahead */
            art = ua_cache_read(cache_file, j->w * UA_K, j->h * UA_K, art_size, art_time);
            if (art != NULL) {
                j->tex = ua_upload_art(j->dev, art, j->w * UA_K, j->h * UA_K);
                free(art);
                return;
            }
            cached = 1;
        }
#endif
        art = ua_decode(path, &aw, &ah);
        if (art != NULL && j->tone > 0) {   /* a toned copy: the sheet's art toned, its part cut out */
            unsigned int *toned = aw >= (j->bx + j->w) * UA_K && ah >= (j->by + j->h) * UA_K
                                      ? ua_tone_job(path, art, aw, ah, j) : NULL;
            free(art);
            art = toned;
            aw = j->w * UA_K;
            ah = j->h * UA_K;
        }
        if (art != NULL && (aw != j->w * UA_K || ah != j->h * UA_K)) {
            free(art);
            art = NULL;
        }
    }
    if (art == NULL) return;
    orig = (unsigned int *)malloc((size_t)j->w * j->h * 4);
    if (orig != NULL) {
        for (i = 0; i < j->w * j->h; ++i) orig[i] = ua_argb(&j->f, j->ref[i]);
        if (ua_check_art(art, aw, orig, j->w, j->h)) {
            j->tex = ua_upload_art(j->dev, art, aw, ah);
#ifndef UA_HARNESS
            if (cached && j->tex != NULL) ua_cache_write(cache_file, art, aw, ah, art_size, art_time);
#endif
        }
        free(orig);
    }
    free(art);
}

static DWORD WINAPI ua_worker(LPVOID unused) {
    (void)unused;
    for (;;) {
        ua_job *j;
        DWORD waited;
#ifndef UA_HARNESS
        /* nothing to do: load cached art ahead (one picture at a time, so a draw's job never waits long) */
        int more;
        if (ua_pre_dev != NULL && ua_pre_serial != *(volatile unsigned int *)&ua_dev_serial) ua_pre_drop();
        more = ua_cache_state == 1 && ua_pre_dev != NULL && ua_pre_next != -2;
        if (more && ua_pre_next == -1) ua_pre_listing();
        waited = WaitForSingleObject(ua_jobs_wake, more ? 0 : INFINITE);
        if (waited == WAIT_TIMEOUT) {
            int loaded = 0;
            __try {
                loaded = ua_pre_load_one();
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                loaded = 0;
            }
            if (!loaded) ua_pre_next = -2;   /* (all loaded, or the list is done) */
            continue;
        }
#else
        waited = WaitForSingleObject(ua_jobs_wake, INFINITE);
#endif
        if (waited != WAIT_OBJECT_0) break;
        for (;;) {
            EnterCriticalSection(&ua_jobs_lock);
            j = ua_todo;
            if (j != NULL) ua_todo = j->next;
            LeaveCriticalSection(&ua_jobs_lock);
            if (j == NULL) break;
            __try {
                ua_do_job(j);
            } __except (EXCEPTION_EXECUTE_HANDLER) {
                j->tex = NULL;
            }
            EnterCriticalSection(&ua_jobs_lock);
            j->next = ua_done;
            ua_done = j;
            --ua_jobs;
            LeaveCriticalSection(&ua_jobs_lock);
        }
    }
    return 0;
}

static int ua_worker_ready(void) {
    HANDLE thread;
    if (ua_worker_state != 0) return ua_worker_state == 1;
    ua_worker_state = 2;
    InitializeCriticalSection(&ua_jobs_lock);
    ua_jobs_wake = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (ua_jobs_wake == NULL) return 0;
    thread = CreateThread(NULL, 0, ua_worker, NULL, 0, NULL);
    if (thread == NULL) return 0;
    SetThreadPriority(thread, THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
    ua_worker_state = 1;
    return 1;
}

/* Hands the entry's picture to the worker (its pixels as they are now: the entry's reference). */
static void ua_enqueue(ua_entry *e, const ua_format *f) {
    ua_job *j, **at;
    size_t n = strlen(e->name);
    if (ua_dev == NULL || !ua_worker_ready() || (j = (ua_job *)calloc(1, sizeof *j)) == NULL) return;
    j->ref = (unsigned int *)malloc((size_t)e->w * e->h * 4);
    j->name = (char *)malloc(n + 1);
    if (j->ref == NULL || j->name == NULL) {
        free(j->ref);
        free(j->name);
        free(j);
        return;
    }
    memcpy(j->ref, e->ref, (size_t)e->w * e->h * 4);
    memcpy(j->name, e->name, n + 1);
    j->surface = e->surface;
    j->serial = e->serial;
    j->w = e->w;
    j->h = e->h;
    j->f = *f;
    j->tone = e->tone;
    j->bx = e->bx;
    j->by = e->by;
    j->dev = ua_dev;
    IDirect3DDevice9Ex_AddRef(ua_dev);
    j->dev_serial = ua_dev_serial;
    EnterCriticalSection(&ua_jobs_lock);
    for (at = &ua_todo; *at != NULL; at = &(*at)->next) {
    }
    *at = j;
    ++ua_jobs;
    LeaveCriticalSection(&ua_jobs_lock);
    SetEvent(ua_jobs_wake);
    e->state = UA_WAIT;
}

static void ua_evict(size_t need) {
    while (ua_tex_bytes + need > UA_TEX_BUDGET) {
        ua_entry *oldest = NULL, *e;
        int b;
        for (b = 0; b < UA_BUCKETS; ++b) {
            for (e = ua_table[b]; e != NULL; e = e->next) {
                if (e->tex != NULL && (oldest == NULL || (int)(e->used - oldest->used) < 0)) oldest = e;
            }
        }
        if (oldest == NULL) return;
        ua_drop_art(oldest);
    }
}

/* The worker's results to their entries (those still waiting for that very art, on this device). */
static void ua_collect(void) {
    ua_job *list;
    if (ua_worker_state != 1) return;
    EnterCriticalSection(&ua_jobs_lock);
    list = ua_done;
    ua_done = NULL;
    LeaveCriticalSection(&ua_jobs_lock);
    while (list != NULL) {
        ua_job *j = list;
        ua_entry *e = ua_find(j->surface);
        list = j->next;
        if (e != NULL && e->serial == j->serial && e->state == UA_WAIT) {
            if (j->tex == NULL) {
                e->state = UA_NONE;
            } else if (j->dev_serial != ua_dev_serial) {
                e->state = UA_NEW;   /* (made for a device since let go: made again) */
            } else {
                size_t bytes = (size_t)e->w * e->h * UA_K * UA_K * UA_PX_BYTES;
                ua_evict(bytes);
                e->tex = j->tex;
                j->tex = NULL;
                e->state = UA_ART;
                ua_tex_bytes += bytes;
            }
        }
        ua_release(j->tex);
        ua_release(j->dev);
        free(j->ref);
        free(j->name);
        free(j);
    }
}

/* ------------------------------------------------------------------------------------------------ art for a draw */

/* The entry's reference: the surface's pixels now. */
static int ua_take_ref(ua_entry *e, const void *surface) {
    int w = UA_SURF_W(surface), h = UA_SURF_H(surface), pitch = UA_PITCH(surface), y;
    const unsigned char *pixels = (const unsigned char *)UA_PIXELS(surface);
    if (w <= 0 || h <= 0 || w > 4096 || h > 4096 || pixels == NULL) return 0;
    if (e->ref == NULL || e->w != w || e->h != h) {
        ua_drop_art(e);
        free(e->ref);
        e->ref = (unsigned int *)malloc((size_t)w * h * 4);
        if (e->ref == NULL) return 0;
        e->w = w;
        e->h = h;
    }
    for (y = 0; y < h; ++y) memcpy(e->ref + (size_t)y * w, pixels + (size_t)y * pitch, (size_t)w * 4);
    return 1;
}

/* The entry whose art draws the rectangle (sx, sy, sw, sh) of `surface` (locked), and the tint; NULL when there is
   none (yet): the draw is then made from the screen.  The first draw hands the picture to the worker; a picture
   the game changed since its art was made has its art made again. */
static ua_entry *ua_art_for(void *surface, const ua_format *f, int sx, int sy, int sw, int sh, unsigned int *tint) {
    ua_entry *e = ua_find(surface), *pe;
    int w = UA_SURF_W(surface), h = UA_SURF_H(surface), pitch = UA_PITCH(surface), y;
    const unsigned char *pixels = (const unsigned char *)UA_PIXELS(surface);
    *tint = 0xFFFFFFu;
    if (e == NULL || e->state == UA_NONE) return NULL;
    e->used = ++ua_clock;
    if (e->ref == NULL || e->w != w || e->h != h) {
        e->serial = ++ua_serial;
        e->state = UA_NEW;
        if (!ua_take_ref(e, surface)) {
            e->state = UA_NONE;
            return NULL;
        }
    } else {
        /* Has the game changed the picture?  One row in UA_ROW_STEP is compared per draw, a different one each frame,
           so a change is seen within UA_ROW_STEP frames at a fraction of the cost (the GPU's check of every block it
           draws keeps the screen right meanwhile).  A small picture is compared whole. */
        int step = sw * sh >= 4096 ? UA_ROW_STEP : 1, changed = 0;
        for (y = sy + (int)((ua_frame_no + (unsigned int)sy) % (unsigned int)step); y < sy + sh; y += step) {
            if (!ua_same(pixels + (size_t)y * pitch + (size_t)sx * 4, e->ref + (size_t)y * w + sx, (size_t)sw * 4)) {
                changed = 1;
                break;
            }
        }
        if (changed) {   /* the game changed the picture */
            ua_drop_art(e);
            e->serial = ++ua_serial;
            e->state = ++e->changes > UA_MAX_CHANGES || e->parent != NULL ? UA_NONE : UA_NEW;
            if (!ua_take_ref(e, surface)) e->state = UA_NONE;
            if (e->state == UA_NEW && e->name != NULL) ua_enqueue(e, f);
            return NULL;
        }
    }
    if (e->parent != NULL) {   /* a recolored copy: its parent's art in its color */
        pe = ua_find(e->parent);
        if (pe == NULL || pe->name == NULL || pe->parent != NULL || UA_SURF_W(e->parent) != w ||
            UA_SURF_H(e->parent) != h) {
            return NULL;
        }
        pe->used = ua_clock;
        if (pe->state == UA_NEW && ua_fn.lock(e->parent) == 0) {
            ua_format pf;
            if (ua_read_format(e->parent, &pf) && ua_take_ref(pe, e->parent)) {
                pe->serial = ++ua_serial;
                ua_enqueue(pe, &pf);
            }
            ua_fn.unlock(e->parent);
        }
        if (pe->state != UA_ART) return NULL;
        *tint = e->tint;
        return pe;
    }
    if (e->name == NULL) return NULL;
    if (e->state == UA_NEW) ua_enqueue(e, f);
    return e->state == UA_ART ? e : NULL;
}

/* -------------------------------------------------------------------------------------------- the screen's shadow */

static int ua_live;                     /* the shadow follows the screen (it is being shown) */
static int ua_reset;                    /* the shadow is to be made again from the screen, whole */
static const unsigned char *ua_screen;  /* the screen's pixels (800x600, 0x??RRGGBB) and their pitch: set by the */
static int ua_screen_pitch;             /* includer before each call below (the screen locked) */
static unsigned int *ua_ref;            /* UA_W x UA_H: the screen pixel each block stands for (raw) */
static unsigned int *ua_up;             /* UA_W x UA_H: the screen as the GPU has it */
static unsigned char *ua_redo;          /* UA_W x UA_H: 1 where the block is to be made again from the screen */
static unsigned char ua_t_up[UA_MAX_TILES];      /* tiles to upload */
static unsigned char ua_c_smooth[UA_MAX_CELLS];  /* cells with blocks to make again: their smooth 4x made */
static unsigned char ua_t_dirty[UA_MAX_TILES];   /* tiles to check (decide and apply) */
static unsigned char ua_t_redo[UA_MAX_TILES];    /* tiles with blocks to make again */
static unsigned char ua_t_redone[UA_MAX_TILES];  /* ... last frame (their marks are cleared on the GPU now) */

/* The tiles a rectangle of screen pixels (x0, y0)-(x1, y1) touches, flagged (the passes take the pixels around a
   tile that its changes reach). */
static void ua_flag(unsigned char *tiles, int x0, int y0, int x1, int y1) {
    int tx, ty;
    if (x1 <= 0 || y1 <= 0 || x0 >= UA_W || y0 >= UA_H || x1 <= x0 || y1 <= y0) return;
    x0 = ua_clampi(x0, 0, UA_W - 1) / UA_TS;
    y0 = ua_clampi(y0, 0, UA_H - 1) / UA_TS;
    x1 = ua_clampi(x1 - 1, 0, UA_W - 1) / UA_TS;
    y1 = ua_clampi(y1 - 1, 0, UA_H - 1) / UA_TS;
    for (ty = y0; ty <= y1; ++ty) {
        for (tx = x0; tx <= x1; ++tx) tiles[ty * UA_TX + tx] = 1;
    }
}

/* Starts following the screen: the shadow is made from its pixels as they are when the frame is shown. */
static int ua_start(void) {
    if (ua_ref == NULL) {
        ua_ref = (unsigned int *)malloc((size_t)UA_W * UA_H * 4);
        ua_up = (unsigned int *)malloc((size_t)UA_W * UA_H * 4);
        ua_redo = (unsigned char *)calloc((size_t)UA_W * UA_H, 1);
        if (ua_ref == NULL || ua_up == NULL || ua_redo == NULL) return 0;
    }
    ua_live = 1;
    ua_reset = 1;
    return 1;
}

/* Clips x, y, w, h to the screen; 0 when nothing is left. */
static int ua_clip_screen(int *x, int *y, int *w, int *h) {
    if (*x < 0) {
        *w += *x;
        *x = 0;
    }
    if (*y < 0) {
        *h += *y;
        *y = 0;
    }
    if (*x + *w > UA_W) *w = UA_W - *x;
    if (*y + *h > UA_H) *h = UA_H - *y;
    return *w > 0 && *h > 0;
}

/* Screen pixels in the rectangle that are not their reference (drawn some way the hooks do not see): their blocks
   are made again from the screen (before a blended draw over them: what shows through is not the shadow's). */
static void ua_sync(int x, int y, int w, int h) {
    int i, j;
    if (!ua_live || ua_reset || !ua_clip_screen(&x, &y, &w, &h)) return;
    if (h >= 2 * UA_SYNC_STEP) {   /* a quick look first: one row in UA_SYNC_STEP (a different one each frame) */
        int found = 0;
        for (j = y + (int)(ua_frame_no % UA_SYNC_STEP); j < y + h; j += UA_SYNC_STEP) {
            if (!ua_same(ua_screen + (size_t)j * ua_screen_pitch + (size_t)x * 4, ua_ref + (size_t)j * UA_W + x, (size_t)w * 4)) {
                found = 1;
                break;
            }
        }
        if (!found) return;   /* (a change it missed is caught by the GPU's check of the blocks drawn over it) */
    }
    for (j = y; j < y + h; ++j) {
        const unsigned int *now = (const unsigned int *)(ua_screen + (size_t)j * ua_screen_pitch) + x;
        unsigned int *was = ua_ref + (size_t)j * UA_W + x;
        if (ua_same(now, was, (size_t)w * 4)) continue;
        for (i = 0; i < w; ++i) {
            if (now[i] != was[i]) {
                was[i] = now[i];
                ua_redo[(size_t)j * UA_W + x + i] = 1;
                ua_t_redo[(j / UA_TS) * UA_TX + (x + i) / UA_TS] = 1;
                ua_c_smooth[(j / UA_CS) * UA_CX + (x + i) / UA_CS] = 1;
            }
        }
    }
}

/* After a mirrored draw: the rectangle's real pixels are what the shadow now stands for. */
static void ua_settle(int x, int y, int w, int h) {
    int j;
    if (!ua_clip_screen(&x, &y, &w, &h)) return;
    for (j = y; j < y + h; ++j) {
        memcpy(ua_ref + (size_t)j * UA_W + x, (const unsigned int *)(ua_screen + (size_t)j * ua_screen_pitch) + x,
               (size_t)w * 4);
    }
}

/* ------------------------------------------------------------------------------------------- mirrored drawing */

/* A draw of the frame, done on the GPU when the frame is shown. */
typedef struct ua_draw {
    IDirect3DTexture9 *tex;             /* (a reference of its own) */
    int blend;                          /* 1 premultiplied "over" times alpha, 0 copy */
    int tw, th;                         /* the texture's size */
    float x0, y0, x1, y1;               /* in the shadow */
    float u0, v0, u1, v1;               /* in the art: the rectangle's edges */
    float alpha;
    unsigned int tint;
} ua_draw;

static ua_draw *ua_draws;
static int ua_ndraws, ua_draws_cap;

static void ua_drop_draws(void) {
    int i;
    for (i = 0; i < ua_ndraws; ++i) ua_release(ua_draws[i].tex);
    ua_ndraws = 0;
}

/* Notes the draw of the art's rectangle (u0, v0)-(u1, v1) (4x pixels) to the shadow's (x0, y0)-(x1, y1); 0 when
   it cannot be noted. */
static int ua_push(const ua_entry *art, unsigned int tint, int blend, float alpha, float x0, float y0, float x1,
                   float y1, float u0, float v0, float u1, float v1) {
    ua_draw *d;
    if (ua_ndraws == ua_draws_cap) {
        int cap = ua_draws_cap ? ua_draws_cap * 2 : 256;
        ua_draw *more = (ua_draw *)realloc(ua_draws, (size_t)cap * sizeof *more);
        if (more == NULL) return 0;
        ua_draws = more;
        ua_draws_cap = cap;
    }
    d = &ua_draws[ua_ndraws++];
    d->tex = art->tex;
    IDirect3DTexture9_AddRef(d->tex);
    d->blend = blend;
    d->tw = art->w * UA_K;
    d->th = art->h * UA_K;
    d->x0 = x0;
    d->y0 = y0;
    d->x1 = x1;
    d->y1 = y1;
    d->u0 = u0;
    d->v0 = v0;
    d->u1 = u1;
    d->v1 = v1;
    d->alpha = alpha;
    d->tint = tint;
    return 1;
}

/* SDL's own clipping of a blit (SDL_UpperBlit, 1.2 and 2.0 alike): the source rectangle `sr` (x, y, w, h; NULL the
   whole source) to the destination point (dx, dy) on `dst`.  Fills the final source rectangle and point; 0 when
   nothing is drawn. */
static int ua_clip_blit(const void *src, const int *sr, const void *dst, int dx, int dy, int out[6]) {
    int sx, sy, w, h, clip[4], d;
    if (sr != NULL) {
        sx = sr[0];
        w = sr[2];
        if (sx < 0) {
            w += sx;
            dx -= sx;
            sx = 0;
        }
        if (UA_SURF_W(src) - sx < w) w = UA_SURF_W(src) - sx;
        sy = sr[1];
        h = sr[3];
        if (sy < 0) {
            h += sy;
            dy -= sy;
            sy = 0;
        }
        if (UA_SURF_H(src) - sy < h) h = UA_SURF_H(src) - sy;
    } else {
        sx = sy = 0;
        w = UA_SURF_W(src);
        h = UA_SURF_H(src);
    }
    UA_CLIP_RECT(dst, clip);
    d = clip[0] - dx;
    if (d > 0) {
        w -= d;
        dx += d;
        sx += d;
    }
    d = dx + w - clip[0] - clip[2];
    if (d > 0) w -= d;
    d = clip[1] - dy;
    if (d > 0) {
        h -= d;
        dy += d;
        sy += d;
    }
    d = dy + h - clip[1] - clip[3];
    if (d > 0) h -= d;
    out[0] = sx;
    out[1] = sy;
    out[2] = w;
    out[3] = h;
    out[4] = dx;
    out[5] = dy;
    return w > 0 && h > 0;
}

/* How SDL draws `src` in a blit: 1 blend by its alpha, 0 copy, -1 some other way (not mirrored: the screen's
   check makes it from the screen). */
static int ua_blit_mode(void *src, const ua_format *f) {
#if UA_SDL2
    int mode = 0;
    unsigned int key;
    unsigned char a = 255, r = 255, g = 255, b = 255;
    if (ua_fn.get_blend(src, &mode) != 0 || ua_fn.get_color_key(src, &key) == 0) return -1;
    if (ua_fn.get_alpha_mod(src, &a) != 0 || ua_fn.get_color_mod(src, &r, &g, &b) != 0) return -1;
    if (a != 255 || r != 255 || g != 255 || b != 255) return -1;
    if (mode == 0) return 0;                           /* SDL_BLENDMODE_NONE */
    if (mode == 1) return f->a >= 0;                   /* SDL_BLENDMODE_BLEND */
    return -1;
#else
    unsigned int flags = UA_FLAGS(src);
    if ((flags & 0x00001000u) != 0) return -1;         /* SDL_SRCCOLORKEY */
    if ((flags & 0x00010000u) == 0) return 0;          /* no SDL_SRCALPHA: a copy */
    if (f->a < 0) return -1;                           /* the surface's own alpha */
    return 1;
#endif
}

/* ------------------------------------------------------------------------------- the hooks' work (screen only) */

/* The plain blit: before the game's blit (rectangle already clipped by ua_clip_blit).  A copy replaces what was
   under it; anything else shows it through. */
static void ua_before(void *src, const int *c) {
    ua_format f;
    if (!ua_live) return;
    if (ua_read_format(src, &f) && ua_blit_mode(src, &f) == 0) return;
    ua_sync(c[4], c[5], c[2], c[3]);
}

/* After the game's blit succeeded: the same draw into the shadow. */
static void ua_after_blit(void *src, const int *c) {
    ua_format f;
    ua_entry *art;
    unsigned int tint;
    int mode;
    if (!ua_live || ua_reset || ua_dev == NULL) return;
    if (!ua_read_format(src, &f) || (mode = ua_blit_mode(src, &f)) < 0) return;
    art = ua_art_for(src, &f, c[0], c[1], c[2], c[3], &tint);
    if (art == NULL) return;   /* made from the screen when the frame is shown */
    if (ua_push(art, tint, mode, 1.0f, (float)(UA_K * c[4]), (float)(UA_K * c[5]), (float)(UA_K * (c[4] + c[2])),
                (float)(UA_K * (c[5] + c[3])), (float)(UA_K * c[0]), (float)(UA_K * c[1]),
                (float)(UA_K * (c[0] + c[2])), (float)(UA_K * (c[1] + c[3])))) {
        ua_settle(c[4], c[5], c[2], c[3]);
    }
}

/* The game's blitter with scale and alpha: its rectangle on the screen (made as the game makes it: scaled size
   truncated, centered on the unscaled one when asked), widened by a pixel. */
static int ua_ex_rect(int x, int y, int sw, int sh, float scale, int centered, int r[4]) {
    int w = (int)(short)(int)(sw * scale), h = (int)(short)(int)(sh * scale);   /* (16-bit, truncated) */
    if (w <= 0 || h <= 0) return 0;
    if (centered) {
        x -= (w - sw) / 2;
        y -= (h - sh) / 2;
    }
    r[0] = x;
    r[1] = y;
    r[2] = w;
    r[3] = h;
    return 1;
}

/* ua_drew's flags */
#define UA_DREW_BLEND 1u       /* drawn "over" by the picture's alpha (times `alpha`); else a copy */
#define UA_DREW_FLIP_X 2u      /* mirrored left to right */
#define UA_DREW_FLIP_Y 4u      /* mirrored top to bottom */
#define UA_DREW_ADD 8u         /* added (light): not drawn in the shadow; made from the screen */

/* The one call for every game's blitters (kit v8): after the game drew the picture `src`'s rectangle (sx, sy, sw,
   sh) onto the screen at (dx, dy, dw, dh) -- any scale, as the game placed it, already clipped -- with `alpha`
   (0..1) and `tint` (0xRRGGBB the color the game multiplied by; 0xFFFFFF none), the same draw into the shadow from
   the picture's 4x art (bilinear).  `widen` pixels around the rectangle are checked again (1 for a scaled draw,
   whose edges the game rounds its own way).  Fills, lines and anything else need no call: what the shadow does not
   hold is made from the screen.  The draw is only noted here, never run again by the kit. */
static void ua_drew(void *src, int sx, int sy, int sw, int sh, int dx, int dy, int dw, int dh, float alpha,
                    unsigned int tint, unsigned int flags, int widen) {
    ua_format f;
    ua_entry *art;
    unsigned int art_tint;
    float a = alpha >= 1.0f ? 1.0f : (float)(int)(alpha * 255.0f + 0.5f) / 255.0f;
    float u0 = (float)(UA_K * sx), v0 = (float)(UA_K * sy), u1 = (float)(UA_K * (sx + sw)), v1 = (float)(UA_K * (sy + sh)), t;
    if (!ua_live || ua_reset || ua_dev == NULL || sx < 0 || sy < 0 || sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0) return;
    if ((flags & UA_DREW_ADD) != 0 || a <= 0.0f) return;   /* (made from the screen) */
    if (!ua_read_format(src, &f) || sx + sw > UA_SURF_W(src) || sy + sh > UA_SURF_H(src)) return;
    art = ua_art_for(src, &f, sx, sy, sw, sh, &art_tint);
    if (art == NULL) return;
    tint &= 0xFFFFFFu;
    if (tint != 0xFFFFFFu) {   /* the game's color times the art's own (recolored text) */
        unsigned int out = 0;
        int c;
        for (c = 0; c < 24; c += 8) {
            out |= ((((tint >> c) & 0xFFu) * ((art_tint >> c) & 0xFFu) + 127u) / 255u) << c;
        }
        art_tint = out;
    }
    if ((flags & UA_DREW_FLIP_X) != 0) {
        t = u0;
        u0 = u1;
        u1 = t;
    }
    if ((flags & UA_DREW_FLIP_Y) != 0) {
        t = v0;
        v0 = v1;
        v1 = t;
    }
    if (ua_push(art, art_tint, (flags & UA_DREW_BLEND) != 0 || a < 1.0f, a, (float)(UA_K * dx), (float)(UA_K * dy),
                (float)(UA_K * (dx + dw)), (float)(UA_K * (dy + dh)), u0, v0, u1, v1)) {
        ua_settle(dx - widen, dy - widen, dw + 2 * widen, dh + 2 * widen);
    }
}

/* A solid color for ua_filled: a 4x4 white texture (made with the device) drawn times the fill's color. */
static ua_entry ua_white;

/* After the game filled the screen's rectangle (x, y, w, h) with `argb` -- blended by its alpha when `blend`
   (SDL_BLENDMODE_BLEND: the color over what was there), else replacing it -- the same fill in the shadow, so
   art under a night, dusk or haze tint stays upscaled.  Call ua_sync(x, y, w, h) before a blended fill. */
static void ua_filled(int x, int y, int w, int h, unsigned int argb, int blend) {
    float a = blend ? (float)((argb >> 24) & 0xFFu) / 255.0f : 1.0f;
    if (!ua_live || ua_reset || ua_dev == NULL || ua_white.tex == NULL || w <= 0 || h <= 0) return;
    if (blend && a <= 0.0f) return;
    if (ua_push(&ua_white, argb & 0xFFFFFFu, 1, a, (float)(UA_K * x), (float)(UA_K * y), (float)(UA_K * (x + w)),
                (float)(UA_K * (y + h)), 0.0f, 0.0f, (float)UA_K, (float)UA_K)) {
        ua_settle(x, y, w, h);
    }
}
/* After the game's scaled or faded blit: the same draw into the shadow (bilinear in the art, blended). */
static void ua_after_ex(void *src, int sx, int sy, int sw, int sh, const int r[4], float alpha) {
    ua_drew(src, sx, sy, sw, sh, r[0], r[1], r[2], r[3], alpha, 0xFFFFFFu, UA_DREW_BLEND, 1);
}

/* ------------------------------------------------------------------------------------------------- the GPU */

#include "upscaled_art_vs.h"
#include "upscaled_art_rows.h"
#include "upscaled_art_columns.h"
#include "upscaled_art_vs_draw.h"
#include "upscaled_art_draw_blend.h"
#include "upscaled_art_draw_copy.h"
#include "upscaled_art_center.h"
#include "upscaled_art_decide.h"
#include "upscaled_art_apply.h"
#include "upscaled_art_ed_step1.h"
#include "upscaled_art_ed_step2.h"

typedef HRESULT(WINAPI *ua_create9ex_fn)(UINT, IDirect3D9Ex **);

/* A render target texture and its surface. */
typedef struct ua_rt {
    IDirect3DTexture9 *tex;
    IDirect3DSurface9 *surf;
} ua_rt;

static int ua_failed;                   /* our device failed: the game draws, for the rest of the session */
static ua_create9ex_fn ua_create9ex;
static IDirect3D9Ex *ua_d3d;
static D3DPRESENT_PARAMETERS ua_pp;
static HWND ua_hwnd;
static IDirect3DVertexShader9 *ua_vs, *ua_vs_draw;
static IDirect3DPixelShader9 *ua_rows, *ua_columns, *ua_ps_blend, *ua_ps_copy, *ua_ps_center, *ua_ps_decide,
    *ua_ps_apply, *ua_ps_ed1, *ua_ps_ed2;
static ua_rt ua_S, ua_S2;               /* the shadow (3200x2400), and the next one (only where it changed) */
static ua_rt ua_U;                      /* the screen made 4x smoothly (3200x2400) */
static ua_rt ua_P1, ua_P2, ua_P3, ua_P4;  /* its steps: 2x lattice, 2x, 4x lattice, 4x */
static ua_rt ua_D;                      /* each block's decision (800x600) */
static ua_rt ua_mid;                    /* the fit's rows (window width x 2400) */
static ua_rt ua_W;                      /* the fitted picture (the window's size), copied to the back buffer */
static int ua_fit_whole;                /* ... to be made again whole */
static int ua_mid_w;
static IDirect3DTexture9 *ua_T, *ua_Tsys;  /* the screen (alpha: block to make again), and its upload */

static const float ua_quad[4][4] = {{-1, 1, 0.5f, 1}, {1, 1, 0.5f, 1}, {-1, -1, 0.5f, 1}, {1, -1, 0.5f, 1}};

static int ua_rt_make(ua_rt *r, int w, int h, D3DFORMAT format) {
    if (FAILED(IDirect3DDevice9_CreateTexture((IDirect3DDevice9 *)ua_dev, w, h, 1, D3DUSAGE_RENDERTARGET, format,
                                              D3DPOOL_DEFAULT, &r->tex, NULL))) {
        return 0;
    }
    return SUCCEEDED(IDirect3DTexture9_GetSurfaceLevel(r->tex, 0, &r->surf));
}

static void ua_rt_free(ua_rt *r) {
    UA_RELEASE(r->surf);
    UA_RELEASE(r->tex);
}

static void ua_free_device(void) {
    int b;
    ua_entry *e;
    ua_drop_draws();
    for (b = 0; b < UA_BUCKETS; ++b) {
        for (e = ua_table[b]; e != NULL; e = e->next) ua_drop_art(e);
    }
    ua_rt_free(&ua_W);
    ua_rt_free(&ua_mid);
    ua_rt_free(&ua_D);
    ua_rt_free(&ua_P4);
    ua_rt_free(&ua_P3);
    ua_rt_free(&ua_P2);
    ua_rt_free(&ua_P1);
    ua_rt_free(&ua_U);
    ua_rt_free(&ua_S2);
    ua_rt_free(&ua_S);
    UA_RELEASE(ua_Tsys);
    UA_RELEASE(ua_T);
    UA_RELEASE(ua_white.tex);
    UA_RELEASE(ua_ps_ed2);
    UA_RELEASE(ua_ps_ed1);
    UA_RELEASE(ua_ps_apply);
    UA_RELEASE(ua_ps_decide);
    UA_RELEASE(ua_ps_center);
    UA_RELEASE(ua_ps_copy);
    UA_RELEASE(ua_ps_blend);
    UA_RELEASE(ua_columns);
    UA_RELEASE(ua_rows);
    UA_RELEASE(ua_vs_draw);
    UA_RELEASE(ua_vs);
    UA_RELEASE(ua_dev);
    UA_RELEASE(ua_d3d);
    ua_hwnd = NULL;
    ua_mid_w = 0;
    ++ua_dev_serial;
    ua_reset = 1;
    if (ua_worker_state == 1) SetEvent(ua_jobs_wake);   /* (the worker lets go of art it loaded ahead for it) */
}

static void ua_stop(void) {
    ua_live = 0;
    ua_drop_draws();
}

/* From now on the game's picture is shown as before (the next companion or SDL). */
static void ua_fail(void) {
    ua_failed = 1;
    ua_free_device();
    ua_stop();
}

/* Where the picture goes in a cw x ch window, black bars (`round_`: 1 rounded, 0 rounded down) or stretched. */
static void ua_fit(int cw, int ch, int stretch, int round_, int *x, int *y, int *w, int *h) {
    if (stretch) {
        *x = *y = 0;
        *w = cw;
        *h = ch;
        return;
    }
    if ((long long)cw * UA_H >= (long long)ch * UA_W) {
        *h = ch;
        *w = (int)(((long long)ch * UA_W + (round_ ? UA_H / 2 : 0)) / UA_H);
    } else {
        *w = cw;
        *h = (int)(((long long)cw * UA_H + (round_ ? UA_W / 2 : 0)) / UA_W);
    }
    *x = (cw - *w) / 2;
    *y = (ch - *h) / 2;
}

static int ua_make_device(HWND hwnd, int cw, int ch) {
    IDirect3DDevice9 *dev;
    if (ua_create9ex == NULL) {
        HMODULE d3d9 = GetModuleHandleW(L"d3d9.dll");
        if (d3d9 == NULL) d3d9 = LoadLibraryExW(L"d3d9.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
        ua_create9ex = d3d9 != NULL ? (ua_create9ex_fn)GetProcAddress(d3d9, "Direct3DCreate9Ex") : NULL;
        if (ua_create9ex == NULL) return 0;
    }
    if (FAILED(ua_create9ex(D3D_SDK_VERSION, &ua_d3d))) return 0;
    memset(&ua_pp, 0, sizeof ua_pp);
    ua_pp.Windowed = TRUE;
    ua_pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    ua_pp.BackBufferFormat = D3DFMT_X8R8G8B8;
    ua_pp.BackBufferWidth = cw;
    ua_pp.BackBufferHeight = ch;
    ua_pp.BackBufferCount = 1;
    ua_pp.hDeviceWindow = hwnd;
    ua_pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
    /* (multithreaded: the worker thread uploads the art) */
    if (FAILED(IDirect3D9Ex_CreateDeviceEx(ua_d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, hwnd,
                                           D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_FPU_PRESERVE |
                                               D3DCREATE_MULTITHREADED,
                                           &ua_pp, NULL, &ua_dev))) {
        return 0;
    }
    ua_hwnd = hwnd;
    ua_reset = 1;
    dev = (IDirect3DDevice9 *)ua_dev;
    {   /* the 4x picture (4096x3072 for a 1024x768 game) and shader model 3: else the game keeps its picture style */
        D3DCAPS9 caps;
        if (FAILED(IDirect3DDevice9_GetDeviceCaps(dev, &caps)) || caps.MaxTextureWidth < (DWORD)UA_SW ||
            caps.MaxTextureHeight < (DWORD)UA_SH || caps.PixelShaderVersion < D3DPS_VERSION(3, 0) ||
            caps.VertexShaderVersion < D3DVS_VERSION(3, 0)) {
            return 0;
        }
    }
    if (FAILED(IDirect3DDevice9_CreateVertexShader(dev, (const DWORD *)g_ua_vs_quad, &ua_vs)) ||
        FAILED(IDirect3DDevice9_CreateVertexShader(dev, (const DWORD *)g_ua_vs_draw, &ua_vs_draw)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_fit_rows, &ua_rows)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_fit_columns, &ua_columns)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_draw_blend, &ua_ps_blend)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_draw_copy, &ua_ps_copy)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_center, &ua_ps_center)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_decide, &ua_ps_decide)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_apply, &ua_ps_apply)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_ed_step1, &ua_ps_ed1)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_ed_step2, &ua_ps_ed2)) ||
        !ua_rt_make(&ua_S, UA_SW, UA_SH, D3DFMT_X8R8G8B8) || !ua_rt_make(&ua_S2, UA_SW, UA_SH, D3DFMT_X8R8G8B8) ||
        !ua_rt_make(&ua_U, UA_SW, UA_SH, D3DFMT_X8R8G8B8) ||
        !ua_rt_make(&ua_P1, UA_W * 2, UA_H * 2, D3DFMT_A16B16G16R16F) ||
        !ua_rt_make(&ua_P2, UA_W * 2, UA_H * 2, D3DFMT_A16B16G16R16F) ||
        !ua_rt_make(&ua_P3, UA_SW, UA_SH, D3DFMT_X8R8G8B8) || !ua_rt_make(&ua_P4, UA_SW, UA_SH, D3DFMT_X8R8G8B8) ||
        !ua_rt_make(&ua_D, UA_W, UA_H, D3DFMT_A8R8G8B8) ||
        FAILED(IDirect3DDevice9_CreateTexture(dev, UA_W, UA_H, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_DEFAULT, &ua_T,
                                              NULL)) ||
        FAILED(IDirect3DDevice9_CreateTexture(dev, UA_W, UA_H, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_SYSTEMMEM, &ua_Tsys,
                                              NULL))) {
        return 0;
    }
    {   /* ua_filled's white */
        static const unsigned int white[16] = {0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu,
                                               0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu};
        size_t avail = (size_t)IDirect3DDevice9_GetAvailableTextureMem((IDirect3DDevice9 *)ua_dev) / 2;
        /* the art budget: half the card's free texture memory, 256 MB to 1.5 GB (art loaded ahead a third more) */
        ua_tex_budget = avail < (256u << 20) ? (256u << 20) : avail > (1536u << 20) ? (1536u << 20) : avail;
        ua_white.w = ua_white.h = 1;
        ua_white.tex = ua_upload_art(ua_dev, white, 4, 4);
    }
    return 1;
}

/* The device for the window (cw x ch client), its back buffer that size. */
static int ua_ready(HWND hwnd, int cw, int ch) {
    if (ua_dev != NULL && ua_hwnd != hwnd) ua_free_device();
    if (ua_dev != NULL && ((int)ua_pp.BackBufferWidth != cw || (int)ua_pp.BackBufferHeight != ch)) {
        ua_pp.BackBufferWidth = cw;
        ua_pp.BackBufferHeight = ch;
        if (FAILED(IDirect3DDevice9Ex_ResetEx(ua_dev, &ua_pp, NULL))) ua_free_device();
        ua_rt_free(&ua_W);
    }
    if (ua_dev == NULL && !ua_make_device(hwnd, cw, ch)) return 0;
    if (ua_mid.tex == NULL || ua_mid_w != cw) {
        ua_rt_free(&ua_mid);
        ua_mid_w = cw;
        if (!ua_rt_make(&ua_mid, cw, UA_SH, D3DFMT_A16B16G16R16F)) return 0;
        ua_fit_whole = 1;
    }
    if (ua_W.tex == NULL) {
        if (!ua_rt_make(&ua_W, cw, ch, D3DFMT_X8R8G8B8)) return 0;
        ua_fit_whole = 1;
    }
    return 1;
}

/* The states every pass but the draws uses. */
static void ua_states(void) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    int s;
    IDirect3DDevice9_SetVertexShader(dev, ua_vs);
    IDirect3DDevice9_SetFVF(dev, D3DFVF_XYZW);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_STENCILENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SRGBWRITEENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SCISSORTESTENABLE, FALSE);
    for (s = 0; s < 4; ++s) {
        IDirect3DDevice9_SetTexture(dev, s, NULL);
        IDirect3DDevice9_SetSamplerState(dev, s, D3DSAMP_MINFILTER, D3DTEXF_POINT);
        IDirect3DDevice9_SetSamplerState(dev, s, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
        IDirect3DDevice9_SetSamplerState(dev, s, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
        IDirect3DDevice9_SetSamplerState(dev, s, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
        IDirect3DDevice9_SetSamplerState(dev, s, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
        IDirect3DDevice9_SetSamplerState(dev, s, D3DSAMP_SRGBTEXTURE, FALSE);
    }
}

static void ua_unbind(void) {
    int s;
    for (s = 0; s < 4; ++s) IDirect3DDevice9_SetTexture((IDirect3DDevice9 *)ua_dev, s, NULL);
}

static void ua_size4(float c[4], int w, int h) {
    c[0] = 1.0f / (float)w;
    c[1] = 1.0f / (float)h;
    c[2] = (float)w;
    c[3] = (float)h;
}

/* The flagged squares of a grid (gx x gy squares of `size` screen pixels) as rectangles of screen pixels (runs
   along each row), `margin` pixels around. */
static int ua_rects(const unsigned char *flags, int gx, int gy, int size, int margin, RECT *out) {
    int n = 0, tx, ty;
    for (ty = 0; ty < gy; ++ty) {
        for (tx = 0; tx < gx; ++tx) {
            int end = tx;
            if (!flags[ty * gx + tx]) continue;
            while (end + 1 < gx && flags[ty * gx + end + 1]) ++end;
            out[n].left = ua_clampi(tx * size - margin, 0, UA_W);
            out[n].top = ua_clampi(ty * size - margin, 0, UA_H);
            out[n].right = ua_clampi((end + 1) * size + margin, 0, UA_W);
            out[n].bottom = ua_clampi((ty + 1) * size + margin, 0, UA_H);
            ++n;
            tx = end;
        }
    }
    return n;
}

/* One pass of `ps` over the rectangles (screen pixels) scaled by k, `margin` target pixels around, into `to`
   (w x h): one draw, a quad for each. */
static void ua_run(IDirect3DPixelShader9 *ps, IDirect3DSurface9 *to, const RECT *r, int n, int k, int margin, int w,
                   int h) {
    static float v[6 * UA_MAX_CELLS][4];
    static const int corner[6] = {0, 1, 2, 2, 1, 3};
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    int i, c, m = 0;
    IDirect3DDevice9_SetRenderTarget(dev, 0, to);
    IDirect3DDevice9_SetPixelShader(dev, ps);
    for (i = 0; i < n; ++i) {
        float X[2], Y[2];
        int l = ua_clampi(r[i].left * k - margin, 0, w), t = ua_clampi(r[i].top * k - margin, 0, h);
        int rr = ua_clampi(r[i].right * k + margin, 0, w), b = ua_clampi(r[i].bottom * k + margin, 0, h);
        if (rr <= l || b <= t) continue;
        X[0] = ((float)l - 0.5f) * 2.0f / (float)w - 1.0f;   /* (Direct3D 9's pixel centers) */
        X[1] = ((float)rr - 0.5f) * 2.0f / (float)w - 1.0f;
        Y[0] = 1.0f - ((float)t - 0.5f) * 2.0f / (float)h;
        Y[1] = 1.0f - ((float)b - 0.5f) * 2.0f / (float)h;
        for (c = 0; c < 6; ++c, ++m) {
            v[m][0] = X[corner[c] & 1];
            v[m][1] = Y[corner[c] >> 1];
            v[m][2] = 0.5f;
            v[m][3] = 1.0f;
        }
    }
    if (m > 0) IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLELIST, m / 3, v, sizeof v[0]);
}

/* The frame's draws into the shadow, in order, only where the frame is made again (the tiles in ua_t_dirty: elsewhere
   the shadow already stands for the screen): consecutive draws of the same art and mode in one batch. */
static void ua_replay(void) {
    static float v[6 * 64][16];
    static const int corner[6] = {0, 1, 2, 2, 1, 3};
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    const float T = (float)(UA_TS * UA_K);
    int i = 0;
    IDirect3DDevice9_SetRenderTarget(dev, 0, ua_S.surf);
    IDirect3DDevice9_SetVertexShader(dev, ua_vs_draw);
    IDirect3DDevice9_SetFVF(dev, D3DFVF_XYZW | D3DFVF_TEX3 | D3DFVF_TEXCOORDSIZE4(0) | D3DFVF_TEXCOORDSIZE4(1) |
                                     D3DFVF_TEXCOORDSIZE4(2));
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SRCBLEND, D3DBLEND_ONE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA);
    while (i < ua_ndraws) {
        const ua_draw *first = &ua_draws[i];
        float size[4];
        int n = 0;
        ua_size4(size, first->tw, first->th);
        IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)first->tex);
        IDirect3DDevice9_SetPixelShader(dev, first->blend ? ua_ps_blend : ua_ps_copy);
        IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, first->blend ? TRUE : FALSE);
        IDirect3DDevice9_SetPixelShaderConstantF(dev, 2, size, 1);
        while (i < ua_ndraws && ua_draws[i].tex == first->tex && ua_draws[i].blend == first->blend) {
            const ua_draw *d = &ua_draws[i++];
            float du = (d->u1 - d->u0) / (d->x1 - d->x0), dv = (d->v1 - d->v0) / (d->y1 - d->y0);
            int tx0 = ua_clampi((int)floor(d->x0 / T), 0, UA_TX - 1), tx1 = ua_clampi((int)ceil(d->x1 / T), 1, UA_TX);
            int ty0 = ua_clampi((int)floor(d->y0 / T), 0, UA_TY - 1), ty1 = ua_clampi((int)ceil(d->y1 / T), 1, UA_TY);
            int tx, ty, c, k;
            for (ty = ty0; ty < ty1; ++ty) {
                for (tx = tx0; tx < tx1; ++tx) {
                    float X[2], Y[2], U[2], V[2], x0, x1, y0, y1;
                    int end = tx;
                    if (!ua_t_dirty[ty * UA_TX + tx]) continue;
                    while (end + 1 < tx1 && ua_t_dirty[ty * UA_TX + end + 1]) ++end;
                    /* the draw's part over the run of tiles tx..end (its art's part by the same proportion) */
                    x0 = d->x0 > tx * T ? d->x0 : tx * T;
                    x1 = d->x1 < (end + 1) * T ? d->x1 : (end + 1) * T;
                    y0 = d->y0 > ty * T ? d->y0 : ty * T;
                    y1 = d->y1 < (ty + 1) * T ? d->y1 : (ty + 1) * T;
                    tx = end;
                    if (x1 <= x0 || y1 <= y0) continue;
                    if (n == 64) {
                        IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLELIST, 2 * n, v, sizeof v[0]);
                        n = 0;
                    }
                    X[0] = (x0 - 0.5f) * (2.0f / UA_SW) - 1.0f;
                    X[1] = (x1 - 0.5f) * (2.0f / UA_SW) - 1.0f;
                    Y[0] = 1.0f - (y0 - 0.5f) * (2.0f / UA_SH);
                    Y[1] = 1.0f - (y1 - 0.5f) * (2.0f / UA_SH);
                    U[0] = d->u0 + (x0 - d->x0) * du;
                    U[1] = d->u0 + (x1 - d->x0) * du;
                    V[0] = d->v0 + (y0 - d->y0) * dv;
                    V[1] = d->v0 + (y1 - d->y0) * dv;
                    for (c = 0; c < 6; ++c) {
                        float *o = v[6 * n + c];
                        k = corner[c];
                        o[0] = X[k & 1];
                        o[1] = Y[k >> 1];
                        o[2] = 0.5f;
                        o[3] = 1.0f;
                        o[4] = U[k & 1];
                        o[5] = V[k >> 1];
                        o[6] = d->alpha;
                        o[7] = 0.0f;
                        o[8] = d->u0 < d->u1 ? d->u0 : d->u1;   /* the first and last texels drawn (mirrored too) */
                        o[9] = d->v0 < d->v1 ? d->v0 : d->v1;
                        o[10] = (d->u0 < d->u1 ? d->u1 : d->u0) - 1.0f;
                        o[11] = (d->v0 < d->v1 ? d->v1 : d->v0) - 1.0f;
                        o[12] = (float)((d->tint >> 16) & 0xFFu) / 255.0f;
                        o[13] = (float)((d->tint >> 8) & 0xFFu) / 255.0f;
                        o[14] = (float)(d->tint & 0xFFu) / 255.0f;
                        o[15] = 1.0f;
                    }
                    ++n;
                }
            }
        }
        if (n > 0) IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLELIST, 2 * n, v, sizeof v[0]);
    }
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, FALSE);
    IDirect3DDevice9_SetVertexShader(dev, ua_vs);
    IDirect3DDevice9_SetFVF(dev, D3DFVF_XYZW);
    IDirect3DDevice9_SetTexture(dev, 0, NULL);
}

/* The screen's changes since the last frame: tiles to upload and smooth (screen against what the GPU has), and
   pixels to make again (screen against the reference). */
static void ua_scan(void) {
    int y, tx;
    for (y = 0; y < UA_H; ++y) {
        const unsigned int *s = (const unsigned int *)(ua_screen + (size_t)y * ua_screen_pitch);
        unsigned int *u = ua_up + (size_t)y * UA_W, *r = ua_ref + (size_t)y * UA_W;
        unsigned char *redo = ua_redo + (size_t)y * UA_W, *up = ua_t_up + (y / UA_TS) * UA_TX,
                      *tredo = ua_t_redo + (y / UA_TS) * UA_TX, *smooth = ua_c_smooth + (y / UA_CS) * UA_CX;
        for (tx = 0; tx < UA_W; tx += UA_CS) {   /* a cell's row (8 pixels) at a time: one read of each */
            __m128i s0 = _mm_loadu_si128((const __m128i *)(s + tx)), s1 = _mm_loadu_si128((const __m128i *)(s + tx + 4));
            __m128i r0 = _mm_loadu_si128((const __m128i *)(r + tx)), r1 = _mm_loadu_si128((const __m128i *)(r + tx + 4));
            __m128i u0 = _mm_loadu_si128((const __m128i *)(u + tx)), u1 = _mm_loadu_si128((const __m128i *)(u + tx + 4));
            int same_r = _mm_movemask_ps(_mm_castsi128_ps(_mm_cmpeq_epi32(s0, r0))) |
                         (_mm_movemask_ps(_mm_castsi128_ps(_mm_cmpeq_epi32(s1, r1))) << 4);
            int same_u = _mm_movemask_epi8(_mm_and_si128(_mm_cmpeq_epi32(s0, u0), _mm_cmpeq_epi32(s1, u1)));
            if (same_u != 0xFFFF) {
                _mm_storeu_si128((__m128i *)(u + tx), s0);
                _mm_storeu_si128((__m128i *)(u + tx + 4), s1);
                up[tx / UA_TS] = 1;
            }
            if (same_r != 0xFF) {
                int i;
                _mm_storeu_si128((__m128i *)(r + tx), s0);
                _mm_storeu_si128((__m128i *)(r + tx + 4), s1);
                for (i = 0; i < UA_CS; ++i) {
                    if (!(same_r & (1 << i))) redo[tx + i] = 1;
                }
                tredo[tx / UA_TS] = 1;
                smooth[tx / UA_CS] = 1;
            }
        }
    }
}

/* The flagged tiles of the screen (and its marks) to the GPU. */
static int ua_upload_screen(void) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    D3DLOCKED_RECT locked;
    int t, any = 0, x, y;
    for (t = 0; t < UA_TX * UA_TY; ++t) any |= ua_t_up[t];
    if (!any) return 1;
    if (FAILED(IDirect3DTexture9_LockRect(ua_Tsys, 0, &locked, NULL, D3DLOCK_NO_DIRTY_UPDATE))) return 0;
    for (t = 0; t < UA_TX * UA_TY; ++t) {
        int x0 = (t % UA_TX) * UA_TS, y0 = (t / UA_TX) * UA_TS;
        if (!ua_t_up[t]) continue;
        for (y = y0; y < y0 + UA_TS; ++y) {
            const unsigned int *s = (const unsigned int *)(ua_screen + (size_t)y * ua_screen_pitch) + x0;
            const unsigned char *m = ua_redo + (size_t)y * UA_W + x0;
            unsigned int *d = (unsigned int *)((unsigned char *)locked.pBits + (size_t)y * locked.Pitch) + x0;
            /* four at a time: the color, and alpha 255 where the block is to be made again */
            const __m128i rgb = _mm_set1_epi32(0xFFFFFF), zero = _mm_setzero_si128();
            for (x = 0; x < UA_TS; x += 4) {
                __m128i mark = _mm_cvtsi32_si128(*(const int *)(m + x));
                mark = _mm_unpacklo_epi16(_mm_unpacklo_epi8(mark, zero), zero);
                mark = _mm_andnot_si128(rgb, _mm_cmpgt_epi32(mark, zero));
                _mm_storeu_si128((__m128i *)(d + x),
                                 _mm_or_si128(_mm_and_si128(_mm_loadu_si128((const __m128i *)(s + x)), rgb), mark));
            }
        }
    }
    IDirect3DTexture9_UnlockRect(ua_Tsys, 0);
    for (t = 0; t < UA_TX * UA_TY; ++t) {
        RECT r;
        if (!ua_t_up[t]) continue;
        r.left = (t % UA_TX) * UA_TS;
        r.top = (t / UA_TX) * UA_TS;
        r.right = r.left + UA_TS;
        r.bottom = r.top + UA_TS;
        IDirect3DTexture9_AddDirtyRect(ua_Tsys, &r);
    }
    return SUCCEEDED(IDirect3DDevice9_UpdateTexture(dev, (IDirect3DBaseTexture9 *)ua_Tsys,
                                                    (IDirect3DBaseTexture9 *)ua_T));
}

/* The screen made 4x smoothly again in the rectangles (screen pixels, with 5 around: what the steps read). */
static void ua_smooth_screen(const RECT *r, int n) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    float c[4];
    c[0] = (float)UA_W;
    c[1] = (float)UA_H;
    c[2] = 1.0f / UA_W;
    c[3] = 1.0f / UA_H;
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, c, 1);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_T);
    ua_run(ua_ps_ed1, ua_P1.surf, r, n, 2, 8, UA_W * 2, UA_H * 2);
    c[0] = (float)(UA_W * 2);
    c[1] = (float)(UA_H * 2);
    c[2] = 0.5f / UA_W;
    c[3] = 0.5f / UA_H;
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, c, 1);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_P1.tex);
    ua_run(ua_ps_ed2, ua_P2.surf, r, n, 2, 5, UA_W * 2, UA_H * 2);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_P2.tex);
    ua_run(ua_ps_ed1, ua_P3.surf, r, n, 4, 5, UA_SW, UA_SH);
    c[0] = (float)UA_SW;
    c[1] = (float)UA_SH;
    c[2] = 1.0f / UA_SW;
    c[3] = 1.0f / UA_SH;
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, c, 1);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_P3.tex);
    ua_run(ua_ps_ed2, ua_P4.surf, r, n, 4, 2, UA_SW, UA_SH);
    ua_size4(c, UA_SW, UA_SH);
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 3, c, 1);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_P4.tex);
    ua_run(ua_ps_center, ua_U.surf, r, n, 4, 0, UA_SW, UA_SH);
    IDirect3DDevice9_SetTexture(dev, 0, NULL);
}

/* Every block of the rectangles checked against its pixel and put right (decide, then apply into the next
   shadow, copied back). */
static void ua_check_blocks(const RECT *r, int n) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    float c[8];
    ua_size4(c, UA_W, UA_H);
    ua_size4(c + 4, UA_SW, UA_SH);
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 2, c, 2);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_T);
    IDirect3DDevice9_SetTexture(dev, 1, (IDirect3DBaseTexture9 *)ua_S.tex);
    IDirect3DDevice9_SetTexture(dev, 2, (IDirect3DBaseTexture9 *)ua_U.tex);
    ua_run(ua_ps_decide, ua_D.surf, r, n, 1, 0, UA_W, UA_H);
    IDirect3DDevice9_SetTexture(dev, 3, (IDirect3DBaseTexture9 *)ua_D.tex);
    ua_run(ua_ps_apply, ua_S2.surf, r, n, UA_K, 0, UA_SW, UA_SH);
    ua_unbind();
}

/* The tiles the frame's draws cover (1x tiles, x0..x1-1, y0..y1-1). */
static void ua_draw_tiles(const ua_draw *d, int *x0, int *y0, int *x1, int *y1) {
    const float T = (float)(UA_TS * UA_K);
    *x0 = ua_clampi((int)floor(d->x0 / T), 0, UA_TX - 1);
    *x1 = ua_clampi((int)ceil(d->x1 / T), 1, UA_TX);
    *y0 = ua_clampi((int)floor(d->y0 / T), 0, UA_TY - 1);
    *y1 = ua_clampi((int)ceil(d->y1 / T), 1, UA_TY);
}

/* The frame: the worker's results taken, the screen's changes found and uploaded, and on the GPU, where the screen
   changed: the frame's draws, the smooth 4x and the check of every block.  The rectangles made again (screen
   pixels) are left in ua_fit_r for the fit.  0 on failure. */
static RECT ua_fit_r[UA_MAX_CELLS];
static int ua_fit_n;
static unsigned char ua_t_lesser[UA_MAX_TILES];  /* tiles with blocks made from the screen (art may do better) */

static int ua_frame(void) {
    static RECT r[UA_MAX_CELLS];
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    int n, t, y, i, x0, y0, x1, y1, tx, ty;
    ++ua_frame_no;
    ua_collect();
    if (ua_reset) {
        for (y = 0; y < UA_H; ++y) {
            memcpy(ua_ref + (size_t)y * UA_W, ua_screen + (size_t)y * ua_screen_pitch, UA_W * 4);
            memcpy(ua_up + (size_t)y * UA_W, ua_screen + (size_t)y * ua_screen_pitch, UA_W * 4);
        }
        memset(ua_redo, 1, (size_t)UA_W * UA_H);
        memset(ua_t_up, 1, sizeof ua_t_up);
        memset(ua_c_smooth, 1, sizeof ua_c_smooth);
        memset(ua_t_redo, 1, sizeof ua_t_redo);
        ua_drop_draws();
        ua_reset = 0;
        ua_fit_whole = 1;
    } else {
        ua_scan();
    }
    /* made again: where the screen changed or blocks are to be made from it, and where a draw's art can do better
       than the blocks made from the screen before */
    for (t = 0; t < UA_TX * UA_TY; ++t) {
        ua_t_dirty[t] = ua_t_up[t] | ua_t_redo[t];
        ua_t_up[t] |= ua_t_redo[t] | ua_t_redone[t];
    }
    for (i = 0; i < ua_ndraws; ++i) {
        ua_draw_tiles(&ua_draws[i], &x0, &y0, &x1, &y1);
        for (ty = y0; ty < y1; ++ty) {
            for (tx = x0; tx < x1; ++tx) ua_t_dirty[ty * UA_TX + tx] |= ua_t_lesser[ty * UA_TX + tx];
        }
    }
    if (!ua_upload_screen()) return 0;
    if (FAILED(IDirect3DDevice9_BeginScene(dev))) return 0;
    ua_states();
    if (ua_ndraws > 0) ua_replay();
    n = ua_rects(ua_c_smooth, UA_CX, UA_CY, UA_CS, 0, r);
    if (n > 0) ua_smooth_screen(r, n);
    n = ua_rects(ua_t_dirty, UA_TX, UA_TY, UA_TS, 1, r);
    if (n > 0) ua_check_blocks(r, n);
    IDirect3DDevice9_EndScene(dev);
    for (i = 0; i < n; ++i) {
        RECT s;
        s.left = r[i].left * UA_K;
        s.top = r[i].top * UA_K;
        s.right = r[i].right * UA_K;
        s.bottom = r[i].bottom * UA_K;
        IDirect3DDevice9_StretchRect(dev, ua_S2.surf, &s, ua_S.surf, &s, D3DTEXF_NONE);
    }
    memcpy(ua_fit_r, r, (size_t)n * sizeof r[0]);
    ua_fit_n = n;
    /* a tile wholly covered by a copy of art has no blocks from the screen left, but those made now */
    for (i = 0; i < ua_ndraws; ++i) {
        const ua_draw *d = &ua_draws[i];
        const float T = (float)(UA_TS * UA_K);
        if (d->blend) continue;
        ua_draw_tiles(d, &x0, &y0, &x1, &y1);
        for (ty = y0; ty < y1; ++ty) {
            for (tx = x0; tx < x1; ++tx) {
                if (ua_t_dirty[ty * UA_TX + tx] && d->x0 <= tx * T && d->x1 >= (tx + 1) * T && d->y0 <= ty * T &&
                    d->y1 >= (ty + 1) * T) {
                    ua_t_lesser[ty * UA_TX + tx] = 0;
                }
            }
        }
    }
    ua_drop_draws();
    for (t = 0; t < UA_TX * UA_TY; ++t) {   /* the marks were uploaded: cleared (and cleared on the GPU next) */
        ua_t_lesser[t] |= ua_t_redo[t];
        if (ua_t_redo[t]) {
            x0 = (t % UA_TX) * UA_TS;
            y0 = (t / UA_TX) * UA_TS;
            for (y = y0; y < y0 + UA_TS; ++y) memset(ua_redo + (size_t)y * UA_W + x0, 0, UA_TS);
        }
    }
    memcpy(ua_t_redone, ua_t_redo, sizeof ua_t_redo);
    memset(ua_t_redo, 0, sizeof ua_t_redo);
    memset(ua_t_up, 0, sizeof ua_t_up);
    memset(ua_c_smooth, 0, sizeof ua_c_smooth);
    memset(ua_t_dirty, 0, sizeof ua_t_dirty);
    return 1;
}

/* ----------------------------------------------------------------------------------------- showing the shadow */

/* The fit's kernel along one axis: `out` window pixels for `in` shadow pixels.  c = (offset, out size, in size,
   unused), k = (stretch, support, taps, unused): Catmull-Rom, widened when shrinking (at most 32 taps). */
static void ua_axis(float c[4], float k[4], int offset, int out, int in) {
    double stretch = (double)out / in, support;
    if (stretch > 1.0) stretch = 1.0;
    if (stretch < 0.125) stretch = 0.125;
    support = 2.0 / stretch;
    c[0] = (float)offset;
    c[1] = (float)out;
    c[2] = (float)in;
    c[3] = 0.0f;
    k[0] = (float)stretch;
    k[1] = (float)support;
    k[2] = (float)min(32, (int)ceil(2.0 * support) + 1);
    k[3] = 0.0f;
}

/* The rectangles of the shadow made again (screen pixels), as the rectangles of `to` (w x h) the fit along the axis
   reads them from: c, k as ua_axis gives them; `along_x` the axis. */
static int ua_fit_rects(const float c[4], const float k[4], int along_x, int w, int h, RECT *out) {
    double scale = c[1] / c[2];
    int i;
    for (i = 0; i < ua_fit_n; ++i) {
        const RECT *r = &ua_fit_r[i];
        double a0 = (along_x ? r->left : r->top) * UA_K, a1 = (along_x ? r->right : r->bottom) * UA_K;
        int lo = (int)floor(c[0] + (a0 - k[1] - 1.0) * scale) - 2, hi = (int)ceil(c[0] + (a1 + k[1] + 1.0) * scale) + 2;
        if (along_x) {
            out[i].left = ua_clampi(lo, 0, w);
            out[i].right = ua_clampi(hi, 0, w);
            out[i].top = r->top * UA_K;
            out[i].bottom = r->bottom * UA_K;
        } else {
            out[i].top = ua_clampi(lo, 0, h);
            out[i].bottom = ua_clampi(hi, 0, h);
        }
    }
    return ua_fit_n;
}

static void ua_pass(IDirect3DPixelShader9 *ps, IDirect3DTexture9 *from, IDirect3DSurface9 *to, const float c[8]) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    IDirect3DDevice9_SetRenderTarget(dev, 0, to);
    IDirect3DDevice9_SetPixelShader(dev, ps);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)from);
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, c, 2);
    IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLESTRIP, 2, ua_quad, sizeof ua_quad[0]);
}

/* The shadow fitted into the window's picture (ua_W, cw x ch) at the picture's rectangle (px, py, pw, ph): whole,
   or where the shadow was made again; then into the back buffer.  0 on failure. */
static int ua_render(int px, int py, int pw, int ph) {
    static RECT rows[UA_MAX_CELLS], columns[UA_MAX_CELLS];
    static int last[4];
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    IDirect3DSurface9 *back = NULL;
    float c[8], k[8];
    int whole = ua_fit_whole || last[0] != px || last[1] != py || last[2] != pw || last[3] != ph, n = 0, i;
    int cw = (int)ua_pp.BackBufferWidth, ch = (int)ua_pp.BackBufferHeight;
    if (FAILED(IDirect3DDevice9_GetBackBuffer(dev, 0, 0, D3DBACKBUFFER_TYPE_MONO, &back))) return 0;
    if (FAILED(IDirect3DDevice9_BeginScene(dev))) {
        IDirect3DSurface9_Release(back);
        return 0;
    }
    ua_states();
    ua_axis(c, c + 4, px, pw, UA_SW);
    ua_axis(k, k + 4, py, ph, UA_SH);
    c[3] = (float)UA_SH;      /* the picture's height (the rows pass) */
    k[7] = (float)ua_mid_w;   /* the rows picture's width */
    if (whole) {
        ua_pass(ua_rows, ua_S.tex, ua_mid.surf, c);
        ua_pass(ua_columns, ua_mid.tex, ua_W.surf, k);
    } else if (ua_fit_n > 0) {
        n = ua_fit_rects(c, c + 4, 1, cw, UA_SH, rows);
        for (i = 0; i < n; ++i) {
            columns[i].left = rows[i].left;
            columns[i].right = rows[i].right;
        }
        ua_fit_rects(k, k + 4, 0, cw, ch, columns);
        IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_S.tex);
        IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, c, 2);
        ua_run(ua_rows, ua_mid.surf, rows, n, 1, 0, cw, UA_SH);
        IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)ua_mid.tex);
        IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, k, 2);
        ua_run(ua_columns, ua_W.surf, columns, n, 1, 0, cw, ch);
    }
    IDirect3DDevice9_SetTexture(dev, 0, NULL);
    IDirect3DDevice9_EndScene(dev);
    IDirect3DDevice9_StretchRect(dev, ua_W.surf, NULL, back, NULL, D3DTEXF_NONE);
    IDirect3DSurface9_Release(back);
    ua_fit_whole = 0;
    ua_fit_n = 0;
    last[0] = px;
    last[1] = py;
    last[2] = pw;
    last[3] = ph;
    return 1;
}

/* Shows the shadow in the window (cw x ch client) at the picture's rectangle (`frame` 1: this frame's, the screen
   locked; 0: what was shown last, for a repaint between frames).  1 shown (or minimized); 0 our device failed: the
   caller calls ua_fail and lets the game show its picture. */
static int ua_show(HWND hwnd, int cw, int ch, int px, int py, int pw, int ph, int frame) {
    HRESULT hr;
    if (IsIconic(hwnd)) {
        if (frame) {   /* (not followed while minimized: made again from the screen when shown again) */
            ua_drop_draws();
            ua_reset = 1;
        }
        return 1;
    }
    if (pw <= 0 || ph <= 0 || !ua_ready(hwnd, cw, ch)) return 0;
    if (frame && !ua_frame()) return 0;
    if (!ua_render(px, py, pw, ph)) return 0;
    hr = IDirect3DDevice9Ex_PresentEx(ua_dev, NULL, NULL, NULL, NULL, 0);
    return !(hr == D3DERR_DEVICELOST || hr == D3DERR_DEVICEHUNG || hr == D3DERR_DEVICEREMOVED ||
             hr == D3DERR_OUTOFVIDEOMEMORY || FAILED(hr));
}

/* ------------------------------------------------------------------------------------------------- set-up */

/* "<this DLL's folder>\<name>" into path (1024); 0 when it does not fit. */
static int ua_beside(HMODULE self, wchar_t *path, const wchar_t *name) {
    DWORD n = GetModuleFileNameW(self, path, 1024);
    wchar_t *slash;
    if (n == 0 || n >= 1024 || (slash = wcsrchr(path, L'\\')) == NULL) return 0;
    slash[1] = L'\0';
    if (wcslen(path) + wcslen(name) + 2 >= 1024) return 0;
    wcscat_s(path, 1024, name);
    return 1;
}

/* "Sharp Picture.ini" beside the DLL says Style=upscaled-art; the art folder is set. */
static int ua_chosen(HMODULE self) {
    wchar_t ini[1024], style[32];
    if (!ua_beside(self, ini, L"Sharp Picture.ini")) return 0;
    GetPrivateProfileStringW(L"Sharp Picture", L"Style", L"", style, 32, ini);
    if (_wcsicmp(style, L"upscaled-art") != 0) return 0;
    ua_compressed = GetPrivateProfileIntW(L"Sharp Picture", L"HDCompressed", 0, ini) != 0;
    if (!ua_beside(self, ua_dir, L"Upscaled Art\\")) return 0;
    return GetFileAttributesW(ua_dir) != INVALID_FILE_ATTRIBUTES;
}

#endif
