"""The copy of the game folder into the modded output folder (vf1_patcher.prepare_output_dir, and the list of files it
copies, vanilla_rel_files) goes THROUGH a link inside the game folder, as the Virtual Villagers patcher's copy does
(src/vv_fun_patcher.py _refuse_looping_links and _copy_game_folder_direct; VV #1037): a junction or symbolic link to
a folder is copied as that folder's files, and a symbolic link to a file as the file. Skipping a link would leave the
modded copy silently missing the game's own files.

Only a link that would make the copy never end (to the game folder, a folder holding it, or inside a linked folder
to that folder or one holding it), a link to the modded output folder (the copy would read what it writes) and a
link to a place that is not there are refused, before anything is written: the output folder is not even emptied.
Each link followed gets its own Run Log line. Nothing is ever written into the game folder, or through a link into
the place it points to: the game folder, links and all, is byte for byte as it was.

The junctions are real (mklink /J, which needs no administrator rights), made only inside the test's own tmp_path;
a test skips when one cannot be made. Each is removed by itself (never recursively through it) before tmp_path is
cleaned.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import threading
from pathlib import Path

import pytest

import vf1_long_paths as lp
import vf1_patcher as vp

pytestmark = pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")


def write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def tree(root: Path) -> dict[str, object]:
    """Everything under ``root``, links followed (never into a loop: each place is listed once): each file's bytes,
    each folder (None) and each link with the place it points to, so a change anywhere is seen."""
    out: dict[str, object] = {}
    seen: set[str] = set()

    def visit(folder: Path, shown: str) -> None:
        real = os.path.normcase(os.path.realpath(folder))
        if real in seen:
            return
        seen.add(real)
        for entry in sorted(os.scandir(folder), key=lambda e: e.name):
            name = f"{shown}{entry.name}"
            if lp.is_link(entry):
                out[name + " ->"] = os.path.normcase(os.path.realpath(entry.path))
            if entry.is_dir():
                out[name + "/"] = None
                visit(Path(entry.path), name + "/")
            elif entry.is_file():
                out[name] = Path(entry.path).read_bytes()
    visit(root, "")
    return out


@pytest.fixture
def junction(tmp_path):
    """make(link, target): a directory junction at ``link`` (inside tmp_path) pointing at ``target``; skips the test
    when mklink /J cannot make one. Each is removed by itself (never recursively) afterwards."""
    made: list[Path] = []

    def make(link: Path, target: Path) -> Path:
        assert link.is_relative_to(tmp_path) and target.is_relative_to(tmp_path)
        link.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if result.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        made.append(link)
        return link

    try:
        yield make
    finally:
        for link in reversed(made):
            if os.path.lexists(link):
                lp.unlink_link(link)


@pytest.fixture
def game(tmp_path):
    game = tmp_path / "Games" / "Virtual Families"
    write(game / "Virtual Families.exe", b"MZ game")
    write(game / "Images" / "picture.png", b"picture")
    return game


@pytest.fixture
def outside(tmp_path):
    """A folder outside the game folder that a link points to."""
    place = tmp_path / "Outside"
    write(place / "secret.txt", b"not in the game folder")
    write(place / "deeper" / "more.txt", b"more")
    return place


@pytest.fixture
def run_log():
    lines: list[str] = []
    return lines, argparse.Namespace(json=False, quiet=True, progress_callback=lines.append)


def finishes(work, seconds: float = 60.0):
    """Run ``work`` and fail (rather than hang the suite) if it loops."""
    done: dict = {}

    def run() -> None:
        try:
            done["result"] = work()
        except BaseException as exc:           # noqa: BLE001 -- re-raised below
            done["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), "the copy did not finish: it looped through a link"
    if "error" in done:
        raise done["error"]
    return done.get("result")


def copy(game: Path, output: Path, args) -> Path:
    finishes(lambda: vp.prepare_output_dir(game, output, args))
    return output


def refused(game: Path, output: Path, args) -> str:
    existed = output.exists()
    with pytest.raises(vp.PatchError) as caught:
        finishes(lambda: vp.prepare_output_dir(game, output, args))
    if not existed:
        assert not output.exists(), "nothing is written when the copy is refused"
    with pytest.raises(vp.PatchError):
        finishes(lambda: vp.vanilla_rel_files(game, output))
    return str(caught.value)


def followed(lines: list[str]) -> list[str]:
    return [line for line in lines if "is a link" in line]


# ------------------------------------------------------------------ copied through


def test_a_junctioned_folder_is_copied_through_as_real_files(tmp_path, game, outside, junction, run_log):
    lines, args = run_log
    link = junction(game / "Images" / "linked", outside)
    before = tree(game)
    output = copy(game, tmp_path / "Modded", args)
    assert (output / "Images" / "linked" / "secret.txt").read_bytes() == b"not in the game folder"
    assert (output / "Images" / "linked" / "deeper" / "more.txt").read_bytes() == b"more"
    assert not lp.is_link(output / "Images" / "linked")              # a real folder in the copy
    assert (output / "Images" / "picture.png").read_bytes() == b"picture"
    assert tree(game) == before, "nothing is written into the game folder or through its link"
    assert {"Images/linked/secret.txt", "Images/linked/deeper/more.txt"} <= set(vp.vanilla_rel_files(game))
    (line,) = followed(lines)
    assert str(link) in line and str(outside) in line and "as real files, and nothing is written there" in line


def test_each_link_followed_gets_its_own_run_log_line(tmp_path, game, outside, junction, run_log):
    lines, args = run_log
    first = junction(game / "Images" / "linked", outside)
    second = junction(game / "Sounds", outside / "deeper")
    write(tmp_path / "Inner" / "inner.txt", b"inner")
    nested = junction(outside / "inner", tmp_path / "Inner")          # a link inside a linked folder
    output = copy(game, tmp_path / "Modded", args)
    assert (output / "Images" / "linked" / "inner" / "inner.txt").read_bytes() == b"inner"
    assert (output / "Sounds" / "more.txt").read_bytes() == b"more"
    assert len(followed(lines)) == 3, lines
    for link in (first, second, nested):
        assert any(str(link) in line for line in followed(lines)), (link, lines)


def test_a_link_to_a_file_is_copied_as_the_file(tmp_path, game, run_log):
    lines, args = run_log
    target = write(tmp_path / "Outside" / "music.ogg", b"music")
    try:
        os.symlink(target, game / "music.ogg")
    except OSError as exc:
        pytest.skip(f"no symbolic link can be made here without the privilege: {exc}")
    try:
        before = tree(game)
        output = copy(game, tmp_path / "Modded", args)
        assert (output / "music.ogg").read_bytes() == b"music" and not lp.is_link(output / "music.ogg")
        assert tree(game) == before
        assert any(str(game / "music.ogg") in line for line in followed(lines)), lines
    finally:
        lp.unlink_link(game / "music.ogg")


# ------------------------------------------------------------------ refused, before anything is written


def test_a_junction_to_the_game_folder_is_refused(tmp_path, game, junction, run_log):
    loop = junction(game / "Images" / "loop", game)
    before = tree(game)
    message = refused(game, tmp_path / "Modded", run_log[1])
    assert "would never end" in message and "Nothing was copied" in message and str(loop) in message
    assert tree(game) == before


def test_a_junction_to_a_folder_holding_the_game_folder_is_refused(tmp_path, game, junction, run_log):
    junction(game / "up", game.parent)
    assert "would never end" in refused(game, tmp_path / "Modded", run_log[1])


def test_a_loop_inside_a_linked_folder_is_refused(tmp_path, game, outside, junction, run_log):
    junction(game / "linked", outside)
    junction(outside / "back", outside)
    assert "would never end" in refused(game, tmp_path / "Modded", run_log[1])


def test_a_refused_copy_leaves_the_existing_output_folder_as_it_was(tmp_path, game, junction, run_log):
    lines, args = run_log
    output = tmp_path / "Modded"
    write(output / vp.DEFAULT_BACKUP_ROOT / "kept.txt", b"backup")
    write(output / "Images" / "old.png", b"the last build's")
    junction(game / "Images" / "loop", game)
    before = tree(output)
    refused(game, output, args)
    assert tree(output) == before, "the refresh never started"
    assert not [line for line in lines if "Refreshing" in line], lines


def test_a_link_to_the_output_folder_is_refused(tmp_path, game, junction, run_log):
    output = tmp_path / "Modded"
    write(output / vp.DEFAULT_BACKUP_ROOT / "kept.txt", b"backup")
    junction(game / "Modded", output)
    message = refused(game, output, run_log[1])
    assert "modded output folder" in message and "Nothing was copied" in message


def test_a_link_to_a_place_that_is_not_there_is_refused(tmp_path, game, junction, run_log):
    gone = tmp_path / "Gone"
    gone.mkdir()
    link = junction(game / "Images" / "gone", gone)
    gone.rmdir()
    message = refused(game, tmp_path / "Modded", run_log[1])
    assert str(link) in message and "is not there" in message and "Nothing was copied" in message


# ------------------------------------------------------------------ the backups are never looked at


def test_a_broken_link_in_the_backup_folder_neither_refuses_nor_is_copied(tmp_path, game, junction, run_log):
    """The game folder's own .vf1_patch_backups is never copied, so a link there (here one to a place that is not
    there) is neither checked nor followed: the copy goes ahead without it."""
    gone = tmp_path / "Gone"
    gone.mkdir()
    junction(game / vp.DEFAULT_BACKUP_ROOT / "run" / "gone", gone)
    gone.rmdir()
    output = copy(game, tmp_path / "Modded", run_log[1])
    assert (output / "Images" / "picture.png").read_bytes() == b"picture"
    assert not (output / vp.DEFAULT_BACKUP_ROOT / "run").exists()
    assert followed(run_log[0]) == []
    assert not [rel for rel in vp.vanilla_rel_files(game, tmp_path / "Other") if rel.startswith(vp.DEFAULT_BACKUP_ROOT)]


def test_a_looping_link_in_the_backup_folder_neither_refuses_nor_is_followed(tmp_path, game, junction, run_log):
    junction(game / vp.DEFAULT_BACKUP_ROOT / "loop", game)
    output = copy(game, tmp_path / "Modded", run_log[1])
    assert (output / "Images" / "picture.png").read_bytes() == b"picture"
    assert not (output / vp.DEFAULT_BACKUP_ROOT / "loop").exists()


def test_a_backup_folder_that_is_itself_a_link_is_neither_checked_nor_followed(tmp_path, game, junction, run_log):
    gone = tmp_path / "Gone"
    gone.mkdir()
    junction(game / vp.DEFAULT_BACKUP_ROOT, gone)
    gone.rmdir()
    output = copy(game, tmp_path / "Modded", run_log[1])
    assert (output / "Images" / "picture.png").read_bytes() == b"picture"
    assert followed(run_log[0]) == []
