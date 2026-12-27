"""The Save Folder window (Tools tab): where a patched copy of Virtual Families saves.

The owner, 2026-12-11: "Custom Save Folder Location for each of the games or all of them.  The default location =
Documents\\LDW\\(Game Name) but I would like players to have the ability to select their own locations."  The Virtual
Villagers Fun Patcher's src/vv_save_folder_window.py (laptop/custom-save-folder, 5f102974e), with this game's names
("all patchers MUST use the SAME APPROACH!").  Per patched copy, the player picks a folder that stands in for
Documents; the game then saves in <folder>\\LDW\\<game name>.  The choice is "VF1 Save Folder.txt" in the copy's
patcher files folder (patcher/vf1_save_folder.py), read by "VF1 Save Folder.dll" when the game starts: changing it
needs no re-patch.

A switch (to a folder, back to Documents, or to another folder) copies EVERYTHING in the folder in use to the new
one and checks every file (size and SHA-256) before the choice file is written (the owner, 2026-12-11).  Files of
the same name already in the new folder: ONE question per switch ("Ask each time"); either way they are first backed
up to <new root>\\LDW\\Save Folder Backups\\<game> <date time>.  Nothing is ever moved or deleted: the folder in use
stays as it was, as a backup.

"Everything" is every file the game and the patcher keep for the copy under the save root's LDW folder (the owner,
2026-12-12: "how about existing files and backups and everythng? i want that too!"; vf1_save_folder.inventory):
files already there and identical are left as they are, and the choice file records the root used before
(previous=).  Copy Everything Here Now runs the same copy from that root to the one in use, without switching.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import scroll_both
import vf1_save_backup
import vf1_save_folder as sf
from vf1_window_text import T, W

TITLE = W("save_folder.title", "Save Folder")
# The button that copies everything from the copy's earlier save root again, without switching (the owner,
# 2026-12-12).
COPY_NOW = W("save_folder.copy_now", "Copy Everything Here Now")
NEWER_SHOWN = 10        # newer files in Documents named in the question


def known_roots(documents: Path | None) -> list[Path]:
    """Documents and every save root the player picked: where earlier Save Folder Backups of a copy may be."""
    return ([documents] if documents is not None else []) + sf.remembered_roots()


def describe(exe: Path, documents: Path | None) -> str:
    choice = sf.read_choice(exe)
    folder = sf.save_folder_for(exe, documents)
    where = str(folder) if folder is not None else T("save_folder.no_documents",
                                                     "(Windows did not report your Documents folder)")
    if not choice.usable:
        return where + "\n" + T("save_folder.choice_unreadable", "(The copy's choice file cannot be read, so the game "
                                "saves in Documents. Choose a folder or Use Default to write it again.)")
    if choice.root is None:
        return where + "\n" + T("save_folder.the_default", "(the default: Documents)")
    problem = sf.last_problem(exe)
    return where + "\n" + T("save_folder.last_problem", "Last problem: {problem}", problem=problem) if problem \
        else where


def game_running(exe: Path) -> bool:
    """Whether this copy's executable is running (a switch is made only while the game is closed)."""
    try:
        return bool(vf1_save_backup.WindowsProcesses().find(exe.name))
    except (OSError, AttributeError, vf1_save_backup.BackupError):
        return False


def ask_about_clashes(app, plan: sf.SwitchPlan, cancel: str | None = None) -> str | None:
    """The one question of a switch (or of Copy Everything Here Now) whose target already holds different files of
    the same name (the owner's "Ask each time"): KEEP_COPIED, KEEP_EXISTING, or None to do nothing.  `cancel`: the
    Cancel line (translated), else the switch's."""
    answer = messagebox.askyesnocancel(
        T(TITLE),
        T("save_folder.clashes", "The new folder already holds {count} {count: one=file | other=files} with the same "
          "names as this copy's files:", count=len(plan.clashes)) + "\n\n"
        + "\n".join(sf.clash_lines(plan)) + "\n\n"
        + T("save_folder.clashes_backed_up", "Either way, the files already there are first backed up to:") + "\n"
        + str(plan.backup) + "\n\n"
        + T("save_folder.clashes_yes", "Yes: use the saves being copied from the folder in use (they replace those "
            "files).") + "\n"
        + T("save_folder.clashes_no", "No: keep the ones already in the new folder (the game will use those).") + "\n"
        + (cancel if cancel is not None else T("save_folder.clashes_cancel", "Cancel: switch nothing.")),
        icon="warning", default="cancel", parent=app)
    if answer is None:
        return None
    return sf.KEEP_COPIED if answer else sf.KEEP_EXISTING


