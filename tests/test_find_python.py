"""find_python.bat, which both launchers call: it finds a Python by running it, offers to install one with winget and
the optional numpy with that Python's own pip, and installs nothing without a Yes. Each test runs the real file under
cmd.exe on a pretend PC: a PATH, program folders and stand-in commands of its own. Nothing is installed.
Shared by the Virtual Families patchers byte for byte."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = next(p for p in (ROOT / "patcher" / "find_python.bat", ROOT / "src" / "find_python.bat") if p.is_file())
SYSTEM = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
pytestmark = pytest.mark.skipif(os.name != "nt", reason="runs a .bat file under cmd.exe")

# a stand-in Python: writes each command line down; answers the version check with 0, "find numpy" and pip as told
PYTHON = """@echo off
>>"{log}" echo {name} %*
echo %* | "{findstr}" /c:"-m pip" >nul && exit /b {pip}
echo %* | "{findstr}" /c:"find_spec" >nul && exit /b {numpy}
exit /b {works}
"""
# the same, but its other commands (those that read and write numpy.txt) run in this test's Python, which is told that
# its folder is a pretend one: the real one is never written down, so nothing can be uninstalled from it
REAL = PYTHON.replace("exit /b {works}", '"{python}" "{shim}" %*')
SHIM = """import sys
sys.prefix = {prefix!r}
if "-c" in sys.argv:
    exec(sys.argv[sys.argv.index("-c") + 1])
"""


NOT_LISTED = -1978335212          # what the real winget ends "list" with when the program is not installed
CRASHED = -1073741819


class Pc:
    def __init__(self, tmp: Path) -> None:
        self.bin, self.local, self.programs = tmp / "bin", tmp / "Local App Data", tmp / "Program Files"
        self.files, self.log = tmp / "Patcher Files (new)", tmp / "log.txt"
        for folder in (self.bin, self.local, self.programs, self.files):
            folder.mkdir()
        self.log.write_text("")
        self.prefix, self.shim = tmp / "Pyth\u00f6n f\u00fcr mich", tmp / "shim.py"
        self.shim.write_text(SHIM.format(prefix=str(self.prefix)), encoding="utf-8")
        shutil.copyfile(SOURCE, self.files / "find_python.bat")
        self.launcher = tmp / "launch.bat"
        self.launcher.write_text(f'@echo off\r\nsetlocal\r\ncall "{self.files}\\find_python.bat" %1\r\n'
                                 'echo RESULT=[%VF_PY%] manager=%PYTHON_MANAGER_AUTOMATIC_INSTALL%\r\n', newline="")

    def python(self, name: str, works: int = 0, numpy: int = 0, pip: int = 0, real: bool = False) -> None:
        (self.bin / f"{name}.cmd").write_text((REAL if real else PYTHON).format(
            python=sys.executable, shim=self.shim, log=self.log, name=name, findstr=SYSTEM / "findstr.exe", works=works, numpy=numpy, pip=pip))

    def winget(self, installs: str = "", there: bool = False, code: int = 0) -> None:
        """A stand-in winget that "installs" by putting `installs`.cmd on the PATH; there: Windows already lists it."""
        self.python("new", numpy=0)
        (self.bin / "new.cmd").replace(self.bin / "new.txt")
        copy = f'copy "{self.bin}\\new.txt" "{self.bin}\\{installs}.cmd" >nul\n' if installs else ""
        (self.bin / "winget.cmd").write_text(
            f'@echo off\n>>"{self.log}" echo winget %*\nif "%1"=="list" exit /b {0 if there else NOT_LISTED}\n'
            f'if "%1"=="uninstall" exit /b {code}\n{copy}exit /b {code}\n')

    def run(self, mode: str, answers: str = "") -> str:
        """answers: a letter for each question."""
        env = dict(os.environ, PATH=f"{self.bin};{SYSTEM}", LOCALAPPDATA=str(self.local),
                   ProgramFiles=str(self.programs))
        typed = self.files.parent / "typed.txt"       # a file: from a pipe the first "set /p" takes every line at once
        typed.write_text("".join(a + "\n" for a in answers))
        with typed.open("rb") as stdin:
            done = subprocess.run(["cmd.exe", "/c", str(self.launcher), mode], stdin=stdin, capture_output=True,
                                  text=True, timeout=60, env=env)
        return done.stdout

    @property
    def record(self) -> Path:
        return self.local / "Virtual Families Patchers"

    @property
    def commands(self) -> str:
        return self.log.read_text()


@pytest.fixture
def pc(tmp_path):
    return Pc(tmp_path)


def test_py_is_used_first_and_nothing_is_asked(pc):
    pc.python("py")
    pc.python("python")
    out = pc.run("gui")
    assert "RESULT=[py -3]" in out and "Type Y or N" not in out
    assert "manager=false" in out, "Python's install manager must not install by itself"


def test_a_py_and_a_store_python_that_do_not_run_are_passed_over(pc):
    pc.python("py", works=1)
    pc.python("python", works=9009)
    folder = pc.local / "Programs" / "Python" / "Python313"
    folder.mkdir(parents=True)
    out = pc.run("apply", "N")
    assert "RESULT=[]" in out and "Python 3.9 or newer" in out


def test_python_on_the_path_is_enough_without_py(pc):
    pc.python("python")
    assert "RESULT=[python]" in pc.run("gui")


@pytest.mark.parametrize("folder", [r"%LOCALAPPDATA%\Programs\Python\Python3*",
                                    r"%LOCALAPPDATA%\Python\pythoncore-3*", r"%ProgramFiles%\Python3*"])
def test_every_usual_folder_is_searched_by_the_finder_and_the_uninstaller(folder):
    """An installed Python need not be on this window's PATH, as right after its install."""
    assert SOURCE.read_text(encoding="ascii").count(f'in ("{folder}") do call %1 ') == 1


