"""Collectible pickups (native/vf1fun/pickups.inc): Fix Vanilla Game Bugs' exact pickups, and All Children Collect
Together.

The owner (2026-12-07, relayed from the Virtual Villagers chat): "that mushroom pixel fix in vv5 that allows all
children to collect a single mushroom without collecting other ones? i want that implemented as a default patch for
all vv and vf games for all mushrooms and collectibles!!!", and "dropping one child on a mushroom or collectible makes
all of them run over and collect it. even if it disappears, all the children will run over and collect that item
exactly once." / "the running over and collecting it part is cosmetic but they already have it. incase they get
interrupted it still counts when dropped". VF1 gets the second one too, duplicates (sold online) included.

* Exact pickups (Fix Vanilla Game Bugs): CCollectableItem::Carry (0x413EE0) removes the item of the carried kind
  NEAREST the person, out to 1,000 pixels (`mov ebx, 0xF4240` at 0x413EEB). A second person dropped on an item
  already taken (the claim is let go after about a second) removed the next item of that kind up to 1,000 pixels
  away. Carry now looks only as far as the drop reached (0x384, the drop's own 30 pixels): the real Carry runs here
  on the stock and the patched bytes, with a same-kind twin 600 pixels away (stock: the twin goes; fixed: it stays);
  a single pickup removes its own item either way.
* All Children Collect Together: the drop's call 0x441466 (ProcessNearbyCollectables 0x413420) goes through
  CollectTogether. The game's own call site, ProcessNearbyCollectables, GetNearbyCollectable, the Drop dispatcher
  (0x413630) and CCollectableItem::Drop (0x415050) run for real; only the plan steps, the clock, the feet and the
  string table are seams (the plan engine is not loaded in the emulator). Each other child at home gets one copy
  (a first one into the collection, a later one sold online), the dropped child's own pickup is the stock one, and
  the Family History record lists who got it.
"""
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

SOURCE = ROOT / "native" / "vf1fun" / "vf1fun.cpp"
PICKUPS = ROOT / "native" / "vf1fun" / "pickups.inc"
CPP = SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
INC = PICKUPS.read_text(encoding="utf-8").replace("\r\n", "\n")
MANIFEST = ROOT / "patcher" / "manifest.json"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

COLLECTABLES = 0x501858
REGISTRY = 0x500F40
MONEY = 0x50C60C
ACHIEVEMENTS = 0x5008D8
VILLAGER0 = 0x5B8898 + 0x14640
VILLAGER_SIZE = 0x145FC
COUNTS = COLLECTABLES + 0x5E0
NOW = 4321

HARNESS = r'''
#include "@SOURCE@"
static wchar_t gCapKind[64], gCapLines[20000];
static int gCapWho = -2, gCapCount;
static void __cdecl CaptureRecord(const wchar_t *kind, int who, const wchar_t *lines) {
    wcscpy_s(gCapKind, 64, kind);
    wcscpy_s(gCapLines, 20000, lines);
    gCapWho = who;
    ++gCapCount;
}
extern "C" __declspec(dllexport) void __cdecl T_InstallExact() { InstallExactPickups(); }
extern "C" __declspec(dllexport) void __cdecl T_InstallTogether() { InstallCollectTogether(); }
extern "C" __declspec(dllexport) void __cdecl T_Capture() { LogsRecord = &CaptureRecord; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Kind() { return gCapKind; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl T_Lines() { return gCapLines; }
extern "C" __declspec(dllexport) int __cdecl T_Who() { return gCapWho; }
extern "C" __declspec(dllexport) int __cdecl T_Count() { return gCapCount; }
'''


# ===================================================================== always
def test_exact_pickups_is_part_of_fix_vanilla_game_bugs():
    block = re.search(r'if \(SettingOn\(L"FixVanillaGameBugs", true\)\) \{(.*?)\n    \}', CPP, re.S).group(1)
    assert "InstallExactPickups();" in block and CPP.count("InstallExactPickups();") == 1
    assert '#include "pickups.inc"' in CPP
    body = re.search(r"static void InstallExactPickups\(\) \{.*?\n\}", INC, re.S).group(0)
    assert "0xBB, 0x40, 0x42, 0x0F, 0x00" in body and "0xBB, 0x84, 0x03, 0x00, 0x00" in body
    assert "if (BytesAre(0x413EEB, stock, sizeof stock))" in body


