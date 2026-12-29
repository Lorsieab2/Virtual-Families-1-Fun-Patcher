"""Check logs automatically (patcher/vf1_close_check.py; vf1_patcher.with_check_logs; the Tools tab's box).

The close-time check is the Virtual Villagers patcher's "Check logs automatically" for a family: when the game closes,
each family played is checked with Check Saves & Logs' own checks, and only if Repair Saves & Logs can put something
right the player is asked Repair or Not now. Everything here runs on a save folder in tmp_path built from a fixture,
with a fake process list and a stand-in for the question; no game, real save or process is touched.
(vf1logs.dll starting it is tested under emulation in tests/test_family_history.py.)
"""
import os
import re
import time
import tkinter as tk
from pathlib import Path

import pytest

import vf1_close_check as cc
import vf1_patcher as vp
import vf1_save_backup as sb
from test_log_tools import BIRTH, Processes, app, folder, history_file, history_text, tk_root, tree, walk  # noqa: F401

STARTED = time.time()


def cut_log(folder):
    log = history_file(folder)
    log.write_bytes(history_text(BIRTH.format(name="Pennella"))[:-30])
    return log


def asked_and(answer):
    questions = []

    def ask(text):
        questions.append(text)
        return answer
    return questions, ask


def told():
    messages = []
    return messages, lambda text, error=False: messages.append((error, text))


# ------------------------------------------------------------------ the program the game starts


def test_the_save_folder_is_named_after_the_executable(tmp_path):
    assert cc.save_folder_for(Path(r"C:\Games\Virtual Families - Modded.exe"), tmp_path) == \
        tmp_path / "LDW" / "Virtual Families - Modded"
    assert cc.save_folder_for(Path(r"C:\Games\My.Game.exe"), tmp_path) == tmp_path / "LDW" / "My"


def test_only_the_families_saved_while_the_game_ran_are_checked(folder):
    save = folder / "Virtual Families1.ldw"
    old = STARTED - 3600
    os.utime(save, (old, old))
    assert cc.played_slots(folder, STARTED) == []
    os.utime(save, (STARTED + 1, STARTED + 1))
    assert cc.played_slots(folder, STARTED) == [1]


def test_a_clean_family_asks_nothing(folder):
    questions, ask = asked_and(True)
    assert cc.check_after_close(folder, STARTED - 60, ask=ask, tell=told()[1], processes=Processes()) == [(1, "ok")]
    assert questions == []


def test_not_now_changes_nothing_and_the_question_says_how_to_stop(folder):
    cut_log(folder)
    before = tree(folder)
    questions, ask = asked_and(False)
    assert cc.check_after_close(folder, STARTED - 60, ask=ask, tell=told()[1], processes=Processes()) == \
        [(1, "not now")]
    assert tree(folder) == before and not (folder / sb.BACKUPS_FOLDER).exists()
    text = questions[0]
    assert "Lorsieab2 (Save 1)" in text and "End cut-off records in the Family History log" in text
    assert "\"Not now\" changes nothing" in text and text.endswith(cc.HOW_TO_STOP)
    assert "untick \"Check logs automatically\"" in cc.HOW_TO_STOP and "patch the game again" in cc.HOW_TO_STOP


def test_repair_backs_up_first_and_says_what_it_did(folder):
    log = cut_log(folder)
    cut = log.read_bytes()
    messages, tell = told()
    assert cc.check_after_close(folder, STARTED - 60, ask=asked_and(True)[1], tell=tell, processes=Processes()) == \
        [(1, "repaired")]
    assert log.read_bytes().startswith(cut + b"\r\n\r\n[") and b"] Repaired 1\r\n" in log.read_bytes(), \
        "the line ended, then the repair's own record"
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_repair
    assert messages and messages[0][0] is False and "(before repair)" in messages[0][1]


