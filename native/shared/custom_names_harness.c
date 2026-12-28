/* custom_names_harness.c -- a stand-in game for vf1custom.dll and vf2custom_b200.dll (native/shared/custom_names.h).

   Shared, byte for byte, by both patchers (CN_VF2 is Virtual Families 2).  It holds the game's own naming routine,
   byte for byte in the parts the companion checks and runs through (the roll, the two list branches' common tail and
   the way out), with the syllable branch left out and a random number function of its own; the DLL is loaded and
   started exactly as in the game, and the routine is then called as the game calls it.

   custom_names_harness.exe <companion.dll> <startup export> <draws> [module to load first] ["damaged"]
   prints: started <0|1>, then "male <name>" and "female <name>" lines, one a draw, then "last <name>" lines. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#pragma section(".game", read, execute)
__declspec(allocate(".game")) static unsigned char game[0x120000] = { 1 };

#ifdef CN_VF2
#define POOL 157
static const unsigned char roll[] = { 0x55, 0x8B, 0xEC, 0x53, 0x56, 0x8B, 0x75, 0x08, 0x57, 0x68, 0x9D, 0, 0, 0, 0x8B, 0xF9,
                                      0xE8, 0, 0, 0, 0, 0x40, 0x83, 0xC4, 0x04, 0x89, 0x47, 0x08 };
#define CALL_AT 16
static const unsigned char sex[] = { 0x83, 0x7F, 0x04, 0x01, 0xBB, 0, 0, 0, 0, 0x74, 0x05, 0xBB, 0, 0, 0, 0 };
#define FEMALE_AT 5
#define MALE_AT 12
static const unsigned char tail[] = {
    0x33, 0xC9, 0x33, 0xF6, 0x33, 0xD2, 0x39, 0x4F, 0x08, 0x7E, 0x1C, 0x80, 0x3C, 0x19, 0x2C, 0x8D, 0x41, 0x01, 0x89, 0x45,
    0x08, 0x8D, 0x46, 0x01, 0x0F, 0x45, 0xC6, 0x8B, 0xF0, 0x8B, 0x45, 0x08, 0x8B, 0xC8, 0x3B, 0x77, 0x08, 0x7C, 0xE4, 0x8D,
    0x04, 0x19, 0x8A, 0x08, 0x80, 0xF9, 0x2C, 0x74, 0x17, 0x0F, 0x1F, 0x84, 0, 0, 0, 0, 0, 0x88, 0x4C, 0x17, 0x10, 0x8D,
    0x40, 0x01, 0x8A, 0x08, 0x42, 0x80, 0xF9, 0x2C, 0x75, 0xF1, 0xC6, 0x44, 0x3A, 0x10, 0x00, 0x5F, 0x5E, 0x5B, 0x5D, 0xC2,
    0x04, 0x00 };
#else
#define POOL 151
static const unsigned char roll[] = { 0x56, 0x57, 0x68, 0x97, 0, 0, 0, 0x8B, 0xF1, 0xE8, 0, 0, 0, 0, 0x83, 0xC0, 0x01, 0x89,
                                      0x46, 0x08, 0x83, 0xC4, 0x04 };
#define CALL_AT 9
static const unsigned char sex[] = { 0x83, 0x7E, 0x04, 0x01, 0xBF, 0, 0, 0, 0, 0x74, 0x05, 0xBF, 0, 0, 0, 0, 0xEB, 0 };
#define FEMALE_AT 5
#define MALE_AT 12
static const unsigned char tail[] = {
    0x33, 0xC9, 0x33, 0xC0, 0x33, 0xD2, 0x39, 0x4E, 0x08, 0x7E, 0x15, 0x53, 0x8B, 0x5E, 0x08, 0x80, 0x3C, 0x38, 0x2C, 0x75,
    0x03, 0x83, 0xC1, 0x01, 0x83, 0xC0, 0x01, 0x3B, 0xCB, 0x7C, 0xF0, 0x5B, 0x8D, 0x0C, 0x38, 0x8A, 0x01, 0x3C, 0x2C, 0x74,
    0x10, 0x83, 0xC1, 0x01, 0x88, 0x44, 0x16, 0x10, 0x8A, 0x01, 0x83, 0xC2, 0x01, 0x3C, 0x2C, 0x75, 0xF0, 0x5F, 0xC6, 0x44,
    0x32, 0x10, 0x00, 0x5E, 0xC2, 0x04, 0x00 };
#endif

static char *lists[2];                  /* POOL + 1 names each: a word and its number, with a comma after each */

