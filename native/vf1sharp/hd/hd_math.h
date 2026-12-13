/* hd_math.h -- the HD shadow renderer's arithmetic (Virtual Villagers' own; A New Home first): the game's drawing
   rules as pure C, so the renderer records exactly what the game draws and the unit harness can check every rule.

   Each rule below is the game's own, read from A New Home's code (IDA on a copy; the Phase 1 audit, section B):
     * hd_ex_scaled         the Ex blitter 0x403D70 at scale != 1: size, centering, clipping to the screen;
     * hd_box_end           its box-average spans (scaling down) and nearest pixel (scaling up);
     * hd_upper_blit_clip   SDL 2.0.3's SDL_UpperBlit clipping (the plain blit, the text's glyphs, the fast paths);
     * hd_rect_clip         the rectangle fill 0x403240's clip test (in place);
     * hd_line_*            the line 0x403460: straight lines become rectangles, diagonal ones a Bresenham walk;
     * hd_game_clip         the pre-clip 0x407E30 (the tinted blitter's first step);
     * hd_ramp_points       The Secret City's fading line 0x403D20 (the rain): the line's walk, an alpha a pixel;
     * hd_raw_copy_stride   The Secret City's raw copy 0x403610 (the Flash intro's frame): when it draws;
     * hd_ref_*             the game's per-pixel blend formulas (the CPU reference), and hd_gpu_* the GPU's
                            blend as Direct3D 9 does it, so the tests can bound the difference ("within rounding");
     * hd_src_texels        a logical source rectangle in an HD texture of scale K (1, 2 or 4): the same logical
                            rectangle, K times the texels.  Logical sizes never change with K.

   No Windows, no Direct3D, no allocation: included by hd_render.h and by hd_unit_harness.c. */
#ifndef VVFP_HD_MATH_H
#define VVFP_HD_MATH_H

typedef struct {
    int x, y, w, h;
} hd_rect;

/* ftol of a double, as the game's x87 code truncates toward zero. */
static int hd_trunc(double v) {
    return (int)v;
}

/* C's a / b (toward zero), as the game's idiv. */
static int hd_cdiv(int a, int b) {
    return a / b;
}

/* ---- the Ex blitter at scale != 1 (0x403D70, 0x404128-0x4045B3) -------------------------------------------------- */

typedef struct {
    hd_rect dst;        /* the screen pixels written (already clipped to the screen) */
    hd_rect src;        /* the source pixels they are made from (moved and shortened by the clip) */
} hd_ex_geom;

/* The drawn size: trunc(w * scale) by trunc(h * scale), the scale a 32-bit float widened to double. */
static void hd_ex_size(int w, int h, float scale, int *dw, int *dh) {
    *dw = hd_trunc((double)w * (double)scale);
    *dh = hd_trunc((double)h * (double)scale);
}

/* The Ex blitter's scaled path: src (sx1, sy1)-(sx2, sy2) drawn at (x, y), `scale`, `centered` (its own centering:
   x moves by -(dw - w) / 2 in C's division), clipped to the screen's screen_w x screen_h (not the clip rectangle),
   the source shortened by trunc(clipped / scale) on each clipped side.  0: nothing is drawn. */
static int hd_ex_scaled(int x, int y, int sx1, int sy1, int sx2, int sy2, float scale, int centered, int screen_w,
                        int screen_h, hd_ex_geom *g) {
    int w = sx2 - sx1, h = sy2 - sy1, dw, dh, l, r, t, b, sw = w, sh = h, sx = sx1, sy = sy1;
    hd_ex_size(w, h, scale, &dw, &dh);
    if (dw == 0 || dh == 0) {
        return 0;
    }
    if (centered) {
        x = x - hd_cdiv(dw - w, 2);
        y = y - hd_cdiv(dh - h, 2);
    }
    if (x >= screen_w || y >= screen_h || dw + x <= 0 || y + dh <= 0) {
        return 0;
    }
    l = x >= 0 ? 0 : -x;
    r = dw + x <= screen_w ? 0 : x + dw - screen_w;
    t = y >= 0 ? 0 : -y;
    b = y + dh <= screen_h ? 0 : y + dh - screen_h;
    if (l != 0) {
        x = 0;
        dw -= l;
        sx += hd_trunc((double)l / (double)scale);
        sw = w - hd_trunc((double)l / (double)scale);
    }
    if (t != 0) {
        y = 0;
        dh -= t;
        sy += hd_trunc((double)t / (double)scale);
        sh = h - hd_trunc((double)t / (double)scale);
    }
    if (r != 0) {
        dw = screen_w - x;
        sw -= hd_trunc((double)r / (double)scale);
    }
    if (b != 0) {
        dh = screen_h - y;
        sh -= hd_trunc((double)b / (double)scale);
    }
    if (dw <= 0 || dh <= 0 || sw <= 0 || sh <= 0) {
        return 0;
    }
    g->dst.x = x;
    g->dst.y = y;
    g->dst.w = dw;
    g->dst.h = dh;
    g->src.x = sx;
    g->src.y = sy;
    g->src.w = sw;
    g->src.h = sh;
    return 1;
}