def test_collect_together_is_its_own_setting_off_by_default():
    assert re.search(r'if \(SettingOn\(L"AllChildrenCollectTogether", false\)\)\s*// pickups.inc\n\s*'
                     r'InstallCollectTogether\(\);', CPP)
    assert "RedirectCall(0x441466, 0x413420, (void *)&CollectTogether);" in INC
    import json
    row = next(s for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]
               if s["id"] == "AllChildrenCollectTogether")
    assert row["label"] == "All Children Collect Together" and row["default"] is False
    assert "**" in row["description"] and "(TEST)" not in row["description"]


def test_nothing_but_log_text_is_written_in_english_only():
    # every literal in pickups.inc is log text (LOG_EN): the record is in English, as every Family History record
    literals = re.findall(r'L"[^"]*"', INC)
    assert literals
    for lit in literals:
        assert f"LOG_EN({lit})" in INC, lit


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
    pe = pefile.PE(str(_vanilla_exe()))
    img = pe.get_memory_mapped_image()
    return lambda va, n: bytes(img[va - 0x400000:va - 0x400000 + n])


def _call_target(image, site):
    b = image(site, 5)
    assert b[0] == 0xE8
    return site + 5 + struct.unpack("<i", b[1:])[0]


def test_the_vanilla_sites(image):
    assert image(0x413EEB, 5) == bytes.fromhex("bb40420f00")            # Carry: mov ebx, 1000000
    assert image(0x413F60, 3) == bytes.fromhex("83f802")                # ... removes only a yard slot (< 2)
    assert image(0x413FC0, 5) == bytes.fromhex("3d84030000")            # GetNearbyCollectable: cmp eax, 0x384
    assert image(0x441460, 6) == bytes.fromhex("57b9400f5000")          # push edi; mov ecx, 0x500F40
    assert _call_target(image, 0x441466) == 0x413420                    # ProcessNearbyCollectables
    assert image(0x41357C, 5) == bytes.fromhex("6832010000")            # push 0x132 (the stock pickup)
    assert struct.unpack("<3I", image(0x4B449C, 12)) == (0x413EE0, 0x415050, 0x413F80)   # Carry, Drop, GetNearby
    assert _call_target(image, 0x48C699) == 0x486A10                    # ForgetPlans ends a carry: SetCarrying(-1)
    assert _call_target(image, 0x486A37) == 0x413630                    # ... which is the Drop that counts it
    assert image(0x41510C, 8) == bytes.fromhex("8384bee005000001")      # Drop: the collection count + 1
    assert image(0x445D87, 10) == bytes.fromhex("81bf342a000018010000")  # the drag: a child is under 0x118


# ===================================================================== emulated
@pytest.fixture(scope="module")
def harness_dll(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    _vanilla_exe()
    tmp_path = tmp_path_factory.mktemp("pickups")
    src = tmp_path / "pickups_harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", SOURCE.as_posix()), encoding="utf-8")
    dll = tmp_path / "pickups_harness.dll"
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


def villager(i):
    return VILLAGER0 + i * VILLAGER_SIZE


