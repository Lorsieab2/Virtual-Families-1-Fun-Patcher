/* Upscaled Art -- shared by Fish Tycoon's and Plant Tycoon's "Upscaled Art.dll": the game drawn with its pictures
   made 4x bigger by waifu2x into a 4x picture (3200x2400), shown fitted to the window.

   THE IDEA.  The game keeps drawing its own 800x600 picture exactly as before (the mouse, the game's logic and the
   pixels it reads back stay stock).  Each draw of a picture onto the screen is drawn a second time, 4x, into a
   3200x2400 "shadow" of the screen: from the picture's 4x art (a PNG beside the DLL, "Upscaled Art\<name>.png",
   decoded with the game's own SDL_image), a recoloured copy of such art (the game's coloured text), or, for a
   surface with no art, from its own pixels made 4x smoothly (the AI 4K style's edge-directed 2x, twice; never by
   repeating pixels).  When the frame is shown, the shadow is shown instead of the 800x600 picture, fitted to the window.

   NEVER WRONG.  The shadow may only be less upscaled than it could be, never different from what the game drew:
     * The screen's reference (ua_ref) holds, for every screen pixel, the pixel the shadow's 4x4 block stands for.
       Before every mirrored draw (in its rectangle) and before the frame is shown (everywhere), every screen pixel
       that is not its reference -- something the game drew another way: direct pixel writes, fills, its own
       blitters -- has its 4x4 block made again from the real pixels (smoothly, then held to the pixel).  After a mirrored draw the reference is
       the real pixel the draw left.
     * A picture's art is checked when it is loaded: each 4x4 block's average must be within UA_TOL of the
       original pixel's 3x3 neighbourhood (premultiplied); a block that is not is painted from the original pixel,
       and a picture with more than UA_MAX_BAD of its blocks off is not used at all (another picture of the same
       name, a tinted sheet).  Each surface with art keeps a reference too: a picture the game changes after
       loading gets those blocks painted from its own pixels before it is drawn.
     * The game's own scaled or faded draws (its blitter with scale and alpha) are mirrored with the same
       geometry and blend and then checked like the art; any block off is painted from the real pixel.

   The includer defines UA_SDL2 (0: SDL 1.2, 1: SDL 2.0) before including this, gives ua_fn its SDL functions and
   calls the ua_* hooks.  No debug output; nothing is written. */
#ifndef FTFP_UPSCALED_ART_H
#define FTFP_UPSCALED_ART_H

#define COBJMACROS
#include <windows.h>
#include <d3d9.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define UA_W 800
#define UA_H 600
#define UA_K 4                          /* the art's scale */
#define UA_SW (UA_W * UA_K)
#define UA_SH (UA_H * UA_K)
#define UA_TOL 24                       /* a 4x4 block's average may differ this much from the pixel's neighbours */
#define UA_MAX_BAD 20                   /* percent of a picture's blocks that may be off before its art is unused */
#define UA_ART_BUDGET (320u << 20)      /* decoded art kept at once (bytes); least recently drawn goes first */
#define UA_BUCKETS 1024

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
    void(__cdecl *free_surface)(void *);
    void *(__cdecl *rw_from_mem)(void *, int);
    void *(__cdecl *img_load_rw)(void *, int);
#if UA_SDL2
    void *(__cdecl *convert_format)(void *, unsigned int, unsigned int);   /* SDL_ConvertSurfaceFormat */
    int(__cdecl *get_blend)(void *, int *);
    int(__cdecl *get_color_key)(void *, unsigned int *);
    int(__cdecl *get_alpha_mod)(void *, unsigned char *);
    int(__cdecl *get_color_mod)(void *, unsigned char *, unsigned char *, unsigned char *);
#else
    void *(__cdecl *convert)(void *, void *, unsigned int);                 /* SDL_ConvertSurface */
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

/* ------------------------------------------------------------------------------------------- the smooth 4x */

/* What has no art is never made 4x bigger by repeating pixels: it is made 4x by the AI 4K style's edge-directed 2x
   (native/common/vv4k_filters.c, after Hyllian's Super-xBR) run twice, here on premultiplied ARGB so see-through
   edges stay clean, then moved a pixel and a half (4x) so each 4x4 block stands centred on its pixel.  It works on
   tiles of up to UA_T x UA_T pixels (with UA_M pixels around them read too), only where pixels are marked. */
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

/* Pixels to make 4x, and where the 4x goes. */
typedef struct ua_plane {
    const unsigned char *pixels;
    int pitch, w, h;
    int kind;                           /* 0 opaque 0x??RRGGBB (the screen), 1 of format f, 2 straight ARGB */
    ua_format f;
    unsigned int *out;                  /* 4w x 4h: straight ARGB (kind 1, 2) or 0x00RRGGBB (kind 0) */
    int out_pitch;                      /* in pixels */
    unsigned char *mask;                /* w x h: 1 where a block is to be made; cleared as they are */
    int x0, y0, x1, y1;                 /* the marks' bounds (x1, y1 past them) */
    void (*done)(int x, int y);         /* after each block made (or NULL) */
} ua_plane;

static __forceinline unsigned int ua_plane_px(const ua_plane *p, int x, int y) {
    unsigned int v = ((const unsigned int *)(p->pixels + (size_t)y * p->pitch))[x];
    if (p->kind == 0) return v | 0xFF000000u;
    if (p->kind == 1) return ua_argb(&p->f, v);
    return v;
}

static __forceinline unsigned int ua_byte(float v) {
    return v <= 0.0f ? 0u : (v >= 255.0f ? 255u : (unsigned int)(v + 0.5f));
}

