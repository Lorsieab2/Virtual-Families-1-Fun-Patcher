// vf1last.dll -- "Family Members Have Last Names", the Virtual Families 1 Fun Patcher's companion for one feature.
// One feature, one DLL. The Virtual Villagers Fun Patcher's "Villagers Have Last Names" (its
// native/vvfp_last_names/vvfp_last_names.c and src/vv_last_names.py) ported to Virtual Families 1 (docs/LAST_NAMES.md).
//
// WHAT IT DOES (the owner's decisions, 2026-11-28, as in the Virtual Villagers patcher):
//   * a baby born into the family gets the family's last name by the rule: the family's rule (From the father, the
//     default; From the mother; 50:50; Random from ever-used names), or a parent's own rule, which always wins (one
//     parent's own; both parents' when they agree; a fresh fair coin for each child when they disagree). An own rule
//     may also be "Random from the list". "From the father" and "From the mother" never give the other parent's: a
//     parent the rule names who is known but has no last name gives none; a father the game does not know (no
//     other parent in the record with the looks the step passes) leaves the mother's, as the Virtual Families 2
//     patcher's. 50:50 gives the other parent's when the one the coin picked has none.
//   * the founder of a family (the new-family adoption, a family after Evict Family, Adopt New Person) gets the family
//     name, the name typed for the family (Virtual Families 1 has one; Virtual Families 2, which has none, gives a
//     founder a name from the list);
//   * an adopted child (The Little Visitor, Adopt Outside Child; the owner, 2026-12-03) takes the family's last name:
//     the one a baby of the current generation's couple would take by the same rules, or, when that gives none (no
//     couple yet, or the parent the rule names has none), the family's name, the name typed for the family;
//   * a married-in spouse arrives with a last name drawn at random from the list (the owner's list and the Virtual
//     Villagers games' last names, patcher/vf1_last_names.POOL), every name that fits equally likely among those
//     nobody at home carries and that are not the family's name (the Virtual Villagers patcher's arrivals: "one no
//     living villager has"); any name that fits once every one is taken (FromPoolFresh);
//   * a name that already has more than one word (a name the player typed with a last name), and a short form whose
//     whole name is not known here, are kept as they are;
//   * the last name is added only when the whole name fits: the 18 bytes the game keeps of a name typed in its own
//     boxes (GetText(.., 0x13); the stock Details screen copies its box back into the name when it closes, so a
//     longer name would be cut there without a Unicode setting), or, with Render
//     Unicode with In-Game Fonts or Use Unicode Font on, the one name limit (1,200 bytes), the save then keeping the
//     short form and the Names file the whole name (vf1text.dll's VF1Text_StoreName);
//   * the rules live in the save's Last Names file, written by the patcher's Last Names window (patcher/
//     vf1_last_names.py): "<save folder>\Virtual Families 1 Patcher Data\Last Names\Virtual Families<N>.ldw.dat",
//     UTF-8 text: "VF1 LAST NAMES v1", then "rule<TAB><rule>", "person<TAB><name><TAB><head><TAB><body><TAB><M|F>
//     <TAB><rule>" (a person's own rule, by the whole name, head, body and sex) and "used<TAB><last name>" (every
//     last name the family has ever used; only ever added to), the Virtual Families 2 patcher's records. This DLL
//     adds a "used" line for each last name it gives (through a temporary file, moved over the old one); a file whose
//     first line is not the header is never touched. A new family in the slot (a new game, Start Over, after Evict
//     Family: the Family Tree is empty when its founder is adopted) moves the earlier family's file aside, to
//     "<file>.earlier-<k>.dat", never deleted, before anything is written for the new family;
//   * every random draw uses this DLL's own numbers: the game's GetRandom is never called, so the game draws exactly
//     as often as without the patch.
//
// WHERE (each call site's bytes are checked first; a call another companion already moved is chained). A last name is
// given as the person is made, before anything else (the Family Tree, the Family History log, Skin Tones) has seen
// their name, so every one of them sees the whole name:
//   0x48EBB2  the try-for-a-baby step -> CVillager::Impregnate 0x4864D0 (the only conception: the babies are made, and
//             put in the Family Tree, there): each baby, by the parents' rule; the father is the parent of the current
//             record whose head and body the step passes (0x48EB99..0x48EBA8)
//   0x4365A7  the adoption scene's candidate -> SpawnPeep 0x48BC60: the family name (a new family, a family after
//             Evict Family, Adopt New Person: the same screen)
//   0x4368C5  the adoption scene's accept -> StartFamilyTree 0x481E00 (vf1fun's AdoptStartFamilyTree when it is
//             there): the family name again for a founder whose name the player typed as one word
//   0x43845F  the dating scene's candidate -> SpawnPeep (vf1fun's CandidateSpawnWrapper when it is there): a random
//             last name
//   0x438337  the Marry button -> CFamilyTree::UpdateParents 0x4819C0: the spouse, a random last name again when the
//             player typed one word (vf1fun's same-sex wedding calls VF1Last_Give itself)
//   0x418812, 0x4188C2  The Little Visitor's adoption -> SpawnPeep (the only Random Events that bring someone): the
//             family's last name (GiveAdopted)
// vf1fun.dll loads this DLL (while the LastNames setting is on) after vf1kids.dll and BEFORE vf1logs.dll, vf1revive.dll
// and vf1skin.dll, which chain the same calls around it.
//
// NUMBER DUPLICATE NAMES AUTOMATICALLY (the NumberNamesAutomatically setting; docs/NUMBER_NAMES.md): while it is on,
// this DLL loads vf1numbers.dll from its own folder and, right after a baby's last name (the conception, and Spawn
// Child through VF1Last_Give), asks it for the baby's number: a baby named like a living family member takes the next
// number ("Chip Kenobi" is born "Chip Kenobi II"), written into the baby's name and its current Family Tree record
// as a last name is (PutName), before the Family History log, Skin Tones or anything else sees the name. The Virtual
// Villagers patcher's companion that names a baby calls its "VVFP Number Names.dll" at the same point, right after
// the last-name rule. A child 7 to 28 of Up to 28 Children (no record of their own) is numbered too, through
// CFamilyTree::ChangeName as its last name is (PutName): ChangeName finds no current record for them
// (FindPeepRecord 0x4817B0 gives 0) and returns before its pass over the previous generation (0x481C30), so only
// vf1kids.dll's hook, which keeps that child's own entry, sees the new name.
//
// A person already in the Family Tree's current record (the babies of a conception) has their record's name changed
// with their own (the record's name field, 0x19 bytes, as CFamilyTree::ChangeName 0x481C20 writes it, without its
// pass over the previous generation, which matches by name alone); a child 7 to 28 of Up to 28 Children (no record)
// goes through ChangeName itself, which vf1kids.dll follows.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "../vf1text/extenders.inc"     // VF1_NAME_BOX_BYTES, VF1_NAME_MARK
#include "../vf1text/text_rule.inc"     // the one text rule: stored bytes <-> code points
#pragma warning(disable: 4505)          // the rule's helpers this DLL has no use for (IsUtf8, Decode)
#include "vf1last_pool.h"               // GENERATED by scripts/build_vf1_last_names_pool.py
#include "../common/save_route.h"       // one folder per save: where the Last Names file is

struct LastStatus {
    unsigned magic;
    unsigned version;
    unsigned requested;
    unsigned installed;
    unsigned given;       // last names given this session
    unsigned kept;        // namings that kept their name (more than one word, or no room)
    unsigned lastHow;     // the last naming's kind (HOW_*)
    unsigned writes;      // "used" lines written
    unsigned numbered;    // babies numbered (Number Duplicate Names Automatically, vf1numbers.dll)
};
extern "C" __declspec(dllexport) volatile LastStatus VF1Last_Status = { 0x4C4E3146u, 1u, 0, 0, 0, 0, 0, 0, 0 };

enum { HOW_BORN = 1, HOW_SPOUSE = 2, HOW_ADOPTED = 3, HOW_FOUNDER = 4 };

// ---------------------------------------------------------------- the game (VF1 1.01.00, no ASLR)
static const unsigned GameStateInstance = 0x50025Cu;
static const unsigned GsSlot = 0x1B188u, GsFamilyName = 0x1B12Cu, GsReservedBaby = 0x1B120u;
static const unsigned MakePathVSlot = 0xCu;
static const unsigned VillagerManager = 0x5B8898u, VillagerArray = 0x14640u, VillagerStride = 0x145FCu;
static const unsigned VName = 0x2A44u, VGender = 0x2A38u, VHead = 0x2A60u, VBody = 0x2A64u, VPresent = 0x13574u;
static const unsigned VLeftHome = 0x13578u, VHealth = 0x2AE0u, VPregnant = 0x2AF8u, VSlot = 0x13538u;
static const unsigned VFatherHead = 0x2AD0u, VFatherBody = 0x2ACCu;
static const unsigned NameField = 0x19u;                // the game copies a name with at most 0x19 bytes
static const unsigned FieldRoom = 18u;                  // stored bytes a name may take: what GetText(.., 0x13) keeps
                                                        // (the Details screen's box, 0x44BCE1 / 0x44BDDE)
static const unsigned FamilyTree = 0x5AB908u, RecordSize = 0x6C8u, RecordBase = 0x6C4u, Generations30 = 30u;
static const unsigned RecParent1 = 4u, RecParent2 = 0xDCu, RecChildCount = 0x1B4u, RecChildren = 0x1B8u;
static const unsigned PeepSize = 0xD8u, PeepValid = 0x1Au, PeepGender = 0x1Cu, PeepHead = 0x20u, PeepBody = 0x24u;
static const unsigned PeepSlot = 0x28u;
static const unsigned Households = 30u;
static const unsigned ChangeNameFn = 0x481C20u;

struct CallHook { unsigned site; unsigned target; };
enum { CALL_CONCEPTION, CALL_ADOPT_CANDIDATE, CALL_FOUNDER, CALL_DATE_CANDIDATE, CALL_MARRY, CALL_VISITOR_1,
       CALL_VISITOR_2, CALL_COUNT };
static const CallHook Calls[CALL_COUNT] = {
    { 0x48EBB2u, 0x4864D0u },
    { 0x4365A7u, 0x48BC60u },
    { 0x4368C5u, 0x481E00u },
    { 0x43845Fu, 0x48BC60u },
    { 0x438337u, 0x4819C0u },
    { 0x418812u, 0x48BC60u },
    { 0x4188C2u, 0x48BC60u },
};
// The stock bytes around each call (the instructions that set it up and its E8), checked before anything is written.
// `call` is the offset of the pin's E8: the four bytes after it are the call's displacement, not compared (another
// companion may have moved it; Install then checks it reaches the stock function or a wrapper outside the executable).
struct Pin { unsigned va; unsigned len; unsigned call; unsigned char bytes[16]; };
static const Pin Pins[] = {
    { 0x48EBAEu, 9u, 4u, { 0x6A, 0x01, 0x8B, 0xCF, 0xE8 } },                            // push 1; mov ecx, edi; call
    { 0x4365A2u, 10u, 5u, { 0xB9, 0x98, 0x88, 0x5B, 0x00, 0xE8 } },                     // mov ecx, villagers; call
    { 0x4368C4u, 6u, 1u, { 0x56, 0xE8 } },                                              // push esi; call
    { 0x43845Cu, 8u, 3u, { 0x52, 0x6A, 0xFF, 0xE8 } },                                  // push edx; push -1; call
    { 0x438330u, 12u, 7u, { 0x57, 0x56, 0xB9, 0x08, 0xB9, 0x5A, 0x00, 0xE8 } },          // push edi; push esi;
                                                                                         // mov ecx, tree; call
    { 0x41880Du, 10u, 5u, { 0xB9, 0x98, 0x88, 0x5B, 0x00, 0xE8 } },                     // mov ecx, villagers; call
    { 0x4188BDu, 10u, 5u, { 0xB9, 0x98, 0x88, 0x5B, 0x00, 0xE8 } },
};

typedef bool (__thiscall *ImpregnateFn)(void *mother, int one, const char *father, int head, int body, int flag);
typedef int (__thiscall *SpawnFn)(void *manager, int voice, int gender, int age);
typedef bool (__thiscall *TreeOneFn)(void *tree, void *villager);
typedef bool (__thiscall *TreeTwoFn)(void *tree, void *a, void *b);
typedef void (__thiscall *ChangeNameT)(void *tree, void *villager, const char *name);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);

static ImpregnateFn NextImpregnate;
static SpawnFn NextAdoptCandidate, NextDateCandidate, NextVisitor1, NextVisitor2;
static TreeOneFn NextFounder;
static TreeTwoFn NextMarry;

// ---------------------------------------------------------------- small helpers (no C runtime)
static void Copy(void *dst, const void *src, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const volatile unsigned char *s = (const volatile unsigned char *)src;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}
static void Zero(void *dst, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    for (unsigned i = 0; i < n; ++i) d[i] = 0;
}
static unsigned Len(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }
static bool Same(const char *a, const char *b, unsigned n) {
    for (unsigned i = 0; i < n; ++i) if (a[i] != b[i]) return false;
    return true;
}
static bool Equal(const char *a, const char *b) {
    unsigned n = Len(a);
    return n == Len(b) && Same(a, b, n);
}
static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }

