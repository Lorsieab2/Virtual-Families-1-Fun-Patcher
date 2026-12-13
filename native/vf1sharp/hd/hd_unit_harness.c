/* hd_unit_harness.c -- unit checks of the HD shadow renderer's pure parts (hd_math.h, hd_registry.h); run by
   tests/test_hd_renderer.py.  Prints "PASS <name>" or "FAIL <name>: why" per check, the largest GPU-versus-game
   differences as "MAX <name> <value>", and exits 1 when anything failed.  With an installed art folder as its argument
   it checks that folder's tile files instead (index_checks). */

#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hd_math.h"
#include "hd_registry.h"
#include "hd_index.h"

static int failures;

static void check(int ok, const char *name, const char *why) {
    if (ok) {
        printf("PASS %s\n", name);
    } else {
        printf("FAIL %s: %s\n", name, why);
        ++failures;
    }
}

/* ---- the registry ---------------------------------------------------------------------------------------------- */

static int released;
static void fake_release(hd_surf *s) {
    ++released;
    s->tex = NULL;
}

static void give_tex(hd_registry *r, hd_surf *s, unsigned int bytes) {
    s->tex = (void *)0x1;
    hd_reg_has_tex(r, s, bytes);
}

static void registry_checks(void) {
    hd_registry r;
    hd_surf *a, *b, *c, *v, *again;
    char surfaces[16];
    unsigned int gen;
    released = 0;
    hd_reg_init(&r, fake_release);

    a = hd_reg_add(&r, &surfaces[0], HD_KIND_STATIC, 10, 20);
    b = hd_reg_add(&r, &surfaces[1], HD_KIND_TEMP, 3, 4);
    check(a != NULL && b != NULL && hd_reg_find(&r, &surfaces[0]) == a && hd_reg_find(&r, &surfaces[1]) == b &&
              hd_reg_find(&r, &surfaces[2]) == NULL && r.live == 2,
          "registry_add_find", "records not found by their surface");

    /* pointer reuse: the same address registered again is a new record; the old one's texture goes */
    give_tex(&r, a, 800);
    gen = a->generation;
    again = hd_reg_add(&r, &surfaces[0], HD_KIND_STATIC, 5, 5);
    check(again != NULL && again->generation != gen && hd_reg_find(&r, &surfaces[0]) == again && r.live == 2 &&
              released == 1 && r.tex_bytes == 0 && r.with_tex == 0,
          "registry_pointer_reuse", "a reused address kept the old record or its texture");

    /* a record a command of this frame uses survives its free until the frame is drawn */
    released = 0;
    give_tex(&r, b, 48);
    hd_reg_touch(&r, b);
    hd_reg_free(&r, &surfaces[1]);
    check(hd_reg_find(&r, &surfaces[1]) == NULL && r.dead == b && b->dead && released == 0 && r.tex_bytes == 48,
          "registry_pinned_free_deferred", "a pinned record was released during its frame");
    hd_reg_end_frame(&r);
    check(r.dead == NULL && released == 1 && r.tex_bytes == 0 && r.frame == 2, "registry_pinned_free_after_frame",
          "the deferred record was not released after the frame");

    /* an unpinned free goes at once */
    released = 0;
    c = hd_reg_add(&r, &surfaces[3], HD_KIND_TEMP, 2, 2);
    give_tex(&r, c, 16);
    hd_reg_free(&r, &surfaces[3]);
    check(released == 1 && r.dead == NULL && r.tex_bytes == 0, "registry_free_now", "an unpinned free was deferred");

    /* a font variant loses its parent when the font goes */
    a = hd_reg_add(&r, &surfaces[4], HD_KIND_STATIC, 64, 64);
    v = hd_reg_add(&r, &surfaces[5], HD_KIND_FONT_VARIANT, 64, 64);
    v->parent = a;
    hd_reg_free(&r, &surfaces[4]);
    check(v->parent == NULL, "registry_variant_parent_cleared", "a variant kept a freed parent");

    /* the LRU budget: least recently used first, never a pinned one, never the screen or an offscreen target */
    hd_reg_clear(&r);
    hd_reg_init(&r, fake_release);
    released = 0;
    {
        hd_surf *s[6];
        int i, kinds[6] = {HD_KIND_STATIC, HD_KIND_SCREEN, HD_KIND_STATIC, HD_KIND_OFFSCREEN, HD_KIND_STATIC,
                           HD_KIND_STATIC};
        for (i = 0; i < 6; ++i) {
            s[i] = hd_reg_add(&r, &surfaces[6 + i], kinds[i], 10, 10);
            give_tex(&r, s[i], 100);
        }
        hd_reg_end_frame(&r);          /* frame 2: nothing pinned */
        hd_reg_touch(&r, s[0]);        /* s[0] most recent and pinned */
        hd_reg_touch(&r, s[2]);
        hd_reg_touch(&r, s[0]);
        /* LRU order now (most recent first): s0, s2, s5, s4, s3, s2.. -> s[5], s[4] the least recently used statics */
        hd_reg_evict(&r, 400);
        check(s[5]->tex == NULL && s[4]->tex == NULL && s[0]->tex != NULL && s[2]->tex != NULL && s[1]->tex != NULL &&
                  s[3]->tex != NULL && r.tex_bytes == 400,
              "registry_lru_evict", "eviction took the wrong textures");
        hd_reg_evict(&r, 0);
        check(s[0]->tex != NULL && s[2]->tex != NULL && s[1]->tex != NULL && s[3]->tex != NULL,
              "registry_evict_never_pinned_or_targets", "a pinned texture, the screen or an offscreen target went");
    }
    hd_reg_clear(&r);
    check(r.live == 0 && r.with_tex == 0 && r.tex_bytes == 0 && r.lru_head == NULL, "registry_clear",
          "records left after clear");
}

