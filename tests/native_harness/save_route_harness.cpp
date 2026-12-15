// The per-save router (native/common/save_route.h) run on the real file system, for tests/test_native_save_route.py.
//
//   save_route_harness route <save file> <kind> <ext>   prints the answer, one field per line:
//                                                        own, path, folder, parent, older, olderFolder, olderParent, link
//   save_route_harness note <save file> <kind> <ext>    the same, then the writer's log line (vf1_route_note) is
//                                                        appended to save_route_harness.log beside this program
//
// The arguments are the ANSI strings the DLLs build (the game's own paths are ANSI). Exit code 2: the router refused.
#include "../../native/common/save_route.h"
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc != 5 || (strcmp(argv[1], "route") != 0 && strcmp(argv[1], "note") != 0)) {
        fprintf(stderr, "usage: save_route_harness route|note <save file> <kind> <ext>\n");
        return 1;
    }
    static Vf1Route r;
    if (!vf1_route_sidecar(&r, argv[2], argv[3], argv[4])) return 2;
    printf("%d\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n", r.own, r.path, r.folder, r.parent, r.older, r.olderFolder,
           r.olderParent, r.link);
    if (strcmp(argv[1], "note") == 0) vf1_route_note(&r);
    return 0;
}