static unsigned char *GameState() { return *(unsigned char **)GameStateInstance; }
static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)Households) return 0;
    return (unsigned char *)VillagerManager + VillagerArray + (unsigned)slot * VillagerStride;
}
static int SlotOf(const void *v) {
    if (!v) return -1;
    unsigned off = (unsigned)v - (VillagerManager + VillagerArray);
    if (off % VillagerStride || off / VillagerStride >= Households) return -1;
    return (int)(off / VillagerStride);
}
static int Generations() {
    int g = I32((const unsigned char *)FamilyTree, 0);
    return g < 0 || g > (int)Generations30 ? 0 : g;
}
static unsigned char *Record(int gen) {
    if (gen <= 0 || gen > (int)Generations30) return 0;
    unsigned char *rec = (unsigned char *)FamilyTree + (unsigned)gen * RecordSize - RecordBase;
    return rec[0] ? rec : 0;
}
static unsigned char *Peep(unsigned char *rec, int which) {    // 0 parent 1, 1 parent 2, 2.. children
    if (which == 0) return rec + RecParent1;
    if (which == 1) return rec + RecParent2;
    return rec + RecChildren + (unsigned)(which - 2) * PeepSize;
}
static int RecordPeeps(const unsigned char *rec) {
    int n = I32(rec, RecChildCount);
    return 2 + (n < 0 ? 0 : n > 6 ? 6 : n);
}
static int CurrentSlot() {
    unsigned char *gs = GameState();
    if (!gs) return 0;
    int s = I32(gs, GsSlot);
    return s >= 1 && s <= 5 ? s : 0;
}

// ---------------------------------------------------------------- whole names (vf1text.dll / vf1font.dll)
typedef const char *(__cdecl *FullNameFn)(const char *stored);
typedef int (__cdecl *StoreNameFn)(const char *full, int room, char *out);
static FARPROC TextFunction(const char *name) {
    HMODULE m = GetModuleHandleW(L"vf1text.dll");
    if (!m) m = GetModuleHandleW(L"vf1font.dll");
    return m ? GetProcAddress(m, name) : 0;
}

static const unsigned WholeCap = VF1_NAME_BOX_BYTES + 8;

// The whole name for a field (its short form's whole name when a text DLL knows it), stored bytes, into out.
static void Whole(const char *field, unsigned cap, char *out) {
    char f[32];
    unsigned n = 0;
    while (n < cap && n < sizeof f - 1 && field[n]) { f[n] = field[n]; ++n; }
    f[n] = 0;
    const char *w = f;
    FullNameFn full = (FullNameFn)TextFunction("VF1Text_FullName");
    if (full) { const char *x = full(f); if (x) w = x; }
    unsigned k = 0;
    while (w[k] && k < WholeCap - 1) { out[k] = w[k]; ++k; }
    out[k] = 0;
}

// ---------------------------------------------------------------- the name rule (patcher/vf1_last_names.py)
// A name's words are split at single spaces. A trailing word of Roman numerals (I V X L C D M only) is passed over.
static bool Numeral(const char *w, unsigned n) {
    if (!n) return false;
    for (unsigned i = 0; i < n; ++i) {
        char c = w[i];
        if (c != 'I' && c != 'V' && c != 'X' && c != 'L' && c != 'C' && c != 'D' && c != 'M') return false;
    }
    return true;
}
static unsigned Words(const char *s, unsigned *starts, unsigned *ends, unsigned most) {
    unsigned count = 0, n = Len(s);
    for (unsigned i = 0; i < n && count < most;) {
        while (i < n && s[i] == ' ') ++i;
        if (i >= n) break;
        unsigned b = i;
        while (i < n && s[i] != ' ') ++i;
        starts[count] = b; ends[count] = i; ++count;
    }
    return count;
}

// The used names (stored bytes, each NUL-terminated) the last name rule knows: the record's "used" lines.
static char Known[64 * 1024];
static unsigned KnownCount;
static unsigned KnownUsed;          // the first KnownUsed of them are the record's "used" lines; then the family's name
static const char *KnownAt[1024];

// The names the player said are one first name ("Mary Ann"; the Last Names window's tick), stored bytes: the record's
// "whole" lines. Such a name has no last name.
static char OneName[8 * 1024];
static unsigned OneNameCount;
static const char *OneNameAt[256];

static bool IsOneName(const char *s, unsigned n) {
    for (unsigned i = 0; i < OneNameCount; ++i)
        if (Len(OneNameAt[i]) == n && Same(OneNameAt[i], s, n)) return true;
    return false;
}

// The list a random last name is drawn from: the patcher's own, then the player's (Custom Stuff: vf1custom.dll, asked
// when a name is needed, so it does not matter which DLL started first; not there: the patcher's own only).
typedef int (__cdecl *CustomCountFn)();
typedef const char *(__cdecl *CustomNameFn)(int i);
static unsigned PoolCount() {
    HMODULE m = GetModuleHandleW(L"vf1custom.dll");
    CustomCountFn count = m ? (CustomCountFn)GetProcAddress(m, "CustomNames_LastCount") : 0;
    int n = count ? count() : 0;
    return VF1_LAST_POOL_COUNT + (n > 0 ? (unsigned)n : 0);
}
static const char *PoolAt(unsigned i) {
    static CustomNameFn name = 0;
    if (i < VF1_LAST_POOL_COUNT) return VF1LastPool[i];
    if (!name) name = (CustomNameFn)GetProcAddress(GetModuleHandleW(L"vf1custom.dll"), "CustomNames_LastName");
    const char *s = name ? name((int)(i - VF1_LAST_POOL_COUNT)) : 0;
    return s ? s : VF1LastPool[0];
}

static bool IsKnown(const char *s, unsigned n) {
    for (unsigned i = 0; i < KnownCount; ++i)
        if (Len(KnownAt[i]) == n && Same(KnownAt[i], s, n)) return true;
    const unsigned count = PoolCount();
    for (unsigned i = 0; i < count; ++i)
        if (Len(PoolAt(i)) == n && Same(PoolAt(i), s, n)) return true;
    return false;
}

// The last name a whole name carries, into out (empty for none, and for a name that is one first name): after the first word, the longest run of words up to
// the end (a trailing numeral passed over) that is a known last name, else the last such word.
static void LastOf(const char *whole, char *out, unsigned cap) {
    out[0] = 0;
    unsigned starts[64], ends[64];
    unsigned n = Words(whole, starts, ends, 64);
    while (n > 1 && Numeral(whole + starts[n - 1], ends[n - 1] - starts[n - 1])) --n;
    if (n < 2) return;
    unsigned end = ends[n - 1];
    if (IsOneName(whole + starts[0], end - starts[0])) return;
    unsigned pick = n - 1;
    for (unsigned k = 1; k < n - 1; ++k) {
        if (IsKnown(whole + starts[k], end - starts[k])) { pick = k; break; }
    }
    unsigned len = end - starts[pick];
    if (len >= cap) return;
    Copy(out, whole + starts[pick], len);
    out[len] = 0;
}
static bool HasLastName(const char *whole) {
    unsigned s[2], e[2];
    if (Words(whole, s, e, 2) > 1) return true;
    unsigned n = Len(whole), m = sizeof(VF1_NAME_MARK) - 1;
    return n >= m && Same(whole + n - m, VF1_NAME_MARK, m);     // a short form: its whole name is not known here
}

// ---------------------------------------------------------------- the companion's own numbers (never the game's)
static unsigned Rng;
static unsigned Next() {
    if (!Rng) Rng = GetTickCount() ^ 0x9E3779B9u ^ (unsigned)(size_t)&Rng;
    if (!Rng) Rng = 1;
    Rng ^= Rng << 13; Rng ^= Rng >> 17; Rng ^= Rng << 5;
    return Rng;
}
static unsigned Below(unsigned n) {            // unbiased: every value as likely
    if (n <= 1) return 0;
    unsigned limit = 0xFFFFFFFFu - (0xFFFFFFFFu % n);
    unsigned r;
    do r = Next(); while (r >= limit);
    return r % n;
}
extern "C" __declspec(dllexport) void __cdecl VF1Last_Seed(unsigned seed) { Rng = seed ? seed : 1; }

// ---------------------------------------------------------------- the Last Names file
static char FileBuf[64 * 1024 + 2];
static unsigned FileLen;
static bool FileGood;           // the file is there and starts with the header
static bool FileMissing;        // there is no file
// Every path buffer of the file: the router's own cap (../common/save_route.h), so its deepest place fits (a path that
// does not fit is refused, never cut); a path past MAX_PATH (a deep save folder) is read, written and set aside by its
// long form (../common/long_path.h, included by the router). A failed write leaves the file as it was (the next given
// name tries again).
static char FilePath[VF1_ROUTE_CAP + 32];
static const char Header[] = "VF1 LAST NAMES v1";

// The router's last answer (LastNamesPath): the older layout's place, where an earlier family's file is set aside, and
// the link found on the way to the save's own place, if any.
static Vf1Route Route;

// The slot's file where the router (native/common/save_route.h) puts it: the older layout's "<save folder>\Virtual
// Families 1 Patcher Data\Last Names\<save file>.dat" or the save's own "...\Virtual Families 1 Patcher\Save <S>\Data\
// Last Names\<save file>.dat"; `folder` its folder and `data` the folder above it.
static bool LastNamesPath(int slot, char *out, unsigned cap, char *data, char *folder) {
    unsigned char *gs = GameState();
    if (!gs || slot < 1 || slot > 5) return false;
    void **vtable = *(void ***)gs;
    const char *save = ((MakePathFn)vtable[MakePathVSlot / 4])(gs, slot);
    if (!save) return false;
    if (!vf1_route_sidecar(&Route, save, "Last Names", ".dat")) return false;
    unsigned p = Len(Route.path), f = Len(Route.folder), d = Len(Route.parent);
    if (Len(Route.older) + 1 >= cap || p + 1 >= cap) return false;
    Copy(out, Route.path, p + 1);
    Copy(data, Route.parent, d + 1);
    Copy(folder, Route.folder, f + 1);
    return true;
}

// UTF-8 text <-> stored bytes (the one rule).
static unsigned Cps[VF1_NAME_BOX_BYTES + 64];
static int Utf8ToStored(const char *s, unsigned n, char *out, unsigned cap) {
    unsigned count = 0;
    for (unsigned i = 0; i < n && count < sizeof Cps / sizeof Cps[0];) {
        unsigned cp;
        int w = Utf8At((const unsigned char *)s + i, (int)(n - i), &cp);
        if (!w) return -1;
        Cps[count++] = cp;
        i += (unsigned)w;
    }
    static unsigned char tmp[4 * (VF1_NAME_BOX_BYTES + 64)];
    int m = EncodeStored(Cps, (int)count, tmp);
    if (m < 0 || (unsigned)m >= cap) return -1;
    Copy(out, tmp, (unsigned)m);
    out[m] = 0;
    return m;
}
static int StoredToUtf8(const char *s, char *out, unsigned cap) {
    unsigned n = Len(s), m = 0;
    for (unsigned i = 0; i < n;) {
        unsigned cp;
        int w = Utf8At((const unsigned char *)s + i, (int)(n - i), &cp);
        if (!w) { cp = SingleCp((unsigned char)s[i]); w = 1; }
        unsigned char b[4];
        int k = Utf8Put(cp, b);
        if (m + (unsigned)k >= cap) return -1;
        Copy(out + m, b, (unsigned)k);
        m += (unsigned)k;
        i += (unsigned)w;
    }
    out[m] = 0;
    return (int)m;
}

// The file the slot's family's lines of `kind` are read from and written to (below, before NewFamily): its own, or
// the new family's fresh file while the earlier family's could not be set aside.
enum { KIND_LAST = 0, KIND_NUMBERS = 1 };
static bool InUse(int kind, int slot, char *out, unsigned cap, bool *fresh);

static void ReadFileFor(int slot) {
    FileLen = 0; FileGood = false; FileMissing = false; FilePath[0] = 0;
    if (!InUse(KIND_LAST, slot, FilePath, sizeof FilePath, nullptr)) { FilePath[0] = 0; return; }
    HANDLE h = vf2_long_CreateFile(FilePath, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) { FileMissing = GetLastError() == ERROR_FILE_NOT_FOUND || GetLastError() == ERROR_PATH_NOT_FOUND; return; }
    DWORD got = 0;
    BOOL ok = ReadFile(h, FileBuf, sizeof FileBuf - 2, &got, 0);
    CloseHandle(h);
    if (!ok || got >= sizeof FileBuf - 2) return;          // unreadable or too big: left alone, read as no rules
    FileLen = got;
    FileBuf[FileLen] = 0;
    unsigned hl = sizeof Header - 1;
    unsigned start = (FileLen >= 3 && (unsigned char)FileBuf[0] == 0xEF && (unsigned char)FileBuf[1] == 0xBB
                      && (unsigned char)FileBuf[2] == 0xBF) ? 3u : 0u;
    if (FileLen >= start + hl && Same(FileBuf + start, Header, hl)
        && (FileLen == start + hl || FileBuf[start + hl] == '\n' || FileBuf[start + hl] == '\r'))
        FileGood = true;
}

