// vf1numbers.dll -- "Number Duplicate Names Automatically", the Virtual Families 1 Fun Patcher's companion for one
// feature. One feature, one DLL: the numbering and the save's Number Names file (number_names.h, word for word the
// Virtual Families 2 patcher's), a port of the Virtual Villagers Fun Patcher's "VVFP Number Names.dll"
// (native/vvfp_number_names/vvfp_number_names.c). See docs/NUMBER_NAMES.md.
//
// It holds NO game address and installs no hook of its own, as the Virtual Villagers patcher's: the DLL that names a
// baby, Family Members Have Last Names' vf1last.dll, loads this file when settings.ini says [Patches]
// NumberNamesAutomatically=1 and, right after a baby's last name is given (at the conception, before the Family
// History log, Skin Tones or anything else sees the name), asks it for the baby's number (VF1Numbers_Next), writes the
// numbered name into the game itself, and tells this DLL the number it gave (VF1Numbers_Given). Names cross in UTF-8
// (vf1last.dll converts the game's stored bytes); the file is
//   <save folder>\Virtual Families 1 Patcher\Save <N>\Data\Number Names\Virtual Families 1 Number Names - Save <N>.dat

#define NN_HEADER "VF1 NUMBER NAMES v1"
#include "number_names.h"

struct NumbersStatus {
    unsigned magic;        // 'VF1N'
    unsigned version;
    unsigned asked;        // babies asked about this session
    unsigned numbered;     // numbers given (VF1Numbers_Given that wrote the file, or had no file to write)
    unsigned written;      // "used" lines written
};
extern "C" __declspec(dllexport) volatile NumbersStatus VF1Numbers_Status = { 0x4E314656u, 1u, 0, 0, 0 };

// The number the baby `name` takes (2..3999), or 0 to keep the name (NnNext). `file`: the save's Number Names file,
// 0 when the save is not known; `living`: the whole names of everyone else at home (UTF-8).
extern "C" __declspec(dllexport) int __cdecl VF1Numbers_Next(const char *file, const char *name,
                                                             const char *const *living, int count) {
    ++VF1Numbers_Status.asked;
    if (count < 0 || count > 1000) return 0;
    return NnNext(file, name, living, count);
}

// `number` in Roman numerals into out (`cap` bytes, at least 16); its length, 0 when it cannot be written.
extern "C" __declspec(dllexport) int __cdecl VF1Numbers_Numeral(int number, char *out, int cap) {
    if (!out || cap < 16) return 0;
    return (int)NnRoman(number, out);
}

// The baby once called `name` (UTF-8, without the number) was given `number`: kept in the save's file, so it is
// never given again. 1 when the file was written.
extern "C" __declspec(dllexport) int __cdecl VF1Numbers_Given(const char *file, const char *name, int number) {
    ++VF1Numbers_Status.numbered;
    if (!NnGiven(file, name, number)) return 0;
    ++VF1Numbers_Status.written;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
