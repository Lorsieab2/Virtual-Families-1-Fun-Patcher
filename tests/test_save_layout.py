"""One folder per save (owner #38): patcher/vf1_save_layout.py, the router every reader and writer will ask
(docs/per-save-folders.md section 5; the Virtual Villagers patcher's src/vv_save_layout.py).

One test per routing rule: only the older place, only the new one, both (the one written last), a save's own kind
folder that exists but is empty, a new place too long for MAX_PATH, Unicode names. Then a static audit: every kind
folder the DLLs name under "Virtual Families 1 Patcher Data" is in the router's tables and in the inventory, so a new
sidecar cannot be forgotten. Everything happens in tmp_path; no real save is touched.
"""
import os
import sys
import re
from pathlib import Path

import pytest

import vf1_long_paths as lp
import vf1_save_layout as layout

ROOT = Path(__file__).resolve().parents[1]
DATA = "Virtual Families 1 Patcher Data"
OWN = "Virtual Families 1 Patcher"


def put(path: Path, data: bytes = b"x", written_ns: int | None = None) -> Path:
    target = lp.long_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if written_ns is not None:
        os.utime(target, ns=(written_ns, written_ns))
    return path


def old_children(save: Path, number: int = 1) -> Path:
    return save / DATA / "Children" / f"Virtual Families{number}.ldw.dat"


def new_children(save: Path, slot: int = 1, number: int = 1) -> Path:
    return save / OWN / f"Save {slot}" / "Data" / "Children" / f"Virtual Families{number}.ldw.dat"


# ---------------------------------------------------------------- per_save_place: names only

@pytest.mark.parametrize("kind, name, slot", [
    ("Children", "Virtual Families1.ldw.dat", 1),
    ("Children", "Virtual Families23.ldw.dat", 3),             # the first older copy goes with its slot
    ("Revive", "Virtual Families45.ldw.dat", 5),               # the second older copy too
    ("Skin Tones", "Virtual Families2.ldw.unreadable-4.dat", 2),  # a set-aside file goes with its file
    ("Outfits", "Virtual Families4.ldw.dat.tmp", 4),           # and so does a temporary one
    ("Item Slots", "Virtual Families1.ldw.dat", 1),
    ("Event Mail", "Virtual Families2.ldw.dat", 2),
    ("Time Skip", "Virtual Families3.ldw.dat", 3),
    ("Last Names", "Virtual Families5.ldw.dat", 5),
    ("Names", "Virtual Families1.ldw.txt", 1),
])
def test_each_kind_goes_to_its_saves_own_data_folder_keeping_its_name(tmp_path, kind, name, slot):
    old = tmp_path / DATA / kind / name
    assert layout.per_save_place(old) == tmp_path / OWN / f"Save {slot}" / "Data" / kind / name


def test_folder_names_are_matched_whatever_their_case(tmp_path):
    old = tmp_path / DATA.lower() / "skin tones" / "virtual families21.LDW.dat"
    assert layout.per_save_place(old) == tmp_path / OWN / "Save 1" / "Data" / "Skin Tones" / "virtual families21.LDW.dat"


@pytest.mark.parametrize("relative", [
    f"{DATA}/Slot 1.ini",                                       # stays (the owner's answer)
    f"{DATA}/Custom Events/Written Events.dat",                 # every save's
    f"{DATA}/Item Slots/Virtual Families1.ldw.earlier-2.dat",   # an earlier family's: never moved, never deleted
    f"{DATA}/Last Names/Virtual Families3.ldw.earlier-1.dat",
    f"{DATA}/Revive/Before Backfill 2026-12-01 10-00-00/Virtual Families1.ldw.dat",  # several saves' copies
    f"{DATA}/Children/Virtual Families0.ldw.dat",               # the options file has no sidecar
    f"{DATA}/Children/Virtual Families6.ldw.dat",               # not a slot
    f"{DATA}/Children/Virtual Families26.ldw.dat",
    f"{DATA}/Names/Virtual Families1.ldw.dat",                  # a Names file is .txt
    f"{DATA}/Children/Virtual Families1.ldw.txt",
    f"{DATA}/Children/notes.txt",
    f"{DATA}/Pictures/Virtual Families1.ldw.dat",               # no such kind
    "Virtual Families1.ldw",                                    # the save itself
    f"{OWN}/Save 1/Data/Children/Virtual Families1.ldw.dat",    # already in the save's own folder
    f"{OWN}/Save 1/Statistics/Family Statistics.dat",
])
def test_what_never_moves_has_no_per_save_place(tmp_path, relative):
    assert layout.per_save_place(tmp_path / relative) is None


