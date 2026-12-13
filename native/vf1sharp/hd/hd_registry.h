/* hd_registry.h -- the HD shadow renderer's surface registry (Virtual Villagers' own; the owner's HD renderer spec,
   section 2 and the Phase 1 audit C1).

   One record per SDL surface the renderer meets, keyed by the surface's address, holding what the GPU side needs:
     identity      the surface, and a generation number unique to the record: an address the game frees and SDL
                   hands out again (pointer reuse) gets a NEW record; commands hold records, never addresses;
     kind          STATIC (a picture from the loader), FONT_VARIANT (a colored copy of a font: it draws its parent's
                   texture times its color, no texture of its own), SCREEN, TEMP (a surface made outside the loader
                   whose pixels the CPU may change: uploaded again each frame it is drawn), OFFSCREEN (a surface that
                   is drawn INTO: a GPU render target), PLACEHOLDER (the loader's stand-in for a missing picture);
     sizes         logical w x h (the 1x surface's: gameplay's), the texture's actual size and its scale K;
     source        the picture's name (STATIC);
     resources     the texture (lazily, at the first draw), whether it is a render target, its bytes, the LRU stamp;
     lifetime      dead (the game freed it) and pinned (a command of the frame not yet drawn uses it): a dead record
                   stays until the frame is drawn, then its resources go.
   The GPU objects are opaque here (void *); hd_render.h gives the release function.  No Windows, no Direct3D. */
#ifndef VVFP_HD_REGISTRY_H
#define VVFP_HD_REGISTRY_H

#include <stdlib.h>
#include <string.h>

enum {
    HD_KIND_STATIC = 1,
    HD_KIND_FONT_VARIANT,
    HD_KIND_SCREEN,
    HD_KIND_TEMP,
    HD_KIND_OFFSCREEN,
    HD_KIND_PLACEHOLDER
};

#define HD_NAME_CAP 64
#define HD_BUCKETS 1024

typedef struct hd_surf {
    const void *surface;            /* the SDL_Surface (identity); NULL once dead */
    unsigned int generation;        /* unique per record */
    int kind;
    int w, h;                       /* logical size */
    int tex_w, tex_h, tex_k;        /* the texture's size and texels per logical pixel */
    char name[HD_NAME_CAP];         /* STATIC: the picture's name as the game asked for it */
    struct hd_surf *parent;         /* FONT_VARIANT: the font's own picture */
    unsigned int color;             /* FONT_VARIANT: the copy's color (0x00RRGGBB) */
    void *tex;                      /* the GPU texture (render target when is_target), or NULL */
    void *tiles;                    /* HD art bigger than a texture the card takes: its tiles (hd_art.h); tex is then
                                       the first tile's, and the release lets every tile go */
    int is_target;
    unsigned int tex_bytes;
    unsigned int used_frame;        /* LRU stamp: the last frame a command used it (pinned while == the frame) */
    unsigned int uploaded_frame;    /* TEMP: the frame its pixels were last uploaded */
    int dead;                       /* the game freed the surface */
    int mutated;                    /* debug: its pixels changed after its upload */
    int art;                        /* packaged HD art (hd_art.h): 0 not looked up, -1 none, else index + 1 */
    struct hd_surf *hash_next;
    struct hd_surf *lru_prev, *lru_next;   /* records with a texture, most recently used first */
    struct hd_surf *dead_next;
} hd_surf;

/* Its texture is its packaged HD art (not the game's own picture, drawn while the art loads or when it has none). */
#define HD_ART_LOADED(s) ((s)->art > 0 && (s)->tex_k > 1)

typedef void (*hd_release_fn)(hd_surf *s);   /* lets the record's GPU resources go (tex = NULL, tex_bytes = 0) */

typedef struct {
    hd_surf *bucket[HD_BUCKETS];
    hd_surf *lru_head, *lru_tail;
    hd_surf *dead;                  /* freed by the game while pinned: released after the frame */
    unsigned int frame;             /* the frame being recorded (starts at 1) */
    unsigned int next_generation;
    unsigned long long tex_bytes;   /* all textures' bytes */
    int live;                       /* records in the hash */
    int with_tex;
    hd_release_fn release;
} hd_registry;

static unsigned int hd_reg_hash(const void *p) {
    unsigned int v = (unsigned int)(size_t)p;
    v ^= v >> 13;
    v *= 0x5BD1E995u;
    v ^= v >> 15;
    return v & (HD_BUCKETS - 1);
}

static void hd_reg_init(hd_registry *r, hd_release_fn release) {
    memset(r, 0, sizeof *r);
    r->frame = 1;
    r->next_generation = 1;
    r->release = release;
}

static hd_surf *hd_reg_find(hd_registry *r, const void *surface) {
    hd_surf *s;
    if (surface == NULL) return NULL;
    for (s = r->bucket[hd_reg_hash(surface)]; s != NULL; s = s->hash_next) {
        if (s->surface == surface) return s;
    }
    return NULL;
}

static void hd_reg_lru_unlink(hd_registry *r, hd_surf *s) {
    if (s->lru_prev != NULL) s->lru_prev->lru_next = s->lru_next;
    else if (r->lru_head == s) r->lru_head = s->lru_next;
    if (s->lru_next != NULL) s->lru_next->lru_prev = s->lru_prev;
    else if (r->lru_tail == s) r->lru_tail = s->lru_prev;
    s->lru_prev = s->lru_next = NULL;
}

