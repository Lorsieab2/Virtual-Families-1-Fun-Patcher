// vf1skin.dll -- "Skin Tones", the Virtual Families 1 Fun Patcher's companion for one feature (one feature, one DLL).
// docs/SKIN_TONES.md is the whole design; tools/vf1_skin_sites.py proves every address used here.
//
// WHAT IT DOES (the owner's decisions, 2026-11-26). Every family member has a skin tone: one of ten, light to dark
// (Porcelain ... Ebony), or Default/Base Game (the game's own skin). All bare skin is drawn in it -- the house (walking,
// actions, sitting), the portraits (Details, Adoption, the marriage proposal: the big heads and big bodies), the event
// pop-up's portrait, the Family Tree -- and each baby a mother carries is drawn in that baby's own tone (twins and
// triplets each in theirs).
//
// WHO GETS WHICH TONE. Founders, arrivals and everybody already in a family when the setting is first on get a random
// tone of the eleven (Default/Base Game included), from this DLL's own generator (never the game's rand(), so the
// game's own events never shift); with the patcher's Preferred skin tone (settings.ini [SkinTones] PreferredTone 1..10
// or 15, the owner, 2026-11-28) about 4 in 5 of them get that tone instead. A baby's tone is
// rolled ONCE, when the game makes the baby's record (at the conception: CVillager::Impregnate spawns the babies at
// once): with Random inheritance on (settings.ini [SkinTones] RandomInheritance 1..100) that share of babies get any of
// the eleven; otherwise 95% the parents' average RANK + rand(3) - 1, held to the scale; 5% any of the eleven (the
// Virtual Villagers patcher's rule, the game's own head rule on the place on the scale: Default/Base Game first, then
// Porcelain .. Ebony). A parent with no tone counts as the other parent's. Twins and triplets (settings.ini [SkinTones]
// TwinsSame / TwinsInherit / TwinsRandom, 0..100 each, the owner, 2026-12-08): ONE outcome per multiple birth, with the
// chance slider / sum -- Same tone (the others copy the first baby), Each inherits from the parents (each its own head
// rule roll) or Each random (each any of the eleven); all three 0 is Same tone. Nothing depends on sex. A copy the game
// makes of someone (the death behaviour's copy, Next Generation's adult heir) has their tone.
//
// RANDOM NEW PEOPLE (the owner, 2026-12-07: "when rolling random villagers, skin tones should be randomly picked too",
// adoptions by every route and marriage proposals). Every one is made by SpawnSpecificPeep's three-argument wrapper
// 0x48BC60 (skin_spawn.h lists its callers); its entry is hooked, and each person it makes is given a NEW random tone
// at once (the Preferred skin tone 4 in 5), even when the game puts a candidate with the same name in the same slot
// (Try Again, Reject): the certificate and the proposal show it straight away. The game then writes the typed name (the
// Adoption certificate's Adopt 0x436845, the Marry button 0x4382B7) or a last name (vf1last.dll) straight into them:
// the person keeps their tone (same slot, sex, head and body).
//
// THE FILE. The tones are never in the save. They live beside each save FILE, in the Up to 28 Children sidecar's layout
// (vf1kids.cpp), written right after theGameState::Save (temp file, then replace), rotated with the save (N -> N+20),
// naming the FNV-1a 64 hash and size of the save it was written with:
//
//   <save folder>\Virtual Families 1 Patcher Data\Skin Tones\<save file>.dat
//
// One entry per person, the Virtual Villagers patcher's two bytes (value: 0 none, 1..10 the tone, 15 Default/Base Game;
// birth: the tone they were born with or first given, in its low four bits; a twin or triplet not born yet keeps its
// birth's Twins and triplets outcome, 1..3, in the top bits, so the Birth record names it after a load), keyed by the villager slot + sex + name (a rename follows the
// game's CFamilyTree::ChangeName), with up to two Family Tree places (generation, place), so the tree keeps drawing the
// dead and those who left in their tone. A file that does not validate is set aside (".unreadable-<k>.dat"), never
// overwritten or deleted; a file another program holds open is left exactly as it is (and nothing is toned or written
// for that save this session).
//
// HOW IT DRAWS. Each sheet of people is ONE picture the game keeps in memory for everybody; every draw of a cell ends in
// ldwGameWindowImpl::BlitRectWithAlpha 0x404C30. While a toned person is drawn, a blit from a sheet of people is given
// a kept copy of that ONE ROW of the sheet (one head, one outfit) with the skin recoloured (the Virtual Villagers
// patcher's method, number for number, patcher/vf1_skin_art.py: the tone's hue and chroma in OKLCh, the art's own
// shading kept as lightness offsets from the row's middle skin, never ashy), made the first time it is
// needed; the rectangle moves up to the copy's only row. At most 96 MB of copies are kept (least recently used go
// first). The game's own surfaces, its files, and every draw of someone with no tone are never touched.
//
// What is skin comes from a mask picture per sheet ("Skin Masks\<sheet>.png" beside this DLL: a 1-bit picture, white
// where the sheet has bare skin, or an 8-bit greyscale one for a soft-edged mask; it holds no game art). A mask is
// used only when the player's sheet file is the very file it was made from (size and FNV-1a 64, skin_masks.h) and the
// picture is that sheet's size; any other sheet is drawn as the game draws it. A soft mask's pixel gets
// min(255, ceil(mask * 255 / its own alpha)) / 255 of the tone over the game's own colour, and the row's percentiles
// count only the pixels with a share of SkinSolidShare or more (the Virtual Villagers patcher's soft-edged cuts); a
// 1-bit mask's skin is wholly toned. A pixel an 8-bit mask marks SkinOutline (the skin's see-through outline) is
// toned but never counted (Counted). An 8-bit mask of only 0, SkinOutline and 255 is kept in memory at 2 bits a
// pixel (PackMask).
//
// vf1fun.dll loads this DLL (while the SkinTones setting is on) after vf1kids, vf1logs and vf1revive, and calls
// VF1Skin_Startup() once: setting -> verify every pin -> plan -> apply, all or nothing. VF1 has no ASLR. Every buffer
// of code this DLL writes or runs is VirtualProtect-ed PAGE_EXECUTE_READWRITE.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <intrin.h>
#include <math.h>

#include "skin_masks.h"
#include "skin_spawn.h"
#include "skin_tables.h"
#include "vf1skin_sites.h"
#include "../common/save_route.h"
#include "../shared/baby_alike.h"

enum { TONE_NONE = 0, TONE_DEFAULT = 15 };

struct SkinStatus {
    unsigned magic, version;
    unsigned requested;  // the setting is on
    unsigned resolved;   // every pin matched and the plan was made
    unsigned installed;  // every hook is in
    unsigned entries;    // people held now
    unsigned sheets;     // sheets whose mask is in use
    unsigned refused;    // sheets whose file or mask did not match (drawn as the game draws them)
    unsigned rows;       // recoloured rows kept now
    unsigned bytes;      // their pixels' bytes
    unsigned swapped;    // blits given a recoloured row
    unsigned made;       // rows recoloured so far
    unsigned lastLoad;   // 0 none, 1 the save's own file, 2 the backup's, 3 another save of this family, 4 no file
                         // (everybody given a tone), 5 moved aside, 6 shut (left as it is), 7 damaged, not moved
    unsigned lastSave;   // 0 none, 1 written, 2 nothing to write, 3 write failed, 4 shut or not movable: nothing
    unsigned babies;     // babies given a tone this session
    unsigned preferred;  // the Preferred skin tone setting: 0 none, 1..10, 15 Default/Base Game
    unsigned randomPercent;  // Random inheritance: 0 off, else the chance 1..100 (version 4)
    unsigned twinsSame;      // Twins and triplets: the three sliders, 0..100 each (version 5)
    unsigned twinsInherit;
    unsigned twinsRandom;
    unsigned spawnHooked;    // the random-people hook is in (SpawnSpecificPeep's wrapper 0x48BC60)
    unsigned newPeople;      // random new people given a tone by it this session
    unsigned multiples;      // multiple births given a twins outcome this session
};
extern "C" __declspec(dllexport) volatile SkinStatus VF1Skin_Status = { 0x4E4B5356u, 5u, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                                                                         0, 0, 0, 0, 0, 0, 100, 0, 0, 0, 0, 0 };

static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];      // this DLL's folder, with the closing backslash
static wchar_t GameFolder[MAX_PATH];  // the game's folder (the executable's), with the closing backslash

// ================================================================ small helpers
static void Copy(void *dst, const void *src, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const volatile unsigned char *s = (const volatile unsigned char *)src;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}

static void Zero(void *dst, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    for (unsigned i = 0; i < n; ++i) d[i] = 0;
}

static unsigned Length(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }

static bool NameEquals(const char *a, const char *b) {
    for (unsigned i = 0; i < SKIN_VILLAGER_NAME_LEN; ++i) {
        if (a[i] != b[i]) return false;
        if (!a[i]) return true;
    }
    return true;
}

static void CopyName(char *out, const char *name) {     // strncpy(out, name, 25) and a closing NUL
    unsigned i = 0;
    for (; i < SKIN_VILLAGER_NAME_LEN && name[i]; ++i) out[i] = name[i];
    for (; i <= SKIN_VILLAGER_NAME_LEN; ++i) out[i] = 0;
}

static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }

static void Append(wchar_t *out, unsigned cap, const wchar_t *a, const wchar_t *b = 0, const wchar_t *c = 0) {
    unsigned n = 0;
    const wchar_t *parts[3] = { a, b, c };
    for (unsigned k = 0; k < 3; ++k)
        for (const wchar_t *p = parts[k]; p && *p && n + 1 < cap; ++p) out[n++] = *p;
    out[n] = 0;
}

// ---------------------------------------------------------------- the DLL's own log (vf1skin.log beside it)
// `fmt`'s first "%u" is `a`, its second `b`; its "%s" is `s` (a file's path).
static bool LogStarted;
static void Log(const char *fmt, unsigned a = 0, unsigned b = 0, const char *s = 0) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"vf1skin.log");
    char line[VF1_ROUTE_CAP + 200];   // room for a tones file's whole path (save_route.h)
    unsigned len = 0, which = 0;
    for (const char *f = fmt; *f && len + 14 < sizeof(line); ++f) {
        if (f[0] == '%' && f[1] == 'u') {
            char d[12];
            unsigned k = 0, v = which++ ? b : a;
            do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
            while (k) line[len++] = d[--k];
            ++f;
        } else if (f[0] == '%' && f[1] == 's') {
            for (const char *p = s; p && *p && len + 14 < sizeof(line); ++p) line[len++] = *p;
            ++f;
        } else {
            line[len++] = *f;
        }
    }
    line[len++] = '\r';
    line[len++] = '\n';
    HANDLE h = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    DWORD written = 0;
    WriteFile(h, line, len, &written, 0);
    CloseHandle(h);
}

// ================================================================ the game
static unsigned char *Manager() { return (unsigned char *)SKIN_VILLAGER_MANAGER; }
static unsigned char *Tree() { return (unsigned char *)SKIN_FAMILY_TREE; }
static unsigned char *GameState() { return *(unsigned char **)SKIN_GAME_STATE_INSTANCE; }

static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)SKIN_HOUSEHOLD_SLOTS) return 0;
    return Manager() + SKIN_VILLAGER_ARRAY_OFFSET + (unsigned)slot * SKIN_VILLAGER_STRIDE;
}

static int SlotOf(const void *villager) {
    if (!villager) return -1;
    unsigned off = (unsigned)villager - (unsigned)(Manager() + SKIN_VILLAGER_ARRAY_OFFSET);
    if (off % SKIN_VILLAGER_STRIDE || off / SKIN_VILLAGER_STRIDE >= SKIN_HOUSEHOLD_SLOTS) return -1;
    return (int)(off / SKIN_VILLAGER_STRIDE);
}

static bool Reserved(int slot) {      // a baby not born yet holds its slot (its record is hidden until the birth)
    const unsigned char *gs = GameState();
    for (int k = 0; gs && k < 3; ++k)
        if (I32(gs, SKIN_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k) == slot) return true;
    return false;
}

static bool Exists(int slot) {
    const unsigned char *v = Villager(slot);
    return v && (v[SKIN_VILLAGER_PRESENT] || Reserved(slot)) && v[SKIN_VILLAGER_NAME] != 0;
}

static int Generations() {
    int g = I32(Tree(), 0);
    return g < 0 || g > (int)SKIN_TREE_GENERATIONS ? 0 : g;
}

static unsigned char *Record(int gen) {
    if (gen < 1 || gen > Generations()) return 0;
    return Tree() + (unsigned)gen * SKIN_FAMILY_RECORD_SIZE - SKIN_FAMILY_RECORD_BASE;
}

enum { PLACES = 2 + (int)SKIN_TREE_CHILDREN };      // 0 parent 1, 1 parent 2, 2..7 the six children
static unsigned char *Peep(unsigned char *rec, int place) {
    if (place == 0) return rec + SKIN_RECORD_PARENT1;
    if (place == 1) return rec + SKIN_RECORD_PARENT2;
    return rec + SKIN_RECORD_CHILDREN + (unsigned)(place - 2) * SKIN_PEEP_RECORD_SIZE;
}

static int PlaceCount(const unsigned char *rec) {
    int n = I32(rec, SKIN_RECORD_CHILD_COUNT);
    return 2 + (n < 0 ? 0 : n > (int)SKIN_TREE_CHILDREN ? (int)SKIN_TREE_CHILDREN : n);
}

// A tree entry's generation and place from its address (the tree is one static array).
static bool PlaceOf(const unsigned char *peep, int *gen, int *place) {
    unsigned off = (unsigned)peep - (unsigned)Tree();
    if ((unsigned)peep < (unsigned)Tree() || off < SKIN_RECORD_PARENT1) return false;
    int g = (int)((off + SKIN_FAMILY_RECORD_BASE) / SKIN_FAMILY_RECORD_SIZE);
    if (g < 1 || g > (int)SKIN_TREE_GENERATIONS) return false;
    unsigned in = off + SKIN_FAMILY_RECORD_BASE - (unsigned)g * SKIN_FAMILY_RECORD_SIZE;
    int p = -1;
    if (in == SKIN_RECORD_PARENT1) p = 0;
    else if (in == SKIN_RECORD_PARENT2) p = 1;
    else if (in >= SKIN_RECORD_CHILDREN && (in - SKIN_RECORD_CHILDREN) % SKIN_PEEP_RECORD_SIZE == 0
             && (in - SKIN_RECORD_CHILDREN) / SKIN_PEEP_RECORD_SIZE < SKIN_TREE_CHILDREN)
        p = 2 + (int)((in - SKIN_RECORD_CHILDREN) / SKIN_PEEP_RECORD_SIZE);
    if (p < 0) return false;
    *gen = g;
    *place = p;
    return true;
}

// ================================================================ the DLL's own random numbers
static unsigned RandomState;
static void Seed() {
    LARGE_INTEGER c;
    QueryPerformanceCounter(&c);
    RandomState = c.LowPart ^ (c.HighPart * 0x9E3779B9u) ^ GetTickCount() ^ (GetCurrentProcessId() << 16);
    if (!RandomState) RandomState = 0x2545F491u;
}
static unsigned Random(unsigned n) {        // xorshift32, 0..n-1
    unsigned x = RandomState;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    RandomState = x;
    return (unsigned)(((unsigned long long)x * n) >> 32);
}

// THE SCALE (the Virtual Villagers patcher's skin_tone_rules.h; the owner, 2026-12-04): Default/Base Game (15, the
// game's own skin) is a tone like the others and FIRST on the scale, then Porcelain .. Ebony. A RANK is a place on it,
// 1..SKIN_SCALE; the head rule and every random roll work on ranks. The tone numbers themselves never changed.
enum { SKIN_SCALE = SKIN_TONE_COUNT + 1 };
static bool IsTone(int tone) { return (tone >= 1 && tone <= SKIN_TONE_COUNT) || tone == TONE_DEFAULT; }
static int Rank(int tone) { return tone == TONE_DEFAULT ? 1 : IsTone(tone) ? tone + 1 : 0; }
static int ToneAt(int rank) {
    rank = rank < 1 ? 1 : rank > SKIN_SCALE ? SKIN_SCALE : rank;
    return rank == 1 ? TONE_DEFAULT : rank - 1;
}

// The patcher's "Preferred skin tone" (settings.ini [SkinTones] PreferredTone, the owner, 2026-11-28): 0 no preference,
// else a tone (1..10, or 15 Default/Base Game). With one, 4 in 5 randomly made family members get it and the rest one of
// the other ten; babies always inherit (Newborn, below), whatever the preference.
static int PreferredTone;
enum { PREFERRED_IN = 80, PREFERRED_OF = 100 };
// Random inheritance (settings.ini [SkinTones] RandomInheritance, the owner, 2026-12-04): 0 off, else the chance 1..100
// that a baby gets any of the eleven instead of the head rule.
static unsigned RandomPercent;

// The Virtual Villagers patcher's vvfp_skin_tone_random: with no preference each of the eleven alike; with one, 80 in
// 100 get it and the other 20 one of the OTHER ten (never the preferred one), so exactly 4 in 5 have it.
static int RandomTone() {
    const int want = Rank(PreferredTone);
    if (!want) return ToneAt((int)Random(SKIN_SCALE) + 1);
    if (Random(PREFERRED_OF) < PREFERRED_IN) return PreferredTone;
    const int other = (int)Random(SKIN_SCALE - 1) + 1;
    return ToneAt(other >= want ? other + 1 : other);
}

// The Virtual Villagers patcher's rule (skin_tone_rules.h vvfp_skin_tone_inherit, on ranks): `father`, `mother` tones,
// anything else for not known.
static int Inherit(int father, int mother) {
    father = Rank(father);
    mother = Rank(mother);
    unsigned r100 = Random(100), r3 = Random(3), rn = Random(SKIN_SCALE);
    if (r100 < 5 || (!father && !mother)) return ToneAt((int)rn + 1);
    if (!father) father = mother;
    if (!mother) mother = father;
    return ToneAt((father + mother) / 2 + (int)r3 - 1);
}

// vvfp_skin_tone_newborn: Random inheritance's share of babies get any of the eleven; the rest the head rule.
static int Newborn(int father, int mother) {
    if (RandomPercent && Random(100) < RandomPercent) return ToneAt((int)Random(SKIN_SCALE) + 1);
    return Inherit(father, mother);
}

// Twins and triplets (settings.ini [SkinTones] TwinsSame / TwinsInherit / TwinsRandom, the owner, 2026-12-08: "twins and
// triplets can get either the same skin tone, inherit from parents or random skin tone ... PUT A SLIDER SO WE CAN
// ADJUST THE CHANCE OF EACH OUTCOME"): one outcome per multiple birth, chance slider / sum; all three 0: Same tone.
// Default Patches 100 / 0 / 0 (twins copy the first, as before); Owner's Defaults 100 / 100 / 100.
enum { TWINS_NONE = 0, TWINS_SAME = 1, TWINS_INHERIT = 2, TWINS_RANDOM = 3 };
static unsigned TwinsWeight[3] = { 100, 0, 0 };

static int TwinsOutcome() {
    const unsigned sum = TwinsWeight[0] + TwinsWeight[1] + TwinsWeight[2];
    if (!sum || sum == TwinsWeight[0]) return TWINS_SAME;       // no roll when only one outcome can come
    const unsigned r = Random(sum);
    if (r < TwinsWeight[0]) return TWINS_SAME;
    return r < TwinsWeight[0] + TwinsWeight[1] ? TWINS_INHERIT : TWINS_RANDOM;
}

// ================================================================ the people
// One entry, exactly as the file holds it (patcher/vf1_skin_tones.py ENTRY is the same table).
struct Entry {
    int slot;              // the villager slot while they are in the house, else -1
    int gender;            // 0 male, 1 female
    char name[26];         // the stored name (25 bytes) and a NUL
    unsigned char tone;    // 0 none, 1..10, 15 Default/Base Game
    unsigned char birth;   // the tone they were born with or first given (0 none)
    int head, body;        // as last seen
    int gen[2], place[2];  // their Family Tree places (generation 0: none)
    unsigned person;       // the same person (a copy the game made of them shares it)
};
enum { kEntry = 64, kMaxEntries = 400 };
typedef char EntrySizeCheck[sizeof(Entry) == kEntry ? 1 : -1];
static const unsigned kBirthAt = 35;              // the birth byte's place in an entry
typedef char BirthAtCheck[FIELD_OFFSET(Entry, birth) == kBirthAt ? 1 : -1];

static Entry Entries[kMaxEntries];
static unsigned EntryCount;
static unsigned NextPerson = 1;
static int SlotEntry[SKIN_HOUSEHOLD_SLOTS];       // index + 1 into Entries of each slot's person, 0 for none
static bool Suspended;                            // the save's file is shut: nothing toned, nothing written
static bool Fresh[SKIN_HOUSEHOLD_SLOTS];          // the slot's person was made by the random-people hook (NewPerson)
// A baby's multiple birth's TWINS_* outcome, decided at the conception. While the baby is still unborn the file keeps
// it in the top bits of the entry's birth byte (kTwinsShift), so the Birth record names it even after a save and load.
static unsigned char BabyTwins[SKIN_HOUSEHOLD_SLOTS];
static const unsigned kTwinsShift = 4;
static const unsigned char kBirthTone = 0x0F;

static void ClearEntries() {
    EntryCount = 0;
    for (unsigned s = 0; s < SKIN_HOUSEHOLD_SLOTS; ++s) {
        SlotEntry[s] = 0;
        Fresh[s] = false;
        BabyTwins[s] = TWINS_NONE;
    }
    VF1Skin_Status.entries = 0;
}

static bool IsVillager(const Entry &e, const unsigned char *v) {
    return e.gender == I32(v, SKIN_VILLAGER_GENDER) && NameEquals(e.name, (const char *)(v + SKIN_VILLAGER_NAME));
}

static bool IsPeep(const Entry &e, const unsigned char *peep) {
    return peep[SKIN_PEEP_VALID] && e.gender == I32(peep, SKIN_PEEP_GENDER) && NameEquals(e.name, (const char *)peep);
}

static bool HasPlace(const Entry &e, int gen, int place) {
    return (e.gen[0] == gen && e.place[0] == place) || (e.gen[1] == gen && e.place[1] == place);
}

static void AddPlace(Entry &e, int gen, int place) {
    if (HasPlace(e, gen, place)) return;
    int k = e.gen[0] == 0 ? 0 : 1;
    e.gen[k] = gen;
    e.place[k] = place;
}

static Entry *SlotPerson(int slot) {
    const unsigned char *v = Villager(slot);
    if (!v) return 0;
    int i = SlotEntry[slot] - 1;
    if (i >= 0 && (unsigned)i < EntryCount && Entries[i].slot == slot && IsVillager(Entries[i], v)) return &Entries[i];
    SlotEntry[slot] = 0;
    for (unsigned k = 0; k < EntryCount; ++k)
        if (Entries[k].slot == slot && IsVillager(Entries[k], v)) {
            SlotEntry[slot] = (int)k + 1;
            return &Entries[k];
        }
    return 0;
}