def test_per_save_place_looks_at_nothing():
    old = Path("Q:/nowhere/at all") / DATA / "Children" / "Virtual Families1.ldw.dat"
    assert layout.per_save_place(old) == Path("Q:/nowhere/at all") / OWN / "Save 1" / "Data" / "Children" / old.name


# ---------------------------------------------------------------- route: one rule each

def test_only_the_older_place_has_it(tmp_path):
    old = put(old_children(tmp_path))
    assert layout.route(old) == old


def test_only_the_new_place_has_it(tmp_path):
    new = put(new_children(tmp_path))
    assert layout.route(old_children(tmp_path)) == new


def test_both_have_it_the_one_written_last_wins(tmp_path):
    old = put(old_children(tmp_path), written_ns=2_000_000_000_000_000_000)
    new = put(new_children(tmp_path), written_ns=1_000_000_000_000_000_000)
    assert layout.route(old) == old                     # an older patch wrote after the move
    os.utime(lp.long_path(new), ns=(3_000_000_000_000_000_000,) * 2)
    assert layout.route(old) == new                     # the newer place was written last
    os.utime(lp.long_path(old), ns=(3_000_000_000_000_000_000,) * 2)
    assert layout.route(old) == new                     # a tie: the new place


def test_neither_has_it_and_the_kind_was_never_moved_stays_old(tmp_path):
    (tmp_path / OWN / "Save 1" / "Data" / "Family Tree").mkdir(parents=True)   # the save's own Data folder alone
    old = old_children(tmp_path)
    assert layout.route(old) == old


def test_the_saves_own_kind_folder_exists_but_is_empty(tmp_path):
    folder = new_children(tmp_path).parent
    folder.mkdir(parents=True)
    assert layout.route(old_children(tmp_path)) == new_children(tmp_path)   # a new file starts in the moved place
    old = put(old_children(tmp_path))
    assert layout.route(old) == old                     # a file is used wherever it is


def test_a_helper_file_follows_its_file(tmp_path):
    put(new_children(tmp_path, 2, 22))
    old_tmp = tmp_path / DATA / "Children" / "Virtual Families22.ldw.dat.tmp"
    assert layout.route(old_tmp) == new_children(tmp_path, 2, 22).with_name("Virtual Families22.ldw.dat.tmp")
    aside = tmp_path / DATA / "Children" / "Virtual Families22.ldw.unreadable-1.dat"
    assert layout.route(aside).parent == new_children(tmp_path, 2, 22).parent


def test_a_new_place_too_long_for_max_path_is_never_used(tmp_path):
    room = layout.MAX_PATH - len(str(new_children(tmp_path))) - 32      # the new place exactly too long
    save = tmp_path / ("d" * room)
    assert not layout._fits(new_children(save)) and layout._fits(old_children(save))
    old = put(old_children(save))
    assert layout.route(old) == old
    new = put(new_children(save), written_ns=4_000_000_000_000_000_000)   # even written last
    assert layout.both_places(old) == [old, new]
    assert layout.route(old) == old
    lp.long_path(old).unlink()
    assert layout.route(old) == old                     # even when only it has the file


def test_unicode_names(tmp_path):
    save = tmp_path / "Zoë 日本 👩🏽‍💻" / "LDW" / "Virtual Families"
    assert layout.per_save_place(old_children(save, 41)) == new_children(save, 1, 41)
    old = put(old_children(save, 41))
    assert layout.route(old) == old
    new = put(new_children(save, 1, 41), written_ns=5_000_000_000_000_000_000)
    os.utime(lp.long_path(old), ns=(1_000_000_000_000_000_000,) * 2)
    assert layout.route(old) == new
    assert layout.both_places(old) == [old, new]


def test_not_one_saves_file_is_routed_where_it_is(tmp_path):
    ini = put(tmp_path / DATA / "Slot 1.ini")
    assert layout.route(ini) == ini
    assert layout.both_places(ini) == [ini]
    assert layout.both_places(tmp_path / DATA / "Slot 2.ini") == []


def test_both_places_older_first(tmp_path):
    old, new = old_children(tmp_path, 3), new_children(tmp_path, 3, 3)
    assert layout.both_places(old) == []
    put(new)
    assert layout.both_places(old) == [new]
    put(old)
    assert layout.both_places(old) == [old, new]


# ---------------------------------------------------------------- fits: counted as Windows and the DLLs count

