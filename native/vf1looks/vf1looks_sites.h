// vf1looks_sites.h -- the Virtual Families 1 (v1.0, no ASLR) addresses and record layout vf1gender.dll (Change Sex and
// Gender Presentation) and vf1origlook.dll (Original Looks) use. The same values as vf1logs_sites.h / vf1kids_sites.h
// (generated from the vanilla Virtual Families.exe); tests/test_looks.py checks every pin against that executable.
#pragma once

#define LOOKS_GAME_STATE_INSTANCE 0x50025Cu      // theGameState * (vf1logs LOGS_GAME_STATE_INSTANCE)
#define LOOKS_GAME_STATE_SLOT 0x1B188u           // the save slot now playing, 1..5
#define LOOKS_LDW_PATH_VSLOT 0xCu                // theGameState vtable: MakeGameStatePath(slot)
#define LOOKS_FAMILY_TREE 0x5AB908u              // CFamilyTree: +0 generations
#define LOOKS_FAMILY_RECORD_BASE 0x6C4u          // record g = tree + g * size - base
#define LOOKS_FAMILY_RECORD_SIZE 0x6C8u
#define LOOKS_TREE_GENERATIONS 0x1Eu
#define LOOKS_TREE_CHILDREN 0x6u
#define LOOKS_RECORD_PARENT1 0x4u
#define LOOKS_RECORD_PARENT2 0xDCu
#define LOOKS_RECORD_CHILD_COUNT 0x1B4u
#define LOOKS_RECORD_CHILDREN 0x1B8u
#define LOOKS_PEEP_RECORD_SIZE 0xD8u             // SPeepRecord: name +0, valid +1A, sex +1C, head +20, body +24, slot +28
#define LOOKS_PEEP_VALID 0x1Au
#define LOOKS_PEEP_GENDER 0x1Cu
#define LOOKS_PEEP_HEAD 0x20u
#define LOOKS_PEEP_BODY 0x24u
#define LOOKS_PEEP_SLOT 0x28u
#define LOOKS_VILLAGER_MANAGER 0x5B8898u         // CVillagerManager
#define LOOKS_VILLAGER_ARRAY_OFFSET 0x14640u     // villager i = manager + 14640h + i * 145FCh (GetVillager 0x489900)
#define LOOKS_VILLAGER_STRIDE 0x145FCu
#define LOOKS_HOUSEHOLD_SLOTS 0x1Eu
#define LOOKS_VILLAGER_GENDER 0x2A38u            // 0 male, 1 female (CVillager::Init 0x4850BD)
#define LOOKS_VILLAGER_NAME 0x2A44u
#define LOOKS_VILLAGER_NAME_LEN 0x19u
#define LOOKS_VILLAGER_HEAD 0x2A60u
#define LOOKS_VILLAGER_BODY 0x2A64u
#define LOOKS_VILLAGER_HEALTH 0x2AE0u
#define LOOKS_VILLAGER_PREGNANT 0x2AF8u          // the state's +24h: age at conception, 0 = not pregnant
#define LOOKS_VILLAGER_PRESENT 0x13574u

// The three draws that read the sex: each pin is the routine's `xor r,r / xor r,r / cmp [rec+2A38h], zero / ...`
// with the setne that takes the compare's flags right after it. The splice is the 6-byte compare at +4.
struct LooksPin { const char *name; unsigned va; unsigned len; const unsigned char *bytes; unsigned splice_offset;
                  unsigned splice_len; };
// DrawVillager 0x48B4D0: xor edx,edx / xor ecx,ecx / cmp [esi+2A38h],ecx / mov [esp+48h],ebp / setne dl
static const unsigned char kLooksPinDv[] = { 0x33, 0xD2, 0x33, 0xC9, 0x39, 0x8E, 0x38, 0x2A, 0x00, 0x00, 0x89, 0x6C,
                                             0x24, 0x48, 0x0F, 0x95 };
// The portrait 0x486B60 (Details, Adoption, proposal): xor edi,edi / xor ecx,ecx / cmp [ebx+2A38h],edi / push ebp /
// mov ebp,[ebx+2A64h] / setne cl
static const unsigned char kLooksPinPortrait[] = { 0x33, 0xFF, 0x33, 0xC9, 0x39, 0xBB, 0x38, 0x2A, 0x00, 0x00, 0x55,
                                                   0x8B, 0xAB, 0x64, 0x2A, 0x00 };
// The Random Event picture 0x486D20: xor ebp,ebp / xor eax,eax / cmp [esi+2A38h],ebp / mov [esp+24h],edx / setne al
static const unsigned char kLooksPinEvent[] = { 0x33, 0xED, 0x33, 0xC0, 0x39, 0xAE, 0x38, 0x2A, 0x00, 0x00, 0x89, 0x54,
                                                0x24, 0x24, 0x0F, 0x95 };
enum { LOOKS_PIN_DV_SEX, LOOKS_PIN_PORTRAIT_SEX, LOOKS_PIN_EVENT_SEX, LOOKS_PIN_COUNT };

// A rename on the Details screen: theVillagerScene's two calls of CFamilyTree::ChangeName (0x481C20; thiscall, the
// villager and the typed text), the calls Skin Tones (vf1skin_sites.h change_name_1 / _2) retargets too. Each run is
// `lea r,[esp+8] / push r / push edi / mov ecx, 5AB908h / call ChangeName`; its call's displacement is not checked
// (another companion may have retargeted it), the call's target is (the stock function, or a handler outside the
// executable).
#define LOOKS_FN_CHANGE_NAME 0x481C20u
struct LooksCall { unsigned va; unsigned len; const unsigned char *bytes; unsigned call_offset; };
static const unsigned char kLooksPinRename1[] = { 0x8D, 0x44, 0x24, 0x08, 0x50, 0x57, 0xB9, 0x08, 0xB9, 0x5A, 0x00,
                                                  0xE8 };
static const unsigned char kLooksPinRename2[] = { 0x8D, 0x54, 0x24, 0x08, 0x52, 0x57, 0xB9, 0x08, 0xB9, 0x5A, 0x00,
                                                  0xE8 };
static const LooksCall kLooksRenameCalls[2] = {
    { 0x44BCEDu, 12u, kLooksPinRename1, 11u },        // the call at 0x44BCF8
    { 0x44BDEAu, 12u, kLooksPinRename2, 11u },        // the call at 0x44BDF5
};
static const LooksPin kLooksPins[LOOKS_PIN_COUNT] = {
    { "dv_sex", 0x48B58Bu, 16u, kLooksPinDv, 4u, 6u },
    { "portrait_sex", 0x486BD3u, 16u, kLooksPinPortrait, 4u, 6u },
    { "event_sex", 0x486DE0u, 16u, kLooksPinEvent, 4u, 6u },
};
