"""A More Events e-mail waiting on the computer keeps its event by the event's Id, never by its place in the list
(Codex on #312: "Preserve persisted mixer indices when adding pack events").

More Events numbers its mixers after its events, so adding events (Family Event Packs) moves every mixer: a picked
"Good News From School / Work" e-mail kept in its file as place 67 would come back as "The Name That Fits". The file
(event_mail.inc, "<save folder>\\Virtual Families 1 Patcher Data\\Event Mail\\<save>.dat") now keeps a More Events
e-mail's event as 0x10000 | its Id's letter << 8 | its number (E21, P41; a mixer M01..M03), and a file of an earlier
build, which kept the place in a released list (65 events, then the 3 mixers), is read by that list. An entry whose
event this build does not have is given back alone, as before.

The source checks run everywhere; the round trips build a harness DLL that includes native/vf1fun/vf1fun.cpp and run
it with the vanilla exe in one unicorn address space (tests/kids_emu.py)."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "patcher"))
import vf1_more_events as me  # noqa: E402

NATIVE = ROOT / "native" / "vf1fun"
SOURCE = NATIVE / "vf1fun.cpp"
MAIL = (NATIVE / "event_mail.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
INC = (NATIVE / "more_events_data.inc").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

# More Events as every release with Event Mail had it (v1.13 on; ME_COUNT 65, MX_COUNT 3): the places a file of an
# earlier build keeps. The unreleased pack builds before the Ids (217a415, ME_COUNT 71) kept places of their own list:
# a tester's file from one reads its places 65-67 as the mixers (event_mail.inc says so; never a released file)
RELEASED = "E01 E02 E03 E04 E05 E06 E07 E08 E09 E10 E11 E12 E13 E14 E15 E16 E17 E18 E19 E20 P01 P02 P03 P04 P05 P06 P07 P08 P09 P10 P11 P12 P13 P14 P15 P18 P19 P20 P21 P22 P23 P24 P25 P26 E21 P27 P28 P29 P30 E22 P31 P32 P33 P34 E23 P35 E24 P36 P37 E25 E26 P38 E27 P39 E28 ".split()


def test_an_unknown_id_is_logged_as_its_letter_and_number():
    """The FP review (VF1 finding 5): a refunded entry the build does not know was logged as "event 86081"; an Id
    (0x10000 | letter << 8 | number) is logged as its letter and number, P65 style; anything else as its number."""
    tick = MAIL.split("static void EvMailPayOwed() {", 1)[1].split("\n}\n", 1)[0]
    assert ("base == EV_MAIL_MORE && (m.index & ~0xFFFF) == EV_MAIL_ID && letter >= 'A' && letter <= 'Z'") in tick
    assert 'LOG_EN(L"Unknown e-mail: kind %d, event %lc%02d")' in tick
    assert 'LOG_EN(L"Unknown e-mail: kind %d, event %d")' in tick


def _code(event_id: str) -> int:
    return 0x10000 | ord(event_id[0]) << 8 | int(event_id[1:])


def test_the_released_events_keep_their_places_and_every_id_is_in_the_table():
    ids = [ev.more.id for ev in me.events_for("VF1")]
    assert len(RELEASED) == 65 and ids[:65] == RELEASED          # events are only ever added after them
    assert len(set(ids)) == len(ids) and all(re.fullmatch(r"[EP]\d\d", i) for i in ids)
    table = re.search(r"static const unsigned short kMeIds\[ME_COUNT\] = \{([^}]*)\};", INC)
    assert table, "more_events_data.inc has no kMeIds"
    assert [int(x, 16) for x in re.findall(r"0x[0-9A-F]+", table.group(1))] == [_code(i) & 0xFFFF for i in ids]
    assert [m.id for m in me.mixers_for("VF1")] == ["M01", "M02", "M03"]


def test_the_file_keeps_the_id_and_reads_an_earlier_builds_place():
    enc = MAIL.split("static unsigned EvMailEncode(", 1)[1].split("\n}\n", 1)[0]
    assert "EvMailStored(gMail[i])" in enc
    dec = MAIL.split("static int EvMailDecode(", 1)[1].split("\n}\n", 1)[0]
    assert "EvMailMoreIndex(index)" in dec
    assert "EV_MAIL_V1_EVENTS = 65, EV_MAIL_V1_MIXERS = 3" in MAIL


# ===================================================================== emulated
HARNESS = r'''
#include "@SOURCE@"
// one More Events e-mail (kind 2), index k in this build's list: what the file keeps for it
extern "C" __declspec(dllexport) unsigned __cdecl T_Stored(int k) {
    static unsigned char buf[kMailHead + EV_MAIL_MAX * 12 + 8];
    gMailCount = 1;
    gMail[0].kind = EV_MAIL_MORE; gMail[0].index = k; gMail[0].cost = 100;
    EvMailEncode(buf, 0x1234, 99);
    gMailCount = 0;
    return OutfitGet32(buf + kMailHead + 4);
}
// a file holding one e-mail of that kind whose event is kept as raw: the index it comes back as, or -1000 when it is
// given back (an event this build does not have)
extern "C" __declspec(dllexport) int __cdecl T_Read(int kind, unsigned raw) {
    static unsigned char buf[kMailHead + EV_MAIL_MAX * 12 + 8];
    gMailCount = 1;
    gMail[0].kind = kind; gMail[0].index = 0; gMail[0].cost = 100;
    unsigned n = EvMailEncode(buf, 0x1234, 99);
    gMailCount = 0;
    OutfitPut32(buf + kMailHead + 4, raw);
    unsigned long long sum = OutfitFnv(buf, n - 8);
    OutfitPut32(buf + n - 8, (unsigned)sum);
    OutfitPut32(buf + n - 4, (unsigned)(sum >> 32));
    EvMail out[EV_MAIL_MAX], bad[EV_MAIL_MAX];
    int count = 0, badCount = 0;
    bool natural = false;
    int r = EvMailDecode(buf, n, 0x1234, 99, out, &count, &natural, bad, &badCount);
    if (r != 1) return -2000;
    return count == 1 ? out[0].index : -1000;
}
extern "C" __declspec(dllexport) int __cdecl T_Count() { return ME_COUNT; }
'''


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
    tmp_path = tmp_path_factory.mktemp("mail_ids")
    src = tmp_path / "mail_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "mail_harness.dll"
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
    e.imports.update({
        "QueryPerformanceCounter": lambda emu: (emu.w32(emu.arg(0), 1) or 1, 4),
        "GetTickCount": lambda emu: (777, 0),
        "HeapAlloc": lambda emu: (emu.alloc(max(emu.arg(2), 4)), 12), "HeapFree": lambda emu: (1, 12),
        "GetProcessHeap": lambda emu: (0x5000, 0),
    })
    return e


def _signed(v: int) -> int:
    return v - (1 << 32) if v >= 1 << 31 else v


def test_a_waiting_more_events_e_mail_keeps_its_event_across_added_events(emu):
    count = emu.call(emu.dll_export("T_Count"))
    ids = [ev.more.id for ev in me.events_for("VF1")]
    assert count == len(ids) > 65
    stored = lambda k: emu.call(emu.dll_export("T_Stored"), (k,))
    read = lambda kind, raw: _signed(emu.call(emu.dll_export("T_Read"), (kind, raw)))
    news = count + 2                                              # M03, Good News From School / Work
    assert stored(news) == _code("M03") and read(2, _code("M03")) == news
    assert stored(count) == _code("M01") and read(2, _code("M01")) == count
    p41 = ids.index("P41")
    assert stored(p41) == _code("P41") and read(2, _code("P41")) == p41
    assert stored(3) == _code(ids[3]) and read(2, stored(3)) == 3
    # a file of an earlier build: the place in the released list
    assert read(2, 67) == news                                    # Good News, never The Name That Fits
    assert read(2, 65) == count and read(2, 66) == count + 1
    assert read(2, 12) == 12 and read(2, 64) == 64
    # an event this build does not have: given back alone
    for raw in (68, 999, _code("P99"), _code("M09"), 0x20000 | ord("P") << 8 | 41):
        assert read(2, raw) == -1000, hex(raw)
    # the game's own events are kept by their number, as before
    assert read(1, 12) == 12 and read(1, 72) == -1000
    assert read(0x102, _code("M03")) == news                      # picked with the override: the same event
