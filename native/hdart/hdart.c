/* hdart.c -- the HD art packs' decoder (hd_art_pack.py), loaded by the patcher's own Python with ctypes: nothing of it
   goes into the game.  hdart_x64.dll for 64-bit Python, hdart_x86.dll for 32-bit.  Lossless WebP is libwebp's
   (third_party/libwebp, unchanged); the rest is what plain Python is too slow for.  No function keeps state, so
   several threads may call them at once. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "src/webp/decode.h"
#pragma warning(4: 4244 4310)     /* off for libwebp (build_hdart.bat), on here */

#define API __declspec(dllexport)

/* A WebP picture of exactly w x h as RGBA, row by row, into rgba (w * h * 4 bytes).  1, or 0 when it is not one. */
API int __cdecl hdart_decode(const uint8_t *data, size_t size, int w, int h, uint8_t *rgba, size_t room) {
    int gw = 0, gh = 0;
    if (w <= 0 || h <= 0 || room != (size_t)w * h * 4) return 0;
    if (!WebPGetInfo(data, size, &gw, &gh) || gw != w || gh != h) return 0;
    return WebPDecodeRGBAInto(data, size, rgba, room, w * 4) != NULL;
}

static int magnitude(int v) { v = (uint8_t)v; return v < 128 ? v : 256 - v; }

static int paeth(int a, int b, int c) {
    int p = a + b - c, pa = p > a ? p - a : a - p, pb = p > b ? p - b : b - p, pc = p > c ? p - c : c - p;
    return pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
}

/* The rows of a PNG's image data (a filter byte, then w * 4 bytes, each row) for an RGBA picture: for each row, Sub,
   Up or Paeth, whichever leaves the smallest numbers.  1, or 0 when the sizes do not agree. */
API int __cdecl hdart_png_rows(const uint8_t *rgba, int w, int h, uint8_t *out, size_t room) {
    size_t line = (size_t)w * 4, i;
    int y;
    if (w <= 0 || h <= 0 || room != (line + 1) * h) return 0;
    for (y = 0; y < h; ++y) {
        const uint8_t *row = rgba + line * y, *up = y ? row - line : NULL;
        uint8_t *to = out + (line + 1) * y;
        uint64_t sub = 0, above = 0, both = 0;
        for (i = 0; i < line; ++i) {
            int a = i >= 4 ? row[i - 4] : 0, b = up ? up[i] : 0, c = up && i >= 4 ? up[i - 4] : 0;
            sub += magnitude(row[i] - a);
            above += magnitude(row[i] - b);
            both += magnitude(row[i] - paeth(a, b, c));
        }
        to[0] = (uint8_t)(both < sub && both < above ? 4 : above < sub ? 2 : 1);
        for (i = 0; i < line; ++i) {
            int a = i >= 4 ? row[i - 4] : 0, b = up ? up[i] : 0, c = up && i >= 4 ? up[i - 4] : 0;
            to[i + 1] = (uint8_t)(row[i] - (to[0] == 4 ? paeth(a, b, c) : to[0] == 2 ? b : a));
        }
    }
    return 1;
}

/* FNV-1a, 32 bits: the checksum index.txt gives each source file (package_hd_art.fnv1a32). */
API uint32_t __cdecl hdart_fnv1a32(const uint8_t *data, size_t size) {
    uint32_t h = 2166136261u;
    while (size--) h = (h ^ *data++) * 16777619u;
    return h;
}
