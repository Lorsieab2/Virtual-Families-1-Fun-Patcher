"""Custom Save Folder, the patcher side (patcher/vf1_save_folder.py): the Virtual Villagers patcher's
src/vv_save_folder.py with this game's names. No DLL is built or loaded here."""
import argparse
import json
import os
from pathlib import Path

import pytest

import vf1_close_check
import vf1_patcher as vp
import vf1_save_backup
import vf1_save_folder as sf


@pytest.fixture(autouse=True)
def _no_remembered_roots():
    sf.remember_roots([])
    yield
    sf.remember_roots([])


def _copy(tmp_path: Path, exe_name: str = "Virtual Families - Modded.exe") -> Path:
    game = tmp_path / "game"
    (game / sf.PATCHER_FILES_FOLDER).mkdir(parents=True)
    exe = game / exe_name
    exe.write_bytes(b"MZ")
    (game / sf.PATCHER_FILES_FOLDER / sf.COMPANION).write_bytes(b"MZ")
    return exe


def test_the_stem_is_cut_at_the_first_dot():
    assert sf.exe_stem("Virtual Families - Modded 1.5.exe") == "Virtual Families - Modded 1"
    assert sf.exe_stem(r"C:\x.y\Virtual Families - Modded.exe") == "Virtual Families - Modded"
    assert vp.save_dir_for_exe("Virtual Families - Modded 1.5.exe").name == "Virtual Families - Modded 1"


def test_no_choice_file_means_documents(tmp_path):
    exe = _copy(tmp_path)
    docs = tmp_path / "Documents"
    assert sf.read_choice(exe) == sf.Choice(None)
    assert sf.save_folder_for(exe, docs) == docs / "LDW" / "Virtual Families - Modded"


def test_the_choice_file_holds_the_root_and_the_game_adds_ldw_and_its_name(tmp_path):
    exe = _copy(tmp_path)
    written = sf.write_choice(sf.patcher_files_folder(exe), r"D:\My Saves\\")
    assert Path(sf.shown(written)) == sf.choice_path(exe)
    text = Path(sf.shown(written)).read_text(encoding="utf-8")
    assert "version=1\n" in text and "folder=D:\\My Saves\n" in text
    assert sf.read_choice(exe) == sf.Choice(Path(r"D:\My Saves"))
    assert sf.save_folder_for(exe, tmp_path) == Path(r"D:\My Saves\LDW\Virtual Families - Modded")
    assert vf1_close_check.save_folder_for(exe, tmp_path) == Path(r"D:\My Saves\LDW\Virtual Families - Modded")
    assert vp.save_dir_for_exe(exe.name, exe.parent) == Path(r"D:\My Saves\LDW\Virtual Families - Modded")


def test_an_empty_folder_line_is_the_default_and_a_bad_file_is_not_usable(tmp_path):
    exe = _copy(tmp_path)
    sf.write_choice(sf.patcher_files_folder(exe), None)
    assert sf.read_choice(exe) == sf.Choice(None)
    for data in (b"folder=D:\\x\n", b"version=2\nfolder=D:\\x\n", b"\xff\xfe", b"version=1\nfolder=relative\n"):
        sf.choice_path(exe).write_bytes(data)
        assert sf.read_choice(exe) == sf.Choice(None, usable=False)
    sf.choice_path(exe).write_bytes(b"\xef\xbb\xbf; note\r\nversion=1\r\nfolder=E:\\\r\n")
    assert sf.read_choice(exe) == sf.Choice(Path("E:\\"))


def test_normalize_root_refuses_what_the_game_cannot_use():
    assert sf.normalize_root("D:") == Path("D:\\")
    assert sf.normalize_root("D:/Saves/") == Path(r"D:\Saves")
    for bad in ("Saves", r"D:\a|b", "D:\\" + "x" * 160, r"\\?\D:\x"):
        with pytest.raises(sf.SaveRootError):
            sf.normalize_root(bad)


def test_check_root_makes_and_writes_and_refuses_ldw_and_the_game_folder(tmp_path):
    root, warnings = sf.check_root(tmp_path / "Saves")
    assert root == tmp_path / "Saves" and root.is_dir() and not list(root.iterdir())
    assert sf.CLOUD_NOTE not in warnings
    with pytest.raises(sf.SaveRootError):
        sf.check_root(tmp_path / "Saves" / "LDW")
    with pytest.raises(sf.SaveRootError):
        sf.check_root(tmp_path / "game" / "inside", game_folders=[tmp_path / "game"])


