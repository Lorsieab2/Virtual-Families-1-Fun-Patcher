#!/usr/bin/env python3
"""The live-check harness: run a COPY of a patched Virtual Families 1 with everything outside the real Documents\\LDW.

The owner (Q65): "VF live tests keep everything outside Documents\\LDW (Documents redirected to a scratch folder).
Update the live-check harness in both games to do this."  (The Virtual Villagers patcher's rule for its harnesses,
2026-10-10, is the same: no test or harness may ever write under the real Documents\\LDW, not even a folder of its
own; its native harnesses redirect Documents in-process, native/shared/harness_redirect_documents.h.)

HOW.  The game asks Windows for Documents (SHGetSpecialFolderPathA(CSIDL_PERSONAL), resolved from the user's shell
folders in the registry, so a per-process USERPROFILE override is not a redirect the harness could prove) and saves in
<Documents>\\LDW\\<the exe's name cut at its first dot>.  The patcher's own Custom Save Folder is the one redirect that covers every writer:
with a choice file beside it, "VF1 Save Folder.dll" (the Virtual Villagers patcher's companion, started by vf1fun.dll
from the loader's WinMain stub, before the game first asks for Documents) makes the picked folder stand in for
Documents in every Documents lookup of the process -- the game's saves and ldwLog.txt and every companion's files and
logs.  So the harness

  1. copies the patched game folder into <scratch>\\Game (the source is only read; the player's install is never
     changed or run),
  2. picks <scratch>\\Documents as that copy's save folder (its "VF1 Save Folder.txt"; patcher/vf1_save_folder.py),
  3. runs the copy with TEMP and TMP at <scratch>\\Temp, and watches it.

REFUSES to run -- nothing is copied or launched -- unless the redirect is proved before the start: the real Documents
is found (asked of Windows at run time, never a fixed path) and the scratch folder neither is nor overlaps it; the
save root is one the companion can use (at most ROOT_LIMIT characters, spelled in the ANSI code page, no LDW folder in
it); the executable carries this patcher's loader (vf1_patcher.executable_patch_state "current": the WinMain stub);
vf1fun.dll starts the companion; the companion is there (or --companion gives the built one); nothing in a reused
scratch folder is a link, a junction or a hard-linked file (the copy, which merges into it, would write through it).
The choice file is read back after it is written.

WATCHED while it runs, and stopped at once: when the companion is not loaded in the game's process within
--proof-seconds; when the companion's log changes in any way, longer, shorter or gone (it writes its log only when
it could not redirect, and then shows a box before the game's WinMain, so the game is stopped before it can save; past
256 KiB it empties the log before it writes, so a shorter log is a failure too); when the real Documents\\LDW, the
real <Documents>\\LDW\\<name> or any file or folder under it changes (each poll compares every name, size and time
there with its state before the run: overwriting a file changes no folder's time).  After the game exits the same
comparison is made once more (names, sizes and times only: nothing in Documents is opened, written or removed).

    python tools/vf1_live_check.py --game <patched game folder> --scratch <scratch folder> --plan
    python tools/vf1_live_check.py --game <patched game folder> --scratch <scratch folder> [--companion <built DLL>]

--plan prints every path the harness would write and the launch, and writes nothing.  The scratch folder must be new,
empty, or one this harness used before (it holds "VF1 Live Check.json", the plan and the result of the last run).
Exit codes: 0 passed (or the plan), 2 refused, 3 stopped (the redirect was not in effect).
"""
from __future__ import annotations

import argparse
import ctypes
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
import vf1_patcher  # noqa: E402
import vf1_long_paths as lp  # noqa: E402
import vf1_save_folder as sf  # noqa: E402

MARKER = "VF1 Live Check.json"
GAME = "Game"
DOCUMENTS = "Documents"
TEMP = "Temp"
PROOF_SECONDS = 30.0
POLL_SECONDS = 0.25
PASSED, REFUSED, STOPPED = 0, 2, 3
LOADER_EXPORT = b"VvfpStartup"
LOADER_CHOICE = sf.CHOICE_FILE.encode("utf-16-le")      # vf1fun.dll's L"VF1 Save Folder.txt"


class LiveCheckRefused(RuntimeError):
    """The redirect cannot be proved: the harness does not run."""


