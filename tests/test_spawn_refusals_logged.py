"""A refused Spawn child / Spawn outside child button is in the Family History log (the main PC on the VF2 item #12,
2026-12-13: everything is logged).

The Family page's four buttons (family_page.inc) said a refusal and wrote nothing. Each refusal now writes one
"Purchase refused" record (LogPurchase, vf1logs.dll's VF1Logs_Record, as a story purchase that could not be bought):
the button's English name, the Age box as typed, a price of $0 (free: nothing charged) and the refusal in English.
The box still says the refusal as before. A child put in the house writes no refusal record, only the "Arrived" event
(LOGS_SPAWN_CHILD / LOGS_ADOPT_CHILD; tests/test_family_history.py's test_the_patchers_children_who_join checks the
record vf1logs.dll writes for it).

Emulated: a harness DLL that includes native/vf1fun/vf1fun.cpp runs the real FamilyProc with the vanilla exe in
tests/kids_emu.py (as tests/test_purchase_records.py does), with the game's Family Tree and spawn calls as stand-ins.
It needs the vanilla game (VF1_VANILLA_DIR) and the MSVC toolchain, so it skips elsewhere."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

OPERATOR_NEW = 0x497B14
GET_CURRENT_FAMILY, EMPTY_OFFSPRING_SLOTS, ADD_OFFSPRING = 0x481730, 0x4816E0, 0x481AA0
SPAWN_PEEP, SPAWN_PEEP_FULL, POPULATION, INCREMENT_PROGRESS = 0x48BC60, 0x48B2E0, 0x48AC90, 0x413210
VILLAGERS, STRIDE = 0x5B8898 + 0x14640, 0x145FC

HARNESS = r'''
#include "@SOURCE@"
static wchar_t gTLog[65536];
static void __cdecl TRecord(const wchar_t *kind, int who, const wchar_t *lines) {
    wchar_t head[96];
    swprintf(head, 96, L"%ls|%d|", kind, who);
    wcscat_s(gTLog, head);
    wcscat_s(gTLog, lines);
    wcscat_s(gTLog, L"#");
}
static void __cdecl TEvent(int kind, int who, int a, int b) {
    wchar_t s[64];
    swprintf(s, 64, L"EVENT %d|%d|%d %d#", kind, who, a, b);
    wcscat_s(gTLog, s);
}
static int __cdecl TLimit() { return 28; }
extern "C" __declspec(dllexport) void __cdecl T_Logs(int on) {
    LogsEvent = on ? &TEvent : 0;
    LogsRecord = on ? &TRecord : 0;
}
extern "C" __declspec(dllexport) void __cdecl T_Clear() { gTLog[0] = 0; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) void __cdecl T_UpTo28(int on) { KidsLimit = on ? &TLimit : 0; }
extern "C" __declspec(dllexport) int __cdecl T_Id(int which) {
    return which == 0 ? ID_FA_CHILD_BOY : which == 1 ? ID_FA_CHILD_GIRL : which == 2 ? ID_FA_ADOPT_BOY :
           which == 3 ? ID_FA_ADOPT_GIRL : which == 4 ? ID_FA_NAME : ID_FA_AGE;
}
extern "C" __declspec(dllexport) void __cdecl T_Button(unsigned id) { FamilyProc((HWND)0x77, WM_COMMAND, id, 0); }
'''

BUTTONS = ("Spawn child in house (male)", "Spawn child in house (female)", "Spawn outside child in house (male)",
           "Spawn outside child in house (female)")
NO_FAMILY = "There is no family yet."
SIX = "This family already has six children."
TWENTY_EIGHT = "This family has no room for another child (28 at most)."
AGE = "Enter an age from 2 to 13."
NO_PARENT = "A child needs at least one parent in the house."
HOUSE_FULL = "The house is full."


def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp("spawn_refusals")
    src = tmp_path / "spawn_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "spawn_harness.dll"
    script = tmp_path / "build_harness.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W3 /LD "{src}" /Fo"{tmp_path}\\\\" /Fe"{dll}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


@pytest.fixture
def emu(harness_dll):
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    e.boxes = []
    e.texts = {}                       # what GetDlgItemTextW reads, by control id
    e.family = e.alloc(0x200)          # the current Family Tree record (0 for none: e.no_family)
    e.no_family = False
    e.empty_slots = 4                  # CFamilyTree::EmptyOffspringSlots
    e.spawned = 5                      # the villager slot SpawnPeep / SpawnPeepFull answer (-1: the house is full)
    e.spawns = []
    e.offspring = 0
    name_id, age_id = (e.call(e.dll_export("T_Id"), (k,)) for k in (4, 5))
    e.name_id, e.age_id = name_id, age_id

    def text(emu):                     # GetDlgItemTextW(dialog, id, buffer, room)
        value = emu.texts.get(emu.arg(1), "")[:max(emu.arg(3) - 1, 0)]
        emu.write(emu.arg(2), (value + "\0").encode("utf-16-le"))
        return len(value), 16

    def message(emu):
        emu.boxes.append(emu.wstr(emu.arg(1)))
        return 1, 16

    def spawn(pop):
        def fn(emu):
            emu.spawns.append(pop)
            return emu.spawned & 0xFFFFFFFF, pop
        return fn

    def add_offspring(emu):
        emu.offspring += 1
        return 1, 4
    e.seam(OPERATOR_NEW, lambda emu: (emu.alloc(emu.arg(0) or 1), 0))
    e.seam(GET_CURRENT_FAMILY, lambda emu: (0 if emu.no_family else emu.family, 0))
    e.seam(EMPTY_OFFSPRING_SLOTS, lambda emu: (emu.empty_slots & 0xFFFFFFFF, 0))
    e.seam(SPAWN_PEEP, spawn(12))
    e.seam(SPAWN_PEEP_FULL, spawn(48))
    e.seam(ADD_OFFSPRING, add_offspring)
    e.seam(POPULATION, lambda emu: (2, 0))
    e.seam(INCREMENT_PROGRESS, lambda emu: (0, 8))
    e.dyn_procs["QueryActCtxW"] = lambda emu: (1, 28)
    e.dyn_procs["FindActCtxSectionStringW"] = lambda emu: (0, 20)

    def module_handle_ex(emu):
        emu.w32(emu.arg(2), 0x30000000)
        return 1, 12
    e.dyn_procs["GetModuleHandleExW"] = module_handle_ex

    def module_file(emu):
        path = "C:\\Game\\Virtual Families 1 Patcher Files\\vf1fun.dll\0".encode("utf-16-le")
        emu.write(emu.arg(1), path)
        return len(path) // 2 - 1, 12
    e.imports.update({
        "GetModuleFileNameW": module_file,
        "GetPrivateProfileIntW": lambda emu: (emu.arg(2), 16),        # every setting at its default
        "IsBadReadPtr": lambda emu: (0, 8),
        "GetDlgItemTextW": text,
        "GetDlgItem": lambda emu: (0x1000 + emu.arg(1), 8),
        "MessageBoxW": message,
        "EnableWindow": lambda emu: (0, 8),
        "CheckDlgButton": lambda emu: (1, 12),
        "CheckRadioButton": lambda emu: (1, 16),
        "IsDlgButtonChecked": lambda emu: (0, 8),
    })
    e.call(e.dll_export("T_Logs"), (1,))
    return e


def home(e, slot):
    v = VILLAGERS + slot * STRIDE
    e.write(v + 0x13574, b"\x01\x00\x00\x00\x00")             # present, at home
    e.w32(v + 0x2AE0, 80)
    e.write(v + 0x2A44, b"Ann\0")


def founded(e):
    """A family whose founder (villager slot 0) is at home: a record in use, its first parent's place in use."""
    home(e, 0)
    e.write(e.family, b"\x01")
    e.write(e.family + 4 + 0x1A, b"\x01")
    e.w32(e.family + 4 + 0x28, 0)
    e.write(e.family + 0xDC + 0x1A, b"\x00")