/* ---- textures and rectangles ----------------------------------------------------------------------------------- */

static void texel_checks(void) {
    static const int ks[3] = {1, 2, 4};
    hd_rect src = {3, 5, 10, 7}, dst = {100, 50, 20, 30}, out;
    int i, ok = 1;
    for (i = 0; i < 3; ++i) {
        int k = ks[i];
        hd_texels t;
        hd_src_texels(&src, k, 64 * k, 32 * k, &t);
        /* the texels are the logical rectangle times K; the UVs are the same at every K */
        ok &= t.tx == 3 * k && t.ty == 5 * k && t.tw == 10 * k && t.th == 7 * k;
        ok &= t.u0 == 3.0f / 64.0f && t.v0 == 5.0f / 32.0f && t.u1 == 13.0f / 64.0f && t.v1 == 12.0f / 32.0f;
        /* the clamp sits half a texel inside the edges */
        ok &= t.cu0 > t.u0 && t.cu0 < t.u0 + 1.0f / (64.0f * k) && t.cu1 < t.u1 && t.cu1 > t.u1 - 1.0f / (64.0f * k);
        hd_dst_pixels(&dst, k, &out);
        ok &= out.x == 100 * k && out.y == 50 * k && out.w == 20 * k && out.h == 30 * k;
    }
    check(ok, "texels_k_1_2_4", "source texels or UVs wrong at some K");
}

/* ---- the game's blends versus the GPU's ------------------------------------------------------------------------ */

