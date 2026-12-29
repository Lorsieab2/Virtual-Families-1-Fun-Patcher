"""Check logs automatically: the Virtual Villagers Fun Patcher's check when the game closes, for Virtual Families 1.

The Virtual Villagers patcher's setting of that name (beside its Check Saves & Logs and Repair Saves & Logs) makes every
game it builds check each village quietly and, only if something is wrong that it can put right, ask "Repair" or "Not
now" when the game is closed. This is the same for a family, with the very checks and repairs of Check Saves & Logs
and Repair Saves & Logs (vf1_log_tools), so the two can never disagree:

    * The patcher writes the setting into the game when it patches it (settings.ini [CheckLogs]: Automatic=1, the
      Python that runs the patcher and the patcher's own folder; vf1_patcher.with_check_logs). On by default.
    * When the game starts, the Family History log's DLL (vf1logs.dll StartCloseCheck) starts this file, with the
      game's process id and its executable, and does nothing else. Nothing is shown and nothing is read while the
      game runs: this program only waits for the game to close.
    * When the game has closed (quit, the window's X, or a crash), every family whose save was written while it ran is
      checked (vf1_log_tools.check, which only reads). Only when Repair Saves & Logs could put something right, one
      window asks Repair or Not now. Repair does it as Repair Saves & Logs does (the save folder backed up first, as
      "Backup <date> (before repair)"; refused if the game was started again meanwhile). Not now changes nothing, and
      the question comes back the next time that family is played and the game closed.
    * The window always says how to stop these checks: untick "Check logs automatically" on the patcher's Tools tab
      and patch the game again (the setting lives in the game, as in the Virtual Villagers patcher).

Not copied from the Virtual Villagers patcher, and why: its check runs inside the game, after the quit save and before
the game frees its village (a hook in each game's shutdown), with its own native scan and repair in every companion.
Here the check runs after the game has closed, so it needs no hook in the game, never delays or hangs the game's own
quit, covers a game closed without quitting too, and uses exactly the checks and repairs of the two tools. Its one
need is the patcher's own Python and folder, where they were when the game was patched; if either is gone, nothing is
started and nothing happens.
"""
from __future__ import annotations

import argparse
import contextlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import vf1_log_tools as log_tools  # noqa: E402
import vf1_long_paths as lp  # noqa: E402
import vf1_save_backup as save_backup  # noqa: E402
import vf1_window_text  # noqa: E402
from vf1_window_text import T, W  # noqa: E402

TITLE = W("close_check.title", "Virtual Families 1 Fun Patcher")
SETTING = W("close_check.setting", "Check logs automatically")
HOW_TO_STOP = W("close_check.how_to_stop", "To stop these checks, untick \"Check logs automatically\" on the Tools tab "
                "of the Virtual Families 1 Fun Patcher and patch the game again.")
# A save written up to this many seconds before this program started counts as written while the game ran (the game
# starts this program a moment after it opens; a file system's times can be two seconds coarse).
SLACK_SECONDS = 5.0


def save_folder_for(exe: Path, documents: Path | None = None) -> Path | None:
    """Where the game at ``exe`` saves: <Documents, or the save root picked for this copy>\\LDW\\<its file name cut at
    the first dot> (the game's MakePath; vf1_save_folder)."""
    import vf1_save_folder
    if not vf1_save_folder.exe_stem(exe):
        return None
    documents = documents if documents is not None else save_backup.documents_folder()
    return vf1_save_folder.save_folder_for(exe, documents)


def session_folders(exe: Path) -> list[Path]:
    """Where the game at ``exe`` may have saved this session: its save folder and, when a save root was picked, the one
    in Documents too. The companion lets the game save there for a session when that root cannot be used
    (vf1_save_folder.newer_fallback_saves); only a family saved while the game ran is checked (played_slots)."""
    import vf1_save_folder
    folders = [save_folder_for(exe)]
    if vf1_save_folder.read_choice(exe).root is not None:
        documents = save_backup.documents_folder()
        if documents is not None:
            folders.append(documents / vf1_save_folder.LDW / vf1_save_folder.exe_stem(exe))
    return list(dict.fromkeys(folder for folder in folders if folder is not None))


