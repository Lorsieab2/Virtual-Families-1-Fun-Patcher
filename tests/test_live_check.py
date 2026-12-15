"""The live-check harness (tools/vf1_live_check.py): a live check runs a COPY of the patched game with everything
outside the real Documents\\LDW.

The owner (Q65): "VF live tests keep everything outside Documents\\LDW (Documents redirected to a scratch folder)."
The harness copies the patched game into a scratch folder, picks <scratch>\\Documents as that copy's Custom Save
Folder (the Virtual Villagers patcher's companion, "VF1 Save Folder.dll", makes it stand in for Documents in every
Documents lookup of the game's process) and refuses to run when it cannot prove the redirect.

No game is launched here: the plan is pure, and the launch is driven with a stand-in process. Every folder is a temp
folder; "Documents" is a temp folder too, so nothing reads or writes the real one.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

import vf1_live_check as lc
import vf1_patcher
import vf1_save_folder as sf

EXE = "Virtual Families - Modded.exe"
STEM = "Virtual Families - Modded"
COMPANION_BYTES = b"MZ\x90\x00 a save folder companion  VvfpStartup\x00"
FUN_BYTES = b"MZ\x90\x00 vf1fun  VvfpStartup\x00" + "VF1 Save Folder.txt".encode("utf-16-le")


@pytest.fixture
def current_exe(monkeypatch):
    """The copy's executable carries this patcher's loader (WinMain stub): what vf1_patcher reports for it."""
    monkeypatch.setattr(vf1_patcher, "executable_patch_state", lambda data: "current")


def patched_copy(root: Path, companion: bool = True, fun: bytes = FUN_BYTES) -> Path:
    game = root / "Patched Game"
    files = game / vf1_patcher.PATCHER_FOLDER
    files.mkdir(parents=True)
    (game / EXE).write_bytes(b"MZ a patched executable")
    (game / "Images").mkdir()
    (game / "Images" / "a.png").write_bytes(b"png")
    (files / vf1_patcher.DLL_NAME).write_bytes(fun)
    if companion:
        (files / sf.COMPANION).write_bytes(COMPANION_BYTES)
    return game


def inside(path: Path, folder: Path) -> bool:
    a, b = os.path.normcase(str(Path(path).resolve())), os.path.normcase(str(Path(folder).resolve()))
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


@pytest.fixture
def setup(tmp_path, current_exe):
    docs = tmp_path / "Real Documents"
    (docs / "LDW" / STEM).mkdir(parents=True)
    (docs / "LDW" / STEM / "Virtual Families1.ldw").write_bytes(b"the owner's family")
    game = patched_copy(tmp_path)
    scratch = tmp_path / "scratch"
    return docs, game, scratch


# ---------------------------------------------------------------------------
# The plan: where the game and the harness write
# ---------------------------------------------------------------------------


def test_the_save_root_and_the_launch_are_under_the_scratch_folder(setup):
    docs, game, scratch = setup
    plan = lc.make_plan(game, scratch, documents=docs)
    assert plan.documents_root == scratch / "Documents"
    assert plan.save_folder == scratch / "Documents" / "LDW" / STEM
    assert plan.game_dir == scratch / "Game"
    assert plan.exe == scratch / "Game" / EXE
    assert plan.command == [str(scratch / "Game" / EXE)]
    assert plan.cwd == scratch / "Game"
    assert plan.choice_file == scratch / "Game" / vf1_patcher.PATCHER_FOLDER / sf.CHOICE_FILE
    assert plan.companion == scratch / "Game" / vf1_patcher.PATCHER_FOLDER / sf.COMPANION
    assert inside(Path(plan.env["TEMP"]), scratch) and inside(Path(plan.env["TMP"]), scratch)
    assert plan.real_documents == docs
    assert plan.real_save_folder == docs / "LDW" / STEM


def test_every_path_the_plan_writes_is_under_the_scratch_folder_and_none_under_documents(setup):
    docs, game, scratch = setup
    plan = lc.make_plan(game, scratch, documents=docs)
    assert plan.writes
    for path in plan.writes:
        assert inside(path, scratch), path
        assert not inside(path, docs), path
        assert not inside(path, game), path


def test_plan_mode_lists_every_path_it_would_write_and_writes_nothing(setup, capsys, monkeypatch):
    docs, game, scratch = setup
    monkeypatch.setattr(sf, "documents_folder", lambda: docs)     # found at run time, never a fixed path
    before = sorted(p for p in game.parent.rglob("*"))
    assert lc.main(["--game", str(game), "--scratch", str(scratch), "--plan"]) == 0
    out = capsys.readouterr().out
    plan = lc.make_plan(game, scratch, documents=docs)
    for path in plan.writes:
        assert str(path) in out
    assert str(plan.documents_root) in out and str(docs) in out
    assert not scratch.exists()
    assert sorted(p for p in game.parent.rglob("*")) == before


def test_documents_is_found_at_run_time(setup, monkeypatch):
    docs, game, scratch = setup
    other = docs.parent / "Moved Documents"
    monkeypatch.setattr(sf, "documents_folder", lambda: other)
    assert lc.make_plan(game, scratch).real_documents == other


def test_a_companion_from_the_build_is_copied_into_the_scratch_copy_only(tmp_path, current_exe):
    docs = tmp_path / "Real Documents"
    docs.mkdir()
    game = patched_copy(tmp_path, companion=False)
    built = tmp_path / "build" / sf.COMPANION
    built.parent.mkdir()
    built.write_bytes(COMPANION_BYTES)
    plan = lc.make_plan(game, tmp_path / "scratch", documents=docs, companion=built)
    assert plan.companion in plan.writes
    lc.prepare(plan)
    assert plan.companion.read_bytes() == COMPANION_BYTES
    assert not (game / vf1_patcher.PATCHER_FOLDER / sf.COMPANION).exists()


# ---------------------------------------------------------------------------
# Refusals: no proof of the redirect, no run
# ---------------------------------------------------------------------------


def test_it_refuses_when_documents_cannot_be_found(setup, monkeypatch):
    _docs, game, scratch = setup
    monkeypatch.setattr(sf, "documents_folder", lambda: None)
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, scratch)
    assert lc.main(["--game", str(game), "--scratch", str(scratch), "--plan"]) == lc.REFUSED


@pytest.mark.parametrize("where", ["inside", "same", "holds"])
def test_it_refuses_a_scratch_folder_that_is_or_overlaps_documents(setup, where):
    docs, game, _scratch = setup
    scratch = {"inside": docs / "scratch", "same": docs, "holds": docs.parent}[where]
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, scratch, documents=docs)


def test_it_refuses_a_scratch_folder_inside_the_game_folder(setup):
    docs, game, _scratch = setup
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, game / "scratch", documents=docs)


def test_it_refuses_a_scratch_folder_holding_other_files(setup):
    docs, game, scratch = setup
    scratch.mkdir()
    (scratch / "someone else's file.txt").write_text("x")
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, scratch, documents=docs)


def test_it_refuses_a_save_root_the_companion_could_not_use(setup):
    docs, game, scratch = setup
    deep = scratch / ("x" * 160)
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, deep, documents=docs)
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, scratch.parent / "LDW" / "scratch", documents=docs)


def test_it_refuses_a_copy_without_the_companion(tmp_path, current_exe):
    docs = tmp_path / "Real Documents"
    docs.mkdir()
    game = patched_copy(tmp_path, companion=False)
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, tmp_path / "scratch", documents=docs)
    not_it = tmp_path / sf.COMPANION
    not_it.write_bytes(b"MZ something else")
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, tmp_path / "scratch", documents=docs, companion=not_it)


@pytest.mark.parametrize("state", ["vanilla", "other_version", "unknown"])
def test_it_refuses_an_executable_without_the_loader_that_starts_the_companion(tmp_path, monkeypatch, state):
    monkeypatch.setattr(vf1_patcher, "executable_patch_state", lambda data: state)
    docs = tmp_path / "Real Documents"
    docs.mkdir()
    game = patched_copy(tmp_path)
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, tmp_path / "scratch", documents=docs)


def test_it_refuses_a_vf1fun_that_does_not_start_the_companion(tmp_path, current_exe):
    docs = tmp_path / "Real Documents"
    docs.mkdir()
    game = patched_copy(tmp_path, fun=b"MZ an older vf1fun.dll")
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, tmp_path / "scratch", documents=docs)


def test_it_refuses_a_folder_with_no_single_game_executable(setup):
    docs, game, scratch = setup
    (game / "Another.exe").write_bytes(b"MZ")
    with pytest.raises(lc.LiveCheckRefused):
        lc.make_plan(game, scratch, documents=docs)
    assert lc.make_plan(game, scratch, documents=docs, exe_name=EXE).exe.name == EXE


# ---------------------------------------------------------------------------
# Prepare: the copy, its choice, the source untouched
# ---------------------------------------------------------------------------


def test_prepare_points_the_copy_at_the_scratch_documents_and_leaves_the_source_alone(setup):
    docs, game, scratch = setup
    owner_save = (docs / "LDW" / STEM / "Virtual Families1.ldw").read_bytes()
    plan = lc.make_plan(game, scratch, documents=docs)
    lc.prepare(plan)
    choice = sf.read_choice(plan.exe)
    assert choice.usable and choice.root == plan.documents_root
    assert plan.documents_root.is_dir() and (plan.game_dir / "Images" / "a.png").is_file()
    assert not (game / vf1_patcher.PATCHER_FOLDER / sf.CHOICE_FILE).exists()
    assert sorted(p.name for p in (docs / "LDW").iterdir()) == [STEM]
    assert (docs / "LDW" / STEM / "Virtual Families1.ldw").read_bytes() == owner_save
    assert not plan.save_folder.exists()          # the game makes it: the harness never does


def test_a_scratch_folder_from_an_earlier_run_can_be_used_again(setup):
    docs, game, scratch = setup
    lc.prepare(lc.make_plan(game, scratch, documents=docs))
    plan = lc.make_plan(game, scratch, documents=docs)
    lc.prepare(plan)
    assert sf.read_choice(plan.exe).root == plan.documents_root


def _owner_pictures(docs: Path) -> Path:
    pictures = docs / "Pictures"
    pictures.mkdir()
    (pictures / "a.png").write_bytes(b"the owner's picture")
    return pictures


@pytest.mark.skipif(os.name != "nt", reason="a directory junction is Windows-only")
@pytest.mark.parametrize("where", ["Game/Images", "Documents/LDW"])
def test_a_reused_scratch_folder_with_a_junction_inside_is_refused_before_anything_is_written(setup, where):
    """copytree(dirs_exist_ok=True) follows a junction already in the destination: the copy would land in the place
    it names (the real Documents here), so a reused scratch folder holding one is refused before anything is written."""
    import _winapi
    docs, game, scratch = setup
    lc.prepare(lc.make_plan(game, scratch, documents=docs))
    pictures = _owner_pictures(docs)
    link = scratch.joinpath(*where.split("/"))
    if link.is_dir():
        for child in link.iterdir():
            child.unlink()
        link.rmdir()
    link.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(pictures), str(link))
    with pytest.raises(lc.LiveCheckRefused, match="link"):
        lc.prepare(lc.make_plan(game, scratch, documents=docs))
    assert sorted(p.name for p in pictures.iterdir()) == ["a.png"]
    assert (pictures / "a.png").read_bytes() == b"the owner's picture"


def test_a_reused_scratch_folder_with_a_hard_linked_file_inside_is_refused_before_anything_is_written(setup):
    """Copying onto a file hard-linked to another place writes into that place's file too."""
    docs, game, scratch = setup
    lc.prepare(lc.make_plan(game, scratch, documents=docs))
    pictures = _owner_pictures(docs)
    copied = scratch / lc.GAME / "Images" / "a.png"
    copied.unlink()
    os.link(pictures / "a.png", copied)
    with pytest.raises(lc.LiveCheckRefused, match="hard link"):
        lc.prepare(lc.make_plan(game, scratch, documents=docs))
    assert (pictures / "a.png").read_bytes() == b"the owner's picture"