// Each line of the file, split at tabs: calls fn(fields, count) for every line after the header.
template <class F> static void EachLine(F fn) {
    if (!FileGood) return;
    unsigned i = 0;
    while (i < FileLen && FileBuf[i] != '\n') ++i;           // the header
    while (i < FileLen) {
        ++i;
        unsigned b = i;
        while (i < FileLen && FileBuf[i] != '\n') ++i;
        unsigned e = i;
        if (e > b && FileBuf[e - 1] == '\r') --e;
        const char *f[8]; unsigned fl[8]; unsigned count = 0;
        unsigned s = b;
        for (unsigned k = b; k <= e && count < 8; ++k) {
            if (k == e || FileBuf[k] == '\t') { f[count] = FileBuf + s; fl[count] = k - s; ++count; s = k + 1; }
        }
        if (e > b) fn(f, fl, count);
    }
}

static bool FieldIs(const char *f, unsigned n, const char *word) { return Len(word) == n && Same(f, word, n); }
static int RuleOf(const char *f, unsigned n) {
    if (FieldIs(f, n, "father")) return 'f';
    if (FieldIs(f, n, "mother")) return 'm';
    if (FieldIs(f, n, "random")) return 'r';
    if (FieldIs(f, n, "list")) return 'l';
    if (FieldIs(f, n, "village")) return 'v';
    return 0;
}
static bool ToInt(const char *f, unsigned n, int *out) {
    if (!n || n > 11) return false;
    unsigned i = 0;
    bool neg = f[0] == '-';
    if (neg) ++i;
    if (i >= n) return false;
    int v = 0;
    for (; i < n; ++i) { if (f[i] < '0' || f[i] > '9') return false; v = v * 10 + (f[i] - '0'); }
    *out = neg ? -v : v;
    return true;
}

static int FamilyRule() {
    int rule = 0;
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (c == 2 && FieldIs(f[0], fl[0], "rule")) {
            int r = RuleOf(f[1], fl[1]);
            if (r == 'f' || r == 'm' || r == 'r' || r == 'v') rule = r;
        }
    });
    return rule ? rule : 'f';                     // From the father when no rule is recorded
}

// A person's own rule (0 none; patcher/vf1_last_names.own_rule): the "person" lines with their whole name (UTF-8),
// head, body and sex (two such lines that disagree give none). Else, as a person's looks change and they stay the same
// person (the game's outfits change the body, Change Appearance and Clothing and Hairstyles the head and body, and the
// Family Tree keeps the look it recorded them with, which the try-for-a-baby step passes for the father), the lines
// with their name and sex: the rule they all give, else the one their lines with the same head give, else the one
// those with the same body give (the Virtual Families 2 patcher's OwnRule, its PR #631).
static int OwnRule(const char *wholeStored, int head, int body, int sex) {
    static char u[4 * WholeCap];
    if (StoredToUtf8(wholeStored, u, sizeof u) < 0) return 0;
    unsigned un = Len(u);
    int exact = 0, any = 0, byHead = 0, byBody = 0;
    bool exactMixed = false, anyMixed = false, headMixed = false, bodyMixed = false;
    auto add = [](int &rule, bool &mixed, int r) { if (rule && rule != r) mixed = true; if (!rule) rule = r; };
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (c != 6 || !FieldIs(f[0], fl[0], "person") || fl[1] != un || !Same(f[1], u, un)) return;
        int h, b;
        if (!ToInt(f[2], fl[2], &h) || !ToInt(f[3], fl[3], &b)) return;
        if (fl[4] != 1 || f[4][0] != (sex == 1 ? 'F' : 'M')) return;
        int r = RuleOf(f[5], fl[5]);
        if (!r) return;
        if (h == head && b == body) add(exact, exactMixed, r);
        add(any, anyMixed, r);
        if (h == head) add(byHead, headMixed, r);
        if (b == body) add(byBody, bodyMixed, r);
    });
    if (exact) return exactMixed ? 0 : exact;
    if (!anyMixed) return any;
    if (byHead && !headMixed) return byHead;
    if (byBody && !bodyMixed) return byBody;
    return 0;
}

// The record's "used" names, stored bytes, into Known, and its "whole" ones into OneName.
static void FamilyNameOf(char *out, unsigned cap);
static void LoadKnown() {
    KnownCount = 0;
    OneNameCount = 0;
    unsigned at = 0, wholeAt = 0;
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (c != 2 || !FieldIs(f[0], fl[0], "whole") || !fl[1] || OneNameCount >= 256) return;
        int m = Utf8ToStored(f[1], fl[1], OneName + wholeAt, sizeof OneName - wholeAt);
        if (m <= 0) return;
        OneNameAt[OneNameCount++] = OneName + wholeAt;
        wholeAt += (unsigned)m + 1;
    });
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (c != 2 || !FieldIs(f[0], fl[0], "used") || !fl[1] || KnownCount >= 1023) return;
        int m = Utf8ToStored(f[1], fl[1], Known + at, sizeof Known - at);
        if (m <= 0) return;
        KnownAt[KnownCount++] = Known + at;
        at += (unsigned)m + 1;
    });
    // The family's own name is read whole, whatever its words ("Van Dyke"): a founder who carries it passes all of it
    // on, never only its last word. It is no "used" name by itself (Random from ever-used names draws only those).
    KnownUsed = KnownCount;
    static char family[VF1_NAME_BOX_BYTES + 8];
    FamilyNameOf(family, sizeof family);
    unsigned n = Len(family);
    if (n && at + n + 1 <= sizeof Known) {
        Copy(Known + at, family, n + 1);
        KnownAt[KnownCount++] = Known + at;
    }
}

static bool UsedListed(const char *u, unsigned un) {
    bool found = false;
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (c == 2 && FieldIs(f[0], fl[0], "used") && fl[1] == un && Same(f[1], u, un)) found = true;
    });
    return found;
}

static void EnsureFolder(const char *path) { vf2_long_CreateDirectory(path, 0); }

// Adds "used<TAB><last>" to the slot's file when it is not there (a new file starts with the header). Never touches a
// file whose first line is not the header, or one that could not be read.
static void WriteOut(int slot, const char *out, unsigned m);
static void AddUsed(int slot, const char *lastStored) {
    ReadFileFor(slot);
    if (!FilePath[0] || (!FileGood && !FileMissing)) return;
    static char u[4 * WholeCap];
    if (StoredToUtf8(lastStored, u, sizeof u) <= 0) return;
    unsigned un = Len(u);
    if (FileGood && UsedListed(u, un)) return;
    static char out[sizeof FileBuf + 300];
    unsigned m = 0;
    if (FileGood) { Copy(out, FileBuf, FileLen); m = FileLen; if (m && out[m - 1] != '\n') out[m++] = '\n'; }
    else { Copy(out, Header, sizeof Header - 1); m = sizeof Header - 1; out[m++] = '\n'; }
    if (m + un + 8 > sizeof out) return;
    Copy(out + m, "used\t", 5); m += 5;
    Copy(out + m, u, un); m += un;
    out[m++] = '\n';
    WriteOut(slot, out, m);
}

// `path` becomes `out` (m bytes), through its temporary file moved over it (or, `replace` false, only where no file is
// there); `link` the link the router found for it, or "". 0, or Windows' error (nothing changed then).
static DWORD PutWhole(const char *path, const char *link, const char *out, unsigned m, bool replace) {
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_route.h)
    char temp[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM + 32], helperLink[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM];
    if (!vf1_route_temp(path, link, ".tmp", temp, sizeof temp, helperLink, sizeof helperLink))
        return ERROR_FILENAME_EXCED_RANGE;
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return GetLastError();
    DWORD written = 0, error = 0;
    BOOL ok = WriteFile(h, out, m, &written, 0) && written == m;
    if (ok) ok = FlushFileBuffers(h);
    if (!ok) error = GetLastError();
    CloseHandle(h);
    if (ok && !vf2_long_MoveFileEx(temp, path, (replace ? MOVEFILE_REPLACE_EXISTING : 0) | MOVEFILE_WRITE_THROUGH)) {
        ok = FALSE;
        error = GetLastError();
    }
    if (!ok) { vf2_long_DeleteFile(temp); return error ? error : ERROR_WRITE_FAULT; }
    vf1_route_note_at(helperLink, temp);   // its temporary file written in the older place because of a link
    return 0;
}

// The slot's file replaced by `out` (m bytes), through a temporary file moved over the old one: the family's own, or
// its fresh file while the earlier family's could not be set aside (InUse; in the older layout's folder, never routed).
static void WriteOut(int slot, const char *out, unsigned m) {
    char path[VF1_ROUTE_CAP + 32];
    bool fresh = false;
    if (!InUse(KIND_LAST, slot, path, sizeof path, &fresh)) return;
    if (fresh) {
        vf1_route_make_older_folders(&Route);
    } else {
        EnsureFolder(Route.parent);
        EnsureFolder(Route.folder);
    }
    const char *link = fresh ? "" : Route.link;
    if (PutWhole(path, link, out, m, true)) return;
    ++VF1Last_Status.writes;
    if (!fresh) vf1_route_note(&Route);  // a link on the way to the save's own folder: written at the older place
}

// ---------------------------------------------------------------- giving a name
static bool LongNames() { return TextFunction("VF1Text_StoreName") != 0; }

// A name's length without its trailing spaces: a stored name can end in one ("Brunolo "), and the last name is
// appended after it with ONE space ("Brunolo Milano", never "Brunolo  Milano"; patcher/vf1_last_names.appended).
static unsigned TrimmedLen(const char *s) {
    unsigned n = Len(s);
    while (n && s[n - 1] == ' ') --n;
    return n;
}

// Whether `whole` + " " + `last` fits: the 18 bytes the game keeps (FieldRoom), or the one name limit with long names.
static bool Fits(const char *whole, const char *last) {
    unsigned n = TrimmedLen(whole) + 1 + Len(last);
    return n <= (LongNames() ? (unsigned)VF1_NAME_BOX_BYTES : FieldRoom);
}

// A random last name from the list (the owner's and the Virtual Villagers games'): every one that fits equally likely.
static const char *FromPool(const char *whole) {
    unsigned fitting = 0;
    const unsigned count = PoolCount();
    for (unsigned i = 0; i < count; ++i) if (Fits(whole, PoolAt(i))) ++fitting;
    if (!fitting) return 0;
    unsigned pick = Below(fitting);
    for (unsigned i = 0; i < count; ++i)
        if (Fits(whole, PoolAt(i)) && pick-- == 0) return PoolAt(i);
    return 0;
}

// "Random from ever-used names": the record's "used" names, the last names of the family at home now and the parents'
// own; every one that fits equally likely; none: the list.
static char Seen[64][WholeCap];
static unsigned SeenCount;
static void See(const char *last) {
    if (!last[0] || Len(last) >= sizeof Seen[0]) return;
    for (unsigned i = 0; i < SeenCount; ++i) if (Equal(Seen[i], last)) return;
    if (SeenCount < 64) { Copy(Seen[SeenCount], last, Len(last) + 1); ++SeenCount; }
}
static char WholeBuf[3][VF1_NAME_BOX_BYTES + 8];

static const char *FromUsed(const char *whole, const char *fatherWhole, const char *motherWhole, int except) {
    SeenCount = 0;
    static char last[WholeCap];
    for (unsigned i = 0; i < KnownUsed; ++i) See(KnownAt[i]);
    for (int s = 0; s < (int)Households; ++s) {
        unsigned char *v = Villager(s);
        if (s == except || !v[VPresent]) continue;
        Whole((const char *)(v + VName), NameField, WholeBuf[2]);
        LastOf(WholeBuf[2], last, sizeof last);
        See(last);
    }
    if (fatherWhole) { LastOf(fatherWhole, last, sizeof last); See(last); }
    if (motherWhole) { LastOf(motherWhole, last, sizeof last); See(last); }
    unsigned fitting = 0;
    for (unsigned i = 0; i < SeenCount; ++i) if (Fits(whole, Seen[i])) ++fitting;
    if (!fitting) return FromPool(whole);
    unsigned pick = Below(fitting);
    for (unsigned i = 0; i < SeenCount; ++i) if (Fits(whole, Seen[i]) && pick-- == 0) return Seen[i];
    return FromPool(whole);
}

// The person's record in the current generation (by villager slot and sex, as FindPeepRecord 0x4817B0), or 0.
static unsigned char *CurrentPeep(unsigned char *v) {
    unsigned char *rec = Record(Generations());
    if (!rec) return 0;
    int slot = I32(v, VSlot);
    for (int k = 0; k < RecordPeeps(rec); ++k) {
        unsigned char *p = Peep(rec, k);
        if (I32(p, PeepSlot) == slot && I32(p, PeepGender) == I32(v, VGender) && (k < 2 ? p[PeepValid] != 0 : true))
            return p;
    }
    return 0;
}

// Writes `stored` (at most FieldRoom bytes) as the person's name: their current record first, then their own field.
static void PutName(unsigned char *v, const char *stored, bool inTree) {
    char field[NameField + 1];
    Zero(field, sizeof field);
    unsigned n = Len(stored);
    if (n > FieldRoom) n = FieldRoom;
    Copy(field, stored, n);
    if (inTree) {
        unsigned char *p = CurrentPeep(v);
        if (p) {
            Zero(p, NameField);
            Copy(p, field, n);
        } else {
            ((ChangeNameT)ChangeNameFn)((void *)FamilyTree, v, field);   // a child 7..28: vf1kids follows it
        }
    }
    Zero(v + VName, NameField);
    Copy(v + VName, field, n);
}