/* The box-average spans when scaling down, along one axis: the i-th of n output pixels averages source pixels
   [start, end] (inclusive) of the `size` pixels starting at `first`.  The game walks a double position from half a
   step before `first`, adding size / n each pixel: end = min(trunc(position) + 1, first + size - 1), and each box
   starts after the one before.  A box with start > end is not drawn. */
static void hd_box_spans(int first, int size, int n, int *starts, int *ends) {
    double step = (double)size / (double)n, pos = (double)first - 0.5 * step;
    int last = first + size - 1, prev = first - 1, i;
    for (i = 0; i < n; ++i) {
        int end;
        pos += step;
        end = hd_trunc(pos) + 1;
        if (end > last) end = last;
        starts[i] = prev + 1;
        ends[i] = end;
        prev = end;
    }
}

/* The same span's end in closed form (what the GPU's pixel shader computes for output pixel i, in 32-bit floats):
   min(floor(first - step / 2 + (i + 1) * step) + 1, first + size - 1). */
static int hd_box_end(int first, int size, int n, int i) {
    float step = (float)size / (float)n;
    float pos = (float)first - 0.5f * step + (float)(i + 1) * step;
    int end = (int)pos + 1, last = first + size - 1;
    return end > last ? last : end;
}

/* Scaling up: output pixel i shows source pixel first + min(size - 1, trunc(i * size / n)). */
static int hd_nearest(int first, int size, int n, int i) {
    int s = hd_trunc((double)i * (double)size / (double)n);
    return first + (s < size - 1 ? s : size - 1);
}

/* One axis of a scaled draw as the span table holds it (ps_box): out[2 * i] the first and out[2 * i + 1] the last
   source pixel (inclusive, logical) of output pixel i; down: the game's boxes, up: the nearest pixel (first == last).
   A box with first > last is not drawn.  n <= cap. */
static void hd_span_row(int first, int size, int n, float *out, int *scratch_starts, int *scratch_ends) {
    int i;
    if (size > n) {
        hd_box_spans(first, size, n, scratch_starts, scratch_ends);
        for (i = 0; i < n; ++i) {
            out[2 * i] = (float)scratch_starts[i];
            out[2 * i + 1] = (float)scratch_ends[i];
        }
    } else {
        for (i = 0; i < n; ++i) out[2 * i] = out[2 * i + 1] = (float)hd_nearest(first, size, n, i);
    }
}

/* The span table's bookkeeping: each scaled draw a pair of rows (columns, then rows), keyed by its rectangles
   (src x, src w, dst w, src y, src h, dst h).  The frame's rows have no limit (the renderer grows them); the GPU
   table is a window of `window` rows the replay moves when a draw's pair lies outside it, so no scaled draw is ever
   left out however many a frame makes. */

/* An earlier pair with the same key among the last `look` of `npairs`: its index, else -1. */
static int hd_span_find(const int (*keys)[6], int npairs, int look, const int key[6]) {
    int i, from = npairs > look ? npairs - look : 0, k;
    for (i = npairs - 1; i >= from; --i) {
        for (k = 0; k < 6 && keys[i][k] == key[k]; ++k) {
        }
        if (k == 6) return i;
    }
    return -1;
}

