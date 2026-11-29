// family_stats_live.h -- what a Family History companion hands the Family Statistics DLL at the game's save
// (family_stats.h). Shared, word for word, by the Virtual Families 1 and 2 patchers. Plain data: no game address.
#pragma once

struct FsPerson {
    int slot;              // household slot 0..29 (a slot never moves while the person lives)
    unsigned fp;           // what a rename does not change (FsFingerprint of sex, head, body); 0 = nothing
    int age;               // in years
    char name[3604];       // the whole name, in UTF-8, as the Family History log writes it (a name of up to
                           // 1,200 stored bytes, each at most three UTF-8 bytes)
};

struct FsLive {
    int game;              // 1 Virtual Families 1, 2 Virtual Families 2
    int saveSlot;          // 1..5
    int generation;        // the Family Tree's current generation, as the log writes "Generation:"
    const char *family;    // the family's name as the log's header writes it (UTF-8)
    const FsPerson *people;
    int count;             // living family members at home (0..30)
    const char *when;      // "YYYY-MM-DD HH:MM:SS", the time of the save
};

// The fingerprint of a person: sex, head and body (what renaming does not change), FNV-1a. Never 0.
inline unsigned FsFnv(unsigned h, int v) {
    for (int k = 0; k < 4; ++k) { h ^= (unsigned)(v >> (8 * k)) & 0xFFu; h *= 16777619u; }
    return h;
}
inline unsigned FsFingerprint(int sex, int head, int body) {
    unsigned h = FsFnv(FsFnv(FsFnv(2166136261u, sex), head), body);
    return h ? h : 1u;
}

// The Family Statistics DLL's one export: after the game saved slot live->saveSlot, for the slot folder `root`
// ("<save folder>\Virtual Families <1|2> Patcher\Save <N>"). Returns an FS_* result (family_stats.h).
typedef int (__cdecl *FsAfterSaveFn)(const char *root, const FsLive *live);