# ---------------------------------------------------------------------------
# The run: watched, stopped at once when the redirect is not in effect
# ---------------------------------------------------------------------------


class Game:
    """A stand-in for the game's process: `steps` polls, then it exits; `on_poll(n)` runs at each poll."""

    def __init__(self, steps: int, on_poll=None):
        self.pid = 4242
        self.steps = steps
        self.polls = 0
        self.on_poll = on_poll
        self.killed = False
        self.args = None

    def poll(self):
        self.polls += 1
        if self.on_poll:
            self.on_poll(self.polls)
        return 0 if self.killed or self.polls > self.steps else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


def launcher(game: Game):
    def popen(args, cwd=None, env=None):
        game.args = (args, cwd, env)
        return game
    return popen


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def run(plan, game, modules):
    clock = Clock()
    return lc.run(plan, popen=launcher(game), modules=modules, clock=clock, sleep=clock.sleep, proof_seconds=5)


@pytest.fixture
def prepared(setup):
    docs, game, scratch = setup
    plan = lc.make_plan(game, scratch, documents=docs)
    lc.prepare(plan)
    return plan


def test_a_run_passes_when_the_companion_is_loaded_and_documents_is_untouched(prepared):
    game = Game(steps=20)
    result = run(prepared, game, modules=lambda pid: [str(prepared.companion)])
    assert result.ok, result.lines
    args, cwd, env = game.args
    assert args == prepared.command and Path(cwd) == prepared.cwd
    assert env["TEMP"] == prepared.env["TEMP"] and env["TMP"] == prepared.env["TMP"]
    assert not game.killed