/* The first row of the GPU window that holds rows `row` and `row` + 1: `base` when it already does (base < 0: no
   window yet), else `row` (the window then starts at that pair). */
static int hd_span_window_base(int row, int base, int window) {
    return base >= 0 && row >= base && row + 1 < base + window ? base : row;
}

/* ---- SDL 2.0.3's SDL_UpperBlit clipping -------------------------------------------------------------------------- */

/* src_rect NULL: the whole source.  dst_x, dst_y: the destination's top-left (0, 0 when NULL).  clip: the
   destination's clip_rect.  Returns 1 with the final source and destination rectangles (same size), else 0. */
static int hd_upper_blit_clip(int src_w, int src_h, const hd_rect *src_rect, int dst_x, int dst_y, const hd_rect *clip,
                              hd_rect *src_out, hd_rect *dst_out) {
    int srcx, srcy, w, h, dx, dy;
    if (src_rect != NULL) {
        int maxw, maxh;
        srcx = src_rect->x;
        w = src_rect->w;
        if (srcx < 0) {
            w += srcx;
            dst_x -= srcx;
            srcx = 0;
        }
        maxw = src_w - srcx;
        if (maxw < w) w = maxw;
        srcy = src_rect->y;
        h = src_rect->h;
        if (srcy < 0) {
            h += srcy;
            dst_y -= srcy;
            srcy = 0;
        }
        maxh = src_h - srcy;
        if (maxh < h) h = maxh;
    } else {
        srcx = srcy = 0;
        w = src_w;
        h = src_h;
    }
    dx = clip->x - dst_x;
    if (dx > 0) {
        w -= dx;
        dst_x += dx;
        srcx += dx;
    }
    dx = dst_x + w - clip->x - clip->w;
    if (dx > 0) w -= dx;
    dy = clip->y - dst_y;
    if (dy > 0) {
        h -= dy;
        dst_y += dy;
        srcy += dy;
    }
    dy = dst_y + h - clip->y - clip->h;
    if (dy > 0) h -= dy;
    if (w <= 0 || h <= 0) return 0;
    src_out->x = srcx;
    src_out->y = srcy;
    src_out->w = w;
    src_out->h = h;
    dst_out->x = dst_x;
    dst_out->y = dst_y;
    dst_out->w = w;
    dst_out->h = h;
    return 1;
}

/* ---- the game's clip rectangle (gfx+0x60: x1, y1, x2, y2; right and bottom exclusive) ---------------------------- */

typedef struct {
    int x1, y1, x2, y2;
} hd_clip;

/* The rectangle fill 0x403240: r = (x1, y1, x2, y2), rejected when wholly outside (x1 > cx2, x2 < cx1, y1 > cy2 or
   y2 < cy1), else clipped in place.  Returns 0 when rejected (nothing drawn, r unchanged). */
static int hd_rect_clip(int r[4], const hd_clip *c) {
    if (r[0] > c->x2 || r[2] < c->x1 || r[1] > c->y2 || r[3] < c->y1) return 0;
    if (r[0] < c->x1) r[0] = c->x1;
    if (r[2] > c->x2) r[2] = c->x2;
    if (r[1] < c->y1) r[1] = c->y1;
    if (r[3] > c->y2) r[3] = c->y2;
    return 1;
}

/* The pre-clip 0x407E30: the source rectangle s (x1, y1, x2, y2) drawn at (*x, *y), moved and shortened to the clip
   rectangle.  0: wholly outside. */
static int hd_game_clip(int s[4], int *x, int *y, const hd_clip *c) {
    int right, bottom;
    if (*x >= c->x2 || *y >= c->y2) return 0;
    right = s[2] + *x - s[0];
    bottom = *y + s[3] - s[1];
    if (right < c->x1 || bottom < c->y1) return 0;
    if (*x < c->x1) {
        s[0] += c->x1 - *x;
        *x = c->x1;
    }
    if (right > c->x2) s[2] += c->x2 - right;
    if (*y < c->y1) {
        s[1] += c->y1 - *y;
        *y = c->y1;
    }
    if (bottom > c->y2) s[3] += c->y2 - bottom;
    return 1;
}