// Gives `last` to the person in `v`, whose whole name is `whole`; true when given.
static bool Give(unsigned char *v, const char *whole, const char *last, bool inTree, int how, bool record = true) {
    VF1Last_Status.lastHow = (unsigned)how;
    if (!last || !last[0] || !Fits(whole, last)) { ++VF1Last_Status.kept; return false; }
    static char named[VF1_NAME_BOX_BYTES + 8];
    unsigned wn = TrimmedLen(whole), ln = Len(last);
    Copy(named, whole, wn);
    named[wn] = ' ';
    Copy(named + wn + 1, last, ln);
    named[wn + 1 + ln] = 0;
    char stored[FieldRoom + 8];
    if (wn + 1 + ln <= FieldRoom) {
        Copy(stored, named, wn + 1 + ln + 1);
    } else {
        StoreNameFn store = (StoreNameFn)TextFunction("VF1Text_StoreName");
        if (!store) { ++VF1Last_Status.kept; return false; }
        Zero(stored, sizeof stored);
        if (store(named, (int)FieldRoom, stored) <= 0) { ++VF1Last_Status.kept; return false; }
    }
    PutName(v, stored, inTree);
    ++VF1Last_Status.given;
    int slot = CurrentSlot();
    if (slot && record) AddUsed(slot, last);
    return true;
}

static void Prepare() {
    int slot = CurrentSlot();
    if (slot) ReadFileFor(slot); else { FileGood = false; FileLen = 0; }
    LoadKnown();
}

// An arrival's last name (the Virtual Villagers patcher's arrivals: "their own new last name ... one no living
// villager has, from the game's list"): a name from the list that fits and that nobody at home carries now, nor the
// family's own name, every one equally likely; when every name that fits is taken, any that fits (FromPool).
static bool HeldAtHome(const char *name, const char *family) {
    static char last[WholeCap];
    if (family[0] && Equal(name, family)) return true;
    for (int s = 0; s < (int)Households; ++s) {
        unsigned char *v = Villager(s);
        if (!v[VPresent]) continue;
        Whole((const char *)(v + VName), NameField, WholeBuf[2]);
        LastOf(WholeBuf[2], last, sizeof last);
        if (last[0] && Equal(last, name)) return true;
    }
    return false;
}
static const char *FromPoolFresh(const char *whole) {
    static char family[VF1_NAME_BOX_BYTES + 8];
    FamilyNameOf(family, sizeof family);
    unsigned fitting = 0;
    const unsigned count = PoolCount();
    for (unsigned i = 0; i < count; ++i)
        if (Fits(whole, PoolAt(i)) && !HeldAtHome(PoolAt(i), family)) ++fitting;
    if (!fitting) return FromPool(whole);
    unsigned pick = Below(fitting);
    for (unsigned i = 0; i < count; ++i)
        if (Fits(whole, PoolAt(i)) && !HeldAtHome(PoolAt(i), family) && pick-- == 0) return PoolAt(i);
    return FromPool(whole);
}

// A spouse (and every other arrival given a random one), who joins with a last name drawn from the list that nobody
// at home has (FromPoolFresh).
static bool GiveRandom(unsigned char *v, bool inTree, int how, bool record = true) {
    if (!v) return false;
    Prepare();
    Whole((const char *)(v + VName), NameField, WholeBuf[0]);
    if (!WholeBuf[0][0] || HasLastName(WholeBuf[0])) { ++VF1Last_Status.kept; VF1Last_Status.lastHow = (unsigned)how; return false; }
    return Give(v, WholeBuf[0], FromPoolFresh(WholeBuf[0]), inTree, how, record);
}

// A spouse's last name joins the family's "used" names when they marry (a candidate who is not chosen never does).
static void RecordLastOf(unsigned char *v) {
    int slot = CurrentSlot();
    if (!v || !slot) return;
    Prepare();
    Whole((const char *)(v + VName), NameField, WholeBuf[0]);
    static char last[WholeCap];
    LastOf(WholeBuf[0], last, sizeof last);
    if (last[0]) AddUsed(slot, last);
}

// The family's name (gs+0x1B12C, its whole name when it is a short form), without spaces at its ends; empty for none.
static void FamilyNameOf(char *out, unsigned cap) {
    out[0] = 0;
    unsigned char *gs = GameState();
    if (!gs || cap < 2) return;
    static char whole[VF1_NAME_BOX_BYTES + 8];
    Whole((const char *)(gs + GsFamilyName), 0x1C, whole);
    const char *f = whole;
    while (*f == ' ') ++f;
    unsigned n = Len(f);
    while (n && f[n - 1] == ' ') --n;
    if (n >= cap) n = 0;
    Copy(out, f, n);
    out[n] = 0;
}

// The founder: the family's name.
static bool GiveFamilyName(unsigned char *v, bool record = true) {
    if (!v || !GameState()) return false;
    Prepare();
    Whole((const char *)(v + VName), NameField, WholeBuf[0]);
    if (!WholeBuf[0][0] || HasLastName(WholeBuf[0])) { ++VF1Last_Status.kept; VF1Last_Status.lastHow = HOW_FOUNDER; return false; }
    FamilyNameOf(WholeBuf[1], sizeof WholeBuf[1]);
    return Give(v, WholeBuf[0], WholeBuf[1], false, HOW_FOUNDER, record);
}

// The rule a birth uses: one parent's own; both parents' when the same; a fair coin when they disagree; else the
// family's (patcher/vf1_last_names.decide).
static int Decide(int fatherRule, int motherRule, int familyRule) {
    if (fatherRule && motherRule) {
        if (fatherRule == motherRule) return fatherRule;
        return Below(2) ? fatherRule : motherRule;
    }
    return fatherRule ? fatherRule : motherRule ? motherRule : familyRule;
}

// The last name a baby (or Spawn Child's child) of `mother` and `father` takes (either may be 0: not known), by the
// parents' and the family's rules; "" for none. `whole` is the child's whole name; fatherWhole / motherWhole are the
// parents' whole names; heads, bodies and sexes find their own rules.
// fs / ms are the parents' own sexes (a same-sex couple's "father" may be a woman): their own rules are found by them.
static const char *BornLast(const char *whole, int childSlot, const char *fatherWhole, int fh, int fb, int fs,
                            const char *motherWhole, int mh, int mb, int ms) {
    int fr = fatherWhole ? OwnRule(fatherWhole, fh, fb, fs) : 0;
    int mr = motherWhole ? OwnRule(motherWhole, mh, mb, ms) : 0;
    int rule = Decide(fr, mr, FamilyRule());
    static char fl[WholeCap], ml[WholeCap];
    fl[0] = ml[0] = 0;
    if (fatherWhole) LastOf(fatherWhole, fl, sizeof fl);
    if (motherWhole) LastOf(motherWhole, ml, sizeof ml);
    static char pickedBuf[WholeCap];
    const char *last = 0;
    switch (rule) {
    case 'f': last = fatherWhole ? fl : motherWhole ? ml : ""; break;
    case 'm': last = motherWhole ? ml : fatherWhole ? fl : ""; break;
    case 'r': {
        bool fatherFirst = Below(2) != 0;
        const char *a = fatherFirst ? (fatherWhole ? fl : 0) : (motherWhole ? ml : 0);
        const char *b = fatherFirst ? (motherWhole ? ml : 0) : (fatherWhole ? fl : 0);
        if (a && a[0]) last = a;
        else if (b && b[0]) last = b;
        else last = "";
        break;
    }
    case 'l': last = FromPool(whole); break;
    case 'v': last = FromUsed(whole, fatherWhole, motherWhole, childSlot); break;
    }
    if (!last) last = "";
    unsigned n = Len(last);
    if (n >= sizeof pickedBuf) n = sizeof pickedBuf - 1;
    Copy(pickedBuf, last, n);
    pickedBuf[n] = 0;
    return pickedBuf;
}

// A baby (or Spawn Child's child) of `mother` and `father` (either may be 0: not known).
static bool GiveBornLast(unsigned char *child, const char *fatherWhole, int fh, int fb, const char *motherWhole, int mh,
                         int mb, bool inTree, int fs, int ms) {
    if (!child) return false;
    Whole((const char *)(child + VName), NameField, WholeBuf[0]);
    if (!WholeBuf[0][0] || HasLastName(WholeBuf[0])) { ++VF1Last_Status.kept; VF1Last_Status.lastHow = HOW_BORN; return false; }
    const char *last = BornLast(WholeBuf[0], SlotOf(child), fatherWhole, fh, fb, fs, motherWhole, mh, mb, ms);
    return Give(child, WholeBuf[0], last, inTree, HOW_BORN);
}

// ---------------------------------------------------------------- Number Duplicate Names Automatically
// vf1numbers.dll (loaded by VF1Last_Startup while settings.ini says [Patches] NumberNamesAutomatically=1). Names cross
// in UTF-8; the save's file is
//   <save folder>\Virtual Families 1 Patcher\Save <N>\Data\Number Names\Virtual Families 1 Number Names - Save <N>.dat
// or its short place (save_route.h vf1_route_file), "...\Patcher\Save <N>\Number Names.dat".
typedef int (__cdecl *NumbersNextFn)(const char *file, const char *name, const char *const *living, int count);
typedef int (__cdecl *NumbersNumeralFn)(int number, char *out, int cap);
typedef int (__cdecl *NumbersGivenFn)(const char *file, const char *name, int number);
static NumbersNextFn NumbersNext;
static NumbersNumeralFn NumbersNumeral;
static NumbersGivenFn NumbersGiven;

static bool NumbersPath(int slot, char *out, unsigned cap, char *base = nullptr, unsigned baseCap = 0) {
    unsigned char *gs = GameState();
    if (!gs || slot < 1 || slot > 5) return false;
    void **vtable = *(void ***)gs;
    const char *save = ((MakePathFn)vtable[MakePathVSlot / 4])(gs, slot);
    if (!save) return false;
    unsigned n = Len(save), cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (cut == 0 || cut == n) return false;
    static const char a[] = "Virtual Families 1 Patcher\\Save ", b[] = "\\Data\\Number Names\\Virtual Families 1 Number Names - Save ";
    unsigned al = sizeof a - 1, bl = sizeof b - 1;
    if (cut + al + 1 + bl + 1 + 5 >= cap) return false;
    unsigned m = 0;
    Copy(out, save, cut); m = cut;
    Copy(out + m, a, al); m += al;
    out[m++] = (char)('0' + slot);
    Copy(out + m, b, bl); m += bl;
    out[m++] = (char)('0' + slot);
    Copy(out + m, ".dat", 5);
    static Vf1Route route;
    if (!vf1_route_file(&route, out) || Len(route.path) >= cap || (base && Len(route.older) >= baseCap)) return false;
    Copy(out, route.path, Len(route.path) + 1);
    if (base) Copy(base, route.older, Len(route.older) + 1);
    return true;
}

// A UTF-8 whole name without its trailing spaces (a stored name can end in one: TrimmedLen).
static bool NumbersUtf8(const char *whole, char *out, unsigned cap) {
    if (StoredToUtf8(whole, out, cap) < 0) return false;
    unsigned n = Len(out);
    while (n && out[n - 1] == ' ') out[--n] = 0;
    return n != 0;
}

// The baby in `child` numbered when someone living at home has their full name (vf1numbers.dll decides; nothing
// happens without it). Right after the baby's last name, so the name numbered is the name the baby keeps.
static char NumbersLiving[Households][4 * WholeCap];
// The babies of the conception numbered so far (ConceptionHook). Impregnate spawns every baby not present (+0x13574
// = 0, its slot in gs+0x1B120..28) and the delivery makes it present, so an earlier twin is a namesake though not
// present yet; any other slot that is not present never is.
static unsigned char *Siblings[3];
static unsigned SiblingCount;
static bool IsSibling(const unsigned char *v) {
    for (unsigned k = 0; k < SiblingCount; ++k)
        if (Siblings[k] == v) return true;
    return false;
}
static void NumberBorn(unsigned char *child, bool inTree) {
    if (!NumbersNext || !NumbersNumeral || !NumbersGiven || !child) return;
    static char whole[WholeCap], u[4 * WholeCap], file[VF1_ROUTE_CAP + 32], numeral[24];
    Whole((const char *)(child + VName), NameField, whole);
    if (!whole[0] || !NumbersUtf8(whole, u, sizeof u)) return;
    const char *living[Households];
    int count = 0;
    for (int s = 0; s < (int)Households; ++s) {
        unsigned char *v = Villager(s);
        if (v == child) continue;
        if (!IsSibling(v) && (!v[VPresent] || v[VLeftHome] || I32(v, VHealth) <= 0)) continue;
        static char other[WholeCap];
        Whole((const char *)(v + VName), NameField, other);
        if (other[0] && NumbersUtf8(other, NumbersLiving[count], sizeof NumbersLiving[count]))
            living[count] = NumbersLiving[count], ++count;
    }
    int slot = CurrentSlot();
    bool known = slot && InUse(KIND_NUMBERS, slot, file, sizeof file, nullptr);   // the fresh file while one waits
    int number = NumbersNext(known ? file : 0, u, living, count);
    if (number < 2 || NumbersNumeral(number, numeral, sizeof numeral) <= 0) return;
    static char named[VF1_NAME_BOX_BYTES + 32];
    unsigned wn = TrimmedLen(whole), nl = Len(numeral);
    if (wn + 1 + nl > (LongNames() ? (unsigned)VF1_NAME_BOX_BYTES : FieldRoom)) { ++VF1Last_Status.kept; return; }
    Copy(named, whole, wn);
    named[wn] = ' ';
    Copy(named + wn + 1, numeral, nl + 1);
    char stored[FieldRoom + 8];
    if (wn + 1 + nl <= FieldRoom) {
        Copy(stored, named, wn + 1 + nl + 1);
    } else {
        StoreNameFn store = (StoreNameFn)TextFunction("VF1Text_StoreName");
        Zero(stored, sizeof stored);
        if (!store || store(named, (int)FieldRoom, stored) <= 0) { ++VF1Last_Status.kept; return; }
    }
    PutName(child, stored, inTree);
    ++VF1Last_Status.numbered;
    NumbersGiven(known ? file : 0, u, number);
}

