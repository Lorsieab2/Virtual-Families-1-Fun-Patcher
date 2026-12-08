// vf1headlook_sites.h -- the three Virtual Families 1 (v1.0, no ASLR) head draws vf1headlook.dll (Head Look) splices.
// tests/test_details_upgrades.py checks every pin against the vanilla Virtual Families.exe.
//
// Each draw picks the young or the old head with the same compare of the age (CVillager +2A34h, 20 age units a year)
// against 384h (900 units: 45 years), whose flags the next instruction but one reads (setl / jl):
//   DrawVillager 0x48B4D0   cmp [esi+2A34h], 384h / mov [esp+24h], edi / setl dl     (head image +0Ch when old)
//   the portrait 0x486B60   cmp [ebx+2A34h], 384h / pop ebp / jl                     (Details, Adoption, proposal)
//   the Random Event picture 0x486D20   cmp [esi+2A34h], 384h / mov [esp+10h], ebp / setl cl
// These are the only reads of 384h against the age in the executable. The splice is the 10-byte compare.
#pragma once

#define HEADLOOK_AGE 0x2A34u
#define HEADLOOK_OLD_UNITS 0x384                 // 900 age units: 45 years, the game's own old head

struct HeadLookPin { const char *name; unsigned va; unsigned len; const unsigned char *bytes; unsigned splice_len; };
static const unsigned char kHeadPinDv[] = { 0x81, 0xBE, 0x34, 0x2A, 0x00, 0x00, 0x84, 0x03, 0x00, 0x00, 0x89, 0x7C,
                                            0x24, 0x24, 0x0F, 0x9C };
static const unsigned char kHeadPinPortrait[] = { 0x81, 0xBB, 0x34, 0x2A, 0x00, 0x00, 0x84, 0x03, 0x00, 0x00, 0x5D,
                                                  0x7C, 0x10 };
static const unsigned char kHeadPinEvent[] = { 0x81, 0xBE, 0x34, 0x2A, 0x00, 0x00, 0x84, 0x03, 0x00, 0x00, 0x89, 0x6C,
                                               0x24, 0x10, 0x0F, 0x9C };
enum { HEAD_PIN_DV, HEAD_PIN_PORTRAIT, HEAD_PIN_EVENT, HEAD_PIN_COUNT };
static const HeadLookPin kHeadPins[HEAD_PIN_COUNT] = {
    { "dv_age", 0x48B5AEu, 16u, kHeadPinDv, 10u },
    { "portrait_age", 0x486CD2u, 13u, kHeadPinPortrait, 10u },
    { "event_age", 0x486DF3u, 16u, kHeadPinEvent, 10u },
};
