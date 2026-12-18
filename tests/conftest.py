"""Shared fixtures. Game files are never part of the repository: set
VF1_VANILLA_DIR to a copy of your own vanilla Virtual Families folder (or
VF1_VANILLA_EXE to its executable, for the executable-only tests), or the
tests that need it skip. The tests only read that folder."""
import gc
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))

import vf1_patcher  # noqa: E402

MANIFEST = ROOT / "patcher" / "manifest.json"

# The owner's saved copies of real save folders (one subfolder each, f1, f5, ...), which a few tests copy into
# tmp_path and work on there; the folder itself is only read.  VF1_SAVECOPIES names it; unset, the old place.
# The tests that need a copy skip when it is not there.
SAVECOPIES = Path(os.environ.get("VF1_SAVECOPIES") or r"C:\vf1\savecopies")


@pytest.fixture(autouse=True)
def _own_picture_studio_pictures(tmp_path_factory, monkeypatch):
    """Picture Studio copies the game's pictures into "Picture Studio Pictures" beside the patcher
    (vf1_picture_image.cache_root); each test gets its own, empty, instead."""
    monkeypatch.setenv("VF1_PICTURE_STUDIO_PICTURES", str(tmp_path_factory.mktemp("pss") / "Picture Studio Pictures"))


# ------------------------------------------------------------------------------------- never the real Documents
# The owner's rule (2026-12-17): no test resolves the real Documents folder (both Documents\LDW folders are read-only
# and nothing under OneDrive is touched). Each test gets a Documents folder of its own under the run's tmp folder:
# * the patcher's three lookups (vf1_patcher.documents_dir, vf1_save_folder.documents_folder,
#   vf1_save_backup.documents_folder) answer with it; the real ones are kept in REAL_DOCUMENTS_LOOKUPS, for
#   tests/test_no_real_documents.py, which runs them against a fake shell32 only;
# * the native harnesses get it through VF1_TEST_DOCUMENTS_ROOT (native/common/save_folder.h's test-only seam: every
#   harness is compiled with /DVF1_TEST_DOCUMENTS_ROOT and never asks Windows; tests/test_documents_seam.py);
# * ctypes.windll.shell32's Documents lookups are guarded: one never reaches Windows (it fails as Windows' would),
#   and the test that made it fails.
import ctypes  # noqa: E402

import vf1_save_backup  # noqa: E402
import vf1_save_folder  # noqa: E402

REAL_DOCUMENTS_LOOKUPS = {"patcher": vf1_patcher.documents_dir, "save_folder": vf1_save_folder.documents_folder,
                          "save_backup": vf1_save_backup.documents_folder}


class _RealDocumentsGuard:
    """Stands in for ctypes.windll.shell32: its Documents lookups are refused and recorded, the rest are Windows'."""

    NAMES = frozenset({"SHGetKnownFolderPath", "SHGetFolderPathA", "SHGetFolderPathW", "SHGetKnownFolderIDList",
                       "SHGetFolderLocation", "SHGetSpecialFolderLocation", "SHGetSpecialFolderPathA",
                       "SHGetSpecialFolderPathW"})

    def __init__(self, real):
        object.__setattr__(self, "_real", real)
        object.__setattr__(self, "calls", [])
        object.__setattr__(self, "_refused", {})

    def __getattr__(self, name):
        if name not in self.NAMES:
            return getattr(self._real, name)
        guard = self

        class _Refused:
            argtypes = restype = errcheck = None

            def __call__(self, *args):
                guard.calls.append(name)
                return 0 if name.startswith("SHGetSpecialFolderPath") else -2147467259   # FALSE, or E_FAIL
        return self._refused.setdefault(name, _Refused())

    def __setattr__(self, name, value):
        setattr(self._real, name, value)

    def check(self, test: str) -> None:
        made, self.calls[:] = list(self.calls), []
        if made:
            pytest.fail(f"{test} resolved the real Documents folder ({', '.join(made)}); a test uses its own "
                        f"(tests/conftest.py)", pytrace=False)


REAL_DOCUMENTS_GUARD = None
if hasattr(ctypes, "windll"):
    REAL_DOCUMENTS_GUARD = _RealDocumentsGuard(ctypes.windll.shell32)
    ctypes.windll.shell32 = REAL_DOCUMENTS_GUARD