def test_a_game_started_again_meanwhile_is_never_repaired(folder):
    cut_log(folder)
    before = tree(folder)
    messages, tell = told()
    assert cc.check_after_close(folder, STARTED - 60, ask=asked_and(True)[1], tell=tell,
                                processes=Processes(running=True)) == [(1, "failed")]
    assert tree(folder) == before
    assert messages[0][0] is True and "Quit the game first" in messages[0][1]


def test_main_waits_for_the_game_then_checks(folder, monkeypatch):
    order = []
    monkeypatch.setattr(cc, "save_folder_for", lambda exe, documents=None: folder)
    monkeypatch.setattr(cc, "wait_for_exit", lambda pid: order.append(("wait", pid)))
    monkeypatch.setattr(cc, "check_after_close", lambda where, since: order.append(("check", where)))
    assert cc.main(["--pid", "4321", "--exe", r"C:\Games\Virtual Families - Modded.exe"]) == 0
    assert order == [("wait", 4321), ("check", folder)]


def test_a_session_saved_in_documents_instead_is_checked_too(tmp_path, monkeypatch):
    """The save root picked could not be used, so the companion let the game save in Documents: both are looked at,
    and only a family saved while the game ran is checked."""
    import vf1_save_folder as sf
    exe = tmp_path / "game" / "My.Game.exe"
    exe.parent.mkdir()
    documents, root = tmp_path / "Documents", tmp_path / "Root"
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    assert cc.session_folders(exe) == [documents / "LDW" / "My"]                          # no choice: Documents only
    sf.write_choice(sf.patcher_files_folder(exe), root)
    places = [root / "LDW" / "My", documents / "LDW" / "My"]
    assert cc.session_folders(exe) == places
    for place in places:
        place.mkdir(parents=True)
    checked = []
    monkeypatch.setattr(cc, "wait_for_exit", lambda pid: None)
    monkeypatch.setattr(cc, "check_after_close", lambda where, since: checked.append(where))
    assert cc.main(["--pid", "1", "--exe", str(exe)]) == 0
    assert checked == places


def test_main_with_no_save_folder_does_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(cc, "save_folder_for", lambda exe, documents=None: tmp_path / "none")
    monkeypatch.setattr(cc, "wait_for_exit", lambda pid: None)
    monkeypatch.setattr(cc, "check_after_close", lambda *a: pytest.fail("checked a folder that is not there"))
    assert cc.main(["--pid", "1", "--exe", "x.exe"]) == 0


def test_the_question_window_answers_repair_or_not_now(tk_root):
    for press, expected in (("repair", "repair"), ("later", "not now"), ("close", "not now")):
        window, answer, repair, later = cc.build_prompt(tk_root, "Line one\nLine two")
        window.withdraw()
        assert window.title() == cc.TITLE
        assert str(repair.cget("text")) == "Repair" and str(later.cget("text")) == "Not now"
        assert "Line two" in window._vf1_text.get("1.0", "end")
        if press == "repair":
            repair.invoke()
        elif press == "later":
            later.invoke()
        else:
            window.tk.call(window.protocol("WM_DELETE_WINDOW"))     # the window's X
        assert answer.get() == expected


# ------------------------------------------------------------------ written into the game when it is patched


def test_with_check_logs_writes_the_setting_and_where_the_check_runs():
    data = vp.with_check_logs(b"", "on", python=r"C:\Python\pythonw.exe", patcher=r"C:\Patcher\Files")
    section = vp.read_ini_section(data, vp.CHECK_LOGS_SECTION)
    assert section == {"Automatic": "1", "Python": r"C:\Python\pythonw.exe", "Patcher": r"C:\Patcher\Files"}
    off = vp.with_check_logs(data, "off")
    assert vp.read_ini_section(off, vp.CHECK_LOGS_SECTION)["Automatic"] == "0"
    assert not vp.check_logs_automatically(off) and vp.check_logs_automatically(data)
    assert vp.check_logs_automatically(None)                       # never set: on, the default
    kept = vp.with_check_logs(off, None)
    assert vp.read_ini_section(kept, vp.CHECK_LOGS_SECTION)["Automatic"] == "0"
    assert vp.read_ini_section(vp.with_check_logs(b"", None, python="p", patcher="q"),
                               vp.CHECK_LOGS_SECTION)["Automatic"] == "1"
    with pytest.raises(vp.PatchError):
        vp.with_check_logs(b"", "maybe")


