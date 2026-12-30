"""The Family History log (vf1logs.dll).

Layers (nothing here starts the game; the live checks are listed in docs/FAMILY_HISTORY.md):

* always: the manifest row, vf1fun's loader and event calls, the DLL holds no game address outside the
  generated header, writes only the Family History, and the folder and file names;
* with the vanilla executable (VF1_VANILLA_EXE or VF1_VANILLA_DIR): every pin and hooked call is proved with
  capstone + pefile (tools/vf1_logs_sites.py), the committed header is a fresh render, a damaged executable
  is refused, and every event's title is the executable's own text;
* with the vanilla executable AND the MSVC toolchain: the DLL builds with /W4 /WX, and that very DLL runs inside
  unicorn with the REAL game code, each hook reached from a live caller (tests/history_scenarios.py): every
  line format, every e-mail and pop-up event the test house can fire, the rolls, the backfill on copies of real
  saves, Start Over, chaining over a vf1kids-style entry hook and a vf1fun-style vtable hook, refusal on a
  patched pin, the setting off.
"""
from __future__ import annotations

import csv
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

from conftest import ROOT  # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf1_logs_sites as L  # noqa: E402

SRC = ROOT / "native" / "vf1logs"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "vf1_saves"
REGISTRY = ROOT / "docs" / "game-mechanics" / "events_registry.tsv"
ADD_OFFSPRING = 0x481AA0
STAMP = "[2026-10-24 12:34:56] "


def vanilla_exe() -> Path:
    value = os.environ.get("VF1_VANILLA_EXE")
    if not value and os.environ.get("VF1_VANILLA_DIR"):
        value = str(Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe")
    if not value or not Path(value).is_file():
        pytest.skip("set VF1_VANILLA_EXE (or VF1_VANILLA_DIR) to the vanilla Virtual Families game")
    return Path(value)


def need_toolchain():
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")


def registry() -> dict[int, tuple[str, bool]]:
    """docs/game-mechanics/events_registry.tsv: event number -> (title, e-mail)."""
    rows = csv.reader(REGISTRY.read_text(encoding="utf-8").splitlines(), delimiter="\t")
    return {int(r[0]): (r[4], r[3] == "email=1") for r in rows}


# ===================================================================== always
def test_manifest_row():
    m = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    rows = [s for s in m["settings"] if s["id"] == "FamilyHistory"]
    assert len(rows) == 1
    row = rows[0]
    assert row["label"] == "Family History Log" and row["category"] == "main" and row["default"] is True
    assert "Experimental" not in row["description"]
    assert row["files"] == [{"source": "vf1logs.dll", "target": "Virtual Families 1 Patcher Files/vf1logs.dll"}]
    assert "Patcher\\Save N\\Logs" in row["description"]
    assert not any(s["id"] == "FamilyLogs" for s in m["settings"])


def test_vf1fun_loads_the_companion_after_vf1kids_and_tells_it_its_family_changes():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    kids = cpp.index('if (SettingOn(L"UpTo28Children", false))\n        LoadKidsCompanion();')
    logs = cpp.index('if (SettingOn(L"FamilyHistory", false))')
    assert kids < logs and 'L"vf1logs.dll"' in cpp and '"VF1Logs_Startup"' in cpp and '"VF1Logs_Event"' in cpp
    assert "LogFamilyEvent(LOGS_ROLL_DICE, -1, cost);" in cpp
    family = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    for call in ("LogFamilyEvent(LOGS_DIVORCE, spouse);", "LogFamilyEvent(LOGS_SPAWN_CHILD, slot, a, b);",
                 "LogFamilyEvent(LOGS_ADOPT_CHILD, slot);", "if (mode == ADOPT_EVICT) LogFamilyEvent(LOGS_EVICT, -1);"):
        assert call in family
    # Divorce is logged before the spouse is removed; Evict before the tree is reset.
    assert family.index("LogFamilyEvent(LOGS_DIVORCE") < family.index("v[0x13574] = 0;")
    assert family.index("LogFamilyEvent(LOGS_EVICT") < family.index("ResetFamilyTree(FamilyTree);")
    upgrades = (ROOT / "native" / "vf1fun" / "villager_upgrades.inc").read_text(encoding="utf-8")
    assert upgrades.index("LogFamilyEvent(LOGS_BOARDING_SCHOOL, i);") < upgrades.index("((SetLeftHomeFn)0x4857F0)(v);")
    dll = (SRC / "vf1logs.cpp").read_text(encoding="utf-8")
    assert 'L"FamilyHistory"' in dll
    for k, v in {"DIVORCE": 1, "EVICT": 2, "SPAWN_CHILD": 3, "ADOPT_CHILD": 4, "ROLL_DICE": 5, "BOARDING_SCHOOL": 6}.items():
        assert f"LOGS_{k} = {v}" in cpp and f"EV_{k} = {v}" in dll


def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "vf1logs.cpp").read_text(encoding="utf-8")
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text)
             if int(x, 16) > 0x400000 and x.lower() not in ("0x474c3156u", "0x400000u", "0x401000u")]
    assert not found, found