def test_a_onedrive_folder_gets_the_one_line_note(tmp_path, monkeypatch):
    monkeypatch.setenv("OneDrive", str(tmp_path / "OneDrive"))
    _root, warnings = sf.check_root(tmp_path / "OneDrive" / "Saves")
    assert warnings == [sf.CLOUD_NOTE]


def test_the_save_tools_look_in_remembered_roots_and_skip_backups(tmp_path):
    docs, picked = tmp_path / "Documents", tmp_path / "Picked"
    (docs / "LDW" / "Virtual Families - Modded").mkdir(parents=True)
    (picked / "LDW" / "Virtual Families - Modded").mkdir(parents=True)
    (picked / "LDW" / sf.BACKUPS / "Virtual Families - Modded 2026-12-11 10-00").mkdir(parents=True)
    assert vf1_save_backup.find_save_folders(docs) == [docs / "LDW" / "Virtual Families - Modded"]
    sf.remember_roots([str(picked), str(picked) + "\\", "not a root"])
    assert sf.remembered_roots() == [picked]
    found = vf1_save_backup.find_save_folders(docs)
    assert sorted(found) == sorted([docs / "LDW" / "Virtual Families - Modded",
                                    picked / "LDW" / "Virtual Families - Modded"])
    labels = [sf.folder_label(f, found) for f in found]
    assert len(set(labels)) == 2
    assert sf.is_backup_folder(picked / "LDW" / sf.BACKUPS / "x")
    assert not sf.is_backup_folder(picked / "LDW" / "Virtual Families - Modded")
    # the backups' folder name never matches a scan's prefix
    assert not sf.BACKUPS.casefold().startswith(vf1_save_backup.PATCHER_SAVE_FOLDER.casefold())
    assert not sf.BACKUPS.casefold().startswith(vf1_save_backup.GAME_NAME.casefold())


def _folder(path: Path, files: dict[str, bytes]) -> Path:
    for rel, data in files.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_bytes(data)
    return path


def test_a_switch_copies_everything_and_verifies_and_leaves_the_originals(tmp_path):
    old = _folder(tmp_path / "a" / "LDW" / "G", {"Virtual Families1.ldw": b"one", "ldwLog.txt": b"log",
                                                 "Virtual Families 1 Patcher Data/x.dat": b"data"})
    new = tmp_path / "b" / "LDW" / "G"
    lines: list[str] = []
    plan = sf.plan_switch(old, new)
    assert plan.clashes == [] and len(plan.files) == 3
    result = sf.apply_switch(plan, log=lines.extend)
    assert sorted(map(str, result.copied)) == sorted(map(str, plan.files)) and result.backup is None
    for rel in plan.files:       # relative to LDW, in the same layout (the inventory)
        assert (new.parent / rel).read_bytes() == (old.parent / rel).read_bytes()
    assert (old / "Virtual Families1.ldw").read_bytes() == b"one"
    assert lines and "3 file(s)" in lines[0]


def test_a_clash_is_backed_up_first_then_replaced_or_kept(tmp_path):
    old = _folder(tmp_path / "a" / "LDW" / "G", {"s1.ldw": b"new", "s2.ldw": b"only here"})
    for keep, expected in ((sf.KEEP_COPIED, b"new"), (sf.KEEP_EXISTING, b"there")):
        root = tmp_path / keep
        new = _folder(root / "LDW" / "G", {"s1.ldw": b"there"})
        plan = sf.plan_switch(old, new)
        assert plan.clashes == [Path("G/s1.ldw")]
        assert plan.backup.parent == root / "LDW" / sf.BACKUPS and plan.backup.name.startswith("G ")
        assert sf.clash_lines(plan)[0].startswith("s1.ldw: being copied ")
        result = sf.apply_switch(plan, keep)
        assert (new / "s1.ldw").read_bytes() == expected
        assert (new / "s2.ldw").read_bytes() == b"only here"
        assert (plan.backup / "G" / "s1.ldw").read_bytes() == b"there"
        assert result.backup == plan.backup
        assert result.kept == ([Path("G/s1.ldw")] if keep == sf.KEEP_EXISTING else [])