def test_a_run_is_stopped_when_the_companion_never_loads(prepared):
    game = Game(steps=10_000)
    result = run(prepared, game, modules=lambda pid: [])
    assert not result.ok and game.killed


def test_a_run_is_stopped_when_the_companion_logs_that_it_could_not_redirect(prepared):
    log = prepared.companion.with_name(sf.LOG_FILE)

    def gives_up(n):
        if n == 3:
            log.write_text("2026-12-14 10:00:00  Your chosen save folder couldn't be used; ...\r\n", encoding="utf-8")

    game = Game(steps=10_000, on_poll=gives_up)
    result = run(prepared, game, modules=lambda pid: [str(prepared.companion)])
    assert not result.ok and game.killed
    assert any("couldn't be used" in line for line in result.lines)


def test_a_run_is_stopped_when_the_real_documents_ldw_changes(prepared):
    real = prepared.real_save_folder

    def writes_documents(n):
        if n == 3:
            (real / "ldwLog.txt").write_text("a write in the real Documents")

    game = Game(steps=10_000, on_poll=writes_documents)
    result = run(prepared, game, modules=lambda pid: [str(prepared.companion)])
    assert not result.ok and game.killed


def test_a_run_is_stopped_when_an_existing_file_in_the_real_save_folder_changes(prepared):
    """Overwriting a file does not change its folders' times: the files themselves are watched during the run."""
    nested = prepared.real_save_folder / "Patcher Data"
    nested.mkdir()
    owner_file = nested / "state.txt"
    owner_file.write_bytes(b"the owner's state")
    folder_times = {p: os.stat(p).st_mtime_ns for p in (nested, prepared.real_save_folder,
                                                         prepared.real_documents / sf.LDW)}

    def overwrites(n):
        if n == 3:
            owner_file.write_bytes(b"a game's overwrite, longer")
            for path, mtime in folder_times.items():
                os.utime(path, ns=(mtime, mtime))

    game = Game(steps=10_000, on_poll=overwrites)
    result = run(prepared, game, modules=lambda pid: [str(prepared.companion)])
    assert not result.ok and game.killed
    assert game.polls < 10, game.polls