static int __cdecl game_random(int n) { return n > 0 ? rand() % n : 0; }

static char *make_list(const char *word) {
    char *list = (char *)malloc(8192), *at = list;
    int k;
    for (k = 0; k <= POOL + 1; ++k) at += sprintf(at, "%s%d,", word, k);
    return list;
}

static void put32(unsigned char *at, unsigned int v) { memcpy(at, &v, 4); }

typedef void (__fastcall *set_name_fn)(void *bio, void *edx, int arg);   /* thiscall with one argument, ret 4 */

int main(int argc, char **argv) {
#ifdef CN_VF2
    unsigned char *f = game + 0x5000, *t;
#else
    unsigned char *f = (unsigned char *)0x4896F0, *t = (unsigned char *)0x489788;
    static const unsigned char out[] = { 0x5F, 0x5E, 0xC2, 0x04, 0x00 };
#endif
    HMODULE dll;
    int k, draws, which, damaged = argc > 5 && strcmp(argv[5], "damaged") == 0;
    int (__cdecl *start)(void);
    int (__cdecl *last_count)(void);
    const char *(__cdecl *last_name)(int);
    DWORD old;
    if (argc < 4) return 2;
    if (!VirtualProtect(game, sizeof game, PAGE_EXECUTE_READWRITE, &old)) return 2;
#ifndef CN_VF2
    if (f < game || t + sizeof tail > game + sizeof game) { printf("the stand-in game is not at its address\n"); return 3; }
    memcpy((unsigned char *)0x48974D, out, sizeof out);
#endif
    lists[0] = make_list("Male");
    lists[1] = make_list("Female");
    memcpy(f, roll, sizeof roll);
    put32(f + CALL_AT + 1, (unsigned int)&game_random - (unsigned int)(f + CALL_AT + 5));
    memcpy(f + sizeof roll, sex, sizeof sex);
    put32(f + sizeof roll + FEMALE_AT, (unsigned int)lists[1]);
    put32(f + sizeof roll + MALE_AT, (unsigned int)lists[0]);
#ifdef CN_VF2
    t = f + sizeof roll + sizeof sex;
#else
    f[sizeof roll + sizeof sex - 1] = (unsigned char)(t - (f + sizeof roll + sizeof sex));
#endif
    memcpy(t, tail, sizeof tail);
    if (damaged) t[20] ^= 1;
    if (!VirtualProtect(game, sizeof game, old, &old)) return 2;
    if (argc > 4 && strcmp(argv[4], "-") != 0 && LoadLibraryA(argv[4]) == NULL) return 4;
    dll = LoadLibraryA(argv[1]);
    if (dll == NULL) return 5;
    start = (int (__cdecl *)(void))GetProcAddress(dll, argv[2]);
    last_count = (int (__cdecl *)(void))GetProcAddress(dll, "CustomNames_LastCount");
    last_name = (const char *(__cdecl *)(int))GetProcAddress(dll, "CustomNames_LastName");
    if (!start || !last_count || !last_name) return 6;
    printf("started %d\n", start());
    if (damaged) { printf("changed %d\n", *(volatile unsigned char *)t != 0x33); return 0; }
    draws = atoi(argv[3]);
    for (which = 0; which < 2; ++which) {
        for (k = 0; k < draws; ++k) {
            unsigned char bio[0x40];
            memset(bio, 0xEE, sizeof bio);
            *(int *)(bio + 4) = which;
            ((set_name_fn)f)(bio, NULL, -1);
            if (bio[0x10 + 25] != 0xEE || *(int *)(bio + 4) != which) { printf("overrun\n"); return 7; }
            printf("%s %s\n", which ? "female" : "male", (char *)bio + 0x10);
        }
    }
    for (k = 0; k < last_count(); ++k) printf("last %s\n", last_name(k));
    return last_name(last_count()) == NULL && last_name(-1) == NULL ? 0 : 8;
}