static void blend_checks(void) {
    int s, d, a, af, t, tA, ta, worst, c, r, g, b;
    /* the Ex blitter: A' = (af * a + 127) >> 8, then (A' * s + (255 - A') * d + 127) >> 8; the GPU (ps_ex, ps_box)
       the same exactly: every source, alpha and destination value at a spread of draw alphas */
    worst = 0;
    {
        static const int afs[] = {0, 1, 13, 26, 64, 127, 128, 191, 229, 254, 255};
        int i;
        for (i = 0; i < (int)(sizeof afs / sizeof afs[0]); ++i) {
            af = afs[i];
            for (a = 0; a <= 255; ++a) {
                for (s = 0; s <= 255; ++s) {
                    for (d = 0; d <= 255; ++d) {
                        int e = hd_ref_ex(s, a, d, af) - hd_gpu_ex(s, a, d, af);
                        if (e < 0) e = -e;
                        if (e > worst) worst = e;
                    }
                }
            }
        }
        for (af = 0; af <= 255; ++af) {   /* every draw alpha, every alpha, a spread of colors */
            for (a = 0; a <= 255; ++a) {
                for (s = 0; s <= 255; s += 15) {
                    for (d = 0; d <= 255; d += 3) {
                        int e = hd_ref_ex(s, a, d, af) - hd_gpu_ex(s, a, d, af);
                        if (e < 0) e = -e;
                        if (e > worst) worst = e;
                    }
                }
            }
        }
    }
    printf("MAX ex %d\n", worst);
    check(worst == 0, "blend_ex_exact", "the Ex blend on the GPU differs from the game's");

    /* layers: the same light sprite (white, alpha 0..255 across it) drawn eight times over a field at alpha 0.6.  The
       game's shift makes each layer about 1/256 darker; an exact blend on the GPU (alpha a * af / 255, SRCALPHA) gains
       on it layer by layer: the New Believers light-beam difference.  ps_ex stays the game's. */
    {
        int drift = 0, exact = 0, x, n;
        af = hd_alpha_byte(0.6f);
        for (d = 0; d <= 255; d += 5) {
            for (x = 0; x <= 255; x += 5) {
                int game = d, old = d, now = d;
                for (n = 0; n < 8; ++n) {
                    game = hd_ref_ex(255, x, game, af);
                    old = hd_gpu_blend(255, hd_gpu_alpha(x, af), old);
                    now = hd_gpu_ex(255, x, now, af);
                }
                if (old - game > drift) drift = old - game;
                if (now != game) ++exact;
            }
        }
        printf("MAX ex_layers_before %d\n", drift);
        check(drift >= 3 && exact == 0, "blend_ex_layers", "eight Ex layers: the GPU is not the game's");
    }

    /* the blended rectangle and the line */
    worst = 0;
    for (a = 0; a <= 255; ++a) {
        for (c = 0; c <= 255; c += 5) {
            for (d = 0; d <= 255; d += 5) {
                int e = hd_ref_rect(c, d, a) - hd_gpu_rect(c, d, a);
                if (e < 0) e = -e;
                if (e > worst) worst = e;
            }
        }
    }
    printf("MAX rect %d\n", worst);
    check(worst <= 2, "blend_rect_within_rounding", "the rectangle blend differs by more than 2");

    /* the tint formula (per pixel tint, every tint alpha, surface alpha) */
    worst = 0;
    for (tA = 1; tA <= 255; tA += 2) {
        for (ta = 0; ta <= 255; ta += 15) {
            for (a = 0; a <= 255; a += 51) {
                for (s = 0; s <= 255; s += 51) {
                    for (t = 0; t <= 255; t += 51) {
                        for (d = 0; d <= 255; d += 85) {
                            int e = hd_ref_tint(s, a, t, tA, ta, d) - hd_gpu_tint_px(s, a, t, tA, ta, d);
                            if (e < 0) e = -e;
                            if (e > worst) worst = e;
                        }
                    }
                }
            }
        }
    }
    printf("MAX tint %d\n", worst);
    check(worst <= 2, "tint_within_rounding", "the tint differs by more than 2");

    /* the colored font copy: the white glyph times the color equals the game's AND, alpha kept, every color */
    worst = 0;
    for (r = 0; r <= 255; r += 3) {
        for (g = 0; g <= 255; g += 5) {
            for (b = 0; b <= 255; b += 7) {
                for (a = 0; a <= 255; a += 85) {
                    unsigned int px = ((unsigned int)a << 24) | 0xFFFFFFu;
                    unsigned int ref = hd_ref_font_variant(px, r, g, b);
                    unsigned int gpu = ((unsigned int)hd_gpu_modulate(a, 255) << 24) |
                                       ((unsigned int)hd_gpu_modulate(255, r) << 16) |
                                       ((unsigned int)hd_gpu_modulate(255, g) << 8) | (unsigned int)hd_gpu_modulate(255, b);
                    if (ref != gpu) ++worst;
                }
            }
        }
    }
    printf("MAX font_tint %d\n", worst);
    check(worst == 0, "font_tint_exact", "a white glyph times the color differs from the game's copy");

    /* the color and alpha bytes */
    check(hd_color_byte(1.0f) == 255 && hd_color_byte(0.5f) == 127 && hd_alpha_byte(0.5f) == 128 &&
              hd_tint_alpha_byte(0.5f) == 127 && hd_alpha_byte(-1.0f) == 0 && hd_color_byte(2.0f) == 255,
          "color_alpha_bytes", "the bytes' rounding rules");
}

/* ---- the Ex blitter's scaled geometry and its spans ------------------------------------------------------------ */

/* A frame with far more scaled draws than a tiny GPU table (6 rows: 3 pairs) holds, some repeating earlier
   rectangles: every draw gets a pair, and at replay the window moved to each draw holds exactly that draw's rows,
   so no draw is left out or drawn from another's spans. */
static void span_window_checks(void) {
    enum { WINDOW = 6, DRAWS = 200, LOOK = WINDOW / 2 };
    static int keys[DRAWS][6], rows[2 * DRAWS], first[DRAWS], gpu[WINDOW];
    int npairs = 0, d, base = -1, uploads = 0, ok = 1, shared = 0;
    for (d = 0; d < DRAWS; ++d) {
        int key[6], pair, k;
        for (k = 0; k < 6; ++k) key[k] = (d % 5 == 4 ? d - 1 : d) * 7 + k;   /* every fifth draw repeats the last */
        pair = hd_span_find((const int(*)[6])keys, npairs, LOOK, key);
        if (pair < 0) {
            pair = npairs++;
            memcpy(keys[pair], key, sizeof key);
            rows[2 * pair] = key[0];       /* a row's content: its draw's own rectangle */
            rows[2 * pair + 1] = key[3];
        } else {
            ++shared;
        }
        first[d] = 2 * pair;
    }
    for (d = 0; d < DRAWS; ++d) {   /* the replay */
        int nb = hd_span_window_base(first[d], base, WINDOW), y, local;
        if (nb != base) {
            for (y = 0; y < WINDOW; ++y) gpu[y] = nb + y < 2 * npairs ? rows[nb + y] : -1;
            base = nb;
            ++uploads;
        }
        local = first[d] - base;
        ok &= local >= 0 && local + 1 < WINDOW && gpu[local] == (d % 5 == 4 ? d - 1 : d) * 7 &&
              gpu[local + 1] == (d % 5 == 4 ? d - 1 : d) * 7 + 3;
    }
    check(ok && shared == DRAWS / 5 && npairs == DRAWS - DRAWS / 5 && uploads > 1, "span_table_never_full",
          "a scaled draw past a small span table was left out or read another draw's spans");
}

