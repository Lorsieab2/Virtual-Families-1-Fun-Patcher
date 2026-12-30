"""One folder per save, the native side (native/common/save_route.h): every DLL that keeps a save's file in
"Virtual Families 1 Patcher Data" asks ONE shared router where it is, and the router picks the very file
patcher/vf1_save_layout.py `route` picks (docs/per-save-folders.md section 5).

Layers (nothing here starts the game):

* always: every caller the main PC approved (vf1kids, vf1revive, vf1skin, outfits.inc, event_mail.inc, time_skip.inc,
  vf1slots, vf1last, vf1text's names.inc) asks the router for its own kind and extension, and one caller per kind the
  Python router moves; no native source but the router names the older layout's folder for a kind that moves; every
  writer logs a link; an earlier family's file is set aside in the older layout; the router's names and numbers are
  the Python router's; every set-aside of an unreadable file (".unreadable-<k>.dat": unrouted, never over another
  file) that fails is logged (vf1_route_aside_failed: the file, Windows' error, and that it was kept where it is);
* with the MSVC toolchain: tests/native_harness/save_route_harness.cpp (the router, built with /W4 /WX) runs on the
  real file system in tmp_path and gives the Python router's answer in every case -- one place, both (the one written
  last, a tie), neither (the save's own kind folder there or not), too long by one, just fitting, a junction at
  "Virtual Families 1 Patcher", Save <S>, its Data or its kind folder, a folder where a file should be, not one save's
  file, the older copies S + 20 and S + 40, a Names file, a non-ASCII save folder, a helper file (".tmp", ".new")
  beside its file and one whose own place is a real junction or symbolic link (vf1_route_helper) -- and its log line
  is the Python writer's (vf1_save_layout.log_written), word for word; a set-aside rename that REALLY fails (the file
  held open by another program; a folder, a read-only file or a junction at the name) logs its line, keeps the file
  byte for byte and writes nothing through the link, and the error words are Windows' own.

The DLLs themselves run on routed files under emulation in their own test files (test_up_to_28_children,
test_revive, test_skin_tones, test_outfit_pictures, test_time_skip, test_scrollable_item_slots, test_last_names_dll,
test_name_limit).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_long_paths as lp
import vf1_save_layout as layout

NATIVE = ROOT / "native"
ROUTER = NATIVE / "common" / "save_route.h"
HARNESS = ROOT / "tests" / "native_harness" / "save_route_harness.cpp"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
DATA, SAVES = layout.DATA, layout.SAVES

# (source, the function that names the file, its kind, its extension): the main PC's area-7 list.
CALLERS = [
    ("vf1kids/vf1kids.cpp", "SidecarPath", "Children", ".dat"),
    ("vf1revive/vf1revive.cpp", "SidecarPath", "Revive", ".dat"),
    ("vf1skin/vf1skin.cpp", "SidecarPath", "Skin Tones", ".dat"),
    ("vf1fun/outfits.inc", "OutfitPaths", "Outfits", ".dat"),
    ("vf1fun/event_mail.inc", "EvMailPaths", "Event Mail", ".dat"),
    ("vf1fun/time_skip.inc", "TimeSkipPaths", "Time Skip", ".dat"),
    ("vf1slots/vf1slots.cpp", "Paths", "Item Slots", ".dat"),
    ("vf1last/vf1last.cpp", "LastNamesPath", "Last Names", ".dat"),
    ("vf1text/names.inc", "NamesPath", "Names", ".txt"),
]
# (source, the function that writes the routed file): each logs a link it found (vf1_route_note / _note_at).
WRITERS = [
    ("vf1kids/vf1kids.cpp", "GameStateSave"),
    ("vf1revive/vf1revive.cpp", "GameStateSave"),
    ("vf1skin/vf1skin.cpp", "GameStateSave"),
    ("vf1fun/outfits.inc", "OutfitsAfterSave"),
    ("vf1fun/event_mail.inc", "EvMailWrite"),
    ("vf1fun/time_skip.inc", "TimeSkipAfterSave"),
    ("vf1slots/vf1slots.cpp", "AfterSave"),
    ("vf1last/vf1last.cpp", "WriteOut"),
    ("vf1text/names.inc", "WriteBook"),
]
# Each DLL's own source, which includes the router (an .inc is part of the .cpp that includes it).
INCLUDERS = ["vf1logs/vf1logs.cpp", "vf1kids/vf1kids.cpp", "vf1revive/vf1revive.cpp", "vf1skin/vf1skin.cpp", "vf1fun/vf1fun.cpp",
             "vf1slots/vf1slots.cpp", "vf1last/vf1last.cpp", "vf1text/vf1text.cpp"]
# What may still name the older layout's folder itself: what has one long place only (layout.NEVER_MOVED), each then
# given to the router (vf1_route_place_w).
NAMES_THE_OLDER_FOLDER = {
    "vf1fun/features.inc": "Slot <S>.ini (PatcherDataFolder)",
    "vf1fun/custom_events.inc": "every save's Custom Events",
}


def text(relative: str) -> str:
    return (NATIVE / relative).read_text(encoding="utf-8").replace("\r\n", "\n")


def body(relative: str, function: str) -> str:
    source = text(relative)
    found = re.search(rf"^static [^\n;]*\b{function}\([^)]*\) \{{\n(.*?)^\}}\n", source, re.S | re.M)
    assert found, f"{relative}: no {function}"
    return found.group(1)


def code_lines(source: str):
    """(number, the line without its // comment) of every line that is not a comment line."""
    for number, line in enumerate(source.splitlines(), 1):
        if not line.lstrip().startswith(("//", "/*", "*")):
            yield number, line.split("//")[0]


# ===================================================================== always
@pytest.mark.parametrize("relative, function, kind, ext", CALLERS, ids=[c[0] for c in CALLERS])
def test_every_caller_asks_the_router(relative, function, kind, ext):
    calls = re.findall(r'vf1_route_sidecar\(([^;]*?)\)', body(relative, function))
    assert len(calls) == 1 and calls[0].endswith(f'"{kind}", "{ext}"'), calls


def test_one_caller_per_kind_the_python_router_moves():
    assert {kind: ext for _r, _f, kind, ext in CALLERS} == layout.KINDS
    every = []
    for path in sorted(NATIVE.rglob("*")):
        if path.suffix.lower() in (".c", ".cpp", ".h", ".inc") and path != ROUTER:
            for number, line in code_lines(path.read_text(encoding="utf-8", errors="replace")):
                every += [(path.relative_to(NATIVE).as_posix(), m) for m in re.findall(r'vf1_route_sidecar\(', line)]
    assert sorted(r for r, _m in every) == sorted(r for r, *_ in CALLERS)


def test_no_native_source_builds_a_routed_path_itself():
    """Only the router names the older layout's folder for a kind that moves: no other literal "...Patcher Data",
    and no literal that is a moved kind's folder ("\\\\Children\\\\", "Item Slots\\\\")."""
    kinds = "|".join(re.escape(k) for k in layout.KINDS)
    built = []
    for path in sorted(NATIVE.rglob("*")):
        if path.suffix.lower() not in (".c", ".cpp", ".h", ".inc") or path == ROUTER:
            continue
        relative = path.relative_to(NATIVE).as_posix()
        for number, line in code_lines(path.read_text(encoding="utf-8", errors="replace")):
            for literal in re.findall(r'L?"((?:[^"\\\n]|\\.)*)"', line):
                older = "Patcher Data" in literal and relative not in NAMES_THE_OLDER_FOLDER
                kind = re.fullmatch(rf"(?:\\\\)?(?:{kinds})(?:\\\\)?", literal) and "\\\\" in literal
                if older or kind:
                    built.append(f"{relative}:{number} {literal}")
    assert built == []


def test_a_file_with_one_long_place_is_given_to_the_router():
    """The logs, the statistics, the looks, Number Names, Slot <S>.ini and the written events: each is read and written
    at the router's place (its short name once the save folder uses them)."""
    assert "vf1_route_place_w(path, (unsigned)cap);" in body("vf1fun/features.inc", "PlaceFile")
    assert "PlaceFile(out, cap, true);" in body("vf1fun/features.inc", "SidecarPath")
    assert "PlaceFile(out, cap, make);" in body("vf1fun/custom_events.inc", "CeWrittenPath")
    assert "PlaceFile(old, kCePathCap, false);" in body("vf1fun/custom_events.inc", "CeMoveWritten")
    for function in ("HistoryFile", "DailyPath"):
        assert "vf1_route_place(out, cap);" in body("vf1logs/vf1logs.cpp", function)
    for function in ("FsLogPath", "FsPath"):
        assert "file_place(out, cap);" in body("vf1stats/family_stats.h", function)
    assert "file_place(out, cap);" in body("vf1looks/looks_common.h", "DataPath")
    assert "vf1_route_file(&route, out)" in body("vf1last/vf1last.cpp", "NumbersPath")
    shared = text("common/file_place.h")
    assert "#define file_place(path, cap) vf1_route_place(path, cap)" in shared
    assert "#define file_make_parents(path) vf1_route_make_parents(path)" in shared


@pytest.mark.parametrize("relative", INCLUDERS)
def test_every_dll_that_routes_includes_the_one_router(relative):
    assert text(relative).count('#include "../common/save_route.h"') == 1


@pytest.mark.parametrize("relative, function", WRITERS, ids=[w[0] for w in WRITERS])
def test_every_writer_logs_a_link(relative, function):
    assert re.search(r"vf1_route_note(?:_at)?\(", body(relative, function))


# Each routed writer's source (the file that holds its write).
WRITER_SOURCES = ["vf1kids/vf1kids.cpp", "vf1revive/vf1revive.cpp", "vf1skin/vf1skin.cpp", "vf1fun/outfits.inc",
                  "vf1fun/event_mail.inc", "vf1fun/time_skip.inc", "vf1slots/vf1slots.cpp", "vf1last/vf1last.cpp",
                  "vf1text/names.inc"]


@pytest.mark.parametrize("relative", WRITER_SOURCES)
def test_every_writer_asks_the_router_for_its_temporary_file(relative):
    """A writer's ".tmp" is never built beside the answer by hand (a ".tmp" there that is a link would be written
    through): it asks vf1_route_temp, with the file's own link, and logs the helper's line after the move."""
    lines = [line for _n, line in code_lines(text(relative))]
    tmp = [line for line in lines if '".tmp"' in line and 'L".tmp"' not in line]
    assert tmp and all(re.search(r'vf1_route_temp\(path, [\w.]+, ".tmp", temp,', line) for line in tmp), tmp
    assert sum("vf1_route_note_at(helperLink, temp)" in line for line in lines) == len(tmp)


def test_the_only_wide_temporary_file_is_vf1lasts_note_beside_the_dll():
    """vf1last's note (vf1last.new-family.txt, beside the DLL, never in a save's folder: no router) is the one file
    written through a wide ".tmp": removed before it is made (a link there removed, never written through), then
    moved over the note."""
    for relative in WRITER_SOURCES:
        wide = [line for _n, line in code_lines(text(relative)) if 'L".tmp"' in line]
        assert len(wide) == (1 if relative == "vf1last/vf1last.cpp" else 0), (relative, wide)
    mark = body("vf1last/vf1last.cpp", "Mark")
    assert mark.index("DeleteFileW(helper)") < mark.index("CreateFileW(helper")
    assert "MoveFileExW(helper, note, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)" in mark


def test_an_earlier_familys_file_is_set_aside_in_the_older_layout():
    """An earlier family's ".earlier-<k>.dat" never moves (docs/per-save-folders.md section 3): set aside beside the
    older layout's place, its folders made when the file was in the save's own folder."""
    slots = body("vf1slots/vf1slots.cpp", "AfterSave")
    assert 'MoveAside(other, "earlier", gRoute.older, &error)' in slots and "vf1_route_make_older_folders(&gRoute)" in slots
    # both layouts' files (rule 5) are set aside, routed again after each (Codex, PR #319); written where first routed
    assert "for (int k = 0; k < 3 && there && !ours; ++k)" in slots
    assert "if (!Paths(state, slot, data, folder, other))" in slots and "gRoute = first;" in slots
    # vf1kids, vf1revive, vf1skin: the other layout's copy their rotation never reached is set aside too
    for dll in ("vf1kids/vf1kids.cpp", "vf1revive/vf1revive.cpp", "vf1skin/vf1skin.cpp"):
        assert "&& SetAsideUnreached(state, slot, path);" in body(dll, "GameStateSave"), dll
    # vf1last's Last Names file goes to the router's older place; the Number Names file stays beside itself.
    last = body("vf1last/vf1last.cpp", "SetAsideAll")
    # both layouts' files (rule 5) are set aside: routed again after each, as the next read would be
    assert "for (int k = 0; k < 3 && KindPaths(kind, slot, path, sizeof path, base, sizeof base) && Exists(path); ++k)" \
        in last
    assert "if (!MoveAside(path, kind == KIND_LAST ? &Route : nullptr, nullptr, moved, sizeof moved, say)) return false;" \
        in last
    assert "if (kind == KIND_NUMBERS) return NumbersPath(slot, path, cap, base, baseCap);" in body("vf1last/vf1last.cpp", "KindPaths")
    assert "for (int kind = KIND_LAST; kind <= KIND_NUMBERS; ++kind)" in body("vf1last/vf1last.cpp", "NewFamily")
    aside = body("vf1last/vf1last.cpp", "MoveAside")
    assert "const char *base = as ? as : route ? route->older : path;" in aside and "Copy(aside, base, n - 4);" in aside
    assert "if (route && route->own) vf1_route_make_older_folders(route);" in aside


def test_the_router_keeps_the_python_routers_names_and_numbers():
    header = ROUTER.read_text(encoding="utf-8")
    assert f'#define VF1_ROUTE_DATA "{layout.DATA}"' in header
    assert f'#define VF1_ROUTE_SAVES "{layout.SAVES}"' in header
    assert f"#define VF1_ROUTE_MAX_PATH {layout.MAX_PATH}" in header
    assert f"#define VF1_ROUTE_HELPER_ROOM {layout.HELPER_ROOM}" in header
    assert '"\\\\Save "' in header and '"Data"' in header and layout.SAVE_DATA == "Data"
    # kernel32 only, no C runtime: every DLL can include it
    assert re.findall(r"#include <([^>]+)>", header) == ["windows.h"]


def test_the_link_line_is_the_python_routers():
    """The line a native writer logs when a link kept it in the older layout is the Python router's, word for word
    (vf1_save_layout.LINK_WRITTEN, docs/per-save-folders.md section 5 rule 1): the router's pieces around the link, the
    file's name and the older folder."""
    header = ROUTER.read_text(encoding="utf-8")
    pieces = re.search(r'found\[\] = "([^"]*)", so\[\] = "([^"]*)",\s*written\[\] = "([^"]*)", instead\[\] = "([^"]*)"',
                       header)
    native = (pieces.group(1) + "{link}" + pieces.group(2) + "{file}" + pieces.group(3) + "{older}"
              + pieces.group(4).replace("\\r\\n", ""))
    assert native == layout.LINK_WRITTEN


# Every set-aside of an unreadable file ("<name>.unreadable-<k>.dat", the main PC's ruling): (source, function).
# event_mail.inc and time_skip.inc set theirs aside through outfits.inc's OutfitMoveAside.
SET_ASIDES = [("vf1kids/vf1kids.cpp", "MoveAside"), ("vf1revive/vf1revive.cpp", "MoveAside"),
              ("vf1skin/vf1skin.cpp", "MoveAside"), ("vf1fun/outfits.inc", "OutfitMoveAside")]


def silent_set_aside_failures(code: str, logger: str = "vf1_route_aside_failed") -> list[str]:
    """Every way out of a set-aside function `code` (its body) that leaves the file where it was without logging it:
    each `return false` must come right after `logger` (vf1_route_aside_failed; an earlier family's file:
    vf1_route_earlier_aside_failed)."""
    lines = [line.strip() for _n, line in code_lines(code) if line.strip()]
    return [line for i, line in enumerate(lines)
            if re.search(r"\breturn false;", line)
            and not (i > 0 and re.fullmatch(r"(?:if \(say\) )?" + re.escape(logger) + r"\(path, \w+\);",
                                            lines[i - 1]))]


@pytest.mark.parametrize("relative, function", SET_ASIDES, ids=[s[0] for s in SET_ASIDES])
def test_a_set_aside_that_fails_is_never_silent(relative, function):
    """The main PC's ruling: the set-aside stays unrouted (beside the file, where it was read) and never replaces
    anything (no MOVEFILE_REPLACE_EXISTING), but a rename that fails is logged: vf1_route_aside_failed names the file,
    Windows' error (its number and words) and says the file was kept where it is, in the DLL's own log."""
    code = body(relative, function)
    assert re.findall(r"vf2_long_MoveFileEx\(([^()]*)\)", code) == ["path, aside, 0"]
    assert ".unreadable-" in code and "vf1_route_" not in code.replace("vf1_route_aside_failed(", "")
    assert silent_set_aside_failures(code) == []
    assert code.count("vf1_route_aside_failed(path, ") == 1


def test_the_item_slots_set_aside_that_fails_is_never_silent():
    """vf1slots' MoveAside also sets an earlier family's file aside (".earlier-<k>.dat", its own rule): the unreadable
    one's failure is logged where it is asked for, with the error MoveAside gives back."""
    move = body("vf1slots/vf1slots.cpp", "MoveAside")
    assert re.findall(r"vf2_long_MoveFileEx\(([^()]*)\)", move) == ["path, aside, 0"]
    assert move.count("if (error) *error = ") == 2
    load = body("vf1slots/vf1slots.cpp", "AfterLoad")
    asked = load.index('MoveAside(path, "unreadable", 0, &error)')
    assert re.search(r"\} else \{\s*vf1_route_aside_failed\(path, error\);", load[asked:])


def test_an_earlier_familys_set_aside_that_fails_is_never_silent():
    """The same rule for an earlier family's file (".earlier-<k>.dat", set aside in the older layout's folder and never
    moved again): a rename that fails is logged with vf1_route_earlier_aside_failed (the file, Windows' error and its
    words, kept where it is), in vf1last.log (its Last Names and Number Names files) and vf1slots.log."""
    move = body("vf1last/vf1last.cpp", "MoveAside")
    assert re.findall(r"vf2_long_MoveFileEx\(([^()]*)\)", move) == ["path, aside, 0"]
    assert ".earlier-" in move and "static bool MoveAside(" in text("vf1last/vf1last.cpp")
    assert silent_set_aside_failures(move, "vf1_route_earlier_aside_failed") == []
    assert move.count("vf1_route_earlier_aside_failed(path, ") == 1
    # a quiet "return" (none left to set aside) is only the "no file" one
    quiet = [line.strip() for _n, line in code_lines(move) if re.search(r"\breturn\b(?! false)", line)]
    assert quiet == ["if (vf2_long_GetFileAttributes(path) == INVALID_FILE_ATTRIBUTES) return true;",
                     "if (vf2_long_MoveFileEx(path, aside, 0)) return true;"]
    # the new family's loop stops at the first failure: logged once, not once for each try; a try again after it was
    # said (InUse) is quiet (`say` false), and only then
    family = body("vf1last/vf1last.cpp", "SetAsideAll")
    assert re.search(r"if \(!MoveAside\(path, [^;]*, say\)\) return false;", family)
    assert "bool fileLeft = !SetAsideAll(kind, slot, true, false, stuck" in body("vf1last/vf1last.cpp", "NewFamily")
    assert "if (!SetAsideAll(kind, slot, !said, true, stuck" in body("vf1last/vf1last.cpp", "InUse")
    save = body("vf1slots/vf1slots.cpp", "AfterSave")
    asked = save.index('MoveAside(other, "earlier", gRoute.older, &error)')
    assert re.match(r"MoveAside\(other, \"earlier\", gRoute.older, &error\)\) \{\s*vf1_route_earlier_aside_failed\("
                    r"other, error\);", save[asked:])


def test_event_mail_and_time_skip_set_aside_only_through_outfits():
    for relative in ("vf1fun/event_mail.inc", "vf1fun/time_skip.inc"):
        code = "\n".join(line for _n, line in code_lines(text(relative)))
        assert "OutfitMoveAside(path)" in code and ".unreadable-" not in code, relative


def test_the_silent_set_aside_scan_finds_a_silent_one():
    assert silent_set_aside_failures(
        "    if (n < 4) return false;\n"
        "        if (MoveFileExA(path, aside, 0)) return true;\n"
        "        if (GetLastError() != ERROR_ALREADY_EXISTS) return false;\n"
        "    vf1_route_aside_failed(path, error);\n"
        "    return false;\n") == ["if (n < 4) return false;", "if (GetLastError() != ERROR_ALREADY_EXISTS) return false;"]


# ===================================================================== the router on the real file system
@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("save_route")
    exe = out / "save_route_harness.exe"
    script = out / "build.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX /GS "{HARNESS}" /Fo"{out}\\\\" /Fe"{exe}" /link kernel32.lib || exit /b 1\r\n',
        encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    r = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                       env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert r.returncode == 0, r.stdout + r.stderr
    return exe


def ask(exe: Path, save_file: Path, kind: str, ext: str, mode: str = "route", *more: str) -> dict:
    r = subprocess.run([str(exe), mode, str(save_file), kind, ext, *more], capture_output=True)
    assert r.returncode == 0, (r.returncode, r.stderr)
    lines = r.stdout.decode("mbcs").replace("\r\n", "\n").split("\n")
    keys = ("own", "path", "folder", "parent", "older", "olderFolder", "olderParent", "link", "helper", "helperLink")
    return dict(zip(keys, lines))


def older(save: Path, kind: str, number: int, ext: str = ".dat") -> Path:
    return save / DATA / kind / f"Virtual Families{number}.ldw{ext}"


def own(save: Path, kind: str, number: int, ext: str = ".dat") -> Path:
    return save / SAVES / f"Save {(number - 1) % 20 + 1}" / "Data" / kind / f"Virtual Families{number}.ldw{ext}"


def put(path: Path, written_ns: int | None = None) -> Path:
    lp.long_path(path).parent.mkdir(parents=True, exist_ok=True)
    lp.long_path(path).write_bytes(b"x")
    if written_ns is not None:
        os.utime(lp.long_path(path), ns=(written_ns, written_ns))
    return path


@pytest.fixture
def junction(tmp_path):
    made: list[Path] = []

    def make(link: Path, target: Path) -> Path:
        link.parent.mkdir(parents=True, exist_ok=True)
        target.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if r.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {r.stdout}{r.stderr}".strip())
        made.append(link)
        return link

    try:
        yield make
    finally:
        for link in reversed(made):
            if lp.is_link(link):
                os.rmdir(link)


def agree(exe: Path, save: Path, kind: str = "Children", number: int = 1, ext: str = ".dat") -> dict:
    """The native answer for save file `number`'s file of `kind`, checked against the Python router's."""
    answer = ask(exe, save / f"Virtual Families{number}.ldw", kind, ext)
    expected = layout.route(older(save, kind, number, ext))
    assert answer["path"] == str(expected)
    assert answer["older"] == str(older(save, kind, number, ext))
    assert answer["own"] == ("1" if expected != older(save, kind, number, ext) else "0")
    assert answer["folder"] == str(Path(answer["path"]).parent)
    assert answer["parent"] == str(Path(answer["path"]).parent.parent)
    assert answer["olderFolder"] == str(older(save, kind, number, ext).parent)
    assert answer["olderParent"] == str(save / DATA)
    return answer


T1, T2, T3 = 1_000_000_000_000_000_000, 2_000_000_000_000_000_000, 3_000_000_000_000_000_000


def test_nothing_there_the_older_place(harness, tmp_path):
    assert agree(harness, tmp_path)["own"] == "0"


def test_only_the_older_place_has_it(harness, tmp_path):
    put(older(tmp_path, "Children", 1))
    own(tmp_path, "Children", 1).parent.mkdir(parents=True)               # even after the move
    assert agree(harness, tmp_path)["own"] == "0"


def test_only_the_saves_own_place_has_it(harness, tmp_path):
    put(own(tmp_path, "Children", 1))
    assert agree(harness, tmp_path)["own"] == "1"


@pytest.mark.parametrize("older_ns, own_ns, used", [(T2, T1, "0"), (T1, T2, "1"), (T3, T3, "1")],
                         ids=["older-written-last", "own-written-last", "a-tie"])
def test_both_have_it_the_one_written_last(harness, tmp_path, older_ns, own_ns, used):
    put(older(tmp_path, "Children", 1), older_ns)
    put(own(tmp_path, "Children", 1), own_ns)
    assert agree(harness, tmp_path)["own"] == used


def test_neither_and_the_saves_own_kind_folder_is_there(harness, tmp_path):
    own(tmp_path, "Children", 1).parent.mkdir(parents=True)
    assert agree(harness, tmp_path)["own"] == "1"


def test_neither_and_only_another_kinds_folder_is_there(harness, tmp_path):
    own(tmp_path, "Original Looks", 1).parent.mkdir(parents=True)          # vf1logs and the looks DLLs make Data
    assert agree(harness, tmp_path)["own"] == "0"


@pytest.mark.parametrize("number", [21, 23, 41, 45])
def test_the_older_copies_go_with_their_slot(harness, tmp_path, number):
    put(own(tmp_path, "Revive", number))
    answer = agree(harness, tmp_path, "Revive", number)
    assert answer["own"] == "1" and f"\\Save {(number - 1) % 20 + 1}\\Data\\Revive\\" in answer["path"]


@pytest.mark.parametrize("number", [0, 6, 20, 26, 46, 61])
def test_not_one_saves_file_stays_where_it_is(harness, tmp_path, number):
    for slot in range(1, 6):
        (tmp_path / SAVES / f"Save {slot}" / "Data" / "Children").mkdir(parents=True, exist_ok=True)
    assert agree(harness, tmp_path, number=number)["own"] == "0"


def test_a_names_file_is_text(harness, tmp_path):
    put(own(tmp_path, "Names", 2, ".txt"))
    assert agree(harness, tmp_path, "Names", 2, ".txt")["own"] == "1"


def test_a_folder_where_a_file_should_be(harness, tmp_path):
    put(older(tmp_path, "Children", 1), T3)
    own(tmp_path, "Children", 1).mkdir(parents=True)                        # both "there", not both files
    agree(harness, tmp_path)
    (tmp_path / "b" / DATA / "Children" / "Virtual Families1.ldw.dat").mkdir(parents=True)
    put(own(tmp_path / "b", "Children", 1), T1)
    agree(harness, tmp_path / "b")


@pytest.mark.parametrize("spare, own_used", [(0, "0"), (1, "1")], ids=["too-long-by-one", "just-fits"])
def test_the_path_limit(harness, tmp_path, spare, own_used):
    """A save's own place is used only when its length plus 32 is below 260, as the Python router counts it."""
    room = layout.MAX_PATH - layout.HELPER_ROOM - len(str(own(tmp_path, "Children", 1))) - 1 - spare
    save = tmp_path / ("d" * room)
    assert layout._fits(own(save, "Children", 1)) == bool(spare)
    put(own(save, "Children", 1), T3)
    put(older(save, "Children", 1), T1)
    assert agree(harness, save)["own"] == own_used


@pytest.mark.parametrize("linked", [(), ("Save 1",), ("Save 1", "Data"), ("Save 1", "Data", "Children")],
                         ids=["at-the-saves-folder", "at-save-1", "at-its-data", "at-its-kind-folder"])
def test_a_link_on_the_way_keeps_the_older_place(harness, tmp_path, junction, linked):
    save = tmp_path / "save"
    link = save / SAVES
    for part in linked:
        link = link / part
    junction(link, tmp_path / "Outside")
    put(own(save, "Children", 1), T3)                                         # behind the link, written last
    answer = agree(harness, save)
    assert answer["own"] == "0" and answer["link"] == str(link) == str(layout.link_in_the_way(own(save, "Children", 1)))
    put(older(save, "Children", 1), T1)
    assert agree(harness, save)["link"] == str(link)


def test_a_writer_logs_the_link_it_found(harness, tmp_path, junction):
    save = tmp_path / "save"
    link = junction(save / SAVES / "Save 1", tmp_path / "Outside")
    (link / "Data" / "Children").mkdir(parents=True)
    log = harness.with_suffix(".log")
    before = log.read_bytes() if log.exists() else b""
    ask(harness, save / "Virtual Families1.ldw", "Children", ".dat", mode="note")
    line = log.read_bytes()[len(before):].decode("mbcs")
    assert line == layout.log_written(older(save, "Children", 1)) + "\r\n"     # the Python writer's very line
    assert line.startswith(f"A link (a junction or a symbolic link) was found at {SAVES}\\Save 1, so ")
    ask(harness, save / "Virtual Families2.ldw", "Children", ".dat", mode="note")   # no link for slot 2: nothing
    assert log.read_bytes()[len(before):].decode("mbcs") == line



def helper_answer(exe: Path, save: Path, suffix: str, kind: str = "Children", number: int = 1,
                  ext: str = ".dat") -> tuple[dict, str]:
    """The native place of save file `number`'s helper file (its name plus `suffix`: vf1_route_helper), checked
    against the Python router's (route of the helper's older place), and the line its writer logged ("" none)."""
    log = exe.with_suffix(".log")
    before = log.read_bytes() if log.exists() else b""
    answer = ask(exe, save / f"Virtual Families{number}.ldw", kind, ext, "helper", suffix)
    olders = older(save, kind, number, ext)
    olders = olders.with_name(olders.name + suffix)
    assert answer["helper"] == str(layout.route(olders))
    return answer, (log.read_bytes() if log.exists() else b"")[len(before):].decode("mbcs")


@pytest.mark.parametrize("suffix", [".tmp", ".new"])
@pytest.mark.parametrize("how", ["junction", "symbolic-link"])
def test_a_helper_file_that_is_a_link_is_never_used(harness, tmp_path, junction, how, suffix):
    """Python's router checks the helper file's own place too (vf1_save_layout._link_at): the file itself is ordinary
    and routed to the save's own place, but its helper there (".tmp", ".new") is a link, a REAL junction or symbolic
    link. The native router gives the helper's older place, never anything through the link, the link it found, and
    the writer's line is the Python writer's (log_written of the helper's older place), word for word; the file itself
    still routes to the save's own place, as Python's does."""
    save = tmp_path / "save"
    put(own(save, "Children", 1), T3)
    put(older(save, "Children", 1), T1)
    helper = own(save, "Children", 1)
    helper = helper.with_name(helper.name + suffix)
    if how == "junction":
        junction(helper, tmp_path / "Outside")
    else:
        outside = put(tmp_path / "Outside.dat")
        try:
            os.symlink(outside, helper)
        except OSError as exc:
            pytest.skip(f"a symbolic link cannot be made here: {exc}")
        assert lp.is_link(helper)
    assert agree(harness, save)["own"] == "1"                                  # the file: the save's own place
    answer, line = helper_answer(harness, save, suffix)
    olders = older(save, "Children", 1)
    assert answer["helper"] == str(olders.with_name(olders.name + suffix))
    assert answer["helperLink"] == str(helper) == str(layout.link_in_the_way(helper))
    assert line == layout.log_written(olders.with_name(olders.name + suffix)) + "\r\n"
    assert line.startswith(f"A link (a junction or a symbolic link) was found at {helper.relative_to(save)}, so ")
    assert layout.log_written(olders) is None                                   # the file's own way has no link


@pytest.mark.parametrize("older_ns, own_ns", [(T2, T1), (T1, T2), (None, T1), (T1, None)],
                         ids=["older-written-last", "own-written-last", "only-own", "only-older"])
def test_a_helper_file_goes_where_its_file_goes(harness, tmp_path, older_ns, own_ns):
    """No link: the helper is beside the file, wherever the router puts it, as the Python router says, and no line."""
    if older_ns is not None:
        put(older(tmp_path, "Children", 1), older_ns)
    if own_ns is not None:
        put(own(tmp_path, "Children", 1), own_ns)
    answer = agree(harness, tmp_path)
    found, line = helper_answer(harness, tmp_path, ".tmp")
    assert found["helper"] == answer["path"] + ".tmp" and found["helperLink"] == "" and line == ""


def test_a_link_on_the_files_way_is_the_helpers_too(harness, tmp_path, junction):
    """A link on the way to the file's own place (here its kind folder) is the one the helper's line names too, as
    Python's _link_at gives it (the file's first)."""
    save = tmp_path / "save"
    link = junction(own(save, "Children", 1).parent, tmp_path / "Outside")
    found, line = helper_answer(harness, save, ".tmp")
    olders = older(save, "Children", 1)
    assert found["helperLink"] == found["link"] == str(link)
    assert line == layout.log_written(olders.with_name(olders.name + ".tmp")) + "\r\n"



@pytest.mark.parametrize("where", ["at-save-1", "at-the-helper"])
def test_a_link_on_the_way_to_a_place_too_long_is_still_logged(harness, tmp_path, junction, where):
    """The save's own place is too long by one (never used: the older place), but a link is on the way to it, at
    Save 1 or at the helper file's own place: Python's log_written looks at links only, whatever the length, so the
    native router still finds the link and its writer logs the very same line, for the file and for its helper."""
    room = layout.MAX_PATH - layout.HELPER_ROOM - len(str(own(tmp_path, "Children", 1))) - 1
    save = tmp_path / ("d" * room)
    file = own(save, "Children", 1)
    assert not layout._fits(file)
    if where == "at-save-1":
        link = junction(save / SAVES / "Save 1", tmp_path / "Outside")
        (link / "Data" / "Children").mkdir(parents=True)
    else:
        put(file, T3)
        link = junction(file.with_name(file.name + ".tmp"), tmp_path / "Outside")
    olders = older(save, "Children", 1)
    log = harness.with_suffix(".log")
    before = log.read_bytes() if log.exists() else b""
    answer = ask(harness, save / "Virtual Families1.ldw", "Children", ".dat", mode="note")
    assert answer["own"] == "0" and answer["path"] == str(layout.route(olders)) == str(olders)
    line = log.read_bytes()[len(before):].decode("mbcs")
    expected = layout.log_written(olders)
    assert line == ("" if expected is None else expected + "\r\n")
    assert answer["link"] == ("" if where == "at-the-helper" else str(link))
    found, helper_line = helper_answer(harness, save, ".tmp")
    assert found["helperLink"] == str(link)
    assert helper_line == layout.log_written(olders.with_name(olders.name + ".tmp")) + "\r\n"


def test_a_non_ascii_save_folder(harness, tmp_path):
    name = "Zoë Família"
    try:
        name.encode("mbcs", "strict")
    except UnicodeEncodeError:
        pytest.skip("this computer's ANSI code page cannot say the name")
    save = tmp_path / name
    put(own(save, "Skin Tones", 3))
    assert agree(harness, save, "Skin Tones", 3)["own"] == "1"


# ---------------------------------------------------------------- a set-aside that fails (the main PC's ruling)
# Windows' own English words for the errors a rename beside the file gives (save_route.h vf1_route_error_words).
WORDS = {
    2: "The system cannot find the file specified",
    3: "The system cannot find the path specified",
    5: "Access is denied",
    19: "The media is write protected",
    21: "The device is not ready",
    32: "The process cannot access the file because it is being used by another process",
    33: "The process cannot access the file because another process has locked a portion of the file",
    80: "The file exists",
    123: "The filename, directory name, or volume label syntax is incorrect",
    161: "The specified path is invalid",
    183: "Cannot create a file when that file already exists",
    206: "The filename or extension is too long",
}


def aside_line(path: Path, error: int, words: str | None = None) -> str:
    return (f"The unreadable file {path} could not be set aside (Windows error {error}: "
            f"{WORDS[error] if words is None else words}), so it was kept where it is.\r\n")


def logged(exe: Path, *args: str, stdin: str = "") -> tuple[str, str]:
    """What the harness printed and the line(s) it appended to its log ("<exe>.log", as a DLL's own log)."""
    log = exe.with_suffix(".log")
    before = log.read_bytes() if log.exists() else b""
    r = subprocess.run([str(exe), *args], input=stdin.encode("mbcs"), capture_output=True)
    assert r.returncode == 0, (r.returncode, r.stderr)
    return r.stdout.decode("mbcs").strip(), (log.read_bytes() if log.exists() else b"")[len(before):].decode("mbcs")


def damaged(tmp_path: Path) -> tuple[Path, bytes]:
    file = put(older(tmp_path / "save", "Children", 1))
    data = b"VF1KIDS damaged \x00\xff" * 7
    file.write_bytes(data)
    return file, data


def aside_name(file: Path, k: int = 1) -> Path:
    return file.with_name(file.name[:-len(".dat")] + f".unreadable-{k}.dat")


def test_a_set_aside_of_a_file_another_program_holds_is_logged_and_kept(harness, tmp_path):
    """A REAL failing rename: another program holds the unreadable file open (no FILE_SHARE_DELETE), so the DLLs'
    MoveFileExA(file, "<name>.unreadable-1.dat", 0) fails. The line names the file, Windows' error 32 and its words,
    and says it was kept where it is; the file is still there, byte for byte, and nothing was made beside it."""
    file, data = damaged(tmp_path)
    with open(file, "rb"):
        out, line = logged(harness, "aside", stdin=f"{file}\t{aside_name(file)}\n")
    assert out == "kept 32"
    assert line == aside_line(file, 32)
    assert file.read_bytes() == data and not aside_name(file).exists()


@pytest.mark.parametrize("what", ["folder", "read-only file", "junction"])
def test_a_set_aside_name_that_is_taken_is_never_written_over_or_through(harness, tmp_path, junction, what):
    """A folder, a read-only file or a junction (to a folder outside) already at "<name>.unreadable-1.dat": the
    rename refuses (Windows error 183: the DLLs then try the next number), the refusal's line is logged, the file
    stays where it was, byte for byte, and nothing was written over the name or through the link."""
    file, data = damaged(tmp_path)
    name = aside_name(file)
    outside = tmp_path / "Outside"
    if what == "folder":
        name.mkdir()
    elif what == "read-only file":
        name.write_bytes(b"kept")
        os.chmod(name, 0o444)
    else:
        junction(name, outside)
    try:
        out, line = logged(harness, "aside", stdin=f"{file}\t{name}\n")
        assert out == "kept 183"
        assert line == aside_line(file, 183)
        assert file.read_bytes() == data
        if what == "folder":
            assert name.is_dir() and not any(name.iterdir())
        elif what == "read-only file":
            assert name.read_bytes() == b"kept"
        else:
            assert lp.is_link(name) and not any(outside.iterdir())
    finally:
        if what == "read-only file":
            os.chmod(name, 0o666)


def test_a_set_aside_that_works_logs_nothing(harness, tmp_path):
    file, data = damaged(tmp_path)
    out, line = logged(harness, "aside", stdin=f"{file}\t{aside_name(file)}\n")
    assert (out, line) == ("moved", "") and aside_name(file).read_bytes() == data and not file.exists()


def windows_speaks_english() -> bool:
    import ctypes
    return ctypes.FormatError(5) == "Access is denied."


def test_the_error_words_are_windows_own(harness, tmp_path):
    """The router's table is Windows' own English words (FormatMessage), without the final period; an error not in
    it gets FormatMessage's words."""
    import ctypes
    if not windows_speaks_english():
        pytest.skip("Windows here does not give its error words in English")
    file = tmp_path / "Virtual Families1.ldw.dat"
    for error, words in WORDS.items():
        assert words == ctypes.FormatError(error).rstrip(". ")
        assert logged(harness, "asideerror", str(file), str(error))[1] == aside_line(file, error)
    other = 1224                    # not in the table: a user-mapped section
    assert logged(harness, "asideerror", str(file), str(other))[1] == aside_line(
        file, other, ctypes.FormatError(other).rstrip(". "))


def earlier_line(path: Path, error: int) -> str:
    return (f"The earlier family's file {path} could not be set aside (Windows error {error}: {WORDS[error]}), so it "
            "was kept where it is.\r\n")


def test_an_earlier_familys_file_that_cannot_be_set_aside_is_logged_and_kept(harness, tmp_path):
    """A REAL failing rename of an earlier family's file (vf1last, vf1slots: "<name>.earlier-<k>.dat"): another program
    holds it open, MoveFileExA fails with 32, and vf1_route_earlier_aside_failed names the file, the error and its words,
    and says it was kept where it is; the file is still there, byte for byte, and nothing was made beside it."""
    file = put(older(tmp_path / "save", "Last Names", 3))
    data = b"VF1 LAST NAMES v1\nrule\tmother\nused\tOldname\n"
    file.write_bytes(data)
    earlier = file.with_name(file.name[:-len(".dat")] + ".earlier-1.dat")
    with open(file, "rb"):
        out, line = logged(harness, "earlieraside", stdin=f"{file}\t{earlier}\n")
    assert out == "kept 32"
    assert line == earlier_line(file, 32)
    assert file.read_bytes() == data and not earlier.exists()
    assert logged(harness, "earliererror", str(file), "206")[1] == earlier_line(file, 206)


@pytest.mark.parametrize("name, moved", [("Custom Events/Written Events.dat", "Events/Written.dat"),
                                         ("Slot 1.ini", "Save 1/Settings.ini")])
def test_a_save_folder_with_letters_the_ansi_code_page_lacks_uses_its_short_names_too(harness, tmp_path, name, moved):
    """The wide path has no ANSI spelling then, so it is routed by the save folder's 8.3 name."""
    import ctypes
    save = tmp_path / "Family \u0416\u5bb6\u65cf" / "LDW" / "Virtual Families"
    save.mkdir(parents=True)
    room = ctypes.create_unicode_buffer(400)
    ctypes.windll.kernel32.GetShortPathNameW(str(save), room, 400)
    if not room.value.isascii():
        pytest.skip("this drive keeps no 8.3 names")
    long, short = save / DATA / name, save / "Patcher" / moved

    def placed() -> bytes:
        r = subprocess.run([str(harness), "wide", "".join(f"{ord(c):04x}" for c in str(long))], capture_output=True)
        assert r.returncode == 0, (r.returncode, r.stderr)
        return Path(r.stdout.decode("mbcs").strip()).read_bytes()
    put(long).write_bytes(b"long")
    assert placed() == b"long"                                         # still at its longer place
    put(short).write_bytes(b"short")
    long.unlink()
    assert placed() == b"short"                                        # moved: found there