static void Reindex() {
    for (unsigned s = 0; s < SKIN_HOUSEHOLD_SLOTS; ++s) SlotEntry[s] = 0;
    VF1Skin_Status.entries = EntryCount;
}

static void Remove(unsigned i) {
    for (unsigned k = i; k + 1 < EntryCount; ++k) Entries[k] = Entries[k + 1];
    --EntryCount;
    Reindex();
}

// Room for one more: the first one with no slot and no tree place goes, else the first with no slot.
static Entry *NewEntry() {
    if (EntryCount >= kMaxEntries) {
        unsigned drop = kMaxEntries;
        for (unsigned i = 0; i < EntryCount && drop == kMaxEntries; ++i)
            if (Entries[i].slot < 0 && !Entries[i].gen[0] && !Entries[i].gen[1]) drop = i;
        for (unsigned i = 0; i < EntryCount && drop == kMaxEntries; ++i)
            if (Entries[i].slot < 0) drop = i;
        if (drop == kMaxEntries) return 0;
        Remove(drop);
    }
    Entry &e = Entries[EntryCount++];
    Zero(&e, sizeof e);
    e.slot = -1;
    VF1Skin_Status.entries = EntryCount;
    return &e;
}

// Whoever held this slot before is not in it any more (their tree places keep them).
static void Detach(int slot) {
    for (unsigned k = 0; k < EntryCount; ++k)
        if (Entries[k].slot == slot) Entries[k].slot = -1;
    if (slot >= 0 && slot < (int)SKIN_HOUSEHOLD_SLOTS) SlotEntry[slot] = 0;
}

static Entry *Bind(int slot, int tone, int birth, unsigned person) {
    const unsigned char *v = Villager(slot);
    Detach(slot);
    Fresh[slot] = false;                          // somebody new in the slot
    BabyTwins[slot] = TWINS_NONE;
    Entry *e = NewEntry();
    if (!e) return 0;
    e->slot = slot;
    e->gender = I32(v, SKIN_VILLAGER_GENDER);
    CopyName(e->name, (const char *)(v + SKIN_VILLAGER_NAME));
    e->head = I32(v, SKIN_VILLAGER_HEAD);
    e->body = I32(v, SKIN_VILLAGER_BODY);
    e->tone = (unsigned char)tone;
    e->birth = (unsigned char)birth;
    e->person = person ? person : NextPerson++;
    SlotEntry[slot] = (int)(e - Entries) + 1;
    return e;
}

// A parent's tone for the head rule: 1..10 or 15 (Default/Base Game, rank 1); 0 when none is kept yet.
static int NumericTone(const Entry *e) { return e && IsTone(e->tone) ? e->tone : 0; }

// The current generation's two parents, when a new villager's own parents are exactly them (vf1fun's Spawn Child):
// their tones; otherwise 0.
static bool CoupleTones(const unsigned char *v, int *a, int *b) {
    unsigned char *rec = Record(Generations());
    if (!rec) return false;
    const char *p1 = (const char *)(v + SKIN_VILLAGER_PARENT1_NAME), *p2 = (const char *)(v + SKIN_VILLAGER_PARENT2_NAME);
    unsigned char *t1 = Peep(rec, 0), *t2 = Peep(rec, 1);
    if (!p1[0] || !p2[0] || !t1[SKIN_PEEP_VALID] || !t2[SKIN_PEEP_VALID]) return false;
    bool same = (NameEquals(p1, (const char *)t1) && NameEquals(p2, (const char *)t2))
             || (NameEquals(p1, (const char *)t2) && NameEquals(p2, (const char *)t1));
    if (!same) return false;
    *a = NumericTone(I32(t1, SKIN_PEEP_SLOT) >= 0 ? SlotPerson(I32(t1, SKIN_PEEP_SLOT)) : 0);
    *b = NumericTone(I32(t2, SKIN_PEEP_SLOT) >= 0 ? SlotPerson(I32(t2, SKIN_PEEP_SLOT)) : 0);
    return true;
}

// A villager who has no entry yet: a copy the game made of someone keeps their tone; a child of the couple (vf1fun's
// Spawn Child) inherits; anyone else is given a random tone. Babies are given theirs at the conception (BabiesMade).
static Entry *Newcomer(int slot) {
    const unsigned char *v = Villager(slot);
    // A random new person whose name the game (or a companion) then wrote straight into them -- the Adoption
    // certificate's typed name (0x436845), the Marry button's (0x4382B7), a last name (vf1last.dll), vf1fun's Adopt
    // Outside Child name -- is the same person, in the same slot with the same sex, head and body: their tone stays.
    if (Fresh[slot])
        for (unsigned k = 0; k < EntryCount; ++k) {
            Entry &e = Entries[k];
            if (e.slot != slot || e.gender != I32(v, SKIN_VILLAGER_GENDER) || e.head != I32(v, SKIN_VILLAGER_HEAD)
                || e.body != I32(v, SKIN_VILLAGER_BODY))
                continue;
            CopyName(e.name, (const char *)(v + SKIN_VILLAGER_NAME));
            SlotEntry[slot] = (int)k + 1;
            return &e;
        }
    for (int t = 0; t < (int)SKIN_HOUSEHOLD_SLOTS; ++t) {
        // (the original may be hidden by now: the Next Generation accept hides everybody but the heir's adult copy)
        const unsigned char *o = Villager(t);
        if (t == slot || !o[SKIN_VILLAGER_NAME]) continue;
        if (I32(o, SKIN_VILLAGER_HEAD) != I32(v, SKIN_VILLAGER_HEAD) || I32(o, SKIN_VILLAGER_BODY) != I32(v, SKIN_VILLAGER_BODY))
            continue;
        Entry *source = SlotPerson(t);
        if (source && IsVillager(*source, v)) {
            Entry copy = *source;
            return Bind(slot, copy.tone, copy.birth, copy.person);
        }
    }
    int a = 0, b = 0;
    int tone = CoupleTones(v, &a, &b) ? Newborn(a, b) : RandomTone();
    Entry *e = Bind(slot, tone, tone, 0);
    // The Family History log (vf1logs.dll, when it is there): their first tone, once per person ("Appearance changed",
    // Old skin tone "(none)", How "First seen"). The kept entry means it is never given, nor written, twice.
    typedef void (__cdecl *LogsEventFn)(int kind, int who, int a, int b);
    HMODULE logs = e ? GetModuleHandleW(L"vf1logs.dll") : 0;
    LogsEventFn event = logs ? (LogsEventFn)GetProcAddress(logs, "VF1Logs_Event") : 0;
    if (event) event(10, slot, 0, tone);   // vf1logs.cpp EV_FIRST_TONE
    return e;
}

// A random new person the game has just made (the random-people hook, below): a NEW random tone, also their birth tone,
// whoever held the slot before -- a candidate of the same name in the same slot (Try Again, Reject) rolls again. Their
// arrival record in the Family History log names it (vf1logs.dll asks VF1Skin_Get), so no "First seen" is written.
static void NewPerson(int slot) {
    if (Suspended || slot < 0 || slot >= (int)SKIN_HOUSEHOLD_SLOTS || !Villager(slot)[SKIN_VILLAGER_NAME]) return;
    const int tone = RandomTone();
    if (!Bind(slot, tone, tone, 0)) return;
    Fresh[slot] = true;
    ++VF1Skin_Status.newPeople;
}

static Entry *Person(int slot) {
    if (Suspended || !Exists(slot)) return 0;
    Entry *e = SlotPerson(slot);
    if (!e) e = Newcomer(slot);
    if (e) {
        const unsigned char *v = Villager(slot);
        e->head = I32(v, SKIN_VILLAGER_HEAD);
        e->body = I32(v, SKIN_VILLAGER_BODY);
    }
    return e;
}

// Who a Family Tree entry is: the person in the house it names (its villager slot, while the name and sex are theirs),
// the person who has this place, or the same person one generation over (Next Generation's heir is a child of one
// generation and a parent of the next). 0 when nobody is held for it.
static Entry *TreePerson(const unsigned char *peep, int g, int p) {
    int slot = I32(peep, SKIN_PEEP_SLOT);
    if (slot >= 0 && Exists(slot)) {
        Entry *e = Person(slot);
        if (e && IsPeep(*e, peep)) return e;
    }
    for (unsigned k = 0; k < EntryCount; ++k)
        if (HasPlace(Entries[k], g, p) && IsPeep(Entries[k], peep)) return &Entries[k];
    for (unsigned k = 0; k < EntryCount; ++k) {
        const Entry &e = Entries[k];
        if (!IsPeep(e, peep) || e.head != I32(peep, SKIN_PEEP_HEAD) || e.body != I32(peep, SKIN_PEEP_BODY)) continue;
        for (int j = 0; j < 2; ++j)
            if (e.gen[j] && (e.gen[j] == g + 1 || e.gen[j] == g - 1) && (e.place[j] < 2) != (p < 2))
                return &Entries[k];
    }
    return 0;
}

// The tree places of everybody held; for every tree entry of every generation nobody holds yet (`everyone`: the first
// load of a family), a random tone.
static void TreePass(bool everyone) {
    int gens = Generations();
    for (int g = 1; g <= gens; ++g) {
        unsigned char *rec = Record(g);
        if (!rec || !rec[0]) continue;
        int n = PlaceCount(rec);
        for (int p = 0; p < n; ++p) {
            unsigned char *peep = Peep(rec, p);
            if (!peep[SKIN_PEEP_VALID]) continue;
            Entry *e = TreePerson(peep, g, p);
            if (e) { AddPlace(*e, g, p); continue; }
            if (!everyone) continue;
            Entry *made = NewEntry();
            if (!made) return;
            made->gender = I32(peep, SKIN_PEEP_GENDER);
            CopyName(made->name, (const char *)peep);
            made->head = I32(peep, SKIN_PEEP_HEAD);
            made->body = I32(peep, SKIN_PEEP_BODY);
            made->tone = made->birth = (unsigned char)RandomTone();
            made->person = NextPerson++;
            AddPlace(*made, g, p);
        }
    }
}

static void Reconcile(bool everyone) {
    for (int s = 0; s < (int)SKIN_HOUSEHOLD_SLOTS; ++s) Person(s);
    TreePass(everyone);
}

// Before a save: only who is in the house or in the tree is kept.
static void Tidy() {
    Reconcile(false);
    for (unsigned i = 0; i < EntryCount;) {
        Entry &e = Entries[i];
        if (e.slot >= 0 && !(Exists(e.slot) && IsVillager(e, Villager(e.slot)))) e.slot = -1;
        for (int k = 0; k < 2; ++k) {
            unsigned char *rec = Record(e.gen[k]);
            if (!rec || e.place[k] < 0 || e.place[k] >= PlaceCount(rec) || !IsPeep(e, Peep(rec, e.place[k]))) {
                e.gen[k] = 0;
                e.place[k] = 0;
            }
        }
        if (!e.gen[0] && e.gen[1]) { e.gen[0] = e.gen[1]; e.place[0] = e.place[1]; e.gen[1] = e.place[1] = 0; }
        if (e.slot < 0 && !e.gen[0]) { Remove(i); continue; }
        ++i;
    }
    Reindex();
}

// ---------------------------------------------------------------- the tone a draw uses
static unsigned Drawn(const Entry *e) { return e && e->tone >= 1 && e->tone <= SKIN_TONE_COUNT ? e->tone : 0; }

static unsigned __cdecl ToneForSlot(int slot) {
    if (Suspended) return 0;
    return Drawn(Person(slot));
}

// Someone the portrait or the event picture draws who is not in the house now (the record is no longer present: they
// died or left, the picture still names them), or a record outside the villager array: the person kept for them --
// still bound to the slot they had, else the one entry of their sex, stored name, head and body. Never a new entry, so
// nobody is given a tone by being drawn after they have gone; 0 when nobody (or more than one person) fits.
static Entry *FormerPerson(const unsigned char *v, int slot) {
    if (!v[SKIN_VILLAGER_NAME]) return 0;
    if (slot >= 0) {
        Entry *e = SlotPerson(slot);
        if (e) return e;
    }
    Entry *found = 0;
    for (unsigned k = 0; k < EntryCount; ++k) {
        Entry &e = Entries[k];
        if (!IsVillager(e, v) || e.head != I32(v, SKIN_VILLAGER_HEAD) || e.body != I32(v, SKIN_VILLAGER_BODY)) continue;
        if (found && found->person != e.person) return 0;
        found = &e;
    }
    return found;
}

static unsigned __cdecl ToneForVillager(const unsigned char *v) {
    if (Suspended || !v) return 0;
    const int slot = SlotOf(v);
    if (slot >= 0 && Exists(slot)) return ToneForSlot(slot);
    return Drawn(FormerPerson(v, slot));
}

static unsigned __cdecl ToneForPeep(const unsigned char *peep) {
    int gen = 0, place = 0;
    if (Suspended || !peep[SKIN_PEEP_VALID]) return 0;
    if (!PlaceOf(peep, &gen, &place)) {
        // not one of the tree's own entries: a record another companion draws with the tree's own code (vf1revive's
        // remarried partner's late spouse, under the spouse): the person in the house it names
        int slot = I32(peep, SKIN_PEEP_SLOT);
        Entry *e = slot >= 0 && Exists(slot) ? Person(slot) : 0;
        return e && IsPeep(*e, peep) ? Drawn(e) : 0;
    }
    Entry *e = TreePerson(peep, gen, place);
    if (!e) return 0;
    AddPlace(*e, gen, place);
    return Drawn(e);
}

// The babies a mother carries: theGameState's reserved slots hold the babies of the one pregnancy there is, and the
// carried-items draw 0x48A100 draws one bundle (carrying.png cell 3) for each, in the slots' order (0x48A169 the
// first, 0x48A190 the second of twins or triplets, 0x48A1B4 the third; the birth 0x48C129.. frees them in the same
// order): bundle k is the baby in reserved slot k, drawn in that baby's own tone.
enum { SKIN_RESERVED_BABIES = 3 };
static unsigned __cdecl BabyTone(const unsigned char *mother, unsigned k) {
    if (Suspended || !mother || !I32(mother, SKIN_VILLAGER_PREGNANT) || k >= SKIN_RESERVED_BABIES) return 0;
    const unsigned char *gs = GameState();
    if (!gs) return 0;
    int baby = I32(gs, SKIN_GAME_STATE_RESERVED_BABY + 4u * k);
    return baby >= 0 && baby < (int)SKIN_HOUSEHOLD_SLOTS && Exists(baby) ? Drawn(Person(baby)) : 0;
}

// ================================================================ the masks (a 1-bit or 8-bit greyscale PNG each)
// inflate: RFC 1951, the whole stream into one buffer of the size the picture needs.
struct Bits { const unsigned char *p, *end; unsigned bit, n; bool bad; };
static unsigned Take(Bits &b, unsigned n) {
    while (b.n < n) {
        if (b.p >= b.end) { b.bad = true; return 0; }
        b.bit |= (unsigned)*b.p++ << b.n;
        b.n += 8;
    }
    unsigned v = b.bit & ((1u << n) - 1);
    b.bit >>= n;
    b.n -= n;
    return v;
}
struct Huffman { unsigned short count[16], symbol[320]; };
static bool Build(Huffman &h, const unsigned char *lengths, unsigned n) {
    unsigned short offs[16];
    for (unsigned k = 0; k < 16; ++k) h.count[k] = 0;
    for (unsigned k = 0; k < n; ++k) ++h.count[lengths[k]];
    if (h.count[0] == n) return true;
    int left = 1;
    for (unsigned len = 1; len < 16; ++len) {
        left <<= 1;
        left -= h.count[len];
        if (left < 0) return false;
    }
    offs[1] = 0;
    for (unsigned len = 1; len < 15; ++len) offs[len + 1] = (unsigned short)(offs[len] + h.count[len]);
    for (unsigned k = 0; k < n; ++k)
        if (lengths[k]) h.symbol[offs[lengths[k]]++] = (unsigned short)k;
    return true;
}
static int Decode(Bits &b, const Huffman &h) {
    int code = 0, first = 0, index = 0;
    for (unsigned len = 1; len < 16; ++len) {
        code |= (int)Take(b, 1);
        int count = h.count[len];
        if (code - count < first) return h.symbol[index + (code - first)];
        index += count;
        first += count;
        first <<= 1;
        code <<= 1;
        if (b.bad) return -1;
    }
    return -1;
}
static const unsigned short LengthBase[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59,
                                               67, 83, 99, 115, 131, 163, 195, 227, 258 };
static const unsigned char LengthExtra[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4,
                                               5, 5, 5, 5, 0 };
