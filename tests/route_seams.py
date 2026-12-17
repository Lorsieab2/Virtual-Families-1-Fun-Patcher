"""The per-save router's Win32 questions (native/common/save_route.h), answered over an emulated DLL's in-memory file
system (tests/kids_emu.py worlds).

The router asks GetFileAttributesExA what is at a path (never following a link at its last part), FindFirstFileA on a
path itself for a reparse point's tag (a link: a junction or a symbolic link), and FindClose. A writer that wrote at the
older place because of a link appends one line to its own log (vf1_route_note): GetModuleHandleExW, GetModuleFileNameW,
then CreateFileW / WriteFile / CloseHandle on "<the DLL's name>.log"; those lines are kept in `notes`.

Each world's file system says what a path is through `kind_of(path)` ("file", "dir" or None), its last-write time
through `written(path)` and its size through `size(path)`; `links` holds the (case-folded) paths that are links.
"""
from __future__ import annotations

import struct

FILE_ATTRIBUTE_DIRECTORY, FILE_ATTRIBUTE_NORMAL, FILE_ATTRIBUTE_REPARSE_POINT = 0x10, 0x80, 0x400
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003          # a directory junction: its tag has the name-surrogate bit
ERROR_FILE_NOT_FOUND = 2
INVALID = 0xFFFFFFFF
NOTE_HANDLE = 0x7E7E0000                          # the router's log file, opened by vf1_route_note
FIND_HANDLE = 0x7E7E1000


def key(path: str) -> str:
    return path.replace("/", "\\").lower()


class RouteSeams:
    def __init__(self, emu, kind_of, set_error, written=None, size=None, dll_path=None):
        self.kind_of = kind_of
        self.error = 0                          # the last error the router's questions set (GetLastError below)

        def fail(code):
            self.error = code
            set_error(code)
        self.set_error = fail
        self.written = written or (lambda path: 0)
        self.size = size or (lambda path: 0)
        self.links: set[str] = set()
        self.notes: list[str] = []             # every line the router's log was given
        self.note_logs: list[str] = []         # the log file each was appended to
        self.asked: list[str] = []             # every path GetFileAttributesExA was asked about
        self.dll_path = dll_path or "C:\\Game\\Virtual Families 1 Patcher Files\\test.dll"
        self._bind(emu)

    def link(self, path: str):
        """`path` (a folder or a file the world has) becomes a link: a junction."""
        self.links.add(key(path))

    def watch_created(self) -> list[str]:
        """Every path CreateFileA is asked to open from now on (the world's own CreateFileA still answers): a test sees
        that nothing was opened at a link, a helper file's own place among them. Returns the list, kept up to date."""
        previous = self._emu.imports["CreateFileA"]
        created: list[str] = []

        def create(e):
            created.append(e.cstr(e.arg(0)))
            return previous(e)
        self._emu.imports["CreateFileA"] = create
        return created

    def _bind(self, emu):
        seams = self
        self._emu = emu
        previous = {name: emu.imports.get(name) for name in ("FindFirstFileA", "FindClose", "CreateFileW", "WriteFile",
                                                             "CloseHandle")}

        def attributes_ex(e):                       # GetFileAttributesExA(path, GetFileExInfoStandard, data)
            path = e.cstr(e.arg(0))
            seams.asked.append(path)
            what = seams.kind_of(path)
            if what is None:
                seams.set_error(ERROR_FILE_NOT_FOUND)
                return 0, 12
            attributes = FILE_ATTRIBUTE_DIRECTORY if what == "dir" else FILE_ATTRIBUTE_NORMAL
            if key(path) in seams.links:
                attributes |= FILE_ATTRIBUTE_REPARSE_POINT
            written = seams.written(path) if what == "file" else 0
            size = seams.size(path) if what == "file" else 0
            e.write(e.arg(2), struct.pack("<I8x8xQII", attributes, written, 0, size))
            return 1, 12

        def find_first(e):                          # on a path itself: the entry, with a link's reparse tag
            path = e.cstr(e.arg(0))
            if key(path) in seams.links:
                data = e.arg(1)
                e.write(data, b"\0" * 320)
                attributes = FILE_ATTRIBUTE_REPARSE_POINT | (
                    FILE_ATTRIBUTE_DIRECTORY if seams.kind_of(path) == "dir" else FILE_ATTRIBUTE_NORMAL)
                e.w32(data, attributes)
                e.w32(data + 36, IO_REPARSE_TAG_MOUNT_POINT)
                e.write(data + 44, path.rsplit("\\", 1)[-1].encode("latin-1") + b"\0")
                return FIND_HANDLE, 8
            if previous["FindFirstFileA"] is not None:
                return previous["FindFirstFileA"](e)
            seams.set_error(ERROR_FILE_NOT_FOUND)
            return INVALID, 8

        def find_close(e):
            if e.arg(0) == FIND_HANDLE:
                return 1, 4
            if previous["FindClose"] is not None:
                return previous["FindClose"](e)
            return 1, 4

        def module_ex(e):                           # GetModuleHandleExW(FROM_ADDRESS, address, module)
            e.w32(e.arg(2), 0x30000000)
            return 1, 12

        def module_file(e):                         # GetModuleFileNameW(module, buffer, size)
            text = (seams.dll_path + "\0").encode("utf-16-le")
            e.write(e.arg(1), text)
            return len(seams.dll_path), 12

        def create_w(e):
            path = e.wstr(e.arg(0))
            if path.lower().endswith(".log") and e.arg(4) == 4:      # OPEN_ALWAYS: the router's log, appended to
                seams.note_logs.append(path)
                return NOTE_HANDLE, 28
            if previous["CreateFileW"] is not None:
                return previous["CreateFileW"](e)
            return INVALID, 28

        def write_file(e):
            if e.arg(0) == NOTE_HANDLE:
                seams.notes.append(e.read(e.arg(1), e.arg(2)).decode("latin-1"))
                if e.arg(3):
                    e.w32(e.arg(3), e.arg(2))
                return 1, 20
            return previous["WriteFile"](e)

        def close(e):
            if e.arg(0) == NOTE_HANDLE:
                return 1, 4
            return previous["CloseHandle"](e)

        emu.imports.update({"GetFileAttributesExA": attributes_ex, "FindFirstFileA": find_first, "FindClose": find_close,
                            "CreateFileW": create_w, "WriteFile": write_file, "CloseHandle": close})
        emu.imports.setdefault("GetModuleHandleExW", module_ex)   # a world's own answers are kept
        emu.imports.setdefault("GetModuleFileNameW", module_file)
        emu.imports.setdefault("GetLastError", lambda e: (seams.error, 0))   # a world without one of its own


