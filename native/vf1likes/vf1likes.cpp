// vf1likes.dll -- Custom Stuff: Your Own Likes and Dislikes, a companion DLL for Virtual Families 1. One feature, one
// DLL. The rule, the player's list, who has which word and the hooks are shared/custom_likes.h's; vf1fun.dll loads this
// one while the CustomLikes setting is on. With an empty list, people who have a word already still show it.
//
// Virtual Families 1 is not relocated: every address here is fixed, and the bytes at each are checked before anything is
// written. The words that stand in for a cosmetic one are asked for by no code of the game or of this patcher (the
// Contains calls, the action table InitAI 0x482120 fills): tests/test_custom_likes.py.
#pragma warning(disable : 4505)
#define LOOKS_WORDS 4                            // likes and dislikes a new person can have: 2 + 2
#include "../vf1looks/looks_common.h"
#include "../shared/install_sites.h"

#define CL_LIKES 0x13620u
#define CL_DISLIKES 0x1362Cu
#define CL_GAME_WORDS 107
#define CL_CARRIERS { 8, 11, 16, 17, 18, 19, 20, 46, 50, 53, 61, 62 }
#include "../shared/custom_likes.h"

static HINSTANCE gSelf;
static bool gInstalled;

static bool FindSites(ClSites &s) {
    static const unsigned char kEntry[5] = { 0x51, 0x53, 0x55, 0x56, 0x57 };           // both routines' first 5
    s.likesText = 0x481E20;
    s.dislikesText = 0x481420;
    s.entry = 5;
    memcpy(s.stock, kEntry, sizeof kEntry);
    s.pickCall = 0x485093;                       // in CVillager::Init, after the likes' own (0x485087)
    s.pickRoutine = 0x4814F0;
    s.twinCall = 0x48B373;                       // in the villager manager's twin routine, 0x48B350
    s.twinRoutine = 0x485310;                    // CVillager::InitTwin
    s.bounds[0] = 0x481F40;
    s.bounds[1] = 0x481520;
    static const unsigned char kLikes[5] = { 0x68, 0x5B, 0x04, 0, 0 }, kDislikes[5] = { 0x68, 0x5C, 0x04, 0, 0 };
    return vvfp_site_holds(s.likesText + 5, kLikes, 5) && vvfp_site_holds(s.dislikesText + 5, kDislikes, 5);
}

extern "C" __declspec(dllexport) int __cdecl VF1Likes_Startup() {
    if (gInstalled) return 1;
    ClSites sites;
    ClReadList(gSelf);
    if (!LooksResolve() || !FindSites(sites) || !ClInstall(sites)) return 0;
    gInstalled = true;
    if (!InstallRenameHooks()) OutputDebugStringA("vf1likes: a new name is followed by the look alone\n");
    StartTick();
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        gSelf = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
