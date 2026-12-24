"""No test resolves the real Documents folder (the owner's rule, 2026-12-17).

The patcher finds Documents three ways: vf1_patcher.documents_dir (SHGetFolderPathW, then a home-relative guess),
vf1_save_folder.documents_folder and vf1_save_backup.documents_folder (SHGetKnownFolderPath). tests/conftest.py points
all three at the test's own Documents folder (VF1_TEST_DOCUMENTS_ROOT, the same folder the native harnesses get), and
puts a guard on ctypes.windll.shell32: a Documents lookup through it never reaches Windows, and the test that made one
fails. The lookups themselves are tested here against a fake shell32.
"""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

import pytest

import conftest
import vf1_patcher as vp
import vf1_save_backup as sb
import vf1_save_folder as sf

GUARD = getattr(conftest, "REAL_DOCUMENTS_GUARD", None)        # None where there is no ctypes.windll (not Windows)
GUARD_NAMES = sorted(conftest._RealDocumentsGuard.NAMES)
windows = pytest.mark.skipif(sys.platform != "win32" or not hasattr(ctypes, "windll"),
                             reason="the lookups are Windows'")
guarded = pytest.mark.skipif(GUARD is None, reason="no ctypes.windll here, so no shell32 to guard (not Windows)")


def test_every_documents_lookup_is_the_tests_own_folder():
    documents = Path(os.environ["VF1_TEST_DOCUMENTS_ROOT"])
    assert documents.is_dir()
    assert GUARD is None or GUARD.calls == []
    assert vp.documents_dir() == documents
    assert sf.documents_folder() == documents
    assert sb.documents_folder() == documents
    assert vp.save_dir_for_exe("Virtual Families - Modded 1.5.exe") == documents / "LDW" / "Virtual Families - Modded 1"
    assert sf.save_root_for(Path("C:/nowhere/Virtual Families - Modded.exe")) == documents
    assert GUARD is None or GUARD.calls == []


@guarded
@pytest.mark.parametrize("name", GUARD_NAMES)
def test_the_guard_refuses_a_real_lookup_and_fails_the_test(name):
    guard = GUARD
    assert isinstance(ctypes.windll.shell32, type(guard))
    before = len(guard.calls)
    status = getattr(ctypes.windll.shell32, name)(None, 5, None, 0, None)
    assert status in (0, -2147467259)                           # FALSE / E_FAIL: Windows was never asked
    assert guard.calls[before:] == [name]
    with pytest.raises(pytest.fail.Exception, match="resolved the real Documents"):
        guard.check("this test")                               # what conftest does after every test
    del guard.calls[before:]                                    # this one was made on purpose


@guarded
def test_other_shell32_functions_still_reach_windows():
    assert ctypes.windll.shell32.IsUserAnAdmin() in (0, 1)


# ---------------------------------------------------------------- the lookups themselves, on a fake shell32
class _FakeShell32:
    """Answers the Documents lookups with `answer` (None: they fail), never asking Windows."""

    def __init__(self, answer: str | None):
        self.answer, self.calls = answer, []
        owner = self

        class _Fn:
            def __init__(self, name):
                self.name, self.argtypes, self.restype = name, None, None

            def __call__(self, *args):
                owner.calls.append(self.name)
                if owner.answer is None:
                    return -2147467259
                if self.name == "SHGetFolderPathW":
                    args[4].value = owner.answer
                else:                                           # SHGetKnownFolderPath(id, flags, token, byref(out))
                    args[3]._obj.value = owner.answer
                return 0

        self.SHGetFolderPathW = _Fn("SHGetFolderPathW")
        self.SHGetKnownFolderPath = _Fn("SHGetKnownFolderPath")


class _FakeOle32:
    def __init__(self):
        class _Free:
            argtypes = restype = None

            def __call__(self, pointer):
                return None                                     # the fake's string is Python's: nothing to free
        self.CoTaskMemFree = _Free()


@pytest.fixture
def fake_shell32(monkeypatch):
    def install(answer):
        fake = _FakeShell32(answer)
        monkeypatch.setattr(ctypes.windll, "shell32", fake)
        monkeypatch.setattr(ctypes.windll, "ole32", _FakeOle32())
        return fake
    return install