@pytest.fixture(autouse=True)
def _own_documents_folder(request, tmp_path_factory, monkeypatch):
    documents = tmp_path_factory.mktemp("documents")
    monkeypatch.setenv("VF1_TEST_DOCUMENTS_ROOT", str(documents))
    monkeypatch.setattr(vf1_patcher, "documents_dir", lambda: documents)
    monkeypatch.setattr(vf1_save_folder, "documents_folder", lambda: documents)
    monkeypatch.setattr(vf1_save_backup, "documents_folder", lambda: documents)
    yield documents
    if REAL_DOCUMENTS_GUARD is not None:
        REAL_DOCUMENTS_GUARD.check(request.node.nodeid)


@pytest.fixture(scope="session")
def vanilla_dir() -> Path:
    value = os.environ.get("VF1_VANILLA_DIR")
    if not value or not (Path(value) / vf1_patcher.VANILLA_EXE).is_file():
        pytest.skip("set VF1_VANILLA_DIR to a copy of the vanilla Virtual Families folder")
    return Path(value).resolve()


def snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    return {p.relative_to(folder).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def vanilla_unchanged(vanilla_dir):
    """Fails the test if anything in the vanilla folder changed."""
    before = snapshot(vanilla_dir)
    exe = vf1_patcher.sha256_file(vanilla_dir / vf1_patcher.VANILLA_EXE)
    yield vanilla_dir
    assert snapshot(vanilla_dir) == before
    assert vf1_patcher.sha256_file(vanilla_dir / vf1_patcher.VANILLA_EXE) == exe == vf1_patcher.VANILLA_SHA256


@pytest.fixture
def workdir(tmp_path) -> Path:
    """A patcher folder in tmp: a copy of manifest.json (so dry-run logs land
    here, not in the repository), stub.json beside it, and a stand-in DLL in
    payload/. The engine never looks inside the DLL."""
    (tmp_path / "patcher").mkdir()
    shutil.copy2(MANIFEST, tmp_path / "patcher" / "manifest.json")
    (tmp_path / "patcher" / "payload").mkdir()
    (tmp_path / "patcher" / "payload" / vf1_patcher.DLL_NAME).write_bytes(b"MZ stand-in vf1fun.dll for tests")
    (tmp_path / "patcher" / "payload" / vf1_patcher.SAVE_FOLDER_DLL).write_bytes(b"MZ stand-in save folder DLL")
    # Stand-ins for the files settings install (the real ones are staged by tools/stage_payload.py
    # and never committed).
    for setting in json.loads(MANIFEST.read_text(encoding="utf-8"))["settings"]:
        for row in setting.get("files", []):
            stand_in = tmp_path / "patcher" / "payload" / row["source"]
            stand_in.parent.mkdir(parents=True, exist_ok=True)
            stand_in.write_bytes(b"stand-in for " + row["source"].encode())
    return tmp_path


# --- Release-only tests ----------------------------------------------------
#
# As in the Virtual Villagers Fun Patcher: a test that took 15 s or more in a
# full serial run (pytest --durations, 2026-10-23, 148 tests in 342 s) is
# release-only. An ordinary run skips it; the run before a release includes it:
# `pytest --release`, VF1_RELEASE=1, or scripts/run_tests_parallel.py (which
# passes --release unless told --quick). The skip says why, so a run never hides
# that it left them out. tests/test_release_only.py checks that every entry
# names a real test.
#
# Two slow fixture setups are NOT listed, because skipping the test that first
# uses them only moves the cost to the next one: the vf1kids.dll builds in
# test_up_to_28_children.py (~31 s) and the hook harness build in
# test_hook_install.py (~24 s).

RELEASE_ONLY = (
    "tests/test_up_to_28_children.py::test_every_mutation_is_caught[28 becomes 29]",
    "tests/test_up_to_28_children.py::test_every_mutation_is_caught[no reused-slot invalidation]",
    "tests/test_engine.py::test_rebuild_keeps_remembered_cheats_and_restore_undoes_a_first_build",
    "tests/test_up_to_28_children.py::test_every_mutation_is_caught[no restore of the swapped child]",
    "tests/test_up_to_28_children.py::test_every_mutation_is_caught[free-slot cap dropped]",
    "tests/test_game_art.py::test_every_picture_draws",
    "tests/test_line_break.py::test_the_games_own_sentences_are_laid_out_exactly_as_before",
    # About 35 s, and a release zip of the committed HD art (about 1.3 GB) on disk.
    "tests/test_release.py::test_the_real_hd_art_ships_in_the_release_zip",
)
RELEASE_SKIP_REASON = "release-only (slow): run with --release or VF1_RELEASE=1"


# ------------------------------------------------------------------------------------- Tk objects freed safely
# Every patcher window test makes and destroys windows (and often its own Tk root). A closed window's Tk objects
# stay in memory until Python's garbage collector frees them, and the automatic collector runs on whichever thread
# happens to allocate: if that is a worker thread (a patching run, Back Up Saves' copy, a picture preview), a Tk
# variable is freed there ("main thread is not in main loop") and a freed root or Tcl object makes Tcl abort the
# whole run (exit code 3 on Windows; CI showed only the progress dots). So the automatic collector is off for the
# run, and the collector runs here instead, on the main thread, between tests: in full after any test that made or
# destroyed a Tk root (once every fixture of the test, a module's shared root too, is torn down) and every
# FULL_EVERY tests, and the young objects whenever as many were made as would have started the automatic one.
FULL_EVERY = 25
_tk_events = [0]
_tests_since_full = [0]
gc.disable()


def _count_tk_roots() -> None:
    try:
        import tkinter
    except ImportError:          # no Tk on this Python: no Tk tests either
        return
    made, destroy = tkinter.Tk.__init__, tkinter.Tk.destroy

    def counted_init(self, *args, **kwargs):
        _tk_events[0] += 1
        made(self, *args, **kwargs)

    def counted_destroy(self):
        _tk_events[0] += 1
        destroy(self)

    tkinter.Tk.__init__, tkinter.Tk.destroy = counted_init, counted_destroy


_count_tk_roots()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item, nextitem):
    # The reconciliation workers (a family window's closing never waits for its own): none still running when this
    # test's folders are removed, so none writes a report into one afterwards.
    view = sys.modules.get("vf1_reconcile_view")
    if view is not None and hasattr(view, "wait_for_workers"):
        view.wait_for_workers()
    yield
    _tests_since_full[0] += 1
    if _tk_events[0] != getattr(item, "_vf1_tk_events", None) or _tests_since_full[0] >= FULL_EVERY:
        gc.collect()                                                # every generation, here on the main thread
        _tests_since_full[0] = 0
    elif gc.get_count()[0] >= gc.get_threshold()[0]:
        gc.collect(1)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item):
    item._vf1_tk_events = _tk_events[0]
    yield


