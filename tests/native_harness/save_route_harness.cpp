// The per-save router (native/common/save_route.h) run on the real file system, for tests/test_native_save_route.py.
//
//   save_route_harness route <save file> <kind> <ext>   prints the answer, one field per line:
//                                                        own, path, folder, parent, older, olderFolder, olderParent, link
//   save_route_harness note <save file> <kind> <ext>    the same, then the writer's log line (vf1_route_note) is
//                                                        appended to save_route_harness.log beside this program
//   save_route_harness helper <save file> <kind> <ext> <suffix>
//                                                        the same, then two more lines: the place of the file's helper
//                                                        file (its name plus <suffix>: vf1_route_helper) and the link
//                                                        found on the way to it, or an empty line; then the helper's
//                                                        writer's log line (vf1_route_note_at) is appended to the log
//   save_route_harness file <path>                       a file with one long place (vf1_route_file): the same fields
//   save_route_harness wide <hex>                        where vf1_route_place_w puts the wide path spelled as its
//                                                        UTF-16 letters' hex digits, or "LOST" (no ANSI spelling)
//   save_route_harness keeps <name>                      1 when a slot's wipe leaves this short name alone, else 0
//   save_route_harness aside                             one line on stdin, "<file><tab><aside name>": the DLLs'
//                                                        set-aside rename, MoveFileExA(file, aside name, 0); prints
//                                                        "moved", or "kept <Windows' error>" after the line of
//                                                        vf1_route_aside_failed is appended to the log
//   save_route_harness asideerror <file> <error>         that line for this error number, appended to the log
//   save_route_harness earlieraside                      "aside" for an earlier family's file: the line of
//                                                        vf1_route_earlier_aside_failed when the rename fails
//   save_route_harness earliererror <file> <error>       that line for this error number, appended to the log
//
// The arguments are the ANSI strings the DLLs build (the game's own paths are ANSI). Exit code 2: the router refused.
#include "../../native/common/save_route.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    int earlier = argc == 2 && strcmp(argv[1], "earlieraside") == 0;
    if (argc == 2 && (earlier || strcmp(argv[1], "aside") == 0)) {
        static char line[2 * VF1_ROUTE_CAP];
        char *name;
        if (!fgets(line, sizeof line, stdin)) return 1;
        line[strcspn(line, "\r\n")] = 0;
        name = strchr(line, '\t');
        if (!name) return 1;
        *name++ = 0;
        if (MoveFileExA(line, name, 0)) {
            printf("moved\n");
        } else {
            DWORD error = GetLastError();
            if (earlier) vf1_route_earlier_aside_failed(line, error);
            else vf1_route_aside_failed(line, error);
            printf("kept %lu\n", error);
        }
        return 0;
    }
    if (argc == 4 && strcmp(argv[1], "asideerror") == 0) {
        vf1_route_aside_failed(argv[2], (DWORD)strtoul(argv[3], 0, 10));
        return 0;
    }
    if (argc == 4 && strcmp(argv[1], "earliererror") == 0) {
        vf1_route_earlier_aside_failed(argv[2], (DWORD)strtoul(argv[3], 0, 10));
        return 0;
    }
    if (argc == 3 && strcmp(argv[1], "keeps") == 0) {
        printf("%d\n", vf1_route_wipe_keeps(argv[2]));
        return 0;
    }
    if (argc == 3 && strcmp(argv[1], "file") == 0) {
        static Vf1Route f;
        static char again[VF1_ROUTE_CAP];
        static wchar_t wide[VF1_ROUTE_CAP];
        if (!vf1_route_file(&f, argv[2])) return 2;
        printf("%d\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n", f.own, f.path, f.folder, f.parent, f.older, f.olderFolder,
               f.olderParent, f.link);
        strcpy_s(again, sizeof again, argv[2]);
        vf1_route_place(again, sizeof again);                       // the two in-place forms give the same place
        MultiByteToWideChar(CP_ACP, 0, argv[2], -1, wide, VF1_ROUTE_CAP);
        vf1_route_place_w(wide, VF1_ROUTE_CAP);
        static char narrow[VF1_ROUTE_CAP];
        WideCharToMultiByte(CP_ACP, 0, wide, -1, narrow, sizeof narrow, 0, 0);
        return strcmp(again, f.path) == 0 && strcmp(narrow, f.path) == 0 ? 0 : 3;
    }
    if (argc == 3 && strcmp(argv[1], "wide") == 0) {
        static wchar_t wide[VF1_ROUTE_CAP];
        static char narrow[VF1_ROUTE_CAP];
        const char *hex = argv[2];
        int n = 0;
        BOOL lost = FALSE;
        for (; n + 1 < VF1_ROUTE_CAP && hex[4 * n]; ++n) {
            char digits[5] = { hex[4 * n], hex[4 * n + 1], hex[4 * n + 2], hex[4 * n + 3], 0 };
            wide[n] = (wchar_t)strtoul(digits, 0, 16);
        }
        wide[n] = 0;
        vf1_route_place_w(wide, VF1_ROUTE_CAP);
        WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, wide, -1, narrow, sizeof narrow, 0, &lost);
        printf("%s\n", lost ? "LOST" : narrow);
        return 0;
    }
    int helper = argc == 6 && strcmp(argv[1], "helper") == 0;
    if (!helper && (argc != 5 || (strcmp(argv[1], "route") != 0 && strcmp(argv[1], "note") != 0))) {
        fprintf(stderr, "usage: save_route_harness route|note <save file> <kind> <ext>\n"
                        "       save_route_harness helper <save file> <kind> <ext> <suffix>\n");
        return 1;
    }
    static Vf1Route r;
    static char place[VF1_ROUTE_CAP + 32], link[VF1_ROUTE_CAP + 32];
    if (!vf1_route_sidecar(&r, argv[2], argv[3], argv[4])) return 2;
    printf("%d\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n", r.own, r.path, r.folder, r.parent, r.older, r.olderFolder,
           r.olderParent, r.link);
    if (helper) {
        if (!vf1_route_helper(&r, argv[5], place, sizeof place, link, sizeof link)) return 2;
        printf("%s\n%s\n", place, link);
        vf1_route_note_at(link, place);
    }
    if (strcmp(argv[1], "note") == 0) vf1_route_note(&r);
    return 0;
}