def test_fits_leaves_room_for_the_longest_helper_name():
    assert layout._fits("C:\\" + "a" * (layout.MAX_PATH - 32 - 4))      # 259 with the room
    assert not layout._fits("C:\\" + "a" * (layout.MAX_PATH - 32 - 3))


def test_fits_counts_a_character_outside_the_bmp_as_two_utf16_units():
    room = layout.MAX_PATH - 32 - 4
    assert layout._fits("C:\\" + "é" * room)
    assert not layout._fits("C:\\" + "é" * (room - 1) + "👩")


def test_fits_counts_the_ansi_bytes_the_dlls_build(monkeypatch):
    room = layout.MAX_PATH - 32 - 4
    monkeypatch.setattr(layout, "_ansi_length", len)                    # a single-byte code page
    assert layout._fits("C:\\" + "a" * (room - 1) + "日")              # one UTF-16 unit
    monkeypatch.setattr(layout, "_ansi_length", lambda text: len(text.encode("cp932", "replace")))
    assert not layout._fits("C:\\" + "a" * (room - 1) + "日")          # two bytes in a double-byte code page


# ---------------------------------------------------------------- the static audit

LITERAL = re.compile(r'L?"((?:[^"\\\n]|\\.)*)"')


def native_kinds() -> dict[str, list[str]]:
    """Every kind folder (and file) a native source names under the patcher's data folder: a string literal that
    goes on from "Patcher Data\\\\" or, in a source that names that folder, one that is only "\\\\<Kind>[\\\\]" or
    "\\\\<file>.ini"."""
    found: dict[str, list[str]] = {}
    for path in sorted((ROOT / "native").rglob("*")):
        if path.suffix.lower() not in (".c", ".cpp", ".h", ".inc") or "harness" in path.name:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "Patcher Data" not in text:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith(("//", "/*", "*")):
                continue
            for literal in LITERAL.finditer(line.split("//")[0]):
                s = literal.group(1)
                m = (re.search(r"Patcher Data\\\\([A-Za-z][A-Za-z ]*[A-Za-z])", s)
                     or re.fullmatch(r"\\\\([A-Za-z][A-Za-z ]*[A-Za-z])(?:\\\\)?", s)
                     or re.fullmatch(r"\\\\([A-Za-z][^\\]*\.ini)", s))
                if m:
                    found.setdefault(m.group(1).replace("%d", "<S>"), []).append(
                        f"{path.relative_to(ROOT).as_posix()}:{number}")
    return found


def test_every_native_kind_folder_is_in_the_inventory():
    found = native_kinds()
    assert {"Children", "Revive", "Skin Tones", "Outfits", "Event Mail", "Time Skip"} <= set(found)  # the scan works
    known = set(layout.KINDS) | set(layout.NEVER_MOVED)
    assert {k: v for k, v in found.items() if k not in known} == {}, \
        "a DLL names a new per-save file: add it to vf1_save_layout and docs/per-save-folders.md"
    doc = (ROOT / "docs" / "per-save-folders.md").read_text(encoding="utf-8")
    for kind in found:
        assert f"`{kind}`" in doc, kind


def test_every_routed_kind_is_still_written_by_a_dll():
    assert set(layout.KINDS) | set(layout.NEVER_MOVED) == set(native_kinds())


# ---------------------------------------------------------------- the Python source scan
# The Python half of the routing step: no module but the router builds a per-save data path itself. Every one asks
# vf1_save_layout (place / places / kind_folders), so a file the player moved is found and written where it is.

import ast  # noqa: E402

PYTHON_FOLDERS = ("patcher", "tools")
ROUTER = "patcher/vf1_save_layout.py"
# Modules that may name the older layout's folder themselves, each with the reason (keep this short):
NAMES_THE_FOLDER = {
    # The DLLs' own string literals, listed so the text tools leave them untranslated: text, not a path.
    "tools/vf1_patch_text.py": "a list of the DLLs' string literals",
}
# Modules that may call older_place (the older layout's path, never routed), each with the reason:
OLDER_PLACE = {
    # Slot <S>.ini never moves (vf1_save_layout.NEVER_MOVED); a copy's new Names file, when the source has none, starts
    # in the older layout, which every DLL reads (route's rule 2)
    "patcher/vf1_copy_slot.py": "Slot <S>.ini; a new Names file",
    "patcher/vf1_log_tools.py": "Slot <S>.ini",                     # never moves
    "patcher/vf1_revive_backfill.py": "Before Backfill <date>",      # several saves' copies in one folder: never moves
    "patcher/vf1_patcher_gui.py": "the folder's name in the Backups window's words",   # shown, never opened
}


