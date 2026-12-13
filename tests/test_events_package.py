"""The events package in vf1fun.dll: Pick an Event (setting PickAnEvent).

* always: the source's addresses agree with the Family History DLL's proven sites (the event list 0x502090, the two
  fire functions), Pick an Event fires through the game's own FireEvent / FireEmailEvent with every other
  entry of the event list emptied for that one call and put back on every path;
* with the vanilla executable (VF1_VANILLA_EXE / VF1_VANILLA_DIR): for all 71 events GetTitle is
  `mov eax, id; ret` and the e-mail flag `mov al, 0/1; ret` (so the list reads no state and rolls no rand()).
The Event Frequency and Collectible Frequency sliders belong to the difficulty-sliders framework, not this package.

Not here (needs the running game, see the PR): the picked event's dialog in the game.
"""
from __future__ import annotations

import csv
import json
import os
import re
import struct
from pathlib import Path

import pytest

from conftest import ROOT

FUN = ROOT / "native" / "vf1fun"
EVENTS = (FUN / "events.inc").read_text(encoding="utf-8")
MAIN = (FUN / "vf1fun.cpp").read_text(encoding="utf-8")
LOGS_SITES = (ROOT / "native" / "vf1logs" / "vf1logs_sites.h").read_text(encoding="utf-8")
REGISTRY = ROOT / "docs" / "game-mechanics" / "events_registry.tsv"


def code_only(text: str) -> str:
    return re.sub(r"//[^\n]*", "", text)


# ===================================================================== always
def test_the_addresses_are_the_family_history_dlls_proven_sites():
    assert "#define LOGS_ISLAND_EVENTS 0x502090u" in LOGS_SITES
    assert '{ "ie_fire_popup", 0x41B360u' in LOGS_SITES and '{ "ie_fire_email", 0x41B3A0u' in LOGS_SITES
    assert "IslandEventList = (void **)0x502090;" in EVENTS
    assert "FireEmailEvent = (FireEventFn)0x41B3A0;" in EVENTS
    assert "FireEvent = (FireEventFn)0x41B360;" in MAIN
    # the chooser scans events 1..71 (mov esi, 1 ... cmp esi, 0x48) and skips an empty entry (test ecx, ecx; je)
    assert "0xBE, 0x01, 0x00, 0x00, 0x00, 0x8B, 0x0C, 0xB5, 0x90, 0x20, 0x50, 0x00, 0x85, 0xC9, 0x74" in LOGS_SITES
    assert "0x83, 0xFE, 0x48, 0x7C" in LOGS_SITES
    assert "kIslandEventCount = 71;" in EVENTS


def test_the_picked_event_fires_through_the_games_own_path_and_the_list_is_always_put_back():
    only = code_only(EVENTS.split("static bool FireOnlyEvent(void *scene, int index, bool force) {", 1)[1]
                     .split("\n}\n", 1)[0])
    empty = only.index("if (i != index) IslandEventList[i] = 0;")
    swap = only.index("*(void ***)event = gForcedVtable;")
    fire = only.index("(email ? FireEmailEvent : FireEvent)(IslandEventsGet(), scene)")
    back = only.index("*(void ***)event = vtable;")
    restore = only.index("IslandEventList[i] = kept[i];")
    assert empty < swap < fire < back < restore
    assert "return" not in only[empty:restore]                    # no path leaves the list emptied or the vtable swapped
    body = code_only(EVENTS.split("static void FirePickedEvent(void *scene, int index) {", 1)[1].split("\n}\n", 1)[0])
    charge = body.index("MoneyAdjust(Money, (float)-cost, false);")
    fired = body.index("if (!FireOnlyEvent(scene, index, over)) {")
    assert charge < fired
    refund = body.rindex("MoneyAdjust(Money, (float)cost, false);")   # the popup's (an e-mail waits: event_mail.inc)
    assert refund > fired
    # a picked e-mail is not fired here: it waits on the computer, the money back only if it cannot be put there
    mail = body.index("if (EventIsEmail(IslandEventList[index])) {")
    assert mail < fired and "EvMailQueue(EV_MAIL_GAME | (over ? EV_MAIL_OVERRIDE : 0), index, cost)" in body[mail:fired]
    # the Pick record after the event names no price: it is on the Purchase made record (VV's layout; vf1logs.dll
    # writes no Cost line for -1)
    assert "LogFamilyEvent(LOGS_PICK_EVENT, -1, -1);" in body and "LogFamilyEvent(LOGS_PICK_EVENT, -1, cost);" not in body
    # the override only answers CanFire through a copy of the vtable, in the patcher's memory: the executable's code
    # and its own vtables are never written
    assert "VirtualProtect" not in EVENTS and "WriteCode" not in EVENTS


def test_the_store_fires_the_pick_after_its_windows_close():
    handler = code_only(MAIN.split("static bool __fastcall StoreHandleMessage(", 1)[1].split("\n}\n", 1)[0])
    assert handler.index("gPickPending = 0;") < handler.index("ShowUpgrades();") < handler.index(
        "FirePickedEvent(scene, picked);")
    assert 'EnableWindow(GetDlgItem(dlg, ID_UP_PICK), SettingOn(L"PickAnEvent", true));' in MAIN
    assert "LOGS_PICK_EVENT = 9" in MAIN
    logs = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    assert "EV_PICK_EVENT = 9" in logs and 'Write(slot, "Pick an Event", Body);' in logs


