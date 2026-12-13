/* hd_index.h -- the HD art's index.txt (written at patch time by src/package_hd_art.py), parsed: no Windows, no
   Direct3D (the unit harness reads it too).

   One tab-separated line a picture, then its glyphs or tile files:
     P  name  file  kind  logical_w  logical_h  texture_w  texture_h  cell_w  cell_h  cols  rows  gutter  fnv
     G  x0  y0  x1  y1  tx  ty            a glyph: its logical box and its texel origin
     T  i  j  x0  y0  x1  y1  file        a tile file: tile (i, j) holds the texels [x0, x1) x [y0, y1)
   A picture whose whole would be too big to decode in a 32-bit game comes as tile files cut at patch time on its
   cells' and glyphs' edges (the same cut as hd_tile_cuts); its own `file` is then "*" and no file holds the whole. */
#ifndef VVFP_HD_INDEX_H
#define VVFP_HD_INDEX_H

#include <stdlib.h>
#include <string.h>

typedef struct {
    int lx0, ly0, lx1, ly1, tx, ty;
} hd_glyph;

typedef struct {
    int i, j, x0, y0, x1, y1;
    char file[128];
} hd_tile_file;

typedef struct {
    char name[64];
    char file[128];
    int kind, lw, lh, tw, th, cw, ch, cols, rows, gutter;
    unsigned int fnv;
    int first_glyph, nglyphs;
    int first_tile, ntiles;  /* tile files cut at patch time (0: one file) */
    int state;               /* 0 not checked, 1 the game's file matches, -1 not used (changed, missing or failed) */
    int tiles_logged;
    void *job;               /* its load in the background (hd_art.h), or NULL */
} hd_art_entry;

static hd_art_entry *hd_arts;
static int hd_narts;
static hd_glyph *hd_glyphs;
static int hd_nglyphs;
static hd_tile_file *hd_tile_files;
static int hd_ntile_files;

static const char *hd_index_field(const char *p, const char *end, char *out, int cap) {
    int n = 0;
    while (p < end && *p != '\t' && *p != '\r' && *p != '\n') {
        if (n < cap - 1) out[n++] = *p;
        ++p;
    }
    out[n] = 0;
    if (p < end && *p == '\t') ++p;
    return p;
}

static int hd_index_int(const char *s) {
    int v = 0, neg = *s == '-';
    if (neg) ++s;
    while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0');
    return neg ? -v : v;
}

static unsigned int hd_index_hex(const char *s) {
    unsigned int v = 0;
    for (;; ++s) {
        int d = *s >= '0' && *s <= '9' ? *s - '0' : *s >= 'a' && *s <= 'f' ? *s - 'a' + 10
              : *s >= 'A' && *s <= 'F' ? *s - 'A' + 10 : -1;
        if (d < 0) return v;
        v = v * 16 + (unsigned int)d;
    }
}

/* Grows an array by doubling; 0 out of memory. */
static int hd_index_grow(void **array, int *cap, int count, size_t size, int first) {
    void *grown;
    if (count < *cap) return 1;
    grown = realloc(*array, (size_t)(*cap ? *cap * 2 : first) * size);
    if (grown == NULL) return 0;
    *array = grown;
    *cap = *cap ? *cap * 2 : first;
    return 1;
}