@dataclass
class Plan:
    source: Path                    # the patched game folder: only read
    scratch: Path
    game_dir: Path                  # <scratch>\Game: the copy that runs
    exe: Path
    documents_root: Path            # <scratch>\Documents: stands in for Documents in the game's process
    save_folder: Path               # <scratch>\Documents\LDW\<name>: the game makes it
    temp_dir: Path
    choice_file: Path
    companion: Path
    companion_source: Path | None   # --companion: the built DLL copied into the copy
    marker: Path
    real_documents: Path            # never written
    real_save_folder: Path          # never written
    command: list[str]
    cwd: Path
    env: dict[str, str]
    writes: list[Path] = field(default_factory=list)


@dataclass
class Result:
    ok: bool
    lines: list[str]


def _key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path))).rstrip("\\/")


def is_inside(path: Path, folder: Path) -> bool:
    """`path` is `folder` or inside it (by name, case-insensitively on Windows)."""
    a, b = _key(path), _key(folder)
    return a == b or a.startswith(b + os.sep)


def _real(path: Path) -> Path:
    try:
        return Path(os.path.realpath(path))
    except OSError:
        return Path(os.path.abspath(path))


def overlaps(a: Path, b: Path) -> bool:
    """One is the other or inside it, by name or after links and junctions are followed."""
    return any(is_inside(x, y) or is_inside(y, x) for x, y in ((a, b), (_real(a), _real(b))))


def _find_exe(source: Path, exe_name: str | None) -> Path:
    if exe_name:
        exe = source / exe_name
        if not exe.is_file():
            raise LiveCheckRefused(f"No {exe_name} in {source}.")
        return exe
    found = sorted(p for p in source.glob("*.exe") if p.is_file())
    if len(found) != 1:
        raise LiveCheckRefused(f"{source} holds {len(found)} executables; name the game's with --exe.")
    return found[0]


def check_loader(source: Path, exe: Path) -> None:
    """The copy starts the companion before the game first asks for Documents, or LiveCheckRefused."""
    state = vf1_patcher.executable_patch_state(exe.read_bytes())
    if state != "current":
        raise LiveCheckRefused(f"{exe.name} is not patched by this patcher's loader ({state}): nothing would start "
                               f"the save folder companion. Patch the copy again.")
    fun = source / vf1_patcher.DLL_REL
    data = fun.read_bytes() if fun.is_file() else b""
    if LOADER_EXPORT not in data or LOADER_CHOICE not in data:
        raise LiveCheckRefused(f"{fun} does not start the save folder companion (an older build?). Patch the copy "
                               f"again.")


def check_companion(path: Path) -> None:
    data = path.read_bytes() if path.is_file() else b""
    if not data.startswith(b"MZ") or LOADER_EXPORT not in data:
        raise LiveCheckRefused(f"{path} is not the save folder companion (it must export VvfpStartup). Build it "
                               f"with native\\build_save_folder.bat and pass it with --companion.")


def _check_scratch(scratch: Path) -> None:
    if not scratch.is_absolute():
        raise LiveCheckRefused(f"Give the scratch folder as a whole path: {scratch}")
    if scratch.exists():
        if not scratch.is_dir():
            raise LiveCheckRefused(f"{scratch} is not a folder.")
        names = {p.name for p in scratch.iterdir()}
        if names and MARKER not in names:
            raise LiveCheckRefused(f"{scratch} holds files this harness did not make: pick a new or empty folder.")


def _check_no_links(scratch: Path) -> None:
    """Nothing in a reused scratch folder leads out of it, or LiveCheckRefused.  The copy merges into the folder of
    the earlier run (copytree follows a link or junction already there and writes into an existing file), and the game
    writes there too: a link or junction (vf1_long_paths.is_link) would carry those writes to the place it names, the
    real Documents among them, and a hard-linked file would carry them into its other name.  Only read."""
    for top, dirs, files in os.walk(scratch, followlinks=False):
        for name in dirs + files:
            path = Path(top, name)
            if lp.is_link(path):
                raise LiveCheckRefused(f"{path} is a link (a junction or a symbolic link) to another place: the copy "
                                       f"would write through it. Pick a new or empty scratch folder.")
            if name in files:
                try:
                    names = os.lstat(path).st_nlink
                except OSError:
                    names = 1
                if names > 1:
                    raise LiveCheckRefused(f"{path} is a hard link: the copy would write into its other names too. "
                                           f"Pick a new or empty scratch folder.")


