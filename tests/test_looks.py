"""Change Sex and Gender Presentation (vf1gender.dll) and Original Looks (vf1origlook.dll). Nothing here starts the
game; there is no live test.

* always: the manifest rows, vf1fun's loader and Villager Cheats' Looks area, the build scripts, the strings, the
  guides, the companions' VvfpFamilyMemberSexChanged exports, and Copy / Move / Delete Player Slot and Back Up Saves
  carrying the files;
* with the vanilla game (VF1_VANILLA_DIR): every pin in native/vf1looks/vf1looks_sites.h is the vanilla exe's bytes,
  each splice the stock `cmp [reg+2A38h], zero-reg` before its setne;
* with Visual Studio: each DLL's own source built into a harness (/W4 /WX) over a fake family in memory and a
  temporary save folder: the file format, the identity rules (death, Revive, Next Generation's copy, two of a name),
  the game's own changes folded and the patcher's not, another family's file renamed aside, Change sex (the field,
  the current generation's peeps, the birth sex, the Sex Changes line, a pregnancy kept), Gender presentation's drawn
  sex through the three stubs, and Reset to original.
"""
from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tests"))

from test_family_history import VCVARS, need_toolchain, vanilla_exe  # noqa: E402

NATIVE = ROOT / "native"
SITES = NATIVE / "vf1looks" / "vf1looks_sites.h"


# ===================================================================== the sites
def _pins() -> list[tuple[str, int, bytes, int, int]]:
    text = SITES.read_text(encoding="utf-8")
    arrays = {m.group(1): bytes(int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", m.group(2)))
              for m in re.finditer(r"static const unsigned char (\w+)\[\] = \{([^}]*)\};", text)}
    out = []
    for m in re.finditer(r'\{ "(\w+)", 0x([0-9A-F]+)u, (\d+)u, (\w+), (\d+)u, (\d+)u \}', text):
        name, va, n, arr, off, length = m.groups()
        assert len(arrays[arr]) == int(n)
        out.append((name, int(va, 16), arrays[arr], int(off), int(length)))
    return out


def _file_offset(exe: bytes, va: int) -> int:
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    sections = struct.unpack_from("<H", exe, pe + 6)[0]
    opt = struct.unpack_from("<H", exe, pe + 20)[0]
    base = struct.unpack_from("<I", exe, pe + 24 + 28)[0]
    table = pe + 24 + opt
    for k in range(sections):
        vsize, vaddr, rsize, raw = struct.unpack_from("<IIII", exe, table + k * 40 + 8)
        if vaddr <= va - base < vaddr + max(vsize, rsize):
            return va - base - vaddr + raw
    raise AssertionError(hex(va))


def test_the_three_splices_are_the_stock_sex_compares():
    pins = _pins()
    assert [p[0] for p in pins] == ["dv_sex", "portrait_sex", "event_sex"]
    for name, va, data, off, length in pins:
        assert length == 6 and data[off] == 0x39                                            # cmp [reg+disp32], reg and data[off + 2:off + 6] == b"\x38\x2A\x00\x00"           # ... +2A38h, the sex
    # the villager register (ModRM base) and the zero register (ModRM reg) the stubs rely on
    regs = {p[0]: (p[2][p[3] + 1] & 7, (p[2][p[3] + 1] >> 3) & 7) for p in pins}
    assert regs == {"dv_sex": (6, 1), "portrait_sex": (3, 7), "event_sex": (6, 5)}        # esi/ecx, ebx/edi, esi/ebp
    src = (NATIVE / "vf1gender" / "vf1gender.cpp").read_text(encoding="utf-8")
    for start, end, push in (("void StubDrawVillager()", "void StubDetail()", "push esi"),
                             ("void StubDetail()", "void StubEvent()", "push ebx"),
                             ("void StubEvent()", "static bool InstallSplices()", "push esi")):
        assert push in src[src.index(start):src.index(end)]
    assert src.count("cmp gDrawn, 0") == 3


def test_every_pin_is_the_vanilla_exes():
    exe = vanilla_exe().read_bytes()
    for name, va, data, off, length in _pins():
        at = _file_offset(exe, va)
        assert exe[at:at + len(data)] == data, name
    # the setne (0F 95) that reads each compare's flags: inside the DV and event pins, a little later in the portrait
    assert exe[_file_offset(exe, 0x486BD7) + 6:][:40].find(b"\x0F\x95") > 0
    # the two rename calls: each run as pinned, its call to CFamilyTree::ChangeName
    text = SITES.read_text(encoding="utf-8")
    arrays = {m.group(1): bytes(int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", m.group(2)))
              for m in re.finditer(r"static const unsigned char (\w+)\[\] = \{([^}]*)\};", text)}
    calls = re.findall(r"\{ 0x([0-9A-F]+)u, (\d+)u, (kLooksPinRename\d), (\d+)u \}", text)
    assert len(calls) == 2 and "#define LOOKS_FN_CHANGE_NAME 0x481C20u" in text
    for va, n, arr, off in calls:
        va, n, off = int(va, 16), int(n), int(off)
        at = _file_offset(exe, va)
        assert exe[at:at + n] == arrays[arr] and len(arrays[arr]) == n, arr
        site = va + off
        assert exe[at + off] == 0xE8
        assert (site + 5 + struct.unpack_from("<i", exe, at + off + 1)[0]) & 0xFFFFFFFF == 0x481C20


# ===================================================================== the patcher side
def _manifest() -> dict:
    return {s["id"]: s for s in json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))["settings"]}