def test_the_price_is_roll_the_dices_and_free_with_free_cheats():
    assert "PickAnEventPrice = 2000;" in EVENTS and "RollTheDicePrice = 2000;" in MAIN
    assert "return gFreeCheats ? 0 : SliderPrice(PickAnEventPrice);" in EVENTS
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "PickAnEvent")
    assert row["default"] is True and row["category"] == "optional" and "$2,000" in row["description"]


# ===================================================================== the vanilla executable
def _exe_or_skip() -> bytes:
    exe = os.environ.get("VF1_VANILLA_EXE")
    if not exe and os.environ.get("VF1_VANILLA_DIR"):
        exe = str(Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe")
    if not exe or not Path(exe).is_file():
        pytest.skip("set VF1_VANILLA_EXE (or VF1_VANILLA_DIR) to a copy of the vanilla executable")
    return Path(exe).read_bytes()


def _reader(data: bytes):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    count = struct.unpack_from("<H", data, pe + 6)[0]
    opt = struct.unpack_from("<H", data, pe + 20)[0]
    sections = []
    for i in range(count):
        o = pe + 24 + opt + i * 40
        vsize, va, rsize, rptr = struct.unpack_from("<IIII", data, o + 8)
        sections.append((va + 0x400000, max(vsize, rsize), rptr))

    def at(address: int, n: int) -> bytes:
        for va, size, rptr in sections:
            if va <= address < va + size:
                return data[rptr + address - va: rptr + address - va + n]
        raise ValueError(hex(address))
    return at


def test_every_events_title_and_email_flag_are_plain_returns():
    at = _reader(_exe_or_skip())
    rows = list(csv.reader(REGISTRY.open(encoding="utf-8"), delimiter="\t"))
    assert len(rows) == 71 and len({row[1] for row in rows}) == 71
    for row in rows:
        vtable = int(row[1], 16)
        title = at(struct.unpack("<I", at(vtable + 8, 4))[0], 6)
        email = at(struct.unpack("<I", at(vtable + 0x14, 4))[0], 3)
        assert title[0] == 0xB8 and title[5] == 0xC3, row[0]          # mov eax, string id; ret
        assert email in (bytes.fromhex("b001c3"), bytes.fromhex("32c0c3")), row[0]


# ===================================================================== Every Random Event Can Happen
EVERY = code_only(EVENTS.split("Every Random Event Can Happen (EveryEventCanHappen)", 1)[1])


def test_every_event_can_happen_is_off_by_default_and_changes_only_event_4():
    # the owner, 2026-12-03: the spam e-mail "Funny" (#4) comes like 12 to 15 while the setting is on
    assert 'gEveryEventOn = SettingOn(L"EveryEventCanHappen", false);' in EVERY
    assert "SpamFunnyIndex = 4, SpamFunnySlots = 17;" in EVERY and "SpamFunnyVtable = 0x4B4714u;" in EVERY
    assert "gSpamFunnyVtable[EventCanFireSlot] = (void *)0x417C30u;" in EVERY
    assert "gSpamFunnyVtable[EventEmailSlot] = (void *)0x417FE0u;" in EVERY
    assert "*(void ***)event = gSpamFunnyVtable;" in EVERY             # the event's own copy, never the exe's vtable
    assert "VirtualProtect" not in EVERY and "WriteCode" not in EVERY
    startup = MAIN.split("void __cdecl VF1Fun_Startup()", 1)[1].split("\n}", 1)[0]
    tick = MAIN.split("void __cdecl VF1Fun_Tick()", 1)[1].split("\n}", 1)[0]
    assert startup.index("ReadEveryEventCanHappen();") < startup.index("ApplyEveryEventCanHappen();")
    assert "ApplyEveryEventCanHappen();" in tick
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "EveryEventCanHappen")
    assert row["label"] == "Every Random Event Can Happen" and row["default"] is False
    assert row["category"] == "optional"                                # Select All Patches and Owner's Defaults tick it
    import vf1_patcher_gui as gui
    assert "EveryEventCanHappen" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_event_4_is_the_only_switched_off_event_and_its_new_slots_are_the_spam_e_mails():
    at = _reader(_exe_or_skip())
    rows = list(csv.reader(REGISTRY.open(encoding="utf-8"), delimiter="\t"))
    slot = lambda vtable, k: struct.unpack("<I", at(vtable + 4 * k, 4))[0]
    off = [int(row[0]) for row in rows if slot(int(row[1], 16), 1) == 0x417380]
    assert off == [4], "the only CanFire that is the shared return false"
    funny = 0x4B4714
    assert slot(funny, 1) == slot(funny, 5) == 0x417380 and at(0x417380, 3) == bytes.fromhex("32c0c3")
    assert not 0x401000 <= slot(funny, 17) < 0x4B0000, "17 slots: the next word is the next class's RTTI"
    for spam in (12, 13, 14, 15):                                        # the spam e-mails' CanFire and e-mail flag
        vtable = int(rows[spam - 1][1], 16)
        assert (slot(vtable, 1), slot(vtable, 5)) == (0x417C30, 0x417FE0), spam
    assert at(0x417C30, 16) == bytes.fromhex("e82bba000080b8cc010000010f95c0c3")   # GameState()->+0x1CC != 1
    assert at(0x417FE0, 3) == bytes.fromhex("b001c3")
    assert (slot(funny, 2), slot(funny, 3)) == (0x417650, 0x417660)       # its own title 0x515 and text 0x514