def test_a_mother_who_dies_expecting_gets_the_line_and_a_lost_before_birth_record():
    """The Virtual Villagers patcher's cod_lost.inc: the pregnancy, the babies and their father are read before the
    game's own ReportDeath runs; the Death record's Nursing line follows its cause, and a "Lost before birth" record
    follows the Death record."""
    dll = (SRC / "vf1logs.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    hook = dll[dll.index("static void ReportDeathHook("):]
    hook = hook[:hook.index("\n}\n")]
    before, after = hook.split("    next(tree, villager);\n")
    assert "const int lost = LostBabies(v);" in before and "Father(p, father)" in before
    assert after.index('Field(t, "  ", "Cause of death"') < after.index('": yes, "') < after.index('"  Head: "')
    assert '" (never born: lost with their mother)"' in after
    death, lost = after.split('    Write(slot, "Death", Body);\n')
    assert "if (!lost) return;" in lost and 'Write(slot, "Lost before birth", Body);' in lost
    assert '"the mother died while nursing; never born"' in lost and '"Father", "(unknown)"' in lost
    assert "I32(v, LOGS_VILLAGER_PREGNANT)" in dll and "I32(v, LOGS_VILLAGER_CARRIED)" in dll


def test_the_random_events_are_never_island_events_in_the_log():
    dll = (SRC / "vf1logs.cpp").read_text(encoding="utf-8")
    assert '"Email Event"' in dll and '"Popup Event"' in dll and '"Random Event"' in dll
    assert "island event" not in re.sub(r"//[^\n]*", "", dll).lower()


def test_only_the_family_history_is_written():
    dll = (SRC / "vf1logs.cpp").read_text(encoding="utf-8")
    assert 'kSaves[] = "Virtual Families 1 Patcher\\\\Save "' in dll
    assert '"\\\\Logs\\\\Family History\\\\Family History "' in dll and '"Backups"' in dll
    # the wipe names the looks' and the statistics' set-aside files only to keep them (AsideLooks, AsideStatistics)
    said = dll[dll.index("//   * the files the looks DLLs and the Statistics DLL set aside"):
               dll.index("// Everything else goes: the logs")]
    keep = dll[dll.index("static bool AsideLooks("):dll.index("static void DeleteTree(")]
    assert not re.findall(r"\b(?:WriteFile|CreateFile\w*|MoveFile\w*|DeleteFile\w*|CopyFile\w*)\b", keep)
    dll = dll.replace(said, "").replace(keep, "")
    for gone in ("Births and Conceptions", "Deaths Log", "Events Log", "Family Population", "Family Statistics",
                 "\\\\Data\\\\", "Parents - Save", "Unaccounted", "Log Checks", "WriteAtomic", "VF1LOGS_TEST"):
        assert gone not in dll, gone


# ===================================================================== with the vanilla exe
def test_every_site_is_proved():
    L.validate(vanilla_exe().read_bytes())


def test_the_pins_are_the_patchers_vanilla():
    sys.path.insert(0, str(ROOT / "patcher"))
    import vf1_patcher
    assert L.VANILLA_EXE_SHA256 == vf1_patcher.VANILLA_SHA256


def test_committed_header_is_a_fresh_render():
    assert (SRC / "vf1logs_sites.h").read_text() == L.render_header(L.validate(vanilla_exe().read_bytes()))


@pytest.mark.parametrize("pin", [p[0] for p in L.PINS])
def test_a_damaged_executable_is_refused(pin):
    data = bytearray(vanilla_exe().read_bytes())
    exe = L.Exe(bytes(data))
    name, va, n, note = L.PIN[pin]
    mask = L.mask_for(exe.read(va, n), va)
    k = next(i for i in range(n) if not mask[i])
    data[exe.pe.get_offset_from_rva(va + k - exe.base)] ^= 0x01
    with pytest.raises(L.SiteError):
        L.validate(bytes(data))


def test_the_words_are_the_executables():
    exe = L.Exe(vanilla_exe().read_bytes())
    words = [exe.string_record(L.STR_CAUSE_UNKNOWN + k)[1] for k in range(6)]
    assert words == ["Unknown causes", "Disease", "Starvation", "Old age", "Work accident", "Act of Nature"]
    assert exe.string_record(L.STR_NEW_GENERATION)[1] == "New Generation"
    assert exe.string_record(L.STR_COLLEGE_TITLE)[1] == "{name} is going to college!"


# ===================================================================== the DLL under emulation
def _env():
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    exe = vanilla_exe()
    need_toolchain()
    out = tmp_path_factory.mktemp("history_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_logs.bat")], capture_output=True, text=True,
                       env=dict(_env(), VF1_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return {"exe": exe, "dll": out / "vf1logs.dll"}


def world(built, **kw):
    from history_scenarios import HistoryWorld
    return HistoryWorld(built["exe"], built["dll"], **kw)


def family(built, **kw):
    w = world(built, **kw)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    w.mother, w.father = 0, 1
    return w


def record(g=1):
    return L.FAMILY_TREE + g * L.FAMILY_RECORD_SIZE - L.FAMILY_RECORD_BASE


def find(w, heading, slot=None, n=1):
    """The record whose heading (after the stamp) is `heading`, e.g. "Birth 2"."""
    hits = [r for r in w.records(slot, n) if r.split("\n", 1)[0].split("] ", 1)[1] == heading]
    assert len(hits) == 1, (heading, w.headings(slot, n))
    return hits[0]


def body(*lines):
    return "\n".join(lines)


ANN = body("    Age: 26", "    Sex: Female", "    Head: 3", "    Body: 4")
BOB = body("    Age: 27", "    Sex: Male", "    Head: 7", "    Body: 8")


def test_install_writes_only_the_planned_sites(built):
    w = world(built)
    assert w.installed == 1
    st = w.status()
    assert st["requested"] == 1 and st["resolved"] == 1 and st["installed"] == 1 and st["writes"] == 13
    expected = set()
    for _p, site, _t in L.CALL_HOOKS:
        expected.update(range(site + 1, site + 5))           # call displacements only
    for name, (pin, steal) in L.ENTRY_HOOKS.items():
        expected.update(range(L.PIN[pin][1], L.PIN[pin][1] + 5))
    changed = w.changed_code()
    assert changed <= expected and changed, sorted(hex(x) for x in changed - expected)
    assert w.e.r32(L.GS_VTABLE_LOAD) != L.FUNCTIONS["GS_LOAD"]
    assert w.e.r32(L.GS_VTABLE_SAVE) != L.FUNCTIONS["GS_SAVE"], "the Save slot: the Daily changes record"


def test_setting_off_or_missing_is_stock(built):
    for setting in (0, None):
        w = world(built, setting=setting)
        assert w.installed == 0 and not w.changed_code()
        assert w.e.r32(L.GS_VTABLE_LOAD) == L.FUNCTIONS["GS_LOAD"]
        w.start_family(0, "Ann", 1, 26)
        w.event(1, 0)
        assert not w.fs.files


def test_the_log_installs_with_random_events_scale_with_money_on(built):
    """vf1fun.dll puts that patch's jump inside the event dialog's handler before this DLL loads.  Up to v1.23 the log
    then installed nothing at all, and wrote no history."""
    va, size = L.MONEY_SCALE_SITE
    source = (ROOT / "native" / "vf1fun" / "money_events.inc").read_text(encoding="utf-8")
    assert f"InstallJump(0x{va:X}, kMsClickStock, sizeof kMsClickStock" in source
    stock = re.search(r"kMsClickStock\[\] = \{([^}]*)\}", source).group(1)
    assert len(stock.split(",")) == size

    def jump(to):
        def patch(w):
            w.e.write(va, b"\xE9" + struct.pack("<i", to - (va + 5)) + b"\x90" * (size - 5))
            w.code_before = w._code()
        return patch
    assert world(built, before_install=jump(0x10001000)).installed == 1
    assert world(built, before_install=jump(0x41B1F0)).installed == 0       # not a companion's: refused as ever


def test_the_log_installs_with_the_event_frequency_slider_moved(built):
    """The slider writes its own wait over the game's 3,600 seconds.  Up to v1.23 the log then installed nothing."""
    def slide(w):
        for va in L.SLIDER_NUMBERS:
            w.e.write(va, struct.pack("<I", 360))
        w.code_before = w._code()
    assert world(built, before_install=slide).installed == 1


def test_nothing_the_main_dll_changes_stops_a_companion():
    """A companion installs nothing when a byte it checks has changed.  So every game address vf1fun.dll names inside
    such a check must be one the check leaves out (a call's target, a slider's number), or be named here with its
    reason."""
    known = {
        0x41B14A: "Random Events Scale With Money's jump: vf1logs lets it through (PinsMatch)",
        0x41B152: "where that jump goes back to; nothing is written there",
    }
    pins = []
    for header in sorted((ROOT / "native").glob("*/*_sites.h")):
        text = header.read_text(encoding="utf-8")
        arrays = {m[1]: [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]{2}\b", m[2])]
                  for m in re.finditer(r"(\w+)\[\w*\]\s*=\s*\{([^{}]*)\}", text)}
        pins += [(header.name, m[1], int(m[2], 16), int(m[3]), arrays[m[5]]) for m in re.finditer(
            r'"(\w+)",\s*0x([0-9A-Fa-f]+)u?,\s*(\d+)u?,\s*(\w+),\s*(\w+)', text) if m[5] in arrays]
    assert len(pins) > 60
    clashes = []
    for source in sorted((ROOT / "native" / "vf1fun").glob("*.*")):
        if source.suffix not in (".inc", ".cpp", ".h"):
            continue
        for line in source.read_text(encoding="utf-8").splitlines():
            for word in re.findall(r"0x(4[0-9A-Fa-f]{5})\b", line.split("//")[0]):
                va = int(word, 16)
                for header, name, start, size, mask in pins:
                    at = va - start
                    if not 0 < at < size or va in known:
                        continue
                    if not (all(mask[at:at + 4]) or all(mask[at + 1:at + 5])):      # a number, or a call's target
                        clashes.append((header, name, hex(va), source.name))
    assert not clashes, clashes


@pytest.mark.parametrize("va", [0x48C2EE, 0x481D11, 0x4819E5, 0x424F93, 0x41B2C2, 0x419DE2, 0x41B0D1, 0x445002, 0x4857F8])
def test_a_patched_pin_refuses_everything(built, va):
    def damage(w):
        w.e.write(va, bytes([w.e.read(va, 1)[0] ^ 0x01]))
        w.code_before = w._code()
    w = world(built, before_install=damage)
    assert w.installed == 0 and not w.changed_code()


def test_new_family_wipes_the_slot_and_starts_the_log(built):
    w = world(built)
    root = w.root()
    w.fs.write(root + "\\Logs\\Family History\\Family History 1.txt", b"old family\r\n")
    w.fs.write(root + "\\Logs\\Something Else\\x.txt", b"old")
    w.fs.write(root + "\\Backups\\keep.txt", b"keep me")
    w.fs.write(w.root(2) + "\\Logs\\Family History\\Family History 1.txt", b"another slot")
    w.start_family(0, "Ann", 1, 26)
    assert w.fs.read(root + "\\Backups\\keep.txt") == b"keep me", "Backups are kept"
    assert w.fs.read(w.root(2) + "\\Logs\\Family History\\Family History 1.txt") == b"another slot"
    # the earlier family's files it removed and what it kept are said in the new family's first record
    assert w.history() == ("Family: Hopkins (Save 1)\r\n" + STAMP + "Generation 1\r\n  Name: Ann\r\n  Age: 26\r\n"
                           "  Sex: Female\r\n  Head: 3\r\n  Body: 4\r\n  How: Founder (adopted and started the family)\r\n"
                           + wiped("2 files", "the Backups folder") + "  Generation: 1\r\n\r\n")
    assert w.fs.under(w.root()) == sorted([w.fs.key(root + "\\Backups\\keep.txt"),
                                           w.fs.key(root + "\\Logs\\Family History\\Family History 1.txt")])
    assert w.status()["wipes"] == 1


@pytest.mark.parametrize("picture,kept", [(False, None), (True, "1 picture")], ids=["nothing kept", "a picture"])
def test_new_family_kept_line_names_only_what_was_there(built, picture, kept):
    """A new family over an earlier family's files with no Backups folder: the same rule as Start Over's record."""
    w = world(built)
    root = w.root()
    w.fs.write(root + "\\Logs\\Family History\\Family History 1.txt", b"old family\r\n")
    if picture:
        w.fs.write(root + "\\Data\\Family Tree\\Pictures\\Pasted 1.png", b"x")
    w.start_family(0, "Ann", 1, 26)
    assert w.history().endswith("  How: Founder (adopted and started the family)\r\n" + wiped("1 file", kept)
                                + "  Generation: 1\r\n\r\n")


def test_marriage_names_the_current_spouse(built):
    w = family(built)
    assert find(w, "Marriage 1") == body(STAMP + "Marriage 1", "  Family member: Ann", ANN, "  Married: Bob", BOB,
                                         "  Current spouse of Ann: Bob", "  Generation: 1")


def test_a_same_sex_marriage_is_logged_the_same_way(built):
    """Cheat Upgrades' same-sex wedding: vf1fun calls UpdateParents itself (its SameGenderWedding), so the hooked
    entry is reached as it reaches it; nothing in the record says husband or wife."""
    w = world(built)
    w.start_family(0, "Ann", 1, 26)
    w.set_villager(1, "Dora", 1, years=30, head=9, body=10)
    assert w.marry(0, 1) == 1
    assert find(w, "Marriage 1") == body(
        STAMP + "Marriage 1", "  Family member: Ann", ANN, "  Married: Dora", "    Age: 30", "    Sex: Female",
        "    Head: 9", "    Body: 10", "  Current spouse of Ann: Dora", "  Generation: 1")
    w.event(1, 1)                                             # Divorce Spouse
    assert "  Divorced: Dora\n    Age: 30\n    Sex: Female\n" in find(w, "Divorce 1")


def test_remarriage_after_a_spouse_dies_with_no_children(built):
    w = family(built)
    w.die(1, cause=3)                                         # the REAL ReportDeath forgets parent 2: no children
    assert not w.e.read(record() + L.RECORD_PARENT2 + L.PEEP_VALID, 1)[0]
    assert find(w, "Death 1") == body(
        STAMP + "Death 1", "  Name: Bob", "  Age at death: 27", "  Sex: Male", "  Cause of death: Work accident",
        "  Head: 7", "  Body: 8", "  Family role: Parent (married in)", "  Generation: 1",
        "  Current spouse of Ann: (none)")
    w.set_villager(2, "Carl", 0, years=29, head=5, body=6)
    assert w.marry(0, 2) == 1
    assert "  Remarried: yes\n  Earlier spouse: Bob (died)\n  Current spouse of Ann: Carl\n" in find(w, "Marriage 2")


def test_names_are_logged_in_utf8(built):
    """A name is stored per character (vf1_text.encode): an accented Latin letter is ONE Windows-1252 byte, every
    other character UTF-8 (b"Zo\xeb \xf0\x9f\x98..."). The log is UTF-8: each name is read per sequence and written
    as UTF-8 (the header's family name, the members, the remarriage's earlier spouse). A log an earlier build wrote
    with the raw byte is still read the same (a remarriage is found across both forms)."""
    import vf1_text
    family_name, zoe = "Zoë مرحبا", "Zoë \U0001F600\U0001F44D\U0001F3FD"
    stored_family, stored_zoe = vf1_text.encode(family_name), vf1_text.encode(zoe)
    assert stored_family.startswith(b"Zo\xeb ") and stored_zoe.startswith(b"Zo\xeb \xf0\x9f\x98")
    w = world(built)
    w.set_family_name(stored_family)
    w.start_family(0, stored_zoe, 1, 26)
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    path = w.root() + "\\Logs\\Family History\\Family History 1.txt"
    raw = w.fs.read(path)
    assert raw.startswith(f"Family: {family_name} (Save 1)\r\n".encode("utf-8")), raw[:40]
    assert raw.decode("utf-8").count(zoe) == 3, "every name is valid UTF-8 with the right text"
    w.die(1, cause=3)
    # a log an earlier build wrote: the names as their stored bytes (the raw Windows-1252 byte)
    old = w.fs.read(path).replace(zoe.encode("utf-8"), stored_zoe)
    assert b"Zo\xeb " in old
    w.fs.write(path, old)
    w.set_villager(2, "Carl", 0, years=29, head=5, body=6)
    assert w.marry(0, 2) == 1
    tail = w.fs.read(path)[len(old):].decode("utf-8")
    assert f"  Remarried: yes\r\n  Earlier spouse: Bob (died)\r\n  Current spouse of {zoe}: Carl\r\n" in tail, tail
    text = vf1_text.decode_lines(w.fs.read(path))
    assert "�" not in text and text.count(zoe) == 6


def test_a_widowed_spouses_divorce_names_no_dead_family_member(built):
    """Ann (parent 1) dies with a child: the REAL ReportDeath keeps her in the record with slot -1, and Bob
    (parent 2) still lives, so vf1fun's Divorce Spouse (it takes parent 2 whenever that villager lives) can
    divorce him. Nobody living is left behind: the record never names Ann as the one he divorced."""
    w = family(built)
    w.conceive(rolls=[99, 99], names=["Cid"])
    w.physiology()
    w.die(0, cause=3)
    assert struct.unpack("<i", w.e.read(record() + L.RECORD_PARENT1 + L.PEEP_SLOT, 4))[0] == -1, \
        "the game kept the dead head"
    assert w.e.read(record() + L.RECORD_PARENT2 + L.PEEP_VALID, 1) == b"\x01"
    w.event(1, 1)
    assert find(w, "Divorce 1") == body(
        STAMP + "Divorce 1", "  Family member: (none)", "  Divorced: Bob", BOB, "  How: Divorce Spouse",
        "  Generation: 1")


def test_divorce_then_remarriage(built):
    w = family(built)
    w.event(1, 1)                                             # vf1fun's Divorce Spouse, before the spouse leaves
    w.e.write(w.villager(1) + L.VILLAGER_PRESENT, b"\0")      # what DivorceSpouse then does
    w.e.write(record() + L.RECORD_PARENT2, b"\0" * L.PEEP_RECORD_SIZE)
    w.e.w32(record() + L.RECORD_PARENT2 + L.PEEP_SLOT, -1)
    w.set_villager(2, "Dan", 0, years=30)
    w.marry(0, 2)
    assert find(w, "Divorce 1") == body(
        STAMP + "Divorce 1", "  Family member: Ann", "    Sex: Female", "    Head: 3", "    Body: 4", "  Divorced: Bob",
        BOB, "  How: Divorce Spouse", "  Current spouse of Ann: (none)", "  Generation: 1")
    assert "  Remarried: yes\n  Earlier spouse: Bob (divorced)\n  Current spouse of Ann: Dan\n" in find(w, "Marriage 2")


def _append_records(w, *records):
    """Records added to the slot's log as earlier events wrote them (CRLF lines, a blank line after each)."""
    path = w.root() + "\\Logs\\Family History\\Family History 1.txt"
    w.fs.write(path, w.fs.read(path) + "".join("\r\n".join(r) + "\r\n\r\n" for r in records).encode("utf-8"))


def test_a_namesake_childs_death_is_not_the_divorced_spouses(built):
    """Ann divorces Bob; their son, also Bob, dies; Ann remarries. The earlier spouse left by divorce: the son's
    Death (Family role: Child) is never read as the earlier spouse's."""
    w = family(built)
    w.event(1, 1)                                             # Divorce Spouse
    w.e.write(w.villager(1) + L.VILLAGER_PRESENT, b"\0")
    w.e.write(record() + L.RECORD_PARENT2, b"\0" * L.PEEP_RECORD_SIZE)
    w.e.w32(record() + L.RECORD_PARENT2 + L.PEEP_SLOT, -1)
    _append_records(w, ["[2026-10-24 12:40:00] Death 1", "  Name: Bob", "  Age at death: 6", "  Sex: Male",
                        "  Cause of death: Illness", "  Head: 7", "  Body: 8", "  Family role: Child",
                        "  Generation: 1"])
    w.set_villager(2, "Dan", 0, years=30)
    w.marry(0, 2)
    assert "  Remarried: yes\n  Earlier spouse: Bob (divorced)\n  Current spouse of Ann: Dan\n" in find(w, "Marriage 2")


def test_a_marriage_before_the_generation_began_is_not_an_earlier_spouse(built):
    """At 30 generations every generation says "Generation: 30" (Adopt New Person moves the tree up a place), so
    the number alone cannot tell them apart: a marriage before the record that began this generation belongs to
    another generation, even with the same names, and the heir's first marriage is not a remarriage."""
    w = world(built)
    w.start_family(0, "Ann", 1, 26)
    _append_records(w,
                    ["[2026-10-24 12:40:00] Marriage 1", "  Family member: Zed", "  Married: Ann",
                     "  Current spouse of Zed: Ann", "  Generation: 1"],
                    ["[2026-10-24 12:41:00] New Generation 1", "  Name: Ann", "  Age: 19", "  Sex: Female",
                     "  Head: 3", "  Body: 4", "  How: Heir (inherited the house)", "  Generation: 1"])
    w.set_villager(1, "Bob", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    marriage = [r for r in w.records() if "] Marriage " in r.split("\n", 1)[0]][-1]
    assert "Remarried" not in marriage and "Earlier spouse" not in marriage, marriage
    assert "  Family member: Ann" in marriage and "  Married: Bob" in marriage


def test_conception_and_a_single_birth_name_both_parents(built):
    w = family(built)
    w.conceive(rolls=[99, 99], names=["Cid"])
    assert find(w, "Conception 1") == body(
        STAMP + "Conception 1", "  Mother: Ann", "    Age at conception: 26", "    Sex: Female", "    Head: 3",
        "    Body: 4", "  Father: Bob", "    Age at conception: 27", "    Sex: Male", "    Head: 7", "    Body: 8",
        "  Babies Nursing: 1", "  Generation: 1")
    w.physiology(age_on=5)
    assert "Birth" not in " ".join(w.headings()), "not due yet: nothing delivered"
    w.physiology()
    assert find(w, "Birth 1") == body(
        STAMP + "Birth 1", "  Child: Cid", "    Sex: Male", "    Head: 3", "    Body: 4", "  Mother: Ann", "    Head: 3",
        "    Body: 4", "  Father: Bob", "    Head: 7", "    Body: 8", "  Born as: Single birth", "  Generation: 1")
    w.physiology()
    assert sum(h.endswith("Birth 1") for h in w.headings()) == 1, "nothing more delivered: nothing more written"


@pytest.mark.parametrize("rolls,names,born_as", [([0, 99], ["Cid", "Dee"], "Twin"),
                                                 ([0, 0], ["Cid", "Dee", "Eve"], "Triplet")])
def test_twins_and_triplets(built, rolls, names, born_as):
    w = family(built)
    w.conceive(rolls=rolls, names=names)
    w.physiology()                                           # the REAL delivery block
    for k, name in enumerate(names, 1):
        r = find(w, f"Birth {k}")
        assert f"  Child: {name}\n" in r and f"  Born as: {born_as}\n" in r and "  Father: Bob\n" in r


def test_a_revived_father_with_no_career_is_named_at_the_conception(built):
    # Revive a Family Member lets a revived spouse with no career father a baby; the game's own GetPatriarch (a career
    # needed) does not name him, so the log names the father from the Family Tree, as the Birth record does.
    w = family(built)
    w.e.write(w.villager(1) + 0x2B6C, struct.pack("<4i", -1, 0, 10, 0))  # Bob, revived, has no career
    w.father = None                                           # GetPatriarch: no man with a career
    w.rolls = [99, 99]
    w.baby_names = ["Cid"]
    w.spawned = []
    w.e.w32(w.villager(0) + 0x2B20, 0)
    w.run(0x48EB99, 0x48EBB7, ebx=w.villager(1), edi=w.villager(0))      # the step's own Impregnate call
    assert find(w, "Conception 1") == body(
        STAMP + "Conception 1", "  Mother: Ann", "    Age at conception: 26", "    Sex: Female", "    Head: 3",
        "    Body: 4", "  Father: Bob", "    Age at conception: 27", "    Sex: Male", "    Head: 7", "    Body: 8",
        "  Babies Nursing: 1", "  Generation: 1")
    w.physiology()
    assert "  Father: Bob\n" in find(w, "Birth 1")


def test_a_conception_with_no_father_in_the_tree_stays_unknown(built):
    w = family(built)
    w.father = None
    w.rolls = [99, 99]
    w.baby_names = ["Cid"]
    w.spawned = []
    w.e.w32(w.villager(0) + 0x2B20, 0)
    w.run(0x48EB99, 0x48EBB7, ebx=w.villager(5), edi=w.villager(0))      # a father who is nobody of the family
    assert "  Father: (unknown)\n" in find(w, "Conception 1")


def test_a_father_the_game_no_longer_holds_is_unknown(built):
    w = family(built)
    w.conceive(rolls=[99, 99], names=["Cid"])
    w.load()                                                 # a new session: the conception is not remembered
    w.e.write(record() + L.RECORD_PARENT2, b"\0" * L.PEEP_RECORD_SIZE)   # Divorce Spouse cleared the father
    w.physiology()
    assert "  Father: (unknown)\n" in find(w, "Birth 1")


def test_a_father_from_the_record_after_a_load(built):
    w = family(built)
    w.conceive(rolls=[99, 99], names=["Cid"])
    w.load()                                                 # the father is the record's, by his head and body
    w.physiology()
    assert "  Father: Bob\n    Head: 7\n    Body: 8\n" in find(w, "Birth 1")


def test_deaths_with_the_exes_cause_and_role(built):
    w = family(built)
    w.conceive(rolls=[99, 99], names=["Cid"])
    w.physiology()
    w.die(2, cause=0, how="body")                             # the child, at the body's removal
    w.die(1, cause=2)                                         # the spouse, at the death behaviour's end
    assert "  Name: Cid\n  Age at death: 2\n  Sex: Male\n  Cause of death: Disease\n" in find(w, "Death 1")
    assert "  Family role: Child\n" in find(w, "Death 1")
    assert "  Cause of death: Old age\n" in find(w, "Death 2") and "  Family role: Parent (married in)\n" in find(w, "Death 2")


@pytest.mark.parametrize("rolls,names,babies", [([99, 99], ["Cid"], "1 baby"), ([0, 99], ["Cid", "Dee"], "2 babies")])
def test_a_mother_who_dies_expecting_loses_the_babies(built, rolls, names, babies):
    """The Virtual Villagers patcher's lost babies (cod_lost.inc lost_line): the REAL death behaviour leaves her
    pregnancy field set (only the delivery clears it, and the physiology pass runs for the living only), so her Death
    record says the babies were never born, after its cause of death; the father's death says nothing of them."""
    w = family(built)
    w.conceive(rolls=rolls, names=names)
    w.die(0, cause=2)                                         # Ann, expecting, at the death behaviour's end
    assert find(w, "Death 1") == body(
        STAMP + "Death 1", "  Name: Ann", "  Age at death: 26", "  Sex: Female", "  Cause of death: Old age",
        f"  Nursing: yes, {babies} (never born: lost with their mother)", "  Head: 3", "  Body: 4",
        "  Family role: Parent", "  Generation: 1", "  Current spouse of Bob: (none)")
    count = babies.split()[0]
    assert find(w, "Lost before birth 1") == body(
        STAMP + "Lost before birth 1", "  Mother: Ann", "    Head: 3", "    Body: 4", "  Father: Bob", "    Head: 7",
        "    Body: 8", f"  Babies Nursing: {count}", "  What happened: the mother died while nursing; never born",
        "  Generation: 1")
    assert w.headings()[-2:] == [h for h in w.headings() if "Death 1" in h or "Lost before birth 1" in h]
    w.physiology()
    assert "Birth" not in " ".join(w.headings()), "a dead mother delivers nothing"
    w.die(1, cause=2)
    assert "Nursing" not in find(w, "Death 2")
    assert sum("Lost before birth" in h for h in w.headings()) == 1, "the father's death: no Lost before birth record"


def test_the_patchers_children_who_join(built):
    w = family(built)
    w.set_villager(5, "Lil", 1, years=5, career=-1)
    w.event(4, 5)                                             # Adopt Outside Child
    w.set_villager(6, "Max", 0, years=7, career=-1)
    w.event(3, 6, 0, 1)                                       # Spawn Child
    assert "  Name: Lil\n  Age at arrival: 5\n  Sex: Female\n" in find(w, "Arrived 1")
    assert "  How: Adopted (Adopt Outside Child)\n" in find(w, "Arrived 1")
    assert ("  How: Spawn Child\n  Parents:\n    Mother: Ann\n      Head: 3\n      Body: 4\n    Father: Bob\n"
            "      Head: 7\n      Body: 8\n") in find(w, "Arrived 2")


def test_a_revival_is_a_revived_record(built):
    # vf1fun's Revive a Family Member (vf1revive.dll): the person back, the age they died at and how they came back.
    w = family(built)
    w.set_villager(5, "Ola", 1, years=18, head=21, body=22, career=-1)
    w.event(7, 5, 71 * 20 + 7, 5)                            # died at 71, back as a family member
    assert find(w, "Revived 1") == body(STAMP + "Revived 1", "  Name: Ola", "  Age: 18", "  Sex: Female", "  Head: 21",
                                        "  Body: 22", "  Age at death: 71", "  How: Revive a Family Member",
                                        "  Returned as: Family member (not in the Family Tree)",
                                        "  Family role: (not in the Family Tree)", "  Generation: 1")


def test_a_revived_spouse_whose_partner_remarried_is_logged_as_shown_under_the_spouse(built):
    w = family(built)
    w.set_villager(5, "Ola", 1, years=18, head=21, body=22, career=-1)
    w.event(7, 5, 40 * 20, 7)                                # a remarried partner's late spouse
    assert "  Returned as: Family member (shown under the current spouse in the Family Tree)\n" in find(w, "Revived 1")


def test_a_skin_tone_change_is_an_appearance_changed_record(built):
    # vf1skin.dll's Change Appearance (Skin Tones): the old and the new tone, the Virtual Villagers patcher's words.
    w = family(built)
    w.set_villager(5, "Ola", 1, years=18, head=21, body=22, career=-1)
    w.event(8, 5, 5, 10)
    w.event(8, 5, 10, 15)
    w.save()                                                  # written at the next save (#13)
    assert find(w, "Appearance changed 1") == body(
        STAMP + "Appearance changed 1", "  Name: Ola", "  Age: 18", "  Sex: Female", "  Head: 21", "  Body: 22",
        "  Old skin tone: Copper", "  New skin tone: Ebony", "  How: Change Appearance", "  Generation: 1")
    assert "  Old skin tone: Ebony\n  New skin tone: Default/Base Game\n" in find(w, "Appearance changed 2")


def test_leaving_home_at_19_uses_the_games_caption(built):
    w = family(built)
    w.set_villager(4, "Eve", 1, years=19, career=0)
    w.leave_home_at_19(4)
    assert w.e.read(w.villager(4) + L.VILLAGER_LEFT_HOME, 1) == b"\x01"
    assert find(w, "Left Home 1") == body(STAMP + "Left Home 1", "  Name: Eve", "  Age: 19", "  Sex: Female", "  Head: 3",
                                          "  Body: 4", "  What happened: Eve is going to college!", "  Generation: 1")
    w.leave_home_at_19(4)                                     # already gone: nothing more
    assert sum("Left Home" in h for h in w.headings()) == 1


def test_boarding_school(built):
    w = family(built)
    w.set_villager(4, "Eve", 1, years=9, career=-1)
    w.event(6, 4)                                             # vf1fun: the departure that follows is Boarding School
    w.e.call(L.FUNCTIONS["V_SET_LEFT_HOME"], (), ecx=w.villager(4))   # vf1fun's own SetLeftHome call
    assert "  What happened: Sent to Boarding School\n" in find(w, "Left Home 1")


def test_next_generation_and_adopt_new_person(built):
    w = family(built)
    w.set_villager(2, "Kid", 0, years=20, career=5)
    w.e.call(ADD_OFFSPRING, (w.villager(2),), ecx=L.FAMILY_TREE)
    w.next_generation(2, 0)                                   # the adoption scene's own accept
    assert w.generations() == 2
    assert find(w, "New Generation 1") == body(
        STAMP + "New Generation 1", "  Name: Kid", "  Age: 20", "  Sex: Male", "  Head: 3", "  Body: 4",
        "  How: Heir (inherited the house)", "  Generation: 2")
    w.set_villager(9, "Zed", 0, years=25)
    assert w.adopt_new_person(9) == 1
    assert "  Name: Zed\n" in find(w, "Generation 2") and "  How: Adopt New Person\n" in find(w, "Generation 2")


def test_the_mails_that_are_not_random_events(built):
    w = family(built)
    w.dating_mail()
    w.letter_mail()
    assert w.scene_switches == [(8, -1)] and w.letters == [w.scene]
    assert find(w, "Random Event 1") == body(STAMP + "Random Event 1",
                                             "  Email Event: A marriage proposal (the dating e-mail)", "  Generation: 1")
    assert "  Email Event: A letter from a child who left home\n" in find(w, "Random Event 2")


def test_roll_the_dice_names_the_event_it_fired(built):
    w = house(built)
    w.pop_up(41)
    w.event(5, -1, 500)
    assert find(w, "Roll the Dice 1") == body(STAMP + "Roll the Dice 1", "  Cost: $500", "  Popup Event: Adoption Day",
                                              "  Generation: 1")


def test_pick_an_event_names_the_event_it_fired(built):
    w = house(built)
    w.pop_up(41)
    w.event(9, -1, 2000)                                      # vf1fun's Pick an Event, after the event it fired
    assert "  Popup Event: Adoption Day\n" in find(w, "Random Event 1")
    assert find(w, "Pick an Event 1") == body(STAMP + "Pick an Event 1", "  Cost: $2000", "  Popup Event: Adoption Day",
                                              "  Generation: 1")
    w.event(9, -1, -1)                                        # today's vf1fun: the price is on its Purchase made record
    assert find(w, "Pick an Event 2") == body(STAMP + "Pick an Event 2", "  Popup Event: Adoption Day",
                                              "  Generation: 1")


def test_eviction_keeps_the_log_for_the_next_family(built):
    w = family(built)
    w.event(2)
    assert find(w, "Evict Family 1") == body(STAMP + "Evict Family 1", "  Family members: Ann, Bob", "  Generation: 1")
    w.reset_tree()
    w.start_family(3, "Nia", 1, 30)
    assert w.status()["wipes"] == 1, "an eviction is not a new slot"
    assert "  How: Founder (after the eviction)\n" in find(w, "Generation 2")
    w.set_villager(4, "Ole", 0, years=31)
    w.marry(3, 4)
    assert "Remarried" not in find(w, "Marriage 2")


# The real wipe on real folders: vf1logs.cpp compiled into a small harness with the MSVC toolchain.
def _wipe_harness(build: Path) -> Path:
    """`wipe_harness.exe <folder>` runs DeleteTree on the folder; `wipe_harness.exe <slot folder> <save folder>` runs
    WipeSlot's WipeFolder (the link check first) and prints "wiped" or "refused <the link>" first. Then
    "<removed> <pictures> <failed> <backups>" and the record's lines (WipedLines). vf1logs.log (Log) is written in
    the folder it runs in."""
    need_toolchain()
    build.mkdir(parents=True, exist_ok=True)
    (build / "wipe_harness.cpp").write_text(
        '#include "vf1logs.cpp"\n'
        "#include <stdio.h>\n"
        "int main(int argc, char **argv) {\n"
        "    if (argc != 2 && argc != 3) return 2;\n"
        "    char path[MAX_PATH + 64], lines[1024];\n"
        "    lstrcpynA(path, argv[1], MAX_PATH);\n"
        "    Zero(&Wiped, sizeof(Wiped));\n"
        "    if (argc == 3) {\n"
        "        bool wiped = WipeFolder(path, Length(path), Length(argv[2]), sizeof(path));\n"
        '        printf("%s%s%s\\n", wiped ? "wiped" : "refused", wiped ? "" : " ", wiped ? "" : WipeRefusedAt);\n'
        "    } else {\n"
        "        DeleteTree(path, Length(path), sizeof(path));\n"
        "    }\n"
        "    Text t;\n"
        "    t.Init(lines, sizeof(lines));\n"
        "    WipedLines(t);\n"
        '    printf("%u %u %u %u\\n%s", Wiped.removed, Wiped.pictures, Wiped.failed, Wiped.backups, lines);\n'
        "    return 0;\n"
        "}\n", encoding="ascii")
    (build / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX /I "{SRC}" wipe_harness.cpp /Fewipe_harness.exe /link kernel32.lib '
        "|| exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / "build.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return build / "wipe_harness.exe"


def _harness_lines(out: str) -> list:
    """The harness's lines (the record's CRLF lines through text-mode stdout read back as blank lines too)."""
    return [line for line in out.splitlines() if line]


def _junction(link: Path, target: Path) -> None:
    """A directory junction (mklink /J) at `link` naming `target`; skips the test where none can be made."""
    r = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("mklink /J is not available here: " + r.stdout + r.stderr)


def _tree(folder: Path) -> dict:
    """Every file under `folder` (never through a link) and its bytes, and every folder."""
    out = {}
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not os.path.isjunction(os.path.join(here, d))]
        out.update({os.path.relpath(os.path.join(here, d), folder): None for d in dirs})
        out.update({os.path.relpath(os.path.join(here, f), folder): Path(here, f).read_bytes() for f in files})
    return out


HARNESS_REMOVED = "  Removed: {} (the logs, the statistics, the data, and the Family Tree page and report)"
NOT_WIPED = ("  Not removed: everything (the slot's folder, or a folder above it, is a link to another place: a "
             "junction or a symbolic link is never wiped through)")


@pytest.mark.parametrize("link_at", ["Virtual Families 1 Patcher/Save 1", "Virtual Families 1 Patcher"],
                         ids=["the slot folder", "the folder above it"])
def test_the_wipe_never_goes_through_a_link_to_the_slot_folder(tmp_path, link_at):
    """DeleteTree skips every link inside, but WipeSlot gave it the slot folder as it was, so a slot folder that is a
    junction (or one above it) had the place it names wiped. Now WipeFolder refuses: nothing there is deleted, the
    record says so and vf1logs.log names the folder."""
    build = tmp_path / "build"
    harness = _wipe_harness(build)
    save = tmp_path / "save"
    outside = tmp_path / "outside"
    target = outside / "Save 1" if link_at == "Virtual Families 1 Patcher" else outside
    for name in ["Logs/Family History/Family History 1.txt", "Statistics/Family Statistics.txt", "sentinel.txt"]:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(b"not mine " + name.encode())
    (save / link_at).parent.mkdir(parents=True, exist_ok=True)
    link = save / link_at
    _junction(link, outside)
    try:
        before = _tree(outside)
        slot = save / "Virtual Families 1 Patcher" / "Save 1"
        r = subprocess.run([str(harness), str(slot), str(save) + "\\"], cwd=build, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        lines = _harness_lines(r.stdout)
        assert lines[0] == f"refused {link}", r.stdout
        assert lines[1:] == ["0 0 0 0", HARNESS_REMOVED.format("0 files"), NOT_WIPED], r.stdout
        assert _tree(outside) == before
        assert (target / "sentinel.txt").read_bytes() == b"not mine sentinel.txt"
        assert (build / "vf1logs.log").read_bytes().decode("mbcs") == (
            "Wipe refused (nothing deleted): this folder is a link (a junction or a symbolic link) to another place: "
            f"{link}\r\n")
    finally:
        os.rmdir(link)                    # the junction only, never what it names
    assert (target / "sentinel.txt").is_file()


def test_a_save_folder_kept_elsewhere_through_a_link_is_still_wiped(tmp_path):
    """The save folder itself may be kept elsewhere through a link (the patcher's walks begin at it too): only the
    folders below it are asked about."""
    harness = _wipe_harness(tmp_path / "build")
    real = tmp_path / "real save"
    slot = real / "Virtual Families 1 Patcher" / "Save 1"
    for name in ["Logs/Family History/Family History 1.txt", "Family Tree/t.png"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    save = tmp_path / "save"
    _junction(save, real)
    try:
        r = subprocess.run([str(harness), str(save / "Virtual Families 1 Patcher" / "Save 1"), str(save) + "\\"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert _harness_lines(r.stdout)[:2] == ["wiped", "1 1 0 0"], r.stdout
        assert not (slot / "Logs").exists()
        assert (slot / "Family Tree/t.png").read_bytes() == b"x"
    finally:
        os.rmdir(save)


def test_a_normal_slot_folder_is_still_wiped(tmp_path):
    build = tmp_path / "build"
    harness = _wipe_harness(build)
    save = tmp_path / "save"
    slot = save / "Virtual Families 1 Patcher" / "Save 3"
    for name in ["Logs/Family History/Family History 1.txt", "Backups/b.txt", "Family Tree/t.png"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    r = subprocess.run([str(harness), str(slot), str(save) + "\\"], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _harness_lines(r.stdout) == ["wiped", "1 1 0 1", HARNESS_REMOVED.format("1 file"),
                                        "  Kept: the Backups folder and 1 picture"]
    assert not (slot / "Logs").exists()
    assert (slot / "Backups/b.txt").is_file() and (slot / "Family Tree/t.png").is_file()
    assert not (build / "vf1logs.log").exists()


def test_the_wipe_asks_about_links_by_fps_rule_by_its_source():
    """WipeSlot wipes only through WipeFolder; a link is a reparse point with the name-surrogate bit (FP's rule: a
    OneDrive placeholder is not one), asked with the wide calls in the \\\\?\\ form; DeleteTree's own skip stays; a
    refused Start Over does not say the history was cleared."""
    text = (SRC / "vf1logs.cpp").read_text(encoding="utf-8")
    wipe = text[text.index("static void WipeSlot("):]
    wipe = wipe[:wipe.index("\n}\n")]
    # both of the slot's folders, neither when a link is on the way to either
    assert "!WipeRefused(shorter, s.n, keep) && WipeFolder(path, t.n, keep, sizeof(path))" in wipe
    assert "WipeFolder(shorter, s.n, keep, sizeof(shorter));" in wipe and "keep = Length(folder) - 1;" in wipe
    assert "DeleteTree(" not in wipe
    check = text[text.index("static bool IsLinkFolder("):text.index("static unsigned LinkOnTheWay(")]
    assert "GetFileAttributesW(wide)" in check and "FindFirstFileW(wide, &found)" in check
    assert "(found.dwReserved0 & kNameSurrogate) != 0" in check and "kNameSurrogate = 0x20000000u" in text
    # the \\?\ (or \\?\UNC\) form: the one shared long form (native/common/long_path.h vf2_long_form)
    assert "if (!vf2_long_form(path, n, wide, VF2_LONG_ROOM)) return true;" in check
    assert '#include "../common/long_path.h"' in text
    folder = text[text.index("static bool WipeRefused("):text.index("static void WipeSlot(")]
    assert folder.index("LinkOnTheWay(path, len, keep)") < folder.index("Log(line);") < folder.index("DeleteTree(")
    body = text[text.index("static void DeleteTree("):text.index("static void WipeSlot(")]
    assert "if (found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;" in body
    assert "cleared = turn != TURN_STARTED_OVER && (Wiped.removed || Wiped.failed || Wiped.refused);" in text
    assert ('t.S(Wiped.refused ? "  The earlier family\'s history was not cleared." :\n'
            '                            "  The earlier family\'s history was cleared.").NL();') in text


# The files the looks DLLs and the Statistics DLL set aside in the slot folder, never deleted by them
# (vf1looks/looks_common.h RenameAside, vf1stats/family_stats.h FsMoveAside): a wipe keeps them too, by their exact
# names in their exact folders only.
ASIDE_KEPT = [
    "Data/Original Looks/Original Looks - Save 2.other-1.dat",
    "Data/Original Looks/Original Looks - Save 2.other-999.dat",
    "Data/Gender Presentation/Gender Presentation - Save 2.other-3.dat",
    "Data/Head Look/Head Look - Save 2.other-12.dat",
    "data/original looks/ORIGINAL LOOKS - SAVE 2.OTHER-7.DAT",                     # any letter case
    "Statistics/Family Statistics.previous-family-123456789-0.dat",
    "Statistics/Family Statistics.previous-family-18446744073709551615-999.txt",
    "Statistics/Family Statistics.unreadable-42-1.dat",
    "STATISTICS/family statistics.PREVIOUS-FAMILY-5-2.TXT",
]
ASIDE_GONE = [
    "Data/Original Looks/Original Looks - Save 2.dat",                             # the live files
    "Data/Gender Presentation/Gender Presentation - Save 2.dat",
    "Data/Head Look/Head Look - Save 2.dat",
    "Statistics/Family Statistics.dat",
    "Statistics/Family Statistics.txt",
    "Data/Original Looks/Original Looks - Save 2.other-0.dat",                     # not a name RenameAside makes
    "Data/Original Looks/Original Looks - Save 2.other-1000.dat",
    "Data/Original Looks/Original Looks - Save 2.other-01.dat",
    "Data/Original Looks/Original Looks - Save 2.other-.dat",
    "Data/Original Looks/Original Looks - Save 6.other-1.dat",
    "Data/Original Looks/Original Looks - Save 2.other-1.txt",
    "Data/Original Looks/Gender Presentation - Save 2.other-1.dat",                # another kind's name
    "Data/Original Looks/x Original Looks - Save 2.other-1.dat",
    "Original Looks/Original Looks - Save 2.other-1.dat",                          # not its folder
    "Data/Original Looks/Deeper/Original Looks - Save 2.other-1.dat",
    "Data/Statistics/Family Statistics.previous-family-1-0.dat",
    "Statistics/Old/Family Statistics.previous-family-1-0.dat",
    "Statistics/Family Statistics.unreadable-1-0.txt",                             # only the .dat is unreadable
    "Statistics/Family Statistics.previous-family--0.dat",
    "Statistics/Family Statistics.previous-family-1-.dat",
    "Statistics/Family Statistics.previous-family-1-1000.dat",
    "Statistics/Family Statistics.previous-family-1-0.dat.bak",
    "Statistics/Family Statistics.previous-family-1x-0.dat",
    "Statistics/Other.previous-family-1-0.dat",
    "Statistics/Family Statistics.other-1.dat",
]


def test_the_wipe_keeps_the_set_aside_looks_and_statistics_files(tmp_path):
    """The looks files RenameAside set aside ("<Kind> - Save <N>.other-<k>.dat", k 1-999, in Data\\<Kind> for
    Original Looks, Gender Presentation and Head Look) and the statistics FsMoveAside set aside ("Family Statistics.
    previous-family-<stamp>-<k>.dat/.txt", "Family Statistics.unreadable-<stamp>-<k>.dat", k 0-999, in Statistics)
    stay, in any letter case; the live files and anything else go; the Kept line names what stayed."""
    harness = _wipe_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 1 Patcher" / "Save 2"
    for name in ASIDE_KEPT + ASIDE_GONE:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(name.encode())
    r = subprocess.run([str(harness), str(slot), str(save) + "\\"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _harness_lines(r.stdout) == [
        "wiped", f"{len(ASIDE_GONE)} 0 0 0", HARNESS_REMOVED.format(f"{len(ASIDE_GONE)} files"),
        "  Kept: 5 set-aside looks files and 4 set-aside statistics files"], r.stdout
    assert all((slot / name).read_bytes() == name.encode() for name in ASIDE_KEPT)
    assert not [name for name in ASIDE_GONE if (slot / name).exists()]


@pytest.mark.parametrize("there,kept", [
    (["Data/Head Look/Head Look - Save 1.other-1.dat"], "1 set-aside looks file"),
    (["Statistics/Family Statistics.unreadable-9-0.dat"], "1 set-aside statistics file"),
    (["Backups/b.txt", "Family Tree/t.png", "Data/Gender Presentation/Gender Presentation - Save 1.other-2.dat",
      "Statistics/Family Statistics.previous-family-9-0.txt"],
     "the Backups folder, 1 picture, 1 set-aside looks file and 1 set-aside statistics file"),
], ids=["looks only", "statistics only", "everything"])
def test_the_kept_line_names_the_set_aside_files(tmp_path, there, kept):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 1 Patcher" / "Save 1"
    for name in there + ["Logs/Family History/Family History 1.txt"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _harness_lines(r.stdout)[1:] == [HARNESS_REMOVED.format("1 file"), "  Kept: " + kept], r.stdout
    assert all((slot / name).is_file() for name in there)


# What a wipe's record says it removed and kept (vf1logs.cpp WipedLines).
def wiped(removed: str, kept: str | None) -> str:
    """What a wipe's record says it removed and kept (vf1logs.cpp WipedLines): no Kept line when nothing was."""
    return ("  Removed: " + removed + " (the logs, the statistics, the data, and the Family Tree page and report)\r\n"
            + ("  Kept: " + kept + "\r\n" if kept else ""))


@pytest.mark.parametrize("there,kept", [
    ([], None),                                                             # nothing kept: no Kept line (as VV)
    (["Family Tree\\Virtual Families 1 Family Tree - Save 1.png"], "1 picture"),     # no Backups folder
    (["Data\\Family Tree\\a.jpg", "Data\\Family Tree\\Pictures\\b.gif"], "2 pictures"),
    (["Backups\\b.txt"], "the Backups folder"),
    (["Backups\\b.txt", "Family Tree\\one.png"], "the Backups folder and 1 picture"),
    (["Data\\Backups\\b.txt"], "a Backups folder"),              # kept at any depth, as VV; not the slot folder's own
    (["Data\\Backups\\b.txt", "Family Tree\\one.png"], "a Backups folder and 1 picture"),
    (["Backups\\b.txt", "Data\\Backups\\b.txt"], "the Backups folder"),   # the slot folder's own wins
], ids=["nothing", "one picture", "two pictures", "Backups only", "Backups and a picture", "a deeper Backups",
        "a deeper Backups and a picture", "both Backups"])
def test_start_over_kept_line_names_only_what_was_there(built, there, kept):
    w = family(built)
    for name in there:
        w.fs.write(w.root() + "\\" + name, b"x")
    w.start_over()
    assert w.history() == ("Family: Hopkins (Save 1)\r\n" + STAMP + "Start Over 1\r\n"
                           "  The earlier family's history was cleared.\r\n" + wiped("1 file", kept) + "\r\n")
    assert all(w.fs.read(w.root() + "\\" + name) == b"x" for name in there)


def test_start_over_keeps_backups_and_pictures_as_vv_and_removes_the_rest(built):
    """As the Virtual Villagers Fun Patcher's Start Over (native/shared/save_reset.c wipe_walk / wipe_file): Backups
    (never entered) and every picture (.png .jpg .jpeg .bmp .gif, in any folder: the tree pictures, the exported and
    the pasted ones) stay; the logs, statistics, data (the .tree file and its edits) and the tree's page and report
    go; a file that cannot be deleted is said; another slot is never touched."""
    w = family(built)
    root = w.root()
    stem = "Virtual Families 1 Family Tree - Save 1"
    kept = [root + "\\Backups\\b.txt",
            root + "\\Backups\\Replaced by copy 2026-12-01 - Save 1 - Old\\Logs\\x.txt",
            root + f"\\Family Tree\\{stem}.png", root + f"\\Family Tree\\{stem} - Page 2.PNG",
            root + "\\Data\\Family Tree\\My tree.jpg", root + "\\Data\\Family Tree\\Big tree.JPEG",
            root + "\\Data\\Family Tree\\Pictures\\Pasted 2026-12-13 10-00-00-000000.png",
            root + "\\Data\\Family Tree\\Pictures\\scan.bmp", root + "\\Data\\Family Tree\\Pictures\\a.gif"]
    gone = [root + f"\\Family Tree\\{stem}.html", root + f"\\Family Tree\\{stem}.txt",
            root + f"\\Data\\Family Tree\\{stem}.tree", root + "\\Data\\Family Tree\\Edits - Save 1.json",
            root + "\\Data\\Original Looks\\Original Looks - Save 1.dat",
            root + "\\Statistics\\Family Statistics.txt", root + "\\Statistics\\Family Statistics.dat",
            root + "\\Data\\Family Tree\\Pictures\\notes.png.txt"]
    held = root + "\\Data\\Sex Changes\\Sex Changes - Save 1.txt"
    for path in kept + gone + [held]:
        w.fs.write(path, b"x")
    w.fs.write(w.root(2) + "\\Data\\Family Tree\\other.tree", b"other slot")
    w.fs.locked.add(w.fs.key(held))
    w.start_over()
    log = root + "\\Logs\\Family History\\Family History 1.txt"
    assert w.fs.under(root) == sorted([w.fs.key(p) for p in kept + [held, log]])
    assert all(w.fs.read(p) == b"x" for p in kept)
    assert w.fs.read(w.root(2) + "\\Data\\Family Tree\\other.tree") == b"other slot"
    assert w.fs.key(root + "\\data\\original looks") not in w.fs.dirs, "an emptied folder goes"
    assert w.fs.key(root + "\\data\\family tree\\pictures") in w.fs.dirs, "a folder with a kept picture stays"
    # the old log and the eight files above went; seven pictures stayed; the held file is said
    assert w.history() == ("Family: Hopkins (Save 1)\r\n" + STAMP + "Start Over 1\r\n"
                           "  The earlier family's history was cleared.\r\n"
                           + wiped("9 files", "the Backups folder and 7 pictures")
                           + "  Not removed: 1 file (in use or read-only)\r\n\r\n")
    # the next family: the pictures are still there, and its log opens with the Start Over record
    w.fs.locked.clear()
    w.reset_tree()
    w.set_family_name("Newman")
    w.start_family(0, "Nia", 1, 30)
    assert all(w.fs.read(p) == b"x" for p in kept)
    assert w.headings() == [STAMP + "Start Over 1", STAMP + "Generation 1"]
    assert "Removed:" not in w.history().split(STAMP + "Generation 1")[1], "Start Over's record already said it"


def test_start_over_wipes_the_slot_but_keeps_backups_and_says_so(built):
    w = family(built)
    w.fs.write(w.root() + "\\Backups\\b.txt", b"b")
    w.start_over()
    assert w.restarts == [w.state]
    # The slot's folder is wiped, Backups kept; its log holds only the Start Over record until the next family.
    log = w.root() + "\\Logs\\Family History\\Family History 1.txt"
    assert w.fs.under(w.root()) == sorted([w.fs.key(w.root() + "\\Backups\\b.txt"), w.fs.key(log)])
    assert w.history() == ("Family: Hopkins (Save 1)\r\n" + STAMP + "Start Over 1\r\n"
                           "  The earlier family's history was cleared.\r\n"
                           + wiped("1 file", "the Backups folder") + "\r\n")
    w.reset_tree()
    w.set_family_name("Newman")
    w.start_family(0, "Nia", 1, 30)
    assert w.headings() == [STAMP + "Start Over 1", STAMP + "Generation 1"]
    assert w.history().startswith("Family: Newman (Save 1)\r\n" + STAMP + "Start Over 1\r\n")
    assert w.fs.read(w.root() + "\\Backups\\b.txt") == b"b"


@pytest.mark.parametrize("leave", ["evict", "start over"])
def test_a_pending_eviction_or_start_over_never_reaches_another_slot(built, leave):
    """Evict Family (or Start Over) in Save 1, then, in the same session, the game loads Save 2 (its real Load
    slot) and a new family begins there before Save 1 adopted one. Save 2's log is a new family's: its folder
    is wiped and started, with no "after the eviction" and no Start Over record; Save 1's log gets nothing."""
    w = family(built)
    w.fs.write(w.root(2) + "\\Logs\\Family History\\Family History 1.txt", b"Family: Old (Save 2)\r\n\r\n")
    if leave == "evict":
        w.event(2)
    else:
        w.start_over()
    one = w.history(1)
    w.reset_tree()
    w.set_slot(2)
    assert w.load(2) == 1
    w.start_family(0, "Fay", 1, 30)
    assert w.headings(2) == [STAMP + "Generation 1"], w.headings(2)
    assert "  How: Founder (adopted and started the family)\n" in find(w, "Generation 1", slot=2)
    assert w.history(1) == one, "nothing more in Save 1's log"


def _evict(w):
    w.event(2)
    w.reset_tree()                                          # vf1fun's Evict Family resets the tree after the log call


def _new_family_in(w, slot, name, family="Newman"):
    w.reset_tree()
    w.set_slot(slot)
    assert w.load(slot) == 1
    w.set_family_name(family)
    w.start_family(3, name, 1, 30)


def test_an_eviction_then_a_new_family_in_another_slot_keeps_the_evicted_log(built):
    """The end-to-end check (2026-11-26): Evict Family in Save 1, a new family in Save 2 in the same session, then
    the next adoption in Save 1 wiped the evicted family's whole log (the pending eviction was one flag for every
    slot). The eviction is Save 1's own: its records stay and the new family's follow."""
    w = family(built)
    _evict(w)
    one = w.history(1)
    _new_family_in(w, 2, "Fay")
    assert w.headings(2) == [STAMP + "Generation 1"]
    assert "  How: Founder (adopted and started the family)\n" in find(w, "Generation 1", slot=2)
    assert w.history(1) == one
    _new_family_in(w, 1, "Nia", family="Hopkins")
    text = w.history(1)
    assert text.startswith(one), "the evicted family's records stay, untouched"
    assert w.headings(1) == [STAMP + "Generation 1", STAMP + "Marriage 1", STAMP + "Evict Family 1",
                             STAMP + "Generation 2"]
    assert find(w, "Generation 2", slot=1) == body(
        STAMP + "Generation 2", "  Name: Nia", "  Age: 30", "  Sex: Female", "  Head: 3", "  Body: 4",
        "  How: Founder (after the eviction)", "  Generation: 1",
        "  Note: Generation 1 of the family after the eviction (the records before Evict Family are the family "
        "that left)")
    assert w.status()["wipes"] == 2, "Save 1's first family and Save 2's: never the evicted log"


def _restarted(built, w):
    """The game closed and started again: a new process, the DLL's memory fresh, the same files."""
    from history_scenarios import HistoryWorld
    w2 = HistoryWorld(built["exe"], built["dll"])
    w2.fs.files.update(w.fs.files)
    w2.fs.dirs |= w.fs.dirs
    return w2


def test_an_eviction_survives_the_game_being_closed_before_the_next_family(built):
    w = family(built)
    _evict(w)
    one = w.history(1)
    w2 = _restarted(built, w)
    _new_family_in(w2, 1, "Nia", family="Hopkins")          # an evicted save holds no family: no backfill
    assert w2.history(1).startswith(one)
    assert "  How: Founder (after the eviction)\n" in find(w2, "Generation 2", slot=1)
    assert w2.status()["wipes"] == 0


HISTORY_1 = "\\Logs\\Family History\\Family History 1.txt"


def test_an_eviction_past_the_first_megabyte_keeps_the_log(built):
    """A file ends at 2000 records, not at a size: an Evict Family past the read buffer's 1 MiB was missed, and the
    next family's wipe deleted the evicted family's history."""
    w = family(built)
    path = w.root() + HISTORY_1
    w.fs.write(path, w.fs.read(path) + (STAMP + "Note 1\r\n  " + "x" * 2000 + "\r\n\r\n").encode() * 1100)
    _evict(w)
    one = w.fs.read(path)
    assert one.rindex(b"] Evict Family 1") > 0x100000
    _new_family_in(w, 1, "Nia", family="Hopkins")
    text = w.fs.read(path)
    assert text.startswith(one) and b"  How: Founder (after the eviction)\r\n" in text[len(one):]
    assert w.status()["wipes"] == 1, "the first family's own only"


def test_a_start_over_past_the_first_megabyte_opens_the_new_log(built):
    """Its record, read across the buffer's end, is kept whole."""
    w = family(built)
    w.start_over()
    path = w.root() + HISTORY_1
    head, over = w.fs.read(path).split(b"\r\n", 1)
    note = (STAMP + "Note 1\r\n  x\r\n\r\n").encode()
    room = 0x100000 - 1 - len(head) - 2 - len(over) // 2       # the buffer ends inside the Start Over record
    filler = note * (room // len(note)) + (STAMP + "Note 1\r\n").encode()
    filler += b"y" * (room - len(filler) - 4) + b"\r\n\r\n"
    w.fs.write(path, head + b"\r\n" + filler + over)
    _new_family_in(w, 1, "Nia")
    assert w.headings(1) == [STAMP + "Start Over 1", STAMP + "Generation 1"]
    assert w.fs.read(path).split(b"\r\n", 1)[1].startswith(over)


def test_a_history_that_cannot_be_read_is_never_wiped(built):
    """An eviction may be in it: nothing is deleted, and the new family's record and vf1logs.log say so."""
    w = world(built, before_install=lambda w: w.fs.mkdirs(DLL_FOLDER))
    w.start_family(0, "Ann", 1, 26)
    path = w.root() + HISTORY_1
    second = w.root() + "\\Logs\\Family History\\Family History 2.txt"
    w.fs.write(second, b"Family: Hopkins (Save 1)\r\n" + (STAMP + "Evict Family 1\r\n  x\r\n\r\n").encode())
    one = w.fs.read(path)
    w.fs.locked.add(w.fs.key(second))
    w.reset_tree()
    w.start_family(3, "Nia", 1, 30)
    w.fs.locked.clear()
    assert w.fs.read(path) == one and b"] Evict Family 1" in w.fs.read(second)
    assert (b"Wipe refused (nothing deleted): the slot's Family History could not be read whole\r\n"
            in w.fs.read(DLL_FOLDER + "\\vf1logs.log"))


def test_a_start_over_whose_wipe_was_refused_is_not_written_twice(built):
    """With the slot's folder kept (a link), its history still holds the Start Over record: the next family's log
    does not open with a copy of it."""
    w = family(built)
    normal = w.e.imports["GetFileAttributesA"]                # where the wide call's long form is answered (kids_emu)
    slot = w.fs.key(w.root())

    def not_answered(e):
        if w.fs.key(e.cstr(e.arg(0))) != slot:
            return normal(e)
        w.fs.last_error = 5                                   # ERROR_ACCESS_DENIED: it may be a link
        return 0xFFFFFFFF, 4
    w.e.imports["GetFileAttributesA"] = not_answered
    w.start_over()
    one = w.history(1)
    assert one.count("] Start Over 1") == 1 and "] Marriage 1" in one, "not wiped"
    _new_family_in(w, 1, "Nia", family="Hopkins")
    text = w.history(1)
    assert text.startswith(one) and text.count("] Start Over ") == 1
    assert w.headings(1)[-1] == STAMP + "Generation 2"


@pytest.mark.parametrize("restart", [False, True])
def test_a_start_over_is_its_own_slots_after_another_slots_family_or_a_restart(built, restart):
    """Start Over in Save 1, then a new family in Save 2 (or the game closed), then Save 1's new family: Save 1's
    new log opens with its Start Over record, dated when it happened; Save 2's has none."""
    w = family(built)
    w.start_over()
    stamp_record = w.history(1).split("\r\n", 1)[1]
    if restart:
        w = _restarted(built, w)
    else:
        _new_family_in(w, 2, "Fay")
        assert w.headings(2) == [STAMP + "Generation 1"]
    _new_family_in(w, 1, "Nia")
    assert w.headings(1) == [STAMP + "Start Over 1", STAMP + "Generation 1"]
    assert w.history(1).split("\r\n", 1)[1].startswith(stamp_record)
    assert "  How: Founder (adopted and started the family)\n" in find(w, "Generation 1", slot=1)


def test_a_new_family_after_a_full_family_still_starts_a_new_log(built):
    """Only a log whose last family record is Evict Family is continued: a slot whose family began (Generation) and
    then got a brand-new founder (the game's own Delete Family, then a new game) is wiped as before."""
    w = family(built)
    w.reset_tree()
    w.start_family(3, "Nia", 1, 30)
    assert w.headings() == [STAMP + "Generation 1"]
    assert "  Name: Nia\n" in find(w, "Generation 1")


def test_a_grandparents_death_has_the_grandparent_role(built):
    # The end-to-end check: a grandparent's death read "Family role: (not in the Family Tree)".
    w = family(built)
    w.set_villager(2, "Kid", 1, years=20, career=5)
    w.e.call(ADD_OFFSPRING, (w.villager(2),), ecx=L.FAMILY_TREE)
    w.next_generation(2, 0)
    assert w.generations() == 2
    w.die(0, cause=2)
    assert "  Family role: Grandparent\n" in find(w, "Death 1")


def test_a_child_seven_to_twenty_eight_has_the_child_role(built):
    """Up to 28 Children keeps children 7..28 out of the record; vf1kids.dll's VF1Kids_IsExtraChild names them."""
    asked = []

    def kids(w):
        w.e.modules["vf1kids.dll"] = 0x6F000000

        def is_extra(emu):
            name = emu.read(emu.arg(2), 26).split(b"\0", 1)[0]
            asked.append((emu.arg(0), emu.arg(1), name))
            return (1 if (emu.arg(0), name) == (9, b"Sev") else 0), 0
        w.e.dyn_procs["VF1Kids_IsExtraChild"] = is_extra
    w = family(built, before_install=kids)
    w.set_villager(9, "Sev", 0, years=8, career=-1)
    w.die(9, cause=0)
    assert "  Family role: Child\n" in find(w, "Death 1")
    assert (9, 0, b"Sev") in asked
    w.set_villager(10, "Out", 1, years=40, career=-1)
    w.die(10, cause=2)
    assert "  Family role: (not in the Family Tree)\n" in find(w, "Death 2")


def test_records_roll_into_the_next_file_after_2000(built):
    w = family(built)
    path = w.root() + "\\Logs\\Family History\\Family History 1.txt"
    w.fs.write(path, ("Family: Hopkins (Save 1)\r\n" + (STAMP + "Note 1\r\n  x\r\n\r\n") * 1999).encode())
    w.event(4, 0)
    w.event(4, 1)
    assert len(w.records()) == 2000 and w.headings()[-1] == STAMP + "Arrived 1"
    assert w.headings(n=2) == [STAMP + "Arrived 2"] and w.history(n=2).startswith("Family: Hopkins (Save 1)\r\n")


def test_records_go_to_the_current_slot(built):
    w = family(built)
    w.set_slot(3)
    w.event(4, 1)
    assert w.headings(slot=3) == [STAMP + "Arrived 1"]


# ------------------------------------------------------------------ the counters kept in memory
HISTORY = "\\Logs\\Family History\\Family History {}.txt"
LONG_KIND = "A record kind far longer than any the log keeps in memory"
ARRIVED_HIGH = max((i * 7919) % 900 + 1 for i in range(1981) if i % 5 == 2)      # the Arrived in _old_log(1985)


def _history_reads(w):
    """Counts the DLL's opens of a Family History file for reading (the whole-log reads the counters replace)."""
    reads = [0]
    create = w.e.imports["CreateFileA"]

    def counted(e):
        if "family history" in e.cstr(e.arg(0)).lower() and e.arg(4) == 3:     # OPEN_EXISTING: ReadWhole
            reads[0] += 1
        return create(e)
    w.e.imports["CreateFileA"] = counted
    return reads


def _old_log(records):
    """A log an earlier session wrote: numbers out of order, headings NextNumber does not count, a long kind."""
    kinds = ("Note", "Achievement unlocked", "Arrived", "Left Home", LONG_KIND)
    out = ["Family: Hopkins (Save 1)\r\n"]
    for i in range(records - 4):
        kind = kinds[i % len(kinds)]
        out.append(f"{STAMP}{kind} {(i * 7919) % 900 + 1}\r\n  x\r\n\r\n")
    out.append(f"{STAMP}Note 950 and more\r\n  x\r\n\r\n")             # not "Note <n>": not counted
    out.append(f"{STAMP}Note 0960\r\n  x\r\n\r\n")                     # counted as 960
    out.append(f"[backfilled, no date] Achievement unlocked 970\r\n  x\r\n\r\n")
    out.append(f"{STAMP}Notes 990\r\n  x\r\n\r\n")                     # another kind
    return "".join(out).encode()


def _some_records(w, count, before_each=None, start=0):
    for i in range(start, start + count):
        if before_each:
            before_each(w)
        k = i % 5
        if k == 0:
            w.patcher_record("Note", -1, f"Line {i}\n")
        elif k == 1:
            w.patcher_record("Achievement unlocked", -1, f"Patcher achievement: {i}\n")
        elif k == 2:
            w.event(4, 1)                                                   # Arrived
        elif k == 3:
            w.patcher_record(LONG_KIND[:47], -1, "x\n")                      # the longest kind a record takes
        else:
            w.patcher_record("Brand new kind", -1, "x\n")


def _log_files(w):
    return {f: w.fs.files[f] for f in w.fs.under(w.root() + "\\Logs\\Family History")}


def test_the_counters_kept_in_memory_write_the_same_log_as_reading_every_file(built):
    """A log near the 2000-record rollover: 30 records with the counters kept in memory, and the same 30 with every
    file read again before each one (another program touches the files), are the same bytes: the same numbers, the
    same rollover into "Family History 2.txt", the same text. Kept in memory, no record reads the files again."""
    logs = {}
    for fresh in (False, True):
        w = family(built)
        path = w.root() + HISTORY.format(1)
        w.fs.write(path, _old_log(1985))
        reads = _history_reads(w)

        def touch_all(w):
            for f in list(_log_files(w)):
                w.fs.touch(f)
        _some_records(w, 1, touch_all if fresh else None)
        first = reads[0]
        _some_records(w, 29, touch_all if fresh else None, start=1)
        if fresh:
            assert reads[0] - first >= 29                       # every record read the files again
        else:
            assert first >= 1 and reads[0] == first             # the first record read the files; none since
        logs[fresh] = _log_files(w)
        assert len(w.records(n=1)) == 2000 and len(w.records(n=2)) == 15
        heads = [h.split("] ", 1)[1] for h in w.headings(n=1)[-15:] + w.headings(n=2)]
        assert heads[:5] == ["Note 961", "Achievement unlocked 971", f"Arrived {ARRIVED_HIGH + 1}",
                             LONG_KIND[:47] + " 1", "Brand new kind 1"]
        assert heads[-5:] == ["Note 966", "Achievement unlocked 976", f"Arrived {ARRIVED_HIGH + 6}",
                              LONG_KIND[:47] + " 6", "Brand new kind 6"]
    assert logs[False] == logs[True]


def test_the_counters_read_the_files_again_when_anything_else_changed_them(built):
    w = family(built)
    reads = _history_reads(w)
    one, two = w.root() + HISTORY.format(1), w.root() + HISTORY.format(2)
    w.patcher_record("Note", -1, "x\n")
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 2")
    # another program appends a record to the newest file
    w.fs.write(one, w.fs.read(one) + f"{STAMP}Note 50\r\n  x\r\n\r\n".encode())
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 51")
    # an older file changed to the same size (only its last-write time says so)
    w.fs.write(two, f"{STAMP}Note 60\r\n  x\r\n\r\n".encode())     # a newer file appears: records go there
    w.patcher_record("Note", -1, "x\n")
    assert w.headings(n=2)[-1].endswith("] Note 61")
    w.fs.write(one, w.fs.read(one).replace(b"Note 50\r\n", b"Note 90\r\n"))
    w.patcher_record("Note", -1, "x\n")
    assert w.headings(n=2)[-1].endswith("] Note 91")
    # the newest file is removed: records go back to the first
    w.fs.files.pop(w.fs.key(two))
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 91")
    # a failed write: nothing is written and nothing counted; the next record reads the files again
    w.fs.locked.add(w.fs.key(one))
    w.patcher_record("Note", -1, "x\n")
    w.fs.locked.clear()
    assert w.headings()[-1].endswith("] Note 91")
    before = reads[0]
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 92") and reads[0] > before
    # another slot has its own log and numbers; back in this slot the numbers go on
    w.set_slot(2)
    w.patcher_record("Note", -1, "x\n")
    assert w.headings(slot=2)[-1].endswith("] Note 1")
    w.set_slot(1)
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 93")
    # a load reads the files again, even unchanged
    before = reads[0]
    assert w.load() == 1
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 94") and reads[0] > before
    # and a record right after the cached ones reads nothing
    before = reads[0]
    w.patcher_record("Note", -1, "x\n")
    assert w.headings()[-1].endswith("] Note 95") and reads[0] == before


# ------------------------------------------------------------------ the Random Events
def house(built):
    w = family(built)
    for slot, name, sex, years in ((2, "Kid", 0, 10), (3, "Tot", 1, 3)):
        w.set_villager(slot, name, sex, years=years, career=-1)
        w.e.call(ADD_OFFSPRING, (w.villager(slot),), ecx=L.FAMILY_TREE)
    return w


def test_the_little_visitor_names_the_child_who_joined(built):
    w = house(built)
    w.visitor_names.append("Wren")
    assert w.pop_up(49) == [49]
    assert find(w, "Random Event 1") == body(STAMP + "Random Event 1", "  Popup Event: The Little Visitor", "  Choice: A",
                                             "  Generation: 1")
    arrived = find(w, "Arrived 1")
    assert "  Name: Wren\n  Age at arrival: 3\n" in arrived
    assert "  How: Adopted (Popup Event: The Little Visitor)\n  Family role: Child\n" in arrived


def test_the_talent_scout_names_the_child_who_left(built):
    w = house(built)
    assert w.pop_up(58) == [58]
    left = find(w, "Left Home 1")
    assert "  What happened: Left home with The Talent Scout (Popup Event)\n" in left
    assert "  Name: Kid\n" in left or "  Name: Tot\n" in left


def test_every_event_that_can_fire_is_logged_by_its_own_title(built):
    """Each Random Event the test house can fire, from the main scene's own branch: the record names the title the
    dialog shows (the executable's text for GetTitle), as an Email Event or a Popup Event as the registry says.
    The ones whose CanFire is false in this house are checked by their title alone."""
    events = registry()
    assert len(events) == 71
    w = house(built)
    fired, never = set(), set()
    for n, (title, email) in sorted(events.items()):
        ev = w.event_object(n)
        assert w.is_email(ev) == email, n
        assert w.exe.string_record(w.title_id(ev))[1] == title, n           # the shown title is the registry's
        before = len(w.records())
        try:
            shown = w.email(n) if email else w.pop_up(n)
        except Exception as exc:                                           # CanFire false in this house
            assert "cannot fire here" in str(exc), (n, exc)
            continue
        if not shown:
            # Picked, but the dialog is never shown: a choice event with no villager to act on (the constructor's
            # 0x41AAE1..0x41AAF1 leaves +0x4C at 0); stock Landscaping and Housekeeping are such. Nothing logged.
            assert w.has_choices(ev) and not w.e.r32(ev + 4) and len(w.records()) == before, n
            never.add(n)
            continue
        assert shown == [n]
        event = next(r for r in w.records()[before:] if "] Random Event " in r.split("\n", 1)[0])
        assert event.split("\n")[1] == f"  {'Email Event' if email else 'Popup Event'}: {title}", (n, event)
        fired.add(n)
    assert never == {60, 61} and len(fired) >= 59, sorted(set(events) - fired)


# ------------------------------------------------------------------ what a Random Event changed, and careers
FOOD = L.FOOD


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def test_a_random_events_effects_are_its_records_effect_lines(built):
    # The School Fund-raiser's own ImpactGame (the REAL code) takes money and fills the fridge: both are on its record.
    w = house(built)
    money, food = int(w.money()), s32(w.e.r32(FOOD))
    assert w.pop_up(71) == [71]
    money2, food2 = int(w.money()), s32(w.e.r32(FOOD))
    assert money2 != money and food2 != food
    assert find(w, "Random Event 1") == body(
        STAMP + "Random Event 1", "  Popup Event: The School Fund-raiser", "  Choice: A",
        f"  Effect: Money: ${money} -> ${money2}", f"  Effect: Food: {food} -> {food2}", "  Generation: 1")


def test_a_family_members_values_an_event_changed_are_effect_lines(built):
    from unicorn import UC_HOOK_CODE
    w = house(built)
    w.set_values(0, happiness=40)

    def happier(uc, address, size, user):                    # the event's ImpactGame raises Ann's happiness
        w.set_values(0, happiness=55)
    w.e.uc.hook_add(UC_HOOK_CODE, happier, begin=L.FUNCTIONS["IE_DIALOG_HANDLER"], end=L.FUNCTIONS["IE_DIALOG_HANDLER"])
    assert w.pop_up(55) == [55]
    assert "  Effect: Ann: Happiness 40 -> 55\n" in find(w, "Random Event 1")


def test_a_career_an_event_changed_is_a_career_changed_record_naming_the_event(built):
    w = house(built)
    w.physiology()                                            # the careers as they are
    assert w.pop_up(65) == [65]                               # Professional Career Training: Bob's next level
    assert "career:" not in find(w, "Random Event 1"), "the career is its own record"
    assert find(w, "Career changed 1") == body(
        STAMP + "Career changed 1", "  Name: Bob", "  Age: 27", "  Sex: Male", "  Head: 7", "  Body: 8",
        "  Old career: Soup Taster, Beginner", "  New career: Soup Taster, Novice",
        "  How: Popup Event: Professional Career Training", "  Generation: 1")


def test_an_event_that_changed_nothing_says_no_effect(built):
    # The Water Pressure Surge's choice A, through its REAL ImpactGame in this house: no money, food, value, career
    # or household change, so the record says "(no effect)" (the owner's rule for every outcome that did nothing).
    w = house(built)
    w.physiology()                                            # the careers as they are
    before = len(w.headings())
    assert w.pop_up(64) == [64]
    assert find(w, "Random Event 1") == body(STAMP + "Random Event 1", "  Popup Event: The Water Pressure Surge",
                                             "  Choice: A", "  Effect: (no effect)", "  Generation: 1")
    assert len(w.headings()) == before + 1, "nothing else written"


def test_an_event_whose_only_change_is_a_career_or_a_newcomer_has_no_no_effect_line(built):
    w = house(built)
    w.physiology()
    assert w.pop_up(69) == [69]                               # The Career Change Counselor: only Ann's career changes
    assert find(w, "Random Event 1") == body(STAMP + "Random Event 1", "  Popup Event: The Career Change Counselor",
                                             "  Choice: A", "  Generation: 1"), "the Career changed record is the effect"
    assert "  How: Popup Event: The Career Change Counselor\n" in find(w, "Career changed 1")
    w2 = house(built)
    w2.visitor_names.append("Wren")
    assert w2.pop_up(49) == [49]                              # The Little Visitor: the Arrived record is the effect
    assert "(no effect)" not in find(w2, "Random Event 1")


# What each stock event's dialog code can write, for every event and choice that the test house can show with no
# money, food, value, career or household change (vanilla disassembly of the result text +0x2C, the choice +0x38 and
# ImpactGame +0x30 / +0x34; "A" is also an event with no choices). "(no effect)" is written only for the NO_EFFECT
# ones: their code can change nothing but the money, the food or the event's own amount (+8).
WRITES = {
    (3, "A"): "a chosen villager's animation and thought (0x48C910, 0x48DDA0, 0x48DE50, 0x48CAF0), then the money "
              "(unproven: excluded)",
    (5, "A"): "as 3, and the event's own amount (excluded)",
    (6, "A"): "as 3 (excluded)",
    (7, "A"): "a villager's animation and AdvanceCareer 0x48F590: career progress (+0x2B74), not only the level (excluded)",
    (9, "A"): "a villager's career progress +0x2B74 = 0, animation (excluded)",
    (10, "A"): "as 3, without 0x48CAF0 (excluded)", (11, "A"): "as 3 (excluded)",
    **{(n, "A"): "nothing: ImpactGame is a plain ret" for n in range(12, 19)},
    (19, "A"): "a collectible (0x414A20) (excluded)",
    (20, "A"): "the weather (0x4921B0, 0x492280) (excluded)",
    (21, "A"): "a hammock for the house (0x423660 +0xEC) and every villager's animation (excluded)",
    **{(n, "A"): "the money: AdjustMoney(+amount)" for n in (22, 23, 24, 27, 34, 45)},
    **{(n, "A"): "the money: AdjustMoney(-amount)" for n in (28, 29, 30, 36, 46)},
    (31, "A"): "as 3 (excluded)", (32, "A"): "as 3 (excluded)", (33, "A"): "as 3, without 0x48CAF0 (excluded)",
    (35, "A"): "as 3, without 0x48CAF0 (excluded)",
    (40, "A"): "an illness for each family member (+0x2B36, 0x48FD80) (excluded)",
    (41, "A"): "every villager's animation 0x76 (0x48AB50, villager +0x13590) (excluded)",
    (47, "A"): "trash in the yard (0x413D40, 0x501858 table) (excluded)",
    (48, "A"): "the lawn (0x413DC0, 0x501858 table) (excluded)",
    (49, "B"): "nothing: a plain ret", (50, "B"): "nothing: a plain ret",
    (51, "A"): "an item (0x4973E0 on 0x8958E8) (excluded)", (51, "B"): "nothing: a plain ret",
    (52, "A"): "an item (0x4973E0 on 0x8958E8) (excluded)", (52, "B"): "nothing: a plain ret",
    (53, "A"): "an item (0x4973E0 on 0x8958E8) (excluded)", (53, "B"): "nothing: a plain ret",
    (54, "A"): "the food: food -= food / 3", (54, "B"): "nothing: a plain ret",
    (55, "B"): "nothing: a plain ret",
    (56, "B"): "nothing: a plain ret",
    (57, "A"): "a house flag (0x423660 +0x3C) and the money (excluded)",
    (58, "B"): "the event's own amount (the result text): nothing else",
    (59, "B"): "nothing: a plain ret",
    (62, "B"): "nothing: a plain ret",
    (64, "A"): "nothing: a plain ret", (64, "B"): "five house things through 0x4938C0 on 0x8752F0 (excluded)",
    (65, "B"): "nothing: a plain ret",
    (66, "B"): "nothing: a plain ret",
    (67, "A"): "three house things through 0x4938C0 on 0x8752F0 (excluded)", (67, "B"): "nothing: a plain ret",
    (68, "B"): "0x4938C0 on 0x8752F0 and an illness (+0x2B32, 0x48FD80) (excluded)",
    (69, "B"): "nothing: a plain ret",
    (70, "B"): "the event's own amount (the choice +0x38): nothing else",
    (71, "B"): "nothing: a plain ret",
}
# Every event and choice whose code can change only the money, the food or its own amount, whether or not this
# house shows it (55 A, 59 A, 66 A, 71 A always change the money: they never say it, but they could).
NO_EFFECT = {(n, "A") for n in (*range(12, 19), 22, 23, 24, 27, 28, 29, 30, 34, 36, 45, 46, 54, 55, 59, 64, 66, 71)} | \
            {(n, "B") for n in (49, 50, 51, 52, 53, 54, 55, 56, 58, 59, 62, 65, 66, 67, 69, 70, 71)}


def test_the_no_effect_table_is_the_dlls():
    src = (SRC / "vf1logs.cpp").read_text(encoding="utf-8")
    table = src[src.index("kNoEffect[72] = {"):]
    table = re.sub(r"//[^\n]*|/\*.*?\*/", "", table[table.index("{") + 1:table.index("};")], flags=re.S)
    bits = [int(x) for x in table.replace("\n", " ").split(",") if x.strip()]
    assert len(bits) == 72
    dll = {(n, c) for n, b in enumerate(bits) for c, bit in (("A", 1), ("B", 2)) if b & bit}
    assert dll == NO_EFFECT
    assert {k for k, v in WRITES.items() if "excluded" not in v} <= NO_EFFECT
    assert not {k for k, v in WRITES.items() if "excluded" in v} & NO_EFFECT


def test_the_dialog_code_of_each_no_effect_event_is_what_was_read():
    """Each NO_EFFECT event's result text, choice and ImpactGame are the functions read in the disassembly."""
    exe = L.Exe(vanilla_exe().read_bytes())

    def u32(va):
        return struct.unpack("<I", exe.read(va, 4))[0]
    rows = list(csv.reader(REGISTRY.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    vtables = {int(r[0]): int(r[1], 16) for r in rows}
    ret4, ret, money_up, money_down, no_text = 0x4355C0, 0x44CDA0, 0x418430, 0x4180B0, 0x4173B0
    want = {n: (ret, ret4) for n in range(12, 19)}
    want.update({n: (money_up, ret4) for n in (22, 23, 24, 27, 34, 45)})
    want.update({n: (money_down, ret4) for n in (28, 29, 30, 36, 46)})
    for n, (impact, choice_fn) in want.items():
        vt = vtables[n]
        assert (u32(vt + 0x34), u32(vt + 0x38), u32(vt + 0x2C)) == (impact, choice_fn, no_text), n
    # event: (ImpactGame(choice), the result text); the choice +0x38 is a plain ret but for 70 (its own amount)
    impact_choice = {49: (0x418800, 0x4187E0), 50: (0x4188B0, 0x418890), 51: (0x418990, 0x418970),
                     52: (0x418A30, 0x418A10), 53: (0x418AD0, 0x418AB0), 54: (0x418B70, 0x418B50),
                     55: (0x418CA0, 0x418C30), 56: (0x418D90, 0x418D70), 58: (0x418F30, 0x418F10),
                     59: (0x419030, 0x418FE0), 62: (0x419230, 0x419210), 64: (0x419510, 0x4194F0),
                     65: (0x419650, 0x419630), 66: (0x419780, 0x419760), 67: (0x419840, 0x419820),
                     69: (0x419A20, 0x419A00), 70: (0x419B00, 0x419AB0), 71: (0x419C60, 0x419C40)}
    for n, (impact, text) in impact_choice.items():
        vt = vtables[n]
        assert (u32(vt + 0x30), u32(vt + 0x2C), u32(vt + 0x38)) == (impact, text, 0x419AD0 if n == 70 else ret4), n
    # the plain rets: each "nothing" choice's branch is a ret at once (cmp [esp+4], 0 / jne <ret 4>, or ret 4)
    assert exe.read(ret4, 3) == b"\xC2\x04\x00" and exe.read(ret, 1) == b"\xC3"


def test_no_effect_is_only_said_for_an_event_whose_code_changes_nothing_else(built):
    """Every stock event and choice the test house can show, through its REAL code: "(no effect)" only for NO_EFFECT,
    and for each of those, no byte outside the money, the food, the event's own amount and the chooser's "shown"
    flag changed while its dialog was up."""
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    import kids_emu
    said, ran = set(), set()
    for n, (title, email) in sorted(registry().items()):
        for choice in "AB":
            w = house(built)
            w.physiology()
            ev = w.event_object(n)
            if choice == "B" and not w.has_choices(ev):
                continue
            w.choose(choice)
            e, state = w.e, {"on": False, "dialog": 0, "old": {}}
            dll = (kids_emu.DLL_BASE, kids_emu.DLL_BASE + e.dll.OPTIONAL_HEADER.SizeOfImage)

            def on(uc, address, size, user, state=state, e=e):
                state["on"], state["dialog"] = True, e.reg(kids_emu.UC_X86_REG_ECX)

            def off(uc, address, size, user, state=state):
                state["on"] = False

            def write(uc, access, address, size, value, user, state=state, e=e, dll=dll):
                d = state["dialog"]
                if state["on"] and not kids_emu.STACK_BASE <= address < kids_emu.STACK_BASE + kids_emu.STACK_SIZE and \
                        not kids_emu.TEB_BASE <= address < kids_emu.TEB_BASE + 0x1000 and \
                        not dll[0] <= address < dll[1] and not d <= address < d + 0x86C:
                    for k in range(size):
                        state["old"].setdefault(address + k, e.read(address + k, 1)[0])
            e.uc.hook_add(UC_HOOK_CODE, on, begin=L.FUNCTIONS["IE_DIALOG_HANDLER"], end=L.FUNCTIONS["IE_DIALOG_HANDLER"])
            e.uc.hook_add(UC_HOOK_CODE, off, begin=0x41B2CA, end=0x41B2CA)      # DoModal has returned to the chooser
            e.uc.hook_add(UC_HOOK_MEM_WRITE, write)
            try:
                shown = w.email(n) if email else w.pop_up(n)
            except Exception as exc:                                       # CanFire false in this house
                assert "cannot fire here" in str(exc), (n, exc)
                continue
            if not shown:
                continue
            ran.add((n, choice))
            record = find(w, "Random Event 1")
            if "(no effect)" in record:
                said.add((n, choice))
            if (n, choice) in NO_EFFECT:
                allowed = {*range(L.MONEY, L.MONEY + 4), *range(L.FOOD, L.FOOD + 4), *range(ev + 8, ev + 12)}
                changed = {a for a, old in state["old"].items() if e.read(a, 1)[0] != old and a not in allowed}
                assert not changed, (n, choice, sorted(hex(a) for a in changed))
    assert said <= NO_EFFECT, sorted(said - NO_EFFECT)
    # every table row ran here and changed none of the compared things: "(no effect)" exactly for the NO_EFFECT ones
    assert set(WRITES) <= ran, sorted(set(WRITES) - ran)
    assert {k for k in WRITES if k in NO_EFFECT} == said & set(WRITES)
    assert said <= set(WRITES), sorted(said - set(WRITES))
    assert (36, "A") in said and (41, "A") not in said


def test_a_career_the_game_changed_is_one_record_after_the_physiology_pass(built):
    w = family(built)
    w.set_career(1, 5, 2)
    w.physiology()                                            # first seen: nothing written
    assert not [h for h in w.headings() if "Career" in h]
    w.physiology()
    assert not [h for h in w.headings() if "Career" in h], "nothing changed: nothing written"
    w.set_career(1, 5, 3)
    w.physiology()
    w.physiology()
    assert find(w, "Career changed 1") == body(
        STAMP + "Career changed 1", "  Name: Bob", "  Age: 27", "  Sex: Male", "  Head: 7", "  Body: 8",
        "  Old career: Soup Taster, Apprentice", "  New career: Soup Taster, Licensed", "  Generation: 1")
    assert sum("Career changed" in h for h in w.headings()) == 1


def test_a_career_is_not_logged_when_a_save_is_loaded(built):
    w = family(built)
    w.physiology()
    w.set_career(1, 9, 4)
    w.load()                                                  # what the save holds is where the careers start
    w.physiology()
    assert not [h for h in w.headings() if "Career" in h]


# ------------------------------------------------------------------ vf1fun's own records
ANN_VALUES = [26 * 20, 90, 50, 60, 70]


def test_values_changed_lists_only_what_changed(built):
    w = family(built)
    w.values(0, "Set exact values", ANN_VALUES, [30 * 20 + 7, 90, 80, 60, 20])
    assert find(w, "Values changed 1") == body(
        STAMP + "Values changed 1", "  Name: Ann", "  Age: 26 -> 30", "  Happiness: 50 -> 80", "  Fed: 70 -> 20",
        "  How: Set exact values", "  Generation: 1")
    w.values(0, "Set exact values", ANN_VALUES, list(ANN_VALUES))
    w.values(0, "Set exact values", ANN_VALUES, [26 * 20 + 19] + ANN_VALUES[1:])     # the same age in years
    assert sum("Values changed" in h for h in w.headings()) == 1, "nothing changed: nothing written"


def test_a_paid_service_has_its_price_and_the_career_it_changed(built):
    w = family(built)
    w.physiology()                                            # the careers as they are
    w.set_career(1, 5, 4)                                     # Advanced Career Training
    w.values(1, "Advanced Career Training", ANN_VALUES, ANN_VALUES, "Cost: $750\n")
    assert find(w, "Values changed 1") == body(
        STAMP + "Values changed 1", "  Name: Bob", "  Old career: Soup Taster, Beginner",
        "  New career: Soup Taster, Practiced", "  Cost: $750", "  How: Advanced Career Training", "  Generation: 1")
    w.physiology()
    assert not [h for h in w.headings() if "Career changed" in h], "the career is on the service's record only"


def test_a_health_of_zero_set_by_the_patcher_says_how_on_the_death(built):
    w = family(built)
    w.set_values(0, health=0)
    w.values(0, "Set exact values", ANN_VALUES, [ANN_VALUES[0], 0] + ANN_VALUES[2:])
    w.die(0, cause=2)
    assert "  Health: 90 -> 0\n" in find(w, "Values changed 1")
    assert "  Cause of death: Old age\n  How: Set exact values\n" in find(w, "Death 1")
    w.set_villager(5, "Ola", 1, years=18)
    w.die(5, cause=2)
    assert "How:" not in find(w, "Death 2"), "only the death the patcher set"


def test_a_cheat_is_one_record_with_what_it_changed(built):
    w = family(built)
    w.cheat(-1, "Money and Food Cheats", "Money: $1000 -> $11000\nFood: 0 -> 100\n")
    assert find(w, "Cheat 1") == body(STAMP + "Cheat 1", "  Cheat: Money and Food Cheats", "  Money: $1000 -> $11000",
                                      "  Food: 0 -> 100", "  Generation: 1")
    w.cheat(-1, "Flea Market", "")
    w.cheat(-1, "Flea Market", None)
    assert sum("Cheat" in h for h in w.headings()) == 1, "nothing changed: nothing written"
    w.cheat(1, "Change Appearance", "Bought: Cola for $5\n")
    assert find(w, "Cheat 2") == body(STAMP + "Cheat 2", "  Name: Bob", "  Cheat: Change Appearance",
                                      "  Bought: Cola for $5", "  Generation: 1")


def test_time_warp_and_a_patcher_achievement(built):
    w = family(built)
    w.time_warp(5000)
    assert find(w, "Time Warp 1") == body(STAMP + "Time Warp 1", "  Cost: $5000", "  Age units added: 61 (3 years)",
                                          "  Changed by: Time Warp", "  Generation: 1")
    w.patcher_record("Achievement unlocked", -1, "Patcher achievement: Big Family\n")
    assert find(w, "Achievement unlocked 1") == body(STAMP + "Achievement unlocked 1",
                                                     "  Patcher achievement: Big Family", "  Generation: 1")


def test_a_record_for_a_given_slot(built):
    # vf1fun time_skip.inc: the end of a time skip a load dropped, written after the load into its own slot's log
    w = family(built)
    w.patcher_record_slot(1, "Time Skip", -1, "Years asked for: 9\nYears lived: 3\nEnded: stopped early. A save was "
                                              "loaded before it was done.\n")
    assert find(w, "Time Skip 1") == body(STAMP + "Time Skip 1", "  Years asked for: 9", "  Years lived: 3",
                                          "  Ended: stopped early. A save was loaded before it was done.",
                                          "  Generation: 1")
    for slot in (2, 0, 6):                                    # another slot with no log yet, or no slot: nothing
        w.patcher_record_slot(slot, "Time Skip", -1, "Years asked for: 9\n")
    assert sum("Time Skip" in h for h in w.headings()) == 1
    assert w.history(2) is None


def test_a_record_for_another_slot_never_opens_a_file_under_this_family(built):
    # review: another slot's full log rolled into a new file headed with the family being played
    w = family(built)
    path = w.root(2) + "\\Logs\\Family History\\Family History 1.txt"
    w.fs.write(path, ("Family: Ortega (Save 2)\r\n" + (STAMP + "Note 1\r\n  x\r\n\r\n") * 2000).encode())
    w.patcher_record_slot(2, "Time Skip", -1, "Years asked for: 9\n")
    assert w.history(2, n=2).startswith("Family: Ortega (Save 2)\r\n" + STAMP + "Time Skip 1\r\n")
    assert "Hopkins" not in w.history(2, n=2)
    path3 = w.root(3) + "\\Logs\\Family History\\Family History 1.txt"   # a full file with no header: not written
    w.fs.write(path3, ((STAMP + "Note 1\r\n  x\r\n\r\n") * 2000).encode())
    w.patcher_record_slot(3, "Time Skip", -1, "Years asked for: 9\n")
    assert w.history(3, n=2) is None


def test_a_patcher_event_has_its_person_choices_effects_and_cost(built):
    w = family(built)
    w.random_event_ex(2, "A Day at the Fair", "A, then B", 1, "Bob is happier. (+10 happiness)\n(no effect)\n", 200)
    assert find(w, "Random Event 1") == body(
        STAMP + "Random Event 1", "  Custom Event: A Day at the Fair", "  Family member: Bob", "  Choice: A, then B",
        "  Effect: Bob is happier. (+10 happiness)", "  Effect: (no effect)", "  Cost: $200", "  Generation: 1")
    cafe = "Café Letter".encode("utf-8").decode("latin-1")    # the log is UTF-8 (the test reads it byte for byte)
    w.random_event_ex(1, "Café Letter", None, -1, None, -1)
    assert find(w, "Random Event 2") == body(STAMP + "Random Event 2", f"  Email Event: {cafe}", "  Generation: 1")
    w.event(9, -1, 2000)                                      # Pick an Event names the newest event
    assert f"  Email Event: {cafe}\n" in find(w, "Pick an Event 1")


def test_a_patcher_events_career_change_names_the_event(built):
    w = family(built)
    w.physiology()
    w.set_career(0, 9, 0)
    w.random_event_ex(0, "The Job Fair", "B", 0, "Ann found a new career.\n", -1)
    assert find(w, "Career changed 1").endswith("  How: The Job Fair\n  Generation: 1")


def test_force_successful_pregnancy_says_how_on_that_conception_only(built):
    w = family(built)
    w.conception_how("Force Successful Pregnancy")
    w.conceive(rolls=[99, 99], names=["Cid"])
    assert find(w, "Conception 1").endswith("  Babies Nursing: 1\n  How: Force Successful Pregnancy\n  Generation: 1")
    w.physiology()
    w.conceive(rolls=[99, 99], names=["Dee"])
    assert "How:" not in find(w, "Conception 2")


def test_the_father_and_the_parents_are_read_back_for_the_other_companions(built):
    w = family(built)
    assert w.conception_father(0) == -1, "no conception yet"
    w.conceive(rolls=[99, 99], names=["Cid"])
    assert w.conception_father(0) == 1 and w.conception_father(1) == -1
    w.physiology()
    cid = w.spawned[0]
    assert w.is_parent_of(cid, 0) == 1 and w.is_parent_of(cid, 1) == 1
    assert w.is_parent_of(0, cid) == 0 and w.is_parent_of(1, 0) == 0 and w.is_parent_of(cid, cid) == 0
    w.e.w32(w.villager(1) + L.VILLAGER_HEAD, 9)               # not him any more (Change Appearance or a new man)
    assert w.conception_father(0) == -1
    w.set_villager(6, "Max", 0, years=7, career=-1)
    w.event(3, 6, 0, 1)                                       # Spawn Child: an Arrived record names the parents
    assert w.is_parent_of(6, 0) == 1


def test_a_first_skin_tone_is_an_appearance_changed_record(built):
    w = family(built)
    w.event(10, 1, 0, 4)
    w.save()                                                  # written at the next save (#13)
    assert find(w, "Appearance changed 1") == body(
        STAMP + "Appearance changed 1", "  Name: Bob", "  Age: 27", "  Sex: Male", "  Head: 7", "  Body: 8",
        "  Old skin tone: (none)", "  New skin tone: Light olive", "  How: First seen", "  Generation: 1")



def test_a_gender_presentation_change_has_vvs_old_and_new_lines(built):
    """VV's look_change_log.h words: "Old gender presentation: Own look" / "New gender presentation: Other sex's look"
    after the sex lines (vf1fun.dll's Gender presentation, through VF1Logs_AppearanceChangedEx); the plain export
    (Change sex, Reset to original) writes none."""
    w = family(built)

    def text(s):
        p = w.e.alloc(len(s) + 4)
        w.e.write(p, s.encode("ascii") + b"\0")
        return p

    w.export("VF1Logs_AppearanceChangedEx", 1, 7, 8, 7, 8, 0, 0, 0, 1, text("Gender presentation on"))
    w.save()                                                  # written at the next save (#13)
    assert find(w, "Appearance changed 1") == body(
        STAMP + "Appearance changed 1", "  Name: Bob", "  Old head: 7", "  Old body: 8", "  New head: 7",
        "  New body: 8", "  Old sex: Male", "  New sex: Male", "  Old gender presentation: Own look",
        "  New gender presentation: Other sex's look", "  How: Gender presentation on", "  Generation: 1")
    w.export("VF1Logs_AppearanceChangedEx", 1, 7, 8, 7, 8, 0, 0, 1, 0, text("Gender presentation off"))
    w.export("VF1Logs_AppearanceChanged", 1, 7, 8, 7, 8, 0, 1, text("Change sex"))
    w.save()
    assert "  Old gender presentation: Other sex's look\n  New gender presentation: Own look\n" in \
        find(w, "Appearance changed 2")
    third = find(w, "Appearance changed 3")
    assert "  Old sex: Male\n  New sex: Female\n  How: Change sex" in third and "gender presentation" not in third


def test_appearance_changed_is_written_at_the_next_save_as_vv(built):
    """The owner (#13): an "Appearance changed" record is written when the game next saves, as the Virtual Villagers
    patcher's (its Parentage Export holds it until the save: the game keeps the new look in the save only then, so the
    log never runs ahead of the save). It is made at the change (the looks as they were then) and written, in order,
    by the slot's next save, dated then and numbered as written, before that save's Daily changes record. A save of
    another slot leaves it waiting; the records of every other kind are written at once, as before."""
    w = family(built)
    w.set_villager(5, "Ola", 1, years=18, head=21, body=22, career=-1)
    w.event(8, 5, 5, 10)                                      # Skin Tones' Change Appearance
    p = w.e.alloc(32)
    w.e.write(p, b"Change Appearance\0")
    w.export("VF1Logs_AppearanceChanged", 1, 7, 8, 9, 8, 0, 0, p)
    w.event(5, -1, 500)                                       # Roll the Dice: written at once
    heads = [h for h in w.headings() if "Appearance changed" in h]
    assert not heads, "nothing before the save"
    assert any(h.endswith("] Roll the Dice 1") for h in w.headings())
    w.set_clock(13)
    assert w.save(2) == 1                                     # another slot's save: still waiting
    assert not [h for h in w.headings() if "Appearance changed" in h]
    w.set_clock(14)
    assert w.save() == 1
    later = STAMP.replace("12:34:56", "14:00:00")
    assert [h for h in w.headings() if "Appearance changed" in h] == [later + "Appearance changed 1",
                                                                      later + "Appearance changed 2"]
    assert w.headings().index(later + "Appearance changed 1") > w.headings().index(STAMP + "Roll the Dice 1")
    assert "  Name: Ola\n" in find(w, "Appearance changed 1") and "  New skin tone: Ebony\n" in \
        find(w, "Appearance changed 1")
    assert "  Name: Bob\n  Old head: 7\n  Old body: 8\n  New head: 9\n" in find(w, "Appearance changed 2")
    w.set_clock(15)
    w.save()
    assert len([h for h in w.headings() if "Appearance changed" in h]) == 2, "never twice"


def test_a_waiting_appearance_record_goes_with_start_over(built):
    """Start Over clears the earlier family's history: a look change it never saved goes with it, not into the next
    family's log."""
    w = family(built)
    w.event(8, 1, 5, 10)
    w.start_over()
    w.save()
    assert "Appearance changed" not in w.history()

def test_vf1fun_tells_the_log_what_each_player_action_changed():
    fun = ROOT / "native" / "vf1fun"
    src = {p.name: p.read_text(encoding="utf-8") for p in fun.glob("*.inc")}
    src["vf1fun.cpp"] = (fun / "vf1fun.cpp").read_text(encoding="utf-8")
    calls = {
        "vf1fun.cpp": ('LogCheat(-1, LOG_EN(L"Money and Food Cheats"), lines);', 'LOG_EN("Change Appearance")',
                       'LOG_EN(L"Set Age to 18")', 'LogCheat(-1, LOG_EN(L"Flea Market"), lines);',
                       '"VF1Logs_ValuesEx"', '"VF1Logs_Cheat"', '"VF1Logs_TimeWarp"', '"VF1Logs_Record"',
                       '"VF1Logs_ConceptionHow"', '"VF1Logs_AppearanceChanged"',
                       '"VF1Logs_AppearanceChangedEx"'),
        "story_page.inc": ('LogValues(who, LOG_EN(L"Set exact values"), before);',),
        "services.inc": ("LogsTimeWarp(price, 61);", "LogValues(who, LOG_EN(kServices[item].name), before, cost);"),
        "pages.inc": ('LOG_EN(L"Store, Achievement and Collection Cheats")', 'LOG_EN(L"House and Yard")',
                      'LOG_EN(L"Special Upgrades")'),
        "owned_upgrades.inc": ('LogCheat(-1, LOG_EN(L"Owned Upgrades"), log);',),
        "patcher_achievements.inc": ('LogsRecord(LOG_EN(L"Achievement unlocked"), -1, lines);',),
        "family.inc": ('LogsConceptionHow(LOG_EN(L"Force Successful Pregnancy"));',),
        "appearance_page.inc": ('LogLook(who, oldHead, oldBody, LOG_EN("Change Appearance"));',),
        "looks_page.inc": ('LOG_EN("Gender presentation on")',
                           "LogsLookEx(who, head, body, head, body, sex, sex, before, on, how);"),
        "custom_events.inc": ('"VF1Logs_RandomEventEx"', "CeLogEvent(CE_LOG_CUSTOM, ev.title, person, cost);"),
        "more_events.inc": ('"VF1Logs_IsParentOf"',),
    }
    for name, wanted in calls.items():
        for call in wanted:
            assert call in src[name], (name, call)
    # the set values are read before they are written, so the record has the old and the new
    story = src["story_page.inc"]
    assert story.index("LogSnapOf(") < story.index('LogValues(who, LOG_EN(L"Set exact values")')
    # Force Successful Pregnancy is said just before the game's own Impregnate runs (the log writes the Conception
    # record after that call returns, so either companion may be the outer one)
    fam = src["family.inc"]
    said = fam.index('LogsConceptionHow(LOG_EN(L"Force Successful Pregnancy"))')
    assert said < fam.index("bool ok = Impregnate(v, one, father, head, body, flag);", said)
    skin = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    last = (ROOT / "native" / "vf1last" / "vf1last.cpp").read_text(encoding="utf-8")
    assert '"VF1Logs_ConceptionFather"' in skin and '"VF1Logs_ConceptionFather"' in last
    assert "VF1Logs_Event" in skin


# ------------------------------------------------------------------ chaining with the other companions
def test_chains_over_another_companions_entry_jmp_and_vtable(built):
    """vf1kids.dll hooks StartNextGeneration at its entry with a 5-byte jmp; vf1fun.dll replaces the Load vtable
    slot. Both are kept and called."""
    hits = []

    def companions(w):
        e = w.e
        va, steal = L.FUNCTIONS["FT_START_NEXT_GEN"], 6
        stub = e.fake_code(e.read(va, steal) + b"\xE9" + b"\0" * 4)
        e.w32(stub + steal + 1, (va + steal) - (stub + steal + 5))
        head = e.fake_code(b"\x90\xE9" + b"\0" * 4)
        e.w32(head + 2, stub - (head + 6))
        e.uc.hook_add(1 << 2, lambda uc, a, s, u: hits.append("kids"), begin=head, end=head)
        e.write(va, b"\xE9" + struct.pack("<i", head - (va + 5)))
        h = e.fake_code(b"\x90\xE9" + b"\0" * 4)
        e.w32(h + 2, L.FUNCTIONS["GS_LOAD"] - (h + 6))
        e.uc.hook_add(1 << 2, lambda uc, a, s, u: hits.append("fun"), begin=h, end=h)
        e.w32(L.GS_VTABLE_LOAD, h)
        w.code_before = w._code()
    w = world(built, before_install=companions)
    assert w.installed == 1
    w.start_family(0, "Ann", 1, 26)
    w.load()
    assert hits == ["kids", "fun"] and w.loads == [1] and w.headings() == [STAMP + "Generation 1"]


# ------------------------------------------------------------------ Daily changes (the Virtual Villagers patcher's)
DAY = 86400
DAILY_FILE = "\\Daily Changes\\Daily Changes.dat"
DLL_FOLDER = "C:\\Game\\Virtual Families 1 Patcher Files"   # history_scenarios.DLL_PATH's folder


def daily(w):
    return [r for r in w.records() if "] Daily changes " in r.split("\n", 1)[0]]


def day_family(built, base=None):
    """A family whose days began at a save (12:00), on game day 1."""
    w = (base or family)(built)
    w.game_seconds = DAY + 100
    w.set_clock(12)
    w.physiology()
    assert w.save() == 1 and w.saves == [1]
    assert w.fs.read(w.root() + DAILY_FILE) is not None and not daily(w)
    return w


def test_daily_changes_one_record_a_game_day_for_who_changed(built):
    w = day_family(built)
    w.set_values(0, health=84)
    w.set_clock(13)
    w.physiology()
    w.game_seconds = DAY + 5000                               # the same game day: nothing ends
    w.save()
    assert not daily(w)
    w.set_values(0, health=80)
    w.physiology()
    w.game_seconds = 2 * DAY + 10
    w.set_clock(14)
    w.save()                                                  # the next game day's first save ends the day
    assert daily(w) == [body(
        STAMP.replace("12:34:56", "14:00:00") + "Daily changes 1", "  Name: Ann", "  From: 2026-10-24 12:00:00",
        "  To: 2026-10-24 14:00:00", "  Age: 26", "  Sex: Female", "  Head: 3", "  Body: 4", "  Health: 90 -> 80",
        "  Changed by: Everyday life", "  Generation: 1")], "Bob's health did not change: no record"
    w.set_clock(15)
    w.save()
    assert len(daily(w)) == 1, "never twice"
    w.set_values(0, health=81)
    w.physiology()
    w.game_seconds = 3 * DAY
    w.set_clock(16)
    w.save()
    assert "  From: 2026-10-24 14:00:00\n  To: 2026-10-24 16:00:00\n" in daily(w)[1]
    assert "  Health: 80 -> 81\n" in daily(w)[1] and daily(w)[1].startswith(STAMP.replace("12:34:56", "16:00:00")
                                                                              + "Daily changes 2")


def test_daily_changes_sickness_with_its_times(built):
    w = day_family(built)
    w.set_clock(12, 30)
    w.set_sick(1, symptom=3)
    w.physiology()
    w.set_clock(13, 15, 5)
    w.set_sick(1, symptom=3, on=False)
    w.set_sick(1, infection=0)                                # still sick: a mild infection
    w.physiology()
    w.set_clock(14)
    w.set_sick(1, infection=0, on=False)
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Name: Bob\n" in rec[0]
    assert "  Became sick: 2026-10-24 12:30:00\n  Recovered: 2026-10-24 14:00:00\n  Changed by: Everyday life\n" \
        in rec[0] and "Health:" not in rec[0]


def test_daily_changes_more_than_eight_sickness_changes(built):
    w = day_family(built)
    for k in range(10):
        w.set_clock(12, k + 1)
        w.set_sick(0, on=k % 2 == 0)
        w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)[0]
    assert rec.count("  Became sick: ") == 4 and rec.count("  Recovered: ") == 4
    assert "  More sickness changes that day: 2\n" in rec


def test_daily_changes_several_game_days_are_one_record(built):
    w = day_family(built)
    w.set_values(1, health=70)
    w.physiology()
    w.game_seconds = 5 * DAY + 7                              # time away, a Time Warp: four game days at once
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  To: 2026-10-24 12:00:00\n  Game days: 4\n  Age: 27\n" in rec[0]


def test_daily_changes_a_time_skip_is_one_record(built):
    w = day_family(built)
    w.patcher_record("Time Skip", -1, "Years asked for: 30\nCost: $2000\n")
    for step in range(1, 4):                                  # its steps cross game days; the saves end none
        w.set_values(0, health=90 - step)
        w.physiology()
        w.game_seconds = (1 + step) * DAY + 50
        w.save()
    assert not daily(w)
    w.patcher_record("Time Skip", -1, "Years asked for: 30\nYears lived: 30\nEnded: finished.\n")
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Game days: 3\n" in rec[0] and "  Health: 90 -> 87\n" in rec[0]
    # a skip a load resumed: the days wait again
    w.patcher_record_slot(1, "Time Skip", -1, "Years asked for: 9\nYears lived: 3\nResumed: the time skip resumed.\n")
    w.set_values(0, health=86)
    w.physiology()
    w.game_seconds = 6 * DAY
    w.save()
    assert len(daily(w)) == 1


def test_daily_changes_leave_out_what_a_features_own_record_says(built):
    w = day_family(built)
    w.set_values(0, health=85)                                # everyday life
    w.physiology()
    w.set_values(0, health=50)                                # Set exact values, with its own record
    w.values(0, "Set exact values", [26 * 20, 85, 50, 60, 70], [26 * 20, 50, 50, 60, 70])
    w.set_values(0, health=48)                                # everyday life again
    w.physiology()
    w.set_sick(1, symptom=2)                                  # a patcher event made Bob sick and says so
    w.set_values(1, health=60)
    w.random_event_ex(0, "Food Poisoning", who=1, effects="Bob: Health 90 -> 60\nBob: Sick\n")
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)
    assert len(rec) == 1, "Bob's changes are all the event's"
    assert "  Health: 90 -> 85\n  Health: 50 -> 48\n  Changed by: Everyday life\n" in rec[0]
    assert "Became sick" not in rec[0]


def test_daily_changes_a_game_events_illness_is_the_days(built):
    from unicorn import UC_HOOK_CODE
    w = day_family(built, house)
    w.set_values(1, health=95)
    w.physiology()

    def effect(uc, address, size, user):                      # the event's ImpactGame: a symptom, and health
        w.set_sick(1, symptom=6)
        w.set_values(1, health=75)
    w.e.uc.hook_add(UC_HOOK_CODE, effect, begin=L.FUNCTIONS["IE_DIALOG_HANDLER"], end=L.FUNCTIONS["IE_DIALOG_HANDLER"])
    assert w.pop_up(55) == [55]
    assert "  Effect: Bob: Health 95 -> 75\n" in find(w, "Random Event 1")
    w.set_clock(13)
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Name: Bob\n" in rec[0]
    assert "  Health: 90 -> 95\n  Became sick: 2026-10-24 13:00:00\n" in rec[0], "the event's health is its own"


def test_daily_changes_someone_gone_and_someone_who_came(built):
    w = day_family(built)
    w.set_values(1, health=70)
    w.physiology()
    w.set_clock(12, 40)
    w.die(1, cause=2, how="body")                             # taken away: their day ends as last seen
    w.set_villager(2, "Cy", 0, years=1, health=60)
    w.physiology()
    w.set_clock(13)
    w.save()                                                  # the same game day: only the one gone
    rec = daily(w)
    assert len(rec) == 1 and "  Name: Bob\n  From: 2026-10-24 12:00:00\n  To: 2026-10-24 12:40:00 (last seen)\n" \
        in rec[0] and "  Health: 90 -> 70\n" in rec[0] and "Game days" not in rec[0]
    w.set_values(2, health=66)
    w.physiology()
    w.game_seconds = 2 * DAY
    w.set_clock(14)
    w.save()
    rec = daily(w)
    assert len(rec) == 2 and "  Name: Cy\n  From: 2026-10-24 12:40:00 (arrived)\n  To: 2026-10-24 14:00:00\n" \
        in rec[1] and "  Health: 60 -> 66\n" in rec[1]


def test_daily_changes_a_load_starts_from_the_last_save(built):
    w = day_family(built)
    w.set_values(0, health=40)                                # never saved: not counted
    w.physiology()
    w.set_values(0, health=90)
    w.load()
    w.set_clock(18)
    w.set_sick(0)                                             # the first pass after the load: the time away
    w.physiology()
    w.set_clock(19)
    w.set_sick(0, on=False)
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "Health:" not in rec[0]
    assert "  Became sick: between 2026-10-24 12:00:00 and 2026-10-24 18:00:00\n" \
           "  Recovered: 2026-10-24 19:00:00\n" in rec[0]
    w.load()                                                  # the file was kept first: never twice
    w.game_seconds = 2 * DAY + 5
    w.save()
    assert len(daily(w)) == 1


def test_daily_changes_start_over_and_another_slot_begin_again(built):
    w = day_family(built)
    w.set_values(0, health=10)
    w.set_slot(2)
    w.load(2)                                                 # another slot with no file: its days begin at its save
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    assert w.fs.read(w.root(2) + DAILY_FILE) is not None and not [h for h in w.headings(2) if "Daily" in h]
    w.start_over()
    assert w.fs.read(w.root(2) + DAILY_FILE) is None, "it went with the slot's folder"
    assert w.fs.read(w.root(1) + DAILY_FILE) is not None


def test_daily_changes_are_not_kept_when_the_save_slot_is_the_exes_own_other_code(built):
    def foreign(w):
        w.e.w32(L.GS_VTABLE_SAVE, L.FUNCTIONS["GS_LOAD"])     # code of the executable's that is not Save
    w = world(built, before_install=lambda w: (w.fs.mkdirs(DLL_FOLDER), foreign(w)))
    assert w.installed == 1 and w.status()["writes"] == 12
    assert w.e.r32(L.GS_VTABLE_SAVE) == L.FUNCTIONS["GS_LOAD"]
    assert w.fs.read(DLL_FOLDER + "\\vf1logs.log") == (b"theGameState's Save slot holds other code of the "
                                                       b"executable's: no Daily changes record (the Family "
                                                       b"History log installs without it)\r\n"), "said where"


def test_appearance_changed_is_written_at_once_when_no_save_hook_is_installed(built):
    """Without SaveHook no save would ever write a waiting record: it is written at once, never lost."""
    w = world(built, before_install=lambda w: (w.fs.mkdirs(DLL_FOLDER),
                                               w.e.w32(L.GS_VTABLE_SAVE, L.FUNCTIONS["GS_LOAD"])))
    w.start_family(0, "Ann", 1, 26)
    w.event(8, 0, 5, 10)
    assert "  Name: Ann\n" in find(w, "Appearance changed 1")


def test_daily_changes_every_part_of_a_day_with_several_features_is_real(built):
    """Each part of the day between two features' changes has the health they really had: the second feature's change
    was added to the first's result ("82 -> 78", never a value Ann had)."""
    w = day_family(built)
    now = 90

    def everyday(health):
        nonlocal now
        now = health
        w.set_values(0, health=now)
        w.physiology()

    def feature(health):
        nonlocal now
        w.set_values(0, health=health)
        w.values(0, "Set exact values", [26 * 20, now, 50, 60, 70], [26 * 20, health, 50, 60, 70])
        now = health
    everyday(85)
    feature(50)
    everyday(48)
    feature(80)
    feature(70)                                               # nothing in between: no line for it
    w.save()                                                  # the same day: kept in the file, and loaded again
    w.load()
    everyday(66)
    w.game_seconds = 2 * DAY
    w.save()
    assert [line for line in daily(w)[0].split("\n") if "Health" in line] == [
        "  Health: 90 -> 85", "  Health: 50 -> 48", "  Health: 70 -> 66"]


def test_daily_changes_reads_a_file_of_an_earlier_build(built):
    """Version 1's entries end before the parts between features: the day it holds goes on."""
    w = day_family(built)
    path = w.root() + DAILY_FILE
    data = w.fs.read(path)
    assert struct.unpack_from("<I", data, 4)[0] == 2
    count = struct.unpack_from("<I", data, 12)[0]
    size = (len(data) - 40) // count
    v1 = b"".join(data[40 + k * size:40 + (k + 1) * size - 60] for k in range(count))
    w.fs.write(path, data[:4] + struct.pack("<I", 1) + data[8:40] + v1)
    w.load()
    for slot, health in ((0, 84), (1, 83)):
        w.set_values(slot, health=health)
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)
    assert len(rec) == 2 and "  Health: 90 -> 84\n" in rec[0] and "  Health: 90 -> 83\n" in rec[1]
    assert "  From: 2026-10-24 12:00:00\n" in rec[1]


def daily_skip_flag(w, slot=None):
    """The Daily Changes file's time-skip flag (its header's sixth dword)."""
    return struct.unpack_from("<I", w.fs.read(w.root(slot) + DAILY_FILE), 20)[0]


def test_daily_changes_a_time_skip_survives_a_quit_and_a_load(built):
    """The skip is kept in the Daily Changes file the moment it begins: a load of the slot (after a quit, or a crash
    before any save) still ends no day until the skip's end record; an end record for another slot (a skip a load
    dropped) clears that slot's file."""
    w = day_family(built)
    w.patcher_record("Time Skip", -1, "Years asked for: 30\nCost: $2000\n")
    assert daily_skip_flag(w) == 1, "written at once, before any save"
    w.set_values(0, health=80)
    w.physiology()
    w.load()                                                   # the game quit mid-skip and loaded again
    w.set_values(0, health=79)
    w.physiology()
    w.game_seconds = 4 * DAY                                   # an autosave before the skip's next step
    w.save()
    assert not daily(w) and daily_skip_flag(w) == 1
    w.patcher_record("Time Skip", -1, "Years asked for: 30\nYears lived: 30\nEnded: finished.\n")
    assert daily_skip_flag(w) == 0
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Game days: 3\n" in rec[0] and "  Health: 90 -> 79\n" in rec[0]
    # slot 2's skip, ended by a record written after another slot was loaded
    w.set_slot(2)
    w.load(2)
    w.physiology()
    w.save(2)
    w.patcher_record("Time Skip", -1, "Years asked for: 9\nCost: $500\n")
    assert daily_skip_flag(w, 2) == 1
    w.set_slot(1)
    w.load(1)
    w.patcher_record_slot(2, "Time Skip", -1, "Years asked for: 9\nYears lived: 2\nEnded: stopped early.\n")
    assert daily_skip_flag(w, 2) == 0 and daily_skip_flag(w, 1) == 0


def test_daily_changes_leave_out_what_a_cheat_says(built):
    """A Cheat record's details tell what it changed: the member it names, or everyone when it names none."""
    w = day_family(built)
    w.set_values(0, health=85)                                 # everyday life
    w.physiology()
    w.set_values(0, health=100)                                # Ann's cheat
    w.cheat(0, "Max health", "Health: 85 -> 100\n")
    w.set_sick(1, symptom=1)                                   # Bob fell ill on his own ...
    w.physiology()
    w.set_sick(1, symptom=1, on=False)                         # ... and a cheat on everyone cured him
    w.set_values(1, health=100)
    w.cheat(-1, "Cure illnesses", "Bob: cured\n")
    w.physiology()
    w.game_seconds = 2 * DAY
    w.save()
    rec = daily(w)
    assert len(rec) == 2
    ann, bob = rec
    assert "  Name: Ann\n" in ann and "  Health: 90 -> 85\n" in ann and "-> 100" not in ann
    assert "  Name: Bob\n" in bob and "  Became sick: " in bob and "Recovered" not in bob and "Health" not in bob


def test_daily_changes_a_body_in_the_house_is_gone_not_health_0(built):
    """VV's daily_day_now leaves out a villager whose health is 0 or less: a family member who died is gone from the
    day as last seen alive, even while the body is still in the house."""
    w = day_family(built)
    w.set_values(1, health=30)
    w.physiology()
    w.set_clock(12, 50)
    w.set_values(1, health=0)                                  # dead, the body not yet taken away
    w.physiology()
    w.set_clock(13)
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Name: Bob\n" in rec[0]
    assert "  To: 2026-10-24 12:50:00 (last seen)\n" in rec[0] and "  Health: 90 -> 30\n" in rec[0]
    assert "-> 0\n" not in rec[0]
    w.game_seconds = 2 * DAY
    w.save()
    assert len(daily(w)) == 1, "never again while the body stays"


# ------------------------------------------------------------------ backfill on copies of real saves
def _real(name):
    import make_vf1_save_fixtures as fx
    return fx.rebuild(json.loads((FIXTURES / f"{name}.json").read_text("utf-8")))


@pytest.mark.parametrize("name", sorted(p.stem for p in FIXTURES.glob("*.json")))
def test_backfill_of_a_real_save_matches_its_family_tree(built, name):
    w = world(built)
    save = w.load_save_image(_real(name), slot=2)
    assert w.load(2) == 1
    sexes = {0: "Male", 1: "Female"}

    def peep(label, p):
        return [f"  {label}: {p.name}", f"    Sex: {sexes.get(p.sex, 'Male')}", f"    Head: {p.head}",
                f"    Body: {p.body}"] + (["    Died: yes"] if p.slot == -1 else [])
    want = []
    for g, rec in enumerate(save.family_records, 1):
        lines = [f"[backfilled, no date] Family Tree {g}"]
        if rec.parent1.used:
            lines += peep("Parent", rec.parent1)
        if rec.parent2.used:
            lines += peep("Parent (married in)", rec.parent2)
        for c in rec.children:
            if c.used:
                lines += peep("Child", c)
        if g == len(save.family_records) and rec.parent1.used and rec.parent2.used and -1 not in (rec.parent1.slot, rec.parent2.slot):
            lines.append(f"  Current spouse of {rec.parent1.name}: {rec.parent2.name}")
        lines += [f"  Generation: {g}", "  Note: Recorded afterwards (from the save's Family Tree: no dates, ages, "
                  "causes, twins or earlier spouses)"]
        want.append("\n".join(lines))
    assert want and w.records(2) == want
    assert w.history(2).startswith(f"Family: {save.family_name or '(no name)'} (Save 2)\r\n")
    assert w.status()["lastLoad"] == 2
    before = w.history(2)
    w.load(2)                                               # once: a second load adds nothing
    assert w.history(2) == before and w.status()["lastLoad"] == 1


def test_backfill_never_repeats_over_a_log_that_already_began(built):
    w = world(built)
    w.load_save_image(_real("generation6_left_home"), slot=1)
    w.fs.write(w.root() + "\\Logs\\Family History\\Family History 1.txt",
               b"Family: x (Save 1)\r\n" + STAMP.encode() + b"Note 1\r\n  x\r\n\r\n")
    w.load(1)
    assert "backfilled" not in w.history() and w.status()["lastLoad"] == 1


def test_a_slot_with_no_family_gets_no_log(built):
    w = world(built)
    w.load(4)
    assert not w.fs.files


# ===================================================================== a deep save folder
DEEP = ["test_conception_and_a_single_birth_name_both_parents", "test_backfill_of_a_real_save_matches_its_family_tree",
        "test_daily_changes_a_load_starts_from_the_last_save",
        "test_start_over_keeps_backups_and_pictures_as_vv_and_removes_the_rest"]


@pytest.mark.parametrize("name", DEEP)
def test_a_deep_save_folder_keeps_the_log(built, name, monkeypatch):
    """A save folder so deep (about 205 characters) that the game's save path stays under MAX_PATH but the slot's
    Family History log, its Daily Changes file (and its temporary file) and the files a Start Over wipes are past it
    (260): each is read, appended to, written, backfilled and wiped by its long form (native/common/long_path.h),
    exactly as in a short folder (the very tests above, run in the deep folder). Before it the slot folder did not fit
    the DLL's MAX_PATH + 64 buffers and the ANSI calls failed past MAX_PATH (ERROR_FILENAME_EXCED_RANGE): no record
    was ever written, nothing was wiped, and nothing said why."""
    import history_scenarios as scen
    from kids_emu import deep_folder
    deep = deep_folder(scen.SAVE_DIR)
    monkeypatch.setattr(scen, "SAVE_DIR", deep)
    made = []

    def deep_world(built, **kw):
        w = scen.HistoryWorld(built["exe"], built["dll"], **kw)
        made.append(w)
        return w
    monkeypatch.setattr(sys.modules[__name__], "world", deep_world)
    test = globals()[name]
    if name == "test_backfill_of_a_real_save_matches_its_family_tree":
        test(built, sorted(p.stem for p in FIXTURES.glob("*.json"))[0])
    else:
        test(built)
    assert made
    log = made[0].root(1) + "\\Logs\\Family History\\Family History 1.txt"
    assert len(deep + "\\Virtual Families1.ldw") < 260 < len(log), len(log)
    calls = []
    for w in made:
        assert not w.e.too_long, w.e.too_long                 # no ANSI call was ever given a path past its limit
        calls += [(c[0], c[1].lower() if len(c) > 1 else "") for c in w.e.long_calls]   # FindNextFileW: no path
    assert any(n == "CreateFileW" and "\\logs\\family history\\family history " in p for n, p in calls), calls
    if "daily" in name:
        assert any(n == "MoveFileExW" and p.endswith("\\daily changes\\daily changes.dat.tmp") for n, p in calls)
    if "start_over" in name:
        assert {"FindFirstFileW", "DeleteFileW", "RemoveDirectoryW"} <= {n for n, _p in calls}, calls


def test_a_short_form_is_logged_as_the_whole_name(built):
    """One character limit for every name box: with vf1text.dll (or vf1font.dll) loaded, every name the log writes
    is the whole name its VF1Text_FullName gives for a short form; without it, the name as stored."""
    whole = {"Annabella Rosa...": "Annabella Rosalind Evangeline Montclair", "Hopkins Hopkins ...": "Hopkins " * 20}

    def companion(w):
        w.e.modules["vf1text.dll"] = 0x6A000000
        out = {}

        def full_name(emu):
            stored = emu.read(emu.arg(0), 64).split(b"\0", 1)[0].decode("utf-8")
            if stored not in whole:
                return emu.arg(0), 0
            if stored not in out:
                out[stored] = emu.alloc(1300)
                emu.write(out[stored], whole[stored].encode("utf-8") + b"\0")
            return out[stored], 0
        w.e.dyn_procs["VF1Text_FullName"] = full_name
    w = world(built, before_install=companion)
    w.set_family_name("Hopkins Hopkins ...")
    w.start_family(0, "Annabella Rosa...", 1, 26)
    text = w.history()
    assert text.startswith("Family: " + "Hopkins " * 20 + " (Save 1)\r\n")
    assert "  Name: Annabella Rosalind Evangeline Montclair\r\n" in text
    plain = world(built)
    plain.start_family(0, "Annabella Rosa...", 1, 26)
    assert "  Name: Annabella Rosa...\r\n" in plain.history()


def test_a_remarriage_of_the_longest_names_is_written_whole(built):
    """A whole name is up to 1,200 stored bytes, each up to three in UTF-8 (a euro sign), and a remarriage's record
    writes five: the record used to be cut at 16 KB, before its generation and its line end."""
    whole = {n: n[0] + "\u20ac" * 1199 for n in ("Ann...", "Bob...", "Carl...")}

    def companion(w):
        w.e.modules["vf1text.dll"] = 0x6A000000
        out = {}

        def full_name(emu):
            stored = emu.read(emu.arg(0), 64).split(b"\0", 1)[0].decode("cp1252")
            if stored not in whole:
                return emu.arg(0), 0
            if stored not in out:
                out[stored] = emu.alloc(1300)
                emu.write(out[stored], whole[stored].encode("cp1252") + b"\0")
            return out[stored], 0
        w.e.dyn_procs["VF1Text_FullName"] = full_name
    w = world(built, before_install=companion)
    w.start_family(0, "Ann...", 1, 26)
    w.set_villager(1, "Bob...", 0, years=27, head=7, body=8)
    assert w.marry(0, 1) == 1
    w.die(1, cause=3)
    w.set_villager(2, "Carl...", 0, years=29, head=5, body=6)
    assert w.marry(0, 2) == 1
    ann, bob, carl = whole.values()
    text = w.fs.read(w.root() + HISTORY_1).decode("utf-8")
    assert text.endswith(f"  Remarried: yes\r\n  Earlier spouse: {bob} (died)\r\n  Current spouse of {ann}: {carl}\r\n"
                         "  Generation: 1\r\n\r\n")


# ===================================================================== Check logs automatically (vf1_close_check.py)
PYTHON = "C:\\Python\\pythonw.exe"
PATCHER = "C:\\Patcher\\Virtual Families 1 Fun Patcher Files"


def close_check_world(built, automatic=1, files=(PYTHON, PATCHER + "\\vf1_close_check.py")):
    started = []

    def wire(w):
        profile_int = w.e.imports["GetPrivateProfileIntW"]

        def int_value(emu):
            if emu.wstr(emu.arg(0)) == "CheckLogs" and emu.wstr(emu.arg(1)) == "Automatic":
                return automatic, 16
            return profile_int(emu)

        def text_value(emu):
            value = {"Python": PYTHON, "Patcher": PATCHER}.get(emu.wstr(emu.arg(1)), "")
            emu.write(emu.arg(3), (value + "\0").encode("utf-16-le"))
            return len(value), 24

        def attributes(emu):
            return (0x20 if emu.wstr(emu.arg(0)) in files else 0xFFFFFFFF), 4

        def create_process(emu):
            started.append((emu.wstr(emu.arg(0)), emu.wstr(emu.arg(1)), emu.arg(5), emu.wstr(emu.arg(7))))
            info = emu.arg(9)
            emu.w32(info, 0x111)
            emu.w32(info + 4, 0x222)
            return 1, 40

        close = w.e.imports["CloseHandle"]
        closed = []

        def close_handle(emu):
            if emu.arg(0) in (0x111, 0x222):
                closed.append(emu.arg(0))
                return 1, 4
            return close(emu)

        w.closed = closed
        w.e.imports.update({
            "CloseHandle": close_handle,
            "GetPrivateProfileIntW": int_value, "GetPrivateProfileStringW": text_value,
            "GetFileAttributesW": attributes, "GetCurrentProcessId": lambda emu: (4321, 0),
            "CreateProcessW": create_process,
        })
    w = world(built, before_install=wire)
    return w, started, w.e.r32(w.e.dll_export("VF1Logs_CloseCheck"))


def test_check_logs_automatically_starts_the_close_check_once_with_the_games_process(built):
    w, started, state = close_check_world(built)
    assert w.installed == 1 and state == 1
    assert len(started) == 1
    python, line, flags, folder = started[0]
    assert python == PYTHON and folder == PATCHER
    assert line == (f'"{PYTHON}" "{PATCHER}\\vf1_close_check.py" --pid 4321 --exe "{L_DLL_PATH()}"')
    assert flags == 0x08000000 | 0x00000200                 # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    assert sorted(w.closed) == [0x111, 0x222]               # both handles let go: the game never waits on it
    assert w.startup() == 1 and len(started) == 1           # a second start starts nothing


def L_DLL_PATH():
    from history_scenarios import DLL_PATH
    return DLL_PATH          # the harness answers every GetModuleFileNameW with the DLL's path


def test_check_logs_off_or_missing_python_starts_nothing(built):
    w, started, state = close_check_world(built, automatic=0)
    assert w.installed == 1 and not started and state == 0
    w, started, state = close_check_world(built, files=(PATCHER + "\\vf1_close_check.py",))
    assert w.installed == 1 and not started and state == 2
    w, started, state = close_check_world(built, files=(PYTHON,))
    assert w.installed == 1 and not started and state == 2


def test_the_close_check_needs_the_log_installed(built):
    started = []
    from history_scenarios import HistoryWorld
    w = HistoryWorld(built["exe"], built["dll"], setting=0,
                     before_install=lambda w: w.e.imports.update({"CreateProcessW": lambda e: started.append(1)}))
    assert w.installed == 0 and not started


# ===================================================================== an event's couple pregnancy (owner items #8, #9)
# vf1fun.dll's coming "Pregnant: couple" effect (plan step 3) tells the partner through VF1Logs_ConceptionPartner, then
# makes the carrier pregnant through the step's Impregnate call (0x48EBB2: the head of the companions' chain), with the
# step's own arguments: 1, the constant "Joey", the partner's head and body, 0. The game keeps "Joey" as the father's
# name; the log names the real partner, says who carries (the Virtual Villagers patcher's notes, word for word), and
# names the Birth's parents by their sex (its parents_follow_sex).
JOEY = 0x4B7060                                    # the step's own "Joey" (0x48EBA9)
# Impregnate copies the name it is given to the carrier's pending father name (bio+0x7C, strncpy at 0x48655F) and
# passes that to the baby's spawn (0x48661D), whose Init copies it to the baby's parent-1 name (bio+0x34, 0x485226).
# The harness replaces that spawn (history_scenarios SPAWN_FULL), so the baby's own copy is not emulated: the carrier's
# field is the game's own "Joey" here.
PENDING_FATHER_NAME = L.VILLAGER_AGE + 0x7C


def event_conception(w, carrier, partner, partner_carries=0, names=("Cid",), head=None, body=None):
    w.export("VF1Logs_ConceptionPartner", partner, partner_carries)
    w.rolls, w.baby_names, w.spawned = [99, 99], list(names), []
    for s in (carrier, partner):
        w.e.w32(w.villager(s) + 0x2B20, 0)                   # no twin bonus
    p = w.villager(partner)
    head = s32(w.e.r32(p + L.VILLAGER_HEAD)) if head is None else head
    body = s32(w.e.r32(p + L.VILLAGER_BODY)) if body is None else body
    chain = 0x48EBB7 + s32(w.e.r32(0x48EBB3))                # this DLL's hook, as vf1fun's effect will find it
    return w.e.call(chain, (1, JOEY, head & 0xFFFFFFFF, body & 0xFFFFFFFF, 0), ecx=w.villager(carrier)) & 0xFF


def conception_lines(mother, mother_years, mother_sex, mother_looks, father, father_years, father_sex, father_looks):
    return ["  Mother: " + mother, f"    Age at conception: {mother_years}", "    Sex: " + mother_sex,
            f"    Head: {mother_looks[0]}", f"    Body: {mother_looks[1]}", "  Father: " + father,
            f"    Age at conception: {father_years}", "    Sex: " + father_sex, f"    Head: {father_looks[0]}",
            f"    Body: {father_looks[1]}", "  Babies Nursing: 1", "  Generation: 1"]


def test_a_man_who_carries_is_the_conceptions_mother_and_the_births_father(built):
    """Bob carries Ann's baby: his Conception names him as its Mother and Ann as its Father, with VV's note; the Birth
    names the parents by their sex (Ann the Mother, Bob the Father, each with their own head and body) and says who
    carried. The game's own field keeps "Joey"."""
    w = family(built)
    assert event_conception(w, carrier=1, partner=0) == 1
    assert find(w, "Conception 1") == body(STAMP + "Conception 1", *conception_lines(
        "Bob", 27, "Male", (7, 8), "Ann", 26, "Female", (3, 4)),
        "  Note: Carried by Bob, who is male (named as the Mother; Ann is named as the Father)")
    baby = s32(w.e.r32(w.state + L.GAME_STATE_RESERVED_BABY))
    assert baby >= 0 and w.e.cstr(w.villager(1) + PENDING_FATHER_NAME) == "Joey"
    assert w.conception_father(1) == 0, "the partner, for vf1skin.dll and vf1last.dll"
    w.physiology()
    assert find(w, "Birth 1").endswith(body(
        "  Mother: Ann", "    Head: 3", "    Body: 4", "  Father: Bob", "    Head: 7", "    Body: 8",
        "  Born as: Single birth", "  Generation: 1",
        "  Note: Carried by Bob, who is male (named as the Father; Ann is named as the Mother)"))


@pytest.mark.parametrize("named,carrier,notes", [
    (1, 0, ["  Note: The partner carries (Ann carries the babies instead of Bob; Ann is named as the Mother)"]),
    (0, 1, ["  Note: The partner carries (Bob carries the babies instead of Ann; Bob is named as the Mother)",
            "  Note: Bob, who carries, is male"]),
], ids=["the woman carries instead of the man", "the man carries instead of the woman"])
def test_the_partner_carries_note(built, named, carrier, notes):
    """The carry roll gave the babies to the couple's partner instead of the villager the event named: the note says so
    (and that the carrier is male, when he is), and the carrier is still the Conception's Mother."""
    w = family(built)
    assert event_conception(w, carrier=carrier, partner=named, partner_carries=1) == 1
    record = find(w, "Conception 1")
    assert record.endswith(body("  Generation: 1", *notes)), record
    assert record.split("\n")[1] == "  Mother: " + ("Ann" if carrier == 0 else "Bob")
    w.physiology()
    birth = find(w, "Birth 1")
    assert "  Mother: Ann\n    Head: 3\n    Body: 4\n  Father: Bob\n    Head: 7\n    Body: 8\n" in birth
    assert ("Note:" in birth) == (carrier == 1)


@pytest.mark.parametrize("partner_sex,carrier_note", [
    (0, "  Note: Carried by Bob, who is male (named as the Mother; Dan is named as the Father)"),
    (1, None),
], ids=["two men", "a woman's partner is a woman"])
def test_a_same_sex_couple_keeps_the_carrier_as_the_mother(built, partner_sex, carrier_note):
    """Two of one sex: the carrier stays the Birth's Mother (as the game recorded it), with no Birth note."""
    w = family(built)
    w.set_villager(2, "Dan", partner_sex, years=28, head=9, body=10)
    carrier = 1 if partner_sex == 0 else 0
    assert event_conception(w, carrier=carrier, partner=2) == 1
    record = find(w, "Conception 1")
    assert "  Father: Dan\n" in record
    assert ("Note:" in record) == (carrier_note is not None)
    if carrier_note:
        assert record.endswith(carrier_note)
    w.physiology()
    birth = find(w, "Birth 1")
    mother = "  Mother: Bob\n    Head: 7\n    Body: 8\n" if carrier == 1 else "  Mother: Ann\n    Head: 3\n    Body: 4\n"
    assert mother + "  Father: Dan\n    Head: 9\n    Body: 10\n" in birth and "Note:" not in birth


def test_a_partner_the_call_does_not_pass_is_not_used(built):
    """The partner must be the villager whose head and body the call passes; otherwise the call is not the conception
    the partner was told for, and the step's father is found as before (here no one: the Father is not known)."""
    w = family(built)
    assert event_conception(w, carrier=1, partner=0, partner_carries=1, head=99, body=98) == 1
    assert "  Father: (unknown)\n" in find(w, "Conception 1")
    assert "Note:" not in find(w, "Conception 1")


@pytest.mark.parametrize("partner,carries,pass_first", [
    (2, 1, False), (1, 1, True),
], ids=["another partner, then the step's conception", "the patriarch as partner, then a physiology pass"])
def test_a_partner_told_for_a_conception_that_never_ran_is_forgotten(built, partner, carries, pass_first):
    """vf1fun's effect told a partner, but its Impregnate call never ran: the next ordinary conception (the step's own:
    Ann, with the patriarch Bob's head and body) is as before. Bob is its Father in the record and for vf1last.dll, and
    it has no note."""
    w = family(built)
    w.set_villager(2, "Dan", 0, years=28, head=9, body=10)
    w.export("VF1Logs_ConceptionPartner", partner, carries)
    if pass_first:
        w.physiology()
    assert w.conceive(rolls=[99, 99], names=["Dee"]) == 1
    assert find(w, "Conception 1") == body(STAMP + "Conception 1", *conception_lines(
        "Ann", 26, "Female", (3, 4), "Bob", 27, "Male", (7, 8)))
    assert w.conception_father(0) == 1


def test_a_man_who_carries_with_no_told_partner_gets_no_note(built):
    """The carrier notes are for an event's couple pregnancy only: an Impregnate call with no told partner, on a man,
    is recorded with no note."""
    w = family(built)
    w.rolls, w.baby_names, w.spawned = [99, 99], ["Cid"], []
    for s in (0, 1):
        w.e.w32(w.villager(s) + 0x2B20, 0)                   # no twin bonus
    chain = 0x48EBB7 + s32(w.e.r32(0x48EBB3))
    assert w.e.call(chain, (1, JOEY, 3, 4, 0), ecx=w.villager(1)) & 0xFF == 1
    record = find(w, "Conception 1")
    assert record.split("\n")[1] == "  Mother: Bob" and "Note:" not in record, record


def test_the_partner_is_told_for_one_conception_only(built):
    """After the event's conception (and its birth), the step's own conception is as before: the patriarch is the
    father and there is no note."""
    w = family(built)
    assert event_conception(w, carrier=1, partner=0, partner_carries=1) == 1
    w.physiology()
    w.conceive(rolls=[99, 99], names=["Dee"])
    assert find(w, "Conception 2") == body(STAMP + "Conception 2", *conception_lines(
        "Ann", 26, "Female", (3, 4), "Bob", 27, "Male", (7, 8)))
    w.physiology()
    assert "Note:" not in find(w, "Birth 2")


def test_the_carrier_notes_are_the_virtual_villagers_patchers_words():
    """Without the game: the note texts in vf1logs.cpp, word for word as the Virtual Villagers patcher writes them
    (its parentage_export.c carried_note and CARRIED_BY_FATHER_FORMAT)."""
    src = (ROOT / "native" / "vf1logs" / "vf1logs.cpp").read_text(encoding="utf-8")
    for words in ('"  Note: The partner carries ("', '" carries the babies instead of "',
                  '" is named as the Mother)"', '"  Note: Carried by "', '", who is male (named as the Mother; "',
                  '" is named as the Father)"', '", who carries, is male"', '", who is male (named as the Father; "',
                  'extern "C" __declspec(dllexport) void __cdecl VF1Logs_ConceptionPartner(int partner, '
                  'int partnerCarries)'):
        assert words in src, words