static const unsigned short DistBase[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513,
                                             769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
static const unsigned char DistExtra[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10,
                                             11, 11, 12, 12, 13, 13 };

static bool Codes(Bits &b, unsigned char *out, unsigned cap, unsigned &at, const Huffman &lit, const Huffman &dist) {
    for (;;) {
        int sym = Decode(b, lit);
        if (sym < 0 || b.bad) return false;
        if (sym < 256) {
            if (at >= cap) return false;
            out[at++] = (unsigned char)sym;
        } else if (sym == 256) {
            return true;
        } else {
            sym -= 257;
            if (sym >= 29) return false;
            unsigned len = LengthBase[sym] + Take(b, LengthExtra[sym]);
            int d = Decode(b, dist);
            if (d < 0 || d >= 30 || b.bad) return false;
            unsigned back = DistBase[d] + Take(b, DistExtra[d]);
            if (b.bad || back > at || len > cap - at) return false;
            for (unsigned k = 0; k < len; ++k, ++at) out[at] = out[at - back];
        }
    }
}

static bool Inflate(const unsigned char *in, unsigned n, unsigned char *out, unsigned cap, unsigned *made) {
    Bits b = { in, in + n, 0, 0, false };
    unsigned at = 0;
    Huffman lit = {}, dist = {};             // the calling thread's own (the pre-warm worker reads masks too)
    for (;;) {
        unsigned last = Take(b, 1), type = Take(b, 2);
        if (b.bad) return false;
        if (type == 0) {
            b.bit = 0;
            b.n = 0;
            if (b.end - b.p < 4) return false;
            unsigned len = b.p[0] | b.p[1] << 8, nlen = b.p[2] | b.p[3] << 8;
            b.p += 4;
            if (len != (~nlen & 0xFFFF) || (unsigned)(b.end - b.p) < len || len > cap - at) return false;
            Copy(out + at, b.p, len);
            b.p += len;
            at += len;
        } else if (type == 1) {
            unsigned char lengths[288];
            unsigned k = 0;
            for (; k < 144; ++k) lengths[k] = 8;
            for (; k < 256; ++k) lengths[k] = 9;
            for (; k < 280; ++k) lengths[k] = 7;
            for (; k < 288; ++k) lengths[k] = 8;
            Build(lit, lengths, 288);
            for (k = 0; k < 30; ++k) lengths[k] = 5;
            Build(dist, lengths, 30);
            if (!Codes(b, out, cap, at, lit, dist)) return false;
        } else if (type == 2) {
            static const unsigned char order[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };
            unsigned nlen = Take(b, 5) + 257, ndist = Take(b, 5) + 1, ncode = Take(b, 4) + 4;
            if (b.bad || nlen > 286 || ndist > 30) return false;
            unsigned char lengths[320];
            Zero(lengths, sizeof lengths);
            for (unsigned k = 0; k < ncode; ++k) lengths[order[k]] = (unsigned char)Take(b, 3);
            Huffman code;
            if (!Build(code, lengths, 19)) return false;
            Zero(lengths, sizeof lengths);
            for (unsigned k = 0; k < nlen + ndist;) {
                int sym = Decode(b, code);
                if (sym < 0 || b.bad) return false;
                if (sym < 16) { lengths[k++] = (unsigned char)sym; continue; }
                unsigned char v = 0;
                unsigned rep;
                if (sym == 16) {
                    if (!k) return false;
                    v = lengths[k - 1];
                    rep = 3 + Take(b, 2);
                } else if (sym == 17) {
                    rep = 3 + Take(b, 3);
                } else {
                    rep = 11 + Take(b, 7);
                }
                if (k + rep > nlen + ndist) return false;
                while (rep--) lengths[k++] = v;
            }
            if (!lengths[256] || !Build(lit, lengths, nlen) || !Build(dist, lengths + nlen, ndist)) return false;
            if (!Codes(b, out, cap, at, lit, dist)) return false;
        } else {
            return false;
        }
        if (last) break;
    }
    *made = at;
    return true;
}

static unsigned Crc32(const unsigned char *p, unsigned n, unsigned crc = 0xFFFFFFFFu) {
    for (unsigned i = 0; i < n; ++i) {
        crc ^= p[i];
        for (int k = 0; k < 8; ++k) crc = crc & 1 ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
    }
    return crc;
}
static unsigned Big32(const unsigned char *p) { return (unsigned)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

static unsigned char *ReadWhole(const wchar_t *path, unsigned *size, unsigned most) {
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return 0;
    DWORD high = 0, low = GetFileSize(h, &high);
    unsigned char *data = 0;
    if (low != INVALID_FILE_SIZE && !high && low && low <= most)
        data = (unsigned char *)VirtualAlloc(0, low, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    DWORD got = 0;
    if (data && (!ReadFile(h, data, low, &got, 0) || got != low)) {
        VirtualFree(data, 0, MEM_RELEASE);
        data = 0;
    }
    CloseHandle(h);
    *size = low;
    return data;
}

static const unsigned long long kFnvBasis = 0xCBF29CE484222325ull;
static const unsigned long long kFnvPrime = 0x100000001B3ull;
// FNV-1a 64: h ^= byte, h *= kFnvPrime (2^40 + 0x1B3), the multiply done in 32-bit halves -- the same number, without
// a 64-bit multiply call for every byte of a sheet of several megabytes.
static unsigned long long Fnv(unsigned long long h, const unsigned char *p, unsigned n) {
    unsigned lo = (unsigned)h, hi = (unsigned)(h >> 32);
    for (unsigned i = 0; i < n; ++i) {
        lo ^= p[i];
        const unsigned long long m = __emulu(lo, 0x1B3u);         // kFnvPrime's low half; its high half is 1 << 8
        hi = hi * 0x1B3u + (unsigned)(m >> 32) + (lo << 8);
        lo = (unsigned)m;
    }
    return (unsigned long long)hi << 32 | lo;
}

// An 8-bit mask that holds only 0, SkinOutline and 255 (every mask the patcher ships) is kept at 2 bits a pixel, the
// leftmost in the top two bits: 0 not skin, 1 the outline, 2 skin (MaskCodes; MaskValue gives back the same 8-bit
// value). The masks share the game's 32-bit address space with the HD renderer's art: the 14 take about 15 MB so, 60 MB
// at a byte a pixel. Any other mask (a value between) stays at 8 bits, so every lookup is exact.
static const unsigned MaskCodes[4] = { 0, SkinOutline, 255, 255 };

static unsigned char *PackMask(unsigned char *mask, unsigned w, unsigned h, unsigned *strideOut, unsigned *depthOut) {
    for (unsigned i = 0, n = w * h; i < n; ++i)
        if (mask[i] && mask[i] != SkinOutline && mask[i] != 255) return mask;
    const unsigned stride = (w * 2 + 7) / 8;
    unsigned char *packed = (unsigned char *)VirtualAlloc(0, stride * h, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!packed) return mask;
    for (unsigned y = 0; y < h; ++y) {                  // VirtualAlloc's pages start zeroed: 0 is not skin
        const unsigned char *row = mask + y * w;
        unsigned char *out = packed + y * stride;
        for (unsigned x = 0; x < w; ++x) {
            const unsigned code = row[x] == 255 ? 2u : row[x] == SkinOutline ? 1u : 0u;
            out[x >> 2] |= (unsigned char)(code << (6 - 2 * (x & 3)));
        }
    }
    VirtualFree(mask, 0, MEM_RELEASE);
    *strideOut = stride;
    *depthOut = 2;
    return packed;
}

// The mask of sheet i, row after row, `stride` bytes a row: one bit a pixel (the leftmost in the top bit) when *depthOut
// is 1, two (PackMask) when it is 2, one byte a pixel (0..255) when it is 8. Returns 0 unless the sheet file is the one
// the mask was made from and the mask is a 1-bit or 8-bit greyscale picture of its size.
static unsigned char *LoadMask(const SkinSheetInfo &info, unsigned *strideOut, unsigned *depthOut) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, GameFolder, L"Images\\", info.file);
    unsigned size = 0;
    unsigned char *sheet = ReadWhole(path, &size, 64u << 20);
    if (!sheet) return 0;
    bool same = size == info.fileSize && Fnv(kFnvBasis, sheet, size) == info.fileHash;
    VirtualFree(sheet, 0, MEM_RELEASE);
    if (!same) return 0;
    Append(path, MAX_PATH, Folder, L"Skin Masks\\", info.file);
    unsigned char *png = ReadWhole(path, &size, 8u << 20);
    if (!png) return 0;
    static const unsigned char signature[8] = { 0x89, 'P', 'N', 'G', 13, 10, 26, 10 };
    unsigned char *result = 0, *idat = 0, *raw = 0;
    unsigned w = 0, h = 0, idatSize = 0, pos = 8, depth = 0;
    bool ok = size > 8;
    for (unsigned k = 0; ok && k < 8; ++k) ok = png[k] == signature[k];
    if (ok) idat = (unsigned char *)VirtualAlloc(0, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    ok = ok && idat;
    bool header = false, end = false;
    while (ok && !end) {
        if (size - pos < 12) { ok = false; break; }
        unsigned n = Big32(png + pos);
        if (n > size - pos - 12) { ok = false; break; }
        const unsigned char *kind = png + pos + 4, *body = png + pos + 8;
        if ((Crc32(kind, n + 4) ^ 0xFFFFFFFFu) != Big32(body + n)) { ok = false; break; }
        if (kind[0] == 'I' && kind[1] == 'H' && kind[2] == 'D' && kind[3] == 'R') {
            depth = n == 13 ? body[8] : 0;
            ok = (depth == 1 || depth == 8) && body[9] == 0 && body[10] == 0 && body[11] == 0 && body[12] == 0;
            w = Big32(body);
            h = Big32(body + 4);
            header = true;
        } else if (kind[0] == 'I' && kind[1] == 'D' && kind[2] == 'A' && kind[3] == 'T') {
            Copy(idat + idatSize, body, n);
            idatSize += n;
        } else if (kind[0] == 'I' && kind[1] == 'E' && kind[2] == 'N' && kind[3] == 'D') {
            end = true;
        }
        pos += n + 12;
    }
    ok = ok && header && end && (int)w == info.width && (int)h == info.height && idatSize > 6;
    const unsigned stride = (w * depth + 7) / 8, line = stride + 1;
    unsigned made = 0;
    if (ok) ok = (idat[0] & 0x0F) == 8 && ((idat[0] << 8) | idat[1]) % 31 == 0 && !(idat[1] & 0x20);
    if (ok) raw = (unsigned char *)VirtualAlloc(0, line * h, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (ok && raw) ok = Inflate(idat + 2, idatSize - 6, raw, line * h, &made) && made == line * h;
    if (ok && raw) {
        unsigned a = 1, b = 0;
        for (unsigned i = 0; i < made; ++i) { a = (a + raw[i]) % 65521; b = (b + a) % 65521; }
        ok = (b << 16 | a) == Big32(idat + idatSize - 4);
    }
    if (ok && raw) {
        // unfilter (bpp 1 byte for a 1-bit or 8-bit greyscale picture), then pack the rows together
        for (unsigned y = 0; y < h && ok; ++y) {
            unsigned char *row = raw + y * line + 1, *up = y ? raw + (y - 1) * line + 1 : 0;
            unsigned f = row[-1];
            for (unsigned x = 0; x < stride; ++x) {
                unsigned left = x ? row[x - 1] : 0, above = up ? up[x] : 0, corner = x && up ? up[x - 1] : 0;
                unsigned v = row[x];
                if (f == 1) v += left;
                else if (f == 2) v += above;
                else if (f == 3) v += (left + above) / 2;
                else if (f == 4) {
                    int p = (int)left + (int)above - (int)corner;
                    int pa = p > (int)left ? p - (int)left : (int)left - p;
                    int pb = p > (int)above ? p - (int)above : (int)above - p;
                    int pc = p > (int)corner ? p - (int)corner : (int)corner - p;
                    v += pa <= pb && pa <= pc ? left : pb <= pc ? above : corner;
                } else if (f != 0) {
                    ok = false;
                }
                row[x] = (unsigned char)v;
            }
        }
        if (ok) {
            for (unsigned y = 0; y < h; ++y) Copy(raw + y * stride, raw + y * line + 1, stride);
            result = raw;
            raw = 0;
            *strideOut = stride;
            *depthOut = depth;
            if (depth == 8) result = PackMask(result, w, h, strideOut, depthOut);
        }
    }
    if (raw) VirtualFree(raw, 0, MEM_RELEASE);
    if (idat) VirtualFree(idat, 0, MEM_RELEASE);
    VirtualFree(png, 0, MEM_RELEASE);
    return result;
}

// ================================================================ SDL (the game's own copies)
struct SdlFormat { unsigned format; void *palette; unsigned char bits, bytes, pad[2]; unsigned r, g, b, a; };
struct SdlSurface { unsigned flags; SdlFormat *format; int w, h, pitch; void *pixels; };
typedef SdlSurface *(__cdecl *CreateSurfaceFn)(unsigned flags, int w, int h, int depth, unsigned r, unsigned g,
                                               unsigned b, unsigned a);
typedef void (__cdecl *FreeSurfaceFn)(SdlSurface *);
static CreateSurfaceFn CreateSurface;
static FreeSurfaceFn FreeSurface;

// ---------------------------------------------------------------- the sheets
enum { SHEET_UNREAD = 0, SHEET_READY = 1, SHEET_REFUSED = 2 };
struct Sheet { int state; unsigned char *skin; unsigned stride, depth; };

// A mask pixel's value, 0..255 (a 1-bit mask's skin is 255; a packed one's, MaskCodes).
static unsigned MaskValue(const Sheet &s, const unsigned char *row, int x) {
    if (s.depth == 8) return row[x];
    if (s.depth == 2) return MaskCodes[(row[x >> 2] >> (6 - 2 * (x & 3))) & 3];
    return (row[x >> 3] >> (7 - (x & 7))) & 1 ? 255u : 0u;
}

// share(): how much of the tone a pixel gets, its mask value against the sprite's own alpha.
static unsigned Share(unsigned mask, unsigned alpha) {
    if (!mask || !alpha) return 0;
    const unsigned v = (mask * 255 + alpha - 1) / alpha;
    return v < 255 ? v : 255;
}

// A pixel (mask value `mask`, share `part`) counts in its person's percentiles and middle when it is wholly or mostly
// skin and not the skin's see-through outline, which an 8-bit mask marks SkinOutline: the outline is toned but never
// counted, so it leaves the colour of the rest of the skin as it was (vf1_skin_art.Band.counted).
static bool Counted(unsigned mask, unsigned part) {
    return part >= SkinSolidShare && mask != SkinOutline;
}

// Each sheet is read once a session, by whichever thread wants it first: the game's (SheetCopies[0]) or the pre-warm
// worker's ([1], ahead of the first draw). Each thread reads into its own copy, then the first to finish publishes it
// (SheetFrom: 0 none yet, else 1 + whose) in one step; a later one throws its own away. A published sheet never changes.
static Sheet SheetCopies[2][SKIN_SHEET_COUNT];
static volatile LONG SheetFrom[SKIN_SHEET_COUNT];
static bool OnWorker();

static const Sheet *Published(int i) {
    const LONG from = SheetFrom[i];
    return from ? &SheetCopies[from - 1][i] : 0;
}

// Sheet i, read now on this thread if nobody has yet (the game's own unchanged picture, LoadMask).
static const Sheet &ReadSheet(int i) {
    const Sheet *done = Published(i);
    if (done) return *done;
    const int mine = OnWorker() ? 1 : 0;
    Sheet &s = SheetCopies[mine][i];
    s.skin = LoadMask(SkinSheetInfos[i], &s.stride, &s.depth);
    s.state = s.skin ? SHEET_READY : SHEET_REFUSED;
    if (_InterlockedCompareExchange(&SheetFrom[i], mine + 1, 0) == 0) {
        _InterlockedIncrement((volatile LONG *)(s.skin ? &VF1Skin_Status.sheets : &VF1Skin_Status.refused));
    } else if (s.skin) {
        VirtualFree(s.skin, 0, MEM_RELEASE);
        s.skin = 0;
    }
    return *Published(i);
}

// The surface the game draws sheet i from now, and its cell height (0 when the game has not loaded it). Only read:
// the image table's grid (+0x2C) is made by the game's GetImageGrid on first use.
static SdlSurface *LiveSurface(int i, int *cellHeight) {
    const unsigned char *grid = *(unsigned char *const *)(SKIN_IMAGE_ENTRIES[i] + SKIN_IMAGE_ENTRY_GRID);
    if (!grid) return 0;
    void **holder;
    void ***parts = *(void ****)(grid + SKIN_GRID_FILES);
    if (parts) holder = parts[SkinSheetInfos[i].part];
    else if (SkinSheetInfos[i].part == 0) holder = *(void ***)(grid + SKIN_GRID_HOLDER);
    else return 0;
    if (!holder || !*holder) return 0;
    *cellHeight = *(const int *)(grid + SKIN_GRID_CELL_HEIGHT);
    return (SdlSurface *)*holder;
}

static unsigned Shift(unsigned mask) {
    unsigned n = 0;
    while (mask && !(mask & 1)) { mask >>= 1; ++n; }
    return n;
}

// ---------------------------------------------------------------- the recolour (patcher/vf1_skin_art.py, one row)
// The Virtual Villagers Fun Patcher's method, number for number (its vv_skin_tone_art.py shade / recolour /
// tone_scales / oklch_to_rgb; tests/test_skin_tone_draw.py holds these pixels to vf1_skin_art.py's on the real sheets).
static double CubeRoot(double v) {
    if (v <= 0) return 0;
    double x = v < 0.008 ? 0.2 : (v < 0.125 ? 0.4 : 0.8);
    for (int i = 0; i < 40; ++i) {
        double next = x - (x * x * x - v) / (3 * x * x);
        if (next == x) break;
        x = next;
    }
    return x;
}

static double Lightness(unsigned r, unsigned g, unsigned b) {       // OKLab lightness of an 8-bit colour
    const double lin[3] = { SkinLinear[r], SkinLinear[g], SkinLinear[b] };
    double L = 0;
    for (int i = 0; i < 3; ++i)
        L += SkinToLab[0][i] * CubeRoot(SkinToLms[i][0] * lin[0] + SkinToLms[i][1] * lin[1] + SkinToLms[i][2] * lin[2]);
    return L;
}

static bool Linear(double L, double chroma, const SkinTone &t, double out[3]) {
    const double lab[3] = { L, chroma * t.cosHue, chroma * t.sinHue };
    double lms[3];
    for (int i = 0; i < 3; ++i) {
        double v = SkinLabToLms[i][0] * lab[0] + SkinLabToLms[i][1] * lab[1] + SkinLabToLms[i][2] * lab[2];
        lms[i] = v * v * v;
    }
    bool inside = true;
    for (int i = 0; i < 3; ++i) {
        out[i] = SkinLmsToLinear[i][0] * lms[0] + SkinLmsToLinear[i][1] * lms[1] + SkinLmsToLinear[i][2] * lms[2];
        if (out[i] < -1e-4 || out[i] > 1 + 1e-4) inside = false;
    }
    return inside;
}

static unsigned Stored(double light) {
    unsigned lo = 0, hi = 255;
    while (lo < hi) {
        unsigned mid = (lo + hi) / 2;
        if (SkinEncode[mid] <= light) lo = mid + 1; else hi = mid;
    }
    return lo;
}

static double Min(double a, double b) { return a < b ? a : b; }
static double Max(double a, double b) { return a > b ? a : b; }

// oklch_to_rgb: the hue always kept; chroma gives way first, never below `floor`, then lightness moves toward `toward`.
static unsigned ToRgb(double L, double c, const SkinTone &t, double floor, double toward) {
    double out[3];
    floor = Min(floor, c);
    if (!Linear(L, floor, t, out)) {
        double lo = L, hi = toward;
        for (int i = 0; i < 14; ++i) {
            double mid = (lo + hi) / 2;
            if (Linear(mid, floor, t, out)) hi = mid; else lo = mid;
        }
        L = hi;
    }
    if (!Linear(L, c, t, out)) {
        double lo = floor, hi = c;
        for (int i = 0; i < 14; ++i) {
            double mid = (lo + hi) / 2;
            if (Linear(L, mid, t, out)) lo = mid; else hi = mid;
        }
        c = lo;
    }
    Linear(L, c, t, out);
    unsigned v[3];
    for (int i = 0; i < 3; ++i) v[i] = Stored(out[i] < 0 ? 0 : (out[i] > 1 ? 1 : out[i]));
    return v[0] | v[1] << 8 | v[2] << 16;
}

// One person's part of a row of cells (all their frames): each skin colour once, with how many wholly or mostly skin
// pixels have it (`count`) and how many skin pixels at all (`all`): the percentiles and the middle count the first, or
// the second when the part has none of the first.
struct Colour { unsigned key; unsigned count, all; double light; unsigned value; double weight; };
enum { COLOUR_BITS = 17, COLOUR_SLOTS = 1 << COLOUR_BITS, COLOUR_MOST = COLOUR_SLOTS / 4 * 3 };

// ---- the recolour's working tables: one set for each thread that recolours, the game's own (GameWork) and the
// pre-warm worker's (WarmWork: "the pre-warm" below), so the two never share a byte. Each function that uses them takes
// its thread's set once (`SkinWork &W = Work();`) or is handed it; each name below is a macro for that set's table.
enum { LIP_PIECE_MOST = 4096 };
enum { LIP_CELL_MOST = 128 * 128, LIP_SIDE_MOST = 256 };    // the largest cell the lips are looked for in (a big head: 99 x 94)
struct SkinWork {
    Colour colours[COLOUR_SLOTS];
    unsigned colourOrder[COLOUR_SLOTS], colourCount;
    bool countAll;
    double pieceLab[LIP_PIECE_MOST][3], pieceHue[LIP_PIECE_MOST], pieceChroma[LIP_PIECE_MOST], pieceSorted[LIP_PIECE_MOST];
    unsigned pieceTry[LIP_PIECE_MOST];
    unsigned char lipMark[LIP_CELL_MOST];
    unsigned lipRgb[LIP_CELL_MOST];
    double lipL[LIP_CELL_MOST], lipC[LIP_CELL_MOST], lipHue[LIP_CELL_MOST], lipValues[6][LIP_CELL_MOST];
    int lipLabel[LIP_CELL_MOST], lipStack[LIP_CELL_MOST], lipSeen[LIP_CELL_MOST], lipSeenStamp;
    unsigned lipPieceRgb[LIP_PIECE_MOST], lipPieceAt[LIP_PIECE_MOST], lipPieceMade[LIP_PIECE_MOST];
    int lipW, lipHt;
    int lipLowest[LIP_SIDE_MOST], lipRowMin[LIP_SIDE_MOST], lipRowMax[LIP_SIDE_MOST];
    int pieceLow[LIP_CELL_MOST], todo[LIP_CELL_MOST], size[LIP_CELL_MOST];          // LipFind's own
    unsigned char take[LIP_CELL_MOST], touches[LIP_CELL_MOST], join[LIP_CELL_MOST];
};
static SkinWork GameWork;
static SkinWork *WarmWork;                 // made once when the worker is first started; never freed
static volatile DWORD WarmThread;          // the worker's thread id, 0 before it runs
static bool OnWorker() { return WarmThread && GetCurrentThreadId() == WarmThread; }
static SkinWork &Work() { return OnWorker() ? *WarmWork : GameWork; }
#define Colours (W.colours)
#define ColourOrder (W.colourOrder)
#define ColourCount (W.colourCount)
#define CountAll (W.countAll)
#define PieceLab (W.pieceLab)
#define PieceHue (W.pieceHue)
#define PieceChroma (W.pieceChroma)
#define PieceSorted (W.pieceSorted)
#define PieceTry (W.pieceTry)
#define LipMark (W.lipMark)
#define LipRgb (W.lipRgb)
#define LipL (W.lipL)
#define LipC (W.lipC)
#define LipHue (W.lipHue)
#define LipValues (W.lipValues)
#define LipLabel (W.lipLabel)
#define LipStack (W.lipStack)
#define LipSeen (W.lipSeen)
#define LipSeenStamp (W.lipSeenStamp)
#define LipPieceRgb (W.lipPieceRgb)
#define LipPieceAt (W.lipPieceAt)
#define LipPieceMade (W.lipPieceMade)
#define LipW (W.lipW)
#define LipHt (W.lipHt)
#define LipLowest (W.lipLowest)
#define LipRowMin (W.lipRowMin)
#define LipRowMax (W.lipRowMax)

static void ClearColours(SkinWork &W) {
    for (unsigned k = 0; k < ColourCount; ++k) Colours[ColourOrder[k]].key = 0;
    ColourCount = 0;
}

static Colour *FindColour(SkinWork &W, unsigned rgb, bool add) {
    const unsigned key = rgb + 1;
    unsigned at = (key * 2654435761u) >> (32 - COLOUR_BITS);
    for (;;) {
        Colour &c = Colours[at];
        if (c.key == key) return &c;
        if (!c.key) {
            if (!add || ColourCount >= COLOUR_MOST) return 0;
            c.key = key;
            c.count = 0;
            c.all = 0;
            c.weight = 0;
            c.light = Lightness(rgb & 0xFF, (rgb >> 8) & 0xFF, (rgb >> 16) & 0xFF);
            ColourOrder[ColourCount++] = at;
            return &c;
        }
        at = (at + 1) & (COLOUR_SLOTS - 1);
    }
}

// lighter, or as light and of a greater r + 256 g + 65536 b: one order, so Middle adds the colours up as Python does
static bool Lighter(SkinWork &W, unsigned a, unsigned b) {
    return Colours[a].light > Colours[b].light || (Colours[a].light == Colours[b].light && Colours[a].key > Colours[b].key);
}

static void SiftDown(SkinWork &W, unsigned *o, unsigned root, unsigned end) {
    while (2 * root + 1 < end) {
        unsigned child = 2 * root + 1;
        if (child + 1 < end && Lighter(W, o[child + 1], o[child])) ++child;
        if (!Lighter(W, o[child], o[root])) return;
        unsigned t = o[root]; o[root] = o[child]; o[child] = t;
        root = child;
    }
}

static void SortColours(SkinWork &W) {        // ColourOrder by lightness, darkest first (a heap sort: no library)
    unsigned *o = ColourOrder;
    const unsigned n = ColourCount;
    for (unsigned start = n / 2; start-- > 0;) SiftDown(W, o, start, n);
    for (unsigned end = n; end-- > 1;) {
        unsigned t = o[0]; o[0] = o[end]; o[end] = t;
        SiftDown(W, o, 0, end);
    }
}

static double LightAt(SkinWork &W, unsigned index) {       // the index-th of the person's skin lightnesses, darkest first
    unsigned seen = 0;
    for (unsigned k = 0; k < ColourCount; ++k) {
        seen += CountAll ? Colours[ColourOrder[k]].all : Colours[ColourOrder[k]].count;
        if (index < seen) return Colours[ColourOrder[k]].light;
    }
    return Colours[ColourOrder[ColourCount - 1]].light;
}

static double Percentile(SkinWork &W, unsigned pixels, unsigned q) {         // _percentile: between neighbours in a straight line
    const double at = (double)((pixels - 1) * q) / 100;
    const unsigned lo = (unsigned)at, hi = lo + 1 < pixels ? lo + 1 : pixels - 1;
    const double a = LightAt(W, lo), b = LightAt(W, hi);
    return a + (b - a) * (at - lo);
}

// tone_scales: how much of the art's shading below (`sDown`) and above (`sUp`) the middle a tone keeps, for a reach
// `down` and `up` already at SkinShading strength.
// `floor` and `give`: SkinFloor and SkinGive, or the shadows' SkinShadowFloor and SkinFeatureGive.
static void Scales(const SkinTone &t, double down, double up, double *sDown, double *sUp,
                   double floor = SkinFloor, double give = SkinGive) {
    const double sDown0 = Max(Min(1.0, (t.L - floor) / Max(down, 1e-6)), 0.0);
    const double sUp0 = Max(Min(1.0, (SkinCeil - t.L) / Max(up, 1e-6)), 0.0);
    const double moreUp = Min(1 + give * (1 - sDown0), (SkinCeil - t.L) / Max(up, 1e-6));
    const double moreDown = Min(1 + give * (1 - sUp0), (t.L - floor) / Max(down, 1e-6));
    *sDown = sUp0 < 1 ? moreDown : sDown0;
    *sUp = sDown0 < 1 ? moreUp : sUp0;
}

// toned_light: the lightness in tone t of skin `raw` from the middle, the skin reaching `upRaw` above it; the sheen
// lifts the lit half (sheen_gain: SkinSheenMax on every tone); a tone keeps t.litKeep of its lit rise, softly capped
// at t.litCap (LIT_CAP: t.litCap * tanh(rise / t.litCap), 0: no cap). `lit`: the sheen's share.
static double ToneLight(const SkinTone &t, double raw, double upRaw, double sDown, double sUp, double *lit) {
    *lit = pow(Min(Max(raw / Max(upRaw, 1e-6), 0.0), 1.0), SkinSheenPower);
    const double offset = raw * SkinShading;
    double light = Min(Max(t.L + (offset < 0 ? offset * sDown : offset * sUp) + *lit * SkinSheenMax, SkinFloor),
                       SkinCeil);
    if (light > t.L) light = t.L + t.litKeep * (light - t.L);    // LIT_KEEP: Ebony keeps 85% of its lit rise
    if (light > t.L && t.litCap > 0)    // LIT_CAP: Ebony's lit rise softly capped (the owner, 2026-12-04)
        light = t.L + t.litCap * tanh((light - t.L) / t.litCap);
    return light;
}

// shadow_light (the owner, 2026-12-07: "make sure the facial features are apparent. The mouths and eyes
// disappear."): skin `raw` (below 0) under the middle keeps the art's whole shading (SkinShadowShading) down to
// SkinShadowFloor, a tone with less room scaled into it, a light tone the ceiling stops SkinFeatureGive deeper.
// `downRaw`, `upRaw`: the person's reach below and above the middle.
static double ShadowLight(const SkinTone &t, double raw, double downRaw, double upRaw) {
    double sDown, sUp;
    Scales(t, downRaw * SkinShadowShading, upRaw * SkinShading + SkinSheenMax, &sDown, &sUp, SkinShadowFloor,
           SkinFeatureGive);
    return Min(Max(t.L + raw * SkinShadowShading * sDown, SkinShadowFloor), SkinCeil);
}

// middle (the owner, 2026-12-06: a face must come out the same tone as the body): the lightness, from lo to hi, at
// which a person's skin takes the tone's own lightness, so that their frames' toned skin averages t.meanAbove above
// it, every frame counting alike (a colour's `weight`: 1 / its frame's counted pixels, at least SkinFrameFull, for
// each of its counted pixels: a frame with fewer counts in proportion); the reach halved SkinAnchorSteps times (the
// toned skin is darker the higher the middle). `frames`: the frames' counted pixels, each at most SkinFrameFull.
static double Middle(SkinWork &W, const SkinTone &t, double lo, double hi, unsigned frames) {
    const double target = t.L + t.meanAbove;
    double a = lo, b = hi;
    for (unsigned step = 0; step < SkinAnchorSteps; ++step) {
        const double mid = (a + b) / 2, up = hi - mid;
        double sDown, sUp, lit, total = 0;
        Scales(t, (mid - lo) * SkinShading, up * SkinShading, &sDown, &sUp);
        for (unsigned k = 0; k < ColourCount; ++k) {
            const Colour &c = Colours[ColourOrder[k]];
            total += c.weight * ToneLight(t, c.light - mid, up, sDown, sUp, &lit);
        }
        if (total / ((double)frames / (double)SkinFrameFull) > target) a = mid; else b = mid;
    }
    return (a + b) / 2;
}

// shade: every colour of the person in tone t, their middle skin `mid`, its reach `down` and `up`; a tinted tone's
// shadows take the tint's chroma and hue (SHADOW_TINT: Porcelain's pink shadows, the owner, 2026-12-04).
// shade() of skin `raw` from the middle, the reach `downRaw` and `upRaw`, (sDown, sUp) Scales' at SkinShading.
static unsigned ShadeOne(const SkinTone &t, double raw, double downRaw, double upRaw, double sDown, double sUp) {
    double lit = 0;                         // below the middle: shadow_light; the middle and lit side: as before
    const double light = raw < 0 ? ShadowLight(t, raw, downRaw, upRaw) : ToneLight(t, raw, upRaw, sDown, sUp, &lit);
    const double offset = raw * SkinShading;
    const double depth = Min(Max(-offset / Max(downRaw * SkinShading, 1e-6), 0.0), 1.0);
    SkinTone u = t;                         // SHADOW_TINT: the shadows blend toward the tint's chroma and hue
    if (t.tint && depth > 0) {
        u.chroma = t.chroma + (t.tintChroma - t.chroma) * depth;
        const double h = t.hue + t.tintTurn * depth;
        u.cosHue = cos(h);
        u.sinHue = sin(h);
    }
    return ToRgb(light, u.chroma * (1 + SkinShadowChroma * depth) * (1 + SkinSheenChroma * lit), u,
                 SkinChromaFloor * u.chroma * Min(1.0, light / t.L), t.L);
}

static void ShadeColours(SkinWork &W, const SkinTone &t, double mid, double down, double up) {
    double sDown, sUp;
    Scales(t, down * SkinShading, up * SkinShading, &sDown, &sUp);
    for (unsigned k = 0; k < ColourCount; ++k) {
        Colour &c = Colours[ColourOrder[k]];
        c.value = ShadeOne(t, c.light - mid, down, up, sDown, sUp);
    }
}

// ---------------------------------------------------------------- the lips (vf1_skin_art.py lip_pixels / lip_piece)
// The owner, 2026-12-08: "Make sure the lips in porcelain are visible like the base skin tone!!! Across all skin
// tones!!!" -- the Virtual Villagers patcher's rule, number for number.
static const double DegToRad = 3.14159265358979323846 / 180.0, RadToDeg = 180.0 / 3.14159265358979323846;

// hue_and_chroma and oklab: the OKLCh hue (degrees, 0..360) and chroma, and OKLab (L, a, b) as c cos h, c sin h.
static void Oklab(unsigned rgb, double lab[3], double *hue, double *chroma) {
    const double lin[3] = { SkinLinear[rgb & 0xFF], SkinLinear[(rgb >> 8) & 0xFF], SkinLinear[(rgb >> 16) & 0xFF] };
    double cube[3], v[3] = { 0, 0, 0 };
    for (int i = 0; i < 3; ++i)
        cube[i] = CubeRoot(SkinToLms[i][0] * lin[0] + SkinToLms[i][1] * lin[1] + SkinToLms[i][2] * lin[2]);
    for (int k = 0; k < 3; ++k)
        for (int i = 0; i < 3; ++i) v[k] += SkinToLab[k][i] * cube[i];
    double h = fmod(atan2(v[2], v[1]) * RadToDeg, 360.0);
    if (h != 0 && h < 0) h += 360.0;
    const double c = hypot(v[1], v[2]);
    *hue = h;
    *chroma = c;
    lab[0] = v[0];
    lab[1] = c * cos(h * DegToRad);
    lab[2] = c * sin(h * DegToRad);
}

static double Distance(const double a[3], const double b[3]) {
    return sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]) + (a[2] - b[2]) * (a[2] - b[2]));
}