static void span_checks(void) {
    static float row[2 * 1024];
    int first, size, n, i, ok = 1, starts[1024], ends[1024];
    /* the span table's rows: down, boxes that tile the source in order inside it (the game's walk); up, the nearest */
    for (size = 1; size <= 300 && ok; ++size) {
        for (n = 1; n <= 600 && ok; ++n) {
            int prev;
            first = size % 7;
            hd_span_row(first, size, n, row, starts, ends);
            prev = first - 1;
            for (i = 0; i < n; ++i) {
                int s = (int)row[2 * i], e = (int)row[2 * i + 1];
                if (size > n) {
                    ok &= s == prev + 1 && e >= prev && e <= first + size - 1 && e == ends[i];
                    prev = e > prev ? e : prev;
                } else {
                    ok &= s == e && s == hd_nearest(first, size, n, i);
                }
            }
            if (!ok) printf("  span row size %d n %d wrong\n", size, n);
        }
    }
    check(ok, "span_table_rows", "the span table differs from the game's walk");
    ok = 1;
    for (size = 1; size <= 64; ++size) {
        for (n = size; n <= 4 * size; ++n) {
            for (i = 0; i < n; ++i) {
                int p = hd_nearest(2, size, n, i);
                ok &= p >= 2 && p < 2 + size;
            }
        }
    }
    check(ok, "nearest_inside_source", "a scaled-up pixel samples outside its source");
    span_window_checks();
}

static void ex_checks(void) {
    hd_ex_geom g;
    int ok;
    /* scale 2, not centered, inside the screen */
    ok = hd_ex_scaled(10, 20, 0, 0, 16, 8, 2.0f, 0, 800, 600, &g) && g.dst.x == 10 && g.dst.y == 20 &&
         g.dst.w == 32 && g.dst.h == 16 && g.src.x == 0 && g.src.y == 0 && g.src.w == 16 && g.src.h == 8;
    check(ok, "ex_scaled_plain", "scale 2 geometry");
    /* centered: x moves by -(dw - w) / 2 */
    ok = hd_ex_scaled(100, 100, 0, 0, 10, 10, 1.5f, 1, 800, 600, &g) && g.dst.w == 15 && g.dst.x == 98 &&
         g.dst.y == 98;
    check(ok, "ex_scaled_centered", "centered geometry");
    /* clipped on the left: the source shortened by trunc(clip / scale) */
    ok = hd_ex_scaled(-5, 0, 0, 0, 10, 10, 2.0f, 0, 800, 600, &g) && g.dst.x == 0 && g.dst.w == 15 &&
         g.src.x == 2 && g.src.w == 8;
    check(ok, "ex_scaled_clip_left", "left clip geometry");
    /* clipped on the right */
    ok = hd_ex_scaled(790, 0, 0, 0, 10, 10, 2.0f, 0, 800, 600, &g) && g.dst.w == 10 && g.src.w == 5;
    check(ok, "ex_scaled_clip_right", "right clip geometry");
    check(!hd_ex_scaled(800, 0, 0, 0, 10, 10, 2.0f, 0, 800, 600, &g) &&
              !hd_ex_scaled(0, 0, 0, 0, 1, 1, 0.5f, 0, 800, 600, &g),
          "ex_scaled_nothing", "off-screen or zero-size draws");
}

/* ---- clipping -------------------------------------------------------------------------------------------------- */

static void clip_checks(void) {
    hd_rect clip = {0, 0, 800, 600}, sr = {10, 10, 50, 40}, so, dout;
    hd_clip gc = {10, 10, 790, 590};
    int ok, q[4], s4[4], x, y;
    ok = hd_upper_blit_clip(100, 100, NULL, -20, 590, &clip, &so, &dout) && so.x == 20 && so.y == 0 &&
         so.w == 80 && so.h == 10 && dout.x == 0 && dout.y == 590 && dout.w == 80 && dout.h == 10;
    check(ok, "upper_blit_clip_whole", "a whole-surface blit clipped at the corner");
    ok = hd_upper_blit_clip(40, 40, &sr, 5, 5, &clip, &so, &dout) && so.x == 10 && so.w == 30 && so.h == 30 &&
         dout.x == 5 && dout.w == 30;
    check(ok, "upper_blit_clip_source", "a source rectangle past the surface's edge");
    sr.x = -5;
    sr.y = 0;
    sr.w = 20;
    sr.h = 10;
    ok = hd_upper_blit_clip(40, 40, &sr, 100, 100, &clip, &so, &dout) && so.x == 0 && so.w == 15 && dout.x == 105;
    check(ok, "upper_blit_clip_negative_source", "a negative source x moves the destination");
    check(!hd_upper_blit_clip(40, 40, NULL, 800, 0, &clip, &so, &dout), "upper_blit_clip_outside",
          "a blit wholly outside");

    q[0] = 0;
    q[1] = 0;
    q[2] = 900;
    q[3] = 50;
    ok = hd_rect_clip(q, &gc) && q[0] == 10 && q[1] == 10 && q[2] == 790 && q[3] == 50;
    q[0] = 791;
    q[1] = 0;
    q[2] = 900;
    q[3] = 50;
    ok &= !hd_rect_clip(q, &gc);
    check(ok, "rect_clip", "the rectangle fill's clip");

    s4[0] = 0;
    s4[1] = 0;
    s4[2] = 40;
    s4[3] = 40;
    x = 0;
    y = 580;
    ok = hd_game_clip(s4, &x, &y, &gc) && x == 10 && y == 580 && s4[0] == 10 && s4[2] == 40 && s4[3] == 10;
    check(ok, "game_preclip", "the tinted blitter's pre-clip");
}