@windows
@pytest.mark.parametrize("lookup", ["patcher", "save_folder", "save_backup"])
def test_each_lookup_takes_what_windows_answers(fake_shell32, lookup):
    fake = fake_shell32(r"X:\Redirected\Documents")
    real = conftest.REAL_DOCUMENTS_LOOKUPS[lookup]
    assert real() == Path(r"X:\Redirected\Documents")
    assert fake.calls == ["SHGetFolderPathW" if lookup == "patcher" else "SHGetKnownFolderPath"]


@windows
@pytest.mark.parametrize("lookup", ["save_folder", "save_backup"])
def test_the_known_folder_lookups_never_guess(fake_shell32, lookup):
    fake_shell32(None)
    assert conftest.REAL_DOCUMENTS_LOOKUPS[lookup]() is None


@windows
def test_the_patchers_lookup_falls_back_to_the_home_folder(fake_shell32, monkeypatch, tmp_path):
    fake_shell32(None)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert conftest.REAL_DOCUMENTS_LOOKUPS["patcher"]() == Path.home() / "Documents"    # tmp_path, or a run's guard


# ------------------------------------------------------------------------------------------- a test's child Python
# conftest's redirect and guard live in the pytest process only; a test that starts another Python to run patcher
# code puts tests/child_documents.py's PRELUDE at the top of the child's script, which does the same in the child.
import ast  # noqa: E402
import subprocess  # noqa: E402

import child_documents  # noqa: E402

PATCHER = Path(__file__).resolve().parents[1] / "patcher"
TESTS = Path(__file__).resolve().parent

# Tests whose children run no patcher code that finds Documents (a build or check script, or pytest itself, under
# conftest): they need no PRELUDE, and run only a named script or module (no "-c").
NO_DOCUMENTS_CHILDREN = {
    "test_release_only.py": "pytest --collect-only, under conftest",
    "test_translation_pr_check.py": "scripts/translation_pr_check.py",
    "test_translation_pr_comment.py": "scripts/translation_pr_check.py",
    "test_unicode18.py": "scripts/build_vf1_unicode18.py",
    "test_vf1_text.py": "scripts/build_vf1_text_tables.py",
    "test_window_text.py": "tools/vf1_window_strings.py",
}


def _child(body: str, *args: str) -> subprocess.CompletedProcess:
    """``body`` in a child Python under PRELUDE."""
    return subprocess.run([sys.executable, "-I", "-c", child_documents.PRELUDE + body, str(PATCHER), *args],
                          capture_output=True, text=True, timeout=120)


def test_a_childs_documents_are_the_tests_own():
    done = _child("import vf1_patcher as vp, vf1_save_folder as sf, vf1_save_backup as sb\n"
                  "print(vp.documents_dir()); print(sf.documents_folder()); print(sb.documents_folder())\n")
    assert done.returncode == 0, done.stderr
    documents = os.environ["VF1_TEST_DOCUMENTS_ROOT"]
    assert done.stdout.splitlines() == [documents] * 3


def test_a_child_without_the_tests_documents_stops():
    env = {k: v for k, v in os.environ.items() if k != "VF1_TEST_DOCUMENTS_ROOT"}
    done = subprocess.run([sys.executable, "-I", "-c", child_documents.PRELUDE + "print('ran')\n", str(PATCHER)],
                          capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == child_documents.REAL_DOCUMENTS_EXIT and "ran" not in done.stdout


@guarded
@pytest.mark.parametrize("name", GUARD_NAMES)
def test_a_childs_real_lookup_is_refused_and_fails_it(name):
    done = _child("import ctypes\n"
                  f"print(ctypes.windll.shell32.{name}(None, 5, None, 0, None))\n")
    assert done.returncode == child_documents.REAL_DOCUMENTS_EXIT, (done.stdout, done.stderr)
    assert done.stdout.strip() in ("0", "-2147467259")          # FALSE / E_FAIL: Windows was never asked
    assert name in done.stderr


@guarded
def test_a_childs_other_shell32_functions_still_reach_windows():
    done = _child("import ctypes; print(ctypes.windll.shell32.IsUserAnAdmin())\n")
    assert done.returncode == 0 and done.stdout.strip() in ("0", "1"), done.stderr


def test_the_child_guard_refuses_what_conftests_refuses():
    assert all(repr(name) in child_documents.PRELUDE for name in GUARD_NAMES)


def _launches(tree: ast.AST):
    """Each [sys.executable, ...] list in ``tree``, with the function it is in (None: the module)."""
    def walk(node, function):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.List) and child.elts and ast.unparse(child.elts[0]) == "sys.executable":
                yield child, function
            yield from walk(child, child if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else function)
    yield from walk(tree, None)