/* The line 0x403460.  Straight (x1 == x2 or y1 == y2): a one-pixel-wide rectangle, end inclusive, that the line hands
   to the rectangle fill (recorded there).  1 when the line is diagonal (hd_line_points draws it). */
static int hd_line_is_diagonal(int x1, int y1, int x2, int y2) {
    return x1 != x2 && y1 != y2;
}

/* A diagonal line is drawn only when both ends lie inside the clip rectangle (inclusive of x2 / y2: the game's own
   test), as the game's Bresenham walk, the first pixel included.  Calls put(x, y) for each pixel in the game's order;
   returns the number of pixels (0 when not drawn). */
typedef void (*hd_put_fn)(void *ctx, int x, int y);
static int hd_line_points(int x1, int y1, int x2, int y2, const hd_clip *c, hd_put_fn put, void *ctx) {
    int dx2, dy2, sx, sy, err, x = x1, y = y1, n = 1;
    if (!(x1 >= c->x1 && x1 <= c->x2 && y1 >= c->y1 && y1 <= c->y2 && x2 >= c->x1 && x2 <= c->x2 && y2 >= c->y1 &&
          y2 <= c->y2)) {
        return 0;
    }
    dy2 = 2 * (y2 - y1 < 0 ? y1 - y2 : y2 - y1);
    sy = y2 - y1 < 0 ? -1 : 1;
    dx2 = 2 * (x2 - x1 < 0 ? x1 - x2 : x2 - x1);
    sx = x2 - x1 < 0 ? -1 : 1;
    put(ctx, x, y);
    if (dx2 <= dy2) {   /* steep: one row at a time */
        err = dx2 - (dy2 >> 1);
        while (y != y2) {
            if (err >= 0) {
                x += sx;
                err -= dy2;
            }
            y += sy;
            err += dx2;
            put(ctx, x, y);
            ++n;
        }
    } else {            /* shallow: one column at a time */
        err = dy2 - (dx2 >> 1);
        for (;;) {
            if (err >= 0) {
                y += sy;
                err -= dx2;
            }
            err += dy2;
            x += sx;
            put(ctx, x, y);
            ++n;
            if (x == x2) break;
        }
    }
    return n;
}

/* The Secret City's fading line 0x403D20 (the rain): drawn only when both ends lie inside the clip rectangle (the
   line's own test), the same Bresenham walk as hd_line_points (straight lines too: it hands nothing to the rectangle
   fill), each pixel blended with its own alpha.  The alpha: a0 = ftol(from * 255 + 0.5), a1 likewise of to; in 8.8
   fixed point from a0 by (|a1 - a0| << 8) / (twice the longer side), down when from > to; the pixel's alpha the
   whole part (an arithmetic shift).  Calls put(x, y, alpha) for each pixel in the game's order; returns the number of
   pixels (0 when not drawn).  A line of one point is its one pixel at the start's alpha: the stock game divides by
   zero there and stops, and Fix Vanilla Bugs draws it so (tests/test_no_divide_by_zero_crashes.py). */
typedef void (*hd_put_alpha_fn)(void *ctx, int x, int y, int alpha);
static int hd_ramp_points(int x1, int y1, int x2, int y2, float from, float to, const hd_clip *c,
                          hd_put_alpha_fn put, void *ctx) {
    int dx2, dy2, sx, sy, err, x = x1, y = y1, n = 1, a0, a1, step, acc;
    if (!(x1 >= c->x1 && x1 <= c->x2 && y1 >= c->y1 && y1 <= c->y2 && x2 >= c->x1 && x2 <= c->x2 && y2 >= c->y1 &&
          y2 <= c->y2)) {
        return 0;
    }
    dy2 = 2 * (y2 - y1 < 0 ? y1 - y2 : y2 - y1);
    sy = y2 - y1 < 0 ? -1 : 1;
    dx2 = 2 * (x2 - x1 < 0 ? x1 - x2 : x2 - x1);
    sx = x2 - x1 < 0 ? -1 : 1;
    a0 = hd_trunc((double)from * 255.0 + 0.5);
    a1 = hd_trunc((double)to * 255.0 + 0.5);
    step = (a1 > a0 ? a1 - a0 : a0 - a1) << 8;
    if (dx2 != 0 || dy2 != 0) step = hd_cdiv(step, dx2 > dy2 ? dx2 : dy2);
    if ((double)from > (double)to) step = -step;   /* fcomp; test ah, 41h: not when below, equal or unordered */
    acc = a0 << 8;
    put(ctx, x, y, a0);
    if (dx2 <= dy2) {   /* steep: one row at a time */
        err = dx2 - (dy2 >> 1);
        while (y != y2) {
            if (err >= 0) {
                x += sx;
                err -= dy2;
            }
            y += sy;
            err += dx2;
            acc += step;
            put(ctx, x, y, acc >> 8);
            ++n;
        }
    } else {            /* shallow: one column at a time */
        err = dy2 - (dx2 >> 1);
        while (x != x2) {
            if (err >= 0) {
                y += sy;
                err -= dx2;
            }
            err += dy2;
            x += sx;
            acc += step;
            put(ctx, x, y, acc >> 8);
            ++n;
        }
    }
    return n;
}

