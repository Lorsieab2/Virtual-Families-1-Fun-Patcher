/* vf1custom.dll -- Custom Stuff: Your Own Names. The player's own first names join the game's list wherever the game
   names someone from it, and vf1last.dll (Family Members Have Last Names) adds the player's last names to its own.
   The rule, the lists and the hook are native/shared/custom_names.h's. vf1fun.dll starts it while the CustomNames
   setting is on. With empty lists nothing of the game is changed. */
#include "../shared/custom_names.h"

static HINSTANCE self_module;
static volatile int vf1_custom_status;      /* 0 not started, 1 no lists, 2 another executable, 3 installed */

/* CVillagerBio::SetRandomName: the roll (push 151), and the two list branches' common tail to the function's end. */
static const unsigned char roll[] = { 0x56, 0x57, 0x68, 0x97, 0x00, 0x00, 0x00, 0x8B, 0xF1, 0xE8 };
static const unsigned char tail[] = {
    0x33, 0xC9, 0x33, 0xC0, 0x33, 0xD2, 0x39, 0x4E, 0x08, 0x7E, 0x15, 0x53, 0x8B, 0x5E, 0x08, 0x80, 0x3C, 0x38, 0x2C,
    0x75, 0x03, 0x83, 0xC1, 0x01, 0x83, 0xC0, 0x01, 0x3B, 0xCB, 0x7C, 0xF0, 0x5B, 0x8D, 0x0C, 0x38, 0x8A, 0x01, 0x3C,
    0x2C, 0x74, 0x10, 0x83, 0xC1, 0x01, 0x88, 0x44, 0x16, 0x10, 0x8A, 0x01, 0x83, 0xC2, 0x01, 0x3C, 0x2C, 0x75, 0xF0,
    0x5F, 0xC6, 0x44, 0x32, 0x10, 0x00, 0x5E, 0xC2, 0x04, 0x00 };
static const unsigned char out[] = { 0x5F, 0x5E, 0xC2, 0x04, 0x00 };
#define VA_ROUTINE 0x4896F0u
#define VA_TAIL 0x489788u
#define VA_OUT 0x48974Du                    /* the syllable branch's own pop edi; pop esi; ret 4 */

static int unicode_text(void) {
    return GetModuleHandleW(L"vf1text.dll") != NULL || GetModuleHandleW(L"vf1font.dll") != NULL;
}

__declspec(dllexport) int __cdecl VF1Custom_Status(void) { return vf1_custom_status; }
__declspec(dllexport) int __cdecl CustomNames_LastCount(void) { return cn_count[CN_LAST]; }
__declspec(dllexport) const char *__cdecl CustomNames_LastName(int i) {
    return i >= 0 && i < cn_count[CN_LAST] ? cn_names[CN_LAST][i].text : NULL;
}

/* 1 when there is something to add and it was added. */
__declspec(dllexport) int __cdecl VF1Custom_Startup(void) {
    static const struct cn_site site = { VA_ROUTINE + 2, VA_TAIL, VA_OUT, { 0x33, 0xC9, 0x33, 0xC0, 0x33, 0xD2 },
                                         0x56 /* push esi */ };
    wchar_t folder[MAX_PATH];
    if (vf1_custom_status) return vf1_custom_status == 3;
    vf1_custom_status = 1;
    if (!cn_folder(self_module, folder)) return 0;
    cn_unicode = unicode_text;
    cn_read_lists(folder);
    if (cn_count[CN_MALE] + cn_count[CN_FEMALE] == 0) return cn_count[CN_LAST] != 0;
    vf1_custom_status = 2;
    if (!vvfp_site_holds(VA_ROUTINE, roll, sizeof roll) || !vvfp_site_holds(VA_TAIL, tail, sizeof tail)
        || !vvfp_site_holds(VA_OUT, out, sizeof out) || !cn_install(&site)) {
        return 0;
    }
    vf1_custom_status = 3;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        self_module = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
