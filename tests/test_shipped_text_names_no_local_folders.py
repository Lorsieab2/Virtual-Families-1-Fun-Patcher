"""No shipped text names a folder of the developer's PC.

The release bundle check refuses a release whose files name a local clone or worktree folder ("VVFP-ref", the
developer's clone of the Virtual Villagers Fun Patcher; "Claude Worktrees", where the worktrees live). Such a name
once came in through a comment (patcher/vf1_more_events.py, #313) and was caught only at release time; this test
catches it on every pull request. It reads everything the release zip takes as text (tools/package_release.py: the
patcher's modules, its JSON and payload text, the release/ texts, the shipped data/ files, src/picture_kit and
src/package_hd_art.py) and the native sources the shipped DLLs are built from. A source should name the public
repository ("the Virtual Villagers Fun Patcher's docs/...") instead.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOCAL_NAMES = ("VVFP-ref", "Claude Worktrees")
TEXT_SUFFIXES = {".py", ".json", ".txt", ".bat", ".md", ".h", ".c", ".cpp", ".inc", ".hlsl", ".def", ".rc", ".tsv"}
SHIPPED_DATA = ("vf1_translation_limits.json", "vf1_patch_strings.json", "vf1_window_strings.json")


def tracked_files() -> set[Path]:
    """The repository's committed files (git ls-files). tools/package_release.py builds the release from a clean
    checkout of them; a file a run left behind (patcher/patch_error_log.json, patch_dry_run_log.json, a build's
    output: gitignored or untracked) is never shipped, so it is never read here and no test's leftovers change the
    answer."""
    import subprocess
    run = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached"], capture_output=True, timeout=120)
    if run.returncode != 0:
        pytest.skip("not a git checkout: the shipped (committed) files cannot be told apart from leftovers")
    return {ROOT / name for name in run.stdout.decode("utf-8").split("\0") if name}


def shipped_text_files() -> list[Path]:
    tracked = tracked_files()
    files: list[Path] = []
    for folder in (ROOT / "patcher", ROOT / "release", ROOT / "native", ROOT / "src" / "picture_kit",
                   ROOT / "translations"):
        files += [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES]
    files += [ROOT / "data" / name for name in SHIPPED_DATA]
    files.append(ROOT / "src" / "package_hd_art.py")
    return sorted(p for p in set(files) if p in tracked)


def test_the_scan_sees_the_shipped_files():
    names = {p.relative_to(ROOT).as_posix() for p in shipped_text_files()}
    for must in ("patcher/vf1_patcher.py", "patcher/vf1_more_events.py", "patcher/how_to_use.json",
                 "release/How to Use.txt", "data/vf1_window_strings.json", "src/package_hd_art.py"):
        assert must in names


@pytest.mark.parametrize("name", LOCAL_NAMES)
def test_no_shipped_file_names_a_local_folder(name):
    hits = []
    for path in shipped_text_files():
        text = path.read_bytes().decode("utf-8", "replace")
        for number, line in enumerate(text.splitlines(), 1):
            if name.lower() in line.lower():
                hits.append(f"{path.relative_to(ROOT).as_posix()}:{number}: {line.strip()}")
    assert not hits, f"{name!r} names a folder of the developer's PC:\n" + "\n".join(hits)