def press(e, button, age="5", name=""):
    e.texts = {e.age_id: age, e.name_id: name}
    e.boxes.clear()
    e.call(e.dll_export("T_Clear"))
    e.call(e.dll_export("T_Button"), (e.call(e.dll_export("T_Id"), (button,)),))
    text = e.wstr(e.call(e.dll_export("T_Log")))
    return [r.split("|", 2) for r in text.split("#") if r]


def refused(button, age_line, reason):
    return ["Purchase refused", "-1", "".join(line + "\n" for line in (
        f"Item: {BUTTONS[button]}", age_line, "Price: $0", "Charged: nothing", f"How: {reason}"))]


def _no_family(e):
    e.no_family = True


def _six(e):
    e.empty_slots = 0


def _twenty_eight(e):
    e.empty_slots = 0
    e.call(e.dll_export("T_UpTo28"), (1,))


def _house_full(e):
    e.spawned = -1


CASES = [(_no_family, "5", "Age typed: 5", NO_FAMILY), (_six, "5", "Age typed: 5", SIX),
         (_twenty_eight, "7", "Age typed: 7", TWENTY_EIGHT), (None, "14", "Age typed: 14", AGE),
         (None, "", "Age typed: (blank)", AGE), (None, "1x", "Age typed: 1x", AGE), (None, "0  ", "Age typed: 0", AGE),
         (_house_full, "13", "Age typed: 13", HOUSE_FULL)]