@pytest.fixture
def emu(harness_dll):
    exe = _vanilla_exe()
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import kids_emu
    e = kids_emu.Emu(exe, harness_dll)
    e.protects = []

    def virtual_protect(emu):
        if emu.arg(2) == 0x40:
            emu.protects.append((emu.arg(0), emu.arg(1)))
        emu.w32(emu.arg(3), 0x20)
        return 1, 16
    e.imports.update({
        "VirtualProtect": virtual_protect,
        "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
        "FlushInstructionCache": lambda emu: (1, 12),
    })
    e.feet = {}
    e.calls = []

    def feet(emu):                         # CVillager::FeetPos (thiscall, out point; ret 4)
        out = emu.arg(0)
        x, y = emu.feet[emu.ecx]
        emu.w32(out, x)
        emu.w32(out + 4, y)
        return out, 4
    e.seam_live(0x4869C0, feet)
    e.seam_live(0x423660, lambda emu: (0x7000, 0))            # the game clock's owner
    e.seam_live(0x4036D0, lambda emu: (NOW, 0))               # ... and its seconds

    def record(name, pop, value=None):
        def fn(emu):
            args = tuple(emu.arg(k) for k in range(pop // 4))
            emu.calls.append((name, emu.ecx, args))
            return value, pop
        return fn
    e.seam_live(0x48C5A0, record("ForgetPlans", 4))
    e.seam_live(0x4858D0, record("NewBehavior", 8))
    e.seam_live(0x48C910, record("PlanToGo", 16))
    e.seam_live(0x48CB50, record("Step0D", 4))
    e.seam_live(0x48DBA0, record("Step1A", 12))
    e.seam_live(0x48DC10, record("Step1B", 0))
    e.seam_live(0x48DE50, record("StartNewBehavior", 4))
    e.seam_live(0x413170, record("TrophyWon", 4))
    say = e.alloc(64)
    e.write(say, b"Found something!\0")
    e.seam_live(0x450530, lambda emu: (0x7100, 0))            # theStringManager::Get
    e.seam_live(0x44FD90, lambda emu: (emu.calls.append(("Say", emu.ecx, (emu.arg(0),))) or say, 4))

    def money_adjust(emu):                 # CMoney 0x422740 (thiscall: float amount, bool earned; ret 8)
        amount = struct.unpack("<f", struct.pack("<I", emu.arg(0)))[0]
        now = struct.unpack("<f", emu.read(MONEY, 4))[0]
        emu.write(MONEY, struct.pack("<f", now + amount))
        emu.calls.append(("Money", emu.ecx, (amount,)))
        return None, 8
    e.seam_live(0x422740, money_adjust)
    e.write(MONEY, struct.pack("<f", 100.0))
    # The collectible manager as the game builds it at start-up: its vtable, and the listener registry with it as the
    # one listener of every collectible and mess kind (0x4E-0x90: three inline pointers and the count, 16 bytes each).
    e.w32(COLLECTABLES, 0x4B449C)
    for kind in range(0x4E, 0x91):
        e.w32(REGISTRY + kind * 16, COLLECTABLES)
        e.w32(REGISTRY + kind * 16 + 0xC, 1)
    return e


def yard_item(e, i, kind, x, y):
    s = COLLECTABLES + 0x34C + i * 0x1C
    e.write(s, b"\x01")
    e.w32(s + 4, kind)
    e.w32(s + 0xC, x)
    e.w32(s + 0x10, y)
    e.w32(s + 0x14, 0xFFFFFFFF)
    e.w32(s + 0x18, 0)


def present(e, i, *, age, x=0, y=0, away=False, health=80, name=None):
    v = villager(i)
    e.write(v + 0x13574, b"\x01")
    e.write(v + 0x13578, b"\x01" if away else b"\x00")
    e.w32(v + 0x2AE0, health)
    e.w32(v + 0x2A34, age)
    e.w32(v + 0x13538, i)
    e.write(v + 0x2A44, (name or f"Kid{i}").encode() + b"\0")
    e.feet[v] = (x, y)


def slot_used(e, i):
    return e.read(COLLECTABLES + 0x34C + i * 0x1C, 1) != b"\x00"


def count(e, kind):
    return e.r32(COUNTS + 4 * (kind - 0x4E))


def drop(e, who):
    """The game's own drop call: push edi; mov ecx, 0x500F40; call 0x413420 (0x441460..0x44146B)."""
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EDI, UC_X86_REG_ESP
    e.setreg(UC_X86_REG_ESP, e.sp_top - 0x400)
    e.setreg(UC_X86_REG_EDI, villager(who))
    e.uc.emu_start(0x441460, 0x44146B, count=200_000)
    return e.reg(UC_X86_REG_EAX) & 0xFF


def carry(e, who, kind):
    """CCollectableItem::Carry, as SetCarrying calls it through the listeners."""
    return e.call(0x413EE0, args=(villager(who), kind), ecx=COLLECTABLES) & 0xFF


# ---------------------------------------------------------------- exact pickups
def _twin_setup(e):
    yard_item(e, 0, 0x50, 500, 500)
    yard_item(e, 1, 0x50, 1100, 500)       # the same kind, 600 pixels away (distance squared 360,000 < 1,000,000)
    present(e, 0, age=200, x=500, y=500)
    present(e, 1, age=200, x=500, y=500)


def test_stock_a_second_pickup_removes_a_twin_600_pixels_away(emu):
    _twin_setup(emu)
    assert carry(emu, 0, 0x50) == 1 and not slot_used(emu, 0) and slot_used(emu, 1)
    assert carry(emu, 1, 0x50) == 1
    assert not slot_used(emu, 1)           # the bug: the twin vanished


def test_fixed_the_twin_survives_and_the_pickup_still_carries(emu):
    emu.call(emu.dll_export("T_InstallExact"))
    assert emu.read(0x413EEB, 5) == bytes.fromhex("bb84030000")
    assert [a for a, _n in emu.protects] == [0x413EEB]
    _twin_setup(emu)
    assert carry(emu, 0, 0x50) == 1 and not slot_used(emu, 0)     # a single pickup: its own item, as before
    assert carry(emu, 1, 0x50) == 1 and slot_used(emu, 1)         # still carries (and is paid), the twin stays
    emu.call(emu.dll_export("T_InstallExact"))                     # a second Startup writes nothing again
    assert len(emu.protects) == 1


def test_fixed_a_pickup_at_the_drop_reach_still_takes_its_item(emu):
    emu.call(emu.dll_export("T_InstallExact"))
    yard_item(emu, 0, 0x60, 500, 500)
    present(emu, 0, age=200, x=500 + 21, y=500 + 20)              # distance squared 841 < 0x384 (900)
    carry(emu, 0, 0x60)
    assert not slot_used(emu, 0)


# ---------------------------------------------------------------- all children collect together
def _family(e):
    yard_item(e, 0, 0x50, 700, 800)                                 # Old Coins, common 3
    present(e, 0, age=8 * 20, x=702, y=801, name="Ann")            # the dropped child
    present(e, 1, age=5 * 20, x=100, y=100, name="Bob")
    present(e, 2, age=2 * 20, x=1500, y=300, name="Cid")           # a two-year-old: the youngest the game has
    present(e, 3, age=0x118, name="Teen")                          # 14: not a child
    present(e, 4, age=6 * 20, away=True, name="Away")              # at boarding school
    present(e, 5, age=6 * 20, health=0, name="Gone")
    present(e, 6, age=30 * 20, name="Mom")


def test_stock_only_the_dropped_child_collects(emu):
    _family(emu)
    assert drop(emu, 0) == 1
    assert count(emu, 0x50) == 0                                    # counted when the carry ends, not now
    behaviors = [c for c in emu.calls if c[0] == "NewBehavior"]
    assert len(behaviors) == 1 and behaviors[0][1] == villager(0) and behaviors[0][2][0] == 0x132
    assert not any(c[0] == "PlanToGo" for c in emu.calls)


def test_every_other_child_gets_one_copy_at_the_drop(emu):
    emu.call(emu.dll_export("T_InstallTogether"))
    emu.call(emu.dll_export("T_Capture"))
    assert emu.read(0x441466, 1) == b"\xE8" and _target(emu, 0x441466) != 0x413420
    _family(emu)
    progress = lambda a: emu.r32(ACHIEVEMENTS + a * 12 + 4)
    trophies = [progress(a) for a in (0x52, 0x56, 0x57)]
    assert drop(emu, 0) == 1
    # the dropped child: the stock pickup, unchanged (its own claim and "Found a new item", which carries it later)
    s0 = COLLECTABLES + 0x34C
    assert emu.r32(s0 + 0x14) == 0 and emu.r32(s0 + 0x18) == NOW and slot_used(emu, 0)
    behaviors = [c for c in emu.calls if c[0] == "NewBehavior"]
    assert len(behaviors) == 1 and behaviors[0][1] == villager(0) and behaviors[0][2][0] == 0x132
    # Bob and Cid each got one: the first into the collection, the second sold online ($5, a common one)
    assert count(emu, 0x50) == 2
    assert [c[2] for c in emu.calls if c[0] == "Money"] == [(5.0,)]
    assert abs(struct.unpack("<f", emu.read(MONEY, 4))[0] - 105.0) < 1e-6
    # ... and the trophies the game's own Drop counts: Numismatist +1 (new), Recycler and Super recycler +1 (sold)
    assert [progress(a) - t for a, t in zip((0x52, 0x56, 0x57), trophies)] == [1, 1, 1]
    # then each walks over and picks it up, for show (no carry step, so no second copy can come of it)
    for who in (1, 2):
        mine = [c for c in emu.calls if c[1] == villager(who)]
        assert [c[0] for c in mine] == ["ForgetPlans", "PlanToGo", "Step0D", "Step1A", "Step1B", "StartNewBehavior"]
        assert mine[1][2] == (700, 800, 0xC8, 0)
        assert emu.r32(villager(who) + 0x13590) == 0x132
    says = [c[2][0] for c in emu.calls if c[0] == "Say"]
    assert says == [0x444, 0x447]                                    # the stock captions: new common, then "old"
    assert emu.cstr(villager(1) + 0x13594) == "Found something!"
    for who in (3, 4, 5, 6):                                         # a teen, away, dead, an adult: nothing
        assert not any(c[1] == villager(who) for c in emu.calls)
    # one Family History record for the drop
    assert emu.call(emu.dll_export("T_Count")) == 1
    assert emu.wstr(emu.call(emu.dll_export("T_Kind"))) == "Collected together"
    assert emu.call(emu.dll_export("T_Who")) == 0
    assert emu.wstr(emu.call(emu.dll_export("T_Lines"))) == (
        "Item: Old Coins, common 3\n"
        "Collected by: Bob (new in the collection)\n"
        "Collected by: Cid (a duplicate, sold online for $5)\n"
        "How: All Children Collect Together\n")


def test_the_copies_count_even_if_nobody_ever_walks_over(emu):
    # "incase they get interrupted it still counts": the copies are in the collection before any plan step runs
    emu.call(emu.dll_export("T_InstallTogether"))
    _family(emu)
    emu.write(COUNTS + 4 * (0x50 - 0x4E), struct.pack("<I", 0))
    calls_before = len(emu.calls)
    drop(emu, 0)
    first_plan = next(i for i, c in enumerate(emu.calls) if c[0] == "PlanToGo")
    assert first_plan > calls_before and count(emu, 0x50) == 2


def test_a_second_drop_on_the_claimed_item_gives_nothing_more(emu):
    emu.call(emu.dll_export("T_InstallTogether"))
    emu.call(emu.dll_export("T_Capture"))
    _family(emu)
    drop(emu, 0)
    emu.feet[villager(1)] = (700, 800)
    assert drop(emu, 1) == 0                       # still claimed by Ann: the game finds nothing to pick
    assert count(emu, 0x50) == 2 and emu.call(emu.dll_export("T_Count")) == 1


def test_an_adult_dropped_on_it_collects_alone(emu):
    emu.call(emu.dll_export("T_InstallTogether"))
    emu.call(emu.dll_export("T_Capture"))
    _family(emu)
    emu.feet[villager(6)] = (700, 800)
    assert drop(emu, 6) == 1
    assert count(emu, 0x50) == 0 and emu.call(emu.dll_export("T_Count")) == 0
    assert not any(c[0] == "PlanToGo" for c in emu.calls)


def test_a_mess_is_not_shared(emu):
    emu.call(emu.dll_export("T_InstallTogether"))
    emu.call(emu.dll_export("T_Capture"))
    _family(emu)
    emu.write(COLLECTABLES + 0x34C, b"\x00")       # no collectible out
    mess = COLLECTABLES + 4                         # slot 2: a weed at Ann's feet
    emu.write(mess, b"\x01")
    emu.w32(mess + 4, 0x88)
    emu.w32(mess + 0xC, 702)
    emu.w32(mess + 0x10, 801)
    emu.w32(mess + 0x14, 0xFFFFFFFF)
    assert drop(emu, 0) == 1
    assert emu.call(emu.dll_export("T_Count")) == 0 and not any(c[0] == "PlanToGo" for c in emu.calls)


def test_an_only_child_writes_no_record(emu):
    emu.call(emu.dll_export("T_InstallTogether"))
    emu.call(emu.dll_export("T_Capture"))
    yard_item(emu, 0, 0x7A, 700, 800)
    present(emu, 0, age=8 * 20, x=700, y=800)
    present(emu, 6, age=30 * 20)
    assert drop(emu, 0) == 1
    assert count(emu, 0x7A) == 0 and emu.call(emu.dll_export("T_Count")) == 0


def _target(e, site):
    return site + 5 + struct.unpack("<i", e.read(site + 1, 4))[0]