def _check_save_root(root: Path) -> Path:
    try:
        root = sf.normalize_root(root)
    except sf.SaveRootError as exc:
        raise LiveCheckRefused(f"The companion could not use {root} as the save folder: {exc}") from exc
    if any(part.casefold() == sf.LDW.casefold() for part in root.parts[1:]):
        raise LiveCheckRefused(f"The save folder {root} has an LDW folder in its path: pick another scratch folder.")
    if not sf._ansi_spellable(root):
        raise LiveCheckRefused(f"The game could not spell {root} in the ANSI code page: pick another scratch folder.")
    return root


def make_plan(game: str | os.PathLike[str], scratch: str | os.PathLike[str], documents: Path | None = None,
              companion: str | os.PathLike[str] | None = None, exe_name: str | None = None) -> Plan:
    """Everything the run would do, checked; writes nothing.  `documents`: the real Documents (asked of Windows when
    not given)."""
    source = Path(os.path.abspath(game))
    scratch = Path(os.path.abspath(scratch))
    real_documents = documents if documents is not None else sf.documents_folder()
    if real_documents is None:
        raise LiveCheckRefused("Windows did not say where Documents is, so the harness cannot prove it stays out "
                               "of it.")
    real_documents = Path(os.path.abspath(real_documents))
    if overlaps(scratch, real_documents):
        raise LiveCheckRefused(f"The scratch folder {scratch} is, or overlaps, the real Documents {real_documents}.")
    if not source.is_dir():
        raise LiveCheckRefused(f"No game folder at {source}.")
    if overlaps(scratch, source):
        raise LiveCheckRefused(f"The scratch folder {scratch} is, or overlaps, the game folder {source}.")
    _check_scratch(scratch)
    exe = _find_exe(source, exe_name)
    check_loader(source, exe)
    companion_source = Path(os.path.abspath(companion)) if companion else None
    check_companion(companion_source or sf.patcher_files_folder(exe) / sf.COMPANION)
    documents_root = _check_save_root(scratch / DOCUMENTS)
    game_dir = scratch / GAME
    copy_exe = game_dir / exe.name
    files = sf.patcher_files_folder(copy_exe)
    temp_dir = scratch / TEMP
    plan = Plan(source=source, scratch=scratch, game_dir=game_dir, exe=copy_exe, documents_root=documents_root,
                save_folder=documents_root / sf.LDW / sf.exe_stem(copy_exe), temp_dir=temp_dir,
                choice_file=files / sf.CHOICE_FILE, companion=files / sf.COMPANION,
                companion_source=companion_source, marker=scratch / MARKER, real_documents=real_documents,
                real_save_folder=real_documents / sf.LDW / sf.exe_stem(copy_exe), command=[str(copy_exe)],
                cwd=game_dir, env={"TEMP": str(temp_dir), "TMP": str(temp_dir)})
    plan.writes = [plan.marker, plan.game_dir, plan.choice_file, *([plan.companion] if companion_source else []),
                   plan.documents_root, plan.temp_dir]
    for path in plan.writes:
        if not is_inside(path, scratch) or overlaps(path, real_documents):
            raise LiveCheckRefused(f"{path} is outside the scratch folder.")
    return plan


def plan_lines(plan: Plan) -> list[str]:
    return [
        "Live check plan (Virtual Families 1)",
        f"  Game folder (only read):      {plan.source}",
        f"  Real Documents (never written): {plan.real_documents}",
        "Writes, every one under the scratch folder:",
        f"  {plan.marker}  (this plan and the result)",
        f"  {plan.game_dir}  (a copy of the game folder; the game writes its own files here)",
        f"  {plan.choice_file}  (folder={plan.documents_root})",
        *([f"  {plan.companion}  (copied from {plan.companion_source})"] if plan.companion_source else []),
        f"  {plan.documents_root}  (stands in for Documents: the saves in {plan.save_folder},",
        "      ldwLog.txt and every companion's files and logs)",
        f"  {plan.temp_dir}  (the game's TEMP and TMP)",
        f"  {plan.companion.with_name(sf.LOG_FILE)}  (the companion's log, only if it cannot redirect)",
        "Launch:",
        f"  {' '.join(plan.command)}",
        f"  in {plan.cwd}, TEMP={plan.env['TEMP']}, TMP={plan.env['TMP']}",
        f"Stopped at once if {sf.COMPANION} is not loaded within the proof time, if its log changes, or if",
        f"  {plan.real_documents / sf.LDW} or {plan.real_save_folder} or any file under it changes.",
    ]