def test_the_rows():
    rows = _manifest()
    gender, orig = rows["ChangeSexAndGender"], rows["OriginalLooks"]
    assert gender["label"] == "Change Sex and Gender Presentation" and gender["default"] is False
    assert orig["label"] == "Original Looks" and orig["default"] is True
    assert gender["files"] == [{"source": "vf1gender.dll", "target": "Virtual Families 1 Patcher Files/vf1gender.dll"}]
    assert orig["files"] == [{"source": "vf1origlook.dll", "target": "Virtual Families 1 Patcher Files/vf1origlook.dll"}]
    for row in (gender, orig):
        assert row["category"] == "main" and "Free." in row["description"]
    # Off in Select All Patches, on in Owner's Defaults, as the Virtual Villagers Fun Patcher's row (the owner,
    # 2026-12-08: "use the same defaults as vv")
    assert "Off by default and in Select All Patches; Owner's Defaults ticks it" in gender["description"]
    import vf1_patcher as vp
    assert "ChangeSexAndGender" in vp.SELECT_ALL_OFF_SETTING_IDS
    import vf1_patcher_gui as gui
    assert not {"ChangeSexAndGender", "OriginalLooks"} & gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_vf1fun_loads_them_and_villager_cheats_asks():
    fun = (NATIVE / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    assert '#include "looks_page.inc"' in fun
    assert 'SettingOn(L"OriginalLooks", true)' in fun and 'SettingOn(L"ChangeSexAndGender", false)' in fun
    assert 'LoadLooksCompanion(L"vf1origlook.dll", "VF1OrigLook_Startup")' in fun
    assert 'LoadLooksCompanion(L"vf1gender.dll", "VF1Gender_Startup")' in fun
    assert "LooksTemplate(t, 268);" in fun and "if (LooksCommand(dlg, id))" in fun
    # every patcher writer of a head or body tells Original Looks first
    assert fun.count("LooksPatcherChange(i);") == 1
    assert "LooksPatcherChange(who);" in (NATIVE / "vf1fun" / "appearance_page.inc").read_text(encoding="utf-8")
    inc = (NATIVE / "vf1fun" / "looks_page.inc").read_text(encoding="utf-8")
    assert inc.count("MB_DEFBUTTON2") == 1 and "LooksAsk(dlg, text, TR(L\"Change sex\"))" in inc
    assert "LooksAsk(dlg, text, TR(L\"Reset to original\"))" in inc
    assert "$" not in inc                                          # free: no price anywhere
    for bat, src in (("build_gender.bat", "vf1gender\\vf1gender.cpp"), ("build_origlook.bat", "vf1origlook\\vf1origlook.cpp")):
        text = (NATIVE / bat).read_text(encoding="utf-8")
        assert src in text and "/W4 /WX" in text


def test_the_companions_follow_a_sex_change():
    for dll in ("vf1kids", "vf1revive", "vf1origlook"):
        src = (NATIVE / dll / f"{dll}.cpp").read_text(encoding="utf-8")
        assert "VvfpFamilyMemberSexChanged(int game, int slot" in src and "game != 1" in src, dll
    logs = (NATIVE / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    assert "VF1Logs_AppearanceChanged(int who" in logs and 'Write(slot, "Appearance changed", Body);' in logs
    gender = (NATIVE / "vf1gender" / "vf1gender.cpp").read_text(encoding="utf-8")
    for dll in ("vf1kids.dll", "vf1revive.dll", "vf1last.dll", "vf1skin.dll", "vf1origlook.dll", "vf1logs.dll"):
        assert f'L"{dll}"' in gender
    assert '"VF1Skin_ToneOf"' in gender and '"VF1Skin_ToneGive"' in gender
    orig = (NATIVE / "vf1origlook" / "vf1origlook.cpp").read_text(encoding="utf-8")
    assert '"VF1Skin_ToneReset"' in orig and '"VF1Skin_Reset"' in orig


WORDS = [
    "Change sex...", "Gender presentation: use the other sex's look", "Reset to original", "Sex:", "Change sex",
    "Gender presentation", "Looks of the person picked above", "Change %.40ls's sex to %ls?",
    "This changes the sex the game keeps for %.40ls. The game then draws %.40ls with the %ls hairstyles and outfits "
    "(the same head and body numbers).",
    "%.40ls is pregnant. %.40ls stays pregnant, and the baby is born as before.",
    "Babies follow the game's own rule, which reads the sex it keeps: the game gives a couple a baby only when one of "
    "them is female and the other male. Nothing else changes with the sex.",
    "It is done at once. Press Change sex again to change it back.",
    "These stay as they are: the name, the head and body numbers, the skills, the career, the marriage and every "
    "parent record. Children keep %.40ls as the parent recorded at their birth.",
    "The patcher's own records follow %.40ls: the Family Tree, the logs, the skin tone and the original look.",
    "Reset %.40ls to their original look?",
    "Head %d, body %d -- the look %.40ls had when the patcher first saw them. Gender presentation is turned off.",
    "Head %d, body %d, and sex %ls -- the look %.40ls had when the patcher first saw them. Gender presentation is "
    "turned off, and the skin tone goes back to the birth tone.",
    "No original look is kept for them yet.",
    "The look could not be kept: the patcher's file for this save could not be written. Nothing was changed.",
]


def test_every_word_is_translatable():
    data = json.loads((ROOT / "data" / "vf1_patch_strings.json").read_text(encoding="utf-8"))
    text = json.dumps(data, ensure_ascii=False)
    for w in WORDS:
        assert json.dumps(w, ensure_ascii=False)[1:-1] in text, w


def test_the_guides_name_both():
    guide = (ROOT / "patcher" / "how_to_use.json").read_text(encoding="utf-8")
    assert '"ids": ["ChangeSexAndGender"]' in guide and '"ids": ["OriginalLooks"]' in guide
    howto = (ROOT / "release" / "How to Use.txt").read_text(encoding="utf-8")
    assert "Change Sex and Gender Presentation (off by default" in howto and "Original Looks (on by default)" in howto
    log = (ROOT / "release" / "Transparency Log.txt").read_text(encoding="utf-8")
    assert "Original Looks - Save <N>.dat" in log and "Sex Changes" in log
    import vf1_game_mechanics as gm
    assert gm.PATCH_SETTINGS["ChangeSexAndGender"] == ("Change Sex and Gender Presentation", False)
    assert gm.PATCH_SETTINGS["OriginalLooks"] == ("Original Looks", True)


# ===================================================================== the slot tools carry the files
LOOK_FILES = [
    "Virtual Families 1 Patcher/Save 2/Data/Original Looks/Original Looks - Save 2.dat",
    "Virtual Families 1 Patcher/Save 2/Data/Gender Presentation/Gender Presentation - Save 2.dat",
    "Virtual Families 1 Patcher/Save 2/Data/Sex Changes/Sex Changes - Save 2.txt",
]


def _folder(tmp_path: Path) -> Path:
    for rel in LOOK_FILES:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x\r\n")
    return tmp_path


def test_copy_and_move_carry_the_files(tmp_path):
    import vf1_copy_slot as cs
    import vf1_move_slot as ms
    folder = _folder(tmp_path)
    listed = {p.as_posix() for p in cs.slot_files(folder, 2)}
    assert set(LOOK_FILES) <= listed
    assert {p.as_posix() for p in ms.slot_everything(folder, 2)} >= set(LOOK_FILES)
    for rel in LOOK_FILES:
        assert ms.moved_relative(Path(rel), 2, 4).as_posix() == rel.replace("Save 2", "Save 4")
        assert cs._slot_name(Path(rel).name, 2, 4) == Path(rel).name.replace("Save 2", "Save 4")


def test_delete_and_back_up_carry_the_files(tmp_path):
    import vf1_delete_slot as ds
    import vf1_save_backup as sb
    folder = _folder(tmp_path)
    plan = ds.plan_delete(folder, 2)
    assert {Path(p).resolve() for p in plan.files} >= {(folder / rel).resolve() for rel in LOOK_FILES}
    backed = {p.as_posix() for p in sb.files_to_back_up(folder)}
    assert set(LOOK_FILES) <= backed or {str(folder / r).replace("\\", "/") for r in LOOK_FILES} <= backed
    for rel in LOOK_FILES:
        assert sb.file_slot(Path(rel)) == 2


# ===================================================================== the DLLs' own code over a fake family
FAKE = r'''
#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "@SOURCE@"

static char gFolder[MAX_PATH];
static const char *__fastcall FakePath(void *, void *, int slot) {
    static char path[MAX_PATH];
    sprintf(path, "%sVirtual Families%d.ldw", gFolder, slot);
    return path;
}
static void *gVtable[8];
static unsigned char *gState;
static unsigned char *gStateCell;

static void SetName(unsigned char *field, const char *name) { memset(field, 0, 25); memcpy(field, name, strlen(name)); }
static unsigned char *Vill(int slot) { return Villager(slot); }
static void Person(int slot, const char *name, int sex, int head, int body) {
    unsigned char *v = Vill(slot);
    v[LOOKS_VILLAGER_PRESENT] = 1;
    *(int *)(v + LOOKS_VILLAGER_HEALTH) = 100;
    SetName(v + LOOKS_VILLAGER_NAME, name);
    *(int *)(v + LOOKS_VILLAGER_GENDER) = sex;
    *(int *)(v + LOOKS_VILLAGER_HEAD) = head;
    *(int *)(v + LOOKS_VILLAGER_BODY) = body;
}
static void Gone(int slot) { Vill(slot)[LOOKS_VILLAGER_PRESENT] = 0; }
static unsigned char *PeepAt(int which) { return Peep(Record(1), which); }
static void SetPeep(int which, const char *name, int slot, int sex, int head, int body) {
    unsigned char *p = PeepAt(which);
    SetName(p, name);
    p[LOOKS_PEEP_VALID] = 1;
    *(int *)(p + LOOKS_PEEP_SLOT) = slot;
    *(int *)(p + LOOKS_PEEP_GENDER) = sex;
    *(int *)(p + LOOKS_PEEP_HEAD) = head;
    *(int *)(p + LOOKS_PEEP_BODY) = body;
}
static void Family(const char *founder) {
    gTreeBase = (unsigned char *)calloc(1, LOOKS_FAMILY_RECORD_SIZE * 32);
    *(int *)gTreeBase = 1;
    unsigned char *rec = gTreeBase + LOOKS_FAMILY_RECORD_SIZE - LOOKS_FAMILY_RECORD_BASE;
    rec[0] = 1;
    *(int *)(rec + LOOKS_RECORD_CHILD_COUNT) = 0;
    SetPeep(0, founder, 0, 1, 3, 4);
}
static void Setup(const char *folder) {
    strcpy(gFolder, folder);
    gManagerBase = (unsigned char *)calloc(1, LOOKS_VILLAGER_ARRAY_OFFSET + 31 * LOOKS_VILLAGER_STRIDE);
    gState = (unsigned char *)calloc(1, 0x30000);
    gVtable[LOOKS_LDW_PATH_VSLOT / 4] = (void *)FakePath;
    *(void ***)gState = gVtable;
    *(int *)(gState + LOOKS_GAME_STATE_SLOT) = 1;
    gStateCell = (unsigned char *)&gState;
    gStateHolder = (unsigned char *const *)gStateCell;
}
static int Fail(const char *what) { printf("FAIL %s\n", what); return 1; }
#define CHECK(c) do { if (!(c)) return Fail(#c); } while (0)
static char gText[65536];
static const char *FileText(const char *kind, const char *ext) {
    char path[MAX_PATH + 80];
    unsigned got = 0;
    gText[0] = 0;
    if (DataPath(1, kind, ext, path, sizeof(path))) ReadAll(path, gText, sizeof(gText), &got);
    return gText;
}
'''

ORIG_TEST = FAKE + r'''
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Person(1, "Bob", 0, 7, 8);
    SetPeep(1, "Bob", 1, 0, 7, 8);
    Observe();
    CHECK(gStore.count == 2);
    CHECK(Flush(gStore));
    CHECK(!strcmp(FileText("Original Looks", ".dat"),
                  "VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\nP 0 416E6E 1 3 4 L 1 3 4\r\nP 1 426F62 0 7 8 L 0 7 8\r\n"));
    // the game's own change (an outfit) is folded into the original
    *(int *)(Vill(1) + LOOKS_VILLAGER_BODY) = 9;
    Observe();
    int sex, head, body;
    CHECK(VF1OrigLook_Get(1, &sex, &head, &body) == 1 && body == 9);
    // a patcher writer's change is not
    VF1OrigLook_PatcherChange(1);
    *(int *)(Vill(1) + LOOKS_VILLAGER_HEAD) = 20;
    Observe();
    CHECK(VF1OrigLook_Get(1, &sex, &head, &body) == 1 && head == 7 && body == 9);
    // Reset to original: head and body back, the current generation's peep follows
    CHECK(VF1OrigLook_Reset(1) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_HEAD) == 7 && *(int *)(Vill(1) + LOOKS_VILLAGER_BODY) == 9);
    CHECK(*(int *)(PeepAt(1) + LOOKS_PEEP_HEAD) == 7 && *(int *)(PeepAt(1) + LOOKS_PEEP_BODY) == 9);
    Observe();
    CHECK(VF1OrigLook_Get(1, &sex, &head, &body) == 1 && head == 7);
    // death keeps the entry (slot -1) with the look they had
    Gone(1);
    Observe();
    CHECK(gStore.count == 2 && gStore.e[1].slot == -1 && gStore.e[1].hasLook && gStore.e[1].look[1] == 7);
    CHECK(VF1OrigLook_Get(1, &sex, &head, &body) == 0);
    // a baby named after them (another look) is someone else: a new entry; the departed's stays theirs
    Person(3, "Bob", 0, 30, 31);
    Observe();
    CHECK(gStore.count == 3 && gStore.e[1].slot == -1 && gStore.e[2].slot == 3 && gStore.e[2].v[1] == 30);
    Gone(3);
    Observe();
    // Revive brings them back as they were (the same look): that entry, of the two departed of the name
    Person(1, "Bob", 0, 7, 9);
    Observe();
    CHECK(gStore.count == 3 && gStore.e[1].slot == 1 && gStore.e[1].v[1] == 7 && gStore.e[2].slot == -1);
    // Next Generation's copy: same name, head and body in another slot shares the data
    Person(2, "Bob", 0, 7, 9);
    Observe();
    CHECK(gStore.count == 4 && gStore.e[3].slot == 2 && gStore.e[3].v[1] == 7);
    // two slot -1 entries of a name and look: a newcomer of that name gets a new entry (never a guess)
    Gone(1); Gone(2);
    Observe();
    Person(5, "Bob", 0, 1, 2);
    Observe();
    CHECK(gStore.count == 5 && gStore.e[4].slot == 5 && gStore.e[4].v[1] == 1);
    Person(6, "Bob", 0, 7, 9);
    Observe();
    CHECK(gStore.count == 6 && gStore.e[5].slot == 6 && gStore.e[1].slot == -1 && gStore.e[3].slot == -1);
    Gone(6);
    Observe();
    // the last-seen look is kept in the file, and read back
    CHECK(Flush(gStore));
    CHECK(strstr(FileText("Original Looks", ".dat"), "P -1 426F62 0 7 9 L 0 7 9\r\nP -1 426F62 0 30 31 L 0 30 31\r\n"));
    gStore.bound = false; gStore.count = 0;
    Observe();
    CHECK(gStore.count == 6 && gStore.e[1].hasLook && gStore.e[1].look[2] == 9 && gStore.e[4].slot == 5);
    // a sex change told by Change Sex and Gender Presentation is not folded
    CHECK(VvfpFamilyMemberSexChanged(1, 5, 0, 1) == 1);
    *(int *)(Vill(5) + LOOKS_VILLAGER_GENDER) = 1;
    Observe();
    CHECK(VF1OrigLook_Get(5, &sex, &head, &body) == 1 && sex == 0);
    *(int *)(Vill(5) + LOOKS_VILLAGER_GENDER) = 0;
    Observe();
    // a new session sees the save's look as the last seen, never folded
    CHECK(Flush(gStore));
    gStore.bound = false; gStore.count = 0;
    *(int *)(Vill(5) + LOOKS_VILLAGER_BODY) = 44;
    Observe();
    CHECK(gStore.count == 6 && gStore.e[4].v[2] == 2);
    // a rename on the Details screen (ChangeName, then the game copies the name in): the entry and the founder key
    // follow, written at once; nothing new is made and no file is set aside
    CHECK(Flush(gStore));
    unsigned before = gStore.count;
    BeforeRename(Vill(0));
    SetName(PeepAt(0), "Ann Lee");
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Ann Lee");
    Observe();
    CHECK(gStore.count == before && gStore.founder.n == 7);
    CHECK(strstr(FileText("Original Looks", ".dat"), "Founder: 416E6E204C6565\r\nFounder look: 1 3 4\r\nP 0 416E6E204C6565 1 3 4 L 1 3 4\r\n"));
    char renamedAside[MAX_PATH + 80];
    DataPath(1, "Original Looks", ".other-1.dat", renamedAside, sizeof(renamedAside));
    CHECK(!Exists(renamedAside));
    BeforeRename(Vill(0));                          // a rename noted but not made: nothing changes
    Observe();
    CHECK(gStore.count == before && gStore.founder.n == 7);
    // a patcher writer changes the founder's own Family Tree entry: the key follows, nothing is set aside
    *(int *)(PeepAt(0) + LOOKS_PEEP_HEAD) = 6;
    Observe();
    CHECK(gStore.bound && gStore.founderLook[1] == 6 && gStore.count == before && !Exists(renamedAside));
    *(int *)(PeepAt(0) + LOOKS_PEEP_HEAD) = 3;
    Observe();
    CHECK(gStore.founderLook[1] == 3);
    // another family in the slot: the file is renamed aside, a new one started
    CHECK(Flush(gStore));
    SetPeep(0, "Cyd", 0, 1, 3, 4);
    Person(0, "Cyd", 1, 3, 4);
    Observe();
    CHECK(gStore.count >= 1 && gStore.founder.n == 3 && gStore.founder.b[0] == 'C');
    char aside[MAX_PATH + 80];
    DataPath(1, "Original Looks", ".other-1.dat", aside, sizeof(aside));
    CHECK(Exists(aside));
    // a file that does not read is renamed aside too
    CHECK(Flush(gStore));
    char path[MAX_PATH + 80];
    DataPath(1, "Original Looks", ".dat", path, sizeof(path));
    WriteReplace(path, "nonsense\r\n", 10);
    gStore.bound = false;
    Observe();
    DataPath(1, "Original Looks", ".other-2.dat", aside, sizeof(aside));
    CHECK(Exists(aside));
    // the slot with no family (Start Over), then a founder of the same name with another look: another family
    Person(4, "Cyd", 1, 3, 4);
    Observe();
    CHECK(Flush(gStore));
    *(int *)gTreeBase = 0;
    Observe();
    *(int *)gTreeBase = 1;
    SetPeep(0, "Cyd", 0, 0, 9, 9);
    Observe();
    DataPath(1, "Original Looks", ".other-3.dat", aside, sizeof(aside));
    CHECK(Exists(aside) && gStore.founderLook[0] == 0 && gStore.founderLook[1] == 9);
    // ... and the same family back after a moment with no family (the same look): kept
    CHECK(Flush(gStore));
    *(int *)gTreeBase = 0;
    Observe();
    *(int *)gTreeBase = 1;
    Observe();
    DataPath(1, "Original Looks", ".other-4.dat", aside, sizeof(aside));
    CHECK(!Exists(aside));
    // nobody there: refused
    CHECK(VF1OrigLook_Reset(8) == -2);
    printf("origlook: ok\n");
    return 0;
}
'''

GENDER_TEST = FAKE + r"""
// The stubs as the game reaches them: the villager register and the zero register of each stock compare, a jmp into
// the stub, the setne after.
static int gAfterNe, gAfterZero;
static unsigned gSavedEsp;
static unsigned char *gV;
static __declspec(align(16)) float gXmmIn[4] = { 1.5f, 2.5f, 3.5f, 4.5f };
static __declspec(align(16)) float gXmmOut[4];
static __declspec(naked) void AfterDv() {
    __asm { setne al
            movzx eax, al
            mov gAfterNe, eax
            mov gAfterZero, ecx
            movups gXmmOut, xmm0
            mov esp, gSavedEsp
            ret }
}
static __declspec(naked) void AfterPortrait() {
    __asm { setne al
            movzx eax, al
            mov gAfterNe, eax
            mov gAfterZero, edi
            movups gXmmOut, xmm0
            mov esp, gSavedEsp
            ret }
}
static __declspec(naked) void AfterEvent() {
    __asm { setne al
            movzx eax, al
            mov gAfterNe, eax
            mov gAfterZero, ebp
            movups gXmmOut, xmm0
            mov esp, gSavedEsp
            ret }
}
static __declspec(naked) void RunDv() {
    __asm { pushad
            movups xmm0, gXmmIn
            mov esi, gV
            xor ecx, ecx
            call TrampDv
            popad
            ret
    TrampDv:
            mov gSavedEsp, esp
            jmp StubDrawVillager }
}
static __declspec(naked) void RunPortrait() {
    __asm { pushad
            movups xmm0, gXmmIn
            mov ebx, gV
            xor edi, edi
            call TrampP
            popad
            ret
    TrampP:
            mov gSavedEsp, esp
            jmp StubDetail }
}
static __declspec(naked) void RunEvent() {
    __asm { pushad
            movups xmm0, gXmmIn
            mov esi, gV
            xor ebp, ebp
            call TrampE
            popad
            ret
    TrampE:
            mov gSavedEsp, esp
            jmp StubEvent }
}
static bool StubsDraw(unsigned char *v, int drawn) {
    gResume[0] = (unsigned)AfterDv;
    gResume[1] = (unsigned)AfterPortrait;
    gResume[2] = (unsigned)AfterEvent;
    void (*runs[3])() = { RunDv, RunPortrait, RunEvent };
    for (int k = 0; k < 3; ++k) {
        gV = v;
        gXmmOut[0] = 0;
        gAfterZero = -1;
        runs[k]();
        if (gAfterNe != drawn || gAfterZero != 0) return false;
        if (memcmp(gXmmIn, gXmmOut, sizeof(gXmmIn))) return false;
    }
    return true;
}
""" + r'''
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Person(1, "Bob", 0, 7, 8);
    SetPeep(1, "Bob", 1, 0, 7, 8);
    *(int *)(Vill(1) + LOOKS_VILLAGER_PREGNANT) = 300;
    Observe();
    CHECK(gStore.count == 0);                                   // nobody gets an entry by being seen
    // Gender presentation: the drawn sex flips, the field stays
    CHECK(DrawnSex(Vill(0)) == 1);
    CHECK(VF1Gender_SetPresentation(0, 1) == 1 && VF1Gender_Presentation(0) == 1);
    CHECK(DrawnSex(Vill(0)) == 0 && *(int *)(Vill(0) + LOOKS_VILLAGER_GENDER) == 1);
    CHECK(StubsDraw(Vill(0), 0) && StubsDraw(Vill(1), 0));     // the three draws see the drawn sex
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Zed");             // a newcomer in the slot is never drawn with it
    CHECK(DrawnSex(Vill(0)) == 1 && StubsDraw(Vill(0), 1));
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Ann");
    // Change sex: the field, the current generation's peep, the birth sex, the Sex Changes line; pregnancy kept
    CHECK(VF1Gender_ChangeSex(1) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_GENDER) == 1 && *(int *)(PeepAt(1) + LOOKS_PEEP_GENDER) == 1);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_PREGNANT) == 300);
    CHECK(*(int *)(Vill(1) + LOOKS_VILLAGER_HEAD) == 7 && *(int *)(Vill(1) + LOOKS_VILLAGER_BODY) == 8);
    CHECK(!strcmp(FileText("Sex Changes", ".txt"), "M\tF\tBob\r\n"));
    CHECK(!strcmp(FileText("Gender Presentation", ".dat"),
                  "VFP GENDER PRESENTATION 1\r\nGame: VF1\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\nP 0 416E6E 1 -1 L 1 3 4\r\nP 1 426F62 0 0 L 0 7 8\r\n"));
    // pressing again changes it back; the birth sex stays the first one
    CHECK(VF1Gender_ChangeSex(1) == 1 && *(int *)(Vill(1) + LOOKS_VILLAGER_GENDER) == 0);
    CHECK(!strcmp(FileText("Sex Changes", ".txt"), "M\tF\tBob\r\nF\tM\tBob\r\n"));
    CHECK(gStore.e[1].v[1] == 0);
    // Reset's part: presentation off and the sex given
    CHECK(VF1Gender_ResetSex(0, 0) == 1 && VF1Gender_Presentation(0) == 0 && DrawnSex(Vill(0)) == 0);
    CHECK(*(int *)(Vill(0) + LOOKS_VILLAGER_GENDER) == 0 && *(int *)(PeepAt(0) + LOOKS_PEEP_GENDER) == 0);
    // the file cannot be written: nothing is changed
    char path[MAX_PATH + 80];
    DataPath(1, "Gender Presentation", ".dat", path, sizeof(path));
    HANDLE lock = CreateFileA(path, GENERIC_READ, 0, 0, OPEN_EXISTING, 0, 0);
    CHECK(lock != INVALID_HANDLE_VALUE);
    CHECK(VF1Gender_SetPresentation(1, 1) == 0 && VF1Gender_Presentation(1) == 0);
    CHECK(VF1Gender_ChangeSex(0) == 0 && *(int *)(Vill(0) + LOOKS_VILLAGER_GENDER) == 0);
    CloseHandle(lock);
    CHECK(VF1Gender_ChangeSex(7) == -1);
    printf("gender: ok\n");
    return 0;
}
'''


DEEP_ORIG_TEST = FAKE + r'''
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Observe();
    CHECK(gStore.count == 1);
    CHECK(Flush(gStore));
    CHECK(!strcmp(FileText("Original Looks", ".dat"),
                  "VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\nP 0 416E6E 1 3 4 L 1 3 4\r\n"));
    gStore.bound = false; gStore.count = 0;          // a new session: read back
    Observe();
    CHECK(gStore.bound && gStore.count == 1 && gStore.e[0].hasLook);
    // another family in the slot: the file is renamed aside, a new one started
    SetPeep(0, "Cyd", 0, 1, 3, 4);
    Person(0, "Cyd", 1, 3, 4);
    Observe();
    char aside[MAX_PATH + 80];
    CHECK(DataPath(1, "Original Looks", ".other-1.dat", aside, sizeof(aside)) && Exists(aside));
    CHECK(Flush(gStore));
    CHECK(strstr(FileText("Original Looks", ".dat"), "Founder: 437964\r\n"));
    printf("deep origlook: ok\n");
    return 0;
}
'''

DEEP_GENDER_TEST = FAKE + r'''
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Person(1, "Bob", 0, 7, 8);
    SetPeep(1, "Bob", 1, 0, 7, 8);
    Observe();
    CHECK(VF1Gender_ChangeSex(1) == 1 && *(int *)(Vill(1) + LOOKS_VILLAGER_GENDER) == 1);
    CHECK(!strcmp(FileText("Sex Changes", ".txt"), "M\tF\tBob\r\n"));
    CHECK(strstr(FileText("Gender Presentation", ".dat"), "P 1 426F62 0 0 L 0 7 8\r\n"));
    printf("deep gender: ok\n");
    return 0;
}
'''


def _deep_folder(base: Path, length: int = 205) -> Path:
    """`base` made `length` characters long by folders of at most 50 characters (tests/kids_emu.py deep_folder): a
    deep save folder, where the game's own save path still fits MAX_PATH but the patcher's files beside it are past it."""
    out, k = str(base).rstrip("\\"), 0
    while len(out) < length:
        k += 1
        out += "\\" + (f"Deep-{k}-" + "d" * 50)[:max(min(50, length - len(out) - 1), 1)]
    return Path(out)


def _long(path: Path) -> str:
    return "\\\\?\\" + str(path)     # Python reads a path past MAX_PATH by its long form too


def test_a_deep_save_folder_keeps_every_looks_file(tmp_path):
    """A save folder of about 205 characters: the save's own path still fits MAX_PATH, the looks files beside it
    ("...\\Virtual Families 1 Patcher\\Save 1\\Data\\<Kind>\\<Kind> - Save 1.dat") are past it. Both DLLs' own code
    (native/vf1looks/looks_common.h) writes, reads back, renames aside and appends there by the long form
    (native/common/long_path.h)."""
    saves = _deep_folder(tmp_path / "saves")
    os.makedirs(saves)
    assert len(str(saves / "Virtual Families1.ldw")) < 260
    for test, source, name, done in (
            (DEEP_ORIG_TEST, NATIVE / "vf1origlook" / "vf1origlook.cpp", "deeporig", "deep origlook: ok"),
            (DEEP_GENDER_TEST, NATIVE / "vf1gender" / "vf1gender.cpp", "deepgender", "deep gender: ok")):
        exe = _build(tmp_path, test.replace("@SOURCE@", source.as_posix()), name)
        r = subprocess.run([str(exe), str(saves) + "\\"], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and done in r.stdout, r.stdout + r.stderr
    data = saves / "Virtual Families 1 Patcher" / "Save 1" / "Data"
    looks = data / "Original Looks" / "Original Looks - Save 1.dat"
    assert len(str(looks)) > 260
    assert sorted(os.listdir(_long(looks.parent))) == ["Original Looks - Save 1.dat",
                                                       "Original Looks - Save 1.other-1.dat"]
    with open(_long(looks.parent / "Original Looks - Save 1.other-1.dat"), "rb") as f:
        assert f.read().startswith(b"VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: 416E6E\r\n")
    with open(_long(data / "Sex Changes" / "Sex Changes - Save 1.txt"), "rb") as f:
        assert f.read() == b"M\tF\tBob\r\n"
    assert sorted(os.listdir(_long(data))) == ["Gender Presentation", "Original Looks", "Sex Changes"]


def _build(tmp: Path, source: str, name: str) -> Path:
    need_toolchain()
    src = tmp / f"{name}.cpp"
    src.write_text(source, encoding="utf-8")
    exe = tmp / f"{name}.exe"
    bat = tmp / f"{name}.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /EHsc /W4 /WX /wd4505 /wd4996 /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib /SAFESEH:NO || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def _run(tmp_path, test: str, source: Path, name: str, done: str):
    exe = _build(tmp_path, test.replace("@SOURCE@", source.as_posix()), name)
    saves = tmp_path / "saves"
    saves.mkdir()
    r = subprocess.run([str(exe), str(saves) + "\\"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and done in r.stdout, r.stdout + r.stderr
    return saves


def test_original_looks_keeps_follows_folds_and_resets(tmp_path):
    saves = _run(tmp_path, ORIG_TEST, NATIVE / "vf1origlook" / "vf1origlook.cpp", "orig", "origlook: ok")
    data = saves / "Virtual Families 1 Patcher" / "Save 1" / "Data" / "Original Looks"
    assert sorted(p.name for p in data.iterdir()) == [
        "Original Looks - Save 1.dat", "Original Looks - Save 1.other-1.dat", "Original Looks - Save 1.other-2.dat",
        "Original Looks - Save 1.other-3.dat"]
    assert (data / "Original Looks - Save 1.dat").read_bytes().startswith(
        b"VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: 437964\r\nFounder look: 0 9 9\r\n")    # the new Cyd's
    assert (data / "Original Looks - Save 1.other-2.dat").read_bytes() == b"nonsense\r\n"
    assert (data / "Original Looks - Save 1.other-1.dat").read_bytes().startswith(
        b"VFP ORIGINAL LOOKS 1\r\nGame: VF1\r\nFounder: 416E6E204C6565\r\nFounder look: 1 3 4\r\n")   # renamed first


def test_change_sex_and_gender_presentation(tmp_path):
    saves = _run(tmp_path, GENDER_TEST, NATIVE / "vf1gender" / "vf1gender.cpp", "gender", "gender: ok")
    data = saves / "Virtual Families 1 Patcher" / "Save 1" / "Data"
    assert sorted(p.name for p in data.iterdir()) == ["Gender Presentation", "Sex Changes"]
    assert (data / "Sex Changes" / "Sex Changes - Save 1.txt").read_bytes() == b"M\tF\tBob\r\nF\tM\tBob\r\nF\tM\tAnn\r\n"
