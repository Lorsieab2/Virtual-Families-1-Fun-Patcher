#!/usr/bin/env python3
"""Virtual Families 1 Fun Patcher: build or reconfigure a modded copy of the game.

Ported from the Virtual Families 2 Restoration/Addition Patcher
(offline_vf2_patcher.py): the same apply / settings / restore commands, the
same backups, logs and settings handling, for VF1's one-executable-plus-DLL
design.

The patched game is written to a SEPARATE folder; the vanilla game folder is
only read. The executable gets one loader and two new sections:

* .vf1fun (read + execute): a stub entered at game start-up (theGame's Init
  vtable slot) and at the end of the store screen's constructor. It loads
  "<game folder>\\Virtual Families 1 Patcher Files\\vf1fun.dll" by full path
  (GetModuleFileNameW + LoadLibraryW, resolved through GetProcAddress) and
  calls into it. A missing DLL or export means the stock game.
* .vf1fud (read + write): the stub's state and path buffer. No page is both
  writable and executable.

Everything else lives in vf1fun.dll. Which patches are on is decided by
"Virtual Families 1 Patcher Files\\settings.ini", section [Patches], Key=1/0,
which the DLL reads. The settings, their descriptions, defaults and
dependencies come from manifest.json. Enable/Disable Patches on an existing
modded folder rewrites settings.ini (and adds or removes a setting's own
files); it never needs to re-patch the executable.

usage:
  vf1_patcher.py apply --game-dir VANILLA [--output-dir NEW] [--enable ID] [--disable ID] [--dry-run]
  vf1_patcher.py apply --output-dir EXISTING_MODDED_FOLDER [--enable ID] [--disable ID]
  vf1_patcher.py apply --exe "<your game folder>/Virtual Families.exe"
  vf1_patcher.py settings [--manifest manifest.json] [--json OUT]
  vf1_patcher.py restore --backup-dir BACKUP
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as _dt
import hashlib
import importlib
import json
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf1_sliders  # noqa: E402
import vf1_custom_events  # noqa: E402
import vf1_custom_stuff  # noqa: E402
import vf1_more_events  # noqa: E402
import vf1_picture_kit as picture_kit  # noqa: E402
from vf1_picture_kit import styles as picture_styles  # noqa: E402


VANILLA_EXE = "Virtual Families.exe"
VANILLA_SHA256 = "5db828c3f53c68696c18719aec0eb114be3fd4458ae2cbf185d8d4ef7eca4487"
PATCHER_FOLDER = "Virtual Families 1 Patcher Files"
DLL_NAME = "vf1fun.dll"
SETTINGS_INI = "settings.ini"
SETTINGS_SECTION = "Patches"
DLL_REL = f"{PATCHER_FOLDER}/{DLL_NAME}"
# Custom Save Folder (vf1_save_folder): the Virtual Villagers patcher's companion, shipped with every patch; vf1fun.dll
# starts it first, only when the player picked a folder for this copy (its choice file beside it). The choice is the
# player's: a rebuild keeps it.
SAVE_FOLDER_DLL = "VF1 Save Folder.dll"
SAVE_FOLDER_DLL_REL = f"{PATCHER_FOLDER}/{SAVE_FOLDER_DLL}"
SAVE_FOLDER_CHOICE_REL = f"{PATCHER_FOLDER}/VF1 Save Folder.txt"
# Its logs beside it: the patcher's log of every switch of folders and the companion's own log (vf1_save_folder
# SWITCH_LOG, LOG_FILE). Everything is logged (the owner), so a rebuild keeps them as it keeps the choice.
SAVE_FOLDER_SWITCH_LOG_REL = f"{PATCHER_FOLDER}/VF1 Save Folder Switch Log.txt"
SAVE_FOLDER_LOG_REL = f"{PATCHER_FOLDER}/VF1 Save Folder Log.txt"
REPLACEABLE_FOLDERS = ("Images",)  # game folders whose files a setting may replace
ORIGINALS_FOLDER = f"{PATCHER_FOLDER}/Original Files"  # the replaced game files' originals, while their setting is on


def original_store_rel(target: str) -> str:
    return f"{ORIGINALS_FOLDER}/{target}"
SETTINGS_REL = f"{PATCHER_FOLDER}/{SETTINGS_INI}"
BACKUP_MANIFEST = "vf1_patch_backup_manifest.json"
DEFAULT_BACKUP_ROOT = ".vf1_patch_backups"
DEFAULT_MANIFEST = Path(__file__).resolve().with_name("manifest.json")
# The download's own folder (tools/package_release.py): beside the two .bat files and the three texts, it holds
# this script, the other patcher files, manifest.json, stub.json, payload\ and tree_pictures\.  Never the game's.
BUNDLE_FOLDER = "Virtual Families 1 Fun Patcher Files"
DEFAULT_OUTPUT_FOLDER = "Virtual Families - Modded"
DEFAULT_MODDED_EXE = "Virtual Families - Modded.exe"
VANILLA_SAVE_FOLDER = "Virtual Families"
# What the game needs to run; the patched copy is built from these.
REQUIRED_INSTALL_ENTRIES = (
    VANILLA_EXE, "Assets", "Images", "Sounds", "fmod.dll", "SDL2.dll", "SDL2_image.dll",
)
INVALID_INSTALL_MESSAGE = (
    "No valid Virtual Families installation detected! Are you sure you downloaded it from the official website?\n\n"
    "Links:\n"
    "http://www.ldw.com/\n"
    "http://www.virtualfamilies.com/index.php"
)

# theStoreScene constructor tail: `mov ecx, esi; call 0x448BE0` (8B CE E8 rel32).
HOOK_SITE = 0x4497E6
HOOK_ORIGINAL_TARGET = 0x448BE0
HOOK_EXPECTED = bytes.fromhex("e8 f5 f3 ff ff")
# The C runtime's call to WinMain in __tmainCRTStartup (`push 0x400000; call 0x425240`): the stub's winmain_entry
# runs first, as the Virtual Villagers patcher's startup stub does (Custom Save Folder: its companion must be in place
# before the game asks for Documents the first time), then enters WinMain.
WINMAIN_SITE = 0x49BC64
WINMAIN = 0x425240
WINMAIN_EXPECTED = bytes.fromhex("e8 d7 95 f8 ff")
# KERNEL32 imports already present in the vanilla import table.
IAT_GET_MODULE_HANDLE_A = 0x4B21D4
IAT_GET_PROC_ADDRESS = 0x4B21D8


class PatchError(RuntimeError):
    """Raised for any validation or patching failure."""

    def __init__(self, *args: Any):
        super().__init__(*(shown_path(a) if isinstance(a, str) else a for a in args))


# ------------------------------------------------------------------ long paths
#
# The patcher's own file operations (reading the bundle, the modded folder, its backups and temp files, the logs)
# go through long_path, the \\?\ form Windows never holds to MAX_PATH: an unzip folder deep under OneDrive\Desktop
# or a backup's "files\..." copy can pass 260 characters.  Everything the player reads (messages, logs, the
# window) gets the ordinary form back from shown_path.  The game itself is held to MAX_PATH, so a modded folder
# whose game files would pass MAX_GAME_PATH is refused before anything is written (check_game_path_lengths).

MAX_GAME_PATH = 259   # MAX_PATH (260) less the closing NUL: the longest path the game can open
# long_path and shown_path are the save tools' too: one helper (vf1_long_paths).
from vf1_long_paths import long_path, shown_path  # noqa: E402,F401
import vf1_long_paths as lp  # noqa: E402


def _shown(data: Any) -> Any:
    """``data`` (a log) with every string's paths in their ordinary form."""
    if isinstance(data, str):
        return shown_path(data)
    if isinstance(data, dict):
        return {_shown(k): _shown(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [_shown(v) for v in data]
    return data


def check_game_path_lengths(output_dir: Path, rels: "list[str] | Any") -> None:
    """Refuse, before anything is written, a modded folder where a game file's path would pass MAX_GAME_PATH."""
    root = shown_path(output_dir).rstrip("\\/")
    too_long = sorted({rel for rel in rels if len(root) + 1 + len(rel) > MAX_GAME_PATH},
                      key=lambda rel: (-len(rel), path_key(rel)))
    if too_long:
        longest = len(root) + 1 + len(too_long[0])
        over = longest - MAX_GAME_PATH
        raise PatchError(
            f"The modded output folder's path is too long for the game: {len(too_long)} of its files would have a "
            f"path longer than {MAX_GAME_PATH} characters, which the game cannot open. The longest, "
            f"{too_long[0].replace('/', chr(92))}, would be {longest} characters. Choose a modded output folder "
            f"whose path is at least {over} character{'' if over == 1 else 's'} shorter than {root} "
            f"({len(root)} characters). Nothing was changed.")


def _align(value: int, alignment: int) -> int:
    return (value + alignment - 1) // alignment * alignment


class PE:
    def __init__(self, data: bytes):
        self.data = bytearray(data)
        d = self.data
        self.pe = struct.unpack_from("<I", d, 0x3C)[0]
        self.nsec_off = self.pe + 6
        self.opt = self.pe + 24
        self.optsz = struct.unpack_from("<H", d, self.pe + 20)[0]
        self.base = struct.unpack_from("<I", d, self.opt + 28)[0]
        self.sect_align, self.file_align = struct.unpack_from("<II", d, self.opt + 32)

    @property
    def nsec(self):
        return struct.unpack_from("<H", self.data, self.nsec_off)[0]

    def sections(self):
        out = []
        for i in range(self.nsec):
            o = self.opt + self.optsz + i * 40
            name = bytes(self.data[o:o + 8]).rstrip(b"\0").decode()
            vsize, va, rsize, raw = struct.unpack_from("<IIII", self.data, o + 8)
            out.append((name, va, vsize, raw, rsize))
        return out

    def offset(self, va: int) -> int:
        rva = va - self.base
        for _n, sva, vsize, raw, rsize in self.sections():
            if sva <= rva < sva + max(vsize, rsize):
                return raw + rva - sva
        raise PatchError(f"address {va:#x} is not in the file")

    def next_section_va(self) -> int:
        last = self.sections()[-1]
        return self.base + _align(last[1] + max(last[2], last[4]), self.sect_align)

    def add_section(self, name: str, payload: bytes, characteristics: int) -> int:
        hdr = self.opt + self.optsz + self.nsec * 40
        first_raw = min(s[3] for s in self.sections() if s[3])
        if hdr + 40 > first_raw:
            raise PatchError("no room for another section header")
        if any(self.data[hdr:hdr + 40]):
            raise PatchError("section header slot is not empty")
        va = self.next_section_va()
        raw = _align(len(self.data), self.file_align)
        rsize = _align(len(payload), self.file_align)
        self.data.extend(b"\0" * (raw - len(self.data)))
        self.data.extend(payload + b"\0" * (rsize - len(payload)))
        struct.pack_into("<8sIIIIIIHHI", self.data, hdr, name.encode().ljust(8, b"\0"),
                         len(payload), va - self.base, rsize, raw, 0, 0, 0, 0, characteristics)
        struct.pack_into("<H", self.data, self.nsec_off, self.nsec + 1)
        struct.pack_into("<I", self.data, self.opt + 56, _align(va - self.base + len(payload), self.sect_align))
        return va

    def update_checksum(self):
        off = self.opt + 64
        struct.pack_into("<I", self.data, off, 0)
        total = 0
        d = bytes(self.data) + b"\0" * (len(self.data) % 2)
        for (word,) in struct.iter_unpack("<H", d):
            total += word
            total = (total & 0xFFFF) + (total >> 16)
        total = (total & 0xFFFF) + (total >> 16)
        struct.pack_into("<I", self.data, off, (total + len(self.data)) & 0xFFFFFFFF)

    def allow_4gb(self):
        """Mark the program "large address aware": Windows then gives this 32-bit game 4 GB of addresses instead of
        2 GB, so 4x HD Graphics and Skin Tones have room. It uses no more memory than before by itself."""
        struct.pack_into("<H", self.data, self.pe + 22,
                         struct.unpack_from("<H", self.data, self.pe + 22)[0] | LARGE_ADDRESS_AWARE)
        self.update_checksum()


STUB = Path(__file__).resolve().with_name("stub.json")
# theGame's vtable slot for Init (slot 4); stock value theGame::Init.
INIT_SLOT = 0x4B5E14
INIT_SLOT_EXPECTED = 0x422AE0
# theGame's vtable slot for GameUpdate (slot 7), called once per frame by
# ldwGame::Run (0x402CC0); stock value theGame::GameUpdate.
UPDATE_SLOT = 0x4B5E20
UPDATE_SLOT_EXPECTED = 0x422D90
LARGE_ADDRESS_AWARE = 0x20              # the PE header's Characteristics: IMAGE_FILE_LARGE_ADDRESS_AWARE


def patch_executable(vanilla: bytes) -> bytes:
    """Return the patched executable. The stub (built by tools/build_stub.py
    and stored in stub.json) gets its own read-execute section, its state a
    separate read-write section, and two pointers in the game lead into it."""
    if hashlib.sha256(vanilla).hexdigest() != VANILLA_SHA256:
        raise PatchError("this is not the vanilla Virtual Families 1.01.00 executable")
    stub = json.loads(STUB.read_text(encoding="utf-8"))
    code_va, data_va = int(stub["code_va"], 16), int(stub["data_va"], 16)
    pe = PE(vanilla)
    site = pe.offset(HOOK_SITE)
    if bytes(pe.data[site:site + 5]) != HOOK_EXPECTED:
        raise PatchError("unexpected bytes at the store hook")
    slot = pe.offset(INIT_SLOT)
    if struct.unpack_from("<I", pe.data, slot)[0] != INIT_SLOT_EXPECTED:
        raise PatchError("unexpected theGame::Init vtable slot")
    winmain = pe.offset(WINMAIN_SITE)
    if bytes(pe.data[winmain:winmain + 5]) != WINMAIN_EXPECTED:
        raise PatchError("unexpected bytes at the call to WinMain")
    update = pe.offset(UPDATE_SLOT)
    if struct.unpack_from("<I", pe.data, update)[0] != UPDATE_SLOT_EXPECTED:
        raise PatchError("unexpected theGame::GameUpdate vtable slot")
    if pe.next_section_va() != code_va:
        raise PatchError("the stub was built for a different section address")
    pe.add_section(".vf1fun", bytes.fromhex(stub["code"]), 0x60000020)  # code | execute | read
    if pe.add_section(".vf1fud", bytes(stub["data_size"]), 0xC0000040) != data_va:  # data | read | write
        raise PatchError("data section landed at an unexpected address")
    rel = int(stub["store_entry"], 16) - (HOOK_SITE + 5)
    pe.data[site:site + 5] = bytes([0xE8]) + struct.pack("<i", rel)
    struct.pack_into("<I", pe.data, slot, int(stub["init_entry"], 16))
    struct.pack_into("<I", pe.data, update, int(stub["tick_entry"], 16))
    pe.data[winmain:winmain + 5] = bytes([0xE8]) + struct.pack("<i", int(stub["winmain_entry"], 16) - (WINMAIN_SITE + 5))
    pe.allow_4gb()
    return bytes(pe.data)


def executable_patch_state(data: bytes) -> str:
    """What an executable is, without needing the vanilla one to compare with.

    "vanilla": the stock 1.01.00 executable. "current": patched by THIS
    patcher's loader (same stub bytes, both hooks into it). "other_version":
    carries the .vf1fun section but a different loader, so it needs a rebuild
    from the vanilla folder. "unknown": anything else.
    """
    if hashlib.sha256(data).hexdigest() == VANILLA_SHA256:
        return "vanilla"
    try:
        pe = PE(data)
        sections = {s[0]: s for s in pe.sections()}
        if ".vf1fun" not in sections:
            return "unknown"
        stub = json.loads(STUB.read_text(encoding="utf-8"))
        code = bytes.fromhex(stub["code"])
        _name, va, _vsize, raw, _rsize = sections[".vf1fun"]
        if pe.base + va != int(stub["code_va"], 16) or bytes(pe.data[raw:raw + len(code)]) != code:
            return "other_version"
        site = pe.offset(HOOK_SITE)
        rel = struct.unpack_from("<i", pe.data, site + 1)[0]
        if pe.data[site] != 0xE8 or HOOK_SITE + 5 + rel != int(stub["store_entry"], 16):
            return "other_version"
        if struct.unpack_from("<I", pe.data, pe.offset(INIT_SLOT))[0] != int(stub["init_entry"], 16):
            return "other_version"
        winmain = pe.offset(WINMAIN_SITE)
        rel = struct.unpack_from("<i", pe.data, winmain + 1)[0]
        if pe.data[winmain] != 0xE8 or WINMAIN_SITE + 5 + rel != int(stub["winmain_entry"], 16):
            return "other_version"
    except (struct.error, PatchError, UnicodeDecodeError, IndexError, ValueError):
        return "unknown"
    return "current"


# --------------------------------------------------------------------- helpers

def utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    with long_path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise PatchError("Manifest root must be a JSON object.")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write a log or backup manifest; its paths are written in their ordinary form (shown_path)."""
    path = long_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(_shown(data), handle, indent=2, sort_keys=True)
        handle.write("\n")


def emit_progress(args: argparse.Namespace, message: str) -> None:
    message = shown_path(message)
    callback = getattr(args, "progress_callback", None)
    if callback is not None:
        callback(message)
    else:
        print(message)


def log_process_event(process_log: list[dict[str, Any]], *, phase: str, kind: str, status: str,
                      file_path: str | None = None, note: str = "", error: str | None = None,
                      **extra: Any) -> None:
    row: dict[str, Any] = {"timestamp_utc": utc_now(), "phase": phase, "kind": kind, "status": status}
    if file_path is not None:
        row["file_path"] = file_path
    if note:
        row["note"] = note
    if error:
        row["error"] = error
    row.update(extra)
    process_log.append(row)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_setting_id(value: Any, field: str = "setting id") -> str:
    """Setting ids are settings.ini keys, so they stay plain identifiers."""
    if not isinstance(value, str) or not value.strip():
        raise PatchError(f"{field} must be a non-empty string.")
    setting_id = value.strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", setting_id):
        raise PatchError(f"{field} contains unsupported characters: {value!r}")
    return setting_id


def split_cli_ids(values: list[str] | None, field: str) -> list[str]:
    ids: list[str] = []
    for value in values or []:
        for part in value.split(","):
            part = part.strip()
            if part:
                ids.append(normalize_setting_id(part, field))
    return ids


def normalize_rel_path(value: Any, field: str = "file path") -> str:
    """A relative path in forward-slash form, with no '.', '..' or drive."""
    if not isinstance(value, str) or not value.strip():
        raise PatchError(f"{field} must be a non-empty relative path.")
    raw = value.replace("\\", "/").strip()
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raise PatchError(f"{field} must be relative: {value!r}")
    parts = raw.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise PatchError(f"{field} must not contain '.', '..', or empty segments: {value!r}")
    return "/".join(parts)


def path_key(rel_path: str) -> str:
    """Windows compares file names without case."""
    return rel_path.replace("\\", "/").casefold()


def reject_symlink_components(candidate: Path, root: Path, rel_path: str) -> None:
    current = root
    for part in Path(rel_path).parts:
        current = current / part
        if current.is_symlink():
            raise PatchError(f"Symlink path components are not allowed: {rel_path}")


def resolve_under(root_dir: Path, rel_path: str, what: str = "game directory") -> Path:
    root = root_dir.resolve()
    candidate = root / rel_path
    reject_symlink_components(candidate, root, rel_path)
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise PatchError(f"Path escapes {what}: {rel_path}")
    return resolved


def make_writable(path: Path) -> None:
    """Clear the read-only attribute of a file the patcher is about to replace or delete.

    shutil.copy2 carries the attribute over from the vanilla install, and
    Windows refuses to replace or delete a read-only file. Links (symbolic
    links and junctions: vf1_long_paths.is_link) are left alone so the chmod
    cannot reach outside the tree.
    """
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode) or lp.is_link(path):
        return
    if not info.st_mode & stat.S_IWRITE:
        os.chmod(path, stat.S_IMODE(info.st_mode) | stat.S_IWRITE)


def _retry_after_clearing_read_only(func: Callable[..., Any], path: str, exc: Any) -> None:
    error = exc if isinstance(exc, BaseException) else exc[1]
    if not isinstance(error, PermissionError) or lp.is_link(path):
        raise error
    make_writable(Path(path))
    func(path)


def remove_output_entry(path: Path) -> None:
    """Delete one top-level entry of a modded output folder, including read-only files. A link (a junction or a
    symbolic link), there or anywhere inside, goes as the link: never anything in the place it names."""
    if lp.is_link(path):
        lp.unlink_link(path)
    elif path.is_dir():
        lp.remove_tree(path, onexc=_retry_after_clearing_read_only)
    else:
        make_writable(path)
        path.unlink()


def atomic_write(path: Path, data: bytes) -> None:
    path = long_path(path)
    temp = path.with_name(path.name + ".vf1patch.tmp")
    if temp.is_symlink():
        raise PatchError(f"Temporary patch path must not be a symlink: {temp}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp.write_bytes(data)
    make_writable(path)
    temp.replace(path)


def documents_dir() -> Path:
    """The Documents folder the game saves under (it follows OneDrive redirection)."""
    if sys.platform == "win32":
        buffer = ctypes.create_unicode_buffer(260)
        # CSIDL_PERSONAL = 5
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0 and buffer.value:
            return Path(buffer.value)
    return Path.home() / "Documents"


def save_dir_for_exe(exe_name: str, output_dir: Path | None = None) -> Path:
    """LDW games keep their saves in <Documents>\\LDW\\<executable name up to its first dot>; with a save folder picked
    for the copy in `output_dir` (vf1_save_folder), in <that folder>\\LDW\\<the same name>."""
    import vf1_save_folder
    if output_dir is not None:
        folder = vf1_save_folder.save_folder_for(Path(output_dir) / exe_name, documents_dir())
        if folder is not None:
            return folder
    return documents_dir() / "LDW" / vf1_save_folder.exe_stem(exe_name)


# -------------------------------------------------------------------- manifest

@dataclass(frozen=True)
class SettingFile:
    source: str  # relative to the payload folder
    target: str  # relative to the game folder: inside PATCHER_FOLDER, or (replaces) a game file under REPLACEABLE_FOLDERS
    replaces: bool = False  # True: target is a game file; its original is kept in ORIGINALS_FOLDER while this is on


# Settings in this category are experimental: they default off, and no "all" option turns them on (the
# command line's --enable-all, the GUI's Select All Patches); the player ticks or --enable's each one by name.
EXPERIMENTAL_CATEGORY = "experimental"
EXPERIMENTAL_WARNING = "Experimental: not yet tested in a running game. Back up your saves before using it."

# Select All Patches (and --enable-all) tick what the Virtual Villagers Fun Patcher's Select All ticks (the owner,
# 2026-12-08: "use the same defaults as vv"; its SELECT_ALL_OFF_FUN_PATCH_IDS). These rows are on in Owner's Defaults
# only there (Fraternal Twins/Triplets, Skin Tones, Change Sex and Gender Presentation, Content Notes) or off
# everywhere (Content Filters), so Select All leaves them off.
SELECT_ALL_OFF_SETTING_IDS = frozenset({"FraternalTwins", "SkinTones", "ChangeSexAndGender",
                                        "ContentNotes", "ContentFilters"})
# Of the Difficulty Sliders, Select All ticks the two the Virtual Villagers Fun Patcher's Select All ticks: its
# 0.1-10x Sickness and Hungrier Villagers (0.1-10x Meals). Their numbers stay as they are (1x unless moved).
SELECT_ALL_SLIDER_IDS = frozenset({"SicknessMultiplier", "FoodEatenMultiplier"})


def select_all_selection(settings: dict[str, "PatchSetting"]) -> set[str]:
    """What Select All Patches and --enable-all tick: every setting except the Experimental ones,
    SELECT_ALL_OFF_SETTING_IDS and the Difficulty Sliders other than SELECT_ALL_SLIDER_IDS. Learning Skills Never
    Fails is ticked, as the Virtual Villagers Fun Patcher's Select All ticks it."""
    return {setting_id for setting_id, setting in settings.items()
            if not setting.experimental and setting_id not in SELECT_ALL_OFF_SETTING_IDS
            and ((setting.category or "").lower() != vf1_sliders.CATEGORY or setting_id in SELECT_ALL_SLIDER_IDS)}


@dataclass(frozen=True)
class PatchSetting:
    id: str
    label: str
    description: str
    default: bool
    category: str = "main"
    requires: tuple[str, ...] = ()
    files: tuple[SettingFile, ...] = ()
    excludes: tuple[str, ...] = ()     # settings that cannot be on with this one (always both ways)

    @property
    def experimental(self) -> bool:
        return (self.category or "main").lower() == EXPERIMENTAL_CATEGORY


def manifest_settings(manifest: dict[str, Any]) -> dict[str, PatchSetting]:
    """The manifest's settings, validated. Adding a setting means adding a row."""
    raw_settings = manifest.get("settings", [])
    if not isinstance(raw_settings, list):
        raise PatchError("Manifest 'settings' must be an array.")
    settings: dict[str, PatchSetting] = {}
    seen_keys: set[str] = set()
    seen_targets: dict[str, str] = {}
    reserved = {path_key(DLL_REL), path_key(SETTINGS_REL), path_key(SAVE_FOLDER_DLL_REL), path_key(SAVE_FOLDER_CHOICE_REL),
                path_key(SAVE_FOLDER_SWITCH_LOG_REL), path_key(SAVE_FOLDER_LOG_REL)}
    for index, raw in enumerate(raw_settings):
        if not isinstance(raw, dict):
            raise PatchError(f"Setting #{index} must be an object.")
        setting_id = normalize_setting_id(raw.get("id"), f"setting #{index} id")
        if setting_id.casefold() in seen_keys:
            # settings.ini keys are not case-sensitive.
            raise PatchError(f"Duplicate setting id: {setting_id}")
        seen_keys.add(setting_id.casefold())
        default = raw.get("default", False)
        if not isinstance(default, bool):
            raise PatchError(f"Setting {setting_id}: default must be true or false.")
        category = str(raw.get("category", "main")).strip().lower() or "main"
        requires_raw = raw.get("requires", [])
        if not isinstance(requires_raw, list):
            raise PatchError(f"Setting {setting_id}: requires must be an array of setting ids.")
        requires = tuple(normalize_setting_id(r, f"setting {setting_id} requires") for r in requires_raw)
        if setting_id in requires:
            raise PatchError(f"Setting {setting_id} cannot require itself.")
        excludes_raw = raw.get("excludes", [])
        if not isinstance(excludes_raw, list):
            raise PatchError(f"Setting {setting_id}: excludes must be an array of setting ids.")
        excludes = tuple(normalize_setting_id(r, f"setting {setting_id} excludes") for r in excludes_raw)
        if setting_id in excludes:
            raise PatchError(f"Setting {setting_id} cannot exclude itself.")
        files_raw = raw.get("files", [])
        if not isinstance(files_raw, list):
            raise PatchError(f"Setting {setting_id}: files must be an array.")
        files = []
        for file_index, row in enumerate(files_raw):
            if not isinstance(row, dict):
                raise PatchError(f"Setting {setting_id}: file #{file_index} must be an object.")
            source = normalize_rel_path(row.get("source"), f"setting {setting_id} file source")
            target = normalize_rel_path(row.get("target"), f"setting {setting_id} file target")
            replaces = row.get("replaces", False)
            if not isinstance(replaces, bool):
                raise PatchError(f"Setting {setting_id}: file #{file_index} replaces must be true or false.")
            if replaces:
                # A few settings change the game's own art by replacing its files in the
                # modded copy (the owner's choice, as in the Virtual Families 2 patcher).
                # The original is kept in ORIGINALS_FOLDER and put back when the setting is off.
                if not any(path_key(target).startswith(path_key(folder) + "/") for folder in REPLACEABLE_FOLDERS):
                    raise PatchError(f"Setting {setting_id}: a replaced game file must be under "
                                     f"{' or '.join(REPLACEABLE_FOLDERS)}: {target}")
            # Every other patcher file lives in its own folder, so switching a setting
            # off simply removes its files: none of them replaces a game file.
            elif not path_key(target).startswith(path_key(PATCHER_FOLDER) + "/"):
                raise PatchError(f"Setting {setting_id}: file targets must be inside {PATCHER_FOLDER}/: {target}")
            if path_key(target) in reserved:
                raise PatchError(f"Setting {setting_id}: {target} belongs to the patcher itself.")
            if path_key(target) in seen_targets:
                raise PatchError(f"{target} is installed by both {seen_targets[path_key(target)]} and {setting_id}.")
            seen_targets[path_key(target)] = setting_id
            files.append(SettingFile(source, target, replaces))
        label = str(raw.get("label", setting_id)).strip() or setting_id
        settings[setting_id] = PatchSetting(
            id=setting_id,
            label=label,
            description=str(raw.get("description", "")).strip(),
            default=default,
            category=category,
            requires=requires,
            files=tuple(files),
            excludes=excludes,
        )
    for setting in settings.values():
        unknown = [r for r in setting.requires if r not in settings]
        if unknown:
            raise PatchError(f"Setting {setting.id} requires unknown setting(s): {', '.join(unknown)}")
        unknown = [r for r in setting.excludes if r not in settings]
        if unknown:
            raise PatchError(f"Setting {setting.id} excludes unknown setting(s): {', '.join(unknown)}")
        clash = [r for r in setting.excludes if r in setting.requires]
        if clash:
            raise PatchError(f"Setting {setting.id} both requires and excludes {', '.join(clash)}.")
    # exclusion goes both ways
    for setting in list(settings.values()):
        for other in setting.excludes:
            if setting.id not in settings[other].excludes:
                o = settings[other]
                settings[other] = PatchSetting(o.id, o.label, o.description, o.default, o.category, o.requires,
                                               o.files, o.excludes + (setting.id,))
    for setting in settings.values():
        both_default = [o for o in setting.excludes if setting.default and settings[o].default]
        if both_default:
            raise PatchError(f"Settings {setting.id} and {both_default[0]} exclude each other, so they cannot "
                             "both be on by default.")
    setting_prerequisites(settings)  # rejects cycles
    return settings


def setting_exclusions(settings: dict[str, PatchSetting]) -> dict[str, frozenset[str]]:
    """Each setting's mutually exclusive settings (both ways)."""
    return {setting_id: frozenset(setting.excludes) for setting_id, setting in settings.items()}


def resolve_exclusions(settings: dict[str, PatchSetting], selected: set[str], prefer: set[str] | frozenset = (),
                       explicit: set[str] | frozenset = ()) -> set[str]:
    """`selected` with no two mutually exclusive settings on. Two named explicitly (`explicit`) is an error the
    player must settle; otherwise the one in `prefer` wins, then one named explicitly, then the one on by default,
    then the first in the manifest."""
    chosen = set(selected)
    order = list(settings)
    for setting_id in order:
        if setting_id not in chosen:
            continue
        for other in sorted(settings[setting_id].excludes, key=order.index):
            if other not in chosen or setting_id not in chosen:
                continue
            pair = (setting_id, other)
            if setting_id in explicit and other in explicit:
                raise PatchError(f"{settings[setting_id].label} and {settings[other].label} cannot both be on: "
                                 "they exclude each other. Choose one.")
            def rank(s: str) -> tuple:
                return (s in prefer, s in explicit, settings[s].default, -order.index(s))
            keep = max(pair, key=rank)
            chosen.discard(other if keep == setting_id else setting_id)
    return chosen


def excludes_note(setting: PatchSetting, settings: dict[str, PatchSetting]) -> str:
    """The bold note for a setting that cannot be on with another."""
    if not setting.excludes:
        return ""
    labels = ", ".join(settings[o].label for o in setting.excludes if o in settings)
    return f" **Cannot be on with {labels}: ticking one unticks the other.**"


def setting_dependencies(settings: dict[str, PatchSetting]) -> dict[str, frozenset[str]]:
    """Each setting's direct prerequisites, as the manifest states them."""
    return {setting_id: frozenset(setting.requires) for setting_id, setting in settings.items()}


def setting_prerequisites(settings: dict[str, PatchSetting]) -> dict[str, frozenset[str]]:
    """Each setting's transitive prerequisites. A cycle is a manifest error."""
    direct = setting_dependencies(settings)
    result: dict[str, frozenset[str]] = {}
    for setting_id in settings:
        seen: set[str] = set()
        stack = list(direct.get(setting_id, ()))
        while stack:
            other = stack.pop()
            if other == setting_id:
                raise PatchError(f"Setting {setting_id} depends on itself through its prerequisites.")
            if other in seen:
                continue
            seen.add(other)
            stack.extend(direct.get(other, ()))
        result[setting_id] = frozenset(seen)
    return result


def requires_note(prerequisites: frozenset[str] | tuple[str, ...], settings: dict[str, PatchSetting]) -> str:
    """The bold dependency note shown after a description (the owner's convention)."""
    if not prerequisites:
        return ""
    labels = ", ".join(settings[other].label if other in settings else other for other in sorted(prerequisites))
    return f" **Requires: {labels}.**"


def resolve_enabled_settings(settings: dict[str, PatchSetting], args: argparse.Namespace) -> set[str]:
    """What was ticked: the defaults, then --enable-all/--disable-all, then each --enable/--disable."""
    enabled = {setting_id for setting_id, setting in settings.items() if setting.default}
    if getattr(args, "disable_all", False):
        enabled = set()
    if getattr(args, "enable_all", False):
        # What Select All Patches ticks (the Virtual Villagers Fun Patcher's Select All); the rest only --enable
        # turns on.
        enabled = select_all_selection(settings)
    enable = split_cli_ids(getattr(args, "enable", None), "--enable")
    disable = split_cli_ids(getattr(args, "disable", None), "--disable")
    unknown = sorted({s for s in enable + disable if s not in settings})
    if unknown:
        raise PatchError(f"Unknown setting(s): {', '.join(unknown)}. Known: {', '.join(settings) or '(none)'}")
    both = sorted(set(enable) & set(disable))
    if both:
        raise PatchError(f"Setting(s) both enabled and disabled: {', '.join(both)}")
    enabled |= set(enable)
    enabled -= set(disable)
    # Mutually exclusive settings: both named with --enable is refused; one named with --enable turns the other off.
    return resolve_exclusions(settings, enabled, explicit=set(enable))


def effective_settings_report(settings: dict[str, PatchSetting], selected: set[str]) -> dict[str, Any]:
    """What the selection actually does, as opposed to what was ticked.

    A ticked setting whose prerequisite is unticked stays off in settings.ini
    and is reported as "selected but inactive".
    """
    prerequisites = setting_prerequisites(settings)
    enabled: set[str] = set()
    inactive: dict[str, str] = {}
    for setting_id in settings:
        if setting_id not in selected:
            continue
        missing = sorted(prerequisites[setting_id] - selected)
        if missing:
            inactive[setting_id] = "selected but inactive: requires " + ", ".join(
                settings[m].label for m in missing)
        else:
            enabled.add(setting_id)
    return {"enabled": enabled, "inactive": inactive}


def settings_log(settings: dict[str, PatchSetting], selected: set[str],
                 report: dict[str, Any] | None = None) -> dict[str, Any]:
    effective = set(selected) if report is None else set(report["enabled"])
    inactive: dict[str, str] = {} if report is None else dict(report["inactive"])
    log: dict[str, Any] = {
        "enabled": sorted(effective),
        "disabled": sorted(set(settings) - effective - set(inactive)),
        "available": [
            {
                "id": setting.id,
                "label": setting.label,
                "description": setting.description,
                "default": setting.default,
                "category": setting.category,
                "requires": list(setting.requires),
            "excludes": list(setting.excludes),
                "files": [f.target for f in setting.files],
                "enabled": setting.id in effective,
                **({"selected": setting.id in selected} if report is not None else {}),
                **({"inactive_reason": inactive[setting.id]} if setting.id in inactive else {}),
            }
            for setting in settings.values()
        ],
    }
    if report is not None:
        log["selected"] = sorted(selected)
        log["selected_but_inactive"] = dict(sorted(inactive.items()))
    return log


def manifest_output_folder_name(manifest: dict[str, Any]) -> str:
    raw = manifest.get("output", {})
    name = str(raw.get("default_folder_name", "")).strip() if isinstance(raw, dict) else ""
    name = name or DEFAULT_OUTPUT_FOLDER
    if "/" in normalize_rel_path(name, "manifest output folder name"):
        raise PatchError("Manifest output folder name must be a single folder name.")
    return name


def validate_exe_name(name: str) -> str:
    """The modded executable's name.

    It must never contain "patch": Windows treats an executable whose name
    contains "patch", "setup", "install" or "update" as an installer and asks
    for administrator rights. It must not be the vanilla name either, so the
    modded game keeps its own save folder.
    """
    name = (name or "").strip()
    if not name or "/" in name.replace("\\", "/") or not name.lower().endswith(".exe") or len(name) <= 4:
        raise PatchError(f"The modded executable name must be a single .exe file name: {name!r}")
    if re.search(r'[<>:"|?*\x00-\x1f]', name):
        raise PatchError(f"The modded executable name contains characters Windows does not allow: {name!r}")
    if "patch" in name.lower():
        raise PatchError(
            f"The modded executable name must not contain \"patch\" (Windows would treat it as an installer): {name!r}")
    if name.lower() == VANILLA_EXE.lower():
        raise PatchError(f"The modded executable name must not be the vanilla {VANILLA_EXE} name.")
    return name


def manifest_output_exe_name(manifest: dict[str, Any]) -> str:
    raw = manifest.get("output", {})
    name = str(raw.get("default_exe_name", "")).strip() if isinstance(raw, dict) else ""
    return validate_exe_name(name or DEFAULT_MODDED_EXE)


def default_output_parent(game_dir: Path) -> Path:
    """Where the modded folder goes when no folder is chosen.

    Next to the vanilla folder, as in the VF2 patcher -- unless the game is
    under Program Files, where a new folder needs administrator rights; then
    in the user's own Games folder.
    """
    game_dir = game_dir.resolve()
    probe = long_path(game_dir)       # compared in one form: the patcher passes the \\?\ one
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(var)
        if base:
            try:
                base_path = long_path(Path(base).resolve())
            except OSError:
                continue
            if base_path == probe or base_path in probe.parents:
                return Path.home() / "Games"
    return game_dir.parent


def resolve_apply_output_dir(args: argparse.Namespace, game_dir: Path, manifest: dict[str, Any]) -> Path:
    explicit = getattr(args, "output_dir", None)
    if explicit:
        return long_path(explicit).resolve()
    parent = getattr(args, "output_parent_dir", None)
    parent_dir = long_path(parent).resolve() if parent else long_path(default_output_parent(game_dir))
    return (parent_dir / manifest_output_folder_name(manifest)).resolve()


def manifest_payload_pins(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{payload-relative path: {"sha256", "size"}}, written by tools/package_release.py."""
    raw = manifest.get("payload", {})
    if not isinstance(raw, dict):
        raise PatchError("Manifest 'payload' must be an object.")
    pins = {}
    for rel, row in raw.items():
        if not isinstance(row, dict) or not isinstance(row.get("sha256"), str):
            raise PatchError(f"Manifest payload entry {rel!r} must have a sha256.")
        pins[path_key(normalize_rel_path(rel, "payload path"))] = row
    return pins


# --------------------------------------------------------------------- payload

def payload_dir(manifest_path: Path) -> Path:
    return manifest_path.parent / "payload"


def resolve_dll_source(args: argparse.Namespace, manifest_path: Path) -> tuple[Path, bool]:
    """(path of vf1fun.dll to install, whether it comes from the bundle's payload)."""
    override = getattr(args, "dll", None)
    if override:
        return long_path(override).resolve(), False
    bundled = payload_dir(manifest_path) / DLL_NAME
    if bundled.is_file():
        return bundled.resolve(), True
    # Running from a source checkout: native\build.bat writes build\vf1fun.dll.
    checkout = manifest_path.parent.parent / "build" / DLL_NAME
    if checkout.is_file():
        return checkout.resolve(), False
    raise PatchError(f"{DLL_NAME} is missing. Expected it at: {bundled}")


def read_payload(path: Path, rel: str, pins: dict[str, dict[str, Any]], pinned: bool) -> bytes:
    if not path.is_file():
        raise PatchError(f"Payload file is missing: {path}")
    data = path.read_bytes()
    pin = pins.get(path_key(rel)) if pinned else None
    if pin is not None:
        actual = sha256_bytes(data)
        if actual != pin["sha256"].lower():
            raise PatchError(f"Payload file {rel} does not match manifest.json (SHA-256 {actual}, expected {pin['sha256']}).")
        if "size" in pin and len(data) != int(pin["size"]):
            raise PatchError(f"Payload file {rel} has size {len(data)}, expected {pin['size']}.")
    return data


# ---------------------------------------------------------------- settings.ini

INI_COMMENT = "; Written by the Virtual Families 1 Fun Patcher: 1 = on, 0 = off. Change these with Enable/Disable Patches."


def _decode_ini(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16"), "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    # Windows profile files are ANSI; latin-1 round-trips every byte unchanged.
    return data.decode("latin-1"), "latin-1"


def render_settings_ini(existing: bytes | None, values: dict[str, int]) -> bytes:
    """settings.ini with [Patches] set to `values`, everything else kept as it was.

    The DLL keeps its own values in other sections ([Cheats] InterestRate is
    remembered between sessions), so those are never touched. Keys in
    [Patches] that the manifest does not know are kept too.
    """
    return render_ini_section(existing, SETTINGS_SECTION, values, INI_COMMENT)


SLIDERS_COMMENT = ("; Written by the Virtual Families 1 Fun Patcher: the Difficulty Sliders' numbers, 0.1 to 10 (1 = "
                   "the normal game; BankInterestRate is a percent, 1 to 11). Used only while the slider's row is on.")


def render_patcher_settings_ini(existing: bytes | None, values: dict[str, int], sliders: dict[str, str]) -> bytes:
    """settings.ini with [Patches] set to `values` and [Sliders] to `sliders`, everything else kept as it was."""
    return render_ini_section(render_settings_ini(existing, values), vf1_sliders.SECTION, sliders, SLIDERS_COMMENT)


CONTENT_FILTERS_COMMENT = ("; Written by the Virtual Families 1 Fun Patcher: the Content Filters ticked in the patcher "
                           "(1), used only while the Content Filters patch is on; Notes = Content Notes.")
CUSTOM_EVENTS_REL = f"{PATCHER_FOLDER}/{vf1_custom_events.COMPILED_NAME}"


def content_filter_choices(args: argparse.Namespace, existing: bytes | None) -> set[str]:
    """The Content Filters ticked for this run: the ones given (the patcher window, or --content-filters F03,F21;
    "none" for none), else the ones the modded folder's settings.ini already holds."""
    given = getattr(args, "content_filters", None)
    if given is None:
        return vf1_custom_events.read_filters_ini(read_ini_section(existing, vf1_custom_events.FILTERS_SECTION))
    if isinstance(given, str):
        given = [] if given.strip().lower() in ("", "none") else given.split(",")
    ids, bad = vf1_custom_events.parse_filter_ids(",".join(given))
    if bad:
        raise PatchError(f"Content Filters: unknown filter {', '.join(bad)} (F01 to F28).")
    return set(ids)


def custom_events_payload(args: argparse.Namespace, effective: set[str], filters: set[str]) -> tuple[bytes, list[str]]:
    """Custom Events.dat from the Custom Events folder (--custom-events-dir, else the patcher's own), compiled with
    the Content Filters (when that patch is on) and the Content Notes (when on)."""
    folder = getattr(args, "custom_events_dir", None)
    folder = Path(folder) if folder else vf1_custom_events.default_folder()
    events = vf1_custom_events.load_folder(folder)
    ticked = filters if "ContentFilters" in effective else set()
    return vf1_custom_events.compile_events(events, ticked, "ContentNotes" in effective)


def slider_choices(args: argparse.Namespace, existing: bytes | None) -> dict[str, int | float]:
    """Every Difficulty Slider's number for this run, by key: the one given (the window, or --<key>), else the one
    the modded folder's settings.ini already holds, else the slider's default (1x; the bank's 10%)."""
    kept = vf1_sliders.read_ini_values(read_ini_section(existing, vf1_sliders.SECTION))
    chosen: dict[str, int | float] = {}
    for slider in vf1_sliders.SLIDERS:
        value = getattr(args, slider.key, None)
        if value is None:
            chosen[slider.key] = kept[slider.key]
            continue
        if value not in slider.range:
            steps = "in whole percents" if slider.percent else "in steps of 0.1"
            raise PatchError(f"{slider.name}: the number must be from {slider.range[0]} to {slider.range[-1]} "
                             f"{steps}, not {value!r}. Nothing was written.")
        chosen[slider.key] = vf1_sliders.saved_value(slider, value)
    return chosen


def render_ini_section(existing: bytes | None, section: str, values: dict, comment: str) -> bytes:
    """settings.ini with `section` set to `values`, every other section and unknown key kept as it was."""
    text, encoding = _decode_ini(existing) if existing else ("", "latin-1")
    blocks: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            blocks.append((stripped[1:stripped.index("]")].strip(), [line]))
        else:
            blocks[-1][1].append(line)

    written: set[str] = set()
    out: list[str] = []
    found = False
    for name, body in blocks:
        if name is None or name.casefold() != section.casefold():
            out.extend(body)
            continue
        found = True
        kept: list[str] = [body[0]]
        for line in body[1:]:
            stripped = line.strip()
            if "=" in stripped and not stripped.startswith(";"):
                key = stripped.split("=", 1)[0].strip()
                match = next((k for k in values if k.casefold() == key.casefold()), None)
                if match is not None:
                    if match not in written:
                        kept.append(f"{match}={values[match]}")
                        written.add(match)
                    continue
            kept.append(line)
        # New keys go after the section's last non-blank line.
        trailing = []
        while len(kept) > 1 and not kept[-1].strip():
            trailing.append(kept.pop())
        for key, value in values.items():
            if key not in written:
                kept.append(f"{key}={value}")
                written.add(key)
        out.extend(kept + trailing)
    if not found:
        while out and not out[-1].strip():
            out.pop()
        if out:
            out.append("")
        out.append(f"[{section}]")
        out.append(comment)
        out.extend(f"{key}={value}" for key, value in values.items())
    rendered = "\r\n".join(out) + "\r\n"
    return encode_ini(rendered, encoding)


def encode_ini(text: str, encoding: str) -> bytes:
    """settings.ini's bytes: the form the file has while every letter in it is ASCII (no BOM: ANSI), and Windows'
    Unicode form (UTF-16 LE with a BOM) once any letter is not, whatever the language: Windows reads an ANSI file
    in the computer's own code page, so even "Zoë" in a Check Logs path would read wrong on a Windows set to
    Japanese. Every reader takes the Unicode form: the DLLs read the file only with the wide profile calls
    (GetPrivateProfileStringW / IntW; WritePrivateProfileStringW keeps a Unicode file Unicode), the game never reads
    it, and the patcher reads it with _decode_ini."""
    if encoding == "latin-1" and not text.isascii():
        return b"\xff\xfe" + text.encode("utf-16-le")
    return text.encode(encoding)


# Check logs automatically (the Tools tab, beside Check Saves & Logs / Repair Saves & Logs; the Virtual Villagers Fun
# Patcher's setting of that name): written into the game when it is patched. vf1logs.dll (StartCloseCheck) reads
# settings.ini [CheckLogs] when the game starts: with Automatic=1 it starts <Patcher>\vf1_close_check.py with Python, and
# that waits for the game to close, then checks the families played (vf1_close_check.py). On by default.
CHECK_LOGS_SECTION = "CheckLogs"
CHECK_LOGS_CHOICES = ("on", "off")
CHECK_LOGS_SCRIPT = "vf1_close_check.py"
CHECK_LOGS_COMMENT = ("; Written by the Virtual Families 1 Fun Patcher: Check logs automatically (Automatic=1 on, 0 "
                      "off), and the Python and patcher folder that check the families played when the game closes.")


def check_logs_automatically(data: bytes | None) -> bool:
    """Whether a settings.ini has Check logs automatically on (a file that does not say: on, the default)."""
    return read_ini_section(data, CHECK_LOGS_SECTION).get("Automatic", "1").strip() != "0"


def close_check_python() -> str:
    """The Python that runs the close-time check: this patcher's own, as pythonw.exe (no console window) when there."""
    exe = Path(sys.executable)
    windowless = exe.with_name("pythonw.exe")
    return str(windowless if windowless.is_file() else exe)


def with_check_logs(data: bytes, choice: str | None, python: str | None = None, patcher: str | None = None) -> bytes:
    """settings.ini with Check logs automatically written: "on" / "off", or None to keep what the file says (on when
    it says nothing). With it on, the Python and the patcher's folder that run the check are written too, whatever
    letters their paths hold: one that is not all ASCII makes the file Unicode (encode_ini)."""
    if choice is None:
        choice = "on" if check_logs_automatically(data) else "off"
    if choice not in CHECK_LOGS_CHOICES:
        raise PatchError(f"Check logs automatically must be \"on\" or \"off\", not {choice!r}. Nothing was written.")
    values: dict[str, str] = {"Automatic": "1" if choice == "on" else "0"}
    if choice == "on":
        values["Python"] = python or close_check_python()
        values["Patcher"] = patcher or str(Path(__file__).resolve().parent)
    return render_ini_section(data, CHECK_LOGS_SECTION, values, CHECK_LOGS_COMMENT)


# Skin Tones' settings, in its Settings... window. "Preferred skin tone" (the owner, 2026-11-28): No preference (0) or
# one of the eleven tones (1..10, or 15 Default/Base Game); vf1skin.dll reads it from settings.ini [SkinTones]
# PreferredTone, and with a tone about 4 in 5 randomly made family members get it. "Random inheritance" (the owner,
# 2026-12-04, as in the Virtual Villagers patcher): [SkinTones] RandomInheritance, 0 off, else the "Chance of random
# skin tone" 1..100: that share of babies get any of the eleven tones instead of the head rule.
SKIN_TONES_SECTION = "SkinTones"
SKIN_TONE_PREFERENCE_KEY = "PreferredTone"
SKIN_TONE_RANDOM_KEY = "RandomInheritance"
SKIN_TONE_PREFERENCE_COMMENT = ("; Written by the Virtual Families 1 Fun Patcher: Skin Tones' settings (PreferredTone 0 = "
                                "no preference, 1..10 = S1 Porcelain .. S10 Ebony, 15 = Default/Base Game; "
                                "RandomInheritance 0 = off, 1..100 = the chance of a random skin tone; TwinsSame, "
                                "TwinsInherit, TwinsRandom 0..100 = the weight of each twins and triplets outcome).")
SKIN_TONE_VALUES = (0, 15) + tuple(range(1, 11))   # no preference, then the scale: Default/Base Game first
# Twins and triplets (the owner, 2026-12-08: "twins and triplets can get either the same skin tone, inherit from parents
# or random skin tone ... PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100"; "FOR OWNERS DEFAULTS
# EQUAL CHANCE OF ALL 3 OUTCOMES"): three weights, 0..100 in steps of 5, [SkinTones] TwinsSame / TwinsInherit /
# TwinsRandom. vf1skin.dll picks ONE outcome per multiple birth with the chance weight / sum (all three 0: Same tone).
SKIN_TONE_TWINS_KEYS = ("TwinsSame", "TwinsInherit", "TwinsRandom")
SKIN_TONE_TWINS_DEFAULT = (100, 0, 0)              # Default Patches: twins copy the first, as before
SKIN_TONE_TWINS_OWNERS_DEFAULT = (100, 100, 100)   # Owner's Defaults: each a third


def skin_tone_preference(data: bytes | None) -> int:
    """The Preferred skin tone a settings.ini holds: 0 (no preference) unless it names 1..10 or 15."""
    value = read_ini_section(data, SKIN_TONES_SECTION).get(SKIN_TONE_PREFERENCE_KEY, "0")
    try:
        tone = int(value)
    except ValueError:
        return 0
    return tone if 1 <= tone <= 10 or tone == 15 else 0


def skin_tone_random(data: bytes | None) -> int:
    """Random inheritance's chance a settings.ini holds: 0 (off) unless it names 1..100 (as vf1skin.dll reads it)."""
    value = read_ini_section(data, SKIN_TONES_SECTION).get(SKIN_TONE_RANDOM_KEY, "0")
    try:
        percent = int(value)
    except ValueError:
        return 0
    return percent if 1 <= percent <= 100 else 0


def skin_tone_twins(data: bytes | None) -> tuple[int, int, int]:
    """Twins and triplets' three weights a settings.ini holds (as vf1skin.dll reads them: a missing or wrong number is
    the Default Patches one)."""
    section = read_ini_section(data, SKIN_TONES_SECTION)
    out = []
    for key, default in zip(SKIN_TONE_TWINS_KEYS, SKIN_TONE_TWINS_DEFAULT):
        try:
            value = int(section.get(key, default))
        except ValueError:
            value = default
        out.append(value if 0 <= value <= 100 else default)
    return tuple(out)  # type: ignore[return-value]


def with_skin_tone_preference(data: bytes, preference: int | None, random_percent: int | None = None,
                              twins: tuple[int, int, int] | None = None) -> bytes:
    """settings.ini with Skin Tones' Preferred skin tone, Random inheritance and Twins and triplets' three weights
    written (None: kept as it is)."""
    values: dict[str, int] = {}
    if preference is not None:
        if int(preference) not in SKIN_TONE_VALUES:
            raise PatchError("The preferred skin tone must be 0 (no preference), 1 to 10, or 15 (Default/Base Game).")
        values[SKIN_TONE_PREFERENCE_KEY] = int(preference)
    if random_percent is not None:
        if not 0 <= int(random_percent) <= 100:
            raise PatchError("The chance of a random skin tone must be 0 (off) to 100.")
        values[SKIN_TONE_RANDOM_KEY] = int(random_percent)
    if twins is not None:
        if len(twins) != 3 or not all(0 <= int(w) <= 100 for w in twins):
            raise PatchError("Twins and triplets: each of the three chances must be 0 to 100.")
        values.update({key: int(w) for key, w in zip(SKIN_TONE_TWINS_KEYS, twins)})
    if not values:
        return data
    return render_ini_section(data, SKIN_TONES_SECTION, values, SKIN_TONE_PREFERENCE_COMMENT)


# Sharp Full Screen Picture (AI 4K Filter)'s one setting, as in the Virtual Villagers Fun Patcher (the owner, 2026-11-27:
# "bars AND stretch, both as a choice"): how the picture fills a screen wider than the game. vf1sharp.dll reads
# settings.ini [SharpPicture] Fit: "stretch" fills the whole screen, anything else keeps the shape with black bars.
SHARP_PICTURE_SECTION = "SharpPicture"
SHARP_PICTURE_FIT_KEY = "Fit"
SHARP_PICTURE_FITS = ("bars", "stretch")
SHARP_PICTURE_COMMENT = ("; Written by the Virtual Families 1 Fun Patcher: Sharp Full Screen Picture (AI 4K Filter)'s fit "
                         "(bars = black bars at the sides, the default; stretch = the whole screen).")


def sharp_picture_fit(data: bytes | None) -> str:
    """The fit a settings.ini holds: "stretch" only when it says so, else "bars" (as vf1sharp.dll reads it)."""
    value = read_ini_section(data, SHARP_PICTURE_SECTION).get(SHARP_PICTURE_FIT_KEY, "bars")
    return "stretch" if value.strip().casefold() == "stretch" else "bars"


def with_sharp_picture_fit(data: bytes, fit: str | None) -> bytes:
    """settings.ini with Sharp Full Screen Picture (AI 4K Filter)'s fit written (None: kept as it is)."""
    if fit is None:
        return data
    if fit not in SHARP_PICTURE_FITS:
        raise PatchError(f"Sharp Full Screen Picture (AI 4K Filter): the fit must be \"bars\" or \"stretch\", not {fit!r}. "
                         "Nothing was written.")
    return render_ini_section(data, SHARP_PICTURE_SECTION, {SHARP_PICTURE_FIT_KEY: fit}, SHARP_PICTURE_COMMENT)


# Stretch to Screen needs Sharp Full Screen Picture's DLL, and that needs Fix Vanilla Game Bugs. When a patch it needs
# is off, a patch uses Picture size Off and says so in the log: it never fails and never ticks the other patch (the
# owner, 2026-12-12). The Upscaling tab grays Stretch to Screen out with a note; the command line gets this line.
SHARP_PICTURE_SETTING_ID = "SharpPicture"
PICTURE_SIZE_OFF_NOTE = ("Picture size: Off for this patch. Stretch to Screen needs {needs}, which is not ticked "
                         "(the Patches tab).")


def picture_size_fit(args: argparse.Namespace, settings: dict[str, PatchSetting], selected: set[str],
                     report: dict[str, Any]) -> str | None:
    """The fit this run writes: --sharp-picture-fit (None: kept as it is), but "bars" (Off) when it asks for stretch
    while Sharp Full Screen Picture is selected but inactive (a patch it needs is off); that is said in the log."""
    fit = getattr(args, "sharp_picture_fit", None)
    if fit != "stretch" or SHARP_PICTURE_SETTING_ID not in report["inactive"]:
        return fit
    missing = sorted(setting_prerequisites(settings).get(SHARP_PICTURE_SETTING_ID, frozenset()) - set(selected))
    emit_progress(args, PICTURE_SIZE_OFF_NOTE.format(
        needs=", ".join(settings[m].label for m in missing if m in settings)))
    return "bars"


# The Upscaling tab (the owner, 2026-12-08: "I'd like options: Pixel-sharp / the 4k filter (rename to AI 4k filter) /
# the graphics replacement"; "how about putting the upscale stuff in a new patcher tab?"): the picture's style, in the
# picture kit's ini contract (picture_kit.styles, shared with every patcher): "Sharp Picture.ini" beside vf1sharp.dll,
# [Sharp Picture] Style=ai-4k|pixel-sharp, Stretch=0|1 and (kit v5; the owner, 2026-12-09: "ok when you do the final
# release and any updates in place = 50% strength 4k filter") Strength=0..100, the AI 4K Filter mixed with
# Pixel-Sharp, 50 by default. Written only while Sharp Full Screen Picture is on (removed
# when it is off). Upscaled Art is on hold (the owner, 2026-12-09: "hold on the upscale work until I say so"): it is
# not offered, and an older Style=upscaled-art is read as the AI 4K Filter (vf1_picture_kit.shown_style).
SHARP_PICTURE_INI = picture_styles.INI_NAME
SHARP_PICTURE_INI_REL = f"{PATCHER_FOLDER}/{SHARP_PICTURE_INI}"
SHARP_PICTURE_STYLES = picture_kit.KEYS
SHARP_PICTURE_STYLE_SECTION = "Sharp Picture"


def sharp_picture_style(data: bytes | None) -> str:
    """The style a "Sharp Picture.ini" holds; the default (AI 4K Filter) for anything else or none."""
    value = read_ini_section(data, SHARP_PICTURE_STYLE_SECTION).get("Style", "").strip().casefold()
    return picture_kit.shown_style(value)


def sharp_picture_strength(data: bytes | None) -> int:
    """The AI 4K Filter's Strength a "Sharp Picture.ini" holds (picture kit v5: 0..100 in steps of 5); 50 for anything
    else or none (picture_kit.styles.strength_or_default, the rule vf1sharp.dll reads it by)."""
    return picture_styles.strength_or_default(read_ini_section(data, SHARP_PICTURE_STYLE_SECTION).get("Strength"))


KIT_TAB_NOTE = b"(the Picture tab)"            # the picture kit's own words in its comment line (styles.ini_text)
UPSCALING_TAB_NOTE = b"(the Upscaling tab)"     # this patcher's name for the tab


def sharp_picture_ini(style: str | None, fit: str | None, strength: int | None = None, hd: int = 0) -> bytes:
    """The text of "Sharp Picture.ini" (picture_kit.styles.ini_text): Style=, Stretch= and Strength= (50 when not
    given), and HDScale= when HD Graphics is on (2 or 4; nothing when Disabled), as the Virtual Villagers Fun Patcher
    writes it."""
    text = picture_styles.ini_text(picture_kit.shown_style(style), fit == "stretch",
                                   picture_styles.STRENGTH_DEFAULT if strength is None else strength)
    # The kit's comment line names the tab by its old name; this patcher's tab is called Upscaling (the owner,
    # 2026-12-11: "instead of calling the upscaling tab "Picture", call it "Upscaling".").
    text = text.replace(KIT_TAB_NOTE, UPSCALING_TAB_NOTE, 1)
    hd = sharp_picture_hd_or_default(hd)
    return text + f"HDScale={hd}\r\n".encode("ascii") if hd else text


# HD Graphics (the owner, 2026-12-11: the Virtual Villagers Fun Patcher's HD renderer, "the same implementation" in
# Virtual Families; Disabled / 2x / 4x, Disabled by default, Owner's Defaults 4x): vf1sharp.dll's HD renderer
# (native/vf1sharp/hd) draws the game on the graphics card with the art made 2x or 4x (the HD art pipeline). Written
# as "HDScale=2" or "=4" into "Sharp Picture.ini" (nothing when Disabled), and the art for that scale is installed
# into the patcher's folder ("HD Art\<k>x", src/package_hd_art.py's install: only the pictures whose file in the
# modded folder is the one the art was made from). With HD on, HD draws each frame; the filter draws only when HD is
# off or cannot start.
SHARP_PICTURE_HD_SCALES = (0, 2, 4)
SHARP_PICTURE_HD_DEFAULT, SHARP_PICTURE_HD_OWNERS_DEFAULT = 0, 4
HD_ART_REL = f"{PATCHER_FOLDER}/HD Art"
# The art: in the download, beside this script ("hd_art\<k>x"); in the repository, assets/hd_art/vf1/<k>x.
HD_ART_FOLDERS = (Path(__file__).resolve().parent / "hd_art",
                  Path(__file__).resolve().parents[1] / "assets" / "hd_art" / "vf1")
# The patcher's own pictures in the art's listing that the game draws, put in the game's Images folder by a patch in
# place of the game's own (Custom Map/Game Images, Glowing Collectables): the art is for the file the modded folder
# holds there, so it is checked against that file ("vf1fp/<set>/<name>" -> Images/<name>). The family tree
# backgrounds are the patcher's own windows' and stay out.
HD_ART_PATCHER_SETS = ("vf1fp/CustomImages/", "vf1fp/GlowingCollectables/")
# Render Unicode with In-Game Fonts' letter sheets ("vf1fp/UnicodeText/<font>.png" -> the patcher folder's "Unicode
# Text\<font>.png"): vf1text.dll loads them itself and hands them to HD (VF1SharpPicture_HdSheet), which finds their
# art as "vf1text/<file name>" -- the game's own font sheets have the same file names, so these are installed on their
# own and added to the index under that name (install_hd_art).
HD_ART_TEXT_SET = "vf1fp/UnicodeText/"
HD_ART_TEXT_REL = f"{PATCHER_FOLDER}/Unicode Text"
HD_ART_TEXT_PREFIX = "vf1text/"


def sharp_picture_hd_or_default(value) -> int:
    """An HD scale as a setting holds it: 0, 2 or 4; anything else is 0 (Disabled)."""
    if isinstance(value, (str, bytes)) and value.strip().isdigit():
        value = int(value.strip())
    return value if isinstance(value, int) and not isinstance(value, bool) and value in SHARP_PICTURE_HD_SCALES else 0


def sharp_picture_hd(data: bytes | None) -> int:
    """The HD Graphics scale a "Sharp Picture.ini" holds (HDScale=2 or 4); 0 (Disabled) for anything else or none."""
    return sharp_picture_hd_or_default(read_ini_section(data, SHARP_PICTURE_STYLE_SECTION).get("HDScale"))


def hd_art_source(scale: int) -> Path | None:
    """The patcher's art for `scale` (its listing.json's folder), or None when the patcher has none."""
    for folder in HD_ART_FOLDERS:
        if (folder / f"{scale}x" / "listing.json").is_file():
            return folder / f"{scale}x"
    return None


# HD art packs (src/hd_art_pack.py; the owner, 2026-12-28: "please include the hd art in the patcher itself"): the
# download holds each scale as one file, "hd_art\<k>x.hdart", every pixel the same, unpacked straight into the modded
# folder. Nothing else to download or install: no Pillow, which package_hd_art.install needs for the biggest sheets.
def hd_art_pack_file(scale: int) -> Path | None:
    """The download's art pack for `scale`, or None (the repository has the art's own folders instead)."""
    path = HD_ART_FOLDERS[0] / f"{scale}x.hdart"
    return path if path.is_file() else None


def hd_art_problem(scale: int) -> str:
    """Why this PC cannot unpack the download's art for `scale`, or "" (also when there is no pack)."""
    return _hd_art_module("hd_art_pack").problem() if scale and hd_art_pack_file(scale) else ""


# HD art over the size gate (tools/hd_art_zips.py; the owner's release rule): when the art would take the release zip
# to the gate, a scale ships in zips of its own beside it ("<release>-HD-Art-vf1-<k>x[-part-<n>-of-<m>].zip"), each
# extracted into this folder, and the release's manifest.json lists them (hd_art_downloads: each zip's name, scale,
# size and SHA-256, and each of its files' size and SHA-256). There is no installer: the ready check finds every file
# listed, its size and SHA-256 (each file hashed once, then trusted while its size and time stay the same), and until
# they are all in, HD stays off and the patcher names every zip of that scale.
HD_ART_DOWNLOADS_KEY = "hd_art_downloads"
HD_ART_READY_CACHE = "hd_art/ready_cache.json"
# The words, as the Upscaling tab shows them (vf1_patcher_gui.PICTURE_HD_NOT_DOWNLOADED, the same English) and the
# Run Log writes them.
HD_ART_NOT_DOWNLOADED = "{scale}x HD Graphics (art not downloaded: {parts})"
_HD_ART_HASHES: dict[str, tuple[int, int, str]] = {}    # path -> (size, mtime_ns, SHA-256), this run's


def _patcher_files_folder() -> Path:
    return Path(__file__).resolve().parent


def hd_art_downloads(folder: Path | None = None) -> list[dict]:
    """The release's HD art zips (manifest.json's hd_art_downloads beside this script), [] when there are none (every
    scale ships inside the release zip, and in the repository)."""
    try:
        data = json.loads(((folder or _patcher_files_folder()) / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get(HD_ART_DOWNLOADS_KEY) if isinstance(data, dict) else None
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get("files"), dict)
            and isinstance(row.get("name"), str)] if isinstance(rows, list) else []


def _hd_art_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def hd_art_missing(scale: int, folder: Path | None = None, hash_files: bool = True) -> list[str]:
    """[] when the art for `scale` is all in: every file the release's HD art zips for that scale hold is in this
    folder, its size and SHA-256 the ones manifest.json lists (or the scale ships inside the release zip). Otherwise
    the names of every zip of that scale. hash_files False (the Upscaling tab): sizes, and the hashes already known,
    only; nothing is read."""
    folder = folder or _patcher_files_folder()
    rows = [row for row in hd_art_downloads(folder) if row.get("scale") == scale]
    if not rows:
        return []
    names = [row["name"] for row in rows]
    wanted: dict[str, dict] = {}
    for row in rows:
        wanted.update(row["files"])
    found = {}
    for rel, want in wanted.items():
        parts = rel.split("/")
        if not isinstance(want, dict) or any(p in ("", ".", "..") for p in parts) or ":" in rel:
            return names
        try:
            st = (folder / rel).stat()
        except OSError:
            return names
        if st.st_size != want.get("size"):
            return names
        found[rel] = (st.st_size, st.st_mtime_ns)
    cache_path = folder / HD_ART_READY_CACHE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        cache = cache if isinstance(cache, dict) else {}
    except (OSError, ValueError):
        cache = {}
    changed = False
    for rel, (size, mtime) in found.items():
        key = str(folder / rel)
        known = _HD_ART_HASHES.get(key)
        sha = known[2] if known and known[:2] == (size, mtime) else None
        if sha is None:
            row = cache.get(rel)
            if isinstance(row, list) and len(row) == 3 and row[:2] == [size, mtime]:
                sha = row[2]
        if sha is None:
            if not hash_files:
                continue
            try:
                sha = _hd_art_sha256(folder / rel)
            except OSError:
                return names
            cache[rel] = [size, mtime, sha]
            changed = True
        _HD_ART_HASHES[key] = (size, mtime, sha)
        if sha != wanted[rel].get("sha256"):
            return names
    if changed:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, indent=1) + "\n", encoding="utf-8")
        except OSError:
            pass                                      # hashed again next time
    return []


def hd_art_not_downloaded(scale: int, names: list[str]) -> str:
    """The Run Log's line for art not all in: HD_ART_NOT_DOWNLOADED and that HD stays off until the scale's zip is
    extracted, or every part of it (as the README says it)."""
    until = "every part is" if len(names) > 1 else "it is"
    return ("HD Graphics: " + HD_ART_NOT_DOWNLOADED.format(scale=scale, parts=", ".join(names))
            + f". HD Graphics stays off until {until} extracted into the patcher folder.")


def _hd_art_module(name: str):
    """src/package_hd_art.py (the Virtual Villagers Fun Patcher's, byte for byte) or src/hd_art_pack.py (the Virtual
    Families 2 patcher's too): beside this script in the download, in src/ in the repository."""
    for folder in (Path(__file__).resolve().parent, Path(__file__).resolve().parents[1] / "src"):
        if (folder / "package_hd_art.py").is_file() and str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    return importlib.import_module(name)


def install_hd_art(output_dir: Path, hd: int) -> dict:
    """The HD art for `hd` (2 or 4) into the modded folder's "HD Art/<k>x" (package_hd_art.install, the files already
    there removed first); every other scale's folder is removed (all of them when `hd` is 0 or this patcher has no
    art for it). Returns what was done: {"scale", "pictures", "left_out", "damaged", "no_art"} (scale 0 when nothing
    is installed; no_art: HD is on but this patcher has no art for it, so the game's own art is drawn)."""
    folder = resolve_under(output_dir, HD_ART_REL)
    pack = hd_art_pack_file(hd) if hd else None
    source = pack or (hd_art_source(hd) if hd else None)
    for k in (2, 4):
        if (source is None or k != hd) and (folder / f"{k}x").is_dir():
            lp.remove_tree(folder / f"{k}x")                 # a link goes as the link, never what it names
    if source is None:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
        return {"scale": 0, "pictures": 0, "left_out": [], "damaged": [], "no_art": bool(hd)}
    images = resolve_under(output_dir, "Images")
    module = _hd_art_module("hd_art_pack" if pack else "package_hd_art")
    listing = module.listing_of(pack) if pack else json.loads((source / "listing.json").read_text(encoding="utf-8"))
    extra = {e["source"]: images / e["source"].rsplit("/", 1)[-1] for e in listing.get("pictures", [])
             if e.get("source", "").startswith(HD_ART_PATCHER_SETS)}
    result = module.install(source, output_dir, folder / f"{hd}x", extra)
    text = _install_text_art(source, pack is not None, listing, output_dir, folder / f"{hd}x")
    left_out = [key for key in result["left_out"] if not key.startswith(HD_ART_TEXT_SET)] + text["left_out"]
    return {"scale": result["scale"], "pictures": result["pictures"] + text["pictures"], "left_out": left_out,
            "damaged": result["damaged"] + text["damaged"], "no_art": False}


def _install_text_art(source: Path, packed: bool, listing: dict, output_dir: Path, dest: Path) -> dict:
    """Render Unicode with In-Game Fonts' letter sheets' art (HD_ART_TEXT_SET), installed on their own (package_hd_art.install
    with a listing of only them in a folder of its own, or, `packed`, hd_art_pack.install with only them) for the sheets the modded folder holds, then added to
    `dest`'s index as "vf1text/<file name>" with their files beside the others'. None when Render Unicode with
    In-Game Fonts is off (no sheets there)."""
    entries = [e for e in listing.get("pictures", []) if e.get("source", "").startswith(HD_ART_TEXT_SET)]
    sheets = resolve_under(output_dir, HD_ART_TEXT_REL)
    extra = {e["source"]: sheets / e["source"].rsplit("/", 1)[-1] for e in entries}
    entries = [e for e in entries if extra[e["source"]].is_file()]
    if not entries:
        return {"pictures": 0, "left_out": [], "damaged": []}
    with tempfile.TemporaryDirectory(prefix="vf1-hd-text-") as temp:
        art, made = Path(temp) / "art", Path(temp) / "made"
        if packed:
            result = _hd_art_module("hd_art_pack").install(source, output_dir, made, extra,
                                                           only={e["source"] for e in entries})
        else:
            art.mkdir()
            for e in entries:
                for name in [e["file"]] + [part["file"] for part in e.get("parts", [])]:
                    if (source / name).is_file():
                        shutil.copyfile(source / name, art / name)
            (art / "listing.json").write_text(json.dumps(dict(listing, pictures=entries)), encoding="utf-8")
            result = _hd_art_module("package_hd_art").install(art, output_dir, made, extra)
        lines = []
        for line in (made / "index.txt").read_text(encoding="ascii").splitlines():
            cells = line.split("\t")
            if cells[0] == "P":
                cells[1] = HD_ART_TEXT_PREFIX + cells[1]
            lines.append("\t".join(cells))
        for path in made.iterdir():
            if path.name not in ("index.txt", "listing.json"):
                shutil.move(str(path), str(dest / path.name))
    if lines:
        with open(dest / "index.txt", "a", encoding="ascii", newline="\n") as index:
            index.write("\n".join(lines) + "\n")
    return {"pictures": result["pictures"], "left_out": result["left_out"], "damaged": result["damaged"]}


def sharp_picture_ini_payload(args: argparse.Namespace, effective: set[str], output_dir: Path,
                              settings_ini: bytes) -> bytes | None:
    """The "Sharp Picture.ini" this run writes (None: Sharp Full Screen Picture is off, so none). The style and the
    Strength are the ones chosen (--sharp-picture-style, --sharp-picture-strength), else the ones the modded folder
    already holds; the fit is settings.ini's."""
    if "SharpPicture" not in effective:
        return None
    old = resolve_under(output_dir, SHARP_PICTURE_INI_REL)
    old_data = old.read_bytes() if old.is_file() else None
    style = getattr(args, "sharp_picture_style", None)
    if style is None:
        style = sharp_picture_style(old_data)
    elif style not in SHARP_PICTURE_STYLES:
        raise PatchError(f"Sharp Full Screen Picture: the style must be one of {', '.join(SHARP_PICTURE_STYLES)}, "
                         f"not {style!r}. Nothing was written.")
    strength = getattr(args, "sharp_picture_strength", None)
    if strength is None:
        strength = sharp_picture_strength(old_data)
    elif picture_styles.strength_or_default(strength) != strength:
        raise PatchError(f"Sharp Full Screen Picture: the Strength must be 0 to 100 in steps of 5, not {strength!r}. "
                         "Nothing was written.")
    return sharp_picture_ini(style, sharp_picture_fit(settings_ini), strength, sharp_picture_hd_choice(args, old_data))


def sharp_picture_hd_choice(args: argparse.Namespace, old_data: bytes | None) -> int:
    """The HD Graphics scale this run writes: the one chosen (--sharp-picture-hd), else the one the modded folder's
    "Sharp Picture.ini" already holds; 0 (HD off, said in the log) while that scale's art is not all downloaded
    (hd_art_missing)."""
    hd = getattr(args, "sharp_picture_hd", None)
    if hd is None:
        hd = sharp_picture_hd(old_data)
    elif isinstance(hd, bool) or hd not in SHARP_PICTURE_HD_SCALES:
        raise PatchError(f"HD Graphics: the scale must be 0 (Disabled), 2 or 4, not {hd!r}. Nothing was written.")
    missing = hd_art_missing(hd) if hd else []
    if missing:
        emit_progress(args, hd_art_not_downloaded(hd, missing))
        return 0
    problem = hd_art_problem(hd)
    if problem:
        emit_progress(args, f"HD Graphics stays off: {problem}.")
        return 0
    return hd


# More Events' replacement chance (the owner, 2026-12-05: a slider, 30% by default and 50% in Owner's Defaults):
# vf1fun.dll reads settings.ini [MoreEvents] ReplacePercent, 0..100 (vf1_more_events.REPLACE_PERCENT_DEFAULT when
# missing).
MORE_EVENTS_REPLACE_COMMENT = ("; Written by the Virtual Families 1 Fun Patcher: More Events' replacement chance, the "
                               "percent of natural Random Events that become one of the added events (0..100, "
                               "steps of 5).")


def more_events_replace_percent(data: bytes | None) -> int:
    """The replacement chance a settings.ini holds (the default when it holds none or something unreadable)."""
    value = read_ini_section(data, vf1_more_events.REPLACE_SECTION).get(vf1_more_events.REPLACE_KEY)
    return vf1_more_events.replace_percent(value)


def with_more_events_replace_percent(data: bytes, percent: int | None) -> bytes:
    """settings.ini with More Events' replacement chance written (None: kept as it is)."""
    if percent is None:
        return data
    if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100 \
            or percent % vf1_more_events.REPLACE_PERCENT_STEP:
        raise PatchError("More Events: the replacement chance must be 0 to 100 in steps of 5. Nothing was written.")
    return render_ini_section(data, vf1_more_events.REPLACE_SECTION, {vf1_more_events.REPLACE_KEY: percent},
                              MORE_EVENTS_REPLACE_COMMENT)


def with_custom_events_natural(data: bytes, choice: str | None) -> bytes:
    """settings.ini with "My custom events also come by themselves" written ("on" / "off"; None: kept as it is)."""
    if choice is None:
        return data
    return render_ini_section(data, vf1_more_events.REPLACE_SECTION,
                              {vf1_more_events.CUSTOM_NATURAL_KEY: 1 if choice == "on" else 0},
                              MORE_EVENTS_REPLACE_COMMENT)


def read_ini_section(data: bytes | None, section: str) -> dict[str, str]:
    """The keys of one section, as GetPrivateProfileString would see them (first wins)."""
    if not data:
        return {}
    text, _ = _decode_ini(data)
    current = None
    values: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            current = stripped[1:stripped.index("]")].strip()
            continue
        if current is not None and current.casefold() == section.casefold() and "=" in stripped \
                and not stripped.startswith(";"):
            key, value = stripped.split("=", 1)
            values.setdefault(key.strip(), value.strip())
    return values


# ------------------------------------------------------------- install checks

def validate_vanilla_install(game_dir: Path) -> bytes:
    """Check the vanilla folder and return its executable's bytes."""
    if not game_dir.is_dir():
        raise PatchError(f"{INVALID_INSTALL_MESSAGE}\n\nDetails: the folder does not exist: {game_dir}")
    if is_recognized_modded_output_dir(game_dir):
        raise PatchError(
            f"{INVALID_INSTALL_MESSAGE}\n\nDetails: this folder holds an already-patched game; choose the original "
            "game folder, or leave the vanilla game folder empty to reconfigure this modded folder.")
    missing = [entry for entry in REQUIRED_INSTALL_ENTRIES if not (game_dir / entry).exists()]
    if missing:
        raise PatchError(f"{INVALID_INSTALL_MESSAGE}\n\nDetails: missing from {game_dir}: {', '.join(missing)}")
    data = (game_dir / VANILLA_EXE).read_bytes()
    state = executable_patch_state(data)
    if state != "vanilla":
        detail = ("this folder holds an already-patched game; choose the original game folder"
                  if state in ("current", "other_version") else
                  f"{VANILLA_EXE} is not the Virtual Families 1.01.00 executable (SHA-256 {sha256_bytes(data)})")
        raise PatchError(f"{INVALID_INSTALL_MESSAGE}\n\nDetails: {detail}")
    return data


def is_recognized_modded_output_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    return (path / DEFAULT_BACKUP_ROOT).is_dir() or (path / PATCHER_FOLDER).is_dir()


def check_output_dir_refresh_allowed(game_dir: Path, output_dir: Path) -> None:
    """Refuse an output folder the refresh must not touch.

    Runs BEFORE anything is written: once a backup folder exists inside it,
    any folder would look like a modded output folder, and the refresh would
    move the user's own files into a backup and delete them.
    """
    source_root = game_dir.resolve()
    output_root = output_dir.resolve()
    if output_root == source_root:
        raise PatchError("The modded output folder must be a separate folder, not the vanilla game folder.")
    if output_root in source_root.parents or source_root in output_root.parents:
        raise PatchError("Output directory must be a sibling or separate folder, not inside the vanilla game folder.")
    if output_root.exists() and not output_root.is_dir():
        raise PatchError(f"Output path is a file, not a folder: {output_root}")
    if output_root.exists() and any(output_root.iterdir()) and not is_recognized_modded_output_dir(output_root):
        raise PatchError(
            "Output directory already exists and is not recognized as a Virtual Families modded output folder: "
            f"{output_root}")


def _real_path(path: Path) -> Path:
    """`path` with every link resolved (realpath on its long form), as an ordinary path."""
    return lp.plain_path(os.path.realpath(long_path(path)))


def _real_folder(path: Path) -> str:
    """`path` with every link resolved, for a case-insensitive comparison."""
    return os.path.normcase(os.fspath(_real_path(path))).rstrip("\\/")


def _inside_or_same(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + os.sep)


def refuse_looping_links(source_folder: Path, output_folder: Path | None = None) -> list[tuple[Path, Path]]:
    """The game folder is copied THROUGH its links (a junction or symbolic link is copied as the folder or file it
    points to, as the Virtual Villagers patcher's copy does: src/vv_fun_patcher.py _refuse_looping_links), but never
    through one that points back at a folder the copy is already inside -- the game folder itself, a folder holding
    it, or (inside a linked folder) the linked folder or one holding it: copying that would never end.  Nor through
    one to the modded output folder (``output_folder``), a folder holding it or one inside it, whose copy would read
    what it writes, nor through one to a place that is not there, whose files would be missing from the copy.  The
    links are found without following any (vf1_long_paths.walk), and each linked folder is checked the same way
    before it is counted on, so this check cannot loop itself.  The game folder's own .vf1_patch_backups is never
    copied, so nothing in it (nor the folder itself, if it is a link) is checked or followed.  Returns each link the
    copy goes through, with the place it points to, for the Run Log."""
    output = None if output_folder is None else _real_folder(Path(output_folder))
    followed: list[tuple[Path, Path]] = []

    def check(folder: Path, inside: list[str], top: bool = False) -> None:
        found: list[Path] = []
        for here, folders, _files in lp.walk(folder, found):
            if top and here == folder:
                folders[:] = [name for name in folders if name != DEFAULT_BACKUP_ROOT]
        if top:                                 # the backups are never copied (vanilla_rel_files): never looked at
            found = [link for link in found if link != folder / DEFAULT_BACKUP_ROOT]
        for link in sorted(found, key=lambda path: str(path).casefold()):
            target = _real_path(link)
            real = _real_folder(link)
            if any(_inside_or_same(place, real) for place in inside + [_real_folder(link.parent)]):
                raise PatchError(
                    f"The game folder could not be copied: {link} is a link (a junction or symbolic link) to "
                    f"{target}, a folder the copy would already be inside, so the copy would never end. Nothing "
                    "was copied. Remove that link and patch again (removing a link does not delete what it "
                    "points to)."
                )
            if output is not None and (_inside_or_same(output, real) or _inside_or_same(real, output)):
                raise PatchError(
                    f"The game folder could not be copied: {link} is a link (a junction or symbolic link) to "
                    f"{target}, the modded output folder or a folder holding it or inside it, so the copy would "
                    "read what it writes. Nothing was copied. Remove that link and patch again (removing a link "
                    "does not delete what it points to)."
                )
            if not os.path.exists(long_path(link)):
                raise PatchError(
                    f"The game folder could not be copied: {link} is a link (a junction or symbolic link) to "
                    f"{target}, which is not there, so its files would be missing from the copy. Nothing was "
                    "copied. Put back what it points to, or remove that link, and patch again."
                )
            followed.append((lp.plain_path(link), target))
            check(target, inside + [real])

    check(Path(source_folder), [_real_folder(Path(source_folder))], top=True)
    return followed


def game_folder_entries(source_folder: Path) -> list[Path]:
    """Every folder and file under the game folder (``source_folder``, a long path), THROUGH its links: a linked
    folder's files are listed as the game folder's own, under the link's name, and a link to a file as the file.
    refuse_looping_links must have passed first, so none of them loops.  The game folder's own .vf1_patch_backups is
    never copied, so it is not entered (nor any link in it followed)."""
    found: list[Path] = []
    for here, folders, files in os.walk(source_folder, followlinks=True):
        if Path(here) == Path(source_folder):
            folders[:] = [name for name in folders if name != DEFAULT_BACKUP_ROOT]
            files = [name for name in files if name != DEFAULT_BACKUP_ROOT]
        found.extend(Path(here) / name for name in folders + files)
    return found


def vanilla_rel_files(game_dir: Path, output_dir: Path | None = None) -> list[str]:
    """Every file of the vanilla folder the modded copy gets, except the executable: through its links, never one
    that loops or leads to the output folder (refuse_looping_links)."""
    refuse_looping_links(game_dir, output_dir)
    root = long_path(game_dir)
    files = []
    for source in sorted(game_folder_entries(root)):
        rel = source.relative_to(root)
        if rel.parts[0] == DEFAULT_BACKUP_ROOT:
            continue
        if source.is_file() and not (len(rel.parts) == 1 and rel.name.lower() == VANILLA_EXE.lower()):
            files.append(rel.as_posix())
    return files


def existing_output_files(output_dir: Path) -> list[str]:
    if not output_dir.is_dir():
        return []
    files = []
    for existing in sorted(lp.rglob(output_dir, "*")):       # never into a link (vf1_long_paths.walk)
        rel = existing.relative_to(output_dir)
        if rel.parts[0] == DEFAULT_BACKUP_ROOT or not existing.is_file():
            continue
        files.append(rel.as_posix())
    return files


def prepare_output_dir(game_dir: Path, output_dir: Path, args: argparse.Namespace) -> int:
    """Empty the output folder (except backups) and copy the vanilla files in. Returns the file count."""
    check_output_dir_refresh_allowed(game_dir, output_dir)
    # Before the refresh empties anything: a link inside the game folder is copied through, but never one back to
    # it (refuse_looping_links), and each one followed is named in the Run Log.
    for link, target in refuse_looping_links(game_dir, output_dir):
        emit_progress(args, f"Copying through a link: {link} is a link (a junction or symbolic link) to {target}; "
                            "what it points to is copied into the modded folder as real files, and nothing is "
                            "written there.")
    if output_dir.exists() and any(child.name != DEFAULT_BACKUP_ROOT for child in output_dir.iterdir()):
        emit_progress(args, f"Refreshing modded output folder from vanilla install: {output_dir}")
        for child in output_dir.iterdir():
            if child.name == DEFAULT_BACKUP_ROOT:
                continue
            remove_output_entry(child)
    elif output_dir.exists():
        emit_progress(args, f"Refreshing empty modded output folder from vanilla install: {output_dir}")
    else:
        emit_progress(args, f"Creating modded output folder: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for rel in vanilla_rel_files(game_dir, output_dir):
        target = output_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(game_dir / rel, target)
        # copy2 carries a read-only attribute over from the vanilla file, and
        # the next refresh or reconfigure could then not replace it.
        make_writable(target)
        count += 1
    return count


def find_modded_executable(output_dir: Path, preferred: str) -> tuple[Path, str]:
    """The patched executable in an existing modded folder, and its patch state."""
    candidates = [p for p in output_dir.glob("*.exe") if p.is_file() and p.name.lower() != "uninst.exe"]
    candidates.sort(key=lambda p: (p.name.lower() != preferred.lower(), p.name.lower()))
    other = None
    for path in candidates:
        state = executable_patch_state(path.read_bytes())
        if state == "current":
            return path, state
        if state == "other_version" and other is None:
            other = path
    if other is not None:
        return other, "other_version"
    raise PatchError(f"No executable patched by the Virtual Families 1 Fun Patcher was found in {output_dir}.")


# --------------------------------------------------------------------- backups

def backup_slug(manifest_path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", manifest_path.stem).strip("._") or "vf1_patch"
    return f"{_dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{stem}"


def choose_backup_dir(args: argparse.Namespace, output_dir: Path, manifest_path: Path) -> Path:
    if getattr(args, "backup_dir", None):
        chosen = long_path(args.backup_dir).resolve()
        return chosen / backup_slug(manifest_path) if chosen.is_dir() else chosen
    return output_dir / DEFAULT_BACKUP_ROOT / backup_slug(manifest_path)


def create_backup(output_dir: Path, backup_dir: Path, targets: dict[str, bool], source_game_dir: Path | None,
                  manifest_path: Path) -> dict[str, Any]:
    """Copy every file the run will replace or delete; record the ones it will create.

    targets: {path relative to the output folder: whether it exists now}.
    Restoring writes back the copies and deletes the files recorded as new.
    """
    backup_dir.mkdir(parents=True, exist_ok=False)
    files = []
    for rel_path in sorted(targets, key=path_key):
        existed = targets[rel_path]
        row: dict[str, Any] = {"file_path": rel_path, "existed": existed}
        if existed:
            source = resolve_under(output_dir, rel_path)
            if not source.is_file():
                raise PatchError(f"Backup target file does not exist: {rel_path}")
            backup_rel = f"files/{rel_path}"
            destination = resolve_under(backup_dir, backup_rel, "backup directory")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            make_writable(destination)
            backup_sha = sha256_file(destination)
            source_sha = sha256_file(source)
            if backup_sha != source_sha:
                raise PatchError(f"Backup verification failed for {rel_path}: source {source_sha}, backup {backup_sha}")
            row.update({"backup_path": backup_rel, "sha256": source_sha, "size": source.stat().st_size})
        files.append(row)
    manifest = {
        "backup_created_utc": utc_now(),
        "game_dir": str(output_dir.resolve()),
        "source_game_dir": None if source_game_dir is None else str(source_game_dir.resolve()),
        "source_manifest": str(manifest_path.resolve()),
        "files": files,
    }
    write_json(backup_dir / BACKUP_MANIFEST, manifest)
    return manifest


# ----------------------------------------------------------------------- apply

def _planned_writes(settings: dict[str, PatchSetting], effective: set[str], manifest_path: Path,
                    pins: dict[str, dict[str, Any]], dll: tuple[Path, bool]) -> tuple[dict[str, bytes], list[str]]:
    """({target: bytes} for the DLL and every active setting's files, [targets of inactive settings' files])."""
    dll_path, dll_pinned = dll
    writes = {DLL_REL: read_payload(dll_path, DLL_NAME, pins, dll_pinned)}
    # The save folder companion ships with every patch (it is started only when a folder is picked).
    source, pinned = payload_dir(manifest_path) / SAVE_FOLDER_DLL, True
    if not source.is_file():
        # Running from a source checkout: native\\build_save_folder.bat writes build\\VF1 Save Folder.dll.
        checkout = manifest_path.parent.parent / "build" / SAVE_FOLDER_DLL
        if checkout.is_file():
            source, pinned = checkout, False
    writes[SAVE_FOLDER_DLL_REL] = read_payload(source, SAVE_FOLDER_DLL, pins, pinned)
    removes = []
    for setting in settings.values():
        for f in setting.files:
            if setting.id in effective:
                source = resolve_under(payload_dir(manifest_path), f.source, "payload folder")
                pinned = True
                if not source.is_file() and f.source.lower().endswith(".dll"):
                    # Running from a source checkout: native\build_kids.bat (and the like) write build\<name>.dll,
                    # exactly as vf1fun.dll is found there (resolve_dll_source).
                    checkout = manifest_path.parent.parent / "build" / f.source
                    if checkout.is_file():
                        source, pinned = checkout, False
                writes[f.target] = read_payload(source, f.source, pins, pinned)
            elif not f.replaces:
                removes.append(f.target)  # a replaced game file is put back from its saved original instead
    return writes, removes


def _chosen_font_file(output_dir: Path) -> tuple[str, bytes] | None:
    """The Unicode Font tool's own font file in the modded folder: (its path there, its bytes), or None. settings.ini
    [UnicodeFont] File= names it, a plain file name (vf1_unicode_font.write_choice)."""
    ini = output_dir / SETTINGS_REL
    name = read_ini_section(ini.read_bytes() if ini.is_file() else None, "UnicodeFont").get("File", "")
    if not name or name in (".", "..") or name != Path(name).name:
        return None
    rel = f"{PATCHER_FOLDER}/Unicode Font/{name}"
    path = resolve_under(output_dir, rel)
    return (rel, path.read_bytes()) if path.is_file() else None


def apply_manifest(args: argparse.Namespace) -> int:
    """Build a modded folder from the vanilla folder, or reconfigure an existing one.

    With --game-dir: validate the vanilla folder, back up the existing modded
    folder (if any), rebuild it from vanilla, write the patched executable
    under its modded name, install vf1fun.dll and write settings.ini.
    With only --output-dir: an existing modded folder is reconfigured in
    place -- settings.ini is rewritten and setting files added or removed.
    """
    requested_game_dir = long_path(args.game_dir).resolve() if getattr(args, "game_dir", None) else None
    requested_output_dir = long_path(args.output_dir).resolve() if getattr(args, "output_dir", None) else None
    exe_arg = getattr(args, "exe", None)
    if exe_arg:
        # Apply_Patcher.bat passes the executable the player dragged in: the
        # vanilla one builds a modded folder next to it; a modded one in a
        # modded folder reconfigures that folder.
        exe_path = long_path(exe_arg).resolve()
        if exe_path.suffix.lower() != ".exe" or not exe_path.is_file():
            raise PatchError(f"--exe must point to the Virtual Families executable, got {shown_path(exe_path)!r}.")
        if requested_game_dir is not None and requested_game_dir != exe_path.parent:
            raise PatchError("--game-dir and --exe disagree; use the EXE's folder or omit --game-dir.")
        if (requested_game_dir is None and requested_output_dir is None
                and is_recognized_modded_output_dir(exe_path.parent)
                and executable_patch_state(exe_path.read_bytes()) != "vanilla"):
            requested_output_dir = exe_path.parent
        else:
            requested_game_dir = exe_path.parent
    if requested_game_dir is None and requested_output_dir is None:
        raise PatchError("Either --game-dir (the vanilla game folder) or --output-dir (an existing modded folder) is required.")
    reconfigure_output = requested_game_dir is None
    setattr(args, "reconfigure_output", reconfigure_output)
    manifest_path = long_path(getattr(args, "manifest", None) or DEFAULT_MANIFEST).resolve()
    dry_run = bool(getattr(args, "dry_run", False))
    process_log: list[dict[str, Any]] = []
    backup_dir: Path | None = None
    backup_manifest = None
    settings: dict[str, PatchSetting] = {}
    selected: set[str] = set()
    game_dir = requested_game_dir
    output_dir = requested_output_dir
    held_pictures: dict[str, bytes] = {}   # the player's own pictures, held while patching (vf1_my_pictures)
    try:
        emit_progress(args, f"Loading manifest: {manifest_path}")
        manifest = read_json(manifest_path)
        settings = manifest_settings(manifest)
        selected = resolve_enabled_settings(settings, args)
        report = effective_settings_report(settings, selected)
        effective = set(report["enabled"])
        picture_fit = picture_size_fit(args, settings, selected, report)
        pins = manifest_payload_pins(manifest)
        exe_name = validate_exe_name(args.exe_name) if getattr(args, "exe_name", None) else manifest_output_exe_name(manifest)
        dll = resolve_dll_source(args, manifest_path)
        emit_progress(args, f"Checking payload: {dll[0]}")
        writes, removes = _planned_writes(settings, effective, manifest_path, pins, dll)
        emit_progress(args, "Payload files check out.")
        ini_values = {setting_id: int(setting_id in effective) for setting_id in settings}
        slider_numbers: dict[str, int | float] | None = None
        copied_count = 0
        actions: dict[str, str] = {}

        if reconfigure_output:
            assert output_dir is not None
            emit_progress(args, f"Reconfiguring existing modded output folder: {output_dir}")
            if not output_dir.is_dir():
                raise PatchError(f"Modded output folder does not exist: {output_dir}")
            if not is_recognized_modded_output_dir(output_dir):
                raise PatchError(
                    "Output-only reconfiguration requires an existing Virtual Families modded output folder. "
                    f"This folder was not recognized as modded: {output_dir}")
            exe_path, state = find_modded_executable(output_dir, exe_name)
            if state != "current":
                raise PatchError(
                    f"{exe_path.name} was patched by a different version of this patcher. Choose your vanilla "
                    "Virtual Families folder too, so the modded folder can be rebuilt from it.")
            exe_name = exe_path.name
            log_process_event(process_log, phase="validate", kind="modded_exe", status="success",
                              file_path=exe_name, note="patched by this patcher's loader")
            emit_progress(args, f"Modded executable verified: {exe_name}")
            program = PE(exe_path.read_bytes())             # patched before the 4 GB mark was added: gets it now
            program.allow_4gb()
            writes[exe_name] = bytes(program.data)
            held_pictures = _hold_my_pictures(args, output_dir, dry_run, process_log)
            for setting in settings.values():
                for f in setting.files:
                    if not f.replaces:
                        continue
                    store = original_store_rel(f.target)
                    store_path = resolve_under(output_dir, store)
                    target_path = resolve_under(output_dir, f.target)
                    if setting.id in effective:
                        if not store_path.is_file():
                            current = target_path.read_bytes() if target_path.is_file() else None
                            if current is None or current == writes.get(f.target):
                                raise PatchError(
                                    f"{setting.label}: the original {f.target} is not saved in this modded folder. "
                                    "Choose your vanilla Virtual Families folder too, so it can be rebuilt from it.")
                            writes[store] = current
                    elif store_path.is_file():
                        writes[f.target] = store_path.read_bytes()
                        removes.append(store)
            ini_path = output_dir / SETTINGS_REL
            old_ini = ini_path.read_bytes() if ini_path.is_file() else None
            slider_numbers = slider_choices(args, old_ini)
            content_filters = content_filter_choices(args, old_ini)
            writes[SETTINGS_REL] = with_custom_events_natural(with_more_events_replace_percent(
                with_check_logs(with_sharp_picture_fit(with_skin_tone_preference(render_ini_section(
                render_patcher_settings_ini(old_ini, ini_values, vf1_sliders.ini_values(slider_numbers)),
                vf1_custom_events.FILTERS_SECTION,
                vf1_custom_events.filters_ini_values(content_filters, "ContentNotes" in effective),
                CONTENT_FILTERS_COMMENT), getattr(args, "skin_tone_preference", None),
                getattr(args, "skin_tone_random_inheritance", None), getattr(args, "skin_tone_twins", None)),
                picture_fit), getattr(args, "check_logs_automatically", None)), getattr(args, "more_events_replace_percent", None)),
                getattr(args, "custom_events_natural", None))
            sharp_ini = sharp_picture_ini_payload(args, effective, output_dir, writes[SETTINGS_REL])
            if sharp_ini is not None:
                writes[SHARP_PICTURE_INI_REL] = sharp_ini
            else:
                removes.append(SHARP_PICTURE_INI_REL)
            if "CustomEvents" in effective:
                writes[CUSTOM_EVENTS_REL], custom_report = custom_events_payload(args, effective, content_filters)
                for line in custom_report:
                    emit_progress(args, f"Custom Events: {line}")
            else:
                removes.append(CUSTOM_EVENTS_REL)
            custom_kinds = vf1_custom_stuff.setting_kinds(effective)
            if custom_kinds:
                writes.update(vf1_custom_stuff.planned_files(output_dir, kinds=custom_kinds))
            for rel, data in list(writes.items()):
                target = resolve_under(output_dir, rel)
                if target.is_file() and target.read_bytes() == data:
                    del writes[rel]
                    actions[rel] = "up_to_date"
                else:
                    actions[rel] = "replaced" if target.is_file() else "added"
            removes = [rel for rel in removes if resolve_under(output_dir, rel).is_file()]
            for rel in removes:
                actions[rel] = "removed"
            targets = {rel: resolve_under(output_dir, rel).is_file() for rel in [*writes, *removes]}
            check_game_path_lengths(output_dir, list(writes))
        else:
            assert game_dir is not None
            emit_progress(args, f"Validating vanilla game folder: {game_dir}")
            vanilla = validate_vanilla_install(game_dir)
            log_process_event(process_log, phase="validate", kind="vanilla_install", status="success",
                              file_path=VANILLA_EXE, sha256=VANILLA_SHA256)
            patched = patch_executable(vanilla)
            log_process_event(process_log, phase="validate", kind="exe_patch", status="success",
                              file_path=VANILLA_EXE, output_file_path=exe_name, sha256=sha256_bytes(patched))
            emit_progress(args, f"{VANILLA_EXE} is the vanilla 1.01.00 executable; the patch fits.")
            output_dir = output_dir or resolve_apply_output_dir(args, game_dir, manifest)
            check_output_dir_refresh_allowed(game_dir, output_dir)
            held_pictures = _hold_my_pictures(args, output_dir, dry_run, process_log)
            old_ini_path = output_dir / SETTINGS_REL
            old_ini = old_ini_path.read_bytes() if old_ini_path.is_file() else None
            # The player's save folder choice is theirs: a rebuild writes it back as it was (with none, there is none).
            old_choice_path = output_dir / SAVE_FOLDER_CHOICE_REL
            if old_choice_path.is_file():
                writes[SAVE_FOLDER_CHOICE_REL] = old_choice_path.read_bytes()
            # So is the font file they picked in Unicode Font (settings.ini keeps naming it).
            font = _chosen_font_file(output_dir)
            if font is not None:
                writes[font[0]] = font[1]
            # And its logs, as they were: everything is logged, and a rebuild must not lose what was.
            for log_rel in (SAVE_FOLDER_SWITCH_LOG_REL, SAVE_FOLDER_LOG_REL):
                old_log_path = output_dir / log_rel
                if old_log_path.is_file():
                    writes[log_rel] = old_log_path.read_bytes()
            # Keep what the DLL remembers between sessions ([Cheats]) across a rebuild.
            slider_numbers = slider_choices(args, old_ini)
            content_filters = content_filter_choices(args, old_ini)
            writes[SETTINGS_REL] = with_custom_events_natural(with_more_events_replace_percent(
                with_check_logs(with_sharp_picture_fit(with_skin_tone_preference(render_ini_section(
                render_patcher_settings_ini(old_ini, ini_values, vf1_sliders.ini_values(slider_numbers)),
                vf1_custom_events.FILTERS_SECTION,
                vf1_custom_events.filters_ini_values(content_filters, "ContentNotes" in effective),
                CONTENT_FILTERS_COMMENT), getattr(args, "skin_tone_preference", None),
                getattr(args, "skin_tone_random_inheritance", None), getattr(args, "skin_tone_twins", None)),
                picture_fit), getattr(args, "check_logs_automatically", None)), getattr(args, "more_events_replace_percent", None)),
                getattr(args, "custom_events_natural", None))
            sharp_ini = sharp_picture_ini_payload(args, effective, output_dir, writes[SETTINGS_REL])
            if sharp_ini is not None:
                writes[SHARP_PICTURE_INI_REL] = sharp_ini
            else:
                removes.append(SHARP_PICTURE_INI_REL)
            if "CustomEvents" in effective:
                writes[CUSTOM_EVENTS_REL], custom_report = custom_events_payload(args, effective, content_filters)
                for line in custom_report:
                    emit_progress(args, f"Custom Events: {line}")
            else:
                removes.append(CUSTOM_EVENTS_REL)
            custom_kinds = vf1_custom_stuff.setting_kinds(effective)
            if custom_kinds:
                writes.update(vf1_custom_stuff.planned_files(output_dir, kinds=custom_kinds))
            writes[exe_name] = patched
            for setting in settings.values():
                for f in setting.files:
                    if f.replaces and setting.id in effective:
                        original = resolve_under(game_dir, f.target)
                        if not original.is_file():
                            raise PatchError(f"{setting.label} replaces {f.target}, which is not in the vanilla folder.")
                        writes[original_store_rel(f.target)] = original.read_bytes()
            removes = []
            for rel in writes:
                actions[rel] = "added"
            existing = existing_output_files(output_dir)
            existing_keys = {path_key(rel) for rel in existing}
            targets = {rel: True for rel in existing}
            vanilla_files = vanilla_rel_files(game_dir, output_dir)
            for rel in [*vanilla_files, *writes]:
                if path_key(rel) not in existing_keys:
                    targets[rel] = False
            check_game_path_lengths(output_dir, [*vanilla_files, *writes])

        if not dry_run:
            assert output_dir is not None
            backup_dir = choose_backup_dir(args, output_dir, manifest_path)
            if held_pictures:
                # The held pictures' record and copies (vf1_my_pictures) go into the backup too, so Restore
                # Backup puts back a complete state.
                import vf1_my_pictures
                for rel in vf1_my_pictures.record_paths(output_dir, list(held_pictures)):
                    targets.setdefault(rel, True)
            emit_progress(args, f"Creating backup: {backup_dir}")
            backup_manifest = create_backup(output_dir, backup_dir, targets, game_dir, manifest_path)
            vf1_custom_stuff.adopt_names([output_dir])      # before a rebuild clears the folder
            if not reconfigure_output:
                assert game_dir is not None
                copied_count = prepare_output_dir(game_dir, output_dir, args)
                log_process_event(process_log, phase="apply", kind="copy_vanilla", status="success",
                                  file_count=copied_count)
                emit_progress(args, f"Copied {copied_count} vanilla file(s).")
            for rel, data in writes.items():
                atomic_write(resolve_under(output_dir, rel), data)
                log_process_event(process_log, phase="apply", kind="write", status="success", file_path=rel,
                                  action=actions.get(rel, "written"), sha256=sha256_bytes(data), size=len(data))
                emit_progress(args, f"Wrote {rel}")
            for rel in removes:
                target = resolve_under(output_dir, rel)
                if target.is_file():
                    make_writable(target)
                    target.unlink()
                log_process_event(process_log, phase="apply", kind="remove", status="success", file_path=rel)
                emit_progress(args, f"Removed {rel}")
            _return_my_pictures(args, output_dir, held_pictures, process_log)
            held_pictures = {}
            # HD Graphics' art, for the scale "Sharp Picture.ini" now holds (none when it is Disabled or the filter's
            # DLL is not installed): checked against the files this modded folder now has.
            sharp_ini_path = resolve_under(output_dir, SHARP_PICTURE_INI_REL)
            hd_scale = sharp_picture_hd(sharp_ini_path.read_bytes()) if sharp_ini_path.is_file() else 0
            if hd_scale and hd_art_pack_file(hd_scale):
                emit_progress(args, f"HD Graphics: unpacking the {hd_scale}x art. This can take a few minutes...")
            hd_art = install_hd_art(output_dir, hd_scale)
            log_process_event(process_log, phase="apply", kind="hd_art", status="success", file_path=HD_ART_REL,
                              **hd_art)
            if hd_art["scale"]:
                emit_progress(args, f"HD Graphics: {hd_art['pictures']} HD picture(s) installed for "
                                    f"{hd_art['scale']}x ({len(hd_art['left_out'])} left as the game's own).")
            elif hd_art["no_art"]:
                emit_progress(args, "HD Graphics: this patcher has no HD art for that scale; the game's own art is "
                                    "drawn on the graphics card.")
            for problem in hd_art["damaged"]:
                emit_progress(args, f"HD Graphics: {problem}")

        written_files = [
            {"file_path": rel, "action": actions.get(rel, "written"), "sha256": sha256_bytes(data), "size": len(data)}
            for rel, data in sorted(writes.items(), key=lambda item: path_key(item[0]))
        ]
        unchanged_files = sorted((rel for rel, action in actions.items() if action == "up_to_date"), key=path_key)
        removed_files = sorted(removes, key=path_key)
        save_dir = save_dir_for_exe(exe_name, output_dir)
        import vf1_save_folder      # the save folder's name: the exe's name cut at its first dot, as the game
        mode = "existing_modded_output" if reconfigure_output else "vanilla_to_modded_output"
        settings_section = settings_log(settings, selected, report)
        summary = {
            "game_dir": "" if game_dir is None else str(game_dir),
            "output_dir": str(output_dir),
            "mode": mode,
            "modded_exe_name": exe_name,
            "modded_save_folder_name": vf1_save_folder.exe_stem(exe_name),
            "modded_save_dir": str(save_dir),
            "enabled_settings": sorted(effective),
            "settings": settings_section,
            "settings_ini": dict(ini_values),
            # The Difficulty Sliders whose rows are on, with their numbers (vf1_sliders.py).
            "difficulty_sliders": {sl.setting_id: slider_numbers[sl.key] for sl in vf1_sliders.SLIDERS
                                   if slider_numbers is not None and sl.setting_id in effective},
            "written_files": written_files,
            "removed_files": removed_files,
            "unchanged_files": unchanged_files,
            "vanilla_files_copied": copied_count,
            "backup_dir": None if backup_dir is None else str(backup_dir),
            "dry_run": dry_run,
        }
        log = {
            "action": "apply",
            "status": "success",
            "timestamp_utc": utc_now(),
            "manifest": str(manifest_path),
            "manifest_name": manifest.get("name"),
            "version": manifest.get("version"),
            "backup_manifest": backup_manifest,
            "process_log": process_log,
            **summary,
        }
        if getattr(args, "log", None):
            log_path = long_path(args.log).resolve()
        elif backup_dir:
            log_path = backup_dir / "patch_log.json"
        else:
            log_path = manifest_path.with_name("patch_dry_run_log.json")
        write_json(log_path, log)
        setattr(args, "last_apply_log_path", shown_path(log_path))
        setattr(args, "last_apply_summary", _shown({"log_path": str(log_path), **summary}))

        if settings:
            inactive = report["inactive"]
            print("Enabled settings: " + (", ".join(sorted(effective)) if effective else "(none)"))
            disabled = sorted(set(settings) - effective - set(inactive))
            print("Disabled settings: " + (", ".join(disabled) if disabled else "(none)"))
            if inactive:
                print("Selected but inactive settings: "
                      + "; ".join(f"{sid} ({reason})" for sid, reason in sorted(inactive.items())))
        print(f"Validated {len(writes)} file(s) to write and {len(removed_files)} to remove.")
        if dry_run:
            print(f"Dry run complete. Nothing was written to the game folders. Log: {shown_path(log_path)}")
        else:
            if "Translations" in effective:
                # The language chosen in the Translations window (Tools tab) goes into the new copy too.
                try:
                    import vf1_translations
                    vf1_translations.write_choice_into(Path(shown_path(output_dir)), "vf1")
                except Exception:  # noqa: BLE001 -- the game then starts in English; the patch itself is done
                    pass
            print(f"Patched files successfully. Modded folder: {shown_path(output_dir)}")
            print(f"Play: {shown_path(Path(str(output_dir)) / exe_name)}")
            print(f"Backup: {shown_path(str(backup_dir))}")
            print(f"Patch log: {shown_path(log_path)}")
        return 0
    except (PatchError, OSError) as exc:
        if held_pictures and not dry_run:
            # The patch did not finish: the player's own pictures go back in, as they were.
            try:
                _return_my_pictures(args, output_dir, held_pictures, process_log)
            except Exception:  # noqa: BLE001 -- they stay in the patcher's My Pictures; the tab installs them again
                pass
        if getattr(args, "log", None):
            failure_log_path = long_path(args.log).resolve()
        elif backup_dir and backup_dir.is_dir():
            failure_log_path = backup_dir / "patch_error_log.json"
        else:
            failure_log_path = manifest_path.with_name("patch_error_log.json")
        error_text = str(exc) if isinstance(exc, PatchError) else f"File operation failed: {exc}"
        failure_log = {
            "action": "apply",
            "dry_run": dry_run,
            "status": "failure",
            "timestamp_utc": utc_now(),
            "game_dir": None if game_dir is None else str(game_dir),
            "output_dir": None if output_dir is None else str(output_dir),
            "manifest": str(manifest_path),
            "backup_dir": None if backup_dir is None else str(backup_dir),
            "settings": settings_log(settings, selected) if settings else None,
            "error": error_text,
            "process_log": process_log,
        }
        try:
            write_json(failure_log_path, failure_log)
            emit_progress(args, f"Patch failed. Failure log: {failure_log_path}")
        except OSError as log_exc:
            emit_progress(args, f"Patch failed. Could not write failure log {failure_log_path}: {log_exc}")
        if backup_dir is not None and backup_manifest is not None:
            emit_progress(args, f"The folder can be put back with Restore Backup: {backup_dir}")
        if isinstance(exc, PatchError):
            raise
        raise PatchError(error_text) from exc


def _hold_my_pictures(args: argparse.Namespace, output_dir: Path | None, dry_run: bool,
                      process_log: list[dict[str, Any]]) -> dict[str, bytes]:
    """Before planning: the game's own pictures go back where Picture Studio's My pictures tab put the
    player's (vf1_my_pictures), so the patcher sees exactly the files it wrote. Returns those slots."""
    import vf1_my_pictures
    held = vf1_my_pictures.hold_for_patching(output_dir, dry_run)
    if held:
        log_process_event(process_log, phase="apply", kind="my_pictures", status="success", action="put_back",
                          file_count=len(held))
        emit_progress(args, f"Put the game's pictures back under your {len(held)} picture(s) for now.")
    return held


def _return_my_pictures(args: argparse.Namespace, output_dir: Path | None, held: dict[str, bytes],
                        process_log: list[dict[str, Any]]) -> None:
    """After patching: the player's own pictures go back into the same slots."""
    if not held:
        return
    import vf1_my_pictures
    library = getattr(args, "my_pictures_dir", None)
    result = vf1_my_pictures.after_patching(output_dir, held, Path(library) if library else None)
    for rel in result.done:
        log_process_event(process_log, phase="apply", kind="my_pictures", status="success", action="installed",
                          file_path=rel)
    for rel, why in result.skipped:
        log_process_event(process_log, phase="apply", kind="my_pictures", status="skipped", file_path=rel,
                          note=why)
        emit_progress(args, f"Your picture for {rel} was not put back in: {why}")
    emit_progress(args, f"Put your own picture(s) back in: {len(result.done)}.")


def list_manifest_settings(args: argparse.Namespace) -> int:
    manifest_path = long_path(getattr(args, "manifest", None) or DEFAULT_MANIFEST).resolve()
    settings = manifest_settings(read_json(manifest_path))
    defaults = {setting_id for setting_id, setting in settings.items() if setting.default}
    if getattr(args, "json", None):
        write_json(Path(args.json), {"manifest": str(manifest_path), "settings": settings_log(settings, defaults)})
        print(f"Settings JSON written: {Path(args.json).resolve()}")
        return 0
    if not settings:
        print("This manifest does not declare toggleable settings.")
        return 0
    for setting in settings.values():
        state = "default on" if setting.default else "default off"
        line = f"{setting.id} [{state}] - {setting.label}"
        if setting.description:
            line += f": {setting.description}"
        line += requires_note(setting.requires, settings).replace("**", "")
        line += excludes_note(setting, settings).replace("**", "")
        print(line)
    return 0


def _restore_hd_art(args: argparse.Namespace, game_dir: Path) -> None:
    """After Restore Backup: HD Graphics' art for the scale the restored "Sharp Picture.ini" holds, made again from the
    patcher's own art as every run makes it (apply_manifest; the art is not in a reconfiguration's backup), and the
    art of any other scale removed. The files are restored by now, so a problem here is only said."""
    ini = resolve_under(game_dir, SHARP_PICTURE_INI_REL)
    scale = sharp_picture_hd(ini.read_bytes()) if ini.is_file() else 0
    folder = resolve_under(game_dir, HD_ART_REL)
    if not scale and not folder.is_dir():
        return
    try:
        problem = ""
        if scale and hd_art_missing(scale):
            problem = hd_art_not_downloaded(scale, hd_art_missing(scale))
        elif scale and hd_art_problem(scale):
            problem = hd_art_problem(scale)
        elif scale and not hd_art_pack_file(scale) and hd_art_source(scale) is None:
            problem = f"this patcher has no {scale}x HD art"
        if problem:
            for k in (2, 4):
                if k != scale and (folder / f"{k}x").is_dir():
                    lp.remove_tree(folder / f"{k}x")
            if not (folder / f"{scale}x" / "index.txt").is_file():
                emit_progress(args, f"HD Graphics: the {scale}x art was not put back: {problem}")
            return
        if scale:
            emit_progress(args, f"HD Graphics: putting the {scale}x art back. This can take a few minutes...")
        install_hd_art(game_dir, scale)
    except Exception as exc:  # noqa: BLE001 -- the restore itself is done
        emit_progress(args, f"HD Graphics: the art could not be put back ({exc}). Patch again to install it.")


def restore_backup(args: argparse.Namespace) -> int:
    backup_dir = long_path(args.backup_dir).resolve()
    backup_manifest_path = backup_dir / BACKUP_MANIFEST
    if not backup_manifest_path.is_file():
        raise PatchError(f"Backup manifest not found: {backup_manifest_path}")
    backup_manifest = read_json(backup_manifest_path)
    recorded = backup_manifest.get("game_dir")
    recorded_dir = long_path(str(recorded)).resolve() if recorded else None
    if getattr(args, "game_dir", None):
        game_dir = long_path(args.game_dir).resolve()
        if (recorded_dir is not None
                and os.path.normcase(str(game_dir)) != os.path.normcase(str(recorded_dir))
                and not getattr(args, "force_game_dir", False)):
            raise PatchError(
                "This backup was taken from a different folder and would overwrite or delete files "
                f"in {game_dir}. It belongs to: {recorded_dir}. Omit the destination to restore it there, "
                "or pass --force-game-dir to restore it elsewhere anyway.")
    elif recorded_dir is not None:
        game_dir = recorded_dir
    else:
        raise PatchError("Backup manifest does not record the folder it was taken from; pass --game-dir.")
    if not game_dir.is_dir():
        raise PatchError(f"Game directory does not exist: {game_dir}")
    source = backup_manifest.get("source_game_dir")
    if source and os.path.normcase(str(long_path(source).resolve())) == os.path.normcase(str(game_dir)):
        raise PatchError("Refusing to restore into the vanilla game folder.")

    rows = backup_manifest.get("files", [])
    if not isinstance(rows, list):
        raise PatchError("Backup manifest files must be an array.")
    validated = []
    for raw in rows:
        if not isinstance(raw, dict):
            raise PatchError("Backup manifest contains an invalid file row.")
        rel_path = normalize_rel_path(raw.get("file_path"), "backup file path")
        if path_key(rel_path).split("/")[0] == DEFAULT_BACKUP_ROOT:
            raise PatchError(f"Backup row points into the backup folder: {rel_path}")
        target = resolve_under(game_dir, rel_path)
        if raw.get("existed", True):
            backup_rel = normalize_rel_path(raw.get("backup_path"), "backup path")
            src = resolve_under(backup_dir, backup_rel, "backup directory")
            if not src.is_file():
                raise PatchError(f"Backed-up file is missing: {src}")
            data = src.read_bytes()
            actual = sha256_bytes(data)
            expected = str(raw.get("sha256", "")).lower()
            if actual != expected:
                raise PatchError(f"Backup SHA-256 mismatch for {rel_path}: expected {expected}, got {actual}")
            if raw.get("size") is not None and len(data) != int(raw["size"]):
                raise PatchError(f"Backup size mismatch for {rel_path}: expected {raw['size']}, got {len(data)}")
            validated.append((rel_path, target, True, data))
        else:
            if target.exists() and not target.is_file():
                raise PatchError(f"Restore target is not a regular file: {rel_path}")
            validated.append((rel_path, target, False, None))

    restored = []
    for rel_path, target, existed, data in validated:
        if existed:
            atomic_write(target, data)
            restored.append({"file_path": rel_path, "sha256": sha256_file(target), "size": target.stat().st_size})
        else:
            removed = False
            if target.exists():
                make_writable(target)
                target.unlink()
                removed = True
            restored.append({"file_path": rel_path, "removed": removed, "existed": False})
    _restore_hd_art(args, game_dir)
    log = {
        "action": "restore",
        "status": "success",
        "timestamp_utc": utc_now(),
        "game_dir": str(game_dir),
        "backup_dir": str(backup_dir),
        "restored_files": restored,
    }
    log_path = long_path(args.log).resolve() if getattr(args, "log", None) else backup_dir / "restore_log.json"
    write_json(log_path, log)
    print(f"Restored {sum(1 for r in restored if 'sha256' in r)} file(s) and removed "
          f"{sum(1 for r in restored if r.get('removed'))} file(s) the patcher had added.")
    print(f"Restore log: {shown_path(log_path)}")
    return 0


# ---------------------------------------------------------- transparency log

TREE_PICTURES = Path(__file__).resolve().parent / "tree_pictures"   # vf1_family_tree.PICTURES
# Virtual Families 1's own icon, on the patcher's windows (vf1_patcher_gui, vf1_close_check): the game exe's icon,
# unchanged, and its 64x64 picture. In the repository in patcher\assets\; a release ships them beside the scripts.
PATCHER_ICON_FOLDER = Path(__file__).resolve().parent / "assets"
PATCHER_ICON_FILES = ("patcher_icon.ico", "patcher_icon.png")


def transparency_log_text(manifest: dict[str, Any]) -> str:
    """The Transparency Log: what the patcher does and every file it writes."""
    import vf1_save_folder      # the save folder's name: the executable's name cut at its first dot, as the game
    settings = manifest_settings(manifest)
    folder = manifest_output_folder_name(manifest)
    exe = manifest_output_exe_name(manifest)
    title = "Virtual Families 1 Fun Patcher Transparency Log"
    lines = [
        title,
        "=" * len(title),
        "",
        "Creation disclosure",
        "-------------------",
        "Created by Lorsieab2. This is a passion project dedicated to improving the \"Virtual Families\" experience!",
        "No copyright infringement intended! Please support the original game creators! :)",
        "This patcher was created with Claude AI (Claude Code) in collaboration with Lorsieab2.",
        "",
        "What this patcher does",
        "----------------------",
        "- Verifies the selected vanilla Virtual Families folder. It must hold",
        f"  {', '.join(REQUIRED_INSTALL_ENTRIES)},",
        f"  and {VANILLA_EXE} must be the official version 1.01.00",
        f"  (SHA-256 {VANILLA_SHA256}).",
        "- Creates a separate, clearly labeled modded game folder. The vanilla game folder is only read.",
        "- With a vanilla folder selected, Enable/Disable Patches rebuilds a recognized modded folder from the",
        "  vanilla folder. With only a modded folder selected, it reconfigures that folder in place.",
        "- Backs up every file it will replace or delete before writing, and records every file it will create,",
        "  so Restore Backup can put the folder back exactly.",
        "- Writes machine-readable success/failure logs.",
        "- Dry Run (Validate Only) checks the vanilla folder, the executable, the patch and the payload files,",
        "  then stops before creating backups, creating the modded folder, or writing any game file.",
        "- Payload files are read-only/copy-only: the patcher never writes into payload/.",
        "",
        "What this patcher does not do",
        "-----------------------------",
        "- Does not inject code into a running game or edit process memory.",
        "- Does not use obfuscation, packers, or admin-only install locations.",
        "- Does not launch the game.",
        "- Does not alter any save. The modded game keeps its own save folder.",
        "",
        "The executable patch",
        "--------------------",
        f"- The modded executable is the vanilla {VANILLA_EXE} plus two new sections:",
        "  .vf1fun (read + execute), a small loader, and .vf1fud (read + write), its state.",
        "  No page is both writable and executable.",
        f"- Four existing values change so the game enters the loader: the C runtime's call to WinMain at",
        f"  {WINMAIN_SITE:#x} (before the game starts: Custom Save Folder), the call at {HOOK_SITE:#x} (end of the",
        f"  store screen's constructor), and theGame's Init and GameUpdate vtable slots at {INIT_SLOT:#x} and",
        f"  {UPDATE_SLOT:#x}. The PE header's \"large address aware\" mark is set, so Windows gives the game 4 GB of",
        "  addresses instead of 2 GB (HD Graphics needs the room), and the PE checksum is updated. Nothing else in",
        "  the original image changes.",
        f"- The loader loads \"{PATCHER_FOLDER}\\{DLL_NAME}\" by full path. If it is missing, the game runs",
        "  exactly as normal.",
        f"- The modded executable is named \"{exe}\". Its name never contains \"patch\": Windows treats",
        "  such names as installers and asks for administrator rights.",
        "",
        "Every file the patcher writes",
        "-----------------------------",
        f"In the modded game folder (default \"{folder}\"):",
        f"- Every file of the vanilla folder except {VANILLA_EXE}, copied unchanged.",
        f"- {exe}: the patched executable.",
        f"- {PATCHER_FOLDER}\\{DLL_NAME}: the patcher's DLL, copied from payload\\{DLL_NAME}.",
        f"- {PATCHER_FOLDER}\\{SAVE_FOLDER_DLL}: Custom Save Folder, copied from payload\\{SAVE_FOLDER_DLL}. Started",
        f"  only when {SAVE_FOLDER_CHOICE_REL.split('/')[-1]} is beside it (a folder picked in the patcher's Save Folder",
        "  window); then that folder stands in for Documents, and the saves are in <folder>\\LDW\\<game name>.",
        f"- {PATCHER_FOLDER}\\{SETTINGS_INI}: section [{SETTINGS_SECTION}], one Key=1/0 line per setting below.",
        "  Other sections (written by the DLL, e.g. [Cheats] InterestRate) are kept as they were.",
        f"  Section [{vf1_sliders.SECTION}]: the Difficulty Sliders' numbers, one line per slider ("
        + ", ".join(f"{s.ini_key}=" for s in vf1_sliders.SLIDERS) + "),",
        "  0.1 to 10 (1 = the normal game; BankInterestRate a percent, 1 to 11, 10 = the normal game). The DLL",
        "  reads a number only while that slider's row is on; at 1 (or 10%) it changes nothing. A settings.ini",
        "  from before Event and Collectible Frequency was split in two (no CollectibleFrequencyMultiplier line)",
        "  keeps collectibles on the EventFrequencyMultiplier row and EventFrequency number, as before.",
        f"  Section [{vf1_custom_events.FILTERS_SECTION}]: the Content Filters, one line per filter (F01=1 ticked .. "
        "F28), and Notes (Content Notes);",
        "  the DLL reads the filters only while Content Filters is on.",
        f"- {CUSTOM_EVENTS_REL.replace('/', chr(92))}: only while Custom Events is on, the events of the patcher's "
        "Custom Events folder",
        "  that passed every check, compiled (UTF-8 text). Unticking Custom Events removes it. The player's own files",
        "  in the Custom Events folder are only read.",
        f"- {PATCHER_FOLDER}\\Custom Stuff\\First Names - Male.txt, First Names - Female.txt and Last Names.txt: only",
        "  while Custom Stuff: Your Own Names is on, the player's own names that pass the window's check (UTF-8, one a",
        "  line). A list the patcher has no file for is left as the game has it, and the patcher's own Custom Stuff",
        "  folder then starts with those names.",
        f"- {PATCHER_FOLDER}\\Custom Stuff\\Likes and Dislikes.txt: the same for the player's own likes and dislikes, only",
        "  while Custom Stuff: Your Own Likes and Dislikes is on (one a line; after =, the number of the game's own like",
        "  whose effect it has).",
        f"- {SHARP_PICTURE_INI_REL.replace('/', chr(92))}: only while Sharp Full Screen Picture (AI 4K Filter) is on,",
        "  the Upscaling tab's choice: section [Sharp Picture], Style=ai-4k or pixel-sharp, Stretch=1 (stretch)",
        "  or 0 (black bars), Strength=0 to 100 (the AI 4K Filter's Strength, 50 by default) and, while HD",
        "  Graphics is 2x or 4x, HDScale=2 or HDScale=4 (no HDScale line when HD Graphics is Disabled). Unticking",
        "  the patch removes it.",
        f"- {HD_ART_REL.replace('/', chr(92))}\\2x or \\4x (HD Graphics, the Upscaling tab): only while that file holds",
        "  HDScale=2 or 4 and the patcher has art for that scale, made again by every run from the patcher's own",
        f"  \"{BUNDLE_FOLDER}\\hd_art\\<k>x\" (only read). It holds listing.json (the art's list, copied),",
        "  index.txt (one line a picture, for the HD renderer in vf1sharp.dll) and the art of each picture whose",
        "  file in the modded folder is the one the art was made from (its SHA-256): its PNG, copied once its",
        "  SHA-256 is checked; for a big picture, its .dds (a BC3 copy made when the patcher was built, not at",
        "  install) when the patcher has one; a picture shipped in parts, stitched and saved whole as one PNG; and a",
        "  sheet too big to load whole, cut at install into tile files, <name>.tile<row>_<column>.png. A release holds",
        "  the art as packs, \"hd_art\\<k>x.hdart\": the same pictures as lossless WebP, every pixel the same (a picture's",
        "  SHA-256 is checked as it is unpacked), the sheets too big to load whole already cut, each written as a PNG",
        "  with hdart_x64.dll or hdart_x86.dll, which only the patcher's own Python loads and the game never gets.",
        "  A picture the modded folder does not have, or has changed, keeps the game's own art. With Render Unicode with In-Game",
        f"  Fonts on, its letter sheets' art (the sheets are in {HD_ART_TEXT_REL.replace('/', chr(92))}) is added",
        "  the same way. Whatever the folder held before is removed first.",
        "- HD Graphics Disabled, Sharp Full Screen Picture unticked, or no art for that scale: the run removes",
        f"  {HD_ART_REL.replace('/', chr(92))}\\2x and \\4x, then the HD Art folder when it is empty; changing the",
        "  scale removes the other scale's folder. With only a modded folder selected, HD Art is not in the run's",
        "  backup: every run makes it again, and so does Restore Backup, for the scale it puts back.",
        "- HD Graphics draws on the graphics card and writes no game file. A big sheet of the game's own (the family's bodies)",
        "  is copied to the card in bands of at most 2 MB, so it needs no single large piece of the game's 2 GB of memory. A",
        "  picture there is no memory for is named in HD Graphics Log.txt and tried again at its next draw.",
    ]
    for setting in settings.values():
        for f in setting.files:
            if f.replaces:
                lines.append(f"- {f.target.replace('/', chr(92))}: replaced only while {setting.label} is on "
                             f"(from payload\\{f.source.replace('/', chr(92))}); the original is kept in "
                             f"{original_store_rel(f.target).replace('/', chr(92))} and put back when it is off.")
            else:
                lines.append(f"- {f.target.replace('/', chr(92))}: only while {setting.label} is on "
                             f"(from payload\\{f.source.replace('/', chr(92))}).")
    lines += [
        f"- {DEFAULT_BACKUP_ROOT}\\<date_time>_manifest\\: one folder per run, holding {BACKUP_MANIFEST},",
        "  files\\... (copies of every file the run replaced or deleted), patch_log.json (or",
        "  patch_error_log.json if the run failed) and, after a restore, restore_log.json.",
        f"Next to manifest.json, in the patcher's own \"{BUNDLE_FOLDER}\" folder:",
        "- patch_dry_run_log.json after a Dry Run, and patch_error_log.json when a run fails before its backup",
        "  exists.",
        "- patcher_local_settings.json: the folders you chose in the window, so they are filled in next time.",
        f"- {HD_ART_READY_CACHE.replace('/', chr(92))}: only when a release's HD art comes in zips of its own, each",
        "  extracted file's size, modified time and SHA-256, so each file is hashed only once. Written by the ready",
        "  check when you patch with HD Graphics 2x or 4x chosen; read only by the patcher. Deleting it is safe: it",
        "  is made again.",
        "The patcher writes nothing else, and it never deletes a backup folder.",
        "",
        "Long paths (the patcher and every tool on the Tools tab)",
        "--------------------------------------------------------",
        "- Every file the patcher and its tools read, write, list, copy, move or delete (the game folders, the",
        "  save folders, their Backups and the patcher's own files) is opened in Windows' extended-length form",
        "  (\\\\?\\...), so a folder deeper than 260 characters still works without turning on long paths in",
        "  Windows. Nothing else changes: the paths shown and logged are the ordinary ones. Delete Player Slot",
        "  hands its files to the Windows Recycle Bin by their ordinary paths; a file whose path is 260 characters",
        "  or more cannot go there, so it is left where it is, never deleted for good, and listed in the message",
        "  and the Run Log.",
        "- A backup's long files (Back Up Saves, and the backup every save tool makes first): a file whose place in",
        "  the new backup would be 260 characters or more (a deep save folder) is copied instead into the backup's",
        "  \"Patcher Long\" folder under a short name (\"<n> <its name, at most 30 letters>\"), and that",
        "  folder's \"Index.txt\" names its place in the save folder (one line each: the short name, a tab,",
        "  the place). Restore Saves, the Backups window, the backups' game speed, Delete Player Slot and Repair",
        "  Saves & Logs read it there, and a restore puts it back at its own place. An index line that names",
        "  anything but a file in that folder, or a place outside the save folder, is ignored. The Virtual",
        "  Villagers Fun Patcher's rule (its src/vv_save_backup.py).",
        "",
        "Short file names in the save folder (when a game is patched, and Move Files to Save Folders...)",
        "-----------------------------------------------------------------------------------------------",
        "- The patcher's own files in a save folder have short names, so no path is too long for Windows:",
        "  Patcher\\Save <N>\\<Kind>.dat (Children, Outfits, Skin Tones, Revive, Item Slots, Event Mail, Time Skip,",
        "  Last Names, Number Names, Original Looks, Gender, Head Look, Custom Likes, Daily Changes, Statistics),",
        "  \"<Kind> <N+20>.dat\" and \"<Kind> <N+40>.dat\" for the older copies of the save, Names.txt, Settings.ini,",
        "  Family Tree.tree, Tree Edits.json, Log Decisions.json, Logs\\History <k>.txt, Logs\\Roster.txt,",
        "  Logs\\Reconciliation.txt, and Patcher\\Events\\Written.dat for the Custom Events written in the game.",
        "- The longer places named below (Virtual Families 1 Patcher\\Save <N>\\... and Virtual Families 1 Patcher",
        "  Data\\...) are where the same files were before. They are still read: a file is read and written where it",
        "  is, and the one written last is used when it is in two places.",
        "- The move: only while the game is closed. First copies the whole save folder into",
        "  Backups\\<date> Before Tidy. Then copies each file to its short name, reads it back, and only when",
        "  every copy is right deletes the old one; if anything fails, every file is put back. Nothing is moved while a",
        "  patched game that uses the same save folder has DLLs from before the short names, or through a link. The",
        "  game's own files and the backups are never touched. The Run Log lists every file.",
        "",
        "Backups window, Details... (Tools tab, only when you use it)",
        "------------------------------------------------------------",
        "- Opened from Restore Saves and from Back Up Saves' results. It lists the backups of a save folder and",
        "  shows what each family save in one holds (name, family members, generation, money, food, game speed,",
        "  game clock, the save's own times and the patcher logs kept for it). It only reads: no save, backup,",
        "  log or setting is written.",
        "",
        "Last Names (Tools tab, only when you use it)",
        "--------------------------------------------",
        "- Saving the rules writes Virtual Families 1 Patcher Data\\Last Names\\Virtual Families<N>.ldw.dat beside",
        "  the saves (UTF-8 text: the family's rule, each person's own rule, the last names the family has used, the",
        "  names that are one first name and whose last names you gave yourself),",
        "  through a temporary file, then reads it back. A file there that is not a Last Names file is left alone.",
        "- Changing a living family member's last name: only while the game is closed. First copies the whole save",
        "  folder into Backups\\<date> Before Names. Then rewrites, each through a temporary file beside it",
        "  and read back: the person's name in Virtual Families<N>.ldw (and <N+20>, <N+40>): their own name, their",
        "  Family Tree entries and their name in their children's and a pregnant mother's records; their entry in",
        "  the Children and Skin Tones files (the Children, Revive, Skin Tones and Time Skip files re-matched to the",
        "  changed save); their entries in the Original Looks and Gender Presentation files (and those files'",
        "  founder key when the founder is renamed); every line of the slot's Family History files that names them; a",
        "  long name's line in the Names",
        "  file. If anything fails, every file is put back.",
        "",
        "Check Saves & Logs / Repair Saves & Logs (Tools tab, only when you use them)",
        "----------------------------------------------------------------------------",
        "- Check Saves & Logs only reads: the family's save and its older copies, Virtual Families0.ldw, the Family",
        "  History log, the Names, Last Names, Children, Revive and Skin Tones files, Family Statistics.dat, Slot <N>.ini",
        "  and ldwLog.txt. It writes nothing.",
        "- The read-only reconciliation (every window that picks a family: Check and Repair Saves & Logs, Rename",
        "  Family, Copy / Move / Delete Player Slot, Last Names, Skin Tones, Game Speed, the Family Tree Maker): reads",
        "  Virtual Families<N>.ldw and its older copies (N+20, N+40; never Backups), the Family",
        "  History log and the Names file, and writes one file, its report: Virtual Families 1 Patcher\\Save <N>\\Logs\\",
        "  Reconciliation\\Virtual Families 1 Reconciliation - Save <N>.txt (through a temporary file beside it, replaced",
        "  whole each time). Copy / Move / Delete Player Slot only read (no report). The save, its copies and every log",
        "  are never changed.",
        "- Its questions, asked in Repair Saves & Logs (Answer the questions... and Answered questions...): when",
        "  you press Repair, after the backup every Repair makes first (below), each answer other than \"Don't know\" is",
        "  kept, changed or cleared in one file, Virtual Families 1 Patcher\\Save <N>\\Data\\Log Checks\\Virtual Families 1",
        "  Log Decisions - Save <N>.json",
        "  (through a temporary file beside it; one that cannot be read is moved beside itself as <name>.unreadable,",
        "  never written over; a name given back is kept there too, as an answered_alias entry), and the Run Log lists",
        "  each. Every answer kept, changed or cleared is also written in a Repaired record at the end of the slot's",
        "  Family History log (game closed). \"<name> is right (give the name back)\" (since 2026-12-14, as the",
        "  Virtual Villagers patcher; game closed; Repair's one backup, \"Before Repair\"): a living family member gets",
        "  the name back in the save and its older copies, the Names and Last Names files, the Family History log (each",
        "  line naming them with their looks, and one Last names given record), the Up to 28 Children, Revive and Skin",
        "  Tones files and the Family Tree Maker's files; anyone else in the Family History log (never a Death or Left",
        "  Home record) and, in the save, only as the father's or mother's name in each living child's record at home",
        "  and as the father a living mother at home is expecting by, where these name them (with the Up to 28",
        "  Children and other data files matched to the save again; an \"In the save\" line per field in the Last",
        "  names given record); only then are the answers kept, and a failure puts every file back and keeps no",
        "  answer. Every other answer leaves the save and its copies unchanged. The \"Babies lost with their mother\"",
        "  row's question (asked when only the Family History log hints that a mother died expecting, or namesakes",
        "  share her name and looks): \"Yes\" adds her Death record's Nursing line and a Lost before birth record after",
        "  it to the Family History log, as Repair Saves & Logs does below (backup first, game closed), and only then",
        "  is the answer kept in the file above; \"Don't know\" writes nothing.",
        "- Repair Saves & Logs: only while the game is closed, and only what you tick. First copies the whole save folder",
        "  into Backups\\<date> Before Repair. Then, each through a temporary file beside it and read back: ends",
        "  a cut-off line at the end of a Family History file (NUL bytes at its end taken off); moves a damaged",
        "  Children, Revive or Skin Tones file beside itself as <name>.unreadable-<k>.dat (never deleted); adds lines",
        "  to the slot's Names file for long names the Family History log proves; sets values outside the game's own",
        "  ranges in Virtual Families<N>.ldw to the nearest end of the range (the Children, Revive, Skin Tones, Event",
        "  Mail and Time Skip files re-matched to the changed save); restores names the original Details screen cut",
        "  short and numbers duplicate names (Soda I, Soda II), renaming those family members in Virtual",
        "  Families<N>.ldw and its older copies, the Children, Revive, Skin Tones and Time Skip files (re-matched to",
        "  the changed save), the Family History log, the Family Tree Maker's tree and edits files, and the Names and",
        "  Last Names files. Every Repair, after its backup (made even when nothing is ticked, or nothing is left to",
        "  do; refused if the game was started meanwhile), also keeps every number then in use in",
        "  Virtual Families 1 Patcher\\Save <N>\\Data\\Number Names\\Virtual Families 1 Number Names - Save <N>.dat",
        "  (so none is given again). If anything fails, every file is put back. One \"Repaired\" record goes in the",
        "  Family History log, and the same lines in the patcher's Run Log. Its tick Number family members who share a",
        "  name automatically, when changed, rewrites only the \"auto\" line of that same Number Names file, after the",
        "  backup (made even when that tick is the only change, as every Repair; the numbers it keeps are kept; refused",
        "  while the game runs; a file that is not the patcher's, or one behind a link, is never replaced).",
        "- Check logs automatically (the box beside them, on by default; written into the game when it is patched):",
        "  settings.ini [CheckLogs] Automatic=1, with the path of the Python that runs the patcher and of the",
        "  patcher's own folder. When the game starts, vf1logs.dll (the Family History log's DLL) starts",
        f"  {CHECK_LOGS_SCRIPT} from that folder with that Python, and nothing else; it waits for the game to close.",
        "  Then it checks, as Check Saves & Logs does (only reading), each family whose save was written while the",
        "  game ran, and only if Repair Saves & Logs can put something right it asks Repair or Not now. Repair does",
        "  what Repair Saves & Logs does (the backup first); Not now writes nothing. Unticked: Automatic=0, and",
        "  nothing is started. Nothing is sent anywhere.",
        "",
        "Write Family Roster (Tools tab and the Family Tree Maker's Tools menu, only when you use it)",
        "--------------------------------------------------------------------------------------------",
        "- Writes one text file listing the family members living at home in one save (only the living, as the",
        "  Virtual Villagers Fun Patcher's Village Population roster; the dead, those who left home or the house and",
        "  babies not yet born stay in the logs and on the family tree):",
        "  Virtual Families 1 Patcher\\Save <N>\\Logs\\Family Roster\\Family Roster.txt,",
        "  256 people a file (Family Roster 2.txt and so on; higher-numbered files a larger family left are deleted).",
        "- Reads the save, the Names, Skin Tones and Revive files and the Family History log, and writes nothing else.",
        "- Each file goes to a .tmp file first and is moved over the old one, so a failed write leaves the old roster",
        "  as it was. Each write is a Run Log line. Nothing is sent anywhere.",
        "",
        "Copy Player Slot (Tools tab, only when you use it)",
        "--------------------------------------------------",
        "- Only while the game is closed. Into any slot but the family's own: one with no Virtual Families<N>.ldw is",
        "  empty, as the game sees it; one that holds a family is replaced only after you answer Yes.",
        "- First copies the whole save folder into Backups\\<date> Before Copy.",
        "- Then moves everything already in that slot (a replaced family's files, or what a deleted family left) into",
        "  Backups\\<date> Replaced Save <N>\\, keeping their paths. Never deletes them.",
        "- Writes the copied slot's files, each through a temporary file beside it, then reads it back:",
        "  Virtual Families<N>.ldw (and <N+20>, <N+40> when the family has them) with the new family name,",
        "  Virtual Families 1 Patcher Data\\Slot <N>.ini, ...\\Children\\, ...\\Revive\\, ...\\Skin Tones\\,",
        "  ...\\Outfits\\ and ...\\Last Names\\Virtual Families<n>.ldw.dat,",
        "  and Virtual Families 1 Patcher\\Save <N>\\ (the Family History log, with one Family Copied record, and the",
        "  Family Tree files). Not its Logs\\Reconciliation (the reconciliation report, written again when a family",
        "  window shows the slot); the Run Log says it was left out.",
        "- Changes in Virtual Families0.ldw only the new slot's name and its in-use flag, last.",
        "- Never writes the family it copies or any other slot. If anything fails, every file is put back.",
        "- Move (only when you choose it): first copies the whole save folder into Backups\\<date> Before Move,",
        "  moves what the target slot held into Backups\\<date> Replaced Save <N>\\, then moves",
        "  (renames, never over another file) every file of the family's slot to the target slot's names: the three",
        "  Virtual Families<n>.ldw, Slot <N>.ini, the Children, Outfits and Names files, and the whole",
        "  Virtual Families 1 Patcher\\Save <N>\\ folder but its Logs\\Reconciliation: that old report is sent to the",
        "  Recycle Bin after the move (never deleted for good; a path of 260 characters or more stays and is listed),",
        "  with its folder when empty, and the Run Log says so. Only the slot number changes inside a file (a Family",
        "  History file's first line, a Family Tree file's \"slot\"), and the newest Family History file gets one",
        "  Family Moved record (the old and new slot). In Virtual Families0.ldw it sets the target's name and",
        "  in-use flag and clears the old slot's in-use flag, last. If anything fails, every file is put back.",
        "- Delete (only when you choose it, after two Yes answers): sends every file of one slot, including its files",
        "  inside each backup in Backups, to the Windows Recycle Bin (never a permanent delete: a drive with no",
        "  Recycle Bin is refused); a folder holding only 30 or more of the slot's files goes as one Recycle Bin",
        "  entry. Pictures are kept. Then clears that slot's in-use flag in Virtual Families0.ldw. It makes no backup.",
        "",
        "Written by the modded game itself",
        "---------------------------------",
        f"- {PATCHER_FOLDER}\\{SETTINGS_INI}: the DLL saves cheat values it remembers between sessions there.",
        f"- Saves: Documents\\LDW\\{vf1_save_folder.exe_stem(exe)}, separate from the vanilla game's",
        f"  Documents\\LDW\\{VANILLA_SAVE_FOLDER}.",
    ]
    if "LastNames" in settings:
        lines += [
            f"- Only while {settings['LastNames'].label} is on (vf1last.dll), beside the saves: a \"used\" line in",
            "  Virtual Families 1 Patcher Data\\Last Names\\Virtual Families<N>.ldw.dat for each last name it gives",
            "  (only ever added to, through a temporary file; a file that is not a Last Names file is never touched).",
        ]
    if "NumberNamesAutomatically" in settings:
        lines += [
            f"- Only while {settings['NumberNamesAutomatically'].label} is on (vf1numbers.dll, asked by vf1last.dll),",
            "  beside the saves: a \"used\" line in Virtual Families 1 Patcher\\Save <N>\\Data\\Number Names\\",
            "  Virtual Families 1 Number Names - Save <N>.dat for each number it gives a baby (the file made, with its",
            "  folders, when there is none; only ever added to, through a temporary file; a file that is not a Number",
            "  Names file is never touched). A new family in the slot moves the earlier family's file aside as",
            "  <name>.earlier-<k>.dat (never deleted).",
        ]
    if "FamilyHistory" in settings:
        lines += [
            f"- Only while {settings['FamilyHistory'].label} is on (vf1logs.dll), beside the saves:",
            "  Virtual Families 1 Patcher\\Save <N>\\Logs\\Family History\\Family History <k>.txt, one line per event.",
            "  An \"Appearance changed\" record is written at the slot's next save, not at the change (as the Virtual",
            "  Villagers Fun Patcher's: the log never runs ahead of the save).",
            "  A new family or Start Over in a slot deletes that slot's Save <N> folder, except a Backups folder and pictures.",
        ]
    if "FamilyStatistics" in settings:
        lines += [
            f"- Only while {settings['FamilyStatistics'].label} is on (vf1stats.dll), at each save, beside the saves:",
            "  Virtual Families 1 Patcher\\Save <N>\\Statistics\\Family Statistics.txt (the statistics, plain text) and",
            "  Family Statistics.dat (which family they belong to). A new family's old files are kept there as",
            "  \"Family Statistics.previous-family-<n>...\" (or \".unreadable-<n>...\" for a state file it could not read).",
        ]
    if "OriginalLooks" in settings:
        lines += [
            f"- Only while {settings['OriginalLooks'].label} is on (vf1origlook.dll), beside the saves:",
            "  Virtual Families 1 Patcher\\Save <N>\\Data\\Original Looks\\Original Looks - Save <N>.dat (each family",
            "  member's first-seen sex, head and body; plain text, through a temporary file). A file of another family is",
            "  moved aside as \"... .other-<k>.dat\", never deleted. Reset to original writes the person's head and body,",
            "  and their own entries in the current generation's Family Tree, in the running game only.",
        ]
    if "OriginalLooks" in settings or "ChangeSexAndGender" in settings:
        lines += [
            "- A rename on the Details screen: vf1origlook.dll and vf1gender.dll retarget the running game's two calls of",
            "  the Family Tree's ChangeName (in memory; the exe file is not changed) so each file's entry and founder",
            "  key follow the new name. Each file names its family by the founder's name and the look their Family Tree",
            "  entry records, so a new family whose founder has the same name is still another family.",
            "- Each person's entry also keeps the look they had when last seen (\" L <sex> <head> <body>\"): a revived",
            "  person (back as they were) takes their old entry again; a baby named after someone dead gets their own.",
            "  Repair's \"give last names to everyone\" renames the dead's entries too (by that look). Reset to original",
            "  tells vf1last.dll (VF1Last_LookChanged), as Change Appearance does, so a person's own last-name rule",
            "  follows their new look; Change sex tells vf1revive.dll, so the current generation's dead stay revivable.",
        ]
    if "ChangeSexAndGender" in settings:
        lines += [
            f"- Only while {settings['ChangeSexAndGender'].label} is on (vf1gender.dll), beside the saves:",
            "  Virtual Families 1 Patcher\\Save <N>\\Data\\Gender Presentation\\Gender Presentation - Save <N>.dat (the",
            "  birth sex and the presentation of each family member who has either) and ...\\Data\\Sex Changes\\Sex Changes",
            "  - Save <N>.txt (one line per change, only ever added to). Change sex writes the person's sex and their own",
            "  entries in the current generation's Family Tree, in the running game only; the game saves them as usual.",
            "  Gender presentation changes three compares in the running game's drawing code (the exe file is not",
            "  changed).",
        ]
    if "DetailsUpgrades" in settings:
        lines += [
            f"- Only while {settings['DetailsUpgrades'].label} is on (vf1fun.dll, vf1headlook.dll): the Details screen's",
            "  Upgrades button writes the chosen family member's age (and their pregnancy's start, moved with it), a",
            "  Running like (and its dislike removed), head and body, in the running game only; the game saves them as",
            "  usual. Change Appearance's head look (Auto, Young or Old) is kept beside the saves in Virtual Families 1",
            "  Patcher\\Save <N>\\Data\\Head Look\\Head Look - Save <N>.dat (plain text, through a temporary file), and",
            "  vf1headlook.dll changes three compares in the running game's drawing code (the exe file is not changed).",
        ]
    lines += [
        "",
        "Shipped beside the patcher, never copied into the game",
        "------------------------------------------------------",
        f"- {BUNDLE_FOLDER}\\tree_pictures\\: the Family Tree Maker's ready-made backgrounds and logos",
        "  (the owner's pictures), used only when picked:",
    ]
    lines += [f"  {path.name}" for path in sorted(TREE_PICTURES.glob("*.png"))]
    lines += [
        f"- {BUNDLE_FOLDER}\\find_python.bat: finds Python for the two .bat files at the top. Only after you answer Y, it",
        "  runs \"winget install\" for Python 3.13 (from Windows' own package source) or \"pip install\" for numpy (from",
        "  pypi.org, into the Python it found). An N for numpy writes \"numpy not wanted.txt\" beside it, so that you are not",
        "  asked again; deleting that file is safe. What it installs, it writes down in",
        "  %LOCALAPPDATA%\\Virtual Families Patchers (python.txt, numpy.txt). Uninstall_Python.bat uninstalls only that, with",
        "  winget and pip, asking about each, and then deletes those files.",
        f"- {BUNDLE_FOLDER}\\patcher_icon.ico and patcher_icon.png: Virtual Families 1's own icon (the icon in",
        "  the game's exe, unchanged; the PNG is its 64x64 picture), on the patcher's windows and beside its title.",
        f"- {BUNDLE_FOLDER}\\picture_kit\\: the Fish and Plant Tycoon Fix Patcher's picture kit, unchanged (its",
        "  SHA256SUMS lists every file): the patcher uses its Upscaling tab styles, the Sharp Picture.ini text, its",
        "  picture error messages and its live preview. The preview draws the game's Details screen from the chosen",
        "  game folder's Images (only read; no game picture ships) and shows it on the Upscaling tab. The kit runs",
        "  no other program and writes nothing of its own.",
        "- The Picture Studio (Tools tab) ships no game pictures: it reads the chosen game folder's Images and",
        "  Assets\\animpts.dat, and the saves, at the time it draws (the patched look of what is carried uses the",
        "  patcher's own payload pictures). It writes the PNG pictures you save, where you choose, and, on its",
        "  My pictures tab, only these: the pictures you keep, in the patcher's own \"My Pictures\" folder (a",
        "  replaced or removed one is moved into its Earlier or Removed folder, never deleted); and, when you press",
        "  Put my pictures in this game folder, your pictures into a modded game folder (one with",
        f"  \"{PATCHER_FOLDER}\"; a vanilla folder is refused), each file it replaces kept in",
        f"  \"{PATCHER_FOLDER}\\My Pictures\\Originals\" with a record (installed.json: the slot and",
        "  the SHA-256 of what was written and of the original). Put the game's pictures back moves each original",
        "  back, only where the slot still holds your picture. When the patcher patches a modded folder holding",
        "  your pictures, it first puts the originals back and, when it is done, puts your pictures in again (each",
        "  step is in the patch log); a dry run changes nothing. A .jpg picture is written by the patcher's own",
        "  JPEG writer (vf1_my_pictures.encode_jpeg).",
        "  Its list of what a family member can carry (150 pictures, named by the patcher: the game names none)",
        "  and of the game's 24 animations was read from the vanilla exe and is kept in vf1_people_pictures.py;",
        "  the 15 pictures the game never shows are offered too, marked \"never shown in the game\".",
        "  Its Everything tab also reads only the chosen game folder (Images, icon.bmp, Assets\\lsmap.dat) and",
        "  the patcher's own payload and tree_pictures, when it draws; it writes only the PNGs you save. What it",
        "  knows about the game (the image table, which code draws each picture, the cells' names, the bars'",
        "  levels, the fonts' glyph tables, the lamps and night colors) was read from the vanilla exe and is kept in",
        "  vf1_game_art.py and the vf1_art_*.py modules. JPEGs are decoded by the patcher's own vf1_jpeg.py.",
        "",
        "Settings and defaults",
        "---------------------",
        "- Main Patches (green), Optional Patches (black) and Experimental (red), as in the patcher window.",
        "- Experimental settings are off by default and Select All Patches (or --enable-all) leaves them off:",
        "  Experimental: not yet tested in a running game. Back up your saves before using it.",
        "- The cheats are off by default: Cheat Upgrades, Flea Market and Free and Guaranteed Cheats.",
        "- Skin Tones is off by default (everyone has the game's own skin); Owner's Defaults ticks it and Select",
        "  All Patches does not. Its Preferred skin tone (in its Settings... window) is written to",
        "  settings.ini [SkinTones] PreferredTone (0 no preference, 1..10, 15 Default/Base Game), and its Random",
        "  inheritance to [SkinTones] RandomInheritance (0 off, else the chance of a random skin tone, 1..100;",
        "  Owner's Defaults: on at 50), and its Twins and triplets sliders to [SkinTones] TwinsSame, TwinsInherit",
        "  and TwinsRandom (0..100 each; Default Patches 100, 0, 0; Owner's Defaults 100, 100, 100). Every random",
        "  new person (adoption candidates, suitors, adopted children) gets a random skin tone while it is on.",
        "  Its \"?\" picture of the ten tones is",
        "  made from the chosen game folder's own pictures when it is shown; no game picture ships.",
        "- Presets in the patcher window, as the Virtual Villagers Fun Patcher's: Select All Patches (every setting",
        "  except the Experimental ones, Skin Tones, Change Sex and Gender Presentation, Content Notes, Content",
        "  Filters and the Difficulty Sliders other than 0.1-10x Sickness Speed and 0.1-10x Food Eaten, whose numbers",
        "  it leaves as they are; Learning Skills Never Fails is ticked),",
        "  Default Patches (the defaults below, every Difficulty Slider back to 1x), Owner's Defaults (every setting except Up to 28 Children,",
        "  Use Unicode Font, Content Filters and Learning Skills Never Fails; Render Unicode with In-Game Fonts is",
        "  on) and Deselect All Patches (none). Patch Selection Settings ticks or unticks chosen settings by name.",
        "- Difficulty: Easy, Normal or Hard (above the Difficulty Sliders) sets all eleven sliders at once and ticks",
        "  the ones it moves from 1x (or 10%); Normal is the normal game, every slider unticked.",
        "- Difficulty Sliders (blue): one row per slider, off by default. Owner's Defaults ticks every one and sets",
        "  its number: " + "; ".join(f"{s.name} {vf1_sliders.plain_label(s, s.owners_default)}"
                                     for s in vf1_sliders.SLIDERS) + ".",
        "  Each multiplies on top of the game's own effects and the cheats and items; the game's random numbers",
        "  are drawn exactly as often as in the normal game.",
        "- Use Unicode Font (overrides in-game fonts) and Render Unicode with In-Game Fonts cannot both be on:",
        "  ticking one unticks the other, and the command line refuses both with --enable.",
    ]
    for setting in settings.values():
        state = "on" if setting.default else "off"
        lines.append(f"- {setting.id} [{state}] ({setting.category}): {setting.label}")
        lines.append(f"  {setting.description}{requires_note(setting.requires, settings)}"
                     f"{excludes_note(setting, settings)}")
    lines += [
        "",
        "Restore",
        "-------",
        "- Restore Backup puts back the files a backup recorded, into the folder it was taken from, and deletes",
        "  the files that run had created. It refuses to restore into the vanilla game folder.",
        "",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------------- CLI

def slider_argument(slider: "vf1_sliders.Slider"):
    """An argparse type for a Difficulty Slider: a number on the slider's steps (0.1 to 10 in tenths; the bank's
    rate a whole percent, 1 to 11)."""
    def parse(text: str):
        value = vf1_sliders.parse_multiplier(text)
        if value is None or value not in slider.range:
            steps = "in whole percents" if slider.percent else "in steps of 0.1"
            raise argparse.ArgumentTypeError(
                f"must be a number from {slider.range[0]} to {slider.range[-1]} {steps}, not {text!r}")
        return value
    return parse


def _replace_percent_argument(text: str) -> int:
    """An argparse type for More Events' replacement chance: a whole percent 0 to 100 in steps of 5 ("50", "50%")."""
    cleaned = str(text).strip().rstrip("%").strip()
    if not cleaned.isdigit() or int(cleaned) > 100 or int(cleaned) % vf1_more_events.REPLACE_PERCENT_STEP:
        raise argparse.ArgumentTypeError(f"must be 0 to 100 in steps of 5, not {text!r}")
    return int(cleaned)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    apply_cmd = sub.add_parser("apply", help="Build or reconfigure a modded game folder.")
    apply_cmd.add_argument("--game-dir", help="The vanilla Virtual Families folder. Omit only when reconfiguring an existing modded --output-dir.")
    apply_cmd.add_argument("--exe", help=f"Path to {VANILLA_EXE} (its folder is the vanilla folder), or to the modded executable of a modded folder to reconfigure.")
    apply_cmd.add_argument("--manifest", help="manifest.json (default: the one next to this script).")
    apply_cmd.add_argument("--output-dir", help="The modded game folder. With --game-dir it is created or rebuilt; without, it must be an existing modded folder to reconfigure.")
    apply_cmd.add_argument("--output-parent-dir", help="Where the manifest-named modded folder goes. Ignored when --output-dir is given.")
    apply_cmd.add_argument("--backup-dir", help="Backup folder. A folder that already exists receives a new per-run subfolder; a new path is used as given. Default: a per-run folder under .vf1_patch_backups in the modded folder.")
    apply_cmd.add_argument("--log", help="Patch log JSON path. Defaults inside the backup folder.")
    apply_cmd.add_argument("--dry-run", action="store_true", help="Validate only; do not back up or write any game file.")
    apply_cmd.add_argument("--enable", action="append", help="Enable a setting. Repeat or comma-separate ids.")
    apply_cmd.add_argument("--disable", action="append", help="Disable a setting. Repeat or comma-separate ids.")
    apply_cmd.add_argument("--enable-all", action="store_true", help="Enable every setting except Experimental ones (name those with --enable) before --enable/--disable.")
    apply_cmd.add_argument("--disable-all", action="store_true", help="Disable every setting before --enable/--disable.")
    apply_cmd.add_argument("--exe-name", help=f"Name of the modded executable (default from the manifest, \"{DEFAULT_MODDED_EXE}\"). Must not contain \"patch\".")
    apply_cmd.add_argument("--dll", help=f"Use this {DLL_NAME} instead of payload\\{DLL_NAME} (for development builds).")
    apply_cmd.add_argument("--skin-tone-preference", type=int, choices=SKIN_TONE_VALUES, metavar="0-10|15",
                           help="Skin Tones' Preferred skin tone: 0 no preference (random tones), 1..10 S1 Porcelain .. "
                                "S10 Ebony, 15 Default/Base Game (about 4 in 5 randomly made family members get it). "
                                "Default: kept as it is.")
    apply_cmd.add_argument("--skin-tone-random-inheritance", type=int, choices=range(0, 101), metavar="0-100",
                           help="Skin Tones' Random inheritance: 0 off (babies inherit by the head rule), 1..100 the "
                                "chance of a random skin tone (any of the eleven) for each baby. Default: kept as it is.")
    apply_cmd.add_argument("--skin-tone-twins", type=int, nargs=3, metavar=("SAME", "INHERIT", "RANDOM"),
                           help="Skin Tones' Twins and triplets: the chance weight of Same tone, Each inherits from the "
                                "parents and Each random, 0..100 each (one outcome per multiple birth, weight / sum; all "
                                "three 0 is Same tone). Default: kept as it is (100 0 0 when never set).")
    apply_cmd.add_argument("--check-logs-automatically", choices=CHECK_LOGS_CHOICES,
                           help="Check logs automatically (on by default): when the game closes, check the families "
                                "played and, only if Repair Saves & Logs can put something right, ask Repair or Not "
                                "now. Default: kept as it is (on when never set).")
    apply_cmd.add_argument("--sharp-picture-fit", choices=SHARP_PICTURE_FITS,
                           help="Sharp Full Screen Picture (AI 4K Filter): the picture's shape kept with black bars at "
                                "the sides (bars, the default) or stretched to the whole screen (stretch); stretch with "
                                "--sharp-picture-style pixel-sharp stretches the plain game picture to the screen "
                                "without the AI 4K Filter (the Upscaling tab's Stretch to Screen with the filter off). "
                                "While a patch it needs (Fix Vanilla Game Bugs) is off, bars is used and the log says "
                                "so. Default: kept as it is.")
    apply_cmd.add_argument("--sharp-picture-style", choices=SHARP_PICTURE_STYLES,
                           help="Sharp Full Screen Picture: the Upscaling tab's style, written to \"Sharp Picture.ini\" "
                                "(ai-4k: the AI 4K Filter, the default; pixel-sharp: each game pixel a crisp block). "
                                "Default: kept as it is.")
    apply_cmd.add_argument("--sharp-picture-strength", type=_replace_percent_argument, default=None,
                           help="Sharp Full Screen Picture: the AI 4K Filter's Strength, 0 to 100 in steps of 5, "
                                "written to \"Sharp Picture.ini\" (lower keeps the original pixel art; higher is "
                                "smoother; 50 when the folder holds none). Default: kept as it is.")
    apply_cmd.add_argument("--sharp-picture-hd", type=int, choices=SHARP_PICTURE_HD_SCALES, default=None,
                           help="HD Graphics (the Upscaling tab): 0 Disabled (the default), 2 or 4: the game drawn on "
                                "the graphics card with its art made 2x or 4x, written to \"Sharp Picture.ini\" with "
                                "the art for that scale (needs Sharp Full Screen Picture's DLL in the build). Default: "
                                "kept as it is.")
    apply_cmd.add_argument("--custom-events-natural", choices=("on", "off"), default=None,
                           help="Custom Events: whether your custom events also come by themselves, in More Events' "
                                "draw (needs More Events). Default: kept as it is (off in a new folder).")
    apply_cmd.add_argument("--more-events-replace-percent", type=_replace_percent_argument, default=None,
                           metavar="PERCENT",
                           help="More Events: the chance, 0 to 100 in steps of 5, that a natural Random Event is one of "
                                "the added events instead (default "
                                f"{vf1_more_events.REPLACE_PERCENT_DEFAULT}; Owner's Defaults "
                                f"{vf1_more_events.REPLACE_PERCENT_OWNERS_DEFAULT}). Picked events never change. "
                                "Default: kept as it is.")
    # The Difficulty Sliders' numbers (vf1_sliders.py), used only while their rows are on (--enable <row>). A slider
    # not given keeps the number the modded folder's settings.ini already holds (else 1, the normal game).
    for slider in vf1_sliders.SLIDERS:
        apply_cmd.add_argument(slider.option, dest=slider.key, type=slider_argument(slider), default=None,
                               metavar="PERCENT" if slider.percent else "N",
                               help=f"{slider.name.replace('%', '%%')} ({slider.setting_id}): {slider.meaning}. "
                                    f"{slider.range[0]} to {slider.range[-1]}"
                                    f"{'%%' if slider.percent else ''}, default {slider.default}.")
    apply_cmd.add_argument("--content-filters", default=None, metavar="IDS",
                           help="The Content Filters to tick (ContentFilters), comma-separated F01..F28, or none. "
                                "Default: the ones the modded folder's settings.ini already holds.")
    apply_cmd.add_argument("--custom-events-dir", default=None, metavar="FOLDER",
                           help="The folder of Custom Events text files (CustomEvents). Default: the patcher's own "
                                "Custom Events folder.")
    apply_cmd.set_defaults(func=apply_manifest)

    settings_cmd = sub.add_parser("settings", help="List the settings the manifest declares.")
    settings_cmd.add_argument("--manifest", help="manifest.json (default: the one next to this script).")
    settings_cmd.add_argument("--json", help="Write the settings as JSON to this path.")
    settings_cmd.set_defaults(func=list_manifest_settings)

    restore_cmd = sub.add_parser("restore", help="Restore files from a patcher backup folder.")
    restore_cmd.add_argument("--backup-dir", required=True, help="Backup folder created by apply.")
    restore_cmd.add_argument("--game-dir", help="Restore destination. Defaults to the folder recorded in the backup; a different folder is refused unless --force-game-dir is given.")
    restore_cmd.add_argument("--force-game-dir", action="store_true", help="Allow --game-dir to differ from the folder the backup was taken from.")
    restore_cmd.add_argument("--log", help="Restore log JSON path. Defaults inside the backup folder.")
    restore_cmd.set_defaults(func=restore_backup)
    return parser


def _print_any_text() -> None:
    """stdout and stderr show a character they cannot hold as "?" instead of raising. Piped or redirected, Python
    writes them in the Windows code page (Windows-1252), which lacks most letters a folder's name may hold."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


def main(argv: list[str] | None = None) -> int:
    _print_any_text()
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except PatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