def test_a_failed_copy_raises_and_names_the_folder_still_in_use(tmp_path, monkeypatch):
    old = _folder(tmp_path / "a" / "LDW" / "G", {"s1.ldw": b"one"})
    plan = sf.plan_switch(old, tmp_path / "b" / "LDW" / "G")

    def fail(_source, _destination):
        raise OSError("disk full")

    monkeypatch.setattr(sf, "_copy_verified", fail)
    with pytest.raises(sf.SwitchError) as caught:
        sf.apply_switch(plan)
    assert "NOT changed" in str(caught.value) and str(old) in str(caught.value)


def test_the_switch_log_and_last_problem_live_beside_the_companion(tmp_path):
    exe = _copy(tmp_path)
    sf.switch_log(exe, ["Switch: a -> b"])
    log = sf.patcher_files_folder(exe) / sf.SWITCH_LOG
    assert "Switch: a -> b" in log.read_text(encoding="utf-8")
    assert sf.last_problem(exe) is None
    (sf.patcher_files_folder(exe) / sf.LOG_FILE).write_text("first\nthe drive was not there\n\n", encoding="utf-8")
    assert sf.last_problem(exe) == "the drive was not there"


def test_apply_ships_the_companion_and_keeps_the_choice_across_a_rebuild():
    assert vp.SAVE_FOLDER_DLL_REL == f"{vp.PATCHER_FOLDER}/VF1 Save Folder.dll"
    source = Path(vp.__file__).read_text(encoding="utf-8")
    assert "writes[SAVE_FOLDER_DLL_REL] = read_payload(" in source
    assert "writes[SAVE_FOLDER_CHOICE_REL] = old_choice_path.read_bytes()" in source
    assert os.path.normcase(vp.SAVE_FOLDER_CHOICE_REL).endswith(os.path.normcase(sf.CHOICE_FILE))