// A baby: their last name (GiveBornLast), then their number (NumberBorn). True when a last name was given.
static bool GiveBorn(unsigned char *child, const char *fatherWhole, int fh, int fb, const char *motherWhole, int mh,
                     int mb, bool inTree, int fs = 0, int ms = 1) {
    bool given = GiveBornLast(child, fatherWhole, fh, fb, motherWhole, mh, mb, inTree, fs, ms);
    NumberBorn(child, inTree);
    return given;
}

// An adopted child (The Little Visitor, Adopt Outside Child; the owner, 2026-12-03): the family's last name, the one
// a baby of the current generation's couple (the current record's two parents, living or not: the founder or heir
// and their spouse) would take by the same rules. When that gives none (no couple in the record yet, or the parent
// the rule names has no last name), the family's name, the name typed for the family that its founder carries. The
// child has no parents in the family of its own, so the couple who adopt it stand in for them.
static char AdoptWhole[2][VF1_NAME_BOX_BYTES + 8];

// Two parents as father and mother, in the order given (the Virtual Families 2 patcher's _parents_by_sex): a woman is
// the mother and a man the father while that place is free; a same-sex couple (vf1fun's same-sex wedding) fills both.
template <class T> static void PlaceParent(T p, bool female, T &father, T &mother) {
    if (female && !mother) mother = p;
    else if (!female && !father) father = p;
    else if (!father) father = p;
    else if (!mother) mother = p;
}

static bool GiveAdopted(unsigned char *v, bool inTree) {
    if (!v) return false;
    Prepare();
    Whole((const char *)(v + VName), NameField, WholeBuf[0]);
    if (!WholeBuf[0][0] || HasLastName(WholeBuf[0])) { ++VF1Last_Status.kept; VF1Last_Status.lastHow = HOW_ADOPTED; return false; }
    unsigned char *rec = Record(Generations()), *fp = 0, *mp = 0;
    for (int k = 0; rec && k < 2; ++k) {
        unsigned char *peep = Peep(rec, k);
        if (peep[PeepValid]) PlaceParent(peep, I32(peep, PeepGender) != 0, fp, mp);
    }
    const char *father = 0, *mother = 0;
    if (fp) { Whole((const char *)fp, NameField, AdoptWhole[0]); father = AdoptWhole[0]; }
    if (mp) { Whole((const char *)mp, NameField, AdoptWhole[1]); mother = AdoptWhole[1]; }
    const char *last = (fp || mp) ? BornLast(WholeBuf[0], SlotOf(v), father, fp ? I32(fp, PeepHead) : 0,
                                             fp ? I32(fp, PeepBody) : 0, fp ? I32(fp, PeepGender) : 0, mother,
                                             mp ? I32(mp, PeepHead) : 0, mp ? I32(mp, PeepBody) : 0,
                                             mp ? I32(mp, PeepGender) : 1)
                                  : "";
    if (!last[0]) {
        FamilyNameOf(WholeBuf[1], sizeof WholeBuf[1]);
        last = WholeBuf[1];
    }
    return Give(v, WholeBuf[0], last, inTree, HOW_ADOPTED);
}

// The father of `mother`'s babies: the current record's other parent whose head and body the try-for-a-baby step
// passes (it passes the patriarch's, 0x48EB99..0x48EBA8; the name it passes is the constant "Joey"), as the Family
// History log and Skin Tones find him. False when no such parent is in the record.
// When the record does not name him, the Family History log (vf1logs.dll, when it is there) is asked: the father it
// found for this conception from the step itself (VF1Logs_ConceptionFather: a revived father, a mother who is not in
// the current record), when he has the head and body the step passed.
static char ParentWhole[2][VF1_NAME_BOX_BYTES + 8];
static bool FatherFromLog(unsigned char *mother, int head, int body) {
    typedef int (__cdecl *LogsFatherFn)(int mother);
    HMODULE logs = GetModuleHandleW(L"vf1logs.dll");
    LogsFatherFn father = logs ? (LogsFatherFn)GetProcAddress(logs, "VF1Logs_ConceptionFather") : 0;
    int slot = father ? father(SlotOf(mother)) : -1;
    unsigned char *f = slot >= 0 && slot < (int)Households ? Villager(slot) : 0;
    if (!f || f == mother || I32(f, VHead) != head || I32(f, VBody) != body) return false;
    Whole((const char *)(f + VName), NameField, ParentWhole[0]);
    return true;
}

static bool FindFather(unsigned char *mother, int head, int body) {
    unsigned char *rec = Record(Generations());
    if (!rec || !mother) return false;
    for (int k = 0; k < 2; ++k) {
        unsigned char *peep = Peep(rec, k), *other = Peep(rec, 1 - k);
        if (!peep[PeepValid] || !other[PeepValid] || I32(peep, PeepSlot) != SlotOf(mother)) continue;
        if (I32(other, PeepHead) != head || I32(other, PeepBody) != body) return FatherFromLog(mother, head, body);
        Whole((const char *)other, NameField, ParentWhole[0]);
        return true;
    }
    return FatherFromLog(mother, head, body);
}

// ---------------------------------------------------------------- the hooks
static bool __fastcall ConceptionHook(void *mother, void *, int one, const char *father, int head, int body, int flag) {
    unsigned char *gs = GameState();
    int before[3];
    for (int k = 0; k < 3; ++k) before[k] = gs ? I32(gs, GsReservedBaby + 4u * (unsigned)k) : -1;
    bool ok = NextImpregnate(mother, one, father, head, body, flag);
    if (!ok || !gs) return ok;
    unsigned char *m = (unsigned char *)mother;
    int babies[3], n = 0;
    for (int k = 0; k < 3; ++k) {
        int b = I32(gs, GsReservedBaby + 4u * (unsigned)k);
        if (b >= 0 && b < (int)Households && b != before[k] && b != SlotOf(mother)) babies[n++] = b;
    }
    if (!n) return ok;
    Prepare();
    bool known = FindFather(m, head, body);
    Whole((const char *)(m + VName), NameField, ParentWhole[1]);
    SiblingCount = 0;
    for (int i = 0; i < n; ++i) {
        GiveBorn(Villager(babies[i]), known ? ParentWhole[0] : 0, head, body, ParentWhole[1], I32(m, VHead),
                 I32(m, VBody), true);
        Siblings[SiblingCount++] = Villager(babies[i]);       // a namesake for the twins after them (NumberBorn)
    }
    SiblingCount = 0;
    return ok;
}

static int __fastcall AdoptCandidateHook(void *manager, void *, int voice, int gender, int age) {
    int slot = NextAdoptCandidate(manager, voice, gender, age);
    GiveFamilyName(Villager(slot), false);           // a candidate's name joins the "used" names when adopted
    return slot;
}

// A new family (the Family Tree is empty: a new game, Start Over, after Evict Family; Adopt New Person keeps the tree)
// starts with no Last Names file and no Number Names file: the earlier family's are moved aside to
// "<file>.earlier-<k>.dat", never deleted. The Number Names file too while Number Duplicate Names Automatically is off
// (vf1numbers.dll not loaded): turned on again later, the new family must not inherit the earlier one's used numbers
// or its per-save setting.
// The set-aside Last Names file never moves (docs/per-save-folders.md section 3): it goes to the older layout's folder
// (`route`'s older place) whichever place the file was in, so no wipe of the save's own folder reaches it. The Number
// Names file has one place, the save's own folder, so its earlier copy stays beside it (`route` null).
// True when no file is left at `path` (none was there, or it moved); false leaves it exactly where it was, and
// vf1last.log says why (save_route.h vf1_route_earlier_aside_failed: a set-aside that fails is never silent), unless
// `say` is false (a try again after it was said once: InUse). `as`, when given, is the file whose ".earlier-<k>.dat"
// names are used (a new family's fresh file is set aside among its family file's); `moved` gets the name it took.
static bool MoveAside(const char *path, const Vf1Route *route, const char *as = nullptr, char *moved = nullptr,
                      unsigned movedCap = 0, bool say = true) {
    char aside[VF1_ROUTE_CAP + 32];
    if (vf2_long_GetFileAttributes(path) == INVALID_FILE_ATTRIBUTES) return true;
    const char *base = as ? as : route ? route->older : path;
    unsigned n = Len(base);
    DWORD error = ERROR_FILENAME_EXCED_RANGE;
    if (n >= 4 && n + 16 < sizeof aside) {
        if (route && route->own) vf1_route_make_older_folders(route);
        error = ERROR_ALREADY_EXISTS;                    // every name up to .earlier-999 is taken
        for (unsigned k = 1; k < 1000; ++k) {
            Copy(aside, base, n - 4);
            unsigned m = n - 4;
            static const char mid[] = ".earlier-";
            Copy(aside + m, mid, sizeof mid - 1);
            m += sizeof mid - 1;
            char digits[8];
            unsigned d = 0, v = k;
            do { digits[d++] = (char)('0' + v % 10); v /= 10; } while (v);
            while (d) aside[m++] = digits[--d];
            Copy(aside + m, ".dat", 5);
            if (vf2_long_GetFileAttributes(aside) != INVALID_FILE_ATTRIBUTES) continue;
            if (moved && Len(aside) < movedCap) Copy(moved, aside, Len(aside) + 1);
            if (vf2_long_MoveFileEx(path, aside, 0)) return true;
            error = GetLastError();
            if (error != ERROR_ALREADY_EXISTS && error != ERROR_FILE_EXISTS) break;
        }
    }
    if (say) vf1_route_earlier_aside_failed(path, error);   // the file, Windows' error, and that it was kept where it is
    return false;
}

// ---------------------------------------------------------------- a new family's fresh file
// The owner (2026-12-17, "Start a fresh file"): when the earlier family's Last Names file or Number Names file cannot be
// set aside (another program holds it open, access is denied...), the new family never keeps using it. The new family
// starts a fresh file instead,
//     "<the file less .dat>.new-family.dat"
// (the Last Names one in the older layout's Last Names folder, as an ".earlier-<k>.dat": no wipe of the save's own
// folder reaches it, and it is found whatever the router answers; the Number Names one beside its file), and the
// earlier family's file stays where it is, byte for byte: it is never read or written for the new family. The fresh
// file is the family's while it is there, so the next session reads it too (patcher/vf1_last_names.record_path and
// vf1_number_names.setting_path read it as well). Each time the file is wanted the set-aside is tried again (said once
// a session in vf1last.log); once the earlier family's file is gone, the fresh file is moved into its place. Every
// step is logged in plain words.
// A fresh file is never started over a file that is there: when a new family begins while a family before it used a
// fresh file that cannot be set aside either, the new family's is the next number, "...new-family-<k>.dat" (k = 2,
// 3...), and the family uses its own (the newest) fresh file, never an older one. A fresh file takes the family file's
// place only once the earlier family's file and every older fresh file are set aside.
// What fresh file the slot's family uses is also noted in "vf1last.new-family.txt" beside this DLL (one path a line),
// so it is kept after a restart even when the fresh file itself could not be made; when nothing at all can be written,
// the log says plainly that after a restart the earlier family's file would be read again.
static const char NewFamilyTail[] = ".new-family";            // then ".dat", or "-<k>.dat"
static const unsigned FreshMost = 64;                           // the most fresh files looked for
static const char NumbersHeader[] = "VF1 NUMBER NAMES v1";      // vf1numbers.cpp NN_HEADER
static wchar_t Folder[MAX_PATH];   // this DLL's folder (VF1Last_Startup)
static bool Blocked[2][6];         // the slot's family uses its fresh file (in memory too: one that cannot be written)
static bool WaitLogged[2][6];      // the failed set-aside was said this session
static bool MoveLogged[2][6];      // the fresh file that could not take the file's place was said this session
static bool Refused[2][6];         // the new family's fresh file would be above FreshMost: no file this session
static_assert(FreshMost == 64, "NewFamily's log line says 64");
static char Using[2][6][VF1_ROUTE_CAP + 32];   // the fresh file the slot's family uses ("" none known)

static bool Exists(const char *path) { return vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES; }

static bool Put(char *out, unsigned cap, const char *s) {
    unsigned n = Len(s);
    if (n + 1 > cap) return false;
    Copy(out, s, n + 1);
    return true;
}

