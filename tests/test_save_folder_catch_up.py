"""Custom Save Folder, level with the Virtual Villagers patcher (its commit b6761e8c7): the companion's start notice in
the copy's language, saves the game made in Documents while the chosen folder could not be used, and a folder that
cannot be read. Every folder is a temp folder: nothing reads or writes the player's Documents."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
import vf1_long_paths as lp  # noqa: E402
import vf1_save_folder as sf  # noqa: E402
import vf1_save_folder_window as window  # noqa: E402
import vf1_translations as tr  # noqa: E402
from vf1_window_text import key_of  # noqa: E402

KEY_TEXT = key_of(sf.NOTICE_TEXT.name, str(sf.NOTICE_TEXT))

STEM = "Virtual Families - Modded"
FRENCH = "Le dossier choisi n'a pas pu servir ; cette session enregistre dans %s."


@pytest.fixture(autouse=True)
def _no_remembered_roots():
    sf.remember_roots([])
    yield
    sf.remember_roots([])


@pytest.fixture
def copy(tmp_path):
    """A patched copy with the companion, its Translations DLL, and saves in a picked folder and in Documents."""
    exe = tmp_path / "Game" / (STEM + ".exe")
    files = sf.patcher_files_folder(exe)
    files.mkdir(parents=True)
    (files / sf.COMPANION).write_bytes(b"dll")
    (files / tr.DLL_NAME).write_bytes(b"dll")
    return exe


def _save(folder: Path, name: str, data: bytes, when: float) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    os.utime(folder / name, (when, when))


class Boxes:
    def __init__(self, monkeypatch, documents):
        self.errors, self.infos = [], []
        monkeypatch.setattr(window.messagebox, "showerror", lambda _t, text, **_k: self.errors.append(text))
        monkeypatch.setattr(window.messagebox, "showinfo", lambda _t, text, **_k: self.infos.append(text))
        monkeypatch.setattr(window.messagebox, "askokcancel", lambda *_a, **_k: True)
        monkeypatch.setattr(window.messagebox, "askyesnocancel", lambda *_a, **_k: False)
        monkeypatch.setattr(sf, "documents_folder", lambda: documents)
        monkeypatch.setattr(window, "game_running", lambda _exe: False)
        monkeypatch.setattr(window.vf1_save_backup, "running_game_count", lambda _folder: 0)


# ------------------------------------------------------------------------------------------- the notice's language
def _translation(path: Path, text: str = FRENCH) -> Path:
    path.write_text("Key\tEnglish\tTranslation\tNotes\n@format\t1\t1\t\n@game\tVirtual Families\t\t\n"
                    "@language\tEnglish\tFran\u00e7ais\t\n@code\ten\tfr\t\n"
                    f"{KEY_TEXT}\t{sf.NOTICE_TEXT}\t{text}\t\n", encoding="utf-8")
    return path


def test_the_notice_lines_round_trip_and_never_decide_the_choice():
    words = "Un\nchemin C:\\\\x %s"
    text = sf.choice_text("D:\\My Saves", "", ("Dossier", words))
    choice = sf.parse_choice(text.encode("utf-8"))
    assert (choice.notice_title, choice.notice_text) == ("Dossier", words) and choice.previous == ""
    assert str(choice.root) == "D:\\My Saves" and "\n" not in text.split("notice_text=")[1].rstrip("\n")
    for bad in ("notice_text=a\\t", "notice_text=a\\", "notice_text=\x01", "notice_title=" + "x" * 65,
                "notice_text=" + "x" * 1025, "notice_text="):
        choice = sf.parse_choice(f"version=1\nfolder=D:\\My Saves\n{bad}\n".encode("utf-8"))
        assert choice.usable and choice.root and choice.notice_title is None and choice.notice_text is None, bad
    assert "notice_" not in sf.choice_text("D:\\My Saves", None, ("x" * 65, "a\x01"))
    assert sf.choice_text("D:\\My Saves", "") == sf.choice_text("D:\\My Saves", "", (None, None))


def test_the_caps_and_the_english_are_the_companions():
    folder = ROOT / json.loads((ROOT / "data" / "save_folder_source.json").read_text(encoding="utf-8"))["folder"]
    header = (folder / "save_root.h").read_text(encoding="utf-8")
    source = (folder / "vvfp_save_folder.c").read_text(encoding="utf-8")
    for name, value in (("SAVE_ROOT_FILE_CAP", sf.CHOICE_FILE_CAP), ("SAVE_ROOT_TITLE_CAP", sf.NOTICE_TITLE_CAP),
                        ("SAVE_ROOT_TEXT_CAP", sf.NOTICE_TEXT_CAP), ("SAVE_ROOT_LIMIT", sf.ROOT_LIMIT)):
        assert f"#define {name} {value}" in header, name
    assert f'L"{sf.NOTICE_TEXT}"' in source and f'L"{sf.NOTICE_TITLE}"' in source


def test_the_notice_follows_the_copys_language(copy, tmp_path):
    files = sf.patcher_files_folder(copy)
    sf.write_choice(files, tmp_path / "Saves", "")
    before = (files / sf.CHOICE_FILE).read_bytes()
    assert tr.write_choice(copy.parent, "vf1", _translation(tmp_path / "fr.txt"), "Fran\u00e7ais")
    choice = sf.read_choice(copy)
    assert choice.notice_text == FRENCH and choice.notice_title is None
    assert choice.root == tmp_path / "Saves" and choice.previous == ""
    assert tr.write_choice(copy.parent, "vf1", None)
    assert (files / sf.CHOICE_FILE).read_bytes() == before


def test_no_choice_file_is_made_and_an_unusable_one_is_left_alone(copy, tmp_path):
    target = sf.choice_path(copy)
    assert tr.write_choice(copy.parent, "vf1", _translation(tmp_path / "fr.txt"), "Fran\u00e7ais")
    assert not target.exists()
    target.write_bytes(b"version=9\nfolder=D:\\x\n")
    sf.refresh_notice(copy.parent)
    assert target.read_bytes() == b"version=9\nfolder=D:\\x\n"


# ------------------------------------------------------------------- saves made in Documents while it was away
def _switched_copy(copy, tmp_path, monkeypatch, documents_when: float):
    documents = tmp_path / "Documents"
    old, new = tmp_path / "Old", tmp_path / "New"
    _save(old / "LDW" / STEM, "Virtual Families1.ldw", b"older", 1_700_000_000)
    _save(documents / "LDW" / STEM, "Virtual Families1.ldw", b"documents", documents_when)
    sf.write_choice(sf.patcher_files_folder(copy), old, "")
    return Boxes(monkeypatch, documents), old, new


def test_newer_saves_in_documents_stop_a_switch_to_another_folder(copy, tmp_path, monkeypatch):
    boxes, old, new = _switched_copy(copy, tmp_path, monkeypatch, 1_700_009_000)
    assert window.change(None, copy, str(new), lambda _root: None) is False
    assert len(boxes.errors) == 1 and "Use Default (Documents)" in boxes.errors[0]
    assert sf.read_choice(copy).root == old and not (new / "LDW").exists()
    assert "refused" in (sf.patcher_files_folder(copy) / sf.SWITCH_LOG).read_text(encoding="utf-8")
    # what the message says to do: back to Documents, keeping the newer files, then on to the new folder
    assert window.change(None, copy, None, lambda _root: None)
    assert window.change(None, copy, str(new), lambda _root: None)
    assert (new / "LDW" / STEM / "Virtual Families1.ldw").read_bytes() == b"documents"


@pytest.mark.parametrize("seconds", [-9000, 0, 2])
def test_older_or_equal_saves_in_documents_do_not(copy, tmp_path, monkeypatch, seconds):
    """2 seconds: a USB drive (FAT, exFAT) rounds a file's time, so the copy in Documents can look that much newer."""
    boxes, _old, new = _switched_copy(copy, tmp_path, monkeypatch, 1_700_000_000 + seconds)
    assert window.change(None, copy, str(new), lambda _root: None)
    assert boxes.errors == [] and (new / "LDW" / STEM / "Virtual Families1.ldw").read_bytes() == b"older"