def wait_for_exit(pid: int) -> None:
    """Return when the process ``pid`` has ended (at once when it cannot be opened: it is gone)."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    synchronize, infinite = 0x00100000, 0xFFFFFFFF
    handle = kernel32.OpenProcess(synchronize, False, pid)
    if not handle:
        return
    try:
        kernel32.WaitForSingleObject(handle, infinite)
    finally:
        kernel32.CloseHandle(handle)


def played_slots(folder: Path, since: float) -> list[int]:
    """The slots whose save was written while the game ran: Virtual Families<N>.ldw changed at ``since`` or later."""
    out = []
    for slot in log_tools.SLOTS:
        try:
            changed = lp.long_path(log_tools.save_path(folder, slot)).stat().st_mtime
        except OSError:
            continue
        if changed >= since - SLACK_SECONDS:
            out.append(slot)
    return out


def family_label(result: log_tools.CheckResult) -> str:
    return T("close_check.family", "{family} (Save {slot})", family=result.family or T("close_check.no_name",
                                                                                         "(no name)"), slot=result.slot)


def fixes(result: log_tools.CheckResult) -> list:
    """What the close-time check asks about: the repairs of something wrong. The additions of what older records lack
    (Give last names to everyone in the family tree) and the renames (Restore names the Details screen cut short, Number
    duplicate names) are never asked about here: they are offered only in Repair Saves & Logs, where the player sees
    the list and ticks them."""
    return [fix for fix in result.repairs if not fix.addition and not fix.renames]


def prompt_text(result: log_tools.CheckResult) -> str:
    """The question for one family: what Repair would do, and how to stop these checks."""
    lines = [T("close_check.found", "The game has closed. The Fun Patcher checked the saves and logs of the family you "
               "just played, {family}, and found some it can put right:", family=family_label(result)), ""]
    for fix in fixes(result):
        lines.append(T("close_check.repair", "- {repair}:", repair=fix.title))
        lines += [f"    {line}" for line in fix.lines]
    lines += ["", T("close_check.repair_now", "Repair them now? Your saves are backed up first, as \"Backup <date> "
                    "(before repair)\", so Restore Saves can undo it."),
              "", T("close_check.not_now_note", "\"Not now\" changes nothing; you will be asked again the next time you "
                    "close the game after playing this family. Check Saves & Logs on the patcher's Tools tab shows "
                    "every line."),
              "", T(HOW_TO_STOP)]
    return "\n".join(lines)


def apply_window_icon(window) -> None:
    """Virtual Families 1's own icon on ``window``'s title bar and taskbar button, as on the patcher's own window
    (vf1_patcher_gui._load_icons): patcher_icon.ico and .png beside this file (a release) or in assets\\ (the
    repository). This program runs on its own, after the game closes, so the patcher's window has not set it."""
    import tkinter as tk
    here = Path(__file__).resolve().parent
    for folder in (here, here / "assets"):
        ico, png = folder / "patcher_icon.ico", folder / "patcher_icon.png"
        if ico.is_file():
            with contextlib.suppress(tk.TclError):
                window.iconbitmap(str(ico))
        if png.is_file():
            with contextlib.suppress(tk.TclError):
                window._vf1_icon = tk.PhotoImage(master=window, file=str(png))  # type: ignore[attr-defined]
                window.iconphoto(False, window._vf1_icon)
        if ico.is_file() or png.is_file():
            return


