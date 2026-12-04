"""Skin Tones: Ebony a teensy bit less light (the Virtual Villagers patcher, the owner, 2026-12-01, chose 85%).

LIT_KEEP {"Ebony": 0.85}: Ebony's lit skin keeps 85% of its rise above Ebony's own lightness. Shadows, the middle,
chroma and hue are unchanged; every other tone is unchanged. patcher/vf1_skin_art.py has the rule and
native/vf1skin/skin_tables.h (tools/vf1_skin_tables.py) gives vf1skin.dll the same share per tone. Pure Python: runs
everywhere. VVFP_SKIN_SRC (optional, only read): the Virtual Villagers patcher's src folder; shade() is compared with
its own on a grid of offsets for every tone.
"""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher"))
sys.path.insert(0, str(ROOT / "tools"))
import vf1_skin_art as art  # noqa: E402

OFFSETS = (-0.1, 0.0, 0.05, 0.1, 0.18)


def _lightness(tone, offset):
    """The lightness shade() hands to oklch_to_rgb (its out_L), and the colour it returns."""
    seen = []
    real = art.oklch_to_rgb
    art.oklch_to_rgb = lambda L, *rest: (seen.append(L), real(L, *rest))[1]
    try:
        rgb = art.shade(offset, tone, 0.2, 0.18)
    finally:
        art.oklch_to_rgb = real
    return seen[0], rgb


def test_ebony_is_a_teensy_bit_less_light():
    assert art.LIT_KEEP == {"Ebony": 0.85}
    assert art.TONE_TABLE[9][0] == "Ebony"           # tone 10, the last
    old = dict(art.LIT_KEEP)
    try:
        art.LIT_KEEP.clear()
        before = {row[0]: [_lightness(row, o) for o in OFFSETS] for row in art.TONE_TABLE}
    finally:
        art.LIT_KEEP.update(old)
    for row in art.TONE_TABLE:
        name, L = row[0], row[2]
        now = [_lightness(row, o) for o in OFFSETS]
        assert now[:2] == before[name][:2], (name, "shadows and the middle stay as they were")
        if name != "Ebony":
            assert now == before[name], (name, "every other tone is unchanged")
            continue
        for (l_now, rgb_now), (l_was, rgb_was) in zip(now[2:], before[name][2:]):
            assert l_was > L
            assert l_now == pytest.approx(l_was - 0.15 * (l_was - L), abs=1e-12)   # 15% of its rise taken off
            assert sum(rgb_now) < sum(rgb_was), "Ebony's lit side is darker than it was"
            assert sum(rgb_now) > sum(now[1][1]), "but still lighter than its middle"


def test_the_dll_gets_the_same_share_per_tone():
    import vf1_skin_tables as tables
    header = (ROOT / "native" / "vf1skin" / "skin_tables.h").read_text(encoding="utf-8")
    # fresh: the same text, each number to within its last digit (math.sin/cos may round differently by platform)
    number = re.compile(r"-?\d+\.\d+(?:e-?\d+)?")
    have, want = header.replace("\r\n", "\n"), tables.table()
    assert number.sub("#", have) == number.sub("#", want), "run python tools/vf1_skin_tables.py"
    pairs = list(zip(number.findall(have), number.findall(want)))
    assert len(pairs) == len(number.findall(want))
    assert all(math.isclose(float(a), float(b), rel_tol=1e-14, abs_tol=1e-300) for a, b in pairs), \
        "run python tools/vf1_skin_tables.py"
    for name, *_ in art.TONE_TABLE:
        line = next(x for x in header.splitlines() if x.startswith(f'    {{ "{name}",'))
        assert f", {float(art.LIT_KEEP.get(name, 1.0))!r}, " in line, name          # litKeep, then hue and the tint
        assert (", 1, " in line) == (name in art.SHADOW_TINT), name                 # tinted: Porcelain only
    cpp = (ROOT / "native" / "vf1skin" / "vf1skin.cpp").read_text(encoding="utf-8")
    assert "if (light > t.L) light = t.L + t.litKeep * (light - t.L);" in cpp


def test_shade_is_the_virtual_villagers_patchers_own():
    src = os.environ.get("VVFP_SKIN_SRC")
    if not src or not (Path(src) / "vv_skin_tone_art.py").is_file():
        pytest.skip("set VVFP_SKIN_SRC to the Virtual Villagers Fun Patcher's src folder")
    sys.path.insert(0, src)
    import vv_skin_tone_art as vv
    import vv_skin_tones as vvt
    assert art.LIT_KEEP == vv.LIT_KEEP and art.SHADOW_TINT == vv.SHADOW_TINT
    assert not getattr(vv, "SHADING_LIKE", None)     # 57c45ccb4: Porcelain shaded like every other tone
    for mine, theirs in zip(art.TONE_TABLE, vvt.TONE_TABLE):
        for k in range(101):
            offset = -0.25 + k * 0.005
            for down, up in ((0.2, 0.18), (0.05, 0.3), (0.3, 0.04)):
                assert art.shade(offset, mine, down, up) == vv.shade(offset, theirs, down, up), (mine[0], offset)