// "<`path` less .dat><tail>" into `out`.
static bool Beside(const char *path, const char *tail, char *out, unsigned cap) {
    unsigned n = Len(path), t = Len(tail);
    if (n < 4 || n - 4 + t + 1 > cap) return false;
    Copy(out, path, n - 4);
    Copy(out + n - 4, tail, t + 1);
    return true;
}

// One line in vf1last.log, the pieces in order.
static void Say(const char *a, const char *b = "", const char *c = "", const char *d = "", const char *e = "",
                const char *f = "", const char *g = "", const char *h = "", const char *i2 = "") {
    static char line[4 * VF1_ROUTE_CAP + 900];
    const char *parts[] = { a, b, c, d, e, f, g, h, i2, "\r\n" };
    unsigned m = 0;
    for (unsigned i = 0; i < sizeof parts / sizeof parts[0]; ++i)
        if (!vf1_route_puts(line, &m, sizeof line, parts[i])) return;
    vf1_route_log(line, m);
}

// "Windows error <number>: <Windows' words>" (save_route.h vf1_route_error_words), into `out`.
static const char *ErrorText(DWORD error, char *out, unsigned cap) {
    char number[12], words[256];
    unsigned k = 0, m = 0;
    DWORD v = error;
    do { number[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < sizeof number);
    out[0] = 0;
    if (!vf1_route_puts(out, &m, cap, "Windows error ")) return out;
    while (k) if (!vf1_route_put(out, &m, cap, &number[--k], 1)) return out;
    if (vf1_route_puts(out, &m, cap, ": ")) vf1_route_puts(out, &m, cap, vf1_route_error_words(error, words, sizeof words));
    return out;
}

// The slot's file of `kind` where it is read (`path`: the router's answer for the Last Names file, which sets Route)
// and the file whose names its ".earlier-<k>.dat" and fresh files take (`base`: the older layout's for the Last Names
// file, which never moves; the Number Names file itself; the short name of either while short names are in use).
static bool KindPaths(int kind, int slot, char *path, unsigned cap, char *base, unsigned baseCap) {
    if (kind == KIND_NUMBERS) return NumbersPath(slot, path, cap, base, baseCap);
    char data[VF1_ROUTE_CAP], folder[VF1_ROUTE_CAP];
    return LastNamesPath(slot, path, cap, data, folder) && Put(base, baseCap, Route.older);
}

// Fresh file `k` of `base`: "<base less .dat>.new-family.dat" (k 1) or "<base less .dat>.new-family-<k>.dat".
static bool FreshName(const char *base, unsigned k, char *out, unsigned cap) {
    char tail[40];
    unsigned m = 0;
    if (!vf1_route_puts(tail, &m, sizeof tail, NewFamilyTail)) return false;
    if (k > 1) {
        char digits[8];
        unsigned d = 0;
        do { digits[d++] = (char)('0' + k % 10); k /= 10; } while (k);
        tail[m++] = '-';
        while (d) tail[m++] = digits[--d];
        tail[m] = 0;
    }
    return vf1_route_puts(tail, &m, sizeof tail, ".dat") && Beside(base, tail, out, cap);
}

// The newest fresh file of `base` there (its number, into `out`), 0 when there is none.
static unsigned NewestFresh(const char *base, char *out, unsigned cap) {
    unsigned newest = 0;
    char name[VF1_ROUTE_CAP + 32];
    for (unsigned k = 1; k <= FreshMost; ++k)
        if (FreshName(base, k, name, sizeof name) && Exists(name)) { newest = k; Put(out, cap, name); }
    return newest;
}

// The number of `base`'s fresh file `name` (0: none of them).
static unsigned FreshNumber(const char *base, const char *name) {
    char each[VF1_ROUTE_CAP + 32];
    for (unsigned k = 1; k <= FreshMost; ++k)
        if (FreshName(base, k, each, sizeof each) && lstrcmpiA(each, name) == 0) return k;
    return 0;
}

// ---- the note beside this DLL: "vf1last.new-family.txt", the fresh file each family uses, one path a line
static char Marks[16 * 1024];
static unsigned MarksLen;
static bool MarksRead;

static bool MarksPath(wchar_t *out) {
    static const wchar_t name[] = L"vf1last.new-family.txt";
    unsigned n = 0;
    while (Folder[n] && n < MAX_PATH) { out[n] = Folder[n]; ++n; }
    if (!n || n + sizeof name / sizeof name[0] > MAX_PATH) return false;
    for (unsigned i = 0; i < sizeof name / sizeof name[0]; ++i) out[n + i] = name[i];
    return true;
}

static bool MarksSaid;                                   // the note could not be read: said (again once it was read)
static bool MarksWaiting;                                // a series of tries failed at MarksFailedAt
static DWORD MarksFailedAt;
static const DWORD MarksRest = 10000;                    // ms after a failed series: one try a lookup, no waits

// The note read once (its bytes as written: the ANSI code page's, as every path the DLL builds). 0 when it is read,
// or is not there (no note: nothing noted). Any other failure (another program holds it, access denied, a read
// error) is tried again briefly, then said once in vf1last.log and returned: it is never taken for an empty note
// (Codex on #331, comment 4983060220), and the next lookup tries again. Once a series of tries failed, every lookup
// for the next MarksRest ms tries just once, without waiting: a note held for long never makes each birth wait on the
// game's thread (the independent review of #334, issuecomment-7872613248).
static DWORD ReadMarks() {
    if (MarksRead) return 0;
    wchar_t path[MAX_PATH], longPath[VF2_LONG_ROOM];
    const wchar_t *note = MarksPath(path) ? vf2_long_wpath(path, longPath) : nullptr;
    if (!note) { MarksRead = true; MarksLen = 0; return 0; }   // no folder known for it: nothing can be noted
    DWORD error = 0;
    const int most = MarksWaiting && GetTickCount() - MarksFailedAt < MarksRest ? 1 : 5;
    for (int tries = 0; tries < most; ++tries) {
        if (tries) Sleep(20);
        HANDLE h = CreateFileW(note, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
        if (h == INVALID_HANDLE_VALUE) {
            error = GetLastError();
            if (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) { error = 0; MarksLen = 0; break; }
            if (!error) error = ERROR_OPEN_FAILED;
            continue;
        }
        DWORD got = 0;
        BOOL ok = ReadFile(h, Marks, sizeof Marks - 1, &got, 0);
        error = ok ? 0 : GetLastError();
        if (!ok && !error) error = ERROR_READ_FAULT;
        CloseHandle(h);
        if (ok) { MarksLen = got; break; }
    }
    if (!error) {
        MarksRead = true;
        MarksSaid = MarksWaiting = false;
        return 0;
    }
    if (most > 1) { MarksWaiting = true; MarksFailedAt = GetTickCount(); }   // the rest starts after a whole series
    MarksLen = 0;
    if (!MarksSaid) {
        char why[300];
        Say("vf1last.new-family.txt beside vf1last.dll could not be read (", ErrorText(error, why, sizeof why),
            "), so no family's Last Names or Number Names file is read or written until it can be: an earlier "
            "family's file is never taken for a new family's.");
        MarksSaid = true;
    }
    return error;
}

// Whether the line at `line` (`n` characters) is a fresh file of `base`: "<base less .dat>.new-family", any case.
static bool MarkOf(const char *line, unsigned n, const char *base) {
    unsigned b = Len(base), t = Len(NewFamilyTail);
    if (b < 4 || n < b - 4 + t) return false;
    for (unsigned i = 0; i < b - 4; ++i)
        if (vf1_route_lower(line[i]) != vf1_route_lower(base[i])) return false;
    for (unsigned i = 0; i < t; ++i)
        if (vf1_route_lower(line[b - 4 + i]) != NewFamilyTail[i]) return false;
    return true;
}

// The fresh file the note gives for `base`, into `out`; false when it names none.
static bool Marked(const char *base, char *out, unsigned cap) {
    ReadMarks();
    for (unsigned i = 0; i < MarksLen;) {
        unsigned e = i;
        while (e < MarksLen && Marks[e] != '\r' && Marks[e] != '\n') ++e;
        if (e > i && MarkOf(Marks + i, e - i, base) && e - i + 1 <= cap) {
            Copy(out, Marks + i, e - i);
            out[e - i] = 0;
            return true;
        }
        i = e;
        while (i < MarksLen && (Marks[i] == '\r' || Marks[i] == '\n')) ++i;
    }
    return false;
}

// The note with `fresh` as `base`'s fresh file ("" none), written whole: into its temporary file beside it
// ("vf1last.new-family.txt.tmp"), flushed, then moved over it. Never emptied and written in place: a crash or a full
// disk between the two would leave it empty, and a restart would read an earlier family's file again. 0, or Windows'
// error: the temporary file removed, the note exactly as it was.
static DWORD Mark(const char *base, const char *fresh) {
    if (DWORD error = ReadMarks()) return error;         // never written over from a note it could not read
    static char out[sizeof Marks];
    unsigned m = 0, f = Len(fresh);
    bool had = false;
    for (unsigned i = 0; i < MarksLen;) {
        unsigned e = i;
        while (e < MarksLen && Marks[e] != '\r' && Marks[e] != '\n') ++e;
        if (e > i) {
            if (MarkOf(Marks + i, e - i, base)) had = true;
            else if (m + e - i + 2 < sizeof out) { Copy(out + m, Marks + i, e - i); m += e - i; out[m++] = '\r'; out[m++] = '\n'; }
        }
        i = e;
        while (i < MarksLen && (Marks[i] == '\r' || Marks[i] == '\n')) ++i;
    }
    if (!f && !had) return 0;                            // nothing noted, nothing to take away
    if (f) {
        if (m + f + 2 >= sizeof out) return ERROR_FILENAME_EXCED_RANGE;
        Copy(out + m, fresh, f); m += f; out[m++] = '\r'; out[m++] = '\n';
    }
    static const wchar_t tail[] = L".tmp";
    wchar_t path[MAX_PATH], temp[MAX_PATH + sizeof tail / sizeof tail[0]];
    wchar_t longPath[VF2_LONG_ROOM], longTemp[VF2_LONG_ROOM];
    if (!MarksPath(path)) return ERROR_FILENAME_EXCED_RANGE;
    unsigned n = 0;
    while (path[n]) { temp[n] = path[n]; ++n; }
    for (unsigned i = 0; i < sizeof tail / sizeof tail[0]; ++i) temp[n + i] = tail[i];
    const wchar_t *note = vf2_long_wpath(path, longPath), *helper = vf2_long_wpath(temp, longTemp);
    if (!note || !helper) return ERROR_FILENAME_EXCED_RANGE;
    // Beside this DLL, never in a save's folder (no router): one left by a crash is removed first, and so is a link
    // there (the link itself, never what it points at). One that cannot be removed stops the write (Codex on #334),
    // and the new one is made only where nothing is (CREATE_NEW), so the new text is never written through a link.
    if (!DeleteFileW(helper)) {
        DWORD gone = GetLastError();
        if (gone != ERROR_FILE_NOT_FOUND && gone != ERROR_PATH_NOT_FOUND) return gone ? gone : ERROR_ACCESS_DENIED;
    }
    HANDLE h = CreateFileW(helper, GENERIC_WRITE, 0, 0, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD error = GetLastError();
        return error ? error : ERROR_OPEN_FAILED;
    }
    DWORD put = 0, error = 0;
    if (!WriteFile(h, out, m, &put, 0) || put != m || !FlushFileBuffers(h)) {
        error = GetLastError();
        if (!error) error = ERROR_WRITE_FAULT;
    }
    CloseHandle(h);
    if (!error && !MoveFileExW(helper, note, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        error = GetLastError();
        if (!error) error = ERROR_WRITE_FAULT;
    }
    if (error) {
        DeleteFileW(helper);                             // the note as it was; never its half-written text beside it
        return error;
    }
    Copy(Marks, out, m);
    MarksLen = m;
    return 0;
}

// Every earlier family's file of `kind` set aside, in every layout (section 5 rule 5: the next read
// would route to the one left and carry the earlier family's rules and used names into the new one), routed again
// after each, as a read is. True when none is left. False at the first that cannot be moved: it is left exactly as it
// was (said when `say`), and `stuck` names it. With `tell`, each one that moves is said ("... at last": a try again).
static bool SetAsideAll(int kind, int slot, bool say, bool tell, char *stuck, unsigned stuckCap) {
    char path[VF1_ROUTE_CAP + 32], base[VF1_ROUTE_CAP + 32], moved[VF1_ROUTE_CAP + 32];
    stuck[0] = 0;
    for (int k = 0; k < 3 && KindPaths(kind, slot, path, sizeof path, base, sizeof base) && Exists(path); ++k) {
        Put(stuck, stuckCap, path);
        moved[0] = 0;
        if (!MoveAside(path, kind == KIND_LAST ? &Route : nullptr, nullptr, moved, sizeof moved, say)) return false;
        if (tell) Say("The earlier family's file ", path, " was set aside as ", moved, " at last.");
    }
    return true;
}

// Every fresh file of `base` but `keep` (an earlier family's: a family before used it) set aside among `base`'s
// ".earlier-<k>.dat" names, each said; false at the first that cannot be moved (said when `say`), `left` naming it.
static bool SetAsideFresh(const char *base, const char *keep, bool say, char *left, unsigned leftCap) {
    char name[VF1_ROUTE_CAP + 32], moved[VF1_ROUTE_CAP + 32];
    bool all = true;
    for (unsigned k = 1; k <= FreshMost; ++k) {
        if (!FreshName(base, k, name, sizeof name) || !Exists(name) || (keep && lstrcmpiA(name, keep) == 0)) continue;
        moved[0] = 0;
        if (MoveAside(name, nullptr, base, moved, sizeof moved, say)) {
            Say(keep ? "An earlier family's fresh file " : "A new family began while the family before it still used "
                "its fresh file ", name, keep ? " was set aside as " : "; that file was set aside as ", moved, ".");
        } else {
            if (all) Put(left, leftCap, name);
            all = false;
        }
    }
    return all;
}

// The fresh file `fresh` started (just the header), never over a file that is there, and noted beside this DLL so it
// is kept after a restart. Said when `say` (`stuck`: the earlier family's file it is instead of).
static void StartFresh(int kind, const char *base, const char *fresh, const char *stuck, bool say) {
    char out[32], why[300], whyNote[300];
    const char *header = kind == KIND_LAST ? Header : NumbersHeader;
    unsigned n = Len(header);
    Copy(out, header, n);
    out[n++] = '\n';
    if (kind == KIND_LAST) vf1_route_make_older_folders(&Route);
    else vf1_route_make_parents(base);
    DWORD error = PutWhole(fresh, "", out, n, false);
    DWORD noted = Mark(base, fresh);
    // The note could not be written, but is kept exactly as it was (Mark): when it already gives this fresh file,
    // a restart still reads it.
    char marked[VF1_ROUTE_CAP + 32];
    bool kept = noted && Marked(base, marked, sizeof marked) && lstrcmpiA(marked, fresh) == 0;
    if (!say) return;
    if (!error) {
        Say("So the new family starts a fresh file, ", fresh, ": ", stuck,
            " is never read or written for the new family.");
        if (noted && !kept)
            Say("vf1last.new-family.txt beside vf1last.dll could not be written (",
                ErrorText(noted, whyNote, sizeof whyNote), "), so it was kept exactly as it was.");
        return;
    }
    if (kept) noted = 0;
    ErrorText(error, why, sizeof why);
    if (!noted)
        Say("The new family's fresh file ", fresh, " could not be made (", why, "), so the new family's names are not "
            "kept yet; ", stuck, " is still never read or written for the new family, also after a restart (noted in "
            "vf1last.new-family.txt beside vf1last.dll).");
    else
        Say("The new family's fresh file ", fresh, " could not be made (", why, "), and nothing else could be written "
            "to keep that after a restart (vf1last.new-family.txt beside vf1last.dll: ",
            ErrorText(noted, whyNote, sizeof whyNote), "): until the game is closed ", stuck,
            " is never read or written for the new family, but after a restart it would be read again.");
}

// The fresh file `held` the family uses noted as `base`'s, when the note can be read and gives another (or none): a
// new family that began while the note could not be read or written has its fresh file noted at the first good read,
// so a stale line of a family before's is taken out then. Quietly: a note that cannot be written stays as it was (Mark),
// and the fresh file's number is above that line's anyway (NewFamily).
static void NoteHeld(const char *base, const char *held) {
    char marked[VF1_ROUTE_CAP + 32];
    if (ReadMarks() || (Marked(base, marked, sizeof marked) && lstrcmpiA(marked, held) == 0)) return;
    Mark(base, held);
}

// The file the slot's family's lines of `kind` are read from and written to, into `out`: its own (`*fresh` false), or
// its fresh file while an earlier family's file could not be set aside (`*fresh` true): this session's, else the one
// the note beside this DLL gives, else the newest there. False: no path.
static bool InUse(int kind, int slot, char *out, unsigned cap, bool *fresh) {
    char path[VF1_ROUTE_CAP + 32], base[VF1_ROUTE_CAP + 32], held[VF1_ROUTE_CAP + 32], stuck[VF1_ROUTE_CAP + 32];
    if (fresh) *fresh = false;
    if (slot < 1 || slot > 5 || Refused[kind][slot] || !KindPaths(kind, slot, path, sizeof path, base, sizeof base))
        return false;
    if (Using[kind][slot][0]) Put(held, sizeof held, Using[kind][slot]);
    else {
        // A note that cannot be read may name a fresh file that could not be made: no file for this lookup (the
        // family reads no rules and keeps no names now), never the earlier family's (ReadMarks says it once).
        if (ReadMarks()) return false;
        // the noted one when it is newer than every one there (it could not be made), else the newest there
        char marked[VF1_ROUTE_CAP + 32];
        bool noted = Marked(base, marked, sizeof marked);
        unsigned newest = NewestFresh(base, held, sizeof held);
        unsigned at = noted ? FreshNumber(base, marked) : 0;
        if (!at && !newest) return Put(out, cap, path);
        if (at > newest) Put(held, sizeof held, marked);
    }
    Put(Using[kind][slot], sizeof Using[kind][slot], held);
    Blocked[kind][slot] = true;
    bool queued = Exists(held), said = WaitLogged[kind][slot];
    // the earlier family's file, then every older fresh file: the fresh file takes the place only once all are gone
    if (!SetAsideAll(kind, slot, !said, true, stuck, sizeof stuck)
        || !SetAsideFresh(base, held, !said, stuck, sizeof stuck)) {
        WaitLogged[kind][slot] = true;
        if (!queued) StartFresh(kind, base, held, stuck, !said);   // gone (a wipe, by hand) or never made: made again
        else NoteHeld(base, held);                                 // noted at the first good read, if it was not
        if (fresh) *fresh = true;
        return Put(out, cap, held);
    }
    if (!KindPaths(kind, slot, path, sizeof path, base, sizeof base)) return false;   // the file's place now
    // The note goes first: one left behind would make the next session take the family's own file for an earlier
    // family's. While it cannot be taken out, the family keeps its fresh file (made now, if it never could be).
    if (DWORD error = Mark(base, "")) {
        char why[300];
        if (!MoveLogged[kind][slot])
            Say("The note that the new family's file is ", held, " could not be taken out of vf1last.new-family.txt "
                "beside vf1last.dll (", ErrorText(error, why, sizeof why), "), so that file is still the one read and "
                "written for now.");
        MoveLogged[kind][slot] = true;
        if (!queued) StartFresh(kind, base, held, path, false);
        if (fresh) *fresh = true;
        return Put(out, cap, held);
    }
    if (queued) {
        if (kind == KIND_LAST && Route.own) { EnsureFolder(Route.parent); EnsureFolder(Route.folder); }
        if (kind == KIND_NUMBERS) vf1_route_make_parents(path);
        if (!vf2_long_MoveFileEx(held, path, MOVEFILE_WRITE_THROUGH)) {      // never over a file that is there
            char why[300];
            DWORD error = GetLastError();
            if (!MoveLogged[kind][slot])
                Say("The new family's file ", held, " could not be moved to ", path, " yet (",
                    ErrorText(error, why, sizeof why), "), so it is still read and written where it is.");
            MoveLogged[kind][slot] = true;
            if (fresh) *fresh = true;
            return Put(out, cap, held);
        }
        Say("The new family's file ", held, " is now ", path, ".");
    }
    Using[kind][slot][0] = 0;
    Blocked[kind][slot] = WaitLogged[kind][slot] = MoveLogged[kind][slot] = false;
    return Put(out, cap, path);
}

static void NewFamily() {
    int slot = CurrentSlot();
    if (!slot) return;
    for (int kind = KIND_LAST; kind <= KIND_NUMBERS; ++kind) {
        char path[VF1_ROUTE_CAP + 32], base[VF1_ROUTE_CAP + 32], stuck[VF1_ROUTE_CAP + 32], left[VF1_ROUTE_CAP + 32];
        char next[VF1_ROUTE_CAP + 32], newest[VF1_ROUTE_CAP + 32];
        if (!KindPaths(kind, slot, path, sizeof path, base, sizeof base)) continue;
        Using[kind][slot][0] = 0;
        Blocked[kind][slot] = WaitLogged[kind][slot] = MoveLogged[kind][slot] = Refused[kind][slot] = false;
        // The families before used fresh files: each is an earlier family's file now, set aside among its family
        // file's ".earlier-<k>.dat" names (the older layout's for the Last Names file). One that cannot be moved is
        // said once (MoveAside) and left exactly as it was: never used again.
        bool freshLeft = !SetAsideFresh(base, nullptr, true, left, sizeof left);
        // Every earlier family's file set aside; one that cannot be moved is said once and left exactly as it was.
        bool fileLeft = !SetAsideAll(kind, slot, true, false, stuck, sizeof stuck);
        // A note of a family before's fresh file left behind would make the next session take this family's own file
        // for an earlier family's: while it cannot be taken out, this family starts a fresh file too.
        DWORD unnoted = !freshLeft && !fileLeft ? Mark(base, "") : 0;
        if (!freshLeft && !fileLeft && !unnoted) continue;
        // The new family starts a fresh file: the next number after every one there (never over a file), noted first.
        // When the note cannot be changed, a family before's line stays in it, and a restart prefers a noted number
        // above every one there: the new family's number is then above that line's, so its own fresh file is never set
        // aside as an earlier family's (the independent review of #334, issuecomment-7872613248). While the note cannot
        // be read, that line may name any number a family before used, even one never made (only noted), so the new
        // family takes FreshMost: a noted number is only ever one FreshNumber knows, never above FreshMost, so after a
        // restart it never outranks the new family's (the independent review of #335, issuecomment-7873493170). Only
        // then: numbers never climb while the note works.
        unsigned k = NewestFresh(base, newest, sizeof newest) + 1;
        if (k <= FreshMost) {
            if (!FreshName(base, k, next, sizeof next)) continue;
            if (Mark(base, next)) {
                char marked[VF1_ROUTE_CAP + 32];
                if (ReadMarks()) {
                    if (FreshName(base, FreshMost, marked, sizeof marked) && !Exists(marked)) k = FreshMost;
                } else if (Marked(base, marked, sizeof marked)) {
                    unsigned stale = FreshNumber(base, marked);
                    if (stale >= k) k = stale + 1;
                }
            }
        }
        // Above FreshMost nothing is looked for (a restart would never find it): no fresh file is started, and the
        // family reads and writes none of its files of this kind until the game is closed (InUse), never a family
        // before's.
        if (k > FreshMost) {
            char top[VF1_ROUTE_CAP + 32];
            if (!FreshName(base, FreshMost, top, sizeof top)) top[0] = 0;
            Refused[kind][slot] = true;
            Say("The new family's fresh file would need a number above 64, the most looked for (", top, " is still "
                "there or noted), so it starts none: until the game is closed none of its family's files of this kind "
                "is read or written, and after a restart ", top, " could be read for it.");
            continue;
        }
        if (!FreshName(base, k, next, sizeof next)) continue;
        WaitLogged[kind][slot] = Blocked[kind][slot] = true;
        Put(Using[kind][slot], sizeof Using[kind][slot], next);
        if (!KindPaths(kind, slot, path, sizeof path, base, sizeof base)) continue;
        if (unnoted) {
            char why[300];
            Say("The note of a family before's fresh file could not be taken out of vf1last.new-family.txt beside "
                "vf1last.dll (", ErrorText(unnoted, why, sizeof why), "), so the new family starts a fresh file, ",
                next, ", too.");
        }
        StartFresh(kind, base, next, fileLeft ? stuck : freshLeft ? left : path, !unnoted);
    }
}

static bool __fastcall FounderHook(void *tree, void *, void *villager) {
    if (Generations() == 0) NewFamily();
    // A candidate already named with the family's name (the candidate's hook gave it) records that name whole:
    // RecordLastOf reads it by the known names, the family's own among them (LoadKnown).
    if (!GiveFamilyName((unsigned char *)villager)) RecordLastOf((unsigned char *)villager);
    return NextFounder(tree, villager);
}

static int __fastcall DateCandidateHook(void *manager, void *, int voice, int gender, int age) {
    int slot = NextDateCandidate(manager, voice, gender, age);
    GiveRandom(Villager(slot), false, HOW_SPOUSE, false);
    return slot;
}

// The Marry button: UpdateParents(matriarch, patriarch); the spouse is the one who is not the current record's first
// parent (the family's head, the founder or the heir).
static bool __fastcall MarryHook(void *tree, void *, void *a, void *b) {
    unsigned char *rec = Record(Generations());
    if (rec) {
        int head = I32(rec, RecParent1 + PeepSlot);
        int sa = SlotOf(a), sb = SlotOf(b);
        unsigned char *spouse = (sa == head && sb != head) ? (unsigned char *)b
                              : (sb == head && sa != head) ? (unsigned char *)a : 0;
        if (spouse && !GiveRandom(spouse, false, HOW_SPOUSE)) RecordLastOf(spouse);
    }
    return NextMarry(tree, a, b);
}

static int __fastcall Visitor1Hook(void *manager, void *, int voice, int gender, int age) {
    int slot = NextVisitor1(manager, voice, gender, age);
    GiveAdopted(Villager(slot), false);
    return slot;
}
static int __fastcall Visitor2Hook(void *manager, void *, int voice, int gender, int age) {
    int slot = NextVisitor2(manager, voice, gender, age);
    GiveAdopted(Villager(slot), false);
    return slot;
}

// For vf1fun.dll: Spawn Child (HOW_BORN: a and b the parents' slots, either -1), the same-sex wedding's spouse
// (HOW_SPOUSE), Adopt Outside Child (HOW_ADOPTED: the family's last name), and a founder (HOW_FOUNDER). `slot` is the person. Returns 1 when a
// last name was given.
extern "C" __declspec(dllexport) int __cdecl VF1Last_Give(int slot, int how, int a, int b) {
    if (!VF1Last_Status.installed) return 0;
    unsigned char *v = Villager(slot);
    if (!v) return 0;
    switch (how) {
    case HOW_SPOUSE: { int r = GiveRandom(v, false, how) ? 1 : 0; if (!r) RecordLastOf(v); return r; }
    case HOW_ADOPTED: return GiveAdopted(v, true) ? 1 : 0;
    case HOW_FOUNDER: return GiveFamilyName(v) ? 1 : 0;
    case HOW_BORN: {
        Prepare();
        unsigned char *pa = a == slot ? 0 : Villager(a), *pb = b == slot ? 0 : Villager(b);
        if (pa == pb) pb = 0;
        unsigned char *father = 0, *mother = 0;
        if (pa) PlaceParent(pa, I32(pa, VGender) != 0, father, mother);
        if (pb) PlaceParent(pb, I32(pb, VGender) != 0, father, mother);
        if (father) Whole((const char *)(father + VName), NameField, ParentWhole[0]);
        if (mother) Whole((const char *)(mother + VName), NameField, ParentWhole[1]);
        return GiveBorn(v, father ? ParentWhole[0] : 0, father ? I32(father, VHead) : 0, father ? I32(father, VBody) : 0,
                        mother ? ParentWhole[1] : 0, mother ? I32(mother, VHead) : 0, mother ? I32(mother, VBody) : 0,
                        true, father ? I32(father, VGender) : 0, mother ? I32(mother, VGender) : 1) ? 1 : 0;
    }
    }
    return 0;
}

// For the tests (tests/test_last_names_dll.py): the last name a whole name carries, by the same rule as
// patcher/vf1_last_names.last_of (stored bytes in, stored bytes out), with the slot's file's "used" names known.
extern "C" __declspec(dllexport) int __cdecl VF1Last_LastOf(const char *whole, char *out, int cap) {
    if (!whole || !out || cap <= 0) return 0;
    Prepare();
    LastOf(whole, out, (unsigned)cap);
    return (int)Len(out);
}
extern "C" __declspec(dllexport) int __cdecl VF1Last_PoolCount() { return (int)VF1_LAST_POOL_COUNT; }
extern "C" __declspec(dllexport) const char *__cdecl VF1Last_PoolName(int i) {
    return i >= 0 && i < (int)VF1_LAST_POOL_COUNT ? VF1LastPool[i] : 0;
}

// ================================================================ verify, plan and install
static HMODULE ThisModule;

static unsigned ImageEnd() {
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + dos->e_lfanew);
    return (unsigned)exe + nt->OptionalHeader.SizeOfImage;
}
static bool InExe(unsigned va) { return va >= 0x400000u && va < ImageEnd(); }
static unsigned JumpTarget(unsigned at) { return at + 5 + *(const int *)(at + 1); }

static bool PinsMatch() {
    if ((unsigned)GetModuleHandleW(0) != 0x400000u) return false;
    unsigned end = ImageEnd();
    for (unsigned i = 0; i < sizeof Pins / sizeof Pins[0]; ++i) {
        const Pin &p = Pins[i];
        if (p.va < 0x401000u || p.va + p.len > end) return false;
        const unsigned char *live = (const unsigned char *)p.va;
        for (unsigned k = 0; k < p.len; ++k) {
            if (k > p.call && k <= p.call + 4) continue;     // the displacement: another companion may have moved it
            if (live[k] != p.bytes[k]) return false;
        }
    }
    return true;
}

static void *Handler(unsigned i) {
    switch (i) {
    case CALL_CONCEPTION: return (void *)&ConceptionHook;
    case CALL_ADOPT_CANDIDATE: return (void *)&AdoptCandidateHook;
    case CALL_FOUNDER: return (void *)&FounderHook;
    case CALL_DATE_CANDIDATE: return (void *)&DateCandidateHook;
    case CALL_MARRY: return (void *)&MarryHook;
    case CALL_VISITOR_1: return (void *)&Visitor1Hook;
    case CALL_VISITOR_2: return (void *)&Visitor2Hook;
    }
    return 0;
}
static void SetNext(unsigned i, unsigned target) {
    switch (i) {
    case CALL_CONCEPTION: NextImpregnate = (ImpregnateFn)target; break;
    case CALL_ADOPT_CANDIDATE: NextAdoptCandidate = (SpawnFn)target; break;
    case CALL_FOUNDER: NextFounder = (TreeOneFn)target; break;
    case CALL_DATE_CANDIDATE: NextDateCandidate = (SpawnFn)target; break;
    case CALL_MARRY: NextMarry = (TreeTwoFn)target; break;
    case CALL_VISITOR_1: NextVisitor1 = (SpawnFn)target; break;
    case CALL_VISITOR_2: NextVisitor2 = (SpawnFn)target; break;
    }
}

static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned len) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, len, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < len; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, len, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, len);
    return restored != FALSE;
}