/* Makes the marked pixels' blocks in the box (bx0, by0)-(bx1, by1), at most UA_T square. */
static void ua_smooth_box(ua_plane *p, int bx0, int by0, int bx1, int by1) {
    int gx0 = bx0 - UA_M, gy0 = by0 - UA_M, gw = bx1 - bx0 + 2 * UA_M, gh = by1 - by0 + 2 * UA_M, x, y, i, j;
    for (j = 0; j < gh; ++j) {
        int sy = ua_clampi(gy0 + j, 0, p->h - 1);
        for (i = 0; i < gw; ++i) {
            unsigned int c = ua_plane_px(p, ua_clampi(gx0 + i, 0, p->w - 1), sy);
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
                    if (p->kind == 0) {
                        d[i] = (ua_byte(r) << 16) | (ua_byte(g) << 8) | ua_byte(b);
                    } else if (a < 0.5f) {
                        d[i] = 0;
                    } else {
                        float k = 255.0f / a;
                        d[i] = (ua_byte(a) << 24) | (ua_byte(r * k) << 16) | (ua_byte(g * k) << 8) | ua_byte(b * k);
                    }
                }
            }
            if (p->done != NULL) p->done(x, y);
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

/* A block from its pixel and its nearest neighbours, bilinear (premultiplied), centred on the pixel. */
static void ua_bilinear_block(ua_plane *p, int x, int y) {
    static const float wt[UA_K] = {0.375f, 0.125f, 0.125f, 0.375f};
    unsigned int c[4];
    int i, j, k;
    for (j = 0; j < UA_K; ++j) {
        int ny = ua_clampi(y + (j < 2 ? -1 : 1), 0, p->h - 1);
        unsigned int *d = p->out + (size_t)(y * UA_K + j) * p->out_pitch + (size_t)x * UA_K;
        for (i = 0; i < UA_K; ++i) {
            int nx = ua_clampi(x + (i < 2 ? -1 : 1), 0, p->w - 1);
            float w4[4], a = 0.0f, r = 0.0f, g = 0.0f, b = 0.0f;
            c[0] = ua_plane_px(p, x, y);
            c[1] = ua_plane_px(p, nx, y);
            c[2] = ua_plane_px(p, x, ny);
            c[3] = ua_plane_px(p, nx, ny);
            w4[0] = (1.0f - wt[i]) * (1.0f - wt[j]);
            w4[1] = wt[i] * (1.0f - wt[j]);
            w4[2] = (1.0f - wt[i]) * wt[j];
            w4[3] = wt[i] * wt[j];
            for (k = 0; k < 4; ++k) {
                float ta = (float)(c[k] >> 24) * w4[k];
                a += ta;
                r += (float)((c[k] >> 16) & 0xFFu) * ta;
                g += (float)((c[k] >> 8) & 0xFFu) * ta;
                b += (float)(c[k] & 0xFFu) * ta;
            }
            if (p->kind == 0) {
                d[i] = (ua_byte(r / 255.0f) << 16) | (ua_byte(g / 255.0f) << 8) | ua_byte(b / 255.0f);
            } else if (a < 0.5f) {
                d[i] = 0;
            } else {
                d[i] = (ua_byte(a) << 24) | (ua_byte(r / a) << 16) | (ua_byte(g / a) << 8) | ua_byte(b / a);
            }
        }
    }
}

/* Makes the marked pixels' blocks: tile by tile, a sparse tile's marks in small boxes.  When very many of the
   screen's are marked at once (a whole screen changed: a fade, a new screen), bilinear instead, to keep up. */
#define UA_FAST_MARKS 20000
static void ua_smooth(ua_plane *p) {
    int tx, ty;
    if (p->x0 >= p->x1 || p->y0 >= p->y1) return;
    if (p->kind == 0 && (p->x1 - p->x0) * (p->y1 - p->y0) > UA_FAST_MARKS) {
        int b[4], x, y;
        if (ua_marks_in(p, p->x0, p->y0, p->x1, p->y1, b) > UA_FAST_MARKS) {
            for (y = b[1]; y < b[3]; ++y) {
                unsigned char *m = p->mask + (size_t)y * p->w;
                for (x = b[0]; x < b[2]; ++x) {
                    if (!m[x]) continue;
                    m[x] = 0;
                    ua_bilinear_block(p, x, y);
                    if (p->done != NULL) p->done(x, y);
                }
            }
            p->x0 = p->y0 = p->x1 = p->y1 = 0;
            return;
        }
    }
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

/* A whole w x h picture of straight ARGB pixels (`kind` 1 with format f, or 2) made 4x into out (straight
   ARGB, pitch out_pitch); 0 when there is no memory. */
static int ua_smooth_all(const unsigned char *pixels, int pitch, int w, int h, int kind, const ua_format *f,
                         unsigned int *out, int out_pitch) {
    ua_plane p;
    memset(&p, 0, sizeof p);
    p.mask = (unsigned char *)malloc((size_t)w * h);
    if (p.mask == NULL) return 0;
    memset(p.mask, 1, (size_t)w * h);
    p.pixels = pixels;
    p.pitch = pitch;
    p.w = w;
    p.h = h;
    p.kind = kind;
    if (f != NULL) p.f = *f;
    p.out = out;
    p.out_pitch = out_pitch;
    p.x1 = w;
    p.y1 = h;
    ua_smooth(&p);
    free(p.mask);
    return 1;
}

/* ---------------------------------------------------------------------------------------------- tracked surfaces */

/* A surface the game draws from: loaded from a named picture, made by the game (name NULL), or a recoloured
   copy of another. */
typedef struct ua_entry {
    void *surface;
    struct ua_entry *next;              /* in its bucket */
    char *name;                         /* the game's name of the picture */
    int w, h;
    int state;                          /* 0 not tried yet, 1 art in memory, 2 none possible, 3 let go (budget) */
    unsigned int *ref;                  /* w x h: the surface's pixels the art stands for (raw) */
    void *art_surface;                  /* the decoded art (an SDL surface, ARGB8888, 4w x 4h) */
    unsigned int *art;                  /* its pixels, straight ARGB */
    int art_pitch;                      /* in pixels */
    int owned;                          /* art is ours (malloc: smoothed or recoloured), not a decoded surface */
    int no_file;                        /* its art file is missing or wrong (not looked for again) */
    void *parent;                       /* a recoloured copy: the surface it was copied from, */
    unsigned int tint;                  /* and the colour (0xRRGGBB) its pixels were multiplied by */
    unsigned int used;                  /* the draw count when it was last drawn */
} ua_entry;

static ua_entry *ua_table[UA_BUCKETS];
static wchar_t ua_dir[1024];            /* "<DLL folder>\Upscaled Art\" */
static size_t ua_art_bytes;
static unsigned int ua_clock;

static unsigned int ua_bucket(const void *surface) { return (unsigned int)(((UINT_PTR)surface >> 4) % UA_BUCKETS); }

static ua_entry *ua_find(const void *surface) {
    ua_entry *e;
    for (e = ua_table[ua_bucket(surface)]; e != NULL; e = e->next) {
        if (e->surface == surface) return e;
    }
    return NULL;
}

static void ua_drop_art(ua_entry *e) {
    if (e->art_surface != NULL) ua_fn.free_surface(e->art_surface);
    if (e->owned) free(e->art);
    if (e->art_surface != NULL || (e->owned && e->art != NULL)) ua_art_bytes -= (size_t)e->w * e->h * UA_K * UA_K * 4;
    e->art_surface = NULL;
    e->art = NULL;
    e->owned = 0;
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

/* The game's loader made `surface` from the picture `name`. */
static void ua_loaded(void *surface, const char *name) {
    ua_entry *e;
    size_t n;
    if (surface == NULL || name == NULL) return;
    ua_forget(surface);
    n = strlen(name);
    if (n == 0 || n > 200) return;
    e = (ua_entry *)calloc(1, sizeof *e);
    if (e == NULL) return;
    e->name = (char *)malloc(n + 1);
    if (e->name == NULL) {
        free(e);
        return;
    }
    memcpy(e->name, name, n + 1);
    e->surface = surface;
    e->next = ua_table[ua_bucket(surface)];
    ua_table[ua_bucket(surface)] = e;
}

/* A surface the game made itself: tracked without a name (its art is its own pixels made 4x smoothly). */
static ua_entry *ua_track(void *surface) {
    ua_entry *e = (ua_entry *)calloc(1, sizeof *e);
    if (e == NULL) return NULL;
    e->surface = surface;
    e->next = ua_table[ua_bucket(surface)];
    ua_table[ua_bucket(surface)] = e;
    return e;
}

/* The game made `surface` as a copy of `parent` with each pixel's colour times `rgb` (0xRRGGBB; its text in a
   colour): its art is the parent's art in that colour. */
static void ua_recoloured(void *surface, void *parent, unsigned int rgb) {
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
/* The decoded art file as an ARGB8888 SDL surface (NULL when there is none). */
static void *ua_decode(const wchar_t *path) {
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    LARGE_INTEGER size;
    void *data, *rw, *decoded, *argb = NULL;
    DWORD got = 0;
    if (file == INVALID_HANDLE_VALUE) return NULL;
    if (!GetFileSizeEx(file, &size) || size.QuadPart <= 0 || size.QuadPart > (64 << 20) ||
        (data = malloc((size_t)size.QuadPart)) == NULL) {
        CloseHandle(file);
        return NULL;
    }
    if (!ReadFile(file, data, (DWORD)size.QuadPart, &got, NULL) || got != (DWORD)size.QuadPart) {
        CloseHandle(file);
        free(data);
        return NULL;
    }
    CloseHandle(file);
    rw = ua_fn.rw_from_mem(data, (int)got);
    decoded = rw != NULL ? ua_fn.img_load_rw(rw, 1) : NULL;
    if (decoded != NULL) {
#if UA_SDL2
        argb = ua_fn.convert_format(decoded, 0x16362004u, 0);   /* SDL_PIXELFORMAT_ARGB8888 */
#else
        /* SDL 1.2's SDL_PixelFormat for 0xAARRGGBB; SDL_ConvertSurface copies the alpha (it blits without it) */
        struct {
            void *palette;
            unsigned char bits, bytes, rloss, gloss, bloss, aloss, rshift, gshift, bshift, ashift;
            unsigned int rmask, gmask, bmask, amask, colorkey;
            unsigned char alpha;
        } format;
        memset(&format, 0, sizeof format);
        format.bits = 32;
        format.bytes = 4;
        format.rshift = 16;
        format.gshift = 8;
        format.ashift = 24;
        format.rmask = 0xFF0000u;
        format.gmask = 0xFF00u;
        format.bmask = 0xFFu;
        format.amask = 0xFF000000u;
        format.alpha = 255;
        argb = ua_fn.convert(decoded, &format, 0);
#endif
        ua_fn.free_surface(decoded);
    }
    free(data);
    return argb;
}
#endif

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
   the neighbourhood of pixel (x, y) of `px` (w x h, straight ARGB), premultiplied, channel by channel? */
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
               a sheet), the part's edge passes the check against its see-through neighbours */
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
            p.pixels = (const unsigned char *)orig;
            p.pitch = w * 4;
            p.kind = 2;
            p.out = art;
            p.out_pitch = pitch;
            ua_smooth(&p);
        }
        free(p.mask);
    }
    return (long long)bad * 100 <= (long long)UA_MAX_BAD * w * h;
}