def build_prompt(root, text: str):
    """The Repair / Not now window over ``root``: (window, answer variable, repair button, not-now button). The answer
    is "repair" or "not now"; closing the window is Not now."""
    import tkinter as tk
    from tkinter import ttk

    import scroll_both
    from vf1_scrollbars import open_page_window, window_page
    window = tk.Toplevel(root)
    window.title(T(TITLE))
    apply_window_icon(window)
    window.attributes("-topmost", True)
    answer = tk.StringVar(master=window, value="")
    # The window's page, both scroll bars always shown, and resizable (the owner, 2026-12-12); the text has its own.
    frame = window_page(window, padding=12)
    rows = min(24, max(8, text.count("\n") + 4))
    body, box = scroll_both.scrolled(frame, tk.Text, wrap="word", width=80, height=rows, relief="flat",
                                     background=window.cget("background"))
    body.pack(fill="both", expand=True)
    box.insert("1.0", text)
    box.configure(state="disabled")
    buttons = ttk.Frame(frame)
    buttons.pack(anchor="e", pady=(10, 0))

    def choose(value: str) -> None:
        answer.set(value)
        window.destroy()

    repair = ttk.Button(buttons, text=T("close_check.repair_button", "Repair"), command=lambda: choose("repair"))
    repair.pack(side="left")
    later = ttk.Button(buttons, text=T("close_check.not_now_button", "Not now"), command=lambda: choose("not now"))
    later.pack(side="left", padx=(8, 0))
    window.protocol("WM_DELETE_WINDOW", lambda: choose("not now"))
    window.bind("<Escape>", lambda _e: choose("not now"))
    window._vf1_text = box  # type: ignore[attr-defined]
    open_page_window(window, frame)
    return window, answer, repair, later


def ask(text: str) -> bool:
    """Show the question and wait for the answer: True for Repair."""
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    try:
        window, answer, repair, _later = build_prompt(root, text)
        window.lift()
        with contextlib.suppress(tk.TclError):
            window.focus_force()
        repair.focus_set()
        window.wait_window()
        return answer.get() == "repair"
    finally:
        with contextlib.suppress(tk.TclError):
            root.destroy()


def tell(text: str, error: bool = False) -> None:
    """A short message after a repair (its result, or why nothing was repaired)."""
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        (messagebox.showerror if error else messagebox.showinfo)(T(TITLE), text, parent=root)
    finally:
        with contextlib.suppress(tk.TclError):
            root.destroy()


def check_after_close(folder: Path, since: float, ask=ask, tell=tell,
                      processes: save_backup.ProcessController | None = None) -> list[tuple[int, str]]:
    """Check every family played since ``since`` and ask about each one Repair Saves & Logs can put right.
    (slot, what happened) for each family checked: "ok", "unreadable", "not now", "repaired" or "failed"."""
    outcomes = []
    for slot in played_slots(folder, since):
        try:
            result = log_tools.check(folder, slot)
        except (log_tools.LogToolError, OSError):
            outcomes.append((slot, "unreadable"))
            continue
        if not fixes(result):
            outcomes.append((slot, "ok"))
            continue
        if not ask(prompt_text(result)):
            outcomes.append((slot, "not now"))
            continue
        try:
            done = log_tools.repair(folder, slot, [fix.id for fix in fixes(result)], processes=processes)
        except (log_tools.LogToolError, save_backup.BackupError, OSError) as exc:
            tell(T("close_check.not_repaired", "{family}: nothing was repaired.\n\n{error}", family=family_label(result),
                   error=exc), error=True)
            outcomes.append((slot, "failed"))
            continue
        tell(log_tools.describe(done))
        outcomes.append((slot, "repaired"))
    return outcomes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check logs automatically: check the families played when the game "
                                                 "closes (started by the game).")
    parser.add_argument("--pid", type=int, required=True, help="The game's process id: wait for it to end.")
    parser.add_argument("--exe", required=True, help="The game's executable (its save folder is named after it).")
    args = parser.parse_args(argv)
    since = time.time()
    with contextlib.suppress(Exception):         # the window's words in the translation chosen (else English)
        vf1_window_text.load_chosen()
    folders = session_folders(Path(args.exe))
    wait_for_exit(args.pid)
    for folder in folders:
        if lp.long_path(folder).is_dir():
            check_after_close(folder, since)
    return 0


if __name__ == "__main__":
    sys.exit(main())
