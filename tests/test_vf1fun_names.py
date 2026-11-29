"""Names in vf1fun.dll's own windows (Spawn Child, Adopt Outside Child, the Family, Appearance, Villager Cheats and
Services pages): read by the patcher's one rule and stored as UTF-8 cut between whole characters, the same as
patcher/vf1_text.py. The real compiled vf1fun.dll's own code runs in Unicorn (kids_emu); Windows'
MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS) is stood in for by Python's strict UTF-8 decoder."""
import os
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import vf1_text  # noqa: E402

VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")


@pytest.fixture(scope="module")
def emu(tmp_path_factory, vanilla_dir):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    import shutil
    import kids_emu as K
    work = tmp_path_factory.mktemp("fun_build")
    shutil.copytree(ROOT / "native", work / "native")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    r = subprocess.run(["cmd.exe", "/c", str(work / "native" / "build.bat")], capture_output=True, text=True,
                       env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert r.returncode == 0, r.stdout + r.stderr
    e = K.Emu(vanilla_dir / "Virtual Families.exe", work / "build" / "vf1fun.dll", 0)

    def multi_to_wide(em):
        cp, flags, src, n, dst, size = (em.arg(i) for i in range(6))
        assert cp == 65001 and flags == 8
        try:
            text = em.read(src, n).decode("utf-8")
        except UnicodeDecodeError:
            return 0, 24
        data = text.encode("utf-16-le")
        if len(data) // 2 > size:
            return 0, 24
        em.write(dst, data)
        return len(data) // 2, 24
    e.imports["MultiByteToWideChar"] = multi_to_wide
    return e


def fit(emu, name: str, room: int) -> bytes:
    src = emu.alloc(len(name) * 4 + 4)
    emu.write(src, name.encode("utf-16-le", "surrogatepass") + b"\0\0")
    out = emu.alloc(room + 8, fill=0xCC)
    n = emu.call(emu.dll_export("VF1Fun_FitName"), (src, out, room))
    data = emu.read(out, room + 8)
    assert data[n] == 0 and data[room + 1:] == b"\xcc" * 7     # never past the room and its NUL
    return data[:n]


def name_w(emu, data: bytes, cap: int = 0x19) -> str:
    src = emu.alloc(len(data) + 4)
    emu.write(src, data + b"\0")
    return emu.wstr(emu.call(emu.dll_export("VF1Fun_NameW"), (src, cap)))


@pytest.mark.parametrize("name", ["Ann", "Zo\u00eb", "\u0130lkay \u011e\u00fcl", "\u65e5\u672c\u8a9e\u306e\u540d\u524d",
                                  "Mia \U0001f44d\U0001f3fd", "e\u0301e\u0301e\u0301", "\U0001202d\U00012000 Ninsun",
                                  "Ver" + "y" * 40 + " long"])
def test_a_typed_name_is_stored_as_the_patcher_stores_it(emu, name):
    assert fit(emu, name, 24) == vf1_text.encode(vf1_text.cut_to_bytes(name, 24))


def test_control_characters_and_lone_surrogates_are_never_stored(emu):
    assert fit(emu, "A\tB\x85C", 24) == b"ABC"
    assert fit(emu, "X\ud800Y", 24) == b"XY"


@pytest.mark.parametrize("data", [b"Smith", "Zo\u00eb".encode(), "\u65e5\u672c".encode(), b"Caf\xe9",
                                  b"\x93Hi\x94", "\U0001f44d".encode()])
def test_a_stored_name_reads_by_the_one_rule(emu, data):
    assert name_w(emu, data) == vf1_text.decode(data)


def test_a_typed_name_is_cut_to_the_one_name_limit(emu):
    """One limit for every name box: SetName's whole name (StoreTypedName) keeps at most NAME_BOX_BYTES bytes (no
    separate character cap), cut between whole characters."""
    room = vf1_text.NAME_BOX_BYTES
    assert fit(emu, "a" * 1300, room) == b"a" * room
    assert fit(emu, "a" * 1201, room) == b"a" * room and fit(emu, "a" * 1200, room) == b"a" * room
    assert fit(emu, "\u00e9" * 1300, room) == b"\xe9" * room                 # a Windows-1252 letter is one byte
    assert fit(emu, "\u65e5" * 500, room) == ("\u65e5" * (room // 3)).encode()
    assert fit(emu, "\U0001F600" * 400, room) == ("\U0001F600" * (room // 4)).encode()
    joined = "\U0001F469\u200D\U0001F469\u200D\U0001F467"
    assert fit(emu, joined * 100, room) == (joined * 66).encode()


def test_a_stored_short_form_reads_as_the_whole_name_only_through_the_text_companion(emu):
    # without vf1text.dll / vf1font.dll (TextFullName unset) a short form is shown as it is stored
    assert name_w(emu, b"Annabella Rosa...") == "Annabella Rosa..."


# --------------------------------------------------------------------------- whole names in the windows' lines
def list_name(emu, name: str, clusters: int = 40) -> str:
    src = emu.alloc(len(name) * 4 + 4)
    emu.write(src, name.encode("utf-16-le", "surrogatepass") + b"\0\0")
    return emu.wstr(emu.call(emu.dll_export("VF1Fun_ListNameW"), (src, clusters)))


def expected_list_name(name: str, clusters: int = 40) -> str:
    parts = vf1_text.clusters(name)
    if len(parts) <= clusters:
        return name
    return "".join(parts[:clusters]).rstrip(" ") + "…"


@pytest.mark.parametrize("name", [
    "Ann", "W" * 40, "W" * 41, "Bartholomew Christopher Jones-Featherstonehaugh the Third",
    "\U0001F600" * 39 + "x",                                       # 40 characters, 79 UTF-16 units: whole
    "\U0001F600" * 41,                                             # the old cut at 40 units split a surrogate pair
    "é" * 45,                                                # letters with their marks stay whole
    "\U0001F469‍\U0001F469‍\U0001F467" * 42,             # joined emoji stay whole
    "\U0001F1EF\U0001F1F5" * 41,                                   # a flag's two letters stay together
    "A" * 39 + " " + "B" * 10,                                     # a trailing space before the mark is dropped
    "\U0001202d" * 60,                                             # Cuneiform
])
def test_a_list_line_shows_the_whole_name_or_its_start_cut_between_whole_characters(emu, name):
    got = list_name(emu, name)
    assert got == expected_list_name(name)
    assert "�" not in got and got.encode("utf-16-le", "strict")      # never half a surrogate pair


def test_a_name_line_s_text_and_translation_keep_their_words(emu):
    def whole(fmt: str) -> str:
        src = emu.alloc(len(fmt) * 2 + 4)
        emu.write(src, fmt.encode("utf-16-le") + b"\0\0")
        return emu.wstr(emu.call(emu.dll_export("VF1Fun_WholeNameFormat"), (src,)))
    assert whole("Bring %.40ls back for $%d?") == "Bring %ls back for $%d?"
    assert whole("%.40ls\tHealth %d") == "%ls\tHealth %d"
    assert whole("Buy %s for %.40ls for $%d?") == "Buy %s for %ls for $%d?"
    assert whole("100%% for %.40ls") == "100%% for %ls"
    assert whole("%%.40ls stays") == "%%.40ls stays"                 # an escaped percent sign is not a name
    assert whole("Ändern: %.40ls?") == "Ändern: %ls?"                # a translation's own words are kept


def test_no_window_line_cuts_a_name_at_forty_units_any_more():
    """Every "%.40ls" left in vf1fun.dll's source is read through WholeNameFormat (its line's text stays the same, so
    its translations still match)."""
    import re
    for path in (ROOT / "native" / "vf1fun").glob("*.*"):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.strip().startswith("//"):
                continue
            if "%.40ls" in line and "WholeNameFormat(" not in line and "format[i" not in line:
                pytest.fail(f"{path.name}: a name cut at 40 UTF-16 units: {line.strip()}")
        assert not re.search(r'L"%\.40ls"', text), path.name