static void ua_evict(size_t need) {
    while (ua_art_bytes + need > UA_ART_BUDGET) {
        ua_entry *oldest = NULL, *e;
        int b;
        for (b = 0; b < UA_BUCKETS; ++b) {
            for (e = ua_table[b]; e != NULL; e = e->next) {
                if (e->art != NULL && (oldest == NULL || (int)(e->used - oldest->used) < 0)) oldest = e;
            }
        }
        if (oldest == NULL) return;
        ua_drop_art(oldest);
        oldest->state = 3;
    }
}

/* Our own art for the entry (4w x 4h, malloc), counted in the budget. */
static unsigned int *ua_own_art(ua_entry *e, int w, int h) {
    size_t bytes = (size_t)w * h * UA_K * UA_K * 4;
    unsigned int *art;
    ua_evict(bytes);
    art = (unsigned int *)malloc(bytes);
    if (art == NULL) return NULL;
    e->art_surface = NULL;
    e->art = art;
    e->art_pitch = w * UA_K;
    e->owned = 1;
    ua_art_bytes += bytes;
    return art;
}

/* The picture's art file, checked against the entry's reference: 1 when the entry has it. */
static int ua_file_art(ua_entry *e, const ua_format *f, int w, int h) {
    static const char *const prefixes[3] = {"", "images\\", ""};
    const char *bare;
    wchar_t path[1024];
    void *art = NULL;
    unsigned int *orig;
    int ok = 0, i;
    if (e->name == NULL || e->no_file) return 0;
    e->no_file = 1;
    bare = e->name;
    while (*bare == '/' || *bare == '\\' || *bare == '.') ++bare;
    if (_strnicmp(bare, "images", 6) == 0 && (bare[6] == '/' || bare[6] == '\\')) bare += 7;
    ua_evict((size_t)w * h * UA_K * UA_K * 4);
    for (i = 0; i < 3 && art == NULL; ++i) {
        const char *name = i == 0 ? e->name : bare;
        if (i == 2 && bare == e->name) break;
        if (!ua_art_path(path, prefixes[i], name)) continue;
        art = ua_decode(path);
        if (art != NULL && (UA_SURF_W(art) != w * UA_K || UA_SURF_H(art) != h * UA_K || UA_PITCH(art) % 4 != 0 ||
                            UA_PIXELS(art) == NULL)) {
            ua_fn.free_surface(art);
            art = NULL;
        }
    }
    if (art == NULL) return 0;
    if ((orig = (unsigned int *)malloc((size_t)w * h * 4)) == NULL) {
        ua_fn.free_surface(art);
        return 0;
    }
    for (i = 0; i < h * w; ++i) orig[i] = ua_argb(f, e->ref[i]);
    __try {
        ok = ua_check_art((unsigned int *)UA_PIXELS(art), UA_PITCH(art) / 4, orig, w, h);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        ok = 0;
    }
    free(orig);
    if (!ok) {
        ua_fn.free_surface(art);
        return 0;
    }
    e->art_surface = art;
    e->art = (unsigned int *)UA_PIXELS(art);
    e->art_pitch = UA_PITCH(art) / 4;
    e->owned = 0;
    e->no_file = 0;
    ua_art_bytes += (size_t)w * h * UA_K * UA_K * 4;
    return 1;
}

