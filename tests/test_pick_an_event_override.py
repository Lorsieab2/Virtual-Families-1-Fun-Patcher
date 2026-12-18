"""Pick an Event is the Virtual Villagers patcher's Pick Island Event (VVFP-ref origin/main 1e81ad218:
story_outcomes_ui.inc chooser_dialog, story_override.inc; the VF area-1 shared spec, 2026-12-11): the list marks the
events that cannot happen now, says what each needs, and an Override box lets the player pick one the game would not
run now, when what its own code needs is there.

* The game's own CanFire decides "possible now". CanFire is not a pure test (it writes the family member it chose to
  event +4, draws from the C runtime's rand, and #55/#56/#65/#66 bring the bank's interest up to date), so the picker
  asks it through PickProbe, which puts every one of those back. Emulated: ALL of the game's memory (the executable's
  image and the heap) is compared before and after the probe of every one of the 71 events, in several family states;
  the raw CanFire, asked the same way, does change it (so the comparison can see a change).
* kPickNeeds, the per-event table, follows each event's own CanFire in the executable (which ones are always true).
* The override forces an event only through its CanFire's answer (ForcedCanFire in a copy of its vtable, for the one
  call): the game's own chooser 0x41B1F0 then picks it, and nothing else changes. The events it may force do only
  what their effects do with the family as it is (emulated with an empty family); the rest stay closed.
* The picker: " - not possible right now" / " (only with the override)", the right pane's sentences, OK off where it
  cannot be picked, the box unticked at each opening, its warning with Cancel the default (Cancel unticks it), and
  "Override: on" in the Purchase made record.
* The picker is resizable, never smaller than it opens, its controls anchored (as VV's vk_dialog_hook).

The emulated parts need the vanilla game (VF1_VANILLA_DIR) and the MSVC toolchain; they skip elsewhere."""
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
EVENTS = (ROOT / "native" / "vf1fun" / "events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
MORE = (ROOT / "native" / "vf1fun" / "more_events.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
MAIL = (ROOT / "native" / "vf1fun" / "event_mail.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
REGISTRY = ROOT / "docs" / "game-mechanics" / "events_registry.tsv"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

MONEY, CLOCK, START = 0x50C60C, 0x50C5D0, 0x4E9230
VILLAGERS, STRIDE = 0x5B8898 + 0x14640, 0x145FC
LB_ADDSTRING, LB_SETCURSEL, LB_GETCURSEL, LB_GETITEMDATA, LB_SETITEMDATA = 0x180, 0x186, 0x188, 0x199, 0x19A
WM_INITDIALOG, WM_COMMAND, WM_CLOSE = 0x110, 0x111, 0x10
IDOK, IDCANCEL = 1, 2
BN_CLICKED, MB_DEFBUTTON2, MB_OKCANCEL, MB_ICONWARNING = 0, 0x100, 0x1, 0x30
ALWAYS_TRUE = {0x417FE0, 0x4180F0, 0x4181B0, 0x419800}   # `mov al, 1` after (at most) choosing a family member
BIRDWATCHER, EARTHQUAKE, PROFESSIONAL_FEE, LITTLE_VISITOR, COUNSELOR = 39, 37, 5, 49, 69


def needs_table():
    """kPickNeeds as written: [(kind, member, forceMember, needs words)] for events 1..71."""
    body = EVENTS.split("static const PickNeed kPickNeeds[kIslandEventCount + 1] = {", 1)[1].split("\n};\n", 1)[0]
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    words = {"PN_JOB": "a family member at home with a job (not one expecting a baby)",
             "PN_JOB_PARENT": "a family member at home with a job"}
    rows = []
    for m in re.finditer(r"\{\s*(PN_\w+),\s*(true|false),\s*(true|false),\s*(0|PN_JOB_PARENT|PN_JOB|TR_N\((L\"(?:[^\"\\]|\\.)*\"\s*)+\))\s*\}",
                         body):
        text = m.group(4)
        if text in words:
            text = words[text]
        elif text.startswith("TR_N("):
            text = "".join(re.findall(r'L"((?:[^"\\]|\\.)*)"', text))
        else:
            text = None
        rows.append((m.group(1), m.group(2) == "true", m.group(3) == "true", text))
    assert len(rows) == 72, len(rows)
    return rows[1:]


def test_the_needs_table_has_every_event_and_a_sentence_for_each_one_that_can_be_closed():
    rows = needs_table()
    assert len(rows) == 71
    for i, (kind, member, force_member, words) in enumerate(rows, 1):
        assert (kind == "PN_ALWAYS") == (words is None), i
        assert not force_member or kind == "PN_OVERRIDE", i
    over = [i for i, r in enumerate(rows, 1) if r[0] == "PN_OVERRIDE"]
    assert over == [1, 12, 13, 14, 15, 25, 26, 36, 38, 39, 45]       # the events the override may force
    assert [i for i, r in enumerate(rows, 1) if r[1]] == [65, 66, 69, 71]


def test_the_spec_words_are_the_pickers():
    for text in ("Choose the event that will happen next:", " - not possible right now", " (only with the override)",
                 "Not possible right now: %ls", "Not possible even with the override: %ls",
                 "Override: allow events that are normally not possible", "Not enough money",
                 "This costs $%d, and your family has $%lld.",
                 "Do you want to buy Pick an Event (%ls) for $%d?",     # then VV's blank line (CR LF) and "Press OK..."
                 'L"%ls\\r\\n\\r\\n%ls", ask, TR(L"Press OK to confirm, or Cancel.")',
                 "%ls is on its way.", "it can not be forced safely: it needs %ls.", "it needs %ls.",
                 "That event can't happen right now, so nothing happened. Your $%d was given back."):
        assert text in EVENTS, text
    joined = re.sub(r'"\s*\n\s*L"', "", EVENTS)                       # adjacent literals, as the compiler joins them
    assert ("With the override ticked you can pick events the game would not run right now. Such an event happens "
            "anyway, with the family members your family has: it may not make story sense, and its effects (money "
            "lost, items damaged, a family member's job changed, and so on) happen as the event says.\\n\\nEvents that are truly impossible (no family member the event's own code needs, "
            "or no room left in the game's records) stay closed.\\n\\nPress OK to turn the override on, or "
            "Cancel.") in joined
    proc = EVENTS.split("static INT_PTR CALLBACK PickEventProc(", 1)[1].split("\n}\n", 1)[0]
    init = proc.split("case WM_INITDIALOG: {", 1)[1].split("case WM_COMMAND:", 1)[0]
    assert "gPick.override = false;" in init and "CheckDlgButton(dlg, ID_PE_OVERRIDE, BST_UNCHECKED);" in init
    assert "MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2) != IDOK" in proc
    assert proc.count("CheckDlgButton(dlg, ID_PE_OVERRIDE, BST_UNCHECKED);") == 2   # opening, and Cancel


def test_the_patcher_rows_of_picked_and_custom_events_end_with_the_red_warning():
    import vf1_patcher as vp
    import vf1_patcher_gui as gui
    import json
    settings = vp.manifest_settings(json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8")))
    for sid in ("PickAnEvent", "CustomEvents"):
        text = gui.setting_description_text(settings[sid], settings, frozenset())
        assert text.endswith(" **" + gui.EVENT_PICK_WARNING + "**"), sid
        spans = gui.markup_segments(text)
        assert spans[-1] == (gui.EVENT_PICK_WARNING, True) and spans[-1][0].startswith(gui.SETTINGS_WARNING_PREFIX)
    assert "Warning:" not in gui.setting_description_text(settings["RollTheDice"], settings, frozenset())
    assert "no event is ever forced" not in settings["PickAnEvent"].description
    assert "Override box" in settings["PickAnEvent"].description


# ===================================================================== the vanilla exe
def _vanilla_exe() -> Path:
    if not os.environ.get("VF1_VANILLA_DIR"):
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    exe = Path(os.environ["VF1_VANILLA_DIR"]) / "Virtual Families.exe"
    if not exe.is_file():
        pytest.skip("VF1_VANILLA_DIR has no Virtual Families.exe")
    return exe


@pytest.fixture(scope="module")
def image():
    pefile = pytest.importorskip("pefile")
    img = pefile.PE(str(_vanilla_exe())).get_memory_mapped_image()
    return lambda va, n: bytes(img[va - 0x400000:va - 0x400000 + n])


def canfire_of(image):
    vtables = {}
    for line in REGISTRY.read_text(encoding="utf-8").splitlines():
        cells = line.split("\t")
        if cells and cells[0].isdigit():
            vtables[int(cells[0])] = int(cells[1], 16)
    return {i: struct.unpack("<I", image(vtables[i] + 4, 4))[0] for i in range(1, 72)}


def test_the_table_follows_each_events_own_canfire(image):
    canfire = canfire_of(image)
    for i, (kind, member, _force, _words) in enumerate(needs_table(), 1):
        if i == COUNSELOR:                 # always true, but its answer A dereferences the member: closed without one
            assert canfire[i] == 0x419990 and kind == "PN_KIND" and member
            continue
        assert (canfire[i] in ALWAYS_TRUE) == (kind == "PN_ALWAYS"), (i, hex(canfire[i]), kind)
    assert canfire[4] == 0x417380                                     # `xor al, al`: never, in the stock game
    assert image(0x417380, 3) == bytes.fromhex("32c0c3")
    # the kinds the override never forces: a family member of a kind its code needs (0x48A500 kind 1 or 2 tested)...
    assert {canfire[i] for i in (5, 8, 9, 10, 11, 16, 17, 18)} == {0x417BA0}
    assert {canfire[i] for i in (58, 59)} == {0x418FB0} and image(0x418FBB, 2) == bytes.fromhex("6a01")   # child
    # ...room: EmptyOffspringSlots (0x4816E0) and the item tray's free place (0x497350)
    assert image(0x4187CF, 5) == b"\xE8" + struct.pack("<i", 0x4816E0 - 0x4187D4)
    assert image(0x41895F, 5) == b"\xE8" + struct.pack("<i", 0x497350 - 0x418964)


def test_the_money_in_the_needs_words_is_the_executables(image):
    assert struct.unpack("<f", image(0x4B55B8, 4))[0] == 21.0         # Scratch-Off: money > 21
    assert struct.unpack("<f", image(0x4B5608, 4))[0] == 99.0         # Wrong Address: money >= 99
    assert struct.unpack("<d", image(0x4B2768, 8))[0] == 255.0        # Career Training: money > 255
    assert struct.unpack("<f", image(0x4B58F8, 4))[0] == 5.0          # Trainer: money > 5
    rows = needs_table()
    assert rows[54][3] == "more than $21" and rows[55][3].startswith("$99 or more")
    assert rows[64][3].endswith("more than $255") and rows[65][3].endswith("more than $5")
    # the interest update pays nothing when its day is the largest: `cmp eax, [edi+4]; jbe` (unsigned)
    assert image(0x42283E, 5) == bytes.fromhex("3b47047661")


# ===================================================================== emulated
HARNESS = r'''
#include "@SOURCE@"
static wchar_t gTLog[65536], gWhy[600];
static void __cdecl TRecord(const wchar_t *kind, int who, const wchar_t *lines) {
    wchar_t head[96];
    swprintf(head, 96, L"%ls|%d|", kind, who);
    wcscat_s(gTLog, head);
    wcscat_s(gTLog, lines);
    wcscat_s(gTLog, L"#");
}
static void __cdecl TEvent(int kind, int, int a, int) {
    wchar_t s[64];
    swprintf(s, 64, L"EVENT %d|-1|%d#", kind, a);
    wcscat_s(gTLog, s);
}
extern "C" __declspec(dllexport) void __cdecl T_Logs() { LogsEvent = &TEvent; LogsRecord = &TRecord; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Log() { return gTLog; }
extern "C" __declspec(dllexport) int __cdecl T_Ready() { IslandEventListReady(); return 1; }
extern "C" __declspec(dllexport) unsigned __cdecl T_Event(int i) { return (unsigned)IslandEventList[i]; }
extern "C" __declspec(dllexport) int __cdecl T_Probe(int i) { return PickProbe(IslandEventList[i], 0); }
extern "C" __declspec(dllexport) int __cdecl T_Raw(int i) {
    void *e = IslandEventList[i];
    return ((EventBoolFn)(*(void ***)e)[EventCanFireSlot])(e);
}
extern "C" __declspec(dllexport) int __cdecl T_State(int i, int force) { return PickEventState(i, force != 0, gWhy, 600); }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Why() { return gWhy; }
extern "C" __declspec(dllexport) int __cdecl T_Fire(int i, int force) { return FireOnlyEvent((void *)0x5000, i, force != 0); }
extern "C" __declspec(dllexport) void __cdecl T_FirePicked(int i, int over) {
    gPickOverride = over != 0; FirePickedEvent((void *)0x5000, i); }
extern "C" __declspec(dllexport) int __cdecl T_Pick(unsigned msg, unsigned wp) {
    return (int)PickEventProc((HWND)0x77, msg, wp, 0); }
extern "C" __declspec(dllexport) int __cdecl T_PickPending() { return gPickPending; }
extern "C" __declspec(dllexport) int __cdecl T_PickOverride() { return gPickOverride; }
extern "C" __declspec(dllexport) int __cdecl T_IdOverride() { return ID_PE_OVERRIDE; }
extern "C" __declspec(dllexport) int __cdecl T_Effects(int i) {
    void *e = IslandEventList[i];
    void **vt = *(void ***)e;
    typedef void (__thiscall *Fn)(void *);
    ((Fn)vt[0x3C / 4])(e);      // CalcAward
    ((Fn)vt[0x34 / 4])(e);      // ImpactGame
    return *(int *)((unsigned char *)e + 8);
}
extern "C" __declspec(dllexport) int __cdecl T_MailDecode(int kind) {
    gMail[0].kind = kind; gMail[0].index = 1; gMail[0].cost = 2000; gMailCount = 1; gMailNatural = false;
    static unsigned char buf[4096];
    unsigned n = EvMailEncode(buf, 0x1234, 99);
    EvMail out[EV_MAIL_MAX], bad[EV_MAIL_MAX]; int count, badCount; bool natural;
    int r = EvMailDecode(buf, n, 0x1234, 99, out, &count, &natural, bad, &badCount);
    if (r == 1 && count == 1 && badCount == 0) return out[0].kind;
    if (r == 1 && count == 0 && badCount == 1 && bad[0].cost == 2000) return -100;   // given back alone (#220)
    return -10 + r;
}
extern "C" __declspec(dllexport) int __cdecl T_MailOpen(int kind, int index) {
    gMail[0].kind = kind; gMail[0].index = index; gMail[0].cost = 2000; gMailCount = 1; gMailNatural = false;
    return EvMailOpen(0, 0, (void *)0x5000);
}
extern "C" __declspec(dllexport) int __cdecl T_MeFind(int which) {
    for (int k = 0; k < ME_COUNT; ++k) {
        const MeInfo &e = gMoreEvents[k];
        const unsigned place = (1u << ME_NEED_TV) | (1u << ME_NEED_NIGHT) | (1u << ME_NEED_TWO);
        if (which == 0 && (e.needs & (1u << ME_NEED_TV)) && !MeCostNow(e) && MeListed(k)) return k;
        if (which == 1 && e.ageLow >= 18 * 20 && !(e.needs & place) && !MeCostNow(e) && MeListed(k)) return k;
    }
    return -1;
}
extern "C" __declspec(dllexport) int __cdecl T_MeState(int k, int force) {
    gMoreEventsOn = true; return MePickState(k, force != 0, gWhy, 600); }
extern "C" __declspec(dllexport) void __cdecl T_MePacks(int on) { gMePacksOn = on != 0; }
extern "C" __declspec(dllexport) int __cdecl T_MeListed(int k) { return MeListed(k) ? 1 : 0; }
extern "C" __declspec(dllexport) int __cdecl T_MePackFind() {   // a pack event for a teen or an adult that needs nothing
    for (int k = 0; k < ME_COUNT; ++k) {
        const MeInfo &e = gMoreEvents[k];
        if (e.pack && !e.needs && !MeCostNow(e) && e.ageLow >= 14 * 20 && e.ageHigh < 0) return k;
    }
    return -1;
}
extern "C" __declspec(dllexport) int __cdecl T_MePerson(int k) { gMoreEventsOn = true; return MePickPerson(k); }
'''


def _build(tmp_path_factory, name, kind):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp_path = tmp_path_factory.mktemp(name)
    src = tmp_path / f"{name}.cpp"
    src.write_text((HARNESS if kind == "dll" else WINDOW).replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    out = tmp_path / f"{name}.{kind}"
    script = tmp_path / "build_harness.bat"
    flags = "/LD" if kind == "dll" else ""
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W3 /utf-8 {flags} "{src}" /Fo"{tmp_path}\\\\" /Fe"{out}" '
        "/link user32.lib kernel32.lib shell32.lib gdiplus.lib gdi32.lib || exit /b 1\r\n",
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "Microsoft Visual Studio" / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return out


@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    return _build(tmp_path_factory, "pick_override", "dll")


@pytest.fixture
def emu(harness_dll):
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    e.kids_emu = kids_emu
    e.rows, e.sel, e.answers, e.boxes, e.box_types = [], -1, [], [], []
    e.enabled = {}                     # EnableWindow: control id -> on
    e.checked = 0                      # what IsDlgButtonChecked answers
    e.unticked = 0                     # CheckDlgButton(..., BST_UNCHECKED) calls
    e.desc = ""
    e.dialogs = []                     # the events the game's chooser built its dialog for
    e.achievements = 0
    e.gs = e.alloc(0x1B400)
    family = e.alloc(0x200)
    e.write(family, b"\x01")
    title = e.alloc(0x40)
    e.write(title, b"An Event\0")
    e.ptd = e.alloc(0x100)
    e.clock_reads = 0

    def clock(emu):                    # the game clock: a day later each read, and it writes its own fields
        emu.clock_reads += 1
        emu.w32(CLOCK + 0x28, emu.r32(CLOCK + 0x28) + 1)
        emu.w32(START, emu.r32(START) + 1)
        return 86400 * (10 + emu.clock_reads), 0

    def send(emu):
        msg, wp, lp = emu.arg(1), emu.arg(2), emu.arg(3)
        if msg == 0x184:               # LB_RESETCONTENT
            emu.rows = []
        if msg == LB_ADDSTRING:
            emu.rows.append([emu.wstr(lp), 0])
            return len(emu.rows) - 1, 16
        if msg == LB_SETITEMDATA:
            if 0 <= wp < len(emu.rows):
                emu.rows[wp][1] = lp
            return 0, 16
        if msg == LB_GETCURSEL:
            return emu.sel & 0xFFFFFFFF, 16
        if msg == LB_GETITEMDATA:
            return (emu.rows[wp][1] if 0 <= wp < len(emu.rows) else -1) & 0xFFFFFFFF, 16
        return 0, 16

    def message(emu):
        emu.boxes.append(emu.wstr(emu.arg(1)))
        emu.box_types.append(emu.arg(3))
        return (emu.answers.pop(0) if emu.answers else IDOK), 16

    def set_text(emu):
        emu.desc = emu.wstr(emu.arg(2))
        return 1, 12

    def check(emu):
        if emu.arg(2) == 0:
            emu.unticked += 1
        return 1, 12

    def chooser_dialog(emu):           # the chooser's dialog object (a stack object): built, so it is shown
        emu.dialogs.append(emu.arg(0))
        emu.write(emu.ecx + 0x4C, b"\x01")
        return emu.ecx, 4

    def achievement(emu):
        emu.achievements += 1
        return 0, 8
    e.seam(0x497B14, lambda emu: (emu.alloc(emu.arg(0) or 1), 0))   # operator new
    e.seam(0x450530, lambda emu: (0x1234, 0))                 # theStringManager::Get
    e.seam(0x44FD90, lambda emu: (title, 4))                  # ::GetString
    e.seam(0x423660, lambda emu: (emu.gs, 0))                 # theGameState::Get
    e.seam(0x481730, lambda emu: (family, 0))                 # CFamilyTree::GetCurrentFamily
    e.seam(0x44C560, lambda emu: (0, 4))                      # the cash sound
    e.seam(0x49D9E5, lambda emu: (emu.ptd, 0))                # the C runtime's _getptd (rand's seed at +0x14)
    e.seam(0x422320, clock)                                   # CGameTime: the seconds since the game started
    e.seam(0x413210, achievement)                             # the game's event achievements (FireEvent's own)
    e.seam(0x41A970, chooser_dialog)                          # the event's dialog, built by the chooser
    e.seam(0x401B10, lambda emu: (0, 8))                      # ... shown
    e.seam(0x419CA0, lambda emu: (0, 0))                      # ... and destroyed
    # The isolation-aware dialog wrapper (winbase.inl) asks QueryActCtxW for this DLL's activation context: it answers
    # NULL in its buffer, so the same path (GetModuleHandleExW, GetModuleFileNameW, CreateActCtxW) is taken every
    # run, not whichever one the stack's leftovers chose (tests/test_patch_text_sentinel.py).
    def query_act_ctx(emu):                                   # (flags, actctx, subinstance, class, buffer, size, &n)
        if emu.arg(4) and emu.arg(5) >= 8:
            emu.write(emu.arg(4), b"\0" * 8)
        return 1, 28
    e.dyn_procs["QueryActCtxW"] = query_act_ctx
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
        "GetPrivateProfileIntW": lambda emu: (emu.arg(2), 16),
        "IsBadReadPtr": lambda emu: (0, 8),
        "HeapAlloc": lambda emu: (emu.alloc(emu.arg(2) or 1), 12),
        "HeapFree": lambda emu: (1, 12),
        "GetDlgItem": lambda emu: (0x1000 + emu.arg(1), 8),
        "SendMessageW": send,
        "MessageBoxW": message,
        "SetDlgItemTextW": set_text,
        "EnableWindow": lambda emu: (emu.enabled.__setitem__(emu.arg(0) - 0x1000, emu.arg(1)), 8),
        "IsWindowEnabled": lambda emu: (emu.enabled.get(emu.arg(0) - 0x1000, 1), 4),
        "CheckDlgButton": check,
        "IsDlgButtonChecked": lambda emu: (emu.checked, 8),
        "InvalidateRect": lambda emu: (1, 12),
        "EndDialog": lambda emu: (1, 8),
        "GetLastError": lambda emu: (0, 0),
        # the DLL's own random numbers (CeRandom) seed from these: a pack event's person is drawn (MePickPerson)
        "QueryPerformanceCounter": lambda emu: (emu.w32(emu.arg(0), 1) or 1, 4),
        "GetTickCount": lambda emu: (777, 0),
    })
    e.call(e.dll_export("T_Logs"))
    e.call(e.dll_export("T_Ready"))
    e.write(MONEY, struct.pack("<f", 10000.0))
    return e


def home(e, slot, age_years):
    v = VILLAGERS + slot * STRIDE
    e.write(v + 0x13574, b"\x01\x00\x00\x00\x00")             # present, at home
    e.w32(v + 0x2AE0, 80)
    e.w32(v + 0x2A34, age_years * 20)


def snapshot(e):
    size = e.exe.OPTIONAL_HEADER.SizeOfImage
    return e.read(0x400000, size), e.read(e.kids_emu.HEAP_BASE, e.heap_next - e.kids_emu.HEAP_BASE)


def states(e):
    """Several family states, one after another: an empty house; two people at home; money for the money events
    with the interest due; every gs flag a CanFire reads set."""
    yield "empty"
    home(e, 0, 40)
    home(e, 1, 6)
    yield "two at home"
    e.write(MONEY, struct.pack("<f", 300.0))
    e.w32(MONEY + 4, 0)                                        # interest due for many days
    e.w32(e.ptd + 0x14, 12345)
    yield "money, interest due"
    for flag in (0x2C, 0x3C, 0x6C, 0xEC, 0xFC, 0x10C, 0x11C, 0x17C, 0x1CC):
        e.write(e.gs + flag, b"\x01")
    yield "every flag"


def test_asking_canfire_through_the_probe_changes_nothing_for_every_event(emu):
    changed_raw = set()
    for state in states(emu):
        for i in range(1, 72):
            if not emu.call(emu.dll_export("T_Event"), (i,)):
                continue
            before = snapshot(emu)
            emu.call(emu.dll_export("T_Probe"), (i,))
            after = snapshot(emu)
            assert after == before, f"{state}: the probe of event {i} changed the game's memory"
            emu.call(emu.dll_export("T_Raw"), (i,))                     # the game's own call, as the chooser makes it
            if snapshot(emu) != before:
                changed_raw.add(i)
    # the comparison sees the raw call's writes: the member at +4, the rand seed, the interest, the clock
    assert {34, 55, 56, 65, 66, 69, 71} <= changed_raw, sorted(changed_raw)
    assert emu.clock_reads > 0


def test_the_needs_sentences_and_the_override(emu):
    state = lambda i, force=0: emu.call(emu.dll_export("T_State"), (i, force))   # noqa: E731
    why = lambda: emu.wstr(emu.call(emu.dll_export("T_Why")))                     # noqa: E731
    assert state(BIRDWATCHER) == 0 and why() == "it needs a Birdhouse in the yard."
    assert state(BIRDWATCHER, 1) == 1                                            # the override may force it
    assert state(EARTHQUAKE, 1) == 0
    assert why() == "it can not be forced safely: it needs something in the house the earthquake can damage."
    assert state(PROFESSIONAL_FEE, 1) == 0
    assert why() == "it needs a family member at home with a job (not one expecting a baby)."
    assert state(LITTLE_VISITOR, 0) in (0, 1)
    assert state(COUNSELOR) == 0 and why() == "it needs a family member at home with a job."   # no one: closed
    assert state(1, 1) == 0 and why() == "it needs a family member at home with a job (not one expecting a baby)."
    assert state(40) == 1 and why() == ""
    emu.write(emu.gs + 0x10C, b"\x01")                                         # a Birdhouse
    assert state(BIRDWATCHER) == 1


def test_a_forced_event_goes_through_the_games_own_chooser_and_nothing_else_changes(emu):
    event = emu.call(emu.dll_export("T_Event"), (BIRDWATCHER,))
    vtable = emu.r32(event)
    assert emu.call(emu.dll_export("T_Fire"), (BIRDWATCHER, 0)) == 0 and emu.dialogs == []
    assert emu.call(emu.dll_export("T_Fire"), (BIRDWATCHER, 1)) == 1 and emu.dialogs == [event]
    assert emu.r32(event) == vtable                                            # its own vtable back
    assert all(emu.call(emu.dll_export("T_Event"), (i,)) for i in range(1, 72))   # the list back
    assert emu.achievements == 4                                               # FireEvent's own two, twice
    assert emu.call(emu.dll_export("T_Fire"), (PROFESSIONAL_FEE, 1)) == 0      # no family member of its kind
    assert emu.call(emu.dll_export("T_Fire"), (EARTHQUAKE, 1)) == 0            # can not be forced safely
    assert emu.call(emu.dll_export("T_Fire"), (COUNSELOR, 0)) == 0             # CanFire says yes, with no one
    assert emu.dialogs == [event]
    assert emu.call(emu.dll_export("T_Fire"), (40, 0)) == 1                    # always possible: unchanged


def test_the_events_the_override_forces_only_do_their_own_effects_with_an_empty_family(emu):
    for i in (12, 13, 14, 15, 25, 26, 36, 38, 39, 45):
        assert emu.call(emu.dll_export("T_State"), (i, 1)) == 1, i
        before = struct.unpack("<f", emu.read(MONEY, 4))[0]
        award = emu.call(emu.dll_export("T_Effects"), (i,))
        after = struct.unpack("<f", emu.read(MONEY, 4))[0]
        award = award - (1 << 32) if award & 0x80000000 else award
        assert abs(after - before) in (0, abs(award)), (i, before, after, award)
        assert award in (0, 50) or i in (39, 45), (i, award)                  # #36 / #38: 10 x / 5 x a count of 0


def test_the_picker_marks_explains_and_overrides(emu):
    emu.call(emu.dll_export("T_Pick"), (WM_INITDIALOG, 0))
    assert emu.unticked == 1                                                   # unticked at the opening
    label = {data: text for text, data in emu.rows}
    assert label[BIRDWATCHER].endswith(" - not possible right now")
    assert not label[40].endswith("right now") and not label[40].endswith("override)")
    emu.sel = [d for _, d in emu.rows].index(BIRDWATCHER)
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, emu.call(emu.dll_export("T_IdOverride"))))   # not ticked: nothing
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, (1 << 16) | 760))           # LBN_SELCHANGE on the list
    assert emu.desc.endswith("\r\n\r\nNot possible right now: it needs a Birdhouse in the yard.")
    assert emu.enabled[IDOK] == 0
    box = emu.call(emu.dll_export("T_IdOverride"))
    emu.checked = 1
    emu.answers = [IDCANCEL]                                                   # the warning: Cancel
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, box))
    assert emu.unticked == 2 and emu.box_types[-1] == MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2
    assert emu.boxes[-1].startswith("With the override ticked you can pick events the game would not run right now.")
    assert emu.boxes[-1].endswith("Press OK to turn the override on, or Cancel.")
    assert emu.enabled[IDOK] == 0
    emu.answers = [IDOK]
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, box))
    label = {data: text for text, data in emu.rows}
    assert label[BIRDWATCHER].endswith(" (only with the override)")
    assert label[EARTHQUAKE].endswith(" - not possible right now")
    assert emu.enabled[IDOK] == 1 and emu.rows[emu.sel][1] == BIRDWATCHER
    assert emu.desc.endswith("\r\n\r\nNormally not possible right now (it needs a Birdhouse in the yard). With the "
                             "override it happens anyway, with the family members your family has: it may not make "
                             "story sense, and its effects happen.")
    emu.sel = [d for _, d in emu.rows].index(EARTHQUAKE)
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, (1 << 16) | 760))
    assert emu.desc.endswith("\r\n\r\nNot possible even with the override: it can not be forced safely: it needs "
                             "something in the house the earthquake can damage.")
    assert emu.enabled[IDOK] == 0
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, IDOK))                     # OK is off: nothing
    assert emu.call(emu.dll_export("T_PickPending")) == 0
    emu.sel = [d for _, d in emu.rows].index(BIRDWATCHER)
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, (1 << 16) | 760))
    emu.answers = [IDOK, IDOK]
    emu.call(emu.dll_export("T_Pick"), (WM_COMMAND, IDOK))
    assert emu.call(emu.dll_export("T_PickPending")) == BIRDWATCHER
    assert emu.call(emu.dll_export("T_PickOverride")) == 1
    assert emu.boxes[-1] == "An Event is on its way."
    # paid when the Upgrades menu closes: the record says the override was used; the game's chooser shows it
    emu.call(emu.dll_export("T_FirePicked"), (BIRDWATCHER, 1))
    log = emu.wstr(emu.call(emu.dll_export("T_Log")))
    assert log.startswith("Purchase made|-1|Item: Pick an Event\nEvent: An Event (Popup Event)\nPrice: $2000\n"
                          "Charged: $2000\nOverride: on\nChanged by: Pick an Event\n#EVENT 9|-1|-1#")
    assert struct.unpack("<f", emu.read(MONEY, 4))[0] == 8000.0 and len(emu.dialogs) == 1
    # each opening: the box unticked again, no row "only with the override"
    emu.call(emu.dll_export("T_Pick"), (WM_INITDIALOG, 0))
    assert emu.unticked == 3 and not any(t.endswith(" (only with the override)") for t, _ in emu.rows)