HANZI_PYTHON, HANZI_PATCHER = r"C:\Users\花子\Python\pythonw.exe", r"C:\Users\花子\Patcher Files"


def check_logs_text(python: str, patcher: str) -> str:
    return (f"[Patches]\r\nFamilyHistory=1\r\n\r\n[CheckLogs]\r\n{vp.CHECK_LOGS_COMMENT}\r\nAutomatic=1\r\n"
            f"Python={python}\r\nPatcher={patcher}\r\n")


def test_a_path_with_any_letters_goes_in_and_makes_the_file_unicode():
    """A path ANSI cannot hold (a Windows user folder named in Chinese) is written, never left out: the file becomes
    Windows' Unicode form (UTF-16 LE with a BOM), which vf1logs.dll's GetPrivateProfileStringW reads whole."""
    data = vp.with_check_logs(b"[Patches]\r\nFamilyHistory=1\r\n", "on", python=HANZI_PYTHON, patcher=HANZI_PATCHER)
    assert data == b"\xff\xfe" + check_logs_text(HANZI_PYTHON, HANZI_PATCHER).encode("utf-16-le")
    assert vp.read_ini_section(data, vp.CHECK_LOGS_SECTION) == {"Automatic": "1", "Python": HANZI_PYTHON,
                                                               "Patcher": HANZI_PATCHER}
    assert vp.read_ini_section(data, "Patches") == {"FamilyHistory": "1"}
    off = vp.with_check_logs(data, "off")                                   # every later write keeps the form
    assert off.startswith(b"\xff\xfe") and not vp.check_logs_automatically(off)
    assert vp.render_settings_ini(off, {"FamilyHistory": 0}).startswith(b"\xff\xfe")


def test_ascii_paths_give_the_same_bytes_as_before():
    base = b"[Patches]\r\nFamilyHistory=1\r\n"
    ascii_ini = vp.with_check_logs(base, "on", python=r"C:\Python\pythonw.exe", patcher=r"C:\Patcher Files")
    assert ascii_ini == check_logs_text(r"C:\Python\pythonw.exe", r"C:\Patcher Files").encode("ascii")
    assert vp.render_settings_ini(ascii_ini, {"FamilyHistory": 0}).isascii()   # and stays ANSI


def test_an_accented_path_makes_the_file_unicode_too():
    """Windows reads an ANSI file in the computer's own code page, so "Zoë" as one Latin-1 byte would read wrong on a
    Windows set to Japanese: any letter beyond ASCII makes the file Unicode, as a Chinese one does."""
    base = b"[Patches]\r\nFamilyHistory=1\r\n"
    zoe = vp.with_check_logs(base, "on", python=r"C:\Users\Zoë\pythonw.exe", patcher=r"C:\Users\Zoë\Files")
    assert zoe == b"\xff\xfe" + check_logs_text(r"C:\Users\Zoë\pythonw.exe", r"C:\Users\Zoë\Files").encode("utf-16-le")
    assert vp.read_ini_section(zoe, vp.CHECK_LOGS_SECTION)["Python"] == r"C:\Users\Zoë\pythonw.exe"
    old = b"[Patches]\r\nFamilyHistory=1\r\n\r\n[Cheats]\r\nName=Zo\xeb\r\n"           # an older ANSI file with Latin-1
    assert vp.render_settings_ini(old, {"FamilyHistory": 0}).startswith(b"\xff\xfe")
    assert vp.read_ini_section(vp.render_settings_ini(old, {"FamilyHistory": 0}), "Cheats") == {"Name": "Zoë"}