static int ua_art_ready(ua_entry *e, const void *surface, const ua_format *f);

/* A recoloured copy: its parent's art (from a file) times its colour.  1 when the entry has it. */
static int ua_parent_art(ua_entry *e, int w, int h) {
    ua_entry *pe;
    ua_format pf;
    int ok = 0, x, y;
    unsigned int tr = (e->tint >> 16) & 0xFFu, tg = (e->tint >> 8) & 0xFFu, tb = e->tint & 0xFFu;
    if (e->parent == NULL || (pe = ua_find(e->parent)) == NULL || pe->name == NULL || pe->parent != NULL) return 0;
    if (UA_SURF_W(e->parent) != w || UA_SURF_H(e->parent) != h || ua_fn.lock(e->parent) != 0) return 0;
    if (ua_read_format(e->parent, &pf) && ua_art_ready(pe, e->parent, &pf) && !pe->owned) {
        unsigned int *art = ua_own_art(e, w, h);
        if (art != NULL && pe->art != NULL) {
            for (y = 0; y < h * UA_K; ++y) {
                const unsigned int *from = pe->art + (size_t)y * pe->art_pitch;
                unsigned int *to = art + (size_t)y * w * UA_K;
                for (x = 0; x < w * UA_K; ++x) {
                    unsigned int p = from[x];
                    to[x] = (p & 0xFF000000u) | (ua_div255(((p >> 16) & 0xFFu) * tr) << 16) |
                            (ua_div255(((p >> 8) & 0xFFu) * tg) << 8) | ua_div255((p & 0xFFu) * tb);
                }
            }
            ok = 1;
        } else if (art != NULL) {
            ua_drop_art(e);
        }
    }
    ua_fn.unlock(e->parent);
    return ok;
}

/* The surface's own pixels made 4x smoothly (its reference brought up to date).  1 when the entry has it. */
static int ua_smoothed_art(ua_entry *e, const void *surface, const ua_format *f, int w, int h) {
    const unsigned char *pixels = (const unsigned char *)UA_PIXELS(surface);
    int pitch = UA_PITCH(surface), y;
    unsigned int *art = ua_own_art(e, w, h);
    if (art == NULL) return 0;
    for (y = 0; y < h; ++y) memcpy(e->ref + (size_t)y * w, pixels + (size_t)y * pitch, (size_t)w * 4);
    if (!ua_smooth_all(pixels, pitch, w, h, 1, f, art, w * UA_K)) {
        ua_drop_art(e);
        return 0;
    }
    return 1;
}

/* Makes the surface's art current (when first drawn, or again after being let go): its art file, else its
   parent's art recoloured, else its own pixels made 4x smoothly; the entry has art when this returns 1.  Pixels
   the game changed since are made again (smoothly) from its own pixels. */
static int ua_art_ready(ua_entry *e, const void *surface, const ua_format *f) {
    int w = UA_SURF_W(surface), h = UA_SURF_H(surface), pitch = UA_PITCH(surface), x, y;
    const unsigned char *pixels = (const unsigned char *)UA_PIXELS(surface);
    ua_plane p;
    e->used = ++ua_clock;
    if (e->state != 0 && (e->w != w || e->h != h)) {   /* another surface where a freed one was */
        ua_drop_art(e);
        free(e->ref);
        free(e->name);
        e->ref = NULL;
        e->name = NULL;
        e->parent = NULL;
        e->no_file = 0;
        e->state = 0;
    }
    if (e->state == 2) return 0;
    if (e->state == 0 || e->state == 3) {
        if (w <= 0 || h <= 0 || w > 4096 || h > 4096 || pixels == NULL) {
            e->state = 2;
            return 0;
        }
        if (e->ref == NULL) {
            e->w = w;
            e->h = h;
            e->ref = (unsigned int *)malloc((size_t)w * h * 4);
            if (e->ref == NULL) {
                e->state = 2;
                return 0;
            }
            for (y = 0; y < h; ++y) memcpy(e->ref + (size_t)y * w, pixels + (size_t)y * pitch, (size_t)w * 4);
        }
        e->state = 2;
        if (!ua_file_art(e, f, w, h) && !ua_parent_art(e, w, h) && !ua_smoothed_art(e, surface, f, w, h)) {
            e->state = 3;   /* (no memory now: tried again next time) */
            return 0;
        }
        e->state = 1;
    }
    /* the game's changes since: those blocks made from its own pixels */
    memset(&p, 0, sizeof p);
    p.w = w;
    p.h = h;
    for (y = 0; y < h; ++y) {
        const unsigned int *now = (const unsigned int *)(pixels + (size_t)y * pitch);
        unsigned int *was = e->ref + (size_t)y * w;
        if (memcmp(now, was, (size_t)w * 4) == 0) continue;
        for (x = 0; x < w; ++x) {
            if (now[x] != was[x]) {
                was[x] = now[x];
                if (p.mask == NULL) p.mask = (unsigned char *)calloc((size_t)w * h, 1);
                if (p.mask != NULL) {
                    ua_mark(&p, x, y);
                } else {
                    ua_fill_block(e->art, e->art_pitch, x, y, ua_argb(f, now[x]));
                }
            }
        }
    }
    if (p.mask != NULL) {
        p.pixels = pixels;
        p.pitch = pitch;
        p.kind = 1;
        p.f = *f;
        p.out = e->art;
        p.out_pitch = e->art_pitch;
        ua_smooth(&p);
        free(p.mask);
    }
    return 1;
}

/* -------------------------------------------------------------------------------------------- the screen's shadow */

static unsigned int *ua_shadow;         /* UA_SW x UA_SH, 0x00RRGGBB */
static unsigned int *ua_ref;            /* UA_W x UA_H: the screen pixel each block stands for (raw) */
static int ua_live;                     /* the shadow follows the screen (it is being shown) */
static const unsigned char *ua_screen;  /* the screen's pixels (800x600, 0x??RRGGBB) and their pitch: set by the */
static int ua_screen_pitch;             /* includer before each call below (the screen locked) */
static int ua_dirty;                    /* the shadow changed since it was last shown */
static unsigned char ua_screen_marks[UA_W * UA_H];
static ua_plane ua_sp;                  /* the screen's blocks to make from its own pixels */

static int ua_fits(int x, int y);

/* Moves an off block a little (at most UA_SHIFT a channel) to its pixel's value (its average), keeping its detail;
   1 when it fits then.  A block further off shows something else than the game drew (its detail would be wrong:
   another picture's edge, what was under a petal) and is left to be made again from the screen's pixels. */
