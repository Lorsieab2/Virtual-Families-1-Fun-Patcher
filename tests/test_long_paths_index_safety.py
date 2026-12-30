"""A backup's Long Paths index names only places inside the save folder (patcher/vf1_save_backup.py long_places).

Ported from the Virtual Villagers Fun Patcher (its tests/test_long_paths_index_safety.py, VV #1033).  Each line
of "Long Paths (Fun Patcher)\\Long Paths Index.txt" is "<stored name>\\t<place in the save folder>", and a
restore writes the stored file to that place.  A damaged or hand-edited line whose place is not one
copy_save_folder writes -- one that climbs out of the save folder, is absolute, rooted, on a drive or a share,
holds a ":" (another stream of a file) or a NUL, or is in the patcher's own Backups or Long Paths folder -- is
passed by: never restored, never written, while the index's other lines restore as before.  A stored name is one
plain name in the Long Paths folder ("D:name" or "name:stream" never are).  And whatever a place says, the
restore refuses, before anything is written, a file that would land outside the save folder or in its Backups
(a junction on its way, say).

Every test runs on Copy Player Slot's save folder fixture, moved deep (test_backup_long_places.medium), in a
temporary folder.  No real save, game or process is touched.
"""
import os
import sys
from pathlib import Path, PureWindowsPath

import pytest

import vf1_save_backup as sb
from test_backup_long_places import medium  # noqa: F401 -- the deep save folder fixture
from test_copy_slot import NOW, Processes, save  # noqa: F401 -- the shared save folder fixture
from test_save_long_paths import L, no_long_paths

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows paths")

# Places no index line may name, whatever it is stored as.
FORGED = (
    "..\\..\\outside.txt",
    "../outside.txt",
    "Save Data\\..\\..\\outside.txt",
    "C:\\x",
    "C:x",
    "\\x",
    "/x",
    "\\\\server\\share\\x",
    "//server/share/x",
    "",
    "Backups\\x",
    "backups\\x",
    "BACKUPS/x",
    "Backups.\\x",
    "Backups \\x",
    "Long Paths (Fun Patcher)\\x",
    "Patcher Long\\x",
    "long paths (fun patcher)\\x",
    "LONG PATHS (FUN PATCHER)/x",
    "x.txt:stream",
    "Save Data\\x.txt:stream",
    "x\0.txt",
    "Save Data\\x.txt.",
    "Save Data\\x.txt ",
    ".\\x",
    "Save Data\\\\x",
)


def test_every_forged_place_is_refused():
    for place in FORGED:
        assert sb._own_place(place) is None, place


def test_a_place_in_the_save_folder_is_kept():
    for place, expected in (
        ("Save 1.ldw", Path("Save 1.ldw")),
        ("Logs\\Save 1\\Family History 1.txt", Path("Logs", "Save 1", "Family History 1.txt")),
        ("Logs/Save 1/x.txt", Path("Logs", "Save 1", "x.txt")),
        ("Backups Index\\x", Path("Backups Index", "x")),     # only the folders themselves are refused
        ("Old Backups\\x", Path("Old Backups", "x")),
    ):
        assert sb._own_place(place) == expected, place


def test_a_stored_name_is_one_plain_name():
    assert sb._stored_name("1 Family History 1.txt")
    for stored in ("", ".", "..", "..\\x", "a/b", "D:x", "x:stream", "x\0"):
        assert not sb._stored_name(stored), stored


# ------------------------------------------------------------------ a backup with a forged index


def _backup(folder: Path, monkeypatch) -> tuple[Path, Path, str, dict[Path, Path]]:
    """A backup of ``folder`` with files in its Long Paths folder: (backup, index, the genuine index, the genuine
    long places)."""
    no_long_paths(monkeypatch)
    made = sb.back_up_save_folder(folder, processes=Processes(), now=NOW).backup_folder
    index = made / sb.LONG_PATHS / sb.LONG_PATHS_INDEX
    genuine = L(index).read_bytes().decode("utf-8")
    places = sb.long_places(made)
    assert places, "the deep fixture keeps some files in the Long Paths folder"
    return made, index, genuine, places


def _forge(made: Path, index: Path, genuine: str, places) -> None:
    """Add a line for each place, each stored as its own file in the Long Paths folder."""
    lines = []
    for number, place in enumerate(places, start=90):
        stored = f"{number} forged"
        L(made / sb.LONG_PATHS / stored).write_bytes(f"forged {number}".encode())
        lines.append(f"{stored}\t{place}\r\n")
    L(index).write_bytes((genuine + "".join(lines)).encode("utf-8"))


def _outside_places(tmp_path: Path) -> list[str]:
    """The absolute and rooted forms of a place outside the save folder, inside the temporary folder."""
    outside = str(tmp_path / "outside.txt")
    return [outside, outside[2:], outside.replace("\\", "/")]