@pytest.mark.skipif(os.name != "nt", reason="Windows' own profile calls")
def test_windows_reads_the_unicode_file_as_vf1logs_does(tmp_path):
    """The calls vf1logs.dll's StartCloseCheck makes, on the file the patcher writes; and vf1fun.dll's own write
    ([Cheats], WritePrivateProfileStringW) keeps it Unicode."""
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ini = tmp_path / "settings.ini"
    ini.write_bytes(vp.with_check_logs(b"[Patches]\r\nFamilyHistory=1\r\n", "on", python=HANZI_PYTHON,
                                       patcher=HANZI_PATCHER))

    def read(section: str, key: str) -> str:
        buffer = ctypes.create_unicode_buffer(260)
        kernel32.GetPrivateProfileStringW(section, key, "", buffer, 260, str(ini))
        return buffer.value

    assert kernel32.GetPrivateProfileIntW("CheckLogs", "Automatic", 0, str(ini)) == 1
    assert (read("CheckLogs", "Python"), read("CheckLogs", "Patcher")) == (HANZI_PYTHON, HANZI_PATCHER)
    assert kernel32.WritePrivateProfileStringW("Cheats", "InterestRate", "5", str(ini))
    data = ini.read_bytes()
    assert data.startswith(b"\xff\xfe") and vp.read_ini_section(data, "Cheats") == {"InterestRate": "5"}
    assert vp.read_ini_section(data, vp.CHECK_LOGS_SECTION)["Python"] == HANZI_PYTHON


def test_only_wide_profile_calls_read_settings_ini():
    """settings.ini can be Unicode because nothing reads it the ANSI way: every DLL uses the wide profile calls (the
    one ANSI call is the Sharp Picture test harness's, on its own test file), and the game's executable reads only
    its own ldw.ini."""
    native = Path(vp.__file__).resolve().parents[1] / "native"
    narrow = re.compile(r"\b(?:Get|Write)PrivateProfile(?:String|Int|Section|SectionNames|Struct)A?\s*\(")
    found = [f"{path.relative_to(native)}:{n}" for path in sorted(native.rglob("*"))
             if path.suffix in (".c", ".cpp", ".h", ".inc") and path.name != "sharp_picture_harness.c"
             for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
             if narrow.search(line)]
    assert found == []



def test_the_close_check_script_is_the_one_the_dll_starts():
    source = (Path(vp.__file__).resolve().parents[1] / "native" / "vf1logs" / "vf1logs.cpp").read_text("utf-8")
    assert f'L"{vp.CHECK_LOGS_SCRIPT}"' in source and 'L"CheckLogs"' in source
    assert (Path(vp.__file__).resolve().parent / vp.CHECK_LOGS_SCRIPT).is_file()
    assert vp.CHECK_LOGS_SCRIPT == Path(cc.__file__).name


# ------------------------------------------------------------------ the box on the Tools tab


def test_the_box_is_under_check_and_repair_on_by_default_and_remembered(app, tmp_path):
    import vf1_patcher_gui as gui
    tools = app.root.nametowidget(app.sections.tabs()[2])
    boxes = [w for w in walk(tools) if w.winfo_class() == "TCheckbutton" and w.cget("text") == gui.CHECK_LOGS_LABEL]
    assert len(boxes) == 1 and app.check_logs_var.get() is True
    assert "check_logs_automatically" in app.help_keys
    boxes[0].invoke()
    assert app.check_logs_var.get() is False and app.status_var.get() == gui.CHECK_LOGS_OFF_STATUS
    assert gui.load_check_logs_automatically(tmp_path / "local.json") is False
    boxes[0].invoke()
    assert gui.load_check_logs_automatically(tmp_path / "local.json") is True
    assert app.status_var.get() == gui.CHECK_LOGS_ON_STATUS


def test_the_patch_run_carries_the_box(tmp_path):
    import vf1_patcher_gui as gui
    for value, expected in ((True, "on"), (False, "off"), (None, None)):
        args = gui.build_apply_namespace(game_dir=str(tmp_path), manifest=str(tmp_path / "manifest.json"),
                                         check_logs_automatically=value)
        assert args.check_logs_automatically == expected