#define UA_SHIFT 12
static int ua_shift_block(int x, int y) {
    unsigned int *block = ua_shadow + (size_t)y * UA_K * UA_SW + (size_t)x * UA_K;
    unsigned int p = ((const unsigned int *)(ua_screen + (size_t)y * ua_screen_pitch))[x];
    int sum[3] = {0, 0, 0}, d[3], i, j, k;
    for (j = 0; j < UA_K; ++j) {
        for (i = 0; i < UA_K; ++i) {
            unsigned int q = block[(size_t)j * UA_SW + i];
            sum[0] += (int)((q >> 16) & 0xFFu);
            sum[1] += (int)((q >> 8) & 0xFFu);
            sum[2] += (int)(q & 0xFFu);
        }
    }
    for (k = 0; k < 3; ++k) {
        d[k] = (int)((p >> (16 - 8 * k)) & 0xFFu) - (sum[k] + 8) / 16;
        if (d[k] > UA_SHIFT || d[k] < -UA_SHIFT) return 0;   /* not the same picture there: made again instead */
    }
    for (j = 0; j < UA_K; ++j) {
        for (i = 0; i < UA_K; ++i) {
            unsigned int q = block[(size_t)j * UA_SW + i], out = 0;
            for (k = 0; k < 3; ++k) {
                int c = (int)((q >> (16 - 8 * k)) & 0xFFu) + d[k];
                out |= (unsigned int)ua_clampi(c, 0, 255) << (16 - 8 * k);
            }
            block[(size_t)j * UA_SW + i] = out;
        }
    }
    return ua_fits(x, y);
}

static void ua_screen_block_done(int x, int y) {
    if (!ua_fits(x, y) && !ua_shift_block(x, y)) {
        ua_fill_block(ua_shadow, UA_SW, x, y, ((const unsigned int *)(ua_screen + (size_t)y * ua_screen_pitch))[x] &
                                                   0xFFFFFFu);
    }
}

/* Makes the marked screen pixels' blocks. */
/* A block made from the screen's pixels that is still off (a thin line, a lone dot) is moved to its pixel's
   value, or failing that is the pixel. */
static void ua_flush(void) {
    if (ua_sp.x0 >= ua_sp.x1) return;
    ua_sp.pixels = ua_screen;
    ua_sp.pitch = ua_screen_pitch;
    ua_sp.w = UA_W;
    ua_sp.h = UA_H;
    ua_sp.kind = 0;
    ua_sp.out = ua_shadow;
    ua_sp.out_pitch = UA_SW;
    ua_sp.mask = ua_screen_marks;
    ua_sp.done = ua_screen_block_done;
    ua_smooth(&ua_sp);
    ua_dirty = 1;
}

/* Starts following the screen: the shadow from its pixels as they are. */
static int ua_start(void) {
    const unsigned char *pixels = ua_screen;
    int pitch = ua_screen_pitch, x, y;
    if (ua_shadow == NULL) {
        ua_shadow = (unsigned int *)VirtualAlloc(NULL, (size_t)UA_SW * UA_SH * 4, MEM_COMMIT | MEM_RESERVE,
                                                 PAGE_READWRITE);
        ua_ref = (unsigned int *)malloc((size_t)UA_W * UA_H * 4);
        if (ua_shadow == NULL || ua_ref == NULL) return 0;
    }
    ua_sp.mask = ua_screen_marks;
    ua_sp.w = UA_W;
    for (y = 0; y < UA_H; ++y) {
        const unsigned int *row = (const unsigned int *)(pixels + (size_t)y * pitch);
        memcpy(ua_ref + (size_t)y * UA_W, row, UA_W * 4);
        for (x = 0; x < UA_W; ++x) ua_mark(&ua_sp, x, y);
    }
    ua_flush();
    ua_live = 1;
    ua_dirty = 1;
    return 1;
}

static void ua_stop(void) { ua_live = 0; }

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

/* Does the block of screen pixel (x, y) fit it: its average within UA_TOL of the pixel's 3x3 neighbourhood, channel
   by channel (the shadow and the screen are opaque)?  A block that is just the pixel always does. */
static int ua_fits(int x, int y) {
    const unsigned int *block = ua_shadow + (size_t)y * UA_K * UA_SW + (size_t)x * UA_K;
    unsigned int p = ((const unsigned int *)(ua_screen + (size_t)y * ua_screen_pitch))[x] & 0xFFFFFFu;
    int sum[3] = {0, 0, 0}, lo[3] = {255, 255, 255}, hi[3] = {0, 0, 0}, i, j, k, same = 1;
    for (j = 0; j < UA_K; ++j, block += UA_SW) {
        for (i = 0; i < UA_K; ++i) {
            unsigned int q = block[i];
            same &= q == p;
            sum[0] += (int)((q >> 16) & 0xFFu);
            sum[1] += (int)((q >> 8) & 0xFFu);
            sum[2] += (int)(q & 0xFFu);
        }
    }
    if (same) return 1;
    for (j = y - 1; j <= y + 1; ++j) {
        const unsigned int *row;
        if (j < 0 || j >= UA_H) continue;
        row = (const unsigned int *)(ua_screen + (size_t)j * ua_screen_pitch);
        for (i = x - 1; i <= x + 1; ++i) {
            int c[3];
            if (i < 0 || i >= UA_W) continue;
            c[0] = (int)((row[i] >> 16) & 0xFFu);
            c[1] = (int)((row[i] >> 8) & 0xFFu);
            c[2] = (int)(row[i] & 0xFFu);
            for (k = 0; k < 3; ++k) {
                if (c[k] < lo[k]) lo[k] = c[k];
                if (c[k] > hi[k]) hi[k] = c[k];
            }
        }
    }
    for (k = 0; k < 3; ++k) {
        int avg = (sum[k] + UA_K * UA_K / 2) / (UA_K * UA_K);
        if (avg < lo[k] - UA_TOL || avg > hi[k] + UA_TOL) return 0;
    }
    return 1;
}

/* Every block in the rectangle that does not fit its pixel is moved to the pixel's value (keeping its detail), or
   when that cannot fit, marked to be made from the screen's pixels. */
static void ua_check(int x, int y, int w, int h) {
    int i, j;
    if (!ua_clip_screen(&x, &y, &w, &h)) return;
    ua_sp.mask = ua_screen_marks;
    ua_sp.w = UA_W;
    for (j = y; j < y + h; ++j) {
        for (i = x; i < x + w; ++i) {
            if (!ua_fits(i, j)) {
                ua_dirty = 1;
                if (!ua_shift_block(i, j)) ua_mark(&ua_sp, i, j);
            }
        }
    }
}

/* Every block in the rectangle that does not fit its pixel is made again from the screen's pixels. */
static void ua_verify(int x, int y, int w, int h) {
    ua_check(x, y, w, h);
    ua_flush();
}