def _write_marker(plan: Plan, result: Result | None = None) -> None:
    data = {
        "written": datetime.datetime.now().isoformat(timespec="seconds"),
        "plan": plan_lines(plan),
        "result": None if result is None else {"ok": result.ok, "lines": result.lines},
    }
    _guard(plan, plan.marker)
    plan.marker.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _guard(plan: Plan, path: Path) -> None:
    if not is_inside(path, plan.scratch) or overlaps(path, plan.real_documents):
        raise LiveCheckRefused(f"Refusing to write {path}: it is outside the scratch folder.")


def prepare(plan: Plan) -> None:
    """Copy the game into the scratch folder and point the copy at <scratch>\\Documents.  Writes only under the
    scratch folder; LiveCheckRefused when the choice does not read back."""
    plan.scratch.mkdir(parents=True, exist_ok=True)
    _check_scratch(plan.scratch)
    _check_no_links(plan.scratch)
    _write_marker(plan)
    _guard(plan, plan.game_dir)
    shutil.copytree(plan.source, plan.game_dir, dirs_exist_ok=True)
    if plan.companion_source is not None:
        _guard(plan, plan.companion)
        plan.companion.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(plan.companion_source, plan.companion)
    check_companion(plan.companion)
    for folder in (plan.documents_root, plan.temp_dir):
        _guard(plan, folder)
        folder.mkdir(parents=True, exist_ok=True)
    try:
        sf.check_root(plan.documents_root, game_folders=[plan.game_dir])
    except sf.SaveRootError as exc:
        raise LiveCheckRefused(f"The companion could not use {plan.documents_root}: {exc}") from exc
    _guard(plan, plan.choice_file)
    sf.write_choice(plan.choice_file.parent, plan.documents_root)
    choice = sf.read_choice(plan.exe)
    if not choice.usable or choice.root is None or _key(choice.root) != _key(plan.documents_root):
        raise LiveCheckRefused(f"{plan.choice_file} does not read back as {plan.documents_root}.")


def _stat(path: Path) -> tuple[bool, int]:
    try:
        return True, os.stat(path).st_mtime_ns
    except OSError:
        return False, 0