static void SortDoubles(double *v, unsigned n) {      // a heap sort, smallest first
    for (unsigned start = n / 2; start-- > 0;) {
        for (unsigned root = start; 2 * root + 1 < n;) {
            unsigned child = 2 * root + 1;
            if (child + 1 < n && v[child + 1] > v[child]) ++child;
            if (!(v[child] > v[root])) break;
            const double x = v[root]; v[root] = v[child]; v[child] = x;
            root = child;
        }
    }
    for (unsigned end = n; end-- > 1;) {
        const double x = v[0]; v[0] = v[end]; v[end] = x;
        for (unsigned root = 0; 2 * root + 1 < end;) {
            unsigned child = 2 * root + 1;
            if (child + 1 < end && v[child + 1] > v[child]) ++child;
            if (!(v[child] > v[root])) break;
            const double y = v[root]; v[root] = v[child]; v[child] = y;
            root = child;
        }
    }
}

static double Median(double *v, unsigned n) {
    SortDoubles(v, n);
    return n % 2 ? v[n / 2] : (v[n / 2 - 1] + v[n / 2]) / 2;
}

// sum(): Python's float sum, compensated (Neumaier), so a mean here is the same number as Python's.
struct Sum {
    double total, c;
    Sum() : total(0), c(0) {}
    void Add(double x) {
        const double t = total + x;
        if (fabs(total) >= fabs(x)) c += (total - t) + x; else c += (x - t) + total;
        total = t;
    }
    double Value() const { return c != 0 && c - c == 0 ? total + c : total; }
};

// lip_steps: the lightnesses a piece of lips tries, in order. On a light tone (the toned cheek at least
// SkinLipLightFirst): its shaded one, then darker in SkinLipSteps down to SkinShadowFloor, then lighter in 2 x
// SkinLipSteps up to `top`. On a darker tone a lighter red first -- from its shaded one, but at least the art's gap
// (and SkinLipLift) over the toned cheek, up to `top` -- and only then darker. VF1's own: a tone (`toneL`, its OKLCh
// lightness) darker than SkinLipDarkTone is always a darker tone here. Returns how many.
enum { LIP_STEPS_MOST = 64 };
static unsigned LipSteps(double shaded, double top, double cheekL, double gap, double toneL, double *steps) {
    unsigned n = 0, d = 0;
    double darker[LIP_STEPS_MOST];
    if (shaded > SkinShadowFloor)
        for (int k = 0; k <= SkinLipSteps; ++k) darker[d++] = shaded + (SkinShadowFloor - shaded) * k / SkinLipSteps;
    else
        darker[d++] = shaded;
    if (cheekL >= SkinLipLightFirst && toneL >= SkinLipDarkTone) {
        for (unsigned k = 0; k < d; ++k) steps[n++] = darker[k];
        if (top > shaded)
            for (int k = 1; k <= 2 * SkinLipSteps; ++k) steps[n++] = shaded + (top - shaded) * k / (2 * SkinLipSteps);
        return n;
    }
    const double start = Min(Max(shaded, cheekL + Max(SkinLipLift, gap)), top);
    for (int k = 0; k <= 2 * SkinLipSteps; ++k) steps[n++] = start + (top - start) * k / (2 * SkinLipSteps);
    for (unsigned k = 0; k < d; ++k) steps[n++] = darker[k];
    return n;
}

// lip_piece: the colours of one piece of lips (8-connected; `rgb` its `n` art colours, in sheet order), as one: its
// middle pixel (the median lightness) walks LipSteps from its own shaded lightness (`centre`: the person's middle
// skin); at each step every pixel keeps its own hue and chroma and its own lightness offset from the middle one on the
// art, and the first step at which the piece's mean OKLab distance from the toned cheek (`toned`) reaches the art's
// from its cheek (`cheek`) and SkinLipMargin more wins (else the farthest). Writes `made`.
static void LipPiece(SkinWork &W, const SkinTone &t, const unsigned *rgb, unsigned n, double centre, const double cheek[3],
                     const double toned[3], double down, double up, unsigned *made) {
    double minL = 0;
    Sum art;
    for (unsigned k = 0; k < n; ++k) {
        Oklab(rgb[k], PieceLab[k], &PieceHue[k], &PieceChroma[k]);
        PieceSorted[k] = PieceLab[k][0];
        if (!k || PieceLab[k][0] < minL) minL = PieceLab[k][0];
        art.Add(Distance(PieceLab[k], cheek));
    }
    SortDoubles(PieceSorted, n);
    const double refL = PieceSorted[n / 2];
    const double target = art.Value() / n, gap = fabs(refL - cheek[0]), want = target * (1 + SkinLipMargin);
    double sDown, sUp;
    Scales(t, down * SkinShading, up * SkinShading, &sDown, &sUp);
    const unsigned s = ShadeOne(t, refL - centre, down, up, sDown, sUp);
    const double shaded = Lightness(s & 0xFF, (s >> 8) & 0xFF, (s >> 16) & 0xFF);
    const double top = Min(toned[0] + Max(gap, want) + refL - minL, SkinCeil);
    double steps[LIP_STEPS_MOST];
    const unsigned count = LipSteps(shaded, top, toned[0], gap, t.L, steps);
    double bestD = -1.0;
    for (unsigned k = 0; k < count; ++k) {
        Sum got;
        for (unsigned j = 0; j < n; ++j) {
            const double L = Min(Max(steps[k] + PieceLab[j][0] - refL, 0.0), SkinCeil);
            SkinTone u = t;
            u.cosHue = cos(PieceHue[j] * DegToRad);
            u.sinHue = sin(PieceHue[j] * DegToRad);
            PieceTry[j] = ToRgb(L, PieceChroma[j], u, 0.0, L);
            double lab[3], h2, c2;
            Oklab(PieceTry[j], lab, &h2, &c2);
            got.Add(Distance(lab, toned));
        }
        const double d = got.Value() / n;
        if (d >= want) {
            for (unsigned j = 0; j < n; ++j) made[j] = PieceTry[j];
            return;
        }
        if (d > bestD) {
            bestD = d;
            for (unsigned j = 0; j < n; ++j) made[j] = PieceTry[j];
        }
    }
}

// each pixel of the cell (SkinWork's lip tables): its art colour, OKLab lightness, OKLCh chroma and hue, and what it is
// (LIP_*); LipW, LipHt: the cell being looked at, its width and height
enum { LIP_SKIN = 1, LIP_OPAQUE = 2, LIP_INSIDE = 4, LIP_EDGE = 8, LIP_EYE = 16, LIP_TALL = 32, LIP_FOUND = 64,
       LIP_PULLED = 128 };
static bool LipRed(const SkinWork &W, int i) {
    return (LipMark[i] & LIP_OPAQUE) && LipC[i] >= SkinLipChroma && (LipHue[i] >= SkinLipHueFrom || LipHue[i] <= SkinLipHueTo);
}
static bool LipWarm(const SkinWork &W, int i) { return LipHue[i] > SkinLipWarm && LipHue[i] < SkinLipHueFrom; }

// pieces: the pixels with all of `bits` (any of them when `any`) split into 8-connected pieces, numbered from 0 in the
// order of their first pixel (vf1_skin_art.py pieces): LipLabel, -1 for the rest. Returns how many.
static int LipPieces(SkinWork &W, unsigned bits, bool any) {
    const int w = LipW, h = LipHt, n = w * h;
    for (int i = 0; i < n; ++i) LipLabel[i] = -1;
    int count = 0;
    for (int start = 0; start < n; ++start) {
        const unsigned m = LipMark[start] & bits;
        if (LipLabel[start] >= 0 || !(any ? m != 0 : m == bits)) continue;
        int top = 0;
        LipLabel[start] = count;
        LipStack[top++] = start;
        while (top) {
            const int i = LipStack[--top], y = i / w, x = i % w;
            for (int dy = -1; dy <= 1; ++dy)
                for (int dx = -1; dx <= 1; ++dx) {
                    if ((!dy && !dx) || y + dy < 0 || y + dy >= h || x + dx < 0 || x + dx >= w) continue;
                    const int j = i + dy * w + dx;
                    const unsigned mj = LipMark[j] & bits;
                    if (LipLabel[j] < 0 && (any ? mj != 0 : mj == bits)) {
                        LipLabel[j] = count;
                        LipStack[top++] = j;
                    }
                }
        }
        ++count;
    }
    return count;
}

// the head's skin within two pixels of pixel i (in the cell): is i darker or more colorful (both: and) than its median?
static bool LipStandsOff(SkinWork &W, int i, bool both) {
    const int w = LipW, h = LipHt, y = i / w, x = i % w;
    unsigned n = 0;
    for (int dy = -2; dy <= 2; ++dy)
        for (int dx = -2; dx <= 2; ++dx) {
            if ((!dy && !dx) || y + dy < 0 || y + dy >= h || x + dx < 0 || x + dx >= w) continue;
            const int j = i + dy * w + dx;
            if (!(LipMark[j] & LIP_SKIN)) continue;
            LipValues[0][n] = LipL[j];
            LipValues[1][n] = LipC[j];
            ++n;
        }
    if (!n) return false;
    const bool dark = LipL[i] <= Median(LipValues[0], n) - SkinLipStandL;
    const bool rich = LipC[i] >= Median(LipValues[1], n) + SkinLipStandC;
    return both ? dark && rich : dark || rich;
}

static bool LipEyeWhite(const SkinWork &W, int y, int x) {
    if (y < 0 || y >= LipHt || x < 0 || x >= LipW) return false;
    const int j = y * LipW + x;
    return !(LipMark[j] & LIP_SKIN) && (LipMark[j] & LIP_OPAQUE) && LipLowest[x] > y && LipL[j] >= SkinLipEyeL
        && LipC[j] < SkinLipEyeC;
}

// lip_pixels (vf1_skin_art.py, the Virtual Villagers patcher's, number for number): the lips of the cell, LIP_FOUND.
// `headSize`: its skin pixels.
static void LipFind(SkinWork &W, int top, int bottom, unsigned headSize) {
    const int w = LipW, h = LipHt, n = w * h;
    // inside the face (skin left and right in the row) or on its edge, over the chin, red to pink and colorful; a
    // warm one only where it stands off its cheek
    for (int y = top; y <= bottom; ++y) {
        if (LipRowMin[y] < 0) continue;
        const int lo = LipRowMin[y], hi = LipRowMax[y];
        for (int x = lo - SkinLipEdge < 0 ? 0 : lo - SkinLipEdge; x < w && x <= hi + SkinLipEdge; ++x) {
            const int i = y * w + x;
            if ((LipMark[i] & LIP_SKIN) || !(LipMark[i] & LIP_OPAQUE) || LipLowest[x] <= y || !LipRed(W, i)) continue;
            if (LipWarm(W, i) && (LipC[i] < SkinLipWarmC || !LipStandsOff(W, i, false))) continue;
            LipMark[i] |= lo < x && x < hi ? LIP_INSIDE : LIP_EDGE;
        }
    }
    // the eyes: unmarked whites inside the face; a tall one (SkinLipEyeTall rows or more) is an eye's white
    int widest = 0, tallCount = 0;
    for (int y = top; y <= bottom; ++y) {
        if (LipRowMin[y] < 0) continue;
        if (LipRowMax[y] - LipRowMin[y] + 1 > widest) widest = LipRowMax[y] - LipRowMin[y] + 1;
        for (int x = LipRowMin[y] + 1; x < LipRowMax[y]; ++x)
            if (LipEyeWhite(W, y, x)) LipMark[y * w + x] |= LIP_EYE;
    }
    enum { TALL_MOST = 64 };
    int tall[TALL_MOST][4];                                     // top, bottom, left, right
    const int eyePieces = LipPieces(W, LIP_EYE, false);
    for (int k = 0; k < eyePieces && tallCount < TALL_MOST; ++k) {
        int t0 = h, t1 = -1, a0 = w, a1 = -1;
        for (int i = 0; i < n; ++i)
            if (LipLabel[i] == k) {
                const int y = i / w, x = i % w;
                if (y < t0) t0 = y;
                if (y > t1) t1 = y;
                if (x < a0) a0 = x;
                if (x > a1) a1 = x;
            }
        if (t1 - t0 + 1 >= SkinLipEyeTall) {
            tall[tallCount][0] = t0; tall[tallCount][1] = t1; tall[tallCount][2] = a0; tall[tallCount][3] = a1;
            ++tallCount;
        }
    }
    for (int i = 0; i < n; ++i) {
        if (!(LipMark[i] & LIP_EYE)) continue;
        for (int k = 0; k < tallCount; ++k)
            if (tall[k][0] <= i / w && i / w <= tall[k][1] && tall[k][2] <= i % w && i % w <= tall[k][3]) {
                LipMark[i] |= LIP_TALL;
                break;
            }
    }
    const double reach = SkinLipReach * widest;
    // each pool, inside then edge: its pieces that are lips
    for (int pass = 0; pass < 2; ++pass) {
        const unsigned pool = pass ? LIP_EDGE : LIP_INSIDE;
        const int count = LipPieces(W, pool, false);
        if (!count) continue;
        int *const pieceLow = W.pieceLow;
        int lowestPiece = -1;
        for (int k = 0; k < count; ++k) pieceLow[k] = -1;
        for (int i = 0; i < n; ++i)
            if (LipLabel[i] >= 0 && i / w > pieceLow[LipLabel[i]]) pieceLow[LipLabel[i]] = i / w;
        for (int k = 0; k < count; ++k) if (pieceLow[k] > lowestPiece) lowestPiece = pieceLow[k];
        unsigned char *const take = W.take;                     // 1: low in the face, 2: high (a face looking up)
        bool any = false;
        for (int k = 0; k < count; ++k) {
            take[k] = 0;
            const int low = pieceLow[k];
            // a brow over an eye: an unmarked white within SkinLipEyeRows rows below
            bool skip = false;
            for (int i = 0; i < n && !skip; ++i) {
                if (LipLabel[i] != k) continue;
                for (int r = 1; r <= SkinLipEyeRows && !skip; ++r)
                    for (int d = -1; d <= 1 && !skip; ++d) skip = LipEyeWhite(W, i / w + r, i % w + d);
            }
            // alone: a mouth is a small red piece; one running on into a wide red (hair) is not
            if (!skip) {
                ++LipSeenStamp;
                int stackTop = 0;
                double seen = 0;
                for (int i = 0; i < n; ++i)
                    if (LipLabel[i] == k) { LipSeen[i] = LipSeenStamp; LipStack[stackTop++] = i; ++seen; }
                const double most = SkinLipShare * headSize;
                while (stackTop && !skip) {
                    const int i = LipStack[--stackTop], y = i / w, x = i % w;
                    for (int dy = -1; dy <= 1 && !skip; ++dy)
                        for (int dx = -1; dx <= 1 && !skip; ++dx) {
                            if ((!dy && !dx) || y + dy < 0 || y + dy >= h || x + dx < 0 || x + dx >= w) continue;
                            const int j = i + dy * w + dx;
                            if (LipSeen[j] == LipSeenStamp || (LipMark[j] & LIP_SKIN) || !LipRed(W, j)) continue;
                            LipSeen[j] = LipSeenStamp;
                            LipStack[stackTop++] = j;
                            if (++seen > most) skip = true;
                        }
                }
            }
            // by an eye: its outline, a glasses rim under it, above its top, or far out past the eyes
            if (!skip && tallCount) {
                int ea = w, eb = -1, eTop = h;
                for (int e = 0; e < tallCount; ++e) {
                    if (tall[e][2] < ea) ea = tall[e][2];
                    if (tall[e][3] > eb) eb = tall[e][3];
                    if (tall[e][0] < eTop) eTop = tall[e][0];
                }
                bool within = false;
                for (int i = 0; i < n && !skip; ++i) {
                    if (LipLabel[i] != k) continue;
                    const int y = i / w, x = i % w;
                    for (int e = 0; e < tallCount && !skip; ++e)
                        if (low <= tall[e][1] && tall[e][2] - SkinLipEdge <= x && x <= tall[e][3] + SkinLipEdge) skip = true;
                    for (int r = 1; r <= SkinLipEyeGap && !skip; ++r)
                        for (int d = -1; d <= 1 && !skip; ++d)
                            if (y - r >= 0 && x + d >= 0 && x + d < w && (LipMark[(y - r) * w + x + d] & LIP_TALL))
                                skip = true;
                    if (ea - reach <= x && x <= eb + reach) within = true;
                }
                if (!skip && (low <= eTop || !within)) skip = true;
            }
            if (skip) continue;
            if (!pass && low >= top + SkinLipLow * (bottom - top)) take[k] = 1;
            else if ((!pass || low == lowestPiece) && low >= top + SkinLipHigh * (bottom - top)) take[k] = 2;
            any = any || take[k];
        }
        if (!any) continue;
        for (int i = 0; i < n; ++i)
            if (LipLabel[i] >= 0 && take[LipLabel[i]]) LipMark[i] |= LIP_FOUND;
        // and the mouth's corner where it runs on past the face's edge
        const int joined = LipPieces(W, LIP_INSIDE | LIP_EDGE, true);
        unsigned char *const touches = W.touches;
        for (int q = 0; q < joined; ++q) touches[q] = 0;
        for (int i = 0; i < n; ++i)
            if (LipLabel[i] >= 0 && (LipMark[i] & LIP_FOUND)) touches[LipLabel[i]] = 1;
        // VF1's own: only in the mouth's rows (SkinLipNear more either way); the face's edge runs on up to the hair
        // (the big heads' hairline, #193's renders, 2026-12-09), and that is never the mouth
        int foundTop = h, foundLow = -1;
        for (int i = 0; i < n; ++i)
            if (LipMark[i] & LIP_FOUND) {
                if (i / w < foundTop) foundTop = i / w;
                if (i / w > foundLow) foundLow = i / w;
            }
        for (int i = 0; i < n; ++i)
            if (LipLabel[i] >= 0 && touches[LipLabel[i]] && (LipMark[i] & LIP_EDGE)
                && foundTop - SkinLipNear <= i / w && i / w <= foundLow + SkinLipNear) LipMark[i] |= LIP_FOUND;
        // one mouth: where the lips found lie in groups more than SkinLipNear apart (an eye's outline, a collar),
        // the group with the most pixels (then the lowest, then the first) is the mouth
        int found = 0;
        for (int i = 0; i < n; ++i)
            if (LipMark[i] & LIP_FOUND) { LipStack[found] = i; LipLabel[found++] = -1; }
        int groupCount = 0, best = -1, bestSize = 0, bestLow = 0;
        for (int g = 0; g < found; ++g) {
            if (LipLabel[g] >= 0) continue;
            LipLabel[g] = groupCount;
            int size = 0, low = -1;
            int *const todo = W.todo;
            int top2 = 0;
            todo[top2++] = g;
            while (top2) {
                const int a = todo[--top2], ay = LipStack[a] / w, ax = LipStack[a] % w;
                ++size;
                if (ay > low) low = ay;
                for (int b = 0; b < found; ++b) {
                    if (LipLabel[b] >= 0) continue;
                    const int by = LipStack[b] / w, bx = LipStack[b] % w;
                    if (by - ay <= SkinLipNear && ay - by <= SkinLipNear && bx - ax <= SkinLipNear && ax - bx <= SkinLipNear) {
                        LipLabel[b] = groupCount;
                        todo[top2++] = b;
                    }
                }
            }
            // groups come in the order of their first pixel: a later one wins only when bigger, or as big and lower
            if (best < 0 || size > bestSize || (size == bestSize && low > bestLow)) {
                best = groupCount;
                bestSize = size;
                bestLow = low;
            }
            ++groupCount;
        }
        for (int g = 0; g < found; ++g)
            if (LipLabel[g] != best) LipMark[LipStack[g]] &= (unsigned char)~LIP_FOUND;
        break;
    }
    // a small mouth drawn inside the mask: below the eyes, between their outer whites, in the lower face
    int ey1 = -1, ea = w, eb = -1;
    for (int i = 0; i < n; ++i)
        if (LipMark[i] & LIP_EYE) {
            if (i / w > ey1) ey1 = i / w;
            if (i % w < ea) ea = i % w;
            if (i % w > eb) eb = i % w;
        }
    if (ey1 < 0) return;
    bool found = false;
    for (int i = 0; i < n; ++i) {
        found = found || (LipMark[i] & LIP_FOUND);
        const int y = i / w, x = i % w;
        if ((LipMark[i] & LIP_SKIN) && ey1 < y && ea <= x && x <= eb && LipLowest[x] > y
                && y >= top + SkinLipLow * (bottom - top) && LipRed(W, i) && !LipWarm(W, i) && LipStandsOff(W, i, true))
            LipMark[i] |= LIP_PULLED;
    }
    const int count = LipPieces(W, LIP_PULLED, false);
    int *const size = W.size;
    unsigned char *const join = W.join;
    for (int k = 0; k < count; ++k) { size[k] = 0; join[k] = 0; }
    for (int i = 0; i < n; ++i) {
        if (LipLabel[i] < 0) continue;
        ++size[LipLabel[i]];
        const int y = i / w, x = i % w;
        for (int dy = -1; dy <= 1; ++dy)
            for (int dx = -1; dx <= 1; ++dx)
                if ((dy || dx) && y + dy >= 0 && y + dy < h && x + dx >= 0 && x + dx < w
                        && (LipMark[i + dy * w + dx] & LIP_FOUND))
                    join[LipLabel[i]] = 1;
    }
    int pick = -1;
    if (!found) {               // the one nearest the eyes' middle, the lowest of those (the first of equals)
        const double mid = (ea + eb) / 2.0;
        double bestNear = 0;
        int bestLow = 0;
        for (int k = 0; k < count; ++k) {
            if (size[k] > SkinLipPull) continue;
            double nearest = -1;
            int low = -1;
            for (int i = 0; i < n; ++i)
                if (LipLabel[i] == k) {
                    const double d = fabs(i % w - mid);
                    if (nearest < 0 || d < nearest) nearest = d;
                    if (i / w > low) low = i / w;
                }
            if (pick < 0 || nearest < bestNear || (nearest == bestNear && -low < -bestLow)) {
                pick = k;
                bestNear = nearest;
                bestLow = low;
            }
        }
    }
    for (int i = 0; i < n; ++i) {
        const int k = LipLabel[i];
        if (k >= 0 && size[k] <= SkinLipPull && (found ? join[k] != 0 : k == pick)) LipMark[i] |= LIP_FOUND;
    }
}