/* The pixels just inside and just outside the rectangle's edge (their neighbourhoods changed with it). */
static void ua_verify_ring(int x, int y, int w, int h) {
    ua_check(x - 1, y - 1, w + 2, 2);
    ua_check(x - 1, y + h - 1, w + 2, 2);
    ua_check(x - 1, y + 1, 2, h - 2);
    ua_check(x + w - 1, y + 1, 2, h - 2);
    ua_flush();
}

/* Screen pixels in the rectangle that are not their reference (drawn some way the hooks do not see): their blocks
   made from the screen's pixels (smoothly), and their neighbours' blocks checked again. */
static void ua_sync(int x, int y, int w, int h) {
    static unsigned char changed[UA_W * UA_H];
    int i, j, n = 0;
    if (!ua_clip_screen(&x, &y, &w, &h)) return;
    for (j = y; j < y + h; ++j) {
        const unsigned int *now = (const unsigned int *)(ua_screen + (size_t)j * ua_screen_pitch) + x;
        unsigned int *was = ua_ref + (size_t)j * UA_W + x;
        if (memcmp(now, was, (size_t)w * 4) == 0) continue;
        for (i = 0; i < w; ++i) {
            if (now[i] != was[i]) {
                was[i] = now[i];
                ua_sp.mask = ua_screen_marks;
                ua_sp.w = UA_W;
                ua_mark(&ua_sp, x + i, j);
                changed[(size_t)j * UA_W + x + i] = 1;
                ++n;
            }
        }
    }
    if (n == 0) return;
    ua_flush();
    for (j = y; j < y + h; ++j) {
        for (i = x; i < x + w; ++i) {
            if (changed[(size_t)j * UA_W + i]) ua_check(i - 1, j - 1, 3, 3);
        }
    }
    ua_flush();
    for (j = y; j < y + h; ++j) memset(changed + (size_t)j * UA_W + x, 0, (size_t)w);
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

/* A source for the shadow: the art (4x) or the surface's own pixels (each 4x4). */
typedef struct ua_source {
    const unsigned int *art;            /* straight ARGB, 4w x 4h, or NULL */
    int art_pitch;
    const unsigned char *pixels;
    int pitch;
    ua_format f;
    int w, h;
} ua_source;

static __forceinline unsigned int ua_texel(const ua_source *s, int u, int v) {
    if (s->art != NULL) return s->art[(size_t)v * s->art_pitch + u];
    return ua_argb(&s->f, ((const unsigned int *)(s->pixels + (size_t)(v / UA_K) * s->pitch))[u / UA_K]);
}

/* One shadow pixel under straight ARGB p with alpha `alpha` (0..255, already with the draw's own alpha). */
static __forceinline void ua_put(unsigned int *d, unsigned int p, unsigned int alpha) {
    unsigned int q, inv;
    if (alpha == 0) return;
    if (alpha >= 255) {
        *d = p & 0xFFFFFFu;
        return;
    }
    q = *d;
    inv = 255 - alpha;
    *d = (ua_div255(((p >> 16) & 0xFFu) * alpha + ((q >> 16) & 0xFFu) * inv) << 16) |
         (ua_div255(((p >> 8) & 0xFFu) * alpha + ((q >> 8) & 0xFFu) * inv) << 8) |
         ua_div255((p & 0xFFu) * alpha + (q & 0xFFu) * inv);
}

/* Fills `s` for `surface`: its art (checked, recoloured or smoothed) when it can have some, else its pixels (not
   mirrored then: the screen's check makes those blocks from the real pixels).  0 when it is not 32-bit. */
static int ua_source_for(void *surface, ua_source *s) {
    ua_entry *e;
    memset(s, 0, sizeof *s);
    if (!ua_read_format(surface, &s->f)) return 0;
    s->pixels = (const unsigned char *)UA_PIXELS(surface);
    s->pitch = UA_PITCH(surface);
    s->w = UA_SURF_W(surface);
    s->h = UA_SURF_H(surface);
    e = ua_find(surface);
    if (e == NULL) e = ua_track(surface);
    if (e != NULL && ua_art_ready(e, surface, &s->f)) {
        s->art = e->art;
        s->art_pitch = e->art_pitch;
    }
    return 1;
}

/* A blit at 1:1 of source rectangle (sx, sy, w, h) of the source's art to the screen at (dx, dy), all clipped
   already.  blend: 1 blend by the pixel's alpha (when the source has one) times `alpha`, 0 copy. */
static void ua_mirror_blit(const ua_source *s, int sx, int sy, int w, int h, int dx, int dy, int blend,
                           unsigned int alpha) {
    int i, j;
    for (j = 0; j < h * UA_K; ++j) {
        unsigned int *d = ua_shadow + (size_t)(dy * UA_K + j) * UA_SW + (size_t)dx * UA_K;
        int v = sy * UA_K + j;
        const unsigned int *p = s->art + (size_t)v * s->art_pitch + (size_t)sx * UA_K;
        if (!blend) {
            for (i = 0; i < w * UA_K; ++i) d[i] = p[i] & 0xFFFFFFu;
        } else {
            for (i = 0; i < w * UA_K; ++i) ua_put(d + i, p[i], ua_div255((p[i] >> 24) * alpha));
        }
    }
    ua_dirty = 1;
}

/* A scaled draw: source rectangle (sx, sy, sw, sh) to screen rectangle (dx, dy, dw, dh) (not clipped),
   bilinear in the 4x source (premultiplied), blended by the pixel's alpha times `alpha`. */
static void ua_mirror_scaled(const ua_source *s, int sx, int sy, int sw, int sh, int dx, int dy, int dw, int dh,
                             unsigned int alpha) {
    static int col0[UA_SW], col1[UA_SW];
    static float colw[UA_SW];
    int X0 = dx * UA_K, Y0 = dy * UA_K, W = dw * UA_K, H = dh * UA_K, x0 = X0, y0 = Y0, x1 = X0 + W, y1 = Y0 + H;
    int umin = sx * UA_K, vmin = sy * UA_K, umax = (sx + sw) * UA_K - 1, vmax = (sy + sh) * UA_K - 1, X, Y;
    double fu, fv;
    float ga = alpha / 255.0f;
    if (W <= 0 || H <= 0 || sw <= 0 || sh <= 0) return;
    fu = (double)(sw * UA_K) / W;
    fv = (double)(sh * UA_K) / H;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > UA_SW) x1 = UA_SW;
    if (y1 > UA_SH) y1 = UA_SH;
    for (X = x0; X < x1; ++X) {
        double u = umin + (X - X0 + 0.5) * fu - 0.5;
        int u0;
        if (u < umin) u = umin;
        if (u > umax) u = umax;
        u0 = (int)u;
        colw[X] = (float)(u - u0);
        col0[X] = s->art != NULL ? u0 : u0 / UA_K;
        col1[X] = s->art != NULL ? (u0 < umax ? u0 + 1 : u0) : (u0 < umax ? u0 + 1 : u0) / UA_K;
    }
    for (Y = y0; Y < y1; ++Y) {
        double v = vmin + (Y - Y0 + 0.5) * fv - 0.5;
        int v0, v1;
        float wy;
        const unsigned int *r0, *r1;
        unsigned int *d = ua_shadow + (size_t)Y * UA_SW;
        if (v < vmin) v = vmin;
        if (v > vmax) v = vmax;
        v0 = (int)v;
        v1 = v0 < vmax ? v0 + 1 : v0;
        wy = (float)(v - v0);
        if (s->art != NULL) {
            r0 = s->art + (size_t)v0 * s->art_pitch;
            r1 = s->art + (size_t)v1 * s->art_pitch;
        } else {
            r0 = (const unsigned int *)(s->pixels + (size_t)(v0 / UA_K) * s->pitch);
            r1 = (const unsigned int *)(s->pixels + (size_t)(v1 / UA_K) * s->pitch);
        }
        for (X = x0; X < x1; ++X) {
            unsigned int t[4], q = d[X];
            float wx = colw[X], w4[4], a = 0.0f, r = 0.0f, g = 0.0f, b = 0.0f, inv;
            int k;
            t[0] = r0[col0[X]];
            t[1] = r0[col1[X]];
            t[2] = r1[col0[X]];
            t[3] = r1[col1[X]];
            if (s->art == NULL) {
                for (k = 0; k < 4; ++k) t[k] = ua_argb(&s->f, t[k]);
            }
            if (((t[0] | t[1] | t[2] | t[3]) >> 24) == 0) continue;   /* clear */
            w4[0] = (1.0f - wx) * (1.0f - wy);
            w4[1] = wx * (1.0f - wy);
            w4[2] = (1.0f - wx) * wy;
            w4[3] = wx * wy;
            for (k = 0; k < 4; ++k) {
                float ta = (float)(t[k] >> 24) * w4[k];
                a += ta;
                r += (float)((t[k] >> 16) & 0xFFu) * ta;
                g += (float)((t[k] >> 8) & 0xFFu) * ta;
                b += (float)(t[k] & 0xFFu) * ta;
            }
            /* premultiplied over the shadow: d = src * ga + d * (1 - a * ga) */
            a *= ga / 255.0f;
            if (a <= 0.0f) continue;
            inv = 1.0f - a;
            r = r * (ga / 255.0f) + (float)((q >> 16) & 0xFFu) * inv;
            g = g * (ga / 255.0f) + (float)((q >> 8) & 0xFFu) * inv;
            b = b * (ga / 255.0f) + (float)(q & 0xFFu) * inv;
            d[X] = ((unsigned int)(r > 255.0f ? 255.0f : r + 0.5f) << 16) |
                   ((unsigned int)(g > 255.0f ? 255.0f : g + 0.5f) << 8) | (unsigned int)(b > 255.0f ? 255.0f : b + 0.5f);
        }
    }
    ua_dirty = 1;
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
   check paints it from the real pixels). */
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