def _docstrings(tree: ast.AST) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                out.add(id(first.value))
    return out


def _names_folder(value: str) -> bool:
    text = value.casefold()
    folder = layout.DATA.casefold()
    return text == folder or text.startswith((folder + "\\", folder + "/"))


def python_sources() -> dict[str, ast.AST]:
    out = {}
    for top in PYTHON_FOLDERS:
        for path in sorted((ROOT / top).rglob("*.py")):
            relative = path.relative_to(ROOT).as_posix()
            if relative != ROUTER:
                out[relative] = ast.parse(path.read_text(encoding="utf-8-sig"), relative)
    return out


def folder_offenders() -> list[str]:
    """Every place a module names the older layout's folder (a literal that is or starts with it, or a name bound to
    one: `X = "...Patcher Data"`, `Y = module.X`, `Z = X + "\\\\Children"`, the router's own DATA) or calls
    older_place without a reason in OLDER_PLACE."""
    sources = python_sources()

    def router_data(node: ast.AST) -> bool:     # vf1_save_layout.DATA, imported under any name with "layout" in it
        return isinstance(node, ast.Attribute) and node.attr == "DATA" and isinstance(node.value, ast.Name) \
            and "layout" in node.value.id

    aliases: set[str] = set()
    while True:                         # names bound to the folder, across modules, until nothing new is found
        found = set(aliases)
        for relative, tree in sources.items():
            if relative in NAMES_THE_FOLDER:
                continue
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    for sub in ast.walk(node.value):
                        if (isinstance(sub, ast.Constant) and isinstance(sub.value, str) and _names_folder(sub.value)) \
                                or (isinstance(sub, ast.Attribute) and sub.attr in found) or router_data(sub) \
                                or (isinstance(sub, ast.Name) and sub.id in found):
                            found.add(node.targets[0].id)
        if found == aliases:
            break
        aliases = found
    out = []
    for relative, tree in sources.items():
        if relative in NAMES_THE_FOLDER:
            continue
        docs = _docstrings(tree)
        local = {n.targets[0].id for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1
                 and isinstance(n.targets[0], ast.Name)} & aliases
        for node in ast.walk(tree):
            line = getattr(node, "lineno", 0)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs \
                    and _names_folder(node.value):
                out.append(f"{relative}:{line}: names {node.value!r}")
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load) and (
                    node.attr in aliases or router_data(node)):
                out.append(f"{relative}:{line}: uses {node.attr}")
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in local:
                out.append(f"{relative}:{line}: uses {node.id}")
            elif isinstance(node, ast.Call) and relative not in OLDER_PLACE and (
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "older_place")
                    or (isinstance(node.func, ast.Name) and node.func.id == "older_place")):
                out.append(f"{relative}:{line}: calls older_place")
    return out


def test_no_python_module_but_the_router_builds_a_per_save_data_path():
    offenders = folder_offenders()
    assert offenders == [], "build these paths with vf1_save_layout.place / places:\n" + "\n".join(offenders)


def test_every_allowlisted_module_still_needs_it():
    sources = python_sources()
    for relative in OLDER_PLACE:
        assert "older_place(" in ast.unparse(sources[relative]), relative
    for relative in NAMES_THE_FOLDER:
        assert any(isinstance(n, ast.Constant) and isinstance(n.value, str) and _names_folder(n.value)
                   for n in ast.walk(sources[relative])), relative


def test_the_source_scan_finds_a_module_that_builds_the_path_itself(tmp_path, monkeypatch):
    bad = tmp_path / "patcher"
    bad.mkdir()
    (bad / "bad.py").write_text(
        'FOLDER = "Virtual Families 1 Patcher Data"\nKIND = FOLDER + "\\\\Children"\n'
        'def path(folder):\n    return folder / KIND / "x.dat"\n'
        'def other(folder):\n    return folder / "Virtual Families 1 Patcher Data\\\\Names" / "y.txt"\n'
        'def message():\n    return "kept in Virtual Families 1 Patcher Data, beside the saves"\n'
        'def raw(folder):\n    return layout.older_place(folder, "Children", "x.dat")\n', encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    monkeypatch.setattr(sys.modules[__name__], "PYTHON_FOLDERS", ("patcher",))
    found = folder_offenders()
    assert any("bad.py:1:" in f for f in found) and any("bad.py:4: uses KIND" in f for f in found)
    assert any("bad.py:6:" in f for f in found) and any("bad.py:10: calls older_place" in f for f in found)
    assert not any("bad.py:8:" in f for f in found)       # a sentence that mentions it is not a path