/* ---- lines ----------------------------------------------------------------------------------------------------- */

typedef struct {
    int n, xs[2048], ys[2048];
} pts;
static void put(void *ctx, int x, int y) {
    pts *p = (pts *)ctx;
    if (p->n < 2048) {
        p->xs[p->n] = x;
        p->ys[p->n] = y;
    }
    ++p->n;
}

static void line_checks(void) {
    static pts p;
    hd_clip c = {0, 0, 799, 599};
    static const int L[][4] = {{0, 0, 10, 3}, {10, 3, 0, 0}, {5, 5, 6, 30}, {100, 200, 40, 170}, {0, 599, 799, 0}};
    int i, ok = 1;
    for (i = 0; i < 5; ++i) {
        int n, j, dx = abs(L[i][2] - L[i][0]), dy = abs(L[i][3] - L[i][1]);
        p.n = 0;
        n = hd_line_points(L[i][0], L[i][1], L[i][2], L[i][3], &c, put, &p);
        ok &= n == p.n && n == (dx > dy ? dx : dy) + 1;
        ok &= p.xs[0] == L[i][0] && p.ys[0] == L[i][1] && p.xs[n - 1] == L[i][2] && p.ys[n - 1] == L[i][3];
        for (j = 1; j < n && j < 2048; ++j) ok &= abs(p.xs[j] - p.xs[j - 1]) <= 1 && abs(p.ys[j] - p.ys[j - 1]) <= 1;
    }
    check(ok, "line_points", "a diagonal line's pixels");
    p.n = 0;
    check(hd_line_points(-1, 0, 10, 10, &c, put, &p) == 0 && p.n == 0, "line_outside_not_drawn",
          "a diagonal line with an end outside the clip was drawn");
    check(!hd_line_is_diagonal(0, 5, 10, 5) && !hd_line_is_diagonal(3, 0, 3, 9) && hd_line_is_diagonal(0, 0, 1, 1),
          "line_straight_is_rect", "straight lines go to the rectangle fill");
}

/* The Secret City's fading line (hd_ramp_points): the same pixels as the line's walk, the first at the start's
   alpha; and each line's pixels printed as "RAMP <line> <x> <y> <alpha>" (after "RAMPLINE <line> x1 y1 x2 y2 from
   to"), which tests/test_hd_renderer.py compares with the stock game's own routine run in unicorn. */
typedef struct {
    int n, xs[2048], ys[2048], as[2048];
} apts;
static void put_alpha(void *ctx, int x, int y, int a) {
    apts *p = (apts *)ctx;
    if (p->n < 2048) {
        p->xs[p->n] = x;
        p->ys[p->n] = y;
        p->as[p->n] = a;
    }
    ++p->n;
}

static const struct {
    int x1, y1, x2, y2;
    float from, to;
} RAMPS[] = {
    {10, 10, 30, 70, 0.5f, 0.0f},   {30, 70, 10, 10, 0.5f, 0.0f},   {5, 100, 205, 140, 0.75f, 0.0f},
    {400, 20, 300, 25, 0.0f, 1.0f}, {50, 50, 50, 90, 0.6f, 0.1f},   {60, 300, 160, 300, 1.0f, 0.0f},
    {0, 0, 799, 599, 0.33f, 0.66f}, {700, 500, 698, 590, 0.4f, 0.4f}, {3, 4, 4, 3, 0.9f, 0.0f},
};
#define NRAMPS ((int)(sizeof RAMPS / sizeof RAMPS[0]))

