// skin_spawn.h -- the one pin of vf1skin.dll's random-people hook (docs/SKIN_TONES.md, "Random new people").
//
// CVillagerManager::SpawnSpecificPeep(voice, gender, age) 0x48BC60 is the three-argument wrapper every random new person
// of Virtual Families 1 is made by: it pushes nine zeros (no parents, no looks to copy) and calls the twelve-argument
// SpawnSpecificPeep 0x48B2E0, then `ret 0Ch`. Its callers in the vanilla 1.01.00 executable (each an E8 to it, found by
// tests/test_skin_random_people.py) are the Adoption certificate's candidate (CAdoptionScene::GeneratePeepCandidate
// 0x4365A7, Try Again too), the marriage proposal's suitor (CDatingScene::GeneratePeepCandidate 0x43845F, Reject with
// Allow Reroll too), The Little Visitor 1 and 2's adoption (0x418812, 0x4188C2) and the title screen's background
// family (CIntroPage2::Enter 0x44CAE6); vf1fun.dll calls it itself for Adopt Outside Child, the Family page's "Spawn
// outside child in house" and the store's Adoption Services. A baby (CVillager::Impregnate) and vf1fun's Spawn Child
// call the twelve-argument function directly, with the parents: never this one.
//
// The 41 bytes are compared before anything is written, all but the call's displacement (another companion may have
// moved the call: it must reach 0x48B2E0, or a wrapper outside the executable). The first 8 bytes are two whole
// position-independent instructions (mov eax, [esp+0Ch]; mov edx, [esp+8]): they are run from a trampoline and a jump
// to the hook takes their place. The pattern occurs exactly once in the executable.

#pragma once

#define SKIN_SPAWN_PEEP 0x48BC60u
#define SKIN_SPAWN_PEEP_FULL 0x48B2E0u
#define SKIN_SPAWN_PEEP_LEN 41u
#define SKIN_SPAWN_PEEP_STOLEN 8u
#define SKIN_SPAWN_PEEP_CALL 0x21u        // the E8 (0x48BC81); the four bytes after it are not compared

static const unsigned char SKIN_SPAWN_PEEP_BYTES[SKIN_SPAWN_PEEP_LEN] = {
    0x8B, 0x44, 0x24, 0x0C,                         // mov eax, [esp+0Ch]     (age)
    0x8B, 0x54, 0x24, 0x08,                         // mov edx, [esp+8]       (gender)
    0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00, 0x6A, 0x00,
    0x50,                                           // push eax
    0x8B, 0x44, 0x24, 0x2C,                         // mov eax, [esp+2Ch]     (voice)
    0x52,                                           // push edx
    0x50,                                           // push eax
    0xE8, 0x5A, 0xF6, 0xFF, 0xFF,                   // call 0x48B2E0
    0xC2, 0x0C, 0x00,                               // ret 0Ch
};