/* The plain blit: before the game's blit (rectangle already clipped by ua_clip_blit). */
static void ua_before(const int *c) {
    if (ua_live) ua_sync(c[4], c[5], c[2], c[3]);
}

/* After the game's blit succeeded: the same draw into the shadow. */
static void ua_after_blit(void *src, const int *c) {
    ua_source s;
    int mode;
    if (!ua_live) return;
    if (!ua_source_for(src, &s) || s.art == NULL || (mode = ua_blit_mode(src, &s.f)) < 0) {
        return;   /* the next check makes it from the screen's pixels */
    }
    ua_mirror_blit(&s, c[0], c[1], c[2], c[3], c[4], c[5], mode, 255);
    ua_settle(c[4], c[5], c[2], c[3]);
    /* a blend is checked like a scaled draw (what was under it shows through, and the art's edges are its own); an
       opaque copy only along its edge (its blocks are the art's, checked against the picture when it was loaded,
       or the pixels' own; the neighbourhoods across the edge changed) */
    if (mode == 1 || (s.art != NULL && s.f.a >= 0)) {
        ua_verify(c[4] - 1, c[5] - 1, c[2] + 2, c[3] + 2);
    } else {
        ua_verify_ring(c[4], c[5], c[2], c[3]);
    }
}

/* The game's blitter with scale and alpha: its rectangle on the screen (made as the game makes it: scaled size
   truncated, centred on the unscaled one when asked), widened by a pixel. */
static int ua_ex_rect(int x, int y, int sw, int sh, float scale, int centred, int r[4]) {
    int w = (int)(short)(int)(sw * scale), h = (int)(short)(int)(sh * scale);   /* (16-bit, truncated) */
    if (w <= 0 || h <= 0) return 0;
    if (centred) {
        x -= (w - sw) / 2;
        y -= (h - sh) / 2;
    }
    r[0] = x;
    r[1] = y;
    r[2] = w;
    r[3] = h;
    return 1;
}

/* After the game's scaled or faded blit: the same draw into the shadow, then checked. */
static void ua_after_ex(void *src, int sx, int sy, int sw, int sh, const int r[4], float alpha) {
    ua_source s;
    unsigned int a = alpha >= 1.0f ? 255u : (unsigned int)(alpha * 255.0f + 0.5f);
    if (!ua_live) return;
    if (ua_source_for(src, &s) && s.art != NULL && sx >= 0 && sy >= 0 && sx + sw <= s.w && sy + sh <= s.h) {
        ua_mirror_scaled(&s, sx, sy, sw, sh, r[0], r[1], r[2], r[3], a);
        ua_settle(r[0] - 1, r[1] - 1, r[2] + 2, r[3] + 2);
        ua_verify(r[0] - 1, r[1] - 1, r[2] + 2, r[3] + 2);
    }
}

/* ----------------------------------------------------------------------------------------- showing the shadow */

#include "upscaled_art_vs.h"
#include "upscaled_art_rows.h"
#include "upscaled_art_columns.h"

typedef HRESULT(WINAPI *ua_create9ex_fn)(UINT, IDirect3D9Ex **);

static int ua_failed;                   /* our device failed: the game draws, for the rest of the session */
static ua_create9ex_fn ua_create9ex;
static IDirect3D9Ex *ua_d3d;
static IDirect3DDevice9Ex *ua_dev;
static D3DPRESENT_PARAMETERS ua_pp;
static HWND ua_hwnd;
static IDirect3DVertexShader9 *ua_vs;
static IDirect3DPixelShader9 *ua_rows, *ua_columns;
static IDirect3DTexture9 *ua_tex, *ua_mid;
static int ua_mid_w;
static int ua_uploaded;                 /* the texture holds the shadow */

static void ua_release(void *unknown) {
    if (unknown != NULL) IUnknown_Release((IUnknown *)unknown);
}