def test_a_run_is_stopped_when_the_companion_starts_a_full_log_again(prepared):
    """Past 256 KiB the companion empties its log before it writes the next failure: smaller is a change too."""
    log = prepared.companion.with_name(sf.LOG_FILE)
    log.write_bytes(b"an earlier failure\r\n" * 14_000)          # over 256 KiB
    assert log.stat().st_size > 256 * 1024

    def starts_again(n):
        if n == 3:
            log.write_text("2026-12-14 10:00:00  Your chosen save folder couldn't be used; ...\r\n", encoding="utf-8")

    game = Game(steps=10_000, on_poll=starts_again)
    result = run(prepared, game, modules=lambda pid: [str(prepared.companion)])
    assert not result.ok and game.killed
    assert any("couldn't be used" in line for line in result.lines)


def test_a_full_log_started_again_after_the_game_exits_fails_the_run(prepared):
    log = prepared.companion.with_name(sf.LOG_FILE)
    log.write_bytes(b"an earlier failure\r\n" * 14_000)
    game = Game(steps=5)

    def exits(n):
        if n == 6:
            log.write_text("2026-12-14 10:00:00  Your chosen save folder couldn't be used; ...\r\n", encoding="utf-8")

    game.on_poll = exits
    result = run(prepared, game, modules=lambda pid: [str(prepared.companion)])
    assert not result.ok
    assert any("couldn't be used" in line for line in result.lines)


def test_a_run_refuses_to_launch_an_unprepared_copy(setup):
    docs, game, scratch = setup
    plan = lc.make_plan(game, scratch, documents=docs)
    stand_in = Game(steps=1)
    with pytest.raises(lc.LiveCheckRefused):
        run(plan, stand_in, modules=lambda pid: [])
    assert stand_in.args is None
