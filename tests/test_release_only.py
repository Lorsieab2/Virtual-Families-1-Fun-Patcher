"""Every entry of RELEASE_ONLY (tests/conftest.py) names a test that really exists, so a rename can never
quietly turn a release-only test back into an ordinary one or leave a dead entry behind."""
import ast
import importlib
import os
import subprocess
import sys

from conftest import RELEASE_ONLY, ROOT


def skips_itself(file: str) -> bool:
    """The module's own top-level pytest.importorskip skips all of it here (an optional package is not installed),
    so none of its tests can be collected; they still exist."""
    for node in ast.parse((ROOT / file).read_text(encoding="utf-8")).body:
        call = getattr(node, "value", None)
        if isinstance(call, ast.Call) and ast.unparse(call.func) == "pytest.importorskip":
            try:
                importlib.import_module(ast.literal_eval(call.args[0]))
            except ImportError:
                return True
    return False


def missing_entries(entries) -> list[str]:
    entries = [entry for entry in entries if not skips_itself(entry.split("::", 1)[0])]
    found = collected(sorted({entry.split("::", 1)[0] for entry in entries}))
    return [entry for entry in entries if entry not in found]


def collected(files: list[str]) -> set[str]:
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "--release", "-p", "no:cacheprovider",
                        f"--rootdir={ROOT}", *files], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return {line.strip() for line in r.stdout.splitlines() if "::" in line}


def test_every_release_only_entry_is_a_real_test():
    assert len(set(RELEASE_ONLY)) == len(RELEASE_ONLY), "an entry is listed twice"
    missing = missing_entries(RELEASE_ONLY)
    assert not missing, missing


def test_a_module_skipped_for_a_missing_package_is_not_a_missing_test(tmp_path, monkeypatch):
    """Without pefile, tests/test_up_to_28_children.py skips itself: its entries are not stale. A stale entry of a
    module that does run is still found."""
    monkeypatch.setitem(sys.modules, "pefile", None)                             # not installed, in this process...
    (tmp_path / "pefile.py").write_text("raise ModuleNotFoundError('No module named pefile', name='pefile')\n",
                                        encoding="utf-8")                         # ...and in the one that collects
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, [str(tmp_path), os.environ.get("PYTHONPATH")])))
    stale = "tests/test_release.py::test_that_is_not_there"
    assert missing_entries([*RELEASE_ONLY, stale]) == [stale]
