"""The test-only Documents seam (native/common/save_folder.h): no test harness ever asks Windows for Documents.

The owner's rule (2026-12-17): nothing may read or write the real Documents folder (nor anything under OneDrive) while
the tests run. The native harnesses compile native/vf1fun/vf1fun.cpp, whose save folder (native/common/save_folder.h)
is "<Documents>\\LDW\\<the exe's name>". Built with /DVF1_TEST_DOCUMENTS_ROOT (every harness compile line in tests/,
this file checks), save_folder.h answers instead with the folder the VF1_TEST_DOCUMENTS_ROOT environment variable names
(tests/conftest.py: a fresh folder under the test's tmp folder), or with no folder at all when none is named; and every
real Documents lookup (SHGetSpecialFolderPath, SHGetFolderPath, SHGetKnownFolderPath and the ID-list forms) written
after the header in the harness is trapped: the process prints which one ran and ends with exit code 0x7D0C.

No native/build*.bat defines it, so the shipped DLLs are byte for byte what they were without the seam.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT

VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
HEADER = ROOT / "native" / "common" / "save_folder.h"
SEAM = "VF1_TEST_DOCUMENTS_ROOT"
TRAPPED_EXIT = 0x7D0C
# Every Windows Documents lookup: none of these names may be in a seam-built harness (as an import, or as a string
# GetProcAddress could use).
REAL_LOOKUPS = (b"SHGetSpecialFolderPath", b"SHGetFolderPath", b"SHGetKnownFolderPath", b"SHGetKnownFolderIDList",
                b"SHGetFolderLocation", b"SHGetSpecialFolderLocation")


def _cl_lines(bat: Path) -> list[str]:
    return [line for line in bat.read_text(encoding="utf-8").splitlines() if re.match(r"\s*cl\s", line)]


def test_the_seam_is_test_only():
    """No shipped DLL is built with the seam: every DLL line (cl ... /LD) of every native\\build*.bat leaves it out,
    and so do the release scripts. A build script's test harness (an .exe it makes beside the DLL for the tests, e.g.
    build_gamelog.bat's game_log_harness.exe) is built with it, as every harness in tests/ is."""
    header = HEADER.read_text(encoding="utf-8")
    assert f"#ifdef {SEAM}" in header
    dll_lines = harness_lines = 0
    for bat in sorted((ROOT / "native").glob("build*.bat")):
        for line in _cl_lines(bat):
            if re.search(r"/LD\b", line):
                dll_lines += 1
                assert SEAM not in line, f"a shipped DLL built with the test seam: {bat.name}: {line}"
            else:
                harness_lines += 1
                assert f"/D{SEAM}" in line, f"a test harness built without the seam: {bat.name}: {line}"
    assert dll_lines >= 20 and harness_lines >= 7
    assert any("game_log_harness" in line and f"/D{SEAM}" in line for line in _cl_lines(ROOT / "native" /
                                                                                       "build_gamelog.bat"))
    for py in ("tools/package_release.py", "scripts/build_release.py"):
        if (ROOT / py).is_file():
            assert SEAM not in (ROOT / py).read_text(encoding="utf-8"), py


def test_every_native_harness_is_built_with_the_seam():
    """Every compile line in tests/ that makes a program (an .exe run as a real process) defines the seam. (A /LD
    line makes a DLL the emulators run, where no Windows Documents lookup is ever reached.)"""
    missing = []
    for path in sorted((ROOT / "tests").glob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "cl /nologo" in line and not re.search(r"/LD\b", line) and f"/D{SEAM}" not in line:
                missing.append(f"{path.name}:{number}: {line.strip()}")
    assert not missing, "a native harness built without the Documents seam:\n" + "\n".join(missing)


HARNESS = r'''
#include "@HEADER@"
#include <stdio.h>

int wmain(int argc, wchar_t **argv) {
    (void)argv;
#ifdef TRY_THE_REAL_ONE
    wchar_t docs[MAX_PATH];
    PWSTR known = 0;
    if (argc > 1 && lstrcmpW(argv[1], L"known") == 0)
        printf("%ld\n", (long)SHGetKnownFolderPath(FOLDERID_Documents, 0, NULL, &known));
    else if (argc > 1 && lstrcmpW(argv[1], L"folder") == 0)
        printf("%ld\n", (long)SHGetFolderPathW(NULL, CSIDL_PERSONAL, NULL, 0, docs));
    else
        printf("%d\n", (int)SHGetSpecialFolderPathW(NULL, docs, CSIDL_PERSONAL, FALSE));
    printf("the real lookup ran\n");
    return 0;
#else
    wchar_t out[MAX_PATH];
    int ok = vf_save_folder_w(out, MAX_PATH, argc > 1);
    printf("%d|%ls\n", ok, ok ? out : L"");
    return 0;
#endif
}
'''


@pytest.fixture(scope="module")
def harnesses(tmp_path_factory):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    tmp = tmp_path_factory.mktemp("documents_seam")
    (tmp / "seam.cpp").write_text(HARNESS.replace("@HEADER@", HEADER.as_posix()), encoding="utf-8")
    script = tmp / "build.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cd /d "{tmp}"\r\n'
        "cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX seam.cpp /Foseam.obj /Feseam.exe "
        "/link kernel32.lib shell32.lib || exit /b 1\r\n"
        "cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /DTRY_THE_REAL_ONE /O2 /MT /EHsc /W4 /WX /wd4702 seam.cpp /Fotrap.obj /Fetrap.exe "
        "/link kernel32.lib shell32.lib || exit /b 1\r\n", encoding="ascii")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" \
        / "Installer"
    env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, env=env)
    assert build.returncode == 0, build.stdout + build.stderr
    return tmp / "seam.exe", tmp / "trap.exe"


def test_a_harness_never_links_a_real_documents_lookup(harnesses):
    data = harnesses[0].read_bytes()
    assert not [name for name in REAL_LOOKUPS if name in data]


def test_the_harness_documents_is_the_folder_the_test_gives(harnesses, tmp_path):
    documents = tmp_path / "My Documents"
    documents.mkdir()
    env = dict(os.environ, VF1_TEST_DOCUMENTS_ROOT=str(documents))
    run = subprocess.run([str(harnesses[0]), "make"], capture_output=True, text=True, env=env, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == f"1|{documents}\\LDW\\seam"
    assert (documents / "LDW" / "seam").is_dir()                     # made there, as the game makes it


def test_with_no_folder_given_there_is_no_documents(harnesses):
    env = {k: v for k, v in os.environ.items() if k.upper() != SEAM}
    run = subprocess.run([str(harnesses[0])], capture_output=True, text=True, env=env, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "0|"                                # never the real one in its place


@pytest.mark.parametrize("which", ["special", "folder", "known"])
def test_a_real_documents_lookup_in_a_harness_ends_it(harnesses, which):
    run = subprocess.run([str(harnesses[1]), which], capture_output=True, text=True, timeout=60)
    assert run.returncode == TRAPPED_EXIT
    assert "the real lookup ran" not in run.stdout
    assert "real Documents lookup" in run.stderr
    assert not [name for name in REAL_LOOKUPS if name in harnesses[1].read_bytes()]   # trapped at compile time
