// family_stats_harness.exe -- runs family_stats.h, the very code the Family Statistics DLL ships (vf1stats.dll,
// vf2stats_b200.dll), on a test's files (tests/test_family_statistics.py, tests/test_b200_family_statistics.py).
// Not shipped. Shared, word for word, by the Virtual Families 1 and 2 patchers.
//
//   family_stats_harness save <slot folder> <people file> <game> <save slot> <generation> <family> <when>
//       prints the FsAfterSave result (FS_WRITTEN 1, FS_NEW_FAMILY 2, FS_LOCKED 3, FS_FAILED 4, FS_TEXT_KEPT 5)
//   family_stats_harness same <people file> <people file>
//       prints 1 (the same family) or 0
//   family_stats_harness fp <sex> <head> <body>
//       prints the fingerprint, 8 hex digits
//
// A people file is UTF-8, one person a line: <slot><TAB><fingerprint hex><TAB><age><TAB><name>.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "family_stats.h"

static FsPerson People[2][kFsMaxPeople];

static int ReadPeople(const char *path, FsPerson *out) {
    FILE *f = 0;
    if (fopen_s(&f, path, "rb") != 0 || !f) return -1;
    char line[512];
    int n = 0;
    while (n < (int)kFsMaxPeople && fgets(line, sizeof(line), f)) {
        size_t len = strlen(line);
        while (len && (line[len - 1] == '\n' || line[len - 1] == '\r')) line[--len] = 0;
        if (!len) continue;
        char *a = line, *b = strchr(a, '\t'), *c = b ? strchr(b + 1, '\t') : 0, *d = c ? strchr(c + 1, '\t') : 0;
        if (!d) break;
        *b = *c = *d = 0;
        FsPerson &p = out[n++];
        p.slot = atoi(a);
        p.fp = (unsigned)strtoul(b + 1, 0, 16);
        p.age = atoi(c + 1);
        strncpy_s(p.name, sizeof(p.name), d + 1, _TRUNCATE);
    }
    fclose(f);
    return n;
}

int main(int argc, char **argv) {
    if (argc == 5 && strcmp(argv[1], "fp") == 0) {
        printf("%08X\n", FsFingerprint(atoi(argv[2]), atoi(argv[3]), atoi(argv[4])));
        return 0;
    }
    if (argc == 4 && strcmp(argv[1], "same") == 0) {
        int a = ReadPeople(argv[2], People[0]), b = ReadPeople(argv[3], People[1]);
        if (a < 0 || b < 0) return 2;
        printf("%d\n", FsSameFamily(People[0], a, People[1], b) ? 1 : 0);
        return 0;
    }
    if (argc == 9 && strcmp(argv[1], "save") == 0) {
        int n = ReadPeople(argv[3], People[0]);
        if (n < 0) return 2;
        FsLive live;
        live.game = atoi(argv[4]);
        live.saveSlot = atoi(argv[5]);
        live.generation = atoi(argv[6]);
        live.family = argv[7];
        live.people = People[0];
        live.count = n;
        live.when = argv[8];
        printf("%d\n", FsAfterSave(argv[2], live));
        return 0;
    }
    fprintf(stderr, "usage: see the top of family_stats_harness.cpp\n");
    return 2;
}