static void ramp_checks(void) {
    static apts a;
    static pts p;
    hd_clip c = {0, 0, 799, 599};
    int i, j, ok = 1;
    for (i = 0; i < NRAMPS; ++i) {
        int n;
        a.n = p.n = 0;
        n = hd_ramp_points(RAMPS[i].x1, RAMPS[i].y1, RAMPS[i].x2, RAMPS[i].y2, RAMPS[i].from, RAMPS[i].to, &c,
                           put_alpha, &a);
        hd_line_points(RAMPS[i].x1, RAMPS[i].y1, RAMPS[i].x2, RAMPS[i].y2, &c, put, &p);
        ok &= n == a.n && n == p.n && n > 1 && a.as[0] == hd_alpha_byte(RAMPS[i].from);
        for (j = 0; j < n && j < 2048; ++j) ok &= a.xs[j] == p.xs[j] && a.ys[j] == p.ys[j];
        printf("RAMPLINE %d %d %d %d %d %.9g %.9g\n", i, RAMPS[i].x1, RAMPS[i].y1, RAMPS[i].x2, RAMPS[i].y2,
               (double)RAMPS[i].from, (double)RAMPS[i].to);
        for (j = 0; j < n && j < 2048; ++j) printf("RAMP %d %d %d %d\n", i, a.xs[j], a.ys[j], a.as[j]);
    }
    check(ok, "ramp_points", "a fading line's pixels are not the line's walk, or its first alpha is wrong");
    a.n = 0;
    check(hd_ramp_points(-1, 0, 10, 10, 1.0f, 0.0f, &c, put_alpha, &a) == 0 && a.n == 0,
          "ramp_outside_not_drawn", "a fading line with an end outside the clip was drawn");
    check(hd_ramp_points(5, 7, 5, 7, 1.0f, 0.0f, &c, put_alpha, &a) == 1 && a.n == 1 && a.xs[0] == 5 &&
              a.ys[0] == 7 && a.as[0] == 255,
          "ramp_one_point", "a fading line of one point is not its one pixel (Fix Vanilla Bugs' dot)");
    check(hd_raw_copy_stride(0, 0, 800, 600, 0, 3200, &c) == 800 &&
              hd_raw_copy_stride(10, 20, 64, 48, 0, 0, &c) == 64 &&
              hd_raw_copy_stride(10, 20, 64, 48, 1, 0, &c) == 0 &&
              hd_raw_copy_stride(0, 0, 801, 600, 0, 0, &c) == 0 &&
              hd_raw_copy_stride(-1, 0, 10, 10, 0, 0, &c) == 0 &&
              hd_raw_copy_stride(0, 590, 10, 11, 0, 0, &c) == 0 &&
              hd_raw_copy_stride(0, 0, 10, 10, 0, 1030, &c) == 257,
          "raw_copy_rules", "the raw copy's draw test or row stride");
}

/* The filter on the HD picture (hd_show; the same as FP's 6e4d22a): Strength 0 is Pixel-Sharp alone (no filter),
   100 the AI 4K fit alone, 50 an even mix, out-of-range values clamped; Pixel-Sharp is one pixel_sharp pass at the
   target's size or more and the fit alone below it (VV1 800x600 and VV5 1024x768 targets at 4x). */
static void fit_checks(void) {
    check(hd_fit_strength(0, 0) == 0.0f && hd_fit_strength(0, -5) == 0.0f, "fit_strength_0_is_no_filter",
          "Strength 0 mixes in the AI 4K fit");
    check(hd_fit_strength(0, 100) == 1.0f && hd_fit_strength(0, 250) == 1.0f, "fit_strength_100_is_the_filter_alone",
          "Strength 100 mixes in Pixel-Sharp");
    check(hd_fit_strength(0, 50) == 0.5f && hd_fit_strength(0, 5) == 0.05f, "fit_strength_between_is_its_share",
          "a Strength between 0 and 100 is not Strength / 100");
    check(hd_fit_strength(1, 0) == 1.0f && hd_fit_strength(1, 50) == 1.0f, "fit_pixel_sharp_below_target_is_the_fit",
          "Pixel-Sharp's fit below the target's size mixes");
    check(hd_fit_single_pass(1, 3200, 2400, 3200, 2400) && hd_fit_single_pass(1, 3840, 2880, 3200, 2400) &&
              !hd_fit_single_pass(1, 1600, 1200, 3200, 2400) && !hd_fit_single_pass(1, 3840, 2160, 4096, 3072) &&
              !hd_fit_single_pass(0, 3840, 2880, 3200, 2400),
          "fit_single_pass_rules", "Pixel-Sharp's one pass is chosen at the wrong sizes");
}

/* VV5's 4x art in BC3 is about 1,476 MiB, over the 1,024 MB budget: 90 pictures of 2-40 MiB, played for 2,000 frames
   with each frame drawing a changing scene of up to 350 MiB.  After every frame's eviction the total is within the
   budget (the scene itself always fits), nothing the frame drew was released, and every picture drawn has its
   texture -- loading again after a release is the normal path, never a failure. */
