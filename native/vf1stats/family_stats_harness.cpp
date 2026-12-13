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
//   family_stats_harness script <script file>
//       several saves and log changes in one process (see Script below)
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

static bool CopyWhole(const char *from, const char *to, const char *mode) {
    FILE *in = 0, *out = 0;
    if (fopen_s(&in, from, "rb") != 0 || !in) return false;
    if (fopen_s(&out, to, mode) != 0 || !out) { fclose(in); return false; }
    char buf[65536];
    size_t n;
    while ((n = fread(buf, 1, sizeof(buf), in)) > 0) fwrite(buf, 1, n, out);
    fclose(in);
    fclose(out);
    return true;
}

// Several steps in ONE process, so the walk kept between saves is used as in the game. A script line, TAB-separated:
//   save <slot folder> <people file> <game> <save slot> <generation> <family> <when> <copy prefix>
//       FsAfterSave, its result printed; then the two Statistics files are copied to <copy prefix>.dat / .txt
//   put <file> <log file>        the log file written anew with the file's bytes (as another program would)
//   append <file> <log file>     the file's bytes appended to the log file (as the log's writer does)
//   delete <log file>
//   forge <file> <log file>      the file's bytes (the same length) over the log file's, its last-write time kept
// Before each put, append or delete the harness waits 20 ms, so the file's last-write time moves.
static int Script(const char *path) {
    FILE *f = 0;
    if (fopen_s(&f, path, "rb") != 0 || !f) return 2;
    static char line[8192];
    while (fgets(line, sizeof(line), f)) {
        size_t len = strlen(line);
        while (len && (line[len - 1] == '\n' || line[len - 1] == '\r')) line[--len] = 0;
        if (!len) continue;
        char *arg[10] = {};
        int n = 0;
        for (char *p = line; p && n < 10;) {
            arg[n++] = p;
            p = strchr(p, '\t');
            if (p) *p++ = 0;
        }
        if (n == 9 && strcmp(arg[0], "save") == 0) {
            int count = ReadPeople(arg[2], People[0]);
            if (count < 0) return 2;
            FsLive live;
            live.game = atoi(arg[3]);
            live.saveSlot = atoi(arg[4]);
            live.generation = atoi(arg[5]);
            live.family = arg[6];
            live.people = People[0];
            live.count = count;
            live.when = arg[7];
            printf("%d\n", FsAfterSave(arg[1], live));
            const char *names[2] = { "Family Statistics.dat", "Family Statistics.txt" };
            const char *ext[2] = { ".dat", ".txt" };
            for (int k = 0; k < 2; ++k) {
                char from[1024], to[1024];
                sprintf_s(from, "%s\\Statistics\\%s", arg[1], names[k]);
                sprintf_s(to, "%s%s", arg[8], ext[k]);
                CopyWhole(from, to, "wb");
            }
        } else if (n == 3 && (strcmp(arg[0], "put") == 0 || strcmp(arg[0], "append") == 0)) {
            Sleep(20);
            if (!CopyWhole(arg[1], arg[2], arg[0][0] == 'p' ? "wb" : "ab")) return 2;
        } else if (n == 3 && strcmp(arg[0], "forge") == 0) {
            // the log file's bytes replaced, its size and last-write time kept: proves a kept walk is used
            WIN32_FILE_ATTRIBUTE_DATA was;
            if (!GetFileAttributesExA(arg[2], GetFileExInfoStandard, &was) || !CopyWhole(arg[1], arg[2], "r+b")) return 2;
            HANDLE h = CreateFileA(arg[2], FILE_WRITE_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
            if (h == INVALID_HANDLE_VALUE) return 2;
            BOOL ok = SetFileTime(h, 0, 0, &was.ftLastWriteTime);
            CloseHandle(h);
            if (!ok) return 2;
        } else if (n == 2 && strcmp(arg[0], "delete") == 0) {
            Sleep(20);
            DeleteFileA(arg[1]);
        } else if (n) {
            return 2;
        }
    }
    fclose(f);
    return 0;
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
    if (argc == 3 && strcmp(argv[1], "script") == 0) return Script(argv[2]);
    fprintf(stderr, "usage: see the top of family_stats_harness.cpp\n");
    return 2;
}