def pytest_addoption(parser):
    parser.addoption("--release", action="store_true", default=False,
                     help="also run the slow release-only tests (tests/conftest.py RELEASE_ONLY)")


def release_run(config) -> bool:
    return bool(config.getoption("--release")) or os.environ.get("VF1_RELEASE") == "1"


# tests/test_package_hd_art.py is the Virtual Villagers Fun Patcher's, byte for byte (data/hd_renderer_source.json):
# these of its tests read that patcher's own module (src/vv_fun_patcher.py), which this repository does not have.
VV_PATCHER_ONLY = {
    "tests/test_package_hd_art.py::DerivedPictureTests::test_the_patcher_finds_the_skin_tone_copies",
    "tests/test_package_hd_art.py::DerivedPictureTests::test_the_hd_art_is_installed_after_the_skin_tone_copies_are_made",
}


def pytest_collection_modifyitems(config, items):
    vv_only = pytest.mark.skip(reason="the Virtual Villagers Fun Patcher's own module (VV_PATCHER_ONLY)")
    for item in items:
        if repo_nodeid(item) in VV_PATCHER_ONLY:
            item.add_marker(vv_only)
    if release_run(config):
        return
    slow = set(RELEASE_ONLY)
    skip = pytest.mark.skip(reason=RELEASE_SKIP_REASON)
    for item in items:
        if repo_nodeid(item) in slow:
            item.add_marker(skip)


def repo_nodeid(item) -> str:
    """The item's node id relative to the repository, whatever pytest chose as rootdir (a run given another
    --rootdir would turn "tests/x.py::t" into "x.py::t")."""
    rest = item.nodeid.split("::", 1)[1] if "::" in item.nodeid else ""
    return f"{Path(item.path).resolve().relative_to(ROOT).as_posix()}::{rest}"


def write_manifest(path: Path, **changes) -> Path:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data.update(changes)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path