// ---------------------------------------------------------------- the recoloured rows
struct Row { SdlSurface *surface; unsigned short sheet, row; unsigned char tone; unsigned used; };
enum { ROW_COUNT = 1024 };
static const unsigned ROW_BYTES_MOST = 96u << 20;
static Row Rows[ROW_COUNT];
static unsigned RowClock, RowBytes;
// HD Graphics (vf1sharp.dll), when it follows this DLL's blit hook (VF1Skin_ChainBlit): told when a row is kept (it
// never changes after, so HD makes its HD art once, from the sheet's: the sheet, the row's height and index) and
// when it is freed. Null otherwise.
typedef void (__cdecl *HdRowKeptFn)(void *row, const void *sheet, int cellHeight, int index);
typedef void (__cdecl *HdRowFn)(void *);
static HdRowKeptFn HdRowKept;
static HdRowFn HdRowFreed;

static unsigned RowSize(const SdlSurface *s) { return (unsigned)s->pitch * (unsigned)s->h; }

static void DropOldest(const Row *keep) {
    Row *oldest = 0;
    for (int i = 0; i < ROW_COUNT; ++i)
        if (Rows[i].surface && &Rows[i] != keep && (!oldest || Rows[i].used < oldest->used)) oldest = &Rows[i];
    if (!oldest) return;
    RowBytes -= RowSize(oldest->surface);
    if (HdRowFreed) HdRowFreed(oldest->surface);   // HD Graphics lets its copy go (VF1Skin_ChainBlit)
    FreeSurface(oldest->surface);
    oldest->surface = 0;
    --VF1Skin_Status.rows;
}

// Each sheet of people, in skin_masks.h's order: how many cells (frames, views) across (vf1_skin_art.COLUMNS) and how
// many people side by side (vf1_skin_art.PEOPLE_ACROSS). Each person is shaded once for all their frames, so a
// colour is toned the same in every frame of theirs: a head row is one head's views, a body, action or sitting
// row one outfit's frames, a big-head row two people (three views each), a portrait row two bodies.
struct SheetColumns { const wchar_t *file; int columns, people; bool lips; };   // lips: LIP_SHEETS, a head sheet
static const SheetColumns SkinColumns[SKIN_SHEET_COUNT] = {
    { L"female_heads00.png", 12, 1, true }, { L"female_heads10.png", 12, 1, true },
    { L"female_bodies00.png", 32, 1, false }, { L"female_actions00.png", 15, 1, false },
    { L"female_sit00.png", 9, 1, false }, { L"male_heads00.png", 12, 1, true }, { L"male_heads10.png", 12, 1, true },
    { L"male_bodies00.png", 32, 1, false }, { L"male_actions00.png", 15, 1, false }, { L"male_sit00.png", 9, 1, false },
    { L"bigheads00.png", 6, 2, true }, { L"bigheads10.png", 6, 2, true },
    { L"highrez_bodies_final2.png", 2, 2, false }, { L"carrying.png", 13, 13, false },
};
enum { SKIN_MOST_FRAMES = 32 };   // the most frames one person has in a row (an outfit's 32 walking frames)

// A cell's width in sheet i (0: the sheet is not one this table knows, and is drawn as the game draws it).
static int CellWidth(int i, int width) {
    const wchar_t *a = SkinColumns[i].file, *b = SkinSheetInfos[i].file;
    while (*a && *a == *b) { ++a; ++b; }
    return *a || *b ? 0 : width / SkinColumns[i].columns;
}

// The width of one person's pictures in a row of sheet i (0: as CellWidth).
static int PersonWidth(int i, int width) {
    return CellWidth(i, width) ? width / SkinColumns[i].people : 0;
}

// The lips of one cell (columns cx0..cx1 of row `row`; vf1_skin_art.py Band's mouths and toned()): lip_pixels in a
// head of at least SkinHeadMin wholly or mostly skin pixels (every skin pixel when the person has none), each piece
// of them in lip_piece with the cheek round it (the skin within SkinLipRing, not the lips) on the art and toned.
// The skin's outline (SkinOutline) is not skin here: the lips are found, and their cheek taken, as without it.
// `inRow` / `outRow`: the row's first line in the game's picture and in the copy, the copy's skin already toned
// (`inPitch`, `outPitch`: bytes a line).
static void Lips(SkinWork &W, const Sheet &s, const SdlFormat *f, const unsigned char *inRow, int inPitch, unsigned char *outRow,
                 int outPitch, int row, int cellHeight, int cx0, int cx1, bool anySolid, const SkinTone &t, double mid,
                 double lo, double hi) {
    const unsigned rs = Shift(f->r), gs = Shift(f->g), bs = Shift(f->b), as = Shift(f->a);
    const unsigned keep = ~(f->r | f->g | f->b);
    const int w = cx1 - cx0, h = cellHeight;
    if (w <= 0 || w > LIP_SIDE_MOST || h > LIP_SIDE_MOST || w * h > LIP_CELL_MOST) return;
    LipW = w;
    LipHt = h;
    for (int k = 0; k < LIP_SIDE_MOST; ++k) { LipRowMin[k] = -1; LipRowMax[k] = -1; LipLowest[k] = -1; }
    unsigned solid = 0, headSize = 0;
    int top = -1, bottom = -1;
    for (int y = 0; y < h; ++y) {
        const int sy = row * cellHeight + y;
        const unsigned *in = (const unsigned *)(inRow + y * inPitch);
        const unsigned char *skin = s.skin + (unsigned)sy * s.stride;
        for (int x = cx0; x < cx1; ++x) {
            const int i = y * w + x - cx0;
            const unsigned p = in[x], alpha = f->a ? (p >> as) & 0xFF : 255u;
            const unsigned m = MaskValue(s, skin, x), part = m == SkinOutline ? 0 : Share(m, alpha);
            LipRgb[i] = ((p >> rs) & 0xFF) | ((p >> gs) & 0xFF) << 8 | ((p >> bs) & 0xFF) << 16;
            double lab[3];
            Oklab(LipRgb[i], lab, &LipHue[i], &LipC[i]);
            LipL[i] = lab[0];
            LipMark[i] = (unsigned char)((part ? LIP_SKIN : 0) | (alpha ? LIP_OPAQUE : 0));
            if (!part) continue;
            ++headSize;
            if (!anySolid || part >= SkinSolidShare) ++solid;
            if (LipRowMin[y] < 0) LipRowMin[y] = x - cx0;
            LipRowMax[y] = x - cx0;
            LipLowest[x - cx0] = y;
            if (top < 0) top = y;
            bottom = y;
        }
    }
    if (top < 0 || solid < SkinHeadMin) return;
    LipFind(W, top, bottom, headSize);
    const int count = LipPieces(W, LIP_FOUND, false);
    for (int k = 0; k < count; ++k) {
        unsigned np = 0, nr = 0;
        for (int i = 0; i < w * h && np < LIP_PIECE_MOST; ++i)
            if (LipLabel[i] == k) { LipPieceAt[np] = i; LipPieceRgb[np++] = LipRgb[i]; }
        // the cheek round the piece: the skin within SkinLipRing of it, not the lips
        ++LipSeenStamp;
        for (unsigned m = 0; m < np; ++m) {
            const int y = LipPieceAt[m] / w, x = LipPieceAt[m] % w;
            for (int yy = y - SkinLipRing; yy <= y + SkinLipRing; ++yy)
                for (int xx = x - SkinLipRing; xx <= x + SkinLipRing; ++xx) {
                    if (yy < 0 || yy >= h || xx < 0 || xx >= w) continue;
                    const int j = yy * w + xx;
                    if (!(LipMark[j] & LIP_SKIN) || (LipMark[j] & LIP_FOUND) || LipSeen[j] == LipSeenStamp) continue;
                    LipSeen[j] = LipSeenStamp;
                    const unsigned b = ((const unsigned *)(outRow + yy * outPitch))[cx0 + xx];
                    double lab[3], hue, c;
                    Oklab(LipRgb[j], lab, &hue, &c);
                    for (int q = 0; q < 3; ++q) LipValues[q][nr] = lab[q];
                    Oklab(((b >> rs) & 0xFF) | ((b >> gs) & 0xFF) << 8 | ((b >> bs) & 0xFF) << 16, lab, &hue, &c);
                    for (int q = 0; q < 3; ++q) LipValues[3 + q][nr] = lab[q];
                    ++nr;
                }
        }
        if (!nr || !np) continue;
        double cheek[3], toned[3];
        for (int q = 0; q < 3; ++q) {
            cheek[q] = Median(LipValues[q], nr);
            toned[q] = Median(LipValues[3 + q], nr);
        }
        LipPiece(W, t, LipPieceRgb, np, mid, cheek, toned, mid - lo, hi - mid, LipPieceMade);
        for (unsigned m = 0; m < np; ++m) {
            const int i = LipPieceAt[m], y = i / w, x = i % w;
            unsigned *out = (unsigned *)(outRow + y * outPitch);
            const unsigned c = LipPieceMade[m];
            out[cx0 + x] = (out[cx0 + x] & keep) | (c & 0xFF) << rs | ((c >> 8) & 0xFF) << gs | ((c >> 16) & 0xFF) << bs;
        }
    }
}

// Row `row` of sheet i (its cells `cellHeight` high, `width` wide, pixels in format `f`: `in` its first line, `inPitch`
// bytes a line) in tone `tone` into `out` (`outPitch` bytes a line): the skin in the tone, everything else (and all
// alpha) as it is. False when the row cannot be toned (it is then not written in full).
static bool ToneCells(int i, const SdlFormat *f, int width, const unsigned char *inRow, int inPitch, int cellHeight,
                      int row, unsigned tone, unsigned char *outRow, int outPitch) {
    const int cellWidth = CellWidth(i, width), personWidth = PersonWidth(i, width);
    if (cellWidth <= 0 || personWidth <= 0 || (personWidth + cellWidth - 1) / cellWidth > SKIN_MOST_FRAMES)
        return false;
    unsigned short control = 0, precise = 0x27F;        // the recolour at double precision, whatever the game set
    __asm { fnstcw control }
    __asm { fldcw precise }
    const Sheet &s = *Published(i);           // read (ReadSheet) before any row of it is made
    SkinWork &W = Work();
    const unsigned rs = Shift(f->r), gs = Shift(f->g), bs = Shift(f->b), as = Shift(f->a);
    const unsigned keep = ~(f->r | f->g | f->b);
    bool ok = true;
    for (int x0 = 0; x0 < width && ok; x0 += personWidth) {        // each person on their own skin
        const int x1 = x0 + personWidth < width ? x0 + personWidth : width;
        // 0. how many skin pixels each of the person's frames has (the middle counts every frame alike)
        unsigned frameAll[SKIN_MOST_FRAMES] = { 0 }, frameSolid[SKIN_MOST_FRAMES] = { 0 }, anySolid = 0, frames = 0;
        for (int y = 0; y < cellHeight; ++y) {
            const int sy = row * cellHeight + y;
            const unsigned *in = (const unsigned *)(inRow + y * inPitch);
            const unsigned char *skin = s.skin + (unsigned)sy * s.stride;
            for (int x = x0; x < x1; ++x) {
                const unsigned m = MaskValue(s, skin, x);
                const unsigned part = Share(m, f->a ? (in[x] >> as) & 0xFF : 255u);
                if (!part) continue;
                ++frameAll[(x - x0) / cellWidth];
                if (Counted(m, part)) { ++frameSolid[(x - x0) / cellWidth]; ++anySolid; }
            }
        }
        const unsigned *frameCounted = anySolid ? frameSolid : frameAll;
        for (int k = 0; k < SKIN_MOST_FRAMES; ++k)
            frames += frameCounted[k] < SkinFrameFull ? frameCounted[k] : SkinFrameFull;
        // 1. the person's skin colours, each with how many skin pixels have it and its weight in the middle
        unsigned pixels = 0, solid = 0;
        for (int y = 0; y < cellHeight && ok; ++y) {
            const int sy = row * cellHeight + y;
            const unsigned *in = (const unsigned *)(inRow + y * inPitch);
            const unsigned char *skin = s.skin + (unsigned)sy * s.stride;
            for (int x = x0; x < x1; ++x) {
                const unsigned p = in[x], m = MaskValue(s, skin, x);
                const unsigned part = Share(m, f->a ? (p >> as) & 0xFF : 255u);
                if (part) {
                    Colour *c = FindColour(W, ((p >> rs) & 0xFF) | ((p >> gs) & 0xFF) << 8 | ((p >> bs) & 0xFF) << 16,
                                           true);
                    if (!c) { ok = false; break; }
                    ++c->all;
                    ++pixels;
                    if (Counted(m, part)) { ++c->count; ++solid; }
                    if (!anySolid || Counted(m, part))
                        c->weight += 1.0 / (double)(frameCounted[(x - x0) / cellWidth] < SkinFrameFull ?
                                                    SkinFrameFull : frameCounted[(x - x0) / cellWidth]);
                }
            }
        }
        // 2. the person's reach (2nd and 98th percentiles), their middle, and each colour in the tone
        double lo = 0, hi = 0, mid = 0;
        if (ok && pixels) {
            CountAll = !solid;             // no wholly or mostly skin pixel: every skin pixel counts
            if (!CountAll) pixels = solid;
            SortColours(W);
            lo = Percentile(W, pixels, SkinPercentiles[0]);
            hi = Percentile(W, pixels, SkinPercentiles[2]);
            mid = Middle(W, SkinTones[tone], lo, hi, frames);
            ShadeColours(W, SkinTones[tone], mid, mid - lo, hi - mid);
        }
        // 3. the copy: the skin in the tone, everything else (and all alpha) as it is
        for (int y = 0; y < cellHeight && ok; ++y) {
            const int sy = row * cellHeight + y;
            const unsigned *in = (const unsigned *)(inRow + y * inPitch);
            unsigned *out = (unsigned *)(outRow + y * outPitch);
            const unsigned char *skin = s.skin + (unsigned)sy * s.stride;
            for (int x = x0; x < x1; ++x) {
                unsigned p = in[x];
                const unsigned part = Share(MaskValue(s, skin, x), f->a ? (p >> as) & 0xFF : 255u);
                if (part) {
                    const unsigned r = (p >> rs) & 0xFF, g = (p >> gs) & 0xFF, b = (p >> bs) & 0xFF;
                    unsigned c = FindColour(W, r | g << 8 | b << 16, false)->value;
                    if (part < 255) {      // blend(): part/255 of the tone over the game's own colour, rounded
                        const unsigned q = 255 - part;
                        c = ((c & 0xFF) * part * 2 + r * q * 2 + 255) / 510
                            | (((c >> 8) & 0xFF) * part * 2 + g * q * 2 + 255) / 510 << 8
                            | (((c >> 16) & 0xFF) * part * 2 + b * q * 2 + 255) / 510 << 16;
                    }
                    p = (p & keep) | (c & 0xFF) << rs | ((c >> 8) & 0xFF) << gs | ((c >> 16) & 0xFF) << bs;
                }
                out[x] = p;
            }
        }
        // 4. a head sheet's lips, each cell's, after the cheek round them is toned
        if (ok && pixels && SkinColumns[i].lips && cellWidth * cellHeight <= LIP_CELL_MOST)
            for (int cx0 = x0; cx0 < x1; cx0 += cellWidth)
                Lips(W, s, f, inRow, inPitch, outRow, outPitch, row, cellHeight, cx0,
                     cx0 + cellWidth < x1 ? cx0 + cellWidth : x1, anySolid != 0, SkinTones[tone], mid, lo, hi);
        ClearColours(W);
    }
    __asm { fldcw control }
    return ok;                     // false: more colours than the table holds
}

static SdlSurface *MakeRow(int i, const SdlSurface *from, int cellHeight, int row, unsigned tone) {
    const int cellWidth = CellWidth(i, from->w), personWidth = PersonWidth(i, from->w);
    if (cellWidth <= 0 || personWidth <= 0 || (personWidth + cellWidth - 1) / cellWidth > SKIN_MOST_FRAMES)
        return 0;
    const SdlFormat *f = from->format;
    SdlSurface *made = CreateSurface(0, from->w, cellHeight, 32, f->r, f->g, f->b, f->a);
    if (!made) return 0;
    if (made->w != from->w || made->h != cellHeight || made->pitch < from->w * 4 || made->format->bytes != 4) {
        FreeSurface(made);
        return 0;
    }
    const unsigned char *in = (const unsigned char *)from->pixels + row * cellHeight * from->pitch;
    if (!ToneCells(i, f, from->w, in, from->pitch, cellHeight, row, tone, (unsigned char *)made->pixels,
                   made->pitch)) {         // this row is drawn as the game draws it
        FreeSurface(made);
        return 0;
    }
    ++VF1Skin_Status.made;
    return made;
}

// ---------------------------------------------------------------- the pre-warm
// One worker thread (StartWarm, at start-up) reads every sheet's mask ahead of the first draw, and after each load
// (Prewarm) makes the rows the family's toned people will be drawn from, with the very same ToneCells on its own tables
// (SkinWork), from a copy of the game's pixels the game's thread made when it queued the row, into that copy's own
// memory: it never touches the game's memory, Rows, SDL or a file other than the sheets and masks it reads. The
// game's thread takes a finished one when it first draws that row (TakeWarm: a copy into a surface of its own, then
// into Rows as if it had made it); one not finished yet it makes itself, as without the worker, and never waits.
// A row's state: who may touch it. FREE, WAITING and READY rows are the game thread's to change; MAKING ones the
// worker's (the game may only mark one DROPPED: the worker then throws it away). Whoever lets a row go frees its `in`
// and `pixels` (each 0 or a VirtualAlloc).
enum { WARM_FREE = 0, WARM_WAITING = 1, WARM_MAKING = 2, WARM_READY = 3, WARM_DROPPED = 4, WARM_TAKEN = 5 };
enum { WARM_MOST = 256 };
static const unsigned WARM_BYTES_MOST = 48u << 20;     // a load's queued rows (each counted twice: copy and made row)
struct WarmRow {
    volatile LONG state;
    int sheet, row, cellHeight;
    unsigned tone;
    SdlFormat format;
    const unsigned char *source;  // the game's picture the row was copied from (its first line): only compared
    int width, sourcePitch;
    unsigned char *in;            // the copy of the game's pixels, width * 4 bytes a line (freed once the row is made)
    unsigned char *pixels;        // the made row, the same size
};
static WarmRow WarmRows[WARM_MOST];
static HANDLE WarmWake;                    // set: the worker has something to do (0: there is no worker)
static volatile LONG WarmSheets;           // bit i: the worker reads sheet i
static volatile unsigned WarmCsr;          // the game thread's SSE control word, the worker's too

