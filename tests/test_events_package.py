"""The events package in vf1fun.dll: Pick an Event (setting PickAnEvent).

* always: the source's addresses agree with the Family History DLL's proven sites (the event list 0x502090, the two
  fire functions), Pick an Event fires through the game's own FireEvent / FireEmailEvent with every other
  entry of the event list emptied for that one call and put back on every path;
* with the vanilla executable (VF1_VANILLA_EXE / VF1_VANILLA_DIR): for all 71 events GetTitle is
  `mov eax, id; ret` and the e-mail flag `mov al, 0/1; ret` (so the list reads no state and rolls no rand()).
The Event and collectible frequency slider belongs to the difficulty-sliders framework, not this package.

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
    body = code_only(EVENTS.split("static void FirePickedEvent(void *scene, int index) {", 1)[1].split("\n}\n", 1)[0])
    empty = body.index("if (i != index) IslandEventList[i] = 0;")
    fire = body.index("(email ? FireEmailEvent : FireEvent)(IslandEventsGet(), scene)")
    restore = body.index("IslandEventList[i] = kept[i];")
    assert empty < fire < restore
    assert "return" not in body[empty:restore]                    # no path leaves the list emptied
    assert body.index("MoneyAdjust(Money, (float)-cost, false);") < empty
    refund = body.index("MoneyAdjust(Money, (float)cost, false);")
    assert refund > restore and "if (!fired)" in body[restore:refund]
    assert "LogFamilyEvent(LOGS_PICK_EVENT, -1, cost);" in body
    # nothing forces an event past its own CanFire: the chooser still asks it (no vtable write, no override)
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