/* The Secret City's raw copy 0x403610 (the Flash intro's frame): drawn only when skip is 0 and the whole rectangle
   x..x+w-1, y..y+h-1 lies inside the clip rectangle; then w x h pixels are copied as they are (opaque), a source row
   every `pitch_bytes / 4` pixels (C's division), or every w when pitch_bytes is 0.  Returns that row stride, or 0 when
   nothing is drawn. */
static int hd_raw_copy_stride(int x, int y, int w, int h, int skip, int pitch_bytes, const hd_clip *c) {
    if (skip != 0 || x < c->x1 || x > c->x2 || y < c->y1 || y > c->y2) return 0;
    if (x + w - 1 < c->x1 || x + w - 1 > c->x2 || y + h - 1 < c->y1 || y + h - 1 > c->y2) return 0;
    if (w <= 0 || h <= 0) return 0;
    return pitch_bytes != 0 ? hd_cdiv(pitch_bytes, 4) : w;
}

/* ---- colors and alpha ------------------------------------------------------------------------------------------ */

/* The fills' and lines' color byte: ftol(f * 255.0) (truncated, no + 0.5). */
static int hd_color_byte(float f) {
    int v = hd_trunc((double)f * 255.0);
    return v < 0 ? 0 : (v > 255 ? 255 : v);
}

/* The blends' alpha byte: ftol(f * 255.0 + 0.5). */
static int hd_alpha_byte(float f) {
    int v = hd_trunc((double)f * 255.0 + 0.5);
    return v < 0 ? 0 : (v > 255 ? 255 : v);
}

/* The tinted blitter's surface alpha: ftol(alpha * 255.0), truncated (no + 0.5: its own rule). */
static int hd_tint_alpha_byte(float f) {
    int v = hd_trunc((double)f * 255.0);
    return v < 0 ? 0 : (v > 255 ? 255 : v);
}

/* The CPU reference: one channel of one pixel as the game blends it. */

/* The Ex blitter (any scale): A' = (af * a + 127) >> 8; dst = (A' * s + (255 - A') * d + 127) >> 8. */
static int hd_ref_ex(int s, int a, int d, int af) {
    int ap = (af * a + 127) >> 8;
    return ((ap * s + (255 - ap) * d + 127) & 0xFFFF) >> 8;
}

/* The rectangle fill and the line, blended: dst = (A * c >> 8) + ((255 - A) * d >> 8), each term truncated. */
static int hd_ref_rect(int c, int d, int A) {
    return ((A * c) >> 8) + (((255 - A) * d) >> 8);
}

/* The tinted blitter (per pixel): c = (tA * t >> 8) + ((255 - tA) * s >> 8); a = sa, times ta / 255 when ta != 255
   (ta = hd_tint_alpha_byte(alpha)); dst = ((255 - a) * d >> 8) + (a * c >> 8). */
static int hd_ref_tint(int s, int sa, int t, int tA, int ta, int d) {
    int c = ((tA * t) >> 8) + (((255 - tA) * s) >> 8);
    int a = ta != 255 ? ta * sa / 255 : sa;
    return (((255 - a) * d) >> 8) + ((a * c) >> 8);
}