def test_a_python_that_crashes_is_passed_over(pc):
    pc.python("py", works=CRASHED)
    pc.python("python")
    assert "RESULT=[python]" in pc.run("gui")


def test_no_python_and_no_winget_gives_the_address(pc):
    out = pc.run("gui")
    assert "https://www.python.org/downloads/" in out and "Type Y or N" not in out and "RESULT=[]" in out


@pytest.mark.parametrize("answer", ["N", ""])
def test_nothing_is_installed_without_a_yes(pc, answer):
    pc.winget("python")
    out = pc.run("gui", answer)
    assert "Install Python 3.13 now" in out and "https://www.python.org/downloads/" in out and "RESULT=[]" in out
    assert "winget" not in pc.commands


def test_a_yes_installs_python_and_goes_on_with_it(pc):
    pc.winget("python")
    out = pc.run("gui", "Y")
    assert "winget install --id Python.Python.3.13 --exact --source winget" in pc.commands
    assert "RESULT=[python]" in out


def test_an_install_that_did_not_work_is_said_once(pc):
    pc.winget("")
    out = pc.run("gui", "Y")
    assert out.count("Install Python 3.13 now") == 1 and pc.commands.count("winget install") == 1
    assert "still cannot be found" in out and "RESULT=[]" in out


def test_numpy_yes_uses_the_python_that_was_found(pc):
    pc.python("python", numpy=1)
    out = pc.run("gui", "Y")
    assert "python -m pip install --only-binary :all: numpy" in pc.commands and "RESULT=[python]" in out


def test_numpy_no_is_remembered_and_the_patcher_still_opens(pc):
    pc.python("python", numpy=1)
    out = pc.run("gui", "N")
    assert "Install numpy now" in out and "RESULT=[python]" in out and "-m pip" not in pc.commands
    assert (pc.files / "numpy not wanted.txt").is_file()
    again = pc.run("gui")
    assert "Install numpy now" not in again and "RESULT=[python]" in again


def test_numpy_without_an_answer_or_a_failed_install_changes_nothing(pc):
    pc.python("python", numpy=1, pip=1)
    assert "RESULT=[python]" in pc.run("gui", "")
    assert not (pc.files / "numpy not wanted.txt").exists() and "-m pip" not in pc.commands
    out = pc.run("gui", "Y")
    assert "numpy was not installed" in out and "RESULT=[python]" in out


def test_a_pip_that_crashes_is_a_failed_install(pc):
    pc.python("python", numpy=1, pip=CRASHED)
    assert "numpy was not installed" in pc.run("gui", "Y") and not pc.record.exists()


def test_the_apply_launcher_asks_for_no_tkinter_and_no_numpy(pc):
    pc.python("python", numpy=1)
    out = pc.run("apply")
    assert "numpy" not in out and "tkinter" not in pc.commands and "RESULT=[python]" in out
    assert "tkinter" in (pc.run("gui", "N"), pc.commands)[1]


def test_only_an_install_that_the_patcher_made_is_written_down(pc):
    pc.winget("python", there=True)                      # Windows already had one: winget only mended or updated it
    pc.run("gui", "Y")
    assert not pc.record.exists()
    (pc.bin / "python.cmd").unlink()
    pc.winget("python", code=NOT_LISTED)
    pc.run("gui", "Y")
    assert not pc.record.exists()
    (pc.bin / "python.cmd").unlink()
    pc.winget("python")
    pc.run("gui", "Y")
    assert (pc.record / "python.txt").is_file() and not (pc.record / "numpy.txt").exists()


def test_uninstall_with_nothing_installed_by_the_patcher_does_nothing(pc):
    pc.winget("python")
    pc.python("python")
    out = pc.run("remove", "YY")
    assert "nothing to uninstall" in out and "Type Y or N" not in out and pc.commands == ""


def test_uninstall_removes_numpy_from_the_python_that_got_it(pc):
    pc.python("py")                                       # another Python, found first
    pc.python("python", numpy=1, real=True)
    (pc.bin / "py.cmd").rename(pc.bin / "py.txt")
    pc.run("gui", "Y")
    assert (pc.record / "numpy.txt").read_text(encoding="utf-8") == str(pc.prefix)
    pc.python("py", works=1)
    out = pc.run("remove", "Y")
    assert "python -m pip uninstall --yes numpy" in pc.commands and "py -m pip" not in pc.commands
    assert "numpy was uninstalled" in out and "Uninstall Python" not in out and not pc.record.exists()