static void WarmFree(WarmRow &r) {
    if (r.in) VirtualFree(r.in, 0, MEM_RELEASE);
    if (r.pixels) VirtualFree(r.pixels, 0, MEM_RELEASE);
    r.in = r.pixels = 0;
}

static DWORD WINAPI WarmMain(void *) {
    WarmWork = (SkinWork *)VirtualAlloc(0, sizeof(SkinWork), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!WarmWork) return 0;                // the game's thread makes every row itself
    WarmThread = GetCurrentThreadId();
    for (;;) {
        _mm_setcsr(WarmCsr);                // the same arithmetic as the game thread's, bit for bit
        for (int i = 0; i < SKIN_SHEET_COUNT; ++i)
            if (WarmSheets & (1L << i)) {
                ReadSheet(i);
                _InterlockedAnd(&WarmSheets, ~(1L << i));
            }
        for (int k = 0; k < WARM_MOST; ++k) {
            WarmRow &r = WarmRows[k];
            if (_InterlockedCompareExchange(&r.state, WARM_MAKING, WARM_WAITING) != WARM_WAITING) continue;
            if (ReadSheet(r.sheet).state == SHEET_READY)
                r.pixels = (unsigned char *)VirtualAlloc(0, (unsigned)r.width * 4u * (unsigned)r.cellHeight,
                                                         MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
            const bool made = r.pixels && ToneCells(r.sheet, &r.format, r.width, r.in, r.width * 4, r.cellHeight,
                                                    r.row, r.tone, r.pixels, r.width * 4);
            VirtualFree(r.in, 0, MEM_RELEASE);                  // the copy: done with
            r.in = 0;
            if (made && _InterlockedCompareExchange(&r.state, WARM_READY, WARM_MAKING) == WARM_MAKING) continue;
            WarmFree(r);                                        // not made, or no longer wanted (DROPPED)
            _InterlockedExchange(&r.state, WARM_FREE);
        }
        WaitForSingleObject(WarmWake, INFINITE);
    }
}

// The worker, once (from VF1Skin_Startup): it reads every sheet now. Nothing when a thread cannot be made.
static void StartWarm() {
    WarmWake = CreateEventW(0, FALSE, FALSE, 0);
    if (!WarmWake) return;
    WarmCsr = _mm_getcsr();
    WarmSheets = (1L << SKIN_SHEET_COUNT) - 1;
    HANDLE thread = CreateThread(0, 0, WarmMain, 0, 0, 0);
    if (!thread) {
        CloseHandle(WarmWake);
        WarmWake = 0;
        return;
    }
    HMODULE pinned = 0;                    // the worker's code stays loaded for as long as the process lives
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN, (LPCWSTR)&WarmMain,
                       &pinned);
    SetThreadPriority(thread, THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
}

// Every row queued and not drawn yet is let go (a new load: another family).
static void DropWarm() {
    for (int k = 0; k < WARM_MOST; ++k) {
        WarmRow &r = WarmRows[k];
        if (_InterlockedCompareExchange(&r.state, WARM_DROPPED, WARM_MAKING) == WARM_MAKING) continue;
        if (_InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_WAITING) == WARM_WAITING
            || _InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_READY) == WARM_READY) {
            WarmFree(r);
            _InterlockedExchange(&r.state, WARM_FREE);
        }
    }
}

static bool Cached(int sheet, int row, unsigned tone) {
    const unsigned at = ((unsigned)sheet * 131u + (unsigned)row * 11u + tone) % ROW_COUNT;
    for (int probe = 0; probe < ROW_COUNT; ++probe) {
        const Row &r = Rows[(at + probe) % ROW_COUNT];
        if (r.surface && r.sheet == sheet && r.row == row && r.tone == tone) return true;
    }
    return false;
}

// Row `row` of sheet `sheet` (the game's picture `live`, its cells `cellHeight` high) in tone `tone` for the worker to
// make, unless it is made or queued already or the queue is full. `bytes`: what is queued so far.
static void WarmAdd(int sheet, const SdlSurface *live, int cellHeight, int row, unsigned tone, unsigned *bytes) {
    const SkinSheetInfo &info = SkinSheetInfos[sheet];
    if (row < 0 || !live || live->w != info.width || live->h != info.height || cellHeight <= 0
        || live->format->bytes != 4 || (row + 1) * cellHeight > live->h || Cached(sheet, row, tone))
        return;
    const unsigned size = (unsigned)live->w * 4u * (unsigned)cellHeight;
    if (*bytes + 2 * size > WARM_BYTES_MOST) return;
    WarmRow *free_ = 0;
    for (int k = 0; k < WARM_MOST; ++k) {
        WarmRow &r = WarmRows[k];
        const LONG state = r.state;
        if (state == WARM_FREE) { if (!free_) free_ = &r; continue; }
        if (state != WARM_DROPPED && r.sheet == sheet && r.row == row && r.tone == tone) return;
    }
    if (!free_) return;
    unsigned char *own = (unsigned char *)VirtualAlloc(0, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!own) return;
    const unsigned char *source = (const unsigned char *)live->pixels + row * cellHeight * live->pitch;
    for (int y = 0; y < cellHeight; ++y)
        Copy(own + (unsigned)y * (unsigned)live->w * 4u, source + y * live->pitch, (unsigned)live->w * 4u);
    free_->sheet = sheet;
    free_->row = row;
    free_->tone = tone;
    free_->cellHeight = cellHeight;
    free_->format = *live->format;
    free_->source = source;
    free_->width = live->w;
    free_->sourcePitch = live->pitch;
    free_->in = own;
    free_->pixels = 0;
    *bytes += 2 * size;
    _InterlockedExchange(&free_->state, WARM_WAITING);
}

static void WarmQueue(int sheet, int row, unsigned tone, unsigned *bytes) {
    int cellHeight = 0;
    const SdlSurface *live = LiveSurface(sheet, &cellHeight);
    WarmAdd(sheet, live, cellHeight, row, tone, bytes);
}

// After a load: the rows of everybody in the house who is drawn in a tone, the portraits' first (the house draws its
// own at once), then the heads, the actions and sitting, and the bodies; then the Family Tree's people's portraits.
// The sheets, rows and columns are vf1_people_pictures.py's (heads 0..1 female, 5..6 male, the ..10 file from 45).
static void Prewarm() {
    if (!WarmWake || Suspended) return;
    DropWarm();
    enum { F_HEADS = 0, F_BODIES = 2, F_ACTIONS = 3, F_SIT = 4, M_HEADS = 5, M_BODIES = 7, M_ACTIONS = 8, M_SIT = 9,
           BIG_HEADS = 10, BIG_BODIES = 12 };
    unsigned bytes = 0;
    for (int pass = 0; pass < 4; ++pass)
        for (int slot = 0; slot < (int)SKIN_HOUSEHOLD_SLOTS; ++slot) {
            const unsigned tone = Exists(slot) ? Drawn(SlotPerson(slot)) : 0;
            if (!tone) continue;
            const unsigned char *v = Villager(slot);
            const bool female = I32(v, SKIN_VILLAGER_GENDER) == 1, old = I32(v, SKIN_VILLAGER_AGE) >= 900;
            const int head = I32(v, SKIN_VILLAGER_HEAD), body = I32(v, SKIN_VILLAGER_BODY);
            if (pass == 0) {
                WarmQueue(BIG_HEADS + (old ? 1 : 0), head, tone, &bytes);
                WarmQueue(BIG_BODIES, body, tone, &bytes);
            } else if (pass == 1) {
                WarmQueue((female ? F_HEADS : M_HEADS) + (old ? 1 : 0), head, tone, &bytes);
            } else if (pass == 2) {
                WarmQueue(female ? F_ACTIONS : M_ACTIONS, body, tone, &bytes);
                WarmQueue(female ? F_SIT : M_SIT, body, tone, &bytes);
            } else {
                WarmQueue(female ? F_BODIES : M_BODIES, body, tone, &bytes);
            }
        }
    for (unsigned k = 0; k < EntryCount; ++k) {
        const Entry &e = Entries[k];
        const unsigned tone = Drawn(&e);
        if (!tone || !e.gen[0]) continue;
        WarmQueue(BIG_HEADS, e.head, tone, &bytes);
        WarmQueue(BIG_BODIES, e.body, tone, &bytes);
    }
    WarmCsr = _mm_getcsr();
    SetEvent(WarmWake);
}

// A row the worker made for this draw (0: none; the game's thread then makes it itself). Never waits: one still
// queued is taken off the queue, one being made is let go.
static SdlSurface *TakeWarm(int sheet, const SdlSurface *from, int cellHeight, int row, unsigned tone) {
    for (int k = 0; k < WARM_MOST; ++k) {
        WarmRow &r = WarmRows[k];
        for (;;) {
            const LONG state = r.state;
            if (state == WARM_FREE || state == WARM_DROPPED || r.sheet != sheet || r.row != row || r.tone != tone)
                break;
            if (state == WARM_WAITING) {
                if (_InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_WAITING) != WARM_WAITING) continue;
                WarmFree(r);
                _InterlockedExchange(&r.state, WARM_FREE);
                return 0;
            }
            if (state == WARM_MAKING) {
                if (_InterlockedCompareExchange(&r.state, WARM_DROPPED, WARM_MAKING) == WARM_MAKING) return 0;
                continue;
            }
            if (_InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_READY) != WARM_READY) continue;
            const SdlFormat *f = from->format;
            SdlSurface *made = 0;
            if (r.source == (const unsigned char *)from->pixels + row * cellHeight * from->pitch && r.width == from->w
                && r.sourcePitch == from->pitch && r.cellHeight == cellHeight && r.format.r == f->r && r.format.g == f->g
                && r.format.b == f->b && r.format.a == f->a)
                made = CreateSurface(0, from->w, cellHeight, 32, f->r, f->g, f->b, f->a);
            if (made && (made->w != from->w || made->h != cellHeight || made->pitch < from->w * 4
                         || made->format->bytes != 4)) {
                FreeSurface(made);
                made = 0;
            }
            for (int y = 0; made && y < cellHeight; ++y)
                Copy((unsigned char *)made->pixels + y * made->pitch, r.pixels + y * from->w * 4, (unsigned)from->w * 4u);
            WarmFree(r);
            _InterlockedExchange(&r.state, WARM_FREE);
            if (made) ++VF1Skin_Status.made;
            return made;
        }
    }
    return 0;
}

static SdlSurface *RowFor(int sheet, const SdlSurface *from, int cellHeight, int row, unsigned tone) {
    unsigned at = ((unsigned)sheet * 131u + (unsigned)row * 11u + tone) % ROW_COUNT;
    Row *free_ = 0;
    for (int probe = 0; probe < ROW_COUNT; ++probe) {
        Row &r = Rows[(at + probe) % ROW_COUNT];
        if (r.surface && r.sheet == sheet && r.row == row && r.tone == tone) { r.used = ++RowClock; return r.surface; }
        if (!r.surface && !free_) free_ = &r;
    }
    if (!free_) { DropOldest(0); return 0; }       // full: this draw is the game's own, the next finds room
    SdlSurface *made = TakeWarm(sheet, from, cellHeight, row, tone);
    if (!made) made = MakeRow(sheet, from, cellHeight, row, tone);
    if (!made) return 0;
    free_->surface = made;
    if (HdRowKept) HdRowKept(made, from, cellHeight, row);   // HD Graphics makes its HD art once (VF1Skin_ChainBlit)
    free_->sheet = (unsigned short)sheet;
    free_->row = (unsigned short)row;
    free_->tone = (unsigned char)tone;
    free_->used = ++RowClock;
    RowBytes += RowSize(made);
    ++VF1Skin_Status.rows;
    while (RowBytes > ROW_BYTES_MOST) DropOldest(free_);
    VF1Skin_Status.bytes = RowBytes;
    return made;
}

// ================================================================ the hooks
static volatile unsigned CurrentTone;      // the tone of the person being drawn, 0 for none
// Inside the carried-items draw: TONE_BUNDLES while any of the babies carried has a tone; each bundle then takes the
// tone of its own baby (BabyTone(Carrier, k), k counting the bundles drawn so far), so twins and triplets of
// different tones are each drawn in theirs and a Default/Base Game baby beside a toned one keeps the game's own skin.
enum { TONE_BUNDLES = 0xFF };
static const unsigned char *Carrier;       // whose carried-items draw is running, 0 for none
static unsigned BundlesDrawn;              // bundles (carrying.png cell 3) drawn so far in it

struct BlitArgs { SdlSurface *surface; int x, y, left, top, right, bottom; };

static void __cdecl SwapBlit(BlitArgs *a) {
    unsigned tone = CurrentTone;
    if (!tone || (tone > SKIN_TONE_COUNT && tone != TONE_BUNDLES) || !a->surface) return;
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        int cellHeight = 0;
        SdlSurface *live = LiveSurface(i, &cellHeight);
        if (live != a->surface) continue;
        const SkinSheetInfo &info = SkinSheetInfos[i];
        const Sheet &s = ReadSheet(i);

        if (s.state != SHEET_READY || live->w != info.width || live->h != info.height || cellHeight <= 0
            || live->format->bytes != 4 || a->top < 0 || a->bottom > live->h || a->top >= a->bottom)
            return;
        if (info.image == 0x68u) {                    // carrying.png: only the held babies (cell 3) are toned,
            const int cell = live->w / SKIN_CARRYING_COLUMNS;     // each in its own baby's tone, never the carrier's
            if (tone != TONE_BUNDLES || a->right <= SKIN_BABY_CELL * cell || a->left >= (SKIN_BABY_CELL + 1) * cell)
                return;
            tone = BabyTone(Carrier, BundlesDrawn++);
            if (!tone) return;
        } else if (tone == TONE_BUNDLES) {
            return;                                   // in the carried-items draw nothing else is a person's skin
        }
        const int row = a->top / cellHeight;
        if (a->bottom > (row + 1) * cellHeight) return;      // more than one row: not a cell
        SdlSurface *made = RowFor(i, live, cellHeight, row, tone);
        if (!made) return;
        a->surface = made;
        a->top -= row * cellHeight;
        a->bottom -= row * cellHeight;
        ++VF1Skin_Status.swapped;
        return;
    }
}

// Inline assembly cannot read the generated header's enums and `u` suffixes: the indices and offsets it uses, checked.
#define E_BLIT 0
#define E_DRAW 1
#define E_PORTRAIT 2
#define E_EVENT 3
#define C_PARENT1 2
#define C_PARENT2 3
#define C_CHILD 4
#define OFF_PARENT1 4
#define OFF_PARENT2 0DCh
#define OFF_CHILD 1B8h
typedef char AsmIndexCheck[SKIN_ENTRY_BLIT == E_BLIT && SKIN_ENTRY_DRAW_VILLAGER == E_DRAW && SKIN_ENTRY_PORTRAIT ==
                           E_PORTRAIT && SKIN_ENTRY_EVENT_PORTRAIT == E_EVENT && SKIN_CALL_TREE_PARENT1 == C_PARENT1 &&
                           SKIN_CALL_TREE_PARENT2 == C_PARENT2 && SKIN_CALL_TREE_CHILD == C_CHILD &&
                           SKIN_TREE_PARENT1_REGISTER_OFFSET == 0x4 && SKIN_TREE_PARENT2_REGISTER_OFFSET == 0xDC &&
                           SKIN_TREE_CHILD_REGISTER_OFFSET == 0x1B8 ? 1 : -1];

// ---- the trampolines and the entry hooks' frames (one per hook: none of these functions is ever re-entered)
__declspec(align(4096)) static unsigned char Trampolines[4096];
static void *EntryNext[4];                 // SKIN_ENTRY_*: where the game's own code goes on
static unsigned EntryReturn[4], EntryTone[4];
static void *CallNext[8];                  // SKIN_CALL_*: what each retargeted call called before
static unsigned CallReturn[8], CallTone[8];

static __declspec(naked) void BlitHook() {
    __asm {
        cmp dword ptr [CurrentTone], 0
        je go
        pushad
        lea eax, [esp + 24h]
        push eax
        call SwapBlit
        add esp, 4
        popad
    go:
        jmp dword ptr [EntryNext + 4 * E_BLIT]
    }
}

// HD Graphics (vf1sharp.dll's HD renderer, started after this DLL) follows this hook rather than the game's blitter
// entry this DLL holds: from now on BlitHook goes on to `handler` (with the very same stack: the swapped row is what
// it sees), and `handler` goes on to what BlitHook went to before, which is returned. `kept` and `freed` hear of the
// rows (HdRowKept, HdRowFreed). Called again with that returned address (and nulls) to undo. Null when Skin Tones is
// not installed (nothing changed).
extern "C" __declspec(dllexport) void *__cdecl VF1Skin_ChainBlit(void *handler, HdRowKeptFn kept, HdRowFn freed) {
    if (!handler || !VF1Skin_Status.installed) return 0;
    HdRowKept = kept;
    HdRowFreed = freed;
    return InterlockedExchangePointer(&EntryNext[E_BLIT], handler);
}

// Each hook: work out the tone, note it (keeping the one before), run the game's own function with the very same
// stack, put the tone before back.
#define TONED_CALL(retArray, toneArray, k, nextArray)            \
    __asm mov edx, dword ptr [CurrentTone]                                  \
    __asm mov dword ptr [toneArray + 4 * k], edx                            \
    __asm mov dword ptr [CurrentTone], eax                                  \
    __asm popad                                                             \
    __asm pop dword ptr [retArray + 4 * k]                                  \
    __asm call dword ptr [nextArray + 4 * k]                                \
    __asm push eax                                                          \
    __asm mov eax, dword ptr [toneArray + 4 * k]                            \
    __asm mov dword ptr [CurrentTone], eax                                  \
    __asm pop eax                                                           \
    __asm jmp dword ptr [retArray + 4 * k]

static __declspec(naked) void DrawVillagerHook() {
    __asm {
        pushad
        push dword ptr [esp + 24h]
        call ToneForSlot
        add esp, 4
    }
    TONED_CALL(EntryReturn, EntryTone, E_DRAW, EntryNext)
}

static __declspec(naked) void PortraitHook() {
    __asm {
        pushad
        push ecx
        call ToneForVillager
        add esp, 4
    }
    TONED_CALL(EntryReturn, EntryTone, E_PORTRAIT, EntryNext)
}

static __declspec(naked) void EventPortraitHook() {
    __asm {
        pushad
        push ecx
        call ToneForVillager
        add esp, 4
    }
    TONED_CALL(EntryReturn, EntryTone, E_EVENT, EntryNext)
}

static __declspec(naked) void TreeParent1Hook() {
    __asm {
        pushad
        lea eax, [edi + OFF_PARENT1]
        push eax
        call ToneForPeep
        add esp, 4
    }
    TONED_CALL(CallReturn, CallTone, C_PARENT1, CallNext)
}

static __declspec(naked) void TreeParent2Hook() {
    __asm {
        pushad
        lea eax, [edi + OFF_PARENT2]
        push eax
        call ToneForPeep
        add esp, 4
    }
    TONED_CALL(CallReturn, CallTone, C_PARENT2, CallNext)
}

static __declspec(naked) void TreeChildHook() {
    __asm {
        pushad
        lea eax, [ebp + OFF_CHILD]
        push eax
        call ToneForPeep
        add esp, 4
    }
    TONED_CALL(CallReturn, CallTone, C_CHILD, CallNext)
}

// The carried-items draw: inside it only the held babies (carrying.png cell 3) may be toned, each in its own tone.
typedef void (__thiscall *CarriedFn)(void *manager, void *villager, int x, int y);
static void CarriedDraw(int call, void *manager, void *villager, int x, int y) {
    const unsigned before = CurrentTone, drawn = BundlesDrawn;
    const unsigned char *carrier = Carrier;
    Carrier = (const unsigned char *)villager;
    BundlesDrawn = 0;
    unsigned any = 0;
    for (unsigned k = 0; k < SKIN_RESERVED_BABIES; ++k) any |= BabyTone(Carrier, k);
    CurrentTone = any ? TONE_BUNDLES : 0;
    ((CarriedFn)CallNext[call])(manager, villager, x, y);
    CurrentTone = before;
    Carrier = carrier;
    BundlesDrawn = drawn;
}
static void __fastcall Carried1Hook(void *manager, void *, void *villager, int x, int y) {
    CarriedDraw(SKIN_CALL_CARRIED_1, manager, villager, x, y);
}
static void __fastcall Carried2Hook(void *manager, void *, void *villager, int x, int y) {
    CarriedDraw(SKIN_CALL_CARRIED_2, manager, villager, x, y);
}

// ---- the conception: the babies are made, hidden, in the reserved slots; each is given its tone now, once.

// The father: the conception step passes the patriarch's head and body (0x48EB99..0x48EBB2; its name argument is the
// constant "Joey"), so he is the father when they are his (as vf1logs.dll finds him).
// When the patriarch is not him (a revived father with no career, whom GetPatriarch does not name), the Family History
// log (vf1logs.dll, when it is there) is asked: the father it found at this conception (VF1Logs_ConceptionFather),
// still with the head and body the step passed.
typedef unsigned char *(__thiscall *ManagerFn)(void *manager);
typedef int (__cdecl *LogsFatherFn)(int mother);
static Entry *FatherOf(int motherSlot, int head, int body) {
    const unsigned char *p = ((ManagerFn)SKIN_FN_GET_PATRIARCH)(Manager());
    int slot = SlotOf(p);
    if (slot >= 0 && I32(p, SKIN_VILLAGER_HEAD) == head && I32(p, SKIN_VILLAGER_BODY) == body) return Person(slot);
    HMODULE logs = GetModuleHandleW(L"vf1logs.dll");
    LogsFatherFn father = logs ? (LogsFatherFn)GetProcAddress(logs, "VF1Logs_ConceptionFather") : 0;
    slot = father && motherSlot >= 0 ? father(motherSlot) : -1;
    const unsigned char *f = Villager(slot);
    if (!f || slot == motherSlot || I32(f, SKIN_VILLAGER_HEAD) != head || I32(f, SKIN_VILLAGER_BODY) != body) return 0;
    return Person(slot);
}