def _both_folders(copy, tmp_path, monkeypatch):
    """The chosen folder was away while family 1 was played in Documents; back again, family 2 was played in it."""
    boxes, old, new = _switched_copy(copy, tmp_path, monkeypatch, 1_700_005_000)
    documents = sf.documents_folder() / "LDW" / STEM
    _save(documents, "Virtual Families2.ldw", b"older 2", 1_700_000_000)
    _save(old / "LDW" / STEM, "Virtual Families2.ldw", b"newer 2", 1_700_009_000)
    return boxes, old, new, documents


def test_a_family_played_later_in_the_folder_in_use_hides_no_newer_one(copy, tmp_path, monkeypatch):
    boxes, old, new, documents = _both_folders(copy, tmp_path, monkeypatch)
    found = sf.newer_fallback_saves(old / "LDW" / STEM, documents)
    assert found.files == (Path("Virtual Families1.ldw"),) and found.mixed
    asked = []
    monkeypatch.setattr(window.messagebox, "askyesno", lambda _t, text, **_k: asked.append(text) or False)
    assert window.change(None, copy, str(new), lambda _root: None) is False
    assert sf.read_choice(copy).root == old and not (new / "LDW").exists() and boxes.errors == []
    assert "Virtual Families1.ldw" in asked[0] and "Virtual Families2.ldw" not in asked[0]
    monkeypatch.setattr(window.messagebox, "askyesno", lambda _t, text, **_k: asked.append(text) or True)
    assert window.change(None, copy, str(new), lambda _root: None)
    assert (new / "LDW" / STEM / "Virtual Families2.ldw").read_bytes() == b"newer 2"
    assert (documents / "Virtual Families1.ldw").read_bytes() == b"documents"
    assert "Virtual Families1.ldw" in (sf.patcher_files_folder(copy) / sf.SWITCH_LOG).read_text(encoding="utf-8")