/* Parses index.txt's text into hd_arts, hd_glyphs and hd_tile_files.  Returns the pictures. */
static int hd_index_parse(const char *data, size_t size) {
    const char *p, *end = data + size;
    char field[160];
    int cap = 0, gcap = 0, tcap = 0, i, v[7];
    for (p = data; p < end;) {
        char tag = *p;
        if ((tag == 'P' || tag == 'G' || tag == 'T') && p + 1 < end && p[1] == '\t') {
            p += 2;
            if (tag == 'P') {
                hd_art_entry *e;
                if (!hd_index_grow((void **)&hd_arts, &cap, hd_narts, sizeof *hd_arts, 256)) break;
                e = &hd_arts[hd_narts++];
                memset(e, 0, sizeof *e);
                p = hd_index_field(p, end, e->name, sizeof e->name);
                p = hd_index_field(p, end, e->file, sizeof e->file);
                p = hd_index_field(p, end, field, sizeof field), e->kind = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->lw = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->lh = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->tw = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->th = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->cw = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->ch = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->cols = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->rows = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->gutter = hd_index_int(field);
                p = hd_index_field(p, end, field, sizeof field), e->fnv = hd_index_hex(field);
                e->first_glyph = hd_nglyphs;
                e->first_tile = hd_ntile_files;
                if (e->lw <= 0 || e->lh <= 0 || e->tw <= 0 || e->th <= 0 || e->cw <= 0 || e->ch <= 0) e->state = -1;
            } else if (tag == 'G' && hd_narts > 0) {
                hd_glyph *g;
                if (!hd_index_grow((void **)&hd_glyphs, &gcap, hd_nglyphs, sizeof *hd_glyphs, 512)) break;
                for (i = 0; i < 6; ++i) {
                    p = hd_index_field(p, end, field, sizeof field);
                    v[i] = hd_index_int(field);
                }
                g = &hd_glyphs[hd_nglyphs++];
                g->lx0 = v[0];
                g->ly0 = v[1];
                g->lx1 = v[2];
                g->ly1 = v[3];
                g->tx = v[4];
                g->ty = v[5];
                ++hd_arts[hd_narts - 1].nglyphs;
            } else if (tag == 'T' && hd_narts > 0) {
                hd_tile_file *t;
                if (!hd_index_grow((void **)&hd_tile_files, &tcap, hd_ntile_files, sizeof *hd_tile_files, 64)) break;
                for (i = 0; i < 6; ++i) {
                    p = hd_index_field(p, end, field, sizeof field);
                    v[i] = hd_index_int(field);
                }
                t = &hd_tile_files[hd_ntile_files++];
                t->i = v[0];
                t->j = v[1];
                t->x0 = v[2];
                t->y0 = v[3];
                t->x1 = v[4];
                t->y1 = v[5];
                p = hd_index_field(p, end, t->file, sizeof t->file);
                ++hd_arts[hd_narts - 1].ntiles;
            }
        }
        while (p < end && *p != '\n') ++p;
        if (p < end) ++p;
    }
    return hd_narts;
}

/* A picture's tile files as a grid: the cuts of each axis (cx[0..nx], cy[0..ny]) and, in order[j * nx + i], the
   index (into hd_tile_files) of tile (i, j).  0 when they do not make a whole, gapless grid of the picture (it is then
   not used). */
static int hd_index_tile_grid(const hd_art_entry *e, int *cx, int *cy, int *nx, int *ny, int *order, int cap) {
    int n, k, i, j;
    *nx = *ny = 0;
    for (n = 0; n < e->ntiles; ++n) {
        const hd_tile_file *t = &hd_tile_files[e->first_tile + n];
        if (t->i < 0 || t->j < 0 || t->i >= cap || t->j >= cap) return 0;
        if (t->i + 1 > *nx) *nx = t->i + 1;
        if (t->j + 1 > *ny) *ny = t->j + 1;
    }
    if (*nx * *ny != e->ntiles || *nx == 0) return 0;
    for (k = 0; k < *nx * *ny; ++k) order[k] = -1;
    for (n = 0; n < e->ntiles; ++n) {
        const hd_tile_file *t = &hd_tile_files[e->first_tile + n];
        if (order[t->j * *nx + t->i] >= 0) return 0;
        order[t->j * *nx + t->i] = e->first_tile + n;
    }
    for (i = 0; i < *nx; ++i) {
        const hd_tile_file *t = &hd_tile_files[order[i]];
        cx[i] = t->x0;
        cx[i + 1] = t->x1;
    }
    for (j = 0; j < *ny; ++j) {
        const hd_tile_file *t = &hd_tile_files[order[j * *nx]];
        cy[j] = t->y0;
        cy[j + 1] = t->y1;
    }
    if (cx[0] != 0 || cy[0] != 0 || cx[*nx] != e->tw || cy[*ny] != e->th) return 0;
    for (j = 0; j < *ny; ++j) {
        for (i = 0; i < *nx; ++i) {
            const hd_tile_file *t = &hd_tile_files[order[j * *nx + i]];
            if (t->x0 != cx[i] || t->x1 != cx[i + 1] || t->y0 != cy[j] || t->y1 != cy[j + 1] || t->x1 <= t->x0 ||
                t->y1 <= t->y0) {
                return 0;
            }
        }
    }
    return 1;
}

#endif /* VVFP_HD_INDEX_H */