/* The record has a texture now (`bytes` of it): counted, and the most recently used. */
static void hd_reg_has_tex(hd_registry *r, hd_surf *s, unsigned int bytes) {
    s->tex_bytes = bytes;
    r->tex_bytes += bytes;
    ++r->with_tex;
    s->lru_prev = NULL;
    s->lru_next = r->lru_head;
    if (r->lru_head != NULL) r->lru_head->lru_prev = s;
    r->lru_head = s;
    if (r->lru_tail == NULL) r->lru_tail = s;
}

/* Its texture goes (the GPU's release, then the counts). */
static void hd_reg_drop_tex(hd_registry *r, hd_surf *s) {
    if (s->tex == NULL) return;
    hd_reg_lru_unlink(r, s);
    r->tex_bytes -= s->tex_bytes;
    --r->with_tex;
    if (r->release != NULL) r->release(s);
    s->tex = NULL;
    s->tex_bytes = 0;
    s->is_target = 0;
}

/* A command of this frame uses the record: pinned until the frame is drawn, and the most recently used. */
static void hd_reg_touch(hd_registry *r, hd_surf *s) {
    s->used_frame = r->frame;
    if (s->tex != NULL && r->lru_head != s) {
        hd_reg_lru_unlink(r, s);
        s->lru_next = r->lru_head;
        if (r->lru_head != NULL) r->lru_head->lru_prev = s;
        r->lru_head = s;
        if (r->lru_tail == NULL) r->lru_tail = s;
    }
}

static int hd_reg_pinned(const hd_registry *r, const hd_surf *s) {
    return s->used_frame == r->frame;
}

static void hd_reg_unhash(hd_registry *r, hd_surf *s) {
    hd_surf **p = &r->bucket[hd_reg_hash(s->surface)];
    while (*p != NULL && *p != s) p = &(*p)->hash_next;
    if (*p == s) {
        *p = s->hash_next;
        --r->live;
    }
    s->hash_next = NULL;
}

/* The record's end: its texture released and the record freed, now or (pinned) after the frame is drawn. */
static void hd_reg_retire(hd_registry *r, hd_surf *s) {
    hd_reg_unhash(r, s);
    s->dead = 1;
    s->surface = NULL;
    if (hd_reg_pinned(r, s)) {
        s->dead_next = r->dead;
        r->dead = s;
        return;
    }
    hd_reg_drop_tex(r, s);
    free(s);
}

/* A new record for `surface` (any live record for the same address is retired first: the address was reused). */
static hd_surf *hd_reg_add(hd_registry *r, const void *surface, int kind, int w, int h) {
    hd_surf *s, *old = hd_reg_find(r, surface);
    unsigned int b;
    if (surface == NULL) return NULL;
    if (old != NULL) hd_reg_retire(r, old);
    s = (hd_surf *)calloc(1, sizeof *s);
    if (s == NULL) return NULL;
    s->surface = surface;
    s->generation = r->next_generation++;
    s->kind = kind;
    s->w = w;
    s->h = h;
    s->tex_k = 1;
    b = hd_reg_hash(surface);
    s->hash_next = r->bucket[b];
    r->bucket[b] = s;
    ++r->live;
    return s;
}

/* The game freed `surface` (SDL_FreeSurface). */
static void hd_reg_free(hd_registry *r, const void *surface) {
    hd_surf *s = hd_reg_find(r, surface);
    hd_surf *v;
    int b;
    if (s == NULL) return;
    /* its font variants lose their parent with it (a command holds the parent itself, never the variant's link) */
    if (s->kind == HD_KIND_STATIC || s->kind == HD_KIND_TEMP) {
        for (b = 0; b < HD_BUCKETS; ++b) {
            for (v = r->bucket[b]; v != NULL; v = v->hash_next) {
                if (v->parent == s) v->parent = NULL;
            }
        }
    }
    hd_reg_retire(r, s);
}

/* Textures over `budget` bytes go, least recently used first, never one this frame uses. */
static int hd_reg_evict(hd_registry *r, unsigned long long budget) {
    hd_surf *s = r->lru_tail;
    int n = 0;
    while (s != NULL && r->tex_bytes > budget) {
        hd_surf *prev = s->lru_prev;
        if (!hd_reg_pinned(r, s) && s->kind != HD_KIND_SCREEN && s->kind != HD_KIND_OFFSCREEN) {
            hd_reg_drop_tex(r, s);
            ++n;
        }
        s = prev;
    }
    return n;
}

/* The frame was drawn: the records freed while pinned go, and the next frame starts. */
static void hd_reg_end_frame(hd_registry *r) {
    hd_surf *s = r->dead;
    r->dead = NULL;
    while (s != NULL) {
        hd_surf *next = s->dead_next;
        hd_reg_drop_tex(r, s);
        free(s);
        s = next;
    }
    ++r->frame;
}

/* Everything goes (the renderer stops). */
static void hd_reg_clear(hd_registry *r) {
    int b;
    hd_reg_end_frame(r);
    for (b = 0; b < HD_BUCKETS; ++b) {
        hd_surf *s = r->bucket[b];
        while (s != NULL) {
            hd_surf *next = s->hash_next;
            hd_reg_drop_tex(r, s);
            free(s);
            s = next;
        }
        r->bucket[b] = NULL;
    }
    r->live = 0;
    r->lru_head = r->lru_tail = NULL;
}

#endif /* VVFP_HD_REGISTRY_H */