def change(app, exe: Path, root: str | None, remember: Callable[[Path], None]) -> bool:
    """Switch the copy's save root (None: the default).  Everything in the folder in use is copied to the new one
    and verified first (the owner, 2026-12-11); only then is the choice file written.  True when it was."""
    documents = sf.documents_folder()
    old_folder = sf.save_folder_for(exe, documents)
    old_choice = sf.read_choice(exe)
    files = sf.patcher_files_folder(exe)
    if not sf.ships_companion(exe):
        messagebox.showerror(T(TITLE), T("save_folder.older_patcher", "This copy was patched by an older patcher. "
                                         "Patch it again with this version first, then choose its save folder."),
                             parent=app)
        return False
    if game_running(exe) or (old_folder is not None and vf1_save_backup.running_game_count(old_folder) > 0):
        messagebox.showerror(T(TITLE), T("save_folder.close_game", "Close the game first: the save folder can only "
                                         "be switched while it is closed."), parent=app)
        return False
    new_root: Path | None = None
    if root is not None:
        try:
            new_root, warnings = sf.check_root(root, game_folders=[exe.parent])
        except sf.SaveRootError as exc:
            messagebox.showerror(T(TITLE), str(exc), parent=app)
            return False
        if warnings and not messagebox.askokcancel(T(TITLE), "\n\n".join(warnings), parent=app):
            return False
    new_base = new_root if new_root is not None else documents
    if new_base is None:
        messagebox.showerror(T(TITLE), T("save_folder.documents_unknown",
                                         "Windows did not report where your Documents folder is."), parent=app)
        return False
    new_folder = new_base / sf.LDW / sf.exe_stem(exe)
    if old_folder is None or os.path.normcase(str(new_folder)) == os.path.normcase(str(old_folder)):
        sf.write_choice(files, new_root, old_choice.previous, sf.notice_for(exe.parent))
        sf.switch_log(exe, [f"Save root set to {new_root or 'Documents'} (nothing to copy)."])
        if new_root is not None:
            remember(new_root)
        return True
    try:
        # Saves the game made in Documents while the folder in use could not be used are never left behind.
        documents_copy = documents / sf.LDW / sf.exe_stem(exe) if documents is not None else None
        newer = (sf.newer_fallback_saves(old_folder, documents_copy) if documents_copy is not None
                 and os.path.normcase(str(new_folder)) != os.path.normcase(str(documents_copy)) else None)
        if newer is not None and newer.mixed:
            names = [str(relative) for relative in newer.files[:NEWER_SHOWN]]
            if len(newer.files) > NEWER_SHOWN:
                names.append(f"... (+{len(newer.files) - NEWER_SHOWN})")
            go = messagebox.askyesno(
                    T(TITLE), T("save_folder.both_newer", "While {root} could not be used, the game saved this copy in Documents "
                      "instead. {count} {count: one=file | other=files} in {documents} {count: one=is | other=are} newer "
                      "than in {folder}, but other files are newer in {folder}, so neither folder has the newest of "
                      "everything:", root=old_folder.parent.parent, count=len(newer.files), documents=documents_copy,
                      folder=old_folder) + "\n\n" + "\n".join(names) + "\n\n"
                    + T("save_folder.both_newer_ask", "Switch anyway? Only the files in {folder} are copied. The newer "
                        "ones above stay in Documents, untouched. To keep one of them, answer No and copy it into "
                        "{folder} yourself first.", folder=old_folder),
                    icon="warning", default="no", parent=app)
            sf.switch_log(exe, [f"Switch to {new_folder} {'goes on' if go else 'cancelled'}: these files in "
                                f"{documents_copy} are newer than in {old_folder} and stay there: "
                                + "; ".join(map(str, newer.files))])
            if not go:
                return False
        elif newer is not None:
            sf.switch_log(exe, [f"Switch to {new_folder} refused: {documents_copy} holds files newer than "
                                f"{old_folder} (newest {newer.newest}), saved while the chosen folder could not be used."])
            messagebox.showerror(
                T(TITLE), T("save_folder.fallback_newer", "While {root} could not be used, the game saved this copy in Documents "
                  "instead. Those saves ({documents}, newest {date}) are newer than the ones in {folder}, so switching "
                  "now would leave them behind.\n\nFirst choose Use Default (Documents) and answer No to keep the newer "
                  "files already in Documents; then choose the new folder.", root=old_folder.parent.parent,
                  documents=documents_copy, date=newer.newest, folder=old_folder), parent=app)
            return False
        plan = sf.plan_switch(old_folder, new_folder, exe=exe, other_roots=known_roots(documents))
    except sf.SwitchError as exc:
        sf.switch_log(exe, [f"Switch to {new_folder} stopped: {exc}"])
        messagebox.showerror(T(TITLE), str(exc), parent=app)
        return False
    keep = sf.KEEP_COPIED
    if plan.clashes:
        keep = ask_about_clashes(app, plan)
        if keep is None:
            sf.switch_log(exe, [f"Switch to {new_folder} cancelled: {len(plan.clashes)} file(s) already there."])
            return False
    try:
        result = sf.apply_switch(plan, keep, log=lambda lines: sf.switch_log(exe, lines))
    except (sf.SwitchError, OSError) as exc:
        messagebox.showerror(T(TITLE), str(exc), parent=app)
        return False
    # Written last, only after every copy verified, with the root used before (for Copy Everything Here Now).
    previous = str(old_choice.root) if old_choice.usable and old_choice.root is not None else ""
    sf.write_choice(files, new_root, previous, sf.notice_for(exe.parent))
    sf.switch_log(exe, [f"Save root set to {new_root or 'Documents'}; the game now saves in {new_folder}."])
    if new_root is not None:
        remember(new_root)
    messagebox.showinfo(T(TITLE), "\n\n".join(result_lines(result, old_folder, new_folder)), parent=app)
    return True