def test_a_rebuild_keeps_the_save_folder_logs_too():
    """The choice file and both logs beside it (the switch log, the companion's log) are the player's: a rebuild
    writes them back as they were. Everything is logged (the owner), so no log is lost to a re-patch."""
    assert vp.SAVE_FOLDER_SWITCH_LOG_REL == f"{vp.PATCHER_FOLDER}/{sf.SWITCH_LOG}"
    assert vp.SAVE_FOLDER_LOG_REL == f"{vp.PATCHER_FOLDER}/{sf.LOG_FILE}"
    manifest = json.loads((Path(vp.__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    for rel in (vp.SAVE_FOLDER_CHOICE_REL, vp.SAVE_FOLDER_SWITCH_LOG_REL, vp.SAVE_FOLDER_LOG_REL):
        taken = dict(manifest, settings=[*manifest["settings"], {
            "id": "Taker", "label": "Taker", "default": True, "files": [{"source": "x.txt", "target": rel}]}])
        with pytest.raises(vp.PatchError, match="belongs to the patcher itself"):
            vp.manifest_settings(taken)


def test_a_re_patch_keeps_the_choice_file_and_both_logs(workdir, vanilla_unchanged):
    """A real re-patch from the vanilla game (it rebuilds the modded folder): the three files survive, byte for
    byte. Needs a vanilla game (VF1_VANILLA_DIR); skipped without one, as every build test."""
    def apply() -> dict:
        args = argparse.Namespace(
            game_dir=str(vanilla_unchanged), output_dir=str(workdir / "out"), output_parent_dir=None,
            manifest=str(workdir / "patcher" / "manifest.json"), backup_dir=None, log=None, dry_run=False,
            enable=None, disable=None, enable_all=False, disable_all=False, exe_name=None, dll=None, exe=None,
            progress_callback=lambda message: None)
        assert vp.apply_manifest(args) == 0
        return args.last_apply_summary

    apply()
    out = workdir / "out"
    kept = {vp.SAVE_FOLDER_CHOICE_REL: sf.choice_text(r"D:\My Saves", previous="").encode("utf-8"),
            vp.SAVE_FOLDER_SWITCH_LOG_REL: b"2026-12-13 10:00:00  Save root set to D:\\My Saves.\r\n",
            vp.SAVE_FOLDER_LOG_REL: b"2026-12-13 10:05:00  The drive was not there: Documents this session.\r\n"}
    for rel, data in kept.items():
        (out / rel).write_bytes(data)
    (out / vp.PATCHER_FOLDER / "stray.txt").write_bytes(b"not kept")
    summary = apply()
    assert summary["mode"] == "vanilla_to_modded_output"
    assert not (out / vp.PATCHER_FOLDER / "stray.txt").exists()        # a rebuild: what is not kept is gone
    for rel, data in kept.items():
        assert (out / rel).read_bytes() == data, rel


def test_the_transparency_log_names_the_save_folder_as_the_game_does():
    """The game cuts the executable's name at its FIRST dot (exe_stem, the companion's vf_save_exe_stem): so does
    the Transparency Log's "Saves:" line."""
    manifest = json.loads((Path(vp.__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    manifest["output"] = dict(manifest.get("output") or {}, default_exe_name="Virtual Families - Modded 1.5.exe")
    text = vp.transparency_log_text(manifest)
    assert "- Saves: Documents\\LDW\\Virtual Families - Modded 1, separate" in text
    assert "LDW\\Virtual Families - Modded 1.5," not in text


# The game cuts its executable's name at the FIRST dot to name its save folder (MakePath 0x402FC0: strchr(name, '.')
# = 0 once, after the last backslash), so "VF1 v1.2 Test.exe" saves in LDW\VF1 v1. Every place the patcher names
# that folder uses vf1_save_folder.exe_stem, the same rule.
DOTTED_EXE = "VF1 v1.2 Test.exe"
DOTTED_FOLDER = "VF1 v1"


def test_a_dotted_exe_name_in_the_transparency_log():
    manifest = json.loads((Path(vp.__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    manifest["output"] = dict(manifest.get("output") or {}, default_exe_name=DOTTED_EXE)
    text = vp.transparency_log_text(manifest)
    assert f"- Saves: Documents\\LDW\\{DOTTED_FOLDER}, separate" in text


def test_a_dotted_exe_name_in_the_apply_summary(workdir, vanilla_unchanged):
    """A dry run (nothing written but its log): the summary names the save folder as the game does. Needs a vanilla
    game (VF1_VANILLA_DIR); skipped without one, as every build test."""
    args = argparse.Namespace(
        game_dir=str(vanilla_unchanged), output_dir=str(workdir / "out"), output_parent_dir=None,
        manifest=str(workdir / "patcher" / "manifest.json"), backup_dir=None, log=None, dry_run=True,
        enable=None, disable=None, enable_all=False, disable_all=False, exe_name=DOTTED_EXE, dll=None, exe=None,
        progress_callback=lambda message: None)
    assert vp.apply_manifest(args) == 0
    summary = args.last_apply_summary
    assert summary["modded_exe_name"] == DOTTED_EXE
    assert summary["modded_save_folder_name"] == DOTTED_FOLDER
    assert summary["modded_save_dir"].endswith("LDW\\" + DOTTED_FOLDER)


def test_a_dotted_exe_name_in_the_save_tools_list(tmp_path, monkeypatch):
    """The Tools tab looks for the save folders of the exes in the Modded output folder (the patcher window's
    _save_folders): the dotted exe's folder is found by its first-dot name, not by the last-dot one."""
    import types

    import vf1_patcher_gui as gui
    out = tmp_path / "out"
    out.mkdir()
    (out / DOTTED_EXE).write_bytes(b"MZ")
    documents = tmp_path / "Documents"
    (documents / "LDW" / DOTTED_FOLDER).mkdir(parents=True)
    (documents / "LDW" / "VF1 v1.2 Test").mkdir()
    monkeypatch.setattr(gui.save_backup, "documents_folder", lambda: documents)
    window = types.SimpleNamespace(output_dir_var=types.SimpleNamespace(get=lambda: str(out)))
    found_documents, folders = gui.VF1PatcherGUI._save_folders(window)
    assert found_documents == documents
    assert documents / "LDW" / DOTTED_FOLDER in folders
    assert documents / "LDW" / "VF1 v1.2 Test" not in folders