static bool Install() {
    unsigned char writes[CALL_COUNT][5], originals[CALL_COUNT][5];
    for (unsigned i = 0; i < CALL_COUNT; ++i) {
        const CallHook &h = Calls[i];
        if (*(const unsigned char *)h.site != 0xE8) return false;
        unsigned now = JumpTarget(h.site);
        if (now != h.target && InExe(now)) return false;     // the stock function, or a companion's wrapper of it
        SetNext(i, now);
        writes[i][0] = 0xE8;
        *(int *)(writes[i] + 1) = (int)((unsigned)Handler(i) - (h.site + 5));
    }
    unsigned done = 0;
    for (; done < CALL_COUNT; ++done) {
        Copy(originals[done], (const void *)Calls[done].site, 5);
        if (!WriteCode(Calls[done].site, writes[done], 5)) break;
    }
    if (done == CALL_COUNT) return true;
    for (unsigned j = 0; j < done; ++j) WriteCode(Calls[j].site, originals[j], 5);
    return false;
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 14 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *name = L"settings.ini";
    for (unsigned i = 0; name[i]; ++i) path[n++] = name[i];
    path[n] = 0;
    return GetPrivateProfileIntW(L"Patches", L"LastNames", 0, path) == 1;
}

// Number Duplicate Names Automatically: vf1numbers.dll beside this one, while [Patches] NumberNamesAutomatically=1.
// Without it (the setting off, the file missing or not that DLL) no baby is numbered.
static void LoadNumbers() {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 20 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *ini = L"settings.ini";
    for (unsigned i = 0; ini[i]; ++i) path[n + i] = ini[i];
    path[n + 12] = 0;
    if (GetPrivateProfileIntW(L"Patches", L"NumberNamesAutomatically", 0, path) != 1) return;
    const wchar_t *dll = L"vf1numbers.dll";
    for (unsigned i = 0; i <= 14; ++i) path[n + i] = dll[i];
    HMODULE numbers = LoadLibraryW(path);
    if (!numbers) return;
    NumbersNext = (NumbersNextFn)GetProcAddress(numbers, "VF1Numbers_Next");
    NumbersNumeral = (NumbersNumeralFn)GetProcAddress(numbers, "VF1Numbers_Numeral");
    NumbersGiven = (NumbersGivenFn)GetProcAddress(numbers, "VF1Numbers_Given");
    if (!NumbersNext || !NumbersNumeral || !NumbersGiven) NumbersNext = 0;
}