def _assigned(scope: ast.AST, name: str) -> list[str]:
    """The source of each value assigned to ``name`` directly in ``scope`` (not in a function inside it)."""
    found = []

    def walk(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in child.targets):
                found.append(ast.unparse(child.value))
            if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                walk(child)
    walk(scope)
    return found


def _guarded_launch(tree: ast.AST, launch: ast.List, function) -> bool:
    """A launch uses child_documents in its arguments, or through a name assigned from it in its function (else
    the module)."""
    for element in launch.elts:
        if "child_documents." in ast.unparse(element):
            return True
        if isinstance(element, ast.Name):
            values = (_assigned(function, element.id) if function is not None else []) or _assigned(tree, element.id)
            if values and all("child_documents." in v for v in values):
                return True
    return False


def test_every_child_python_a_test_starts_gets_the_tests_documents():
    """The release run found tests/test_picture_preview.py's child building the patcher's window with no redirect:
    every [sys.executable, ...] a test starts uses child_documents, or (in NO_DOCUMENTS_CHILDREN's files) runs a
    named script or module, never "-c" code."""
    missing = []
    for path in sorted(TESTS.glob("test_*.py")):
        text = path.read_text(encoding="utf-8-sig")
        if "sys.executable" not in text:
            continue
        tree = ast.parse(text)
        for launch, function in _launches(tree):
            where = f"{path.name}:{launch.lineno}"
            if path.name in NO_DOCUMENTS_CHILDREN:
                if any(ast.unparse(e) == "'-c'" for e in launch.elts):
                    missing.append(where)
            elif not _guarded_launch(tree, launch, function):
                missing.append(where)
    assert missing == []


def test_the_launch_check_finds_an_unguarded_child():
    tree = ast.parse("import child_documents, subprocess, sys\n"
                     "GOOD = child_documents.PRELUDE + 'print(1)'\n"
                     "BAD = 'print(2)'\n"
                     "def test():\n"
                     "    subprocess.run([sys.executable, '-c', GOOD])\n"
                     "    subprocess.run([sys.executable, '-c', BAD])\n"
                     "    subprocess.run([sys.executable, '-c', child_documents.COMMAND_LINE])\n")
    assert [_guarded_launch(tree, launch, function) for launch, function in _launches(tree)] == [True, False, True]


def test_a_childs_home_is_the_tests_own():
    done = _child("import os; from pathlib import Path\n"
                  "print(Path.home()); print(os.environ['USERPROFILE']); print(os.environ['HOME'])\n")
    assert done.returncode == 0, done.stderr
    home = os.environ["VF1_TEST_DOCUMENTS_ROOT"] + "-home"
    assert done.stdout.splitlines() == [home] * 3


@guarded
def test_a_childs_real_lookups_never_reach_windows():
    """The patcher's own lookups (reloaded, so not redirected) in a child: each known-folder call is refused (none
    reaches Windows), the child fails, and the home-relative guess is the test's home."""
    done = _child("import importlib, vf1_patcher, vf1_save_backup, vf1_save_folder\n"
                  "for m in (vf1_patcher, vf1_save_backup, vf1_save_folder): importlib.reload(m)\n"
                  "print(vf1_patcher.documents_dir()); print(vf1_save_folder.documents_folder()); "
                  "print(vf1_save_backup.documents_folder())\n")
    assert done.returncode == child_documents.REAL_DOCUMENTS_EXIT, (done.stdout, done.stderr)
    home = Path(os.environ["VF1_TEST_DOCUMENTS_ROOT"] + "-home")
    assert done.stdout.splitlines() == [str(home / "Documents"), "None", "None"]
    assert done.stderr.count("SHGetFolderPathW") == 1 and done.stderr.count("SHGetKnownFolderPath") == 2