def test_an_override_pick_waiting_as_an_email_keeps_its_override_in_the_file(emu):
    assert emu.call(emu.dll_export("T_MailDecode"), (1,)) == 1
    assert emu.call(emu.dll_export("T_MailDecode"), (0x101,)) == 0x101
    assert emu.call(emu.dll_export("T_MailDecode"), (0x102,)) == 0x102
    signed = lambda v: v - (1 << 32) if v & 0x80000000 else v                  # noqa: E731
    # a mark or kind this build does not know: that e-mail alone is not played but given back (#220), never the file
    assert signed(emu.call(emu.dll_export("T_MailDecode"), (0x201,))) == -100
    assert signed(emu.call(emu.dll_export("T_MailDecode"), (3,))) == -100
    # opened on the computer: one picked with the override is forced, as it would have been at once
    event = emu.call(emu.dll_export("T_Event"), (BIRDWATCHER,))
    assert emu.call(emu.dll_export("T_MailOpen"), (1, BIRDWATCHER)) == 0 and emu.dialogs == []   # given back
    assert struct.unpack("<f", emu.read(MONEY, 4))[0] == 12000.0
    log = emu.wstr(emu.call(emu.dll_export("T_Log")))
    assert "Purchase refunded|-1|" in log and "Reason: It could not happen when its e-mail was opened.\n" in log
    assert "Override: on" not in log
    assert emu.call(emu.dll_export("T_MailOpen"), (0x101, BIRDWATCHER)) == 1 and emu.dialogs == [event]