def test_a_file_only_in_documents_counts_when_written_after_the_folder_in_use_was_made(tmp_path):
    old, documents = tmp_path / "old", tmp_path / "documents"
    _save(old, "a.ldw", b"1", 1_700_000_000)
    _save(documents, "a.ldw", b"1", 1_700_000_000)
    _save(documents, "removed since.ldw", b"2", 1_600_000_000)
    assert sf.newer_fallback_saves(old, documents) is None
    _save(documents, "b.ldw", b"3", 1_700_004_000)
    found = sf.newer_fallback_saves(old, documents)
    assert found.files == (Path("b.ldw"),) and not found.mixed


def test_the_same_file_with_another_time_is_not_newer(tmp_path):
    _save(tmp_path / "old", "a.ldw", b"1", 1_700_000_000)
    _save(tmp_path / "documents", "a.ldw", b"1", 1_700_009_000)
    assert sf.newer_fallback_saves(tmp_path / "old", tmp_path / "documents") is None


# ----------------------------------------------------------------------------------- a folder that cannot be read
def _refuse(monkeypatch, name: str) -> None:
    real = os.scandir

    def scandir(path="."):
        if Path(str(path)).name == name:
            raise PermissionError(13, "Access is denied", str(path))
        return real(path)
    monkeypatch.setattr(lp.os, "scandir", scandir)


def test_a_folder_that_cannot_be_read_stops_the_switch_and_the_copy(copy, tmp_path, monkeypatch):
    boxes, old, new = _switched_copy(copy, tmp_path, monkeypatch, 1_600_000_000)
    _save(old / "LDW" / STEM / "Locked", "a.dat", b"x", 1_700_000_000)
    _refuse(monkeypatch, "Locked")
    assert window.change(None, copy, str(new), lambda _root: None) is False
    assert len(boxes.errors) == 1 and "Locked" in boxes.errors[0] and "\\\\?\\" not in boxes.errors[0]
    assert sf.read_choice(copy).root == old and not (new / "LDW").exists()
    sf.write_choice(sf.patcher_files_folder(copy), new, str(old))
    assert window.copy_now(None, copy) is False and len(boxes.errors) == 2


def test_every_other_walk_still_skips_a_folder_it_cannot_read(tmp_path, monkeypatch):
    _save(tmp_path / "Locked", "a.dat", b"x", 1_700_000_000)
    _save(tmp_path, "b.dat", b"x", 1_700_000_000)
    _refuse(monkeypatch, "Locked")
    assert lp.files_under(tmp_path) == [Path("b.dat")]


# ------------------------------------------------------------------------------------------ the shared writer
def test_the_shared_writer_is_the_virtual_villagers_copy_byte_for_byte():
    pins = json.loads((ROOT / "data" / "save_folder_source.json").read_text(encoding="utf-8"))["shared"]
    data = (ROOT / pins["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == pins["sha256"]
    assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == pins["git_blob"]
    assert f'{pins["file"]} -text' in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_a_notice_is_measured_in_the_units_windows_counts():
    assert [sf._wide_length(text) for text in ("abc", "\u00e9", "\U0001F3E0", "\ud800")] == [3, 1, 2, 1]


@pytest.mark.parametrize("where", ["Documents", "New"])
def test_a_file_that_cannot_be_read_stops_the_switch_and_is_named(copy, tmp_path, monkeypatch, where):
    boxes, old, new = _switched_copy(copy, tmp_path, monkeypatch, 1_600_000_000)
    _save(old / "LDW" / STEM, "Virtual Families1.ldw", b"same size", 1_700_000_000)
    _save(tmp_path / where / "LDW" / STEM, "Virtual Families1.ldw", b"same_size", 1_600_000_000)
    real = sf._digest

    def digest(path):
        if where in Path(str(path)).parts:
            raise PermissionError(13, "The file is in use", str(path))
        return real(path)
    monkeypatch.setattr(sf, "_digest", digest)
    assert window.change(None, copy, str(new), lambda _root: None) is False
    assert len(boxes.errors) == 1 and "Virtual Families1.ldw" in boxes.errors[0] and "\\\\?\\" not in boxes.errors[0]
    assert sf.read_choice(copy).root == old
