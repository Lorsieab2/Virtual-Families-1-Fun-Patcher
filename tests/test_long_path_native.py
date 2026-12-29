"""Every DLL's file call on a save's path, past MAX_PATH too (native/common/long_path.h, the Virtual Families 2
patcher's PR #790 ported).

A save folder deep enough puts the patcher's files beside the game's save (its sidecars, their temporary and
set-aside names, the logs) past MAX_PATH (260), where every ANSI file call fails. long_path.h makes each call the
very ANSI call it was below VF2_LONG_FROM (248) and the wide call on the "\\\\?\\" long form at or past it. Here:
its harness on the real file system (made, written, read, appended, moved, looked at, listed, removed past 260; a
short path the ANSI call unchanged; a cp1252 folder converted as the ANSI call converts it), and the source scan that
fails if any native source but the helper calls an ANSI file function.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

import vf1_long_paths as lp

NATIVE = ROOT / "native"
HELPER = NATIVE / "common" / "long_path.h"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")

LONG_HARNESS = r'''// The test harness of native/common/long_path.h (tests/test_long_path_native.py). Never shipped.
// One question a line on stdin, its fields separated by tabs; one answer a line on stdout: "ok ..." or "error <n>".
//   form <path>                the long form (in the ANSI code page)
//   mkdir <path>               vf2_long_CreateDirectory
//   rmdir <path>               vf2_long_RemoveDirectory
//   write <path> <text>        vf2_long_CreateFile (CREATE_ALWAYS), the text written
//   read <path>                vf2_long_CreateFile (OPEN_EXISTING): the text
//   append <path> <text>       vf2_long_CreateFile (FILE_APPEND_DATA, OPEN_ALWAYS)
//   move <from> <to> <flags>   vf2_long_MoveFileEx
//   attributes <path>          vf2_long_GetFileAttributes
//   attributesex <path>        vf2_long_GetFileAttributesEx: the attributes and the size
//   setattributes <path> <n>   vf2_long_SetFileAttributes
//   find <path>                vf2_long_find: the attributes
//   list <folder>              vf2_long_find_first / vf2_long_find_next on "<folder>\*": the names, sorted by the OS
//   delete <path>              vf2_long_DeleteFile
#include "long_path.h"
#include <stdio.h>
#include <stdlib.h>

static char Line[8192];

static void Answer(BOOL ok) {
    if (ok) printf("ok\n");
    else printf("error %lu\n", GetLastError());
}

int main() {
    while (fgets(Line, sizeof(Line), stdin)) {
        char *field[4] = {Line, 0, 0, 0};
        int count = 1;
        for (char *p = Line; *p; ++p) {
            if (*p == '\r' || *p == '\n') { *p = 0; break; }
            if (*p == '\t' && count < 4) { *p = 0; field[count++] = p + 1; }
        }
        if (!lstrcmpA(field[0], "form") && count == 2) {
            wchar_t wide[VF2_LONG_ROOM];
            char narrow[4 * VF2_LONG_ROOM];
            unsigned n = vf2_long_form(field[1], vf2_long_len(field[1]), wide, VF2_LONG_ROOM);
            if (!n) { printf("error 0\n"); }
            else {
                WideCharToMultiByte(CP_ACP, 0, wide, -1, narrow, sizeof(narrow), 0, 0);
                printf("ok %s\n", narrow);
            }
        } else if (!lstrcmpA(field[0], "mkdir") && count == 2) {
            Answer(vf2_long_CreateDirectory(field[1], 0));
        } else if (!lstrcmpA(field[0], "rmdir") && count == 2) {
            Answer(vf2_long_RemoveDirectory(field[1]));
        } else if ((!lstrcmpA(field[0], "write") || !lstrcmpA(field[0], "append")) && count == 3) {
            int append = !lstrcmpA(field[0], "append");
            HANDLE h = vf2_long_CreateFile(field[1], append ? FILE_APPEND_DATA : GENERIC_WRITE, 0, 0,
                                           append ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
            DWORD put = 0;
            if (h == INVALID_HANDLE_VALUE) { Answer(FALSE); continue; }
            BOOL ok = WriteFile(h, field[2], vf2_long_len(field[2]), &put, 0);
            CloseHandle(h);
            Answer(ok);
        } else if (!lstrcmpA(field[0], "read") && count == 2) {
            char data[256];
            DWORD got = 0;
            HANDLE h = vf2_long_CreateFile(field[1], GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING,
                                           FILE_ATTRIBUTE_NORMAL, 0);
            if (h == INVALID_HANDLE_VALUE) { Answer(FALSE); continue; }
            ReadFile(h, data, sizeof(data) - 1, &got, 0);
            CloseHandle(h);
            data[got] = 0;
            printf("ok %s\n", data);
        } else if (!lstrcmpA(field[0], "move") && count == 4) {
            Answer(vf2_long_MoveFileEx(field[1], field[2], (DWORD)atoi(field[3])));
        } else if (!lstrcmpA(field[0], "attributes") && count == 2) {
            DWORD a = vf2_long_GetFileAttributes(field[1]);
            if (a == INVALID_FILE_ATTRIBUTES) Answer(FALSE);
            else printf("ok %lu\n", a);
        } else if (!lstrcmpA(field[0], "attributesex") && count == 2) {
            WIN32_FILE_ATTRIBUTE_DATA d;
            if (!vf2_long_GetFileAttributesEx(field[1], GetFileExInfoStandard, &d)) Answer(FALSE);
            else printf("ok %lu %lu\n", d.dwFileAttributes, d.nFileSizeLow);
        } else if (!lstrcmpA(field[0], "setattributes") && count == 3) {
            Answer(vf2_long_SetFileAttributes(field[1], (DWORD)atoi(field[2])));
        } else if (!lstrcmpA(field[0], "find") && count == 2) {
            DWORD a = 0, tag = 0;
            FILETIME t;
            if (!vf2_long_find(field[1], &a, &t, &tag)) Answer(FALSE);
            else printf("ok %lu\n", a);
        } else if (!lstrcmpA(field[0], "list") && count == 2) {
            char pattern[4096];
            WIN32_FIND_DATAA found;
            int wide = 0;
            lstrcpynA(pattern, field[1], (int)sizeof(pattern) - 3);
            lstrcatA(pattern, "\\*");
            HANDLE h = vf2_long_find_first(pattern, &found, &wide);
            if (h == INVALID_HANDLE_VALUE) { Answer(FALSE); continue; }
            printf("ok");
            do {
                if (found.cFileName[0] == '.' && (!found.cFileName[1] ||
                                                  (found.cFileName[1] == '.' && !found.cFileName[2]))) continue;
                printf(" %s", found.cFileName);
            } while (vf2_long_find_next(h, &found, wide));
            FindClose(h);
            printf(" (%s)\n", wide ? "wide" : "ansi");
        } else if (!lstrcmpA(field[0], "delete") && count == 2) {
            Answer(vf2_long_DeleteFile(field[1]));
        } else {
            printf("?\n");
        }
        fflush(stdout);
    }
    return 0;
}
'''


@pytest.fixture(scope="module")
def long_calls(tmp_path_factory):
    """native/common/long_path.h compiled into its harness (/W4 /WX, the DLLs' warnings), answering on stdin."""
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("long_path")
    source = out / "long_path_harness.cpp"
    source.write_text(LONG_HARNESS, encoding="utf-8")
    exe = out / "long_path_harness.exe"
    script = out / "build.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX /GS /I"{HELPER.parent}" "{source}" /Fo"{out}\\\\" /Fe"{exe}" '
        "/link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    r = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True,
                       env=dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}"))
    assert r.returncode == 0, r.stdout + r.stderr

    def ask(*lines: str) -> list[str]:
        r = subprocess.run([str(exe)], input=("\n".join(lines) + "\n").encode("mbcs"), capture_output=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.decode("mbcs").replace("\r\n", "\n").rstrip("\n").split("\n")
    return ask


def deep_under(base: Path, length: int) -> Path:
    deep = base
    while len(str(deep)) < length:
        deep = deep / ("f" * 40)
    return deep


def test_the_long_form_is_made_as_the_wipe_made_it(long_calls):
    """A drive path and a server's get the "\\\\?\\" prefix, "/" becomes "\\", no trailing "\\"; a path already in that
    form, or not a whole one, is kept as it is (vf1logs' IsLinkFolder made its long form the same way)."""
    asked = ["C:\\Users\\A\\Documents\\LDW\\VF1\\", "C:/Users/A/x.dat", "\\\\server\\share\\LDW\\x.dat",
             "\\\\?\\C:\\already\\x.dat", "relative\\x.dat", "C:\\Users\\A\\B\\..\\.\\x.dat",
             "C:\\Users\\A\\Save 1.\\x.dat", "\\\\server\\share\\LDW\\..\\x.dat"]
    assert long_calls(*[f"form\t{p}" for p in asked]) == [
        "ok \\\\?\\C:\\Users\\A\\Documents\\LDW\\VF1", "ok \\\\?\\C:\\Users\\A\\x.dat",
        "ok \\\\?\\UNC\\server\\share\\LDW\\x.dat", "ok \\\\?\\C:\\already\\x.dat", "ok relative\\x.dat",
        "ok \\\\?\\C:\\Users\\A\\x.dat", "ok \\\\?\\C:\\Users\\A\\Save 1\\x.dat", "ok \\\\?\\UNC\\server\\share\\x.dat"]


@pytest.mark.parametrize("length", [248, 253, 259])
def test_a_path_made_full_names_the_file_the_short_call_names(long_calls, tmp_path, length):
    """At 248 to 259 bytes (the ANSI call would still take it) the long form is made full first, as the ANSI call
    makes it (GetFullPathNameW): a ".." and a folder name ending in a dot reach the very file the short call would,
    never a "Save 1." folder only the "\\\\?\\" form can make (a review of the Virtual Families 2 patcher's #790)."""
    deep = tmp_path / ("d" * (200 - len(str(tmp_path))))
    lp.long_path(deep / "Save 1").mkdir(parents=True)
    head = f"{deep}\\Save 1.\\"
    dotted = head + "x" * (length - len(head))
    head_up = f"{deep}\\sub\\..\\"
    up = head_up + "y" * (length - len(head_up))
    assert len(dotted) == len(up) == length
    assert long_calls(f"write\t{dotted}\tdot", f"read\t{dotted}", f"write\t{up}\tup") == ["ok", "ok dot", "ok"]
    assert lp.long_path(deep / "Save 1" / ("x" * (length - len(head)))).read_bytes() == b"dot"
    assert "Save 1." not in os.listdir(lp.long_path(deep))      # (a path ending in a dot drops it: list instead)
    assert lp.long_path(deep / ("y" * (length - len(head_up)))).read_bytes() == b"up"
    assert "sub" not in os.listdir(lp.long_path(deep))


def test_every_call_works_past_max_path(long_calls, tmp_path):
    """A folder past MAX_PATH (and a file in it past it): made, written, read, appended, replaced by a move with the
    writers' flags, looked at, listed and removed, exactly as a short path is."""
    deep = deep_under(tmp_path, 300)
    folders = []
    at = deep
    while at != tmp_path:
        folders.insert(0, at)
        at = at.parent
    assert long_calls(*[f"mkdir\t{f}" for f in folders]) == ["ok"] * len(folders)
    assert lp.long_path(deep).is_dir()
    file, temp = deep / "Virtual Families1.ldw.dat", deep / "Virtual Families1.ldw.dat.tmp"
    assert long_calls(f"write\t{temp}\tnew", f"write\t{file}\told", f"move\t{temp}\t{file}\t9",
                      f"read\t{file}", f"append\t{file}\t+", f"read\t{file}") == ["ok", "ok", "ok", "ok new", "ok",
                                                                                   "ok new+"]
    assert not lp.long_path(temp).exists() and lp.long_path(file).read_bytes() == b"new+"
    said = long_calls(f"attributes\t{deep}", f"find\t{file}")[0].split()
    assert said[0] == "ok" and int(said[1]) & 16               # a folder; some disks add the archive bit
    attributes, size = long_calls(f"attributesex\t{file}")[0].split()[1:]
    assert not int(attributes) & 0x10 and size == "4"                     # a file (ARCHIVE or NORMAL), 4 bytes
    assert long_calls(f"setattributes\t{file}\t1", f"attributes\t{file}", f"setattributes\t{file}\t128") == \
        ["ok", "ok 1", "ok"]
    assert long_calls(f"list\t{deep}") == ["ok Virtual Families1.ldw.dat (wide)"]
    assert long_calls(f"move\t{file}\t{deep / 'aside.dat'}\t0", f"delete\t{deep / 'aside.dat'}",
                      f"read\t{file}") == ["ok", "ok", "error 2"]
    assert long_calls(f"mkdir\t{deep}") == ["error 183"]                  # ERROR_ALREADY_EXISTS, as it is
    assert long_calls(f"rmdir\t{deep}", f"attributes\t{deep}") == ["ok", "error 2"]


def test_a_short_path_is_the_ansi_call_unchanged(long_calls, tmp_path):
    """Below VF2_LONG_FROM the same ANSI call as before, with the same answers (an error stays that error)."""
    file = tmp_path / "x.dat"
    assert long_calls(f"write\t{file}\tshort", f"read\t{file}", f"list\t{tmp_path}", f"delete\t{file}",
                      f"delete\t{file}", f"read\t{tmp_path / 'none' / 'x.dat'}") == \
        ["ok", "ok short", "ok x.dat (ansi)", "ok", "error 2", "error 3"]
    text = HELPER.read_text(encoding="utf-8")
    short = "if (vf2_long_short(path)) return "
    for call, line in (("vf2_long_CreateFile", short + "CreateFileA(path, access, share, sa, disposition, flags, model);"),
                       ("vf2_long_MoveFileEx",
                        "if (vf2_long_short(from) && vf2_long_short(to)) return MoveFileExA(from, to, flags);"),
                       ("vf2_long_DeleteFile", short + "DeleteFileA(path);"),
                       ("vf2_long_GetFileAttributes", short + "GetFileAttributesA(path);"),
                       ("vf2_long_CreateDirectory", short + "CreateDirectoryA(path, sa);"),
                       ("vf2_long_GetFileAttributesEx", short + "GetFileAttributesExA(path, level, data);"),
                       ("vf2_long_RemoveDirectory", short + "RemoveDirectoryA(path);"),
                       ("vf2_long_SetFileAttributes", short + "SetFileAttributesA(path, attributes);")):
        body = re.search(rf"static __inline \w+ {call}\(.*?\n}}\n", text.replace("\r\n", "\n"), re.S)
        assert body and line in body.group(0), call
    assert "#define VF2_LONG_FROM 248 " in text


def test_a_non_ascii_save_folder_past_max_path(long_calls, tmp_path):
    """The game's paths are in the ANSI code page (cp1252 here): a save folder named with an accented letter is
    converted as the ANSI call converts it (CP_ACP), so the file lands in that very folder."""
    name = "Zo\u00eb \u00c5ngstr\u00f6m"
    try:
        name.encode("mbcs", "strict")
    except UnicodeEncodeError:
        pytest.skip("this code page has no \u00eb")
    deep = tmp_path / name / ("d" * (280 - len(str(tmp_path / name))))
    lp.long_path(deep).mkdir(parents=True)
    file = deep / "Virtual Families1.ldw.dat"
    assert long_calls(f"write\t{file}\tzo\u00eb", f"read\t{file}") == ["ok", "ok zo\u00eb"]
    assert lp.long_path(file).read_bytes() == "zo\u00eb".encode("mbcs")


def test_the_shared_helper_keeps_the_virtual_families_2_calls():
    """The calls the file both patchers share (native/vf1stats/family_stats.h) makes are the Virtual Families 2
    patcher's own names, so that file stays word for word."""
    text = HELPER.read_text(encoding="utf-8")
    for call in ("vf2_long_CreateFile", "vf2_long_MoveFileEx", "vf2_long_DeleteFile", "vf2_long_GetFileAttributes",
                 "vf2_long_CreateDirectory", "vf2_long_find", "vf2_long_form", "vf2_long_ascii"):
        assert re.search(rf"static __inline \w+ {call}\(", text), call
    assert "#define VF2_LONG_ROOM 768" in text


ANSI_FILE_CALL = re.compile(r"\b(CreateFileA|MoveFileExA|MoveFileA|GetFileAttributesA|GetFileAttributesExA|DeleteFileA|"
                            r"CreateDirectoryA|RemoveDirectoryA|FindFirstFileA|FindFirstFileExA|FindNextFileA|"
                            r"SetFileAttributesA|CopyFileA|ReplaceFileA)\s*\(")


def test_no_dll_makes_an_ansi_file_call_but_the_one_helper():
    """Every DLL's file call on a save's path goes by native/common/long_path.h (vf2_long_*): past MAX_PATH (a deep
    save folder) by its long form. Only the helper itself (its short path is the ANSI call unchanged) and the test
    harnesses (test programs, never shipped) call an ANSI file function; a DLL that called one again would silently
    lose its file past 260 characters."""
    sources = [p for p in NATIVE.rglob("*") if p.suffix in (".c", ".cpp", ".h", ".inc") and p.is_file()]
    assert len(sources) > 50
    found = []
    for p in sources:
        rel = p.relative_to(NATIVE).as_posix()
        if rel == "common/long_path.h" or "harness" in p.name:
            continue
        for k, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            code = line.split("//", 1)[0]
            if ANSI_FILE_CALL.search(code):
                found.append(f"{rel}:{k}: {line.strip()}")
    assert not found, "\n".join(found)


SHORT_WRITERS = ["vf1kids/vf1kids.cpp", "vf1revive/vf1revive.cpp", "vf1skin/vf1skin.cpp", "vf1logs/vf1logs.cpp",
                 "vf1fun/outfits.inc", "vf1fun/event_mail.inc", "vf1fun/time_skip.inc"]


@pytest.mark.parametrize("rel", SHORT_WRITERS)
def test_a_short_write_is_logged_as_one_never_with_a_stale_error(rel):
    """A review of the Virtual Families 2 patcher's #790: WriteFile that succeeds with fewer bytes than asked sets no
    Windows error, so GetLastError after it is stale (or a made-up ERROR_HANDLE_DISK_FULL). Every DLL with a log
    channel logs "short write (n of m bytes)" instead, and takes GetLastError right after the call that failed."""
    text = (NATIVE / rel).read_text(encoding="utf-8")
    code = "\n".join(line.split("//", 1)[0] for line in text.splitlines())
    assert "short write, " in code or "FunFileLogShort(" in code          # vf1fun: outfits.inc FunFileLogShort
    assert "ERROR_HANDLE_DISK_FULL" not in code
    assert not re.search(r"WriteFile\([^;]*\)\s*&&\s*\w+\s*==", code), "a short write folded into a failed call"