"""The Names file is append-only when the patcher writes it (patcher/vf1_names.write), as the Virtual Villagers
patcher's vv_long_names.write and the Virtual Families 2 patcher's vf2_names.write: a record is never removed or
changed, the first record of a short form wins, the file is flushed and moved over the old one (in place when the move
is refused), and a file that cannot be read is left alone."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

import vf1_long_paths as lp
import vf1_names as N

A = N.Entry("Maximilianus Fi...", 18, "Maximilianus Fitzgerald")
B = N.Entry("Łukasz...", 19, "Ł" * 40)
C = N.Entry("Zed...", 18, "Zedekiah Longname")


def test_merged_keeps_every_old_record_first():
    assert N.merged([A], [B]) == [A, B]
    assert N.merged([A, B], [N.Entry(A.short, 18, "Maximilianus Fiddlesticks")]) == [A, B]
    assert N.merged([], [A, A]) == [A]


def test_write_adds_and_never_replaces(tmp_path):
    path = N.names_path(tmp_path, 4)
    N.write(path, [A])
    N.write(path, [B])                                          # only the new record: the old one is kept
    assert N.read(path) == [A, B]
    N.write(path, [N.Entry(A.short, 18, "Maximilianus Fiddlesticks"), B])   # the same short form: never replaced
    assert N.read(path) == [A, B]
    assert [p.name for p in path.parent.iterdir()] == [path.name]           # no temporary file left


def test_a_version_1_file_keeps_its_records_and_becomes_version_2(tmp_path):
    path = N.names_path(tmp_path, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes((N.HEADER_V1 + "\n" + f"{A.short}\t{A.room}\t{A.full}\n").encode("utf-8"))
    N.write(path, [B])
    assert path.read_bytes().startswith(N.HEADER.encode() + b"\n") and N.read(path) == [A, B]


def test_book_write_slot_keeps_what_the_game_added_meanwhile(tmp_path):
    """The game (vf1text.dll) may add a record after the patcher read the file: the patcher's write keeps it."""
    book = N.Book(tmp_path)
    N.write(N.names_path(tmp_path, 2), [A])                     # the game's record, after the Book was read
    book.add(2, B)
    book.write_slot(2)
    assert N.read_slot(tmp_path, 2) == [A, B]


def test_a_file_that_cannot_be_read_is_left_as_it_is(tmp_path, monkeypatch):
    path = N.names_path(tmp_path, 2)
    N.write(path, [A, B])
    before = path.read_bytes()
    real = Path.read_bytes

    def refused(self):
        if lp.plain_path(self) == path:              # the names file is read in its \\?\ form
            raise PermissionError("locked")
        return real(self)
    monkeypatch.setattr(Path, "read_bytes", refused)
    with pytest.raises(OSError):
        N.write(path, [C])
    monkeypatch.undo()
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_a_refused_move_writes_in_place(tmp_path, monkeypatch):
    path = N.names_path(tmp_path, 3)
    N.write(path, [A, B])

    def refused(*_args):
        raise PermissionError("in use")
    monkeypatch.setattr(os, "replace", refused)
    N.write(path, [C])
    monkeypatch.undo()
    assert N.read(path) == [A, B, C]
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_the_write_is_flushed_to_the_disk(tmp_path, monkeypatch):
    synced = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (synced.append(fd), real(fd)))
    N.write(N.names_path(tmp_path, 5), [A])
    assert synced