def test_more_events_with_the_override_relax_as_every_random_event_can_happen(emu):
    tv = emu.call(emu.dll_export("T_MeFind"), (0,))
    adult = emu.call(emu.dll_export("T_MeFind"), (1,))
    assert tv >= 0 and adult >= 0
    home(emu, 0, 6)                                                            # only a child at home
    state = lambda k, force: emu.call(emu.dll_export("T_MeState"), (k, force))   # noqa: E731
    why = lambda: emu.wstr(emu.call(emu.dll_export("T_Why")))                     # noqa: E731
    assert state(adult, 0) == 0 and why() == "it needs a family member at home it fits (its ages and what it needs)."
    assert state(adult, 1) == 1                                                # its ages skipped, as Every Event's
    assert state(tv, 1) == 0 and why() == "it can not be forced safely: it needs a TV."   # never without a TV


def test_without_family_event_packs_no_pack_event_is_listed_picked_or_drawn(emu):
    # the owner, Q62 of 2026-12-14: the packs' events come only with the Family Event Packs row (the [Patches] value
    # FamilyEventPacks): without it MeListed leaves them out, so Pick an Event does not list them, a pick (even with
    # the override) is refused, and the natural draw's person search (MePickPerson) finds nobody
    k = emu.call(emu.dll_export("T_MePackFind"))
    plain = emu.call(emu.dll_export("T_MeFind"), (1,))
    assert k >= 0 and plain >= 0
    home(emu, 0, 30)                                                           # an adult at home
    state = lambda force: emu.call(emu.dll_export("T_MeState"), (k, force))   # noqa: E731
    listed = lambda: emu.call(emu.dll_export("T_MeListed"), (k,))            # noqa: E731
    person = lambda: emu.call(emu.dll_export("T_MePerson"), (k,)) & 0xFFFFFFFF  # noqa: E731
    emu.call(emu.dll_export("T_MePacks"), (0,))
    assert (listed(), state(0), state(1), person()) == (0, 0, 0, 0xFFFFFFFF)
    assert emu.call(emu.dll_export("T_MeListed"), (plain,)) == 1             # the rest of More Events is unchanged
    emu.call(emu.dll_export("T_MePacks"), (1,))
    assert (listed(), state(0), person()) == (1, 1, 0)