def _files(top: Path) -> dict[str, bytes]:
    """Every file under ``top`` (no link followed), by its path."""
    out = {}
    for folder, dirs, names in os.walk(L(top), followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(folder, d))
                   and not os.path.isjunction(os.path.join(folder, d))]
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as reader:
                out[path] = reader.read()
    return out


def _everything_else(tmp_path: Path, folder: Path) -> dict[str, bytes]:
    """Every file under the temporary folder outside the save folder."""
    inside = str(L(folder)).casefold() + "\\"
    return {k: v for k, v in _files(tmp_path).items() if not k.casefold().startswith(inside)}


def _restore(folder: Path, made: Path):
    return sb.restore_backup(folder, made, None, Processes(), NOW.replace(minute=NOW.minute + 1))


@windows_only
def test_only_the_genuine_lines_are_read(medium, tmp_path, monkeypatch):
    made, index, genuine, places = _backup(medium, monkeypatch)
    _forge(made, index, genuine, FORGED + tuple(_outside_places(tmp_path)))
    assert sb.long_places(made) == places


@windows_only
def test_a_restore_writes_nothing_a_forged_line_names(medium, tmp_path, monkeypatch):
    made, index, genuine, places = _backup(medium, monkeypatch)
    _forge(made, index, genuine, [p for p in FORGED if not PureWindowsPath(p).anchor] + _outside_places(tmp_path))
    before_own = {k for k in _files(medium) if "\\backups\\" not in k.casefold()}
    elsewhere = _everything_else(tmp_path, medium)
    some_long = next(iter(places))
    L(medium / some_long).write_bytes(b"changed since")
    result = _restore(medium, made)
    # The genuine long file is restored...
    assert some_long in result.plan.replace and result.plan.add == []
    assert L(medium / some_long).read_bytes() == L(places[some_long]).read_bytes()
    # ...and nothing a forged line names was written, in the save folder or outside it.
    assert {k for k in _files(medium) if "\\backups\\" not in k.casefold()} == before_own
    assert not L(medium / sb.LONG_PATHS).exists()
    assert _everything_else(tmp_path, medium) == elsewhere, "nothing outside the save folder changed or appeared"


@windows_only
def test_a_normal_long_path_still_restores(medium, monkeypatch):
    made, index, genuine, places = _backup(medium, monkeypatch)
    some_long = next(iter(places))
    L(medium / some_long).unlink()
    result = _restore(medium, made)
    assert result.plan.add == [some_long]
    assert L(medium / some_long).read_bytes() == L(places[some_long]).read_bytes()


@windows_only
@pytest.mark.parametrize("which", ["climbs out", "in Backups", "absolute"])
def test_the_containment_check_holds_without_the_place_check(which, medium, tmp_path, monkeypatch):
    """Were a forged place let through, the restore still refuses it before anything is written."""
    made, index, genuine, places = _backup(medium, monkeypatch)
    place = {"climbs out": "..\\..\\outside.txt", "in Backups": "Backups\\x",
             "absolute": _outside_places(tmp_path)[0]}[which]
    _forge(made, index, genuine, [place])
    monkeypatch.setattr(sb, "_own_place", lambda text: Path(text) if text else None)
    assert Path(place) in sb.long_places(made), "the place check is bypassed"
    before = _files(tmp_path)
    with pytest.raises(sb.RestoreRefused):
        _restore(medium, made)
    assert _files(tmp_path) == before, "nothing was written, not even the before-restore backup"


@windows_only
def test_a_junction_on_the_way_out_is_refused(medium, tmp_path, monkeypatch):
    """A place that looks like one in the save folder but runs through a junction to elsewhere."""
    import _winapi
    made, index, genuine, places = _backup(medium, monkeypatch)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    link = medium / "linked"
    _winapi.CreateJunction(str(elsewhere), str(L(link)))
    try:
        _forge(made, index, genuine, ["linked\\x.txt"])
        assert Path("linked", "x.txt") in sb.long_places(made), "a place the index may name"
        before = _files(tmp_path)
        with pytest.raises(sb.RestoreRefused):
            _restore(medium, made)
        assert not (elsewhere / "x.txt").exists()
        assert _files(tmp_path) == before
    finally:
        os.rmdir(L(link))          # the junction only, never what it points at


@windows_only
def test_a_stored_name_on_a_drive_or_in_a_stream_is_refused(medium, monkeypatch):
    """The stored half too: "D:name" names a file in a drive's current folder, never in the Long Paths folder."""
    made, index, genuine, places = _backup(medium, monkeypatch)
    first = next(iter(places.values())).name
    L(made / sb.LONG_PATHS / (first + ":stream")).write_bytes(b"a stream")
    lines = [f"{str(made)[:2]}{first}\tSave 2.ldw", f"{first}:stream\tSave 3.ldw",
             "..\tSave 4.ldw", f"..\\{made.name}\\x\tSave 5.ldw"]
    L(index).write_bytes((genuine + "\r\n".join(lines) + "\r\n").encode("utf-8"))
    assert sb.long_places(made) == places