static void budget_checks(void) {
    enum { N = 90 };
    static char surfaces[N], loaded[N];
    hd_registry r;
    hd_surf *s[N];
    unsigned long long budget = 1024ull << 20, total = 0, worst = 0;
    unsigned int seed = 12345u;
    int i, frame, ok = 1, reloads = 0;
    released = 0;
    hd_reg_init(&r, fake_release);
    for (i = 0; i < N; ++i) {
        s[i] = hd_reg_add(&r, &surfaces[i], HD_KIND_STATIC, 8, 8);
        total += (unsigned long long)(2 + (i * 37) % 39) << 20;
    }
    for (frame = 0; frame < 2000 && ok; ++frame) {
        unsigned long long scene = 0;
        int first = (frame / 25 * 7) % N;   /* a scene that moves on every 25 frames */
        for (i = 0; i < N && ok; ++i) {
            int which = (first + i) % N;
            hd_surf *p = s[which];
            unsigned int bytes = (unsigned int)((2 + which * 37 % 39) << 20);
            seed = seed * 1103515245u + 12345u;
            if (scene + bytes > (350ull << 20) || (seed >> 16) % 3 == 0) continue;
            scene += bytes;
            hd_reg_touch(&r, p);
            if (p->tex == NULL) {
                reloads += loaded[which];
                loaded[which] = 1;
                give_tex(&r, p, bytes);
            }
            ok &= p->tex != NULL;
        }
        hd_reg_evict(&r, budget);
        for (i = 0; i < N; ++i) ok &= !hd_reg_pinned(&r, s[i]) || s[i]->tex != NULL;
        if (r.tex_bytes > worst) worst = r.tex_bytes;
        ok &= r.tex_bytes <= budget;
        hd_reg_end_frame(&r);
    }
    check(ok && total > budget && worst <= budget && released > 0 && reloads > 0, "budget_over_total_evicts",
          "a VV5-sized total over the budget left the budget exceeded, released a drawn picture or lost one");
    printf("MAX budget_resident_mb %llu\n", worst >> 20);
    hd_reg_clear(&r);
}

/* Tiles (a picture bigger than the card's largest texture): every cut on a box's edge, every tile at most a tile's size,
   the whole covered, and every box (cell or glyph with its gutters) inside the one tile hd_tile_of names for it. */
static int tiles_hold_boxes(int total, int maxt, const int *lo, const int *hi, int nbox, const int *cuts, int n) {
    int i, ok = n > 0 && cuts[0] == 0 && cuts[n] == total;
    for (i = 0; ok && i < n; ++i) ok &= cuts[i + 1] > cuts[i] && cuts[i + 1] - cuts[i] <= maxt;
    for (i = 0; ok && i < nbox; ++i) {
        int t = hd_tile_of(cuts, n, lo[i] < 0 ? 0 : lo[i]);
        ok &= cuts[t] <= (lo[i] < 0 ? 0 : lo[i]) && hi[i] <= cuts[t + 1];
    }
    return ok;
}

static void tile_checks(void) {
    static int lo[400], hi[400], cuts[HD_TILES_MAX + 1];
    int i, n, k = 4, g = 2, stride, x, ok;
    /* a tall, thin sheet (like VF1's 4x highrez_bodies, 1,328 x 33,200): 50 rows of 166-pixel cells, 2 gutters */
    stride = 166 * k + 2 * g;
    for (i = 0; i < 50; ++i) {
        lo[i] = i * stride;
        hi[i] = (i + 1) * stride;
    }
    n = hd_tile_cuts(50 * stride, HD_TILE_CAP, lo, hi, 50, cuts, HD_TILES_MAX);
    check(n == 5 && tiles_hold_boxes(50 * stride, HD_TILE_CAP, lo, hi, 50, cuts, n) && cuts[1] == 12 * stride,
          "tiles_tall_sheet", "a 33,400-texel sheet was not cut into 5 tiles on its cells' edges");
    n = hd_tile_cuts(50 * stride, 2048, lo, hi, 50, cuts, HD_TILES_MAX);
    check(n == 17 && tiles_hold_boxes(50 * stride, 2048, lo, hi, 50, cuts, n), "tiles_tall_sheet_small_card",
          "a 2,048-texel card's tiles");
    check(hd_tile_cuts(50 * stride, 600, lo, hi, 50, cuts, HD_TILES_MAX) == 0, "tiles_cell_bigger_than_tile",
          "a cell bigger than a tile was cut");
    check(hd_tile_cuts(50 * stride, 668, lo, hi, 50, cuts, 4) == 0, "tiles_too_many", "more tiles than allowed");
    /* a wide font sheet (like VF1's 4x fonts, about 14,000 wide): 200 glyphs of 5-30 pixels in one row */
    x = 0;
    for (i = 0; i < 200; ++i) {
        int w = 5 + (i * 7) % 26;
        lo[i] = x;
        hi[i] = x + w * k + 2 * g;
        x = hi[i] + 1;
    }
    ok = 1;
    for (n = 0, i = 0; i < 2; ++i) {
        int maxt = i ? 4096 : HD_TILE_CAP;
        n = hd_tile_cuts(x, maxt, lo, hi, 200, cuts, HD_TILES_MAX);
        ok &= n >= (x + maxt - 1) / maxt && n <= (x + maxt - 1) / maxt + 1;   /* glyph edges cost at most one */
        ok &= tiles_hold_boxes(x, maxt, lo, hi, 200, cuts, n);
    }
    check(ok && x > 14000, "tiles_wide_font", "a wide font sheet's glyphs straddle tiles");
    /* a whole picture (one box) bigger than a tile cannot be cut without a seam */
    lo[0] = 0;
    hi[0] = 9000;
    check(hd_tile_cuts(9000, HD_TILE_CAP, lo, hi, 1, cuts, HD_TILES_MAX) == 0 &&
              hd_tile_cuts(8000, HD_TILE_CAP, lo, hi, 0, cuts, HD_TILES_MAX) == 1 && cuts[1] == 8000,
          "tiles_whole_picture", "a whole picture bigger than a tile was cut, or a small one was");
    check(hd_tile_of(cuts, 1, 0) == 0 && hd_tile_of(cuts, 1, 7999) == 0, "tiles_of_one", "one tile's lookup");
}