@pytest.mark.parametrize("button", range(4), ids=["child_male", "child_female", "outside_male", "outside_female"])
def test_each_refusal_is_one_record_with_its_reason(emu, button):
    founded(emu)
    for setup, age, line, reason in CASES:
        emu.no_family, emu.empty_slots, emu.spawned = False, 4, 5
        emu.call(emu.dll_export("T_UpTo28"), (0,))
        if setup:
            setup(emu)
        offspring = emu.offspring
        assert press(emu, button, age, "Zoe") == [refused(button, line, reason)], (age, reason)
        assert emu.boxes == [reason], "the refusal is said, once, as before"
        assert emu.offspring == offspring, "a refusal put a child in the Family Tree"


def test_no_parent_in_the_house_is_logged_for_the_couples_child(emu):
    emu.write(emu.family, b"\x01")                             # a family, but neither parent at home
    for button in (0, 1):
        assert press(emu, button, "6") == [refused(button, "Age typed: 6", NO_PARENT)]
        assert emu.boxes == [NO_PARENT]
    assert emu.spawns == [], "nobody was spawned"


def test_a_child_put_in_the_house_writes_no_refusal_record(emu):
    """Spawn child: the Arrived event (LOGS_SPAWN_CHILD 3, with the parents' slots); Spawn outside child:
    LOGS_ADOPT_CHILD 4. No Purchase refused record and no box (Virtual Families 1 says nothing)."""
    founded(emu)
    assert press(emu, 0, "5") == [["EVENT 3", "5", "0 0"]] and emu.boxes == []
    assert press(emu, 1, "13") == [["EVENT 3", "5", "0 0"]] and emu.boxes == []
    assert press(emu, 2, "2") == [["EVENT 4", "5", "-1 -1"]] and emu.boxes == []
    assert press(emu, 3, "9") == [["EVENT 4", "5", "-1 -1"]] and emu.boxes == []
    assert emu.offspring == 4 and emu.spawns == [48, 48, 12, 12]


def test_with_a_translation_the_box_is_translated_and_the_record_english(emu):
    """The log's words are English whatever the translation (vf1tr.dll stood in for: each line becomes "[fr] " and
    its English): the refusal is matched back to its English."""
    def translate(e):                  # a line it has no translation for (one already translated) comes back as it is
        if e.wstr(e.arg(0)).startswith("[fr] "):
            return e.arg(0), 0
        out = e.alloc(2 * 300)
        e.write(out, ("[fr] " + e.wstr(e.arg(0)) + "\0").encode("utf-16-le"))
        return out, 0
    emu.modules["vf1tr.dll"] = 0x6F000000
    emu.dyn_procs["VF1Tr_TextW"] = translate
    emu.dyn_procs["VF1Tr_TextA"] = lambda e: (e.arg(0), 0)
    emu.dyn_procs["VF1Tr_English"] = lambda e: (0, 0)
    founded(emu)
    for setup, age, line, reason in CASES:
        emu.no_family, emu.empty_slots, emu.spawned = False, 4, 5
        emu.call(emu.dll_export("T_UpTo28"), (0,))
        if setup:
            setup(emu)
        assert press(emu, 3, age) == [refused(3, line, reason)], (age, reason)
        assert emu.boxes == ["[fr] " + reason]


def test_without_the_log_a_refusal_writes_nothing_and_is_still_said(emu):
    emu.call(emu.dll_export("T_Logs"), (0,))
    founded(emu)
    assert press(emu, 2, "20") == [] and emu.boxes == [AGE]


def test_the_page_logs_the_refusal_before_its_box():
    page = (ROOT / "native" / "vf1fun" / "family_page.inc").read_text(encoding="utf-8")
    for call in ("SpawnChild(id == ID_FA_CHILD_GIRL ? 1 : 0, _wtoi(age), name);",
                 "AdoptOutsideChild(id == ID_FA_ADOPT_GIRL ? 1 : 0, _wtoi(age), name);"):
        at = page.index(call)
        assert at < page.index("LogSpawnRefused(id, age, problem);", at) < page.index("Report(dlg, problem, 0);", at)
    log = page[page.index("static void LogSpawnRefused("):page.index("static void Report(")]
    assert "LogPurchase(PURCHASE_REFUSED, button, detail, 0, english);" in log
    # every refusal SpawnChild and AdoptOutsideChild can say is matched back to its English
    family = (ROOT / "native" / "vf1fun" / "family.inc").read_text(encoding="utf-8")
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    full = cpp[cpp.index("static const wchar_t *FamilyFullText() {"):]
    full = full[:full.index("\n}") + 2]
    said = set()
    for name in ("SpawnChild", "AdoptOutsideChild"):
        body = family[family.index(f"static const wchar_t *{name}("):]
        body = body[:body.index("\n}") + 2]
        said |= set(re.findall(r'return TR\(L"([^"]+)"\)', body))
        assert "return FamilyFullText();" in body
    said |= set(re.findall(r'TR\(L"([^"]+)"\)', full))
    assert len(said) == 6 and all(f'LOG_EN(L"{text}")' in log for text in said), said