def result_lines(result: sf.SwitchResult, old_folder: Path, new_folder: Path) -> list[str]:
    """What the player is told after a switch, in plain words."""
    lines = [T("save_folder.now_saves_in", "The game now saves in {folder}.", folder=new_folder),
             T("save_folder.copied_everything", "Copied and checked {count} {count: one=file | other=files} from "
               "{folder}: the saves and their backups, the patcher's files for this copy, and the earlier Save "
               "Folder Backups. The originals are still there, untouched.", count=len(result.copied),
               folder=old_folder.parent)]
    if result.same:
        lines.append(T("save_folder.same_there", "{count} {count: one=file | other=files} "
                       "{count: one=was | other=were} already there, identical.", count=len(result.same)))
    if result.kept:
        lines.append(T("save_folder.kept", "Kept {count} {count: one=file | other=files} that "
                       "{count: one=was | other=were} already in the new folder: the game will use those, not the "
                       "ones from the folder it used before.",
                       count=len(result.kept)))
    if result.backup is not None:
        lines.append(T("save_folder.older_copies", "The older copies of the files that were already there are in "
                       "{backup}.", backup=result.backup))
    return lines


def copy_now(app, exe: Path) -> bool:
    """Copy Everything Here Now: the same copy as a switch, from the copy's earlier save root to the one in use,
    without switching (for files made in the old folder later).  The same rules: the game closed, ONE question for
    files already here that differ, those backed up first, every copy verified, nothing moved or deleted, all
    logged.  The choice file is not touched.  True when something was copied."""
    documents = sf.documents_folder()
    choice = sf.read_choice(exe)
    if not choice.usable:
        messagebox.showerror(T(TITLE), T("save_folder.copy_now_unreadable", "This copy's save folder setting cannot "
                                         "be read. Choose its folder again first."), parent=app)
        return False
    previous = choice.previous
    if previous is None and choice.root is not None:
        previous = ""                       # chosen before the patcher recorded it: the copy used Documents
    current_base = choice.root if choice.root is not None else documents
    previous_base = (Path(previous) if previous else documents) if previous is not None else None
    if current_base is None or previous_base is None or \
            os.path.normcase(str(previous_base)) == os.path.normcase(str(current_base)):
        messagebox.showinfo(T(TITLE), T("save_folder.copy_now_no_earlier", "No earlier save folder is known for this "
                                        "copy, so there is nothing to copy here."), parent=app)
        return False
    source = previous_base / sf.LDW / sf.exe_stem(exe)
    destination = current_base / sf.LDW / sf.exe_stem(exe)
    if game_running(exe) or vf1_save_backup.running_game_count(destination) > 0:
        messagebox.showerror(T(TITLE), T("save_folder.copy_now_close_game", "Close the game first: files can only "
                                         "be copied while it is closed."), parent=app)
        return False
    try:
        plan = sf.plan_switch(source, destination, exe=exe, other_roots=known_roots(documents))
    except sf.SwitchError as exc:
        sf.switch_log(exe, [f"Copy Everything Here Now stopped: {exc}"])
        messagebox.showerror(T(TITLE), str(exc), parent=app)
        return False
    plan.switching = False
    if not plan.files:
        sf.switch_log(exe, [f"Copy Everything Here Now from {previous_base}: nothing new "
                            f"({len(plan.same)} file(s) already here, identical)."])
        messagebox.showinfo(T(TITLE), T("save_folder.copy_now_nothing_new", "Everything from {folder} is already "
                                        "here.", folder=source.parent), parent=app)
        return False
    keep = sf.KEEP_COPIED
    if plan.clashes:
        keep = ask_about_clashes(app, plan, T("save_folder.copy_now_cancel", "Cancel: copy nothing."))
        if keep is None:
            sf.switch_log(exe, [f"Copy Everything Here Now from {previous_base} cancelled: "
                                f"{len(plan.clashes)} file(s) already here."])
            return False
    try:
        result = sf.apply_switch(plan, keep, log=lambda lines: sf.switch_log(
            exe, [f"Copy Everything Here Now: {line}" for line in lines]))
    except (sf.SwitchError, OSError) as exc:
        messagebox.showerror(T(TITLE), str(exc), parent=app)     # says the copy is not complete (plan.switching)
        return False
    lines = [T("save_folder.copy_now_copied", "Copied and checked {count} {count: one=file | other=files} from "
               "{source} into {destination}. The originals are still there, untouched.", count=len(result.copied),
               source=source.parent, destination=destination.parent)]
    if result.same:
        lines.append(T("save_folder.same_here", "{count} {count: one=file | other=files} "
                       "{count: one=was | other=were} already here, identical.", count=len(result.same)))
    if result.kept:
        lines.append(T("save_folder.kept_here", "Kept {count} {count: one=file | other=files} that "
                       "{count: one=was | other=were} already here.", count=len(result.kept)))
    if result.backup is not None:
        lines.append(T("save_folder.older_copies_here", "The older copies of the files that were already here are "
                       "in {backup}.", backup=result.backup))
    messagebox.showinfo(T(TITLE), "\n\n".join(lines), parent=app)
    return True