extern "C" __declspec(dllexport) int __cdecl VF1Last_Startup() {
    static bool started = false;
    if (started) return (int)VF1Last_Status.installed;
    started = true;
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return 0;
    Folder[cut] = 0;
    bool on = SettingOn();
    VF1Last_Status.requested = on ? 1u : 0u;
    if (!on || !PinsMatch() || !Install()) return 0;
    VF1Last_Status.installed = 1;
    LoadNumbers();
    return 1;
}

// A line kept for one person, by their whole name, head, body and sex: their own rule ("person", with the rule after
// the sex) or a last name the player gave them ("given", which Fix wrong last names never changes).
static bool PersonLine(const char **f, const unsigned *fl, unsigned c) {
    return (c == 6 && FieldIs(f[0], fl[0], "person")) || (c == 5 && FieldIs(f[0], fl[0], "given"));
}

// Change Sex and Gender Presentation (vf1gender.dll) tells every companion when a family member's sex changes
// (game 1 = Virtual Families 1). A person's own rule is found by their whole name, head, body AND sex, so each of
// their "person" and "given" lines takes the new sex: their rule keeps following them (their next baby's last name
// included), and so does a last name the player gave them. Nothing else in the file changes; a file that is not a Last
// Names file, or one that could not be read, is never touched. 1 done (or nothing to change), 0 refused.
extern "C" __declspec(dllexport) int __cdecl VvfpFamilyMemberSexChanged(int game, int slot, int oldSex, int newSex) {
    if (game != 1 || oldSex == newSex || (oldSex != 0 && oldSex != 1) || (newSex != 0 && newSex != 1)) return 0;
    unsigned char *v = Villager(slot);
    int save = CurrentSlot();
    if (!v || !save) return 0;
    static char whole[WholeCap], u[4 * WholeCap];
    Whole((const char *)(v + VName), NameField, whole);
    if (!whole[0] || StoredToUtf8(whole, u, sizeof u) <= 0) return 0;
    unsigned un = Len(u);
    int head = I32(v, VHead), body = I32(v, VBody);
    ReadFileFor(save);
    if (!FileGood) return 1;
    static char out[sizeof FileBuf + 8];
    Copy(out, FileBuf, FileLen);
    unsigned changed = 0;
    const char from = oldSex == 1 ? 'F' : 'M', to = newSex == 1 ? 'F' : 'M';
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (!PersonLine(f, fl, c) || fl[1] != un || !Same(f[1], u, un)) return;
        int h, b;
        if (!ToInt(f[2], fl[2], &h) || !ToInt(f[3], fl[3], &b) || h != head || b != body) return;
        if (fl[4] != 1 || f[4][0] != from) return;
        out[f[4] - FileBuf] = to;
        ++changed;
    });
    if (changed) WriteOut(save, out, FileLen);
    return 1;
}

static unsigned PutInt(char *out, int v) {
    char d[12];
    unsigned k = 0, n = 0;
    unsigned u = v < 0 ? 0u - (unsigned)v : (unsigned)v;
    do { d[k++] = (char)('0' + u % 10); u /= 10; } while (u);
    if (v < 0) out[n++] = '-';
    while (k) out[n++] = d[--k];
    return n;
}

// Reset to original (vf1origlook.dll) set the head and body of the family member in `slot` back (they now hold the new
// ones; the sex is theirs now). A person's own rule is found by their whole name, head, body and sex, so each of their
// "person" and "given" lines with the old head and body takes the new ones: their rule keeps following them, and so
// does a last name the player gave them. Nothing else in the
// file changes; a file that is not a Last Names file, or one that could not be read, is never touched. 1 done (or
// nothing to change), 0 refused.
extern "C" __declspec(dllexport) int __cdecl VF1Last_LookChanged(int slot, int oldHead, int oldBody) {
    unsigned char *v = Villager(slot);
    int save = CurrentSlot();
    if (!v || !save) return 0;
    int head = I32(v, VHead), body = I32(v, VBody), sex = I32(v, VGender);
    if (head == oldHead && body == oldBody) return 1;
    static char whole[WholeCap], u[4 * WholeCap];
    Whole((const char *)(v + VName), NameField, whole);
    if (!whole[0] || StoredToUtf8(whole, u, sizeof u) <= 0) return 0;
    unsigned un = Len(u);
    ReadFileFor(save);
    if (!FileGood) return 1;
    static char out[sizeof FileBuf + 4096];
    unsigned m = 0, copied = 0, changed = 0;
    const char own = sex == 1 ? 'F' : 'M';
    EachLine([&](const char **f, unsigned *fl, unsigned c) {
        if (!PersonLine(f, fl, c) || fl[1] != un || !Same(f[1], u, un)) return;
        int h, b;
        if (!ToInt(f[2], fl[2], &h) || !ToInt(f[3], fl[3], &b) || h != oldHead || b != oldBody) return;
        if (fl[4] != 1 || f[4][0] != own || m + (unsigned)(f[2] - FileBuf) - copied + 32 > sizeof out) return;
        unsigned at = (unsigned)(f[2] - FileBuf);
        Copy(out + m, FileBuf + copied, at - copied); m += at - copied;
        m += PutInt(out + m, head);
        out[m++] = '\t';
        m += PutInt(out + m, body);
        copied = (unsigned)(f[3] - FileBuf) + fl[3];
        ++changed;
    });
    if (!changed || m + FileLen - copied > sizeof out) return 1;
    Copy(out + m, FileBuf + copied, FileLen - copied);
    m += FileLen - copied;
    WriteOut(save, out, m);
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