#define UA_RELEASE(x)        \
    do {                     \
        ua_release(x);       \
        (x) = NULL;          \
    } while (0)

static void ua_free_device(void) {
    UA_RELEASE(ua_mid);
    UA_RELEASE(ua_tex);
    UA_RELEASE(ua_columns);
    UA_RELEASE(ua_rows);
    UA_RELEASE(ua_vs);
    UA_RELEASE(ua_dev);
    UA_RELEASE(ua_d3d);
    ua_hwnd = NULL;
    ua_uploaded = 0;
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
    if (FAILED(IDirect3D9Ex_CreateDeviceEx(ua_d3d, D3DADAPTER_DEFAULT, D3DDEVTYPE_HAL, hwnd,
                                           D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_FPU_PRESERVE, &ua_pp, NULL,
                                           &ua_dev))) {
        return 0;
    }
    ua_hwnd = hwnd;
    dev = (IDirect3DDevice9 *)ua_dev;
    if (FAILED(IDirect3DDevice9_CreateVertexShader(dev, (const DWORD *)g_ua_vs_quad, &ua_vs)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_fit_rows, &ua_rows)) ||
        FAILED(IDirect3DDevice9_CreatePixelShader(dev, (const DWORD *)g_ua_fit_columns, &ua_columns)) ||
        FAILED(IDirect3DDevice9_CreateTexture(dev, UA_SW, UA_SH, 1, D3DUSAGE_DYNAMIC, D3DFMT_X8R8G8B8,
                                              D3DPOOL_DEFAULT, &ua_tex, NULL))) {
        return 0;
    }
    return 1;
}

static int ua_ready(HWND hwnd, int cw, int ch) {
    if (ua_dev != NULL && (ua_hwnd != hwnd || (int)ua_pp.BackBufferWidth != cw || (int)ua_pp.BackBufferHeight != ch)) {
        ua_free_device();
    }
    if (ua_dev == NULL && !ua_make_device(hwnd, cw, ch)) return 0;
    if (ua_mid == NULL || ua_mid_w != cw) {
        UA_RELEASE(ua_mid);
        ua_mid_w = cw;
        if (FAILED(IDirect3DDevice9_CreateTexture((IDirect3DDevice9 *)ua_dev, cw, UA_SH, 1, D3DUSAGE_RENDERTARGET,
                                                  D3DFMT_A16B16G16R16F, D3DPOOL_DEFAULT, &ua_mid, NULL))) {
            return 0;
        }
    }
    return 1;
}

static int ua_upload(void) {
    D3DLOCKED_RECT locked;
    int y;
    if (FAILED(IDirect3DTexture9_LockRect(ua_tex, 0, &locked, NULL, D3DLOCK_DISCARD))) return 0;
    for (y = 0; y < UA_SH; ++y) {
        memcpy((unsigned char *)locked.pBits + (size_t)y * locked.Pitch, ua_shadow + (size_t)y * UA_SW, UA_SW * 4);
    }
    IDirect3DTexture9_UnlockRect(ua_tex, 0);
    ua_uploaded = 1;
    ua_dirty = 0;
    return 1;
}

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

static void ua_pass(IDirect3DPixelShader9 *ps, IDirect3DTexture9 *from, IDirect3DSurface9 *to, const float c[8]) {
    static const float quad[4][4] = {{-1, 1, 0.5f, 1}, {1, 1, 0.5f, 1}, {-1, -1, 0.5f, 1}, {1, -1, 0.5f, 1}};
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    IDirect3DDevice9_SetRenderTarget(dev, 0, to);
    IDirect3DDevice9_SetPixelShader(dev, ps);
    IDirect3DDevice9_SetTexture(dev, 0, (IDirect3DBaseTexture9 *)from);
    IDirect3DDevice9_SetPixelShaderConstantF(dev, 0, c, 2);
    IDirect3DDevice9_DrawPrimitiveUP(dev, D3DPT_TRIANGLESTRIP, 2, quad, sizeof quad[0]);
}

/* Draws the shadow into the back buffer (cw x ch) at the picture's rectangle (px, py, pw, ph); 0 on failure. */
static int ua_render(int px, int py, int pw, int ph) {
    IDirect3DDevice9 *dev = (IDirect3DDevice9 *)ua_dev;
    IDirect3DSurface9 *back = NULL, *mid = NULL;
    float c[8];
    if (FAILED(IDirect3DDevice9_GetBackBuffer(dev, 0, 0, D3DBACKBUFFER_TYPE_MONO, &back))) return 0;
    if (FAILED(IDirect3DTexture9_GetSurfaceLevel(ua_mid, 0, &mid))) {
        IDirect3DSurface9_Release(back);
        return 0;
    }
    IDirect3DDevice9_BeginScene(dev);
    IDirect3DDevice9_SetVertexShader(dev, ua_vs);
    IDirect3DDevice9_SetFVF(dev, D3DFVF_XYZW);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ZENABLE, D3DZB_FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_ALPHABLENDENABLE, FALSE);
    IDirect3DDevice9_SetRenderState(dev, D3DRS_SRGBWRITEENABLE, FALSE);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_MINFILTER, D3DTEXF_POINT);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_MAGFILTER, D3DTEXF_POINT);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_MIPFILTER, D3DTEXF_NONE);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_ADDRESSU, D3DTADDRESS_CLAMP);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_ADDRESSV, D3DTADDRESS_CLAMP);
    IDirect3DDevice9_SetSamplerState(dev, 0, D3DSAMP_SRGBTEXTURE, FALSE);
    ua_axis(c, c + 4, px, pw, UA_SW);
    ua_pass(ua_rows, ua_tex, mid, c);
    ua_axis(c, c + 4, py, ph, UA_SH);
    c[7] = (float)ua_mid_w;   /* the rows picture's width */
    ua_pass(ua_columns, ua_mid, back, c);
    IDirect3DDevice9_EndScene(dev);
    IDirect3DSurface9_Release(mid);
    IDirect3DSurface9_Release(back);
    return 1;
}

/* Shows the shadow in the window (cw x ch client) at the picture's rectangle (`upload` 0: what was shown last, for
   a repaint between frames).  1 shown (or minimised); 0 our device failed: the caller calls ua_fail and lets the
   game show its picture. */
static int ua_show(HWND hwnd, int cw, int ch, int px, int py, int pw, int ph, int upload) {
    HRESULT hr;
    if (IsIconic(hwnd)) return 1;
    if (pw <= 0 || ph <= 0 || !ua_ready(hwnd, cw, ch)) return 0;
    if (((upload && ua_dirty) || !ua_uploaded) && !ua_upload()) return 0;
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
    if (!ua_beside(self, ua_dir, L"Upscaled Art\\")) return 0;
    return GetFileAttributesW(ua_dir) != INVALID_FILE_ATTRIBUTES;
}

#endif