/* The colored font copy 0x402510: pixel AND MapRGBA(r, g, b, 255).  The fonts are white, so the copy is the color
   with the glyph's own alpha: what the GPU draws as the white glyph times the color (hd_gpu_modulate). */
static unsigned int hd_ref_font_variant(unsigned int argb, int r, int g, int b) {
    return argb & (0xFF000000u | ((unsigned int)r << 16) | ((unsigned int)g << 8) | (unsigned int)b);
}

/* The GPU's side, as Direct3D 9 computes it in unorm8 render targets: a value v / 255 times a factor f / 255,
   rounded to nearest. */
static int hd_gpu_round(double v) {
    int r = (int)(v + 0.5);
    return r < 0 ? 0 : (r > 255 ? 255 : r);
}

/* SRCALPHA / INVSRCALPHA blending of s over d with alpha a (all 0..255). */
static int hd_gpu_blend(int s, int a, int d) {
    return hd_gpu_round(((double)s * a + (double)d * (255 - a)) / 255.0);
}

/* The Ex blitter on the GPU as drawn (ps_ex, ps_box; ONE / INVSRCALPHA): the shader's color max(A' * s - 0.5, 0) /
   65280 and alpha (A' + 1) / 256 + 2^-17 (A' the game's), blended in float as the hardware blends a unorm8 target and
   rounded to nearest: the game's (A' * s + (255 - A') * d + 127) >> 8 exactly (hd_unit_harness.c checks every value). */
static int hd_gpu_ex(int s, int a, int d, int af) {
    int ap = (af * a + 127) >> 8;
    float c = (float)(ap * s) - 0.5f, al = (float)(ap + 1) / 256.0f + 1.0f / 131072.0f;
    if (c < 0.0f) c = 0.0f;
    return hd_gpu_round((double)((c / 65280.0f + (float)d / 255.0f * (1.0f - al)) * 255.0f));
}

/* The shader's alpha for the Ex blitter: the texture's alpha times the draw's (the vertex color), rounded. */
static int hd_gpu_alpha(int a, int af) {
    return hd_gpu_round((double)a * af / 255.0);
}

/* The shader's modulation (font color): texel times the vertex color. */
static int hd_gpu_modulate(int texel, int c) {
    return hd_gpu_round((double)texel * c / 255.0);
}

/* The shader's tint: lerp(s, t, tA / 255). */
static int hd_gpu_tint(int s, int t, int tA) {
    return hd_gpu_round(s + ((double)t - s) * tA / 255.0);
}

/* The game's truncating blends on the GPU: the source term computed exactly as the game does (premultiplied, in the
   vertex color or the shader), the destination's by the blender (ONE / INVSRCALPHA): pre + d * (255 - A) / 255. */
static int hd_gpu_trunc_blend(int pre, int A, int d) {
    return hd_gpu_round((double)pre + (double)d * (255 - A) / 255.0);
}

/* The blended rectangle and line on the GPU: rgb (A * c) >> 8 premultiplied on the CPU. */
static int hd_gpu_rect(int c, int d, int A) {
    return hd_gpu_trunc_blend((A * c) >> 8, A, d);
}

/* ps_tint: the game's c and a exactly, then out = (a * c) >> 8 over d. */
static int hd_gpu_tint_px(int s, int sa, int t, int tA, int ta, int d) {
    int c = ((tA * t) >> 8) + (((255 - tA) * s) >> 8);
    int a = ta != 255 ? ta * sa / 255 : sa;
    return hd_gpu_trunc_blend((a * c) >> 8, a, d);
}

/* ---- HD textures: logical rectangles in K-times texels ------------------------------------------------------------- */

/* A logical source rectangle of a picture whose texture holds K texels per logical pixel (K = 1, 2, 4): the same
   rectangle in texels, and its texture coordinates (texel edges; the sampler is clamped to these, so neighbouring
   sheet cells never bleed in).  tex_w / tex_h: the texture's size (K x the logical size, or more when padded). */
typedef struct {
    int tx, ty, tw, th;          /* texels */
    float u0, v0, u1, v1;        /* the rectangle's edges */
    float cu0, cv0, cu1, cv1;    /* the clamp: half a texel inside the edges */
} hd_texels;