def snapshot(folder: Path) -> dict[str, tuple[int, int]] | None:
    """Every file and folder under `folder`: name -> (size, modified time).  Read-only; None when it is not there."""
    if not folder.is_dir():
        return None
    found: dict[str, tuple[int, int]] = {}
    for top, dirs, files in os.walk(folder, followlinks=False):
        for name in dirs + files:
            path = os.path.join(top, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            found[os.path.relpath(path, folder)] = (st.st_size if name in files else -1, st.st_mtime_ns)
    return found


def _log_state(path: Path) -> tuple[int, int] | None:
    """The companion's log: (size, modified time), None when there is none.  Any change is a failure to redirect:
    the companion writes its log only then, and past 256 KiB it empties it first (a shorter log)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_size, st.st_mtime_ns


def _last_line(path: Path) -> str:
    try:
        lines = [x for x in path.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


class _ModuleEntry(ctypes.Structure):
    _fields_ = [("dwSize", ctypes.c_uint32), ("th32ModuleID", ctypes.c_uint32), ("th32ProcessID", ctypes.c_uint32),
                ("GlblcntUsage", ctypes.c_uint32), ("ProccntUsage", ctypes.c_uint32),
                ("modBaseAddr", ctypes.c_void_p), ("modBaseSize", ctypes.c_uint32), ("hModule", ctypes.c_void_p),
                ("szModule", ctypes.c_wchar * 256), ("szExePath", ctypes.c_wchar * 260)]


def loaded_modules(pid: int) -> list[str]:
    """The paths of the modules loaded in process `pid` (32-bit ones too); [] when they cannot be read yet."""
    if sys.platform != "win32":
        return []
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    kernel32.Module32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_ModuleEntry)]
    kernel32.Module32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_ModuleEntry)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    snap = kernel32.CreateToolhelp32Snapshot(0x8 | 0x10, pid)      # TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32
    if not snap or snap == ctypes.c_void_p(-1).value:
        return []
    found: list[str] = []
    try:
        entry = _ModuleEntry()
        entry.dwSize = ctypes.sizeof(_ModuleEntry)
        ok = kernel32.Module32FirstW(snap, ctypes.byref(entry))
        while ok:
            found.append(entry.szExePath)
            ok = kernel32.Module32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return found


def run(plan: Plan, popen=subprocess.Popen, modules=loaded_modules, clock=time.monotonic, sleep=time.sleep,
        proof_seconds: float = PROOF_SECONDS, poll_seconds: float = POLL_SECONDS) -> Result:
    """Launch the prepared copy and watch it until it exits; stop it at once when the redirect is not in effect."""
    choice = sf.read_choice(plan.exe)
    if not plan.companion.is_file() or choice.root is None or _key(choice.root) != _key(plan.documents_root):
        raise LiveCheckRefused("The copy is not prepared (no companion, or its save folder is not the scratch "
                               "Documents): run prepare first.")
    log = plan.companion.with_name(sf.LOG_FILE)
    log_before = _log_state(log)
    ldw_before = _stat(plan.real_documents / sf.LDW)
    folder_before = _stat(plan.real_save_folder)
    files_before = snapshot(plan.real_save_folder)
    env = dict(os.environ)
    env.update(plan.env)
    lines: list[str] = []
    game = popen(plan.command, cwd=str(plan.cwd), env=env)
    deadline = clock() + proof_seconds
    proven = False

    def stop(why: str) -> Result:
        game.kill()
        try:
            game.wait(timeout=10)
        except (subprocess.TimeoutExpired, OSError):
            pass
        lines.append(f"STOPPED: {why}")
        return Result(False, lines)

    while True:
        if _log_state(log) != log_before:
            return stop(f"the save folder companion logged: {_last_line(log)}")
        if _stat(plan.real_documents / sf.LDW) != ldw_before or _stat(plan.real_save_folder) != folder_before:
            return stop(f"the real {plan.real_documents / sf.LDW} changed during the run")
        if snapshot(plan.real_save_folder) != files_before:       # a file overwritten: no folder's time changes
            return stop(f"a file in the real {plan.real_save_folder} changed during the run")
        if not proven:
            if any(_key(Path(m)) == _key(plan.companion) for m in modules(game.pid)):
                proven = True
                lines.append(f"Redirect in effect: {sf.COMPANION} is loaded; Documents is {plan.documents_root}.")
            elif clock() > deadline:
                return stop(f"{sf.COMPANION} was not loaded in the game within {proof_seconds:g} seconds")
        if game.poll() is not None:
            break
        sleep(poll_seconds)
    if not proven:
        lines.append("FAILED: the game exited before the redirect was proved.")
        return Result(False, lines)
    if _log_state(log) != log_before:
        lines.append(f"FAILED: the save folder companion logged: {_last_line(log)}")
        return Result(False, lines)
    if snapshot(plan.real_save_folder) != files_before:
        lines.append(f"FAILED: {plan.real_save_folder} changed during the run.")
        return Result(False, lines)
    lines.append(f"Passed: nothing changed in {plan.real_documents / sf.LDW}; the saves are in {plan.save_folder}.")
    return Result(True, lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a copy of a patched Virtual Families 1 for a live check, with "
                                                 "Documents redirected to a scratch folder.")
    parser.add_argument("--game", required=True, help="the patched game folder (only read)")
    parser.add_argument("--scratch", required=True, help="a new or empty folder, outside Documents")
    parser.add_argument("--exe", help="the game's executable name, when the folder holds more than one")
    parser.add_argument("--companion", help=f"a built {sf.COMPANION} to put in the copy")
    parser.add_argument("--proof-seconds", type=float, default=PROOF_SECONDS)
    parser.add_argument("--plan", action="store_true", help="print every path it would write; write nothing")
    args = parser.parse_args(argv)
    try:
        plan = make_plan(args.game, args.scratch, companion=args.companion, exe_name=args.exe)
        print("\n".join(plan_lines(plan)))
        if args.plan:
            return PASSED
        if sys.platform != "win32":
            raise LiveCheckRefused("The game runs on Windows only.")
        prepare(plan)
        result = run(plan, proof_seconds=args.proof_seconds)
    except LiveCheckRefused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return REFUSED
    _write_marker(plan, result)
    print("\n".join(result.lines))
    return PASSED if result.ok else STOPPED


if __name__ == "__main__":
    sys.exit(main())