static const unsigned kVillagerLikes = 0x13620;      // InitTwin's copy 0x4853A1..0x4853F2
static void BabiesMade(const unsigned char *mother, int head, int body) {
    const unsigned char *gs = GameState();
    if (!gs || Suspended) return;
    int motherSlot = SlotOf(mother);
    int m = NumericTone(motherSlot >= 0 ? Person(motherSlot) : 0);
    int f = NumericTone(FatherOf(motherSlot, head, body));
    int babies[3], n = 0;
    for (int k = 0; k < 3; ++k) {
        int slot = I32(gs, SKIN_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k);
        const unsigned char *v = Villager(slot);
        // a baby of this conception: a record made and hidden until the birth (a slot still reserved from an earlier
        // pregnancy holds someone in the house, or nobody)
        if (!v || slot == motherSlot || !v[SKIN_VILLAGER_NAME] || v[SKIN_VILLAGER_PRESENT]) continue;
        babies[n++] = slot;
    }
    // Twins and triplets: one outcome for the whole birth (a single baby rolls nothing more than it did before)
    const int outcome = n > 1 ? TwinsOutcome() : TWINS_NONE;
    if (outcome) ++VF1Skin_Status.multiples;
    int tones[3] = { 0, 0, 0 };
    for (int i = 0; i < n; ++i) {
        // Same tone is for identical babies. With Fraternal Twins/Triplets a baby like none before it has a tone of its
        // own, as a baby born alone; one like nobody in the birth is kept as Each inherits, which its record then says.
        int like = -1, others = 0;
        for (int j = 0; j < n; ++j) {
            if (j == i || !BabiesAlike(Villager(babies[i]), Villager(babies[j]), SKIN_VILLAGER_GENDER, SKIN_VILLAGER_HEAD,
                                       SKIN_VILLAGER_BODY, kVillagerLikes)) continue;
            ++others;
            if (j < i && like < 0) like = j;
        }
        int tone;
        if (outcome == TWINS_RANDOM) tone = ToneAt((int)Random(SKIN_SCALE) + 1);       // each any of the eleven
        else if (like < 0 || outcome == TWINS_INHERIT) tone = Newborn(f, m);           // each its own roll
        else tone = tones[like];                                                        // Same tone: its twin's
        tones[i] = tone;
        Bind(babies[i], tone, tone, 0);
        BabyTwins[babies[i]] = (unsigned char)(outcome == TWINS_SAME && !others ? TWINS_INHERIT : outcome);
        ++VF1Skin_Status.babies;
    }
}

typedef bool (__thiscall *ImpregnateFn)(void *villager, int one, const char *father, int head, int body, int flag);
static bool __fastcall ConceptionWrapper(void *mother, void *, int one, const char *father, int head, int body, int flag) {
    bool ok = ((ImpregnateFn)CallNext[SKIN_CALL_CONCEPTION])(mother, one, father, head, body, flag);
    if (ok) BabiesMade((const unsigned char *)mother, head, body);
    return ok;
}

// ---- random new people: SpawnSpecificPeep's three-argument wrapper 0x48BC60 (skin_spawn.h), its entry hooked
typedef int (__thiscall *SpawnPeepFn)(void *manager, int voice, int gender, int age);
static SpawnPeepFn SpawnNext;              // the trampoline: the wrapper's first two instructions, then the rest of it
static const unsigned SKIN_FN_GRAPHICS_GET = 0x44F7C0u, SKIN_FN_IMAGE_GRID = 0x44F5A0u;

// Row `row` of sheet `sheet` in tone `tone`, made now and kept in Rows (RowFor), so the first draw of it only copies.
// A picture the game has not loaded yet this session (the first Adoption certificate after the title screen) is
// loaded now by the game's own GetImageGrid, exactly as the portrait's draw is about to load it (theGraphicsManager::
// Get 0x44F7C0, then GetImageGrid(EImage) 0x44F5A0: the image table entry's grid, made once and kept).
typedef void *(__cdecl *GraphicsGetFn)();
typedef void *(__thiscall *ImageGridFn)(void *graphics, int image);
static void RowNow(int sheet, int row, unsigned tone) {
    int cellHeight = 0;
    SdlSurface *live = LiveSurface(sheet, &cellHeight);
    const unsigned entry = SKIN_IMAGE_ENTRIES[sheet];
    if (!live && !*(void *const *)(entry + SKIN_IMAGE_ENTRY_GRID)) {
        const int image = (int)((entry - SKIN_IMAGE_TABLE) / SKIN_IMAGE_ENTRY_SIZE);
        // the two functions as the vanilla executable has them: Get's `push -1; push <handler>`, the grid's
        // `mov ecx, [ecx]; jmp`
        const unsigned char *get = (const unsigned char *)SKIN_FN_GRAPHICS_GET;
        const unsigned char *grid = (const unsigned char *)SKIN_FN_IMAGE_GRID;
        const bool stock = get[0] == 0x6A && get[1] == 0xFF && get[2] == 0x68 && grid[0] == 0x8B && grid[1] == 0x09
                        && grid[2] == 0xE9;
        void *graphics = stock && *(const int *)entry == image ? ((GraphicsGetFn)SKIN_FN_GRAPHICS_GET)() : 0;
        if (graphics) ((ImageGridFn)SKIN_FN_IMAGE_GRID)(graphics, image);
        live = LiveSurface(sheet, &cellHeight);
    }
    const SkinSheetInfo &info = SkinSheetInfos[sheet];
    if (!live || live->w != info.width || live->h != info.height || cellHeight <= 0 || live->format->bytes != 4
        || row < 0 || (row + 1) * cellHeight > live->h || ReadSheet(sheet).state != SHEET_READY)
        return;
    RowFor(sheet, live, cellHeight, row, tone);
}

// A random new person's portrait (0x486B60: the Adoption certificate's and the proposal's big head and big body,
// rows head and body of bigheads00/10.png and highrez_bodies_final2.png) made the moment they are rolled, before the
// scene can draw them: their very first frame is drawn in their tone and only copies a kept row.
static void PortraitRowsNow(int slot) {
    enum { BIG_HEADS = 10, BIG_BODIES = 12 };
    const unsigned tone = Exists(slot) ? Drawn(SlotPerson(slot)) : 0;
    if (!tone) return;
    const unsigned char *v = Villager(slot);
    RowNow(BIG_HEADS + (I32(v, SKIN_VILLAGER_AGE) >= 900 ? 1 : 0), I32(v, SKIN_VILLAGER_HEAD), tone);
    RowNow(BIG_BODIES, I32(v, SKIN_VILLAGER_BODY), tone);
}

// The title screen's background family (CIntroPage2::Enter's call 0x44CAE6) is never shown in a portrait: nothing is
// made ahead for them. (The hook is the wrapper's first instruction, a jmp: the return address is the caller's.)
static const unsigned SKIN_INTRO_SPAWN_RETURN = 0x44CAE6u + 5u;
static int __fastcall SpawnHook(void *manager, void *, int voice, int gender, int age) {
    const int slot = SpawnNext(manager, voice, gender, age);
    if (VF1Skin_Status.installed) {
        NewPerson(slot);
        if ((unsigned)_ReturnAddress() != SKIN_INTRO_SPAWN_RETURN) PortraitRowsNow(slot);
    }
    return slot;
}

// ---- renames: the entry follows the name the game gives (it calls ChangeName first, then copies the name in)
typedef void (__thiscall *ChangeNameFn)(void *tree, void *villager, const char *name);
static void Renamed(const void *villager, const char *name) {
    int slot = SlotOf(villager);
    if (slot < 0 || !name) return;
    Entry *e = SlotPerson(slot);
    if (!e) return;
    CopyName(e->name, name);
    for (unsigned k = 0; k < EntryCount; ++k)          // a copy of them (the same person) follows too
        if (&Entries[k] != e && Entries[k].person == e->person && Entries[k].slot < 0) CopyName(Entries[k].name, name);
}
static void __fastcall ChangeName1Hook(void *tree, void *, void *villager, const char *name) {
    ((ChangeNameFn)CallNext[SKIN_CALL_CHANGE_NAME_1])(tree, villager, name);
    Renamed(villager, name);
}
static void __fastcall ChangeName2Hook(void *tree, void *, void *villager, const char *name) {
    ((ChangeNameFn)CallNext[SKIN_CALL_CHANGE_NAME_2])(tree, villager, name);
    Renamed(villager, name);
}

// ================================================================ the file
// The Up to 28 Children sidecar's layout (vf1kids.cpp) with its own tag: "VF1SKIN\0", version 1, "VF1V101\0", file
// size, save file FNV-1a 64 and size, generations, parent 1 slot and gender, entry count, the entries (kEntry bytes
// each), FNV-1a 64 of everything before it.
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);
static GameStateSlotFn NextLoad, NextSave;

static const unsigned kHeader = 52;
static const unsigned kMaxFile = kHeader + kMaxEntries * kEntry + 8;
static const unsigned kVersion = 1;
static unsigned char FileBuffer[kMaxFile];
static unsigned char HashBuffer[0x10000];

struct Sidecar { unsigned long long saveHash; unsigned saveSize; int generations, parentSlot, parentGender; unsigned count;
                 Entry entries[kMaxEntries]; };
static Sidecar Loaded, BackupFile, MineFile, OldFile;

static void Put32(unsigned char *p, unsigned v) { p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24); }
static unsigned Get32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((unsigned)p[3] << 24); }

enum { FILE_MISSING = 0, FILE_OK = 1, FILE_DAMAGED = -1, FILE_SHUT = -2, FILE_FOREIGN = -3 };
static const unsigned kOpenTries = 5;
static const DWORD kOpenWaitMs[4] = { 10, 40, 200, 750 };   // about a second in all, as before; a short hold waits 10 ms, not 250

static bool Transient(DWORD e) { return e == ERROR_SHARING_VIOLATION || e == ERROR_LOCK_VIOLATION || e == ERROR_ACCESS_DENIED; }

static HANDLE OpenForRead(const char *path, DWORD *error) {
    for (unsigned k = 0;; ++k) {
        HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL,
                                       0);
        if (h != INVALID_HANDLE_VALUE) { *error = 0; return h; }
        DWORD e = GetLastError();
        if (!Transient(e) || k + 1 >= kOpenTries) { *error = e; return h; }
        Sleep(kOpenWaitMs[k]);
    }
}

static int OpenFailure(DWORD e) { return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? FILE_MISSING : FILE_SHUT; }

// The Windows error of the last save file that could not be read whole, of the last write and of the last set-aside
// that failed (each logged with it: nothing fails silently).
static DWORD HashError, WriteError, AsideError;

static int HashFile(const char *path, unsigned long long *hash, unsigned *size) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) { HashError = error; return OpenFailure(error); }
    unsigned long long v = kFnvBasis;
    unsigned total = 0;
    int r = FILE_OK;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, HashBuffer, sizeof(HashBuffer), &got, 0)) { HashError = GetLastError(); r = FILE_SHUT; break; }
        if (!got) break;
        v = Fnv(v, HashBuffer, got);
        total += got;
    }
    CloseHandle(h);
    *hash = v;
    *size = total;
    return r;
}

// Every tones file path buffer: SidecarPath refuses a path that does not fit (never cut). The router's own
// (../common/save_route.h), so its deepest place fits; a path past MAX_PATH (a deep save folder) is read and written
// by its long form (../common/long_path.h).
static const unsigned kSidecarPathCap = VF1_ROUTE_CAP;

// The slot's file where the router (native/common/save_route.h) puts it: the older layout's "Virtual Families 1
// Patcher Data\Skin Tones\<save file>.dat" or the save's own "Virtual Families 1 Patcher\Save <S>\Data\Skin Tones\...",
// and its folder. `link` (when given) is the link the router found on the way to the save's own place.
static bool SidecarPath(void *state, int slot, char *out, unsigned cap, char *saveOut, char *folder, char *link = 0) {
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[SKIN_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save) return false;
    unsigned n = Length(save);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    if (saveOut) Copy(saveOut, save, n + 1);
    static Vf1Route route;
    if (!vf1_route_sidecar(&route, save, "Skin Tones", ".dat")) return false;
    unsigned p = Length(route.path);
    if (Length(route.older) + 1 >= cap || p + 1 >= cap) return false;
    Copy(out, route.path, p + 1);
    if (folder) Copy(folder, route.folder, Length(route.folder) + 1);
    if (link) Copy(link, route.link, Length(route.link) + 1);
    return true;
}

static void EnsureFolders(const char *tones) {
    char path[kSidecarPathCap];
    unsigned n = Length(tones);
    if (n + 1 >= sizeof(path)) return;
    Copy(path, tones, n + 1);
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != '\\') --cut;
    if (cut > 1) {
        path[cut - 1] = 0;
        vf2_long_CreateDirectory(path, 0);
        path[cut - 1] = '\\';
    }
    vf2_long_CreateDirectory(path, 0);
}

static bool EntryValid(const Entry &e) {
    if (e.slot < -1 || e.slot >= (int)SKIN_HOUSEHOLD_SLOTS || (e.gender != 0 && e.gender != 1) || e.name[25] != 0) return false;
    if (!((e.tone >= 1 && e.tone <= SKIN_TONE_COUNT) || e.tone == TONE_DEFAULT || e.tone == TONE_NONE)) return false;
    const unsigned birth = e.birth & kBirthTone, twins = (unsigned)e.birth >> kTwinsShift;
    if (!(birth <= SKIN_TONE_COUNT || birth == TONE_DEFAULT) || twins > TWINS_RANDOM) return false;
    for (int k = 0; k < 2; ++k)
        if (e.gen[k] < 0 || e.gen[k] > (int)SKIN_TREE_GENERATIONS || e.place[k] < 0 || e.place[k] >= PLACES) return false;
    return true;
}

static int ReadSidecar(const char *path, Sidecar *out) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    DWORD got = 0;
    BOOL ok = ReadFile(h, FileBuffer, kMaxFile, &got, 0);
    DWORD more = 0;
    unsigned char extra[1];
    BOOL okMore = TRUE;
    if (ok && got == kMaxFile) okMore = ReadFile(h, extra, 1, &more, 0);
    CloseHandle(h);
    if (!ok || !okMore) return FILE_SHUT;
    if (more) return FILE_DAMAGED;
    static const unsigned char magic[8] = { 'V', 'F', '1', 'S', 'K', 'I', 'N', 0 };
    static const unsigned char tag[8] = { 'V', 'F', '1', 'V', '1', '0', '1', 0 };
    if (got < kHeader + 8) return FILE_DAMAGED;
    for (unsigned k = 0; k < 8; ++k) if (FileBuffer[k] != magic[k] || FileBuffer[12 + k] != tag[k]) return FILE_DAMAGED;
    if (Get32(FileBuffer + 8) != kVersion || Get32(FileBuffer + 20) != got) return FILE_DAMAGED;
    unsigned count = Get32(FileBuffer + 48);
    if (count > kMaxEntries || got != kHeader + count * kEntry + 8) return FILE_DAMAGED;
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, got - 8);
    if (Get32(FileBuffer + got - 8) != (unsigned)sum || Get32(FileBuffer + got - 4) != (unsigned)(sum >> 32))
        return FILE_DAMAGED;
    for (unsigned i = 0; i < count; ++i) {
        Copy(&out->entries[i], FileBuffer + kHeader + i * kEntry, kEntry);
        if (!EntryValid(out->entries[i])) return FILE_DAMAGED;
    }
    out->saveHash = Get32(FileBuffer + 24) | ((unsigned long long)Get32(FileBuffer + 28) << 32);
    out->saveSize = Get32(FileBuffer + 32);
    out->generations = (int)Get32(FileBuffer + 36);
    out->parentSlot = (int)Get32(FileBuffer + 40);
    out->parentGender = (int)Get32(FileBuffer + 44);
    out->count = count;
    return FILE_OK;
}

static bool WriteSidecar(const char *path, const char *folder, const char *link, unsigned long long saveHash,
                         unsigned saveSize) {
    unsigned char *rec = Record(Generations());
    unsigned size = kHeader + EntryCount * kEntry + 8;
    Zero(FileBuffer, kHeader);
    Copy(FileBuffer, "VF1SKIN\0", 8);
    Put32(FileBuffer + 8, kVersion);
    Copy(FileBuffer + 12, "VF1V101\0", 8);
    Put32(FileBuffer + 20, size);
    Put32(FileBuffer + 24, (unsigned)saveHash);
    Put32(FileBuffer + 28, (unsigned)(saveHash >> 32));
    Put32(FileBuffer + 32, saveSize);
    Put32(FileBuffer + 36, (unsigned)Generations());
    Put32(FileBuffer + 40, rec ? (unsigned)I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_SLOT) : 0xFFFFFFFFu);
    Put32(FileBuffer + 44, rec ? (unsigned)I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_GENDER) : 0xFFFFFFFFu);
    Put32(FileBuffer + 48, EntryCount);
    Copy(FileBuffer + kHeader, Entries, EntryCount * kEntry);
    // a twin or triplet not born yet: its birth's outcome, for the Birth record after a load
    for (unsigned s = 0; s < SKIN_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = BabyTwins[s] ? Villager((int)s) : 0;
        Entry *e = v && !v[SKIN_VILLAGER_PRESENT] ? SlotPerson((int)s) : 0;
        if (e) FileBuffer[kHeader + (unsigned)(e - Entries) * kEntry + kBirthAt] |= (unsigned char)(BabyTwins[s] << kTwinsShift);
    }
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, size - 8);
    Put32(FileBuffer + size - 8, (unsigned)sum);
    Put32(FileBuffer + size - 4, (unsigned)(sum >> 32));
    EnsureFolders(folder);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_route.h)
    char temp[kSidecarPathCap + 8], helperLink[VF1_ROUTE_CAP + VF1_ROUTE_HELPER_ROOM];
    WriteError = ERROR_FILENAME_EXCED_RANGE;                // a name that does not fit is refused, never cut
    if (!vf1_route_temp(path, link, ".tmp", temp, sizeof(temp), helperLink, sizeof(helperLink))) return false;
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) { WriteError = GetLastError(); return false; }
    DWORD written = 0;
    BOOL ok = WriteFile(h, FileBuffer, size, &written, 0);
    if (!ok) {
        WriteError = GetLastError();                        // captured right after the failing call
    } else if (written != size) {
        ok = FALSE;
        WriteError = 0;                                     // no Windows error: a short write, logged as one
        Log("the skin tones' file's temporary file was written short (short write, %u of %u bytes): \"%s\"", written, size, temp);
    } else if (!FlushFileBuffers(h)) {
        ok = FALSE;
        WriteError = GetLastError();
    }
    CloseHandle(h);
    if (!ok) { vf2_long_DeleteFile(temp); return false; }
    if (!vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING)) {
        WriteError = GetLastError();
        vf2_long_DeleteFile(temp);
        return false;
    }
    vf1_route_note_at(helperLink, temp);     // its temporary file written in the older place because of a link
    return true;
}

static bool MoveAside(const char *path) {
    char aside[kSidecarPathCap + 32];
    unsigned n = Length(path);
    DWORD error = ERROR_FILENAME_EXCED_RANGE;
    if (n >= 4 && n + 17 <= sizeof(aside)) {
        Copy(aside, path, n - 4);
        for (unsigned k = 1; k < 1000; ++k) {
            unsigned m = n - 4;
            static const char mid[] = ".unreadable-";
            Copy(aside + m, mid, sizeof(mid) - 1);
            m += sizeof(mid) - 1;
            char digits[4];
            unsigned d = 0, v = k;
            do { digits[d++] = (char)('0' + v % 10); v /= 10; } while (v);
            while (d) aside[m++] = digits[--d];
            Copy(aside + m, ".dat", 5);
            if (vf2_long_MoveFileEx(path, aside, 0)) return true;
            error = GetLastError();
            if (error != ERROR_ALREADY_EXISTS && error != ERROR_FILE_EXISTS) break;
        }
    }
    AsideError = error;                     // the callers name it in their own lines too
    vf1_route_aside_failed(path, error);    // never silent: the file, Windows' error, and that it was kept where it is
    return false;
}

static bool SameFamily(const Sidecar &file) {
    unsigned char *rec = Record(Generations());
    if (!rec) return false;
    return file.generations == Generations()
        && file.parentSlot == I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_SLOT)
        && file.parentGender == I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_GENDER);
}

static void Adopt(const Sidecar &file) {
    ClearEntries();
    for (unsigned i = 0; i < file.count; ++i) {
        Entries[i] = file.entries[i];
        const unsigned char twins = (unsigned char)(Entries[i].birth >> kTwinsShift);
        Entries[i].birth &= kBirthTone;
        if (twins && Entries[i].slot >= 0) BabyTwins[Entries[i].slot] = twins;
    }
    EntryCount = file.count;
    NextPerson = 1;
    for (unsigned i = 0; i < EntryCount; ++i)
        if (Entries[i].person >= NextPerson) NextPerson = Entries[i].person + 1;
    Reindex();
}

static int Describes(const Sidecar &file, const char *save) {
    unsigned long long hash = 0;
    unsigned size = 0;
    int h = HashFile(save, &hash, &size);
    if (h == FILE_SHUT) return FILE_SHUT;
    return h == FILE_OK && file.saveHash == hash && file.saveSize == size ? FILE_OK : FILE_FOREIGN;
}

static int Classify(const char *path, const char *save, Sidecar *out) {
    int r = ReadSidecar(path, out);
    return r == FILE_OK ? Describes(*out, save) : r;
}

static void AfterLoad(void *state, int slot) {
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    Suspended = false;
    ClearEntries();
    if (!SidecarPath(state, slot, path, sizeof(path), save, folder)) { Reconcile(true); return; }
    unsigned long long hash = 0;
    unsigned size = 0;
    bool hashed = HashFile(save, &hash, &size) == FILE_OK;
    int r = ReadSidecar(path, &Loaded);
    VF1Skin_Status.lastLoad = 4;
    if (r == FILE_SHUT) {
        Suspended = true;
        VF1Skin_Status.lastLoad = 6;
        Log("slot %u: the skin tones' file could not be opened (in use?); it is left as it is and nobody is toned", (unsigned)slot);
        return;
    }
    if (r == FILE_DAMAGED) {
        bool moved = MoveAside(path);
        VF1Skin_Status.lastLoad = moved ? 5 : 7;
        Log(moved ? "slot %u: an unreadable skin tones' file was moved aside"
                  : "slot %u: an unreadable skin tones' file could not be moved aside (Windows error %u); it is left as "
                    "it is", (unsigned)slot, AsideError);
        if (!moved) { Suspended = true; return; }
    }
    if (r == FILE_OK && hashed && Loaded.saveHash == hash && Loaded.saveSize == size) {
        Adopt(Loaded);
        Reconcile(false);
        VF1Skin_Status.lastLoad = 1;
        return;
    }
    if (hashed && SidecarPath(state, slot + (int)SKIN_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0)
        && ReadSidecar(backup, &BackupFile) == FILE_OK && BackupFile.saveHash == hash && BackupFile.saveSize == size) {
        Adopt(BackupFile);
        Reconcile(false);
        VF1Skin_Status.lastLoad = 2;
        return;
    }
    if (r == FILE_OK && SameFamily(Loaded)) {
        Adopt(Loaded);
        Reconcile(false);
        VF1Skin_Status.lastLoad = 3;
        return;
    }
    Reconcile(true);          // no file for this save: everybody of the family is given a random tone, once
}