static void hd_src_texels(const hd_rect *src, int k, int tex_w, int tex_h, hd_texels *t) {
    t->tx = src->x * k;
    t->ty = src->y * k;
    t->tw = src->w * k;
    t->th = src->h * k;
    t->u0 = (float)t->tx / (float)tex_w;
    t->v0 = (float)t->ty / (float)tex_h;
    t->u1 = (float)(t->tx + t->tw) / (float)tex_w;
    t->v1 = (float)(t->ty + t->th) / (float)tex_h;
    t->cu0 = ((float)t->tx + 0.5f) / (float)tex_w;
    t->cv0 = ((float)t->ty + 0.5f) / (float)tex_h;
    t->cu1 = ((float)(t->tx + t->tw) - 0.5f) / (float)tex_w;
    t->cv1 = ((float)(t->ty + t->th) - 0.5f) / (float)tex_h;
}

/* A logical destination rectangle in a render target of K_screen pixels per logical pixel. */
static void hd_dst_pixels(const hd_rect *dst, int k, hd_rect *out) {
    out->x = dst->x * k;
    out->y = dst->y * k;
    out->w = dst->w * k;
    out->h = dst->h * k;
}

/* ---- HD textures bigger than the graphics card takes: tiles ------------------------------------------------------- */

/* A picture wider or taller than a tile (the card's largest texture, at most HD_TILE_CAP) is cut into a grid of tiles,
   each its own texture.  The cuts never go through a box -- a sheet cell with its gutter, or a glyph with its gutter
   -- so every piece the game draws lies inside one tile, and its filtering reads only its own gutter (no seams). */
#define HD_TILE_CAP 8192
#define HD_TILES_MAX 64            /* tiles a side */

/* The cuts of one axis [0, total) into tiles of at most `maxt` texels: box i covers [lo[i], hi[i]); a cut c is made
   only where no box has lo < c < hi, as far along as it can go.  cuts[0] = 0 ... cuts[n] = total (cuts holds cap + 1).
   Returns n, the tiles; 0 when it cannot be done (a box longer than a tile, or more than `cap` tiles). */
static int hd_tile_cuts(int total, int maxt, const int *lo, const int *hi, int nbox, int *cuts, int cap) {
    int n = 0, start = 0;
    if (total <= 0 || maxt <= 0) return 0;
    cuts[0] = 0;
    while (start < total) {
        int c = total - start > maxt ? start + maxt : total, moved = 1, i;
        while (moved && c > start) {
            moved = 0;
            for (i = 0; i < nbox; ++i) {
                if (lo[i] < c && c < hi[i]) {
                    c = lo[i];
                    moved = 1;
                }
            }
        }
        if (c <= start || n >= cap) return 0;
        cuts[++n] = c;
        start = c;
    }
    return n;
}

/* The tile of an axis holding texel v: the last i with cuts[i] <= v (n tiles). */
static int hd_tile_of(const int *cuts, int n, int v) {
    int lo = 0, hi = n - 1;
    while (lo < hi) {
        int mid = (lo + hi + 1) / 2;
        if (cuts[mid] <= v) lo = mid;
        else hi = mid - 1;
    }
    return lo;
}

/* ---- the filter on the HD picture (hd_show) ------------------------------------------------------------------------ */

/* Pixel-Sharp shown at least the target's size (w x h of the target's sw x sh): the kit's pixel_sharp alone, one
   pass.  Otherwise the AI 4K fit (fit_rows, fit_columns), which does not alias when the picture is smaller. */
static int hd_fit_single_pass(int pixel_sharp, int w, int h, int sw, int sh) {
    return pixel_sharp && w >= sw && h >= sh;
}

/* fit_columns' strength.x: lerp(pixel_sharp, AI 4K fit, it).  Strength 0: Pixel-Sharp alone (no filter); 100, and
   Pixel-Sharp's own fit below the target's size: the fit alone; between, Strength / 100. */
static float hd_fit_strength(int pixel_sharp, int strength) {
    return pixel_sharp || strength >= 100 ? 1.0f : (strength <= 0 ? 0.0f : (float)strength / 100.0f);
}

#endif /* VVFP_HD_MATH_H */