def over_history_files(emu, fs, dll_path=None) -> RouteSeams:
    """RouteSeams over tests/history_scenarios.py's FileSystem (case-folded keys, a last-write tick per file)."""
    def kind_of(path):
        k = fs.key(path)
        return "file" if k in fs.files else "dir" if k in fs.dirs else None
    return RouteSeams(emu, kind_of, lambda code: setattr(fs, "last_error", code),
                      written=lambda path: fs.files.times.get(fs.key(path), 0),
                      size=lambda path: len(fs.files[fs.key(path)]), dll_path=dll_path)


def helper_link(seams: RouteSeams, mkdir, file: str) -> tuple[str, list[str]]:
    """`file`'s helper file in the save's own folder ("<file>.tmp") made a junction (`mkdir` makes it a folder of the
    world), and CreateFileA watched from now on: (that helper's place, the paths CreateFileA is asked to open)."""
    helper = file + ".tmp"
    mkdir(helper)
    seams.link(helper)
    return helper, seams.watch_created()


def helper_line(own_helper: str, older_file: str) -> str:
    """The line a native writer logs after writing `older_file`'s helper ("<file>.tmp") in the older place because
    its own place in the save's own folder (`own_helper`) is a link: vf1_save_layout.log_written of that helper."""
    return link_line(own_helper, older_file + ".tmp")


def link_line(link: str, path: str) -> str:
    """The line a native writer logs after writing `path` (the older place) because of a link at `link`: the Python
    router's own words (vf1_save_layout.LINK_WRITTEN), its paths relative to the save folder, as log_written gives them."""
    from pathlib import PureWindowsPath
    import vf1_save_layout as layout
    old = PureWindowsPath(path)
    save = old.parents[2]
    return layout.LINK_WRITTEN.format(link=PureWindowsPath(link).relative_to(save), file=old.name,
                                      older=old.parent.relative_to(save)) + "\r\n"


ERROR_SHARING_VIOLATION = 32
# Windows' own English words for the errors these tests make a set-aside meet (save_route.h vf1_route_error_words).
ASIDE_WORDS = {
    5: "Access is denied",
    ERROR_SHARING_VIOLATION: "The process cannot access the file because it is being used by another process",
    183: "Cannot create a file when that file already exists",
    206: "The filename or extension is too long",
}


def aside_line(path: str, error: int) -> str:
    """The line a DLL logs when it could not set the unreadable file `path` aside (save_route.h
    vf1_route_aside_failed): the file, Windows' error and its words, and that it was kept where it is."""
    return (f"The unreadable file {path} could not be set aside (Windows error {error}: {ASIDE_WORDS[error]}), "
            "so it was kept where it is.\r\n")


def earlier_aside_line(path: str, error: int) -> str:
    """The line a DLL logs when it could not set an earlier family's file `path` aside (".earlier-<k>.dat": vf1last,
    vf1slots; save_route.h vf1_route_earlier_aside_failed): the file, Windows' error and its words, and that it was
    kept where it is."""
    return (f"The earlier family's file {path} could not be set aside (Windows error {error}: {ASIDE_WORDS[error]}), "
            "so it was kept where it is.\r\n")


def held_open(seams: RouteSeams, path: str, error: int = ERROR_SHARING_VIOLATION) -> list[tuple[str, str]]:
    """`path` held open by another program that lets it be read but not renamed (no FILE_SHARE_DELETE): from now on
    every MoveFileExA of it fails with ERROR_SHARING_VIOLATION, as Windows answers, and nothing moves (`error` 5,
    access denied: a folder the player may not change). Returns the refused moves (from, to), kept up to date."""
    emu = seams._emu
    previous = emu.imports["MoveFileExA"]
    refused: list[tuple[str, str]] = []

    def move(e):
        source = e.cstr(e.arg(0))
        if key(source) == key(path):
            refused.append((source, e.cstr(e.arg(1))))
            seams.set_error(error)
            return 0, 12
        return previous(e)
    emu.imports["MoveFileExA"] = move
    return refused


def watch_moves(emu, fs) -> list[tuple[str, str, int]]:
    """Every MoveFileExA from now on (the world's own still answers): (source, destination, its answer), the paths
    case-folded by `fs.key`. A test sees that a move was asked for and whether it succeeded."""
    previous = emu.imports["MoveFileExA"]
    moves: list[tuple[str, str, int]] = []

    def move(e):
        src, dst = fs.key(e.cstr(e.arg(0))), fs.key(e.cstr(e.arg(1)))
        answer = previous(e)
        moves.append((src, dst, answer[0]))
        return answer
    emu.imports["MoveFileExA"] = move
    return moves