/* An installed art folder (argv[1]): every picture installed as tile files makes a whole, gapless grid (as the DLL
   reads it), no tile is bigger than PATCH_TILE (so the DLL decodes at most one tile's pixels at a time), each tile
   file's PNG header has the tile's size, no file holds the whole sheet, and a grid's cuts fall on its cells' edges. */
static unsigned int png_be32(const unsigned char *p) {
    return (unsigned int)p[0] << 24 | (unsigned int)p[1] << 16 | (unsigned int)p[2] << 8 | p[3];
}

static void index_checks(const char *folder) {
    static int cx[HD_TILES_MAX + 1], cy[HD_TILES_MAX + 1], order[HD_TILES_MAX * HD_TILES_MAX];
    char path[1024];
    FILE *f;
    char *data;
    long size;
    int a, tiled = 0, ok = 1, nx, ny, n;
    unsigned long long biggest = 0;
    sprintf(path, "%s\\index.txt", folder);
    f = fopen(path, "rb");
    if (f == NULL) {
        check(0, "index_read", "no index.txt");
        return;
    }
    fseek(f, 0, SEEK_END);
    size = ftell(f);
    fseek(f, 0, SEEK_SET);
    data = (char *)malloc((size_t)size + 1);
    if (data == NULL || fread(data, 1, (size_t)size, f) != (size_t)size) ok = 0;
    fclose(f);
    if (!ok) {
        check(0, "index_read", "index.txt unreadable");
        return;
    }
    hd_index_parse(data, (size_t)size);
    free(data);
    for (a = 0; a < hd_narts; ++a) {
        const hd_art_entry *e = &hd_arts[a];
        if (e->ntiles == 0) continue;
        ++tiled;
        ok &= strcmp(e->file, "*") == 0;
        ok &= hd_index_tile_grid(e, cx, cy, &nx, &ny, order, HD_TILES_MAX);
        if (!ok) break;
        for (n = 0; n < nx * ny; ++n) {
            const hd_tile_file *t = &hd_tile_files[order[n]];
            unsigned char head[24];
            int w = t->x1 - t->x0, h = t->y1 - t->y0;
            ok &= w <= 4096 && h <= 4096 && (w < e->tw || h < e->th);
            if ((unsigned long long)w * (unsigned long long)h * 4u > biggest) biggest = (unsigned long long)w * h * 4u;
            sprintf(path, "%s\\%s", folder, t->file);
            f = fopen(path, "rb");
            ok &= f != NULL && fread(head, 1, 24, f) == 24 && memcmp(head + 12, "IHDR", 4) == 0 &&
                  png_be32(head + 16) == (unsigned int)w && png_be32(head + 20) == (unsigned int)h;
            if (f != NULL) fclose(f);
        }
        if (e->kind == 1) {
            int k = (e->tw - 2 * e->gutter * e->cols) / (e->cw * e->cols), i;   /* texels per logical pixel */
            int sx = e->cw * k + 2 * e->gutter, sy = e->ch * k + 2 * e->gutter;
            for (i = 0; i <= nx; ++i) ok &= cx[i] % sx == 0 || cx[i] == e->tw;
            for (i = 0; i <= ny; ++i) ok &= cy[i] % sy == 0 || cy[i] == e->th;
        }
        printf("TILED %s %dx%d %d x %d\n", e->name, e->tw, e->th, nx, ny);
    }
    printf("MAX tile_decode_bytes %llu\n", biggest);
    check(ok && tiled > 0, "index_tile_files", "an installed sheet's tile files do not make a whole grid of small tiles");
}

int main(int argc, char **argv) {
    if (argc > 1) {
        index_checks(argv[1]);
        printf(failures ? "FAILED %d\n" : "ALL PASSED\n", failures);
        return failures ? 1 : 0;
    }
    tile_checks();
    budget_checks();
    registry_checks();
    texel_checks();
    blend_checks();
    span_checks();
    ex_checks();
    clip_checks();
    line_checks();
    ramp_checks();
    fit_checks();
    printf(failures ? "FAILED %d\n" : "ALL PASSED\n", failures);
    return failures ? 1 : 0;
}
