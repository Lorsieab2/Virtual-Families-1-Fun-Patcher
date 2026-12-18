"""Skin Tones (native/vf1skin) made faster, never different: the same pixels as before, byte for byte.

The pre-warm (a worker thread makes the family's toned rows after a load, and reads every sheet's mask at start-up), the
per-thread recolour tables and the faster FNV of a sheet change WHEN and WHERE a row is made, never what it is:

* every row of every sheet of people in every tone, made by today's vf1skin.cpp, is byte for byte the row the
  vf1skin.cpp before these changes (BEFORE, read from git) makes (both through VF1Skin_TonePicture, the export the
  Picture Maker uses, on the vanilla sheets and the shipped masks);
* rows made by the worker on its own tables and taken by the game's RowFor are byte for byte the rows MakeRow makes on
  the calling thread, also while the game's thread is making rows of its own at the same time; and a new load lets
  everything queued go.

Both run natively (tests/native_harness/skin_rows_harness.cpp, compiled in one translation unit with the DLL's source).
The masks are the shipped ones without the skin's outline (MASK_OUTLINE, 2026-12-13: toned but never counted, which
BEFORE has no notion of; tests/test_skin_mask_outline.py covers it), 8-bit, so today's DLL reads them at 2 bits a pixel.
Needs VF1_VANILLA_DIR (a copy of the vanilla game, only read), the Visual Studio 18 32-bit toolchain and git.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "native_harness" / "skin_rows_harness.cpp"
SOURCE = ROOT / "native" / "vf1skin"
VCVARS = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
BEFORE = "0975426877b605924553b40c72ba12c82bdca0e3"      # main before the pre-warm (PR #211's merge)
FILES = ("vf1skin.cpp", "skin_masks.h", "skin_spawn.h", "skin_tables.h", "vf1skin_sites.h")


@pytest.fixture(scope="module")
def harnesses(tmp_path_factory, vanilla_dir):
    if os.name != "nt" or not VCVARS.is_file():
        pytest.skip("needs the Visual Studio 18 32-bit toolchain")
    out = tmp_path_factory.mktemp("skin_rows")
    before = out / "before"
    before.mkdir()
    for name in FILES:
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE}:native/vf1skin/{name}"], capture_output=True)
        if r.returncode:
            pytest.skip(f"git cannot show {BEFORE}: {r.stderr.decode(errors='replace')}")
        (before / name).write_bytes(r.stdout)
    masks = out / "patcher" / "Skin Masks"
    masks.mkdir(parents=True)
    import vf1_skin_masks as M
    for png in (ROOT / "patcher" / "payload" / "SkinMasks").glob("*.png"):
        w, _h, rows = M.read_mask_values(png.read_bytes())
        (masks / png.name).write_bytes(M.mask_png([r.replace(bytes([M.MASK_OUTLINE]), b"\0") for r in rows], w, 8))
    (out / "before_main.cpp").write_text(f'#include "{before / "vf1skin.cpp"}"\n#include "{HARNESS}"\n')
    (out / "now_main.cpp").write_text(f'#define SKIN_WARM 1\n#include "{SOURCE / "vf1skin.cpp"}"\n#include "{HARNESS}"\n')
    bat = out / "build.bat"          # a batch file: cmd.exe /c with quoted arguments mangles the quotes
    lines = ["@echo off", f'call "{VCVARS}" >nul || exit /b 1', f'cd /d "{out}"']
    for name in ("before", "now"):
        lines.append(f'cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX /GS {name}_main.cpp /Fo"{out}\\{name}.obj" '
                     f'/Fe"{out}\\{name}.exe" /link kernel32.lib || exit /b 1')
    bat.write_text("\n".join(lines) + "\n")
    r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and (out / "now.exe").is_file(), r.stdout + r.stderr
    return out, [str(vanilla_dir), str(out / "patcher")]


def _start(exe: Path, args: list[str]) -> subprocess.Popen:
    return subprocess.Popen([str(exe), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_every_row_in_every_tone_is_the_same_as_before(harnesses):
    out, folders = harnesses
    runs = [_start(out / f"{name}.exe", folders + ["tone"]) for name in ("before", "now")]
    (was, err0), (now, err1) = (p.communicate(timeout=1800) for p in runs)
    assert [p.returncode for p in runs] == [0, 0], err0 + err1
    was, now = was.splitlines(), now.splitlines()
    import re
    count = int(re.search(r"#define SKIN_TONE_COUNT (\d+)", (SOURCE / "skin_tables.h").read_text()).group(1))
    rows = 13 * 50 + 6                      # skin_masks.h: 13 sheets of 50 rows, carrying.png's 6
    assert len(was) == rows * count
    assert all(line.startswith("row ") and line.split()[4] == "1" for line in was), "a row was not toned before"
    different = [(a, b) for a, b in zip(was, now) if a != b]
    assert len(now) == len(was) and not different, different[:5]


def test_rows_the_worker_made_are_the_rows_the_game_thread_makes(harnesses):
    out, folders = harnesses
    p = _start(out / "now.exe", folders + ["warm", "all", "3"])
    text, err = p.communicate(timeout=1800)
    assert p.returncode == 0, err
    lines = text.splitlines()
    assert "noworker" not in lines
    done = [line.split() for line in lines if line.startswith("warmdone ")]
    assert done, text[-2000:]
    rows, different, taken = (int(v) for v in done[0][1:])
    assert rows > 2000 and different == 0, [line for line in lines if line.startswith("warm ") and line.split()[4] != "1"][:5]
    assert taken > rows // 2            # most were the worker's (the rest the game's thread made while it worked)
    assert "dropped 0" in lines         # a new load: nothing left queued or held