# ===================================================================== the window (resizable)
WINDOW = r'''
#include "@SOURCE@"
static INT_PTR CALLBACK Stand(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    INT_PTR handled;
    if (ResizeHook(dlg, msg, wp, lp, &handled)) return handled;
    return msg == WM_INITDIALOG;
}
static RECT Child(HWND dlg, int id) {
    RECT r; GetWindowRect(GetDlgItem(dlg, id), &r); MapWindowPoints(0, dlg, (POINT *)&r, 2); return r;
}
static void Print(HWND dlg, const char *when) {
    RECT c; GetClientRect(dlg, &c);
    printf("%s client %ld %ld\n", when, c.right, c.bottom);
    const int ids[] = { ID_PE_HEAD, ID_PE_LIST, ID_PE_DESC, ID_PE_OVERRIDE, IDOK, IDCANCEL };
    for (int id : ids) { RECT r = Child(dlg, id); printf("%s %d %ld %ld %ld %ld\n", when, id, r.left, r.top, r.right, r.bottom); }
    HWND list = GetDlgItem(dlg, ID_PE_LIST);
    printf("%s rows %d %d\n", when, (int)SendMessageW(list, LB_GETITEMHEIGHT, 0, 0),
           (int)SendMessageW(list, LB_GETITEMHEIGHT, 1, 0));
}
int main() {
    HWND dlg = CreateDialogIndirectParamW(GetModuleHandleW(0), PickEventTemplate().Get(), 0, Stand, 0);
    if (!dlg) return 2;
    HWND rows = GetDlgItem(dlg, ID_PE_LIST);
    SendMessageW(rows, LB_ADDSTRING, 0, (LPARAM)L"Rebate");
    SendMessageW(rows, LB_ADDSTRING, 0, (LPARAM)L"Birdwatcher's Delight, a long title that cannot fit on one line of "
                                               L"the list, and goes on and on so that it needs a few lines at any "
                                               L"width the window opens at (only with the override)");
    LONG style = GetWindowLongW(dlg, GWL_STYLE);
    printf("frame %d %d %d\n", (style & WS_THICKFRAME) != 0, (style & WS_MAXIMIZEBOX) != 0,
           (GetWindowLongW(dlg, GWL_EXSTYLE) & WS_EX_APPWINDOW) != 0);
    RECT w; GetWindowRect(dlg, &w);
    MINMAXINFO m = {};
    SendMessageW(dlg, WM_GETMINMAXINFO, 0, (LPARAM)&m);
    printf("window %ld %ld min %ld %ld\n", w.right - w.left, w.bottom - w.top, m.ptMinTrackSize.x, m.ptMinTrackSize.y);
    Print(dlg, "small");
    SetWindowPos(dlg, 0, 0, 0, (w.right - w.left) * 3 / 2, (w.bottom - w.top) * 3 / 2, SWP_NOMOVE | SWP_NOZORDER);
    Print(dlg, "big");
    SetWindowPos(dlg, 0, 0, 0, w.right - w.left, w.bottom - w.top, SWP_NOMOVE | SWP_NOZORDER);
    Print(dlg, "back");
    DestroyWindow(dlg);
    return 0;
}
'''


