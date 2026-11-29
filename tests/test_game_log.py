"""Keep the Game's Own Log (ldwLog.txt): the setting KeepGameLog and its DLL, vf1gamelog.dll (native/vf1gamelog).

* The vanilla executable's log writer is where the DLL expects it, with the exact bytes it checks (and the "wt"
  that erases the log at every start), and its seven calls are the only ones.
* The harness (native/vf1gamelog/game_log_harness.c: the DLL's own source, built with MSVC) runs every rule: the
  line format, lines kept across runs, repeats, the per-minute cap, the roll-over at 4 MiB, safety, and the install
  over matching and differing bytes. It writes only in its own folder under %TEMP%.
* The DLL builds with /W4 /WX and exports VF1GameLog_Startup; vf1fun.dll loads it first, only with the setting on;
  the setting installs it and nothing else.
"""
import json
import os
import re
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "native" / "vf1gamelog"
SOURCE = (NATIVE / "vf1gamelog.c").read_text(encoding="utf-8")
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
WRITER_VA = 0x40B9D0
STOCK = bytes.fromhex("56578B7C240C8B37833E0075388B4608")
CALLS = {0x4027F5, 0x40B548, 0x40C818, 0x4148DA, 0x445374, 0x450367, 0x4503BE}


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


def _env(out: Path) -> dict:
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    return dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}", VF1_BUILD_DIR=str(out))


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    need_toolchain()
    out = tmp_path_factory.mktemp("game_log_build")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "native" / "build_gamelog.bat"), "harness"], capture_output=True,
                       text=True, env=_env(out))
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    return out


# ===================================================================== always
def test_the_dll_checks_the_writers_exact_bytes():
    stock = re.search(r"WRITER_STOCK\[STOCK_LENGTH\] = \{([^}]*)\}", SOURCE).group(1)
    assert bytes(int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", stock)) == STOCK
    assert re.search(r"#define WRITER_VA 0x40B9D0u", SOURCE)


def test_vf1fun_loads_it_first_and_only_with_the_setting_on():
    cpp = (ROOT / "native" / "vf1fun" / "vf1fun.cpp").read_text(encoding="utf-8")
    startup = cpp[cpp.index("void __cdecl VF1Fun_Startup() {"):]
    startup = startup[:startup.index("\n}\n")]
    first = startup.index('SettingOn(L"KeepGameLog", false)')
    assert startup.index("LoadGameLogCompanion();") > first
    for other in ("ApplyInterestRate", "InstallFeatureHooks", "LoadKidsCompanion", "LoadLogsCompanion",
                  "LoadTextCompanion", "LoadTranslationsCompanion"):
        assert startup.index(other) > first, other
    loader = cpp[cpp.index("static void LoadGameLogCompanion() {"):]
    loader = loader[:loader.index("\n}\n")]
    assert 'L"vf1gamelog.dll"' in loader and '"VF1GameLog_Startup"' in loader


def test_the_setting_installs_the_dll_and_nothing_else():
    manifest = json.loads((ROOT / "patcher" / "manifest.json").read_text(encoding="utf-8"))
    row = next(s for s in manifest["settings"] if s["id"] == "KeepGameLog")
    assert row["default"] is True and row["category"] == "main" and not row.get("requires")
    assert row["files"] == [{"source": "vf1gamelog.dll", "target": "Virtual Families 1 Patcher Files/vf1gamelog.dll"}]
    assert "Not yet tested in a running game" in row["description"]


# ===================================================================== the vanilla executable
def test_the_vanilla_writer_is_where_and_what_the_dll_expects():
    import pefile
    pe = pefile.PE(str(vanilla_exe()), fast_load=True)
    image = pe.get_memory_mapped_image()
    base = pe.OPTIONAL_HEADER.ImageBase
    at = WRITER_VA - base
    assert image[at:at + len(STOCK)] == STOCK
    assert image.count(STOCK[:10]) == 1                         # one writer in the game
    calls = {base + i for i in range(len(image) - 5)
             if image[i] == 0xE8 and base + i + 5 + struct.unpack_from("<i", image, i + 1)[0] == WRITER_VA}
    assert calls == CALLS
    # The file is opened "wt" (erased) unless the log's append flag is set, which nothing sets: "at" is the other.
    assert image[0x4B285C - base:0x4B2868 - base] == b"wt\0\0at\0\0ldwL"
    # It writes only problems: these are the formats its calls push.
    for text in (b"Font Image not found: %s\n\0", b" Missing Graphic -> %s\0", b"Seconds Timer out of bounds!\0",
                 b"String Table (sm.xml) malformed near %s\0"):
        assert text in image


# ===================================================================== built
def test_the_dll_exports_its_startup(built):
    import pefile
    pe = pefile.PE(str(built / "vf1gamelog.dll"))
    names = {e.name for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert names == {b"VF1GameLog_Startup"}
    assert pe.FILE_HEADER.Machine == 0x14C                     # 32-bit, as the game


def test_every_rule_runs_in_the_harness(built):
    r = subprocess.run([str(built / "game_log_harness.exe")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout
    assert re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", r.stdout)
    assert int(re.search(r"== (\d+) check", r.stdout).group(1)) >= 18