def open_save_folder(app, exe: Path | None = None, remember: Callable[[Path], None] | None = None) -> tk.Toplevel:
    """The window, for the patched copy `exe` (None: the player browses to one)."""
    remember = remember or (lambda root: None)
    dialog = tk.Toplevel(app)
    dialog.title(T(TITLE))
    dialog.transient(app)
    frame = scroll_both.scroll_window(dialog, padding=16)   # both bars, resizable (the owner, 2026-12-12)
    ttk.Label(
        frame,
        text=T("save_folder.intro", "Where this patched copy of the game saves. The folder you choose stands in for "
               "Documents: the game makes LDW\\<game name> inside it, as it does in Documents. Each patched copy has "
               "its own choice; nothing chosen means Documents, as the unpatched game. Switching copies everything "
               "this copy keeps -- its saves and their backups, the patcher's files for it, earlier Save Folder "
               "Backups -- to the new folder, checking every file; the originals stay where they are. Copy "
               "Everything Here Now copies again from the earlier folder, for files made there since. If the "
               "folder cannot be used when the game starts (a drive that is not plugged in), the game saves in "
               "Documents for that session and says so once.") + "\n\n"
             + T("save_folder.onedrive", "A OneDrive folder works too, but cloud syncing can lock a save file for a "
                 "moment while it uploads."),
        wraplength=560, justify="left",
    ).pack(anchor="w")
    exe_var = tk.StringVar(master=dialog, value=str(exe) if exe else "")
    row = ttk.Frame(frame)
    row.pack(fill="x", pady=(12, 0))
    ttk.Label(row, text=T("save_folder.patched_game", "Patched game:")).pack(side="left")
    ttk.Entry(row, textvariable=exe_var, width=60).pack(side="left", padx=(6, 0), fill="x", expand=True)
    where = ttk.Label(frame, text="", wraplength=560, justify="left")

    def current() -> Path | None:
        text = exe_var.get().strip()
        path = Path(text) if text else None
        return path if path is not None and path.is_file() and path.suffix.lower() == ".exe" else None

    def refresh(*_args) -> None:
        path = current()
        where.configure(text=T("save_folder.saves_are_in", "Saves are in: {where}",
                               where=describe(path, sf.documents_folder()) if path
                               else T("save_folder.choose_exe", "(choose a patched game's .exe)")))

    def browse() -> None:
        chosen = filedialog.askopenfilename(parent=dialog, title=T("save_folder.browse_title", "The patched game"),
                                            filetypes=((T("save_folder.games", "Games"), "*.exe"),))
        if chosen:
            exe_var.set(chosen)

    def pick() -> None:
        path = current()
        if path is None:
            return
        chosen = filedialog.askdirectory(parent=dialog, title=T("save_folder.pick_title", "The folder that stands in "
                                                                 "for Documents"), mustexist=False)
        if chosen and change(dialog, path, chosen, remember):
            refresh()

    def default() -> None:
        path = current()
        if path is not None and change(dialog, path, None, remember):
            refresh()

    def copy_here() -> None:
        path = current()
        if path is not None and copy_now(dialog, path):
            refresh()

    def open_folder() -> None:
        path = current()
        folder = sf.save_folder_for(path) if path else None
        if folder is None:
            return
        if not folder.is_dir():
            messagebox.showinfo(T(TITLE), T("save_folder.not_yet", "{folder} does not exist yet: the game makes it "
                                            "the first time it saves.", folder=folder), parent=dialog)
            return
        os.startfile(folder)  # noqa: S606 -- the player's own folder, in Explorer

    ttk.Button(row, text=T("save_folder.browse", "Browse..."), command=browse).pack(side="left", padx=(6, 0))
    where.pack(anchor="w", pady=(12, 0))
    buttons = ttk.Frame(frame)
    buttons.pack(anchor="w", pady=(12, 0))
    ttk.Button(buttons, text=T("save_folder.change", "Change..."), command=pick).pack(side="left")
    ttk.Button(buttons, text=T("save_folder.use_default", "Use Default (Documents)"),
               command=default).pack(side="left", padx=(8, 0))
    ttk.Button(buttons, text=T(COPY_NOW), command=copy_here).pack(side="left", padx=(8, 0))
    ttk.Button(buttons, text=T("save_folder.open", "Open Save Folder"),
               command=open_folder).pack(side="left", padx=(8, 0))
    ttk.Button(buttons, text=T("save_folder.close", "Close"), command=dialog.destroy).pack(side="left", padx=(8, 0))
    exe_var.trace_add("write", refresh)
    refresh()
    dialog._vf1_exe_var = exe_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
    return dialog