static bool __fastcall GameStateLoad(void *state, void *, int slot) {
    bool loaded = NextLoad(state, slot);
    if (loaded && slot >= 1 && slot <= 5) {
        AfterLoad(state, slot);
        Prewarm();
    }
    return loaded;
}

// vf1kids.cpp RotateSidecars, for this folder (a save while the loaded save's file is shut never comes here). The
// backup, routed on its own, may be in the other layout: its folder is made, and a file that still cannot be moved is
// never replaced.
static bool RotateSidecars(const char *path, const char *save, const char *backup, const char *backupSave,
                           const char *backupFolder) {
    int mine = Classify(path, save, &MineFile);
    bool backups = mine == FILE_FOREIGN && Describes(MineFile, backupSave) == FILE_OK;
    if (mine == FILE_SHUT) return false;
    int old = Classify(backup, backupSave, &OldFile);
    bool clear = old == FILE_MISSING;
    if (old == FILE_OK) {
        clear = vf2_long_DeleteFile(backup) != 0;
        if (!clear)
            Log("the older copy's skin tones file \"%s\" could not be removed (Windows error %u)", GetLastError(), 0,
                backup);
    } else if (old == FILE_DAMAGED || old == FILE_FOREIGN) {
        clear = MoveAside(backup);
        if (!clear)
            Log("the older copy's skin tones file \"%s\" could not be moved aside (Windows error %u)", AsideError, 0,
                backup);
    }
    if (mine == FILE_OK) {
        if (clear) {
            EnsureFolders(backupFolder);
            if (!vf2_long_MoveFileEx(path, backup, 0)) {
                Log("a skin tones file could not go with its save's older copy (Windows error %u); it is left as it is",
                    GetLastError());
                return false;
            }
        }
    } else if (backups) {
        if (!vf2_long_DeleteFile(path))
            Log("the skin tones file \"%s\" of the save's older copy could not be removed (Windows error %u)",
                GetLastError(), 0, path);
    } else if (mine == FILE_DAMAGED || mine == FILE_FOREIGN) {
        if (!MoveAside(path)) {
            Log("a skin tones file could not be moved aside (Windows error %u); it is left as it is", AsideError);
            return false;
        }
    }
    return true;
}

// Both layouts can hold the slot's file (save_route.h rule 5), and RotateSidecars reaches only the one routed to
// (`path`). Once it is done, a copy still routed to is the other layout's: written before it, never this save's. It is
// set aside as a foreign one is (never deleted), routed again after each, so no load routes to it later and gives an
// earlier family's tones to a new family (Codex, PR #319; vf1last's NewFamily does the same). The write still goes to
// `path`, the router's answer before the rotation. False when one could not be moved (none may be written then).
static bool SetAsideUnreached(void *state, int slot, const char *path) {
    char other[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap];
    unsigned n = Length(path);
    for (int k = 0; k < 2; ++k) {
        if (!SidecarPath(state, slot, other, sizeof(other), save, folder)) return false;
        unsigned i = 0;
        while (i <= n && other[i] == path[i]) ++i;
        DWORD attributes = 0;
        if (i > n || vf1_route_probe(other, &attributes, 0) == VF1_ROUTE_ABSENT) return true;   // the same place, or none
        if (!MoveAside(other)) {
            Log("a skin tones file in the other folder could not be moved aside (Windows error %u); it is left as it is",
                AsideError);
            return false;
        }
    }
    return true;
}

static bool __fastcall GameStateSave(void *state, void *, int slot) {
    if (slot <= 0) return NextSave(state, slot);       // 0 is the options; every save FILE has its own (N, N + 20)
    if (Suspended) {                                   // the loaded save's file is shut: no file of it is touched
        VF1Skin_Status.lastSave = 4;
        return NextSave(state, slot);
    }
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap], link[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH], backupFolder[kSidecarPathCap];
    bool named = SidecarPath(state, slot, path, sizeof(path), save, folder, link)
        && SidecarPath(state, slot + (int)SKIN_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, backupFolder);
    bool writable = named && RotateSidecars(path, save, backup, backupSave, backupFolder)
        && SetAsideUnreached(state, slot, path);
    bool saved = NextSave(state, slot);
    if (!saved || !named) return saved;
    if (!writable) { VF1Skin_Status.lastSave = 4; return saved; }
    Tidy();
    if (!EntryCount) { VF1Skin_Status.lastSave = 2; return saved; }
    unsigned long long hash = 0;
    unsigned size = 0;
    bool hashed = HashFile(save, &hash, &size) == FILE_OK;
    if (hashed && WriteSidecar(path, folder, link, hash, size)) {
        VF1Skin_Status.lastSave = 1;
        vf1_route_note_at(link, path);       // a link on the way to the save's own folder: written at the older place
    } else {
        VF1Skin_Status.lastSave = 3;         // the save itself was written; only its skin tones' file was not
        if (!hashed)
            Log("slot %u: the save \"%s\" could not be read, so its skin tones' file was not written (Windows error %u)",
                (unsigned)slot, HashError, save);
        else if (WriteError)                 // else a short write, logged where it happened
            Log("slot %u: the skin tones' file \"%s\" could not be written (Windows error %u)", (unsigned)slot,
                WriteError, path);
        else
            Log("slot %u: the skin tones' file \"%s\" could not be written (a short write)", (unsigned)slot, 0, path);
    }
    return saved;
}

// ================================================================ for vf1fun's Change Appearance and for Revive
typedef void (__cdecl *LogsEventFn)(int kind, int who, int a, int b);
enum { LOGS_APPEARANCE = 8 };      // vf1logs.cpp EV_APPEARANCE: "Appearance changed", Old / New skin tone

static unsigned char ShownTone(unsigned char tone) { return tone >= 1 && tone <= SKIN_TONE_COUNT ? tone : TONE_DEFAULT; }

static void SetTone(Entry *e, unsigned char tone, int slot, bool logged) {
    unsigned char before = e->tone;
    unsigned person = e->person;
    for (unsigned k = 0; k < EntryCount; ++k)
        if (Entries[k].person == person) Entries[k].tone = tone;
    if (!logged || ShownTone(before) == ShownTone(tone)) return;
    HMODULE logs = GetModuleHandleW(L"vf1logs.dll");
    LogsEventFn event = logs ? (LogsEventFn)GetProcAddress(logs, "VF1Logs_Event") : 0;
    if (event) event(LOGS_APPEARANCE, slot, ShownTone(before), ShownTone(tone));
}

// A family member's tone: *tone 1..10 or 15 (Default/Base Game), *birth 0 (none), 1..10 or 15. 0 when the feature is not installed or the slot
// holds nobody.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_Get(int slot, int *tone, int *birth) {
    if (!VF1Skin_Status.installed || Suspended) return 0;
    Entry *e = Person(slot);
    if (!e) return 0;
    if (tone) *tone = ShownTone(e->tone);
    if (birth) *birth = e->birth;
    return 1;
}

// Change Appearance: `tone` 1..10, or 15 for Default/Base Game (the game's own skin). Free: a tone change never costs
// anything (the owner, 2026-12-04). An "Appearance changed" record is written
// to the Family History log (vf1logs.dll, when it is there) when the tone shown changes.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_Set(int slot, int tone) {
    if (!VF1Skin_Status.installed || Suspended || !((tone >= 1 && tone <= SKIN_TONE_COUNT) || tone == TONE_DEFAULT)) return 0;
    Entry *e = Person(slot);
    if (!e) return 0;
    SetTone(e, (unsigned char)tone, slot, true);
    return 1;
}

// "Reset to birth tone": the tone they were born with or first given (Default/Base Game too), logged like any change,
// and free. 1 when they have it now; 0 when skin tones are off, the slot holds nobody or no birth tone is kept.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_Reset(int slot) {
    if (!VF1Skin_Status.installed || Suspended) return 0;
    Entry *e = Person(slot);
    if (!e || !IsTone(e->birth)) return 0;
    SetTone(e, e->birth, slot, true);
    return 1;
}

// Change Appearance's preview (vf1fun.dll's picker, as the Virtual Villagers patcher's tints its preview): row `row` of
// the game's picture Images\<file> (the sheet's own name, as skin_masks.h lists it), its cells `cellHeight` high, read
// from that file by the caller into `pixels` (32-bit ARGB, `width` pixels a line, the row's lines only), put in tone
// `tone` (1..10) in place, exactly as the game draws that row in that tone: the same masks (never changed, only read),
// used only with the game's own unchanged picture. 1 toned; 0 not (skin tones off, not a sheet of people, another
// picture, a tone that is the game's own skin): the pixels are then as they were.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_TonePicture(const wchar_t *file, int row, int cellHeight, int tone,
                                                                 unsigned *pixels, int width) {
    if (!VF1Skin_Status.installed || Suspended || !file || !pixels || tone < 1 || tone > SKIN_TONE_COUNT ||
        cellHeight <= 0 || row < 0)
        return 0;
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        const SkinSheetInfo &info = SkinSheetInfos[i];
        const wchar_t *a = file, *b = info.file;
        while (*a && *a == *b) { ++a; ++b; }
        if (*a || *b) continue;
        if (width != info.width || (row + 1) * cellHeight > info.height) return 0;
        const Sheet &s = ReadSheet(i);

        if (s.state != SHEET_READY) return 0;
        const unsigned bytes = (unsigned)width * 4u * (unsigned)cellHeight;
        unsigned char *out = (unsigned char *)VirtualAlloc(0, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!out) return 0;
        static const SdlFormat argb = { 0, 0, 32, 4, { 0, 0 }, 0x00FF0000u, 0x0000FF00u, 0x000000FFu, 0xFF000000u };
        bool ok = ToneCells(i, &argb, width, (const unsigned char *)pixels, width * 4, cellHeight, row, (unsigned)tone,
                            out, width * 4);
        if (ok) Copy(pixels, out, bytes);
        VirtualFree(out, 0, MEM_RELEASE);
        return ok ? 1 : 0;
    }
    return 0;
}

// The same, under the Virtual Villagers patcher's name (its VvfpSkinToneReset), for other helpers that reset someone's
// looks (Change Appearance's "Reset to Original"): GetModuleHandleW(L"vf1skin.dll") + GetProcAddress
// "VF1Skin_ToneReset", int __cdecl (int slot).
extern "C" __declspec(dllexport) int __cdecl VF1Skin_ToneReset(int slot) { return VF1Skin_Reset(slot); }

// The settings this DLL read at start: the Preferred skin tone (0 none, 1..10, 15) and Random inheritance's chance (0
// off .. 100), for the tests.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_Preferred() { return PreferredTone; }
extern "C" __declspec(dllexport) int __cdecl VF1Skin_RandomPercent() { return (int)RandomPercent; }

// For the Family History log's Birth record (vf1logs.dll): the Twins and triplets outcome of the multiple birth the
// baby in `slot` was conceived in this session -- 1 Same tone, 2 Each inherits from the parents, 3 Each random -- or 0
// (a single baby, skin tones off, or conceived before the game was started).
extern "C" __declspec(dllexport) int __cdecl VF1Skin_TwinsOutcome(int slot) {
    if (!VF1Skin_Status.installed || Suspended || slot < 0 || slot >= (int)SKIN_HOUSEHOLD_SLOTS) return 0;
    return BabyTwins[slot];
}

// A tone's name as the menus and the log write it: "Copper", "Default/Base Game" (15 or 0).
extern "C" __declspec(dllexport) const char *__cdecl VF1Skin_ToneName(int tone) {
    return tone >= 1 && tone <= SKIN_TONE_COUNT ? SkinTones[tone].name : SkinTones[0].name;
}

// For Revive a Family Member (vf1revive.dll): the two bytes to keep in its snapshot at a death. Returns the tone (0
// none, 1..10, 15 Default/Base Game) and puts the birth tone in *birth; 0 and 0 when skin tones are off.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_ToneOf(int slot, int *birth) {
    if (birth) *birth = 0;
    if (!VF1Skin_Status.installed || Suspended) return 0;
    Entry *e = Exists(slot) ? SlotPerson(slot) : 0;
    if (!e) return 0;
    if (birth) *birth = e->birth;
    return e->tone;
}

// ... and to give them back to the villager it revived (in `slot`), as they were. Nothing is logged. Returns 1 when
// given; 0 when skin tones are off or the values are not a tone's.
extern "C" __declspec(dllexport) int __cdecl VF1Skin_ToneGive(int slot, int tone, int birth) {
    if (!VF1Skin_Status.installed || Suspended || !Exists(slot)) return 0;
    if (!((tone >= 1 && tone <= SKIN_TONE_COUNT) || tone == TONE_DEFAULT || tone == TONE_NONE)) return 0;
    if (birth < 0 || !(birth <= SKIN_TONE_COUNT || birth == TONE_DEFAULT)) return 0;
    if (tone == TONE_NONE) return 0;                 // they had none: the revived villager is a newcomer
    return Bind(slot, tone, birth ? birth : tone, 0) != 0;
}

// ================================================================ verify, plan and install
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
    for (unsigned i = 0; i < sizeof(SKIN_PINS) / sizeof(SKIN_PINS[0]); ++i) {
        const SkinPin &p = SKIN_PINS[i];
        if (p.va < 0x401000u || p.va + p.len > end) return false;
        const unsigned char *live = (const unsigned char *)p.va;
        for (unsigned k = 0; k < p.len; ++k)
            if (!p.mask[k] && live[k] != p.bytes[k]) return false;
    }
    return true;
}

static void *const EntryHandlers[4] = { (void *)&BlitHook, (void *)&DrawVillagerHook, (void *)&PortraitHook,
                                        (void *)&EventPortraitHook };
static void *const CallHandlers[8] = { (void *)&Carried1Hook, (void *)&Carried2Hook, (void *)&TreeParent1Hook,
                                       (void *)&TreeParent2Hook, (void *)&TreeChildHook, (void *)&ConceptionWrapper,
                                       (void *)&ChangeName1Hook, (void *)&ChangeName2Hook };

struct Write { unsigned va, len; unsigned char bytes[8], original[8]; };
struct Plan { Write writes[12]; unsigned count; unsigned load, save; };

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    unsigned char *t = Trampolines;
    for (unsigned i = 0; i < 4; ++i) {
        const SkinEntryHook &h = SKIN_ENTRY_HOOKS[i];
        Write &w = plan.writes[plan.count++];
        w.va = h.va;
        w.len = h.stolen;
        w.bytes[0] = 0xE9;
        *(int *)(w.bytes + 1) = (int)((unsigned)EntryHandlers[i] - (h.va + 5));
        for (unsigned k = 5; k < h.stolen; ++k) w.bytes[k] = 0x90;
        EntryNext[i] = t;
        Copy(t, (const void *)h.va, h.stolen);      // whole, position-independent instructions (vf1_skin_sites.py)
        t[h.stolen] = 0xE9;
        *(int *)(t + h.stolen + 1) = (int)((h.va + h.stolen) - ((unsigned)t + h.stolen + 5));
        t += 16;
    }
    for (unsigned i = 0; i < 8; ++i) {
        const SkinCallHook &h = SKIN_CALL_HOOKS[i];
        if (*(const unsigned char *)h.site != 0xE8) return false;
        unsigned now = JumpTarget(h.site);
        if (now != h.target && InExe(now)) return false;       // the stock function, or a companion's wrapper of it
        CallNext[i] = (void *)now;
        Write &w = plan.writes[plan.count++];
        w.va = h.site;
        w.len = 5;
        w.bytes[0] = 0xE8;
        *(int *)(w.bytes + 1) = (int)((unsigned)CallHandlers[i] - (h.site + 5));
    }
    unsigned load = *(const unsigned *)SKIN_GS_VTABLE_LOAD, save = *(const unsigned *)SKIN_GS_VTABLE_SAVE;
    if ((load != SKIN_FN_GS_LOAD && InExe(load)) || (save != SKIN_FN_GS_SAVE && InExe(save))) return false;
    plan.load = load;
    plan.save = save;
    return true;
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

static bool WriteSlot(unsigned va, unsigned value) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, 4, PAGE_READWRITE, &old)) return false;
    *(volatile unsigned *)va = value;
    DWORD ignored = 0;
    VirtualProtect((void *)va, 4, old, &ignored);
    return true;
}

static bool Apply(Plan &plan) {
    unsigned done = 0;
    for (; done < plan.count; ++done) {
        Write &w = plan.writes[done];
        Copy(w.original, (const void *)w.va, w.len);
        if (!WriteCode(w.va, w.bytes, w.len)) break;
    }
    NextLoad = (GameStateSlotFn)plan.load;
    NextSave = (GameStateSlotFn)plan.save;
    bool ok = done == plan.count && WriteSlot(SKIN_GS_VTABLE_LOAD, (unsigned)&GameStateLoad);
    if (ok && !WriteSlot(SKIN_GS_VTABLE_SAVE, (unsigned)&GameStateSave)) {
        WriteSlot(SKIN_GS_VTABLE_LOAD, plan.load);
        ok = false;
    }
    if (!ok) {
        for (unsigned j = 0; j < done; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, plan.writes[j].len);
        return false;
    }
    return true;
}

// The random-people hook, once everything else is in. Optional: when the wrapper is not exactly as skin_spawn.h has it,
// Skin Tones works as before (a newcomer is given a tone the first time the DLL sees them).
static bool HookSpawn() {
    const unsigned char *live = (const unsigned char *)SKIN_SPAWN_PEEP;
    for (unsigned k = 0; k < SKIN_SPAWN_PEEP_LEN; ++k)
        if ((k <= SKIN_SPAWN_PEEP_CALL || k > SKIN_SPAWN_PEEP_CALL + 4) && live[k] != SKIN_SPAWN_PEEP_BYTES[k])
            return false;
    const unsigned now = JumpTarget(SKIN_SPAWN_PEEP + SKIN_SPAWN_PEEP_CALL);
    if (now != SKIN_SPAWN_PEEP_FULL && InExe(now)) return false;   // the stock function, or a companion's wrapper of it
    unsigned char *t = Trampolines + 128;                             // after the four entry hooks' 16 bytes each
    Copy(t, live, SKIN_SPAWN_PEEP_STOLEN);
    t[SKIN_SPAWN_PEEP_STOLEN] = 0xE9;
    *(int *)(t + SKIN_SPAWN_PEEP_STOLEN + 1) =
        (int)((SKIN_SPAWN_PEEP + SKIN_SPAWN_PEEP_STOLEN) - ((unsigned)t + SKIN_SPAWN_PEEP_STOLEN + 5));
    FlushInstructionCache(GetCurrentProcess(), t, 16);
    SpawnNext = (SpawnPeepFn)(void *)t;
    unsigned char code[SKIN_SPAWN_PEEP_STOLEN];
    code[0] = 0xE9;
    *(int *)(code + 1) = (int)((unsigned)&SpawnHook - (SKIN_SPAWN_PEEP + 5));
    for (unsigned k = 5; k < SKIN_SPAWN_PEEP_STOLEN; ++k) code[k] = 0x90;
    return WriteCode(SKIN_SPAWN_PEEP, code, SKIN_SPAWN_PEEP_STOLEN);
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"settings.ini");
    return GetPrivateProfileIntW(L"Patches", L"SkinTones", 0, path) == 1;
}

static int PreferredSetting() {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"settings.ini");
    const unsigned tone = GetPrivateProfileIntW(L"SkinTones", L"PreferredTone", 0, path);
    return IsTone((int)tone) ? (int)tone : 0;
}

static unsigned RandomSetting() {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"settings.ini");
    const unsigned percent = GetPrivateProfileIntW(L"SkinTones", L"RandomInheritance", 0, path);
    return percent <= 100 ? percent : 0;
}

// Twins and triplets' three sliders, 0..100 each (a missing or wrong number: the Default Patches value, 100 / 0 / 0).
static void TwinsSettings() {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"settings.ini");
    static const wchar_t *const keys[3] = { L"TwinsSame", L"TwinsInherit", L"TwinsRandom" };
    static const unsigned defaults[3] = { 100, 0, 0 };
    for (int k = 0; k < 3; ++k) {
        const unsigned v = GetPrivateProfileIntW(L"SkinTones", keys[k], (int)defaults[k], path);
        TwinsWeight[k] = v <= 100 ? v : defaults[k];
    }
    VF1Skin_Status.twinsSame = TwinsWeight[0];
    VF1Skin_Status.twinsInherit = TwinsWeight[1];
    VF1Skin_Status.twinsRandom = TwinsWeight[2];
}

extern "C" __declspec(dllexport) int __cdecl VF1Skin_Startup() {
    static bool started = false;
    if (started) return (int)VF1Skin_Status.installed;
    started = true;
    HMODULE self = 0;              // this DLL, from one of its own addresses (whoever loaded it, however)
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            (LPCWSTR)&VF1Skin_Status, &self))
        self = ThisModule;
    DWORD n = GetModuleFileNameW(self, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    while (n && Folder[n - 1] != L'\\') --n;
    if (!n) return 0;
    Folder[n] = 0;
    n = GetModuleFileNameW(0, GameFolder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    while (n && GameFolder[n - 1] != L'\\') --n;
    if (!n) return 0;
    GameFolder[n] = 0;
    bool on = SettingOn();
    VF1Skin_Status.requested = on ? 1u : 0u;
    if (!on) return 0;
    PreferredTone = PreferredSetting();
    VF1Skin_Status.preferred = (unsigned)PreferredTone;
    RandomPercent = RandomSetting();
    VF1Skin_Status.randomPercent = RandomPercent;
    TwinsSettings();
    if (!PinsMatch()) { Log("the executable could not be proved: installing nothing"); return 0; }
    HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
    if (sdl) {
        CreateSurface = (CreateSurfaceFn)GetProcAddress(sdl, "SDL_CreateRGBSurface");
        FreeSurface = (FreeSurfaceFn)GetProcAddress(sdl, "SDL_FreeSurface");
    }
    if (!CreateSurface || !FreeSurface) { Log("SDL2.dll is not as expected: installing nothing"); return 0; }
    DWORD old = 0;
    if (!VirtualProtect(Trampolines, sizeof Trampolines, PAGE_EXECUTE_READWRITE, &old)) return 0;
    static Plan plan;
    if (!PlanHooks(plan)) { Log("a hooked site is not as expected: installing nothing"); return 0; }
    FlushInstructionCache(GetCurrentProcess(), Trampolines, sizeof Trampolines);
    VF1Skin_Status.resolved = 1;
    Seed();
    ClearEntries();
    if (Apply(plan)) {
        VF1Skin_Status.installed = 1;
        Log("Skin Tones installed");
        if (HookSpawn()) VF1Skin_Status.spawnHooked = 1;
        else Log("the random-people site is not as expected: newcomers are given a tone when first seen");
        StartWarm();
    }
    return (int)VF1Skin_Status.installed;
}

BOOL WINAPI DllMain(HINSTANCE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = module;
        DisableThreadLibraryCalls(module);
    }
    return TRUE;
}
