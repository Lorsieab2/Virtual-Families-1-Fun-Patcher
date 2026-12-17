/* save_folder.h -- the one native answer, for this patcher's own DLLs, to "where does this copy of Virtual Families
   keep its saves": "<Documents>\LDW\<the exe's name cut at its FIRST dot>", as the game's MakePath (0x402FC0) builds
   it.

   Custom Save Folder (the owner, 2026-12-11; the same approach as every patcher's): with a folder picked for this
   copy, "VF1 Save Folder.dll" (native/vvfp_save_folder, the Virtual Villagers patcher's companion byte for byte) is
   started first and makes that folder stand in for Documents in every Documents lookup of the process
   (SHGetSpecialFolderPath, SHGetFolderPath, SHGetKnownFolderPath ...). So asking Windows for Documents here gives the
   picked folder too, and the game and every DLL agree. Nothing here reads the choice.

   The name is cut at the FIRST dot, as the game cuts it: "Virtual Families - Modded 1.5.exe" saves in
   "...\LDW\Virtual Families - Modded 1". */
#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shlobj.h>

#ifdef VF1_TEST_DOCUMENTS_ROOT
/* TEST HARNESS BUILDS ONLY. The tests compile every native harness with /DVF1_TEST_DOCUMENTS_ROOT (tests/*.py); no
   native\build*.bat defines it, so the shipped DLLs are built exactly as without this block. In a harness:
   * Documents is the folder the VF1_TEST_DOCUMENTS_ROOT environment variable names (tests/conftest.py gives each test
     a fresh one under its tmp folder); with none named there is no Documents at all, never the real one instead.
   * Every real Documents lookup written below this header in the harness is trapped: it prints that it ran and ends
     the process at once with exit code 0x7D0C, before Windows is asked (tests/test_documents_seam.py). */
#define VF_TEST_REAL_DOCUMENTS_EXIT 0x7D0C
static __inline void vf_test_real_documents_lookup(int which) {
    static const char said[] = "VF1_TEST_DOCUMENTS_ROOT: a real Documents lookup was called in a test harness (trap ";
    static const char end[] = "); the harness ends here\r\n";
    char digit = (char)('0' + which);
    DWORD written;
    HANDLE err = GetStdHandle(STD_ERROR_HANDLE);
    WriteFile(err, said, (DWORD)(sizeof said - 1), &written, NULL);
    WriteFile(err, &digit, 1, &written, NULL);
    WriteFile(err, end, (DWORD)(sizeof end - 1), &written, NULL);
    ExitProcess(VF_TEST_REAL_DOCUMENTS_EXIT);
}
#define VF_TEST_TRAP_(which, result) (vf_test_real_documents_lookup(which), (result))
#define SHGetSpecialFolderPathW(a, b, c, d) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                             VF_TEST_TRAP_(1, FALSE))
#define SHGetSpecialFolderPathA(a, b, c, d) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                             VF_TEST_TRAP_(2, FALSE))
#define SHGetFolderPathW(a, b, c, d, e) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                         (void)sizeof(e), VF_TEST_TRAP_(3, E_FAIL))
#define SHGetFolderPathA(a, b, c, d, e) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                         (void)sizeof(e), VF_TEST_TRAP_(4, E_FAIL))
#define SHGetKnownFolderPath(a, b, c, d) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                          VF_TEST_TRAP_(5, E_FAIL))
#define SHGetKnownFolderIDList(a, b, c, d) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                            VF_TEST_TRAP_(6, E_FAIL))
#define SHGetFolderLocation(a, b, c, d, e) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), (void)sizeof(d), \
                                            (void)sizeof(e), VF_TEST_TRAP_(7, E_FAIL))
#define SHGetSpecialFolderLocation(a, b, c) ((void)sizeof(a), (void)sizeof(b), (void)sizeof(c), \
                                             VF_TEST_TRAP_(8, E_FAIL))

/* The harness's Documents: the folder VF1_TEST_DOCUMENTS_ROOT names (made, as SHGetSpecialFolderPathW(..., TRUE)
   makes Documents), or 0 when none is named. */
static __inline int vf_test_documents_w(wchar_t *docs) {
    DWORD n = GetEnvironmentVariableW(L"VF1_TEST_DOCUMENTS_ROOT", docs, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) {
        return 0;
    }
    CreateDirectoryW(docs, NULL);
    return 1;
}
#endif

/* The game's name: this process's executable file name, cut at its FIRST dot (the game's MakePath). */
static __inline int vf_save_exe_stem(wchar_t *out, int cap) {
    wchar_t exe[MAX_PATH];
    const wchar_t *name = exe;
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH);
    int i, k = 0;
    if (n == 0 || n >= MAX_PATH) {
        return 0;
    }
    for (i = 0; exe[i] != 0; ++i) {
        if (exe[i] == L'\\' || exe[i] == L'/') {
            name = exe + i + 1;
        }
    }
    for (i = 0; name[i] != 0 && name[i] != L'.'; ++i) {
        if (k + 1 >= cap) {
            return 0;
        }
        out[k++] = name[i];
    }
    out[k] = 0;
    return k > 0;
}

/* This copy's save folder, "<Documents>\LDW\<the game's name>", the folder the game itself saves in. Made (with LDW)
   when `make`. 0 when it cannot be told or does not fit in `cap`. */
static __inline int vf_save_folder_w(wchar_t *out, int cap, int make) {
    wchar_t docs[MAX_PATH], stem[MAX_PATH];
    int nd, ns, i;
#ifdef VF1_TEST_DOCUMENTS_ROOT
    if (!vf_test_documents_w(docs) || !vf_save_exe_stem(stem, MAX_PATH)) {
        return 0;
    }
#else
    if (!SHGetSpecialFolderPathW(NULL, docs, CSIDL_PERSONAL, TRUE) || !vf_save_exe_stem(stem, MAX_PATH)) {
        return 0;
    }
#endif
    nd = lstrlenW(docs);
    ns = lstrlenW(stem);
    while (nd > 3 && docs[nd - 1] == L'\\') {
        docs[--nd] = 0;
    }
    if (nd + (docs[nd - 1] == L'\\' ? 0 : 1) + 4 + ns + 1 > cap) {
        return 0;
    }
    lstrcpyW(out, docs);
    if (out[nd - 1] != L'\\') {
        out[nd++] = L'\\';
        out[nd] = 0;
    }
    lstrcpyW(out + nd, L"LDW");
    if (make) {
        CreateDirectoryW(out, NULL);
    }
    i = nd + 3;
    out[i++] = L'\\';
    lstrcpyW(out + i, stem);
    if (make) {
        CreateDirectoryW(out, NULL);
    }
    return 1;
}