def test_uninstall_asks_about_python_and_keeps_it_on_a_no(pc):
    pc.winget("python")
    pc.run("gui", "Y")
    for answer in ("N", ""):
        assert "Uninstall Python 3.13?" in pc.run("remove", answer)
        assert "winget uninstall" not in pc.commands and (pc.record / "python.txt").is_file()
    out = pc.run("remove", "Y")
    assert "winget uninstall --id Python.Python.3.13 --exact --source winget" in pc.commands
    assert "Python 3.13 was uninstalled" in out and not pc.record.exists()


def test_a_failed_uninstall_is_said_and_can_be_tried_again(pc):
    pc.winget("python")
    pc.run("gui", "Y")
    pc.winget(code=NOT_LISTED)
    assert "Python was not uninstalled" in pc.run("remove", "Y") and (pc.record / "python.txt").is_file()


def test_numpy_whose_python_is_gone_is_left_alone(pc):
    pc.python("python", numpy=1, real=True)
    pc.run("gui", "Y")
    (pc.bin / "python.cmd").unlink()
    out = pc.run("remove", "Y")
    assert "was not found, so numpy was left alone" in out and "uninstall" not in pc.commands
    assert (pc.record / "numpy.txt").is_file()


def _two_pythons(pc):
    """numpy written down for another Python (this one, on the PATH) and for the patcher's own Python 3.13."""
    pc.winget("python")
    pc.run("gui", "Y")
    pc.python("python", numpy=1, real=True)
    pc.record.joinpath("numpy.txt").write_text("C:\\Older Python", encoding="utf-8")
    pc.run("gui", "Y")


def test_each_python_that_got_numpy_keeps_its_own_line(pc):
    _two_pythons(pc)
    assert set((pc.record / "numpy.txt").read_text(encoding="utf-8").splitlines()) == {"C:\\Older Python", str(pc.prefix)}
    out = pc.run("remove", "YN")
    assert "numpy was uninstalled" in out and (pc.record / "python.txt").is_file()
    assert (pc.record / "numpy.txt").read_text(encoding="utf-8") == "C:\\Older Python"


def test_uninstalling_python_forgets_no_numpy_in_another_python(pc):
    _two_pythons(pc)
    out = pc.run("remove", "NY")
    assert "Python 3.13 was uninstalled" in out and "pip uninstall" not in pc.commands
    assert str(pc.prefix) in (pc.record / "numpy.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(p.name for p in pc.record.iterdir()) == ["numpy.txt"]


@pytest.mark.parametrize("inside", ["", "Scripts"])
def test_numpy_is_found_in_a_python_that_left_the_path(pc, inside):
    """Such as a virtual environment that is no longer active: numpy.txt says where it is."""
    pc.python("python", numpy=1, real=True)
    pc.run("gui", "Y")
    (pc.prefix / inside).mkdir(parents=True)
    (pc.bin / "python.cmd").replace(pc.prefix / inside / "python.exe.cmd")      # cmd.exe runs it as ...\\python.exe
    out = pc.run("remove", "Y")
    assert "python -m pip uninstall --yes numpy" in pc.commands
    assert "numpy was uninstalled" in out and not pc.record.exists()


def test_a_no_is_not_asked_again_for_the_same_python(pc):
    pc.python("python", numpy=1, real=True)
    pc.run("gui", "Y")
    pc.python("py", numpy=1, real=True)                   # the same Python under its other name
    assert pc.run("remove", "NY").count("Uninstall numpy from it?") == 1 and "pip uninstall" not in pc.commands


@pytest.mark.parametrize("answer", ["x", '"', "&", "Y & echo RAN"])
def test_another_answer_is_no_yes(pc, answer):
    pc.python("python", numpy=1)
    out = pc.run("gui", [answer])
    assert "-m pip" not in pc.commands and "RESULT=[python]" in out and "\nRAN" not in out


def test_nothing_that_can_beep_is_used():
    code = [x for x in SOURCE.read_text(encoding="ascii").splitlines() if not x.startswith("rem ")]
    assert not any("choice" in x.lower() or "\a" in x for x in code)


def test_the_file_is_plain_crlf_text(pc):
    data = SOURCE.read_bytes()
    data.decode("ascii")
    assert data.count(b"\n") == data.count(b"\r\n"), "cmd.exe can miss a label in a file without CRLF"
    code = b"\n".join(x for x in data.split(b"\r\n") if not x.startswith(b"rem "))
    assert b"if errorlevel" not in code and b"if not errorlevel" not in code, "they miss winget's negative exit codes"
    indented = [x for x in data.split(b"\r\n") if x.startswith(b" ")]
    assert not any(b"%errorlevel%" in x.lower() for x in indented), "in a ( ) block it is the code from before the block"
    assert data.count(b"sys.version_info >= (3, 9)") == 2