@pytest.fixture(scope="module")
def window_exe(tmp_path_factory):
    return _build(tmp_path_factory, "pick_window", "exe")


def test_the_picker_is_resizable_never_smaller_than_it_opens_and_its_controls_stay_anchored(window_exe):
    run = subprocess.run([str(window_exe)], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    lines = run.stdout.splitlines()
    assert lines[0] == "frame 1 1 1"
    w, h, mw, mh = (int(x) for x in lines[1].split()[1:3] + lines[1].split()[4:6])
    assert (mw, mh) == (w, h)                                                  # the smallest is its opening size
    rects = {}
    for line in lines[2:]:
        p = line.split()
        if p[1] in ("client", "rows"):
            rects[(p[0], p[1])] = (int(p[2]), int(p[3]))
        else:
            rects[(p[0], int(p[1]))] = tuple(int(x) for x in p[2:])
    small, big = rects[("small", "client")], rects[("big", "client")]
    assert big[0] > small[0] and big[1] > small[1]
    size = lambda r: (r[2] - r[0], r[3] - r[1])   # noqa: E731
    list_id, desc_id, ok, cancel, box, head = 760, 763, IDOK, IDCANCEL, 762, 761
    for which in (list_id, desc_id):                                           # the list and the text grow
        assert size(rects[("big", which)])[0] > size(rects[("small", which)])[0]
        assert size(rects[("big", which)])[1] > size(rects[("small", which)])[1]
    for which in (ok, cancel, box):                                            # buttons keep their size
        assert size(rects[("big", which)]) == size(rects[("small", which)])
    for when in ("small", "big", "back"):
        cw, ch = rects[(when, "client")]
        for which in (list_id, desc_id, ok, cancel, box, head):
            r = rects[(when, which)]
            assert 0 <= r[0] and r[2] <= cw and 0 <= r[1] and r[3] <= ch, (when, which, r, cw, ch)
        assert rects[(when, list_id)][2] <= rects[(when, desc_id)][0]          # side by side, never covering
        assert rects[(when, head)][3] <= rects[(when, list_id)][1]
        assert rects[(when, list_id)][3] <= rects[(when, box)][1]
        assert rects[(when, ok)][2] <= rects[(when, cancel)][0]
    for which in (list_id, desc_id, ok, cancel, box, head):                    # back to the same places
        assert rects[("back", which)] == rects[("small", which)]
    # a wrapping list (VV's): a long entry is shown in full on more lines; a wider list needs fewer of them
    short, long_ = rects[("small", "rows")]
    assert 8 < short < long_ <= 255
    assert rects[("big", "rows")][1] < long_ and rects[("big", "rows")][0] == short
    assert rects[("back", "rows")] == rects[("small", "rows")]
