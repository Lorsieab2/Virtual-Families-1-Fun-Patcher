// vf1stats.dll -- "Family Statistics", the Virtual Families 1 Fun Patcher's companion for one feature. One feature,
// one DLL: the counting, the same-family rules and the files (family_stats.h, word for word the Virtual Families 2
// patcher's). It holds NO game address and installs no hook of its own: the Family History log's DLL (vf1logs.dll),
// which already reads the family from the game, loads this file when settings.ini says [Patches]
// FamilyStatistics=1, chains theGameState's Save vtable slot, and after each successful save of slot 1..5 hands
// over the living family (FsLive) and the slot folder. See docs/FAMILY_STATISTICS.md.

#include "family_stats.h"

struct StatsStatus {
    unsigned magic;        // 'VF1S'
    unsigned version;
    unsigned saves;        // saves handed over this session
    unsigned last;         // the last FS_* result
};
extern "C" __declspec(dllexport) volatile StatsStatus VF1Stats_Status = { 0x53314656u, 1u, 0, 0 };

extern "C" __declspec(dllexport) int __cdecl VF1Stats_AfterSave(const char *root, const FsLive *live) {
    if (!root || !root[0] || !live || live->game != 1 || live->saveSlot < 1 || live->saveSlot > 5) return FS_FAILED;
    int r = FsAfterSave(root, *live);
    ++VF1Stats_Status.saves;
    VF1Stats_Status.last = (unsigned)r;
    return r;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
